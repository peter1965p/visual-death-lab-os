# Visual Death Lab OS – Pflichtenheft

Stand 2026-12-01. Vorgaben kommen von Peter; nichts wird ohne Vorgabe dazuerfunden.

## Vorgaben vom 2026-12-01
- Basis: **nur Arch**
- **Eigener Installer**: Grundsystem und Softwareauswahl in einem
- Softwareauswahl nach Bereichen sortiert: Heim-Lab, Entwicklung, Gaming, Office, dazu Kombinationen
- **Grafisch von Anfang an**, im Live-System und bei der Installation **keine Konsole**
- Peters eigene Software ist dabei
- **Heim-Lab ist eine eigene Entwicklung, kein Proxmox**
- Heim-Lab-Bedienung: **Browser und Desktop-Programm**; **Docker** gehört dazu
- **Style wie DB Studio** (HomeLab, Installer, Desktop). Vorlage `~/Dev/db-studio/dbstudio/ui/theme.py`,
  dunkel: Hintergrund #1a1c22, Karten #252833, Rand #383b47, Orange #f5a623, Blau #5aa0e6, Neongrün #39ff14 nur für NEU
- **Aufbau wie `vorlagen/style-db-studio.png`**: Seitenleiste mit Logo und Gruppen (aktiver Punkt orange hinterlegt),
  Karte zur aktiven Verbindung unten links mit orangem Streifen, Hell/Dunkel-Schalter und Version darunter;
  oben Titel mit Hilfezeile, Status-Pille rechts; Knopfleiste mit Umriss-Knöpfen (orange = Hauptaktion, blau = Vorschlag);
  große Arbeitsfläche mit Legende, Zoomleiste und Übersichtskarte
- Heim-Lab als **visueller Netzplan**: Karten verschieben bzw. umstecken ändert die echte Verbindung
  Erst Vorschau (gestrichelt, mit Folgen), dann „Anwenden“; mit Rückgängig
- Standard-App für Updates und Installationen: **Visual Death SysUpdate** (früher Auto Update GUI)

## Vom 2026-11-29 (noch zu bestätigen)
- KDE Plasma, Limine, COSMIC-Greeter
- Päffgen-IT-Logo, Farben Blau + Orange, Neongrün nur für „NEU“
- Look und Paketauswahl wie auf Peters Rechner, nie persönliche Daten oder Secrets
- Spaßprojekt mit sauberer Dokumentation (Bewerbungen), derzeit kein Verkauf

## Entschieden am 2026-12-01
- Desktop: **nur KDE Plasma**, Anmeldung mit **COSMIC-Greeter** (keine COSMIC-Sitzung)
- Live-System ohne Textkonsolen, Notkonsole mit **Strg+F10**

## Neue Wünsche vom 2026-12-01 abends (noch nicht gebaut)
- **Migration von CachyOS nach IT Lab** (Vorschlag: Umbau im laufenden System mit Schnappschuss; Tests nur in einer CachyOS-VM)
- **Dieselben Eigenschaften wie CachyOS, nah an der Hardware** (Vorschlag: CachyOS-Paketquellen x86-64-v3/v4, Kernel,
  Einstellungen, Hardwareerkennung, Schnappschüsse im Limine-Menü; vorher Nutzungsbedingungen prüfen)

- Shell: **Bash mit Design** (Orange/Blau), **kein Fish**

## Offen
- Welche eigenen Programme ab Werk, welche nur zur Auswahl
- Programme je Bereich
- Festplatte: ganze Platte / neben Windows / manuell; Dateisystem, Verschlüsselung, Snapshots
- Terminal im fertig installierten System
- Grafiktreiber (NVIDIA/AMD/Intel)

## Bau
- ISO wird in einer Bau-VM gebaut (`~/Dev/vm/itlab-build`, offizielles Arch-Cloud-Image, Prüfsumme geprüft)

## Neuer Wunsch vom 2026-12-02: vorhandenes System erkennen und übernehmen (noch nicht gebaut)
- Der Installer erkennt **selbst, welches Betriebssystem** auf den Platten ist (Windows, Linux-Ableger) und zeigt es auf der Plattenkarte
- Bei Linux: **ermitteln, was installiert ist**, und es **mit überschaubaren Änderungen übernehmen**, wo nötig angepasst
- Vorschlag in Stufen: 1 Erkennung (nur lesen: `os-release`, Windows-Ordner) und Anzeige an der Platte;
  2 Inventar und **Vorschau** (übernommen / ersetzt / nicht verfügbar, je mit Schalter);
  3 Übernahme auf frischer Installation (Pakete, Einstellungen, Home, Docker/VMs, SSH-Schlüssel – nach Sicherung wie beim Windows-Umzug);
  4 Umbau im laufenden System nur für Arch-Ableger (CachyOS) und erst nach VM-Test mit btrfs-Schnappschuss
- Arch-Ableger werden 1:1 abgebildet; andere Familien (Debian/Ubuntu/Fedora) nur über eine Zuordnungstabelle der Paketnamen, Lücken werden angezeigt
