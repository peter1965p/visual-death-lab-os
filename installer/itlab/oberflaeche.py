#!/usr/bin/env python3
"""Der grafische Installer. Läuft als normaler Benutzer; nur der Motor bekommt Administratorrechte."""
import json
import re
import subprocess
import sys
from pathlib import Path

from PyQt6.QtCore import QProcess, Qt, QTimer
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QLabel,
                             QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QProgressBar, QPushButton,
                             QScrollArea, QStackedWidget, QVBoxLayout, QWidget)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from itlab import geraete, katalog, motor  # noqa: E402
from itlab.karte import Geraetekarte  # noqa: E402
from itlab.seite_system import SystemSeite  # noqa: E402

BILDER = Path("/usr/share/itlab")


class Vollbild(QWidget):
    """Bild füllt die ganze Fläche (Seitenverhältnis bleibt, Überstand wird mittig abgeschnitten)."""

    def __init__(self, pfad: Path):
        super().__init__()
        self.bild = QPixmap(str(pfad))
        self.setMinimumSize(200, 120)

    def paintEvent(self, _):
        if self.bild.isNull():
            return
        maler = QPainter(self)
        maler.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        skaliert = self.bild.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                    Qt.TransformationMode.SmoothTransformation)
        maler.drawPixmap((self.width() - skaliert.width()) // 2, (self.height() - skaliert.height()) // 2, skaliert)
SCHRITTE = ["Willkommen", "Region", "System", "Festplatte", "Benutzer", "Überblick", "Installation"]
WILLKOMMEN, REGION, SYSTEM, PLATTE, BENUTZER, UEBERBLICK, INSTALLATION = range(7)
LOGO_BLAU, GRUEN, ZIELGERADE = "#5aa0e6", "#3ecf8e", 90   # Balken: Blau wie das Logo, auf den letzten Metern Grün
SPRACHEN = {"Deutsch": "de_DE", "English": "en_US"}
TASTATUREN = {"Deutsch": "de", "Schweiz": "ch", "USA": "us", "Großbritannien": "gb"}
ZEITZONEN = ["Europe/Berlin", "Europe/Vienna", "Europe/Zurich", "Europe/London", "America/New_York", "UTC"]

QSS = """
QWidget { background: #1a1c22; color: #e7e8ec; font-size: 14px; }
#seite, #seite QWidget { background: #1c1e24; }
#seite { border-right: 1px solid #383b47; }
#seite #prog, #seite #prog QWidget { background: #252833; }
#seite #prog { border: 1px solid #383b47; border-radius: 12px; }
#schritt { padding: 9px 14px; border-radius: 8px; }
#schritt[an="true"] { background: #2c303b; color: #f5a623; }
#titel { font-size: 24px; font-weight: 700; }
#dim { color: #9a9eab; }
#karte { background: #252833; border: 1px solid #383b47; border-radius: 12px; }
#karte QWidget { background: #252833; }
#warn { background: #3f2a12; color: #f5a623; border-radius: 8px; padding: 10px; }
QLineEdit, QComboBox, QListWidget { background: #1d1f26; border: 1px solid #383b47; border-radius: 8px; padding: 7px; }
QLineEdit:focus, QComboBox:focus { border-color: #f5a623; }
QListWidget::item { padding: 10px; } QListWidget::item:selected { background: #2c303b; color: #f5a623; }
QListWidget::indicator { width: 17px; height: 17px; border: 1px solid #5aa0e6; border-radius: 4px; background: #1d1f26; }
QListWidget::indicator:checked { background: #f5a623; border-color: #f5a623; image: url(HAKEN); }
QPushButton { background: transparent; border: 1px solid #383b47; border-radius: 8px; padding: 9px 18px; }
QPushButton:hover { background: #2c303b; }
QPushButton:disabled { color: #6b7080; border-color: #383b47; }
#haupt { border-color: #f5a623; color: #f5a623; font-weight: 700; }
#zweit { border-color: #5aa0e6; color: #5aa0e6; }
QCheckBox { spacing: 12px; } QCheckBox::indicator { width: 44px; height: 24px; border: 0; image: url(SCHALTER_AUS); }
QCheckBox::indicator:checked { image: url(SCHALTER_AN); }
QProgressBar { background: #1d1f26; border: 1px solid #383b47; border-radius: 10px; height: 22px; text-align: center; }
QProgressBar::chunk { background: #5aa0e6; border-radius: 9px; }
#klein { background: #1d1f26; border: 0; border-radius: 4px; height: 8px; min-height: 8px; max-height: 8px; }
#klein::chunk { background: #5aa0e6; border-radius: 4px; }
QScrollArea { border: 0; }
"""
for _k, _f in (("HAKEN", "haken.png"), ("SCHALTER_AUS", "schalter-aus.png"), ("SCHALTER_AN", "schalter-an.png")):
    QSS = QSS.replace(_k, (Path(__file__).resolve().parent / _f).as_posix())


def label(text, name="", umbruch=True):
    w = QLabel(text, objectName=name)
    w.setWordWrap(umbruch)
    return w


def programmkopf(icon: str, titel: str, unter: str) -> QFrame:
    """Karte oben in der Seitenleiste: Symbol der App, Name und eine Zeile darunter."""
    k = QFrame(objectName="prog")
    z = QHBoxLayout(k)
    z.setContentsMargins(10, 8, 10, 8)
    z.setSpacing(10)
    bild = QLabel()
    pm = QPixmap(str(BILDER / icon))
    if not pm.isNull():
        bild.setPixmap(pm.scaled(40, 40, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
    bild.setFixedSize(40, 40)
    text = QVBoxLayout()
    text.setSpacing(0)
    t = QLabel(titel)
    t.setStyleSheet("font-weight: 700; font-size: 13px;")
    t.setWordWrap(True)
    text.addWidget(t)
    u = QLabel(unter, objectName="dim")
    u.setStyleSheet("font-size: 11px;")
    u.setWordWrap(True)
    text.addWidget(u)
    z.addWidget(bild)
    z.addLayout(text, 1)
    return k


def fusslogo(breite: int = 150) -> QLabel:
    """Päffgen-Logo, unten in der Seitenleiste."""
    logo = QLabel()
    bild = QPixmap(str(BILDER / "logo-hell.png"))
    if bild.isNull():
        logo.setText("Päffgen IT")
    else:
        logo.setPixmap(bild.scaledToWidth(breite, Qt.TransformationMode.SmoothTransformation))
    return logo


def startmedium() -> set[str]:
    """Platten, von denen das Live-System gestartet wurde (Ventoy-Stick, Brennstick): nie als Ziel anbieten."""
    r = subprocess.run(["lsblk", "-J", "-o", "PATH,LABEL,TYPE,PKNAME"], capture_output=True, text=True)
    weg = set()
    marken = ("VTOYEFI", "VENTOY", "ARCH_", "ITLAB_")  # ISO-Label ITLAB_JJJJMM; die Boot-Partition einer Installation heißt ITLABBOOT

    def durchsuchen(knoten: list[dict]):
        for x in knoten:
            if str(x.get("label") or "").upper().startswith(marken):
                # Partition → ihre Platte; lsblk liefert je nach Version Baum oder flache Liste, beides abdecken
                eltern = x.get("pkname")
                weg.add("/dev/" + eltern if eltern else x["path"])
            durchsuchen(x.get("children", []))

    try:
        durchsuchen(json.loads(r.stdout or '{"blockdevices": []}')["blockdevices"])
    except ValueError:
        pass
    try:  # klassisch gebrannt: archiso hängt den Startdatenträger unter /run/archiso/bootmnt ein
        quelle = subprocess.run(["findmnt", "-n", "-o", "SOURCE", "/run/archiso/bootmnt"], capture_output=True, text=True).stdout.strip()
        if quelle:
            eltern = subprocess.run(["lsblk", "-n", "-o", "PKNAME", quelle], capture_output=True, text=True).stdout.strip()
            if eltern:
                weg.add("/dev/" + eltern.splitlines()[0])
    except OSError:
        pass
    return weg


def platten() -> list[dict]:
    r = subprocess.run(["lsblk", "-J", "-b", "-d", "-o", "PATH,SIZE,TYPE,RO,MODEL"], capture_output=True, text=True)
    alle = json.loads(r.stdout or '{"blockdevices": []}')["blockdevices"]
    frei, weg = [], startmedium()
    for d in alle:
        if d["path"] in weg:
            continue
        if d["type"] == "disk" and not d["ro"] and int(d["size"]) >= motor.MIN_BYTES:
            m = subprocess.run(["lsblk", "-n", "-o", "MOUNTPOINTS", d["path"]], capture_output=True, text=True).stdout
            if not m.strip():
                frei.append(d)
    return frei


def online() -> bool:
    return subprocess.run(["curl", "-sfI", "-m", "6", "https://geo.mirror.pkgbuild.com/"], capture_output=True).returncode == 0


class Installer(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Visual Death OS installieren")
        self.setStyleSheet(QSS)
        self.resize(1080, 720)
        self.prozess, self.puffer, self.laeuft, self.fehlertext = None, "", False, ""

        seite = QFrame(objectName="seite")
        seite.setFixedWidth(240)
        s = QVBoxLayout(seite)
        s.addWidget(programmkopf("installer.png", "Visual Death OS installieren", "Installation"))
        s.addWidget(label("INSTALLATION", "dim"))
        self.schritte = [label(n, "schritt") for n in SCHRITTE]
        for w in self.schritte:
            s.addWidget(w)
        s.addStretch()
        s.addWidget(label("Visual Death OS 0.2", "dim"))
        s.addWidget(fusslogo())

        rechts = QVBoxLayout()
        rechts.setContentsMargins(28, 22, 28, 18)
        self.titel = label("", "titel")
        self.hilfe = label("", "dim")
        rechts.addWidget(self.titel)
        rechts.addWidget(self.hilfe)
        self.seiten = QStackedWidget()
        rechts.addWidget(self.seiten, 1)
        self.meldung = label("", "warn")
        self.meldung.hide()
        rechts.addWidget(self.meldung)
        zeile = QHBoxLayout()
        self.k_zurueck = QPushButton("Zurück")
        self.k_weiter = QPushButton("Weiter", objectName="haupt")
        self.k_zurueck.clicked.connect(lambda: self.gehe(self.naechste(self.seiten.currentIndex(), -1)))
        self.k_weiter.clicked.connect(self.weiter)
        zeile.addWidget(self.k_zurueck)
        zeile.addStretch()
        zeile.addWidget(self.k_weiter)
        rechts.addLayout(zeile)
        alles = QHBoxLayout(self)
        alles.setContentsMargins(0, 0, 0, 0)
        alles.addWidget(seite)
        alles.addLayout(rechts, 1)

        for bauen in (self.s_willkommen, self.s_region, self.s_system, self.s_platte, self.s_benutzer,
                      self.s_ueberblick, self.s_installation):
            self.seiten.addWidget(bauen())
        self.gehe(0)
        QTimer.singleShot(1200, self.system.suchen)

    def _blatt(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 18, 0, 0)
        lay.setSpacing(12)
        return w, lay

    # ---- Seiten
    def s_willkommen(self):
        w, lay = self._blatt()
        lay.addWidget(label("Visual Death OS wird in wenigen Schritten installiert: Grundsystem und deine Software in einem Durchgang.\n\n"
                            "Dafür braucht der Rechner eine Internetverbindung. WLAN richtest du unten rechts in der Leiste ein."))
        self.netz = label("Internet wird geprüft …", "dim")
        lay.addWidget(self.netz)
        k = QPushButton("Verbindung erneut prüfen", objectName="zweit")
        k.clicked.connect(self.netz_pruefen)
        lay.addWidget(k, alignment=Qt.AlignmentFlag.AlignLeft)
        lay.addStretch()
        self.hat_netz = False
        QTimer.singleShot(400, self.netz_pruefen)
        return w

    def netz_pruefen(self):
        self.hat_netz = online()
        self.netz.setText("✅ Internet ist da." if self.hat_netz else "⚠ Keine Verbindung. Bitte Kabel oder WLAN prüfen.")

    def s_region(self):
        w, lay = self._blatt()
        f = QFormLayout()
        self.sprache, self.tastatur, self.zeitzone = QComboBox(), QComboBox(), QComboBox()
        self.sprache.addItems(SPRACHEN)
        self.tastatur.addItems(TASTATUREN)
        self.zeitzone.addItems(ZEITZONEN)
        f.addRow("Sprache", self.sprache)
        f.addRow("Tastatur", self.tastatur)
        f.addRow("Zeitzone", self.zeitzone)
        lay.addLayout(f)
        lay.addStretch()
        return w

    def s_system(self):
        self.system = SystemSeite()
        self.system.systeme_da.connect(lambda l: self.karte.setze_systeme(l))
        self.system.geaendert.connect(self.sicherung_anzeigen)
        return self.system

    def s_platte(self):
        w, lay = self._blatt()
        self.karte = Geraetekarte()
        self.karte.gewaehlt.connect(lambda *_: self.sicher.setChecked(False))
        rolle = QScrollArea()
        rolle.setWidgetResizable(True)
        rolle.setWidget(self.karte)
        lay.addWidget(rolle, 1)
        k = QPushButton("Neu suchen", objectName="zweit")
        k.clicked.connect(self.platten_laden)
        lay.addWidget(k, alignment=Qt.AlignmentFlag.AlignLeft)
        lay.addWidget(label("Die gewählte Festplatte wird vollständig gelöscht. Alle Daten und andere Betriebssysteme darauf "
                            "sind danach weg.", "warn"))
        self.sicher = QCheckBox("Ja, diese Festplatte darf gelöscht werden.")
        lay.addWidget(self.sicher)
        self.sich_rahmen = QFrame(objectName="karte")
        sv = QVBoxLayout(self.sich_rahmen)
        sv.addWidget(label("Das alte System liegt auf dieser Platte. Seine Daten werden vor dem Löschen auf einen anderen Datenträger "
                           "gesichert und geprüft. Wohin?"))
        self.sich_ort = QComboBox()
        sv.addWidget(self.sich_ort)
        self.sich_rahmen.hide()
        lay.addWidget(self.sich_rahmen)
        self.karte.gewaehlt.connect(lambda *_: self.sicherung_anzeigen())
        return w

    def sicherung_anzeigen(self):
        noetig = self.system.modus() == "uebernahme" and bool(self.platte()) and self.platte() == self.system.quelle_platte()
        self.sich_rahmen.setVisible(noetig)
        if noetig and not self.sich_ort.count():
            r = subprocess.run(["lsblk", "-J", "-b", "-o", "PATH,FSTYPE,SIZE,LABEL,PKNAME,TYPE"], capture_output=True, text=True)
            try:
                alle = json.loads(r.stdout)["blockdevices"]
            except ValueError:
                alle = []

            def gehe(e, platte=""):
                if e.get("type") == "part" and (e.get("fstype") or "") in ("exfat", "ext4", "btrfs", "xfs", "ntfs"):
                    self.sich_ort.addItem(f"{e.get('label') or e['path']}  ({e['fstype']}, {int(e['size']) / 1e9:.0f} GB)  {e['path']}", e["path"])
                for k in e.get("children") or []:
                    gehe(k, platte or e["path"])
            for e in alle:
                gehe(e)

    def sicherungsort(self) -> str:
        return (self.sich_ort.currentData() or "") if self.sich_rahmen.isVisible() else ""

    def platten_laden(self):
        self.sicher.setChecked(False)
        self.karte.laden(geraete.alles(startmedium()))

    def platte(self):
        return self.karte.auswahl or None

    def s_benutzer(self):
        w, lay = self._blatt()
        f = QFormLayout()
        self.name, self.benutzer, self.rechner = QLineEdit(), QLineEdit(), QLineEdit("itlab")
        self.pw1 = QLineEdit(echoMode=QLineEdit.EchoMode.Password)
        self.pw2 = QLineEdit(echoMode=QLineEdit.EchoMode.Password)
        self.name.textEdited.connect(lambda t: self.benutzer.setText(
            re.sub(r"[^a-z0-9_-]", "", t.split(" ")[0].lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue"))))
        f.addRow("Dein Name", self.name)
        f.addRow("Anmeldename", self.benutzer)
        f.addRow("Name des Rechners", self.rechner)
        f.addRow("Kennwort", self.pw1)
        self.pw_hinweis = label("", "dim")
        self.pw1.textChanged.connect(lambda t: self.pw_hinweis.setText(
            "Kurzes Kennwort: erlaubt, aber leicht zu erraten." if 0 < len(t) < 8 else ""))
        f.addRow("", self.pw_hinweis)
        f.addRow("Kennwort wiederholen", self.pw2)
        lay.addLayout(f)
        lay.addStretch()
        return w

    def s_ueberblick(self):
        w, lay = self._blatt()
        self.ueberblick = label("")
        self.ueberblick.setTextFormat(Qt.TextFormat.PlainText)
        karte = QFrame(objectName="karte")
        QVBoxLayout(karte).addWidget(self.ueberblick)
        lay.addWidget(karte)
        lay.addStretch()
        return w

    def s_installation(self):
        w, lay = self._blatt()
        lay.addWidget(Vollbild(BILDER / "wuerfel" / "pinguin.jpg"), 1)   # der Programmer-Pinguin füllt die Fläche
        unten = QHBoxLayout()
        unten.setSpacing(12)
        self.k_neustart = QPushButton("Jetzt neu starten", objectName="haupt")
        self.k_neustart.clicked.connect(lambda: subprocess.Popen(["systemctl", "reboot"]))
        self.k_neustart.hide()
        self.schritt_text = label("", umbruch=False)
        self.schritt_text.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.balken = QProgressBar(objectName="klein")    # klein und dünn: etwa 5 cm breit, unten rechts
        self.balken.setTextVisible(False)
        self.balken.setFixedSize(190, 8)
        unten.addStretch()
        unten.addWidget(self.k_neustart)
        unten.addWidget(self.schritt_text)
        unten.addWidget(self.balken, alignment=Qt.AlignmentFlag.AlignVCenter)
        lay.addLayout(unten)
        return w

    # ---- Ablauf
    def angaben(self) -> dict:
        return {"sprache": SPRACHEN[self.sprache.currentText()], "tastatur": TASTATUREN[self.tastatur.currentText()],
                "zeitzone": self.zeitzone.currentText(), "platte": self.platte(), "name": self.name.text().strip(),
                "benutzer": self.benutzer.text(), "rechner": self.rechner.text(), "kennwort": self.pw1.text(),
                "bereiche": list(katalog.BEREICHE), "programme": list(katalog.FEST),
                **self.uebernahme_angaben()}

    def uebernahme_angaben(self) -> dict:
        plan = self.system.plan()
        if plan:
            plan["uebernahme"]["sicherung"] = self.sicherungsort()
        return plan

    def hindernis(self, nr: int) -> str:
        umbau = self.system.modus() in ("umbau", "reparatur")
        if nr == WILLKOMMEN and not self.hat_netz:
            return "Ohne Internet geht es nicht weiter."
        if nr == SYSTEM:
            return self.system.hindernis()
        if nr == PLATTE and not umbau:
            if not (self.platte() and self.sicher.isChecked()):
                return "Bitte eine Festplatte wählen und das Löschen bestätigen."
            if self.sich_rahmen.isVisible() and not self.sicherungsort():
                return "Bitte einen Sicherungsort für die Daten des alten Systems wählen."
        if nr == BENUTZER and not umbau:
            if self.pw1.text() != self.pw2.text():
                return "Die Kennwörter sind verschieden."
            try:
                motor.pruefen({**self.angaben(), "platte": self.platte() or "/dev/sda"})
            except motor.Abbruch as f:
                return str(f)
        return ""

    def naechste(self, nr: int, richtung: int) -> int:
        """Beim Umbau entfallen Festplatte und Benutzer: nichts wird gelöscht, die Benutzer sind schon da."""
        ziel = nr + richtung
        while self.system.modus() in ("umbau", "reparatur") and ziel in (PLATTE, BENUTZER):
            ziel += richtung
        return ziel

    def gehe(self, nr: int):
        self.meldung.hide()
        self.seiten.setCurrentIndex(nr)
        for i, w in enumerate(self.schritte):
            w.setProperty("an", "true" if i == nr else "false")
            w.style().unpolish(w)
            w.style().polish(w)
        titel = ["Willkommen bei Visual Death OS", "Sprache und Region", "Was ist schon auf dem Rechner?",
                 "Wohin soll Visual Death OS?", "Wer bist du?", "Stimmt alles?",
                 "Visual Death OS wird installiert"]
        hilfen = ["Grafisch von Anfang bis Ende.", "Gilt für das installierte System.",
                  "Wird nur gelesen. Daten und Programme eines Linux-Systems kannst du mitnehmen.",
                  "Nur ganze Festplatten, Dateisystem Btrfs.", "Mit diesem Konto meldest du dich an.",
                  "Ab „Installieren“ wird gelöscht." if self.system.modus() not in ("umbau", "reparatur") else "Bei Umbau und Reparatur wird nichts gelöscht.",
                  "Bitte den Rechner nicht ausschalten."]
        self.titel.setText(titel[nr])
        self.hilfe.setText(hilfen[nr])
        self.k_zurueck.setVisible(0 < nr < INSTALLATION)
        self.k_weiter.setVisible(nr < INSTALLATION)
        umbau = self.system.modus() in ("umbau", "reparatur")
        self.k_weiter.setText(("Reparieren" if self.system.modus() == "reparatur" else "Umbauen" if umbau else "Installieren") if nr == UEBERBLICK else "Weiter")
        if nr == PLATTE:
            if self.platte() is None:
                self.platten_laden()
            self.sicherung_anzeigen()
        if nr == UEBERBLICK:
            a = self.angaben()
            eigene = ["Visual Death SysUpdate", "HomeNet"] + [katalog.FEST[p][0] for p in katalog.FEST]
            zeilen = []
            if umbau:
                zeilen.append(f"System:  {self.system.zusammenfassung()}")
            else:
                zeilen.append(f"Festplatte:  {a['platte']}  – wird vollständig gelöscht")
            zeilen += [f"Sprache:  {self.sprache.currentText()}, Tastatur {self.tastatur.currentText()}, {a['zeitzone']}"]
            if not umbau:
                zeilen.append(f"Benutzer:  {a['benutzer']}  auf  {a['rechner']}")
            zeilen.append(f"Programme:  {', '.join(eigene)}")
            if a.get("modus") == "uebernahme":
                zeilen.append(self.system.zusammenfassung())
                if a["uebernahme"]["sicherung"]:
                    zeilen.append(f"Sicherung vorher auf:  {a['uebernahme']['sicherung']}  (wird geprüft, erst dann gelöscht)")
            self.ueberblick.setText("\n".join(zeilen))

    def weiter(self):
        nr = self.seiten.currentIndex()
        fehler = self.hindernis(nr)
        if fehler:
            self.meldung.setText(fehler)
            self.meldung.show()
            return
        if nr == UEBERBLICK:
            umbau = self.system.modus() in ("umbau", "reparatur")
            if self.system.modus() == "reparatur":
                frage = QMessageBox(QMessageBox.Icon.Question, "Letzte Frage",
                                    "Die unvollständige Installation jetzt reparieren? Es wird nichts gelöscht.", parent=self)
                ja = frage.addButton("Reparieren", QMessageBox.ButtonRole.AcceptRole)
            elif umbau:
                frage = QMessageBox(QMessageBox.Icon.Question, "Letzte Frage",
                                    "Das vorhandene System jetzt auf Visual Death OS umbauen? Es wird nichts gelöscht.", parent=self)
                ja = frage.addButton("Umbauen", QMessageBox.ButtonRole.AcceptRole)
            else:
                frage = QMessageBox(QMessageBox.Icon.Warning, "Letzte Frage",
                                    f"{self.platte()} jetzt löschen und Visual Death OS installieren?", parent=self)
                ja = frage.addButton("Löschen und installieren", QMessageBox.ButtonRole.AcceptRole)
            frage.addButton("Abbrechen", QMessageBox.ButtonRole.RejectRole)
            frage.exec()
            if frage.clickedButton() is not ja:
                return
            self.gehe(INSTALLATION)
            self.starten()
        else:
            self.gehe(self.naechste(nr, 1))

    def starten(self):
        subprocess.run(["sudo", "-n", "/usr/bin/python3", str(Path(__file__).with_name("uebernahme.py")), "weg"], capture_output=True)
        self.laeuft = True
        self.prozess = QProcess(self)
        self.prozess.readyReadStandardOutput.connect(self.lesen)
        self.prozess.finished.connect(self.beendet)
        self.prozess.start("sudo", ["-n", "systemd-inhibit", "--what=sleep:idle:shutdown", "--who=Visual Death Installer",
                                    "--why=Installation läuft", "/usr/bin/python3", str(Path(__file__).with_name("motor.py"))])
        self.prozess.write(json.dumps(self.angaben()).encode())
        self.prozess.closeWriteChannel()
        self.pw1.clear()
        self.pw2.clear()

    def balken_setzen(self, wert: int):
        self.balken.setValue(wert)
        farbe = GRUEN if wert >= ZIELGERADE else LOGO_BLAU
        self.balken.setStyleSheet(f"#klein::chunk {{ background: {farbe}; border-radius: 4px; }}")

    def lesen(self):
        self.puffer += bytes(self.prozess.readAllStandardOutput()).decode(errors="replace")
        *zeilen, self.puffer = self.puffer.split("\n")
        for z in zeilen:
            if z.startswith("@ "):
                _, wert, text = z.split(" ", 2)
                self.balken_setzen(int(wert))
                self.schritt_text.setText(text)
            elif z.startswith("! "):
                self.fehlertext = z[2:]

    def beendet(self, code, _):
        self.lesen()
        self.laeuft = False
        if code == 0:
            self.titel.setText("Fertig! 🐧")
            self.hilfe.setText("USB-Stick oder DVD entfernen und neu starten.")
            self.k_neustart.show()
        else:
            self.titel.setText("Das hat nicht geklappt")
            self.hilfe.setText("Protokoll: /var/log/itlab-install.log (mit Kate öffnen). Notkonsole: Strg+F10.")
            self.schritt_text.setText(self.fehlertext or "Unbekannter Fehler.")

    def closeEvent(self, ereignis):
        if self.laeuft:
            ereignis.ignore()
        else:
            ereignis.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Visual Death OS Installer")
    app.setDesktopFileName("itlab-installer")
    app.setStyle("Fusion")
    app.setWindowIcon(QIcon(str(BILDER / "installer.png")))
    f = Installer()
    f.showMaximized()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
