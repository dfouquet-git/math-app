"""HTML -> PDF via Chrome/Edge sans interface (aucune dépendance Python en plus)."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]


def browser() -> str | None:
    for c in CANDIDATES:
        if Path(c).exists():
            return c
    return shutil.which("chrome") or shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("msedge")


def html_to_pdf(html: str) -> bytes | None:
    exe = browser()
    if not exe:
        return None
    html = html.replace("<style>", "<style>@page{size:A4;margin:0}@media print{body{background:#fff!important}.page{margin:0!important;height:1120px!important;box-sizing:border-box;overflow:hidden;page-break-after:always;break-after:page}}", 1)
    with tempfile.TemporaryDirectory() as d:
        src, out = Path(d) / "s.html", Path(d) / "s.pdf"
        src.write_text(html, encoding="utf-8")
        try:
            subprocess.run([exe, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                            f"--user-data-dir={d}/profile", f"--print-to-pdf={out}", src.as_uri()],
                           check=True, timeout=120, capture_output=True)
        except (subprocess.SubprocessError, OSError):
            return None
        return out.read_bytes() if out.exists() else None
