import json
from collections import OrderedDict

import streamlit as st

import subjects
from app.components import subject_switch
from app.components.ink import ink_canvas
from core import db, service

uid = st.session_state.uid


def viewer(attempt_id: int):
    """Feuille complétée en consultation seule : écriture, marques de correction et notes."""
    a = db.q1("SELECT * FROM attempts WHERE id=? AND user_id=?", attempt_id, uid)
    if not a:
        st.query_params.clear()
        st.rerun()
    if st.button("← Retour au journal"):
        st.query_params.clear()
        st.rerun()
    sheet = subjects.build_sheet(a["subject"], a["level"], a["sheet"])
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


subject = subject_switch.current()
spec = subjects.get(subject)
st.title(f"📒 Journal d'étude · {spec.icon} {spec.name}")
open_id = st.query_params.get("open")
if open_id and str(open_id).isdigit():
    viewer(int(open_id))
    st.stop()

rows = service.history(uid, subject)
if not rows:
    st.info("Pas encore d'étude enregistrée.")
    st.stop()
levels = sorted({r["level"] for r in rows})
me = service.user(uid, subject)
lvl = st.segmented_control("Niveau", levels, default=me["level"] if me["level"] in levels else levels[-1],
                           label_visibility="collapsed") or levels[-1]
rows = [r for r in rows if r["level"] == lvl]
n_sheets = len({r["sheet"] for r in rows if r["kind"] == "main"})

st.markdown("""<style>
.jt{font-family:'Segoe UI',Arial,sans-serif;color:#0a3d6b;margin-top:6px}
.jt .top{display:flex;align-items:center;justify-content:space-between;background:linear-gradient(90deg,#0aa0dc,#46c3e6);
 color:#fff;padding:8px 16px;border-radius:6px 6px 0 0}
.jt .top b{font-size:34px}.jt .top span{font-size:30px;font-weight:700}.jt .top small{font-size:14px;font-weight:400}
.jt .hd{display:grid;grid-template-columns:60px 60px 1fr;background:#e7f3f9;font-size:12px;color:#456;border-bottom:1px solid #cdd}
.jt .hd div{padding:5px 8px;border-right:1px solid #cdd}
.jt .yr{background:#eceff1;font-weight:700;font-size:13px;padding:4px 8px;color:#333}
.jt .row{display:grid;grid-template-columns:60px 60px 1fr;border-bottom:1px solid #dde;min-height:44px}
.jt .row .d{padding:10px 8px;font-size:14px;color:#334}.jt .row .m{padding:10px 6px;font-size:19px;font-weight:600;border-left:1px solid #dde;border-right:1px solid #dde}
.jt .row .m small{font-size:10px;font-weight:400}
.jt .g{display:grid;grid-template-columns:repeat(10,1fr);gap:0;padding:4px 0;align-content:center}
.jt a.c{display:block;text-decoration:none;color:#0a3d6b;border:1.5px solid #0a3d6b;border-radius:4px;overflow:hidden;text-align:center;margin:0 1px}
.jt a.c i{display:block;font-style:normal;background:#0a3d6b;color:#fff;font-size:10px;line-height:13px}
.jt a.c b{display:block;font-size:16px;line-height:24px}
.jt a.c.redo{border-color:#e08a00;color:#8a5200}.jt a.c.redo i{background:#e08a00}
.jt a.c.wait b{color:#889;font-weight:400}
.jt a.c:hover{box-shadow:0 0 0 2px #46c3e6}
</style>""", unsafe_allow_html=True)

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
            cells.append(f'<a class="{cls}" href="?open={i["id"]}" target="_self" style="grid-column:{col}" '
                         f'title="Ouvrir la feuille {spec.sheet_code(i["level"], i["sheet"])}"><i>{i["sheet"]}{" ↺" if i["kind"] == "redo" else ""}</i>'
                         f'<b>{i["score"] if graded else "…"}</b></a>')
        out.append(f'<div class="row"><div class="d">{day[5:].replace("-", "/").lstrip("0") if n == 0 else ""}</div>'
                   f'<div class="m">{f"{minutes}<small> Min</small>" if n == 0 else ""}</div><div class="g">{"".join(cells)}</div></div>')
out.append("</div>")
st.markdown("".join(out), unsafe_allow_html=True)
st.caption("Touche une feuille pour la revoir avec ton écriture et les corrections (orange ↺ = reprise).")
