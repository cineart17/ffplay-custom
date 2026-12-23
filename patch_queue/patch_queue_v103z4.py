#!/usr/bin/env python3
"""v103z4: glass darkens over bright video. Run from ~/build/ffmpeg-6.1.1."""
import sys
from pathlib import Path

F = Path("fftools/ffplay.c")
s = F.read_text()
MARK = "/* v103z4 */"
if MARK in s:
    sys.exit("Already applied")

def patch(name, old, new):
    global s
    n = s.count(old)
    if n != 1:
        sys.exit(f"FAILED: {name} (found {n} times). Nothing was written.")
    s = s.replace(old, new)
    print("ok:", name)

if "/* v103z3 */" not in s:
    sys.exit("Apply v103z3 first")

SIG = "static void ui_liquid(const SDL_Rect *t, int r, int tr, int tg, int tb, int ta, int shadow)\n{\n"
patch("measure how bright the picture is", SIG, """/* v103z4 */
static int ui_glass_boost(void)         /* extra tint, 0 to 110, when the picture behind the glass is bright */
{
    static Uint32 px[64 * 64];
    static int64_t last = 0;
    static double cur = 0.0, want = 0.0;
    int64_t now = av_gettime_relative();
    int w, h, x, y;

    if (now - last > 250000 && ui_blur_tex[2] && !SDL_QueryTexture(ui_blur_tex[2], NULL, NULL, &w, &h)) {
        SDL_Texture *old = SDL_GetRenderTarget(renderer);
        SDL_Rect a;

        a.w = FFMIN(w, 64);
        a.h = FFMIN(h, 64);
        last = now;
        SDL_SetRenderTarget(renderer, ui_blur_tex[2]);
        {                               /* nine samples spread over the picture */
            double sum = 0.0;
            int n = 0, i, j;

            a.w = FFMIN(w, 8);
            a.h = FFMIN(h, 8);
            for (j = 0; j < 3; j++)
                for (i = 0; i < 3; i++) {
                    a.x = (w - a.w) * (i + 1) / 4;
                    a.y = (h - a.h) * (j + 1) / 4;
                    if (SDL_RenderReadPixels(renderer, &a, SDL_PIXELFORMAT_ARGB8888, px, 64 * 4))
                        continue;
                    for (y = 0; y < a.h; y++)
                        for (x = 0; x < a.w; x++, n++) {
                            Uint32 p = px[y * 64 + x];

                            sum += 0.2126 * (p >> 16 & 255) + 0.7152 * (p >> 8 & 255) + 0.0722 * (p & 255);
                        }
                }
            if (n)
                want = av_clipd((sum / n - 90.0) / 110.0, 0.0, 1.0) * 110.0;
        }
        SDL_SetRenderTarget(renderer, old);
    }
    cur += (want - cur) * 0.12;         /* eased, so a scene cut does not flash */
    return (int)(cur + 0.5);
}

""" + SIG)

patch("darken the tint", "    r = (int)(FFMIN(r, FFMIN(t->w, t->h) / 2) * ui_round_k() + 0.5);       /* v46 */\n",
      "    ta = FFMIN(ta + ui_glass_boost(), 230);                                /* v103z4 */\n"
      "    r = (int)(FFMIN(r, FFMIN(t->w, t->h) / 2) * ui_round_k() + 0.5);       /* v46 */\n")

patch("fix the Auto-hide card height", "s->row == 0 ? UI_DOT_H : 84", "s->row <= 1 ? UI_DOT_H : 84")

F.write_text(s)
print("Done: v103z4")
