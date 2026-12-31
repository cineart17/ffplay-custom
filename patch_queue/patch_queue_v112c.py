#!/usr/bin/env python3
# v112c: the Preferences clip rectangle no longer leaks into later frames.
# Run from ~/build/ffmpeg-6.1.1. Running it a second time changes nothing.
import sys

PATH = "fftools/ffplay.c"
MARK = "/* v112c"                       # every added line carries this tag

src = open(PATH, encoding="utf-8").read()
if MARK in src:
    print("v112c is already applied: nothing changed")
    sys.exit(0)

edits = []                              # (name, old text, new text)

def edit(name, old, new):
    edits.append((name, old, new))

# 1. the leak: switch clipping off again after the subtitle preview
edit("preview clip reset",
"""            SDL_RenderSetClipRect(renderer, &pane);
            ui_pv_draw(&ui_pv_r);
""",
"""            SDL_RenderSetClipRect(renderer, &pane);
            ui_pv_draw(&ui_pv_r);
            SDL_RenderSetClipRect(renderer, NULL);  /* v112c: don't leave the pane clip on */
""")

# 2. safety net: every frame starts unclipped
edit("frame starts unclipped",
"""        return;                     /* minimized or hidden: nothing to draw */

""",
"""        return;                     /* minimized or hidden: nothing to draw */
    SDL_RenderSetClipRect(renderer, NULL);  /* v112c: no leftover clip survives into a new frame */

""")

# check every edit first, so the file is never left half patched
ok = True
for name, old, new in edits:
    n = src.count(old)
    if n != 1:
        print("FAILED:", name, "- expected 1 match, found", n)
        ok = False
if not ok:
    sys.exit(1)

for name, old, new in edits:
    src = src.replace(old, new)
    print("ok:", name)

open(PATH, "w", encoding="utf-8").write(src)
print("v112c applied:", len(edits), "edits")
