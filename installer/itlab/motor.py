#!/usr/bin/env python3
"""Installationsmotor (läuft als root). Einstellungen kommen als JSON über die Standardeingabe,
Fortschritt geht als Zeilen „@ <Prozent> <Text>“ zurück. Alles andere landet nur im Protokoll."""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from itlab import cachyos, katalog, uebernahme  # noqa: E402

ZIEL = Path("/mnt/itlab")
PROTOKOLL = Path("/var/log/itlab-install.log")
OVERLAY = Path("/usr/share/itlab/overlay-dateien")  # Liste der Dateien, die vom Live-System ins Ziel wandern
MIN_BYTES = 20 * 1024**3


class Abbruch(Exception):
    pass


def pruefen(e: dict) -> dict:
    """Eingaben streng prüfen, bevor irgendetwas angefasst wird."""
    e["modus"] = e.get("modus") or "frisch"
    if e["modus"] not in ("frisch", "uebernahme", "umbau", "reparatur"):
        raise Abbruch("Unbekannte Betriebsart.")
    if e["modus"] != "frisch":
        uebernahme_pruefen(e)
    if e["modus"] in ("umbau", "reparatur"):
        return alles_dabei(e)
    muster = {"platte": r"/dev/(sd[a-z]+|vd[a-z]+|nvme\d+n\d+|mmcblk\d+)", "benutzer": r"[a-z_][a-z0-9_-]{0,30}",
              "rechner": r"[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?", "sprache": r"[a-z]{2}_[A-Z]{2}",
              "tastatur": r"[a-z]{2}", "zeitzone": r"[A-Za-z_+-]+(/[A-Za-z0-9_+-]+){0,2}"}
    for feld, m in muster.items():
        if not re.fullmatch(m, str(e.get(feld, ""))):
            raise Abbruch(f"Ungültige Angabe: {feld}")
    if e["benutzer"] in ("root", "bin", "daemon", "greeter", "nobody"):
        raise Abbruch("Dieser Benutzername ist vom System belegt.")
    name = str(e.get("name", ""))
    if any(z in name for z in ":,\n\r") or len(name) > 80:
        raise Abbruch("Der Name darf keine Doppelpunkte oder Kommas enthalten.")
    kennwort = str(e.get("kennwort", ""))
    if len(kennwort) < 1 or "\n" in kennwort or "\r" in kennwort:  # bewusst keine Mindestlänge: Peter entscheidet über sein Kennwort
        raise Abbruch("Bitte ein Kennwort eingeben.")
    return alles_dabei(e)


def alles_dabei(e: dict) -> dict:
    """Es gibt keine Auswahl mehr: HomeNet-Unterbau und alle Visual-Death-Programme gehören dazu."""
    e["bereiche"], e["programme"] = list(katalog.BEREICHE), list(katalog.FEST)
    return e


PART = r"/dev/(sd[a-z]+\d+|vd[a-z]+\d+|nvme\d+n\d+p\d+|mmcblk\d+p\d+)"
EINHEIT = r"[A-Za-z0-9@:_.\\-]+\.(service|socket|timer)"
PAKET = r"[a-z0-9@._+-]+"
SICH = Path("/run/itlab/sicherung")
QUELLE = Path("/run/itlab/quellen/quelle")
KEINE_DIENSTE = {"sddm.service", "gdm.service", "lightdm.service", "plasmalogin.service", "greetd.service", "cosmic-greeter.service",
                 "NetworkManager-wait-online.service", "systemd-networkd.service", "wpa_supplicant.service", "iwd.service"}


def sicherer_pfad(p) -> bool:
    return isinstance(p, str) and p != "" and not p.startswith("/") and ".." not in Path(p).parts and "\n" not in p and "\0" not in p


def uebernahme_pruefen(e: dict):
    """Die Übernahmeangaben kommen aus der Oberfläche; trotzdem jede Angabe einzeln prüfen (Pfade nie aus dem Ordner heraus)."""
    q, u = e.get("quelle") or {}, e.get("uebernahme") or {}
    if not re.fullmatch(PART, str(q.get("pfad", ""))):
        raise Abbruch("Ungültige Angabe: Quellpartition")
    if q.get("fs") not in ("ext4", "ext3", "btrfs", "xfs", "f2fs"):
        raise Abbruch("Dieses Dateisystem kann nicht übernommen werden.")
    if q.get("subvol", "") not in uebernahme.BTRFS_WURZELN:
        raise Abbruch("Ungültige Angabe: Teilvolumen")
    if not re.fullmatch(r"[a-z_][a-z0-9_-]{0,30}", str(q.get("benutzer", "x"))):
        raise Abbruch("Ungültige Angabe: Benutzer des alten Systems")
    if not all(re.fullmatch(PAKET, str(x)) for x in u.get("pakete", [])):
        raise Abbruch("Ungültige Paketliste.")
    if not all(re.fullmatch(EINHEIT, str(x)) for x in u.get("dienste", [])):
        raise Abbruch("Ungültige Dienstliste.")
    for gruppe in ("daten", "docker", "vms"):
        if not all(sicherer_pfad(x) for x in u.get(gruppe, [])):
            raise Abbruch(f"Ungültige Angabe: {gruppe}")
    if u.get("sicherung") and not re.fullmatch(PART, str(u["sicherung"])):
        raise Abbruch("Ungültige Angabe: Sicherungsort")
    if e["modus"] == "uebernahme" and not re.fullmatch(r"/dev/(sd[a-z]+|vd[a-z]+|nvme\d+n\d+|mmcblk\d+)", str(e.get("platte", ""))):
        raise Abbruch("Ungültige Angabe: Platte")
    if e["modus"] in ("umbau", "reparatur") and q.get("fs") not in ("btrfs",) and not u.get("ohne_schnappschuss"):
        raise Abbruch("Ohne btrfs gibt es keinen Schnappschuss. Bitte bestätigen, dass eine Sicherung vorhanden ist.")


def platte_von(partition: str) -> str:
    return re.sub(r"p?\d+$", "", partition) if not re.search(r"nvme\d+n\d+$", partition) else partition


def paketlisten(e: dict, wurzel: Path) -> list[dict]:
    """Welche Dateien (relativ zu welcher Basis) übernommen werden und wohin sie im neuen System kommen."""
    u, q = e["uebernahme"], e["quelle"]
    heim = None
    basis = wurzel.parent if q.get("subvol") else wurzel
    for b in uebernahme.benutzer(wurzel, basis):
        if b["name"] == q["benutzer"]:
            heim = Path(b["heim"])
    pakete = []
    if heim and u.get("daten"):
        pakete.append({"id": "heim", "basis": heim, "pfade": u["daten"], "ziel": f"/home/{e['benutzer']}", "besitzer": e["benutzer"]})
    if u.get("docker"):
        pakete.append({"id": "docker", "basis": wurzel / "var/lib/docker/volumes", "pfade": u["docker"], "ziel": "/var/lib/docker/volumes"})
    if u.get("vms"):
        pakete.append({"id": "vms", "basis": wurzel / "etc/libvirt/qemu", "pfade": u["vms"], "ziel": "/etc/libvirt/qemu"})
    if u.get("wlan"):
        pakete.append({"id": "wlan", "basis": wurzel / "etc/NetworkManager/system-connections", "pfade": ["."],
                       "ziel": "/etc/NetworkManager/system-connections"})
    return pakete


def archiv_schreiben(paket: dict, ziel: Path, melden_zeile=None):
    """Ein Datenpaket als tar (Rechte bleiben erhalten, auch wenn das Ziel exFAT ist) und danach vollständig zurücklesen."""
    liste = ziel.with_suffix(".liste")
    liste.write_text("\n".join(paket["pfade"]) + "\n")
    lauf("tar", "--xattrs", "--exclude=.cache", "--exclude=.local/share/Trash", "--ignore-failed-read", "-C", paket["basis"],
         "-I", "zstd -T0 -3", "-cf", ziel, "-T", liste, "--warning=no-file-changed")
    r = subprocess.run(["tar", "-I", "zstd", "-tf", str(ziel)], capture_output=True, text=True)
    if r.returncode:
        raise Abbruch("Die Sicherung lässt sich nicht fehlerfrei zurücklesen. Es wurde nichts gelöscht.")


def sicherung_vorbereiten(e: dict, pakete: list[dict]) -> Path | None:
    """Liegt das alte System auf der Zielplatte, wird vorher gesichert und kontrolliert, sonst nicht gelöscht."""
    u, q = e["uebernahme"], e["quelle"]
    gleiche_platte = platte_von(q["pfad"]) == e["platte"]
    if not gleiche_platte:
        return None
    if not u.get("sicherung"):
        raise Abbruch("Das alte System liegt auf der Zielplatte. Bitte einen Sicherungsort wählen.")
    if platte_von(u["sicherung"]) == e["platte"]:
        raise Abbruch("Der Sicherungsort darf nicht auf der Zielplatte liegen.")
    melden(3, "Sicherungsort wird eingehängt")
    SICH.mkdir(parents=True, exist_ok=True)
    if not any(SICH.iterdir()):
        lauf("mount", u["sicherung"], SICH)
    ordner = SICH / f"Lab-Uebernahme-{time.strftime('%Y-%m-%d_%H%M')}"
    ordner.mkdir(exist_ok=True)
    gesamt = 0
    for pk in pakete:
        for p in pk["pfade"]:
            gesamt += uebernahme.groesse(pk["basis"] / p, 600)
    if gesamt > shutil.disk_usage(SICH).free * 0.9:
        raise Abbruch(f"Zu wenig Platz auf dem Sicherungsort: gebraucht etwa {gesamt / 1e9:.1f} GB, frei {shutil.disk_usage(SICH).free / 1e9:.1f} GB.")
    for i, pk in enumerate(pakete):
        melden(3, f"Sicherung wird geschrieben und kontrolliert ({i + 1} von {len(pakete)}): {pk['id']}")
        archiv_schreiben(pk, ordner / f"{pk['id']}.tar.zst")
    (ordner / "ZUERST-LESEN.txt").write_text("Gesichert von Visual Death OS vor der Installation. Entpacken: tar -I zstd -xpf NAME.tar.zst\n")
    os.sync()
    return ordner


def daten_einspielen(e: dict, pakete: list[dict], sicherung: Path | None):
    """Pakete aus der Sicherung oder direkt vom (lesend eingehängten) alten System in das neue System legen."""
    for i, pk in enumerate(pakete):
        melden(94, f"Daten aus dem alten System werden übernommen ({pk['id']})")
        ziel = ZIEL / pk["ziel"].lstrip("/")
        ziel.mkdir(parents=True, exist_ok=True)
        if sicherung:
            lauf("tar", "-I", "zstd", "-xpf", sicherung / f"{pk['id']}.tar.zst", "-C", ziel, "--no-same-owner", "--xattrs")
        else:
            liste = Path("/run/itlab") / f"{pk['id']}.liste"
            liste.write_text("\n".join(pk["pfade"]) + "\n")
            lauf("sh", "-c", f'tar --xattrs --exclude=.cache --exclude=.local/share/Trash --ignore-failed-read -C "$1" -cf - -T "$3" | '
                             f'tar --xattrs -xpf - -C "$2" --no-same-owner', "x", pk["basis"], ziel, liste)
        if pk.get("besitzer"):
            chroot("chown", "-R", f"{pk['besitzer']}:{pk['besitzer']}", pk["ziel"])
        elif pk["id"] == "wlan":
            chroot("chown", "-R", "root:root", pk["ziel"])
            chroot("chmod", "-R", "u=rwX,go=", pk["ziel"])
        elif pk["id"] == "vms":
            chroot("chown", "-R", "root:root", pk["ziel"])
    # Dienste des alten Systems, soweit es sie im neuen System gibt
    einheiten = []
    for d in e["uebernahme"].get("dienste", []):
        if d in KEINE_DIENSTE:
            continue
        if any((ZIEL / w / d).exists() for w in ("usr/lib/systemd/system", "etc/systemd/system")):
            einheiten.append(d)
    if einheiten:
        r = subprocess.run(["arch-chroot", str(ZIEL), "systemctl", "enable", *einheiten], capture_output=True, text=True)
        log(f"Dienste übernommen: {einheiten} → {r.returncode} {r.stderr.strip()[:200]}")


def vorhandene_pakete(namen: list[str]) -> list[str]:
    """Nur Pakete, die es in den Arch-Quellen gibt (ein fehlendes Paket würde pacstrap sonst komplett abbrechen)."""
    if not namen:
        return []
    subprocess.run(["pacman", "--config", "/usr/share/itlab/pacman.conf", "-Sy", "--noconfirm"], capture_output=True)
    r = subprocess.run(["pacman", "--config", "/usr/share/itlab/pacman.conf", "-Slq"], capture_output=True, text=True)
    da = set(r.stdout.split())
    fehlt = [n for n in namen if n not in da]
    if fehlt:
        log(f"Nicht in den Paketquellen, übersprungen: {fehlt}")
    return [n for n in namen if n in da]


UMBAU_NICHT = {"linux", "linux-firmware", "limine", "efibootmgr", "mkinitcpio", "plymouth", "base", "amd-ucode", "intel-ucode",
               "gptfdisk", "dosfstools", "btrfs-progs", "sudo"}
UMBAU_ORDNER = ("usr/share/", "usr/local/", "etc/xdg/", "etc/vdlab-release", "etc/systemd/system/itlab-", "etc/systemd/system/auto-update")
ANMELDUNGEN = ("sddm.service", "gdm.service", "lightdm.service", "plasmalogin.service", "lxdm.service", "ly.service")


def markieren(status: str):
    """Hält fest, wie weit die Installation gekommen ist; „fertig“ steht erst ganz am Ende (der Installer erkennt daran Abbrüche)."""
    ordner = ZIEL / "var/lib/itlab"
    ordner.mkdir(parents=True, exist_ok=True)
    (ordner / "installation.json").write_text(json.dumps({"status": status, "version": "0.1", "datum": time.strftime("%Y-%m-%d %H:%M")}))


MODULARE_VIRT = ["virtqemud.socket", "virtnetworkd.socket", "virtstoraged.socket", "virtnodedevd.socket", "virtlogd.socket"]


def gruppen_fuer(bereiche) -> list[str]:
    g = []
    if {"heimlab", "entwicklung"} & set(bereiche):
        g.append("docker")
    if "heimlab" in bereiche:
        g.append("libvirt")
    return g


def dienste_fuer(bereiche) -> list[str]:
    d = []
    if {"heimlab", "entwicklung"} & set(bereiche):
        d.append("docker.socket")
    if "heimlab" in bereiche:
        d += MODULARE_VIRT  # aktuelles libvirt arbeitet modular (virtqemud & Co.), nicht mehr mit libvirtd
    if "office" in bereiche:
        d.append("cups.socket")
    return d


def programm_ordner(k: str) -> str:
    return katalog.FEST[k][2]


def automatik_einschalten():
    """Automatische Updates (Arch-Pakete über SysUpdate, Lab-Programme über itlab-aktualisieren) von Anfang an einschalten."""
    try:
        chroot("/usr/local/bin/itlab-aktualisieren", "--automatik")
    except Abbruch as f:
        log(f"Automatische Updates ließen sich nicht einschalten ({f}); später: sudo itlab-aktualisieren")


def paru_einrichten():
    """AUR-Helfer paru (für SysUpdate). Ein Fehler, etwa wenn das AUR nicht erreichbar ist, bricht nichts ab."""
    try:
        melden(96, "paru (AUR) wird eingerichtet")
        chroot("timeout", "900", "/usr/local/bin/itlab-paru-einrichten")
    except Abbruch as f:
        log(f"paru wurde nicht eingerichtet ({f}); später: sudo itlab-paru-einrichten")


def reparieren(e: dict):
    """Holt die Schritte nach, die bei einer abgebrochenen Installation fehlen: Pakete, Startdateien samt Hook, eigene Programme.
    Daten, Benutzer und Einstellungen bleiben unberührt; bei btrfs gibt es vorher einen Schnappschuss."""
    q = e["quelle"]
    altes_system_oeffnen(e)
    namen = list(dict.fromkeys(katalog.pakete(e["bereiche"]) + grafiktreiber()))
    if cachyos.kern(ZIEL) == "linux-cachyos":  # sonst käme beim Reparieren der Arch-Kernel dazu
        namen = cachyos.pakete(namen)
    melden(10, f"Pakete werden geprüft und ergänzt ({len(namen)})")
    for versuch in range(1, 9):
        try:
            lauf("arch-chroot", ZIEL, "pacman", "-Sy", "--needed", "--noconfirm", *namen)
            break
        except Abbruch:
            if versuch == 8:
                raise
            melden(10, f"Verbindung hakte, neuer Versuch {versuch + 1} von 8")
            time.sleep(5)
    platte = platte_von(q["pfad"])
    fehlt = [d for d in ("boot/limine/limine.conf", "boot/EFI/BOOT/BOOTX64.EFI", "etc/pacman.d/hooks/95-limine.hook") if not (ZIEL / d).exists()]
    if fehlt and q["pfad"] == teil(platte, 3):
        melden(60, "Startdateien werden nachgeholt")
        bootloader(platte)
    elif fehlt:
        log(f"Startdateien fehlen ({fehlt}), aber das Plattenlayout ist ein anderes; Limine wurde nicht angefasst.")
    benutzer = e.get("benutzer") or q.get("benutzer", "")
    melden(70, "Dienste und Gruppen werden eingerichtet")
    dienste = dienste_fuer(e["bereiche"])
    if dienste:
        lauf("arch-chroot", ZIEL, "systemctl", "enable", *dienste)
    if benutzer:
        for g in gruppen_fuer(e["bereiche"]):
            try:
                lauf("arch-chroot", ZIEL, "usermod", "-aG", g, benutzer)
            except Abbruch:
                log(f"Gruppe {g} konnte {benutzer} nicht hinzugefügt werden")
    offen = []
    for k in e.get("programme", []):
        if not (ZIEL / "home" / benutzer / "Programme" / programm_ordner(k)).exists():
            offen.append(k)
    nicht = eigene_programme({**e, "programme": offen, "benutzer": benutzer}) if offen and benutzer else []
    paru_einrichten()
    automatik_einschalten()
    markieren("fertig")
    shutil.copy(PROTOKOLL, ZIEL / "var/log/itlab-install.log")
    melden(99, "Wird abgeschlossen")
    aushaengen()
    melden(100, "Fertig" + (f" – nicht eingerichtet: {', '.join(nicht)}" if nicht else ""))


def altes_system_oeffnen(e: dict) -> str:
    """Hängt das vorhandene System schreibbar ein; bei btrfs vorher ein Schnappschuss, der den alten Stand festhält."""
    q = e["quelle"]
    ZIEL.mkdir(parents=True, exist_ok=True)
    datum = time.strftime("%Y%m%d-%H%M")
    sub = q.get("subvol", "")
    if q["fs"] == "btrfs":
        melden(3, "Schnappschuss des alten Systems")
        oben = Path("/run/itlab/oben")
        oben.mkdir(parents=True, exist_ok=True)
        lauf("mount", "-o", "subvolid=5", q["pfad"], oben)
        try:
            if sub and (oben / sub).is_dir():
                lauf("btrfs", "subvolume", "snapshot", "-r", oben / sub, oben / f"{sub}_vor_visual-death-lab_{datum}")
            elif not sub:
                raise Abbruch("Das System liegt direkt im Hauptvolumen; dafür gibt es keinen Schnappschuss. Bitte vorher sichern.")
            if (oben / "@home").is_dir():
                lauf("btrfs", "subvolume", "snapshot", "-r", oben / "@home", oben / f"@home_vor_visual-death-lab_{datum}")
        finally:
            lauf("umount", oben)
        opt = f"noatime,subvol={sub}" if sub else "noatime"
        lauf("mount", "-o", opt, q["pfad"], ZIEL)
    else:
        lauf("mount", q["pfad"], ZIEL)
    melden(8, "Alte Einhängepunkte werden geöffnet")
    subprocess.run(["arch-chroot", str(ZIEL), "mount", "-a"], capture_output=True)
    return datum


def umbauen(e: dict):
    """Lab-Oberfläche und Programme auf ein vorhandenes Arch-System legen: Kernel, Startprogramm, Benutzer und Daten
    bleiben unberührt. Vorher gibt es bei btrfs einen Schnappschuss, der das alte System unverändert festhält."""
    q, u = e["quelle"], e["uebernahme"]
    datum = altes_system_oeffnen(e)
    conf = (ZIEL / "etc/pacman.conf").read_text(errors="replace")
    namen = katalog.pakete(e["bereiche"]) + vorhandene_pakete(u.get("pakete", [])) + grafiktreiber()
    namen = [n for n in dict.fromkeys(namen) if n not in UMBAU_NICHT and (not n.startswith("lib32-") or "[multilib]" in conf)]
    if "[multilib]" not in conf and "gaming" in e["bereiche"]:
        log("Hinweis: Das alte System hat kein [multilib]; Spielepakete mit lib32 entfallen.")
    melden(10, f"Pakete werden installiert ({len(namen)}); Kernel und Startprogramm bleiben, wie sie sind")
    fertig = threading.Event()
    stand = {"n": 0}

    def zeile(z):
        if re.match(r"(?:\(\s*\d+/\d+\) )?installing ", z):
            stand["n"] += 1
            melden(min(80, 30 + stand["n"] // 4), "Wird installiert: " + z.split("installing ", 1)[1].strip(". \n"))
    for versuch in range(1, 9):
        try:
            lauf("arch-chroot", ZIEL, "pacman", "-Sy", "--needed", "--noconfirm", *namen, zeile=zeile)
            break
        except Abbruch:
            if versuch == 8:
                raise
            melden(10, f"Verbindung hakte, neuer Versuch {versuch + 1} von 8")
            time.sleep(5)
    fertig.set()
    melden(82, "Lab-Dateien werden aufgelegt")
    for z in OVERLAY.read_text().splitlines():
        if z.startswith(UMBAU_ORDNER):
            quelle, ziel = Path("/") / z, ZIEL / z
            ziel.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(quelle, ziel, follow_symlinks=False)
    # vorhandene Benutzer bekommen das Anmeldebild-Aussehen, eigene Einstellungen bleiben
    for b in uebernahme.benutzer(ZIEL):
        heim = Path(b["heim"])
        skel = ZIEL / "etc/skel/.config/cosmic"
        if skel.is_dir() and not (heim / ".config/cosmic").exists():
            shutil.copytree(skel, heim / ".config/cosmic")
            lauf("chown", "-R", f"{b['name']}:{b['name']}", heim / ".config/cosmic")
    melden(90, "Anmeldebild wird umgestellt")
    for dm in ANMELDUNGEN:
        subprocess.run(["arch-chroot", str(ZIEL), "systemctl", "disable", dm], capture_output=True)
    (ZIEL / "etc/systemd/system/display-manager.service").unlink(missing_ok=True)
    anmeldung_einrichten()
    chroot("systemctl", "enable", "greetd", "NetworkManager", "bluetooth", *dienste_fuer(e["bereiche"]))
    benutzer = q.get("benutzer", "")
    if benutzer:
        for g in gruppen_fuer(e["bereiche"]):
            try:
                lauf("arch-chroot", ZIEL, "usermod", "-aG", g, benutzer)
            except Abbruch:
                log(f"Gruppe {g} konnte {benutzer} nicht hinzugefügt werden")
        offen = [k for k in e.get("programme", [])
                 if not (ZIEL / "home" / benutzer / "Programme" / programm_ordner(k)).exists()]
        if offen:
            melden(93, "Eigene Programme werden eingerichtet")
            nicht = eigene_programme({**e, "programme": offen, "benutzer": benutzer})
            if nicht:
                log(f"Nicht eingerichtet: {', '.join(nicht)}")
    paru_einrichten()
    automatik_einschalten()
    schreiben("/etc/vdlab-umbau.txt", f"Umbau am {datum}. Schnappschüsse: *_vor_visual-death-lab_{datum} (btrfs).\n"
                                      "Rückweg: Schnappschuss als Teilvolumen zurückbenennen, Anmeldebild mit systemctl enable <altes> wählen.\n")
    markieren("umbau")
    shutil.copy(PROTOKOLL, ZIEL / "var/log/itlab-install.log")
    melden(99, "Wird abgeschlossen")
    aushaengen()
    melden(100, "Fertig")


def quelle_lesen(e: dict) -> Path:
    """Das alte System lesend einhängen und die Wurzel finden (btrfs: Teilvolumen)."""
    q = e["quelle"]
    melden(1, "Altes System wird gelesen")
    basis = uebernahme.einhaengen(q["pfad"], "quelle", q["fs"])
    if not basis:
        raise Abbruch("Das alte System lässt sich nicht lesend öffnen.")
    w = uebernahme.wurzel_finden(basis)
    if not w:
        raise Abbruch("Im alten System wurde keine Wurzel gefunden.")
    return w[0]


def teil(platte: str, nr: int) -> str:
    return f"{platte}{'p' if platte[-1].isdigit() else ''}{nr}"


def melden(prozent: int, text: str):
    print(f"@ {prozent} {text}", flush=True)
    log(f"=== {prozent}% {text}")


def log(text: str):
    with PROTOKOLL.open("a", encoding="utf-8") as f:
        f.write(text + "\n")


def lauf(*befehl, eingabe: str | None = None, zeile=None):
    log("$ " + " ".join(map(str, befehl)))
    p = subprocess.Popen(list(map(str, befehl)), stdin=subprocess.PIPE if eingabe is not None else subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
                         env={**os.environ, "LC_ALL": "C.UTF-8", "LANGUAGE": ""})  # Ausgaben werden gelesen: immer Englisch
    if eingabe is not None:
        p.stdin.write(eingabe)
        p.stdin.close()
    for z in p.stdout:
        log(z.rstrip())
        if zeile:
            zeile(z)
    if p.wait() != 0:
        raise Abbruch(f"Schritt fehlgeschlagen: {Path(str(befehl[0])).name} (Code {p.returncode})")


def chroot(*befehl, **mehr):
    lauf("arch-chroot", ZIEL, *befehl, **mehr)


def schreiben(pfad: str, text: str, rechte: int = 0o644):
    p = ZIEL / pfad.lstrip("/")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    p.chmod(rechte)


def platte_pruefen(platte: str):
    r = subprocess.run(["lsblk", "-J", "-b", "-o", "PATH,SIZE,TYPE,RO,MOUNTPOINTS", platte], capture_output=True, text=True)
    if r.returncode:
        raise Abbruch("Die Festplatte wurde nicht gefunden.")
    d = json.loads(r.stdout)["blockdevices"][0]
    if d["type"] != "disk" or d["ro"]:
        raise Abbruch("Das ist keine beschreibbare Festplatte.")
    if int(d["size"]) < MIN_BYTES:
        raise Abbruch("Die Festplatte ist zu klein (mindestens 20 GB).")

    def belegt(x):
        return any(x.get("mountpoints") or []) or any(belegt(k) for k in x.get("children", []))

    if belegt(d):
        raise Abbruch("Von dieser Festplatte läuft das Live-System, oder sie ist eingehängt.")


def partitionieren(platte: str):
    melden(2, "Festplatte wird vorbereitet")
    lauf("wipefs", "-af", platte)
    lauf("sgdisk", "--zap-all", platte)
    lauf("sgdisk", "-n1:0:+1M", "-t1:ef02", "-n2:0:+2G", "-t2:ef00", "-c2:ITLABBOOT",
         "-n3:0:0", "-t3:8300", "-c3:itlab", platte)
    lauf("partprobe", platte)
    lauf("udevadm", "settle")
    # Reste alter Dateisysteme an dieser Stelle lassen Limine die BIOS-Installation verweigern („contains a recognised filesystem“)
    lauf("dd", "if=/dev/zero", f"of={teil(platte, 1)}", "bs=1M", "count=1", "conv=fsync")
    melden(4, "Dateisysteme werden angelegt")
    lauf("mkfs.fat", "-F32", "-n", "ITLABBOOT", teil(platte, 2))
    lauf("mkfs.btrfs", "-f", "-L", "itlab", teil(platte, 3))
    ZIEL.mkdir(parents=True, exist_ok=True)
    lauf("mount", teil(platte, 3), ZIEL)
    for sub in ("@", "@home", "@log", "@pkg"):
        lauf("btrfs", "subvolume", "create", ZIEL / sub)
    lauf("umount", ZIEL)
    opt = "noatime,compress=zstd:3,subvol="
    lauf("mount", "-o", opt + "@", teil(platte, 3), ZIEL)
    for sub, wo in (("@home", "home"), ("@log", "var/log"), ("@pkg", "var/cache/pacman/pkg")):
        (ZIEL / wo).mkdir(parents=True, exist_ok=True)
        lauf("mount", "-o", opt + sub, teil(platte, 3), ZIEL / wo)
    (ZIEL / "boot").mkdir(exist_ok=True)
    lauf("mount", "-o", "umask=0077", teil(platte, 2), ZIEL / "boot")


def aushaengen():
    """pacman -K lässt im Ziel einen gpg-agent zurück, der das Aushängen blockiert."""
    lauf("sync")
    subprocess.run(["gpgconf", "--homedir", str(ZIEL / "etc/pacman.d/gnupg"), "--kill", "all"], capture_output=True)
    try:
        lauf("umount", "-R", ZIEL)
    except Abbruch:  # alles ist geschrieben: notfalls nur lösen, der Rest erledigt sich beim Neustart
        lauf("umount", "-R", "-l", ZIEL)
        lauf("sync")


def grafiktreiber() -> list[str]:
    r = subprocess.run(["lspci", "-mm"], capture_output=True, text=True)
    nvidia = any("NVIDIA" in z and ("VGA" in z or "3D" in z) for z in r.stdout.splitlines())
    return ["nvidia-open", "nvidia-utils"] if nvidia else []


def paketquellen(pakete: list[str]) -> tuple[str, list[str]]:
    """Mit CachyOS-Schlüsseln auf der ISO wird CachyOS installiert, sonst Arch."""
    arch = "/usr/share/itlab/pacman.conf"
    if not cachyos.vorhanden():
        return arch, pakete
    ziel = Path("/run/itlab/pacman.conf")
    ziel.parent.mkdir(parents=True, exist_ok=True)
    v3 = cachyos.v3_moeglich()
    ziel.write_text(cachyos.konfiguration(Path(arch).read_text(), v3))
    log("CachyOS wird installiert" + (" (mit v3-Paketen)" if v3 else ""))
    return str(ziel), cachyos.pakete(pakete)


def installieren_pakete(pakete: list[str]):
    conf, pakete = paketquellen(pakete)
    melden(6, "Pakete werden geladen")
    stand = {"gesamt": 0, "fertig": 0, "zuletzt": 6, "download": 0.0}
    fertig = threading.Event()

    def download_verfolgen():
        """pacman meldet ohne Terminal keinen Downloadstand – deshalb wächst der Balken mit dem Paketzwischenspeicher."""
        while not fertig.wait(3):
            if not stand["download"] or stand["fertig"]:
                continue
            groesse = 0
            for p in (ZIEL / "var/cache/pacman/pkg").rglob("*"):
                try:
                    groesse += p.stat().st_size if p.is_file() else 0
                except OSError:  # pacman benennt Teildateien währenddessen um
                    pass
            mib = groesse / 1024**2
            prozent = 8 + int(22 * min(1, mib / stand["download"]))
            if prozent > stand["zuletzt"]:
                stand["zuletzt"] = prozent
                melden(prozent, f"Pakete werden heruntergeladen: {mib:.0f} von {stand['download']:.0f} MB")

    def zeile(z):
        m = re.match(r"Packages \((\d+)\)", z)
        if m:
            stand["gesamt"] = int(m.group(1))
            melden(8, f"{stand['gesamt']} Pakete werden heruntergeladen (das dauert)")
        m = re.match(r"Total Download Size:\s+([\d.]+) MiB", z)
        if m:
            stand["download"] = float(m.group(1)) + stand.get("schon", 0.0)  # nach einem neuen Versuch: Rest + schon Geladenes
        m = re.match(r"(?:\(\s*\d+/\d+\) )?installing (\S+?)(?:\.\.\.)?\s*$", z)
        if m and stand["gesamt"]:
            stand["fertig"] += 1
            prozent = 30 + int(50 * min(1, stand["fertig"] / stand["gesamt"]))
            if prozent > stand["zuletzt"]:
                stand["zuletzt"] = prozent
                melden(prozent, f"Wird installiert: {m.group(1)}")

    threading.Thread(target=download_verfolgen, daemon=True).start()
    try:
        # Ein hängender Mirror (\"Operation too slow\") bricht pacman komplett ab. Fertige Pakete bleiben im
        # Zwischenspeicher (@pkg), deshalb genügt ein neuer Versuch, bis alles da ist.
        versuche = 8
        for nr in range(1, versuche + 1):
            try:
                stand["schon"] = sum(f.stat().st_size for f in (ZIEL / "var/cache/pacman/pkg").glob("*") if f.is_file()) / 1024**2
                stand["download"] = 0.0
                lauf("pacstrap", "-C", conf, "-K", ZIEL, *pakete, zeile=zeile)
                break
            except Abbruch:
                if nr == versuche:
                    raise
                log(f"pacstrap fehlgeschlagen, neuer Versuch {nr + 1}/{versuche}")
                melden(max(stand["zuletzt"], 8), f"Verbindung hakte, neuer Versuch {nr + 1} von {versuche} (fertige Pakete bleiben erhalten)")
                stand["fertig"] = 0
                time.sleep(5)
    finally:
        fertig.set()
    shutil.copy(conf, ZIEL / "etc/pacman.conf")


def einrichten(e: dict):
    melden(82, "System wird eingestellt")
    r = subprocess.run(["genfstab", "-U", str(ZIEL)], capture_output=True, text=True, check=True)
    with (ZIEL / "etc/fstab").open("a") as f:
        f.write(r.stdout)
    # Dateien von IT Lab (Look, SysUpdate, HomeNet) aus dem Live-System übernehmen
    for z in OVERLAY.read_text().splitlines():
        quelle = Path("/") / z
        ziel = ZIEL / z
        ziel.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(quelle, ziel, follow_symlinks=False)
    schreiben("/etc/hostname", e["rechner"] + "\n")
    schreiben("/etc/hosts", f"127.0.0.1 localhost\n::1 localhost\n127.0.1.1 {e['rechner']}\n")
    sprachen = dict.fromkeys([e["sprache"], "en_US", "de_DE"])
    schreiben("/etc/locale.gen", "".join(f"{s}.UTF-8 UTF-8\n" for s in sprachen))
    schreiben("/etc/locale.conf", f"LANG={e['sprache']}.UTF-8\n")
    taste = e["tastatur"]
    konsole = {"de": "de-latin1", "ch": "de_CH-latin1", "gb": "uk"}.get(taste, taste)
    schreiben("/etc/vconsole.conf", f"KEYMAP={konsole}\nXKBLAYOUT={taste}\n")
    schreiben("/etc/xdg/kxkbrc", f"[Layout]\nLayoutList={taste}\nUse=true\n")
    schreiben("/etc/X11/xorg.conf.d/00-keyboard.conf",
              f'Section "InputClass"\n  Identifier "tastatur"\n  MatchIsKeyboard "on"\n  Option "XkbLayout" "{taste}"\nEndSection\n')
    zone = Path("/usr/share/zoneinfo") / e["zeitzone"]
    if not zone.is_file():
        raise Abbruch("Unbekannte Zeitzone.")
    chroot("ln", "-sf", zone, "/etc/localtime")
    chroot("locale-gen")

    # WLAN-Verbindungen aus dem Live-System mitnehmen (sonst hat das neue System kein Netz, bis man es neu einrichtet)
    quelle_nm = Path("/etc/NetworkManager/system-connections")
    if quelle_nm.is_dir():
        ziel_nm = ZIEL / "etc/NetworkManager/system-connections"
        ziel_nm.mkdir(parents=True, exist_ok=True)
        anzahl = 0
        for f in quelle_nm.glob("*.nmconnection"):
            shutil.copy2(f, ziel_nm / f.name)
            (ziel_nm / f.name).chmod(0o600)
            anzahl += 1
        log(f"{anzahl} Netzwerkverbindung(en) aus dem Live-System übernommen")

    melden(85, "Benutzer wird angelegt")
    gruppen = ["wheel"] + gruppen_fuer(e["bereiche"])
    chroot("useradd", "-m", "-G", ",".join(gruppen), "-c", e.get("name", ""), "-s", "/bin/bash", e["benutzer"])
    chroot("chpasswd", eingabe=f"{e['benutzer']}:{e['kennwort']}\n")
    chroot("passwd", "-l", "root")
    schreiben("/etc/sudoers.d/10-wheel", "%wheel ALL=(ALL:ALL) ALL\n", 0o440)

    anmeldung_einrichten()
    chroot("systemctl", "enable", "NetworkManager", "bluetooth", "greetd", "systemd-timesyncd", "fstrim.timer", *dienste_fuer(e["bereiche"]))
    chroot("/usr/local/bin/itlab-name")


ANMELDUNG = """[terminal]
vt = 1

[default_session]
command = "/usr/local/bin/itlab-anmeldung"
user = "greeter"
"""


def anmeldung_einrichten():
    """Unser Anmeldebildschirm; der COSMIC-Greeter bleibt installiert (Wechsel: systemctl enable -f cosmic-greeter)."""
    schreiben("/etc/greetd/config.toml", ANMELDUNG)


def starteintraege(basis: str, kern: str, mit_fallback: bool) -> str:
    notfall = f"initramfs-{kern}-fallback.img" if mit_fallback else f"initramfs-{kern}.img"
    return f"""timeout: 3
interface_branding: Visual Death OS
interface_branding_color: 3

/Visual Death OS
    protocol: linux
    path: boot():/vmlinuz-{kern}
    cmdline: {basis} quiet splash loglevel=3 rd.udev.log_level=3
    module_path: boot():/initramfs-{kern}.img

/Visual Death OS (Notfall, mit Meldungen)
    protocol: linux
    path: boot():/vmlinuz-{kern}
    cmdline: {basis}
    module_path: boot():/{notfall}
"""


def bootloader(platte: str):
    melden(88, "Startdateien werden gebaut")
    schreiben("/etc/mkinitcpio.conf.d/itlab.conf",
              "HOOKS=(base udev plymouth autodetect microcode modconf kms keyboard keymap consolefont block filesystems fsck)\n")
    chroot("plymouth-set-default-theme", "itlab")
    chroot("mkinitcpio", "-P")
    melden(91, "Limine wird eingerichtet")
    uuid = subprocess.run(["blkid", "-s", "UUID", "-o", "value", teil(platte, 3)],
                          capture_output=True, text=True, check=True).stdout.strip()
    basis = f"root=UUID={uuid} rootflags=subvol=@ rw"
    schreiben("/boot/limine/limine.conf", starteintraege(basis, cachyos.kern(ZIEL),
                                                        (ZIEL / f"boot/initramfs-{cachyos.kern(ZIEL)}-fallback.img").exists()))
    (ZIEL / "boot/EFI/BOOT").mkdir(parents=True, exist_ok=True)
    shutil.copy(ZIEL / "usr/share/limine/BOOTX64.EFI", ZIEL / "boot/EFI/BOOT/BOOTX64.EFI")
    shutil.copy(ZIEL / "usr/share/limine/limine-bios.sys", ZIEL / "boot/limine/limine-bios.sys")
    try:
        chroot("limine", "bios-install", platte)
    except Abbruch:
        # Der BIOS-Teil wird nur für Rechner ohne UEFI gebraucht. Auf UEFI-Rechnern (z. B. NVMe-Laptops) darf er scheitern.
        if not Path("/sys/firmware/efi").is_dir():
            raise
        log("limine bios-install ist fehlgeschlagen; UEFI-Start über EFI/BOOT/BOOTX64.EFI bleibt möglich.")
    schreiben("/etc/pacman.d/hooks/95-limine.hook", f"""[Trigger]
Operation = Upgrade
Type = Package
Target = limine

[Action]
Description = Limine neu auf die Festplatte schreiben
When = PostTransaction
Exec = /bin/sh -c 'cp /usr/share/limine/BOOTX64.EFI /boot/EFI/BOOT/ && cp /usr/share/limine/limine-bios.sys /boot/limine/'
""")


class _KeineWeiterleitung(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):
        return None


def neuester_tag(repo: str) -> str:
    """Neueste Version über github.com/<repo>/releases/latest (Weiterleitung auf …/tag/vX) – ohne die GitHub-API, die ohne
    Anmeldung nur 60 Anfragen pro Stunde und Netzadresse erlaubt (bei mehreren Installationen hinter einer Adresse zu wenig)."""
    anfrage = urllib.request.Request(f"https://github.com/{repo}/releases/latest", method="HEAD", headers={"User-Agent": "itlab-installer"})
    try:
        urllib.request.build_opener(_KeineWeiterleitung).open(anfrage, timeout=30)
    except urllib.error.HTTPError as f:
        ziel = f.headers.get("Location", "") if f.code in (301, 302, 303, 307, 308) else ""
        if "/tag/" in ziel:
            return ziel.rsplit("/tag/", 1)[1]
    raise Abbruch(f"keine veröffentlichte Version für {repo} gefunden")


def eigene_programme(e: dict) -> list[str]:
    """Eigene Programme in den Benutzerordner (dort aktualisieren sie sich selbst). Fehler brechen nichts ab."""
    fehlt = []
    als = ["runuser", "-u", e["benutzer"], "--", "env", f"HOME=/home/{e['benutzer']}"]
    for i, kuerzel in enumerate(e["programme"]):
        name, repo, ordner = katalog.FEST[kuerzel]
        if kuerzel == "haushalt" and not (ZIEL / "usr/share/itlab/programme/haushalt").is_dir():
            continue  # privat: liegt nur eigenen Abbildern bei
        melden(min(95, 93 + i // 3), f"{name} wird eingerichtet")
        try:
            if kuerzel == "dbstudio":  # fertiges Paket aus dem Release, mit Prüfsumme
                chroot("timeout", "1200", *als, "/usr/local/bin/itlab-dbstudio-einrichten")
            elif kuerzel in ("vds", "fm"):  # Git-Klon, damit es sich selbst aktualisieren kann
                tag = neuester_tag(repo)
                if not re.fullmatch(r"v?[0-9][0-9A-Za-z.\-]*", tag):
                    raise Abbruch("unerwartete Versionsbezeichnung")
                ziel = f"/home/{e['benutzer']}/Programme/{ordner}"
                chroot("timeout", "600", *als, "git", "clone", "--depth", "1", "--branch", tag, f"https://github.com/{repo}.git", ziel)
                chroot("timeout", "900", *als, f"{ziel}/install.sh")
                if kuerzel == "fm":  # fm ersetzt Dolphin als Standard für Ordner; Dolphin bleibt als „klassisch“ erhalten
                    chroot(*als, "xdg-mime", "default", "fm.desktop", "inode/directory")
            elif kuerzel in ("vdnet", "phone", "firewall"):
                tag = neuester_tag(repo)
                if not re.fullmatch(r"v?[0-9][0-9A-Za-z.\-]*", tag):
                    raise Abbruch("unerwartete Versionsbezeichnung")
                ziel = f"/home/{e['benutzer']}/Programme/{ordner}"
                chroot("timeout", "600", *als, "git", "clone", "--depth", "1", "--branch", tag, f"https://github.com/{repo}.git", ziel)
                if kuerzel == "firewall":  # Root-Teil; scharf schaltet erst der Knopf im Programm
                    chroot("timeout", "900", "env", f"SUDO_USER={e['benutzer']}", "sh", f"{ziel}/install.sh")
                else:
                    chroot("timeout", "900", *als, "sh", f"{ziel}/scripts/installieren.sh")
            else:
                chroot("timeout", "900", *als, "/usr/local/bin/itlab-programm-einrichten", kuerzel)
        except Exception as f:  # noqa: BLE001 – ein fehlendes Programm darf die Installation nicht kippen
            log(f"{name}: {f}")
            fehlt.append(name)
    return fehlt


def paketquelle_einrichten() -> list[str]:
    """Eigene Paketquelle fest eintragen und die Programme daraus holen. Ein Fehler bricht die Installation nicht ab."""
    try:
        melden(95, "Visual-Death-Paketquelle wird eingetragen")
        chroot("/usr/local/bin/itlab-paketquelle-einrichten")
        chroot("timeout", "900", "pacman", "-Sy", "--noconfirm", "--needed", *katalog.PAKETQUELLE)
        chroot("systemctl", "enable", "vd-zeit.timer")
    except Exception as f:  # noqa: BLE001
        log(f"Paketquelle: {f}")
        return ["Visual Death Zeit, Handoff und Seite (Paketquelle)"]
    return []


def installieren(e: dict):
    if e["modus"] == "umbau":
        return umbauen(e)
    if e["modus"] == "reparatur":
        return reparieren(e)
    platte_pruefen(e["platte"])
    wurzel, pakete, sicherung, extra = None, [], None, []
    if e["modus"] == "uebernahme":
        wurzel = quelle_lesen(e)
        pakete = paketlisten(e, wurzel)
        sicherung = sicherung_vorbereiten(e, pakete)
        if sicherung is not None:  # altes System liegt auf der Zielplatte: loslassen, es wird gleich gelöscht
            uebernahme.aushaengen()
        extra = vorhandene_pakete(e["uebernahme"].get("pakete", []))
    partitionieren(e["platte"])
    installieren_pakete(list(dict.fromkeys(katalog.pakete(e["bereiche"]) + grafiktreiber() + extra)))
    markieren("laeuft")
    einrichten(e)
    bootloader(e["platte"])
    if e["modus"] == "uebernahme":
        daten_einspielen(e, pakete, sicherung)
    fehlt = eigene_programme(e) + paketquelle_einrichten()
    paru_einrichten()
    automatik_einschalten()
    markieren("fertig")
    shutil.copy(PROTOKOLL, ZIEL / "var/log/itlab-install.log")
    melden(99, "Wird abgeschlossen")
    aushaengen()
    uebernahme.aushaengen()
    if SICH.is_dir():
        subprocess.run(["umount", "-l", str(SICH)], capture_output=True)
    melden(100, "Fertig" + (f" – nicht eingerichtet: {', '.join(fehlt)}" if fehlt else ""))


def main():
    try:
        if os.geteuid() != 0:
            raise Abbruch("Der Installationsmotor braucht Administratorrechte.")
        PROTOKOLL.write_text("Visual Death OS Installation\n")
        PROTOKOLL.chmod(0o644)
        installieren(pruefen(json.loads(sys.stdin.read())))
    except Exception as f:  # noqa: BLE001
        log(f"FEHLER: {f!r}")
        subprocess.run(["umount", "-R", str(ZIEL)], capture_output=True)
        uebernahme.aushaengen()
        if SICH.is_dir():
            subprocess.run(["umount", "-l", str(SICH)], capture_output=True)
        print(f"! {f}", flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
