#!/usr/bin/env python3
# v112e: update and release scripts make sure the fetch tools' packages are there. No change to ffplay.c.
# Needs v112d. The repo is taken from ~/projects/ffplay-custom, or FFPLAY_REPO.
import os
import shutil
import subprocess
import sys

REPO = os.environ.get("FFPLAY_REPO", os.path.expanduser("~/projects/ffplay-custom"))
BUILD = os.path.join(REPO, "scripts/build.sh")
DEPS = os.path.join(REPO, "scripts/install-deps.sh")
DEB = os.path.join(REPO, "scripts/make-deb.sh")
RPM = os.path.join(REPO, "scripts/make-rpm.sh")

for p in (BUILD, DEPS, DEB, RPM):
    if not os.path.isfile(p):
        sys.exit("FAILED: not found: " + p)
files = {p: open(p, encoding="utf-8").read() for p in (BUILD, DEPS, DEB, RPM)}
if 'grep -q "install ok installed"' not in files[DEPS]:
    sys.exit("FAILED: apply v112d first")

edits = []                              # (file, name, old text, new text)


def patch(path, name, old, new):
    edits.append((path, name, old, new))


patch(BUILD, "build.sh installs missing tools first",
"""mkdir -p "$WORK"
cd "$WORK"
""",
"""# v112e: install whatever is missing for building and running (apt systems only)
if command -v apt-get >/dev/null 2>&1; then
    "$REPO/scripts/install-deps.sh"
fi

mkdir -p "$WORK"
cd "$WORK"
""")

patch(DEPS, "certificates for the online searches",
"""RUN_PKGS="zenity """,
"""RUN_PKGS="ca-certificates zenity """)

patch(DEB, "deb: fetch and mounting packages are required",
"""fontconfig, fonts-dejavu-core"
""",
"""fontconfig, fonts-dejavu-core, python3-mutagen, ca-certificates, udisks2"
""")

patch(DEB, "deb: shorter recommends",
"""Recommends: python3-mutagen, udisks2, libglib2.0-bin,""",
"""Recommends: libglib2.0-bin,""")

patch(RPM, "rpm: fetch and mounting packages are required",
"""Recommends: python3-mutagen
Recommends: udisks2
""",
"""Requires:   python3-mutagen
Requires:   udisks2
""")

if all(new in files[path] for path, name, old, new in edits):
    print("v112e is already applied: nothing changed")
else:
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
    print("Done: v112e,", len(edits), "edits")

# Every update from now on also checks this computer for missing tools
if shutil.which("apt-get"):
    if subprocess.run(["bash", DEPS, "--run"]).returncode:
        sys.exit("The scripts are updated, but installing the packages failed")
