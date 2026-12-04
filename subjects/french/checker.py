"""Comparaison d'une réponse écrite à la réponse attendue : stricte sur les accents et les terminaisons.

    check("chanterons", exercise) -> "ok"
    check("chanteron", exercise)  -> "wrong"
    fault("chanteron", "chanterons") -> "terminaison"
"""
from __future__ import annotations

import unicodedata


def normalize(s: str, case_sensitive: bool = False) -> str:
    """NFC, apostrophes typographiques unifiées, espaces simplifiés ; minuscules sauf si la casse compte (dictées)."""
    s = unicodedata.normalize("NFC", s or "")
    s = s.replace("’", "'").replace("ʼ", "'").replace("‘", "'")
    s = " ".join(s.split())
    return s if case_sensitive else s.lower()


def _strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def fault(got: str, want: str) -> str:
    """Nature de l'écart entre ce qui est écrit et ce qui est attendu : accent, terminaison, orthographe."""
    g, w = normalize(got), normalize(want)
    if g == w:
        return ""
    if _strip_accents(g) == _strip_accents(w):
        return "accent"
    if g[:max(1, len(w) - 3)] == w[:max(1, len(w) - 3)]:
        return "terminaison"
    return "orthographe"


def check(text: str, exercise, case_sensitive: bool = False) -> str:
    """« ok » si le texte correspond à l'une des formes acceptées, sinon « wrong »."""
    t = normalize(text, case_sensitive)
    return "ok" if any(t == normalize(a, case_sensitive) for a in exercise.accepted) else "wrong"
