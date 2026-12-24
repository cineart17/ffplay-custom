#!/usr/bin/env python3
"""v103z7: Theme panel without presets, Backdrops on one row. Run from ~/build/ffmpeg-6.1.1."""
import sys
from pathlib import Path

F = Path("fftools/ffplay.c")
s = F.read_text()
MARK = "/* v103z7 */"
if MARK in s:
    sys.exit("Already applied")

def patch(name, old, new):
    global s
    n = s.count(old)
    if n != 1:
        sys.exit(f"FAILED: {name} (found {n} times). Nothing was written.")
    s = s.replace(old, new)
    print("ok:", name)

if "/* v103z6 */" not in s:
    sys.exit("Apply v103z6 first")

def drop(name, start, end):             # remove from start up to (not including) end
    a = s.index(start)
    patch(name, s[a:s.index(end, a)], "")

drop("preset list and helpers", "#define UI_TH_N     4\n", "#define UI_TH_DOT ")
drop("preset chip place", "static SDL_Rect ui_theme_chip(", "static const char *const ui_bd_name")

a = s.index("        for (i = 0; i < UI_TH_N; i++) {\n            SDL_Rect r = ui_theme_chip(&p, i);")
patch("preset chips drawing", s[a:s.index("        {                                       /* the Backdrops row */", a)], "")

a = s.index("            for (t = 0; t < UI_TH_N; t++) {\n                SDL_Rect r = ui_theme_chip(&p, t);")
patch("preset clicks", s[a:s.index("            {\n                SDL_Rect s = ui_theme_strip(&p);", a)], "")

patch("shorter header", '#define UI_TH_HEAD  150                 /* title, themes, "Backdrops" and its choices */',
      '#define UI_TH_HEAD  92                  /* title, then "Backdrops" with its choices: v103z7 */\n#define UI_TH_LBL   92                  /* room for the word "Backdrops" */')
patch("choices beside the label",
      "{ p->x + UI_TH_MG + UI_TH_ARW, p->y + 108, p->w - 2 * (UI_TH_MG + UI_TH_ARW), 32 };",
      "{ p->x + UI_TH_MG + UI_TH_LBL + UI_TH_ARW, p->y + 48,\n                   p->w - 2 * (UI_TH_MG + UI_TH_ARW) - UI_TH_LBL, 32 };")
patch("label on the same row", 'ui_label(p.x + UI_TH_MG, p.y + 94, "Backdrops"', 'ui_label(p.x + UI_TH_MG, p.y + 64, "Backdrops"')

F.write_text(s)
print("Done: v103z7")
