"""Règles de progression : score, feuilles du jour, retour en arrière si trop lent."""
from __future__ import annotations

from dataclasses import dataclass

# Paramètres par défaut (à calibrer avec les exemples de progression de l'utilisateur)
SLOW_DAYS_BEFORE_BACK = 2     # N : journées lentes consécutives avant retour
BACK_SHEETS = 10              # K : nombre de feuilles reprises
MAX_SHEET = 200
LEVELS = list("EFGHIJ")


def score_from_errors(errors: int) -> int:
    """Grille de la feuille : 0 erreur = 100 %, 1 = ~80 %, 2 = ~70 %, 3 et plus = <70 %."""
    return {0: 100, 1: 80, 2: 70}.get(errors, 60)


def advance(level: str, sheet: int) -> tuple[str, int]:
    """Feuille suivante ; après la 200e on passe au niveau suivant (jusqu'à J)."""
    if sheet < MAX_SHEET:
        return level, sheet + 1
    i = LEVELS.index(level)
    return (LEVELS[i + 1], 1) if i + 1 < len(LEVELS) else (level, MAX_SHEET)


@dataclass
class DayVerdict:
    slow_days: int
    go_back: bool
    message: str


def judge_day(total_seconds: int, n_sheets: int, ts_min: int, ts_max: int, slow_days: int) -> DayVerdict:
    """Compare le temps moyen par feuille au TS. Trop long N jours de suite -> retour de K feuilles."""
    if n_sheets <= 0:
        return DayVerdict(slow_days, False, "")
    avg = total_seconds / n_sheets / 60
    if avg > ts_max:
        slow_days += 1
        if slow_days >= SLOW_DAYS_BEFORE_BACK:
            return DayVerdict(0, True, f"Temps moyen {avg:.1f} min > TS {ts_max} min deux jours de suite : "
                                       f"retour de {BACK_SHEETS} feuilles.")
        return DayVerdict(slow_days, False, f"Un peu long ({avg:.1f} min, TS {ts_max}). Courage !")
    return DayVerdict(0, False, "Dans le temps standard. Bravo !" if avg >= ts_min else "Très rapide !")


def go_back(level: str, sheet: int, start_sheet: int) -> tuple[str, int]:
    return level, max(start_sheet, sheet - BACK_SHEETS)
