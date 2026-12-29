#!/usr/bin/env python3
# v110zt: the wheel moves a Preferences slider only when the cursor is on the slider itself
# Run from ~/build/ffmpeg-6.1.1
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
if "v110zt" in s:
    sys.exit("v110zt is already applied, nothing changed")

def edit(old, new):
    global s
    if s.count(old) != 1:
        sys.exit("FAILED (%d matches), nothing written: %s" % (s.count(old), old[:70]))
    s = s.replace(old, new)

# 1. the older row code treated the whole card as the slider: not on the card page any more
edit("} else if (r >= 0 && ui_pref_slider(r) && ev->wheel.timestamp - ui_cc_page_t >= 350) {",
     "} else if (!ui_cc_on() && r >= 0 && ui_pref_slider(r) && ev->wheel.timestamp - ui_cc_page_t >= 350) {      /* v110zt */")
# 2. on a card only the line counts, with a few pixels of slack since it is thin
edit("if (mx < r.x || mx >= r.x + r.w || my < tr.y - 22 || my >= r.y + r.h)    /* on or near the line */",
     "if (mx < tr.x - 7 || mx >= tr.x + tr.w + 7 || my < tr.y - 7 || my >= tr.y + tr.h + 7)    /* on the line */")
open(P, "w", encoding="utf-8").write(s)
print("v110zt applied")
