#!/usr/bin/env bash
# make-deb.sh: pack a finished ffplay-custom build into a .deb that people can install with one command.
#
#   ./scripts/make-deb.sh [work folder] [version]
#
# The work folder is where you built (default ~/ffplay-custom-build; give ~/build if that is where you built),
# the version defaults to the newest "## vNNN" heading in CHANGELOG.md (so v96d gives package version 96d-1).
# The .deb lands in dist/ inside the repo. Build it on Ubuntu 24.04 (the oldest system you want it to run on).
#
# What the package does NOT do: it never contains a file called ffplay, ffmpeg or ffprobe, never ships FFmpeg libraries,
# and never declares Conflicts, Replaces or Provides. An FFmpeg or ffplay that is already installed stays untouched.
set -e

VER=6.1.1
REPO=$(cd "$(dirname "$0")/.." && pwd)
WORK=${1:-$HOME/ffplay-custom-build}
BIN="$WORK/ffmpeg-$VER/ffplay"
NAME=ffplay-custom

for tool in dpkg-deb dpkg-shlibdeps strip sha256sum; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo "Missing tool: $tool"
        echo "Install the packaging tools with: sudo apt install dpkg-dev binutils coreutils"
        exit 1
    fi
done
if [ ! -x "$BIN" ]; then
    echo "There is no built player at $BIN."
    echo "Build first (./scripts/build.sh), or give the folder you built in: ./scripts/make-deb.sh ~/build"
    exit 1
fi
for f in assets/logo.png tools/ffplay-mpris tools/ffplay-fetch LICENSE NOTICE.md README.md patches/ffplay-custom.patch; do
    [ -f "$REPO/$f" ] || { echo "$f is missing from the repository."; exit 1; }
done

# Version: the second argument, or the newest "## vNNN" heading of the changelog
TAG=${2:-$(grep -m1 -oE '^## v[0-9]+[a-z]?' "$REPO/CHANGELOG.md" | sed 's/^## //')}
if [ -z "$TAG" ]; then
    echo "Could not read the version from CHANGELOG.md. Give it as the second argument, for example: v96d"
    exit 1
fi
DEBVER="${TAG#v}-1"
ARCH=$(dpkg --print-architecture)
OUT="$REPO/dist"
STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
PKG="$STAGE/pkg"

echo "Packing $NAME $DEBVER ($ARCH) from $BIN"

# 1. The files, in the places a package puts them
install -d "$PKG/usr/bin" "$PKG/usr/lib/$NAME" "$PKG/usr/share/applications" \
           "$PKG/usr/share/icons/hicolor/512x512/apps" "$PKG/usr/share/$NAME" "$PKG/usr/share/doc/$NAME" "$PKG/DEBIAN"

# The real player goes in its own folder, so nothing in /usr/bin can ever be mistaken for the system's ffplay
install -m 755 "$BIN" "$PKG/usr/lib/$NAME/$NAME"
strip --strip-unneeded "$PKG/usr/lib/$NAME/$NAME"

# /usr/bin/ffplay-custom is a tiny launcher: it gives a new user the idle-screen logo, then starts the player
cat > "$PKG/usr/bin/$NAME" <<'WRAP'
#!/bin/sh
# ffplay-custom launcher (from the .deb): puts the logo where the player looks for it, then starts the player.
if [ -n "$HOME" ] && [ ! -f "$HOME/.config/ffplay-custom/logo.png" ] && [ -f /usr/share/ffplay-custom/logo.png ]; then
    mkdir -p "$HOME/.config/ffplay-custom" 2>/dev/null && cp /usr/share/ffplay-custom/logo.png "$HOME/.config/ffplay-custom/logo.png" 2>/dev/null
fi
exec /usr/lib/ffplay-custom/ffplay-custom "$@"
WRAP
chmod 755 "$PKG/usr/bin/$NAME"

install -m 755 "$REPO/tools/ffplay-mpris" "$PKG/usr/bin/ffplay-mpris"
install -m 755 "$REPO/tools/ffplay-fetch" "$PKG/usr/bin/ffplay-fetch"
install -m 755 "$REPO/scripts/allow-mounting.sh" "$PKG/usr/bin/$NAME-allow-mounting"
install -m 644 "$REPO/assets/logo.png" "$PKG/usr/share/$NAME/logo.png"
install -m 644 "$REPO/assets/logo.png" "$PKG/usr/share/icons/hicolor/512x512/apps/$NAME.png"

cat > "$PKG/usr/share/applications/$NAME.desktop" <<'DESK'
[Desktop Entry]
Type=Application
Name=ffplay-custom
Comment=Custom media player based on FFmpeg and SDL2
Exec=ffplay-custom %F
TryExec=ffplay-custom
Icon=ffplay-custom
Terminal=false
Categories=AudioVideo;Audio;Video;Player;
MimeType=audio/mpeg;audio/mp4;audio/x-m4a;audio/ogg;audio/opus;audio/x-opus+ogg;audio/flac;audio/wav;audio/x-wav;audio/webm;video/mp4;video/x-matroska;video/webm;video/quicktime;video/x-msvideo;video/ogg;
DESK
chmod 644 "$PKG/usr/share/applications/$NAME.desktop"

# Licence and source pointers (the LGPL asks for these next to a binary)
install -m 644 "$REPO/LICENSE" "$PKG/usr/share/doc/$NAME/LICENSE"
install -m 644 "$REPO/NOTICE.md" "$PKG/usr/share/doc/$NAME/NOTICE.md"
install -m 644 "$REPO/assets/LICENSE.logo" "$PKG/usr/share/doc/$NAME/LICENSE.logo"
install -m 644 "$REPO/README.md" "$PKG/usr/share/doc/$NAME/README.md"
install -m 644 "$REPO/patches/ffplay-custom.patch" "$PKG/usr/share/doc/$NAME/ffplay-custom.patch"
cat > "$PKG/usr/share/doc/$NAME/copyright" <<COPY
ffplay-custom is a modified version of fftools/ffplay.c from FFmpeg $VER (https://ffmpeg.org).

Copyright (c) 2003 Fabrice Bellard and the FFmpeg developers, and the ffplay-custom changes.
License: GNU Lesser General Public License, version 2.1 or later (the full text is in LICENSE next to this file,
and in /usr/share/common-licenses/LGPL-2.1 on Debian-based systems).

Source code of this exact build: https://github.com/cineart17/ffplay-custom (tag $TAG)
Every change against the original FFmpeg file: ffplay-custom.patch (next to this file)
Build configuration: ./configure --disable-programs --enable-ffplay --disable-doc --enable-libdav1d
No --enable-gpl and no --enable-nonfree. See NOTICE.md for the libraries it uses.
COPY
chmod 644 "$PKG/usr/share/doc/$NAME/copyright"

# 2. Safety check: nothing here may look like, or replace, a system FFmpeg
BAD=$(find "$PKG" \( -name 'ffplay' -o -name 'ffmpeg' -o -name 'ffprobe' -o -name 'libav*' -o -name 'libsw*' -o -name 'libpostproc*' \) | head -5)
if [ -n "$BAD" ]; then
    echo "Stopping: the package would contain files that belong to a system FFmpeg:"
    echo "$BAD"
    exit 1
fi

# 3. Dependencies: the libraries the binary really links to (worked out from the binary), plus the tools it calls
mkdir -p "$STAGE/debian"
printf 'Source: %s\n\nPackage: %s\nArchitecture: any\n' "$NAME" "$NAME" > "$STAGE/debian/control"
SHLIBS=$(cd "$STAGE" && dpkg-shlibdeps -O -e"$PKG/usr/lib/$NAME/$NAME" 2>/dev/null | sed -n 's/^shlibs:Depends=//p')
if [ -z "$SHLIBS" ]; then
    echo "Could not work out the library dependencies of the binary (dpkg-shlibdeps printed nothing)."
    echo "Is it a normal Linux build of ffplay? Try: ldd $BIN"
    exit 1
fi
EXTRA="zenity, python3, python3-gi, gir1.2-glib-2.0, fontconfig, fonts-dejavu-core, python3-mutagen, ca-certificates, udisks2"
SIZE=$(du -sk "$PKG" | cut -f1)

cat > "$PKG/DEBIAN/control" <<CTRL
Package: $NAME
Version: $DEBVER
Section: video
Priority: optional
Architecture: $ARCH
Maintainer: cineart17 <https://github.com/cineart17/ffplay-custom>
Installed-Size: $SIZE
Depends: $SHLIBS, $EXTRA
Recommends: libglib2.0-bin, xdg-utils, dbus-bin
Suggests: playerctl
Homepage: https://github.com/cineart17/ffplay-custom
Description: Music and video player built by reworking FFmpeg's ffplay
 ffplay-custom has browser-style tabs, a tiled queue, picture in picture,
 a file picker, playlists and a themeable interface. It is a modified
 ffplay.c built with FFmpeg 6.1.1 and does not touch an FFmpeg or ffplay
 that is already installed: it installs as ffplay-custom only.
CTRL

# 4. Build the package
mkdir -p "$OUT"
DEB="$OUT/${NAME}_${DEBVER}_${ARCH}.deb"
dpkg-deb --build --root-owner-group -Zxz "$PKG" "$DEB" >/dev/null

echo
echo "Built: $DEB"
dpkg-deb --info "$DEB" | sed -n 's/^ \(Package\|Version\|Architecture\|Depends\):/  \1:/p'
echo "Files in the package:"
dpkg-deb --contents "$DEB" | awk '{print "  " $6}' | grep -v '/$'
echo
echo "SHA-256:"
(cd "$OUT" && sha256sum "$(basename "$DEB")")
echo
echo "Try it:      sudo apt install $DEB"
echo "Remove it:   sudo apt remove $NAME"
