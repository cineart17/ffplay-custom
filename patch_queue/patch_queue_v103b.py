#!/usr/bin/env python3
"""v103b: a colour dot beside each preset name in the Theme panel (needs v103).
Run from ~/build/ffmpeg-6.1.1. Nothing is written unless every edit fits."""
import sys
P = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(P, encoding="utf-8", errors="surrogateescape").read()
if "ui_theme_dot" in src:
    print("already there"); sys.exit(0)
if "ui_theme_chip" not in src:
    sys.exit("FAILED: apply v103 first -- nothing written")
n = 0
def edit(old, new, what):
    global src, n
    c = src.count(old)
    if c != 1:
        sys.exit("FAILED (%d matches): %s -- nothing written" % (c, what))
    src = src.replace(old, new)
    n += 1
    print("ok  ", what)

edit("""static SDL_Rect ui_theme_chip(const SDL_Rect *p, int i)
{""", """#define UI_TH_DOT   5.0f                /* v103b: the preset's dot: radius */
#define UI_TH_DOTX  11                  /* its centre, from the chip's left edge */
#define UI_TH_DOTGAP 8                  /* the name moves right by this */
#define UI_TH_SEG   24

static void ui_theme_dot(float cx, float cy, float rad, int rgb)
{
    SDL_Vertex v[1 + 2 * UI_TH_SEG];
    int idx[9 * UI_TH_SEG], k = 0, s;
    SDL_Color in = { (Uint8)(rgb >> 16), (Uint8)(rgb >> 8), (Uint8)rgb, 255 };
    SDL_Color out = in;

    out.a = 0;                          /* a 1 px fade gives a smooth edge */
    memset(v, 0, sizeof(v));
    v[0].position.x = cx;
    v[0].position.y = cy;
    v[0].color = in;
    for (s = 0; s < UI_TH_SEG; s++) {
        float a = s * 6.2831853f / UI_TH_SEG, co = cosf(a), si = sinf(a);
        int i0 = 1 + s, i1 = 1 + (s + 1) % UI_TH_SEG;
        int o0 = i0 + UI_TH_SEG, o1 = i1 + UI_TH_SEG;

        v[i0].position.x = cx + co * (rad - 0.5f);
        v[i0].position.y = cy + si * (rad - 0.5f);
        v[i0].color = in;
        v[o0].position.x = cx + co * (rad + 0.5f);
        v[o0].position.y = cy + si * (rad + 0.5f);
        v[o0].color = out;
        idx[k++] = 0;  idx[k++] = i0; idx[k++] = i1;
        idx[k++] = i0; idx[k++] = o0; idx[k++] = o1;
        idx[k++] = i0; idx[k++] = o1; idx[k++] = i1;
    }
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_RenderGeometry(renderer, NULL, v, 1 + 2 * UI_TH_SEG, idx, k);
}

static SDL_Rect ui_theme_chip(const SDL_Rect *p, int i)
{""", "dot drawing")

edit("""            ui_label_cs(r.x + r.w / 2, r.y + r.h / 2, ui_themes[i].name, px,""",
     """            ui_theme_dot(r.x + UI_TH_DOTX, r.y + r.h / 2.0f, UI_TH_DOT + (float)pe, ui_themes[i].accent);
            ui_label_cs(r.x + r.w / 2 + UI_TH_DOTGAP, r.y + r.h / 2, ui_themes[i].name, px,""", "dot beside the name")

open(P, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("v103b applied: %d edits" % n)
