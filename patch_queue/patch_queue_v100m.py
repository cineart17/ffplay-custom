#!/usr/bin/env python3
"""ffplay-custom v100m, on top of v100l.

1. Lyrics timing and subtitle delay are remembered per file (~/.config/ffplay-custom/timing.conf, like resume.conf).
2. Subtitle size is a smooth fill-in slider (no knob) in the Playback panel and in Preferences > Subtitles.

Run from ~/build/ffmpeg-6.1.1 :  python3 ~/build/patch_queue_v100m.py
(or give the path of ffplay.c as the first argument)
Every edit says "ok", "already there" or "MISSING". Nothing is written unless every edit is ok or already there.
"""
import os
import sys

path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.getcwd(), "fftools", "ffplay.c")
with open(path, encoding="utf-8") as fh:
    src = fh.read()

failed = 0
done = 0
there = 0


def edit(name, old, new, count=1):
    global src, failed, done, there
    if new in src and new != old:
        print("already there  " + name)
        there += 1
        return
    n = src.count(old)
    if n != count:
        print("MISSING        %s (found %d, expected %d)" % (name, n, count))
        failed += 1
        return
    src = src.replace(old, new)
    print("ok             " + name)
    done += 1


# ---------------------------------------------------------------------------------------------------------------------
# 1. variables and settings
# ---------------------------------------------------------------------------------------------------------------------

edit("var: cfg_sub_size becomes the old setting, cfg_sub_pct is the slider",
     r'''static int     cfg_sub_size = 1;            /* v100d: size of text subtitles: 0 = small, 1 = medium, 2 = large, 3 = extra large */''',
     r'''static int     cfg_sub_size = -1;           /* v100m: the old four steps (0 to 3): only read once from an old settings file, to fill cfg_sub_pct */
static int     cfg_sub_pct = 100;           /* v100m: size of text subtitles: 50 to 200, a percent of the medium size (100). A slider */''')

edit("var: ui_ly_path moved up (the panel code needs it)",
     r'''static double ui_ly_delay;                      /* seconds: + shows the lines later */''',
     r'''static double ui_ly_delay;                      /* seconds: + shows the lines later */
static char ui_ly_path[4096];                   /* v100m: the song the lyrics were read for (it was further down) */''')

edit("var: ui_ly_path no longer declared down here",
     r'''static char ui_ly_path[4096];
static SDL_Rect ui_ly_area;''',
     r'''static SDL_Rect ui_ly_area;                     /* v100m: (ui_ly_path is up with ui_ly_delay) */''')

edit("settings table: sub_scale (slider) and the old sub_size",
     r'''    { "sub_size", ST_INT, &cfg_sub_size, 1, 0, 3, 0,
      "v100d: size of text subtitles: 0 = small, 1 = medium, 2 = large, 3 = extra large (a share of the picture height)",
      "Subtitle text size", SC_SUBS, 24 },''',
     r'''    { "sub_scale", ST_INT, &cfg_sub_pct, 100, 50, 200, 0,
      "v100m: size of text subtitles, a percent of the medium size (50 to 200). The Subtitle size slider",
      "Subtitle text size", SC_SUBS, 24 },
    { "sub_size", ST_INT, &cfg_sub_size, -1, -1, 3, 0, NULL },      /* v100m: old setting: read once to fill sub_scale, not written any more */''')

edit("settings: an old sub_size becomes a percent",
     r'''static void ui_queue_end_fix(void)
{
    if (cfg_queue_end < 0 || cfg_queue_end > 2)
        cfg_queue_end = cfg_quit_when_done ? 2 : cfg_tab_close_end ? 1 : 0;
}''',
     r'''static void ui_queue_end_fix(void)
{
    if (cfg_queue_end < 0 || cfg_queue_end > 2)
        cfg_queue_end = cfg_quit_when_done ? 2 : cfg_tab_close_end ? 1 : 0;
}

/* v100m: Subtitle size was four steps (sub_size 0 to 3), it is a slider now (sub_scale, a percent). A step of an old file becomes
   the percent that step was (Small, Medium, Large and Extra large were 0.036, 0.046, 0.060 and 0.080 of the picture height). */
static void ui_sub_size_fix(void)
{
    static const int pct[4] = { 78, 100, 130, 174 };

    if (cfg_sub_size >= 0 && cfg_sub_size <= 3)
        cfg_sub_pct = pct[cfg_sub_size];
    cfg_sub_size = -1;
    cfg_sub_pct = av_clip(cfg_sub_pct, 50, 200);
}''')

edit("settings_load calls the fix",
     r'''    ui_queue_end_fix();                         /* v97 */''',
     r'''    ui_queue_end_fix();                         /* v97 */
    ui_sub_size_fix();                          /* v100m */''')

# ---------------------------------------------------------------------------------------------------------------------
# 2. timing.conf: lyrics timing and subtitle delay kept per file
# ---------------------------------------------------------------------------------------------------------------------

edit("timing.conf module",
     r'''/* ----- v100d: subtitles that are text. One list of cues (start, end, words) per video, filled from a .srt, .vtt, .ass or .ssa file that''',
     r'''/* ----- v100m: the timing of a song's lyrics and the delay of a video's subtitles are kept per file -----
   ~/.config/ffplay-custom/timing.conf, one line each: S (subtitles) or L (lyrics), a tab, the milliseconds (+ shows the words later),
   a tab, the path. Like resume.conf: the 200 set last are kept, and a file that is set back to 0 is forgotten. */
#define UI_TM_MAX 200
enum { UI_TM_SUB, UI_TM_LYR };

static char *ui_tm_path_v[UI_TM_MAX];
static int ui_tm_kind_v[UI_TM_MAX], ui_tm_ms_v[UI_TM_MAX];
static int ui_tm_n, ui_tm_loaded;

static void ui_tm_file(char *out, size_t size)
{
    const char *home = getenv("HOME");

    snprintf(out, size, "%s/.config/ffplay-custom/timing.conf", home ? home : "/tmp");
}

static void ui_tm_load(void)                    /* once, the first time it is needed */
{
    char file[1024], line[PATH_MAX + 64], *tab, *tab2;
    FILE *f;

    if (ui_tm_loaded)
        return;
    ui_tm_loaded = 1;
    ui_tm_file(file, sizeof(file));
    f = fopen(file, "r");
    if (!f)
        return;
    while (ui_tm_n < UI_TM_MAX && fgets(line, sizeof(line), f)) {
        line[strcspn(line, "\r\n")] = 0;
        tab = strchr(line, '\t');
        tab2 = tab ? strchr(tab + 1, '\t') : NULL;
        if ((line[0] != 'S' && line[0] != 'L') || !tab2 || !atoi(tab + 1))
            continue;
        ui_tm_path_v[ui_tm_n] = av_strdup(tab2 + 1);
        if (!ui_tm_path_v[ui_tm_n])
            break;
        ui_tm_kind_v[ui_tm_n] = line[0] == 'L' ? UI_TM_LYR : UI_TM_SUB;
        ui_tm_ms_v[ui_tm_n] = atoi(tab + 1);
        ui_tm_n++;
    }
    fclose(f);
}

static void ui_tm_write(void)                   /* the whole list (it is small) */
{
    char file[1024];
    FILE *f;
    int i;

    ui_tm_file(file, sizeof(file));
    f = fopen(file, "w");
    if (!f)
        return;
    for (i = 0; i < ui_tm_n; i++)
        fprintf(f, "%c\t%d\t%s\n", ui_tm_kind_v[i] == UI_TM_LYR ? 'L' : 'S', ui_tm_ms_v[i], ui_tm_path_v[i]);
    fclose(f);
}

static int ui_tm_find(int kind, const char *path)
{
    int i;

    for (i = 0; i < ui_tm_n; i++)
        if (ui_tm_kind_v[i] == kind && !strcmp(ui_tm_path_v[i], path))
            return i;
    return -1;
}

/* The seconds this file was given before (0 if none) */
static double ui_tm_get(int kind, const char *path)
{
    int i;

    if (!path || !*path)
        return 0.0;
    ui_tm_load();
    i = ui_tm_find(kind, path);
    return i >= 0 ? ui_tm_ms_v[i] / 1000.0 : 0.0;
}

/* Keep sec for this file (it goes to the top of the list). 0 = forget the file. */
static void ui_tm_set(int kind, const char *path, double sec)
{
    int i, ms = (int)floor(sec * 1000.0 + 0.5);
    char *copy;

    if (!path || !*path)
        return;
    ui_tm_load();
    i = ui_tm_find(kind, path);
    if (i >= 0) {
        if (ui_tm_ms_v[i] == ms)
            return;                             /* nothing changed: nothing to write */
        av_free(ui_tm_path_v[i]);               /* take it out: it goes back on top below */
        memmove(&ui_tm_path_v[i], &ui_tm_path_v[i + 1], (ui_tm_n - i - 1) * sizeof(ui_tm_path_v[0]));
        memmove(&ui_tm_kind_v[i], &ui_tm_kind_v[i + 1], (ui_tm_n - i - 1) * sizeof(ui_tm_kind_v[0]));
        memmove(&ui_tm_ms_v[i], &ui_tm_ms_v[i + 1], (ui_tm_n - i - 1) * sizeof(ui_tm_ms_v[0]));
        ui_tm_n--;
    } else if (!ms) {
        return;                                 /* it was not there and there is nothing to keep */
    }
    if (ms && (copy = av_strdup(path))) {
        if (ui_tm_n >= UI_TM_MAX) {             /* the list is full: the one set longest ago goes */
            av_free(ui_tm_path_v[UI_TM_MAX - 1]);
            ui_tm_n--;
        }
        memmove(&ui_tm_path_v[1], &ui_tm_path_v[0], ui_tm_n * sizeof(ui_tm_path_v[0]));
        memmove(&ui_tm_kind_v[1], &ui_tm_kind_v[0], ui_tm_n * sizeof(ui_tm_kind_v[0]));
        memmove(&ui_tm_ms_v[1], &ui_tm_ms_v[0], ui_tm_n * sizeof(ui_tm_ms_v[0]));
        ui_tm_path_v[0] = copy;
        ui_tm_kind_v[0] = kind;
        ui_tm_ms_v[0] = ms;
        ui_tm_n++;
    }
    ui_tm_write();
}

/* ----- v100d: subtitles that are text. One list of cues (start, end, words) per video, filled from a .srt, .vtt, .ass or .ssa file that''')

edit("subtitles: a video starts with the delay it was given",
     r'''        is->st = av_mallocz(sizeof(UiSt));
        if (is->st)
            is->st->sel = -1;''',
     r'''        is->st = av_mallocz(sizeof(UiSt));
        if (is->st) {
            is->st->sel = -1;
            if (is->filename)
                is->st->delay = ui_tm_get(UI_TM_SUB, is->filename);        /* v100m: the delay this video was given before */
        }''')

edit("panel: a delay or timing change is kept for the file",
     r'''    if (type == UI_PB_LYDLY)
        ui_ly_delay = v;
    else if (cur_tab->is && (s = ui_st_get(cur_tab->is)))
        s->delay = v;''',
     r'''    if (type == UI_PB_LYDLY) {
        ui_ly_delay = v;
        if (ui_ly_path[0])
            ui_tm_set(UI_TM_LYR, ui_ly_path, v);                    /* v100m: this song keeps its timing */
    } else if (cur_tab->is && (s = ui_st_get(cur_tab->is))) {
        s->delay = v;
        if (cur_tab->is->filename)
            ui_tm_set(UI_TM_SUB, cur_tab->is->filename, v);         /* v100m: this video keeps its delay */
    }''')

edit("lyrics: a song starts with the timing it was given",
     r'''    ui_ly_delay = 0;                            /* v100d */''',
     r'''    ui_ly_delay = ui_tm_get(UI_TM_LYR, path);   /* v100m: the timing this song was given before (0 if none) */''')

# ---------------------------------------------------------------------------------------------------------------------
# 3. the subtitle painter follows the percent
# ---------------------------------------------------------------------------------------------------------------------

edit("painter: medium size share",
     r'''    static const double pct[4] = { 0.036, 0.046, 0.060, 0.080 };    /* S, M, L, XL: a share of the picture height */''',
     r'''    const double medium = 0.046;                /* v100m: the medium size, a share of the picture height. The slider scales it (50 to 200 percent) */''')

edit("painter: size from the slider",
     r'''    int px = av_clip((int)(pic->h * pct[av_clip(cfg_sub_size, 0, 3)]) & ~1, 14, 96);''',
     r'''    int px = av_clip((int)(pic->h * medium * av_clip(cfg_sub_pct, 50, 200) / 100.0), 14, 96);''')

# ---------------------------------------------------------------------------------------------------------------------
# 4. Preferences > Subtitles: the size row is a slider (row 24)
# ---------------------------------------------------------------------------------------------------------------------

edit("prefs: row 24 is a slider",
     r'''    return row == 0 || row == 1 || row == 7 || row == 8 || row == 9 || row == 10;''',
     r'''    return row == 0 || row == 1 || row == 7 || row == 8 || row == 9 || row == 10 || row == 24;     /* v100m: 24 = Subtitle text size */''')

edit("prefs slider: lowest value",
     r'''    return r == 1 ? 0.5 : r == 0 ? 1.0 : 0.0;''',
     r'''    return r == 1 ? 0.5 : r == 0 ? 1.0 : r == 24 ? 50.0 : 0.0;''')

edit("prefs slider: highest value",
     r'''    return r == 0 ? 16.0 : r == 1 ? 30.0 : r == 7 ? 10.0 : r == 8 ? 120.0 : 100.0;''',
     r'''    return r == 0 ? 16.0 : r == 1 ? 30.0 : r == 7 ? 10.0 : r == 8 ? 120.0 : r == 24 ? 200.0 : 100.0;''')

edit("prefs slider: get",
     r'''    case 9: return cfg_tint;
    default: return cfg_round;''',
     r'''    case 9: return cfg_tint;
    case 24: return cfg_sub_pct;                /* v100m */
    default: return cfg_round;''')

edit("prefs slider: put",
     r'''    case 9: cfg_tint = (int)(v + 0.5); break;
    default: cfg_round = (int)(v + 0.5); break;''',
     r'''    case 9: cfg_tint = (int)(v + 0.5); break;
    case 24: cfg_sub_pct = (int)(v + 0.5); break;       /* v100m */
    default: cfg_round = (int)(v + 0.5); break;''')

edit("prefs slider: text",
     r'''    case 9: snprintf(out, size, "%d%%", cfg_tint); break;
    default:''',
     r'''    case 9: snprintf(out, size, "%d%%", cfg_tint); break;
    case 24: snprintf(out, size, "%d%%", cfg_sub_pct); break;       /* v100m */
    default:''')

edit("prefs: the four size choices are gone",
     r'''    case 25: cfg_sub_size = idx; break;                 /* v100g */''',
     r'''    case 25: break;                                     /* v100m: Subtitle text size is a slider now */''')

# ---------------------------------------------------------------------------------------------------------------------
# 5. Playback panel: the size row is a slider like speed, crossfade and the sleep timer (slider number 3)
# ---------------------------------------------------------------------------------------------------------------------

edit("panel: one more slider name nudge",
     r'''static double ui_qs_nud[3];             /* 0 to 1: how far the name of each row has moved for the mouse on it (v93: row 2 = speed) */''',
     r'''static double ui_qs_nud[4];             /* 0 to 1: how far the name of each row has moved for the mouse on it (v93: row 2 = speed, v100m: row 3 = subtitle size) */''')

edit("panel slider: drag",
     r'''    if (row == 2)
        ui_speed_set(UI_SPEED_MIN + t * (UI_SPEED_MAX - UI_SPEED_MIN));     /* v93 */
    else if (row == 0)''',
     r'''    if (row == 2)
        ui_speed_set(UI_SPEED_MIN + t * (UI_SPEED_MAX - UI_SPEED_MIN));     /* v93 */
    else if (row == 3)
        cfg_sub_pct = av_clip((int)(50.0 + t * 150.0 + 0.5), 50, 200);      /* v100m: Subtitle size */
    else if (row == 0)''')

edit("panel slider: wheel and keys",
     r'''    if (row == 2) {                             /* v93: speed, a step of 0.05 (it is not a saved setting) */
        ui_speed_set(ui_tab_speed() + dir * 0.05);
        return;
    }''',
     r'''    if (row == 2) {                             /* v93: speed, a step of 0.05 (it is not a saved setting) */
        ui_speed_set(ui_tab_speed() + dir * 0.05);
        return;
    }
    if (row == 3) {                             /* v100m: subtitle size, a step of 5 percent */
        cfg_sub_pct = av_clip(cfg_sub_pct + dir * 5, 50, 200);
        settings_save();
        return;
    }''')

edit("panel slider: icon and name",
     r'''    ui_icon(row == 2 ? UI_IC_SPEED : row ? UI_IC_MOON : UI_IC_FADE, p->x + 20 + nudge, rcy, 18, 240, 240, 240, hot ? 255 : 190);
    ui_label(p->x + 20 + UI_Q_ICW + nudge, rcy, row == 2 ? "Playback speed" : row ? "Sleep timer" : "Crossfade", 18, 240, 240, 240, hot ? 255 : 210);''',
     r'''    ui_icon(row == 3 ? UI_IC_TSIZE : row == 2 ? UI_IC_SPEED : row ? UI_IC_MOON : UI_IC_FADE, p->x + 20 + nudge, rcy, 18, 240, 240, 240, hot ? 255 : 190);
    ui_label(p->x + 20 + UI_Q_ICW + nudge, rcy, row == 3 ? "Subtitle size" : row == 2 ? "Playback speed" : row ? "Sleep timer" : "Crossfade", 18, 240, 240, 240, hot ? 255 : 210);''')

edit("panel slider: fill",
     r'''    if (row == 2)
        t = (ui_tab_speed() - UI_SPEED_MIN) / (UI_SPEED_MAX - UI_SPEED_MIN);
    else
        t = row ? ui_qs_stop_cur() / (double)(UI_QS_N - 1) : cfg_crossfade / 10.0;''',
     r'''    if (row == 2)
        t = (ui_tab_speed() - UI_SPEED_MIN) / (UI_SPEED_MAX - UI_SPEED_MIN);
    else if (row == 3)
        t = (av_clip(cfg_sub_pct, 50, 200) - 50) / 150.0;       /* v100m */
    else
        t = row ? ui_qs_stop_cur() / (double)(UI_QS_N - 1) : cfg_crossfade / 10.0;''')

edit("panel slider: value text",
     r'''    if (row == 2) {
        snprintf(text, sizeof(text), "%gx", ui_tab_speed());
    } else if (row == 0) {''',
     r'''    if (row == 2) {
        snprintf(text, sizeof(text), "%gx", ui_tab_speed());
    } else if (row == 3) {
        snprintf(text, sizeof(text), "%d%%", cfg_sub_pct);      /* v100m */
    } else if (row == 0) {''')

edit("panel rows: the size row is slider 3",
     r'''ui_pb_add(r, &n, UI_PB_STSIZE, 0, UI_PB_ROW);''',
     r'''ui_pb_add(r, &n, UI_PB_STSIZE, 3, UI_PB_ROW);''',
     count=2)

edit("panel draw: the size row is a slider",
     r'''        case UI_PB_STSIZE:                      /* v100d */
        case UI_PB_STDLY:
        case UI_PB_LYON:
        case UI_PB_LYDLY:
            ui_pb_extra(&r, rows[i].type, hot);
            break;''',
     r'''        case UI_PB_STSIZE:                      /* v100m: a slider, like the speed */
            ui_pb_slider(&p, &r, rows[i].idx, hot, dt);
            break;
        case UI_PB_STDLY:                       /* v100d */
        case UI_PB_LYON:
        case UI_PB_LYDLY:
            ui_pb_extra(&r, rows[i].type, hot);
            break;''')

edit("panel click: the size row takes the mouse like the other sliders",
     r'''        case UI_PB_SPEED:
        case UI_PB_XF:
        case UI_PB_SLEEP:
            if (ui_qs_hit(p, x)) {              /* v48: the slider takes the mouse until the button is let go */
                ui_qs_drag = rows[i].idx;
                SDL_CaptureMouse(SDL_TRUE);
                ui_qs_drag_to(p, ui_qs_drag, x);
            } else if (rows[i].type == UI_PB_SPEED) {
                ui_speed_set(1.0);              /* v93: a click on the name: back to normal speed */
            }
            break;''',
     r'''        case UI_PB_SPEED:
        case UI_PB_XF:
        case UI_PB_SLEEP:
        case UI_PB_STSIZE:                      /* v100m */
            if (ui_qs_hit(p, x)) {              /* v48: the slider takes the mouse until the button is let go */
                ui_qs_drag = rows[i].idx;
                SDL_CaptureMouse(SDL_TRUE);
                ui_qs_drag_to(p, ui_qs_drag, x);
            } else if (rows[i].type == UI_PB_SPEED) {
                ui_speed_set(1.0);              /* v93: a click on the name: back to normal speed */
            } else if (rows[i].type == UI_PB_STSIZE) {
                cfg_sub_pct = 100;              /* v100m: a click on the name: back to the medium size */
                settings_save();
            }
            break;''')

edit("panel click: the size row is no longer a button",
     r'''        case UI_PB_STSIZE:                      /* v100d */
        case UI_PB_STDLY:
        case UI_PB_LYON:
        case UI_PB_LYDLY:
            ui_pb_extra_click(&r, rows[i].type, x, y);
            break;''',
     r'''        case UI_PB_STDLY:                       /* v100d */
        case UI_PB_LYON:
        case UI_PB_LYDLY:
            ui_pb_extra_click(&r, rows[i].type, x, y);
            break;''')

edit("panel wheel: the size row takes the wheel",
     r'''        if (rows[i].type == UI_PB_XF || rows[i].type == UI_PB_SLEEP || rows[i].type == UI_PB_SPEED)''',
     r'''        if (rows[i].type == UI_PB_XF || rows[i].type == UI_PB_SLEEP || rows[i].type == UI_PB_SPEED || rows[i].type == UI_PB_STSIZE)''')

# ---------------------------------------------------------------------------------------------------------------------

if failed:
    print("\n%d edit(s) MISSING: nothing was written. Upload the current source and the script output." % failed)
    sys.exit(1)
if done:
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(src)
print("\nv100m: %d edit(s) applied, %d already there." % (done, there))
