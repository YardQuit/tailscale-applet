#!/bin/bash
# build.sh: build and check the package for one distribution.
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Usage: packaging/build.sh fedora
#
# Run as root from the top of a checkout, in a fresh Fedora 45 container: it
# installs the build tools, builds the RPM from the source archive that
# make dist writes, puts both in build/packages/fedora/ (emptied first), then
# checks the RPM: it installs, the command runs and prints a connected view,
# the command is executable and the QuickShell applet is in place.
set -euo pipefail

distro=${1:?usage: packaging/build.sh fedora}
top=$PWD
out=$top/build/packages/$distro
work=$top/build/work-$distro

# Checks the installed package.
check_installed() {
    local command=/usr/bin/tailscale-applet
    [ -x "$command" ] || { echo "not executable: $command" >&2; exit 1; }
    "$command" status --preview connected |
        python3 -c 'import json, sys; view = json.load(sys.stdin); assert view["kind"] == "connected", view'
    [ -f /usr/share/quickshell/bar-applets/tailscale/BarWidget.qml ] || {
        echo "BarWidget.qml is not installed" >&2
        exit 1
    }
    echo "package: installs, command runs, applet in place"
}

# Builds the source archive, RPM and source RPM, installs the RPM and checks it.
build_fedora() {
    dnf -y -q install rpm-build make python3 tar git
    # The checkout belongs to another account than the container's root.
    git config --global --add safe.directory "$top"
    version=$(make -s version)
    rm -rf "$work" "$out"
    mkdir -p "$work"/{SOURCES,RPMS,SRPMS,BUILD,SPECS} "$out"
    make dist
    cp "build/dist/tailscale-applet-$version.tar.gz" "$work/SOURCES/"
    cp "build/dist/tailscale-applet-$version.tar.gz" "$out/"
    # quickshell is not in Fedora, so the RPM is installed with rpm -i
    # --nodeps (and --nosignature, as the build is not signed) after its other
    # requirements are installed by hand.
    rpmbuild -ba --define "_topdir $work" packaging/fedora/tailscale-applet.spec
    cp "$work"/RPMS/noarch/*.rpm "$work"/SRPMS/*.rpm "$out/"
    dnf -y -q install --setopt=install_weak_deps=False python3 tailscale wl-clipboard xdg-utils \
        libnotify polkit
    rpm -i --nodeps --nosignature "$work"/RPMS/noarch/tailscale-applet-"$version"-*.noarch.rpm
    check_installed
}

case $distro in
    fedora) build_fedora ;;
    *) echo "unknown distribution: $distro" >&2; exit 2 ;;
esac
