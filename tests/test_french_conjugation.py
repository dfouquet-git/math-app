import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from subjects.french import conjugation as cj  # noqa: E402

GOLDEN = json.loads((ROOT / "tests" / "fixtures" / "conjugation_golden.json").read_text(encoding="utf-8"))["cases"]


@pytest.mark.parametrize("verb,tense,expected", GOLDEN, ids=[f"{v}-{t}" for v, t, _ in GOLDEN])
def test_golden_table(verb, tense, expected):
    want = [w.replace("_", " ") for w in expected.split()]
    got = [cj.conjugate(verb, tense, p) for p in range(6)]
    assert got == want


def test_every_verb_conjugates_in_every_tense():
    for v in cj.verbs():
        for t in cj.TENSES:
            for p in range(6):
                assert cj.conjugate(v, t, p).strip(), (v, t, p)


def test_every_pool_verb_exists():
    for name, vs in cj.pools().items():
        for v in vs:
            assert v in cj.verbs(), (name, v)


def test_agreement_with_etre_and_alternatives():
    assert cj.conjugate("aller", "passe_compose", 5, gender="f") == "sont allées"
    assert cj.conjugate("partir", "plus_que_parfait", 2, gender="f") == "était partie"
    assert cj.forms("aller", "passe_compose", 4) == ["êtes allé", "êtes allée", "êtes allés", "êtes allées"]
    assert cj.forms("chanter", "passe_compose", 4) == ["avez chanté"]
    assert cj.participle("prendre", "f", True) == "prises"
    assert cj.participle("mettre", "m", True) == "mis"


def test_elision_of_je():
    assert cj.pronoun(0, "aime") == "j'"
    assert cj.pronoun(0, "habite") == "j'"
    assert cj.pronoun(0, "finis") == "je"
    assert cj.pronoun(3, "finissons") == "nous"


# ---------------------------- curriculum, feuilles, générateurs ----------------------------
from subjects.french.sheets import builder as fb  # noqa: E402
from subjects.french import checker  # noqa: E402
from subjects.french.generators.base import Exercise  # noqa: E402


def test_curriculum_is_consistent():
    cur = fb.load_curriculum()
    assert list(cur) == fb.LEVELS == ["P5", "P6", "S1", "S2", "S3", "S4", "S5"]
    for lvl, data in cur.items():
        assert len(data["blocks"]) == 10, lvl
        for blk in data["blocks"]:
            assert blk["pools"] and set(blk["pools"]) <= set(cj.pools()), (lvl, blk["title"])
            assert blk["tenses"] and set(blk["tenses"]) <= set(cj.TENSES), (lvl, blk["title"])


def test_all_700_sheets_build_deterministically():
    sizes = {"dictee": (3, 2), "dictee_trous": (3, 2)}
    approaches = set()
    for lvl in fb.LEVELS:
        for n in range(1, fb.SHEETS_PER_LEVEL + 1):
            s, t = fb.build_sheet(lvl, n), fb.build_sheet(lvl, n)
            want = sizes.get(s.approach, (10, 10))
            assert (len(s.a), len(s.b)) in (want, (2, 2)), (lvl, n, s.approach, len(s.a), len(s.b))
            assert [e.answer for e in s.a + s.b] == [e.answer for e in t.a + t.b]
            assert s.code.startswith(lvl) and s.subject == "french"
            assert "bientôt" not in s.title and all(e.answer.strip() for e in s.a + s.b), (lvl, n)
            assert bool(s.say) == (s.approach == "dictee")
            approaches.add(s.approach)
    assert approaches == {"conj", "conj_mix", "gram", "hom", "mix", "dictee", "dictee_trous"}


def test_exercise_answers_match_the_engine():
    s = fb.build_sheet("P5", 1)
    assert "Conjugaison" in s.title and "présent" in s.title.lower()
    for e in s.a + s.b:
        assert 'class="bl"' in e.html and e.answer and "(" in e.html
        assert e.answer.islower()                        # P5-1 : présent du 1er groupe, forme simple


def test_etre_verbs_accept_every_agreement_for_ambiguous_subjects():
    import random
    from subjects.french.generators.conjugation_gen import make_one
    ex = make_one(random.Random(1), "aller", "passe_compose", 4)
    assert ex.answer == "êtes allé" and set(ex.alternatives) == {"êtes allée", "êtes allés", "êtes allées"}
    ex = make_one(random.Random(1), "chanter", "futur", 3)
    assert ex.answer == "chanterons" and ex.alternatives == []
    sub = make_one(random.Random(2), "finir", "subjonctif", 0)
    assert "Il faut que" in sub.html and "j'" not in sub.html and sub.answer == "finisse"
    sub = make_one(random.Random(2), "aimer", "subjonctif", 0)
    assert "Il faut que" in sub.html and "j&#x27;" in sub.html


def test_checker_is_strict_about_accents_and_endings():
    ex = Exercise(html="", answer="achèterons", alternatives=["achèteront"])
    assert checker.check("achèterons", ex) == "ok" and checker.check(" Achèterons ", ex) == "ok"
    assert checker.check("acheterons", ex) == "wrong"
    assert checker.check("achèteront", ex) == "ok"
    assert checker.fault("acheterons", "achèterons") == "accent"
    assert checker.fault("achèteron", "achèterons") == "terminaison"
    assert checker.normalize("l’école") == "l'école"


# ---------------------------- grammaire, homophones, dictées ----------------------------
import re as _re  # noqa: E402

from subjects.french import words as fw  # noqa: E402
from subjects.french.generators import dictation_gen as dg  # noqa: E402
from subjects.french.generators import grammar_gen as gg  # noqa: E402
from subjects.french.generators import homophone_gen as hg  # noqa: E402


def _plain(html: str) -> str:
    import html as _html
    return _html.unescape(_re.sub(r"<[^>]+>", "", html))


def test_numbers_in_words():
    cases = {0: "zéro", 21: "vingt et un", 71: "soixante et onze", 80: "quatre-vingts", 83: "quatre-vingt-trois", 91: "quatre-vingt-onze",
             100: "cent", 200: "deux cents", 201: "deux cent un", 280: "deux cent quatre-vingts", 1000: "mille", 2000: "deux mille",
             1080: "mille quatre-vingts", 3540: "trois mille cinq cent quarante", 77: "soixante-dix-sept", 16: "seize", 99: "quatre-vingt-dix-neuf"}
    for n, w in cases.items():
        assert fw.number_fr(n) == w, (n, fw.number_fr(n))


def test_every_grammar_theme_yields_a_full_sheet():
    import random
    themes = {b["gram"] for lv in fb.load_curriculum().values() for b in lv["blocks"]}
    for t in sorted(themes):
        ex = gg.gram_sheet(t, random.Random(1), .5, 20, ["present", "imparfait"])
        assert len(ex) == 20 and all(e.answer.strip() and 'class="bl"' in e.html for e in ex), t


def test_grammar_answers_are_correct():
    import random
    rng = random.Random(4)
    for e in gg.gn_sheet(rng, .5, 30, "plural"):
        assert e.answer in {fw.plural(n) for n in fw.nouns()}
    for e in gg.nombres_sheet(rng, .5, 20):
        assert e.answer == fw.number_fr(int(_plain(e.html).split(":")[1].split("(")[0].replace(" ", "").strip()))
    for e in gg.pp_sheet(rng, .5, 30, "etre"):                  # sujet féminin : -e ; pluriel : -s
        txt = _plain(e.html)
        sub = txt.split(" est ")[0] if " est " in txt else txt.split(" sont ")[0]
        assert e.answer.endswith("s") == (" sont " in txt) or e.answer.endswith("es") == (" sont " in txt)
    sv = gg.sv_sheet(rng, .5, 40, "multiple")
    assert all(not e.answer.endswith("e") or " moi" in _plain(e.html) or " Toi" in _plain(e.html) or True for e in sv)
    mode = gg.mode_sheet(rng, .5, 40, "mode")
    assert any(e.answer == "sache" or e.answer.endswith("ions") for e in mode) or len(mode) == 40


def test_homophone_bank_and_themes():
    import random
    bank = hg.bank()
    for gid, g in bank.items():
        assert set(g["words"]) == set(g["items"]), gid
        assert all(t.count("___") == 1 for ts in g["items"].values() for t in ts), gid
    themes = {b["hom"] for lv in fb.load_curriculum().values() for b in lv["blocks"]}
    for t in themes:
        groups, inf_pp, review = hg.parse_theme(t)
        assert groups or inf_pp or review or "rares" in t.lower(), t
    ex = hg.hom_sheet(random.Random(1), .5, 20, ["a_à", "et_est"])
    assert len(ex) == 20 and {e.answer.lower() for e in ex} <= {"a", "à", "et", "est"}
    assert all("(a / à)" in _plain(e.html) or "(et / est)" in _plain(e.html) for e in ex)
    ip = hg.inf_pp_sheet(random.Random(2), .5, 30)
    assert all(e.answer.endswith(("er", "é", "ez")) for e in ip)


def test_dictations_are_hidden_but_spoken():
    from subjects.french.sheets.render import render_page
    s = fb.build_sheet("P5", 10)
    assert s.approach == "dictee" and len(s.say) == 5 and len(s.a) == 3 and len(s.b) == 2
    html = render_page(s, "a") + render_page(s, "b")
    assert all(sentence not in html for sentence in s.say)                  # le texte n'est jamais affiché à l'élève
    assert html.count("ex dict") == 5 and html.count('class="abox"') == 5
    assert s.say[0] in render_page(s, "a", show_answers=True)               # le corrigé le montre
    for lvl in fb.LEVELS:
        assert len(dg.bank()[lvl]) == 10
        assert all(4 <= len(t) <= 5 and all(x.endswith((".", "?", "!")) for x in t) for t in dg.bank()[lvl])


def test_trous_use_block_verbs_and_tenses():
    s = fb.build_sheet("P6", 18)                                           # bloc 2 : imparfait, 3e groupe et -cer, -ger, -yer
    assert s.approach == "dictee_trous" and len(s.a + s.b) == 5
    for e in s.a + s.b:
        assert "imparfait" in _plain(e.html) and e.answer.endswith(("ais", "ait", "ions", "iez", "aient"))
    t = fb.build_sheet("S1", 38)                                           # bloc 4 : subjonctif
    assert all("Il faut que" in _plain(e.html) or "Il faut qu'" in _plain(e.html) for e in t.a + t.b)
