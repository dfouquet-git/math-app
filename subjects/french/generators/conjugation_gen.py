"""Exercices de conjugaison : « Nous ____ (chanter) futur simple » -> « chanterons »."""
from __future__ import annotations

import html as _h
import random

from .. import conjugation as cj
from .base import Exercise

# Sujets de la 3e personne : (texte, genre du sujet). Écrits comme au milieu d'une phrase (majuscule ajoutée en tête).
# « on » s'accorde au masculin singulier.
SUBJ_3S = [("il", "m"), ("elle", "f"), ("on", "m"), ("Léa", "f"), ("Nicolas", "m"), ("le chat", "m"), ("ma sœur", "f"),
           ("le professeur", "m"), ("la voisine", "f"), ("Samuel", "m"), ("Sofia", "f"), ("mon frère", "m")]
SUBJ_3P = [("ils", "m"), ("elles", "f"), ("les enfants", "m"), ("mes amies", "f"), ("les élèves", "m"),
           ("les voisines", "f"), ("Léa et Samuel", "m"), ("ces filles", "f"), ("mes parents", "m"), ("les chats", "m")]


def _que(subject: str) -> str:
    """« que » ou « qu' » devant le sujet (subjonctif) : élision devant une voyelle ou un h muet."""
    return "qu'" if subject[:1].lower() in cj.VOWELS and subject != "j'" else "que "


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def make_one(rng: random.Random, verb: str, tense: str, person: int) -> Exercise:
    subject, gender = None, "m"
    if person == 2:
        subject, gender = rng.choice(SUBJ_3S)
    elif person == 5:
        subject, gender = rng.choice(SUBJ_3P)
    answer = cj.conjugate(verb, tense, person, gender=gender, plural=person in (3, 5))
    # sujet connu (il, elle, ils, elles, nom) : une seule forme ; 1re et 2e personnes : tous les accords acceptés
    alts = [f for f in cj.forms(verb, tense, person) if f != answer] if person in (0, 1, 3, 4) else []
    pron = cj.pronoun(person, answer, subject)
    if tense == "subjonctif":
        lead = f"Il faut {_que(pron)}"
        subj_html = f'<span class="sj">{_h.escape(pron)}</span>'
    else:
        lead = ""
        subj_html = f'<span class="sj">{_h.escape(_cap(pron))}</span>'
    sep = "" if pron.endswith("'") else " "
    html = (f'<span class="cj">{_h.escape(lead)}{subj_html}{sep}<span class="bl"></span> '
            f'<span class="hint"><i class="vb">({_h.escape(verb)})</i><small>{_h.escape(cj.TENSES[tense])}</small></span></span>')
    return Exercise(html=html, answer=answer, alternatives=alts, kind="conj")


def conj_sheet(rng: random.Random, d: float, n: int, pools: list[str], tenses: list[str]) -> list[Exercise]:
    """n exercices : verbes des familles données, temps et personnes en alternance (jamais deux fois le même
    verbe + temps + personne). d (0..1) élargit peu à peu la liste de verbes utilisée."""
    verbs: list[str] = []
    for p in pools:
        for v in cj.pool(p):
            if v not in verbs:
                verbs.append(v)
    keep = max(min(len(verbs), 6), int(len(verbs) * (0.5 + 0.5 * d)))
    verbs = verbs[:keep]
    rng.shuffle(verbs)
    out: list[Exercise] = []
    seen: set[tuple] = set()
    persons = list(range(6))
    rng.shuffle(persons)
    i = guard = 0
    while len(out) < n and guard < 500:
        guard += 1
        verb = verbs[i % len(verbs)]
        tense = tenses[(i + i // len(verbs)) % len(tenses)]
        person = persons[i % 6]
        if i % 6 == 5:
            rng.shuffle(persons)
        i += 1
        key = (verb, tense, person)
        if key in seen:
            continue
        seen.add(key)
        out.append(make_one(rng, verb, tense, person))
    # pas assez de combinaisons distinctes (famille de verbes courte) : on complète avec d'autres sujets ou des répétitions
    while len(out) < n and guard < 2000:
        guard += 1
        verb, tense, person = rng.choice(verbs), rng.choice(tenses), rng.randrange(6)
        ex = make_one(rng, verb, tense, person)
        if guard > 1000 or all(ex.html != o.html for o in out):
            out.append(ex)
    rng.shuffle(out)
    return out[:n]
