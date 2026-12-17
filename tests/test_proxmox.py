"""Proxmox-Gäste und die zweite libvirt-Quelle in den Listen – ohne echtes SSH und ohne echtes virsh."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "homelab"))
import dienst  # noqa: E402
import proxmox  # noqa: E402

ROH = json.dumps([
    {"vmid": 101, "type": "lxc", "name": "adguard", "status": "running", "cpu": 0.02, "maxcpu": 1, "mem": 200, "maxmem": 500, "ip": "192.168.178.212", "bruecke": "vmbr0"},
    {"vmid": 200, "type": "qemu", "name": "win<script>", "status": "stopped", "cpu": 0, "maxcpu": 4, "mem": 0, "maxmem": 900, "ip": "", "bruecke": ""},
    {"vmid": "x", "type": "lxc", "name": "kaputt", "status": "running"},
])


def host(rufe, code=0):
    def run(befehl, **k):
        rufe.append(befehl)
        return SimpleNamespace(returncode=code, stdout=ROH)
    return run


def test_gaeste_und_zwischenspeicher():
    rufe, zeit = [], [0.0]
    p = proxmox.Gaeste(lambda: "pve", run=host(rufe), jetzt=lambda: zeit[0])
    ct, vm = p.gaeste()
    assert (ct["id"], ct["art"], ct["ip"], ct["netze"], ct["cpu"]) == ("pve:101", "Container", "192.168.178.212", ["vmbr0"], 2.0)
    assert (vm["art"], vm["name"], vm["laeuft"], vm["cpu"], vm["fern"]) == ("VM", "winscript", False, None, True)
    p.gaeste()
    assert len(rufe) == 1
    zeit[0] = 9
    p.gaeste()
    assert len(rufe) == 2


def test_ohne_ssh_name_passiert_nichts_und_boese_namen_werden_abgelehnt():
    rufe = []
    assert proxmox.Gaeste(lambda: "", run=host(rufe)).gaeste() == []
    with pytest.raises(ValueError):
        proxmox.Gaeste(lambda: "-oProxyCommand=x", run=host(rufe)).gaeste()
    assert not rufe


def test_aktion_nur_fuer_bekannte_gaeste():
    rufe = []
    p = proxmox.Gaeste(lambda: "pve", run=host(rufe))
    p.aktion("101", "stopp")
    p.aktion("200", "start")
    assert [r[-1] for r in rufe if r[-1] != "python3 -"] == ["pct shutdown 101", "qm start 200"]
    for schlecht in (("999", "start"), ("101; reboot", "start"), ("101", "loeschen")):
        with pytest.raises(ValueError):
            p.aktion(*schlecht)


class Virt:
    aktionen = {"start": ()}

    def __init__(self, gaeste=(), fehler=""):
        self._gaeste, self.fehler, self.rufe = list(gaeste), fehler, []

    def lesen(self):
        if self.fehler:
            raise dienst.Fehler(self.fehler)
        return [], []

    def gaeste(self):
        self.lesen()
        return self._gaeste

    def erreichbar(self):
        return not self.fehler

    def aktion(self, name, aktion):
        self.rufe.append((name, aktion))


def test_listen_nehmen_die_zweite_quelle_der_netzplan_nicht():
    sitzung = Virt([{"id": "sitzung:proxmox", "name": "proxmox", "laeuft": True}])
    lab = dienst.Lab({"virt": Virt(fehler="virtqemud-sock fehlt")}, mehr={"sitzung": sitzung, "pve": proxmox.Gaeste(lambda: "pve", run=host([]))})
    u = lab.uebersicht()
    assert {g["id"] for g in u["gaeste"]} == {"sitzung:proxmox", "pve:101", "pve:200"} and u["hinweise"] == []
    assert lab.stand()["knoten"] == [] and lab.stand()["hinweise"] == []
    lab.aktion("sitzung:proxmox", "start")
    assert sitzung.rufe == [("proxmox", "start")]
    with pytest.raises(dienst.Fehler):
        lab.aktion("sitzung:gibtsnicht", "start")


def test_hinweise_wenn_wirklich_nichts_geht():
    lab = dienst.Lab({"virt": Virt(fehler="virtqemud-sock fehlt")},
                     mehr={"sitzung": Virt(fehler="x"), "pve": proxmox.Gaeste(lambda: "pve", run=host([], code=255))})
    h = lab.uebersicht()["hinweise"]
    assert len(h) == 2 and "libvirt" in h[0] and "Proxmox" in h[1]
    assert "libvirt" in lab.stand()["hinweise"][0]
