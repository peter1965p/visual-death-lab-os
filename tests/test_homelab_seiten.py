"""Speicher & Sicherung, Firewall und Einstellungen von HomeNet – mit Beispielausgaben statt echtem System."""
import json
import os
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "homelab"))
import dienst  # noqa: E402
import einstellungen  # noqa: E402
import firewall  # noqa: E402
import speicher  # noqa: E402

LSBLK = json.dumps({"blockdevices": [
    {"name": "nvme0n1", "size": 256060514304, "type": "disk", "fstype": None, "label": None, "model": "SAMSUNG MZVLB256 ", "tran": "nvme",
     "rota": False, "mountpoints": [None], "children": [
         {"name": "nvme0n1p2", "size": 2147483648, "type": "part", "fstype": "vfat", "label": None, "mountpoints": ["/boot"]},
         {"name": "nvme0n1p3", "size": 236000000000, "type": "part", "fstype": "btrfs", "label": None, "mountpoints": ["/", "/home"]}]},
    {"name": "sda", "size": 1000204886016, "type": "disk", "fstype": "ext4", "label": "dev", "model": "ST1000DM010", "tran": "sata",
     "rota": True, "mountpoints": ["/home/peter/Dev"]},
    {"name": "sdb", "size": 31600000000, "type": "disk", "model": "Ultra Line", "tran": "usb", "rota": False, "mountpoints": [None]},
    {"name": "zram0", "size": 1, "type": "disk", "mountpoints": ["[SWAP]"]},
    {"name": "loop0", "size": 1, "type": "loop", "mountpoints": [None]}]})
DF = ("Filesystem Type 1B-blocks Used Avail Mounted on\n"
      "/dev/nvme0n1p3 btrfs 236000000000 18000000000 218000000000 /\n"
      "/dev/nvme0n1p3 btrfs 236000000000 18000000000 218000000000 /home\n"
      "/dev/nvme0n1p2 vfat 2147483648 82000000 2065483648 /boot\n"
      "/dev/sda ext4 1000000000000 200000000000 800000000000 /home/peter/Dev\n"
      "/dev/sdc1 ext4 0 0 0 /mnt/leer ordner\n")
DOCKER = ('{"Type":"Images","TotalCount":"4","Active":"2","Size":"1.2GB","Reclaimable":"300MB (25%)"}\n'
          '{"Type":"Local Volumes","TotalCount":"3","Active":"2","Size":"640MB","Reclaimable":"0B (0%)"}\n')
TIMER = ("Wed 2026-12-16 10:14:37 CET 58min Wed 2026-12-16 09:14:37 CET 1min ago snapper-cleanup.timer snapper-cleanup.service\n"
         "Thu 2026-12-17 00:00:00 CET 14h Wed 2026-12-16 00:00:00 CET 9h ago logrotate.timer logrotate.service\n"
         "Thu 2026-12-17 03:00:00 CET 17h - - restic-backup.timer restic-backup.service\n")
SS = ('udp UNCONN 0 0 224.0.0.251:5353 0.0.0.0:* users:(("chrome",pid=1,fd=8))\n'
      'tcp LISTEN 0 128 0.0.0.0:22 0.0.0.0:* users:(("sshd",pid=2,fd=3))\n'
      'tcp LISTEN 0 128 [::]:22 [::]:* users:(("sshd",pid=2,fd=4))\n'
      'tcp LISTEN 0 4096 127.0.0.1:631 0.0.0.0:* users:(("cupsd",pid=3,fd=7))\n'
      'tcp LISTEN 0 4096 127.0.0.53%lo:53 0.0.0.0:*\n'
      'tcp LISTEN 0 4096 192.168.178.86:8791 0.0.0.0:* users:(("python",pid=4,fd=3))\n'
      'tcp LISTEN 0 4096 *:11434 *:* users:(("ollama",pid=5,fd=3))\n')
UNITS = ("ufw.service enabled disabled\nnftables.service disabled disabled\n")


# ---------- Einstellungen ----------
def test_einstellungen_standard_und_runde(tmp_path):
    d = tmp_path / "e.json"
    assert einstellungen.lesen(d) == einstellungen.STANDARD
    neu = einstellungen.schreiben({"takt": 10, "geraete": False, "libvirt": "qemu:///session", "design": "hell",
                                   "sicherungsordner": ["/a/b", "/a/b", "/c"]}, d)
    assert neu["takt"] == 10 and neu["geraete"] is False and neu["sicherungsordner"] == ["/a/b", "/c"]
    assert einstellungen.lesen(d) == neu
    assert oct(d.stat().st_mode & 0o777) == "0o600"


@pytest.mark.parametrize("schluessel,wert", [
    ("takt", 0), ("takt", 61), ("takt", "3"), ("takt", True), ("geraete", "ja"), ("libvirt", "qemu+ssh://x/system"),
    ("design", "bunt"), ("sicherungsordner", ["relativ/pfad"]), ("sicherungsordner", "/a"), ("sicherungsordner", ["/a"] * 11 + ["/b"] * 0 + [f"/p{i}" for i in range(11)])])
def test_einstellungen_lehnt_unsinn_ab(tmp_path, schluessel, wert):
    d = tmp_path / "e.json"
    with pytest.raises(ValueError):
        einstellungen.schreiben({schluessel: wert}, d)
    assert not d.exists()  # nichts halb geschrieben


def test_einstellungen_unbekannte_schluessel_und_kaputte_datei(tmp_path):
    d = tmp_path / "e.json"
    assert "x" not in einstellungen.schreiben({"x": 1, "takt": 5}, d)
    d.write_text("{kaputt")
    assert einstellungen.lesen(d) == einstellungen.STANDARD
    d.write_text(json.dumps({"takt": 999, "design": "hell"}))  # ein Wert falsch → Standard, der andere bleibt
    assert einstellungen.lesen(d)["takt"] == 3 and einstellungen.lesen(d)["design"] == "hell"


def test_libvirt_adresse_umgebung_geht_vor(tmp_path, monkeypatch):
    d = tmp_path / "e.json"
    einstellungen.schreiben({"libvirt": "qemu:///session"}, d)
    monkeypatch.delenv("HOMELAB_LIBVIRT", raising=False)
    assert einstellungen.libvirt_adresse(d) == "qemu:///session"
    monkeypatch.setenv("HOMELAB_LIBVIRT", "qemu:///system")
    assert einstellungen.libvirt_adresse(d) == "qemu:///system"


# ---------- Speicher & Sicherung ----------
def test_platten_ohne_loop_zram_und_mit_art():
    p = {x["name"]: x for x in speicher.platten(LSBLK)}
    assert set(p) == {"nvme0n1", "sda", "sdb"}
    assert p["nvme0n1"]["art"] == "NVMe" and p["sda"]["art"] == "HDD" and p["sdb"]["art"] == "USB"
    assert p["nvme0n1"]["modell"] == "SAMSUNG MZVLB256" and len(p["nvme0n1"]["teile"]) == 2
    assert p["nvme0n1"]["teile"][1]["eingehaengt"] == ["/", "/home"]
    assert p["sda"]["teile"][0]["label"] == "dev" and p["sda"]["teile"][0]["eingehaengt"] == ["/home/peter/Dev"]


def test_dateisysteme_ein_eintrag_je_geraet_und_prozent():
    d = {x["geraet"]: x for x in speicher.dateisysteme(DF)}
    assert set(d) == {"/dev/nvme0n1p3", "/dev/nvme0n1p2", "/dev/sda", "/dev/sdc1"}
    assert d["/dev/nvme0n1p3"]["pfad"] == "/" and d["/dev/nvme0n1p3"]["prozent"] == 7.6
    assert d["/dev/sdc1"]["pfad"] == "/mnt/leer ordner" and d["/dev/sdc1"]["prozent"] == 0  # Leerzeichen im Pfad, Größe 0


def test_docker_zeilen():
    z = speicher.docker(DOCKER)
    assert [x["typ"] for x in z] == ["Images", "Local Volumes"] and z[0]["freigebbar"] == "300MB (25%)"


def test_timer_nur_sicherungsartige():
    assert [t["name"] for t in speicher.timer(TIMER)] == ["snapper-cleanup.timer", "restic-backup.timer"]


def test_sicherungsalter_und_fehlende_ordner(tmp_path):
    ordner = tmp_path / "s"
    (ordner / "unter").mkdir(parents=True)
    f = ordner / "unter" / "a.tar"
    f.write_text("x")
    os.utime(f, (1_000_000, 1_000_000))
    os.utime(ordner / "unter", (1_000_000, 1_000_000))  # auch Unterordner zählen als Eintrag
    r = speicher.sicherungen([str(ordner), str(tmp_path / "gibtsnicht")], jetzt=lambda: 1_000_000 + 3 * 86400)
    assert r[0]["vorhanden"] and r[0]["alter_tage"] == pytest.approx(3, abs=0.1) and r[0]["eintraege"] >= 2
    assert r[1] == {"pfad": str(tmp_path / "gibtsnicht"), "vorhanden": False}


def test_speicher_stand_fehlende_werkzeuge_werden_hinweis(tmp_path):
    def run(*befehl, zeit=0):
        if befehl[0] == "lsblk":
            return LSBLK
        if befehl[0] == "df":
            return DF
        raise ValueError("docker.sock fehlt\nzweite Zeile")
    s = speicher.stand(run, [str(tmp_path)])
    assert len(s["platten"]) == 3 and s["docker"] is None and s["zeitplaene"] == []
    assert any("Docker läuft nicht" in h for h in s["hinweise"]) and s["sicherungen"][0]["vorhanden"]
    s2 = speicher.stand(lambda *a, zeit=0: (_ for _ in ()).throw(ValueError("kaputt")), [])
    assert s2["platten"] == [] and any(h.startswith("Platten: ") for h in s2["hinweise"])


# ---------- Firewall ----------
def test_ports_bereiche_programme_und_dedupe():
    p = firewall.ports(SS)
    nach = {(x["protokoll"], x["port"]): x for x in p}
    assert nach[("tcp", 22)]["bereich"] == "alle" and nach[("tcp", 22)]["programme"] == ["sshd"] and nach[("tcp", 22)]["dienst"] == "SSH"
    assert len([x for x in p if x["port"] == 22]) == 1  # IPv4 und IPv6 zusammen
    assert nach[("tcp", 631)]["bereich"] == "lokal" and nach[("tcp", 53)]["bereich"] == "lokal"
    assert nach[("tcp", 8791)]["bereich"] == "netz" and nach[("udp", 5353)]["bereich"] == "multicast"
    assert nach[("tcp", 11434)]["bereich"] == "alle" and nach[("tcp", 11434)]["dienst"] == "Ollama"
    assert p[0]["bereich"] == "alle" and p[-1]["bereich"] == "lokal"  # offene zuerst


def test_dienste_und_stand():
    def run(*befehl, zeit=0):
        if befehl[:2] == ("systemctl", "is-active"):
            return "active\n" if befehl[2] == "ufw.service" else "inactive\n"
        if befehl[:2] == ("systemctl", "list-unit-files"):
            return UNITS
        if befehl[0] == "ss":
            return SS
        raise ValueError("nicht da")
    s = firewall.stand(run, Path("/nicht/da"))
    d = {x["name"]: x for x in s["dienste"]}
    assert d["ufw"] == {"name": "ufw", "installiert": True, "aktiv": True, "beim_start": True}
    assert d["firewalld"]["installiert"] is False and d["nftables"]["aktiv"] is False
    assert s["wirksam"] == ["ufw"] and s["offen"] == 2 and s["ufw_schaltbar"] and not s["hinweise"]


def test_ohne_firewall_kommt_ein_hinweis(tmp_path):
    s = firewall.stand(lambda *a, zeit=0: "inactive\n" if a[1] == "is-active" else "", tmp_path / "gibt-es-nicht")
    assert s["wirksam"] == [] and "keine Firewall" in s["hinweise"][0] and not s["ufw_schaltbar"]


def test_schalten_nur_ueber_pkexec_und_nur_bool():
    rufe = []

    def run(*a, zeit=0):
        rufe.append(a)
        return "active\n" if a[0] == "systemctl" else ""
    assert firewall.schalten(True, run) == "ufw ist jetzt an und startet bei jedem Systemstart"
    assert firewall.schalten(False, run) == "ufw ist jetzt aus"
    pk = [a for a in rufe if a[0] == "pkexec"]
    assert len(pk) == 2 and "ufw --force enable" in pk[0][-1] and "systemctl enable --now ufw.service" in pk[0][-1]
    assert "ufw --force disable" in pk[1][-1] and "systemctl disable --now ufw.service" in pk[1][-1]
    for falsch in ("1", 1, None, "an"):
        with pytest.raises(ValueError):
            firewall.schalten(falsch, lambda *a, zeit=0: "")
    assert firewall.regeln_ufw(lambda *a, zeit=0: "Status: aktiv\n") == "Status: aktiv"


def test_einschalten_meldet_wenn_der_dienst_nicht_startet():
    with pytest.raises(ValueError, match="startet aber nicht"):
        firewall.schalten(True, lambda *a, zeit=0: "inactive\n" if a[0] == "systemctl" else "")


def test_eingerichtet_aber_nicht_laufend_wird_erklaert(tmp_path):
    conf = tmp_path / "ufw.conf"
    conf.write_text("# x\nENABLED=yes\nLOGLEVEL=low\n")
    s = firewall.stand(lambda *a, zeit=0: "inactive\n" if a[1] == "is-active" else "", conf)
    assert s["wirksam"] == [] and "Dienst läuft nicht" in s["hinweise"][0]
    conf.write_text("ENABLED=no\n")
    s = firewall.stand(lambda *a, zeit=0: "inactive\n" if a[1] == "is-active" else "", conf)
    assert "keine Firewall" in s["hinweise"][0]


# ---------- verständliche Hinweise im Dienst ----------
def test_freundliche_hinweise(monkeypatch):
    monkeypatch.setenv("HOMELAB_LIBVIRT", "qemu:///system")
    assert dienst.freundlich("docker", dienst.Fehler("failed to connect to the docker API at unix:///var/run/docker.sock")).startswith("Docker: Der Dienst läuft nicht")
    t = dienst.freundlich("virt", dienst.Fehler("Failed to connect socket to '/var/run/libvirt/virtqemud-sock'"))
    assert "qemu:///system" in t and "Benutzer-Sitzung" in t
    assert dienst.freundlich("virt", dienst.Fehler("anderes")) == "Virtuelle Maschinen: anderes"


def test_geraeteerkennung_abschaltbar(tmp_path, monkeypatch):
    d = tmp_path / "e.json"
    monkeypatch.setattr(einstellungen, "DATEI", d)

    class Quelle:
        aktionen = ()

        def lesen(self):
            return [{"id": "lan:x", "name": "x", "sub": ""}], [{"id": "lan:1", "name": "g", "netz": "lan:x", "weitere": [], "fest": True}]

    lab = dienst.Lab({"lan": Quelle()})
    assert len(lab.stand()["knoten"]) == 1
    einstellungen.schreiben({"geraete": False}, d)
    assert lab.stand()["knoten"] == [] and lab.stand()["netze"] == []


# ---------- Schnittstelle ----------
def test_schnittstelle_einstellungen_speicher_firewall(tmp_path, monkeypatch):
    monkeypatch.setattr(einstellungen, "DATEI", tmp_path / "e.json")
    monkeypatch.delenv("HOMELAB_LIBVIRT", raising=False)
    monkeypatch.setattr(dienst, "lauf", lambda *a, zeit=0: "")  # kein echtes lsblk/ss/systemctl: der Test prüft die Schnittstelle, nicht das System
    server = ThreadingHTTPServer(("127.0.0.1", 0), dienst.handler(dienst.Lab({}), "tok"))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    basis = f"http://127.0.0.1:{server.server_address[1]}"

    def ruf(weg, daten=None, token="tok"):
        kopf = {"X-HomeLab-Token": token, "Content-Type": "application/json"}
        anfrage = urllib.request.Request(basis + weg, data=None if daten is None else json.dumps(daten).encode(), headers=kopf)
        try:
            with urllib.request.urlopen(anfrage, timeout=30) as a:
                return a.status, json.load(a)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)
    try:
        for weg in ("/api/speicher", "/api/firewall", "/api/einstellungen"):
            assert ruf(weg, token="falsch")[0] == 403
        assert ruf("/api/einstellungen", {"takt": 5}, token="falsch")[0] == 403
        assert ruf("/api/firewall/schalten", {"an": False}, token="falsch")[0] == 403
        code, e = ruf("/api/einstellungen")
        assert code == 200 and e["takt"] == 3 and e["libvirt_env"] is False
        code, e = ruf("/api/einstellungen", {"takt": 10, "design": "hell"})
        assert code == 200 and e["takt"] == 10 and ruf("/api/einstellungen")[1]["design"] == "hell"
        code, f = ruf("/api/einstellungen", {"takt": 0})
        assert code == 400 and "Takt" in f["fehler"] and ruf("/api/einstellungen")[1]["takt"] == 10
        assert ruf("/api/firewall/schalten", {"an": "ja"})[0] == 400
        code, s = ruf("/api/speicher")
        assert code == 200 and "platten" in s and "sicherungen" in s
        code, w = ruf("/api/firewall")
        assert code == 200 and "dienste" in w and "ports" in w
    finally:
        server.shutdown()


# ---------- Netzplan: Positionen und Geräte-Überschreibungen ----------
def test_positionen_und_geraeteinfo_runde(tmp_path):
    d = tmp_path / "e.json"
    neu = einstellungen.schreiben({"positionen": {"lan:192.168.178.44": [100.46, 200]},
                                   "geraeteinfo": {"lan:192.168.178.47": {"name": " Drucker oben ", "art": "Drucker", "host": ""},
                                                   "lan:192.168.178.9": {}}}, d)
    assert neu["positionen"] == {"lan:192.168.178.44": [100.5, 200.0]}
    assert neu["geraeteinfo"] == {"lan:192.168.178.47": {"name": "Drucker oben", "art": "Drucker", "host": ""}}  # leere Einträge fallen weg
    assert einstellungen.schreiben({"takt": 5}, d)["positionen"] == neu["positionen"]  # andere Schlüssel lassen sie in Ruhe


@pytest.mark.parametrize("schluessel,wert", [
    ("positionen", {"lan:x": [1]}), ("positionen", {"lan:x": [1, "2"]}), ("positionen", {"lan:x": [float("inf"), 0]}),
    ("positionen", {"lan:x": [99999, 0]}), ("positionen", {"böse/pfad": [1, 2]}), ("positionen", [1, 2]),
    ("positionen", {f"k{i}": [0, 0] for i in range(301)}),
    ("geraeteinfo", {"lan:x": {"art": "Toaster"}}), ("geraeteinfo", {"lan:x": {"name": "a" * 41}}),
    ("geraeteinfo", {"lan:x": {"name": "a\nb"}}), ("geraeteinfo", {"lan:x": {"host": "lan:x"}}),
    ("geraeteinfo", {"lan:x": {"host": "../etc"}}), ("geraeteinfo", {"lan:x": "text"}), ("geraeteinfo", {"a b": {"name": "x"}})])
def test_netzplan_einstellungen_lehnen_unsinn_ab(tmp_path, schluessel, wert):
    d = tmp_path / "e.json"
    with pytest.raises(ValueError):
        einstellungen.schreiben({schluessel: wert}, d)
    assert not d.exists()


def test_kaputte_geraeteinfo_in_datei_wird_zum_standard(tmp_path):
    d = tmp_path / "e.json"
    d.write_text(json.dumps({"geraeteinfo": {"lan:x": {"art": "Toaster"}}, "positionen": {"lan:y": [1, 2]}}))
    w = einstellungen.lesen(d)
    assert w["geraeteinfo"] == {} and w["positionen"] == {"lan:y": [1.0, 2.0]}


def test_stand_liefert_aktionen_je_karte(monkeypatch, tmp_path):
    monkeypatch.setattr(einstellungen, "DATEI", tmp_path / "e.json")

    class Motor:
        aktionen = {"start": (), "stopp": ()}

        def lesen(self):
            return [], [{"id": "docker:a", "name": "a"}]

    class Still:
        aktionen = ()

        def lesen(self):
            return [], [{"id": "lan:1", "name": "g"}]
    k = {x["id"]: x for x in dienst.Lab({"docker": Motor(), "lan": Still()}).stand()["knoten"]}
    assert k["docker:a"]["aktionen"] == ["start", "stopp"] and k["lan:1"]["aktionen"] == []


def test_suche_einstellung_und_agenda_routen(tmp_path, monkeypatch):
    d = tmp_path / "e.json"
    assert einstellungen.lesen(d)["suche"] is True and einstellungen.schreiben({"suche": False}, d)["suche"] is False
    for falsch in ("ja", 1, None):
        with pytest.raises(ValueError):
            einstellungen.schreiben({"suche": falsch}, d)
    assert "TV" in einstellungen.ARTEN and einstellungen.schreiben({"geraeteinfo": {"lan:1.2.3.4": {"art": "TV"}}}, d)["geraeteinfo"]["lan:1.2.3.4"]["art"] == "TV"

    monkeypatch.setattr(einstellungen, "DATEI", tmp_path / "e2.json")
    getan = []

    class Netz:
        aktionen = ()

        def vergessen(self, k):
            getan.append(("vergessen", k))

        def neu_suchen(self):
            getan.append(("suchen",))

        def lesen(self):
            return [], []
    server = ThreadingHTTPServer(("127.0.0.1", 0), dienst.handler(dienst.Lab({"lan": Netz()}), "tok"))
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def post(weg, daten, token="tok"):
        a = urllib.request.Request(f"http://127.0.0.1:{server.server_address[1]}{weg}", data=json.dumps(daten).encode(), headers={"X-HomeLab-Token": token, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(a, timeout=10) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code
    try:
        assert post("/api/agenda/vergessen", {"id": "lan:192.168.178.5"}, token="falsch") == 403
        assert post("/api/agenda/vergessen", {"id": "lan:192.168.178.5"}) == 200 and post("/api/agenda/suchen", {}) == 200
        assert getan == [("vergessen", "lan:192.168.178.5"), ("suchen",)]
    finally:
        server.shutdown()
    ohne = ThreadingHTTPServer(("127.0.0.1", 0), dienst.handler(dienst.Lab({"docker": Netz()}), "tok"))  # nur ein Motor, keine Geräteerkennung
    threading.Thread(target=ohne.serve_forever, daemon=True).start()
    try:
        a = urllib.request.Request(f"http://127.0.0.1:{ohne.server_address[1]}/api/agenda/suchen", data=b"{}", headers={"X-HomeLab-Token": "tok", "Content-Type": "application/json"})
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(a, timeout=10)
        assert e.value.code == 400  # Geräteerkennung nicht aktiv → verständlicher Fehler statt Absturz
    finally:
        ohne.shutdown()
