import streamlit as st
import streamlit.components.v1 as components

import subjects
from subjects.math.sheets.pdf import browser, html_to_pdf

st.title("📘 Corrigés")
st.caption("Feuilles avec les réponses en vert, à imprimer ou à garder pour la correction manuelle.")

subject = st.radio("Matière", subjects.KEYS, format_func=lambda k: subjects.get(k).name, horizontal=True)
spec = subjects.get(subject)
c1, c2, c3 = st.columns(3)
level = c1.selectbox("Niveau", spec.levels)
first = int(c2.number_input("De la feuille", 1, spec.sheets_per_level, 1))
last = int(c3.number_input("à la feuille", 1, spec.sheets_per_level, first, help="20 feuilles maximum à la fois"))
last = min(max(last, first), first + 19)
answers = st.checkbox("Avec les réponses (corrigé)", True)

sheets, missing = [], []
for n in range(first, last + 1):
    try:
        sheets.append(spec.build_sheet(level, n))
    except NotImplementedError:
        missing.append(n)
if missing:
    st.warning("Pas encore de générateur pour : " + ", ".join(spec.sheet_code(level, n) for n in missing))
if not sheets:
    st.stop()

html = spec.render_document(sheets, show_answers=answers)
name = f"{'corrige' if answers else 'feuilles'}_{subject}_{level}{sheets[0].number}-{sheets[-1].number}"
b1, b2, _ = st.columns([1, 1, 3])
b1.download_button("⬇️ HTML", html.encode("utf-8"), f"{name}.html", "text/html")
if browser():
    if b2.button("📄 Préparer le PDF"):
        with st.spinner("Génération du PDF…"):
            pdf = html_to_pdf(html)
        if pdf:
            st.session_state["_pdf"] = (f"{name}.pdf", pdf)
        else:
            st.error("Échec de la génération du PDF (utilisez le HTML puis Imprimer > PDF).")
    if st.session_state.get("_pdf") and st.session_state["_pdf"][0] == f"{name}.pdf":
        st.download_button("⬇️ Télécharger le PDF", st.session_state["_pdf"][1], f"{name}.pdf", "application/pdf")
components.html(html, height=1150, scrolling=True)
