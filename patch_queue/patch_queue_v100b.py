#!/usr/bin/env python3
# v100b: the Stripfilm view for songs: music screen > Stripfilm > all tiles. Run from ~/build/ffmpeg-6.1.1
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8", errors="surrogateescape").read()
if "ui_ms_strip" in s:
    sys.exit("Already applied")
if "ui_ly_draw" not in s:
    sys.exit("Apply v100 first")

def patch(old, new, label):
    global s
    n = s.count(old)
    if n != 1:
        sys.exit("FAILED (%s): found %d times, nothing written" % (label, n))
    s = s.replace(old, new)
    print("ok:", label)

patch("static void ui_ms_fade(void);                   /* v99c */\n",
      """static void ui_ms_fade(void);                   /* v99c */
static int ui_ms_strip;                         /* v100b: the Stripfilm view of the music screen is up */
static void ui_ms_view(VideoState *is);
static int ui_ms_swipe(VideoState *is, double ay);
""", "declarations")

patch("    if (!ui_flow_video(is) || ui_sf_cur(is) != 2)\n        return 0;\n", """    if (ui_ms_strip && !ui_flow_video(is) && ui_tv_cap(is)) {   /* v100b: songs: back to the strip they came from */
        ui_tv_q[0] = 0;
        ui_tv_searching = 0;
        ui_tv_exit(is);
        return 1;
    }
    if (!ui_flow_video(is) || ui_sf_cur(is) != 2)
        return 0;
""", "back from all tiles")

patch("static void ui_ms_fade(void)                    /* v99f", r'''/* v100b: the music screen as the large tile, the songs of the queue below it */
static double ui_ms_p, ui_ms_f = 1.0, ui_ms_pos;
static int ui_ms_ox, ui_ms_oy, ui_ms_side, ui_ms_ty;
static int64_t ui_ms_pt, ui_ms_touch;

static void ui_ms_view(VideoState *is)
{
    int W = is->width, H = is->height, i, al, hx = ui_hov_x, hy = ui_hov_y, avail, ty;
    int64_t now = av_gettime_relative();
    double dt = av_clipd((now - ui_ms_pt) / 1000000.0, 0.0, 0.05), pitch;
    float sx, sy;
    SDL_Rect vp, nv, big;

    ui_ms_pt = now;
    ui_ms_p += (ui_ms_strip - ui_ms_p) * FFMIN(dt * 14, 1.0);
    if (fabs(ui_ms_strip - ui_ms_p) < 0.004)
        ui_ms_p = ui_ms_strip;
    else
        ui_vi_until = now + 120000;
    if (ui_ms_p <= 0) {
        ui_ms_f = 1.0;
        ui_ms_ox = ui_ms_oy = 0;
        ui_ms_pos = q_pos;
        ui_ms_draw(is);
        return;
    }
    ui_ms_f = 1.0 - 0.32 * ui_ms_p;
    ui_ms_ox = (int)(W * (1 - ui_ms_f) / 2);
    ui_ms_oy = (int)(FFMAX(H * 5 / 100, 44) * ui_ms_p);
    big = (SDL_Rect){ ui_ms_ox, ui_ms_oy, (int)(W * ui_ms_f), (int)(H * ui_ms_f) };
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, (int)(90 * ui_ms_p));
    ui_rr_fill(&big, 18);

    ui_ms_from = NULL;
    if (ui_hov_x >= 0) {
        ui_hov_x = (int)((hx - ui_ms_ox) / ui_ms_f);
        ui_hov_y = (int)((hy - ui_ms_oy) / ui_ms_f);
    }
    SDL_RenderGetScale(renderer, &sx, &sy);
    SDL_RenderGetViewport(renderer, &vp);
    SDL_RenderSetScale(renderer, sx * ui_ms_f, sy * ui_ms_f);
    nv = (SDL_Rect){ (int)(ui_ms_ox / ui_ms_f), (int)(ui_ms_oy / ui_ms_f), W, H };
    SDL_RenderSetViewport(renderer, &nv);
    ui_ms_draw(is);
    SDL_RenderSetScale(renderer, sx, sy);
    SDL_RenderSetViewport(renderer, &vp);
    ui_hov_x = hx;
    ui_hov_y = hy;
    ui_ms_cov = (SDL_Rect){ ui_ms_ox + (int)(ui_ms_cov.x * ui_ms_f), ui_ms_oy + (int)(ui_ms_cov.y * ui_ms_f),
                            (int)(ui_ms_cov.w * ui_ms_f), (int)(ui_ms_cov.h * ui_ms_f) };

    avail = H - big.y - big.h - 14;
    ui_ms_side = av_clip(avail - 34, 40, 220);
    pitch = ui_ms_side * 1.12;
    ty = big.y + big.h + 14 + (int)((1 - ui_ms_p) * (avail + 20));
    ui_ms_ty = ty;
    if (now - ui_ms_touch > 3000000)
        ui_ms_pos += (q_pos - ui_ms_pos) * FFMIN(dt * 10, 1.0);
    al = (int)(255 * ui_ms_p);
    for (i = 0; i < q_count; i++) {
        double x = W / 2.0 + (i - ui_ms_pos) * pitch;
        SDL_Rect r = { (int)x - ui_ms_side / 2, ty, ui_ms_side, ui_ms_side };
        char name[320];

        if (r.x + r.w < 0 || r.x > W)
            continue;
        ui_tv_tile(q_items[i], &r, al, i == q_pos ? 255 : 150);
        if (i == q_pos)
            ui_tile_frame(&r, al);
        ui_tv_name(q_items[i], name, sizeof(name));
        ui_tv_song(name);
        ui_fit_text(name, 13, ui_ms_side);
        ui_label_c((int)x, ty + ui_ms_side + 16, name, 13, 255, 255, 255, (i == q_pos ? 240 : 150) * al / 255);
    }
}

/* One swipe, one step: music screen > Stripfilm > all tiles. Returns 1 if the swipe is used up here. */
static int ui_ms_swipe(VideoState *is, double ay)
{
    static double acc;
    static int64_t last;
    static int done;
    int64_t now = av_gettime_relative();
    int tiles = ui_ms_strip && !ui_flow_video(is) && ui_tv_cap(is);

    if (now - last > 250000)
        acc = done = 0;
    if (done) {
        last = now;
        return 1;
    }
    if (!ui_ms_on && !(tiles && ay * UI_TV_UP_SIGN < 0))
        return 0;
    last = now;
    acc += ay * UI_TV_UP_SIGN;
    if (fabs(acc) < 1.0)
        return 1;
    done = 1;
    if (tiles)
        ui_sf_step_back(is);
    else if (acc < 0)
        ui_ms_strip = 0;
    else if (!ui_ms_strip)
        ui_ms_strip = 1;
    else
        ui_tv_enter(is);
    ui_ms_pt = now;
    return 1;
}

static void ui_ms_fade(void)                    /* v99f''', "the view")

patch("static int ui_ms_mouse(VideoState *is, SDL_Event *ev)\n{\n    int x, y, i;\n",
      "static int ui_ms_mouse1(VideoState *is, SDL_Event *ev)\n{\n    int x, y, i;\n", "mouse")
patch("static int ui_ms_wheel(VideoState *is, double dy)    /* the wheel over the speaker or its line */\n{", r'''static int ui_ms_mouse(VideoState *is, SDL_Event *ev)       /* v100b: through the shrunken screen, and the strip */
{
    SDL_Event e = *ev;
    int left = ev->type == SDL_MOUSEBUTTONDOWN && ev->button.button == SDL_BUTTON_LEFT &&
               !(ui_menu_open || ui_prefs_open || ui_q_open || ui_info_open || ui_ctx_open);
    int x = ev->button.x, y = ev->button.y, i;

    if (!ui_ms_strip && ui_ms_f >= 1.0)
        return ui_ms_mouse1(is, ev);
    if (left && y >= ui_ms_ty && y < ui_ms_ty + ui_ms_side + 28) {
        for (i = 0; i < q_count; i++)
            if (fabs(x - (is->width / 2.0 + (i - ui_ms_pos) * ui_ms_side * 1.12)) <= ui_ms_side / 2.0) {
                if (i == q_pos)
                    ui_ms_strip = 0;
                else
                    ui_tv_play(is, q_items[i]);
                ui_ms_touch = 0;
                break;
            }
        is->force_refresh = 1;
        return 1;
    }
    if (e.type == SDL_MOUSEMOTION) {
        e.motion.x = (int)((e.motion.x - ui_ms_ox) / ui_ms_f);
        e.motion.y = (int)((e.motion.y - ui_ms_oy) / ui_ms_f);
    } else if (e.type == SDL_MOUSEBUTTONDOWN || e.type == SDL_MOUSEBUTTONUP) {
        e.button.x = (int)((x - ui_ms_ox) / ui_ms_f);
        e.button.y = (int)((y - ui_ms_oy) / ui_ms_f);
    }
    if (ui_ms_mouse1(is, &e))
        return 1;
    if (left && y >= ui_ms_oy && y < ui_ms_oy + is->height * ui_ms_f) {
        ui_ms_strip = 0;                        /* a click on the large tile: back to the full screen */
        return 1;
    }
    return 0;
}

static int ui_ms_wheel(VideoState *is, double dy)    /* the wheel over the speaker or its line */
{''', "clicks")
patch("    SDL_GetMouseState(&x, &y);\n    if (ui_ms_on && dy != 0.0 && ui_ly_area.h",
      "    SDL_GetMouseState(&x, &y);\n    x = (int)((x - ui_ms_ox) / ui_ms_f);\n    y = (int)((y - ui_ms_oy) / ui_ms_f);\n    if (ui_ms_on && dy != 0.0 && ui_ly_area.h", "wheel place")
patch("        ui_ms_on = 1;\n        ui_ms_tab = cur_tab;\n",
      "        ui_ms_on = 1;\n        if (ui_ms_tab != (const void *)cur_tab)\n            ui_ms_strip = ui_ms_p = 0;\n        ui_ms_tab = cur_tab;\n", "per tab")
patch("        ui_ms_draw(is);\n        return;\n    }\n    ui_tp_tick(is);\n",
      "        ui_ms_view(is);\n        return;\n    }\n    ui_tp_tick(is);\n", "drawn")
patch("        if (ui_tv_on(is))                       /* v39: also the view a pause opened */\n            ui_tv_swipe_x(is, ax);\n",
      """        if (!ui_tv_on(is) && ui_ms_on && ui_ms_strip) {     /* v100b: along the strip */
            ui_ms_pos = av_clipd(ui_ms_pos + ax * 0.6, 0, FFMAX(q_count - 1, 0));
            ui_ms_touch = av_gettime_relative();
        } else if (ui_tv_on(is))                /* v39: also the view a pause opened */
            ui_tv_swipe_x(is, ax);
""", "sideways swipe")
patch("        if (ui_sf_video(is)) {                  /* v57: over a video the swipes go closed > Stripfilm > all tiles */\n",
      """        if (ui_ms_swipe(is, ay)) {              /* v100b: songs have the same steps */
            is->force_refresh = 1;
            return;
        }
        if (ui_sf_video(is)) {                  /* v57: over a video the swipes go closed > Stripfilm > all tiles */
""", "swipe steps")
patch("                } else if (is_full_screen) {\n                    ui_fs_cycle(cur_stream);",
      "                } else if (ui_ms_on && ui_ms_strip) {\n                    ui_ms_strip = 0;                    /* v100b */\n                    cur_stream->force_refresh = 1;\n                } else if (is_full_screen) {\n                    ui_fs_cycle(cur_stream);", "Esc")
open(P, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("Done: v100b")
