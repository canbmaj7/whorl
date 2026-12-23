// One entry of the sidebar: a step number and a label.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Material

AbstractButton {
    id: nav

    property int step: 1
    property bool current: false
    property bool compact: false

    Layout.fillWidth: true
    implicitHeight: 44
    hoverEnabled: true
    Accessible.name: text
    ToolTip.visible: compact && hovered
    ToolTip.text: text

    background: Rectangle {
        radius: 10
        color: nav.current ? Qt.alpha(Material.accent, 0.16)
             : nav.hovered || nav.visualFocus ? Qt.alpha(Material.foreground, 0.06) : "transparent"
        border.width: nav.visualFocus ? 2 : 0
        border.color: Material.accent
    }

    contentItem: RowLayout {
        spacing: 12
        Rectangle {
            Layout.leftMargin: 10
            implicitWidth: 24
            implicitHeight: 24
            radius: 12
            color: nav.current ? Material.accent : "transparent"
            border.width: nav.current ? 0 : 1.5
            border.color: Qt.alpha(Material.foreground, 0.35)
            Label {
                anchors.centerIn: parent
                text: nav.step
                font.pixelSize: 12
                font.weight: Font.DemiBold
                color: nav.current ? Material.background : Qt.alpha(Material.foreground, 0.7)
            }
        }
        Label {
            Layout.fillWidth: true
            visible: !nav.compact
            text: nav.text
            elide: Text.ElideRight
            font.pixelSize: 14
            font.weight: nav.current ? Font.DemiBold : Font.Normal
            opacity: nav.current ? 1 : 0.8
        }
    }
}
