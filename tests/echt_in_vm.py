#!/usr/bin/env python3
"""Echter Durchlauf mit Docker und libvirt. NUR in einer Wegwerf-VM als root ausführen: legt Netze, Container und eine
VM an (Namen „probe…“) und räumt sie wieder weg."""
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dienst  # noqa: E402


def sh(*b, ok=True):
    r = subprocess.run(b, capture_output=True, text=True)
    if ok and r.returncode:
        raise SystemExit(f"{b}: {r.stderr}")
    return r.stdout


def netz_xml(name, nr):
    return (f"<network><name>{name}</name><forward mode='nat'/><bridge name='virbr{nr}'/>"
            f"<ip address='10.77.{nr}.1' netmask='255.255.255.0'><dhcp><range start='10.77.{nr}.10' end='10.77.{nr}.50'/></dhcp></ip></network>")


def aufraeumen():
    sh("docker", "rm", "-f", "probe-web", ok=False)
    for n in ("probe-a", "probe-b"):
        sh("docker", "network", "rm", n, ok=False)
    sh("virsh", "-c", "qemu:///system", "destroy", "probe-vm", ok=False)
    sh("virsh", "-c", "qemu:///system", "undefine", "probe-vm", ok=False)
    for n in ("probe-v1", "probe-v2"):
        sh("virsh", "-c", "qemu:///system", "net-destroy", n, ok=False)
        sh("virsh", "-c", "qemu:///system", "net-undefine", n, ok=False)


def pruefe(was, bedingung):
    print(("OK    " if bedingung else "FEHLER ") + was, flush=True)
    if not bedingung:
        pruefe.fehler += 1


pruefe.fehler = 0
aufraeumen()
try:
    for n in ("probe-a", "probe-b"):
        sh("docker", "network", "create", n)
    sh("docker", "run", "-d", "--name", "probe-web", "--network", "probe-a", "alpine", "sh", "-c",
       "echo Hallo aus dem Container; while true; do ping -c 5 -s 1400 -i 0.2 $(ip route | awk '/default/{print $3}'); sleep 1; done")
    for i, n in enumerate(("probe-v1", "probe-v2"), 5):
        with tempfile.NamedTemporaryFile("w", suffix=".xml") as f:
            f.write(netz_xml(n, i))
            f.flush()
            sh("virsh", "-c", "qemu:///system", "net-define", f.name)
        sh("virsh", "-c", "qemu:///system", "net-start", n)
    with tempfile.NamedTemporaryFile("w", suffix=".xml") as f:
        f.write("<domain type='kvm'><name>probe-vm</name><memory unit='MiB'>256</memory><vcpu>1</vcpu>"
                "<os><type arch='x86_64' machine='q35'>hvm</type></os><devices><interface type='network'>"
                "<source network='probe-v1'/><model type='virtio'/></interface></devices></domain>")
        f.flush()
        sh("virsh", "-c", "qemu:///system", "define", f.name)
    sh("virsh", "-c", "qemu:///system", "start", "probe-vm")
    time.sleep(3)

    lab = dienst.Lab()
    karten = lambda: {k["id"]: k for k in lab.stand()["knoten"]}
    s = lab.stand()
    pruefe(f"Stand ohne Hinweise {s['hinweise']}", not s["hinweise"])
    pruefe("Docker-Netze sichtbar", {"docker:probe-a", "docker:probe-b"} <= {n["id"] for n in s["netze"]})
    pruefe("Container im Netz probe-a mit Adresse", karten()["docker:probe-web"]["netz"] == "docker:probe-a" and karten()["docker:probe-web"]["ip"])
    pruefe("VM im Netz probe-v1", karten()["virt:probe-vm"]["netz"] == "virt:probe-v1")

    lab.verkehr()
    time.sleep(3)
    v = lab.verkehr()
    pruefe(f"Container-Verkehr gemessen {v.get('docker:probe-web')}", v.get("docker:probe-web", {}).get("tx", 0) > 0)
    pruefe("VM-Zähler vorhanden", "virt:probe-vm" in v)

    lab.uebersicht()
    time.sleep(2)
    g = {x["id"]: x for x in lab.uebersicht()["gaeste"]}
    pruefe(f"Übersicht Docker {g['docker:probe-web']}", g["docker:probe-web"]["ram"] > 0 and g["docker:probe-web"]["cpu"] is not None)
    pruefe(f"Übersicht VM {g['virt:probe-vm']}", g["virt:probe-vm"]["ram_max"] == 256 * 1048576 and g["virt:probe-vm"]["cpu"] is not None)
    pruefe("Protokoll", "Hallo aus dem Container" in lab.protokoll("docker:probe-web"))

    lab.anwenden([{"id": "docker:probe-web", "von": "docker:probe-a", "nach": "docker:probe-b"},
                  {"id": "virt:probe-vm", "von": "virt:probe-v1", "nach": "virt:probe-v2"}])
    pruefe("Container umgesteckt", sh("docker", "inspect", "-f", "{{range $k,$v := .NetworkSettings.Networks}}{{$k}} {{end}}", "probe-web").split() == ["probe-b"])
    pruefe("VM live umgesteckt", "probe-v2" in sh("virsh", "-c", "qemu:///system", "domiflist", "probe-vm"))
    pruefe("VM dauerhaft umgesteckt", "probe-v2" in sh("virsh", "-c", "qemu:///system", "dumpxml", "--inactive", "probe-vm"))
    lab.zurueck()
    pruefe("Rückgängig: beide wieder am alten Netz", karten()["docker:probe-web"]["netz"] == "docker:probe-a" and karten()["virt:probe-vm"]["netz"] == "virt:probe-v1")

    lab.aktion("docker:probe-web", "stopp")
    pruefe("Container gestoppt", not karten()["docker:probe-web"]["laeuft"])
    lab.aktion("docker:probe-web", "start")
    pruefe("Container gestartet", karten()["docker:probe-web"]["laeuft"])
    lab.aktion("virt:probe-vm", "aus")
    pruefe("VM ausgeschaltet", not karten()["virt:probe-vm"]["laeuft"])
    lab.aktion("virt:probe-vm", "start")
    pruefe("VM gestartet", karten()["virt:probe-vm"]["laeuft"])
finally:
    aufraeumen()
print(f"== Fehler: {pruefe.fehler}")
sys.exit(1 if pruefe.fehler else 0)
