// Shows what a sensor report contains before the browser opens it. Whorl itself sends nothing.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Material

WhorlDialog {
    id: dialog

    objectName: "reportDialog"
    property string report: ""
    property string url: ""

    maxWidth: 560
    title: qsTr("Report this reader?")

    ColumnLayout {
        anchors.fill: parent
        spacing: 12

        Label {
            Layout.fillWidth: true
            text: qsTr("Reports help other people with the same reader. This opens a form on GitHub in "
                + "your browser, filled in with:")
            wrapMode: Text.WordWrap
        }
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: body.implicitHeight + 24
            radius: 8
            color: Qt.alpha(dialog.Material.foreground, 0.06)
            Label {
                id: body
                anchors.fill: parent
                anchors.margins: 12
                text: dialog.report
                textFormat: Text.PlainText
                font.pixelSize: 12
                wrapMode: Text.Wrap
            }
        }
        Label {
            Layout.fillWidth: true
            text: qsTr("GitHub receives these details when the page opens. The report becomes public "
                + "only if you submit the form.")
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
            text: qsTr("Open the form")
            flat: true
            DialogButtonBox.buttonRole: DialogButtonBox.AcceptRole
        }
    }

    onAccepted: Qt.openUrlExternally(url)
}
