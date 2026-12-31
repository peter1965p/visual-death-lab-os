#!/usr/bin/env python3
"""Globale Designs „Visual Death“ (dunkel und hell) samt Vorschaubildern für die Systemeinstellungen."""
import configparser
import json
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QGuiApplication, QImage, QPainter

O = Path(__file__).resolve().parent.parent / "overlay/usr/share"
DESIGNS = (("eu.visualdeath.desktop", "VD Dunkel", "ITLabDunkel"), ("eu.visualdeath.light", "VD Hell", "ITLabHell"))


def vorschau(farben: configparser.ConfigParser, breite: int, hoehe: int) -> QImage:
    def f(gruppe, name):
        return QColor(*map(int, farben[gruppe][name].split(",")))

    bild = QImage(breite, hoehe, QImage.Format.Format_RGB32)
    m = QPainter(bild)
    m.setRenderHint(QPainter.RenderHint.Antialiasing)
    m.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    m.drawImage(QRectF(0, 0, breite, hoehe), QImage(str(O / "wallpapers/ITLab.png")))
    m.scale(breite / 600, hoehe / 337)
    m.setPen(Qt.PenStyle.NoPen)

    def kasten(x, y, b, h, farbe, rund=6):
        m.setBrush(QColor(farbe))
        m.drawRoundedRect(QRectF(x, y, b, h), rund, rund)

    for x, y, b, h, rahmen in ((60, 40, 320, 200, "#5aa0e6"), (230, 90, 310, 190, "#f5a623")):
        kasten(x - 2, y - 2, b + 4, h + 4, rahmen, 9)
        kasten(x, y, b, h, f("Colors:Window", "BackgroundNormal"), 8)
        kasten(x + 82, y + 30, b - 92, h - 40, f("Colors:View", "BackgroundNormal"))
        kasten(x + 8, y + 36, 66, 14, f("Colors:Selection", "BackgroundNormal"), 4)
        for i in range(1, 6):
            kasten(x + 12, y + 38 + i * 22, 52, 6, f("Colors:Window", "ForegroundInactive"), 3)
        for i in range(5):
            kasten(x + 96, y + 46 + i * 26, (b - 130) * (1 - i % 3 * 0.18), 8, f("Colors:View", "ForegroundNormal"), 4)
        for i, farbe in enumerate(("#5aa0e6", "#5aa0e6", "#f5a623")):
            kasten(x + b - 54 + i * 16, y + 10, 10, 10, farbe, 5)
    kasten(12, 304, 576, 24, f("Colors:Header", "BackgroundNormal"), 8)
    for i in range(8):
        kasten(22 + i * 24, 309, 14, 14, "#f5a623" if i == 0 else "#5aa0e6", 4)
    m.end()
    return bild


def main():
    app = QGuiApplication.instance() or QGuiApplication([])
    for kennung, name, schema in DESIGNS:
        ziel = O / "plasma/look-and-feel" / kennung
        (ziel / "contents/previews").mkdir(parents=True, exist_ok=True)
        farben = configparser.ConfigParser(interpolation=None)
        farben.optionxform = str
        farben.read(O / "color-schemes" / f"{schema}.colors")
        (ziel / "metadata.json").write_text(json.dumps(
            {"KPackageStructure": "Plasma/LookAndFeel", "KPlugin": {"Id": kennung, "Name": name, "Version": "1.0"}}, indent=2) + "\n")
        (ziel / "contents/defaults").write_text(
            f"[kdeglobals][KDE]\nwidgetStyle=Breeze\n\n[kdeglobals][General]\nColorScheme={schema}\n\n"
            "[kdeglobals][Icons]\nTheme=visualdeath\n\n[plasmarc][Theme]\nname=visualdeath\n\n"
            "[kwinrc][org.kde.kdecoration2]\nlibrary=org.kde.kwin.aurorae.v2\ntheme=__aurorae__svg__VisualDeath\n\n"
            "[ksplashrc][KSplash]\nTheme=eu.visualdeath.splash\n")
        vorschau(farben, 600, 337).save(str(ziel / "contents/previews/preview.png"))
        vorschau(farben, 1920, 1080).save(str(ziel / "contents/previews/fullscreenpreview.jpg"), quality=88)


if __name__ == "__main__":
    main()
