"""Startmedium-Erkennung und Geräteklassen (ohne Oberfläche, lsblk wird nachgebaut)."""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "installer"))
from itlab import geraete  # noqa: E402


def startmedium_aus(daten, monkeypatch):
    """Dieselbe Logik wie in oberflaeche.startmedium, aber ohne PyQt: wird hier nur über lsblk-Struktur geprüft."""
    import importlib.util
    pytest = __import__("pytest")
    try:
        from PyQt6 import QtWidgets  # noqa: F401
    except ImportError:
        pytest.skip("PyQt6 fehlt")
    from itlab import oberflaeche

    class R:
        returncode = 0

        def __init__(self, out):
            self.stdout = out

    monkeypatch.setattr(subprocess, "run", lambda cmd, **k: R(json.dumps(daten) if cmd[0] == "lsblk" and "-J" in cmd else ""))
    return oberflaeche.startmedium()


def test_startmedium_baum_und_liste(monkeypatch):
    baum = {"blockdevices": [{"path": "/dev/sda", "label": None, "type": "disk", "pkname": None, "children": [
        {"path": "/dev/sda1", "label": "Ventoy", "type": "part", "pkname": "sda"},
        {"path": "/dev/sda2", "label": "VTOYEFI", "type": "part", "pkname": "sda"}]}]}
    assert startmedium_aus(baum, monkeypatch) == {"/dev/sda"}
    flach = {"blockdevices": [{"path": "/dev/sda", "label": None, "type": "disk", "pkname": None},
                              {"path": "/dev/sda1", "label": "Ventoy", "type": "part", "pkname": "sda"}]}
    assert startmedium_aus(flach, monkeypatch) == {"/dev/sda"}


def test_arten():
    assert geraete.art_der_platte("nvme", False, False) == "nvme"
    assert geraete.art_der_platte("sata", True, False) == "hdd"
    assert geraete.art_der_platte("sata", False, False) == "ssd"
    assert geraete.art_der_platte("usb", True, True) == "stick"
    assert geraete.usb_art(9, "USB2.0 Hub", set()) == "hub"
    assert geraete.usb_art(0, "Jabra Link 390", {1, 3}) == "audio"
    assert geraete.usb_art(0, "Wireless Receiver", {3}) == "tastatur"
    assert geraete.usb_art(0, "USB Optical Mouse", {3}) == "maus"
    assert geraete.usb_art(0, "DataTraveler", {8}) == "stick"
