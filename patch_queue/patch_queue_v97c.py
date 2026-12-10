#!/usr/bin/env python3
# v97c: "Quit player" wording; the queue-end line goes back under its own row (v97b put it under Scroll action).
# Run from ~/build/ffmpeg-6.1.1
import sys

P = "fftools/ffplay.c"
src = open(P, encoding="utf-8").read()
fail = 0

def edit(name, old, new, count=1):
    global src, fail
    if src.count(old) == count:
        src = src.replace(old, new)
        print("ok            ", name)
    elif old not in src and src.count(new) == count:
        print("already there ", name)
    else:
        print("FAILED        ", name, "(found %d, wanted %d)" % (src.count(old), count))
        fail += 1

edit("preferences: Quit player",
     'snprintf(store[2], 32, "Quit when all done");', 'snprintf(store[2], 32, "Quit player");')

edit("playback panel: Quit player",
     '"Keep tab open", "Close tab", "Quit when all done" };', '"Keep tab open", "Close tab", "Quit player" };')

edit("tab: comment on end_over",
     "2 = Close tab, 3 = Quit when all done */", "2 = Close tab, 3 = Quit player */")

edit("preferences: line under the right row",
     "i != 6 ? ui_pref_hint[i] :         /* v97b:", "i != 5 ? ui_pref_hint[i] :         /* v97c:")

if fail:
    sys.exit("%d edit(s) failed, nothing written" % fail)
open(P, "w", encoding="utf-8").write(src)
print("v97c applied")
