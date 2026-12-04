"""Moteur de conjugaison : présent, imparfait, futur simple, conditionnel présent, passé composé, plus-que-parfait et
subjonctif présent, pour les 6 personnes. Les verbes viennent de lexicon/verbs.yaml.

    conjugate("chanter", "futur", 3)                    -> "chanterons"
    conjugate("aller", "passe_compose", 5, gender="f")  -> "sont allées"
    forms("aller", "passe_compose", 4)                  -> ["êtes allé", "êtes allée", "êtes allés", "êtes allées"]

Personnes : 0 je, 1 tu, 2 il/elle/on, 3 nous, 4 vous, 5 ils/elles.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

LEXICON = Path(__file__).resolve().parent / "lexicon" / "verbs.yaml"

PERSONS = ["je", "tu", "il", "nous", "vous", "ils"]
TENSES = {
    "present": "présent",
    "imparfait": "imparfait",
    "futur": "futur simple",
    "conditionnel": "conditionnel présent",
    "passe_compose": "passé composé",
    "plus_que_parfait": "plus-que-parfait",
    "subjonctif": "subjonctif présent",
}
SIMPLE = {"present", "imparfait", "futur", "conditionnel", "subjonctif"}
COMPOUND = {"passe_compose": "present", "plus_que_parfait": "imparfait"}

END_PRES_G1 = ["e", "es", "e", "ons", "ez", "ent"]
END_PRES_G2 = ["is", "is", "it", "issons", "issez", "issent"]
END_IMP = ["ais", "ais", "ait", "ions", "iez", "aient"]
END_FUT = ["ai", "as", "a", "ons", "ez", "ont"]
END_SUBJ_STRONG = ["e", "es", "e", None, None, "ent"]
VOWELS = "aeiouyàâäéèêëîïôöùûüœh"


@lru_cache(maxsize=1)
def _data() -> dict:
    return yaml.safe_load(LEXICON.read_text(encoding="utf-8"))


def verbs() -> dict:
    return _data()["verbs"]


def pool(name: str) -> list[str]:
    return list(_data()["pools"][name])


def pools() -> dict:
    return _data()["pools"]


def aux_of(verb: str) -> str:
    return verbs()[verb].get("aux", "avoir")


# ---------------------------------------------------------------------------------------------------------------
# 1er groupe (avec particularités d'orthographe), 2e groupe, verbes en -dre réguliers
# ---------------------------------------------------------------------------------------------------------------
def _g1_stems(verb: str) -> dict:
    """Radicaux d'un verbe du 1er groupe : fort (je, tu, il, ils), faible (nous, vous) et radical du futur."""
    v = verbs()[verb]
    stem = verb[:-2]
    spell = v.get("spell")
    strong = stem
    fut = verb                                    # chanter -> chanterai
    if spell == "yer":                            # y -> i devant e muet : paie, paierai ; envoyer -> enverrai
        strong = stem[:-1] + "i"
        fut = v["fut"] if v.get("fut") else strong + "er"
    elif spell == "e_grave":                      # acheter : j'achète, nous achetons, j'achèterai
        i = stem.rindex("e")
        strong = stem[:i] + "è" + stem[i + 1:]
        fut = strong + "er"
    elif spell == "e_acute":                      # préférer : je préfère, nous préférons, je préférerai
        i = stem.rindex("é")
        strong = stem[:i] + "è" + stem[i + 1:]
    elif spell == "ll":                           # appeler : j'appelle, nous appelons, j'appellerai
        strong = stem + "l"
        fut = strong + "er"
    elif spell == "tt":                           # jeter : je jette, nous jetons, je jetterai
        strong = stem + "t"
        fut = strong + "er"
    return {"strong": strong, "weak": stem, "fut": fut, "spell": spell, "stem": stem}


def _simple_g1(verb: str, tense: str, person: int) -> str:
    st = _g1_stems(verb)
    strong, weak, spell = st["strong"], st["weak"], st["spell"]
    if tense == "present":
        if person == 3:                           # commençons, mangeons
            w = weak[:-1] + "ç" if spell == "cer" else weak + "e" if spell == "ger" else weak
            return w + "ons"
        if person == 4:
            return weak + "ez"
        return strong + END_PRES_G1[person]
    if tense == "imparfait":
        w = weak
        if person not in (3, 4):                  # ç / e devant a : commençais, mangeais
            w = weak[:-1] + "ç" if spell == "cer" else weak + "e" if spell == "ger" else weak
        return w + END_IMP[person]
    if tense == "futur":
        return st["fut"] + END_FUT[person]
    if tense == "conditionnel":
        return st["fut"] + END_IMP[person]
    if tense == "subjonctif":
        if person in (3, 4):
            return weak + END_IMP[person]
        return strong + END_SUBJ_STRONG[person]
    raise ValueError(tense)


def _simple_g2(verb: str, tense: str, person: int) -> str:
    stem = verb[:-2]
    if tense == "present":
        return stem + END_PRES_G2[person]
    if tense == "imparfait":
        return stem + "iss" + END_IMP[person]
    if tense == "futur":
        return verb + END_FUT[person]
    if tense == "conditionnel":
        return verb + END_IMP[person]
    if tense == "subjonctif":
        return stem + "iss" + (END_IMP[person] if person in (3, 4) else END_SUBJ_STRONG[person])
    raise ValueError(tense)


def _simple_dre(verb: str, tense: str, person: int) -> str:
    stem = verb[:-2]                              # vend
    if tense == "present":
        return stem + ["s", "s", "", "ons", "ez", "ent"][person]
    if tense == "imparfait":
        return stem + END_IMP[person]
    if tense == "futur":
        return verb[:-1] + END_FUT[person]        # vendr + ai
    if tense == "conditionnel":
        return verb[:-1] + END_IMP[person]
    if tense == "subjonctif":
        return stem + (END_IMP[person] if person in (3, 4) else END_SUBJ_STRONG[person])
    raise ValueError(tense)


def _simple_irregular(v: dict, tense: str, person: int) -> str:
    if tense == "present":
        return v["pres"][person]
    if tense == "imparfait":
        return v["imp"] + END_IMP[person]
    if tense == "futur":
        return v["fut"] + END_FUT[person]
    if tense == "conditionnel":
        return v["fut"] + END_IMP[person]
    if tense == "subjonctif":
        s = v["subj"]
        if isinstance(s, list) and len(s) == 6:
            return s[person]
        strong, weak = (s[0], s[1]) if isinstance(s, list) else (s, s)
        return (weak + END_IMP[person]) if person in (3, 4) else (strong + END_SUBJ_STRONG[person])
    raise ValueError(tense)


def simple_form(verb: str, tense: str, person: int) -> str:
    """Forme simple (sans pronom) d'un verbe à un temps simple."""
    v = verbs()[verb]
    if "pres" in v:
        return _simple_irregular(v, tense, person)
    if v.get("dre"):
        return _simple_dre(verb, tense, person)
    if v["g"] == 1:
        return _simple_g1(verb, tense, person)
    if v["g"] == 2:
        return _simple_g2(verb, tense, person)
    raise ValueError(f"verbe sans modèle : {verb}")


def participle(verb: str, gender: str = "m", plural: bool = False) -> str:
    """Participe passé, accordé si demandé (gender « m » / « f », plural)."""
    v = verbs()[verb]
    if "pp" in v:
        pp = v["pp"]
    elif v.get("dre"):
        pp = verb[:-2] + "u"
    elif v["g"] == 1:
        pp = verb[:-2] + "é"
    else:
        pp = verb[:-2] + "i"
    if gender == "f":
        pp += "e"
    if plural and not pp.endswith(("s", "x")):
        pp += "s"
    return pp


def conjugate(verb: str, tense: str, person: int, gender: str = "m", plural: bool | None = None) -> str:
    """Forme conjuguée sans pronom. Temps composés : auxiliaire + participe passé, accordé avec le sujet si l'auxiliaire
    est « être » (gender « m » / « f » du sujet ; plural : nombre du sujet, par défaut selon la personne)."""
    if tense in SIMPLE:
        return simple_form(verb, tense, person)
    aux = aux_of(verb)
    form = simple_form(aux, COMPOUND[tense], person)
    if aux == "être":
        pl = (person in (3, 5)) if plural is None else plural
        pp = participle(verb, gender, pl)
    else:
        pp = participle(verb)
    return f"{form} {pp}"


def forms(verb: str, tense: str, person: int) -> list[str]:
    """Toutes les formes acceptables : avec « être », le sujet peut être masculin ou féminin (et vous : singulier ou
    pluriel). La première est la forme de référence (masculin)."""
    if tense in SIMPLE or aux_of(verb) == "avoir":
        return [conjugate(verb, tense, person)]
    opts = {0: [("m", False), ("f", False)], 1: [("m", False), ("f", False)], 2: [("m", False), ("f", False)],
            3: [("m", True), ("f", True)], 4: [("m", False), ("f", False), ("m", True), ("f", True)],
            5: [("m", True), ("f", True)]}[person]
    out: list[str] = []
    for g, p in opts:
        f = conjugate(verb, tense, person, gender=g, plural=p)
        if f not in out:
            out.append(f)
    return out


def pronoun(person: int, form: str, subject: str | None = None) -> str:
    """Sujet affiché devant la forme (élision « j' » devant une voyelle ou un h muet)."""
    if subject:
        return subject
    if person == 0:
        return "j'" if form[:1].lower() in VOWELS else "je"
    return PERSONS[person]
