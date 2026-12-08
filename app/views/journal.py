import json
from collections import OrderedDict

import streamlit as st

import subjects
from app.components import subject_switch
from app.components.ink import ink_canvas
from app.components.journal_table import journal_table
from app.components.student_pick import viewed_student
from core import db, service

admin = st.session_state.get("role") == "admin"


def viewer(attempt_id: int):
    """Feuille complétée en consultation seule : écriture, marques de correction et notes."""
    a = db.q1("SELECT * FROM attempts WHERE id=? AND user_id=?", attempt_id, uid)
    if not a:
        st.query_params.clear()
        st.rerun()
    if st.button("← Retour au journal"):
        st.query_params.clear()
        st.rerun()
    sheet = subjects.sheet_for(a)
    kind = "reprise" if a["kind"] == "redo" else "étude"
    st.subheader(f"{sheet.code} — {kind} du {a['day']} — {round(a['seconds'] / 60, 1)} min")
    graded = a["status"] == "graded"
    if not graded:
        st.info("Cette feuille attend encore sa correction.")
    auto = json.loads(a["auto"]) if a["auto"] else {}
    only = json.loads(a["only"]) if a["only"] else {}
    ink_canvas(sheet, key=f"jr{a['id']}", mode="review", readonly=True, strokes=json.loads(a["strokes"]),
               show_answers=False, only=only if a["kind"] == "redo" else None,
               wrong=json.loads(a["wrong"]) if graded else None, tri=json.loads(a["tri"] or "{}") if graded else None,
               read=auto.get("read"), scores=service.score_chain(a["id"]),
               marks_ink=json.loads(a["marks_ink"]) if a["marks_ink"] else None)


title = st.empty()
uid = viewed_student()
if admin:                                          # matières assignées, plus celles où l'élève a déjà travaillé
    done = {r["subject"] for r in service.history(uid)}
    keys = [k for k in subjects.KEYS if k in done or k in service.user_subjects(uid)]
    subject = st.segmented_control("Matière", keys, default=keys[0], key=f"jsubj{uid}",
                                   format_func=lambda k: f"{subjects.get(k).icon} {subjects.get(k).name}") or keys[0]
else:
    subject = subject_switch.current()
spec = subjects.get(subject)
title.title(f"📒 Journal d'étude · {spec.icon} {spec.name}")
open_id = st.query_params.get("open")
if open_id and str(open_id).isdigit():
    viewer(int(open_id))
    st.stop()

rows = service.history(uid, subject)
if not rows:
    st.info("Pas encore d'étude enregistrée dans cette matière.")
    st.stop()
levels = sorted({r["level"] for r in rows})
me = service.user(uid, subject)
lvl = st.segmented_control("Niveau", levels, default=me["level"] if me["level"] in levels else levels[-1],
                           label_visibility="collapsed") or levels[-1]
rows = [r for r in rows if r["level"] == lvl]
n_sheets = len({r["sheet"] for r in rows if r["kind"] == "main"})

by_day: "OrderedDict[str, list]" = OrderedDict()
for r in rows:
    by_day.setdefault(r["day"], []).append(r)
out = [f'<div class="jt"><div class="top"><b>{lvl}</b><span>{n_sheets} <small>Feuil.</small></span></div>'
       '<div class="hd"><div>Date</div><div>Heure</div><div></div></div>']
year = None
for day in reversed(list(by_day)):
    items = by_day[day]
    if day[:4] != year:
        year = day[:4]
        out.append(f'<div class="yr">{year}</div>')
    minutes = round(sum(i["seconds"] for i in items) / 60)
    lanes: list[dict] = []                       # une feuille par colonne (1-10) ; si deux se retrouvent dans la même colonne, une 2e ligne
    for i in items:
        col = (i["sheet"] - 1) % 10 + 1
        k = next((n for n, ln in enumerate(lanes) if col not in ln), None)
        if k is None:
            lanes.append({})
            k = len(lanes) - 1
        lanes[k][col] = i
    for n, ln in enumerate(lanes):
        cells = []
        for col in range(1, 11):
            i = ln.get(col)
            if not i:
                continue
            graded = i["status"] == "graded" and i["score"] is not None
            cls = "c" + (" redo" if i["kind"] == "redo" else "") + ("" if graded else " wait")
            cells.append(f'<button type="button" class="{cls}" data-open="{i["id"]}" style="grid-column:{col}" '
                         f'title="Ouvrir la feuille {spec.sheet_code(i["level"], i["sheet"])}"><i>{i["sheet"]}{" ↺" if i["kind"] == "redo" else ""}</i>'
                         f'<b>{i["score"] if graded else "…"}</b></button>')
        out.append(f'<div class="row"><div class="d">{day[5:].replace("-", "/").lstrip("0") if n == 0 else ""}</div>'
                   f'<div class="m">{f"{minutes}<small> Min</small>" if n == 0 else ""}</div><div class="g">{"".join(cells)}</div></div>')
out.append("</div>")
clicked = journal_table("".join(out), key=f"journal_{subject}_{lvl}")
if clicked:
    st.query_params["open"] = str(clicked)
    st.rerun()
st.caption(("Touche une feuille pour la revoir avec l'écriture de l'élève" if admin else
            "Touche une feuille pour la revoir avec ton écriture") + " et les corrections (orange ↺ = reprise).")
