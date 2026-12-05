"""Construit une feuille (a recto / b verso) à partir du curriculum et des générateurs."""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

from ..generators import REGISTRY, REVIEW
from ..generators.base import Exercise, rng_for

CURRICULUM = Path(__file__).resolve().parents[1] / "curriculum" / "curriculum.yaml"


@lru_cache(maxsize=1)
def load_curriculum() -> dict:
    return yaml.safe_load(CURRICULUM.read_text(encoding="utf-8"))["levels"]


@dataclass
class Sheet:
    level: str
    number: int            # 1..200
    title: str
    generator: str
    ts_min: int
    ts_max: int
    a: list[Exercise]
    b: list[Exercise]

    @property
    def code(self) -> str:
        return f"{self.level}{self.number}"


def block_of(level: str, number: int) -> tuple[int, dict]:
    blocks = load_curriculum()[level]["blocks"]
    idx = (number - 1) // 10
    title, gen, tmin, tmax = blocks[idx]
    return idx, {"title": title, "gen": None if gen in (None, "None") else gen, "tmin": tmin, "tmax": tmax,
                 "blocks": blocks}


def difficulty(level: str, number: int) -> float:
    """0..1 : progression à l'intérieur de la suite de blocs consécutifs du même thème."""
    idx, info = block_of(level, number)
    blocks = info["blocks"]
    gen = blocks[idx][1]
    lo = idx
    while lo > 0 and blocks[lo - 1][1] == gen:
        lo -= 1
    hi = idx
    while hi < len(blocks) - 1 and blocks[hi + 1][1] == gen:
        hi += 1
    run = hi - lo + 1
    pos = (idx - lo) + ((number - 1) % 10) / 10
    return min(1.0, pos / run + 0.05)


def exercises_per_page(ts_min: int, ts_max: int) -> int:
    """Nombre d'exercices par page (recto ou verso). Plus le TS est long, plus la page est aérée :
    TS moyen <= 3,5 -> 10 ; < 5 -> 6 ; >= 5 -> 4 (comme G96a)."""
    mid = (ts_min + ts_max) / 2
    return 10 if mid <= 3.5 else 6 if mid < 5 else 4


def exercises_per_sheet(ts_min: int, ts_max: int) -> int:
    return 2 * exercises_per_page(ts_min, ts_max)


def sheets_per_day(ts_min: int, ts_max: int, target_minutes: float = 12.5) -> int:
    """10-15 min/jour : régularité avant volume."""
    return max(1, min(4, round(target_minutes / ((ts_min + ts_max) / 2))))


# Date de mise en service des fractions simplifiées (dénominateur commun <= 100). Une feuille faite avant cette date
# est reconstruite avec l'ancienne règle : mêmes exercices que ceux que l'élève a vus (reprises, journal, correction).
V2_FROM = "2026-12-07T00:00:00"


def build_sheet(level: str, number: int, at: str | None = None) -> Sheet:
    """at : date de la tentative (created_at) quand on reconstruit une feuille déjà faite ; None = maintenant."""
    from datetime import datetime
    from ..generators.base import LEGACY
    token = LEGACY.set((at or datetime.now().isoformat(timespec="seconds")) < V2_FROM)
    try:
        return _build_sheet(level, number)
    finally:
        LEGACY.reset(token)


def _build_sheet(level: str, number: int) -> Sheet:
    idx, info = block_of(level, number)
    gen = info["gen"]
    n = exercises_per_sheet(info["tmin"], info["tmax"])
    rng = rng_for(level, idx, number)
    d = difficulty(level, number)
    if gen == "review":
        names = REVIEW[level]
        exs: list[Exercise] = []
        per = math.ceil(n / len(names))
        for name in names:
            exs += REGISTRY[name](rng, d, per)
        rng.shuffle(exs)
        exs = exs[:n]
    elif gen in REGISTRY:
        exs = REGISTRY[gen](rng, d, n)
    else:
        raise NotImplementedError(f"Générateur non écrit pour {level}{number} : {info['title']}")
    half = n // 2
    return Sheet(level, number, info["title"], gen or "", info["tmin"], info["tmax"], exs[:half], exs[half:n])
