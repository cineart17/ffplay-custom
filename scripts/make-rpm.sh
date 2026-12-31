#!/usr/bin/env bash
# make-rpm.sh: build ffplay-custom inside a Fedora container and pack it into an .rpm.
#
#   ./scripts/make-rpm.sh [version]
#
# Runs on any Linux with podman (or docker). The version defaults to the newest "## vNNN" heading in CHANGELOG.md.
# It builds from patches/ffplay-custom.patch on Fedora 44 (the oldest supported target), then installs the .rpm in
# clean Fedora 44 and 45 containers to check that it installs and starts. The .rpm lands in dist/.
# Like the .deb, it never contains ffplay, ffmpeg, ffprobe or FFmpeg libraries.
set -e

REPO=$(cd "$(dirname "$0")/.." && pwd)
NAME=ffplay-custom
BUILD_ON=${BUILD_ON:-44}
TEST_ON=${TEST_ON:-"44 45"}
IMAGE=registry.fedoraproject.org/fedora

# ---------------------------------------------------------------- outside the container
if [ "$1" != "--inside" ]; then
    ENGINE=$(command -v podman || command -v docker || true)
    if [ -z "$ENGINE" ]; then
        echo "Needs podman or docker. On Ubuntu or elementary OS: sudo apt install podman"
        exit 1
    fi
    TAG=${1:-$(grep -m1 -oE '^## v[0-9]+[a-z0-9]*' "$REPO/CHANGELOG.md" | sed 's/^## //')}
    [ -n "$TAG" ] || { echo "Could not read the version from CHANGELOG.md. Give it: ./scripts/make-rpm.sh v110t"; exit 1; }
    mkdir -p "$REPO/dist"
    "$ENGINE" run --rm --security-opt label=disable -v "$REPO:/repo" \
        -e HOST_OWNER="$(id -u):$(id -g)" -e ENGINE_NAME="$(basename "$ENGINE")" \
        "$IMAGE:$BUILD_ON" bash /repo/scripts/make-rpm.sh --inside "$TAG"
    RPM="${NAME}-${TAG#v}-1.fc${BUILD_ON}.x86_64.rpm"
    for rel in $TEST_ON; do
        echo
        echo "== Install test on a clean Fedora $rel"
        "$ENGINE" run --rm --security-opt label=disable -v "$REPO/dist:/dist:ro" "$IMAGE:$rel" \
            bash -c "dnf -y -q install /dist/$RPM >/dev/null && ffplay-custom -version | head -3"
    done
    echo
    echo "Built: $REPO/dist/$RPM"
    (cd "$REPO/dist" && sha256sum "$RPM")
    exit 0
fi

# ---------------------------------------------------------------- inside the container
TAG=$2
if [ -z "$SKIP_DNF" ]; then
    dnf -y install gcc make nasm pkgconf-pkg-config SDL2-devel SDL2_ttf-devel libdav1d-devel libX11-devel \
        zlib-devel bzip2-devel xz-devel curl xz tar patch diffutils findutils rpm-build binutils
fi
WORK=${WORK:-/tmp/build}
SKIP_DEPS=1 "$REPO/scripts/build.sh" "$WORK"
BIN="$WORK/ffmpeg-6.1.1/ffplay"

STAGE=$(mktemp -d)
PKG="$STAGE/pkg"
install -d "$PKG/usr/bin" "$PKG/usr/lib/$NAME" "$PKG/usr/share/applications" \
           "$PKG/usr/share/icons/hicolor/512x512/apps" "$PKG/usr/share/$NAME" \
           "$PKG/usr/share/doc/$NAME" "$PKG/usr/share/licenses/$NAME"
install -m 755 "$BIN" "$PKG/usr/lib/$NAME/$NAME"
strip --strip-unneeded "$PKG/usr/lib/$NAME/$NAME"

cat > "$PKG/usr/bin/$NAME" <<'WRAP'
#!/bin/sh
# ffplay-custom launcher (from the .rpm): puts the logo where the player looks for it, then starts the player.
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

install -m 644 "$REPO/LICENSE" "$PKG/usr/share/licenses/$NAME/LICENSE"
install -m 644 "$REPO/assets/LICENSE.logo" "$PKG/usr/share/licenses/$NAME/LICENSE.logo"
install -m 644 "$REPO/NOTICE.md" "$REPO/README.md" "$REPO/patches/ffplay-custom.patch" "$PKG/usr/share/doc/$NAME/"

BAD=$(find "$PKG" \( -name 'ffplay' -o -name 'ffmpeg' -o -name 'ffprobe' -o -name 'libav*' -o -name 'libsw*' -o -name 'libpostproc*' \) | head -5)
if [ -n "$BAD" ]; then
    echo "Stopping: the package would contain files that belong to a system FFmpeg:"
    echo "$BAD"
    exit 1
fi

# Library dependencies are worked out from the binary by rpmbuild itself; these are the tools the player calls.
cat > "$STAGE/$NAME.spec" <<SPEC
%global debug_package %{nil}
%global _build_id_links none

Name:       $NAME
Version:    ${TAG#v}
Release:    1%{?dist}
Summary:    Music and video player built by reworking FFmpeg's ffplay
License:    LGPL-2.1-or-later AND GPL-3.0-or-later
URL:        https://github.com/cineart17/ffplay-custom
Requires:   zenity
Requires:   python3
Requires:   python3-gobject
Requires:   fontconfig
Requires:   dejavu-sans-fonts
Recommends: xdg-utils
Requires:   python3-mutagen
Requires:   udisks2
Recommends: dbus-tools
Recommends: glib2
Recommends: util-linux
Suggests:   playerctl

%description
ffplay-custom has browser-style tabs, a tiled queue, picture in picture,
a file picker, playlists and a themeable interface. It is a modified
ffplay.c built with FFmpeg 6.1.1 (source: tag $TAG) and does not touch an
FFmpeg or ffplay that is already installed: it installs as ffplay-custom only.

%install
cp -a "$PKG/." %{buildroot}/

%files
%license /usr/share/licenses/$NAME/LICENSE
%license /usr/share/licenses/$NAME/LICENSE.logo
%doc /usr/share/doc/$NAME
/usr/bin/$NAME
/usr/bin/ffplay-mpris
/usr/bin/ffplay-fetch
/usr/bin/$NAME-allow-mounting
/usr/lib/$NAME
/usr/share/$NAME
/usr/share/applications/$NAME.desktop
/usr/share/icons/hicolor/512x512/apps/$NAME.png
SPEC

rpmbuild -bb --define "_topdir $STAGE/rpm" "$STAGE/$NAME.spec"
mkdir -p "$REPO/dist"
cp "$STAGE"/rpm/RPMS/*/*.rpm "$REPO/dist/"
if [ "$ENGINE_NAME" = docker ]; then chown -R "$HOST_OWNER" "$REPO/dist"; fi
rm -rf "$STAGE"
