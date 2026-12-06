#!/usr/bin/env python3
# patch_queue_v94.py - ffplay-custom v94, on top of v93.
#   1. Tabs keep playing in the background (concurrent audio). The option "Pause when switching to another tab" (Playback panel,
#      "This tab" part) makes a tab wait paused, as it did until v93.
#   2. Dropping a file or folder on the window: Preferences > Dropping a file = Play or Add to queue.
#      A drop on a tab of the strip goes to that tab.
#   3. Resume per file: a long file starts again where it was left (Preferences > Resume files).
#
# Usage (from ~/build/ffmpeg-6.1.1):   python3 ../patch_queue_v94.py
# A second run changes nothing. If any edit says FAILED, nothing is written.

import sys

PATH = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
failed = 0
applied = 0
already = 0


def edit(name, old, new):
    """Replace old with new once. If new is already in the file the edit was applied before."""
    global src, failed, applied, already
    if new in src and old != new:
        print("  already there: " + name)
        already += 1
    elif src.count(old) == 1:
        src = src.replace(old, new)
        print("  ok:            " + name)
        applied += 1
    else:
        print("  FAILED:        %s (found %d times, expected once)" % (name, src.count(old)))
        failed += 1


# ---------------------------------------------------------------------------------------------------------------------
# The new code that goes into the tab section: resume per file, and the tabs in the background
# ---------------------------------------------------------------------------------------------------------------------
BG_CODE = r"""/* ----- v94: resume per file -----
   A file that is longer than 10 minutes (a film, a talk, an audiobook: not a song) is remembered where it was left, and starts
   there next time. The places are in ~/.config/ffplay-custom/resume.conf, one line each: seconds, a tab, the path. The 100 files
   used last are kept. A file that is left in its first or last 20 seconds is forgotten (it starts from the top again). */
#define UI_RES_MAX    100
#define UI_RES_MINLEN 600.0             /* seconds: shorter files always start from the beginning */
#define UI_RES_EDGE   20.0              /* seconds at the start and at the end of a file that are not worth keeping */

static char *ui_res_path_v[UI_RES_MAX];
static double ui_res_pos_v[UI_RES_MAX];
static int ui_res_n = 0;
static int ui_res_loaded = 0;

static void ui_res_file(char *out, size_t size)
{
    const char *home = getenv("HOME");

    snprintf(out, size, "%s/.config/ffplay-custom/resume.conf", home ? home : "/tmp");
}

/* Read the file once (the first time it is needed) */
static void ui_res_load(void)
{
    char file[1024], line[PATH_MAX + 64], *tab;
    FILE *f;

    if (ui_res_loaded)
        return;
    ui_res_loaded = 1;
    ui_res_file(file, sizeof(file));
    f = fopen(file, "r");
    if (!f)
        return;
    while (ui_res_n < UI_RES_MAX && fgets(line, sizeof(line), f)) {
        line[strcspn(line, "\n")] = 0;
        tab = strchr(line, '\t');
        if (!tab || atof(line) <= 0.0)
            continue;
        ui_res_path_v[ui_res_n] = av_strdup(tab + 1);
        if (!ui_res_path_v[ui_res_n])
            break;
        ui_res_pos_v[ui_res_n] = atof(line);
        ui_res_n++;
    }
    fclose(f);
}

/* Write the whole list (it is small) */
static void ui_res_write(void)
{
    char file[1024];
    FILE *f;
    int i;

    ui_res_file(file, sizeof(file));
    f = fopen(file, "w");
    if (!f)
        return;
    for (i = 0; i < ui_res_n; i++)
        fprintf(f, "%.1f\t%s\n", ui_res_pos_v[i], ui_res_path_v[i]);
    fclose(f);
}

static int ui_res_find(const char *path)
{
    int i;

    for (i = 0; i < ui_res_n; i++)
        if (!strcmp(ui_res_path_v[i], path))
            return i;
    return -1;
}

/* Remember a file at pos seconds (it goes to the top of the list). pos 0 = forget the file. */
static void ui_res_set(const char *path, double pos)
{
    int i = ui_res_find(path);

    if (i >= 0) {                               /* it is in the list: take it out (it goes back on top below) */
        av_free(ui_res_path_v[i]);
        memmove(&ui_res_path_v[i], &ui_res_path_v[i + 1], (ui_res_n - i - 1) * sizeof(ui_res_path_v[0]));
        memmove(&ui_res_pos_v[i], &ui_res_pos_v[i + 1], (ui_res_n - i - 1) * sizeof(ui_res_pos_v[0]));
        ui_res_n--;
    } else if (pos <= 0.0) {
        return;                                 /* it was not there and nothing is to be kept: nothing to write */
    }
    if (pos > 0.0) {
        char *copy = av_strdup(path);

        if (copy) {
            if (ui_res_n >= UI_RES_MAX) {       /* the list is full: the one used longest ago goes */
                av_free(ui_res_path_v[UI_RES_MAX - 1]);
                ui_res_n--;
            }
            memmove(&ui_res_path_v[1], &ui_res_path_v[0], ui_res_n * sizeof(ui_res_path_v[0]));
            memmove(&ui_res_pos_v[1], &ui_res_pos_v[0], ui_res_n * sizeof(ui_res_pos_v[0]));
            ui_res_path_v[0] = copy;
            ui_res_pos_v[0] = pos;
            ui_res_n++;
        }
    }
    ui_res_write();
}

/* A stream is closed: remember where it was (or forget it, if it was played to the end or only just started) */
static void ui_resume_save(VideoState *is)
{
    double pos, start, dur;

    if (!cfg_resume || !is || !is->filename)
        return;
    ui_res_load();
    if (is->ui_finished) {                      /* the reader got to the end: played through */
        ui_res_set(is->filename, 0.0);
        return;
    }
    if (!is->ic || is->ic->duration <= 0)
        return;
    dur = is->ic->duration / (double)AV_TIME_BASE;
    if (dur < UI_RES_MINLEN)
        return;                                 /* a song: always from the beginning */
    pos = get_master_clock(is);
    if (isnan(pos))
        return;
    start = is->ic->start_time != AV_NOPTS_VALUE ? is->ic->start_time / (double)AV_TIME_BASE : 0.0;
    if (pos - start < UI_RES_EDGE || dur - (pos - start) < UI_RES_EDGE)
        ui_res_set(is->filename, 0.0);
    else
        ui_res_set(is->filename, pos);
}

/* A stream was just opened: go to the place it was left at, if there is one */
static void ui_resume_apply(VideoState *is)
{
    int i;

    if (!cfg_resume || !is || !is->filename)
        return;
    ui_res_load();
    i = ui_res_find(is->filename);
    if (i >= 0)
        stream_seek(is, (int64_t)(ui_res_pos_v[i] * AV_TIME_BASE), 0, 0);
}

/* ----- v94: the tabs in the background (concurrent audio) -----
   A tab that is left keeps playing (unless its option "Pause when switching to another tab" is on). The loops of the shown tab
   call ui_bg_tick() many times a second, and it looks after the other tabs one at a time, each as if it were the shown one
   (cur_tab is switched to it for a moment, the way ui_tab_destroy does it):
   - the pictures of a video are used up on time without drawing them, so the reader never waits and the sound goes on;
   - the sleep timer of the tab keeps running;
   - when its item is over (the reader says so in is->ui_finished) the next item of its queue is opened, with the same rules as
     the main loop (repeat, the sleep stop, a file that is gone, quit or close at the end of the queue). No crossfade in the
     background: the next item simply follows. */

/* The end of one stream is waiting in the event queue: take it out, the other events stay */
static void ui_flush_quit_of(const void *stream)
{
    SDL_Event ev[32];
    int n, i;

    SDL_PumpEvents();
    n = SDL_PeepEvents(ev, 32, SDL_GETEVENT, FF_QUIT_EVENT, FF_QUIT_EVENT);
    for (i = 0; i < n; i++)
        if (ev[i].user.data1 != stream)
            SDL_PushEvent(&ev[i]);
}

/* The item of the tab t is over: close it and open the next one (cur_tab is t) */
static void ui_bg_next(Tab *t)
{
    VideoState *is = t->is, *ns;
    int next, tries, skip_dir;

    if (ui_failed_is == (const void *)is) {     /* it could not be opened: it counts as skipped */
        ui_failed_is = NULL;
        ui_user_skip = 1;
    } else {
        ui_played_any = 1;
    }
    ui_session_volume = is->audio_volume;       /* the next item starts at this volume */
    ui_resume_save(is);
    ui_xf_abort();
    stream_close(is);
    ui_flush_quit_of(is);
    t->is = NULL;
    queue_reap();

    for (tries = 0; tries < FFMAX(q_count, 1) + 1; tries++) {
        if (q_pos >= 0 && q_pos < q_count && q_sleep_item && q_sleep_item == q_items[q_pos]) {
            q_sleep_item = NULL;                /* the item the sleep timer waited for is over */
            ui_sleep_sel = 0;
            if (!ui_user_skip)
                q_hold = 1;                     /* it ended by itself: stop here */
        }
        q_user_ended = ui_user_skip;
        ui_user_skip = 0;
        next = queue_next();
        if (next >= q_count && q_repeat == 1 && q_count > 0 && ui_played_any)
            next = 0;                           /* repeat the queue: back to the top */
        if (q_hold && q_forced < 0)
            return;                             /* stopped by the sleep timer: the tab waits for the user */
        if (next >= q_count) {                  /* the end of the queue */
            if (q_count > 0 && ui_played_any && ui_ntabs > 1 && (cfg_quit_when_done || (t->close_at_end && cfg_tabs)))
                ui_tab_destroy((int)(t - ui_tabs));     /* the tab closes, the others go on */
            return;                             /* otherwise it is on its idle screen when it is shown */
        }
        q_pos = next;
        skip_dir = q_step < 0 ? -1 : 1;
        q_step = 1;
        q_played[q_pos] = 1;
        q_forced = -1;
        if (ui_file_missing(q_items[q_pos])) {  /* deleted since it was queued: skip it */
            ui_user_skip = 1;
            q_step = skip_dir;
            continue;
        }
        startup_volume = 100;
        ns = stream_open(q_items[q_pos], file_iformat);
        if (!ns) {
            ui_user_skip = 1;
            continue;
        }
        if (ui_session_volume >= 0)
            ns->audio_volume = ui_session_volume;
        ui_resume_apply(ns);
        t->is = ns;
        return;
    }
    q_step = 1;                                 /* every item was missing: the tab waits on its idle screen */
}

/* One round for the tab t, which is not shown (cur_tab is t) */
static void ui_bg_run(Tab *t)
{
    VideoState *is = t->is;
    double remaining = 0.01;
    int saved;

    if (is->ui_finished) {                      /* its item is over: the next one */
        ui_bg_next(t);
        return;
    }
    ui_sleep_tick(is);                          /* the sleep timer of this tab */
    if (is->ui_hold && !is->ui_held) {          /* the last picture of its last video: it waits there, paused */
        if (!is->paused)
            toggle_pause(is);
        is->ui_held = 1;
    }
    if (is->video_st && !is->paused && !(is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC)) {
        saved = display_disable;
        display_disable = 1;                    /* video_refresh then uses the pictures up on time and draws none */
        video_refresh(is, &remaining);
        display_disable = saved;
    }
}

static void ui_bg_tick(void)
{
    static int64_t next = 0;
    int64_t now = av_gettime_relative();
    Tab *keep = cur_tab, *t;
    int i;

    if (ui_ntabs < 2 || now < next)
        return;
    next = now + 8000;                          /* about 120 rounds a second at most */
    for (i = 0; i < UI_TAB_MAX; i++) {
        t = &ui_tabs[i];
        if (!t->used || t == keep || !t->is)
            continue;
        cur_tab = t;
        ui_bg_run(t);                           /* (a tab that closes itself there is gone: its slot is not used any more) */
        cur_tab = keep;
    }
}

/* The name a tab shows */
"""

# ---------------------------------------------------------------------------------------------------------------------
# Dropping files on the window
# ---------------------------------------------------------------------------------------------------------------------
DROP_CODE = r"""/* ----- v94: dropping files on the window -----
   A file or a folder dropped on the window goes to the tab that is shown, or to the tab of the strip it is dropped on.
   Preferences > Dropping a file: Play = it plays right away (the queue is kept: the dropped items are added at its end and the
   first one is played), Add to queue = it is only added. Several files dropped together: the first one plays, the others follow
   it in the queue. Works on an idle tab and on a tab that plays. */
static int ui_drop_slot = -1;           /* the tab the files of this drop go to (-1 = not known yet) */
static int ui_drop_n = 0;               /* how many files of this drop were taken so far */

static void ui_drop_event(SDL_Event *ev, VideoState *shown)
{
    Tab *keep = cur_tab, *t;
    int gx, gy, wx, wy, w = 0, ti = 0, tk, seq0, n0, i, play = 0;
    char *path;

    if (ev->type == SDL_DROPBEGIN || ev->type == SDL_DROPCOMPLETE) {
        ui_drop_slot = -1;                      /* a new drop starts, or this one is over */
        ui_drop_n = 0;
        return;
    }
    path = ev->drop.file;
    if (!path)
        return;
    if (ui_drop_slot < 0) {                     /* the first file: which tab is it dropped on? */
        ui_drop_slot = (int)(keep - ui_tabs);
        if (cfg_tabs && keep->window) {
            SDL_GetGlobalMouseState(&gx, &gy);
            SDL_GetWindowPosition(keep->window, &wx, &wy);
            SDL_GetWindowSize(keep->window, &w, NULL);
            tk = ui_tabs_hit(w, gx - wx, gy - wy, &ti);
            if (tk == 1 || tk == 2)             /* on a tab of the strip */
                ui_drop_slot = ui_tab_order[ti];
        }
    }
    t = &ui_tabs[ui_drop_slot];
    if (!t->used) {
        SDL_free(path);
        return;
    }
    cur_tab = t;                                /* the queue code works on the current tab */
    seq0 = q_seq_next;
    n0 = q_count;
    queue_add_path(path);
    if (q_count > n0) {
        if (!cfg_drop_add && ui_drop_n == 0) {  /* Play: the first file of the drop starts now */
            for (i = 0; i < q_count; i++)       /* (found by its number: shuffle may have put it anywhere) */
                if (q_seq[i] == seq0) {
                    q_forced = i;
                    break;
                }
            q_hold = 0;
            q_home = 0;
            play = 1;
            if (t != keep && t->is) {           /* a tab that is not shown: what it plays stops, then it is shown and plays the item */
                ui_resume_save(t->is);
                ui_xf_abort();
                stream_close(t->is);
                ui_flush_quit_of(t->is);
                t->is = NULL;
                queue_reap();
            }
        }
        ui_drop_n++;
    }
    cur_tab = keep;
    if (play && t == keep && shown)
        ui_end_current(shown);                  /* the stream that plays ends: the main loop goes on with the item asked for */
    else if (play && t != keep)
        ui_tab_request((int)(t - ui_tabs));
    if (shown)
        shown->force_refresh = 1;
    ui_wake();
    SDL_free(path);
}

static void ui_idle_loop(void)
{
    SDL_Event ev;
"""

# ---------------------------------------------------------------------------------------------------------------------
# The edits
# ---------------------------------------------------------------------------------------------------------------------
edit("VideoState: finished flag, owner tab, gain pointer",
     r"""    volatile int ui_hold;       /* the reader saw the end of the last video: pause on its last picture */
""",
     r"""    volatile int ui_hold;       /* the reader saw the end of the last video: pause on its last picture */
    volatile int ui_finished;   /* v94: the reader is done (the item ended or could not be opened): a tab in the background moves on by itself */
    int ui_slot;                /* v94: the tab (its place in ui_tabs[]) this stream plays in */
    float *ui_gain_p;           /* v94: the sleep timer gain of that tab: the audio callback reads it, whichever tab is shown */
""")

edit("Tab: pause_switch",
     r"""    double speed;                       /* v93: playback speed of this tab (0 = normal), kept across its queue */
""",
     r"""    double speed;                       /* v93: playback speed of this tab (0 = normal), kept across its queue */
    int pause_switch;                   /* v94: Tab Options: 1 = the tab pauses when it is left (0 = it plays on in the background) */
""")

edit("forward declarations",
     r"""static void ui_tab_request(int slot);           /* v89: the menu code is above the tab code */
""",
     r"""static void ui_tab_request(int slot);           /* v89: the menu code is above the tab code */
static void ui_bg_tick(void);                   /* v94: the tabs in the background (the loops are above the tab code) */
static void ui_resume_save(VideoState *is);     /* v94: resume per file */
""")

edit("settings variables",
     r"""static int     cfg_tab_close_end = 0;       /* v90: Tab Options default for new tabs: close the tab when its queue ends */
""",
     r"""static int     cfg_tab_close_end = 0;       /* v90: Tab Options default for new tabs: close the tab when its queue ends */
static int     cfg_tab_pause_switch = 0;    /* v94: Tab Options default for new tabs: pause the tab when it is left */
static int     cfg_drop_add = 0;            /* v94: a dropped file: 0 = plays right away, 1 = is added to the queue */
static int     cfg_resume = 1;              /* v94: 1 = a long file starts again where it was left */
""")

edit("settings table: three new settings",
     r"""    { "crossfade", ST_INT, &cfg_crossfade, 0, 0, 10, 0,
""",
     r"""    { "tab_pause_on_switch", ST_BOOL, &cfg_tab_pause_switch, 0, 0, 1, 0,
      "Tab Options: 1 = a tab pauses when you switch to another tab and plays on when you come back, 0 = it keeps playing in the background. New tabs start with the value last set" },
    { "drop_action", ST_INT, &cfg_drop_add, 0, 0, 1, 0,
      "A file or folder dropped on the window: 0 = it plays right away (the queue is kept), 1 = it is added to the end of the queue of the tab it is dropped on",
      "Dropping a file", SC_GENERAL, 16 },
    { "resume_files", ST_BOOL, &cfg_resume, 1, 0, 1, 0,
      "1 = a file longer than 10 minutes starts again where it was left, 0 = every file starts from the beginning. The places are kept in resume.conf",
      "Resume files", SC_GENERAL, 17 },
    { "crossfade", ST_INT, &cfg_crossfade, 0, 0, 10, 0,
""")

edit("Preferences: row count",
     r"""#define UI_PREF_ROWS 16 """,
     r"""#define UI_PREF_ROWS 18 """)

edit("Preferences: row names",
     r"""    "Interface layout", "Home button"
};""",
     r"""    "Interface layout", "Home button", "Dropping a file", "Resume files"
};""")

edit("Preferences: choices of the two rows",
     r"""    case 16:                                    /* v90: Home button */
        snprintf(store[0], 20, "Off");
        snprintf(store[1], 20, "On");
        n = 2;
        *sel = cfg_home ? 1 : 0;
        break;
""",
     r"""    case 16:                                    /* v90: Home button */
        snprintf(store[0], 20, "Off");
        snprintf(store[1], 20, "On");
        n = 2;
        *sel = cfg_home ? 1 : 0;
        break;
    case 17:                                    /* v94: Dropping a file */
        snprintf(store[0], 20, "Play");
        snprintf(store[1], 20, "Add to queue");
        n = 2;
        *sel = cfg_drop_add ? 1 : 0;
        break;
    case 18:                                    /* v94: Resume files */
        snprintf(store[0], 20, "Off");
        snprintf(store[1], 20, "On");
        n = 2;
        *sel = cfg_resume ? 1 : 0;
        break;
""")

edit("Preferences: choosing",
     r"""    case 16: cfg_home = idx != 0; break;        /* v90: Home button */
""",
     r"""    case 16: cfg_home = idx != 0; break;        /* v90: Home button */
    case 17: cfg_drop_add = idx != 0; break;    /* v94: Dropping a file: Play or Add to queue */
    case 18: cfg_resume = idx != 0; break;      /* v94: Resume files */
""")

edit("Preferences: search words",
     r"""    "home button tab strip stop idle screen browser queue"                                       /* 15 Home button (v90) */
};""",
     r"""    "home button tab strip stop idle screen browser queue",                                      /* 15 Home button (v90) */
    "drop dropping drag file folder play add queue tab open",                                    /* 16 Dropping a file (v94) */
    "resume continue where left off position remember video file film restart beginning"         /* 17 Resume files (v94) */
};""")

edit("Preferences: icons",
     r"""                                               UI_IC_BOOKMARK };
        double hv;""",
     r"""                                               UI_IC_BOOKMARK, UI_IC_OPEN, UI_IC_BOOKMARK };
        double hv;""")

edit("Playback panel: two options",
     r"""static int ui_tabopt_n(void)    /* how many options of the tab there are (one for now) */
{
    return 1;
}""",
     r"""static int ui_tabopt_n(void)    /* how many options of the tab there are (v94: two) */
{
    return 2;
}""")

edit("Playback panel: option names and switches",
     r"""static const char *ui_tabopt_name(int i)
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
}""",
     r"""static const char *ui_tabopt_name(int i)
{
    return i == 1 ? "Pause when switching to another tab" : "Close tab at end of queue";
}

static int ui_tabopt_get(int i)
{
    return i == 1 ? cur_tab->pause_switch : cur_tab->close_at_end;
}

static void ui_tabopt_flip(int i)
{
    if (i == 1) {                                   /* v94: pause when switching */
        cur_tab->pause_switch = !cur_tab->pause_switch;
        cfg_tab_pause_switch = cur_tab->pause_switch;
    } else {
        cur_tab->close_at_end = !cur_tab->close_at_end;
        cfg_tab_close_end = cur_tab->close_at_end;  /* this value is now the one new tabs start with */
    }
    settings_save();
}""")

edit("new tab: its own pause option",
     r"""    t->speed = 0.0;                             /* v93: a new tab plays at normal speed */
""",
     r"""    t->speed = 0.0;                             /* v93: a new tab plays at normal speed */
    t->pause_switch = cfg_tab_pause_switch;     /* v94: Tab Options: the value last set */
""")

edit("destroy a tab: remember its place first",
     r"""    if (t->is) {
        stream_close(t->is);
        t->is = NULL;
    }
    queue_clear();""",
     r"""    if (t->is) {
        ui_resume_save(t->is);                  /* v94 */
        stream_close(t->is);
        t->is = NULL;
    }
    queue_clear();""")

edit("leaving a tab: it keeps playing unless the option is on",
     r"""    ui_session_volume = is->audio_volume;
    if (!is->paused) {
        toggle_pause(is);
        cur_tab->parked_paused = 1;
    } else {
        cur_tab->parked_paused = 0;
    }
    ui_seek_want = 0;""",
     r"""    ui_session_volume = is->audio_volume;
    is->xf_gain = 1.0f;                         /* v94: a crossfade that was going is over (the background does none) */
    if (!is->paused && cur_tab->pause_switch) { /* v94: the option is on: the tab waits, paused, and plays on when it is shown again */
        toggle_pause(is);
        cur_tab->parked_paused = 1;
    } else {
        cur_tab->parked_paused = 0;             /* it plays on in the background (a tab that was paused stays paused) */
    }
    ui_seek_want = 0;""")

edit("coming back to a tab: its item may have ended meanwhile",
     r"""    if (cur_tab->parked_paused) {
        toggle_pause(is);
        cur_tab->parked_paused = 0;
    }
    if (q_pos >= 0 && q_pos < q_count) {
        input_filename = q_items[q_pos];""",
     r"""    if (cur_tab->parked_paused) {
        toggle_pause(is);
        cur_tab->parked_paused = 0;
    }
    if (is->ui_finished) {                      /* v94: its item ended in the background a moment ago: on to the next one */
        SDL_Event e;

        SDL_zero(e);
        e.type = FF_QUIT_EVENT;
        e.user.data1 = is;
        SDL_PushEvent(&e);
    }
    if (q_pos >= 0 && q_pos < q_count) {
        input_filename = q_items[q_pos];""")

edit("the tab code: resume per file and the background",
     r"""/* The name a tab shows */
""",
     BG_CODE)

edit("do_exit: remember where every stream is",
     r"""    ui_pip_save();                              /* a miniplayer that is still open is remembered where it is */
    if (is)
        volume_save(is->audio_volume);""",
     r"""    ui_pip_save();                              /* a miniplayer that is still open is remembered where it is */
    {                                           /* v94: resume per file: every tab that plays (the shown one included) */
        int k;

        for (k = 0; k < UI_TAB_MAX; k++)
            if (ui_tabs[k].used && ui_tabs[k].is)
                ui_resume_save(ui_tabs[k].is);
    }
    if (is)
        volume_save(is->audio_volume);""")

edit("ui_end_stream: remember the place",
     r"""static void ui_end_stream(VideoState *is)
{
    ui_session_volume = is->audio_volume;""",
     r"""static void ui_end_stream(VideoState *is)
{
    ui_resume_save(is);                     /* v94: resume per file */
    ui_session_volume = is->audio_volume;""")

edit("audio callback: the gain of the stream's own tab",
     r"""is->audio_volume * is->xf_gain * ui_sleep_gain + 0.5f""",
     r"""is->audio_volume * is->xf_gain * (is->ui_gain_p ? *is->ui_gain_p : 1.0f) + 0.5f""")

edit("stream_open: owner tab and gain",
     r"""    is->xf_gain = xf_open_gain;
    is->stream_id = ++ui_stream_serial;""",
     r"""    is->xf_gain = xf_open_gain;
    is->ui_slot = (int)(cur_tab - ui_tabs);     /* v94: the tab this stream plays in (a tab in the background has its own sleep timer) */
    is->ui_gain_p = &ui_sleep_gain;             /* (ui_sleep_gain is a macro for the field of cur_tab) */
    is->stream_id = ++ui_stream_serial;""")

edit("read_thread: say that the reader is done",
     r"""        event.type = FF_QUIT_EVENT;
        event.user.data1 = is;
        SDL_PushEvent(&event);
    }
    SDL_DestroyMutex(wait_mutex);""",
     r"""        is->ui_finished = 1;                    /* v94: a tab in the background sees this and moves on (the event only reaches the shown tab) */
        event.type = FF_QUIT_EVENT;
        event.user.data1 = is;
        SDL_PushEvent(&event);
    }
    SDL_DestroyMutex(wait_mutex);""")

edit("hold on the last picture: only for the shown tab",
     r"""    return !cfg_quit_when_done && is != xf_stream && q_repeat == 0 &&""",
     r"""    return &ui_tabs[is->ui_slot] == cur_tab &&      /* v94: the queue read here is the shown tab's: a tab in the background just ends */
           !cfg_quit_when_done && is != xf_stream && q_repeat == 0 &&""")

edit("refresh loop: look after the other tabs",
     r"""        UI_TIMED(ui_sleep_tick(is));
""",
     r"""        UI_TIMED(ui_sleep_tick(is));
        ui_bg_tick();                           /* v94: the tabs in the background */
""")

edit("idle loop: the drop code, the idle loop head",
     r"""static void ui_idle_loop(void)
{
    SDL_Event ev;
""",
     DROP_CODE)

edit("idle loop: look after the other tabs",
     r"""        ui_sleep_tick(NULL);
        ui_mpris_tick(NULL);
        ui_pk_scan_tick(NULL);""",
     r"""        ui_sleep_tick(NULL);
        ui_bg_tick();               /* v94: the tabs in the background */
        ui_mpris_tick(NULL);
        ui_pk_scan_tick(NULL);""")

edit("idle loop: drops",
     r"""            case SDL_MOUSEWHEEL:
                ui_queue_wheel(&ev);
                break;""",
     r"""            case SDL_DROPBEGIN:                 /* v94 */
            case SDL_DROPFILE:
            case SDL_DROPCOMPLETE:
                ui_drop_event(&ev, NULL);
                break;
            case SDL_MOUSEWHEEL:
                ui_queue_wheel(&ev);
                break;""")

edit("event loop: drops",
     r"""        case SDL_QUIT:
            do_exit(cur_stream);
            break;
        case FF_TAB_EVENT:""",
     r"""        case SDL_QUIT:
            do_exit(cur_stream);
            break;
        case SDL_DROPBEGIN:                     /* v94: a file dropped on the window */
        case SDL_DROPFILE:
        case SDL_DROPCOMPLETE:
            ui_drop_event(&event, cur_stream);
            break;
        case FF_TAB_EVENT:""")

edit("main loop: resume where the file was left",
     r"""            if (ui_session_volume >= 0)
                is->audio_volume = ui_session_volume;
        }
ui_run_stream:""",
     r"""            if (ui_session_volume >= 0)
                is->audio_volume = ui_session_volume;
            ui_resume_apply(is);                /* v94: a long file starts where it was left */
        }
ui_run_stream:""")

edit("first tab: Tab Options defaults",
     r"""    ui_tabs[0].close_at_end = cfg_tab_close_end;    /* v90: Tab Options default */
""",
     r"""    ui_tabs[0].close_at_end = cfg_tab_close_end;    /* v90: Tab Options default */
    ui_tabs[0].pause_switch = cfg_tab_pause_switch; /* v94 */
""")

# ---------------------------------------------------------------------------------------------------------------------
if failed:
    print("\n%d edit(s) FAILED: nothing was written. Is this the v93 source?" % failed)
    sys.exit(1)
if applied:
    open(PATH, "w", encoding="utf-8").write(src)
print("\nDone: %d applied, %d already there (%s)" % (applied, already, PATH))
