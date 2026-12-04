"""Police de traits synthétique (chiffres + fraction) pour tester segmentation et mise en page."""
from __future__ import annotations

import math
import random


def _arc(cx, cy, rx, ry, a0, a1, n=14):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def _line(*pts, n=6):
    out = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        out += [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(n)]
    out.append(pts[-1])
    return out


# coordonnées dans [0,1]x[0,1], y vers le bas ; chaque chiffre = liste de traits
FONT = {
    "0": [_arc(.5, .5, .38, .5, -90, 270, 24)],
    "1": [_line((.25, .22), (.55, 0), (.55, 1))],
    "2": [_arc(.5, .27, .38, .27, 200, 360 + 40, 14) + _line((.82, .45), (.1, 1), (.92, 1))],
    "3": [_arc(.45, .25, .38, .25, 200, 440, 12) + _arc(.45, .74, .42, .26, -90, 150, 12)],
    "4": [_line((.7, 0), (.08, .66), (.95, .66)), _line((.7, 0), (.7, 1))],
    "5": [_line((.88, 0), (.22, 0)), _line((.22, 0), (.15, .45)) + _arc(.48, .7, .4, .3, -130, 140, 14)],
    "6": [_line((.75, .05), (.3, .4)) + _arc(.5, .7, .38, .3, 200, 560, 18)],
    "7": [_line((.1, 0), (.9, 0), (.35, 1))],
    "8": [_arc(.5, .26, .32, .24, 90, 450, 16) + _arc(.5, .74, .4, .26, -90, 270, 16)],
    "9": [_arc(.5, .3, .38, .3, 0, 360, 16) + _line((.88, .3), (.6, 1))],
}


def digit(ch: str, x: float, y: float, h: float, rng: random.Random, jitter=.02):
    """Retourne les traits du chiffre `ch` dont le coin haut-gauche est (x,y) et la hauteur h."""
    w = h * .55
    sl = rng.uniform(-.1, .1)
    out = []
    for st in FONT[ch]:
        out.append([[x + (px + sl * (.5 - py)) * w + rng.gauss(0, jitter * w),
                     y + py * h + rng.gauss(0, jitter * h), 0, .5] for px, py in st])
    return out, w


def number(txt: str, x: float, y: float, h: float, rng: random.Random):
    strokes, cx = [], x
    for ch in txt:
        if ch == ".":
            strokes.append([[cx + .05 * h, y + h * .95, 0, .5], [cx + .08 * h, y + h * .98, 0, .5]])
            cx += .22 * h
        else:
            s, w = digit(ch, cx, y, h, rng)
            strokes += s
            cx += w + .22 * h
    return strokes, cx - x - .22 * h


def bar(x0: float, x1: float, y: float, rng: random.Random):
    return [[[x0 + (x1 - x0) * i / 8, y + rng.gauss(0, .8), 0, .5] for i in range(9)]]


def fraction(n: str, d: str, x: float, ymid: float, h: float, rng: random.Random):
    nw = len(n) * h * .77
    dw = len(d) * h * .77
    w = max(nw, dw) + h * .3
    strokes = bar(x, x + w, ymid, rng)
    s1, ww = number(n, x + (w - nw) / 2 + h * .05, ymid - h * 1.15, h, rng)
    s2, ww2 = number(d, x + (w - dw) / 2 + h * .05, ymid + h * .2, h, rng)
    return strokes + s1 + s2, w


def minus(x: float, y: float, h: float, rng: random.Random):
    return [[[x + h * .5 * i / 6, y + rng.gauss(0, .8), 0, .5] for i in range(7)]], h * .5
