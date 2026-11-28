#!/usr/bin/env python3
# patch_queue_v71.py - on top of v70
#  The tile view is back for a queue of songs only (two rows, swipe up or Tab, the same keys as for videos); tight spacing that is
#  not crammed, and the tile in focus only a little larger, for videos, songs and both; repeat the queue.
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(path, encoding="utf-8").read()
done = 0


def edit(old, new, what):
    global src, done
    if new in src:
        print("already: " + what)
        return
    n = src.count(old)
    if n != 1:
        print("FAILED: %s (found %d times)" % (what, n))
        sys.exit(1)
    src = src.replace(old, new)
    done += 1
    print("ok: " + what)


# ---- tile view for songs only, tight spacing, the one in focus only a little larger ----
edit("#define UI_TV_NO_AUDIO_ONLY 1                   /* 1 = no tile view for a queue that has no video in it */",
     "#define UI_TV_NO_AUDIO_ONLY 0                   /* v71: the tile view is back for a queue of songs only (1 = no tile view for a queue that has no video in it) */",
     "tile view for songs only is back")

edit("        sc = 1.0 - 0.18 * (d < 1.0 ? d * d * (3.0 - 2.0 * d) : 1.0) - 0.03 * FFMIN(FFMAX(d - 1.0, 0.0), 4.0);     /* v67: the others shrink less */",
     "        sc = 1.0 - 0.07 * (d < 1.0 ? d * d * (3.0 - 2.0 * d) : 1.0) - 0.02 * FFMIN(FFMAX(d - 1.0, 0.0), 4.0);     /* v71: the one in focus is only a little larger than the others */",
     "the tile in focus is only slightly larger")

edit("FFMIN(fabs(dc), 1.0) * pitch * 0.12;",
     "FFMIN(fabs(dc), 1.0) * pitch * 0.05;",
     "less room around the tile in focus")

edit("            row.pitch = row.sw * 0.88;                              /* v67: was 1.08: the gap between tiles is about a twelfth of a tile */\n",
     "            row.pitch = ui_tv_has_video() ? row.sw * 1.0 : row.sh * 1.04;     /* v71: tight, but not crammed: about a tenth of a tile between two (songs only: square tiles) */\n",
     "two rows: spacing for videos and for songs")

edit("                row.pitch = sh * (0.8 * av_clipd(am, 1.0, 1.78) + 0.17);\n",
     "                row.pitch = sh * (0.925 * av_clipd(am, 1.0, 1.78) + 0.11);\n",
     "search sections: spacing for the new sizes")

edit("        ui_tv_name(path, name, sizeof(name));\n        if (aud)\n            ui_tv_song(name);                   /* v66: only the title of the song */\n",
     "        ui_tv_name(path, name, sizeof(name));\n        if (aud || (R->sec < 0 && ui_tv_aud(item)))\n            ui_tv_song(name);                   /* v66: only the title of the song (v71: also in a queue of songs only) */\n",
     "songs only: only the title")

# ---- repeat: the queue goes back to the top ----
edit("        next = queue_next();                    /* the next item */\n",
     "        next = queue_next();                    /* the next item */\n"
     "        if (next >= q_count && q_repeat == 1 && q_count > 0 && ui_played_any)\n"
     "            next = 0;                           /* v71: repeat the queue: back to the top, whatever else says the end was reached */\n",
     "repeat the queue: back to the top")

open(path, "w", encoding="utf-8").write(src)
print("v71: %d edits applied to %s" % (done, path) if done else "v71 is already in %s, nothing changed" % path)
