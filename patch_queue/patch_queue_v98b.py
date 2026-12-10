#!/usr/bin/env python3
# patch_queue_v98b.py  -  ffplay-custom v98b (on top of v97c; v98 changed no code)
#
#   1. Mixed queues (plan rule R1): a song no longer pulls the player into the tile view. A video that
#      follows songs plays in the full window, unless the person opened the tiles themselves.
#   2. Swipe down with a search open (rule R6): when the page of results is at its top, the swipe leaves
#      the view and PARKS the search (text kept, caret returns). Swiping back up, or back mid-swipe,
#      brings it back.
#
# Not in this patch (still to do from plan section 3): the one hero transition for all views,
# keeping the scroll position of a parked search.
#
# Run it in ~/build/ffmpeg-6.1.1:   python3 ../patch_queue_v98b.py
# A second run changes nothing. Any edit that does not match prints FAILED and nothing is written.

import sys

SRC = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
text = open(SRC, encoding="utf-8").read()
failed = 0
applied = 0
skipped = 0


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
# The tab keeps its parked search
# ---------------------------------------------------------------------------------------------------------------
edit(r'''    int orphan;                         /* v97: 1 = the tab was closed but its PiP window plays on: the slot stays used, the strip does not show it */
''', r'''    int orphan;                         /* v97: 1 = the tab was closed but its PiP window plays on: the slot stays used, the strip does not show it */
    char park_q[96];                    /* v98b: the search that was parked when the view was left with a swipe down (its text) */
    int park_on;                        /* v98b: 1 = a search is parked */
''', "tab: parked search")

edit(r'''    t->end_over = 0;                            /* v97: a new tab follows Preferences for the end of its queue */
    t->orphan = 0;
''', r'''    t->end_over = 0;                            /* v97: a new tab follows Preferences for the end of its queue */
    t->orphan = 0;
    t->park_on = 0;                             /* v98b: a new tab has no parked search */
''', "new tab: no parked search")

# ---------------------------------------------------------------------------------------------------------------
# 1. Mixed queues
# ---------------------------------------------------------------------------------------------------------------
edit(r'''static int ui_vflow = 0;                /* 1 = the queue view is shown over videos too (key L) */
''', r'''static int ui_vflow = 0;                /* 1 = the queue view is shown over videos too (key L) */
static int ui_vflow_by_audio = 0;       /* v98b: 1 = it is on only because a song is drawn (not because the person chose it): a video that follows does not keep it */
''', "flag by audio")

edit(r'''    ui_vflow = on;
    ui_sf_mode = 0;                     /* v57: a view opened another way is the tiles of all */
''', r'''    ui_vflow = on;
    ui_vflow_by_audio = 0;              /* v98b: the person chose it */
    ui_sf_mode = 0;                     /* v57: a view opened another way is the tiles of all */
''', "vflow_set: chosen")

edit(r'''        ui_vflow_auto = 0;
        if (ui_vflow_p < 0.02)
            ui_lv_t = 0;                        /* v60: it opens straight into its layout */
    } else if (is->audio_st) {
        ui_tv_audio = 1;
    }
''', r'''        ui_vflow_auto = 0;
        ui_vflow_by_audio = 0;                  /* v98b: the person opened the view */
        if (ui_vflow_p < 0.02)
            ui_lv_t = 0;                        /* v60: it opens straight into its layout */
    } else if (is->audio_st) {
        ui_tv_audio = 1;
        ui_vflow_by_audio = 0;                  /* v98b: the person opened the tiles over a song: they stay for what follows */
    }
''', "tv_enter: chosen")

edit(r'''    float wv[UI_WAVE_N];

    if (!ui_flow_on(is) || W < 260 || H < 200) {
        ui_flow_n = 0;''', r'''    float wv[UI_WAVE_N];

    if (ui_vflow_by_audio && !ui_tv_audio && is->video_st && !(is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC)) {
        ui_vflow = 0;                           /* v98b: a video follows songs: the queue view was only there for the song, the video plays in the full window */
        ui_vflow_p = 0.0;
        ui_vflow_ep = 0.0;
        ui_vflow_t = 0;
        ui_vflow_auto = 0;
        ui_vflow_by_audio = 0;
        ui_flow_vmode = 0;
        ui_flow_n = 0;
        ui_flow_moving = 0;
        ui_sf_mode = 0;
    }
    if (!ui_flow_on(is) || W < 260 || H < 200) {
        ui_flow_n = 0;''', "flow draw: release for a video")

edit(r'''    if (!ui_flow_vmode) {                       /* an audio item shows the queue view: a video that follows keeps it (L goes to the full screen video) */
        ui_vflow = 1;''', r'''    if (!ui_flow_vmode) {                       /* an audio item shows the queue view (v98b: only for the song: a video that follows plays in the full window) */
        if (!ui_vflow)
            ui_vflow_by_audio = 1;
        ui_vflow = 1;''', "flow draw: audio sets the flag")

edit(r'''    ui_vflow = 0;
    ui_vflow_auto = 0;
    ui_vflow_p = 0.0;''', r'''    ui_vflow = 0;
    ui_vflow_by_audio = 0;                      /* v98b */
    ui_vflow_auto = 0;
    ui_vflow_p = 0.0;''', "view reset: flag")

edit(r'''    ui_sf_mode = cur_tab->sv_sf_mode;
    ui_pt_reset++;
''', r'''    ui_sf_mode = cur_tab->sv_sf_mode;
    ui_vflow_by_audio = ui_vflow && !ui_sf_mode && cur_tab->is && cur_tab->is->audio_st &&      /* v98b: a song's tab has the queue view on only for the song */
                        (!cur_tab->is->video_st || (cur_tab->is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC));
    ui_pt_reset++;
''', "tab apply: flag")

# ---------------------------------------------------------------------------------------------------------------
# 2. Parked search
# ---------------------------------------------------------------------------------------------------------------
edit(r'''static void ui_tv_reset(VideoState *is, int64_t now)
{''', r'''/* v98b: a swipe down that leaves the tiles with a search open parks the search: its text is kept with the tab and the box is cleared, so
   the view that comes next shows the queue. Coming back to the tiles puts the text back (and the caret). */
static void ui_tv_park(void)
{
    snprintf(cur_tab->park_q, sizeof(cur_tab->park_q), "%s", ui_tv_q);
    cur_tab->park_on = 1;
    ui_tv_q[0] = 0;
    ui_tv_searching = 0;
    ui_tv_search();
}

static void ui_tv_unpark(void)
{
    if (!cur_tab->park_on)
        return;
    cur_tab->park_on = 0;
    if (ui_tv_q[0])
        return;                                 /* something new was typed meanwhile: that stays */
    snprintf(ui_tv_q, sizeof(ui_tv_q), "%s", cur_tab->park_q);
    ui_tv_searching = 1;                        /* the caret blinks again */
    ui_tv_search();
}

static void ui_tv_reset(VideoState *is, int64_t now)
{''', "park functions")

edit(r'''    ui_tvc_open = 0;
    ui_pv_request(NULL);
}

static void ui_tv_enter(VideoState *is)''', r'''    ui_tvc_open = 0;
    ui_pv_request(NULL);
    if (!ui_sf_mode)
        ui_tv_unpark();                         /* v98b: the tiles open again: the parked search is back */
}

static void ui_tv_enter(VideoState *is)''', "tv reset: unpark")

edit(r'''        ui_tv_row = ui_tv_focus / L;
        ui_sf_mode = 0;
    }
    ui_tv_moving = 1;''', r'''        ui_tv_row = ui_tv_focus / L;
        ui_sf_mode = 0;
        ui_tv_unpark();                         /* v98b: from the strip back to the tiles: the parked search is back */
    }
    ui_tv_moving = 1;''', "sf level: unpark")

edit(r'''    if ((ui_tv_q[0] || ui_tv_searching) && ui_tv_on(is) && !zone) {     /* v64: while searching, up and down scroll the page of sections (v65: also when the search was started by a tap) */
        if (ui_tv_q[0])''', r'''    if (cur_tab->park_on && !zone && ay * UI_TV_UP_SIGN > 0.0 && ui_tv_on(is) && (ui_tv_audio || ui_sf_cur(is) == 2))
        ui_tv_unpark();                         /* v98b: swiped back up before the view was left: the search comes back, and the swipe goes on as usual */
    if ((ui_tv_q[0] || ui_tv_searching) && ui_tv_on(is) && !zone) {     /* v64: while searching, up and down scroll the page of sections (v65: also when the search was started by a tap) */
        if (ay * UI_TV_UP_SIGN < 0.0 && ui_tv_vt <= 1.0) {      /* v98b: a swipe down with the page of results at its top leaves the view, like overscroll: the search is parked, not closed */
            ui_tv_park();
            if (ui_sf_video(is))
                ui_sf_swipe(is, ay);
            else
                ui_tv_swipe_y(is, ay);
            ui_tv_moving = 1;
            is->force_refresh = 1;
            return;
        }
        if (ui_tv_q[0])''', "wheel: park on swipe down")

# ---------------------------------------------------------------------------------------------------------------
if failed:
    print("%d edit(s) FAILED: nothing was written" % failed)
    sys.exit(1)
if applied:
    open(SRC, "w", encoding="utf-8").write(text)
print("patch_queue_v98b: %d applied, %d already there" % (applied, skipped))
