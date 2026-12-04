"""Wrapper Python du composant « ink_canvas » (Streamlit composant v1, front en HTML pur)."""
from __future__ import annotations

from pathlib import Path

import streamlit.components.v1 as components

import subjects

_comp = components.declare_component("ink_canvas", path=str(Path(__file__).parent / "ink_canvas"))


def ink_canvas(sheets, key: str, mode: str = "write", wrong: dict | None = None,
               only: dict | None = None, strokes: dict | None = None, show_answers: bool = False,
               mark_only: bool = False, unsure: dict | None = None, read: dict | None = None,
               collapse_sidebar: bool = False, note: str = "",
               tri: dict | None = None, readonly: bool = False,
               scores: list | None = None, rstate: dict | None = None, marks_ink: dict | None = None):
    """Affiche une ou plusieurs feuilles (recto + verso chacune) avec bandeau de progression et navigation.

    mode : write (feuilles vides du jour) | redo (refaire certains numéros) | review (admin : cliquer les erreurs).
    wrong (×) / tri (△) / only / unsure / read / strokes ne concernent que la première feuille (modes redo et review).
    Retourne None tant que ce n'est pas fini, puis :
      write/redo : {done, key, early, sheets:[{index, seconds, strokes}]}   review : {done, wrong, tri, key}"""
    lst = list(sheets) if isinstance(sheets, (list, tuple)) else [sheets]
    spec = subjects.get(getattr(lst[0], "subject", "math"))
    CSS, render_page = spec.css, spec.render_page
    wrong, only, unsure, read, tri = wrong or {}, only or {}, unsure or {}, read or {}, tri or {}
    payload = []
    for i, sh in enumerate(lst):
        first = i == 0
        pages = [{"side": s, "html": render_page(sh, s, show_answers=show_answers, grid=False, answers_in_margin=True),
                  "wrong": wrong.get(s, []) if first else [], "tri": tri.get(s, []) if first else [], "unsure": unsure.get(s, []) if first else [],
                  "read": read.get(s) if first else None, "only": only.get(s, []) if first else [],
                  "mark": mark_only, "rstate": (rstate or {}).get(s) if first else None} for s in ("a", "b")]
        payload.append({"code": sh.code, "number": sh.number, "title": sh.title, "ts": f"{sh.ts_min}-{sh.ts_max} min", "pages": pages,
                        "strokes": (strokes or {}) if first else {}, "marks": (marks_ink or {}) if first else {},
                        "say": list(getattr(sh, "say", None) or []),
                        "scores": list(scores or []) if first else []})
    # le fond gris du <body> de la feuille d'exemple ne doit pas s'appliquer dans l'iframe
    css = CSS.replace("body{margin:0;background:#e9ecef;", "body.sheet{margin:0;")
    # feuilles de l'objectif (bloc de 10) autour de celles du jour : affichées dans le bandeau
    first = ((lst[0].number - 1) // 10) * 10 + 1
    span = [first, min(spec.sheets_per_level, max(first + 9, lst[-1].number))]
    return _comp(css=css, sheets=payload, span=span, mode=mode, collapse=collapse_sidebar, note=note, readonly=readonly, gutter=bool(show_answers),
                 ckey=f"{key}:{mode}", key=f"ink_{key}_{mode}", default=None)
