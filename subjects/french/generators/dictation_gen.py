"""Dictées (4 ou 5 phrases écoutées puis écrites) et dictées à trous (un verbe à écrire au temps demandé).

La dictée est écrite à la main dans un encadré par phrase ; le texte n'est jamais affiché à l'élève : il est lu par la voix
du navigateur (voir ink_canvas/index.html). La dictée à trous se construit avec les verbes et les temps du bloc."""
from __future__ import annotations

import html as _h
import random
from functools import lru_cache
from pathlib import Path

import yaml

from .. import conjugation as cj
from .. import words as W
from .base import Exercise
from .grammar_gen import _blank, _ex, _frame

BANK = Path(__file__).resolve().parents[1] / "lexicon" / "dictees.yaml"


@lru_cache(maxsize=1)
def bank() -> dict:
    return yaml.safe_load(BANK.read_text(encoding="utf-8"))["dictees"]


def dictee_sentences(level: str, block_idx: int) -> list[str]:
    return list(bank()[level][block_idx])


def dictee_exercises(sentences: list[str]) -> list[Exercise]:
    """Un exercice par phrase : consigne courte à l'écran, phrase en réponse (corrigé et correction), lecture audio."""
    out = []
    for i, text in enumerate(sentences, 1):
        label = (f'<span class="dl">Phrase {i}</span> <span class="dh">Écoute, puis écris la phrase en entier '
                 f'(majuscule et point compris).</span>')
        out.append(Exercise(html=label, answer=text, kind="dictee"))
    return out


# ---------------------------------------------------------------------------------------------------------------
# Dictée à trous
# ---------------------------------------------------------------------------------------------------------------
ADVERBS = {
    "present": ["Chaque matin,", "En ce moment,", "Souvent,", "Le samedi,", "Aujourd'hui,"],
    "imparfait": ["Autrefois,", "Chaque été,", "Souvent, le soir,", "À cette époque,", "Quand il faisait beau,"],
    "futur": ["Demain,", "Bientôt,", "L'été prochain,", "Dans une semaine,", "Plus tard,"],
    "conditionnel": ["Avec un peu de chance,", "Si c'était possible,", "Avec plus de temps,"],
    "passe_compose": ["Hier,", "Ce matin,", "La semaine dernière,", "Samedi dernier,", "Hier soir,"],
    "plus_que_parfait": ["Avant le dîner,", "La veille,", "Avant notre arrivée,", "Déjà à midi,"],
    "subjonctif": [],
}
PEOPLE_5 = ["Léa et Samuel", "mes cousines", "les enfants", "mes parents", "les voisins", "Nina et Jade", "mes amis"]
PEOPLE_2 = [("Léa", "f"), ("Samuel", "m"), ("mon frère", "m"), ("ma sœur", "f"), ("le voisin", "m"), ("la voisine", "f"),
            ("Nina", "f"), ("Hugo", "m"), ("elle", "f"), ("il", "m"), ("on", "m")]


def trous_sentence(rng: random.Random, verb: str, tense: str) -> Exercise:
    persons = [0, 1, 2, 2, 3, 4, 5, 5]
    person = W.pick(rng, persons)
    gender, subject = "m", None
    if person == 2:
        subject, gender = W.pick(rng, PEOPLE_2)
    elif person == 5:
        subject, gender = W.pick(rng, PEOPLE_5), W.pick(rng, ["m", "f"])
        gender = "f" if subject in ("mes cousines", "Nina et Jade") else "m"
    plural = person in (3, 5)
    answer = cj.conjugate(verb, tense, person, gender=gender, plural=plural)
    alts = [f for f in cj.forms(verb, tense, person) if f != answer] if person in (0, 1, 3, 4) else []
    pron = cj.pronoun(person, answer, subject)
    third = person in (2, 5)
    tail = _frame(verb, third, person == 5)
    if tense == "subjonctif":
        que = "qu'" if pron[:1].lower() in cj.VOWELS and pron != "j'" else "que "
        lead = f"Il faut {que}"
        sentence = f'{_h.escape(lead)}{_h.escape(pron)} {_blank(verb + ", " + cj.TENSES[tense])} {_h.escape(tail)}.'
    else:
        adv = W.pick(rng, ADVERBS[tense])
        sentence = f'{_h.escape(adv)} {_h.escape(pron)} {_blank(verb + ", " + cj.TENSES[tense])} {_h.escape(tail)}.'
    return _ex(sentence, answer, alts, kind="trous")


def trous_sheet(rng: random.Random, d: float, n: int, pools: list[str], tenses: list[str]) -> list[Exercise]:
    verbs: list[str] = []
    for p in pools:
        for v in cj.pool(p):
            if v in W.frames() and v not in verbs:
                verbs.append(v)
    rng.shuffle(verbs)
    out: list[Exercise] = []
    for i in range(n):
        verb = verbs[i % len(verbs)]
        tense = tenses[i % len(tenses)]
        out.append(trous_sentence(rng, verb, tense))
    return out
