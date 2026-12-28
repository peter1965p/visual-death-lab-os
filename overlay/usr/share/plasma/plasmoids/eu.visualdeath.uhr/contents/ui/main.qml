// Uhr für die Leiste: Uhrzeit blau, Datum orange (die Farben des Systems, wie beim Pager). Klick öffnet einen Monatskalender.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.kirigami as Kirigami
import org.kde.plasma.plasma5support as P5Support

PlasmoidItem {
    id: root

    readonly property color blau: "#2f7df6"
    readonly property color orange: "#ff8a1f"
    property date jetzt: new Date()

    preferredRepresentation: compactRepresentation
    Plasmoid.constraintHints: Plasmoid.CanFillArea

    property var termine: []

    // heutige Termine aus Visual Death Mail; neu gelesen jede Minute und beim Öffnen
    P5Support.DataSource {
        id: leser
        engine: "executable"
        onNewData: (quelle, daten) => {
            disconnectSource(quelle)
            try { root.termine = JSON.parse(daten.stdout) } catch (e) { root.termine = [] }
        }
    }
    function termineLesen() { leser.connectSource("/usr/local/bin/itlab-termine-heute") }
    onExpandedChanged: if (root.expanded) termineLesen()
    Component.onCompleted: termineLesen()
    Timer {
        interval: 60000
        running: true
        repeat: true
        onTriggered: root.termineLesen()
    }

    component Uhrzeit: Text {
        Layout.alignment: Qt.AlignHCenter
        text: Qt.formatTime(root.jetzt, "HH:mm:ss")
        color: root.blau
        font.pixelSize: Kirigami.Units.gridUnit * 2.4
        font.bold: true
        font.features: { "tnum": 1 }
    }
    component Termine: ColumnLayout {
        spacing: 2
        Label {
            visible: root.termine.length === 0
            Layout.alignment: Qt.AlignHCenter
            text: "Heute keine Termine"
            opacity: 0.6
        }
        Repeater {
            model: root.termine.slice(0, 5)
            delegate: RowLayout {
                required property var modelData
                Layout.fillWidth: true
                opacity: modelData.vorbei ? 0.45 : 1
                Label { text: modelData.zeit; color: root.orange; font.bold: true; Layout.minimumWidth: Kirigami.Units.gridUnit * 3.5 }
                Label { text: modelData.titel; textFormat: Text.PlainText; elide: Text.ElideRight; Layout.fillWidth: true }
            }
        }
        Label {
            visible: root.termine.length > 5
            Layout.alignment: Qt.AlignHCenter
            text: "+ " + (root.termine.length - 5) + " weitere"
            opacity: 0.6
        }
    }

    // beim Überfahren: Uhr mit Sekunden und die heutigen Termine statt eines Beschreibungstextes
    toolTipItem: ColumnLayout {
        Layout.minimumWidth: Kirigami.Units.gridUnit * 16
        Layout.maximumWidth: Kirigami.Units.gridUnit * 16
        Uhrzeit {}
        Text {
            Layout.alignment: Qt.AlignHCenter
            text: Qt.formatDate(root.jetzt, "dddd, d. MMMM")
            color: root.orange
        }
        Termine { Layout.fillWidth: true; Layout.margins: Kirigami.Units.smallSpacing }
    }

    Timer {
        interval: 1000
        running: true
        repeat: true
        onTriggered: root.jetzt = new Date()
    }

    compactRepresentation: MouseArea {
        id: knopf
        implicitWidth: spalte.implicitWidth + Kirigami.Units.largeSpacing * 2
        Layout.minimumWidth: implicitWidth
        onClicked: root.expanded = !root.expanded

        Column {
            id: spalte
            anchors.centerIn: parent
            spacing: 0
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: Qt.formatTime(root.jetzt, "HH:mm")
                color: root.blau
                font.pixelSize: Math.max(10, knopf.height * 0.42)
                font.bold: true
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: Qt.formatDate(root.jetzt, "dd.MM.yy")
                color: root.orange
                font.pixelSize: Math.max(8, knopf.height * 0.30)
            }
        }
    }

    fullRepresentation: ColumnLayout {
        id: popup
        Layout.preferredWidth: Kirigami.Units.gridUnit * 20
        Layout.preferredHeight: Kirigami.Units.gridUnit * 26
        property int monat: root.jetzt.getMonth()
        property int jahr: root.jetzt.getFullYear()
        spacing: Kirigami.Units.smallSpacing

        Uhrzeit {}
        Text {
            Layout.alignment: Qt.AlignHCenter
            text: Qt.formatDate(root.jetzt, "dddd, d. MMMM yyyy")
            color: root.orange
            font.pixelSize: Kirigami.Units.gridUnit * 1.1
        }
        Termine { Layout.fillWidth: true }
        RowLayout {
            Layout.fillWidth: true
            ToolButton { text: "‹"; onClicked: { if (popup.monat === 0) { popup.monat = 11; popup.jahr-- } else popup.monat-- } }
            Label {
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter
                text: Qt.locale().monthName(popup.monat) + " " + popup.jahr
                color: Kirigami.Theme.textColor
                font.bold: true
            }
            ToolButton { text: "›"; onClicked: { if (popup.monat === 11) { popup.monat = 0; popup.jahr++ } else popup.monat++ } }
        }
        DayOfWeekRow {
            Layout.fillWidth: true
            locale: Qt.locale()
            delegate: Label {
                required property var model
                text: model.shortName
                horizontalAlignment: Text.AlignHCenter
                color: root.blau
                font.bold: true
            }
        }
        MonthGrid {
            Layout.fillWidth: true
            Layout.fillHeight: true
            month: popup.monat
            year: popup.jahr
            locale: Qt.locale()
            delegate: Label {
                required property var model
                text: model.day
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                opacity: model.month === popup.monat ? 1 : 0.3
                color: model.today ? "#14161c" : Kirigami.Theme.textColor
                font.bold: model.today
                background: Rectangle {
                    visible: model.today
                    radius: 4
                    color: root.orange
                }
            }
        }
    }
}
