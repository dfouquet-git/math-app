import calendar
from datetime import date

import streamlit as st

from core import clock, service

st.title("📅 Calendrier")
rows = service.history(st.session_state.uid)
days = {r["day"] for r in rows}
today = clock.today()
if "cal" not in st.session_state:
    st.session_state.cal = (today.year, today.month)
y, m = st.session_state.cal
a, b, c = st.columns([1, 3, 1])
if a.button("◀", use_container_width=True):
    st.session_state.cal = (y - 1, 12) if m == 1 else (y, m - 1)
    st.rerun()
if c.button("▶", use_container_width=True):
    st.session_state.cal = (y + 1, 1) if m == 12 else (y, m + 1)
    st.rerun()
MOIS = ["", "Janvier", "Février", "Mars", "Avril", "Mai", "Juin", "Juillet", "Août", "Septembre", "Octobre",
        "Novembre", "Décembre"]
b.markdown(f"<h3 style='text-align:center'>{MOIS[m]} {y}</h3>", unsafe_allow_html=True)
html = ["<style>table.cal{width:100%;border-spacing:6px;table-layout:fixed}table.cal th{background:#0a3d6b;color:#fff;"
        "border-radius:12px;padding:4px}table.cal td{background:#fff;border:1px solid #ddd;border-radius:10px;height:70px;"
        "vertical-align:top;padding:6px;font-weight:600}table.cal td.out{background:#f1f1f1;color:#aaa}"
        "table.cal td.today{border:2px solid #0a3d6b}.star{color:#1aa7e6;font-size:26px}</style>"
        "<table class='cal'><tr>" + "".join(f"<th>{d}</th>" for d in ["Dim", "Lun", "Mar", "Mer", "Jeu", "Ven", "Sam"]) + "</tr>"]
for week in calendar.Calendar(firstweekday=6).monthdatescalendar(y, m):
    html.append("<tr>")
    for d in week:
        cls = "out" if d.month != m else ("today" if d == today else "")
        star = "<div class='star'>★</div>" if d.isoformat() in days else ""
        html.append(f"<td class='{cls}'>{d.day}{star}</td>")
    html.append("</tr>")
html.append("</table>")
st.markdown("".join(html), unsafe_allow_html=True)
pref = f"{y}-{m:02d}"
n = sum(1 for r in rows if r["kind"] == "main" and r["day"].startswith(pref))
nd = len({r["day"] for r in rows if r["day"].startswith(pref)})
st.metric(f"Feuilles terminées en {MOIS[m].lower()}", n, f"{nd} jour(s) d'étude")
