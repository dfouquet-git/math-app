import json

import streamlit as st

import subjects
from app.components import subject_switch
from app.components.ink import ink_canvas
from core import service

subject = subject_switch.current()
spec = subjects.get(subject)
u = service.user(st.session_state.uid, subject)

flash = st.session_state.pop("flash_msg", "")
if flash:
    st.info(flash)

redos = service.pending_redos(u["id"], subject)
if redos:
    if not st.session_state.get("redo_mode"):       # les corrections se lancent depuis l'accueil
        st.switch_page("views/home.py")
    parent = redos[0]
    sheet = spec.build_sheet(parent["level"], parent["sheet"])
    wrong = json.loads(parent["wrong"])
    tri = json.loads(parent["tri"] or "{}")
    only = service.merge_marks(wrong, tri)
    auto = json.loads(parent["auto"]) if parent["auto"] else {}
    nums = ", ".join(f"({n}) {'recto' if s == 'a' else 'verso'}" for s, v in only.items() for n in v)
    st.caption(f"Correction de {sheet.code} : refais les numéros marqués × (faux) ou △ (juste, mais à réduire) — {nums}. "
               "Ta réponse précédente est encore là : utilise la gomme (⌫) pour l'effacer, puis réécris-la. "
               "Le texte « lu » montre comment ta réponse a été lue.")
    k = f"u{u['id']}redo{parent['id']}"
    res = ink_canvas(sheet, key=k, mode="redo", wrong=wrong, tri=tri, only=only, mark_only=True,
                     read={s: {n: t for n, t in d.items() if int(n) in only.get(s, [])}
                           for s, d in (auto.get("read") or {}).items()},
                     strokes=json.loads(parent["strokes"]), collapse_sidebar=True,
                     scores=service.score_chain(parent["id"]),
                     marks_ink=json.loads(parent["marks_ink"]) if parent["marks_ink"] else None,
                     note="Reprise : refais les numéros marqués × ou △")
    if res and res.get("done") and res.get("key") == f"{k}:redo":
        one = res["sheets"][0]
        service.submit_redo(u, parent, one["seconds"], one["strokes"])
        if service.pending_redos(u["id"], subject):          # d'autres études à corriger : on enchaîne
            st.session_state.flash_msg = "Correction envoyée. Voici la suivante."
            st.rerun()
        st.session_state.redo_mode = False
        st.session_state.flash_msg = "Correction envoyée. Elle sera vérifiée."
        st.switch_page("views/home.py")
    st.stop()
st.session_state.redo_mode = False

done, target = service.sheets_done_today(u), service.daily_target(u)
extra = done >= target                          # objectif du jour atteint : séance supplémentaire, demandée depuis l'accueil
if extra and not st.session_state.get("extra_session"):
    st.switch_page("views/home.py")
count = target if extra else target - done

# feuilles de la séance (consécutives à partir de la prochaine) : une seule séance, plusieurs pages
sheets = []
for n in range(u["next_sheet"], min(spec.sheets_per_level, u["next_sheet"] + count - 1) + 1):
    try:
        sheets.append(spec.build_sheet(u["level"], n))
    except NotImplementedError:
        break
if not sheets:
    st.warning(f"La feuille {spec.sheet_code(u['level'], u['next_sheet'])} n'est pas encore disponible.")
    st.stop()

k = f"u{u['id']}{subject}day{u['level']}{u['next_sheet']}x{len(sheets)}"
res = ink_canvas(sheets, key=k, mode="write", collapse_sidebar=True)
if res and res.get("done") and res.get("key") == f"{k}:write":
    msg = ""
    for one in res["sheets"]:                       # les feuilles atteintes, dans l'ordre
        sh = sheets[one["index"]]
        msg = service.submit_main(service.user(u["id"], subject), sh.level, sh.number, one["seconds"], one["strokes"]) or msg
    st.session_state.flash_msg = msg
    st.session_state.extra_session = False
    st.switch_page("views/home.py")
