// A small pill label. `hue` is a Material colour (Material.Green, Material.Red, ...).
import QtQuick
import QtQuick.Controls.Material

Rectangle {
    id: badge

    property string text: ""
    property int hue: Material.Grey
    readonly property bool dark: Material.theme === Material.Dark

    implicitWidth: label.implicitWidth + 20
    implicitHeight: 24
    radius: height / 2
    color: Qt.alpha(Material.color(hue, Material.Shade500), dark ? 0.24 : 0.13)

    Label {
        id: label
        anchors.centerIn: parent
        text: badge.text
        color: Material.color(badge.hue, badge.dark ? Material.Shade200 : Material.Shade900)
        font.pixelSize: 12
        font.weight: Font.DemiBold
    }
}
