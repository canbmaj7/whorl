// Base for all dialogs: centred, modal, with a plain opaque background that also works when
// Qt falls back to software rendering (which drops Material's shadow effect and its body).
import QtQuick
import QtQuick.Controls.Material

Dialog {
    id: dialog

    property int maxWidth: 480
    readonly property bool dark: Material.theme === Material.Dark

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min((parent ? parent.width : maxWidth) - 48, maxWidth)
    modal: true

    background: Rectangle {
        radius: 14
        color: dialog.dark ? "#1c2327" : "#ffffff"
        border.width: 1
        border.color: Qt.alpha(dialog.Material.foreground, 0.12)
    }
    header: Label {
        text: dialog.title
        font.pixelSize: 19
        font.weight: Font.DemiBold
        wrapMode: Text.WordWrap
        padding: 24
        bottomPadding: 4
    }
}
