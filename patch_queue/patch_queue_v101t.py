#!/usr/bin/env python3
# v101t: the artwork gets the same corner radius as the frame (card) that holds it and the music controls.
# Run from ~/build/ffmpeg-6.1.1, on top of v101s.
import sys

P = "fftools/ffplay.c"
s = open(P, encoding="utf-8", errors="surrogateescape").read()

if "v101t: the same radius as the frame" in s:
    sys.exit("Already applied")


def sub(old, new, label):
    """Replace one exact piece of text (must occur exactly once)."""
    global s
    if s.count(old) != 1:
        sys.exit("FAILED (%s): anchor found %d times (is v101s applied?), nothing written" % (label, s.count(old)))
    s = s.replace(old, new)
    print("ok:", label)


# the card itself is drawn with ui_rr_fill(&card, pad + 4): the artwork now uses that same number
sub("        int rad = side / 44;                            /* v101s: only slightly rounded */\n",
    "        int rad = pad + 4;                              /* v101t: the same radius as the frame (card) around it */\n",
    "artwork radius on the music screen")

# the other view draws the artwork alone (no card): same formula, from the artwork's own size
sub("    rad = FFMIN(box.w, box.h) / 44;                     /* v101s: the same slight rounding */\n",
    "    rad = av_clip(FFMIN(box.w, box.h) / 16, 10, 28) + 4;   /* v101t: the same radius as the frame, worked out the same way */\n",
    "artwork radius in the other view")

open(P, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("v101t applied")
