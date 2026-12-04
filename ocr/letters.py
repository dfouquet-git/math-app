"""Classifieur de lettres (écriture script) : 52 classes, a-z puis A-Z. MLP sur images 28x28 comme pour les chiffres.

Données d'entraînement :
  - glyphes de lettres de MathWriting (écriture réelle, ~30 par lettre) : data/cache/letters_mw.npz
    (python -m ocr.letters extract) ;
  - lettres dessinées avec des polices manuscrites ou d'imprimerie du système, déformées au hasard (rotation, penchant,
    épaisseur) : donnent de la variété de formes (pas de l'écriture de l'élève) ;
  - les lettres de l'élève, apprises après validation : data/letters.jsonl ({"label": "é"->"e", "strokes": [...], "attempt": n}).

    python -m ocr.letters extract            # lit MathWriting (dossier symbols/)
    python -m ocr.letters train              # entraîne et affiche la précision sur les lettres réservées
"""
from __future__ import annotations

import json
import sys
import zlib
from pathlib import Path

import numpy as np

from .glyphs import rasterize

ROOT = Path(__file__).resolve().parents[1]
ALPHABET = "abcdefghijklmnopqrstuvwxyz" + "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
MODEL = ROOT / "ocr" / "models" / "letters.joblib"
MW_NPZ = ROOT / "data" / "cache" / "letters_mw.npz"
MW_SYMBOLS = ROOT / "data" / "cache" / "mathwriting" / "full" / "mathwriting-2024" / "symbols"
USER_LETTERS = ROOT / "data" / "letters.jsonl"
HOLDOUT_MOD = 5                       # glyphes (ou tentatives) dont le hachage % 5 == 0 : jamais à l'entraînement
FONT_DIR = Path("C:/Windows/Fonts")
FONTS = ["Inkfree.ttf", "segoepr.ttf", "comic.ttf", "BRADHITC.TTF", "arial.ttf", "verdana.ttf", "tahoma.ttf",
         "calibri.ttf", "corbel.ttf", "Gabriola.ttf"]
_model = None


def index_of(ch: str) -> int:
    return ALPHABET.index(ch)


def is_holdout(key: str) -> bool:
    return zlib.crc32(str(key).encode()) % HOLDOUT_MOD == 0


# ---------------------------------------------------------------------------------------------------------------
# Données
# ---------------------------------------------------------------------------------------------------------------
def extract_mathwriting(folder: Path = MW_SYMBOLS, thickness=(0.09, 0.12, 0.16)) -> None:
    """Glyphes de lettres de MathWriting -> data/cache/letters_mw.npz (X uint8, y indice, key nom de fichier)."""
    from .mathwriting import read_ink
    X, y, keys = [], [], []
    for p in sorted(Path(folder).glob("*.inkml")):
        strokes, ann = read_ink(p)
        lab = ann.get("label", "").strip()
        if len(lab) == 1 and lab in ALPHABET and strokes:
            pts = [[(q[0], q[1]) for q in s] for s in strokes]
            for th in thickness:
                X.append((rasterize(pts, thickness=th).ravel() * 255).astype(np.uint8))
                y.append(index_of(lab))
                keys.append(p.stem)
    MW_NPZ.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(MW_NPZ, X=np.array(X, np.uint8), y=np.array(y), key=np.array(keys))
    print("écrit", MW_NPZ, len(X), "images")


def load_mathwriting(holdout: bool = False) -> tuple[np.ndarray, np.ndarray]:
    if not MW_NPZ.exists():
        return np.zeros((0, 784), np.float32), np.zeros(0, int)
    d = np.load(MW_NPZ)
    m = np.array([is_holdout(k) for k in d["key"]])
    m = m if holdout else ~m
    return d["X"][m].astype(np.float32) / 255, d["y"][m]


def _font_image(font, ch: str, rng, size: int = 28, box: int = 20) -> np.ndarray | None:
    """Une lettre dessinée avec une police, déformée au hasard, cadrée comme rasterize()."""
    from PIL import Image, ImageDraw
    from scipy.ndimage import grey_dilation, grey_erosion
    big = 160
    img = Image.new("L", (big, big), 0)
    ImageDraw.Draw(img).text((big // 2, big // 2), ch, fill=255, font=font, anchor="mm")
    ang, shear = rng.uniform(-9, 9), rng.uniform(-.25, .25)
    img = img.transform(img.size, Image.AFFINE, (1, shear, -shear * big / 2, 0, 1, 0), resample=Image.BILINEAR)
    img = img.rotate(ang, resample=Image.BILINEAR)
    a = np.asarray(img, dtype=np.float32) / 255
    ys, xs = np.where(a > .3)
    if not len(xs):
        return None
    crop = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    h, w = crop.shape
    s = box / max(h, w)
    small = Image.fromarray((crop * 255).astype(np.uint8)).resize((max(1, round(w * s)), max(1, round(h * s))), Image.LANCZOS)
    out = np.zeros((size, size), np.float32)
    sh, sw = small.size[1], small.size[0]
    oy, ox = (size - sh) // 2, (size - sw) // 2
    out[oy:oy + sh, ox:ox + sw] = np.asarray(small, dtype=np.float32) / 255
    r = rng.random()
    if r < .3:
        out = grey_dilation(out, size=(2, 2))
    elif r < .45:
        out = grey_erosion(out, size=(2, 2))
    tot = out.sum()
    if tot > 0:
        cy = (out.sum(axis=1) * np.arange(size)).sum() / tot
        cx = (out.sum(axis=0) * np.arange(size)).sum() / tot
        out = np.roll(np.roll(out, int(round(size / 2 - cy)), axis=0), int(round(size / 2 - cx)), axis=1)
    return out


def font_dataset(per: int = 10, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    from PIL import ImageFont
    rng = np.random.default_rng(seed)
    X, y = [], []
    for name in FONTS:
        path = FONT_DIR / name
        if not path.exists():
            continue
        font = ImageFont.truetype(str(path), 110)
        for ch in ALPHABET:
            for _ in range(per):
                a = _font_image(font, ch, rng)
                if a is not None:
                    X.append(a.ravel())
                    y.append(index_of(ch))
    return np.array(X, np.float32), np.array(y)


def load_user_letters() -> tuple[np.ndarray, np.ndarray]:
    if not USER_LETTERS.exists():
        return np.zeros((0, 784), np.float32), np.zeros(0, int)
    X, y = [], []
    for line in USER_LETTERS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        g = json.loads(line)
        if g.get("attempt", 1) % HOLDOUT_MOD == 0 or g["label"] not in ALPHABET:
            continue
        X.append(rasterize(g["strokes"]).ravel())
        y.append(index_of(g["label"]))
    return np.array(X, np.float32), np.array(y)


# ---------------------------------------------------------------------------------------------------------------
# Modèle
# ---------------------------------------------------------------------------------------------------------------
def _augment(X: np.ndarray, rng) -> np.ndarray:
    from scipy.ndimage import grey_dilation, shift
    out = []
    for img in X.reshape(-1, 28, 28):
        a = shift(img, (rng.integers(-2, 3), rng.integers(-2, 3)), order=0)
        if rng.random() < .3:
            a = grey_dilation(a, size=(2, 2))
        out.append(a)
    return np.array(out).reshape(len(X), -1)


def train(mw_weight: int = 8, user_weight: int = 20, font_per: int = 10, seed: int = 0) -> dict:
    """Entraîne le classifieur de lettres. Retourne {"holdout": précision sur les glyphes MathWriting réservés,
    "holdout_ci": idem sans tenir compte de la casse, "n": taille de l'entraînement}."""
    from sklearn.neural_network import MLPClassifier
    import joblib
    rng = np.random.default_rng(seed)
    Xf, yf = font_dataset(font_per, seed)
    Xm, ym = load_mathwriting(False)
    parts_X, parts_y = [_augment(Xf, rng)], [yf]
    if len(Xm):
        Xm2 = _augment(np.vstack([Xm] * mw_weight), rng)
        parts_X.append(Xm2)
        parts_y.append(np.concatenate([ym] * mw_weight))
    Xu, yu = load_user_letters()
    if len(Xu):
        parts_X.append(np.vstack([Xu] * user_weight))
        parts_y.append(np.concatenate([yu] * user_weight))
    X, y = np.vstack(parts_X), np.concatenate(parts_y)
    clf = MLPClassifier((256, 128), max_iter=40, alpha=1e-3, early_stopping=False, random_state=seed)
    clf.fit(X, y)
    MODEL.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(clf, MODEL)
    global _model
    _model = clf
    return {**holdout_accuracy(clf), "n": len(X)}


def holdout_accuracy(clf=None) -> dict:
    Xh, yh = load_mathwriting(True)
    if not len(Xh):
        return {"holdout": float("nan"), "holdout_ci": float("nan"), "n_holdout": 0}
    clf = clf or get()
    pred = clf.predict(Xh)
    ci = np.array([ALPHABET[p].lower() == ALPHABET[t].lower() for p, t in zip(pred, yh)])
    return {"holdout": float((pred == yh).mean()), "holdout_ci": float(ci.mean()), "n_holdout": int(len(yh))}


def get():
    global _model
    if _model is None:
        import joblib
        if not MODEL.exists():
            train()
        _model = joblib.load(MODEL)
    return _model


def proba(img: np.ndarray) -> np.ndarray:
    """Probabilité de chacune des 52 classes (a-z, A-Z)."""
    m = get()
    p = m.predict_proba(img.reshape(1, -1))[0]
    out = np.zeros(len(ALPHABET))
    for c, v in zip(m.classes_, p):
        out[int(c)] = v
    return out


def letter_proba(img: np.ndarray) -> dict[str, float]:
    """Probabilité de chaque lettre sans tenir compte de la casse : {"a": 0.7, "b": …} (26 lettres)."""
    p = proba(img)
    return {ALPHABET[i]: float(p[i] + p[i + 26]) for i in range(26)}


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "extract":
        extract_mathwriting(Path(sys.argv[2]) if len(sys.argv) > 2 else MW_SYMBOLS)
    elif len(sys.argv) >= 2 and sys.argv[1] == "train":
        print(train())
    else:
        print(holdout_accuracy())
