"""itlab-sofort: neue Releases sofort einspielen – ohne Netz und ohne root, alles mit Attrappen."""
import json
import subprocess
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent


def laden(name="itlab-sofort"):
    raum = {"__name__": name}
    exec(compile((WURZEL / "overlay/usr/local/bin" / name).read_text(), name, "exec"), raum)
    return raum


class Antwort:
    def __init__(self, daten):
        self.daten = json.dumps(daten).encode()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n=-1):
        return self.daten


LISTE = {"repos": {"peter1965p/visual-death-lab-os": {"tag_name": "v0.8.30"}, "peter1965p/auto-update-gui": {"tag_name": "v6.5.1"},
                   "peter1965p/visual-death-mail": {"tag_name": "v0.15.5"}}}


def vorbereiten(tmp_path, monkeypatch, liste=LISTE, alt=None):
    s = laden()
    s["STAND"] = tmp_path / "sofort.json"
    if alt is not None:
        s["STAND"].write_text(json.dumps(alt))
    monkeypatch.setattr(s["urllib"].request, "urlopen", lambda a, *x, **k: Antwort(liste) if a.get_header("User-agent") else (_ for _ in ()).throw(OSError("403")))
    aufrufe = []

    class R:
        returncode = 1
        stdout = json.dumps([{"name": "Mail", "status": "fertig"}])

    def run(befehl, **k):
        aufrufe.append(list(befehl))
        return R()
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(s["os"], "geteuid", lambda: 0)
    s["erster_benutzer"] = lambda: 1000
    s["aktive_updates"] = lambda run=None: False
    return s, aufrufe


def test_liste_wird_gelesen(tmp_path, monkeypatch):
    s, _ = vorbereiten(tmp_path, monkeypatch)
    assert s["liste_holen"]() == {"peter1965p/visual-death-lab-os": "v0.8.30", "peter1965p/auto-update-gui": "v6.5.1", "peter1965p/visual-death-mail": "v0.15.5"}


def test_kaputte_liste_ist_leer(tmp_path, monkeypatch):
    s, _ = vorbereiten(tmp_path, monkeypatch, liste=["x"])
    assert s["liste_holen"]() == {}


def test_nichts_neues_macht_nichts(tmp_path, monkeypatch):
    s, aufrufe = vorbereiten(tmp_path, monkeypatch, alt=s_tags())
    assert s["main"]([]) == 0 and aufrufe == []


def s_tags():
    return {"peter1965p/visual-death-lab-os": "v0.8.30", "peter1965p/auto-update-gui": "v6.5.1", "peter1965p/visual-death-mail": "v0.15.5"}


def test_neues_wird_in_der_richtigen_reihenfolge_eingespielt_und_gemerkt(tmp_path, monkeypatch):
    s, aufrufe = vorbereiten(tmp_path, monkeypatch, alt={**s_tags(), "peter1965p/visual-death-lab-os": "v0.8.29", "peter1965p/auto-update-gui": "v6.5.0"})
    assert s["main"]([]) == 0
    namen = [Path(a[0]).name for a in aufrufe]
    assert namen == ["itlab-aktualisieren", "auto-update-self", "itlab-programme-aktualisieren"]
    assert aufrufe[1][1] == "v6.5.1"
    assert json.loads(s["STAND"].read_text()) == s_tags()


def test_nur_programm_neu_laesst_os_und_sysupdate_in_ruhe(tmp_path, monkeypatch):
    s, aufrufe = vorbereiten(tmp_path, monkeypatch, alt={**s_tags(), "peter1965p/visual-death-mail": "v0.15.4"})
    s["main"]([])
    assert [Path(a[0]).name for a in aufrufe] == ["itlab-programme-aktualisieren"]


def test_laufendes_programm_wird_nicht_gemerkt_und_spaeter_wiederholt(tmp_path, monkeypatch):
    s, aufrufe = vorbereiten(tmp_path, monkeypatch, alt={**s_tags(), "peter1965p/visual-death-mail": "v0.15.4"})
    monkeypatch.setattr(subprocess, "run", lambda b, **k: type("R", (), {"returncode": 0, "stdout": json.dumps([{"name": "Mail", "status": "läuft – später"}])})())
    s["main"]([])
    assert json.loads(s["STAND"].read_text())["peter1965p/visual-death-mail"] == "v0.15.4"  # unverändert, wird wieder versucht


def test_laufendes_systemupdate_wartet(tmp_path, monkeypatch):
    s, aufrufe = vorbereiten(tmp_path, monkeypatch)
    s["aktive_updates"] = lambda run=None: True
    s["main"]([])
    assert aufrufe == [] and not s["STAND"].exists()


def test_nur_pruefen_aendert_nichts(tmp_path, monkeypatch):
    s, aufrufe = vorbereiten(tmp_path, monkeypatch)
    assert s["main"](["--pruefen"]) == 0 and aufrufe == [] and not s["STAND"].exists()


def test_takt_wird_einmalig_eingeschaltet(tmp_path):
    akt = laden("itlab-aktualisieren")
    (tmp_path / "etc/systemd/system").mkdir(parents=True)
    (tmp_path / "etc/systemd/system/itlab-sofort.timer").write_text("[Timer]")
    rufe = []

    def run(b, **k):
        rufe.append(b)
        return type("R", (), {"returncode": 0})()
    assert akt["sofort_sicherstellen"](tmp_path, run) == ["itlab-sofort.timer"]
    assert akt["sofort_sicherstellen"](tmp_path, run) == [] and len(rufe) == 1
    assert rufe[0][:3] == ["systemctl", "--root", str(tmp_path)]


def test_dateien_kommen_per_update_mit():
    akt = laden("itlab-aktualisieren")
    geholt = {str(n) for _, n in akt["dateien"](WURZEL)}
    assert {"usr/local/bin/itlab-sofort", "etc/systemd/system/itlab-sofort.timer", "etc/systemd/system/itlab-sofort.service"} <= geholt
