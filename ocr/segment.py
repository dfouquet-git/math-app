"""Segmentation des traits d'un exercice -> texte reconnu (« -3/5 », « 2 3/4 », « 0.75 »).

Repose sur la géométrie : barres de fraction (trait horizontal avec du contenu au-dessus ET en dessous),
« = » (deux traits plats superposés), « - », « . » (petit point bas), chiffres (classifieur MLP).
Tout ce qui est ambigu fait baisser la confiance : la feuille part alors en validation admin.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from statistics import median

from . import classifier
from .glyphs import rasterize


class Stroke:
    def __init__(self, pts):
        self.pts = [(p[0], p[1]) for p in pts]
        xs, ys = [p[0] for p in self.pts], [p[1] for p in self.pts]
        self.x0, self.x1, self.y0, self.y1 = min(xs), max(xs), min(ys), max(ys)
        self.w, self.h = self.x1 - self.x0, self.y1 - self.y0
        self.cx, self.cy = (self.x0 + self.x1) / 2, (self.y0 + self.y1) / 2


@dataclass
class Token:
    kind: str                 # digit | dot | minus | eq | frac
    text: str
    x0: float
    x1: float
    cy: float
    conf: float = 1.0
    glyphs: list = field(default_factory=list)   # traits de chaque chiffre, dans l'ordre de lecture
    probs: list = field(default_factory=list)    # probabilités 0..9 de chaque chiffre (parallèle à glyphs)


@dataclass
class Result:
    text: str = ""
    conf: float = 1.0
    blank: bool = False
    detail: list = field(default_factory=list)
    glyphs: list = field(default_factory=list)
    probs: list = field(default_factory=list)


def _char_height(S: list[Stroke]) -> float:
    hs = sorted((s.h for s in S if s.h > 0.4 * s.w and s.h > 4), reverse=True)
    if not hs:
        return 30.0
    top = hs[: max(1, (len(hs) + 1) // 2)]
    return max(12.0, median(top))


def _is_flat(s: Stroke, H: float, min_w: float = 0.25) -> bool:
    """Trait horizontal. Les moitiés d'un « = » manuscrit sont courtes (~0,3 H) ; une barre de fraction >= 0,45 H."""
    return s.h < 0.3 * s.w and s.w > max(5.0, min_w * H)


def _find_bars(S: list[Stroke], H: float) -> list[Stroke]:
    bars = []
    # une barre manuscrite courte (fraction à un chiffre) est souvent ondulée : on tolère h < 0,5 w
    for f in sorted((s for s in S if s.h < 0.5 * s.w and s.w > max(5.0, 0.45 * H)), key=lambda s: -s.w):
        others = [s for s in S if s is not f and s not in bars]
        inx = [s for s in others if f.x0 - .3 * H <= s.cx <= f.x1 + .3 * H and abs(s.cy - f.cy) < 2.2 * H]
        crossing = [s for s in inx if s.y0 < f.cy - .1 * H and s.y1 > f.cy + .1 * H]
        above = [s for s in inx if s.y1 <= f.cy + .15 * H and s.cy < f.cy]
        below = [s for s in inx if s.y0 >= f.cy - .15 * H and s.cy > f.cy]
        if above and below and not crossing:
            bars.append(f)
    return bars


def _group(S: list[Stroke]) -> list[list[Stroke]]:
    groups: list[list[Stroke]] = []
    ext: list[list[float]] = []
    for s in sorted(S, key=lambda s: s.x0):
        if groups:
            g0, g1 = ext[-1]
            ov = min(s.x1, g1) - max(s.x0, g0)
            inside = g0 <= s.cx <= g1 or s.x0 <= (g0 + g1) / 2 <= s.x1
            if inside or (ov > 0.25 * min(s.w, g1 - g0 if g1 > g0 else s.w) and ov > 1.5):
                groups[-1].append(s)
                ext[-1] = [min(g0, s.x0), max(g1, s.x1)]
                continue
        groups.append([s])
        ext.append([s.x0, s.x1])
    return groups


def _merge_pieces(groups: list[list[Stroke]], H: float) -> list[list[Stroke]]:
    """Deux groupes voisins qui se touchent forment un seul chiffre quand la lecture fusionnée est sûre
    et que l'un des morceaux est petit ou mal reconnu seul (« 4 » ouvert = bras + hampe)."""
    out = [groups[0]] if groups else []
    for g in groups[1:]:
        prev = out[-1]
        px1 = max(s.x1 for s in prev)
        gx0 = min(s.x0 for s in g)
        gx1 = max(s.x1 for s in g)
        px0 = min(s.x0 for s in prev)
        if gx0 - px1 <= 0.2 * H and max(gx1, px1) - px0 <= 0.9 * H:
            def box(gr):
                return (max(s.y1 for s in gr) - min(s.y0 for s in gr))

            def width(gr):
                return max(s.x1 for s in gr) - min(s.x0 for s in gr)
            dots = [x for x in (prev, g) if box(x) < 0.3 * H and width(x) < 0.35 * H]
            if dots:
                dot = dots[0]
                other = g if dot is prev else prev
                o_mid = (min(s.y0 for s in other) + max(s.y1 for s in other)) / 2
                d_cy = (min(s.y0 for s in dot) + max(s.y1 for s in dot)) / 2
                if len(dots) == 1 and d_cy < o_mid and box(other) > 0.5 * H:
                    out[-1] = prev + g        # empattement / pointe en haut du chiffre (« 1 » avec drapeau)
                else:
                    out.append(g)             # point décimal (bas de ligne) : jamais fusionné
                continue
            pm = classifier.predict(rasterize([s.pts for s in prev + g]))[1]
            p1 = classifier.predict(rasterize([s.pts for s in prev]))[1]
            p2 = classifier.predict(rasterize([s.pts for s in g]))[1]
            small = min(box(prev), box(g)) < 0.65 * H
            if pm >= 0.85 and (small or min(p1, p2) < 0.9):
                out[-1] = prev + g
                continue
        out.append(g)
    return out


def _glyph_token(g: list[Stroke], H: float, baseline: float) -> Token:
    x0, x1 = min(s.x0 for s in g), max(s.x1 for s in g)
    y0, y1 = min(s.y0 for s in g), max(s.y1 for s in g)
    w, h = x1 - x0, y1 - y0
    if h < 0.3 * H and w < 0.35 * H and y1 > baseline - 0.3 * H:
        return Token("dot", ".", x0, x1, (y0 + y1) / 2, .9)
    pv = classifier.proba(rasterize([s.pts for s in g]))
    d = max(range(10), key=lambda k: pv[k])
    return Token("digit", str(d), x0, x1, (y0 + y1) / 2, pv[d], [[s.pts for s in g]], [pv])


def _number_tokens(S: list[Stroke], H: float, baseline: float) -> list[Token]:
    return [_glyph_token(g, H, baseline) for g in _merge_pieces(_group(S), H)]


def _straight(s: Stroke) -> float:
    """Écart maximal du tracé à sa corde (distance entre les deux points les plus éloignés) / longueur de la corde :
    ~0 pour un trait droit, même s'il finit par un petit crochet de retour ; grand pour un « 1 » à drapeau."""
    pts = s.pts
    a = max(pts, key=lambda p: (p[0] - pts[0][0]) ** 2 + (p[1] - pts[0][1]) ** 2)
    b = max(pts, key=lambda p: (p[0] - a[0]) ** 2 + (p[1] - a[1]) ** 2)
    L = ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** .5
    if L <= 0:
        return 9.0
    return max(abs((b[0] - a[0]) * (a[1] - p[1]) - (a[0] - p[0]) * (b[1] - a[1])) / L for p in pts) / L


def _find_slashes(S: list[Stroke], H: float) -> list[Stroke]:
    """Barre de fraction oblique « / » : trait droit et incliné (un « 1 » est vertical ou à drapeau), avec des
    traits de chaque côté, et qui n'est pas la hampe d'un 7 (barre plate au sommet)."""
    out = []
    for s in S:
        if s.h < 0.8 * H or not (0.15 <= s.w / max(s.h, 1e-6) <= 1.0) or len(s.pts) < 3 or _straight(s) > 0.12:
            continue
        others = [o for o in S if o is not s]
        left = [o for o in others if o.cx < s.cx - 0.1 * H and o.cx > s.cx - 2.2 * H and abs(o.cy - s.cy) < 1.2 * H]
        right = [o for o in others if o.cx > s.cx + 0.1 * H and o.cx < s.cx + 2.2 * H and abs(o.cy - s.cy) < 1.2 * H]
        top_bar = [o for o in others if o.h < 0.35 * o.w and abs(o.cy - s.y0) < 0.25 * H and o.x0 < s.x1 and o.x1 > s.x1 - 0.2 * H]
        if left and right and not top_bar:
            if s.w / max(s.h, 1e-6) < 0.2:           # presque vertical : un « 1 » droit y ressemble, il faut qu'il dépasse ses voisins
                nh = median([o.h for o in left + right])
                if s.h < 1.2 * nh:
                    continue
            out.append(s)
    return out


def _merge_slashes(toks: list[Token], H: float) -> list[Token]:
    """chiffres « / » chiffres -> une fraction : le numérateur est la suite de chiffres collés à gauche de l'oblique
    (un entier devant, plus éloigné, reste à part : « 2 1/9 »), le dénominateur celle de droite."""
    out = list(toks)
    for sl in [t for t in toks if t.kind == "slash"]:
        c = (sl.x0 + sl.x1) / 2
        digs = [t for t in out if t.kind == "digit"]
        left = sorted((t for t in digs if (t.x0 + t.x1) / 2 < c), key=lambda t: -(t.x0 + t.x1) / 2)
        right = sorted((t for t in digs if (t.x0 + t.x1) / 2 > c), key=lambda t: (t.x0 + t.x1) / 2)
        num: list[Token] = []
        for t in left:
            if num and num[-1].x0 - t.x1 > 0.5 * H:
                break
            if not num and c - (t.x0 + t.x1) / 2 > 1.8 * H:
                break
            num.append(t)
        num.reverse()
        den: list[Token] = []
        for t in right:
            if den and t.x0 - den[-1].x1 > 0.9 * H:
                break
            if not den and (t.x0 + t.x1) / 2 - c > 1.8 * H:
                break
            den.append(t)
        if not num or not den:
            continue
        toks_used = {id(t) for t in num + den + [sl]}
        f = Token("frac", "".join(t.text for t in num) + "/" + "".join(t.text for t in den),
                  min(t.x0 for t in num + den + [sl]), max(t.x1 for t in num + den + [sl]), sl.cy,
                  min(t.conf for t in num + den), [g for t in num + den for g in t.glyphs], [p for t in num + den for p in t.probs])
        out = [t for t in out if id(t) not in toks_used] + [f]
    return out


def _row(S: list[Stroke], H: float, skip: frozenset = frozenset()) -> list[Token]:
    baseline = max((s.y1 for s in S), default=0)
    bars = [b for b in _find_bars(S, H) if id(b) not in skip]
    used: set[int] = set(id(b) for b in bars)
    toks: list[Token] = []
    owner: dict[int, Stroke] = {}
    for st in S:
        if id(st) in used:
            continue
        best = None
        for b in bars:
            dy = st.cy - b.cy
            if (dy < 0 and -dy > 3.2 * H) or (dy > 0 and dy > 2.2 * H):
                continue
            dx = 0.0 if b.x0 <= st.cx <= b.x1 else min(abs(st.cx - b.x0), abs(st.cx - b.x1))
            if dx > 0 and (dx > 0.9 * H or abs(dy) < 0.45 * H):
                continue          # hors de la barre : seulement un chiffre nettement au-dessus/au-dessous (pas un entier ou un signe)
            if best is None or (dx, abs(dy)) < best[0]:
                best = ((dx, abs(dy)), b)
        if best:
            owner[id(st)] = best[1]
    # une barre qui n'a finalement rien au-dessus ou rien au-dessous (chiffres pris par une barre voisine) n'en est pas une
    empty = [b for b in bars if not any(owner.get(id(st)) is b and st.cy < b.cy for st in S)
             or not any(owner.get(id(st)) is b and st.cy > b.cy for st in S)]
    if empty:
        return _row(S, H, skip | frozenset(id(b) for b in empty))
    for b in bars:
        mine = [st for st in S if owner.get(id(st)) is b]
        up = [st for st in mine if st.cy < b.cy]
        dn = [st for st in mine if st.cy > b.cy]
        for st in up + dn:
            used.add(id(st))
        nt = _number_tokens(up, H, max(s.y1 for s in up))
        dt = _number_tokens(dn, H, max(s.y1 for s in dn))
        n_txt, d_txt = "".join(t.text for t in nt), "".join(t.text for t in dt)
        conf = min([t.conf for t in nt + dt] or [0.0])
        if not n_txt.isdigit() or not d_txt.isdigit():
            conf = 0.0
        toks.append(Token("frac", f"{n_txt}/{d_txt}", b.x0, b.x1, b.cy, conf, [g for t in nt + dt for g in t.glyphs], [p for t in nt + dt for p in t.probs]))
    rest = [s for s in S if id(s) not in used]
    slashes = [s for s in _find_slashes(rest, H) if not bars]
    rest = [s for s in rest if s not in slashes]

    def eq_like(g: Stroke) -> bool:       # moitié d'un « = » : trait horizontal, parfois ondulé (h < 0,45 w)
        return g.h < 0.45 * g.w and g.w > max(5.0, 0.25 * H)

    # « = » : deux traits horizontaux superposés (testé AVANT de rattacher un trait plat à un chiffre voisin)
    cand = sorted((g for g in rest if eq_like(g)), key=lambda g: g.x0)
    taken: set[int] = set()
    for f in cand:
        if id(f) in taken:
            continue
        mate = next((g for g in cand if g is not f and id(g) not in taken
                     and min(f.x1, g.x1) - max(f.x0, g.x0) > .6 * min(f.w, g.w)
                     and .05 * H < abs(g.cy - f.cy) < .8 * H), None)
        if mate:
            taken |= {id(f), id(mate)}
            toks.append(Token("eq", "=", min(f.x0, mate.x0), max(f.x1, mate.x1), (f.cy + mate.cy) / 2))
    rest = [g for g in rest if id(g) not in taken]
    # « - » : trait plat isolé
    flats = [g for g in rest if _is_flat(g, H)]
    glyph_strokes = [g for g in rest if g not in flats]
    for f in list(flats):
        # un trait plat qui chevauche un chiffre (barre du 5, du 7…) fait partie du chiffre
        if any(min(f.x1, g.x1) - max(f.x0, g.x0) > .4 * f.w and abs(g.cy - f.cy) < .8 * H for g in glyph_strokes):
            glyph_strokes.append(f)
            flats.remove(f)
    for f in sorted(flats, key=lambda g: g.x0):
        toks.append(Token("minus", "-", f.x0, f.x1, f.cy))
    toks += _number_tokens(glyph_strokes, H, baseline) if glyph_strokes else []
    toks += [Token("slash", "/", s.x0, s.x1, s.cy, 0.9) for s in slashes]
    return sorted(_merge_slashes(toks, H) if slashes else toks, key=lambda t: t.x0)


def _assemble(toks: list[Token], H: float) -> tuple[str, float, list, list]:
    # la réponse est ce qui suit le dernier « = » écrit par l'élève
    last_eq = max((i for i, t in enumerate(toks) if t.kind == "eq"), default=-1)
    toks = toks[last_eq + 1:]
    if not toks:
        return "", 0.0, [], []
    conf = min(t.conf for t in toks)
    out: list[str] = []
    prev: Token | None = None
    for t in toks:
        gap = (t.x0 - prev.x1) if prev else 0
        if t.kind in ("digit", "dot"):
            if prev and prev.kind in ("digit", "dot") and gap < 0.9 * H:
                out.append(t.text)
            else:
                out.append((" " if out and prev and prev.kind != "minus" else "") + t.text)
        elif t.kind == "frac":
            out.append((" " if prev and prev.kind in ("digit",) else "") + t.text)
        elif t.kind == "minus":
            out.append("-" if not out else " - ")
            if out and len(out) > 1:
                conf = min(conf, .4)           # soustraction au milieu : pas une réponse simple
        else:
            conf = min(conf, .3)
        prev = t
    return "".join(out).strip(), conf, [g for t in toks for g in t.glyphs], [p for t in toks for p in t.probs]


def recognize(strokes: list) -> Result:
    S = [Stroke(p) for p in strokes if p]
    if not S:
        return Result(blank=True)
    H = _char_height(S)
    toks = _row(S, H)
    text, conf, glyphs, probs = _assemble(toks, H)
    return Result(text=text, conf=conf, glyphs=glyphs, probs=probs, detail=[(t.kind, t.text, round(t.conf, 2)) for t in toks])
