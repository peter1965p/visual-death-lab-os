"""Erkennung und Inventar fremder Systeme an nachgebauten Verzeichnisbäumen (nichts wird eingehängt)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "installer"))
from itlab import uebernahme as u  # noqa: E402


def cachyos(basis: Path, sub="@"):
    w = basis / sub if sub else basis
    (w / "etc").mkdir(parents=True)
    (w / "etc/os-release").write_text('NAME="CachyOS Linux"\nPRETTY_NAME="CachyOS"\nID=cachyos\nID_LIKE=arch\nBUILD_ID=rolling\n')
    db = w / "var/lib/pacman/local"
    for name, grund in (("firefox", None), ("linux-cachyos", None), ("cachyos-settings", None), ("sddm", None), ("yay", None),
                        ("git", None), ("libx11", 1), ("htop", 0), ("some-aur-tool", None), ("base", None)):
        d = db / f"{name}-1.0-1"
        d.mkdir(parents=True)
        d.joinpath("desc").write_text(f"%NAME%\n{name}\n\n%VERSION%\n1.0-1\n" + (f"\n%REASON%\n{grund}\n" if grund is not None else ""))
    (w / "etc/passwd").write_text("root:x:0:0::/root:/bin/bash\npeter:x:1000:1000:Peter,,,:/home/peter:/bin/bash\nnobody:x:65534:65534::/:/usr/bin/nologin\n")
    (w / "home/peter").mkdir(parents=True)
    wants = w / "etc/systemd/system/multi-user.target.wants"
    wants.mkdir(parents=True)
    (wants / "docker.service").symlink_to("/usr/lib/systemd/system/docker.service")
    (w / "boot/loader/entries").mkdir(parents=True)
    (w / "etc/fstab").write_text("UUID=a / btrfs defaults 0 0\nUUID=b /boot vfat defaults 0 2\nUUID=c /daten ext4 defaults 0 2\ntmpfs /tmp tmpfs defaults 0 0\n")
    return w


def test_os_und_familie(tmp_path):
    w = cachyos(tmp_path)
    assert u.wurzel_finden(tmp_path) == (w, "@")
    werte = u.os_lesen(w)
    assert werte["ID"] == "cachyos" and u.familie(werte) == "arch"
    assert u.familie({"ID": "ubuntu", "ID_LIKE": "debian"}) == "debian"
    assert u.familie({"ID": "nobara", "ID_LIKE": "rhel fedora"}) == "fedora"
    assert u.familie({"ID": "nixos"}) == "sonst"


def test_inventar_arch(tmp_path):
    w = cachyos(tmp_path, sub="")
    inv = u.inventar(w, "arch")
    assert "libx11" not in inv["pakete"] and "firefox" in inv["pakete"] and "htop" in inv["pakete"]
    assert inv["pakete_gesamt"] == 10
    assert inv["dienste"] == ["docker.service"]
    assert inv["benutzer"][0]["name"] == "peter" and inv["benutzer"][0]["uid"] == 1000
    assert inv["start"] == "systemd-boot"
    assert inv["fstab"] == ["/daten (ext4)"]


def test_vorschau_arch(tmp_path):
    inv = u.inventar(cachyos(tmp_path, sub=""), "arch")
    v = u.vorschau(inv, "arch", verfuegbar={"firefox", "git", "htop", "linux", "yay-bin"}, schon_dabei={"firefox", "base"})
    namen = lambda k: sorted(e["name"] for e in v[k])  # noqa: E731
    assert namen("uebernommen") == ["git", "htop"]
    assert "linux-cachyos" in namen("ersetzt") and [e for e in v["ersetzt"] if e["name"] == "linux-cachyos"][0]["ersatz"] == "linux"
    assert "sddm" in namen("ausgelassen") and "cachyos-settings" in namen("ausgelassen")
    assert namen("fehlt") == ["some-aur-tool", "yay"]
    assert "firefox" in namen("dabei") and "base" in namen("dabei")


def test_debian(tmp_path):
    (tmp_path / "etc").mkdir()
    (tmp_path / "etc/os-release").write_text('PRETTY_NAME="Ubuntu 24.04"\nID=ubuntu\nID_LIKE=debian\nVERSION_ID="24.04"\n')
    (tmp_path / "var/lib/dpkg").mkdir(parents=True)
    (tmp_path / "var/lib/dpkg/status").write_text(
        "Package: vlc\nStatus: install ok installed\n\nPackage: libvlc5\nStatus: install ok installed\n\n"
        "Package: build-essential\nStatus: install ok installed\n\nPackage: docker.io\nStatus: install ok installed\n\n"
        "Package: odd-tool\nStatus: install ok installed\n\nPackage: gone\nStatus: deinstall ok config-files\n")
    (tmp_path / "var/lib/apt").mkdir(parents=True)
    (tmp_path / "var/lib/apt/extended_states").write_text("Package: libvlc5\nAuto-Installed: 1\n\n")
    inv = u.inventar(tmp_path, "debian")
    assert inv["pakete"] == ["build-essential", "docker.io", "odd-tool", "vlc"] and inv["pakete_gesamt"] == 5
    v = u.vorschau(inv, "debian", verfuegbar={"vlc", "base-devel", "docker"}, schon_dabei={"base-devel"})
    assert [e["name"] for e in v["ersetzt"]] == ["docker.io"] and v["ersetzt"][0]["ersatz"] == "docker"
    assert [e["name"] for e in v["dabei"]] == ["build-essential"]
    assert [e["name"] for e in v["uebernommen"]] == ["vlc"] and [e["name"] for e in v["fehlt"]] == ["odd-tool"]


def test_windows_und_kategorien(tmp_path):
    (tmp_path / "Windows/System32").mkdir(parents=True)
    assert u.ist_windows(tmp_path)
    heim = tmp_path / "h"
    for p in ("Dokumente", "Projekte", ".ssh", ".mozilla", ".config/Code", ".config/kdeglobals", ".config/chromium", ".steam", ".cache"):
        (heim / p).mkdir(parents=True)
    (heim / ".vimrc").write_text("x"); (heim / ".bashrc").write_text("x")
    kat = {k["kennung"]: k for k in u.kategorien(heim)}
    assert kat["ordner"]["pfade"] == ["Dokumente", "Projekte"]
    assert ".ssh" in kat["schluessel"]["pfade"] and ".mozilla" in kat["browser"]["pfade"]
    assert ".vimrc" in kat["einstellungen"]["pfade"] and ".bashrc" not in kat["einstellungen"]["pfade"] and ".config/Code" in kat["einstellungen"]["pfade"]
    assert ".config/kdeglobals" not in kat["einstellungen"]["pfade"] and ".config/kdeglobals" in kat["look"]["pfade"]
    assert ".config/chromium" not in kat["einstellungen"]["pfade"] and ".steam" in kat["spiele"]["pfade"]
    assert kat["look"]["an"] is False and kat["spiele"]["an"] is False


def test_home_in_btrfs_teilvolumen(tmp_path):
    """Bei btrfs liegt /home meist in @home neben @ (nicht im Wurzelvolumen)."""
    w = cachyos(tmp_path)
    (w / "home/peter").rmdir()  # in @ ist /home leer
    (tmp_path / "@home/peter/Dokumente").mkdir(parents=True)
    leer = u.benutzer(w)
    assert leer == []                      # ohne Basis wird nichts gefunden
    inv = u.inventar(w, "arch", tmp_path)
    assert inv["benutzer"][0]["name"] == "peter" and inv["benutzer"][0]["heim"] == str(tmp_path / "@home/peter")


def test_vdlab_zustand(tmp_path):
    w = tmp_path
    assert u.vdlab_zustand(w) == ""                                            # fremdes System
    (w / "etc").mkdir()
    (w / "etc/vdlab-release").write_text("x")
    assert u.vdlab_zustand(w) == "unvollstaendig"                               # alt, ohne Markierung, ohne Hook und Protokoll
    (w / "etc/pacman.d/hooks").mkdir(parents=True)
    (w / "etc/pacman.d/hooks/95-limine.hook").write_text("x")
    (w / "var/log").mkdir(parents=True)
    (w / "var/log/itlab-install.log").write_text("x")
    assert u.vdlab_zustand(w) == "fertig"                                       # alt, aber alle Schlussdateien da
    (w / "var/lib/itlab").mkdir(parents=True)
    (w / "var/lib/itlab/installation.json").write_text('{"status": "laeuft"}')
    assert u.vdlab_zustand(w) == "unvollstaendig"                               # Markierung gewinnt
    (w / "var/lib/itlab/installation.json").write_text('{"status": "fertig"}')
    assert u.vdlab_zustand(w) == "fertig"
    (w / "var/lib/itlab/installation.json").write_text("kaputt")
    assert u.vdlab_zustand(w) == "unvollstaendig"
