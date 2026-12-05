"""Rendu HTML d'une feuille de français (même structure que les maths : `.ex[data-no]` + encadré de réponse `.abox`)."""
from __future__ import annotations

import html as _h

from subjects.math.sheets.render import CSS as MATH_CSS, logo_tag

from .builder import Sheet

FRENCH_CSS = """
.cj{font-size:22px;line-height:1.5}
.cj .sj{font-weight:600}
.cj .bl{display:inline-block;width:92px;border-bottom:2px solid #999;margin:0 4px;vertical-align:-3px}
.cj .vb{color:#0a3d6b;font-size:22px}
.cj .tm{display:inline-block;margin-left:8px;padding:0 8px;border-radius:10px;background:#eef2f7;color:#475569;font-size:14px;vertical-align:2px}
.page.frn .abox{width:250px}
.page.frn .ex .q{max-width:335px}
.hint{display:inline-block;vertical-align:top;text-align:center;line-height:1.15;margin-left:2px}
.hint small{display:block;font-size:13px;color:#64748b;font-style:normal}
.page.frn .ex .ans.side{font-size:19px}
.gr{font-size:21px;line-height:1.5}
.gr .bl{display:inline-block;width:88px;border-bottom:2px solid #999;margin:0 4px;vertical-align:-3px}
.gr .vb{color:#0a3d6b;font-size:18px}
.gr .ar{color:#64748b;margin:0 4px}
.page.frn .ex.dict{display:block;min-height:176px;margin-bottom:6px}
.page.frn .ex.dict .no{display:none}
.page.frn .ex.dict .q{max-width:none;display:block;padding:0 0 4px}
.dl{display:inline-block;font-weight:700;color:#0a3d6b;font-size:19px;margin-right:10px}
.dh{color:#64748b;font-size:14px}
.page.frn .ex.dict .abox{position:relative;right:auto;bottom:auto;width:100%;height:140px;margin-top:4px;
 background-image:repeating-linear-gradient(to bottom,transparent 0,transparent 45px,#cbd5e1 45px,#cbd5e1 46px)}
.page.frn .ex.dict .ans.side{font-size:13px;font-weight:600;line-height:1.25;width:118px}
.page.frn .ex.dict .ans:not(.side){display:block;font-size:17px;margin:6px 0 0}
.page.frn .ex.cal,.page.frn .ex.cal2{display:block;margin-bottom:6px}
.page.frn .ex.cal2{margin-top:-2px;margin-bottom:16px}
.page.frn .ex.cal2 .q{display:none}
.page.frn .ex.cal .no,.page.frn .ex.cal2 .no{display:none}
.page.frn .ex.cal .q{max-width:none;display:block;padding:0 0 2px}
.cl .model{display:inline-block;min-width:46px;font:600 40px/1 "Century Gothic","Trebuchet MS",Arial,sans-serif;color:#0a3d6b;
 vertical-align:middle;margin-right:12px}
.cl .ct{color:#475569;font-size:14px;vertical-align:middle}
/* calligraphie : un encadré de 18 mm par ligne ; lignes guides dessinées en SVG (voir subjects/french/calligraphy.py) */
.page.frn .ex.cal .abox,.page.frn .ex.cal2 .abox{position:relative;right:auto;bottom:auto;width:100%;height:18mm;margin-top:2px;background:#fff}
.calg{position:absolute;inset:0;pointer-events:none;overflow:visible}
.calg line{stroke-width:1}
.calg .cv{stroke:#cbd5e1}.calg .cv.ex{stroke:#94a3b8;stroke-width:1.5}
.calg .rw{stroke:#64748b;stroke-width:1.2}
.calg .g{stroke:#475569;stroke-width:.8}.calg .g.m{stroke-dasharray:3 3;stroke:#64748b}
.calg text{fill:#94a3b8}
.page.frn .ex.cal .abox::before,.page.frn .ex.cal2 .abox::before{display:none}
"""
CSS = MATH_CSS + FRENCH_CSS
INSTR = {"conj": "Écris le verbe au temps demandé.", "conj_mix": "Écris le verbe au temps demandé.",
         "gram": "Écris le mot demandé : accorde-le ou conjugue-le.", "hom": "Écris le bon mot parmi ceux de la parenthèse.",
         "mix": "Écris le mot demandé dans l'encadré.", "dictee_trous": "Écris le verbe au temps demandé.",
         "dictee": "Écoute chaque phrase avec le bouton 🔊 de la barre d'outils, puis écris-la en entier.",
         "cal": "Calligraphie : écris chaque lettre 20 fois, 10 par ligne, en suivant les lignes guides et le modèle gris."}


def render_document(sheets: list[Sheet], show_answers: bool = False) -> str:
    pages = []
    for s in sheets:
        pages.append(render_page(s, "a", show_answers))
        pages.append(render_page(s, "b", show_answers))
    return (f"<!doctype html><meta charset='utf-8'><style>{CSS}@media screen{{.page{{margin:0 auto 18px}}}}</style>"
            f"{''.join(pages)}")


def render_page(sheet: Sheet, side: str = "a", show_answers: bool = False, wrong: set[int] | None = None,
                grid: bool = True, answers_in_margin: bool = False) -> str:
    exs = sheet.a if side == "a" else sheet.b
    wrong = wrong or set()
    rows = []
    for i, ex in enumerate(exs, 1):
        cls = {"dictee": "ex dict", "cal": "ex cal", "cal2": "ex cal2"}.get(ex.kind, "ex") + (" wrong" if i in wrong else "")
        shown = _h.escape(ex.answer + (f"  ({' / '.join(ex.alternatives)})" if ex.alternatives else ""))
        ans = f'<span class="ans{" side" if answers_in_margin else ""}">{shown}</span>' if show_answers else ""
        inbox, margin = ("", ans) if answers_in_margin else (ans, "")
        if ex.kind in ("cal", "cal2"):                         # calligraphie : lignes guides et modèle dans l'encadré
            from ..calligraphy import guides_svg
            inbox, margin = guides_svg(ex.answer[:1]), ""
        rows.append(f'<div class="{cls}" data-no="{i}"><div class="no">({i})</div>'
                    f'<div class="q">{ex.html}</div><div class="abox">{inbox}</div>{margin}</div>')
    instr = INSTR.get(sheet.approach, "Écris le mot demandé dans l'encadré.")
    return f"""<div class="page frn ng">
<div class="head"><div class="code">{sheet.code}{side}</div>{logo_tag()}
<div class="pageno">{sheet.level} {sheet.number}</div></div>
<div class="title">{_h.escape(sheet.title)}</div>
<div class="instr">&#9670; {instr}</div>
{''.join(rows)}
<div class="foot"><span>TS {sheet.ts_min}-{sheet.ts_max} min</span><span>Feuille {sheet.code} &middot; {'recto' if side == 'a' else 'verso'}</span></div></div>"""
