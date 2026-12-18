"""Einstellungen von HomeNet: eine kleine JSON-Datei im Benutzerordner, jeder Wert wird beim Schreiben geprüft."""
import json
import math
import os
import re
from pathlib import Path

DATEI = Path.home() / ".config" / "visual-death-homelab" / "einstellungen.json"
LIBVIRT = ("qemu:///system", "qemu:///session")
DESIGN = ("dunkel", "hell")
ARTEN = ("Rechner", "Drucker", "TV", "VM", "Handy", "Gerät")
KENNUNG = re.compile(r"^[A-Za-z0-9_.:\-]{1,80}$")
STANDARD = {"takt": 3, "geraete": True, "suche": True, "libvirt": "qemu:///system", "design": "dunkel", "sicherungsordner": [],
            "positionen": {}, "geraeteinfo": {}, "dashboard_ssh": "", "dashboard_ct": 0}


def _pruefen(schluessel, wert):
    """Gibt den bereinigten Wert zurück oder wirft ValueError."""
    if schluessel == "takt":
        if isinstance(wert, bool) or not isinstance(wert, (int, float)) or not 1 <= wert <= 60:
            raise ValueError("Der Takt muss zwischen 1 und 60 Sekunden liegen.")
        return int(wert)
    if schluessel == "geraete":
        if not isinstance(wert, bool):
            raise ValueError("Geräteerkennung: nur an oder aus.")
        return wert
    if schluessel == "suche":
        if not isinstance(wert, bool):
            raise ValueError("Aktive Suche: nur an oder aus.")
        return wert
    if schluessel == "dashboard_ssh":
        if wert != "" and (not isinstance(wert, str) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.@-]{0,59}", wert)):
            raise ValueError("Dashboard: SSH-Name aus ~/.ssh/config (Buchstaben, Ziffern, . _ - @).")
        return wert
    if schluessel == "dashboard_ct":
        if isinstance(wert, bool) or not isinstance(wert, int) or (wert != 0 and not 100 <= wert <= 999999999):
            raise ValueError("Dashboard: Container-Nummer ab 100, 0 = aus.")
        return wert
    if schluessel == "libvirt":
        if wert not in LIBVIRT:
            raise ValueError("Die VM-Quelle ist System oder Benutzer-Sitzung.")
        return wert
    if schluessel == "design":
        if wert not in DESIGN:
            raise ValueError("Design: dunkel oder hell.")
        return wert
    if schluessel == "sicherungsordner":
        if not isinstance(wert, list) or len(wert) > 10:
            raise ValueError("Höchstens 10 Sicherungsordner.")
        ordner = []
        for p in wert:
            if not isinstance(p, str) or not p.startswith("/") or len(p) > 300 or "\x00" in p:
                raise ValueError("Sicherungsordner brauchen einen vollständigen Pfad (beginnt mit /).")
            if p not in ordner:
                ordner.append(p)
        return ordner
    if schluessel == "positionen":
        if not isinstance(wert, dict) or len(wert) > 300:
            raise ValueError("Positionen: höchstens 300 Karten.")
        pos = {}
        for k, v in wert.items():
            if not isinstance(k, str) or not KENNUNG.match(k):
                raise ValueError("Positionen: ungültige Kartenkennung.")
            if (not isinstance(v, (list, tuple)) or len(v) != 2 or any(isinstance(z, bool) or not isinstance(z, (int, float))
                                                                     or not math.isfinite(z) or abs(z) > 50000 for z in v)):
                raise ValueError("Positionen: zwei Zahlen je Karte (x, y).")
            pos[k] = [round(float(v[0]), 1), round(float(v[1]), 1)]
        return pos
    if schluessel == "geraeteinfo":
        if not isinstance(wert, dict) or len(wert) > 200:
            raise ValueError("Geräte-Einstellungen: höchstens 200 Karten.")
        info = {}
        for k, v in wert.items():
            if not isinstance(k, str) or not KENNUNG.match(k) or not isinstance(v, dict):
                raise ValueError("Geräte-Einstellungen: ungültige Kartenkennung.")
            o = {}
            if v.get("name"):
                n = v["name"]
                if not isinstance(n, str) or len(n.strip()) > 40 or any(ord(c) < 32 for c in n):
                    raise ValueError("Der Anzeigename darf höchstens 40 Zeichen haben.")
                o["name"] = n.strip()
            if v.get("art"):
                if v["art"] not in ARTEN:
                    raise ValueError("Art: " + ", ".join(ARTEN) + ".")
                o["art"] = v["art"]
            if "host" in v:
                h = v["host"]
                if h != "" and (not isinstance(h, str) or not KENNUNG.match(h) or h == k):
                    raise ValueError("„Läuft auf“ verweist auf eine ungültige Karte.")
                o["host"] = h
            if o:
                info[k] = o
        return info
    raise KeyError(schluessel)


def lesen(datei: Path | None = None) -> dict:
    werte = {**STANDARD, "sicherungsordner": [], "positionen": {}, "geraeteinfo": {}}
    try:
        roh = json.loads((datei or DATEI).read_text())
    except (OSError, ValueError):
        return werte
    if isinstance(roh, dict):
        for k in STANDARD:
            try:
                if k in roh:
                    werte[k] = _pruefen(k, roh[k])
            except ValueError:
                pass  # kaputter Wert in der Datei → Standard
    return werte


def libvirt_adresse(datei: Path | None = None) -> str:
    """Umgebungsvariable geht vor, dann die Einstellung."""
    return os.environ.get("HOMELAB_LIBVIRT") or lesen(datei)["libvirt"]


def schreiben(neu: dict, datei: Path | None = None) -> dict:
    """Nur bekannte Schlüssel, alles wird geprüft, bevor etwas geschrieben wird."""
    if not isinstance(neu, dict):
        raise ValueError("Einstellungen im falschen Format.")
    werte = lesen(datei)
    for k, v in neu.items():
        if k in STANDARD:
            werte[k] = _pruefen(k, v)
    ziel = datei or DATEI
    ziel.parent.mkdir(parents=True, exist_ok=True)
    tmp = ziel.with_suffix(".tmp")
    tmp.write_text(json.dumps(werte, indent=2, ensure_ascii=False))
    os.chmod(tmp, 0o600)
    tmp.replace(ziel)
    return werte
