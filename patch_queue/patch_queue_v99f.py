#!/usr/bin/env python3
# v99f: the way in: the cover shrinks into its tile. Run from ~/build/ffmpeg-6.1.1
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8", errors="surrogateescape").read()
if "ui_ms_go" in s:
    sys.exit("Already applied")
if "ui_ms_from" not in s:
    sys.exit("Apply v99e first")

def patch(old, new, label):
    global s
    n = s.count(old)
    if n != 1:
        sys.exit("FAILED (%s): found %d times, nothing written" % (label, n))
    s = s.replace(old, new)
    print("ok:", label)

patch("""static SDL_Texture *ui_ms_snap;
static int ui_ms_want_snap;
static int64_t ui_ms_snap_t;
""", """static int64_t ui_ms_go;                        /* v99f: when the cover set off for its tile */
static SDL_Rect ui_ms_cov;                      /* where the cover was on the music screen */
static const void *ui_ms_tab;
""", "declarations")
patch("    ui_ms_on = 0;\n    if (ui_vflow_by_audio",
      "    int was_ms = ui_ms_on && ui_ms_tab == (const void *)cur_tab;       /* v99f: the last drawing was the music screen */\n\n    ui_ms_on = 0;\n    if (ui_vflow_by_audio", "last drawing")
patch("        ui_ms_from = ui_flow_video(is) ? NULL : (const void *)cur_tab;     /* v99e */\n",
      "        ui_ms_from = ui_flow_video(is) ? NULL : (const void *)cur_tab;     /* v99e */\n        if (was_ms && !ui_flow_video(is))\n            ui_ms_go = av_gettime_relative();   /* v99f: by the button, Tab or a swipe */\n", "set off")
patch("        ui_ms_on = 1;\n        ui_flow_n = 0;\n",
      "        ui_ms_on = 1;\n        ui_ms_tab = cur_tab;\n        ui_flow_n = 0;\n", "which tab")
patch("        SDL_Rect r = { cx, cy, side, side };\n        int rad;\n\n",
      "        SDL_Rect r = { cx, cy, side, side };\n        int rad;\n\n        ui_ms_cov = r;                          /* v99f */\n", "cover place")
patch("        ui_ms_want_snap = 1;\n", "        ui_tv_enter(is);\n", "queue button")

a, b = "static void ui_ms_fade(void)\n{", "static void ui_ms_set(VideoState *is, int x)\n{"
if s.count(a) != 1 or s.count(b) != 1:
    sys.exit("FAILED (shrink), nothing written")
s = s[:s.index(a)] + r'''static void ui_ms_fade(void)                    /* v99f: over the tiles: the cover on its way into the playing one */
{
    int w, h, i, cw = 0, ch = 0, al, rad;
    double t, u;
    SDL_Rect r = ui_ms_cov, to, all;
    SDL_Texture *cov;
    int64_t now = av_gettime_relative();

    if (!ui_ms_go)
        return;
    t = (now - ui_ms_go) / 340000.0;
    if (t >= 1 || ui_ms_on || q_pos < 0 || q_pos >= q_count) {
        ui_ms_go = 0;
        return;
    }
    SDL_GetRendererOutputSize(renderer, &w, &h);
    to = (SDL_Rect){ w / 2 - r.w / 6, h / 2 - r.h / 6, r.w / 3, r.h / 3 };     /* its tile is out of sight */
    for (i = 0; i < ui_tv_slot_n; i++)
        if (ui_tv_slot_i[i] == q_pos)
            to = ui_tv_slot_r[i];
    u = 1 - (1 - t) * (1 - t) * (1 - t);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    all = (SDL_Rect){ 0, 0, w, h };
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, (int)(215 * (1 - u)));
    SDL_RenderFillRect(renderer, &all);         /* the queue comes up out of the dark */
    r.x += (to.x - r.x) * u;
    r.y += (to.y - r.y) * u;
    r.w += (to.w - r.w) * u;
    r.h += (to.h - r.h) * u;
    al = t < 0.7 ? 255 : (int)(255 * (1 - t) / 0.3);   /* it melts into the tile as it lands */
    rad = FFMIN(r.w, r.h) / 14;
    cov = ui_cov_get(q_items[q_pos], &cw, &ch);
    if (cov && cw > 0 && ch > 0) {
        ui_flow_quad_round(cov, &r, al, 255, 0.0, rad);
    } else {
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 28 * al / 255);
        ui_rr_fill(&r, rad);
    }
    ui_vi_until = now + 120000;                 /* keep drawing, also while paused */
}

''' + s[s.index(b):]
print("ok: the cover shrinks")
open(P, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("Done: v99f")
