"""Neue virtuelle Maschinen und Container anlegen – immer erst prüfen, ob der Rechner das kann.

Alle Befehle laufen als Liste (nie über eine Shell). Eingaben werden streng geprüft, bevor etwas angefasst wird."""
import glob
import json
import os
import re
import shutil
import socket
import tempfile
import threading
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

GIB = 1024 ** 3
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,39}")
ISO_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,120}\.iso", re.IGNORECASE)
IMAGE = re.compile(r"[a-z0-9][a-z0-9._:/-]{0,199}")
UMGEBUNG = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}=[^\x00\n\r]{0,500}")
VOLUMEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,60}:/[A-Za-z0-9/_.-]{1,100}")  # nur benannte Docker-Volumes, keine Ordner des Rechners
PORT = re.compile(r"(\d{1,5}):(\d{1,5})(/tcp|/udp)?")
POOL = "default"
POOL_ORDNER = "/var/lib/libvirt/images"
UEFI = ("/usr/share/edk2*/x64/OVMF_CODE*.fd", "/usr/share/OVMF/OVMF_CODE*.fd", "/usr/share/qemu/OVMF_CODE*.fd")


class Eingabefehler(ValueError):
    pass


def punkt(stufe: str, titel: str, text: str) -> dict:
    return {"stufe": stufe, "titel": titel, "text": text}  # stufe: ok | warn | fehler


def ergebnis(punkte: list[dict]) -> dict:
    return {"punkte": punkte, "moeglich": all(p["stufe"] != "fehler" for p in punkte)}


def gb(b: int) -> str:
    return f"{b / GIB:.1f}".replace(".", ",") + " GB"


def ganz(wert, name: str, klein: int, gross: int) -> int:
    try:
        n = int(wert)
    except (TypeError, ValueError):
        raise Eingabefehler(f"{name}: bitte eine ganze Zahl eingeben.") from None
    if not klein <= n <= gross:
        raise Eingabefehler(f"{name}: erlaubt sind {klein} bis {gross}.")
    return n


class Rechner:
    """Was der Rechner hergibt – mit austauschbaren Quellen, damit es sich testen lässt."""

    def __init__(self, proc=Path("/proc"), dev=Path("/dev"), platz=shutil.disk_usage, kerne=os.cpu_count):
        self.proc, self.dev, self.platz, self._kerne = proc, dev, platz, kerne

    def kerne(self) -> int:
        return self._kerne() or 1

    def speicher(self) -> tuple[int, int]:
        w = {z.split(":")[0]: int(z.split()[1]) * 1024 for z in (self.proc / "meminfo").read_text().split("\n") if z.strip()}
        return w["MemTotal"], w["MemAvailable"]

    def virtualisierung(self) -> bool:
        for z in (self.proc / "cpuinfo").read_text().split("\n"):
            if z.startswith("flags"):
                return bool({"vmx", "svm"} & set(z.split(":", 1)[1].split()))
        return False

    def kvm(self) -> bool:
        return (self.dev / "kvm").exists()

    def frei(self, pfad: str) -> int:
        p = Path(pfad)
        while not p.exists() and p != p.parent:
            p = p.parent
        return self.platz(p).free


class Auftraege:
    """Lange Arbeiten (ISO einspielen, Image laden) laufen im Hintergrund; die Oberfläche fragt den Stand ab."""

    def __init__(self):
        self.liste: dict[str, dict] = {}
        self.schloss = threading.Lock()

    def starten(self, arbeit, synchron=False) -> str:
        kennung = uuid.uuid4().hex[:12]
        self.liste[kennung] = {"stand": "laeuft", "text": "Wird gestartet …"}

        def lauf():
            def melden(text):
                self.liste[kennung]["text"] = text
            try:
                self.liste[kennung]["text"] = arbeit(melden) or "Fertig."
                self.liste[kennung]["stand"] = "fertig"
            except Exception as e:  # noqa: BLE001 – jede Störung muss in der Oberfläche ankommen
                self.liste[kennung].update(stand="fehler", text=str(e)[:400] or e.__class__.__name__)
        if synchron:
            lauf()
        else:
            threading.Thread(target=lauf, daemon=True).start()
        while len(self.liste) > 50:
            self.liste.pop(next(iter(self.liste)))
        return kennung

    def stand(self, kennung: str) -> dict:
        if kennung not in self.liste:
            raise Eingabefehler("Diesen Auftrag gibt es nicht.")
        return dict(self.liste[kennung])


class VMs:
    def __init__(self, v, rechner: Rechner | None = None, home: Path | None = None):
        self.v = v  # virsh-Aufruf: v("list", "--all") → Text
        self.rechner = rechner or Rechner()
        self.home = home or Path.home()

    # ---------- Auswahl ----------
    def isos(self) -> list[dict]:
        funde = []
        for ordner in ("Downloads", "ISO", "Dokumente", "Schreibtisch", "Desktop", "."):
            for p in sorted((self.home / ordner).glob("*.iso")) if (self.home / ordner).is_dir() else []:
                try:
                    if p.is_file() and ISO_NAME.fullmatch(p.name) and p.stat().st_size > 0:
                        funde.append({"pfad": str(p), "name": p.name, "groesse": p.stat().st_size})
                except OSError:
                    pass
        return funde

    def netze(self) -> list[str]:
        try:
            return self.v("net-list", "--all", "--name").split()
        except Exception:  # noqa: BLE001
            return []

    # ---------- Eingaben ----------
    def lesen(self, a: dict) -> dict:
        if not isinstance(a, dict):
            raise Eingabefehler("Ungültige Anfrage.")
        name = str(a.get("name", "")).strip()
        if not NAME.fullmatch(name):
            raise Eingabefehler("Name: Buchstaben, Ziffern, Punkt, Strich, höchstens 40 Zeichen.")
        iso = str(a.get("iso") or "")
        if iso and (not ISO_NAME.fullmatch(Path(iso).name) or ".." in iso or "\n" in iso):
            raise Eingabefehler("ISO: ungültiger Dateiname.")
        netz = str(a.get("netz") or "default")
        if not NAME.fullmatch(netz):
            raise Eingabefehler("Netz: ungültiger Name.")
        return {"name": name, "cpu": ganz(a.get("cpu", 2), "Prozessorkerne", 1, 64),
                "ram_mb": ganz(a.get("ram_mb", 2048), "Arbeitsspeicher (MB)", 256, 1048576),
                "platte_gb": ganz(a.get("platte_gb", 20), "Festplatte (GB)", 1, 4096), "iso": iso, "netz": netz}

    # ---------- Prüfen ----------
    def pruefen(self, a: dict) -> dict:
        e, r, p = self.lesen(a), self.rechner, []
        if r.virtualisierung():
            p.append(punkt("ok", "Virtualisierung", "Die CPU kann Virtualisierung (VT-x / AMD-V)."))
        else:
            p.append(punkt("fehler", "Virtualisierung", "Die CPU meldet keine Virtualisierung. Im BIOS/UEFI „Intel VT-x“ bzw. „AMD-V / SVM“ einschalten."))
        if r.kvm():
            p.append(punkt("ok", "KVM", "/dev/kvm ist da: die VM läuft nahezu mit voller Geschwindigkeit."))
        else:
            p.append(punkt("fehler", "KVM", "/dev/kvm fehlt: Das Kernelmodul kvm_intel bzw. kvm_amd ist nicht geladen oder die Virtualisierung ist im BIOS aus."))
        try:
            vorhanden = self.v("list", "--all", "--name").split()
            p.append(punkt("ok", "libvirt", "Der Verwaltungsdienst für VMs antwortet."))
        except Exception as ex:  # noqa: BLE001
            vorhanden = None
            p.append(punkt("fehler", "libvirt", f"Der VM-Dienst antwortet nicht ({str(ex).splitlines()[-1][:140] if str(ex) else 'keine Antwort'}). "
                           "Neu anmelden, falls die Gruppe libvirt neu ist, oder den Dienst starten (virtqemud.socket)."))
        kerne = r.kerne()
        if e["cpu"] > kerne:
            p.append(punkt("fehler", "Prozessorkerne", f"{e['cpu']} Kerne verlangt, der Rechner hat nur {kerne}."))
        elif e["cpu"] == kerne:
            p.append(punkt("warn", "Prozessorkerne", f"Alle {kerne} Kerne gehen an die VM; der Rechner selbst wird träge. Besser höchstens {max(1, kerne - 1)}."))
        else:
            p.append(punkt("ok", "Prozessorkerne", f"{e['cpu']} von {kerne} Kernen."))
        gesamt, verfuegbar = r.speicher()
        verlangt, reserve = e["ram_mb"] * 1024 ** 2, max(int(1.5 * GIB), gesamt // 7)
        if verlangt > verfuegbar - reserve:
            p.append(punkt("fehler", "Arbeitsspeicher", f"{gb(verlangt)} verlangt, frei sind {gb(verfuegbar)}; {gb(reserve)} sollen dem Rechner bleiben."))
        elif verlangt > gesamt // 2:
            p.append(punkt("warn", "Arbeitsspeicher", f"{gb(verlangt)} sind über die Hälfte des Rechners ({gb(gesamt)})."))
        else:
            p.append(punkt("ok", "Arbeitsspeicher", f"{gb(verlangt)} von {gb(verfuegbar)} frei."))
        frei, platte = r.frei(POOL_ORDNER), e["platte_gb"] * GIB
        if platte > frei - 5 * GIB:
            p.append(punkt("fehler", "Festplattenplatz", f"{e['platte_gb']} GB verlangt, frei sind {gb(frei)}; 5 GB sollen frei bleiben."))
        elif platte > frei // 2:
            p.append(punkt("warn", "Festplattenplatz", f"Die virtuelle Platte (bis {e['platte_gb']} GB) kann über die Hälfte des freien Platzes ({gb(frei)}) füllen."))
        else:
            p.append(punkt("ok", "Festplattenplatz", f"{gb(frei)} frei; die Platte wächst erst mit dem Gebrauch."))
        if e["iso"]:
            try:
                groesse = Path(e["iso"]).stat().st_size
            except OSError:
                groesse = -1
            if groesse <= 0:
                p.append(punkt("fehler", "Installationsabbild", "Die ISO-Datei lässt sich nicht lesen oder ist leer."))
            elif groesse > frei - platte - 5 * GIB:
                p.append(punkt("warn", "Installationsabbild", f"{Path(e['iso']).name} ({gb(groesse)}) wird mitkopiert; Platte und ISO zusammen werden knapp."))
            else:
                p.append(punkt("ok", "Installationsabbild", f"{Path(e['iso']).name} ({gb(groesse)}) wird in den VM-Speicher kopiert; das dauert etwas."))
        else:
            p.append(punkt("warn", "Installationsabbild", "Ohne ISO startet die VM leer; ein Abbild kann später eingelegt werden."))
        if not any(glob.glob(m) for m in UEFI):
            p.append(punkt("warn", "UEFI", "Es ist kein UEFI-Abbild (edk2-ovmf) gefunden; die VM startet mit klassischem BIOS."))
        if vorhanden and e["name"] in vorhanden:
            p.append(punkt("fehler", "Name", f"Eine VM „{e['name']}“ gibt es schon."))
        else:
            p.append(punkt("ok", "Name", "Der Name ist frei."))
        if vorhanden is None or e["netz"] in self.netze() or e["netz"] == "default":
            p.append(punkt("ok", "Netz", f"Die VM kommt ins Netz „{e['netz']}“."))
        else:
            p.append(punkt("fehler", "Netz", f"Das VM-Netz „{e['netz']}“ gibt es nicht."))
        return ergebnis(p)

    # ---------- Anlegen ----------
    def xml(self, e: dict, uefi: bool) -> str:
        d = ET.Element("domain", type="kvm")
        ET.SubElement(d, "name").text = e["name"]
        ET.SubElement(d, "memory", unit="MiB").text = str(e["ram_mb"])
        ET.SubElement(d, "vcpu").text = str(e["cpu"])
        os_ = ET.SubElement(d, "os", **({"firmware": "efi"} if uefi else {}))
        ET.SubElement(os_, "type", arch="x86_64", machine="q35").text = "hvm"
        if e["iso"]:
            ET.SubElement(os_, "boot", dev="cdrom")
        ET.SubElement(os_, "boot", dev="hd")
        f = ET.SubElement(d, "features")
        ET.SubElement(f, "acpi")
        ET.SubElement(f, "apic")
        ET.SubElement(d, "cpu", mode="host-passthrough")
        ET.SubElement(d, "clock", offset="utc")
        g = ET.SubElement(d, "devices")
        platte = ET.SubElement(g, "disk", type="volume", device="disk")
        ET.SubElement(platte, "driver", name="qemu", type="qcow2")
        ET.SubElement(platte, "source", pool=POOL, volume=f"{e['name']}.qcow2")
        ET.SubElement(platte, "target", dev="vda", bus="virtio")
        if e["iso"]:
            cd = ET.SubElement(g, "disk", type="volume", device="cdrom")
            ET.SubElement(cd, "driver", name="qemu", type="raw")
            ET.SubElement(cd, "source", pool=POOL, volume=Path(e["iso"]).name)
            ET.SubElement(cd, "target", dev="sda", bus="sata")
            ET.SubElement(cd, "readonly")
        nic = ET.SubElement(g, "interface", type="network")
        ET.SubElement(nic, "source", network=e["netz"])
        ET.SubElement(nic, "model", type="virtio")
        grafik = ET.SubElement(g, "graphics", type="vnc", port="-1", autoport="yes", listen="127.0.0.1")
        ET.SubElement(grafik, "listen", type="address", address="127.0.0.1")
        ET.SubElement(ET.SubElement(g, "video"), "model", type="virtio")
        ET.SubElement(g, "input", type="tablet", bus="usb")
        return ET.tostring(d, encoding="unicode")

    def _pool(self):
        if POOL not in self.v("pool-list", "--all", "--name").split():
            self.v("pool-define-as", POOL, "dir", "--target", POOL_ORDNER)
            self.v("pool-build", POOL)
        zustand = re.search(r"State:\s+(\w+)", self.v("pool-info", POOL))
        if not zustand or zustand.group(1) != "running":
            self.v("pool-start", POOL)
        self.v("pool-autostart", POOL)

    def _netz(self, netz):
        info = self.v("net-info", netz)
        if re.search(r"Active:\s+no", info):
            self.v("net-start", netz)
        if re.search(r"Autostart:\s+no", info):
            self.v("net-autostart", netz)

    def anlegen(self, a: dict, melden=lambda t: None) -> str:
        e = self.lesen(a)
        pruef = self.pruefen(a)
        if not pruef["moeglich"]:
            raise Eingabefehler("Der Rechner ist dafür nicht geeignet: " + "; ".join(p["text"] for p in pruef["punkte"] if p["stufe"] == "fehler"))
        angelegt = []
        try:
            melden("Speicherort wird vorbereitet")
            self._pool()
            self._netz(e["netz"])
            if e["iso"]:
                name = Path(e["iso"]).name
                try:
                    self.v("vol-info", "--pool", POOL, name)
                except Exception:  # noqa: BLE001 – gibt es noch nicht
                    melden(f"{name} wird in den VM-Speicher kopiert (das kann dauern)")
                    self.v("vol-create-as", POOL, name, f"{Path(e['iso']).stat().st_size}B", "--format", "raw")
                    angelegt.append(("vol", name))
                    self.v("vol-upload", "--pool", POOL, name, e["iso"])
            melden("Virtuelle Festplatte wird angelegt")
            self.v("vol-create-as", POOL, f"{e['name']}.qcow2", f"{e['platte_gb']}G", "--format", "qcow2")
            angelegt.append(("vol", f"{e['name']}.qcow2"))
            melden("VM wird eingerichtet")
            with tempfile.NamedTemporaryFile("w", suffix=".xml") as f:
                f.write(self.xml(e, any(glob.glob(m) for m in UEFI)))
                f.flush()
                self.v("define", f.name)
            angelegt.append(("dom", e["name"]))
            melden("VM wird gestartet")
            self.v("start", e["name"])
        except Exception:
            for art, n in reversed(angelegt):  # nichts halb Angelegtes zurücklassen
                try:
                    if art == "dom":
                        self.v("undefine", n, "--nvram")
                    elif n.endswith(".qcow2"):
                        self.v("vol-delete", "--pool", POOL, n)
                except Exception:  # noqa: BLE001
                    pass
            raise
        return f"{e['name']} läuft. Mit „Anzeige öffnen“ siehst du den Bildschirm."


class Container:
    def __init__(self, d, d_lang=None, rechner: Rechner | None = None, port_frei=None):
        self.d = d  # docker-Aufruf: d("ps", ...) → Text
        self.d_lang = d_lang or d
        self.rechner = rechner or Rechner()
        self.port_frei = port_frei or self._port_frei

    @staticmethod
    def _port_frei(port: int) -> bool:
        with socket.socket() as s:
            try:
                s.bind(("0.0.0.0", port))
                return True
            except OSError:
                return False

    def lesen(self, a: dict) -> dict:
        if not isinstance(a, dict):
            raise Eingabefehler("Ungültige Anfrage.")
        name = str(a.get("name", "")).strip()
        if not NAME.fullmatch(name):
            raise Eingabefehler("Name: Buchstaben, Ziffern, Punkt, Strich, höchstens 40 Zeichen.")
        image = str(a.get("image", "")).strip()
        if not IMAGE.fullmatch(image) or ".." in image or "//" in image:
            raise Eingabefehler("Image: z. B. nginx:stable oder postgres:17 (Kleinbuchstaben, Ziffern, . _ - / :).")
        ports = []
        for z in a.get("ports") or []:
            m = PORT.fullmatch(str(z).strip())
            if not m or not (1 <= int(m.group(1)) <= 65535 and 1 <= int(m.group(2)) <= 65535):
                raise Eingabefehler(f"Port „{z}“: Form Rechner:Container, z. B. 8080:80 oder 53:53/udp.")
            ports.append(str(z).strip())
        umgebung = []
        for z in a.get("umgebung") or []:
            if not UMGEBUNG.fullmatch(str(z)):
                raise Eingabefehler("Umgebung: Form NAME=Wert, Name aus Buchstaben, Ziffern und _.")
            umgebung.append(str(z))
        volumen = []
        for z in a.get("volumen") or []:
            if not VOLUMEN.fullmatch(str(z)):
                raise Eingabefehler("Speicher: Form name:/pfad im Container (benanntes Volume).")
            volumen.append(str(z))
        netz = str(a.get("netz") or "")
        if netz and not NAME.fullmatch(netz):
            raise Eingabefehler("Netz: ungültiger Name.")
        ram = ganz(a["ram_mb"], "Arbeitsspeicher (MB)", 6, 1048576) if a.get("ram_mb") not in (None, "", 0, "0") else 0
        return {"name": name, "image": image, "ports": ports, "umgebung": umgebung, "volumen": volumen, "netz": netz, "ram_mb": ram,
                "neustart": bool(a.get("neustart", True))}

    def pruefen(self, a: dict) -> dict:
        e, r, p = self.lesen(a), self.rechner, []
        try:
            self.d("info", "--format", "{{.ServerVersion}}")
            p.append(punkt("ok", "Docker", "Der Docker-Dienst antwortet."))
        except Exception as ex:  # noqa: BLE001
            return ergebnis([punkt("fehler", "Docker", f"Der Docker-Dienst antwortet nicht ({str(ex)[:120]}). Nach neuer Gruppe „docker“ bitte neu anmelden.")])
        if e["name"] in self.d("ps", "-a", "--format", "{{.Names}}").split():
            p.append(punkt("fehler", "Name", f"Einen Container „{e['name']}“ gibt es schon."))
        else:
            p.append(punkt("ok", "Name", "Der Name ist frei."))
        try:
            self.d("image", "inspect", e["image"])
            p.append(punkt("ok", "Image", f"{e['image']} ist schon geladen."))
        except Exception:  # noqa: BLE001
            p.append(punkt("warn", "Image", f"{e['image']} wird beim Anlegen aus dem Internet geladen (das dauert je nach Größe)."))
        belegt = set()
        for z in self.d("ps", "--format", "{{.Ports}}").split("\n"):
            belegt |= {int(m) for m in re.findall(r":(\d+)->", z)}
        for z in e["ports"]:
            host = int(z.split(":")[0])
            if host in belegt:
                p.append(punkt("fehler", f"Port {host}", f"Port {host} nutzt schon ein anderer Container."))
            elif not self.port_frei(host):
                p.append(punkt("fehler", f"Port {host}", f"Port {host} ist auf dem Rechner schon belegt."))
            else:
                p.append(punkt("ok", f"Port {host}", f"Port {host} ist frei."))
        if e["netz"]:
            if e["netz"] in self.d("network", "ls", "--format", "{{.Name}}").split():
                p.append(punkt("ok", "Netz", f"Der Container kommt ins Netz „{e['netz']}“."))
            else:
                p.append(punkt("fehler", "Netz", f"Das Docker-Netz „{e['netz']}“ gibt es nicht."))
        gesamt, verfuegbar = r.speicher()
        if e["ram_mb"] and e["ram_mb"] * 1024 ** 2 > verfuegbar:
            p.append(punkt("fehler", "Arbeitsspeicher", f"{e['ram_mb']} MB verlangt, frei sind {gb(verfuegbar)}."))
        elif verfuegbar < GIB:
            p.append(punkt("warn", "Arbeitsspeicher", f"Es ist nur noch {gb(verfuegbar)} Arbeitsspeicher frei."))
        else:
            p.append(punkt("ok", "Arbeitsspeicher", f"{gb(verfuegbar)} frei."))
        frei = r.frei("/var/lib/docker")
        if frei < 2 * GIB:
            p.append(punkt("fehler", "Festplattenplatz", f"Nur {gb(frei)} frei; ein Image braucht oft mehrere hundert MB."))
        else:
            p.append(punkt("ok", "Festplattenplatz", f"{gb(frei)} frei."))
        return ergebnis(p)

    def befehl(self, e: dict) -> list[str]:
        b = ["run", "-d", "--name", e["name"]]
        if e["neustart"]:
            b += ["--restart", "unless-stopped"]
        for z in e["ports"]:
            b += ["-p", z]
        for z in e["umgebung"]:
            b += ["-e", z]
        for z in e["volumen"]:
            b += ["-v", z]
        if e["ram_mb"]:
            b += ["--memory", f"{e['ram_mb']}m"]
        if e["netz"]:
            b += ["--network", e["netz"]]
        return b + [e["image"]]

    def anlegen(self, a: dict, melden=lambda t: None) -> str:
        e = self.lesen(a)
        pruef = self.pruefen(a)
        if not pruef["moeglich"]:
            raise Eingabefehler("Das geht so nicht: " + "; ".join(p["text"] for p in pruef["punkte"] if p["stufe"] == "fehler"))
        try:
            self.d("image", "inspect", e["image"])
        except Exception:  # noqa: BLE001
            melden(f"{e['image']} wird geladen")
            self.d_lang("pull", e["image"])
        melden("Container wird gestartet")
        self.d(*self.befehl(e))
        return f"{e['name']} läuft."


STANDARD = {
    "adguard": {"name": "adguard", "image": "adguard/adguardhome", "ports": ["3000:3000", "53:53/tcp", "53:53/udp"],
                "volumen": ["adguard-work:/opt/adguardhome/work", "adguard-conf:/opt/adguardhome/conf"], "neustart": True},
}


def standard_einrichten(container: Container, datei: Path, melden=lambda t: None) -> list[str]:
    """Legt beim ersten Start die Standard-Container an (AdGuard Home). Wer sie löscht, bekommt sie nicht zurück;
    scheitert es aus anderen Gründen als „Docker läuft noch nicht“, wird es höchstens dreimal versucht."""
    try:
        stand = json.loads(datei.read_text())
    except (OSError, ValueError):
        stand = {}
    neu, geaendert = [], False
    for k, vorlage in STANDARD.items():
        z = stand.setdefault(k, {})
        if z.get("fertig") or z.get("versuche", 0) >= 3:
            continue
        pruef = container.pruefen(vorlage)
        if pruef["punkte"][0]["titel"] == "Docker" and pruef["punkte"][0]["stufe"] == "fehler":
            continue  # Docker läuft noch nicht: beim nächsten Start noch einmal, ohne den Versuch zu zählen
        geaendert = True
        try:
            if not pruef["moeglich"]:  # meist ist Port 53 belegt (z. B. systemd-resolved): ohne DNS-Port, die Oberfläche bleibt
                vorlage = {**vorlage, "ports": [p for p in vorlage["ports"] if not p.startswith("53:")]}
                if any(p["stufe"] == "fehler" and p["titel"] == "Name" for p in pruef["punkte"]):
                    z["fertig"] = True  # gibt es schon: nichts anfassen
                    continue
            container.anlegen(vorlage, melden)
            z["fertig"] = True
            z["ohne_dns"] = not any(p.startswith("53:") for p in vorlage["ports"])
            neu.append(k)
        except Exception as ex:  # noqa: BLE001 – ein Standard-Container darf das HomeLab nie stören
            z["versuche"] = z.get("versuche", 0) + 1
            z["fehler"] = str(ex)[:200]
    if geaendert:
        try:
            datei.parent.mkdir(parents=True, exist_ok=True)
            datei.write_text(json.dumps(stand))
        except OSError:
            pass
    return neu
