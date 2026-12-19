#!/usr/bin/env python3
"""Visual Death Cockpit als Fenster."""
import sys
from pathlib import Path

from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QIcon
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dienst  # noqa: E402

app = QApplication(sys.argv)
app.setApplicationName("Visual Death Cockpit")
app.setDesktopFileName("itlab-zentrale")
zentrale = dienst.Zentrale()
server, adresse = dienst.starten(zentrale=zentrale)
app.aboutToQuit.connect(zentrale._zurueckstellen)  # unbestätigte Bildschirmänderung nie stehen lassen
fenster = QWebEngineView()
fenster.setWindowTitle("Visual Death Cockpit")
fenster.setWindowIcon(QIcon("/usr/share/itlab/icon.png"))
fenster.resize(1500, 920)
fenster.load(QUrl(adresse))
fenster.show()
sys.exit(app.exec())
