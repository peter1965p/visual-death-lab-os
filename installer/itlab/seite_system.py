"""Installer-Seite „Vorhandenes System“: Erkennung, Inventar, Vorschau und Auswahl der Übernahme (Stufen 1 bis 4)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PyQt6.QtCore import QProcess, Qt, pyqtSignal
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout,
                             QWidget)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from itlab import katalog, uebernahme  # noqa: E402

HELFER = str(Path(__file__).with_name("uebernahme.py"))


def mb(b: int) -> str:
    return f"{b / 1e9:.1f} GB" if b >= 1e8 else f"{b / 1e6:.0f} MB"


def text(t: str, name: str = "") -> QLabel:
    l = QLabel(t)
    l.setWordWrap(True)
    if name:
        l.setObjectName(name)
    return l


class SystemSeite(QWidget):
    geaendert = pyqtSignal()
    systeme_da = pyqtSignal(list)

    def __init__(self, windows_umzug=None):
        super().__init__()
        self.windows_umzug = windows_umzug
        self.systeme: list[dict] = []
        self.verfuegbar: set[str] | None = None
        self.gewaehlt: tuple[int, str] | None = None     # (Index des Systems, "uebernahme" | "umbau")
        self.vorschau: dict = {}
        self.kategorien_je: dict[int, list[dict]] = {}
        self.schalter: dict[str, QCheckBox] = {}
        self.fertig = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 18, 0, 0)
        self.status = text("Es wird nach vorhandenen Systemen gesucht (nur lesend, nichts wird verändert) …")
        lay.addWidget(self.status)
        rolle = QScrollArea()
        rolle.setWidgetResizable(True)
        rolle.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.inhalt = QWidget()
        self.spalte = QVBoxLayout(self.inhalt)
        self.spalte.setSpacing(12)
        self.spalte.setContentsMargins(0, 0, 8, 0)
        rolle.setWidget(self.inhalt)
        lay.addWidget(rolle, 1)
        self.karten: list[QFrame] = []
        self.vorschau_rahmen: QFrame | None = None

    # ---- Erkennung (läuft als root im Hintergrund)
    def suchen(self):
        self.fertig = False
        self.p_scan = QProcess(self)
        self.p_scan.finished.connect(self._scan_fertig)
        self.p_scan.start("sudo", ["-n", "/usr/bin/python3", HELFER, "scan"])

    def _scan_fertig(self, code, _):
        daten = bytes(self.p_scan.readAllStandardOutput()).decode(errors="replace").strip()
        try:
            self.systeme = json.loads(daten.splitlines()[-1]) if code == 0 and daten else []
        except ValueError:
            self.systeme = []
        self.fertig = True
        self.gewaehlt = None            # eine neue Suche macht alte Auswahlen ungültig
        self.kategorien_je = {}
        self.systeme_da.emit(self.systeme)
        self._karten_bauen()
        self.p_verf = QProcess(self)
        self.p_verf.finished.connect(self._verfuegbar_fertig)
        self.p_verf.start("sudo", ["-n", "/usr/bin/python3", HELFER, "verfuegbar"])

    def _verfuegbar_fertig(self, code, _):
        try:
            self.verfuegbar = set(json.loads(bytes(self.p_verf.readAllStandardOutput()).decode().strip().splitlines()[-1]))
        except (ValueError, IndexError):
            self.verfuegbar = set()
        if self.gewaehlt:
            self._vorschau_bauen()

    # ---- Karten
    def _karten_bauen(self):
        for k in self.karten:
            k.deleteLater()
        self.karten = []
        self.schalter = {}
        linux = [s for s in self.systeme if s.get("art") == "linux"]
        win = [s for s in self.systeme if s.get("art") == "windows"]
        verschl = [s for s in self.systeme if s.get("art") == "verschluesselt"]
        if not self.systeme:
            self.status.setText("Auf den Festplatten wurde kein bekanntes System gefunden. Das ist der Normalfall bei einem neuen Rechner. "
                                "Weiter mit „Weiter“.")
        else:
            self.status.setText(f"Gefunden: {len(linux)} Linux, {len(win)} Windows"
                                + (f", {len(verschl)} verschlüsselt (nicht lesbar)" if verschl else "") +
                                ". Nur lesend geprüft. Du kannst Daten und Programme eines Linux-Systems mitnehmen.")
        for i, s in enumerate(self.systeme):
            karte = QFrame(objectName="karte")
            v = QVBoxLayout(karte)
            kopf = QLabel(("🐧 " if s["art"] == "linux" else "🪟 " if s["art"] == "windows" else "🔒 ") + s["name"])
            kopf.setStyleSheet("font-size: 17px; font-weight: 700;")
            v.addWidget(kopf)
            teile = [s["pfad"], s["fs"], mb(s["groesse"])]
            if s["art"] == "linux":
                inv = s["inventar"]
                teile.append(f"Startprogramm: {inv['start']}" if inv["start"] else "Startprogramm unbekannt")
                if inv["pakete"] is not None:
                    teile.append(f"{inv['pakete_gesamt']} Pakete, davon {len(inv['pakete'])} ausdrücklich installiert")
                if inv["benutzer"]:
                    teile.append("Benutzer: " + ", ".join(b["name"] for b in inv["benutzer"]))
            v.addWidget(text(" · ".join(teile), "dim"))
            if s["art"] == "linux" and s.get("vdlab") == "unvollstaendig":
                hinweis = text("⚠ Visual Death OS ist hier nur unvollständig installiert (die Installation wurde abgebrochen).")
                hinweis.setStyleSheet("color: #f5a623; font-weight: 700;")
                v.addWidget(hinweis)
                r = QCheckBox("Reparieren: fehlende Schritte nachholen, Daten und Benutzer bleiben")
                r.toggled.connect(lambda an, i=i: self._waehle(i, "reparatur", an))
                v.addWidget(r)
                v.addWidget(text("Prüft die Pakete, holt Startdateien und Programme nach und markiert die Installation als fertig. "
                                 "Alternativ: Nichts wählen und weiter, dann wird frisch installiert.", "dim"))
                self.schalter[f"{i}:reparatur"] = r
            if s["art"] == "linux":
                if s["familie"] in ("arch", "debian") and s.get("vdlab") != "unvollstaendig":
                    a = QCheckBox("Daten und Programme übernehmen, danach frisch installieren")
                    a.toggled.connect(lambda an, i=i: self._waehle(i, "uebernahme", an))
                    v.addWidget(a)
                    v.addWidget(text("Die Zielplatte wird dabei gelöscht; Daten werden vorher gesichert und geprüft, wenn nötig.", "dim"))
                    self.schalter[f"{i}:uebernahme"] = a
                elif s.get("vdlab") != "unvollstaendig":
                    v.addWidget(text("Dieses System wurde erkannt. Das Inventar gibt es für Arch- und Debian-Familien; "
                                     "persönliche Daten rettest du am besten vorher auf einen Datenträger.", "dim"))
                if s["familie"] == "arch" and s.get("vdlab") != "unvollstaendig":
                    b = QCheckBox("Umbauen: auf diesem System, ohne etwas zu löschen")
                    b.toggled.connect(lambda an, i=i: self._waehle(i, "umbau", an))
                    v.addWidget(b)
                    v.addWidget(text("Visual-Death-Oberfläche und Programme kommen dazu. Kernel, Startprogramm, Benutzer und Daten bleiben.", "dim"))
                    self.schalter[f"{i}:umbau"] = b
            elif s["art"] == "windows":
                v.addWidget(text("Windows bleibt unberührt, solange du nicht diese Platte zum Installieren wählst. "
                                 "Eigene Dateien lassen sich vorher sichern.", "dim"))
                if self.windows_umzug:  # ohne Umzugsprogramm gibt es den Knopf nicht
                    k = QPushButton("Umzug von Windows: Daten sichern …", objectName="haupt")
                    k.clicked.connect(self.windows_umzug)
                    v.addWidget(k, alignment=Qt.AlignmentFlag.AlignLeft)
            else:
                v.addWidget(text("Verschlüsselte Partitionen lassen sich hier nicht lesen.", "dim"))
            self.spalte.insertWidget(len(self.karten), karte)
            self.karten.append(karte)
        self.spalte.addStretch()

    def _waehle(self, i: int, modus: str, an: bool):
        if an:
            for k, sch in self.schalter.items():
                if k != f"{i}:{modus}" and sch.isChecked():
                    sch.blockSignals(True)
                    sch.setChecked(False)
                    sch.blockSignals(False)
            self.gewaehlt = (i, modus)
            self._kategorien_laden(i)
        elif self.gewaehlt == (i, modus):
            self.gewaehlt = None
        self._vorschau_bauen()
        self.geaendert.emit()

    def _kategorien_laden(self, i: int):
        s = self.systeme[i]
        inv = s["inventar"]
        if i in self.kategorien_je or not inv["benutzer"]:
            return
        self.p_kat = QProcess(self)
        self.p_kat_i = i
        self.p_kat.finished.connect(self._kategorien_fertig)
        self.p_kat.start("sudo", ["-n", "/usr/bin/python3", HELFER, "kategorien", inv["benutzer"][0]["heim"]])

    def _kategorien_fertig(self, code, _):
        try:
            self.kategorien_je[self.p_kat_i] = json.loads(bytes(self.p_kat.readAllStandardOutput()).decode().strip().splitlines()[-1])
        except (ValueError, IndexError):
            self.kategorien_je[self.p_kat_i] = []
        if self.gewaehlt and self.gewaehlt[0] == self.p_kat_i:
            self._vorschau_bauen()

    # ---- Vorschau
    def _vorschau_bauen(self):
        if self.vorschau_rahmen:
            self.vorschau_rahmen.hide()
            self.vorschau_rahmen.setParent(None)   # sofort aus dem Layout, deleteLater käme erst später
            self.vorschau_rahmen.deleteLater()
            self.vorschau_rahmen = None
        if not self.gewaehlt or self.gewaehlt[0] >= len(self.systeme):
            return
        i, modus = self.gewaehlt
        s = self.systeme[i]
        inv = s["inventar"]
        rahmen = QFrame(objectName="karte")
        v = QVBoxLayout(rahmen)
        kopf = QLabel("Vorschau: was passiert mit dem alten System")
        kopf.setStyleSheet("font-size: 17px; font-weight: 700; color: #f5a623;")
        v.addWidget(kopf)
        self.schalter_vorschau = {}
        # Programme
        if modus == "reparatur":
            pass
        elif inv["pakete"] is None:
            v.addWidget(text("Für diese Familie gibt es noch kein Paketinventar."))
        elif self.verfuegbar is None:
            v.addWidget(text("Die Paketquellen werden gelesen, gleich geht es hier weiter …", "dim"))
        else:
            self.vorschau = uebernahme.vorschau(inv, s["familie"], self.verfuegbar, set(katalog.pakete([])))
            z = {k: len(x) for k, x in self.vorschau.items()}
            v.addWidget(text(f"Programme: {z['uebernommen']} kommen mit, {z['ersetzt']} werden durch ein anderes Paket ersetzt, "
                             f"{z['ausgelassen']} lässt Visual Death OS bewusst aus, {z['fehlt']} gibt es hier nicht, {z['dabei']} sind ohnehin dabei."))
            sch = QCheckBox("Programme übernehmen")
            sch.setChecked(True)
            sch.toggled.connect(lambda *_: self.geaendert.emit())
            v.addWidget(sch)
            self.schalter_vorschau["pakete"] = sch
            liste = QPlainTextEdit()
            liste.setReadOnly(True)
            liste.setMaximumHeight(170)
            liste.setPlainText(self._liste_text())
            liste.hide()
            knopf = QPushButton("Liste ansehen")
            knopf.clicked.connect(lambda: (liste.setVisible(not liste.isVisible()), knopf.setText("Liste verbergen" if liste.isVisible() else "Liste ansehen")))
            v.addWidget(knopf, alignment=Qt.AlignmentFlag.AlignLeft)
            v.addWidget(liste)
        if modus == "reparatur":
            v.addWidget(text("Es wird nichts gelöscht. Vor der Reparatur entsteht bei btrfs ein Schnappschuss. Geprüft und nachgeholt werden: "
                             "Pakete des Grundsystems und der gewählten Bereiche, Startdateien mit Limine-Hook, die eigenen Programme "
                             "(Studio, Art, Route) und die Fertig-Markierung.", "dim"))
            if s["fs"] != "btrfs":
                sch = QCheckBox("Ich habe eine Sicherung meiner Daten")
                sch.toggled.connect(lambda *_: self.geaendert.emit())
                v.addWidget(sch)
                self.schalter_vorschau["sicherung"] = sch
        elif modus == "uebernahme":
            if len(inv["benutzer"]) > 1:
                self.benutzer_wahl = QComboBox()
                self.benutzer_wahl.addItems([b["name"] for b in inv["benutzer"]])
                v.addWidget(text("Daten welches Benutzers übernehmen?"))
                v.addWidget(self.benutzer_wahl)
            else:
                self.benutzer_wahl = None
            kat = self.kategorien_je.get(i)
            v.addWidget(text("Persönliche Daten", "dim"))
            if kat is None:
                v.addWidget(text("Größen werden berechnet …", "dim"))
            elif not kat:
                v.addWidget(text("Kein Benutzer mit Heimatordner gefunden.", "dim"))
            for k in kat or []:
                if not k["pfade"]:
                    continue
                sch = QCheckBox(f"{k['titel'][:72]} – {mb(k['bytes'])}")
                sch.setChecked(k["an"])
                sch.toggled.connect(lambda *_: self.geaendert.emit())
                v.addWidget(sch)
                self.schalter_vorschau["k:" + k["kennung"]] = sch
            v.addWidget(text("Weiteres", "dim"))
            for schl, titel, n in (("dienste", "Eingeschaltete Dienste übernehmen", len(inv["dienste"])),
                                   ("docker", "Docker-Volumes übernehmen", len(inv["docker"])),
                                   ("vms", "VM-Konfigurationen übernehmen (ohne Festplattenabbilder)", len(inv["vms"])),
                                   ("wlan", "WLAN-Zugänge übernehmen", inv["wlan"])):
                if n:
                    sch = QCheckBox(f"{titel} ({n})")
                    sch.setChecked(True)
                    sch.toggled.connect(lambda *_: self.geaendert.emit())
                    v.addWidget(sch)
                    self.schalter_vorschau[schl] = sch
            v.addWidget(text("Die Zielplatte wird gelöscht. Liegt das alte System auf ihr, werden die Daten vorher auf einen anderen "
                             "Datenträger gesichert und geprüft; ohne bestandene Prüfung wird nichts gelöscht.", "dim"))
        else:
            v.addWidget(text("Kernel, Startprogramm, Benutzer, Passwörter und Daten bleiben unverändert. Hinzu kommen: KDE-Oberfläche des Labs, "
                             "COSMIC-Anmeldebild, SysUpdate, HomeNet, Zentrale und die gewählten Bereiche.\n"
                             + ("Vorher entsteht ein Schnappschuss (btrfs): Das alte System lässt sich zurückholen."
                                if s["fs"] == "btrfs" else
                                "Dieses Dateisystem hat keine Schnappschüsse. Bitte bestätige, dass du eine Sicherung hast."), "dim"))
            if s["fs"] != "btrfs":
                sch = QCheckBox("Ich habe eine Sicherung meiner Daten")
                sch.toggled.connect(lambda *_: self.geaendert.emit())
                v.addWidget(sch)
                self.schalter_vorschau["sicherung"] = sch
        self.spalte.insertWidget(len(self.karten), rahmen)
        self.vorschau_rahmen = rahmen

    def _liste_text(self) -> str:
        zeilen = []
        for gruppe, zeichen in (("uebernommen", "✓"), ("ersetzt", "⇄"), ("ausgelassen", "–"), ("fehlt", "✗"), ("dabei", "·")):
            for e in self.vorschau.get(gruppe, []):
                ziel = f" → {e['ersatz']}" if e.get("ersatz") else ""
                grund = f"   ({e['grund']})" if e.get("grund") else ""
                zeilen.append(f"{zeichen} {e['name']}{ziel}{grund}")
        return "\n".join(zeilen)

    # ---- Auswertung für die anderen Seiten
    def modus(self) -> str:
        return self.gewaehlt[1] if self.gewaehlt else "frisch"

    def quelle_platte(self) -> str:
        return self.systeme[self.gewaehlt[0]]["platte"] if self.gewaehlt else ""

    def hindernis(self) -> str:
        if not self.gewaehlt:
            return ""
        if self.vorschau_rahmen is None or (self.gewaehlt[1] != "reparatur" and self.systeme[self.gewaehlt[0]]["inventar"]["pakete"] is not None and self.verfuegbar is None):
            return "Bitte kurz warten, die Vorschau wird noch gebaut."
        if self.gewaehlt[1] in ("umbau", "reparatur") and "sicherung" in self.schalter_vorschau and not self.schalter_vorschau["sicherung"].isChecked():
            return "Bitte bestätigen, dass du eine Sicherung hast, oder den Umbau abwählen."
        return ""

    def plan(self) -> dict:
        """Angaben für den Motor (leer, wenn nichts übernommen wird)."""
        if not self.gewaehlt:
            return {}
        i, modus = self.gewaehlt
        s = self.systeme[i]
        inv = s["inventar"]
        an = lambda k: k in self.schalter_vorschau and self.schalter_vorschau[k].isChecked()  # noqa: E731
        pakete = []
        if an("pakete"):
            for g in ("uebernommen", "ersetzt"):
                pakete += [e["ersatz"] or e["name"] for e in self.vorschau.get(g, [])]
        benutzer = inv["benutzer"][0]["name"] if inv["benutzer"] else "benutzer"
        if modus == "uebernahme" and getattr(self, "benutzer_wahl", None):
            benutzer = self.benutzer_wahl.currentText()
        daten = []
        for k in self.kategorien_je.get(i) or []:
            if an("k:" + k["kennung"]):
                daten += k["pfade"]
        return {"modus": modus,
                "quelle": {"pfad": s["pfad"], "fs": s["fs"], "subvol": s.get("subvol", ""), "benutzer": benutzer, "familie": s["familie"]},
                "uebernahme": {"pakete": list(dict.fromkeys(pakete)), "dienste": inv["dienste"] if an("dienste") else [],
                               "daten": daten if modus == "uebernahme" else [],
                               "docker": inv["docker"] if an("docker") else [], "vms": [f"{n}.xml" for n in inv["vms"]] if an("vms") else [],
                               "wlan": an("wlan"), "ohne_schnappschuss": an("sicherung")}}

    def zusammenfassung(self) -> str:
        if not self.gewaehlt:
            return ""
        p = self.plan()
        s = self.systeme[self.gewaehlt[0]]
        u = p["uebernahme"]
        if p["modus"] == "reparatur":
            return f"Reparatur von {s['name']} ({s['pfad']}): fehlende Schritte werden nachgeholt, nichts wird gelöscht."
        if p["modus"] == "umbau":
            return (f"Umbau von {s['name']} ({s['pfad']}): Oberfläche und Programme kommen dazu, {len(u['pakete'])} Pakete aus dem alten System; "
                    f"nichts wird gelöscht.")
        teile = [f"{len(u['pakete'])} Pakete", f"{len(u['daten'])} Ordner/Dateien aus dem Home"]
        for k, n in (("dienste", "Dienste"), ("docker", "Docker-Volumes"), ("vms", "VM-Konfigurationen")):
            if u[k]:
                teile.append(f"{len(u[k])} {n}")
        if u["wlan"]:
            teile.append("WLAN-Zugänge")
        return f"Übernahme aus {s['name']} ({s['pfad']}): " + ", ".join(teile)
