#!/usr/bin/env python3
# v100i: a song in PiP: the main window draws the Stripfilm when it is opened (it was skipped, so the window went black)
import sys

F = "fftools/ffplay.c"
src = open(F, encoding="utf-8").read()
if "v100i" in src:
    sys.exit("Already applied")
if "ui_pip_music_standin" not in src:
    sys.exit("v100h is not in this file: apply patch_queue_v100h.py first")

def patch(name, old, new, count=1):
    global src
    n = src.count(old)
    if n != count:
        sys.exit(f"FAIL {name}: found {n}, wanted {count} (nothing written)")
    src = src.replace(old, new)
    print("ok:", name)

patch("glass frame", "    if (is && ui_pip_music_now(is))\n        ui_flow_n = 0;                          /* v96c: the music tiles are in the PiP window */",
      "    if (is && ui_pip_music_now(is) && !ui_tv_on(is))     /* v100i: unless the Stripfilm / tiles are open: they are drawn here */\n        ui_flow_n = 0;                          /* v96c: the music tiles are in the PiP window */")
patch("video refresh", "        if (ui_pip_music_now(is))\n            ui_flow_n = 0;                      /* v95b: the tiles are in the PiP window */",
      "        if (ui_pip_music_now(is) && !ui_tv_on(is))      /* v100i */\n            ui_flow_n = 0;                      /* v95b: the tiles are in the PiP window */")
patch("picture", "        if (ui_tv_on(is) && ui_sfm_fits(is))\n            ui_pip_music_standin(is);           /* v100h: the Stripfilm has a tile for it, with the note inside */\n        else\n            ui_pip_placeholder(is);",
      "        if (!(ui_tv_on(is) && ui_sfm_fits(is)))     /* v100i: with the Stripfilm open its big tile shows the music screen, as for a song in the window */\n            ui_pip_placeholder(is);")
patch("standin unused", "static void ui_pip_music_standin(VideoState *is)       /* v100h", "static av_unused void ui_pip_music_standin(VideoState *is)       /* v100h")
open(F, "w", encoding="utf-8").write(src)
print("Done: v100i")
