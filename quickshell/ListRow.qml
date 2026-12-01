// One row of the popup: a glyph, a title, an optional caption and an optional button at the right.
// SPDX-License-Identifier: GPL-3.0-or-later

import QtQuick
import QtQuick.Layouts

// A clickable row. `selected` marks the chosen one (the connection in use, the active exit node),
// `cursored` the row the keyboard is on. `buttonGlyph` adds a button, drawn while the row is hovered or
// under the cursor. `editing` swaps the title for a text field seeded with the title.
Rectangle {
    id: row

    required property var theme
    property string glyph: ""
    property string title: ""
    property string caption: ""
    property bool selected: false
    property bool cursored: false
    property string buttonGlyph: ""
    property bool editing: false
    // The row's hint for the popup's foot line while hovered or under the cursor.
    property string hint: ""
    property string buttonHint: ""
    readonly property bool hovered: area.containsMouse
    signal clicked
    signal buttonClicked
    signal renamed(string text)
    signal renameCancelled
    signal tip(string text)

    implicitHeight: Math.round(theme.fontSize * (caption !== "" ? 3.1 : 2.2))
    color: selected ? theme.surface : "transparent"
    border.width: cursored ? 1 : 0
    border.color: theme.foreground

    onEditingChanged: if (editing) {
        edit.text = title;
        edit.forceActiveFocus();
        edit.selectAll();
    }

    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        onClicked: row.clicked()
        onContainsMouseChanged: row.tip(containsMouse ? row.hint : "")
    }

    RowLayout {
        anchors { fill: parent; leftMargin: 8; rightMargin: 8 }
        spacing: 8

        Text {
            visible: row.glyph !== ""
            text: row.glyph
            color: row.selected ? row.theme.accent : row.theme.foreground
            font.family: row.theme.font
            font.pixelSize: row.theme.fontSizeHeading
            textFormat: Text.PlainText
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 0

            Text {
                visible: !row.editing
                Layout.fillWidth: true
                text: row.title
                color: row.selected ? row.theme.accent : row.theme.foreground
                font.family: row.theme.font
                font.pixelSize: row.theme.fontSize
                elide: Text.ElideRight
                textFormat: Text.PlainText
            }
            LineEdit {
                id: edit
                visible: row.editing
                Layout.fillWidth: true
                theme: row.theme
                onAccepted: row.renamed(text)
                onEscaped: row.renameCancelled()
            }
            Text {
                visible: row.caption !== "" && !row.editing
                Layout.fillWidth: true
                text: row.caption
                color: row.theme.muted
                font.family: row.theme.font
                font.pixelSize: row.theme.fontSizeSmall
                elide: Text.ElideRight
                textFormat: Text.PlainText
            }
        }

        // Always takes its room, so a hovered row does not shift its title.
        Text {
            visible: row.buttonGlyph !== "" && !row.editing
            opacity: row.hovered || row.cursored ? 1 : 0
            text: row.buttonGlyph
            color: buttonArea.containsMouse ? row.theme.accent : row.theme.muted
            font.family: row.theme.font
            font.pixelSize: row.theme.fontSizeHeading
            textFormat: Text.PlainText

            MouseArea {
                id: buttonArea
                anchors { fill: parent; margins: -4 }
                hoverEnabled: true
                onClicked: row.buttonClicked()
                onContainsMouseChanged: row.tip(containsMouse ? row.buttonHint : row.hint)
            }
        }
    }
}
