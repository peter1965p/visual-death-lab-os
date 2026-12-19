import importlib.util
import json
import sys
from pathlib import Path

import pytest

W = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(W / "zentrale"))
sys.path.insert(0, str(W / "homelab"))
from fehler import Fehler  # noqa: E402
from netz import Netz  # noqa: E402

spec = importlib.util.spec_from_file_location("zentrale_dienst2", W / "zentrale/dienst.py")
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)


class Uhr:
    alle = []

    def __init__(self, sekunden, was):
        self.was, self.ab = was, False
        Uhr.alle.append(self)

    def start(self):
        pass

    def cancel(self):
        self.ab = True


def nmcli(rufe):
    def run(*befehl, gut=(0,)):
        rufe.append(befehl)
        zeile = " ".join(befehl)
        if zeile.startswith("nmcli -t -f NAME"):
            return "br0:u1:bridge:br0:yes\ndocker0:u2:bridge:docker0:no\nAlt:u3:802-3-ethernet::yes\n"
        if zeile.startswith("nmcli -g ipv4.method"):
            return "auto\n\n\n\n"
        return ""
    return run


def test_netz_zeigt_keine_fremden_und_stellt_nach_ablauf_zurueck():
    rufe = []
    z = d.Zentrale(run=nmcli(rufe), oeffnen=lambda b: None, zeitgeber=Uhr)
    assert [v["name"] for v in z.netzseite()["verbindungen"]] == ["br0", "Alt"]
    wert = {"methode": "manual", "adresse": "192.168.1.20/24", "gateway": "192.168.1.1", "dns": "1.1.1.1 9.9.9.9"}
    assert z.setzen("ip", wert, "u1") == {"bedenkzeit": 15}
    assert rufe[-2][:4] == ("nmcli", "connection", "modify", "u1") and "1.1.1.1,9.9.9.9" in rufe[-2]
    assert rufe[-1] == ("nmcli", "device", "reapply", "br0")
    Uhr.alle[-1].was()  # niemand hat bestätigt
    assert rufe[-2][4:] == ("ipv4.method", "auto", "ipv4.addresses", "", "ipv4.gateway", "", "ipv4.dns", "")
    assert z.offen is None
    assert not any("up" in r or "down" in r for r in rufe)  # die Brücke bleibt dabei oben


def test_netz_weist_unsinn_ab():
    rufe = []
    n = Netz(nmcli(rufe), lambda b: None)
    for wert in ({"methode": "manual", "adresse": "192.168.1.20"}, {"methode": "manual", "adresse": "x/24"},
                 {"methode": "manual", "adresse": "10.0.0.2/24", "dns": "--help"}, {"methode": "shared"}, None):
        with pytest.raises(Fehler):
            n.ip_aendern("u1", wert)
    with pytest.raises(Fehler):
        n.setzen("loeschen", True, "u1")  # aktive Verbindungen werden nicht gelöscht
    assert not any("modify" in r or "delete" in r for r in rufe)


def schirme(rufe):
    def schirm(name, x, prio):
        return {"name": name, "connected": True, "enabled": True, "currentModeId": "1", "scale": 1, "rotation": 1,
                "pos": {"x": x, "y": 0}, "priority": prio,
                "modes": [{"id": "1", "size": {"width": 1920, "height": 1080}, "refreshRate": 60}]}

    def run(*befehl, gut=(0,)):
        if befehl[:2] == ("kscreen-doctor", "-j"):
            return json.dumps({"outputs": [schirm("DP-5", 0, 1), schirm("DP-6", 1920, 2)]})
        if befehl[0] == "busctl":
            return "as 0"
        rufe.append(befehl)
        return ""
    return run


def test_anordnen_drehen_und_zurueck():
    rufe = []
    z = d.Zentrale(run=schirme(rufe), oeffnen=lambda b: None, zeitgeber=Uhr)
    z.setzen("nach_links", 1, "DP-6")
    assert rufe[-1] == ("kscreen-doctor", "output.DP-6.position.0,0", "output.DP-5.position.1920,0")
    z.setzen("behalten", False)
    assert rufe[-1] == ("kscreen-doctor", "output.DP-5.position.0,0", "output.DP-6.position.1920,0")
    z.setzen("drehung", "left", "DP-6")
    z.setzen("behalten", True)
    assert rufe[-1] == ("kscreen-doctor", "output.DP-6.rotation.left")
    for was, wert, ziel in (("nach_links", 1, "DP-5"), ("drehung", "schief", "DP-5"), ("haupt", 1, "HDMI-9")):
        with pytest.raises(Fehler):
            z.setzen(was, wert, ziel)
