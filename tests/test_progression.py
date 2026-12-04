import os
import tempfile

from core import auth, db
from core.progression import advance, go_back, judge_day, score_from_errors


def test_score():
    assert [score_from_errors(n) for n in range(5)] == [100, 80, 70, 60, 60]


def test_advance_level():
    assert advance("E", 200) == ("F", 1) and advance("J", 200) == ("J", 200) and advance("E", 5) == ("E", 6)


def test_slow_twice_goes_back():
    v1 = judge_day(1800, 2, 3, 5, 0)      # 15 min/feuille
    assert v1.slow_days == 1 and not v1.go_back
    v2 = judge_day(1800, 2, 3, 5, v1.slow_days)
    assert v2.go_back and v2.slow_days == 0
    assert go_back("E", 25, 1) == ("E", 15) and go_back("E", 4, 1) == ("E", 1)


def test_fast_resets_counter():
    assert judge_day(300, 2, 3, 5, 1).slow_days == 0


def test_auth_roundtrip():
    os.environ["MATH_APP_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
    db.init()
    auth.create_user("eleve", "secret1", "Eleve")
    assert auth.authenticate("Eleve", "secret1")["display_name"] == "Eleve"
    assert auth.authenticate("eleve", "mauvais") is None


def test_session_token_roundtrip():
    os.environ["MATH_APP_DB"] = os.path.join(tempfile.mkdtemp(), "s.db")
    db.init()
    uid = auth.create_user("bob", "secret1", "Bob")
    tok = auth.create_session(uid)
    assert auth.user_from_token(tok)["id"] == uid
    auth.delete_session(tok)
    assert auth.user_from_token(tok) is None
