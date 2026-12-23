import importlib.util
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest

W = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(W / "homelab"))
spec = importlib.util.spec_from_file_location("zentrale_dienst", W / "zentrale/dienst.py")
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)

KSCREEN = json.dumps({"outputs": [{"name": "DP-1", "connected": True, "enabled": True, "currentModeId": "1", "scale": 1, "modes": [
    {"id": "1", "size": {"width": 1920, "height": 1080}, "refreshRate": 60.0},
    {"id": "2", "size": {"width": 1280, "height": 720}, "refreshRate": 74.97}]}]})
WPCTL = """PipeWire 'x'
 └─ Clients:
Audio
 ├─ Devices:
 │      43. Internes Audio [alsa]
 ├─ Sinks:
 │      52. Headset                  [vol: 1.00 MUTED]
 │  *   54. Internes Audio Analog    [vol: 0.40]
 ├─ Sources:
 │  *   55. Mikro                    [vol: 0.70]
Video
 ├─ Sinks:
 │      99. Falsch [vol: 1.00]
"""


class Uhr:
    laeuft = []

    def __init__(self, s, f):
        self.f, self.ab = f, False
        Uhr.laeuft.append(self)

    def start(self):
        pass

    def cancel(self):
        self.ab = True


def zentrale():
    rufe = []

    def run(*b, gut=(0,)):
        rufe.append(b)
        if b[:2] == ("kscreen-doctor", "-j"):
            return KSCREEN
        if b[:2] == ("wpctl", "status"):
            return WPCTL
        if b[0] == "busctl" and "get-property" in b:
            return {"DisplaysDBusNames": 'as 1 "display0"', "Brightness": "i 50", "MaxBrightness": "i 200", "Label": 's "Monitor"'}[b[-1]]
        if b[:1] == ("timeout",) and ("checkupdates" in b or "paru" in b):
            if getattr(run, "haengt", False):
                raise d.Fehler("checkupdates antwortet nicht.")
            return "c 1 -> 2\n" if "paru" in b else "a 1 -> 2\nb 1 -> 2\n"
        return ""

    auf = []
    zentrale.run = run
    return d.Zentrale(run, auf.append, Uhr), rufe, auf


def test_lesen():
    z = zentrale()[0]
    k = z.klang()
    assert [g["id"] for g in k["ausgabe"]] == ["52", "54"] and k["ausgabe"][0]["stumm"] and k["ausgabe"][1]["standard"]
    assert k["eingabe"][0]["laut"] == 70
    a = z.anzeige()
    assert a["bildschirme"][0]["modi"][1]["hz"] == 75 and a["helligkeit"] == [{"id": "display0", "name": "Monitor", "wert": 25}]
    assert z.updates()["anzahl"] == 3


def test_updates_eigene_datenbank_und_zwischenspeicher():
    z, rufe, _ = zentrale()
    assert z.updates()["anzahl"] == 3 and z.updates()["anzahl"] == 3
    r = z.updates()
    assert (r["system"], r["aur"]) == (2, 1)                      # Repo und AUR getrennt gezählt, wie in SysUpdate
    pruefungen = [b for b in rufe if "checkupdates" in b]
    assert len(pruefungen) == 1                                  # zweiter Aufruf kommt aus dem Zwischenspeicher
    assert any(a.startswith("CHECKUPDATES_DB=") and "vd-zentrale" in a for a in pruefungen[0])   # nicht die von SysUpdate


def test_updates_haengt_dann_letzter_stand():
    z, rufe, _ = zentrale()
    assert z.updates()["veraltet"] is False
    z._updates_stand = (z._updates_stand[0] - 10_000, *z._updates_stand[1:])   # Zählung ist alt, neu prüfen
    zentrale.run.haengt = True
    try:
        r = z.updates()
    finally:
        zentrale.run.haengt = False
    assert r["anzahl"] == 3 and r["veraltet"] is True


def test_updates_haengt_ohne_stand_meldet_fehler():
    z, _, _ = zentrale()
    zentrale.run.haengt = True
    try:
        try:
            z.updates()
            raise AssertionError("Fehler erwartet")
        except d.Fehler:
            pass
    finally:
        zentrale.run.haengt = False


def test_bildschirm_stellt_sich_ohne_bestaetigung_zurueck():
    z, rufe, _ = zentrale()
    assert z.setzen("modus", "2", "DP-1") == {"bedenkzeit": 15}
    with pytest.raises(d.Fehler, match="erst"):
        z.setzen("skala", 1.5, "DP-1")
    Uhr.laeuft[-1].f()  # Zeit abgelaufen
    assert rufe[-1] == ("kscreen-doctor", "output.DP-1.mode.1") and z.offen is None
    z.setzen("modus", "2", "DP-1")
    z.setzen("behalten", True)
    assert Uhr.laeuft[-1].ab and z.offen is None and rufe[-1] != ("kscreen-doctor", "output.DP-1.mode.1")


@pytest.mark.parametrize("was,wert,ziel", [
    ("modus", "9", "DP-1"), ("modus", "2", "DP-9"), ("skala", 7, "DP-1"), ("helligkeit", 0, "display0"), ("helligkeit", 50, "x"),
    ("lautstaerke", 101, "54"), ("lautstaerke", True, "54"), ("lautstaerke", 50, "99"), ("stumm", True, "-1"),
    ("akzent", "red; rm -rf /", None), ("hintergrund", "../../etc/passwd", None), ("__init__", 1, 1), ("unfug", 1, 1)])
def test_nur_angebotenes_wird_gestellt(was, wert, ziel):
    z, rufe, _ = zentrale()
    with pytest.raises(d.Fehler):
        z.setzen(was, wert, ziel)
    assert all(r[0] in ("kscreen-doctor", "wpctl", "busctl") and ("-j" in r or "status" in r or "get-property" in r) for r in rufe)


def test_oeffnen_nur_aus_der_liste():
    z, _, auf = zentrale()
    z.oeffnen("bluetooth")
    z.oeffnen("alle")
    assert auf == [["systemsettings", "kcm_bluetooth"], ["systemsettings"]]
    with pytest.raises(d.Fehler):
        z.oeffnen("xterm -e boese")


def test_nur_mit_token():
    server, adresse = d.starten(zentrale=zentrale()[0])
    basis, token = adresse.split("/index.html#")
    for kopf, soll in (({}, 403), ({"X-Zentrale-Token": token, "Host": "boese.example"}, 403), ({"X-Zentrale-Token": token}, 200)):
        try:
            with urllib.request.urlopen(urllib.request.Request(basis + "/api/klang", headers=kopf), timeout=10) as a:
                assert a.status == soll
        except urllib.error.HTTPError as e:
            assert e.code == soll
    server.shutdown()


def test_platten_jede_einmal_und_prozent_wie_df():
    from collections import namedtuple
    B = namedtuple("B", "total used free")
    G = 1024 ** 3
    mounts = ("/dev/nvme0n1p3 /home btrfs rw 0 0\n/dev/nvme0n1p3 / btrfs rw 0 0\n/dev/nvme0n1p2 /boot vfat rw 0 0\n"
              "/dev/sda1 /home/p/Dev ext4 rw 0 0\ntmpfs /tmp tmpfs rw 0 0\n/dev/loop0 /snap squashfs ro 0 0\n")
    werte = {"/": B(237 * G, 112 * G, 124 * G), "/home/p/Dev": B(916 * G, 879 * G, 37 * G)}
    p = d.platten(mounts, werte.__getitem__)
    assert [(x["name"], x["ort"], x["prozent"]) for x in p] == [("System-Platte", "/", 47), ("Daten-Platte", "/home/p/Dev", 96)]


def test_cpu_zeiten_ohne_leerlauf_und_warten():
    assert d.cpu_zeiten("cpu  10 0 10 70 10 0 0 0 0 0\ncpu0 1 2 3\n") == (20, 100)


def test_system_liefert_ringwerte():
    s = d.Zentrale().system()
    assert 0 <= s["cpu"] <= 100 and s["kerne"] >= 1 and s["platten"][0]["ort"] == "/"


def test_cockpit_hat_eigenes_symbol():
    """Das Cockpit hat ein eigenes Symbol (nicht das Päffgen-P der anderen Programme), im Fenster und im Startereintrag."""
    assert (W / "zentrale/cockpit.png").stat().st_size > 1000 and (W / "zentrale/cockpit.svg").is_file()
    assert "cockpit.png" in (W / "zentrale/desktop.py").read_text()
    assert (W / "zentrale/web/cockpit.png").read_bytes() == (W / "zentrale/cockpit.png").read_bytes()   # Kopfzeile der Oberfläche
    assert 'src="cockpit.png"' in (W / "zentrale/web/index.html").read_text()
    assert 'class="sym"' not in (W / "zentrale/web/index.html").read_text()   # nicht doppelt: nur die Karte oben links
    assert "Icon=/usr/share/itlab/zentrale/cockpit.png" in (W / "overlay/usr/share/applications/itlab-zentrale.desktop").read_text()


def test_homenet_hat_eigenes_symbol():
    """HomeNet hat ein eigenes Symbol (Haus als Netz-Knoten), im Fenster und im Startereintrag."""
    assert (W / "homelab/web/icon.png").stat().st_size > 1000 and (W / "homelab/web/homenet.svg").is_file()
    assert "Icon=/usr/share/itlab/homelab/web/icon.png" in (W / "overlay/usr/share/applications/visual-death-homelab.desktop").read_text()
    assert "icon.png" in (W / "homelab/desktop.py").read_text()
    assert 'class="prog"><img src="icon.png"' in (W / "homelab/web/index.html").read_text()   # Seitenleiste zeigt Symbol und Namen


def test_alle_apps_programmkarte_oben_logo_unten():
    """Seitenleiste aller Apps: oben Karte mit Symbol und Namen, das Päffgen-Logo ganz unten."""
    for datei, symbol in (("homelab/web/index.html", "icon.png"), ("zentrale/web/index.html", "cockpit.png")):
        html = (W / datei).read_text()
        assert html.index('class="prog"') < html.index("logo-hell.png") and f'class="prog"><img src="{symbol}"' in html
    for datei, symbol in (("umzug/fenster.py", "umzug.png"), ("installer/itlab/oberflaeche.py", "installer.png")):
        quelle = (W / datei).read_text()
        assert f'programmkopf("{symbol}"' in quelle and "fusslogo()" in quelle
        assert quelle.index("programmkopf(\"") < quelle.index("s.addWidget(fusslogo())")
        assert (W / "overlay/usr/share/itlab" / symbol).stat().st_size > 1000
    assert "umzug.png" in (W / "overlay/usr/share/applications/itlab-umzug.desktop").read_text()
    assert "installer.png" in (W / "iso/airootfs/usr/share/applications/itlab-installer.desktop").read_text()


def test_wuerfel_je_monitor_eigene_arbeitsflaeche():
    """Der Würfel schaltet jeden Monitor einzeln (Unabhängig an), sonst wechseln beide Monitore im Gleichschritt."""
    assert "Unabhaengig=true" in (W / "overlay/etc/xdg/kwinrc").read_text().split("[Effect-vdwuerfel]")[1].split("[")[0]
    assert '<entry name="Unabhaengig" type="Bool">\n            <default>true</default>' in (W / "wuerfel/contents/config/main.xml").read_text()
