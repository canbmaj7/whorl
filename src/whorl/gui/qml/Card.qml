// A rounded surface that groups related content. Children are laid out in a column.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Material

Rectangle {
    id: card

    default property alias content: body.data
    property int padding: 20
    property alias spacing: body.spacing
    readonly property bool dark: Material.theme === Material.Dark

    Layout.fillWidth: true
    implicitWidth: body.implicitWidth + 2 * padding
    implicitHeight: body.implicitHeight + 2 * padding
    radius: 14
    color: dark ? "#1c2327" : "#ffffff"
    border.width: 1
    border.color: Qt.alpha(Material.foreground, dark ? 0.10 : 0.08)

    ColumnLayout {
        id: body
        anchors.fill: parent
        anchors.margins: card.padding
        spacing: 12
    }
}
