#!/usr/bin/env python3
"""Erzeugt die Marke von Visual Death Office: Startbild (Pinguin), Logos, Fenster- und Dateisymbole.

Aufruf (mit PySide6, z. B. ~/Dev/fm/venv/bin/python): tools/office_marke.py
Schreibt unter overlay/usr/share/itlab/office/marke/ den Baum, den `itlab-office-einrichten` über die Dateien von LibreOffice legt
(Pfade ab Wurzel: usr/lib/libreoffice/program/intro.png, usr/share/icons/hicolor/…)."""
import base64
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen  # noqa: E402

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "tools"))
import symbole_zeichnen as sz  # noqa: E402

PINGUIN = Path.home() / "Dev/visual-death-mail/vdmail/assets/splash_pinguin.jpg"   # derselbe Pinguin wie im Startbild von Visual Death Mail
ZIEL = WURZEL / "overlay/usr/share/itlab/office/marke"
LO = "usr/lib/libreoffice/program"
HICOLOR = "usr/share/icons/hicolor"
HELL, ORANGE, DUNKEL, RAND = QColor("#e7e8ec"), QColor("#ff9a2e"), QColor("#14161c"), QColor("#2f3340")
# Symbole von LibreOffice → unsere Kachel
APPS = {"writer": "writer", "calc": "calc", "impress": "impress", "draw": "draw", "math": "math", "base": "base",
        "startcenter": "office", "main": "office", "chart": "calc"}
MIME = {"writer": ["text", "text-template", "oasis-text", "oasis-text-template", "oasis-master-document", "oasis-web", "oasis-web-template"],
        "calc": ["spreadsheet", "spreadsheet-template", "oasis-spreadsheet", "oasis-spreadsheet-template"],
        "impress": ["presentation", "presentation-template", "oasis-presentation", "oasis-presentation-template"],
        "draw": ["oasis-drawing", "oasis-drawing-template"], "math": ["oasis-formula"], "base": ["oasis-database"],
        "office": ["oasis-empty", "extension"]}
GROESSEN = (16, 24, 32, 48, 64, 128, 256, 512)


def speichern(bild: QImage, pfad: Path):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    assert bild.save(str(pfad), "PNG"), pfad


def png_bytes(bild: QImage) -> bytes:
    daten = QByteArray()
    puffer = QBuffer(daten)
    puffer.open(QIODevice.OpenModeFlag.WriteOnly)
    bild.save(puffer, "PNG")
    puffer.close()
    return bytes(daten)


def svg_mit_bild(bild: QImage, breite: float, hoehe: float, einheit: str = "") -> str:
    b64 = base64.b64encode(png_bytes(bild)).decode()
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{breite}{einheit}" height="{hoehe}{einheit}" '
            f'viewBox="0 0 {bild.width()} {bild.height()}"><image width="{bild.width()}" height="{bild.height()}" xlink:href="data:image/png;base64,{b64}"/></svg>\n')


def startbild(faktor: int) -> QImage:
    """644×199 (mal Faktor): links Name, unten die Fortschrittsleiste von LibreOffice (Lage in sofficerc), rechts der Pinguin."""
    w, h = 644 * faktor, 199 * faktor
    bild = QImage(w, h, QImage.Format.Format_ARGB32)
    bild.fill(Qt.GlobalColor.transparent)
    p = QPainter(bild)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform | QPainter.RenderHint.TextAntialiasing)
    p.scale(faktor, faktor)
    form = QPainterPath()
    form.addRoundedRect(QRectF(0, 0, 644, 199).adjusted(1, 1, -1, -1), 14, 14)
    p.fillPath(form, DUNKEL)
    p.save()
    p.setClipPath(form)
    foto = QImage(str(PINGUIN))
    spalte = QRectF(330, 0, 314, 199)
    quelle_b = 552.0
    quelle_h = quelle_b * spalte.height() / spalte.width()
    p.drawImage(spalte, foto, QRectF(30, 8, quelle_b, quelle_h))
    verlauf = QLinearGradient(330, 0, 450, 0)
    verlauf.setColorAt(0, QColor(20, 22, 28, 255))
    verlauf.setColorAt(1, QColor(20, 22, 28, 0))
    p.fillRect(QRectF(330, 0, 120, 199), verlauf)
    p.restore()
    p.setPen(QPen(RAND, 1))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(form)
    f = QFont()
    f.setBold(True)
    f.setPixelSize(36)
    p.setFont(f)
    p.setPen(HELL)
    p.drawText(QRectF(30, 22, 320, 46), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Visual Death")
    p.setPen(ORANGE)
    p.drawText(QRectF(30, 62, 320, 46), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Office")
    f.setBold(False)
    f.setPixelSize(14)
    p.setFont(f)
    p.setPen(QColor("#9a9eab"))
    p.drawText(QRectF(32, 108, 320, 22), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Schreiben · Rechnen · Präsentieren")
    p.end()
    return bild


def wortmarke(dunkel_auf_hell: bool) -> QImage:
    """Der Schriftzug oben im Startcenter (Seitenverhältnis wie das alte Logo, 9144 : 1892), mit kleinem Pinguin-Kopf."""
    w, h = 1383, 286
    bild = QImage(w, h, QImage.Format.Format_ARGB32)
    bild.fill(Qt.GlobalColor.transparent)
    p = QPainter(bild)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform | QPainter.RenderHint.TextAntialiasing)
    foto = QImage(str(PINGUIN))
    kopf = QRectF(0, 0, 286, 286)
    pfad = QPainterPath()
    pfad.addRoundedRect(kopf, 56, 56)
    p.save()
    p.setClipPath(pfad)
    p.drawImage(kopf, foto, QRectF(95, 20, 330, 330))
    p.restore()
    f = QFont()
    f.setBold(True)
    f.setPixelSize(170)
    p.setFont(f)
    zeile = QRectF(340, 0, w - 340, h)
    text1 = "Visual Death "
    p.setPen(QColor("#20232b") if dunkel_auf_hell else HELL)
    p.drawText(zeile, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text1)
    breite = p.fontMetrics().horizontalAdvance(text1)
    p.setPen(QColor("#e8791a") if dunkel_auf_hell else ORANGE)
    p.drawText(QRectF(340 + breite, 0, w, h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Office")
    p.end()
    return bild


def info_bild() -> QImage:
    """Das Bild im Info-Dialog (Seitenverhältnis wie vorher 372,7 : 354,7)."""
    w, h = 746, 710
    bild = QImage(w, h, QImage.Format.Format_ARGB32)
    bild.fill(Qt.GlobalColor.transparent)
    p = QPainter(bild)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform | QPainter.RenderHint.TextAntialiasing)
    form = QPainterPath()
    form.addRoundedRect(QRectF(0, 0, w, h), 40, 40)
    p.fillPath(form, DUNKEL)
    p.save()
    p.setClipPath(form)
    foto = QImage(str(PINGUIN))
    p.drawImage(QRectF(0, 0, w, h * 0.78), foto, QRectF(20, 10, 540, 540 * (h * 0.78) / w))
    p.restore()
    f = QFont()
    f.setBold(True)
    f.setPixelSize(64)
    p.setFont(f)
    p.setPen(HELL)
    p.drawText(QRectF(36, h * 0.78, w, h * 0.22), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Visual Death ")
    breite = p.fontMetrics().horizontalAdvance("Visual Death ")
    p.setPen(ORANGE)
    p.drawText(QRectF(36 + breite, h * 0.78, w, h * 0.22), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Office")
    p.end()
    return bild


def main():
    QGuiApplication(sys.argv)
    if not PINGUIN.is_file():
        sys.exit(f"Pinguin fehlt: {PINGUIN}")
    speichern(startbild(1), ZIEL / LO / "intro.png")
    speichern(startbild(2), ZIEL / LO / "intro-highres.png")
    hell, dunkel = wortmarke(True), wortmarke(False)
    for name, bild in (("logo.svg", hell), ("logo-sc.svg", hell), ("logo_inverted.svg", dunkel), ("logo-sc_inverted.svg", dunkel)):
        ziel = ZIEL / LO / "shell" / name
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_text(svg_mit_bild(bild, 345.611, 71.5), encoding="utf-8")
    (ZIEL / LO / "shell/about.svg").write_text(svg_mit_bild(info_bild(), 372.72406, 354.72815, "mm"), encoding="utf-8")
    kachel = sz.zeichnen("office", 200)
    speichern(kachel, ZIEL / LO / "shell/donate1.png")
    speichern(sz.zeichnen("office", 150), ZIEL / LO / "shell/donate2.png")
    for g in GROESSEN:
        for lo, vd in APPS.items():
            speichern(sz.zeichnen(vd, g), ZIEL / HICOLOR / f"{g}x{g}/apps/libreoffice-{lo}.png")
        for vd, namen in MIME.items():
            bild = sz.zeichnen(vd, g)
            for n in namen:
                speichern(bild, ZIEL / HICOLOR / f"{g}x{g}/mimetypes/libreoffice-{n}.png")
    for lo in ("base", "basic", "calc", "chart", "draw", "impress", "main", "math"):   # Vektor-Fassungen, die LibreOffice sonst vorzieht
        vd = {"basic": "base", "chart": "calc"}.get(lo, lo if lo != "main" else "office")
        (ZIEL / HICOLOR / "scalable/apps").mkdir(parents=True, exist_ok=True)
        (ZIEL / HICOLOR / f"scalable/apps/libreoffice-{lo}.svg").write_text(svg_mit_bild(sz.zeichnen(vd, 256), 256, 256), encoding="utf-8")
    print("Marke geschrieben:", ZIEL, sum(1 for _ in ZIEL.rglob("*") if _.is_file()), "Dateien")


if __name__ == "__main__":
    main()
