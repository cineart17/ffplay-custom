#!/usr/bin/env python3
# patch_queue_v90_1.py - ffplay-custom v90.1: clears the one compiler warning (mixed declarations and code in ui_tabs_draw).
# Nothing changes in what the player does. Run from ~/build/ffmpeg-6.1.1:   python3 ~/build/patch_queue_v90_1.py
import os
import sys

PATH = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
if not os.path.exists(PATH):
    print("FAILED: %s not found (run this from ~/build/ffmpeg-6.1.1)" % PATH)
    sys.exit(1)

src = open(PATH, encoding="utf-8").read()
applied = already = failed = 0


def patch(desc, old, new):
    global src, applied, already, failed
    if new in src:
        print("already: " + desc)
        already += 1
        return
    n = src.count(old)
    if n != 1:
        print("FAILED: %s (found %d times, expected 1)" % (desc, n))
        failed += 1
        return
    src = src.replace(old, new)
    print("ok: " + desc)
    applied += 1


patch("ui_tabs_draw: declare pref, cross, lx with the others",
"""        int tx = L.x0 + i * L.tw - L.scroll, active = i == cur, over = kind && kind != 3 && ti == i;
""",
"""        int tx = L.x0 + i * L.tw - L.scroll, active = i == cur, over = kind && kind != 3 && ti == i, pref, cross, lx;
""")

patch("ui_tabs_draw: assign them where they were declared",
"""        int pref = ui_tab_order[i] == ui_ptab_slot, cross = !pref && ui_tab_media_n() > 1, lx = tx + 10;
""",
"""        pref = ui_tab_order[i] == ui_ptab_slot;
        cross = !pref && ui_tab_media_n() > 1;
        lx = tx + 10;
""")

if failed:
    print("FAILED: %d edit(s) did not match, nothing was written" % failed)
    sys.exit(1)
if applied:
    open(PATH, "w", encoding="utf-8").write(src)
    print("Done: %d edit(s) applied, %d already there" % (applied, already))
else:
    print("Already applied: %d edit(s) were there" % already)
