#!/usr/bin/env python3
"""HomeNet als Desktop-Programm: dieselbe Oberfläche wie im Browser, im eigenen Fenster."""
import os
import sys
from pathlib import Path

try:
    from PyQt6.QtCore import QUrl
    from PyQt6.QtGui import QIcon
    from PyQt6.QtWebEngineWidgets import QWebEngineView
    from PyQt6.QtWidgets import QApplication
except ImportError:
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QIcon
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QApplication

ORDNER = Path(__file__).resolve().parent
WEB = ORDNER / "web"
sys.path.insert(0, str(ORDNER))
import dienst  # noqa: E402
app = QApplication(sys.argv)
app.setApplicationName("Visual Death HomeNet")
app.setDesktopFileName("visual-death-homelab")
fenster = QWebEngineView()
fenster.setWindowTitle("Visual Death HomeNet")
fenster.setWindowIcon(QIcon(str(WEB / "icon.png")))
fenster.resize(1500, 900)
if "--demo" in sys.argv:
    fenster.load(QUrl.fromLocalFile(str(WEB / "index.html")))
else:
    server, adresse = dienst.starten()
    dienst.NEUSTART = lambda: os.execv(sys.executable, [sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]])
    fenster.load(QUrl(adresse))
fenster.show()
sys.exit(app.exec())
