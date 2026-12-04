"""Niveau G : nombres positifs/négatifs, expressions algébriques, équations linéaires."""
from __future__ import annotations

from fractions import Fraction

from .base import Exercise, binop, chain, finish, num_node
from .fractions_gen import _node, frac_priority


def _int(rng, d, lo=1):
    return rng.randint(lo, 9 + int(d * 30))


def _signed(rng, d, frac=False):
    if frac:
        return _node(rng, d * 0.7, signed=True, allow_mixed=rng.random() < 0.4)
    v = _int(rng, d) * rng.choice([1, -1])
    return num_node(Fraction(v), "int")


def signed_addsub(rng, d, n):
    out = []
    while len(out) < n:
        k = 2 + (d > 0.4) + (d > 0.75)
        e = _signed(rng, d, frac=d > 0.5 and rng.random() < 0.4)
        for _ in range(k - 1):
            e = binop(rng.choice("+-"), e, _signed(rng, d, frac=d > 0.5 and rng.random() < 0.4))
        out.append(finish(e))
    return out


def signed_mul(rng, d, n):
    out = []
    while len(out) < n:
        e = binop("*", _signed(rng, d * 0.6, frac=d > 0.4 and rng.random() < 0.5),
                  _signed(rng, d * 0.6, frac=d > 0.4 and rng.random() < 0.5))
        if rng.random() < 0.4:
            e = binop("*", e, _signed(rng, d * 0.3))
        out.append(finish(e))
    return out


def signed_div(rng, d, n):
    out = []
    while len(out) < n:
        e = binop("/", _signed(rng, d * 0.7, frac=rng.random() < 0.5),
                  _signed(rng, d * 0.7, frac=rng.random() < 0.5))
        if e.value != 0:
            out.append(finish(e))
    return out


def signed_four_ops(rng, d, n):
    return _signed_mixed(rng, d, n)


def _signed_mixed(rng, d, n):
    out = []
    while len(out) < n:
        k = rng.choice([3, 3, 4])
        e = chain(rng, [_signed(rng, d, frac=rng.random() < 0.6) for _ in range(k)])
        if e is not None:
            out.append(finish(e))
    return out


# ----- algèbre (HTML léger : variables en italique) ---------------------------------------
MINUS = "−"


def _v(x):
    return f'<i class="v">{x}</i>'


def _sg(k):
    return f"{'+' if k > 0 else MINUS} {abs(k)}"


def _neg(v):
    return str(v).replace("-", MINUS)


def alg_values(rng, d, n):
    """Valeur numérique d'une expression pour des valeurs données de x (et y)."""
    out = []
    while len(out) < n:
        a, b, c = rng.randint(2, 6), rng.randint(1, 9), rng.randint(1, 9)
        x, y = rng.randint(-5, 5), rng.randint(-5, 5)
        if d > 0.5:
            expr = f"{a}{_v('x')} + {b}{_v('y')} {MINUS} {c}"
            given = f"{_v('x')} = {_neg(x)}, {_v('y')} = {_neg(y)}"
            val = a * x + b * y - c
        else:
            expr = f"{a}{_v('x')} + {b}"
            given = f"{_v('x')} = {_neg(x)}"
            val = a * x + b
        out.append(Exercise(f"{expr} &nbsp;&nbsp;<small>({given})</small>", Fraction(val), _neg(val)))
    return out


def alg_simplify(rng, d, n):
    out = []
    while len(out) < n:
        a, b, c, e = (rng.randint(-9, 9) or 1 for _ in range(4))
        html = f"{a}{_v('x')} {_sg(b)} {_sg(c)}{_v('x')} {_sg(e)}"
        out.append(Exercise(html, Fraction(a + c), f"{a + c}x {_sg(b + e)}".replace("-", MINUS)))
    return out


def lin_eq(rng, d, n):
    out = []
    while len(out) < n:
        a = rng.choice([2, 3, 4, 5, 6, 7]) * rng.choice([1, 1, -1])
        x = rng.randint(-9, 9) or 2
        b = rng.randint(-12, 12)
        c = a * x + b
        if d < 0.4:
            html = f"{a}{_v('x')} {_sg(b)} = {_neg(c)}"
        else:
            m = rng.randint(1, 4)
            if m == a:
                m += 1
            html = f"{a}{_v('x')} {_sg(b)} = {m}{_v('x')} {_sg(c - m * x)}"
        out.append(Exercise(html, Fraction(x), f"x = {_neg(x)}"))
    return out
