"""Logique métier de l'étude : feuille du jour, soumission, correction, boucle de reprise."""
from __future__ import annotations

import json
import os
from datetime import date

from . import clock, db
from .progression import go_back, judge_day, score_from_errors
import subjects


# Colonnes des listes. L'écriture (strokes, ~300 Ko par feuille) n'en fait pas partie : la télécharger pour de simples
# listes avait épuisé le transfert mensuel de Neon. Elle se lit feuille par feuille avec attempt().
COLUMNS = ("id", "user_id", "level", "sheet", "kind", "parent_id", "day", "seconds", "status", "wrong", "score",
           "needs_redo", "redone_by", "only", "created_at", "tri", "subject", "auto")
LIGHT = ", ".join(COLUMNS)
LIGHT_A = ", ".join(f"a.{c}" for c in COLUMNS)

_strokes: dict[tuple, str] = {}       # l'écriture d'une feuille remise ne change jamais : gardée en mémoire
_STROKES_MAX = 100


def attempt(attempt_id: int) -> dict | None:
    """Une tentative complète (avec l'écriture, la correction au stylet et la lecture OCR)."""
    row = db.q1(f"SELECT {LIGHT_A}, a.marks_ink, u.display_name FROM attempts a "
                "JOIN users u ON u.id=a.user_id WHERE a.id=?", attempt_id)
    if row is None:
        return None
    key = (db.database_url() or str(db.db_path()), row["id"], row["user_id"], row["created_at"])
    if key not in _strokes:
        if len(_strokes) >= _STROKES_MAX:
            _strokes.pop(next(iter(_strokes)))
        _strokes[key] = db.q1("SELECT strokes FROM attempts WHERE id=?", attempt_id)["strokes"]
    return {**dict(row), "strokes": _strokes[key]}


def today() -> str:
    return clock.today().isoformat()


def _ocr_tools(subject: str):
    """(lectures confirmées, fusion des lectures validées, apprentissage) de l'OCR de la matière : chiffres pour les maths,
    lettres pour le français."""
    from ocr.grading import merge_truth
    if subject == "math":
        from ocr.grading import confirmed_reads, harvest
        return confirmed_reads, merge_truth, lambda a, wrong, truth, only_truth=False: harvest(a, wrong, truth, only_truth=only_truth)
    if subject == "calli":                           # calligraphie : rien à lire, chaque case juste est une lettre apprise
        from ocr.grading_text import harvest_calli
        return (lambda a, wrong, tri: {}), merge_truth, lambda a, wrong, truth, only_truth=False: harvest_calli(a, wrong)
    from ocr.grading_text import confirmed_reads_text, harvest_text
    return confirmed_reads_text, merge_truth, lambda a, wrong, truth, only_truth=False: harvest_text(a, truth or {})


def _subj(u) -> str:
    """Matière d'un utilisateur « vu » par une matière (voir user()) ; maths par défaut."""
    return u["subject"] if "subject" in u.keys() else "math"


def progress_of(uid: int, subject: str = "math") -> dict:
    """Progression d'un élève dans une matière : {level, next_sheet, start_sheet, slow_days}. Les maths sont dans la
    table users ; les autres matières dans progress (créée au premier accès, au premier niveau)."""
    if subject == "math":
        u = db.q1("SELECT level, next_sheet, start_sheet, slow_days FROM users WHERE id=?", uid)
        return dict(u)
    r = db.q1("SELECT level, next_sheet, start_sheet, slow_days FROM progress WHERE user_id=? AND subject=?", uid, subject)
    if r is None:
        db.run("INSERT INTO progress(user_id, subject, level, next_sheet, start_sheet, slow_days) VALUES(?,?,?,?,?,?)",
               uid, subject, subjects.get(subject).levels[0], 1, 1, 0)
        r = db.q1("SELECT level, next_sheet, start_sheet, slow_days FROM progress WHERE user_id=? AND subject=?", uid, subject)
    return dict(r)


def set_progress(uid: int, subject: str = "math", **fields) -> None:
    """Met à jour level / next_sheet / start_sheet / slow_days d'une matière."""
    if not fields:
        return
    progress_of(uid, subject)                         # crée la ligne au besoin
    table, where, args = ("users", "id=?", (uid,)) if subject == "math" else ("progress", "user_id=? AND subject=?", (uid, subject))
    sets = ", ".join(f"{k}=?" for k in fields)
    db.run(f"UPDATE {table} SET {sets} WHERE {where}", *fields.values(), *args)


def user_subjects(uid: int) -> list[str]:
    """Matières actives de l'élève (les maths si rien n'est configuré)."""
    r = db.q1("SELECT subjects FROM users WHERE id=?", uid)
    out = [s for s in ((r["subjects"] if r else "math") or "math").split(",") if s in subjects.KEYS]
    return out or ["math"]


def user(uid: int, subject: str = "math") -> dict:
    """Utilisateur avec la progression (level, next_sheet, start_sheet, slow_days) de la matière demandée."""
    row = db.q1("SELECT * FROM users WHERE id=?", uid)
    if row is None:
        return None
    u = dict(row)
    u.update(progress_of(uid, subject))
    u["subject"] = subject
    return u


def pending_redos(uid: int, subject: str | None = None):
    """Feuilles corrigées avec des erreurs que l'élève n'a pas encore refaites (d'une matière, ou de toutes)."""
    if subject:
        return db.q(f"SELECT {LIGHT} FROM attempts WHERE user_id=? AND subject=? AND status='graded' AND needs_redo=1 "
                    "AND redone_by IS NULL ORDER BY id", uid, subject)
    return db.q(f"SELECT {LIGHT} FROM attempts WHERE user_id=? AND status='graded' AND needs_redo=1 "
                "AND redone_by IS NULL ORDER BY id", uid)


def main_attempts_on(uid: int, day: str, subject: str | None = None):
    if subject:
        return db.q(f"SELECT {LIGHT} FROM attempts WHERE user_id=? AND day=? AND kind='main' AND subject=? ORDER BY id",
                    uid, day, subject)
    return db.q(f"SELECT {LIGHT} FROM attempts WHERE user_id=? AND day=? AND kind='main' ORDER BY id", uid, day)


def daily_target(u) -> int:
    return daily_target_for(u["level"], u["next_sheet"], _subj(u))


def sheets_done_today(u) -> int:
    return len(main_attempts_on(u["id"], today(), _subj(u)))


def submit_main(u, level: str, sheet: int, seconds: int, strokes: dict) -> str:
    """Enregistre la feuille, avance le pointeur ; à la dernière feuille du jour, juge le temps."""
    subj = _subj(u)
    spec = subjects.get(subj)
    aid = db.run("INSERT INTO attempts(user_id,level,sheet,kind,day,seconds,strokes,subject,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                 u["id"], level, sheet, "main", today(), int(seconds), db.dumps(strokes), subj, db.now())
    auto_correct(aid)
    lvl, nxt = spec.advance(level, sheet)
    set_progress(u["id"], subj, level=lvl, next_sheet=nxt)
    u2 = user(u["id"], subj)
    msg = ""
    done = main_attempts_on(u["id"], today(), subj)
    if len(done) == daily_target_for(level, sheet, subj):
        _, info = spec.block_of(level, sheet)
        total = sum(a["seconds"] for a in done)
        v = judge_day(total, len(done), info["tmin"], info["tmax"], u2["slow_days"])
        set_progress(u["id"], subj, slow_days=v.slow_days)
        msg = v.message
        if v.go_back:
            lvl2, s2 = go_back(u2["level"], u2["next_sheet"], u2["start_sheet"] if u2["level"] == spec.levels[0] else 1)
            set_progress(u["id"], subj, level=lvl2, next_sheet=s2)
    return msg


def daily_target_for(level: str, sheet: int, subject: str = "math") -> int:
    spec = subjects.get(subject)
    _, info = spec.block_of(level, sheet)
    return spec.sheets_per_day(info["tmin"], info["tmax"])


def submit_redo(u, parent, seconds: int, strokes: dict) -> None:
    only = merge_marks(json.loads(parent["wrong"]), json.loads(parent["tri"] or "{}"))   # × et △ sont à refaire
    rid = db.run("INSERT INTO attempts(user_id,level,sheet,kind,parent_id,day,seconds,strokes,only,subject,created_at)"
                 " VALUES(?,?,?,?,?,?,?,?,?,?,?)", u["id"], parent["level"], parent["sheet"], "redo", parent["id"],
                 today(), int(seconds), db.dumps(strokes), db.dumps(only), parent["subject"], db.now())
    db.run("UPDATE attempts SET redone_by=? WHERE id=?", rid, parent["id"])
    auto_correct(rid)


def auto_correct(attempt_id: int) -> str:
    """Lecture OCR de la tentative. Tout est clair -> note enregistrée ; sinon la proposition est gardée pour
    l'admin (numéros faux pré-cochés, numéros incertains en pointillés). Retourne 'graded' | 'review' | 'manual'."""
    if os.environ.get("MATH_AUTO_GRADE", "0") != "1":
        return "manual"
    a = attempt(attempt_id)
    if a["subject"] != "math":                          # l'OCR automatique ne lit que les chiffres pour l'instant
        return "manual"
    try:
        from ocr.grading import auto_grade
        prop = auto_grade(a)
    except Exception as e:  # noqa: BLE001 - l'OCR ne doit jamais bloquer l'élève
        db.run("UPDATE attempts SET auto=? WHERE id=?", db.dumps({"error": str(e)[:200]}), attempt_id)
        return "manual"
    if prop is None:
        return "manual"
    db.run("UPDATE attempts SET auto=? WHERE id=?", db.dumps(prop), attempt_id)
    if not any(prop["unsure"].values()):
        grade(attempt_id, prop["wrong"], learn=False, tri=prop.get("tri"))
        return "graded"
    return "review"


def merge_marks(*ds: dict) -> dict:
    out: dict[str, list[int]] = {}
    for d in ds:
        for k, v in (d or {}).items():
            out[k] = sorted(set(out.get(k, [])) | set(v))
    return {k: v for k, v in out.items() if v}


def _save_marks(attempt_id: int, marks_ink: dict | None) -> None:
    """Traits rouges de la correction manuscrite (None = ne rien changer ; vide = effacer)."""
    if marks_ink is None:
        return
    has = any(marks_ink.get(s) for s in ("a", "b"))
    db.run("UPDATE attempts SET marks_ink=? WHERE id=?", db.dumps(marks_ink) if has else None, attempt_id)


def grade(attempt_id: int, wrong: dict, learn: bool = True, tri: dict | None = None, marks_ink: dict | None = None) -> None:
    """Validation (auto ou admin) : numéros faux (×) et numéros justes mais pas assez réduits (△), par page.
    Les deux sont à refaire le lendemain et comptent dans la note."""
    tri = {k: sorted(set(v) - set(wrong.get(k, []))) for k, v in (tri or {}).items()}
    tri = {k: v for k, v in tri.items() if v}
    n = sum(len(v) for v in wrong.values()) + sum(len(v) for v in tri.values())
    a = attempt(attempt_id)
    if learn and a["status"] == "pending":
        prop = json.loads(a["auto"]) if a["auto"] else {}
        prop["by"] = "admin"                       # vérité terrain pour la mesure de l'OCR (ocr/evaluate.py)
        confirmed, merge, learn_from = _ocr_tools(a["subject"])
        try:                                       # justes lus exactement : lectures déjà confirmées (Contrôle OCR)
            merge(prop, confirmed(a, wrong, tri))
        except Exception:  # noqa: BLE001
            pass
        db.run("UPDATE attempts SET auto=? WHERE id=?", db.dumps(prop), attempt_id)
        try:
            learn_from(a, wrong, prop.get("truth"))
        except Exception:  # noqa: BLE001
            pass
    clean = {k: sorted(v) for k, v in wrong.items() if v}
    db.run("UPDATE attempts SET status='graded', wrong=?, tri=?, score=?, needs_redo=? WHERE id=?",
           db.dumps(clean), db.dumps(tri), score_from_errors(n), 1 if n else 0, attempt_id)
    _save_marks(attempt_id, marks_ink)


def journal_entries(rows) -> list[dict]:
    """Journal : une entrée par étude (les reprises de correction ne sont pas listées), avec la note de la première
    correction ; « clean » dès que la feuille est sans erreur, d'emblée ou après ses reprises. Une feuille refaite à
    cause d'un temps trop long est une nouvelle étude : elle réapparaît avec sa propre note."""
    by_id = {r["id"]: r for r in rows}
    out = []
    for r in rows:
        if r["kind"] != "main":
            continue
        last = r
        while last["redone_by"] in by_id:
            last = by_id[last["redone_by"]]
        out.append({**dict(r), "clean": last["status"] == "graded" and not last["needs_redo"]})
    return out


def score_chain(attempt_id: int | None) -> list[int]:
    """Notes successives d'une feuille : 1re correction, puis chaque reprise, jusqu'à la tentative donnée (comprise
    si elle est déjà notée). Ex. [80, 90, 100]."""
    chain: list[int] = []
    cur = db.q1(f"SELECT {LIGHT} FROM attempts WHERE id=?", attempt_id) if attempt_id else None
    while cur:
        if cur["status"] == "graded" and cur["score"] is not None:
            chain.append(cur["score"])
        cur = db.q1(f"SELECT {LIGHT} FROM attempts WHERE id=?", cur["parent_id"]) if cur["parent_id"] else None
    return chain[::-1]


def streak(uid: int, ref: str | None = None) -> dict:
    """Jours d'étude consécutifs. La série reste vivante tant qu'on n'a pas manqué un jour entier : si l'élève n'a
    pas encore étudié aujourd'hui, elle compte jusqu'à hier. -> {days, today (étudié aujourd'hui), best}"""
    from datetime import timedelta
    days = sorted({r["day"] for r in db.q("SELECT DISTINCT day FROM attempts WHERE user_id=?", uid)})
    cur = date.fromisoformat(ref) if ref else clock.today()
    have = {date.fromisoformat(d) for d in days}
    studied_today = cur in have
    d = cur if studied_today else cur - timedelta(days=1)
    n = 0
    while d in have:
        n += 1
        d -= timedelta(days=1)
    best = run = 0
    prev = None
    for d in sorted(have):
        run = run + 1 if prev and (d - prev).days == 1 else 1
        best, prev = max(best, run), d
    return {"days": n, "today": studied_today, "best": best}


def level_progress(u) -> dict:
    """Feuilles complétées dans le niveau actuel (sur le nombre de feuilles du niveau de la matière)."""
    total = subjects.get(_subj(u)).sheets_per_level
    return {"level": u["level"], "done": max(0, min(total, u["next_sheet"] - 1)), "total": total}


def pending_grading():
    return db.q(f"SELECT {LIGHT_A}, u.display_name FROM attempts a JOIN users u ON u.id=a.user_id "
                "WHERE a.status='pending' ORDER BY a.id")


def history(uid: int, subject: str | None = None):
    if subject:
        return db.q(f"SELECT {LIGHT} FROM attempts WHERE user_id=? AND subject=? ORDER BY day, id", uid, subject)
    return db.q(f"SELECT {LIGHT} FROM attempts WHERE user_id=? ORDER BY day, id", uid)


def _range_label(items, subject: str = "math") -> str:
    """[(niveau, feuille)] -> « G85 - G96 » (un libellé par niveau)."""
    by: dict[str, list[int]] = {}
    for lvl, n in items:
        by.setdefault(lvl, []).append(n)
    code = subjects.get(subject).sheet_code
    out = []
    for lvl, ns in by.items():
        lo, hi = min(ns), max(ns)
        out.append(code(lvl, lo) if lo == hi else f"{code(lvl, lo)} - {code(lvl, hi)}")
    return ", ".join(out)


def last_corrections(uid: int, limit: int = 3, subject: str | None = None) -> list[dict]:
    """Dernières études corrigées avec au moins une marque : numéro, réponse lue (texte), marque × ou △."""
    out = []
    q, args = ("AND subject=? ", (uid, subject, limit)) if subject else ("", (uid, limit))
    for a in db.q(f"SELECT {LIGHT} FROM attempts WHERE user_id=? " + q + "AND status='graded' AND needs_redo=1 "
                  "ORDER BY id DESC LIMIT ?", *args):
        wrong, tri = json.loads(a["wrong"]), json.loads(a["tri"] or "{}")
        read = (json.loads(a["auto"]).get("read") or {}) if a["auto"] else {}
        rows = []
        for side in ("a", "b"):
            for no in sorted(set(wrong.get(side, [])) | set(tri.get(side, []))):
                rows.append({"no": f"{side}{no}", "read": (read.get(side) or {}).get(str(no), ""),
                             "mark": "×" if no in wrong.get(side, []) else "△"})
        out.append({"code": subjects.code(a["subject"], a["level"], a["sheet"]) + (" (reprise)" if a["kind"] == "redo" else ""),
                    "score": a["score"], "rows": rows})
    return out


def submitted_label(uid: int, subject: str = "math") -> str:
    """Feuilles en attente de notation par l'admin, ex. « G85 - G96 »."""
    rows = db.q("SELECT level, sheet FROM attempts WHERE user_id=? AND subject=? AND status='pending'", uid, subject)
    return _range_label([(r["level"], r["sheet"]) for r in rows], subject)


def upcoming_label(u, extra: bool = False) -> str:
    """Feuilles restant à faire aujourd'hui, ex. « G97 - G98 » (extra : une séance de plus, objectif déjà atteint)."""
    left = daily_target(u) - sheets_done_today(u)
    if left <= 0:
        if not extra:
            return ""
        left = daily_target(u)
    subj = _subj(u)
    last = min(subjects.get(subj).sheets_per_level, u["next_sheet"] + left - 1)
    return _range_label([(u["level"], n) for n in range(u["next_sheet"], last + 1)], subj)


def validate_readings(attempt_id: int, truth: dict) -> int:
    """Lectures manuscrit -> texte validées à la main (Contrôle OCR) : mémorisées et apprises par l'OCR.
    Ne touche ni à la note, ni aux × / △, ni aux corrections de l'élève. Retourne le nombre de chiffres appris."""
    a = attempt(attempt_id)
    prop = json.loads(a["auto"]) if a["auto"] else {}
    t = prop.setdefault("truth", {})
    for side, d in truth.items():
        t.setdefault(side, {}).update(d)
    db.run("UPDATE attempts SET auto=? WHERE id=?", db.dumps(prop), attempt_id)
    try:
        return _ocr_tools(a["subject"])[2](a, {}, prop["truth"], only_truth=True)
    except Exception:  # noqa: BLE001
        return 0


def confirm_correct_reads(attempt_id: int) -> int:
    """Feuille déjà notée : confirme les lectures OCR identiques à la bonne réponse sur les exercices justes.
    Retourne le nombre de lectures nouvellement confirmées."""
    confirmed_reads, merge_truth, learn_from = _ocr_tools(db.q1("SELECT subject FROM attempts WHERE id=?", attempt_id)["subject"])
    a = attempt(attempt_id)
    if a["status"] != "graded":
        return 0
    prop = json.loads(a["auto"]) if a["auto"] else {}
    before = sum(len(v) for v in prop.get("truth", {}).values())
    merge_truth(prop, confirmed_reads(a, json.loads(a["wrong"] or "{}"), json.loads(a["tri"] or "{}")))
    db.run("UPDATE attempts SET auto=? WHERE id=?", db.dumps(prop), attempt_id)
    n = sum(len(v) for v in prop.get("truth", {}).values()) - before
    try:
        learn_from(a, {}, prop["truth"], only_truth=True)
    except Exception:  # noqa: BLE001
        pass
    return n


def regrade(attempt_id: int, wrong: dict, tri: dict | None = None, truth: dict | None = None,
            marks_ink: dict | None = None) -> None:
    """Corrige à la main la décision d'une tentative (en attente ou déjà notée), par ex. depuis « Contrôle OCR ».
    Si une feuille jusque-là sans erreur reçoit des erreurs, l'élève devra refaire ces numéros."""
    a = attempt(attempt_id)
    if truth:                                   # lectures validées à la main : mémorisées (et apprises par l'OCR)
        prop = json.loads(a["auto"]) if a["auto"] else {}
        t = prop.setdefault("truth", {})
        for side, d in truth.items():
            t.setdefault(side, {}).update(d)
        db.run("UPDATE attempts SET auto=? WHERE id=?", db.dumps(prop), attempt_id)
        a = attempt(attempt_id)
    if a["status"] == "pending":
        grade(attempt_id, wrong, tri=tri, marks_ink=marks_ink)
        return
    tri = {k: sorted(set(v) - set(wrong.get(k, []))) for k, v in (tri or {}).items()}
    tri = {k: v for k, v in tri.items() if v}
    n = sum(len(v) for v in wrong.values()) + sum(len(v) for v in tri.values())
    clean = {k: sorted(v) for k, v in wrong.items() if v}
    was_clean = not a["needs_redo"]
    redone = None if (n and was_clean) else a["redone_by"]
    prop = json.loads(a["auto"]) if a["auto"] else {}
    prop["by"] = "admin"
    confirmed, merge, learn_from = _ocr_tools(a["subject"])
    try:
        merge(prop, confirmed(a, clean, tri))
    except Exception:  # noqa: BLE001
        pass
    db.run("UPDATE attempts SET wrong=?, tri=?, score=?, needs_redo=?, redone_by=?, auto=? WHERE id=?",
           db.dumps(clean), db.dumps(tri), score_from_errors(n), 1 if n else 0, redone, db.dumps(prop), attempt_id)
    _save_marks(attempt_id, marks_ink)
    try:
        learn_from(a, clean, prop.get("truth"))
    except Exception:  # noqa: BLE001
        pass
