import QtQuick
import org.kde.kwin as KWinComponents
import org.kde.plasma.plasma5support as P5Support

KWinComponents.SceneEffect {
    id: effect

    property bool activated: false
    delegate: ScreenView {}

    // Schalter aus den Einstellungen -> KWins eigene Option (sofort und dauerhaft in kwinrc)
    readonly property bool unabhaengig: effect.configuration.Unabhaengig
    onUnabhaengigChanged: {
        KWinComponents.Options.perOutputVirtualDesktops = unabhaengig
        befehl.connectSource("kwriteconfig6 --file kwinrc --group Windows --key PerOutputVirtualDesktops --type bool "
                             + (unabhaengig ? "true" : "false"))
    }
    P5Support.DataSource { id: befehl; engine: "executable"; onNewData: (quelle) => disconnectSource(quelle) }

    // gemeinsame Befehle an die Würfel aller Monitore
    readonly property bool gekoppelt: !KWinComponents.Options.perOutputVirtualDesktops
    signal zeigeAlle(int seite)
    signal uebernehmen()
    signal zurueck()

    KWinComponents.ShortcutHandler {
        name: "VDWuerfel"
        text: "Visual Death Würfel umschalten"
        sequence: "Meta+C"
        onActivated: effect.toggle()
    }

    // Kurzbefehle ohne Taste, mit denen der Pager in der Leiste einen bestimmten Monitor umschaltet
    Instantiator {
        model: KWinComponents.Workspace.screens.length * 4
        delegate: KWinComponents.ShortcutHandler {
            required property int index
            readonly property var schirm: KWinComponents.Workspace.screens[Math.floor(index / 4)]
            readonly property int nummer: index % 4
            name: "VDW-" + schirm.name + "-" + (nummer + 1)
            text: "Arbeitsfläche " + (nummer + 1) + " auf " + schirm.name
            onActivated: {
                var d = KWinComponents.Workspace.desktops[nummer]
                if (d) KWinComponents.Workspace.setCurrentDesktopForScreen(d, schirm)
            }
        }
    }

    Timer { id: weg; interval: 760; onTriggered: effect.visible = false }

    function toggle() { activated ? abbrechen() : activate() }
    function waehlen() { if (activated) { uebernehmen(); deactivate() } }
    function abbrechen() { if (activated) { zurueck(); deactivate() } }
    function activate() {
        if (activated || weg.running) return
        visible = true
        activated = true
    }
    function deactivate() {
        if (!activated) return
        activated = false
        weg.start()
    }
}
