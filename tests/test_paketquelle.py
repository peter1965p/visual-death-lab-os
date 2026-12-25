"""Paketquelle: Einrichtungsskript (gegen eine Test-pacman.conf, ohne Root), Schlüssel-Fingerabdruck und Paketdefinitionen."""
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
SKRIPT = WURZEL / "overlay/usr/local/bin/itlab-paketquelle-einrichten"
PQ = WURZEL / "paketquelle"


class Einrichten(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.konf = Path(self.tmp.name) / "pacman.conf"
        self.konf.write_text("[options]\nSigLevel = Required\n\n[core]\nInclude = /etc/pacman.d/mirrorlist\n")

    def tearDown(self):
        self.tmp.cleanup()

    def lauf(self, *args, schluessel=None):
        env = {**os.environ, "VD_PAKETQUELLE_TEST": "1", "VD_PACMAN_CONF": str(self.konf), "VD_SCHLUESSELDATEI": str(schluessel or PQ / "visualdeath.asc")}
        return subprocess.run(["bash", str(SKRIPT), *args], capture_output=True, text=True, env=env, timeout=60)

    def test_eintragen_ist_idempotent_und_rueckgaengig(self):
        r = self.lauf()
        self.assertEqual(r.returncode, 0, r.stderr)
        text = self.konf.read_text()
        self.assertEqual(text.count("[visualdeath]"), 1)
        self.assertIn("SigLevel = Required DatabaseRequired", text)
        self.assertIn("Server = https://vd-downloads.paeffgen.workers.dev/repo/$arch", text)
        self.assertTrue(text.index("[core]") < text.index("[visualdeath]"), "unsere Quelle steht hinter den Arch-Quellen")
        self.assertTrue((Path(str(self.konf) + ".vd-sicherung")).exists())
        self.assertEqual(self.lauf().returncode, 0)
        self.assertEqual(self.konf.read_text().count("[visualdeath]"), 1)
        self.assertIn("eingetragen", self.lauf("--status").stdout)
        self.assertEqual(self.lauf("--zurueck").returncode, 0)
        self.assertNotIn("visualdeath", self.konf.read_text())
        self.assertIn("[core]", self.konf.read_text())
        self.assertIn("nicht eingetragen", self.lauf("--status").stdout)

    def test_falscher_schluessel_bricht_ab_ohne_zu_aendern(self):
        vorher = self.konf.read_text()
        fremd = Path(self.tmp.name) / "fremd"
        fremd.mkdir()
        env = {**os.environ, "GNUPGHOME": str(fremd)}
        subprocess.run(["gpg", "--batch", "--passphrase", "", "--quick-generate-key", "Fremd <fremd@example.org>", "ed25519", "sign", "0"], env=env, capture_output=True, timeout=60)
        asc = Path(self.tmp.name) / "fremd.asc"
        asc.write_text(subprocess.run(["gpg", "--armor", "--export"], env=env, capture_output=True, text=True).stdout)
        r = self.lauf(schluessel=asc)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Fingerabdruck", r.stderr)
        self.assertEqual(self.konf.read_text(), vorher)


class Definitionen(unittest.TestCase):
    def test_fingerabdruck_im_skript_passt_zum_oeffentlichen_schluessel(self):
        fpr = (PQ / "schluessel.txt").read_text().strip()
        self.assertRegex(fpr, r"^[0-9A-F]{40}$")
        self.assertIn(f"FPR={fpr} ", SKRIPT.read_text())
        self.assertIn(fpr, (PQ / "pkgbuilds/visualdeath-keyring/visualdeath-trusted").read_text())
        self.assertIn(fpr, (PQ / "pkgbuilds/visualdeath-keyring/visualdeath-keyring.install").read_text())
        gelesen = subprocess.run(["gpg", "--show-keys", "--with-colons", str(PQ / "visualdeath.asc")], capture_output=True, text=True, timeout=30).stdout
        self.assertIn(fpr, gelesen)

    def test_jedes_paket_hat_pflichtfelder(self):
        for pkgbuild in sorted((PQ / "pkgbuilds").glob("*/PKGBUILD")):
            t = pkgbuild.read_text()
            for feld in ("pkgname=", "pkgver=", "pkgrel=", "pkgdesc=", "arch=", "license=", "sha256sums="):
                self.assertIn(feld, t, f"{pkgbuild.parent.name}: {feld} fehlt")
            self.assertTrue(t.count("source=(") == 1)
            self.assertEqual(re.search(r"^pkgname=(\S+)", t, re.M).group(1), pkgbuild.parent.name)


if __name__ == "__main__":
    unittest.main()
