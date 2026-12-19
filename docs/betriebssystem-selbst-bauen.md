# Ein eigenes Betriebssystem bauen – am Beispiel Visual Death Lab OS

Stand 2026-12-02. Diese Anleitung beschreibt, wie ein eigenes Linux-Betriebssystem mit eigenem Installer entsteht, so wie es
bei Visual Death Lab OS gemacht wurde. Alles, was hier als „getestet“ steht, wurde in einer virtuellen Maschine oder auf echter
Hardware ausgeführt. Was nicht getestet ist, steht im Kapitel 12.

---

## 1. Was „eigenes Betriebssystem“ heißt

Es gibt drei Wege, und sie unterscheiden sich um Größenordnungen im Aufwand:

| Weg | Was man schreibt | Aufwand | Beispiel |
|---|---|---|---|
| **A. Kernel und Userland von Null** | Bootloader, Kernel, Treiber, Dateisystem, Shell | viele Personenjahre | Linux, Redox, SerenityOS |
| **B. Eigene Distribution** | Paketauswahl, Installer, Look, Standardprogramme, Aktualisierung | Wochen bis Monate | Arch-Ableger wie CachyOS, EndeavourOS |
| **C. Angepasste Installation** | nur Einstellungen und Skripte auf einem fertigen System | Tage | Dotfiles, Ansible |

Visual Death Lab OS ist **Weg B**: Der Kernel, die Treiber, der Paketmanager und der Desktop kommen von Arch Linux und KDE.
Neu geschrieben sind der Installer, die Plattenwahl, der Windows-Umzug, das HomeLab, das Visual Death Cockpit, der Look und die
Zusammenstellung. Das ist ehrlich gesagt der übliche Weg: Auch große „eigene“ Systeme sind Distributionen.

**Wer Weg A gehen will**, startet besser mit einem Lehrprojekt (xv6, „Writing an OS in Rust“, OSDev-Wiki), nicht mit einem
Produkt.

---

## 2. Architektur im Überblick

```
        ┌────────────────────────────── ISO-Datei (archiso) ──────────────────────────────┐
Stick ─►│ Bootloader (UEFI: systemd-boot, BIOS: syslinux) → Kernel + initramfs             │
        │   └► squashfs mit dem Live-System: KDE Plasma, Installer, eigene Programme       │
        └─────────────────────────────────────────────────────────────────────────────────┘
                                   │ „Installieren“
                                   ▼
   Installer (PyQt6, läuft als normaler Benutzer)  ──JSON──►  Motor (Python, läuft als root)
                                                              ├─ Platte aufteilen (GPT, EFI, btrfs)
                                                              ├─ pacstrap: Pakete laden und installieren
                                                              ├─ Einstellungen, Benutzer, Look
                                                              └─ Bootloader (Limine)
                                   ▼
   Installiertes System: Arch + KDE Plasma + COSMIC-Anmeldebild + eigene Programme
```

Zwei Bauteile sind wichtig und bewusst getrennt:

1. **Das Live-Medium** (die ISO) – ein komprimiertes, schreibgeschütztes System, das im Arbeitsspeicher läuft.
2. **Das installierte System** – wird vom Installer frisch auf die Platte geschrieben, aus den Paketquellen, nicht aus der ISO.

Dass die Pakete aus dem Netz kommen, hält die ISO klein und das System aktuell. Der Preis: Die Installation braucht Internet
und dauert je nach Leitung und Paketauswahl eine halbe bis eine Stunde.

---

## 3. Werkzeuge

| Werkzeug | Wofür |
|---|---|
| **archiso / mkarchiso** | baut aus einem „Profil“ (Ordner) die bootfähige ISO |
| **QEMU/KVM** | Test- und Bau-VM, damit nichts auf dem Arbeitsrechner angefasst wird |
| **pacstrap, arch-chroot, genfstab** | Grundsystem auf eine Platte schreiben und darin arbeiten |
| **Limine** | Bootloader des installierten Systems (UEFI und BIOS) |
| **PyQt6** | grafischer Installer |
| **Ventoy** | Test-Stick, auf den man ISO-Dateien einfach kopiert |

Gebaut wird **nicht** auf dem eigenen Rechner, sondern in einer Arch-VM. Grund: `mkarchiso` braucht root, und die VM lässt sich
wegwerfen. Bei Visual Death Lab OS läuft sie aus einem Arch-Cloud-Image mit Nutzer-Netzwerk (SSH nur auf 127.0.0.1), ganz ohne
root-Rechte auf dem Wirt (`build/vm.sh`).

---

## 4. Schritt für Schritt

### Schritt 1: Das Profil

Ein archiso-Profil ist ein Ordner:

```
profil/
├── profiledef.sh        Name, Label, Bootmodi, Dateirechte
├── packages.x86_64      Paketliste des Live-Systems
├── pacman.conf          Paketquellen (hier mit multilib für Spiele)
├── airootfs/            Dateien, die 1:1 ins Live-System kommen (/etc, /usr, …)
├── efiboot/ , syslinux/ Bootmenüs für UEFI und BIOS
```

Praktisch: Man kopiert das Profil `releng` aus `/usr/share/archiso/configs/` und ändert es. Bei uns macht das
`build/in-vm.sh` automatisch, damit der Bau reproduzierbar bleibt.

Wichtig in `profiledef.sh`:
- `iso_label` – der Name des Datenträgers (bei uns `ITLAB_JJJJMM`). Der Installer erkennt daran sein eigenes Startmedium.
- `bootmodes=('bios.syslinux' 'uefi.systemd-boot')` – beide Wege, sonst bootet die ISO auf alten oder neuen Rechnern nicht.
- `airootfs_image_tool_options` – squashfs mit zstd; kleiner und schneller als der Standard.
- `file_permissions` – ausführbare Skripte müssen hier eingetragen sein, sonst sind sie im Live-System nicht startbar.

### Schritt 2: Das Live-System

Das Live-System ist ein vollständiges Linux, das ohne Anmeldung startet:

- Benutzer `itlab` mit Sudo ohne Kennwort (nur Live!), automatische Anmeldung über `greetd`.
- Kein Textkonsolen-Login: Wer den Installer sieht, soll **nie** eine Konsole brauchen. Für den Notfall gibt es **Strg+F10**
  (öffnet ein Konsolenfenster im Look des Systems).
- Bildschirm darf nicht dunkel werden oder in den Ruhezustand gehen (sonst „hängt“ eine lange Installation scheinbar).
- Eine **Polkit-Regel** erlaubt dem Live-Benutzer, Datenträger einzuhängen (nötig für den Windows-Umzug).
- NetworkManager und Bluetooth sind aktiv, damit WLAN in der Leiste eingerichtet werden kann.

### Schritt 3: Der Installer (zwei Teile)

**Oberfläche** (`installer/itlab/oberflaeche.py`) – läuft als normaler Benutzer. Seiten: Willkommen, Region, Festplatte, Benutzer,
Software, Überblick, Installation. Sie darf nichts am System ändern.

**Motor** (`installer/itlab/motor.py`) – läuft als root und macht die Arbeit. Gestartet wird er von der Oberfläche über
`sudo -n systemd-inhibit … motor.py`. `systemd-inhibit` verhindert Ruhezustand und Abschalten während der Installation.

Die Sprache zwischen beiden ist bewusst einfach:

- Die Oberfläche schickt **eine JSON-Zeile** auf die Standardeingabe: Platte, Benutzer, Region, Softwarebereiche.
- Der Motor antwortet zeilenweise: `@ 42 Wird installiert: firefox` (Prozent und Text) oder `! Fehlertext`.

Das hat drei Vorteile: Die Oberfläche kann nicht „aus Versehen“ als root laufen, der Motor ist ohne Oberfläche testbar
(`tests/echt_in_vm.py`), und beides lässt sich getrennt ersetzen.

### Schritt 4: Was der Motor tut

1. **Prüfen** – Ist die Platte vorhanden, beschreibbar, groß genug (mindestens 20 GB), nicht eingehängt?
2. **Aufteilen** (GPT): 1 MB BIOS-Boot, 2 GB EFI-Partition (wird `/boot`), Rest **btrfs** mit den Teilvolumen
   `@` (System), `@home`, `@log`, `@pkg` (Paketzwischenspeicher). Teilvolumen erlauben Schnappschüsse und ein sauberes
   Zurückrollen.
3. **Einhängen** in einem Zielordner (Konstante `ZIEL` im Motor).
4. **pacstrap** mit der eigenen `pacman.conf` – lädt Grundsystem plus gewählte Bereiche.
   Die Paketlisten stehen in `installer/itlab/katalog.py` (Bereiche: Heim-Lab, Entwicklung, Gaming, Office, Kombinationen).
5. **Einrichten**: fstab (`genfstab -U`), Sprache, Tastatur, Zeitzone, Rechnername, Benutzer, Kennwort.
6. **Dateien des Systems übernehmen**: Look, eigene Programme, Anmeldebild (Liste `overlay-dateien`).
7. **Bootloader**: Limine, UEFI-Rückfalleintrag (`EFI/BOOT/BOOTX64.EFI`) und BIOS-Installation, sodass dieselbe Platte auf alten
   und neuen Rechnern startet.
8. **Aufräumen**: Dienste einschalten, Plymouth, Ziel aushängen (`umount`).

### Schritt 5: Den Fortschritt anzeigen

`pacman` meldet ohne Terminal keinen Download-Stand. Lösung: Der Motor misst die Größe des Paketzwischenspeichers
(`var/cache/pacman/pkg` auf dem Ziel) und rechnet daraus „555 von 2432 MB“. Beim Installieren liest er die Zeilen
`installing …` mit.

Wichtig: Der Motor setzt `LC_ALL=C.UTF-8`, damit die Ausgaben von `pacman` auf Englisch bleiben – sonst funktioniert das Lesen
der Zeilen nicht, sobald der Rechner auf Deutsch steht.

### Schritt 6: Wiederholung bei Netzproblemen (aus dem ersten Praxistest)

Beim ersten Test auf echter Hardware brach die Installation bei 23 % ab, weil ein einziger Mirror-Download 10 Sekunden lang
stockte (`Operation too slow`). `pacman` bricht dann die ganze Transaktion ab.

Lösung im Motor: **bis zu 8 Wiederholungen** von `pacstrap`. Bereits geladene Pakete bleiben im Zwischenspeicher (`@pkg`),
jeder Versuch setzt also dort fort. Der Benutzer sieht „Verbindung hakte, neuer Versuch 2 von 8“.
Lehre: Alles, was Netz braucht, muss Wiederholung und Wiederaufnahme können.

### Schritt 7: Look und Anmeldebild

- **Desktop:** KDE Plasma mit eigenem Farbschema (`overlay/usr/share/color-schemes`), Konsole-Profil, Hintergründen.
- **Anmeldebild:** `cosmic-greeter` über `greetd`. Der Greeter liest die Einstellungen **je Benutzer** (`~/.config/cosmic/…`),
  deshalb legt `theme/erzeugen.py` die Vorlage nach `/etc/skel`. Die Ausgabenamen der Hintergründe müssen zu den Bildschirmen
  passen, deshalb sind viele Namen eingetragen. Die Vorlage stammt aus `cosmic-settings` (GPL-3, Herkunft in
  `theme/vorlagen/cosmic-dark/HERKUNFT.txt`).
- **Startbild:** Plymouth mit eigenem Logo.
- **Shell:** Bash mit eigenen Farben statt Fish.

### Schritt 8: Eigene Programme

Standardmäßig dabei und über **Visual Death SysUpdate** aktualisierbar: Visual Death Studio, Art, Route, dazu das **HomeLab**,
das **Visual Death Cockpit** (Einstellungen an einem Ort) und der **Windows-Umzug**. Wichtig für Nachbauer: Eigene Programme gehören in
ein eigenes Verzeichnis (`/usr/share/itlab/…`), nicht in Systemordner, damit Updates sie nicht überschreiben.

### Schritt 9: Hardware sichtbar machen

Die Plattenwahl ist eine **Karte** statt einer Liste (`installer/itlab/geraete.py`, `karte.py`):

- Controller (SATA, NVMe, USB) aus `lspci` und `/sys`, Platten aus `lsblk` (Art: HDD, SSD, NVMe, Stick).
- USB-Geräte als Baum aus `/sys/bus/usb/devices`.
- Datenverkehr aus `/sys/block/<platte>/stat` (Lesen blau, Schreiben orange).
- Das **Startmedium wird erkannt und gesperrt**, damit man nicht den Stick löscht, von dem man gerade installiert.

![Plattenkarte mit Controllern, Platten und USB-Geräten (Beispiel: echte Hardware, Stick als Startmedium gesperrt)](bilder/25-plattenkarte-echte-hardware.png)

![Die Plattenseite im Installer, Platte gewählt, Schalter zur Bestätigung](bilder/26-plattenseite-installer.png)

---

## 5. Das Bauen und Testen

### Bauen
`build/iso.sh` kopiert die Quellen in die Bau-VM, `build/in-vm.sh` setzt das Profil zusammen und ruft `mkarchiso` auf,
danach wird die ISO zurückgeholt und per SHA-256 geprüft. Ein Bau dauert gut eine Viertelstunde.

### Testen in der VM (ohne den Rechner zu gefährden)
`build/test-vm.py` startet die ISO in QEMU (UEFI oder BIOS) und steuert sie über QMP: Bildschirmfoto, Klicks, Tastatur.
So lassen sich der ganze Installer, der Neustart und der erste Start automatisch durchlaufen und fotografieren.

Getestet wurde:
- Installation in UEFI-VM bis zum fertigen, startenden System
- Live-System auch im BIOS-Modus
- Windows-Umzug mit echtem NTFS-Datenträger, Rückspielen beim ersten Start
- HomeLab gegen echtes Docker und libvirt
- Modul-Tests (`tests/`, 51 Tests: Installer, HomeLab, Router, Umzug, Zentrale)

### Testen auf echter Hardware
Ventoy-Stick, ISO hineinkopieren, Rechner davon starten. Erst echte Hardware zeigt, was die VM nicht zeigt: WLAN,
Netzwerk-Hänger, Tastaturlayouts, Grafiktreiber, Akku. Der erste echte Lauf deckte den Mirror-Abbruch aus Schritt 6 auf.

---

## 6. Typische Stolpersteine (alle bei diesem Projekt aufgetreten)

| Problem | Ursache | Lösung |
|---|---|---|
| Bauskript bricht mitten im Lauf ab | Skript wurde während des Laufs geändert | während eines Baus keine Skripte bearbeiten |
| Fortschritt bleibt leer | `pacman` lokalisiert die Ausgabe | `LC_ALL=C.UTF-8` im Motor |
| `umount` schlägt fehl | `gpg-agent` hält das Ziel offen | Agent beenden, dann aushängen (sonst „lazy“) |
| Live-Bildschirm wird dunkel | Energiesparen | PowerDevil abschalten, `systemd-inhibit` |
| `udisksctl` fragt nach Terminal | Polkit | Einhängen über D-Bus (`busctl`) und Live-Polkit-Regel |
| UPnP findet den Router nicht | Suche geht nicht über die Host-Bridge | bekannte Beschreibungs-URLs direkt abfragen |
| Konsole in falschen Farben | Profil wird nicht geladen | `--profile` und `konsolerc` in `/etc/skel` |
| Akzentfarbe nicht gespeichert | falscher Schlüssel | `kwriteconfig6 … AccentColor` |
| Download-Abbruch bei 23 % | Mirror stockt | 8 Wiederholungen mit Zwischenspeicher |
| Stick in der Zielliste | keine Erkennung des Startmediums | Datenträger-Label und `/run/archiso/bootmnt` auswerten |
| Test-VM-Platte verschwunden | Start ohne `--platte-behalten` | Parameter bewusst setzen |
| Wenig Arbeitsspeicher beim Entwickeln | Bau-VM und Test-VM gleichzeitig | nie beide zugleich laufen lassen |

---

## 7. Sicherheit und Sorgfalt

- Der Installer darf **nur ganze Platten** löschen und verlangt eine ausdrückliche Bestätigung (Schalter).
- Der Motor prüft alles noch einmal, die Oberfläche ist nur eine Bitte.
- Der Windows-Umzug hängt Datenträger **nur lesend** ein, kopiert mit Prüfsumme (SHA-256), überschreibt beim Zurückspielen nie.
- Der HomeLab-Dienst, der Docker und virtuelle Maschinen steuert, lauscht nur auf `127.0.0.1`, verlangen ein zufälliges Token im Header
  und prüfen den Host-Namen; nur validierte Kennungen werden an Kommandos weitergegeben.
- Das Live-System ist nicht für den Dauerbetrieb gedacht (Sudo ohne Kennwort).
- Kennwörter und Schlüssel gehören nie in Image, Repo oder Protokoll.

---

## 8. Recht und Namen

- Eigene Namen, Logos und Texte verwenden; **Marken anderer** (Arch, KDE, COSMIC, CachyOS) nicht als eigene ausgeben.
  Visual Death Lab OS nennt sich nicht „Arch“, sondern „basiert auf Arch Linux“.
- Lizenzen der Pakete bleiben bestehen. Dateien, die aus GPL-Projekten übernommen werden, behalten ihre Lizenz und werden mit
  Herkunft vermerkt (siehe `HERKUNFT.txt`).
- Wer fremde Paketquellen (z. B. von CachyOS) einbinden möchte, muss vorher **deren Nutzungsbedingungen** lesen. Das ist hier
  noch nicht geschehen und deshalb nicht eingebaut.
- Weitergabe einer ISO mit proprietären Treibern oder Firmware: Lizenzen vorher prüfen.

---

## 9. Versionierung und Verteilung

- Jede ISO bekommt Namen, Version und eine **SHA-256-Prüfsumme**; der Bau prüft sie selbst, bevor die ISO auf den Stick geht.
- Updates des Systems laufen über die Paketquellen und über **SysUpdate**, nicht über neue ISOs.
- Eine ISO ist nur der **Einstieg**: Wichtig ist, dass der Installer und das erste System stabil sind; danach hält
  die normale Paketverwaltung alles aktuell.

---

## 10. Reihenfolge, wenn man es nachbauen will

1. Arch-VM aufsetzen und `archiso` mit dem Profil `releng` bauen. **Ziel:** eine unveränderte ISO startet in QEMU.
2. Eigene Paketliste und eigenes Aussehen hinzufügen. **Ziel:** Live-System sieht aus wie gewünscht.
3. Installer als **Skript** (Motor) schreiben und in der VM zur Installation bringen. **Ziel:** installiertes System startet.
4. Oberfläche davorsetzen (Seiten, Fortschritt, Fehlermeldungen).
5. Hardware-Wahl und Schutzmaßnahmen (Startmedium sperren, Bestätigung).
6. Eigene Programme einbauen.
7. **Auf echter Hardware testen**, Fehler beheben, wiederholen.
8. Dokumentieren, was funktioniert, **und was nicht**.

---

## 11. Wie lange das gedauert hat

Der erste lauffähige Stand (Live-System, Installer, HomeLab, Windows-Umzug, Visual Death Cockpit, Look) entstand am **2026-12-01** in
enger Zusammenarbeit zwischen Entwickler und KI-Assistent: Der Entwickler gab Ziele, Aussehen und Entscheidungen vor, der
Assistent setzte um, testete in VMs und dokumentierte. Der erste echte Hardware-Lauf am Morgen des 2026-12-02 zeigte sofort einen
Fehler, den keine VM gezeigt hatte. Das ist normal und der Grund, warum Schritt 7 nie fehlen darf.

---

## 12. Was noch nicht getestet oder gebaut ist

- Start mit **Secure Boot**
- **WLAN-Einrichtung** auf echter Hardware im Installer
- Installation neben einem vorhandenen System (Dual-Boot) und **verschlüsselte Platten**
- **Mehrere Sprachen** im Installer (bisher Deutsch/Englisch) und übersetzbare eigene Programme
- Umzug eines laufenden **CachyOS** in dieses System
- Einheitliche **Netzkarte** (NetMap) als Standard in jeder Installation
- HomeLab: LXC, Netze und Gäste anlegen, Speicher, Browser-Konsole, Fernzugriff
- Änderung von Auflösung, Skalierung und Ton im Visual Death Cockpit
- Langzeittest: Aktualisierungen über Monate

---

## Anhang: Wichtige Dateien

| Datei | Inhalt |
|---|---|
| `build/vm.sh`, `build/iso.sh`, `build/in-vm.sh` | Bau-VM, Bau anstoßen, Profil zusammensetzen |
| `build/test-vm.py` | Test-VM ferngesteuert über QMP |
| `installer/itlab/motor.py` | Installationsmotor (root) |
| `installer/itlab/oberflaeche.py` | Installer-Oberfläche (PyQt6) |
| `installer/itlab/katalog.py` | Pakete je Bereich |
| `installer/itlab/geraete.py`, `karte.py` | Hardware-Erkennung und grafische Plattenwahl |
| `theme/erzeugen.py` | Anmeldebild- und Farbvorlagen nach `/etc/skel` |
| `homelab/`, `zentrale/`, `umzug/` | eigene Programme |
| `docs/pflichtenheft.md`, `docs/testprotokoll.md` | Vorgaben und Testergebnisse |
