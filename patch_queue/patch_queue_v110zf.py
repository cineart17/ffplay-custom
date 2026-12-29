#!/usr/bin/env python3
# v110zf: Preferences is one scrolling page, the categories sit on top. Run in ~/build/ffmpeg-6.1.1
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
if "ui_pr_dock" in s:
    sys.exit("v110zf already applied")
n = 0

def edit(old, new, count=1):
    # replace exactly `count` matches, else stop before anything is written
    global s, n
    if s.count(old) != count:
        sys.exit("FAILED (nothing written): %r found %d times" % (old[:70], s.count(old)))
    s = s.replace(old, new)
    n += 1

# new state: height of the category bar, where each section and the preview start
edit("#define UI_PREF_HEAD ui_pr_head",
     "static int ui_pr_dock;               /* height of the category bar, under the title */\n"
     "static int ui_sec_y[SC_N];           /* where each section starts on the page */\n"
     "static int ui_pv_y;                  /* where the subtitle preview sits on the page */\n"
     "#define UI_TITLE_H (UI_PREF_HEAD - ui_pr_dock)\n"
     "#define UI_PREF_HEAD ui_pr_head")
edit("#define UI_CAT_BIG (UI_PREF_FOOT >= 62)", "#define UI_CAT_BIG (ui_pr_dock >= 62)")

# sizes: the old footer becomes a second band of the header
edit("        ui_pr_head = UI_TH_HEAD;\n", "        ui_pr_head = UI_TH_HEAD;\n        ui_pr_dock = 0;\n")
edit("    ui_pr_mg = ww < 560 ? 14 : 32;\n",
     "    ui_pr_dock = ui_pr_foot;            /* the categories move to the top */\n"
     "    ui_pr_head += ui_pr_dock;\n"
     "    ui_pr_foot = 0;\n"
     "    ui_pr_mg = ww < 560 ? 14 : 32;\n")
edit("d.h = UI_PREF_FOOT - 9;", "d.h = ui_pr_dock - 9;")
edit("d.y = p->y + p->h - UI_PREF_FOOT + 1;", "d.y = p->y + UI_TITLE_H + 1;")
edit("if (UI_PREF_FOOT > 0) {", "if (ui_pr_dock > 0) {")

# title, back button and search box stay in the top band
edit("FFMIN(UI_PS_H, UI_PREF_HEAD - 6)", "FFMIN(UI_PS_H, UI_TITLE_H - 6)")
edit("box->y = p->y + (UI_PREF_HEAD - h) / 2;", "box->y = p->y + (UI_TITLE_H - h) / 2;")
a = s.index("int bs = FFMIN(40, UI_PREF_HEAD - 10), tx")
b = s.index("if (ui_pr_dock > 0) {", a)
s = s[:a] + s[a:b].replace("UI_PREF_HEAD", "UI_TITLE_H") + s[b:]
edit("int bs = FFMIN(40, UI_PREF_HEAD - 10);\n", "int bs = FFMIN(40, UI_TITLE_H - 10);\n")
edit("p.y + (UI_PREF_HEAD - bs) / 2, bs, bs };", "p.y + (UI_TITLE_H - bs) / 2, bs, bs };")
edit("!ui_theme_mode && y < p.y + UI_PREF_HEAD) {", "!ui_theme_mode && cat < 0 && y < p.y + UI_PREF_HEAD) {")
edit('return ui_ps_q[0] ? "Search" : ui_cat_name[ui_prefs_cat];', 'return ui_ps_q[0] ? "Search" : "Preferences";')

# one page: room for every row
edit("it[16]", "it[64]", s.count("it[16]"))
edit("found[16]", "found[64]")
for name in ("it", "found"):
    edit(name + ", 16, &total)", name + ", 64, &total)", s.count(name + ", 16, &total)"))

# tiles and preview no longer depend on the chosen category
edit("!ui_ps_q[0] && ui_prefs_cat == SC_GENERAL;", "!ui_ps_q[0];")
edit("!ui_ps_q[0] && ui_prefs_cat == SC_SUBS &&\n", "!ui_ps_q[0] &&\n")
edit("    y += ui_pv_room(view);                      /* v110ze */\n\n", "")

# build the sections one after another, in category order
a = s.index("static int ui_pg_build(const SDL_Rect *view, UiPgItem *it, int max, int *total)\n{")
b = s.index("\n}\n", a)
f = s[a:b]
i = f.index("    for (i = 0; i < SETTINGS_N && n < max; i++) {")
j = f.index("    *total = y")
loop = f[i:j].replace("s->cat != ui_prefs_cat))", "s->cat != c))")
loop = loop.replace("        if (!ui_theme_mode && !ui_ps_q[0] && ui_pg_head",
    "        if (!ui_theme_mode && !ui_ps_q[0] && first) {\n"
    "            first = 0;\n"
    "            ui_sec_y[c] = y;\n"
    "            if (c == SC_SUBS && ui_pv_room(view)) {   /* the preview scrolls with its section */\n"
    "                ui_pv_y = y;\n"
    "                y += ui_pv_room(view);\n"
    "            }\n"
    "        }\n"
    "        if (!ui_theme_mode && !ui_ps_q[0] && ui_pg_head")
f = (f[:i] + "    for (int c = 0; c < (ui_theme_mode || ui_ps_q[0] ? 1 : SC_N); c++) {\n"
     "    int first = 1;\n"
     "    if (!ui_theme_mode && !ui_ps_q[0] && (c == SC_APPEARANCE || c == SC_COLOURS))\n"
     "        continue;                       /* these live in Theme */\n"
     + loop + "    }\n" + f[j:])
s = s[:a] + f + s[b:]
n += 1

# the preview is drawn at its place on the page, and clipped to the panel
edit("ui_pv_r.y = p.y + UI_PREF_HEAD;", "ui_pv_r.y = view.y + ui_pv_y - (int)(ui_pg_off + 0.5);")
edit("        ui_pv_draw(&ui_pv_r);\n",
     "        if (ui_pv_r.y < p.y + p.h - 3 && ui_pv_r.y + ui_pv_r.h > p.y)\n"
     "            ui_pv_draw(&ui_pv_r);\n"
     "        else\n"
     "            ui_pv_r.w = 0;\n")
edit("    SDL_RenderSetClipRect(renderer, r);\n    ui_st_paint(is, r, ",
     "    SDL_Rect old, cut = *r;\n"
     "    SDL_RenderGetClipRect(renderer, &old);\n"
     "    if (old.w && !SDL_IntersectRect(r, &old, &cut))\n"
     "        cut.w = cut.h = 1;\n"
     "    SDL_RenderSetClipRect(renderer, &cut);\n"
     "    ui_st_paint(is, r, ")
edit("            ui_pv_draw(&ui_pv_r);\n",
     "        {\n            SDL_RenderSetClipRect(renderer, &pane);\n            ui_pv_draw(&ui_pv_r);\n        }\n")

# the highlighted category follows the scroll
edit("    ui_pg_off += ui_rb_get(UI_RB_PAGE);\n",
     "    ui_pg_off += ui_rb_get(UI_RB_PAGE);\n"
     "    if (!ui_theme_mode && ui_pref_sub < 0 && !ui_ps_q[0])\n"
     "        for (c = 0; c < SC_N; c++)\n"
     "            if (c != SC_APPEARANCE && c != SC_COLOURS && ui_cat_rect(&p, c).w &&\n"
     "                (c == SC_GENERAL || ui_sec_y[c] - ui_pg_off <= view.h / 2))\n"
     "                ui_prefs_cat = c;\n")

# a tap on a category scrolls to its section; no sideways page swipes any more
edit("if ((cat != ui_prefs_cat || ui_pref_sub >= 0 || ui_ps_q[0]) && ui_sw_click(&p, cat))\n                return 1;",
     "if (ui_pref_sub >= 0 || ui_ps_q[0])\n                ui_pg_off = 0.0;")
edit("            if (cat != ui_prefs_cat || ui_pref_sub >= 0) {     /* another category: its page starts at the top */\n"
     "                ui_pref_sub = -1;\n                ui_prefs_cat = cat;\n                ui_pg_off = ui_pg_tgt = 0.0;\n",
     "            {                                   /* glide to the section */\n"
     "                ui_pref_sub = -1;\n                ui_prefs_cat = cat;\n"
     "                ui_pg_tgt = cat == SC_GENERAL ? 0 : FFMAX(ui_sec_y[cat] - (UI_PREF_HEAD - UI_PG_INSET) - 8, 0);\n")
edit("for (c = ui_prefs_cat + step; c >= 0 && c < SC_N; c += step)", "for (c = ui_prefs_cat + step; c >= 0 && c < 0; c += step)")

open(P, "w", encoding="utf-8").write(s)
print("v110zf applied: %d edits" % n)
