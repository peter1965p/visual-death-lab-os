"""Anmeldebildschirm: greetd-Ablauf gegen einen nachgestellten Dienst, Fensteraufbau, Rückfall."""
import os
import subprocess
from pathlib import Path

W = Path(__file__).resolve().parent.parent
ORDNER = W / "overlay/usr/share/itlab/anmeldung"

PROBE = r'''
import json, socket, struct, sys, tempfile, threading
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import anmeldung as a
from PyQt6.QtWidgets import QApplication

def dienst(antworten, gesehen):
    ort = str(Path(tempfile.mkdtemp()) / "s")
    s = socket.socket(socket.AF_UNIX); s.bind(ort); s.listen()
    def lauf():
        c, _ = s.accept()
        for antwort in antworten:
            gesehen.append(a.lesen(c)); a.senden(c, antwort)
    threading.Thread(target=lauf, daemon=True).start()
    return ort

frage = {"type": "auth_message", "auth_message_type": "secret", "auth_message": "Password:"}
gesehen = []
a.anmelden(dienst([frage, {"type": "success"}, {"type": "success"}], gesehen), "anna", "probe", ["start"], ["X=1"])
assert [g["type"] for g in gesehen] == ["create_session", "post_auth_message_response", "start_session"]
assert gesehen[1]["response"] == "probe" and gesehen[2] == {"type": "start_session", "cmd": ["start"], "env": ["X=1"]}

gesehen = []
try:
    a.anmelden(dienst([frage, {"type": "error", "error_type": "auth_error", "description": "x"}, {"type": "success"}], gesehen), "anna", "falsch", ["start"])
    raise SystemExit("falsches Kennwort nicht gemeldet")
except a.GreetdFehler as f:
    assert str(f) == "Falsches Kennwort." and gesehen[-1]["type"] == "cancel_session"

p = Path(tempfile.mkdtemp())
(p / "passwd").write_text("root:x:0:0::/root:/bin/bash\nanna:x:1000:1000:Anna A,,,:/home/anna:/bin/bash\nnobody:x:65534:65534::/:/usr/bin/nologin\n")
assert a.benutzerliste(str(p / "passwd")) == [("anna", "Anna A")]
(p / "plasma.desktop").write_text("[Desktop Entry]\nName=Plasma (Wayland)\nName[de]=x\nExec=/usr/bin/env --a\nDesktopNames=KDE\n")
(p / "aaa.desktop").write_text("[Desktop Entry]\nName=Anderer\nExec=/usr/bin/true\n[Desktop Action x]\nExec=falsch\n")
(p / "weg.desktop").write_text("[Desktop Entry]\nName=Weg\nExec=gibt-es-nicht\n")
(p / "kaputt.desktop").write_text('[Desktop Entry]\nName=Kaputt\nExec=a "b\n')
assert [(n, b) for n, b, _ in a.sitzungen(str(p), str(p / "x"))] == [("Plasma", ["/usr/bin/env", "--a"]), ("Anderer", ["/usr/bin/true"])]
assert a.sitzungen(str(p), str(p / "x"))[:1] == [("Plasma", ["/usr/bin/env", "--a"], ["XDG_SESSION_TYPE=wayland", "XDG_CURRENT_DESKTOP=KDE", "XDG_SESSION_DESKTOP=KDE"])]

app = QApplication([])
f = a.Anmeldung(None, [("anna", "Anna A")], a.sitzungen(str(p)))
f.resize(1280, 720)
assert not f.grab().isNull() and f.name.text() == "Anna A" and not f.pinguin.isNull()
f.kennwort.setText("x"); f.los()
assert f.laeuft and f.kennwort.text() == ""

# Wahl der Oberfläche: läuft über alle Bildschirme mit und wird je Benutzer gemerkt
from PyQt6.QtCore import QRect
a.GEMERKT = p / "zuletzt.json"
b = a.Buehne(lambda: a.Anmeldung(None, [("anna", "Anna A")], a.sitzungen(str(p), str(p / "x"))), [QRect(0, 0, 800, 600), QRect(800, 0, 800, 600)])
b.anmeldungen[1].knoepfe.button(1).click()
assert b.anmeldungen[0].oberflaeche.currentText() == "Anderer" and b.anmeldungen[0].knoepfe.checkedId() == 1
a.merken("anna", "Anderer")
assert a.Anmeldung(None, [("anna", "Anna A")], a.sitzungen(str(p), str(p / "x"))).oberflaeche.currentText() == "Anderer"
a.GEMERKT.write_text("kaputt")
assert a.Anmeldung(None, [("anna", "Anna A")], a.sitzungen(str(p), str(p / "x"))).oberflaeche.currentText() == "Plasma"
print("ok")
'''


def test_greetd_ablauf_und_fenster():
    r = subprocess.run(["/usr/bin/python3", "-B", "-c", PROBE, str(ORDNER)], capture_output=True, text=True,
                       env={**os.environ, "QT_QPA_PLATFORM": "offscreen"}, timeout=60)
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr[-2000:]


def test_rueckfall_auf_textanmeldung(tmp_path):
    for name, inhalt in (("cage", "exit 1"), ("agreety", 'echo "text: $2"')):
        (tmp_path / name).write_text(f"#!/bin/sh\n{inhalt}\n")
        (tmp_path / name).chmod(0o755)
    r = subprocess.run(["sh", str(W / "overlay/usr/local/bin/itlab-anmeldung")], capture_output=True, text=True,
                       env={"PATH": f"{tmp_path}:/usr/bin"}, timeout=30)
    assert r.returncode == 0 and r.stdout.startswith("text: ") and "startplasma-wayland" in r.stdout
