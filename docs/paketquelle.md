# Eigene Paketquelle (pacman)

Die Visual-Death-Programme gibt es zusätzlich als Arch-Pakete in einer eigenen, **signierten** Paketquelle. Sie liegt im öffentlichen R2-Bucket und wird über den Worker `vd-downloads` ausgeliefert:

`https://vd-downloads.paeffgen.workers.dev/repo/x86_64/` (Datenbank `visualdeath.db`, Pakete `*.pkg.tar.zst` mit `.sig`)

| Paket | Inhalt |
|---|---|
| `visualdeath-keyring` | öffentlicher Signaturschlüssel, trägt sich beim Installieren in den pacman-Schlüsselbund ein |
| `visualdeath-term` | Visual Death Term (`/usr/lib/visual-death-term`, Starter `visual-death-term`) |
| `visualdeath-mail` | Visual Death Mail (`/usr/lib/visual-death-mail`, Starter `visual-death-mail`) |
| `visualdeath-handoff` | Visual Death Handoff (`/usr/lib/visual-death-handoff`, Autostart, Tray) |
| `visualdeath-seite` | Visual Death Seite, Webseiten-Baukasten (`/usr/lib/visual-death-seite`) |
| `visualdeath-zeit` | Visual Death Zeit, die Zeitmaschine (`/usr/lib/visual-death-zeit`, Zeitplan `vd-zeit.timer`, polkit-Regeln) |

Programme aus einem Paket (Pfad unter `/usr/`) suchen **keine** Updates selbst (`update.paketverwaltet()`), das macht `pacman -Syu`.

## Einrichten (einmal je Rechner)

```
itlab-paketquelle-einrichten            # Schlüssel holen, Fingerabdruck prüfen, lokal beglaubigen, Quelle ans Ende der pacman.conf
sudo pacman -Syu                        # synchronisiert die Datenbank (das Skript tut das bewusst nicht)
sudo pacman -S visualdeath-keyring visualdeath-term visualdeath-mail
itlab-paketquelle-einrichten --status   # zeigt, ob eingetragen
itlab-paketquelle-einrichten --zurueck  # entfernt Eintrag und Schlüssel (Sicherung der Konfiguration: /etc/pacman.conf.vd-sicherung)
```

Fingerabdruck des Schlüssels (steht fest im Skript, in `paketquelle/schluessel.txt` und im Keyring-Paket): siehe `paketquelle/schluessel.txt`.
Die Quelle steht **hinter** den Arch-Quellen: gleichnamige Pakete kommen immer von Arch.

## Neue Version veröffentlichen

1. Das Programm wie gewohnt als Release veröffentlichen (GitHub, `SHA256SUMS.txt` liegt dabei).
2. In `paketquelle/pkgbuilds/<name>/PKGBUILD` `pkgver` anheben (`pkgrel` bei reinen Paketänderungen).
3. `sh paketquelle/bauen.sh` – baut alle Pakete (Prüfsumme der Quelle aus `SHA256SUMS.txt`), signiert Pakete und Datenbank und lädt nach R2 hoch (`--nur-bauen` zum Probieren).

Der Signaturschlüssel liegt **nur** auf dem Bau-Rechner (`~/.config/visual-death/paketquelle-gnupg`, ohne Passphrase, Verzeichnis 700) und darf nie ins Repository. Geht er verloren oder wird er bekannt: neuen Schlüssel erzeugen, `visualdeath-keyring` neu bauen, Fingerabdruck im Skript, in `schluessel.txt` und im Keyring ersetzen.

## Geprüft

Test gegen eine Wegwerf-Konfiguration (eigene `--dbpath`, `--gpgdir`, `--config`, Root im Temp-Ordner): ohne Vertrauen zum Schlüssel verweigert pacman die Datenbank; mit Vertrauen laden sich Datenbank und Pakete, Signaturen werden geprüft, die Programme starten aus dem installierten Baum (`tests/test_paketquelle.py` prüft Skript, Fingerabdruck und Paketdefinitionen).
