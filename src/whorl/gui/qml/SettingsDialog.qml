// How a place asks for the finger. The exact change is shown afterwards, before it is applied.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Material

WhorlDialog {
    id: dialog

    objectName: "settingsDialog"
    property var place: ({ id: "", title: "", waits: [], tries: 2, wait: 10, messages: false })
    readonly property alias tries: triesBox.value
    readonly property int wait: place.waits[waitBox.currentIndex] ?? place.wait
    readonly property alias messages: messagesSwitch.checked
    readonly property bool forever: wait > 3600

    title: place.title

    function show(target) {
        place = target
        triesBox.value = target.tries
        waitBox.currentIndex = target.waits.indexOf(target.wait)
        messagesSwitch.checked = target.messages
        open()
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 12

        RowLayout {
            spacing: 12
            Label {
                Layout.fillWidth: true
                text: qsTr("Attempts")
                wrapMode: Text.WordWrap
            }
            SpinBox {
                id: triesBox
                from: 1
                to: 5
                Accessible.name: qsTr("Attempts")
            }
        }
        RowLayout {
            spacing: 12
            Label {
                Layout.fillWidth: true
                text: qsTr("Wait for the finger")
                wrapMode: Text.WordWrap
            }
            ComboBox {
                id: waitBox
                Layout.preferredWidth: 260
                model: dialog.place.waits.map(s => s > 3600 ? qsTr("Until I touch it") : qsTr("%1 seconds").arg(s))
                Accessible.name: qsTr("Wait for the finger")
            }
        }
        RowLayout {
            spacing: 12
            Label {
                Layout.fillWidth: true
                text: qsTr("Show how many attempts are left")
                wrapMode: Text.WordWrap
            }
            Switch {
                id: messagesSwitch
                Accessible.name: qsTr("Show how many attempts are left")
            }
        }
        Label {
            Layout.fillWidth: true
            text: (dialog.forever
                ? qsTr("Ctrl+C stops waiting. While a terminal waits, nothing else can use the reader.")
                : qsTr("When the time is up, your password is asked for."))
                + (dialog.tries > 3 ? " " + qsTr("More attempts also give a wrong finger more chances.") : "")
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
            text: qsTr("Next")
            flat: true
            enabled: dialog.tries !== dialog.place.tries || dialog.wait !== dialog.place.wait
                || dialog.messages !== dialog.place.messages
            DialogButtonBox.buttonRole: DialogButtonBox.AcceptRole
        }
    }
}
