"""Point d'entrée Streamlit : `streamlit run app/main.py`."""
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402
import streamlit.components.v1 as components  # noqa: E402

from core import reload  # noqa: E402

reload.refresh()          # code mis à jour sans redémarrage : à faire avant les autres imports du projet

from app.components import session_store  # noqa: E402
from core import auth, avatars, db  # noqa: E402

st.set_page_config(page_title="monKu", page_icon=str(ROOT / "assets" / "favicon.png"),
                   layout="wide", initial_sidebar_state="collapsed")
try:
    db.init()
except Exception:  # noqa: BLE001 - base injoignable : un message clair plutôt qu'une trace (détail dans les journaux)
    logging.getLogger("monku").exception("Base de données injoignable")
    st.error("La base de données ne répond pas pour l'instant. Attends une minute, puis actualise la page.")
    st.stop()

STYLE = """<style>
.block-container{padding-top:2rem;max-width:1100px}
div.stButton>button{border-radius:14px;font-weight:600}
.bigbtn div.stButton>button{height:92px;font-size:24px}
[data-testid="stSidebarCollapseButton"],[data-testid="stSidebarCollapseButton"] button{opacity:1!important;visibility:visible!important}
</style>"""
st.markdown(STYLE, unsafe_allow_html=True)


def login_screen():
    # la barre d'en-tête de Streamlit (~3,75rem) recouvre le haut de la page : on descend l'icône sous elle
    st.markdown("<div style='height:2.75rem'></div>", unsafe_allow_html=True)
    st.image(str(ROOT / "assets" / "favicon.png"), width=84)
    if not auth.has_users():
        st.title("monKu : première configuration")
        st.caption("Créez le compte administrateur.")
        with st.form("setup"):
            u = st.text_input("Identifiant admin", "admin", autocomplete="username")
            p = st.text_input("Mot de passe (6+ caractères)", type="password", autocomplete="new-password")
            if st.form_submit_button("Créer le compte admin", type="primary"):
                try:
                    auth.create_user(u, p, "Admin", role="admin")
                    st.rerun()
                except Exception as e:  # noqa: BLE001
                    st.error(str(e))
        return
    st.title("monKu")
    with st.form("login"):
        # « current-password » : c'est une connexion, pas une inscription -> les gestionnaires de mots de passe proposent
        # le mot de passe enregistré au lieu d'en générer un nouveau (le menu du générateur cachait le bouton)
        u = st.text_input("Identifiant", autocomplete="username")
        p = st.text_input("Mot de passe", type="password", autocomplete="current-password")
        if st.form_submit_button("Se connecter", type="primary"):
            try:
                row = auth.authenticate(u, p)
            except auth.TooManyAttempts as e:
                st.error(str(e))
                return
            if row:
                st.session_state.uid, st.session_state.role = row["id"], row["role"]
                st.session_state.token = auth.create_session(row["id"])
                st.rerun()
            else:
                st.error("Identifiant ou mot de passe incorrect.")


if st.session_state.pop("logged_out", False):
    session_store.clear()
    login_screen()
    st.stop()
if "uid" not in st.session_state:
    tok = session_store.read()
    row = auth.user_from_token(tok) if tok else None
    if row:
        st.session_state.uid, st.session_state.role, st.session_state.token = row["id"], row["role"], tok
        st.rerun()                                     # affichage propre, sans l'élément de relecture
    else:
        if tok:                                        # jeton expiré ou révoqué : on l'oublie
            session_store.clear()
        login_screen()
        st.stop()
with st.sidebar:
    me = db.q1("SELECT * FROM users WHERE id=?", st.session_state.uid)
    st.write(f"{avatars.of(me) if me['role'] != 'admin' else ''} **{me['display_name']}** ({'admin' if me['role'] == 'admin' else 'élève'})")
    if st.session_state.role != "admin":
        from app.components import subject_switch
        import subjects as _subjects
        _spec = _subjects.get(subject_switch.current())
        st.caption(f"Matière : {_spec.icon} {_spec.name}")
    if st.button("Se déconnecter"):
        if "token" in st.session_state:
            auth.delete_session(st.session_state.token)
        st.session_state.clear()
        st.session_state.logged_out = True
        st.rerun()
    # Éléments invisibles placés ici, jamais dans la page : s'ils apparaissent ou disparaissent au-dessus du contenu,
    # Streamlit recrée les blocs qui suivent (la fiche d'un élève se refermait au premier changement).
    if "token" in st.session_state:
        session_store.save(st.session_state.token)
    if not st.session_state.get("sidebar_closed"):
        # Streamlit mémorise l'état du menu dans le navigateur : on le referme une fois par session
        st.session_state.sidebar_closed = True
        components.html("""<script>
        let n=0; const t=setInterval(()=>{ const d=window.parent.document, s=d.querySelector('section[data-testid="stSidebar"]');
          const b=d.querySelector('[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] button');
          if(s&&b&&s.getAttribute('aria-expanded')==='true'){ b.click(); clearInterval(t); } if(++n>20) clearInterval(t); },150);
        </script>""", height=0)

V = "views/"
if st.session_state.role == "admin":
    pages = [st.Page(V + "admin.py", title="Administration", icon="🛠️", default=True),
             st.Page(V + "review.py", title="Validation", icon="✅"),
             st.Page(V + "journal.py", title="Journaux des élèves", icon="📒"),
             st.Page(V + "calendar_view.py", title="Calendriers des élèves", icon="📅"),
             st.Page(V + "answer_key.py", title="Corrigés", icon="📘"),
             st.Page(V + "ocr_check.py", title="Contrôle OCR", icon="🔎"),
             st.Page(V + "dashboard.py", title="Tableau de bord", icon="📈")]
else:
    pages = [st.Page(V + "home.py", title="Accueil", icon="🏠", default=True),
             st.Page(V + "study.py", title="Étude", icon="✏️"),
             st.Page(V + "journal.py", title="Journal", icon="📒"),
             st.Page(V + "calendar_view.py", title="Calendrier", icon="📅"),
             st.Page(V + "dashboard.py", title="Tableau de bord", icon="📈")]
st.navigation(pages, position="sidebar").run()
