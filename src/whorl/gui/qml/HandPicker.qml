// A stylised hand: five tappable fingers. Enrolled fingers are filled and ticked.
import QtQuick
import QtQuick.Shapes
import QtQuick.Controls.Material

Item {
    id: hand

    property bool leftHand: true
    property string selected: ""
    property var enrolled: []
    property bool interactive: true
    signal picked(string finger)

    readonly property var names: ["little-finger", "ring-finger", "middle-finger", "index-finger", "thumb"]
    readonly property var lengths: [64, 86, 98, 88, 62]
    readonly property int fingerWidth: 32
    readonly property int gap: 8
    readonly property int knuckles: 104
    // Opaque tones (the thumb overlaps the palm), derived from the card colour.
    readonly property color surface: Material.theme === Material.Dark ? "#1c2327" : "#ffffff"
    readonly property color palmColor: Qt.tint(surface, Qt.alpha(Material.foreground, 0.07))
    readonly property color fingerColor: Qt.tint(surface, Qt.alpha(Material.foreground, 0.15))
    readonly property color hoverColor: Qt.tint(surface, Qt.alpha(Material.foreground, 0.26))

    implicitWidth: 5 * fingerWidth + 4 * gap + 8
    implicitHeight: knuckles + 72

    // Palm, under the four long fingers.
    Rectangle {
        x: (hand.leftHand ? 0 : hand.fingerWidth + hand.gap) + 4
        y: hand.knuckles + 6
        width: 4 * hand.fingerWidth + 3 * hand.gap
        height: 62
        radius: 24
        color: hand.palmColor
    }

    Repeater {
        model: 5

        Rectangle {
            id: finger

            required property int index
            // Slot 0..4 from the little finger to the thumb; mirrored for the right hand.
            readonly property int slot: hand.leftHand ? index : 4 - index
            readonly property string fingerId: (hand.leftHand ? "left-" : "right-") + hand.names[index]
            readonly property bool isThumb: index === 4
            readonly property bool isEnrolled: hand.enrolled.indexOf(fingerId) !== -1
            readonly property bool isSelected: hand.selected === fingerId

            x: slot * (hand.fingerWidth + hand.gap) + 4 + (isThumb ? (hand.leftHand ? -26 : 26) : 0)
            y: (isThumb ? hand.knuckles + 60 : hand.knuckles) - height
            width: hand.fingerWidth
            height: hand.lengths[index]
            radius: width / 2
            rotation: isThumb ? (hand.leftHand ? 32 : -32) : 0
            transformOrigin: Item.Bottom
            color: isEnrolled ? Material.accent
                 : hover.hovered && hand.interactive ? hand.hoverColor : hand.fingerColor
            activeFocusOnTab: hand.interactive

            Accessible.role: Accessible.RadioButton
            Accessible.name: isEnrolled ? qsTr("%1, enrolled").arg(backend.fingerLabel(fingerId)) : backend.fingerLabel(fingerId)
            Accessible.checked: isSelected
            Keys.onSpacePressed: hand.picked(fingerId)
            Keys.onReturnPressed: hand.picked(fingerId)

            // Selection ring, drawn outside the finger so it reads on filled fingers too.
            Rectangle {
                anchors.fill: parent
                anchors.margins: -4
                radius: width / 2
                color: "transparent"
                visible: finger.isSelected || finger.activeFocus
                border.width: finger.isSelected ? 2.5 : 1.5
                border.color: finger.isSelected ? Material.accent : Qt.alpha(Material.foreground, 0.5)
            }

            // Tick on the fingertip of an enrolled finger.
            Shape {
                visible: finger.isEnrolled
                anchors.horizontalCenter: parent.horizontalCenter
                y: 9
                width: 14
                height: 12
                rotation: -finger.rotation
                preferredRendererType: Shape.CurveRenderer
                ShapePath {
                    strokeColor: Material.background
                    strokeWidth: 2.4
                    fillColor: "transparent"
                    capStyle: ShapePath.RoundCap
                    joinStyle: ShapePath.RoundJoin
                    startX: 1.5
                    startY: 6.5
                    PathLine { x: 5.5; y: 10.5 }
                    PathLine { x: 12.5; y: 2 }
                }
            }

            HoverHandler {
                id: hover
                enabled: hand.interactive
                cursorShape: Qt.PointingHandCursor
            }
            TapHandler {
                enabled: hand.interactive
                onTapped: {
                    finger.forceActiveFocus()
                    hand.picked(finger.fingerId)
                }
            }
        }
    }
}
