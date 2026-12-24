"""itlab-programme-aktualisieren: Version lesen, vergleichen, einspielen, nie ein laufendes Programm anfassen."""
import hashlib
import importlib.machinery
import importlib.util
import io
import subprocess
import tarfile
from pathlib import Path

import pytest

W = Path(__file__).resolve().parent.parent
_l = importlib.machinery.SourceFileLoader("itlab_prog_akt", str(W / "overlay/usr/local/bin/itlab-programme-aktualisieren"))
T = importlib.util.module_from_spec(importlib.util.spec_from_loader("itlab_prog_akt", _l))
_l.exec_module(T)

ART = next(p for p in T.PROGRAMME if p["k"] == "art")
DB = next(p for p in T.PROGRAMME if p["k"] == "dbstudio")
VDS = next(p for p in T.PROGRAMME if p["k"] == "vds")


def python_programm(heim: Path, version="0.3.1") -> Path:
    ort = heim / ART["ordner"]
    (ort / "vda").mkdir(parents=True)
    (ort / "vda/__init__.py").write_text(f'__version__ = "{version}"\n')
    (ort / "venv").mkdir()
    (ort / "venv/bleibt.txt").write_text("meine Umgebung")
    return ort


def release_holen(tag):
    return lambda url: {"tag_name": f"v{tag}"}


def archiv(tmp_dateien: dict) -> bytes:
    puffer = io.BytesIO()
    with tarfile.open(fileobj=puffer, mode="w:gz") as t:
        for name, inhalt in tmp_dateien.items():
            i = tarfile.TarInfo(name)
            i.size = len(inhalt)
            t.addfile(i, io.BytesIO(inhalt))
    return puffer.getvalue()


def test_nummernvergleich():
    assert T.nummer("v0.15.3") > T.nummer("0.9.9") and T.nummer("0.2.8") > T.nummer("0.2.7") and T.nummer("") == ()


def test_version_aus_modul_datei(tmp_path):
    python_programm(tmp_path, "0.3.1")
    assert T.version_lesen(ART, tmp_path) == "0.3.1"


def test_aktuell_aendert_nichts(tmp_path):
    python_programm(tmp_path, "0.3.1")
    e = T.pruefen_eines(ART, tmp_path, "peter", False, holen=release_holen("0.3.1"))
    assert e["status"] == "aktuell" and e["alt"] == "0.3.1"


def test_nicht_installiert_wird_uebersprungen(tmp_path):
    assert T.pruefen_eines(ART, tmp_path, "peter", False, holen=release_holen("9.9.9"))["status"] == "nicht installiert"


def test_nur_pruefen_meldet_neu_ohne_zu_aendern(tmp_path):
    ort = python_programm(tmp_path, "0.3.0")
    e = T.pruefen_eines(ART, tmp_path, "peter", True, holen=release_holen("0.3.1"),
                        paket=lambda *a: pytest.fail("darf nichts einspielen"))
    assert e["status"] == "neu" and e["neu"] == "0.3.1"
    assert "0.3.0" in (ort / "vda/__init__.py").read_text()


def test_laufendes_programm_wird_nicht_angefasst(tmp_path):
    python_programm(tmp_path, "0.3.0")
    e = T.pruefen_eines(ART, tmp_path, "peter", False, holen=release_holen("0.3.1"), ist_aktiv=lambda *a: True,
                        paket=lambda *a: pytest.fail("darf nichts einspielen"))
    assert e["status"] == "läuft – später"


def test_paket_mit_pruefsumme_ersetzt_code_und_laesst_die_umgebung(tmp_path):
    ort = python_programm(tmp_path, "0.3.0")
    neu = archiv({"VisualDeathArt/vda/__init__.py": b'__version__ = "0.3.1"\n', "VisualDeathArt/README.md": b"neu"})
    summe = hashlib.sha256(neu).hexdigest()

    def hole(url, ziel):
        ziel.write_bytes(neu if url.endswith(ART["paket"]) else f"{summe}  {ART['paket']}\n".encode())
    T.paket_einspielen(ART, ort, "0.3.1", hole=hole)
    assert T.version_lesen(ART, tmp_path) == "0.3.1" and (ort / "README.md").read_text() == "neu"
    assert (ort / "venv/bleibt.txt").read_text() == "meine Umgebung"


def test_falsche_pruefsumme_aendert_nichts(tmp_path):
    ort = python_programm(tmp_path, "0.3.0")
    neu = archiv({"VisualDeathArt/vda/__init__.py": b'__version__ = "0.3.1"\n'})

    def hole(url, ziel):
        ziel.write_bytes(neu if url.endswith(ART["paket"]) else f"{'0' * 64}  {ART['paket']}\n".encode())
    with pytest.raises(RuntimeError, match="Prüfsumme"):
        T.paket_einspielen(ART, ort, "0.3.1", hole=hole)
    assert T.version_lesen(ART, tmp_path) == "0.3.0"


def test_fertig_gebautes_programm_wird_ersetzt_mit_rueckfall(tmp_path):
    ort = tmp_path / DB["ordner"]
    ort.mkdir(parents=True)
    (ort / "VisualDeathDBStudio").write_text("alt")
    neu = archiv({"VisualDeathDBStudio/VisualDeathDBStudio": b"neu", "VisualDeathDBStudio/_internal/x": b"1"})
    summe = hashlib.sha256(neu).hexdigest()

    def hole(url, ziel):
        ziel.write_bytes(neu if url.endswith(DB["paket"]) else f"{summe}  {DB['paket']}\n".encode())
    T.paket_einspielen(DB, ort, "0.8.2", hole=hole)
    assert (ort / "VisualDeathDBStudio").read_bytes() == b"neu" and not ort.with_name(ort.name + ".alt").exists()


def test_git_mit_eigenen_aenderungen_wird_nicht_ueberschrieben(tmp_path):
    ort = tmp_path / VDS["ordner"]
    ort.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(ort)], check=True)
    (ort / "a.txt").write_text("1")
    subprocess.run(["git", "-C", str(ort), "add", "."], check=True)
    subprocess.run(["git", "-C", str(ort), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x"], check=True)
    subprocess.run(["git", "-C", str(ort), "tag", "v0.1.0"], check=True)
    (ort / "a.txt").write_text("geändert")
    e = T.pruefen_eines(VDS, tmp_path, "peter", False, holen=release_holen("0.2.0"), ist_aktiv=lambda *a: False)
    assert e["status"].startswith("Fehler") and "eigene Änderungen" in e["status"]
    assert (ort / "a.txt").read_text() == "geändert"


def test_fehler_eines_programms_stoppt_die_anderen_nicht(tmp_path):
    python_programm(tmp_path, "0.3.0")

    def kaputt(url):
        raise OSError("kein Netz")
    alle = T.ergebnisse_fuer(tmp_path, "peter", False, holen=kaputt)
    assert [e["status"] for e in alle if e["k"] == "art"][0].startswith("Fehler")
    assert len(alle) == len(T.PROGRAMME)


def test_ausgabezeile_fuer_sysupdate():
    z = T.zeile({"name": "Visual Death Net", "alt": "0.2.7", "neu": "0.2.8", "status": "fertig"})
    assert z == "[programme] Visual Death Net: 0.2.7 → 0.2.8 · fertig"


def test_neueste_version_kommt_ohne_api_ueber_die_weiterleitung(monkeypatch):
    import urllib.error

    class Opener:
        def open(self, anfrage, timeout=0):
            assert anfrage.full_url == "https://github.com/peter1965p/visual-death-net/releases/latest"
            assert anfrage.get_method() == "HEAD"
            raise urllib.error.HTTPError(anfrage.full_url, 302, "Found", {"Location": "https://github.com/peter1965p/visual-death-net/releases/tag/v0.2.9"}, None)
    monkeypatch.setattr(T.urllib.request, "build_opener", lambda *a: Opener())
    assert T.tag_per_weiterleitung("peter1965p/visual-death-net") == "0.2.9"
    assert "api.github.com" not in T.neueste.__code__.co_consts   # der Standardweg braucht die API nicht


def test_ohne_release_leitet_github_auf_die_release_liste(monkeypatch):
    import urllib.error

    class Opener:
        def open(self, anfrage, timeout=0):
            raise urllib.error.HTTPError(anfrage.full_url, 302, "Found", {"Location": "https://github.com/peter1965p/x/releases"}, None)
    monkeypatch.setattr(T.urllib.request, "build_opener", lambda *a: Opener())
    assert T.tag_per_weiterleitung("peter1965p/x") == ""


def test_zwischenspeicher_gilt_20_minuten_und_nie_mit_fehlern(tmp_path):
    ok = [{"k": "a", "name": "A", "alt": "1", "neu": "1", "status": "aktuell"}]
    T.cache_schreiben(tmp_path, ok)
    assert T.cache_lesen(tmp_path) == ok
    import time
    assert T.cache_lesen(tmp_path, jetzt=time.time() + T.CACHE_SEKUNDEN + 5) is None
    T.cache_schreiben(tmp_path, [{**ok[0], "status": "Fehler: HTTP Error 403: rate limit exceeded"}])
    assert T.cache_lesen(tmp_path) is None          # ein Fehler wird nie festgehalten, die nächste Prüfung fragt neu
    assert T.cache_lesen(tmp_path / "gibt-es-nicht") is None


def test_installer_holt_den_tag_ueber_die_weiterleitung(monkeypatch):
    import sys, urllib.error
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "installer"))
    from itlab import motor

    class Opener:
        def __init__(self, ziel): self.ziel = ziel
        def open(self, anfrage, timeout=0):
            assert "api.github.com" not in anfrage.full_url
            raise urllib.error.HTTPError(anfrage.full_url, 302, "Found", {"Location": self.ziel}, None)
    monkeypatch.setattr(motor.urllib.request, "build_opener", lambda *a: Opener("https://github.com/peter1965p/visual-death-studio/releases/tag/v0.6.5"))
    assert motor.neuester_tag("peter1965p/visual-death-studio") == "v0.6.5"
    monkeypatch.setattr(motor.urllib.request, "build_opener", lambda *a: Opener("https://github.com/peter1965p/x/releases"))
    with pytest.raises(motor.Abbruch):
        motor.neuester_tag("peter1965p/x")
