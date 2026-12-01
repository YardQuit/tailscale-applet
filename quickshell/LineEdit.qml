// A one-line text field in a thin frame, with a placeholder.
// SPDX-License-Identifier: GPL-3.0-or-later

import QtQuick

// A text field. `text` holds what is typed; Enter emits `accepted()`, Escape emits `escaped()`. Give it
// `forceActiveFocus()` to start typing.
Rectangle {
    id: edit

    required property var theme
    property alias text: input.text
    property string placeholder: ""
    readonly property bool editing: input.activeFocus
    signal accepted
    signal escaped
    // Down, Up and Tab are passed on, so a list can take the cursor over.
    signal moved(int step)

    implicitHeight: input.implicitHeight + 8
    color: "transparent"
    border.width: 1
    border.color: input.activeFocus ? edit.theme.accent : edit.theme.line

    // Puts the cursor in the field.
    function forceActiveFocus() {
        input.forceActiveFocus();
    }

    // Selects all the text.
    function selectAll() {
        input.selectAll();
    }

    TextInput {
        id: input
        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 6 }
        color: edit.theme.foreground
        selectionColor: edit.theme.accent
        selectedTextColor: edit.theme.background
        font.family: edit.theme.font
        font.pixelSize: edit.theme.fontSize
        clip: true
        onAccepted: edit.accepted()
        Keys.onEscapePressed: edit.escaped()
        Keys.onDownPressed: edit.moved(1)
        Keys.onUpPressed: edit.moved(-1)
    }

    Text {
        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 6 }
        visible: input.text === "" && !input.activeFocus
        text: edit.placeholder
        color: edit.theme.muted
        font.family: edit.theme.font
        font.pixelSize: edit.theme.fontSize
        elide: Text.ElideRight
        textFormat: Text.PlainText
    }
}
