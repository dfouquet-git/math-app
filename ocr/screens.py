"""Extraction de chiffres manuscrits depuis des captures d'écran de feuilles (input/*.jpg).

    python -m ocr.screens extract            # -> data/screens/components.npz (candidats, non étiquetés)
    python -m ocr.screens sheets             # -> data/screens/review_<chiffre>_<n>.png (planches à relire)

Les captures n'ont pas de traits, seulement des pixels : on isole l'encre sombre, on découpe les composantes
connexes de la taille d'un chiffre, puis on les met au format MNIST (28x28). Les étiquettes sont vérifiées à la main
(planches de contrôle) avant d'être utilisées par ocr.train.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "input"
OUT = ROOT / "data" / "screens"


def is_sheet(rgb: np.ndarray) -> bool:
    """Page de feuille (fond blanc) et non journal/calendrier (bandeau bleu clair en haut)."""
    top = rgb[300:520, :, :].reshape(-1, 3).astype(int)
    blue = ((top[:, 2] > 225) & (top[:, 1] > 190) & (top[:, 0] < 190)).mean()
    return blue < 0.2


def ink_mask(rgb: np.ndarray) -> np.ndarray:
    """Encre noire/gris foncé ; exclut le rouge (×, notes), le bleu marine (bandeau) et le gris des barres système."""
    a = rgb.astype(int)
    mx, mn = a.max(axis=2), a.min(axis=2)
    m = (mx < 125) & ((mx - mn) < 45)
    h, w = m.shape
    m[: int(h * .125)] = False          # barre d'état + onglets + URL
    m[int(h * .93):] = False            # barre de navigation Android
    m[:, : int(w * .035)] = False       # mention © verticale
    m[:, int(w * .9):] = False          # bandeau « Retour au livret »
    return m


def to_28(crop: np.ndarray) -> np.ndarray:
    """Masque booléen (h,w) -> image 28x28 float (boîte 20x20, centre de masse), comme MNIST."""
    h, w = crop.shape
    s = 20.0 / max(h, w)
    im = Image.fromarray((crop * 255).astype(np.uint8)).resize((max(1, round(w * s)), max(1, round(h * s))), Image.LANCZOS)
    a = np.zeros((28, 28), np.float32)
    arr = np.asarray(im, np.float32) / 255
    y0, x0 = (28 - arr.shape[0]) // 2, (28 - arr.shape[1]) // 2
    a[y0:y0 + arr.shape[0], x0:x0 + arr.shape[1]] = arr
    tot = a.sum()
    if tot > 0:
        cy = (a.sum(1) * np.arange(28)).sum() / tot
        cx = (a.sum(0) * np.arange(28)).sum() / tot
        a = np.roll(np.roll(a, int(round(14 - cy)), 0), int(round(14 - cx)), 1)
    return np.clip(a * 1.6, 0, 1)       # épaissit un peu : le trait de capture est fin à cette échelle


def extract() -> dict:
    X, meta = [], []
    for f in sorted(INPUT.glob("Screenshot_*.jpg")):
        rgb = np.asarray(Image.open(f).convert("RGB"))
        if not is_sheet(rgb):
            continue
        m = ink_mask(rgb)
        lab, n = ndi.label(m, structure=np.ones((3, 3)))
        for i, sl in enumerate(ndi.find_objects(lab), 1):
            h, w = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
            if not (20 <= h <= 85 and 6 <= w <= 75) or w > 1.3 * h:
                continue
            comp = lab[sl] == i
            if comp.sum() < 25:
                continue
            # l'encre du stylet est noir pur (~0) ; le texte imprimé est gris foncé (~35) : on ne garde que le stylet
            lum = rgb[sl].astype(int).mean(axis=2)[comp]
            if np.percentile(lum, 5) > 18:
                continue
            per = (comp & ~ndi.binary_erosion(comp)).sum()          # pixels du contour
            width = 2.0 * comp.sum() / max(1, per)                  # épaisseur moyenne du trait (px)
            X.append(to_28(comp))
            meta.append((f.name, sl[1].start, sl[0].start, w, h, round(float(width), 2)))
    # Éléments imprimés (titres, « KUMON », numéros…) : même position/taille dans plusieurs captures -> écartés.
    # Les doublons exacts (même page capturée deux fois) ne sont gardés qu'une fois.
    from collections import Counter
    key = [(m[1], m[2], m[3], m[4]) for m in meta]
    cnt = Counter(key)
    seen, keep = set(), []
    for i, k in enumerate(key):
        if cnt[k] >= 3 or k in seen:
            continue
        seen.add(k)
        keep.append(i)
    return {"X": np.array([X[i] for i in keep], np.float32), "meta": np.array([meta[i] for i in keep], dtype=object)}


def main(argv: list[str]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    cmd = argv[0] if argv else "extract"
    if cmd == "extract":
        d = extract()
        np.savez_compressed(OUT / "components.npz", X=d["X"], meta=d["meta"])
        print(len(d["X"]), "composantes candidates")
    elif cmd == "label":
        from . import screen_labels
        X, y, src = screen_labels.build()
        np.savez_compressed(OUT / "real_digits.npz", X=X, y=y, src=src)
        print(len(X), "chiffres étiquetés", np.bincount(y).tolist())


if __name__ == "__main__":
    main(sys.argv[1:])
