"""Auto-test synthétique : on « écrit » les réponses d'une feuille avec une police de traits, avec quelques erreurs
volontaires, puis on vérifie que la reconnaissance et la correction automatique s'en sortent.
Teste la chaîne (segmentation, lecture, comparaison, verdict). Ne mesure PAS la qualité sur l'écriture réelle :
pour cela, voir ocr/evaluate.py."""
from __future__ import annotations

import json
import random

from subjects.math.sheets.builder import build_sheet

from . import stroke_font as sf
from .grading import auto_grade

H = 34


BOX_W, BOX_H = 200, 84


def write_answer(ans: str, zx: float, zy: float, zh: float, rng: random.Random):
    ans = ans.replace(",", ".").replace("−", "-").strip()
    out, x, y = [], zx + 120, zy + zh / 2 - H / 2
    if ans.startswith("-"):
        m, w = sf.minus(x, y + H / 2, H, rng)
        out += m
        x += w + 12
        ans = ans[1:]
    for part in ans.split():
        if "/" in part:
            a, b = part.split("/")
            s, w = sf.fraction(a, b, x, y + H / 2, H, rng)
        else:
            s, w = sf.number(part, x, y, H, rng)
        out += s
        x += w + 16
    return out


def fake_attempt(level: str, sheet_no: int, wrong_answers: dict | None = None, seed: int = 3):
    """wrong_answers: {(côté, n°): texte écrit à la place de la bonne réponse}."""
    wrong_answers = wrong_answers or {}
    sheet = build_sheet(level, sheet_no)
    rng = random.Random(seed)
    strokes, zones, boxes = {}, {}, {}
    for side, exs in (("a", sheet.a), ("b", sheet.b)):
        strokes[side], zones[side], boxes[side] = [], {}, {}
        for no, ex in enumerate(exs, 1):
            zy = 100 + (no - 1) * 110
            zones[side][str(no)] = [40, zy, 700, 100]
            bx, by = 40 + 700 - BOX_W - 4, zy + 100 - BOX_H - 3
            boxes[side][str(no)] = [bx, by, BOX_W, BOX_H]
            # démarche (hors encadré) : chiffres d'un autre calcul, qui ne doivent pas être lus
            strokes[side] += sf.number(str(rng.choice([13, 27, 8])), 90, zy + 8, 28, rng)[0]
            # réponse dans l'encadré, centrée verticalement
            strokes[side] += write_answer(wrong_answers.get((side, no), ex.answer), bx - 120 + 10, by, BOX_H, rng)
    strokes["_zones"] = zones
    strokes["_boxes"] = boxes
    return {"id": 0, "level": level, "sheet": sheet_no, "strokes": json.dumps(strokes), "only": None}, sheet


def run(level: str = "E", sheet_no: int = 1, n_wrong: int = 3, seed: int = 1) -> dict:
    """Retourne {rows:[{side,no,expected,written,truth,read,verdict,ok}], ok_count, total, false_accept}."""
    rng = random.Random(seed)
    sheet = build_sheet(level, sheet_no)
    cells = [(s, i) for s, exs in (("a", sheet.a), ("b", sheet.b)) for i in range(1, len(exs) + 1)]
    wrong_cells = rng.sample(cells, min(n_wrong, len(cells)))
    wrong_ans = {}
    for side, no in wrong_cells:
        ex = (sheet.a if side == "a" else sheet.b)[no - 1]
        wrong_ans[(side, no)] = str(int(ex.value) + rng.choice([1, 2, 3, 7])) if ex.value.denominator == 1 \
            else rng.choice(["1/2", "3/7", "5"])
    att, _ = fake_attempt(level, sheet_no, wrong_ans, seed)
    res = auto_grade(att)
    rows = []
    for side, exs in (("a", sheet.a), ("b", sheet.b)):
        for no, ex in enumerate(exs, 1):
            truth_wrong = (side, no) in wrong_ans
            flagged = no in res["wrong"].get(side, [])
            unsure = no in res["unsure"].get(side, [])
            verdict = "faux" if flagged else "incertain" if unsure else "juste"
            rows.append({"side": side, "no": no, "expected": ex.answer,
                         "written": wrong_ans.get((side, no), ex.answer), "truth": "faux" if truth_wrong else "juste",
                         "read": res["read"].get(side, {}).get(str(no), ""), "verdict": verdict,
                         "ok": verdict == ("faux" if truth_wrong else "juste")})
    return {"rows": rows, "total": len(rows), "ok_count": sum(r["ok"] for r in rows),
            "false_accept": sum(1 for r in rows if r["truth"] == "faux" and r["verdict"] == "juste"),
            "undecided": sum(1 for r in rows if r["verdict"] == "incertain")}
