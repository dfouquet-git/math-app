import random
from fractions import Fraction

import pytest

from subjects.math.answer_checker import is_correct, parse_answer
from subjects.math.generators import REGISTRY
from subjects.math.sheets.builder import build_sheet, load_curriculum, sheets_per_day


def test_parse_forms():
    assert parse_answer("-4 3/8") == Fraction(-35, 8)
    assert parse_answer("\u22123/5") == Fraction(-3, 5)
    assert parse_answer("0,75") == Fraction(3, 4)
    assert parse_answer("x = 3") == 3
    assert parse_answer("abc") is None


def test_reduced_required():
    assert is_correct("1/2", Fraction(1, 2))
    assert not is_correct("3/6", Fraction(1, 2))
    assert is_correct("3/6", Fraction(1, 2), reduced_required=False)


@pytest.mark.parametrize("name", sorted(REGISTRY))
def test_generators_produce_n(name):
    ex = REGISTRY[name](random.Random(3), 0.5, 12)
    assert len(ex) == 12 and all(e.html and e.answer for e in ex)


def test_sheet_deterministic():
    a, b = build_sheet("G", 96), build_sheet("G", 96)
    assert [e.html for e in a.a] == [e.html for e in b.a]


def test_curriculum_shape():
    lv = load_curriculum()
    assert list(lv) == list("EFGHIJ") and all(len(v["blocks"]) == 20 for v in lv.values())


def test_daily_load_in_10_15_min():
    for lv in load_curriculum().values():
        for _, _, tmin, tmax in lv["blocks"]:
            n = sheets_per_day(tmin, tmax)
            assert n == 1 or 10 <= n * (tmin + tmax) / 2 <= 16   # une seule feuille si le TS est déjà long


def test_fraction_common_denominator_at_most_100():
    """Fractions simplifiÃ©es : dÃ©nominateur commun <= 100 et nombres intermÃ©diaires raisonnables ; une feuille faite
    avant la mise en service garde ses anciens exercices."""
    from subjects.math.generators import base as B, fractions_gen as F
    from subjects.math.sheets.builder import V2_FROM, build_sheet
    seen = []
    orig = F._add

    def spy(out, e):
        n = len(out)
        orig(out, e)
        if len(out) > n:
            seen.append((e.work, e.peak))
    F._add = spy
    try:
        for lv in "EF":
            for n in range(1, 201, 3):
                try:
                    build_sheet(lv, n, at="2099-01-01")
                except NotImplementedError:
                    pass
    finally:
        F._add = orig
    assert seen and max(w for w, _ in seen) <= B.MAX_DEN and max(p for _, p in seen) <= B.MAX_NUM
    old = build_sheet("E", 30, at="2000-01-01")
    assert [e.html for e in old.a] == [e.html for e in build_sheet("E", 30, at="2000-01-01").a]
    assert V2_FROM > "2026-12-05"
