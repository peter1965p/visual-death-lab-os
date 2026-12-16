"""Geräteerkennung im Heimnetz (homelab/lan.py): nur passiv, alles mit Attrappen statt echtem Netz."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "homelab"))
import dienst  # noqa: E402
import lan  # noqa: E402

NEIGH = """192.168.178.1 dev br0 lladdr d4:24:dd:06:22:26 REACHABLE
192.168.178.47 dev br0 lladdr 00:1b:a9:11:22:33 STALE
192.168.178.64 dev br0 lladdr a6:97:f7:76:2c:50 STALE
192.168.178.212 dev br0 lladdr bc:24:11:9d:22:4a STALE
192.168.178.99 dev br0  FAILED
192.168.178.98 dev br0 INCOMPLETE
fe80::1 dev br0 lladdr d4:24:dd:06:22:26 router STALE
"""
MDNS = (
    "+;br0;IPv4;HP\\032M425dn;_ipp._tcp;local\n"
    "=;br0;IPv4;HP\\032M425dn;_ipp._tcp;local;NPI112233.local;192.168.178.47;631;\"txtvers=1\"\n"
    "=;br0;IPv6;HP\\032M425dn;_ipp._tcp;local;NPI112233.local;fe80::1;631;\"txtvers=1\"\n"
    "=;br0;IPv4;kleiner;_workstation._tcp;local;itlab.local;192.168.178.44;9;\n"
)
CUPS = "device for HP_M425dn: ipp://192.168.178.47/ipp/print\n"
HERSTELLER = {"d424dd": "AVM Audiovisuelles Marketing und Computer GmbH", "001ba9": "Brother Industries, LTD."}


def antworten(**vorgabe):
    def run(*befehl, zeit=0):
        voll = " ".join(befehl)
        for k, v in vorgabe.items():
            if k in voll:
                if isinstance(v, Exception):
                    raise v
                return v
        raise ValueError("unbekannt")
    return run


def heimnetz(**vorgabe):
    run = antworten(**{"addr": "2: br0    inet 192.168.178.86/24 brd 192.168.178.255 scope global br0\n", **vorgabe})
    return lan.Heimnetz(run=run, gateway=lambda: ("192.168.178.1", "br0"), tabelle=HERSTELLER, name="tower")


def test_nachbarn_ohne_unerreichbare_und_ipv6():
    n = lan.nachbarn(NEIGH)
    assert [x["ip"] for x in n] == ["192.168.178.1", "192.168.178.47", "192.168.178.64", "192.168.178.212", "fe80::1"]
    assert n[0]["mac"] == "d4:24:dd:06:22:26" and n[0]["zustand"] == "REACHABLE"


def test_mdns_nur_ipv4_und_sonderzeichen():
    m = lan.mdns(MDNS)
    assert set(m) == {"192.168.178.47", "192.168.178.44"}
    assert m["192.168.178.47"]["host"] == "NPI112233" and m["192.168.178.47"]["namen"] == ["HP M425dn"]
    assert "_workstation._tcp" in m["192.168.178.44"]["dienste"]


def test_cups_englisch_und_deutsch():
    assert lan.cups(CUPS) == {"192.168.178.47": "HP M425dn"}
    assert lan.cups("Gerät für Brother_X: socket://10.0.0.5:9100\n") == {"10.0.0.5": "Brother X"}


def test_hersteller_und_zufaellige_adresse():
    assert lan.hersteller("d4:24:dd:06:22:26", HERSTELLER).startswith("AVM")
    assert lan.hersteller("bc:24:11:00:00:01", {}) == "Proxmox"
    assert lan.zufaellig("a6:97:f7:76:2c:50") and not lan.zufaellig("d4:24:dd:06:22:26")
    assert lan.kurz("AVM Audiovisuelles Marketing und Computer GmbH") == "AVM" and lan.kurz("") == ""


def test_einstufung():
    assert lan.bestimmen("", set(), "HP M425dn") == "Drucker"
    assert lan.bestimmen("", {"_ipp._tcp"}, "") == "Drucker"
    assert lan.bestimmen("bc:24:11:9d:22:4a", set(), "", "dns") == "VM"
    assert lan.bestimmen("a6:97:f7:76:2c:50", set(), "") == "Handy"
    assert lan.bestimmen("00:e0:4c:b8:36:ef", set(), "", "Android_J6880") == "Handy"
    assert lan.bestimmen("e8:d8:d1:ba:fd:f8", set(), "", "itlab") == "Rechner"
    assert lan.bestimmen("e8:d8:d1:ba:fd:f8", set(), "") == "Gerät"


def test_netz_mit_karten_ohne_router_und_fest():
    netze, karten = heimnetz(neigh=NEIGH, avahi=MDNS, lpstat=CUPS).lesen()
    assert netze == [{"id": "lan:heim", "name": "Heimnetz", "sub": "192.168.178.0/24"}]
    ips = [k["ip"] for k in karten]
    assert "192.168.178.1" not in ips  # der Router steht oben im Plan
    assert ips[0] == "192.168.178.86" and karten[0]["name"] == "tower" and "Dieser Rechner" in karten[0]["art"]
    assert all(k["fest"] and k["netz"] == "lan:heim" and k["laeuft"] for k in karten)
    nach_ip = {k["ip"]: k for k in karten}
    assert nach_ip["192.168.178.47"]["name"] == "HP M425dn" and "Drucker" in nach_ip["192.168.178.47"]["art"]
    assert "VM" in nach_ip["192.168.178.212"]["art"] and "Handy" in nach_ip["192.168.178.64"]["art"]
    assert nach_ip["192.168.178.44"]["name"] == "itlab"  # nur über mDNS bekannt, nicht in der Nachbartabelle


def test_fehlende_werkzeuge_stoeren_nicht():
    netze, karten = heimnetz(neigh=NEIGH, avahi=ValueError("fehlt"), lpstat=ValueError("fehlt")).lesen()
    assert [k["ip"] for k in karten][0] == "192.168.178.86" and len(karten) >= 3


def test_ohne_standardroute_meldung():
    h = lan.Heimnetz(run=antworten(), gateway=lambda: ("", ""), tabelle={})
    try:
        h.lesen()
    except ValueError as e:
        assert "Heimnetz" in str(e)
    else:
        raise AssertionError("hätte eine Meldung geben müssen")


def test_kurz_zwischengespeichert():
    zeit = [0.0]
    aufrufe = []

    def run(*befehl, zeit=0):
        aufrufe.append(befehl[0])
        return antworten(neigh=NEIGH, avahi="", lpstat="",
                         addr="2: br0    inet 192.168.178.86/24\n")(*befehl)
    h = lan.Heimnetz(run=run, gateway=lambda: ("192.168.178.1", "br0"), tabelle={}, name="t", jetzt=lambda: zeit[0], gueltig=20)
    h.lesen()
    erst = len(aufrufe)
    zeit[0] = 5
    h.lesen()
    assert len(aufrufe) == erst  # innerhalb von 20 s nichts neu abgefragt
    zeit[0] = 30
    h.lesen()
    assert len(aufrufe) > erst


def test_lab_nimmt_heimnetz_als_quelle_und_nennt_sie_im_hinweis():
    h = heimnetz(neigh=NEIGH, avahi="", lpstat="")
    kaputt = lan.Heimnetz(run=antworten(), gateway=lambda: ("", ""), tabelle={})
    lab = dienst.Lab({"lan": h})
    s = lab.stand()
    assert s["netze"][0]["id"] == "lan:heim" and s["knoten"] and not s["hinweise"]
    s = dienst.Lab({"lan": kaputt}).stand()
    assert s["knoten"] == [] and s["hinweise"][0].startswith("Heimnetz: ")
    assert lab.verkehr() == {} and lab.uebersicht()["gaeste"] == []


def test_domaenen_und_host_verknuepfung():
    macs = lan.domaenen("proxmox\nwin\n", {"proxmox": " Schnittstelle Typ Quelle Modell MAC\n tap0 bridge br0 virtio 52:54:00:12:34:56\n",
                                         "win": " -  user  -  e1000e  52:54:00:8c:7d:08\n"})
    assert macs == {"52:54:00:12:34:56": "proxmox", "52:54:00:8c:7d:08": "win"}

    def karte(ip, mac, gruppe, ich=False):
        return {"id": f"lan:{ip}", "name": ip, "ip": ip, "mac": mac, "gruppe": gruppe, "_ich": ich}
    karten = [karte("192.168.178.86", "aa:aa:aa:00:00:01", "Rechner", True), karte("192.168.178.210", "52:54:00:12:34:56", "VM"),
              karte("192.168.178.212", "bc:24:11:00:00:02", "VM"), karte("192.168.178.47", "aa:aa:aa:00:00:09", "Drucker")]
    lan.verknuepfen(karten, macs)
    k = {x["ip"].rsplit(".", 1)[1]: x for x in karten}
    assert k["210"]["host"] == "lan:192.168.178.86" and k["210"]["host_gewiss"] is True and k["210"]["name"] == "proxmox · 210"
    assert k["212"]["host"] == "lan:192.168.178.210" and k["212"]["host_gewiss"] is False  # Proxmox-Gast, nur abgeleitet
    assert "host" not in k["47"] and "host" not in k["86"]
    # ohne Proxmox-Host oder bei zwei Hosts wird nichts geraten
    karten2 = [karte("192.168.178.86", "aa:aa:aa:00:00:01", "Rechner", True), karte("192.168.178.212", "bc:24:11:00:00:02", "VM")]
    lan.verknuepfen(karten2, {})
    assert "host" not in karten2[1]


# ---------- Rundruf, Fernseher, Agenda ----------
def test_fernseher_werden_erkannt():
    assert lan.bestimmen("a6:97:f7:76:2c:50", {"_googlecast._tcp"}, "", "") == "TV"
    assert lan.bestimmen("00:11:22:33:44:55", set(), "", "Sony-BRAVIA-4K") == "TV"
    assert lan.bestimmen("00:11:22:33:44:55", set(), "", "Wohnzimmer TV") == "TV"
    assert lan.bestimmen("a6:97:f7:76:2c:50", set(), "", "Pixel-8") == "Handy"  # Handy bleibt Handy
    assert lan.bestimmen("00:11:22:33:44:55", {"_ipp._tcp"}, "", "TV-Drucker") == "Drucker"


def test_rundruf_pingt_das_eigene_netz_ohne_router_und_ohne_grosse_netze():
    import ipaddress
    gerufen = []
    lan.rundruf(ipaddress.ip_network("192.168.178.0/24"), lambda *b, zeit=0: gerufen.append(b[-1]), ausser=("192.168.178.1",))
    ips = {g for g in gerufen}
    assert len(ips) == 253 and "192.168.178.1" not in ips and "192.168.178.0" not in ips and "192.168.178.255" not in ips
    gerufen.clear()
    lan.rundruf(ipaddress.ip_network("10.0.0.0/16"), lambda *b, zeit=0: gerufen.append(b), ())
    assert gerufen == []  # kein Rundruf durch ein riesiges Netz
    lan.rundruf(ipaddress.ip_network("192.168.178.0/24"), lambda *b, zeit=0: (_ for _ in ()).throw(ValueError("keine Antwort")), ())  # Fehler stören nicht


def test_suche_nur_wenn_an_und_hoechstens_einmal_pro_minute():
    zeit, pings = [0.0], []

    def run(*befehl, zeit=0):
        if befehl[0] == "ping":
            pings.append(befehl[-1])
        return antworten(neigh=NEIGH, avahi="", lpstat="", addr="2: br0    inet 192.168.178.86/24\n")(*befehl)
    kw = dict(run=run, gateway=lambda: ("192.168.178.1", "br0"), tabelle={}, name="t", jetzt=lambda: zeit[0], gueltig=20)
    lan.Heimnetz(**kw).lesen()
    assert pings == []  # Standard: aus
    h = lan.Heimnetz(suche=lambda: True, **kw)
    h.lesen()
    erst = len(pings)
    assert erst > 200
    zeit[0] = 30
    h.lesen()
    assert len(pings) == erst  # Nachbartabelle neu gelesen, aber kein neuer Rundruf
    zeit[0] = 70
    h.lesen()
    assert len(pings) == 2 * erst
    h.neu_suchen()
    h.lesen()
    assert len(pings) == 3 * erst


def test_agenda_offline_wiederkehr_und_vergessen(tmp_path):
    datei, uhr, neigh = tmp_path / "bekannt.json", [1_000_000], [NEIGH]

    def run(*befehl, zeit=0):
        return antworten(neigh=neigh[0], avahi=MDNS, lpstat=CUPS, addr="2: br0    inet 192.168.178.86/24\n")(*befehl)
    h = lan.Heimnetz(run=run, gateway=lambda: ("192.168.178.1", "br0"), tabelle=HERSTELLER, name="tower", agenda=datei, uhr=lambda: uhr[0], gueltig=0)
    _, karten = h.lesen()
    assert {k["ip"] for k in karten} >= {"192.168.178.64", "192.168.178.47"} and all(k["laeuft"] for k in karten)
    assert oct(datei.stat().st_mode & 0o777) == "0o600"
    # das Handy geht aus: Karte bleibt, offline, mit letzter Sichtung
    uhr[0] += 3600
    neigh[0] = NEIGH.replace("192.168.178.64 dev br0 lladdr a6:97:f7:76:2c:50 STALE\n", "")
    _, karten = h.lesen()
    k = {x["ip"]: x for x in karten}
    assert k["192.168.178.64"]["laeuft"] is False and k["192.168.178.64"]["zuletzt"] == 1_000_000 and k["192.168.178.64"]["fest"]
    assert k["192.168.178.47"]["laeuft"] is True
    # neue Instanz (Neustart von HomeLab) kennt es weiterhin aus der Datei
    h2 = lan.Heimnetz(run=run, gateway=lambda: ("192.168.178.1", "br0"), tabelle=HERSTELLER, name="tower", agenda=datei, uhr=lambda: uhr[0], gueltig=0)
    assert {x["ip"]: x for x in h2.lesen()[1]}["192.168.178.64"]["laeuft"] is False
    # es kommt zurück (sogar mit neuer Adresse): wieder online, keine Doppelkarte
    neigh[0] = NEIGH.replace("192.168.178.64", "192.168.178.77")
    karten = h2.lesen()[1]
    assert [x["ip"] for x in karten].count("192.168.178.64") == 0 and {x["ip"]: x for x in karten}["192.168.178.77"]["laeuft"] is True
    # vergessen nimmt ein ausgeschaltetes Gerät aus der Agenda
    neigh[0] = NEIGH.replace("192.168.178.64 dev br0 lladdr a6:97:f7:76:2c:50 STALE\n", "")
    assert {x["ip"] for x in h2.lesen()[1]} >= {"192.168.178.77"}
    h2.vergessen("lan:192.168.178.77")
    assert "192.168.178.77" not in {x["ip"] for x in h2.lesen()[1]}
    import pytest
    with pytest.raises(ValueError):
        h2.vergessen("lan:../../etc")


def test_agenda_alte_und_kaputte_eintraege(tmp_path):
    import json
    datei, uhr = tmp_path / "b.json", [1_000_000_000]
    datei.write_text(json.dumps({"x": {"ip": "192.168.178.80", "mac": "aa", "name": "alt", "gruppe": "Handy", "zuerst": 1, "zuletzt": 1},
                                 "y": {"ip": "kein-ip", "name": "kaputt", "gruppe": "Handy", "zuerst": 1, "zuletzt": 1},
                                 "z": {"ip": "192.168.178.81", "mac": "bb", "name": "jung", "gruppe": "Toaster", "zuerst": 1, "zuletzt": 1_000_000_000 - 5}}))
    h = lan.Heimnetz(run=antworten(neigh=NEIGH, avahi="", lpstat="", addr="2: br0    inet 192.168.178.86/24\n"), gateway=lambda: ("192.168.178.1", "br0"),
                     tabelle={}, name="t", agenda=datei, uhr=lambda: uhr[0])
    k = {x["ip"]: x for x in h.lesen()[1]}
    assert "192.168.178.80" not in k and "kein-ip" not in str(k)  # 90 Tage weg → vergessen, kaputt → ignoriert
    assert k["192.168.178.81"]["laeuft"] is False and k["192.168.178.81"]["gruppe"] == "Gerät"  # unbekannte Art → Gerät
    assert set(json.loads(datei.read_text())) >= {"z"} and "x" not in json.loads(datei.read_text())


def test_tv_mit_kryptischem_namen_heisst_tv_nummer():
    mdns = ("=;br0;IPv4;Wohnzimmer;_googlecast._tcp;local;Android_c8d59a67729b413b9e19f8cd910b2a77.local;192.168.178.64;8009;\n")
    h = heimnetz(neigh="192.168.178.64 dev br0 lladdr a6:97:f7:76:2c:50 STALE\n", avahi=mdns, lpstat="")
    k = {x["ip"]: x for x in h.lesen()[1]}["192.168.178.64"]
    assert k["gruppe"] == "TV" and k["name"] == "TV · 64" and k["art"].endswith("TV")
