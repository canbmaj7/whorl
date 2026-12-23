// The logo: nested arcs, like the whorl pattern of a fingerprint.
import QtQuick
import QtQuick.Shapes
import QtQuick.Controls.Material

Shape {
    id: mark

    property real size: 36
    property color ink: Material.accent
    readonly property real unit: size / 36

    implicitWidth: size
    implicitHeight: size
    preferredRendererType: Shape.CurveRenderer

    component Ring: ShapePath {
        property real r: 4
        property real from: 0
        property real sweep: 360
        strokeColor: mark.ink
        strokeWidth: 2.6 * mark.unit
        fillColor: "transparent"
        capStyle: ShapePath.RoundCap
        PathAngleArc {
            centerX: mark.size / 2
            centerY: mark.size / 2
            radiusX: r * mark.unit
            radiusY: r * mark.unit
            startAngle: from
            sweepAngle: sweep
        }
    }

    Ring { r: 3.5; from: 120; sweep: 250 }
    Ring { r: 8.5; from: 200; sweep: 280 }
    Ring { r: 13.5; from: 150; sweep: 240 }
    Ring { r: 16.5; from: 20; sweep: 80 }
}
