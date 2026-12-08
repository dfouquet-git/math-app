"""Accès à la base : SQLite (défaut) ou PostgreSQL (Neon).

Choix du moteur : MATH_APP_DB (chemin SQLite) l'emporte ; sinon DATABASE_URL (variable d'environnement ou secret Streamlit) « postgresql://… » → PostgreSQL ; sinon data/app.db. Les requêtes s'écrivent en SQLite (marqueurs ?) et sont adaptées pour PostgreSQL."""
from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from . import settings  # noqa: F401,E402  (charge monku.local.env : paramètres du poste, hors dépôt)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT UNIQUE NOT NULL,
  display_name TEXT NOT NULL,
  salt TEXT NOT NULL, pw_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('admin','student')),
  level TEXT NOT NULL DEFAULT 'E',
  next_sheet INTEGER NOT NULL DEFAULT 1,
  start_sheet INTEGER NOT NULL DEFAULT 1,
  slow_days INTEGER NOT NULL DEFAULT 0,
  active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS attempts(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  level TEXT NOT NULL, sheet INTEGER NOT NULL,
  kind TEXT NOT NULL DEFAULT 'main' CHECK(kind IN ('main','redo')),
  parent_id INTEGER REFERENCES attempts(id),
  day TEXT NOT NULL,
  seconds INTEGER NOT NULL DEFAULT 0,
  strokes TEXT NOT NULL DEFAULT '{}',
  status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','graded')),
  wrong TEXT NOT NULL DEFAULT '{}',      -- {"a":[2,5],"b":[1]}
  score INTEGER,
  needs_redo INTEGER NOT NULL DEFAULT 0,
  redone_by INTEGER,
  only TEXT,                              -- numéros refaits pour un redo
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_att_user_day ON attempts(user_id, day);
CREATE TABLE IF NOT EXISTS progress(          -- progression par matière (les maths restent dans users)
  user_id INTEGER NOT NULL REFERENCES users(id), subject TEXT NOT NULL,
  level TEXT NOT NULL, next_sheet INTEGER NOT NULL DEFAULT 1, start_sheet INTEGER NOT NULL DEFAULT 1,
  slow_days INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(user_id, subject)
);
CREATE TABLE IF NOT EXISTS login_fails(       -- échecs de connexion par identifiant : blocage temporaire (voir core/auth.py)
  username TEXT PRIMARY KEY, n INTEGER NOT NULL DEFAULT 0, first_at TEXT NOT NULL, locked_until TEXT
);
CREATE TABLE IF NOT EXISTS sessions(
  token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), created_at TEXT NOT NULL
);
"""

TABLES = ["users", "attempts", "progress", "sessions", "blobs"]      # ordre de copie (parents avant enfants)
BLOBS = """
CREATE TABLE IF NOT EXISTS blobs(          -- fichiers appris (glyphes de l'élève) gardés en base : le disque de Streamlit Cloud est éphémère
  kind TEXT PRIMARY KEY, content TEXT NOT NULL, updated_at TEXT NOT NULL
);
"""

# ---------------------------------------------------------------------------------------------------------------
# Choix du moteur
# ---------------------------------------------------------------------------------------------------------------
def database_url() -> str | None:
    """URL PostgreSQL si on doit l'utiliser, sinon None (SQLite)."""
    if os.environ.get("MATH_APP_DB"):
        return None
    url = os.environ.get("DATABASE_URL")
    if not url:
        try:                                   # Streamlit Cloud : panneau Secrets
            import streamlit as st
            url = st.secrets.get("DATABASE_URL")
        except Exception:
            url = None
    if url and url.startswith("sqlite"):
        return None
    return url or None


def is_pg() -> bool:
    return database_url() is not None


def backend() -> str:
    return "postgresql" if is_pg() else "sqlite"


def db_path() -> Path:
    p = Path(os.environ.get("MATH_APP_DB", Path(__file__).resolve().parents[1] / "data" / "app.db"))
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


class Row(dict):
    """Ligne de résultat PostgreSQL : accès par nom ou par position, comme sqlite3.Row."""
    def __getitem__(self, k):
        if isinstance(k, int):
            return list(self.values())[k]
        return super().__getitem__(k)


_LIT = re.compile(r"('(?:[^']|'')*')")


def to_pg(sql: str) -> str:
    """SQLite -> PostgreSQL : ? -> %s, % échappé, mot réservé « only » entre guillemets, AUTOINCREMENT -> SERIAL."""
    out = []
    for i, part in enumerate(_LIT.split(sql)):
        if i % 2:
            out.append(part.replace("%", "%%"))
            continue
        part = part.replace("%", "%%").replace("?", "%s")
        part = re.sub(r'(?<![\w"])only(?![\w"])', '"only"', part)
        part = part.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
        out.append(part)
    return "".join(out)


_pool_lock = threading.Lock()
_last_used: dict[int, float] = {}
RETRY_WAITS = (1, 3, 6)          # secondes : Neon met la base en veille, le réveil peut faire échouer le 1er essai


def _connect_pool(url: str):
    from psycopg2 import OperationalError, pool
    for wait in (*RETRY_WAITS, None):
        try:
            return pool.ThreadedConnectionPool(1, 8, url, keepalives=1, keepalives_idle=30,
                                               keepalives_interval=10, keepalives_count=3, connect_timeout=15)
        except OperationalError:
            if wait is None:
                raise
            time.sleep(wait)


def _get_pool():
    """Un seul pool par processus, gardé sur `sys` : il survit au rechargement du code (core/reload.py) au lieu de
    laisser des connexions ouvertes à chaque mise à jour."""
    url = database_url()
    with _pool_lock:
        pools = sys.__dict__.setdefault("_monku_pools", {})
        if url not in pools:
            pools[url] = _connect_pool(url)
        return pools[url]


def _checkout():
    """Connexion du pool ; si elle est restée inactive (Neon coupe les connexions au repos), on la teste."""
    pl = _get_pool()
    c = pl.getconn()
    if c.closed or (time.time() - _last_used.get(id(c), 0) > 30):
        try:
            with c.cursor() as cur:
                cur.execute("SELECT 1")
            c.rollback()
        except Exception:
            try:
                pl.putconn(c, close=True)
            except Exception:
                pass
            c = pl.getconn()
    return c


@contextmanager
def _pg_conn():
    c = _checkout()
    try:
        yield c
        c.commit()
    except Exception:
        try:
            c.rollback()
        except Exception:
            pass
        raise
    finally:
        _last_used[id(c)] = time.time()
        _get_pool().putconn(c)


@contextmanager
def conn():
    """Connexion SQLite (utilisée seulement avec SQLite)."""
    c = sqlite3.connect(db_path())
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    try:
        yield c
        c.commit()
    finally:
        c.close()


_HAS_ID = ("users", "attempts")


def _pg_run(sql: str, args: tuple, fetch: bool):
    import psycopg2.extras
    text = to_pg(sql)
    m = re.match(r"\s*INSERT\s+INTO\s+(\w+)", sql, re.I)
    returning = (not fetch) and m and m.group(1).lower() in _HAS_ID and "RETURNING" not in text.upper()
    if returning:
        text += " RETURNING id"
    with _pg_conn() as c:
        with c.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(text, args)
            if fetch:
                return [Row(r) for r in cur.fetchall()]
            if returning:
                return cur.fetchone()["id"]
            return 0


_inited: set[str] = set()


def init() -> None:
    """Crée / met à jour les tables et restaure les glyphes appris. Une seule fois par processus et par base
    (Streamlit relance le script à chaque clic : sur Neon, chaque requête coûte un aller-retour réseau)."""
    key = database_url() or str(db_path())
    if key in _inited:
        return
    if is_pg():
        _init_pg()
    else:
        _init_sqlite()
    from . import blobs
    blobs.restore()
    _inited.add(key)


def _init_pg() -> None:
    schema = re.sub(r"--[^\n]*", "", SCHEMA + BLOBS)
    for stmt in (x.strip() for x in schema.split(";")):
        if stmt:
            _pg_run(stmt, (), False)
    for table, col, ddl in _MIGRATIONS:
        _pg_run(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col} {ddl}", (), False)


# colonnes ajoutées après la première version : (table, colonne, définition)
_MIGRATIONS = [
    ("attempts", "auto", "TEXT"),                                    # proposition de correction automatique (OCR)
    ("attempts", "tri", "TEXT NOT NULL DEFAULT '{}'"),                # numéros justes mais pas assez réduits (△)
    ("attempts", "subject", "TEXT NOT NULL DEFAULT 'math'"),          # matière de la feuille : math ou french
    ("users", "subjects", "TEXT NOT NULL DEFAULT 'math'"),            # matières actives de l'élève
    ("users", "avatar", "TEXT NOT NULL DEFAULT '👋'"),            # image à côté du nom (core/avatars.py)
    ("attempts", "marks_ink", "TEXT"),                                # correction au crayon rouge de l'admin
]


def _init_sqlite() -> None:
    with conn() as c:
        c.executescript(SCHEMA + BLOBS)
        have = {t: {r["name"] for r in c.execute(f"PRAGMA table_info({t})")} for t in ("attempts", "users")}
        for table, col, ddl in _MIGRATIONS:
            if col not in have[table]:
                c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def q(sql: str, *args) -> list:
    if is_pg():
        return _pg_run(sql, args, True)
    with conn() as c:
        return c.execute(sql, args).fetchall()


def q1(sql: str, *args):
    rows = q(sql, *args)
    return rows[0] if rows else None


def run(sql: str, *args) -> int:
    if is_pg():
        return _pg_run(sql, args, False)
    with conn() as c:
        return c.execute(sql, args).lastrowid


def many(sql: str, rows: list[tuple]) -> None:
    """Plusieurs INSERT dans une seule transaction."""
    if is_pg():
        import psycopg2.extras
        with _pg_conn() as c:
            with c.cursor() as cur:
                psycopg2.extras.execute_batch(cur, to_pg(sql), rows, page_size=200)
        return
    with conn() as c:
        c.executemany(sql, rows)


def reset_sequences() -> None:
    """PostgreSQL : après une copie avec identifiants fixés, le prochain id doit suivre le plus grand."""
    if not is_pg():
        return
    for t in _HAS_ID:
        _pg_run(f"SELECT setval(pg_get_serial_sequence('{t}','id'), COALESCE((SELECT MAX(id) FROM {t}), 1))", (), True)


def dumps(x) -> str:
    return json.dumps(x, separators=(",", ":"))
