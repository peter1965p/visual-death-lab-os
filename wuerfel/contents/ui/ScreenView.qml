import QtQuick
import org.kde.kwin as KWinComponents

Item {
    id: root
    focus: true

    readonly property QtObject targetScreen: KWinComponents.SceneView.screen
    property int start: 0
    property bool bereit: false
    property var quellen: [null, null, null, null]

    // Texturquellen: liegen hinter dem Würfel und werden von ihm verdeckt
    Repeater {
        id: flaechen
        model: Math.min(4, KWinComponents.Workspace.desktops.length)
        DesktopView {
            required property int index
            readonly property QtObject targetScreen: root.targetScreen
            desktop: KWinComponents.Workspace.desktops[index]
            width: root.width
            height: root.height
            layer.enabled: true
        }
        onItemAdded: root.sammeln()
        onItemRemoved: root.sammeln()
    }
    function sammeln() {
        var l = [null, null, null, null]
        for (var i = 0; i < flaechen.count; i++) l[i] = flaechen.itemAt(i)
        quellen = l
    }

    // deckt die Texturquellen ab und liegt hinter dem Würfel
    Hintergrund { anchors.fill: parent; bild: effect.configuration.Hintergrund }

    Szene {
        id: wuerfel
        anchors.fill: parent
        quellen: root.quellen
        animiert: false
        offen: root.bereit && effect.activated
    }

    function namen() {
        var res = [[], [], [], []]
        var fenster = KWinComponents.Workspace.windows
        for (var d = 0; d < Math.min(4, KWinComponents.Workspace.desktops.length); d++) {
            var desk = KWinComponents.Workspace.desktops[d]
            for (var i = 0; i < fenster.length; i++) {
                var w = fenster[i]
                if (w.normalWindow && w.output === targetScreen && w.desktops.indexOf(desk) >= 0)
                    res[d].push(w.caption)
            }
        }
        return res
    }

    Component.onCompleted: {
        var jetzt = KWinComponents.Workspace.currentDesktopForScreen(targetScreen)
        var i = KWinComponents.Workspace.desktops.indexOf(jetzt)
        start = i >= 0 && i < 4 ? i : 0
        wuerfel.front = start
        schirme.inhalte = namen()
        forceActiveFocus()
        Qt.callLater(function () { wuerfel.animiert = true; root.bereit = true })
    }

    function anzahl() { return Math.min(4, KWinComponents.Workspace.desktops.length) }
    function seite() { return ((wuerfel.front % 4) + 4) % 4 }
    function dreheLokal(i) {                                  // diesen Würfel auf dem kurzen Weg zu Seite i
        var d = (((i - seite()) % 4) + 4) % 4
        wuerfel.front += d === 3 ? -1 : d
    }
    function zeige(i) {
        if (i >= anzahl()) return
        if (effect.gekoppelt) effect.zeigeAlle(i)
        else dreheLokal(i)
    }
    function weiter(r) {
        var s = seite()
        do { s = (((s + r) % 4) + 4) % 4 } while (s >= anzahl())   // leere Seiten überspringen
        zeige(s)
    }

    Connections {
        target: effect
        function onZeigeAlle(i) { root.dreheLokal(i) }
        function onZurueck() { root.dreheLokal(root.start) }
        function onUebernehmen() {
            var d = KWinComponents.Workspace.desktops[root.seite()]
            if (d) KWinComponents.Workspace.setCurrentDesktopForScreen(d, root.targetScreen)
        }
    }

    MouseArea {
        anchors.fill: parent
        onClicked: effect.waehlen()
        onWheel: (w) => root.weiter(w.angleDelta.y < 0 ? 1 : -1)
    }

    Leiste {
        id: schirme
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: root.height * 0.035 }
        quellen: root.quellen
        aktiv: ((wuerfel.front % 4) + 4) % 4
        bildBreite: root.width * 0.15
        verhaeltnis: root.height / root.width
        opacity: wuerfel.offen ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 300 } }
        // erster Klick dreht den Würfel dorthin, Klick auf den vorderen übernimmt
        onAngeklickt: (n) => n === aktiv ? effect.waehlen() : root.zeige(n)
    }

    Keys.onPressed: (e) => {
        if (e.key === Qt.Key_Left) root.weiter(-1)
        else if (e.key === Qt.Key_Right) root.weiter(1)
        else if (e.key >= Qt.Key_1 && e.key <= Qt.Key_4) root.zeige(e.key - Qt.Key_1)
        else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter || e.key === Qt.Key_Space) effect.waehlen()
        else if (e.key === Qt.Key_Escape) effect.abbrechen()
        else return
        e.accepted = true
    }
}
