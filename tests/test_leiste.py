"""Leiste: Tux als Startknopf, Visual-Death-Uhr statt der Standarduhr."""
import json
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
BIN = WURZEL / "overlay/usr/local/bin"
UHR = WURZEL / "overlay/usr/share/plasma/plasmoids/eu.visualdeath.uhr"


def test_tux_symbole_in_allen_groessen_mit_durchsichtigem_rand():
    bild = pytest.importorskip("PIL.Image")
    for g in (16, 22, 24, 32, 48, 64, 128, 256):
        datei = WURZEL / f"overlay/usr/share/icons/hicolor/{g}x{g}/apps/visualdeath-start.png"
        with bild.open(datei) as im:
            assert im.size == (g, g) and im.mode == "RGBA", datei
            assert im.getpixel((0, 0))[3] == 0, datei              # Ecke durchsichtig: der Hintergrund ist weg
            assert im.getpixel((g // 2, g // 2))[3] == 255, datei  # Mitte (Tux) deckend


def test_uhr_blau_und_orange_wie_der_pager():
    qml = (UHR / "contents/ui/main.qml").read_text()
    pager = (WURZEL / "overlay/usr/share/plasma/plasmoids/eu.visualdeath.pager/contents/ui/main.qml").read_text()
    for farbe in ('"#2f7df6"', '"#ff8a1f"'):
        assert farbe in qml and farbe in pager
    assert "color: root.blau" in qml and "color: root.orange" in qml
    meta = json.loads((UHR / "metadata.json").read_text())
    assert meta["KPlugin"]["Id"] == "eu.visualdeath.uhr" and meta["KPackageStructure"] == "Plasma/Applet"


def test_neue_leiste_nutzt_tux_und_die_uhr():
    look = (BIN / "itlab-look").read_text()
    assert 'addWidget("eu.visualdeath.start")' in look and "eu.visualdeath.uhr" in look and "digitalclock" not in look and "kickoff" not in look


def test_bestehende_leiste_wird_einmalig_umgestellt():
    s = (BIN / "itlab-leiste").read_text()
    assert "itlab-leiste-v2" in s and 'addWidget("eu.visualdeath.start")' in s and "--zurueck" in s
    assert "org.kde.plasma.digitalclock" in s and 'addWidget("eu.visualdeath.uhr")' in s
    assert (WURZEL / "overlay/etc/xdg/autostart/itlab-leiste.desktop").read_text().count("itlab-leiste") >= 1


def test_startmenue_plasmoid_ist_vollstaendig():
    start = WURZEL / "overlay/usr/share/plasma/plasmoids/eu.visualdeath.start"
    meta = json.loads((start / "metadata.json").read_text())
    assert meta["KPlugin"]["Id"] == "eu.visualdeath.start" and meta["KPackageStructure"] == "Plasma/Applet"
    # Meta-Taste findet es nur als Startmenü-Widget
    assert meta["X-Plasma-Provides"] == ["org.kde.plasma.launchermenu"] and meta["KPlugin"]["Category"] == "Application Launchers"
    qml = (start / "contents/ui/main.qml").read_text()
    # ohne Vollansicht zeigt Plasma die Schaltfläche in der Leiste nicht, ohne Höhe ebenfalls nicht (beides kostete Stunden)
    assert "fullRepresentation:" in qml and "implicitHeight: Kirigami.Units.iconSizes.medium" in qml
    for farbe in ("#2f7df6", "#ff8a1f"):
        assert farbe in qml
    assert "DashboardWindow" in qml and "RunnerModel" in qml and "SimpleFavoritesModel" in qml and "SystemModel" in qml
    assert "testTimer" not in qml and "console." not in qml
    assert (start / "contents/config/main.xml").is_file()


def test_alles_kommt_per_update_mit():
    skript = (BIN / "itlab-aktualisieren").read_text()
    raum = {"__name__": "aktualisieren"}
    exec(compile(skript, "itlab-aktualisieren", "exec"), raum)
    geholt = {str(n) for _, n in raum["dateien"](WURZEL)}
    for soll in ("usr/share/plasma/plasmoids/eu.visualdeath.uhr/contents/ui/main.qml", "usr/share/plasma/plasmoids/eu.visualdeath.start/contents/ui/main.qml", "usr/share/icons/hicolor/32x32/apps/visualdeath-start.png",
                 "usr/local/bin/itlab-leiste", "etc/xdg/autostart/itlab-leiste.desktop", "usr/share/doc/visualdeath/Tux-Urheber.txt"):
        assert soll in geholt, soll
