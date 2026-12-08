import json

import streamlit as st

import subjects
from app.components.ink import ink_canvas
from core import db, service

st.title("✅ Validation manuelle")

pending_ids = {r["id"] for r in service.pending_grading()}
rows = db.q(f"SELECT {service.LIGHT_A}, u.display_name FROM attempts a JOIN users u ON u.id=a.user_id ORDER BY a.id DESC LIMIT 150")
if not rows:
    st.info("Aucune étude pour l'instant.")
    st.stop()

only_pending = st.checkbox("Seulement les études en attente", value=bool(pending_ids))
shown = [r for r in rows if r["id"] in pending_ids] if only_pending else rows
if only_pending:
    shown.sort(key=lambda r: r["id"])                      # les plus anciennes d'abord
if not shown:
    st.success("Aucune étude en attente. Décochez la case pour revoir et corriger les études déjà notées.")
    st.stop()

by_id = {r["id"]: r for r in shown}


def label(i: int) -> str:
    r = by_id[i]
    if r["id"] in pending_ids:
        state = "en attente"
    else:
        nw = sum(len(v) for v in json.loads(r["wrong"]).values())
        nt = sum(len(v) for v in json.loads(r["tri"] or "{}").values())
        state = "sans erreur" if not (nw or nt) else f"{nw} × / {nt} △"
    return (f"#{r['id']} · {r['display_name']} · {subjects.code(r['subject'], r['level'], r['sheet'])} · {r['day']} · "
            f"{'reprise' if r['kind'] == 'redo' else 'feuille'} · {state}")


pick_id = st.selectbox("Étude à vérifier", list(by_id), format_func=label)
a = service.attempt(pick_id)
is_pending = pick_id in pending_ids
n_save = st.session_state.get("review_saves", 0)       # change la clé du composant après chaque enregistrement
flash = st.session_state.pop("review_flash", "")
if flash:
    st.success(flash)

sheet = subjects.sheet_for(a)
kind = "reprise" if a["kind"] == "redo" else "feuille"
st.subheader(f"{a['display_name']} — {sheet.code} ({kind}) — {round(a['seconds'] / 60, 1)} min")
only = json.loads(a["only"]) if a["only"] else {}
auto = json.loads(a["auto"]) if a["auto"] else {}
if is_pending:
    if auto.get("unsure"):
        st.info("Lecture automatique : les × et △ sont pré-cochés, les numéros en pointillés orange sont à vérifier.")
    elif auto.get("error"):
        st.warning(f"Lecture automatique indisponible, correction entièrement manuelle. Cause : {auto['error']}")
    marks = dict(wrong=auto.get("wrong"), tri=auto.get("tri"), unsure=auto.get("unsure"))
    st.caption("Cliquez sur un numéro : une fois = faux (×), deux fois = juste mais pas assez réduit (△), "
               "trois fois = juste. Ou corrigez au stylet avec le **crayon rouge** (barre d'outils) : souligner ou encercler "
               "une erreur marque l'exercice ×. Puis validez.")
else:
    marks = dict(wrong=json.loads(a["wrong"]), tri=json.loads(a["tri"] or "{}"))
    st.caption("Étude déjà notée : les marques actuelles sont affichées. Si l'OCR s'est trompé, corrigez-les "
               "(× faux, △ juste mais pas assez réduit, rien = juste) puis validez : la note et les reprises de l'élève "
               "sont mises à jour. Le texte « lu » montre ce que l'OCR a compris de l'écriture.")
try:                                       # lecture OCR comparée à la bonne réponse : couleur de l'encadré de réponse
    from ocr.grading import read_states
    if a["subject"] == "math":
        ocr_read = read_states(a)
    elif a["subject"] == "calli":           # calligraphie : pas de lecture, l'admin juge la formation des lettres
        ocr_read = {"read": {}, "state": {}}
    else:                                   # français : OCR des lettres, vérification guidée par la bonne réponse
        from ocr.grading_text import read_states_text
        ocr_read = read_states_text(a)
except Exception as e:  # noqa: BLE001 - l'aide OCR ne doit jamais bloquer la validation
    ocr_read = {"read": {}, "state": {}}
    st.caption(f"Lecture OCR indisponible ({e}).")
st.markdown('<div style="font-size:14px">Encadré de réponse : '
            '<span style="border:3px solid #16a34a;padding:0 8px;border-radius:5px">vert</span> lu = bonne réponse · '
            '<span style="border:3px solid #eab308;padding:0 8px;border-radius:5px">jaune</span> incertain ou presque juste · '
            '<span style="border:3px solid #dc2626;padding:0 8px;border-radius:5px">rouge</span> lu ≠ bonne réponse</div>',
            unsafe_allow_html=True)
k = f"review{a['id']}_{n_save}"
res = ink_canvas(sheet, key=k, mode="review", strokes=json.loads(a["strokes"]), show_answers=True,
                 only=only if a["kind"] == "redo" else None, read=auto.get("read") or ocr_read["read"],
                 rstate=ocr_read["state"], scores=service.score_chain(a["id"]),
                 marks_ink=json.loads(a["marks_ink"]) if a["marks_ink"] else None, **marks)
if res and res.get("done") and res.get("key") == f"{k}:review":
    if is_pending:
        service.grade(a["id"], res["wrong"], tri=res.get("tri"), marks_ink=res.get("ink"))
    else:
        service.regrade(a["id"], res["wrong"], tri=res.get("tri"), marks_ink=res.get("ink"))
    st.session_state.review_saves = n_save + 1
    st.session_state.review_flash = f"Validation enregistrée pour {sheet.code} ({kind})."
    st.rerun()
