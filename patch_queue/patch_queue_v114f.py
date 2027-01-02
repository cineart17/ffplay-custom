#!/usr/bin/env python3
# v114f: "Fetch now" really closes its panel. The button is on the Lyrics card (mode 2), v114e only closed mode 1.
# Needs v114e applied first. Run from ~/build/ffmpeg-6.1.1
import sys

C = "fftools/ffplay.c"
OLD = "if (ui_info_open && ui_info_mode == 1) {        /* still on the Playback panel */"
NEW = "if (ui_info_open && ui_info_mode == 2) {        /* v114f: still on the Lyrics card */"
text = open(C, encoding="utf-8", errors="surrogateescape").read()
changed = 0

def edit(old, new):
    # replace one exact piece; skip it if it is already there
    global text, changed
    if new in text:
        return
    if text.count(old) != 1:
        sys.exit("FAILED (found %d times), nothing was written: %s" % (text.count(old), old))
    text = text.replace(old, new)
    changed += 1

edit(OLD, NEW)
if changed:
    open(C, "w", encoding="utf-8", errors="surrogateescape").write(text)
print("edits applied:", changed)
