# Visual Death Lab OS – Testprotokoll

## 2026-12-01, Version 0.1 (QEMU/KVM, UEFI, 4 GB RAM, 64-GB-Platte)

| Schritt | Ergebnis | Bild |
|---|---|---|
| ISO startet (systemd-boot) | ok | 01 |
| Live-System: KDE, Lab-OS-Look, Installer öffnet sich | ok | 02 |
| Installer: Region, Platte, Benutzer, Software, Überblick, Rückfrage | ok | 03 |
| Installation „Grundsystem + Visual Death Art“ (ca. 1,6 GB Download) | alle Schritte ok, **Aushängen am Ende fehlgeschlagen** | – |
| Installiertes System: Limine | ok | 04 |
| Anmeldung (COSMIC-Greeter) | ok | 05 |
| KDE mit Lab-OS-Look | ok | 06 |
| Startmenü: SysUpdate, Art, HomeLab (Demo) | ok | – |
| HomeLab-Netzplan im installierten System | ok, „+“-Zeichen fehlten in der Schrift | 07 |

Das installierte System wurde nach händischem Aushängen gestartet (gleiche Befehle wie die Korrektur).

## Gefunden und behoben (noch nicht durch eine zweite volle Installation bestätigt)
1. Fortschrittsbalken blieb beim Download stehen: pacman antwortete auf Deutsch → Motor liest jetzt Englisch und misst den Download.
2. Aushängen schlug fehl: gpg-agent von `pacstrap -K` → wird beendet, notfalls `umount -l`.
3. Bildschirm dunkelte während der Installation ab → Energiesparen im Live-System aus, Installation sperrt Standby.
4. „＋“ ohne Schriftzeichen → normales „+“.

Neu gebaute ISO (15:49): Start im BIOS-Modus und Live-System mit Installer ok.

## Stand 17:20 (ISO neu gebaut)
- Live: Strg+Alt+F3 wirkungslos, Strg+F10 öffnet die Notkonsole (Bild: ok)
- Anmeldebildschirm im Live-System gestartet: IT-Lab-Hintergrund, Orange, deutsches Datum, 24 h (Bild 05).
  Mit dem Live-Benutzer ohne Kennwort meldet er sofort an. Orange kam per Dateikopie in die laufende VM,
  in einer frisch installierten Anlage noch nicht geprüft.
- „Password:“ bleibt englisch (kommt aus der Anmeldeprüfung selbst)
- Dateimanager, Einstellungen, Startmenü: Farben passen (Bilder 08, 09)

ISO von 17:28: Start (UEFI), Installer und Strg+F10 ok. **Die Konsole ist trotz neuem Farbprofil noch standardgrau**, Ursache offen.

## Zweite volle Installation, 2026-12-01 18:00–18:30 (ISO 17:59, noch Name „IT Lab OS“)
Ohne Handgriff durchgelaufen: Download-Fortschritt sichtbar, Aushängen ok, „Fertig“ mit Neustart-Knopf,
Limine → Anmeldung (Lab-Look) → KDE-Desktop. Damit sind die Korrekturen 1 und 2 bestätigt (Bilder 05, 06, 14).

## HomeLab-Dienst gegen echtes Docker und libvirt, 2026-12-01 (Bau-VM, `tests/echt_in_vm.py`)
17 von 17 Prüfungen ok: Netze und Gäste lesen, Verkehr, CPU/RAM, Protokoll, Container und laufende VM umstecken
(auch dauerhaft), Rückgängig, Starten und Stoppen. Oberfläche im Echtbetrieb: Bilder 15, 16.

## Volle Prüfung der ISO von 19:11 (liegt auf Peters Ventoy-Stick), 2026-12-01 20:00
- Installation mit Heim-Lab ohne Handgriff durchgelaufen
- Umzug: im Live-System auf USB gesichert (vorherige ISO + Korrektur), im neuen System beim ersten Anmelden
  automatisch gefunden, alle Dateien und das Firefox-Profil zurückgeholt (Bild 22)
- Docker und libvirt ohne sudo nutzbar, HomeLab im Echtbetrieb (Bild 23), Visual Death Cockpit (Bild 24)
- Nicht geprüft: Start über Ventoy, echte Hardware, WLAN, Secure Boot, Änderungen an Auflösung/Klang
- Kleinigkeit: waagerechter Rollbalken in der Seitenleiste der Zentrale (im Quelltext behoben, nicht in dieser ISO)

## Offen
- Installation nach BIOS-Start, NVIDIA, echte Hardware, WLAN-Einrichtung: ungetestet
- Bereiche Heim-Lab, Entwicklung, Gaming, Office: Paketnamen geprüft, nie installiert
- Visual Death Studio und Route aus dem Installer: ungetestet
- Verschlüsselung, Installation neben Windows, Snapshots: nicht gebaut
- HomeLab: LXC, Netze/Gäste anlegen, Speicher, Konsole, Zugriff von anderen Geräten fehlen; im installierten System noch nicht geprüft
