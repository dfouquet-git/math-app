"""Niveaux E et F : fractions, nombres mixtes, décimales, priorité des opérations."""
from __future__ import annotations

import random
from fractions import Fraction

from .base import Exercise, binop, chain, finish, num_node, rand_frac, reasonable


def _dens(d: float) -> list[int]:
    if d < 0.25:
        return [2, 3, 4, 5, 6]
    if d < 0.5:
        return [2, 3, 4, 5, 6, 8, 9, 10]
    if d < 0.8:
        return [3, 4, 5, 6, 7, 8, 9, 10, 12]
    return [4, 5, 6, 7, 8, 9, 10, 12, 14, 15]


def _operand(rng: random.Random, d: float, allow_mixed=True, nonint=True) -> tuple[Fraction, str]:
    """Retourne (valeur, style)."""
    dens = _dens(d)
    mixed = allow_mixed and d > 0.3 and rng.random() < min(0.75, 0.2 + d)
    if mixed:
        w = rng.randint(1, 2 + int(d * 4))
        f = rand_frac(rng, dens, proper=True)
        return w + f, "mixed"
    return rand_frac(rng, dens, proper=True), "frac"


def _add(out: list, e) -> None:
    """Ajoute l'exercice seulement s'il se calcule avec un dénominateur commun <= 100 et des nombres raisonnables."""
    if reasonable(e):
        out.append(finish(e))


def _node(rng, d, signed=False, allow_mixed=True):
    v, st = _operand(rng, d, allow_mixed)
    if signed and rng.random() < 0.4:
        v = -v
    return num_node(v, st)


def frac_add(rng, d, n):
    out = []
    while len(out) < n:
        a, b = _node(rng, d), _node(rng, d)
        if a.value.denominator == b.value.denominator and d > 0.2:
            continue                      # on veut un dénominateur commun à chercher
        _add(out, binop("+", a, b))
    return out


def frac_sub(rng, d, n):
    out = []
    while len(out) < n:
        a, b = _node(rng, d), _node(rng, d)
        if a.value < b.value:
            a, b = b, a
        if a.value == b.value:
            continue
        _add(out, binop("-", a, b))
    return out


def frac_addsub(rng, d, n):
    out = []
    while len(out) < n:
        a, b, c = _node(rng, d), _node(rng, d), _node(rng, d)
        e = binop("-", binop("+", a, b), c)
        if e.value > 0:
            _add(out, e)
    return out


def frac_mul(rng, d, n):
    out = []
    while len(out) < n:
        a, b = _node(rng, d), _node(rng, d, allow_mixed=d > 0.5)
        _add(out, binop("*", a, b))
    return out


def frac_div(rng, d, n):
    out = []
    while len(out) < n:
        a, b = _node(rng, d), _node(rng, d)
        _add(out, binop("/", a, b))
    return out


def frac_muldiv(rng, d, n):
    out = []
    while len(out) < n:
        a, b = _node(rng, d, allow_mixed=d > 0.4), _node(rng, d, allow_mixed=False)
        op = rng.choice("*/")
        _add(out, binop(op, a, b))
    return out


def frac_four_ops(rng, d, n):
    out = []
    while len(out) < n:
        a, b = _node(rng, d), _node(rng, d)
        op = rng.choice("+-*/")
        if op == "-" and a.value < b.value:
            a, b = b, a
        if op == "-" and a.value == b.value:
            continue
        _add(out, binop(op, a, b))
    return out


def frac_muldiv3(rng, d, n):
    out = []
    while len(out) < n:
        a, b, c = (_node(rng, d, allow_mixed=rng.random() < 0.4) for _ in range(3))
        o1, o2 = rng.choice("*/"), rng.choice("*/")
        e = binop(o2, binop(o1, a, b), c)
        if abs(e.value) < 30:
            _add(out, e)
    return out


def frac_add3(rng, d, n):
    out = []
    while len(out) < n:
        a, b, c = _node(rng, d), _node(rng, d), _node(rng, d)
        _add(out, binop("+", binop("+", a, b), c))
    return out


def frac_addsub3(rng, d, n):
    out = []
    while len(out) < n:
        a, b, c = _node(rng, d), _node(rng, d), _node(rng, d)
        e = binop(rng.choice("+-"), binop(rng.choice("+-"), a, b), c)
        if e.value > 0:
            _add(out, e)
    return out


def frac_priority(rng, d, n):
    """3 à 4 fractions, 4 opérations, parenthèses (comme G96a : 4 1/6 − 1/2 × 9)."""
    out = []
    while len(out) < n:
        k = 3 if d < 0.6 else rng.choice([3, 4])
        nodes = [_node(rng, d * 0.8, allow_mixed=rng.random() < 0.5) for _ in range(k)]
        if rng.random() < 0.3:
            nodes[rng.randrange(k)] = num_node(Fraction(rng.randint(2, 9)), "int")
        e = chain(rng, nodes, group_prob=0.3, limit=Fraction(40))
        if e is not None and e.value > 0:
            _add(out, e)
    return out


def frac_decimal(rng, d, n):
    """Fractions mêlées à des décimaux (0,5 ; 1,25 ...) — résultat sous forme de fraction."""
    out = []
    decs = [Fraction(5, 10), Fraction(25, 100), Fraction(75, 100), Fraction(2, 10),
            Fraction(15, 10), Fraction(125, 100), Fraction(4, 10), Fraction(6, 10)]
    while len(out) < n:
        a = num_node(rng.choice(decs), "dec")
        b = _node(rng, d, allow_mixed=False)
        op = rng.choice("+-*/")
        if rng.random() < 0.5:
            a, b = b, a
        e = binop(op, a, b)
        if e.value > 0:
            _add(out, e)
    return out


def decimals(rng, d, n):
    out = []
    while len(out) < n:
        a = Fraction(rng.randint(11, 99 + int(d * 900)), 10 ** rng.choice([1, 2]))
        b = Fraction(rng.randint(2, 99), 10 ** rng.choice([1, 2]))
        op = rng.choice("+-*/") if d > 0.5 else rng.choice("+-*")
        if op == "-" and a < b:
            a, b = b, a
        e = binop(op, num_node(a, "dec"), num_node(b, "dec"))
        if op == "/" and e.value.denominator not in (1, 2, 4, 5, 8, 10, 20, 25, 50, 100):
            continue
        out.append(Exercise(e.html, e.value, f"{float(e.value):g}".replace(".", ",")))
    return out
