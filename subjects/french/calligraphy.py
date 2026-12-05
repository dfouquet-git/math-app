"""Calligraphie : supplément de français (P5) choisi par l'admin, avec sa propre numérotation (C1, C2, …).

Chaque feuille fait pratiquer 5 lettres, 20 fois chacune : une ligne par lettre, avec un modèle et un encadré de
20 cases (2 rangées de 10). L'alphabet est parcouru en minuscules (a → z) puis en majuscules (A → Z), et recommence.
Une feuille par jour, en plus des feuilles de français.

Les cases servent aussi à l'entraînement de l'OCR des lettres : chaque case non vide d'une ligne validée juste donne
une lettre étiquetée (voir ocr/grading_text.harvest_calli)."""
from __future__ import annotations

import html as _h

from .generators.base import Exercise
from .sheets.builder import Sheet

LEVELS = ["P5"]
SHEETS_PER_LEVEL = 104                  # 52 lettres / 5 par feuille : l'alphabet complet revient environ 10 fois
LETTERS = "abcdefghijklmnopqrstuvwxyz" + "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
PER_SHEET = 5                           # lettres par feuille (une feuille par jour)
REPS = 20                               # répétitions par lettre
COLS, ROWS = 11, 2                      # disposition des cases : 1re colonne = modèle, puis 10 cases à écrire par rangée
EXAMPLE_COLS = 1
# Lignes guides (mm) dans chaque rangée de l'encadré : ligne du haut, ligne pointillée du milieu, ligne de base,
# espacées de 5 mm. Majuscules : 10 mm (haut -> base) ; minuscules : 5 mm (milieu -> base).
ROW_MM = 18                             # hauteur d'une rangée : 3 mm au-dessus, 10 mm de lettre, 5 mm pour les jambages
TOP_MM, MID_MM, BASE_MM = 3, 8, 13
# Polices sans empattement courantes : hauteur des majuscules ~0,716 em, des minuscules (x) ~0,52 em
FONT = "Arial, Roboto, Helvetica, sans-serif"
TS = (8, 12)                            # temps standard (min)


def sheet_code(level: str, number: int) -> str:
    return f"{level}-C{number}"


def letters_of(number: int) -> list[str]:
    start = (number - 1) * PER_SHEET
    return [LETTERS[(start + i) % len(LETTERS)] for i in range(PER_SHEET)]


def _title(letters: list[str]) -> str:
    return "Calligraphie · " + " ".join(letters)


def block_of(level: str, number: int) -> tuple[int, dict]:
    idx = (number - 1) // 10
    return idx, {"title": _title(letters_of(number)), "gen": "cal", "tmin": TS[0], "tmax": TS[1], "blocks": []}


def sheets_per_day(ts_min: int, ts_max: int, target_minutes: float = 12.5) -> int:
    return 1


def guides_svg(letter: str) -> str:
    """Contenu de l'encadré : cases, 3 lignes guides par rangée (trait fin, pointillé, trait fin) et un modèle gris de
    la lettre, à la bonne taille, au début de chaque rangée. Unités en mm : la taille réelle ne dépend pas de l'écran
    (à l'échelle de la feuille A4)."""
    size = 10 / 0.716 if letter.isupper() else 5 / 0.52            # taille de police (mm) pour 10 mm ou 5 mm de haut
    w = 100 / COLS
    out = []
    for c in range(1, COLS):
        out.append(f'<line x1="{c * w:.3f}%" y1="0" x2="{c * w:.3f}%" y2="100%" class="cv{" ex" if c == EXAMPLE_COLS else ""}"/>')
    for r in range(ROWS):
        y0 = r * ROW_MM
        if r:
            out.append(f'<line x1="0" y1="{y0}mm" x2="100%" y2="{y0}mm" class="rw"/>')
        out.append(f'<line x1="0" y1="{y0 + TOP_MM}mm" x2="100%" y2="{y0 + TOP_MM}mm" class="g"/>')
        out.append(f'<line x1="0" y1="{y0 + MID_MM}mm" x2="100%" y2="{y0 + MID_MM}mm" class="g m"/>')
        out.append(f'<line x1="0" y1="{y0 + BASE_MM}mm" x2="100%" y2="{y0 + BASE_MM}mm" class="g"/>')
        out.append(f'<text x="{w * EXAMPLE_COLS / 2:.3f}%" y="{y0 + BASE_MM}mm" text-anchor="middle" '
                   f'style="font:{size:.2f}mm {FONT}">{_h.escape(letter)}</text>')
    return f'<svg class="calg" width="100%" height="100%">{"".join(out)}</svg>'


def exercise(letter: str) -> Exercise:
    kind = "majuscule" if letter.isupper() else "minuscule"
    html = (f'<span class="cl"><b class="model">{_h.escape(letter)}</b>'
            f'<span class="ct">{kind.capitalize()} <b>{_h.escape(letter)}</b>, {REPS} fois : '
            f'{"de la ligne du haut à la ligne de base (10 mm)" if letter.isupper() else "du pointillé à la ligne de base (5 mm)"}.</span></span>')
    return Exercise(html=html, answer=letter * REPS, kind="cal")


class CalSheet(Sheet):
    @property
    def code(self) -> str:
        return sheet_code(self.level, self.number)


def build_sheet(level: str, number: int) -> Sheet:
    if level not in LEVELS:
        raise NotImplementedError(f"Calligraphie : niveau {level} non prévu")
    letters = letters_of(number)
    exs = [exercise(x) for x in letters]
    return CalSheet(level, number, _title(letters), "cal", TS[0], TS[1], exs[:3], exs[3:], subject="calli", approach="cal")


def render_page(sheet: Sheet, side: str = "a", show_answers: bool = False, wrong: set[int] | None = None,
                grid: bool = True, answers_in_margin: bool = False) -> str:
    from .sheets.render import render_page as fr_render
    return fr_render(sheet, side, show_answers=False, wrong=wrong, grid=grid, answers_in_margin=answers_in_margin)


def render_document(sheets: list[Sheet], show_answers: bool = False) -> str:
    from .sheets.render import CSS
    pages = [render_page(s, side) for s in sheets for side in ("a", "b")]
    return f"<!doctype html><meta charset='utf-8'><style>{CSS}@media screen{{.page{{margin:0 auto 18px}}}}</style>{''.join(pages)}"
