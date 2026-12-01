#!/usr/bin/bash
# quickshell-load.sh: loads the QuickShell applet inside niwaniwa's built image and fails on QML errors.
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Usage:
#   ./tests/quickshell-load.sh [image]
#
# The image defaults to localhost/niwaniwa:latest; without podman or that image the check is skipped.
# quickshell/ is copied to a temporary folder (its popup is a layer-shell window, which needs a real
# compositor, so the copy makes it a FloatingWindow) and run on Qt's offscreen platform from a test
# shell.qml that holds BarWidget in a stand-in bar window with every theme property niwaniwa passes, and
# opens the popup. The core is on the PATH through a wrapper that answers status with the saved state
# "connected" and only logs actions, so no tailscaled is needed. Zero QML errors or warnings passes.
#
# set -e is deliberately absent: this reports rather than aborts.
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
IMAGE="${1:-localhost/niwaniwa:latest}"

if ! command -v podman >/dev/null || ! podman image exists "${IMAGE}" 2>/dev/null; then
    echo "skipped: no podman or no image ${IMAGE}"
    exit 0
fi

WORK="$(mktemp -d)"
trap 'rm -rf "${WORK}"' EXIT
# The container's user is not the host's, so it reads the copies as "other".
chmod 0755 "${WORK}"

mkdir -m 0755 "${WORK}/q" "${WORK}/wrap"
cp "${ROOT}"/quickshell/* "${WORK}/q/"
sed -i 's/^PanelWindow {/FloatingWindow {/; /anchors { top: true; bottom: true/d; /exclusionMode:/d; /WlrLayershell/d;
    s/^    id: popup$/    id: popup\n    implicitWidth: 700\n    implicitHeight: 900/' "${WORK}/q/Popup.qml"

cat > "${WORK}/q/shell.qml" <<'QML'
import QtQuick
import Quickshell

ShellRoot {
    FloatingWindow {
        id: bar
        implicitWidth: 600
        implicitHeight: 28

        BarWidget {
            id: widget
            x: 500
            theme: QtObject {
                readonly property color background: "#080d15"
                readonly property color surface: "#1f2937"
                readonly property color foreground: "#dadada"
                readonly property color muted: "#838a97"
                readonly property color accent: "#45b1e8"
                readonly property color urgent: "#fa7970"
                readonly property color line: "#99838a97"
                readonly property string font: "monospace"
                readonly property int fontSize: 13
                readonly property int fontSizeSmall: 11
                readonly property int fontSizeHeading: 15
                readonly property int fontSizeTitle: 20
                readonly property string barFont: "monospace"
                readonly property int barFontSize: 13
                readonly property int barHeight: 30
            }
            barWindow: bar
            Timer { interval: 1500; running: true; onTriggered: widget.open = true }
            Timer { interval: 4000; running: true; onTriggered: console.warn("view " + widget.view.kind + " " + widget.view.machines.length) }
        }
    }
}
QML

# A stand-in core: status comes from the saved state, every other command is only logged.
cat > "${WORK}/wrap/tailscale-applet" <<'SH'
#!/bin/sh
if [ "$1" = status ]; then
    shift
    exec python3 -I /app/bin/tailscale-applet status "$@" --preview connected
fi
echo "$*" >> /tmp/rt/actions.log
echo done
SH
chmod 0755 "${WORK}/wrap/tailscale-applet"

log="$(podman run --rm --user 1000:1000 --network=none \
    -e HOME=/tmp -e XDG_RUNTIME_DIR=/tmp/rt -e QT_QPA_PLATFORM=offscreen -e LANG=C.UTF-8 \
    -e PATH=/wrap:/usr/local/bin:/usr/bin:/bin:/usr/sbin \
    -v "${WORK}/q:/q:ro,Z" -v "${WORK}/wrap:/wrap:ro,Z" \
    -v "${ROOT}/bin:/app/bin:ro,Z" -v "${ROOT}/core:/app/core:ro,Z" -v "${ROOT}/fixtures:/app/fixtures:ro,Z" \
    "${IMAGE}" bash -c 'mkdir -m700 -p /tmp/rt; timeout 8 qs --no-color -p /q/shell.qml' 2>&1)"

errors="$(grep -E 'ERROR|WARN|Could not open|TypeError|ReferenceError|is not a type|unavailable|Cannot assign|not loaded|will not function' <<< "${log}" |
    grep -vE 'Could not find an available backend|pipewire|greetd|window masks|qml: view ')"
if [ -z "${errors}" ] && grep -q 'Configuration Loaded' <<< "${log}" &&
    grep -q 'WARN qml: view connected [1-9]' <<< "${log}"; then
    echo "  ok    the applet loads and its popup opens"
    exit 0
fi
echo "  FAIL  the applet loads and its popup opens"
printf '        %s\n' "${errors:-no loaded configuration, or no view with machines from the core}"
exit 1
