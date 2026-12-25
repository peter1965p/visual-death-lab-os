# Visual Death Office

LibreOffice 26.8 als Kern, aussehen und bedienen wie ein modernes Office (Menüband mit Reitern), mit den Farben von Visual Death.
Keine Microsoft-Namen, -Marken oder -Symbole.

## Was es ist

| Teil | Wo | Wirkung |
|---|---|---|
| `itlab-office-einrichten` (root) | `overlay/usr/local/bin` | baut aus dem dunklen Colibre-Symbolsatz den Satz **visualdeath** (Blau/Grün/Türkis → Blau, Gelb/Orange/Violett → Orange; Rot und Grau bleiben), als `images_visualdeath{,_dark}{,_svg}.zip` neben die Originale (SVG **und** PNG – fehlt eines, nimmt LibreOffice den hellen Satz und die Zeichen verschwinden auf dunklem Grund) |
| `itlab-office-look` (Benutzer) | `overlay/usr/local/bin` | schreibt einmal je Benutzer ins LibreOffice-Profil: Menüband (`Active = notebookbar.ui`) in Writer, Calc, Impress, Draw; Symbolsatz `visualdeath`; Produktname „Visual Death“ (Fenstertitel „… – Visual Death Writer“); keine Tipp-des-Tages-Fenster |
| Starter | `itlab-kde-umbenennen` (`TABELLE`) | Visual Death Office / Writer / Calc / Impress / Draw / Math / Base mit Symbolen `visualdeath-office|writer|calc|impress|draw|math|base` (Kachel mit Buchstabe, `tools/symbole_zeichnen.py`) |
| Hooks | `visualdeath-office.hook`, `visualdeath-kde.hook` | nach jedem Install/Upgrade von `libreoffice-fresh` Symbolsatz und Namen neu |
| Autostart | `itlab-office-look.desktop` | Einstellungen beim Anmelden (nur wenn LibreOffice zu ist, Marker `~/.config/itlab-office-v1`) |
| Pakete | `installer/itlab/katalog.py` (`OFFICEPAKETE`), `pakete.txt` | `libreoffice-fresh libreoffice-fresh-de hunspell-de ttf-carlito ttf-caladea` im installierten System (Carlito/Caladea = Calibri/Cambria-Ersatz, Word-Dokumente brechen gleich um) |

## Lehren

- Der Schlüssel `/org.openoffice.Office.UI.ToolbarMode/Applications/<Modul>/Active` nimmt **den Dateinamen der Menüband-Datei** (`notebookbar.ui`), nicht den Modusnamen `Tabbed` – mit `Tabbed` bleibt die alte Oberfläche stehen, ohne Fehlermeldung.
- LibreOffice schreibt den Pfad beim Beenden in die Form `…/Applications/org.openoffice.Office.UI.ToolbarMode:Application['Writer']` um; beide Schreibweisen werden gelesen.
- Menüband-Farbe je Modul gibt LibreOffice vor (Writer blau, Calc grün, Impress orange).
- Ein eigener Symbolsatz braucht den Namen `images_<name>.zip` (Pixel) **und** `images_<name>_svg.zip` (Vektor).
- Zum Ausprobieren ohne das echte Profil: `soffice -env:UserInstallation=file:///tmp/profil --writer`, Einstellungen mit `ITLAB_OFFICE_PROFIL=/tmp/profil/user ITLAB_OFFICE_MARKE=/tmp/marke itlab-office-look` vorher schreiben; per UNO (`--accept=socket,host=localhost,port=2002;urp;`) lässt sich die Konfiguration lesen und setzen.

## Rückweg

- Benutzer: `itlab-office-look --zurueck` (Standardleisten, automatischer Symbolsatz, Produktname LibreOffice)
- System: `sudo itlab-office-einrichten --zurueck` (entfernt die vier `images_visualdeath*.zip`), `sudo itlab-kde-umbenennen --zurueck` (Starter-Namen)

## Noch offen (Wunsch)

- Eigene Startseite / Vorlagen im VD-Stil, Standardschrift Carlito statt Liberation, Office-Kacheln im Startmenü fest anheften
- Dateiformate: `.docx`/`.xlsx`/`.pptx` als Standard speichern (Wunsch noch nicht abgesprochen)
- Fensterrahmen im Bereich der Menüband-Farben (Writer blau, Calc grün) an Visual Death angleichen
