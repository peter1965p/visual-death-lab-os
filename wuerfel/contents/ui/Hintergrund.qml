// Bild hinter dem Würfel, leicht abgedunkelt. Ohne Bild bleibt das dunkle Blau.
import QtQuick

Rectangle {
    property string bild: ""               // Pfad oder file:-Adresse aus den Einstellungen

    color: "#0b1220"
    Image {
        anchors.fill: parent
        source: parent.bild === "" ? ""
              : parent.bild.startsWith("file:") ? parent.bild
              : "file://" + encodeURI(parent.bild).replace(/#/g, "%23").replace(/\?/g, "%3F")
        fillMode: Image.PreserveAspectCrop
    }
    Rectangle { anchors.fill: parent; color: "#66060b16" }
}
