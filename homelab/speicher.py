"""Speicher & Sicherung: Platten, Dateisysteme, Docker-Platzbedarf und Alter der letzten Sicherungen – nur lesend."""
import json
import os
import re
import time
from pathlib import Path

AUSGESCHLOSSEN = ("loop", "rom", "zram", "ram")
SICHERUNG_TIMER = re.compile(r"backup|sicher|restic|borg|snapper|timeshift|rsync|duplicati|kopia", re.I)


def groesse_text(n: int) -> str:
    for einheit, schritt in (("TB", 1000**4), ("GB", 1000**3), ("MB", 1000**2)):
        if n >= schritt:
            return f"{n / schritt:.1f} {einheit}".replace(".", ",")
    return f"{n} B"


def platten(text: str) -> list[dict]:
    """`lsblk -J -b -o NAME,SIZE,TYPE,FSTYPE,LABEL,MODEL,TRAN,ROTA,MOUNTPOINTS` → Platten mit ihren Partitionen."""
    liste = []
    for d in json.loads(text).get("blockdevices", []):
        if d.get("type") != "disk" or d["name"].startswith(AUSGESCHLOSSEN):
            continue
        tran = d.get("tran") or ""
        art = "USB" if tran == "usb" else "NVMe" if d["name"].startswith("nvme") or tran == "nvme" else \
            "HDD" if d.get("rota") in (True, "1", 1) else "SSD"

        def teil(c):
            punkte = [m for m in (c.get("mountpoints") or []) if m]
            return {"name": c["name"], "groesse": int(c.get("size") or 0), "dateisystem": c.get("fstype") or "",
                    "label": c.get("label") or "", "eingehaengt": punkte}
        liste.append({"name": d["name"], "modell": (d.get("model") or "").strip(), "groesse": int(d.get("size") or 0),
                      "art": art, "teile": [teil(c) for c in d.get("children") or []] or [teil(d)]})
    return liste


def dateisysteme(text: str) -> list[dict]:
    """`df -B1 --output=source,fstype,size,used,avail,target` → je Gerät ein Eintrag (kürzester Einhängepfad)."""
    je_geraet: dict[str, dict] = {}
    for z in text.split("\n")[1:]:
        f = z.split(None, 5)
        if len(f) < 6 or not f[0].startswith("/dev/"):
            continue
        d = {"geraet": f[0], "typ": f[1], "groesse": int(f[2]), "belegt": int(f[3]), "frei": int(f[4]), "pfad": f[5]}
        if f[0] not in je_geraet or len(d["pfad"]) < len(je_geraet[f[0]]["pfad"]):
            je_geraet[f[0]] = d
    for d in je_geraet.values():
        d["prozent"] = round(100 * d["belegt"] / d["groesse"], 1) if d["groesse"] else 0
    return sorted(je_geraet.values(), key=lambda d: d["pfad"])


def docker(text: str) -> list[dict]:
    """`docker system df --format '{{json .}}'` → Images, Container, Volumes, Build-Cache."""
    zeilen = []
    for z in text.strip().split("\n"):
        if z.strip():
            j = json.loads(z)
            zeilen.append({"typ": j.get("Type", ""), "anzahl": j.get("TotalCount", ""), "aktiv": j.get("Active", ""),
                           "groesse": j.get("Size", ""), "freigebbar": j.get("Reclaimable", "")})
    return zeilen


def neuester_stand(ordner: Path, tiefe: int = 2, grenze: int = 20000) -> tuple[float, int]:
    """(jüngste Änderung, geprüfte Einträge) in einem Ordner, begrenzt, damit riesige Bäume nicht bremsen."""
    neu, n = 0.0, 0
    wurzel_tiefe = len(ordner.parts)
    for stamm, unter, dateien in os.walk(ordner):
        if len(Path(stamm).parts) - wurzel_tiefe >= tiefe:
            unter[:] = []
        for name in dateien + unter:
            n += 1
            try:
                neu = max(neu, os.lstat(os.path.join(stamm, name)).st_mtime)
            except OSError:
                pass
            if n >= grenze:
                return neu, n
    return neu, n


def sicherungen(ordner: list[str], jetzt=time.time) -> list[dict]:
    erg = []
    for p in ordner:
        pfad = Path(p).expanduser()
        if not pfad.is_dir():
            erg.append({"pfad": str(pfad), "vorhanden": False})
            continue
        neu, n = neuester_stand(pfad)
        erg.append({"pfad": str(pfad), "vorhanden": True, "eintraege": n, "letzte": neu or None,
                    "alter_tage": round((jetzt() - neu) / 86400, 1) if neu else None})
    return erg


def timer(text: str) -> list[dict]:
    """`systemctl list-timers --all --no-legend` → nur Zeitpläne, die nach Sicherung aussehen."""
    gefunden = []
    for z in text.split("\n"):
        m = re.search(r"(\S+\.timer)\s+(\S+\.service)\s*$", z.strip())
        if m and SICHERUNG_TIMER.search(m.group(1)):
            gefunden.append({"name": m.group(1), "dienst": m.group(2), "zeile": re.sub(r"\s+", " ", z.strip())[:140]})
    return gefunden


def stand(run, ordner: list[str], jetzt=time.time) -> dict:
    """Alles zusammen; was fehlt (Docker aus, kein lsblk), landet als Hinweis statt als Fehler."""
    erg: dict = {"platten": [], "dateisysteme": [], "docker": None, "sicherungen": [], "zeitplaene": [], "hinweise": []}

    def versuch(schluessel, fn, *befehl, zeit=15, name=None):
        try:
            erg[schluessel] = fn(run(*befehl, zeit=zeit))
        except Exception as e:  # noqa: BLE001 – eine fehlende Quelle darf die Seite nie verhindern
            if name:
                erg["hinweise"].append(f"{name}: {str(e).splitlines()[0][:140] if str(e) else 'nicht verfügbar'}")
    versuch("platten", platten, "lsblk", "-J", "-b", "-o", "NAME,SIZE,TYPE,FSTYPE,LABEL,MODEL,TRAN,ROTA,MOUNTPOINTS", name="Platten")
    versuch("dateisysteme", dateisysteme, "df", "-B1", "--output=source,fstype,size,used,avail,target",
            "-x", "tmpfs", "-x", "devtmpfs", "-x", "squashfs", "-x", "overlay", "-x", "efivarfs", name="Dateisysteme")
    versuch("docker", docker, "docker", "system", "df", "--format", "{{json .}}", name=None)
    versuch("zeitplaene", timer, "systemctl", "list-timers", "--all", "--no-legend", "--no-pager", name=None)
    if erg["docker"] is None:
        erg["hinweise"].append("Docker läuft nicht oder ist nicht installiert: Platzbedarf von Images und Volumes entfällt.")
    pfade = ordner or [str(Path.home() / "Dev" / "umzug")]
    erg["sicherungen"] = sicherungen(pfade, jetzt)
    if not ordner:
        erg["hinweise"].append("Noch keine Sicherungsordner gewählt – gezeigt wird ~/Dev/umzug. Unter Einstellungen eigene Ordner eintragen.")
    return erg
