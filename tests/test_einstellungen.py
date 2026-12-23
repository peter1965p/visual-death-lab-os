import sys
from pathlib import Path

import pytest

W = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(W / "zentrale"))
from einstellungen_system import Einstellungen  # noqa: E402
from fehler import Fehler  # noqa: E402
from geraete import Geraete  # noqa: E402


class Befehle:
    """Antwortet nach Befehlsanfang und merkt sich alles, was ausgeführt oder geöffnet wurde."""

    def __init__(self, antworten=None):
        self.antworten, self.gelaufen, self.geoeffnet = antworten or {}, [], []

    def run(self, *befehl, gut=(0,)):
        self.gelaufen.append(befehl)
        zeile = " ".join(befehl)
        for anfang, antwort in self.antworten.items():
            if zeile.startswith(anfang):
                return antwort
        return ""


def geraete(tmp_path, antworten):
    b = Befehle(antworten)
    return Geraete(b.run, b.geoeffnet.append, tmp_path, tmp_path / "bt"), b


def test_maus_tempo_darf_negativ_sein_und_wird_nicht_als_option_gelesen(tmp_path):
    g, b = geraete(tmp_path, {
        "busctl --user get-property org.kde.KWin /org/kde/KWin/InputDevice org": 'as 1 "event2"',
        "busctl --user get-property org.kde.KWin /org/kde/KWin/InputDevice/event2": "b true"})
    g.maus_setzen("tempo", -40, "event2")
    assert b.gelaufen[-1] == ("busctl", "--user", "--", "set-property", "org.kde.KWin",
                              "/org/kde/KWin/InputDevice/event2", "org.kde.KWin.InputDevice",
                              "pointerAcceleration", "d", "-0.4")
    with pytest.raises(Fehler):
        g.maus_setzen("tempo", 0, "event9")


def test_nur_angebotene_werte(tmp_path):
    g, b = geraete(tmp_path, {})
    for was, wert in (("layout", "xx; rm"), ("pause", 5), ("systemlayout", "--help")):
        with pytest.raises(Fehler):
            g.tastatur_setzen(was, wert, "")
    with pytest.raises(Fehler):
        g.drucker_setzen("entfernen", True, "gibtsnicht")
    assert not b.geoeffnet


def test_drucker_und_suchdienst(tmp_path):
    g, b = geraete(tmp_path, {"lpstat -d": "system default destination: HP", "lpstat -p": "printer HP is idle.\n",
                              "systemctl is-active": "inactive\n"})
    assert g.drucker()["drucker"] == [{"name": "HP", "bereit": True, "druckt": False, "standard": True,
                                       "info": {}, "optionen": []}]
    assert g.drucker_suchen() == {"funde": [], "dienst": False}
    g.drucker_setzen("suchdienst", True, "")
    assert b.geoeffnet == [["pkexec", "systemctl", "enable", "--now", "avahi-daemon.service"]]


def test_bluetooth_ohne_adapter_und_ohne_dienst(tmp_path):
    g, b = geraete(tmp_path, {"systemctl is-active": "inactive\n"})
    assert g.bluetooth() == {"adapter": False, "an": False, "geraete": []}
    (tmp_path / "bt" / "hci0").mkdir(parents=True)
    assert g.bluetooth()["dienst"] is False
    assert all(befehl[0] != "bluetoothctl" for befehl in b.gelaufen)


def test_neuer_benutzer_prueft_den_namen_und_fragt_das_passwort_im_terminal(tmp_path):
    g, b = geraete(tmp_path, {})
    for schlecht in ("Root", "a b", "x;id", "root", ""):
        with pytest.raises(Fehler):
            g.benutzer_setzen("neu", "", schlecht)
    g.benutzer_setzen("neu", 'Anna "A" $(id)', "anna_test_xyz")
    befehl = b.geoeffnet[0]
    assert befehl[:4] == ["konsole", "--nofork", "--hold", "-e"]
    assert befehl[-2:] == ["anna_test_xyz", 'Anna "A" $(id)']  # nur als Argument, nie im Skripttext


def eintrag(datei: Path, inhalt: str):
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text("[Desktop Entry]\nType=Application\n" + inhalt)


def test_autostart_schaltet_nur_eigene_und_entbehrliche(tmp_path):
    heim, wurzel = tmp_path / "heim", tmp_path / "wurzel"
    eintrag(wurzel / "etc/xdg/autostart/org.kde.plasmashell.desktop", "Name=Plasma\n")
    eintrag(wurzel / "etc/xdg/autostart/blabla.desktop", "Name=Blabla\n")
    b = Befehle()
    e = Einstellungen(b.run, b.geoeffnet.append, heim, wurzel)
    e.autostart_setzen("an", False, "blabla.desktop")
    assert "Hidden=true" in (heim / ".config/autostart/blabla.desktop").read_text()
    assert not {x["id"]: x["an"] for x in e.autostart()["eintraege"]}["blabla.desktop"]
    e.autostart_setzen("an", True, "blabla.desktop")
    assert "Hidden" not in (heim / ".config/autostart/blabla.desktop").read_text()
    with pytest.raises(Fehler):
        e.autostart_setzen("an", False, "org.kde.plasmashell.desktop")
    with pytest.raises(Fehler):
        e.autostart_setzen("an", False, "../../x.desktop")


def test_standardprogramm_und_energie(tmp_path):
    eintrag(tmp_path / "w/usr/share/applications/a.desktop", "Name=Alpha\nMimeType=application/pdf;\n")
    eintrag(tmp_path / "w/usr/share/applications/b.desktop", "Name=Beta\n")
    b = Befehle({"xdg-mime query default application/pdf": "b.desktop\n"})
    e = Einstellungen(b.run, b.geoeffnet.append, tmp_path / "h", tmp_path / "w")
    pdf = next(a for a in e.programme()["arten"] if a["id"] == "pdf")
    assert pdf["wahl"] == [["b.desktop", "Beta"], ["a.desktop", "Alpha"]]
    e.programme_setzen("programm", "a.desktop", "pdf")
    assert b.gelaufen[-1] == ("xdg-mime", "default", "a.desktop", "application/pdf")
    e.energie_setzen("schlafen", 30, "")
    assert any(x[-1] == "1800" for x in b.gelaufen)
    with pytest.raises(Fehler):
        e.energie_setzen("schlafen", 7, "")


def test_tastatur_erkennt_nur_echte_tastaturen_und_liest_die_belegung(tmp_path):
    from geraete import belegung, tastaturen
    liste = tmp_path / "devices"
    liste.write_text('I: Bus=0003 Vendor=046a Product=c098 Version=0111\nN: Name="Cherry GmbH CHERRY Corded Device"\n'
                     "B: KEY=1000000000007 ff9f207ac14057ff febeffdfffefffff fffffffffffffffe\n\n"
                     'I: Bus=0019 Vendor=0000 Product=0001 Version=0000\nN: Name="Power Button"\nB: KEY=10000000000000 0\n')
    assert tastaturen(liste) == [{"name": "CHERRY Stream", "hersteller": "CHERRY STREAM", "kennung": "046a:c098"}]
    liste.write_text(liste.read_text().replace("c098", "0001"))  # Unbekanntes behält, was das Gerät meldet
    assert tastaturen(liste)[0]["name"] == "Cherry GmbH CHERRY Corded Device"
    de, us = belegung("de"), belegung("us")
    assert de["KeyY"][:2] == ["z", "Z"] and us["KeyY"][:2] == ["y", "Y"]
    assert de["KeyQ"][2] == "@" and de["KeyE"][2] == "€" and de["Quote"][0] == "ä"


def test_tastaturlampen_kommen_vom_kernel(tmp_path):
    from geraete import lampen
    for name, wert in (("input6::numlock", "1"), ("input6::capslock", "0"), ("input9::capslock", "1")):
        (tmp_path / name).mkdir()
        (tmp_path / name / "brightness").write_text(wert + "\n")
    assert lampen(tmp_path) == {"numlock": True, "capslock": True, "scrolllock": False}


def test_abgebrochenes_passwort_beim_drucker_wird_gemeldet(tmp_path):
    def run(*befehl, gut=(0,)):
        if befehl[0] == "pkexec":
            raise Fehler("Error executing command as another user: Request dismissed")
        return "printer HP is idle.\n" if befehl[:2] == ("lpstat", "-p") else ""
    g = Geraete(run, lambda b: None, tmp_path, tmp_path / "bt")
    with pytest.raises(Fehler, match="Abgebrochen"):
        g.drucker_setzen("entfernen", True, "HP")


def test_drucker_auskunft_vorgaben_und_eigene_seite(tmp_path):
    import plistlib
    antwort = plistlib.dumps({"Tests": [{"ResponseAttributes": [{}, {
        "printer-make-and-model": "HP M425dn", "marker-names": "Black CF280A", "marker-levels": 12,
        "marker-low-levels": 15, "printer-state-reasons": "media-empty-warning",
        "printer-more-info": "http://boese.example/"}]}]}).decode()
    b = Befehle({
        "lpstat -v": "device for HP: ipp://HP%20LaserJet%20(27C3F7)._ipp._tcp.local/\n",
        "lpstat -p": "printer HP is idle.\n", "systemctl is-active": "active\n",
        "avahi-browse": '=;br0;IPv4;HP\\032LaserJet\\032\\04027C3F7\\041;Internet Printer;local;x.local;192.168.1.47;631;"rp=ipp/print" "ty=HP"\n',
        "ipptool": antwort, "lpoptions -p HP -l": "Duplex/2-Sided Printing: *None DuplexNoTumble\nFoo/Bar: a b\n"})
    g = Geraete(b.run, b.geoeffnet.append, tmp_path, tmp_path / "bt")
    p = g.drucker()["drucker"][0]
    assert p["info"] == {"ip": "192.168.1.47", "modell": "HP M425dn", "meldungen": ["Papier fehlt"],
                         "toner": [{"name": "Black CF280A", "stand": 12, "knapp": 15}]}
    assert [o["id"] for o in p["optionen"]] == ["Duplex"]
    g.drucker_setzen("option", ["Duplex", "DuplexNoTumble"], "HP")
    assert b.gelaufen[-1] == ("lpoptions", "-p", "HP", "-o", "Duplex=DuplexNoTumble")
    with pytest.raises(Fehler):
        g.drucker_setzen("option", ["Duplex", "x; rm"], "HP")
    g.drucker_setzen("webseite", True, "HP")
    assert b.geoeffnet == [["xdg-open", "http://192.168.1.47/"]]


def test_sitzung_wiederherstellen_ist_im_autostart_schaltbar(tmp_path):
    befehle = []

    def run(*a):
        befehle.append(a)
        return "emptySession\n" if a[0] == "kreadconfig6" else ""
    e = Einstellungen(run, lambda *a: None, heim=tmp_path / "heim", wurzel=tmp_path / "wurzel")
    eintrag_ = {x["id"]: x for x in e.autostart()["eintraege"]}["@sitzung"]
    assert not eintrag_["an"] and not eintrag_["fest"]
    e.autostart_setzen("an", True, "@sitzung")
    assert befehle[-1][-1] == "restorePreviousLogout" and "ksmserverrc" in befehle[-1]
    e.autostart_setzen("an", False, "@sitzung")
    assert befehle[-1][-1] == "emptySession"
