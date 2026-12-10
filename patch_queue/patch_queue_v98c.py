#!/usr/bin/env python3
# patch_queue_v98c.py  -  ffplay-custom v98c (on top of v98b)
#
#   1. Swipe down with a search open now leaves the List view (v98b only worked in the grid view: the
#      List view's own wheel code took every swipe while a search was open).
#   2. The search results of the List view are centred like the browsing page (they started at the
#      left margin, under the section titles).
#
# Run it in ~/build/ffmpeg-6.1.1:   python3 ../patch_queue_v98c.py
# A second run changes nothing. Any edit that does not match prints FAILED and nothing is written.

import sys

SRC = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
text = open(SRC, encoding="utf-8").read()
failed = 0
applied = 0
skipped = 0


def edit(old, new, tag):
    """Replace old by new (old must be in the file exactly once). Already applied = skipped."""
    global text, failed, applied, skipped
    if old != new and text.count(new) == 1:
        skipped += 1
        return
    if text.count(old) != 1:
        print("FAILED: %s (found %d times)" % (tag, text.count(old)))
        failed += 1
        return
    text = text.replace(old, new)
    applied += 1


edit(r'''    if (!ui_tv_q[0] && ay > 0.0 && from_top && *vt <= 0.5)
        return 0;
''', r'''    if (ay > 0.0 && from_top && *vt <= 0.5)     /* v98c: also with a search open: the swipe goes on to the code that parks the search and leaves the view */
        return 0;
''', "list wheel: leave at the top, with a search too")

edit(r'''        ui_tv_ll(W, sm, s == 2, 0, &L[s]);      /* Music is the third section: covers are square, so the tiles are narrower */''',
     r'''        ui_tv_ll(W, sm, s == 2, 1, &L[s]);      /* Music is the third section: covers are square, so the tiles are narrower (v98c: centred, like the browsing page; 0 = from the left margin) */''',
     "list search: centred")

if failed:
    print("%d edit(s) FAILED: nothing was written" % failed)
    sys.exit(1)
if applied:
    open(SRC, "w", encoding="utf-8").write(text)
print("patch_queue_v98c: %d applied, %d already there" % (applied, skipped))
