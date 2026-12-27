#!/usr/bin/env python3
"""v110g: the music screen in a grid tile takes the mouse (buttons, seek, volume, lyrics).
Needs v110f. Run from ~/build/ffmpeg-6.1.1."""
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8", errors="surrogateescape").read()


def patch(label, old, new):
    global src
    n = src.count(old)
    if n != 1:
        sys.exit("FAILED: %s (found %d times). Nothing was written." % (label, n))
    src = src.replace(old, new)
    print("ok:", label)


if "ui_tg_over" in src:
    sys.exit("Already applied")
if "ui_tg_slack" not in src:
    sys.exit("FAILED: apply v110f first. Nothing was written.")

patch("hover flag", "static void ui_ms_draw(VideoState *is);\n",
      "static void ui_ms_draw(VideoState *is);\nstatic int ui_tg_over;                          /* v110g: the tile being drawn has the mouse */\n")

patch("volume bar in a tile", "want = !ui_ms_tile && room >= 24 && few < 2 && now < vol_until;",
      "want = room >= 24 && few < 2 && (ui_ms_tile ? ui_tg_over && (hov || ui_ms_drag == 2) : now < vol_until);")
patch("volume timer", "        if (hov || ui_ms_drag == 2)\n            vol_until = now + 900000;\n",
      "        if (!ui_ms_tile && (hov || ui_ms_drag == 2))\n            vol_until = now + 900000;\n")
patch("volume ease", "ui_ms_u += (want - ui_ms_u) * (1.0 - exp(-av_clipd((now - t_prev) / 1e6, 0, 0.1) * 16.0));",
      "ui_ms_u += (want - ui_ms_u) * (ui_ms_tile ? 0.25 : 1.0 - exp(-av_clipd((now - t_prev) / 1e6, 0, 0.1) * 16.0));")

patch("tile state", "static int ui_tg_music(int slot, const SDL_Rect *pic)\n{\n", """/* v110g: where each song tile's controls were drawn, in the music screen's own size */
static struct { int live, vw, vh, vwid; SDL_Rect pic, bt[7], sk, wv, vl, cov; double u; } ui_tg_mv[UI_TAB_MAX];
static UiTgLy ui_tg_lys[UI_TAB_MAX];

static int ui_tg_ms_over(int slot, SDL_Point p)
{
    return slot >= 0 && ui_tg_mv[slot].live && ui_tabs[slot].is && p.y >= UI_TG_TOP &&
           SDL_PointInRect(&p, &ui_tg_mv[slot].pic) && (ui_tg_focus < 0 || ui_tg_focus == slot);
}

static int ui_tg_music(int slot, const SDL_Rect *pic)
{
""")
patch("lyrics store", "    static UiTgLy ly[UI_TAB_MAX];\n", "")
src = src.replace("ui_tg_ly_swap(&ly[slot]);", "ui_tg_ly_swap(&ui_tg_lys[slot]);")
patch("save hover y", "hx = ui_hov_x, ink = ui_ink_dark,", "hx = ui_hov_x, hy = ui_hov_y, vwid = ui_ms_vw, ink = ui_ink_dark,")
patch("tile hover", """    ui_ms_u = 0.0;
    ui_hov_x = -1;                                  /* the buttons in a tile are picture only */
""", """    ui_ms_u = ui_tg_mv[slot].u;
    ui_hov_x = ui_hov_y = -1;
    {
        SDL_Point p;

        SDL_GetMouseState(&p.x, &p.y);
        ui_tg_over = SDL_GetMouseFocus() == keep->window && p.y >= UI_TG_TOP && SDL_PointInRect(&p, pic) &&
                     (ui_tg_focus < 0 || ui_tg_focus == slot);
        if (ui_tg_over) {
            ui_hov_x = (p.x - pic->x) * vw / pic->w;
            ui_hov_y = (p.y - pic->y) * vh / pic->h;
        }
    }
""")
patch("remember the controls", """    ui_ms_tile = 0;
    ui_ms_seek_t = seek_t;
""", """    ui_tg_mv[slot].live = 1;
    ui_tg_mv[slot].pic = *pic;
    ui_tg_mv[slot].vw = vw;
    ui_tg_mv[slot].vh = vh;
    ui_tg_mv[slot].vwid = ui_ms_vw;
    ui_tg_mv[slot].u = ui_ms_u;
    ui_tg_mv[slot].sk = ui_ms_sk;
    ui_tg_mv[slot].wv = ui_ms_wv;
    ui_tg_mv[slot].vl = ui_ms_vl;
    ui_tg_mv[slot].cov = ui_ms_cov;
    memcpy(ui_tg_mv[slot].bt, ui_ms_bt, sizeof(ui_ms_bt));
    ui_tg_over = 0;
    ui_hov_y = hy;
    ui_ms_vw = vwid;
    ui_ms_tile = 0;
    ui_ms_seek_t = seek_t;
""")

patch("input", "static int ui_tg_event(VideoState *is, SDL_Event *e)\n{\n    int i, mouse", """/* v110g: hand a mouse press, move, release (ev) or a wheel step (dy) to a song tile, as its own tab */
static int ui_tg_ms_send(int slot, const SDL_Event *ev, double dy)
{
    Tab *t = &ui_tabs[slot], *keep = cur_tab;
    VideoState *is = t->is;
    SDL_Rect sk = ui_ms_sk, wv = ui_ms_wv, vl = ui_ms_vl, cov = ui_ms_cov, bt[7];
    double u = ui_ms_u, f = ui_ms_f, seek_f = ui_ms_seek_f;
    int64_t seek_t = ui_ms_seek_t;
    int iw, ih, vwid = ui_ms_vw, on = ui_ms_on, ox = ui_ms_ox, oy = ui_ms_oy, done = 0;

    if (!is || !ui_tg_mv[slot].live)
        return 0;
    memcpy(bt, ui_ms_bt, sizeof(bt));
    cur_tab = t;
    if (t != keep)
        ui_tg_ly_swap(&ui_tg_lys[slot]);
    iw = is->width;
    ih = is->height;
    is->width = ui_tg_mv[slot].vw;
    is->height = ui_tg_mv[slot].vh;
    ui_ms_sk = ui_tg_mv[slot].sk;
    ui_ms_wv = ui_tg_mv[slot].wv;
    ui_ms_vl = ui_tg_mv[slot].vl;
    ui_ms_cov = ui_tg_mv[slot].cov;
    memcpy(ui_ms_bt, ui_tg_mv[slot].bt, sizeof(bt));
    ui_ms_u = ui_tg_mv[slot].u;
    ui_ms_vw = ui_tg_mv[slot].vwid;
    ui_ms_on = 1;
    ui_ms_f = (double)ui_tg_mv[slot].pic.w / ui_tg_mv[slot].vw;
    ui_ms_ox = ui_tg_mv[slot].pic.x;
    ui_ms_oy = ui_tg_mv[slot].pic.y;
    if (ev) {
        SDL_Event m = *ev;
        int *x = m.type == SDL_MOUSEMOTION ? &m.motion.x : &m.button.x;
        int *y = m.type == SDL_MOUSEMOTION ? &m.motion.y : &m.button.y;

        *x = (int)((*x - ui_ms_ox) / ui_ms_f);
        *y = (int)((*y - ui_ms_oy) / ui_ms_f);
        done = ui_ms_mouse1(is, &m);
    } else {
        done = ui_ms_wheel(is, dy);
    }
    is->width = iw;
    is->height = ih;
    if (t != keep)
        ui_tg_ly_swap(&ui_tg_lys[slot]);
    cur_tab = keep;
    ui_ms_sk = sk; ui_ms_wv = wv; ui_ms_vl = vl; ui_ms_cov = cov;
    memcpy(ui_ms_bt, bt, sizeof(bt));
    ui_ms_u = u;
    ui_ms_vw = vwid;
    ui_ms_on = on;
    ui_ms_f = f;
    ui_ms_ox = ox;
    ui_ms_oy = oy;
    ui_ms_seek_t = seek_t;
    ui_ms_seek_f = seek_f;
    return done;
}

/* a left press on a song tile: previous, next and queue first, then the music screen's own controls */
static int ui_tg_ms_press(int slot, SDL_Point p, const SDL_Event *e)
{
    Tab *t = &ui_tabs[slot], *keep = cur_tab;
    double f;
    SDL_Point v;

    if (!ui_tg_ms_over(slot, p))
        return 0;
    f = (double)ui_tg_mv[slot].pic.w / ui_tg_mv[slot].vw;
    v.x = (int)((p.x - ui_tg_mv[slot].pic.x) / f);
    v.y = (int)((p.y - ui_tg_mv[slot].pic.y) / f);
    if (SDL_PointInRect(&v, &ui_tg_mv[slot].bt[0]) || SDL_PointInRect(&v, &ui_tg_mv[slot].bt[2])) {
        int dir = SDL_PointInRect(&v, &ui_tg_mv[slot].bt[2]) ? 1 : -1;

        cur_tab = t;
        if (ui_step_ok(dir)) {
            ui_user_skip = 1;
            q_step = dir;
            if (t == keep)
                ui_end_current(t->is);
            else
                ui_bg_next(t);                  /* a background tab opens its next item itself */
        }
        cur_tab = keep;
        return 1;
    }
    if (SDL_PointInRect(&v, &ui_tg_mv[slot].bt[4])) {   /* the queue lives on the tab's own screen */
        ui_tg_close();
        ui_tab_request(slot);
        return 1;
    }
    if (!ui_tg_ms_send(slot, e, 0))
        return 0;
    if (ui_ms_drag) {                           /* seek line, waveform or volume bar held */
        ui_tg_drag.kind = 6;
        ui_tg_drag.slot = slot;
    }
    return 1;
}

static int ui_tg_event(VideoState *is, SDL_Event *e)
{
    int i, mouse""")

patch("wheel", "        SDL_GetMouseState(&mx, &my);\n        {\n            SDL_Point p = { mx, my };\n\n", """        SDL_GetMouseState(&mx, &my);
        {
            SDL_Point p = { mx, my };
            double ay = e->wheel.y;

#if SDL_VERSION_ATLEAST(2, 0, 18)
            ay = e->wheel.preciseY;
#endif
            if (e->wheel.direction == SDL_MOUSEWHEEL_FLIPPED)
                ay = -ay;
            for (i = 0; i < ui_tg_nhit; i++)        /* v110g: lyrics and volume in a song tile */
                if (ui_tg_ms_over(ui_tg_hit[i].slot, p) && ui_tg_ms_send(ui_tg_hit[i].slot, NULL, ay)) {
                    if (is)
                        is->force_refresh = 1;
                    return 1;
                }

""")
patch("held slider", "            if (ui_tg_drag.kind >= 4) {             /* v110b5: a held seek bar or volume slider */\n", """            if (ui_tg_drag.kind == 6) {             /* v110g: held inside a song tile */
                SDL_Event m = *e;

                if (up) {
                    ui_ms_drag = 0;
                    ui_tg_drag_end();
                } else if (e->type == SDL_MOUSEMOTION) {
                    ui_tg_ms_send(ui_tg_drag.slot, &m, 0);
                }
            } else if (ui_tg_drag.kind >= 4) {      /* v110b5: a held seek bar or volume slider */
""")
patch("press", "                } else {                            /* it opens on release, unless it is dragged */\n",
      "                } else if (slot >= 0 && ui_tg_ms_press(slot, p, e)) {      /* v110g */\n                    ;\n"
      "                } else {                            /* it opens on release, unless it is dragged */\n")
patch("forget old places", "    prev = now;\n    ui_tg_nhit = 0;\n", "    prev = now;\n    ui_tg_nhit = 0;\n    for (int k = 0; k < UI_TAB_MAX; k++)\n        ui_tg_mv[k].live = 0;\n")

open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("Done: v110g")
