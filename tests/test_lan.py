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
        if befehl[0] == "ping" and "ping" not in vorgabe:
            return ""  # in den Tests antwortet jeder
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
    assert lan.bestimmen("e8:d8:d1:ba:fd:f8", set(), "", "cachyos-x8664") == "Rechner"
    assert lan.bestimmen("e8:d8:d1:ba:fd:f8", {"_workstation._tcp"}, "", "itlab") == "Rechner"
    assert lan.bestimmen("e8:d8:d1:ba:fd:f8", set(), "", "itlab", "HP Inc.") == "Rechner"  # Hersteller von Rechnern
    assert lan.bestimmen("e8:d8:d1:ba:fd:f8", set(), "", "Steckdose-Flur") == "Gerät"  # ein Name allein macht noch keinen Rechner
    assert lan.bestimmen("e8:d8:d1:ba:fd:f8", set(), "") == "Gerät"


def test_netz_mit_karten_ohne_router_und_fest():
    netze, karten = heimnetz(neigh=NEIGH, avahi=MDNS, lpstat=CUPS).lesen()
    assert [{k: v for k, v in n.items() if k not in ("quellen", "router")} for n in netze] == [{"id": "lan:heim", "name": "Heimnetz", "sub": "192.168.178.0/24"}]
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
        if befehl[0] == "ping" and "-q" not in befehl:  # nur der Rundruf, nicht die Lebendprüfung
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
    # neue Instanz (Neustart von HomeNet) kennt es weiterhin aus der Datei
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
    assert k["gruppe"] == "TV" and k["name"] == "Wohnzimmer" and k["art"].endswith("TV")  # der Anzeigename aus mDNS gewinnt
    h = heimnetz(neigh="192.168.178.64 dev br0 lladdr a6:97:f7:76:2c:50 STALE\n", avahi=mdns.replace("Wohnzimmer", "Android-TV-46fb2e690d430eb36018ad291a594e89"), lpstat="")
    k = {x["ip"]: x for x in h.lesen()[1]}["192.168.178.64"]
    assert k["gruppe"] == "TV" and k["name"] == "TV · 64"  # nur Hex-Kennungen → TV · Nummer


# ---------- Namen und Modelle ----------
def test_ptr_antwort_wird_gelesen():
    import socket
    import struct
    import threading

    def name(*teile):
        return b"".join(bytes([len(t)]) + t.encode() for t in teile) + b"\x00"
    server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    server.bind(("127.0.0.1", 0))
    anfragen = []

    def antworten_():
        daten, adr = server.recvfrom(512)
        anfragen.append(daten)
        kopf = struct.pack(">HHHHHH", struct.unpack(">H", daten[:2])[0], 0x8180, 1, 2, 0, 0)
        frage = daten[12:]
        rr = lambda n: b"\xc0\x0c" + struct.pack(">HHIH", 12, 1, 60, len(n)) + n
        server.sendto(kopf + frage + rr(name("Galaxy-A16-5G", "fritz", "box")) + rr(name("Android-2", "fritz", "box")), adr)
    threading.Thread(target=antworten_, daemon=True).start()
    assert lan.ptr_namen("192.168.178.89", "127.0.0.1", port=server.getsockname()[1]) == ["Galaxy-A16-5G.fritz.box", "Android-2.fritz.box"]
    assert struct.unpack(">HH", anfragen[0][-4:]) == (12, 1) and b"\x0289\x03178\x03168\x03192\x07in-addr\x04arpa" in anfragen[0]  # PTR-Frage für die richtige Adresse
    assert lan.ptr_namen("999.1.1.1", "127.0.0.1") == [] and lan.ptr_namen("192.168.178.5", "kein-server") == []  # ungültige Eingaben: leer, kein Netzzugriff
    server.close()


def test_benennen_waehlt_modell_vor_allgemeinem():
    assert lan.benennen(["Galaxy-A16-5G.fritz.box", "Android-2.fritz.box", "Android_4JP0INHF.fritz.box"]) == ("Galaxy A16 5G", "", ["Galaxy-A16-5G", "Android-2", "Android_4JP0INHF"])
    assert lan.benennen(["Android", "46fb2e69-0d43-0eb3-6018-ad291a594e89", "jvcsmarttvwohnzimmer"], {"fn": "Fernseher im Wohnzimmer", "md": "Android TV"})[:2] == ("Fernseher im Wohnzimmer", "Android TV")
    assert lan.benennen(["Android_c8d59a67729b413b9e19f8cd91073343", "Android"])[0] == ""  # nichts Brauchbares
    assert lan.benennen(["Galaxy-S24-von-Anna"])[0] == "Galaxy S24"  # „von <Name>“ fällt weg
    assert lan.benennen(["", None, "  "]) == ("", "", [])
    n, m, _ = lan.benennen(["SyPe122022.fritz.box"], {"ty": "HP LaserJet 400 MFP M425dn"})
    assert n == "SyPe122022" and m == "HP LaserJet 400 MFP M425dn"


def test_mdns_textfelder_und_namen_aus_dem_router_in_der_karte():
    mdns_ = '=;br0;IPv4;Fernseher\\032im\\032Wohnzimmer;_googlecast._tcp;local;Android_c8.local;192.168.178.64;8009;"md=Android TV" "fn=Fernseher im Wohnzimmer" "ic=/x"\n'
    assert lan.mdns(mdns_)["192.168.178.64"]["txt"] == {"md": "Android TV", "fn": "Fernseher im Wohnzimmer"}
    ptr = {"192.168.178.89": ["Galaxy-A16-5G.fritz.box", "Android-2.fritz.box"], "192.168.178.64": ["jvcsmarttvwohnzimmer.fritz.box"]}
    aufrufe = []

    def holen(ip, tor):
        aufrufe.append(ip)
        return ptr.get(ip, [])
    run = antworten(neigh="192.168.178.89 dev br0 lladdr 9a:11:22:33:44:55 STALE\n192.168.178.64 dev br0 lladdr a6:97:f7:76:2c:50 STALE\n", avahi=mdns_, lpstat="",
                    addr="2: br0    inet 192.168.178.86/24\n")
    h = lan.Heimnetz(run=run, gateway=lambda: ("192.168.178.1", "br0"), tabelle={}, name="tower", ptr=holen, gueltig=0)
    k = {x["ip"]: x for x in h.lesen()[1]}
    assert k["192.168.178.89"]["name"] == "Galaxy A16 5G" and k["192.168.178.89"]["gruppe"] == "Handy"
    assert k["192.168.178.64"]["name"] == "Fernseher im Wohnzimmer" and k["192.168.178.64"]["modell"] == "Android TV" and k["192.168.178.64"]["gruppe"] == "TV"
    erst = len(aufrufe)
    h.lesen()
    assert len(aufrufe) == erst  # Namen werden zwischengespeichert, nicht bei jedem Lesen neu erfragt


def test_ssdp_holt_nur_die_beschreibung_des_antwortenden_geraets(monkeypatch):
    import ipaddress
    import socket

    class So:
        def __init__(self, *a, **k):
            self.n = 0

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def settimeout(self, t):
            pass

        def setsockopt(self, *a):
            pass

        def sendto(self, *a):
            pass

        def recvfrom(self, n):
            self.n += 1
            if self.n == 1:
                return b"HTTP/1.1 200 OK\r\nLOCATION: http://192.168.178.201:49000/desc.xml\r\n\r\n", ("192.168.178.201", 1900)
            if self.n == 2:  # fremdes Ziel in der Antwort: wird nicht abgeholt
                return b"HTTP/1.1 200 OK\r\nLOCATION: http://10.9.9.9/x.xml\r\n\r\n", ("192.168.178.77", 1900)
            if self.n == 3:  # Adresse außerhalb des Netzes
                return b"HTTP/1.1 200 OK\r\nLOCATION: http://8.8.8.8/x.xml\r\n\r\n", ("8.8.8.8", 1900)
            raise socket.timeout()
    monkeypatch.setattr(lan.socket, "socket", So)
    geholt = []

    def holen(ip, port, pfad):
        geholt.append((ip, port, pfad))
        return "<root><device><friendlyName>FRITZ!Repeater 1200</friendlyName><manufacturer>AVM</manufacturer><modelName>FRITZ!Repeater 1200 AX</modelName></device></root>"
    r = lan.ssdp_suche(ipaddress.ip_network("192.168.178.0/24"), zeit=0.01, holen=holen)
    assert geholt == [("192.168.178.201", 49000, "/desc.xml")]
    assert r == {"192.168.178.201": {"name": "FRITZ!Repeater 1200", "modell": "FRITZ!Repeater 1200 AX", "hersteller": "AVM"}}


# ---------- Router-Geräteliste (FRITZ!Box, ohne Anmeldung) ----------
def _eintrag(ip, mac, name, aktiv):
    return (f"<s:Envelope><s:Body><u:R><NewIPAddress>{ip}</NewIPAddress><NewAddressSource>DHCP</NewAddressSource><NewMACAddress>{mac}</NewMACAddress>"
            f"<NewActive>{aktiv}</NewActive><NewHostName>{name}</NewHostName></u:R></s:Body></s:Envelope>")


def test_fritz_hosts_liest_liste_und_bleibt_im_eigenen_netz():
    liste = [_eintrag("192.168.178.60", "22:34:9E:5A:01:3C", "A16-von-Peter", 1), _eintrag("192.168.178.68", "22:34:9E:5A:01:3C", "A16-von-Peter", 0),
             _eintrag("kein-ip", "22:34:9E:5A:01:3D", "kaputt", 1), _eintrag("192.168.178.9", "kein-mac", "kaputt2", 1),
             _eintrag("192.168.178.70", "aa:bb:cc:dd:ee:ff", "Tür\x01&amp;Tor", 1)]
    aufrufe = []

    def post(tor, aktion, args=""):
        aufrufe.append((tor, aktion, args))
        if aktion == "GetHostNumberOfEntries":
            return "<NewHostNumberOfEntries>5</NewHostNumberOfEntries>"
        return liste[int(args.split("<NewIndex>")[1].split("<")[0])]
    r = lan.fritz_hosts("192.168.178.1", post)
    assert [(x["ip"], x["mac"], x["name"], x["aktiv"]) for x in r] == [("192.168.178.60", "22:34:9e:5a:01:3c", "A16-von-Peter", True),
                                                                    ("192.168.178.68", "22:34:9e:5a:01:3c", "A16-von-Peter", False),
                                                                    ("192.168.178.70", "aa:bb:cc:dd:ee:ff", "Tür&Tor", True)]
    assert {a[0] for a in aufrufe} == {"192.168.178.1"} and all(a[1] in ("GetHostNumberOfEntries", "GetGenericHostEntry") for a in aufrufe)  # nur lesende Aufrufe
    assert lan.fritz_hosts("8.8.8.8", post) == [] and lan.fritz_hosts("kein-ip", post) == []  # fremde Adresse: kein Aufruf
    assert lan.fritz_hosts("192.168.178.1", lambda *a: (_ for _ in ()).throw(OSError("keine Box"))) == []


def test_routername_gewinnt_und_aktive_geraete_ohne_arp_kommen_dazu():
    router = [{"name": "A16-von-Peter", "ip": "192.168.178.60", "mac": "22:34:9e:5a:01:3c", "aktiv": True},
              {"name": "A16-von-Peter", "ip": "192.168.178.68", "mac": "22:34:9e:5a:01:3c", "aktiv": False},  # alter Eintrag gleicher MAC
              {"name": "SchlafendeKiste", "ip": "192.168.178.120", "mac": "aa:bb:cc:00:00:20", "aktiv": True},  # aktiv laut Router, nicht im ARP
              {"name": "Alt", "ip": "192.168.178.130", "mac": "aa:bb:cc:00:00:30", "aktiv": False},  # inaktiv: nicht in der Map
              {"name": "jvcsmarttvwohnzimmer", "ip": "192.168.178.64", "mac": "a6:97:f7:76:2c:50", "aktiv": True}]
    mdns_ = '=;br0;IPv4;Fernseher\\\\032im\\\\032Wohnzimmer;_googlecast._tcp;local;Android_c8.local;192.168.178.64;8009;"md=Android TV" "fn=Fernseher im Wohnzimmer"\n'
    run = antworten(neigh="192.168.178.60 dev br0 lladdr 22:34:9e:5a:01:3c STALE\n192.168.178.64 dev br0 lladdr a6:97:f7:76:2c:50 STALE\n", avahi=mdns_, lpstat="",
                    addr="2: br0    inet 192.168.178.86/24\n")
    h = lan.Heimnetz(run=run, gateway=lambda: ("192.168.178.1", "br0"), tabelle={}, name="tower", fritz=lambda tor: router, gueltig=0)
    k = {x["ip"]: x for x in h.lesen()[1]}
    assert k["192.168.178.60"]["name"] == "A16 von Peter" and k["192.168.178.60"]["gruppe"] == "Handy"
    assert "192.168.178.120" in k and k["192.168.178.120"]["mac"] == "aa:bb:cc:00:00:20" and k["192.168.178.120"]["laeuft"]
    assert "192.168.178.130" not in k and "192.168.178.68" not in k
    assert k["192.168.178.64"]["name"] == "Fernseher im Wohnzimmer"  # ein einziges langes Wort verliert gegen den lesbaren Anzeigenamen
    assert lan.benennen(["x"], bevorzugt="fritz.box")[0] == "x" and lan.benennen([], bevorzugt="Galaxy-A16-5G")[0] == "Galaxy A16 5G"
    assert lan.benennen([], bevorzugt="jvcsmarttvwohnzimmer")[0] == "jvcsmarttvwohnzimmer"
    assert lan.benennen(["I0tMSUP8n14AAA", "Android_4JP0INHF", "Galaxy-A16-5G"])[0] == "Galaxy A16 5G"  # Zufallskennungen mit vielen Ziffern fallen weg  # ohne besseren Namen bleibt er


# ---------- Dashboard (Anbindung und System der Geräte) ----------
import json as _json  # noqa: E402

import pytest  # noqa: E402
import dashboard  # noqa: E402
import einstellungen  # noqa: E402

_DASH = [{"name": "jvcsmarttvwohnzimmer", "anzeige": "JVC Smart TV Wohnzimmer", "ip": "192.168.178.64", "mac": "A6:97:F7:76:2C:50", "online": True,
          "art": "802.11", "port": "0", "speed": "390", "system": "Android TV", "gast": False, "gesperrt": False, "geheim": "NICHT-WEITERGEBEN"},
         {"name": "x", "ip": "192.168.178.44", "mac": "E8:D8:D1:BA:FD:F8", "online": True, "art": "Ethernet", "port": "2", "speed": "1000"},
         {"name": "kaputt", "ip": "kein-ip", "mac": "E8:D8:D1:BA:FD:F9"}, {"ip": "192.168.178.9", "mac": "kein-mac"}, "müll"]


def test_dashboard_pruefen_behaelt_nur_bekannte_felder():
    liste = dashboard.pruefen(_json.dumps(_DASH))
    assert [e["ip"] for e in liste] == ["192.168.178.64", "192.168.178.44"]
    assert liste[0]["name"] == "JVC Smart TV Wohnzimmer" and liste[0]["mac"] == "a6:97:f7:76:2c:50" and "geheim" not in liste[0]
    assert dashboard.verbindung(liste[0]) == "WLAN · 390 Mbit/s" and dashboard.verbindung(liste[1]) == "LAN 2 · 1000 Mbit/s"
    assert dashboard.verbindung({**liste[1], "online": False}) == ""
    for schlecht in ("kein json", '{"a": 1}'):
        with pytest.raises(ValueError):
            dashboard.pruefen(schlecht)


def test_dashboard_lesen_ruft_nur_ssh_pct_exec_und_prueft_eingaben():
    aufrufe = []

    class R:
        returncode, stdout = 0, _json.dumps(_DASH)

    def run(befehl, **kw):
        aufrufe.append((befehl, kw))
        return R()
    assert len(dashboard.lesen("pve", 102, run)) == 2
    befehl, kw = aufrufe[0]
    assert befehl[0] == "ssh" and "BatchMode=yes" in befehl and befehl[-2] == "pve" and befehl[-1].startswith("pct exec 102 -- ")
    assert "app.geraete_liste" in kw["input"]  # liest nur die Geräteliste
    for ssh, ct in (("-oProxyCommand=x", 102), ("pve; rm -rf /", 102), ("pve", 5), ("pve", True), ("", 102), ("pve", "102")):
        with pytest.raises(ValueError):
            dashboard.lesen(ssh, ct, run)

    class F:
        returncode, stdout = 255, ""
    with pytest.raises(ValueError):
        dashboard.lesen("pve", 102, lambda *a, **k: F())


def test_dashboard_einstellungen_validieren(tmp_path):
    d = tmp_path / "e.json"
    assert einstellungen.schreiben({"dashboard_ssh": "pve", "dashboard_ct": 102}, d)["dashboard_ct"] == 102
    for schlecht in ({"dashboard_ssh": "-oX"}, {"dashboard_ssh": "a b"}, {"dashboard_ct": 7}, {"dashboard_ct": True}, {"dashboard_ct": "102"}):
        with pytest.raises(ValueError):
            einstellungen.schreiben(schlecht, d)
    assert einstellungen.schreiben({"dashboard_ssh": "", "dashboard_ct": 0}, d)["dashboard_ssh"] == ""


def test_heimnetz_nimmt_anbindung_system_und_fritzbox_aus_dem_dashboard():
    dash = dashboard.pruefen(_json.dumps(_DASH + [{"name": "fritz.box", "ip": "192.168.178.1", "mac": "D4:24:DD:06:22:26", "online": True, "art": "", "port": "0", "speed": "0", "system": "FRITZ!OS"}]))
    neigh = ("192.168.178.64 dev br0 lladdr a6:97:f7:76:2c:50 STALE\n192.168.178.201 dev br0 lladdr d4:24:dd:06:22:26 STALE\n")
    run = antworten(neigh=neigh, avahi="", lpstat="", addr="2: br0    inet 192.168.178.86/24\n")
    h = lan.Heimnetz(run=run, gateway=lambda: ("192.168.178.1", "br0"), tabelle={}, name="tower", dashboard=lambda: dash, gueltig=0)
    netze, karten = h.lesen()
    k = {x["ip"]: x for x in karten}
    assert k["192.168.178.64"]["verbindung"] == "WLAN · 390 Mbit/s" and k["192.168.178.64"]["system"] == "Android TV" and k["192.168.178.64"]["name"] == "JVC Smart TV Wohnzimmer"
    assert "192.168.178.201" not in k and netze[0]["router"]["weitere"] == ["192.168.178.201"]  # zweite Router-Adresse ist keine Karte
    gast = dashboard.pruefen(_json.dumps([{"name": "PC-192-168-178-212", "ip": "192.168.178.212", "mac": "BC:24:11:9D:22:4A", "online": True, "art": "Ethernet", "port": "4",
                                          "speed": "1000", "system": "Debian", "gast_name": "CT 101 adguard"}]))
    run2 = antworten(neigh="192.168.178.212 dev br0 lladdr bc:24:11:9d:22:4a STALE\n", avahi="", lpstat="", addr="2: br0    inet 192.168.178.86/24\n")
    k2 = {x["ip"]: x for x in lan.Heimnetz(run=run2, gateway=lambda: ("192.168.178.1", "br0"), tabelle={}, name="tower", dashboard=lambda: gast, gueltig=0).lesen()[1]}
    assert k2["192.168.178.212"]["name"] == "adguard" and k2["192.168.178.212"]["modell"] == "Container 101" and k2["192.168.178.212"]["system"] == "Debian"
    assert {q["name"]: q["ok"] for q in netze[0]["quellen"]}["Dashboard"] is True
    # Dashboard weg: Erkennung läuft weiter, Quelle steht auf „nicht erreichbar“, nach Fehler zwei Minuten Ruhe
    zaehler = []
    zeit = [1000.0]

    def kaputt():
        zaehler.append(1)
        raise ValueError("weg")
    h2 = lan.Heimnetz(run=run, gateway=lambda: ("192.168.178.1", "br0"), tabelle={}, name="tower", dashboard=kaputt, jetzt=lambda: zeit[0], gueltig=0)
    n2, k2 = h2.lesen()
    h2.lesen()
    assert len(zaehler) == 1 and {q["name"]: q["ok"] for q in n2[0]["quellen"]}["Dashboard"] is False and any(x["ip"] == "192.168.178.64" for x in k2)
    zeit[0] += 121
    h2.lesen()
    assert len(zaehler) == 2


# ---------- Modell aus dem, was Gerät und Router selbst verraten ----------
def test_modell_aus_namen_nur_was_der_name_sagt():
    assert lan.modell_aus_namen("Handy", "Galaxy A16 5G Galaxy-A16-5G") == ("Samsung", "Samsung Galaxy A16 5G")
    assert lan.modell_aus_namen("Handy", "A16 von Peter A16-von-Peter") == ("Samsung", "Samsung Galaxy A16")
    assert lan.modell_aus_namen("Handy", "Pixel 8 Pro") == ("Google", "Google Pixel 8 Pro")
    assert lan.modell_aus_namen("Handy", "Handy irgendwer") == ("", "")  # nichts erfunden
    assert lan.modell_aus_namen("TV", "JVC Smart TV Wohnzimmer Android TV") == ("JVC", "")
    assert lan.modell_aus_namen("Rechner", "Galaxy") == ("", "")


def test_fritz_modell_liest_nur_beim_eigenen_router():
    xml = "<root><device><modelName>FRITZ!Box 6850 LTE</modelName></device></root>"
    assert lan.fritz_modell("192.168.178.1", lambda tor: xml) == "FRITZ!Box 6850 LTE"
    assert lan.fritz_modell("8.8.8.8", lambda tor: xml) == "" and lan.fritz_modell("192.168.178.1", lambda tor: "kaputt") == ""
    assert lan.fritz_modell("192.168.178.1", lambda tor: (_ for _ in ()).throw(OSError("weg"))) == ""


def test_heimnetz_setzt_router_und_handymodell():
    dash = dashboard.pruefen(_json.dumps([{"name": "fritz.box", "ip": "192.168.178.1", "mac": "D4:24:DD:06:22:26", "online": True, "system": "FRITZ!OS"},
                                          {"name": "Galaxy-A16-5G", "ip": "192.168.178.89", "mac": "46:A6:C8:4C:39:64", "online": True, "art": "802.11", "speed": "58", "system": "Android"}]))
    run = antworten(neigh="192.168.178.201 dev br0 lladdr d4:24:dd:06:22:26 STALE\n192.168.178.89 dev br0 lladdr 46:a6:c8:4c:39:64 STALE\n", avahi="", lpstat="",
                    addr="2: br0    inet 192.168.178.86/24\n")
    aufrufe = []
    h = lan.Heimnetz(run=run, gateway=lambda: ("192.168.178.1", "br0"), tabelle={}, name="tower", dashboard=lambda: dash, gueltig=0,
                     routermodell=lambda tor: aufrufe.append(tor) or "FRITZ!Box 6850 LTE")
    k = {x["ip"]: x for x in h.lesen()[1]}
    assert h.lesen()[0][0]["router"]["modell"] == "FRITZ!Box 6850 LTE" and h.lesen()[0][0]["router"]["weitere"] == ["192.168.178.201"]
    assert k["192.168.178.89"]["modell"] == "Samsung Galaxy A16 5G" and k["192.168.178.89"]["hersteller"] == "Samsung"
    h.lesen()
    assert aufrufe == ["192.168.178.1"]  # zwischengespeichert


def test_router_ist_wurzel_zweite_adresse_ist_keine_karte_und_nicht_in_der_agenda(tmp_path):
    dash = dashboard.pruefen(_json.dumps([{"name": "fritz.box", "ip": "192.168.178.1", "mac": "D4:24:DD:06:22:26", "online": True, "system": "FRITZ!OS"}]))
    run = antworten(neigh="192.168.178.1 dev br0 lladdr d4:24:dd:06:22:26 REACHABLE\n192.168.178.201 dev br0 lladdr d4:24:dd:06:22:26 STALE\n"
                          "192.168.178.47 dev br0 lladdr 6c:c2:17:27:c3:f7 STALE\n", avahi="", lpstat="", addr="2: br0    inet 192.168.178.86/24\n")
    ag = tmp_path / "bekannt.json"
    # Altlast: die zweite Router-Adresse stand früher als eigenes Gerät in der Agenda
    ag.write_text(_json.dumps({"d4:24:dd:06:22:26": {"ip": "192.168.178.201", "mac": "d4:24:dd:06:22:26", "name": "FRITZ!Box", "gruppe": "Gerät", "hersteller": "AVM",
                                                     "modell": "", "kennungen": [], "zuerst": 1, "zuletzt": 2}}))
    h = lan.Heimnetz(run=run, gateway=lambda: ("192.168.178.1", "br0"), tabelle={}, name="tower", dashboard=lambda: dash, gueltig=0, agenda=ag,
                     routermodell=lambda tor: "FRITZ!Box 6850 LTE", uhr=lambda: 1000)
    netze, karten = h.lesen()
    assert netze[0]["router"] == {"ip": "192.168.178.1", "weitere": ["192.168.178.201"], "modell": "FRITZ!Box 6850 LTE", "hersteller": "AVM", "mobil": ""}
    assert [k["ip"] for k in karten if not k["ip"].endswith(".86")] == ["192.168.178.47"]  # keine Karte für den Router selbst, auch nicht als „offline“
    assert "d4:24:dd:06:22:26" not in _json.loads(ag.read_text())


def test_dashboard_proxmox_gaeste_ohne_fritzbox_eintrag_nur_ueber_mac():
    roh = _json.dumps({"geraete": [{"name": "x", "ip": "192.168.178.44", "mac": "E8:D8:D1:BA:FD:F8", "online": True}],
                       "gaeste": {"BC:24:11:00:00:04": ["Debian", "CT 104 dbstudio-web"], "E8:D8:D1:BA:FD:F8": ["Debian", "CT 999 doppelt"],
                                  "kaputt": ["Debian", "CT 1 x"], "BC:24:11:00:00:09": ["Debian", "Schrott; rm -rf /"]}})
    liste = dashboard.pruefen(roh)
    assert [(e["mac"], e["name"], e["gast_name"]) for e in liste if not e["ip"]] == [("bc:24:11:00:00:04", "dbstudio-web", "CT 104 dbstudio-web")]
    run = antworten(neigh="192.168.178.215 dev br0 lladdr bc:24:11:00:00:04 STALE\n", avahi="", lpstat="", addr="2: br0    inet 192.168.178.86/24\n")
    k = {x["ip"]: x for x in lan.Heimnetz(run=run, gateway=lambda: ("192.168.178.1", "br0"), tabelle={}, name="tower", dashboard=lambda: liste, gueltig=0).lesen()[1]}
    assert k["192.168.178.215"]["name"] == "dbstudio-web" and k["192.168.178.215"]["modell"] == "Container 104"


def test_tote_werden_aktiv_erkannt_und_verschwinden_aus_der_karte(tmp_path):
    """Kernel (STALE) und Router („aktiv“) melden ein ausgeschaltetes Gerät weiter: nur ein echter Ping entscheidet."""
    tot, pings = {"192.168.178.64"}, []

    def run(*befehl, zeit=0):
        if befehl[0] == "ping":
            pings.append(befehl[-1])
            if befehl[-1] in tot:
                raise ValueError("keine Antwort")
            return ""
        return antworten(neigh=NEIGH, avahi=MDNS, lpstat=CUPS, addr="2: br0    inet 192.168.178.86/24\n")(*befehl)
    h = lan.Heimnetz(run=run, gateway=lambda: ("192.168.178.1", "br0"), tabelle=HERSTELLER, name="tower",
                     agenda=tmp_path / "b.json", uhr=lambda: 1_000_000, gueltig=0, fritz=lambda tor: [
                         {"name": "Handy", "ip": "192.168.178.64", "mac": "a6:97:f7:76:2c:50", "aktiv": True}])
    for _ in range(lan.TOT_NACH - 1):  # noch nicht sicher weg: Karte bleibt
        assert {k["ip"]: k for k in h.lesen()[1]}["192.168.178.64"]["laeuft"] is True
    k = {x["ip"]: x for x in h.lesen()[1]}
    assert k["192.168.178.64"]["laeuft"] is False and k["192.168.178.47"]["laeuft"] is True  # trotz „aktiv“ beim Router
    assert "192.168.178.1" not in pings and "192.168.178.86" not in pings  # Router und eigener Rechner werden nicht geprüft
    tot.clear()  # kommt zurück: sofort wieder da
    assert {x["ip"]: x for x in h.lesen()[1]}["192.168.178.64"]["laeuft"] is True


def test_frisch_bestaetigte_nachbarn_werden_nicht_angepingt():
    pings = []

    def run(*befehl, zeit=0):
        if befehl[0] == "ping":
            pings.append(befehl[-1])
            return ""
        return antworten(neigh=NEIGH, avahi="", lpstat="", addr="2: br0    inet 192.168.178.86/24\n")(*befehl)
    lan.Heimnetz(run=run, gateway=lambda: ("192.168.178.1", "br0"), tabelle={}, name="t").lesen()
    assert "192.168.178.47" in pings and "192.168.178.64" in pings  # STALE: prüfen


def test_fritz_zaehler_liest_die_64bit_zaehler_und_faellt_zurueck():
    t64 = "<NewX_AVM_DE_TotalBytesReceived64>5000000000</NewX_AVM_DE_TotalBytesReceived64><NewX_AVM_DE_TotalBytesSent64>700</NewX_AVM_DE_TotalBytesSent64>"
    assert lan.fritz_zaehler("192.168.178.1", post=lambda tor: t64) == (5000000000, 700)
    t32 = "<NewTotalBytesReceived>12</NewTotalBytesReceived><NewTotalBytesSent>34</NewTotalBytesSent>"
    assert lan.fritz_zaehler("192.168.178.1", post=lambda tor: t32) == (12, 34)
    assert lan.fritz_zaehler("192.168.178.1", post=lambda tor: "<x/>") is None


def test_fritz_zaehler_fragt_nur_den_eigenen_router():
    def nie(tor):
        raise AssertionError("darf nicht gefragt werden")
    assert lan.fritz_zaehler("8.8.8.8", post=nie) is None


def test_karten_zaehler_liest_proc_net_dev():
    text = ("Inter-|   Receive\n face |bytes packets errs drop fifo frame compressed multicast|bytes packets errs drop fifo colls carrier compressed\n"
            "  br0: 1000 5 0 0 0 0 0 0 2000 6 0 0 0 0 0 0\n    lo: 9 1 0 0 0 0 0 0 9 1 0 0 0 0 0 0\n")
    assert lan.karten_zaehler("br0", lesen=lambda: text) == (1000, 2000)
    assert lan.karten_zaehler("eth9", lesen=lambda: text) is None


def test_dashboard_mobilnummer_nur_wenn_gueltig_sonst_leer():
    import json as _json
    basis = {"geraete": _DASH if isinstance(_DASH, list) else _DASH.get("geraete", [])}
    assert dashboard.pruefen(_json.dumps({**basis, "mobil": "+49 171 1234567"})).mobil == "+49 171 1234567"
    assert dashboard.pruefen(_json.dumps({**basis, "mobil": "0171/1234567"})).mobil == "0171/1234567"
    for schlecht in ("", None, "<script>", "abc", "1"):
        assert dashboard.pruefen(_json.dumps({**basis, "mobil": schlecht})).mobil == ""
    assert dashboard.pruefen(_json.dumps(basis)).mobil == ""  # ältere Dashboards liefern kein Feld


def test_router_zeigt_mobilrufnummer_nur_wenn_das_dashboard_sie_liefert():
    liste = dashboard.Liste([{"name": "x", "ip": "192.168.178.47", "mac": "aa:bb:cc:dd:ee:ff", "online": True}])
    liste.mobil = "0171 1234567"
    h = lan.Heimnetz(run=lambda *a, **k: "", gateway=lambda: ("192.168.178.1", "br0"), tabelle={}, name="tower", dashboard=lambda: liste, gueltig=0,
                     agenda=lan.Agenda(Path("/nonexistent/x.json")) if hasattr(lan, "Agenda") else None, routermodell=lambda tor: "FRITZ!Box 6850 LTE", uhr=lambda: 1000)
    netze, _ = h.lesen()
    assert netze[0]["router"]["mobil"] == "0171 1234567"
