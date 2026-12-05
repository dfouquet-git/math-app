"""Version du code en service : commit git, sa date et son message, et l'heure de démarrage du serveur.

Sert à vérifier qu'un déploiement (Streamlit Cloud redéploie à chaque push sur main) tourne bien sur le dernier commit :
à comparer avec `git log --oneline -1` sur le poste. Relu à chaque appel (quelques dizaines de ms) : si Cloud tire le
nouveau code sans redémarrer le processus, on voit le commit réellement présent ; l'heure de démarrage, elle, ne change
pas, ce qui montre que le serveur tourne encore depuis l'ancien démarrage.

Ordre : commande git ; à défaut, lecture directe de .git (HEAD, refs, packed-refs : identifiant seulement)."""
from __future__ import annotations

import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STARTED = datetime.now(timezone.utc)


def when(d: datetime) -> str:
    """Date lisible avec son décalage (le serveur de Cloud est à l'heure UTC)."""
    d = d.astimezone()
    off = d.strftime("%z")
    return d.strftime("%Y-%m-%d %H:%M") + (f" (UTC{off[:3]}:{off[3:]})" if off else "")


@dataclass(frozen=True)
class Version:
    sha: str = ""                  # identifiant court (7 caractères), vide si inconnu
    date: datetime | None = None   # date du commit
    subject: str = ""              # première ligne du message
    branch: str = ""
    dirty: bool = False            # modifications locales non commitées (sur le poste seulement)

    def label(self) -> str:
        if not self.sha:
            return "inconnue"
        out = self.sha + (" (+ modifications locales)" if self.dirty else "")
        if self.date:
            out += " · " + when(self.date)
        return out


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          timeout=5, check=True).stdout.strip()


def _from_git() -> Version:
    sha, iso, subject = _git("log", "-1", "--format=%h%x00%cI%x00%s", "--abbrev=7").split("\x00", 2)
    try:
        branch = _git("rev-parse", "--abbrev-ref", "HEAD")
    except Exception:  # noqa: BLE001
        branch = ""
    try:
        dirty = bool(_git("status", "--porcelain", "--untracked-files=no"))
    except Exception:  # noqa: BLE001
        dirty = False
    return Version(sha, datetime.fromisoformat(iso), subject, "" if branch == "HEAD" else branch, dirty)


def _from_files(git_dir: Path) -> Version:
    head = (git_dir / "HEAD").read_text(encoding="utf-8").strip()
    if not head.startswith("ref:"):
        return Version(head[:7])
    ref = head[4:].strip()
    branch = ref.rsplit("/", 1)[-1]
    loose = git_dir / ref
    if loose.exists():
        return Version(loose.read_text(encoding="utf-8").strip()[:7], branch=branch)
    packed = git_dir / "packed-refs"
    if packed.exists():
        for line in packed.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1] == ref:
                return Version(parts[0][:7], branch=branch)
    return Version(branch=branch)


def current() -> Version:
    try:
        return _from_git()
    except Exception:  # noqa: BLE001  (git absent, pas un dépôt, délai dépassé)
        pass
    try:
        return _from_files(ROOT / ".git")
    except Exception:  # noqa: BLE001
        return Version()
