"""Couche base de données : traduction SQLite -> PostgreSQL, sauvegarde et restauration."""
import gzip
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _fresh():
    os.environ.pop("DATABASE_URL", None)
    os.environ["MATH_APP_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
    from core import auth, db
    db.init()
    return auth, db


def test_to_pg_translation():
    from core.db import to_pg
    assert to_pg("SELECT * FROM t WHERE a=? AND b=?") == "SELECT * FROM t WHERE a=%s AND b=%s"
    assert to_pg("INSERT INTO attempts(id,only,x) VALUES(?,?,?)") == 'INSERT INTO attempts(id,"only",x) VALUES(%s,%s,%s)'
    assert to_pg("SELECT 'only ? 100%' AS s, only FROM t").startswith("SELECT 'only ? 100%%' AS s")
    assert to_pg("SELECT x LIKE '%a%' FROM t") == "SELECT x LIKE '%%a%%' FROM t"
    assert "SERIAL PRIMARY KEY" in to_pg("id INTEGER PRIMARY KEY AUTOINCREMENT")
    assert '"only"' not in to_pg("SELECT randomonly, only_x FROM t")


def test_sqlite_stays_default_and_database_url_switch():
    os.environ["MATH_APP_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
    os.environ["DATABASE_URL"] = "postgresql://u:p@h/db"
    from core import db
    assert db.backend() == "sqlite"                  # MATH_APP_DB l'emporte
    del os.environ["MATH_APP_DB"]
    assert db.backend() == "postgresql"
    os.environ["DATABASE_URL"] = "sqlite:///x.db"
    assert db.backend() == "sqlite"
    del os.environ["DATABASE_URL"]


def test_backup_and_restore_roundtrip():
    auth, db = _fresh()
    from core import backup
    uid = auth.create_user("eleve", "secret1", "Eleve", level="E", start_sheet=1)
    db.run("INSERT INTO attempts(user_id,level,sheet,kind,day,seconds,strokes,subject,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
           uid, "E", 1, "main", "2026-01-01", 5, '{"a":[]}', "math", db.now())
    folder = Path(tempfile.mkdtemp())
    files = backup.backup(folder)
    assert {f.suffix for f in files} == {".db", ".gz"}
    data = json.loads(gzip.decompress(next(f for f in files if f.suffix == ".gz").read_bytes()))
    assert [u["username"] for u in data["tables"]["users"]] == ["eleve"]
    for src in files:                                     # .db et .json.gz se restaurent tous les deux
        _, db2 = _fresh()
        backup.main(["restore", str(src)])
        assert db2.q1("SELECT username FROM users")["username"] == "eleve"
        assert db2.q1("SELECT strokes FROM attempts")["strokes"] == '{"a":[]}'
        nid = db2.run("INSERT INTO attempts(user_id,level,sheet,kind,day,seconds,strokes,subject,created_at) "
                      "VALUES(?,?,?,?,?,?,?,?,?)", uid, "E", 2, "main", "2026-01-02", 5, "{}", "math", db2.now())
        assert nid > 1


def test_restore_refuses_non_empty_target():
    auth, db = _fresh()
    from core import backup
    auth.create_user("eleve", "secret1", "Eleve", level="E", start_sheet=1)
    f = backup.backup(Path(tempfile.mkdtemp()))[0]
    try:
        backup.main(["restore", str(f)])
    except SystemExit as e:
        assert "déjà" in str(e)
    else:
        raise AssertionError("une base non vide ne doit pas être écrasée")


def test_login_lockout():
    auth, db = _fresh()
    auth.create_user("eleve", "secret1", "Eleve", level="E", start_sheet=1)
    for _ in range(auth.MAX_FAILS):
        assert auth.authenticate("Eleve", "mauvais") is None
    try:
        auth.authenticate("eleve", "secret1")             # bon mot de passe, mais bloqué
    except auth.TooManyAttempts as e:
        assert 0 < e.seconds <= auth.LOCK_MIN * 60
    else:
        raise AssertionError("l'identifiant devait être bloqué")
    db.run("UPDATE login_fails SET locked_until=?", "2000-01-01T00:00:00")     # blocage expiré
    assert auth.authenticate("eleve", "secret1")["username"] == "eleve"
    assert db.q1("SELECT * FROM login_fails") is None                           # succès : compteur remis à zéro
    for _ in range(auth.MAX_FAILS - 1):                                         # identifiant inconnu : compté aussi
        auth.authenticate("inconnu", "x")
    assert db.q1("SELECT n FROM login_fails WHERE username='inconnu'")["n"] == auth.MAX_FAILS - 1


def test_local_settings_file(tmp_path, monkeypatch):
    """monku.local.env : CLÉ=valeur, commentaires, guillemets ; une variable déjà définie l'emporte."""
    from core import settings
    f = tmp_path / "monku.local.env"
    f.write_text("# commentaire\nMONKU_DIR=C:/chemin/projet\nMONKU_BACKUP_DIR=\"D:/sauv\"\nVIDE=\nMONKU_PORT=9000\n",
                 encoding="utf-8")
    assert settings.read(f) == {"MONKU_DIR": "C:/chemin/projet", "MONKU_BACKUP_DIR": "D:/sauv", "MONKU_PORT": "9000"}
    monkeypatch.setenv("MONKU_PORT", "8600")
    monkeypatch.delenv("MONKU_BACKUP_DIR", raising=False)
    settings.load(f)
    import os
    assert os.environ["MONKU_PORT"] == "8600" and os.environ["MONKU_BACKUP_DIR"] == "D:/sauv"


def test_pool_retries_and_is_shared(monkeypatch):
    import sys

    import psycopg2
    from psycopg2 import pool

    from core import db
    calls = []

    def fake(*a, **k):
        calls.append(1)
        if len(calls) < 3:
            raise psycopg2.OperationalError("réveil")
        return object()

    monkeypatch.setattr(pool, "ThreadedConnectionPool", fake)
    monkeypatch.setattr(db, "RETRY_WAITS", (0, 0, 0))
    monkeypatch.setattr(db, "database_url", lambda: "postgresql://essai")
    monkeypatch.setattr(sys, "_monku_pools", {}, raising=False)
    assert db._get_pool() is db._get_pool() and len(calls) == 3
