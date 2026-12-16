import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "homelab"))
import dienst  # noqa: E402
import pruefen  # noqa: E402

OK = "4 packets transmitted, 4 received, 0% packet loss, time 750ms\nrtt min/avg/max/mdev = 0.247/0.367/0.465/0.080 ms\n"
TEIL = "4 packets transmitted, 3 received, 25% packet loss, time 750ms\nrtt min/avg/max/mdev = 1.0/2.0/3.0/0.1 ms\n"
TOT = "4 packets transmitted, 0 received, 100% packet loss, time 3000ms\n"


class R:
    def __init__(self, text):
        self.stdout = text


def test_lesen_ergebnis():
    assert pruefen.lesen(OK) == {"ok": True, "verlust": 0, "min": 0.247, "avg": 0.367, "max": 0.465}
    assert pruefen.lesen(TEIL)["verlust"] == 25 and pruefen.lesen(TEIL)["ok"]
    assert pruefen.lesen(TOT) == {"ok": False, "verlust": 100, "min": None, "avg": None, "max": None}
    assert pruefen.lesen("")["ok"] is False  # Zeitüberschreitung / keine Ausgabe


def test_ping_nur_bekannte_private_adressen_und_fester_aufruf():
    aufrufe = []

    def run(befehl, **kw):
        aufrufe.append(befehl)
        return R(OK)
    erlaubt = {"192.168.178.44", "192.168.178.1"}
    r = pruefen.ping("192.168.178.44", erlaubt, run)
    assert r["ok"] and r["ip"] == "192.168.178.44" and aufrufe[0][:2] == ["ping", "-n"] and aufrufe[0][-1] == "192.168.178.44" and len(aufrufe) == 1
    for schlecht in ("8.8.8.8", "127.0.0.1", "192.168.178.99", "x", "", None, "192.168.178.44; rm -rf /", "-f"):
        with pytest.raises(ValueError):
            pruefen.ping(schlecht, erlaubt, run)
    assert len(aufrufe) == 1  # bei abgelehnten Adressen wird nichts ausgeführt


def test_alle_pingt_jede_adresse_einmal():
    antworten = {"192.168.178.44": OK, "192.168.178.47": TOT}
    erlaubt = set(antworten)

    def run(befehl, **kw):
        return R(antworten[befehl[-1]])
    r = pruefen.alle(["192.168.178.44", "192.168.178.47", "192.168.178.44"], erlaubt, run)
    assert r == {"192.168.178.44": {"ok": True, "ms": 0.367}, "192.168.178.47": {"ok": False, "ms": None}}


def test_lab_pingt_nur_was_in_der_karte_steht():
    class L(dienst.Lab):
        def __init__(self):
            pass

        def stand(self):
            return {"knoten": [{"ip": "192.168.178.44"}, {"ip": ""}], "netze": [{"router": {"ip": "192.168.178.1", "weitere": ["192.168.178.201"]}}]}
    lab = L()
    assert lab._bekannte_adressen() == {"192.168.178.44", "192.168.178.1", "192.168.178.201"}
    with pytest.raises(ValueError):
        lab.ping("192.168.178.77")
