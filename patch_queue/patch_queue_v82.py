#!/usr/bin/env python3
"""patch_queue_v82.py -- ffplay-custom v82, on top of v81.

  1. Settings table: every setting is one line in a table; loading, saving and resetting read it.
  2. Split colours: accent (bar_color), seek bar fill, volume bar fill and glass tint each have their own colour.
     A new colour follows the accent until you set it, so nothing changes by itself.
  3. New colour presets (pink and brighter ones) in place of Blue, Green and Red.

Usage:  python3 patch_queue_v82.py [path/to/ffplay.c]
        (default: ~/build/ffmpeg-6.1.1/fftools/ffplay.c)
Every edit must match exactly once, or nothing is written.
"""
import os
import sys

path = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/build/ffmpeg-6.1.1/fftools/ffplay.c")
src = open(path, encoding="utf-8").read()
edits = []          # (name, old, new)


def edit(name, old, new):
    edits.append((name, old, new))


# --------------------------------------------------------------------------------------------
# 1. The colour variables and the helper that reads them
# --------------------------------------------------------------------------------------------
edit("colour variables",
     r'''static int     cfg_bar_r = 84, cfg_bar_g = 120, cfg_bar_b = 168;   /* bar color */''',
     r'''#define UI_ACCENT_DEF 0xE8488C          /* v82: the accent a new settings file starts with (Hot Pink); a saved bar_color is kept */
static int     cfg_bar_r = 0xE8, cfg_bar_g = 0x48, cfg_bar_b = 0x8C;   /* the accent color (the bar_color line) */
/* v82: the other colours. -1 = follows the accent, otherwise 0xRRGGBB */
static int     cfg_seekc = -1;              /* the filled part of the seek bar */
static int     cfg_volc = -1;               /* the filled part of the volume bar */
static int     cfg_glassc = -1;             /* the tint under the glass of menus and panels (how strong it is: cfg_tint) */

/* v82: the red, green and blue of one of those colours (the accent if it has none of its own) */
static void ui_col_pick(int packed, int *r, int *g, int *b)
{
    if (packed < 0) {
        *r = cfg_bar_r;
        *g = cfg_bar_g;
        *b = cfg_bar_b;
    } else {
        *r = (packed >> 16) & 255;
        *g = (packed >> 8) & 255;
        *b = packed & 255;
    }
}''')

# --------------------------------------------------------------------------------------------
# 2. The settings table (replaces the default text, settings_load and settings_save)
# --------------------------------------------------------------------------------------------
NEW_SETTINGS = r'''/* ---- v82: the settings table. One line for each setting: its name in the file, its type, the variable, the default,
   the range, how big the text is (for a text setting) and a note that is written above it in the file. Loading,
   saving and putting back the default all read this table, so a new setting is one new line here.
   A setting without a note is only read (an old setting that is not used any more). ---- */
enum { ST_INT, ST_BOOL, ST_SECS, ST_ACCENT, ST_RGB, ST_STR };

typedef struct {
    const char *key;        /* the name in settings.conf */
    int type;               /* ST_INT a number, ST_BOOL 0 or 1, ST_SECS seconds (kept in microseconds), ST_ACCENT the three cfg_bar
                               numbers, ST_RGB a color that may follow the accent, ST_STR text */
    void *ptr;              /* the variable (ST_ACCENT: not used) */
    int def, lo, hi;        /* the default and the range. ST_SECS: milliseconds. ST_ACCENT and ST_RGB: def is 0xRRGGBB, -1 = follows the accent */
    int size;               /* ST_STR: the size of the buffer */
    const char *note;       /* written above the setting in the file */
} Setting;

static const Setting settings_table[] = {
    { "volume_step", ST_INT, &cfg_vol_step, 2, 1, 32, 0,
      "Volume change for each Up/Down press (the scale is 0 to 128)" },
    { "hide_seconds", ST_SECS, &cfg_hide_delay, 4000, 500, 3600000, 0,
      "Seconds without mouse movement before the bars and cursor hide" },
    { "fullscreen", ST_BOOL, &cfg_fullscreen, 1, 0, 1, 0,
      "1 = open in the conventional full screen (the window that fills the screen under the panel; a double tap goes to complete full screen), 0 = open in a normal window" },
    { "exact_seek", ST_BOOL, &cfg_exact_seek, 1, 0, 1, 0,
      "1 = in a file with close key frames the Left/Right keys step 1 second and land exactly on their time, 0 = ffplay's own seek (to a key frame) always" },
    { "picker", ST_BOOL, &cfg_picker, 1, 0, 1, 0,
      "1 = Open File, Open Folder and Add to Queue use the player's own picker, 0 = the system's dialog (needs zenity)" },
    { "picker_grid", ST_BOOL, &cfg_pk_grid, 0, 0, 1, 0,
      "The file picker: 1 = grid view, 0 = list" },
    { "picker_sort", ST_INT, &cfg_pk_sort, 0, 0, 2, 0,
      "The file picker is sorted by 0 = name, 1 = modified, 2 = size" },
    { "picker_desc", ST_BOOL, &cfg_pk_desc, 0, 0, 1, 0,
      "The file picker: 1 = the other way round" },
    { "picker_thumbs", ST_BOOL, &cfg_pk_thumbs, 1, 0, 1, 0,
      "1 = the grid view shows pictures from the videos, the covers of songs and a picture from inside each folder, 0 = icons only (Ctrl+T in the picker)" },
    { "tiles_view", ST_BOOL, &cfg_tv_list, 0, 0, 1, 0,
      "The small tiles (tiled queue view): 0 = Grid view, 1 = List view (smaller tiles, scrolling up and down)" },
    { "tiles_size", ST_INT, &cfg_tv_size, 2, 2, 4, 0,
      "The size of the tiles in the List view: 2 = large, 3 = larger, 4 = largest" },
    { "crisp_text", ST_BOOL, &cfg_crisp, 1, 0, 1, 0, NULL },
    { "glass_tint", ST_INT, &cfg_tint, 50, 0, 100, 0,
      "How strong the smoked veil under the glass is (0 to 100)" },
    { "roundness", ST_INT, &cfg_round, 100, 0, 100, 0,
      "How round the corners are (0 = square, 100 = as before)" },
    { "bar_color", ST_ACCENT, NULL, UI_ACCENT_DEF, 0, 0, 0,
      "The accent color (dots, glows and everything that has no color of its own): red green blue (0 to 255 each)" },
    { "seek_color", ST_RGB, &cfg_seekc, -1, 0, 0, 0,
      "Color of the filled part of the seek bar: red green blue (0 to 255 each), or follow = the accent color" },
    { "volume_color", ST_RGB, &cfg_volc, -1, 0, 0, 0,
      "Color of the filled part of the volume bar: red green blue (0 to 255 each), or follow = the accent color" },
    { "glass_color", ST_RGB, &cfg_glassc, -1, 0, 0, 0,
      "Color of the tint under the glass of menus and panels: red green blue (0 to 255 each), or follow = the accent color" },
    { "remember_volume", ST_BOOL, &cfg_remember_volume, 1, 0, 1, 0,
      "1 = remember the volume between runs, 0 = always start at full volume" },
    { "quit_when_done", ST_BOOL, &cfg_quit_when_done, 0, 0, 1, 0,
      "1 = quit when the queue ends, 0 = show the idle screen" },
    { "scroll_action", ST_INT, &cfg_wheel, 2, 0, 2, 0,
      "Scroll action (mouse wheel and two finger swipes up and down): 0 = seek by the seek step, 1 = volume, 2 = navigation (a swipe up opens the tiled view)" },
    { "crossfade", ST_INT, &cfg_crossfade, 0, 0, 10, 0,
      "Seconds the end of one item and the start of the next overlap (0 = off, 10 at most)" },
    { "music_folder", ST_STR, cfg_music_dir, 0, 0, 0, sizeof(cfg_music_dir),
      "Folder the search of the tiled queue view looks in for music (empty = the system's Music folder)" },
    { "video_folder", ST_STR, cfg_video_dir, 0, 0, 0, sizeof(cfg_video_dir),
      "Folder the search of the tiled queue view looks in for videos (empty = the system's Videos folder)" },
    { "font", ST_STR, cfg_font, 0, 0, 0, sizeof(cfg_font),
      "Font file for the text (leave empty to use the system font)" }
};
#define SETTINGS_N ((int)FF_ARRAY_ELEMS(settings_table))

/* The value of one setting, as it is written in the file */
static void setting_text(const Setting *s, char *out, size_t n)
{
    int v;

    switch (s->type) {
    case ST_SECS:
        snprintf(out, n, "%g", *(int64_t *)s->ptr / 1000000.0);
        break;
    case ST_ACCENT:
        snprintf(out, n, "%d %d %d", cfg_bar_r, cfg_bar_g, cfg_bar_b);
        break;
    case ST_RGB:
        v = *(int *)s->ptr;
        if (v < 0)
            snprintf(out, n, "follow");
        else
            snprintf(out, n, "%d %d %d", (v >> 16) & 255, (v >> 8) & 255, v & 255);
        break;
    case ST_STR:
        snprintf(out, n, "%s", (char *)s->ptr);
        break;
    default:
        snprintf(out, n, "%d", *(int *)s->ptr);
        break;
    }
}

/* Set one setting from the text after the = (a value that makes no sense leaves the setting as it was) */
static void setting_parse(const Setting *s, const char *val)
{
    char tmp[512], *p;
    double d;
    int n, r, g, b;

    snprintf(tmp, sizeof(tmp), "%s", val);
    for (p = tmp; *p; p++)                      /* colors may be written with commas too */
        if (*p == ',' && (s->type == ST_ACCENT || s->type == ST_RGB))
            *p = ' ';
    n = (int)strlen(tmp);
    while (n > 0 && (tmp[n - 1] == ' ' || tmp[n - 1] == '\n' || tmp[n - 1] == '\r' || tmp[n - 1] == '\t'))
        tmp[--n] = 0;                           /* no spaces or line end at the end */

    switch (s->type) {
    case ST_SECS:
        if (sscanf(tmp, "%lf", &d) == 1)
            *(int64_t *)s->ptr = (int64_t)(av_clipd(d * 1000.0, s->lo, s->hi) * 1000.0);
        break;
    case ST_BOOL:
        if (sscanf(tmp, "%d", &n) == 1)
            *(int *)s->ptr = (n != 0);
        break;
    case ST_ACCENT:
        if (sscanf(tmp, "%d %d %d", &r, &g, &b) == 3) {
            cfg_bar_r = av_clip(r, 0, 255);
            cfg_bar_g = av_clip(g, 0, 255);
            cfg_bar_b = av_clip(b, 0, 255);
        }
        break;
    case ST_RGB:
        if (strstr(tmp, "follow"))
            *(int *)s->ptr = -1;
        else if (sscanf(tmp, "%d %d %d", &r, &g, &b) == 3)
            *(int *)s->ptr = (av_clip(r, 0, 255) << 16) | (av_clip(g, 0, 255) << 8) | av_clip(b, 0, 255);
        break;
    case ST_STR:
        snprintf((char *)s->ptr, s->size, "%s", tmp);
        break;
    default:
        if (sscanf(tmp, "%d", &n) == 1)
            *(int *)s->ptr = av_clip(n, s->lo, s->hi);
        break;
    }
}

/* Put one setting back to its default (the Preferences page will use this for its reset buttons) */
static av_unused void setting_reset(const Setting *s)
{
    switch (s->type) {
    case ST_SECS:
        *(int64_t *)s->ptr = (int64_t)s->def * 1000;
        break;
    case ST_ACCENT:
        ui_col_pick(s->def, &cfg_bar_r, &cfg_bar_g, &cfg_bar_b);
        break;
    case ST_STR:
        ((char *)s->ptr)[0] = 0;
        break;
    default:
        *(int *)s->ptr = s->def;
        break;
    }
}

static void settings_save(void);

/* Read the settings file. If there is none yet, write one with the defaults. */
static void settings_load(void)
{
    char path[1024], line[1024];
    const char *home = getenv("HOME");
    char *key, *val, *eq, *end;
    FILE *f;
    int i;

    if (!home)
        return;
    /* Make sure the folders exist (does nothing if they already do) */
    snprintf(path, sizeof(path), "%s/.config", home);
    mkdir(path, 0755);
    snprintf(path, sizeof(path), "%s/.config/ffplay-custom", home);
    mkdir(path, 0755);
    snprintf(path, sizeof(path), "%s/.config/ffplay-custom/settings.conf", home);

    f = fopen(path, "r");
    if (!f) {
        settings_save();                        /* No file yet: write the defaults */
        return;
    }

    while (fgets(line, sizeof(line), f)) {
        key = line;
        while (*key == ' ' || *key == '\t')
            key++;
        eq = strchr(key, '=');
        if (*key == '#' || !eq)
            continue;                           /* a note, or not a setting */
        val = eq + 1;
        while (*val == ' ' || *val == '\t')
            val++;
        for (end = eq; end > key && (end[-1] == ' ' || end[-1] == '\t'); end--)
            ;
        *end = 0;                               /* the name ends here */
        for (i = 0; i < SETTINGS_N; i++)
            if (!strcmp(key, settings_table[i].key)) {
                setting_parse(&settings_table[i], val);
                break;
            }                                   /* (a name that is not in the table, such as an old seek_seconds, is ignored) */
    }
    fclose(f);

    is_full_screen = 0;                         /* v40: never the borderless full screen at the start: it is one double tap away */
    ui_start_max = cfg_fullscreen;              /* On = the conventional full screen, Off = a normal window */
}

/* Write all the settings back to the file (the Preferences panel uses this) */
static void settings_save(void)
{
    char path[1024], val[512];
    const char *home = getenv("HOME");
    FILE *f;
    int i;

    if (!home)
        return;
    snprintf(path, sizeof(path), "%s/.config/ffplay-custom/settings.conf", home);
    f = fopen(path, "w");
    if (!f)
        return;
    fprintf(f, "# ffplay-custom settings. Lines starting with # are ignored.\n");
    fprintf(f, "# Change a value, save the file, and start ffplay-custom again.\n\n");
    for (i = 0; i < SETTINGS_N; i++) {
        const Setting *s = &settings_table[i];

        if (!s->note)
            continue;                           /* an old setting: read, not written */
        setting_text(s, val, sizeof(val));
        fprintf(f, "# %s\n%s = %s\n\n", s->note, s->key, val);
    }
    ui_key_save(f);
    fclose(f);
}

'''

edit("settings table",
     "@@BLOCK@@/* Text written to a new settings file, so there is something to edit */",
     "@@REPLACE_BLOCK@@")           # handled below (a block between two markers)

# --------------------------------------------------------------------------------------------
# 3. Preferences: the accent row, and the new presets
# --------------------------------------------------------------------------------------------
edit("accent row name",
     r'''"Bar color", "Remember volume"''',
     r'''"Accent color", "Remember volume"''')

edit("colour presets",
     r'''static const struct { const char *name; int r, g, b; } ui_colors[] = {
    { "Blue", 84, 120, 168 }, { "Teal", 66, 148, 156 }, { "Green", 92, 150, 104 },
    { "Amber", 196, 148, 72 }, { "Red", 196, 84, 84 }, { "Purple", 140, 104, 180 },
    { "Gray", 150, 150, 150 }
};
#define UI_NCOLORS 7''',
     r'''/* v82: pink and brighter colors in place of Blue, Green, Red and Amber (ten at most: the row holds ten choices) */
static const struct { const char *name; int r, g, b; } ui_colors[] = {
    { "Bubblegum", 240, 120, 180 }, { "Hot Pink", 232, 72, 140 }, { "Sakura", 232, 150, 170 },
    { "Orchid", 176, 100, 210 }, { "Sunset", 240, 120, 70 }, { "Mint", 80, 205, 160 },
    { "Electric Cyan", 40, 200, 230 }, { "Gold", 232, 176, 56 }, { "Teal", 66, 148, 156 },
    { "Gray", 150, 150, 150 }
};
#define UI_NCOLORS 10''')

# --------------------------------------------------------------------------------------------
# 4. The volume bar and the seek bar use their own colours
# --------------------------------------------------------------------------------------------
edit("ui_bar head",
     r'''static void ui_bar(SDL_Rect *t, double frac)
{
    SDL_Rect fill = *t;''',
     r'''static void ui_bar_c(SDL_Rect *t, double frac, int cr, int cg, int cb)      /* v82: the filled part in the color given */
{
    SDL_Rect fill = *t;''')

edit("ui_bar colour",
     r'''    /* Progress / volume: soft muted blue (the numbers are red, green, blue, opacity) */
    SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 200);
    ui_pill(&fill);
}''',
     r'''    /* Progress / volume: the filled part (the numbers are red, green, blue, opacity) */
    SDL_SetRenderDrawColor(renderer, cr, cg, cb, 200);
    ui_pill(&fill);
}

/* v82: the seek bar, in the seek bar color */
static void ui_bar(SDL_Rect *t, double frac)
{
    int r, g, b;

    ui_col_pick(cfg_seekc, &r, &g, &b);
    ui_bar_c(t, frac, r, g, b);
}''')

edit("seek bar sections: declarations",
     r'''    unsigned c;
    SDL_Rect seg, fill;

    if (dur <= 0 || is->ic->nb_chapters < 2) {''',
     r'''    unsigned c;
    SDL_Rect seg, fill;
    int sr, sg, sb;                             /* v82: the seek bar color */

    ui_col_pick(cfg_seekc, &sr, &sg, &sb);
    if (dur <= 0 || is->ic->nb_chapters < 2) {''')

edit("seek bar sections: colour",
     r'''            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 200);
            ui_pill(&fill);
        }
    }
}''',
     r'''            SDL_SetRenderDrawColor(renderer, sr, sg, sb, 200);
            ui_pill(&fill);
        }
    }
}''')

edit("volume bar",
     r'''    ui_bar(&vo, vfrac);''',
     r'''    {                                           /* v82: the volume bar has its own color */
        int vr, vg, vb;

        ui_col_pick(cfg_volc, &vr, &vg, &vb);
        ui_bar_c(&vo, vfrac, vr, vg, vb);
    }''')

# --------------------------------------------------------------------------------------------
# 5. The glass tint
# --------------------------------------------------------------------------------------------
edit("glass tint colour",
     r'''ui_liquid(t, r, 22 + cfg_bar_r / 16, 24 + cfg_bar_g / 16, 28 + cfg_bar_b / 16, 30 + 2 * cfg_tint, 1);''',
     r'''{
        int gr, gg, gb;                         /* v82: the tint has its own color */

        ui_col_pick(cfg_glassc, &gr, &gg, &gb);
        ui_liquid(t, r, 22 + gr / 16, 24 + gg / 16, 28 + gb / 16, 30 + 2 * cfg_tint, 1);
    }''')

# --------------------------------------------------------------------------------------------
# Apply
# --------------------------------------------------------------------------------------------
if "UI_ACCENT_DEF" in src and "settings_table[]" in src:
    print("v82: already applied, nothing changed")
    sys.exit(0)

START = "/* Text written to a new settings file, so there is something to edit */"
END = "/* ---- remember the last volume between runs ---- */"

if src.count(START) != 1 or src.count(END) != 1:
    sys.exit("v82: FAILED - cannot find the settings block (is this v81?) -- nothing was changed")
a, b = src.index(START), src.index(END)
if not a < b:
    sys.exit("v82: FAILED - the settings block is not where it was expected -- nothing was changed")

out = src
done = 0
for name, old, new in edits:
    if old.startswith("@@BLOCK@@"):
        a, b = out.index(START), out.index(END)
        out = out[:a] + NEW_SETTINGS + out[b:]
        done += 1
        continue
    n = out.count(old)
    if n != 1:
        sys.exit("v82: FAILED - edit '%s' matched %d times (needs exactly 1) -- nothing was changed" % (name, n))
    out = out.replace(old, new)
    done += 1

open(path, "w", encoding="utf-8").write(out)
print("v82: %d edits applied to %s" % (done, path))
