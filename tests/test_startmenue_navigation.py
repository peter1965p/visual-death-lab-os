"""Tastaturnavigation des Startmenüs: die JS-Funktionen aus main.qml laufen mit Attrappen in node (ohne Plasma, ohne Bildschirm)."""
import shutil
import subprocess
import unittest
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
QML = WURZEL / "overlay/usr/share/plasma/plasmoids/eu.visualdeath.start/contents/ui/main.qml"


class StartmenueNavigation(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_pfeiltasten_wandern_durch_raster_und_bereiche(self):
        r = subprocess.run(["node", str(Path(__file__).with_name("startmenue_navigation.js")), str(QML)], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("0 Fehler", r.stdout)

    @unittest.skipUnless(Path("/usr/lib/qt6/bin/qmllint").exists(), "qmllint fehlt")
    def test_qml_ist_syntaktisch_in_ordnung(self):
        r = subprocess.run(["/usr/lib/qt6/bin/qmllint", str(QML)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout[-800:] + r.stderr[-800:])


if __name__ == "__main__":
    unittest.main()
