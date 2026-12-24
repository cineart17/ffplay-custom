#!/usr/bin/env python3
"""v105f (needs v105e): the sideways swipe follows the fingers. The card under the mouse slides off and shows
the one you are going to; a short swipe springs back, a long or fast one goes through.
Run inside ~/build/ffmpeg-6.1.1."""
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
if "ui_sw_wheel(" in src:
    sys.exit("Already applied")
if "ui_swipe(" not in src:
    sys.exit("v105f NOT applied: apply v105e first, nothing written")
fail = []

def edit(label, old, new):
    global src
    n = src.count(old)
    if n != 1:
        fail.append("%s: found %d times" % (label, n))
        return
    src = src.replace(old, new, 1)

def cut(label, start, end, new):
    """replace everything from start up to (not including) end"""
    global src
    a = src.find(start)
    b = src.find(end, a + 1) if a >= 0 else -1
    if src.count(start) != 1 or b < 0:
        fail.append("%s: not found" % label)
        return
    src = src[:a] + new + src[b:]

MODULE = r'''/* ----- v105f: the swipe that follows the fingers -----
   When a swipe starts over a card, a copy of that card is kept, the panel goes to where the swipe leads, and the copy
   is drawn on top, moved by the fingers. Letting go either finishes the move or brings the copy back (and the panel with
   it). SDL does not say when the fingers are lifted, so a short pause counts as letting go. */
#define UI_SW_PX      55.0          /* pixels the card moves for one step of the wheel */
#define UI_SW_PART    0.40          /* dragged this far across the card: it goes */
#define UI_SW_FAR     220.0         /* but never more than this many pixels, for the wide cards */
#define UI_SW_FLICK   700.0         /* or this fast (pixels a second) */
#define UI_SW_LIFT    150000        /* microseconds without movement = the fingers are off */

enum { UI_SW_NONE, UI_SW_GRAB, UI_SW_DRAG, UI_SW_SETTLE };

static struct {
    int phase, kind, dir;           /* dir: -1 = back (the card goes right), 1 = on (it goes left) */
    double dx, tgt, v;              /* where the card is, where it settles, its speed */
    SDL_Rect r;                     /* the card as it was */
    SDL_Texture *tex;               /* its picture */
    int64_t last, frame;
    Uint32 stamp;
    void *tab;
    int ww, wh;
    /* what to put back if the swipe is given up */
    int q_open, q_opts, q_scroll, info_open, info_mode, prefs_open, cat, sub, ps_cur, ps_focus;
    int pk_hi, pk_cur, pk_touched, pk_search;
    double pg_off, pg_tgt, pk_sc, pk_goal;
    char ps_q[UI_PS_MAX + 1];
    char pk_filter[sizeof(ui_pk_filter)];
} ui_sw;

static int ui_sw_busy(void)
{
    return ui_sw.phase != UI_SW_NONE;
}

/* the settings page before (-1) or after (1) the one shown; -1 if there is none */
static int ui_sw_cat(const SDL_Rect *p, int step)
{
    int c;

    for (c = ui_prefs_cat + step; c >= 0 && c < SC_N; c += step)
        if (ui_cat_rect(p, c).w)
            return c;
    return -1;
}

static int ui_sw_can(int kind, const SDL_Rect *p, int dir)
{
    if (kind == UI_SW_PANEL)
        return dir < 0;             /* the queue and the other panels only go back */
    if (kind == UI_SW_PICKER)
        return !ui_pk_cm_open && !ui_pk_loc_on && ui_pk_hi + dir >= 0 && ui_pk_hi + dir < ui_pk_hn;
    if (ui_pref_sub >= 0 || ui_ps_q[0])
        return dir < 0;
    return dir < 0 || ui_sw_cat(p, 1) >= 0;
}

static void ui_sw_save(void)
{
    ui_sw.q_open = ui_q_open, ui_sw.q_opts = ui_q_opts, ui_sw.q_scroll = ui_q_scroll;
    ui_sw.info_open = ui_info_open, ui_sw.info_mode = ui_info_mode;
    ui_sw.prefs_open = ui_prefs_open, ui_sw.cat = ui_prefs_cat, ui_sw.sub = ui_pref_sub;
    ui_sw.pg_off = ui_pg_off, ui_sw.pg_tgt = ui_pg_tgt;
    ui_sw.ps_cur = ui_ps_cur, ui_sw.ps_focus = ui_ps_focus;
    snprintf(ui_sw.ps_q, sizeof(ui_sw.ps_q), "%s", ui_ps_q);
    ui_sw.pk_hi = ui_pk_hi, ui_sw.pk_cur = ui_pk_cur, ui_sw.pk_touched = ui_pk_touched;
    ui_sw.pk_search = ui_pk_search_on, ui_sw.pk_sc = ui_pk_sc, ui_sw.pk_goal = ui_pk_goal;
    snprintf(ui_sw.pk_filter, sizeof(ui_sw.pk_filter), "%s", ui_pk_filter);
}

/* go where the swipe leads (the card's picture is already kept) */
static void ui_sw_go(void)
{
    ui_sw_save();
    if (ui_sw.kind == UI_SW_PANEL) {
        ui_card_back();
        ui_card_t0 = 0;             /* no slide of its own: the fingers do the moving */
        ui_q_anim_t0 = 0;
    } else if (ui_sw.kind == UI_SW_PICKER) {
        ui_pk_back(ui_sw.dir);
    } else {
        SDL_Rect p = ui_sw.r;
        int c;

        ui_cp_blur();
        ui_prefs_hover = -1;
        if (ui_pref_sub >= 0) {
            ui_pref_sub = -1;
            ui_pg_off = ui_pg_tgt = ui_pref_sub_back;
        } else if (ui_ps_q[0]) {
            ui_ps_close();
        } else if ((c = ui_sw_cat(&p, ui_sw.dir)) >= 0) {
            ui_prefs_cat = c;
            ui_pg_off = ui_pg_tgt = 0.0;
        } else {
            ui_prefs_open = 0;      /* back from the first page */
        }
    }
}

/* the swipe was given up: everything as it was */
static void ui_sw_undo(void)
{
    if (ui_sw.kind == UI_SW_PANEL) {
        ui_q_open = ui_sw.q_open, ui_q_opts = ui_sw.q_opts, ui_q_scroll = ui_sw.q_scroll;
        ui_q_reveal = 0;
        ui_info_open = ui_sw.info_open, ui_info_mode = ui_sw.info_mode;
        ui_card_t0 = 0;
    } else if (ui_sw.kind == UI_SW_PICKER) {
        if (ui_pk_hi != ui_sw.pk_hi && ui_pk_load(ui_pk_hist[ui_sw.pk_hi])) {
            ui_pk_hi = ui_sw.pk_hi;
            snprintf(ui_pk_filter, sizeof(ui_pk_filter), "%s", ui_sw.pk_filter);
            ui_pk_search_on = ui_sw.pk_search;
            if (ui_pk_filter[0])
                ui_pk_search_start();
            ui_pk_cur = ui_sw.pk_cur, ui_pk_touched = ui_sw.pk_touched;
            ui_pk_sc = ui_sw.pk_sc, ui_pk_goal = ui_sw.pk_goal;
        }
    } else {
        ui_prefs_open = ui_sw.prefs_open, ui_prefs_cat = ui_sw.cat, ui_pref_sub = ui_sw.sub;
        snprintf(ui_ps_q, sizeof(ui_ps_q), "%s", ui_sw.ps_q);
        ui_ps_cur = ui_sw.ps_cur, ui_ps_focus = ui_sw.ps_focus;
        if (ui_ps_q[0])
            ui_ps_changed();
        ui_pg_off = ui_sw.pg_off, ui_pg_tgt = ui_sw.pg_tgt;
    }
}

/* a wheel event over a panel. 0 = not a sideways one, the caller handles it; 1 = used here */
static int ui_sw_wheel(int kind, const SDL_Rect *card, const SDL_Event *ev)
{
    static double sx, sy;
    static int64_t last;
    static int vert;
    double ax = ev->wheel.preciseX, ay = ev->wheel.preciseY;
    int64_t now = av_gettime_relative();
    int mx, my, dir;

    if (ev->wheel.direction == SDL_MOUSEWHEEL_FLIPPED)
        ax = -ax;
    if (now - last > 200000)        /* a new touch */
        sx = sy = 0.0, vert = 0;
    last = now;
    sx += ax;
    sy += fabs(ay);
    if (vert)
        return 0;
    if (sy >= 0.6 && sy > fabs(sx)) {   /* it is an up or down scroll: it stays one */
        vert = 1;
        return 0;
    }
    if (fabs(ax) <= 1.5 * fabs(ay))
        return 0;
    if (fabs(sx) < 0.6)
        return 1;                   /* too little to tell yet */
    dir = sx > 0 ? 1 : -1;
    SDL_GetMouseState(&mx, &my);
    if (!ui_pf_in(card, mx, my) || !ui_sw_can(kind, card, dir))
        return 1;                   /* not over the card, or nowhere to go */

    ui_sw.phase = UI_SW_GRAB;
    ui_sw.kind = kind;
    ui_sw.dir = dir;
    ui_sw.r = *card;
    ui_sw.dx = FFMIN(FFMAX(-sx * UI_SW_PX, -card->w), card->w);
    ui_sw.v = 0.0;
    ui_sw.last = ui_sw.frame = now;
    ui_sw.stamp = ev->wheel.timestamp;
    ui_sw.tab = cur_tab;
    SDL_GetWindowSize(cur_tab->window, &ui_sw.ww, &ui_sw.wh);
    return 1;
}

/* wheel events while a card is held: they move it, whatever is under the mouse now */
static void ui_sw_move(const SDL_Event *ev)
{
    double ax = ev->wheel.preciseX, d, dt;

    if (ev->wheel.direction == SDL_MOUSEWHEEL_FLIPPED)
        ax = -ax;
    if (ax == 0.0)
        return;
    d = -ax * UI_SW_PX;
    dt = FFMAX(ev->wheel.timestamp - ui_sw.stamp, 8) / 1000.0;
    ui_sw.stamp = ev->wheel.timestamp;
    ui_sw.v = 0.5 * ui_sw.v + 0.5 * d / dt;
    ui_sw.dx += d;
    ui_sw.dx = ui_sw.dir < 0 ? av_clipd(ui_sw.dx, 0.0, ui_sw.r.w) : av_clipd(ui_sw.dx, -ui_sw.r.w, 0.0);
    ui_sw.last = av_gettime_relative();
    if (ui_sw.phase == UI_SW_SETTLE)
        ui_sw.phase = UI_SW_DRAG;   /* caught again while it was settling */
}

static void ui_sw_end(void)
{
    if (ui_sw.tex)
        SDL_DestroyTexture(ui_sw.tex);
    ui_sw.tex = NULL;
    ui_sw.phase = UI_SW_NONE;
}

/* copy the card from the finished frame */
static int ui_sw_snap(void)
{
    SDL_Rect *r = &ui_sw.r;
    Uint8 *px = av_malloc((size_t)r->w * r->h * 4);
    int ok = 0;

    if (px && !SDL_RenderReadPixels(renderer, r, SDL_PIXELFORMAT_ARGB8888, px, r->w * 4) &&
        (ui_sw.tex = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STATIC, r->w, r->h))) {
        SDL_UpdateTexture(ui_sw.tex, NULL, px, r->w * 4);
        SDL_SetTextureBlendMode(ui_sw.tex, SDL_BLENDMODE_NONE);
        ok = 1;
    }
    av_free(px);
    return ok;
}

/* called just before each frame is shown */
static void ui_sw_frame(void)
{
    int64_t now = av_gettime_relative();
    double dt, part, sign;
    SDL_Rect screen, d, s;
    int ww, wh, i, x;

    if (!ui_sw.phase)
        return;
    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    if (ui_sw.tab != cur_tab || ww != ui_sw.ww || wh != ui_sw.wh) {
        ui_sw_end();                /* the window or the tab changed under the swipe */
        return;
    }
    if (ui_sw.phase == UI_SW_GRAB) {    /* this frame still shows the old card: keep it, then move on */
        screen.x = screen.y = 0, screen.w = ww, screen.h = wh;
        if (SDL_IntersectRect(&ui_sw.r, &screen, &d))
            ui_sw.r = d;
        if (ui_sw_snap()) {
            ui_sw_go();
            ui_sw.phase = UI_SW_DRAG;
            ui_sw.last = ui_sw.frame = av_gettime_relative();    /* going there may take a while */
        } else {
            ui_sw_end();
        }
        return;
    }
    dt = av_clipd((now - ui_sw.frame) / 1000000.0, 0.0, 0.05);
    ui_sw.frame = now;
    sign = ui_sw.dir < 0 ? 1.0 : -1.0;
    SDL_PumpEvents();           /* so SDL_HasEvent sees what came in while the frame was drawn */
    if (ui_sw.phase == UI_SW_DRAG && now - ui_sw.last > UI_SW_LIFT &&
        !SDL_HasEvent(SDL_MOUSEWHEEL)) {   /* let go (not if a slow frame left movement waiting) */
        int go = fabs(ui_sw.dx) > FFMIN(UI_SW_PART * ui_sw.r.w, UI_SW_FAR) ||
                 (ui_sw.v * sign > UI_SW_FLICK && fabs(ui_sw.dx) > 25.0);

        ui_sw.tgt = go ? sign * ui_sw.r.w : 0.0;
        ui_sw.phase = UI_SW_SETTLE;
    }
    if (ui_sw.phase == UI_SW_SETTLE) {      /* a faster swipe settles faster */
        double tau = av_clipd(ui_sw.r.w / (fabs(ui_sw.v) + 1.0) / 4.0, 0.04, 0.09);

        ui_sw.dx += (ui_sw.tgt - ui_sw.dx) * (1.0 - exp(-dt / tau));
        if (fabs(ui_sw.tgt - ui_sw.dx) < 1.0)
            ui_sw.dx = ui_sw.tgt;
    }

    part = fabs(ui_sw.dx) / ui_sw.r.w;
    SDL_RenderSetClipRect(renderer, &ui_sw.r);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    s = ui_sw.r;                                /* the part that is uncovered: a little dark at first */
    s.w = (int)fabs(ui_sw.dx);
    if (ui_sw.dir > 0)
        s.x = ui_sw.r.x + ui_sw.r.w - s.w;
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, (int)(90 * (1.0 - part)));
    SDL_RenderFillRect(renderer, &s);
    d = ui_sw.r;
    d.x += (int)ui_sw.dx;
    for (i = 0; i < 16; i++) {                  /* a soft shadow beside the moving card */
        x = ui_sw.dir < 0 ? d.x - 1 - i : d.x + d.w + i;
        SDL_SetRenderDrawColor(renderer, 0, 0, 0, (16 - i) * 4);
        SDL_RenderDrawLine(renderer, x, d.y, x, d.y + d.h - 1);
    }
    SDL_RenderCopy(renderer, ui_sw.tex, NULL, &d);
    SDL_RenderSetClipRect(renderer, NULL);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);

    if (ui_sw.phase == UI_SW_SETTLE && ui_sw.dx == ui_sw.tgt) {
        if (ui_sw.tgt == 0.0)
            ui_sw_undo();
        ui_sw_end();
    }
    if (!ui_idle)
        ui_menu_last_move = now;    /* the menu must not close by itself in the middle of this */
}

'''

# 1. names used before the code that does the work
edit("declarations", "static void ui_present(void)\n{",
"""/* v105f: the swipe that follows the fingers (the code is after ui_pk_back) */
enum { UI_SW_PANEL, UI_SW_PREFS, UI_SW_PICKER };
static int ui_sw_busy(void);
static int ui_sw_wheel(int kind, const SDL_Rect *card, const SDL_Event *ev);
static void ui_sw_move(const SDL_Event *ev);
static void ui_sw_frame(void);

static void ui_present(void)
{""")
edit("draw the card", "    ui_log_once();\n    ui_tip_draw(); ", "    ui_log_once();\n    ui_sw_frame();                              /* v105f */\n    ui_tip_draw(); ")

# 2. the old one-step swipe goes away
cut("old swipe", "/* v105e: a two-finger sideways swipe.", "static int ui_idle = 0;", "")

# 3. the old page glide goes away
edit("page glide variable", 'static double ui_pg_slide = 0.0;        /* v105d: a page that was swiped to glides in from that side */\n', "")
cut("page glide", "    if (ui_pg_slide != 0.0) {", "    for (k = 0; k < n && !ui_theme_mode; k++) {", "")

# 4. Preferences
cut("preferences", "        if (!ui_theme_mode && ui_pref_drag < 0 && !ui_be_drag) {        /* v105d, v105e */",
    "        if (ui_pg_tiles_on()) {",
"""        if (!ui_theme_mode && ui_pref_drag < 0 && !ui_be_drag && ui_sw_wheel(UI_SW_PREFS, &p, ev)) {    /* v105f */
            ui_wake();
            if (is)
                is->force_refresh = 1;
            return 1;
        }
""")

# 5. the queue and the other panels
cut("panels", "    if ((ui_q_open || ui_info_open) && (ui_idle || ui_menu_open) && !ui_prefs_open && ui_q_drag < 0) {  /* v105e */",
    "    if (ui_info_open && ui_info_mode && (ui_idle || ui_menu_open) && !ui_prefs_open && ev->wheel.y && ui_pb_wheel(ev))",
"""    if ((ui_q_open || ui_info_open) && (ui_idle || ui_menu_open) && !ui_prefs_open && ui_q_drag < 0) {  /* v105f */
        SDL_Rect card;

        SDL_GetWindowSize(cur_tab->window, &ww, &wh);
        card = ui_q_open ? ui_q_rect(ww, wh) : ui_info_rect(ww, wh, ui_info_mode ? 1 : ui_info_collect(ui_menu_stream));
        if (ui_sw_wheel(UI_SW_PANEL, &card, ev))
            return 1;
    }
""")

# 6. the file picker
edit("file picker", "        int mx, my, turn = ui_swipe(ev);\n", "        int mx, my;\n")
cut("file picker swipe", "        if (turn != 2) {                        /* v105e */",
    "        if (ev->wheel.direction == SDL_MOUSEWHEEL_FLIPPED)",
"""        if (ui_sw_wheel(UI_SW_PICKER, &L.p, ev))    /* v105f */
            return 1;

""")

# 7. the module itself
edit("module", "static void ui_pk_up(void)\n{", MODULE + "static void ui_pk_up(void)\n{")

# 8. keep drawing while a card is held or settling
edit("redraw", "    if ((ui_menu_open || ui_idle) && av_gettime_relative() - ui_card_t0 < 250000)",
"""    if (ui_sw_busy())
        is->force_refresh = 1;                  /* v105f: a card is under the fingers */
    if ((ui_menu_open || ui_idle) && av_gettime_relative() - ui_card_t0 < 250000)""")

# 9. a held card gets every wheel event first (both loops)
edit("player loop", "        if (ui_pip_event(&event))               /* v95: an event of a PiP window */\n            continue;\n",
"""        if (ui_pip_event(&event))               /* v95: an event of a PiP window */
            continue;
        if (event.type == SDL_MOUSEWHEEL && ui_sw_busy()) {     /* v105f */
            ui_sw_move(&event);
            continue;
        }
""")
edit("idle loop", "            if (ui_pip_event(&ev))                              /* v95: an event of a PiP window */\n                continue;\n",
"""            if (ui_pip_event(&ev))                              /* v95: an event of a PiP window */
                continue;
            if (ev.type == SDL_MOUSEWHEEL && ui_sw_busy()) {    /* v105f */
                ui_sw_move(&ev);
                continue;
            }
""")

if fail:
    sys.exit("v105f NOT applied, nothing written:\n  " + "\n  ".join(fail))
open(PATH, "w", encoding="utf-8").write(src)
print("v105f applied")
