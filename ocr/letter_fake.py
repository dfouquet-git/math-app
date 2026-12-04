"""Mots « écrits » à partir de vrais glyphes de lettres (MathWriting) pour tester la lecture de mots.

    strokes = fake_word("chanterons", random.Random(1))

Chaque lettre vient d'un glyphe réel de MathWriting (écriture variée), mis à l'échelle comme une lettre d'un mot (corps de
lettre, hampe, jambage) ; les accents, la cédille et le tréma sont dessinés. Par défaut on prend les glyphes RÉSERVÉS à la
mesure (jamais utilisés à l'entraînement) : ocr.letters.is_holdout."""
from __future__ import annotations

import random
from functools import lru_cache
from pathlib import Path

from . import letters
from .mathwriting import read_ink
from .segment_text import ACCENT_OF

ASC = set("bdfhklt")          # lettres à hampe
DESC = set("gjpqy")           # lettres à jambage
GAP = .18
SPACE = .75


@lru_cache(maxsize=1)
def _index() -> dict:
    out: dict[str, list[Path]] = {}
    if not letters.MW_SYMBOLS.exists():
        return out
    for p in sorted(letters.MW_SYMBOLS.glob("*.inkml")):
        _, ann = read_ink(p)
        lab = ann.get("label", "").strip()
        if len(lab) == 1 and lab in letters.ALPHABET:
            out.setdefault(lab, []).append(p)
    return out


def available() -> bool:
    return bool(_index())


def _glyph(ch: str, rng: random.Random, holdout: bool) -> list:
    files = [p for p in _index()[ch] if letters.is_holdout(p.stem) == holdout] or _index()[ch]
    strokes, _ = read_ink(rng.choice(files))
    return [[(q[0], q[1], q[2]) for q in s] for s in strokes]


def _fit(strokes: list, x: float, base_y: float, height: float) -> tuple[list, float]:
    """Cale un glyphe : hauteur `height`, bas du corps sur base_y, bord gauche en x. Retourne (traits, bord droit)."""
    xs = [p[0] for s in strokes for p in s]
    ys = [p[1] for s in strokes for p in s]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    k = height / max(y1 - y0, 1e-6)
    out = [[(x + (p[0] - x0) * k, base_y - height + (p[1] - y0) * k, p[2]) for p in s] for s in strokes]
    return out, x + (x1 - x0) * k


def _mark(kind: str, cx: float, top: float, H: float, rng: random.Random) -> list:
    j = lambda: rng.uniform(-.02, .02) * H            # noqa: E731
    if kind == "acute":
        return [[(cx - .09 * H + j(), top + .17 * H, 0), (cx + j(), top + .09 * H, 1), (cx + .1 * H + j(), top + .0, 2)]]
    if kind == "grave":
        return [[(cx - .1 * H + j(), top + .0, 0), (cx + j(), top + .09 * H, 1), (cx + .09 * H + j(), top + .17 * H, 2)]]
    if kind == "circ":
        return [[(cx - .12 * H, top + .17 * H, 0), (cx - .06 * H, top + .08 * H, 1), (cx + j(), top, 2),
                 (cx + .06 * H, top + .08 * H, 3), (cx + .12 * H, top + .17 * H, 4)]]
    if kind == "trema":
        return [[(cx - .1 * H, top + .05 * H, 0), (cx - .1 * H + .01, top + .06 * H, 1)],
                [(cx + .1 * H, top + .05 * H, 0), (cx + .1 * H + .01, top + .06 * H, 1)]]
    return []


def fake_word(text: str, rng: random.Random | None = None, H: float = 40.0, x: float = 20.0, y: float = 100.0,
              holdout: bool = False) -> list:
    """Traits d'un mot ou d'une phrase (espaces et accents compris) ; y = ligne de base."""
    rng = rng or random.Random(0)
    strokes: list = []
    cx = x
    for ch in text:
        if ch == " ":
            cx += SPACE * H
            continue
        if ch == "'":
            strokes.append([(cx + .02 * H, y - 1.0 * H, 0), (cx + .05 * H, y - .8 * H, 1)])
            cx += .15 * H
            continue
        if ch == "-":
            strokes.append([(cx, y - .35 * H, 0), (cx + .3 * H, y - .35 * H, 1)])
            cx += .4 * H
            continue
        base, acc = ACCENT_OF.get(ch, (ch, None))
        if base == "ç":
            base = "c"
        lo = base.lower() if base.lower() in letters.ALPHABET else base
        h = H if lo in ASC or ch.isupper() else (1.0 * H if lo in DESC else .6 * H)
        by = y + (.3 * H if lo in DESC else 0)
        gl, right = _fit(_glyph(ch if ch in letters.ALPHABET else base, rng, holdout), cx, by + (0 if lo not in DESC else 0), h if lo not in DESC else 1.0 * H)
        if lo in DESC:                                       # jambage : le corps reste sur la ligne de base
            gl = [[(p[0], p[1] - .0, p[2]) for p in s] for s in gl]
        strokes += gl
        mid = (cx + right) / 2
        if acc == "cedil":
            strokes.append([(mid - .02 * H, y + .02 * H, 0), (mid + .02 * H, y + .12 * H, 1), (mid - .03 * H, y + .2 * H, 2)])
        elif acc:
            strokes += _mark(acc, mid, y - h - .25 * H if lo not in ASC and base != "i" else y - h - .22 * H, H, rng)
        cx = right + GAP * H
    return strokes


def fake_attempt_french(level: str, sheet_no: int, wrong_answers: dict | None = None, seed: int = 3, holdout: bool = False,
                        attempt_id: int = 0):
    """Tentative de français « écrite » : chaque réponse est écrite (glyphes réels) dans son encadré.
    wrong_answers : {(côté, n°): texte écrit à la place de la bonne réponse}. Retourne (ligne de tentative, feuille)."""
    import json

    import subjects
    wrong_answers = wrong_answers or {}
    sheet = subjects.build_sheet("french", level, sheet_no)
    rng = random.Random(seed)
    strokes, zones, boxes = {}, {}, {}
    for side, exs in (("a", sheet.a), ("b", sheet.b)):
        strokes[side], zones[side], boxes[side] = [], {}, {}
        for no, ex in enumerate(exs, 1):
            zy = 100 + (no - 1) * 90
            zones[side][str(no)] = [40, zy, 700, 86]
            bx, by, bw, bh = 500, zy + 6, 250, 76
            boxes[side][str(no)] = [bx, by, bw, bh]
            text = wrong_answers.get((side, no), ex.answer)
            strokes[side] += fake_word(text, rng, H=30.0, x=bx + 10, y=by + 52, holdout=holdout)
    strokes["_zones"], strokes["_boxes"] = zones, boxes
    return {"id": attempt_id, "level": level, "sheet": sheet_no, "subject": "french", "strokes": json.dumps(strokes),
            "only": None, "status": "pending"}, sheet
