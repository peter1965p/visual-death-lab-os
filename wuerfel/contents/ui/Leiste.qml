// Vier kleine Bildschirme unter dem Würfel: live, mit den Fensternamen darunter.
import QtQuick

Row {
    id: leiste

    required property var quellen          // Texturquellen wie beim Würfel
    property var inhalte: []               // je Desktop eine Liste von Fensternamen
    property int aktiv: 0
    property real bildBreite: 300
    property real verhaeltnis: 9 / 16
    signal angeklickt(int nummer)

    spacing: bildBreite * 0.12

    Repeater {
        model: leiste.quellen.filter(q => q !== null).length
        delegate: Column {
            id: schirm
            required property int index
            readonly property bool dran: index === leiste.aktiv
            width: leiste.bildBreite
            spacing: 0
            scale: dran ? 1.08 : 1
            Behavior on scale { NumberAnimation { duration: 180 } }

            Rectangle {   // Gehäuse
                width: parent.width
                height: (parent.width - 12) * leiste.verhaeltnis + 12
                radius: 8
                color: "#05080f"
                border.width: 1
                border.color: schirm.dran ? "#ff8a1f" : "#2f7df6"
                ShaderEffectSource {
                    anchors { fill: parent; margins: 6 }
                    sourceItem: leiste.quellen[schirm.index]
                    live: true
                }
                MouseArea { anchors.fill: parent; onClicked: leiste.angeklickt(schirm.index) }
            }
            Rectangle { anchors.horizontalCenter: parent.horizontalCenter; width: 16; height: 12; color: "#26334f" }
            Rectangle { anchors.horizontalCenter: parent.horizontalCenter; width: parent.width * 0.3; height: 5; radius: 2; color: "#26334f" }

            Item { width: 1; height: 8 }
            Text {
                width: parent.width; horizontalAlignment: Text.AlignHCenter
                text: "Arbeitsfläche " + (schirm.index + 1)
                color: schirm.dran ? "#ff8a1f" : "#e6edf7"; font.pixelSize: 17; font.bold: true; style: Text.Outline; styleColor: "#05080f"
            }
            Column {
              width: parent.width
              height: 76
              Repeater {
                model: {
                    var l = leiste.inhalte[schirm.index] || []
                    if (l.length === 0) return ["– leer –"]
                    return l.length > 4 ? l.slice(0, 3).concat(["+ " + (l.length - 3) + " weitere"]) : l
                }
                delegate: Text {
                    required property string modelData
                    width: schirm.width; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight
                    text: modelData; color: "#e6edf7"; font.pixelSize: 13; style: Text.Outline; styleColor: "#05080f"
                }
              }
            }
        }
    }
}
