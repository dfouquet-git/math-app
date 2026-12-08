import json

import streamlit as st

import subjects
from core import db, service
from subjects.math.sheets.builder import build_sheet
from ocr import check, evaluate, selftest

st.title("🔎 Contrôle de la reconnaissance")
t1, t2, t3 = st.tabs(["Feuilles réelles", "Auto-test synthétique", "Mesure globale"])

def _norm(t: str) -> str:
    return "".join(str(t).split()).replace(",", ".").replace("(rien)", "")


BADGE = {"juste": "#16a34a", "faux": "#dc2626", "incertain": "#d97706", "non réduit": "#ea580c"}


def chip(txt):
    return f'<span style="color:#fff;background:{BADGE.get(txt, "#64748b")};padding:1px 8px;border-radius:10px">{txt}</span>'


with t1:
    rows = db.q(f"SELECT {service.LIGHT_A}, u.display_name FROM attempts a JOIN users u ON u.id=a.user_id "
                "WHERE a.subject != 'calli' AND a.strokes LIKE '%\"_zones\"%' ORDER BY a.id DESC LIMIT 60")
    if not rows:
        st.info("Aucune feuille avec écriture enregistrée pour l'instant.")
    else:
        by_id = {r["id"]: r for r in rows}
        pick_id = st.selectbox("Tentative", list(by_id), format_func=lambda i: (lambda r: (
            f"#{r['id']} · {r['display_name']} · {subjects.code(r['subject'], r['level'], r['sheet'])} · {r['day']} · "
            f"{'reprise' if r['kind'] == 'redo' else 'feuille'} · {r['status']}"))(by_id[i]))
        pick = service.attempt(pick_id)
        # français : un exercice écrit que l'admin n'a pas marqué faux est juste -> sa lecture réelle est la bonne réponse
        # (déjà validée, et apprise par l'OCR). On le fait une fois par feuille, avant d'afficher les cases.
        if pick["status"] == "graded" and pick["subject"] != "math" and not st.session_state.get(f"autoconf{pick_id}"):
            st.session_state[f"autoconf{pick_id}"] = True
            if service.confirm_correct_reads(pick_id):
                st.rerun()
        lines = check.inspect_attempt(pick)
        done_n = sum(1 for x in lines if x["validated"] is not None)
        same = sum(1 for x in lines if x["validated"] is not None and _norm(x["validated"]) == _norm(x["raw"]))
        st.write(f"{len(lines)} réponses · lectures validées : **{done_n}**"
                 + (f" · lues exactement par l'OCR : **{same}/{done_n}**" if done_n else ""))
        st.caption("Ne regardez que l'écriture : le texte de la colonne « Lecture réelle » doit être ce qui est écrit. "
                   "Corrigez-le s'il diffère, puis cochez ✓. Rien ne change dans la note ni dans les corrections de l'élève ; "
                   "les lectures validées servent seulement à mesurer et à entraîner l'OCR.")
        if pick["status"] == "graded" and st.button("✓ Confirmer les lectures justes (lues comme la bonne réponse)"):
            n = service.confirm_correct_reads(pick_id)
            st.success(f"{n} lecture(s) confirmée(s) : il ne reste que les faux et les justes mal lus.")
            st.rerun()
        only_todo = st.checkbox("Cacher les lectures déjà validées (ne montrer que celles à contrôler : les réponses fausses)", False)
        widths = [0.6, 2.6, 1.6, 2.2, 0.6, 0.9]
        hdr = st.columns(widths)
        for c, t in zip(hdr, ["N°", "Écriture", "Lu par l'OCR", "Lecture réelle", "✓", "Conf."]):
            c.markdown(f"**{t}**")
        typed: dict[tuple[str, int], tuple[str, bool]] = {}
        for x in lines:
            if only_todo and x["validated"] is not None:
                continue
            c = st.columns(widths)
            kk = f"{pick_id}{x['side']}{x['no']}{'v' if x['validated'] is not None else 'n'}"   # change quand la lecture est validée
            c[0].write(f"{x['side']}{x['no']}")
            c[1].markdown(x["svg"], unsafe_allow_html=True)
            ocr_txt = "" if x["read"] == "(rien)" else x["read"]
            guided = (f"<br><span style='color:#16a34a;font-size:13px'>↳ lecture guidée : "
                      f"<b>{x['read']}</b></span>" if _norm(x["read"]) != _norm(x["raw"]) else "")
            exp = ""
            if x["expected"]:
                wrong_row = x["final"] in ("faux", "non réduit")
                exp = (f"<br><span style='color:{'#b91c1c' if wrong_row else '#475569'};font-size:13px'>"
                       f"{'⚠ ' if wrong_row else ''}attendu : <b>{x['expected']}</b></span>")
            cmp_ = ""
            if x["validated"] is not None:
                good = _norm(x["validated"]) == _norm(x["raw"])
                cmp_ = (f"<br><span style='color:{'#16a34a' if good else '#d97706'};font-size:13px'>"
                        f"{'✓ lu comme la lecture réelle' if good else '✗ différent de la lecture réelle (appris)'}</span>")
            c[2].markdown(f"<span style='font-family:Consolas,monospace;font-size:17px'>{x['raw']}</span>{guided}{exp}{cmp_}",
                          unsafe_allow_html=True)
            if x["validated"] is not None:
                base = x["validated"]
            elif x["expected"] and (not ocr_txt or x["final"] in ("faux", "non réduit")):
                base = str(x["expected"])          # point de départ : l'admin corrige ce qui diffère, puis coche ✓
            else:
                base = ocr_txt
            txt = c[3].text_input("Lecture réelle", base, key=f"txt{kk}", label_visibility="collapsed").strip()
            ok = c[4].checkbox("Lecture validée", x["validated"] is not None, key=f"ok{kk}", label_visibility="collapsed")
            c[5].write(f"{x['conf']:.2f}")
            typed[(x["side"], x["no"])] = (txt, ok or txt != base.strip())
        if st.button("💾 Enregistrer les lectures", type="primary"):
            truth: dict[str, dict[str, str]] = {}
            for (side, no), (t, confirmed) in typed.items():
                if confirmed and t:
                    truth.setdefault(side, {})[str(no)] = t
            if not truth:
                st.warning("Aucune lecture à enregistrer : cochez ✓ ou corrigez au moins un texte.")
            else:
                n = service.validate_readings(pick_id, truth)
                st.success(f"{sum(len(v) for v in truth.values())} lecture(s) enregistrée(s) ; {n} chiffre(s) appris "
                           "par l'OCR au prochain entraînement.")
                st.rerun()

with t2:
    st.write("Écrit automatiquement les réponses d'une feuille avec une police de traits, avec quelques erreurs "
             "volontaires, puis vérifie que la correction automatique les retrouve. Teste la chaîne, pas votre écriture.")
    c1, c2, c3 = st.columns(3)
    lvl = c1.selectbox("Niveau", ["E", "F", "G"], key="stl")
    num = c2.number_input("Feuille", 1, 200, 1, key="stn")
    nw = c3.number_input("Erreurs volontaires", 0, 10, 3, key="stw")
    if st.button("Lancer l'auto-test", type="primary"):
        st.session_state["selftest"] = selftest.run(lvl, int(num), int(nw))
    res = st.session_state.get("selftest")
    if res:
        good = res["false_accept"] == 0 and res["ok_count"] >= 0.8 * res["total"]
        (st.success if good else st.error)(
            f"{res['ok_count']}/{res['total']} verdicts conformes · fausses acceptations : {res['false_accept']} · "
            f"incertains : {res['undecided']}")
        st.dataframe([{"N°": f"{r['side']}{r['no']}", "Écrit": r["written"], "Lu": r["read"], "Attendu": r["expected"],
                       "Réalité": r["truth"], "Verdict": r["verdict"], "OK": "✓" if r["ok"] else "✗"}
                      for r in res["rows"]], use_container_width=True, hide_index=True)

with t3:
    st.write("Compare l'OCR actuel à vos validations manuelles (voir `python -m ocr.evaluate`).")
    allr = st.checkbox("Inclure aussi les tentatives d'entraînement (optimiste)", False)
    if st.button("Lancer la mesure (chiffres)", help="Télécharge toutes les écritures : à faire de temps en temps."):
        s = evaluate.evaluate(db.q("SELECT * FROM attempts ORDER BY id"), holdout_only=not allr)
        if not s["n"]:
            st.info("Pas encore de feuilles validées à la main (une sur cinq sert de jeu de mesure).")
        else:
            m = st.columns(4)
            m[0].metric("Lecture exacte (objectif ≥ 95 %)", f"{100 * s['read_ok'] / max(1, s['correct']):.1f} %")
            m[1].metric("Fausses acceptations", s["false_accept"])
            m[2].metric("Fausses erreurs", s["false_error"])
            m[3].metric("Automatisation", f"{100 * (s['n'] - s['undecided']) / s['n']:.0f} %")
            st.dataframe([{"Type": k, "Lus": f"{a}/{b}", "%": round(100 * a / b)} for k, (a, b) in sorted(s["by_kind"].items())],
                         hide_index=True)
            if s["bad"]:
                st.write("Désaccords :")
                st.dataframe([{"Tentative": b[0], "N°": f"{b[1]}{b[2]}", "Problème": b[3], "Attendu": b[4], "Lu": b[5],
                               "Conf.": round(b[6], 2)} for b in s["bad"][:50]], hide_index=True)

with t3:
    st.divider()
    st.subheader("Lettres (français)")
    from ocr import evaluate_text
    allt = st.checkbox("Inclure aussi les tentatives d'entraînement (optimiste)", False, key="all_text")
    if st.button("Lancer la mesure (lettres)", help="Télécharge toutes les écritures du français."):
        fs = evaluate_text.evaluate(db.q("SELECT * FROM attempts WHERE subject='french' ORDER BY id"), holdout_only=not allt)
        if not fs["n"]:
            st.info("Pas encore de feuilles de français validées à la main (une sur cinq sert de jeu de mesure). "
                    "Validez les lectures dans l'onglet « Feuilles réelles » : chaque lettre validée est apprise.")
        else:
            m = st.columns(4)
            m[0].metric("Lecture exacte (objectif ≥ 95 %)", f"{100 * fs['read_exact'] / max(1, fs['correct']):.1f} %")
            m[1].metric("Confirmées « ok »", f"{100 * fs['ok_correct'] / max(1, fs['correct']):.0f} %")
            m[2].metric("Fausses acceptations", fs["false_ok"])
            m[3].metric("Faux rouges", fs["false_bad"])
            st.caption("Le rouge n'est affiché en validation que si la mesure est suffisante : au moins 100 réponses, très peu de "
                       "fausses acceptations et de faux rouges. En attendant, une lecture douteuse reste jaune. "
                       "Pour enregistrer la mesure : `python -m ocr.evaluate_text`.")
