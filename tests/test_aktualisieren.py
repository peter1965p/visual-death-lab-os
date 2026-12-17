import importlib.machinery
import importlib.util
import json
import tarfile
from pathlib import Path

LAUF = Path(__file__).resolve().parent.parent / "overlay/usr/local/bin/itlab-aktualisieren"
lader = importlib.machinery.SourceFileLoader("aktualisieren", str(LAUF))
spec = importlib.util.spec_from_loader("aktualisieren", lader)
akt = importlib.util.module_from_spec(spec)
lader.exec_module(akt)


def quelle_bauen(tmp: Path, version: str) -> Path:
    q = tmp / f"q-{version}"
    (q / "homelab/web").mkdir(parents=True)
    (q / "homelab/dienst.py").write_text(f"# dienst {version}\n")
    (q / "homelab/web/index.html").write_text(f"<p>{version}</p>")
    (q / "overlay/usr/local/bin").mkdir(parents=True)
    (q / "overlay/usr/local/bin/itlab-test").write_text(f"#!/bin/sh\n# {version}\n")
    (q / "etc").mkdir()
    (q / "etc/passwd").write_text("nicht anfassen")  # liegt außerhalb der Zuordnung
    (q / "homelab/ausserhalb.py").write_text("nicht in der Liste")
    return q


def test_erstes_einspielen_sicherung_und_rechte(tmp_path):
    wurzel = tmp_path / "root"
    (wurzel / "usr/share/itlab/homelab").mkdir(parents=True)
    (wurzel / "usr/share/itlab/homelab/dienst.py").write_text("# alt\n")
    n = akt.anwenden(quelle_bauen(tmp_path, "v2"), wurzel, "abc123")
    assert n == 3
    assert (wurzel / "usr/share/itlab/homelab/dienst.py").read_text() == "# dienst v2\n"
    assert (wurzel / "usr/share/itlab/homelab/web/index.html").read_text() == "<p>v2</p>"
    assert (wurzel / "usr/local/bin/itlab-test").stat().st_mode & 0o777 == 0o755
    assert not (wurzel / "etc/passwd").exists() and not (wurzel / "usr/share/itlab/homelab/ausserhalb.py").exists()
    sicherung = list((wurzel / "var/lib/itlab/sicherung").glob("*.tar.gz"))
    assert len(sicherung) == 1 and "usr/share/itlab/homelab/dienst.py" in tarfile.open(sicherung[0]).getnames()
    assert json.loads((wurzel / "var/lib/itlab/stand.json").read_text())["stand"] == "abc123"


def test_zweites_mal_nichts_zu_tun(tmp_path):
    wurzel, q = tmp_path / "root", quelle_bauen(tmp_path, "v2")
    akt.anwenden(q, wurzel, "a")
    assert akt.anwenden(q, wurzel, "a") == 0 and akt.aenderungen(q, wurzel) == []


def test_nur_geaenderte_dateien(tmp_path):
    wurzel = tmp_path / "root"
    akt.anwenden(quelle_bauen(tmp_path, "v1"), wurzel, "a")
    q2 = quelle_bauen(tmp_path, "v2")
    assert sorted(str(n) for _, n in akt.aenderungen(q2, wurzel)) == [
        "usr/local/bin/itlab-test", "usr/share/itlab/homelab/dienst.py", "usr/share/itlab/homelab/web/index.html"]
    (q2 / "homelab/web/index.html").write_text("<p>v1</p>")
    (q2 / "homelab/dienst.py").write_text("# dienst v1\n")
    (q2 / "overlay/usr/local/bin/itlab-test").write_text("#!/bin/sh\n# v1\n")
    assert akt.aenderungen(q2, wurzel) == []


def test_paketliste_abschnitte_und_pruefung():
    text = """# Kommentar
[immer]
reflector   # mit Kommentar
reflector
-bose
BIG

[wenn libvirt]
virt-viewer
[wenn nichtda]
geheim
[kaputt]
auchnicht
"""
    namen = akt.paketliste(text, lambda n: n == "libvirt")
    assert namen == ["reflector", "virt-viewer"]
    assert akt.paketliste("[wenn x]\na\n[immer]\nb\n", lambda n: False) == ["b"]
    assert akt.paketliste("[immer]\nfoo; rm -rf /\n$(boese)\nok\n", lambda n: True) == ["ok"]


def test_fehlende_pakete_und_unbekannte(tmp_path):
    (tmp_path / "pakete.txt").write_text("[immer]\nda\nfehlt\nnirgends\n")
    fehlt, unbekannt = akt.fehlende_pakete(tmp_path, hat=lambda n: n == "da", kennt=lambda n: n != "nirgends")
    assert fehlt == ["fehlt"] and unbekannt == ["nirgends"]
    assert akt.fehlende_pakete(tmp_path / "leer") == ([], [])


def test_obergrenze_fuer_pakete(tmp_path):
    (tmp_path / "pakete.txt").write_text("[immer]\n" + "\n".join(f"p{i}" for i in range(100)))
    fehlt, _ = akt.fehlende_pakete(tmp_path, hat=lambda n: False, kennt=lambda n: True)
    assert len(fehlt) == akt.MAX_PAKETE


class Lauf:
    def __init__(self):
        self.rufe = []

    def __call__(self, befehl, **k):
        self.rufe.append(befehl)

        class R:
            returncode = 0
        return R()


def test_automatik_wird_nur_beim_ersten_mal_eingeschaltet(tmp_path):
    (tmp_path / "etc/systemd/system").mkdir(parents=True)
    for u in ("auto-update.timer", "itlab-aktualisieren.timer"):
        (tmp_path / "etc/systemd/system" / u).write_text("[Timer]")
    lauf = Lauf()
    assert akt.automatik_sicherstellen(tmp_path, lauf) == ["itlab-aktualisieren.timer", "auto-update.timer"]
    conf = (tmp_path / "etc/auto-update.conf").read_text()
    assert "ENABLED=1" in conf and "MODE=daily" in conf and "TIME=04:00" in conf
    assert "WakeSystem" not in (tmp_path / "etc/systemd/system/auto-update.timer.d/schedule.conf").read_text()
    assert all(b[:3] == ["systemctl", "--root", str(tmp_path)] for b in lauf.rufe)
    assert akt.automatik_sicherstellen(tmp_path, lauf) == [] and len(lauf.rufe) == 2  # beim zweiten Mal nichts mehr


def test_automatik_ueberschreibt_vorhandene_einstellung_nicht(tmp_path):
    (tmp_path / "etc/systemd/system").mkdir(parents=True)
    (tmp_path / "etc/systemd/system/auto-update.timer").write_text("[Timer]")
    (tmp_path / "etc/auto-update.conf").write_text("ENABLED=0\n")
    akt.automatik_sicherstellen(tmp_path, Lauf())
    assert (tmp_path / "etc/auto-update.conf").read_text() == "ENABLED=0\n"


def test_alle_homelab_module_kommen_mit():
    wurzel = Path(__file__).resolve().parents[1]
    skript = (wurzel / "overlay/usr/local/bin/itlab-aktualisieren").read_text()
    raum = {"__name__": "aktualisieren"}
    exec(compile(skript, "itlab-aktualisieren", "exec"), raum)
    geholt = {str(n) for _, n in raum["dateien"](wurzel)}
    for modul in (wurzel / "homelab").glob("*.py"):
        assert f"usr/share/itlab/homelab/{modul.name}" in geholt, modul.name
