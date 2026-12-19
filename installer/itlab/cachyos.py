"""CachyOS im installierten System: eigene Paketquellen, Kernel linux-cachyos und, wo die CPU es kann, die v3-Pakete.

Das Live-System vom Stick bleibt schlichtes Arch. Liegen der ISO die CachyOS-Schlüssel nicht bei, wird Arch installiert."""
import subprocess
from pathlib import Path

SCHLUESSEL = Path("/usr/share/pacman/keyrings/cachyos.gpg")
SPIEGEL = Path("/etc/pacman.d/cachyos-mirrorlist")
EXTRAS = ["cachyos-keyring", "cachyos-mirrorlist", "cachyos-v3-mirrorlist", "cachyos-settings", "cachyos-rate-mirrors", "paru"]


def vorhanden() -> bool:
    return SCHLUESSEL.is_file() and SPIEGEL.is_file()


def v3_moeglich(run=subprocess.run) -> bool:
    try:
        r = run(["/lib/ld-linux-x86-64.so.2", "--help"], capture_output=True, text=True)
    except OSError:
        return False
    return "x86-64-v3 (supported" in r.stdout


def konfiguration(arch: str, v3: bool) -> str:
    """pacman.conf von Arch plus CachyOS-Quellen davor (Reihenfolge entscheidet, woher ein Paket kommt)."""
    quellen = [(n, "cachyos-v3-mirrorlist") for n in ("cachyos-v3", "cachyos-extra-v3", "cachyos-core-v3")] if v3 else []
    quellen.append(("cachyos", "cachyos-mirrorlist"))
    block = "".join(f"[{n}]\nInclude = /etc/pacman.d/{liste}\n\n" for n, liste in quellen)
    zeilen = [z for z in arch.split("\n") if not z.startswith("Architecture")]
    text = "\n".join(zeilen)
    if "[options]" not in text or "\n[core]" not in text:
        raise ValueError("Unerwartete pacman.conf.")
    if "\nILoveCandy" not in text:  # der Pacman, der die Punkte frisst – Fortschrittsbalken, der Spaß macht
        text = text.replace("[options]", "[options]\nILoveCandy", 1)
    if "\nColor" not in text:
        text = text.replace("[options]", "[options]\nColor", 1)
    if v3:
        text = text.replace("[options]", "[options]\nArchitecture = x86_64 x86_64_v3", 1)
    else:
        text = text.replace("[options]", "[options]\nArchitecture = auto", 1)
    return text.replace("\n[core]", "\n" + block + "[core]", 1)


def pakete(liste: list[str]) -> list[str]:
    neu = ["linux-cachyos" if p == "linux" else p for p in liste]
    return list(dict.fromkeys(neu + EXTRAS))


def kern(wurzel: Path) -> str:
    """Name des installierten Kernels, für die Boot-Einträge."""
    return "linux-cachyos" if (wurzel / "boot/vmlinuz-linux-cachyos").exists() else "linux"
