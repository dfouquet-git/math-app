import json
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ocr import grading_text as gt  # noqa: E402
from ocr import letter_fake as lf  # noqa: E402
from ocr import letters  # noqa: E402
from ocr import segment_text as stx  # noqa: E402
from ocr.segment import Stroke  # noqa: E402

needs_glyphs = pytest.mark.skipif(not lf.available(), reason="glyphes MathWriting absents (data/cache/mathwriting)")


def _pts(*xy):
    return [(x, y, i, .5) for i, (x, y) in enumerate(xy)]


def test_mark_shapes():
    H = 40
    assert stx.mark_type(Stroke(_pts((100, 50), (101, 51))), H) == "dot"
    assert stx.mark_type(Stroke(_pts((100, 58), (105, 54), (110, 50))), H) == "acute"        # monte vers la droite : /
    assert stx.mark_type(Stroke(_pts((100, 50), (105, 54), (110, 58))), H) == "grave"        # descend vers la droite : \
    assert stx.mark_type(Stroke(_pts((100, 58), (105, 52), (110, 48), (115, 52), (120, 58))), H) == "circ"
    assert stx.mark_type(Stroke(_pts((100, 90), (102, 96))), H, below=True) == "cedil"


def test_fault_variants_cover_common_errors():
    v = gt.fault_variants("chanterons")
    assert "chanteront" in v and "chanteron" in v
    a = gt.fault_variants("achèterai")
    assert "acheterai" in a and "achéterai" in a and "achèterais" in a
    m = gt.fault_variants("mangé")
    assert "manger" in m and "mangez" in m and "mangée" in m and "mangés" in m
    assert "jetterons" not in gt.fault_variants("jetterons") and "jeterons" in gt.fault_variants("jetterons")


@needs_glyphs
def test_segmentation_counts_letters_accents_and_spaces():
    r = stx.segment(lf.fake_word("êtes allé", random.Random(1), holdout=False))
    letters_ = [g for g in r.groups if g.kind == "letter"]
    assert len(letters_) == 8 and len(r.spaces) == 1
    assert letters_[0].mark_types == ["circ"]                          # ê
    assert letters_[-1].mark_types == ["acute"]                        # é
    assert stx.segment([]).blank


@needs_glyphs
def test_written_word_is_confirmed_and_faults_never_are():
    ok = n = 0
    for w in ["chanterons", "avons mangé", "reçoivent", "voudrais", "appellerons", "préféré"]:
        for seed in range(3):
            n += 1
            ok += gt.assess_text(lf.fake_word(w, random.Random(seed), holdout=False), [w])["state"] == "ok"
    assert ok >= 0.4 * n, (ok, n)                                       # lettres vues à l'entraînement : lecture sûre
    false_ok = tot = 0
    for w in ["chanterons", "finissent", "achèterai", "voudrais"]:
        variants = gt.fault_variants(w)
        for v in random.Random(1).sample(variants, 6):
            tot += 1
            false_ok += gt.assess_text(lf.fake_word(v, random.Random(2), holdout=False), [w])["state"] == "ok"
    assert false_ok <= 1, (false_ok, tot)                              # une faute écrite n'est (presque) jamais confirmée


@needs_glyphs
def test_alternatives_accept_every_agreement():
    w = "êtes allée"
    a = gt.assess_text(lf.fake_word(w, random.Random(3), holdout=False), ["êtes allé", "êtes allée", "êtes allés", "êtes allées"])
    assert a["state"] in ("ok", "unsure") and a["want"] == w or a["state"] == "unsure"


@needs_glyphs
def test_french_attempt_read_states_and_learning(tmp_path, monkeypatch):
    monkeypatch.setattr(letters, "USER_LETTERS", tmp_path / "letters.jsonl")
    att, sheet = lf.fake_attempt_french("P5", 1, {("a", 2): "marchon"}, attempt_id=7)
    st = gt.read_states_text(att)
    assert set(st["state"]["a"]) == {str(i) for i in range(1, 11)} and set(st["state"]["b"]) == {str(i) for i in range(1, 11)}
    assert st["state"]["a"]["2"] in ("unsure", "bad")                  # faute écrite : jamais vert
    assert list(st["state"]["a"].values()).count("ok") + list(st["state"]["b"].values()).count("ok") >= 4
    truth = {"a": {"1": sheet.a[0].answer, "3": sheet.a[2].answer}}
    n = gt.harvest_text(att, truth)
    lines = [json.loads(x) for x in (tmp_path / "letters.jsonl").read_text(encoding="utf-8").splitlines()]
    assert n == len(lines) >= 8 and all(x["attempt"] == 7 and x["label"] in letters.ALPHABET for x in lines)
    assert {x["label"] for x in lines} >= set(sheet.a[0].answer.replace(" ", "")[:3])
    assert gt.harvest_text(att, truth) == n                            # revalider remplace, ne duplique pas
    assert len((tmp_path / "letters.jsonl").read_text(encoding="utf-8").splitlines()) == n
    confirmed = gt.confirmed_reads_text(att, {"a": [2]}, {})
    assert "2" not in confirmed.get("a", {})


@needs_glyphs
def test_validated_correct_answers_fill_real_reading_and_train(tmp_path, monkeypatch):
    """Une feuille de français validée : tout exercice écrit non marqué faux a sa lecture réelle = la bonne réponse."""
    monkeypatch.setattr(letters, "USER_LETTERS", tmp_path / "letters.jsonl")
    att, sheet = lf.fake_attempt_french("P5", 1, {("a", 2): "marchon"}, attempt_id=9)
    confirmed = gt.confirmed_reads_text(att, {"a": [2]}, {})
    assert "2" not in confirmed["a"]                                                 # la faute : à contrôler
    assert len(confirmed["a"]) == 9 and len(confirmed["b"]) == 10                    # tout le reste est validé, bien ou mal lu
    assert confirmed["a"]["1"] == sheet.a[0].answer
    n = gt.harvest_text(att, {"a": confirmed["a"], "b": confirmed["b"]})
    assert n >= 50                                                                    # les lettres de la feuille servent à l'entraînement
    blank, _ = lf.fake_attempt_french("P5", 1, {("a", 3): ""}, attempt_id=10)
    assert "3" not in gt.confirmed_reads_text(blank, {}, {}).get("a", {})            # sans écriture : rien à valider
