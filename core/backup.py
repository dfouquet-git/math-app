"""Sauvegarde, restauration et migration de la base (SQLite ou PostgreSQL/Neon).

    python -m core.backup                       # sauvegarde la base active dans MONKU_BACKUP_DIR (défaut : OneDrive\\Backup - Database)
    python -m core.backup --dir D:\\sauvegardes  # autre dossier
    python -m core.backup restore FICHIER       # restaure .json.gz (ou .db SQLite) dans la base active (doit être vide, ou --force)
    python -m core.backup migrate data\\app.db   # copie un fichier SQLite dans la base active (ex. Neon) et vérifie les volumes

Formats : SQLite -> copie cohérente .db (API backup) ; PostgreSQL -> pg_dump (.dump) s'il est installé, et toujours un
export portable .json.gz (toutes les tables), lisible par `restore` quel que soit le moteur."""
from __future__ import annotations

import gzip
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from . import db


def default_dir() -> Path:
    env = os.environ.get("MONKU_BACKUP_DIR")
    if env:
        return Path(env).expanduser()
    one = Path.home() / "OneDrive" / "Backup - Database"
    return one if one.parent.exists() else Path(__file__).resolve().parents[1] / "backups"


# ---------------------------------------------------------------------------------------------------------------
# Export / import portable
# ---------------------------------------------------------------------------------------------------------------
def dump() -> dict:
    """Toutes les tables de la base active : {"app": "monku", "created_at": ..., "tables": {nom: [lignes]}}."""
    tables = {t: [dict(r) for r in db.q(f"SELECT * FROM {t} ORDER BY 1")] for t in db.TABLES}
    return {"app": "monku", "created_at": db.now(), "backend": db.backend(), "tables": tables}


def dump_bytes() -> bytes:
    return gzip.compress(json.dumps(dump(), ensure_ascii=False).encode("utf-8"))


def counts() -> dict[str, int]:
    return {t: db.q1(f"SELECT COUNT(*) AS n FROM {t}")["n"] for t in db.TABLES}


def _read_sqlite(path: Path) -> dict:
    c = sqlite3.connect(path)
    c.row_factory = sqlite3.Row
    have = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    tables = {t: [dict(r) for r in c.execute(f"SELECT * FROM {t} ORDER BY rowid")] if t in have else [] for t in db.TABLES}
    c.close()
    return {"app": "monku", "tables": tables}


def load(data: dict, force: bool = False) -> dict[str, int]:
    """Copie `data` dans la base active (créée au besoin). Refuse si elle contient déjà des comptes, sauf --force."""
    db.init()
    if db.q1("SELECT COUNT(*) AS n FROM users")["n"] and not force:
        raise SystemExit("La base cible contient déjà des utilisateurs : utilisez --force pour la vider d'abord.")
    if force:
        for t in reversed(db.TABLES):
            db.run(f"DELETE FROM {t}")
    for t in db.TABLES:
        rows = data["tables"].get(t) or []
        if not rows:
            continue
        # colonnes de la cible seulement (une vieille sauvegarde peut en avoir moins, jamais plus)
        cols = [c for c in rows[0].keys()]
        sql = f"INSERT INTO {t}({','.join(cols)}) VALUES({','.join('?' * len(cols))})"
        db.many(sql, [tuple(r.get(c) for c in cols) for r in rows])
    db.reset_sequences()
    return counts()


# ---------------------------------------------------------------------------------------------------------------
# Sauvegarde
# ---------------------------------------------------------------------------------------------------------------
def backup(folder: Path | None = None) -> list[Path]:
    folder = Path(folder) if folder else default_dir()
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out: list[Path] = []
    if db.is_pg():
        exe = shutil.which("pg_dump")
        if exe:
            dest = folder / f"monku_{stamp}.dump"
            subprocess.run([exe, "--format=custom", "--no-owner", f"--file={dest}", db.database_url()], check=True)
            out.append(dest)
    else:
        dest = folder / f"monku_{stamp}.db"
        src = sqlite3.connect(db.db_path())
        dst = sqlite3.connect(dest)
        src.backup(dst)
        dst.close()
        src.close()
        out.append(dest)
    js = folder / f"monku_{stamp}.json.gz"
    js.write_bytes(dump_bytes())
    out.append(js)
    return out


def prune(folder: Path, keep: int = 60) -> int:
    """Garde les `keep` sauvegardes les plus récentes de chaque type."""
    n = 0
    for pat in ("monku_*.db", "monku_*.dump", "monku_*.json.gz"):
        files = sorted(folder.glob(pat))
        for f in files[:-keep]:
            f.unlink()
            n += 1
    return n


def main(argv: list[str]) -> int:
    force = "--force" in argv
    argv = [a for a in argv if a != "--force"]
    folder = None
    if "--dir" in argv:
        i = argv.index("--dir")
        folder = Path(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    if argv[:1] == ["restore"] and len(argv) == 2:
        p = Path(argv[1])
        data = _read_sqlite(p) if p.suffix == ".db" else json.loads(gzip.decompress(p.read_bytes()).decode("utf-8"))
        print("restauré :", load(data, force))
    elif argv[:1] == ["migrate"] and len(argv) == 2:
        src = _read_sqlite(Path(argv[1]))
        want = {t: len(r) for t, r in src["tables"].items()}
        got = load(src, force)
        from . import blobs
        for kind in blobs.files():                     # glyphes appris (fichiers locaux) -> base
            blobs.push(kind)
        print(f"{'table':10} {'source':>8} {'cible':>8}")
        for t in db.TABLES:
            print(f"{t:10} {want[t]:8} {got[t]:8}{'' if want[t] == got[t] else '   <-- DIFFÉRENT'}")
        if want != got:
            return 1
        print(f"migration vérifiée vers {db.backend()}")
    elif not argv:
        try:
            files = backup(folder)
        except Exception as e:
            if "does not exist" in str(e):
                print("La base Neon est vide (aucune table) : lancez d'abord la migration "
                      "(python -m core.backup migrate data\\app.db).")
                return 1
            raise
        for f in files:
            print("sauvegarde :", f, f"({f.stat().st_size // 1024} Ko)")
        n = prune(files[0].parent)
        print("anciennes sauvegardes supprimées :", n) if n else None
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
