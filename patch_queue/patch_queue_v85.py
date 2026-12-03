#!/usr/bin/env python3
"""patch_queue_v85.py -- ffplay-custom v85, on top of v84.

The tray of Preferences > Control bar shows the elements as their icons, as the bar above it does (skip buttons keep their
seconds). The name of the chip under the mouse is written above the bar.

Usage:  python3 patch_queue_v85.py [path/to/ffplay.c]   (default: ~/build/ffmpeg-6.1.1/fftools/ffplay.c)
Every edit must match exactly once, or nothing is written. A second run changes nothing.
"""
import os
import sys

path = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/build/ffmpeg-6.1.1/fftools/ffplay.c")
src = open(path, encoding="utf-8").read()
MARK = "v85: the tray shows icons"
if MARK in src:
    print("v85: already applied, nothing changed")
    sys.exit(0)

edits = []


def edit(name, old, new):
    edits.append((name, old, new))


edit("tray: chip widths",
     r'''        ui_be_label(&G->te[i], lab, sizeof(lab));
        tw = ui_text_width(lab, 14) + 20;
''',
     r'''        tw = ui_be_chip_w(&G->te[i], 0) + 12;     /* v85: the tray shows icons, a little roomier than on the bar */
''')

edit("tray: draw icons",
     r'''        ui_be_label(&G.te[i], lab, sizeof(lab));
        ui_be_chip(&G.tc[i], lab, 2, !ui_be_drag && ui_pf_in(&G.tc[i], ui_prefs_mx, ui_prefs_my), 255);
''',
     r'''        ui_be_face_chip(&G.tc[i], &G.te[i], 2, !ui_be_drag && ui_pf_in(&G.tc[i], ui_prefs_mx, ui_prefs_my), 255);
''')

edit("tray: name under the mouse",
     r'''                    head = el[i].type == UB_SKIP ? "Skip button" : lab;
                }
''',
     r'''                    head = el[i].type == UB_SKIP ? "Skip button" : lab;
                }
            for (i = 0; i < G.nt; i++)
                if (ui_pf_in(&G.tc[i], ui_prefs_mx, ui_prefs_my)) {
                    ui_be_label(&G.te[i], lab, sizeof(lab));
                    if (G.te[i].type == UB_SKIP)
                        head = G.te[i].arg < 0 ? "Skip back button" : "Skip forward button";
                    else
                        head = lab;
                }
''')

edit("tray: no text buffer needed",
     r'''seek_w = 0, tw, row = 0, tight, gap = 4, pad = 6, minseek;
    char lab[24];
''',
     r'''seek_w = 0, tw, row = 0, tight, gap = 4, pad = 6, minseek;      /* v85: the tray shows icons */
''')

for name, old, new in edits:
    n = src.count(old)
    if n != 1:
        print("FAILED: %s: expected 1 match, found %d" % (name, n))
        sys.exit(1)
    src = src.replace(old, new)
    print("ok: " + name)

open(path, "w", encoding="utf-8").write(src)
print("v85: %d edits applied" % len(edits))
