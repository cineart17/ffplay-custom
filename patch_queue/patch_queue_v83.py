#!/usr/bin/env python3
"""patch_queue_v83.py -- ffplay-custom v83, on top of v82.

  1. A scrolling choice row: a row of choices that is wider than its room scrolls sideways (wheel, two finger swipe, the arrow
     hints or Left/Right), shows an arrow at the end that has more, and opens scrolled to the choice that is on. The Accent
     color row uses it (about five presets show). Its state and motion are one small reusable piece (UiSRow), so any long
     list later (fonts, folders) can use it too.
  2. The Preferences overlay is a page now: a list of categories (General, Appearance, Colours) on the left and a page that
     scrolls on the right. The page is built from the settings table of v82: each setting has a label, a category and a row.
  3. Search in the Preferences: type anywhere (or click the box, or Ctrl+F) and the page shows every setting that matches,
     whatever its category. While search is on, an x button appears beside the box and closes it (Esc does the same).
  4. A live colour picker (Preferences > Colours): a saturation/brightness square, a hue strip, a hex field (type or paste),
     recent swatches, a preview card. It edits the accent, the seek bar, the volume bar or the glass colour; "Follow accent"
     for the last three. The player's bars change while you drag.
  5. Interface style: Glass or Solid. Solid is a plain fill in the glass colour, no blur (the bottom bar too), and the text
     turns light or dark from the brightness of the fill.

New settings.conf lines: interface_style, picker_target, recent_colors.

Usage:  python3 patch_queue_v83.py [path/to/ffplay.c]
        (default: ~/build/ffmpeg-6.1.1/fftools/ffplay.c)
Every edit must match exactly once, or nothing is written. A second run changes nothing.
"""
import os
import sys

path = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/build/ffmpeg-6.1.1/fftools/ffplay.c")
src = open(path, encoding="utf-8").read()
MARK = "v83: the page of the Preferences"
if MARK in src:
    print("v83: already applied, nothing changed")
    sys.exit(0)

edits = []          # (name, kind, a, b, c)


def edit(name, a, b, c=None, kind="edit"):
    """kind "edit":       replace the text a (which must be there once) with b.
       kind "after_line": put the text b on new lines after the one line that contains a.
       kind "between":    replace everything from a (included) up to b (not included) with c."""
    edits.append((name, kind, a, b, c))


# ============================================================================================
# 1. Settings: the globals, the table gets a label, a category and a row for the page
# ============================================================================================


edit("globals", r'''static int     cfg_glassc = -1;''',
           r'''/* v83: Glass or Solid, the colour picker, the page of the Preferences */
static int     cfg_solid = 0;               /* 0 = Glass (the blurred picture under a smoked veil), 1 = Solid (a plain fill, no blur) */
static int     ui_cp_target = 0;            /* the colour the picker edits: 0 accent, 1 seek bar, 2 volume bar, 3 glass */
static char    cfg_recent[128] = "";        /* the colours the picker was used with lately, as hex, newest first */
enum { SC_GENERAL, SC_APPEARANCE, SC_COLOURS, SC_N };      /* the categories of the Preferences page */
static const char *const ui_cat_name[SC_N] = { "General", "Appearance", "Colours" };''', kind="after_line")

edit("table: struct",
     r'''} Setting;''',
     r'''    const char *label;      /* v83: the name on the Preferences page (NULL = not on the page) */
    int cat;                /* v83: the category of the page it is on (SC_...) */
    int row;                /* v83: the row the page code draws it with (see ui_pref_name) */
} Setting;''')

edit("table: volume_step",
     r'''"Volume change for each Up/Down press (the scale is 0 to 128)" },''',
     r'''"Volume change for each Up/Down press (the scale is 0 to 128)",
      "Volume step", SC_GENERAL, 0 },''')
edit("table: hide_seconds",
     r'''"Seconds without mouse movement before the bars and cursor hide" },''',
     r'''"Seconds without mouse movement before the bars and cursor hide",
      "Hide bars after", SC_GENERAL, 1 },''')
edit("table: fullscreen",
     r'''0 = open in a normal window" },''',
     r'''0 = open in a normal window",
      "Start fullscreen", SC_GENERAL, 2 },''')
edit("table: glass_tint + interface_style",
     r'''    { "glass_tint", ST_INT, &cfg_tint, 50, 0, 100, 0,
      "How strong the smoked veil under the glass is (0 to 100)" },''',
     r'''    { "interface_style", ST_BOOL, &cfg_solid, 0, 0, 1, 0,
      "Menus and panels: 0 = Glass (the blurred picture under a smoked veil), 1 = Solid (a plain fill in the glass color, no blur)",
      "Interface style", SC_APPEARANCE, 11 },
    { "glass_tint", ST_INT, &cfg_tint, 50, 0, 100, 0,
      "How strong the smoked veil under the glass is (0 to 100)",
      "Glass tint", SC_APPEARANCE, 9 },''')
edit("table: roundness",
     r'''"How round the corners are (0 = square, 100 = as before)" },''',
     r'''"How round the corners are (0 = square, 100 = as before)",
      "Roundness", SC_APPEARANCE, 10 },''')
edit("table: bar_color",
     r'''"The accent color (dots, glows and everything that has no color of its own): red green blue (0 to 255 each)" },''',
     r'''"The accent color (dots, glows and everything that has no color of its own): red green blue (0 to 255 each)",
      "Accent color", SC_COLOURS, 3 },''')
edit("table: glass_color + picker",
     r'''"Color of the tint under the glass of menus and panels: red green blue (0 to 255 each), or follow = the accent color" },''',
     r'''"Color of the tint under the glass of menus and panels: red green blue (0 to 255 each), or follow = the accent color" },
    { "picker_target", ST_INT, &ui_cp_target, 0, 0, 3, 0,
      "The color the colour picker of Preferences edits: 0 = accent, 1 = seek bar, 2 = volume bar, 3 = glass tint",
      "Colour picker", SC_COLOURS, 12 },
    { "recent_colors", ST_STR, cfg_recent, 0, 0, 0, sizeof(cfg_recent),
      "Colors used in the colour picker lately (hex, newest first)" },''')
edit("table: remember_volume",
     r'''"1 = remember the volume between runs, 0 = always start at full volume" },''',
     r'''"1 = remember the volume between runs, 0 = always start at full volume",
      "Remember volume", SC_GENERAL, 4 },''')
edit("table: quit_when_done",
     r'''"1 = quit when the queue ends, 0 = show the idle screen" },''',
     r'''"1 = quit when the queue ends, 0 = show the idle screen",
      "Quit when the queue ends", SC_GENERAL, 5 },''')
edit("table: scroll_action",
     r'''2 = navigation (a swipe up opens the tiled view)" },''',
     r'''2 = navigation (a swipe up opens the tiled view)",
      "Scroll action", SC_GENERAL, 6 },''')

edit("table: ui_row_label",
           r'''#define SETTINGS_N ((int)FF_ARRAY_ELEMS(settings_table))''',
           r'''
/* v83: the name a row has on the Preferences page (NULL = it is not on the page: Crossfade and Sleep timer live in the queue menu) */
static const char *ui_row_label(int row)
{
    int i;

    for (i = 0; i < SETTINGS_N; i++)
        if (settings_table[i].label && settings_table[i].row == row)
            return settings_table[i].label;
    return NULL;
}''', kind="after_line")

# ============================================================================================
# 2. Solid mode
# ============================================================================================
edit("solid: ui_glass",
     r'''/* Light liquid glass: menus, panels and cards (dark text on them) */
static void ui_glass(const SDL_Rect *t, int r)
{
    int ink = ui_ink_dark;

    ui_ink_dark = 0;                            /* the glass itself is drawn as it is */
''',
     r'''/* v83: Solid mode. The fill is the glass color over the dark base of the glass, as strong as the tint says (0 to 100: from a quarter
   to four fifths of the color). The text on it is light or dark by how bright the fill is. */
static void ui_solid_fill(int *r, int *g, int *b)
{
    int gr, gg, gb, m = 25 + 55 * av_clip(cfg_tint, 0, 100) / 100;

    ui_col_pick(cfg_glassc, &gr, &gg, &gb);
    *r = 20 + (gr - 20) * m / 100;
    *g = 22 + (gg - 22) * m / 100;
    *b = 28 + (gb - 28) * m / 100;
}

static int ui_solid_light(int r, int g, int b)
{
    return (299 * r + 587 * g + 114 * b) / 1000 > 150;
}

/* The ink for what is drawn on a panel that was drawn just before: dark on a light Solid fill, otherwise the usual light text */
static int ui_solid_ink(void)
{
    int fr, fg, fb;

    if (!cfg_solid)
        return 0;
    ui_solid_fill(&fr, &fg, &fb);
    return ui_solid_light(fr, fg, fb);
}

/* Light liquid glass: menus, panels and cards (dark text on them) */
static void ui_glass(const SDL_Rect *t, int r)
{
    int ink = ui_ink_dark;

    if (cfg_solid) {                            /* v83: Solid: a plain fill, no blur, no veil */
        int fr, fg, fb;

        ui_ink_dark = 0;
        r = (int)(FFMIN(r, FFMIN(t->w, t->h) / 2) * ui_round_k() + 0.5);
        ui_solid_fill(&fr, &fg, &fb);
        ui_shadow(t, r);
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        SDL_SetRenderDrawColor(renderer, fr, fg, fb, 255);
        ui_rr_fill(t, r);
        ui_ink_dark = ui_solid_light(fr, fg, fb);   /* what is drawn on it: dark text on a light fill (until the frame is presented) */
        return;
    }
    ui_ink_dark = 0;                            /* the glass itself is drawn as it is */
''')

edit("solid: skip the blur on the idle screen",
     r'''        if (is || ui_prefs_open || ui_q_open || ui_info_open || ui_pk_open)
            ui_glass_blur();    /* the idle screen has no glass, so it skips the blur */''',
     r'''        if (!cfg_solid && (is || ui_prefs_open || ui_q_open || ui_info_open || ui_pk_open))
            ui_glass_blur();    /* the idle screen has no glass, so it skips the blur (v83: Solid has nothing to blur, the bars included) */''')

edit("solid: the ink does not leak into the next frame",
     r'''    SDL_RenderPresent(renderer);
    dt = av_gettime_relative() - t0;''',
     r'''    SDL_RenderPresent(renderer);
    ui_ink_dark = 0;                    /* v83: a light Solid panel leaves the ink dark until here */
    dt = av_gettime_relative() - t0;''')

# ============================================================================================
# 3. The Preferences panel: the parts before the drawing
# ============================================================================================
edit("prefs: row counts",
     r'''#define UI_PREF_ROWS 11                 /* the row numbers the code knows (7 and 8, Crossfade and Sleep timer, live in the queue menu now) */
#define UI_PREF_SHOWN 9                 /* v47: the rows that are shown */''',
     r'''#define UI_PREF_ROWS 13                 /* the row numbers the code knows (7 and 8, Crossfade and Sleep timer, live in the queue menu now; v83: 11 = Interface style, 12 = the colour picker) */
#define UI_PREF_SHOWN 7                 /* v83: the rows of the page that show at the full size (the page scrolls when it has more) */
#define UI_ROW_PICKER 12                /* v83: the row that is the colour picker */
#define UI_ARR_W 16                     /* v83: room for the arrow hint at each end of a scrolling choice row */''')

edit("prefs: state",
           r'''static double ui_prefs_w = 600.0;''',
           r'''/* v83: the page of the Preferences: the category that shows, how far the page has scrolled, and the scrolling choice rows */
static int ui_pr_cw = 150;                  /* the width of the list of categories */
static int ui_prefs_cat = 0;                /* the category that shows (SC_...) */
static int ui_prefs_cat_hover = -1;         /* the category under the mouse */
static double ui_pg_off = 0.0, ui_pg_tgt = 0.0;     /* the page: where it is scrolled to and where it is going (px) */
static int ui_pg_max = 0;                   /* how far it can scroll (px) */

/* v83: a row of choices that scrolls sideways. This is the state and the motion of any such row (the accent presets now; fonts,
   folders or any list that is too long later): where it is scrolled to, where it is going, and whether it still has to jump to the
   choice that is on. How its choices are laid out and drawn is up to the row (see ui_pref_layout). */
typedef struct {
    double off, tgt;                        /* how far it is scrolled now, and where it is going (px) */
    int fresh;                              /* 1 = not drawn since the panel opened: it starts at the choice that is on */
} UiSRow;
static UiSRow ui_pref_sr[UI_PREF_ROWS];     /* the scrolling choice rows of the Preferences (by row number) */

static void ui_sr_reset(UiSRow *sr)
{
    sr->off = sr->tgt = 0.0;
    sr->fresh = 1;
}

/* Send the row dx pixels sideways (the wheel, a swipe, an arrow). Where it stops is limited when it glides. */
static void ui_sr_scroll(UiSRow *sr, double dx)
{
    sr->tgt += dx;
}

/* Glide one step. max = how far it can scroll. Returns 1 while it is still moving. */
static int ui_sr_step(UiSRow *sr, double dt, double max)
{
    sr->tgt = av_clipd(sr->tgt, 0.0, max);
    sr->off += (sr->tgt - sr->off) * (1.0 - exp(-dt / 0.07));
    if (fabs(sr->tgt - sr->off) < 0.4) {
        sr->off = sr->tgt;
        return 0;
    }
    return 1;
}

/* At once: put the choice that starts at x (in the row, not scrolled) and is w wide in the middle of a view that is vw wide */
static void ui_sr_show(UiSRow *sr, double x, double w, double vw, double max)
{
    sr->off = sr->tgt = av_clipd(x + w / 2.0 - vw / 2.0, 0.0, max);
    sr->fresh = 0;
}

/* v83: search in the Preferences: what is typed, and whether the box takes the typing */
#define UI_PS_MAX 40
static char ui_ps_q[UI_PS_MAX + 1] = "";
static int ui_ps_focus = 0;
static SDL_Rect ui_pl_view;                 /* the part of the row where the choices show (set by ui_pref_layout) */
static int ui_pl_total = 0;                 /* how wide all the choices of that row are together */
static int ui_pl_over = 0;                  /* 1 = they do not all fit */''', kind="after_line")

edit("prefs: names",
     r'''"Crossfade", "Sleep timer", "Glass tint", "Roundness"
};''',
     r'''"Crossfade", "Sleep timer", "Glass tint", "Roundness", "Interface style", "Colour picker"
};''')

edit("prefs: map and pos",
        r'''/* v46: the rows are numbered as they were (and the four new ones 7 to 10); this is the order they are shown in, top to bottom */''',
        r'''/* The rows that are a slider and not a list of choices */''',
        r'''/* v83: the page of the Preferences is built from the settings table (label, category and row of each setting), so there is no
   list of rows here any more. The name of a row: */
static const char *ui_pref_title(int row)
{
    const char *l = ui_row_label(row);

    return l ? l : ui_pref_name[row];
}

''', kind="between")

edit("prefs: scrolling rows",
           r'''static void ui_sleep_set_minutes(int m);''',
           r'''
/* v83: the rows that are a scrolling choice row: a row of choices wider than the room it has scrolls sideways. Any long list (fonts,
   folders) can use it: say so here and the layout, the wheel, the arrows and the first scroll to the choice that is on follow. */
static int ui_pref_scrolls(int row)
{
    return row == 3;                            /* Accent color */
}''', kind="after_line")

edit("prefs: choices guard",
     r'''    if (ui_pref_slider(row))
        return 0;                               /* v46: a slider has no list */''',
     r'''    if (ui_pref_slider(row) || row == UI_ROW_PICKER)
        return 0;                               /* v46: a slider has no list (v83: nor has the colour picker) */''')
edit("prefs: choices Interface style",
     r'''    default:                                    /* the switches: Off and On */''',
     r'''    case 12:                                    /* v83: Interface style */
        snprintf(store[0], 20, "Glass");
        snprintf(store[1], 20, "Solid");
        n = 2;
        *sel = cfg_solid ? 1 : 0;
        break;
    default:                                    /* the switches: Off and On */''')

edit("prefs: layout, need_w, chip_at",
        r'''/* Where the choices of a row go: on the right of the name, which stays.''',
        r'''/* Pick choice number idx of a row and save the file */''',
        r'''/* Where the choices of a row go: on the right of the name, which stays. The text and the gaps get smaller if they would not
   fit in the room that is left. Returns how many. v83: p is the page (the part right of the categories). A scrolling choice row
   keeps one size instead and scrolls: ui_pl_view is where its choices show, ui_pl_total how wide they are together, ui_pl_over
   whether they do not fit (then there is room for an arrow at each end). */
static int ui_pl_title_x = 0;           /* where the name starts when the choices are showing */

/* The name and the choices of a row are one row of items: the name first, then the choices, the same padding on each and
   the same gap between them, the whole row in the middle of the panel. */
static int ui_pref_layout(int row, const SDL_Rect *p, int cy, SDL_Rect out[10], const char *names[10], char store[10][20],
                          int *sel, int *px)
{
    static const int px_try[4] = { 18, 16, 15, 14 }, pad_try[4] = { 18, 14, 10, 8 }, gap_try[4] = { 6, 5, 4, 3 };
    int n = ui_pref_choices(row, names, store, sel), i, total = 0, x, w[10], pass, room, gap = 3;
    int scr = ui_pref_scrolls(row), first = scr ? 1 : 0, last = scr ? 1 : 3;

    room = p->w - 2 * ui_pr_mg - ui_text_width(ui_pref_title(row), ui_pr_px) - 26 - UI_PREF_ICW;      /* the icon and the name stay at their margin (nudged 10 px) */
    *px = 14;
    for (pass = first; pass <= last; pass++) {
        gap = gap_try[pass];
        total = 0;
        for (i = 0; i < n; i++) {
            w[i] = ui_text_width(names[i], px_try[pass]) + pad_try[pass];
            total += w[i] + (i ? gap : 0);
        }
        *px = px_try[pass];
        if (total <= room)
            break;
    }
    x = p->x + p->w - ui_pr_mg - total;         /* against the right margin */
    if (scr) {
        ui_pl_total = total;
        ui_pl_over = total > room;
        ui_pl_view.y = cy - ui_pr_row / 2;
        ui_pl_view.h = ui_pr_row;
        if (ui_pl_over) {                       /* v83: only the room between the arrows shows; the rest scrolls */
            double off;

            ui_pl_view.x = p->x + p->w - ui_pr_mg - room + UI_ARR_W;
            ui_pl_view.w = FFMAX(room - 2 * UI_ARR_W, 40);
            off = av_clipd(ui_pref_sr[row].off, 0.0, FFMAX(total - ui_pl_view.w, 0));
            x = ui_pl_view.x - (int)(off + 0.5);
        } else {
            ui_pl_view.x = x;
            ui_pl_view.w = total;
        }
    }
    ui_pl_title_x = p->x + ui_pr_mg + 10;
    for (i = 0; i < n; i++) {
        out[i].x = x;
        out[i].y = cy - FFMIN(32, ui_pr_row - 6) / 2;
        out[i].w = w[i];
        out[i].h = FFMIN(32, ui_pr_row - 6);
        x += w[i] + gap;
    }
    return n;
}

/* The width the page needs so that the name and all choices of a row fit, at the smallest text (not for a scrolling row) */
static int ui_pref_need_w(int row)
{
    const char *names[10];
    char store[10][20];
    int sel, n = ui_pref_choices(row, names, store, &sel), i, total = 0;

    for (i = 0; i < n; i++)
        total += ui_text_width(names[i], 14) + 8 + 3;
    return 2 * ui_pr_mg + ui_text_width(ui_pref_title(row), ui_pr_px) + 26 + UI_PREF_ICW + total;
}

/* Which choice of the row is at x, y? -1 if none. cy = the middle of the row on the screen. */
static int ui_pref_chip_at(int row, const SDL_Rect *p, int cy, int x, int y)
{
    SDL_Rect r[10];
    const char *names[10];
    char store[10][20];
    int n, i, sel, px;

    if (row < 0 || row >= UI_PREF_ROWS || ui_pref_slider(row) || row == UI_ROW_PICKER)
        return -1;
    n = ui_pref_layout(row, p, cy, r, names, store, &sel, &px);
    if (ui_pref_scrolls(row) && ui_pl_over && (x < ui_pl_view.x || x >= ui_pl_view.x + ui_pl_view.w))
        return -1;                              /* the part that is scrolled out of sight */
    for (i = 0; i < n; i++)
        if (x >= r[i].x && x < r[i].x + r[i].w && y >= r[i].y && y < r[i].y + r[i].h)
            return i;
    return -1;
}

/* v83: is x, y on the arrow hint of a scrolling row? -1 = the left one, 1 = the right one, 0 = neither */
static int ui_pref_arrow_at(int row, const SDL_Rect *p, int cy, int x, int y)
{
    SDL_Rect r[10];
    const char *names[10];
    char store[10][20];
    int sel, px;

    if (!ui_pref_scrolls(row))
        return 0;
    ui_pref_layout(row, p, cy, r, names, store, &sel, &px);
    if (!ui_pl_over || y < cy - ui_pr_row / 2 || y >= cy + ui_pr_row / 2)
        return 0;
    if (x >= ui_pl_view.x - UI_ARR_W && x < ui_pl_view.x)
        return -1;
    if (x >= ui_pl_view.x + ui_pl_view.w && x < ui_pl_view.x + ui_pl_view.w + UI_ARR_W)
        return 1;
    return 0;
}

/* v83: one step of a scrolling choice row: it starts at the choice that is on, then glides to where the wheel, the arrows or the
   keys sent it. r = the choices as ui_pref_layout put them. */
static void ui_pref_scr_tick(int row, double dt, int sel, const SDL_Rect *r)
{
    UiSRow *sr = &ui_pref_sr[row];
    double mx = ui_pl_over ? FFMAX(ui_pl_total - ui_pl_view.w, 0) : 0.0;

    if (sr->fresh) {                            /* the first time: at the choice that is on */
        if (sel >= 0) {
            ui_sr_show(sr, r[sel].x + sr->off - ui_pl_view.x, r[sel].w, ui_pl_view.w, mx);
        } else {
            sr->off = sr->tgt = 0.0;
            sr->fresh = 0;
        }
        return;
    }
    if (ui_sr_step(sr, dt, mx))
        ui_prefs_anim = 1;
}

''', kind="between")

edit("prefs: choose Interface style",
     r'''    case 6: cfg_quit_when_done = idx != 0; break;
    default: cfg_wheel = av_clip(idx, 0, 2); break;
    }
    settings_save();
}

/* Change a setting''',
     r'''    case 6: cfg_quit_when_done = idx != 0; break;
    case 12: cfg_solid = idx != 0; break;       /* v83: Interface style: Glass or Solid */
    default: cfg_wheel = av_clip(idx, 0, 2); break;
    }
    settings_save();
}

/* Change a setting''')

# ============================================================================================
# 4. The Preferences panel: the colour picker, the page, the drawing, the mouse and the keys
# ============================================================================================
edit("prefs: page, picker, draw, mouse, events",
        r'''static SDL_Rect ui_prefs_rect(int ww, int wh)''',
        r'''/* Draw one whole frame with frosted glass: used while a menu or the Preferences panel is up,''',
        r'''/* ===== v83: the page of the Preferences: categories on the left, a page that scrolls on the right ===== */

static int ui_pf_in(const SDL_Rect *r, int x, int y)
{
    return x >= r->x && x < r->x + r->w && y >= r->y && y < r->y + r->h;
}

/* ----- search: the words typed must all be in the name of a setting, in its category or in the words that go with it ----- */
static const char *const ui_pref_keys[UI_PREF_ROWS] = {
    "volume loudness sound arrows keys step",                       /* 0 Volume step */
    "hide bars controls cursor timeout delay seconds idle",         /* 1 Hide bars after */
    "full screen fullscreen window open start maximize",            /* 2 Start fullscreen */
    "accent colour color theme presets pink highlight hue",         /* 3 Accent color */
    "remember volume restore last level start sound",               /* 4 Remember volume */
    "quit exit close end finish queue idle",                        /* 5 Quit when the queue ends */
    "scroll wheel swipe mouse touchpad seek volume navigation",     /* 6 Scroll action */
    "", "",                                                         /* 7 and 8 are in the queue menu */
    "glass tint veil blur frosted strength dark panel",             /* 9 Glass tint */
    "roundness round corners radius square pill",                   /* 10 Roundness */
    "interface style glass solid look theme blur plain fill",       /* 11 Interface style */
    "colour color picker hex rgb hue seek volume glass accent follow swatches recent preview"    /* 12 Colour picker */
};

static int ui_ps_active(void)                   /* search is on: the box has the focus or something is typed */
{
    return ui_ps_focus || ui_ps_q[0];
}

static int ui_ps_match(const Setting *s)
{
    char hay[320], q[UI_PS_MAX + 1], *tok, *sv = NULL;
    const char *cat = s->cat >= 0 && s->cat < SC_N ? ui_cat_name[s->cat] : "";
    int i;

    snprintf(hay, sizeof(hay), "%s %s %s", s->label ? s->label : "", cat,
             s->row >= 0 && s->row < UI_PREF_ROWS ? ui_pref_keys[s->row] : "");
    for (i = 0; hay[i]; i++)
        hay[i] = (char)av_tolower(hay[i]);
    snprintf(q, sizeof(q), "%s", ui_ps_q);
    for (i = 0; q[i]; i++)
        q[i] = (char)av_tolower(q[i]);
    for (tok = strtok_r(q, " ", &sv); tok; tok = strtok_r(NULL, " ", &sv))
        if (!strstr(hay, tok))
            return 0;
    return 1;
}

/* What the page shows changed (a letter typed, a letter taken away, search put away): back to the top, rows open at their choice */
static void ui_ps_changed(void)
{
    int i;

    ui_pg_off = ui_pg_tgt = 0.0;
    ui_prefs_hover = -1;
    for (i = 0; i < UI_PREF_ROWS; i++)
        ui_pref_sr[i].fresh = 1;
}

static void ui_ps_close(void)                   /* the x: search is put away and the page of the category shows again */
{
    ui_ps_q[0] = 0;
    ui_ps_focus = 0;
    ui_ps_changed();
}

static void ui_ps_add(const char *t)
{
    size_t n = strlen(ui_ps_q);

    if (n + strlen(t) > UI_PS_MAX)
        return;
    for (; *t; t++) {
        if ((unsigned char)*t < 0x20 || (*t == ' ' && n == 0))
            continue;
        ui_ps_q[n++] = *t;
        ui_ps_q[n] = 0;
    }
    ui_ps_changed();
}

static void ui_ps_back(void)
{
    size_t n = strlen(ui_ps_q);

    while (n > 0 && ((unsigned char)ui_ps_q[n - 1] & 0xC0) == 0x80)
        n--;                                    /* the rest of a letter that is more than one byte */
    if (n > 0)
        n--;
    ui_ps_q[n] = 0;
    ui_ps_changed();
}

/* The search box is on the right of the title; the x is at the very right and only there while search is on */
static void ui_ps_geom(const SDL_Rect *p, SDL_Rect *box, SDL_Rect *xb)
{
    int h = av_clip(UI_PREF_HEAD - 8, 22, 32), cy = p->y + UI_PREF_HEAD / 2 + 4;
    int right = p->x + p->w - ui_pr_mg, left = p->x + ui_pr_mg + ui_text_width("Preferences", ui_pr_tpx) + 24, w;

    xb->w = xb->h = h;
    xb->x = right - h;
    xb->y = cy - h / 2;
    if (ui_ps_active())
        right -= h + 8;                         /* room for the x beside the box */
    w = av_clip(right - left, 90, 240);
    box->w = w;
    box->h = h;
    box->x = right - w;
    box->y = cy - h / 2;
}

static void ui_ps_draw(const SDL_Rect *p)
{
    SDL_Rect box, xb;
    char shown[UI_PS_MAX + 1];
    const char *s = ui_ps_q;
    int cy, tx, room, on = ui_ps_active(), px = 15;

    ui_ps_geom(p, &box, &xb);
    cy = box.y + box.h / 2;
    if (ui_ps_focus)
        SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 80);
    else
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, ui_pf_in(&box, ui_prefs_mx, ui_prefs_my) ? 40 : 26);
    ui_pill(&box);
    ui_icon(UI_IC_SEARCH, box.x + 10, cy, 16, 245, 245, 245, on ? 235 : 150);
    tx = box.x + 34;
    room = box.w - 34 - 12;
    if (!ui_ps_q[0]) {
        ui_label(tx, cy, "Search settings", box.h >= 28 ? px : 13, 245, 245, 245, 130);
    } else {
        snprintf(shown, sizeof(shown), "%s", ui_ps_q);
        s = shown;
        while (*s && ui_text_width(s, px) > room) {     /* a long text shows its end */
            s++;
            while (((unsigned char)*s & 0xC0) == 0x80)
                s++;
        }
        ui_label(tx, cy, s, px, 245, 245, 245, 255);
    }
    if (ui_ps_focus) {
        if ((av_gettime_relative() / 500000) & 1) {
            SDL_Rect caret = { tx + (ui_ps_q[0] ? ui_text_width(s, px) : 0) + 1, box.y + 6, 1, box.h - 12 };

            SDL_SetRenderDrawColor(renderer, 245, 245, 245, 255);
            SDL_RenderFillRect(renderer, &caret);
        }
        ui_prefs_anim = 1;                      /* the caret blinks */
    }
    if (on) {                                   /* the x: it closes the search */
        int hot = ui_pf_in(&xb, ui_prefs_mx, ui_prefs_my);

        SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 50 : 26);
        ui_pill(&xb);
        ui_icon(UI_IC_X, xb.x + (xb.w - 14) / 2, cy, 14, 245, 245, 245, hot ? 255 : 210);
    }
}

/* A left click in the panel: the x closes the search, the box takes the typing, anywhere else leaves the box (what was typed stays) */
static int ui_ps_click(const SDL_Rect *p, int x, int y)
{
    SDL_Rect box, xb;

    ui_ps_geom(p, &box, &xb);
    if (ui_ps_active() && ui_pf_in(&xb, x, y)) {
        ui_ps_close();
        return 1;
    }
    if (ui_pf_in(&box, x, y)) {
        ui_ps_focus = 1;
        return 1;
    }
    ui_ps_focus = 0;
    return 0;
}

/* ----- the colour picker ----- */
#define UI_CP_NREC 8                    /* recent colors kept */
#define UI_CP_S 148                     /* the side of the square */
#define UI_CP_TG 28                     /* the height of the row of targets */
static const char *const ui_cp_tname[4] = { "Accent", "Seek bar", "Volume bar", "Glass" };
static int ui_cp_drag = 0;                  /* 1 = the square is being dragged, 2 = the hue strip */
static double ui_cp_hue = 330.0, ui_cp_sat = 0.7, ui_cp_val = 0.9;      /* where the picker is (hue 0 to 360, the rest 0 to 1) */
static int ui_cp_last = -2;                 /* the color (0xRRGGBB) the picker put last: a different one in the setting was changed from outside */
static int ui_cp_focus = 0;                 /* 1 = the hex field is being typed in */
static int ui_cp_fresh = 0;                 /* 1 = the first key typed in the field replaces what it shows */
static char ui_cp_hex[8] = "";              /* the text of the field */

typedef struct {
    SDL_Rect tg[4], sq, hue, prev, hex, fol, rec[UI_CP_NREC], rst;
} UiCpGeom;

static int ui_cp_height(int qw)             /* the picker needs more room in a narrow page (its right column wraps) */
{
    return qw < 440 ? 236 : 196;
}

static void ui_cp_rgb2hsv(int r, int g, int b, double *h, double *s, double *v)
{
    double rf = r / 255.0, gf = g / 255.0, bf = b / 255.0, mx = FFMAX3(rf, gf, bf), mn = FFMIN3(rf, gf, bf), d = mx - mn;

    *v = mx;
    *s = mx > 0.0 ? d / mx : 0.0;
    if (d <= 0.0)
        return;                                 /* a gray has no hue: it stays as it was */
    if (mx == rf)
        *h = 60.0 * fmod((gf - bf) / d, 6.0);
    else if (mx == gf)
        *h = 60.0 * ((bf - rf) / d + 2.0);
    else
        *h = 60.0 * ((rf - gf) / d + 4.0);
    if (*h < 0.0)
        *h += 360.0;
}

static void ui_cp_hsv2rgb(double h, double s, double v, int *r, int *g, int *b)
{
    double hh = fmod(h, 360.0) / 60.0, c = v * s, x = c * (1.0 - fabs(fmod(hh, 2.0) - 1.0)), m = v - c, rf, gf, bf;

    switch (av_clip((int)hh, 0, 5)) {
    case 0:  rf = c; gf = x; bf = 0; break;
    case 1:  rf = x; gf = c; bf = 0; break;
    case 2:  rf = 0; gf = c; bf = x; break;
    case 3:  rf = 0; gf = x; bf = c; break;
    case 4:  rf = x; gf = 0; bf = c; break;
    default: rf = c; gf = 0; bf = x; break;
    }
    *r = av_clip((int)((rf + m) * 255.0 + 0.5), 0, 255);
    *g = av_clip((int)((gf + m) * 255.0 + 0.5), 0, 255);
    *b = av_clip((int)((bf + m) * 255.0 + 0.5), 0, 255);
}

/* The color the picker edits now (the accent's if the seek bar, volume bar or glass follows it) */
static void ui_cp_get(int *r, int *g, int *b)
{
    switch (ui_cp_target) {
    case 1:  ui_col_pick(cfg_seekc, r, g, b); break;
    case 2:  ui_col_pick(cfg_volc, r, g, b); break;
    case 3:  ui_col_pick(cfg_glassc, r, g, b); break;
    default: *r = cfg_bar_r; *g = cfg_bar_g; *b = cfg_bar_b; break;
    }
}

static void ui_cp_set(int r, int g, int b)
{
    int packed = (r << 16) | (g << 8) | b;

    switch (ui_cp_target) {
    case 1:  cfg_seekc = packed; break;
    case 2:  cfg_volc = packed; break;
    case 3:  cfg_glassc = packed; break;
    default: cfg_bar_r = r; cfg_bar_g = g; cfg_bar_b = b; break;
    }
    ui_cp_last = packed;
}

static int ui_cp_follows(void)
{
    return ui_cp_target == 1 ? cfg_seekc < 0 : ui_cp_target == 2 ? cfg_volc < 0 : ui_cp_target == 3 ? cfg_glassc < 0 : 0;
}

/* The picker takes its place from the setting when the setting was changed from outside (a preset, another target, the file) */
static void ui_cp_sync(void)
{
    int r, g, b, packed;

    ui_cp_get(&r, &g, &b);
    packed = (r << 16) | (g << 8) | b;
    if (packed == ui_cp_last)
        return;
    ui_cp_rgb2hsv(r, g, b, &ui_cp_hue, &ui_cp_sat, &ui_cp_val);
    ui_cp_last = packed;
}

static void ui_cp_apply(void)
{
    int r, g, b;

    ui_cp_hsv2rgb(ui_cp_hue, ui_cp_sat, ui_cp_val, &r, &g, &b);
    ui_cp_set(r, g, b);
}

static int ui_cp_recent_get(int i)          /* the i-th recent color (0xRRGGBB), or -1 */
{
    const char *p = cfg_recent;
    char *e;

    while (*p) {
        while (*p == ' ')
            p++;
        if (!*p)
            break;
        if (i-- == 0) {
            unsigned long v = strtoul(p, &e, 16);

            return e - p == 6 ? (int)v : -1;
        }
        while (*p && *p != ' ')
            p++;
    }
    return -1;
}

static void ui_cp_recent_push(int packed)   /* the newest first, no color twice, UI_CP_NREC at most */
{
    char tmp[sizeof(cfg_recent)], out[sizeof(cfg_recent)], *tok, *sv = NULL;
    int n = 1;

    snprintf(out, sizeof(out), "%06X", packed & 0xFFFFFF);
    snprintf(tmp, sizeof(tmp), "%s", cfg_recent);
    for (tok = strtok_r(tmp, " ", &sv); tok && n < UI_CP_NREC; tok = strtok_r(NULL, " ", &sv)) {
        size_t l = strlen(out);

        if (strlen(tok) != 6 || (int)strtoul(tok, NULL, 16) == (packed & 0xFFFFFF))
            continue;
        snprintf(out + l, sizeof(out) - l, " %s", tok);
        n++;
    }
    snprintf(cfg_recent, sizeof(cfg_recent), "%s", out);
}

/* The color is settled (the button was let go, Enter in the field): remember it and save the file */
static void ui_cp_commit(void)
{
    int r, g, b;

    ui_cp_get(&r, &g, &b);
    ui_cp_recent_push((r << 16) | (g << 8) | b);
    settings_save();
}

static void ui_cp_blur(void)                /* leave the hex field */
{
    if (ui_cp_focus && strlen(ui_cp_hex) == 6)
        ui_cp_commit();
    ui_cp_focus = 0;
    ui_cp_last = -2;                        /* the field shows the color again */
}

static void ui_cp_follow_toggle(void)
{
    int r, g, b;

    ui_cp_get(&r, &g, &b);
    if (ui_cp_follows()) {
        ui_cp_set(r, g, b);                 /* its own color from now on: the one it shows */
    } else {
        if (ui_cp_target == 1)
            cfg_seekc = -1;
        else if (ui_cp_target == 2)
            cfg_volc = -1;
        else if (ui_cp_target == 3)
            cfg_glassc = -1;
        ui_cp_last = -2;
    }
    settings_save();
}

static void ui_cp_reset_all(void)           /* the four colors back to their defaults (the table knows them) */
{
    int i;

    for (i = 0; i < SETTINGS_N; i++) {
        const char *k = settings_table[i].key;

        if (!strcmp(k, "bar_color") || !strcmp(k, "seek_color") || !strcmp(k, "volume_color") || !strcmp(k, "glass_color"))
            setting_reset(&settings_table[i]);
    }
    ui_cp_last = -2;
    settings_save();
}

/* Where everything of the picker goes, in the rectangle q of the page */
static void ui_cp_geom(const SDL_Rect *q, UiCpGeom *G)
{
    int i, x = q->x, by = q->y + UI_CP_TG + 10, rc, rw, y, per, fw;

    for (i = 0; i < 4; i++) {
        G->tg[i].x = x;
        G->tg[i].y = q->y;
        G->tg[i].w = ui_text_width(ui_cp_tname[i], 15) + 26;
        G->tg[i].h = UI_CP_TG;
        x += G->tg[i].w + 6;
    }
    G->sq.x = q->x;
    G->sq.y = by;
    G->sq.w = G->sq.h = UI_CP_S;
    G->hue.x = q->x + UI_CP_S + 10;
    G->hue.y = by;
    G->hue.w = 14;
    G->hue.h = UI_CP_S;
    rc = G->hue.x + G->hue.w + 18;              /* the right column: preview, hex field, follow, recent, reset */
    rw = FFMAX(q->x + q->w - rc, 60);
    y = by;
    G->prev.x = rc;
    G->prev.y = y;
    G->prev.w = rw;
    G->prev.h = 36;
    y += 42;
    G->hex.x = rc;
    G->hex.y = y;
    G->hex.w = 100;
    G->hex.h = 26;
    fw = ui_text_width("Follow accent", 14) + 22;
    G->fol.w = fw;
    G->fol.h = 26;
    if (rc + 108 + fw <= q->x + q->w) {
        G->fol.x = rc + 108;
        G->fol.y = y;
    } else {                                    /* a narrow page: it goes under the field */
        y += 32;
        G->fol.x = rc;
        G->fol.y = y;
    }
    y += 32;
    per = FFMAX((rw + 4) / 24, 1);
    for (i = 0; i < UI_CP_NREC; i++) {
        G->rec[i].x = rc + (i % per) * 24;
        G->rec[i].y = y + (i / per) * 26;
        G->rec[i].w = G->rec[i].h = 20;
    }
    y += ((UI_CP_NREC + per - 1) / per) * 26 + 4;
    G->rst.x = rc;
    G->rst.y = y;
    G->rst.w = ui_text_width("Reset colours", 14) + 24;
    G->rst.h = 24;
}

static void ui_cp_vtx(SDL_Vertex *v, double x, double y, int r, int g, int b, int a)
{
    v->position.x = (float)x;
    v->position.y = (float)y;
    v->color.r = (Uint8)r;
    v->color.g = (Uint8)g;
    v->color.b = (Uint8)b;
    v->color.a = (Uint8)a;
    v->tex_coord.x = v->tex_coord.y = 0.0f;
}

static void ui_cp_draw(const SDL_Rect *q)
{
    static const int tri[6] = { 0, 1, 2, 1, 3, 2 };
    UiCpGeom G;
    SDL_Vertex v[4];
    SDL_Rect m;
    int i, k, cr, cg, cb, hr, hg, hb, ar, ag, ab;
    char text[16];
    double hv;

    ui_cp_geom(q, &G);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_cp_hsv2rgb(ui_cp_hue, ui_cp_sat, ui_cp_val, &cr, &cg, &cb);
    ui_cp_hsv2rgb(ui_cp_hue, 1.0, 1.0, &hr, &hg, &hb);

    for (i = 0; i < 4; i++) {                   /* what the picker edits */
        int on = i == ui_cp_target, hot = ui_pf_in(&G.tg[i], ui_prefs_mx, ui_prefs_my);

        if (on) {
            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 70);
            ui_pill(&G.tg[i]);
        } else if (hot) {
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 26);
            ui_pill(&G.tg[i]);
        }
        ui_label_c(G.tg[i].x + G.tg[i].w / 2, G.tg[i].y + G.tg[i].h / 2, ui_cp_tname[i], 15,
                   on ? av_clip(cfg_bar_r + 40, 0, 255) : hot ? 255 : 215, on ? av_clip(cfg_bar_g + 40, 0, 255) : hot ? 255 : 215,
                   on ? av_clip(cfg_bar_b + 40, 0, 255) : hot ? 255 : 215, 255);
    }

    /* the square: white to the hue from left to right, then clear to black from top to bottom */
    ui_cp_vtx(&v[0], G.sq.x, G.sq.y, 255, 255, 255, 255);
    ui_cp_vtx(&v[1], G.sq.x + G.sq.w, G.sq.y, hr, hg, hb, 255);
    ui_cp_vtx(&v[2], G.sq.x, G.sq.y + G.sq.h, 255, 255, 255, 255);
    ui_cp_vtx(&v[3], G.sq.x + G.sq.w, G.sq.y + G.sq.h, hr, hg, hb, 255);
    SDL_RenderGeometry(renderer, NULL, v, 4, tri, 6);
    ui_cp_vtx(&v[0], G.sq.x, G.sq.y, 0, 0, 0, 0);
    ui_cp_vtx(&v[1], G.sq.x + G.sq.w, G.sq.y, 0, 0, 0, 0);
    ui_cp_vtx(&v[2], G.sq.x, G.sq.y + G.sq.h, 0, 0, 0, 255);
    ui_cp_vtx(&v[3], G.sq.x + G.sq.w, G.sq.y + G.sq.h, 0, 0, 0, 255);
    SDL_RenderGeometry(renderer, NULL, v, 4, tri, 6);
    m.w = m.h = 14;                             /* the ring on the square */
    m.x = G.sq.x + (int)(ui_cp_sat * (G.sq.w - 1) + 0.5) - 7;
    m.y = G.sq.y + (int)((1.0 - ui_cp_val) * (G.sq.h - 1) + 0.5) - 7;
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 130);
    ui_pill(&m);
    m.x += 1; m.y += 1; m.w -= 2; m.h -= 2;
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 245);
    ui_pill(&m);
    m.x += 2; m.y += 2; m.w -= 4; m.h -= 4;
    SDL_SetRenderDrawColor(renderer, cr, cg, cb, 255);
    ui_pill(&m);

    for (k = 0; k < 6; k++) {                   /* the hue strip: six steps from red round to red */
        int r1, g1, b1, r2, g2, b2;
        double y0 = G.hue.y + k * G.hue.h / 6.0, y1 = G.hue.y + (k + 1) * G.hue.h / 6.0;

        ui_cp_hsv2rgb(k * 60.0, 1.0, 1.0, &r1, &g1, &b1);
        ui_cp_hsv2rgb((k + 1) * 60.0, 1.0, 1.0, &r2, &g2, &b2);
        ui_cp_vtx(&v[0], G.hue.x, y0, r1, g1, b1, 255);
        ui_cp_vtx(&v[1], G.hue.x + G.hue.w, y0, r1, g1, b1, 255);
        ui_cp_vtx(&v[2], G.hue.x, y1, r2, g2, b2, 255);
        ui_cp_vtx(&v[3], G.hue.x + G.hue.w, y1, r2, g2, b2, 255);
        SDL_RenderGeometry(renderer, NULL, v, 4, tri, 6);
    }
    hv = G.hue.y + ui_cp_hue / 360.0 * (G.hue.h - 1);
    m.x = G.hue.x - 3;
    m.w = G.hue.w + 6;
    m.h = 7;
    m.y = (int)(hv + 0.5) - 3;
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 130);
    ui_pill(&m);
    m.x += 1; m.y += 1; m.w -= 2; m.h -= 2;
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 245);
    ui_pill(&m);

    {                                           /* the preview card: the glass, the seek bar, the volume bar, the accent and the glass color */
        int fr, fg, fb, gr, gg, gb, sr, sg, sb, vr, vg, vb;
        SDL_Rect sb_r, vb_r, dot;

        ui_col_pick(cfg_glassc, &gr, &gg, &gb);
        if (cfg_solid) {
            ui_solid_fill(&fr, &fg, &fb);
            SDL_SetRenderDrawColor(renderer, fr, fg, fb, 255);
        } else {
            SDL_SetRenderDrawColor(renderer, 22 + gr / 16, 24 + gg / 16, 28 + gb / 16, 235);
        }
        ui_rr_fill(&G.prev, (int)(10 * ui_round_k() + 0.5));
        ui_col_pick(cfg_seekc, &sr, &sg, &sb);
        ui_col_pick(cfg_volc, &vr, &vg, &vb);
        sb_r.x = G.prev.x + 12; sb_r.y = G.prev.y + 9; sb_r.w = (G.prev.w - 24) * 55 / 100; sb_r.h = 6;
        vb_r.x = G.prev.x + 12; vb_r.y = G.prev.y + 21; vb_r.w = (G.prev.w - 24) * 30 / 100; vb_r.h = 6;
        ui_bar_c(&sb_r, 0.62, sr, sg, sb);
        ui_bar_c(&vb_r, 0.8, vr, vg, vb);
        dot.w = dot.h = 12;
        dot.y = G.prev.y + 12;
        dot.x = G.prev.x + G.prev.w - 44;
        SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 255);
        ui_pill(&dot);
        dot.x += 20;
        SDL_SetRenderDrawColor(renderer, gr, gg, gb, 255);
        ui_pill(&dot);
    }

    SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, ui_cp_focus ? 90 : 0);     /* the hex field */
    if (ui_cp_focus)
        ui_pill(&G.hex);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, ui_cp_focus ? 18 : 24);
    ui_pill(&G.hex);
    if (!ui_cp_focus)
        snprintf(ui_cp_hex, sizeof(ui_cp_hex), "%06X", (cr << 16) | (cg << 8) | cb);
    snprintf(text, sizeof(text), "#%s", ui_cp_hex);
    ui_label(G.hex.x + 12, G.hex.y + G.hex.h / 2, text, 15, 235, 235, 235, 255);
    if (ui_cp_focus) {
        if ((av_gettime_relative() / 500000) & 1) {
            SDL_Rect caret = { G.hex.x + 12 + ui_text_width(text, 15) + 1, G.hex.y + 5, 1, G.hex.h - 10 };

            SDL_SetRenderDrawColor(renderer, 235, 235, 235, 255);
            SDL_RenderFillRect(renderer, &caret);
        }
        ui_prefs_anim = 1;                      /* the caret blinks */
    }

    if (ui_cp_target != 0) {                    /* the seek bar, the volume bar and the glass can follow the accent */
        int on = ui_cp_follows(), hot = ui_pf_in(&G.fol, ui_prefs_mx, ui_prefs_my);

        if (on)
            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 80);
        else
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 34 : 22);
        ui_pill(&G.fol);
        ui_label_c(G.fol.x + G.fol.w / 2, G.fol.y + G.fol.h / 2, "Follow accent", 14,
                   on ? av_clip(cfg_bar_r + 40, 0, 255) : 215, on ? av_clip(cfg_bar_g + 40, 0, 255) : 215,
                   on ? av_clip(cfg_bar_b + 40, 0, 255) : 215, 255);
    }

    for (i = 0; i < UI_CP_NREC; i++) {          /* the colors used lately */
        int c = ui_cp_recent_get(i);

        if (c < 0) {
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 16);
            ui_pill(&G.rec[i]);
            continue;
        }
        if (ui_pf_in(&G.rec[i], ui_prefs_mx, ui_prefs_my)) {
            SDL_Rect ring = { G.rec[i].x - 2, G.rec[i].y - 2, G.rec[i].w + 4, G.rec[i].h + 4 };

            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 130);
            ui_pill(&ring);
        }
        ui_col_pick(c, &ar, &ag, &ab);
        SDL_SetRenderDrawColor(renderer, ar, ag, ab, 255);
        ui_pill(&G.rec[i]);
    }

    SDL_SetRenderDrawColor(renderer, 255, 255, 255, ui_pf_in(&G.rst, ui_prefs_mx, ui_prefs_my) ? 34 : 22);
    ui_pill(&G.rst);
    ui_label_c(G.rst.x + G.rst.w / 2, G.rst.y + G.rst.h / 2, "Reset colours", 14, 215, 215, 215, 255);
}

static void ui_cp_drag_to(const UiCpGeom *G, int x, int y)
{
    if (ui_cp_drag == 1) {
        ui_cp_sat = av_clipd((double)(x - G->sq.x) / FFMAX(G->sq.w - 1, 1), 0.0, 1.0);
        ui_cp_val = 1.0 - av_clipd((double)(y - G->sq.y) / FFMAX(G->sq.h - 1, 1), 0.0, 1.0);
    } else if (ui_cp_drag == 2) {
        ui_cp_hue = 360.0 * av_clipd((double)(y - G->hue.y) / FFMAX(G->hue.h - 1, 1), 0.0, 0.9999);
    }
    ui_cp_apply();
}

/* Take the six digits of the field as the color */
static void ui_cp_hex_apply(void)
{
    unsigned v;
    int r, g, b;

    if (strlen(ui_cp_hex) != 6)
        return;
    v = (unsigned)strtoul(ui_cp_hex, NULL, 16);
    r = (v >> 16) & 255;
    g = (v >> 8) & 255;
    b = v & 255;
    ui_cp_set(r, g, b);
    ui_cp_rgb2hsv(r, g, b, &ui_cp_hue, &ui_cp_sat, &ui_cp_val);
}

/* Typing in the hex field (it uses every key and all typing while it has the focus). Returns 1. */
static int ui_cp_hex_event(SDL_Event *ev)
{
    size_t n = strlen(ui_cp_hex);

    if (ev->type == SDL_TEXTINPUT) {
        const char *t = ev->text.text;

        if (ui_cp_fresh) {
            ui_cp_hex[0] = 0;
            n = 0;
            ui_cp_fresh = 0;
        }
        for (; *t; t++)
            if (av_isxdigit(*t) && n < 6) {
                ui_cp_hex[n++] = (char)av_toupper(*t);
                ui_cp_hex[n] = 0;
            }
        ui_cp_hex_apply();
    } else if (ev->type == SDL_KEYDOWN) {
        SDL_Keycode k = ev->key.keysym.sym;

        if (k == SDLK_BACKSPACE) {
            if (ui_cp_fresh) {
                ui_cp_hex[0] = 0;
                ui_cp_fresh = 0;
            } else if (n) {
                ui_cp_hex[n - 1] = 0;
            }
        } else if (k == SDLK_RETURN || k == SDLK_KP_ENTER) {
            ui_cp_blur();
        } else if (k == SDLK_ESCAPE) {
            ui_cp_focus = 0;                    /* Escape leaves the field; the panel stays */
            ui_cp_last = -2;
        } else if (k == SDLK_v && (ev->key.keysym.mod & KMOD_CTRL)) {
            char *clip = SDL_GetClipboardText();

            if (clip) {
                const char *c;

                n = 0;
                for (c = clip; *c && n < 6; c++)
                    if (av_isxdigit(*c))
                        ui_cp_hex[n++] = (char)av_toupper(*c);
                ui_cp_hex[n] = 0;
                ui_cp_fresh = 0;
                SDL_free(clip);
                ui_cp_hex_apply();
            }
        }
    }
    return 1;
}

/* A click in the picker (q = its rectangle on the screen). Returns 1 if it was used. */
static int ui_cp_mouse(const SDL_Rect *q, int x, int y)
{
    UiCpGeom G;
    int i, c;

    ui_cp_geom(q, &G);
    for (i = 0; i < 4; i++)
        if (ui_pf_in(&G.tg[i], x, y)) {
            ui_cp_blur();
            ui_cp_target = i;
            ui_cp_last = -2;
            settings_save();
            return 1;
        }
    if (ui_pf_in(&G.sq, x, y) || ui_pf_in(&G.hue, x, y)) {
        ui_cp_blur();
        ui_cp_drag = ui_pf_in(&G.sq, x, y) ? 1 : 2;
        SDL_CaptureMouse(SDL_TRUE);             /* it takes the mouse until the button is let go */
        ui_cp_drag_to(&G, x, y);
        return 1;
    }
    if (ui_pf_in(&G.hex, x, y)) {
        ui_cp_focus = 1;
        ui_cp_fresh = 1;
        SDL_StartTextInput();
        return 1;
    }
    ui_cp_blur();
    if (ui_cp_target != 0 && ui_pf_in(&G.fol, x, y)) {
        ui_cp_follow_toggle();
        return 1;
    }
    for (i = 0; i < UI_CP_NREC; i++)
        if (ui_pf_in(&G.rec[i], x, y) && (c = ui_cp_recent_get(i)) >= 0) {
            ui_cp_set((c >> 16) & 255, (c >> 8) & 255, c & 255);
            ui_cp_last = -2;
            ui_cp_sync();
            ui_cp_commit();
            return 1;
        }
    if (ui_pf_in(&G.rst, x, y)) {
        ui_cp_reset_all();
        return 1;
    }
    return 0;
}

/* ----- the categories and the page ----- */
static SDL_Rect ui_cat_rect(const SDL_Rect *p, int c)
{
    int ch = FFMIN(ui_pr_row - 6, 40);
    SDL_Rect r;

    r.x = p->x + 10;
    r.y = p->y + UI_PREF_HEAD + c * (ch + 4);
    r.w = ui_pr_cw - 20;
    r.h = ch;
    return r;
}

static int ui_cat_at(const SDL_Rect *p, int x, int y)
{
    int c;

    for (c = 0; c < SC_N; c++) {
        SDL_Rect r = ui_cat_rect(p, c);

        if (ui_pf_in(&r, x, y))
            return c;
    }
    return -1;
}

typedef struct { int row, y, h; } UiPgItem;    /* a row of the page: its number, where it starts in the page and how tall it is */

/* The rows of the category that shows, in the order of the settings table */
static int ui_pg_build(const SDL_Rect *view, UiPgItem *it, int max, int *total)
{
    int i, n = 0, y = 0;

    for (i = 0; i < SETTINGS_N && n < max; i++) {
        const Setting *s = &settings_table[i];

        if (!s->label || (ui_ps_q[0] ? !ui_ps_match(s) : s->cat != ui_prefs_cat))
            continue;                           /* v83: while something is typed, the page shows what matches, whatever the category */
        it[n].row = s->row;
        it[n].y = y;
        it[n].h = s->row == UI_ROW_PICKER ? ui_cp_height(view->w - 2 * ui_pr_mg) : UI_PREF_ROW;
        y += it[n++].h;
    }
    *total = y;
    return n;
}

static int ui_pg_cy(const SDL_Rect *view, const UiPgItem *it)      /* the middle of a row on the screen */
{
    return view->y + it->y - (int)(ui_pg_off + 0.5) + it->h / 2;
}

static SDL_Rect ui_prefs_rect(int ww, int wh)
{
    SDL_Rect p;
    int avail = wh - 16;

    if (avail >= 76 + UI_PREF_SHOWN * 52 + 52) {         /* room enough: the full size */
        ui_pr_head = 76;
        ui_pr_row = 52;
        ui_pr_foot = 52;
        ui_pr_px = 20;
        ui_pr_tpx = 28;
    } else if (avail >= 40 + UI_PREF_SHOWN * 34) {       /* a shorter window: smaller rows, no hint */
        ui_pr_head = 40;
        ui_pr_foot = 0;
        ui_pr_row = av_clip((avail - 40) / UI_PREF_SHOWN, 34, 52);
        ui_pr_px = ui_pr_row >= 40 ? 20 : 17;
        ui_pr_tpx = 22;
    } else {                                            /* a very small window */
        ui_pr_head = 30;
        ui_pr_foot = 0;
        ui_pr_row = FFMAX((avail - 30) / UI_PREF_SHOWN, 22);
        ui_pr_px = 14;
        ui_pr_tpx = 18;
    }
    ui_pr_mg = ww < 560 ? 14 : 32;
    ui_pr_cw = ww < 700 ? 104 : 150;
    p.w = FFMIN((int)(ui_prefs_w + 0.5) + ui_pr_cw, ww - 16);
    p.h = UI_PREF_HEAD + UI_PREF_SHOWN * UI_PREF_ROW + UI_PREF_FOOT;
    p.x = (ww - p.w) / 2;
    p.y = FFMAX((wh - p.h) / 2, 4);
    return p;
}

/* The part of the panel where the page shows: right of the categories, under the title */
static SDL_Rect ui_pg_view(const SDL_Rect *p)
{
    SDL_Rect v;

    v.x = p->x + ui_pr_cw;
    v.y = p->y + UI_PREF_HEAD;
    v.w = p->w - ui_pr_cw;
    v.h = p->h - UI_PREF_HEAD - UI_PREF_FOOT;
    return v;
}

/* Where the picker is on the screen now. Returns 0 if the page that shows has none. */
static int ui_pg_picker_rect(SDL_Rect *q)
{
    SDL_Rect p, view;
    UiPgItem it[16];
    int ww, wh, n, total, i;

    SDL_GetWindowSize(window, &ww, &wh);
    p = ui_prefs_rect(ww, wh);
    view = ui_pg_view(&p);
    n = ui_pg_build(&view, it, 16, &total);
    for (i = 0; i < n; i++)
        if (it[i].row == UI_ROW_PICKER) {
            q->x = view.x + ui_pr_mg;
            q->w = view.w - 2 * ui_pr_mg;
            q->y = view.y + it[i].y - (int)(ui_pg_off + 0.5);
            q->h = it[i].h;
            return 1;
        }
    return 0;
}

static void ui_prefs_draw(void)
{
    SDL_Rect p, view;
    UiPgItem it[16];
    int ww, wh, i, k, cy, n, total, c;
    double dt, wt;
    static int64_t last = 0;
    int64_t now = av_gettime_relative();

    if (!ui_prefs_open) {
        for (i = 0; i < UI_PREF_ROWS; i++) {
            ui_pref_open[i] = 0.0;
            ui_pref_hv[i] = 0.0;
            ui_sr_reset(&ui_pref_sr[i]);        /* a scrolling choice row opens at the choice that is on */
        }
        memset(ui_pref_pop, 0, sizeof(ui_pref_pop));
        ui_prefs_anim = 0;
        ui_prefs_w = 600.0;
        ui_pg_off = ui_pg_tgt = 0.0;
        ui_prefs_cat_hover = -1;
        ui_cp_focus = 0;
        ui_cp_drag = 0;
        ui_cp_last = -2;
        ui_ps_q[0] = 0;                         /* the search is put away with the panel */
        ui_ps_focus = 0;
        return;
    }
    dt = now - last > 100000 ? 0.016 : (now - last) / 1000000.0;
    last = now;
    ui_prefs_anim = 0;
    for (i = 0; i < UI_PREF_ROWS; i++) {
        double tgt = i == ui_prefs_hover ? 1.0 : 0.0;

        ui_pref_open[i] = ui_pref_slider(i) ? 0.0 : 1.0;        /* v47: no cascade: the choices of a row are always showing */
        ui_pref_hv[i] += (tgt - ui_pref_hv[i]) * (1.0 - exp(-dt / 0.07));     /* the title of the row under the mouse nudges */
        if (fabs(tgt - ui_pref_hv[i]) < 0.005)
            ui_pref_hv[i] = tgt;
        else
            ui_prefs_anim = 1;
    }
    SDL_GetWindowSize(window, &ww, &wh);
    wt = 600.0;                                 /* the page is wide enough for the name and all the choices of the longest row */
    for (i = 0; i < UI_PREF_ROWS; i++)
        if (ui_row_label(i) && !ui_pref_slider(i) && !ui_pref_scrolls(i) && i != UI_ROW_PICKER)
            wt = FFMAX(wt, ui_pref_need_w(i));
    ui_prefs_w = FFMIN(wt, ww - 16);
    p = ui_prefs_rect(ww, wh);
    view = ui_pg_view(&p);
    ui_glass(&p, 28);

    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_label(p.x + ui_pr_mg, p.y + UI_PREF_HEAD / 2 + 4, "Preferences", ui_pr_tpx, 245, 245, 245, 255);
    ui_ps_draw(&p);                             /* the search box (and its x) */
    for (c = 0; c < SC_N; c++) {                /* the categories */
        SDL_Rect r = ui_cat_rect(&p, c);
        int on = c == ui_prefs_cat && !ui_ps_q[0], hot = c == ui_prefs_cat_hover, cpx = ui_pr_cw >= 140 ? FFMAX(ui_pr_px - 3, 14) : 14;

        if (on) {
            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 70);
            ui_pill(&r);
        } else if (hot) {
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 22);
            ui_pill(&r);
        }
        ui_label(r.x + 12, r.y + r.h / 2, ui_cat_name[c], cpx, on ? av_clip(cfg_bar_r + 40, 0, 255) : hot ? 255 : 215,
                 on ? av_clip(cfg_bar_g + 40, 0, 255) : hot ? 255 : 215, on ? av_clip(cfg_bar_b + 40, 0, 255) : hot ? 255 : 215, 255);
    }

    n = ui_pg_build(&view, it, 16, &total);     /* the page: it scrolls when it is taller than the room */
    ui_pg_max = FFMAX(total - view.h, 0);
    ui_pg_tgt = av_clipd(ui_pg_tgt, 0.0, (double)ui_pg_max);
    ui_pg_off += (ui_pg_tgt - ui_pg_off) * (1.0 - exp(-dt / 0.07));
    if (fabs(ui_pg_tgt - ui_pg_off) < 0.4)
        ui_pg_off = ui_pg_tgt;
    else
        ui_prefs_anim = 1;
    ui_pg_off = av_clipd(ui_pg_off, 0.0, (double)ui_pg_max);
    ui_cp_sync();
    SDL_RenderSetClipRect(renderer, &view);
    for (k = 0; k < n; k++) {
        static const int pic[UI_PREF_ROWS] = { UI_IC_VOLUME, UI_IC_EYE, UI_IC_EXPAND, UI_IC_DROP,
                                               UI_IC_BOOKMARK, UI_IC_EXIT, UI_IC_MOUSE, UI_IC_FADE, UI_IC_MOON,
                                               UI_IC_DROP, UI_IC_EXPAND, UI_IC_GEAR, UI_IC_DROP };
        double hv;
        int nudge;

        i = it[k].row;
        cy = ui_pg_cy(&view, &it[k]);
        if (cy + it[k].h / 2 < view.y || cy - it[k].h / 2 > view.y + view.h)
            continue;                           /* scrolled out of sight */
        if (i == UI_ROW_PICKER) {
            SDL_Rect q;

            q.x = view.x + ui_pr_mg;
            q.y = cy - it[k].h / 2;
            q.w = view.w - 2 * ui_pr_mg;
            q.h = it[k].h;
            ui_cp_draw(&q);
            continue;
        }
        hv = ui_pref_hv[i];
        hv = hv * hv * (3.0 - 2.0 * hv);
        nudge = (int)(UI_PREF_NUDGE * hv + 0.5);        /* the icon and the name move a little from the left margin */
        ui_icon(pic[i], view.x + ui_pr_mg + nudge, cy, av_clip(ui_pr_px, 14, 22), 245, 245, 245, i == ui_prefs_hover ? 255 : 170);
        ui_label(view.x + ui_pr_mg + UI_PREF_ICW + nudge, cy, ui_pref_title(i), ui_pr_px, 245, 245, 245,
                 i == ui_prefs_hover ? 255 : 210);
        if (ui_pref_slider(i)) {                /* v46 */
            ui_sl_draw(&view, i, cy);
            continue;
        }
        {                                       /* the choices: all showing; the one under the mouse grows from its centre */
            SDL_Rect r[10];
            const char *names[10];
            char store[10][20];
            int n2, cc, sel, px, hot, scr = ui_pref_scrolls(i);

            n2 = ui_pref_layout(i, &view, cy, r, names, store, &sel, &px);
            if (scr) {                          /* v83: a scrolling choice row */
                ui_pref_scr_tick(i, dt, sel, r);
                n2 = ui_pref_layout(i, &view, cy, r, names, store, &sel, &px);      /* again, at the place it has now */
                if (ui_pl_over) {
                    SDL_Rect cv = ui_pl_view, cl;

                    if (ui_pref_sr[i].off > 0.5)   /* the arrow hints: there is more on that side */
                        ui_icon(UI_IC_CHEV_L, ui_pl_view.x - UI_ARR_W, cy, 16, 255, 255, 255, 255);
                    if (ui_pref_sr[i].off < ui_pl_total - ui_pl_view.w - 0.5)
                        ui_icon(UI_IC_CHEV_R, ui_pl_view.x + ui_pl_view.w, cy, 16, 255, 255, 255, 255);
                    cv.y = cy - ui_pr_row / 2;
                    cv.h = ui_pr_row;
                    if (SDL_IntersectRect(&cv, &view, &cl))
                        SDL_RenderSetClipRect(renderer, &cl);       /* the choices are cut at the arrows */
                }
            }
            for (cc = 0; cc < n2; cc++) {
                int mv = 0, cx = r[cc].x + r[cc].w / 2;
                double pe, sc, vis = 1.0;

                hot = i == ui_prefs_hover && ui_prefs_mx >= r[cc].x && ui_prefs_mx < r[cc].x + r[cc].w &&
                      ui_prefs_my >= r[cc].y && ui_prefs_my < r[cc].y + r[cc].h &&
                      (!scr || !ui_pl_over || (ui_prefs_mx >= ui_pl_view.x && ui_prefs_mx < ui_pl_view.x + ui_pl_view.w));
                pe = ui_pop_step(&ui_pref_pop[i][cc], hot, dt, &mv);
                if (scr && ui_pl_over) {        /* a choice that is cut at an arrow fades out as it goes */
                    int lx = FFMAX(r[cc].x, ui_pl_view.x), rx = FFMIN(r[cc].x + r[cc].w, ui_pl_view.x + ui_pl_view.w);

                    vis = av_clipd((double)(rx - lx) / FFMAX(r[cc].w, 1), 0.0, 1.0);
                }
                if (mv)
                    ui_prefs_anim = 1;
                sc = 1.0 + 0.15 * pe + 0.10 * sin(pe * 3.14159265);     /* a little too big on the way, then it settles */
                if (cc == sel)                  /* the choice that is on: in the bar color */
                    ui_label_cs(cx, cy, names[cc], px, av_clip(cfg_bar_r + 40 + (int)(30 * pe), 0, 255),
                                av_clip(cfg_bar_g + 40 + (int)(30 * pe), 0, 255), av_clip(cfg_bar_b + 40 + (int)(30 * pe), 0, 255),
                                (int)(255 * vis), sc);
                else
                    ui_label_cs(cx, cy, names[cc], px, 215 + (int)(40 * pe), 215 + (int)(40 * pe), 215 + (int)(40 * pe),
                                (int)((165 + 90 * pe) * vis), sc);
            }
            if (scr)
                SDL_RenderSetClipRect(renderer, &view);
        }
    }
    SDL_RenderSetClipRect(renderer, NULL);
    if (ui_ps_q[0] && n == 0) {                 /* v83: nothing matches */
        ui_label_c(view.x + view.w / 2, view.y + 70, "No settings match", 20, 245, 245, 245, 210);
        ui_label_c(view.x + view.w / 2, view.y + 100, "Try another word, or press the x", 15, 245, 245, 245, 130);
    }
    if (ui_pg_max > 0) {                        /* a thin scroll bar at the right edge of the page */
        SDL_Rect tr, th;

        tr.x = view.x + view.w - 6;
        tr.y = view.y + 4;
        tr.w = 3;
        tr.h = view.h - 8;
        th = tr;
        th.h = FFMAX(tr.h * view.h / FFMAX(total, 1), 20);
        th.y = tr.y + (int)((tr.h - th.h) * (ui_pg_off / ui_pg_max) + 0.5);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 30);
        ui_pill(&tr);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 120);
        ui_pill(&th);
    }
    if (UI_PREF_FOOT >= 30)
        ui_label(p.x + ui_pr_mg, p.y + p.h - UI_PREF_FOOT / 2, "Type to search. Click a choice, scroll sideways for more. Drag the sliders. Esc closes.",
             15, 170, 170, 170, 255);
}

/* Mouse events while the panel is open. It uses every mouse event. */
static int ui_prefs_mouse(VideoState *is, SDL_Event *ev)
{
    SDL_Rect p, view;
    UiPgItem it[16];
    int ww, wh, x, y, row = -1, cat, n, total, k, cy = 0;

    SDL_GetWindowSize(window, &ww, &wh);
    p = ui_prefs_rect(ww, wh);
    view = ui_pg_view(&p);
    x = (ev->type == SDL_MOUSEMOTION) ? ev->motion.x : ev->button.x;
    y = (ev->type == SDL_MOUSEMOTION) ? ev->motion.y : ev->button.y;
    n = ui_pg_build(&view, it, 16, &total);
    if (x >= view.x && x < view.x + view.w && y >= view.y && y < view.y + view.h)
        for (k = 0; k < n; k++)
            if (y >= ui_pg_cy(&view, &it[k]) - it[k].h / 2 && y < ui_pg_cy(&view, &it[k]) - it[k].h / 2 + it[k].h) {
                row = it[k].row;
                cy = ui_pg_cy(&view, &it[k]);
                break;
            }
    cat = ui_cat_at(&p, x, y);
    ui_wake();
    ui_prefs_mx = x;
    ui_prefs_my = y;

    if (ev->type == SDL_MOUSEMOTION) {
        ui_prefs_hover = row;
        ui_prefs_cat_hover = cat;
    } else if (ev->type == SDL_MOUSEBUTTONDOWN) {
        if (ev->button.button != SDL_BUTTON_LEFT || x < p.x || x >= p.x + p.w ||
            y < p.y || y >= p.y + p.h) {
            ui_cp_blur();
            ui_prefs_open = 0;                  /* right-click or a click outside closes it */
        } else if (ui_ps_click(&p, x, y)) {
            ui_cp_blur();                       /* v83: the search box or its x took the click */
        } else if (cat >= 0) {
            ui_cp_blur();
            if (ui_ps_q[0])
                ui_ps_close();                  /* v83: a category puts the search away */
            if (cat != ui_prefs_cat) {          /* another category: its page starts at the top */
                ui_prefs_cat = cat;
                ui_pg_off = ui_pg_tgt = 0.0;
                ui_prefs_hover = -1;
            }
        } else if (row == UI_ROW_PICKER) {
            SDL_Rect q;

            if (ui_pg_picker_rect(&q))
                ui_cp_mouse(&q, x, y);
        } else {
            ui_cp_blur();
            if (row >= 0 && ui_pref_slider(row)) {
                if (ui_sl_hit(&view, row, x)) { /* v46: the slider takes the mouse until the button is let go */
                    ui_pref_drag = row;
                    SDL_CaptureMouse(SDL_TRUE);
                    ui_sl_drag_to(&view, row, x);
                }
            } else if (row >= 0) {
                int a = ui_pref_arrow_at(row, &view, cy, x, y);

                if (a) {                        /* v83: an arrow hint of a scrolling row: one page on that side */
                    ui_sr_scroll(&ui_pref_sr[row], a * FFMAX(ui_pl_view.w * 0.8, 40.0));
                } else {
                    int c = ui_pref_chip_at(row, &view, cy, x, y);

                    if (c >= 0)
                        ui_pref_choose(row, c); /* one of the choices of the row */
                }
            }
        }
    }
    if (is)
        is->force_refresh = 1;
    return 1;
}

/* v46: while the panel is open, the wheel, a two finger swipe and the arrow keys move the slider the mouse is on, and a drag that
   goes outside the panel goes on. v83: a scrolling choice row takes the wheel and the Left/Right keys when the mouse is on it, the
   page scrolls with the wheel when it is taller than the room, and the hex field of the picker takes the keys and the typing while
   it has the focus. Returns 1 if the event was used. */
static int ui_prefs_event(VideoState *is, SDL_Event *ev)
{
    static double acc = 0.0;
    int r = ui_prefs_hover;
    SDL_Rect p, view;
    int ww, wh;

    if (!ui_prefs_open) {
        ui_pref_drag = -1;
        ui_cp_drag = 0;
        return 0;
    }
    SDL_GetWindowSize(window, &ww, &wh);
    p = ui_prefs_rect(ww, wh);
    view = ui_pg_view(&p);
    if (ui_cp_focus && (ev->type == SDL_TEXTINPUT || ev->type == SDL_KEYDOWN)) {
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return ui_cp_hex_event(ev);
    }
    if (ev->type == SDL_TEXTINPUT && (ui_ps_focus || isalnum((unsigned char)ev->text.text[0]))) {
        ui_ps_focus = 1;                        /* v83: typing starts the search */
        ui_ps_add(ev->text.text);
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (ev->type == SDL_KEYDOWN) {              /* v83: the keys of the search */
        SDL_Keycode sk = ev->key.keysym.sym;
        int mod = ev->key.keysym.mod, plain = !(mod & (KMOD_CTRL | KMOD_ALT | KMOD_GUI)), used = 0;

        if (ui_ps_focus) {
            used = 1;                           /* the box has the keys: no shortcut fires while typing */
            if (sk == SDLK_ESCAPE) {
                ui_ps_close();
            } else if (sk == SDLK_BACKSPACE) {
                ui_ps_back();
            } else if (sk == SDLK_RETURN || sk == SDLK_KP_ENTER) {
                ui_ps_focus = 0;                /* what was typed stays; the keys are free again */
            } else if (sk == SDLK_v && (mod & KMOD_CTRL)) {
                char *clip = SDL_GetClipboardText();

                if (clip) {
                    ui_ps_add(clip);
                    SDL_free(clip);
                }
            } else if (sk == SDLK_UP || sk == SDLK_DOWN || sk == SDLK_PAGEUP || sk == SDLK_PAGEDOWN) {
                used = 0;                       /* these scroll the page, below */
            }
        } else if (ui_ps_q[0] && sk == SDLK_ESCAPE) {
            ui_ps_close();                      /* Esc puts the search away first; the next one closes the panel */
            used = 1;
        } else if (sk == SDLK_f && (mod & KMOD_CTRL)) {
            ui_ps_focus = 1;
            used = 1;
        } else if (plain && ((sk >= SDLK_a && sk <= SDLK_z) || (sk >= SDLK_0 && sk <= SDLK_9))) {
            used = 1;                           /* a letter is typed text (it follows as text): not a shortcut */
        }
        if (used) {
            ui_wake();
            if (is)
                is->force_refresh = 1;
            return 1;
        }
    }
    if (ev->type == SDL_MOUSEMOTION && ui_cp_drag) {
        SDL_Rect q;

        if (ui_pg_picker_rect(&q)) {
            UiCpGeom G;

            ui_cp_geom(&q, &G);
            ui_cp_drag_to(&G, ev->motion.x, ev->motion.y);
        }
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (ev->type == SDL_MOUSEBUTTONUP && ui_cp_drag) {
        ui_cp_drag = 0;
        SDL_CaptureMouse(SDL_FALSE);
        ui_cp_commit();
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (ev->type == SDL_MOUSEMOTION && ui_pref_drag >= 0) {
        ui_sl_drag_to(&view, ui_pref_drag, ev->motion.x);
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (ev->type == SDL_MOUSEBUTTONUP && ui_pref_drag >= 0) {
        ui_pref_drag = -1;
        SDL_CaptureMouse(SDL_FALSE);
        settings_save();
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (ev->type == SDL_MOUSEWHEEL) {
        double ay = ev->wheel.preciseY, ax = ev->wheel.preciseX;
        int steps;

        if (ev->wheel.direction == SDL_MOUSEWHEEL_FLIPPED) {
            ay = -ay;
            ax = -ax;
        }
        if (r >= 0 && ui_pref_scrolls(r)) {
            ui_sr_scroll(&ui_pref_sr[r], fabs(ax) > fabs(ay) ? ax * 52.0 : -ay * 52.0);     /* sideways, by a swipe or by the wheel */
        } else if (r >= 0 && ui_pref_slider(r) && ui_pg_max <= 0) {
            if (ay * acc < 0.0)
                acc = 0.0;
            acc += ay;
            steps = (int)acc;
            if (steps) {
                acc -= steps;
                ui_sl_nudge(r, steps > 0 ? -1 : 1);     /* the same way round as the volume swipe: up = more */
            }
        } else if (ui_pg_max > 0) {
            ui_pg_tgt = av_clipd(ui_pg_tgt - ay * 48.0, 0.0, (double)ui_pg_max);     /* the page scrolls (a slider keeps the wheel only when the page fits) */
        }
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return 1;                               /* the panel is up: nothing else uses the wheel */
    }
    if (ev->type == SDL_KEYDOWN) {
        SDL_Keycode k = ev->key.keysym.sym;

        if (r >= 0 && ui_pref_slider(r)) {
            int dir = (k == SDLK_UP || k == SDLK_RIGHT || k == SDLK_PAGEUP) ? 1 : (k == SDLK_DOWN || k == SDLK_LEFT || k == SDLK_PAGEDOWN) ? -1 : 0;

            if (dir) {
                int n = (k == SDLK_PAGEUP || k == SDLK_PAGEDOWN) ? 4 : 1;

                while (n--)
                    ui_sl_nudge(r, dir);
                ui_wake();
                if (is)
                    is->force_refresh = 1;
                return 1;
            }
        } else if (r >= 0 && ui_pref_scrolls(r) && (k == SDLK_LEFT || k == SDLK_RIGHT)) {
            ui_sr_scroll(&ui_pref_sr[r], k == SDLK_RIGHT ? 80.0 : -80.0);
            ui_wake();
            if (is)
                is->force_refresh = 1;
            return 1;
        } else if (ui_pg_max > 0 && (k == SDLK_UP || k == SDLK_DOWN || k == SDLK_PAGEUP || k == SDLK_PAGEDOWN)) {
            ui_pg_tgt = av_clipd(ui_pg_tgt + ((k == SDLK_DOWN) ? 48.0 : (k == SDLK_UP) ? -48.0 : (k == SDLK_PAGEDOWN) ? 192.0 : -192.0),
                                 0.0, (double)ui_pg_max);
            ui_wake();
            if (is)
                is->force_refresh = 1;
            return 1;
        }
    }
    return 0;
}

''', kind="between")


edit("solid: the bottom bar is plain too",
     r'''    ui_liquid(t, 0, 8, 10, 14, 75 + cfg_tint, 0);''',
     r'''    if (cfg_solid) {                            /* v83: Solid: a plain dark fill in a shade of the panel color (white text stays readable) */
        int fr, fg, fb;

        ui_solid_fill(&fr, &fg, &fb);
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        SDL_SetRenderDrawColor(renderer, fr * 40 / 100, fg * 40 / 100, fb * 40 / 100, 240);
        SDL_RenderFillRect(renderer, t);
    } else {
        ui_liquid(t, 0, 8, 10, 14, 75 + cfg_tint, 0);
    }''')

edit("solid: the menu card text",
     r'''    ui_ink_dark = 0;                            /* white text on the card */''',
     r'''    ui_ink_dark = ui_idle ? 0 : ui_solid_ink(); /* white text on the card (v83: dark on a light Solid card) */''')

edit("solid: the view menu does not leak its ink",
     r'''    ui_tv_moving = 1;
}

static void ui_tvp_pick(VideoState *is, int idx)''',
     r'''    ui_tv_moving = 1;
    ui_ink_dark = 0;                            /* v83: a light Solid card must not turn the text drawn after it dark */
}

static void ui_tvp_pick(VideoState *is, int idx)''')

edit("solid: the tile menu does not leak its ink",
     r'''    ui_tv_moving = 1;
}

static void ui_tvc_do(VideoState *is, int act)''',
     r'''    ui_tv_moving = 1;
    ui_ink_dark = 0;                            /* v83: as above */
}

static void ui_tvc_do(VideoState *is, int act)''')

# ============================================================================================
# apply
# ============================================================================================
done = 0
for name, kind, a, b, c in edits:
    if kind == "edit":
        n = src.count(a)
        if n != 1:
            print("FAILED: %s: expected 1 match, found %d for:\n%s" % (name, n, a[:200]))
            sys.exit(1)
        src = src.replace(a, b)
    elif kind == "after_line":
        lines = src.split("\n")
        hits = [i for i, l in enumerate(lines) if a in l]
        if len(hits) != 1:
            print("FAILED: %s: expected 1 line, found %d for:\n%s" % (name, len(hits), a[:200]))
            sys.exit(1)
        lines.insert(hits[0] + 1, b)
        src = "\n".join(lines)
    else:
        i = src.count(a)
        j = src.count(b)
        if i != 1 or j != 1:
            print("FAILED: %s: start found %d times, end found %d times" % (name, i, j))
            sys.exit(1)
        i = src.index(a)
        j = src.index(b)
        if j < i:
            print("FAILED: %s: the end comes before the start" % name)
            sys.exit(1)
        src = src[:i] + c + src[j:]
    done += 1
    print("ok: " + name)

open(path, "w", encoding="utf-8").write(src)
print("v83: %d edits applied" % done)
