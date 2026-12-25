const fs = require("fs");
const q = fs.readFileSync(process.argv[2], "utf8");
const a = q.indexOf("    function raster()"), b = q.indexOf("    function ergebnisStarten");
const code = q.slice(a, b);
const GridView = { Contain: 1 };
function grid(count, breite, zelle) { return { count, width: breite, cellWidth: zelle, currentIndex: -1, positionViewAtIndex() {} }; }
const log = [];
const mk = () => {
  const ctx = {
    ansicht: { alle: false, sektion: 0, tastatur: false },
    angeheftetRaster: grid(14, 936, 156), empfohlen: grid(6, 896, 448), alleRaster: grid(40, 936, 156),
    angeheftet: { trigger: (i) => log.push("an" + i) }, zuletzt: { trigger: (i) => log.push("zu" + i) },
    dash: { visible: true },
  };
  ctx.alleRaster.model = { trigger: (i) => log.push("al" + i) };
  const f = new Function("ctx", "GridView", "with(ctx){" + code + "; return {navigieren, rasterStarten, raster};}");
  const api = f(ctx, GridView);
  return [ctx, api];
};
let ok = 0, fail = 0;
const eq = (n, got, want) => { if (JSON.stringify(got) === JSON.stringify(want)) ok++; else { fail++; console.log("FEHLER", n, "got", got, "want", want); } };
{ // Start: erste Taste markiert Index 0
  const [c, k] = mk(); k.navigieren("rechts"); eq("start", c.angeheftetRaster.currentIndex, 0); eq("tastatur", c.ansicht.tastatur, true);
  k.navigieren("rechts"); k.navigieren("rechts"); eq("rechts", c.angeheftetRaster.currentIndex, 2);
  k.navigieren("runter"); eq("runter", c.angeheftetRaster.currentIndex, 8);
  k.navigieren("hoch"); eq("hoch", c.angeheftetRaster.currentIndex, 2);
  k.navigieren("links"); k.navigieren("links"); k.navigieren("links"); eq("links stoppt bei 0", c.angeheftetRaster.currentIndex, 0);
  k.navigieren("hoch"); eq("hoch oben bleibt", c.angeheftetRaster.currentIndex, 0);
}
{ // 14 angeheftet in 6 Spalten = 3 Zeilen, die letzte hat 2: von Index 8 (Zeile 2) runter -> Index 14 gibt es nicht -> Empfohlen
  const [c, k] = mk(); c.angeheftetRaster.currentIndex = 8; k.navigieren("runter");
  eq("zu Empfohlen", [c.ansicht.sektion, c.empfohlen.currentIndex, c.angeheftetRaster.currentIndex], [1, 0, -1]);
  k.navigieren("runter"); eq("Empfohlen eine Zeile tiefer", c.empfohlen.currentIndex, 2);
  k.navigieren("hoch"); k.navigieren("hoch");
  eq("zurück nach oben", [c.ansicht.sektion, c.angeheftetRaster.currentIndex, c.empfohlen.currentIndex], [0, 12, -1]);
}
{ // Enter startet das markierte Programm je Bereich
  const [c, k] = mk(); c.angeheftetRaster.currentIndex = 3; k.rasterStarten(); eq("angeheftet", log.pop(), "an3"); eq("dash zu", c.dash.visible, false);
  const [c2, k2] = mk(); c2.ansicht.sektion = 1; c2.empfohlen.currentIndex = 4; k2.rasterStarten(); eq("zuletzt", log.pop(), "zu4");
  const [c3, k3] = mk(); c3.ansicht.alle = true; c3.alleRaster.currentIndex = 7; k3.rasterStarten(); eq("alle", log.pop(), "al7");
  const [c4, k4] = mk(); k4.rasterStarten(); eq("nichts markiert startet nichts", log.length, 0);
}
{ // Alle Programme: wandert im großen Raster, wechselt nie den Bereich
  const [c, k] = mk(); c.ansicht.alle = true; k.navigieren("runter"); k.navigieren("runter"); eq("alle runter", c.alleRaster.currentIndex, 6);
  c.alleRaster.currentIndex = 38; k.navigieren("runter"); eq("alle am Ende", c.alleRaster.currentIndex, 38);
}
console.log(ok + " ok, " + fail + " Fehler"); process.exit(fail ? 1 : 0);
