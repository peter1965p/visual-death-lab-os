#!/usr/bin/env python3
"""Visual Death Anmeldung: eigener Anmeldebildschirm für greetd, mit dem Programmer-Pinguin.

Ohne GREETD_SOCK läuft er als Vorschau: Er prüft nichts, startet nichts und schließt mit Esc.
Das Kennwort geht nur an greetd und wird nirgends gespeichert oder protokolliert."""
import json
import math
import os
import shlex
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QConicalGradient, QFont, QLinearGradient, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import QApplication, QButtonGroup, QComboBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

ORANGE, BLAU, VIOLETT, GRUND = "#f5a623", "#5aa0e6", "#b57bee", "#1a1c22"
HIER = Path(__file__).resolve().parent
LOGOS = [HIER.parent / "logo-hell.png", *(p / "homelab/web/logo-hell.png" for p in HIER.parents)]
PINGUINE = [HIER / "pinguin.jpg", HIER.parent / "wuerfel/pinguin.jpg"]
GEMERKT = Path("/var/lib/itlab-anmeldung/zuletzt.json")  # {Benutzer: Oberfläche}, gehört dem Benutzer „greeter“
SPALTE = 400  # Breite der Anmeldespalte links, damit der Pinguin rechts frei bleibt


class GreetdFehler(Exception):
    pass


def senden(s: socket.socket, nachricht: dict):
    daten = json.dumps(nachricht).encode()
    s.sendall(struct.pack("=I", len(daten)) + daten)


def lesen(s: socket.socket) -> dict:
    def genau(n: int) -> bytes:
        puffer = b""
        while len(puffer) < n:
            teil = s.recv(n - len(puffer))
            if not teil:
                raise GreetdFehler("Der Anmeldedienst hat die Verbindung geschlossen.")
            puffer += teil
        return puffer

    return json.loads(genau(struct.unpack("=I", genau(4))[0]))


def anmelden(pfad: str, benutzer: str, kennwort: str, befehl: list[str], umgebung: list[str] | None = None):
    """Der Ablauf des greetd-Protokolls. Wirft GreetdFehler mit einer lesbaren Meldung."""
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(60)
        s.connect(pfad)
        senden(s, {"type": "create_session", "username": benutzer})
        antwort = lesen(s)
        for _ in range(5):
            if antwort["type"] != "auth_message":
                break
            frage = antwort.get("auth_message_type") in ("secret", "visible")
            senden(s, {"type": "post_auth_message_response", **({"response": kennwort} if frage else {})})
            antwort = lesen(s)
        if antwort["type"] == "success":
            senden(s, {"type": "start_session", "cmd": befehl, "env": umgebung or []})
            antwort = lesen(s)
        if antwort["type"] != "success":
            senden(s, {"type": "cancel_session"})
            lesen(s)
            falsch = antwort.get("error_type") == "auth_error"
            raise GreetdFehler("Falsches Kennwort." if falsch else antwort.get("description", "Anmeldung nicht möglich."))


def benutzerliste(passwd: str = "/etc/passwd") -> list[tuple[str, str]]:
    """(Anmeldename, voller Name) aller echten Benutzer."""
    liste = []
    for zeile in Path(passwd).read_text().splitlines():
        t = zeile.split(":")
        if len(t) == 7 and t[2].isdigit() and 1000 <= int(t[2]) < 60000 and not t[6].endswith(("nologin", "false")):
            liste.append((t[0], t[4].split(",")[0] or t[0]))
    return liste


def desktopdatei(datei: Path) -> dict[str, str]:
    """Nur der Abschnitt [Desktop Entry]; spätere Abschnitte haben eigene Exec-Zeilen."""
    werte, drin = {}, False
    for z in datei.read_text(errors="replace").splitlines():
        z = z.strip()
        if z.startswith("["):
            drin = z == "[Desktop Entry]"
        elif drin and "=" in z and not z.startswith("#"):
            schluessel, wert = z.split("=", 1)
            werte.setdefault(schluessel.strip(), wert.strip())
    return werte


def sitzungen(ordner: str = "/usr/share/wayland-sessions", xordner: str = "/usr/share/xsessions") -> list[tuple[str, list[str], list[str]]]:
    """(Name, Befehl, Umgebung) aller installierten Oberflächen, Plasma zuerst. X11 nur, wenn startx da ist."""
    liste = []
    for pfad, art in ((ordner, "wayland"), (xordner, "x11")):
        if art == "x11" and not shutil.which("startx"):
            continue
        for datei in sorted(Path(pfad).glob("*.desktop")):
            try:
                werte = desktopdatei(datei)
                befehl = shlex.split(werte.get("Exec", ""))
            except (OSError, ValueError):
                continue  # eine kaputte Datei darf die Anmeldung nicht verhindern
            if not befehl or "true" in (werte.get("Hidden"), werte.get("NoDisplay")):
                continue
            if not shutil.which(werte.get("TryExec") or befehl[0]):
                continue  # deinstalliert, Eintrag übrig geblieben
            if art == "x11":
                befehl = ["startx", "/usr/bin/env", *befehl]
            desktop = werte.get("DesktopNames", datei.stem).strip(";").replace(";", ":")
            umgebung = [f"XDG_SESSION_TYPE={art}", f"XDG_CURRENT_DESKTOP={desktop}", f"XDG_SESSION_DESKTOP={desktop}"]
            name = werte.get("Name", datei.stem).replace(" (Wayland)", "").replace(" (X11)", "")
            liste.append((name + (" (X11)" if art == "x11" else ""), befehl, umgebung))
    return sorted(liste, key=lambda s: "plasma" not in s[0].lower())


def zuletzt() -> dict[str, str]:
    try:
        d = json.loads(GEMERKT.read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def merken(benutzer: str, oberflaeche: str):
    """Fehler sind egal: Merken ist Beiwerk und darf die Anmeldung nie aufhalten."""
    try:
        neu = GEMERKT.with_suffix(".neu")
        neu.write_text(json.dumps({**zuletzt(), benutzer: oberflaeche}, ensure_ascii=False))
        neu.replace(GEMERKT)
    except OSError:
        pass


def farbe_bei(x: float) -> QColor:
    """Orange → Blau → Violett, x von 0 bis 1."""
    toene = [QColor(ORANGE), QColor(BLAU), QColor(VIOLETT)]
    x = max(0.0, min(1.0, x)) * (len(toene) - 1)
    i = min(int(x), len(toene) - 2)
    a, b, t = toene[i], toene[i + 1], x - i
    return QColor(*(round(u + (v - u) * t) for u, v in zip(a.getRgb()[:3], b.getRgb()[:3])))


class Ring(QWidget):
    """Kreis mit dem Anfangsbuchstaben, darum ein drehender Farbring."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(132, 132)
        self.zeichen, self.winkel = "?", 0.0

    def paintEvent(self, _):
        m = QPainter(self)
        m.setRenderHint(QPainter.RenderHint.Antialiasing)
        verlauf = QConicalGradient(66, 66, self.winkel)
        for stelle, f in ((0, ORANGE), (0.33, BLAU), (0.66, VIOLETT), (1, ORANGE)):
            verlauf.setColorAt(stelle, QColor(f))
        m.setPen(QPen(verlauf, 5))
        m.drawEllipse(QRectF(5, 5, 122, 122))
        m.setPen(Qt.PenStyle.NoPen)
        m.setBrush(QColor(20, 22, 28, 190))
        m.drawEllipse(QRectF(14, 14, 104, 104))
        m.setPen(QColor("#eef0f4"))
        m.setFont(QFont("Noto Sans", 38, QFont.Weight.DemiBold))
        m.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.zeichen)


class Punkte(QWidget):
    """Dieselben sieben Laufpunkte wie beim Booten."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(220, 24)
        self.takt, self.sichtbar = 0, False

    def paintEvent(self, _):
        if not self.sichtbar:
            return
        m = QPainter(self)
        m.setRenderHint(QPainter.RenderHint.Antialiasing)
        m.setPen(Qt.PenStyle.NoPen)
        for i in range(7):
            f = farbe_bei(0.5 + 0.5 * math.sin(self.takt / 16 + i * 0.5))
            f.setAlphaF(0.35 + 0.65 * abs(math.sin(self.takt / 14 - i * 0.45)))
            m.setBrush(f)
            m.drawEllipse(QPointF(14 + i * 32, 12), 7, 7)


class Anmeldung(QWidget):
    fertig = pyqtSignal(str)  # leer = angemeldet, sonst die Fehlermeldung

    def __init__(self, pfad: str | None, benutzer: list, oberflaechen: list):
        super().__init__()
        self.pfad, self.benutzer = pfad, benutzer or [("vorschau", "Vorschau")]
        self.oberflaechen = oberflaechen or [("Plasma", ["/usr/bin/startplasma-wayland"], ["XDG_SESSION_TYPE=wayland"])]
        self.takt, self.laeuft = 0, False
        self.andere: list = []  # dieselbe Anmeldung auf den übrigen Bildschirmen
        self.pinguin = QPixmap(str(next((p for p in PINGUINE if p.is_file()), "")))
        self.hintergrund = QPixmap()
        self.setWindowTitle("Visual Death Anmeldung" + ("" if pfad else " – VORSCHAU"))
        self.setStyleSheet(f"""
            QWidget {{ color: #eef0f4; font-family: "Noto Sans"; font-size: 15px; }}
            QLineEdit, QComboBox {{ background: rgba(20,22,28,0.80); border: 1px solid #565b6b; border-radius: 22px; padding: 0 18px; }}
            QLineEdit {{ height: 44px; font-size: 17px; }} QLineEdit:focus {{ border: 2px solid {BLAU}; }}
            QComboBox {{ height: 34px; border-radius: 17px; min-width: 150px; }}
            QComboBox QAbstractItemView {{ background: #23252d; selection-background-color: {BLAU}; }}
            QPushButton {{ background: rgba(20,22,28,0.80); border: 1px solid #565b6b; border-radius: 17px; height: 34px; padding: 0 18px; }}
            QPushButton:checked {{ border: 2px solid {ORANGE}; color: {ORANGE}; }}
            QPushButton:hover {{ border-color: {ORANGE}; color: {ORANGE}; }}
        """)
        self.uhr = self.zeile(88, "#ffffff", QFont.Weight.Light)
        self.datum = self.zeile(20, "#c3c8d6")
        self.ring = Ring()
        self.name = self.zeile(24, "#ffffff", QFont.Weight.DemiBold)
        self.wer = QComboBox()
        for login, voll in self.benutzer:
            self.wer.addItem(voll, login)
        self.wer.setVisible(len(self.benutzer) > 1)
        self.wer.currentIndexChanged.connect(self.benutzer_gewaehlt)
        self.kennwort = QLineEdit(placeholderText="Kennwort", echoMode=QLineEdit.EchoMode.Password)
        self.kennwort.setFixedWidth(320)
        self.kennwort.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.kennwort.returnPressed.connect(self.los)
        self.punkte = Punkte()
        self.meldung = self.zeile(15, ORANGE)
        self.oberflaeche = QComboBox()
        for n, *_ in self.oberflaechen:
            self.oberflaeche.addItem(n)
        # Bis sechs Oberflächen als Knöpfe unter dem Kennwort, darüber als Liste
        self.wahl = QWidget()
        gitter = QGridLayout(self.wahl)
        gitter.setContentsMargins(0, 0, 0, 0)
        gitter.setSpacing(8)
        self.knoepfe = QButtonGroup(self)
        alsknoepfe = 1 < len(self.oberflaechen) <= 6
        if alsknoepfe:
            breit = max(len(n) for n, *_ in self.oberflaechen) > 20
            for i, (n, *_) in enumerate(self.oberflaechen):
                k = QPushButton(n, checkable=True)
                k.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # Klick lässt den Schreibzeiger im Kennwortfeld
                self.knoepfe.addButton(k, i)
                gitter.addWidget(k, i if breit else i // 2, 0 if breit else i % 2)
            self.knoepfe.idClicked.connect(self.oberflaeche.setCurrentIndex)
        elif len(self.oberflaechen) > 6:
            gitter.addWidget(self.oberflaeche)
        self.oberflaeche.setVisible(len(self.oberflaechen) > 6)
        self.oberflaeche.currentIndexChanged.connect(self.oberflaeche_gewaehlt)
        marke = QLabel(alignment=Qt.AlignmentFlag.AlignHCenter)
        logo = next((p for p in LOGOS if p.is_file()), None)
        if logo:
            marke.setPixmap(QPixmap(str(logo)).scaledToWidth(240, Qt.TransformationMode.SmoothTransformation))
        schrift = self.zeile(20, ORANGE, QFont.Weight.Bold)
        schrift.setText("Visual Death OS")

        spalte = QWidget()
        spalte.setFixedWidth(SPALTE)
        mitte = QVBoxLayout(spalte)
        mitte.setSpacing(10)
        for w in (self.uhr, self.datum):
            mitte.addWidget(w)
        mitte.addStretch(1)
        for w in (self.ring, self.name, self.wer, self.kennwort, self.wahl, self.punkte, self.meldung):
            mitte.addWidget(w, alignment=Qt.AlignmentFlag.AlignHCenter)
        mitte.addStretch(2)
        mitte.addWidget(marke)
        mitte.addWidget(schrift)

        knoepfe = QHBoxLayout()
        knoepfe.addStretch()
        for titel, befehl in (("⟳ Neustart", "reboot"), ("⏻ Ausschalten", "poweroff")):
            k = QPushButton(titel)
            k.clicked.connect(lambda _, b=befehl: self.pfad and subprocess.Popen(["systemctl", b]))
            knoepfe.addWidget(k)
        rechts = QVBoxLayout()
        rechts.addStretch()
        rechts.addLayout(knoepfe)

        alles = QHBoxLayout(self)
        alles.setContentsMargins(40, 40, 40, 32)
        alles.addWidget(spalte)
        alles.addLayout(rechts, 1)

        self.fertig.connect(self.ergebnis)
        self.benutzer_gewaehlt()
        self.uhr_stellen()
        t = QTimer(self)
        t.timeout.connect(self.bewegen)
        t.start(30)
        self.kennwort.setFocus()

    def zeile(self, groesse: int, farbe: str, dicke=QFont.Weight.Normal) -> QLabel:
        l = QLabel(alignment=Qt.AlignmentFlag.AlignHCenter)
        l.setStyleSheet(f"color: {farbe}; font-size: {groesse}px; font-weight: {int(dicke.value)};")
        return l

    def benutzer_gewaehlt(self):
        voll = self.wer.currentText()
        self.name.setText(voll)
        self.ring.zeichen = voll[:1].upper()
        self.meldung.setText("")
        i = self.oberflaeche.findText(zuletzt().get(self.wer.currentData(), ""))
        self.oberflaeche.setCurrentIndex(max(0, i))
        self.oberflaeche_gewaehlt(max(0, i))

    def oberflaeche_gewaehlt(self, i: int):
        if k := self.knoepfe.button(i):
            k.setChecked(True)

    def uhr_stellen(self):
        jetzt = time.localtime()
        tage = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
        monate = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")
        self.uhr.setText(time.strftime("%H:%M", jetzt))
        self.datum.setText(f"{tage[jetzt.tm_wday]}, {jetzt.tm_mday}. {monate[jetzt.tm_mon - 1]} {jetzt.tm_year}")

    def bewegen(self):
        self.takt += 1
        if self.takt % 30 == 0:
            self.uhr_stellen()
        self.ring.winkel = (self.takt * (7 if self.laeuft else 1.2)) % 360
        self.punkte.takt = self.takt
        self.ring.update()
        self.punkte.update()

    def paintEvent(self, _):
        m = QPainter(self)
        m.fillRect(self.rect(), QColor(GRUND))
        if not self.pinguin.isNull():
            if self.hintergrund.isNull() or self.hintergrund.width() < self.width() or self.hintergrund.height() < self.height():
                self.hintergrund = self.pinguin.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                       Qt.TransformationMode.SmoothTransformation)
            # rechtsbündig, damit der Pinguin auch bei schmaleren Bildschirmen ganz zu sehen ist
            m.drawPixmap(self.width() - self.hintergrund.width(), (self.height() - self.hintergrund.height()) // 2, self.hintergrund)
        schatten = QLinearGradient(0, 0, SPALTE * 1.7, 0)
        for stelle, deckung in ((0, 238), (0.55, 215), (1, 0)):
            schatten.setColorAt(stelle, QColor(20, 22, 28, deckung))
        m.fillRect(self.rect(), schatten)

    def los(self):
        if self.laeuft or not self.kennwort.text():
            return
        self.laeuft = self.punkte.sichtbar = True
        self.meldung.setText("")
        kennwort = self.kennwort.text()
        self.kennwort.clear()
        for a in self.andere:
            a.kennwort.clear()
            a.meldung.setText("")
            a.laeuft = a.punkte.sichtbar = True
        login = self.wer.currentData()
        gewaehlt, befehl, umgebung = self.oberflaechen[self.oberflaeche.currentIndex()]
        if not self.pfad:
            QTimer.singleShot(2500, lambda: self.fertig.emit("Nur Vorschau – es wird nichts angemeldet."))
            return

        def arbeit():
            try:
                anmelden(self.pfad, login, kennwort, befehl, umgebung)
                merken(login, gewaehlt)
                self.fertig.emit("")
            except (GreetdFehler, OSError, ValueError, KeyError) as f:
                self.fertig.emit(str(f))

        threading.Thread(target=arbeit, daemon=True).start()

    def ergebnis(self, fehler: str):
        for a in self.andere:
            a.laeuft = a.punkte.sichtbar = False
            a.meldung.setText(fehler)
        if not fehler:
            if merker := os.environ.get("ITLAB_ANGEMELDET"):
                Path(merker).touch()  # cage kann beim Beenden abstürzen; daran erkennt das Startskript den Erfolg
            QApplication.quit()  # greetd startet die Sitzung, sobald der Anmeldebildschirm beendet ist
            return
        self.laeuft = self.punkte.sichtbar = False
        self.meldung.setText(fehler)
        self.kennwort.setFocus()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape and not self.pfad:
            self.close()


class Buehne(QWidget):
    """Ein Fenster über alle Bildschirme (cage -m extend), auf jedem dieselbe Anmeldung; die Eingabe läuft mit."""

    def __init__(self, bauen, rechtecke: list):
        super().__init__()
        self.setWindowTitle("Visual Death Anmeldung")
        self.anmeldungen = [bauen() for _ in rechtecke]
        for a, r in zip(self.anmeldungen, rechtecke):
            a.setParent(self)
            a.setGeometry(r)
            a.andere = [b for b in self.anmeldungen if b is not a]
            a.kennwort.textEdited.connect(lambda text, von=a: [b.kennwort.setText(text) for b in von.andere])
            a.wer.currentIndexChanged.connect(lambda i, von=a: [b.wer.setCurrentIndex(i) for b in von.andere])
            a.oberflaeche.currentIndexChanged.connect(lambda i, von=a: [b.oberflaeche.setCurrentIndex(i) for b in von.andere])


def main():
    app = QApplication(sys.argv[:1])
    pfad = os.environ.get("GREETD_SOCK")
    bauen = lambda: Anmeldung(pfad, benutzerliste(), sitzungen())
    schirme = [s.geometry() for s in app.screens()]
    if len(sys.argv) == 1 and len(schirme) > 1:
        gesamt = schirme[0]
        for r in schirme[1:]:
            gesamt = gesamt.united(r)
        fenster = Buehne(bauen, [r.translated(-gesamt.topLeft()) for r in schirme])
        fenster.setGeometry(gesamt)
        fenster.show()  # nicht showFullScreen: das gälte nur für einen Bildschirm
        fenster.anmeldungen[0].kennwort.setFocus()
        sys.exit(app.exec())
    fenster = bauen()
    if len(sys.argv) > 1:  # Bildschirmfoto für die Kontrolle
        fenster.resize(1920, 1080)
        fenster.kennwort.setText("••••••")
        QTimer.singleShot(300, lambda: (fenster.grab().save(sys.argv[1]), app.quit()))
        fenster.show()
    else:
        fenster.showFullScreen()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
