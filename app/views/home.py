import json

import streamlit as st

from app.components.home_widgets import encouragement, show_flame, show_ring
from app.components import subject_switch
from core import avatars, service

subject = subject_switch.switch()
u = service.user(st.session_state.uid, subject)
st.title(f"Bonjour {u['display_name']} {avatars.of(u)}")
st.markdown(f"<div style='font-size:19px;color:#0a3d6b;margin:-6px 0 14px'>✨ {encouragement()}</div>", unsafe_allow_html=True)
redos = service.pending_redos(u["id"], subject)
done, target = service.sheets_done_today(u), service.daily_target(u)

prog, streak = service.level_progress(u), service.streak(u["id"])
w1, w2 = st.columns(2)
with w1:
    show_ring(prog["level"], prog["done"], prog["total"])
with w2:
    show_flame(streak["days"], streak["today"])
c2, c3 = st.columns(2)
c2.metric("Aujourd'hui", f"{done} / {target} feuilles")
c3.metric("Corrections à refaire", len(redos))

flash = st.session_state.pop("flash_msg", "")
if flash:
    st.info(flash)
if redos:
    st.warning(f"Tu as {len(redos)} feuille(s) à corriger avant de continuer.")
elif done >= target:
    st.success("Séance du jour terminée. Tu peux faire une autre séance si tu veux, sinon à demain !")
    more = service.upcoming_label(u, extra=True)
    if more:
        st.info(f"Feuilles disponibles pour une autre séance ({more}).")
else:
    new = service.upcoming_label(u)
    if new:
        st.info(f"Il y a de nouvelles feuilles d'exercice ({new}).")

st.markdown('<div class="bigbtn">', unsafe_allow_html=True)
if redos:
    n_marks = sum(len(v) for r in redos for d in (json.loads(r["wrong"]), json.loads(r["tri"] or "{}")) for v in d.values())
    if st.button(f"🔁  Corriger {'l' if len(redos) == 1 else 'les '}étude{'s' if len(redos) > 1 else ''} précédente"
                 f"{'s' if len(redos) > 1 else ''} ({n_marks} numéro{'s' if n_marks > 1 else ''})",
                 type="primary", use_container_width=True):
        st.session_state.redo_mode = True
        st.switch_page("views/study.py")
if st.button("✏️  Commencer l'étude" if done < target else "➕  Faire une autre séance",
             type="primary" if not redos else "secondary", use_container_width=True, disabled=bool(redos),
             help="Corrige d'abord l'étude précédente." if redos else None):
    st.session_state.extra_session = done >= target
    st.switch_page("views/study.py")
b1, b2 = st.columns(2)
if b1.button("📒  Journal d'étude", use_container_width=True):
    st.switch_page("views/journal.py")
if b2.button("📅  Calendrier", use_container_width=True):
    st.switch_page("views/calendar_view.py")
st.markdown("</div>", unsafe_allow_html=True)

marked = service.last_corrections(u["id"], subject=subject)
if marked:
    with st.expander("🔎 Résultat de la dernière correction : comment ta réponse a été lue", expanded=bool(redos)):
        for m in marked:
            st.markdown(f"**{m['code']}** · note {m['score']} %")
            st.dataframe([{"N°": r["no"], "Lu": r["read"] or "(rien)", "Marque": r["mark"]} for r in m["rows"]],
                         hide_index=True, use_container_width=True)
        st.caption("× = faux · △ = juste mais pas assez réduit. Si une réponse est marquée fausse alors que le texte lu "
                   "ne ressemble pas à ce que tu as écrit, c'est la lecture qui s'est trompée : signale-le à l'admin.")

sent = service.submitted_label(u["id"], subject)
if sent:
    st.markdown(f'<div style="margin-top:3rem;padding:14px 18px;background:#c9ebf7;border-radius:8px;color:#0a3d6b">'
                f'{sent} Demande de notation soumise.</div>', unsafe_allow_html=True)
