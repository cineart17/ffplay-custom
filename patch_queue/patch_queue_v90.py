#!/usr/bin/env python3
# patch_queue_v90.py - ffplay-custom v90, applied on top of v89 (fftools/ffplay.c of the FFmpeg 6.1.1 tree)
#
#   1. Home button: one global button at the left of the tab strip (General > Home button, default Off).
#      It stops the tab that is shown and returns it to its idle screen. The queue and its position are kept.
#   2. Tab Options: a new row in the right-click menu (tabs layout only) with a side panel.
#      First option: Close tab at end of queue (per tab; what you set also becomes the default for new tabs).
#
# Usage, from ~/build/ffmpeg-6.1.1:   python3 ~/build/patch_queue_v90.py
# Every edit is checked first; if one does not match, nothing is written and the line says FAILED.
import os
import sys

PATH = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"

if not os.path.exists(PATH):
    print("FAILED: %s not found (run this from ~/build/ffmpeg-6.1.1)" % PATH)
    sys.exit(1)

src = open(PATH, encoding="utf-8").read()
applied = 0
already = 0
failed = 0


def patch(desc, old, new, count=1):
    global src, applied, already, failed
    if new in src:
        print("already: " + desc)
        already += 1
        return
    n = src.count(old)
    if n != count:
        print("FAILED: %s (found %d times, expected %d)" % (desc, n, count))
        failed += 1
        return
    src = src.replace(old, new)
    print("ok: " + desc)
    applied += 1


# ---------------------------------------------------------------- the Tab struct and the settings

patch("Tab struct: q_home and close_at_end",
"""    int is_prefs;                       /* v89: 1 = this is the permanent Preferences and Theming tab (no stream, no queue) */
} Tab;""",
"""    int is_prefs;                       /* v89: 1 = this is the permanent Preferences and Theming tab (no stream, no queue) */
    int q_home;                         /* v90: 1 = the Home button sent this tab to its idle screen (Play there goes on with the item it was on) */
    int close_at_end;                   /* v90: Tab Options: 1 = the tab closes when its queue ends */
} Tab;""")

patch("macro q_home",
"""#define q_hold             (cur_tab->q_hold)
""",
"""#define q_hold             (cur_tab->q_hold)
#define q_home             (cur_tab->q_home)
""")

patch("settings variables",
"""static int     cfg_tabs = 1; """,
"""static int     cfg_home = 0;                /* v90: 1 = a Home button at the left of the tab strip */
static int     cfg_tab_close_end = 0;       /* v90: Tab Options default for new tabs: close the tab when its queue ends */
static int     cfg_tabs = 1; """)

patch("settings table: home_button, tab_close_at_end",
"""      "Interface layout", SC_GENERAL, 14 },
""",
"""      "Interface layout", SC_GENERAL, 14 },
    { "home_button", ST_BOOL, &cfg_home, 0, 0, 1, 0,
      "1 = a Home button at the left of the tab strip: it stops the tab that is shown and returns it to its idle screen (the queue is kept), 0 = no Home button",
      "Home button", SC_GENERAL, 15 },
    { "tab_close_at_end", ST_BOOL, &cfg_tab_close_end, 0, 0, 1, 0,
      \"Tab Options: 1 = a tab closes when its queue ends (the last tab never closes, it goes to its idle screen), 0 = it goes to its idle screen. New tabs start with the value last set\" },
""")

# ---------------------------------------------------------------- the Preferences page: one more row (Home button)

patch("UI_PREF_ROWS 15 -> 16",
"""#define UI_PREF_ROWS 15 """,
"""#define UI_PREF_ROWS 16 """)

patch("row name: Home button",
"""    "Interface layout"
};""",
"""    "Interface layout", "Home button"
};""")

patch("search words: Home button",
"""    "interface layout tabs classic strip browser title bar"                                      /* 14 Interface layout */
};""",
"""    "interface layout tabs classic strip browser title bar",                                     /* 14 Interface layout */
    "home button tab strip stop idle screen browser queue"                                       /* 15 Home button (v90) */
};""")

patch("row icon: Home button",
"""UI_IC_DROP, UI_IC_EXPAND, UI_IC_GEAR, UI_IC_DROP, UI_IC_SKIP, UI_IC_FILE };""",
"""UI_IC_DROP, UI_IC_EXPAND, UI_IC_GEAR, UI_IC_DROP, UI_IC_SKIP, UI_IC_FILE,
                                               UI_IC_BOOKMARK };""")

patch("choices of the Home button row",
"""    default:                                    /* the switches: Off and On */""",
"""    case 16:                                    /* v90: Home button */
        snprintf(store[0], 20, "Off");
        snprintf(store[1], 20, "On");
        n = 2;
        *sel = cfg_home ? 1 : 0;
        break;
    default:                                    /* the switches: Off and On */""")

patch("choosing the Home button row",
"""    default: cfg_wheel = av_clip(idx, 0, 2); break;""",
"""    case 16: cfg_home = idx != 0; break;        /* v90: Home button */
    default: cfg_wheel = av_clip(idx, 0, 2); break;""")

# ---------------------------------------------------------------- the right-click menu: Tab Options row

patch("menu: 6 rows, UI_ROW_TABOPT",
"""#define UI_MENU_ITEMS 5         /* rows in the menu */""",
"""#define UI_MENU_ITEMS 6         /* rows in the menu (v90: Tab Options is the sixth id; it is shown after Media Info) */""")

patch("menu: row id",
"""#define UI_ROW_QUIT  4          /* v87: reads Close tab while several tabs are open */
""",
"""#define UI_ROW_QUIT  4          /* v87: reads Close tab while several tabs are open */
#define UI_ROW_TABOPT 5         /* v90: Tab Options (tabs layout only) */
""")

patch("menu: label",
"""                                                    "Preferences...", "Quit" };""",
"""                                                    "Preferences...", "Quit", "Tab Options" };""")

patch("info panel mode variable",
"""static int ui_info_open = 0;    /* 1 while the Media Info panel is showing beside the menu */""",
"""static int ui_info_open = 0;    /* 1 while the Media Info panel is showing beside the menu */
static int ui_info_mode = 0;    /* v90: what that side panel is: 0 = Media Info, 1 = Tab Options (it opens, hovers and closes the same way) */""")

patch("menu build: Tab Options row",
"""    if (cur_tab->is)
        ui_menu_id[n++] = UI_ROW_INFO;
    else
        ui_info_open = 0;
    ui_menu_id[n++] = UI_ROW_PREFS;""",
"""    if (cur_tab->is)
        ui_menu_id[n++] = UI_ROW_INFO;
    else if (!ui_info_mode)
        ui_info_open = 0;
    if (cfg_tabs && !cur_tab->is_prefs)         /* v90: the tabs layout only (the classic layout has no tabs) */
        ui_menu_id[n++] = UI_ROW_TABOPT;
    else if (ui_info_mode)
        ui_info_open = 0;
    ui_menu_id[n++] = UI_ROW_PREFS;""")

patch("menu: where a row is",
"""/* Where the menu rows are: next to the logo on the idle screen, or at the right-click spot */""",
"""/* v90: the place of a row id in the menu, top to bottom (the rows come and go, so the id is not the place) */
static int ui_menu_pos(int id)
{
    int i;

    for (i = 0; i < ui_menu_n; i++)
        if (ui_menu_id[i] == id)
            return i;
    return id;
}

/* Where the menu rows are: next to the logo on the idle screen, or at the right-click spot */""")

# ---------------------------------------------------------------- the side panel: Tab Options

patch("side panel: rect, Tab Options panel, draw",
"""    p.h = 2 * UI_I_PAD + rows * UI_I_ROW;
    if (m.x + m.w + gap + p.w <= ww - 8)
        p.x = m.x + m.w + gap;
    else
        p.x = FFMAX(m.x - gap - p.w, 8);
    p.y = av_clip(m.y + UI_ROW_INFO * UI_MENU_ROW - UI_I_PAD, 8, FFMAX(wh - p.h - 8, 8));
    return p;
}

static void ui_info_draw(int ww, int wh)
{
    int n = ui_info_collect(ui_menu_stream);
    SDL_Rect p = ui_info_rect(ww, wh, n);
    char val[220];
    int rows = (p.h - 2 * UI_I_PAD) / UI_I_ROW, i, cy;

    ui_glass(&p, 22);""",
"""    p.h = ui_info_mode ? ui_tabopt_h() : 2 * UI_I_PAD + rows * UI_I_ROW;
    if (m.x + m.w + gap + p.w <= ww - 8)
        p.x = m.x + m.w + gap;
    else
        p.x = FFMAX(m.x - gap - p.w, 8);
    p.y = av_clip(m.y + (ui_info_mode ? ui_menu_pos(UI_ROW_TABOPT) : UI_ROW_INFO) * UI_MENU_ROW - UI_I_PAD, 8, FFMAX(wh - p.h - 8, 8));
    return p;
}

/* ----- v90: the Tab Options panel: the options of the tab that is shown, one switch each. What is set here is also what
   the next new tab starts with (the saved setting). More options arrive with the patches they need. ----- */
static SDL_Rect ui_tabopt_row(const SDL_Rect *p, int i)
{
    SDL_Rect r;

    r.x = p->x;
    r.y = p->y + UI_I_PAD + i * UI_TO_ROW;
    r.w = p->w;
    r.h = UI_TO_ROW;
    return r;
}

static const char *ui_tabopt_name(int i)
{
    return "Close tab at end of queue";
}

static int ui_tabopt_get(int i)
{
    return cur_tab->close_at_end;
}

static void ui_tabopt_flip(int i)
{
    cur_tab->close_at_end = !cur_tab->close_at_end;
    cfg_tab_close_end = cur_tab->close_at_end;      /* this value is now the one new tabs start with */
    settings_save();
}

/* A click in the panel: a row flips its switch */
static void ui_tabopt_click(const SDL_Rect *p, int x, int y)
{
    int i;

    for (i = 0; i < ui_tabopt_n(); i++) {
        SDL_Rect r = ui_tabopt_row(p, i);

        if (x >= r.x && x < r.x + r.w && y >= r.y && y < r.y + r.h)
            ui_tabopt_flip(i);
    }
}

static void ui_tabopt_draw(int ww, int wh)
{
    SDL_Rect p = ui_info_rect(ww, wh, 1), sw, kn;
    int i, cy, mx, my, on;

    ui_glass(&p, 22);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_GetMouseState(&mx, &my);
    for (i = 0; i < ui_tabopt_n(); i++) {
        SDL_Rect r = ui_tabopt_row(&p, i);
        int hot = mx >= r.x && mx < r.x + r.w && my >= r.y && my < r.y + r.h;

        on = ui_tabopt_get(i);
        cy = r.y + r.h / 2;
        ui_label(r.x + 20, cy, ui_tabopt_name(i), 18, 240, 240, 240, hot ? 255 : 220);
        sw.w = 40;
        sw.h = 20;
        sw.x = r.x + r.w - 20 - sw.w;
        sw.y = cy - sw.h / 2;
        if (on)
            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 235);
        else
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 70);
        ui_pill(&sw);
        kn.w = 14;
        kn.h = 14;
        kn.y = cy - kn.h / 2;
        kn.x = on ? sw.x + sw.w - kn.w - 3 : sw.x + 3;
        SDL_SetRenderDrawColor(renderer, 245, 245, 245, 255);
        ui_pill(&kn);
    }
    ui_label(p.x + 20, p.y + UI_I_PAD + ui_tabopt_n() * UI_TO_ROW + 12, "Also what the next new tab starts with", 14, 190, 190, 190, 170);
}

static void ui_info_draw(int ww, int wh)
{
    int n;
    SDL_Rect p;
    char val[220];
    int rows, i, cy;

    if (ui_info_mode) {                         /* v90: the side panel is the Tab Options */
        ui_tabopt_draw(ww, wh);
        return;
    }
    n = ui_info_collect(ui_menu_stream);
    p = ui_info_rect(ww, wh, n);
    rows = (p.h - 2 * UI_I_PAD) / UI_I_ROW;
    ui_glass(&p, 22);""")

patch("side panel: sizes (before ui_info_rect)",
"""static SDL_Rect ui_info_rect(int ww, int wh, int lines)
{""",
"""#define UI_TO_ROW 40            /* v90: height of one option of the Tab Options panel */

static int ui_tabopt_n(void)    /* how many options the panel has (one for now) */
{
    return 1;
}

static int ui_tabopt_h(void)    /* the panel: the options and a line under them */
{
    return 2 * UI_I_PAD + ui_tabopt_n() * UI_TO_ROW + 24;
}

static SDL_Rect ui_info_rect(int ww, int wh, int lines)
{""")

patch("menu draw: highlight, chevron, icon",
"""        lit = id == ui_menu_hover ||
              (id == UI_ROW_QUEUE && ui_q_open) || (id == UI_ROW_INFO && ui_info_open);""",
"""        lit = id == ui_menu_hover ||
              (id == UI_ROW_QUEUE && ui_q_open) || (id == UI_ROW_INFO && ui_info_open && !ui_info_mode) ||
              (id == UI_ROW_TABOPT && ui_info_open && ui_info_mode);""")

patch("menu draw: icons",
"""{ UI_IC_OPEN, UI_IC_QUEUE, UI_IC_INFO, UI_IC_GEAR, UI_IC_POWER };""",
"""{ UI_IC_OPEN, UI_IC_QUEUE, UI_IC_INFO, UI_IC_GEAR, UI_IC_POWER, UI_IC_FILE };""")

patch("menu draw: chevron",
"""        if (id == UI_ROW_QUEUE || id == UI_ROW_INFO)
            ui_chevron(""",
"""        if (id == UI_ROW_QUEUE || id == UI_ROW_INFO || id == UI_ROW_TABOPT)
            ui_chevron(""")

patch("menu action: Media Info mode, Tab Options row",
"""    if (item == UI_ROW_INFO) {          /* Media Info: show the information panel */
        ui_info_open = 1;
        ui_q_open = 0;
                return;
    }
""",
"""    if (item == UI_ROW_INFO) {          /* Media Info: show the information panel */
        ui_info_mode = 0;
        ui_info_open = 1;
        ui_q_open = 0;
                return;
    }
    if (item == UI_ROW_TABOPT) {        /* v90: Tab Options: the same side panel, with the options of this tab */
        ui_info_mode = 1;
        ui_info_open = 1;
        ui_q_open = 0;
        return;
    }
""")

patch("menu mouse: the panel keeps the mouse, clicks flip a switch",
"""        ip = ui_info_rect(ww, wh, ui_info_collect(is));
        if (x >= ip.x && x < ip.x + ip.w && y >= ip.y && y < ip.y + ip.h) {
            if (ev->type == SDL_MOUSEMOTION)
                ui_menu_hover = UI_ROW_INFO;
            if (is)
                is->force_refresh = 1;
            return 1;
        }""",
"""        ip = ui_info_rect(ww, wh, ui_info_mode ? 1 : ui_info_collect(is));
        if (x >= ip.x && x < ip.x + ip.w && y >= ip.y && y < ip.y + ip.h) {
            if (ev->type == SDL_MOUSEMOTION)
                ui_menu_hover = ui_info_mode ? UI_ROW_TABOPT : UI_ROW_INFO;
            else if (ui_info_mode && ev->type == SDL_MOUSEBUTTONDOWN && ev->button.button == SDL_BUTTON_LEFT)
                ui_tabopt_click(&ip, x, y);     /* v90 */
            if (is)
                is->force_refresh = 1;
            return 1;
        }""")

patch("menu mouse: hovering the rows",
"""        } else if (row == UI_ROW_INFO && !ui_room_cramped()) {
            ui_info_open = 1;       /* hovering "Media Info" opens the information panel */
            ui_q_open = 0;
                    } else {
            if (ui_q_open) {
                p = ui_q_rect(ww, wh);
                if (!ui_q_keep(&r, &p, x, y, UI_ROW_QUEUE))
                    ui_q_open = 0;
            }
            if (ui_info_open) {
                ip = ui_info_rect(ww, wh, ui_info_collect(is));
                if (!ui_q_keep(&r, &ip, x, y, UI_ROW_INFO))
                    ui_info_open = 0;
            }
        }""",
"""        } else if (row == UI_ROW_INFO && !ui_room_cramped()) {
            ui_info_mode = 0;
            ui_info_open = 1;       /* hovering "Media Info" opens the information panel */
            ui_q_open = 0;
        } else if (row == UI_ROW_TABOPT && !ui_room_cramped()) {
            ui_info_mode = 1;       /* v90: hovering "Tab Options" opens its panel */
            ui_info_open = 1;
            ui_q_open = 0;
        } else {
            if (ui_q_open) {
                p = ui_q_rect(ww, wh);
                if (!ui_q_keep(&r, &p, x, y, UI_ROW_QUEUE))
                    ui_q_open = 0;
            }
            if (ui_info_open) {
                ip = ui_info_rect(ww, wh, ui_info_mode ? 1 : ui_info_collect(is));
                if (!ui_q_keep(&r, &ip, x, y, ui_info_mode ? ui_menu_pos(UI_ROW_TABOPT) : UI_ROW_INFO))
                    ui_info_open = 0;
            }
        }""")

# ---------------------------------------------------------------- Home: where Play starts on the idle screen

patch("idle Play start: ui_idle_first()",
"""/* End the file that is playing. The main loop then goes on with whatever queue_next() says. */""",
"""/* v90: where Play on the idle screen starts: the top of the queue; after a sleep stop the next item; after the Home button the
   item the tab was on */
static int ui_idle_first(void)
{
    if (q_hold && q_home && q_pos >= 0 && q_pos < q_count)
        return q_pos;
    return (q_hold && q_pos + 1 < q_count) ? q_pos + 1 : 0;
}

/* End the file that is playing. The main loop then goes on with whatever queue_next() says. */""")

patch("idle Play start: the queue panel and the keys",
"""q_forced = (q_hold && q_pos + 1 < q_count) ? q_pos + 1 : 0;""",
"""q_forced = ui_idle_first();""", count=2)

patch("q_home cleared: idle screen left",
"""    ui_room_finish();               /* v81: a window that was grown for a panel goes back before the video opens */
    q_hold = 0;""",
"""    ui_room_finish();               /* v81: a window that was grown for a panel goes back before the video opens */
    q_hold = 0;
    q_home = 0;""")

patch("q_home cleared: new tabs",
"""    q_hold = 0;
    q_sleep_end = 0;""",
"""    q_hold = 0;
    q_home = 0;
    q_sleep_end = 0;""", count=2)

patch("q_home cleared: queue cleared",
"""    q_hold = 0;
    xf_name = NULL;""",
"""    q_hold = 0;
    q_home = 0;
    xf_name = NULL;""")

# ---------------------------------------------------------------- the tab strip: Home button

patch("strip: Home button size",
"""#define UI_TB_EDGE  5                   /* the top rows stay the window's resize edge */""",
"""#define UI_TB_EDGE  5                   /* the top rows stay the window's resize edge */
#define UI_TB_HX0   (UI_TB_PAD + UI_TB_BTN + 4)     /* v90: the Home button starts where the tabs started */
#define UI_TB_HW    30                  /* v90: its width */
#define UI_TB_HOME  34                  /* v90: the room it takes (the tabs start after it) */""")

patch("strip layout: tabs start after the Home button",
"""    L->x0 = UI_TB_PAD + UI_TB_BTN + 4;""",
"""    L->x0 = UI_TB_PAD + UI_TB_BTN + 4 + (cfg_home ? UI_TB_HOME : 0);""")

patch("strip hit: 4 = the Home button",
"""    if (!cfg_tabs || y < UI_TB_EDGE || y >= UI_TB_H)
        return 0;
    ui_tabs_layout(w, &L);""",
"""    if (!cfg_tabs || y < UI_TB_EDGE || y >= UI_TB_H)
        return 0;
    if (cfg_home && x >= UI_TB_HX0 && x < UI_TB_HX0 + UI_TB_HW)
        return 4;                               /* v90: the Home button (idx is not set) */
    ui_tabs_layout(w, &L);""")

patch("strip hit: comment",
"""3 = the + button (idx = the tab's place) */""",
"""3 = the + button, 4 = the Home button (v90) (idx = the tab's place) */""")

patch("strip draw: the Home button",
"""        ui_tb_line(px - 5, cy, px + 5, cy, 1.8);
        ui_tb_line(px, cy - 5, px, cy + 5, 1.8);
    }
}""",
"""        ui_tb_line(px - 5, cy, px + 5, cy, 1.8);
        ui_tb_line(px, cy - 5, px, cy + 5, 1.8);
    }
    if (cfg_home) {                             /* v90: Home: a small house. It keeps its place and is dimmed when there is nothing to stop */
        int hx = UI_TB_HX0 + UI_TB_HW / 2, can = cur_tab->is && !cur_tab->is_prefs;

        if (kind == 4 && can)
            ui_fan(hx, cy, 12, 0, 6.28318531, 24, 255, 255, 255, 40);
        SDL_SetRenderDrawColor(renderer, 245, 245, 245, can ? (kind == 4 ? 255 : 205) : 80);
        ui_tb_line(hx - 7, cy + 1, hx, cy - 6, 1.6);
        ui_tb_line(hx, cy - 6, hx + 7, cy + 1, 1.6);
        ui_tb_line(hx - 5, cy, hx - 5, cy + 6, 1.6);
        ui_tb_line(hx - 5, cy + 6, hx + 5, cy + 6, 1.6);
        ui_tb_line(hx + 5, cy + 6, hx + 5, cy, 1.6);
    }
}""")

patch("strip click: Home goes",
"""/* Called by event_loop when another tab was asked for: park the stream (or close it, if this tab is closing) */""",
"""/* v90: the Home button: the tab that is shown stops and goes back to its idle screen. Its queue and the place in it are kept, so
   one click on an item of the idle Queue plays it. It is the stop of the sleep timer and of the media keys, with the tab
   remembering it was sent home (Play there goes on with the item it was on). */
static void ui_home_go(VideoState *is)
{
    if (!is || cur_tab->is_prefs || !cfg_tabs)
        return;                                 /* nothing to stop */
    ui_menu_open = 0;
    ui_menu_hover = -1;
    ui_q_open = 0;
    ui_info_open = 0;
    ui_ctx_open = 0;
    ui_q_drag = -1;
    if (ui_tv_on(is))
        ui_tv_exit(is);
    q_hold = 1;
    q_home = 1;
    ui_end_current(is);
}

/* Called by event_loop when another tab was asked for: park the stream (or close it, if this tab is closing) */""")

patch("strip mouse: left click on Home",
"""            if (tk == 3)
                ui_tab_new();
            else if (tk == 2)""",
"""            if (tk == 3)
                ui_tab_new();
            else if (tk == 4)
                ui_home_go(is);                 /* v90 */
            else if (tk == 2)""")

patch("strip mouse: middle click is not Home",
"""if (ev->button.button == SDL_BUTTON_MIDDLE && tk != 3) {""",
"""if (ev->button.button == SDL_BUTTON_MIDDLE && tk != 3 && tk != 4) {""")

# ---------------------------------------------------------------- Close tab at end of queue; defaults for new tabs

patch("main loop: close the tab when its queue ends",
"""                do_exit(NULL);                  /* something was played and the queue is done */
            }
            ui_idle_loop();                     /* nothing to play: idle screen */""",
"""                do_exit(NULL);                  /* something was played and the queue is done */
            }
            if (cur_tab->close_at_end && cfg_tabs && ui_tab_media_n() > 1 && q_count > 0 && ui_played_any) {
                ui_tab_close_cur();             /* v90: Tab Options: this tab closes when its queue ends (the last tab never does: it goes idle) */
                continue;
            }
            ui_idle_loop();                     /* nothing to play: idle screen */""")

patch("new tabs start with the saved default",
"""    t->is_prefs = 0;                            /* v89 */""",
"""    t->is_prefs = 0;                            /* v89 */
    t->close_at_end = cfg_tab_close_end;        /* v90: Tab Options: the copy above would carry this tab's own value over */""")

patch("Preferences tab has no Tab Options",
"""    t->is_prefs = 1;
""",
"""    t->is_prefs = 1;
    t->close_at_end = 0;                        /* v90 */
""")

patch("first tab starts with the saved default",
"""    settings_load();
    ui_key_load();""",
"""    settings_load();
    ui_tabs[0].close_at_end = cfg_tab_close_end;    /* v90: Tab Options default */
    ui_key_load();""")

if failed:
    print("FAILED: %d edit(s) did not match, nothing was written" % failed)
    sys.exit(1)

if applied:
    open(PATH, "w", encoding="utf-8").write(src)
    print("Done: %d edit(s) applied, %d already there" % (applied, already))
else:
    print("Already applied: %d edit(s) were there" % already)
