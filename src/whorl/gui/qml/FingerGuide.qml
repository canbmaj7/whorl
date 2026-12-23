// Shows how to place the finger next: it moves relative to the sensor (the ring, which stays in
// place). The ridges fill up with progress; the reader does not report which part it saw.
import QtQuick
import QtQuick.Controls.Material

Item {
    id: guide

    property string area: "natural"
    property int stage: 0        // scans done
    property int stages: 1
    readonly property color ink: Material.accent
    // Opaque: the ridges are drawn in short pieces that overlap.
    readonly property color line: Qt.tint(Material.theme === Material.Dark ? "#1c2327" : "#ffffff",
                                          Qt.alpha(Material.foreground, 0.28))
    // The point of the finger that lies on the sensor: a finger moved left shows its right part.
    readonly property var spots: ({
        "natural": Qt.point(0, 0),
        "left": Qt.point(18, 0),
        "right": Qt.point(-18, 0),
        "upper": Qt.point(0, 18),
        "lower": Qt.point(0, -18),
        "edge-left": Qt.point(-28, 6),
        "edge-right": Qt.point(28, 6),
        "edge-lower": Qt.point(0, 38)
    })
    readonly property point spot: spots[area] ?? Qt.point(0, 0)

    implicitWidth: 184
    implicitHeight: 262
    Accessible.role: Accessible.Graphic
    Accessible.name: qsTr("Scan %1 of %2").arg(stage).arg(stages)

    onStageChanged: ridges.requestPaint()
    onStagesChanged: ridges.requestPaint()
    onInkChanged: ridges.requestPaint()
    onLineChanged: ridges.requestPaint()

    // The finger; its fingertip centre is at (62, 66).
    Rectangle {
        id: finger
        property real lift: 0   // 0 touching, 1 lifted
        width: 124
        height: 176
        radius: 60
        x: guide.width / 2 - 62 - guide.spot.x
        y: 108 - 66 - guide.spot.y
        scale: 1 + 0.05 * lift
        color: Qt.tint(guide.Material.theme === Material.Dark ? "#1c2327" : "#ffffff",
                       Qt.alpha(Material.foreground, 0.07))
        border.width: 1.5
        border.color: guide.line
        transformOrigin: Item.Center
        Behavior on x { NumberAnimation { duration: 450; easing.type: Easing.InOutCubic } }
        Behavior on y { NumberAnimation { duration: 450; easing.type: Easing.InOutCubic } }

        Canvas {
            id: ridges
            anchors.fill: parent
            onPaint: {
                const ctx = getContext("2d")
                ctx.reset()
                ctx.lineWidth = 3
                ctx.lineCap = "round"
                const reach = 70 * Math.sqrt(guide.stage / Math.max(1, guide.stages))
                const covered = (x, y) => Math.hypot(x, y) < reach
                // Ridges: nested arches, open at the bottom like a loop pattern.
                const steps = 60
                for (let ring = 0; ring < 8; ring++) {
                    const rx = 4 + ring * 6.6, ry = 6 + ring * 7.6
                    const from = Math.PI * (0.62 + 0.03 * (ring % 3))
                    const sweep = Math.PI * (1.8 - 0.07 * (ring % 4))
                    for (let i = 0; i < steps; i++) {
                        const a = from + sweep * i / steps, b = from + sweep * (i + 1) / steps
                        const x1 = rx * Math.cos(a), y1 = ry * Math.sin(a)
                        const x2 = rx * Math.cos(b), y2 = ry * Math.sin(b)
                        ctx.strokeStyle = covered((x1 + x2) / 2, (y1 + y2) / 2) ? guide.ink : guide.line
                        ctx.beginPath()
                        ctx.moveTo(62 + x1, 66 + y1)
                        ctx.lineTo(62 + x2, 66 + y2)
                        ctx.stroke()
                    }
                }
            }
        }

        SequentialAnimation on lift {
            running: guide.visible
            loops: Animation.Infinite
            NumberAnimation { to: 1; duration: 450; easing.type: Easing.OutCubic }
            PauseAnimation { duration: 250 }
            NumberAnimation { to: 0; duration: 350; easing.type: Easing.InCubic }
            PauseAnimation { duration: 900 }
        }
    }

    // The sensor. It lights up while the finger touches it.
    Rectangle {
        anchors.horizontalCenter: parent.horizontalCenter
        y: 108 - height / 2
        width: 60
        height: 60
        radius: 30
        color: Qt.alpha(guide.ink, 0.22 * (1 - finger.lift))
        border.width: 3
        border.color: Qt.alpha(guide.ink, 1 - 0.5 * finger.lift)
    }
}
