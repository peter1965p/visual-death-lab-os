// Startbildschirm nach der Anmeldung: Code-Regen und Farbring in Orange, Blau und Violett.
import QtQuick

Rectangle {
    id: wurzel
    color: "#12141a"
    property int stage: 0      // setzt ksplash, 0 bis 6
    readonly property var toene: ["#f5a623", "#5aa0e6", "#b57bee"]
    readonly property real e: height / 1080

    clip: true

    // der Work-Tux, rechtsbündig, kommt langsam näher
    Image {
        anchors.fill: parent
        source: "file:///usr/share/itlab/anmeldung/pinguin.jpg"
        fillMode: Image.PreserveAspectCrop; horizontalAlignment: Image.AlignRight
        transformOrigin: Item.Right
        NumberAnimation on scale { from: 1.0; to: 1.12; duration: 9000; easing.type: Easing.OutSine }
    }
    Rectangle {
        height: parent.height; width: parent.width * 0.62
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: "#f612141a" }
            GradientStop { position: 0.6; color: "#dd12141a" }
            GradientStop { position: 1; color: "#0012141a" }
        }
    }

    // Code-Regen
    Repeater {
        model: Math.ceil(wurzel.width / (26 * wurzel.e))
        Text {
            id: spalte
            readonly property string vorrat: "01{}[]()<>/=;:+*#$&|_ABCDEF"
            function neu() { var t = ""; for (var i = 0; i < 8 + Math.random() * 18; i++) t += vorrat.charAt(Math.floor(Math.random() * vorrat.length)) + "\n"; return t }
            x: index * 26 * wurzel.e
            text: neu()
            color: wurzel.toene[index % 3]
            opacity: 0.08 + Math.random() * 0.22
            font.family: "monospace"; font.pixelSize: 18 * wurzel.e
            NumberAnimation on y {
                from: -600 * wurzel.e - Math.random() * wurzel.height; to: wurzel.height
                duration: 1800 + Math.random() * 3200; loops: Animation.Infinite
            }
        }
    }

    // dunkle Scheibe, damit die Mitte lesbar bleibt
    Rectangle { anchors.centerIn: ring; width: 430 * wurzel.e; height: width; radius: width / 2; color: "#12141a"; opacity: 0.93 }

    // drehender Farbring mit auslaufendem Schweif
    Canvas {
        id: ring
        x: parent.width * 0.21 - width / 2
        y: parent.height * 0.40 - height / 2
        width: 380 * wurzel.e; height: width
        onPaint: {
            var c = getContext("2d"), m = width / 2
            c.reset(); c.lineCap = "round"
            for (var k = 0; k < 3; k++)
                for (var i = 0; i < 24; i++) {
                    var a = k * 2 * Math.PI / 3 + i * 0.068
                    c.beginPath()
                    c.strokeStyle = wurzel.toene[k]; c.globalAlpha = (i + 1) / 24
                    c.lineWidth = (3 + i * 0.32) * wurzel.e
                    c.arc(m, m, m - 12 * wurzel.e, a, a + 0.075); c.stroke()
                }
        }
        RotationAnimator on rotation { from: 0; to: 360; duration: 1600; loops: Animation.Infinite }
    }

    Image {
        anchors.centerIn: ring
        source: "file:///usr/share/itlab/logo-hell.png"
        width: 250 * wurzel.e; fillMode: Image.PreserveAspectFit
        SequentialAnimation on scale {
            loops: Animation.Infinite
            NumberAnimation { to: 1.08; duration: 700; easing.type: Easing.InOutSine }
            NumberAnimation { to: 0.96; duration: 700; easing.type: Easing.InOutSine }
        }
    }

    // Schriftzug: Buchstaben wippen als Welle
    Row {
        id: schrift
        anchors.horizontalCenter: ring.horizontalCenter
        anchors.top: ring.bottom; anchors.topMargin: 60 * wurzel.e
        Repeater {
            model: "VISUAL DEATH OS".split("")
            Text {
                id: zeichen
                text: modelData === " " ? "\u00a0\u00a0" : modelData
                color: wurzel.toene[index < 7 ? 0 : index < 13 ? 1 : 2]
                font.pixelSize: 46 * wurzel.e; font.bold: true; font.letterSpacing: 4 * wurzel.e
                opacity: 0
                transform: Translate { id: welle }
                SequentialAnimation {
                    running: true
                    PauseAnimation { duration: index * 70 }
                    NumberAnimation { target: zeichen; property: "opacity"; to: 1; duration: 250 }
                    SequentialAnimation {
                        loops: Animation.Infinite
                        NumberAnimation { target: welle; property: "y"; to: -10 * wurzel.e; duration: 260; easing.type: Easing.OutSine }
                        NumberAnimation { target: welle; property: "y"; to: 0; duration: 260; easing.type: Easing.InSine }
                        PauseAnimation { duration: 700 }
                    }
                }
            }
        }
    }

    // Fortschritt
    Rectangle {
        anchors.horizontalCenter: ring.horizontalCenter
        anchors.top: schrift.bottom; anchors.topMargin: 40 * wurzel.e
        width: 520 * wurzel.e; height: 6 * wurzel.e; radius: height / 2; color: "#2c2f3a"
        Rectangle {
            height: parent.height; radius: height / 2
            width: parent.width * Math.max(0.06, Math.min(1, wurzel.stage / 6))
            Behavior on width { NumberAnimation { duration: 500; easing.type: Easing.OutCubic } }
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: "#f5a623" }
                GradientStop { position: 0.5; color: "#5aa0e6" }
                GradientStop { position: 1; color: "#b57bee" }
            }
        }
    }

    Rectangle {
        id: blase
        readonly property var saetze: ["$ sudo wake-up --coffee", "Lade Desktop … läuft.", "Pinguin sucht Arbeit: gefunden!", "Visual Death ist bereit. 🐧"]
        property int satz: 0
        property int zeichen: 0
        x: wurzel.width * 0.49; y: wurzel.height * 0.11
        width: 520 * wurzel.e; height: 78 * wurzel.e; radius: 18 * wurzel.e
        color: "#ee12141a"; border.width: 2; border.color: "#f5a623"
        Rectangle { x: parent.width - 80 * wurzel.e; y: parent.height - height / 2; width: 24 * wurzel.e; height: width; rotation: 45; color: "#f5a623"; z: -1 }
        Text {
            anchors.verticalCenter: parent.verticalCenter; x: 24 * wurzel.e
            text: blase.saetze[blase.satz].substring(0, blase.zeichen) + "▌"
            color: "#eef0f4"; font.family: "monospace"; font.pixelSize: 24 * wurzel.e
        }
        Timer {
            interval: 35; running: true; repeat: true
            property int pause: 0
            onTriggered: {
                if (blase.zeichen < blase.saetze[blase.satz].length) { blase.zeichen++; return }
                if (++pause < 18 || blase.satz === blase.saetze.length - 1) return
                pause = 0; blase.zeichen = 0; blase.satz++
            }
        }
    }
}
