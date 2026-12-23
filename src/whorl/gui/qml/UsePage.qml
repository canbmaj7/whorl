// Step 3: where the fingerprint is accepted. Every switch shows its exact change first.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Material

PageScroll {
    id: page

    title: qsTr("Use it")
    subtitle: qsTr("Choose where your fingerprint is accepted. Your password always keeps working.")
    actions: Button {
        text: qsTr("Refresh")
        flat: true
        onClicked: setup.refresh()
    }

    function ask(action, target, title) {
        dialog.place = title
        if (setup.preview(action, target))
            dialog.open()
    }

    Card {
        visible: setup.helperMissing !== ""
        Label {
            Layout.fillWidth: true
            text: setup.helperMissing
            wrapMode: Text.WordWrap
        }
    }

    Card {
        visible: setup.previewError !== ""
        Label {
            Layout.fillWidth: true
            text: setup.previewError
            wrapMode: Text.WordWrap
        }
    }

    ResultCard {}

    Card {
        spacing: 14

        Repeater {
            model: setup.places
            RowLayout {
                id: place
                required property var modelData
                readonly property bool isOn: ["on", "custom", "builtin"].indexOf(modelData.state) !== -1
                readonly property bool editable: modelData.state === "on" || modelData.state === "off"
                Layout.fillWidth: true
                spacing: 12
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2
                    Label {
                        Layout.fillWidth: true
                        text: place.modelData.title
                        font.pixelSize: 15
                        wrapMode: Text.WordWrap
                    }
                    Label {
                        Layout.fillWidth: true
                        text: place.modelData.detail
                        font.pixelSize: 12
                        opacity: 0.8
                        wrapMode: Text.WordWrap
                    }
                    Label {
                        Layout.fillWidth: true
                        visible: text !== ""
                        text: place.modelData.note
                        font.pixelSize: 12
                        color: Material.accent
                        wrapMode: Text.WordWrap
                    }
                }
                Badge {
                    visible: !place.editable
                    text: place.isOn ? qsTr("On") : qsTr("Not available")
                    hue: place.isOn ? Material.Green : Material.Grey
                }
                Button {
                    visible: place.modelData.state === "on"
                    enabled: !setup.busy && setup.helperMissing === ""
                    text: qsTr("Settings…")
                    flat: true
                    onClicked: settings.show(place.modelData)
                }
                Switch {
                    visible: place.editable
                    objectName: "switch-" + place.modelData.id
                    enabled: !setup.busy && setup.helperMissing === ""
                    checked: place.isOn
                    Accessible.name: place.modelData.title
                    onToggled: {
                        // The switch shows the real state; it moves only once the change is done.
                        checked = Qt.binding(() => place.isOn)
                        page.ask(place.isOn ? "disable" : "enable", place.modelData.id, place.modelData.title)
                    }
                }
            }
        }

        Label {
            Layout.fillWidth: true
            visible: backend.available && backend.enrolledFingers.length === 0
            text: qsTr("No finger is enrolled yet, so these switches have no effect until you enroll one.")
            opacity: 0.8
            wrapMode: Text.WordWrap
        }
    }

    Card {
        visible: setup.backups.length > 0
        spacing: 8
        Label {
            text: qsTr("Backups")
            font.pixelSize: 15
            font.weight: Font.DemiBold
        }
        Repeater {
            model: setup.backups
            RowLayout {
                id: backup
                required property var modelData
                Layout.fillWidth: true
                spacing: 12
                Label {
                    Layout.fillWidth: true
                    text: backup.modelData.service + ", " + backup.modelData.reason + "\n"
                        + new Date(backup.modelData.created).toLocaleString(Qt.locale(), Locale.ShortFormat)
                    font.pixelSize: 12
                    wrapMode: Text.WordWrap
                }
                Button {
                    text: qsTr("Restore…")
                    flat: true
                    enabled: !setup.busy && setup.helperMissing === ""
                    onClicked: page.ask("rollback", backup.modelData.id, backup.modelData.service)
                }
            }
        }
    }

    Card {
        spacing: 8
        Label {
            text: qsTr("Login screen")
            font.pixelSize: 15
            font.weight: Font.DemiBold
        }
        Label {
            Layout.fillWidth: true
            text: qsTr("Whorl does not change the login screen. Logging in with a finger would leave "
                + "your password wallet locked, and typing the password would have to wait for "
                + "the reader to time out.")
            opacity: 0.8
            wrapMode: Text.WordWrap
        }
    }

    Card {
        spacing: 8
        Label {
            text: qsTr("Browser")
            font.pixelSize: 15
            font.weight: Font.DemiBold
        }
        Label {
            Layout.fillWidth: true
            text: qsTr("Chrome and Firefox on Linux do not ask for a fingerprint on websites. What "
                + "works is a password manager that unlocks with system authentication, such as "
                + "the Bitwarden desktop app together with its browser extension. Switch on "
                + "system prompts above, then follow the guide.")
            opacity: 0.8
            wrapMode: Text.WordWrap
        }
        Button {
            text: qsTr("Open the guide")
            flat: true
            onClicked: Qt.openUrlExternally("https://github.com/canbmaj7/whorl/blob/main/docs/browser.md")
        }
    }

    SettingsDialog {
        id: settings
        onAccepted: {
            dialog.place = settings.place.title
            if (setup.previewSettings(settings.place.id, settings.tries, settings.wait, settings.messages))
                dialog.open()
        }
    }
    ChangeDialog {
        id: dialog
    }
}
