"""Construit une feuille de français (a recto / b verso) à partir du curriculum.

La position de la feuille dans son bloc de 10 fixe l'approche (voir curriculum.yaml) :
  1, 2, 4  conjugaison · 7 conjugaison mélangée · 3, 6 grammaire · 5 homophones (et infinitif / participe passé)
  8 dictée à trous · 9 révision mixte · 10 dictée (avec narration audio)."""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

from ..generators.base import Exercise, rng_for
from ..generators.conjugation_gen import conj_sheet
from ..generators.dictation_gen import dictee_exercises, dictee_sentences, trous_sheet
from ..generators.grammar_gen import gram_sheet
from ..generators.homophone_gen import hom_sheet, inf_pp_sheet, parse_theme

CURRICULUM = Path(__file__).resolve().parents[1] / "curriculum" / "curriculum.yaml"
LEVELS = ["P5", "P6", "S1", "S2", "S3", "S4", "S5"]
SHEETS_PER_LEVEL = 100
PER_SHEET = 20                      # 10 exercices par page, recto et verso
TROUS_N = 5                         # dictée à trous : 5 phrases, un verbe à écrire dans chacune

# position dans le bloc -> approche
APPROACH = {1: "conj", 2: "conj", 3: "gram", 4: "conj", 5: "hom", 6: "gram", 7: "conj_mix", 8: "dictee_trous",
            9: "mix", 10: "dictee"}
APPROACH_NAME = {"conj": "Conjugaison", "conj_mix": "Conjugaison mélangée", "gram": "Grammaire", "hom": "Homophones",
                 "dictee_trous": "Dictée à trous", "mix": "Révision mixte", "dictee": "Dictée"}


def sheet_code(level: str, number: int) -> str:
    return f"{level}{number}" if len(level) == 1 else f"{level}-{number}"


@lru_cache(maxsize=1)
def load_curriculum() -> dict:
    return yaml.safe_load(CURRICULUM.read_text(encoding="utf-8"))["levels"]


@dataclass
class Sheet:
    level: str
    number: int            # 1..100
    title: str
    generator: str
    ts_min: int
    ts_max: int
    a: list[Exercise]
    b: list[Exercise]
    subject: str = "french"
    approach: str = "conj"
    say: list[str] = field(default_factory=list)      # dictée : phrases lues à voix haute (jamais affichées)

    @property
    def code(self) -> str:
        return sheet_code(self.level, self.number)


def _block_and_pos(level: str, number: int) -> tuple[int, int, dict, dict]:
    lv = load_curriculum()[level]
    idx = (number - 1) // 10
    pos = (number - 1) % 10 + 1
    return idx, pos, lv["blocks"][idx], lv


def _ts(lv: dict, approach: str) -> list[int]:
    key = "dictee" if approach == "dictee" else "conj" if approach in ("conj", "conj_mix") else "other"
    return lv["ts"][key]


def block_of(level: str, number: int) -> tuple[int, dict]:
    """(indice du bloc, {title, tmin, tmax, gen}) : même forme que subjects.math.sheets.builder.block_of."""
    idx, pos, blk, lv = _block_and_pos(level, number)
    approach = APPROACH[pos]
    ts = _ts(lv, approach)
    return idx, {"title": blk["title"], "gen": approach, "tmin": ts[0], "tmax": ts[1], "blocks": lv["blocks"]}


def sheets_per_day(ts_min: int, ts_max: int, target_minutes: float = 12.5) -> int:
    return max(1, min(4, round(target_minutes / ((ts_min + ts_max) / 2))))


def difficulty(level: str, number: int) -> float:
    return min(1.0, ((number - 1) % 10) / 9 * 0.8 + 0.2)


def _seen_up_to(lv: dict, idx: int) -> tuple[list[str], list[str]]:
    """Temps et familles de verbes vus depuis le début du niveau jusqu'au bloc idx compris."""
    tenses: list[str] = []
    pools: list[str] = []
    for blk in lv["blocks"][: idx + 1]:
        for t in blk["tenses"]:
            if t not in tenses:
                tenses.append(t)
        for p in blk["pools"]:
            if p not in pools:
                pools.append(p)
    return tenses, pools


def _seen_hom(level: str, idx: int) -> tuple[list[str], bool]:
    """Groupes d'homophones vus depuis le début du programme jusqu'à ce bloc (révisions), et si l'infinitif / participe passé a été vu."""
    cur = load_curriculum()
    groups: list[str] = []
    inf_pp = False
    for lvl in LEVELS:
        blocks = cur[lvl]["blocks"] if lvl != level else cur[lvl]["blocks"][: idx + 1]
        for blk in blocks:
            g, ip, _ = parse_theme(blk["hom"])
            groups += [x for x in g if x not in groups]
            inf_pp = inf_pp or ip
        if lvl == level:
            break
    return groups, inf_pp


def _hom_exercises(rng, d: float, n: int, theme: str, level: str, idx: int) -> list[Exercise]:
    groups, inf_pp, review = parse_theme(theme)
    if "rares" in theme.lower():
        groups = ["quoique_quoi_que", "parce_que_par_ce_que", "quand_quant_qu_en", "sans_s_en_c_en", "quelque_quel_que", "plutôt_plus_tôt"]
    if review or not (groups or inf_pp):
        groups, inf_pp = _seen_hom(level, idx)
        # une révision revient surtout sur les groupes les plus récents
        groups = groups[-8:]
    if groups and inf_pp:
        k = max(4, n // 4)
        out = inf_pp_sheet(rng, d, k) + hom_sheet(rng, d, n - k, groups)
        rng.shuffle(out)
        return out[:n]
    if inf_pp:
        return inf_pp_sheet(rng, d, n)
    return hom_sheet(rng, d, n, groups)


def build_sheet(level: str, number: int) -> Sheet:
    idx, pos, blk, lv = _block_and_pos(level, number)
    approach = APPROACH[pos]
    rng = rng_for(level, idx, number)
    d = difficulty(level, number)
    seen_t, seen_p = _seen_up_to(lv, idx)
    ts = _ts(lv, approach)
    say: list[str] = []
    if approach == "dictee":
        sentences = dictee_sentences(level, idx)
        exs = dictee_exercises(sentences)
        half = (len(exs) + 1) // 2 if len(exs) <= 4 else 3        # 4 phrases : 2 + 2 ; 5 phrases : 3 + 2
        say = sentences
        title = f"Dictée · {blk['title']}"
        return Sheet(level, number, title, approach, ts[0], ts[1], exs[:half], exs[half:], approach=approach, say=say)
    if approach == "dictee_trous":
        exs = trous_sheet(rng, d, TROUS_N, blk["pools"], blk["tenses"])
        title = f"Dictée à trous · {blk['title']}"
        return Sheet(level, number, title, approach, ts[0], ts[1], exs[:3], exs[3:], approach=approach)
    if approach in ("conj", "conj_mix"):
        if approach == "conj":
            if pos == 1:
                tenses, pools = blk["tenses"], blk["pools"][:1]
            elif pos == 2:
                tenses, pools = blk["tenses"], blk["pools"]
            else:
                before = lv["blocks"][idx - 1]["tenses"] if idx else []
                tenses, pools = list(dict.fromkeys(blk["tenses"] + before)), blk["pools"]
        else:
            tenses, pools = seen_t, seen_p
        exs = conj_sheet(rng, d, PER_SHEET, pools, tenses)
        title = f"{APPROACH_NAME[approach]} · {blk['title']}"
    elif approach == "gram":
        exs = gram_sheet(blk["gram"], rng, d, PER_SHEET, blk["tenses"])
        title = f"Grammaire · {blk['gram']}"
    elif approach == "hom":
        exs = _hom_exercises(rng, d, PER_SHEET, blk["hom"], level, idx)
        title = f"Homophones · {blk['hom']}"
    else:                                                          # révision mixte du bloc : conjugaison, grammaire, homophones
        parts = [conj_sheet(rng, d, 8, blk["pools"], blk["tenses"]),
                 gram_sheet(blk["gram"], rng, d, 6, blk["tenses"]),
                 _hom_exercises(rng, d, 6, blk["hom"], level, idx)]
        exs = [e for p in parts for e in p]
        rng.shuffle(exs)
        title = f"Révision mixte · {blk['title']}"
    half = PER_SHEET // 2
    return Sheet(level, number, title, approach, ts[0], ts[1], exs[:half], exs[half:PER_SHEET], approach=approach)
