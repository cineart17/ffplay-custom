#!/usr/bin/env python3
# v110za: Light frost gets a thinner veil, richer colour and a fine grain. Run inside ~/build/ffmpeg-6.1.1, on top of v110z.
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
if "ui_grain" in src:
    print("v110za is already applied, nothing changed")
    sys.exit(0)
done = 0

def edit(old, new):
    """Replace old with new; stop without saving if old is not there exactly once."""
    global src, done
    if src.count(old) != 1:
        print("FAILED: expected 1, found %d: %r" % (src.count(old), old[:70]))
        sys.exit(1)
    src = src.replace(old, new)
    done += 1

# a thinner, slightly darker veil
edit("""            tr = FFMAX(196 - b, 90);""", """            tr = FFMAX(180 - b, 90);            /* v110za */""")
edit("""            ta = FFMIN(115 + b / 2, 180);""", """            ta = FFMIN(80 + b / 2, 170);""")

# the grain: a small tile of faint light and dark dots, repeated over the panel
edit("static void ui_liquid(const SDL_Rect *t, int r, int tr, int tg, int tb, int ta, int shadow)\n{",
"""#define UI_GRAIN 128                            /* v110za: size of the grain tile */

static void ui_grain(const SDL_Rect *t, int r)
{
    static SDL_Texture *tex = NULL;
    SDL_Rect part[3];
    int i, x, y;

    if (!tex) {                                 /* made once */
        static Uint32 px[UI_GRAIN * UI_GRAIN];
        Uint32 seed = 12345;

        for (i = 0; i < UI_GRAIN * UI_GRAIN; i++) {
            seed = seed * 1103515245u + 12345u;                     /* simple random numbers */
            px[i] = ((seed >> 16) % 15) << 24;                      /* alpha 0 to 14 */
            if (seed & 0x40000000u)
                px[i] |= 0xffffff;                                  /* a light dot, else a dark one */
        }
        tex = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STATIC, UI_GRAIN, UI_GRAIN);
        if (!tex)
            return;
        SDL_UpdateTexture(tex, NULL, px, UI_GRAIN * 4);
        SDL_SetTextureBlendMode(tex, SDL_BLENDMODE_BLEND);
    }
    /* three rectangles that stay inside the rounded corners */
    part[0] = (SDL_Rect){ t->x + r, t->y, t->w - 2 * r, r };
    part[1] = (SDL_Rect){ t->x, t->y + r, t->w, t->h - 2 * r };
    part[2] = (SDL_Rect){ t->x + r, t->y + t->h - r, t->w - 2 * r, r };
    for (i = 0; i < 3; i++)
        for (y = part[i].y; y < part[i].y + part[i].h; y += UI_GRAIN)
            for (x = part[i].x; x < part[i].x + part[i].w; x += UI_GRAIN) {
                SDL_Rect d = { x, y, FFMIN(UI_GRAIN, part[i].x + part[i].w - x), FFMIN(UI_GRAIN, part[i].y + part[i].h - y) };
                SDL_Rect s = { 0, 0, d.w, d.h };

                SDL_RenderCopy(renderer, tex, &s, &d);
            }
}

static void ui_liquid(const SDL_Rect *t, int r, int tr, int tg, int tb, int ta, int shadow)
{""")

# richer colour: add some of the blurred picture onto itself (less when it is already bright)
edit("""    SDL_SetTextureBlendMode(bt, SDL_BLENDMODE_NONE);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_RenderGeometry(renderer, NULL, vh, nv + 1, idx, ni);   /* the haze */""",
"""    if (cfg_light && shadow && !ui_lg_rim) {    /* v110za */
        double lift = 0.35 * av_clipd(1.0 - ui_glass_boost() / 115.0, 0.0, 1.0);

        for (j = 0; j <= nv; j++)
            vt[j].color.a = (Uint8)(vt[j].color.a * lift);
        SDL_SetTextureBlendMode(bt, SDL_BLENDMODE_ADD);
        SDL_RenderGeometry(renderer, bt, vt, nv + 1, idx, ni);
    }
    SDL_SetTextureBlendMode(bt, SDL_BLENDMODE_NONE);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_RenderGeometry(renderer, NULL, vh, nv + 1, idx, ni);   /* the haze */
    if (shadow && !ui_lg_rim && ui_lg_fade >= 1.0)
        ui_grain(t, r);                         /* v110za: on both looks' panels, not while fading */""")

open(PATH, "w", encoding="utf-8").write(src)
print("v110za applied:", done, "edits")
