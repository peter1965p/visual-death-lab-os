# Visual Death Office

LibreOffice 26.8 als Kern, aussehen und bedienen wie ein modernes Office (Menüband mit Reitern), mit den Farben von Visual Death.
Keine Microsoft-Namen, -Marken oder -Symbole.

## Was es ist

| Teil | Wo | Wirkung |
|---|---|---|
| `itlab-office-einrichten` (root) | `overlay/usr/local/bin` | baut aus dem dunklen Colibre-Symbolsatz den Satz **visualdeath** (Blau/Grün/Türkis → Blau, Gelb/Orange/Violett → Orange; Rot und Grau bleiben), als `images_visualdeath{,_dark}{,_svg}.zip` neben die Originale (SVG **und** PNG – fehlt eines, nimmt LibreOffice den hellen Satz und die Zeichen verschwinden auf dunklem Grund) |
| `itlab-office-look` (Benutzer) | `overlay/usr/local/bin` | schreibt einmal je Benutzer ins LibreOffice-Profil: Menüband (`Active = notebookbar.ui`) in Writer, Calc, Impress, Draw; Symbolsatz `visualdeath`; Produktname „Visual Death“ (Fenstertitel „… – Visual Death Writer“); keine Tipp-des-Tages-Fenster |
| Marke | `tools/office_marke.py` → `overlay/usr/share/itlab/office/marke/` (Baum ab `/`), gelegt von `itlab-office-einrichten` | LibreOffice ist im Betrieb nicht mehr zu sehen: **Startbild** `intro.png` / `intro-highres.png` (Pinguin aus Visual Death Mail, Fortschrittsleiste in Orange über `sofficerc`), **Logos** im Startcenter (`logo*.svg`), **Info-Bild** `about.svg`, **Fenstersymbole** `libreoffice-*.png/svg` und **Dateisymbole** (`libreoffice-text` … `-oasis-*`) in allen Größen. Die Originale liegen vorher gesichert in `/usr/share/itlab/office/original/` (nach einem Paket-Update ist das neue Paket das Original), der Hook legt die Marke danach wieder auf |
| Startbild-Starter | `itlab-office-start` (Menüeinträge zeigen darauf, `itlab-kde-umbenennen` setzt `Exec=`) | zeigt das Startbild mit Pinguin und Leiste **fünf Sekunden** (`ITLAB_OFFICE_STARTBILD`), LibreOffice startet erst 1,6 s vor Schluss mit `--nologo`, weil sein Fenster sich sonst maximiert über das Startbild legt (unter Wayland kann sich ein Fenster nicht darüberlegen); läuft LibreOffice schon, öffnet sich nur das Dokument. Läuft über XWayland (`QT_QPA_PLATFORM=xcb`) |
| Menüzeile | `itlab-office-look` (`ModeEntry Tabbed / HasMenubar = false`) | nur noch das Band, keine zweite Menüzeile darüber; Alt zeigt sie vorübergehend |
| Starter | `itlab-kde-umbenennen` (`TABELLE`) | Visual Death Office / Writer / Calc / Impress / Draw / Math / Base mit Symbolen `visualdeath-office|writer|calc|impress|draw|math|base` (Kachel mit Buchstabe, `tools/symbole_zeichnen.py`) |
| Hooks | `visualdeath-office.hook`, `visualdeath-kde.hook` | nach jedem Install/Upgrade von `libreoffice-fresh` Symbolsatz und Namen neu |
| Autostart | `itlab-office-look.desktop` | Einstellungen beim Anmelden (nur wenn LibreOffice zu ist, Marker `~/.config/itlab-office-v4`) |
| Standardvorlagen | `tools/office_vorlagen.py` → `overlay/usr/share/itlab/office/standard.{ott,ots,otp}` | neue Dokumente in **Carlito** (Calibri-Ersatz), Writer und Calc Größe 11; `itlab-office-look` kopiert sie ins Profil `template/` (eigene Vorlagen des Benutzers bleiben) und trägt sie in `ooSetupFactoryTemplateFile` ein |
| Startmenü | `eu.visualdeath.start` (`contents/config/main.xml`) | Writer, Calc, Impress fest angeheftet (statt Kate, Spectacle, Systemmonitor; 18 Kacheln = 3 Zeilen) |
| Stilvorlagen | `tools/office_stilvorlagen.py` → `overlay/usr/share/itlab/office/vorlagen/`; `itlab-office-look` legt sie in `template/Visual Death/` | Brief, Rechnung, Protokoll (Writer), Haushaltsbuch, Rechnung (Calc), Präsentation dunkel/hell (Impress) in Blau/Orange und Carlito; sie erscheinen im Startcenter unter „Vorlagen“. Bereits eingerichtete Benutzer bekommen sie einmal nachgelegt (Marker `~/.config/itlab-office-vorlagen-v1`); eigene oder geänderte Dateien werden nie überschrieben |
| Pakete | `installer/itlab/katalog.py` (`OFFICEPAKETE`), `pakete.txt` | `libreoffice-fresh libreoffice-fresh-de hunspell-de ttf-carlito ttf-caladea` im installierten System (Carlito/Caladea = Calibri/Cambria-Ersatz, Word-Dokumente brechen gleich um) |

## Lehren

- Der Schlüssel `/org.openoffice.Office.UI.ToolbarMode/Applications/<Modul>/Active` nimmt **den Dateinamen der Menüband-Datei** (`notebookbar.ui`), nicht den Modusnamen `Tabbed` – mit `Tabbed` bleibt die alte Oberfläche stehen, ohne Fehlermeldung.
- LibreOffice schreibt den Pfad beim Beenden in die Form `…/Applications/org.openoffice.Office.UI.ToolbarMode:Application['Writer']` um; beide Schreibweisen werden gelesen.
- Neue Dokumente nehmen die Schrift aus **`user/template/standard.ott|ots|otp`, aber nur**, wenn `ooSetupFactoryTemplateFile` (unter `/org.openoffice.Setup/Office/Factories/<Dienst>`) darauf zeigt; das Ablegen der Datei allein reicht nicht, die VCL-Schriftvorgaben (`/org.openoffice.VCL/DefaultFonts`) greifen für Writer/Calc nicht.
- Vorlagen neu erzeugen: `python3 tools/office_vorlagen.py` (startet eine unsichtbare Instanz mit Wegwerf-Profil).
- Menüband-Farbe je Modul gibt LibreOffice vor (Writer blau, Calc grün, Impress orange).
- Neue Dokumente nehmen die Schrift aus `user/template/standard.ott|ots|otp` **nur**, wenn `ooSetupFactoryTemplateFile` (unter `/org.openoffice.Setup/Office/Factories/<Dienst>`) darauf zeigt – die Datei allein reicht nicht, und die VCL-Schriftvorgaben (`/org.openoffice.VCL/DefaultFonts`) greifen für Writer und Calc nicht.
- Vorlagen neu erzeugen: `python3 tools/office_vorlagen.py` (unsichtbare Instanz mit Wegwerf-Profil).
- Ein eigener Symbolsatz braucht den Namen `images_<name>.zip` (Pixel) **und** `images_<name>_svg.zip` (Vektor).
- Zum Ausprobieren ohne das echte Profil: `soffice -env:UserInstallation=file:///tmp/profil --writer`, Einstellungen mit `ITLAB_OFFICE_PROFIL=/tmp/profil/user ITLAB_OFFICE_MARKE=/tmp/marke itlab-office-look` vorher schreiben; per UNO (`--accept=socket,host=localhost,port=2002;urp;`) lässt sich die Konfiguration lesen und setzen.

## Rechtliches

LibreOffice steht unter MPL 2.0: Umbenennen, eigenes Logo und eigenes Startbild sind erlaubt, Name und Logo „LibreOffice“ dürfen für ein verändertes Produkt nicht benutzt werden (Visual Death Office tut das nicht). Pflicht bleiben der Lizenztext und der Hinweis „basiert auf LibreOffice“ im Info-Dialog (Lizenz/Danksagung) – beides liegt im Paket und wird nicht angefasst. Das Wort „LibreOffice“ steht noch in einigen Texten von Hilfe und Dialogen; vollständig weg ginge es nur mit einem eigenen Bau (Weg 2: eigener Build, Stunden bis Tage, eigene Paketquelle nötig).

## Rückweg

- Benutzer: `itlab-office-look --zurueck` (Standardleisten, automatischer Symbolsatz, Produktname LibreOffice, eigene Formate, Standardvorlagen)
- System: `sudo itlab-office-einrichten --zurueck` (entfernt die vier `images_visualdeath*.zip` und legt die Original-Marke von LibreOffice zurück), `sudo itlab-kde-umbenennen --zurueck` (Starter-Namen)

## Noch offen (Wunsch)

- Eigene Startseite im Startcenter (der Aufbau des Startcenters gehört zu LibreOffice; Logos und Farben sind angepasst)
- Fensterrahmen im Bereich der Menüband-Farben (Writer blau, Calc grün) an Visual Death angleichen
