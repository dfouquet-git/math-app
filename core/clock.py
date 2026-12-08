"""Date du jour de l'élève. Le serveur (Streamlit Cloud) est à l'heure UTC : sans cela, une étude faite en soirée au
Québec serait datée du lendemain et la série de jours consécutifs serait fausse."""
from __future__ import annotations

import os
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from . import settings  # noqa: F401 - charge monku.local.env (MONKU_TZ)


def _browser_zone() -> str | None:
    try:
        import streamlit as st
        return st.context.timezone
    except Exception:  # noqa: BLE001 - hors d'une session Streamlit
        return None


def today(now: datetime | None = None) -> date:
    """Fuseau du navigateur, sinon MONKU_TZ, sinon celui du poste."""
    now = now or datetime.now(timezone.utc)
    for name in (_browser_zone(), os.environ.get("MONKU_TZ")):
        if name:
            try:
                return now.astimezone(ZoneInfo(name)).date()
            except (KeyError, ValueError):
                pass
    return now.astimezone().date()
