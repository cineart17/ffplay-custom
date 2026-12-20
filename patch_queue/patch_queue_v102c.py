#!/usr/bin/env python3
# patch_queue_v102c.py - on top of v102b.
#   1. Every list row of the menus and panels nudges under the mouse, as Preferences and the sliders already did: the
#      popup menu, the queue panel (items, Add to queue, the Queue options strip and its rows), the menu of a queue item, the
#      rows of the Playback panel, the tile menu, the View popup and the tab menu.
#   2. New icons: a plus before "Add to queue..." and an icon before each row of the tile menu.
# Run in ~/build:  python3 patch_queue_v102c.py     (a second run changes nothing)
import os, sys

SRC = os.path.expanduser("~/build/ffmpeg-6.1.1/fftools/ffplay.c")
text = open(SRC, encoding="utf-8").read()
failed = 0

def edit(label, old, new):
    """Replace old by new once. Already applied: skipped. Anything else: FAILED."""
    global text, failed
    n = text.count(old)
    if text.count(new) == 1:
        print("already  ", label)
    elif n == 1:
        text = text.replace(old, new)
        print("ok       ", label)
    else:
        print("FAILED   ", label, "(found %d times)" % n)
        failed += 1

edit('nudge helper',
r'''#define UI_PREF_NUDGE 6                 /* v47: how far the title of the row under the mouse moves from its margin */
''',
r'''#define UI_PREF_NUDGE 6                 /* v47: how far the title of the row under the mouse moves from its margin */

/* v102c: the nudge every list row has under the mouse: its icon and name move UI_PREF_NUDGE px to the right and back, eased
   (Preferences and the sliders of the Playback panel have had it since v47). Each list keeps one number (0 to 1) for each row. */
static int ui_nud_anim = 0;                     /* 1 = a row is still moving: the picture is drawn again (see ui_menu_tick) */

static double ui_nud_dt(int64_t *last)          /* seconds since this list was drawn before (every list keeps its own time) */
{
    int64_t now = av_gettime_relative();
    double dt = (*last && now - *last <= 100000) ? (now - *last) / 1000000.0 : 0.016;

    *last = now;
    return dt;
}

static int ui_nudge(double *v, int hot, double dt)      /* how many pixels this row has moved now */
{
    int moving = 0;
    double e = ui_pop_step(v, hot, dt, &moving);

    if (moving)
        ui_nud_anim = 1;
    return (int)(UI_PREF_NUDGE * e + 0.5);
}
''')

edit('redraw while a row nudges',
r'''    if (ui_q_open && ui_q_off != 0.0)
        is->force_refresh = 1;                  /* the queue list is still gliding */
''',
r'''    if (ui_q_open && ui_q_off != 0.0)
        is->force_refresh = 1;                  /* the queue list is still gliding */
    if (ui_nud_anim) {
        ui_nud_anim = 0;
        is->force_refresh = 1;                  /* v102c: a row is still nudging (the drawing sets it again if so) */
    }
''')

edit('menu: state',
r'''    static int was_shown = 0;
    int ww, wh, i, pad, cy, lit, shown = ui_menu_open && !ui_idle;
    double k;
''',
r'''    static int was_shown = 0;
    static int64_t nud_t = 0;                   /* v102c: the nudge of the rows */
    static double nud_v[UI_MENU_ITEMS];
    int ww, wh, i, pad, cy, lit, shown = ui_menu_open && !ui_idle;
    double k, dt;
''')

edit('menu: time',
r'''    /* The popup gets a glass card around its rows. The idle screen has no card at all. */
''',
r'''    dt = ui_nud_dt(&nud_t);
    /* The popup gets a glass card around its rows. The idle screen has no card at all. */
''')

edit('menu: row nudge',
r'''        int id = ui_menu_id[i];                 /* v87: which row this position is */
''',
r'''        int id = ui_menu_id[i];                 /* v87: which row this position is */
        int nud = ui_nudge(&nud_v[id], id == ui_menu_hover, dt);        /* v102c */
''')

edit('menu: icon',
r'''            ui_icon(icons[id], row.x + 28 + (int)((1.0 - k) * 10), cy, 20, 240, 240, 240, (int)((lit ? 255 : 190) * k));''',
r'''            ui_icon(icons[id], row.x + 28 + nud + (int)((1.0 - k) * 10), cy, 20, 240, 240, 240, (int)((lit ? 255 : 190) * k));''')

edit('menu: name',
r'''        ui_label(row.x + 28 + UI_MENU_ICW + (int)((1.0 - k) * 10), cy, ui_menu_text(id), 22, 240, 240, 240,''',
r'''        ui_label(row.x + 28 + UI_MENU_ICW + nud + (int)((1.0 - k) * 10), cy, ui_menu_text(id), 22, 240, 240, 240,''')

edit('queue: state',
r'''    int64_t now = av_gettime_relative();
    double cur = 0, c;

    if (ui_q_reveal) {''',
r'''    int64_t now = av_gettime_relative();
    double cur = 0, c;
    static double nud_v[24], nud_s = 0.0, nud_a = 0.0;  /* v102c: the nudge of the rows, of the strip and of "Add to queue..." */
    static int64_t nud_t = 0;
    double dt = ui_nud_dt(&nud_t);
    int nud;

    if (ui_q_reveal) {''')

edit('queue: Add to queue...',
r'''    ui_label(p.x + 20, cy, "Add to queue...", 20, 240, 240, 240, hk == UI_Q_ADD ? 255 : 210);
''',
r'''    nud = ui_nudge(&nud_a, hk == UI_Q_ADD, dt);                 /* v102c: a plus before it, and the nudge */
    ui_icon(UI_IC_PLUS, p.x + 20 + nud, cy, 18, 240, 240, 240, hk == UI_Q_ADD ? 255 : 190);
    ui_label(p.x + 20 + UI_Q_ICON + nud, cy, "Add to queue...", 20, 240, 240, 240, hk == UI_Q_ADD ? 255 : 210);
''')

edit('queue: strip',
r'''    ui_icon(ui_q_opts ? UI_IC_CHEV_L : UI_IC_GEAR, p.x + 20, cy, 16, 240, 240, 240, hk == UI_Q_OPENOPT ? 255 : 175);
    ui_label(p.x + 20 + UI_Q_ICON, cy, ui_q_opts ? "Back to queue" : "Queue options", 18, 240, 240, 240,
             hk == UI_Q_OPENOPT ? 255 : 205);
''',
r'''    nud = ui_nudge(&nud_s, hk == UI_Q_OPENOPT, dt);             /* v102c */
    ui_icon(ui_q_opts ? UI_IC_CHEV_L : UI_IC_GEAR, p.x + 20 + nud, cy, 16, 240, 240, 240, hk == UI_Q_OPENOPT ? 255 : 175);
    ui_label(p.x + 20 + UI_Q_ICON + nud, cy, ui_q_opts ? "Back to queue" : "Queue options", 18, 240, 240, 240,
             hk == UI_Q_OPENOPT ? 255 : 205);
''')

edit('queue: rows nudge',
r'''        ui_fit_text(name, 18, max_w - UI_Q_ICON - (marker ? 28 : 0));
        if (item == q_pos || item == ui_q_drag) {
            ui_icon(ui_tv_path_is_audio(q_items[item]) ? UI_IC_MUSIC : UI_IC_VIDEO, p.x + 20 + (int)((1.0 - ui_fade) * 12), cy, 16,
                    av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255), av_clip(cfg_bar_b + 40, 0, 255), 255);
            ui_label(p.x + 20 + UI_Q_ICON + (int)((1.0 - ui_fade) * 12), cy, name, 18, av_clip(cfg_bar_r + 40, 0, 255),
                     av_clip(cfg_bar_g + 40, 0, 255), av_clip(cfg_bar_b + 40, 0, 255), 255);
        } else {
            ui_icon(ui_tv_path_is_audio(q_items[item]) ? UI_IC_MUSIC : UI_IC_VIDEO, p.x + 20 + (int)((1.0 - ui_fade) * 12), cy, 16,
                    240, 240, 240, lit ? 230 : 150);
            ui_label(p.x + 20 + UI_Q_ICON + (int)((1.0 - ui_fade) * 12), cy, name, 18, 240, 240, 240, lit ? 255 : 205);
        }
''',
r'''        nud = ui_nudge(&nud_v[i + 1], lit, dt);                 /* v102c: the row under the mouse nudges */
        ui_fit_text(name, 18, max_w - UI_Q_ICON - (marker ? 28 : 0));
        if (item == q_pos || item == ui_q_drag) {
            ui_icon(ui_tv_path_is_audio(q_items[item]) ? UI_IC_MUSIC : UI_IC_VIDEO, p.x + 20 + nud + (int)((1.0 - ui_fade) * 12), cy, 16,
                    av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255), av_clip(cfg_bar_b + 40, 0, 255), 255);
            ui_label(p.x + 20 + UI_Q_ICON + nud + (int)((1.0 - ui_fade) * 12), cy, name, 18, av_clip(cfg_bar_r + 40, 0, 255),
                     av_clip(cfg_bar_g + 40, 0, 255), av_clip(cfg_bar_b + 40, 0, 255), 255);
        } else {
            ui_icon(ui_tv_path_is_audio(q_items[item]) ? UI_IC_MUSIC : UI_IC_VIDEO, p.x + 20 + nud + (int)((1.0 - ui_fade) * 12), cy, 16,
                    240, 240, 240, lit ? 230 : 150);
            ui_label(p.x + 20 + UI_Q_ICON + nud + (int)((1.0 - ui_fade) * 12), cy, name, 18, 240, 240, 240, lit ? 255 : 205);
        }
''')

edit('queue: options rows nudge',
r'''            lit = hk == UI_Q_OPT && ui_q_hover_idx == i;
            ui_icon(ui_q_opt_icon[i], p.x + 20 + (int)((1.0 - ui_fade) * 12), cy, 18, 240, 240, 240, lit ? 255 : 190);
            ui_label(p.x + 20 + UI_Q_ICON + (int)((1.0 - ui_fade) * 12), cy, ui_q_opt_name[i], 18, 240, 240, 240, lit ? 255 : 205);
''',
r'''            lit = hk == UI_Q_OPT && ui_q_hover_idx == i;
            nud = ui_nudge(&nud_v[i + 1], lit, dt);             /* v102c */
            ui_icon(ui_q_opt_icon[i], p.x + 20 + nud + (int)((1.0 - ui_fade) * 12), cy, 18, 240, 240, 240, lit ? 255 : 190);
            ui_label(p.x + 20 + UI_Q_ICON + nud + (int)((1.0 - ui_fade) * 12), cy, ui_q_opt_name[i], 18, 240, 240, 240, lit ? 255 : 205);
''')

edit('item menu: state',
r'''    SDL_Rect r = ui_ctx_rect(ww, wh);
    int i, row_y;
''',
r'''    SDL_Rect r = ui_ctx_rect(ww, wh);
    int i, row_y;
    static double nud_v[UI_CTX_N];              /* v102c: the nudge of the rows */
    static int64_t nud_t = 0;
    double dt = ui_nud_dt(&nud_t);
''')

edit('item menu: row',
r'''        int act = ui_ctx_order[i];              /* v102b: which action this row is (ui_ctx_hover holds an action) */
''',
r'''        int act = ui_ctx_order[i];              /* v102b: which action this row is (ui_ctx_hover holds an action) */
        int nud = ui_nudge(&nud_v[i], act == ui_ctx_hover, dt);         /* v102c */
''')

edit('item menu: icon',
r'''                r.x + 28, row_y + UI_CTX_ROW / 2, 18, 240, 240, 240, act == ui_ctx_hover ? 255 : 190);''',
r'''                r.x + 28 + nud, row_y + UI_CTX_ROW / 2, 18, 240, 240, 240, act == ui_ctx_hover ? 255 : 190);''')

edit('item menu: name',
r'''        ui_label(r.x + 28 + UI_MENU_ICW, row_y + UI_CTX_ROW / 2, ui_ctx_label(act), 20, 240, 240, 240,''',
r'''        ui_label(r.x + 28 + UI_MENU_ICW + nud, row_y + UI_CTX_ROW / 2, ui_ctx_label(act), 20, 240, 240, 240,''')

edit('Playback panel: state',
r'''    SDL_Rect p = ui_info_rect(ww, wh, 1), r, sep;
    UiPbRow rows[UI_PB_MAXR];
    static int64_t last = 0;
    int n = ui_pb_rows(rows), i, mx, my, hot;
''',
r'''    SDL_Rect p = ui_info_rect(ww, wh, 1), r, sep;
    UiPbRow rows[UI_PB_MAXR];
    static int64_t last = 0;
    static double nud_v[UI_PB_MAXR];            /* v102c: the nudge of the rows */
    int n = ui_pb_rows(rows), i, mx, my, hot, nud;
''')

edit('Playback panel: rows nudge',
r'''        hot = mx >= r.x && mx < r.x + r.w && my >= r.y && my < r.y + r.h;
        switch (rows[i].type) {
        case UI_PB_SPEED:
        case UI_PB_XF:
        case UI_PB_SLEEP:
            ui_pb_slider(&p, &r, rows[i].idx, hot, dt);''',
r'''        hot = mx >= r.x && mx < r.x + r.w && my >= r.y && my < r.y + r.h;
        nud = 0;                                /* v102c: the name of the row under the mouse nudges, as everywhere */
        switch (rows[i].type) {
        case UI_PB_SPEED:                       /* (the sliders do it themselves) */
        case UI_PB_XF:
        case UI_PB_SLEEP:
        case UI_PB_STSIZE:
        case UI_PB_TRANSPORT:
        case UI_PB_TABHEAD:
        case UI_PB_EQPRE:
        case UI_PB_EQBANDS:
            break;
        default:
            nud = ui_nudge(&nud_v[i], hot, dt);
            break;
        }
        r.x += nud;                             /* what starts at the left edge moves, what sits at the right edge stays */
        r.w -= nud;
        switch (rows[i].type) {
        case UI_PB_SPEED:
        case UI_PB_XF:
        case UI_PB_SLEEP:
            ui_pb_slider(&p, &r, rows[i].idx, hot, dt);''')

edit('tile menu: icons',
r'''static const char * const ui_tvc_label[5] = { "Play", "Play next", "Add to queue", "Remove from queue", "Add to playlist" };
''',
r'''static const char * const ui_tvc_label[5] = { "Play", "Play next", "Add to queue", "Remove from queue", "Add to playlist" };
static const int ui_tvc_icon[5] = { UI_IC_T_PLAY, UI_IC_T_NEXT, UI_IC_PLUS, UI_IC_TRASH, UI_IC_PLAYLIST };    /* v102c */
''')

edit('tile menu: room for the icon',
r'''    r.w = w + 56;
    r.h = ui_tvc_n * UI_TVC_ROW + 16;''',
r'''    r.w = w + 56 + UI_Q_ICW + UI_PREF_NUDGE;      /* v102c: room for the icon and the nudge */
    r.h = ui_tvc_n * UI_TVC_ROW + 16;''')

edit('tile menu: state',
r'''    SDL_Rect r = ui_tvc_rect(is->width, is->height);
    int i, ry;
''',
r'''    SDL_Rect r = ui_tvc_rect(is->width, is->height);
    int i, ry, nud;
    static double nud_v[5];                     /* v102c: the nudge of the rows */
    static int64_t nud_t = 0;
    double dt = ui_nud_dt(&nud_t);
''')

edit('tile menu: icon and nudge',
r'''        ui_label(r.x + 30, ry + UI_TVC_ROW / 2, ui_tvc_label[ui_tvc_act[i]], 18, 240, 240, 240, i == ui_tvc_hover ? 255 : 205);
''',
r'''        nud = ui_nudge(&nud_v[i], i == ui_tvc_hover, dt);
        ui_icon(ui_tvc_icon[ui_tvc_act[i]], r.x + 30 + nud, ry + UI_TVC_ROW / 2, 18, 240, 240, 240, i == ui_tvc_hover ? 255 : 190);
        ui_label(r.x + 30 + UI_Q_ICW + nud, ry + UI_TVC_ROW / 2, ui_tvc_label[ui_tvc_act[i]], 18, 240, 240, 240, i == ui_tvc_hover ? 255 : 205);
''')

edit('view popup: state',
r'''    SDL_Rect r = ui_tvp_rect(is->width, is->height);
    int i, ry, tr, tg, tb;
''',
r'''    SDL_Rect r = ui_tvp_rect(is->width, is->height);
    int i, ry, tr, tg, tb, nud;
    static double nud_v[2];                     /* v102c: the nudge of the rows */
    static int64_t nud_t = 0;
    double dt = ui_nud_dt(&nud_t);
''')

edit('view popup: nudge',
r'''        ui_icon(i ? UI_IC_LIST : UI_IC_GRID, r.x + 30, ry + UI_TVP_ROW / 2, 18, 240, 240, 240, hot || on ? 255 : 190);
        ui_label(r.x + 58, ry + UI_TVP_ROW / 2, ui_tvp_label[i], 18, 240, 240, 240, hot ? 255 : on ? 235 : 190);
''',
r'''        nud = ui_nudge(&nud_v[i], hot, dt);
        ui_icon(i ? UI_IC_LIST : UI_IC_GRID, r.x + 30 + nud, ry + UI_TVP_ROW / 2, 18, 240, 240, 240, hot || on ? 255 : 190);
        ui_label(r.x + 58 + nud, ry + UI_TVP_ROW / 2, ui_tvp_label[i], 18, 240, 240, 240, hot ? 255 : on ? 235 : 190);
''')

edit('tab menu: state',
r'''    int id[8], n, i, mx, my;
    double f;
    SDL_Rect r;
    Tab *t;

    if (ui_tcm_pos < 0)''',
r'''    int id[8], n, i, mx, my;
    double f, dt;
    static double nud_v[8];                     /* v102c: the nudge of the rows */
    static int64_t nud_t = 0;
    SDL_Rect r;
    Tab *t;

    if (ui_tcm_pos < 0)''')

edit('tab menu: time',
r'''    SDL_GetMouseState(&mx, &my);
    ui_tcm_hover = ui_tcm_row_at(&r, id, n, mx, my);
    f = ui_tcm_vis(&r, mx, my);
''',
r'''    SDL_GetMouseState(&mx, &my);
    dt = ui_nud_dt(&nud_t);
    ui_tcm_hover = ui_tcm_row_at(&r, id, n, mx, my);
    f = ui_tcm_vis(&r, mx, my);
''')

edit('tab menu: row',
r'''ic, x0 = r.x + 20 + (on ? 2 : 0);''',
r'''ic, nud = ui_nudge(&nud_v[i], on, dt), x0 = r.x + 20 + nud;       /* v102c: the same nudge as the other lists */''')

edit('tab menu: name',
r'''        ui_label(r.x + 54 + (on ? 2 : 0), cy, ui_tcm_label(ui_tcm_pos, id[i]), 16,''',
r'''        ui_label(r.x + 54 + nud, cy, ui_tcm_label(ui_tcm_pos, id[i]), 16,''')


if failed:
    print("FAILED: %d edit(s) did not apply, ffplay.c was not changed" % failed)
    sys.exit(1)
open(SRC, "w", encoding="utf-8").write(text)
print("v102c done")
