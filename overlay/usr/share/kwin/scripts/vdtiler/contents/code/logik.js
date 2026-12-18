.pragma library
// Rechnerei des Tilers, ohne KWin: Anordnungen, Lage der Leiste, Treffer unter der Maus, Zielrechteck.

// je Feld [links, oben, Breite, Höhe] als Anteil der Arbeitsfläche
var ANORDNUNGEN = [
    { name: "Ganz",          felder: [[0, 0, 1, 1]] },
    { name: "Hälften",       felder: [[0, 0, 0.5, 1], [0.5, 0, 0.5, 1]] },
    { name: "Drittel",       felder: [[0, 0, 1/3, 1], [1/3, 0, 1/3, 1], [2/3, 0, 1/3, 1]] },
    { name: "Breit + schmal", felder: [[0, 0, 2/3, 1], [2/3, 0, 1/3, 1]] },
    { name: "Viertel",       felder: [[0, 0, 0.5, 0.5], [0.5, 0, 0.5, 0.5], [0, 0.5, 0.5, 0.5], [0.5, 0.5, 0.5, 0.5]] },
    { name: "Groß + zwei",   felder: [[0, 0, 0.6, 1], [0.6, 0, 0.4, 0.5], [0.6, 0.5, 0.4, 0.5]] },
    { name: "Mitte",         felder: [[0.2, 0.1, 0.6, 0.8]] }
];
var KARTE_B = 128, KARTE_H = 76, LUECKE = 12, RAND = 14, SCHRIFT = 24, OBEN = 16;

// Die Leiste sitzt oben mittig auf der Arbeitsfläche (Koordinaten relativ zu ihr)
function leiste(breite) {
    var n = ANORDNUNGEN.length, b = n * KARTE_B + (n - 1) * LUECKE + 2 * RAND;
    var massstab = Math.min(1, (breite - 2 * OBEN) / b);
    return { x: (breite - b * massstab) / 2, y: OBEN, b: b * massstab, h: (KARTE_H + 2 * RAND + SCHRIFT) * massstab, massstab: massstab };
}

// Welches Feld liegt unter der Maus? mx/my relativ zur Arbeitsfläche; null, wenn keines
function treffer(mx, my, breite) {
    var l = leiste(breite), x = (mx - l.x) / l.massstab, y = (my - l.y) / l.massstab - RAND;
    for (var a = 0; a < ANORDNUNGEN.length; a++) {
        var rx = (x - RAND - a * (KARTE_B + LUECKE)) / KARTE_B, ry = y / KARTE_H;
        if (rx < 0 || rx >= 1 || ry < 0 || ry >= 1) continue;
        var felder = ANORDNUNGEN[a].felder;
        for (var f = 0; f < felder.length; f++) {
            var q = felder[f];
            if (rx >= q[0] && rx < q[0] + q[2] && ry >= q[1] && ry < q[1] + q[3]) return { a: a, f: f };
        }
    }
    return null;
}

// Rechteck eines Feldes auf der Arbeitsfläche, mit gleichem Abstand außen und zwischen den Fenstern
function ziel(flaeche, feld, abstand) {
    var links = feld[0] < 0.001 ? abstand : abstand / 2, oben = feld[1] < 0.001 ? abstand : abstand / 2;
    var rechts = feld[0] + feld[2] > 0.999 ? abstand : abstand / 2, unten = feld[1] + feld[3] > 0.999 ? abstand : abstand / 2;
    var x = Math.round(flaeche.x + feld[0] * flaeche.width + links), y = Math.round(flaeche.y + feld[1] * flaeche.height + oben);
    return { x: x, y: y,
             width: Math.round(flaeche.x + (feld[0] + feld[2]) * flaeche.width - rechts) - x,
             height: Math.round(flaeche.y + (feld[1] + feld[3]) * flaeche.height - unten) - y };
}
