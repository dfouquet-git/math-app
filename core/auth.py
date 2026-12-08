"""Comptes : hachage PBKDF2 (stdlib), rôles admin / student."""
from __future__ import annotations

import hashlib
import hmac
import secrets

from . import db


def _hash(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 240_000).hex()


def create_user(username: str, password: str, display_name: str, role: str = "student",
                level: str = "E", start_sheet: int = 1) -> int:
    if len(password) < 6:
        raise ValueError("Mot de passe : 6 caractères minimum.")
    salt = secrets.token_hex(16)
    return db.run(
        "INSERT INTO users(username,display_name,salt,pw_hash,role,level,next_sheet,start_sheet,created_at)"
        " VALUES(?,?,?,?,?,?,?,?,?)",
        username.strip().lower(), display_name.strip() or username, salt, _hash(password, salt), role,
        level, start_sheet, start_sheet, db.now())


def set_password(user_id: int, password: str) -> None:
    if len(password) < 6:
        raise ValueError("Mot de passe : 6 caractères minimum.")
    salt = secrets.token_hex(16)
    db.run("UPDATE users SET salt=?, pw_hash=? WHERE id=?", salt, _hash(password, salt), user_id)


MAX_FAILS = 5            # échecs permis ...
WINDOW_MIN = 15          # ... sur cette durée ; ensuite l'identifiant est bloqué
LOCK_MIN = 15            # durée du blocage


class TooManyAttempts(Exception):
    def __init__(self, seconds: int):
        self.seconds = seconds
        super().__init__(f"Trop de tentatives. Réessayez dans {max(1, -(-seconds // 60))} min.")


def _fail(name: str) -> None:
    from datetime import datetime, timedelta
    now = datetime.now()
    r = db.q1("SELECT * FROM login_fails WHERE username=?", name)
    if r is None:
        db.run("INSERT INTO login_fails(username,n,first_at,locked_until) VALUES(?,?,?,?)", name, 1, now.isoformat(), None)
        return
    n, first = r["n"], datetime.fromisoformat(r["first_at"])
    if now - first > timedelta(minutes=WINDOW_MIN):
        n, first = 0, now                                  # fenêtre expirée : on repart de zéro
    n += 1
    locked = (now + timedelta(minutes=LOCK_MIN)).isoformat() if n >= MAX_FAILS else None
    db.run("UPDATE login_fails SET n=?, first_at=?, locked_until=? WHERE username=?", n, first.isoformat(), locked, name)


def authenticate(username: str, password: str):
    """Utilisateur si le mot de passe est bon, sinon None. Après MAX_FAILS échecs, l'identifiant est bloqué LOCK_MIN
    minutes (même avec le bon mot de passe) : lève TooManyAttempts."""
    from datetime import datetime
    name = username.strip().lower()
    r = db.q1("SELECT locked_until FROM login_fails WHERE username=?", name)
    if r and r["locked_until"]:
        left = (datetime.fromisoformat(r["locked_until"]) - datetime.now()).total_seconds()
        if left > 0:
            raise TooManyAttempts(int(left))
    row = db.q1("SELECT * FROM users WHERE username=? AND active=1", name)
    if row and hmac.compare_digest(row["pw_hash"], _hash(password, row["salt"])):
        db.run("DELETE FROM login_fails WHERE username=?", name)
        return row
    _fail(name)                                            # aussi pour un identifiant inconnu : ne révèle pas qu'il existe
    return None


def has_users() -> bool:
    return db.q1("SELECT 1 FROM users LIMIT 1") is not None


def _th(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(user_id: int) -> str:
    """Jeton aléatoire gardé par le navigateur ; seul son empreinte est stockée."""
    token = secrets.token_urlsafe(32)
    db.run("INSERT INTO sessions(token_hash,user_id,created_at) VALUES(?,?,?)", _th(token), user_id, db.now())
    return token


def user_from_token(token: str, max_days: int = 30):
    row = db.q1("SELECT u.*, s.created_at AS s_at FROM sessions s JOIN users u ON u.id=s.user_id "
                "WHERE s.token_hash=? AND u.active=1", _th(token))
    if not row:
        return None
    from datetime import datetime, timedelta
    if datetime.fromisoformat(row["s_at"]) < datetime.now() - timedelta(days=max_days):
        delete_session(token)
        return None
    return row


def delete_session(token: str) -> None:
    db.run("DELETE FROM sessions WHERE token_hash=?", _th(token))
