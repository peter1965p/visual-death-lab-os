"""Was installiert wird: Grundsystem, Unterbau für HomeNet und alle Visual-Death-Programme."""
from pathlib import Path

# Grundsystem mit Desktop – dieselbe Liste für Live-System (ISO) und Installation
GRUND = """base linux linux-firmware amd-ucode intel-ucode mkinitcpio sudo limine efibootmgr gptfdisk btrfs-progs
dosfstools plymouth networkmanager pipewire pipewire-pulse wireplumber mesa vulkan-radeon vulkan-intel sof-firmware
plasma-desktop plasma-workspace kwin systemsettings plasma-nm plasma-pa powerdevil kscreen bluedevil
plasma-systemmonitor kpipewire qt6-quick3d milou kde-gtk-config breeze-gtk xdg-desktop-portal-kde kwalletmanager
dolphin kate ark spectacle gwenview okular greetd cosmic-greeter cage aurorae capitaine-cursors noto-fonts noto-fonts-emoji ttf-dejavu
firefox fakeroot libkscreen kconfig udisks2 ntfs-3g xdg-user-dirs bash-completion python-pyqt6 python-pyqt6-webengine git curl pacman-contrib arch-audit pciutils reflector""".split()

# Unterbau für HomeNet (virtuelle Maschinen, Container, Docker) – immer dabei, es gibt nichts auszuwählen
BEREICHE = {
    "heimlab": ("HomeNet", "Virtuelle Maschinen, Container und Docker",
                "qemu-desktop libvirt virt-viewer dnsmasq edk2-ovmf lxc docker docker-compose docker-buildx nftables openssh konsole".split()),
}

# Was die Visual-Death-Programme brauchen; kommt ins installierte System, nicht ins Live-System
PROGRAMMPAKETE = "pyside6 python-pyqt6 python-httpx python-keyring python-psycopg python-qrcode python-numpy python-cryptography python-pyte chromium".split()
# Visual Death Office: LibreOffice als Kern (Menüband, Symbole und Namen stellen itlab-office-einrichten und itlab-office-look um), deutsch mit Rechtschreibung;
# Carlito/Caladea ersetzen Calibri/Cambria Maß für Maß, damit Word-Dokumente gleich umbrechen
OFFICEPAKETE = "libreoffice-fresh libreoffice-fresh-de hunspell-de ttf-carlito ttf-caladea".split()

# Alle Visual-Death-Programme sind immer dabei (SysUpdate steckt schon in der ISO): Kürzel → Name, Repo, Ordner in ~/Programme
FEST = {"dbstudio": ("Visual Death DB Studio", "peter1965p/pi-db-studio", "VisualDeathDBStudio"),
        "vds": ("Visual Death Studio", "peter1965p/visual-death-studio", "visual-death-studio"),
        "art": ("Visual Death Art", "peter1965p/visual-death-art", "visual-death-art"),
        "route": ("Visual Death Route", "peter1965p/visual-death-route", "visual-death-route"),
        "mail": ("Visual Death Mail", "peter1965p/visual-death-mail", "visual-death-mail"),
        "chat": ("Visual Death Chat", "peter1965p/visual-death-chat", "visual-death-chat"),
        "term": ("Visual Death Term", "peter1965p/visual-death-term", "visual-death-term"),
        "beatstudio": ("Visual Death BeatStudio", "peter1965p/visual-death-beatstudio", "visual-death-beatstudio"),
        "security": ("Visual Death Security", "peter1965p/visual-death-security", "visual-death-security"),
        "haushalt": ("Visual Death Haushalt", "", "visual-death-haushalt"),
        "vdnet": ("Visual Death Net", "peter1965p/visual-death-net", "visual-death-net"),
        "phone": ("Visual Death Phone Agent", "peter1965p/visual-death-phone", "visual-death-phone"),
        "firewall": ("Visual Death Firewall", "peter1965p/visual-death-firewall", "visual-death-firewall"),   # wird nicht scharf geschaltet
        "fm": ("Visual Death Dateien", "peter1965p/fm", "fm")}   # Standard-Dateimanager (ersetzt Dolphin als Standard)


# Aus der eigenen Paketquelle (auf R2); sie wird dabei fest eingetragen und hält diese Programme mit pacman aktuell
PAKETQUELLE = "visualdeath-keyring visualdeath-zeit visualdeath-handoff visualdeath-seite".split()


def pakete(bereiche) -> list[str]:
    liste = list(GRUND) + PROGRAMMPAKETE + OFFICEPAKETE
    if Path("/etc/ssh/vdlab-keys").exists():  # Build mit Fernzugriff: SSH gehört dann auch ins installierte System
        liste.append("openssh")
    for b in bereiche:
        liste += BEREICHE[b][2]
    return list(dict.fromkeys(liste))
