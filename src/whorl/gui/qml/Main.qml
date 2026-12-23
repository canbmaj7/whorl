// Whorl main window: sidebar with the three steps, pages on the right.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Material

ApplicationWindow {
    id: window

    readonly property bool dark: Material.theme === Material.Dark
    property int currentPage: 0
    // Narrow windows keep only the step numbers in the sidebar.
    readonly property bool compact: width < 780

    width: 900
    height: 640
    minimumWidth: 640
    minimumHeight: 460
    visible: true
    title: "Whorl"

    Material.theme: Material.System
    Material.accent: Material.Teal
    Material.primary: Material.Teal
    Material.background: dark ? "#12171a" : "#f1f5f6"

    // Closing the window mid-scan must still release the reader and stop a build.
    onClosing: {
        backend.shutdown()
        setup.cancel()
    }

    Connections {
        target: setup
        function onDriverChanged() { backend.refresh() }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            Layout.fillHeight: true
            Layout.preferredWidth: window.compact ? 72 : 212
            color: window.dark ? "#0d1113" : "#e6edef"

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 14
                spacing: 6

                RowLayout {
                    Layout.margins: 8
                    Layout.bottomMargin: 18
                    spacing: 10
                    WhorlMark { size: 34 }
                    Label {
                        visible: !window.compact
                        text: "Whorl"
                        font.pixelSize: 21
                        font.weight: Font.DemiBold
                    }
                }

                Repeater {
                    model: [qsTr("Sensor"), qsTr("Fingers"), qsTr("Use it")]
                    NavButton {
                        required property int index
                        required property string modelData
                        step: index + 1
                        text: modelData
                        compact: window.compact
                        current: window.currentPage === index
                        onClicked: window.currentPage = index
                    }
                }

                Item { Layout.fillHeight: true }

                Label {
                    Layout.fillWidth: true
                    Layout.margins: 8
                    visible: !window.compact
                    text: qsTr("Your fingerprints never leave this computer. No telemetry.")
                    font.pixelSize: 11
                    opacity: 0.6
                    wrapMode: Text.WordWrap
                }
            }
        }

        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: window.currentPage

            SensorPage { onNext: window.currentPage = 1 }
            FingersPage { onNext: window.currentPage = 2 }
            UsePage {}
        }
    }
}
