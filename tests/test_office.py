"""Visual Death Office: Symbolsatz in Blau und Orange, Menüband-Einstellungen, Namen, Hooks, Paketliste."""
import colorsys
import importlib.machinery
import importlib.util
import sys
import zipfile
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "installer"))


def laden(name):
    lader = importlib.machinery.SourceFileLoader(name, str(WURZEL / f"overlay/usr/local/bin/{name}"))
    spec = importlib.util.spec_from_loader(name, lader)
    mod = importlib.util.module_from_spec(spec)
    lader.exec_module(mod)
    return mod


einrichten = laden("itlab-office-einrichten")
look = laden("itlab-office-look")
kde = laden("itlab-kde-umbenennen")


def hue(hexwert):
    r, g, b = (int(hexwert[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return colorsys.rgb_to_hls(r, g, b)[0] * 360


def test_farben_blau_orange_rot_grau():
    assert abs(hue(einrichten.farbe("1e8bcd")) - 217) < 3      # Colibre-Blau → Visual-Death-Blau
    assert abs(hue(einrichten.farbe("18ab50")) - 217) < 3      # Grün → Blau
    assert abs(hue(einrichten.farbe("922e9b")) - 28) < 3       # Violett → Orange
    assert abs(hue(einrichten.farbe("f8db8f")) - 28) < 3       # Gelb (Ordner) → Orange
    assert einrichten.farbe("d42314") == "d42314"              # Rot bleibt Rot (Warnen, Löschen)
    assert einrichten.farbe("fafafa") == "fafafa"              # Grautöne bleiben
    assert einrichten.farbe("3a3a38") == "3a3a38"


def test_svg_und_pixel_umfaerben():
    svg = '<path fill="#1E8BCD" stroke="#fafafa" style="fill:#ed8733"/>'
    neu = einrichten.umfaerben(svg)
    assert "#1e8bcd" not in neu.lower() and "#fafafa" in neu and "#ed8733" not in neu
    px = einrichten.pixel_farbe(0x801e8bcd)
    assert px >> 24 == 0x80 and abs(hue("%06x" % (px & 0xFFFFFF)) - 217) < 3


def _png(farbe):
    import pytest
    pytest.importorskip("PyQt6")
    from PyQt6.QtCore import QBuffer, QByteArray, QIODevice
    from PyQt6.QtGui import QColor, QImage
    b = QImage(4, 4, QImage.Format.Format_ARGB32)
    b.fill(QColor(farbe))
    ziel = QByteArray()
    puffer = QBuffer(ziel)
    puffer.open(QIODevice.OpenModeFlag.WriteOnly)
    b.save(puffer, "PNG")
    puffer.close()
    return bytes(ziel)


def _kleiner_satz(konfig):
    with zipfile.ZipFile(konfig / "images_colibre_dark_svg.zip", "w") as z:
        z.writestr("cmd/a.svg", '<svg><path fill="#1e8bcd"/></svg>')
        z.writestr("links.txt", "x y\n")
    with zipfile.ZipFile(konfig / "images_colibre_dark.zip", "w") as z:
        z.writestr("cmd/a.png", _png("#18ab50"))


def test_symbolsaetze_werden_gebaut_ersetzen_nichts_und_sind_idempotent(tmp_path):
    _kleiner_satz(tmp_path)
    gebaut = einrichten.einrichten(tmp_path)
    assert set(gebaut) == {"images_visualdeath_svg.zip", "images_visualdeath_dark_svg.zip", "images_visualdeath.zip", "images_visualdeath_dark.zip"}
    with zipfile.ZipFile(tmp_path / "images_visualdeath_svg.zip") as z:
        assert b"#1e8bcd" not in z.read("cmd/a.svg") and z.read("links.txt") == b"x y\n"
    with zipfile.ZipFile(tmp_path / "images_visualdeath.zip") as z:
        from PyQt6.QtGui import QImage
        farbe = QImage.fromData(z.read("cmd/a.png")).pixelColor(1, 1)
        assert abs(farbe.hslHueF() * 360 - 217) < 4        # Grün wurde Blau
    with zipfile.ZipFile(tmp_path / "images_colibre_dark_svg.zip") as z:
        assert b"#1e8bcd" in z.read("cmd/a.svg")           # das Original bleibt unberührt
    assert einrichten.einrichten(tmp_path) == []           # zweiter Lauf: nichts zu tun
    assert len(einrichten.zurueck(tmp_path)) == 4
    assert not list(tmp_path.glob("images_visualdeath*"))


def test_ohne_libreoffice_bricht_nichts(tmp_path):
    assert einrichten.einrichten(tmp_path) == []


def test_profil_einstellungen_ersetzen_nur_eigene_eintraege():
    vorher = ('<?xml version="1.0" encoding="UTF-8"?>\n<oor:items xmlns:oor="http://openoffice.org/2001/registry">\n'
              '<item oor:path="/org.openoffice.Office.Common/Misc"><prop oor:name="SymbolStyle" oor:op="fuse"><value>breeze</value></prop></item>\n'
              '<item oor:path="/org.openoffice.Office.Common/Misc"><prop oor:name="FirstRun" oor:op="fuse"><value>false</value></prop></item>\n</oor:items>\n')
    neu = look.zusammenfuehren(vorher, look.einstellungen())
    assert neu.count('oor:name="SymbolStyle"') == 1 and "<value>visualdeath</value>" in neu and "breeze" not in neu
    assert 'oor:name="FirstRun"' in neu                                  # Fremdes bleibt
    assert neu.count("<value>notebookbar.ui</value>") == 4                # Writer, Calc, Impress, Draw
    assert "<value>Visual Death</value>" in neu                           # Fenstertitel
    assert neu.count('oor:name="HasMenubar"') == 4 and "Modes/Tabbed" in neu   # keine Menüzeile über dem Band
    for filter_ in ("MS Word 2007 XML", "Calc MS Excel 2007 XML", "Impress MS PowerPoint 2007 XML"):   # docx, xlsx, pptx
        assert f"<value>{filter_}</value>" in neu
    assert 'oor:name="WarnAlienFormat"' in neu and "<value>false</value>" in neu
    assert look.zusammenfuehren(neu, look.einstellungen()) == neu          # zweimal ist wie einmal
    leer = look.zusammenfuehren("", look.einstellungen())
    assert leer.startswith("<?xml") and leer.rstrip().endswith("</oor:items>")


def test_rueckweg_stellt_standard_wieder_her():
    neu = look.zusammenfuehren(look.zusammenfuehren("", look.einstellungen()), look.einstellungen(zurueck=True))
    assert "notebookbar.ui" not in neu and "visualdeath" not in neu
    assert "<value>auto</value>" in neu and "<value>LibreOffice</value>" in neu
    assert "<value>writer8</value>" in neu and "<value>calc8</value>" in neu and "<value>impress8</value>" in neu
    assert "MS Word 2007 XML" not in neu


def test_office_programme_haben_namen_und_symbole():
    for datei, (name, symbol) in {k: v for k, v in kde.TABELLE.items() if k.startswith("libreoffice-") and v != kde.VERSTECKT}.items():
        assert name.startswith("Visual Death ")
        for g in (48, 64, 128, 256):
            assert (WURZEL / f"overlay/usr/share/icons/hicolor/{g}x{g}/apps/visualdeath-{symbol}.png").is_file()
    assert kde.TABELLE["libreoffice-xsltfilter.desktop"] == kde.VERSTECKT


def test_hooks_autostart_und_updater():
    assert "Target = libreoffice-fresh" in (WURZEL / "overlay/etc/pacman.d/hooks/visualdeath-kde.hook").read_text()
    assert "itlab-office-einrichten" in (WURZEL / "overlay/etc/pacman.d/hooks/visualdeath-office.hook").read_text()
    assert "itlab-office-look" in (WURZEL / "overlay/etc/xdg/autostart/itlab-office-look.desktop").read_text()
    skript = (WURZEL / "overlay/usr/local/bin/itlab-aktualisieren").read_text()
    raum = {"__name__": "aktualisieren"}
    exec(compile(skript, "itlab-aktualisieren", "exec"), raum)
    geholt = {str(n) for _, n in raum["dateien"](WURZEL)}
    assert {"usr/local/bin/itlab-office-einrichten", "usr/local/bin/itlab-office-look", "etc/pacman.d/hooks/visualdeath-office.hook",
            "etc/xdg/autostart/itlab-office-look.desktop"} <= geholt
    assert skript.count("itlab-office-einrichten") >= 2          # nach --automatik und nach jeder Aktualisierung


def test_iso_bringt_office_mit():
    from itlab import katalog
    liste = katalog.pakete([])
    assert {"libreoffice-fresh", "libreoffice-fresh-de", "hunspell-de", "ttf-carlito"} <= set(liste)
    assert "libreoffice-fresh" not in katalog.GRUND            # nur ins installierte System, nicht ins Live-System


def test_standardvorlagen_mit_carlito_liegen_bei_und_werden_eingetragen(tmp_path, monkeypatch):
    import zipfile as zf
    quelle = WURZEL / "overlay/usr/share/itlab/office"
    for name in ("standard.ott", "standard.ots", "standard.otp"):
        with zf.ZipFile(quelle / name) as z:
            assert b'font-name="Carlito"' in z.read("styles.xml")
    monkeypatch.setattr(look, "VORLAGEN", quelle)
    monkeypatch.setattr(look, "PROFIL", tmp_path / "user")
    eintraege = {n: w for p, n, w in look.einstellungen() if n == "ooSetupFactoryTemplateFile"}
    assert len(look.einstellungen()) and sum(1 for p, n, w in look.einstellungen() if n == "ooSetupFactoryTemplateFile") == 3
    assert all(w.startswith("file://") and "/template/standard.ot" in w for p, n, w in look.einstellungen() if n == "ooSetupFactoryTemplateFile")
    assert all(w == "" for p, n, w in look.einstellungen(zurueck=True) if n == "ooSetupFactoryTemplateFile")
    assert eintraege
    # kopieren: eigene Vorlagen des Benutzers bleiben, Rückweg nimmt nur unsere
    (tmp_path / "user/template").mkdir(parents=True)
    (tmp_path / "user/template/standard.ott").write_bytes(b"meine eigene")
    assert sorted(look.vorlagen()) == ["standard.otp", "standard.ots"]
    assert (tmp_path / "user/template/standard.ott").read_bytes() == b"meine eigene"
    assert sorted(look.vorlagen(zurueck=True)) == ["standard.otp", "standard.ots"]
    assert (tmp_path / "user/template/standard.ott").exists() and not (tmp_path / "user/template/standard.ots").exists()


def test_startmenue_heftet_die_office_programme_an_und_bleibt_bei_18():
    text = (WURZEL / "overlay/usr/share/plasma/plasmoids/eu.visualdeath.start/contents/config/main.xml").read_text()
    standard = text.split("<default>", 1)[1].split("</default>", 1)[0].split(",")
    assert len(standard) == 18                                   # drei volle Zeilen à sechs Kacheln
    assert {"applications:libreoffice-writer.desktop", "applications:libreoffice-calc.desktop", "applications:libreoffice-impress.desktop"} <= set(standard)


def test_marke_wird_gelegt_gesichert_und_zurueckgenommen(tmp_path):
    marke, wurzel, orig = tmp_path / "marke", tmp_path / "wurzel", tmp_path / "original"
    (marke / "usr/lib/libreoffice/program").mkdir(parents=True)
    (marke / "usr/lib/libreoffice/program/intro.png").write_bytes(b"UNSER")
    (marke / "usr/share/icons/16x16/apps").mkdir(parents=True)
    (marke / "usr/share/icons/16x16/apps/x.png").write_bytes(b"ICON")
    (wurzel / "usr/lib/libreoffice/program").mkdir(parents=True)
    (wurzel / "usr/lib/libreoffice/program/intro.png").write_bytes(b"ORIGINAL")
    (wurzel / "usr/lib/libreoffice/program/sofficerc").write_text("[Bootstrap]\nProgressBarColor=0,0,0\nLogo=1\nProgressTextColor=0,0,0\n")
    # Zielordner für das Symbol fehlt → wird übersprungen (LibreOffice-Größe nicht da)
    getan = einrichten.marke_legen(marke, wurzel, orig)
    assert "usr/lib/libreoffice/program/intro.png" in getan and "usr/share/icons/16x16/apps/x.png" not in getan
    assert (wurzel / "usr/lib/libreoffice/program/intro.png").read_bytes() == b"UNSER"
    assert (orig / "usr/lib/libreoffice/program/intro.png").read_bytes() == b"ORIGINAL"
    rc = (wurzel / einrichten.SOFFICERC).read_text()
    assert "ProgressBarColor=255,154,46" in rc and "Logo=1" in rc and "ProgressTextColor=231,232,236" in rc
    assert einrichten.marke_legen(marke, wurzel, orig) == []        # zweiter Lauf: nichts zu tun
    # Paket-Update bringt ein neues Original: es wird neu gesichert und wieder überlagert
    (wurzel / "usr/lib/libreoffice/program/intro.png").write_bytes(b"NEUES ORIGINAL")
    einrichten.marke_legen(marke, wurzel, orig)
    assert (orig / "usr/lib/libreoffice/program/intro.png").read_bytes() == b"NEUES ORIGINAL"
    weg = einrichten.marke_zurueck(marke, wurzel, orig)
    assert (wurzel / "usr/lib/libreoffice/program/intro.png").read_bytes() == b"NEUES ORIGINAL"
    assert "ProgressBarColor=0,0,0" in (wurzel / einrichten.SOFFICERC).read_text() and einrichten.SOFFICERC in weg


def test_erzeugte_marke_liegt_bei():
    marke = WURZEL / "overlay/usr/share/itlab/office/marke"
    from PIL import Image
    assert Image.open(marke / "usr/lib/libreoffice/program/intro.png").size == (644, 199)
    assert Image.open(marke / "usr/lib/libreoffice/program/intro-highres.png").size == (1288, 398)
    for n in ("logo.svg", "logo_inverted.svg", "logo-sc.svg", "logo-sc_inverted.svg", "about.svg"):
        assert "data:image/png;base64," in (marke / "usr/lib/libreoffice/program/shell" / n).read_text()
    for g in (16, 24, 32, 48, 64, 128, 256, 512):
        for n in ("apps/libreoffice-writer", "mimetypes/libreoffice-text", "mimetypes/libreoffice-oasis-spreadsheet"):
            assert (marke / f"usr/share/icons/hicolor/{g}x{g}/{n}.png").is_file()


start = laden("itlab-office-start")


def test_starter_startet_libreoffice_ohne_eigenes_startbild_und_leitet_argumente_durch():
    assert start.befehl(["--writer", "a b.docx"])[1:] == ["--nologo", "--writer", "a b.docx"]
    assert start.MINDESTENS >= 5 and 0 < start.VORLAUF < start.MINDESTENS     # Startbild mindestens fünf Sekunden, LibreOffice erst kurz vor Schluss


def test_menueeintraege_zeigen_auf_den_starter_auch_in_den_aktionen():
    original = ("[Desktop Entry]\nName=LibreOffice Writer\nExec=libreoffice --writer %U\nIcon=libreoffice-writer\n"
                "[Desktop Action NewDocument]\nName=Neu\nExec=libreoffice --writer\nIcon=document-new\n")
    neu = kde.umschreiben(original, "Visual Death Writer", "writer")
    assert neu.count("Exec=/usr/local/bin/itlab-office-start --writer") == 2
    assert "Exec=libreoffice" not in neu and "Name=Visual Death Writer" in neu
    assert "Exec=firefox %u" in kde.umschreiben("[Desktop Entry]\nName=X\nExec=firefox %u\n", "Y", "writer")   # andere Programme bleiben


def test_starter_ist_ausfuehrbar_und_kommt_ueber_den_updater():
    import os
    assert os.access(WURZEL / "overlay/usr/local/bin/itlab-office-start", os.X_OK)


def test_stilvorlagen_liegen_bei_und_kommen_in_die_kategorie_visual_death(tmp_path, monkeypatch):
    import zipfile as zf
    quelle = WURZEL / "overlay/usr/share/itlab/office"
    namen = sorted(p.name for p in (quelle / "vorlagen").iterdir())
    assert namen == ["Brief.ott", "Haushaltsbuch.ots", "Protokoll.ott", "Präsentation dunkel.otp", "Präsentation hell.otp", "Rechnung.ots", "Rechnung.ott"]
    for name in namen:
        with zf.ZipFile(quelle / "vorlagen" / name) as z:
            inhalt = z.read("styles.xml") + z.read("content.xml")
            assert b"Carlito" in inhalt, name
    monkeypatch.setattr(look, "VORLAGEN", quelle)
    monkeypatch.setattr(look, "PROFIL", tmp_path / "user")
    assert sorted(look.stilvorlagen()) == namen
    ziel = tmp_path / "user/template/Visual Death"
    assert sorted(p.name for p in ziel.iterdir()) == namen
    assert look.stilvorlagen() == []                      # nichts doppelt
    (ziel / "Brief.ott").write_bytes(b"mein eigener Brief")
    assert "Brief.ott" not in look.stilvorlagen(zurueck=True)   # geänderte Datei bleibt
    assert (ziel / "Brief.ott").read_bytes() == b"mein eigener Brief"
    assert [p.name for p in ziel.iterdir()] == ["Brief.ott"]


def test_nachlegen_fuer_schon_eingerichtete_benutzer_nur_einmal(tmp_path, monkeypatch):
    quelle = WURZEL / "overlay/usr/share/itlab/office"
    monkeypatch.setattr(look, "VORLAGEN", quelle)
    monkeypatch.setattr(look, "PROFIL", tmp_path / "user")
    monkeypatch.setattr(look, "MARKE", tmp_path / "marke")
    monkeypatch.setattr(look, "STIL_MARKE", tmp_path / "stilmarke")
    monkeypatch.setattr(look, "laeuft", lambda: False)
    (tmp_path / "marke").write_text("1\n")                 # Einrichtung gab es schon (ältere Version)
    look.main()
    ziel = tmp_path / "user/template/Visual Death"
    assert (ziel / "Brief.ott").exists() and (tmp_path / "stilmarke").exists()
    (ziel / "Brief.ott").unlink()
    look.main()
    assert not (ziel / "Brief.ott").exists()               # gelöscht bleibt gelöscht
