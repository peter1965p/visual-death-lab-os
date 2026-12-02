# Visual Death Lab OS

Ein eigenes Linux auf Arch-Basis mit eigenem grafischem Installer (PyQt6), KDE Plasma, COSMIC-Anmeldung und dem Heim-Lab.

- **Installer** (`installer/`): grafisch von Anfang bis Ende, Festplattenkarte, Btrfs mit Schnappschüssen, Limine. Erkennt vorhandene Systeme (Windows, Linux), kann Daten und Programme übernehmen, ein System umbauen oder ein abgebrochenes reparieren.
- **Heim-Lab** (`homelab/`): Netzplan, virtuelle Maschinen, Container und Docker.
- **Lab-Zentrale** (`zentrale/`), **Umzug** (`umzug/`), **Overlay** und **Theme**.
- **Bauen** (`build/`): ISO mit archiso in einer Arch-VM (`build/iso.sh`), Testlauf in QEMU (`build/test-vm.py`).
- **Doku** (`docs/`): Pflichtenheft, Testprotokoll und die Anleitung „Betriebssystem selbst bauen“.

Tests: `python -m pytest tests -q`

Die ISO (ca. 2,4 GB) liegt nicht im Repo; sie entsteht mit `build/iso.sh`.
