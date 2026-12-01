// The bar icon: Tailscale's 3x3 dots, crossed out when off, with a "!" badge when it needs a login.
// SPDX-License-Identifier: GPL-3.0-or-later

import QtQuick

// Draws the icon `size` pixels square in `color`. `dimmed` fades it, `crossed` strikes it out and
// `badge` ("login") adds the urgent "!" at the bottom right.
Item {
    id: icon

    property int size: 16
    property color color: "white"
    property color urgent: "red"
    property color background: "black"
    property string font: ""
    property bool dimmed: false
    property bool crossed: false
    property string badge: ""

    implicitWidth: size
    implicitHeight: size

    readonly property real dot: Math.max(2, Math.round(size * 0.24))
    readonly property real gap: (size - 3 * dot) / 2
    // Which of the nine dots are bright: the middle row and the bottom middle.
    readonly property var bright: [false, false, false, true, true, true, false, true, false]

    Item {
        anchors.fill: parent
        opacity: icon.dimmed ? 0.5 : 1

        Repeater {
            model: 9

            Rectangle {
                required property int index
                x: (index % 3) * (icon.dot + icon.gap)
                y: Math.floor(index / 3) * (icon.dot + icon.gap)
                width: icon.dot
                height: icon.dot
                radius: icon.dot / 2
                color: icon.color
                opacity: icon.bright[index] ? 1 : 0.24
            }
        }
    }

    Rectangle {
        visible: icon.crossed
        anchors.centerIn: parent
        width: icon.size * 1.22
        height: Math.max(2, Math.round(icon.size * 0.14))
        rotation: -45
        color: icon.color
        border.width: 1
        border.color: icon.background
    }

    Rectangle {
        visible: icon.badge !== ""
        readonly property real d: Math.max(7, Math.round(icon.size * 0.42))
        x: icon.width - d + 2
        y: icon.height - d + 2
        width: d
        height: d
        radius: d / 2
        color: icon.urgent
        border.width: 1
        border.color: icon.background

        Text {
            anchors.centerIn: parent
            text: "!"
            color: icon.background
            font.family: icon.font
            font.bold: true
            font.pixelSize: parent.d - 2
            textFormat: Text.PlainText
        }
    }
}
