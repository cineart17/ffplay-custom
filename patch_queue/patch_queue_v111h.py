#!/usr/bin/env python3
"""v111h: corners fixed at full roundness (the slider is gone); the subtitle preview sits on the opposite frost.
Run inside ~/build/ffmpeg-6.1.1. Needs v111g. Writes only if every edit matches exactly once."""
import sys
from pathlib import Path

path = Path("fftools/ffplay.c")
src = path.read_text(encoding="utf-8", errors="surrogateescape")
if "UI_SQ_N" not in src or "v111h" in src:
    sys.exit("This needs v111g applied, and v111h not yet. Nothing written.")

def edit(old, new):
    global src
    if src.count(old) != 1:
        sys.exit(f"FAILED: expected once, found {src.count(old)}: {old[:70]!r}. Nothing written.")
    src = src.replace(old, new)

# ----- corners: always fully round, whatever an old settings file says -----
edit('''    return UI_ROUND_MIN + (1.0 - UI_ROUND_MIN) * av_clipd(cfg_round, 0, 100) / 100.0;''',
     '''    return 1.0;                                 /* v111h: always fully round */''')
edit('''#define UI_ROUND_MIN 0.3                        /* v111f: the slider's lowest point keeps this share of the full curve */
''', '')
# no label and no category: the row leaves the Theme page and the search
edit('''      "How round the corners are (0 = slightly rounded, 100 = fully rounded)",
      "Roundness of corners", SC_APPEARANCE, 10 },''',
     '''      "v111h: not used any more (always fully round); still read so an old settings file loads" },''')

# ----- the subtitle preview: a frost opposite to the one in use, no picture from the video -----
a = src.find("/* A piece of the video that is playing (or a plain dark card), with the sample words as they would look */")
b = src.find("static void ui_disc_aa(double cx, double cy, double r, int cr, int cg, int cb, int a);", a)
if a < 0 or b < 0 or src.count("static void ui_pv_draw(const SDL_Rect *r)\n{") != 1:
    sys.exit("FAILED: the subtitle preview was not found. Nothing written.")
src = src[:a] + '''/* v111h: the sample words on the opposite frost: a light one under Dark glass, a dark one under Light glass */
static void ui_pv_draw(const SDL_Rect *r)
{
    SDL_Rect old, cut;
    VideoState *is = cur_tab->is;
    int ink = ui_ink_dark;

    ui_ink_dark = 0;                            /* the colors are drawn as they are */
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    if (cfg_light)
        SDL_SetRenderDrawColor(renderer, 30, 33, 40, 255);
    else
        SDL_SetRenderDrawColor(renderer, 218, 222, 229, 255);
    ui_rr_fill(r, 14);
    ui_grain(r, 14);                            /* the fine grain of frosted glass */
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
print("v111h applied")
