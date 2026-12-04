"""Exercices de grammaire (accords) : un mot ou un groupe à écrire dans l'encadré de réponse.

Chaque exercice a UN blanc ; l'énoncé donne entre parenthèses le mot à accorder (ou le verbe à conjuguer) et la
réponse est le mot accordé. Les thèmes viennent du curriculum (clé « gram ») ; builder.py choisit le générateur."""
from __future__ import annotations

import html as _h
import random
import re

from .. import conjugation as cj
from .. import words as W
from .base import Exercise

TENSE_SET = ("present", "imparfait", "futur", "conditionnel")


def _blank(hint: str, tense: str | None = None) -> str:
    """Blanc à remplir suivi du mot entre parenthèses ; le temps (ou « participe passé ») est écrit sous le verbe.
    « venir, subjonctif » est aussi accepté : le texte après la virgule va sous le mot."""
    if tense is None and ", " in hint:
        hint, tense = hint.split(", ", 1)
    sub = f"<small>{_h.escape(tense)}</small>" if tense else ""
    return f'<span class="bl"></span> <span class="hint"><i class="vb">({_h.escape(hint)})</i>{sub}</span>'


def _ex(sentence_html: str, answer: str, alts: list[str] | None = None, kind: str = "gram") -> Exercise:
    sentence_html = re.sub(r"\s+\.$", ".", sentence_html)         # pas d'espace avant le point quand il n'y a pas de complément
    return Exercise(html=f'<span class="gr">{sentence_html}</span>', answer=answer, alternatives=alts or [], kind=kind)


def _esc(s: str) -> str:
    return _h.escape(s)


def _uniq(make, rng: random.Random, n: int, tries: int = 600) -> list[Exercise]:
    out: list[Exercise] = []
    seen: set[str] = set()
    for _ in range(tries):
        if len(out) >= n:
            break
        ex = make()
        if ex.html not in seen:
            seen.add(ex.html)
            out.append(ex)
    while len(out) < n:                       # secours : on autorise les répétitions
        out.append(make())
    return out[:n]


PERSON_N = {"garçon", "voisin", "ami", "fille", "voisine", "amie", "neveu"}
ANIMAL_N = {"chat", "chien", "oiseau", "animal", "cheval", "souris"}
FOOD_N = {"gâteau", "tarte", "pomme"}
COLOR_A = {"blanc", "vert", "noir", "rouge", "jaune"}
LOOK_A = {"grand", "petit", "joli", "beau", "nouveau", "bon"}
MOOD_A = {"gentil", "content", "fatigué", "heureux", "curieux", "sérieux", "courageux", "sportif", "naïf", "muet", "joyeux", "doux"}
ANIMAL_MOOD = {"gentil", "content", "fatigué", "heureux", "curieux", "joyeux", "doux", "courageux"}


def compatible(noun: dict, adj: dict) -> bool:
    """Adjectif qui a du sens avec ce nom (pas de voisin vert ni de gâteau courageux)."""
    n, a = noun["w"], adj["m"]
    if n in PERSON_N:
        return a in MOOD_A | LOOK_A and a not in ("muet", "doux", "bon") or a == "bon"
    if n in ANIMAL_N:
        return a in COLOR_A | LOOK_A | ANIMAL_MOOD
    if n in FOOD_N:
        return a in {"frais", "bon", "grand", "petit", "doux", "joli"}
    return a in COLOR_A | (LOOK_A - {"bon"}) | {"long"}


def person_adjs() -> list[dict]:
    return [a for a in W.adjectives() if a["m"] in MOOD_A - {"muet", "doux"} | {"grand", "petit", "joli", "beau"}]


# ---------------------------------------------------------------------------------------------------------------
# Groupe nominal : genre, nombre, adjectif
# ---------------------------------------------------------------------------------------------------------------
LEAD = ["Léa regarde", "Nous aimons", "On trouve", "Samuel apporte", "J'ai vu", "Ils achètent", "Elle dessine", "Tu cherches"]


def gn_sheet(rng: random.Random, d: float, n: int, mode: str = "gn") -> list[Exercise]:
    nouns, adjs = W.nouns(), W.adjectives()
    body = {"genou", "cheveu", "bras", "nez", "feu", "repas", "tapis", "travail"}

    def one() -> Exercise:
        if mode == "plural":
            irr = [x for x in nouns if W.plural(x) != x["w"] + "s"]
            noun = W.pick(rng, irr if rng.random() < .8 else nouns)
            kind = W.pick(rng, ["indef", "poss"] if not noun.get("v") or noun["g"] == "m" else ["indef"])
            sing = W.with_det(noun, False, kind)
            plur = {"indef": "des", "poss": "mes"}[kind]
            return _ex(f'{_esc(W.cap(sing))} <span class="ar">→</span> {_esc(plur)} {_blank(noun["w"])}', W.plural(noun), kind="gram")
        if mode == "feminine":
            adj = W.pick(rng, [a for a in person_adjs() if a["m"] != a["f"]])
            pair = W.pick(rng, FEM_PAIRS)
            return _ex(f'{_esc(W.cap(pair[0]))} {_esc(adj["m"])}, {_esc(pair[1])} {_blank(adj["m"])}.', adj["f"], kind="gram")
        if mode == "gn_complex":                         # deux noms : le masculin l'emporte
            adj = W.pick(rng, person_adjs())
            a_, b_ = rng.sample(FEM_PAIRS, 2)
            ga, gb = rng.choice([0, 1]), rng.choice([0, 1])      # 0 : masculin, 1 : féminin
            first, second = a_[ga], b_[gb]
            ans = adj["fp"] if (ga == 1 and gb == 1) else adj["mp"]
            return _ex(f'{_esc(W.cap(first))} et {_esc(second)} sont {_blank(adj["m"])}.', ans, kind="gram")
        # gn / gn_full : accorder l'adjectif (ou le nom) dans un groupe nominal
        noun = W.pick(rng, [x for x in nouns if x["w"] not in body])
        pl = rng.random() < .55
        adj = W.pick(rng, [a for a in adjs if compatible(noun, a) and not (a.get("no_vowel") and noun.get("v"))])
        kind = W.pick(rng, ["def", "indef", "poss", "dem"])
        if mode == "gn_full" and pl and rng.random() < .35:
            noun_html = f'des {_blank(noun["w"])} {_esc(adj_form(adj, noun, pl))}' if not adj.get("pre") else \
                f'des {_esc(adj_form(adj, noun, pl))} {_blank(noun["w"])}'
            return _ex(f'{_esc(rng.choice(LEAD))} {noun_html}.', W.plural(noun), kind="gram")
        dtxt = W.det(noun, pl, kind)
        n_txt = W.plural(noun) if pl else noun["w"]
        lead = W.pick(rng, LEAD)
        if adj.get("pre"):
            np_html = f'{_esc(dtxt)}{"" if dtxt.endswith(chr(39)) else " "}{_blank(adj["m"])} {_esc(n_txt)}'
        else:
            np_html = f'{_esc(dtxt)}{"" if dtxt.endswith(chr(39)) else " "}{_esc(n_txt)} {_blank(adj["m"])}'
        return _ex(f'{_esc(lead)} {np_html}.', W.adj_form(adj, noun["g"], pl), kind="gram")
    return _uniq(one, rng, n)


def adj_form(adj: dict, noun: dict, pl: bool) -> str:        # alias lisible
    return W.adj_form(adj, noun["g"], pl)


FEM_PAIRS = [("un garçon", "une fille"), ("un voisin", "une voisine"), ("un ami", "une amie"), ("un frère", "une sœur"),
             ("un cousin", "une cousine"), ("un chat", "une souris"), ("mon oncle", "ma tante"), ("le facteur", "la factrice")]


def attr_sheet(rng: random.Random, d: float, n: int) -> list[Exercise]:
    """L'attribut du sujet s'accorde avec le sujet : « Les filles sont ____ (content). » -> contentes."""
    adjs = person_adjs()

    def one() -> Exercise:
        adj = W.pick(rng, adjs)
        r = rng.random()
        if r < .35:                                       # prénom
            g = "m" if rng.random() < .5 else "f"
            subj, pl = W.pick(rng, W.names(g)), False
        elif r < .8:                                      # personne (singulier ou pluriel)
            p = W.pick(rng, W.people())
            g, pl = p["g"], rng.random() < .5
            subj = W.cap(p["p"] if pl else p["s"])
        else:                                             # deux prénoms
            a, b = W.pick(rng, W.names("f")), W.pick(rng, W.names("m" if rng.random() < .5 else "f"))
            g, pl, subj = ("f" if b in W.names("f") else "m"), True, f"{a} et {b}"
        tense = W.pick(rng, ["present", "imparfait", "futur"])
        person = 5 if pl else 2
        verb = cj.conjugate("être", tense, person)
        return _ex(f'{_esc(W.cap(subj))} {_esc(verb)} {_blank(adj["m"])}.', W.adj_form(adj, g, pl), kind="gram")
    return _uniq(one, rng, n)


# ---------------------------------------------------------------------------------------------------------------
# Accord du verbe avec le sujet
# ---------------------------------------------------------------------------------------------------------------
SV_VERBS = ["chanter", "jouer", "parler", "marcher", "regarder", "danser", "travailler", "écouter", "manger", "finir",
            "choisir", "réussir", "grandir", "dormir", "courir", "nager", "attendre", "répondre", "lire", "écrire"]
INVERTED_VERBS = ["jouer", "chanter", "danser", "marcher", "dormir", "nager", "courir", "travailler"]
PLACES = ["Dans le jardin", "Près de la rivière", "Sur la place", "Dans la cour", "Au bord du lac"]
GROUPS = [("la plupart des", "élèves"), ("beaucoup d'", "enfants"), ("peu de", "voisins"), ("la plupart des", "voisines")]


def _frame(verb: str, third: bool = True, plural: bool = False) -> str:
    """Complément du verbe ; sans possessif de 3e personne (son, sa, ses) quand le sujet est je, tu, nous ou vous ;
    « leur(s) » à la place quand le sujet est pluriel."""
    f = W.frames().get(verb, "")
    if re.search(r"\b(son|sa|ses)\b", f):
        if not third:
            return ""
        if plural:
            f = re.sub(r"\bses\b", "leurs", f)
            f = re.sub(r"\b(son|sa)\b", "leur", f)
    return f


def sv_sheet(rng: random.Random, d: float, n: int, mode: str = "simple", tenses: list[str] | None = None) -> list[Exercise]:
    tenses = [t for t in (tenses or ["present"]) if t in TENSE_SET] or ["present"]
    nouns, people = W.nouns(), W.people()
    animals = [x for x in nouns if x["w"] in ("chat", "chien", "oiseau", "cheval", "animal", "souris")]

    def subject_np() -> tuple[str, bool]:
        r = rng.random()
        if r < .45:
            p = W.pick(rng, people)
            pl = rng.random() < .5
            return (p["p"] if pl else p["s"]), pl
        a = W.pick(rng, animals)
        pl = rng.random() < .5
        return W.with_det(a, pl, "def"), pl

    def one() -> Exercise:
        verb = W.pick(rng, SV_VERBS if mode != "inverted" else INVERTED_VERBS)
        tense = W.pick(rng, tenses)
        comp = _frame(verb)
        if mode == "inverted":
            subj, pl = subject_np()
            form = cj.conjugate(verb, tense, 5 if pl else 2)
            return _ex(f'{_esc(W.pick(rng, PLACES))}, {_blank(verb, cj.TENSES[tense])} {_esc(subj)}.', form, kind="gram")
        if mode == "far":
            head, pl = subject_np()
            other = W.pick(rng, [p for p in people if p["s"].startswith(("mon ", "ma "))])
            opl = not pl
            of = "de " + (other["p"] if opl else other["s"])
            form = cj.conjugate(verb, tense, 5 if pl else 2)
            return _ex(f'{_esc(W.cap(head))} {_esc(of)} {_blank(verb, cj.TENSES[tense])} {_esc(_frame(verb, True, pl))}.', form, kind="gram")
        if mode == "qui":
            r = rng.random()
            if r < .5:
                person = rng.choice([0, 1, 3, 4])
                who = {0: "moi", 1: "toi", 3: "nous", 4: "vous"}[person]
                form = cj.conjugate(verb, tense, person)
                return _ex(f'C\'est {who} qui {_blank(verb, cj.TENSES[tense])} {_esc(_frame(verb, False))}.', form, kind="gram")
            head, pl = subject_np()
            form = cj.conjugate(verb, tense, 5 if pl else 2)
            lead = "Ce sont" if pl else "C'est"
            return _ex(f'{lead} {_esc(head)} qui {_blank(verb, cj.TENSES[tense])} {_esc(_frame(verb, True, pl))}.', form, kind="gram")
        if mode == "collective":
            det, noun = W.pick(rng, GROUPS)
            sp = "" if det.endswith("'") else " "
            form = cj.conjugate(verb, tense, 5)
            return _ex(f'{_esc(W.cap(det))}{sp}{_esc(noun)} {_blank(verb, cj.TENSES[tense])} {_esc(_frame(verb, True, True))}.', form, kind="gram")
        if mode == "multiple":
            r = rng.random()
            if r < .6:
                a, b = rng.sample(W.names(), 2)
                person, subj = 5, f"{a} et {b}"
            elif r < .8:
                person, subj = 3, rng.choice(["Toi et moi", "Mon frère et moi", "Léa et moi"])
            else:
                person, subj = 4, rng.choice(["Toi et lui", "Toi et Léa", "Toi et ton frère"])
            form = cj.conjugate(verb, tense, person)
            return _ex(f'{_esc(subj)} {_blank(verb, cj.TENSES[tense])} {_esc(_frame(verb, True, True) if person == 5 else _frame(verb, False))}.', form, kind="gram")
        subj, pl = subject_np()                              # simple
        if rng.random() < .25:
            pron = W.pick(rng, ["il", "elle", "ils", "elles", "on"])
            pl = pron in ("ils", "elles")
            form = cj.conjugate(verb, tense, 5 if pl else 2)
            return _ex(f'{_esc(W.cap(pron))} {_blank(verb, cj.TENSES[tense])} {_esc(_frame(verb, True, pl))}.', form, kind="gram")
        form = cj.conjugate(verb, tense, 5 if pl else 2)
        return _ex(f'{_esc(W.cap(subj))} {_blank(verb, cj.TENSES[tense])} {_esc(_frame(verb, True, pl))}.', form, kind="gram")
    return _uniq(one, rng, n)


# ---------------------------------------------------------------------------------------------------------------
# Participe passé
# ---------------------------------------------------------------------------------------------------------------
COD_VERBS = ["voir", "prendre", "mettre", "perdre", "trouver", "acheter", "apporter", "oublier", "choisir", "recevoir",
             "écrire", "lire", "laver", "ranger", "finir", "ouvrir"]
AUX_ETRE = ["aller", "venir", "partir", "arriver", "entrer", "rester", "tomber", "monter", "sortir", "rentrer", "descendre"]
SEUL_VERBS = ["fermer", "ouvrir", "perdre", "cacher", "couper", "casser", "peindre", "écrire", "cueillir", "laver"]
PRON_DIRECT = ["laver", "lever", "regarder", "habiller", "coucher", "promener", "dépêcher", "réveiller"]
PRON_INDIRECT = ["parler", "téléphoner", "sourire", "écrire", "plaire"]
OBJECTS = [("livre", "m"), ("clé", "f"), ("pomme", "f"), ("lettre", "f"), ("boîte", "f"), ("cahier", "m"), ("crayon", "m"),
           ("robe", "f"), ("tarte", "f"), ("jouet", "m"), ("sac", "m"), ("bague", "f")]


def _pp(verb: str, g: str = "m", pl: bool = False) -> str:
    if verb in cj.verbs():
        return cj.participle(verb, g, pl)
    pp = verb[:-2] + "é" if verb.endswith("er") else verb
    pp += "e" if g == "f" else ""
    return pp + ("s" if pl and not pp.endswith("s") else "")


_EXTRA_PP = {"apporter": "apporté", "oublier": "oublié", "cacher": "caché", "couper": "coupé", "casser": "cassé",
             "cueillir": "cueilli", "fermer": "fermé", "habiller": "habillé", "coucher": "couché", "dépêcher": "dépêché",
             "réveiller": "réveillé", "téléphoner": "téléphoné", "sourire": "souri"}


def _pp_of(verb: str, g: str = "m", pl: bool = False) -> str:
    base = _EXTRA_PP.get(verb) or (cj.participle(verb) if verb in cj.verbs() else verb[:-2] + "é")
    if g == "f":
        base += "e"
    if pl and not base.endswith(("s", "x")):
        base += "s"
    return base


def pp_sheet(rng: random.Random, d: float, n: int, mode: str = "avoir_simple") -> list[Exercise]:
    """mode : avoir_simple | avoir_cod | etre | seul | pron | en_l | inf | imp | mix"""
    def one(m: str | None = None) -> Exercise:
        m = m or mode
        if m == "mix":
            m = W.pick(rng, ["avoir_simple", "avoir_cod", "etre", "seul", "pron"])
        g = "m" if rng.random() < .5 else "f"
        pl = rng.random() < .5
        if m == "avoir_simple":
            verb = W.pick(rng, ["chanter", "manger", "finir", "choisir", "voir", "prendre", "mettre", "lire", "écrire", "faire",
                                "dire", "boire", "perdre", "comprendre", "ouvrir"])
            who = rng.choice(["elle a", "ils ont", "Léa a", "mon frère a", "elles ont", "le voisin a"])
            tail = _frame(verb)
            return _ex(f'Hier, {_esc(who)} {_blank(verb, "participe passé")} {_esc(tail)}.', _pp_of(verb), kind="gram")
        if m == "avoir_cod":
            verb = W.pick(rng, COD_VERBS)
            obj, og = W.pick(rng, OBJECTS)
            opl = rng.random() < .5
            noun = {"w": obj, "g": og}
            who = W.pick(rng, W.names())
            np_ = W.with_det(noun, opl, "def")
            end = "sont dans le sac" if opl else "est dans le sac"
            return _ex(f'{_esc(W.cap(np_))} que {_esc(who)} a {_blank(verb, "participe passé")} {end}.', _pp_of(verb, og, opl), kind="gram")
        if m == "etre":
            verb = W.pick(rng, AUX_ETRE)
            p = W.pick(rng, W.people())
            pl = rng.random() < .5
            subj = W.cap(p["p"] if pl else p["s"])
            aux = "sont" if pl else "est"
            time = W.pick(rng, ["hier", "ce matin", "tôt", "la semaine dernière"])
            return _ex(f'{_esc(subj)} {aux} {_blank(verb, "participe passé")} {_esc(time)}.', _pp_of(verb, p["g"], pl), kind="gram")
        if m == "seul":
            verb = W.pick(rng, SEUL_VERBS)
            noun = W.pick(rng, [x for x in W.nouns() if x["w"] in ("porte", "fenêtre", "boîte", "livre", "robe", "fleur", "clé", "tarte", "tableau", "jardin")])
            pl = rng.random() < .5
            np_ = W.with_det(noun, pl, "indef")
            tail = "attirent l'attention" if pl else "attire l'attention"
            return _ex(f'{_esc(W.cap(np_))} {_blank(verb, "participe passé")} {tail}.', _pp_of(verb, noun["g"], pl), kind="gram")
        if m == "pron":
            direct = rng.random() < .7
            verb = W.pick(rng, PRON_DIRECT if direct else PRON_INDIRECT)
            p = W.pick(rng, W.people())
            pl = rng.random() < .5
            subj = W.cap(p["p"] if pl else p["s"])
            aux = "se sont" if pl else "s'est"
            ans = _pp_of(verb, p["g"], pl) if direct else _pp_of(verb)
            return _ex(f'{_esc(subj)} {aux} {_blank(verb, "participe passé")} hier.', ans, kind="gram")
        if m == "en_l":
            if rng.random() < .5:                                   # en : invariable
                verb = W.pick(rng, ["manger", "acheter", "prendre", "choisir", "finir", "perdre"])
                noun = W.pick(rng, [x for x in W.nouns() if x["w"] in ("pomme", "gâteau", "tarte", "livre", "crayon", "cadeau")])
                return _ex(f'Des {_esc(W.plural(noun))}, j\'en ai {_blank(verb, "participe passé")} beaucoup.', _pp_of(verb), kind="gram")
            verb = W.pick(rng, ["lire", "voir", "prendre", "mettre", "perdre", "finir", "écrire"])
            obj, og = W.pick(rng, OBJECTS)
            noun = {"w": obj, "g": og}
            who = rng.choice(["je", "tu", "elle", "on"])
            aux = {"je": "l'ai", "tu": "l'as", "elle": "l'a", "on": "l'a"}[who]
            return _ex(f'{_esc(W.cap(W.with_det(noun, False, "dem")))}, {who} {aux} {_blank(verb, "participe passé")} hier.', _pp_of(verb, og, False), kind="gram")
        if m == "inf":                                              # participe suivi d'un infinitif
            if rng.random() < .6:                                   # le complément fait l'action : il s'accorde
                p = W.pick(rng, W.people())
                pl = rng.random() < .6
                np_ = W.cap(p["p"] if pl else p["s"])
                verb = W.pick(rng, ["voir", "entendre", "regarder"])
                action = W.pick(rng, ["chanter", "jouer", "courir", "danser"])
                tail = "ont gagné" if pl else "a gagné"
                return _ex(f'{_esc(np_)} que j\'ai {_blank(verb, "participe passé")} {action} {tail}.', _pp_of(verb, p["g"], pl), kind="gram")
            thing = W.pick(rng, ["la chanson", "la musique", "la mélodie"])     # la chose n'agit pas : invariable
            action = W.pick(rng, ["chanter", "jouer"])
            return _ex(f'{_esc(W.cap(thing))} que j\'ai {_blank("entendre", "participe passé")} {action} me plaît.', "entendu", kind="gram")
        if m == "imp":
            verb, tail = W.pick(rng, [("falloir", "Les efforts qu'il a {} fournir ont payé."), ("pleuvoir", "Les jours qu'il a {}, nous sommes restés à la maison."),
                                      ("neiger", "Les semaines qu'il a {}, la route était fermée."), ("faire", "Les chaleurs qu'il a {} cet été étaient fortes.")])
            ans = {"falloir": "fallu", "pleuvoir": "plu", "neiger": "neigé", "faire": "fait"}[verb]
            return _ex(tail.replace("{}", _blank(verb, "participe passé")), ans, kind="gram")
        raise ValueError(m)
    return _uniq(one, rng, n)


# ---------------------------------------------------------------------------------------------------------------
# Mode, hypothèses, concordance
# ---------------------------------------------------------------------------------------------------------------
SUBJ_TRIGGERS = ["Il faut", "Je veux", "Je souhaite", "Il est possible", "Je doute", "Il vaut mieux"]
SUBJ_CONJ = ["Pour", "Bien", "Avant"]                       # + « que »
IND_TRIGGERS = ["Je pense", "Je sais", "Il est certain", "Je crois", "Je vois", "Il paraît"]
MODE_VERBS = ["venir", "faire", "prendre", "finir", "chanter", "partir", "pouvoir", "savoir", "aller", "avoir", "être", "voir"]
SI_MAIN = ["nous irions au parc", "je serais content", "elle chanterait", "ils viendraient nous voir", "on jouerait dehors"]
SI_CLAUSE = ["Si j'avais plus de temps", "Si nous avions un jardin", "Si tu étais là", "Si le soleil brillait", "Si c'était possible"]


def _subject_label(rng: random.Random, person: int, form: str) -> str:
    subj = {2: rng.choice(["il", "elle", "on"]), 5: rng.choice(["ils", "elles"])}.get(person)
    return cj.pronoun(person, form, subj)


def mode_sheet(rng: random.Random, d: float, n: int, kind: str = "mode") -> list[Exercise]:
    """kind : mode (subjonctif ou indicatif) | si (hypothèses avec si) | concordance"""
    from .conjugation_gen import _que

    def one() -> Exercise:
        person = rng.choice([0, 1, 2, 3, 4, 5])
        if kind == "si":
            if rng.random() < .5:                              # Si + subject + imparfait, … conditionnel
                verb = W.pick(rng, ["avoir", "pouvoir", "finir", "venir", "faire", "aller", "chanter", "partir", "savoir", "prendre"])
                form = cj.conjugate(verb, "imparfait", person)
                label = _subject_label(rng, person, form)
                si = {"il": "S'il", "ils": "S'ils"}.get(label, "Si " + label)
                return _ex(f'{_esc(si)} {_blank(verb + ", imparfait")}, {_esc(W.pick(rng, SI_MAIN))}.', form, kind="gram")
            verb = W.pick(rng, ["acheter", "partir", "voyager", "chanter", "finir", "venir"])
            form = cj.conjugate(verb, "conditionnel", person)
            label = _subject_label(rng, person, form)
            return _ex(f'{_esc(W.pick(rng, SI_CLAUSE))}, {_esc(label)} {_blank(verb + ", conditionnel")}.', form, kind="gram")
        if kind == "concordance":
            v2 = W.pick(rng, ["venir", "partir", "finir", "chanter", "arriver", "réussir"])
            who = W.pick(rng, W.names())
            g = "f" if who in W.names("f") else "m"
            pron = "qu'elle" if g == "f" else "qu'il"
            if rng.random() < .5:
                form = cj.conjugate(v2, "conditionnel", 2, gender=g)
                return _ex(f'Hier, {_esc(who)} a dit {pron} {_blank(v2 + ", conditionnel")} demain.', form, kind="gram")
            form = cj.conjugate(v2, "plus_que_parfait", 2, gender=g)
            return _ex(f'{_esc(who)} a dit {pron} {_blank(v2 + ", plus-que-parfait")} la veille.', form, kind="gram")
        verb = W.pick(rng, MODE_VERBS)
        if rng.random() < .55:                                 # subjonctif
            form = cj.conjugate(verb, "subjonctif", person)
            label = _subject_label(rng, person, form)
            lead = W.pick(rng, SUBJ_TRIGGERS + SUBJ_CONJ)
            return _ex(f'{_esc(lead)} {_que(label)}{_esc(label)} {_blank(verb + ", subjonctif")}.'.replace("que  ", "que "), form, kind="gram")
        form = cj.conjugate(verb, "present", person)
        label = _subject_label(rng, person, form)
        lead = W.pick(rng, IND_TRIGGERS)
        return _ex(f'{_esc(lead)} {_que(label)}{_esc(label)} {_blank(verb + ", présent")}.', form, kind="gram")
    return _uniq(one, rng, n)


# ---------------------------------------------------------------------------------------------------------------
# Mots invariables, nombres, noms composés
# ---------------------------------------------------------------------------------------------------------------
def tout_quelque_sheet(rng: random.Random, d: float, n: int) -> list[Exercise]:
    nouns = [x for x in W.nouns() if x["w"] in ("livre", "cahier", "robe", "voiture", "table", "chaise", "ballon", "vélo", "sac",
                                                   "jouet", "fenêtre", "porte", "tarte", "gâteau", "pomme")]

    def one() -> Exercise:
        noun = W.pick(rng, nouns)
        pl = rng.random() < .5
        if rng.random() < .6:                              # tout, toute, tous, toutes + déterminant
            ans = {("m", False): "tout", ("f", False): "toute", ("m", True): "tous", ("f", True): "toutes"}[(noun["g"], pl)]
            verb = W.pick(rng, ["acheté", "trouvé", "rangé", "regardé"]) if noun["w"] not in ("tarte", "gâteau", "pomme") else \
                W.pick(rng, ["mangé", "acheté", "trouvé"])
            return _ex(f'Elle a {verb} {_blank("tout")} {_esc(W.with_det(noun, pl, "def"))}.', ans, kind="gram")
        verb = W.pick(rng, ["acheté", "trouvé", "vu"])          # quelque(s)
        return _ex(f'J\'ai {verb} {_blank("quelque")} {_esc(W.plural(noun))}.', "quelques", kind="gram")
    return _uniq(one, rng, n)


def nombres_sheet(rng: random.Random, d: float, n: int, compounds: bool = False) -> list[Exercise]:
    def num() -> Exercise:
        pool = [rng.choice([80, 200, 300, 400, 700, 800, 1080, 2080, 3000, 1000, 9000]),
                rng.choice([81, 83, 88, 92, 95, 99, 71, 77, 91]),
                rng.choice([201, 230, 380, 480, 505, 640, 783, 1234, 2500, 4096, 3540]),
                rng.randint(21, 99), rng.randint(100, 999), rng.randint(1000, 9999)]
        v = W.pick(rng, pool)
        return _ex(f'Écris en lettres : <b>{v:,}</b> {_blank("nombre")}'.replace(",", " "), W.number_fr(v), kind="gram")

    def comp() -> Exercise:
        s, p = W.pick(rng, W.COMPOUNDS)
        return _ex(f'{_esc(W.cap(s))} <span class="ar">→</span> {_blank("pluriel")}', p, kind="gram")
    return _uniq(comp if compounds else num, rng, n)


# ---------------------------------------------------------------------------------------------------------------
# Routage des thèmes du curriculum
# ---------------------------------------------------------------------------------------------------------------
def gram_sheet(theme: str, rng: random.Random, d: float, n: int, tenses: list[str] | None = None, depth: int = 0) -> list[Exercise]:
    """Exercices de grammaire pour un thème du curriculum (voir curriculum.yaml, clé gram)."""
    t = theme.lower()
    if t.startswith(("mélange", "accords", "les accords")):
        parts = [gn_sheet(rng, d, 6, "gn_full"), sv_sheet(rng, d, 6, "simple", tenses), attr_sheet(rng, d, 4), pp_sheet(rng, d, 6, "mix")]
        return _blend(rng, parts, n)
    if "participe passé" in t or "participe" in t:
        if "avec être" in t:
            return pp_sheet(rng, d, n, "etre")
        if "seul" in t:
            return pp_sheet(rng, d, n, "seul")
        if "pronominaux" in t:
            return pp_sheet(rng, d, n, "pron")
        if "« en »" in t or "l'" in t:
            return pp_sheet(rng, d, n, "en_l")
        if "infinitif" in t:
            return pp_sheet(rng, d, n, "inf")
        if "impersonnels" in t:
            return _blend(rng, [pp_sheet(rng, d, 8, "imp"), pp_sheet(rng, d, 14, "avoir_cod")], n)
        if "cas difficiles" in t or "révision" in t:
            return pp_sheet(rng, d, n, "mix")
        if "formes" in t:
            return pp_sheet(rng, d, n, "avoir_simple")
        if "complément direct" in t or "avant" in t or "complet" in t:
            return _blend(rng, [pp_sheet(rng, d, 14, "avoir_cod"), pp_sheet(rng, d, 6, "avoir_simple")], n)
        return _blend(rng, [pp_sheet(rng, d, 10, "avoir_cod"), pp_sheet(rng, d, 10, "avoir_simple")], n)
    if "pronominaux" in t:
        return pp_sheet(rng, d, n, "pron")
    if "complément direct" in t:
        return _blend(rng, [pp_sheet(rng, d, 14, "avoir_cod"), pp_sheet(rng, d, 6, "en_l")], n)
    if "attribut" in t:
        return attr_sheet(rng, d, n)
    if "nombres" in t:
        return nombres_sheet(rng, d, n)
    if "mots composés" in t:
        return nombres_sheet(rng, d, n, compounds=True)
    if "tout" in t and "même" in t:
        return tout_quelque_sheet(rng, d, n)
    if "concordance" in t and "hypoth" in t:
        return _blend(rng, [mode_sheet(rng, d, 12, "si"), mode_sheet(rng, d, 8, "concordance")], n)
    if "hypoth" in t:
        return mode_sheet(rng, d, n, "si")
    if "concordance" in t:
        return _blend(rng, [mode_sheet(rng, d, 12, "concordance"), mode_sheet(rng, d, 8, "si")], n)
    if "mode" in t:
        return mode_sheet(rng, d, n, "mode")
    if "pluriel des noms" in t:
        return gn_sheet(rng, d, n, "plural")
    if "féminin" in t:
        return gn_sheet(rng, d, n, "feminine")
    if "gn complexe" in t or "gn avec compléments" in t:
        return _blend(rng, [gn_sheet(rng, d, 12, "gn_complex"), gn_sheet(rng, d, 10, "gn_full")], n)
    if "noms collectifs" in t:
        return sv_sheet(rng, d, n, "collective", tenses)
    if "sujets multiples" in t:
        return sv_sheet(rng, d, n, "multiple", tenses)
    if "inversé" in t:
        return _blend(rng, [sv_sheet(rng, d, 12, "far", tenses), sv_sheet(rng, d, 8, "inverted", tenses)], n)
    if "éloigné" in t:
        return sv_sheet(rng, d, n, "far", tenses)
    if "qui" in t.split() or "« qui »" in t or "pronom relatif" in t:
        return sv_sheet(rng, d, n, "qui", tenses)
    if "sujet-verbe complexe" in t:
        return _blend(rng, [sv_sheet(rng, d, 7, "far", tenses), sv_sheet(rng, d, 7, "qui", tenses), sv_sheet(rng, d, 6, "inverted", tenses)], n)
    if re.search(r"\bgn\b", t) or "adjectif" in t:
        return gn_sheet(rng, d, n, "gn_full" if "complet" in t else "gn")
    if "sujet" in t or "verbe" in t:
        return sv_sheet(rng, d, n, "simple", tenses)
    return _blend(rng, [gn_sheet(rng, d, 7, "gn"), sv_sheet(rng, d, 7, "simple", tenses), attr_sheet(rng, d, 6)], n)


def _blend(rng: random.Random, parts: list[list[Exercise]], n: int) -> list[Exercise]:
    out = [e for p in parts for e in p]
    rng.shuffle(out)
    return out[:n]
