#!/usr/bin/env python3
"""Zeichnet die Symbole der umbenannten KDE-Programme: dunkle Kachel wie bei Umzug und HomeNet, Zeichen in Blau→Orange.

Aufruf (mit PySide6, z. B. ~/Dev/fm/venv/bin/python): tools/symbole_zeichnen.py
Schreibt overlay/usr/share/icons/hicolor/<g>x<g>/apps/visualdeath-<kennung>.png (48, 64, 128, 256)."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402

WURZEL = Path(__file__).resolve().parent.parent
THEMA = Path("/usr/share/icons/breeze-dark")
# kennung: Breeze-Zeichen (erstes, das es gibt)
ZEICHEN = {
    "dateien": ["folder-symbolic"], "terminal": ["utilities-terminal-symbolic"], "editor": ["document-edit-symbolic"],
    "screenshot": ["camera-photo-symbolic"], "bilder": ["folder-pictures-symbolic"], "dokumente": ["document-open-symbolic", "document-edit-symbolic"],
    "player": ["video-symbolic"], "archive": ["package-symbolic"], "rechner": ["list-add-symbolic"], "speicher": ["drive-harddisk-symbolic"],
    "systeminfo": ["help-about-symbolic", "configure-symbolic"], "monitor": ["office-chart-bar-symbolic"], "partitionen": ["drive-harddisk-symbolic"],
    "handy": ["phone-symbolic"], "emoji": ["preferences-desktop-emoticons-symbolic"], "einstellungen": ["configure-symbolic"], "passwoerter": ["lock-symbolic"],
}
# Office: ein Buchstabe statt eines Breeze-Zeichens (Writer, Calc, Impress, Draw, Math, Base, das Ganze)
BUCHSTABEN = {"writer": "W", "calc": "C", "impress": "I", "draw": "D", "math": "M", "base": "B", "office": "O"}


def zeichen_datei(namen):
    for n in namen:
        treffer = sorted(THEMA.rglob(f"{n}.svg"), key=lambda p: (len(p.parts), p.parent.name))
        if treffer:
            return max(treffer, key=lambda p: int(p.parent.name) if p.parent.name.isdigit() else 0)
    raise SystemExit(f"Kein Zeichen gefunden: {namen}")


def zeichnen(kennung: str, g: int) -> QImage:
    bild = QImage(g, g, QImage.Format_ARGB32)
    bild.fill(Qt.transparent)
    p = QPainter(bild)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    rand, radius = g * 0.04, g * 0.22
    flaeche = QRectF(rand, rand, g - 2 * rand, g - 2 * rand)
    kachel = QPainterPath()
    kachel.addRoundedRect(flaeche, radius, radius)
    hg = QLinearGradient(0, 0, 0, g)
    hg.setColorAt(0, QColor("#1a2236"))
    hg.setColorAt(1, QColor("#0b0f18"))
    p.fillPath(kachel, hg)
    kg = QLinearGradient(0, 0, g, g)
    kg.setColorAt(0, QColor(47, 125, 246, 150))
    kg.setColorAt(1, QColor(255, 138, 31, 150))
    p.setPen(QPen(kg, max(1.0, g * 0.012)))
    p.drawPath(kachel)
    # Zeichen groß rendern, dann mit Blau→Orange einfärben
    z = int(g * 0.56)
    glyph = QImage(z, z, QImage.Format_ARGB32)
    glyph.fill(Qt.transparent)
    gp = QPainter(glyph)
    if kennung in BUCHSTABEN:
        f = QFont()
        f.setFamily("Noto Sans")
        f.setBold(True)
        f.setPixelSize(int(z * 0.98))
        gp.setFont(f)
        gp.setPen(QColor("white"))
        gp.drawText(QRectF(0, -z * 0.03, z, z), Qt.AlignCenter, BUCHSTABEN[kennung])
    else:
        QSvgRenderer(str(zeichen_datei(ZEICHEN[kennung]))).render(gp, QRectF(0, 0, z, z))
    gp.setCompositionMode(QPainter.CompositionMode_SourceIn)
    fg = QLinearGradient(0, 0, z, z)
    fg.setColorAt(0, QColor("#5aa0e6"))
    fg.setColorAt(1, QColor("#ff8a1f"))
    gp.fillRect(0, 0, z, z, fg)
    gp.end()
    p.drawImage(int((g - z) / 2), int((g - z) / 2), glyph)
    p.end()
    return bild


def main():
    QGuiApplication(sys.argv)
    for kennung in [*ZEICHEN, *BUCHSTABEN]:
        for g in (48, 64, 128, 256):
            ziel = WURZEL / f"overlay/usr/share/icons/hicolor/{g}x{g}/apps/visualdeath-{kennung}.png"
            ziel.parent.mkdir(parents=True, exist_ok=True)
            zeichnen(kennung, g).save(str(ziel))
    print(len(ZEICHEN) + len(BUCHSTABEN), "Symbole geschrieben")


if __name__ == "__main__":
    main()
