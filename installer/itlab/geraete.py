"""Hardware-Erkennung für die grafische Plattenwahl: Controller, Platten, USB-Geräte (nur lesen, nichts ändern)."""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

SYS = Path("/sys")
MIN_BYTES = 20 * 1024**3


@dataclass
class Geraet:
    pfad: str            # /dev/sda oder "" bei reinen USB-Geräten ohne Platte
    name: str
    art: str             # hdd | ssd | nvme | stick | usbplatte | hub | tastatur | maus | usb
    groesse: int = 0
    port: str = ""       # z. B. "1-2.3"
    tiefe: int = 0       # Einrückung bei USB-Hubs
    waehlbar: bool = False
    grund: str = ""      # warum nicht wählbar
    zaehler: str = ""    # Datei mit Lese-/Schreibzählern (/sys/block/x/stat)


@dataclass
class Controller:
    art: str             # sata | nvme | usb | sonst
    name: str
    pci: str = ""
    kinder: list[Geraet] = field(default_factory=list)


def art_der_platte(tran: str, rota: bool, hotplug: bool) -> str:
    if tran == "nvme":
        return "nvme"
    if tran == "usb":
        return "stick" if not rota or hotplug else "usbplatte"
    return "hdd" if rota else "ssd"


def usb_art(klasse: int, produkt: str, schnittstellen: set[int]) -> str:
    """Geräteart aus der USB-Klasse (09 Hub, 08 Speicher, 03 Eingabe: Protokoll 1 Tastatur, 2 Maus) und dem Namen."""
    p = produkt.lower()
    if klasse == 9 or "hub" in p:
        return "hub"
    if klasse == 8 or 8 in schnittstellen:
        return "stick"
    if 1 in schnittstellen:
        return "audio"
    if 3 in schnittstellen or klasse == 3:
        return "maus" if any(w in p for w in ("mouse", "maus", "trackball")) else "tastatur"
    return "usb"


def lesen(pfad: Path, standard: str = "") -> str:
    try:
        return pfad.read_text(errors="replace").strip()
    except OSError:
        return standard


def pci_name(adresse: str) -> str:
    if not adresse:
        return ""
    r = subprocess.run(["lspci", "-s", adresse, "-mm"], capture_output=True, text=True)
    teile = re.findall(r'"([^"]*)"', r.stdout)
    if len(teile) >= 3:
        # Klasse, Hersteller, Gerät → "Intel … SATA Controller"
        hersteller = re.sub(r"\s*(Corporation|Inc\.?|Co\.?|Ltd\.?)\b", "", teile[1]).strip()
        geraet = re.sub(r"\s*\[[^\]]*\]", "", teile[2]).strip()
        return f"{hersteller} {geraet}"[:48]
    return ""


def pci_adresse(link: str) -> str:
    """Letzte PCI-Adresse im sysfs-Pfad (der Controller, an dem das Gerät hängt)."""
    treffer = re.findall(r"[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.\d", link)
    return treffer[-1] if treffer else ""


def usb_port(link: str) -> str:
    m = re.findall(r"/(\d+-\d+(?:\.\d+)*)(?=/)", link + "/")
    return m[-1] if m else ""


def usb_geraete() -> list[dict]:
    """Alle USB-Geräte (ohne Schnittstellen und Root-Hubs) mit Eltern-Port."""
    aus = []
    for d in sorted((SYS / "bus/usb/devices").glob("*")):
        name = d.name
        if ":" in name or name.startswith("usb"):
            continue
        klassen = set()
        for s in d.parent.glob(name + ":*"):
            try:
                klassen.add(int(lesen(s / "bInterfaceClass", "0"), 16))
            except ValueError:
                pass
        try:
            klasse = int(lesen(d / "bDeviceClass", "0"), 16)
        except ValueError:
            klasse = 0
        produkt = lesen(d / "product") or lesen(d / "manufacturer") or "USB-Gerät"
        eltern = name.rsplit(".", 1)[0] if "." in name else name.split("-")[0]
        aus.append({"port": name, "eltern": eltern, "produkt": produkt, "klasse": klasse, "schnittstellen": klassen,
                    "bus": name.split("-")[0], "pci": pci_adresse(str(d.resolve())), "tempo": lesen(d / "speed")})
    return aus


def lsblk() -> list[dict]:
    r = subprocess.run(["lsblk", "-J", "-b", "-d", "-o", "PATH,SIZE,TYPE,RO,MODEL,TRAN,ROTA,HOTPLUG"],
                       capture_output=True, text=True)
    try:
        return json.loads(r.stdout or "{}").get("blockdevices", [])
    except ValueError:
        return []


def einhaengt(pfad: str) -> bool:
    r = subprocess.run(["lsblk", "-n", "-o", "MOUNTPOINTS", pfad], capture_output=True, text=True)
    # lesend eingehängte Erkennungs-Mounts des Installers (/run/itlab/…) zählen nicht als „in Benutzung“
    return any(z.strip() and not z.strip().startswith("/run/itlab") for z in r.stdout.splitlines())


def alles(startmedien: set[str]) -> list[Controller]:
    """Baut die Karte: je Controller seine Geräte. startmedien = Platten, von denen das Live-System läuft."""
    controller: dict[tuple, Controller] = {}
    usb_an_platte: dict[str, str] = {}

    def holen(art: str, pci: str, vorgabe: str) -> Controller:
        schluessel = (art, pci)
        if schluessel not in controller:
            controller[schluessel] = Controller(art, pci_name(pci) or vorgabe, pci)
        return controller[schluessel]

    for d in lsblk():
        if d.get("type") != "disk" or re.match(r"/dev/(zram|loop|ram|sr|fd)", d["path"]):
            continue
        pfad = d["path"]
        name = pfad.split("/")[-1]
        link = str((SYS / "block" / name).resolve())
        tran = (d.get("tran") or "").lower()
        art = art_der_platte(tran, bool(d.get("rota")), bool(d.get("hotplug")))
        g = Geraet(pfad, (d.get("model") or "Datenträger").strip(), art, int(d.get("size") or 0),
                   zaehler=str(SYS / "block" / name / "stat"))
        if art in ("stick", "usbplatte"):
            g.port = usb_port(link)
            usb_an_platte[g.port] = pfad
        if pfad in startmedien:
            g.grund = "Startmedium (davon läuft das System)"
        elif int(d.get("ro") or 0) or str(d.get("ro")) == "True":
            g.grund = "schreibgeschützt"
        elif g.groesse < MIN_BYTES:
            g.grund = "zu klein (mindestens 20 GB)"
        elif einhaengt(pfad):
            g.grund = "wird gerade benutzt"
        g.waehlbar = not g.grund
        if tran == "usb":
            continue  # USB-Platten hängen unter dem USB-Controller, siehe unten
        holen("nvme" if tran == "nvme" else "sata", pci_adresse(link),
              "NVMe-Controller" if tran == "nvme" else "SATA-Controller").kinder.append(g)

    # USB: Geräte baumartig unter ihren Controller
    usb = usb_geraete()
    tiefen = {}
    for u in usb:
        t, p = 0, u["eltern"]
        while "-" in p and p in {x["port"] for x in usb}:
            t += 1
            p = p.rsplit(".", 1)[0] if "." in p else p.split("-")[0]
        tiefen[u["port"]] = t
    for u in usb:
        art = usb_art(u["klasse"], u["produkt"], u["schnittstellen"])
        c = holen("usb", u["pci"], "USB-Controller")
        platte = usb_an_platte.get(u["port"])
        if platte:  # die Platte gibt es schon mit Größe und Sperrgrund
            for pl in (x for x in lsblk() if x["path"] == platte):
                g = Geraet(platte, u["produkt"], art_der_platte("usb", bool(pl.get("rota")), bool(pl.get("hotplug"))),
                           int(pl.get("size") or 0), u["port"], tiefen[u["port"]],
                           zaehler=str(SYS / "block" / platte.split("/")[-1] / "stat"))
                if platte in startmedien:
                    g.grund = "Startmedium (davon läuft das System)"
                elif g.groesse < MIN_BYTES:
                    g.grund = "zu klein (mindestens 20 GB)"
                elif einhaengt(platte):
                    g.grund = "wird gerade benutzt"
                g.waehlbar = not g.grund
                c.kinder.append(g)
        else:
            c.kinder.append(Geraet("", u["produkt"], art, 0, u["port"], tiefen[u["port"]], grund="kein Datenträger"))
    reihe = {"sata": 0, "nvme": 1, "usb": 2, "sonst": 3}
    return sorted(controller.values(), key=lambda c: (reihe.get(c.art, 9), c.pci))


def zaehler_lesen(datei: str) -> tuple[int, int]:
    """(gelesene Bytes, geschriebene Bytes) seit dem Start aus /sys/block/x/stat."""
    try:
        f = Path(datei).read_text().split()
        return int(f[2]) * 512, int(f[6]) * 512
    except (OSError, IndexError, ValueError):
        return 0, 0
