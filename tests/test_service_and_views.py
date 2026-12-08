import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture()
def env():
    os.environ["MATH_AUTO_GRADE"] = "1"      # la correction auto est désactivée par défaut en production
    from core import auth, db
    pg = os.environ.get("TEST_DATABASE_URL")     # facultatif : rejoue les tests sur PostgreSQL (voir docs/DEPLOIEMENT.md)
    if pg:
        os.environ.pop("MATH_APP_DB", None)
        os.environ["DATABASE_URL"] = pg
        db.init()
        for t in reversed(db.TABLES):
            db.run(f"DELETE FROM {t}")
        db.reset_sequences()
    else:
        os.environ.pop("DATABASE_URL", None)
        os.environ["MATH_APP_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
    db.init()
    uid = auth.create_user("eleve", "secret1", "Eleve", level="E", start_sheet=1)
    from core import service
    return uid, service


def test_redo_loop_until_clean(env):
    uid, service = env
    u = service.user(uid)
    service.submit_main(u, "E", 1, 300, {"a": [], "b": []})
    assert service.user(uid)["next_sheet"] == 2
    a = service.pending_grading()[0]
    service.grade(a["id"], {"a": [2, 5], "b": []})
    redos = service.pending_redos(uid)
    assert len(redos) == 1 and redos[0]["score"] == 70
    service.submit_redo(service.user(uid), redos[0], 60, {})
    assert service.pending_redos(uid) == []                 # en attente de validation
    r = service.pending_grading()[0]
    assert r["kind"] == "redo"
    service.grade(r["id"], {"a": [5], "b": []})             # encore une erreur
    assert len(service.pending_redos(uid)) == 1
    service.submit_redo(service.user(uid), service.pending_redos(uid)[0], 40, {})
    service.grade(service.pending_grading()[0]["id"], {"a": [], "b": []})
    assert service.pending_redos(uid) == []                 # corrigé : on peut poursuivre


def test_slow_two_days_goes_back(env):
    uid, service = env
    from core import db
    db.run("UPDATE users SET next_sheet=30, slow_days=1 WHERE id=?", uid)
    u = service.user(uid)
    target = service.daily_target_for("E", 30)
    for i in range(target):
        msg = service.submit_main(service.user(uid), "E", 30 + i, 1200, {})   # 20 min/feuille
    assert "retour" in msg
    assert service.user(uid)["next_sheet"] == 30 + target - 10


@pytest.mark.parametrize("view", ["home", "journal", "calendar_view", "dashboard"])
def test_student_views_render(env, view):
    from streamlit.testing.v1 import AppTest
    uid, service = env
    service.submit_main(service.user(uid), "E", 1, 300, {})
    service.grade(service.pending_grading()[0]["id"], {"a": [1], "b": []})
    at = AppTest.from_file(str(ROOT / "app" / "views" / f"{view}.py"), default_timeout=30)
    at.session_state["uid"] = uid
    at.session_state["role"] = "student"
    at.run()
    assert not at.exception, [e.value for e in at.exception]


def test_auto_correct_flow(env, monkeypatch):
    """Copie propre -> note automatique ; copie avec une erreur -> note + reprise ; incertain -> file admin."""
    import json
    import random
    from ocr import selftest as test_ocr
    uid, service = env
    from subjects.math.sheets.builder import build_sheet
    att, sheet = test_ocr.fake_attempt("E", 1, {("a", 2): "9"})
    u = service.user(uid)
    service.submit_main(u, "E", 1, 300, json.loads(att["strokes"]))
    a = service.pending_grading()
    done = service.history(uid)[0]
    assert done["auto"]
    # soit corrigée d'office, soit en attente avec proposition ; dans les deux cas le n° 2 est signalé
    prop = json.loads(done["auto"])
    flagged = prop["wrong"].get("a", []) + prop["unsure"].get("a", [])
    assert 2 in flagged
    if done["status"] == "graded":
        assert done["needs_redo"] == 1 and json.loads(done["wrong"])["a"].count(2) == 1


def test_selftest_and_inspect(env):
    from ocr import check, selftest
    res = selftest.run("E", 1, 3)
    assert res["false_accept"] == 0 and res["ok_count"] >= 0.8 * res["total"], res
    att, _ = selftest.fake_attempt("E", 1, {("a", 2): "9"})
    att.update(status="pending", wrong="{}")
    lines = check.inspect_attempt(att)
    assert len(lines) == 20 and all("svg" in x and "read" in x for x in lines)


@pytest.mark.parametrize("view", ["answer_key", "ocr_check"])
def test_admin_tools_render(env, view):
    import json
    from streamlit.testing.v1 import AppTest
    from ocr import selftest
    uid, service = env
    att, _ = selftest.fake_attempt("E", 1, {("a", 2): "9"})
    service.submit_main(service.user(uid), "E", 1, 300, json.loads(att["strokes"]))
    at = AppTest.from_file(str(ROOT / "app" / "views" / f"{view}.py"), default_timeout=60)
    at.session_state["uid"] = uid
    at.session_state["role"] = "admin"
    at.run()
    assert not at.exception, [e.value for e in at.exception]


def test_regrade_and_box_only_reading(env):
    """Décision corrigée à la main ; l'encre hors encadré de réponse n'est jamais lue."""
    import json
    from ocr import selftest
    uid, service = env
    att, _ = selftest.fake_attempt("E", 1, {("a", 2): "9"})
    service.submit_main(service.user(uid), "E", 1, 300, json.loads(att["strokes"]))
    a = service.history(uid)[0]
    prop = json.loads(a["auto"])
    flagged = set(prop["wrong"].get("a", []) + prop["unsure"].get("a", []))
    assert 2 in flagged and len(flagged) <= 3          # les chiffres de démarche hors encadré ne comptent pas
    service.regrade(a["id"], {"a": [2, 5]})
    b = service.history(uid)[0]
    assert b["status"] == "graded" and json.loads(b["wrong"]) == {"a": [2, 5]} and b["score"] == 70 and b["needs_redo"] == 1
    service.regrade(a["id"], {})                       # finalement tout est juste
    c = service.history(uid)[0]
    assert c["score"] == 100 and c["needs_redo"] == 0


def test_extra_session_same_day(env):
    """Objectif du jour atteint : on peut refaire une séance ; le temps du jour n'est jugé qu'une seule fois."""
    uid, service = env
    from core import db
    u = service.user(uid)
    target = service.daily_target(u)
    for i in range(target):
        service.submit_main(service.user(uid), "E", 1 + i, 120, {})
    assert service.sheets_done_today(service.user(uid)) == target
    days_after = service.user(uid)["slow_days"]
    assert service.upcoming_label(service.user(uid)) == ""          # plus rien « d'obligatoire »
    assert service.upcoming_label(service.user(uid), extra=True)    # mais une autre séance est proposée
    service.submit_main(service.user(uid), "E", 1 + target, 1200, {})   # feuille lente en séance de plus
    assert service.user(uid)["slow_days"] == days_after              # pas rejugé


def test_triangle_for_unreduced_answers(env):
    """4/6 ou 10/3 : bonne valeur mais pas la bonne forme -> △ ; ils sont à refaire et comptent dans la note."""
    from fractions import Fraction
    from subjects.math.answer_checker import answer_status
    assert answer_status("4/6", Fraction(2, 3)) == "unreduced"
    assert answer_status("2/3", Fraction(2, 3)) == "ok"
    assert answer_status("10/3", Fraction(10, 3), True, "3 1/3") == "unreduced"
    assert answer_status("3 1/3", Fraction(10, 3), True, "3 1/3") == "ok"
    assert answer_status("6/3", Fraction(2), True, "2") == "unreduced"
    assert answer_status("-10/3", Fraction(-10, 3), True, "-3 1/3") == "unreduced"
    assert answer_status("3/5", Fraction(2, 3), True, "2/3") == "wrong"
    uid, service = env
    service.submit_main(service.user(uid), "E", 1, 300, {"a": [], "b": []})
    a = service.pending_grading()[0]
    service.grade(a["id"], {"a": [2], "b": []}, tri={"a": [3, 2], "b": []})   # 2 déjà faux : pas de △ en double
    r = service.pending_redos(uid)[0]
    assert r["score"] == 70 and service.merge_marks(__import__("json").loads(r["wrong"]),
                                                   __import__("json").loads(r["tri"])) == {"a": [2, 3]}
    service.submit_redo(service.user(uid), r, 60, {})
    redo = service.pending_grading()[0]
    assert __import__("json").loads(redo["only"]) == {"a": [2, 3]}
    rows = service.last_corrections(uid)[0]["rows"]
    assert [(x["no"], x["mark"]) for x in rows] == [("a2", "×"), ("a3", "△")]


def test_mixed_number_with_short_wavy_bar():
    """« 2 1/9 » (barre de fraction courte et ondulée) ne doit pas être lu « 21 »."""
    import json
    from ocr.segment import recognize
    ink = json.loads((Path(__file__).parent / "fixtures" / "mixed_2_1_9.json").read_text())
    assert recognize(ink).text == "2 1/9"


def test_home_offers_correction_button_before_start(env):
    from streamlit.testing.v1 import AppTest
    uid, service = env
    service.submit_main(service.user(uid), "E", 1, 300, {})
    service.grade(service.pending_grading()[0]["id"], {"a": [1], "b": []}, tri={"a": [3], "b": []})
    at = AppTest.from_file(str(ROOT / "app" / "views" / "home.py"), default_timeout=30)
    at.session_state["uid"] = uid
    at.session_state["role"] = "student"
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    labels = [b.label for b in at.button]
    assert "Corriger" in labels[0] and "2 numéros" in labels[0]       # le bouton de correction est au-dessus
    start = next(b for b in at.button if "Commencer" in b.label)
    assert start.disabled                                              # on corrige d'abord
    assert any("dernière correction" in e.label for e in at.expander)


@pytest.mark.parametrize("role", ["student", "admin"])
def test_journal_link_and_review_of_graded_attempts(env, role):
    from streamlit.testing.v1 import AppTest
    uid, service = env
    service.submit_main(service.user(uid), "E", 1, 300, {})
    service.grade(service.pending_grading()[0]["id"], {"a": [1], "b": []}, tri={"a": [3], "b": []})
    for view in (["review"] if role == "admin" else ["journal"]):
        at = AppTest.from_file(str(ROOT / "app" / "views" / f"{view}.py"), default_timeout=30)
        at.session_state["uid"] = uid
        at.session_state["role"] = role
        at.run()
        assert not at.exception, (view, [e.value for e in at.exception])
        if view == "journal":                                  # un lien par feuille : ouvre la feuille complétée
            assert not any("href=" in m.value for m in at.markdown)   # pas de lien qui rechargerait la page
            at.query_params["open"] = str(service.history(uid)[0]["id"])
            at.run()
            assert not at.exception, [e.value for e in at.exception]
            assert any("Retour" in b.label for b in at.button)
        if view == "review":                                   # étude déjà notée : consultable en décochant la case
            at.checkbox[0].set_value(False).run()
            assert not at.exception and any("1 ×" in o for o in at.selectbox[0].options)


def test_score_chain_across_redos(env):
    uid, service = env
    service.submit_main(service.user(uid), "E", 1, 300, {})
    a = service.pending_grading()[0]
    assert service.score_chain(a["id"]) == []                       # pas encore noté
    service.grade(a["id"], {"a": [1, 2], "b": []})                  # 2 erreurs -> 70
    assert service.score_chain(a["id"]) == [70]
    service.submit_redo(service.user(uid), service.pending_redos(uid)[0], 60, {})
    r = service.pending_grading()[0]
    assert service.score_chain(r["id"]) == [70]                     # la reprise n'est pas encore notée
    service.grade(r["id"], {"a": [2], "b": []})
    assert service.score_chain(r["id"]) == [70, 80]
    service.submit_redo(service.user(uid), service.pending_redos(uid)[0], 40, {})
    r2 = service.pending_grading()[0]
    service.grade(r2["id"], {"a": [], "b": []})
    assert service.score_chain(r2["id"]) == [70, 80, 100]


def test_streak_and_progress(env):
    from datetime import date, timedelta
    from core import db
    uid, service = env
    assert service.streak(uid) == {"days": 0, "today": False, "best": 0}
    today = date.today()
    for k in (0, 1, 2, 5):                                          # aujourd'hui, hier, avant-hier, puis un trou
        db.run("INSERT INTO attempts(user_id,level,sheet,kind,day,seconds,strokes,created_at) VALUES(?,?,?,?,?,?,?,?)",
               uid, "E", 1, "main", (today - timedelta(days=k)).isoformat(), 60, "{}", db.now())
    st3 = service.streak(uid)
    assert st3["days"] == 3 and st3["today"] and st3["best"] == 3
    # pas encore étudié aujourd'hui : la série d'hier reste vivante
    assert service.streak(uid, (today + timedelta(days=1)).isoformat())["days"] == 3
    assert service.streak(uid, (today + timedelta(days=2)).isoformat())["days"] == 0
    assert service.level_progress(service.user(uid))["total"] == 200


def test_home_has_ring_and_flame(env):
    from streamlit.testing.v1 import AppTest
    from app.components.home_widgets import flame_html, ring_html, tier
    assert tier(1)[0] == 1 and tier(10)[0] == 3 and tier(40)[0] == 5 and tier(40)[1] > tier(1)[1]
    assert "90" in ring_html("G", 90) and "sur 200" in ring_html("G", 90)
    assert "jours d'affilée" in flame_html(5, True)
    uid, _ = env
    at = AppTest.from_file(str(ROOT / "app" / "views" / "home.py"), default_timeout=30)
    at.session_state["uid"] = uid
    at.session_state["role"] = "student"
    at.run()
    assert not at.exception, [e.value for e in at.exception]


def test_red_pen_marks_are_stored_and_shown(env):
    """Correction manuscrite de l'admin (crayon rouge) : enregistrée avec la note, relue en validation, au journal et en reprise."""
    import json
    from core import db
    from streamlit.testing.v1 import AppTest
    uid, service = env
    service.submit_main(service.user(uid), "E", 1, 300, {"a": [], "b": []})
    a = service.pending_grading()[0]
    ink = {"a": [[[100, 200, 0, .5], [180, 205, 1, .5], [260, 198, 2, .5]]], "b": [], "_zones": {"a": {"2": [60, 150, 600, 80]}, "b": {}}}
    service.grade(a["id"], {"a": [2], "b": []}, marks_ink=ink)
    row = db.q1("SELECT * FROM attempts WHERE id=?", a["id"])
    assert json.loads(row["marks_ink"])["a"][0][1] == [180, 205, 1, .5]
    service.regrade(a["id"], {"a": [2], "b": []})              # re-validation sans traits : les traits restent
    assert db.q1("SELECT marks_ink FROM attempts WHERE id=?", a["id"])["marks_ink"]
    service.regrade(a["id"], {"a": [2], "b": []}, marks_ink={"a": [], "b": []})   # traits tous effacés : vidés
    assert db.q1("SELECT marks_ink FROM attempts WHERE id=?", a["id"])["marks_ink"] is None
    service.regrade(a["id"], {"a": [2], "b": []}, marks_ink=ink)
    for view in ("journal", "study", "review"):                 # les pages se rendent avec les traits
        at = AppTest.from_file(str(ROOT / "app" / "views" / f"{view}.py"), default_timeout=60)
        at.session_state["uid"] = uid
        at.session_state["role"] = "admin" if view == "review" else "student"
        at.session_state["redo_mode"] = True
        at.run()
        assert not at.exception, (view, at.exception)


def test_encouragement_changes_daily_with_30_variants():
    from datetime import date, timedelta
    from app.components.home_widgets import ENCOURAGEMENTS, encouragement
    assert len(set(ENCOURAGEMENTS)) >= 30
    d = date(2026, 12, 1)
    assert encouragement(d) == encouragement(d)                                   # stable toute la journée
    week = [encouragement(d + timedelta(days=i)) for i in range(7)]
    assert len(set(week)) == 7                                                    # change d'un jour à l'autre
    assert encouragement(d + timedelta(days=len(ENCOURAGEMENTS))) == encouragement(d)


# ---------------------------- module de français : matières séparées ----------------------------
def test_french_progress_is_separate_from_math(env):
    from core import db
    uid, service = env
    db.run("UPDATE users SET subjects='math,french' WHERE id=?", uid)
    assert service.user_subjects(uid) == ["math", "french"]
    fu = service.user(uid, "french")
    assert (fu["level"], fu["next_sheet"], fu["subject"]) == ("P5", 1, "french")
    service.submit_main(fu, "P5", 1, 300, {"a": [], "b": []})
    assert service.user(uid, "french")["next_sheet"] == 2
    assert service.user(uid)["next_sheet"] == 1 and service.user(uid)["level"] == "E"        # maths inchangées
    assert len(service.history(uid, "french")) == 1 and service.history(uid, "math") == []
    assert service.sheets_done_today(service.user(uid, "math")) == 0
    a = service.pending_grading()[0]
    assert a["subject"] == "french"
    service.grade(a["id"], {"a": [3], "b": []})
    assert len(service.pending_redos(uid, "french")) == 1 and service.pending_redos(uid, "math") == []
    service.submit_redo(service.user(uid, "french"), service.pending_redos(uid, "french")[0], 60, {})
    assert db.q1("SELECT subject FROM attempts WHERE kind='redo'")["subject"] == "french"
    assert service.level_progress(service.user(uid, "french")) == {"level": "P5", "done": 1, "total": 100}
    assert service.submitted_label(uid, "french") != ""


def test_french_level_rollover_and_go_back(env):
    from core import db
    uid, service = env
    service.set_progress(uid, "french", level="P6", next_sheet=30, slow_days=1)
    target = service.daily_target_for("P6", 30, "french")
    for i in range(target):
        msg = service.submit_main(service.user(uid, "french"), "P6", 30 + i, 3000, {})        # 50 min/feuille : très lent
    assert "retour" in msg
    assert service.user(uid, "french")["next_sheet"] == 30 + target - 10
    service.set_progress(uid, "french", level="P5", next_sheet=100)
    service.submit_main(service.user(uid, "french"), "P5", 100, 60, {})
    fu = service.user(uid, "french")
    assert (fu["level"], fu["next_sheet"]) == ("P6", 1)


@pytest.mark.parametrize("view,role", [("home", "student"), ("study", "student"), ("journal", "student"),
                                       ("dashboard", "student"), ("review", "admin"), ("admin", "admin"),
                                       ("answer_key", "admin"), ("dashboard", "admin"), ("calendar_view", "student")])
def test_views_render_with_french(env, view, role):
    from core import db
    from streamlit.testing.v1 import AppTest
    uid, service = env
    db.run("UPDATE users SET subjects='math,french' WHERE id=?", uid)
    service.submit_main(service.user(uid, "french"), "P5", 1, 300, {"a": [], "b": []})
    service.grade(service.pending_grading()[0]["id"], {"a": [1], "b": []})
    service.submit_main(service.user(uid, "french"), "P5", 2, 300, {"a": [], "b": []})
    at = AppTest.from_file(str(ROOT / "app" / "views" / f"{view}.py"), default_timeout=90)
    at.session_state["uid"] = uid
    at.session_state["role"] = role
    at.session_state["subject"] = "french"
    at.session_state["redo_mode"] = True
    at.run()
    assert not at.exception, (view, at.exception)


def test_admin_assigns_subjects(env):
    from core import db
    uid, service = env
    from streamlit.testing.v1 import AppTest
    admin = __import__("core.auth", fromlist=["auth"]).create_user("boss", "secret1", "Boss", role="admin")
    at = AppTest.from_file(str(ROOT / "app" / "views" / "admin.py"), default_timeout=60)
    at.session_state["uid"], at.session_state["role"] = admin, "admin"
    at.run()
    assert not at.exception
    ms = [m for m in at.multiselect if m.label == "Matières assignées"]
    assert ms and ms[0].value == ["math"]
    ms[0].set_value(["math", "french"]).run()
    [b for b in at.button if b.label == "Enregistrer"][0].click().run()
    assert service.user_subjects(uid) == ["math", "french"]


def test_french_ocr_check_review_and_learning(env, tmp_path, monkeypatch):
    """Écriture de lettres : Contrôle OCR et Validation lisent une feuille de français ; les lectures validées sont apprises."""
    import json
    from core import db
    from ocr import letter_fake as lf, letters
    if not lf.available():
        pytest.skip("glyphes MathWriting absents")
    from streamlit.testing.v1 import AppTest
    monkeypatch.setattr(letters, "USER_LETTERS", tmp_path / "letters.jsonl")
    uid, service = env
    db.run("UPDATE users SET subjects='math,french' WHERE id=?", uid)
    att, sheet = lf.fake_attempt_french("P5", 1, {("a", 2): "marchon"}, attempt_id=1)
    service.submit_main(service.user(uid, "french"), "P5", 1, 300, json.loads(att["strokes"]))
    a = service.pending_grading()[0]
    for view, role in (("ocr_check", "admin"), ("review", "admin")):
        at = AppTest.from_file(str(ROOT / "app" / "views" / f"{view}.py"), default_timeout=120)
        at.session_state["uid"], at.session_state["role"] = uid, role
        at.run()
        assert not at.exception, (view, at.exception)
    service.grade(a["id"], {"a": [2], "b": []})                       # l'admin note : l'exercice 2 est faux
    row = db.q1("SELECT * FROM attempts WHERE id=?", a["id"])
    truth = json.loads(row["auto"]).get("truth", {})
    assert "2" not in truth.get("a", {})                              # la faute n'est jamais « validée » automatiquement
    n = service.validate_readings(a["id"], {"a": {"2": "marchons"}})
    assert n >= 0
    assert json.loads(db.q1("SELECT auto FROM attempts WHERE id=?", a["id"])["auto"])["truth"]["a"]["2"] == "marchons"


def test_calligraphy_sheets_numbering_and_rendering():
    import subjects
    from subjects.french import calligraphy as cal
    spec = subjects.get("calli")
    s1, s2 = spec.build_sheet("P5", 1), spec.build_sheet("P5", 2)
    first = lambda sh: [e.answer[0] for e in sh.a + sh.b][::2]          # 2 lignes (encadrés) par lettre
    assert first(s1) == list("abcde") and first(s2) == list("fghij")
    assert len(s1.a) == 6 and len(s1.b) == 4 and all(e.answer == e.answer[0] * 10 for e in s1.a + s1.b)
    assert first(spec.build_sheet("P5", 6))[1] == "A"                    # après z : les majuscules
    assert s1.code == "P5-C1" and subjects.code("calli", "P5", 7) == "P5-C7"
    html = spec.render_page(s1, "a")
    assert html.count('class="ex cal"') == 3 and html.count('class="ex cal2"') == 3 and html.count('class="calg"') == 6
    assert "P5-C1a" in html and spec.sheets_per_day(8, 12) == 1
    assert cal.letters_of(11) == ["Y", "Z", "a", "b", "c"]               # l'alphabet recommence


def test_calligraphy_supplement_flow_and_ocr_learning(env, tmp_path, monkeypatch):
    """L'admin ajoute la calligraphie ; une feuille par jour ; les lignes validées justes deviennent des lettres apprises."""
    import json
    from core import db
    from ocr import letters
    from subjects.french import calligraphy as cal
    monkeypatch.setattr(letters, "USER_LETTERS", tmp_path / "letters.jsonl")
    uid, service = env
    db.run("UPDATE users SET subjects='math,french,calli' WHERE id=?", uid)
    assert service.user_subjects(uid) == ["math", "french", "calli"]
    u = service.user(uid, "calli")
    assert (u["level"], u["next_sheet"]) == ("P5", 1)
    assert service.daily_target_for("P5", 1, "calli") == 1
    ex_px = cal.EX_MM * 96 / 25.4
    boxes = {str(k + 1): [60, 200 + k * 90, 670, 68] for k in range(6)}

    def line(box, n):                                       # n lettres « a » bien séparées, après le modèle gris
        out = []
        for i in range(n):
            x = box[0] + ex_px + 20 + i * 55
            y = box[1] + 40
            out.append([[x, y - 12, 0, .5], [x - 10, y, 5, .5], [x, y + 12, 10, .5], [x + 10, y, 15, .5], [x, y - 12, 20, .5]])
            out.append([[x + 8, y - 12, 25, .5], [x + 8, y + 12, 30, .5]])
        return out
    ink = {"a": line(boxes["1"], 10) + line(boxes["2"], 10) + line(boxes["3"], 10)
           + [[[boxes["1"][0] + 20, boxes["1"][1] + 30, 0, .5], [boxes["1"][0] + 30, boxes["1"][1] + 50, 9, .5]]],  # modèle repassé
           "b": [], "_zones": {"a": boxes, "b": {}}, "_boxes": {"a": boxes, "b": {}}}
    service.submit_main(u, "P5", 1, 500, ink)
    assert service.user(uid, "calli")["next_sheet"] == 2
    assert service.user(uid, "french")["next_sheet"] == 1                         # numérotation à part
    a = service.pending_grading()[0]
    assert a["subject"] == "calli"
    service.grade(a["id"], {"a": [3], "b": []})                                    # 2e lettre, 1re ligne : à refaire
    lines = [json.loads(x) for x in (tmp_path / "letters.jsonl").read_text(encoding="utf-8").splitlines()]
    assert 16 <= len(lines) <= 20 and {x["label"] for x in lines} == {"a"}         # la ligne fausse n'est pas apprise
    assert service.pending_redos(uid, "calli")
    service.regrade(a["id"], {"a": [], "b": []})                                   # réévaluée juste : réapprise sans doublon
    lines2 = [json.loads(x) for x in (tmp_path / "letters.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(lines2) > len(lines) and {x["label"] for x in lines2} == {"a", "b"}


def test_calligraphy_school_font_embedded():
    """La police scolaire (sous-ensemble d'Andika, renommé) est intégrée aux feuilles de calligraphie seulement."""
    import subjects
    from subjects.french import calligraphy as cal
    assert cal.FONT_FILE.exists() and cal.FONT_FILE.stat().st_size < 60_000
    css = subjects.get("calli").css
    assert "@font-face" in css and "data:font/woff;base64," in css and cal.FAMILY in css
    assert "@font-face" not in subjects.get("french").css and "@font-face" not in subjects.get("math").css
    assert cal.FAMILY in cal.guides_svg("a") and "@font-face" in cal.render_document([cal.build_sheet("P5", 1)])
    assert (cal.FONT_FILE.parent / "OFL.txt").exists()


def test_streak_counts_every_subject(env, monkeypatch):
    from datetime import date, timedelta
    uid, service = env
    for k, subj in ((2, "math"), (1, "french"), (0, "calli")):
        day = (date.today() - timedelta(days=k)).isoformat()
        monkeypatch.setattr(service, "today", lambda d=day: d)
        u = service.user(uid, subj)
        service.submit_main(u, u["level"], u["next_sheet"], 60, {})
    assert service.streak(uid, date.today().isoformat())["days"] == 3


def test_today_uses_student_timezone(monkeypatch):
    from datetime import date, datetime, timezone
    from core import clock
    monkeypatch.setenv("MONKU_TZ", "America/Toronto")
    evening = datetime(2026, 12, 8, 1, 30, tzinfo=timezone.utc)      # 20 h 30 le 7 au Québec
    assert clock.today(evening) == date(2026, 12, 7)
    monkeypatch.setattr(clock, "_browser_zone", lambda: "Europe/Paris")
    assert clock.today(evening) == date(2026, 12, 8)


def test_admin_sees_student_journal_and_calendar(env):
    from streamlit.testing.v1 import AppTest
    from core import auth, db
    uid, service = env
    admin = auth.create_user("chef", "secret1", "Chef", role="admin")
    db.run("UPDATE users SET subjects='math,french,calli' WHERE id=?", uid)
    for subj in ("math", "french", "calli"):
        u = service.user(uid, subj)
        service.submit_main(u, u["level"], u["next_sheet"], 60, {})
    pages = {}
    for view in ("journal", "calendar_view"):
        at = AppTest.from_file(str(ROOT / "app" / "views" / f"{view}.py"), default_timeout=30)
        at.session_state["uid"], at.session_state["role"] = admin, "admin"
        at.run()
        assert not at.exception, [e.value for e in at.exception]
        assert at.selectbox[0].value == uid
        pages[view] = at
    assert "Maths" in pages["journal"].title[0].value
    html = " ".join(m.value for m in pages["calendar_view"].markdown)
    assert all(f"title='{n}'" in html for n in ("Maths", "Français", "Calligraphie"))


def test_admin_changes_student_avatar(env):
    from streamlit.testing.v1 import AppTest
    from core import auth, db
    uid, service = env
    admin = auth.create_user("chef", "secret1", "Chef", role="admin")
    at = AppTest.from_file(str(ROOT / "app" / "views" / "admin.py"), default_timeout=30)
    at.session_state["uid"], at.session_state["role"] = admin, "admin"
    at.run()
    at.selectbox(key=f"av{uid}").set_value("🏒")
    at.button(key=f"sv{uid}").click().run()
    assert not at.exception and db.q1("SELECT avatar FROM users WHERE id=?", uid)["avatar"] == "🏒"
    home = AppTest.from_file(str(ROOT / "app" / "views" / "home.py"), default_timeout=30)
    home.session_state["uid"], home.session_state["role"] = uid, "student"
    home.run()
    assert "🏒" in home.title[0].value


def test_journal_entries_hide_redos_keep_first_score(env):
    uid, service = env
    entries = lambda: [(e["sheet"], e["score"], e["clean"]) for e in service.journal_entries(service.history(uid))]
    service.submit_main(service.user(uid), "E", 1, 300, {})
    assert entries() == [(1, None, False)]                                   # pas encore corrigée : orange
    service.grade(service.pending_grading()[0]["id"], {"a": [1, 2], "b": []})
    assert entries() == [(1, 70, False)]
    service.submit_redo(service.user(uid), service.pending_redos(uid)[0], 60, {})
    service.grade(service.pending_grading()[0]["id"], {"a": [], "b": []})
    assert entries() == [(1, 70, True)]                                      # corrigée : bleu, note de départ
    service.submit_main(service.user(uid), "E", 1, 300, {})                  # même feuille refaite (temps trop long)
    service.grade(service.pending_grading()[0]["id"], {"a": [], "b": []})
    assert entries() == [(1, 70, True), (1, 100, True)]


def test_lists_do_not_download_handwriting(env):
    """Les listes ne lisent pas l'écriture (transfert limité sur Neon) ; attempt() la lit une seule fois."""
    uid, service = env
    service.submit_main(service.user(uid), "E", 1, 300, {"a": [[[1, 2, 0, 0.5]]]})
    for rows in (service.history(uid), service.history(uid, "math"), service.pending_grading(),
                 service.main_attempts_on(uid, service.today())):
        assert rows and "strokes" not in rows[0].keys()
    a = service.attempt(rows[0]["id"])
    assert "[1,2," in a["strokes"] and a["display_name"] == "Eleve"
    service.grade(a["id"], {"a": [1], "b": []})
    assert service.attempt(a["id"])["status"] == "graded" and "strokes" not in service.pending_redos(uid)[0].keys()
