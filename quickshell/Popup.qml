// The applet's popup: a window under the bar that shows the core's view and takes the keyboard.
// SPDX-License-Identifier: GPL-3.0-or-later

import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Wayland
import "Glyphs.js" as Glyphs

// A clear layer over the whole screen holding the popup frame, so a click outside it or Escape closes
// it (`dismissed()`). Make it with a LazyLoader that is active while the popup is open, so it starts
// fresh (cursor hidden, search empty) each time. Everything it draws and every action it runs comes
// from `service`.
PanelWindow {
    id: popup

    required property var theme
    required property var service
    // Where the bar icon's right edge is on the screen; the popup's right edge goes there.
    required property real rightEdge
    signal dismissed

    readonly property var view: service.shown
    readonly property var texts: view.texts
    readonly property int contentWidth: Math.round(theme.fontSize * 29)

    // The keyboard cursor: an index into `entries`, drawn only once a key or the mouse has shown it.
    property int cursor: 0
    property bool cursorShown: false
    // The machine whose copy menu is open (a view row), the menu's cursor, and the connection being renamed.
    property var menuMachine: null
    property int menuIndex: 0
    property string renamingKey: ""
    // What the mouse hovers, for the foot line.
    property string hoverTip: ""
    property int phrase: 0

    readonly property var accounts: view.accountsShown ? view.accounts : []
    readonly property var exitNodes: view.exitNodesShown ? view.exitNodes : []
    readonly property string query: searchField.text.trim().toLowerCase()
    readonly property bool filtering: view.searchShown && query !== ""
    readonly property var machines: filtering ? view.machines.filter(m => m.search.includes(query)) : view.machines
    readonly property int toggleCount: view.toggle.shown ? 1 : 0
    readonly property int offerCount: view.offer === "operator" ? 1 : 0
    readonly property int accountBase: toggleCount + offerCount
    readonly property int exitBase: accountBase + accounts.length
    readonly property int machineBase: exitBase + exitNodes.length
    readonly property int entryCount: machineBase + machines.length

    anchors { top: true; bottom: true; left: true; right: true }
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "tailscale-applet"
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive
    color: "transparent"

    // The row under the cursor as {kind, row}, or null.
    function entryAt(i) {
        if (i < 0 || i >= entryCount)
            return null;
        if (i < toggleCount)
            return { kind: "toggle", row: null };
        if (i < accountBase)
            return { kind: "offer", row: null };
        if (i < exitBase)
            return { kind: "account", row: accounts[i - accountBase] };
        if (i < machineBase)
            return { kind: "exit", row: exitNodes[i - exitBase] };
        return { kind: "machine", row: machines[i - machineBase] };
    }

    // Moves the cursor; the first press only shows it.
    function move(step) {
        if (!cursorShown) {
            cursorShown = true;
            return;
        }
        cursor = Math.max(0, Math.min(entryCount - 1, cursor + step));
    }

    // Runs an action from the view (null args do nothing); the bar's notification is for a closed popup only.
    function run(args) {
        if (args)
            service.act(args, false);
    }

    // Does what Enter does on the row at `i`.
    function activate(i) {
        const e = entryAt(i);
        if (!e)
            return;
        if (e.kind === "toggle")
            run(view.toggle.args);
        else if (e.kind === "offer")
            run(view.offerArgs);
        else if (e.kind === "machine")
            openMenu(e.row);
        else
            run(e.row.args);
    }

    // Opens the copy menu of a machine.
    function openMenu(machine) {
        if (machine.copy.length === 0)
            return;
        menuMachine = machine;
        menuIndex = 0;
    }

    // Copies with the machine row's args (copyIpv4, copyName or copyDns) if the cursor is on a machine.
    function copyField(field) {
        const e = entryAt(cursor);
        if (cursorShown && e && e.kind === "machine")
            run(e.row[field]);
    }

    // Starts renaming the connection under the cursor.
    function startRename(key) {
        renamingKey = key;
    }

    // Scrolls so `item` is inside the visible part.
    function reveal(item) {
        const y = item.mapToItem(flick.contentItem, 0, 0).y;
        if (y < flick.contentY)
            flick.contentY = Math.max(0, y - 6);
        else if (y + item.height > flick.contentY + flick.height)
            flick.contentY = y + item.height - flick.height + 6;
    }

    // Back to key handling, after a text field.
    function focusKeys() {
        keys.forceActiveFocus();
    }

    onEntryCountChanged: cursor = Math.min(cursor, Math.max(0, entryCount - 1))

    Timer {
        interval: 2800
        repeat: true
        running: true
        onTriggered: popup.phrase++
    }

    MouseArea {
        anchors.fill: parent
        onClicked: popup.dismissed()
    }

    Item {
        id: keys
        anchors.fill: parent
        focus: true

        Keys.onPressed: event => {
            if (event.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))
                return;
            event.accepted = true;
            const key = event.key;
            if (popup.menuMachine) {
                const last = popup.menuMachine.copy.length - 1;
                if (key === Qt.Key_Escape)
                    popup.menuMachine = null;
                else if (key === Qt.Key_Down || key === Qt.Key_J)
                    popup.menuIndex = Math.min(last, popup.menuIndex + 1);
                else if (key === Qt.Key_Up || key === Qt.Key_K)
                    popup.menuIndex = Math.max(0, popup.menuIndex - 1);
                else if (key === Qt.Key_Return || key === Qt.Key_Enter || key === Qt.Key_Space)
                    popup.chooseCopy(popup.menuIndex);
                return;
            }
            if (key === Qt.Key_Escape)
                popup.dismissed();
            else if (key === Qt.Key_Down || key === Qt.Key_J)
                popup.move(1);
            else if (key === Qt.Key_Up || key === Qt.Key_K)
                popup.move(-1);
            else if (key === Qt.Key_Return || key === Qt.Key_Enter || key === Qt.Key_Space) {
                if (popup.cursorShown)
                    popup.activate(popup.cursor);
            } else if (key === Qt.Key_T)
                popup.run(popup.view.toggle.args);
            else if (key === Qt.Key_R)
                popup.service.poll();
            else if (key === Qt.Key_C)
                popup.copyField("copyIpv4");
            else if (key === Qt.Key_N)
                popup.copyField("copyName");
            else if (key === Qt.Key_D)
                popup.copyField("copyDns");
            else if (key === Qt.Key_E) {
                const e = popup.entryAt(popup.cursor);
                if (popup.cursorShown && e && e.kind === "account")
                    popup.startRename(e.row.key);
            } else if (key === Qt.Key_Slash) {
                if (popup.view.searchShown)
                    searchField.forceActiveFocus();
            } else
                event.accepted = false;
        }
    }

    // Copies the menu's entry and closes the menu.
    function chooseCopy(i) {
        run(menuMachine.copy[i].args);
        menuMachine = null;
    }

    Rectangle {
        id: frame
        x: Math.max(0, Math.min(popup.width - width, popup.rightEdge - width))
        y: popup.theme.barHeight
        width: popup.contentWidth + 2
        // Fits what it holds, up to the screen's height or 43 lines.
        height: Math.min(popup.height - popup.theme.barHeight - 20, Math.round(popup.theme.fontSize * 43),
                         column.height + foot.height) + 2
        color: popup.theme.background
        border.width: 1
        border.color: popup.theme.accent

        // Clicks on the frame do not close the popup.
        MouseArea { anchors.fill: parent }

        Flickable {
            id: flick
            x: 1
            y: 1
            width: popup.contentWidth
            height: Math.min(column.height, parent.height - 2 - foot.height)
            contentWidth: width
            contentHeight: column.height
            clip: true
            boundsBehavior: Flickable.StopAtBounds

            ColumnLayout {
                id: column
                width: popup.contentWidth
                spacing: 0

                // Hero: icon, title, subtitle or phrase, and the switch.
                RowLayout {
                    Layout.fillWidth: true
                    Layout.margins: 10
                    spacing: 10

                    TailscaleIcon {
                        size: Math.round(popup.theme.fontSizeTitle * 1.6)
                        color: popup.theme.foreground
                        urgent: popup.theme.urgent
                        background: popup.theme.background
                        font: popup.theme.font
                        dimmed: popup.view.dimmed
                        crossed: popup.view.crossed
                        badge: popup.view.badge
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2

                        Text {
                            Layout.fillWidth: true
                            text: popup.view.title
                            color: popup.theme.foreground
                            font.family: popup.theme.font
                            font.pixelSize: popup.theme.fontSizeHeading
                            font.bold: true
                            elide: Text.ElideRight
                            textFormat: Text.PlainText
                        }
                        Text {
                            Layout.fillWidth: true
                            text: popup.view.subtitle !== "" ? popup.view.subtitle
                                : popup.texts.phrases.length > 0
                                    ? popup.texts.phrases[popup.phrase % popup.texts.phrases.length] : ""
                            color: popup.theme.muted
                            font.family: popup.theme.font
                            font.pixelSize: popup.theme.fontSizeSmall
                            elide: Text.ElideRight
                            textFormat: Text.PlainText
                        }
                    }

                    Text {
                        visible: popup.service.busy
                        text: popup.texts.busy
                        color: popup.theme.muted
                        font.family: popup.theme.font
                        font.pixelSize: popup.theme.fontSizeSmall
                        textFormat: Text.PlainText
                    }
                    ToggleSwitch {
                        visible: popup.view.toggle.shown
                        theme: popup.theme
                        checked: popup.view.toggle.checked
                        opacity: popup.service.busy ? 0.5 : 1
                        cursored: popup.cursorShown && popup.cursor === 0 && popup.toggleCount === 1
                        onClicked: popup.run(popup.view.toggle.args)
                        onHovered: inside => popup.hoverTip = inside ? popup.view.toggle.hint : ""
                    }
                }

                // The message line: the last action's text, else the view's own note.
                Text {
                    readonly property string shownText: popup.service.message !== "" ? popup.service.message
                        : popup.view.error
                    visible: shownText !== ""
                    Layout.fillWidth: true
                    Layout.leftMargin: 10
                    Layout.rightMargin: 10
                    Layout.bottomMargin: 8
                    text: shownText
                    color: popup.service.message !== "" && !popup.service.messageUrgent
                        ? popup.theme.muted : popup.theme.urgent
                    font.family: popup.theme.font
                    font.pixelSize: popup.theme.fontSizeSmall
                    elide: Text.ElideRight
                    textFormat: Text.PlainText
                }

                ListRow {
                    visible: popup.offerCount === 1
                    Layout.fillWidth: true
                    theme: popup.theme
                    glyph: Glyphs.authorize
                    title: popup.view.offerText
                    cursored: popup.cursorShown && popup.cursor === popup.toggleCount
                    hint: popup.view.offerHint
                    onClicked: popup.run(popup.view.offerArgs)
                    onTip: text => popup.hoverTip = text
                    onHoveredChanged: if (hovered) { popup.cursor = popup.toggleCount; popup.cursorShown = true; }
                }

                // CONNECTIONS
                Section {
                    visible: popup.accounts.length > 0
                    title: popup.texts.connections
                }
                Repeater {
                    model: popup.accounts

                    ListRow {
                        required property var modelData
                        required property int index
                        readonly property int at: popup.accountBase + index
                        Layout.fillWidth: true
                        theme: popup.theme
                        glyph: Glyphs.account
                        title: modelData.title
                        selected: modelData.selected
                        cursored: popup.cursorShown && popup.cursor === at
                        buttonGlyph: Glyphs.rename
                        buttonHint: popup.texts.renameHint
                        editing: popup.renamingKey === modelData.key
                        onClicked: popup.run(modelData.args)
                        onButtonClicked: popup.startRename(modelData.key)
                        onRenamed: text => {
                            const name = text.trim();
                            popup.renamingKey = "";
                            popup.focusKeys();
                            if (name !== "")
                                popup.run(modelData.renameArgs.concat([name]));
                        }
                        onRenameCancelled: {
                            popup.renamingKey = "";
                            popup.focusKeys();
                        }
                        onTip: text => popup.hoverTip = text
                        onCursoredChanged: if (cursored) popup.reveal(this)
                        onHoveredChanged: if (hovered) { popup.cursor = at; popup.cursorShown = true; }
                    }
                }

                // EXIT NODES
                Section {
                    visible: popup.exitNodes.length > 0
                    title: popup.texts.exitNodes
                }
                Repeater {
                    model: popup.exitNodes

                    ListRow {
                        required property var modelData
                        required property int index
                        readonly property int at: popup.exitBase + index
                        Layout.fillWidth: true
                        theme: popup.theme
                        glyph: Glyphs.exitNode
                        title: modelData.title
                        selected: modelData.active
                        cursored: popup.cursorShown && popup.cursor === at
                        hint: modelData.hint
                        onClicked: popup.run(modelData.args)
                        onTip: text => popup.hoverTip = text
                        onCursoredChanged: if (cursored) popup.reveal(this)
                        onHoveredChanged: if (hovered) { popup.cursor = at; popup.cursorShown = true; }
                    }
                }

                // MACHINES
                Section {
                    visible: popup.view.machinesShown
                    title: popup.filtering
                        ? popup.view.machinesFilteredTitle.replace("%1", popup.machines.length)
                            .replace("%2", popup.view.machines.length)
                        : popup.view.machinesTitle
                }
                LineEdit {
                    id: searchField
                    visible: popup.view.searchShown
                    Layout.fillWidth: true
                    Layout.leftMargin: 10
                    Layout.rightMargin: 10
                    Layout.bottomMargin: 6
                    theme: popup.theme
                    placeholder: popup.texts.search
                    onAccepted: moved(1)
                    onEscaped: {
                        if (text !== "")
                            text = "";
                        else
                            popup.focusKeys();
                    }
                    onMoved: step => {
                        popup.focusKeys();
                        popup.cursorShown = true;
                        const target = step > 0 ? popup.machineBase : popup.machineBase - 1;
                        popup.cursor = Math.max(0, Math.min(target, popup.entryCount - 1));
                    }
                }
                Repeater {
                    model: popup.machines

                    ListRow {
                        required property var modelData
                        required property int index
                        readonly property int at: popup.machineBase + index
                        Layout.fillWidth: true
                        theme: popup.theme
                        glyph: Glyphs.osGlyph(modelData.os)
                        title: modelData.title
                        caption: modelData.caption
                        cursored: popup.cursorShown && popup.cursor === at
                        buttonGlyph: Glyphs.copy
                        hint: popup.texts.copyHint
                        buttonHint: popup.texts.copyHint
                        onClicked: popup.openMenu(modelData)
                        onButtonClicked: popup.openMenu(modelData)
                        onTip: text => popup.hoverTip = text
                        onCursoredChanged: if (cursored) popup.reveal(this)
                        onHoveredChanged: if (hovered) { popup.cursor = at; popup.cursorShown = true; }
                    }
                }
                Text {
                    visible: text !== ""
                    Layout.fillWidth: true
                    Layout.margins: 10
                    text: popup.view.machines.length === 0 ? popup.view.machinesEmpty
                        : popup.machines.length === 0 ? popup.texts.noMatch : ""
                    color: popup.theme.muted
                    font.family: popup.theme.font
                    font.pixelSize: popup.theme.fontSizeSmall
                    elide: Text.ElideRight
                    textFormat: Text.PlainText
                }
            }
        }

        // The foot line: what the row under the mouse or the cursor does.
        Text {
            id: foot
            readonly property var entry: popup.cursorShown ? popup.entryAt(popup.cursor) : null
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 1 }
            leftPadding: 10
            rightPadding: 10
            height: Math.round(popup.theme.fontSize * 1.8)
            verticalAlignment: Text.AlignVCenter
            text: popup.hoverTip !== "" ? popup.hoverTip
                : !entry ? ""
                : entry.kind === "toggle" ? popup.view.toggle.hint
                : entry.kind === "offer" ? popup.view.offerHint
                : entry.kind === "account" ? popup.texts.renameHint
                : entry.kind === "exit" ? entry.row.hint : popup.texts.copyHint
            color: popup.theme.muted
            font.family: popup.theme.font
            font.pixelSize: popup.theme.fontSizeSmall
            elide: Text.ElideRight
            textFormat: Text.PlainText

            Rectangle {
                anchors { left: parent.left; right: parent.right; top: parent.top }
                height: 1
                color: popup.theme.line
            }
        }

        // The copy menu, over the list: one line per value the machine has.
        MouseArea {
            anchors.fill: parent
            visible: popup.menuMachine !== null
            onClicked: popup.menuMachine = null

            Rectangle {
                anchors.centerIn: parent
                width: Math.min(parent.width - 20, Math.round(popup.theme.fontSize * 22))
                height: menuColumn.height + 2
                color: popup.theme.background
                border.width: 1
                border.color: popup.theme.accent

                MouseArea { anchors.fill: parent }

                Column {
                    id: menuColumn
                    x: 1
                    y: 1
                    width: parent.width - 2

                    Repeater {
                        model: popup.menuMachine ? popup.menuMachine.copy : []

                        Rectangle {
                            required property var modelData
                            required property int index
                            width: parent.width
                            height: Math.round(popup.theme.fontSize * 2.2)
                            color: popup.menuIndex === index ? popup.theme.surface : "transparent"

                            Text {
                                anchors { fill: parent; leftMargin: 8; rightMargin: 8 }
                                verticalAlignment: Text.AlignVCenter
                                text: parent.modelData.label
                                color: popup.menuIndex === parent.index ? popup.theme.accent : popup.theme.foreground
                                font.family: popup.theme.font
                                font.pixelSize: popup.theme.fontSize
                                elide: Text.ElideRight
                                textFormat: Text.PlainText
                            }
                            MouseArea {
                                anchors.fill: parent
                                hoverEnabled: true
                                onContainsMouseChanged: if (containsMouse) popup.menuIndex = parent.index
                                onClicked: popup.chooseCopy(parent.index)
                            }
                        }
                    }
                }
            }
        }
    }

    // A section's header: a thin rule and a small upper-case title.
    component Section: ColumnLayout {
        property string title: ""
        Layout.fillWidth: true
        spacing: 0

        Rectangle {
            Layout.fillWidth: true
            Layout.topMargin: 6
            implicitHeight: 1
            color: popup.theme.line
        }
        Text {
            Layout.fillWidth: true
            Layout.margins: 10
            Layout.bottomMargin: 4
            text: parent.title
            color: popup.theme.muted
            font.family: popup.theme.font
            font.pixelSize: popup.theme.fontSizeSmall
            font.bold: true
            elide: Text.ElideRight
            textFormat: Text.PlainText
        }
    }
}
