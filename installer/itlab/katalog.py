"""Softwareauswahl: Grundsystem, Bereiche, eigene Programme und fertige Kombinationen."""
from pathlib import Path

# Grundsystem mit Desktop – dieselbe Liste für Live-System (ISO) und Installation
GRUND = """base linux linux-firmware amd-ucode intel-ucode mkinitcpio sudo limine efibootmgr gptfdisk btrfs-progs
dosfstools plymouth networkmanager pipewire pipewire-pulse wireplumber mesa vulkan-radeon vulkan-intel sof-firmware
plasma-desktop plasma-workspace kwin systemsettings plasma-nm plasma-pa powerdevil kscreen bluedevil
plasma-systemmonitor kpipewire qt6-quick3d milou kde-gtk-config breeze-gtk xdg-desktop-portal-kde kwalletmanager
dolphin kate ark spectacle gwenview okular greetd cosmic-greeter noto-fonts noto-fonts-emoji ttf-dejavu
firefox fakeroot libkscreen kconfig udisks2 ntfs-3g xdg-user-dirs bash-completion python-pyqt6 python-pyqt6-webengine git curl pacman-contrib arch-audit pciutils reflector""".split()

BEREICHE = {
    "heimlab": ("Heim-Lab", "Virtuelle Maschinen, Container und Docker",
                "qemu-desktop libvirt virt-viewer dnsmasq edk2-ovmf lxc docker docker-compose docker-buildx nftables openssh konsole".split()),
    "entwicklung": ("Entwicklung", "Visual Studio Code, Compiler, Sprachen und Werkzeuge",
                    "base-devel nodejs npm python-pip rust go docker docker-compose github-cli konsole".split()),
    "gaming": ("Gaming", "Steam, Lutris und Leistungswerkzeuge",
               "steam lutris wine gamemode mangohud lib32-mesa lib32-vulkan-radeon lib32-vulkan-intel".split()),
    "office": ("Office", "LibreOffice, Mail, Drucken und Scannen",
               "libreoffice-fresh libreoffice-fresh-de thunderbird thunderbird-i18n-de hunspell-de cups print-manager skanlite".split()),
}

# Eigene Programme: SysUpdate ist immer dabei, der Rest kommt beim Installieren aus den öffentlichen GitHub-Releases
EIGENE = {
    "vds": ("Visual Death Studio", "peter1965p/visual-death-studio"),
    "route": ("Visual Death Route", "peter1965p/visual-death-route"),
}

# Fester Bestandteil der Death-Familie und der Entwicklung: immer dabei, ohne Schalter (Kürzel → Name, Repo, Ordner in ~/Programme)
FEST = {"dbstudio": ("Visual Death DB Studio", "peter1965p/pi-db-studio", "VisualDeathDBStudio"),
        "art": ("Visual Death Art", "peter1965p/visual-death-art", "visual-death-art")}

KOMBINATIONEN = {
    "Nur Grundsystem": ([], []),
    "Büro": (["office"], []),
    "Entwickler": (["entwicklung"], ["vds"]),
    "Entwickler + Heim-Lab": (["entwicklung", "heimlab"], ["vds"]),
    "Spielerechner": (["gaming"], []),
    "Alles": (list(BEREICHE), list(EIGENE)),
}


def pakete(bereiche) -> list[str]:
    liste = list(GRUND)
    if Path("/usr/share/itlab/plexcloud").exists():   # Laufzeit für die mitgelieferte PlexCloud
        liste += ["webkit2gtk-4.1", "gtk3", "libayatana-appindicator", "xdg-user-dirs", "xdg-utils"]
    if Path("/etc/ssh/vdlab-keys").exists():  # Build mit Fernzugriff: SSH gehört dann auch ins installierte System
        liste.append("openssh")
    for b in bereiche:
        liste += BEREICHE[b][2]
    return list(dict.fromkeys(liste))
