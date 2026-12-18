// Arbeitsflächen in der Leiste. Orange: dieser Monitor. Blaue Füllung: ein anderer Monitor steht dort.
// Umgeschaltet wird über Kurzbefehle, die der Würfel-Effekt bereitstellt (ein Widget darf das nicht selbst).
import QtQuick
import QtQuick.Layouts
import QtQuick.Window
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasma5support as P5Support
import org.kde.taskmanager as TaskManager
import org.kde.kirigami as Kirigami

PlasmoidItem {
    id: root

    readonly property color blau: "#2f7df6"
    readonly property color orange: "#ff8a1f"
    property int stand: 0                  // zählt hoch, wenn sich die Fenster ändern
    property int wechsel: 0                // zählt hoch, wenn sich eine Arbeitsfläche ändert

    preferredRepresentation: fullRepresentation
    Plasmoid.constraintHints: Plasmoid.CanFillArea   // volle Leistenhöhe, wie die Programmkacheln

    TaskManager.VirtualDesktopInfo {
        id: info
        onCurrentDesktopChanged: root.wechsel++
        onCurrentDesktopForScreenChanged: root.wechsel++
    }
    TaskManager.ActivityInfo { id: aktivitaet }
    TaskManager.TasksModel {
        id: fenster
        filterByVirtualDesktop: false
        filterByActivity: true
        activity: aktivitaet.currentActivity
        groupMode: TaskManager.TasksModel.GroupDisabled
    }
    Instantiator {
        id: liste
        model: fenster
        delegate: QtObject {
            required property var model
            readonly property var wo: model.VirtualDesktops
            readonly property bool ueberall: model.IsOnAllVirtualDesktops === true
            readonly property var symbol: model.decoration
            readonly property string app: model.AppId || ""
            readonly property string titel: model.display || ""
            readonly property rect geo: model.Geometry
            readonly property rect schirm: model.ScreenGeometry
            readonly property bool klein: model.IsMinimized === true
            readonly property int stapel: model.StackingOrder
            readonly property string kennung: model.WinIdList ? String(model.WinIdList[0]) : ""
            onWoChanged: root.stand++
            onTitelChanged: root.stand++
            onGeoChanged: root.stand++
            onSchirmChanged: root.stand++
            onKleinChanged: root.stand++
            onStapelChanged: root.stand++
        }
        onObjectAdded: root.stand++
        onObjectRemoved: root.stand++
    }

    P5Support.DataSource { id: befehl; engine: "executable"; onNewData: (q) => disconnectSource(q) }
    function kurzbefehl(name) {
        befehl.connectSource("qdbus6 org.kde.kglobalaccel /component/kwin org.kde.kglobalaccel.Component.invokeShortcut '"
                             + name + "' # " + Date.now())
    }

    // alle Fenster einer Arbeitsfläche, über alle Monitore
    function aufFlaeche(id) {
        var ergebnis = []
        for (var i = 0; i < liste.count; i++) {
            var f = liste.objectAt(i)
            if (!f || !(f.ueberall || (f.wo && f.wo.indexOf(id) >= 0))) continue
            ergebnis.push({ titel: f.titel, symbol: f.symbol, geo: f.geo, schirm: f.schirm,
                            klein: f.klein, stapel: f.stapel, kennung: f.kennung })
        }
        return ergebnis
    }

    // je Programm ein Symbol (nur die Fenster auf dem Monitor der Leiste)
    function programme(id) {
        var hier = Plasmoid.containment.screenGeometry
        var gesehen = {}, ergebnis = []
        for (var i = 0; i < liste.count; i++) {
            var f = liste.objectAt(i)
            if (!f || f.ueberall || !f.wo || f.wo.indexOf(id) < 0 || gesehen[f.app]) continue
            if (f.schirm.x !== hier.x || f.schirm.y !== hier.y) continue
            gesehen[f.app] = true
            ergebnis.push(f.symbol)
        }
        return ergebnis
    }

    fullRepresentation: Item {
        id: flaeche
        readonly property string monitor: Screen.name
        readonly property var hier: { root.wechsel; return info.currentDesktopByScreenName(monitor) }
        readonly property var anderswo: {
            root.wechsel
            return Qt.application.screens.filter(s => s.name !== monitor).map(s => info.currentDesktopByScreenName(s.name))
        }

        Layout.minimumWidth: reihe.implicitWidth + 4
        Layout.preferredWidth: reihe.implicitWidth + 4
        Layout.fillHeight: true

        function schalte(nummer) { root.kurzbefehl("VDW-" + monitor + "-" + (nummer + 1)) }

        Row {
            id: reihe
            anchors.centerIn: parent
            spacing: 4
            Repeater {
                model: info.desktopIds
                delegate: Rectangle {
                    id: kachel
                    required property var modelData
                    required property int index
                    readonly property bool dran: flaeche.hier == modelData
                    readonly property bool fremd: flaeche.anderswo.indexOf(modelData) >= 0
                    readonly property var symbole: { root.stand; return root.programme(modelData) }

                    height: Math.min(flaeche.height - 2, 42)
                    width: Math.max(height * 1.25, inhalt.implicitWidth + 10)
                    radius: 4
                    color: dran ? "#40ff8a1f" : fremd ? "#482f7df6" : maus.containsMouse ? "#22ffffff" : "transparent"
                    border.width: 1
                    border.color: dran ? root.orange : root.blau

                    Row {
                        id: inhalt
                        anchors.centerIn: parent
                        spacing: 2
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: kachel.index + 1
                            color: kachel.dran ? root.orange : Kirigami.Theme.textColor
                            font.pixelSize: 12; font.bold: true
                        }
                        Repeater {
                            model: kachel.symbole.slice(0, 3)
                            delegate: Kirigami.Icon {
                                required property var modelData
                                anchors.verticalCenter: parent.verticalCenter
                                width: 16; height: 16
                                source: modelData
                            }
                        }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            visible: kachel.symbole.length > 3
                            text: "+" + (kachel.symbole.length - 3)
                            color: Kirigami.Theme.textColor; font.pixelSize: 10
                        }
                    }

                    PlasmaCore.ToolTipArea {
                        id: tipp
                        anchors.fill: parent
                        location: Plasmoid.location
                        mainItem: Vorschau {
                            nummer: kachel.index + 1
                            an: tipp.containsMouse
                            fenster: { root.stand; return root.aufFlaeche(kachel.modelData) }
                            monitore: {
                                root.wechsel
                                return Array.from(Qt.application.screens)
                                    .sort((a, b) => a.virtualX - b.virtualX)
                                    .map(m => ({ x: m.virtualX, y: m.virtualY, breite: m.width, hoehe: m.height,
                                                 hier: m.name === flaeche.monitor,
                                                 zuSehen: info.currentDesktopByScreenName(m.name) == kachel.modelData }))
                            }
                        }

                        MouseArea {
                            id: maus
                            anchors.fill: parent
                            hoverEnabled: true
                            acceptedButtons: Qt.LeftButton | Qt.RightButton
                            onClicked: (m) => m.button === Qt.RightButton ? root.kurzbefehl("VDWuerfel") : flaeche.schalte(kachel.index)
                            onWheel: (w) => {
                                var n = info.desktopIds.length
                                var i = info.desktopIds.indexOf(flaeche.hier)
                                flaeche.schalte((i + (w.angleDelta.y < 0 ? 1 : n - 1)) % n)
                            }
                        }
                    }
                }
            }
        }
    }
}
