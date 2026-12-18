// Konsole hängt oben mittig. Neue Fenster bekommen diese Größe, beim Wiederholen bleibt deine eigene Größe.
const BREITE = 0.7, HOEHE = 0.55;

function passt(w) { return String(w.resourceClass) === "org.kde.konsole" && w.normalWindow && !w.transient; }

// neue Fenster dort, wo du gerade bist; wiederholte bleiben auf ihrem Monitor
function flaeche(w, neu) { return workspace.clientArea(KWin.PlacementArea, neu ? workspace.activeScreen : w.output, workspace.currentDesktop); }

function andocken(w, neu) {
    const a = flaeche(w, neu), g = w.frameGeometry;
    const breite = neu ? Math.round(a.width * BREITE) : Math.min(g.width, a.width);
    const hoehe = neu ? Math.round(a.height * HOEHE) : Math.min(g.height, a.height);
    w.frameGeometry = { x: a.x + Math.round((a.width - breite) / 2), y: a.y, width: breite, height: hoehe };
}

function merken(w) {
    if (!passt(w)) return;
    w.minimizedChanged.connect(() => { if (!w.minimized) andocken(w, false); });
}

workspace.windowList().forEach(merken);          // vorhandene nicht verschieben
workspace.windowAdded.connect((w) => { if (passt(w)) { andocken(w, true); merken(w); } });
