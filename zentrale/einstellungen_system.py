"""Cockpit-Seiten für das System: Datum und Zeit, Sprache, Energie, Autostart und Standardprogramme.

Was Verwaltungsrechte braucht, fragt polkit selbst nach dem Passwort."""
import configparser
import re
from pathlib import Path

from fehler import Fehler

# Minuten, die angeboten werden; 0 = nie
ZEITEN = [0, 2, 5, 10, 15, 30, 60, 120]
ARTEN = {"browser": ("Webbrowser", ["x-scheme-handler/http", "x-scheme-handler/https", "text/html"]),
         "mail": ("E-Mail", ["x-scheme-handler/mailto"]),
         "ordner": ("Dateiverwaltung", ["inode/directory"]),
         "text": ("Texteditor", ["text/plain"]),
         "pdf": ("PDF-Anzeige", ["application/pdf"]),
         "bild": ("Bildbetrachter", ["image/jpeg", "image/png", "image/webp", "image/gif"]),
         "video": ("Video", ["video/mp4", "video/x-matroska", "video/webm"]),
         "musik": ("Musik", ["audio/mpeg", "audio/flac", "audio/ogg"])}
# ohne die steht der Schreibtisch nicht oder fragt nie mehr nach dem Passwort
FEST = ("plasma", "polkit", "powerdevil", "kwallet", "at-spi", "xembed", "gmenudbus", "user-dirs")


def desktop_eintrag(datei: Path) -> dict | None:
    lesen = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        lesen.read(datei, encoding="utf-8")
        e = lesen["Desktop Entry"]
    except (configparser.Error, KeyError, OSError, UnicodeDecodeError):
        return None
    return {"name": e.get("Name[de]") or e.get("Name") or datei.stem, "typ": e.get("Type", "Application"),
            "mime": [m for m in e.get("MimeType", "").split(";") if m],
            "versteckt": e.get("Hidden", "false").lower() == "true",
            "ohne_menue": e.get("NoDisplay", "false").lower() == "true",
            "nur": e.get("OnlyShowIn", ""), "nicht": e.get("NotShowIn", "")}


SITZUNG = "@sitzung"   # Pseudo-Eintrag im Autostart: Sitzung wiederherstellen (ksmserverrc loginMode)


class Einstellungen:
    def __init__(self, run, oeffnen, heim: Path | None = None, wurzel: Path = Path("/")):
        self.run, self.oeffnen = run, oeffnen
        self.heim, self.wurzel = Path(heim or Path.home()), Path(wurzel)

    # ---- Datum, Zeit, Sprache
    def zeit(self) -> dict:
        stand = dict(z.split("=", 1) for z in self.run("timedatectl", "show").split("\n") if "=" in z)
        sprache = re.search(r"LANG=(\S+)", self.run("localectl", "status"))
        return {"zone": stand.get("Timezone", ""), "zonen": self.run("timedatectl", "list-timezones").split(),
                "netzzeit": stand.get("NTP") == "yes", "abgeglichen": stand.get("NTPSynchronized") == "yes",
                "sprache": sprache.group(1) if sprache else "", "sprachen": self.run("localectl", "list-locales").split()}

    def zeit_setzen(self, was: str, wert, ziel: str):
        stand = self.zeit()
        if was == "zone" and wert in stand["zonen"]:
            return self.oeffnen(["timedatectl", "set-timezone", wert])
        if was == "netzzeit":
            return self.oeffnen(["timedatectl", "set-ntp", "true" if wert else "false"])
        if was == "sprache" and wert in stand["sprachen"]:
            return self.oeffnen(["localectl", "set-locale", f"LANG={wert}"])
        raise Fehler("Dieser Wert wird nicht angeboten.")

    # ---- Energie
    def _lies(self, gruppe: str, schluessel: str, sonst: str) -> str:
        return self.run("kreadconfig6", "--file", "powerdevilrc", "--group", "AC", "--group", gruppe,
                        "--key", schluessel, "--default", sonst).strip()

    def _schreib(self, gruppe: str, schluessel: str, wert: str) -> None:
        self.run("kwriteconfig6", "--notify", "--file", "powerdevilrc", "--group", "AC", "--group", gruppe,
                 "--key", schluessel, wert)

    def energie(self) -> dict:
        aus = 0
        if self._lies("Display", "TurnOffDisplayWhenIdle", "true") == "true":
            aus = max(0, int(self._lies("Display", "TurnOffDisplayIdleTimeoutSec", "600"))) // 60
        schlaf = 0
        if self._lies("SuspendAndShutdown", "AutoSuspendAction", "1") != "0":
            schlaf = int(self._lies("SuspendAndShutdown", "AutoSuspendIdleTimeoutSec", "900")) // 60
        return {"bildschirm": aus, "schlafen": schlaf, "zeiten": ZEITEN}

    def energie_setzen(self, was: str, wert, ziel: str):
        if wert not in ZEITEN or was not in ("bildschirm", "schlafen"):
            raise Fehler("Diese Zeit wird nicht angeboten.")
        if was == "bildschirm":
            self._schreib("Display", "TurnOffDisplayWhenIdle", "true" if wert else "false")
            self._schreib("Display", "TurnOffDisplayIdleTimeoutSec", str(wert * 60 if wert else -1))
        else:
            self._schreib("SuspendAndShutdown", "AutoSuspendAction", "1" if wert else "0")
            if wert:
                self._schreib("SuspendAndShutdown", "AutoSuspendIdleTimeoutSec", str(wert * 60))
        self.run("busctl", "--user", "call", "org.kde.Solid.PowerManagement", "/org/kde/Solid/PowerManagement",
                 "org.kde.Solid.PowerManagement", "reparseConfiguration")

    # ---- Autostart
    def _autostart_orte(self) -> tuple[Path, Path]:
        return self.heim / ".config" / "autostart", self.wurzel / "etc" / "xdg" / "autostart"

    def autostart(self) -> dict:
        eigen, system = self._autostart_orte()
        liste = {}
        for ordner, herkunft in ((system, "System"), (eigen, "Eigene")):
            for datei in sorted(ordner.glob("*.desktop")):
                e = desktop_eintrag(datei)
                if e is None:
                    continue
                if datei.name in liste:  # der eigene Eintrag überschreibt nur den Schalter
                    liste[datei.name]["an"] = not e["versteckt"]
                    continue
                if (e["nur"] and "KDE" not in e["nur"]) or "KDE" in e["nicht"]:
                    continue
                liste[datei.name] = {"id": datei.name, "name": e["name"], "an": not e["versteckt"], "herkunft": herkunft,
                                     "fest": herkunft == "System" and any(t in datei.name.lower() for t in FEST)}
        # Plasma öffnet beim Anmelden die Programme der letzten Sitzung wieder – das ist kein Autostart-Eintrag, wirkt aber so
        liste[SITZUNG] = {"id": SITZUNG, "name": "Programme der letzten Sitzung wieder öffnen", "herkunft": "Eigene", "fest": False,
                          "an": self.run("kreadconfig6", "--file", "ksmserverrc", "--group", "General", "--key", "loginMode",
                                         "--default", "restorePreviousLogout").strip() != "emptySession"}
        return {"eintraege": sorted(liste.values(), key=lambda e: (e["herkunft"], e["name"].lower()))}

    def autostart_setzen(self, was: str, wert, ziel: str):
        if was != "an" or ziel not in [e["id"] for e in self.autostart()["eintraege"] if not e["fest"]]:
            raise Fehler("Diesen Eintrag gibt es nicht oder er gehört fest zum System.")
        if ziel == SITZUNG:
            self.run("kwriteconfig6", "--file", "ksmserverrc", "--group", "General", "--key", "loginMode",
                     "restorePreviousLogout" if wert else "emptySession")
            return
        eigen, system = self._autostart_orte()
        datei = eigen / ziel
        eigen.mkdir(parents=True, exist_ok=True)
        quelle = datei if datei.exists() else system / ziel
        zeilen = [z for z in quelle.read_text(encoding="utf-8", errors="replace").split("\n")
                  if not z.startswith("Hidden=")]
        if not wert:
            zeilen.insert(zeilen.index("[Desktop Entry]") + 1, "Hidden=true")
        datei.write_text("\n".join(zeilen).rstrip("\n") + "\n", encoding="utf-8")

    # ---- Standardprogramme
    def _programme(self) -> dict:
        funde = {}
        for ordner in (self.wurzel / "usr/share/applications", self.wurzel / "var/lib/flatpak/exports/share/applications",
                       self.heim / ".local/share/applications"):
            for datei in ordner.glob("*.desktop"):
                e = desktop_eintrag(datei)
                if e and e["typ"] == "Application" and not e["versteckt"] and e["mime"]:
                    funde[datei.name] = e
        return funde

    def _name(self, datei: str) -> str:
        for ordner in (self.heim / ".local/share/applications", self.wurzel / "usr/share/applications"):
            e = desktop_eintrag(ordner / datei)
            if e:
                return e["name"]
        return datei.removesuffix(".desktop")

    def programme(self) -> dict:
        alle = self._programme()
        liste = []
        for schluessel, (titel, typen) in ARTEN.items():
            passend = sorted(([name, e["name"]] for name, e in alle.items()
                              if typen[0] in e["mime"] and not e["ohne_menue"]), key=lambda x: x[1].lower())
            jetzt = self.run("xdg-mime", "query", "default", typen[0], gut=(0, 1, 2, 4)).strip()
            if jetzt and jetzt not in [p[0] for p in passend]:  # eingestellt, meldet den Typ aber nicht selbst an
                passend.insert(0, [jetzt, alle[jetzt]["name"] if jetzt in alle else self._name(jetzt)])
            liste.append({"id": schluessel, "name": titel, "jetzt": jetzt, "wahl": passend})
        return {"arten": liste}

    def programme_setzen(self, was: str, wert, ziel: str):
        art = next((a for a in self.programme()["arten"] if a["id"] == ziel), None)
        if was != "programm" or art is None or wert not in [w[0] for w in art["wahl"]]:
            raise Fehler("Dieses Programm wird nicht angeboten.")
        self.run("xdg-mime", "default", wert, *ARTEN[ziel][1])
