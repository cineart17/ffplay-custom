#!/usr/bin/env python3
# patch_queue_v87.py  -  ffplay-custom v87: the tab strip
#
# On top of v86 (the Tab struct, one tab). Run it inside ~/build/ffmpeg-6.1.1:
#     python3 ../patch_queue_v87.py            (edits fftools/ffplay.c)
#     python3 ../patch_queue_v87.py path/to/ffplay.c
# A second run changes nothing. A failed edit prints FAILED and nothing is written.

import sys

PATH = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
orig = src
done = 0
changed = 0
failed = 0


def edit(name, old, new):
    """Replace `old` (must be there exactly once) with `new`. Already applied = skipped."""
    global src, done, changed, failed
    done += 1
    n = src.count(old)
    if new in src:
        print("  already %s" % name)
    elif n == 1:
        src = src.replace(old, new)
        changed += 1
        print("  ok      %s" % name)
    else:
        failed += 1
        print("  FAILED  %s (found %d times)" % (name, n))


# ---------------------------------------------------------------- settings
edit("cfg_tabs variable",
r'''static int     cfg_quit_when_done = 0;      /* 1 = quit when the queue ends */
''',
r'''static int     cfg_quit_when_done = 0;      /* 1 = quit when the queue ends */
static int     cfg_tabs = 1;                /* v87: 1 = the tab strip, 0 = the classic layout (one tab, no strip) */
''')

edit("tabs setting in the table",
r'''      "Quit when the queue ends", SC_GENERAL, 5 },
''',
r'''      "Quit when the queue ends", SC_GENERAL, 5 },
    { "tabs", ST_BOOL, &cfg_tabs, 1, 0, 1, 0,
      "1 = browser-style tabs in the title bar, 0 = the classic layout (one tab, no strip). Right-click > Interface switches it" },
''')

# ---------------------------------------------------------------- the tab struct
edit("FF_TAB_EVENT",
r'''#define FF_QUIT_EVENT    (SDL_USEREVENT + 2)
''',
r'''#define FF_QUIT_EVENT    (SDL_USEREVENT + 2)
#define FF_TAB_EVENT     (SDL_USEREVENT + 5)     /* v87: wakes the loops when another tab was asked for */
''')

edit("Tab fields used / parked_paused",
r'''    VideoState *is;                     /* the stream playing in this tab (NULL while it is on the idle screen) */
} Tab;''',
r'''    VideoState *is;                     /* the stream playing in this tab (NULL while it is on the idle screen) */
    int used;                           /* v87: 1 = this slot is an open tab */
    int parked_paused;                  /* v87: 1 = the tab was left while playing, so it was paused (coming back plays it on) */
} Tab;''')

edit("tab 0 is used",
r'''    [0] = {
        .q_pos = -1,''',
r'''    [0] = {
        .used = 1,
        .q_pos = -1,''')

edit("tab manager globals",
r'''static av_unused int ui_ntabs = 1;                /* how many tabs are open (1 until the tab strip arrives) */
''',
r'''static int ui_ntabs = 1;                        /* how many tabs are open */
static int ui_tab_order[UI_TAB_MAX] = { 0 };    /* v87: the slots of ui_tabs[] in the order of the strip */
static int ui_tab_want = -1;                    /* v87: the slot the loops should go to (-1 = none) */
static int ui_tab_close_slot = -1;              /* v87: the tab to close once the loops have left it */
static int ui_tab_left = 0;                     /* v87: how event_loop was left for another tab: 1 = parked, 2 = closed */
static void ui_iface_toggle(void);
static void ui_tab_close_cur(void);
''')

# ---------------------------------------------------------------- the menu: rows
edit("menu: row count and ids",
r'''#define UI_MENU_ITEMS 5         /* rows in the menu */''',
r'''#define UI_MENU_ITEMS 6         /* rows the menu can have (v87: Interface is the sixth) */''')

edit("menu: Interface row id",
r'''#define UI_ROW_QUIT  4
''',
r'''#define UI_ROW_QUIT  4          /* v87: reads Close tab while several tabs are open */
#define UI_ROW_IFACE 5          /* v87: Tabs / Classic */
''')

edit("menu: labels",
r'''static const char *ui_menu_label[UI_MENU_ITEMS] = { "Open Media", "Queue", "Media Info",
                                                    "Preferences...", "Quit" };''',
r'''static const char *ui_menu_label[UI_MENU_ITEMS] = { "Open Media", "Queue", "Media Info",
                                                    "Preferences...", "Quit", "Interface" };''')

edit("menu: row list, text and layout",
r'''/* Where the menu rows are: next to the logo on the idle screen, or at the right-click spot */
static SDL_Rect ui_menu_rect(int ww, int wh)
{
    SDL_Rect r;
    int i, longest = 0;

    ui_menu_rowh = av_clip((wh - 16) / UI_MENU_ITEMS, 28, 44);
    for (i = 0; i < UI_MENU_ITEMS; i++)
        longest = FFMAX(longest, ui_text_width(ui_menu_label[i], 22));
    r.w = longest + 56 + UI_MENU_ICW;
    r.h = UI_MENU_ITEMS * UI_MENU_ROW;''',
r'''/* v87: the rows that are shown. Media Info only while something plays in the tab, Quit reads Close tab while several tabs
   are open (the classic layout always has Quit), and Interface switches between the tabs and the classic layout. ui_menu_id[]
   holds the row ids (UI_ROW_*) top to bottom, so the rest of the code keeps working with ids. */
static int ui_menu_n = 5;
static int ui_menu_id[UI_MENU_ITEMS];

static void ui_menu_build(void)
{
    int n = 0;

    ui_menu_id[n++] = UI_ROW_OPEN;
    ui_menu_id[n++] = UI_ROW_QUEUE;
    if (cur_tab->is)
        ui_menu_id[n++] = UI_ROW_INFO;
    else
        ui_info_open = 0;
    ui_menu_id[n++] = UI_ROW_PREFS;
    ui_menu_id[n++] = UI_ROW_IFACE;
    ui_menu_id[n++] = UI_ROW_QUIT;
    ui_menu_n = n;
}

static const char *ui_menu_text(int id)
{
    if (id == UI_ROW_QUIT && cfg_tabs && ui_ntabs > 1)
        return "Close tab";
    if (id == UI_ROW_IFACE)
        return cfg_tabs ? "Interface: Tabs" : "Interface: Classic";
    return ui_menu_label[id];
}

/* Where the menu rows are: next to the logo on the idle screen, or at the right-click spot */
static SDL_Rect ui_menu_rect(int ww, int wh)
{
    SDL_Rect r;
    int i, longest = 0;

    ui_menu_build();
    ui_menu_rowh = av_clip((wh - 16) / ui_menu_n, 28, 44);
    for (i = 0; i < ui_menu_n; i++)
        longest = FFMAX(longest, ui_text_width(ui_menu_text(ui_menu_id[i]), 22));
    r.w = longest + 56 + UI_MENU_ICW;
    r.h = ui_menu_n * UI_MENU_ROW;''')

edit("menu draw: loop head",
r'''    for (i = 0; i < UI_MENU_ITEMS; i++) {
        row.x = r.x;''',
r'''    for (i = 0; i < ui_menu_n; i++) {
        int id = ui_menu_id[i];                 /* v87: which row this position is */

        row.x = r.x;''')

edit("menu draw: lit",
r'''        lit = i == ui_menu_hover ||
              (i == UI_ROW_QUEUE && ui_q_open) || (i == UI_ROW_INFO && ui_info_open);''',
r'''        lit = id == ui_menu_hover ||
              (id == UI_ROW_QUEUE && ui_q_open) || (id == UI_ROW_INFO && ui_info_open);''')

edit("menu draw: icons",
r'''            static const int icons[UI_MENU_ITEMS] = { UI_IC_OPEN, UI_IC_QUEUE, UI_IC_INFO, UI_IC_GEAR, UI_IC_POWER };

            ui_icon(icons[i],''',
r'''            static const int icons[UI_MENU_ITEMS] = { UI_IC_OPEN, UI_IC_QUEUE, UI_IC_INFO, UI_IC_GEAR, UI_IC_POWER, UI_IC_FILE };

            ui_icon(icons[id],''')

edit("menu draw: label",
r'''cy, ui_menu_label[i], 22, 240, 240, 240,''',
r'''cy, ui_menu_text(id), 22, 240, 240, 240,''')

edit("menu draw: chevron",
r'''        if (i == UI_ROW_QUEUE || i == UI_ROW_INFO)
            ui_chevron(''',
r'''        if (id == UI_ROW_QUEUE || id == UI_ROW_INFO)
            ui_chevron(''')

edit("menu mouse: position to id",
r'''    row = (x >= r.x && x < r.x + r.w && y >= r.y && y < r.y + r.h) ? (y - r.y) / UI_MENU_ROW : -1;
''',
r'''    row = (x >= r.x && x < r.x + r.w && y >= r.y && y < r.y + r.h) ? (y - r.y) / UI_MENU_ROW : -1;
    row = (row >= 0 && row < ui_menu_n) ? ui_menu_id[row] : -1;     /* v87: the row's id */
''')

edit("menu action: Interface, Close tab",
r'''    ui_menu_open = 0;
    ui_menu_hover = -1;
    ui_q_open = 0;
    ui_info_open = 0;
        if (item == UI_ROW_PREFS) {
        ui_prefs_open = 1;
        ui_prefs_hover = -1;
    } else {
        do_exit(is);                /* Quit */
    }''',
r'''    ui_menu_open = 0;
    ui_menu_hover = -1;
    ui_q_open = 0;
    ui_info_open = 0;
        if (item == UI_ROW_PREFS) {
        ui_prefs_open = 1;
        ui_prefs_hover = -1;
    } else if (item == UI_ROW_IFACE) {
        ui_iface_toggle();          /* v87: tabs or the classic layout */
    } else if (cfg_tabs && ui_ntabs > 1) {
        ui_tab_close_cur();         /* v87: several tabs: this one closes */
    } else {
        do_exit(is);                /* Quit */
    }''')

# ---------------------------------------------------------------- the tab manager and the strip
TAB_CODE = r'''/* ----- v87: the tab strip -----
   The 30 px title strip holds the tabs: [close] [tab] [tab] ... [+] ... [pip] [fullscreen]. All tabs share the one window for
   now (the window and the renderer are copied into a new tab). Switching tabs leaves the old tab's stream open but paused
   ("parked"), and coming back plays it on from where it was; the tabs playing at the same time arrive in v89. The loops
   (event_loop on a video, ui_idle_loop on the idle screen) return when another tab is asked for, and main() then goes on in
   that tab: its parked stream, its queue, or its own idle screen. */
typedef struct {
    int x0, tw, scroll, avail, plus_x;
} UiTabLay;

static int ui_tab_pos(int slot)                 /* where a slot is in the strip (-1 = not there) */
{
    int i;

    for (i = 0; i < ui_ntabs; i++)
        if (ui_tab_order[i] == slot)
            return i;
    return -1;
}

static int ui_tab_cur_pos(void)
{
    return ui_tab_pos((int)(cur_tab - ui_tabs));
}

static void ui_tab_wake(void)                   /* the loops wait for events: give them one */
{
    SDL_Event ev;

    memset(&ev, 0, sizeof(ev));
    ev.type = FF_TAB_EVENT;
    SDL_PushEvent(&ev);
}

static void ui_tab_request(int slot)            /* go to the tab in this slot */
{
    if (slot < 0 || slot >= UI_TAB_MAX || !ui_tabs[slot].used || &ui_tabs[slot] == cur_tab)
        return;
    ui_tab_want = slot;
    ui_tab_wake();
}

static void ui_tab_new(void)                    /* a new tab next to this one, on the idle screen with Open media */
{
    int s, i, p, vol;
    Tab *t, *keep = cur_tab;

    if (!cfg_tabs || ui_ntabs >= UI_TAB_MAX)
        return;
    for (s = 0; s < UI_TAB_MAX && ui_tabs[s].used; s++)
        ;
    if (s >= UI_TAB_MAX)
        return;
    vol = keep->is ? keep->is->audio_volume : ui_session_volume;     /* the volume carries over */
    t = &ui_tabs[s];
    *t = *keep;                                 /* the window and the renderer are shared; the rest is made empty below */
    cur_tab = t;                                /* (the field names are macros for the current tab) */
    q_items = NULL;
    q_count = 0;
    q_pos = -1;
    q_step = 1;
    q_played = NULL;
    q_seq = NULL;
    q_seq_next = 0;
    q_shuffle = 0;
    q_forced = -1;
    q_buried = NULL;
    q_buried_n = 0;
    q_cap = 0;
    q_sleep_item = NULL;
    q_hold = 0;
    q_sleep_end = 0;
    ui_sleep_sel = 0;
    ui_user_skip = 0;
    q_repeat = 0;
    q_user_ended = 0;
    ui_played_any = 0;
    xf_open_gain = 1.0f;
    ui_sleep_gain = 1.0f;
    xf_stream = NULL;
    xf_name = NULL;
    xf_failed = NULL;
    audio_dev = 0;
    ui_session_volume = vol;
    cur_tab = keep;
    t->is = NULL;
    t->used = 1;
    t->parked_paused = 0;
    p = ui_tab_cur_pos() + 1;
    for (i = ui_ntabs; i > p; i--)
        ui_tab_order[i] = ui_tab_order[i - 1];
    ui_tab_order[p] = s;
    ui_ntabs++;
    ui_tab_request(s);
}

/* Free a tab that nothing runs in any more (its stream is closed here if it was parked) */
static void ui_tab_destroy(int slot)
{
    Tab *t = &ui_tabs[slot], *keep = cur_tab;
    int p = ui_tab_pos(slot), i;

    cur_tab = t;                                /* the queue and the audio code work on the current tab */
    ui_xf_abort();
    if (t->is) {
        stream_close(t->is);
        t->is = NULL;
    }
    queue_clear();
    queue_reap();
    av_freep(&q_items);
    av_freep(&q_played);
    av_freep(&q_seq);
    av_freep(&q_buried);
    cur_tab = keep;
    memset(t, 0, sizeof(*t));
    if (p >= 0) {
        for (i = p; i < ui_ntabs - 1; i++)
            ui_tab_order[i] = ui_tab_order[i + 1];
        ui_ntabs--;
    }
}

static void ui_tab_close(int pos)               /* close the tab at this place in the strip */
{
    int slot, to;

    if (ui_ntabs <= 1 || pos < 0 || pos >= ui_ntabs)
        return;
    slot = ui_tab_order[pos];
    if (&ui_tabs[slot] == cur_tab) {            /* the tab that is shown: its loop is left first, then it goes */
        to = ui_tab_order[pos + 1 < ui_ntabs ? pos + 1 : pos - 1];
        ui_tab_close_slot = slot;
        ui_tab_want = to;
        ui_tab_wake();
    } else {
        ui_tab_destroy(slot);
    }
}

static void ui_tab_close_cur(void)
{
    ui_tab_close(ui_tab_cur_pos());
}

static void ui_iface_toggle(void)               /* right-click > Interface: tabs or classic (the other tabs wait, paused) */
{
    cfg_tabs = !cfg_tabs;
    settings_save();
    if (cur_tab->is)
        cur_tab->is->force_refresh = 1;
}

/* Called by event_loop when another tab was asked for: park the stream (or close it, if this tab is closing) */
static void ui_tab_leave(VideoState *is)
{
    ui_menu_open = 0;
    ui_menu_hover = -1;
    ui_q_open = 0;
    ui_info_open = 0;
    ui_ctx_open = 0;
    ui_q_drag = -1;
    ui_xf_abort();
    if (ui_tab_close_slot == (int)(cur_tab - ui_tabs)) {
        ui_end_stream(is);
        ui_tab_left = 2;
        return;
    }
    if (ui_tv_on(is))
        ui_tv_exit(is);
    ui_session_volume = is->audio_volume;
    if (!is->paused) {
        toggle_pause(is);
        cur_tab->parked_paused = 1;
    } else {
        cur_tab->parked_paused = 0;
    }
    ui_seek_want = 0;
    ui_hover = 0;
    ui_drag = 0;
    ui_tab_left = 1;
}

/* Called by main() at the top of its loop: the tab that was asked for becomes the current one */
static void ui_tab_apply(void)
{
    int to = ui_tab_want;

    if (to < 0)
        return;
    ui_tab_want = -1;
    ui_tab_left = 0;
    if (ui_tab_close_slot >= 0) {
        int cs = ui_tab_close_slot;

        ui_tab_close_slot = -1;
        ui_tab_destroy(cs);
    }
    cur_tab = ui_tabs[to].used ? &ui_tabs[to] : &ui_tabs[ui_tab_order[0]];
    ui_menu_open = 0;
    ui_menu_hover = -1;
    ui_q_open = 0;
    ui_info_open = 0;
    ui_ctx_open = 0;
}

/* A parked stream is shown again: play it on if it was playing, and let it know the window may have changed size meanwhile */
static void ui_tab_resume(VideoState *is)
{
    int w, h;
    char nm[320];
    static char title[400];

    if (cur_tab->parked_paused) {
        toggle_pause(is);
        cur_tab->parked_paused = 0;
    }
    if (q_pos >= 0 && q_pos < q_count) {
        input_filename = q_items[q_pos];
        ui_q_name(q_pos, nm, sizeof(nm));
        snprintf(title, sizeof(title), "ffplay-custom - %s", nm);
        window_title = title;
        if (cur_tab->window)
            SDL_SetWindowTitle(cur_tab->window, title);
    }
    if (cur_tab->window) {
        SDL_GetWindowSize(cur_tab->window, &w, &h);
        is->width = w;
        is->height = h;
    }
    if (is->vis_texture) {
        SDL_DestroyTexture(is->vis_texture);
        is->vis_texture = NULL;
    }
    is->force_refresh = 1;
}

/* The name a tab shows */
static void ui_tab_name(int slot, char *out, size_t size)
{
    Tab *t = &ui_tabs[slot], *keep = cur_tab;

    snprintf(out, size, "New tab");
    if (t->is) {
        cur_tab = t;                            /* ui_q_name reads the current tab's queue */
        if (q_pos >= 0 && q_pos < q_count)
            ui_q_name(q_pos, out, size);
        cur_tab = keep;
    }
}

static void ui_tabs_layout(int w, UiTabLay *L)
{
    int x1 = w - UI_TB_PAD - 2 * UI_TB_BTN - 64;    /* the last 64 px stay empty: the window can still be moved by them */

    L->x0 = UI_TB_PAD + UI_TB_BTN + 4;
    L->avail = FFMAX(x1 - L->x0 - 30, 60);
    L->tw = av_clip(L->avail / FFMAX(ui_ntabs, 1), 72, 190);
    L->scroll = 0;
    if (L->tw * ui_ntabs > L->avail)            /* more tabs than room: the strip slides so the current tab shows */
        L->scroll = FFMAX(0, FFMIN((ui_tab_cur_pos() + 1) * L->tw - L->avail, L->tw * ui_ntabs - L->avail));
    L->plus_x = L->x0 + FFMIN(L->tw * ui_ntabs, L->avail) + 2;
}

/* What is at x, y of the strip: 0 = nothing, 1 = a tab, 2 = a tab's close cross, 3 = the + button (idx = the tab's place) */
static int ui_tabs_hit(int w, int x, int y, int *idx)
{
    UiTabLay L;
    int i, tx;

    if (!cfg_tabs || y < UI_TB_EDGE || y >= UI_TB_H)
        return 0;
    ui_tabs_layout(w, &L);
    if (x >= L.x0 && x < L.x0 + L.avail) {
        for (i = 0; i < ui_ntabs; i++) {
            tx = L.x0 + i * L.tw - L.scroll;
            if (x >= tx && x < tx + L.tw) {
                *idx = i;
                return (ui_ntabs > 1 && x >= tx + L.tw - 24) ? 2 : 1;
            }
        }
    }
    if (x >= L.plus_x && x < L.plus_x + 26)
        return 3;
    return 0;
}

static void ui_tabs_draw(int w, int cy)
{
    UiTabLay L;
    SDL_Rect clip, bg;
    int i, mx, my, ti = -1, kind, cur = ui_tab_cur_pos();
    char name[300];

    ui_tabs_layout(w, &L);
    SDL_GetMouseState(&mx, &my);
    kind = ui_tabs_hit(w, mx, my, &ti);
    clip.x = L.x0;
    clip.y = 0;
    clip.w = L.avail;
    clip.h = UI_TB_H;
    SDL_RenderSetClipRect(renderer, &clip);
    for (i = 0; i < ui_ntabs; i++) {
        int tx = L.x0 + i * L.tw - L.scroll, active = i == cur, over = kind && kind != 3 && ti == i;

        if (tx + L.tw < L.x0 || tx > L.x0 + L.avail)
            continue;
        bg.x = tx + 2;
        bg.y = 4;
        bg.w = L.tw - 4;
        bg.h = UI_TB_H - 4;
        if (active || over) {                   /* a soft light card for the current tab, a fainter one under the mouse */
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, active ? 46 : 22);
            SDL_RenderFillRect(renderer, &bg);
        }
        if (active) {                           /* the accent line under the current tab */
            bg.y = UI_TB_H - 2;
            bg.h = 2;
            SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255),
                                   av_clip(cfg_bar_b + 40, 0, 255), 235);
            SDL_RenderFillRect(renderer, &bg);
        }
        ui_tab_name(ui_tab_order[i], name, sizeof(name));
        ui_fit_text(name, 13, L.tw - 14 - (ui_ntabs > 1 ? 24 : 0));
        ui_label(tx + 10, cy, name, 13, 235, 235, 235, active ? 240 : 170);
        if (ui_ntabs > 1) {                     /* the close cross */
            int cx = tx + L.tw - 14;

            if (over && kind == 2)
                ui_fan(cx, cy, 9, 0, 6.28318531, 24, 255, 255, 255, 40);
            SDL_SetRenderDrawColor(renderer, 245, 245, 245, (over && kind == 2) ? 255 : (active ? 200 : 130));
            ui_tb_line(cx - 3.5, cy - 3.5, cx + 3.5, cy + 3.5, 1.5);
            ui_tb_line(cx - 3.5, cy + 3.5, cx + 3.5, cy - 3.5, 1.5);
        }
    }
    SDL_RenderSetClipRect(renderer, NULL);
    {                                           /* the + button */
        int px = L.plus_x + 13;

        if (kind == 3)
            ui_fan(px, cy, 11, 0, 6.28318531, 24, 255, 255, 255, 40);
        SDL_SetRenderDrawColor(renderer, 245, 245, 245, kind == 3 ? 255 : 200);
        ui_tb_line(px - 5, cy, px + 5, cy, 1.8);
        ui_tb_line(px, cy - 5, px, cy + 5, 1.8);
    }
}

/* Ctrl+T new tab, Ctrl+W close tab, Ctrl+Tab and Ctrl+Shift+Tab switch. Returns 1 if the key was used. */
static int ui_tab_key(SDL_Event *ev)
{
    int sym = ev->key.keysym.sym, mod = ev->key.keysym.mod, p, n;

    if (!cfg_tabs || !(mod & KMOD_CTRL))
        return 0;
    if (sym == SDLK_t) {
        ui_tab_new();
        return 1;
    }
    if (sym == SDLK_w && ui_ntabs > 1) {
        ui_tab_close_cur();
        return 1;
    }
    if (sym == SDLK_TAB && ui_ntabs > 1) {
        p = ui_tab_cur_pos();
        n = (p + ((mod & KMOD_SHIFT) ? ui_ntabs - 1 : 1)) % ui_ntabs;
        ui_tab_request(ui_tab_order[n]);
        return 1;
    }
    return 0;
}

static void ui_titlebar_draw(VideoState *is)
{
    SDL_Rect row;'''

edit("tab manager and strip code",
r'''static void ui_titlebar_draw(VideoState *is)
{
    SDL_Rect row;''',
TAB_CODE)

edit("title bar draw: tabs instead of the centred title",
r'''    if (is && q_pos >= 0 && q_pos < q_count)    /* the name of what plays, in the middle */
        ui_q_name(q_pos, name, sizeof(name));
    else
        snprintf(name, sizeof(name), "ffplay-custom");
    ui_fit_text(name, 14, w - 2 * (UI_TB_PAD + 2 * UI_TB_BTN + 16));
    ui_label_c(w / 2, cy, name, 14, 235, 235, 235, 210);''',
r'''    if (cfg_tabs) {                             /* v87: the tabs */
        ui_tabs_draw(w, cy);
    } else {                                    /* classic: the name of what plays, in the middle */
        if (is && q_pos >= 0 && q_pos < q_count)
            ui_q_name(q_pos, name, sizeof(name));
        else
            snprintf(name, sizeof(name), "ffplay-custom");
        ui_fit_text(name, 14, w - 2 * (UI_TB_PAD + 2 * UI_TB_BTN + 16));
        ui_label_c(w / 2, cy, name, 14, 235, 235, 235, 210);
    }''')

edit("hit test: tabs are not the drag area",
r'''    if (area->y >= UI_TB_EDGE && area->y < UI_TB_H && area->x >= UI_TB_PAD + UI_TB_BTN && area->x < w - UI_TB_PAD - 2 * UI_TB_BTN)
        return SDL_HITTEST_DRAGGABLE;''',
r'''    if (area->y >= UI_TB_EDGE && area->y < UI_TB_H && area->x >= UI_TB_PAD + UI_TB_BTN && area->x < w - UI_TB_PAD - 2 * UI_TB_BTN) {
        int ti = 0;

        if (ui_tabs_hit(w, area->x, area->y, &ti))
            return SDL_HITTEST_NORMAL;          /* v87: a click on a tab is a click, the empty gutter moves the window */
        return SDL_HITTEST_DRAGGABLE;
    }''')

edit("title bar mouse: declarations",
r'''    int w, h, x, y, hover = 0;

    if (!ui_tb_on || !cur_tab->window''',
r'''    int w, h, x, y, hover = 0, tk, ti = 0;

    if (!ui_tb_on || !cur_tab->window''')

edit("title bar mouse: tab clicks",
r'''    if (ev->type == SDL_MOUSEMOTION) {
        if (hover != ui_tb_hover && is)
            is->force_refresh = 1;
        ui_tb_hover = hover;
        return 0;                               /* the others still see the movement */
    }''',
r'''    tk = ui_tabs_hit(w, x, y, &ti);             /* v87: 1 = a tab, 2 = its cross, 3 = the + button */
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
            else if (tk == 2)
                ui_tab_close(ti);
            else
                ui_tab_request(ui_tab_order[ti]);
            return 1;
        }
        if (ev->button.button == SDL_BUTTON_MIDDLE && tk != 3) {
            ui_tab_close(ti);                   /* middle click closes, like a browser */
            return 1;
        }
    }''')

# ---------------------------------------------------------------- the loops
edit("idle loop: tab keys",
r'''            if (ev.type != SDL_QUIT && ui_prefs_open && ui_prefs_event(NULL, &ev))      /* v46 */
                continue;
''',
r'''            if (ev.type != SDL_QUIT && ui_prefs_open && ui_prefs_event(NULL, &ev))      /* v46 */
                continue;
            if (ev.type == SDL_KEYDOWN && ui_tab_key(&ev))      /* v87: Ctrl+T, Ctrl+W, Ctrl+Tab */
                continue;
''')

edit("idle loop: leave for another tab",
r'''        ui_glass_frame(NULL);
        SDL_Delay(16);
    }
    ui_room_finish();               /* v81: a window that was grown for a panel goes back before the video opens */''',
r'''        if (ui_tab_want >= 0)       /* v87: another tab was asked for: this idle screen is left as it is */
            break;
        ui_glass_frame(NULL);
        SDL_Delay(16);
    }
    if (ui_tab_want >= 0) {
        ui_room_finish();
        ui_idle = 0;
        return;
    }
    ui_room_finish();               /* v81: a window that was grown for a panel goes back before the video opens */''')

edit("event loop: tab keys",
r'''        if (ui_prefs_open && ui_prefs_event(cur_stream, &event))        /* v46: the sliders */
            continue;
        switch (event.type) {''',
r'''        if (ui_prefs_open && ui_prefs_event(cur_stream, &event))        /* v46: the sliders */
            continue;
        if (event.type == SDL_KEYDOWN && ui_tab_key(&event))            /* v87: Ctrl+T, Ctrl+W, Ctrl+Tab */
            continue;
        switch (event.type) {''')

edit("event loop: leave for another tab",
r'''        case SDL_QUIT:
            do_exit(cur_stream);
            break;
        case FF_QUIT_EVENT:''',
r'''        case SDL_QUIT:
            do_exit(cur_stream);
            break;
        case FF_TAB_EVENT:                      /* v87: another tab was asked for: this stream is parked (or closed) */
            if (ui_tab_want >= 0) {
                ui_tab_leave(cur_stream);
                return;
            }
            break;
        case FF_QUIT_EVENT:''')

# ---------------------------------------------------------------- main
edit("main: switch tabs, resume a parked stream",
r'''    for (;;) {
        int next, skip_dir;

        if (q_pos >= 0 && q_pos < q_count && q_sleep_item && q_sleep_item == q_items[q_pos]) {''',
r'''    for (;;) {
        int next, skip_dir;

        ui_tab_apply();                         /* v87: another tab was asked for: it is the current one now */
        if (cur_tab->is) {                      /* v87: its stream was parked: carry on with it */
            is = cur_tab->is;
            ui_tab_resume(is);
            goto ui_run_stream;
        }
        if (q_pos >= 0 && q_pos < q_count && q_sleep_item && q_sleep_item == q_items[q_pos]) {''')

edit("main: a closing tab does not quit the player",
r'''            if (cfg_quit_when_done && q_count > 0 && ui_played_any)
                do_exit(NULL);                  /* something was played and the queue is done */''',
r'''            if (cfg_quit_when_done && q_count > 0 && ui_played_any) {
                if (cfg_tabs && ui_ntabs > 1) { /* v87: with other tabs open only this tab closes */
                    ui_tab_close_cur();
                    continue;
                }
                do_exit(NULL);                  /* something was played and the queue is done */
            }''')

edit("main: run the stream, or leave it parked",
r'''        {
            const void *me = is;

            cur_tab->is = is;                   /* v86: the tab knows its stream */
            event_loop(is);                     /* returns when this item is over */
            cur_tab->is = NULL;''',
r'''ui_run_stream:
        {
            const void *me = is;

            cur_tab->is = is;                   /* v86: the tab knows its stream */
            event_loop(is);                     /* returns when this item is over */
            if (ui_tab_left) {                  /* v87: left for another tab: parked (the stream stays) or closed */
                if (ui_tab_left == 2)
                    cur_tab->is = NULL;
                ui_tab_left = 0;
                continue;
            }
            cur_tab->is = NULL;''')

# ---------------------------------------------------------------- write
if failed:
    print("\n%d of %d edits FAILED: nothing was written" % (failed, done))
    sys.exit(1)
if src != orig:
    open(PATH, "w", encoding="utf-8").write(src)
print("\n%d edits, %d applied now, %d were already in" % (done, changed, done - changed))
