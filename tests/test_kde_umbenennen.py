"""KDE-Programme bekommen Visual-Death-Namen und -Symbole; Originale bleiben, eigene Dateien des Benutzers auch."""
import importlib.machinery
import importlib.util
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
lader = importlib.machinery.SourceFileLoader("kde", str(WURZEL / "overlay/usr/local/bin/itlab-kde-umbenennen"))
kde = importlib.util.module_from_spec(importlib.util.spec_from_loader("kde", lader))
lader.exec_module(kde)

DOLPHIN = """[Desktop Entry]
Name=Dolphin
Name[de]=Dolphin
GenericName=File Manager
GenericName[de]=Dateiverwaltung
Icon=org.kde.dolphin
Exec=dolphin %u
Comment=Manage your files

[Desktop Action new-window]
Name=Open a New Window
Icon=window-new
Exec=dolphin --new-window
"""


@pytest.fixture
def ordner(tmp_path):
    q, z = tmp_path / "q", tmp_path / "z"
    q.mkdir()
    (q / "org.kde.dolphin.desktop").write_text(DOLPHIN)
    (q / "org.kde.kwrite.desktop").write_text(DOLPHIN.replace("Dolphin", "KWrite"))
    return q, z


def test_name_und_symbol_ersetzt_aktionen_bleiben(ordner):
    q, z = ordner
    assert sorted(kde.anwenden(q, z)) == ["org.kde.dolphin.desktop", "org.kde.kwrite.desktop"]
    text = (z / "org.kde.dolphin.desktop").read_text()
    assert text.startswith(kde.MARKE)
    assert "Name=Visual Death Dateien" in text and "Name[de]=Visual Death Dateien" in text and "Icon=visualdeath-dateien" in text
    assert "Dolphin\n" not in text.split("[Desktop Action")[0] and "GenericName" not in text
    assert "Exec=dolphin %u" in text and "[Desktop Action new-window]" in text and "Icon=window-new" in text  # Aktion unberührt


def test_ueberfluessiges_wird_ausgeblendet(ordner):
    q, z = ordner
    kde.anwenden(q, z)
    k = (z / "org.kde.kwrite.desktop").read_text()
    assert "NoDisplay=true" in k and "Name=Visual Death" not in k


def test_eigene_datei_des_benutzers_bleibt(ordner):
    q, z = ordner
    z.mkdir()
    (z / "org.kde.dolphin.desktop").write_text("[Desktop Entry]\nName=Mein Dolphin\n")
    assert "org.kde.dolphin.desktop" not in kde.anwenden(q, z)
    assert (z / "org.kde.dolphin.desktop").read_text() == "[Desktop Entry]\nName=Mein Dolphin\n"


def test_fehlende_programme_werden_uebersprungen_und_zurueck_klappt(ordner):
    q, z = ordner
    kde.anwenden(q, z)
    assert not (z / "org.kde.konsole.desktop").exists()
    assert sorted(kde.zuruecksetzen(z)) == ["org.kde.dolphin.desktop", "org.kde.kwrite.desktop"]
    assert list(z.iterdir()) == []


def test_zweiter_lauf_ueberschreibt_die_eigene_kopie(ordner):
    q, z = ordner
    kde.anwenden(q, z)
    (q / "org.kde.dolphin.desktop").write_text(DOLPHIN.replace("Manage your files", "Neu"))
    kde.anwenden(q, z)
    assert "Comment=Neu" in (z / "org.kde.dolphin.desktop").read_text()


def test_jedes_symbol_der_tabelle_gibt_es():
    for eintrag in kde.TABELLE.values():
        if eintrag == kde.VERSTECKT:
            continue
        for g in (48, 64, 128, 256):
            assert (WURZEL / f"overlay/usr/share/icons/hicolor/{g}x{g}/apps/visualdeath-{eintrag[1]}.png").is_file(), eintrag


def test_hook_und_skript_kommen_per_update_mit():
    skript = (WURZEL / "overlay/usr/local/bin/itlab-aktualisieren").read_text()
    raum = {"__name__": "aktualisieren"}
    exec(compile(skript, "itlab-aktualisieren", "exec"), raum)
    geholt = {str(n) for _, n in raum["dateien"](WURZEL)}
    assert {"usr/local/bin/itlab-kde-umbenennen", "etc/pacman.d/hooks/visualdeath-kde.hook"} <= geholt
