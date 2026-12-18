// Visual Death Tiler: Beim Ziehen eines Fensters erscheint oben die Leiste; über einem Feld loslassen.
import QtQuick
import org.kde.kwin
import org.kde.plasma.core as PlasmaCore
import "../code/logik.js" as Logik

Item {
    id: wurzel
    property var fenster: null
    property rect flaeche: Qt.rect(0, 0, 100, 100)
    property var wahl: null
    readonly property int abstand: 8

    function anfang(w) {
        if (!w.move || !w.normalWindow || !w.moveable || !w.resizeable)
            return;
        fenster = w;
        wahl = null;
        schritt();
        anzeige.visible = true;
    }
    function schritt() {
        if (!fenster)
            return;
        flaeche = Workspace.clientArea(KWin.MaximizeArea, fenster);
        var maus = Workspace.cursorPos;
        wahl = Logik.treffer(maus.x - flaeche.x, maus.y - flaeche.y, flaeche.width);
    }
    function ende(w) {
        if (w !== fenster)
            return;
        schritt();
        anzeige.visible = false;
        if (wahl) {
            var z = Logik.ziel(flaeche, Logik.ANORDNUNGEN[wahl.a].felder[wahl.f], abstand);
            w.setMaximize(false, false);
            w.frameGeometry = Qt.rect(z.x, z.y, z.width, z.height);
        }
        fenster = null;
        wahl = null;
    }
    function verbinden(w) {
        w.interactiveMoveResizeStarted.connect(function () { wurzel.anfang(w); });
        w.interactiveMoveResizeStepped.connect(function () { wurzel.schritt(); });
        w.interactiveMoveResizeFinished.connect(function () { wurzel.ende(w); });
    }

    Component.onCompleted: {
        for (var i = 0; i < Workspace.stackingOrder.length; i++)
            verbinden(Workspace.stackingOrder[i]);
        Workspace.windowAdded.connect(verbinden);
        console.log("vdtiler bereit");
    }

    PlasmaCore.Dialog {
        id: anzeige
        location: PlasmaCore.Types.Desktop
        type: PlasmaCore.Dialog.OnScreenDisplay
        flags: Qt.X11BypassWindowManagerHint | Qt.FramelessWindowHint
        backgroundHints: PlasmaCore.Types.NoBackground
        outputOnly: true
        visible: false
        x: wurzel.flaeche.x
        y: wurzel.flaeche.y

        mainItem: Item {
            width: wurzel.flaeche.width
            height: wurzel.flaeche.height

            // Vorschau, wo das Fenster landet
            Rectangle {
                readonly property var platz: wurzel.wahl ? Logik.ziel(wurzel.flaeche, Logik.ANORDNUNGEN[wurzel.wahl.a].felder[wurzel.wahl.f], wurzel.abstand) : null
                visible: platz !== null
                x: platz ? platz.x - wurzel.flaeche.x : 0
                y: platz ? platz.y - wurzel.flaeche.y : 0
                width: platz ? platz.width : 0
                height: platz ? platz.height : 0
                radius: 14
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0.0; color: "#f5a623" }
                    GradientStop { position: 0.5; color: "#5aa0e6" }
                    GradientStop { position: 1.0; color: "#b57bee" }
                }
                Rectangle { anchors.fill: parent; anchors.margins: 3; radius: 11; color: "#c01a1c22" }
                Behavior on x { NumberAnimation { duration: 90 } }
                Behavior on y { NumberAnimation { duration: 90 } }
                Behavior on width { NumberAnimation { duration: 90 } }
                Behavior on height { NumberAnimation { duration: 90 } }
            }

            // Leiste mit den Anordnungen
            Item {
                readonly property var lage: Logik.leiste(wurzel.flaeche.width)
                x: lage.x
                y: lage.y
                scale: lage.massstab
                transformOrigin: Item.TopLeft
                width: lage.b / lage.massstab
                height: lage.h / lage.massstab

                Rectangle { anchors.fill: parent; radius: 18; color: "#e61a1c22"; border.color: "#565b6b" }
                Repeater {
                    model: Logik.ANORDNUNGEN
                    delegate: Item {
                        id: karte
                        required property var modelData
                        required property int index
                        readonly property bool aktiv: wurzel.wahl !== null && wurzel.wahl.a === index
                        x: Logik.RAND + index * (Logik.KARTE_B + Logik.LUECKE)
                        y: Logik.RAND
                        width: Logik.KARTE_B
                        height: Logik.KARTE_H
                        Repeater {
                            model: karte.modelData.felder
                            delegate: Rectangle {
                                required property var modelData
                                required property int index
                                x: modelData[0] * Logik.KARTE_B + 2
                                y: modelData[1] * Logik.KARTE_H + 2
                                width: modelData[2] * Logik.KARTE_B - 4
                                height: modelData[3] * Logik.KARTE_H - 4
                                radius: 6
                                color: karte.aktiv && wurzel.wahl.f === index ? "#f5a623" : karte.aktiv ? "#5aa0e6" : "#3a3f4d"
                            }
                        }
                        Text {
                            anchors.horizontalCenter: parent.horizontalCenter
                            y: Logik.KARTE_H + 7
                            text: karte.modelData.name
                            color: karte.aktiv ? "#f5a623" : "#c3c8d6"
                            font.pixelSize: 13
                        }
                    }
                }
            }
        }
    }
}
