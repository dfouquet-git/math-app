"""Jeton de session gardé dans le navigateur (localStorage) et relu par la page elle-même. Le cookie précédent, lu par le
serveur (st.context.cookies), n'était pas retransmis sur Streamlit Cloud : la connexion était redemandée à chaque
actualisation. Seule l'empreinte du jeton est en base, et il expire après 30 jours (core/auth.py)."""
from __future__ import annotations

import streamlit as st

JS = """
export default function ({ data, parentElement, setTriggerValue }) {
  const KEY = "monku_session";
  if (data.action === "save") localStorage.setItem(KEY, data.token);
  else if (data.action === "clear") localStorage.removeItem(KEY);
  else {
    const token = localStorage.getItem(KEY);
    if (token && parentElement.sentToken !== token) { parentElement.sentToken = token; setTriggerValue("token", token); }
  }
}
"""

_component = st.components.v2.component("monku_session", js=JS)


def read() -> str | None:
    """Jeton gardé par le navigateur. None au premier affichage : le navigateur répond par une nouvelle exécution."""
    res = _component(data={"action": "read"}, key="session_read", on_token_change=lambda: None)
    return getattr(res, "token", None)


def save(token: str) -> None:
    _component(data={"action": "save", "token": token}, key="session_save")


def clear() -> None:
    _component(data={"action": "clear"}, key="session_clear")
