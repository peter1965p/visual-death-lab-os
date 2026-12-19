<p align="center"><img src="docs/header-v2.jpg" width="100%" alt="Ein Pinguin mit Brille und Kapuzenpulli bastelt in seiner Werkstatt, auf dem Monitor der Installer von Visual Death Lab OS"></p>

# Visual Death Lab OS

![Installer der ISO, gestartet in QEMU](docs/screenshots/installer-qemu.png)

*English:* Visual Death Lab OS is an Arch-based Linux distribution with its own graphical installer (PyQt6), KDE Plasma and a home-lab toolset (virtual machines, containers, network plan). It is in beta. The ISO is not offered as a download; build it from this repository and try it in QEMU. Documentation is in German.

## In QEMU ausprobieren

Braucht `qemu-full` und `edk2-ovmf` (Arch) sowie die gebaute ISO unter `out/` (siehe unten). Die virtuelle Platte ist eine eigene Datei, der echte Rechner bleibt unberührt.

```bash
qemu-img create -f qcow2 testplatte.qcow2 60G
cp /usr/share/edk2/x64/OVMF_VARS.4m.fd vars.fd
qemu-system-x86_64 -enable-kvm -cpu host -smp 3 -m 4096 -device virtio-vga \
  -drive if=pflash,format=raw,readonly=on,file=/usr/share/edk2/x64/OVMF_CODE.4m.fd \
  -drive if=pflash,format=raw,file=vars.fd \
  -drive file=testplatte.qcow2,if=virtio -nic user,model=virtio-net-pci \
  -cdrom out/visual-death-lab-os-0.1.iso -boot d
```

Ferngesteuert, ohne Fenster (für Tests): `build/test-vm.py`.

## ISO: Download und Prüfsumme

Die **Releases** enthalten den Quelltext (Installer, Visual Death Cockpit, HomeLab mit Geräteerkennung, Umzug, Overlay). Die **ISO** (ca. 2,4 GB) liegt nicht dabei, sie ist größer als die 2 GiB, die GitHub je Release-Datei erlaubt. Sie entsteht mit `build/iso.sh` in einer Arch-Bau-VM (`build/vm.sh start`, erwartet ein Arch-Cloud-Image unter `~/Dev/vm/itlab-build/Arch.qcow2`). Das Skript vergleicht die SHA256 der ISO in der VM mit der abgeholten Datei. Selbst prüfen: `sha256sum out/visual-death-lab-os-0.1.iso`.

## Bestandteile

Ein eigenes Linux auf Arch-Basis mit eigenem grafischem Installer (PyQt6), KDE Plasma, COSMIC-Anmeldung und dem Heim-Lab.

- **Installer** (`installer/`): grafisch von Anfang bis Ende, Festplattenkarte, Btrfs mit Schnappschüssen, Limine. Erkennt vorhandene Systeme (Windows, Linux), kann Daten und Programme übernehmen, ein System umbauen oder ein abgebrochenes reparieren.
- **Heim-Lab** (`homelab/`): Netzplan mit **Geräteerkennung** (Router, dieser Rechner, Rechner, Drucker, Handys und Gäste im Heimnetz, nur passiv und lesend), virtuelle Maschinen, Container und Docker, **Speicher & Sicherung** (Platten, Belegung, Docker-Platz, Alter der Sicherungen), **Firewall** (Schutz, offene Ports, Ein/Aus per polkit) und **Einstellungen**.
- **Visual Death Cockpit** (`zentrale/`), **Umzug** (`umzug/`), **Overlay** und **Theme**.
- **Bauen** (`build/`): ISO mit archiso in einer Arch-VM (`build/iso.sh`), Testlauf in QEMU (`build/test-vm.py`).
- **Doku** (`docs/`): Pflichtenheft, Testprotokoll und die Anleitung „Betriebssystem selbst bauen“.

Tests: `python -m pytest tests -q`

## Lizenz

MIT (siehe `LICENSE`) für den Code in diesem Repository. Die in der ISO enthaltenen Pakete stehen unter ihren eigenen Lizenzen.
