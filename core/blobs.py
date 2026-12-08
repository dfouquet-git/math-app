"""Glyphes appris (chiffres et lettres de l'élève) : fichiers .jsonl, doublés en base avec PostgreSQL.

Le disque de Streamlit Cloud est effacé à chaque redémarrage ; la base (Neon) est la source de vérité :
  - restore() au démarrage : recrée les fichiers à partir de la base ;
  - push(kind) après chaque apprentissage : copie le fichier dans la base ;
  - python -m core.blobs pull : récupère les fichiers sur le PC avant un ré-entraînement.
Avec SQLite (usage local), les fichiers restent la seule source : rien n'est copié."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

from . import db


def files() -> dict[str, Path]:
    from ocr.classifier import USER_GLYPHS
    from ocr.letters import USER_LETTERS
    return {"glyphs": USER_GLYPHS, "letters": USER_LETTERS}


def push(kind: str) -> None:
    if not db.is_pg():
        return
    path = files()[kind]
    content = path.read_text(encoding="utf-8") if path.exists() else ""
    if db.q1("SELECT kind FROM blobs WHERE kind=?", kind):
        db.run("UPDATE blobs SET content=?, updated_at=? WHERE kind=?", content, db.now(), kind)
    else:
        db.run("INSERT INTO blobs(kind, content, updated_at) VALUES(?,?,?)", kind, content, db.now())


def restore(force: bool = False) -> list[str]:
    """Écrit sur le disque les fichiers connus de la base (PostgreSQL seulement). Retourne les types restaurés."""
    if not db.is_pg():
        return []
    done = []
    for kind, path in files().items():
        if not force and path.exists():              # comparer l'empreinte évite de retélécharger un fichier identique
            here = hashlib.md5(path.read_text(encoding="utf-8").encode("utf-8")).hexdigest()
            if db.q1("SELECT kind FROM blobs WHERE kind=? AND md5(content)=?", kind, here):
                continue
        row = db.q1("SELECT content FROM blobs WHERE kind=?", kind)
        if row is None:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(row["content"], encoding="utf-8")
        done.append(kind)
    return done


if __name__ == "__main__":
    if sys.argv[1:] == ["pull"]:
        print("fichiers écrits :", restore(force=True) or "aucun (rien en base)")
    elif sys.argv[1:] == ["push"]:
        for k in files():
            push(k)
        print("fichiers envoyés dans la base")
    else:
        print("usage : python -m core.blobs pull|push")
