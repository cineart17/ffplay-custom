#!/usr/bin/env python3
# v108: ReCap foundation: local listening log, Record history, Clear listening history
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
if "ui_rc_tick" in s:
    sys.exit("Already applied")
n = 0
def edit(old, new):
    global s, n
    n += 1
    if s.count(old) != 1:
        sys.exit("edit %d failed (%d matches), nothing written: %r" % (n, s.count(old), old[:60]))
    s = s.replace(old, new)
    print("ok:", n)

LOG = r'''/* ----- v108: ReCap log. One line per counted play in ~/.config/ffplay-custom/recap.tsv, local only ----- */
typedef struct UiRcPlay {
    const VideoState *is;               /* only compared, never read through */
    char path[PATH_MAX + 1];
    char tag[4][256];                   /* title, artist, album artist, album (raw) */
    double secs, dur, clock;
    int64_t last, ended;                /* last tick (us), and wall time of the last counted moment (s) */
    int ready, video;
} UiRcPlay;
static UiRcPlay ui_rc[UI_TAB_MAX];

static void ui_rc_file(char *out, size_t size)
{
    const char *home = getenv("HOME");

    snprintf(out, size, "%s/.config/ffplay-custom/recap.tsv", home ? home : "/tmp");
}

static void ui_rc_field(FILE *f, const char *v)
{
    for (; *v; v++)
        fputc(*v == '\t' || *v == '\n' || *v == '\r' ? ' ' : *v, f);
    fputc('\t', f);
}

static void ui_rc_flush(UiRcPlay *p)    /* write the play if it counts, then forget it */
{
    double need = p->dur > 0.0 ? FFMIN(30.0, p->dur / 2.0) : 30.0;
    char name[PATH_MAX + 64];
    FILE *f;
    int i;

    if (p->is && cfg_rc_rec && p->secs >= need) {
        ui_rc_file(name, sizeof(name));
        if ((f = fopen(name, "a"))) {
            fprintf(f, "%"PRId64"\t", p->ended);
            ui_rc_field(f, p->path);
            for (i = 0; i < 4; i++)
                ui_rc_field(f, p->tag[i]);
            fprintf(f, "%.0f\t%.0f\t%s\t\n", p->secs, p->dur, p->video ? "video" : "audio");
            fclose(f);
        }
    }
    memset(p, 0, sizeof(*p));
}

static void ui_rc_flush_all(void)
{
    int i;

    for (i = 0; i < UI_TAB_MAX; i++)
        ui_rc_flush(&ui_rc[i]);
}

static void ui_rc_clear(void)
{
    char name[PATH_MAX + 64];

    memset(ui_rc, 0, sizeof(ui_rc));    /* what is playing now starts counting again from here */
    ui_rc_file(name, sizeof(name));
    remove(name);
}

static void ui_rc_tick(void)            /* every tab, front and background */
{
    static const char *const key[4] = { "title", "artist", "album_artist", "album" };
    int64_t now = av_gettime_relative();
    int i, k;

    for (i = 0; i < UI_TAB_MAX; i++) {
        VideoState *is = ui_tabs[i].is;
        UiRcPlay *p = &ui_rc[i];
        char full[PATH_MAX + 1];
        const char *path;
        double pos, dt;

        if (!cfg_rc_rec) {
            memset(p, 0, sizeof(*p));
            continue;
        }
        if (!is || !is->filename || !strcmp(is->filename, "-") || !strncmp(is->filename, "pipe:", 5)) {
            ui_rc_flush(p);
            continue;
        }
        path = !strstr(is->filename, "://") && realpath(is->filename, full) ? full : is->filename;
        if (p->is != is || strcmp(p->path, path)) {
            ui_rc_flush(p);
            if (ui_path_hidden(is->filename))
                continue;
            p->is = is;
            p->last = now;
            p->clock = NAN;
            snprintf(p->path, sizeof(p->path), "%s", path);
        }
        dt = FFMIN((now - p->last) / 1000000.0, 1.0);
        p->last = now;
        if (!is->ic || (!is->audio_st && !is->video_st))
            continue;                   /* still opening */
        if (!p->ready) {
            p->ready = 1;
            p->video = ui_st_real_video(is);
            p->dur = is->ic->duration > 0 ? is->ic->duration / (double)AV_TIME_BASE : 0.0;
            for (k = 0; k < 4; k++) {
                AVDictionaryEntry *e = av_dict_get(is->ic->metadata, key[k], NULL, 0);
                if (!e && is->audio_st)
                    e = av_dict_get(is->audio_st->metadata, key[k], NULL, 0);
                if (e)
                    snprintf(p->tag[k], sizeof(p->tag[k]), "%s", e->value);
            }
        }
        pos = get_master_clock(is);
        if (isnan(pos))
            continue;
        if (p->dur > 6.0 && p->clock > p->dur - 3.0 && pos < 3.0) {     /* repeated: a new play */
            UiRcPlay again = *p;
            ui_rc_flush(p);
            *p = again;
            p->secs = 0.0;
        }
        if (!is->paused && !is->muted && pos != p->clock && !isnan(p->clock)) {
            p->secs += dt;
            p->ended = av_gettime() / 1000000;
        }
        p->clock = pos;
    }
}

'''
A = "static void refresh_loop_wait_event(VideoState *is, SDL_Event *event) {\n"
edit(A, LOG + A)
edit("        ui_bg_tick();                           /* v94: the tabs in the background */\n",
     "        ui_bg_tick();                           /* v94: the tabs in the background */\n        UI_TIMED(ui_rc_tick());                 /* v108 */\n")
edit("static void ui_bg_tick(void);                   /* v94",
     "static void ui_rc_flush_all(void);              /* v108 */\nstatic void ui_rc_clear(void);\nstatic void ui_bg_tick(void);                   /* v94")
edit("static void do_exit(VideoState *is)\n{\n", "static void do_exit(VideoState *is)\n{\n    ui_rc_flush_all();                  /* v108: what is playing counts too */\n")
edit("static int     cfg_remember_recent = 1;     /* v103z9 */\n",
     "static int     cfg_remember_recent = 1;     /* v103z9 */\nstatic int     cfg_rc_rec = 1;              /* v108: Record listening history */\n")
A = '"Cached covers", SC_GENERAL, 36 },\n'
edit(A, A + '''    { "recap_record", ST_BOOL, &cfg_rc_rec, 1, 0, 1, 0,
      "v108: 1 = plays are logged on this computer for ReCap, 0 = nothing is logged",
      "Record listening history", SC_GENERAL, 37 },
    { "clear_recap", ST_BOOL, &cfg_privacy_button, 0, 0, 1, 0, NULL, "Listening history", SC_GENERAL, 38 },
''')
edit("#define UI_PREF_ROWS 37 ", "#define UI_PREF_ROWS 39 ")
edit('[36] = "Cached covers"\n};', '[36] = "Cached covers", [37] = "Record listening history", [38] = "Listening history"\n};')
edit('[36] = "Deletes the artwork saved for the system\'s media controls."\n};',
     '[36] = "Deletes the artwork saved for the system\'s media controls.",\n    [37] = "Logs plays for ReCap. Kept on this computer only.",\n    [38] = "Erases the listening history that ReCap uses."\n};')
edit("static const char *ui_pg_head(int row)\n{\n", 'static const char *ui_pg_head(int row)\n{\n    if (row == 37)\n        return "ReCap";\n')
edit("    case 35:                                    /* v103z9: the Clear buttons */\n",
     '''    case 38:                                    /* v108: Record listening history */
        snprintf(store[0], 20, "Off");
        snprintf(store[1], 20, "On");
        n = 2;
        *sel = cfg_rc_rec ? 1 : 0;
        break;
    case 39:
    case 35:                                    /* v103z9: the Clear buttons */
''')
edit("    case 37: ui_privacy_clear(2); break;\n",
     "    case 37: ui_privacy_clear(2); break;\n    case 38: cfg_rc_rec = idx != 0; break;          /* v108 */\n    case 39: ui_privacy_clear(3); break;\n")
edit('ui_apl_say("Resume positions cleared");\n    } else {',
     'ui_apl_say("Resume positions cleared");\n    } else if (what == 3) {\n        ui_rc_clear();\n        ui_apl_say("Listening history cleared");\n    } else {')
edit("[36] = UI_IC_TRASH\n};", "[36] = UI_IC_TRASH,\n    [37] = UI_IC_CLOCK, [38] = UI_IC_TRASH\n};")
edit('    "interface layout tabs classic strip browser title bar",',
     '    "interface layout tabs classic strip browser title bar",\n    [37] = "recap record listening history privacy log",\n    [38] = "recap clear listening history privacy erase",')

edit("static void ui_rc_flush_all(void);              /* v108 */\n", "static void ui_rc_flush_all(void);              /* v108 */\nstatic void ui_rc_end(int slot);\n")
edit("static void ui_rc_clear(void)\n{", "static void ui_rc_end(int slot)          /* the item in this tab is over */\n{\n    ui_rc_flush(&ui_rc[slot]);\n}\n\nstatic void ui_rc_clear(void)\n{")
edit("            cur_tab->is = NULL;\n            if (ui_failed_is == me) {", "            cur_tab->is = NULL;\n            ui_rc_end((int)(cur_tab - ui_tabs));    /* v108 */\n            if (ui_failed_is == me) {")

open(P, "w", encoding="utf-8").write(s)
print("Done:", n, "edits")
