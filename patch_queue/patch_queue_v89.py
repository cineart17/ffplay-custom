#!/usr/bin/env python3
# patch_queue_v89.py -- the plan's v88: Preferences and Theming in one permanent first tab.
# Run it from ~/build/ffmpeg-6.1.1 (it patches fftools/ffplay.c), or give the path of ffplay.c as the first argument.
import sys

SRC = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
s = open(SRC, encoding="utf-8").read()
applied = 0
already = 0


def patch(name, old, new):
    global s, applied, already
    if s.count(old) == 0 and s.count(new) >= 1:
        already += 1
        print("already: " + name)
        return
    n = s.count(old)
    if n != 1:
        print("FAILED: %s (the old text was found %d times, it must be exactly 1)" % (name, n))
        sys.exit(1)
    s = s.replace(old, new, 1)
    applied += 1
    print("ok: " + name)


# ---------------------------------------------------------------------------------------------------------------------------
# 1. The Tab knows if it is the Preferences and Theming tab
patch("tab struct: is_prefs",
r"""    int parked_paused;                  /* v87: 1 = the tab was left while playing, so it was paused (coming back plays it on) */
} Tab;""",
r"""    int parked_paused;                  /* v87: 1 = the tab was left while playing, so it was paused (coming back plays it on) */
    int is_prefs;                       /* v89: 1 = this is the permanent Preferences and Theming tab (no stream, no queue) */
} Tab;""")

patch("forward declarations for the tab code",
r"""static void ui_tab_close_cur(void);

#define renderer           (cur_tab->renderer)""",
r"""static void ui_tab_close_cur(void);
static void ui_tab_request(int slot);           /* v89: the menu code is above the tab code */
static int ui_tab_media_n(void);
static void ui_tabs_switched(void);
static int ui_ptab_slot = -1;                   /* v89: the slot of the Preferences and Theming tab (-1 = there is none) */
static int ui_last_media = 0;                   /* v89: the slot of the tab that was shown last that plays things */

#define renderer           (cur_tab->renderer)""")

# ---------------------------------------------------------------------------------------------------------------------------
# 2. The Preferences page can be docked in a tab
patch("docked helper",
r"""static int ui_prefs_open = 0;       /* 1 while the Preferences panel is showing */""",
r"""static int ui_prefs_open = 0;       /* 1 while the Preferences panel is showing */
#define UI_PT_TOP 36                    /* v89: where the docked page starts: under the 30 px tab strip */
/* v89: 1 while the Preferences are the page of the permanent tab: no overlay, nothing closes it, it fills the window */
#define ui_docked() (cfg_tabs && cur_tab->is_prefs)""")

patch("prefs rect: the docked page fills the window under the strip",
r"""    SDL_Rect p;
    int avail = wh - 16;

    if (avail >= 76 + UI_PREF_SHOWN * 52 + 52) {         /* room enough: the full size */""",
r"""    SDL_Rect p;
    int avail = wh - 16, top = 0;

    if (ui_docked()) {                                  /* v89: the page of the permanent tab: the room under the strip */
        top = is_full_screen ? 8 : UI_PT_TOP;
        avail = wh - top - 8;
    }
    if (avail >= 76 + UI_PREF_SHOWN * 52 + 52) {         /* room enough: the full size */""")

patch("prefs rect: docked height and place",
r"""    p.h = UI_PREF_HEAD + UI_PREF_SHOWN * UI_PREF_ROW + UI_PREF_FOOT;
    p.x = (ww - p.w) / 2;
    p.y = FFMAX((wh - p.h) / 2, 4);
    return p;""",
r"""    p.h = UI_PREF_HEAD + UI_PREF_SHOWN * UI_PREF_ROW + UI_PREF_FOOT;
    p.x = (ww - p.w) / 2;
    p.y = FFMAX((wh - p.h) / 2, 4);
    if (ui_docked()) {                                  /* v89: as tall as the room is; the page scrolls when it has more */
        p.h = FFMAX(avail, UI_PREF_HEAD + 3 * UI_PREF_ROW + UI_PREF_FOOT);
        p.y = top;
    }
    return p;""")

patch("title of the panel: a function of the panel's width",
r"""static void ui_ps_geom(const SDL_Rect *p, SDL_Rect *box, SDL_Rect *xb)""",
r"""/* v89: the title of the panel: the docked page is the tab's own page (the short name when the panel is narrow) */
static const char *ui_pref_head_title(const SDL_Rect *p)
{
    return (ui_docked() && p->w >= 640) ? "Preferences and Theming" : "Preferences";
}

static void ui_ps_geom(const SDL_Rect *p, SDL_Rect *box, SDL_Rect *xb)""")

patch("search box: left limit follows the title",
r"""left = p->x + ui_pr_mg + ui_text_width("Preferences", ui_pr_tpx) + 24, w;""",
r"""left = p->x + ui_pr_mg + ui_text_width(ui_pref_head_title(p), ui_pr_tpx) + 24, w;""")

patch("prefs draw: the title",
r"""    ui_label(p.x + ui_pr_mg, p.y + UI_PREF_HEAD / 2 + 4, "Preferences", ui_pr_tpx, 245, 245, 245, 255);""",
r"""    ui_label(p.x + ui_pr_mg, p.y + UI_PREF_HEAD / 2 + 4, ui_pref_head_title(&p), ui_pr_tpx, 245, 245, 245, 255);""")

patch("prefs draw: the hint at the bottom",
r"""        ui_label(p.x + ui_pr_mg, p.y + p.h - UI_PREF_FOOT / 2, "Type to search. Click a choice, scroll sideways for more. Drag the sliders. Esc closes.",
             15, 170, 170, 170, 255);""",
r"""        ui_label(p.x + ui_pr_mg, p.y + p.h - UI_PREF_FOOT / 2, ui_docked() ?
                 "Type to search. Click a choice, scroll sideways for more. Drag the sliders. Esc clears the search." :
                 "Type to search. Click a choice, scroll sideways for more. Drag the sliders. Esc closes.",
             15, 170, 170, 170, 255);""")

patch("prefs mouse: a click outside does not close the docked page",
r"""            ui_cp_blur();
            ui_prefs_open = 0;                  /* right-click or a click outside closes it */""",
r"""            ui_cp_blur();
            if (!ui_docked())
                ui_prefs_open = 0;              /* right-click or a click outside closes it (v89: not the page of the permanent tab) */""")

# ---------------------------------------------------------------------------------------------------------------------------
# 3. Interface layout: Tabs shows the permanent tab, Classic goes back to the overlay
patch("interface layout choice calls ui_tabs_switched",
r"""    case 15: cfg_tabs = idx == 0; break;        /* v88: Interface layout: Tabs or Classic (the other tabs wait, paused) */""",
r"""    case 15:                                    /* v88: Interface layout: Tabs or Classic (the other tabs wait, paused) */
        cfg_tabs = idx == 0;
        ui_tabs_switched();                     /* v89: Tabs: the Preferences and Theming tab appears and opens; Classic: the overlay again */
        break;""")

# ---------------------------------------------------------------------------------------------------------------------------
# 4. The right-click menu: Close tab / Quit count the tabs that play things, Preferences goes to the permanent tab
patch("menu text: Close tab",
r"""    if (id == UI_ROW_QUIT && cfg_tabs && ui_ntabs > 1)
        return "Close tab";""",
r"""    if (id == UI_ROW_QUIT && cfg_tabs && ui_tab_media_n() > 1)      /* v89: the permanent Preferences tab does not count */
        return "Close tab";""")

patch("menu click: Preferences and Close tab",
r"""        if (item == UI_ROW_PREFS) {
        ui_prefs_open = 1;
        ui_prefs_hover = -1;
    } else if (cfg_tabs && ui_ntabs > 1) {
        ui_tab_close_cur();         /* v87: several tabs: this one closes */""",
r"""        if (item == UI_ROW_PREFS) {
        if (cfg_tabs && ui_ptab_slot >= 0 && !cur_tab->is_prefs) {
            ui_tab_request(ui_ptab_slot);   /* v89: Preferences is the permanent first tab */
        } else {
            ui_prefs_open = 1;              /* the classic layout: the overlay */
            ui_prefs_hover = -1;
        }
    } else if (cfg_tabs && ui_tab_media_n() > 1) {
        ui_tab_close_cur();         /* v87: several tabs: this one closes */""")

# ---------------------------------------------------------------------------------------------------------------------------
# 5. The tab code
patch("tab new: a helper for the volume of another tab",
r"""static void ui_tab_new(void)                    /* a new tab next to this one, on the idle screen with Open media */""",
r"""static int ui_tab_vol(int slot)                 /* v89: the volume of the tab in this slot (the field names are macros of the current tab) */
{
    Tab *keep = cur_tab;
    int v;

    cur_tab = &ui_tabs[slot];
    v = cur_tab->is ? cur_tab->is->audio_volume : ui_session_volume;
    cur_tab = keep;
    return v;
}

static void ui_tab_new(void)                    /* a new tab next to this one, on the idle screen with Open media */""")

patch("tab new: the copy is no Preferences tab, the volume comes from the last tab that played",
r"""    vol = keep->is ? keep->is->audio_volume : ui_session_volume;     /* the volume carries over */
    t = &ui_tabs[s];
    *t = *keep;                                 /* the window and the renderer are shared; the rest is made empty below */""",
r"""    vol = keep->is ? keep->is->audio_volume : ui_session_volume;     /* the volume carries over */
    if (keep->is_prefs && ui_last_media >= 0 && ui_tabs[ui_last_media].used)    /* v89: from the Preferences tab: the tab it came from */
        vol = ui_tab_vol(ui_last_media);
    t = &ui_tabs[s];
    *t = *keep;                                 /* the window and the renderer are shared; the rest is made empty below */""")

patch("tab new: is_prefs cleared",
r"""    t->is = NULL;
    t->used = 1;
    t->parked_paused = 0;
    p = ui_tab_cur_pos() + 1;""",
r"""    t->is = NULL;
    t->used = 1;
    t->parked_paused = 0;
    t->is_prefs = 0;                            /* v89 */
    p = ui_tab_cur_pos() + 1;""")

patch("tab close: never the Preferences tab, never the last tab that plays things",
r"""    int slot, to;

    if (ui_ntabs <= 1 || pos < 0 || pos >= ui_ntabs)
        return;
    slot = ui_tab_order[pos];
    if (&ui_tabs[slot] == cur_tab) {""",
r"""    int slot, to;

    if (ui_ntabs <= 1 || pos < 0 || pos >= ui_ntabs)
        return;
    slot = ui_tab_order[pos];
    if (slot == ui_ptab_slot || ui_tab_media_n() <= 1)      /* v89: the Preferences tab stays, and so does the last tab that plays things */
        return;
    if (&ui_tabs[slot] == cur_tab) {""")

patch("tab apply: remember the tab that plays things",
r"""    cur_tab = ui_tabs[to].used ? &ui_tabs[to] : &ui_tabs[ui_tab_order[0]];
    ui_menu_open = 0;""",
r"""    cur_tab = ui_tabs[to].used ? &ui_tabs[to] : &ui_tabs[ui_tab_order[0]];
    if (!cur_tab->is_prefs)
        ui_last_media = (int)(cur_tab - ui_tabs);   /* v89: where the Preferences tab sends a file that is opened from outside */
    ui_menu_open = 0;""")

patch("tab name",
r"""    snprintf(out, size, "New tab");
    if (t->is) {""",
r"""    snprintf(out, size, "New tab");
    if (t->is_prefs) {                          /* v89 */
        snprintf(out, size, "Preferences and Theming");
        return;
    }
    if (t->is) {""")

patch("tabs hit: the cross only on a tab that can close",
r"""                *idx = i;
                return (ui_ntabs > 1 && x >= tx + L.tw - 24) ? 2 : 1;""",
r"""                *idx = i;
                return (ui_tab_order[i] != ui_ptab_slot && ui_tab_media_n() > 1 && x >= tx + L.tw - 24) ? 2 : 1;    /* v89: the Preferences tab has no cross */""")

patch("tabs draw: gear, short name, no cross on the Preferences tab",
r"""        ui_tab_name(ui_tab_order[i], name, sizeof(name));
        ui_fit_text(name, 13, L.tw - 14 - (ui_ntabs > 1 ? 24 : 0));
        ui_label(tx + 10, cy, name, 13, 235, 235, 235, active ? 240 : 170);
        if (ui_ntabs > 1) {                     /* the close cross */""",
r"""        int pref = ui_tab_order[i] == ui_ptab_slot, cross = !pref && ui_tab_media_n() > 1, lx = tx + 10;

        ui_tab_name(ui_tab_order[i], name, sizeof(name));
        if (pref) {                             /* v89: a gear, and the short name when the tab is narrow */
            lx += 22;
            ui_icon(UI_IC_GEAR, tx + 10, cy, 15, 245, 245, 245, active ? 240 : 180);
            if (ui_text_width(name, 13) > L.tw - 14 - 22)
                snprintf(name, sizeof(name), "Prefs + Theming");
        }
        ui_fit_text(name, 13, L.tw - 14 - (pref ? 22 : 0) - (cross ? 24 : 0));
        ui_label(lx, cy, name, 13, 235, 235, 235, active ? 240 : 170);
        if (cross) {                            /* the close cross */""")

patch("tab keys: Ctrl+W never closes the Preferences tab, Ctrl+comma goes to it",
r"""    if (sym == SDLK_w && ui_ntabs > 1) {
        ui_tab_close_cur();
        return 1;
    }""",
r"""    if (sym == SDLK_w && (cur_tab->is_prefs || ui_tab_media_n() > 1)) {
        if (!cur_tab->is_prefs)
            ui_tab_close_cur();                 /* v89: the Preferences tab stays; so does the last tab that plays things (Ctrl+W is the old key then) */
        return 1;
    }
    if (sym == SDLK_COMMA && ui_ptab_slot >= 0) {   /* v89: Ctrl+, = Preferences and Theming */
        ui_tab_request(ui_ptab_slot);
        return 1;
    }""")

patch("tab functions: count, make, switched, loop",
r"""/* Free a tab that nothing runs in any more (its stream is closed here if it was parked) */
static void ui_tab_destroy(int slot)""",
r"""/* ----- v89: the permanent Preferences and Theming tab -----
   One tab that is always first and cannot be closed. It has no stream and no queue: it shows the Preferences page (the same
   page, categories, search, colours and control bar editor as the overlay) filling the window under the strip. The overlay
   is kept for the classic layout. The tab is made when the tabs layout is on; the classic layout hides it and the tabs
   that were open wait. */
static int ui_tab_media_n(void)                 /* how many tabs play things (the Preferences tab is not one) */
{
    return ui_ntabs - (ui_ptab_slot >= 0 ? 1 : 0);
}

static int ui_ptab_media(void)                  /* the slot of a tab that plays things: the one that was shown last, else the first */
{
    int i;

    if (ui_last_media >= 0 && ui_last_media < UI_TAB_MAX && ui_tabs[ui_last_media].used && !ui_tabs[ui_last_media].is_prefs)
        return ui_last_media;
    for (i = 0; i < ui_ntabs; i++)
        if (ui_tab_order[i] != ui_ptab_slot)
            return ui_tab_order[i];
    return -1;
}

static void ui_ptab_make(void)                  /* the Preferences and Theming tab, first in the strip */
{
    Tab *t, *keep = cur_tab;
    int s, i;

    if (ui_ptab_slot >= 0 || ui_ntabs >= UI_TAB_MAX || !keep->window)
        return;
    for (s = 0; s < UI_TAB_MAX && ui_tabs[s].used; s++)
        ;
    if (s >= UI_TAB_MAX)
        return;
    t = &ui_tabs[s];
    *t = *keep;                                 /* the window and the renderer are shared; the rest is made empty (the field names are macros of the current tab) */
    cur_tab = t;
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
    ui_session_volume = -1;
    cur_tab = keep;
    t->is = NULL;
    t->used = 1;
    t->parked_paused = 0;
    t->is_prefs = 1;
    for (i = ui_ntabs; i > 0; i--)
        ui_tab_order[i] = ui_tab_order[i - 1];
    ui_tab_order[0] = s;
    ui_ntabs++;
    ui_ptab_slot = s;
}

/* The Interface layout was changed in the Preferences. Tabs: the tab appears and the page moves into it (it is the same page, so
   the category and the search stay). Classic: if the page is the tab's, the tab that plays things comes back with the page as
   the overlay. */
static void ui_tabs_switched(void)
{
    if (cfg_tabs) {
        ui_ptab_make();
        if (ui_ptab_slot >= 0 && !cur_tab->is_prefs) {
            ui_prefs_open = 0;
            ui_tab_request(ui_ptab_slot);
        }
    } else if (cur_tab->is_prefs) {
        int to = ui_ptab_media();

        if (to >= 0)
            ui_tab_request(to);
    }
}

/* Free a tab that nothing runs in any more (its stream is closed here if it was parked) */
static void ui_tab_destroy(int slot)""")

patch("the loop of the Preferences tab",
r"""/* The idle screen: logo and menu. Returns when something has been added to the queue. */
static void ui_idle_loop(void)""",
r"""/* The loop of the Preferences tab: what the idle screen's loop does, with the page in place of the menu. Returns when another
   tab was asked for. */
static void ui_ptab_loop(void)
{
    SDL_Event ev;

    if (!cur_tab->window)
        do_exit(NULL);
    if (cursor_hidden) {
        SDL_ShowCursor(1);
        cursor_hidden = 0;
    }
    SDL_SetWindowTitle(cur_tab->window, "ffplay-custom - Preferences and Theming");
    ui_idle = 1;
    ui_menu_open = 0;
    ui_menu_hover = -1;
    ui_q_open = 0;
    ui_info_open = 0;
    ui_ctx_open = 0;
    ui_q_drag = -1;
    ui_prefs_open = 1;                          /* the page is the tab: it is always showing */
    ui_prefs_hover = -1;
    while (ui_tab_want < 0) {
        if (access(ui_inbox_path, F_OK) == 0) { /* a file was opened from outside: the tab that plays things takes it */
            int to = ui_ptab_media();

            if (to >= 0)
                ui_tab_request(to);
        }
        ui_room_tick();                         /* v81: a window that is too small for the page grows, and goes back */
        ui_prefs_open = 1;
        while (SDL_PollEvent(&ev)) {
            if (ev.type != SDL_QUIT && ui_apl_event(NULL, &ev))
                continue;
            if (ev.type != SDL_QUIT && ui_prefs_event(NULL, &ev))
                continue;
            if (ev.type == SDL_KEYDOWN && ui_tab_key(&ev))
                continue;
            switch (ev.type) {
            case SDL_QUIT:
                do_exit(NULL);
                break;
            case SDL_KEYDOWN:
                ev.key.keysym.sym = ui_key_translate(ev.key.keysym.sym);
                if (ev.key.keysym.sym == SDLK_ESCAPE && is_full_screen)
                    toggle_full_screen(NULL);
                break;
            case SDL_WINDOWEVENT:
                if (ev.window.event == SDL_WINDOWEVENT_SIZE_CHANGED && !ui_room_busy()) {
                    screen_width  = ev.window.data1;
                    screen_height = ev.window.data2;
                    ui_note_size(ev.window.data1, ev.window.data2);
                }
                break;
            case SDL_MOUSEBUTTONDOWN:
            case SDL_MOUSEMOTION:
            case SDL_MOUSEBUTTONUP:
                if (ev.type != SDL_MOUSEBUTTONUP && ui_titlebar_mouse(NULL, &ev))
                    break;                      /* the strip: the tabs, the buttons */
                if (ui_window_mouse(NULL, &ev))
                    break;                      /* the edges and corners resize the window */
                ui_prefs_mouse(NULL, &ev);
                break;
            default:
                break;
            }
            if (ui_tab_want >= 0)
                break;
        }
        if (ui_tab_want >= 0)
            break;
        ui_glass_frame(NULL);
        SDL_Delay(16);
    }
    ui_room_finish();
    ui_idle = 0;
    if (cfg_tabs)
        ui_prefs_open = 0;                      /* Classic keeps it open: it is the overlay of the tab that comes next */
}

/* The idle screen: logo and menu. Returns when something has been added to the queue. */
static void ui_idle_loop(void)""")

# ---------------------------------------------------------------------------------------------------------------------------
# 6. main()
patch("main: the tab loop and the closing of a finished tab",
r"""        ui_tab_apply();                         /* v87: another tab was asked for: it is the current one now */
        if (cur_tab->is) {                      /* v87: its stream was parked: carry on with it */""",
r"""        ui_tab_apply();                         /* v87: another tab was asked for: it is the current one now */
        if (cur_tab->is_prefs) {                /* v89: the Preferences and Theming tab: its page, until another tab is asked for */
            ui_ptab_loop();
            continue;
        }
        if (cur_tab->is) {                      /* v87: its stream was parked: carry on with it */""")

patch("main: quit when done closes only a tab that plays things",
r"""                if (cfg_tabs && ui_ntabs > 1) { /* v87: with other tabs open only this tab closes */""",
r"""                if (cfg_tabs && ui_tab_media_n() > 1) { /* v87: with other tabs open only this tab closes (v89: the Preferences tab is not one) */""")

patch("main: the Preferences tab is made with the window",
r"""        SDL_SetWindowHitTest(cur_tab->window, ui_hit_test, NULL);        /* the title bar moves the window: the window manager does it */
    }
""",
r"""        SDL_SetWindowHitTest(cur_tab->window, ui_hit_test, NULL);        /* the title bar moves the window: the window manager does it */
    }
    if (cfg_tabs && cur_tab->window)
        ui_ptab_make();                         /* v89: Preferences and Theming, first in the strip; the player opens on its own tab next to it */
""")

# ---------------------------------------------------------------------------------------------------------------------------
if applied == 0 and already > 0:
    print("Already applied")
else:
    open(SRC, "w", encoding="utf-8").write(s)
    print("Done: %d edits%s" % (applied, (", %d were there already" % already) if already else ""))
