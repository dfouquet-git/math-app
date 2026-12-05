"""Vérifications rapides avant de lancer monKu en local (quelques secondes). Code de sortie : 0 tout est bon,
1 erreur (ne pas lancer). Le choix du port est fait par scripts/lancer.py.

    python scripts/verifier.py
"""
from __future__ import annotations

import argparse
import importlib
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

OK, KO, AV = "  [OK]  ", "  [ERREUR]  ", "  [ATTENTION]  "
MODULES = ["streamlit", "sympy", "yaml", "sklearn", "scipy", "joblib", "numpy", "PIL"]


def check(label: str, fn) -> bool:
    t = time.perf_counter()
    try:
        detail = fn()
    except Exception as e:  # noqa: BLE001
        print(f"{KO}{label} : {e}")
        return False
    ms = (time.perf_counter() - t) * 1000
    print(f"{OK}{label}" + (f" : {detail}" if detail else "") + (f"  ({ms:.0f} ms)" if ms > 300 else ""))
    return True


def python_version():
    if sys.version_info < (3, 10):
        raise RuntimeError(f"Python {sys.version.split()[0]} trop ancien (3.10+ requis)")
    return f"Python {sys.version.split()[0]} ({sys.executable})"


def modules():
    missing = []
    for m in MODULES:
        try:
            importlib.import_module(m)
        except ImportError:
            missing.append(m)
    if missing:
        raise RuntimeError("modules manquants : " + ", ".join(missing)
                           + " -> pip install -r requirements.txt")
    import streamlit
    return f"{len(MODULES)} modules, streamlit {streamlit.__version__}"


def app_code():
    for m in ("core.service", "subjects", "ocr.grading", "ocr.grading_text"):
        importlib.import_module(m)
    return "le code de l'application se charge"


def ocr_models():
    missing = [f for f in ("digits.joblib", "letters.joblib") if not (ROOT / "ocr" / "models" / f).exists()]
    if missing:
        raise RuntimeError("modèles OCR absents : " + ", ".join(missing))
    return "chiffres et lettres"


def database():
    from core import db
    db.init()
    n = db.q1("SELECT COUNT(*) AS n FROM users")["n"]
    where = db.db_path() if db.backend() == "sqlite" else "PostgreSQL (DATABASE_URL)"
    if db.backend() == "sqlite":
        status = db.q1("PRAGMA quick_check")[0]
        if status != "ok":
            raise RuntimeError(f"base endommagée ({status}) : restaurer une sauvegarde (python -m core.backup restore ...)")
    if not n:
        print(f"{AV}aucun compte : l'écran de première configuration s'affichera")
    return f"{where}, {n} compte(s)"


def main(argv=None) -> int:
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    print("Vérifications de monKu")
    ok = all([check("Python", python_version), check("Dépendances", modules), check("Code", app_code),
              check("Modèles OCR", ocr_models), check("Base de données", database)])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
