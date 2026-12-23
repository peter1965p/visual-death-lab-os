#!/usr/bin/env python3
"""Umzugsassistent: Daten aus Windows sichern (im Live-System) und im neuen System zurücklegen."""
import shutil
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER), str(HIER.parent / "installer")]

from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal  # noqa: E402
from PyQt6.QtGui import QIcon, QPixmap  # noqa: E402
from PyQt6.QtWidgets import (QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,  # noqa: E402
                             QProgressBar, QPushButton, QStackedWidget, QVBoxLayout, QWidget)

import kern  # noqa: E402

try:  # derselbe Look wie der Installer
    from itlab.oberflaeche import QSS
except ImportError:
    from stil import QSS

BILDER = Path("/usr/share/itlab")
ERLEDIGT = Path.home() / ".config" / "itlab-umzug-erledigt"


def gb(b: int) -> str:
    return f"{b / 1e9:.1f} GB".replace(".", ",") if b >= 1e9 else f"{max(1, round(b / 1e6))} MB"


class Arbeit(QThread):
    stand = pyqtSignal(int, str)
    fertig = pyqtSignal(object)
    fehler = pyqtSignal(str)

    def __init__(self, tun):
        super().__init__()
        self.tun = tun

    def run(self):
        try:
            self.fertig.emit(self.tun(lambda p, t: self.stand.emit(p, t)))
        except Exception as e:  # noqa: BLE001 – alles landet sichtbar im Fenster
            self.fehler.emit(str(e))


def anzahl(n: int) -> str:
    return "1 Datei" if n == 1 else f"{n} Dateien"


def label(text, name=""):
    w = QLabel(text, objectName=name)
    w.setWordWrap(True)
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


class Umzug(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Visual Death Lab OS – Umzug von Windows")
        self.setStyleSheet(QSS)
        self.resize(1040, 700)
        self.arbeit, self.wurzel, self.ziel, self.paket = None, None, None, None

        seite = QFrame(objectName="seite")
        seite.setFixedWidth(240)
        s = QVBoxLayout(seite)
        s.addWidget(programmkopf("umzug.png", "Visual Death Umzug", "Daten aus Windows mitnehmen"))
        s.addWidget(label("UMZUG", "dim"))
        self.k_sichern = QPushButton("1 · Aus Windows sichern")
        self.k_zurueck = QPushButton("2 · Daten zurückholen")
        self.k_sichern.clicked.connect(lambda: self.modus(0))
        self.k_zurueck.clicked.connect(lambda: self.modus(1))
        s.addWidget(self.k_sichern)
        s.addWidget(self.k_zurueck)
        s.addStretch()
        s.addWidget(label("Windows wird nur gelesen, nie verändert.", "dim"))
        s.addWidget(fusslogo())

        rechts = QVBoxLayout()
        rechts.setContentsMargins(28, 22, 28, 18)
        self.titel, self.hilfe = label("", "titel"), label("", "dim")
        rechts.addWidget(self.titel)
        rechts.addWidget(self.hilfe)
        self.seiten = QStackedWidget()
        self.seiten.addWidget(self.s_sichern())
        self.seiten.addWidget(self.s_zurueck())
        rechts.addWidget(self.seiten, 1)
        self.warnung = label("", "warn")
        self.warnung.hide()
        rechts.addWidget(self.warnung)
        self.text = label("", "dim")
        self.balken = QProgressBar()
        self.balken.hide()
        rechts.addWidget(self.text)
        rechts.addWidget(self.balken)
        alles = QHBoxLayout(self)
        alles.setContentsMargins(0, 0, 0, 0)
        alles.addWidget(seite)
        alles.addLayout(rechts, 1)
        self.modus(0)

    def s_sichern(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 14, 0, 0)
        zeile = QHBoxLayout()
        k = QPushButton("Windows suchen", objectName="zweit")
        k.clicked.connect(self.suchen)
        zeile.addWidget(k)
        zeile.addStretch()
        lay.addLayout(zeile)
        self.partitionen = QListWidget()
        self.partitionen.setMaximumHeight(110)
        self.partitionen.itemClicked.connect(self.oeffnen)
        lay.addWidget(self.partitionen)
        lay.addWidget(label("Was soll mit?", "dim"))
        self.auswahl = QListWidget()
        self.auswahl.itemChanged.connect(lambda *_: self.summe())
        lay.addWidget(self.auswahl, 1)
        self.gesamt = label("")
        lay.addWidget(self.gesamt)
        zeile = QHBoxLayout()
        self.k_ziel = QPushButton("Ziel wählen (USB-Platte) …", objectName="zweit")
        self.k_ziel.clicked.connect(self.ziel_waehlen)
        self.k_los = QPushButton("Jetzt sichern", objectName="haupt")
        self.k_los.clicked.connect(self.sichern)
        zeile.addWidget(self.k_ziel)
        zeile.addStretch()
        zeile.addWidget(self.k_los)
        lay.addLayout(zeile)
        return w

    def s_zurueck(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 14, 0, 0)
        lay.addWidget(label("USB-Platte anschließen und den Ordner „Lab-Umzug-…“ wählen. Vorhandene Dateien werden nie "
                            "überschrieben, doppelte Namen bekommen den Zusatz „(Windows)“."))
        k = QPushButton("Sicherung wählen …", objectName="zweit")
        k.clicked.connect(self.paket_waehlen)
        lay.addWidget(k, alignment=Qt.AlignmentFlag.AlignLeft)
        self.paket_info = label("")
        lay.addWidget(self.paket_info)
        self.k_holen = QPushButton("Daten zurückholen", objectName="haupt")
        self.k_holen.setEnabled(False)
        self.k_holen.clicked.connect(self.holen)
        lay.addWidget(self.k_holen, alignment=Qt.AlignmentFlag.AlignLeft)
        lay.addStretch()
        return w

    def modus(self, nr):
        if self.arbeit and self.arbeit.isRunning():
            return
        self.seiten.setCurrentIndex(nr)
        for i, k in enumerate((self.k_sichern, self.k_zurueck)):
            k.setObjectName("haupt" if i == nr else "")
            k.style().unpolish(k)
            k.style().polish(k)
        self.titel.setText(["Daten aus Windows sichern", "Daten zurückholen"][nr])
        self.hilfe.setText(["Vor der Installation: Der Installer löscht die ganze Festplatte.",
                            "Nach der Installation, als dein Benutzer."][nr])
        self.warnen("")
        self.text.setText("")
        self.balken.hide()

    def warnen(self, t):
        self.warnung.setText(t)
        self.warnung.setVisible(bool(t))

    def lauf(self, tun, danach):
        self.arbeit = Arbeit(tun)
        self.arbeit.stand.connect(lambda p, t: (self.balken.setValue(p), self.text.setText(t)))
        self.arbeit.fertig.connect(lambda e: (self.seiten.setEnabled(True), danach(e)))
        self.arbeit.fehler.connect(lambda t: (self.seiten.setEnabled(True), self.balken.hide(), self.text.setText(""), self.warnen(t)))
        self.seiten.setEnabled(False)
        self.warnen("")
        self.arbeit.start()

    def suchen(self):
        self.partitionen.clear()
        self.auswahl.clear()
        for d in kern.laufwerke():
            text = f"💽  {d['pfad']}  ·  {gb(d['groesse'])}  ·  {d['name'] or 'ohne Namen'}"
            e = QListWidgetItem(text + ("  ·  mit BitLocker verschlüsselt" if d["art"] == "bitlocker" else ""))
            e.setData(Qt.ItemDataRole.UserRole, d)
            self.partitionen.addItem(e)
        if not self.partitionen.count():
            self.warnen("Kein Windows-Laufwerk gefunden.")

    def oeffnen(self, eintrag):
        d = eintrag.data(Qt.ItemDataRole.UserRole)
        if d["art"] == "bitlocker":
            return self.warnen("BitLocker: In Windows entschlüsseln oder in Dolphin mit dem Wiederherstellungsschlüssel "
                               "öffnen, dann hier erneut suchen.")

        def lesen(melden):
            melden(0, "Windows wird gelesen, das kann dauern …")
            wurzel = Path(d["ort"]) if d["ort"] else kern.einbinden(d["pfad"])
            angebote = [(p.name, a) for p in kern.benutzer(wurzel) for a in kern.angebot(wurzel, p)]
            return wurzel, angebote

        self.balken.hide()
        self.lauf(lesen, self.gelesen)

    def gelesen(self, ergebnis):
        self.wurzel, angebote = ergebnis
        self.text.setText("")
        self.auswahl.clear()
        gesehen = set()
        for wer, a in angebote:
            schluessel = str(a["pfad"])
            if schluessel in gesehen:
                continue
            gesehen.add(schluessel)
            vorsatz = "" if a["kennung"].startswith("frei:") else f"{wer} · "
            e = QListWidgetItem(f"{vorsatz}{a['titel']}   —   {anzahl(a['dateien'])}, {gb(a['bytes'])}")
            e.setFlags(e.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            e.setCheckState(Qt.CheckState.Checked if a["an"] else Qt.CheckState.Unchecked)
            e.setData(Qt.ItemDataRole.UserRole, (wer, a))
            self.auswahl.addItem(e)
        self.warnen(" ".join(kern.warnungen(self.wurzel)) or ("" if angebote else "Dort wurden keine Benutzerdaten gefunden."))
        self.summe()

    def gewaehlt(self):
        return [self.auswahl.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.auswahl.count())
                if self.auswahl.item(i).checkState() == Qt.CheckState.Checked]

    def summe(self):
        g = self.gewaehlt()
        b = sum(a["bytes"] for _, a in g)
        text = f"Ausgewählt: {gb(b)} — du brauchst einen Stick oder eine Platte ab {kern.medium(b)}." if g else ""
        if g and self.ziel:
            try:
                frei = shutil.disk_usage(self.ziel).free
                text += f"  Auf dem Ziel frei: {gb(frei)} " + ("✅" if frei * 0.98 >= b else "⛔ reicht nicht")
            except OSError:
                pass
        self.gesamt.setText(text)

    def ziel_waehlen(self):
        p = QFileDialog.getExistingDirectory(self, "Wohin sichern?", "/run/media")
        if p:
            self.ziel = Path(p)
            self.k_ziel.setText(f"Ziel: {p}")
            self.summe()

    def sichern(self):
        g = self.gewaehlt()
        if not g or not self.ziel:
            return self.warnen("Bitte erst Daten auswählen und ein Ziel wählen.")
        if self.wurzel and self.ziel.resolve().is_relative_to(self.wurzel.resolve()):
            return self.warnen("Das Ziel liegt auf dem Windows-Laufwerk. Bitte eine andere Festplatte oder einen USB-Stick wählen.")
        ziel_dev = self.ziel.stat().st_dev
        if ziel_dev == Path("/").stat().st_dev:
            return self.warnen("Dieses Ziel liegt im Arbeitsspeicher des Live-Systems und wäre nach dem Neustart weg.")
        mehrere = len({w for w, _ in g}) > 1
        auswahl = [{**a, "kennung": a["kennung"]} for _, a in g]
        if mehrere:
            return self.warnen("Bitte je Durchgang nur die Ordner eines Windows-Benutzers wählen.")
        self.balken.setValue(0)
        self.balken.show()
        self.lauf(lambda melden: kern.sichern(auswahl, self.ziel, melden), self.gesichert)

    def gesichert(self, ergebnis):
        paket, fehler = ergebnis
        self.balken.setValue(100)
        self.text.setText(f"Fertig: {paket}\nDie Sicherung enthält Mails und Passwörter, wenn Firefox oder Thunderbird "
                          "dabei waren. Platte gut aufbewahren. Prüfe, ob sie nicht dieselbe ist, die du gleich löschst.")
        if fehler:
            self.warnen(f"{len(fehler)} Dateien konnten nicht gesichert werden (z. B. {fehler[0]}). Liste steht in umzug.json.")

    def paket_waehlen(self):
        p = QFileDialog.getExistingDirectory(self, "Sicherung wählen", "/run/media")
        if not p:
            return
        try:
            m = kern.inhalt(Path(p))
        except kern.Fehler as e:
            self.k_holen.setEnabled(False)
            return self.warnen(str(e))
        self.paket = Path(p)
        self.warnen("")
        self.paket_info.setText(f"{anzahl(len(m['dateien']))}, {gb(sum(d['bytes'] for d in m['dateien']))}")
        self.k_holen.setEnabled(True)

    def gefunden(self, paket: Path):
        """Beim ersten Start: Sicherung ist schon gefunden, nur noch fragen."""
        self.modus(1)
        m = kern.inhalt(paket)
        self.paket = paket
        self.paket_info.setText(f"Gefunden: {paket}\n{anzahl(len(m['dateien']))}, {gb(sum(d['bytes'] for d in m['dateien']))}")
        self.k_holen.setEnabled(True)
        self.text.setText("Zurückholen? Ein Klick genügt.")

    def holen(self):
        if Path.home() == Path("/home/itlab"):
            return self.warnen("Bitte erst installieren. Im Live-System wäre alles nach dem Neustart weg.")
        self.balken.setValue(0)
        self.balken.show()
        self.lauf(lambda melden: kern.zuruecklegen(self.paket, Path.home(), melden), self.geholt)

    def geholt(self, fehler):
        self.balken.setValue(100)
        if not fehler:
            ERLEDIGT.parent.mkdir(parents=True, exist_ok=True)
            ERLEDIGT.touch()
        self.text.setText("Fertig. Firefox und Thunderbird starten jetzt mit deinem Windows-Profil.")
        if fehler:
            self.warnen(f"{len(fehler)} Dateien fehlen (z. B. {fehler[0]}).")

    def closeEvent(self, e):
        e.ignore() if self.arbeit and self.arbeit.isRunning() else e.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Umzug von Windows")
    app.setDesktopFileName("itlab-umzug")
    app.setStyle("Fusion")
    app.setWindowIcon(QIcon(str(BILDER / "umzug.png")))
    pakete = []
    if "--erster-start" in sys.argv:  # still, wenn es nichts zu tun gibt
        if ERLEDIGT.exists() or Path.home() == Path("/home/itlab"):
            return
        try:
            pakete = kern.finden(kern.wechsellaufwerke())
        except (OSError, ValueError):
            pass
        if not pakete:
            return
    f = Umzug()
    if pakete:
        f.gefunden(pakete[0])
    f.showMaximized()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
