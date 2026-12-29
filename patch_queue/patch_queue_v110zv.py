#!/usr/bin/env python3
# v110zv: the Elementary music icon for songs with no cover everywhere in ReCap, not only on artist pages
# Run from ~/build/ffmpeg-6.1.1 (after v110zu)
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
if "v110zv" in s:
    sys.exit("v110zv is already applied, nothing changed")
if "v110zu" not in s:
    sys.exit("apply v110zu first, nothing changed")

def edit(old, new):
    global s
    if s.count(old) != 1:
        sys.exit("FAILED (%d matches), nothing written: %s" % (s.count(old), old[:70]))
    s = s.replace(old, new)

edit("} else if (!s->video && ui_rc_art_open >= 0) {      /* v110zu: an artist page */",
     "} else if (!s->video) {                             /* v110zv: every ReCap tile of a song */")

open(P, "w", encoding="utf-8").write(s)
print("v110zv applied")
