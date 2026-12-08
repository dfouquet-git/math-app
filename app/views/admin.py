import streamlit as st
import yaml

import subjects
from core import auth, avatars, db, service
from core.progression import LEVELS
from subjects.math.sheets.builder import CURRICULUM

st.title("🛠️ Administration")
start_points = yaml.safe_load(CURRICULUM.read_text(encoding="utf-8")).get("start_points", {})

with st.expander("➕ Nouvel élève", expanded=not db.q("SELECT 1 FROM users WHERE role='student'")):
    with st.form("new_student", clear_on_submit=True):
        c1, c2 = st.columns(2)
        username = c1.text_input("Identifiant")
        display = c2.text_input("Nom affiché")
        pw = c1.text_input("Mot de passe (6+ caractères)", type="password")
        lvl = c2.selectbox("Niveau de départ", LEVELS)
        sheet = st.number_input("Feuille de départ", 1, 200, 1, help="Points de départ du tableau : "
                                + ", ".join(f"{k}: {v}" for k, v in start_points.items()))
        avatar = st.selectbox("Image à côté du nom", list(avatars.AVATARS), format_func=avatars.label)
        if st.form_submit_button("Créer", type="primary"):
            try:
                new_id = auth.create_user(username, pw, display, "student", lvl, int(sheet))
                db.run("UPDATE users SET avatar=? WHERE id=?", avatar, new_id)
                st.success("Élève créé.")
            except Exception as e:  # noqa: BLE001
                st.error(f"Impossible de créer le compte : {e}")

st.subheader("Élèves")
students = db.q("SELECT * FROM users WHERE role='student' ORDER BY display_name")
for s in students:
    with st.expander(f"{avatars.of(s)} {s['display_name']} ({s['username']}) — " + " · ".join(
            f"{subjects.get(k).name} {subjects.code(k, service.progress_of(s['id'], k)['level'], service.progress_of(s['id'], k)['next_sheet'])}"
            for k in service.user_subjects(s["id"]))
                     + ("" if s["active"] else "  [désactivé]")):
        avatar = st.selectbox("Image à côté du nom", list(avatars.AVATARS), format_func=avatars.label,
                              index=list(avatars.AVATARS).index(avatars.of(s)), key=f"av{s['id']}")
        mine = service.user_subjects(s["id"])
        chosen = st.multiselect("Matières assignées", subjects.KEYS, default=mine, key=f"sb{s['id']}",
                                format_func=lambda k: f"{subjects.get(k).icon} {subjects.get(k).name}")
        edits = {}
        for key in subjects.KEYS:
            if key not in chosen:
                continue
            spec = subjects.get(key)
            pr = service.progress_of(s["id"], key)
            c1, c2 = st.columns(2)
            lvl = c1.selectbox(f"{spec.name} : niveau", spec.levels, index=spec.levels.index(pr["level"]), key=f"lv{key}{s['id']}")
            nxt = c2.number_input(f"{spec.name} : prochaine feuille", 1, spec.sheets_per_level, pr["next_sheet"], key=f"ns{key}{s['id']}")
            edits[key] = (lvl, int(nxt), pr)
        active = st.checkbox("Compte actif", bool(s["active"]), key=f"ac{s['id']}")
        if st.button("Enregistrer", key=f"sv{s['id']}"):
            db.run("UPDATE users SET subjects=?, active=?, avatar=? WHERE id=?", ",".join(chosen) or "math", int(active),
                   avatar, s["id"])
            for key, (lvl, nxt, pr) in edits.items():
                service.set_progress(s["id"], key, level=lvl, next_sheet=nxt, start_sheet=min(pr["start_sheet"], nxt))
            st.success("Mis à jour.")
            st.rerun()
        npw = st.text_input("Nouveau mot de passe", type="password", key=f"pw{s['id']}")
        if st.button("Changer le mot de passe", key=f"pb{s['id']}"):
            try:
                auth.set_password(s["id"], npw)
                st.success("Mot de passe changé.")
            except ValueError as e:
                st.error(str(e))

st.divider()
st.subheader("💾 Sauvegarde de la base")
st.caption(f"Moteur : **{db.backend()}**. Le fichier téléchargé contient tous les comptes, feuilles, écritures et glyphes appris ; "
           "il se restaure avec `python -m core.backup restore FICHIER`.")
if st.button("Préparer une sauvegarde"):
    from core import backup
    st.session_state["_bk"] = (backup.dump_bytes(), backup.counts())
if "_bk" in st.session_state:
    data, cnt = st.session_state["_bk"]
    st.download_button(f"⬇️ Télécharger ({len(data) // 1024} Ko)", data,
                       file_name=f"monku_{db.now().replace(':', '').replace('-', '')}.json.gz", mime="application/gzip")
    st.caption(" · ".join(f"{t} : {n}" for t, n in cnt.items()))

st.divider()
st.subheader("🏷️ Version en service")
from core import version  # noqa: E402
_v = version.current()
st.markdown(f"**{_v.label()}**" + (f" — {_v.subject}" if _v.subject else "")
            + (f"  \nBranche `{_v.branch}`" if _v.branch else ""))
st.caption(f"Serveur démarré le {version.when(version.STARTED)}. "
           "Compare avec `git log --oneline -1` sur ton poste : si le commit diffère quelques minutes après un push, "
           "redémarre l'app (Manage app → ⋮ → Reboot app).")
