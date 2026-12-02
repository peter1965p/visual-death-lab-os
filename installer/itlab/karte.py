"""Grafische Plattenwahl: Controller links, Platten und USB-Geräte rechts, dazwischen Datenverkehr (Lesen blau, Schreiben orange)."""

from __future__ import annotations

import math
import time

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget

from itlab import geraete

KARTE, RAND, TEXT, DIMM = QColor("#252833"), QColor("#383b47"), QColor("#e6e8ee"), QColor("#9a9eab")
BLAU, ORANGE, DUNKEL = QColor("#5aa0e6"), QColor("#f5a623"), QColor("#15171c")
ZEILE, KOPF = 86, 30
ARTEN = {"hdd": "Festplatte (HDD, rotierend)", "ssd": "SSD (SATA, ohne bewegte Teile)", "nvme": "SSD (NVMe)",
         "stick": "USB-Stick", "usbplatte": "USB-Platte", "hub": "USB-Hub", "tastatur": "Tastatur",
         "maus": "Maus", "audio": "Audio / Headset", "usb": "USB-Gerät"}
CONTROLLER = {"sata": "SATA", "nvme": "NVMe", "usb": "USB", "sonst": "Sonstige"}


def groesse_text(b: int) -> str:
    return f"{b / 1e12:.1f} TB" if b >= 1e12 else f"{b / 1e9:.0f} GB" if b else ""


def symbol(p: QPainter, art: str, r: QRectF, farbe: QColor, drehung: float = 0.0):
    """Zeichnet das Gerätesymbol in r (alles von Hand, keine Bilddateien)."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(farbe, 2))
    p.setBrush(QColor("#1d1f26"))
    if art == "hdd":  # Gehäuse, drehende Scheibe, Arm
        p.drawRoundedRect(r, 6, 6)
        c = r.center() - QPointF(r.width() * 0.08, 0)
        rad = r.height() * 0.36
        p.drawEllipse(c, rad, rad)
        p.drawEllipse(c, rad * 0.22, rad * 0.22)
        w = math.radians(drehung)
        p.drawLine(c, QPointF(c.x() + math.cos(w) * rad * 0.9, c.y() + math.sin(w) * rad * 0.9))
        p.setPen(QPen(farbe, 3))
        p.drawLine(QPointF(r.right() - r.width() * 0.16, r.top() + 7), QPointF(r.right() - r.width() * 0.34, c.y() + 2))
    elif art in ("ssd", "usbplatte"):  # flaches Gehäuse mit Speicherchips, Anschluss rechts
        p.drawRoundedRect(r, 6, 6)
        for i in range(3):
            p.setBrush(farbe)
            p.drawRoundedRect(QRectF(r.left() + 9 + i * r.width() * 0.22, r.center().y() - 8, r.width() * 0.16, 16), 2, 2)
        p.setBrush(farbe)
        p.drawRect(QRectF(r.right() - 7, r.top() + 10, 7, r.height() - 20))
    elif art == "nvme":  # M.2-Riegel: lange Platine, Kerbe, Chips
        p.drawRoundedRect(QRectF(r.left(), r.top() + r.height() * 0.22, r.width(), r.height() * 0.56), 4, 4)
        p.setBrush(farbe)
        for i in range(3):
            p.drawRect(QRectF(r.left() + 14 + i * r.width() * 0.24, r.center().y() - 7, r.width() * 0.17, 14))
        p.setBrush(QColor("#1d1f26"))
        p.drawEllipse(QRectF(r.left() + 2, r.center().y() - 4, 8, 8))
        p.setPen(QPen(farbe, 3))
        p.drawLine(QPointF(r.right() - 6, r.top() + r.height() * 0.3), QPointF(r.right() - 6, r.bottom() - r.height() * 0.3))
    elif art == "stick":  # USB-Stick: Körper, Metallstecker, Öse
        körper = QRectF(r.left() + r.width() * 0.3, r.top() + r.height() * 0.2, r.width() * 0.7, r.height() * 0.6)
        p.drawRoundedRect(körper, 7, 7)
        p.setBrush(QColor("#9a9eab"))
        p.setPen(QPen(DIMM, 1))
        p.drawRect(QRectF(r.left(), r.top() + r.height() * 0.32, r.width() * 0.32, r.height() * 0.36))
        p.setBrush(DUNKEL)
        p.drawRect(QRectF(r.left() + 6, r.top() + r.height() * 0.42, 6, 5))
        p.drawRect(QRectF(r.left() + 6, r.top() + r.height() * 0.55, 6, 5))
        p.setPen(QPen(farbe, 2))
        p.setBrush(farbe)
        p.drawEllipse(QRectF(körper.right() - 14, körper.center().y() - 4, 8, 8))
    elif art == "hub":
        p.drawRoundedRect(r, 6, 6)
        for i in range(4):
            p.setBrush(farbe)
            p.drawRect(QRectF(r.left() + 8 + i * r.width() * 0.22, r.center().y() - 5, r.width() * 0.15, 10))
    elif art == "tastatur":
        p.drawRoundedRect(r, 5, 5)
        p.setBrush(farbe)
        for z in range(2):
            for s in range(6):
                p.drawRect(QRectF(r.left() + 6 + s * (r.width() - 12) / 6, r.top() + 8 + z * 12, (r.width() - 12) / 6 - 3, 7))
        p.drawRect(QRectF(r.left() + r.width() * 0.2, r.bottom() - 11, r.width() * 0.6, 6))
    elif art == "audio":  # Kopfhörerbügel
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(r.center().x() - r.height() * 0.4, r.top() + 3, r.height() * 0.8, r.height() * 0.8), 0, 180 * 16)
        p.setBrush(farbe)
        p.drawRoundedRect(QRectF(r.center().x() - r.height() * 0.46, r.center().y() - 2, 9, 14), 3, 3)
        p.drawRoundedRect(QRectF(r.center().x() + r.height() * 0.46 - 9, r.center().y() - 2, 9, 14), 3, 3)
    elif art == "maus":
        m = QRectF(r.center().x() - r.height() * 0.28, r.top() + 2, r.height() * 0.56, r.height() - 4)
        p.drawRoundedRect(m, m.width() / 2, m.width() / 2)
        p.drawLine(QPointF(m.center().x(), m.top() + 2), QPointF(m.center().x(), m.top() + m.height() * 0.38))
    else:
        p.drawRoundedRect(QRectF(r.center().x() - 14, r.top() + 4, 28, r.height() - 8), 5, 5)
        p.setBrush(farbe)
        p.drawEllipse(r.center(), 3, 3)
    p.restore()


class Geraetekarte(QWidget):
    gewaehlt = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.MinimumExpanding)
        self.setMouseTracking(True)
        self.controller: list[geraete.Controller] = []
        self.auswahl = ""
        self.ueber = ""
        self.treffer: list[tuple[QRectF, geraete.Geraet]] = []
        self.verkehr: dict[str, tuple[float, float]] = {}   # Pfad → (Lesen B/s, Schreiben B/s)
        self.alt: dict[str, tuple[int, int, float]] = {}
        self.phase = 0.0
        self.systeme_je: dict[str, list[str]] = {}
        self.takt = QTimer(self)
        self.takt.timeout.connect(self._tick)
        self.takt.start(40)
        self.messung = QTimer(self)
        self.messung.timeout.connect(self._messen)
        self.messung.start(500)

    # ---- Daten
    def setze_systeme(self, systeme: list[dict]):
        """Erkannte Betriebssysteme je Platte (für die dritte Zeile der Karte)."""
        je: dict[str, list[str]] = {}
        for s in systeme:
            je.setdefault(s.get("platte", ""), []).append(s.get("name", "") + (f" ({s['fs']})" if s.get("fs") else ""))
        self.systeme_je = je
        self.update()

    def laden(self, controller: list[geraete.Controller]):
        self.controller = controller
        zeilen = sum(max(1, len(c.kinder)) for c in controller)
        self.setMinimumHeight(KOPF + zeilen * ZEILE + len(controller) * 14 + 20)
        if self.auswahl not in {g.pfad for c in controller for g in c.kinder if g.waehlbar}:
            self.auswahl = ""
            self.gewaehlt.emit("")
        self.update()

    def _messen(self):
        jetzt = time.monotonic()
        for c in self.controller:
            for g in c.kinder:
                if not g.zaehler:
                    continue
                gelesen, geschrieben = geraete.zaehler_lesen(g.zaehler)
                if g.pfad in self.alt:
                    a = self.alt[g.pfad]
                    dt = max(0.05, jetzt - a[2])
                    self.verkehr[g.pfad] = (max(0, gelesen - a[0]) / dt, max(0, geschrieben - a[1]) / dt)
                self.alt[g.pfad] = (gelesen, geschrieben, jetzt)

    def _tick(self):
        self.phase = (self.phase + 0.012) % 1.0
        self.update()

    # ---- Eingabe
    def mouseMoveEvent(self, e):
        alt = self.ueber
        self.ueber = ""
        for r, g in self.treffer:
            if r.contains(e.position()) and g.waehlbar:
                self.ueber = g.pfad
        self.setCursor(Qt.CursorShape.PointingHandCursor if self.ueber else Qt.CursorShape.ArrowCursor)
        if alt != self.ueber:
            self.update()

    def mousePressEvent(self, e):
        for r, g in self.treffer:
            if r.contains(e.position()) and g.waehlbar:
                self.auswahl = g.pfad
                self.gewaehlt.emit(g.pfad)
                self.update()
                return

    # ---- Zeichnen
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(QFont(self.font().family(), 10))
        self.treffer = []
        w = self.width()
        kx, kw = 8, 190              # Controller-Spalte
        gx = kx + kw + 130           # Geräte-Spalte
        gw = w - gx - 8
        y = 6
        p.setPen(DIMM)
        p.drawText(QRectF(kx, y, kw, 20), "Anschlüsse im Rechner")
        p.drawText(QRectF(gx, y, gw, 20), "Datenträger und Geräte – Klick wählt die Zielplatte")
        y += KOPF - 6
        for c in self.controller:
            n = max(1, len(c.kinder))
            hoehe = n * ZEILE
            # Controller-Kasten
            kasten = QRectF(kx, y + 4, kw, hoehe - 8)
            p.setPen(QPen(BLAU, 2))
            p.setBrush(KARTE)
            p.drawRoundedRect(kasten, 10, 10)
            p.setPen(BLAU)
            f = p.font(); f.setBold(True); p.setFont(f)
            p.drawText(QRectF(kasten.left() + 12, kasten.top() + 8, kw - 24, 20), f"{CONTROLLER.get(c.art, '')}-Controller")
            f.setBold(False); p.setFont(f)
            p.setPen(DIMM)
            p.drawText(QRectF(kasten.left() + 12, kasten.top() + 30, kw - 24, 54), Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap,
                       c.name)
            if not c.kinder:
                p.drawText(QRectF(gx, y, gw, ZEILE), Qt.AlignmentFlag.AlignVCenter, "nichts angeschlossen")
            for i, g in enumerate(c.kinder):
                zy = y + i * ZEILE
                self._geraet(p, g, c, kasten, QRectF(gx + g.tiefe * 22, zy + 5, gw - g.tiefe * 22, ZEILE - 10), kx + kw)
            y += hoehe + 14
        p.end()

    def _geraet(self, p: QPainter, g: geraete.Geraet, c: geraete.Controller, kasten: QRectF, r: QRectF, leitung_x: float):
        gewaehlt = g.pfad and g.pfad == self.auswahl
        gesperrt = bool(g.grund)
        start = QPointF(leitung_x, kasten.center().y())
        ziel = QPointF(r.left(), r.center().y())
        # Leitung (Knick wie auf einer Platine)
        pfad = QPainterPath(start)
        mitte = leitung_x + 55 + 0 * ziel.x()
        pfad.lineTo(QPointF(mitte, start.y()))
        pfad.lineTo(QPointF(mitte, ziel.y()))
        pfad.lineTo(ziel)
        p.setPen(QPen(QColor("#4a4f5e") if gesperrt else BLAU if not gewaehlt else ORANGE, 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(pfad)
        # Datenpunkte: Lesen (Platte → Controller) blau, Schreiben (Controller → Platte) orange; ohne Verkehr ein ruhiger Puls
        lesen, schreiben = self.verkehr.get(g.pfad, (0.0, 0.0))
        for rate, farbe, richtung in ((lesen, BLAU, -1), (schreiben, ORANGE, 1)):
            if not g.pfad:
                continue
            anzahl = 0 if rate < 1024 else 2 + min(6, int(math.log10(max(rate, 10)) - 2) * 2)
            for k in range(anzahl):
                t = (self.phase * (1 + min(3, rate / 5e7)) + k / anzahl) % 1.0
                t = t if richtung > 0 else 1 - t
                pt = pfad.pointAtPercent(t)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(farbe)
                p.drawEllipse(pt, 3.6, 3.6)
        # Karte
        hover = g.pfad and g.pfad == self.ueber
        p.setPen(QPen(ORANGE if gewaehlt else BLAU if hover else RAND, 2.5 if gewaehlt else 1.5, Qt.PenStyle.DashLine if gesperrt and g.pfad else Qt.PenStyle.SolidLine))
        p.setBrush(QColor("#2c303b") if gewaehlt else KARTE)
        p.drawRoundedRect(r, 10, 10)
        farbe = DIMM if gesperrt else ORANGE if gewaehlt else BLAU
        ico = QRectF(r.left() + 12, r.top() + 10, 76, r.height() - 20)
        symbol(p, g.art, ico, farbe, self.phase * 360 * 3 if g.art == "hdd" and (lesen + schreiben) > 1024 else 20)
        f = p.font(); f.setBold(True); p.setFont(f)
        p.setPen(DIMM if gesperrt else TEXT)
        p.drawText(QRectF(ico.right() + 14, r.top() + 8, r.width() - 190, 22), Qt.AlignmentFlag.AlignVCenter, g.name)
        f.setBold(False); p.setFont(f)
        p.setPen(DIMM)
        zeile = ARTEN.get(g.art, "")
        if g.pfad:
            zeile += f" · {g.pfad}"
        if g.port:
            zeile += f" · Port {g.port}"
        p.drawText(QRectF(ico.right() + 14, r.top() + 31, r.width() - 190, 20), Qt.AlignmentFlag.AlignVCenter, zeile)
        if g.groesse:
            f.setPointSize(13); f.setBold(True); p.setFont(f)
            p.setPen(DIMM if gesperrt else ORANGE if gewaehlt else TEXT)
            p.drawText(QRectF(r.right() - 150, r.top() + 6, 138, 24), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, groesse_text(g.groesse))
            f.setPointSize(10); f.setBold(False); p.setFont(f)
        if g.pfad and self.systeme_je.get(g.pfad):
            p.setPen(BLAU)
            p.drawText(QRectF(ico.right() + 14, r.top() + 53, r.width() - 190, 20), Qt.AlignmentFlag.AlignVCenter,
                       "Enthält: " + " · ".join(self.systeme_je[g.pfad]))
        if g.pfad and g.grund:
            p.setPen(ORANGE if "Start" in g.grund else DIMM)
            p.drawText(QRectF(r.right() - 330, r.top() + 31, 318, 20), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       "🔒 " + g.grund)
        elif g.pfad and (lesen + schreiben) >= 1024:
            p.setPen(DIMM)
            p.drawText(QRectF(r.right() - 330, r.top() + 31, 318, 20), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       f"lesen {lesen / 1e6:.1f} MB/s · schreiben {schreiben / 1e6:.1f} MB/s")
        self.treffer.append((r, g))
