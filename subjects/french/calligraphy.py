"""Calligraphie : supplément de français (P5) choisi par l'admin, avec sa propre numérotation (C1, C2, …).

Chaque feuille fait pratiquer 5 lettres, 20 fois chacune : 2 lignes par lettre, chacune dans son encadré de réponse
(10 lettres par ligne), avec les lignes guides et un modèle gris au début. L'alphabet est parcouru en minuscules
(a → z) puis en majuscules (A → Z), et recommence. Une feuille par jour, en plus des feuilles de français.

Les lignes validées justes servent aussi à l'entraînement de l'OCR des lettres : les traits sont regroupés en lettres
et chaque lettre est étiquetée avec la lettre demandée (voir ocr/grading_text.harvest_calli)."""
from __future__ import annotations

import base64
import html as _h
from functools import lru_cache
from pathlib import Path

from .generators.base import Exercise
from .sheets.builder import Sheet

LEVELS = ["P5"]
SHEETS_PER_LEVEL = 104                  # 52 lettres / 5 par feuille : l'alphabet complet revient environ 10 fois
LETTERS = "abcdefghijklmnopqrstuvwxyz" + "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
PER_SHEET = 5                           # lettres par feuille (une feuille par jour)
REPS = 20                               # répétitions par lettre
LINES = 2                               # lignes (encadrés de réponse) par lettre
PER_LINE = REPS // LINES                # lettres à écrire par ligne
EX_MM = 16                              # largeur réservée au modèle gris au début de la ligne
# Lignes guides (mm) dans chaque rangée de l'encadré : ligne du haut, ligne pointillée du milieu, ligne de base,
# espacées de 5 mm. Majuscules : 10 mm (haut -> base) ; minuscules : 5 mm (milieu -> base).
ROW_MM = 18                             # hauteur d'un encadré : 3 mm au-dessus, 10 mm de lettre, 5 mm pour les jambages
TOP_MM, MID_MM, BASE_MM = 3, 8, 13
# Police scolaire intégrée à la page (« a » à une seule boucle sur tous les appareils, même sans Century Gothic) :
# sous-ensemble d'Andika Bold (SIL, licence OFL), voir scripts/police_ecole.py. Majuscules 0,713 em, minuscules 0,50 em.
FONT_FILE = Path(__file__).resolve().parents[2] / "assets" / "fonts" / "MonkuEcole-Bold.woff"
FAMILY = "monKu Ecole"
FONT = f"'{FAMILY}', 'Century Gothic', 'Trebuchet MS', Arial, sans-serif"
CAP_EM, X_EM = 0.713, 0.50
TS = (8, 12)                            # temps standard (min)


@lru_cache(maxsize=1)
def font_css() -> str:
    """@font-face de la police scolaire (intégrée en base64 : l'iframe du canevas et les feuilles imprimées n'ont
    pas besoin d'un serveur de fichiers) + le modèle du titre dans cette police."""
    face = ""
    if FONT_FILE.exists():
        b64 = base64.b64encode(FONT_FILE.read_bytes()).decode()
        face = (f"@font-face{{font-family:'{FAMILY}';font-weight:600 700;font-display:block;"
                f"src:url(data:font/woff;base64,{b64}) format('woff')}}")
    return face + f".cl .model{{font-family:{FONT}}}"


def css() -> str:
    from .sheets.render import CSS
    return CSS + font_css()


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
    """Contenu d'un encadré (une ligne) : 3 lignes guides (trait fin, pointillé, trait fin) et un modèle gris de la lettre
    au début, à la bonne taille. Unités en mm : à l'échelle de la feuille A4."""
    size = 10 / CAP_EM if letter.isupper() else 5 / X_EM          # taille de police (mm) pour 10 mm ou 5 mm de haut
    out = [f'<line x1="{EX_MM}mm" y1="0" x2="{EX_MM}mm" y2="100%" class="cv ex"/>']
    for y, cls in ((TOP_MM, "g"), (MID_MM, "g m"), (BASE_MM, "g")):
        out.append(f'<line x1="0" y1="{y}mm" x2="100%" y2="{y}mm" class="{cls}"/>')
    out.append(f'<text x="{EX_MM / 2}mm" y="{BASE_MM}mm" text-anchor="middle" style="font:600 {size:.2f}mm {FONT}">{_h.escape(letter)}</text>')
    return f'<svg class="calg" width="100%" height="100%">{"".join(out)}</svg>'


def exercises(letter: str) -> list[Exercise]:
    """Deux lignes pour une lettre : la première porte le modèle et la consigne, la seconde suit directement."""
    kind = "majuscule" if letter.isupper() else "minuscule"
    head = (f'<span class="cl"><b class="model">{_h.escape(letter)}</b>'
            f'<span class="ct">{kind.capitalize()} <b>{_h.escape(letter)}</b>, {REPS} fois ({LINES} lignes de {PER_LINE}) : '
            f'{"de la ligne du haut à la ligne de base (10 mm)" if letter.isupper() else "du pointillé à la ligne de base (5 mm)"}.</span></span>')
    return [Exercise(html=head if k == 0 else "", answer=letter * PER_LINE, kind="cal" if k == 0 else "cal2")
            for k in range(LINES)]


class CalSheet(Sheet):
    @property
    def code(self) -> str:
        return sheet_code(self.level, self.number)


def build_sheet(level: str, number: int) -> Sheet:
    if level not in LEVELS:
        raise NotImplementedError(f"Calligraphie : niveau {level} non prévu")
    letters = letters_of(number)
    exs = [e for x in letters for e in exercises(x)]
    cut = 3 * LINES                                      # 3 lettres au recto, 2 au verso
    return CalSheet(level, number, _title(letters), "cal", TS[0], TS[1], exs[:cut], exs[cut:], subject="calli", approach="cal")


def render_page(sheet: Sheet, side: str = "a", show_answers: bool = False, wrong: set[int] | None = None,
                grid: bool = True, answers_in_margin: bool = False) -> str:
    from .sheets.render import render_page as fr_render
    return fr_render(sheet, side, show_answers=False, wrong=wrong, grid=grid, answers_in_margin=answers_in_margin)


def render_document(sheets: list[Sheet], show_answers: bool = False) -> str:
    pages = [render_page(s, side) for s in sheets for side in ("a", "b")]
    return f"<!doctype html><meta charset='utf-8'><style>{css()}@media screen{{.page{{margin:0 auto 18px}}}}</style>{''.join(pages)}"
