#!/usr/bin/env bash
# Installs what ffplay-custom needs on Ubuntu or elementary OS (apt).
#
#   ./scripts/install-deps.sh          everything: to build the player and to run it
#   ./scripts/install-deps.sh --run    only what is needed to run a finished build
#
# It asks for your password once (sudo). See REQUIREMENTS.md for what each package is for.

set -e

RUN_PKGS="ca-certificates zenity fontconfig fonts-dejavu-core libsdl2-2.0-0 libsdl2-ttf-2.0-0 libdav1d7 python3 python3-gi python3-mutagen gir1.2-glib-2.0 udisks2 libglib2.0-bin xdg-utils dbus-bin"
BUILD_PKGS="build-essential pkg-config nasm libsdl2-dev libsdl2-ttf-dev libdav1d-dev xz-utils curl patch diffutils git unzip"

# v112f: Fedora names for the same things
if command -v apt-get >/dev/null 2>&1; then
    PM=apt
    # Some apt names differ between releases, so take the one this system has:
    # dav1d is libdav1d5 (Ubuntu 22.04), libdav1d6 (Debian 12) or libdav1d7 (newer),
    # and on Ubuntu 22.04 "dbus-bin" is only an alias for "dbus"
    pick() {
        for p in "$@"; do
            dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q "install ok installed" && { echo "$p"; return; }
        done
        for p in "$@"; do
            # A real package only: an alias such as dbus-bin on 22.04 would never show as installed
            apt-cache show "$p" 2>/dev/null | grep -q '^Package:' && { echo "$p"; return; }
        done
        echo "$1"
    }
    # A fresh system has no package lists yet, so there is nothing to choose from
    if ! apt-cache show libdav1d-dev >/dev/null 2>&1; then
        SUDO=sudo
        [ "$(id -u)" = 0 ] && SUDO=
        $SUDO apt-get update
    fi
    RUN_PKGS="${RUN_PKGS/libdav1d7/$(pick libdav1d7 libdav1d6 libdav1d5)}"
    RUN_PKGS="${RUN_PKGS/dbus-bin/$(pick dbus-bin dbus)}"
elif command -v dnf >/dev/null 2>&1; then
    PM=dnf
    RUN_PKGS="ca-certificates zenity fontconfig dejavu-sans-fonts SDL2 SDL2_ttf libdav1d python3 python3-gobject python3-mutagen udisks2 glib2 xdg-utils dbus-tools"
    BUILD_PKGS="gcc make nasm pkgconf-pkg-config SDL2-devel SDL2_ttf-devel libdav1d-devel libX11-devel zlib-devel bzip2-devel xz-devel curl xz tar patch diffutils findutils git unzip"
else
    PM=
fi

if [ -z "$PM" ]; then
    echo "This script is for apt and dnf systems (Ubuntu, elementary OS, Debian, Fedora)."
    echo "On another system, install the equivalents of: $RUN_PKGS $BUILD_PKGS"
    exit 1
fi

if [ "$1" = "--run" ]; then
    PKGS="$RUN_PKGS"
else
    PKGS="$RUN_PKGS $BUILD_PKGS"
fi

# Keep only the packages that are not installed yet
MISSING=""
for p in $PKGS; do
    if [ "$PM" = apt ]; then
        dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q "install ok installed" || MISSING="$MISSING $p"
    else
        rpm -q --whatprovides "$p" >/dev/null 2>&1 || MISSING="$MISSING $p"
    fi
done

if [ -n "$MISSING" ]; then
    echo "Installing:$MISSING"
    SUDO=sudo
    [ "$(id -u)" = 0 ] && SUDO=
    if [ "$PM" = apt ]; then
        $SUDO apt-get update
        $SUDO apt-get install -y $MISSING
    else
        $SUDO dnf install -y $MISSING
    fi
else
    echo "All needed packages are already installed."
fi

echo
echo "Checking the tools the player calls while it runs:"
for tool in zenity fc-match python3; do
    if command -v "$tool" >/dev/null 2>&1; then
        echo "  ok       $tool"
    else
        echo "  MISSING  $tool"
    fi
done
if python3 -c "import gi" >/dev/null 2>&1; then
    echo "  ok       python3-gi"
else
    echo "  MISSING  python3-gi (the desktop media controls need it)"
fi
echo "Done."
