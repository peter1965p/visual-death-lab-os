import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "homelab"))
import router  # noqa: E402

ROUTEN = ("Iface Destination Gateway Flags RefCnt Use Metric Mask\n"
          "wlan0 00000000 0101A8C0 0003 0 0 600 00000000\nenp1 00000000 01B2A8C0 0003 0 0 100 00000000\n")
BESCHREIBUNG = b"""<root xmlns="urn:schemas-upnp-org:device-1-0"><device><modelName>FRITZ!Box 6850 LTE</modelName>
<manufacturer>AVM</manufacturer><serviceList><service><serviceType>urn:schemas-upnp-org:service:WANCommonInterfaceConfig:1</serviceType>
<controlURL>/ctl</controlURL></service></serviceList></device></root>"""
ANTWORT = b"""<s:Envelope xmlns:s="x"><s:Body><NewWANAccessType>Ethernet</NewWANAccessType>
<NewLayer1DownstreamMaxBitRate>150000000</NewLayer1DownstreamMaxBitRate><NewLayer1UpstreamMaxBitRate>50000000</NewLayer1UpstreamMaxBitRate></s:Body></s:Envelope>"""


def test_gateway_mit_kleinster_metrik():
    assert router.gateway(ROUTEN) == ("192.168.178.1", "enp1")
    assert router.gateway("Kopf\n") == ("", "")


@pytest.mark.parametrize("modell,zugang,karte,art", [
    ("FRITZ!Box 6850 LTE", "Ethernet", "enp1", "LTE / 5G"), ("FRITZ!Box 7590", "DSL", "enp1", "DSL"),
    ("FRITZ!Box 6660 Cable", "Cable", "enp1", "Kabel"), ("FRITZ!Box 5590 Fiber", "Ethernet", "enp1", "Glasfaser"),
    ("", "", "wwan0", "LTE / 5G"), ("Cisco", "T1", "enp1", "T1 / Standleitung")])
def test_anschluss_raten(modell, zugang, karte, art):
    assert router.raten(modell, zugang, karte) == (art, True)


def test_nur_ethernet_ist_unsicher():
    assert router.raten("Irgendwas 3000", "Ethernet", "enp1") == ("Sonstiges", False)


def test_erkennen_und_eigene_wahl(tmp_path, monkeypatch):
    monkeypatch.setattr(router, "EINSTELLUNG", tmp_path / "r.json")
    hole = lambda url, koerper=None, kopf=None: ANTWORT if koerper else BESCHREIBUNG
    i = router.erkennen(lambda z: [f"http://{z}:49000/igd.xml"], hole, lambda: ("192.168.178.1", "enp1"))
    assert (i["art"], i["down"], i["up"], i["von_hand"]) == ("LTE / 5G", 150.0, 50.0, False)
    router.setzen("T1 / Standleitung")
    i = router.erkennen(lambda z: [], hole, lambda: ("192.168.178.1", "enp1"))
    assert i["art"] == "T1 / Standleitung" and i["von_hand"]
    with pytest.raises(ValueError):
        router.setzen("<script>")


def test_nichts_ausser_dem_gateway():
    z = "192.168.178.1"
    assert router.erlaubt(f"http://{z}:49000/x", z)
    for boese in ("http://10.0.0.5/x", f"https://{z}/x", "file:///etc/passwd", f"http://{z}.boese.example/x", f"http://{z}@boese.example/"):
        assert not router.erlaubt(boese, z)
    with pytest.raises(ValueError):
        router._xml(b'<!DOCTYPE a [<!ENTITY b "c">]><a>&b;</a>')


def test_bekannte_adresse_wenn_die_suche_nichts_findet(tmp_path, monkeypatch):
    monkeypatch.setattr(router, "EINSTELLUNG", tmp_path / "r.json")

    def hole(url, koerper=None, kopf=None):
        if ":49000/" not in url:
            raise OSError
        return ANTWORT if koerper else BESCHREIBUNG

    i = router.erkennen(lambda z: [], hole, lambda: ("192.168.178.1", "br0"))
    assert i["modell"] == "FRITZ!Box 6850 LTE" and i["down"] == 150.0
