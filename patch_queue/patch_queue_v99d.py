#!/usr/bin/env python3
# v99d: the music screen's queue button works again, with its fade. Run from ~/build/ffmpeg-6.1.1
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8", errors="surrogateescape").read()
if "/* v99d" in s:
    sys.exit("Already applied")
if "ui_ms_fade" not in s:
    sys.exit("Apply v99c first")

def patch(old, new, label):
    global s
    n = s.count(old)
    if n != 1:
        sys.exit("FAILED (%s): found %d times, nothing written" % (label, n))
    s = s.replace(old, new)
    print("ok:", label)

patch("\n    ui_draw(is);\n    ui_titlebar_draw(is);\n",
      "\n    ui_draw(is);\n    ui_ms_fade();                               /* v99d: the normal drawing needs it too */\n    ui_titlebar_draw(is);\n",
      "queue button in the normal drawing")
open(P, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("Done: v99d")
