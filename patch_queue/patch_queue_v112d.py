#!/usr/bin/env python3
# v112d: drives in the file picker, ffplay-fetch lookup, install scripts
# Run from ~/build/ffmpeg-6.1.1 (the repo is taken from ~/projects/ffplay-custom, or FFPLAY_REPO)
import os
import sys

PATH = "fftools/ffplay.c"
REPO = os.environ.get("FFPLAY_REPO", os.path.expanduser("~/projects/ffplay-custom"))
INSTALL = os.path.join(REPO, "scripts/install.sh")
DEPS = os.path.join(REPO, "scripts/install-deps.sh")
ALLOW = os.path.join(REPO, "scripts/allow-mounting.sh")

for p in (PATH, INSTALL, DEPS):
    if not os.path.isfile(p):
        sys.exit("FAILED: not found: " + p)

files = {p: open(p, encoding="utf-8").read() for p in (PATH, INSTALL, DEPS)}
if "/* v112d" in files[PATH]:
    print("v112d is already applied: nothing changed")
    sys.exit(0)

edits = []                              # (file, name, old text, new text)


def patch(path, name, old, new):
    edits.append((path, name, old, new))


patch(PATH, "longer device names",
"""    char dev[48], label[64], size[16], mnt[PATH_MAX];
""",
"""    char dev[64], label[64], size[16], mnt[PATH_MAX];    /* v112d: room for /dev/mapper/luks-... */
""")

patch(PATH, "device name check",
"""    if (n < 6 || n > 47 || strncmp(s, "/dev/", 5))
""",
"""    if (n < 6 || n > 63 || strncmp(s, "/dev/", 5))      /* v112d */
""")

patch(PATH, "hide the Ventoy boot partition",
"""                continue;                       /* the EFI system partition and the Windows recovery partition */
""",
"""                continue;                       /* the EFI system partition and the Windows recovery partition */
            if (!strcmp(label, "VTOYEFI"))
                continue;                       /* v112d: the boot partition of a Ventoy drive */
""")

patch(PATH, "room for the first error",
"""line[512], msg[240] = "", mp[PATH_MAX] = "";
""",
"""line[512], msg[240] = "", mp[PATH_MAX] = "";
    char first[240] = "";                   /* v112d: what udisksctl said */
""")

patch(PATH, "keep the udisksctl error",
"""        pclose(f);
        mp[0] = 0;
        snprintf(cmd, sizeof(cmd), "lsblk -no MOUNTPOINT '%s' 2>/dev/null", dev);
""",
"""        pclose(f);
        if (!tries)
            snprintf(first, sizeof(first), "%s", msg);      /* v112d: gio's answer must not hide it */
        mp[0] = 0;
        snprintf(cmd, sizeof(cmd), "lsblk -no MOUNTPOINT '%s' 2>/dev/null", dev);
""")

patch(PATH, "show the right error",
"""    } else {
        const char *m = strstr(msg, "Error ");
        const char *c = m ? strchr(m, ':') : NULL;

        snprintf(ui_pk_mnt_msg, sizeof(ui_pk_mnt_msg), "%.230s", c && c[1] ? c + 2 : msg[0] ? msg : un ? "it is in use" : "it could not be mounted");
    }
""",
"""    } else {
        /* v112d: udisksctl's error, unless udisksctl itself is missing */
        const char *e = first[0] && !strstr(first, "not found") ? first : msg;
        const char *m = strstr(e, "Error ");
        const char *c = m ? strchr(m, ':') : NULL;

        av_log(NULL, AV_LOG_WARNING, "ffplay-custom: %s %s failed: udisksctl: %s | last: %s\\n", un ? "unmounting" : "mounting", dev, first, msg);
        if (!un && strstr(e, "NotAuthorized"))
            snprintf(ui_pk_mnt_msg, sizeof(ui_pk_mnt_msg), "not permitted. Run scripts/allow-mounting.sh once");
        else
            snprintf(ui_pk_mnt_msg, sizeof(ui_pk_mnt_msg), "%.230s", c && c[1] ? c + 2 : e[0] ? e : un ? "it is in use" : "it could not be mounted");
    }
""")

patch(PATH, "find ffplay-fetch beside the player",
"""static int ui_fx_have(void)
{
    static int have = -1;
    const char *p = getenv("PATH");
    char f[PATH_MAX];

    if (have >= 0)
        return have;
    for (have = 0; p && *p && !have; p += *p == ':') {
        int n = (int)strcspn(p, ":");

        snprintf(f, sizeof(f), "%.*s/ffplay-fetch", n, p);
        have = !access(f, X_OK);
        p += n;
    }
    return have;
}
""",
"""static char ui_fx_path[PATH_MAX];          /* v112d: where ffplay-fetch was found */

static int ui_fx_have(void)
{
    static int have = -1;
    const char *p = getenv("PATH");
    char self[PATH_MAX], *slash;
    ssize_t len;

    if (have >= 0)
        return have;
    have = 0;
    /* v112d: first beside the player itself, which works even when PATH lacks that folder */
    len = readlink("/proc/self/exe", self, sizeof(self) - 1);
    if (len > 0) {
        self[len] = 0;
        if ((slash = strrchr(self, '/'))) {
            *slash = 0;
            snprintf(ui_fx_path, sizeof(ui_fx_path), "%.4000s/ffplay-fetch", self);
            have = !access(ui_fx_path, X_OK);
        }
    }
    for (; p && *p && !have; p += *p == ':') {
        int n = (int)strcspn(p, ":");

        snprintf(ui_fx_path, sizeof(ui_fx_path), "%.*s/ffplay-fetch", n, p);
        have = !access(ui_fx_path, X_OK);
        p += n;
    }
    return have;
}
""")

patch(PATH, "run it for lyrics",
"""        execlp("ffplay-fetch", "ffplay-fetch", "lyrics", ui_fx_song, (char *)NULL);
""",
"""        execl(ui_fx_path, "ffplay-fetch", "lyrics", ui_fx_song, (char *)NULL);     /* v112d */
""")

patch(PATH, "run it for details",
"""        execvp("ffplay-fetch", (char *const *)argv);
""",
"""        execv(ui_fx_path, (char *const *)argv);             /* v112d */
""")

patch(INSTALL, "install.sh installs what is needed",
"""mkdir -p "$HOME/.local/bin" \"""",
"""# What the player needs while it runs (lyrics, details, artwork, drives): only missing packages are installed
if command -v apt-get >/dev/null 2>&1; then
    "$REPO/scripts/install-deps.sh" --run
else
    echo "Not an apt system: see REQUIREMENTS.md for the packages to install."
fi

mkdir -p "$HOME/.local/bin" \"""")

patch(DEPS, "install-deps.sh skips installed packages",
"""echo "Installing: $PKGS"
sudo apt-get update
sudo apt-get install -y $PKGS
""",
"""# Keep only the packages that are not installed yet
MISSING=""
for p in $PKGS; do
    if ! dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q "install ok installed"; then
        MISSING="$MISSING $p"
    fi
done

if [ -n "$MISSING" ]; then
    echo "Installing:$MISSING"
    sudo apt-get update
    sudo apt-get install -y $MISSING
else
    echo "All needed packages are already installed."
fi
""")

ALLOW_TEXT = r"""#!/usr/bin/env bash
# Lets your user mount drives without a password, for systems where the player's file picker answers "not permitted"
# (Lord OS, for one: its session is not seen as an active desktop session).
#
#   ./scripts/allow-mounting.sh            add the rule (asks for your password once)
#   ./scripts/allow-mounting.sh --remove   take it away again
#
# The rule covers mounting only, for your user only. That includes internal partitions.
set -e

RULE=/etc/polkit-1/rules.d/50-ffplay-custom-mount.rules
ME=$(id -un)

if [ "$ME" = "root" ]; then
    echo "Run this as your normal user, without sudo."
    exit 1
fi

if [ "$1" = "--remove" ]; then
    sudo rm -f "$RULE"
    echo "Removed $RULE"
    exit 0
fi

sudo mkdir -p /etc/polkit-1/rules.d
sudo tee "$RULE" >/dev/null <<EOF
// Added by ffplay-custom (scripts/allow-mounting.sh)
polkit.addRule(function(action, subject) {
    if ((action.id == "org.freedesktop.udisks2.filesystem-mount" ||
         action.id == "org.freedesktop.udisks2.filesystem-mount-system" ||
         action.id == "org.freedesktop.udisks2.filesystem-mount-other-seat") &&
        subject.user == "$ME") {
        return polkit.Result.YES;
    }
});
EOF
sudo chmod 644 "$RULE"
echo "Added $RULE for $ME. Try mounting from the player again."
"""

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
open(ALLOW, "w", encoding="utf-8").write(ALLOW_TEXT)
os.chmod(ALLOW, 0o755)
print("ok: added scripts/allow-mounting.sh")
print("Done: v112d,", len(edits), "edits")
