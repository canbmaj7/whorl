// The picture for enrolling: one large fingerprint whose ridges fill up with every touch. First
// the middle, then the parts around it. The print moves over the sensor (the ring) to show how
// to place the finger. The reader does not report which part it saw.
import QtQuick
import QtQuick.Controls.Material

Item {
    id: guide

    property string area: "natural"
    property int stage: 0         // touches done in this round
    property int stages: 12
    property bool sides: false    // second round
    property var progress: ({})   // second round: area -> 0..1
    property int misses: 0        // counts failed touches; a change shakes the print
    property bool complete: false

    readonly property color surface: Material.theme === Material.Dark ? "#1c2327" : "#ffffff"
    readonly property color ink: Material.accent
    // Opaque: the ridges are drawn in short pieces that overlap.
    readonly property color empty: Qt.tint(surface, Qt.alpha(Material.foreground, 0.16))

    // Where the print moves and how it tilts (degrees around the y and x axis).
    readonly property var poses: ({
        "natural": { x: 0, y: 0, roll: 0, pitch: 0 },
        "left": { x: -20, y: 0, roll: 0, pitch: 0 },
        "right": { x: 20, y: 0, roll: 0, pitch: 0 },
        "upper": { x: 0, y: -20, roll: 0, pitch: 0 },
        "lower": { x: 0, y: 20, roll: 0, pitch: 0 },
        "edge-left": { x: 46, y: 0, roll: 40, pitch: 0 },
        "edge-right": { x: -46, y: 0, roll: -40, pitch: 0 },
        "edge-tip": { x: 0, y: 46, roll: 0, pitch: 40 },
        "edge-lower": { x: 0, y: -46, roll: 0, pitch: -32 }
    })
    readonly property var pose: complete ? poses.natural : poses[area] ?? poses.natural
    readonly property var angles: ({
        "edge-left": Math.PI, "edge-right": 0, "edge-tip": -Math.PI / 2, "edge-lower": Math.PI / 2
    })
    readonly property real core: 0.6   // share of the print that the first round fills

    implicitWidth: 300
    implicitHeight: 290
    Accessible.role: Accessible.Graphic
    Accessible.name: qsTr("Scan %1 of %2").arg(stage).arg(stages)

    onStageChanged: {
        if (stage > 0) {
            reveal.restart()
            pulse.restart()
        } else {
            ridges.requestPaint()
        }
    }
    onMissesChanged: if (misses > 0) shake.restart()
    onAreaChanged: { ridges.requestPaint(); motion.restart() }
    onProgressChanged: ridges.requestPaint()
    onSidesChanged: ridges.requestPaint()
    onCompleteChanged: ridges.requestPaint()
    onInkChanged: ridges.requestPaint()
    onEmptyChanged: ridges.requestPaint()

    // The sensor. It lights up while the finger lies on it.
    Rectangle {
        anchors.centerIn: parent
        width: 84
        height: 84
        radius: 42
        visible: !guide.complete
        color: Qt.alpha(guide.ink, 0.16 * mark.down)
        border.width: 2
        border.color: Qt.alpha(guide.ink, 0.2 + 0.5 * mark.down)
    }

    Item {
        id: mark
        property real down: 1     // 0 lifted, 1 on the sensor in the wanted position
        property real jolt: 0
        width: 220
        height: 250
        x: (guide.width - width) / 2 + guide.pose.x * down + jolt
        y: (guide.height - height) / 2 + guide.pose.y * down
        opacity: guide.complete ? 1 : 0.55 + 0.45 * down
        transform: [
            Rotation {
                origin.x: mark.width / 2; origin.y: mark.height / 2
                axis { x: 0; y: 1; z: 0 }
                angle: guide.pose.roll * mark.down
            },
            Rotation {
                origin.x: mark.width / 2; origin.y: mark.height / 2
                axis { x: 1; y: 0; z: 0 }
                angle: guide.pose.pitch * mark.down
            }
        ]

        Canvas {
            id: ridges
            property real newest: 1   // how far the latest touch has spread, 0..1
            anchors.fill: parent
            onNewestChanged: requestPaint()
            onPaint: {
                const ctx = getContext("2d")
                ctx.reset()
                ctx.lineWidth = 4
                ctx.lineCap = "round"
                const rings = 11, rxMax = 94, ryMax = 108
                // Every touch uncovers a round patch; together they cover the middle.
                const patches = []
                if (!guide.sides && !guide.complete) {
                    for (let i = 0; i < guide.stage; i++) {
                        const far = 0.5 * Math.sqrt(i / Math.max(1, guide.stages - 1))
                        const turn = i * 2.39996
                        const size = 0.26 * (i === guide.stage - 1 ? newest : 1)
                        patches.push([far * Math.cos(turn), far * Math.sin(turn), size])
                    }
                }
                const filled = (x, y) => {
                    if (guide.complete)
                        return true
                    const far = Math.hypot(x, y)
                    if (!guide.sides)
                        return far < guide.core && patches.some(p => Math.hypot(x - p[0], y - p[1]) < p[2])
                    if (far < guide.core)
                        return true
                    for (const name in guide.angles) {
                        if (Math.cos(Math.atan2(y, x) - guide.angles[name]) >= Math.SQRT1_2)
                            return far < guide.core + 0.45 * (guide.progress[name] ?? 0)
                    }
                    return false
                }
                const steps = 72
                for (let ring = 0; ring < rings; ring++) {
                    const rx = 5 + ring * (rxMax - 5) / (rings - 1), ry = 8 + ring * (ryMax - 8) / (rings - 1)
                    const from = Math.PI * (0.60 + 0.035 * (ring % 3))
                    const sweep = Math.PI * (1.84 - 0.08 * (ring % 4))
                    // Short breaks make it look like skin and not like a target.
                    const gap = ring > 2 ? (ring * 17) % steps : -9
                    for (let i = 0; i < steps; i++) {
                        if (Math.abs(i - gap) < 2)
                            continue
                        const a = from + sweep * i / steps, b = from + sweep * (i + 1) / steps
                        const x1 = rx * Math.cos(a), y1 = ry * Math.sin(a)
                        const x2 = rx * Math.cos(b), y2 = ry * Math.sin(b)
                        ctx.strokeStyle = filled((x1 + x2) / 2 / rxMax, (y1 + y2) / 2 / ryMax) ? guide.ink : guide.empty
                        ctx.beginPath()
                        ctx.moveTo(width / 2 + x1, height / 2 + y1)
                        ctx.lineTo(width / 2 + x2, height / 2 + y2)
                        ctx.stroke()
                    }
                }
            }
        }
    }

    // Lift and rest, over and over.
    SequentialAnimation {
        id: motion
        running: guide.visible && !guide.complete
        loops: Animation.Infinite
        onStopped: mark.down = 1
        NumberAnimation { target: mark; property: "down"; to: 0; duration: 450; easing.type: Easing.InOutCubic }
        PauseAnimation { duration: 300 }
        NumberAnimation { target: mark; property: "down"; to: 1; duration: 600; easing.type: Easing.InOutCubic }
        PauseAnimation { duration: 1300 }
    }
    NumberAnimation { id: reveal; target: ridges; property: "newest"; from: 0; to: 1; duration: 380; easing.type: Easing.OutCubic }
    SequentialAnimation {
        id: pulse
        NumberAnimation { target: mark; property: "scale"; to: 1.05; duration: 110; easing.type: Easing.OutCubic }
        NumberAnimation { target: mark; property: "scale"; to: 1; duration: 240; easing.type: Easing.OutCubic }
    }
    SequentialAnimation {
        id: shake
        NumberAnimation { target: mark; property: "jolt"; to: -9; duration: 50 }
        NumberAnimation { target: mark; property: "jolt"; to: 9; duration: 80 }
        NumberAnimation { target: mark; property: "jolt"; to: -5; duration: 70 }
        NumberAnimation { target: mark; property: "jolt"; to: 0; duration: 60 }
    }
}
