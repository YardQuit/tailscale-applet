// A square on/off switch in the terminal look.
// SPDX-License-Identifier: GPL-3.0-or-later

import QtQuick

// A switch showing `checked`; a click emits `clicked()`. `cursored` draws the keyboard cursor on it.
Rectangle {
    id: toggle

    required property var theme
    property bool checked: false
    property bool cursored: false
    signal clicked
    signal hovered(bool inside)

    implicitWidth: theme.fontSize * 3.2
    implicitHeight: theme.fontSize * 1.7
    color: checked ? theme.accent : "transparent"
    border.width: 1
    border.color: cursored ? theme.foreground : checked ? theme.accent : theme.line

    Rectangle {
        width: parent.height - 8
        height: width
        y: 4
        x: toggle.checked ? parent.width - width - 4 : 4
        color: toggle.checked ? toggle.theme.background : toggle.theme.muted
    }

    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        onClicked: toggle.clicked()
        onContainsMouseChanged: toggle.hovered(containsMouse)
    }
}
