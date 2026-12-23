// The second round: the parts around the middle of the fingertip. The finger rolls onto the
// sensor (the ring), and each part fills up on its own.
import QtQuick
import QtQuick.Controls.Material

Item {
    id: guide

    property string area: "edge-left"
    property var progress: ({})   // area -> 0..1
    readonly property color ink: Material.accent
    readonly property color surface: Material.theme === Material.Dark ? "#1c2327" : "#ffffff"
    // Opaque: the ridges are drawn in short pieces that overlap.
    readonly property color line: Qt.tint(surface, Qt.alpha(Material.foreground, 0.22))
    readonly property color done: Qt.tint(surface, Qt.alpha(Material.accent, 0.4))
    // Where the finger moves (x, y) and how it tilts, in degrees around the y and x axis.
    readonly property var poses: ({
        "edge-left": { x: 30, y: 0, roll: 38, pitch: 0, at: Math.PI },
        "edge-right": { x: -30, y: 0, roll: -38, pitch: 0, at: 0 },
        "edge-tip": { x: 0, y: 34, roll: 0, pitch: 38, at: -Math.PI / 2 },
        "edge-lower": { x: 0, y: -34, roll: 0, pitch: -30, at: Math.PI / 2 }
    })
    readonly property var pose: poses[area] ?? poses["edge-left"]

    implicitWidth: 184
    implicitHeight: 262
    Accessible.role: Accessible.Graphic
    Accessible.name: qsTr("Scanning the rest of the finger")

    onAreaChanged: { ridges.requestPaint(); motion.restart() }
    onProgressChanged: ridges.requestPaint()
    onInkChanged: ridges.requestPaint()
    onLineChanged: ridges.requestPaint()

    // The finger; its fingertip centre is at (62, 66) and starts flat on the sensor.
    Rectangle {
        id: finger
        property real roll: 0   // 0 flat, 1 on the wanted part
        width: 124
        height: 176
        radius: 60
        x: guide.width / 2 - 62 + guide.pose.x * roll
        y: 108 - 66 + guide.pose.y * roll
        color: Qt.tint(guide.surface, Qt.alpha(Material.foreground, 0.07))
        border.width: 1.5
        border.color: guide.line
        transform: [
            Rotation {
                origin.x: 62; origin.y: 66
                axis { x: 0; y: 1; z: 0 }
                angle: guide.pose.roll * finger.roll
            },
            Rotation {
                origin.x: 62; origin.y: 66
                axis { x: 1; y: 0; z: 0 }
                angle: guide.pose.pitch * finger.roll
            }
        ]

        Canvas {
            id: ridges
            anchors.fill: parent
            onPaint: {
                const ctx = getContext("2d")
                ctx.reset()
                ctx.lineWidth = 3
                ctx.lineCap = "round"
                // The middle is enrolled already; around it every part has a quarter.
                const colour = (x, y) => {
                    const far = Math.hypot(x, y)
                    if (far < 26)
                        return guide.done
                    for (const name in guide.poses) {
                        const off = Math.atan2(y, x) - guide.poses[name].at
                        if (Math.cos(off) >= Math.SQRT1_2)
                            return far < 26 + 40 * (guide.progress[name] ?? 0) ? guide.ink : guide.line
                    }
                    return guide.line
                }
                const steps = 60
                for (let ring = 0; ring < 8; ring++) {
                    const rx = 4 + ring * 6.6, ry = 6 + ring * 7.6
                    const from = Math.PI * (0.62 + 0.03 * (ring % 3))
                    const sweep = Math.PI * (1.8 - 0.07 * (ring % 4))
                    for (let i = 0; i < steps; i++) {
                        const a = from + sweep * i / steps, b = from + sweep * (i + 1) / steps
                        const x1 = rx * Math.cos(a), y1 = ry * Math.sin(a)
                        const x2 = rx * Math.cos(b), y2 = ry * Math.sin(b)
                        ctx.strokeStyle = colour((x1 + x2) / 2, (y1 + y2) / 2)
                        ctx.beginPath()
                        ctx.moveTo(62 + x1, 66 + y1)
                        ctx.lineTo(62 + x2, 66 + y2)
                        ctx.stroke()
                    }
                }
                // The part to scan now.
                ctx.lineWidth = 5
                ctx.strokeStyle = guide.ink
                ctx.beginPath()
                ctx.arc(62, 66, 56, guide.pose.at - 0.6, guide.pose.at + 0.6)
                ctx.stroke()
            }
        }

        SequentialAnimation on roll {
            id: motion
            running: guide.visible
            loops: Animation.Infinite
            PropertyAction { value: 0 }
            PauseAnimation { duration: 350 }
            NumberAnimation { to: 1; duration: 700; easing.type: Easing.InOutCubic }
            PauseAnimation { duration: 1100 }
            NumberAnimation { to: 0; duration: 450; easing.type: Easing.InOutCubic }
        }
    }

    // The sensor. It lights up once the wanted part lies on it.
    Rectangle {
        anchors.horizontalCenter: parent.horizontalCenter
        y: 108 - height / 2
        width: 60
        height: 60
        radius: 30
        color: Qt.alpha(guide.ink, 0.25 * finger.roll)
        border.width: 3
        border.color: Qt.alpha(guide.ink, 0.45 + 0.55 * finger.roll)
    }
}
