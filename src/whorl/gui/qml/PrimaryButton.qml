// The main action of a card. Draws its own background: Material's disappears (leaving white
// text on white) when Qt falls back to software rendering.
import QtQuick
import QtQuick.Controls.Material

Button {
    id: button

    highlighted: true
    background: Rectangle {
        implicitHeight: 40
        radius: height / 2
        color: !button.enabled ? Qt.alpha(button.Material.foreground, 0.12)
             : button.down ? Qt.darker(button.Material.accent, 1.2)
             : button.hovered ? Qt.lighter(button.Material.accent, 1.1) : button.Material.accent
        border.width: button.visualFocus ? 2 : 0
        border.color: button.Material.foreground
    }
}
