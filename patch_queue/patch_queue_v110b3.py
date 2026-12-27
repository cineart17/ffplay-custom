#!/usr/bin/env python3
"""v110b3: a tab grid title sits just under its picture. Run in ~/build/ffmpeg-6.1.1 (needs v110b2)."""
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(path, encoding="utf-8").read()
if "v110b3" in src:
    sys.exit("v110b3 is already applied; nothing changed.")
if "ui_tg_corner_at" not in src:
    sys.exit("This needs v110b2 first; nothing changed.")
done, bad = 0, []

def edit(old, new, count=1):
    global src, done
    n = src.count(old)
    if n != count:
        bad.append("expected %d, found %d: %s" % (count, n, old.strip()[:80]))
        return
    src = src.replace(old, new)
    done += 1

edit("ui_tg_text(cx, tile->y + tile->h - UI_TG_LABEL / 2, name,",
     "ui_tg_text(cx, pic.y + pic.h + UI_TG_LABEL / 2, name,     /* v110b3: under the picture */\n                  ")

if bad:
    sys.exit("Nothing changed. Failed edits:\n  " + "\n  ".join(bad))
open(path, "w", encoding="utf-8").write(src)
print("v110b3 applied: %d edits" % done)
