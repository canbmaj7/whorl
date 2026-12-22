// Step 2: enroll fingers, test them, delete them. All through fprintd.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Material

PageScroll {
    id: page

    signal next()

    property string selected: "right-index-finger"
    readonly property bool selectedEnrolled: backend.enrolledFingers.indexOf(selected) !== -1
    readonly property bool dark: Material.theme === Material.Dark
    readonly property color danger: Material.color(Material.Red, dark ? Material.Shade200 : Material.Shade800)

    function confirm(finger) {
        confirmDelete.finger = finger
        confirmDelete.open()
    }

    title: "Fingers"
    subtitle: backend.available
        ? "Reader: " + backend.deviceName + ". Fingerprints stay on this computer."
        : "Enroll the fingers you want to use."

    EmptyState {
        visible: !backend.available
        title: "Enrollment is not available"
        text: backend.unavailableReason
        actionText: "Try again"
        onAction: backend.refresh()
    }

    Card {
        visible: backend.available

        Label {
            text: "Choose a finger"
            font.pixelSize: 15
            font.weight: Font.DemiBold
        }

        Flow {
            Layout.fillWidth: true
            spacing: 28
            Repeater {
                model: [true, false]
                Column {
                    id: side
                    required property bool modelData
                    spacing: 6
                    HandPicker {
                        leftHand: side.modelData
                        selected: backend.busy && backend.activeFinger ? backend.activeFinger : page.selected
                        enrolled: backend.enrolledFingers
                        interactive: !backend.busy
                        onPicked: finger => page.selected = finger
                    }
                    Label {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: side.modelData ? "Left hand" : "Right hand"
                        font.pixelSize: 12
                        opacity: 0.65
                    }
                }
            }
        }

        Label {
            Layout.fillWidth: true
            text: backend.fingerLabel(page.selected)
                + (page.selectedEnrolled ? " is enrolled. Delete it before enrolling it again." : " is not enrolled.")
            opacity: 0.8
            wrapMode: Text.WordWrap
        }

        Flow {
            Layout.fillWidth: true
            spacing: 10
            PrimaryButton {
                text: "Enroll"
                enabled: !backend.busy && !page.selectedEnrolled
                onClicked: backend.enroll(page.selected)
            }
            Button {
                text: "Test a finger"
                enabled: !backend.busy && backend.enrolledFingers.length > 0
                onClicked: backend.verify()
            }
            Button {
                text: "Delete this finger…"
                flat: true
                visible: page.selectedEnrolled
                enabled: !backend.busy
                Material.foreground: page.danger
                onClicked: page.confirm(page.selected)
            }
        }
    }

    Card {
        visible: backend.available && (backend.busy || backend.message !== "" || backend.error !== "")

        RowLayout {
            Layout.fillWidth: true
            spacing: 20

            ProgressRing {
                readonly property bool enrolling: backend.mode === "enroll"
                Layout.alignment: Qt.AlignTop
                indeterminate: backend.busy && !enrolling
                value: enrolling && backend.stageCount > 0 ? backend.stage / backend.stageCount
                     : backend.busy || backend.error !== "" ? 0 : 1
                text: enrolling ? backend.stage + "/" + backend.stageCount
                    : backend.verifyResult === "match" ? "OK"
                    : backend.verifyResult === "no-match" ? "No" : ""
                ink: backend.verifyResult === "no-match" || backend.error !== "" ? page.danger : Material.accent
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 8
                Label {
                    Layout.fillWidth: true
                    text: backend.mode === "enroll" ? "Enrolling " + backend.fingerLabel(backend.activeFinger).toLowerCase()
                        : backend.mode === "verify" ? "Testing"
                        : backend.mode === "delete" ? "Deleting"
                        : backend.error !== "" ? "Something went wrong"
                        : backend.verifyResult === "match" ? "It works"
                        : backend.verifyResult === "no-match" ? "Not recognized" : "Done"
                    font.pixelSize: 15
                    font.weight: Font.DemiBold
                    wrapMode: Text.WordWrap
                }
                Label {
                    Layout.fillWidth: true
                    visible: text !== ""
                    text: backend.message
                    font.pixelSize: 15
                    wrapMode: Text.WordWrap
                }
                Label {
                    Layout.fillWidth: true
                    visible: text !== ""
                    text: backend.error
                    color: page.danger
                    wrapMode: Text.WordWrap
                }
                Label {
                    Layout.fillWidth: true
                    visible: text !== ""
                    text: backend.keyHint
                    wrapMode: Text.WordWrap
                }
                Button {
                    visible: backend.keyHint !== ""
                    text: "Open the pairing key guide"
                    flat: true
                    onClicked: Qt.openUrlExternally("https://github.com/canbmaj7/whorl/blob/main/docs/pairing-key.md")
                }
                Flow {
                    Layout.fillWidth: true
                    spacing: 10
                    Button {
                        visible: backend.mode === "enroll" || backend.mode === "verify"
                        enabled: backend.canCancel
                        text: "Cancel"
                        onClicked: backend.cancel()
                    }
                    Button {
                        visible: !backend.busy && backend.verifyResult === "no-match"
                        text: "Test again"
                        onClicked: backend.verify()
                    }
                }
            }
        }
    }

    Card {
        visible: backend.available
        spacing: 8

        Label {
            text: "Remove fingerprints"
            font.pixelSize: 15
            font.weight: Font.DemiBold
        }
        Label {
            Layout.fillWidth: true
            text: backend.enrolledFingers.length === 0
                ? "No fingers are enrolled for " + backend.userName + "."
                : backend.enrolledFingers.length + " enrolled for " + backend.userName + ". "
                  + "Deleting cannot be undone; you would have to enroll again."
            opacity: 0.8
            wrapMode: Text.WordWrap
        }
        Button {
            text: "Delete all enrolled fingers…"
            flat: true
            Material.foreground: page.danger
            enabled: !backend.busy && backend.enrolledFingers.length > 0
            onClicked: page.confirm("")
        }
    }

    PrimaryButton {
        visible: backend.available && backend.enrolledFingers.length > 0
        enabled: !backend.busy
        text: "Next: choose where to use it"
        onClicked: page.next()
    }

    DeleteDialog {
        id: confirmDelete
        onAccepted: finger ? backend.deleteFinger(finger) : backend.deleteAll()
    }
}
