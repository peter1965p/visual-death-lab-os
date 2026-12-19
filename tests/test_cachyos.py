"""CachyOS-Quellen, Paketliste und Boot-Einträge – ohne Netz und ohne pacman."""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "installer"))
from itlab import cachyos, katalog, motor  # noqa: E402

ARCH = "[options]\nArchitecture = auto\nColor\n\n[core]\nInclude = /etc/pacman.d/mirrorlist\n\n[multilib]\nInclude = /etc/pacman.d/mirrorlist\n"


def test_quellen_mit_v3_stehen_vor_arch():
    k = cachyos.konfiguration(ARCH, True)
    assert "Architecture = x86_64 x86_64_v3" in k and k.count("Architecture") == 1
    assert k.index("[cachyos-v3]") < k.index("[cachyos]") < k.index("[core]") < k.index("[multilib]")


def test_ohne_v3_nur_die_allgemeine_quelle():
    k = cachyos.konfiguration(ARCH, False)
    assert "v3" not in k and "[cachyos]" in k and "Architecture = auto" in k


def test_kernel_wird_getauscht_und_zubehoer_kommt_dazu():
    p = cachyos.pakete(katalog.pakete(list(katalog.BEREICHE)))
    assert "linux-cachyos" in p and "linux" not in p and "linux-firmware" in p and set(cachyos.EXTRAS) <= set(p)
    assert len(p) == len(set(p))


def test_cpu_erkennung():
    ja = lambda *a, **k: SimpleNamespace(stdout="  x86-64-v4\n  x86-64-v3 (supported, searched)\n")
    nein = lambda *a, **k: SimpleNamespace(stdout="  x86-64-v3\n  x86-64-v2 (supported, searched)\n")
    assert cachyos.v3_moeglich(run=ja) and not cachyos.v3_moeglich(run=nein)


def test_boot_eintraege(tmp_path):
    (tmp_path / "boot").mkdir()
    assert cachyos.kern(tmp_path) == "linux"
    (tmp_path / "boot/vmlinuz-linux-cachyos").write_text("")
    assert cachyos.kern(tmp_path) == "linux-cachyos"
    e = motor.starteintraege("root=UUID=x rw", "linux-cachyos", False)
    assert "vmlinuz-linux-cachyos" in e and "fallback" not in e and "initramfs-linux-cachyos.img" in e


def test_pacman_bekommt_farbe_und_den_fressenden_pacman():
    k = cachyos.konfiguration(ARCH, True)
    assert "\nColor\n" in k and "\nILoveCandy\n" in k
    ohne = cachyos.konfiguration(ARCH.replace("Color\n", ""), False)
    assert "\nColor\n" in ohne and "\nILoveCandy\n" in ohne
    assert cachyos.konfiguration(k.split("[cachyos-v3]")[0] + "[core]\nInclude = x\n", False).count("ILoveCandy") == 1
