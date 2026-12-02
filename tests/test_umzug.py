import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "umzug"))
import kern  # noqa: E402


@pytest.fixture
def windows(tmp_path):
    w = tmp_path / "win"
    def lege(pfad, inhalt=b"x"):
        p = w / pfad
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(inhalt)
    lege("Users/Anna/Documents/Brief äö.txt", b"Hallo")
    lege("Users/Anna/Documents/desktop.ini")
    lege("Users/Anna/Pictures/2024/a.jpg", b"JPG")
    lege("Users/Anna/AppData/Roaming/Mozilla/Firefox/Profiles/abc.default/prefs.js", b"user_pref();")
    lege("Users/Anna/AppData/Local/Google/Chrome/User Data/Default/Bookmarks", b"{}")
    lege("Users/Public/x")
    lege("Windows/system32/x")
    lege("Projekte/plan.txt", b"Plan")
    lege("hiberfil.sys")
    draussen = tmp_path / "geheim"
    draussen.mkdir()
    (draussen / "g").write_text("nicht kopieren")
    os.symlink(draussen, w / "Users/Anna/Documents/Verknüpfung")
    os.symlink(w / "Users/Anna", w / "Users/Anna/Documents/Kreis")
    return w


def test_finden(windows):
    assert [p.name for p in kern.benutzer(windows)] == ["Anna"]
    assert kern.warnungen(windows)
    a = {x["kennung"]: x for x in kern.angebot(windows, windows / "Users/Anna")}
    assert set(a) == {"dokumente", "bilder", "firefox", "chrome", "frei:Projekte"}
    assert a["dokumente"]["dateien"] == 1 and not a["frei:Projekte"]["an"]


def test_sichern_und_zurueck_ohne_zu_ueberschreiben(windows, tmp_path):
    stick, heim = tmp_path / "stick", tmp_path / "heim"
    stick.mkdir()
    auswahl = kern.angebot(windows, windows / "Users/Anna")
    paket, fehler = kern.sichern(auswahl, stick, name="test")
    assert not fehler and not list(paket.rglob("g")) and kern.sichern(auswahl, stick, name="test")[1] == []
    ordner = lambda n, e: heim / e
    (heim / "Dokumente").mkdir(parents=True)
    (heim / "Dokumente/Brief äö.txt").write_text("meins")
    (heim / ".mozilla/firefox").mkdir(parents=True)
    (heim / ".mozilla/firefox/profiles.ini").write_text("[Profile0]\nName=alt\nIsRelative=1\nPath=alt\nDefault=1\n[Install1]\nDefault=alt\n")
    for _ in range(2):  # zweimal ausführen legt nichts doppelt an
        assert kern.zuruecklegen(paket, heim, ordner=ordner) == []
    assert (heim / "Dokumente/Brief äö.txt").read_text() == "meins"
    assert sorted(p.name for p in (heim / "Dokumente").glob("Brief*")) == ["Brief äö (Windows).txt", "Brief äö.txt"]
    assert (heim / "Bilder/2024/a.jpg").read_bytes() == b"JPG" and (heim / "Von Windows/Projekte/plan.txt").is_file()
    assert (heim / "Dokumente/Lesezeichen Chrome/Bookmarks.json").is_file()
    ini = (heim / ".mozilla/firefox/profiles.ini").read_text()
    assert "Path=von-windows/Profiles/abc.default" in ini and ini.count("Default=1") == 1 and "[Install1]" not in ini
    assert ini.count("Name=Von Windows") == 1 and (heim / ".mozilla/firefox/profiles.ini.vorher").is_file()


def test_beschaedigtes_und_boeses_wird_abgewiesen(windows, tmp_path):
    stick, heim = tmp_path / "stick", tmp_path / "heim"
    stick.mkdir()
    paket, _ = kern.sichern(kern.angebot(windows, windows / "Users/Anna")[:1], stick, name="t")
    m = json.loads((paket / "umzug.json").read_text())
    gut = m["dateien"][0]
    m["dateien"] = [{**gut, "teil": "../../raus.txt"}, {**gut, "pfad": "../../../etc/hostname"},
                    {**gut, "art": "frei:../.."}, {**gut, "art": "unfug"}, {**gut, "sha256": "0" * 64}]
    (paket / "umzug.json").write_text(json.dumps(m))
    assert len(kern.zuruecklegen(paket, heim, ordner=lambda n, e: heim / e)) == 5
    assert not heim.exists() and not (tmp_path / "raus.txt").exists()
    with pytest.raises(kern.Fehler, match="umzug.json"):
        kern.inhalt(tmp_path)
    with pytest.raises(kern.Fehler, match="Ziel liegt"):
        kern.sichern(kern.angebot(windows, windows / "Users/Anna")[:1], windows / "Users/Anna/Documents")


def test_laufwerke_und_nur_lesend():
    from types import SimpleNamespace as E

    aus = json.dumps({"blockdevices": [{"path": "/dev/sda", "children": [
        {"path": "/dev/sda1", "fstype": "ntfs", "size": 5, "label": "Win", "mountpoints": [None], "pkname": "sda"},
        {"path": "/dev/sda2", "fstype": "BitLocker", "size": 5}, {"path": "/dev/sda3", "fstype": "ext4", "size": 5}]}]})
    assert [d["art"] for d in kern.laufwerke(lambda *a, **k: E(stdout=aus))] == ["ntfs", "bitlocker"]
    rufe = []

    def run(b, **k):
        rufe.append(b)
        return E(returncode=0, stdout='s "/run/media/itlab/Windows"\n', stderr="")

    assert kern.einbinden("/dev/sda1", run) == Path("/run/media/itlab/Windows")
    assert rufe[0][-4:] == ["1", "options", "s", "ro"] and rufe[0][6].endswith("/sda1")
    with pytest.raises(kern.Fehler, match="Gerätename"):
        kern.einbinden("/dev/../x;y", run)


def test_mediumgroesse_fat_und_finden(tmp_path):
    assert (kern.medium(1), kern.medium(87e9), kern.medium(480e9), kern.medium(900e9)) == ("16 GB", "128 GB", "1 TB", "1 TB")
    mounts = "x / ext4 rw\ny /run/media/a/MEIN\\040STICK vfat rw\n"
    assert kern.dateisystem(Path("/run/media/a/MEIN STICK/x"), mounts) == "vfat" and kern.dateisystem(Path("/home"), mounts) == "ext4"
    for n, ok in (("Lab-Umzug-2026-01-01", True), ("Lab-Umzug-2026-02-01", True), ("Lab-Umzug-kaputt", False), ("Anderes", True)):
        (tmp_path / n).mkdir()
        if ok:
            (tmp_path / n / "umzug.json").write_text("{}")
    assert [p.name for p in kern.finden([tmp_path, tmp_path / "fehlt"])] == ["Lab-Umzug-2026-02-01", "Lab-Umzug-2026-01-01"]


def test_wechsellaufwerke_nur_usb():
    from types import SimpleNamespace as E

    aus = json.dumps({"blockdevices": [
        {"path": "/dev/sda", "tran": "sata", "children": [{"path": "/dev/sda1", "fstype": "ext4", "mountpoints": [None]}]},
        {"path": "/dev/sdb", "tran": "usb", "children": [{"path": "/dev/sdb1", "fstype": "exfat", "mountpoints": [None]}]},
        {"path": "/dev/sdc1", "fstype": "ext4", "mountpoints": ["/run/media/a/DA"]}]})
    gemountet = []

    def run(b, **k):
        if b[0] == "lsblk":
            return E(stdout=aus)
        gemountet.append(b[6])
        return E(returncode=0, stdout='s "/run/media/a/STICK"', stderr="")

    assert kern.wechsellaufwerke(run) == [Path("/run/media/a/STICK"), Path("/run/media/a/DA")]
    assert len(gemountet) == 1 and gemountet[0].endswith("sdb1")
