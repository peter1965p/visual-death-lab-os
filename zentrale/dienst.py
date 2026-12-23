#!/usr/bin/env python3
"""Visual Death Cockpit: die wichtigsten Einstellungen in unserem Look. Ändert nur über die Werkzeuge von KDE und PipeWire,
Hinter KDE bleibt nur die Desktop-Optik. Lauscht nur auf 127.0.0.1, jeder Aufruf braucht das Token dieses Starts."""
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "homelab"))
import router  # noqa: E402
sys.path.insert(0, str(HIER))
try:
    import monitor  # noqa: E402
except ImportError:  # ältere Aktualisierer kennen die Datei noch nicht – sie kommt beim nächsten Lauf
    monitor = None
try:
    from fehler import Fehler  # noqa: E402
    import einstellungen_system  # noqa: E402
    import geraete  # noqa: E402
    import netz  # noqa: E402
except ImportError:
    einstellungen_system = geraete = netz = None

    class Fehler(Exception):
        pass

WEB = HIER / "web"
PROGRAMME = HIER.parent
AKZENTE = ["#f5a623", "#5aa0e6", "#3ecf8e", "#f0716a"]
BILDER = Path("/usr/share/wallpapers")
KDE = {"anzeige": "kcm_kscreen", "klang": "kcm_pulseaudio", "netzwerk": "kcm_networkmanagement", "bluetooth": "kcm_bluetooth",
       "drucker": "kcm_printer_manager", "tastatur": "kcm_keyboard", "maus": "kcm_mouse", "benutzer": "kcm_users",
       "schriften": "kcm_fonts", "alle": ""}
BEDENKZEIT = 15
UPDATES_FRISCH = 300   # Sekunden, so lange gilt eine Zählung
UPDATES_FRIST = 45     # Sekunden, danach gilt checkupdates als hängend
UPDATES_DB = Path(tempfile.gettempdir()) / f"vd-zentrale-checkup-{os.getuid()}"
DREHUNGEN = {1: "none", 2: "left", 4: "inverted", 8: "right"}
GERAETE = ("maus", "tastatur", "drucker", "bluetooth", "benutzer")
SYSTEM = ("zeit", "energie", "autostart", "programme")


def takt(wurzel=Path("/sys/devices/system/cpu")) -> tuple[float | None, float | None]:
    """(jetzt im Mittel aller Threads, Höchsttakt) in GHz; in VMs oft nicht vorhanden."""
    try:
        jetzt = [int(f.read_text()) for f in wurzel.glob("cpu[0-9]*/cpufreq/scaling_cur_freq")]
        spitze = int((wurzel / "cpu0/cpufreq/cpuinfo_max_freq").read_text())
    except (OSError, ValueError):
        return None, None
    return (round(sum(jetzt) / len(jetzt) / 1e6, 2), round(spitze / 1e6, 2)) if jetzt else (None, None)


def regler_moeglich() -> list[str]:
    try:
        return Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_available_governors").read_text().split()
    except OSError:
        return []


def lauf(*befehl, gut=(0,)) -> str:
    try:
        r = subprocess.run(befehl, capture_output=True, text=True, errors="replace", timeout=90,
                           env={**os.environ, "LC_ALL": "C.UTF-8"})
    except FileNotFoundError as e:
        raise Fehler(f"{befehl[0]} ist nicht installiert.") from e
    except subprocess.TimeoutExpired as e:
        raise Fehler(f"{befehl[0]} antwortet nicht.") from e
    if r.returncode not in gut:
        raise Fehler((r.stderr or r.stdout).strip()[:200] or f"{befehl[0]} meldet Fehler {r.returncode}")
    return r.stdout


def starten_losgeloest(befehl):
    if not shutil.which(befehl[0]):
        raise Fehler(f"{befehl[0]} ist nicht installiert.")
    subprocess.Popen(befehl, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)


def platten(mounts, belegung=shutil.disk_usage):
    """Eingehängte echte Platten, jede einmal (btrfs-Unterordner und /boot zählen nicht extra)."""
    gesehen, liste = set(), []
    zeilen = [z.split() for z in mounts.split("\n") if z.startswith("/dev/")]
    for geraet, ort, art, *_ in sorted(zeilen, key=lambda z: len(z[1])):
        ort = ort.replace("\\040", " ")
        if geraet in gesehen or art in ("squashfs", "iso9660", "udf") or ort.startswith(("/boot", "/efi")):
            continue
        try:
            b = belegung(ort)
        except OSError:
            continue
        gesehen.add(geraet)
        if b.total < 8 * 1024 ** 3:
            continue
        # wie df: die für root reservierten Blöcke zählen nicht zum verfügbaren Platz
        liste.append({"ort": ort, "belegt": b.used, "gesamt": b.total,
                      "prozent": round(100 * b.used / max(1, b.used + b.free))})
    daten = [x for x in liste if x["ort"] != "/"]
    for x in liste:
        x["name"] = "System-Platte" if x["ort"] == "/" else "Daten-Platte" if len(daten) == 1 else os.path.basename(x["ort"])
    return liste


def cpu_zeiten(stat):
    """(Arbeit, gesamt) aus der ersten Zeile von /proc/stat."""
    z = [int(x) for x in stat.split("\n", 1)[0].split()[1:9]]
    return sum(z) - z[3] - z[4], sum(z)


class Zentrale:
    def __init__(self, run=lauf, oeffnen=starten_losgeloest, zeitgeber=threading.Timer):
        self.run, self.oeffnen_mit, self.zeitgeber = run, oeffnen, zeitgeber
        self.offen = None  # Bildschirmänderung, die noch bestätigt werden muss
        self.cpu_vorher = None
        self.monitor = monitor.Monitor() if monitor else None
        self.geraete = geraete.Geraete(run, oeffnen) if geraete else None
        self.einstellungen = einstellungen_system.Einstellungen(run, oeffnen) if geraete else None
        self.netz = netz.Netz(run, oeffnen) if netz else None
        self.schloss = threading.Lock()
        self._updates_stand, self._updates_schloss = None, threading.Lock()

    # ---- Lesen
    def anzeige(self):
        liste = []
        for o in json.loads(self.run("kscreen-doctor", "-j"))["outputs"]:
            if not o.get("connected"):
                continue
            modi = [{"id": str(m["id"]), "groesse": f"{m['size']['width']} × {m['size']['height']}",
                     "hz": round(m["refreshRate"])} for m in o["modes"]]
            liste.append({"name": o["name"], "modus": str(o.get("currentModeId", "")), "skala": o.get("scale", 1), "modi": modi,
                          "an": o.get("enabled", False), "x": o.get("pos", {}).get("x", 0),
                          "drehung": DREHUNGEN.get(o.get("rotation", 1), "none"), "haupt": o.get("priority") == 1})
        try:
            helligkeit = []
            for d in re.findall(r'"(\w+)"', self._eigenschaft("/org/kde/ScreenBrightness", "org.kde.ScreenBrightness", "DisplaysDBusNames")):
                weg = f"/org/kde/ScreenBrightness/{d}"
                zahl = lambda n: int(self._eigenschaft(weg, "org.kde.ScreenBrightness.Display", n).split()[-1])
                name = self._eigenschaft(weg, "org.kde.ScreenBrightness.Display", "Label").split('"')
                helligkeit.append({"id": d, "name": name[1] if len(name) > 1 else d,
                                   "wert": round(100 * zahl("Brightness") / max(1, zahl("MaxBrightness")))})
        except (Fehler, ValueError, IndexError):
            helligkeit = []
        return {"bildschirme": liste, "helligkeit": helligkeit, "offen": self.offen is not None}

    def _eigenschaft(self, weg, schnittstelle, name):
        return self.run("busctl", "--user", "get-property", "org.kde.ScreenBrightness", weg, schnittstelle, name)

    def klang(self):
        geraete, bereich, in_audio = {"ausgabe": [], "eingabe": []}, None, False
        for z in self.run("wpctl", "status").split("\n"):
            if z and not z.startswith((" ", "│", "├", "└")):
                in_audio = z.strip() == "Audio"
                continue
            if not in_audio:
                continue
            kopf = re.search(r"[├└]─ (.+?):\s*$", z)
            if kopf:
                bereich = {"Sinks": "ausgabe", "Sources": "eingabe"}.get(kopf.group(1))
                continue
            m = re.search(r"(\*)?\s+(\d+)\.\s+(.+?)\s+\[vol: ([\d.]+)( MUTED)?\]", z)
            if bereich and m:
                geraete[bereich].append({"id": m.group(2), "name": m.group(3), "laut": round(float(m.group(4)) * 100),
                                         "stumm": bool(m.group(5)), "standard": bool(m.group(1))})
        return geraete

    def netzwerk(self):
        karten = []
        for z in self.run("nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device").split("\n"):
            f = z.replace("\\:", "\x00").split(":")
            if len(f) == 4 and f[1] in ("ethernet", "wifi", "wwan", "bridge", "gsm"):
                karten.append({"karte": f[0], "art": f[1], "verbunden": f[2].startswith("connected"), "name": f[3].replace("\x00", ":")})
        try:
            wlan = self.run("nmcli", "radio", "wifi").strip() == "enabled" if any(k["art"] == "wifi" for k in karten) else None
        except Fehler:
            wlan = None
        return {"karten": karten, "wlan": wlan}

    def updates(self):
        """Zahl der Updates. checkupdates gleicht dabei die Paketlisten übers Netz ab und kann hängen; deshalb: eigene
        Arbeitsdatenbank (SysUpdate nutzt die Standard-Datenbank, beide stören sich sonst gegenseitig), höchstens
        eine Prüfung gleichzeitig, kurze Frist und bei Fehlschlag der letzte bekannte Stand statt einer Fehlermeldung."""
        stand = self._updates_stand
        if not stand or time.time() - stand[0] > UPDATES_FRISCH:
            with self._updates_schloss:
                stand = self._updates_stand
                if not stand or time.time() - stand[0] > UPDATES_FRISCH:
                    try:
                        roh = self.run("timeout", str(UPDATES_FRIST), "env", f"CHECKUPDATES_DB={UPDATES_DB}/",
                                       "checkupdates", gut=(0, 2))
                        repo = [z for z in roh.split("\n") if z.strip()]
                        try:   # wie SysUpdate: auch AUR-Pakete zählen (paru fehlt oder antwortet nicht: dann ohne AUR)
                            aur = [z for z in self.run("timeout", str(UPDATES_FRIST), "paru", "-Qua", gut=(0, 1)).split("\n") if z.strip()]
                        except Fehler:
                            aur = stand[2] if stand else []
                        stand = self._updates_stand = (time.time(), repo, aur, False)
                    except Fehler:
                        if not stand:
                            raise
                        stand = (*stand[:3], True)   # alter Stand, als veraltet gekennzeichnet
        try:
            auto = self.run("systemctl", "is-enabled", "auto-update.timer", gut=(0, 1, 4)).strip() == "enabled"
        except Fehler:
            auto = False
        zeit, repo, aur, veraltet = stand
        return {"anzahl": len(repo) + len(aur), "system": len(repo), "aur": len(aur), "pakete": repo[:200],
                "aur_pakete": aur[:50], "automatisch": auto, "veraltet": veraltet,
                "stand": time.strftime("%H:%M", time.localtime(zeit))}

    def aussehen(self):
        schema = self.run("kreadconfig6", "--file", "kdeglobals", "--group", "General", "--key", "ColorScheme").strip()
        nacht = self.run("kreadconfig6", "--file", "kwinrc", "--group", "NightColor", "--key", "Active").strip() == "true"
        akzent = self.run("kreadconfig6", "--file", "kdeglobals", "--group", "General", "--key", "AccentColor").strip()
        if re.fullmatch(r"\d+,\d+,\d+", akzent):
            akzent = "#%02x%02x%02x" % tuple(map(int, akzent.split(",")))
        return {"dunkel": "hell" not in schema.lower() and "light" not in schema.lower(), "schema": schema, "nacht": nacht,
                "akzent": akzent.lower(), "akzente": AKZENTE, "bilder": [b.name for b in self._bilder()]}

    def _bilder(self):
        return sorted(p for p in BILDER.glob("*") if p.suffix.lower() in (".png", ".jpg")) if BILDER.is_dir() else []

    def system(self, wurzel="/"):
        mem = {z.split(":")[0]: int(z.split()[1]) * 1024 for z in Path("/proc/meminfo").read_text().split("\n") if z}
        platte = shutil.disk_usage(wurzel)
        kerne = os.cpu_count() or 1
        jetzt, vorher = cpu_zeiten(Path("/proc/stat").read_text()), self.cpu_vorher
        self.cpu_vorher = jetzt
        if vorher and jetzt[1] > vorher[1]:
            cpu = round(100 * (jetzt[0] - vorher[0]) / (jetzt[1] - vorher[1]))
        else:  # erster Aufruf: noch kein Vergleichswert
            cpu = round(100 * os.getloadavg()[0] / kerne)
        eigen = Path("/etc/vdlab-release")
        osname = eigen.read_text().strip() if eigen.is_file() else dict(
            z.split("=", 1) for z in Path("/etc/os-release").read_text().split("\n") if "=" in z).get("PRETTY_NAME", "Linux")
        return {"name": os.uname().nodename, "os": osname.strip('"'), "ram": mem["MemTotal"] - mem["MemAvailable"],
                "ram_max": mem["MemTotal"], "cpu": max(0, min(100, cpu)), "kerne": kerne, "ghz": takt()[0], "ghz_max": takt()[1],
                "platten": platten(Path("/proc/mounts").read_text()),
                "platte": platte.used, "platte_max": platte.total, "benutzer": os.environ.get("USER", "")}

    def messwerte(self):
        if not self.monitor:
            raise Fehler("Der Systemmonitor kommt mit der nächsten Aktualisierung.")
        werte = self.monitor.lesen()
        werte["schalter"] = bool(shutil.which("pkexec") and shutil.which("cpupower") and "performance" in regler_moeglich())
        return werte

    def lesen(self, bereich):
        wege = {"anzeige": self.anzeige, "klang": self.klang, "netzwerk": self.netzwerk, "updates": self.updates,
                "aussehen": self.aussehen, "system": self.system, "router": router.erkennen,
                "tonseite": self.tonseite, "netzseite": self.netzseite,
                "monitor": self.messwerte}
        if self.geraete:
            wege.update({n: getattr(self.geraete, n) for n in GERAETE})
            wege.update({n: getattr(self.einstellungen, n) for n in SYSTEM})
            wege["druckersuche"] = self.geraete.drucker_suchen
            wege["lampen"] = self.geraete.lampen
        if bereich not in wege:
            raise Fehler("Unbekannter Bereich.")
        try:
            return wege[bereich]()
        except (ValueError, KeyError, OSError) as e:
            raise Fehler(f"Antwort nicht verstanden ({type(e).__name__}).") from e

    # ---- Ändern
    def setzen(self, was, wert=None, ziel=None, bereich=None):
        with self.schloss:
            if bereich == "netz" and self.netz:
                self.netz.setzen(str(was), wert, str(ziel or ""))
                return {}
            if bereich:  # die eigenen Einstellungsseiten
                teil = self.geraete if bereich in GERAETE else self.einstellungen if bereich in SYSTEM else None
                if teil is None:
                    raise Fehler("Unbekannter Bereich.")
                getattr(teil, f"{bereich}_setzen")(str(was), wert, str(ziel or ""))
                return {}
            f = getattr(self, f"_setze_{was}", None) if re.fullmatch(r"[a-z]+(_[a-z]+)*", str(was)) else None
            if f is None:
                raise Fehler("Unbekannte Einstellung.")
            return f(wert, ziel)

    def _bildschirm(self, name):
        b = next((b for b in self.anzeige()["bildschirme"] if b["name"] == name), None)
        if b is None:
            raise Fehler("Diesen Bildschirm gibt es nicht.")
        return b

    def _warte_frei(self):
        if self.offen:
            raise Fehler("Bitte erst die letzte Änderung bestätigen oder verwerfen.")

    def _bedenken(self, rueckweg):
        uhr = self.zeitgeber(BEDENKZEIT, self._zurueckstellen)
        uhr.daemon = True
        self.offen = (uhr, rueckweg)
        uhr.start()
        return {"bedenkzeit": BEDENKZEIT}

    def _mit_bedenkzeit(self, neu, alt):
        self._warte_frei()
        neu, alt = ([x] if isinstance(x, str) else x for x in (neu, alt))
        self.run("kscreen-doctor", *neu)
        return self._bedenken(lambda: self.run("kscreen-doctor", *alt))

    def _zurueckstellen(self):
        offen, self.offen = self.offen, None
        if offen:
            offen[1]()

    def _setze_drehung(self, wert, ziel):
        b = self._bildschirm(ziel)
        if wert not in DREHUNGEN.values():
            raise Fehler("Diese Drehung gibt es nicht.")
        return self._mit_bedenkzeit(f"output.{ziel}.rotation.{wert}", f"output.{ziel}.rotation.{b['drehung']}")

    def _setze_bildschirm_an(self, wert, ziel):
        self._bildschirm(ziel)
        if not wert and not any(b["an"] and b["name"] != ziel for b in self.anzeige()["bildschirme"]):
            raise Fehler("Der letzte Bildschirm bleibt an.")
        ja, nein = f"output.{ziel}.enable", f"output.{ziel}.disable"
        return self._mit_bedenkzeit(ja if wert else nein, nein if wert else ja)

    def _setze_haupt(self, wert, ziel):
        self._bildschirm(ziel)
        self.run("kscreen-doctor", f"output.{ziel}.priority.1")
        return {}

    def _setze_nach_links(self, wert, ziel):
        """Tauscht mit dem linken Nachbarn und stellt alle lückenlos nebeneinander."""
        schirme = sorted((b for b in self.anzeige()["bildschirme"] if b["an"]), key=lambda b: b["x"])
        namen = [b["name"] for b in schirme]
        if ziel not in namen or namen.index(ziel) == 0:
            raise Fehler("Weiter nach links geht nicht.")
        alt = [f"output.{b['name']}.position.{b['x']},0" for b in schirme]
        i = namen.index(ziel)
        schirme[i - 1], schirme[i] = schirme[i], schirme[i - 1]
        neu, x = [], 0
        for b in schirme:
            neu.append(f"output.{b['name']}.position.{x},0")
            groesse = next((m["groesse"] for m in b["modi"] if m["id"] == b["modus"]), "1920 × 1080")
            breite, hoehe = (int(t) for t in groesse.split(" × "))
            x += round((hoehe if b["drehung"] in ("left", "right") else breite) / (b["skala"] or 1))
        return self._mit_bedenkzeit(neu, alt)

    def tonseite(self):
        karten = []
        for k in json.loads(self.run("pactl", "-f", "json", "list", "cards")):
            aktiv = k.get("active_profile", "")
            profile = [[n, p["description"]] for n, p in k["profiles"].items()
                       if n == aktiv or (p.get("available", True) and n != "pro-audio")]
            karten.append({"id": k["name"], "name": k["properties"].get("device.description", k["name"]),
                           "profil": aktiv, "profile": profile})
        return {**self.klang(), "karten": karten}

    def _setze_profil(self, wert, ziel):
        karte = next((k for k in self.tonseite()["karten"] if k["id"] == ziel), None)
        if karte is None or wert not in [p[0] for p in karte["profile"]]:
            raise Fehler("Dieses Profil gibt es nicht.")
        self.run("pactl", "set-card-profile", ziel, wert)
        return {}

    def netzseite(self):
        if not self.netz:
            raise Fehler("Die Netzwerkseite kommt mit der nächsten Aktualisierung.")
        return self.netz.lesen()

    def _setze_ip(self, wert, ziel):
        self._warte_frei()
        return self._bedenken(self.netz.ip_aendern(str(ziel), wert))

    def _setze_modus(self, wert, ziel):
        b = self._bildschirm(ziel)
        if wert not in [m["id"] for m in b["modi"]]:
            raise Fehler("Diese Auflösung gibt es nicht.")
        return self._mit_bedenkzeit(f"output.{ziel}.mode.{wert}", f"output.{ziel}.mode.{b['modus']}")

    def _setze_skala(self, wert, ziel):
        b = self._bildschirm(ziel)
        if wert not in (1, 1.25, 1.5, 1.75, 2):
            raise Fehler("Diese Skalierung wird nicht angeboten.")
        return self._mit_bedenkzeit(f"output.{ziel}.scale.{wert}", f"output.{ziel}.scale.{b['skala']}")

    def _setze_behalten(self, wert, ziel):
        if not self.offen:
            return {}
        if wert:
            self.offen[0].cancel()
            self.offen = None
        else:
            self.offen[0].cancel()
            self._zurueckstellen()
        return {}

    def _prozent(self, wert, mindestens=0):
        if not isinstance(wert, int) or isinstance(wert, bool) or not mindestens <= wert <= 100:
            raise Fehler("Wert außerhalb des Bereichs.")
        return wert

    def _setze_helligkeit(self, wert, ziel):
        wert = self._prozent(wert, 5)  # nie ganz dunkel
        if ziel not in [h["id"] for h in self.anzeige()["helligkeit"]]:
            raise Fehler("Hier lässt sich die Helligkeit nicht stellen.")
        weg = f"/org/kde/ScreenBrightness/{ziel}"
        hoechst = int(self._eigenschaft(weg, "org.kde.ScreenBrightness.Display", "MaxBrightness").split()[-1])
        self.run("busctl", "--user", "call", "org.kde.ScreenBrightness", weg, "org.kde.ScreenBrightness.Display",
                 "SetBrightness", "iu", str(round(hoechst * wert / 100)), "0")
        return {}

    def _tongeraet(self, ziel):
        if not any(g["id"] == ziel for liste in self.klang().values() for g in liste):
            raise Fehler("Dieses Tongerät gibt es nicht.")
        return ziel

    def _setze_lautstaerke(self, wert, ziel):
        self.run("wpctl", "set-volume", self._tongeraet(ziel), f"{self._prozent(wert)}%")
        return {}

    def _setze_stumm(self, wert, ziel):
        self.run("wpctl", "set-mute", self._tongeraet(ziel), "1" if wert else "0")
        return {}

    def _setze_standard(self, wert, ziel):
        self.run("wpctl", "set-default", self._tongeraet(ziel))
        return {}

    def _setze_wlan(self, wert, ziel):
        self.run("nmcli", "radio", "wifi", "on" if wert else "off")
        return {}

    def _setze_dunkel(self, wert, ziel):
        self.run("plasma-apply-colorscheme", "ITLabDunkel" if wert else "ITLabHell")
        return {}

    def _setze_akzent(self, wert, ziel):
        if wert not in AKZENTE:
            raise Fehler("Diese Farbe wird nicht angeboten.")
        self.run("plasma-apply-colorscheme", "--accent-color", wert)
        # KDE merkt sich die Farbe dabei nicht immer: selbst festhalten, damit sie bleibt und angezeigt wird
        self.run("kwriteconfig6", "--file", "kdeglobals", "--group", "General", "--key", "AccentColor",
                 ",".join(str(int(wert[i:i + 2], 16)) for i in (1, 3, 5)))
        return {}

    def _setze_hintergrund(self, wert, ziel):
        bild = next((b for b in self._bilder() if b.name == wert), None)
        if bild is None:
            raise Fehler("Dieses Bild gibt es nicht.")
        self.run("plasma-apply-wallpaperimage", str(bild))
        return {}

    def _setze_leistung(self, wert, ziel):
        """Nur der Frequenzregler, kein Übertakten; nach einem Neustart steht alles wieder wie vorher."""
        normal = "schedutil" if "schedutil" in regler_moeglich() else "powersave"
        self.oeffnen_mit(["pkexec", "cpupower", "frequency-set", "-g", "performance" if wert else normal])
        return {}

    def _setze_nacht(self, wert, ziel):
        self.run("kwriteconfig6", "--file", "kwinrc", "--group", "NightColor", "--key", "Active", "true" if wert else "false")
        self.run("busctl", "--user", "call", "org.kde.KWin", "/KWin", "org.kde.KWin", "reconfigure")
        return {}

    def oeffnen(self, was):
        if was in KDE:
            befehl = ["systemsettings", KDE[was]] if KDE[was] else ["systemsettings"]
        elif was == "sysupdate":
            befehl = ["auto-update-gui"]
        elif was == "homelab":
            befehl = [sys.executable, str(PROGRAMME / "homelab" / "desktop.py")]
        elif was == "umzug":
            befehl = [sys.executable, str(PROGRAMME / "umzug" / "fenster.py")]
        else:
            raise Fehler("Unbekanntes Programm.")
        self.oeffnen_mit(befehl)


def handler(z: Zentrale, token: str):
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
            gast = self.headers.get("Host", "").rsplit(":", 1)[0]
            return gast in ("127.0.0.1", "localhost") and secrets.compare_digest(
                self.headers.get("X-Zentrale-Token", "").encode(), token.encode())

        def do_GET(self):
            if not self.path.startswith("/api/"):
                return super().do_GET()
            if not self._erlaubt():
                return self._antwort(403, {"fehler": "Nicht erlaubt."})
            try:
                self._antwort(200, z.lesen(self.path[5:]))
            except Fehler as e:
                self._antwort(400, {"fehler": str(e)})

        def do_POST(self):
            if not self._erlaubt():
                return self._antwort(403, {"fehler": "Nicht erlaubt."})
            try:
                d = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 4096)) or "{}")
                if self.path == "/api/setzen":
                    return self._antwort(200, z.setzen(d.get("was"), d.get("wert"), d.get("ziel"), d.get("bereich")))
                if self.path == "/api/oeffnen":
                    z.oeffnen(str(d.get("was")))
                    return self._antwort(200, {})
                self._antwort(404, {"fehler": "Unbekannt."})
            except (Fehler, ValueError, AttributeError, TypeError) as e:
                self._antwort(400, {"fehler": str(e)})

    return H


def starten(port: int = 0, zentrale: Zentrale | None = None):
    token = secrets.token_urlsafe(32)
    server = ThreadingHTTPServer(("127.0.0.1", port), handler(zentrale or Zentrale(), token))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/index.html#{token}"
