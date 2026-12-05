"""Briques communes : arbre d'expressions avec valeur exacte + rendu HTML."""
from __future__ import annotations

import contextvars
import random
import zlib
from dataclasses import dataclass
from fractions import Fraction
from math import gcd

OPS = {"+": "+", "-": "−", "*": "×", "/": "÷"}
PREC = {"+": 1, "-": 1, "*": 2, "/": 2}


@dataclass
class Exercise:
    html: str              # énoncé rendu (sans le « = »)
    value: Fraction        # valeur exacte attendue
    answer: str            # forme canonique affichée au corrigé (nombre mixte, fraction, décimal)
    reduced_required: bool = True


@dataclass
class Node:
    value: Fraction
    html: str
    prec: int = 9          # 9 = atome ; sinon précédence de l'opérateur racine
    neg: bool = False
    work: int = 1          # plus grand dénominateur manipulé (dénominateurs communs, résultats intermédiaires)
    peak: int = 0          # plus grand numérateur (fraction impropre) d'un résultat intermédiaire


MAX_DEN = 100              # dénominateur commun le plus grand permis dans un calcul de fractions
MAX_NUM = 300              # numérateur impropre le plus grand permis dans un résultat intermédiaire


# Feuilles générées avant V2_FROM (voir sheets/builder.py) : ancienne règle, pour que les feuilles déjà faites,
# leurs reprises et leur correction restent identiques à ce que l'élève a vu.
LEGACY = contextvars.ContextVar("math_legacy", default=False)


def reasonable(n: "Node") -> bool:
    """Calcul faisable à la main : dénominateurs communs <= MAX_DEN et nombres intermédiaires pas trop grands."""
    if LEGACY.get():
        return True
    return n.work <= MAX_DEN and n.peak <= MAX_NUM


def rng_for(level: str, block: int, sheet: int) -> random.Random:
    return random.Random(zlib.crc32(f"{level}-{block}-{sheet}".encode()))


def frac_html(n: int, d: int) -> str:
    return f'<span class="fr"><i>{n}</i><i>{d}</i></span>'


def num_node(v: Fraction, style: str = "auto") -> Node:
    """style: int | frac | mixed | dec | auto."""
    v = Fraction(v)
    if style == "auto":
        style = "int" if v.denominator == 1 else "frac"
    a = abs(v)
    sign = "−" if v < 0 else ""
    if style == "int":
        h = f"{sign}{a.numerator}"
    elif style == "dec":
        h = f"{sign}{float(a):g}".replace(".", ",")
    elif style == "mixed" and a > 1 and a.denominator != 1:
        w, r = divmod(a.numerator, a.denominator)
        h = f'{sign}<span class="mx">{w}</span>{frac_html(r, a.denominator)}'
    else:
        h = f"{sign}{frac_html(a.numerator, a.denominator)}"
    return Node(v, h, 9, v < 0, a.denominator if style != "dec" else 1, 0)


def paren(n: Node) -> Node:
    return Node(n.value, f'<span class="pa">(</span>{n.html}<span class="pa">)</span>', 9, n.neg, n.work, n.peak)


def binop(op: str, a: Node, b: Node, protect_neg: bool = True) -> Node:
    p = PREC[op]
    la = paren(a) if a.prec < p else a
    rb = b
    if b.prec < p or (b.prec == p and op in "-/"):
        rb = paren(b)
    elif protect_neg and b.neg:
        rb = paren(b)
    v = {"+": lambda x, y: x + y, "-": lambda x, y: x - y,
         "*": lambda x, y: x * y, "/": lambda x, y: x / y}[op](a.value, b.value)
    da, db = a.value.denominator, b.value.denominator
    step = da * db // gcd(da, db) if op in "+-" else 1          # dénominateur commun à trouver
    work = max(a.work, b.work, step, v.denominator)
    peak = max(a.peak, b.peak, abs(v).numerator)
    return Node(v, f'{la.html}<span class="op">{OPS[op]}</span>{rb.html}', p, v < 0, work, peak)


def format_answer(v: Fraction, style: str = "mixed") -> str:
    """Texte canonique (corrigé)."""
    v = Fraction(v)
    if v.denominator == 1:
        return str(v.numerator).replace("-", "−")
    s = "−" if v < 0 else ""
    a = abs(v)
    if style == "dec":
        return f"{s}{float(a):g}".replace(".", ",")
    if style == "mixed" and a > 1:
        w, r = divmod(a.numerator, a.denominator)
        return f"{s}{w} {r}/{a.denominator}"
    return f"{s}{a.numerator}/{a.denominator}"


def finish(n: Node, style: str = "mixed") -> Exercise:
    return Exercise(html=n.html, value=n.value, answer=format_answer(n.value, style))


def rand_frac(rng: random.Random, dens, proper=True, nonzero=True, signed=False) -> Fraction:
    while True:
        d = rng.choice(dens)
        top = d - 1 if proper else d * 3
        nn = rng.randint(1, max(1, top))
        v = Fraction(nn, d)
        if signed and rng.random() < 0.5:
            v = -v
        if v.denominator != 1 or not proper:
            return v


def chain(rng: random.Random, nodes: list[Node], group_prob: float = 0.35,
          limit: Fraction = Fraction(60)) -> Node | None:
    """a op b op c ... avec au plus un groupe entre parenthèses ; None si valeur peu raisonnable."""
    items = list(nodes)
    if len(items) >= 3 and rng.random() < group_prob:
        i = rng.randrange(len(items) - 1)
        op = rng.choice("+-*/")
        if not (op == "/" and items[i + 1].value == 0):
            g = binop(op, items[i], items[i + 1])
            items[i:i + 2] = [paren(g)]
    e = items[0]
    for r in items[1:]:
        op = rng.choice("+-*/")
        if op == "/" and r.value == 0:
            op = "*"
        e = binop(op, e, r)
    too_big = e.value.denominator > 300 if LEGACY.get() else not reasonable(e)
    if e.value == 0 or abs(e.value) > limit or too_big:
        return None
    return e
