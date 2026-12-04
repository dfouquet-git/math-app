"""Traits (points x,y,t,pression) -> image 28x28 au format MNIST."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw

SS = 8  # sur-échantillonnage pour un trait lisse


def bbox(strokes) -> tuple[float, float, float, float]:
    xs = [p[0] for s in strokes for p in s]
    ys = [p[1] for s in strokes for p in s]
    return min(xs), min(ys), max(xs), max(ys)


def rasterize(strokes, size: int = 28, box: int = 20, thickness: float = 0.11) -> np.ndarray:
    """Cadre le glyphe dans une boîte de `box` px (ratio conservé), centre de masse au centre, comme MNIST.
    `thickness` : épaisseur du trait en fraction de la plus grande dimension."""
    x0, y0, x1, y1 = bbox(strokes)
    w, h = max(x1 - x0, 1e-3), max(y1 - y0, 1e-3)
    s = box / max(w, h)
    big = size * SS
    img = Image.new("L", (big, big), 0)
    d = ImageDraw.Draw(img)
    lw = max(1, int(round(max(1.6, thickness * box) * SS)))
    pts_all = []
    for st in strokes:
        pts = [((p[0] - x0) * s, (p[1] - y0) * s) for p in st]
        pts_all.append(pts)
    # centre de masse approximatif : milieu de la boîte, ajusté ensuite sur l'image rendue
    ox, oy = (size - w * s) / 2, (size - h * s) / 2
    for pts in pts_all:
        xy = [((px + ox) * SS, (py + oy) * SS) for px, py in pts]
        if len(xy) == 1:
            xy = [xy[0], (xy[0][0] + .1, xy[0][1] + .1)]
        d.line(xy, fill=255, width=lw, joint="curve")
        r = lw / 2
        for (px, py) in (xy[0], xy[-1]):
            d.ellipse([px - r, py - r, px + r, py + r], fill=255)
    a = np.asarray(img.resize((size, size), Image.LANCZOS), dtype=np.float32) / 255.0
    tot = a.sum()
    if tot > 0:  # recentrage par centre de masse
        cy = (a.sum(axis=1) * np.arange(size)).sum() / tot
        cx = (a.sum(axis=0) * np.arange(size)).sum() / tot
        dx, dy = int(round(size / 2 - cx)), int(round(size / 2 - cy))
        a = np.roll(np.roll(a, dy, axis=0), dx, axis=1)
    return a
