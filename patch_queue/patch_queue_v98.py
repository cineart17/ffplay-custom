#!/usr/bin/env python3
# patch_queue_v98.py  -  ffplay-custom v98 (on top of v97c)
#
#   1. View model: a per-tab "view" (Full window / Stripfilm / Small tiles) that
#      stays across items, music to video and back, and on auto-advance. New
#      playback starts in Full unless the tab is set to another view.
#   2. "View new tabs in" setting (Full window / Stripfilm / Small tiles),
#      saved and used for new tabs.
#
# Run it in ~/build/ffmpeg-6.1.1:   python3 ../patch_queue_v98.py
# A second run changes nothing. Any edit that does not match prints FAILED and nothing is written.

import sys

SRC = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
text = open(SRC, encoding="utf-8").read()
failed = 0
applied = 0
skipped = 0
if "tab_view" in text:
    print("patch_queue_v98: already applied")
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
# The tab: a per-tab view field
# ---------------------------------------------------------------------------------------------------------------
edit(r'''    int sv_sf_mode;
''', r'''    int sv_sf_mode;
    int view;                       /* v98: the tab's view: 0 = Full window, 1 = Stripfilm, 2 = Small tiles */
''', "tab view field")

edit(r'''static int     cfg_tab_pip_close = 0;       /* v97: Tab Options default for new tabs: closing the tab leaves its PiP window playing */
''', r'''static int     cfg_tab_pip_close = 0;       /* v97: Tab Options default for new tabs: closing the tab leaves its PiP window playing */
static int     cfg_tab_view = 0;          /* v98: Tab Options default for new tabs: the view a tab opens in: 0 = Full window, 1 = Stripfilm, 2 = Small tiles */
''', "cfg_tab_view")

# settings table entry
edit(r'''    { "tab_pip_close_continue", ST_BOOL, &cfg_tab_pip_close, 0, 0, 1, 0,
      "Tab Options: 1 = closing a tab that is playing leaves its picture in picture window playing on its own (the window closes with its x, or when its queue ends), 0 = the window goes with the tab. New tabs start with the value last set",
      "Continue in PiP when closing a tab", SC_PLAYBACK, 23 },
''', r'''    { "tab_pip_close_continue", ST_BOOL, &cfg_tab_pip_close, 0, 0, 1, 0,
      "Tab Options: 1 = closing a tab that is playing leaves its picture in picture window playing on its own (the window closes with its x, or when its queue ends), 0 = the window goes with the tab. New tabs start with the value last set",
      "Continue in PiP when closing a tab", SC_PLAYBACK, 23 },
    { "tab_view", ST_INT, &cfg_tab_view, 0, 0, 2, 0,
      "Tab Options: the view a new tab opens in: 0 = Full window (the video or music fills the window), 1 = Stripfilm (the playing item in a large tile, the queue as a strip below), 2 = Small tiles (all items in a grid or list). New tabs start with the value last set",
      "View new tabs in", SC_PLAYBACK, 24 },
''', "tab_view entry")

# ui_pip_reset: reset view for a copied tab
edit(r'''    t->sv_sf_mode = 0;
''', r'''    t->sv_sf_mode = 0;
    t->view = 0;                          /* v98: a copied tab starts in Full view */
''', "pip reset view")

# new tab fields: set default view
edit(r'''    t->end_over = 0;                            /* v97: a new tab follows Preferences for the end of its queue */
    t->orphan = 0;
''', r'''    t->end_over = 0;                            /* v97: a new tab follows Preferences for the end of its queue */
    t->orphan = 0;
    t->view = cfg_tab_view;               /* v98: the tab opens in its saved view */
''', "new tab view")

# first tab: set default view
edit(r'''    ui_tabs[0].pip_close = cfg_tab_pip_close;       /* v97 */
''', r'''    ui_tabs[0].pip_close = cfg_tab_pip_close;       /* v97 */
    ui_tabs[0].view = cfg_tab_view;           /* v98 */
''', "first tab view")

# ui_tab_leave: save the view
edit(r'''    cur_tab->sv_vflow = ui_vflow;               /* v95b: kept with the tab: a song's tab has its queue view on all the time, and a video that follows songs in the same tab keeps it */
    cur_tab->sv_vflow_p = ui_vflow_p;
    cur_tab->sv_sf_mode = ui_sf_mode;
''', r'''    cur_tab->sv_vflow = ui_vflow;               /* v95b: kept with the tab: a song's tab has its queue view on all the time, and a video that follows songs in the same tab keeps it */
    cur_tab->sv_vflow_p = ui_vflow_p;
    cur_tab->sv_sf_mode = ui_sf_mode;
    cur_tab->view = ui_sf_mode ? 1 : (ui_vflow ? 2 : 0);     /* v98: the tab's view (Full / Stripfilm / Small tiles) */
''', "leave: save view")

# ui_tab_apply: restore the view
edit(r'''    ui_vflow = cur_tab->sv_vflow;               /* v95b: this tab's own queue view (the reset above is for what it had not got) */
    ui_vflow_p = cur_tab->sv_vflow_p;
    ui_vflow_ep = ui_vflow_p * ui_vflow_p * (3.0 - 2.0 * ui_vflow_p);
    ui_sf_mode = cur_tab->sv_sf_mode;
''', r'''    ui_vflow = cur_tab->sv_vflow;               /* v95b: this tab's own queue view (the reset above is for what it had not got) */
    ui_vflow_p = cur_tab->sv_vflow_p;
    ui_vflow_ep = ui_vflow_p * ui_vflow_p * (3.0 - 2.0 * ui_vflow_p);
    ui_sf_mode = cur_tab->sv_sf_mode;
    /* v98: the tab's view (Full / Stripfilm / Small tiles) overrides the restored globals */
    if (cur_tab->view == 1) { ui_vflow = 1; ui_sf_mode = 1; }
    else if (cur_tab->view == 2) { ui_vflow = 1; ui_sf_mode = 0; }
    else { ui_vflow = 0; ui_sf_mode = 0; }
    ui_vflow_ep = ui_vflow_p * ui_vflow_p * (3.0 - 2.0 * ui_vflow_p);
''', "apply: restore view")

# ---------------------------------------------------------------------------------------------------------------
if failed:
    print("%d edit(s) FAILED: nothing was written" % failed)
    sys.exit(1)
if applied:
    open(SRC, "w", encoding="utf-8").write(text)
print("patch_queue_v98: %d applied, %d already there" % (applied, skipped))
