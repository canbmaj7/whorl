// One detected fingerprint reader: what it is, whether it works, and what a driver would do.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Material

Card {
    id: card

    required property var reader
    signal installRequested(string sensor, var steps)
    signal reportRequested(string report, string url)
    readonly property var driverInfo: setup.driverInfo(reader.id)
    readonly property var hues: ({
        "supported": Material.Green,
        "community": Material.DeepOrange,
        "unsupported": Material.Red,
        "unknown": Material.Grey
    })

    RowLayout {
        Layout.fillWidth: true
        spacing: 12
        Label {
            Layout.fillWidth: true
            text: card.reader.title
            font.pixelSize: 17
            font.weight: Font.DemiBold
            wrapMode: Text.WordWrap
        }
        Badge {
            Layout.alignment: Qt.AlignTop
            text: card.reader.stateLabel
            hue: card.hues[card.reader.state] ?? Material.Grey
        }
    }

    Label {
        Layout.fillWidth: true
        Layout.topMargin: -6
        text: card.reader.bus + " " + card.reader.id + (card.reader.driver ? "  ·  " + qsTr("driver %1").arg(card.reader.driver) : "")
        font.family: "monospace"
        font.pixelSize: 12
        opacity: 0.65
        wrapMode: Text.WrapAnywhere
    }

    Label {
        Layout.fillWidth: true
        visible: text !== ""
        text: card.reader.hint
        wrapMode: Text.WordWrap
    }

    Label {
        Layout.fillWidth: true
        visible: text !== "" && text !== card.reader.hint
        text: card.reader.notes
        opacity: 0.75
        wrapMode: Text.WordWrap
    }

    ColumnLayout {
        Layout.fillWidth: true
        visible: card.reader.riskLabels.length > 0
        spacing: 6
        Label {
            text: qsTr("What this driver does to your system")
            font.pixelSize: 12
            font.weight: Font.DemiBold
            opacity: 0.7
        }
        Flow {
            Layout.fillWidth: true
            spacing: 8
            Repeater {
                model: card.reader.riskLabels
                Badge {
                    required property string modelData
                    text: modelData
                    hue: Material.Red
                }
            }
        }
    }

    Flow {
        Layout.fillWidth: true
        visible: card.reader.sources.length > 0
        spacing: 16
        Repeater {
            model: card.reader.sources
            Label {
                id: link
                required property var modelData
                width: Math.min(implicitWidth, parent.width)
                text: modelData.label
                elide: Text.ElideRight
                color: Material.accent
                font.underline: linkHover.hovered || activeFocus
                activeFocusOnTab: true
                Accessible.role: Accessible.Link
                Accessible.name: modelData.label
                Keys.onReturnPressed: Qt.openUrlExternally(modelData.url)
                HoverHandler {
                    id: linkHover
                    cursorShape: Qt.PointingHandCursor
                }
                TapHandler {
                    onTapped: Qt.openUrlExternally(link.modelData.url)
                }
            }
        }
    }

    RowLayout {
        Layout.fillWidth: true
        visible: card.reader.state === "community"
        spacing: 12
        PrimaryButton {
            visible: card.driverInfo.available && !card.driverInfo.installed
            enabled: !setup.busy && !backend.busy && setup.helperMissing === ""
            text: qsTr("Install driver…")
            onClicked: card.installRequested(card.reader.id, card.driverInfo.steps)
        }
        Button {
            visible: card.driverInfo.installed
            enabled: !setup.busy && !backend.busy && setup.helperMissing === ""
            text: qsTr("Build again…")
            flat: true
            onClicked: card.installRequested(card.reader.id, card.driverInfo.steps)
        }
        Button {
            visible: card.driverInfo.installed
            enabled: !setup.busy && !backend.busy && setup.helperMissing === ""
            text: qsTr("Go back to %1…").arg(card.driverInfo.replaces)
            flat: true
            onClicked: restoreDialog.open()
        }
        Label {
            Layout.fillWidth: true
            text: !card.driverInfo.available
                    ? qsTr("Whorl has no install recipe for your distribution. The links above explain "
                      + "how to install the driver by hand.")
                : setup.helperMissing !== "" ? setup.helperMissing : ""
            opacity: 0.7
            wrapMode: Text.WordWrap
        }
    }

    Button {
        visible: card.reader.state === "unknown" || card.reader.state === "unsupported"
        text: qsTr("Report this reader…")
        flat: true
        onClicked: card.reportRequested(card.reader.reportText, card.reader.reportUrl)
    }

    WhorlDialog {
        id: restoreDialog
        title: qsTr("Go back to %1?").arg(card.driverInfo.replaces)
        footer: DialogButtonBox {
            background: null
            Button {
                text: qsTr("Cancel")
                flat: true
                DialogButtonBox.buttonRole: DialogButtonBox.RejectRole
            }
            Button {
                text: qsTr("Go back")
                flat: true
                DialogButtonBox.buttonRole: DialogButtonBox.AcceptRole
            }
        }
        onAccepted: setup.restoreDriver(card.reader.id)
        ColumnLayout {
            anchors.fill: parent
            Label {
                Layout.fillWidth: true
                text: qsTr("This removes the community driver and reinstalls the package of your "
                    + "distribution. The reader will probably stop working. Your enrolled "
                    + "fingers are not deleted.")
                wrapMode: Text.WordWrap
            }
        }
    }
}
