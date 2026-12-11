#!/usr/bin/env python3
"""v100n: one direction for every slider. A two finger swipe UP (or the wheel turned the way a swipe up turns it) always makes
the value bigger, a swipe DOWN always makes it smaller. Preferences sliders, the colour hue strip, Crossfade, Sleep timer, Speed
and Subtitle size already did that; this brings the rest into line: the seek bar, the volume of the Playback panel, the subtitle
and lyrics delay, the speaker of the music screen and the volume of a PiP window.
Usage: python3 ~/build/patch_queue_v100n.py [path to ffplay.c]   (default ~/build/ffmpeg-6.1.1/fftools/ffplay.c)"""
import os, sys

path = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/build/ffmpeg-6.1.1/fftools/ffplay.c")
src = open(path, encoding="utf-8").read()

EDITS = [
    # 1. the seek bar (and Scroll action = seek): swipe up = forward
    ("        ui_seek_relative(is, steps * ui_seek_len(is));        /* the same step as the arrow keys */",
     "        ui_seek_relative(is, -steps * ui_seek_len(is));       /* the same step as the arrow keys. v100n: a swipe up (steps < 0) seeks forward, like it raises a volume */"),
    # 2. Playback panel: subtitle / lyrics delay
    ("            ui_pb_delay_add(rows[i].type, y > 0 ? 0.1 : -0.1);      /* v100d */",
     "            ui_pb_delay_add(rows[i].type, y > 0 ? -0.1 : 0.1);      /* v100d. v100n: a swipe up = more, like every slider */"),
    # 3. Playback panel: volume on the transport row (a video, and no video)
    ("            update_volume(is, y > 0 ? 1 : -1, 0);\n        else if (rows[i].type == UI_PB_TRANSPORT)\n            ui_pb_vol_set(NULL, ui_pb_vol_get(NULL) + (y > 0 ? 1 : -1) * cfg_vol_step);",
     "            update_volume(is, y > 0 ? -1 : 1, 0);               /* v100n: a swipe up = louder */\n        else if (rows[i].type == UI_PB_TRANSPORT)\n            ui_pb_vol_set(NULL, ui_pb_vol_get(NULL) + (y > 0 ? -1 : 1) * cfg_vol_step);"),
    # 4. music screen: the wheel over the speaker or its line
    ("    update_volume(is, dy > 0 ? 1 : -1, 0);\n    is->force_refresh = 1;\n    return 1;\n}",
     "    update_volume(is, dy > 0 ? -1 : 1, 0);                  /* v100n: a swipe up = louder, as on the volume bar */\n    is->force_refresh = 1;\n    return 1;\n}"),
    # 5. PiP window: the wheel is the volume
    ("                update_volume(is, ay > 0.0 ? 1 : -1, SDL_VOLUME_STEP);",
     "                update_volume(is, ay > 0.0 ? -1 : 1, SDL_VOLUME_STEP);      /* v100n: a swipe up = louder, as in the main window */"),
]

for i, (old, new) in enumerate(EDITS, 1):
    n = src.count(old)
    if n != 1:
        sys.exit("edit %d: expected 1 match, found %d - nothing written" % (i, n))
    src = src.replace(old, new)

open(path, "w", encoding="utf-8").write(src)
print("v100n applied: %d edits" % len(EDITS))
