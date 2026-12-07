#!/usr/bin/env python3
# patch_queue_v96b.py - ffplay-custom v96 -> v96b
# Run from ~/build/ffmpeg-6.1.1 (it patches fftools/ffplay.c).
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()

if "v96b: " in src and "ui_drop_draw" in src:
    print("Already applied")
    sys.exit(0)
if "v96: " not in src or "ui_set_title" not in src:
    print("FAILED: this is not v96 (apply patch_queue_v96.py first)")
    sys.exit(1)

n_ok = 0


def patch(label, old, new, count=1):
    global src, n_ok
    c = src.count(old)
    if c != count:
        print("FAILED: %s (found %d, wanted %d)" % (label, c, count))
        sys.exit(1)
    src = src.replace(old, new)
    n_ok += 1
    print("ok: " + label)


# ======================================================================= Playback panel: order, no "This tab" text
patch("panel: option order",
      r'''            static const int shown[3] = { 0, 1, 3 };    /* v96: close at end, pause when switching, continue in PiP */''',
      r'''            static const int shown[3] = { 3, 1, 0 };    /* v96b: continue in PiP, pause when switching, close at end */''')

patch("panel: the head row is only a thin line",
      r'''        ui_pb_add(r, &n, UI_PB_TABHEAD, 0, UI_PB_HEAD);''',
      r'''        ui_pb_add(r, &n, UI_PB_TABHEAD, 0, 14);                 /* v96b: no "This tab" text any more, only the line between the parts */''')

patch("panel: head row draws the line only",
      r'''            sep.y = r.y + 2;
            sep.w = p.w - 32;
            sep.h = 1;
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 40);
            SDL_RenderFillRect(renderer, &sep);
            ui_label(p.x + 20, r.y + r.h / 2 + 2, "This tab", 16, 240, 240, 240, 235);
            ui_label(p.x + p.w - 20 - ui_text_width("also the default for new tabs", 14), r.y + r.h / 2 + 2, "also the default for new tabs", 14,
                     190, 190, 190, 170);
            break;''',
      r'''            sep.y = r.y + r.h / 2;                      /* v96b */
            sep.w = p.w - 32;
            sep.h = 1;
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 40);
            SDL_RenderFillRect(renderer, &sep);
            break;''')

# ======================================================================= Continue in PiP: a saved default for new tabs
patch("pip default: variable",
      r'''static int     cfg_tab_pause_switch = 0;    /* v94: Tab Options default for new tabs: pause the tab when it is left */''',
      r'''static int     cfg_tab_pause_switch = 0;    /* v94: Tab Options default for new tabs: pause the tab when it is left */
static int     cfg_tab_pip_cont = 0;        /* v96b: Tab Options default for new tabs: leaving the tab moves it to a PiP window */''')

patch("pip default: panel switch keeps it",
      r'''        cur_tab->pip_cont = !cur_tab->pip_cont;     /* (not saved: a new tab always starts with it off) */''',
      r'''        cur_tab->pip_cont = !cur_tab->pip_cont;
        cfg_tab_pip_cont = cur_tab->pip_cont;       /* v96b: saved: new tabs start with the value last set */''')

patch("pip default: new tab",
      r'''    t->pip_cont = 0;                            /* v95: always off in a new tab */''',
      r'''    t->pip_cont = cfg_tab_pip_cont;             /* v96b: the value last set (Preferences > Playback or the Playback panel) */''')

patch("pip default: first tab",
      r'''    ui_tabs[0].resume = 1;                          /* v96 */''',
      r'''    ui_tabs[0].resume = 1;                          /* v96 */
    ui_tabs[0].pip_cont = cfg_tab_pip_cont;         /* v96b */''')

# ======================================================================= Preferences: the Playback category
patch("prefs: categories",
      r'''enum { SC_GENERAL, SC_APPEARANCE, SC_COLOURS, SC_BAR, SC_N };      /* the categories of the Preferences page */
static const char *const ui_cat_name[SC_N] = { "General", "Appearance", "Colours", "Control bar" };''',
      r'''enum { SC_GENERAL, SC_PLAYBACK, SC_APPEARANCE, SC_COLOURS, SC_BAR, SC_N };      /* the categories of the Preferences page (v96b: Playback) */
static const char *const ui_cat_name[SC_N] = { "General", "Playback", "Appearance", "Colours", "Control bar" };''')

patch("prefs: category icons",
      r'''static const int ui_cat_ic[SC_N] = { UI_IC_GEAR, UI_IC_EYE, UI_IC_DROP, UI_IC_SKIP };      /* v90c: General, Appearance, Colours, Control bar */''',
      r'''static const int ui_cat_ic[SC_N] = { UI_IC_GEAR, UI_IC_PLAY, UI_IC_EYE, UI_IC_DROP, UI_IC_SKIP };      /* v90c, v96b: General, Playback, Appearance, Colours, Control bar */''')

patch("prefs table: Volume step",
      r'''      "Volume step", SC_GENERAL, 0 },''',
      r'''      "Volume step", SC_PLAYBACK, 0 },''')
patch("prefs table: Remember volume",
      r'''      "Remember volume", SC_GENERAL, 4 },''',
      r'''      "Remember volume", SC_PLAYBACK, 4 },''')
patch("prefs table: Quit when the queue ends",
      r'''      "Quit when the queue ends", SC_GENERAL, 5 },''',
      r'''      "Quit when the queue ends", SC_PLAYBACK, 5 },''')
patch("prefs table: Dropping a file",
      r'''      "Dropping a file", SC_GENERAL, 16 },''',
      r'''      "Dropping a file", SC_PLAYBACK, 16 },''')
patch("prefs table: Resume files",
      r'''      "Resume files", SC_GENERAL, 17 },''',
      r'''      "Resume files", SC_PLAYBACK, 17 },''')
patch("prefs table: Ask before resuming",
      r'''      "Ask before resuming", SC_GENERAL, 18 },''',
      r'''      "Ask before resuming", SC_PLAYBACK, 18 },''')
patch("prefs table: Resume files longer than",
      r'''      "Resume files longer than", SC_GENERAL, 19 },''',
      r'''      "Resume files longer than", SC_PLAYBACK, 19 },''')

patch("prefs table: Close tab at queue end row",
      r'''0 = it goes to its idle screen. New tabs start with the value last set" },''',
      r'''0 = it goes to its idle screen. New tabs start with the value last set",
      "Close tab at queue end", SC_PLAYBACK, 20 },''')

patch("prefs table: Pause row and the new PiP setting",
      r'''0 = it keeps playing in the background. New tabs start with the value last set" },''',
      r'''0 = it keeps playing in the background. New tabs start with the value last set",
      "Pause on tab switch", SC_PLAYBACK, 21 },
    { "tab_pip_continue", ST_BOOL, &cfg_tab_pip_cont, 0, 0, 1, 0,
      "Tab Options: 1 = leaving a tab moves it to a picture in picture window, where it plays on, 0 = it stays in its tab. New tabs start with the value last set",
      "Continue in PiP on switch", SC_PLAYBACK, 22 },''')

patch("prefs rows: three more",
      r'''#define UI_PREF_ROWS 20 ''',
      r'''#define UI_PREF_ROWS 23 ''')

patch("prefs rows: names",
      r'''"Interface layout", "Home button", "Dropping a file", "Resume files", "Ask before resuming", "Resume files longer than"
};''',
      r'''"Interface layout", "Home button", "Dropping a file", "Resume files", "Ask before resuming", "Resume files longer than",
    "Close tab at queue end", "Pause on tab switch", "Continue in PiP on switch"                /* v96b */
};''')

patch("prefs rows: search words",
      r'''audiobook"           /* 19 Resume files longer than (v94c) */
};''',
      r'''audiobook",          /* 19 Resume files longer than (v94c) */
    "tab close end queue finish new tabs default",                                               /* 20 Close tab at queue end (v96b) */
    "tab pause switch leave background new tabs default",                                        /* 21 Pause on tab switch (v96b) */
    "tab pip picture window small continue switch leave new tabs default"                        /* 22 Continue in PiP on switch (v96b) */
};''')

patch("prefs rows: icons",
      r'''UI_IC_HOME, UI_IC_OPEN, UI_IC_BOOKMARK, UI_IC_BOOKMARK, UI_IC_VIDEO };''',
      r'''UI_IC_HOME, UI_IC_OPEN, UI_IC_BOOKMARK, UI_IC_BOOKMARK, UI_IC_VIDEO,
                                               UI_IC_POWER, UI_IC_MOON, UI_IC_PIP };       /* v96b: the three tab defaults */''')

patch("prefs rows: choices",
      r'''    default:                                    /* the switches: Off and On */''',
      r'''    case 21:                                    /* v96b: Close tab at queue end */
    case 22:                                    /* Pause on tab switch */
    case 23:                                    /* Continue in PiP on switch */
        snprintf(store[0], 20, "Off");
        snprintf(store[1], 20, "On");
        n = 2;
        *sel = (row == 21 ? cfg_tab_close_end : row == 22 ? cfg_tab_pause_switch : cfg_tab_pip_cont) ? 1 : 0;
        break;
    default:                                    /* the switches: Off and On */''')

patch("prefs rows: choose",
      r'''    case 20: cfg_resume_min = ui_res_mins[av_clip(idx, 0, 5)]; break;   /* v94c: Resume files longer than */
    default: cfg_wheel = av_clip(idx, 0, 2); break;''',
      r'''    case 20: cfg_resume_min = ui_res_mins[av_clip(idx, 0, 5)]; break;   /* v94c: Resume files longer than */
    case 21: cfg_tab_close_end = idx != 0; break;       /* v96b: what new tabs start with */
    case 22: cfg_tab_pause_switch = idx != 0; break;
    case 23: cfg_tab_pip_cont = idx != 0; break;
    default: cfg_wheel = av_clip(idx, 0, 2); break;''')

# ======================================================================= The picker: the right click menu of a folder
patch("picker: Open folder is gone, a new tab instead",
      r'''enum { UI_PK_A_PLAY, UI_PK_A_ADD, UI_PK_A_ENTER, UI_PK_A_NEXT,''',
      r'''enum { UI_PK_A_PLAY, UI_PK_A_ADD, UI_PK_A_NEWTAB, UI_PK_A_NEXT,''')

patch("picker: folder menu rows",
      r'''        ui_pk_cm_item("Open folder", UI_PK_A_ENTER);
        ui_pk_cm_item("Play folder", UI_PK_A_PLAY);
        ui_pk_cm_item("Play folder next", UI_PK_A_NEXT);
        ui_pk_cm_item("Add folder to queue", UI_PK_A_ADD);
        ui_pk_cm_item("Add folder to playlist", UI_PK_A_PL);''',
      r'''        if (!cur_tab->is) {                     /* v96b: nothing plays in this tab: Play folder */
            ui_pk_cm_item("Play folder", UI_PK_A_PLAY);
        } else {                                /* something plays: the folder goes after it */
            ui_pk_cm_item("Play folder next", UI_PK_A_NEXT);
            ui_pk_cm_item("Add folder to queue", UI_PK_A_ADD);
        }
        if (cfg_tabs)
            ui_pk_cm_item("Play folder in new tab", UI_PK_A_NEWTAB);
        ui_pk_cm_item("Add folder to playlist", UI_PK_A_PL);''')

patch("picker: new tab action",
      r'''    if (act == UI_PK_A_ENTER) {
        ui_pk_go(ui_pk_cm_path);
    } else if (act == UI_PK_A_PLAY) {''',
      r'''    if (act == UI_PK_A_NEWTAB) {                /* v96b: the folder plays in a tab of its own (the picker closes, as for Play) */
        ui_pk_send_path(is, 't', ui_pk_cm_path);
        ui_pk_close(is);
    } else if (act == UI_PK_A_PLAY) {''')

patch("picker: a new tab folder is a recent place too",
      r'''    if ((what == 'o' || what == 'a') && stat(path, &st) == 0) {''',
      r'''    if ((what == 'o' || what == 'a' || what == 't') && stat(path, &st) == 0) {''')

patch("picker: the rest of a sorted folder follows into the same tab",
      r'''            ui_inbox_send('a', full);           /* the rest follow in the order they were sorted in */''',
      r'''            ui_inbox_send(what == 't' ? 'f' : 'a', full);       /* the rest follow in the order they were sorted in (v96b: into the same new tab) */''')

# ======================================================================= One selection, one tab (files from outside and the picker's new tab)
patch("inbox: a selection goes to a tab of its own",
      r'''/* Read what the other launches and the file dialogs left in the inbox.''',
      r'''/* v96b: 't' starts a selection: it opens in a tab of its own (the tab that is shown takes it if it is empty), 'f' is a file that
   follows in the same selection. One launch with several files (all selected together, opened together) is one selection; the
   next launch is another, so it gets another tab, even from the same folder. */
static void ui_tab_new(void);
static int ui_inbox_tab = -1;                   /* the tab the files of the selection that is arriving go to */

static void ui_inbox_selection(int first, const char *path, VideoState *is)
{
    Tab *keep = cur_tab, *t;
    int before = ui_ntabs;

    if (first) {
        ui_inbox_tab = (int)(keep - ui_tabs);
        if (cfg_tabs && (is || q_count > 0)) {  /* the shown tab is busy: a new tab */
            ui_tab_new();
            if (ui_ntabs > before)
                ui_inbox_tab = ui_tab_want;     /* (ui_tab_new asked for it: the loops go there) */
        }
    }
    if (ui_inbox_tab < 0 || ui_inbox_tab >= UI_TAB_MAX || !ui_tabs[ui_inbox_tab].used)
        ui_inbox_tab = (int)(keep - ui_tabs);
    t = &ui_tabs[ui_inbox_tab];
    cur_tab = t;                                /* the queue code works on the current tab */
    queue_add_path(path);
    cur_tab = keep;
}

/* Read what the other launches and the file dialogs left in the inbox.''')

patch("inbox: the new commands",
      r'''        if (!line[0] || !line[1])
            continue;
        if (line[0] == 'o' && !opened && !is) {''',
      r'''        if (!line[0] || !line[1])
            continue;
        if (line[0] == 't' || line[0] == 'f') { /* v96b: a selection (see ui_inbox_selection) */
            ui_inbox_selection(line[0] == 't', line + 1, is);
            continue;
        }
        if (line[0] == 'o' && !opened && !is) {''')

patch("inbox: a later launch sends its files as one selection",
      r'''            ui_inbox_send('a', realpath(q_items[i], full) ? full : q_items[i]);''',
      r'''            ui_inbox_send(i ? 'f' : 't', realpath(q_items[i], full) ? full : q_items[i]);     /* v96b: one launch = one selection = one tab */''')

# ======================================================================= The tab menu stays while the mouse rests on it
patch("tab menu: the bars do not hide while it is open",
      r'''static void refresh_loop_wait_event(VideoState *is, SDL_Event *event) {
    double remaining_time = 0.0;
    SDL_PumpEvents();
    while (!SDL_PeepEvents(event, 1, SDL_GETEVENT, SDL_FIRSTEVENT, SDL_LASTEVENT)) {
        if (!cursor_hidden && !ui_hover && !ui_drag && !ui_menu_open && !ui_prefs_open && !ui_pk_open && !ui_pip_hover_any() &&''',
      r'''static int ui_tcm_pos;                          /* v96b: (the tab menu is further down) the tab it is open for, -1 = closed */

static void refresh_loop_wait_event(VideoState *is, SDL_Event *event) {
    double remaining_time = 0.0;
    SDL_PumpEvents();
    while (!SDL_PeepEvents(event, 1, SDL_GETEVENT, SDL_FIRSTEVENT, SDL_LASTEVENT)) {
        if (!cursor_hidden && !ui_hover && !ui_drag && !ui_menu_open && !ui_prefs_open && !ui_pk_open && !ui_pip_hover_any() && ui_tcm_pos < 0 &&''')

patch("tab menu: a paused picture keeps drawing while it is open",
      r'''            if ((ui_hover || ui_drag || tnow - cursor_last_shown < CURSOR_HIDE_DELAY + 800000) && tnow - forced_at > 30000) {''',
      r'''            if ((ui_hover || ui_drag || ui_tcm_pos >= 0 || tnow - cursor_last_shown < CURSOR_HIDE_DELAY + 800000) && tnow - forced_at > 30000) {''')

patch("tab menu: hold and fade",
      r'''static void ui_tcm_draw(int w)
{
    int id[8], n, i, mx, my;
    SDL_Rect r;
    Tab *t;
''',
      r'''/* v96b: the menu and the strip stay while the mouse is on either of them. When the mouse has left both, they stay 3.5 seconds more,
   then fade out. Returns how much of the menu shows (1 to 0). */
#define UI_TCM_HOLD 3500000
#define UI_TCM_FADE 450000
static int64_t ui_tcm_left = 0;                 /* when the mouse left them (0 = it is on them) */

static double ui_tcm_vis(const SDL_Rect *r, int mx, int my)
{
    int64_t now = av_gettime_relative();
    int over = my < UI_TB_H || (mx >= r->x - 8 && mx < r->x + r->w + 8 && my >= r->y - 8 && my < r->y + r->h + 8);

    if (over) {
        ui_tcm_left = 0;
        cursor_last_shown = now;                /* the bars stay with it */
        return 1.0;
    }
    if (!ui_tcm_left)
        ui_tcm_left = now;
    if (now - ui_tcm_left <= UI_TCM_HOLD)
        return 1.0;
    return av_clipd(1.0 - (double)(now - ui_tcm_left - UI_TCM_HOLD) / UI_TCM_FADE, 0.0, 1.0);
}

static void ui_tcm_draw(int w)
{
    int id[8], n, i, mx, my;
    double f;
    SDL_Rect r;
    Tab *t;
''')

patch("tab menu: fade the card",
      r'''    ui_tcm_hover = ui_tcm_row_at(&r, id, n, mx, my);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 18, 18, 22, 238);
    ui_tab_card(&r);''',
      r'''    ui_tcm_hover = ui_tcm_row_at(&r, id, n, mx, my);
    f = ui_tcm_vis(&r, mx, my);
    if (f <= 0.0) {                             /* faded out: closed, and the bars hide after their usual time */
        ui_tcm_pos = -1;
        ui_tcm_left = 0;
        cursor_last_shown = av_gettime_relative();
        return;
    }
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 18, 18, 22, (int)(238 * f));
    ui_tab_card(&r);''')

patch("tab menu: fade the lines",
      r'''            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 38);
            SDL_RenderFillRect(renderer, &ln);''',
      r'''            SDL_SetRenderDrawColor(renderer, 255, 255, 255, (int)(38 * f));
            SDL_RenderFillRect(renderer, &ln);''')

patch("tab menu: fade the row under the mouse",
      r'''            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 24);
            ui_pill(&hb);''',
      r'''            SDL_SetRenderDrawColor(renderer, 255, 255, 255, (int)(24 * f));
            ui_pill(&hb);''')

patch("tab menu: fade the icons",
      r'''        ui_icon(ic, x0, cy, 20, 245, 245, 245, on ? 255 : 205);''',
      r'''        ui_icon(ic, x0, cy, 20, 245, 245, 245, (int)((on ? 255 : 205) * f));''')

patch("tab menu: fade the strike through the speaker",
      r'''            SDL_SetRenderDrawColor(renderer, 245, 245, 245, on ? 255 : 205);
            ui_q_line(x0 + 3, cy + 8, x0 + 17, cy - 8);''',
      r'''            SDL_SetRenderDrawColor(renderer, 245, 245, 245, (int)((on ? 255 : 205) * f));
            ui_q_line(x0 + 3, cy + 8, x0 + 17, cy - 8);''')

patch("tab menu: fade the names",
      r'''ui_tcm_label(ui_tcm_pos, id[i]), 16, 240, 240, 240, on ? 255 : 215);''',
      r'''ui_tcm_label(ui_tcm_pos, id[i]), 16, 240, 240, 240, (int)((on ? 255 : 215) * f));''')

patch("tab menu: opens with the timer reset",
      r'''            ui_tcm_pos = ti;
            ui_tcm_x = x - 20;
            ui_tcm_hover = -1;''',
      r'''            ui_tcm_pos = ti;
            ui_tcm_x = x - 20;
            ui_tcm_hover = -1;
            ui_tcm_left = 0;                    /* v96b */''')

# ======================================================================= The drop screen of the idle window
patch("drop screen: state and drawing",
      r'''static void ui_glass_frame(VideoState *is)
{
    int ww, wh;
''',
      r'''/* v96b: the drop screen. A file or folder that comes to the idle window brings up a screen in the style of the PiP note: the idle
   window dims, a dashed frame walks along the edge, the open icon floats and says what will happen. It comes in and goes out
   softly. It is only for the idle window: a window that plays never shows it (SDL tells us about a drop with SDL_DROPBEGIN:
   whether that is when the file enters the window or when it is let go depends on the SDL version, so it is cleared by the end of
   the drop and, to be safe, by a timeout). */
static int ui_drop_on = 0;
static double ui_drop_p = 0.0;                  /* 0 to 1: how far the screen is in */
static int64_t ui_drop_since = 0, ui_drop_t = 0;

static void ui_drop_dash(int x0, int y0, int x1, int y1, int horiz, int off, int len, int gap)
{
    SDL_Rect q;
    int k, a, b, e = horiz ? x1 : y1, s = horiz ? x0 : y0;

    for (k = s - (len + gap) + off; k < e; k += len + gap) {
        a = FFMAX(k, s);
        b = FFMIN(k + len, e);
        if (b <= a)
            continue;
        q.x = horiz ? a : x0;
        q.y = horiz ? y0 : a;
        q.w = horiz ? b - a : 2;
        q.h = horiz ? 2 : b - a;
        SDL_RenderFillRect(renderer, &q);
    }
}

static void ui_drop_draw(int w, int h)
{
    int64_t now = av_gettime_relative();
    double dt = av_clipd((now - ui_drop_t) / 1000000.0, 0.0, 0.05), ph = now / 1000000.0, p, pulse;
    SDL_Rect sc;
    int top = 48, m = 22, off, cy, a;
    const char *l1;

    ui_drop_t = now;
    if (ui_drop_on && now - ui_drop_since > 20000000)
        ui_drop_on = 0;                         /* nothing came: the drag was given up */
    ui_drop_p += ((ui_drop_on ? 1.0 : 0.0) - ui_drop_p) * av_clipd(dt * 9.0, 0.0, 1.0);
    if (ui_drop_p < 0.01) {
        ui_drop_p = 0.0;
        return;
    }
    p = ui_drop_p * ui_drop_p * (3.0 - 2.0 * ui_drop_p);
    pulse = 0.75 + 0.25 * sin(ph * 3.2);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    sc.x = 0;
    sc.y = 0;
    sc.w = w;
    sc.h = h;
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, (int)(130 * p));
    SDL_RenderFillRect(renderer, &sc);
    a = (int)(170 * p * pulse);
    off = (int)fmod(ph * 26.0, 24.0);
    SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, a);
    ui_drop_dash(m, top, w - m, top, 1, off, 14, 10);                   /* top */
    ui_drop_dash(m, h - m, w - m, h - m, 1, 24 - off, 14, 10);          /* bottom (it walks the other way round) */
    ui_drop_dash(m, top, m, h - m, 0, 24 - off, 14, 10);                /* left */
    ui_drop_dash(w - m - 2, top, w - m - 2, h - m, 0, off, 14, 10);     /* right */
    cy = h / 2 - 40 + (int)(4.0 * sin(ph * 3.0));
    ui_icon(UI_IC_OPEN, w / 2 - 28, cy, 56, 245, 245, 245, (int)(190 * p));
    l1 = cfg_drop_add ? "Drop to add it to the queue" : "Drop to play it";
    ui_label_c(w / 2, h / 2 + 6, l1, 18, 235, 235, 235, (int)(210 * p));
    ui_label_c(w / 2, h / 2 + 34, "Let go of the file or folder anywhere in this window", 13, 235, 235, 235, (int)(130 * p));
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
}

static void ui_glass_frame(VideoState *is)
{
    int ww, wh;
''')

patch("drop screen: drawn last, idle window only",
      r'''    ui_rp_draw(is);                             /* v94b: the resume prompt */
    ui_ink_dark = 0;
    ui_present();''',
      r'''    ui_rp_draw(is);                             /* v94b: the resume prompt */
    ui_ink_dark = 0;
    if (!is)
        ui_drop_draw(ww, wh);                   /* v96b: only on the idle window */
    ui_present();''')

patch("drop screen: events",
      r'''    if (ev->type == SDL_DROPBEGIN || ev->type == SDL_DROPCOMPLETE) {
        ui_drop_slot = -1;                      /* a new drop starts, or this one is over */
        ui_drop_n = 0;
        return;
    }
    path = ev->drop.file;''',
      r'''    if (ev->type == SDL_DROPBEGIN || ev->type == SDL_DROPCOMPLETE) {
        ui_drop_slot = -1;                      /* a new drop starts, or this one is over */
        ui_drop_n = 0;
        ui_drop_on = ev->type == SDL_DROPBEGIN && !shown;   /* v96b: the drop screen: only for an idle window */
        ui_drop_since = av_gettime_relative();
        return;
    }
    ui_drop_on = 0;                             /* v96b: the file is here: the screen goes out */
    path = ev->drop.file;''')

open(PATH, "w", encoding="utf-8").write(src)
print("Done: %d edits" % n_ok)
