"""HomeNet-Selbstupdate ohne Netz und ohne echtes git/pkexec."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "homelab"))
import aktualisieren  # noqa: E402


@pytest.mark.parametrize("fern,neu", [("99.0.0", "99.0.0"), (aktualisieren.VERSION, ""), ("0.0.1", ""), ("", "")])
def test_nur_neuere_versionen(fern, neu):
    aktualisieren._stand = None
    assert aktualisieren.pruefen(lade=lambda: fern)["neu"] == neu


def test_ohne_netz_kein_fehler():
    aktualisieren._stand = None

    def weg():
        raise OSError("kein Netz")
    assert aktualisieren.pruefen(lade=weg)["neu"] == ""


def test_klon_zieht_mit_git_sonst_updater(tmp_path):
    rufe = []

    def run(befehl, **k):
        rufe.append(befehl[0])
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    aktualisieren.einspielen(run=run, klon=tmp_path)
    (tmp_path / ".git").mkdir()
    aktualisieren.einspielen(run=run, klon=tmp_path)
    assert rufe == ["pkexec", "git"]
    with pytest.raises(ValueError):
        aktualisieren.einspielen(run=lambda *a, **k: SimpleNamespace(returncode=1, stdout="", stderr="nein"), klon=tmp_path)
