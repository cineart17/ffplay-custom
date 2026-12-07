#!/usr/bin/env python3
# patch_queue_v95.py - ffplay-custom v95: picture in picture per tab (own window, header with the window manager menu, hover toggle, Continue in PiP when switching tabs),
# tab mute icons, the tab's right-click menu, dragging tabs to reorder. Run in ~/build/ffmpeg-6.1.1 on top of v94c.
import sys

PATH = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
edits = 0


failed = 0


def edit(old, new, what):
    global src, edits, failed
    if new in src:
        print("  already there: %s" % what)
        return
    n = src.count(old)
    if n != 1:
        print("  FAILED: %s (anchor found %d times, expected 1): is this v94c?" % (what, n))
        failed += 1
        return
    src = src.replace(old, new)
    edits += 1
    print("  ok: %s" % what)


CORE = r'''/* ----- v95: picture in picture, one window per tab -----
   A tab's picture can leave the main window and play in a small window of its own (borderless, on top, resizable, dragged by
   its picture). The tab goes on as it was: its queue, its seek bar and its menus stay in the main window, where the picture is
   replaced by a note. The window has its own renderer, so it draws with its own texture and with shapes only (no text): a bar
   that fades in with the mouse (play / pause, speaker, back to the tab, close) and a thin progress line along the foot. It is
   fed by the same loops that look after the tabs in the background: the pictures of the tab are used up there on time
   (ui_bg_run) or in the main loop (video_refresh), and ui_pip_render() puts the one that was shown last into the window.
   The option "Continue in PiP when switching tabs" moves the tab into its PiP window when it is left, and brings it back when the
   tab is shown again. The close button of the window closes the tab it came from. A right click on its header opens the window
   manager's menu (always on top, all workspaces, ...), as on the main window. */
#define UI_PIP_BAR 40                           /* height of the bar; its buttons are 40 px wide: play and speaker at the left, back and close at the right */

static void ui_tab_close(int pos);
static void ui_home_go(VideoState *is);
static void ui_wm_menu_win(SDL_Window *win);

static int ui_pip_ok(Tab *t)                    /* a picture is there to take out: a video (a cover is not one) */
{
    VideoState *is = t->is;

    return is && is->video_st && !(is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC);
}

static int ui_tab_pip_show(Tab *t)              /* the tab has a PiP toggle */
{
    return ui_pip_ok(t) || t->pip_win;
}

static int ui_tab_mute_show(Tab *t)             /* the tab has a stream with sound: its speaker */
{
    return t->is && t->is->audio_st;
}

static void ui_pip_reset(Tab *t)                /* a tab copied from another one has no PiP of its own */
{
    t->pip_win = NULL;
    t->pip_ren = NULL;
    t->pip_tex = NULL;
    t->pip_id = 0;
    t->pip_auto = 0;
    t->pip_is = NULL;
    t->pip_vp = NULL;
    t->pip_pts = 0.0;
    t->pip_serial = 0;
    t->pip_mx = t->pip_my = 0;
    t->pip_in = 0;
    t->pip_seeking = 0;
    t->pip_bar_until = 0;
    t->pip_drawn = 0;
    t->pip_alpha = 0.0f;
}

static Tab *ui_pip_of(Uint32 id)
{
    int k;

    for (k = 0; k < UI_TAB_MAX; k++)
        if (ui_tabs[k].used && ui_tabs[k].pip_win && ui_tabs[k].pip_id == id)
            return &ui_tabs[k];
    return NULL;
}

static void ui_pip_pos_save(Tab *t)             /* the miniplayer's place file: where the PiP was left is where the next one opens */
{
    char path[1024];
    int x, y, w, h;
    FILE *f;

    if (!t->pip_win)
        return;
    SDL_GetWindowPosition(t->pip_win, &x, &y);
    SDL_GetWindowSize(t->pip_win, &w, &h);
    if (w < 160 || h < 90)
        return;
    ui_pip_conf(path, sizeof(path));
    f = fopen(path, "w");
    if (!f)
        return;
    fprintf(f, "%d %d %d\n", x, y, w);
    fclose(f);
}

static void ui_pip_free_window(Tab *t)          /* only the window, the renderer and the texture go */
{
    if (t->pip_tex)
        SDL_DestroyTexture(t->pip_tex);
    if (t->pip_ren)
        SDL_DestroyRenderer(t->pip_ren);
    if (t->pip_win)
        SDL_DestroyWindow(t->pip_win);
    t->pip_tex = NULL;
    t->pip_ren = NULL;
    t->pip_win = NULL;
    t->pip_id = 0;
    t->pip_is = NULL;
    t->pip_vp = NULL;
    t->pip_in = 0;
    t->pip_seeking = 0;
}

static void ui_pip_close(Tab *t)                /* the picture goes back to the main window (the tab is not touched) */
{
    if (!t->pip_win)
        return;
    ui_pip_pos_save(t);
    ui_pip_free_window(t);
    if (t->is)
        t->is->force_refresh = 1;
}

static SDL_HitTestResult SDLCALL ui_pip_hit(SDL_Window *win, const SDL_Point *a, void *data)
{
    Tab *t = data;
    int w, h, e = 6, bar = t->pip_alpha > 0.05f;

    SDL_GetWindowSize(win, &w, &h);
    if (a->y < e)
        return a->x < e ? SDL_HITTEST_RESIZE_TOPLEFT : a->x >= w - e ? SDL_HITTEST_RESIZE_TOPRIGHT : SDL_HITTEST_RESIZE_TOP;
    if (a->y >= h - e)
        return a->x < e ? SDL_HITTEST_RESIZE_BOTTOMLEFT : a->x >= w - e ? SDL_HITTEST_RESIZE_BOTTOMRIGHT : SDL_HITTEST_RESIZE_BOTTOM;
    if (a->x < e)
        return SDL_HITTEST_RESIZE_LEFT;
    if (a->x >= w - e)
        return SDL_HITTEST_RESIZE_RIGHT;
    if (bar && a->y < UI_PIP_BAR && (a->x < 2 * 40 || a->x >= w - 2 * 40))
        return SDL_HITTEST_NORMAL;              /* the buttons are clicks */
    if (a->y >= h - 14)
        return SDL_HITTEST_NORMAL;              /* the progress line is a click (and a drag) too */
    return SDL_HITTEST_DRAGGABLE;               /* the picture moves the window */
}

static int ui_pip_btn_at(int w, int h, int x, int y)    /* 1 = play / pause, 2 = speaker, 3 = back to the tab, 4 = close, 5 = the progress line, 0 = none */
{
    if (y >= h - 14)
        return 5;
    if (y >= 0 && y < UI_PIP_BAR) {
        if (x >= 0 && x < 40)
            return 1;
        if (x >= 40 && x < 80)
            return 2;
        if (x >= w - 40)
            return 4;
        if (x >= w - 80)
            return 3;
    }
    return 0;
}

/* A small speaker: a box, a cone, and two waves (or a cross when muted) */
static void ui_spk_icon(double cx, double cy, int muted, int a)
{
    SDL_Rect body;
    SDL_Vertex v[4];
    int idx[6] = { 0, 1, 2, 0, 2, 3 }, k;
    double ang;

    SDL_SetRenderDrawColor(renderer, 245, 245, 245, a);
    body.x = (int)(cx - 7);
    body.y = (int)(cy - 2);
    body.w = 3;
    body.h = 5;
    SDL_RenderFillRect(renderer, &body);
    v[0].position.x = (float)(cx - 4);
    v[0].position.y = (float)(cy - 2.5);
    v[1].position.x = (float)(cx + 1);
    v[1].position.y = (float)(cy - 6.5);
    v[2].position.x = (float)(cx + 1);
    v[2].position.y = (float)(cy + 6.5);
    v[3].position.x = (float)(cx - 4);
    v[3].position.y = (float)(cy + 3.5);
    for (k = 0; k < 4; k++) {
        v[k].color.r = v[k].color.g = v[k].color.b = 245;
        v[k].color.a = (Uint8)a;
        v[k].tex_coord.x = v[k].tex_coord.y = 0;
    }
    SDL_RenderGeometry(renderer, NULL, v, 4, idx, 6);
    if (muted) {
        ui_tb_line(cx + 4, cy - 3.5, cx + 10, cy + 3.5, 1.5);
        ui_tb_line(cx + 4, cy + 3.5, cx + 10, cy - 3.5, 1.5);
        return;
    }
    for (k = 0; k < 2; k++) {
        double r = k ? 8.5 : 5.0, px = cx + 1.5, py = cy;

        for (ang = -0.85; ang < 0.80; ang += 0.34)
            ui_tb_line(px + r * cos(ang), py + r * sin(ang), px + r * cos(ang + 0.34), py + r * sin(ang + 0.34), 1.3);
    }
}

/* A window with a small window in its corner (the PiP sign), sc = its size */
static void ui_pip_glyph(double cx, double cy, double sc, int r, int g, int b, int a)
{
    SDL_Rect corner;
    double hw = 6.5 * sc, hh = 4.8 * sc;

    SDL_SetRenderDrawColor(renderer, r, g, b, a);
    ui_tb_line(cx - hw, cy - hh, cx + hw, cy - hh, 1.4);
    ui_tb_line(cx - hw, cy + hh, cx + hw, cy + hh, 1.4);
    ui_tb_line(cx - hw, cy - hh, cx - hw, cy + hh, 1.4);
    ui_tb_line(cx + hw, cy - hh, cx + hw, cy + hh, 1.4);
    corner.x = (int)(cx + 1.0 * sc);
    corner.y = (int)(cy + 0.2 * sc);
    corner.w = (int)(4.5 * sc);
    corner.h = (int)(3.2 * sc);
    SDL_RenderFillRect(renderer, &corner);
}

/* The bar of the PiP window (the renderer is the PiP window's: the caller has swapped it in) */
static void ui_pip_bar(Tab *t, int w, int h)
{
    VideoState *is = t->is;
    float al = t->pip_alpha;
    int a = (int)(255.0f * al), y, hot = 0, aa;
    int ar = av_clip(cfg_bar_r + 60, 0, 255), ag = av_clip(cfg_bar_g + 60, 0, 255), ab = av_clip(cfg_bar_b + 60, 0, 255);
    SDL_Rect row;
    double frac = 0.0, pos;

    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    if (is && is->ic && is->ic->duration > 0) {
        pos = get_master_clock(is);
        if (isnan(pos))
            pos = is->seek_pos / (double)AV_TIME_BASE;
        if (is->ic->start_time != AV_NOPTS_VALUE)
            pos -= is->ic->start_time / (double)AV_TIME_BASE;
        frac = av_clipd(pos / (is->ic->duration / (double)AV_TIME_BASE), 0.0, 1.0);
    }
    if (al > 0.01f) {
        row.x = 0;
        row.w = w;
        row.h = 1;
        for (y = 0; y < UI_PIP_BAR + 12; y++) {          /* a dark fade along the top, as the title bar has */
            aa = (int)((y < UI_PIP_BAR ? 150 : 150 * (UI_PIP_BAR + 12 - y) / 12) * al);
            row.y = y;
            SDL_SetRenderDrawColor(renderer, 0, 0, 0, aa);
            SDL_RenderFillRect(renderer, &row);
        }
        if (t->pip_in)
            hot = ui_pip_btn_at(w, h, t->pip_mx, t->pip_my);
        if (hot >= 1 && hot <= 4) {
            int hx = hot == 1 ? 20 : hot == 2 ? 60 : hot == 3 ? w - 60 : w - 20;

            ui_fan(hx, 20, 14, 0, 6.28318531, 28, 255, 255, 255, (int)(40 * al));
        }
        if (is && is->paused) {                          /* play: a triangle */
            SDL_Vertex v[3];
            int k;

            v[0].position.x = 16.0f;  v[0].position.y = 12.5f;
            v[1].position.x = 16.0f;  v[1].position.y = 27.5f;
            v[2].position.x = 28.0f;  v[2].position.y = 20.0f;
            for (k = 0; k < 3; k++) {
                v[k].color.r = v[k].color.g = v[k].color.b = 245;
                v[k].color.a = (Uint8)(hot == 1 ? a : a * 0.85);
                v[k].tex_coord.x = v[k].tex_coord.y = 0;
            }
            SDL_RenderGeometry(renderer, NULL, v, 3, NULL, 0);
        } else {                                         /* pause: two bars */
            SDL_Rect b1 = { 15, 13, 4, 14 }, b2 = { 22, 13, 4, 14 };

            SDL_SetRenderDrawColor(renderer, 245, 245, 245, hot == 1 ? a : (int)(a * 0.85));
            SDL_RenderFillRect(renderer, &b1);
            SDL_RenderFillRect(renderer, &b2);
        }
        ui_spk_icon(60, 20, is ? is->muted : 0, hot == 2 ? a : (int)(a * 0.8));
        {                                                /* back to the tab: the window with an arrow out of it */
            double bx = w - 60, by = 20;

            SDL_SetRenderDrawColor(renderer, 245, 245, 245, hot == 3 ? a : (int)(a * 0.8));
            ui_tb_line(bx - 7, by - 5, bx + 7, by - 5, 1.5);
            ui_tb_line(bx - 7, by + 5, bx + 7, by + 5, 1.5);
            ui_tb_line(bx - 7, by - 5, bx - 7, by + 5, 1.5);
            ui_tb_line(bx + 7, by - 5, bx + 7, by + 5, 1.5);
            ui_tb_line(bx + 3, by + 2, bx - 3, by - 3, 1.5);
            ui_tb_line(bx - 3, by - 3, bx + 1, by - 3, 1.5);
            ui_tb_line(bx - 3, by - 3, bx - 3, by + 1, 1.5);
        }
        SDL_SetRenderDrawColor(renderer, 245, 245, 245, hot == 4 ? a : (int)(a * 0.8));
        ui_tb_line(w - 20 - 5, 20 - 5, w - 20 + 5, 20 + 5, 1.8);
        ui_tb_line(w - 20 - 5, 20 + 5, w - 20 + 5, 20 - 5, 1.8);
    }
    {                                                    /* the progress line along the foot: thin when the bar is away, thicker with it */
        int th = 2 + (int)(2.0f * al), done = (int)(frac * w);
        SDL_Rect tr = { 0, h - th, w, th }, dr = { 0, h - th, done, th };

        SDL_SetRenderDrawColor(renderer, 0, 0, 0, 90 + (int)(40 * al));
        SDL_RenderFillRect(renderer, &tr);
        SDL_SetRenderDrawColor(renderer, ar, ag, ab, 230);
        SDL_RenderFillRect(renderer, &dr);
    }
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
}

/* Put the picture that was shown last into the PiP window of the tab t (and the bar). force = draw even if nothing changed. */
static void ui_pip_render(Tab *t, int force)
{
    VideoState *is = t->is;
    SDL_Renderer *save;
    Frame *vp = NULL;
    SDL_Rect rect;
    int64_t now = av_gettime_relative();
    int w, h, newf = 0, anim;
    float want;

    if (!t->pip_win || !t->pip_ren)
        return;
    want = (t->pip_in || now < t->pip_bar_until) ? 1.0f : 0.0f;
    anim = FFABS(want - t->pip_alpha) > 0.01f;
    if (is && is->video_st && is->pictq.rindex_shown) {
        vp = frame_queue_peek_last(&is->pictq);
        if (!vp || !vp->frame || vp->width <= 0 || vp->height <= 0)
            vp = NULL;
    }
    if (vp)
        newf = t->pip_is != (const void *)is || t->pip_vp != (const void *)vp || t->pip_pts != vp->pts || t->pip_serial != vp->serial;
    if (!newf && !force && !anim && now - t->pip_drawn < 500000)
        return;
    if (!force && !newf && now - t->pip_drawn < 15000)
        return;
    if (anim)
        t->pip_alpha += (want - t->pip_alpha) * 0.3f;
    if (FFABS(want - t->pip_alpha) <= 0.02f)
        t->pip_alpha = want;
    SDL_GetWindowSize(t->pip_win, &w, &h);
    save = ui_ren_swap(t->pip_ren);              /* upload_texture() and the shape helpers draw with "renderer": the PiP window's for now */
    if (newf) {
        upload_texture(&t->pip_tex, vp->frame);
        t->pip_is = is;
        t->pip_vp = vp;
        t->pip_pts = vp->pts;
        t->pip_serial = vp->serial;
    }
    SDL_SetRenderDrawColor(t->pip_ren, 0, 0, 0, 255);
    SDL_RenderClear(t->pip_ren);
    if (vp && t->pip_tex) {
        calculate_display_rect(&rect, 0, 0, w, h, vp->width, vp->height, vp->sar);
        set_sdl_yuv_conversion_mode(vp->frame);
        SDL_RenderCopyEx(t->pip_ren, t->pip_tex, NULL, &rect, 0, NULL, vp->frame->linesize[0] < 0 ? SDL_FLIP_VERTICAL : 0);
        set_sdl_yuv_conversion_mode(NULL);
    }
    ui_pip_bar(t, w, h);
    SDL_RenderPresent(t->pip_ren);
    ui_ren_swap(save);
    t->pip_drawn = now;
}

static void ui_pip_open(Tab *t)
{
    VideoState *is = t->is;
    SDL_Rect ub;
    SDL_Window *win;
    SDL_Renderer *ren;
    AVRational sar;
    int x = -1, y = -1, w = 400, h, lw = 0, vw, vh, k, n = 0;
    Uint32 fl = SDL_WINDOW_RESIZABLE | SDL_WINDOW_BORDERLESS | SDL_WINDOW_ALWAYS_ON_TOP | SDL_WINDOW_SKIP_TASKBAR;

    if (t->pip_win || !ui_pip_ok(t))
        return;
    for (k = 0; k < UI_TAB_MAX; k++)
        if (ui_tabs[k].used && ui_tabs[k].pip_win)
            n++;
    if (ui_pip_load(&x, &y, &lw))
        w = av_clip(lw, 240, 1000);
    else
        x = y = -1;
    vw = FFMAX(is->video_st->codecpar->width, 16);
    vh = FFMAX(is->video_st->codecpar->height, 16);
    sar = av_guess_sample_aspect_ratio(is->ic, is->video_st, NULL);
    if (sar.num > 0 && sar.den > 0)
        vw = (int)((int64_t)vw * sar.num / sar.den);
    h = av_clip((int)((int64_t)w * vh / FFMAX(vw, 1)), 120, 900);
    if (x == -1 && cur_tab->window && SDL_GetDisplayUsableBounds(SDL_GetWindowDisplayIndex(cur_tab->window), &ub) == 0) {
        x = ub.x + ub.w - w - 24;               /* the bottom right corner, the first time */
        y = ub.y + ub.h - h - 24;
    }
    if (x == -1) {
        x = SDL_WINDOWPOS_UNDEFINED;
        y = SDL_WINDOWPOS_UNDEFINED;
    } else {
        x -= n * 32;                            /* a second PiP opens a little away from the first */
        y -= n * 32;
    }
    SDL_SetHint(SDL_HINT_WINDOW_NO_ACTIVATION_WHEN_SHOWN, "1");    /* the main window keeps the keyboard */
    win = SDL_CreateWindow("ffplay-custom - picture in picture", x, y, w, h, fl);
    SDL_SetHint(SDL_HINT_WINDOW_NO_ACTIVATION_WHEN_SHOWN, "0");
    if (!win)
        return;
    ren = SDL_CreateRenderer(win, -1, SDL_RENDERER_ACCELERATED);
    if (!ren)
        ren = SDL_CreateRenderer(win, -1, 0);
    if (!ren) {
        SDL_DestroyWindow(win);
        return;
    }
    SDL_SetWindowMinimumSize(win, 200, 112);
    t->pip_win = win;
    t->pip_ren = ren;
    t->pip_id = SDL_GetWindowID(win);
    t->pip_tex = NULL;
    t->pip_is = NULL;
    t->pip_vp = NULL;
    t->pip_in = 0;
    t->pip_seeking = 0;
    t->pip_auto = 0;
    t->pip_alpha = 1.0f;
    t->pip_bar_until = av_gettime_relative() + 2500000;
    SDL_SetWindowHitTest(win, ui_pip_hit, t);
    if (t == cur_tab) {                         /* the main window has no picture to show: its tiles and the tiled view are put away */
        if (ui_tv_on(is))
            ui_tv_exit(is);
        ui_vflow_set(is, 0);
    }
    is->force_refresh = 1;
    ui_pip_render(t, 1);
}

static void ui_pip_toggle_tab(Tab *t)
{
    if (t->pip_win)
        ui_pip_close(t);
    else
        ui_pip_open(t);
    if (t->is)
        t->is->force_refresh = 1;
}

static void ui_pip_return(Tab *t)               /* back to the tab: the picture is in the main window again, and that tab is shown */
{
    int slot = (int)(t - ui_tabs);

    ui_pip_close(t);
    ui_tab_request(slot);
}

static void ui_pip_end_tab(Tab *t)              /* the PiP's close button: the tab it came from closes with it (the only tab goes to its idle screen) */
{
    int pos = ui_tab_pos((int)(t - ui_tabs));

    if (ui_ntabs > 1 && pos >= 0) {
        ui_tab_close(pos);                      /* the PiP window goes with the tab */
    } else {
        ui_pip_close(t);
        if (t == cur_tab)
            ui_home_go(t->is);                  /* the last tab stays: it stops and shows its idle screen */
    }
}

static void ui_pip_seek_x(Tab *t, int x, int w)
{
    VideoState *is = t->is;
    int64_t ts;

    if (!is || !is->ic || is->ic->duration <= 0 || w < 2)
        return;
    ts = (int64_t)(av_clipd((double)x / (w - 1), 0.0, 1.0) * is->ic->duration);
    if (is->ic->start_time != AV_NOPTS_VALUE)
        ts += is->ic->start_time;
    stream_seek(is, ts, 0, 0);
}

/* Events of the PiP windows. Returns 1 if the event belonged to one (the loops of the main window then leave it alone). */
static int ui_pip_event(SDL_Event *ev)
{
    Uint32 id = 0;
    Tab *t;
    VideoState *is;
    int w, h, hot;

    switch (ev->type) {
    case SDL_WINDOWEVENT:      id = ev->window.windowID; break;
    case SDL_KEYDOWN:
    case SDL_KEYUP:            id = ev->key.windowID; break;
    case SDL_TEXTINPUT:        id = ev->text.windowID; break;
    case SDL_MOUSEMOTION:      id = ev->motion.windowID; break;
    case SDL_MOUSEBUTTONDOWN:
    case SDL_MOUSEBUTTONUP:    id = ev->button.windowID; break;
    case SDL_MOUSEWHEEL:       id = ev->wheel.windowID; break;
    case SDL_DROPFILE:
    case SDL_DROPTEXT:
    case SDL_DROPBEGIN:
    case SDL_DROPCOMPLETE:     id = ev->drop.windowID; break;
    default:
        return 0;
    }
    t = id ? ui_pip_of(id) : NULL;
    if (!t)
        return 0;
    if (ev->type == SDL_DROPFILE || ev->type == SDL_DROPTEXT)
        SDL_free(ev->drop.file);                /* nothing is dropped on a PiP */
    is = t->is;
    SDL_GetWindowSize(t->pip_win, &w, &h);
    switch (ev->type) {
    case SDL_WINDOWEVENT:
        if (ev->window.event == SDL_WINDOWEVENT_CLOSE) {
            ui_pip_return(t);                   /* closed by the window manager: back to the tab */
            return 1;
        } else if (ev->window.event == SDL_WINDOWEVENT_ENTER) {
            t->pip_in = 1;
        } else if (ev->window.event == SDL_WINDOWEVENT_LEAVE) {
            t->pip_in = 0;
            t->pip_seeking = 0;
        }
        break;
    case SDL_MOUSEMOTION:
        t->pip_in = 1;
        t->pip_mx = ev->motion.x;
        t->pip_my = ev->motion.y;
        t->pip_bar_until = av_gettime_relative() + 2500000;
        if (t->pip_seeking && (ev->motion.state & SDL_BUTTON_LMASK))
            ui_pip_seek_x(t, ev->motion.x, w);
        break;
    case SDL_MOUSEBUTTONUP:
        t->pip_seeking = 0;
        break;
    case SDL_MOUSEBUTTONDOWN:
        if (ev->button.button == SDL_BUTTON_RIGHT && ev->button.y < UI_PIP_BAR) {
            ui_wm_menu_win(t->pip_win);         /* right click on the header: the window manager's menu */
            return 1;
        }
        if (ev->button.button != SDL_BUTTON_LEFT)
            break;
        hot = ui_pip_btn_at(w, h, ev->button.x, ev->button.y);
        if (hot >= 1 && hot <= 4 && t->pip_alpha < 0.3f)
            hot = 0;                            /* the bar is not there: this click is the picture's */
        t->pip_bar_until = av_gettime_relative() + 2500000;
        if (hot == 1 && is) {
            toggle_pause(is);
        } else if (hot == 2 && is) {
            toggle_mute(is);
        } else if (hot == 3) {
            ui_pip_return(t);
            return 1;
        } else if (hot == 4) {
            ui_pip_end_tab(t);
            return 1;
        } else if (hot == 5) {
            t->pip_seeking = 1;
            ui_pip_seek_x(t, ev->button.x, w);
        }
        break;
    case SDL_KEYDOWN:
        switch (ev->key.keysym.sym) {
        case SDLK_SPACE:
        case SDLK_k:
            if (is)
                toggle_pause(is);
            break;
        case SDLK_m:
            if (is)
                toggle_mute(is);
            break;
        case SDLK_ESCAPE:
        case SDLK_RETURN:
        case SDLK_f:
            ui_pip_return(t);
            return 1;
        default:
            break;
        }
        t->pip_bar_until = av_gettime_relative() + 2500000;
        break;
    default:
        break;
    }
    if (t->pip_win)
        ui_pip_render(t, 1);
    return 1;
}

static void ui_pip_tick(void)                   /* the shown tab's PiP: the loops of the shown tab call this */
{
    Tab *t = cur_tab;

    if (!t->pip_win)
        return;
    if (!t->is) {                               /* the tab is on its idle screen: nothing to show any more */
        ui_pip_close(t);
        return;
    }
    ui_pip_render(t, 0);
}

/* What the main window shows in place of a picture that is in a PiP window */
static void ui_pip_placeholder(VideoState *is)
{
    int w, h;

    if (!cur_tab->window)
        return;
    SDL_GetWindowSize(cur_tab->window, &w, &h);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_pip_glyph(w / 2, h / 2 - 40, 2.6, 245, 245, 245, 110);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
    ui_label_c(w / 2, h / 2 + 6, "Playing in picture in picture", 18, 235, 235, 235, 200);
    ui_label_c(w / 2, h / 2 + 34, "Click its PiP icon in the tab to bring it back", 13, 235, 235, 235, 120);
}

'''
TCM = r'''/* ----- v95: the tab's right-click menu and dragging tabs into a new order -----
   Right-click on a tab: Picture in picture (Back from picture in picture), Mute tab (Unmute tab), New tab, Close tab, Close other
   tabs. The rows that do not apply are not there. It floats under the strip with no box behind a row (the row under the mouse is
   brighter and nudges in). A click anywhere else closes it. Dragging a tab sideways puts it in a new place in the strip. */
#define UI_TCM_ROW 30
#define UI_TCM_W 232
static int ui_tcm_pos = -1, ui_tcm_hover = -1, ui_tcm_x = 0;   /* the tab's place in the strip (-1 = closed), the row under the mouse, where it opens */
static int ui_tdrag = -1, ui_tdrag_x0 = 0, ui_tdrag_on = 0;    /* the slot of the tab pressed (-1 = none), where it was pressed, 1 = it is being moved */

static int ui_tcm_rows(int pos, int *id)        /* the rows of the menu of the tab at this place: 0 PiP, 1 mute, 2 new tab, 3 close, 4 close others */
{
    Tab *t = &ui_tabs[ui_tab_order[pos]];
    int n = 0;

    if (ui_tab_pip_show(t))
        id[n++] = 0;
    if (ui_tab_mute_show(t))
        id[n++] = 1;
    id[n++] = 2;
    if (ui_ntabs > 1) {
        id[n++] = 3;
        id[n++] = 4;
    }
    return n;
}

static const char *ui_tcm_label(int pos, int id)
{
    Tab *t = &ui_tabs[ui_tab_order[pos]];

    switch (id) {
    case 0:  return t->pip_win ? "Back from picture in picture" : "Picture in picture";
    case 1:  return t->is && t->is->muted ? "Unmute tab" : "Mute tab";
    case 2:  return "New tab";
    case 3:  return "Close tab";
    default: return "Close other tabs";
    }
}

static SDL_Rect ui_tcm_rect(int w, int n)
{
    SDL_Rect r;

    r.w = UI_TCM_W;
    r.h = n * UI_TCM_ROW + 16;
    r.x = av_clip(ui_tcm_x, 6, FFMAX(w - r.w - 6, 6));
    r.y = UI_TB_H + 4;
    return r;
}

static void ui_tcm_draw(int w)
{
    int id[8], n, i, mx, my;
    SDL_Rect r;

    if (ui_tcm_pos < 0)
        return;
    if (ui_tcm_pos >= ui_ntabs || !cfg_tabs) {
        ui_tcm_pos = -1;
        return;
    }
    n = ui_tcm_rows(ui_tcm_pos, id);
    r = ui_tcm_rect(w, n);
    SDL_GetMouseState(&mx, &my);
    ui_tcm_hover = (mx >= r.x && mx < r.x + r.w && my >= r.y + 8 && my < r.y + 8 + n * UI_TCM_ROW) ? (my - r.y - 8) / UI_TCM_ROW : -1;
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 18, 18, 22, 238);
    ui_tab_card(&r);
    for (i = 0; i < n; i++) {
        int on = i == ui_tcm_hover;

        ui_label(r.x + 18 + (on ? 3 : 0), r.y + 8 + i * UI_TCM_ROW + UI_TCM_ROW / 2, ui_tcm_label(ui_tcm_pos, id[i]), 13,
                 240, 240, 240, on ? 255 : 185);
    }
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
}

static void ui_tcm_close_others(int pos)        /* every tab but this one goes (the one that is shown goes through the loops, as a close does) */
{
    int slot = ui_tab_order[pos], i, todo[UI_TAB_MAX], n = 0, curslot = (int)(cur_tab - ui_tabs);

    for (i = 0; i < ui_ntabs; i++)
        if (ui_tab_order[i] != slot && ui_tab_order[i] != curslot)
            todo[n++] = ui_tab_order[i];
    for (i = 0; i < n; i++)
        ui_tab_destroy(todo[i]);
    if (curslot != slot) {
        ui_tab_close_slot = curslot;
        ui_tab_want = slot;
        ui_tab_wake();
    }
}

static void ui_tcm_act(int pos, int id)
{
    Tab *t = &ui_tabs[ui_tab_order[pos]];

    switch (id) {
    case 0:
        ui_pip_toggle_tab(t);
        break;
    case 1:
        if (t->is)
            t->is->muted = !t->is->muted;
        break;
    case 2:
        ui_tab_new();
        break;
    case 3:
        ui_tab_close(pos);
        break;
    default:
        ui_tcm_close_others(pos);
        break;
    }
}

/* The mouse while the menu is open. Returns 1 if the event was used. */
static int ui_tcm_mouse(VideoState *is, SDL_Event *ev, int w)
{
    int id[8], n, x, y, row;
    SDL_Rect r;

    if (ui_tcm_pos < 0)
        return 0;
    if (ui_tcm_pos >= ui_ntabs) {
        ui_tcm_pos = -1;
        return 0;
    }
    n = ui_tcm_rows(ui_tcm_pos, id);
    r = ui_tcm_rect(w, n);
    x = ev->type == SDL_MOUSEMOTION ? ev->motion.x : ev->button.x;
    y = ev->type == SDL_MOUSEMOTION ? ev->motion.y : ev->button.y;
    row = (x >= r.x && x < r.x + r.w && y >= r.y + 8 && y < r.y + 8 + n * UI_TCM_ROW) ? (y - r.y - 8) / UI_TCM_ROW : -1;
    if (ev->type == SDL_MOUSEMOTION) {
        if (row != ui_tcm_hover && is)
            is->force_refresh = 1;
        ui_tcm_hover = row;
        return x >= r.x && x < r.x + r.w && y >= r.y && y < r.y + r.h;     /* over the menu: the picture below does not see the mouse */
    }
    if (row >= 0 && ev->button.button == SDL_BUTTON_LEFT) {
        int pos = ui_tcm_pos;

        ui_tcm_pos = -1;
        ui_tcm_act(pos, id[row]);
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    ui_tcm_pos = -1;                            /* a click anywhere else closes it (and is not used again) */
    if (is)
        is->force_refresh = 1;
    return 1;
}

'''

# 1. the Tab struct: the PiP window of a tab and the option
edit("""    int resume;                         /* v94b: Tab Options: 1 = a file left part-way offers to go on from there */
} Tab;""",
"""    int resume;                         /* v94b: Tab Options: 1 = a file left part-way offers to go on from there */
    int pip_cont;                       /* v95: Tab Options: 1 = leaving this tab moves it to a PiP window (always off in a new tab) */
    SDL_Window *pip_win;                /* v95: its own picture in picture window (NULL = the picture is in the main window) */
    SDL_Renderer *pip_ren;
    SDL_Texture *pip_tex;
    Uint32 pip_id;
    int pip_auto;                       /* v95: 1 = the PiP was opened by leaving the tab (showing the tab again closes it) */
    const void *pip_is;                 /* v95: what the PiP window drew last: the stream, the picture, its time */
    const void *pip_vp;
    double pip_pts;
    int pip_serial;
    int pip_mx, pip_my, pip_in;         /* v95: the mouse in the PiP window (pip_in: 1 = it is inside) */
    int pip_seeking;                    /* v95: the progress line of the PiP is being dragged */
    int64_t pip_bar_until;              /* v95: the bar of the PiP stays until then (micro-seconds) */
    int64_t pip_drawn;                  /* v95: when the PiP window was last drawn */
    float pip_alpha;                    /* v95: how visible the bar is, 0 to 1 */
} Tab;""", "Tab struct")

# 2. declarations, and the mouse: while the mouse is in a PiP window, the main window's code sees it far away
edit("""static void ui_resume_save(VideoState *is);     /* v94: resume per file */

#define renderer           (cur_tab->renderer)""",
"""static void ui_resume_save(VideoState *is);     /* v94: resume per file */
static void ui_pip_render(Tab *t, int force);   /* v95: picture in picture, one window per tab (the code is in the tab section) */
static void ui_pip_tick(void);
static int  ui_pip_event(SDL_Event *ev);
static void ui_pip_free_window(Tab *t);
static void ui_pip_placeholder(VideoState *is);
static void ui_wm_menu_win(SDL_Window *win);
static SDL_Renderer *ui_ren_swap(SDL_Renderer *r)   /* v95: "renderer" is a macro for the current tab's field, so the field is set here, above the macro */
{
    SDL_Renderer *old = cur_tab->renderer;

    cur_tab->renderer = r;
    return old;
}

/* v95: the mouse position the main window's code reads. While the mouse is in a PiP window it is not over anything of the main
   window (the tab strip would light up under it), so it is reported far away, with no buttons. */
static Uint32 ui_mouse_state(int *x, int *y)
{
    Uint32 b = SDL_GetMouseState(x, y);
    SDL_Window *f = SDL_GetMouseFocus();
    int k;

    if (f)
        for (k = 0; k < UI_TAB_MAX; k++)
            if (ui_tabs[k].used && ui_tabs[k].pip_win == f) {
                if (x)
                    *x = -10000;
                if (y)
                    *y = -10000;
                return 0;
            }
    return b;
}
#define SDL_GetMouseState(x, y) ui_mouse_state(x, y)

#define renderer           (cur_tab->renderer)""", "declarations and mouse")

# 3. the option and its saved setting
edit("#define UI_PB_MAXR  12","#define UI_PB_MAXR  14", "pb maxr")

# 4. the Tab Options rows: a fourth one
edit("""static int ui_tabopt_n(void)    /* how many options of the tab there are (v94b: three) */
{
    return 3;
}""", """static int ui_tabopt_n(void)    /* how many options of the tab there are (v95: four) */
{
    return 4;
}""", "tabopt_n")

edit("""    return i == 2 ? "Resume from last position" : i == 1 ? "Pause when switching to another tab" : "Close tab at end of queue";""",
"""    return i == 3 ? "Continue in PiP when switching tabs" : i == 2 ? "Resume from last position" : i == 1 ? "Pause when switching to another tab" : "Close tab at end of queue";""", "tabopt_name")

edit("""    return i == 2 ? cur_tab->resume : i == 1 ? cur_tab->pause_switch : cur_tab->close_at_end;""",
"""    return i == 3 ? cur_tab->pip_cont : i == 2 ? cur_tab->resume : i == 1 ? cur_tab->pause_switch : cur_tab->close_at_end;""", "tabopt_get")

edit("""static void ui_tabopt_flip(int i)
{
    if (i == 2) {                                   /* v94b: resume from the last position */""",
"""static void ui_tabopt_flip(int i)
{
    if (i == 3) {                                   /* v95: continue in PiP when closing the tab */
        cur_tab->pip_cont = !cur_tab->pip_cont;     /* (not saved: a new tab always starts with it off) */
    } else if (i == 2) {                            /* v94b: resume from the last position */""", "tabopt_flip")

# 5. the main window's picture: the PiP hook and the note in its place
edit("""static void video_display(VideoState *is)
{
    if (!is->width)
        video_open(is);
""", """static void video_display(VideoState *is)
{
    if (cur_tab->pip_win)                       /* v95: the picture of this tab is in its PiP window: it is drawn there */
        ui_pip_render(cur_tab, 0);
    if (!is->width)
        video_open(is);
""", "video_display top")

edit("""            if (is->audio_st && is->show_mode != SHOW_MODE_VIDEO)
                video_audio_display(is);
            else if (is->video_st)
                video_image_display(is);
            is->height = full_h;""", """            if (is->audio_st && is->show_mode != SHOW_MODE_VIDEO)
                video_audio_display(is);
            else if (is->video_st && cur_tab->pip_win)
                ui_pip_placeholder(is);         /* v95: the picture is in its PiP window */
            else if (is->video_st)
                video_image_display(is);
            is->height = full_h;""", "video_display picture")

# 6. events: the PiP windows' events are theirs; their tick; do_exit
edit("""        refresh_loop_wait_event(cur_stream, &event);
        if (ui_apl_event(cur_stream, &event))   /* v54: the playlist chooser comes first */""",
"""        refresh_loop_wait_event(cur_stream, &event);
        if (ui_pip_event(&event))               /* v95: an event of a PiP window */
            continue;
        if (ui_apl_event(cur_stream, &event))   /* v54: the playlist chooser comes first */""", "event_loop route")

edit("""        ui_bg_tick();                           /* v94: the tabs in the background */
        ui_rp_tick(is);                         /* v94b: the resume prompt */""",
"""        ui_pip_tick();                          /* v95: the PiP window of this tab */
        ui_bg_tick();                           /* v94: the tabs in the background */
        ui_rp_tick(is);                         /* v94b: the resume prompt */""", "refresh tick")

edit("""        ui_bg_tick();               /* v94: the tabs in the background */
        ui_mpris_tick(NULL);""", """        ui_pip_tick();              /* v95: a tab on its idle screen has no PiP: it closes */
        ui_bg_tick();               /* v94: the tabs in the background */
        ui_mpris_tick(NULL);""", "idle tick")

edit("""        while (SDL_PollEvent(&ev)) {
            if (ev.type != SDL_QUIT && ui_apl_event(NULL, &ev))     /* v54: the playlist chooser comes first */""",
"""        while (SDL_PollEvent(&ev)) {
            if (ui_pip_event(&ev))                              /* v95: an event of a PiP window */
                continue;
            if (ev.type != SDL_QUIT && ui_apl_event(NULL, &ev))     /* v54: the playlist chooser comes first */""", "idle route")

edit("""    if (renderer)
        SDL_DestroyRenderer(renderer);
    if (cur_tab->window)
        SDL_DestroyWindow(cur_tab->window);
    uninit_opts();""", """    {                                           /* v95: the PiP windows go before the main one */
        int k;

        for (k = 0; k < UI_TAB_MAX; k++)
            if (ui_tabs[k].used)
                ui_pip_free_window(&ui_tabs[k]);
    }
    if (renderer)
        SDL_DestroyRenderer(renderer);
    if (cur_tab->window)
        SDL_DestroyWindow(cur_tab->window);
    uninit_opts();""", "do_exit")

# 7. the PiP code itself, before the tab code that uses it
edit("""static void ui_tab_new(void)                    /* a new tab next to this one, on the idle screen with Open media */
{""", CORE + """static void ui_tab_new(void)                    /* a new tab next to this one, on the idle screen with Open media */
{""", "core block")

edit("""    t->resume = cfg_tab_resume;                 /* v94b */
    p = ui_tab_cur_pos() + 1;""", """    t->resume = cfg_tab_resume;                 /* v94b */
    t->pip_cont = 0;                            /* v95: always off in a new tab */
    ui_pip_reset(t);                            /* v95: the copy above would carry the PiP window of this tab over */
    p = ui_tab_cur_pos() + 1;""", "tab_new")

# 8. closing a tab that is in PiP: the window goes with it; leaving a tab with the option on moves it to PiP
edit("""    Tab *t = &ui_tabs[slot], *keep = cur_tab;
    int p = ui_tab_pos(slot), i;

    cur_tab = t;                                /* the queue and the audio code work on the current tab */
    ui_xf_abort();""", """    Tab *t = &ui_tabs[slot], *keep = cur_tab;
    int p = ui_tab_pos(slot), i;

    if (t->pip_win) {                           /* v95: the PiP goes with its tab */
        ui_pip_pos_save(t);
        ui_pip_free_window(t);
    }
    cur_tab = t;                                /* the queue and the audio code work on the current tab */
    ui_xf_abort();""", "tab_destroy")

edit("""    if (ui_tv_on(is))
        ui_tv_exit(is);
    ui_session_volume = is->audio_volume;
    is->xf_gain = 1.0f;""", """    if (ui_tv_on(is))
        ui_tv_exit(is);
    if (cur_tab->pip_cont && !cur_tab->pip_win && ui_pip_ok(cur_tab)) {     /* v95: Continue in PiP when switching tabs */
        ui_pip_open(cur_tab);
        if (cur_tab->pip_win)
            cur_tab->pip_auto = 1;              /* showing the tab again takes the picture back */
    }
    ui_session_volume = is->audio_volume;
    is->xf_gain = 1.0f;""", "tab_leave pip")

edit("""    cur_tab = ui_tabs[to].used ? &ui_tabs[to] : &ui_tabs[ui_tab_order[0]];
    ui_menu_open = 0;""", """    cur_tab = ui_tabs[to].used ? &ui_tabs[to] : &ui_tabs[ui_tab_order[0]];
    if (cur_tab->pip_win && cur_tab->pip_auto) {    /* v95: a tab that went to PiP by leaving it is shown again: its picture comes back */
        ui_pip_close(cur_tab);
        cur_tab->pip_auto = 0;
    }
    ui_menu_open = 0;""", "tab_apply")

edit("""    if (!is->paused && cur_tab->pause_switch) { /* v94: the option is on: the tab waits, paused, and plays on when it is shown again */""",
"""    if (!is->paused && cur_tab->pause_switch && !cur_tab->pip_win) {    /* v94: the option is on: the tab waits, paused, and plays on when it is shown again (v95: not while it is in PiP) */""", "tab_leave pause")

# 9. the tabs in the background: PiP windows
edit("""    if (is->video_st && !is->paused && !(is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC)) {
        saved = display_disable;
        display_disable = 1;                    /* video_refresh then uses the pictures up on time and draws none */
        video_refresh(is, &remaining);
        display_disable = saved;
    }
}""", """    if (is->video_st && !is->paused && !(is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC)) {
        saved = display_disable;
        display_disable = 1;                    /* video_refresh then uses the pictures up on time and draws none */
        video_refresh(is, &remaining);
        display_disable = saved;
    }
    if (t->pip_win)                             /* v95: the picture it used up last goes to its PiP window */
        ui_pip_render(t, 0);
}""", "bg_run")

edit("""    if (ui_ntabs < 2 || now < next)
        return;
    next = now + 8000;                          /* about 120 rounds a second at most */
    for (i = 0; i < UI_TAB_MAX; i++) {
        t = &ui_tabs[i];
        if (!t->used || t == keep || !t->is)
            continue;""", """    if (ui_ntabs < 2 || now < next)
        return;
    next = now + 8000;                          /* about 120 rounds a second at most */
    for (i = 0; i < UI_TAB_MAX; i++) {
        t = &ui_tabs[i];
        if (!t->used || t == keep)
            continue;
        if (!t->is) {                           /* v95: it went idle (its queue ended): its PiP closes */
            if (t->pip_win)
                ui_pip_close(t);
            continue;
        }""", "bg_tick")

# 10. the strip: room, the icons of a tab, hits
edit("""    int x1 = w - UI_TB_PAD - 3 * UI_TB_BTN - 64;    /* the last 64 px stay empty: the window can still be moved by them (v91: the gear takes a button) */""",
"""    int x1 = w - UI_TB_PAD - 2 * UI_TB_BTN - 64;    /* the last 64 px stay empty: the window can still be moved by them (v95: the whole-window PiP button is gone, the tabs have PiP: gear and full screen are left) */""", "layout x1")

edit("""    L->tw = av_clip(L->avail / FFMAX(ui_ntabs, 1), 72, 190);""",
"""    L->tw = av_clip(L->avail / FFMAX(ui_ntabs, 1), 110, 190);       /* v95: room for the speaker, the title, the PiP sign and the cross */""", "layout tw")

edit("""/* What is at x, y of the strip: 0 = nothing, 1 = a tab, 2 = a tab's close cross, 3 = the + button, 4 = the Home button (v90) (idx = the tab's place) */
static int ui_tabs_hit(int w, int x, int y, int *idx)""", """/* What is at x, y of the strip: 0 = nothing, 1 = a tab, 2 = a tab's close cross, 3 = the + button, 4 = the Home button (v90), 5 = a tab's
   PiP sign, 6 = a tab's speaker (v95) (idx = the tab's place) */
static int ui_tab_zone(int i, int tx, int tw, int x)
{
    Tab *t = &ui_tabs[ui_tab_order[i]];
    int cross = ui_ntabs > 1, px1 = tx + tw - (cross ? 24 : 6);

    if (cross && x >= tx + tw - 24)
        return 2;
    if (ui_tab_pip_show(t) && x >= px1 - 22 && x < px1)
        return 5;
    if (ui_tab_mute_show(t) && x >= tx + 4 && x < tx + 28)
        return 6;
    return 1;
}

static int ui_tabs_hit(int w, int x, int y, int *idx)""", "tabs_hit head")

edit("""                *idx = i;
                return (ui_ntabs > 1 && x >= tx + L.tw - 24) ? 2 : 1;""", """                *idx = i;
                return ui_tab_zone(i, tx, L.tw, x);""", "tabs_hit body")

edit("""        cross = ui_ntabs > 1;
        lx = tx + 10;

        ui_tab_name(ui_tab_order[i], name, sizeof(name));
        {                                       /* v90b: the title in the middle of the tab, the same room on both sides (the cross is at the end) */
            int sp = cross ? 26 : 10;

            ui_fit_text(name, 13, L.tw - 2 * sp);
            lx = tx + (L.tw - ui_text_width(name, 13)) / 2;
        }
        ui_label(lx, cy, name, 13, 235, 235, 235, active ? 240 : 170);""", """        cross = ui_ntabs > 1;
        lx = tx + 10;

        ui_tab_name(ui_tab_order[i], name, sizeof(name));
        {                                       /* v90b: the title in the middle of the tab, the same room on both sides (v95: the speaker and the PiP sign take some) */
            Tab *tt = &ui_tabs[ui_tab_order[i]];
            int pipv = ui_tab_pip_show(tt) && (active || over || tt->pip_win);
            int spkv = ui_tab_mute_show(tt) && (active || over || tt->is->muted || !tt->is->paused);
            int px1 = tx + L.tw - (cross ? 24 : 6), sp = FFMAX(spkv ? 32 : 10, (cross ? 26 : 10) + (pipv ? 22 : 0));

            ui_fit_text(name, 13, L.tw - 2 * sp);
            lx = tx + (L.tw - ui_text_width(name, 13)) / 2;
            ui_label(lx, cy, name, 13, 235, 235, 235, active ? 240 : 170);
            if (spkv) {                         /* v95: the tab's speaker: struck through while the tab is muted, a click mutes it */
                int hk = over && kind == 6;

                if (hk)
                    ui_fan(tx + 16, cy, 11, 0, 6.28318531, 24, 255, 255, 255, 40);
                ui_spk_icon(tx + 16, cy, tt->is->muted, hk ? 255 : tt->is->muted ? 235 : (active || over) ? 190 : 130);
            }
            if (pipv) {                         /* v95: the PiP sign: pink while the tab is in its own window; a click takes it out or brings it back */
                int hp = over && kind == 5, cxp = px1 - 11;

                if (hp)
                    ui_fan(cxp, cy, 11, 0, 6.28318531, 24, 255, 255, 255, 40);
                if (tt->pip_win)
                    ui_pip_glyph(cxp, cy, 0.9, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255),
                                 av_clip(cfg_bar_b + 60, 0, 255), 255);
                else
                    ui_pip_glyph(cxp, cy, 0.9, 245, 245, 245, hp ? 255 : active ? 190 : 150);
            }
        }""", "tabs_draw")

# 11. the title bar: no whole-window PiP button in the tabs layout (the gear moves right, next to full screen)
edit("""/* v88: a tab's card, filled in the current draw color.""", """/* v95: the right-hand buttons: full screen and the gear in the tabs layout (the tabs have their own PiP), PiP, gear and full screen in Classic */
static int ui_tb_nbtn(void)
{
    return cfg_tabs ? 2 : 3;
}

/* Which button is x over (y was checked): 1 = close, 2 = full screen, 3 = the whole-window PiP (Classic only), 4 = the gear */
static int ui_tb_hover_at(int w, int x)
{
    if (x >= UI_TB_PAD && x < UI_TB_PAD + UI_TB_BTN)
        return 1;
    if (x >= w - UI_TB_PAD - UI_TB_BTN && x < w - UI_TB_PAD)
        return 2;
    if (cfg_tabs)
        return (x >= w - UI_TB_PAD - 2 * UI_TB_BTN && x < w - UI_TB_PAD - UI_TB_BTN) ? 4 : 0;
    return (x >= w - UI_TB_PAD - 2 * UI_TB_BTN && x < w - UI_TB_PAD - UI_TB_BTN) ? 3 :
           (x >= w - UI_TB_PAD - 3 * UI_TB_BTN && x < w - UI_TB_PAD - 2 * UI_TB_BTN) ? 4 : 0;
}

/* v88: a tab's card, filled in the current draw color.""", "tb helpers")

edit("""        if (my >= UI_TB_EDGE && my < UI_TB_H)
            ui_tb_hover = (mx >= UI_TB_PAD && mx < UI_TB_PAD + UI_TB_BTN) ? 1 :
                          (mx >= w - UI_TB_PAD - UI_TB_BTN && mx < w - UI_TB_PAD) ? 2 :
                          (mx >= w - UI_TB_PAD - 2 * UI_TB_BTN && mx < w - UI_TB_PAD - UI_TB_BTN) ? 3 :
                          (mx >= w - UI_TB_PAD - 3 * UI_TB_BTN && mx < w - UI_TB_PAD - 2 * UI_TB_BTN) ? 4 : 0;   /* v91: 4 = the gear */""",
"""        if (my >= UI_TB_EDGE && my < UI_TB_H)
            ui_tb_hover = ui_tb_hover_at(w, mx);       /* v91: 4 = the gear (v95: next to full screen in the tabs layout) */""", "titlebar hover")

edit("""        ui_fan(ui_tb_hover == 1 ? cx1 : ui_tb_hover == 4 ? cx2 - 2 * UI_TB_BTN : ui_tb_hover == 3 ? cx2 - UI_TB_BTN : cx2, cy, 12, 0,""",
"""        ui_fan(ui_tb_hover == 1 ? cx1 : ui_tb_hover == 4 ? cx2 - (cfg_tabs ? 1 : 2) * UI_TB_BTN : ui_tb_hover == 3 ? cx2 - UI_TB_BTN : cx2, cy, 12, 0,""", "titlebar fan")

edit("""    ui_icon(UI_IC_GEAR, cx2 - 2 * UI_TB_BTN - 8, cy, 16, 245, 245, 245,""",
"""    ui_icon(UI_IC_GEAR, cx2 - (cfg_tabs ? 1 : 2) * UI_TB_BTN - 8, cy, 16, 245, 245, 245,""", "titlebar gear")

edit("""    {                                           /* picture in picture: a window with a small window in its corner */
        int px = cx2 - UI_TB_BTN;""", """    if (!cfg_tabs) {                            /* picture in picture of the whole window (Classic: v95: in the tabs layout each tab has its own) */
        int px = cx2 - UI_TB_BTN;""", "titlebar pip")

edit("""    if (cfg_tabs) {                             /* v87: the tabs */
        ui_tabs_draw(w, cy);
    } else {""", """    if (cfg_tabs) {                             /* v87: the tabs */
        ui_tabs_draw(w, cy);
        ui_tcm_draw(w);                         /* v95: the right-click menu of a tab */
    } else {""", "titlebar tabs draw")

edit("""    ui_tb_on = 0;
    ui_tb_hover = 0;
    if (!cur_tab->window || cursor_hidden || is_full_screen || ui_grow_on)     /* windowed mode only; hides with the cursor like the seek bar */
        return;""", """    ui_tb_on = 0;
    ui_tb_hover = 0;
    if (!cur_tab->window || cursor_hidden || is_full_screen || ui_grow_on) {   /* windowed mode only; hides with the cursor like the seek bar */
        ui_tcm_pos = -1;
        return;
    }""", "titlebar hidden")

edit("""    if (area->y >= UI_TB_EDGE && area->y < UI_TB_H && area->x >= UI_TB_PAD + UI_TB_BTN && area->x < w - UI_TB_PAD - 3 * UI_TB_BTN) {""",
"""    if (area->y >= UI_TB_EDGE && area->y < UI_TB_H && area->x >= UI_TB_PAD + UI_TB_BTN && area->x < w - UI_TB_PAD - ui_tb_nbtn() * UI_TB_BTN) {""", "hit_test")

# 12. the tab's menu and the drag code, before the keys
edit("""/* Ctrl+T new tab, Ctrl+W close tab, Ctrl+Tab and Ctrl+Shift+Tab switch. Returns 1 if the key was used. */""",
TCM + """/* Ctrl+T new tab, Ctrl+W close tab, Ctrl+Tab and Ctrl+Shift+Tab switch. Returns 1 if the key was used. */""", "tcm block")

# 13. the mouse on the strip
edit("""    if (!ui_tb_on || !cur_tab->window || (ev->type != SDL_MOUSEBUTTONDOWN && ev->type != SDL_MOUSEMOTION))
        return 0;
    SDL_GetWindowSize(cur_tab->window, &w, &h);
    x = ev->type == SDL_MOUSEMOTION ? ev->motion.x : ev->button.x;
    y = ev->type == SDL_MOUSEMOTION ? ev->motion.y : ev->button.y;
    if (y >= UI_TB_EDGE && y < UI_TB_H)
        hover = (x >= UI_TB_PAD && x < UI_TB_PAD + UI_TB_BTN) ? 1 : (x >= w - UI_TB_PAD - UI_TB_BTN && x < w - UI_TB_PAD) ? 2 :
                (x >= w - UI_TB_PAD - 2 * UI_TB_BTN && x < w - UI_TB_PAD - UI_TB_BTN) ? 3 :
                (x >= w - UI_TB_PAD - 3 * UI_TB_BTN && x < w - UI_TB_PAD - 2 * UI_TB_BTN) ? 4 : 0;
    tk = ui_tabs_hit(w, x, y, &ti);             /* v87: 1 = a tab, 2 = its cross, 3 = the + button */
    if (ev->type == SDL_MOUSEMOTION) {
        if ((hover != ui_tb_hover || tk) && is)
            is->force_refresh = 1;
        ui_tb_hover = hover;
        return 0;                               /* the others still see the movement */
    }
    if (tk) {
        if (ev->button.button == SDL_BUTTON_LEFT) {
            if (tk == 3)
                ui_tab_new();
            else if (tk == 4)
                ui_home_go(is);                 /* v90 */
            else if (tk == 2)
                ui_tab_close(ti);
            else
                ui_tab_request(ui_tab_order[ti]);
            return 1;
        }
        if (ev->button.button == SDL_BUTTON_MIDDLE && tk != 3 && tk != 4) {
            ui_tab_close(ti);                   /* middle click closes, like a browser */
            return 1;
        }
    }
    if (ev->button.button == SDL_BUTTON_RIGHT && y < UI_TB_H) {""", """    if (!ui_tb_on || !cur_tab->window || (ev->type != SDL_MOUSEBUTTONDOWN && ev->type != SDL_MOUSEMOTION))
        return 0;
    SDL_GetWindowSize(cur_tab->window, &w, &h);
    x = ev->type == SDL_MOUSEMOTION ? ev->motion.x : ev->button.x;
    y = ev->type == SDL_MOUSEMOTION ? ev->motion.y : ev->button.y;
    if (cfg_tabs && ui_tcm_mouse(is, ev, w))    /* v95: the right-click menu of a tab, while it is open */
        return 1;
    if (y >= UI_TB_EDGE && y < UI_TB_H)
        hover = ui_tb_hover_at(w, x);
    tk = ui_tabs_hit(w, x, y, &ti);             /* v87: 1 = a tab, 2 = its cross, 3 = the + button, 4 = Home, 5 = a tab's PiP sign, 6 = its speaker */
    if (ev->type == SDL_MOUSEMOTION) {
        if ((hover != ui_tb_hover || tk) && is)
            is->force_refresh = 1;
        ui_tb_hover = hover;
        if (!(ev->motion.state & SDL_BUTTON_LMASK)) {
            ui_tdrag = -1;                      /* v95: the button was let go */
            ui_tdrag_on = 0;
        } else if (ui_tdrag >= 0 && cfg_tabs && ui_ntabs > 1) {    /* v95: a tab is dragged: it takes the place under the mouse */
            UiTabLay L;
            int cp = ui_tab_pos(ui_tdrag), to;

            if (!ui_tdrag_on && FFABS(x - ui_tdrag_x0) > 6)
                ui_tdrag_on = 1;
            ui_tabs_layout(w, &L);
            to = av_clip((x - L.x0 + L.scroll) / FFMAX(L.tw, 1), 0, ui_ntabs - 1);
            if (ui_tdrag_on && cp >= 0 && to != cp) {
                while (cp < to) {
                    int s = ui_tab_order[cp];

                    ui_tab_order[cp] = ui_tab_order[cp + 1];
                    ui_tab_order[cp + 1] = s;
                    cp++;
                }
                while (cp > to) {
                    int s = ui_tab_order[cp];

                    ui_tab_order[cp] = ui_tab_order[cp - 1];
                    ui_tab_order[cp - 1] = s;
                    cp--;
                }
                if (is)
                    is->force_refresh = 1;
            }
        }
        return 0;                               /* the others still see the movement */
    }
    ui_tdrag = -1;
    ui_tdrag_on = 0;
    if (tk) {
        if (ev->button.button == SDL_BUTTON_LEFT) {
            if (tk == 3) {
                ui_tab_new();
            } else if (tk == 4) {
                ui_home_go(is);                 /* v90 */
            } else if (tk == 2) {
                ui_tab_close(ti);
            } else if (tk == 5) {               /* v95: the tab's PiP sign */
                ui_pip_toggle_tab(&ui_tabs[ui_tab_order[ti]]);
            } else if (tk == 6) {               /* v95: the tab's speaker */
                Tab *tm = &ui_tabs[ui_tab_order[ti]];

                if (tm->is)
                    tm->is->muted = !tm->is->muted;
            } else {
                ui_tdrag = ui_tab_order[ti];    /* v95: a press on a tab may become a drag */
                ui_tdrag_x0 = x;
                ui_tab_request(ui_tab_order[ti]);
            }
            if (is)
                is->force_refresh = 1;
            return 1;
        }
        if (ev->button.button == SDL_BUTTON_MIDDLE && tk != 3 && tk != 4) {
            ui_tab_close(ti);                   /* middle click closes, like a browser */
            return 1;
        }
        if (ev->button.button == SDL_BUTTON_RIGHT && tk != 3 && tk != 4 && cfg_tabs) {      /* v95: the tab's menu */
            ui_tcm_pos = ti;
            ui_tcm_x = x - 20;
            ui_tcm_hover = -1;
            if (is)
                is->force_refresh = 1;
            return 1;
        }
    }
    if (ev->button.button == SDL_BUTTON_RIGHT && y < UI_TB_H) {""", "titlebar mouse")

# 14. the window manager's menu for any window (the PiP header uses it)
edit("""static void ui_wm_menu(void)
{
    SDL_SysWMinfo info;""", """static void ui_wm_menu_win(SDL_Window *win)     /* v95: the menu of a given window (the main one or a PiP window) */
{
    SDL_SysWMinfo info;""", "wm_menu head")

edit("""    if (!cur_tab->window || !SDL_GetWindowWMInfo(cur_tab->window, &info))
        return;
    if (info.subsystem != SDL_SYSWM_X11) {      /* no window manager menu to ask for: the one thing it would give us here */
        ui_toggle_on_top();
        return;
    }""", """    if (!win || !SDL_GetWindowWMInfo(win, &info))
        return;
    if (info.subsystem != SDL_SYSWM_X11) {      /* no window manager menu to ask for: the one thing it would give us here */
        if (win == cur_tab->window)
            ui_toggle_on_top();
        else
            SDL_SetWindowAlwaysOnTop(win, (SDL_GetWindowFlags(win) & SDL_WINDOW_ALWAYS_ON_TOP) ? SDL_FALSE : SDL_TRUE);
        return;
    }""", "wm_menu body")

edit("""    x_flush(info.info.x11.display);
}

/* Clicks on the two buttons.""", """    x_flush(info.info.x11.display);
}

static void ui_wm_menu(void)
{
    ui_wm_menu_win(cur_tab->window);
}

/* Clicks on the two buttons.""", "wm_menu tail")

if failed:
    sys.exit("v95: %d edit(s) FAILED, nothing was written" % failed)
open(PATH, "w", encoding="utf-8").write(src)
print("v95: %d edits applied to %s" % (edits, PATH))
