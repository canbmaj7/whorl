// Shows the exact PAM change before it is applied.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Material

WhorlDialog {
    id: dialog

    objectName: "changeDialog"
    property string place: ""

    maxWidth: 640
    title: setup.previewIsSettings ? qsTr("Change how your fingerprint is used here: %1?").arg(place)
         : setup.previewAction === "enable" ? qsTr("Accept your fingerprint here: %1?").arg(place)
         : setup.previewAction === "disable" ? qsTr("Stop accepting your fingerprint here: %1?").arg(place)
         : qsTr("Restore this backup?")

    ColumnLayout {
        anchors.fill: parent
        spacing: 12

        Label {
            Layout.fillWidth: true
            text: qsTr("This is the exact change. A backup is made first, and your password keeps working.")
            wrapMode: Text.WordWrap
        }
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(diffText.implicitHeight + 24, 220)
            radius: 8
            color: Qt.alpha(dialog.Material.foreground, 0.06)
            ScrollView {
                anchors.fill: parent
                anchors.margins: 12
                clip: true
                Label {
                    id: diffText
                    text: setup.diff
                    textFormat: Text.PlainText
                    font.family: "monospace"
                    font.pixelSize: 12
                }
            }
        }
        Label {
            Layout.fillWidth: true
            text: qsTr("Before you log out, open a new terminal and test it. If something is wrong, "
                + "come back here and restore the backup.")
            opacity: 0.8
            wrapMode: Text.WordWrap
        }
    }

    footer: DialogButtonBox {
        background: null
        Button {
            text: qsTr("Cancel")
            flat: true
            DialogButtonBox.buttonRole: DialogButtonBox.RejectRole
        }
        Button {
            text: qsTr("Apply")
            flat: true
            DialogButtonBox.buttonRole: DialogButtonBox.AcceptRole
        }
    }

    onAccepted: setup.apply()
}
