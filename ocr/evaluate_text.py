"""Mesure de l'OCR de lettres sur l'écriture réelle, à partir des feuilles de français validées à la main par l'admin.

    python -m ocr.evaluate_text            # tentatives de français validées (id % 5 == 0 : jeu de mesure), écrit data/letters_eval.json
    python -m ocr.evaluate_text --all      # toutes les tentatives validées (optimiste : le modèle a pu s'entraîner dessus)

Vérité terrain = décision de l'admin : un numéro non coché × est juste (la bonne réponse est écrite), un numéro coché est faux.
On relance la lecture ACTUELLE sur les traits stockés, donc la mesure suit les ré-entraînements.

  ok_correct   « ok » alors que l'admin a mis juste            (confirmations utiles)
  false_ok     « ok » alors que l'admin a mis faux             (objectif : ~0)
  false_bad    « bad » alors que l'admin a mis juste           (objectif : ≤ 5 % des justes)
  read_exact   lecture libre == bonne réponse, parmi les justes (objectif ≥ 95 % avant d'automatiser)
Le rouge n'est affiché en validation que si `trusted` est vrai : au moins 100 réponses mesurées, false_ok ≤ 2 % des
fausses et false_bad ≤ 5 % des justes.
"""
from __future__ import annotations

import json
import sys

from core import db

from .grading import ink_by_exercise
from .grading_text import EVAL_FILE, assess_text, _sheet_and_ink
from .letters import HOLDOUT_MOD

MIN_N = 100


def evaluate(rows, holdout_only: bool = True) -> dict:
    s = {"n": 0, "correct": 0, "wrong": 0, "ok_correct": 0, "false_ok": 0, "false_bad": 0, "read_exact": 0, "unsure": 0}
    for r in rows:
        if r["subject"] == "math" or r["status"] != "graded":
            continue
        if json.loads(r["auto"] or "{}").get("by") != "admin":
            continue
        if holdout_only and r["id"] % HOLDOUT_MOD != 0:
            continue
        sheet, strokes, only = _sheet_and_ink(r)
        if sheet is None:
            continue
        wrong = json.loads(r["wrong"] or "{}")
        tri = json.loads(r["tri"] or "{}")
        for side, exs in (("a", sheet.a), ("b", sheet.b)):
            per = ink_by_exercise(strokes, side)
            for no, ex in enumerate(exs, 1):
                if only is not None and no not in (only.get(side) or []):
                    continue
                ink = per.get(str(no), [])
                is_wrong = no in (wrong.get(side) or []) or no in (tri.get(side) or [])
                a = assess_text(ink, ex.accepted)
                s["n"] += 1
                if is_wrong:
                    s["wrong"] += 1
                    s["false_ok"] += a["state"] == "ok"
                else:
                    s["correct"] += 1
                    s["ok_correct"] += a["state"] == "ok"
                    s["false_bad"] += a["state"] == "bad"
                    s["read_exact"] += a["read"].strip().lower() == ex.answer.lower()
                s["unsure"] += a["state"] == "unsure"
    s["trusted"] = bool(s["n"] >= MIN_N and s["false_ok"] <= 0.02 * max(1, s["wrong"])
                        and s["false_bad"] <= 0.05 * max(1, s["correct"]))
    return s


def main() -> None:
    allr = "--all" in sys.argv
    s = evaluate(db.q("SELECT * FROM attempts ORDER BY id"), holdout_only=not allr)
    if not allr:
        EVAL_FILE.parent.mkdir(parents=True, exist_ok=True)
        EVAL_FILE.write_text(json.dumps(s, indent=1), encoding="utf-8")
    pct = lambda a, b: f"{100 * a / b:.1f} %" if b else "n/a"      # noqa: E731
    print(f"réponses mesurées : {s['n']} ({s['correct']} justes, {s['wrong']} fausses)")
    print(f"  confirmées « ok » parmi les justes : {pct(s['ok_correct'], s['correct'])}")
    print(f"  lecture libre exacte parmi les justes : {pct(s['read_exact'], s['correct'])}   (objectif ≥ 95 %)")
    print(f"  fausses acceptations (ok alors que faux) : {s['false_ok']}")
    print(f"  faux rouges (bad alors que juste) : {s['false_bad']}")
    print(f"  rouge affiché en validation : {'oui' if s['trusted'] else 'non (mesure insuffisante ou trop de faux rouges)'}")


if __name__ == "__main__":
    main()
