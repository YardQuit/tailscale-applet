// The Tailscale applet's bar item: the icon, its clicks and the popup it opens.
// SPDX-License-Identifier: GPL-3.0-or-later

import QtQuick
import Quickshell

// Loaded by the bar with `theme` (colours, font, sizes) and `barWindow` (the bar's window, which the
// popup anchors to). Left click opens and closes the popup, right click turns Tailscale on or off,
// middle click refreshes at once.
Item {
    id: widget

    property var theme
    property var barWindow
    property bool open: false
    property real rightEdge: 0
    // The core's latest view (an empty "unknown" one before the first), for tests.
    readonly property var view: backend.shown
    // The service that talks to the core, for tests.
    readonly property var service: backend

    // Omarchy's bar sizes: a 12 px icon in a 27 px slot at a 12 px bar font, both scaled with the font.
    readonly property real barFontScale: (theme?.barFontSize ?? 12) / 12
    readonly property int iconSize: Math.max(1, Math.round(12 * barFontScale))

    implicitWidth: Math.round(27 * barFontScale)
    implicitHeight: theme?.barHeight ?? 28

    Service {
        id: backend
        popupOpen: widget.open
    }

    TailscaleIcon {
        anchors.centerIn: parent
        size: widget.iconSize
        color: area.containsMouse || widget.open ? widget.theme.accent : widget.theme.foreground
        urgent: widget.theme.urgent
        background: widget.theme.background
        font: widget.theme.barFont
        dimmed: backend.shown.dimmed
        crossed: backend.shown.crossed
        badge: backend.shown.badge
    }

    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
        onClicked: mouse => {
            if (mouse.button === Qt.RightButton) {
                backend.act(["toggle"], true);
            } else if (mouse.button === Qt.MiddleButton) {
                backend.poll();
            } else {
                widget.rightEdge = widget.mapToItem(null, widget.width, 0).x;
                widget.open = !widget.open;
            }
        }
    }

    LazyLoader {
        active: widget.open

        Popup {
            screen: widget.barWindow?.screen ?? null
            theme: widget.theme
            service: backend
            rightEdge: widget.rightEdge
            onDismissed: widget.open = false
        }
    }
}
