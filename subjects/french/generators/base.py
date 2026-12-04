"""Briques communes des générateurs de français."""
from __future__ import annotations

import random
import zlib
from dataclasses import dataclass, field


@dataclass
class Exercise:
    html: str                                           # énoncé (consigne courte, blanc, verbe entre parenthèses…)
    answer: str                                         # réponse de référence (affichée au corrigé)
    alternatives: list[str] = field(default_factory=list)   # autres formes acceptées (ex. accord au féminin)
    kind: str = "conj"

    @property
    def accepted(self) -> list[str]:
        return [self.answer] + list(self.alternatives)


def rng_for(level: str, block: int, sheet: int) -> random.Random:
    return random.Random(zlib.crc32(f"fr-{level}-{block}-{sheet}".encode()))
