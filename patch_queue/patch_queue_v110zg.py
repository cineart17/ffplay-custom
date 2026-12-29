#!/usr/bin/env python3
# v110zg: one frosted header for Preferences, wider panel. Run in ~/build/ffmpeg-6.1.1
import sys, re
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
if "v110zg" in s:
    sys.exit("v110zg already applied")
n = 0

def edit(old, new):
    # replace exactly one match, else stop before anything is written
    global s, n
    if s.count(old) != 1:
        sys.exit("FAILED (nothing written): %r found %d times" % (old[:70], s.count(old)))
    s = s.replace(old, new)
    n += 1

def cut(start, end, new):
    # replace from `start` up to (not including) `end`
    global s, n
    a = s.index(start)
    b = s.index(end, a)
    s = s[:a] + new + s[b:]
    n += 1

# one band only: the title height is the whole header
edit("#define UI_TITLE_H (UI_PREF_HEAD - ui_pr_dock)", "#define UI_TITLE_H UI_PREF_HEAD       /* v110zg: one header */")
edit("    ui_pr_head += ui_pr_dock;\n", "")

# wider panel
edit("p.w = FFMIN(FFMAX((int)(ui_prefs_w + 0.5), 860), ww - 16);", "p.w = FFMIN(FFMAX((int)(ui_prefs_w + 0.5), 1040), ww - 16);")

# the categories sit inside the header, just left of the search button
cut("    d.w = ui_cat_total(ui_cat_names(p));\n", "    return d;\n",
    "    d.w = ui_cat_total(ui_cat_names(p));\n"
    "    d.h = FFMIN(ui_pr_dock - 9, UI_PREF_HEAD - 16);\n"
    "    d.x = p->x + p->w - ui_pr_mg - 56 - d.w;\n"
    "    d.y = p->y + (UI_PREF_HEAD - d.h) / 2;\n")
edit("return ui_cat_total(1) <= p->w - 28;", "return ui_cat_total(1) <= p->w - 320;  /* leave room for title and search */")

# every floating piece of Preferences is frosted, not liquid glass
edit("    ui_float_glass(t, ui_pr_fb, 255, 0);\n}",
     "    {                                           /* v110zg: the same frost as the panels */\n"
     "        int ink = ui_ink_dark;\n"
     "        int rad = FFMIN(t->h / 2, 22);\n\n"
     "        ui_lg_src = ui_pr_fb;                   /* blur of the rows behind */\n"
     "        ui_liquid(t, rad, 0, 0, 0, 0, 1);\n"
     "        ui_lg_src = NULL;\n"
     "        ui_rr_line(t, (int)(rad * ui_round_k() + 0.5), 60);\n"
     "        ui_ink_dark = ink;\n"
     "    }\n}")

# one bar for back, title, categories and search
cut("            ui_pr_glass(&back);\n", "            if (ui_pf_in(&back,",
    "            {\n"
    "                SDL_Rect bar = { p.x + 8, p.y + 8, p.w - 16, UI_PREF_HEAD - 14 };\n\n"
    "                ui_pr_glass(&bar);\n"
    "            }\n")
cut("            room = p.x + p.w - ui_pr_mg - 52 - tx;\n", "        }\n        if (!ui_theme_mode) {                   /* v103z14",
    "            room = ui_cat_dock(&p).x - 12 - tx;         /* the title ends where the categories start */\n"
    "            (void)under;\n"
    "            (void)line;\n"
    "            while (tpx > 14 && ui_text_width(tt, tpx) > room)\n"
    "                tpx--;\n"
    "            if (ui_text_width(tt, tpx) <= room)         /* hidden in a narrow window */\n"
    "                ui_label(tx, p.y + UI_PREF_HEAD / 2, tt, tpx, 245, 245, 245, 255);\n")

# clear the two warnings from v110zf
edit("    SDL_Rect old, cut = *r;\n", "    cut = *r;\n")
a = s.index("static void ui_pv_draw(const SDL_Rect *r)\n{\n")
a = s.index("{\n", a) + 2
s = s[:a] + "    SDL_Rect old, cut;\n" + s[a:]
edit("static int ui_sw_click(const SDL_Rect *p, int cat)\n{", "static av_unused int ui_sw_click(const SDL_Rect *p, int cat)\n{")

open(P, "w", encoding="utf-8").write(s)
print("v110zg applied: %d edits" % n)
