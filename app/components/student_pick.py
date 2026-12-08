"""Élève dont on consulte les pages : soi-même pour un élève ; pour l'admin, un élève choisi dans une liste (le choix
reste d'une page à l'autre)."""
from __future__ import annotations

import streamlit as st

from core import avatars, db


def viewed_student() -> int:
    if st.session_state.get("role") != "admin":
        return st.session_state.uid
    rows = db.q("SELECT * FROM users WHERE role='student' ORDER BY display_name")
    if not rows:
        st.info("Aucun élève pour l'instant.")
        st.stop()
    by_id = {r["id"]: r for r in rows}
    ids = list(by_id)
    last = st.session_state.get("viewed_student")
    uid = st.selectbox("Élève", ids, index=ids.index(last) if last in by_id else 0,
                       format_func=lambda i: f"{avatars.of(by_id[i])} {by_id[i]['display_name']}")
    st.session_state.viewed_student = uid
    return uid
