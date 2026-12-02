import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "homelab"))
import anlegen  # noqa: E402

GIB = 1024 ** 3


def rechner(tmp_path, flags="fpu vmx sse", kvm=True, ram=16, frei_ram=12, platz=200, kerne=8):
    proc, dev = tmp_path / "proc", tmp_path / "dev"
    proc.mkdir(exist_ok=True)
    dev.mkdir(exist_ok=True)
    (proc / "cpuinfo").write_text(f"processor : 0\nflags : {flags}\n")
    (proc / "meminfo").write_text(f"MemTotal: {ram * GIB // 1024} kB\nMemAvailable: {frei_ram * GIB // 1024} kB\n")
    if kvm:
        (dev / "kvm").write_text("")

    class Platz:
        free = platz * GIB
    return anlegen.Rechner(proc, dev, lambda p: Platz, lambda: kerne)


class Virsh:
    def __init__(self, vorhanden=(), netze=("default",), fehler=None):
        self.rufe, self.vorhanden, self.netze, self.fehler = [], list(vorhanden), list(netze), fehler

    def __call__(self, *a):
        self.rufe.append(a)
        if self.fehler and a[0] == self.fehler:
            raise RuntimeError("kaputt")
        if a[:2] == ("list", "--all"):
            return "\n".join(self.vorhanden) + "\n"
        if a[0] == "net-list":
            return "\n".join(self.netze) + "\n"
        if a[0] == "pool-list":
            return "default\n"
        if a[0] == "pool-info":
            return "Name: default\nState:          running\n"
        if a[0] == "net-info":
            return "Active:         yes\nAutostart:      yes\n"
        if a[0] == "vol-info":
            raise RuntimeError("nicht da")
        return ""


ANFRAGE = {"name": "test-vm", "cpu": 2, "ram_mb": 4096, "platte_gb": 40, "iso": "", "netz": "default"}


def stufen(erg):
    return {p["titel"]: p["stufe"] for p in erg["punkte"]}


def test_geeigneter_rechner(tmp_path):
    v = anlegen.VMs(Virsh(), rechner(tmp_path), tmp_path)
    erg = v.pruefen(ANFRAGE)
    assert erg["moeglich"] and stufen(erg)["Virtualisierung"] == "ok" and stufen(erg)["KVM"] == "ok"


@pytest.mark.parametrize("kw,titel", [({"flags": "fpu sse"}, "Virtualisierung"), ({"kvm": False}, "KVM"),
                                       ({"frei_ram": 2}, "Arbeitsspeicher"), ({"platz": 20}, "Festplattenplatz")])
def test_ungeeigneter_rechner_wird_abgelehnt(tmp_path, kw, titel):
    erg = anlegen.VMs(Virsh(), rechner(tmp_path, **kw), tmp_path).pruefen(ANFRAGE)
    assert not erg["moeglich"] and stufen(erg)[titel] == "fehler"


def test_zu_viele_kerne_und_namensdublette(tmp_path):
    v = anlegen.VMs(Virsh(vorhanden=["test-vm"]), rechner(tmp_path, kerne=4), tmp_path)
    s = stufen(v.pruefen({**ANFRAGE, "cpu": 8}))
    assert s["Prozessorkerne"] == "fehler" and s["Name"] == "fehler"
    assert stufen(v.pruefen({**ANFRAGE, "name": "x", "cpu": 4}))["Prozessorkerne"] == "warn"


@pytest.mark.parametrize("schlecht", [{"name": "a b"}, {"name": "-x"}, {"name": "a;rm"}, {"cpu": 0}, {"cpu": "x"}, {"ram_mb": 10},
                                       {"platte_gb": 99999}, {"iso": "../../etc/passwd"}, {"iso": "/tmp/x.iso\n"}, {"iso": "/tmp/a.img"}, {"netz": "a b"}])
def test_eingaben_werden_abgelehnt(tmp_path, schlecht):
    with pytest.raises(anlegen.Eingabefehler):
        anlegen.VMs(Virsh(), rechner(tmp_path), tmp_path).pruefen({**ANFRAGE, **schlecht})


def test_xml_ist_gueltig_und_ohne_einschleusung(tmp_path):
    v = anlegen.VMs(Virsh(), rechner(tmp_path), tmp_path)
    x = ET.fromstring(v.xml({**v.lesen({**ANFRAGE, "iso": "/home/p/Downloads/arch.iso"})}, uefi=True))
    assert x.find("name").text == "test-vm" and x.find("os").get("firmware") == "efi" and x.find("vcpu").text == "2"
    assert [d.get("device") for d in x.findall("./devices/disk")] == ["disk", "cdrom"]
    assert x.find("./devices/graphics").get("listen") == "127.0.0.1"


def test_anlegen_ruft_in_richtiger_reihenfolge(tmp_path):
    iso = tmp_path / "Downloads"
    iso.mkdir()
    (iso / "arch.iso").write_bytes(b"x" * 1000)
    virsh = Virsh()
    v = anlegen.VMs(virsh, rechner(tmp_path), tmp_path)
    assert v.isos() == [{"pfad": str(iso / "arch.iso"), "name": "arch.iso", "groesse": 1000}]
    text = v.anlegen({**ANFRAGE, "iso": str(iso / "arch.iso")})
    namen = [a[0] for a in virsh.rufe]
    assert "läuft" in text
    assert namen.index("vol-upload") < namen.index("define") < namen.index("start") and "vol-create-as" in namen


def test_fehler_beim_anlegen_raeumt_auf(tmp_path):
    virsh = Virsh(fehler="start")
    v = anlegen.VMs(virsh, rechner(tmp_path), tmp_path)
    with pytest.raises(RuntimeError):
        v.anlegen(ANFRAGE)
    namen = [a[0] for a in virsh.rufe]
    assert "undefine" in namen and "vol-delete" in namen


def test_anlegen_verweigert_ungeeigneten_rechner(tmp_path):
    virsh = Virsh()
    with pytest.raises(anlegen.Eingabefehler):
        anlegen.VMs(virsh, rechner(tmp_path, kvm=False), tmp_path).anlegen(ANFRAGE)
    assert not [a for a in virsh.rufe if a[0] in ("define", "start", "vol-create-as")]


class Docker:
    def __init__(self, laufend="", vorhanden="", image=False):
        self.rufe, self.laufend, self.vorhanden, self.image = [], laufend, vorhanden, image

    def __call__(self, *a):
        self.rufe.append(a)
        if a[:2] == ("ps", "-a"):
            return self.vorhanden
        if a[0] == "ps":
            return self.laufend
        if a[:2] == ("image", "inspect") and not self.image:
            raise RuntimeError("nicht da")
        if a[:2] == ("network", "ls"):
            return "bridge\nlab\n"
        return ""


CONT = {"name": "web", "image": "nginx:stable", "ports": ["8080:80"], "umgebung": ["A=b"], "netz": "lab", "ram_mb": 256}


def test_container_befehl_und_pull(tmp_path):
    d = Docker()
    c = anlegen.Container(d, d, rechner(tmp_path), lambda p: True)
    assert c.pruefen(CONT)["moeglich"]
    c.anlegen(CONT)
    lauf = [a for a in d.rufe if a[0] == "run"][0]
    assert lauf == ("run", "-d", "--name", "web", "--restart", "unless-stopped", "-p", "8080:80", "-e", "A=b", "--memory", "256m", "--network", "lab", "nginx:stable")
    assert ("pull", "nginx:stable") in d.rufe


def test_container_ports_und_namen(tmp_path):
    d = Docker(laufend="0.0.0.0:8080->80/tcp\n", vorhanden="web\n")
    erg = anlegen.Container(d, d, rechner(tmp_path), lambda p: p != 9000).pruefen({**CONT, "ports": ["8080:80", "9000:90"]})
    s = stufen(erg)
    assert not erg["moeglich"] and s["Name"] == "fehler" and s["Port 8080"] == "fehler" and s["Port 9000"] == "fehler"


@pytest.mark.parametrize("schlecht", [{"name": "a b"}, {"image": "-v /:/x"}, {"image": "A;b"}, {"image": "a/../b"}, {"ports": ["80"]},
                                       {"ports": ["0:80"]}, {"ports": ["8080:99999"]}, {"umgebung": ["1A=b"]}, {"umgebung": ["A=b\nC=d"]},
                                       {"netz": "a;b"}, {"ram_mb": "x"}])
def test_container_eingaben(tmp_path, schlecht):
    d = Docker()
    with pytest.raises(anlegen.Eingabefehler):
        anlegen.Container(d, d, rechner(tmp_path), lambda p: True).pruefen({**CONT, **schlecht})


def test_container_ohne_docker(tmp_path):
    def kaputt(*a):
        raise RuntimeError("Cannot connect")
    erg = anlegen.Container(kaputt, kaputt, rechner(tmp_path), lambda p: True).pruefen(CONT)
    assert not erg["moeglich"] and erg["punkte"][0]["titel"] == "Docker"


def test_auftrag_meldet_ergebnis_und_fehler():
    a = anlegen.Auftraege()
    k = a.starten(lambda melden: (melden("halb"), "fertig!")[1], synchron=True)
    assert a.stand(k) == {"stand": "fertig", "text": "fertig!"}
    k = a.starten(lambda melden: 1 / 0, synchron=True)
    assert a.stand(k)["stand"] == "fehler"
    with pytest.raises(anlegen.Eingabefehler):
        a.stand("gibtsnicht")


def test_ohne_libvirt_kommt_eine_pruefliste_statt_eines_abbruchs(tmp_path):
    def kaputt(*a):
        raise RuntimeError("error: failed to connect to the hypervisor\nerror: No such file or directory")
    erg = anlegen.VMs(kaputt, rechner(tmp_path), tmp_path).pruefen(ANFRAGE)
    assert not erg["moeglich"] and stufen(erg)["libvirt"] == "fehler" and stufen(erg)["Virtualisierung"] == "ok"


def standard(tmp_path, d, port_frei=lambda p: True):
    c = anlegen.Container(d, d, rechner(tmp_path), port_frei)
    return c, tmp_path / "cfg" / "standard.json"


def test_standard_adguard_wird_einmal_angelegt(tmp_path):
    d = Docker()
    c, datei = standard(tmp_path, d)
    assert anlegen.standard_einrichten(c, datei) == ["adguard"]
    lauf = [a for a in d.rufe if a[0] == "run"][0]
    assert "adguard/adguardhome" in lauf and "-v" in lauf and "adguard-conf:/opt/adguardhome/conf" in lauf and "53:53/udp" in lauf
    assert anlegen.standard_einrichten(c, datei) == [] and len([a for a in d.rufe if a[0] == "run"]) == 1


def test_standard_wartet_wenn_docker_noch_nicht_laeuft(tmp_path):
    def aus(*a):
        raise RuntimeError("Cannot connect")
    c, datei = standard(tmp_path, aus)
    assert anlegen.standard_einrichten(c, datei) == [] and not datei.exists()


def test_standard_ohne_dns_port_wenn_53_belegt(tmp_path):
    d = Docker()
    c, datei = standard(tmp_path, d, port_frei=lambda p: p != 53)
    assert anlegen.standard_einrichten(c, datei) == ["adguard"]
    lauf = [a for a in d.rufe if a[0] == "run"][0]
    assert "3000:3000" in lauf and "53:53/tcp" not in lauf


def test_standard_fasst_vorhandenen_container_nicht_an_und_versucht_nur_dreimal(tmp_path):
    d = Docker(vorhanden="adguard\n")
    c, datei = standard(tmp_path, d)
    assert anlegen.standard_einrichten(c, datei) == [] and not [a for a in d.rufe if a[0] == "run"]
    d2 = Docker()
    d2.d_lang = None

    def kaputt(*a):
        if a[0] == "run":
            raise RuntimeError("kaputt")
        return Docker()(*a)
    (tmp_path / "zwei").mkdir()
    c2, datei2 = standard(tmp_path / "zwei", kaputt)
    for _ in range(5):
        anlegen.standard_einrichten(c2, datei2)
    import json
    assert json.loads(datei2.read_text())["adguard"]["versuche"] == 3


def test_volumen_nur_benannte_volumes(tmp_path):
    d = Docker()
    c = anlegen.Container(d, d, rechner(tmp_path), lambda p: True)
    for schlecht in ("/etc:/x", "../x:/y", "a b:/c", "vol:relativ", "vol:/a b"):
        with pytest.raises(anlegen.Eingabefehler):
            c.pruefen({**CONT, "volumen": [schlecht]})
