"""Homophones (a / à, et / est…) et infinitif ou participe passé (é / er / ez) : un mot à écrire dans l'encadré de réponse."""
from __future__ import annotations

import html as _h
import random
import re
from functools import lru_cache
from pathlib import Path

import yaml

from .. import conjugation as cj
from .. import words as W
from .base import Exercise
from .grammar_gen import _blank, _ex, _frame

BANK = Path(__file__).resolve().parents[1] / "lexicon" / "homophones.yaml"

# Éléments du curriculum (clé « hom », séparés par des virgules) -> groupe de la banque
ITEM_GROUP = {
    "a / à": "a_à", "et / est": "et_est", "on / ont": "on_ont", "on / on n'": "on_ont", "son / sont": "son_sont",
    "ce / se": "ce_se", "ces / ses": "ces_ses", "ses / ces": "ces_ses", "ou / où": "ou_où", "mais / mes": "mais_mes", "la / là / l'a": "la_là_l'a",
    "leur / leurs": "leur_leurs", "peu / peut / peux": "peu_peut_peux", "quel / qu'elle": "quel_quelle",
    "quel / quelle / qu'elle": "quel_quelle", "c'est / s'est": "c_est_s_est", "sait / c'est": "sait_c_est",
    "sait / sais": "sait_sais", "si / s'y": "si_s_y", "ni / n'y": "ni_n_y", "sans / s'en": "sans_s_en_c_en",
    "sans / s'en / c'en": "sans_s_en_c_en", "quand / quant": "quand_quant_qu_en", "quand / quant / qu'en": "quand_quant_qu_en",
    "quoique / quoi que": "quoique_quoi_que", "parce que / par ce que": "parce_que_par_ce_que", "plutôt / plus tôt": "plutôt_plus_tôt",
    "quelque / quel que": "quelque_quel_que", "tout / tous": "tout_tous",
}
INF_PP_ITEMS = ("é / er / ez", "infinitif ou participe passé")


@lru_cache(maxsize=1)
def bank() -> dict:
    return yaml.safe_load(BANK.read_text(encoding="utf-8"))["groups"]


def parse_theme(theme: str) -> tuple[list[str], bool, bool]:
    """(groupes de la banque, contient inf/PP, est une révision) pour un thème « hom » du curriculum."""
    groups, inf_pp, review = [], False, False
    low = theme.lower()
    if low.startswith(("révision", "mélange")):
        return [], False, True
    for item in [i.strip() for i in theme.split(",")]:
        key = item.lower()
        if key.startswith(INF_PP_ITEMS) or "inf/pp" in key:
            inf_pp = True
        elif item in ITEM_GROUP:
            groups.append(ITEM_GROUP[item])
        elif key in ITEM_GROUP:
            groups.append(ITEM_GROUP[key])
    return list(dict.fromkeys(groups)), inf_pp, review


def _fill(rng: random.Random, template: str) -> str:
    out = template
    for key, g in (("{N}", None), ("{F}", "f"), ("{M}", "m")):
        if key in out:
            out = out.replace(key, W.pick(rng, W.names(g)), 1)
    return out


def hom_sheet(rng: random.Random, d: float, n: int, group_ids: list[str]) -> list[Exercise]:
    """n phrases à compléter avec le bon homophone ; les groupes alternent, ainsi que les mots de chaque groupe."""
    group_ids = [g for g in group_ids if g in bank()] or ["a_à"]
    out: list[Exercise] = []
    seen: set[str] = set()
    k = 0
    guard = 0
    while len(out) < n and guard < 3000:
        guard += 1
        gid = group_ids[k % len(group_ids)]
        grp = bank()[gid]
        word = grp["words"][(k // len(group_ids)) % len(grp["words"])] if guard < 400 else W.pick(rng, grp["words"])
        k += 1
        tpl = W.pick(rng, grp["items"][word])
        text = _fill(rng, tpl)
        if text in seen and guard < 1500:
            continue
        seen.add(text)
        hint = " / ".join(grp["words"])
        shown = _h.escape(text).replace("___", f'<span class="bl"></span> <i class="vb">({_h.escape(hint)})</i>', 1)
        answer = word[:1].upper() + word[1:] if text.startswith("___") else word
        out.append(_ex(shown, answer, kind="hom"))
    rng.shuffle(out)
    return out[:n]


# ---------------------------------------------------------------------------------------------------------------
# Infinitif (er), participe passé (é), 2e personne du pluriel (ez)
# ---------------------------------------------------------------------------------------------------------------
INF_LEADS = ["Il faut", "Elle veut", "Nous allons", "Je dois", "Tu peux", "Ils vont", "Il aime", "Elle essaie de", "Je commence à",
             "Nous finissons de", "Elle sait", "On peut"]
G1_VERBS = ["chanter", "jouer", "parler", "marcher", "regarder", "danser", "travailler", "donner", "trouver", "porter", "écouter",
            "demander", "laver", "dessiner", "arriver", "rester", "monter", "ranger", "nager", "nettoyer", "acheter"]


def inf_pp_sheet(rng: random.Random, d: float, n: int, with_ez: bool = True) -> list[Exercise]:
    from .grammar_gen import _uniq
    verbs = [v for v in G1_VERBS if v in W.frames()]

    def one() -> Exercise:
        verb = W.pick(rng, verbs)
        r = rng.random()
        if r < .4:                                          # participe passé : avoir + é
            who, third = W.pick(rng, [("elle a", True), ("ils ont", True), ("Léa a", True), ("mon frère a", True), ("j'ai", False),
                                      ("nous avons", False), ("tu as", False)])
            plural = who.startswith("ils")
            tail = _frame(verb, third, plural)
            return _ex(f'Hier, {_h.escape(who)} {_blank(verb)} {_h.escape(tail)}.', cj.participle(verb), kind="hom")
        if r < .55 or not with_ez:                          # infinitif : après un verbe ou une préposition
            tail = _h.escape(_frame(verb, False))
            if rng.random() < .65:
                return _ex(f'{_h.escape(W.pick(rng, INF_LEADS))} {_blank(verb)} {tail}.', verb, kind="hom")
            lead = W.pick(rng, ["Pour", "Sans", "Avant de"])
            return _ex(f'{lead} {_blank(verb)} {tail}, il faut du courage.'.replace(" ,", ","), verb, kind="hom")
        if r < .7 or not with_ez:                           # après avoir + participe passé
            tail = _h.escape(_frame(verb, False))
            return _ex(f'Après avoir {_blank(verb)} {tail}, nous sommes rentrés.'.replace(" ,", ","), cj.participle(verb), kind="hom")
        tail = _h.escape(_frame(verb, False))                # vous + -ez
        return _ex(f'Vous {_blank(verb)} {tail}.', cj.conjugate(verb, "present", 4), kind="hom")
    return _uniq(one, rng, n)
