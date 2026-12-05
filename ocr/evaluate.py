"""Mesure de la reconnaissance sur l'écriture réelle, à partir des feuilles validées à la main par l'admin.

    python -m ocr.evaluate              # jeu de mesure : tentatives validées par l'admin, id % 5 == 0
    python -m ocr.evaluate --all        # toutes les validées (optimiste : le modèle a pu s'entraîner dessus)
    python -m ocr.evaluate --show 20    # liste les 20 premiers désaccords
    python -m ocr.evaluate --export data/golden.jsonl

Vérité terrain = décision de l'admin : un numéro non coché × est juste (réponse attendue connue), un numéro coché
est faux. On relance la reconnaissance ACTUELLE sur les traits stockés, donc la mesure suit les ré-entraînements.

Indicateurs :
  lecture exacte   parmi les exercices justes : la lecture == réponse attendue          (objectif >= 95 %)
  fausse acceptation  OCR dit « juste » alors que l'admin a mis faux                      (objectif ~ 0 %)
  fausse erreur    OCR dit « faux » alors que l'admin a mis juste                         (à minimiser)
  automatisation   part des exercices tranchés sans l'admin (juste ou faux, pas incertain)
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict

from subjects.math.sheets.builder import build_sheet

from . import classifier
from .grading import ink_by_exercise, verdict
from .segment import recognize

TARGET_READ = 0.95


def answer_kind(ans: str) -> str:
    a = ans.replace("−", "-")
    if "/" in a:
        k = "mixte" if " " in a.strip().lstrip("-") else "fraction"
    elif "," in a or "." in a:
        k = "décimal"
    else:
        k = "entier"
    return k + (" négatif" if a.startswith("-") else "")


def labelled_attempts(rows, holdout_only: bool = True):
    """Tentatives validées par l'admin, avec zones d'exercices."""
    for r in rows:
        if r["status"] != "graded" or not r["auto"] or not r["strokes"]:
            continue
        if (r["subject"] if "subject" in r.keys() else "math") != "math":
            continue                                   # les lettres se mesurent avec ocr.evaluate_text
        if json.loads(r["auto"]).get("by") != "admin":
            continue
        if holdout_only and r["id"] % classifier.HOLDOUT_MOD != 0:
            continue
        if not json.loads(r["strokes"]).get("_zones"):
            continue
        yield r


def evaluate(rows, holdout_only: bool = True) -> dict:
    stats = {"n": 0, "n_attempts": 0, "correct": 0, "read_ok": 0, "wrong": 0,
             "false_accept": 0, "false_error": 0, "undecided": 0, "bad": []}
    by_kind: dict[str, list[int]] = defaultdict(lambda: [0, 0])      # kind -> [lus exactement, total justes]
    for r in labelled_attempts(rows, holdout_only):
        stats["n_attempts"] += 1
        strokes = json.loads(r["strokes"])
        zones = strokes["_zones"]
        admin_wrong = json.loads(r["wrong"])
        for sd, nums in json.loads(r["tri"] or "{}").items():        # △ : à corriger, compte comme une erreur
            admin_wrong[sd] = list(admin_wrong.get(sd, [])) + list(nums)
        only = json.loads(r["only"]) if r["only"] else None
        sheet = build_sheet(r["level"], r["sheet"], at=r["created_at"] if "created_at" in r.keys() else None)
        for side, exs in (("a", sheet.a), ("b", sheet.b)):
            if not zones.get(side):
                continue
            per = ink_by_exercise(strokes, side)
            for no, ex in enumerate(exs, 1):
                if only is not None and no not in (only.get(side) or []):
                    continue
                res = recognize(per.get(str(no), []))
                v = verdict(res.text, res.conf, res.blank, ex)
                truth_wrong = no in (admin_wrong.get(side) or [])
                stats["n"] += 1
                if v == "unsure":
                    stats["undecided"] += 1
                if truth_wrong:
                    stats["wrong"] += 1
                    if v == "correct":
                        stats["false_accept"] += 1
                        stats["bad"].append((r["id"], side, no, "FAUSSE ACCEPTATION", ex.answer, res.text, res.conf))
                else:
                    stats["correct"] += 1
                    k = answer_kind(ex.answer)
                    by_kind[k][1] += 1
                    if v == "correct":
                        stats["read_ok"] += 1
                        by_kind[k][0] += 1
                    else:
                        if v == "wrong":
                            stats["false_error"] += 1
                        stats["bad"].append((r["id"], side, no, {"wrong": "faux", "tri": "non réduit"}.get(v, "incertain"),
                                             ex.answer, res.text, res.conf))
    stats["by_kind"] = dict(by_kind)
    return stats


def pct(a: int, b: int) -> str:
    return f"{100 * a / b:5.1f} %" if b else "   n/a"


def report(s: dict, show: int = 0) -> bool:
    if not s["n"]:
        print("Aucun exercice mesurable : il faut des feuilles validées à la main par l'admin (les feuilles notées "
              "automatiquement ne comptent pas), avec id % 5 == 0 sauf option --all.")
        return False
    print(f"{s['n']} exercices dans {s['n_attempts']} tentatives  (justes : {s['correct']}, faux : {s['wrong']})")
    print(f"  lecture exacte      {pct(s['read_ok'], s['correct'])}   (objectif >= {TARGET_READ:.0%})")
    print(f"  fausse acceptation  {pct(s['false_accept'], s['wrong'])}   ({s['false_accept']} cas, objectif ~ 0)")
    print(f"  fausse erreur       {pct(s['false_error'], s['correct'])}")
    print(f"  automatisation      {pct(s['n'] - s['undecided'], s['n'])}   (le reste va à l'admin)")
    print("  par type de réponse :")
    for k, (ok, tot) in sorted(s["by_kind"].items()):
        print(f"    {k:<18} {pct(ok, tot)}  ({ok}/{tot})")
    for b in s["bad"][:show]:
        print("   ", *b[:6], f"conf={b[6]:.2f}")
    ok = s["correct"] > 0 and s["read_ok"] / s["correct"] >= TARGET_READ and s["false_accept"] == 0
    print("=> " + ("Objectif atteint : la correction automatique peut être laissée active."
                   if ok else "Objectif non atteint : garder la relecture admin des feuilles notées automatiquement."))
    return ok


def export(rows, path: str, holdout_only: bool) -> int:
    n = 0
    with open(path, "w", encoding="utf-8") as f:
        for r in labelled_attempts(rows, holdout_only):
            f.write(json.dumps({"id": r["id"], "level": r["level"], "sheet": r["sheet"], "only": r["only"],
                                "wrong": json.loads(r["wrong"]), "strokes": json.loads(r["strokes"])},
                               separators=(",", ":")) + "\n")
            n += 1
    return n


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--all", action="store_true", help="inclure aussi les tentatives d'entraînement")
    ap.add_argument("--show", type=int, default=10, help="nombre de désaccords à lister")
    ap.add_argument("--export", metavar="FICHIER", help="écrire les tentatives validées en JSONL")
    a = ap.parse_args(argv)
    from core import db
    db.init()
    rows = db.q("SELECT * FROM attempts ORDER BY id")
    if a.export:
        print(f"{export(rows, a.export, not a.all)} tentatives exportées")
        return 0
    return 0 if report(evaluate(rows, not a.all), a.show) else 1


if __name__ == "__main__":
    sys.exit(main())
