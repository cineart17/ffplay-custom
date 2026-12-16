#!/usr/bin/env python3
"""v101m: music screen refinement. Run from ~/build/ffmpeg-6.1.1 (on top of v101l)."""
import sys

PATH = "fftools/ffplay.c"
MARK = "v101m: the music screen volume"
src = open(PATH, encoding="utf-8").read()

if MARK in src:
    print("Already applied")
    sys.exit(0)


def patch(label, old, new):
    global src
    n = src.count(old)
    if n != 1:
        sys.exit("FAILED: %s (found %d times). Nothing was written." % (label, n))
    src = src.replace(old, new)
    print("ok:", label)


patch("thick volume bar with the level inside",
"""static int ui_ms_in(const SDL_Rect *r, int x, int y)
{""",
"""static int ui_ms_vw = 88;                            /* v101m: length of the volume bar */

/* v101m: the music screen volume: a bar as tall as the speaker, the level inside at the right. The part of the
   number that lies on the fill turns dark (or light, on a dark fill). full = the length it is unfolding to. */
static void ui_ms_volbar(int x, int cy, int len, int full, int h, double frac)
{
    SDL_Rect t = { x, cy - h / 2, len, h }, old, a, b, part;
    int r, g, bl, dark, px = FFMAX(h * 13 / 20, 11), tx;
    int clipped = SDL_RenderIsClipEnabled(renderer);
    int fw = (int)(len * av_clipd(frac, 0.0, 1.0) + 0.5), al = 255 * len / FFMAX(full, 1);
    char s[8];

    ui_col_pick(cfg_volc, &r, &g, &bl);
    dark = r * 299 + g * 587 + bl * 114 > 110000;
    snprintf(s, sizeof(s), "%d", (int)(av_clipd(frac, 0.0, 1.0) * 100 + 0.5));
    tx = x + len - 8 - ui_text_width(s, px);
    SDL_RenderGetClipRect(renderer, &old);
    a = (SDL_Rect){ x, cy - h, fw, h * 2 };                  /* over the fill */
    b = (SDL_Rect){ x + fw, cy - h, len - fw, h * 2 };       /* over the empty track */

    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 45);
    ui_pill(&t);
    if (fw > 0 && (!clipped || SDL_IntersectRect(&a, &old, &part))) {
        SDL_RenderSetClipRect(renderer, clipped ? &part : &a);
        SDL_SetRenderDrawColor(renderer, r, g, bl, 235);
        ui_pill(&t);
        if (len >= 34)
            ui_label(tx, cy, s, px, dark ? 20 : 255, dark ? 20 : 255, dark ? 20 : 255, al);
        SDL_RenderSetClipRect(renderer, clipped ? &old : NULL);
    }
    if (len >= 34 && len > fw && (!clipped || SDL_IntersectRect(&b, &old, &part))) {
        SDL_RenderSetClipRect(renderer, clipped ? &part : &b);
        ui_label(tx, cy, s, px, 255, 255, 255, al);
        SDL_RenderSetClipRect(renderer, clipped ? &old : NULL);
    }
}

static int ui_ms_in(const SDL_Rect *r, int x, int y)
{""")

patch("time under the pointer without the pill",
"""    char s[32];
    SDL_Rect p;

    if (dur <= 0.0 || r->w <= 0 || hx < r->x""",
"""    char s[32];
    int tw;

    if (dur <= 0.0 || r->w <= 0 || hx < r->x""")

patch("time under the pointer: text only",
"""    p.w = ui_text_width(s, 13) + 16;
    p.h = 22;
    p.x = av_clip(hx - p.w / 2, r->x, r->x + FFMAX(r->w - p.w, 0));
    p.y = r->y - p.h - 6;
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 205);
    ui_rr_fill(&p, p.h / 2);
    ui_label_c(p.x + p.w / 2, p.y + p.h / 2, s, 13, 255, 255, 255, 255);
""",
"""    tw = ui_text_width(s, 13);
    ui_label(av_clip(hx - tw / 2, r->x, r->x + FFMAX(r->w - tw, 0)),
             r->h <= 24 ? r->y - 4 : r->y - 10, s, 13, 255, 255, 255, 255);
""")

patch("waveform: no playing point bump",
"""            double near = (i - frac * n) / 7.0, dance = 0.5 + 0.5 * sin(tm * 9.0 + i * 0.9) * sin(tm * 5.3 - i * 0.37);
            v = av_clipd(v * (0.68 + lv * 0.45 * dance) + lv * (0.10 * dance + 0.35 * exp(-near * near)), 0.0, 1.0);""",
"""            double dance = 0.5 + 0.5 * sin(tm * 9.0 + i * 0.9) * sin(tm * 5.3 - i * 0.37);
            v = av_clipd(v * (0.68 + lv * 0.45 * dance) + lv * 0.10 * dance, 0.0, 1.0);""")

patch("waveform: one plain color",
"""        if ((i + 0.5) / n <= frac)
            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, alpha);
        else
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 80 * alpha / 255);
        if (round)""",
"""        (void)frac;                             /* v101m: no position on the waveform */
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 215 * alpha / 255);
        if (round)""")

patch("soft see-through panel instead of the dark frame",
"""        SDL_Rect sh = { card.x + 4, card.y + 8, card.w, card.h }, old, cut;
        SDL_Rect line = { cx, sy - 2, side, 4 }, fill;
        int clipped = SDL_RenderIsClipEnabled(renderer), sr, sg, sb;""",
"""        SDL_Rect old, cut;
        SDL_Rect line = { cx, sy - 3, side, 6 };
        int clipped = SDL_RenderIsClipEnabled(renderer), sr, sg, sb, s;""")

patch("panel drawing",
"""        SDL_SetRenderDrawColor(renderer, 0, 0, 0, 70);
        ui_rr_fill(&sh, pad + 4);
        SDL_SetRenderDrawColor(renderer, 34, 32, 30, 255);
        ui_rr_fill(&card, pad + 4);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 12);
        ui_rr_fill(&card, pad + 4);
""",
"""        for (s = 7; s >= 1; s--) {              /* v101m: a soft shadow, then a light shade of the backdrop itself */
            SDL_Rect e = { card.x - s * 2, card.y - s * 2 + 6, card.w + s * 4, card.h + s * 4 };

            SDL_SetRenderDrawColor(renderer, 0, 0, 0, 5);
            ui_rr_fill(&e, pad + 4 + s * 2);
        }
        SDL_SetRenderDrawColor(renderer, 0, 0, 0, 22);
        ui_rr_fill(&card, pad + 4);
""")

patch("seek line: fill-in bar, no knob",
"""        fill = line;
        fill.w = (int)(line.w * frac + 0.5);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 60);
        SDL_RenderFillRect(renderer, &line);
        SDL_SetRenderDrawColor(renderer, sr, sg, sb, 255);
        SDL_RenderFillRect(renderer, &fill);
        ui_fan(line.x + fill.w, sy, 6 * k, 0, 6.28318531, 20, 255, 255, 255, 255);
""",
"""        ui_bar_c(&line, frac, sr, sg, sb);      /* v101m: the same as the video seek bar */
""")

patch("volume bar placement",
"""    ui_ms_vl = (SDL_Rect){ spk + 17 * k, by - 14, (int)(72 * ui_ms_u), 28 };    /* short: a 56 px line */
    if (ui_ms_vl.w > 16)
        ui_vol_line(ui_ms_vl.x + 8, by, ui_ms_vl.w - 16, vol / (double)SDL_MIX_MAXVOLUME, 255);
""",
"""    {
        int vh = (int)(20 * k + 0.5), vx = spk + (int)(17 * k);      /* 20 * k: the height of the speaker */

        ui_ms_vw = av_clip(card.x + card.w - 4 - vx - 16, 56, (int)(88 * k));    /* stays on the panel */
        ui_ms_vl = (SDL_Rect){ vx, by - vh / 2 - 4, (int)((ui_ms_vw + 16) * ui_ms_u), vh + 8 };
        if (ui_ms_vl.w > 16)
            ui_ms_volbar(ui_ms_vl.x + 8, by, ui_ms_vl.w - 16, ui_ms_vw, vh, vol / (double)SDL_MIX_MAXVOLUME);
    }
""")

patch("volume drag follows the new length",
"""(x - ui_ms_vl.x - 8) * SDL_MIX_MAXVOLUME / 56,""",
"""(x - ui_ms_vl.x - 8) * SDL_MIX_MAXVOLUME / ui_ms_vw,""")

open(PATH, "w", encoding="utf-8").write(src)
print("Done: v101m applied")
