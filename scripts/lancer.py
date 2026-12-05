"""Lance monKu en local : vérifications rapides, choix du port, serveur Streamlit, ouverture du navigateur.

    python scripts/lancer.py            # port préféré 8512 (ou variable MONKU_PORT)

Ports :
  - si monKu (ce dossier) tourne déjà sur un port de la plage, on ouvre simplement le navigateur dessus ;
  - si le port préféré est pris par AUTRE CHOSE (une autre app Streamlit, le serveur de test…), on prend le
    premier port libre de la plage au lieu d'entrer en conflit.
Fermer la fenêtre (ou Ctrl+C) arrête le serveur.
"""
from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import verifier  # noqa: E402
from core import settings  # noqa: E402,F401  (monku.local.env : MONKU_PORT…)

PREFERRED = int(os.environ.get("MONKU_PORT") or 8512)
RANGE = range(PREFERRED, PREFERRED + 15)


def listening_pids() -> dict[int, int]:
    """Port TCP en écoute -> PID (via netstat, disponible sur tout Windows)."""
    out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, errors="replace").stdout
    ports = {}
    for m in re.finditer(r"^\s*TCP\s+\S+:(\d+)\s+\S+\s+LISTENING\s+(\d+)", out, re.M):
        ports.setdefault(int(m.group(1)), int(m.group(2)))
    return ports


def command_line(pid: int) -> str:
    """Ligne de commande du processus ET de son parent : le python.exe d'un .venv Windows relance le Python de base
    en processus enfant, et seul le parent porte le chemin du projet."""
    ps = (f"$p=Get-CimInstance Win32_Process -Filter 'ProcessId={pid}'; $p.CommandLine; "
          "(Get-CimInstance Win32_Process -Filter \"ProcessId=$($p.ParentProcessId)\").CommandLine")
    return subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                          errors="replace").stdout.strip().replace("\n", " | ")


def is_monku(cmd: str) -> bool:
    c = cmd.replace("\\", "/").lower()
    return "streamlit" in c and "app/main.py" in c and str(ROOT).replace("\\", "/").lower() in c


def choose_port() -> tuple[int, bool]:
    """(port, déjà_lancé)."""
    used = listening_pids()
    for port in RANGE:                                  # monKu déjà lancé quelque part dans la plage ?
        if port in used and is_monku(command_line(used[port])):
            return port, True
    for port in RANGE:
        if port not in used:
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", port)) != 0:
                    if port != PREFERRED:
                        who = command_line(used[PREFERRED]) if PREFERRED in used else "?"
                        print(f"  [INFO]  le port {PREFERRED} est pris par un autre programme ({who.split(' | ')[-1][:100] or 'inconnu'})"
                              f" : monKu utilisera le port {port}")
                    return port, False
    raise SystemExit(f"Aucun port libre entre {RANGE.start} et {RANGE.stop - 1}.")


def wait_ready(url: str, proc: subprocess.Popen, timeout: float = 60) -> bool:
    end = time.time() + timeout
    while time.time() < end and proc.poll() is None:
        try:
            with urllib.request.urlopen(url + "/_stcore/health", timeout=1) as r:
                if r.status == 200:
                    return True
        except OSError:
            time.sleep(0.5)
    return False


def main() -> int:
    if verifier.main([]) != 0:
        print("\nLancement annulé : corrigez l'erreur ci-dessus.")
        return 1
    port, running = choose_port()
    url = f"http://localhost:{port}"
    if running:
        print(f"\nmonKu tourne déjà sur {url} : ouverture du navigateur.")
        webbrowser.open(url)
        return 0
    print(f"\nDémarrage de monKu sur {url} … (fermez cette fenêtre ou Ctrl+C pour l'arrêter)")
    proc = subprocess.Popen([sys.executable, "-m", "streamlit", "run", str(ROOT / "app" / "main.py"),
                             "--server.port", str(port), "--server.headless", "true",
                             "--browser.gatherUsageStats", "false"], cwd=ROOT)
    try:
        if wait_ready(url, proc):
            print(f"Prêt : {url}")
            if not os.environ.get("MONKU_NO_BROWSER"):
                webbrowser.open(url)
        return proc.wait()
    except KeyboardInterrupt:
        proc.terminate()
        return 0


if __name__ == "__main__":
    sys.exit(main())
