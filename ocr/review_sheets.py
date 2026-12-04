"""Planches de contrôle : chaque composante candidate, classée par chiffre prédit (confiance croissante).

    python -m ocr.review_sheets [taille_planche]
Écrit data/screens/review_<chiffre>_<k>.png : grille 20 colonnes, lignes numérotées (r1..), colonnes (A..T)."""
from __future__ import annotations

import sys

import numpy as np
from PIL import Image, ImageDraw

from . import classifier
from .screens import OUT

COLS, ROWS, CELL = 20, 12, 52


LOW = 2.0           # au-dessus : étiquette prédite acceptée telle quelle ; en dessous : relecture humaine


def main(per_sheet: int = COLS * ROWS) -> None:
    d = np.load(OUT / "components.npz", allow_pickle=True)
    X = d["X"]
    clf = classifier.get()
    P = clf.predict_proba(X.reshape(len(X), -1))
    pred, conf = P.argmax(1), P.max(1)
    order = {}
    for c in range(10):
        idx = np.where(pred == c)[0]
        order[c] = idx[np.argsort(conf[idx])]
    low = {c: v[conf[v] < LOW] for c, v in order.items()}
    np.savez_compressed(OUT / "order.npz", **{str(c): order[c] for c in order})
    for c, idx in low.items():
        for k in range(0, len(idx), per_sheet):
            chunk = idx[k:k + per_sheet]
            W, H = 28 + COLS * CELL, 18 + ROWS * CELL
            img = Image.new("RGB", (W, H), "white")
            dr = ImageDraw.Draw(img)
            for j, i in enumerate(chunk):
                r, col = divmod(j, COLS)
                tile = Image.fromarray((255 - X[i] * 255).astype(np.uint8)).resize((CELL - 4, CELL - 4), Image.BILINEAR)
                img.paste(tile.convert("RGB"), (28 + col * CELL + 2, 18 + r * CELL + 2))
            for col in range(COLS):
                dr.text((28 + col * CELL + CELL // 2 - 3, 3), chr(65 + col), fill=(200, 0, 0))
            for r in range(ROWS):
                dr.text((3, 18 + r * CELL + CELL // 2 - 5), f"{r + 1}", fill=(200, 0, 0))
            for r in range(ROWS + 1):
                dr.line([(28, 18 + r * CELL), (W, 18 + r * CELL)], fill=(220, 220, 220))
            for col in range(COLS + 1):
                dr.line([(28 + col * CELL, 18), (28 + col * CELL, H)], fill=(220, 220, 220))
            img.save(OUT / f"review_{c}_{k // per_sheet + 1}.png")
    print({c: (len(low[c]), len(order[c])) for c in order})


if __name__ == "__main__":
    main(*(int(a) for a in sys.argv[1:]))
