"""Segmentation d'un mot ou d'une phrase manuscrite (écriture script) : traits -> lettres, accents, espaces.

Chaque lettre est un groupe de traits qui se chevauchent à l'horizontale (le point du i, l'accent d'un é, la barre d'un t
sont donc rattachés à leur lettre). Dans un groupe :
  - le corps = les traits assez grands ; les marques = les petits traits au-dessus (accent, point, tréma) ou au-dessous
    (cédille) du corps ;
  - la nature d'une marque vient de sa forme : point, aigu, grave, circonflexe, tréma (deux points), cédille.
Un petit trait en haut, hors de l'emprise d'une lettre, est une apostrophe. Un grand écart horizontal est une espace.

La lecture libre (texte) combine le classifieur de lettres (ocr/letters.py) et les marques. La vérification guidée par
la réponse attendue est dans ocr/grading_text.py.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from statistics import median

from . import letters
from .glyphs import rasterize
from .segment import Stroke, _char_height, _group

ACCENTED = {  # (lettre, marque) -> caractère
    ("e", "acute"): "é", ("e", "grave"): "è", ("e", "circ"): "ê", ("e", "trema"): "ë",
    ("a", "grave"): "à", ("a", "circ"): "â", ("u", "grave"): "ù", ("u", "circ"): "û", ("u", "trema"): "ü",
    ("o", "circ"): "ô", ("i", "circ"): "î", ("i", "trema"): "ï", ("c", "cedil"): "ç",
}
ACCENT_OF = {v: k for k, v in ACCENTED.items()}          # « é » -> ("e", "acute")
SAME_SHAPE = set("cosuvwxzkpy")                           # lettres dont la majuscule a la même forme : casse selon la taille


@dataclass
class Group:
    kind: str                         # letter | apos | hyphen
    strokes: list                     # tous les traits du groupe (listes de points)
    body: list                        # traits du corps (sans accent ni cédille)
    marks: list = field(default_factory=list)       # [(type, Stroke)]
    x0: float = 0.0
    x1: float = 0.0
    y0: float = 0.0
    y1: float = 0.0
    p_all: dict | None = None         # probabilités par lettre (sans casse) avec tous les traits
    p_body: dict | None = None        # idem avec le corps seul
    p52: object = None                # 52 classes avec tous les traits (pour la casse)

    @property
    def mark_types(self) -> list[str]:
        return [t for t, _ in self.marks]


@dataclass
class TextRead:
    text: str = ""
    conf: float = 0.0
    blank: bool = True
    groups: list = field(default_factory=list)      # lettres et signes, dans l'ordre (sans les espaces)
    spaces: list = field(default_factory=list)      # indices i : espace avant groups[i]
    H: float = 0.0


def _path_len(s: Stroke) -> float:
    return sum(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** .5 for a, b in zip(s.pts, s.pts[1:]))


def mark_type(s: Stroke, H: float, below: bool = False) -> str:
    """Nature d'un petit trait : dot, acute (/), grave (\\), circ (^), cedil, other."""
    if below:
        return "cedil"
    if max(s.w, s.h) < .16 * H:
        return "dot"
    p0, p1 = s.pts[0], s.pts[-1]
    top = min(s.pts, key=lambda p: p[1])
    apex_mid = s.x0 + .25 * s.w < top[0] < s.x1 - .25 * s.w
    ends_low = p0[1] > top[1] + .45 * s.h and p1[1] > top[1] + .45 * s.h
    if len(s.pts) >= 4 and apex_mid and ends_low:
        return "circ"
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    if abs(dx) < .04 * H and abs(dy) < .04 * H:
        return "dot"
    if dx * dy < 0:                    # monte vers la droite : « / »
        return "acute"
    if dx * dy > 0:
        return "grave"
    return "other"


def _classify(strokes: list) -> tuple[dict, object]:
    img = rasterize([s for s in strokes])
    p52 = letters.proba(img)
    return {letters.ALPHABET[i]: float(p52[i] + p52[i + 26]) for i in range(26)}, p52


def _split_group(g: list[Stroke], H: float) -> tuple[list[Stroke], list[tuple[str, Stroke]]]:
    """Corps et marques d'un groupe de traits."""
    big = [s for s in g if s.h >= .38 * H or s.w >= .6 * H]
    if not big or len(big) == len(g):
        return g, []
    top = min(s.y0 for s in big)
    bot = max(s.y1 for s in big)
    body, marks = list(big), []
    for s in g:
        if s in big:
            continue
        if s.cy < top + .05 * H:
            marks.append((mark_type(s, H), s))
        elif s.cy > bot - .05 * H:
            marks.append((mark_type(s, H, below=True), s))
        else:
            body.append(s)
    return body, marks


def _is_small(s: Stroke, H: float) -> bool:
    return s.h < .38 * H and s.w < .6 * H


def _attach_marks(groups: list[list[Stroke]], H: float) -> list[list[Stroke]]:
    """Un petit trait seul (point du i, accent) un peu décalé de sa lettre est rattaché à la lettre voisine la plus proche,
    s'il est au-dessus d'elle. Sinon il reste seul (apostrophe, point)."""
    solo = [g for g in groups if all(_is_small(s, H) for s in g)]
    rest = [g for g in groups if g not in solo]
    if not rest:
        return groups
    for g in solo:
        cx = sum(s.cx for s in g) / len(g)
        cy = sum(s.cy for s in g) / len(g)
        best, bd = None, 1e9
        for r in rest:
            x0, x1 = min(s.x0 for s in r), max(s.x1 for s in r)
            top = min(s.y0 for s in r)
            d = max(x0 - cx, 0, cx - x1)
            if d <= .3 * H and cy < top + .15 * H and d < bd:
                best, bd = r, d
        if best is not None:
            best.extend(g)
            groups = [x for x in groups if x is not g]
    return groups


def segment(strokes: list) -> TextRead:
    S = [Stroke(p) for p in strokes if p and len(p) >= 1]
    if not S:
        return TextRead()
    H = _char_height(S)
    groups: list[Group] = []
    for g in _attach_marks(sorted(_group(S), key=lambda g: min(s.x0 for s in g)), H):
        body, marks = _split_group(g, H)
        bx0, bx1 = min(s.x0 for s in body), max(s.x1 for s in body)
        by0, by1 = min(s.y0 for s in body), max(s.y1 for s in body)
        # un petit trait en haut, hors de l'emprise de la lettre : apostrophe
        kept = []
        for t, m in marks:
            if t != "cedil" and (m.cx > bx1 + .12 * H or m.cx < bx0 - .12 * H):
                groups.append(Group("apos", [m.pts], [m.pts], [], m.x0, m.x1, m.y0, m.y1))
            else:
                kept.append((t, m))
        marks = kept
        # tiret : trait plat et court, au milieu
        if len(body) == 1 and body[0].h < .25 * body[0].w and body[0].w > .2 * H and body[0].w < .9 * H and not marks \
                and body[0].h < .2 * H and (by1 - by0) < .25 * H:
            groups.append(Group("hyphen", [body[0].pts], [body[0].pts], [], bx0, bx1, by0, by1))
            continue
        grp = Group("letter", [s.pts for s in body] + [m.pts for _, m in marks], [s.pts for s in body],
                    marks, bx0, bx1, by0, by1)
        grp.p_all, grp.p52 = _classify(grp.strokes)
        grp.p_body, _ = _classify(grp.body) if marks else (grp.p_all, None)
        groups.append(grp)
    groups.sort(key=lambda g: (g.x0 + g.x1) / 2)
    spaces = []
    for i in range(1, len(groups)):
        if groups[i].x0 - groups[i - 1].x1 > .55 * H:
            spaces.append(i)
    r = TextRead(blank=False, groups=groups, spaces=spaces, H=H)
    r.text, r.conf = read_text(r)
    return r


def _letter_of(g: Group, heights_median: float) -> tuple[str, float]:
    """Caractère lu pour un groupe de lettre : (caractère, confiance)."""
    types = g.mark_types
    p = g.p_all
    best_all = max(p, key=p.get)
    if types and all(t == "dot" for t in types) and len(types) == 1 and best_all in ("i", "j"):
        base, conf = best_all, p[best_all]
        return _case(base, g, heights_median), conf
    accents = [t for t in types if t != "dot"]
    if len(types) == 2 and all(t == "dot" for t in types):
        accents = ["trema"]
    if accents:
        pb = g.p_body
        base = max(pb, key=pb.get)
        if base in ("l", "t") and accents[0] in ("circ", "trema"):
            base = "i"
        ch = ACCENTED.get((base, accents[0]))
        if ch:
            return ch, pb[base]
        return _case(base, g, heights_median), pb[base] * .5      # accent inattendu sur cette lettre : lecture douteuse
    # lecture sans marque : on prend les 52 classes (la casse vient de la forme), sauf formes identiques
    p52 = g.p52
    k = int(p52.argmax())
    ch = letters.ALPHABET[k]
    conf = float(p52[k]) if ch.lower() not in SAME_SHAPE else p.get(ch.lower(), 0.0)
    if ch.lower() in SAME_SHAPE:
        ch = _case(ch.lower(), g, heights_median)
    return ch, conf


def _case(ch: str, g: Group, med: float) -> str:
    """Majuscule si la lettre (de forme identique en majuscule) est nettement plus haute que les autres."""
    if ch in SAME_SHAPE:
        return ch.upper() if med and (g.y1 - g.y0) > 1.45 * med else ch
    return ch


def read_text(r: TextRead) -> tuple[str, float]:
    lets = [g for g in r.groups if g.kind == "letter"]
    med = median([g.y1 - g.y0 for g in lets]) if lets else 0.0
    out, confs = [], []
    for i, g in enumerate(r.groups):
        if i in r.spaces:
            out.append(" ")
        if g.kind == "apos":
            out.append("'")
        elif g.kind == "hyphen":
            out.append("-")
        else:
            ch, c = _letter_of(g, med)
            out.append(ch)
            confs.append(c)
    return "".join(out).strip(), (min(confs) if confs else 0.0)
