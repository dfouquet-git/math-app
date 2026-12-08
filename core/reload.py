"""Streamlit Cloud applique souvent un push sans redémarrer le serveur : les pages sont relues, mais les modules déjà
importés restent en mémoire (ex. une nouvelle colonne jamais créée parce que l'ancien core.db est toujours là).
app/main.py appelle refresh() à chaque exécution : si le code a changé, les modules du projet sont oubliés puis
réimportés, et la base est remise à jour par db.init()."""
from __future__ import annotations

import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ("core", "app", "subjects", "ocr")
_lock = threading.Lock()


def stamp(root: Path = ROOT) -> float:
    return max((f.stat().st_mtime for p in PACKAGES for f in (root / p).rglob("*.py")), default=0.0)


def refresh(root: Path = ROOT) -> bool:
    """True si des modules ont été oubliés. La marque est gardée sur `sys`, qui survit au rechargement."""
    with _lock:
        new = stamp(root)
        if getattr(sys, "_monku_stamp", None) == new:
            return False
        sys._monku_stamp = new
        stale = [m for m in list(sys.modules) if m.split(".")[0] in PACKAGES and m != __name__]
        for m in stale:
            del sys.modules[m]
        sys.modules.pop(__name__, None)
        return bool(stale)
