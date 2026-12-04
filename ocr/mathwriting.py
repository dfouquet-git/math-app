"""Chiffres manuscrits de MathWriting (Google, 2024, CC BY-NC-SA 4.0 : usage personnel/non commercial) pour entraîner
le classifieur.

    python -m ocr.mathwriting extract <dossier mathwriting-2024>     # écrit data/cache/mathwriting_glyphs.npz
    python -m ocr.mathwriting stats

Deux sources, toutes avec étiquette sûre :
  - symbols/    : glyphes isolés (un fichier InkML par symbole) ;
  - train/      : expressions de symboles simples (« 4071 », « 3/4 », « 5+2= ») : les groupes de traits côte à côte =
                  les symboles ; fractions « a/b » à barre horizontale : chiffre au-dessus / au-dessous de la barre.
Les jeux valid/ et test/ servent de mesure (jamais à l'entraînement).
"""
from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

from .glyphs import rasterize
from .segment import Stroke, _group

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "cache" / "mathwriting_glyphs.npz"
NS = "{http://www.w3.org/2003/InkML}"
# classes : 0-9 = chiffres ; 10 = « / » (barre oblique de fraction)
SLASH = 10
LABELS = {**{str(d): d for d in range(10)}, "/": SLASH}


def read_ink(path: Path) -> tuple[list, dict]:
    """Fichier InkML -> (traits [[(x, y, t), ...]], annotations)."""
    root = ET.parse(path).getroot()
    ann = {a.get("type"): (a.text or "") for a in root.findall(NS + "annotation")}
    strokes = []
    for tr in root.findall(NS + "trace"):
        pts = []
        for tok in (tr.text or "").split(","):
            v = tok.split()
            if len(v) >= 2:
                pts.append((float(v[0]), float(v[1]), float(v[2]) if len(v) > 2 else 0.0))
        if pts:
            strokes.append(pts)
    return strokes, ann


def _img(strokes: list, thickness: float) -> np.ndarray:
    return (rasterize([[(p[0], p[1]) for p in s] for s in strokes], thickness=thickness).ravel() * 255).astype(np.uint8)


def extract(folder: Path, per_class: int = 8000, thickness=(0.09, 0.12, 0.16), expressions: bool = False) -> None:
    X, y, split = [], [], []
    counts = {k: 0 for k in range(11)}

    def add(strokes, label, sp):
        if counts[label] >= per_class and sp == "train":
            return
        for th in thickness[:1] if sp != "symbols" else thickness:
            X.append(_img(strokes, th))
            y.append(label)
            split.append(sp)
        counts[label] += 1

    # 1) glyphes isolés
    for p in sorted((folder / "symbols").glob("*.inkml")):
        s, a = read_ink(p)
        lab = LABELS.get(a.get("label", "").strip())
        if lab is not None and s:
            add(s, lab, "symbols")
    print("symbols:", {k: v for k, v in counts.items() if v})

    # 2) expressions écrites à la main : suites de symboles simples (chiffres, « / », + - = . , ×) dont le nombre de
    #    groupes de traits côte à côte égale le nombre de symboles -> un groupe = un symbole (étiquette sûre)
    simple = re.compile(r"[0-9+\-=./,]{1,8}")
    frac1 = re.compile(r"\frac\{(\d)\}\{(\d)\}")
    # (désactivé par défaut : seules ~0,1 % des expressions sont de simples chiffres, et lire les 250 000 fichiers
    #  prend plus de 20 minutes pour quelques dizaines d'exemples ; --expressions pour le faire quand même)
    for sp, name in ((("train", "train"), ("valid", "valid"), ("test", "test")) if expressions else ()):
        d = folder / name
        if not d.exists():
            continue
        tag = "train" if sp == "train" else "eval"
        for p in sorted(d.glob("*.inkml")):
            with p.open(encoding="utf-8") as fh:
                head = fh.read(1500)                                # étiquette lue d'abord : on n'analyse que les inks utiles
            ml = re.search(r'type="normalizedLabel">(.*?)</annotation>', head)
            lab = (ml.group(1) if ml else "").strip()
            if not (simple.fullmatch(lab) or frac1.fullmatch(lab)):
                continue
            s, a = read_ink(p)
            if not s:
                continue
            pts = [[(q[0], q[1]) for q in st] for st in s]
            m = frac1.fullmatch(lab)
            if m:                                           # a/b à barre horizontale : au-dessus / au-dessous de la barre
                S = [Stroke(st) for st in pts]
                bar = max(S, key=lambda t: t.w - 3 * t.h)
                up = [t for t in S if t is not bar and t.cy < bar.cy]
                dn = [t for t in S if t is not bar and t.cy >= bar.cy]
                if bar.w > 2 * bar.h and up and dn and not (bar.h > 0.5 * bar.w):
                    for ch, part in ((m.group(1), up), (m.group(2), dn)):
                        if len(_group(part)) == 1:
                            add([t.pts for t in part], int(ch), tag)
                continue
            if not simple.fullmatch(lab):
                continue
            S = [Stroke(st) for st in pts]
            groups = _group(S)
            if len(groups) != len(lab):
                continue
            for ch, g in zip(lab, groups):
                if ch in LABELS:
                    add([t.pts for t in g], LABELS[ch], tag)
    print("après expressions:", {k: v for k, v in counts.items() if v})

    print("total:", counts)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(OUT, X=np.array(X, np.uint8), y=np.array(y), split=np.array(split))
    print("écrit", OUT, len(X))


def load(split: str):
    """(X float32 0-1, y) pour 'train' (symbols + train + synthetic) ou 'eval' (valid/test)."""
    if not OUT.exists():
        return np.zeros((0, 784), np.float32), np.zeros(0, int)
    d = np.load(OUT)
    m = d["split"] == "eval" if split == "eval" else d["split"] != "eval"
    return d["X"][m].astype(np.float32) / 255, d["y"][m]


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "extract":
        extract(Path(sys.argv[2]), expressions="--expressions" in sys.argv)
    else:
        X, y = load("train")
        Xe, ye = load("eval")
        print(len(X), np.bincount(y, minlength=11) if len(y) else "", "| mesure :", len(Xe))
