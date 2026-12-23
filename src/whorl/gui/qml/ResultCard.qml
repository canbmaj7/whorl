// Progress and outcome of the last system change, with the build log while there is one.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Material

Card {
    id: result

    visible: setup.busy || setup.message !== "" || setup.error !== ""
    spacing: 10

    RowLayout {
        Layout.fillWidth: true
        spacing: 12
        BusyIndicator {
            visible: setup.busy
            running: visible
            implicitWidth: 32
            implicitHeight: 32
        }
        Label {
            Layout.fillWidth: true
            text: setup.job === "install" ? qsTr("Building and installing the driver. You can keep using your computer.")
                : setup.job === "restore" ? qsTr("Restoring the distribution package…")
                : setup.busy ? qsTr("Waiting for authorization…")
                : setup.error !== "" ? setup.error : setup.message
            textFormat: Text.PlainText
            color: setup.error !== "" && !setup.busy
                ? Material.color(Material.Red, result.dark ? Material.Shade200 : Material.Shade800)
                : Material.foreground
            wrapMode: Text.Wrap
        }
        Button {
            visible: setup.job === "install"
            text: qsTr("Cancel")
            flat: true
            onClicked: setup.cancel()
        }
    }

    Rectangle {
        Layout.fillWidth: true
        Layout.preferredHeight: 180
        visible: setup.log !== ""
        radius: 8
        color: Qt.alpha(Material.foreground, 0.06)
        Flickable {
            id: view
            anchors.fill: parent
            anchors.margins: 12
            clip: true
            contentWidth: width
            contentHeight: logText.implicitHeight
            // Follow the newest line.
            onContentHeightChanged: contentY = Math.max(0, contentHeight - height)
            ScrollBar.vertical: ScrollBar {}
            Label {
                id: logText
                width: view.width
                text: setup.log
                textFormat: Text.PlainText
                font.family: "monospace"
                font.pixelSize: 11
                wrapMode: Text.WrapAnywhere
            }
        }
    }
}
