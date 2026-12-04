"""Registre des matières : chaque matière décrit ses niveaux, son nombre de feuilles par niveau et comment construire
et afficher une feuille. Le noyau (core/, app/) passe par ce registre au lieu d'importer une matière en dur.

    spec = get("french")
    sheet = spec.build_sheet("P5", 12)
    html = spec.render_page(sheet, "a")
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Callable


@dataclass
class Subject:
    key: str
    name: str
    icon: str
    levels: list[str]
    sheets_per_level: int
    build_sheet: Callable
    block_of: Callable
    sheets_per_day: Callable
    render_page: Callable
    css: str
    sheet_code: Callable
    render_document: Callable = None

    def advance(self, level: str, sheet: int) -> tuple[str, int]:
        """Feuille suivante : passe au niveau suivant après la dernière feuille du niveau."""
        if sheet < self.sheets_per_level:
            return level, sheet + 1
        i = self.levels.index(level)
        return (self.levels[i + 1], 1) if i + 1 < len(self.levels) else (level, self.sheets_per_level)


@lru_cache(maxsize=None)
def get(key: str = "math") -> Subject:
    if key == "french":
        from .french.sheets import builder as b, render as r
        return Subject("french", "Français", "📖", b.LEVELS, b.SHEETS_PER_LEVEL, b.build_sheet, b.block_of,
                       b.sheets_per_day, r.render_page, r.CSS, b.sheet_code, r.render_document)
    if key == "math":
        from .math.sheets import builder as b, render as r
        return Subject("math", "Maths", "➗", list("EFGHIJ"), 200, b.build_sheet, b.block_of, b.sheets_per_day,
                       r.render_page, r.CSS, lambda level, n: f"{level}{n}", r.render_document)
    raise KeyError(key)


KEYS = ["math", "french"]


def build_sheet(subject: str, level: str, number: int):
    return get(subject or "math").build_sheet(level, number)


def code(subject: str, level: str, number: int) -> str:
    return get(subject or "math").sheet_code(level, number)
