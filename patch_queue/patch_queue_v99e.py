#!/usr/bin/env python3
# v99e: the way back: the playing tile grows into the cover. Run from ~/build/ffmpeg-6.1.1
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8", errors="surrogateescape").read()
if "ui_ms_from" in s:
    sys.exit("Already applied")
if "/* v99d" not in s:
    sys.exit("Apply v99d first")

def patch(old, new, label):
    global s
    n = s.count(old)
    if n != 1:
        sys.exit("FAILED (%s): found %d times, nothing written" % (label, n))
    s = s.replace(old, new)
    print("ok:", label)

patch("static void ui_ms_fade(void);                   /* v99c */\n",
      """static void ui_ms_fade(void);                   /* v99c */
static const void *ui_ms_from;                  /* v99e: the tab that last showed the tiles of its songs */
""", "declarations")

patch("        ui_tv_draw(is);\n        return;\n    }\n    ui_sf_lift_px = 0;\n",
      "        ui_ms_from = ui_flow_video(is) ? NULL : (const void *)cur_tab;     /* v99e */\n        ui_tv_draw(is);\n        return;\n    }\n    ui_sf_lift_px = 0;\n",
      "remember the tiles")

# the cover is drawn last, so it can travel over the rest of the screen
a = "    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);\n    {\n        SDL_Rect r = { cx, cy, side, side };\n"
b = "    e = av_dict_get(is->ic->metadata, \"title\", NULL, 0);\n    av_strlcpy(name, e ? e->value : av_basename(path), sizeof(name));\n    ui_tv_clean(name);\n"
if s.count(a) != 1 or s.count(b) != 1:
    sys.exit("FAILED (cover), nothing written")
s = s[:s.index(a)] + "    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);\n\n" + s[s.index(b):]
print("ok: cover moved")

patch("}\n\nstatic void ui_ms_fade(void)\n{", r'''
    {                                           /* v99e: the cover, growing out of its tile after the queue closes */
        static SDL_Rect from;
        static int64_t t0;
        SDL_Rect r = { cx, cy, side, side };
        int rad;

        if (ui_ms_from == (const void *)cur_tab) {
            from = (SDL_Rect){ W / 2 - side / 6, H / 2 - side / 6, side / 3, side / 3 };    /* its tile is out of sight */
            for (i = 0; i < ui_tv_slot_n; i++)
                if (ui_tv_slot_i[i] == q_pos)
                    from = ui_tv_slot_r[i];
            t0 = now;
        }
        ui_ms_from = NULL;
        if (t0 && now - t0 < 340000) {
            double t = (now - t0) / 340000.0, u;
            SDL_Rect all = { 0, 0, W, H };

            u = 1 - (1 - t) * (1 - t) * (1 - t);        /* quick off the mark, soft landing */
            SDL_SetRenderDrawColor(renderer, 0, 0, 0, (int)(215 * (1 - u)));
            SDL_RenderFillRect(renderer, &all);         /* the rest of the screen comes up out of the dark */
            r.x = from.x + (r.x - from.x) * u;
            r.y = from.y + (r.y - from.y) * u;
            r.w = from.w + (r.w - from.w) * u;
            r.h = from.h + (r.h - from.h) * u;
            ui_vi_until = now + 120000;                 /* keep drawing, also while paused */
        } else {
            t0 = 0;
        }
        rad = FFMIN(r.w, r.h) / 18;
        if (cov && cw > 0 && ch > 0) {
            ui_flow_quad_round(cov, &r, 255, 255, 0.0, rad);
        } else {
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 28);
            ui_rr_fill(&r, rad);
            r.x += r.w * 3 / 8; r.y += r.h * 3 / 8; r.w /= 4; r.h /= 4;
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 45);
            ui_rr_fill(&r, r.w / 2);
        }
    }
}

static void ui_ms_fade(void)
{''', "tile grows into the cover")
open(P, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("Done: v99e")
