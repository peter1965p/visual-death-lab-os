import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "homelab"))
import dienst  # noqa: E402


class Motor:
    def __init__(self, art, scheitert=()):
        self.netz, self.rufe, self.scheitert, self.art, self.bytes = {"a": "n1", "b": "n1"}, [], scheitert, art, 0

    def lesen(self):
        netze = [{"id": f"{self.art}:{n}", "name": n, "sub": ""} for n in ("n1", "n2")]
        return netze, [{"id": f"{self.art}:{k}", "name": k, "netz": f"{self.art}:{v}" if v else None, "weitere": [],
                        "fest": False} for k, v in self.netz.items()]

    def zaehler(self):
        self.bytes += 1_000_000
        return {f"{self.art}:a": (self.bytes, 0)}

    def umstecken(self, name, von, nach):
        if name in self.scheitert:
            raise dienst.Fehler("kaputt")
        self.rufe.append((name, von, nach))
        self.netz[name] = nach


def lab(**k):
    return dienst.Lab({"docker": Motor("docker", **k), "virt": Motor("virt")})


def schritt(name, nach="docker:n2", von="docker:n1"):
    return {"id": f"docker:{name}", "von": von, "nach": nach}


def test_anwenden_und_zurueck():
    l = lab()
    assert l.anwenden([schritt("a")]) == 1 and l.motoren["docker"].netz["a"] == "n2"
    l.zurueck()
    assert l.motoren["docker"].netz["a"] == "n1" and not l.verlauf


@pytest.mark.parametrize("schlecht", [
    [], None, [{"id": "docker:gibtsnicht", "von": None, "nach": None}], [schritt("a", "virt:n2")],
    [schritt("a", "docker:fremd")], [schritt("a", von="docker:n2")], [schritt("a"), schritt("a")], ["x"]])
def test_ablehnen_ohne_etwas_anzufassen(schlecht):
    l = lab()
    with pytest.raises(dienst.Fehler):
        l.anwenden(schlecht)
    assert not l.motoren["docker"].rufe


def test_teilfehler_bleibt_rueckgaengig_machbar():
    l = lab(scheitert=("b",))
    with pytest.raises(dienst.Fehler):
        l.anwenden([schritt("a"), schritt("b")])
    l.zurueck()
    assert l.motoren["docker"].netz == {"a": "n1", "b": "n1"}


def test_docker_trennt_nichts_wenn_trennen_scheitert():
    rufe = []

    def run(*b):
        rufe.append(b[2:])
        if b[2] == "disconnect" and b[3] == "alt":
            raise dienst.Fehler("nein")
        return ""

    with pytest.raises(dienst.Fehler):
        dienst.Docker(run).umstecken("web", "alt", "neu")
    assert rufe == [("connect", "neu", "web"), ("disconnect", "alt", "web"), ("disconnect", "neu", "web")]


def test_verkehr_in_mbit():
    l, zeit = lab(), iter([0, 0, 2, 2])
    l.verkehr(lambda: next(zeit))
    assert l.verkehr(lambda: next(zeit))["docker:a"]["rx"] == 4.0


def test_groessen_und_aktionen_nur_fuer_vorhandene():
    assert dienst.groesse("1.5GiB") == 1610612736 and dienst.groesse("12kB") == 12000 and dienst.groesse("") == 0
    assert dienst.prozent("3.25%") == 3.25 and dienst.prozent(None) is None
    l = lab()
    getan = []
    for m in l.motoren.values():
        m.aktionen, m.aktion = {"start": ()}, lambda n, a: getan.append((n, a))
    l.aktion("docker:a", "start")
    for kennung, aktion in (("docker:-rf", "start"), ("docker:a", "rm"), (None, "start")):
        with pytest.raises(dienst.Fehler):
            l.aktion(kennung, aktion)
    assert getan == [("a", "start")]
    assert dienst.rechner()["ram_max"] > 0


def test_schnittstelle_nur_mit_token():
    server, adresse = dienst.starten()
    basis, token = adresse.split("/index.html#")

    def hole(kopf):
        try:
            with urllib.request.urlopen(urllib.request.Request(basis + "/api/stand", headers=kopf), timeout=30) as a:
                return a.status, json.load(a)
        except urllib.error.HTTPError as e:
            return e.code, None

    assert hole({})[0] == 403 and hole({"X-HomeLab-Token": "falsch"})[0] == 403
    assert hole({"X-HomeLab-Token": token, "Host": "boese.example"})[0] == 403
    with urllib.request.urlopen(basis + "/index.html", timeout=10) as a:
        assert token.encode() not in a.read()
    server.shutdown()
