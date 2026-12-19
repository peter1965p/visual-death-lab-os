"""Cockpit-Seiten Bluetooth, Drucker, Tastatur, Maus und Benutzer.

Jede Änderung geht über die Werkzeuge des Systems (bluetoothctl, CUPS, KWin, kwriteconfig6, polkit). Angenommen wird
nur, was vorher selbst angeboten wurde; Passwörter fragt immer das System ab, nie das Cockpit."""
import json
import os
import pwd
import re
import shutil
import subprocess
import threading
from pathlib import Path

from fehler import Fehler

KWIN_EINGABE = "/org/kde/KWin/InputDevice"
ADRESSE = re.compile(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}")
DRUCKERNAME = re.compile(r"[A-Za-z0-9_-]{1,60}")
BENUTZERNAME = re.compile(r"[a-z_][a-z0-9_-]{0,31}")
LAYOUTS = {"de": "Deutsch", "us": "Englisch (USA)", "gb": "Englisch (UK)", "at": "Deutsch (Österreich)",
           "ch": "Schweiz", "fr": "Französisch", "es": "Spanisch", "it": "Italienisch", "pl": "Polnisch",
           "ru": "Russisch", "tr": "Türkisch"}


def _wert(text: str):
    """Antwort von busctl get-property („b true“, „d 0.4“, „s "Name"“) als Python-Wert."""
    art, _, rest = text.strip().partition(" ")
    if art == "b":
        return rest == "true"
    if art in ("d", "i", "u", "x", "t"):
        return float(rest) if art == "d" else int(rest)
    return rest.strip('"')


class Geraete:
    def __init__(self, run, oeffnen, heim: Path | None = None, sys_bt="/sys/class/bluetooth"):
        self.run, self.oeffnen = run, oeffnen
        self.heim = Path(heim or Path.home())
        self.sys_bt = Path(sys_bt)

    def _config(self, datei: str, gruppe: list[str], schluessel: str, sonst: str = "") -> str:
        gruppen = [a for g in gruppe for a in ("--group", g)]
        return self.run("kreadconfig6", "--file", datei, *gruppen, "--key", schluessel, "--default", sonst).strip()

    def _schreiben(self, datei: str, gruppe: list[str], schluessel: str, wert: str) -> None:
        gruppen = [a for g in gruppe for a in ("--group", g)]
        self.run("kwriteconfig6", "--notify", "--file", datei, *gruppen, "--key", schluessel, wert)

    # ---- Maus
    def _eingaben(self) -> list[str]:
        text = self.run("busctl", "--user", "get-property", "org.kde.KWin", KWIN_EINGABE,
                        "org.kde.KWin.InputDeviceManager", "devicesSysNames")
        return re.findall(r'"(event\d+)"', text)

    def _eigenschaft(self, geraet: str, name: str):
        return _wert(self.run("busctl", "--user", "get-property", "org.kde.KWin", f"{KWIN_EINGABE}/{geraet}",
                              "org.kde.KWin.InputDevice", name))

    def maus(self) -> dict:
        maeuse = []
        for g in self._eingaben():
            if not self._eigenschaft(g, "pointer"):
                continue
            maeuse.append({"id": g, "name": str(self._eigenschaft(g, "name")).strip(),
                           "touchpad": self._eigenschaft(g, "touchpad"),
                           "tempo": round(100 * self._eigenschaft(g, "pointerAcceleration")),
                           "links": self._eigenschaft(g, "leftHanded"), "natuerlich": self._eigenschaft(g, "naturalScroll"),
                           "flach": self._eigenschaft(g, "pointerAccelerationProfileFlat"),
                           "rad": self._eigenschaft(g, "scrollFactor")})
        return {"maeuse": maeuse, "doppelklick": int(self._config("kdeglobals", ["KDE"], "DoubleClickInterval", "400")),
                "einfachklick": self._config("kdeglobals", ["KDE"], "SingleClick", "false") == "true"}

    def maus_setzen(self, was: str, wert, ziel: str):
        eigenschaft = {"tempo": ("pointerAcceleration", "d"), "links": ("leftHanded", "b"),
                       "natuerlich": ("naturalScroll", "b"), "flach": ("pointerAccelerationProfileFlat", "b"),
                       "rad": ("scrollFactor", "d")}
        if was == "doppelklick":
            if not isinstance(wert, int) or not 100 <= wert <= 2000:
                raise Fehler("Doppelklickzeit zwischen 100 und 2000 ms.")
            return self._schreiben("kdeglobals", ["KDE"], "DoubleClickInterval", str(wert))
        if was == "einfachklick":
            return self._schreiben("kdeglobals", ["KDE"], "SingleClick", "true" if wert else "false")
        if was not in eigenschaft or ziel not in self._eingaben() or not self._eigenschaft(ziel, "pointer"):
            raise Fehler("Diese Maus gibt es nicht.")
        name, art = eigenschaft[was]
        if art == "b":
            roh = "true" if wert else "false"
        elif was == "tempo" and isinstance(wert, (int, float)) and -100 <= wert <= 100:
            roh = str(wert / 100)
        elif was == "rad" and wert in (0.5, 1, 1.5, 2, 3):
            roh = str(wert)
        else:
            raise Fehler("Dieser Wert wird nicht angeboten.")
        pfad = f"{KWIN_EINGABE}/{ziel}"
        self.run("busctl", "--user", "--", "set-property", "org.kde.KWin", pfad, "org.kde.KWin.InputDevice", name, art, roh)
        if was == "flach":  # das beschleunigte Profil ist das Gegenstück
            self.run("busctl", "--user", "--", "set-property", "org.kde.KWin", pfad, "org.kde.KWin.InputDevice",
                     "pointerAccelerationProfileAdaptive", "b", "false" if wert else "true")

    # ---- Tastatur
    def tastatur(self) -> dict:
        system = dict(re.findall(r"^\s*(X11 Layout|VC Keymap): (\S+)", self.run("localectl", "status"), re.M))
        liste = self._config("kxkbrc", ["Layout"], "LayoutList") or system.get("X11 Layout", "de")
        return {"layout": liste.split(",")[0], "layouts": [[k, v] for k, v in LAYOUTS.items()],
                "system": system.get("X11 Layout", "?"),
                "pause": int(self._config("kcminputrc", ["Keyboard"], "RepeatDelay", "600")),
                "rate": round(float(self._config("kcminputrc", ["Keyboard"], "RepeatRate", "25"))),
                "numlock": self._config("kcminputrc", ["Keyboard"], "NumLock", "2") == "0"}

    def tastatur_setzen(self, was: str, wert, ziel: str):
        if was in ("layout", "systemlayout"):
            if wert not in LAYOUTS:
                raise Fehler("Diese Belegung wird nicht angeboten.")
            if was == "systemlayout":  # Anmeldung und Konsole; polkit fragt nach dem Passwort
                return self.oeffnen(["localectl", "set-x11-keymap", wert])
            self._schreiben("kxkbrc", ["Layout"], "LayoutList", wert)
            self._schreiben("kxkbrc", ["Layout"], "Use", "true")
        elif was == "pause" and isinstance(wert, int) and 150 <= wert <= 1500:
            self._schreiben("kcminputrc", ["Keyboard"], "RepeatDelay", str(wert))
        elif was == "rate" and isinstance(wert, int) and 2 <= wert <= 80:
            self._schreiben("kcminputrc", ["Keyboard"], "RepeatRate", str(wert))
        elif was == "numlock":
            self._schreiben("kcminputrc", ["Keyboard"], "NumLock", "0" if wert else "1")
        else:
            raise Fehler("Dieser Wert wird nicht angeboten.")
        self.run("busctl", "--user", "call", "org.kde.KWin", "/KWin", "org.kde.KWin", "reconfigure")

    # ---- Drucker
    def drucker(self) -> dict:
        standard = re.search(r"destination: (\S+)", self.run("lpstat", "-d", gut=(0, 1)))
        liste = []
        for name, zustand in re.findall(r"^printer (\S+) (.*)$", self.run("lpstat", "-p", gut=(0, 1)), re.M):
            liste.append({"name": name, "bereit": "disabled" not in zustand, "druckt": "printing" in zustand,
                          "standard": bool(standard) and standard.group(1) == name})
        auftraege = [{"id": z.split()[0], "text": " ".join(z.split()[1:])}
                     for z in self.run("lpstat", "-o", gut=(0, 1)).split("\n") if z.strip()]
        return {"drucker": liste, "auftraege": auftraege[:50]}

    def drucker_suchen(self) -> dict:
        """Netzwerkdrucker, die ohne Treiber angesprochen werden können (dauert ein paar Sekunden)."""
        if not self._laeuft("avahi-daemon"):
            return {"funde": [], "dienst": False}
        funde = []
        for uri in self.run("driverless", gut=(0, 1)).split("\n"):
            uri = uri.strip()
            if uri.startswith(("ipp://", "ipps://")):
                roh = re.sub(r"\._ipps?\._tcp.*$", "", uri.split("://", 1)[1]).replace("%20", " ")
                funde.append({"uri": uri, "name": roh})
        return {"funde": funde, "dienst": True}

    def _laeuft(self, dienst: str) -> bool:
        return self.run("systemctl", "is-active", dienst, gut=(0, 1, 3, 4)).strip() == "active"

    def _einschalten(self, dienst: str):
        self.oeffnen(["pkexec", "systemctl", "enable", "--now", dienst])

    def drucker_setzen(self, was: str, wert, ziel: str):
        if was == "suchdienst":
            return self._einschalten("avahi-daemon.service")
        if was == "neu":
            if ziel not in [f["uri"] for f in self.drucker_suchen()["funde"]] or not DRUCKERNAME.fullmatch(str(wert)):
                raise Fehler("Bitte einen gefundenen Drucker und einen Namen aus Buchstaben, Ziffern, _ und - wählen.")
            return self.oeffnen(["pkexec", "lpadmin", "-p", wert, "-E", "-v", ziel, "-m", "everywhere"])
        stand = self.drucker()
        if was == "abbrechen":
            if ziel not in [a["id"] for a in stand["auftraege"]]:
                raise Fehler("Diesen Auftrag gibt es nicht.")
            return self.run("cancel", ziel)
        if ziel not in [d["name"] for d in stand["drucker"]]:
            raise Fehler("Diesen Drucker gibt es nicht.")
        if was == "standard":
            self.run("lpoptions", "-d", ziel)
        elif was == "testseite":
            self.run("lp", "-d", ziel, "/usr/share/cups/data/testprint")
        elif was == "entfernen":
            self.oeffnen(["pkexec", "lpadmin", "-x", ziel])
        else:
            raise Fehler("Unbekannte Einstellung.")

    # ---- Bluetooth
    def bluetooth(self) -> dict:
        if not self.sys_bt.is_dir() or not any(self.sys_bt.iterdir()):
            return {"adapter": False, "an": False, "geraete": []}
        if not self._laeuft("bluetooth"):  # ohne Dienst wartet bluetoothctl ewig
            return {"adapter": True, "an": False, "dienst": False, "geraete": []}
        an = "Powered: yes" in self.run("bluetoothctl", "show", gut=(0, 1))
        liste = []
        for adresse, name in re.findall(r"^Device (\S+) (.*)$", self.run("bluetoothctl", "devices", gut=(0, 1)), re.M):
            if not ADRESSE.fullmatch(adresse):
                continue
            info = self.run("bluetoothctl", "info", adresse, gut=(0, 1))
            liste.append({"id": adresse, "name": name, "verbunden": "Connected: yes" in info,
                          "gekoppelt": "Paired: yes" in info})
        liste.sort(key=lambda g: (not g["verbunden"], not g["gekoppelt"], g["name"].lower()))
        return {"adapter": True, "an": an, "geraete": liste}

    def bluetooth_setzen(self, was: str, wert, ziel: str):
        if was == "dienst":
            return self._einschalten("bluetooth.service")
        if was == "an":
            return self.run("bluetoothctl", "power", "on" if wert else "off")
        if was == "suchen":
            return self.oeffnen(["bluetoothctl", "--timeout", "20", "scan", "on"])
        if ziel not in [g["id"] for g in self.bluetooth()["geraete"]]:
            raise Fehler("Dieses Gerät gibt es nicht.")
        if was == "koppeln":
            self.run("bluetoothctl", "pair", ziel)
            self.run("bluetoothctl", "trust", ziel)
            self.run("bluetoothctl", "connect", ziel)
        elif was in ("verbinden", "trennen", "vergessen"):
            self.run("bluetoothctl", {"verbinden": "connect", "trennen": "disconnect", "vergessen": "remove"}[was], ziel)
        else:
            raise Fehler("Unbekannte Einstellung.")

    # ---- Benutzer
    def _menschen(self) -> list:
        return [p for p in pwd.getpwall() if 1000 <= p.pw_uid < 60000 and not p.pw_shell.endswith(("nologin", "false"))]

    def benutzer(self) -> dict:
        ich = pwd.getpwuid(os.getuid()).pw_name
        liste = []
        for p in self._menschen():
            gruppen = self.run("id", "-nG", p.pw_name).split()
            liste.append({"name": p.pw_name, "voll": p.pw_gecos.split(",")[0], "verwalter": "wheel" in gruppen,
                          "ich": p.pw_name == ich, "ordner": p.pw_dir})
        return {"benutzer": liste}

    def _im_terminal(self, *befehl: str):
        """Passwörter gibt man im Terminal direkt bei passwd ein, sie laufen nie durchs Cockpit."""
        self.oeffnen(["konsole", "--nofork", "--hold", "-e", *befehl])

    def benutzer_setzen(self, was: str, wert, ziel: str):
        if was == "neu":
            name, voll = str(ziel), str(wert or "")
            if not BENUTZERNAME.fullmatch(name) or name in [p.pw_name for p in pwd.getpwall()] \
                    or len(voll) > 60 or any(z in voll for z in ":,\n"):
                raise Fehler("Anmeldename: Kleinbuchstaben, Ziffern, _ und -, und noch nicht vergeben.")
            return self._im_terminal("sh", "-c", 'pkexec useradd -m -c "$2" "$1" && sudo passwd "$1"', "sh", name, voll)
        konto = next((b for b in self.benutzer()["benutzer"] if b["name"] == ziel), None)
        if konto is None:
            raise Fehler("Diesen Benutzer gibt es nicht.")
        if was == "passwort":
            return self._im_terminal("passwd") if konto["ich"] else self._im_terminal("sudo", "passwd", ziel)
        if was == "verwalter":
            if konto["ich"] and not wert:
                raise Fehler("Dir selbst nimmst du die Verwaltungsrechte nicht weg.")
            return self.oeffnen(["pkexec", "gpasswd", "-a" if wert else "-d", ziel, "wheel"])
        if was == "vollername":
            if not isinstance(wert, str) or len(wert) > 60 or any(z in wert for z in ":,\n"):
                raise Fehler("Der Name darf kein : oder , enthalten.")
            return self.oeffnen(["pkexec", "usermod", "-c", wert, ziel])
        raise Fehler("Unbekannte Einstellung.")
