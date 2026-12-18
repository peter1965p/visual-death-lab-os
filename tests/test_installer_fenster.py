"""Das Installer-Fenster muss sich bauen lassen und jede Seite zeigen – ohne Root und ohne etwas anzufassen."""
import subprocess
import sys
from pathlib import Path

import pytest

CODE = """
import sys
sys.path.insert(0, {installer!r}); sys.path.insert(0, {itlab!r})
from PyQt6.QtWidgets import QApplication
import oberflaeche as ob, seite_system
ob.online = lambda: True
ob.Installer.platten_laden = lambda self: None
seite_system.SystemSeite.suchen = lambda self: None
app = QApplication(sys.argv[:1])
f = ob.Installer()
assert len(ob.SCHRITTE) == f.seiten.count()
for i in range(f.seiten.count()):
    f.gehe(i)
assert f.angaben()["programme"]
for wert, farbe in ((5, ob.LOGO_BLAU), (89, ob.LOGO_BLAU), (90, ob.GRUEN), (100, ob.GRUEN), (10, ob.LOGO_BLAU)):
    f.balken_setzen(wert)
    assert farbe in f.balken.styleSheet() and f.balken.value() == wert
print("ok")
"""


def test_fenster_baut_alle_seiten():
    wurzel = Path(__file__).resolve().parents[1] / "installer"
    if subprocess.run([sys.executable if _hat_qt(sys.executable) else "/usr/bin/python3", "-c", "import PyQt6"], capture_output=True).returncode:
        pytest.skip("PyQt6 fehlt")
    python = sys.executable if _hat_qt(sys.executable) else "/usr/bin/python3"
    r = subprocess.run([python, "-B", "-c", CODE.format(installer=str(wurzel), itlab=str(wurzel / "itlab"))],
                       capture_output=True, text=True, timeout=60, env={"QT_QPA_PLATFORM": "offscreen", "PATH": "/usr/bin", "HOME": "/tmp"})
    assert r.stdout.strip().endswith("ok"), r.stderr[-800:]


def _hat_qt(python):
    return subprocess.run([python, "-c", "import PyQt6"], capture_output=True).returncode == 0
