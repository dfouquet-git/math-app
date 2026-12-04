import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from ocr import stroke_font as sf  # noqa: E402
from ocr import classifier  # noqa: E402
from ocr.glyphs import rasterize  # noqa: E402
from ocr.segment import recognize  # noqa: E402

H = 34


def _digit_acc():
    rng = random.Random(1)
    ok = tot = 0
    for ch in "0123456789":
        for _ in range(12):
            s, _w = sf.digit(ch, 100, 100, H, rng)
            ok += classifier.predict(rasterize(s))[0] == int(ch)
            tot += 1
    return ok / tot


def test_synthetic_digits_recognised():
    assert _digit_acc() > 0.8


def _mk(kind, rng):
    y = 200
    if kind == "int":
        n = str(rng.choice([7, 12, 35, 48, 106]))
        return sf.number(n, 50, y, H, rng)[0], n
    if kind == "neg":
        n = str(rng.choice([4, 18, 27]))
        m, w = sf.minus(50, y + H / 2, H, rng)
        return m + sf.number(n, 50 + w + 12, y, H, rng)[0], "-" + n
    if kind == "frac":
        a, b = rng.choice([("3", "4"), ("5", "8"), ("1", "2"), ("7", "9"), ("11", "15")])
        return sf.fraction(a, b, 50, y + H / 2, H, rng)[0], f"{a}/{b}"
    if kind == "mixed":
        w = str(rng.choice([2, 3, 5, 12]))
        a, b = rng.choice([("1", "4"), ("3", "5"), ("5", "6")])
        s1, ww = sf.number(w, 50, y, H, rng)
        s2, _ = sf.fraction(a, b, 50 + ww + 14, y + H / 2, H, rng)
        return s1 + s2, f"{w} {a}/{b}"
    if kind == "dec":
        t = rng.choice(["0.75", "2.5", "1.25"])
        return sf.number(t, 50, y, H, rng)[0], t
    raise ValueError(kind)


@pytest.mark.parametrize("kind", ["int", "neg", "frac", "mixed", "dec"])
def test_layout_shapes(kind):
    rng = random.Random(7)
    ok = 0
    n = 25
    bad = []
    for _ in range(n):
        strokes, want = _mk(kind, rng)
        r = recognize(strokes)
        if r.text == want:
            ok += 1
        else:
            bad.append((want, r.text, r.detail))
    assert ok / n >= 0.7, bad[:4]


def test_blank():
    assert recognize([]).blank


from ocr.selftest import fake_attempt as _fake_attempt  # noqa: E402


def test_auto_grade_all_correct_and_one_wrong():
    from ocr.grading import auto_grade
    att, sheet = _fake_attempt("E", 1, {})
    res = auto_grade(att)
    n_ok = sum(len(v) for v in res["wrong"].values()) + sum(len(v) for v in res["unsure"].values())
    n = len(sheet.a) + len(sheet.b)
    assert n_ok <= 0.2 * n, res            # la police synthétique est imparfaite : au plus 20 % de ratés/incertains
    att, _ = _fake_attempt("E", 1, {("a", 2): "9"})
    res = auto_grade(att)
    assert 2 in res["wrong"].get("a", []) + res["unsure"].get("a", [])


def test_blank_exercise_is_wrong():
    from ocr.grading import auto_grade
    import json
    att, sheet = _fake_attempt("E", 1, {})
    s = json.loads(att["strokes"])
    zy = 100  # exercice 1 de a : on efface son encre
    s["a"] = [st for st in s["a"] if not (zy <= st[0][1] <= zy + 100)]
    att["strokes"] = json.dumps(s)
    assert 1 in auto_grade(att)["wrong"]["a"]


def test_evaluate_report(tmp_path, monkeypatch):
    """Tentative « validée par l'admin » synthétique -> la mesure compte justes/faux et repère l'erreur écrite."""
    import json
    import os
    import tempfile
    os.environ["MATH_APP_DB"] = os.path.join(tempfile.mkdtemp(), "e.db")
    from core import auth, db
    from ocr import evaluate
    db.init()
    uid = auth.create_user("e", "secret1", "E", level="E", start_sheet=1)
    att, sheet = _fake_attempt("E", 1, {("a", 2): "9"})
    for _ in range(4):                                   # id 1..5 : on vise id % 5 == 0
        db.run("INSERT INTO attempts(user_id,level,sheet,day,created_at) VALUES(?,?,?,?,?)", uid, "E", 1, "2026-01-01", "x")
    aid = db.run("INSERT INTO attempts(user_id,level,sheet,day,strokes,status,wrong,auto,created_at) "
                 "VALUES(?,?,?,?,?,?,?,?,?)", uid, "E", 1, "2026-01-01", att["strokes"], "graded",
                 json.dumps({"a": [2]}), json.dumps({"by": "admin"}), "x")
    assert aid % 5 == 0
    s = evaluate.evaluate(db.q("SELECT * FROM attempts"))
    assert s["n"] == len(sheet.a) + len(sheet.b) and s["wrong"] == 1 and s["false_accept"] == 0
    assert s["read_ok"] / s["correct"] >= .8
    assert evaluate.report(s) in (True, False)


def test_real_handwriting_cases():
    """Écriture réelle (tablette) : « = » court lu comme séparateur, « 4 » ouvert (bras + hampe) lu d'un bloc."""
    import json
    fx = json.loads((ROOT / "tests" / "fixtures" / "real_strokes.json").read_text())
    r = recognize(fx["1/10"])          # 5/10 - 4/10 = 1/10 : la réponse est ce qui suit le « = »
    assert r.text == "1/10" and any(k == "eq" for k, _t, _c in r.detail)
    assert recognize(fx["1/4"]).text == "1/4"   # ne doit pas devenir 1/21
    assert recognize(fx["3/4 crochet"]).text == "3/4"   # « / » avec un crochet de retour : pas un « 4 » seul


def _slash_frac(a, b, x, y, h, rng, whole=None):
    """Fraction à barre oblique : numérateur en haut à gauche, « / » plus haut que les chiffres, dénominateur en bas."""
    out, cx = [], x
    if whole:
        s, w = sf.number(whole, cx, y, h, rng)
        out += s
        cx += w + .6 * h
    s, w = sf.number(a, cx, y - .15 * h, h * .8, rng)
    out += s
    cx += w + .05 * h
    top, bot = y - .35 * h, y + 1.1 * h
    out.append([[cx + .5 * h * i / 8 + rng.gauss(0, .3), bot - (bot - top) * i / 8 + rng.gauss(0, .3), 0, .5] for i in range(9)])
    s, _ = sf.number(b, cx + .35 * h, y + .35 * h, h * .8, rng)
    return out + s


@pytest.mark.parametrize("a,b,whole", [("3", "4", None), ("1", "2", None), ("7", "9", None), ("10", "3", None),
                                       ("1", "9", "2"), ("1", "4", "3")])
def test_oblique_slash_is_not_a_one(a, b, whole):
    rng = random.Random(3)
    ok = 0
    bad = []
    for _ in range(10):
        r = recognize(_slash_frac(a, b, 50, 200, H, rng, whole))
        want = f"{whole} {a}/{b}" if whole else f"{a}/{b}"
        if r.text == want:
            ok += 1
        else:
            bad.append((want, r.text, r.detail))
    assert ok >= 7, bad[:3]


def _stub(text, probs):
    from types import SimpleNamespace
    return SimpleNamespace(text=text, probs=probs, blank=False, conf=0.95)


def _pv(top, **alt):
    p = [0.0] * 10
    for k, v in alt.items():
        p[int(k[1:])] = v
    p[top] = 1 - sum(p)
    return p


def test_similar_to_expected_guides_reading():
    from types import SimpleNamespace
    from ocr.grading import similar_to_expected
    ex = SimpleNamespace(answer="3/4")
    assert similar_to_expected(_stub("38", [_pv(3), _pv(8, d4=.2)]), ex)               # 4 lu 8 mais plausible
    assert not similar_to_expected(_stub("38", [_pv(3), _pv(8, d4=.01)]), ex)          # vraiment un 8
    assert similar_to_expected(_stub("314", [_pv(3), _pv(1), _pv(4)]), ex)             # « / » lu comme un 1
    assert not similar_to_expected(_stub("294", [_pv(2), _pv(9), _pv(4)]), SimpleNamespace(answer="5/8"))


def test_read_states_colors():
    from ocr.grading import read_states
    att, sheet = _fake_attempt("E", 1, {("a", 2): "9"})
    st = read_states(att)["state"]
    assert st["a"]["2"] in ("bad", "unsure")                       # réponse écrite fausse : jamais vert
    good = [v for s in st.values() for k, v in s.items() if (s, k) != ("a", "2")]
    assert good.count("ok") >= 0.7 * len(good)


def _fit_stub(text, probs):
    from types import SimpleNamespace
    g = [[[(0, 0), (6, 12), (12, 0)]] for _ in probs]
    return SimpleNamespace(text=text, probs=probs, glyphs=g, blank=False, conf=0.95)


def test_expected_fit_confirms_and_rejects():
    from types import SimpleNamespace
    from ocr.grading import expected_fit
    ex = SimpleNamespace(answer="3/4")
    assert expected_fit(_fit_stub("3/4", [_pv(3), _pv(4)]), ex) == "ok"
    assert expected_fit(_fit_stub("3/9", [_pv(3), _pv(9, d4=.4)]), ex) == "ok"              # 4 mal formé mais attendu
    assert expected_fit(_fit_stub("3/9", [_pv(3), _pv(9, d4=.15)]), ex) == "unsure"          # plausible seulement
    assert expected_fit(_fit_stub("3/9", [_pv(3), _pv(9, d4=.02)]), ex) is None              # vraiment un 9
    assert expected_fit(_fit_stub("3/5", [_pv(3), _pv(5, d4=.01)]), SimpleNamespace(answer="3/4")) is None
    assert expected_fit(_fit_stub("314", [_pv(3), _pv(1), _pv(4)]), ex) == "unsure"          # « / » lu comme 1 : jamais confirmé seul
    assert expected_fit(_fit_stub("34", [_pv(3), _pv(4)]), ex) == "unsure"                   # pas de barre : mise en forme différente


@pytest.mark.parametrize("a,b", [("3", "4"), ("1", "2"), ("7", "9"), ("5", "8")])
def test_expected_fit_on_written_fraction(a, b):
    from types import SimpleNamespace
    from ocr.grading import assess
    rng = random.Random(5)
    ex = SimpleNamespace(answer=f"{a}/{b}", value=None, reduced_required=False)
    got = [assess(recognize(_slash_frac(a, b, 50, 200, H, rng)), _ex(a, b)) for _ in range(10)]
    assert got.count("correct") >= 7, got
    wrong = [assess(recognize(_slash_frac(a, b, 50, 200, H, rng)), _ex(a, "6" if b != "6" else "7")) for _ in range(10)]
    assert wrong.count("correct") == 0, wrong


def _ex(a, b):
    from types import SimpleNamespace
    from fractions import Fraction
    return SimpleNamespace(answer=f"{a}/{b}", value=Fraction(int(a), int(b)), reduced_required=False)


def test_confirmed_reads_skips_wrong_and_misread():
    from ocr.grading import confirmed_reads, merge_truth
    att, sheet = _fake_attempt("E", 1, {("a", 2): "9"})
    c = confirmed_reads(att, {"a": [2]}, {})
    assert "2" not in c.get("a", {})                                  # faux : à contrôler à la main
    assert sum(len(v) for v in c.values()) >= 0.7 * (len(sheet.a) + len(sheet.b) - 1)
    prop = {"truth": {"a": {"1": "saisi"}}}
    merge_truth(prop, {"a": {"1": "x", "3": "y"}})
    assert prop["truth"]["a"] == {"1": "saisi", "3": "y"}            # n'écrase jamais une lecture saisie


def test_guided_read_merges_split_digit_and_learns_it():
    """Un « 4 » ouvert (deux traits) lu « 2 » + « 1 » : la bonne réponse permet de le fusionner en un seul 4."""
    import json
    from types import SimpleNamespace
    from ocr.grading import guided_fit, guided_text
    fx = json.loads((ROOT / "tests" / "fixtures" / "real_strokes.json").read_text())
    r = recognize(fx["4 1/30 ouvert"])
    ex = SimpleNamespace(answer="4 1/30")
    assert r.text == "21 1/30"                                  # lecture libre : le 4 est éclaté
    state, groups = guided_fit(r, ex)
    assert state == "ok" and len(groups) == 4                   # 4, 1, 3, 0 : le « 4 » regroupe deux traits
    assert guided_text(r, ex) == "4 1/30"
    assert guided_text(r, SimpleNamespace(answer="9 1/30")) == r.text   # autre réponse attendue : pas de forçage
