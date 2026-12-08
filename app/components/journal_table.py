"""Tableau du journal, cliquable sans recharger la page. Un lien <a href> rechargeait toute l'application : la session
était perdue (nouvelle connexion demandée) et la matière choisie revenait aux maths."""
from __future__ import annotations

import streamlit as st

JS = """
export default function ({ data, parentElement, setTriggerValue }) {
  let box = parentElement.querySelector(".jbox");
  if (!box) { box = document.createElement("div"); box.className = "jbox"; parentElement.appendChild(box); }
  box.innerHTML = data.html;
  box.onclick = (e) => {
    const cell = e.target.closest("[data-open]");
    if (cell) setTriggerValue("open", Number(cell.dataset.open));
  };
}
"""

CSS = """
.jt{font-family:'Segoe UI',Arial,sans-serif;color:#0a3d6b;margin-top:6px;background:#fff}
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
.jt button.c{display:block;padding:0;background:#fff;font-family:inherit;cursor:pointer;color:#0a3d6b;border:1.5px solid #0a3d6b;border-radius:4px;overflow:hidden;text-align:center;margin:0 1px}
.jt button.c i{display:block;font-style:normal;background:#0a3d6b;color:#fff;font-size:10px;line-height:13px}
.jt button.c b{display:block;font-size:16px;line-height:24px}
.jt button.c.redo{border-color:#e08a00;color:#8a5200}.jt button.c.redo i{background:#e08a00}
.jt button.c.wait b{color:#889;font-weight:400}
.jt button.c:hover{box-shadow:0 0 0 2px #46c3e6}
"""

_component = st.components.v2.component("monku_journal", css=CSS, js=JS)


def journal_table(html: str, key: str) -> int | None:
    """Affiche le tableau ; retourne le numéro de la tentative touchée (une seule fois), sinon None."""
    res = _component(data={"html": html}, key=key, on_open_change=lambda: None)
    return getattr(res, "open", None)
