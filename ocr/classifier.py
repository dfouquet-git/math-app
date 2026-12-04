"""Classifieur de chiffres 0-9 (MLP scikit-learn) : MNIST + échantillons validés de l'élève."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "ocr" / "models" / "digits.joblib"
MNIST = ROOT / "data" / "cache" / "mnist.npz"
HOLDOUT_MOD = 5      # les tentatives dont id % 5 == 0 ne servent jamais à l'entraînement : jeu de mesure
REAL = ROOT / "data" / "screens" / "real_digits.npz"      # chiffres des captures, étiquetés (ocr.screens label)
USER_GLYPHS = ROOT / "data" / "glyphs.jsonl"      # {"label": 3, "strokes": [...]} ajoutés après validation

_model = None


def _augment(X: np.ndarray, y: np.ndarray, rng) -> tuple[np.ndarray, np.ndarray]:
    """Décalages/épaisseur aléatoires pour combler l'écart MNIST -> trait de stylet."""
    from scipy.ndimage import grey_dilation, shift
    out = []
    for img in X.reshape(-1, 28, 28):
        a = shift(img, (rng.integers(-2, 3), rng.integers(-2, 3)), order=0)
        if rng.random() < .3:
            a = grey_dilation(a, size=(2, 2))
        out.append(a)
    return np.array(out).reshape(len(X), -1), y


def load_user_glyphs() -> tuple[np.ndarray, np.ndarray]:
    from .glyphs import rasterize
    if not USER_GLYPHS.exists():
        return np.zeros((0, 784), np.float32), np.zeros(0, int)
    X, y = [], []
    for line in USER_GLYPHS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        g = json.loads(line)
        if g.get("attempt", 1) % HOLDOUT_MOD == 0:
            continue
        X.append(rasterize(g["strokes"]).ravel())
        y.append(g["label"])
    return np.array(X, np.float32), np.array(y)


def _is_holdout(name: str) -> bool:
    import zlib
    return zlib.crc32(str(name).encode()) % HOLDOUT_MOD == 0


def load_real(holdout: bool) -> tuple[np.ndarray, np.ndarray]:
    """Chiffres manuscrits des captures. holdout=True : captures réservées à la mesure (jamais utilisées pour entraîner)."""
    if not REAL.exists():
        return np.zeros((0, 784), np.float32), np.zeros(0, int)
    d = np.load(REAL, allow_pickle=True)
    m = np.array([_is_holdout(n) for n in d["src"]])
    m = m if holdout else ~m
    return d["X"][m], d["y"][m]


def real_accuracy(clf=None) -> tuple[float, int]:
    """Précision sur les chiffres réservés des captures (écriture réelle, jamais vus à l'entraînement)."""
    X, y = load_real(True)
    if not len(X):
        return float("nan"), 0
    clf = clf or get()
    return float((clf.predict(X) == y).mean()), len(X)


def load_mathwriting() -> tuple[np.ndarray, np.ndarray]:
    """Chiffres manuscrits de MathWriting (écritures très variées) : ocr/mathwriting.py."""
    from .mathwriting import load
    X, y = load("train")
    m = y < 10
    return X[m], y[m]


def train(n: int = 40000, user_weight: int = 20, real_weight: int = 6, seed: int = 0, mw_weight: int = 20) -> float:
    from sklearn.neural_network import MLPClassifier
    import joblib
    rng = np.random.default_rng(seed)
    d = np.load(MNIST)
    X, y = d["X"][:60000].astype(np.float32) / 255, d["y"][:60000]
    idx = rng.permutation(len(X))[:n]
    X, y = _augment(X[idx], y[idx], rng)
    Xt, yt = d["X"][60000:].astype(np.float32) / 255, d["y"][60000:]
    Xr, yr = load_real(False)
    if len(Xr):
        Xr, yr = _augment(np.vstack([Xr] * real_weight), np.concatenate([yr] * real_weight), rng)
        X, y = np.vstack([X, Xr]), np.concatenate([y, yr])
    Xw, yw = load_mathwriting()
    if len(Xw):
        Xw, yw = _augment(np.vstack([Xw] * mw_weight), np.concatenate([yw] * mw_weight), rng)
        X, y = np.vstack([X, Xw]), np.concatenate([y, yw])
    Xu, yu = load_user_glyphs()
    if len(Xu):
        X = np.vstack([X] + [Xu] * user_weight)
        y = np.concatenate([y] + [yu] * user_weight)
    clf = MLPClassifier((256, 128), max_iter=25, early_stopping=False, random_state=seed)
    clf.fit(X, y)
    MODEL.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(clf, MODEL)
    global _model
    _model = clf
    return float((clf.predict(Xt) == yt).mean())


def get():
    global _model
    if _model is None:
        import joblib
        if not MODEL.exists():
            train()
        _model = joblib.load(MODEL)
    return _model


def proba(img: np.ndarray) -> list[float]:
    """Probabilité de chacun des chiffres 0..9 (le classifieur peut ignorer certaines classes : 0)."""
    m = get()
    p = m.predict_proba(img.reshape(1, -1))[0]
    out = [0.0] * 10
    for c, v in zip(getattr(m, "classes_", range(len(p))), p):
        out[int(c)] = float(v)
    return out


def predict(img: np.ndarray) -> tuple[int, float]:
    p = get().predict_proba(img.reshape(1, -1))[0]
    k = int(p.argmax())
    return k, float(p[k])
