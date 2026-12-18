// Vorschau beim Drüberfahren: je Monitor ein kleiner Bildschirm mit den Fenstern dieser Arbeitsfläche.
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.pipewire as PipeWire
import org.kde.taskmanager as TaskManager

Item {
    id: vorschau

    property int nummer: 1
    property var fenster: []          // Fenster dieser Arbeitsfläche
    property var monitore: []         // [{x, y, breite, hoehe, hier, zuSehen}]
    property bool an: false           // Live-Bilder nur, solange die Vorschau offen ist

    readonly property real bildBreite: 300

    // Plasma bemisst das Fenster nach implicitWidth/implicitHeight
    implicitWidth: spalte.implicitWidth + 12
    implicitHeight: spalte.implicitHeight + 12
    width: implicitWidth
    height: implicitHeight

    Column {
        id: spalte
        anchors.centerIn: parent
        spacing: 6

        Text {
            text: "Arbeitsfläche " + vorschau.nummer
            color: Kirigami.Theme.textColor
            font.pixelSize: 14; font.bold: true
        }

        Row {
            spacing: 10
            Repeater {
                model: vorschau.monitore
                delegate: Column {
                    id: monitor
                    required property var modelData
                    readonly property real k: vorschau.bildBreite / modelData.breite
                    readonly property var drauf: vorschau.fenster
                        .filter(f => f.schirm.x === modelData.x && f.schirm.y === modelData.y)
                        .sort((a, b) => b.stapel - a.stapel)     // oberstes zuerst
                    readonly property color farbe: modelData.hier ? "#ff8a1f" : "#2f7df6"

                    spacing: 4

                    Text {
                        text: (monitor.modelData.hier ? "Dieser Monitor" : "Anderer Monitor")
                              + (monitor.modelData.zuSehen ? " · zu sehen" : "")
                        color: monitor.farbe
                        font.pixelSize: 11; font.bold: true
                    }

                    Rectangle {
                        width: vorschau.bildBreite
                        height: monitor.modelData.hoehe * monitor.k
                        color: "#050910"
                        border.width: 1
                        border.color: monitor.farbe
                        clip: true

                        Text {
                            anchors.centerIn: parent
                            visible: monitor.drauf.every(f => f.klein)
                            text: "leer"
                            color: "#60708f"; font.pixelSize: 11
                        }

                        Repeater {
                            model: monitor.drauf
                            delegate: Rectangle {
                                id: bild
                                required property var modelData
                                visible: !modelData.klein
                                x: (modelData.geo.x - monitor.modelData.x) * monitor.k
                                y: (modelData.geo.y - monitor.modelData.y) * monitor.k
                                width: modelData.geo.width * monitor.k
                                height: modelData.geo.height * monitor.k
                                z: modelData.stapel
                                color: live.ready ? "transparent" : "#17223b"
                                border.width: live.ready ? 0 : 1
                                border.color: "#2f7df6"

                                Kirigami.Icon {
                                    anchors.centerIn: parent
                                    visible: !live.ready
                                    width: Math.min(32, parent.width, parent.height); height: width
                                    source: bild.modelData.symbol
                                }
                                TaskManager.ScreencastingRequest {
                                    id: strom
                                    uuid: vorschau.an && !bild.modelData.klein ? bild.modelData.kennung : ""
                                }
                                PipeWire.PipeWireSourceItem {
                                    id: live
                                    anchors.fill: parent
                                    visible: nodeId > 0
                                    nodeId: strom.nodeId
                                }
                            }
                        }
                    }

                    Repeater {
                        model: monitor.drauf.slice(0, 6)
                        delegate: Row {
                            id: zeile
                            required property var modelData
                            spacing: 4
                            opacity: modelData.klein ? 0.5 : 1
                            Kirigami.Icon { width: 16; height: 16; source: zeile.modelData.symbol }
                            Text {
                                width: vorschau.bildBreite - 20
                                text: zeile.modelData.titel + (zeile.modelData.klein ? "  (minimiert)" : "")
                                textFormat: Text.PlainText
                                elide: Text.ElideRight
                                color: Kirigami.Theme.textColor
                                font.pixelSize: 11
                            }
                        }
                    }
                    Text {
                        visible: monitor.drauf.length > 6
                        text: "+" + (monitor.drauf.length - 6) + " weitere"
                        color: "#60708f"; font.pixelSize: 11
                    }
                }
            }
        }
    }
}
