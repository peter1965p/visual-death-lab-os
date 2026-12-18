"""HomeNet aktualisiert sich selbst: nachsehen, ob auf GitHub eine neuere Version liegt, und sie auf Knopfdruck holen.

Installiert (Visual Death OS) läuft dafür der Updater des Systems über pkexec; aus einem Git-Klon genügt „git pull“."""
import re
import subprocess
import time
import urllib.request
from pathlib import Path

from version import VERSION

URL = "https://raw.githubusercontent.com/peter1965p/visual-death-lab-os/main/homelab/version.py"
KLON = Path(__file__).resolve().parent.parent
UPDATER = "/usr/local/bin/itlab-aktualisieren"
_stand = None  # (Zeit, neueste Version)


def nummer(text: str) -> tuple:
    return tuple(int(z) for z in re.findall(r"\d+", text)[:3])


def holen() -> str:
    with urllib.request.urlopen(URL, timeout=10) as a:
        m = re.search(r'VERSION = "(\d+\.\d+\.\d+)"', a.read(2000).decode(errors="replace"))
    return m.group(1) if m else ""


def pruefen(lade=holen, jetzt=time.monotonic) -> dict:
    """Höchstens alle 30 Minuten bei GitHub nachfragen; ohne Netz gibt es eben keine neue Version."""
    global _stand
    if not _stand or jetzt() - _stand[0] > 1800:
        try:
            _stand = (jetzt(), lade())
        except OSError:
            _stand = (jetzt(), "")
    neu = _stand[1]
    return {"version": VERSION, "neu": neu if nummer(neu) > nummer(VERSION) else ""}


def einspielen(run=subprocess.run, klon: Path = KLON):
    befehl = ["git", "-C", str(klon), "pull", "--ff-only"] if (klon / ".git").exists() else ["pkexec", UPDATER]
    try:
        r = run(befehl, capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ValueError("Das Update ließ sich nicht starten.") from e
    if r.returncode:
        raise ValueError(("Das Update hat nicht geklappt: " + (r.stderr or r.stdout).strip()[-200:]).strip())
