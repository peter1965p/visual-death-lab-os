"""Geräte im Heimnetz entdecken: Nachbartabelle, mDNS, Hersteller-Liste, CUPS und – abschaltbar – ein Ping-Rundruf im
eigenen /24-Netz, damit auch Geräte im Standby (Fernseher, Handys) in der Nachbartabelle stehen.

Kein Portscan, keine Zugangsdaten. Jedes gesehene Gerät kommt in die Agenda (bekannt.json im Benutzerordner):
was ausgeht, bleibt als „offline“ stehen und wird beim Wiederkommen automatisch wieder aufgenommen.
Die Karten sind fest (nicht umsteckbar)."""
import ipaddress
import json
import os
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

NETZ = "lan:heim"
BEKANNT = Path.home() / ".config" / "visual-death-homelab" / "bekannt.json"
VERGESSEN_NACH = 90 * 86400  # Geräte, die so lange fehlen, fallen aus der Agenda
OUI = (Path("/usr/share/hwdata/oui.txt"), Path("/usr/share/ieee-data/oui.txt"))
# Adressbereiche, an denen man virtuelle Maschinen und Container sofort erkennt
VIRTUELL = {"52:54:00": "QEMU/KVM", "bc:24:11": "Proxmox", "02:42:ac": "Docker"}
DRUCKER = {"_ipp._tcp", "_ipps._tcp", "_printer._tcp", "_pdl-datastream._tcp", "_uscan._tcp", "_scanner._tcp"}
RECHNER = {"_workstation._tcp", "_ssh._tcp", "_sftp-ssh._tcp", "_smb._tcp"}
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-", re.I)
HANDY = re.compile(r"android|iphone|ipad|galaxy|pixel|oneplus|xiaomi|redmi|huawei|samsung-sm|sm-[a-z]\d", re.I)
TV = {"_googlecast._tcp", "_androidtvremote2._tcp", "_amzn-wplay._tcp"}
FERNSEHER = re.compile(r"(^|[-_ ])tv([-_ ]|$)|bravia|chromecast|shield|fire[-_ ]?tv|fernseher|androidtv|smarttv", re.I)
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
        g = geraete.setdefault(f[7], {"host": "", "namen": [], "dienste": set()})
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


def bestimmen(mac, dienste, drucker_name, name="") -> str:
    if drucker_name or dienste & DRUCKER:
        return "Drucker"
    if mac and any(mac.startswith(v) for v in ("52:54:00", "bc:24:11", "02:42:ac")):
        return "VM"
    if dienste & TV or FERNSEHER.search(name):
        return "TV"
    if HANDY.search(name) or (mac and zufaellig(mac) and not dienste & RECHNER):
        return "Handy"
    if dienste & RECHNER or name:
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
                          "hersteller": str(e.get("hersteller", ""))[:60], "zuerst": int(e["zuerst"]), "zuletzt": int(e["zuletzt"])}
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


def sortiert(k: dict):
    rang = {"Rechner": 1, "Drucker": 2, "TV": 3, "VM": 4, "Handy": 5, "Gerät": 6}
    return (not k["ich"], rang.get(k["art"], 9), ipaddress.ip_address(k["ip"]))


class Heimnetz:
    """Entdeckt Geräte im Netz der Standardroute. Ergebnis kurz zwischengespeichert (mDNS braucht ein, zwei Sekunden)."""
    aktionen: tuple = ()

    def __init__(self, run=None, gateway=None, tabelle=None, name=None, jetzt=time.monotonic, gueltig: float = 20.0,
                 suche=False, agenda=None, uhr=time.time):
        self.run = run or lauf
        self.suche, self.agenda, self.uhr, self._bekannt, self._rundruf = suche, agenda, uhr, None, None
        self.gateway = gateway
        self.tabelle = tabelle
        self.name = name or os.uname().nodename
        self.jetzt, self.gueltig, self._merk = jetzt, gueltig, None

    def _versuch(self, *befehl, zeit=6) -> str:
        try:
            return self.run(*befehl, zeit=zeit)
        except Exception:  # noqa: BLE001 – fehlende Werkzeuge dürfen die Karte nie verhindern
            return ""

    def _offline(self, karten, netz) -> list:
        """Agenda fortschreiben und die Geräte als „offline“-Karten liefern, die gerade nicht im Netz sind."""
        jetzt = int(self.uhr())
        bekannt = self._bekannt if self._bekannt is not None else (agenda_lesen(self.agenda) if self.agenda else {})
        alt = json.dumps(bekannt, sort_keys=True)
        gesehen = set()
        for k in karten:
            schl = k["mac"] or "ip:" + k["ip"]
            gesehen.add(schl)
            e = bekannt.get(schl)
            k["zuletzt"] = jetzt
            bekannt[schl] = {"ip": k["ip"], "mac": k["mac"], "name": k["name"], "gruppe": k["gruppe"], "hersteller": k["hersteller"],
                             "zuerst": e["zuerst"] if e else jetzt, "zuletzt": e["zuletzt"] if e and jetzt - e["zuletzt"] < 300 and e["ip"] == k["ip"] and e["name"] == k["name"] else jetzt}
        for schl in [s for s, e in bekannt.items() if s not in gesehen and jetzt - e["zuletzt"] > VERGESSEN_NACH]:
            del bekannt[schl]
        vorhanden = {k["id"] for k in karten}
        aus = []
        for schl, e in bekannt.items():
            if schl in gesehen or f"lan:{e['ip']}" in vorhanden or not self._im_netz(e["ip"], netz):
                continue
            aus.append({"id": f"lan:{e['ip']}", "name": e["name"], "art": f"{SYMBOL[e['gruppe']]} {e['gruppe']}", "laeuft": False, "netz": NETZ,
                        "weitere": [], "ip": e["ip"], "fest": True, "mac": e["mac"], "hersteller": e["hersteller"], "gruppe": e["gruppe"], "zuletzt": e["zuletzt"]})
        self._bekannt = bekannt
        if self.agenda and json.dumps(bekannt, sort_keys=True) != alt:
            agenda_schreiben(self.agenda, bekannt)
        return aus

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
        self._merk = self._rundruf = None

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
        if self.tabelle is None:
            self.tabelle = lade_hersteller()
        if (self.suche() if callable(self.suche) else self.suche) and (self._rundruf is None or self.jetzt() - self._rundruf >= 60):
            rundruf(netz, self._versuch, ausser=(tor,))  # höchstens einmal pro Minute
            self._rundruf = self.jetzt()
        with ThreadPoolExecutor(max_workers=3) as pool:  # die drei Abfragen laufen gleichzeitig
            f_nach = pool.submit(self._versuch, "ip", "-4", "neigh")
            f_mdns = pool.submit(self._versuch, "avahi-browse", "-a", "-t", "-r", "-p", "-k")
            f_cups = pool.submit(self._versuch, "lpstat", "-v")
            nach = {n["ip"]: n for n in nachbarn(f_nach.result())}
            namen, druck = mdns(f_mdns.result()), cups(f_cups.result())
        adressen = set(nach) | set(namen) | set(druck)
        if eigene:
            adressen.add(eigene)
        adressen.discard(tor)  # der Router steht oben im Plan
        adressen = [ip for ip in adressen if self._im_netz(ip, netz)]
        leer = {"host": "", "namen": [], "dienste": set()}
        ohne_namen = [ip for ip in adressen if ip != eigene and not druck.get(ip) and not namen.get(ip, leer)["host"]
                      and not namen.get(ip, leer)["namen"]]
        with ThreadPoolExecutor(max_workers=8) as pool:  # DNS-Rückfrage nur für Geräte ohne mDNS-Namen
            dns = dict(zip(ohne_namen, pool.map(self._rueckwaerts, ohne_namen)))
        karten = []
        for ip in adressen:
            n, m = nach.get(ip, {}), namen.get(ip, leer)
            mac = n.get("mac", "")
            ich = ip == eigene
            hers = hersteller(mac, self.tabelle) if mac else ""
            echt = self.name if ich else (druck.get(ip) or m["host"] or (m["namen"][0] if m["namen"] else "") or dns.get(ip, ""))
            if UUID.match(echt or "") or re.search(r"[0-9a-f]{16,}", echt or ""):
                echt = ""  # kryptische Kennung statt eines Namens
            art = "Rechner" if ich else bestimmen(mac, m["dienste"], druck.get(ip, ""), echt)
            ersatz = f"TV · {ip.rsplit('.', 1)[-1]}" if art == "TV" else f"{kurz(hers)} · {ip.rsplit('.', 1)[-1]}" if hers else (f"{art} · {ip.rsplit('.', 1)[-1]}" if art == "TV" else "Handy · " + ip.rsplit(".", 1)[-1] if mac and zufaellig(mac) else f"Gerät · {ip.rsplit('.', 1)[-1]}")
            karten.append({"id": f"lan:{ip}", "name": echt or ersatz,
                           "art": f"{SYMBOL[art]} {'Dieser Rechner' if ich else art}",
                           "laeuft": True, "netz": NETZ, "weitere": [], "ip": ip, "fest": True,
                           "mac": mac, "hersteller": hers, "gruppe": art, "ich": ich, "_ich": ich, "_art": art})
        karten.sort(key=lambda k: sortiert({**k, "art": k["_art"]}))
        for k in karten:
            k.pop("ich"), k.pop("_art")
        karten += self._offline(karten, netz)
        verknuepfen(karten, self._vm_macs())
        for k in karten:
            k.pop("_ich", None)
        return [{"id": NETZ, "name": "Heimnetz", "sub": str(netz)}], karten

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
        return {}

    def gaeste(self):
        return []
