import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "installer"))
from itlab import katalog, motor  # noqa: E402

GUT = {"sprache": "de_DE", "tastatur": "de", "zeitzone": "Europe/Berlin", "platte": "/dev/vda", "name": "Test Person",
       "benutzer": "test", "rechner": "itlab", "kennwort": "geheim123", "bereiche": ["office"], "programme": []}


def abgelehnt(**anders):
    try:
        motor.pruefen({**GUT, **anders})
    except motor.Abbruch:
        return True
    return False


def test_eingaben():
    assert motor.pruefen(dict(GUT))
    assert abgelehnt(platte="/dev/vda1") and abgelehnt(platte="/dev/vda; rm -rf /") and abgelehnt(platte="../x")
    assert abgelehnt(benutzer="root") and abgelehnt(benutzer="A b") and abgelehnt(rechner="-x")
    assert abgelehnt(name="a:b") and abgelehnt(kennwort="") and abgelehnt(kennwort="lang\nroot:x")
    assert abgelehnt(zeitzone="../../etc") and abgelehnt(bereiche=["x"]) and abgelehnt(programme=["x"])


def test_partitionsnamen():
    assert motor.teil("/dev/sda", 3) == "/dev/sda3" and motor.teil("/dev/nvme0n1", 2) == "/dev/nvme0n1p2"


def test_katalog():
    assert "konsole" not in katalog.GRUND and "limine" in katalog.GRUND
    assert len(katalog.pakete(list(katalog.BEREICHE))) == len(set(katalog.pakete(list(katalog.BEREICHE))))
    for bereiche, programme in katalog.KOMBINATIONEN.values():
        assert set(bereiche) <= set(katalog.BEREICHE) and set(programme) <= set(katalog.EIGENE)


def test_uebernahme_pruefen():
    basis = {"modus": "uebernahme", "platte": "/dev/nvme0n1", "benutzer": "peter", "rechner": "x", "sprache": "de_DE", "tastatur": "de",
             "zeitzone": "Europe/Berlin", "name": "P", "kennwort": "geheim1", "bereiche": [], "programme": [],
             "quelle": {"pfad": "/dev/sdb2", "fs": "btrfs", "subvol": "@", "benutzer": "peter"},
             "uebernahme": {"pakete": ["firefox", "lib32-mesa"], "dienste": ["docker.service"], "daten": ["Dokumente", ".ssh"],
                            "docker": ["vol1"], "vms": [], "sicherung": "/dev/sdc1"}}
    import copy
    assert motor.pruefen(copy.deepcopy(basis))["modus"] == "uebernahme"
    for pfad in ("../etc", "/etc", "a/../../b", "x\ny"):
        schlecht = copy.deepcopy(basis)
        schlecht["uebernahme"]["daten"] = [pfad]
        try:
            motor.pruefen(schlecht)
            raise AssertionError(pfad)
        except motor.Abbruch:
            pass
    for feld, wert in (("pfad", "/dev/sdb2; rm -rf /"), ("fs", "ntfs"), ("subvol", "../x"), ("benutzer", "Peter;")):
        schlecht = copy.deepcopy(basis)
        schlecht["quelle"][feld] = wert
        try:
            motor.pruefen(schlecht)
            raise AssertionError(feld)
        except motor.Abbruch:
            pass
    schlecht = copy.deepcopy(basis)
    schlecht["uebernahme"]["pakete"] = ["ok", "$(boese)"]
    try:
        motor.pruefen(schlecht)
        raise AssertionError("pakete")
    except motor.Abbruch:
        pass
    umbau = {"modus": "umbau", "bereiche": ["office"], "programme": [], "quelle": {"pfad": "/dev/sda2", "fs": "ext4", "subvol": "", "benutzer": "a"},
             "uebernahme": {}}
    try:
        motor.pruefen(copy.deepcopy(umbau))
        raise AssertionError("ohne btrfs")
    except motor.Abbruch:
        pass
    umbau["uebernahme"]["ohne_schnappschuss"] = True
    assert motor.pruefen(umbau)["modus"] == "umbau"
    assert motor.platte_von("/dev/nvme0n1p2") == "/dev/nvme0n1" and motor.platte_von("/dev/sdb3") == "/dev/sdb"


def test_reparatur_pruefen():
    e = {"modus": "reparatur", "bereiche": ["office"], "programme": ["vds"],
         "quelle": {"pfad": "/dev/nvme0n1p3", "fs": "btrfs", "subvol": "@", "benutzer": "peter"}, "uebernahme": {}}
    assert motor.pruefen({**e, "quelle": dict(e["quelle"])})["modus"] == "reparatur"
    for feld, wert in (("pfad", "/dev/sda1; id"), ("subvol", "../@")):
        schlecht = dict(e, quelle={**e["quelle"], feld: wert})
        try:
            motor.pruefen(schlecht)
            raise AssertionError(feld)
        except motor.Abbruch:
            pass


def test_dienste_und_gruppen():
    assert "virtqemud.socket" in motor.dienste_fuer(["heimlab"]) and "libvirtd.socket" not in motor.dienste_fuer(["heimlab"])
    assert motor.gruppen_fuer(["heimlab"]) == ["docker", "libvirt"] and motor.gruppen_fuer(["office"]) == []
    assert motor.dienste_fuer(["entwicklung"]) == ["docker.socket"]


def test_dbstudio_ist_fester_bestandteil():
    assert not {"dbstudio", "art"} & set(katalog.EIGENE) and {"dbstudio", "art"} <= set(katalog.FEST)
    assert motor.pruefen(dict(GUT))["programme"] == ["dbstudio", "art"]
    assert motor.pruefen({**GUT, "programme": ["vds"]})["programme"] == ["dbstudio", "art", "vds"]
    umbau = {"modus": "umbau", "bereiche": [], "programme": ["route"], "quelle": {"pfad": "/dev/sda2", "fs": "btrfs", "subvol": "@", "benutzer": "a"},
             "uebernahme": {}}
    assert motor.pruefen(umbau)["programme"] == ["dbstudio", "art", "route"]
    assert abgelehnt(programme=["dbstudio"]) and abgelehnt(programme=["art"])  # nur über FEST, nicht als frei wählbarer Schlüssel
    assert motor.programm_ordner("dbstudio") == "VisualDeathDBStudio" and motor.programm_ordner("vds") == "visual-death-studio" and motor.programm_ordner("art") == "visual-death-art"
