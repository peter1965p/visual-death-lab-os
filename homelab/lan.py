"""Geräte im Heimnetz entdecken: Nachbartabelle, mDNS, Hersteller-Liste, CUPS und – abschaltbar – ein Ping-Rundruf im
eigenen /24-Netz, damit auch Geräte im Standby (Fernseher, Handys) in der Nachbartabelle stehen.

Kein Portscan, keine Zugangsdaten. Jedes gesehene Gerät kommt in die Agenda (bekannt.json im Benutzerordner):
was ausgeht, bleibt als „offline“ stehen und wird beim Wiederkommen automatisch wieder aufgenommen.
Die Karten sind fest (nicht umsteckbar)."""
import html
import ipaddress
import json
import os
import random
import re
import socket
import struct
import subprocess
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

NETZ = "lan:heim"
BEKANNT = Path.home() / ".config" / "visual-death-homelab" / "bekannt.json"
VERGESSEN_NACH = 90 * 86400  # Geräte, die so lange fehlen, fallen aus der Agenda
TOT_NACH = 3  # so viele Prüfungen in Folge ohne Lebenszeichen, dann gilt ein Gerät als weg (Kernel und Router melden Tote oft noch minutenlang)
OUI = (Path("/usr/share/hwdata/oui.txt"), Path("/usr/share/ieee-data/oui.txt"))
# Adressbereiche, an denen man virtuelle Maschinen und Container sofort erkennt
VIRTUELL = {"52:54:00": "QEMU/KVM", "bc:24:11": "Proxmox", "02:42:ac": "Docker"}
DRUCKER = {"_ipp._tcp", "_ipps._tcp", "_printer._tcp", "_pdl-datastream._tcp", "_uscan._tcp", "_scanner._tcp"}
RECHNER = {"_workstation._tcp", "_ssh._tcp", "_sftp-ssh._tcp", "_smb._tcp"}
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-", re.I)
HANDY = re.compile(r"android|iphone|ipad|galaxy|pixel|oneplus|xiaomi|redmi|huawei|samsung-sm|sm-[a-z]\d", re.I)
TV = {"_googlecast._tcp", "_androidtvremote2._tcp", "_amzn-wplay._tcp"}
FERNSEHER = re.compile(r"(^|[-_ ])tv([-_ ]|$)|bravia|chromecast|shield|fire[-_ ]?tv|fernseher|android[-_ ]?tv|smarttv", re.I)
TXT_FELDER = {"md", "fn", "model", "ty", "am", "product", "usb_mdl", "mdl", "manufacturer"}  # Modell/Anzeigename aus den mDNS-Textfeldern
# Namen, die nichts über das Gerät sagen
ALLGEMEIN = re.compile(r"^(android([-_ ]?\d+)?|android[-_ ]?[0-9a-z]{6,}|localhost|unknown|esp[-_]?[0-9a-f]{4,}|fritz|(?=.*\d.*\d.*\d)[a-z0-9]{12,})$|[0-9a-f]{16,}", re.I)
# Namen, die ein Modell oder einen Gerätetyp verraten
MODELL = re.compile(r"galaxy|pixel|iphone|ipad|\bsm[-_ ]?[a-z]\d|redmi|xiaomi|oneplus|huawei|bravia|smart[-_ ]?tv|chromecast|shield|fire[-_ ]?tv|webos|samsung|jvc|philips|sony|roku|apple[-_ ]?tv|macbook|thinkpad|playstation|xbox|echo|alexa|repeater|fritz", re.I)
RECHNERNAME = re.compile(r"(^|[-_ ])(pc|desktop|laptop|notebook|server|host|tower|nuc|lab|mac|win\d*|windows)([-_ ]|$)|book|cachyos|arch|ubuntu|debian|fedora|manjaro|linux|proxmox|workstation|thinkpad|elitedesk|optiplex|imac", re.I)
RECHNERHERSTELLER = re.compile(r"\b(hp inc|dell|lenovo|intel|asustek|asrock|giga-?byte|micro-star|acer|apple|supermicro|fujitsu|beelink|minisforum)", re.I)
SYMBOL = {"Rechner": "🖥", "Drucker": "🖨", "TV": "📺", "VM": "▣", "Handy": "📱", "Gerät": "◈"}


def lauf(*befehl, zeit: int = 6) -> str:
    r = subprocess.run(befehl, capture_output=True, text=True, errors="replace", timeout=zeit,
                       env={**os.environ, "LC_ALL": "C.UTF-8"})
    if r.returncode:
        raise ValueError((r.stderr or r.stdout).strip()[:200] or f"{befehl[0]} meldet Fehler {r.returncode}")
    return r.stdout


def nachbarn(text: str) -> list[dict]:
    """`ip -4 neigh` → Adresse, MAC, Zustand. Einträge ohne MAC (nicht erreichbar) fallen weg."""
    gefunden = []
    for z in text.split("\n"):
        f = z.split()
        if not f or "lladdr" not in f or f[-1] in ("FAILED", "INCOMPLETE"):
            continue
        try:
            ip = str(ipaddress.ip_address(f[0]))
        except ValueError:
            continue
        gefunden.append({"ip": ip, "mac": f[f.index("lladdr") + 1].lower(), "zustand": f[-1]})
    return gefunden


def entmaskieren(s: str) -> str:
    """avahi schreibt Sonderzeichen als \\DDD (dezimal)."""
    return re.sub(r"\\(\d{3})", lambda m: chr(int(m.group(1))), s)


def mdns(text: str) -> dict[str, dict]:
    """`avahi-browse -a -t -r -p` → je IPv4-Adresse Rechnername, Dienstnamen und Diensttypen."""
    geraete: dict[str, dict] = {}
    for z in text.split("\n"):
        f = z.split(";")
        if len(f) < 8 or f[0] != "=" or f[2] != "IPv4":
            continue
        g = geraete.setdefault(f[7], {"host": "", "namen": [], "dienste": set(), "txt": {}})
        for schl, wert in re.findall(r'"([^"=]+)=([^"]*)"', ";".join(f[9:])):
            if schl.lower() in TXT_FELDER and wert and schl.lower() not in g["txt"]:
                g["txt"][schl.lower()] = wert
        host = entmaskieren(f[6]).removesuffix(".local")
        g["host"] = g["host"] or host
        g["dienste"].add(f[4])
        name = entmaskieren(f[3])
        if name not in g["namen"]:
            g["namen"].append(name)
    return geraete


def cups(text: str) -> dict[str, str]:
    """`lpstat -v` → Adresse → Druckername (auch bei deutscher Ausgabe)."""
    drucker = {}
    for z in text.split("\n"):
        m = re.match(r"^(?:device for|Gerät für)\s+([^:]+):\s*\S+?://([0-9.]+)", z.strip())
        if m:
            drucker[m.group(2)] = m.group(1).strip().replace("_", " ")
    return drucker


def lade_hersteller(dateien=OUI) -> dict[str, str]:
    for d in dateien:
        try:
            text = d.read_text(errors="replace")
        except OSError:
            continue
        return {m.group(1).lower(): m.group(2).strip()
                for m in re.finditer(r"^([0-9A-F]{6})\s+\(base 16\)\s+(.+)$", text, re.M)}
    return {}


def zufaellig(mac: str) -> bool:
    """Handys und Tablets nutzen oft eine zufällige (lokal vergebene) Adresse."""
    return bool(int(mac[:2], 16) & 2)


def hersteller(mac: str, tabelle: dict[str, str]) -> str:
    for vorsatz, name in VIRTUELL.items():
        if mac.startswith(vorsatz):
            return name
    return tabelle.get(mac.replace(":", "")[:6], "")


def kurz(name: str) -> str:
    """„AVM Audiovisuelles Marketing und Computer GmbH“ → „AVM“."""
    wort = re.split(r"[\s,]", name.strip())[0] if name else ""
    return wort.strip(".")


def bestimmen(mac, dienste, drucker_name, name="", hersteller="") -> str:
    if drucker_name or dienste & DRUCKER:
        return "Drucker"
    if mac and any(mac.startswith(v) for v in ("52:54:00", "bc:24:11", "02:42:ac")):
        return "VM"
    if dienste & TV or FERNSEHER.search(name):
        return "TV"
    if HANDY.search(name) or (mac and zufaellig(mac) and not dienste & RECHNER):
        return "Handy"
    if dienste & RECHNER or RECHNERNAME.search(name) or RECHNERHERSTELLER.search(hersteller):
        return "Rechner"
    return "Gerät"


def eigene_adresse(text: str) -> str:
    """`ip -4 -o addr show dev <karte>` → erste IPv4-Adresse."""
    m = re.search(r"inet\s+([0-9.]+)/", text)
    return m.group(1) if m else ""


def domaenen(liste: str, ifaces: dict) -> dict:
    """`virsh list --name` + `domiflist` je Domäne → {mac: Domänenname}."""
    macs = {}
    for name in [z.strip() for z in liste.split("\n") if z.strip()]:
        for z in ifaces.get(name, "").split("\n"):
            for f in z.split():
                if re.fullmatch(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", f.lower()):
                    macs[f.lower()] = name
    return macs


PROXMOX_GAST = "bc:24:11"  # Standard-MAC-Präfix von Proxmox für Gäste (CTs und VMs)


def verknuepfen(karten: list[dict], vm_macs: dict) -> None:
    """Setzt `host` (Karten-ID des Rechners, auf dem eine Karte läuft). `host_gewiss` ist nur bei echtem
    libvirt-MAC-Treffer wahr; Proxmox-Gäste werden dem einzigen Proxmox-Host zugeordnet und bleiben „abgeleitet“."""
    ich = next((k["id"] for k in karten if k.get("gruppe") == "Rechner" and k.get("_ich")), None)
    proxmox = []
    for k in karten:
        dom = vm_macs.get((k.get("mac") or "").lower())
        if dom and ich:
            k["host"], k["host_gewiss"] = ich, True
            k["name"] = f"{dom} · {k['ip'].rsplit('.', 1)[-1]}"
            if "proxmox" in dom.lower():
                proxmox.append(k["id"])
    if len(proxmox) == 1:
        for k in karten:
            if (k.get("mac") or "").lower().startswith(PROXMOX_GAST) and "host" not in k and k["id"] != proxmox[0]:
                k["host"], k["host_gewiss"] = proxmox[0], False


def _dnsname(paket: bytes, pos: int):
    teile, sprung, ende = [], 0, None
    while True:
        if pos >= len(paket) or sprung > 20:
            raise ValueError("kaputte DNS-Antwort")
        n = paket[pos]
        if n == 0:
            return ".".join(teile), (ende if ende is not None else pos + 1)
        if n & 0xC0 == 0xC0:
            if ende is None:
                ende = pos + 2
            pos, sprung = ((n & 0x3F) << 8) | paket[pos + 1], sprung + 1
            continue
        teile.append(paket[pos + 1:pos + 1 + n].decode("utf-8", "replace"))
        pos += 1 + n


def ptr_namen(ip: str, server: str, zeit: float = 1.2, versuche: int = 2, port: int = 53) -> list[str]:
    """Alle Namen, die der Router (FRITZ!Box) für eine Adresse kennt – er merkt sich die Gerätenamen aus dem DHCP,
    z. B. „Galaxy-A16-5G“. Eigene kleine DNS-Abfrage, damit kein Zusatzprogramm nötig ist."""
    try:
        ipaddress.IPv4Address(ip), ipaddress.IPv4Address(server)
    except ValueError:
        return []
    frage = ".".join(reversed(ip.split("."))) + ".in-addr.arpa"
    kennung = random.randrange(65536)
    paket = struct.pack(">HHHHHH", kennung, 0x0100, 1, 0, 0, 0) + b"".join(bytes([len(t)]) + t.encode() for t in frage.split(".")) + b"\x00" + struct.pack(">HH", 12, 1)
    for _ in range(versuche):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as so:
            so.settimeout(zeit)
            try:
                so.sendto(paket, (server, port))
                antwort = so.recv(4096)
            except OSError:
                continue
        try:
            kopf = struct.unpack(">HHHHHH", antwort[:12])
            if kopf[0] != kennung or kopf[1] & 0xF:
                return []
            pos = 12
            for _ in range(kopf[2]):
                pos = _dnsname(antwort, pos)[1] + 4
            namen = []
            for _ in range(kopf[3]):
                _, pos = _dnsname(antwort, pos)
                art, _, _, laenge = struct.unpack(">HHIH", antwort[pos:pos + 10])
                if art == 12:
                    n = _dnsname(antwort, pos + 10)[0]
                    if n and n not in namen:
                        namen.append(n)
                pos += 10 + laenge
            return namen
        except (ValueError, struct.error, IndexError):
            return []
    return []


def ssdp_suche(netz, zeit: float = 2.0, holen=None) -> dict[str, dict]:
    """UPnP/SSDP: Geräte im Netz antworten auf einen Rundruf mit der Adresse ihrer Beschreibung (Name, Modell,
    Hersteller). Es wird nur die Beschreibung genau des antwortenden Geräts abgeholt (gleiche Adresse, http, höchstens 64 KB)."""
    anfrage = 'M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\nMX: 1\r\nST: upnp:rootdevice\r\n\r\n'
    orte: dict[str, str] = {}
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as so:
            so.settimeout(0.4)
            so.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
            so.sendto(anfrage.encode(), ("239.255.255.250", 1900))
            ende = time.monotonic() + zeit
            while time.monotonic() < ende:
                try:
                    daten, (quelle, _) = so.recvfrom(4096)
                except socket.timeout:
                    continue
                m = re.search(r"^location:\s*(\S+)", daten.decode("latin-1"), re.I | re.M)
                if m and quelle not in orte and ipaddress.ip_address(quelle) in netz:
                    orte[quelle] = m.group(1)
    except OSError:
        return {}

    def abholen(ip, url):
        m = re.match(r"^http://([0-9.]+)(?::(\d{1,5}))?(/\S*)?$", url)
        if not m or m.group(1) != ip:
            return None  # nur die Beschreibung des antwortenden Geräts, keine fremden Ziele
        try:
            text = (holen or _http_holen)(ip, int(m.group(2) or 80), m.group(3) or "/")
        except Exception:  # noqa: BLE001
            return None
        def feld(t):
            g = re.search(rf"<{t}>\s*([^<]{{1,80}}?)\s*</{t}>", text)
            return g.group(1) if g else ""
        return {"name": feld("friendlyName"), "modell": feld("modelName"), "hersteller": feld("manufacturer")}
    with ThreadPoolExecutor(max_workers=8) as pool:
        erg = dict(zip(orte, pool.map(lambda kv: abholen(*kv), orte.items())))
    return {ip: d for ip, d in erg.items() if d and (d["name"] or d["modell"])}


def _http_holen(ip: str, port: int, pfad: str) -> str:
    with socket.create_connection((ip, port), timeout=1.5) as so:
        so.settimeout(1.5)
        so.sendall(f"GET {pfad} HTTP/1.0\r\nHost: {ip}\r\nConnection: close\r\n\r\n".encode())
        teile, gesamt = [], 0
        while gesamt < 65536:
            d = so.recv(8192)
            if not d:
                break
            teile.append(d)
            gesamt += len(d)
    return b"".join(teile).decode("utf-8", "replace")


def _soap(tor: str, aktion: str, args: str = "") -> str:
    kopf = {"Content-Type": 'text/xml; charset="utf-8"', "SoapAction": f"urn:dslforum-org:service:Hosts:1#{aktion}"}
    koerper = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
               f'<s:Body><u:{aktion} xmlns:u="urn:dslforum-org:service:Hosts:1">{args}</u:{aktion}></s:Body></s:Envelope>')
    with urllib.request.urlopen(urllib.request.Request(f"http://{tor}:49000/upnp/control/hosts", data=koerper.encode(), headers=kopf), timeout=2) as a:
        return a.read(65536).decode("utf-8", "replace")


def fritz_hosts(tor: str, post=None, maximal: int = 400) -> list[dict]:
    """Die Geräteliste des Routers (FRITZ!Box, TR-064 „Hosts“, ohne Anmeldung lesbar): Name, Adresse, MAC, aktiv.
    Nur der eigene Router (private Adresse), nur lesen. Verbindungsart und Geschwindigkeit verlangen eine Anmeldung und fehlen hier."""
    try:
        if not ipaddress.ip_address(tor).is_private:
            return []
        post = post or _soap
        gesamt = min(int(re.search(r"<NewHostNumberOfEntries>(\d+)<", post(tor, "GetHostNumberOfEntries")).group(1)), maximal)
    except (ValueError, AttributeError, OSError):
        return []

    def eintrag(i):
        try:
            t = post(tor, "GetGenericHostEntry", f"<NewIndex>{i}</NewIndex>")
        except (ValueError, OSError):
            return None

        def feld(k):
            m = re.search(rf"<New{k}>([^<]*)</New{k}>", t)
            return html.unescape(m.group(1)).strip() if m else ""
        mac, ip = feld("MACAddress").lower(), feld("IPAddress")
        if not re.fullmatch(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", mac) or not re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", ip):
            return None
        return {"name": re.sub(r"[\x00-\x1f]", "", feld("HostName"))[:60], "ip": ip, "mac": mac, "aktiv": feld("Active") == "1"}
    with ThreadPoolExecutor(max_workers=8) as pool:
        return [e for e in pool.map(eintrag, range(gesamt)) if e]


def fritz_zaehler(tor: str, post=None) -> tuple[int, int] | None:
    """Live-Zähler der Internetleitung (Router, UPnP „WANCommonInterfaceConfig“, ohne Anmeldung lesbar): (empfangen, gesendet) in Bytes.
    Nur der eigene Router (private Adresse), nur lesen; bei jedem Fehler None."""
    art = "urn:schemas-upnp-org:service:WANCommonInterfaceConfig:1"
    rumpf = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
             f's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body><u:GetAddonInfos xmlns:u="{art}"/></s:Body></s:Envelope>')
    try:
        if not ipaddress.ip_address(tor).is_private:
            return None
        if post is None:
            anfrage = urllib.request.Request(f"http://{tor}:49000/igdupnp/control/WANCommonIFC1", data=rumpf.encode(),
                                             headers={"Content-Type": 'text/xml; charset="utf-8"', "SOAPAction": f'"{art}#GetAddonInfos"'})
            with urllib.request.urlopen(anfrage, timeout=2) as a:
                text = a.read(65536).decode("utf-8", "replace")
        else:
            text = post(tor)

        def zahl(*felder):
            for f in felder:
                m = re.search(rf"<New{f}>(\d+)</New{f}>", text)
                if m:
                    return int(m.group(1))
            return None
        rx, tx = zahl("X_AVM_DE_TotalBytesReceived64", "TotalBytesReceived"), zahl("X_AVM_DE_TotalBytesSent64", "TotalBytesSent")
        return (rx, tx) if rx is not None and tx is not None else None
    except (ValueError, OSError):
        return None


def karten_zaehler(karte: str, lesen=None) -> tuple[int, int] | None:
    """Empfangene und gesendete Bytes einer Netzwerkkarte dieses Rechners (/proc/net/dev)."""
    try:
        text = lesen() if lesen else Path("/proc/net/dev").read_text(encoding="utf-8")
        for zeile in text.splitlines():
            name, _, rest = zeile.partition(":")
            if name.strip() == karte and rest:
                w = rest.split()
                return int(w[0]), int(w[8])
    except (OSError, ValueError, IndexError):
        pass
    return None


def fritz_modell(tor: str, hole=None) -> str:
    """Modellname des eigenen Routers aus seiner öffentlichen Beschreibung (z. B. „FRITZ!Box 6850 LTE“); leer, wenn nicht lesbar."""
    try:
        if not ipaddress.ip_address(tor).is_private:
            return ""
        if hole is None:
            with urllib.request.urlopen(f"http://{tor}:49000/tr64desc.xml", timeout=2) as a:
                text = a.read(131072).decode("utf-8", "replace")
        else:
            text = hole(tor)
        m = re.search(r"<modelName>([^<]{1,60})</modelName>", text)
        return re.sub(r"[\x00-\x1f]", "", html.unescape(m.group(1))).strip() if m else ""
    except (ValueError, OSError):
        return ""


MARKEN = (  # (Muster im Gerätenamen, Hersteller) – nur Dinge, die der Name selbst sagt
    (r"galaxy|samsung|(^|[ -_])sm[-_ ]?[a-z]\d{3}|^[as]\d{2}( |$)", "Samsung"), (r"pixel", "Google"), (r"iphone|ipad|apple[-_ ]?tv", "Apple"),
    (r"jvc", "JVC"), (r"bravia|sony", "Sony"), (r"philips", "Philips"), (r"panasonic", "Panasonic"), (r"\blg\b|webos", "LG"),
    (r"xiaomi|redmi", "Xiaomi"), (r"oneplus", "OnePlus"), (r"huawei", "Huawei"), (r"roku", "Roku"), (r"chromecast|nest", "Google"),
)


def modell_aus_namen(art: str, namen: str, bisher: str = "") -> tuple[str, str]:
    """(Hersteller, Modell) aus dem, was Name und Kennungen eines Handys oder Fernsehers selbst verraten – nichts erfunden.
    „Galaxy A16 5G“ → Samsung Galaxy A16 5G, „A16 von Peter“ → Samsung Galaxy A16, „JVC Smart TV …“ → JVC."""
    if art not in ("Handy", "TV"):
        return "", ""
    text = re.sub(r"\s+", " ", re.sub(r"[-_]+", " ", namen)).strip()
    marke = next((h for p, h in MARKEN if re.search(p, text, re.I)), "")
    modell = ""
    if art == "Handy":
        g = re.search(r"galaxy ([a-z]\d{1,3}(?: ?(?:5g|plus|ultra|fe))?)", text, re.I) or re.match(r"([as]\d{2})(?: |$)", text, re.I)
        if g and marke == "Samsung":
            modell = f"Samsung Galaxy {g.group(1).upper()}"
        elif (p := re.search(r"pixel ?(\d{1,2}[a-z]?(?: pro)?)", text, re.I)) and marke == "Google":
            modell = f"Google Pixel {p.group(1)}"
    if not modell and bisher:
        modell = bisher
    return marke, modell


def ohne_domain(n: str) -> str:
    """„Galaxy-A16-5G.fritz.box“ → „Galaxy-A16-5G“; Adressen und Namen mit Leerzeichen bleiben."""
    return n if re.fullmatch(r"[0-9.]+", n) or " " in n or "." not in n else n.split(".")[0]


def schoen(n: str) -> str:
    """„Galaxy-A16-5G.fritz.box“ → „Galaxy A16 5G“; ein angehängtes „von <Name>“ fällt weg."""
    n = re.sub(r"\s+", " ", re.sub(r"[-_]+", " ", ohne_domain(n))).strip()
    return re.sub(r"\s+(von|vom)\s+.*$", "", n, flags=re.I)


def benennen(kandidaten: list[str], txt: dict | None = None, beschreibung: dict | None = None, bevorzugt: str = "") -> tuple[str, str, list[str]]:
    """Wählt aus allen Namen, die ein Gerät im Netz trägt, einen Anzeigenamen und ein Modell.
    Rückgabe: (Name, Modell, alle brauchbaren Kennungen). Leerer Name = nichts Brauchbares (Rückfall auf Hersteller · Nummer)."""
    txt, beschreibung = txt or {}, beschreibung or {}
    alle = []
    bev = ohne_domain((bevorzugt or "").strip())  # der Name, den der Router führt – so heißt das Gerät auch dort
    if bev and ALLGEMEIN.search(bev):
        bev = ""
    for n in ([bev] if bev else []) + list(kandidaten):
        n = (n or "").strip()
        n = ohne_domain(n)
        if n and n not in alle:
            alle.append(n)
    brauchbar = [n for n in alle if not ALLGEMEIN.search(n)]
    freundlich = txt.get("fn") or beschreibung.get("name") or ""
    # Der Routername gewinnt – außer er ist ein einziges langes Wort ohne Trenner (jvcsmarttvwohnzimmer) und es gibt einen lesbaren Anzeigenamen
    bev_gut = bev and (re.search(r"[-_ ]", bev) or not freundlich or len(bev) < 14)
    name = (bev if bev_gut else "") or freundlich or next((n for n in brauchbar if MODELL.search(n)), "") or (brauchbar[0] if brauchbar else "")
    modell_txt = txt.get("md") or txt.get("model") or txt.get("ty") or beschreibung.get("modell") or txt.get("product") or txt.get("usb_mdl") or ""
    modell = next((n for n in brauchbar if MODELL.search(n) and n != name), "") if not modell_txt else modell_txt
    if not modell and name and MODELL.search(name) and not freundlich:
        modell = ""  # der Name ist selbst das Modell – nicht doppelt anzeigen
    name, modell = (re.sub(r"\s+", " ", re.sub(r"[-_]+", " ", name)).strip() if bev_gut else schoen(name) if name and not freundlich else name), schoen(modell) if modell and "." not in modell and " " not in modell else modell
    kennungen = [n for n in alle if n not in (name,)][:8]
    return name, ("" if modell == name else modell), kennungen


def rundruf(netz, run, ausser=()) -> None:
    """Ein Ping an jede Adresse des eigenen kleinen Netzes. Es zählt nicht die Antwort, sondern dass der Rechner dabei
    per ARP nach dem Gerät fragt und es danach in der Nachbartabelle steht – auch wenn es Pings verwirft."""
    if netz.num_addresses > 1024:  # größer als /22: nicht im Haus-Maßstab, nichts durchprobieren
        return

    def ein(ip):
        try:
            run("ping", "-c", "1", "-W", "1", "-n", ip, zeit=4)
        except Exception:  # noqa: BLE001 – unbeantwortete Adressen sind der Normalfall
            pass
    with ThreadPoolExecutor(max_workers=100) as pool:
        list(pool.map(ein, [str(h) for h in netz.hosts() if str(h) not in ausser]))


def agenda_lesen(datei) -> dict:
    try:
        roh = json.loads(Path(datei).read_text())
    except (OSError, ValueError, TypeError):
        return {}
    ok = {}
    for k, e in (roh.items() if isinstance(roh, dict) else ()):
        try:
            ipaddress.ip_address(e["ip"])
            ok[str(k)] = {"ip": e["ip"], "mac": str(e.get("mac", "")), "name": str(e["name"])[:60], "gruppe": e["gruppe"] if e["gruppe"] in SYMBOL else "Gerät",
                          "hersteller": str(e.get("hersteller", ""))[:60], "modell": str(e.get("modell", ""))[:60], "kennungen": [str(x)[:80] for x in e.get("kennungen", [])][:8] if isinstance(e.get("kennungen", []), list) else [], "zuerst": int(e["zuerst"]), "zuletzt": int(e["zuletzt"])}
        except (KeyError, ValueError, TypeError):
            continue
    return ok


def agenda_schreiben(datei, daten: dict) -> None:
    ziel = Path(datei)
    try:
        ziel.parent.mkdir(parents=True, exist_ok=True)
        tmp = ziel.with_suffix(".tmp")
        tmp.write_text(json.dumps(daten, indent=1, ensure_ascii=False))
        os.chmod(tmp, 0o600)
        tmp.replace(ziel)
    except OSError:
        pass  # schreibgeschütztes Home: die Agenda gilt dann nur bis zum Beenden


def _verbindung(d: dict) -> str:
    """„WLAN · 72 Mbit/s“ / „LAN 4 · 1000 Mbit/s“ aus einem Dashboard-Eintrag; leer ohne Angabe."""
    if not d or not d.get("online") or not d.get("art"):
        return ""
    ziel = "WLAN" if d["art"] == "802.11" else f"LAN {d['port']}" if d.get("port") else "LAN"
    return f"{ziel} · {d['speed']} Mbit/s" if d.get("speed") else ziel


def geraetemodell() -> str:
    """Modell dieses Rechners aus der Firmware-Tabelle (DMI), z. B. „HP EliteDesk 700 G1 MT“."""
    try:
        t = Path("/sys/class/dmi/id/product_name").read_text().strip()
        return "" if t.lower() in ("", "to be filled by o.e.m.", "system product name", "default string") else t[:60]
    except OSError:
        return ""


def sortiert(k: dict):
    rang = {"Rechner": 1, "Drucker": 2, "TV": 3, "VM": 4, "Handy": 5, "Gerät": 6}
    return (not k["ich"], rang.get(k["art"], 9), ipaddress.ip_address(k["ip"]))


class Heimnetz:
    """Entdeckt Geräte im Netz der Standardroute. Ergebnis kurz zwischengespeichert (mDNS braucht ein, zwei Sekunden)."""
    aktionen: tuple = ()

    def __init__(self, run=None, gateway=None, tabelle=None, name=None, jetzt=time.monotonic, gueltig: float = 20.0,
                 suche=False, agenda=None, uhr=time.time, ptr=None, ssdp=None, fritz=None, dashboard=None, routermodell=None, wan=None, karten=None):
        self.run = run or lauf
        self.suche, self.agenda, self.uhr, self._bekannt, self._rundruf = suche, agenda, uhr, None, None
        self.ptr, self.ssdp, self._ssdp_daten, self._ssdp_zeit, self._ptr_merk, self.fritz = ptr, ssdp, {}, None, {}, fritz
        self.routermodell, self._rmodell = routermodell, None  # (Zeit, Name)
        self.dashboard, self._dash = dashboard, None  # (Zeit, Daten oder None bei Fehler)
        self.gateway = gateway
        self.tabelle = tabelle
        self.wan, self.karten, self._weg = wan, karten, None  # Zähler der Internetleitung / der eigenen Netzwerkkarte; _weg = (Router, Karte, eigene Adresse)
        self._fehl = {}  # Adresse → Prüfungen in Folge ohne Antwort
        self.name = name or os.uname().nodename
        self.jetzt, self.gueltig, self._merk = jetzt, gueltig, None

    def _versuch(self, *befehl, zeit=6) -> str:
        try:
            return self.run(*befehl, zeit=zeit)
        except Exception:  # noqa: BLE001 – fehlende Werkzeuge dürfen die Karte nie verhindern
            return ""

    def _offline(self, karten, netz, ausser=frozenset()) -> list:
        """Agenda fortschreiben und die Geräte als „offline“-Karten liefern, die gerade nicht im Netz sind."""
        jetzt = int(self.uhr())
        bekannt = self._bekannt if self._bekannt is not None else (agenda_lesen(self.agenda) if self.agenda else {})
        alt = json.dumps(bekannt, sort_keys=True)
        for schl in [s_ for s_ in bekannt if s_ in ausser]:
            del bekannt[schl]  # der Router selbst gehört nicht in die Agenda der Geräte
        gesehen = set()
        for k in karten:
            schl = k["mac"] or "ip:" + k["ip"]
            gesehen.add(schl)
            e = bekannt.get(schl)
            k["zuletzt"] = jetzt
            bekannt[schl] = {"ip": k["ip"], "mac": k["mac"], "name": k["name"], "gruppe": k["gruppe"], "hersteller": k["hersteller"], "modell": k["modell"], "kennungen": k["kennungen"],
                             "zuerst": e["zuerst"] if e else jetzt, "zuletzt": e["zuletzt"] if e and jetzt - e["zuletzt"] < 300 and e["ip"] == k["ip"] and e["name"] == k["name"] else jetzt}
        for schl in [s for s, e in bekannt.items() if s not in gesehen and jetzt - e["zuletzt"] > VERGESSEN_NACH]:
            del bekannt[schl]
        vorhanden = {k["id"] for k in karten}
        aus = []
        for schl, e in bekannt.items():
            if schl in gesehen or f"lan:{e['ip']}" in vorhanden or not self._im_netz(e["ip"], netz):
                continue
            aus.append({"id": f"lan:{e['ip']}", "name": e["name"], "art": f"{SYMBOL[e['gruppe']]} {e['gruppe']}", "laeuft": False, "netz": NETZ,
                        "weitere": [], "ip": e["ip"], "fest": True, "mac": e["mac"], "hersteller": e["hersteller"], "modell": e["modell"], "kennungen": e["kennungen"], "gruppe": e["gruppe"], "zuletzt": e["zuletzt"], "verbindung": "", "system": "", "gast": False})
        self._bekannt = bekannt
        if self.agenda and json.dumps(bekannt, sort_keys=True) != alt:
            agenda_schreiben(self.agenda, bekannt)
        return aus

    def _ping(self, ip: str) -> bool:
        try:
            self.run("ping", "-c", "1", "-W", "1", "-n", "-q", ip, zeit=4)
            return True
        except FileNotFoundError:
            return True  # ohne ping nichts beweisen können: lieber anzeigen als verschwinden lassen
        except Exception:  # noqa: BLE001 – keine Antwort ist der Normalfall bei Toten (und bei Geräten, die Pings verwerfen)
            return False

    def _tote(self, adressen, nach: dict, ausser=()) -> set:
        """Aktive Prüfung: Die Nachbartabelle des Kernels und die „aktiv“-Meldung des Routers halten ein ausgeschaltetes Gerät
        minutenlang für da. Alles, was der Kernel nicht eben erst bestätigt hat (REACHABLE), wird angepingt; wer TOT_NACH Mal
        hintereinander nicht antwortet, gilt als weg. Eine Antwort oder eine frische Bestätigung setzt den Zähler zurück."""
        pruef = [ip for ip in adressen if ip not in ausser and nach.get(ip, {}).get("zustand") != "REACHABLE"]
        for ip in [i for i in self._fehl if i not in pruef]:
            del self._fehl[ip]
        if not pruef:
            return set()
        with ThreadPoolExecutor(max_workers=16) as pool:
            antwort = dict(zip(pruef, pool.map(self._ping, pruef)))
        for ip, ok in antwort.items():
            if ok:
                self._fehl.pop(ip, None)
            else:
                self._fehl[ip] = self._fehl.get(ip, 0) + 1
        return {ip for ip, n in self._fehl.items() if n >= TOT_NACH}

    def vergessen(self, kennung: str) -> None:
        """Nimmt ein Gerät aus der Agenda (kommt es wieder ins Netz, wird es neu aufgenommen)."""
        ip = str(kennung).removeprefix("lan:")
        try:
            ipaddress.ip_address(ip)
        except ValueError as e:
            raise ValueError("Das ist keine Geräteadresse.") from e
        bekannt = self._bekannt if self._bekannt is not None else (agenda_lesen(self.agenda) if self.agenda else {})
        self._bekannt = {s: e for s, e in bekannt.items() if e["ip"] != ip}
        if self.agenda:
            agenda_schreiben(self.agenda, self._bekannt)
        self._merk = None

    def neu_suchen(self) -> None:
        self._merk = self._rundruf = self._ssdp_zeit = self._dash = None
        self._ptr_merk = {}

    def _router_modell(self, tor: str) -> str:
        """Modellname des Routers, eine Stunde zwischengespeichert (leer = unbekannt, nach 10 Minuten neuer Versuch)."""
        if not self.routermodell:
            return ""
        t = self.jetzt()
        if self._rmodell and t - self._rmodell[0] < (3600 if self._rmodell[1] else 600):
            return self._rmodell[1]
        try:
            name = self.routermodell(tor) or ""
        except Exception:  # noqa: BLE001
            name = ""
        self._rmodell = (t, name)
        return name

    def _dashboard_lesen(self):
        """Geräteliste des Dashboards, eine Minute zwischengespeichert; bei Fehler zwei Minuten Ruhe, None = nicht erreichbar/aus."""
        if not self.dashboard:
            return None
        t = self.jetzt()
        if self._dash and t - self._dash[0] < (60 if self._dash[1] is not None else 120):
            return self._dash[1]
        try:
            daten = self.dashboard() or None
        except Exception:  # noqa: BLE001 – ohne Dashboard geht es mit den anderen Quellen weiter
            daten = None
        self._dash = (t, daten)
        return daten

    def _ssdp_lesen(self, netz) -> dict:
        """UPnP-Beschreibungen (Modellnamen), höchstens einmal pro Minute, nur bei eingeschalteter aktiver Suche."""
        if not self.ssdp or not (self.suche() if callable(self.suche) else self.suche):
            return self._ssdp_daten
        if self._ssdp_zeit is None or self.jetzt() - self._ssdp_zeit >= 60:
            try:
                self._ssdp_daten = self.ssdp(netz)
            except Exception:  # noqa: BLE001
                pass
            self._ssdp_zeit = self.jetzt()
        return self._ssdp_daten

    def _vm_macs(self) -> dict:
        """MACs lokaler libvirt-VMs (eingestellte Quelle, Benutzer-Sitzung und System); ohne libvirt leer."""
        try:
            import einstellungen
            adressen = list(dict.fromkeys([os.environ.get("HOMELAB_LIBVIRT") or einstellungen.libvirt_adresse(),
                                           "qemu:///session", "qemu:///system"]))
        except Exception:  # noqa: BLE001
            adressen = ["qemu:///session", "qemu:///system"]
        macs = {}
        for adr in adressen:
            liste = self._versuch("virsh", "-c", adr, "list", "--all", "--name")
            namen = [n.strip() for n in liste.split("\n") if n.strip()]
            macs.update(domaenen(liste, {n: self._versuch("virsh", "-c", adr, "domiflist", n) for n in namen}))
        return macs

    def _gateway(self):
        if self.gateway:
            return self.gateway()
        import router
        return router.gateway()

    def lesen(self):
        t = self.jetzt()
        if self._merk and t - self._merk[0] < self.gueltig:
            return self._merk[1]
        erg = self._entdecken()
        self._merk = (t, erg)
        return erg

    def _entdecken(self):
        tor, karte = self._gateway()
        if not tor:
            raise ValueError("kein Heimnetz gefunden (keine Standardroute)")
        eigene = eigene_adresse(self._versuch("ip", "-4", "-o", "addr", "show", "dev", karte)) if karte else ""
        netz = ipaddress.ip_interface(f"{eigene}/24").network if eigene else ipaddress.ip_network(f"{tor}/24", strict=False)
        self._weg = (tor, karte, eigene)
        if self.tabelle is None:
            self.tabelle = lade_hersteller()
        if (self.suche() if callable(self.suche) else self.suche) and (self._rundruf is None or self.jetzt() - self._rundruf >= 60):
            rundruf(netz, self._versuch, ausser=(tor,))  # höchstens einmal pro Minute
            self._rundruf = self.jetzt()
        with ThreadPoolExecutor(max_workers=4) as pool:  # die Abfragen laufen gleichzeitig
            f_ssdp = pool.submit(self._ssdp_lesen, netz)
            f_nach = pool.submit(self._versuch, "ip", "-4", "neigh")
            f_mdns = pool.submit(self._versuch, "avahi-browse", "-a", "-t", "-r", "-p", "-k")
            f_cups = pool.submit(self._versuch, "lpstat", "-v")
            nach = {n["ip"]: n for n in nachbarn(f_nach.result())}
            namen, druck = mdns(f_mdns.result()), cups(f_cups.result())
            beschr = f_ssdp.result()
        dash = self._dashboard_lesen()
        router = []
        if self.fritz:
            try:
                router = self.fritz(tor)
            except Exception:  # noqa: BLE001 – ohne Router-Liste geht es ohne
                router = []
        router += [{"name": e["name"], "ip": e["ip"], "mac": e["mac"], "aktiv": e["online"]} for e in (dash or [])]  # Dashboard zuletzt: sein Anzeigename gewinnt
        d_mac = {e["mac"]: e for e in (dash or [])}
        r_mac = {}
        for h_ in sorted(router, key=lambda h_: h_["aktiv"]):  # aktive Einträge gewinnen vor alten gleicher MAC
            r_mac[h_["mac"]] = h_
        r_ip = {h_["ip"]: h_ for h_ in router if h_["aktiv"]}
        adressen = set(nach) | set(namen) | set(druck) | set(r_ip)  # auch Geräte, die der Router als aktiv meldet, aber nicht auf Ping/ARP antworten
        if eigene:
            adressen.add(eigene)
        adressen.discard(tor)  # der Router steht oben im Plan
        adressen = [ip for ip in adressen if self._im_netz(ip, netz)]
        tot = self._tote(adressen, nach, ausser=(eigene, tor))
        adressen = [ip for ip in adressen if ip not in tot]  # Tote kommen als „offline“ aus der Agenda, nicht als lebende Karte
        leer = {"host": "", "namen": [], "dienste": set(), "txt": {}}
        ptr = {}
        if self.ptr and tor:  # alle Namen, die der Router für ein Gerät kennt (DHCP-Hostnamen)
            jetzt = self.jetzt()
            offen = [ip for ip in adressen if ip not in self._ptr_merk or jetzt - self._ptr_merk[ip][0] > (600 if self._ptr_merk[ip][1] else 120)]
            with ThreadPoolExecutor(max_workers=16) as pool:  # nur neue oder abgelaufene Adressen; Namen ändern sich selten
                for ip, namen_ in zip(offen, pool.map(lambda ip: self.ptr(ip, tor), offen)):
                    self._ptr_merk[ip] = (jetzt, namen_)
            ptr = {ip: self._ptr_merk[ip][1] for ip in adressen if ip in self._ptr_merk}
        ohne_namen = [ip for ip in adressen if ip != eigene and not ptr.get(ip) and not druck.get(ip) and not namen.get(ip, leer)["host"]
                      and not namen.get(ip, leer)["namen"]]
        with ThreadPoolExecutor(max_workers=8) as pool:  # System-DNS nur für Geräte, die sonst keinen Namen haben
            dns = dict(zip(ohne_namen, pool.map(self._rueckwaerts, ohne_namen)))
        karten = []
        for ip in adressen:
            n, m = nach.get(ip, {}), namen.get(ip, leer)
            fh = (r_mac.get(n.get("mac", "")) if n.get("mac") else None) or r_ip.get(ip) or {}
            mac = n.get("mac", "") or fh.get("mac", "")
            ich = ip == eigene
            hers = hersteller(mac, self.tabelle) if mac else ""
            b = beschr.get(ip, {})
            d = d_mac.get(mac, {})
            if ich:
                echt, modell, kennungen, alle = self.name, geraetemodell(), [], self.name
            else:
                kand = [druck.get(ip, "")] + ptr.get(ip, []) + [m["host"]] + m["namen"] + [dns.get(ip, "")]
                echt, modell, kennungen = benennen(kand, m["txt"], b, fh.get("name", ""))
                if not echt and d.get("system") == "FRITZ!OS":
                    echt = "FRITZ!Box"  # der Router selbst, auch unter einer zweiten Adresse (gleiche MAC)
                if d.get("system") == "FRITZ!OS" and not modell:
                    modell = self._router_modell(tor)
                gm = re.fullmatch(r"(CT|VM) (\d{3,9}) (.{1,50})", d.get("gast_name", ""))
                if gm:  # Proxmox kennt den Gast beim Namen: „adguard“ statt „PC 192 168 178 212“
                    echt, modell = gm.group(3).strip(), modell or f"{'Container' if gm.group(1) == 'CT' else 'VM'} {gm.group(2)}"
                alle = " ".join([echt, modell, *kennungen, m["txt"].get("md", ""), b.get("modell", ""), b.get("name", ""), d.get("system", "")])
            art = "Rechner" if ich else bestimmen(mac, m["dienste"], druck.get(ip, ""), alle, b.get("hersteller") or hers)
            marke, aus_name = ("", "") if ich else modell_aus_namen(art, alle)
            if aus_name and (not modell or modell == "Android"):
                modell = aus_name
            if d.get("system") == "Proxmox VE" and not modell:
                modell = "Proxmox VE"
            if d.get("system") == "FRITZ!OS":
                marke = marke or "AVM"
            nr = ip.rsplit(".", 1)[-1]
            ersatz = f"TV · {nr}" if art == "TV" else f"{kurz(hers)} · {nr}" if hers else ("Handy · " + nr if mac and zufaellig(mac) else f"Gerät · {nr}")
            karten.append({"id": f"lan:{ip}", "name": echt or ersatz, "modell": modell, "kennungen": kennungen,
                           "verbindung": _verbindung(d), "system": d.get("system", ""), "gast": d.get("gast", False),
                           "art": f"{SYMBOL[art]} {'Dieser Rechner' if ich else art}",
                           "laeuft": True, "netz": NETZ, "weitere": [], "ip": ip, "fest": True,
                           "mac": mac, "hersteller": b.get("hersteller") or marke or hers, "gruppe": art, "ich": ich, "_ich": ich, "_art": art})
        # Die zweite Adresse der FRITZ!Box (gleiche MAC wie das Gateway) ist kein eigenes Gerät, sondern gehört zum Router
        rmac = (nach.get(tor, {}).get("mac") or (r_ip.get(tor) or {}).get("mac") or "") if tor else ""
        zusatz = [k["ip"] for k in karten if rmac and k["mac"] == rmac]
        karten = [k for k in karten if not (rmac and k["mac"] == rmac)]
        karten.sort(key=lambda k: sortiert({**k, "art": k["_art"]}))
        for k in karten:
            k.pop("ich"), k.pop("_art")
        karten += self._offline(karten, netz, {rmac} if rmac else set())
        verknuepfen(karten, self._vm_macs())
        for k in karten:
            k.pop("_ich", None)
        quellen = [{"name": "Nachbartabelle", "ok": bool(nach)}, {"name": "mDNS", "ok": bool(namen)},
                   {"name": "Router-Liste", "ok": bool(router) if self.fritz else None},
                   {"name": "Dashboard", "ok": (dash is not None) if self.dashboard else None},
                   {"name": "Ping-Rundruf", "ok": True if self._rundruf is not None else None}, {"name": "UPnP", "ok": bool(beschr) if self.ssdp else None}]
        router_ = {"ip": tor, "weitere": zusatz, "modell": self._router_modell(tor) if tor else "", "hersteller": "AVM",
                   "mobil": getattr(dash, "mobil", "") or ""}  # Mobilrufnummer der Box; leer = wird nicht angezeigt
        return [{"id": NETZ, "name": "Heimnetz", "sub": str(netz), "quellen": quellen, "router": router_}], karten

    @staticmethod
    def _im_netz(ip, netz) -> bool:
        try:
            return ipaddress.ip_address(ip) in netz
        except ValueError:
            return False

    def _rueckwaerts(self, ip: str) -> str:
        """Name aus dem DNS (AdGuard kennt oft die Geräte), kurz begrenzt."""
        z = self._versuch("getent", "hosts", ip, zeit=2).split()
        return z[1].split(".")[0] if len(z) > 1 and not z[1].replace(".", "").isdigit() else ""

    def zaehler(self):
        """Echte Zähler für die Leitungen oben im Netzplan: die Internetleitung („wan“) und dieser Rechner."""
        if not self._weg:
            return {}
        tor, karte, eigene = self._weg
        erg = {}
        if self.wan and (w := self.wan(tor)):
            erg["wan"] = w
        if self.karten and karte and eigene and (k := self.karten(karte)):
            erg[f"lan:{eigene}"] = k
        return erg

    def gaeste(self):
        return []
