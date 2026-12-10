#!/usr/bin/env python3
# patch_queue_v97.py  -  ffplay-custom v97 (on top of v96d)
#
#   1. One setting "When the queue ends" (Stay / Close this tab / Quit), with a per-tab override
#   2. Keep playing in PiP when I close a tab (new tab option, the closed tab's slot stays until the PiP ends)
#   3. Wording pass: plain labels and one dim line under each Preferences row
#   4. Fixes: no outline on the miniplayer's music tile, thumbnail + PiP badge on the small tile of a
#      video in PiP, shorter search placeholder, tile menu glass no longer blurs its own text
#
# Run it in ~/build/ffmpeg-6.1.1:   python3 ../patch_queue_v97.py
# A second run changes nothing. Any edit that does not match prints FAILED and nothing is written.

import sys

SRC = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
text = open(SRC, encoding="utf-8").read()
failed = 0
applied = 0
skipped = 0
if "End-of-queue action" in text:
    print("patch_queue_v97: already applied")
    sys.exit(0)


def edit(old, new, tag):
    """Replace old by new (old must be in the file exactly once). Already applied = skipped."""
    global text, failed, applied, skipped
    if old != new and text.count(new) == 1:
        skipped += 1
        return
    if text.count(old) != 1:
        print("FAILED: %s (found %d times)" % (tag, text.count(old)))
        failed += 1
        return
    text = text.replace(old, new)
    applied += 1


# ---------------------------------------------------------------------------------------------------------------
# The tab: three new fields
# ---------------------------------------------------------------------------------------------------------------
edit(r'''    int pip_cont;                       /* v95: Tab Options: 1 = leaving this tab moves it to a PiP window (always off in a new tab) */
''', r'''    int pip_cont;                       /* v95: Tab Options: 1 = leaving this tab moves it to a PiP window (always off in a new tab) */
    int pip_close;                      /* v97: Tab Options: 1 = closing this tab leaves its PiP window playing on its own */
    int end_over;                       /* v97: Tab Options: when its queue ends: 0 = what Preferences says, 1 = Stay, 2 = Close tab */
    int orphan;                         /* v97: 1 = the tab was closed but its PiP window plays on: the slot stays used, the strip does not show it */
''', "tab fields")

edit(r'''static int ui_ntabs = 1;                        /* how many tabs are open */
''', r'''static int ui_ntabs = 1;                        /* how many tabs are open */
static int ui_orph_n = 0;                       /* v97: how many closed tabs still play in a PiP window (their slots are used, they are not in the strip) */
''', "orphan counter")

edit(r'''static void ui_tab_close_cur(void);
''', r'''static void ui_tab_close_cur(void);
static void ui_tab_destroy(int slot);           /* v97 */
''', "forward ui_tab_destroy")

edit(r'''static void ui_pip_standin(VideoState *is);     /* v96c */
''', r'''static void ui_pip_standin(VideoState *is);     /* v96c */
static void ui_pip_glyph(double cx, double cy, double sc, int r, int g, int b, int a);     /* v97: the badge of a small tile */
''', "forward ui_pip_glyph")

# ---------------------------------------------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------------------------------------------
edit(r'''static int     cfg_quit_when_done = 0;      /* 1 = quit when the queue ends */
''', r'''static int     cfg_quit_when_done = 0;      /* 1 = quit when the queue ends (v97: old setting, only read to fill cfg_queue_end) */
static int     cfg_queue_end = -1;          /* v97: When the queue ends: 0 = stay on the idle screen, 1 = close this tab, 2 = quit the player (-1 = not set yet: taken from the two old settings) */
''', "cfg_queue_end")

edit(r'''static int     cfg_tab_pip_cont = 0;        /* v96b: Tab Options default for new tabs: leaving the tab moves it to a PiP window */
''', r'''static int     cfg_tab_pip_cont = 0;        /* v96b: Tab Options default for new tabs: leaving the tab moves it to a PiP window */
static int     cfg_tab_pip_close = 0;       /* v97: Tab Options default for new tabs: closing the tab leaves its PiP window playing */
''', "cfg_tab_pip_close")

edit(r'''    { "quit_when_done", ST_BOOL, &cfg_quit_when_done, 0, 0, 1, 0,
      "1 = quit when the queue ends, 0 = show the idle screen",
      "Quit when the queue ends", SC_PLAYBACK, 5 },
''', r'''    { "queue_end", ST_INT, &cfg_queue_end, -1, -1, 2, 0,
      "When the queue ends: 0 = stay on the idle screen, 1 = close the tab (the last tab goes to its idle screen), 2 = quit the player when no other tab is playing or has items waiting (otherwise the tab closes). -1 = take it from the old quit_when_done and tab_close_at_end settings",
      "When the queue ends", SC_PLAYBACK, 5 },
    { "quit_when_done", ST_BOOL, &cfg_quit_when_done, 0, 0, 1, 0, NULL },       /* v97: old setting: read once to fill queue_end, not written any more */
''', "queue_end entry")

edit(r'''    { "tab_close_at_end", ST_BOOL, &cfg_tab_close_end, 0, 0, 1, 0,
      "Tab Options: 1 = a tab closes when its queue ends (the last tab never closes, it goes to its idle screen), 0 = it goes to its idle screen. New tabs start with the value last set",
      "Close tab at queue end", SC_PLAYBACK, 20 },
''', r'''    { "tab_close_at_end", ST_BOOL, &cfg_tab_close_end, 0, 0, 1, 0, NULL },      /* v97: old setting: read once to fill queue_end, not written any more */
''', "tab_close_at_end entry")

# the plain labels (the wording pass)
edit(r'''"Start fullscreen", SC_GENERAL, 2 },''', r'''"Start in full screen", SC_GENERAL, 2 },''', "label fullscreen")
edit(r'''"Remember volume", SC_PLAYBACK, 4 },''', r'''"Remember the volume", SC_PLAYBACK, 4 },''', "label volume")
edit(r'''"Pause on tab switch", SC_PLAYBACK, 21 },''', r'''"Pause when I leave a tab", SC_PLAYBACK, 21 },''', "label pause")
edit(r'''      "Continue in PiP on switch", SC_PLAYBACK, 22 },
''', r'''      "Keep playing in PiP when I switch tabs", SC_PLAYBACK, 22 },
    { "tab_pip_close_continue", ST_BOOL, &cfg_tab_pip_close, 0, 0, 1, 0,
      "Tab Options: 1 = closing a tab that is playing leaves its picture in picture window playing on its own (the window closes with its x, or when its queue ends), 0 = the window goes with the tab. New tabs start with the value last set",
      "Keep playing in PiP when I close a tab", SC_PLAYBACK, 23 },
''', "label pip switch + new pip close entry")
edit(r'''"Dropping a file", SC_PLAYBACK, 16 },''', r'''"When I drop a file on the player", SC_PLAYBACK, 16 },''', "label drop")
edit(r'''"Resume files", SC_PLAYBACK, 17 },''', r'''"Remember where I stopped", SC_PLAYBACK, 17 },''', "label resume")
edit(r'''"Ask before resuming", SC_PLAYBACK, 18 },''', r'''"When I open a file I stopped", SC_PLAYBACK, 18 },''', "label ask")
edit(r'''"Resume files longer than", SC_PLAYBACK, 19 },''', r'''"Only for files longer than", SC_PLAYBACK, 19 },''', "label resume min")

# an old settings file has the two switches: fill the one choice from them
edit(r'''static void settings_save(void);

/* Read the settings file. If there is none yet, write one with the defaults. */
''', r'''static void settings_save(void);

/* v97: When the queue ends is one choice. A settings file from before has the two switches it replaces. */
static void ui_queue_end_fix(void)
{
    if (cfg_queue_end < 0 || cfg_queue_end > 2)
        cfg_queue_end = cfg_quit_when_done ? 2 : cfg_tab_close_end ? 1 : 0;
}

/* Read the settings file. If there is none yet, write one with the defaults. */
''', "queue end migration function")

edit(r'''    if (!f) {
        settings_save();                        /* No file yet: write the defaults */
        return;
    }
''', r'''    if (!f) {
        ui_queue_end_fix();
        settings_save();                        /* No file yet: write the defaults */
        return;
    }
''', "migration (no file)")

edit(r'''    fclose(f);

    is_full_screen = 0;                         /* v40''', r'''    fclose(f);
    ui_queue_end_fix();                         /* v97 */

    is_full_screen = 0;                         /* v40''', "migration (file)")

# ---------------------------------------------------------------------------------------------------------------
# Preferences page: rows, names, hints
# ---------------------------------------------------------------------------------------------------------------
edit(r'''#define UI_PREF_ROWS 23                 /*''', r'''#define UI_PREF_ROWS 24                 /*''', "pref rows")

edit(r'''    "Close tab at queue end", "Pause on tab switch", "Continue in PiP on switch"                /* v96b */
};
''', r'''    "Close tab at queue end", "Pause on tab switch", "Continue in PiP on switch",               /* v96b */
    "Continue in PiP when closing"                                                              /* v97 */
};

/* v97: the line under the name of a row: what it does, in a few plain words (by row number, "" = none). It shows when the panel
   has the room for it (the full size); the rows that are a picker or an editor have their own look and none. */
#define UI_PREF_HINT_H 12
static const char *const ui_pref_hint[UI_PREF_ROWS] = {
    "How much one press of the Up or Down key changes the volume.",
    "How long the bars wait without mouse movement before they hide.",
    "On opens in the full screen that fills the screen; Off opens a normal window.",
    "The colour of the dots, glows and anything without a colour of its own.",
    "The next session starts at the level you left.",
    "What happens after the last item has played.",
    "What the mouse wheel and two-finger swipes do.",
    "", "",
    "How dark the smoked layer under the glass is.",
    "How round the corners are, from square to fully round.",
    "Glass blurs the picture behind menus; Solid is a plain fill.",
    "", "",
    "Tabs in the title bar, or the classic layout with one window.",
    "A Home button in the tab strip that sends a tab back to its idle screen.",
    "A dropped file or folder plays at once, or joins the end of the queue.",
    "Long files carry on where you left them.",
    "Asking shows a card with both choices.",
    "Shorter files (songs, clips) start at the beginning.",
    "",
    "On: the tab pauses when you switch away and carries on when you return.",
    "Leaving the tab moves it to a picture in picture window.",
    "Closing a tab that is playing leaves its picture in picture window playing."
};
static int ui_pref_hint_h(int row)              /* the room a row gives its line (0 = none: no line, or a smaller panel) */
{
    return row >= 0 && row < UI_PREF_ROWS && ui_pref_hint[row][0] && ui_pr_row >= 52 ? UI_PREF_HINT_H : 0;
}
''', "pref names + hints")

# the choices of the rows
edit(r'''    case 7:
        snprintf(store[0], 20, "Seek");''', r'''    case 6:                                     /* v97: When the queue ends */
        snprintf(store[0], 20, "Stay on idle screen");
        snprintf(store[1], 20, "Close this tab");
        snprintf(store[2], 20, "Quit the player");
        n = 3;
        *sel = av_clip(cfg_queue_end, 0, 2);
        break;
    case 7:
        snprintf(store[0], 20, "Seek");''', "choices: queue end")

edit(r'''        snprintf(store[0], 20, "Play");
''', r'''        snprintf(store[0], 20, "Play it now");
''', "choices: drop")

edit(r'''        snprintf(store[0], 20, "Ask");
''', r'''        snprintf(store[0], 20, "Ask me");
''', "choices: ask")

edit(r'''    case 21:                                    /* v96b: Close tab at queue end */
    case 22:                                    /* Pause on tab switch */
    case 23:                                    /* Continue in PiP on switch */
        snprintf(store[0], 20, "Off");
        snprintf(store[1], 20, "On");
        n = 2;
        *sel = (row == 21 ? cfg_tab_close_end : row == 22 ? cfg_tab_pause_switch : cfg_tab_pip_cont) ? 1 : 0;
        break;
''', r'''    case 22:                                    /* Pause when I leave a tab */
    case 23:                                    /* Keep playing in PiP when I switch tabs */
    case 24:                                    /* v97: ... when I close a tab */
        snprintf(store[0], 20, "Off");
        snprintf(store[1], 20, "On");
        n = 2;
        *sel = (row == 22 ? cfg_tab_pause_switch : row == 23 ? cfg_tab_pip_cont : cfg_tab_pip_close) ? 1 : 0;
        break;
''', "choices: tab switches")

edit(r'''    case 6: cfg_quit_when_done = idx != 0; break;
''', r'''    case 6: cfg_queue_end = av_clip(idx, 0, 2); break;      /* v97: When the queue ends */
''', "choose: queue end")

edit(r'''    case 21: cfg_tab_close_end = idx != 0; break;       /* v96b: what new tabs start with */
    case 22: cfg_tab_pause_switch = idx != 0; break;
    case 23: cfg_tab_pip_cont = idx != 0; break;
''', r'''    case 22: cfg_tab_pause_switch = idx != 0; break;    /* v96b: what new tabs start with */
    case 23: cfg_tab_pip_cont = idx != 0; break;
    case 24: cfg_tab_pip_close = idx != 0; break;       /* v97 */
''', "choose: tab switches")

edit(r'''    case 6: cfg_quit_when_done = !cfg_quit_when_done; break;
''', r'''    case 6: cfg_queue_end = (av_clip(cfg_queue_end, 0, 2) + dir + 3) % 3; break;
''', "change: queue end")

edit(r'''    "tab pip picture window small continue switch leave new tabs default"                        /* 22 Continue in PiP on switch (v96b) */
};''', r'''    "tab pip picture window small continue switch leave new tabs default",                       /* 22 Continue in PiP on switch (v96b) */
    "tab pip picture window small continue keep playing close closing new tabs default"          /* 23 Keep playing in PiP when I close a tab (v97) */
};''', "search words")

edit(r'''UI_IC_POWER, UI_IC_MOON, UI_IC_PIP };''', r'''UI_IC_POWER, UI_IC_MOON, UI_IC_PIP, UI_IC_PIP };''', "row icons")

# the page: row heights, the middle of a row, the line under the name
edit(r'''                  s->row == UI_ROW_BAR ? ui_be_height(view->w - 2 * ui_pr_mg) : UI_PREF_ROW;
''', r'''                  s->row == UI_ROW_BAR ? ui_be_height(view->w - 2 * ui_pr_mg) : UI_PREF_ROW + ui_pref_hint_h(s->row);
''', "row heights")

edit(r'''static int ui_pg_cy(const SDL_Rect *view, const UiPgItem *it)      /* the middle of a row on the screen */
{
    return view->y + it->y - (int)(ui_pg_off + 0.5) + it->h / 2;
}
''', r'''static int ui_pg_cy(const SDL_Rect *view, const UiPgItem *it)      /* the middle of a row on the screen */
{
    return view->y + it->y - (int)(ui_pg_off + 0.5) + it->h / 2;
}

/* v97: the middle of what a row shows (its name and its choices). A row with a line under its name has them in its upper part. */
static int ui_pg_ccy(const SDL_Rect *view, const UiPgItem *it)
{
    return ui_pg_cy(view, it) - ui_pref_hint_h(it->row) / 2;
}
''', "row content middle")

edit(r'''        i = it[k].row;
        cy = ui_pg_cy(&view, &it[k]);
''', r'''        i = it[k].row;
        cy = ui_pg_ccy(&view, &it[k]);          /* v97 */
''', "draw: content middle")

edit(r'''        ui_label(view.x + ui_pr_mg + UI_PREF_ICW + nudge, cy, ui_pref_title(i), ui_pr_px, 245, 245, 245,
                 gr ? 80 : (i == ui_prefs_hover ? 255 : 210));
''', r'''        ui_label(view.x + ui_pr_mg + UI_PREF_ICW + nudge, cy, ui_pref_title(i), ui_pr_px, 245, 245, 245,
                 gr ? 80 : (i == ui_prefs_hover ? 255 : 210));
        if (ui_pref_hint_h(i)) {                /* v97: the line under the name */
            char hint[96];

            snprintf(hint, sizeof(hint), "%s", ui_pref_hint[i]);
            ui_fit_text(hint, 13, FFMAX(view.w - 2 * ui_pr_mg - UI_PREF_ICW - 8, 40));
            ui_label(view.x + ui_pr_mg + UI_PREF_ICW + nudge, cy + ui_pr_row / 2 - 4, hint, 13, 200, 200, 200, gr ? 60 : 130);
        }
''', "draw: hint line")

edit(r'''                row = it[k].row;
                cy = ui_pg_cy(&view, &it[k]);
                break;
''', r'''                row = it[k].row;
                cy = ui_pg_ccy(&view, &it[k]);  /* v97 */
                break;
''', "mouse: content middle")

# ---------------------------------------------------------------------------------------------------------------
# Playback panel: the tab options
# ---------------------------------------------------------------------------------------------------------------
edit(r'''static int ui_tabopt_n(void)    /* how many options of the tab the panel shows (v96: three: Resume from last position lives in Preferences only) */
{
    return 3;
}''', r'''static int ui_tabopt_n(void)    /* how many options of the tab the panel shows (v96: Resume from last position lives in Preferences only; v97: four) */
{
    return 4;
}''', "tab options: count")

edit(r'''            static const int shown[3] = { 3, 1, 0 };    /* v96b: continue in PiP, pause when switching, close at end */
''', r'''            static const int shown[4] = { 0, 1, 3, 4 };     /* v97: when the queue ends, pause when switching, continue in PiP when switching, when closing */
''', "tab options: order")

edit(r'''    return i == 3 ? "Continue in PiP when switching tabs" : i == 2 ? "Resume from last position" : i == 1 ? "Pause when switching to another tab" : "Close tab at end of queue";
''', r'''    return i == 4 ? "Continue in PiP when closing tab" : i == 3 ? "Continue in PiP when switching tabs" : i == 2 ? "Resume from last position" :
           i == 1 ? "Pause when switching to another tab" : "When the queue ends";
''', "tab options: names")

edit(r'''    return i == 3 ? cur_tab->pip_cont : i == 2 ? cur_tab->resume : i == 1 ? cur_tab->pause_switch : cur_tab->close_at_end;
''', r'''    return i == 4 ? cur_tab->pip_close : i == 3 ? cur_tab->pip_cont : i == 2 ? cur_tab->resume : i == 1 ? cur_tab->pause_switch : cur_tab->end_over;
''', "tab options: get")

edit(r'''    if (i == 3) {                                   /* v95: continue in PiP when closing the tab */
        cur_tab->pip_cont = !cur_tab->pip_cont;
''', r'''    if (i == 4) {                                   /* v97: continue in PiP when closing the tab */
        cur_tab->pip_close = !cur_tab->pip_close;
        cfg_tab_pip_close = cur_tab->pip_close;     /* saved: new tabs start with the value last set */
    } else if (i == 3) {                            /* v95: continue in PiP when switching tabs */
        cur_tab->pip_cont = !cur_tab->pip_cont;
''', "tab options: flip pip close")

edit(r'''    } else {
        cur_tab->close_at_end = !cur_tab->close_at_end;
        cfg_tab_close_end = cur_tab->close_at_end;  /* this value is now the one new tabs start with */
    }
''', r'''    } else {                                        /* v97: When the queue ends: this tab follows Preferences, stays, or closes (only this tab: new tabs follow Preferences) */
        cur_tab->end_over = (cur_tab->end_over + 1) % 3;
    }
''', "tab options: flip queue end")

edit(r'''    ui_label(r->x + 20, cy, ui_tabopt_name(i), 18, 240, 240, 240, hot ? 255 : 220);
    sw.w = 40;
''', r'''    ui_label(r->x + 20, cy, ui_tabopt_name(i), 18, 240, 240, 240, hot ? 255 : 220);
    if (i == 0) {                                   /* v97: When the queue ends: a choice of three, shown as words (a click goes on to the next) */
        static const char *const nm[3] = { "Same as Preferences", "Stay", "Close tab" };
        const char *v = nm[av_clip(cur_tab->end_over, 0, 2)];

        ui_label(r->x + r->w - 20 - ui_text_width(v, 16), cy, v, 16, 200, 200, 200, hot ? 255 : 230);
        return;
    }
    sw.w = 40;
''', "tab options: draw queue end")

# ---------------------------------------------------------------------------------------------------------------
# The end of the queue
# ---------------------------------------------------------------------------------------------------------------
edit(r'''/* This thread gets the stream from the disk or the network */''', r'''/* This thread gets the stream from the disk or the network */''', "noop anchor check") if False else None

edit(r'''/* The end of the last item of the queue (a video or a song), when the player does not quit: it pauses there instead of going to
''', r'''/* v97: what happens when the queue of the tab t ends: 0 = it stays on its idle screen, 1 = the tab closes, 2 = the player quits.
   It is the choice of Preferences, unless the tab has its own (Playback panel, This tab). */
static int ui_end_action(const Tab *t)
{
    int a = av_clip(cfg_queue_end, 0, 2);

    if (t->end_over == 1)
        a = 0;
    else if (t->end_over == 2)
        a = 1;
    return a;
}

/* v97: another tab (not a closed tab's PiP) still plays, or has items waiting: the player must not quit under it */
static int ui_other_tab_busy(const Tab *self)
{
    Tab *keep = cur_tab;
    int k, busy = 0;

    for (k = 0; k < UI_TAB_MAX && !busy; k++) {
        Tab *o = &ui_tabs[k];

        if (!o->used || o == self || o->orphan)
            continue;
        if (o->is) {
            busy = 1;
            continue;
        }
        cur_tab = o;                            /* the queue code works on the current tab */
        if (q_count > 0 && (q_home || queue_next() < q_count))
            busy = 1;                           /* idle, but with items waiting */
        cur_tab = keep;
    }
    cur_tab = keep;
    return busy;
}

/* The end of the last item of the queue (a video or a song), when the player does not quit: it pauses there instead of going to
''', "end action helpers")

edit(r'''           !cfg_quit_when_done && is != xf_stream && q_repeat == 0 &&''', r'''           ui_end_action(&ui_tabs[is->ui_slot]) == 0 && is != xf_stream && q_repeat == 0 &&''', "hold last: only on Stay")

edit(r'''            if (q_count > 0 && ui_played_any && ui_ntabs > 1 && (cfg_quit_when_done || (t->close_at_end && cfg_tabs)))
                ui_tab_destroy((int)(t - ui_tabs));     /* the tab closes, the others go on */
            return;                             /* otherwise it is on its idle screen when it is shown */
''', r'''            if (t->orphan) {                    /* v97: the PiP window of a closed tab: its queue is over, the window goes */
                ui_tab_destroy((int)(t - ui_tabs));
                return;
            }
            if (q_count > 0 && ui_played_any && ui_ntabs > 1) {
                int act = ui_end_action(t);     /* v97: When the queue ends */

                if (act == 2 && !ui_other_tab_busy(t))
                    do_exit(NULL);              /* the last tab that played is over: the player quits */
                if (act >= 1)
                    ui_tab_destroy((int)(t - ui_tabs));     /* the tab closes, the others go on */
            }
            return;                             /* otherwise it is on its idle screen when it is shown */
''', "end of queue: background tab")

edit(r'''            if (cfg_quit_when_done && q_count > 0 && ui_played_any) {
                if (cfg_tabs && ui_ntabs > 1) { /* v87: with other tabs open only this tab closes */
                    ui_tab_close_cur();
                    continue;
                }
                do_exit(NULL);                  /* something was played and the queue is done */
            }
            if (cur_tab->close_at_end && cfg_tabs && ui_ntabs > 1 && q_count > 0 && ui_played_any) {
                ui_tab_close_cur();             /* v90: Playback options: this tab closes when its queue ends (the last tab never does: it goes idle) */
                continue;
            }
''', r'''            if (q_count > 0 && ui_played_any) { /* v97: When the queue ends: Stay, Close this tab or Quit (Preferences, or this tab's own choice) */
                int act = ui_end_action(cur_tab);

                if (act == 2 && cfg_tabs && ui_ntabs > 1 && ui_other_tab_busy(cur_tab))
                    act = 1;                    /* another tab still plays or has items waiting: only this tab closes */
                if (act == 2)
                    do_exit(NULL);              /* something was played and the queue is done */
                if (act == 1 && cfg_tabs && ui_ntabs > 1) {
                    ui_tab_close_cur();         /* the last tab never closes: it goes to its idle screen */
                    continue;
                }
            }
''', "end of queue: shown tab")

# ---------------------------------------------------------------------------------------------------------------
# Continue in PiP when closing a tab
# ---------------------------------------------------------------------------------------------------------------
edit(r'''    t->pip_cont = cfg_tab_pip_cont;             /* v96b: the value last set (Preferences > Playback or the Playback panel) */
''', r'''    t->pip_cont = cfg_tab_pip_cont;             /* v96b: the value last set (Preferences > Playback or the Playback panel) */
    t->pip_close = cfg_tab_pip_close;           /* v97 */
    t->end_over = 0;                            /* v97: a new tab follows Preferences for the end of its queue */
    t->orphan = 0;
''', "new tab fields")

edit(r'''    ui_tabs[0].pip_cont = cfg_tab_pip_cont;         /* v96b */
''', r'''    ui_tabs[0].pip_cont = cfg_tab_pip_cont;         /* v96b */
    ui_tabs[0].pip_close = cfg_tab_pip_close;       /* v97 */
''', "first tab fields")

edit(r'''static void ui_pip_return(Tab *t)               /* back to the tab: the picture is in the main window again, and that tab is shown */
{
    int slot = (int)(t - ui_tabs);

    ui_pip_close(t);
''', r'''static void ui_tab_adopt(int slot)              /* v97: a closed tab whose PiP window plays on comes back as a tab (at the end of the strip) */
{
    Tab *t = &ui_tabs[slot];

    if (!t->orphan || ui_ntabs >= UI_TAB_MAX)
        return;
    t->orphan = 0;
    ui_orph_n--;
    ui_tab_order[ui_ntabs++] = slot;
    ui_title_show();
}

static void ui_pip_return(Tab *t)               /* back to the tab: the picture is in the main window again, and that tab is shown */
{
    int slot = (int)(t - ui_tabs);

    if (t->orphan)
        ui_tab_adopt(slot);                     /* v97: the tab of a closed tab's PiP window is back in the strip */
    ui_pip_close(t);
''', "pip return adopts an orphan")

edit(r'''    int pos = ui_tab_pos((int)(t - ui_tabs));

    if (ui_ntabs > 1 && pos >= 0) {
        ui_tab_close(pos);                      /* the PiP window goes with the tab */
''', r'''    int pos = ui_tab_pos((int)(t - ui_tabs));

    if (t->orphan) {                            /* v97: the PiP window of a closed tab: its x ends it all */
        ui_tab_destroy((int)(t - ui_tabs));
        return;
    }
    t->pip_close = 0;                           /* v97: the x of the PiP window closes the tab with it, whatever the option says */
    if (ui_ntabs > 1 && pos >= 0) {
        ui_tab_close(pos);                      /* the PiP window goes with the tab */
''', "pip x ends an orphan")

edit(r'''/* Free a tab that nothing runs in any more (its stream is closed here if it was parked) */
static void ui_tab_destroy(int slot)
{
    Tab *t = &ui_tabs[slot], *keep = cur_tab;
    int p = ui_tab_pos(slot), i;

''', r'''/* v97: closing this tab leaves its stream playing in a PiP window of its own (Tab Options: Continue in PiP when closing tab) */
static int ui_tab_keeps_pip(Tab *t)
{
    return !t->orphan && t->pip_close && t->is && ui_pip_ok(t);
}

/* Free a tab that nothing runs in any more (its stream is closed here if it was parked) */
static void ui_tab_destroy(int slot)
{
    Tab *t = &ui_tabs[slot], *keep = cur_tab;
    int p = ui_tab_pos(slot), i;

    if (ui_tab_keeps_pip(t)) {                  /* v97: the tab goes from the strip, its stream and its PiP window stay (the slot stays used) */
        if (!t->pip_win)
            ui_pip_open(t);
        if (t->pip_win) {
            t->orphan = 1;
            t->pip_auto = 0;                    /* showing another tab does not take the picture back */
            if (p >= 0) {
                for (i = p; i < ui_ntabs - 1; i++)
                    ui_tab_order[i] = ui_tab_order[i + 1];
                ui_ntabs--;
            }
            ui_orph_n++;
            ui_title_show();
            return;
        }
    }
    if (t->orphan)
        ui_orph_n--;                            /* v97: a closed tab's PiP window ends: its slot is free again below */
''', "tab destroy keeps the PiP")

edit(r'''    if (ui_tab_close_slot == (int)(cur_tab - ui_tabs)) {
        ui_end_stream(is);
        ui_tab_left = 2;
        return;
    }
''', r'''    if (ui_tab_close_slot == (int)(cur_tab - ui_tabs)) {
        if (ui_tab_keeps_pip(cur_tab)) {        /* v97: the stream is not ended: the tab is parked like a tab that is left, and ui_tab_destroy makes it a PiP window of its own */
            if (!cur_tab->pip_win)
                ui_pip_open(cur_tab);
            if (cur_tab->pip_win) {
                ui_session_volume = is->audio_volume;
                is->xf_gain = 1.0f;
                cur_tab->parked_paused = 0;
                ui_seek_want = 0;
                ui_hover = 0;
                ui_drag = 0;
                ui_tab_left = 1;
                return;
            }
        }
        ui_end_stream(is);
        ui_tab_left = 2;
        return;
    }
''', "shown tab closes into a PiP window")

edit(r'''    if (ui_ntabs < 2 || now < next)
        return;
''', r'''    if ((ui_ntabs < 2 && !ui_orph_n) || now < next)     /* v97: a closed tab's PiP window needs the tick too */
        return;
''', "bg tick runs for orphans")

edit(r'''        if (!t->is) {                           /* v95: it went idle (its queue ended): its PiP closes */
            if (t->pip_win)
                ui_pip_close(t);
            continue;
        }
''', r'''        if (!t->is) {                           /* v95: it went idle (its queue ended): its PiP closes */
            if (t->orphan) {                    /* v97: a closed tab's PiP window with nothing to play: the slot is free */
                ui_tab_destroy(i);
                continue;
            }
            if (t->pip_win)
                ui_pip_close(t);
            continue;
        }
''', "bg tick frees an idle orphan")

# ---------------------------------------------------------------------------------------------------------------
# Fixes
# ---------------------------------------------------------------------------------------------------------------
# miniplayer music tiles: no frame on the front tile
edit(r'''        if (item == m->q && m->n > 1) {         /* the item that plays has a thin frame in the bar colour, whichever one is in the middle */
            SDL_Rect fr = { dst.x - 2, dst.y - 2, dst.w + 4, dst.h + 4 };

            SDL_SetRenderDrawColor(rd, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255), av_clip(cfg_bar_b + 60, 0, 255), al);
            SDL_RenderDrawRect(rd, &fr);
        }
''', r'''        /* v97: no frame on the tile that plays: its size, depth and shadow already show it (the frame stays in Stripfilm and the small tiles) */
''', "no outline on the PiP music tile")

# the small tile of a video that plays in its PiP window
edit(r'''static void ui_tv_tile(const char *path, const SDL_Rect *t, int al, int md)
{''', r'''/* v97: a video that plays in its PiP window leaves no picture in the main window: its small tile shows its thumbnail, dimmed, with
   the PiP badge (the PiP sign in the colour of the tab's own PiP marker) at the top right */
static void ui_tv_pip_badge(const SDL_Rect *t, int al)
{
    SDL_Rect b;
    int s = av_clip(FFMIN(t->w, t->h) / 5, 18, 30);

    b.w = b.h = s;
    b.x = t->x + t->w - s - 6;
    b.y = t->y + 6;
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 12, 14, 20, al * 190 / 255);
    ui_pill(&b);
    ui_pip_glyph(b.x + s / 2.0, b.y + s / 2.0, s / 26.0, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255),
                 av_clip(cfg_bar_b + 60, 0, 255), al);
}

static void ui_tv_tile(const char *path, const SDL_Rect *t, int al, int md)
{''', "pip badge helper")

edit(r'''        if (play && vm && ui_live_ok) {         /* the video that plays now keeps playing in its tile */
            SDL_Rect lr = tile;
''', r'''        if (play && cur_tab->pip_win && is->video_st && !(is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC)) {
            ui_tv_play_rect = tile;             /* v97: the video is in its PiP window: the tile shows its thumbnail, dimmed, with the PiP badge, never a black frame */
            ui_tv_play_w = W;
            ui_tv_play_h = is->height;
            ui_tv_play_at = now;
            ui_tv_tile(path, &tile, al, md * 55 / 100);
            ui_tv_pip_badge(&tile, al);
        } else if (play && vm && ui_live_ok) {  /* the video that plays now keeps playing in its tile */
            SDL_Rect lr = tile;
''', "badge in the grid tiles")

edit(r'''        if (play && vm && ui_live_ok) {                         /* the video that plays now keeps playing in its tile */
            SDL_Rect lr = tile;
''', r'''        if (play && cur_tab->pip_win && is->video_st && !(is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC)) {
            if (sec < 0) {                                      /* v97: the video is in its PiP window: thumbnail, dimmed, with the PiP badge */
                ui_tv_play_rect = tile;
                ui_tv_play_w = W;
                ui_tv_play_h = is->height;
                ui_tv_play_at = now;
            }
            ui_tv_tile(path, &tile, al, md * 55 / 100);
            ui_tv_pip_badge(&tile, al);
        } else if (play && vm && ui_live_ok) {                  /* the video that plays now keeps playing in its tile */
            SDL_Rect lr = tile;
''', "badge in the list tiles")

# the search placeholder
edit(r'''            snprintf(vis, sizeof(vis), "%s", "Search the queue, your videos and your music");
            ui_fit_text(vis, tpx, fw);          /* cut with ... when the box is narrow */
''', r'''            snprintf(vis, sizeof(vis), "%s", "Search the queue, your videos and your music");
            if (ui_text_width(vis, tpx) > fw)   /* v97: a narrow box says "Search..." instead of a cut sentence */
                snprintf(vis, sizeof(vis), "%s", "Search\xe2\x80\xa6");
            ui_fit_text(vis, tpx, fw);          /* cut with ... when even that is too wide */
''', "short search placeholder")

# glass for the menus that are drawn inside the picture
edit(r'''/* The idle background: a few soft glows in the bar color that drift slowly.''', r'''/* v97: the glass of a menu that is drawn inside the picture (the tile menus). ui_glass blurs the picture of the frame before, and in that
   picture the menu itself is already there: its own text came back as a soft ghost under the new text (the "overshaped text").
   Here the blur is taken from what is drawn so far in this frame, the way the floating controls do it. */
static void ui_glass_scene(const SDL_Rect *t, int r)
{
    SDL_Texture *fb;
    int ink = ui_ink_dark, gr, gg, gb;

    fb = cfg_solid ? NULL : ui_float_blur(t->y + t->h + 24);
    if (!fb) {
        ui_glass(t, r);                         /* Solid, or the frame is not drawn into a texture: as before */
        return;
    }
    ui_ink_dark = 0;
    ui_col_pick(cfg_glassc, &gr, &gg, &gb);
    ui_lg_src = fb;
    ui_liquid(t, r, 22 + gr / 16, 24 + gg / 16, 28 + gb / 16, 30 + 2 * cfg_tint, 1);
    ui_lg_src = NULL;
    ui_ink_dark = ink;
}

/* The idle background: a few soft glows in the bar color that drift slowly.''', "scene glass")

edit(r'''    ui_glass(&r, 16);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    for (i = 0; i < ui_tvc_n; i++) {
        ry = r.y + 8 + i * UI_TVC_ROW;
''', r'''    ui_glass_scene(&r, 16);                     /* v97 */
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    for (i = 0; i < ui_tvc_n; i++) {
        ry = r.y + 8 + i * UI_TVC_ROW;
''', "tile menu glass")

edit(r'''    ui_tv_theme(&tr, &tg, &tb);
    ui_glass(&r, 16);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_label(r.x + 30, r.y + 8 + 10, "View", 13,''', r'''    ui_tv_theme(&tr, &tg, &tb);
    ui_glass_scene(&r, 16);                     /* v97 */
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_label(r.x + 30, r.y + 8 + 10, "View", 13,''', "view popup glass")

# ---------------------------------------------------------------------------------------------------------------
# The vetted, neutral wording (laid over the edits above)
# ---------------------------------------------------------------------------------------------------------------
WORDING = [
    (['"Hide bars after"'], '"Auto-hide controls and cursor after"'),
    (['"Start fullscreen"', '"Start in full screen"'], '"Start player in fullscreen"'),
    (['"Home button"'], '"Home button in tab bar"'),
    (['"Glass tint"'], '"Glass tint opacity"'),
    (['"Roundness"'], '"Roundness of corners"'),
    (['"When the queue ends"', '"Quit when the queue ends"'], '"End-of-queue action"'),
    (['"Pause when I leave a tab"', '"Pause on tab switch"'], '"Pause playback on tab switch"'),
    (['"Keep playing in PiP"', '"Keep playing in PiP when I switch tabs"', '"Continue in PiP on switch"'], '"Continue in PiP when switching tabs"'),
    (['"When I drop a file"', '"When I drop a file on the player"', '"Dropping a file"'], '"Dropped media action"'),
    (['"Remember where I stopped"', '"Resume files"'], '"Remember playback position"'),
    (['"Ask before resuming"', '"When I open a file I stopped"'], '"Resume behaviour"'),
    (['"Only for files longer than"', '"Resume files longer than"'], '"Minimum duration to resume"'),
    (['"Crossfade"'], '"Crossfade between media"'),
    (['"Speed"'], '"Playback speed"'),
    (['"Pause when switching to another tab"'], '"Pause playback when switching tabs"'),
    (['"Resume from last position"'], '"Resume from saved position"'),
    (['"Search the queue, your videos and your music"'], '"Search queue, videos, and music"'),
    (['"Looking through your folders..."'], '"Scanning media..."'),
    (['"Nothing matches"'], '"No matching media"'),
    (['"No settings match"'], '"No matching settings"'),
    (['"Try another word, or press the x"'], '"Try a different search term or clear the filter"'),
    (['"Drop to play it"'], '"Drop media to play"'),
    (['"Drop to add it to the queue"'], '"Drop to enqueue"'),
    (['"Let go of the file or folder anywhere in this window"'], '"Drop files or folders anywhere in the window"'),
    (['"Click its PiP icon in the tab to bring it back"'], '"Click the picture-in-picture icon on the tab to return"'),
    (['"Continue from %s?"'], '"Resume playback from %s?"'),
    (['"Click again to delete"'], '"Click again to confirm deletion"'),
    (['"Type to search. Click a choice, scroll sideways for more. Drag the sliders. Esc closes."'], '"Type to search, select an option, scroll horizontally for more, or drag sliders. Press Esc to close."'),
    (['"No information in this file"'], '"No metadata available"'),
    (['"Type to search     Enter plays     Esc closes"'], '"Type to search · Enter to play · Esc to close"'),
    (['"Back to playing"'], '"Return to playback"'),
    (['"That folder is gone"'], '"Folder is no longer available"'),
    (['"Looking ..."'], '"Searching..."'),
    (['"This playlist is empty: right-click a song and choose Add to playlist"'], '"Playlist is empty. Right-click a media item and select Add to playlist."'),
    (['"No music or videos here"'], '"No playable media in this location"'),
    (['"Type to search here, below and elsewhere"'], '"Search current view, subfolders, and library"'),
    (['"Playing in picture in picture"'], '"Playing in picture-in-picture"'),
    (['"Picture in picture"'], '"Picture-in-picture"'),
    (['"Back from picture in picture"'], '"Exit picture-in-picture"'),
    (['"That file is not audio, video or a picture"'], '"Unsupported file type. Select an audio, video, or image file."'),
    (['"No audio or video in that folder"'], '"No supported audio or video files in folder"'),
    (['"Video rate"'], '"Video bitrate"'),
    (['"Audio rate"'], '"Audio bitrate"'),
    (['char store[10][20]'], 'char store[10][32]'),
    (['ui_text_width("Sleep timer", 18) + 22'], 'ui_text_width("Crossfade between media", 18) + 22'),
    (['"Remember the volume"'], '"Remember volume"'),
    (['"Keep playing in PiP when I close a tab"', '"Continue in PiP when closing"', '"Continue in PiP when closing tab"'], '"Continue in PiP when closing a tab"'),
    (['store[0], 20, "Stay on idle screen"'], 'store[0], 32, "Keep tab open"'),
    (['store[1], 20, "Close this tab"'], 'store[1], 32, "Close tab"'),
    (['store[2], 20, "Quit the player"'], 'store[2], 32, "Quit"'),
    (['store[0], 20, "Play it now"'], 'store[0], 32, "Start playback"'),
    (['store[0], 20, "Ask me"'], 'store[0], 32, "Prompt before resuming"'),
    (['store[1], 20, "Resume at once"'], 'store[1], 32, "Resume automatically"'),
    (['"Stay", "Close tab" };'], '"Keep tab open", "Close tab" };'),
    (['at the level you left.'], 'at the last used level.'),
    (['Long files carry on where you left them.'], 'Long files resume from the saved position.'),
    (['the tab pauses when you switch away and carries on when you return.'], 'the tab pauses on switching away and resumes on return.'),
]
if not failed:
    for olds, new in WORDING:
        if not any(o in text for o in olds):
            print("FAILED: wording %s" % olds[0])
            failed += 1
        for o in olds:
            text = text.replace(o, new)

# ---------------------------------------------------------------------------------------------------------------
if failed:
    print("%d edit(s) FAILED: nothing was written" % failed)
    sys.exit(1)
if applied:
    open(SRC, "w", encoding="utf-8").write(text)
print("patch_queue_v97: %d applied, %d already there" % (applied, skipped))
