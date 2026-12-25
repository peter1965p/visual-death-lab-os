#!/usr/bin/env python3
"""Erzeugt die Dokumentvorlagen im Visual-Death-Stil (Blau/Orange, Carlito) für Visual Death Office.

Writer:  Brief, Rechnung, Protokoll          (.ott)
Calc:    Haushaltsbuch, Rechnung             (.ots)
Impress: Präsentation (dunkel), Präsentation (hell)  (.otp)

Sie erscheinen im Startcenter unter „Vorlagen“ und in Datei → Neu → Vorlagen in der Kategorie „Visual Death“;
`itlab-office-look` legt sie dazu ins Benutzerprofil (`template/Visual Death/`).

Aufruf:  python3 tools/office_stilvorlagen.py [Zielordner]   (Standard: overlay/usr/share/itlab/office/vorlagen)
Braucht LibreOffice (python-uno) und die Schrift Carlito; startet eine eigene, unsichtbare Instanz mit Wegwerf-Profil."""
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SCHRIFT = "Carlito"
BLAU, BLAU_DUNKEL, ORANGE, GRAU, TEXT, DUNKEL, HELL = 0x2F7DF6, 0x1E4FA8, 0xFF9A2E, 0x6B7080, 0x1B1E26, 0x14161C, 0xF4F6FB
PORT = 2600 + os.getpid() % 300


def pv(uno, name, wert):
    p = uno.createUnoStruct("com.sun.star.beans.PropertyValue")
    p.Name, p.Value = name, wert
    return p


# ---------- Writer ----------

def writer_stile(doc):
    fam = doc.StyleFamilies.getByName("ParagraphStyles")

    def stil(name, **eig):
        s = fam.getByName(name)
        s.CharFontName = SCHRIFT
        for k, v in eig.items():
            setattr(s, k, v)

    stil("Standard", CharHeight=11, CharColor=TEXT, ParaBottomMargin=200)
    stil("Title", CharHeight=26, CharWeight=150, CharColor=BLAU_DUNKEL, ParaBottomMargin=300)
    stil("Subtitle", CharHeight=11, CharColor=ORANGE, CharWeight=150, ParaAdjust=0)
    stil("Heading 1", CharHeight=18, CharWeight=150, CharColor=BLAU, ParaTopMargin=500, ParaBottomMargin=200)
    stil("Heading 2", CharHeight=14, CharWeight=150, CharColor=ORANGE, ParaTopMargin=400, ParaBottomMargin=150)
    stil("Heading 3", CharHeight=12, CharWeight=150, CharColor=BLAU_DUNKEL)
    for name in ("Header", "Footer"):
        try:
            stil(name, CharHeight=9, CharColor=GRAU)
        except Exception:  # noqa: BLE001
            pass


def kopf_fuss(doc, kopf: str, fuss: str):
    """Kopfzeile mit blauem Firmennamen und orangefarbener Linie, Fußzeile grau."""
    seite = doc.StyleFamilies.getByName("PageStyles").getByName("Standard")
    seite.HeaderIsOn = True
    seite.FooterIsOn = True
    seite.HeaderBodyDistance = 200
    seite.FooterBodyDistance = 200
    seite.HeaderBottomBorder = _linie(ORANGE, 40)
    seite.HeaderText.setString(kopf)
    seite.FooterText.setString(fuss)
    for text in (seite.HeaderText, seite.FooterText):
        c = text.createTextCursor()
        c.gotoStart(False)
        c.gotoEnd(True)
        c.CharFontName = SCHRIFT
        c.CharHeight = 9
    c = seite.HeaderText.createTextCursor()
    c.gotoStart(False)
    c.gotoEnd(True)
    c.CharColor = BLAU
    c.CharWeight = 150
    c = seite.FooterText.createTextCursor()
    c.gotoStart(False)
    c.gotoEnd(True)
    c.CharColor = GRAU
    seite.LeftMargin = seite.RightMargin = 2200
    seite.TopMargin = seite.BottomMargin = 1800


def _linie(farbe, breite):
    import uno
    b = uno.createUnoStruct("com.sun.star.table.BorderLine2")
    b.Color, b.OuterLineWidth, b.LineWidth, b.LineStyle = farbe, breite, breite, 0
    return b


def absatz(doc, cur, text, stil=None, **eig):
    cur.gotoEnd(False)
    if stil:
        cur.ParaStyleName = stil
    cur.setString(text)
    for k, v in eig.items():
        setattr(cur, k, v)
    cur.gotoEnd(False)
    doc.Text.insertControlCharacter(cur, 0, False)    # PARAGRAPH_BREAK
    cur.ParaStyleName = "Standard"
    for k in eig:
        try:
            cur.setPropertyToDefault(k)
        except Exception:  # noqa: BLE001
            pass


def tabelle(doc, cur, kopfzeile, zeilen, breiten=None):
    t = doc.createInstance("com.sun.star.text.TextTable")
    t.initialize(len(zeilen) + 1, len(kopfzeile))
    doc.Text.insertTextContent(cur, t, False)
    for s, name in enumerate(kopfzeile):
        z = t.getCellByPosition(s, 0)
        z.setString(name)
        z.BackColor = BLAU
        c = z.createTextCursor()
        c.gotoStart(False)
        c.gotoEnd(True)
        c.CharColor = 0xFFFFFF
        c.CharWeight = 150
        c.CharFontName = SCHRIFT
    for r, zeile in enumerate(zeilen, start=1):
        for s, wert in enumerate(zeile):
            z = t.getCellByPosition(s, r)
            z.setString(wert)
            if r % 2 == 0:
                z.BackColor = 0xEEF3FD
    if breiten:
        seps = t.TableColumnSeparators
        gesamt = 10000
        summe = 0
        for i in range(len(breiten) - 1):
            summe += breiten[i]
            seps[i].Position = int(gesamt * summe / sum(breiten))
        t.TableColumnSeparators = seps
    return t


def brief(doc):
    writer_stile(doc)
    kopf_fuss(doc, "Ihr Name · Ihre Straße 1 · 12345 Ihr Ort", "Bankverbindung · Steuernummer · Telefon · E-Mail")
    c = doc.Text.createTextCursor()
    absatz(doc, c, "Empfängername\nStraße und Hausnummer\nPLZ Ort", None)
    absatz(doc, c, "", None)
    absatz(doc, c, "Ort, TT.MM.JJJJ", None, ParaAdjust=1)  # rechts
    absatz(doc, c, "Betreff: Worum es geht", "Heading 1")
    absatz(doc, c, "Sehr geehrte Damen und Herren,", None)
    absatz(doc, c, "hier steht Ihr Text. Schreiben Sie einfach los – Schrift, Farben und Abstände sind schon eingestellt.", None)
    absatz(doc, c, "Mit freundlichen Grüßen", None)
    absatz(doc, c, "Ihr Name", None)


def rechnung_writer(doc):
    writer_stile(doc)
    kopf_fuss(doc, "Ihr Name · Ihre Straße 1 · 12345 Ihr Ort", "Bankverbindung · Steuernummer / USt-IdNr. · Telefon · E-Mail")
    c = doc.Text.createTextCursor()
    absatz(doc, c, "Rechnung", "Title")
    absatz(doc, c, "Rechnungsnummer: 2026-001    Datum: TT.MM.JJJJ    Leistungszeitraum: TT.MM.–TT.MM.JJJJ", "Subtitle")
    absatz(doc, c, "Empfängername\nStraße und Hausnummer\nPLZ Ort", None)
    absatz(doc, c, "Leistungen", "Heading 2")
    c.gotoEnd(False)
    tabelle(doc, c, ["Pos.", "Beschreibung", "Menge", "Einzelpreis", "Gesamt"],
            [["1", "Leistung oder Artikel", "1", "0,00 €", "0,00 €"], ["2", "", "", "", ""], ["3", "", "", "", ""]], [1, 6, 1.5, 2, 2])
    c.gotoEnd(False)
    doc.Text.insertControlCharacter(c, 0, False)
    absatz(doc, c, "Zwischensumme: 0,00 €\nUmsatzsteuer 19 %: 0,00 €\nGesamtbetrag: 0,00 €", None, ParaAdjust=1, CharWeight=150)
    absatz(doc, c, "Bitte überweisen Sie den Betrag innerhalb von 14 Tagen ohne Abzug auf das oben genannte Konto.", None)


def protokoll(doc):
    writer_stile(doc)
    kopf_fuss(doc, "Protokoll", "Erstellt mit Visual Death Office")
    c = doc.Text.createTextCursor()
    absatz(doc, c, "Besprechungsprotokoll", "Title")
    absatz(doc, c, "Datum · Ort · Beginn–Ende", "Subtitle")
    absatz(doc, c, "Teilnehmer", "Heading 2")
    absatz(doc, c, "Name, Name, Name", None)
    absatz(doc, c, "Themen und Beschlüsse", "Heading 2")
    absatz(doc, c, "1. Thema – Ergebnis", None)
    absatz(doc, c, "Aufgaben", "Heading 2")
    c.gotoEnd(False)
    tabelle(doc, c, ["Aufgabe", "Wer", "Bis wann"], [["", "", ""], ["", "", ""], ["", "", ""]], [6, 2, 2])


# ---------- Calc ----------

def zelle(blatt, adr, wert=None, formel=None, fett=False, farbe=None, hintergrund=None, groesse=11, format_=None):
    z = blatt.getCellRangeByName(adr)
    if formel:
        z.setFormula(formel)
    elif wert is not None:
        z.setString(wert) if isinstance(wert, str) else z.setValue(wert)
    z.CharFontName = SCHRIFT
    z.CharHeight = groesse
    if fett:
        z.CharWeight = 150
    if farbe is not None:
        z.CharColor = farbe
    if hintergrund is not None:
        z.CellBackColor = hintergrund
    return z


def seite_einpassen(doc, blatt):
    """Beim Drucken alle Spalten auf eine Seitenbreite."""
    seite = doc.StyleFamilies.getByName("PageStyles").getByName(blatt.PageStyle)
    seite.ScaleToPagesX = 1
    seite.ScaleToPagesY = 0


def haushaltsbuch(doc):
    blatt = doc.Sheets.getByIndex(0)
    seite_einpassen(doc, blatt)
    blatt.Name = "Haushaltsbuch"
    zelle(blatt, "A1", "Haushaltsbuch", fett=True, farbe=BLAU_DUNKEL, groesse=22)
    zelle(blatt, "A2", "Einnahmen und Ausgaben je Monat – die Summen rechnen sich selbst.", farbe=GRAU)
    for i, name in enumerate(("Datum", "Kategorie", "Beschreibung", "Einnahme", "Ausgabe", "Saldo")):
        zelle(blatt, "ABCDEF"[i] + "4", name, fett=True, farbe=0xFFFFFF, hintergrund=BLAU)
    for r in range(5, 45):
        zelle(blatt, f"F{r}", formel=f'=IF(OR(D{r}<>"";E{r}<>"");SUM($D$5:D{r})-SUM($E$5:E{r});"")', farbe=TEXT)
        if r % 2 == 1:
            for s in "ABCDEF":
                blatt.getCellRangeByName(f"{s}{r}").CellBackColor = 0xEEF3FD
    zelle(blatt, "C46", "Summe", fett=True, farbe=ORANGE)
    zelle(blatt, "D46", formel="=SUM(D5:D45)", fett=True)
    zelle(blatt, "E46", formel="=SUM(E5:E45)", fett=True)
    zelle(blatt, "F46", formel="=D46-E46", fett=True, farbe=BLAU)
    euro(doc, blatt, "D5:F46")
    spalten = blatt.Columns
    for i, breite in enumerate((2600, 4000, 7500, 3000, 3000, 3000)):
        spalten.getByIndex(i).Width = breite


def euro(doc, blatt, bereich):
    """Zellen als Betrag in Euro (1.234,50 €) formatieren."""
    formate = doc.NumberFormats
    schluessel = formate.queryKey('#,##0.00 [$€-407]', _de(), False)
    if schluessel == -1:
        schluessel = formate.addNew('#,##0.00 [$€-407]', _de())
    blatt.getCellRangeByName(bereich).NumberFormat = schluessel


def _de():
    import uno
    loc = uno.createUnoStruct("com.sun.star.lang.Locale")
    loc.Language, loc.Country = "de", "DE"
    return loc


def rechnung_calc(doc):
    blatt = doc.Sheets.getByIndex(0)
    seite_einpassen(doc, blatt)
    blatt.Name = "Rechnung"
    zelle(blatt, "A1", "Rechnung", fett=True, farbe=BLAU_DUNKEL, groesse=22)
    zelle(blatt, "A2", "Rechnungsnummer", farbe=GRAU)
    zelle(blatt, "B2", "2026-001")
    zelle(blatt, "A3", "Datum", farbe=GRAU)
    zelle(blatt, "B3", "TT.MM.JJJJ")
    for i, name in enumerate(("Pos.", "Beschreibung", "Menge", "Einzelpreis", "Gesamt")):
        zelle(blatt, "ABCDE"[i] + "5", name, fett=True, farbe=0xFFFFFF, hintergrund=BLAU)
    for r in range(6, 16):
        zelle(blatt, f"A{r}", r - 5)
        zelle(blatt, f"E{r}", formel=f'=IF(C{r}="";"";C{r}*D{r})')
        if r % 2 == 1:
            for s in "ABCDE":
                blatt.getCellRangeByName(f"{s}{r}").CellBackColor = 0xEEF3FD
    zelle(blatt, "D17", "Zwischensumme", farbe=GRAU)
    zelle(blatt, "E17", formel="=SUM(E6:E15)")
    zelle(blatt, "D18", "Umsatzsteuer 19 %", farbe=GRAU)
    zelle(blatt, "E18", formel="=E17*0.19")
    zelle(blatt, "D19", "Gesamtbetrag", fett=True, farbe=ORANGE)
    zelle(blatt, "E19", formel="=E17+E18", fett=True, farbe=BLAU)
    euro(doc, blatt, "D6:E19")
    for i, breite in enumerate((1500, 8500, 2200, 3000, 3200)):
        blatt.Columns.getByIndex(i).Width = breite


# ---------- Impress ----------

def praesentation(doc, dunkel: bool):
    hintergrund, schrift, akzent = (DUNKEL, 0xFFFFFF, ORANGE) if dunkel else (0xFFFFFF, TEXT, BLAU)
    seiten = doc.MasterPages
    master = seiten.getByIndex(0)
    stile = doc.StyleFamilies.getByName(master.Name)       # die Präsentationsstile heißen wie die Masterseite („Standard“)
    flaeche = stile.getByName("background")
    flaeche.FillStyle = 1                             # SOLID
    flaeche.FillColor = hintergrund
    # Orangefarbener Balken oben, blaue Linie unten
    for farbe, y, h in ((ORANGE, 0, 250), (BLAU, 14200, 80)):
        form = doc.createInstance("com.sun.star.drawing.RectangleShape")
        master.add(form)
        form.setPosition(_punkt(0, y))
        form.setSize(_groesse(master.Width, h))
        form.FillColor = farbe
        form.LineStyle = 0
    for name in stile.ElementNames:
        if name in ("background", "backgroundobjects"):
            continue
        s = stile.getByName(name)
        try:
            s.CharFontName = SCHRIFT
            if name == "title":
                s.CharColor, s.CharWeight, s.CharHeight = akzent, 150, 40
            elif name.startswith("outline") or name == "subtitle":
                s.CharColor = schrift
        except Exception:  # noqa: BLE001 – nicht jeder Stil hat Schrifteigenschaften
            pass


def _punkt(x, y):
    import uno
    p = uno.createUnoStruct("com.sun.star.awt.Point")
    p.X, p.Y = x, y
    return p


def _groesse(b, h):
    import uno
    g = uno.createUnoStruct("com.sun.star.awt.Size")
    g.Width, g.Height = b, h
    return g


VORLAGEN = [
    ("swriter", "Brief.ott", "writer8_template", brief),
    ("swriter", "Rechnung.ott", "writer8_template", rechnung_writer),
    ("swriter", "Protokoll.ott", "writer8_template", protokoll),
    ("scalc", "Haushaltsbuch.ots", "calc8_template", haushaltsbuch),
    ("scalc", "Rechnung.ots", "calc8_template", rechnung_calc),
    ("simpress", "Präsentation dunkel.otp", "impress8_template", lambda d: praesentation(d, True)),
    ("simpress", "Präsentation hell.otp", "impress8_template", lambda d: praesentation(d, False)),
]


def main():
    ziel = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "overlay/usr/share/itlab/office/vorlagen")
    ziel.mkdir(parents=True, exist_ok=True)
    import uno
    tmp = Path(tempfile.mkdtemp(prefix="vd-stil-"))
    prozess = subprocess.Popen(["soffice", f"-env:UserInstallation=file://{tmp}/profil", "--headless", "--norestore", "--nologo",
                                f"--accept=socket,host=localhost,port={PORT};urp;"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        lokal = uno.getComponentContext()
        aufloeser = lokal.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", lokal)
        for _ in range(60):
            try:
                ctx = aufloeser.resolve(f"uno:socket,host=localhost,port={PORT};urp;StarOffice.ComponentContext")
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.5)
        else:
            sys.exit("LibreOffice antwortet nicht.")
        desktop = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
        for fabrik, name, filter_, bauen in VORLAGEN:
            doc = desktop.loadComponentFromURL(f"private:factory/{fabrik}", "_blank", 0, (pv(uno, "Hidden", True),))
            bauen(doc)
            doc.storeToURL((ziel / name).resolve().as_uri(), (pv(uno, "FilterName", filter_),))
            doc.close(True)
            print("geschrieben:", ziel / name)
    finally:
        prozess.terminate()
        try:
            prozess.wait(15)
        except subprocess.TimeoutExpired:
            prozess.kill()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
