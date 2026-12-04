from collections import defaultdict

import pandas as pd
import streamlit as st

import subjects
from core import db, service

st.title("📈 Tableau de bord")

if st.session_state.role == "admin":
    students = db.q("SELECT * FROM users WHERE role='student' ORDER BY display_name")
    if not students:
        st.info("Aucun élève pour l'instant.")
        st.stop()
    names = {r["id"]: r["display_name"] for r in students}       # des ids (une ligne sqlite3 ne se « pickle » pas)
    uid = st.selectbox("Élève", list(names), format_func=names.get)
else:
    uid = st.session_state.uid

if st.session_state.role == "admin":
    subject = st.selectbox("Matière", subjects.KEYS, format_func=lambda k: subjects.get(k).name)
else:
    from app.components import subject_switch
    subject = subject_switch.current()
spec = subjects.get(subject)
u = service.user(uid, subject)
rows = service.history(uid, subject)
mains = [r for r in rows if r["kind"] == "main"]

c1, c2, c3 = st.columns(3)
c1.metric("Niveau actuel", f"{u['level']} — feuille {u['next_sheet']}")
c2.metric("Feuilles terminées", len(mains))
c3.metric("Temps total", f"{round(sum(r['seconds'] for r in rows) / 60)} min")
st.progress(min(1.0, (u["next_sheet"] - 1) / spec.sheets_per_level), text=f"Niveau {u['level']} : {u['next_sheet'] - 1} / {spec.sheets_per_level} feuilles")

if not mains:
    st.info("Les graphiques apparaîtront après la première feuille terminée.")
    st.stop()

st.subheader("Feuilles terminées par mois")
per_month: dict[str, int] = defaultdict(int)
for r in mains:
    per_month[r["day"][:7]] += 1
st.bar_chart(pd.DataFrame({"feuilles": per_month}))

st.subheader("Temps par feuille vs temps standard (min)")
data = []
for r in mains:
    _, info = spec.block_of(r["level"], r["sheet"])
    data.append({"jour": r["day"], "feuille": spec.sheet_code(r["level"], r["sheet"]), "temps": r["seconds"] / 60,
                 "TS min": info["tmin"], "TS max": info["tmax"]})
df = pd.DataFrame(data)
daily = df.groupby("jour")[["temps", "TS min", "TS max"]].mean()
st.line_chart(daily)

st.subheader("Dernières feuilles")
last = [{"Date": r["day"], "Feuille": spec.sheet_code(r["level"], r["sheet"]), "Durée (min)": round(r["seconds"] / 60, 1),
         "Note": r["score"] if r["score"] is not None else "en attente"} for r in reversed(mains[-15:])]
st.dataframe(last, use_container_width=True, hide_index=True)
