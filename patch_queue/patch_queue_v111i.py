#!/usr/bin/env python3
"""v111i: the subtitle preview is drawn with the same frosted glass as the menus, in the opposite look.
Run inside ~/build/ffmpeg-6.1.1. Needs v111h. Writes only if the preview is found."""
import sys
from pathlib import Path

path = Path("fftools/ffplay.c")
src = path.read_text(encoding="utf-8", errors="surrogateescape")
if "v111h" not in src or "v111i" in src:
    sys.exit("This needs v111h applied, and v111i not yet. Nothing written.")

a = src.find("/* v111h: the sample words on the opposite frost")
b = src.find("static void ui_disc_aa(double cx, double cy, double r, int cr, int cg, int cb, int a);", a)
if a < 0 or b < 0 or src.count("static void ui_pv_draw(const SDL_Rect *r)\n{") != 1:
    sys.exit("FAILED: the subtitle preview was not found. Nothing written.")

src = src[:a] + '''/* v111i: the sample words on the menus' own frosted glass, in the look opposite to the one in use */
static void ui_pv_draw(const SDL_Rect *r)
{
    SDL_Rect old, cut;
    VideoState *is = cur_tab->is;
    int ink = ui_ink_dark, look = cfg_light;

    cfg_light = !look;                          /* only while the preview's glass is drawn */
    ui_glass(r, 16);
    cfg_light = look;
    ui_ink_dark = 0;                            /* the sample words keep their own colors */
    ui_st_pv = 1;
    cut = *r;
    SDL_RenderGetClipRect(renderer, &old);
    if (old.w && !SDL_IntersectRect(r, &old, &cut))
        cut.w = cut.h = 1;
    SDL_RenderSetClipRect(renderer, &cut);
    ui_st_paint(is, r, "Sample subtitle text");
    SDL_RenderSetClipRect(renderer, old.w ? &old : NULL);
    ui_st_pv = 0;
    ui_ink_dark = ink;
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
}

''' + src[b:]

path.write_text(src, encoding="utf-8", errors="surrogateescape")
print("v111i applied")
