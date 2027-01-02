#!/usr/bin/env bash
# make-appimage.sh: pack a finished ffplay-custom build into one AppImage (experimental, x86_64).
#
#   ./scripts/make-appimage.sh [work folder] [version]
#
# Same arguments as make-deb.sh. The AppImage lands in dist/. It bundles SDL2, SDL2_ttf, dav1d and the other
# libraries linuxdeploy considers safe to bundle, and Mutagen (song tags and cover art). It uses the system's
# python3 (with gi), zenity, fontconfig and udisks2.
set -e

VER=6.1.1
REPO=$(cd "$(dirname "$0")/.." && pwd)
WORK=${1:-$HOME/ffplay-custom-build}
BIN="$WORK/ffmpeg-$VER/ffplay"
NAME=ffplay-custom
LD_TAG=1-alpha-20251107-1
LD_SHA=c20cd71e3a4e3b80c3483cef793cda3f4e990aca14014d23c544ca3ce1270b4d

[ "$(uname -m)" = x86_64 ] || { echo "This script only builds x86_64 AppImages."; exit 1; }
[ -x "$BIN" ] || { echo "There is no built player at $BIN. Try: $0 ~/build"; exit 1; }
for f in assets/logo.png tools/ffplay-mpris tools/ffplay-fetch scripts/allow-mounting.sh LICENSE NOTICE.md; do
    [ -f "$REPO/$f" ] || { echo "$f is missing from the repository."; exit 1; }
done

# Missing tools are installed (apt or dnf)
NEED=
for t in curl file sha256sum; do command -v "$t" >/dev/null 2>&1 || NEED="$NEED $t"; done
NEED=${NEED/sha256sum/coreutils}
if [ -n "$NEED" ]; then
    echo "Installing:$NEED"
    if command -v apt-get >/dev/null 2>&1; then sudo apt-get install -y $NEED; else sudo dnf install -y $NEED; fi
fi

# Mutagen goes into the AppImage, taken from this system
find_mutagen() { /usr/bin/python3 -c 'import mutagen, os; print(os.path.dirname(mutagen.__file__))' 2>/dev/null; }
MUTAGEN=$(find_mutagen || true)
if [ -z "$MUTAGEN" ]; then
    echo "Installing: python3-mutagen"
    if command -v apt-get >/dev/null 2>&1; then sudo apt-get install -y python3-mutagen; else sudo dnf install -y python3-mutagen; fi
    MUTAGEN=$(find_mutagen) || { echo "Mutagen could not be found."; exit 1; }
fi

TAG=${2:-$(grep -m1 -oE '^## v[0-9]+[a-z]?' "$REPO/CHANGELOG.md" | sed 's/^## //')}
[ -n "$TAG" ] || { echo "Give the version as the second argument, for example: v112g"; exit 1; }

# linuxdeploy: downloaded once, pinned and checked
CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/ffplay-custom-build"
LD="$CACHE/linuxdeploy-$LD_TAG.AppImage"
mkdir -p "$CACHE" "$REPO/dist"
if [ ! -f "$LD" ]; then
    curl -fL -o "$LD.part" "https://github.com/linuxdeploy/linuxdeploy/releases/download/$LD_TAG/linuxdeploy-x86_64.AppImage"
    mv "$LD.part" "$LD"
fi
echo "$LD_SHA  $LD" | sha256sum -c --quiet || { echo "linuxdeploy does not match its checksum. Delete $LD and retry."; exit 1; }
chmod +x "$LD"

STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
APP="$STAGE/AppDir"
mkdir -p "$APP/usr/bin" "$APP/usr/share/$NAME" "$APP/usr/share/doc/$NAME"

# The helpers sit beside the player, where it looks for them first
cp "$BIN" "$STAGE/$NAME"
install -m 755 "$REPO/tools/ffplay-mpris" "$REPO/tools/ffplay-fetch" "$APP/usr/bin/"
install -m 755 "$REPO/scripts/allow-mounting.sh" "$APP/usr/bin/$NAME-allow-mounting"
install -m 644 "$REPO/assets/logo.png" "$APP/usr/share/$NAME/logo.png"
cp "$REPO/assets/logo.png" "$STAGE/$NAME.png"
install -m 644 "$REPO/LICENSE" "$REPO/NOTICE.md" "$REPO/patches/ffplay-custom.patch" "$APP/usr/share/doc/$NAME/"
install -m 644 "$REPO/assets/LICENSE.logo" "$APP/usr/share/doc/$NAME/"

# Mutagen, its licence, and a note saying it is here
PYLIB="$APP/usr/share/$NAME/python"
mkdir -p "$PYLIB"
cp -r "$MUTAGEN" "$PYLIB/mutagen"
find "$PYLIB" -name __pycache__ -type d -prune -exec rm -rf {} +
for f in /usr/share/doc/python3-mutagen/copyright /usr/share/common-licenses/GPL-2 /usr/share/licenses/python3-mutagen/COPYING; do
    [ -f "$f" ] && cp "$f" "$APP/usr/share/doc/$NAME/mutagen-$(basename "$f")"
done
ls "$APP/usr/share/doc/$NAME"/mutagen-* >/dev/null 2>&1 || { echo "No licence text found for Mutagen."; exit 1; }
printf '\nThis AppImage also includes Mutagen (GPL 2.0 or later), with its source, in usr/share/%s/python.\n' "$NAME" >> "$APP/usr/share/doc/$NAME/NOTICE.md"

cat > "$STAGE/$NAME.desktop" <<'DESK'
[Desktop Entry]
Type=Application
Name=ffplay-custom
Comment=Custom media player based on FFmpeg and SDL2
Exec=ffplay-custom %F
Icon=ffplay-custom
Terminal=false
Categories=AudioVideo;Audio;Video;Player;
MimeType=audio/mpeg;audio/mp4;audio/x-m4a;audio/ogg;audio/opus;audio/flac;audio/wav;video/mp4;video/x-matroska;video/webm;video/quicktime;video/x-msvideo;video/ogg;
DESK

cat > "$STAGE/AppRun" <<'RUN'
#!/bin/sh
HERE=${APPDIR:-$(dirname "$(readlink -f "$0")")}
export PATH="$HERE/usr/bin:$PATH"

case "$1" in
    --allow-mounting) shift; exec "$HERE/usr/bin/ffplay-custom-allow-mounting" "$@" ;;
esac

if [ -n "$HOME" ] && [ ! -f "$HOME/.config/ffplay-custom/logo.png" ]; then
    mkdir -p "$HOME/.config/ffplay-custom" 2>/dev/null && cp "$HERE/usr/share/ffplay-custom/logo.png" "$HOME/.config/ffplay-custom/" 2>/dev/null
fi

# The system's Mutagen is used if there is one; otherwise the bundled copy
if command -v python3 >/dev/null 2>&1 && ! python3 -c 'import mutagen' >/dev/null 2>&1; then
    export PYTHONPATH="${PYTHONPATH:+$PYTHONPATH:}$HERE/usr/share/ffplay-custom/python"
fi

command -v python3 >/dev/null 2>&1 || echo "ffplay-custom: python3 not found; media keys and online details are off." >&2
command -v zenity >/dev/null 2>&1 || echo "ffplay-custom: zenity not found; the fallback file dialog is off." >&2

exec "$HERE/usr/bin/ffplay-custom" "$@"
RUN
chmod 755 "$STAGE/AppRun"

OUT="$REPO/dist/${NAME}-${TAG#v}-x86_64.AppImage"
cd "$STAGE"
# EXTRACT_AND_RUN: no FUSE needed to run linuxdeploy. NO_STRIP: its old strip fails on newer libraries.
export APPIMAGE_EXTRACT_AND_RUN=1 NO_STRIP=1     # no FUSE needed here; linuxdeploy's old strip fails on newer libraries
"$LD" --appdir "$APP" --executable "$STAGE/$NAME" --desktop-file "$STAGE/$NAME.desktop" \
    --icon-file "$STAGE/$NAME.png" --custom-apprun "$STAGE/AppRun"

# The licence notice of every bundled library (Debian-based build systems)
if command -v dpkg-query >/dev/null 2>&1; then
    for lib in "$APP"/usr/lib/*.so*; do
        pkg=$(dpkg-query -S "*/$(basename "$lib")" 2>/dev/null | head -n1 | cut -d: -f1)
        if [ -n "$pkg" ] && [ -f "/usr/share/doc/$pkg/copyright" ]; then
            install -D -m 644 "/usr/share/doc/$pkg/copyright" "$APP/usr/share/doc/$pkg/copyright"
        else
            echo "No licence notice found for $(basename "$lib"): check it before publishing."
        fi
    done
fi

LDAI_OUTPUT="$OUT" OUTPUT="$OUT" "$LD" --appdir "$APP" --custom-apprun "$STAGE/AppRun" --output appimage

echo
echo "Built: $OUT"
(cd "$REPO/dist" && sha256sum "$(basename "$OUT")")
echo "Try it:  $OUT ~/Music"
