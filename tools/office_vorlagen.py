#!/usr/bin/env python3
"""Erzeugt die Standardvorlagen für Visual Death Office (Schrift Carlito statt Liberation, Größe 11 in Writer und Calc).

LibreOffice nimmt für neue Dokumente `standard.ott` (Writer), `standard.ots` (Calc), `standard.otp` (Impress) aus dem Benutzerordner
`~/.config/libreoffice/4/user/template/`. `itlab-office-look` kopiert die hier erzeugten Dateien dorthin.

Aufruf:  python3 tools/office_vorlagen.py [Zielordner]      (Standard: overlay/usr/share/itlab/office)
Braucht LibreOffice und die Schrift Carlito; startet eine eigene, unsichtbare Instanz mit Wegwerf-Profil und beendet sie wieder."""
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SCHRIFT = "Carlito"
ALT = ("Liberation Sans", "Liberation Serif")
PORT = 2002 + os.getpid() % 500


def pv(uno, name, wert):
    p = uno.createUnoStruct("com.sun.star.beans.PropertyValue")
    p.Name, p.Value = name, wert
    return p


def umschreiben(doc, groesse: float | None = None):
    """Alle Formatvorlagen, die Liberation benutzen, auf Carlito setzen (Writer-Standard zusätzlich auf Größe 11)."""
    familien = doc.StyleFamilies
    for fn in familien.ElementNames:
        fam = familien.getByName(fn)
        for sn in fam.ElementNames:
            st = fam.getByName(sn)
            try:
                if st.CharFontName in ALT:
                    st.CharFontName = SCHRIFT
                if groesse and sn in ("Standard", "Default Paragraph Style", "Default Style", "Default") and st.CharHeight != groesse:
                    st.CharHeight = groesse
            except Exception:  # noqa: BLE001 – nicht jede Vorlage hat Schrifteigenschaften
                pass


def main():
    ziel = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "overlay/usr/share/itlab/office")
    ziel.mkdir(parents=True, exist_ok=True)
    import uno  # kommt mit LibreOffice (python-uno)
    tmp = Path(tempfile.mkdtemp(prefix="vd-office-"))
    prozess = subprocess.Popen(["soffice", f"-env:UserInstallation=file://{tmp}/profil", "--headless", "--norestore", "--nologo",
                                f"--accept=socket,host=localhost,port={PORT};urp;"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        lokal = uno.getComponentContext()
        aufloeser = lokal.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", lokal)
        for _ in range(60):
            try:
                ctx = aufloeser.resolve(f"uno:socket,host=localhost,port={PORT};urp;StarOffice.ComponentContext")
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.5)
        else:
            sys.exit("LibreOffice antwortet nicht.")
        desktop = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
        for fabrik, dateiname, filter_, groesse in (("swriter", "standard.ott", "writer8_template", 11),
                                                    ("scalc", "standard.ots", "calc8_template", 11),
                                                    ("simpress", "standard.otp", "impress8_template", None)):
            doc = desktop.loadComponentFromURL(f"private:factory/{fabrik}", "_blank", 0, (pv(uno, "Hidden", True),))
            umschreiben(doc, groesse)
            doc.storeToURL((ziel / dateiname).resolve().as_uri(), (pv(uno, "FilterName", filter_),))
            doc.close(True)
            print("geschrieben:", ziel / dateiname)
    finally:
        prozess.terminate()
        try:
            prozess.wait(15)
        except subprocess.TimeoutExpired:
            prozess.kill()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
