// Circular progress: `value` from 0 to 1, or a spinning arc when `indeterminate`.
import QtQuick
import QtQuick.Shapes
import QtQuick.Controls.Material

Item {
    id: ring

    property real value: 0
    property bool indeterminate: false
    property string text: ""
    property color ink: Material.accent
    property real thickness: 8
    readonly property real r: Math.min(width, height) / 2 - thickness / 2

    implicitWidth: 112
    implicitHeight: 112

    Shape {
        id: shape
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer

        ShapePath {
            strokeColor: Qt.alpha(Material.foreground, 0.12)
            strokeWidth: ring.thickness
            fillColor: "transparent"
            PathAngleArc {
                centerX: ring.width / 2
                centerY: ring.height / 2
                radiusX: ring.r
                radiusY: ring.r
                startAngle: 0
                sweepAngle: 360
            }
        }
        ShapePath {
            strokeColor: ring.ink
            strokeWidth: ring.thickness
            fillColor: "transparent"
            capStyle: ShapePath.RoundCap
            PathAngleArc {
                id: arc
                property real shown: ring.indeterminate ? 0.25 : Math.max(0, Math.min(1, ring.value))
                centerX: ring.width / 2
                centerY: ring.height / 2
                radiusX: ring.r
                radiusY: ring.r
                startAngle: -90 + spin.angle
                sweepAngle: 360 * shown
                Behavior on shown {
                    NumberAnimation { duration: 250; easing.type: Easing.OutCubic }
                }
            }
        }
    }

    QtObject {
        id: spin
        property real angle: 0
        property NumberAnimation animation: NumberAnimation {
            target: spin
            property: "angle"
            from: 0
            to: 360
            duration: 1100
            loops: Animation.Infinite
            running: ring.indeterminate && ring.visible
            onRunningChanged: if (!running) spin.angle = 0
        }
    }

    Label {
        anchors.centerIn: parent
        text: ring.text
        font.pixelSize: 20
        font.weight: Font.DemiBold
    }
}
