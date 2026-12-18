#!/usr/bin/env python3
"""HomeLab-Dienst: liest Docker und libvirt aus, steckt auf Wunsch um und liefert die Oberfläche.

Lauscht nur auf 127.0.0.1. Jeder Aufruf der Schnittstelle braucht das Zufalls-Token dieses Starts.
Wer den Dienst bedienen darf, braucht die Gruppen docker und libvirt (das entspricht Administratorrechten)."""
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aktualisieren  # noqa: E402
import anlegen  # noqa: E402
import dashboard  # noqa: E402
import einstellungen  # noqa: E402
import firewall  # noqa: E402
import lan  # noqa: E402
import pruefen  # noqa: E402
import router  # noqa: E402
import speicher  # noqa: E402

try:
    import proxmox  # noqa: E402
except ImportError:  # fehlt beim ersten Lauf eines alten Updaters; HomeNet muss trotzdem starten
    proxmox = None

WEB = Path(__file__).resolve().parent / "web"
NEUSTART = None  # setzt das Desktop-Programm: nach einem Update neu starten


def virsh() -> tuple:
    """virsh mit der gewählten Quelle (Einstellungen; die Umgebungsvariable HOMELAB_LIBVIRT geht vor)."""
    return ("virsh", "-c", einstellungen.libvirt_adresse())


def freundlich(art: str, fehler) -> str:
    """Technische Fehler in einen Satz übersetzen, den man versteht."""
    t = str(fehler)
    if art == "docker" and ("docker.sock" in t or "docker API" in t):
        return "Docker: Der Dienst läuft nicht (auf diesem Rechner nicht gestartet)."
    if art == "virt" and ("virtqemud-sock" in t or "libvirt-sock" in t or "Failed to connect socket" in t):
        return (f"Virtuelle Maschinen: libvirt unter {einstellungen.libvirt_adresse()} nicht erreichbar. "
                "Laufen die VMs unter deinem Benutzer, stell in den Einstellungen auf „Benutzer-Sitzung“ um.")
    if "ist nicht installiert" in t:
        return f"{QUELLEN.get(art, art)}: {t}"
    return f"{QUELLEN.get(art, art)}: {t}"


QUELLEN = {"docker": "Docker", "virt": "Virtuelle Maschinen", "lan": "Heimnetz"}
FEST = {"host", "none"}  # Docker-Netze, in die man nicht live umstecken kann


class Fehler(Exception):
    pass


def prozent(text) -> float | None:
    try:
        return float(str(text).strip().rstrip("%"))
    except ValueError:
        return None


def groesse(text) -> int:
    """„12.5MiB“ → Bytes."""
    m = re.match(r"\s*([\d.]+)\s*([kKMGT]?)(i?)B", str(text))
    if not m:
        return 0
    stufe = " KMGT".index(m.group(2).upper() or " ")
    return int(float(m.group(1)) * (1024 if m.group(3) else 1000) ** stufe)


def rechner(proc=Path("/proc")) -> dict:
    werte = {z.split(":")[0]: int(z.split()[1]) * 1024 for z in (proc / "meminfo").read_text().split("\n") if z}
    zeiten = [int(x) for x in (proc / "stat").read_text().split("\n")[0].split()[1:9]]
    return {"name": os.uname().nodename, "kerne": os.cpu_count(), "ram": werte["MemTotal"] - werte["MemAvailable"],
            "ram_max": werte["MemTotal"], "cpu_ticks": [sum(zeiten), zeiten[3] + zeiten[4]]}


def lauf(*befehl, zeit: int = 60) -> str:
    try:
        r = subprocess.run(befehl, capture_output=True, text=True, errors="replace", timeout=zeit,
                           env={**os.environ, "LC_ALL": "C.UTF-8"})
    except FileNotFoundError as e:
        raise Fehler(f"{befehl[0]} ist nicht installiert.") from e
    except subprocess.TimeoutExpired as e:
        raise Fehler(f"{befehl[0]} antwortet nicht.") from e
    if r.returncode:
        raise Fehler((r.stderr or r.stdout).strip()[:300] or f"{befehl[0]} meldet Fehler {r.returncode}")
    if befehl[:2] == ("docker", "logs"):  # Container schreiben auf beide Kanäle
        return r.stdout + r.stderr
    return r.stdout


class Docker:
    def __init__(self, run=lauf):
        self.run = run

    def lesen(self):
        netze, knoten = [], []
        namen = self.run("docker", "network", "ls", "--format", "{{.Name}}").split()
        if namen:
            for n in json.loads(self.run("docker", "network", "inspect", *namen)):
                if n["Name"] in FEST:
                    continue
                subnetze = [c.get("Subnet", "") for c in (n.get("IPAM") or {}).get("Config") or []]
                netze.append({"id": f"docker:{n['Name']}", "name": f"Docker · {n['Name']}", "sub": ", ".join(filter(None, subnetze))})
        kennungen = self.run("docker", "ps", "-a", "-q").split()
        if kennungen:
            for c in json.loads(self.run("docker", "inspect", *kennungen)):
                name = c["Name"].lstrip("/")
                verbunden = {k: v for k, v in (c.get("NetworkSettings") or {}).get("Networks", {}).items()}
                modus = (c.get("HostConfig") or {}).get("NetworkMode", "")
                erstes = next((k for k in sorted(verbunden) if k not in FEST), None)
                knoten.append({"id": f"docker:{name}", "name": name, "art": "Docker", "laeuft": c["State"]["Running"],
                               "netz": f"docker:{erstes}" if erstes else None,
                               "weitere": [f"docker:{k}" for k in sorted(verbunden) if k != erstes and k not in FEST],
                               "ip": verbunden.get(erstes, {}).get("IPAddress", "") if erstes else "",
                               "fest": modus in FEST or modus.startswith("container:")})
        return netze, knoten

    def zaehler(self):
        """Empfangene und gesendete Bytes je laufendem Container, direkt aus seinem Netzwerk-Namensraum."""
        werte = {}
        kennungen = self.run("docker", "ps", "-q").split()
        if not kennungen:
            return werte
        for z in self.run("docker", "inspect", "--format", "{{.Name}} {{.State.Pid}}", *kennungen).split("\n"):
            if not z.strip():
                continue
            name, pid = z.split()
            try:
                zeilen = Path(f"/proc/{int(pid)}/net/dev").read_text().split("\n")[2:]
            except OSError:
                continue
            rx = tx = 0
            for zeile in zeilen:
                if ":" in zeile and not zeile.strip().startswith("lo:"):
                    f = zeile.split(":", 1)[1].split()
                    rx, tx = rx + int(f[0]), tx + int(f[8])
            werte[f"docker:{name.lstrip('/')}"] = (rx, tx)
        return werte

    aktionen = {"start": ("start",), "stopp": ("stop",), "neustart": ("restart",)}

    def gaeste(self):
        liste = []
        kennungen = self.run("docker", "ps", "-a", "-q").split()
        if not kennungen:
            return liste
        werte = {}
        for z in self.run("docker", "stats", "--no-stream", "--format", "{{json .}}").split("\n"):
            if z.strip():
                s = json.loads(z)
                werte[s["Name"]] = s
        for c in json.loads(self.run("docker", "inspect", *kennungen)):
            name = c["Name"].lstrip("/")
            s, netze = werte.get(name, {}), (c.get("NetworkSettings") or {}).get("Networks") or {}
            belegt, _, gesamt = s.get("MemUsage", "").partition(" / ")
            liste.append({"id": f"docker:{name}", "name": name, "art": "Docker", "laeuft": c["State"]["Running"],
                          "cpu": prozent(s.get("CPUPerc")), "ram": groesse(belegt), "ram_max": groesse(gesamt),
                          "ip": next((n.get("IPAddress") for n in netze.values() if n.get("IPAddress")), ""),
                          "netze": sorted(netze), "info": c.get("Config", {}).get("Image", ""),
                          "ports": sorted({f"{b['HostPort']}→{k}" for k, v in ((c.get("NetworkSettings") or {}).get("Ports") or {}).items()
                                           for b in (v or []) if b.get("HostPort")}),
                          "gestartet": c["State"].get("StartedAt", "") if c["State"]["Running"] else "",
                          "neustarts": c.get("RestartCount", 0)})
        return liste

    def aktion(self, name, aktion):
        self.run("docker", *self.aktionen[aktion], name)

    def protokoll(self, name):
        return self.run("docker", "logs", "--tail", "200", name)

    def umstecken(self, name, von, nach):
        # Erst das neue Netz anschließen, dann das alte trennen: bei einem Fehler bleibt der Container erreichbar
        if nach:
            self.run("docker", "network", "connect", nach, name)
        if von:
            try:
                self.run("docker", "network", "disconnect", von, name)
            except Fehler:
                if nach:
                    self.run("docker", "network", "disconnect", nach, name)
                raise


class Libvirt:
    def __init__(self, run=lauf, adresse=None, kennung="virt"):
        self.run = run
        self.adresse, self.kennung = adresse, kennung  # adresse: feste Quelle (Funktion); sonst die aus den Einstellungen
        self._cpu: dict = {}

    def befehl(self) -> tuple:
        return ("virsh", "-c", self.adresse()) if self.adresse else virsh()

    def _v(self, *a):
        return self.run(*self.befehl(), *a)

    def erreichbar(self) -> bool:
        try:
            self._v("list", "--name")
            return True
        except Fehler:
            return False

    def _karten(self, dom):
        wurzel = ET.fromstring(self._v("dumpxml", dom))
        return [i for i in wurzel.findall("./devices/interface")]

    def lesen(self):
        netze, knoten = [], []
        for n in self._v("net-list", "--all", "--name").split():
            x = ET.fromstring(self._v("net-dumpxml", n))
            ip = x.find("ip")
            netze.append({"id": f"virt:{n}", "name": f"VM-Netz · {n}",
                          "sub": f"{ip.get('address')} / {ip.get('netmask') or ip.get('prefix')}" if ip is not None else "Brücke"})
        for dom in self._v("list", "--all", "--name").split("\n"):
            dom = dom.strip()
            if not dom:
                continue
            laeuft = self._v("domstate", dom).strip() == "running"
            karten = self._karten(dom)
            im_netz = [i.find("source").get("network") for i in karten if i.get("type") == "network"]
            adresse = ""
            if laeuft:
                # Brücken-VMs kennt libvirt nicht über DHCP; dann hilft die Nachbartabelle des Rechners
                for weg in ((), ("--source", "arp")):
                    try:
                        teile = self._v("domifaddr", dom, *weg).split()
                        adresse = next((t.split("/")[0] for t in teile if "/" in t and "." in t), "")
                    except Fehler:
                        pass
                    if adresse:
                        break
            knoten.append({"id": f"virt:{dom}", "name": dom, "art": "VM", "laeuft": laeuft,
                           "netz": f"virt:{im_netz[0]}" if im_netz else None, "weitere": [f"virt:{n}" for n in im_netz[1:]],
                           "ip": adresse, "fest": not im_netz,
                           "bruecken": [i.find("source").get("bridge") for i in karten if i.get("type") == "bridge"],
                           "macs": [i.find("mac").get("address", "").lower() for i in karten if i.find("mac") is not None]})
        return netze, knoten

    def zaehler(self):
        werte = {}
        for dom in self._v("list", "--name").split("\n"):
            dom = dom.strip()
            if not dom:
                continue
            rx = tx = 0
            for i in self._karten(dom):
                ziel = i.find("target")
                if ziel is None:
                    continue
                for z in self._v("domifstat", dom, ziel.get("dev")).split("\n"):
                    f = z.split()
                    if len(f) == 3 and f[1] == "rx_bytes":
                        rx += int(f[2])
                    elif len(f) == 3 and f[1] == "tx_bytes":
                        tx += int(f[2])
            werte[f"virt:{dom}"] = (rx, tx)
        return werte

    aktionen = {"start": ("start",), "stopp": ("shutdown",), "neustart": ("reboot",), "aus": ("destroy",)}

    def gaeste(self):
        netze_je = {k["id"]: k for k in self.lesen()[1]}
        liste = []
        for kennung, k in netze_je.items():
            dom = k["name"]
            info = dict(z.split(":", 1) for z in self._v("dominfo", dom).split("\n") if ":" in z)
            kib = lambda feld: int(info.get(feld, "0").split()[0] or 0) * 1024
            cpu = None
            if k["laeuft"]:
                m = re.search(r"cpu\.time=(\d+)", self._v("domstats", "--cpu-total", dom))
                if m:
                    jetzt, ns = time.monotonic(), int(m.group(1))
                    kerne = max(1, int(info.get("CPU(s)", "1")))
                    if dom in self._cpu:
                        alt_ns, alt_t = self._cpu[dom]
                        cpu = max(0.0, min(100.0, (ns - alt_ns) / 1e9 / max(0.1, jetzt - alt_t) / kerne * 100))
                    self._cpu[dom] = (ns, jetzt)
            liste.append({"id": f"{self.kennung}:{dom}", "name": dom, "art": "VM", "macs": k["macs"], "laeuft": k["laeuft"], "cpu": cpu,
                          "ram": kib("Used memory") if k["laeuft"] else 0, "ram_max": kib("Max memory"), "ip": k["ip"],
                          "netze": [n.split(":", 1)[1] for n in [k["netz"], *k["weitere"]] if n] + k["bruecken"],
                          "info": f"{info.get('CPU(s)', '?').strip()} vCPU"})
        return liste

    def aktion(self, dom, aktion):
        self._v(*self.aktionen[aktion], dom)

    def umstecken(self, dom, von, nach):
        if not nach:
            raise Fehler("Eine VM lässt sich nur in ein anderes VM-Netz stecken, nicht ganz abziehen.")
        karte = next((i for i in self._karten(dom) if i.get("type") == "network" and i.find("source").get("network") == von), None)
        if karte is None:
            raise Fehler(f"{dom} hat keine Netzwerkkarte im Netz {von}.")
        quelle = karte.find("source")
        quelle.attrib.clear()
        quelle.set("network", nach)
        for kind in ("target", "alias"):  # vergibt libvirt neu
            e = karte.find(kind)
            if e is not None:
                karte.remove(e)
        laeuft = self._v("domstate", dom).strip() == "running"
        import tempfile

        with tempfile.NamedTemporaryFile("w", suffix=".xml") as f:
            f.write(ET.tostring(karte, encoding="unicode"))
            f.flush()
            self._v("update-device", dom, f.name, "--config", *(["--live"] if laeuft else []))


class Lab:
    def __init__(self, motoren=None, vms=None, container=None, mehr=None):
        if mehr is None:
            mehr = {} if motoren else _weitere_quellen()
        self.mehr = mehr  # nur für die Listen (VMs, Container), nicht für den Netzplan
        self._mac_ip: dict = {}
        self.motoren = motoren or {"lan": lan.Heimnetz(suche=lambda: einstellungen.lesen()["suche"], agenda=lan.BEKANNT, ptr=lan.ptr_namen, ssdp=lan.ssdp_suche, fritz=lan.fritz_hosts, dashboard=_dashboard_liste, routermodell=lan.fritz_modell, wan=lan.fritz_zaehler, karten=lan.karten_zaehler), "docker": Docker(), "virt": Libvirt()}
        self.vms = vms or anlegen.VMs(lambda *a: lauf(*virsh(), *a, zeit=3600))
        self.container = container or anlegen.Container(lambda *a: lauf("docker", *a), lambda *a: lauf("docker", *a, zeit=3600))
        self.auftraege = anlegen.Auftraege()
        self.standard_hinweis = ""
        self.verlauf: list[list[dict]] = []
        self.schloss = threading.Lock()
        self._vorher: dict = {}

    def stand(self):
        netze, knoten, hinweise = [], [], []
        for art, m in self.motoren.items():
            if art == "lan" and not einstellungen.lesen()["geraete"]:
                continue
            try:
                n, k = m.lesen()
                if art == "lan":
                    self._mac_ip = {str(x["mac"]).lower(): x["ip"] for x in k if x.get("mac") and x.get("ip")}
                netze += n
                for x in k:
                    x["aktionen"] = list(getattr(m, "aktionen", ()))
                knoten += k
            except (Fehler, ValueError, KeyError, ET.ParseError) as e:
                if art == "virt" and "sitzung" in self.mehr and self.mehr["sitzung"].erreichbar():
                    continue  # die VMs laufen in der anderen libvirt-Quelle
                hinweise.append(freundlich(art, e))
        return {"netze": netze, "knoten": knoten, "hinweise": hinweise, "rueckgaengig": len(self.verlauf)}

    def uebersicht(self):
        gaeste, hinweise, fehler, da = [], [], {}, set()
        for art, m in {**self.motoren, **self.mehr}.items():
            try:
                gaeste += m.gaeste()
                da.add(art)
            except (Fehler, ValueError, KeyError, ET.ParseError) as e:
                fehler[art] = e
        for art, e in fehler.items():
            if art == "sitzung" or (art == "virt" and "sitzung" in da):
                continue  # eine der beiden libvirt-Quellen reicht
            hinweise.append(str(e) if art == "pve" else freundlich(art, e))
        self._adressen_ergaenzen(gaeste)
        return {"gaeste": sorted(gaeste, key=lambda g: (not g["laeuft"], g["name"].lower())),
                "hinweise": hinweise + ([self.standard_hinweis] if self.standard_hinweis else []),
                "rechner": rechner()}

    def _adressen_ergaenzen(self, gaeste):
        """VMs an einer Brücke kennt libvirt nicht mit Adresse; die Geräteerkennung hat sie über die MAC gefunden.
        Genommen wird der letzte Netzplan-Stand, damit die Listen nie auf eine Netzsuche warten."""
        for g in gaeste:
            if g.get("laeuft") and not g.get("ip"):
                g["ip"] = next((self._mac_ip[m] for m in g.get("macs", ()) if m in self._mac_ip), "")

    def _gast(self, kennung):
        """Motor und Name – nur für Gäste, die es wirklich gibt."""
        art, _, name = str(kennung).partition(":")
        liste = self.mehr[art].gaeste() if art in self.mehr else self.stand()["knoten"]
        if not any(k["id"] == kennung for k in liste):
            raise Fehler("Diesen Gast gibt es nicht.")
        return self.mehr.get(art) or self.motoren[art], name

    def aktion(self, kennung, aktion):
        with self.schloss:
            motor, name = self._gast(kennung)
            if aktion not in motor.aktionen:
                raise Fehler("Diese Aktion gibt es hier nicht.")
            motor.aktion(name, aktion)

    def protokoll(self, kennung):
        motor, name = self._gast(kennung)
        if not hasattr(motor, "protokoll"):
            raise Fehler("Für virtuelle Maschinen gibt es noch kein Protokoll.")
        return motor.protokoll(name)[-60000:]

    def verkehr(self, jetzt=time.monotonic):
        raten = {}
        for m in self.motoren.values():
            try:
                for k, (rx, tx) in m.zaehler().items():
                    t = jetzt()
                    if k in self._vorher:
                        alt_rx, alt_tx, alt_t = self._vorher[k]
                        dauer = max(0.1, t - alt_t)
                        raten[k] = {"rx": max(0, rx - alt_rx) * 8 / dauer / 1e6, "tx": max(0, tx - alt_tx) * 8 / dauer / 1e6}
                    self._vorher[k] = (rx, tx, t)
            except (Fehler, ValueError, ET.ParseError):
                pass
        return raten

    def pruefen(self, schritte) -> list[dict]:
        """Nur Dinge anfassen, die es gerade wirklich gibt, und nur innerhalb derselben Art."""
        s = self.stand()
        knoten = {k["id"]: k for k in s["knoten"]}
        netze = {n["id"] for n in s["netze"]}
        if not isinstance(schritte, list) or not schritte:
            raise Fehler("Es gibt nichts anzuwenden.")
        gut, gesehen = [], set()
        for x in schritte:
            k = knoten.get(x.get("id")) if isinstance(x, dict) else None
            if k is None or k["id"] in gesehen:
                raise Fehler("Unbekannte oder doppelte Karte.")
            gesehen.add(k["id"])
            nach = x.get("nach")
            if x.get("von") != k["netz"]:
                raise Fehler(f"{k['name']} steckt inzwischen woanders – bitte neu laden.")
            if k["fest"]:
                raise Fehler(f"{k['name']} lässt sich nicht umstecken (festes Netz).")
            if nach is not None and (nach not in netze or nach.split(":")[0] != k["id"].split(":")[0]):
                raise Fehler(f"{k['name']} kann nicht in dieses Netz.")
            if nach in k["weitere"]:
                raise Fehler(f"{k['name']} hängt dort schon.")
            gut.append({"id": k["id"], "von": k["netz"], "nach": nach})
        return gut

    def _ausfuehren(self, s):
        art, name = s["id"].split(":", 1)
        ohne = lambda n: n.split(":", 1)[1] if n else None
        self.motoren[art].umstecken(name, ohne(s["von"]), ohne(s["nach"]))

    def anwenden(self, schritte):
        with self.schloss:
            erledigt = []
            try:
                for s in self.pruefen(schritte):
                    self._ausfuehren(s)
                    erledigt.append(s)
            finally:
                if erledigt:
                    self.verlauf.append(erledigt)
            return len(erledigt)

    def zurueck(self):
        with self.schloss:
            if not self.verlauf:
                raise Fehler("Nichts zum Rückgängigmachen.")
            gruppe = self.verlauf[-1]
            while gruppe:
                s = gruppe[-1]
                self._ausfuehren({"id": s["id"], "von": s["nach"], "nach": s["von"]})
                gruppe.pop()
            self.verlauf.pop()

    def standard(self):
        """Beim ersten Start die Standard-Container (AdGuard Home) anlegen; im Hintergrund, Fehler stören nie."""
        try:
            neu = anlegen.standard_einrichten(self.container, Path.home() / ".config/itlab/standard.json")
        except Exception:  # noqa: BLE001
            return
        if "adguard" in neu:
            self.standard_hinweis = "AdGuard Home wurde als Standard angelegt: Einrichtung unter http://localhost:3000 (dort ein eigenes Kennwort wählen)."

    # ---------- neue VMs und Container ----------
    def eignung_vm(self, a):
        return {**self.vms.pruefen(a), "isos": self.vms.isos(), "netze": self.vms.netze()}

    def eignung_container(self, a):
        return self.container.pruefen(a)

    def neu(self, art, a):
        """Prüft sofort (Fehler kommen direkt zurück) und legt dann im Hintergrund an."""
        z = self.vms if art == "vm" else self.container
        z.lesen(a)
        pruef = z.pruefen(a)
        if not pruef["moeglich"]:
            raise Fehler("Das geht so nicht: " + "; ".join(p["text"] for p in pruef["punkte"] if p["stufe"] == "fehler"))
        return self.auftraege.starten(lambda melden: z.anlegen(a, melden))

    def _bekannte_adressen(self) -> set:
        st = self.stand()
        ips = {k["ip"] for k in st["knoten"] if k.get("ip")}
        for n in st["netze"]:
            r = n.get("router") or {}
            ips |= {i for i in [r.get("ip"), *r.get("weitere", [])] if i}
        return ips

    def ping(self, ip):
        return pruefen.ping(ip, self._bekannte_adressen())

    def ping_alle(self):
        ips = self._bekannte_adressen()
        return pruefen.alle([i for i in ips if re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", i)], ips)

    def agenda(self, aktion, kennung=None):
        """Agenda der Geräteerkennung: „vergessen“ nimmt ein Gerät heraus, „suchen“ liest sofort neu ein."""
        motor = self.motoren.get("lan")
        if not hasattr(motor, "vergessen"):
            raise Fehler("Die Geräteerkennung ist nicht aktiv.")
        if aktion == "vergessen":
            motor.vergessen(kennung)
        elif aktion == "suchen":
            motor.neu_suchen()
        else:
            raise Fehler("Diese Agenda-Aktion gibt es nicht.")

    def anzeige(self, kennung):
        """Öffnet den Bildschirm einer laufenden VM mit virt-viewer."""
        art, _, name = kennung.partition(":")
        motor = self.mehr.get(art) if art == "sitzung" else self.motoren.get(art) if art == "virt" else None
        liste = motor.gaeste() if art == "sitzung" and motor else self.stand()["knoten"]
        if motor is None or not any(k["id"] == kennung and k["laeuft"] for k in liste):
            raise Fehler("Nur bei einer laufenden VM.")
        if not shutil.which("virt-viewer"):
            raise Fehler("virt-viewer ist nicht installiert (sudo pacman -S virt-viewer); das kommt mit dem nächsten Update.")
        subprocess.Popen(["virt-viewer", "-c", motor.befehl()[2] if hasattr(motor, "befehl") else virsh()[2], "--", name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)


def _weitere_quellen() -> dict:
    """Zweite libvirt-Quelle (System ↔ Benutzer-Sitzung) und die Gäste des Proxmox-Hosts."""
    q = {"pve": proxmox.Gaeste(lambda: einstellungen.lesen()["dashboard_ssh"])} if proxmox else {}
    if not os.environ.get("HOMELAB_LIBVIRT"):
        andere = lambda: next(a for a in einstellungen.LIBVIRT if a != einstellungen.libvirt_adresse())
        q["sitzung"] = Libvirt(adresse=andere, kennung="sitzung")
    return q


def handler(lab: Lab, token: str):
    class H(SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(WEB), **k)

        def log_message(self, *a):
            pass

        def _antwort(self, code, daten):
            roh = json.dumps(daten).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(roh)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(roh)

        def _erlaubt(self):
            # Host prüfen (gegen DNS-Rebinding), dann das Token
            gast = self.headers.get("Host", "").rsplit(":", 1)[0]
            return gast in ("127.0.0.1", "localhost") and secrets.compare_digest(
                self.headers.get("X-HomeLab-Token", "").encode(), token.encode())

        def do_GET(self):
            if not self.path.startswith("/api/"):
                return super().do_GET()
            if not self._erlaubt():
                return self._antwort(403, {"fehler": "Nicht erlaubt."})
            if self.path == "/api/stand":
                return self._antwort(200, lab.stand())
            if self.path == "/api/router":
                return self._antwort(200, router.erkennen())
            if self.path == "/api/update":
                return self._antwort(200, aktualisieren.pruefen())
            if self.path == "/api/verkehr":
                return self._antwort(200, lab.verkehr())
            if self.path == "/api/uebersicht":
                return self._antwort(200, lab.uebersicht())
            if self.path == "/api/speicher":
                return self._antwort(200, speicher.stand(lauf, einstellungen.lesen()["sicherungsordner"]))
            if self.path == "/api/firewall":
                return self._antwort(200, firewall.stand(lauf))
            if self.path == "/api/einstellungen":
                return self._antwort(200, {**einstellungen.lesen(), "libvirt_env": bool(os.environ.get("HOMELAB_LIBVIRT"))})
            weg = urlsplit(self.path)
            if weg.path == "/api/auftrag":
                try:
                    return self._antwort(200, lab.auftraege.stand(parse_qs(weg.query).get("id", [""])[0]))
                except ValueError as e:
                    return self._antwort(400, {"fehler": str(e)})
            if weg.path == "/api/protokoll":
                try:
                    return self._antwort(200, {"text": lab.protokoll(parse_qs(weg.query).get("id", [""])[0])})
                except Fehler as e:
                    return self._antwort(400, {"fehler": str(e)})
            self._antwort(404, {"fehler": "Unbekannt."})

        def do_POST(self):
            if not self._erlaubt():
                return self._antwort(403, {"fehler": "Nicht erlaubt."})
            try:
                laenge = int(self.headers.get("Content-Length", 0))
                daten = json.loads(self.rfile.read(min(laenge, 65536)) or "{}")
                if self.path == "/api/anwenden":
                    return self._antwort(200, {"angewendet": lab.anwenden(daten.get("schritte"))})
                if self.path == "/api/router":
                    router.setzen(str(daten.get("art", "")))
                    return self._antwort(200, {})
                if self.path == "/api/aktion":
                    lab.aktion(daten.get("id"), daten.get("aktion"))
                    return self._antwort(200, {})
                if self.path == "/api/vm/pruefen":
                    return self._antwort(200, lab.eignung_vm(daten))
                if self.path == "/api/container/pruefen":
                    return self._antwort(200, lab.eignung_container(daten))
                if self.path in ("/api/vm/anlegen", "/api/container/anlegen"):
                    return self._antwort(200, {"auftrag": lab.neu(self.path.split("/")[2], daten)})
                if self.path in ("/api/agenda/vergessen", "/api/agenda/suchen"):
                    lab.agenda(self.path.rsplit("/", 1)[1], daten.get("id"))
                    return self._antwort(200, {})
                if self.path == "/api/ping":
                    return self._antwort(200, lab.ping(daten.get("ip")))
                if self.path == "/api/ping/alle":
                    return self._antwort(200, {"zeit": int(time.time()), "ergebnis": lab.ping_alle()})
                if self.path == "/api/anzeige":
                    lab.anzeige(str(daten.get("id", "")))
                    return self._antwort(200, {})
                if self.path == "/api/einstellungen":
                    return self._antwort(200, einstellungen.schreiben(daten))
                if self.path == "/api/firewall/schalten":
                    return self._antwort(200, {"meldung": firewall.schalten(daten.get("an"), lauf)})
                if self.path == "/api/firewall/regeln":
                    return self._antwort(200, {"text": firewall.regeln_ufw(lauf)})
                if self.path == "/api/update/einspielen":
                    aktualisieren.einspielen()
                    if NEUSTART:
                        threading.Timer(1.5, NEUSTART).start()
                    return self._antwort(200, {"neustart": bool(NEUSTART)})
                if self.path == "/api/zurueck":
                    lab.zurueck()
                    return self._antwort(200, {})
                self._antwort(404, {"fehler": "Unbekannt."})
            except (Fehler, ValueError, AttributeError) as e:
                self._antwort(400, {"fehler": str(e)})

    return H


def _dashboard_liste():
    """Geräteliste des Dashboards, sobald SSH-Name und Container in den Einstellungen stehen; sonst nichts."""
    e = einstellungen.lesen()
    return dashboard.lesen(e["dashboard_ssh"], e["dashboard_ct"]) if e["dashboard_ssh"] and e["dashboard_ct"] else []


def _versuch(f):
    try:
        f()
    except Exception:  # noqa: BLE001 – nur Vorwärmen
        pass


def starten(port: int = 0):
    """Startet den Dienst im Hintergrund und gibt (Server, Adresse mit Token) zurück."""
    token = secrets.token_urlsafe(32)
    lab = Lab()
    server = ThreadingHTTPServer(("127.0.0.1", port), handler(lab, token))
    threading.Thread(target=lambda: _versuch(lab.stand), daemon=True).start()  # Geräteerkennung vorwärmen: der erste Rundruf dauert einige Sekunden
    threading.Thread(target=lambda: _versuch(lab.uebersicht), daemon=True).start()  # und die VM-Listen samt Proxmox
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/index.html#{token}"


if __name__ == "__main__":
    server, adresse = starten(int(sys.argv[1]) if len(sys.argv) > 1 else 8480)
    print(f"HomeNet läuft. Diese Adresse im Browser öffnen (gilt bis zum Beenden):\n{adresse}", flush=True)
    threading.Event().wait()
