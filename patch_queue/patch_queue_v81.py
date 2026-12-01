#!/usr/bin/env python3
# v81: in a small window the idle screen makes room for the picker and the panels
#      (the window grows for them, then goes back), the idle menu always fits.
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
MARK = "v81: room on demand"
if MARK in src:
    print("v81: already applied, nothing changed")
    sys.exit(0)

done = 0


def edit(old, new):
    global src, done
    n = src.count(old)
    if n != 1:
        print("FAILED: expected 1 match, found %d for:\n%s" % (n, old[:160]))
        sys.exit(1)
    src = src.replace(old, new)
    done += 1


# 1. forward declaration (used by the mouse code far above the helper)
edit("""    SDL_GetWindowSize(window, &w, &h);
    return w < UI_FIT_W || h < UI_FIT_H;
}
""", """    SDL_GetWindowSize(window, &w, &h);
    return w < UI_FIT_W || h < UI_FIT_H;
}

static int ui_room_cramped(void);               /* v81: room on demand (below, before the idle screen) */
""")

# 2. the idle menu always fits: shorter rows in a short window, and never below the bottom edge
edit("""    ui_menu_rowh = av_clip((wh - 16) / UI_MENU_ITEMS, 30, 44);""",
     """    ui_menu_rowh = av_clip((wh - 16) / UI_MENU_ITEMS, 28, 44);""")
edit("""        r.y = FFMAX(r.y, 8);
    } else {""", """        r.y = av_clip(r.y, 8, FFMAX(wh - r.h - 8, 8));    /* v81: Quit is never cut off in a short window */
    } else {""")

# 3. hovering Queue / Media Info does not open a panel in a window too small for it (a click does, and makes room)
edit("""} else if (row == UI_ROW_QUEUE) {
            ui_q_show();            /* hovering "Queue" opens the queue panel */""",
     """} else if (row == UI_ROW_QUEUE && !ui_room_cramped()) {
            ui_q_show();            /* hovering "Queue" opens the queue panel */""")
edit("""} else if (row == UI_ROW_INFO) {
            ui_info_open = 1;       /* hovering "Media Info" opens the information panel */""",
     """} else if (row == UI_ROW_INFO && !ui_room_cramped()) {
            ui_info_open = 1;       /* hovering "Media Info" opens the information panel */""")

# 4. the helper itself
edit("""/* The idle screen: logo and menu. Returns when something has been added to the queue. */
static void ui_idle_loop(void)
{""", """/* v81: room on demand. The picker, Preferences, the queue and Media Info are made for a window of a usable size, and the idle
   screen can be a small window (the miniplayer's size). Instead of showing them cramped, the idle window grows around its centre
   to a size they fit (eased), and goes back to the size and place the person had when the last of them closes. Our own size
   changes are not the person's: the next video still opens at the size the person chose. */
#define UI_ROOM_W 860
#define UI_ROOM_H 520
#define UI_ROOM_US 220000
static int ui_room_on = 0;                      /* 1 = the window was grown for a panel (it goes back when the panels close) */
static int ui_room_anim = 0;                    /* 1 = growing, 2 = going back */
static int ui_room_ox, ui_room_oy, ui_room_ow, ui_room_oh;      /* the window as the person had it */
static int ui_room_gx, ui_room_gy, ui_room_gw, ui_room_gh;      /* the window with room */
static int ui_room_fx, ui_room_fy, ui_room_fw, ui_room_fh;      /* where the current move started */
static int ui_room_tgt[4];                      /* where the current move goes: x, y, width, height */
static int64_t ui_room_t0 = 0, ui_room_quiet = 0;

static int ui_room_cramped(void)                /* the idle window is too small for the panels (and was not grown already) */
{
    int w, h;

    if (!ui_idle || !window || ui_room_on || is_full_screen || ui_maxed)
        return 0;
    if (SDL_GetWindowFlags(window) & (SDL_WINDOW_FULLSCREEN | SDL_WINDOW_FULLSCREEN_DESKTOP | SDL_WINDOW_MAXIMIZED))
        return 0;
    SDL_GetWindowSize(window, &w, &h);
    return w < UI_FIT_W || h < UI_FIT_H;
}

static int ui_room_busy(void)                   /* size events in this time are ours */
{
    return ui_room_on || ui_room_anim || av_gettime_relative() < ui_room_quiet;
}

static void ui_room_go(const int *to, int mode)
{
    SDL_GetWindowPosition(window, &ui_room_fx, &ui_room_fy);
    SDL_GetWindowSize(window, &ui_room_fw, &ui_room_fh);
    ui_room_anim = mode;
    ui_room_t0 = av_gettime_relative();
    if (mode == 2) {
        ui_room_tgt[0] = ui_room_ox;
        ui_room_tgt[1] = ui_room_oy;
        ui_room_tgt[2] = ui_room_ow;
        ui_room_tgt[3] = ui_room_oh;
    } else {
        memcpy(ui_room_tgt, to, 4 * sizeof(int));
    }
}

static void ui_room_grow(void)
{
    SDL_Rect ub;
    int x, y, w, h, tw, th, tx, ty, t[4];

    SDL_GetWindowPosition(window, &x, &y);
    SDL_GetWindowSize(window, &w, &h);
    ui_room_ox = x;
    ui_room_oy = y;
    ui_room_ow = w;
    ui_room_oh = h;
    tw = FFMAX(w, UI_ROOM_W);
    th = FFMAX(h, UI_ROOM_H);
    tx = x + w / 2 - tw / 2;
    ty = y + h / 2 - th / 2;
    if (SDL_GetDisplayUsableBounds(SDL_GetWindowDisplayIndex(window), &ub) == 0) {
        tw = FFMIN(tw, ub.w - 32);
        th = FFMIN(th, ub.h - 32);
        tx = av_clip(x + w / 2 - tw / 2, ub.x + 16, FFMAX(ub.x + ub.w - tw - 16, ub.x + 16));
        ty = av_clip(y + h / 2 - th / 2, ub.y + 16, FFMAX(ub.y + ub.h - th - 16, ub.y + 16));
    }
    ui_room_gx = tx;
    ui_room_gy = ty;
    ui_room_gw = tw;
    ui_room_gh = th;
    t[0] = tx;
    t[1] = ty;
    t[2] = tw;
    t[3] = th;
    ui_room_on = 1;
    ui_room_go(t, 1);
}

static void ui_room_tick(void)                  /* once per picture of the idle screen */
{
    int64_t now = av_gettime_relative();
    int want = ui_pk_open || ui_prefs_open || ui_q_open || ui_info_open || ui_ctx_open || ui_apl_busy();
    double k, e;

    if (!window)
        return;
    if (want && !ui_room_on) {
        if (ui_room_cramped())
            ui_room_grow();
    } else if (want && ui_room_anim == 2) {     /* opened again while going back: grow again from where it is */
        int t[4] = { ui_room_gx, ui_room_gy, ui_room_gw, ui_room_gh };

        ui_room_go(t, 1);
    } else if (!want && ui_room_on && ui_room_anim != 2) {
        ui_room_go(NULL, 2);
    }
    if (!ui_room_anim)
        return;
    k = av_clipd((now - ui_room_t0) / (double)UI_ROOM_US, 0.0, 1.0);
    e = k * k * (3.0 - 2.0 * k);
    SDL_SetWindowSize(window, ui_room_fw + (int)((ui_room_tgt[2] - ui_room_fw) * e + 0.5),
                              ui_room_fh + (int)((ui_room_tgt[3] - ui_room_fh) * e + 0.5));
    SDL_SetWindowPosition(window, ui_room_fx + (int)((ui_room_tgt[0] - ui_room_fx) * e + 0.5),
                                  ui_room_fy + (int)((ui_room_tgt[1] - ui_room_fy) * e + 0.5));
    if (k >= 1.0) {
        if (ui_room_anim == 2) {
            ui_room_on = 0;
            screen_width = ui_room_ow;          /* the next video opens at the person's size, not ours */
            screen_height = ui_room_oh;
            ui_room_quiet = now + 400000;       /* the last size events of the move are still to come */
        }
        ui_room_anim = 0;
    }
    ui_wake();
}

static void ui_room_finish(void)                /* leaving the idle screen (something is going to play): the window goes back at once */
{
    if (ui_room_on && window) {
        SDL_SetWindowSize(window, ui_room_ow, ui_room_oh);
        SDL_SetWindowPosition(window, ui_room_ox, ui_room_oy);
        screen_width = ui_room_ow;
        screen_height = ui_room_oh;
    }
    ui_room_on = 0;
    ui_room_anim = 0;
}

/* The idle screen: logo and menu. Returns when something has been added to the queue. */
static void ui_idle_loop(void)
{""")

# 5. the idle loop drives it
edit("""        ui_pk_scan_tick(NULL);
        ui_q_autoscroll();
        while (SDL_PollEvent(&ev)) {
            if (ev.type != SDL_QUIT && ui_apl_event(NULL, &ev))     /* v54: the playlist chooser comes first */""",
     """        ui_pk_scan_tick(NULL);
        ui_q_autoscroll();
        ui_room_tick();             /* v81: room on demand */
        while (SDL_PollEvent(&ev)) {
            if (ev.type != SDL_QUIT && ui_apl_event(NULL, &ev))     /* v54: the playlist chooser comes first */""")

# 6. the sizes of our own moves are not the person's
edit("""                if (ev.window.event == SDL_WINDOWEVENT_SIZE_CHANGED) {
                    screen_width  = ev.window.data1;    /* the next video opens at this size */""",
     """                if (ev.window.event == SDL_WINDOWEVENT_SIZE_CHANGED && !ui_room_busy()) {
                    screen_width  = ev.window.data1;    /* the next video opens at this size */""")

# 7. leaving the idle screen
edit("""    q_hold = 0;
    ui_idle = 0;
}

/* Seek by incr seconds""", """    ui_room_finish();               /* v81: a window that was grown for a panel goes back before the video opens */
    q_hold = 0;
    ui_idle = 0;
}

/* Seek by incr seconds""")

open(PATH, "w", encoding="utf-8").write(src)
print("v81: %d edits applied" % done)
