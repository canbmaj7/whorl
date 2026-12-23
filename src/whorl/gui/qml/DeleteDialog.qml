// Confirmation before deleting one finger, or all when `finger` is empty. Says exactly what is removed.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Material

WhorlDialog {
    id: dialog

    objectName: "deleteDialog"
    property string finger: ""

    title: finger ? "Delete this finger?" : "Delete all enrolled fingers?"

    ColumnLayout {
        anchors.fill: parent
        spacing: 10

        Label {
            Layout.fillWidth: true
            text: (dialog.finger ? "This deletes one fingerprint" : "This deletes every fingerprint")
                + " enrolled for user “" + backend.userName
                + "” on " + backend.deviceName + ":"
            wrapMode: Text.WordWrap
        }
        Repeater {
            model: dialog.finger ? [dialog.finger] : backend.enrolledFingers
            Label {
                required property string modelData
                Layout.fillWidth: true
                Layout.leftMargin: 12
                text: "•  " + backend.fingerLabel(modelData)
                wrapMode: Text.WordWrap
            }
        }
        Label {
            Layout.fillWidth: true
            text: "This cannot be undone. Until you enroll it again, it will not work for sudo, "
                + "system prompts or the lock screen. Your password keeps working."
            opacity: 0.8
            wrapMode: Text.WordWrap
        }
    }

    footer: DialogButtonBox {
        background: null
        Button {
            text: "Cancel"
            flat: true
            DialogButtonBox.buttonRole: DialogButtonBox.RejectRole
        }
        Button {
            text: dialog.finger ? "Delete" : "Delete all"
            flat: true
            Material.foreground: Material.color(Material.Red, dialog.dark ? Material.Shade200 : Material.Shade800)
            DialogButtonBox.buttonRole: DialogButtonBox.AcceptRole
        }
    }
}
