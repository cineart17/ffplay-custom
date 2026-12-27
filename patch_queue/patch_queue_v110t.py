#!/usr/bin/env python3
"""v110t: ReCap artist page: the library glides sideways and bounces at its ends.
Run from ~/build/ffmpeg-6.1.1, on top of v110s"""
import sys

PATH = "fftools/ffplay.c"
MARK = "UI_RB_AL0"
src = open(PATH, encoding="utf-8").read()
if MARK in src:
    sys.exit("Already applied")


def patch(name, old, new):
    global src
    found = src.count(old)
    if found != 1:
        sys.exit("FAILED: %s (found %d times). Nothing was written." % (name, found))
    src = src.replace(old, new)
    print("ok:", name)


patch("two rubber bands for the grids",
"""UI_RB_TV, UI_RB_RC, UI_RB_N };""",
"""UI_RB_TV, UI_RB_RC, UI_RB_AL0, UI_RB_AL1, UI_RB_N };""")

patch("shown position",
"""static int ui_al_drag = -1, ui_al_grab;         /* the bar being dragged, and where its thumb is held */
""",
"""static int ui_al_drag = -1, ui_al_grab;         /* the bar being dragged, and where its thumb is held */
static double ui_al_pos[2];                     /* v110t: where each grid is drawn; it glides to ui_al_side */
""")

patch("new artist starts at the left",
"""        ui_al_side[0] = ui_al_side[1] = 0;
""",
"""        ui_al_side[0] = ui_al_side[1] = 0, ui_al_pos[0] = ui_al_pos[1] = 0.0;
""")

patch("thumb follows what is drawn",
"""(int)((double)(w - tw) * ui_al_side[c] / ui_al_smax[c]), y, tw, h };""",
"""(int)((double)(w - tw) * av_clipd(ui_al_pos[c], 0.0, ui_al_smax[c]) / ui_al_smax[c]),
                                   y, tw, h };""")

patch("dragging is one to one",
"""                                0, ui_al_smax[c]);
}
""",
"""                                0, ui_al_smax[c]);
    ui_al_pos[c] = ui_al_side[c];               /* v110t: under the hand: no glide */
}
""")

patch("glide",
"""    ui_al_side[c] = av_clip(ui_al_side[c], 0, ui_al_smax[c]);
    if (!ui_al_nm[c]) {
""",
"""    ui_al_side[c] = av_clip(ui_al_side[c], 0, ui_al_smax[c]);
    ui_al_pos[c] += (ui_al_side[c] - ui_al_pos[c]) * (1.0 - exp(-18.0 * ui_rc_dt));     /* v110t */
    if (fabs(ui_al_side[c] - ui_al_pos[c]) < 0.5)
        ui_al_pos[c] = ui_al_side[c];
    off = (int)lround(ui_al_pos[c] + ui_rb_get(UI_RB_AL0 + c));
    if (!ui_al_nm[c]) {
""")

patch("offset variable",
"""    int rowh = size + UI_RC_TILETXT + UI_RC_GAP, barh = UI_RS(16), rows, vis, cols, byrow;
""",
"""    int rowh = size + UI_RC_TILETXT + UI_RC_GAP, barh = UI_RS(16), rows, vis, cols, byrow, off;
""")

patch("tiles use it",
"""        int tx = x + col * step - ui_al_side[c], ty = y + row * rowh;""",
"""        int tx = x + col * step - off, ty = y + row * rowh;""")

patch("swipes",
"""        for (i = 0; side && i < 2; i++)                 /* v110o */
            if (SDL_PointInRect(&pt, &ui_al_row[i]))
                ui_al_side[i] = av_clip(ui_al_side[i] + side * 48, 0, ui_al_smax[i]);
""",
"""        for (i = 0; i < 2; i++)                         /* v110t: fine steps, with a bounce at the ends */
            if (SDL_PointInRect(&pt, &ui_al_row[i])) {
                double fx = e->wheel.preciseX, fy = e->wheel.preciseY;

                if (SDL_GetModState() & KMOD_SHIFT)
                    fx = -fy, fy = 0.0;
                if (fabs(fx) > fabs(fy)) {
                    ui_al_side[i] = (int)lround(ui_rb_scroll(UI_RB_AL0 + i, ui_al_side[i], fx * 60.0, ui_al_smax[i]));
                    down = 0;
                }
            }
""")

open(PATH, "w", encoding="utf-8").write(src)
print("Done: v110t")
