// Shown when there is nothing to list: a muted logo, a title, an explanation, one action.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Material

Card {
    id: empty

    property string title: ""
    property string text: ""
    property string actionText: ""
    signal action()

    padding: 32
    spacing: 10

    WhorlMark {
        Layout.alignment: Qt.AlignHCenter
        size: 56
        ink: Qt.alpha(Material.foreground, 0.35)
    }
    Label {
        Layout.fillWidth: true
        Layout.topMargin: 6
        text: empty.title
        font.pixelSize: 17
        font.weight: Font.DemiBold
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
    }
    Label {
        Layout.fillWidth: true
        text: empty.text
        opacity: 0.75
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
    }
    Button {
        Layout.alignment: Qt.AlignHCenter
        Layout.topMargin: 6
        visible: empty.actionText !== ""
        text: empty.actionText
        onClicked: empty.action()
    }
}
