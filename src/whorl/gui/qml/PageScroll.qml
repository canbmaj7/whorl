// Scrollable page with a title, a subtitle and an optional action area on the right.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Material

ScrollView {
    id: page

    default property alias content: column.data
    property alias actions: actionRow.data
    property string title: ""
    property string subtitle: ""
    readonly property int margin: 28

    contentWidth: availableWidth
    contentHeight: column.implicitHeight + 2 * margin
    clip: true

    Item {
        width: page.availableWidth
        height: column.implicitHeight + 2 * page.margin

        ColumnLayout {
            id: column
            x: page.margin
            y: page.margin
            width: Math.min(parent.width - 2 * page.margin, 780)
            spacing: 16

            RowLayout {
                visible: page.title !== ""
                Layout.fillWidth: true
                spacing: 12
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 4
                    Label {
                        Layout.fillWidth: true
                        text: page.title
                        font.pixelSize: 24
                        font.weight: Font.DemiBold
                        wrapMode: Text.WordWrap
                    }
                    Label {
                        Layout.fillWidth: true
                        visible: text !== ""
                        text: page.subtitle
                        opacity: 0.7
                        wrapMode: Text.WordWrap
                    }
                }
                RowLayout {
                    id: actionRow
                    Layout.alignment: Qt.AlignTop
                }
            }
        }
    }
}
