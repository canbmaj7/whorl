// Step 2: enroll fingers, test them, delete them. All through fprintd.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Material

PageScroll {
    id: page

    signal next()

    property string selected: "right-index-finger"
    readonly property bool selectedEnrolled: backend.enrolledFingers.indexOf(selected) !== -1
    readonly property bool selectedHasSides: Object.values(backend.sides).indexOf(selected) !== -1
    readonly property string sidesOf: backend.sides[selected] ?? ""
    readonly property bool dark: Material.theme === Material.Dark
    readonly property color danger: Material.color(Material.Red, dark ? Material.Shade200 : Material.Shade800)

    // A scan with instructions for the finger; it gets the page for itself.
    readonly property bool guided: backend.guided

    function confirm(finger) {
        confirmDelete.finger = finger
        confirmDelete.open()
    }

    title: qsTr("Fingers")
    subtitle: backend.available
        ? qsTr("Reader: %1. Fingerprints stay on this computer.").arg(backend.deviceName)
        : qsTr("Enroll the fingers you want to use.")

    EmptyState {
        visible: !backend.available
        title: qsTr("Enrollment is not available")
        text: backend.unavailableReason
        actionText: qsTr("Try again")
        onAction: backend.refresh()
    }

    Card {
        visible: backend.available && (backend.busy || backend.message !== "" || backend.error !== "")

        RowLayout {
            Layout.fillWidth: true
            spacing: 20

            EdgeGuide {
                visible: page.guided && backend.sidesRound
                Layout.alignment: Qt.AlignTop
                area: backend.area || "edge-left"
                progress: backend.edgeProgress
            }

            FingerGuide {
                visible: page.guided && !backend.sidesRound
                Layout.alignment: Qt.AlignTop
                area: backend.area || "natural"
                stage: backend.stage
                stages: backend.stageCount
            }

            ProgressRing {
                visible: !page.guided
                readonly property bool enrolling: backend.mode === "enroll"
                Layout.alignment: Qt.AlignTop
                indeterminate: backend.busy && !enrolling
                value: enrolling && backend.stageCount > 0 ? backend.stage / backend.stageCount
                     : backend.busy || backend.error !== "" ? 0 : 1
                text: enrolling ? backend.stage + "/" + backend.stageCount
                    : backend.verifyResult === "match" ? "OK"
                    : backend.verifyResult === "no-match" ? qsTr("No") : ""
                ink: backend.verifyResult === "no-match" || backend.error !== "" ? page.danger : Material.accent
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 8
                Label {
                    Layout.fillWidth: true
                    text: backend.mode === "enroll" ? (backend.sidesRound ? qsTr("Step 2 of 2, the rest of the finger: %1")
                                                    : backend.canAddSides ? qsTr("Step 1 of 2, the middle of the finger: %1")
                                                    : qsTr("Enrolling: %1")).arg(backend.fingerLabel(backend.activeFinger))
                        : backend.mode === "verify" ? qsTr("Testing")
                        : backend.mode === "delete" ? qsTr("Deleting")
                        : backend.error !== "" ? qsTr("Something went wrong")
                        : backend.verifyResult === "match" ? qsTr("It works")
                        : backend.verifyResult === "no-match" ? qsTr("Not recognized") : qsTr("Done")
                    font.pixelSize: 15
                    font.weight: Font.DemiBold
                    wrapMode: Text.WordWrap
                }
                Label {
                    Layout.fillWidth: true
                    visible: page.guided && text !== ""
                    text: backend.areaText
                    font.pixelSize: 19
                    wrapMode: Text.WordWrap
                }
                RowLayout {
                    visible: page.guided
                    spacing: 12
                    ProgressBar {
                        Layout.fillWidth: true
                        value: backend.stageCount > 0 ? backend.stage / backend.stageCount : 0
                        Behavior on value { NumberAnimation { duration: 250 } }
                    }
                    Label { text: backend.stage + "/" + backend.stageCount }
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
                Label {
                    Layout.fillWidth: true
                    visible: page.guided
                    text: backend.sidesRound
                        ? qsTr("Roll the finger gently and keep it flat on the sensor. Your natural touch stays as it is.")
                        : qsTr("Keep to the part of the finger you will use every day. The very tip or the side of "
                        + "the finger makes recognition worse.")
                    font.pixelSize: 12
                    opacity: 0.7
                    wrapMode: Text.WordWrap
                }
                Button {
                    visible: backend.keyHint !== ""
                    text: qsTr("Open the pairing key guide")
                    flat: true
                    onClicked: Qt.openUrlExternally("https://github.com/canbmaj7/whorl/blob/main/docs/pairing-key.md")
                }
                Flow {
                    Layout.fillWidth: true
                    spacing: 10
                    Button {
                        visible: backend.mode === "enroll" || backend.mode === "verify"
                        enabled: backend.canCancel
                        text: qsTr("Cancel")
                        onClicked: backend.cancel()
                    }
                    Button {
                        visible: !backend.busy && backend.verifyResult === "no-match"
                        text: qsTr("Test again")
                        onClicked: backend.verify()
                    }
                }
            }
        }
    }

    Card {
        visible: backend.available && !page.guided

        Label {
            text: qsTr("Choose a finger")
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
                        text: side.modelData ? qsTr("Left hand") : qsTr("Right hand")
                        font.pixelSize: 12
                        opacity: 0.65
                    }
                }
            }
        }

        Label {
            Layout.fillWidth: true
            text: page.sidesOf !== ""
                ? qsTr("The name %1 is in use for the sides of another finger: %2.")
                  .arg(backend.fingerLabel(page.selected)).arg(backend.fingerLabel(page.sidesOf))
                : (page.selectedEnrolled ? qsTr("%1 is enrolled. Delete it before enrolling it again.")
                                         : qsTr("%1 is not enrolled.")).arg(backend.fingerLabel(page.selected))
            opacity: 0.8
            wrapMode: Text.WordWrap
        }

        Label {
            Layout.fillWidth: true
            visible: page.selectedEnrolled && backend.canAddSides
            text: page.selectedHasSides
                ? qsTr("The sides and the lower part are enrolled too.")
                : qsTr("The sides of this finger are missing. They are stored as a second fingerprint under a free finger "
                    + "name, which other programs will show.")
            opacity: 0.8
            wrapMode: Text.WordWrap
        }

        Flow {
            Layout.fillWidth: true
            spacing: 10
            PrimaryButton {
                text: qsTr("Enroll")
                enabled: !backend.busy && !page.selectedEnrolled && page.sidesOf === ""
                onClicked: backend.enroll(page.selected)
            }
            Button {
                visible: page.selectedEnrolled && !page.selectedHasSides && backend.canAddSides
                text: qsTr("Scan the missing sides")
                enabled: !backend.busy
                onClicked: backend.enrollSides(page.selected)
            }
            Button {
                visible: page.selectedHasSides
                text: qsTr("Remove the sides")
                enabled: !backend.busy
                onClicked: backend.deleteSides(page.selected)
            }
            Button {
                text: qsTr("Test a finger")
                enabled: !backend.busy && backend.enrolledFingers.length > 0
                onClicked: backend.verify()
            }
            Button {
                text: qsTr("Delete this finger…")
                flat: true
                visible: page.selectedEnrolled
                enabled: !backend.busy
                Material.foreground: page.danger
                onClicked: page.confirm(page.selected)
            }
        }
    }

    Card {
        visible: backend.available && !page.guided
        spacing: 8

        Label {
            text: qsTr("Remove fingerprints")
            font.pixelSize: 15
            font.weight: Font.DemiBold
        }
        Label {
            Layout.fillWidth: true
            text: backend.enrolledFingers.length === 0
                ? qsTr("No fingers are enrolled for %1.").arg(backend.userName)
                : qsTr("Fingers enrolled for %1: %2. Deleting cannot be undone; you would have to enroll again.")
                  .arg(backend.userName).arg(backend.enrolledFingers.length)
            opacity: 0.8
            wrapMode: Text.WordWrap
        }
        Button {
            text: qsTr("Delete all enrolled fingers…")
            flat: true
            Material.foreground: page.danger
            enabled: !backend.busy && backend.enrolledFingers.length > 0
            onClicked: page.confirm("")
        }
    }

    PrimaryButton {
        visible: backend.available && !page.guided && backend.enrolledFingers.length > 0
        enabled: !backend.busy
        text: qsTr("Next: choose where to use it")
        onClicked: page.next()
    }

    DeleteDialog {
        id: confirmDelete
        onAccepted: finger ? backend.deleteFinger(finger) : backend.deleteAll()
    }
}
