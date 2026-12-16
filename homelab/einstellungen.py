"""Einstellungen von HomeLab: eine kleine JSON-Datei im Benutzerordner, jeder Wert wird beim Schreiben geprüft."""
import json
import os
from pathlib import Path

DATEI = Path.home() / ".config" / "visual-death-homelab" / "einstellungen.json"
LIBVIRT = ("qemu:///system", "qemu:///session")
DESIGN = ("dunkel", "hell")
STANDARD = {"takt": 3, "geraete": True, "libvirt": "qemu:///system", "design": "dunkel", "sicherungsordner": []}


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
    raise KeyError(schluessel)


def lesen(datei: Path | None = None) -> dict:
    werte = {**STANDARD, "sicherungsordner": []}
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
