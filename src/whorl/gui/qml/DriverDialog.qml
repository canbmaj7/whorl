// Consent before building and installing a community driver. Lists every step.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Material

WhorlDialog {
    id: dialog

    objectName: "driverDialog"
    property string sensor: ""
    property var steps: []

    maxWidth: 640
    height: Math.min(implicitHeight, (parent ? parent.height : 640) - 32)
    title: qsTr("Install the community driver?")
    onOpened: consent.checked = false

    ScrollView {
        id: scroll
        anchors.fill: parent
        contentWidth: availableWidth
        clip: true

        ColumnLayout {
            width: scroll.availableWidth
            spacing: 10

            Label {
                Layout.fillWidth: true
                text: qsTr("This driver is not part of your distribution and was not written by Whorl. "
                    + "This is what will happen:")
                wrapMode: Text.WordWrap
            }
            Repeater {
                model: dialog.steps
                RowLayout {
                    id: step
                    required property int index
                    required property string modelData
                    Layout.fillWidth: true
                    spacing: 10
                    Label {
                        Layout.alignment: Qt.AlignTop
                        text: (step.index + 1) + "."
                        opacity: 0.7
                    }
                    Label {
                        Layout.fillWidth: true
                        text: step.modelData
                        textFormat: Text.PlainText
                        wrapMode: Text.Wrap
                    }
                }
            }
            CheckBox {
                id: consent
                Layout.fillWidth: true
                text: qsTr("I understand that this replaces a system package")
            }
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
            text: qsTr("Build and install")
            flat: true
            enabled: consent.checked
            DialogButtonBox.buttonRole: DialogButtonBox.AcceptRole
        }
    }

    onAccepted: setup.installDriver(sensor)
}
