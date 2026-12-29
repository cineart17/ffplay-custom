#!/usr/bin/env python3
# v110zb: Light has no grey veil: the blurred picture itself is brightened. Run inside ~/build/ffmpeg-6.1.1, on top of v110za.
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
if "v110zb" in src:
    print("v110zb is already applied, nothing changed")
    sys.exit(0)
done = 0

def edit(old, new):
    """Replace old with new; stop without saving if old is not there exactly once."""
    global src, done
    if src.count(old) != 1:
        print("FAILED: expected 1, found %d: %r" % (src.count(old), old[:70]))
        sys.exit(1)
    src = src.replace(old, new)
    done += 1

# no veil over a dark picture; a dark shade only comes in when the picture is bright, so white text still reads
edit("""            tr = FFMAX(180 - b, 90);            /* v110za */
            tg = tr + 4;
            tb = tr + 10;
            ta = FFMIN(80 + b / 2, 170);""",
"""            tr = tg = 20;                       /* v110zb */
            tb = 24;
            ta = FFMIN(b, 150);""")

# brighten the picture more, now that nothing greyish sits on it
edit("double lift = 0.35 * av_clipd(", "double lift = 0.80 * av_clipd(")

# a fainter grain, so it does not read as a haze
edit("((seed >> 16) % 15) << 24;                      /* alpha 0 to 14 */",
     "((seed >> 16) % 9) << 24;                       /* alpha 0 to 8 */")

open(PATH, "w", encoding="utf-8").write(src)
print("v110zb applied:", done, "edits")
