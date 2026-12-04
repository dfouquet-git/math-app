"""Compare une réponse reconnue (texte/LaTeX simple) à la valeur attendue."""
from __future__ import annotations

import re
from fractions import Fraction


def parse_answer(text: str) -> Fraction | None:
    """Accepte : « -3/5 », « −4 3/8 », « 4\frac{3}{8} », « 0,75 », « x = 3 »."""
    t = text.strip().replace("\u2212", "-").replace(",", ".").replace(" ", " ")
    t = re.sub(r"^[a-zA-Z]\s*=\s*", "", t)
    t = re.sub(r"(\d+)\s*\\frac\{(\d+)\}\{(\d+)\}", r"\1 \2/\3", t)       # 4\frac{3}{8} -> 4 3/8
    t = re.sub(r"\\frac\{(-?\d+)\}\{(\d+)\}", r"\1/\2", t)
    sign = -1 if t.startswith("-") else 1
    t = t.lstrip("-+ ")
    m = re.fullmatch(r"(?:(\d+)\s+)?(\d+)/(\d+)", t)
    try:
        if m:
            w, n, d = int(m.group(1) or 0), int(m.group(2)), int(m.group(3))
            if d == 0:
                return None
            return sign * (w + Fraction(n, d))
        return sign * Fraction(t)
    except (ValueError, ZeroDivisionError):
        return None


def answer_status(recognized: str, expected: Fraction, reduced_required: bool = True, canonical: str = "") -> str:
    """« ok » (bonne valeur, bonne forme) | « unreduced » (bonne valeur mais pas assez réduite : 4/6, 10/3 au lieu de
    3 1/3, 6/3 au lieu de 2) | « wrong » (valeur fausse ou illisible)."""
    v = parse_answer(recognized)
    if v is None or v != expected:
        return "wrong"
    if not reduced_required:
        return "ok"
    t = recognized.replace("−", "-")
    m = re.search(r"(?:(\d+)\s+)?(\d+)\s*/\s*(\d+)", t)
    if m:
        from math import gcd
        whole, n, d = m.group(1), int(m.group(2)), int(m.group(3))
        if gcd(n, d) != 1:
            return "unreduced"
        # fraction impropre : attendue sous forme de nombre mixte (ou d'entier) sauf si le corrigé est lui-même impropre
        canon_improper = False
        cm = re.fullmatch(r"-?\s*(\d+)\s*/\s*(\d+)", canonical.strip().replace("−", "-"))
        if cm and int(cm.group(1)) >= int(cm.group(2)):
            canon_improper = True
        if n >= d and not canon_improper:
            return "unreduced"
    return "ok"


def is_correct(recognized: str, expected: Fraction, reduced_required: bool = True) -> bool:
    v = parse_answer(recognized)
    if v is None or v != expected:
        return False
    if reduced_required:
        m = re.search(r"(\d+)\s*/\s*(\d+)", recognized)
        if m:
            from math import gcd
            n, d = int(m.group(1)), int(m.group(2))
            if gcd(n, d) != 1:
                return False
    return True
