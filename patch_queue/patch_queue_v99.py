#!/usr/bin/env python3
# v99: music screen with its own controls. Run from ~/build/ffmpeg-6.1.1
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8", errors="surrogateescape").read()
if "ui_ms_draw" in s:
    sys.exit("Already applied")

def patch(old, new, label):
    global s
    n = s.count(old)
    if n != 1:
        sys.exit("FAILED (%s): found %d times, nothing written" % (label, n))
    s = s.replace(old, new)
    print("ok:", label)

patch("static void ui_flow_draw(VideoState *is);\n", """static void ui_flow_draw(VideoState *is);
static int ui_ms_on, ui_ms_anim, ui_ms_drag;    /* v99: the music screen */
static void ui_ms_draw(VideoState *is);
static int ui_ms_mouse(VideoState *is, SDL_Event *ev);
static int ui_ms_wheel(VideoState *is, double dy);
""", "declarations")

CODE = r'''/* v99: the music screen: cover and seek wave on the left, title and controls on the right */
static SDL_Rect ui_ms_sk, ui_ms_bt[5], ui_ms_vl;     /* previous, play, next, speaker, queue; volume line */
static double ui_ms_u;                               /* how far the volume line is unfolded, 0 to 1 */

static int ui_ms_in(const SDL_Rect *r, int x, int y)
{
    return x >= r->x && x < r->x + r->w && y >= r->y && y < r->y + r->h;
}

static void ui_ms_box(int x, int y, int w, int h, int a)
{
    SDL_Rect r = { x, y, w, h };
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, a);
    SDL_RenderFillRect(renderer, &r);
}

static void ui_ms_tri(int bx, int cy, int tx, int h)  /* upright base at bx, point at tx */
{
    SDL_Vertex v[3] = { { { bx, cy - h }, { 255, 255, 255, 255 } }, { { tx, cy }, { 255, 255, 255, 255 } },
                        { { bx, cy + h }, { 255, 255, 255, 255 } } };
    SDL_RenderGeometry(renderer, NULL, v, 3, NULL, 0);
}

static void ui_ms_draw(VideoState *is)
{
    static int last_vol = -1;
    static int64_t vol_until, t_prev;
    int W = is->width, H = is->height, tall = W < H * 11 / 10;
    int side = tall ? FFMIN(W * 6 / 10, H * 38 / 100) : FFMIN(H * 56 / 100, W * 38 / 100);
    int cx = tall ? (W - side) / 2 : W * 7 / 100, cy = tall ? H * 9 / 100 : (H - side) / 2 - H / 25;
    int tx = tall ? cx : W / 2, tw = tall ? side : W * 43 / 100;
    int ty = tall ? cy + side + 36 : cy + side / 6;
    int by = tall ? H - 44 : cy + side + 36, px = av_clip(H / 18, 18, 40);
    int i, x, cw = 0, ch = 0, vol = is->muted ? 0 : is->audio_volume, hov, n;
    int64_t now = av_gettime_relative();
    double dur = is->ic && is->ic->duration > 0 ? is->ic->duration / (double)AV_TIME_BASE : 0.0;
    double pos = get_master_clock(is), frac, want;
    const char *path = q_items[q_pos];
    SDL_Texture *cov = ui_cov_get(path, &cw, &ch);
    AVDictionaryEntry *e;
    char name[320], sub[320];
    float wv[UI_WAVE_N];

    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    {
        SDL_Rect r = { cx, cy, side, side };
        if (cov && cw > 0 && ch > 0) {
            ui_flow_quad_round(cov, &r, 255, 255, 0.0, side / 18);
        } else {                                     /* no cover: a plain disc */
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 28);
            ui_rr_fill(&r, side / 18);
            r.x += side * 3 / 8; r.y += side * 3 / 8; r.w = r.h = side / 4;
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 45);
            ui_rr_fill(&r, side / 8);
        }
    }

    e = av_dict_get(is->ic->metadata, "title", NULL, 0);
    av_strlcpy(name, e ? e->value : av_basename(path), sizeof(name));
    ui_tv_clean(name);
    ui_fit_text(name, px, tw);
    ui_label(tx, ty, name, px, 255, 255, 255, 255);
    e = av_dict_get(is->ic->metadata, "artist", NULL, 0);
    av_strlcpy(sub, e ? e->value : "Unknown artist", sizeof(sub));
    e = av_dict_get(is->ic->metadata, "album", NULL, 0);
    if (e)
        av_strlcatf(sub, sizeof(sub), "  \xc2\xb7  %s", e->value);
    ui_fit_text(sub, px * 3 / 5, tw);
    ui_label(tx, ty + px, sub, px * 3 / 5, 255, 255, 255, 150);
    snprintf(sub, sizeof(sub), "Track %d of %d", q_pos + 1, q_count);    /* the lyrics go here in v100 */
    ui_label(tx, ty + px * 2 + 8, sub, px / 2, 255, 255, 255, 90);

    /* the seek wave, under the cover (dots until the track has been read) */
    ui_ms_sk = (SDL_Rect){ cx, (tall ? by - 40 : by) - 16, side, 32 };
    frac = dur > 0 && !isnan(pos) ? av_clipd((pos - is->ic->start_time / (double)AV_TIME_BASE) / dur, 0, 1) : 0;
    n = FFMAX(side / 5, 1);
    i = ui_wave_get(path, wv);
    for (x = 0; x < n; x++) {
        int h = i ? 2 + (int)(av_clipd(wv[x * UI_WAVE_N / n], 0, 1) * 26) : 2;
        ui_ms_box(cx + x * side / n, ui_ms_sk.y + 16 - h / 2, 2, h, x < frac * n ? 255 : 80);
    }

    /* previous, play or pause, next, speaker, queue */
    x = tx;
    for (i = 0; i < 4; i++)
        ui_ms_bt[i] = (SDL_Rect){ x + i * 50, by - 18, 36, 36 };
    hov = ui_hov_x >= 0 && (ui_ms_in(&ui_ms_bt[3], ui_hov_x, ui_hov_y) ||
                            (ui_ms_u > 0.5 && ui_ms_in(&ui_ms_vl, ui_hov_x, ui_hov_y)));
    if (last_vol >= 0 && vol != last_vol)
        vol_until = now + 1200000;                   /* the volume keys unfold the line too */
    last_vol = vol;
    if (hov || ui_ms_drag == 2)
        vol_until = now + 900000;
    want = now < vol_until;
    ui_ms_u += (want - ui_ms_u) * (1.0 - exp(-av_clipd((now - t_prev) / 1e6, 0, 0.1) * 16.0));
    if (fabs(want - ui_ms_u) < 0.01)
        ui_ms_u = want;
    t_prev = now;
    ui_ms_anim = want > 0 || ui_ms_u > 0;

    ui_ms_box(tx + 10, by - 8, 3, 16, 255);
    ui_ms_tri(tx + 27, by, tx + 13, 8);
    if (is->paused) {
        ui_ms_tri(tx + 61, by, tx + 77, 10);
    } else {
        ui_ms_box(tx + 61, by - 9, 5, 18, 255);
        ui_ms_box(tx + 71, by - 9, 5, 18, 255);
    }
    ui_ms_tri(tx + 109, by, tx + 123, 8);
    ui_ms_box(tx + 123, by - 8, 3, 16, 255);
    ui_ms_box(tx + 158, by - 4, 5, 8, vol ? 255 : 90);
    ui_ms_tri(tx + 174, by, tx + 161, 9);
    ui_ms_vl = (SDL_Rect){ tx + 184, by - 14, (int)(64 * ui_ms_u), 28 };    /* a short line: 56 px */
    if (ui_ms_vl.w > 8) {
        int len = ui_ms_vl.w - 8;
        ui_ms_box(ui_ms_vl.x + 2, by - 1, len, 3, 70);
        ui_ms_box(ui_ms_vl.x + 2, by - 1, len * vol / SDL_MIX_MAXVOLUME, 3, 255);
    }
    ui_ms_bt[4] = (SDL_Rect){ tx + 196 + ui_ms_vl.w, by - 18, 36, 36 };
    for (i = 0; i < 3; i++)
        ui_ms_box(ui_ms_bt[4].x + 8, by - 7 + i * 6, i < 2 ? 18 : 11, 2, 255);
}

static void ui_ms_set(VideoState *is, int x)
{
    if (ui_ms_drag == 1 && is->ic->duration > 0) {
        double f = av_clipd((x - ui_ms_sk.x) / (double)ui_ms_sk.w, 0, 0.995);
        int64_t start = is->ic->start_time != AV_NOPTS_VALUE ? is->ic->start_time : 0;
        stream_seek(is, start + (int64_t)(f * is->ic->duration), 0, 0);
    } else if (ui_ms_drag == 2) {
        is->audio_volume = av_clip((x - ui_ms_vl.x - 2) * SDL_MIX_MAXVOLUME / 56, 0, SDL_MIX_MAXVOLUME);
        is->muted = 0;
    }
}

static int ui_ms_mouse(VideoState *is, SDL_Event *ev)
{
    int x, y, i;

    is->force_refresh = 1;
    if (ev->type == SDL_MOUSEBUTTONUP && ui_ms_drag) {
        ui_ms_drag = 0;
        return 1;
    }
    if (ev->type == SDL_MOUSEMOTION && ui_ms_drag) {
        ui_ms_set(is, ev->motion.x);
        return 1;
    }
    if (ev->type != SDL_MOUSEBUTTONDOWN || ev->button.button != SDL_BUTTON_LEFT ||
        ui_menu_open || ui_prefs_open || ui_q_open || ui_info_open || ui_ctx_open)
        return 0;
    x = ev->button.x;
    y = ev->button.y;
    if (ui_ms_in(&ui_ms_sk, x, y) || (ui_ms_u > 0.5 && ui_ms_in(&ui_ms_vl, x, y))) {
        ui_ms_drag = ui_ms_in(&ui_ms_sk, x, y) ? 1 : 2;
        ui_ms_set(is, x);
        return 1;
    }
    for (i = 0; i < 5; i++)
        if (ui_ms_in(&ui_ms_bt[i], x, y))
            break;
    if (i == 5)
        return 0;
    if (i == 1) {
        toggle_pause(is);
    } else if (i == 3) {
        is->muted = !is->muted;
    } else if (i == 4) {                             /* the queue: the same as Tab */
        SDL_Event k = { 0 };
        k.type = SDL_KEYDOWN;
        k.key.windowID = ev->button.windowID;
        k.key.keysym.sym = SDLK_TAB;
        SDL_PushEvent(&k);
    } else {
        ui_user_skip = 1;
        q_step = i ? 1 : -1;
        ui_end_current(is);
    }
    return 1;
}

static int ui_ms_wheel(VideoState *is, double dy)    /* the wheel over the speaker or its line */
{
    int x, y;

    SDL_GetMouseState(&x, &y);
    if (!ui_ms_on || dy == 0.0 || !(ui_ms_in(&ui_ms_bt[3], x, y) || (ui_ms_u > 0.5 && ui_ms_in(&ui_ms_vl, x, y))))
        return 0;
    update_volume(is, dy > 0 ? 1 : -1, 0);
    is->force_refresh = 1;
    return 1;
}

static void ui_flow_draw(VideoState *is)
{
'''
patch("static void ui_flow_draw(VideoState *is)\n{\n", CODE, "music screen")
patch("    float wv[UI_WAVE_N];\n\n    if (ui_vflow_by_audio",
      "    float wv[UI_WAVE_N];\n\n    ui_ms_on = 0;\n    if (ui_vflow_by_audio", "reset")
patch("    ui_tp_tick(is);\n    if (now - ui_tile_seen > 350000)", """    if (!ui_flow_vmode && !ui_pip && !ui_tp_on && W >= 560 && H >= 360) {    /* v99 */
        ui_ms_on = 1;
        ui_flow_n = 0;
        ui_flow_moving = 0;
        ui_ms_draw(is);
        return;
    }
    ui_tp_tick(is);
    if (now - ui_tile_seen > 350000)""", "full window shows the music screen")
a = "    if (cursor_hidden) return;                  /* the bar hides after the hide delay, paused or not */\n"
patch(a, "    if (ui_ms_on) return;                       /* v99: the music screen has its own controls */\n" + a, "no control bar")
a = "        if (ev->button.button == SDL_BUTTON_LEFT && ui_flow_click(is, ev->button.x, ev->button.y))\n"
patch("    if (ev->type == SDL_MOUSEBUTTONDOWN) {\n" + a,
      "    if (ui_ms_on && ui_ms_mouse(is, ev))\n        return 1;\n\n    if (ev->type == SDL_MOUSEBUTTONDOWN) {\n" + a, "clicks")
a = "    if (ay == 0.0)\n        return;\n    if (av_gettime_relative() < ui_tv_gest_until)"
patch(a, "    if (!ui_tv_on(is) && ui_ms_wheel(is, ay))\n        return;\n" + a, "wheel")
patch("ui_flow_moving || ui_flow_dragging || ui_tp_on", "ui_flow_moving || ui_ms_anim || ui_flow_dragging || ui_tp_on", "redraw")

open(P, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("Done: v99")
