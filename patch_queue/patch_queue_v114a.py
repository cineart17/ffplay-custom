#!/usr/bin/env python3
# v114a: let go of the mouse before asking the window manager for its window menu.
# Run from ~/build/ffmpeg-6.1.1
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
changed = 0
failed = 0

def edit(name, old, new):
    # replace one exact piece of the source; skip it if it is already there
    global src, changed, failed
    if new in src:
        print("already done:", name)
    elif src.count(old) == 1:
        src = src.replace(old, new)
        changed += 1
        print("ok:", name)
    else:
        failed += 1
        print("FAILED:", name, "(found %d times)" % src.count(old))

edit("declare XUngrabPointer",
"""    union { UiXClientMsg m; long pad[24]; } ev;
    int gx, gy;
""",
"""    union { UiXClientMsg m; long pad[24]; } ev;
    int gx, gy;
    static int (*x_ungrab)(void *, unsigned long);      /* v114a: XUngrabPointer */
""")

edit("release the mouse before the menu request",
"""    ev.m.l[2] = gy;
    x_send(""",
"""    ev.m.l[2] = gy;
    /* v114a: the press that brought us here still holds the mouse, and the menu needs it to be
       clicked, closed by a click outside or by Esc. So let go first, as GTK apps do. */
    if (!x_ungrab)
        *(void **)&x_ungrab = dlsym(xlib, "XUngrabPointer");
    if (x_ungrab)
        x_ungrab(info.info.x11.display, 0);             /* 0 = CurrentTime */
    x_send(""")

# write only if every edit worked
if failed:
    print("FAILED: nothing was written")
    sys.exit(1)
if changed:
    open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("edits applied:", changed)
