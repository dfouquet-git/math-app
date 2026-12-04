"""Lexique (noms, adjectifs, prénoms, compléments de verbes) et petits outils : groupes nominaux, nombres en lettres."""
from __future__ import annotations

import random
from functools import lru_cache
from pathlib import Path

import yaml

LEX = Path(__file__).resolve().parent / "lexicon"


@lru_cache(maxsize=1)
def _words() -> dict:
    return yaml.safe_load((LEX / "words.yaml").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def frames() -> dict[str, str]:
    return yaml.safe_load((LEX / "frames.yaml").read_text(encoding="utf-8"))["frames"]


def nouns() -> list[dict]:
    return _words()["nouns"]


def adjectives() -> list[dict]:
    return _words()["adjectives"]


def names(g: str | None = None) -> list[str]:
    n = _words()["names"]
    return list(n[g]) if g else list(n["m"]) + list(n["f"])


def people() -> list[dict]:
    return _words()["people"]


def plural(noun: dict) -> str:
    return noun.get("pl") or (noun["w"] + "s")


def adj_form(adj: dict, g: str, pl: bool) -> str:
    return adj[("m" if g == "m" else "f") + ("p" if pl else "")]


def det(noun: dict, pl: bool, kind: str = "def") -> str:
    """Déterminant (défini, indéfini, possessif, démonstratif) devant le nom (élision devant une voyelle)."""
    v, g = noun.get("v", False), noun["g"]
    if pl:
        return {"def": "les", "indef": "des", "poss": "mes", "dem": "ces"}[kind]
    if kind == "def":
        return "l'" if v else ("le" if g == "m" else "la")
    if kind == "indef":
        return "un" if g == "m" else "une"
    if kind == "poss":
        return "mon" if (g == "m" or v) else "ma"
    return ("cet" if v else "ce") if g == "m" else "cette"


def with_det(noun: dict, pl: bool, kind: str = "def") -> str:
    d = det(noun, pl, kind)
    word = plural(noun) if pl else noun["w"]
    return d + word if d.endswith("'") else f"{d} {word}"


def pick(rng: random.Random, items: list):
    return items[rng.randrange(len(items))]


def cap(s: str) -> str:
    return s[:1].upper() + s[1:]


# ---------------------------------------------------------------------------------------------------------------
# Nombres en lettres (orthographe traditionnelle) : 0 à 9 999
# ---------------------------------------------------------------------------------------------------------------
_UNITS = ["zéro", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix", "onze", "douze",
          "treize", "quatorze", "quinze", "seize"]
_TENS = {20: "vingt", 30: "trente", 40: "quarante", 50: "cinquante", 60: "soixante"}


def _below100(n: int, final: bool) -> str:
    if n < 17:
        return _UNITS[n]
    if n < 20:
        return "dix-" + _UNITS[n - 10]
    if n < 70:
        t, u = (n // 10) * 10, n % 10
        if u == 0:
            return _TENS[t]
        return f"{_TENS[t]} et un" if u == 1 else f"{_TENS[t]}-{_UNITS[u]}"
    if n < 80:                                          # 70-79 : soixante + 10..19
        return "soixante et onze" if n == 71 else "soixante-" + _below100(n - 60, final)
    if n == 80:
        return "quatre-vingts" if final else "quatre-vingt"
    return "quatre-vingt-" + _below100(n - 80, final)    # 81-99 : pas de « et », pas de s


def _below1000(n: int, final: bool) -> str:
    h, r = divmod(n, 100)
    if h == 0:
        return _below100(r, final)
    head = "cent" if h == 1 else f"{_UNITS[h]} cent" + ("s" if r == 0 and final else "")
    return head if r == 0 else f"{head} {_below100(r, final)}"


def number_fr(n: int) -> str:
    """Nombre en lettres : 83 -> « quatre-vingt-trois », 200 -> « deux cents », 230 -> « deux cent trente »."""
    if n == 0:
        return "zéro"
    th, r = divmod(n, 1000)
    if th == 0:
        return _below1000(r, True)
    head = "mille" if th == 1 else f"{_below1000(th, False)} mille"
    return head if r == 0 else f"{head} {_below1000(r, True)}"


# Noms composés : (singulier, pluriel) usuels
COMPOUNDS = [("un chou-fleur", "des choux-fleurs"), ("un arc-en-ciel", "des arcs-en-ciel"), ("un timbre-poste", "des timbres-poste"),
             ("un gratte-ciel", "des gratte-ciel"), ("un porte-monnaie", "des porte-monnaie"), ("un tire-bouchon", "des tire-bouchons"),
             ("un chef-lieu", "des chefs-lieux"), ("un wagon-lit", "des wagons-lits"), ("un oiseau-mouche", "des oiseaux-mouches"),
             ("un coffre-fort", "des coffres-forts"), ("un après-midi", "des après-midi"), ("un rez-de-chaussée", "des rez-de-chaussée"),
             ("un passe-partout", "des passe-partout"), ("un grand-père", "des grands-pères"), ("une grand-mère", "des grands-mères"),
             ("une pomme de terre", "des pommes de terre"), ("un sac à dos", "des sacs à dos"), ("une chaise longue", "des chaises longues"),
             ("un couvre-lit", "des couvre-lits"), ("un essuie-mains", "des essuie-mains")]
