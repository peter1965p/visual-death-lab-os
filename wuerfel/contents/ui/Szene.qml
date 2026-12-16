// Der Würfel selbst: drei Reihen aus je 3x3 Steinen, vier Seiten = vier Desktops.
// Breite = Tiefe, damit sich jede Reihe einzeln um die Hochachse drehen kann.
import QtQuick
import QtQuick3D

View3D {
    id: szene

    required property var quellen          // bis zu 4 Items (Texturquellen), eine je Seite
    property int front: 0                  // fortlaufend; Seite = front modulo 4
    property bool offen: false             // false: Vorderseite füllt den Bildschirm
    property int dauer: 420
    property int versatz: 110              // Reihen drehen nacheinander
    property bool animiert: true           // beim Aufbau aus, damit nichts dreht

    readonly property real b: width
    readonly property real h: height
    readonly property color blau: "#2f7df6"
    readonly property color orange: "#ff8a1f"
    property real fuge: offen ? 1 : 0
    Behavior on fuge { NumberAnimation { duration: szene.dauer; easing.type: Easing.OutCubic } }

    readonly property real nah: b / 2 + (h / 2) / Math.tan(camera.fieldOfView * Math.PI / 360)

    environment: SceneEnvironment {
        backgroundMode: SceneEnvironment.Transparent   // dahinter liegt Hintergrund.qml
        antialiasingMode: SceneEnvironment.MSAA; antialiasingQuality: SceneEnvironment.High
    }
    PerspectiveCamera {
        id: camera
        clipNear: 10; clipFar: 100000
        fieldOfView: 45
        z: szene.offen ? szene.nah + szene.b * 1.05 : szene.nah
        Behavior on z { NumberAnimation { duration: szene.dauer; easing.type: Easing.OutCubic } }
    }
    DirectionalLight { eulerRotation: Qt.vector3d(-45, -25, 0); brightness: 1.0 }

    Node {
        y: szene.offen ? szene.h * 0.37 : 0
        Behavior on y { NumberAnimation { duration: szene.dauer; easing.type: Easing.OutCubic } }
        eulerRotation.x: szene.offen ? 17 : 0
        Behavior on eulerRotation.x { NumberAnimation { duration: szene.dauer; easing.type: Easing.OutCubic } }

        Repeater3D {
            model: 3
            delegate: Node {
                id: reihe
                required property int index
                readonly property int ry: index - 1                 // -1 unten, 0 Mitte, 1 oben
                y: ry * (szene.h / 3 + szene.fuge * szene.h * 0.004)
                eulerRotation.y: -90 * szene.front
                Behavior on eulerRotation.y {
                    enabled: szene.animiert
                    SequentialAnimation {
                        PauseAnimation { duration: (1 - reihe.ry) * szene.versatz }
                        NumberAnimation { duration: szene.dauer; easing.type: Easing.InOutCubic }
                    }
                }

                Repeater3D {
                    model: 9
                    delegate: Node {
                        id: stein
                        required property int index
                        readonly property int ix: index % 3 - 1
                        readonly property int iz: Math.floor(index / 3) - 1
                        readonly property real s: szene.b / 3          // Kantenlänge in x und z
                        readonly property real t: szene.h / 3          // Höhe
                        readonly property real d: szene.b * 0.0011     // Dicke der Fugen
                        x: ix * s
                        z: iz * s

                        Model {
                            source: "#Cube"
                            scale: Qt.vector3d(stein.s * 0.992 / 100, stein.t * 0.992 / 100, stein.s * 0.992 / 100)
                            materials: PrincipledMaterial { baseColor: "#17223b"; roughness: 0.35; metalness: 0.15 }
                        }

                        // die vier Seiten mit Desktop-Ausschnitt
                        Repeater3D {
                            model: 4
                            delegate: Node {
                                id: seite
                                required property int index
                                readonly property bool aussen: index === 0 ? stein.iz === 1 : index === 1 ? stein.ix === 1
                                                             : index === 2 ? stein.iz === -1 : stein.ix === -1
                                readonly property int spalte: index === 0 ? stein.ix + 1 : index === 1 ? 1 - stein.iz
                                                            : index === 2 ? 1 - stein.ix : stein.iz + 1
                                readonly property Item quelle: szene.quellen[index] || null
                                readonly property real w: stein.s * (1 - 0.035 * szene.fuge)
                                readonly property real hh: stein.t * (1 - 0.035 * szene.fuge)
                                visible: aussen
                                eulerRotation.y: 90 * index

                                Model {
                                    source: "#Rectangle"
                                    z: stein.s / 2 + 1
                                    scale: Qt.vector3d(seite.w / 100, seite.hh / 100, 1)
                                    pickable: true
                                    materials: DefaultMaterial {
                                        lighting: DefaultMaterial.NoLighting
                                        diffuseColor: seite.quelle ? "white" : "#121c33"
                                        diffuseMap: seite.quelle ? ausschnitt : null
                                    }
                                    Texture {
                                        id: ausschnitt
                                        sourceItem: seite.aussen ? seite.quelle : null
                                        scaleU: 1 / 3; scaleV: 1 / 3
                                        positionU: seite.spalte / 3
                                        positionV: (reihe.ry + 1) / 3
                                    }
                                }
                                Fuge { x: -seite.w / 2; z: stein.s / 2 + 2; breit: stein.d; hoch: seite.hh; farbe: szene.blau }
                                Fuge { x: seite.w / 2;  z: stein.s / 2 + 2; breit: stein.d; hoch: seite.hh; farbe: szene.blau }
                                Fuge { y: -seite.hh / 2; z: stein.s / 2 + 2; breit: seite.w; hoch: stein.d; farbe: szene.orange }
                                Fuge { y: seite.hh / 2;  z: stein.s / 2 + 2; breit: seite.w; hoch: stein.d; farbe: szene.orange }
                            }
                        }

                        // Deckel und Boden: nur Fugen
                        Repeater3D {
                            model: 2
                            delegate: Node {
                                required property int index
                                visible: index === 0 ? reihe.ry === 1 : reihe.ry === -1
                                y: (index === 0 ? 1 : -1) * (stein.t / 2 + 1)
                                eulerRotation.x: index === 0 ? -90 : 90
                                Fuge { x: -stein.s * 0.48; breit: stein.d; hoch: stein.s * 0.96; farbe: szene.blau }
                                Fuge { x: stein.s * 0.48;  breit: stein.d; hoch: stein.s * 0.96; farbe: szene.blau }
                                Fuge { y: -stein.s * 0.48; breit: stein.s * 0.96; hoch: stein.d; farbe: szene.orange }
                                Fuge { y: stein.s * 0.48;  breit: stein.s * 0.96; hoch: stein.d; farbe: szene.orange }
                            }
                        }
                    }
                }
            }
        }
    }

    component Fuge: Model {
        property real breit
        property real hoch
        property color farbe
        source: "#Cube"
        visible: szene.fuge > 0.02
        scale: Qt.vector3d(breit * szene.fuge / 100, hoch * (breit < hoch ? 1 : szene.fuge) / 100, 0.02)
        materials: DefaultMaterial { diffuseColor: farbe; lighting: DefaultMaterial.NoLighting }
    }
}
