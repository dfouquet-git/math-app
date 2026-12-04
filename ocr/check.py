"""Inspection d'une tentative : écriture (SVG), lecture OCR, réponse attendue, verdict, décision finale."""
from __future__ import annotations

import json

import subjects

from .grading import assess, guided_text, ink_by_exercise
from .segment import recognize


def strokes_svg(strokes: list, zone: list, height: int = 70) -> str:
    """Encre d'un exercice en SVG, mise à l'échelle sur la hauteur voulue."""
    pts = [p for st in strokes for p in st]
    if not pts:
        return '<span style="color:#94a3b8">(vide)</span>'
    x0, x1 = min(p[0] for p in pts) - 6, max(p[0] for p in pts) + 6
    y0, y1 = min(p[1] for p in pts) - 6, max(p[1] for p in pts) + 6
    w, h = x1 - x0, y1 - y0
    k = min(height / h, 260 / w, 1.2)
    paths = []
    for st in strokes:
        d = " ".join(("M" if i == 0 else "L") + f"{(p[0] - x0) * k:.1f},{(p[1] - y0) * k:.1f}" for i, p in enumerate(st))
        if len(st) == 1:
            d += " l.1,.1"
        paths.append(f'<path d="{d}" fill="none" stroke="#111" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>')
    return f'<svg width="{w * k:.0f}" height="{h * k:.0f}" style="background:#fff;border:1px solid #e2e8f0">{"".join(paths)}</svg>'


def inspect_attempt(attempt) -> list[dict]:
    """Une ligne par exercice. `final` : décision enregistrée (« faux »/« juste ») si la feuille est notée."""
    strokes = json.loads(attempt["strokes"])
    zones = strokes.get("_zones")
    if not zones:
        return []
    subj = attempt["subject"] if "subject" in attempt.keys() else "math"
    sheet = subjects.build_sheet(subj, attempt["level"], attempt["sheet"])
    only = json.loads(attempt["only"]) if attempt["only"] else None
    graded = attempt["status"] == "graded"
    final_wrong = json.loads(attempt["wrong"]) if graded else {}
    col = lambda k: attempt[k] if k in attempt.keys() else None   # noqa: E731 - dict ou sqlite3.Row
    final_tri = json.loads(col("tri") or "{}") if graded else {}
    truth = (json.loads(col("auto")).get("truth") or {}) if col("auto") else {}
    rows = []
    for side, exs in (("a", sheet.a), ("b", sheet.b)):
        zs = zones.get(side) or {}
        if not zs:
            continue
        per = ink_by_exercise(strokes, side)
        for no, ex in enumerate(exs, 1):
            if only is not None and no not in (only.get(side) or []):
                continue
            ink = per.get(str(no), [])
            final = None
            if graded:
                final = ("faux" if no in (final_wrong.get(side) or []) else
                         "non réduit" if no in (final_tri.get(side) or []) else "juste")
            if subj == "math":
                r = recognize(ink)
                v = assess(r, ex)
                ocr = {"correct": "juste", "wrong": "faux", "unsure": "incertain", "tri": "non réduit"}[v]
                read, raw, conf = guided_text(r, ex) or "(rien)", r.text or "(rien)", r.conf
                detail = " ".join(f"{k}:{t}({c})" for k, t, c in r.detail)
            else:                              # français : lettres, vérification guidée par la bonne réponse
                from .grading_text import assess_text
                a = ({"read": "", "state": "unsure", "guided": "", "ps": []} if ex.kind == "dictee"   # phrases entières : non lues
                     else assess_text(ink, ex.accepted))
                ocr = {"ok": "juste", "unsure": "incertain", "bad": "faux", "blank": "faux"}[a["state"]]
                read, raw = a["guided"] or "(rien)", a["read"] or "(rien)"
                conf = min(a["ps"]) if a["ps"] else 0.0
                detail = f"marge {a.get('margin')}" if a.get("margin") is not None else ""
            rows.append({"side": side, "no": no, "expected": ex.answer, "read": read, "raw": raw, "conf": conf,
                         "ocr": ocr, "final": final, "validated": (truth.get(side) or {}).get(str(no)), "svg": strokes_svg(ink, zs[str(no)]),
                         "detail": detail,
                         "disagree": final is not None and ocr != "incertain" and ocr != final})
    return rows
