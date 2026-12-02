"""Windows-Umzug ohne Fenster: Windows finden, Daten geprüft sichern, im neuen System zurücklegen.

Windows wird nur lesend eingebunden (udisks, „ro“). Verknüpfungen werden nie verfolgt, vorhandene Dateien nie überschrieben."""
import configparser
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

MANIFEST = "umzug.json"
ORDNER = {  # Kennung: (Anzeige, Pfad im Windows-Profil, vorausgewählt)
    "dokumente": ("Dokumente", "Documents", True), "bilder": ("Bilder", "Pictures", True),
    "musik": ("Musik", "Music", True), "videos": ("Videos", "Videos", True),
    "desktop": ("Desktop", "Desktop", True), "downloads": ("Downloads", "Downloads", False),
    "onedrive": ("OneDrive (nur was auf der Platte liegt)", "OneDrive", True),
    "firefox": ("Firefox: Profil mit Lesezeichen und Passwörtern", "AppData/Roaming/Mozilla/Firefox", True),
    "thunderbird": ("Thunderbird: Profil mit Mails und Konten", "AppData/Roaming/Thunderbird", True),
    "chrome": ("Chrome-Lesezeichen", "AppData/Local/Google/Chrome/User Data/Default/Bookmarks", True),
    "edge": ("Edge-Lesezeichen", "AppData/Local/Microsoft/Edge/User Data/Default/Bookmarks", True),
    "schriften": ("Eigene Schriften", "AppData/Local/Microsoft/Windows/Fonts", True),
    "hintergrund": ("Hintergrundbild", "AppData/Roaming/Microsoft/Windows/Themes/TranscodedWallpaper", True),
}
SYSTEMORDNER = {"windows", "program files", "program files (x86)", "programdata", "users", "perflogs", "recovery",
                "$recycle.bin", "system volume information", "$windows.~bt", "$windows.~ws", "windows.old", "intel", "amd",
                "nvidia", "msocache", "documents and settings", "boot", "efi", "onedrivetemp", "$winreagent"}
MUELL = {"desktop.ini", "thumbs.db", "ehthumbs.db", "ntuser.dat"}


class Fehler(Exception):
    pass


# ---- Windows finden
def laufwerke(run=subprocess.run) -> list[dict]:
    r = run(["lsblk", "-J", "-b", "-o", "PATH,FSTYPE,SIZE,LABEL,MOUNTPOINTS,PKNAME"], capture_output=True, text=True)
    liste = []

    def gehe(e):
        art = (e.get("fstype") or "").lower()
        if art in ("ntfs", "bitlocker"):
            liste.append({"pfad": e["path"], "art": art, "groesse": int(e.get("size") or 0), "name": e.get("label") or "",
                          "platte": e.get("pkname") or "", "ort": next((m for m in e.get("mountpoints") or [] if m), "")})
        for k in e.get("children") or []:
            gehe(k)

    for e in json.loads(r.stdout or "{}").get("blockdevices", []):
        gehe(e)
    return liste


def einbinden(geraet: str, run=subprocess.run) -> Path:
    """Nur lesend, über udisks. Der direkte Aufruf nutzt den grafischen Rechte-Dialog; udisksctl bräuchte ein Terminal.
    Ist die Partition schon eingehängt, wird sie nicht angefasst (siehe Fenster)."""
    name = Path(geraet).name
    if not re.fullmatch(r"[a-z]+[a-z0-9]*", name):
        raise Fehler("Unerwarteter Gerätename.")
    r = run(["busctl", "--system", "--allow-interactive-authorization=yes", "--timeout=120", "call", "org.freedesktop.UDisks2",
             f"/org/freedesktop/UDisks2/block_devices/{name}", "org.freedesktop.UDisks2.Filesystem", "Mount", "a{sv}",
             "1", "options", "s", "ro"], capture_output=True, text=True)
    m = re.match(r's "(.+)"\s*$', r.stdout.strip())
    if r.returncode or not m:
        raise Fehler("Die Windows-Partition lässt sich nicht öffnen. Windows bitte richtig herunterfahren "
                     f"(Schnellstart aus). Meldung: {(r.stderr or r.stdout).strip()[:200]}")
    return Path(m.group(1))


def benutzer(wurzel: Path) -> list[Path]:
    basis = wurzel / "Users"
    if not basis.is_dir():
        return []
    fremd = {"public", "default", "default user", "all users", "defaultapppool", "wdagutilityaccount"}
    return sorted(p for p in basis.iterdir() if p.is_dir() and not p.is_symlink() and p.name.lower() not in fremd)


def warnungen(wurzel: Path) -> list[str]:
    w = []
    if (wurzel / "hiberfil.sys").is_file():
        w.append("Windows nutzt Ruhezustand oder Schnellstart. Einmal mit gedrückter Umschalttaste herunterfahren, "
                 "sonst können die neuesten Dateien fehlen.")
    return w


def dateien(pfad: Path):
    """Alle Dateien unter pfad, ohne Verknüpfungen (Windows-Junctions führen sonst im Kreis oder nach draußen)."""
    if pfad.is_symlink():
        return
    if pfad.is_file():
        yield pfad
        return
    for ordner, unter, namen in os.walk(pfad, followlinks=False, onerror=lambda e: None):
        unter[:] = [u for u in unter if not Path(ordner, u).is_symlink()]
        for n in namen:
            p = Path(ordner, n)
            if n.lower() not in MUELL and not p.is_symlink() and p.is_file():
                yield p


def groesse(pfad: Path) -> tuple[int, int]:
    anzahl = summe = 0
    for p in dateien(pfad):
        try:
            summe += p.stat().st_size
            anzahl += 1
        except OSError:
            pass
    return anzahl, summe


def angebot(wurzel: Path, profil: Path) -> list[dict]:
    """Was gibt es zu holen? Feste Ordner des Benutzers und eigene Ordner direkt auf dem Laufwerk."""
    liste = []
    for kennung, (titel, teil, an) in ORDNER.items():
        p = profil / teil
        if p.exists() and not p.is_symlink():
            n, b = groesse(p)
            if n:
                liste.append({"kennung": kennung, "titel": titel, "pfad": p, "dateien": n, "bytes": b, "an": an})
    for p in sorted(wurzel.iterdir()):
        if p.is_dir() and not p.is_symlink() and p.name.lower() not in SYSTEMORDNER and not p.name.startswith("$"):
            n, b = groesse(p)
            if n:
                liste.append({"kennung": f"frei:{p.name}", "titel": f"Eigener Ordner auf dem Laufwerk: {p.name}", "pfad": p,
                              "dateien": n, "bytes": b, "an": False})
    return liste


# ---- Sichern
def kopieren(quelle: Path, ziel: Path) -> str:
    """Kopiert, schreibt auf die Platte und liest zur Kontrolle zurück. Gibt die Prüfsumme zurück."""
    ziel.parent.mkdir(parents=True, exist_ok=True)
    teil = ziel.with_name(ziel.name + ".teil")
    summe = hashlib.sha256()
    with quelle.open("rb") as q, teil.open("wb") as z:
        while block := q.read(1 << 20):
            summe.update(block)
            z.write(block)
        z.flush()
        os.fsync(z.fileno())
        os.posix_fadvise(z.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)  # Kontrolle soll von der Platte lesen
    if pruefsumme(teil) != summe.hexdigest():
        teil.unlink(missing_ok=True)
        raise Fehler("Kontrolle fehlgeschlagen")
    try:
        shutil.copystat(quelle, teil)
    except OSError:  # FAT/exFAT kennen nicht alle Angaben
        pass
    teil.replace(ziel)
    return summe.hexdigest()


def pruefsumme(p: Path) -> str:
    s = hashlib.sha256()
    with p.open("rb") as f:
        while block := f.read(1 << 20):
            s.update(block)
    return s.hexdigest()


GROESSEN = (16, 32, 64, 128, 256, 512, 1000, 2000, 4000, 8000)


def medium(gesamt: int) -> str:
    """Welche übliche Stick- oder Plattengröße reicht (mit etwas Luft)?"""
    for g in GROESSEN:
        if gesamt <= g * 1e9 * 0.9:
            return f"{g} GB" if g < 1000 else f"{g // 1000} TB"
    return "mehr als 8 TB"


def dateisystem(pfad: Path, mounts: str | None = None) -> str:
    text = Path("/proc/mounts").read_text() if mounts is None else mounts
    bester, art = "", ""
    for z in text.split("\n"):
        f = z.split()
        if len(f) > 2:
            ort = f[1].replace("\\040", " ")
            if (str(pfad) == ort or str(pfad).startswith(ort.rstrip("/") + "/")) and len(ort) > len(bester):
                bester, art = ort, f[2]
    return art


def zu_gross_fuer_fat(auswahl: list[dict]) -> list[str]:
    return [p.name for a in auswahl for p in dateien(a["pfad"]) if p.stat().st_size >= 4 * 1024**3 - 1]


def finden(orte: list[Path]) -> list[Path]:
    """Vollständige Umzugs-Sicherungen direkt auf den angegebenen Laufwerken, neueste zuerst."""
    gefunden = []
    for ort in orte:
        try:
            for p in ort.glob("Lab-Umzug-*"):
                if (p / MANIFEST).is_file() and not p.is_symlink():
                    gefunden.append(p)
        except OSError:
            pass
    return sorted(gefunden, key=lambda p: p.name, reverse=True)


def wechsellaufwerke(run=subprocess.run) -> list[Path]:
    """USB-Laufwerke einbinden (nur lesend) und alle eingehängten Orte unter /run/media liefern."""
    r = run(["lsblk", "-J", "-o", "PATH,FSTYPE,MOUNTPOINTS,RM,TRAN"], capture_output=True, text=True)
    orte = []

    def gehe(e, usb):
        usb = usb or e.get("tran") == "usb" or e.get("rm") is True
        eingehaengt = [m for m in e.get("mountpoints") or [] if m]
        orte.extend(Path(m) for m in eingehaengt if m.startswith("/run/media/"))
        if usb and e.get("fstype") and not eingehaengt and not e.get("children"):
            try:
                orte.append(einbinden(e["path"], run))
            except Fehler:
                pass
        for kind in e.get("children") or []:
            gehe(kind, usb)

    for e in json.loads(r.stdout or "{}").get("blockdevices", []):
        gehe(e, False)
    return orte


def sichern(auswahl: list[dict], ziel: Path, melden=lambda *_: None, name: str = "") -> tuple[Path, list[str]]:
    gesamt = sum(a["bytes"] for a in auswahl)
    for a in auswahl:
        if ziel.resolve().is_relative_to(a["pfad"].resolve()):
            raise Fehler("Das Ziel liegt in einem der Ordner, die gesichert werden sollen.")
    frei = shutil.disk_usage(ziel).free
    if gesamt > frei * 0.98:
        raise Fehler(f"Zu wenig Platz: gebraucht {gesamt / 1e9:.1f} GB, frei {frei / 1e9:.1f} GB.")
    if dateisystem(ziel) in ("vfat", "msdos"):
        gross = zu_gross_fuer_fat(auswahl)
        if gross:
            raise Fehler(f"Das Ziel ist mit FAT32 formatiert und nimmt keine Dateien ab 4 GB ({len(gross)} Stück, z. B. "
                         f"{gross[0]}). Bitte einen Datenträger mit exFAT nehmen oder diese Ordner abwählen.")
    paket = ziel / f"Lab-Umzug-{name or time.strftime('%Y-%m-%d_%H%M')}"
    paket.mkdir(exist_ok=True)
    eintraege, fehler, fertig = [], [], 0
    for a in auswahl:
        wurzel = a["pfad"]
        ordner = re.sub(r'[^\w .()-]', "_", a["kennung"].replace(":", " "))
        for p in dateien(wurzel):
            rel = p.name if wurzel.is_file() else p.relative_to(wurzel).as_posix()
            try:
                laenge = p.stat().st_size
                z = paket / ordner / rel
                if z.is_file() and z.stat().st_size == laenge and pruefsumme(z) == pruefsumme(p):
                    summe = pruefsumme(z)  # beim zweiten Anlauf schon da
                else:
                    summe = kopieren(p, z)
                eintraege.append({"art": a["kennung"], "pfad": f"{ordner}/{rel}", "teil": rel, "bytes": laenge, "sha256": summe})
                fertig += laenge
            except (OSError, Fehler) as e:
                fehler.append(f"{a['kennung']}/{rel}: {getattr(e, 'strerror', None) or e}")
            melden(int(100 * fertig / max(1, gesamt)), rel)
    (paket / MANIFEST).write_text(json.dumps({"version": 1, "dateien": eintraege, "fehler": fehler}, ensure_ascii=False, indent=1),
                                  encoding="utf-8")
    os.sync()
    return paket, fehler


# ---- Zurücklegen
def xdg(name: str, ersatz: str) -> Path:
    try:
        r = subprocess.run(["xdg-user-dir", name], capture_output=True, text=True, timeout=5)
        p = Path(r.stdout.strip())
        if r.returncode == 0 and p.is_absolute() and p != Path.home():
            return p
    except (OSError, subprocess.TimeoutExpired):
        pass
    return Path.home() / ersatz


def ziele(heim: Path, ordner=xdg) -> dict[str, Path]:
    dok = ordner("DOCUMENTS", "Dokumente")
    return {"dokumente": dok, "bilder": ordner("PICTURES", "Bilder"), "musik": ordner("MUSIC", "Musik"),
            "videos": ordner("VIDEOS", "Videos"), "desktop": ordner("DESKTOP", "Schreibtisch") / "Von Windows",
            "downloads": ordner("DOWNLOAD", "Downloads"), "onedrive": dok / "OneDrive",
            "firefox": heim / ".mozilla/firefox/von-windows", "thunderbird": heim / ".thunderbird/von-windows",
            "chrome": dok / "Lesezeichen Chrome", "edge": dok / "Lesezeichen Edge",
            "schriften": heim / ".local/share/fonts/von-windows", "hintergrund": ordner("PICTURES", "Bilder") / "Windows-Hintergrund"}


def sicher(basis: Path, teil: str) -> Path:
    p = Path(teil)
    if p.is_absolute() or ".." in p.parts or not p.parts:
        raise Fehler(f"Unerlaubter Pfad in der Sicherung: {teil}")
    return basis / p


def freier_name(ziel: Path, summe: str) -> Path | None:
    """None, wenn genau diese Datei schon da ist; sonst ein Name, der nichts überschreibt."""
    nr, kandidat = 1, ziel
    while kandidat.exists() or kandidat.is_symlink():
        if kandidat.is_file() and pruefsumme(kandidat) == summe:
            return None
        zusatz = " (Windows)" if nr == 1 else f" (Windows {nr})"
        kandidat = ziel.with_name(f"{ziel.stem}{zusatz}{ziel.suffix}")
        nr += 1
    return kandidat


def profil_anmelden(basis: Path, kopie: Path) -> None:
    """Kopierte Windows-Profile bei Firefox/Thunderbird eintragen und zum Standard machen."""
    vorhandene = sorted(p for p in (kopie / "Profiles").glob("*") if (p / "prefs.js").is_file())
    if not vorhandene:
        return
    ziel = max(vorhandene, key=lambda p: (p / "prefs.js").stat().st_size)
    ini = configparser.ConfigParser(interpolation=None)
    ini.optionxform = str
    datei = basis / "profiles.ini"
    ini.read(datei, encoding="utf-8")
    for s in ini.sections():
        if s.startswith("Profile"):
            ini[s].pop("Default", None)
        if s.startswith("Install"):
            ini.remove_section(s)
    relativ = ziel.relative_to(basis).as_posix()
    abschnitt = next((s for s in ini.sections() if ini[s].get("Path") == relativ), None)
    if abschnitt is None:
        abschnitt = f"Profile{sum(s.startswith('Profile') for s in ini.sections())}"
        ini.add_section(abschnitt)
    ini[abschnitt].update({"Name": "Von Windows", "IsRelative": "1", "Path": relativ, "Default": "1"})
    if not ini.has_section("General"):
        ini["General"] = {"StartWithLastProfile": "1", "Version": "2"}
    basis.mkdir(parents=True, exist_ok=True)
    if datei.exists() and not datei.with_suffix(".ini.vorher").exists():
        shutil.copy2(datei, datei.with_suffix(".ini.vorher"))
    with datei.open("w", encoding="utf-8") as f:
        ini.write(f, space_around_delimiters=False)


def inhalt(paket: Path) -> dict:
    try:
        m = json.loads((paket / MANIFEST).read_text(encoding="utf-8"))
        assert m["version"] == 1 and isinstance(m["dateien"], list)
        return m
    except (OSError, ValueError, KeyError, AssertionError, TypeError) as e:
        raise Fehler("Hier liegt keine vollständige Umzugs-Sicherung (umzug.json fehlt oder ist beschädigt).") from e


def zuruecklegen(paket: Path, heim: Path = Path.home(), melden=lambda *_: None, ordner=xdg) -> list[str]:
    m, wohin, fehler = inhalt(paket), ziele(heim, ordner), []
    gesamt, fertig = sum(d["bytes"] for d in m["dateien"]), 0
    for d in m["dateien"]:
        try:
            art = d["art"]
            if art.startswith("frei:"):
                basis = sicher(heim / "Von Windows", art[5:])
            elif art in wohin:
                basis = wohin[art]
            else:
                raise Fehler(f"Unbekannte Art: {art}")
            quelle = sicher(paket, d["pfad"])
            if quelle.is_symlink() or pruefsumme(quelle) != d["sha256"]:
                raise Fehler("Datei in der Sicherung ist verändert oder beschädigt")
            teil = d["teil"]
            if art == "hintergrund":
                teil = "Hintergrund.jpg"
            elif art in ("chrome", "edge"):
                teil = "Bookmarks.json"
            ziel = freier_name(sicher(basis, teil), d["sha256"])
            if ziel:
                kopieren(quelle, ziel)
        except (OSError, Fehler, KeyError, TypeError) as e:
            fehler.append(f"{d.get('pfad', '?')}: {getattr(e, 'strerror', None) or e}")
        fertig += d.get("bytes", 0)
        melden(int(100 * fertig / max(1, gesamt)), str(d.get("teil", "")))
    for art in ("firefox", "thunderbird"):
        if any(d.get("art") == art for d in m["dateien"]):
            profil_anmelden(wohin[art].parent, wohin[art])
    return fehler
