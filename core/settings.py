"""Paramètres propres à chaque poste, hors du dépôt : fichier `monku.local.env` à la racine du projet (ignoré par git,
modèle : `monku.local.env.example`). Lignes `CLÉ=valeur` ; `#` pour les commentaires.

Les valeurs vont dans `os.environ` sans écraser une variable déjà définie (une variable de la session l'emporte).
Clés utilisées : MONKU_DIR (dossier du projet, pour les commandes PowerShell), MONKU_BACKUP_DIR, MONKU_PORT."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / "monku.local.env"


def read(path: Path = FILE) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
            val = val[1:-1]
        if key.strip() and val:
            out[key.strip()] = val
    return out


def load(path: Path = FILE) -> dict[str, str]:
    vals = read(path)
    for k, v in vals.items():
        os.environ.setdefault(k, v)
    return vals


load()
