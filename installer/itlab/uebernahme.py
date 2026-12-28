"""Vorhandene Systeme erkennen und Inventar lesen (Stufe 1 und 2 der Übernahme).

Alles hier arbeitet **nur lesend**: Partitionen werden mit „ro“ eingehängt, nichts wird verändert.
Läuft als root (Einhängen), deshalb gibt es eine Kommandozeile: ``uebernahme.py scan`` liefert JSON, ``uebernahme.py weg`` hängt alles aus.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

QUELLEN = Path("/run/itlab/quellen")
BTRFS_WURZELN = ("", "@", "@root", "root", "@rootfs", "@/", "ROOT")
ARCH_ABLEGER = {"arch", "cachyos", "endeavouros", "manjaro", "garuda", "artix", "arcolinux", "archcraft", "blendos", "rebornos"}
DEBIAN_ABLEGER = {"debian", "ubuntu", "linuxmint", "pop", "zorin", "elementary", "kali", "raspbian", "neon", "mx"}
FEDORA_ABLEGER = {"fedora", "rhel", "centos", "rocky", "almalinux", "nobara", "bazzite"}
DATEISYSTEME = {"ext4", "ext3", "btrfs", "xfs", "f2fs", "ntfs", "ntfs3"}


# ---- Betriebssystem lesen
def os_lesen(wurzel: Path) -> dict | None:
    for rel in ("etc/os-release", "usr/lib/os-release"):
        p = wurzel / rel
        if p.is_file():
            werte = {}
            for z in p.read_text(errors="replace").splitlines():
                if "=" in z and not z.startswith("#"):
                    k, v = z.split("=", 1)
                    werte[k.strip()] = v.strip().strip('"').strip("'")
            return werte or None
    return None


def familie(werte: dict) -> str:
    kennungen = {werte.get("ID", "").lower(), *werte.get("ID_LIKE", "").lower().split()}
    if kennungen & ARCH_ABLEGER:
        return "arch"
    if kennungen & DEBIAN_ABLEGER:
        return "debian"
    if kennungen & FEDORA_ABLEGER:
        return "fedora"
    return "sonst"


def wurzel_finden(basis: Path) -> tuple[Path, str] | None:
    """Das Wurzelverzeichnis eines Linux-Systems: direkt oder in einem btrfs-Teilvolumen (@, @root …)."""
    for sub in BTRFS_WURZELN:
        w = basis / sub if sub else basis
        if w.is_dir() and os_lesen(w):
            return w, sub
    return None


def ist_windows(basis: Path) -> bool:
    for n in os.listdir(basis) if basis.is_dir() else []:
        if n.lower() == "windows" and (basis / n / "System32").is_dir():
            return True
    return False


def windows_version(basis: Path) -> str:
    """Der genaue Name steht in der Registry; der Ordner reicht hier für „Windows“, die Version ist eine Schätzung nach Dateien."""
    for n in os.listdir(basis):
        if n.lower() == "windows":
            sys32 = basis / n / "System32"
            if (sys32 / "Windows.UI.Immersive.dll").exists() or (sys32 / "wincorlib.dll").exists():
                return "Windows 10/11"
            return "Windows"
    return "Windows"


# ---- Einhängen (nur lesend)
def einhaengen(pfad: str, name: str, fs: str) -> Path | None:
    ziel = QUELLEN / name
    ziel.mkdir(parents=True, exist_ok=True)
    if any(ziel.iterdir()):
        return ziel
    optionen = "ro"
    if fs in ("ext4", "ext3"):
        optionen += ",noload"
    elif fs == "xfs":
        optionen += ",norecovery"
    elif fs in ("ntfs", "ntfs3"):
        optionen += ",show_sys_files=no"
    art = ["-t", "ntfs3" if fs in ("ntfs", "ntfs3") else fs]
    r = subprocess.run(["mount", *art, "-o", optionen, pfad, str(ziel)], capture_output=True, text=True)
    if r.returncode and fs in ("ntfs", "ntfs3"):  # ntfs3 nicht da → ntfs-3g
        r = subprocess.run(["mount", "-t", "ntfs-3g", "-o", "ro", pfad, str(ziel)], capture_output=True, text=True)
    if r.returncode:
        try:
            ziel.rmdir()
        except OSError:
            pass
        return None
    return ziel


def aushaengen():
    if not QUELLEN.is_dir():
        return
    for d in sorted(QUELLEN.iterdir()):
        subprocess.run(["umount", "-l", str(d)], capture_output=True)
        try:
            d.rmdir()
        except OSError:
            pass


def partitionen() -> list[dict]:
    r = subprocess.run(["lsblk", "-J", "-b", "-o", "PATH,FSTYPE,SIZE,LABEL,MOUNTPOINTS,PKNAME,TYPE,PARTTYPENAME"],
                       capture_output=True, text=True)
    aus = []

    def gehe(e, platte=""):
        art = (e.get("fstype") or "").lower()
        if e.get("type") in ("part", "disk", "lvm", "crypt") and art:
            aus.append({"pfad": e["path"], "fs": art, "groesse": int(e.get("size") or 0), "label": e.get("label") or "",
                        "ort": next((m for m in e.get("mountpoints") or [] if m), ""),
                        "platte": "/dev/" + e["pkname"] if e.get("pkname") else (platte or e["path"])})
        for k in e.get("children") or []:
            gehe(k, platte or e["path"])

    try:
        for e in json.loads(r.stdout or "{}").get("blockdevices", []):
            gehe(e)
    except ValueError:
        pass
    return aus


# ---- Inventar
def pakete_arch(wurzel: Path) -> tuple[list[str], int]:
    """(ausdrücklich installierte Pakete, Anzahl insgesamt) aus der pacman-Datenbank des fremden Systems."""
    db = wurzel / "var/lib/pacman/local"
    ausdruecklich, gesamt = [], 0
    if not db.is_dir():
        return [], 0
    for d in db.iterdir():
        desc = d / "desc"
        if not desc.is_file():
            continue
        text = desc.read_text(errors="replace")
        m = re.search(r"%NAME%\n(\S+)", text)
        if not m:
            continue
        gesamt += 1
        grund = re.search(r"%REASON%\n(\d+)", text)
        if not grund or grund.group(1) == "0":
            ausdruecklich.append(m.group(1))
    return sorted(ausdruecklich), gesamt


def pakete_debian(wurzel: Path) -> tuple[list[str], int]:
    status = wurzel / "var/lib/dpkg/status"
    if not status.is_file():
        return [], 0
    installiert = []
    for block in status.read_text(errors="replace").split("\n\n"):
        name = re.search(r"^Package: (\S+)", block, re.M)
        if name and re.search(r"^Status: .* installed$", block, re.M):
            installiert.append(name.group(1))
    auto = set()
    es = wurzel / "var/lib/apt/extended_states"
    if es.is_file():
        for block in es.read_text(errors="replace").split("\n\n"):
            n = re.search(r"^Package: (\S+)", block, re.M)
            if n and re.search(r"^Auto-Installed: 1", block, re.M):
                auto.add(n.group(1))
    return sorted(set(installiert) - auto), len(installiert)


def dienste(wurzel: Path) -> list[str]:
    """Ausdrücklich eingeschaltete Dienste (Verknüpfungen in *.wants)."""
    gefunden = set()
    basis = wurzel / "etc/systemd/system"
    if basis.is_dir():
        for wants in basis.glob("*.wants"):
            for e in wants.iterdir():
                if e.name.endswith((".service", ".socket", ".timer")) and e.is_symlink():
                    gefunden.add(e.name)
    return sorted(gefunden)


def heimordner(wurzel: Path, name: str, pfad_im_system: str, basis: Path | None) -> Path | None:
    """Der Heimatordner: im Wurzelsystem oder, bei btrfs, im Teilvolumen @home neben der Wurzel (dort liegt /home meist)."""
    kandidaten = [wurzel / pfad_im_system.lstrip("/")]
    if basis is not None:
        rel = pfad_im_system.lstrip("/")
        if rel.startswith("home/"):
            rest = rel[len("home/"):]
            kandidaten += [basis / "@home" / rest, basis / "home" / rest, basis / "@home" / name]
    return next((k for k in kandidaten if k.is_dir()), None)


def benutzer(wurzel: Path, basis: Path | None = None) -> list[dict]:
    aus = []
    p = wurzel / "etc/passwd"
    if not p.is_file():
        return aus
    for z in p.read_text(errors="replace").splitlines():
        t = z.split(":")
        if len(t) >= 7 and t[2].isdigit() and 1000 <= int(t[2]) < 60000 and not t[6].endswith(("nologin", "false")):
            heim = heimordner(wurzel, t[0], t[5], basis)
            if heim:
                aus.append({"name": t[0], "uid": int(t[2]), "heim": str(heim), "klartext": t[4].split(",")[0]})
    return aus


def docker_volumes(wurzel: Path) -> list[str]:
    v = wurzel / "var/lib/docker/volumes"
    return sorted(d.name for d in v.iterdir() if d.is_dir()) if v.is_dir() else []


def vms(wurzel: Path) -> list[str]:
    v = wurzel / "etc/libvirt/qemu"
    return sorted(f.stem for f in v.glob("*.xml")) if v.is_dir() else []


def wlan(wurzel: Path) -> int:
    v = wurzel / "etc/NetworkManager/system-connections"
    try:
        return sum(1 for f in v.iterdir() if f.name.endswith(".nmconnection") and "type=wifi" in f.read_text(errors="replace"))
    except OSError:
        return 0


def startprogramm(wurzel: Path, basis: Path) -> str:
    for rel, name in (("boot/loader/entries", "systemd-boot"), ("boot/grub/grub.cfg", "GRUB"), ("boot/limine/limine.conf", "Limine"),
                      ("boot/limine.conf", "Limine"), ("boot/EFI/limine", "Limine"), ("boot/efi/EFI/refind", "rEFInd")):
        if (wurzel / rel).exists():
            return name
    for rel, name in (("etc/default/grub", "GRUB"), ("etc/limine-entry-tool.conf", "Limine"), ("etc/default/limine", "Limine")):
        if (wurzel / rel).exists():
            return name
    return ""


def fstab_extras(wurzel: Path) -> list[str]:
    p = wurzel / "etc/fstab"
    aus = []
    if p.is_file():
        for z in p.read_text(errors="replace").splitlines():
            t = z.split()
            if len(t) >= 3 and not z.lstrip().startswith("#") and t[1] not in ("/", "/boot", "/boot/efi", "/home", "/var/log", "/var/cache/pacman/pkg", "none", "swap") \
                    and t[2] not in ("tmpfs", "swap", "proc", "sysfs"):
                aus.append(f"{t[1]} ({t[2]})")
    return aus


def vdlab_zustand(wurzel: Path) -> str:
    """"" = kein Visual Death OS, "fertig" oder "unvollstaendig" (Installation abgebrochen)."""
    m = wurzel / "var/lib/itlab/installation.json"
    if m.is_file():
        try:
            return "fertig" if json.loads(m.read_text()).get("status") in ("fertig", "umbau") else "unvollstaendig"
        except ValueError:
            return "unvollstaendig"
    if (wurzel / "etc/vdlab-release").exists():  # älterer Stand ohne Markierung: die letzten Schritte schreiben Hook und Protokoll
        ganz = (wurzel / "etc/pacman.d/hooks/95-limine.hook").exists() and (wurzel / "var/log/itlab-install.log").exists()
        return "fertig" if ganz else "unvollstaendig"
    return ""


def inventar(wurzel: Path, fam: str, basis: Path | None = None) -> dict:
    if fam == "arch":
        pk, gesamt = pakete_arch(wurzel)
    elif fam == "debian":
        pk, gesamt = pakete_debian(wurzel)
    else:
        pk, gesamt = None, 0
    return {"pakete": pk, "pakete_gesamt": gesamt, "dienste": dienste(wurzel), "benutzer": benutzer(wurzel, basis),
            "docker": docker_volumes(wurzel), "vms": vms(wurzel), "wlan": wlan(wurzel),
            "start": startprogramm(wurzel, basis or wurzel), "fstab": fstab_extras(wurzel)}


# ---- Vorschau: was wird übernommen, ersetzt, fehlt
ARCH_ERSATZ = {  # fremdes Paket → unseres (None = wird bewusst nicht übernommen, Grund steht dahinter)
    "sddm": (None, "Anmeldebild ist bei uns die Visual Death Anmeldung"), "sddm-kcm": (None, "Anmeldebild ist bei uns die Visual Death Anmeldung"),
    "gdm": (None, "Anmeldebild ist bei uns die Visual Death Anmeldung"), "lightdm": (None, "Anmeldebild ist bei uns die Visual Death Anmeldung"),
    "plasma-login-manager": (None, "Anmeldebild ist bei uns die Visual Death Anmeldung"),
    "grub": (None, "Startprogramm ist bei uns Limine"), "grub-btrfs": (None, "Startprogramm ist bei uns Limine"),
    "systemd-boot-manager": (None, "Startprogramm ist bei uns Limine"), "refind": (None, "Startprogramm ist bei uns Limine"),
    "limine-snapper-sync": (None, "Schnappschüsse im Startmenü sind noch nicht eingebaut"),
    "octopi": (None, "Updates und Installationen macht bei uns SysUpdate"), "pamac-aur": (None, "Updates und Installationen macht bei uns SysUpdate"),
    "bauh": (None, "Updates und Installationen macht bei uns SysUpdate"), "cachyos-hello": (None, "CachyOS-Willkommensprogramm"),
    "fish": ("bash-completion", "bei uns ist Bash mit Farben die Shell"),
}
ARCH_MUSTER = [  # (Muster, Ergebnis-Paket oder None, Grund)
    (r"^linux-cachyos(-lts|-bore|-eevdf|-rc|-server|-hardened|-bmq|-deckify|-echo)?$", "linux", "Standard-Kernel statt CachyOS-Kernel"),
    (r"^linux-cachyos.*-headers$", "linux-headers", "Kernel-Header des Standard-Kernels"),
    (r"^linux-cachyos.*-nvidia(-open)?$", "nvidia-open", "NVIDIA-Treiber für den Standard-Kernel"),
    (r"^cachyos-", None, "CachyOS-eigene Einstellungen, ersetzt durch die Einstellungen von Visual Death OS"),
    (r"^chaotic-", None, "Chaotic-AUR-Quelle gibt es hier nicht"),
    (r"^(linux|linux-lts|linux-zen|linux-hardened)(-headers)?$", None, "Kernel kommt aus dem Grundsystem"),
    (r"^(base|base-devel|linux-firmware|intel-ucode|amd-ucode|mkinitcpio|sudo|networkmanager)$", None, "ist im Grundsystem"),
]
DEB_ZU_ARCH = {
    "build-essential": "base-devel", "python3-pip": "python-pip", "python3": "python", "python3-venv": None, "docker.io": "docker",
    "docker-ce": "docker", "docker-compose-plugin": "docker-compose", "docker-compose-v2": "docker-compose", "nodejs": "nodejs",
    "libreoffice": "libreoffice-fresh", "libreoffice-l10n-de": "libreoffice-fresh-de", "thunderbird-l10n-de": "thunderbird-i18n-de",
    "firefox-esr": "firefox", "firefox-l10n-de": None, "hunspell-de-de": "hunspell-de", "openssh-server": "openssh",
    "openssh-client": "openssh", "vim-gtk3": "gvim", "vim-nox": "vim", "gnupg2": "gnupg", "7zip": "7zip", "p7zip-full": "7zip",
    "golang-go": "go", "rustc": "rust", "cargo": "rust", "net-tools": "net-tools", "dnsutils": "bind", "qemu-system-x86": "qemu-desktop",
    "qemu-kvm": "qemu-desktop", "libvirt-daemon-system": "libvirt", "virt-manager": "virt-manager", "ffmpeg": "ffmpeg",
    "fonts-noto": "noto-fonts", "fonts-dejavu": "ttf-dejavu", "gimp": "gimp", "inkscape": "inkscape", "vlc": "vlc", "obs-studio": "obs-studio",
    "steam-installer": "steam", "steam": "steam", "code": "code", "git": "git", "curl": "curl", "wget": "wget", "htop": "htop",
    "btop": "btop", "tmux": "tmux", "zsh": "zsh", "neovim": "neovim", "nginx": "nginx", "apache2": "apache", "mariadb-server": "mariadb",
    "postgresql": "postgresql", "mysql-client": "mariadb-clients", "php": "php", "cups": "cups", "wireguard": "wireguard-tools",
    "nmap": "nmap", "wireshark": "wireshark-qt", "kate": "kate", "kdenlive": "kdenlive", "krita": "krita", "audacity": "audacity",
}
DEB_IGNORIEREN = re.compile(r"^(lib.*|linux-(image|headers|modules|base).*|grub.*|shim.*|ubuntu-.*|gnome-.*|.*-dev|.*-common|.*-data|"
                            r"snapd|netplan.*|cloud-.*|systemd.*|apt.*|dpkg.*|dbus.*|xserver-.*|xorg.*|plymouth.*|initramfs-tools.*|"
                            r"gdm3|lightdm|sddm|ubuntu|task-.*|usrmerge|base-.*|bash|coreutils|util-linux)$")


def vorschau(inv: dict, fam: str, verfuegbar: set[str], schon_dabei: set[str]) -> dict:
    """Teilt die ausdrücklich installierten Pakete ein: uebernommen (kommen mit), ersetzt (anderes Paket),
    ausgelassen (mit Grund), fehlt (gibt es nicht)."""
    ergebnis = {"uebernommen": [], "ersetzt": [], "ausgelassen": [], "fehlt": [], "dabei": []}
    if inv.get("pakete") is None:
        return ergebnis
    for name in inv["pakete"]:
        if fam == "arch":
            if name in ARCH_ERSATZ:
                neu, grund = ARCH_ERSATZ[name]
                ergebnis["ausgelassen" if neu is None else "ersetzt"].append({"name": name, "ersatz": neu, "grund": grund})
                continue
            treffer = next(((m, e, g) for m, e, g in ARCH_MUSTER if re.match(m, name)), None)
            if treffer:
                _, ersatz, grund = treffer
                if ersatz is None:
                    (ergebnis["dabei"] if "Grundsystem" in grund else ergebnis["ausgelassen"]).append({"name": name, "ersatz": None, "grund": grund})
                else:
                    ergebnis["ersetzt"].append({"name": name, "ersatz": ersatz, "grund": grund})
                continue
            ziel = name
        else:
            if DEB_IGNORIEREN.match(name):
                continue
            ziel = DEB_ZU_ARCH.get(name, name)
            if ziel is None:
                ergebnis["ausgelassen"].append({"name": name, "ersatz": None, "grund": "kein eigenes Paket nötig"})
                continue
        if ziel in schon_dabei:
            ergebnis["dabei"].append({"name": name, "ersatz": ziel if ziel != name else None, "grund": "ist schon im Grundsystem"})
        elif ziel in verfuegbar:
            e = {"name": name, "ersatz": ziel if ziel != name else None, "grund": ""}
            (ergebnis["ersetzt"] if ziel != name else ergebnis["uebernommen"]).append(e)
        else:
            ergebnis["fehlt"].append({"name": name, "ersatz": None,
                                      "grund": "nicht in den Arch-Paketquellen (AUR oder fremde Quelle)" if fam == "arch" else "kein Gegenstück gefunden"})
    return ergebnis


def verfuegbare_pakete(konfig: str = "/etc/pacman.conf") -> set[str]:
    """Alle Paketnamen der Arch-Quellen (braucht ein einmaliges `pacman -Sy`, passiert im Hintergrund)."""
    r = subprocess.run(["pacman", "--config", konfig, "-Slq"], capture_output=True, text=True)
    return {z.strip() for z in r.stdout.splitlines() if z.strip()}


# ---- Persönliche Daten (Kategorien mit Größen, damit man Platz vorher sieht)
ERSTE_ORDNER = {"snap", "lost+found", "node_modules", "VirtualBox VMs"}
LOOK_CONFIG = ("kde", "plasma", "kwin", "kscreen", "kglobal", "gtk-", "cosmic", "dconf", "Kvantum", "qt5ct", "qt6ct", "fontconfig",
               "autostart", "baloo", "kded", "ksmserver", "session", "xsettingsd", "kcm", "kactivit", "powerdevil", "plasmarc",
               "plasmashellrc", "plasma-org", "dolphinrc", "konsolerc", "kwalletrc", "oxygenrc", "breezerc", "systemsettingsrc")
SCHLUESSEL = (".ssh", ".gnupg", ".password-store", ".config/gh", ".config/git", ".gitconfig", ".git-credentials")
BROWSER = (".mozilla", ".thunderbird", ".config/chromium", ".config/google-chrome", ".config/BraveSoftware", ".config/vivaldi",
           ".config/microsoft-edge", ".librewolf", ".var/app/org.mozilla.firefox")
SPIELE = (".steam", ".local/share/Steam", ".var/app/com.valvesoftware.Steam", ".wine", "Games", ".config/lutris", ".local/share/lutris")
CACHE = (".cache", ".local/share/Trash", ".local/share/baloo", ".thumbnails", ".local/share/recently-used.xbel")


def kategorien(heim: Path) -> list[dict]:
    """Zerlegt ein Home in wählbare Gruppen. Jede Gruppe: kennung, titel, pfade (relativ), ausschluesse, vorausgewaehlt."""
    ordner = sorted(d.name for d in heim.iterdir() if d.is_dir() and not d.name.startswith(".") and d.name not in ERSTE_ORDNER) \
        if heim.is_dir() else []
    dotdateien = sorted(f.name for f in heim.iterdir() if f.is_file() and f.name.startswith(".")
                        and f.name not in (".bash_history", ".zsh_history", ".xsession-errors", ".ICEauthority", ".Xauthority",
                                       ".bashrc", ".bash_profile", ".bash_logout", ".profile"))  # Shell des Labs bleibt
    cfg = heim / ".config"
    cfgs = sorted(d.name for d in cfg.iterdir()
                  if not any(d.name.lower().startswith(m.lower()) for m in LOOK_CONFIG) and f".config/{d.name}" not in (*BROWSER, *SCHLUESSEL)
                  and d.name not in ("pulse", "systemd", "dconf")) if cfg.is_dir() else []
    look = sorted(d.name for d in cfg.iterdir()
                  if any(d.name.lower().startswith(m.lower()) for m in LOOK_CONFIG)) if cfg.is_dir() else []
    return [
        {"kennung": "ordner", "titel": "Persönliche Ordner (Dokumente, Bilder, Projekte …)", "pfade": ordner, "an": True},
        {"kennung": "schluessel", "titel": "SSH- und GPG-Schlüssel, Git-Zugang", "pfade": [p for p in SCHLUESSEL if (heim / p).exists()], "an": True},
        {"kennung": "browser", "titel": "Browser und Mail: Profile mit Lesezeichen, Passwörtern, Konten",
         "pfade": [p for p in BROWSER if (heim / p).exists()], "an": True},
        {"kennung": "einstellungen", "titel": "Programmeinstellungen (ohne Aussehen des Desktops) und Shell-Dateien",
         "pfade": [*dotdateien, *[f".config/{c}" for c in cfgs]], "an": True},
        {"kennung": "look", "titel": "Aussehen des alten Desktops (überschreibt das Visual-Death-Aussehen)",
         "pfade": [f".config/{c}" for c in look], "an": False},
        {"kennung": "spiele", "titel": "Spiele und Steam-Bibliothek (sehr groß)", "pfade": [p for p in SPIELE if (heim / p).exists()], "an": False},
    ]


def groesse(pfad: Path, grenze: int = 90) -> int:
    """Größe in Byte über ``du`` (schnell, mit Zeitgrenze)."""
    try:
        r = subprocess.run(["du", "-sbx", "--", str(pfad)], capture_output=True, text=True, timeout=grenze)
        return int(r.stdout.split()[0]) if r.stdout.strip() else 0
    except (subprocess.TimeoutExpired, ValueError, OSError):
        return 0


# ---- Alles zusammen (läuft als root)
def alles_erkennen(nur_lesen=True) -> list[dict]:
    systeme = []
    for i, p in enumerate(partitionen()):
        if p["fs"] == "crypto_luks":
            systeme.append({"pfad": p["pfad"], "platte": p["platte"], "fs": "luks", "art": "verschluesselt", "name": "Verschlüsselte Partition",
                            "groesse": p["groesse"], "familie": "", "label": p["label"]})
            continue
        if p["fs"] not in DATEISYSTEME or p["groesse"] < 3 * 1024**3 or p["ort"] in ("/", "/run/archiso/bootmnt", "/run/archiso/cowspace"):
            continue
        if p["ort"].startswith(("/run/archiso", "/run/media", "/mnt", "/boot")) and p["ort"] != "":
            pass  # schon eingehängt: trotzdem lesen (kein erneutes Einhängen nötig)
        basis = Path(p["ort"]) if p["ort"] else einhaengen(p["pfad"], re.sub(r"\W", "_", Path(p["pfad"]).name), p["fs"])
        if not basis:
            continue
        eintrag = {"pfad": p["pfad"], "platte": p["platte"], "fs": p["fs"], "groesse": p["groesse"], "label": p["label"], "basis": str(basis)}
        w = wurzel_finden(basis)
        if w:
            wurzel, sub = w
            werte = os_lesen(wurzel) or {}
            fam = familie(werte)
            eintrag.update({"art": "linux", "name": werte.get("PRETTY_NAME") or werte.get("NAME") or "Linux", "id": werte.get("ID", ""),
                            "version": werte.get("VERSION_ID") or werte.get("BUILD_ID", ""), "familie": fam, "wurzel": str(wurzel),
                            "subvol": sub, "vdlab": vdlab_zustand(wurzel), "inventar": inventar(wurzel, fam, basis)})
        elif ist_windows(basis):
            eintrag.update({"art": "windows", "name": windows_version(basis), "familie": "windows"})
        else:
            continue
        systeme.append(eintrag)
    return systeme


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        return 2
    if argv[1] == "scan":
        print(json.dumps(alles_erkennen(), ensure_ascii=False))
    elif argv[1] == "verfuegbar":
        subprocess.run(["pacman", "-Sy", "--noconfirm"], capture_output=True)
        print(json.dumps(sorted(verfuegbare_pakete())))
    elif argv[1] == "kategorien" and len(argv) > 2:
        kat = kategorien(Path(argv[2]))
        for k in kat:
            k["bytes"] = sum(groesse(Path(argv[2]) / p) for p in k["pfade"]) if k["pfade"] else 0
        print(json.dumps(kat, ensure_ascii=False))
    elif argv[1] == "weg":
        aushaengen()
    else:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
