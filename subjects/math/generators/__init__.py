"""Registre des générateurs. Chaque générateur : fn(rng, d, n) -> list[Exercise]."""
from __future__ import annotations

from . import fractions_gen as F, signed_gen as S

REGISTRY = {
    "frac_add": F.frac_add, "frac_sub": F.frac_sub, "frac_addsub": F.frac_addsub,
    "frac_mul": F.frac_mul, "frac_div": F.frac_div, "frac_muldiv": F.frac_muldiv,
    "frac_four_ops": F.frac_four_ops, "frac_muldiv3": F.frac_muldiv3, "frac_add3": F.frac_add3,
    "frac_addsub3": F.frac_addsub3, "frac_priority": F.frac_priority,
    "frac_decimal": F.frac_decimal, "decimals": F.decimals,
    "signed_addsub": S.signed_addsub, "signed_mul": S.signed_mul, "signed_div": S.signed_div,
    "signed_four_ops": S.signed_four_ops,
    "alg_values": S.alg_values, "alg_simplify": S.alg_simplify, "lin_eq": S.lin_eq,
}
# « review » : révision du niveau précédent (mélange de thèmes)
REVIEW = {
    "E": ["frac_add", "frac_sub"], "F": ["frac_four_ops", "frac_muldiv", "frac_addsub"],
    "G": ["frac_priority", "frac_addsub3"], "H": ["signed_four_ops", "lin_eq"],
    "I": ["lin_eq", "alg_simplify"],
}
