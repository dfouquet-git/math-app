"""Version en service (page Administration) : commit git, avec lecture directe de .git si la commande git manque."""
import subprocess
from datetime import datetime, timezone

from core import version


def test_current_matches_git():
    v = version.current()
    sha = subprocess.run(["git", "rev-parse", "--short=7", "HEAD"], cwd=version.ROOT, capture_output=True,
                         text=True).stdout.strip()
    assert v.sha == sha and v.date is not None and v.subject
    assert v.label().startswith(sha)


def test_from_files_loose_packed_and_detached(tmp_path):
    g = tmp_path / ".git"
    (g / "refs" / "heads").mkdir(parents=True)
    (g / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (g / "refs" / "heads" / "main").write_text("abcdef1234567890\n", encoding="utf-8")
    assert version._from_files(g) == version.Version("abcdef1", branch="main")
    (g / "refs" / "heads" / "main").unlink()
    (g / "packed-refs").write_text("# pack-refs with: peeled\n1234567aaaa refs/heads/main\n", encoding="utf-8")
    assert version._from_files(g).sha == "1234567"
    (g / "HEAD").write_text("fedcba9876543\n", encoding="utf-8")
    assert version._from_files(g) == version.Version("fedcba9")


def test_label_and_when():
    assert version.Version().label() == "inconnue"
    d = datetime(2026, 12, 5, 16, 0, tzinfo=timezone.utc)
    assert "(UTC" in version.when(d)
    assert version.Version("abc1234", d, dirty=True).label().startswith("abc1234 (+ modifications locales) · 2026-12-0")
