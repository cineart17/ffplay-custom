#!/usr/bin/env python3
"""v103z5: clear the compiler warnings. Run from ~/build/ffmpeg-6.1.1."""
import sys
from pathlib import Path

F = Path("fftools/ffplay.c")
s = F.read_text()
MARK = "/* v103z5 */"
if MARK in s:
    sys.exit("Already applied")

def patch(name, old, new):
    global s
    n = s.count(old)
    if n != 1:
        sys.exit(f"FAILED: {name} (found {n} times). Nothing was written.")
    s = s.replace(old, new)
    print("ok:", name)

if "/* v103z4 */" not in s:
    sys.exit("Apply v103z4 first")

def cut(start, end):                    # one function's text, so that edits stay inside it
    a = s.index(start)
    return a, s.index(end, a)

patch("panel rect: declare it first",
      "static SDL_Rect ui_prefs_rect(int ww, int wh)\n{\n",
      "static SDL_Rect ui_prefs_rect(int ww, int wh)\n{\n    SDL_Rect p;                                 /* v103z5 */\n    int avail;\n\n")
patch("panel rect: drop the late declaration",
      "    SDL_Rect p;\n    int avail = wh - 16;\n", "    avail = wh - 16;\n")
patch("preferences: declare body first",
      "static void ui_prefs_draw(void)\n{\n    SDL_Rect p, view;\n",
      "static void ui_prefs_draw(void)\n{\n    SDL_Rect p, view, body;\n")
patch("preferences: set body later", "    SDL_Rect body = view;\n", "    body = view;\n")
patch("music screen: unused x", "sy, i, x, cw = 0, ch = 0;", "sy, i, cw = 0, ch = 0;")
patch("music screen: unused bx", "int px = av_clip(H / 18, 18, 44), bx, lybot;", "int px = av_clip(H / 18, 18, 44), lybot;")
patch("music screen: drop the unused assignment", "    bx = card.x + card.w / 2 - (4 * gap + 38) / 2;\n", "")
a, b = cut("static void ui_flow_draw(VideoState *is)\n{", "\n}\n")
patch("cover flow: unused wv", s[a:b], s[a:b].replace("    float wv[UI_WAVE_N];\n", "", 1))
a, b = cut("static void ui_ms_volbar(", "\n}\n")
patch("volume number: roomier buffer", s[a:b], s[a:b].replace("char s[8];", "char s[16];", 1))

patch("music screen: unused gap", "by, gap, sy, i, cw = 0", "by, sy, i, cw = 0")
patch("music screen: drop its assignment", "    gap = av_clip((side - 36) / 4, 28, 92);\n", "")
F.write_text(s)
print("Done: v103z5")
