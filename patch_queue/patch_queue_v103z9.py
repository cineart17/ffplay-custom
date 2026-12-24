#!/usr/bin/env python3
"""v103z9: privacy traces, Privacy preferences, zenity closes on quit, missing-file check in the background.
Run from ~/build/ffmpeg-6.1.1. Nothing is written unless every edit fits."""
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
if "v103z9" in src:
    print("Already applied (v103z9): nothing changed.")
    sys.exit(0)

count = 0

def edit(name, old, new):
    global src, count
    n = src.count(old)
    if n != 1:
        sys.exit("FAILED at '%s': anchor found %d times. Nothing was written." % (name, n))
    src = src.replace(old, new)
    count += 1
    print("ok  " + name)

# ---------------- timing.conf follows the hidden / deleted rules ----------------
edit("forward declarations",
"static void ui_tm_load(void)                    /* once, the first time it is needed */\n{",
"""static int ui_path_hidden(const char *path);    /* v103z9 */
static int ui_path_gone(const char *path);
static void ui_tm_write(void);
static void ui_tm_load(void)                    /* once, the first time it is needed */
{
    int dropped = 0;""")

edit("timing: skip hidden and deleted",
"""            continue;
        ui_tm_path_v[ui_tm_n] = av_strdup(tab2 + 1);""",
"""            continue;
        if (ui_path_hidden(tab2 + 1) || ui_path_gone(tab2 + 1)) {      /* v103z9 */
            dropped = 1;
            continue;
        }
        ui_tm_path_v[ui_tm_n] = av_strdup(tab2 + 1);""")

edit("timing: rewrite after dropping",
"""        ui_tm_n++;
    }
    fclose(f);
}

static void ui_tm_write(void) """,
"""        ui_tm_n++;
    }
    fclose(f);
    if (dropped)
        ui_tm_write();
}

static void ui_tm_write(void) """)

edit("timing: nothing kept for hidden files",
"""    ui_tm_load();
    i = ui_tm_find(kind, path);
    if (i >= 0) {
        if (ui_tm_ms_v[i] == ms)""",
"""    ui_tm_load();
    if (ui_path_hidden(path))                   /* v103z9 */
        ms = 0;
    i = ui_tm_find(kind, path);
    if (i >= 0) {
        if (ui_tm_ms_v[i] == ms)""")

# ---------------- recent places ----------------
edit("places: prune on load",
"""        if (line[0] == '/')
            ui_pk_rec[ui_pk_nrec++] = strdup(line);
    }
    fclose(f);
}""",
"""        if (line[0] == '/' && !ui_path_hidden(line) && !ui_path_gone(line))     /* v103z9 */
            ui_pk_rec[ui_pk_nrec++] = strdup(line);
    }
    fclose(f);
    ui_pk_rec_save();
}""")

edit("places: save prototype",
"static void ui_pk_rec_load(void)\n{",
"static void ui_pk_rec_save(void);\nstatic void ui_pk_rec_load(void)\n{")

edit("places: prune on add, respect the switch",
"""    int i, at = ui_pk_nrec;

    ui_pk_rec_load();
    for (i = 0; i < ui_pk_nrec; i++)""",
"""    int i, n, at;

    ui_pk_rec_load();
    for (i = n = 0; i < ui_pk_nrec; i++) {      /* v103z9: deleted folders go */
        if (ui_path_gone(ui_pk_rec[i]))
            free(ui_pk_rec[i]);
        else
            ui_pk_rec[n++] = ui_pk_rec[i];
    }
    ui_pk_nrec = n;
    if (!cfg_remember_recent || ui_path_hidden(dir)) {
        ui_pk_rec_save();
        ui_pk_tree_recents();
        return;
    }
    at = ui_pk_nrec;
    for (i = 0; i < ui_pk_nrec; i++)""")

edit("recent files respect the switch",
"""    if (!name || !strcmp(name, "-") || !strncmp(name, "pipe:", 5) || strchr(name, '\\n'))
        return;""",
"""    if (!cfg_remember_recent || !name || !strcmp(name, "-") || !strncmp(name, "pipe:", 5) || strchr(name, '\\n'))
        return;""")

# ---------------- cover cache ----------------
edit("covers: none for hidden files",
"""    if (home && is->ic) {
        for (i = 0; i < is->ic->nb_streams; i++) {""",
"""    if (home && is->ic && !ui_path_hidden(is->filename)) {      /* v103z9 */
        for (i = 0; i < is->ic->nb_streams; i++) {""")

# ---------------- settings and the Privacy card ----------------
edit("new variables",
"static int     cfg_exact_seek = 1;",
"""static int     cfg_remember_recent = 1;     /* v103z9 */
static int     cfg_privacy_button = 0;      /* v103z9: the Clear rows have nothing to keep */
static int     cfg_exact_seek = 1;""")

edit("settings table",
'''      "Font file for the text (leave empty to use the system font)" }
};''',
'''      "Font file for the text (leave empty to use the system font)" },
    { "remember_recent", ST_BOOL, &cfg_remember_recent, 1, 0, 1, 0,
      "Privacy: 1 = the files and folders played last are remembered, 0 = nothing new is added to those lists",
      "Remember recent files", SC_GENERAL, 33 },
    { "clear_recents", ST_BOOL, &cfg_privacy_button, 0, 0, 1, 0, NULL, "Recent files and folders", SC_GENERAL, 34 },
    { "clear_resume", ST_BOOL, &cfg_privacy_button, 0, 0, 1, 0, NULL, "Resume positions", SC_GENERAL, 35 },
    { "clear_covers", ST_BOOL, &cfg_privacy_button, 0, 0, 1, 0, NULL, "Cached covers", SC_GENERAL, 36 },
};''')

edit("row count", "#define UI_PREF_ROWS 33 ", "#define UI_PREF_ROWS 37 ")

edit("row names",
"""[31] = "Bold subtitles", [32] = "Subtitle outline"
};""",
"""[31] = "Bold subtitles", [32] = "Subtitle outline",
    [33] = "Remember recent files", [34] = "Recent files and folders", [35] = "Resume positions", [36] = "Cached covers"
};""")

edit("row hints",
"""[31] = "", [32] = ""
};""",
"""[31] = "", [32] = "",
    [33] = "Off: nothing new is added to the recent lists.",
    [34] = "Empties the recent files and recent folders lists.",
    [35] = "Forgets where every file was left.",
    [36] = "Deletes the artwork saved for the system's media controls."
};""")

edit("card title",
"""    case 26: return "Position, colour and files";
""",
"""    case 26: return "Position, colour and files";
    case 33: return "Privacy";
""")

edit("search words",
"""[31] = "subtitle caption bold weight", [32] = "subtitle caption outline border shadow"
};""",
"""[31] = "subtitle caption bold weight", [32] = "subtitle caption outline border shadow",
    [33] = "privacy recent history remember files folders", [34] = "privacy clear delete recent history files folders places",
    [35] = "privacy clear delete resume positions history", [36] = "privacy clear delete cached covers artwork cache"
};""")

edit("row icons",
"[29] = UI_IC_DROP, [30] = UI_IC_TSIZE, [31] = UI_IC_TSIZE, [32] = UI_IC_SUBS\n",
"""[29] = UI_IC_DROP, [30] = UI_IC_TSIZE, [31] = UI_IC_TSIZE, [32] = UI_IC_SUBS,
    [33] = UI_IC_CLOCK, [34] = UI_IC_TRASH, [35] = UI_IC_TRASH, [36] = UI_IC_TRASH
""")

edit("row choices",
"""    case 22:                                    /* Pause when I leave a tab */""",
"""    case 34:                                    /* v103z9: Remember recent files */
        snprintf(store[0], 20, "Off");
        snprintf(store[1], 20, "On");
        n = 2;
        *sel = cfg_remember_recent ? 1 : 0;
        break;
    case 35:                                    /* v103z9: the Clear buttons */
    case 36:
    case 37:
        snprintf(store[0], 20, "Clear");
        n = 1;
        break;
    case 22:                                    /* Pause when I leave a tab */""")

edit("row actions",
"""    case 25: break;                                     /* v100m: Subtitle text size is a slider now */""",
"""    case 34: cfg_remember_recent = idx != 0; break;    /* v103z9 */
    case 35: ui_privacy_clear(0); break;
    case 36: ui_privacy_clear(1); break;
    case 37: ui_privacy_clear(2); break;
    case 25: break;                                     /* v100m: Subtitle text size is a slider now */""")

edit("clear prototype",
"static void ui_pref_choose(int row, int idx)\n{",
"static void ui_privacy_clear(int what);\nstatic void ui_pref_choose(int row, int idx)\n{")

edit("a button has a track",
"if (!scr && n2 > 1) {               /* v103q: a track behind the choices, the one that is on filled */",
"if (!scr && (n2 > 1 || (i >= 34 && i <= 36))) {   /* v103q: a track behind the choices (v103z9: and behind a Clear button) */")

# the clear function and the cover files, after the resume code (everything it needs is known there)
edit("clear function",
"""/* A stream is closed: remember where it was (or forget it, if it was played to the end or only just started) */""",
"""/* v103z9: the artwork written for the system's media controls */
static void ui_covers_clear(void)
{
    const char *home = getenv("HOME");
    char file[PATH_MAX];
    int i;

    if (!home)
        return;
    for (i = 0; i < 8; i++) {
        snprintf(file, sizeof(file), "%s/.cache/ffplay-custom/cover-%d.%s", home, i / 2, i & 1 ? "png" : "jpg");
        unlink(file);
    }
}

/* v103z9: Preferences > Privacy. 0 = recent files and folders, 1 = resume positions, 2 = cached covers */
static void ui_privacy_clear(int what)
{
    int i;

    if (what == 0) {
        ui_recent_clear();
        ui_pk_rec_load();
        for (i = 0; i < ui_pk_nrec; i++)
            free(ui_pk_rec[i]);
        ui_pk_nrec = 0;
        ui_pk_rec_save();
        ui_apl_say("Recent files and folders cleared");
    } else if (what == 1) {
        ui_res_load();
        for (i = 0; i < ui_res_n; i++)
            av_freep(&ui_res_path_v[i]);
        ui_res_n = 0;
        ui_res_write();
        ui_apl_say("Resume positions cleared");
    } else {
        ui_covers_clear();
        ui_apl_say("Cached covers cleared");
    }
}

/* A stream is closed: remember where it was (or forget it, if it was played to the end or only just started) */""")

# ---------------- quitting closes the system dialog; covers go ----------------
edit("exit prototypes",
"static void do_exit(VideoState *is)\n{\n    ui_th_stop();",
"""static void ui_pick_close(void);                /* v103z9 */
static void ui_covers_clear(void);
static void do_exit(VideoState *is)
{
    ui_pick_close();
    ui_covers_clear();
    ui_th_stop();""")

edit("close function",
"static int ui_pick_thread(void *arg)\n{",
"""static void ui_pick_close(void)                 /* v103z9: the system dialog does not outlive the player */
{
    if (SDL_AtomicGet(&ui_pick_busy) && ui_pick_pid > 0)
        kill((pid_t)ui_pick_pid, SIGKILL);        /* SDL's threads block SIGTERM, and the dialog inherits that */
}

static int ui_pick_thread(void *arg)
{""")

edit("forget the old process number",
"        status = pclose(p);\n        if (status != -1 && ((status >> 8) & 0xff) == 127)\n            fprintf(stderr, \"ffplay-custom: zenity",
"        ui_pick_pid = 0;                        /* v103z9 */\n        status = pclose(p);\n        if (status != -1 && ((status >> 8) & 0xff) == 127)\n            fprintf(stderr, \"ffplay-custom: zenity")

# ---------------- Remove missing files, in the background ----------------
edit("background check",
"""/* v102b: what a row of the Queue options does. x, y = the mouse (the playlist chooser opens there). */""",
"""/* v103z9: Remove missing files. A dead network drive can hold access() for minutes, so a thread does the looking
   at a copy of the names; the main loop then takes out of that tab what was not found. */
typedef struct {
    char **path;                /* the copy; NULL once a file was found to be there */
    int n, slot;
    SDL_atomic_t done;
} UiMiss;
static UiMiss *ui_miss;         /* one check at a time */

static int ui_miss_thread(void *arg)
{
    UiMiss *m = arg;
    int i;

    for (i = 0; i < m->n; i++)
        if (m->path[i] && !ui_file_missing(m->path[i]))
            av_freep(&m->path[i]);
    SDL_AtomicSet(&m->done, 1);
    return 0;
}

static void ui_miss_free(UiMiss *m)
{
    int i;

    for (i = 0; i < m->n; i++)
        av_free(m->path[i]);
    av_free(m->path);
    av_free(m);
}

static void ui_miss_start(void)
{
    UiMiss *m;
    SDL_Thread *t;
    int i;

    if (ui_miss) {
        ui_apl_say("Still checking for missing files");
        return;
    }
    if (q_count <= 0 || !(m = av_mallocz(sizeof(*m)))) {
        ui_apl_say("No missing files");
        return;
    }
    m->path = av_calloc(q_count, sizeof(*m->path));
    if (!m->path) {
        av_free(m);
        return;
    }
    m->n = q_count;
    m->slot = (int)(cur_tab - ui_tabs);
    for (i = 0; i < q_count; i++)
        m->path[i] = av_strdup(q_items[i]);
    ui_miss = m;
    t = SDL_CreateThread(ui_miss_thread, "missing files", m);
    if (!t) {
        ui_miss = NULL;
        ui_miss_free(m);
        ui_apl_say("Could not check for missing files");
        return;
    }
    SDL_DetachThread(t);
    ui_apl_say("Checking for missing files...");
}

static void ui_miss_tick(VideoState *is)
{
    UiMiss *m = ui_miss;
    Tab *keep = cur_tab;
    int i, j, n = 0;

    if (!m || !SDL_AtomicGet(&m->done) || ui_drag)
        return;
    ui_miss = NULL;
    if (ui_tabs[m->slot].used) {
        cur_tab = &ui_tabs[m->slot];            /* the queue code works on the current tab */
        for (i = q_count - 1; i >= 0; i--) {
            if (i == q_pos)
                continue;                       /* never the playing item */
            for (j = 0; j < m->n; j++)
                if (m->path[j] && !strcmp(q_items[i], m->path[j])) {
                    queue_remove(i);
                    n++;
                    break;
                }
        }
        cur_tab = keep;
    }
    if (n) {
        ui_q_hover_kind = UI_Q_NONE;
        ui_q_hover_idx = -1;
    }
    ui_apl_say(n ? "Removed %d missing file%s" : "No missing files", n, n == 1 ? "" : "s");
    if (is)
        is->force_refresh = 1;
    ui_miss_free(m);
}

/* v102b: what a row of the Queue options does. x, y = the mouse (the playlist chooser opens there). */""")

edit("use it",
"""    n = queue_drop(which == 0 ? 0 : which == 1 ? 1 : which == 3 ? 2 : 3);""",
"""    if (which == 3) {                           /* v103z9 */
        ui_miss_start();
        return;
    }
    n = queue_drop(which == 0 ? 0 : which == 1 ? 1 : 3);""")

edit("old message",
"""    else if (which == 3)
        ui_apl_say(n ? "Removed %d missing file%s" : "No missing files", n, n == 1 ? "" : "s");
""", "")

edit("tick while playing",
"""        ui_bg_tick();                           /* v94: the tabs in the background */""",
"""        ui_bg_tick();                           /* v94: the tabs in the background */
        ui_miss_tick(is);                       /* v103z9 */""")

edit("tick while idle",
"""        ui_bg_tick();               /* v94: the tabs in the background */
        ui_mpris_tick(NULL);""",
"""        ui_bg_tick();               /* v94: the tabs in the background */
        ui_miss_tick(NULL);         /* v103z9 */
        ui_mpris_tick(NULL);""")

open(PATH, "w", encoding="utf-8").write(src)
print("%d edits applied to %s" % (count, PATH))
