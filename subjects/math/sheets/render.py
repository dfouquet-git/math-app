"""Rendu HTML d'une feuille vierge ou corrigée (a = recto, b = verso)."""
from __future__ import annotations

import html as _h

import base64
from functools import lru_cache
from pathlib import Path

from .builder import Sheet

LOGO = Path(__file__).resolve().parents[3] / "assets" / "favicon.png"


@lru_cache(maxsize=1)
def logo_tag() -> str:
    if not LOGO.exists():
        return '{logo_tag()}'
    b64 = base64.b64encode(LOGO.read_bytes()).decode()
    return f'<img class="logo" alt="logo" src="data:image/png;base64,{b64}">'

CSS = """
:root{--ink:#111;--blue:#0a3d6b}
*{box-sizing:border-box}
body{margin:0;background:#e9ecef;font-family:'Segoe UI',Arial,sans-serif;color:var(--ink)}
.page{width:794px;height:1123px;margin:0 auto;background:#fff;padding:56px 64px;position:relative}
.head{display:flex;align-items:baseline;justify-content:space-between}
.code{font-size:40px;font-weight:600;letter-spacing:1px}
.logo{height:46px;width:46px;border-radius:10px}.brand{font-size:14px;letter-spacing:4px;color:var(--blue);font-weight:700}
.pageno{font-size:15px;color:#555}
.title{font-size:21px;font-weight:700;margin:6px 0 14px;max-width:520px;line-height:1.25}
table.grid{border-collapse:collapse;font-size:12px;margin-bottom:22px}
table.grid td{border:1px solid #555;padding:2px 10px;text-align:center}
table.grid td.big{font-size:20px;font-weight:600;padding:3px 12px}
.instr{font-size:19px;margin:6px 0 4px}
.ex{display:flex;align-items:flex-start;gap:16px;min-height:90px;position:relative;font-size:23px}
.abox{position:absolute;right:4px;bottom:3px;width:200px;height:78px;border:2px solid #0a3d6b;border-radius:8px;
 background:rgba(10,61,107,.03);display:flex;align-items:center;justify-content:center}
.abox::before{content:'réponse';position:absolute;left:8px;top:-9px;background:#fff;padding:0 4px;font-size:10px;color:#0a3d6b;letter-spacing:.5px}
.page:not(.ng) .ex{min-height:78px}.page:not(.ng) .ex.tall{min-height:100px}.page:not(.ng) .ex.xtall{min-height:150px}
.page:not(.ng) .abox{height:68px}.page:not(.ng) .ex.tall .abox{height:88px}.page:not(.ng) .ex.xtall .abox{height:130px}
.page.ng .ex{min-height:86px}.page.ng .ex.tall{min-height:122px}.page.ng .ex.xtall{min-height:215px}
.page.ng .abox{height:80px}.ex.tall .abox{height:104px;width:230px}.ex.xtall .abox{height:150px;width:260px}
.ex .no{width:34px;font-size:17px;padding-top:6px;color:#333}
.ex .q{display:flex;align-items:center;gap:4px;padding-top:2px;flex-wrap:wrap}
.ex.tall{min-height:120px}.ex.xtall{min-height:215px}
.fr{display:inline-flex;flex-direction:column;align-items:center;vertical-align:middle;margin:0 3px;line-height:1.05}
.fr i{font-style:normal;padding:0 3px}.fr i:first-child{border-bottom:1.5px solid var(--ink)}
.mx{margin-left:3px;margin-right:0}
.op{margin:0 7px}.pa{font-size:30px;font-weight:200}
i.v{font-style:italic;font-family:'Times New Roman',serif}
.eq{margin-left:6px}
.zone{position:absolute;left:0;right:0;top:0;bottom:0;pointer-events:none}
.ex.wrong::after{content:'\\00d7';position:absolute;left:-2px;top:0;color:#e11d1d;font-size:34px;font-weight:700}
.ex.tri::after{content:'\\25B3';position:absolute;left:-4px;top:2px;color:#e11d1d;font-size:30px;font-weight:700}
.ans{color:#16803c;font-size:17px;margin-left:16px}
.ex .ans.side{position:absolute;left:calc(100% + 16px);top:50%;transform:translateY(-50%);width:104px;margin:0;font-size:20px;font-weight:700;line-height:1.2;overflow-wrap:anywhere;z-index:3}
.foot{position:absolute;bottom:26px;left:64px;right:64px;font-size:11px;color:#777;display:flex;justify-content:space-between}
"""

GRID = """<table class="grid"><tr><td class="big">100%</td><td>~90%</td><td>~80%</td><td>~70%</td><td>69%~</td></tr>
<tr><td>(erreurs) 0</td><td>&mdash;</td><td>1</td><td>2</td><td>3~</td></tr></table>"""


def render_page(sheet: Sheet, side: str = "a", show_answers: bool = False, wrong: set[int] | None = None,
                grid: bool = True, answers_in_margin: bool = False) -> str:
    exs = sheet.a if side == "a" else sheet.b
    wrong = wrong or set()
    tall = 5 < len(exs) <= 8
    xtall = len(exs) <= 5
    rows = []
    for i, ex in enumerate(exs, 1):
        cls = "ex xtall" if xtall else "ex tall" if tall else "ex"
        if i in wrong:
            cls += " wrong"
        ans = f'<span class="ans{" side" if answers_in_margin else ""}">{_h.escape(ex.answer)}</span>' if show_answers else ""
        inbox, margin = ("", ans) if answers_in_margin else (ans, "")
        rows.append(f'<div class="{cls}" data-no="{i}"><div class="no">({i})</div>'
                    f'<div class="q">{ex.html}<span class="eq">=</span></div><div class="abox">{inbox}</div>{margin}</div>')
    n_page = 1 if side == "a" else 2
    return f"""<div class="page{'' if grid else ' ng'}">
<div class="head"><div class="code">{sheet.code}{side}</div>{logo_tag()}
<div class="pageno">{sheet.level} {sheet.number}</div></div>
<div class="title">{_h.escape(sheet.title)}</div>{GRID if grid else ''}
<div class="instr">&#9670; Calculez.</div>
{''.join(rows)}
<div class="foot"><span>TS {sheet.ts_min}-{sheet.ts_max} min</span><span>Feuille {sheet.code} &middot; {'recto' if side=='a' else 'verso'}</span></div></div>"""


def render_document(sheets: list[Sheet], show_answers: bool = False) -> str:
    pages = []
    for s in sheets:
        pages.append(render_page(s, "a", show_answers))
        pages.append(render_page(s, "b", show_answers))
    return (f"<!doctype html><meta charset='utf-8'><style>{CSS}@media screen{{.page{{margin:0 auto 18px}}}}</style>"
            f"{''.join(pages)}")
