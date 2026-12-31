#!/usr/bin/env python3
# v112f: allow-mounting ships with the player, install-deps.sh handles Fedora (dnf)
# Needs v112e. Run from ~/build/ffmpeg-6.1.1 (the repo is ~/projects/ffplay-custom, or FFPLAY_REPO).
import os
import shutil
import subprocess
import sys

PATH = "fftools/ffplay.c"
REPO = os.environ.get("FFPLAY_REPO", os.path.expanduser("~/projects/ffplay-custom"))
INSTALL, DEPS, BUILD, DEB, RPM = (os.path.join(REPO, "scripts", n) for n in
    ("install.sh", "install-deps.sh", "build.sh", "make-deb.sh", "make-rpm.sh"))
ALL = (PATH, INSTALL, DEPS, BUILD, DEB, RPM)

for p in ALL:
    if not os.path.isfile(p):
        sys.exit("FAILED: not found: " + p)
files = {p: open(p, encoding="utf-8").read() for p in ALL}


def check_deps():                       # every update also checks this computer for missing tools
    if shutil.which("apt-get") or shutil.which("dnf"):
        if subprocess.run(["bash", DEPS, "--run"]).returncode:
            sys.exit("The files are updated, but installing the packages failed")


if "Run ffplay-custom-allow-mounting once" in files[PATH]:
    print("v112f is already applied: nothing changed")
    check_deps()
    sys.exit(0)
if "python3-mutagen, ca-certificates" not in files[DEB]:
    sys.exit("FAILED: apply v112e first")

edits = []                              # (file, name, old text, new text)


def patch(path, name, old, new):
    edits.append((path, name, old, new))


patch(PATH, "message names the installed command",
      "not permitted. Run scripts/allow-mounting.sh once",
      "not permitted. Run ffplay-custom-allow-mounting once")

patch(INSTALL, "install.sh installs the command",
"""echo "Installed the player and the media-controls helper""",
"""install -m 755 "$REPO/scripts/allow-mounting.sh" "$HOME/.local/bin/ffplay-custom-allow-mounting"
echo "Installed the player and the media-controls helper""")

patch(INSTALL, "install.sh checks packages on Fedora too",
"""if command -v apt-get >/dev/null 2>&1; then""",
"""if command -v apt-get >/dev/null 2>&1 || command -v dnf >/dev/null 2>&1; then""")

patch(INSTALL, "install.sh message",
"""Not an apt system: see""", """Not an apt or dnf system: see""")

patch(BUILD, "build.sh checks packages on Fedora too",
"""if command -v apt-get >/dev/null 2>&1; then""",
"""if [ -z "$SKIP_DEPS" ] && { command -v apt-get >/dev/null 2>&1 || command -v dnf >/dev/null 2>&1; }; then""")

patch(DEPS, "Fedora package names",
"""if ! command -v apt-get >/dev/null 2>&1; then
    echo "This script is for apt-based systems (Ubuntu, elementary OS, Debian)."
""",
"""# v112f: Fedora names for the same things
if command -v apt-get >/dev/null 2>&1; then
    PM=apt
elif command -v dnf >/dev/null 2>&1; then
    PM=dnf
    RUN_PKGS="ca-certificates zenity fontconfig dejavu-sans-fonts SDL2 SDL2_ttf libdav1d python3 python3-gobject python3-mutagen udisks2 glib2 xdg-utils dbus-tools"
    BUILD_PKGS="gcc make nasm pkgconf-pkg-config SDL2-devel SDL2_ttf-devel libdav1d-devel libX11-devel zlib-devel bzip2-devel xz-devel curl xz tar patch diffutils findutils git unzip"
else
    PM=
fi

if [ -z "$PM" ]; then
    echo "This script is for apt and dnf systems (Ubuntu, elementary OS, Debian, Fedora)."
""")

patch(DEPS, "check and install with apt or dnf",
"""    if ! dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q "install ok installed"; then
        MISSING="$MISSING $p"
    fi
""",
"""    if [ "$PM" = apt ]; then
        dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q "install ok installed" || MISSING="$MISSING $p"
    else
        rpm -q --whatprovides "$p" >/dev/null 2>&1 || MISSING="$MISSING $p"
    fi
""")

patch(DEPS, "no sudo when already root",
"""    sudo apt-get update
    sudo apt-get install -y $MISSING
""",
"""    SUDO=sudo
    [ "$(id -u)" = 0 ] && SUDO=
    if [ "$PM" = apt ]; then
        $SUDO apt-get update
        $SUDO apt-get install -y $MISSING
    else
        $SUDO dnf install -y $MISSING
    fi
""")

patch(DEB, "deb ships allow-mounting",
"""install -m 644 "$REPO/assets/logo.png" "$PKG/usr/share/$NAME/logo.png"
""",
"""install -m 755 "$REPO/scripts/allow-mounting.sh" "$PKG/usr/bin/$NAME-allow-mounting"
install -m 644 "$REPO/assets/logo.png" "$PKG/usr/share/$NAME/logo.png"
""")

patch(RPM, "rpm ships allow-mounting",
"""install -m 644 "$REPO/assets/logo.png" "$PKG/usr/share/$NAME/logo.png"
""",
"""install -m 755 "$REPO/scripts/allow-mounting.sh" "$PKG/usr/bin/$NAME-allow-mounting"
install -m 644 "$REPO/assets/logo.png" "$PKG/usr/share/$NAME/logo.png"
""")

patch(RPM, "rpm file list",
"""/usr/bin/ffplay-fetch
""",
"""/usr/bin/ffplay-fetch
/usr/bin/$NAME-allow-mounting
""")

patch(RPM, "rpm build keeps to its own package list",
'''"$REPO/scripts/build.sh" "$WORK"''',
'''SKIP_DEPS=1 "$REPO/scripts/build.sh" "$WORK"''')

# check every edit first, so no file is left half patched
ok = True
for path, name, old, new in edits:
    n = files[path].count(old)
    if n != 1:
        print("FAILED:", name, "- expected 1 match, found", n)
        ok = False
if not ok:
    sys.exit(1)
for path, name, old, new in edits:
    files[path] = files[path].replace(old, new)
    print("ok:", name)
for path, text in files.items():
    open(path, "w", encoding="utf-8").write(text)
print("Done: v112f,", len(edits), "edits")
check_deps()
