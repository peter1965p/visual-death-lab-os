// Visual Death Start: Startmenü als Mischung aus Windows (angeheftete Programme, Empfohlen), macOS (Spotlight-Suche, Programmraster auf mattiertem Hintergrund)
// und Linux (Kategorien). Farben des Systems: Blau #2f7df6, Orange #ff8a1f.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.plasma5support as P5Support
import org.kde.plasma.private.kicker as Kicker
import org.kde.kirigami as Kirigami

PlasmoidItem {
    id: root

    readonly property color blau: "#2f7df6"
    readonly property color orange: "#ff8a1f"
    readonly property color karte: "#f2101830"
    readonly property color flaeche: "#1a2440"
    readonly property color rand: "#2a3760"
    readonly property color text: "#e8ecf8"
    readonly property color textLeise: "#8d99bd"

    property string benutzer: ""
    property string kontoName: ""

    preferredRepresentation: compactRepresentation
    Plasmoid.icon: "visualdeath-start"
    Plasmoid.constraintHints: Plasmoid.CanFillArea

    Kicker.SimpleFavoritesModel {
        id: angeheftet
        enabled: true
        maxFavorites: 24
        favorites: Plasmoid.configuration.favoriteApps
        onFavoritesChanged: Plasmoid.configuration.favoriteApps = favorites
    }
    Kicker.AppsModel {
        id: alleApps
        autoPopulate: true
        flat: true
        sorted: true
        showSeparators: false
        showTopLevelItems: true
        appletInterface: root
    }
    Kicker.AppsModel {
        id: kategorien
        autoPopulate: true
        flat: false
        sorted: true
        showSeparators: false
        showTopLevelItems: false
        appletInterface: root
    }
    Kicker.RecentUsageModel {
        id: zuletzt
        ordering: Kicker.RecentUsageModel.Recent
        shownItems: Kicker.RecentUsageModel.AppsAndDocs
    }
    Kicker.SystemModel { id: system }
    Kicker.RunnerModel {
        id: suche
        appletInterface: root
        mergeResults: true
        runners: ["krunner_services", "calculator", "unitconverter", "krunner_recentdocuments", "krunner_systemsettings", "krunner_bookmarks"]
        // Bei zusammengeführten Ergebnissen liefert das Modell eine einzige Zeile; deren Untermodell ist die eigentliche Trefferliste
        onCountChanged: root.ergebnisModell = count > 0 ? modelForRow(0) : null
    }
    property var ergebnisModell: null

    P5Support.DataSource {
        id: konto
        engine: "executable"
        connectedSources: ["id -un; getent passwd $(id -un) | cut -d: -f5 | cut -d, -f1"]
        onNewData: (quelle, daten) => {
            var z = (daten.stdout || "").trim().split("\n")
            root.benutzer = z[0] || ""
            root.kontoName = (z[1] || z[0] || "")
            disconnectSource(quelle)
        }
    }

    // Plasma zeigt die Schaltfläche in der Leiste nur, wenn es auch eine Vollansicht gibt; das eigentliche Menü ist das Dashboard-Fenster
    fullRepresentation: Item { implicitWidth: 1; implicitHeight: 1 }
    Plasmoid.onActivated: dash.toggle()
    // Meta-Taste und Alt+F1 lösen „activated“ aus (öffnet das Dashboard) und klappen zusätzlich ein leeres Popup auf – das klappen wir gleich wieder zu
    onExpandedChanged: {
        if (expanded)
            Qt.callLater(function () { root.expanded = false })
    }

    compactRepresentation: MouseArea {
        id: knopf
        hoverEnabled: true
        implicitWidth: Kirigami.Units.iconSizes.medium + Kirigami.Units.largeSpacing * 2
        implicitHeight: Kirigami.Units.iconSizes.medium   // ohne Höhe zeigt Plasma die Schaltfläche nicht an
        Layout.minimumWidth: implicitWidth
        Layout.minimumHeight: implicitHeight
        onClicked: dash.toggle()
        Kirigami.Icon {
            anchors.fill: parent
            anchors.margins: Math.round(Kirigami.Units.smallSpacing * 0.5)
            source: "visualdeath-start"
            active: knopf.containsMouse
        }
    }

    Kicker.DashboardWindow {
        id: dash
        backgroundColor: Qt.rgba(0.02, 0.03, 0.07, 0.55)
        visualParent: root.compactRepresentationItem
        keyEventProxy: sucheFeld

        onVisibleChanged: {
            if (visible) {
                sucheFeld.text = ""
                ansicht.alle = false
                ansicht.kategorie = -1
                ansicht.sektion = 0
                ansicht.tastatur = false
                angeheftetRaster.currentIndex = -1
                empfohlen.currentIndex = -1
                alleRaster.currentIndex = -1
                sucheFeld.forceActiveFocus()
                einblenden.restart()
            }
        }
        onKeyEscapePressed: {
            if (sucheFeld.text !== "") sucheFeld.text = ""
            else if (ansicht.alle) ansicht.alle = false
            else dash.visible = false
        }

        mainItem: MouseArea {
            id: hintergrund
            anchors.fill: parent
            onClicked: dash.visible = false

            Rectangle {
                id: karteFlaeche
                width: Math.min(parent.width - 40, 940)
                height: Math.min(parent.height - 100, 720)
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 56
                radius: 22
                color: root.karte
                border.width: 1
                border.color: root.rand
                clip: true
                opacity: 0
                scale: 0.96
                transformOrigin: Item.Bottom

                ParallelAnimation {
                    id: einblenden
                    NumberAnimation { target: karteFlaeche; property: "opacity"; from: 0; to: 1; duration: 160 }
                    NumberAnimation { target: karteFlaeche; property: "scale"; from: 0.96; to: 1; duration: 200; easing.type: Easing.OutCubic }
                }

                MouseArea { anchors.fill: parent }  // Klicks auf die Karte schließen das Menü nicht

                // Farbstreifen oben: Blau → Orange
                Rectangle {
                    anchors { left: parent.left; right: parent.right; top: parent.top }
                    height: 3
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0.0; color: root.blau }
                        GradientStop { position: 1.0; color: root.orange }
                    }
                }

                ColumnLayout {
                    anchors.fill: parent
                    anchors.topMargin: 3
                    spacing: 0

                    // ---------- Suche (wie Spotlight) ----------
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.margins: 22
                        Layout.bottomMargin: 14
                        Layout.preferredHeight: 52
                        radius: 26
                        color: root.flaeche
                        border.width: sucheFeld.activeFocus ? 2 : 1
                        border.color: sucheFeld.activeFocus ? root.blau : root.rand

                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 18
                            anchors.rightMargin: 18
                            spacing: 12
                            Kirigami.Icon {
                                source: "search"
                                Layout.preferredWidth: 22
                                Layout.preferredHeight: 22
                                color: root.blau
                                isMask: true
                            }
                            TextField {
                                id: sucheFeld
                                Layout.fillWidth: true
                                background: null
                                color: root.text
                                placeholderText: "Programme, Dateien, Einstellungen suchen oder rechnen …"
                                placeholderTextColor: root.textLeise
                                font.pixelSize: 17
                                selectByMouse: true
                                onTextChanged: {
                                    suche.query = text
                                    ergebnisse.currentIndex = 0
                                }
                                Keys.onDownPressed: ansicht.sucht ? ergebnisse.incrementCurrentIndex() : root.navigieren("runter")
                                Keys.onUpPressed: ansicht.sucht ? ergebnisse.decrementCurrentIndex() : root.navigieren("hoch")
                                // Links und Rechts gehören dem Textcursor, solange etwas im Suchfeld steht
                                Keys.onLeftPressed: (e) => { if (text === "") root.navigieren("links"); else e.accepted = false }
                                Keys.onRightPressed: (e) => { if (text === "") root.navigieren("rechts"); else e.accepted = false }
                                Keys.onReturnPressed: ansicht.sucht ? root.ergebnisStarten(ergebnisse.currentIndex) : root.rasterStarten()
                                Keys.onEnterPressed: ansicht.sucht ? root.ergebnisStarten(ergebnisse.currentIndex) : root.rasterStarten()
                            }
                            Text {
                                visible: sucheFeld.text === ""
                                text: "Esc schließt"
                                color: root.textLeise
                                font.pixelSize: 12
                            }
                        }
                    }

                    // ---------- Inhalt ----------
                    Item {
                        id: ansicht
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        property bool alle: false
                        property int kategorie: -1
                        property int sektion: 0          // Startansicht, mit der Tastatur: 0 = Angeheftet, 1 = Empfohlen
                        property bool tastatur: false    // die Markierung kommt von den Pfeiltasten (die Maus hebt sie wieder auf)
                        onAlleChanged: { alleRaster.currentIndex = -1; tastatur = false }
                        onKategorieChanged: alleRaster.currentIndex = -1
                        readonly property bool sucht: sucheFeld.text !== ""

                        // Suchergebnisse
                        ListView {
                            id: ergebnisse
                            anchors.fill: parent
                            anchors.leftMargin: 22
                            anchors.rightMargin: 22
                            visible: ansicht.sucht
                            clip: true
                            spacing: 2
                            model: root.ergebnisModell
                            currentIndex: 0
                            highlightMoveDuration: 80
                            delegate: Rectangle {
                                width: ListView.view.width
                                height: 52
                                radius: 12
                                color: ListView.isCurrentItem || treffer.containsMouse ? root.flaeche : "transparent"
                                border.width: ListView.isCurrentItem ? 1 : 0
                                border.color: root.orange
                                RowLayout {
                                    anchors.fill: parent
                                    anchors.leftMargin: 12
                                    anchors.rightMargin: 12
                                    spacing: 14
                                    Kirigami.Icon {
                                        source: model.decoration
                                        Layout.preferredWidth: 32
                                        Layout.preferredHeight: 32
                                    }
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        spacing: 0
                                        Text {
                                            text: model.display
                                            color: root.text
                                            font.pixelSize: 15
                                            elide: Text.ElideRight
                                            Layout.fillWidth: true
                                        }
                                        Text {
                                            text: model.description || ""
                                            visible: text !== ""
                                            color: root.textLeise
                                            font.pixelSize: 12
                                            elide: Text.ElideRight
                                            Layout.fillWidth: true
                                        }
                                    }
                                }
                                MouseArea {
                                    id: treffer
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    onClicked: root.ergebnisStarten(index)
                                    onEntered: ergebnisse.currentIndex = index
                                }
                            }
                            Text {
                                anchors.centerIn: parent
                                visible: ergebnisse.count === 0 && !suche.querying && sucheFeld.text !== ""
                                text: "Nichts gefunden"
                                color: root.textLeise
                                font.pixelSize: 15
                            }
                        }

                        // Startansicht: Angeheftet + Empfohlen
                        ColumnLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 22
                            anchors.rightMargin: 22
                            visible: !ansicht.sucht && !ansicht.alle
                            spacing: 6

                            RowLayout {
                                Layout.fillWidth: true
                                Text { text: "ANGEHEFTET"; color: root.blau; font.pixelSize: 12; font.bold: true; font.letterSpacing: 1.5 }
                                Item { Layout.fillWidth: true }
                                Rectangle {
                                    Layout.preferredWidth: alleText.implicitWidth + 28
                                    Layout.preferredHeight: 28
                                    radius: 14
                                    color: alleMaus.containsMouse ? root.flaeche : "transparent"
                                    border.width: 1
                                    border.color: alleMaus.containsMouse ? root.orange : root.rand
                                    Text { id: alleText; anchors.centerIn: parent; text: "Alle Programme  ›"; color: root.orange; font.pixelSize: 13 }
                                    MouseArea { id: alleMaus; anchors.fill: parent; hoverEnabled: true; onClicked: ansicht.alle = true }
                                }
                            }

                            GridView {
                                id: angeheftetRaster
                                Layout.fillWidth: true
                                Layout.preferredHeight: 3 * cellHeight
                                cellWidth: Math.floor(width / 6)
                                cellHeight: 98
                                interactive: false
                                model: angeheftet
                                delegate: Kachel { modell: angeheftet; angeheftetModus: true }
                            }

                            Text {
                                Layout.topMargin: 6
                                text: "EMPFOHLEN"
                                color: root.blau; font.pixelSize: 12; font.bold: true; font.letterSpacing: 1.5
                            }
                            Item {
                                id: empfohlenRahmen
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                            GridView {
                                id: empfohlen
                                width: parent.width
                                // nur ganze Zeilen anzeigen, nichts halb abschneiden
                                height: Math.max(1, Math.floor(empfohlenRahmen.height / cellHeight)) * cellHeight
                                clip: true
                                boundsBehavior: Flickable.StopAtBounds
                                cellWidth: Math.floor(width / 2)
                                cellHeight: 52
                                model: zuletzt
                                delegate: Rectangle {
                                    readonly property bool markiert: ansicht.tastatur && GridView.isCurrentItem
                                    width: empfohlen.cellWidth - 6
                                    height: 48
                                    radius: 12
                                    color: eMaus.containsMouse || markiert ? root.flaeche : "transparent"
                                    border.width: eMaus.containsMouse || markiert ? 1 : 0
                                    border.color: root.orange
                                    RowLayout {
                                        anchors.fill: parent
                                        anchors.leftMargin: 10
                                        anchors.rightMargin: 10
                                        spacing: 12
                                        Kirigami.Icon { source: model.decoration; Layout.preferredWidth: 30; Layout.preferredHeight: 30 }
                                        ColumnLayout {
                                            Layout.fillWidth: true
                                            spacing: 0
                                            Text { text: model.display; color: root.text; font.pixelSize: 14; elide: Text.ElideRight; Layout.fillWidth: true }
                                            Text { text: model.description || "Zuletzt verwendet"; color: root.textLeise; font.pixelSize: 11; elide: Text.ElideRight; Layout.fillWidth: true }
                                        }
                                    }
                                    MouseArea {
                                        id: eMaus
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        onPositionChanged: ansicht.tastatur = false
                                        onClicked: { zuletzt.trigger(index, "", null); dash.visible = false }
                                    }
                                }
                            }
                            }
                        }

                        // Alle Programme: Kategorien (Linux) + Raster (macOS)
                        ColumnLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 22
                            anchors.rightMargin: 22
                            visible: !ansicht.sucht && ansicht.alle
                            spacing: 10

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 10
                                Rectangle {
                                    Layout.preferredWidth: zurueckText.implicitWidth + 28
                                    Layout.preferredHeight: 30
                                    radius: 15
                                    color: zMaus.containsMouse ? root.flaeche : "transparent"
                                    border.width: 1
                                    border.color: zMaus.containsMouse ? root.orange : root.rand
                                    Text { id: zurueckText; anchors.centerIn: parent; text: "‹  Zurück"; color: root.orange; font.pixelSize: 13 }
                                    MouseArea { id: zMaus; anchors.fill: parent; hoverEnabled: true; onClicked: ansicht.alle = false }
                                }
                                Flickable {
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 32
                                    contentWidth: chips.implicitWidth
                                    clip: true
                                    flickableDirection: Flickable.HorizontalFlick
                                    Row {
                                        id: chips
                                        spacing: 8
                                        Repeater {
                                            model: [{ "name": "Alle", "nr": -1 }].concat(root.kategorienListe)
                                            delegate: Rectangle {
                                                required property var modelData
                                                height: 30
                                                width: chipText.implicitWidth + 28
                                                radius: 15
                                                color: ansicht.kategorie === modelData.nr ? root.blau : (cMaus.containsMouse ? root.flaeche : "transparent")
                                                border.width: 1
                                                border.color: ansicht.kategorie === modelData.nr ? root.blau : root.rand
                                                Text { id: chipText; anchors.centerIn: parent; text: modelData.name; color: root.text; font.pixelSize: 13 }
                                                MouseArea { id: cMaus; anchors.fill: parent; hoverEnabled: true; onClicked: ansicht.kategorie = modelData.nr }
                                            }
                                        }
                                    }
                                }
                            }

                            GridView {
                                id: alleRaster
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                clip: true
                                cellWidth: Math.floor(width / 6)
                                cellHeight: 98
                                model: ansicht.kategorie < 0 ? alleApps : kategorien.modelForRow(ansicht.kategorie)
                                delegate: Kachel { modell: alleRaster.model; angeheftetModus: false }
                                ScrollBar.vertical: ScrollBar { }
                            }
                        }
                    }

                    // ---------- Fuß: Benutzer + Sitzung ----------
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 62
                        color: "#0a1226"
                        radius: 22   // unten runde Ecken wie die Karte
                        Rectangle { anchors { left: parent.left; right: parent.right; top: parent.top } height: 22; color: "#0a1226" }
                        Rectangle { anchors { left: parent.left; right: parent.right; top: parent.top } height: 1; color: root.rand }
                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 22
                            anchors.rightMargin: 16
                            spacing: 12
                            Rectangle {
                                Layout.preferredWidth: 36
                                Layout.preferredHeight: 36
                                radius: 18
                                color: "transparent"
                                border.width: 2
                                border.color: root.orange
                                Text { anchors.centerIn: parent; text: (root.kontoName || "?").charAt(0).toUpperCase(); color: root.orange; font.pixelSize: 16; font.bold: true }
                            }
                            ColumnLayout {
                                spacing: 0
                                Text { text: root.kontoName; color: root.text; font.pixelSize: 14; font.bold: true }
                                Text { text: "Visual Death OS"; color: root.textLeise; font.pixelSize: 11 }
                            }
                            Item { Layout.fillWidth: true }
                            Repeater {
                                model: system
                                delegate: Rectangle {
                                    required property int index
                                    required property var model
                                    readonly property string kennung: String(model.decoration)
                                    readonly property bool zeigen: /lock-screen|log-out|reboot|shutdown/i.test(kennung)
                                    visible: zeigen
                                    Layout.preferredWidth: zeigen ? 40 : 0
                                    Layout.preferredHeight: 40
                                    radius: 20
                                    color: sMaus.containsMouse ? root.flaeche : "transparent"
                                    border.width: sMaus.containsMouse ? 1 : 0
                                    border.color: /shutdown|reboot/i.test(kennung) ? root.orange : root.blau
                                    Kirigami.Icon {
                                        anchors.centerIn: parent
                                        width: 22; height: 22
                                        source: model.decoration
                                    }
                                    ToolTip.visible: sMaus.containsMouse
                                    ToolTip.text: model.display
                                    MouseArea {
                                        id: sMaus
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        onClicked: { dash.visible = false; system.trigger(index, "", null) }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // Kategorien (Linux-Menüstruktur) für die Auswahl „Alle Programme“
    property var kategorienListe: []
    Connections {
        target: kategorien
        function onCountChanged() { root.kategorienNeu() }
    }
    function kategorienNeu() {
        var l = []
        for (var i = 0; i < kategorien.count; i++)
            l.push({ "name": kategorien.data(kategorien.index(i, 0), Qt.DisplayRole), "nr": i })
        kategorienListe = l
    }
    Component.onCompleted: kategorienNeu()

    // Das Raster, in dem die Pfeiltasten gerade wandern
    function raster() {
        return ansicht.alle ? alleRaster : (ansicht.sektion === 0 ? angeheftetRaster : empfohlen)
    }

    function navigieren(richtung) {
        ansicht.tastatur = true
        var g = raster()
        var n = g.count
        if (n <= 0) return
        if (g.currentIndex < 0) { g.currentIndex = 0; return }
        var sp = Math.max(1, Math.floor(g.width / g.cellWidth))
        var i = g.currentIndex
        if (richtung === "links") {
            i = Math.max(0, i - 1)
        } else if (richtung === "rechts") {
            i = Math.min(n - 1, i + 1)
        } else if (richtung === "runter") {
            if (i + sp < n) {
                i += sp
            } else if (!ansicht.alle && ansicht.sektion === 0 && empfohlen.count > 0) {
                // aus der letzten Zeile der angehefteten Programme nach „Empfohlen“
                ansicht.sektion = 1
                empfohlen.currentIndex = Math.min(empfohlen.count - 1, (i % sp) >= sp / 2 ? 1 : 0)
                angeheftetRaster.currentIndex = -1
                return
            } else {
                return
            }
        } else if (richtung === "hoch") {
            if (i - sp >= 0) {
                i -= sp
            } else if (!ansicht.alle && ansicht.sektion === 1 && angeheftetRaster.count > 0) {
                var zeilen = Math.ceil(angeheftetRaster.count / 6)
                ansicht.sektion = 0
                angeheftetRaster.currentIndex = Math.min(angeheftetRaster.count - 1, (zeilen - 1) * 6 + (i % 2) * 3)
                empfohlen.currentIndex = -1
                return
            } else {
                return
            }
        }
        g.currentIndex = i
        g.positionViewAtIndex(i, GridView.Contain)
    }

    function rasterStarten() {
        var g = raster()
        if (g.currentIndex < 0) return
        if (ansicht.alle) alleRaster.model.trigger(g.currentIndex, "", null)
        else if (ansicht.sektion === 0) angeheftet.trigger(g.currentIndex, "", null)
        else zuletzt.trigger(g.currentIndex, "", null)
        dash.visible = false
    }

    function ergebnisStarten(i) {
        if (!ergebnisModell || i < 0 || i >= ergebnisModell.count) return
        ergebnisModell.trigger(i, "", null)
        dash.visible = false
    }

    // Eine Programmkachel (Symbol + Name); Rechtsklick: anheften/lösen
    component Kachel: Item {
        id: kachel
        required property var model
        required property int index
        property var modell
        property bool angeheftetModus: false
        width: GridView.view.cellWidth
        height: GridView.view.cellHeight

        readonly property bool markiert: ansicht.tastatur && GridView.isCurrentItem

        Rectangle {
            anchors.fill: parent
            anchors.margins: 4
            radius: 14
            color: kMaus.containsMouse || kachel.markiert ? root.flaeche : "transparent"
            border.width: kMaus.containsMouse || kachel.markiert ? 1 : 0
            border.color: root.orange
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 6
                spacing: 4
                Kirigami.Icon {
                    Layout.alignment: Qt.AlignHCenter
                    Layout.preferredWidth: 48
                    Layout.preferredHeight: 48
                    source: kachel.model.decoration
                }
                Text {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    text: String(kachel.model.display).replace(/^Visual Death /, "")
                    color: root.text
                    font.pixelSize: 12
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignTop
                    wrapMode: Text.WordWrap
                    maximumLineCount: 2
                    elide: Text.ElideRight
                }
            }
            MouseArea {
                id: kMaus
                anchors.fill: parent
                hoverEnabled: true
                onPositionChanged: ansicht.tastatur = false
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                onClicked: (maus) => {
                    if (maus.button === Qt.RightButton) {
                        menue.favId = kachel.model.favoriteId || ""
                        menue.istAngeheftet = kachel.angeheftetModus
                        menue.popup()
                    } else {
                        kachel.modell.trigger(kachel.index, "", null)
                        dash.visible = false
                    }
                }
            }
            Menu {
                id: menue
                property string favId: ""
                property bool istAngeheftet: false
                MenuItem {
                    text: menue.istAngeheftet ? "Von Angeheftet lösen" : "An Angeheftet anheften"
                    onTriggered: menue.istAngeheftet ? angeheftet.removeFavorite(menue.favId) : angeheftet.addFavorite(menue.favId)
                }
            }
        }
    }
}
