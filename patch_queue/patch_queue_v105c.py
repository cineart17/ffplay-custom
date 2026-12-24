#!/usr/bin/env python3
"""v105c (needs v105b): the A-B loop jumps back to A itself.  Run inside ~/build/ffmpeg-6.1.1."""
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
OLD = "        stream_seek(is, (int64_t)(ui_ab_a * AV_TIME_BASE), 0, 0);"
NEW = "        ui_precise_next = 1;                    /* v105c: land on A, not on the key frame before it */\n" + OLD

if "/* v105c:" in src:
    sys.exit("Already applied")
if "UI_IC_AB_A" not in src:
    sys.exit("v105c NOT applied: v105b is not there, nothing written")
if src.count(OLD) != 1:
    sys.exit("v105c NOT applied: found %d times, nothing written" % src.count(OLD))
open(PATH, "w", encoding="utf-8").write(src.replace(OLD, NEW))
print("v105c applied")
