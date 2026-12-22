// Step 1: which fingerprint readers are in this computer and whether they are supported.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Material

PageScroll {
    id: page

    title: "Sensor"
    subtitle: "Fingerprint readers found in this computer and how well Linux supports them."
    actions: Button {
        text: "Refresh"
        flat: true
        onClicked: backend.refresh()
    }

    Card {
        visible: backend.readersError !== ""
        Label {
            Layout.fillWidth: true
            text: backend.readersError
            color: Material.color(Material.Red, page.Material.theme === Material.Dark
                                  ? Material.Shade200 : Material.Shade800)
            wrapMode: Text.WordWrap
        }
    }

    ResultCard {
        visible: setup.job === "install" || setup.job === "restore" || setup.log !== ""
    }

    EmptyState {
        visible: backend.readers.length === 0 && backend.readersError === ""
        title: "No fingerprint reader found"
        text: "Whorl looked at the USB devices of this computer and did not recognise a "
            + "fingerprint reader. If it is an external reader, plug it in and refresh."
        actionText: "Refresh"
        onAction: backend.refresh()
    }

    Repeater {
        model: backend.readers
        ReaderCard {
            required property var modelData
            reader: modelData
            onInstallRequested: (sensor, steps) => {
                installDialog.sensor = sensor
                installDialog.steps = steps
                installDialog.open()
            }
        }
    }

    DriverDialog {
        id: installDialog
    }
}
