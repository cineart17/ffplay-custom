#!/usr/bin/env python3
# patch_queue_v91.py  (on top of v90c)
#   1. Preferences is a window again (the overlay), in both layouts. The permanent Preferences tab is gone.
#      A gear button sits in the title bar just left of the picture-in-picture button. Ctrl+, opens / closes it too.
#      The right-click menu has no Preferences row any more.
#   2. The Tab Options row becomes the Playback row. The per-tab options live in its panel
#      (Close tab at end of queue now; the other two arrive with the patches that make them work).
#   3. The line under the active tab is gone (the light card already shows which tab is active).
#
# Run it in ~/build/ffmpeg-6.1.1 (it edits fftools/ffplay.c). A second run changes nothing.
# Every change is one edit(...) call: it needs its old text exactly once, or it prints FAILED and nothing is written.
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
failed = 0
done = 0

if "static void ui_prefs_toggle(void)" in src:
    print("v91 is already in this file: nothing changed")
    sys.exit(0)


def edit(desc, old, new, count=1, until=None):
    """Replace old by new (old must occur exactly count times).
    With until: cut from old (the start marker, once) up to, not including, until (the end marker)."""
    global src, failed, done
    if until is not None:
        a = src.find(old)
        b = src.find(until, a + len(old)) if a >= 0 else -1
        if src.count(old) != 1 or b < 0:
            print("FAILED: " + desc)
            failed += 1
            return
        src = src[:a] + new + src[b:]
    else:
        if src.count(old) != count:
            print("FAILED: %s (found %d, wanted %d)" % (desc, src.count(old), count))
            failed += 1
            return
        src = src.replace(old, new)
    done += 1


# ---------------------------------------------------------------- the Tab struct and the declarations
edit("struct: no Preferences tab flag",
     r'''    int is_prefs;                       /* v89: 1 = this is the permanent Preferences and Theming tab (no stream, no queue) */
''', "")

edit("declarations: the Preferences tab's slot and friends are gone",
     r'''static int ui_tab_media_n(void);
static void ui_tabs_switched(void);
static int ui_ptab_slot = -1;                   /* v89: the slot of the Preferences and Theming tab (-1 = there is none) */
static int ui_last_media = 0;                   /* v89: the slot of the tab that was shown last that plays things */
''', "")

# ---------------------------------------------------------------- the menu rows
edit("menu rows: no Preferences row, Playback instead of Tab Options",
     r'''#define UI_MENU_ITEMS 6         /* rows in the menu (v90: Tab Options is the sixth id; it is shown after Media Info) */''',
     r'''#define UI_MENU_ITEMS 5         /* rows in the menu (v91: Playback is the fifth id; it is shown after Media Info) */''')

edit("menu row ids",
     r'''#define UI_ROW_INFO  2
#define UI_ROW_PREFS 3
#define UI_ROW_QUIT  4          /* v87: reads Close tab while several tabs are open */
#define UI_ROW_TABOPT 5         /* v90: Tab Options (tabs layout only) */

static const char *ui_menu_label[UI_MENU_ITEMS] = { "Open Media", "Queue", "Media Info",
                                                    "Preferences...", "Quit", "Tab Options" };''',
     r'''#define UI_ROW_INFO  2
#define UI_ROW_QUIT  3          /* v87: reads Close tab while several tabs are open */
#define UI_ROW_PLAY  4          /* v91: Playback (tabs layout only for now: it holds the options of the tab) */

static const char *ui_menu_label[UI_MENU_ITEMS] = { "Open Media", "Queue", "Media Info", "Quit", "Playback" };''')

edit("side panel mode comment",
     r'''/* v90: what that side panel is: 0 = Media Info, 1 = Tab Options (it opens, hovers and closes the same way) */''',
     r'''/* v90: what that side panel is: 0 = Media Info, 1 = Playback (it opens, hovers and closes the same way) */''')

edit("menu build: Playback, no Preferences",
     r'''    if (cfg_tabs && !cur_tab->is_prefs)         /* v90: the tabs layout only (the classic layout has no tabs) */
        ui_menu_id[n++] = UI_ROW_TABOPT;
    else if (ui_info_mode)
        ui_info_open = 0;
    ui_menu_id[n++] = UI_ROW_PREFS;
    ui_menu_id[n++] = UI_ROW_QUIT;''',
     r'''    if (cfg_tabs)                               /* v91: Playback holds the options of a tab, so the tabs layout only for now */
        ui_menu_id[n++] = UI_ROW_PLAY;
    else if (ui_info_mode)
        ui_info_open = 0;
    ui_menu_id[n++] = UI_ROW_QUIT;''')

edit("menu text: Close tab",
     r'''    if (id == UI_ROW_QUIT && cfg_tabs && ui_tab_media_n() > 1)      /* v89: the permanent Preferences tab does not count */''',
     r'''    if (id == UI_ROW_QUIT && cfg_tabs && ui_ntabs > 1)''')

edit("menu rows: every UI_ROW_TABOPT is UI_ROW_PLAY", "UI_ROW_TABOPT", "UI_ROW_PLAY", count=7)

edit("menu icons",
     r'''{ UI_IC_OPEN, UI_IC_QUEUE, UI_IC_INFO, UI_IC_GEAR, UI_IC_POWER, UI_IC_FILE };''',
     r'''{ UI_IC_OPEN, UI_IC_QUEUE, UI_IC_INFO, UI_IC_POWER, UI_IC_PLAY };''')

edit("menu action: Quit is the last plain row",
     r'''        if (item == UI_ROW_PREFS) {
        if (cfg_tabs && ui_ptab_slot >= 0 && !cur_tab->is_prefs) {
            ui_tab_request(ui_ptab_slot);   /* v89: Preferences is the permanent first tab */
        } else {
            ui_prefs_open = 1;              /* the classic layout: the overlay */
            ui_prefs_hover = -1;
        }
    } else if (cfg_tabs && ui_tab_media_n() > 1) {
        ui_tab_close_cur();         /* v87: several tabs: this one closes */
    } else {''',
     r'''    if (cfg_tabs && ui_ntabs > 1) {
        ui_tab_close_cur();         /* v87: several tabs: this one closes */
    } else {''')

edit("Playback panel comments",
     r'''/* ----- v90: the Tab Options panel: the options of the tab that is shown, one switch each. What is set here is also what
   the next new tab starts with (the saved setting). More options arrive with the patches they need. ----- */''',
     r'''/* ----- v90, v91: the Playback panel. For now it holds the options of the tab that is shown, one switch each. What is set
   here is also what the next new tab starts with (the saved setting). More options arrive with the patches they need;
   the sleep timer, crossfade, volume row and track rows join it in the next patch. ----- */''')

edit("hover opens the Playback panel",
     r'''/* v90: hovering "Tab Options" opens its panel */''', r'''/* v91: hovering "Playback" opens its panel */''')
edit("Playback action comment",
     r'''/* v90: Tab Options: the same side panel, with the options of this tab */''',
     r'''/* v91: Playback: the same side panel, with the options of this tab */''')

# ---------------------------------------------------------------- Preferences is a window again
edit("no docked page: macros",
     r'''#define UI_PT_TOP 36                    /* v89: where the docked page starts: under the 30 px tab strip */
/* v89: 1 while the Preferences are the page of the permanent tab: no overlay, nothing closes it, it fills the window */
#define ui_docked() (cfg_tabs && cur_tab->is_prefs)
''', "")

edit("prefs rect: the first docked block",
     r'''    int avail = wh - 16, top = 0;

    if (ui_docked()) {                                  /* v89: the page of the permanent tab: the room under the strip */
        top = is_full_screen ? 8 : UI_PT_TOP;
        avail = wh - top - 8;
    }
''', r'''    int avail = wh - 16;

''')

edit("prefs rect: the second docked block",
     r'''    p.y = FFMAX((wh - p.h) / 2, 4);
    if (ui_docked()) {                                  /* v89: as tall as the room is; the page scrolls when it has more */
        p.h = FFMAX(avail, UI_PREF_HEAD + 3 * UI_PREF_ROW + UI_PREF_FOOT);
        p.y = top;
    }
    return p;''', r'''    p.y = FFMAX((wh - p.h) / 2, 4);
    return p;''')

edit("prefs footer hint",
     r'''        ui_label(p.x + ui_pr_mg, p.y + p.h - UI_PREF_FOOT / 2, ui_docked() ?
                 "Type to search. Click a choice, scroll sideways for more. Drag the sliders. Esc clears the search." :
                 "Type to search. Click a choice, scroll sideways for more. Drag the sliders. Esc closes.",
             15, 170, 170, 170, 255);''',
     r'''        ui_label(p.x + ui_pr_mg, p.y + p.h - UI_PREF_FOOT / 2,
                 "Type to search. Click a choice, scroll sideways for more. Drag the sliders. Esc closes.",
             15, 170, 170, 170, 255);''')

edit("prefs: a click outside closes it",
     r'''            if (!ui_docked())
                ui_prefs_open = 0;              /* right-click or a click outside closes it (v89: not the page of the permanent tab) */''',
     r'''            ui_prefs_open = 0;                  /* right-click or a click outside closes it */''')

edit("prefs: the Interface choice no longer moves a tab",
     r'''        ui_tabs_switched();                     /* v89: Tabs: the Preferences and Theming tab appears and opens; Classic: the overlay again */
''', "")

# ---------------------------------------------------------------- the tab code
edit("tab new: no volume from a Preferences tab",
     r'''    if (keep->is_prefs && ui_last_media >= 0 && ui_tabs[ui_last_media].used)    /* v89: from the Preferences tab: the tab it came from */
        vol = ui_tab_vol(ui_last_media);
''', "")

edit("tab new: no Preferences flag", r'''    t->is_prefs = 0;                            /* v89 */
''', "")

edit("tab vol helper is not used any more",
     r'''static int ui_tab_vol(int slot)                 /* v89: the volume of the tab in this slot (the field names are macros of the current tab) */''',
     "", until=r'''static void ui_tab_new(void)''')

edit("the permanent Preferences tab: its code goes",
     r'''/* ----- v89: the permanent Preferences and Theming tab -----''',
     "", until=r'''/* Free a tab that nothing runs in any more''')

edit("tab close: only the last tab stays",
     r'''    if (slot == ui_ptab_slot || ui_tab_media_n() <= 1)      /* v89: the Preferences tab stays, and so does the last tab that plays things */
        return;
''', "")

edit("home go: no Preferences tab",
     r'''    if (!is || cur_tab->is_prefs || !cfg_tabs)''', r'''    if (!is || !cfg_tabs)''')

edit("tab apply: no last-media slot",
     r'''    if (!cur_tab->is_prefs)
        ui_last_media = (int)(cur_tab - ui_tabs);   /* v89: where the Preferences tab sends a file that is opened from outside */
''', "")

edit("tab name: no Preferences tab",
     r'''    if (t->is_prefs) {                          /* v89 */
        snprintf(out, size, "Preferences");
        return;
    }
''', "")

edit("tabs hit: the cross",
     r'''return (ui_tab_order[i] != ui_ptab_slot && ui_tab_media_n() > 1 && x >= tx + L.tw - 24) ? 2 : 1;    /* v89: the Preferences tab has no cross */''',
     r'''return (ui_ntabs > 1 && x >= tx + L.tw - 24) ? 2 : 1;''')

# ---------------------------------------------------------------- the strip: no underline, no Preferences tab
edit("tabs draw: locals",
     r'''active = i == cur, over = kind && kind != 3 && ti == i, pref, cross, lx;''',
     r'''active = i == cur, over = kind && kind != 3 && ti == i, cross, lx;''')

edit("tabs draw: the line under the active tab is gone",
     r'''        if (active) {                           /* v90b: a short quiet bar under the title, like the mark under the playing tile of the Stripfilm view */
            int mr, mg, mb, bw2 = av_clip(L.tw / 4, 16, 34);
            SDL_Rect mk = { tx + L.tw / 2 - bw2 / 2, bg.y + bg.h - 5, bw2, 2 };

            ui_tv_theme(&mr, &mg, &mb);
            SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
            SDL_SetRenderDrawColor(renderer, mr, mg, mb, 170);
            ui_pill(&mk);
        }
''', "")

edit("tabs draw: the title and the cross",
     r'''        pref = ui_tab_order[i] == ui_ptab_slot;
        cross = !pref && ui_tab_media_n() > 1;
        lx = tx + 10;

        ui_tab_name(ui_tab_order[i], name, sizeof(name));
        if (pref) {                             /* v89: a gear, and the short name when the tab is narrow */
            lx += 22;
            ui_icon(UI_IC_GEAR, tx + 10, cy, 15, 245, 245, 245, active ? 240 : 180);
            if (ui_text_width(name, 13) > L.tw - 68)
                snprintf(name, sizeof(name), "Prefs");
        }
        {                                       /* v90b: the title in the middle of the tab, the same room on both sides (the gear and the cross are at the ends) */
            int sp = pref ? 34 : (cross ? 26 : 10);
''', r'''        cross = ui_ntabs > 1;
        lx = tx + 10;

        ui_tab_name(ui_tab_order[i], name, sizeof(name));
        {                                       /* v90b: the title in the middle of the tab, the same room on both sides (the cross is at the end) */
            int sp = cross ? 26 : 10;
''')

edit("home button: dimmed when nothing plays",
     r'''can = cur_tab->is && !cur_tab->is_prefs;''', r'''can = cur_tab->is != NULL;''')

edit("tab keys: Ctrl+, opens the Preferences window, in both layouts",
     r'''    if (!cfg_tabs || !(mod & KMOD_CTRL))
        return 0;
    if (sym == SDLK_t) {''',
     r'''    if (!(mod & KMOD_CTRL))
        return 0;
    if (sym == SDLK_COMMA) {                    /* v91: Ctrl+, = the Preferences window (it closes again the same way) */
        ui_prefs_toggle();
        return 1;
    }
    if (!cfg_tabs)
        return 0;
    if (sym == SDLK_t) {''')

edit("tab keys: Ctrl+W",
     r'''    if (sym == SDLK_w && (cur_tab->is_prefs || ui_tab_media_n() > 1)) {
        if (!cur_tab->is_prefs)
            ui_tab_close_cur();                 /* v89: the Preferences tab stays; so does the last tab that plays things (Ctrl+W is the old key then) */
        return 1;
    }
    if (sym == SDLK_COMMA && ui_ptab_slot >= 0) {   /* v89: Ctrl+, = Preferences and Theming */
        ui_tab_request(ui_ptab_slot);
        return 1;
    }
''', r'''    if (sym == SDLK_w && ui_ntabs > 1) {
        ui_tab_close_cur();                     /* the last tab stays (Ctrl+W is the old key then) */
        return 1;
    }
''')

edit("the Preferences window: open / close helper (after the Home button)",
     r'''/* Called by event_loop when another tab was asked for: park the stream (or close it, if this tab is closing) */''',
     r'''/* v91: the Preferences window opens over the tab that is shown (the idle screen or a playing one) and closes again. The tiled
   view is left first, as the Home button does: it has no menus or panels of its own over it. */
static void ui_prefs_toggle(void)
{
    VideoState *is = cur_tab->is;

    if (!ui_prefs_open) {
        ui_menu_open = 0;
        ui_menu_hover = -1;
        ui_q_open = 0;
        ui_info_open = 0;
        ui_ctx_open = 0;
        ui_q_drag = -1;
        if (is && ui_tv_on(is))
            ui_tv_exit(is);
        ui_prefs_hover = -1;
    }
    ui_prefs_open = !ui_prefs_open;
    ui_wake();
    if (is)
        is->force_refresh = 1;
}

/* Called by event_loop when another tab was asked for: park the stream (or close it, if this tab is closing) */''')

# ---------------------------------------------------------------- the title bar: the gear
edit("strip layout: room for the gear",
     r'''    int x1 = w - UI_TB_PAD - 2 * UI_TB_BTN - 64;    /* the last 64 px stay empty: the window can still be moved by them */''',
     r'''    int x1 = w - UI_TB_PAD - 3 * UI_TB_BTN - 64;    /* the last 64 px stay empty: the window can still be moved by them (v91: the gear takes a button) */''')

edit("title bar: which button is the mouse over (draw)",
     r'''            ui_tb_hover = (mx >= UI_TB_PAD && mx < UI_TB_PAD + UI_TB_BTN) ? 1 :
                          (mx >= w - UI_TB_PAD - UI_TB_BTN && mx < w - UI_TB_PAD) ? 2 :
                          (mx >= w - UI_TB_PAD - 2 * UI_TB_BTN && mx < w - UI_TB_PAD - UI_TB_BTN) ? 3 : 0;''',
     r'''            ui_tb_hover = (mx >= UI_TB_PAD && mx < UI_TB_PAD + UI_TB_BTN) ? 1 :
                          (mx >= w - UI_TB_PAD - UI_TB_BTN && mx < w - UI_TB_PAD) ? 2 :
                          (mx >= w - UI_TB_PAD - 2 * UI_TB_BTN && mx < w - UI_TB_PAD - UI_TB_BTN) ? 3 :
                          (mx >= w - UI_TB_PAD - 3 * UI_TB_BTN && mx < w - UI_TB_PAD - 2 * UI_TB_BTN) ? 4 : 0;   /* v91: 4 = the gear */''')

edit("title bar: the highlight",
     r'''        ui_fan(ui_tb_hover == 1 ? cx1 : ui_tb_hover == 3 ? cx2 - UI_TB_BTN : cx2, cy, 12, 0, 6.28318531, 28, 255, 255, 255, 40);''',
     r'''        ui_fan(ui_tb_hover == 1 ? cx1 : ui_tb_hover == 4 ? cx2 - 2 * UI_TB_BTN : ui_tb_hover == 3 ? cx2 - UI_TB_BTN : cx2, cy, 12, 0,
               6.28318531, 28, 255, 255, 255, 40);''')

edit("title bar: draw the gear before the picture-in-picture button",
     r'''    {                                           /* picture in picture: a window with a small window in its corner */''',
     r'''    ui_icon(UI_IC_GEAR, cx2 - 2 * UI_TB_BTN - 8, cy, 16, 245, 245, 245,      /* v91: the Preferences window; lit while it is open */
            (ui_tb_hover == 4 || ui_prefs_open) ? 255 : 200);
    {                                           /* picture in picture: a window with a small window in its corner */''')

edit("title bar: classic name fits between the buttons",
     r'''        ui_fit_text(name, 14, w - 2 * (UI_TB_PAD + 2 * UI_TB_BTN + 16));''',
     r'''        ui_fit_text(name, 14, w - 2 * (UI_TB_PAD + 3 * UI_TB_BTN + 16));''')

edit("title bar: the gear is not a drag area",
     r'''area->x < w - UI_TB_PAD - 2 * UI_TB_BTN) {''', r'''area->x < w - UI_TB_PAD - 3 * UI_TB_BTN) {''')

edit("title bar mouse: hover",
     r'''        hover = (x >= UI_TB_PAD && x < UI_TB_PAD + UI_TB_BTN) ? 1 : (x >= w - UI_TB_PAD - UI_TB_BTN && x < w - UI_TB_PAD) ? 2 :
                (x >= w - UI_TB_PAD - 2 * UI_TB_BTN && x < w - UI_TB_PAD - UI_TB_BTN) ? 3 : 0;''',
     r'''        hover = (x >= UI_TB_PAD && x < UI_TB_PAD + UI_TB_BTN) ? 1 : (x >= w - UI_TB_PAD - UI_TB_BTN && x < w - UI_TB_PAD) ? 2 :
                (x >= w - UI_TB_PAD - 2 * UI_TB_BTN && x < w - UI_TB_PAD - UI_TB_BTN) ? 3 :
                (x >= w - UI_TB_PAD - 3 * UI_TB_BTN && x < w - UI_TB_PAD - 2 * UI_TB_BTN) ? 4 : 0;''')

edit("title bar mouse: click",
     r'''    } else if (hover == 3) {
        ui_pip_toggle(is);
        if (is)
            is->force_refresh = 1;
    } else {''',
     r'''    } else if (hover == 4) {
        ui_prefs_toggle();                      /* v91: the gear */
    } else if (hover == 3) {
        ui_pip_toggle(is);
        if (is)
            is->force_refresh = 1;
    } else {''')

# ---------------------------------------------------------------- main: no Preferences tab loop
edit("loop of the Preferences tab goes",
     r'''/* The loop of the Preferences tab: what the idle screen's loop does, with the page in place of the menu. Returns when another
   tab was asked for. */''', "", until=r'''/* The idle screen: logo and menu. Returns when something has been added to the queue. */''')

edit("main: no Preferences tab at the start",
     r'''    if (cfg_tabs && cur_tab->window)
        ui_ptab_make();                         /* v89: Preferences and Theming, first in the strip; the player opens on its own tab next to it */
''', "")

edit("main: no Preferences tab loop",
     r'''        if (cur_tab->is_prefs) {                /* v89: the Preferences and Theming tab: its page, until another tab is asked for */
            ui_ptab_loop();
            continue;
        }
''', "")

edit("main: quit when done with several tabs",
     r'''                if (cfg_tabs && ui_tab_media_n() > 1) { /* v87: with other tabs open only this tab closes (v89: the Preferences tab is not one) */''',
     r'''                if (cfg_tabs && ui_ntabs > 1) { /* v87: with other tabs open only this tab closes */''')

edit("main: close tab at end of queue",
     r'''cur_tab->close_at_end && cfg_tabs && ui_tab_media_n() > 1 && q_count > 0''',
     r'''cur_tab->close_at_end && cfg_tabs && ui_ntabs > 1 && q_count > 0''')

edit("main: close tab at end comment",
     r'''/* v90: Tab Options: this tab closes when its queue ends''', r'''/* v90: Playback options: this tab closes when its queue ends''')

if failed:
    print("\n%d edit(s) FAILED: nothing was written." % failed)
    sys.exit(1)
open(PATH, "w", encoding="utf-8").write(src)
print("v91 applied: %d edits" % done)
