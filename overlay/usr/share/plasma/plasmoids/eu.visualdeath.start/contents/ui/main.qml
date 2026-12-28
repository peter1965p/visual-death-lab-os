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
        id: kategorien
        autoPopulate: true
        flat: true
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
                        onAlleChanged: { alleRaster.currentIndex = -1; alleRaster.contentY = 0; tastatur = false }
                        onKategorieChanged: { alleRaster.currentIndex = -1; alleRaster.contentY = 0 }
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
                                delegate: Kachel {
                                    required property var model
                                    required property int index
                                    width: angeheftetRaster.cellWidth
                                    height: angeheftetRaster.cellHeight
                                    app: model
                                    angeheftetModus: true
                                    markiert: ansicht.tastatur && GridView.isCurrentItem
                                    onGestartet: angeheftet.trigger(index, "", null)
                                }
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
                                            model: [{ "name": "Alle", "nr": -1 }].concat(root.gruppen.map((g, i) => ({ "name": g.name, "nr": i })))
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

                            // alle Programme, nach Gruppen mit Überschrift, zum Scrollen
                            Flickable {
                                id: alleRaster
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                clip: true
                                boundsBehavior: Flickable.StopAtBounds
                                contentHeight: abschnitte.implicitHeight
                                ScrollBar.vertical: ScrollBar { }
                                property int currentIndex: -1
                                readonly property int spalten: 6
                                readonly property var zeigen: ansicht.kategorie < 0 ? root.gruppen : root.gruppen.slice(ansicht.kategorie, ansicht.kategorie + 1)
                                readonly property var flach: zeigen.reduce((l, g) => l.concat(g.apps), [])

                                Column {
                                    id: abschnitte
                                    width: parent.width
                                    spacing: 4
                                    Repeater {
                                        model: alleRaster.zeigen
                                        delegate: Column {
                                            id: abschnitt
                                            required property var modelData
                                            required property int index
                                            readonly property int erster: alleRaster.zeigen.slice(0, index).reduce((n, g) => n + g.apps.length, 0)
                                            width: abschnitte.width
                                            Row {
                                                spacing: 8
                                                height: 30
                                                Kirigami.Icon { source: abschnitt.modelData.symbol; width: 22; height: 22; anchors.verticalCenter: parent.verticalCenter }
                                                Text {
                                                    anchors.verticalCenter: parent.verticalCenter
                                                    text: abschnitt.modelData.name.toUpperCase()
                                                    color: root.blau; font.pixelSize: 12; font.bold: true; font.letterSpacing: 1.5
                                                }
                                            }
                                            Flow {
                                                width: parent.width
                                                Repeater {
                                                    model: abschnitt.modelData.apps
                                                    delegate: Kachel {
                                                        required property var modelData
                                                        required property int index
                                                        readonly property int nummer: abschnitt.erster + index
                                                        width: Math.floor(abschnitt.width / alleRaster.spalten)
                                                        height: 98
                                                        app: modelData
                                                        markiert: ansicht.tastatur && alleRaster.currentIndex === nummer
                                                        onMarkiertChanged: if (markiert) alleRaster.zeigeKachel(this)
                                                        onGestartet: modelData.quelle.trigger(modelData.nr, "", null)
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }

                                function zeigeKachel(k) {
                                    var y = k.mapToItem(abschnitte, 0, 0).y
                                    if (y < contentY) contentY = Math.max(0, y - 30)
                                    else if (y + k.height > contentY + height) contentY = y + k.height - height
                                }
                                // Zeilen über alle Gruppen hinweg, damit die Pfeiltasten auch an Überschriften vorbeikommen
                                function wandern(richtung) {
                                    var n = flach.length
                                    if (n <= 0) return
                                    if (currentIndex < 0) { currentIndex = 0; return }
                                    if (richtung === "links") { currentIndex = Math.max(0, currentIndex - 1); return }
                                    if (richtung === "rechts") { currentIndex = Math.min(n - 1, currentIndex + 1); return }
                                    var zeilen = [], i = 0
                                    zeigen.forEach(g => {
                                        for (var r = 0; r < g.apps.length; r += spalten)
                                            zeilen.push({ "von": i + r, "bis": i + Math.min(g.apps.length, r + spalten) - 1 })
                                        i += g.apps.length
                                    })
                                    var z = zeilen.findIndex(x => currentIndex >= x.von && currentIndex <= x.bis)
                                    var ziel = zeilen[z + (richtung === "runter" ? 1 : -1)]
                                    if (ziel) currentIndex = Math.min(ziel.bis, ziel.von + currentIndex - zeilen[z].von)
                                }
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

    // Gruppen für „Alle Programme“: Visual Death zuerst, dann die Kategorien mit kurzen Namen; Hilfe und Lernen sind eingeordnet
    property var gruppen: []
    readonly property var kurz: ({ "Büroprogramme": "Büro", "Lernprogramme": "Büro", "Dienstprogramme": "Werkzeuge", "Hilfe": "System",
                                   "Einstellungen": "System", "Verschiedenes": "Sonstiges" })
    readonly property var symbole: ({ "Büro": "office", "Werkzeuge": "utilities", "Entwicklung": "development", "Grafik": "graphics",
                                      "Internet": "internet", "Multimedia": "multimedia", "System": "system", "Spiele": "games" })

    Instantiator {
        id: sammler
        model: kategorien
        delegate: Instantiator {
            required property int index
            required property string display     // „model“ ist hier die Eigenschaft des Instantiators selbst
            readonly property string name: display
            readonly property var quelle: kategorien.modelForRow(index)
            model: quelle
            delegate: QtObject {
                required property int index
                required property var model
                readonly property var app: ({ "display": String(model.display), "decoration": model.decoration,
                                              "favoriteId": String(model.favoriteId || ""), "nr": index })
            }
            onObjectAdded: Qt.callLater(root.gruppenNeu)
            onObjectRemoved: Qt.callLater(root.gruppenNeu)
        }
        onObjectAdded: Qt.callLater(root.gruppenNeu)
        onObjectRemoved: Qt.callLater(root.gruppenNeu)
    }

    function gruppenNeu() {
        var nach = {}, gesehen = {}
        for (var i = 0; i < sammler.count; i++) {
            var k = sammler.objectAt(i)
            if (!k) continue
            for (var j = 0; j < k.count; j++) {
                var o = k.objectAt(j)
                if (!o || !o.app.display) continue
                var a = Object.assign({ "quelle": k.quelle }, o.app)
                // jeder Name nur einmal (alte Starter liegen oft doppelt herum); der mit „visual-death“ im Dateinamen gewinnt
                var alt = gesehen[a.display]
                if (alt) {
                    if (/visual-death/i.test(a.favoriteId)) Object.assign(alt, a)
                    continue
                }
                gesehen[a.display] = a
                // „Visual Death“ sind die eigenen Programme; umbenannte Fremdprogramme (Calc, Editor …) bleiben in ihrer Kategorie
                var eigen = /visual-?death|(^|:)(fm|itlab|db-studio|auto-update)/i.test(a.favoriteId)
                var g = eigen ? "Visual Death" : (kurz[k.name] || k.name)
                if (!nach[g]) nach[g] = []
                nach[g].push(a)
            }
        }
        var namen = Object.keys(nach).sort((a, b) => a === "Visual Death" ? -1 : b === "Visual Death" ? 1 : a.localeCompare(b))
        gruppen = namen.map(n => ({ "name": n, "symbol": n === "Visual Death" ? "visualdeath-start" : "applications-" + (symbole[n] || "other") + "-symbolic",
                                    "apps": nach[n].sort((a, b) => a.display.localeCompare(b.display)) }))
    }
    Component.onCompleted: gruppenNeu()

    // Das Raster, in dem die Pfeiltasten gerade wandern
    function raster() {
        return ansicht.sektion === 0 ? angeheftetRaster : empfohlen
    }

    function navigieren(richtung) {
        ansicht.tastatur = true
        if (ansicht.alle) { alleRaster.wandern(richtung); return }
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
            } else if (ansicht.sektion === 0 && empfohlen.count > 0) {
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
            } else if (ansicht.sektion === 1 && angeheftetRaster.count > 0) {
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
        var g = ansicht.alle ? alleRaster : raster()
        if (g.currentIndex < 0) return
        if (ansicht.alle) { var a = alleRaster.flach[g.currentIndex]; if (!a) return; a.quelle.trigger(a.nr, "", null) }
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
        property var app
        property bool angeheftetModus: false
        property bool markiert: false
        signal gestartet()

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
                    source: kachel.app.decoration
                }
                Text {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    text: String(kachel.app.display).replace(/^Visual Death /, "")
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
                        menue.favId = kachel.app.favoriteId || ""
                        menue.istAngeheftet = kachel.angeheftetModus
                        menue.popup()
                    } else {
                        kachel.gestartet()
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
