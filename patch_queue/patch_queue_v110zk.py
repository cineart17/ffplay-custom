#!/usr/bin/env python3
# v110zk: a title above each Preferences section. Run in ~/build/ffmpeg-6.1.1
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
if "v110zk" in s:
    sys.exit("v110zk already applied")
n = 0

def edit(old, new):
    global s, n
    if s.count(old) != 1:
        sys.exit("FAILED (nothing written): %r found %d times" % (old[:70], s.count(old)))
    s = s.replace(old, new)
    n += 1

# leave room for the titles
edit("ui_sec_y[c] = y;\n", "ui_sec_y[c] = y;\n            if (c != SC_GENERAL)\n                y += 40;                /* v110zk: the section title */\n")
edit("y += 8 + UI_PG_PAIR_H + UI_PG_TILE_GAP;", "y += 40 + 8 + UI_PG_PAIR_H + UI_PG_TILE_GAP;")
edit("    r.w = (wide - UI_PG_TILE_GAP) / 2;\n", "    r.y += 40;\n    r.w = (wide - UI_PG_TILE_GAP) / 2;\n")

# draw them
a = "    if (ui_pg_tiles_on()) {                     /* v103z11"
edit(a, """    if (!ui_theme_mode && ui_pref_sub < 0 && !ui_ps_q[0])
        for (c = 0; c < SC_N; c++) {            /* v110zk: section titles */
            int ty = view.y + (c == SC_GENERAL ? UI_PREF_HEAD - UI_PG_INSET : ui_sec_y[c]) + 22 - (int)(ui_pg_off + 0.5);

            if (c != SC_APPEARANCE && c != SC_COLOURS && ui_cat_rect(&p, c).w)
                ui_label(view.x + ui_pr_mg - UI_CARD_OUT + 4, ty, ui_cat_name[c], 20, 245, 245, 245, 255);
        }
""" + a)

open(P, "w", encoding="utf-8").write(s)
print("v110zk applied: %d edits" % n)
