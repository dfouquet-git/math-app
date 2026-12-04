"""Matière courante de l'élève (maths, français…) : mémorisée dans st.session_state.subject."""
from __future__ import annotations

import streamlit as st

import subjects
from core import service


def current() -> str:
    """Matière courante, parmi les matières actives de l'élève."""
    subs = service.user_subjects(st.session_state.uid)
    if st.session_state.get("subject") not in subs:
        st.session_state.subject = subs[0]
    return st.session_state.subject


def switch() -> str:
    """Cartes de choix de la matière (affichées seulement si l'élève en a plusieurs). Retourne la matière courante."""
    cur = current()
    subs = service.user_subjects(st.session_state.uid)
    if len(subs) > 1:
        cols = st.columns(len(subs))
        for c, key in zip(cols, subs):
            spec = subjects.get(key)
            if c.button(f"{spec.icon}  {spec.name}", key=f"subj_{key}", use_container_width=True,
                        type="primary" if key == cur else "secondary"):
                st.session_state.subject = key
                st.rerun()
    return cur
