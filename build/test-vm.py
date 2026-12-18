#!/usr/bin/env python3
"""Test-VM für die ISO (ohne root), ferngesteuert über QMP: starten, Bildschirmfoto, Klicks, Tasten.
Aufruf: test-vm.py start [uefi|bios] [--platte-behalten] [--ohne-iso] | foto DATEI | klick X Y | text "…" | taste ret | stop"""
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

W = Path(__file__).resolve().parent.parent
D = Path.home() / "Dev/vm/itlab-test"
QMP, PLATTE = D / "qmp.sock", D / "platte.qcow2"
BREITE, HOEHE = 1280, 800


def qmp(*befehle):
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(30)
    s.connect(str(QMP))
    f = s.makefile("rw")
    f.readline()
    antworten = []
    for name, args in [("qmp_capabilities", {}), *befehle]:
        f.write(json.dumps({"execute": name, "arguments": args}) + "\n")
        f.flush()
        while True:
            a = json.loads(f.readline())
            if "event" not in a:
                break
        if "error" in a:
            raise SystemExit(a["error"]["desc"])
        antworten.append(a.get("return"))
    s.close()
    return antworten[1:]


def start(art, behalten, ohne_iso):
    D.mkdir(parents=True, exist_ok=True)
    if not behalten:
        PLATTE.unlink(missing_ok=True)
    if not PLATTE.exists():
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", str(PLATTE), "60G"], check=True)
    b = ["qemu-system-x86_64", "-daemonize", "-pidfile", str(D / "pid"), "-enable-kvm", "-cpu", "host", "-smp", "3",
         "-m", os.environ.get("MEM", "4096"), "-display", "none", "-device", f"virtio-vga,xres={BREITE},yres={HOEHE}",
         "-drive", f"file={PLATTE},if=virtio", "-nic", "user,model=virtio-net-pci,hostfwd=tcp:127.0.0.1:2230-:22", "-usb", "-device", "usb-tablet",
         "-qmp", f"unix:{QMP},server=on,wait=off", "-serial", f"file:{D / 'serial.log'}"]
    if art == "uefi":
        if not behalten or not (D / "vars.fd").exists():
            shutil.copy("/usr/share/edk2/x64/OVMF_VARS.4m.fd", D / "vars.fd")
        b += ["-drive", "if=pflash,format=raw,readonly=on,file=/usr/share/edk2/x64/OVMF_CODE.4m.fd",
              "-drive", f"if=pflash,format=raw,file={D / 'vars.fd'}"]
    for name in filter(None, os.environ.get("EXTRA_PLATTEN", "").split(",")):  # weitere leere qcow2-Platten (vdb, vdc …)
        pfad = D / name
        if not pfad.exists():
            subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", str(pfad), os.environ.get("EXTRA_GROESSE", "30G")], check=True)
        b += ["-drive", f"file={pfad},if=virtio"]
    for name in ("windows.raw", "usb.raw"):  # nur wenn vorhanden und gewünscht
        if "--umzug" in sys.argv and (D / name).exists():
            if name == "usb.raw":  # als echter USB-Stick, damit Wechseldatenträger geprüft werden
                b += ["-drive", f"file={D / name},if=none,id=stick,format=raw", "-device", "usb-storage,drive=stick,removable=on"]
            else:
                b += ["-drive", f"file={D / name},if=virtio,format=raw"]
    if not ohne_iso:
        b += ["-cdrom", os.environ.get("ISO", str(W / "out/visual-death-os-0.2-fernzugriff.iso")), "-boot", "d"]
    subprocess.run(b, check=True)


TASTEN = {" ": "spc", "-": "slash", ".": "dot", "/": "shift-7", '"': "shift-2", ";": "shift-comma", ",": "comma",
          "=": "shift-0", ":": "shift-dot", "_": "shift-slash", "&": "shift-6"}  # deutsche Belegung


def main():
    was, *a = sys.argv[1:]
    if was == "start":
        start(a[0] if a else "uefi", "--platte-behalten" in a, "--ohne-iso" in a)
    elif was == "foto":
        qmp(("screendump", {"filename": str(Path(a[0]).resolve()), "format": "png"}))
    elif was == "klick":
        x, y = int(a[0]), int(a[1])
        pos = [{"type": "abs", "data": {"axis": n, "value": int(v * 32767 / m)}} for n, v, m in (("x", x, BREITE), ("y", y, HOEHE))]
        qmp(("input-send-event", {"events": pos}))
        time.sleep(0.2)
        for unten in (True, False):
            qmp(("input-send-event", {"events": [{"type": "btn", "data": {"button": "left", "down": unten}}]}))
            time.sleep(0.1)
    elif was in ("taste", "text"):
        folge = a if was == "taste" else [TASTEN.get(z, {"y": "z", "z": "y"}.get(z, z)) if not z.isupper() else "shift-" + z.lower() for z in a[0]]
        for t in folge:
            qmp(("send-key", {"keys": [{"type": "qcode", "data": k} for k in t.split("-")]}))
            time.sleep(0.12)
    elif was == "stop":
        qmp(("quit", {}))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
