// Talks to the tailscale-applet core: polls its view on timers and runs its actions in the background.
// SPDX-License-Identifier: GPL-3.0-or-later

import QtQuick
import Quickshell.Io

// Holds the core's latest view and the message line. Everything runs in background processes, one
// status run and one action at a time; an action asked for while one runs waits for it. Set `popupOpen`
// as the popup opens and closes (it picks the poll rhythm); call `poll()` and `act(args)`.
Item {
    id: service

    // True while the popup is open: a full poll every 5 s instead of a light one every 30 s.
    property bool popupOpen: false
    // The last view the core printed, or null before the first one.
    property var view: null
    // The view to draw: the last one, else an empty "unknown" view (dimmed, crossed, no rows). Its one text
    // is the front-end's own, as there is no core to give it before the first view or when it cannot start.
    readonly property var shown: view ?? emptyView
    // The text of the last action, shown for 2.2 s, and whether it was a failure.
    property string message: ""
    property bool messageUrgent: false
    // True while an action runs.
    readonly property bool busy: actionProcess.running

    readonly property var emptyView: ({
        ok: false, kind: "unknown", kindText: "Waiting for tailscale-applet", title: "", subtitle: "", error: "",
        badge: "",
        crossed: true, dimmed: true, toggle: { shown: false, checked: false, hint: "", args: [] },
        offer: "", offerText: "", offerHint: "", offerArgs: [], light: false, machinesShown: false, machines: [],
        machinesTitle: "", machinesFilteredTitle: "", machinesEmpty: "", searchShown: false,
        exitNodesShown: false, exitNodes: [], accounts: [], accountsShown: false,
        texts: { machines: "", exitNodes: "", connections: "", search: "", noMatch: "", copyHint: "",
                 renameHint: "", phrases: [], busy: "" }
    })

    property bool pollQueued: false
    // The command of the action asked for while another ran, or null.
    property var actionQueued: null

    // Asks the core for a fresh view. A poll asked for while one runs happens once when it ends.
    function poll() {
        if (statusProcess.running) {
            pollQueued = true;
            return;
        }
        statusProcess.command = ["tailscale-applet", "status"].concat(popupOpen ? [] : ["--light"]);
        statusProcess.running = true;
    }

    // Runs one core action (the view's `args`, e.g. ["toggle"]). Asked for while another runs, it runs when
    // that one ends; a later one asked for meanwhile takes its place. `notify` also sends a failure through
    // the desktop's notifications (for a closed popup).
    function act(args, notify) {
        const command = ["tailscale-applet"].concat(notify ? ["--notify"] : [], args);
        if (actionProcess.running) {
            actionQueued = command;
            return;
        }
        actionProcess.command = command;
        actionProcess.running = true;
    }

    // Shows `text` in the message line for 2.2 s.
    function say(text, urgent) {
        message = text;
        messageUrgent = urgent;
        messageTimer.restart();
    }

    onPopupOpenChanged: {
        pollTimer.restart();
        poll();
    }
    Component.onCompleted: poll()

    Timer {
        id: pollTimer
        interval: service.popupOpen ? 5000 : 30000
        repeat: true
        running: true
        onTriggered: service.poll()
    }

    Timer {
        id: messageTimer
        interval: 2200
        onTriggered: service.message = ""
    }

    // The polls after an action: at 0.6 s and again at 2 s.
    Timer {
        id: soon
        interval: 600
        onTriggered: service.poll()
    }
    Timer {
        id: later
        interval: 2000
        onTriggered: service.poll()
    }

    Process {
        id: statusProcess

        stdout: StdioCollector {
            // A run that fails or prints something else leaves the last view as it is, and so does a light
            // view that ends after the popup opened (the full poll queued behind it brings the rows).
            onStreamFinished: {
                try {
                    const next = JSON.parse(text);
                    if (next !== null && typeof next === "object" && typeof next.kind === "string"
                            && !(next.light && service.popupOpen))
                        service.view = next;
                } catch (e) {
                }
            }
        }
        onExited: Qt.callLater(() => {
            if (service.pollQueued) {
                service.pollQueued = false;
                service.poll();
            }
        })
    }

    Process {
        id: actionProcess

        stdout: StdioCollector { id: actionOut }
        stderr: StdioCollector { id: actionErr }
        onExited: code => Qt.callLater(() => {
            if (code === 0) {
                const text = actionOut.text.trim();
                if (text !== "")
                    service.say(text, false);
            } else {
                const text = actionErr.text.trim();
                if (text !== "")
                    service.say(text, true);
            }
            soon.restart();
            later.restart();
            if (service.actionQueued !== null) {
                actionProcess.command = service.actionQueued;
                service.actionQueued = null;
                actionProcess.running = true;
            }
        })
    }
}
