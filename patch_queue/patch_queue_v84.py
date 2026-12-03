#!/usr/bin/env python3
"""patch_queue_v84.py -- ffplay-custom v84, on top of v83.

The control bar becomes a row of elements, and you arrange it yourself in Preferences (this is the v84 element refactor and the
v85 drag-and-drop editor of the plan, in one patch).

  1. Every control is an element: previous, play/pause, next, shuffle, repeat, elapsed time, remaining time, the seek bar,
     skip buttons (any number of seconds, back or forward), mute, the volume bar and the volume number. The bar is the list
     of them in a row: what is left of the seek bar is the left side, what is right of it the right side, and the seek bar
     takes the room that is left. One setting holds the order: bar_layout = prev,play,next,elapsed,seek,remaining,...
  2. The new elements are real: play/pause, the time counters, skip buttons (they seek like the arrow keys: the same exact or
     keyframe behaviour) and mute. The miniplayer uses the same bar; when a window is too narrow the least important elements
     drop out of the bar (skip buttons first, the volume number, shuffle, repeat, the time counters ...) so the seek bar keeps
     at least 70 px, and come back when the window grows.
  3. Preferences > Control bar: a live copy of the bar and a tray of the elements that are not on it. Drag a chip along the bar
     to move it, from the tray onto the bar to add it, off the bar to remove it (the seek bar can be moved, not removed); a
     click on a tray chip adds it at the end. "Skip buttons" has a stepper for the seconds of the next skip chips you drag.
     "Reset bar" brings back the default. The real bar changes while you drag.

New settings.conf line: bar_layout. The default layout has play/pause, both time counters and mute, so the bar looks different
after this patch until you change it.

Usage:  python3 patch_queue_v84.py [path/to/ffplay.c]
        (default: ~/build/ffmpeg-6.1.1/fftools/ffplay.c)
Every edit must match exactly once, or nothing is written. A second run changes nothing.
"""
import os
import sys

path = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/build/ffmpeg-6.1.1/fftools/ffplay.c")
src = open(path, encoding="utf-8").read()
MARK = "v84: the control bar is a row of elements"
if MARK in src:
    print("v84: already applied, nothing changed")
    sys.exit(0)

edits = []          # (name, kind, a, b, c)


def edit(name, old, new):
    edits.append((name, "edit", old, new, None))


def after_line(name, anchor, text):
    """Put text on new lines after the one line that contains anchor (which must match exactly one line)."""
    edits.append((name, "after_line", anchor, text, None))


def between(name, start, end, new):
    """Replace everything from start (included) up to end (not included). Both must match exactly once."""
    edits.append((name, "between", start, end, new))


# ============================================================================================
# 1. Settings: bar_layout, a category and a row for the editor
# ============================================================================================
after_line("setting: global",
           r'''static char    cfg_recent[128] = "";''',
           r'''/* v84: the control bar is a list of elements (see ui_bar_parse), kept as text: prev,play,next,elapsed,seek,remaining,skip-10,... */
#define UI_BAR_DEF "prev,play,next,elapsed,seek,remaining,shuffle,repeat,mute,vol,volnum"
static char    cfg_bar_layout[256] = UI_BAR_DEF;''')

edit("setting: category",
     r'''enum { SC_GENERAL, SC_APPEARANCE, SC_COLOURS, SC_N };      /* the categories of the Preferences page */
static const char *const ui_cat_name[SC_N] = { "General", "Appearance", "Colours" };''',
     r'''enum { SC_GENERAL, SC_APPEARANCE, SC_COLOURS, SC_BAR, SC_N };      /* the categories of the Preferences page */
static const char *const ui_cat_name[SC_N] = { "General", "Appearance", "Colours", "Control bar" };''')

edit("setting: table",
     r'''    { "recent_colors", ST_STR, cfg_recent, 0, 0, 0, sizeof(cfg_recent),
      "Colors used in the colour picker lately (hex, newest first)" },''',
     r'''    { "recent_colors", ST_STR, cfg_recent, 0, 0, 0, sizeof(cfg_recent),
      "Colors used in the colour picker lately (hex, newest first)" },
    { "bar_layout", ST_STR, cfg_bar_layout, 0, 0, 0, sizeof(cfg_bar_layout),
      "The control bar, left to right: prev, play, next, shuffle, repeat, elapsed, remaining, seek, skip-10 (any seconds, - or +), mute, vol, volnum. Empty = the default",
      "Control bar", SC_BAR, 13 },''')

edit("rows: count",
     r'''#define UI_PREF_ROWS 13                 /* the row numbers the code knows (7 and 8, Crossfade and Sleep timer, live in the queue menu now; v83: 11 = Interface style, 12 = the colour picker) */''',
     r'''#define UI_PREF_ROWS 14                 /* the row numbers the code knows (7 and 8, Crossfade and Sleep timer, live in the queue menu now; v83: 11 = Interface style, 12 = the colour picker; v84: 13 = the control bar editor) */
#define UI_ROW_BAR 13                   /* v84: the row that is the control bar editor */
static int ui_be_height(int qw);''')

edit("rows: names",
     r'''"Crossfade", "Sleep timer", "Glass tint", "Roundness", "Interface style", "Colour picker"
};''',
     r'''"Crossfade", "Sleep timer", "Glass tint", "Roundness", "Interface style", "Colour picker", "Control bar"
};''')

edit("rows: choices guard",
     r'''    if (ui_pref_slider(row) || row == UI_ROW_PICKER)
        return 0;                               /* v46: a slider has no list (v83: nor has the colour picker) */''',
     r'''    if (ui_pref_slider(row) || row == UI_ROW_PICKER || row == UI_ROW_BAR)
        return 0;                               /* v46: a slider has no list (v83: nor has the colour picker; v84: nor the bar editor) */''')

edit("rows: chip_at guard",
     r'''    if (row < 0 || row >= UI_PREF_ROWS || ui_pref_slider(row) || row == UI_ROW_PICKER)''',
     r'''    if (row < 0 || row >= UI_PREF_ROWS || ui_pref_slider(row) || row == UI_ROW_PICKER || row == UI_ROW_BAR)''')

edit("rows: height",
     r'''        it[n].h = s->row == UI_ROW_PICKER ? ui_cp_height(view->w - 2 * ui_pr_mg) : UI_PREF_ROW;''',
     r'''        it[n].h = s->row == UI_ROW_PICKER ? ui_cp_height(view->w - 2 * ui_pr_mg) :
                  s->row == UI_ROW_BAR ? ui_be_height(view->w - 2 * ui_pr_mg) : UI_PREF_ROW;''')

# ============================================================================================
# 2. The element engine: types, the layout, the bar's rectangles
# ============================================================================================
between("engine: ui_layout",
        r'''static void ui_layout(VideoState *is, SDL_Rect *sk, SDL_Rect *vo)
{''',
        r'''static void ui_text(int x, int y, const char *s)''',
        r'''/* v84: the control bar is a row of elements ----------------------------------------------------------------------------------
   An element has a type (and, for a skip button, the seconds: negative = back). The bar is the list of them in the order of
   cfg_bar_layout. The seek bar is always in it; what is before it is the left side, what is after it the right side. */
enum { UB_PREV, UB_PLAY, UB_NEXT, UB_SHUFFLE, UB_REPEAT, UB_ELAPSED, UB_REMAIN, UB_SEEK, UB_SKIP, UB_MUTE, UB_VOL, UB_VOLNUM, UB_N };
#define UI_BAR_MAXEL 24
typedef struct { int type, arg; } UiBarEl;
typedef struct { UiBarEl el; SDL_Rect r; int shown; } UiBarPl;     /* an element placed on the bar: r.x and r.w only (the bar is one line); shown = 0 if the window is too narrow for it */
static int ui_bar_place(VideoState *is, int x0, int x1, UiBarPl *pl);

/* Where the seek bar and the volume bar are (the volume bar has w = 0 and is far off to the left if it is not on the bar) */
static void ui_layout(VideoState *is, SDL_Rect *sk, SDL_Rect *vo)
{
    /* A flat strip along the bottom edge: the middle of the bars is 15 px above the bottom, the middle of the glass */
    int bottom_offset = 12;
    int bar_h = 6;
    int x0 = ui_sf_lift_px ? ui_sf_box.x : 0;                           /* v58: the bars sit in the large tile of the Stripfilm view */
    int x1 = ui_sf_lift_px ? ui_sf_box.x + ui_sf_box.w : is->width;
    int ty = (ui_sf_lift_px ? ui_sf_box.y + ui_sf_box.h : is->height) - bottom_offset - bar_h;
    UiBarPl pl[UI_BAR_MAXEL];
    int n = ui_bar_place(is, x0, x1, pl), i;

    sk->x = x0 + 48;
    sk->w = 20;
    vo->x = -1000;
    vo->w = 0;
    for (i = 0; i < n; i++) {
        if (!pl[i].shown)
            continue;
        if (pl[i].el.type == UB_SEEK) {
            sk->x = pl[i].r.x;
            sk->w = pl[i].r.w;
        } else if (pl[i].el.type == UB_VOL) {
            vo->x = pl[i].r.x;
            vo->w = pl[i].r.w;
        }
    }
    sk->y = vo->y = ty;
    sk->h = vo->h = bar_h;
}

''')

between("engine: parse, place",
        r'''static void ui_seek_bar(VideoState *is, SDL_Rect *sk, double frac)
{''',
        r'''    double dur = is->ic->duration / (double)AV_TIME_BASE, f;
    int xs[130], n = 1, i, gap = 4, fx, hx = -1, ax, bx, x;''',
        r'''/* the words of the setting */
static const char *const ui_bar_tok[UB_N] = { "prev", "play", "next", "shuffle", "repeat", "elapsed", "remaining", "seek", "skip", "mute", "vol", "volnum" };

static void ui_bar_skip_label(int arg, char *out, size_t n)         /* "-10s", "+30s", "+5m" */
{
    if (arg % 60 == 0)
        snprintf(out, n, "%+dm", arg / 60);
    else
        snprintf(out, n, "%+ds", arg);
}

/* The text of the setting as a list of elements: unknown words are skipped, an element that is not a skip button comes once, and
   the seek bar is always there (put before the first element of the right side if the text has none). An empty text is the default. */
static int ui_bar_parse(const char *s, UiBarEl *out)
{
    char buf[sizeof(cfg_bar_layout)], *tok, *sv = NULL;
    int n = 0, used = 0, t, i, at;

    snprintf(buf, sizeof(buf), "%s", s);
    for (tok = strtok_r(buf, ", ", &sv); tok && n < UI_BAR_MAXEL - 2; tok = strtok_r(NULL, ", ", &sv)) {
        for (t = 0; t < UB_N; t++) {
            if (t == UB_SKIP) {
                int a = !strncmp(tok, "skip", 4) ? atoi(tok + 4) : 0;

                if (a && abs(a) <= 3600) {
                    out[n].type = UB_SKIP;
                    out[n++].arg = a;
                    break;
                }
            } else if (!strcmp(tok, ui_bar_tok[t]) && !(used & (1 << t))) {
                used |= 1 << t;
                out[n].type = t;
                out[n++].arg = 0;
                break;
            }
        }
    }
    if (!n)
        return ui_bar_parse(UI_BAR_DEF, out);
    if (!(used & (1 << UB_SEEK))) {
        for (at = n, i = 0; i < n; i++)
            if (out[i].type == UB_REMAIN || out[i].type == UB_SHUFFLE || out[i].type == UB_REPEAT || out[i].type == UB_MUTE ||
                out[i].type == UB_VOL || out[i].type == UB_VOLNUM) {
                at = i;
                break;
            }
        memmove(&out[at + 1], &out[at], (n - at) * sizeof(out[0]));
        out[at].type = UB_SEEK;
        out[at].arg = 0;
        n++;
    }
    return n;
}

static void ui_bar_format(const UiBarEl *el, int n, char *out, size_t size)
{
    size_t len = 0;
    int i;

    out[0] = 0;
    for (i = 0; i < n && len + 12 < size; i++) {
        if (el[i].type == UB_SKIP)
            len += snprintf(out + len, size - len, "%sskip%+d", i ? "," : "", el[i].arg);
        else
            len += snprintf(out + len, size - len, "%s%s", i ? "," : "", ui_bar_tok[el[i].type]);
    }
}

/* The elements of the bar now (parsed again only when the setting changes) */
static const UiBarEl *ui_bar_els(int *n)
{
    static char key[sizeof(cfg_bar_layout)] = "\1";
    static UiBarEl el[UI_BAR_MAXEL];
    static int cnt = 0;

    if (strcmp(key, cfg_bar_layout)) {
        snprintf(key, sizeof(key), "%s", cfg_bar_layout);
        cnt = ui_bar_parse(cfg_bar_layout, el);
    }
    *n = cnt;
    return el;
}

static void ui_bar_clock(double t, int hours, char *out, size_t n)
{
    int s = (int)av_clipd(t, 0.0, 359999.0);

    if (hours || s >= 3600)
        snprintf(out, n, "%d:%02d:%02d", s / 3600, s / 60 % 60, s % 60);
    else
        snprintf(out, n, "%d:%02d", s / 60, s % 60);
}

static int ui_bar_w(const UiBarEl *e, int hours)       /* how wide an element wants to be (the seek bar: the rest) */
{
    char b[24];

    switch (e->type) {
    case UB_PREV:
    case UB_NEXT:    return 26;
    case UB_PLAY:    return 30;
    case UB_SHUFFLE:
    case UB_REPEAT:
    case UB_MUTE:    return 28;
    case UB_ELAPSED:
    case UB_REMAIN:  return ui_text_width(hours ? "-0:00:00" : "-00:00", 14) + 2;
    case UB_SKIP:    ui_bar_skip_label(e->arg, b, sizeof(b)); return ui_text_width(b, 14) + 18;
    case UB_VOL:     return 90;
    case UB_VOLNUM:  return ui_text_width("128", 15) + 2;
    default:         return 0;
    }
}

/* Put the elements on the bar from x0 to x1. If the seek bar would get less than 70 px, elements drop out (the least important
   first) until it does. Returns how many elements there are (shown or not). */
static int ui_bar_place(VideoState *is, int x0, int x1, UiBarPl *pl)
{
    static const int drop[11] = { UB_SKIP, UB_VOLNUM, UB_SHUFFLE, UB_REPEAT, UB_REMAIN, UB_ELAPSED, UB_MUTE, UB_NEXT, UB_PREV, UB_VOL, UB_PLAY };
    const UiBarEl *el;
    int n, i, d, k, w[UI_BAR_MAXEL], shown, fixed, room = 0, seek_i = -1, x, hours, gap = 12, mg = 24;

    el = ui_bar_els(&n);
    hours = is && is->ic && is->ic->duration >= 3600LL * AV_TIME_BASE;
    for (i = 0; i < n; i++) {
        pl[i].el = el[i];
        pl[i].shown = 1;
        w[i] = ui_bar_w(&el[i], hours);
        if (el[i].type == UB_SEEK)
            seek_i = i;
    }
    for (;;) {
        shown = 0;
        fixed = 0;
        for (i = 0; i < n; i++)
            if (pl[i].shown) {
                shown++;
                if (i != seek_i)
                    fixed += w[i];
            }
        room = (x1 - x0) - 2 * mg - fixed - (shown - 1) * gap;
        if (room >= 70)
            break;
        for (d = 0, i = -1; d < 11 && i < 0; d++)
            for (k = n - 1; k >= 0; k--)
                if (pl[k].shown && pl[k].el.type == drop[d]) {
                    i = k;
                    break;
                }
        if (i < 0)
            break;
        pl[i].shown = 0;
    }
    room = FFMAX(room, 20);
    x = x0 + mg;
    for (i = 0; i < n; i++) {
        pl[i].r.x = x;
        pl[i].r.w = i == seek_i ? room : w[i];
        pl[i].r.y = 0;
        pl[i].r.h = 0;
        if (pl[i].shown)
            x += pl[i].r.w + gap;
    }
    return n;
}

static int ui_bar_hot(const SDL_Rect *r)       /* is the mouse over this element of the bar? */
{
    return ui_hover && ui_hover_x >= r->x - 6 && ui_hover_x <= r->x + r->w + 6;
}

static void ui_seek_bar(VideoState *is, SDL_Rect *sk, double frac)
{
''')

# ============================================================================================
# 3. Drawing and clicking the elements
# ============================================================================================
edit("draw: prototype",
     r'''static void ui_ctrl_draw(VideoState *is, const SDL_Rect *sk);''',
     r'''static void ui_ctrl_draw(VideoState *is, const SDL_Rect *sk, double frac, double vfrac);''')

edit("draw: ui_draw vars",
     r'''    double frac = 0.0, vfrac;
    char buf[8];
''',
     r'''    double frac = 0.0, vfrac;
''')

edit("draw: ui_draw bars",
     r'''    ui_seek_bar(is, &sk, frac);
    ui_ctrl_draw(is, &sk);
    {                                           /* v82: the volume bar has its own color */
        int vr, vg, vb;

        ui_col_pick(cfg_volc, &vr, &vg, &vb);
        ui_bar_c(&vo, vfrac, vr, vg, vb);
    }

    snprintf(buf, sizeof(buf), "%d", is->muted ? 0 : is->audio_volume);
    /* soft shadow first, then the number */
    if (ui_shadows_on)
        ui_label(vo.x + vo.w + 11, vo.y + vo.h / 2 + 1, buf, 15, 0, 0, 0, 150);
    ui_label(vo.x + vo.w + 10, vo.y + vo.h / 2, buf, 15, 235, 235, 235, 230);
    ui_seek_tooltip(is, &sk);''',
     r'''    ui_seek_bar(is, &sk, frac);
    ui_ctrl_draw(is, &sk, frac, vfrac);         /* v84: every other element of the bar, the volume bar and its number among them */
    ui_seek_tooltip(is, &sk);''')

between("draw: elements and clicks",
        r'''/* The buttons on the seek bar's row: previous at the left end; next, shuffle and repeat at the right end */''',
        r'''static void video_display(VideoState *is)''',
        r'''/* v84: every element of the bar except the seek bar, which ui_seek_bar draws (frac = where the playing is, 0 to 1) */
static void ui_ctrl_draw(VideoState *is, const SDL_Rect *sk, double frac, double vfrac)
{
    UiBarPl pl[UI_BAR_MAXEL];
    int n, i, cy = sk->y + sk->h / 2, x0 = ui_sf_lift_px ? ui_sf_box.x : 0, x1 = ui_sf_lift_px ? ui_sf_box.x + ui_sf_box.w : is->width;
    double dur = is->ic && is->ic->duration > 0 ? is->ic->duration / (double)AV_TIME_BASE : 0.0;
    int hours = dur >= 3600.0;

    n = ui_bar_place(is, x0, x1, pl);
    for (i = 0; i < n; i++) {
        const SDL_Rect *r = &pl[i].r;
        int c = r->x + r->w / 2, hot = ui_bar_hot(r), a = hot ? 255 : 215;
        char text[32];
        SDL_Rect stop;

        if (!pl[i].shown)
            continue;
        SDL_SetRenderDrawColor(renderer, 235, 235, 235, a);
        switch (pl[i].el.type) {
        case UB_PREV:                           /* the bar, then the arrowhead */
            stop.x = c - 8;
            stop.y = cy - 6;
            stop.w = 2;
            stop.h = 12;
            SDL_RenderFillRect(renderer, &stop);
            ui_tri(c - 4, cy, 9, 12, -1);
            break;
        case UB_NEXT:                           /* the arrowhead, then the bar */
            ui_tri(c - 6, cy, 9, 12, 1);
            stop.x = c + 5;
            stop.y = cy - 6;
            stop.w = 2;
            stop.h = 12;
            SDL_RenderFillRect(renderer, &stop);
            break;
        case UB_PLAY:                           /* shows what a click does: pause while it plays, play while it is paused */
            if (is->paused) {
                ui_tri(c - 5, cy, 11, 14, 1);
            } else {
                stop.w = 4;
                stop.h = 14;
                stop.y = cy - 7;
                stop.x = c - 6;
                SDL_RenderFillRect(renderer, &stop);
                stop.x = c + 2;
                SDL_RenderFillRect(renderer, &stop);
            }
            break;
        case UB_SHUFFLE:
            if (q_shuffle)
                ui_shuffle_icon(c, cy, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255), av_clip(cfg_bar_b + 60, 0, 255), 255);
            else
                ui_shuffle_icon(c, cy, 235, 235, 235, hot ? 220 : 150);
            break;
        case UB_REPEAT:
            if (q_repeat)
                SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255), av_clip(cfg_bar_b + 60, 0, 255), 255);
            else
                SDL_SetRenderDrawColor(renderer, 235, 235, 235, hot ? 220 : 150);
            ui_q_line(c - 7, cy - 5, c + 7, cy - 5);        /* the repeat loop */
            ui_q_line(c - 7, cy + 5, c + 7, cy + 5);
            ui_q_line(c - 8, cy - 4, c - 8, cy + 4);
            ui_q_line(c + 8, cy - 4, c + 8, cy + 4);
            ui_tri(c + 2, cy - 5, 7, 8, 1);
            ui_tri(c - 9, cy + 5, 7, 8, -1);
            if (q_repeat == 2) {                /* a small 1 drawn with lines (no extra text size needed) */
                ui_q_line(c + 1, cy - 3, c + 1, cy + 3);
                ui_q_line(c - 1, cy - 2, c + 1, cy - 3);
            }
            break;
        case UB_ELAPSED:
            if (dur > 0.0)
                ui_bar_clock(frac * dur, hours, text, sizeof(text));
            else
                snprintf(text, sizeof(text), "--:--");
            ui_label(r->x, cy, text, 14, 235, 235, 235, 225);
            break;
        case UB_REMAIN:
            if (dur > 0.0) {
                ui_bar_clock((1.0 - frac) * dur, hours, text + 1, sizeof(text) - 1);
                text[0] = '-';
            } else {
                snprintf(text, sizeof(text), "--:--");
            }
            ui_label(r->x + r->w - ui_text_width(text, 14), cy, text, 14, 235, 235, 235, 225);
            break;
        case UB_SKIP: {
            SDL_Rect b = { r->x, cy - 11, r->w, 22 };

            SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 46 : 22);
            ui_pill(&b);
            ui_bar_skip_label(pl[i].el.arg, text, sizeof(text));
            ui_label_c(c, cy, text, 14, 235, 235, 235, hot ? 255 : 225);
            break;
        }
        case UB_MUTE:
            ui_icon(UI_IC_VOLUME, c - 9, cy, 18, 235, 235, 235, is->muted ? 110 : a);
            if (is->muted) {                    /* a slash through it */
                SDL_SetRenderDrawColor(renderer, 235, 235, 235, a);
                ui_q_line(c - 8, cy + 8, c + 8, cy - 8);
                ui_q_line(c - 8, cy + 9, c + 8, cy - 7);
            }
            break;
        case UB_VOL: {
            SDL_Rect vb = { r->x, sk->y, r->w, sk->h };
            int vr, vg, vb_;

            ui_col_pick(cfg_volc, &vr, &vg, &vb_);      /* v82: the volume bar has its own color */
            ui_bar_c(&vb, vfrac, vr, vg, vb_);
            break;
        }
        case UB_VOLNUM:
            snprintf(text, sizeof(text), "%d", is->muted ? 0 : is->audio_volume);
            if (ui_shadows_on)                  /* soft shadow first, then the number */
                ui_label_c(c + 1, cy + 1, text, 15, 0, 0, 0, 150);
            ui_label_c(c, cy, text, 15, 235, 235, 235, 230);
            break;
        default:
            break;
        }
    }
}

static void toggle_mute(VideoState *is);
static void ui_seek_relative(VideoState *is, double incr);

/* A click on an element that is a button. Returns 1 if it was one (the seek bar and the volume bar are dragged: ui_mouse). */
static int ui_ctrl_click(VideoState *is, int x)
{
    UiBarPl pl[UI_BAR_MAXEL];
    int n, i, x0 = ui_sf_lift_px ? ui_sf_box.x : 0, x1 = ui_sf_lift_px ? ui_sf_box.x + ui_sf_box.w : is->width;

    n = ui_bar_place(is, x0, x1, pl);
    for (i = 0; i < n; i++) {
        const SDL_Rect *r = &pl[i].r;

        if (!pl[i].shown || x < r->x - 6 || x > r->x + r->w + 6)
            continue;
        switch (pl[i].el.type) {
        case UB_PREV:
            q_step = -1;                        /* the main loop plays the item before this one */
            ui_end_current(is);
            break;
        case UB_NEXT:
            q_step = 1;
            ui_end_current(is);
            break;
        case UB_PLAY:
            toggle_pause(is);
            break;
        case UB_SHUFFLE:
            queue_set_shuffle(!q_shuffle);
            break;
        case UB_REPEAT:
            q_repeat = (q_repeat + 1) % 3;
            break;
        case UB_SKIP:
            ui_seek_relative(is, (double)pl[i].el.arg);     /* the same seek as the arrow keys */
            break;
        case UB_MUTE:
            toggle_mute(is);
            break;
        default:
            continue;                           /* the counters, the seek bar, the volume bar and its number are no buttons */
        }
        is->force_refresh = 1;
        return 1;
    }
    return 0;
}

''')

# ============================================================================================
# 4. The editor in Preferences > Control bar
# ============================================================================================
edit("editor: closed panel",
     r'''        ui_cp_focus = 0;
        ui_cp_drag = 0;
        ui_cp_last = -2;
        ui_ps_q[0] = 0;                         /* the search is put away with the panel */''',
     r'''        ui_cp_focus = 0;
        ui_cp_drag = 0;
        ui_cp_last = -2;
        ui_be_drag = 0;
        ui_ps_q[0] = 0;                         /* the search is put away with the panel */''')

edit("editor: icon",
     r'''UI_IC_DROP, UI_IC_EXPAND, UI_IC_GEAR, UI_IC_DROP };''',
     r'''UI_IC_DROP, UI_IC_EXPAND, UI_IC_GEAR, UI_IC_DROP, UI_IC_SKIP };''')

edit("editor: draw",
     r'''            ui_cp_draw(&q);
            continue;
        }''',
     r'''            ui_cp_draw(&q);
            continue;
        }
        if (i == UI_ROW_BAR) {                  /* v84: the control bar editor */
            SDL_Rect q;

            q.x = view.x + ui_pr_mg;
            q.y = cy - it[k].h / 2;
            q.w = view.w - 2 * ui_pr_mg;
            q.h = it[k].h;
            ui_be_draw(&q);
            if (ui_be_drag)
                ui_prefs_anim = 1;
            continue;
        }''')

edit("editor: mouse",
     r'''        } else if (row == UI_ROW_PICKER) {
            SDL_Rect q;

            if (ui_pg_picker_rect(&q))
                ui_cp_mouse(&q, x, y);''',
     r'''        } else if (row == UI_ROW_BAR) {
            SDL_Rect q;

            ui_cp_blur();
            if (ui_pg_bar_rect(&q))
                ui_be_mouse(&q, x, y);
        } else if (row == UI_ROW_PICKER) {
            SDL_Rect q;

            if (ui_pg_picker_rect(&q))
                ui_cp_mouse(&q, x, y);''')

edit("editor: events",
     r'''    if (ev->type == SDL_MOUSEMOTION && ui_cp_drag) {
        SDL_Rect q;
''',
     r'''    if (ui_be_drag && ev->type == SDL_MOUSEMOTION) {            /* v84: a chip of the bar editor follows the mouse */
        ui_be_mx = ev->motion.x;
        ui_be_my = ev->motion.y;
        ui_prefs_mx = ui_be_mx;
        ui_prefs_my = ui_be_my;
        if (FFABS(ui_be_mx - ui_be_x0) + FFABS(ui_be_my - ui_be_y0) > 4)
            ui_be_moved = 1;
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (ui_be_drag && ev->type == SDL_MOUSEBUTTONUP) {          /* ... and is dropped where the button is let go */
        SDL_Rect q;

        ui_be_drag = 0;
        SDL_CaptureMouse(SDL_FALSE);
        if (ui_pg_bar_rect(&q))
            ui_be_drop(&q);
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (ev->type == SDL_MOUSEMOTION && ui_cp_drag) {
        SDL_Rect q;
''')

between("editor: code",
        r'''static void ui_prefs_draw(void)
{''',
        r'''    SDL_Rect p, view;
    UiPgItem it[16];
    int ww, wh, i, k, cy, n, total, c;''',
        r'''/* ----- v84: the control bar editor: a live copy of the bar, a tray of what is not on it, drag and drop between them ----- */
static const char *const ui_be_name[UB_N] = { "Previous", "Play/Pause", "Next", "Shuffle", "Repeat", "Elapsed", "Remaining", "Seek bar",
                                              "Skip", "Mute", "Volume", "Volume %" };
static const int ui_be_steps[] = { 1, 2, 3, 5, 10, 15, 20, 30, 45, 60, 90, 120, 300 };   /* the seconds of the new skip chips */
static int ui_be_skip = 10;                     /* the seconds of the next skip chips taken from the tray */
static int ui_be_drag = 0;                      /* 1 = a chip is being dragged */
static int ui_be_from = -1;                     /* where it came from: its place on the bar, or -1 = the tray */
static UiBarEl ui_be_hold;                      /* what is dragged */
static int ui_be_x0 = 0, ui_be_y0 = 0, ui_be_mx = 0, ui_be_my = 0, ui_be_moved = 0;    /* where the button went down, where the mouse is, whether it has moved enough to be a drag */

typedef struct {
    SDL_Rect bar, tray, minus, plus, num, reset;
    SDL_Rect bc[UI_BAR_MAXEL];                  /* the chips on the bar */
    int nb;
    SDL_Rect tc[14];                            /* the chips in the tray */
    UiBarEl te[14];
    int nt;
    int tray_label_y, step_label_x, step_cy;
} UiBeGeom;

static void ui_be_label(const UiBarEl *e, char *out, size_t n)
{
    if (e->type == UB_SKIP)
        ui_bar_skip_label(e->arg, out, n);
    else
        snprintf(out, n, "%s", ui_be_name[e->type]);
}

/* A chip: style 0 = on the bar, 1 = the seek bar, 2 = in the tray, 3 = being dragged */
static void ui_be_chip(const SDL_Rect *r, const char *lab, int style, int hot, int alpha)
{
    int a = style == 2 ? (hot ? 46 : 26) : style == 1 ? 110 : style == 3 ? 160 : (hot ? 85 : 60);

    if (style == 2)
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, a * alpha / 255);
    else
        SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, a * alpha / 255);
    ui_pill(r);
    ui_label_c(r->x + r->w / 2, r->y + r->h / 2, lab, 14, 245, 245, 245, alpha);
}

/* the text an element shows in the editor (NULL = it is drawn as a picture) */
static const char *ui_be_face(const UiBarEl *e, char *buf, size_t n)
{
    switch (e->type) {
    case UB_ELAPSED: return "0:00";
    case UB_REMAIN:  return "-0:00";
    case UB_VOLNUM:  return "128";
    case UB_SKIP:    ui_bar_skip_label(e->arg, buf, n); return buf;
    default:         return NULL;
    }
}

static int ui_be_chip_w(const UiBarEl *e, int tight)
{
    char buf[24];
    const char *t = ui_be_face(e, buf, sizeof(buf));

    if (t)
        return ui_text_width(t, 14) + (tight ? 8 : 14);
    if (e->type == UB_VOL)
        return tight ? 40 : 52;
    if (e->type == UB_SEEK)
        return 0;                               /* it takes what is left */
    return tight ? 26 : 30;
}

static void ui_q_line(int x0, int y0, int x1, int y1);
static void ui_tri(int x, int cy, int w, int h, int dir);
static void ui_shuffle_icon(int cx, int cy, int r, int g, int b, int a);

/* a chip of the bar: the element as it looks in the player */
static void ui_be_face_chip(const SDL_Rect *r, const UiBarEl *e, int style, int hot, int alpha)
{
    int c = r->x + r->w / 2, cy = r->y + r->h / 2;
    char buf[24];
    const char *t = ui_be_face(e, buf, sizeof(buf));
    SDL_Rect s;

    ui_be_chip(r, t ? t : "", style, hot, alpha);
    SDL_SetRenderDrawColor(renderer, 245, 245, 245, alpha);
    switch (e->type) {
    case UB_PREV:
    case UB_NEXT: {
        int d = e->type == UB_PREV ? -1 : 1;

        s.x = d < 0 ? c - 7 : c + 4;
        s.y = cy - 6;
        s.w = 2;
        s.h = 12;
        SDL_RenderFillRect(renderer, &s);
        ui_tri(d < 0 ? c - 3 : c - 5, cy, 9, 12, d);
        break;
    }
    case UB_PLAY:
        ui_tri(c - 4, cy, 10, 12, 1);
        break;
    case UB_SHUFFLE:
        ui_shuffle_icon(c, cy, 245, 245, 245, alpha);
        break;
    case UB_REPEAT:
        ui_q_line(c - 7, cy - 5, c + 7, cy - 5);
        ui_q_line(c - 7, cy + 5, c + 7, cy + 5);
        ui_q_line(c - 8, cy - 4, c - 8, cy + 4);
        ui_q_line(c + 8, cy - 4, c + 8, cy + 4);
        ui_tri(c + 2, cy - 5, 7, 8, 1);
        ui_tri(c - 9, cy + 5, 7, 8, -1);
        break;
    case UB_MUTE:
        ui_icon(UI_IC_VOLUME, c - 8, cy, 16, 245, 245, 245, alpha);
        break;
    case UB_SEEK:
    case UB_VOL:
        s.x = r->x + 8;
        s.w = r->w - 16;
        s.h = 4;
        s.y = cy - 2;
        SDL_SetRenderDrawColor(renderer, 245, 245, 245, alpha / 3);
        ui_pill(&s);
        s.w = s.w * (e->type == UB_SEEK ? 2 : 4) / 5;
        SDL_SetRenderDrawColor(renderer, 245, 245, 245, alpha);
        ui_pill(&s);
        break;
    default:
        break;
    }
}

static void ui_be_geom(const SDL_Rect *q, UiBeGeom *G)
{
    static const int order[10] = { UB_PREV, UB_PLAY, UB_NEXT, UB_SHUFFLE, UB_REPEAT, UB_ELAPSED, UB_REMAIN, UB_MUTE, UB_VOL, UB_VOLNUM };
    const UiBarEl *el;
    int n, i, k, x, y, used = 0, sum = 0, w[UI_BAR_MAXEL], seek_i = -1, seek_w = 0, tw, row = 0, tight, gap = 4, pad = 6, minseek;
    char lab[24];

    el = ui_bar_els(&n);
    G->bar.x = q->x;
    G->bar.y = q->y + 26;
    G->bar.w = q->w;
    G->bar.h = 46;
    G->nb = n;
    for (i = 0; i < n; i++)
        if (el[i].type == UB_SEEK)
            seek_i = i;
        else if (el[i].type != UB_SKIP)
            used |= 1 << el[i].type;
    /* the chips are small pictures of the elements, so that the whole bar fits on one row; roomy first, then tight */
    for (tight = 0; tight < 2; tight++) {
        gap = tight ? 2 : 4;
        pad = tight ? 3 : 6;
        minseek = tight ? 40 : 70;
        sum = 0;
        for (i = 0; i < n; i++) {
            w[i] = ui_be_chip_w(&el[i], tight);
            if (i != seek_i)
                sum += w[i];
        }
        seek_w = G->bar.w - 2 * pad - sum - gap * (n - 1);      /* the seek bar takes what is left */
        if (seek_w >= minseek)
            break;
    }
    if (tight == 2)
        seek_w = 70;                            /* more than one row can hold, even tight: the rest goes on to the next one */
    x = G->bar.x + pad;
    for (i = 0; i < n; i++) {
        if (i == seek_i)
            w[i] = seek_w;
        if (x + w[i] > G->bar.x + G->bar.w - pad && x > G->bar.x + pad) {
            x = G->bar.x + pad;
            row++;
        }
        G->bc[i].x = x;
        G->bc[i].y = G->bar.y + 9 + row * 34;
        G->bc[i].w = w[i];
        G->bc[i].h = 28;
        x += w[i] + gap;
    }
    G->bar.h = 46 + row * 34;

    G->tray_label_y = G->bar.y + G->bar.h + 14;
    G->tray.x = q->x;
    G->tray.y = G->bar.y + G->bar.h + 30;
    G->tray.w = q->w;
    G->nt = 0;
    for (k = 0; k < 10; k++)
        if (!(used & (1 << order[k]))) {
            G->te[G->nt].type = order[k];
            G->te[G->nt++].arg = 0;
        }
    G->te[G->nt].type = UB_SKIP;
    G->te[G->nt++].arg = -ui_be_skip;
    G->te[G->nt].type = UB_SKIP;
    G->te[G->nt++].arg = ui_be_skip;
    x = q->x;
    y = G->tray.y;
    for (i = 0; i < G->nt; i++) {
        ui_be_label(&G->te[i], lab, sizeof(lab));
        tw = ui_text_width(lab, 14) + 20;
        if (x + tw > q->x + q->w && x > q->x) {         /* the next row */
            x = q->x;
            y += 34;
        }
        G->tc[i].x = x;
        G->tc[i].y = y;
        G->tc[i].w = tw;
        G->tc[i].h = 28;
        x += tw + 6;
    }
    G->tray.h = y + 34 - G->tray.y;
    G->step_cy = G->tray.y + G->tray.h + 20;
    G->step_label_x = q->x;
    tw = ui_text_width("New skip chips:", 14);
    G->minus.x = q->x + tw + 12;
    G->minus.y = G->step_cy - 14;
    G->minus.w = G->minus.h = 28;
    G->num.x = G->minus.x + 32;
    G->num.y = G->minus.y;
    G->num.w = 52;
    G->num.h = 28;
    G->plus.x = G->num.x + G->num.w + 4;
    G->plus.y = G->minus.y;
    G->plus.w = G->plus.h = 28;
    G->reset.w = ui_text_width("Reset bar", 14) + 24;
    G->reset.h = 28;
    G->reset.x = q->x + q->w - G->reset.w;
    G->reset.y = G->minus.y;
}

static int ui_be_height(int qw)                /* as tall as its rows of chips need */
{
    SDL_Rect q = { 0, 0, qw, 0 };
    UiBeGeom G;

    ui_be_geom(&q, &G);
    return G.reset.y + G.reset.h + 12;
}

/* Where a chip let go now would go in the bar: the number of the other chips that come before the mouse, row by row */
static int ui_be_slot(const UiBeGeom *G, int x)
{
    int i, c = 0, last = G->nb ? (G->bc[G->nb - 1].y - G->bar.y - 9) / 34 : 0;
    int mrow = av_clip((ui_be_my - G->bar.y - 6) / 34, 0, last);

    for (i = 0; i < G->nb; i++) {
        int row = (G->bc[i].y - G->bar.y - 9) / 34;

        if (ui_be_from >= 0 && i == ui_be_from)
            continue;
        if (row < mrow || (row == mrow && G->bc[i].x + G->bc[i].w / 2 < x))
            c++;
    }
    return c;
}

static int ui_be_over_bar(const UiBeGeom *G)       /* is the dragged chip over the bar? */
{
    return ui_be_mx >= G->bar.x - 10 && ui_be_mx <= G->bar.x + G->bar.w + 10 && ui_be_my >= G->bar.y - 22 && ui_be_my <= G->bar.y + G->bar.h + 22;
}

static void ui_be_draw(const SDL_Rect *q)
{
    UiBeGeom G;
    const UiBarEl *el;
    int n, i, over = 0;
    char lab[24];
    SDL_Rect f;

    ui_be_geom(q, &G);
    el = ui_bar_els(&n);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    {
        const char *head = "Drag to arrange the bar; drag a chip off the bar to remove it";

        if (ui_be_drag) {
            ui_be_label(&ui_be_hold, lab, sizeof(lab));
            head = lab;
        } else {
            for (i = 0; i < n; i++)
                if (ui_pf_in(&G.bc[i], ui_prefs_mx, ui_prefs_my)) {
                    ui_be_label(&el[i], lab, sizeof(lab));
                    head = el[i].type == UB_SKIP ? "Skip button" : lab;
                }
        }
        ui_label(q->x, q->y + 10, head, 14, 200, 200, 200, 225);
    }
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 18);
    ui_rr_fill(&G.bar, 14);
    for (i = 0; i < n; i++) {
        int lifted = ui_be_drag && ui_be_moved && ui_be_from == i;

        ui_be_face_chip(&G.bc[i], &el[i], el[i].type == UB_SEEK ? 1 : 0, !ui_be_drag && ui_pf_in(&G.bc[i], ui_prefs_mx, ui_prefs_my), lifted ? 70 : 255);
    }
    ui_label(q->x, G.tray_label_y, "Not on the bar (drag onto it, or click to add at the end)", 14, 200, 200, 200, 225);
    for (i = 0; i < G.nt; i++) {
        ui_be_label(&G.te[i], lab, sizeof(lab));
        ui_be_chip(&G.tc[i], lab, 2, !ui_be_drag && ui_pf_in(&G.tc[i], ui_prefs_mx, ui_prefs_my), 255);
    }
    ui_label(G.step_label_x, G.step_cy, "New skip chips:", 14, 200, 200, 200, 225);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, ui_pf_in(&G.minus, ui_prefs_mx, ui_prefs_my) ? 46 : 26);
    ui_pill(&G.minus);
    ui_label_c(G.minus.x + G.minus.w / 2, G.minus.y + G.minus.h / 2, "-", 16, 245, 245, 245, 255);
    snprintf(lab, sizeof(lab), "%ds", ui_be_skip);
    ui_label_c(G.num.x + G.num.w / 2, G.num.y + G.num.h / 2, lab, 14, 245, 245, 245, 255);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, ui_pf_in(&G.plus, ui_prefs_mx, ui_prefs_my) ? 46 : 26);
    ui_pill(&G.plus);
    ui_label_c(G.plus.x + G.plus.w / 2, G.plus.y + G.plus.h / 2, "+", 16, 245, 245, 245, 255);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, ui_pf_in(&G.reset, ui_prefs_mx, ui_prefs_my) ? 46 : 26);
    ui_pill(&G.reset);
    ui_label_c(G.reset.x + G.reset.w / 2, G.reset.y + G.reset.h / 2, "Reset bar", 14, 245, 245, 245, 255);

    if (ui_be_drag && ui_be_moved) {            /* the chip that is dragged, and where it would go */
        over = ui_be_over_bar(&G);
        if (over) {
            int slot = ui_be_slot(&G, ui_be_mx), k = 0, mx = G.bar.x + 4, my = G.bar.y + 9, done = 0;

            for (i = 0; i < G.nb; i++) {
                if (ui_be_from >= 0 && i == ui_be_from)
                    continue;
                if (k == slot && !done) {
                    mx = G.bc[i].x - 3;
                    my = G.bc[i].y;
                } else if (k + 1 == slot) {
                    mx = G.bc[i].x + G.bc[i].w + 3;
                    my = G.bc[i].y;
                    done = ui_be_my < my + 31;  /* the mouse is on this row: the mark stays at its end */
                }
                k++;
            }
            f.x = mx - 1;
            f.y = my - 2;
            f.w = 3;
            f.h = 32;
            SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255), av_clip(cfg_bar_b + 60, 0, 255), 255);
            ui_pill(&f);
        }
        f.w = ui_be_hold.type == UB_SEEK ? 90 : ui_be_chip_w(&ui_be_hold, 0);
        f.h = 28;
        f.x = ui_be_mx - f.w / 2;
        f.y = ui_be_my - 14;
        ui_be_face_chip(&f, &ui_be_hold, 3, 0, (!over && ui_be_from >= 0 && ui_be_hold.type != UB_SEEK) ? 120 : 255);      /* dimmer off the bar: it would be removed */
    }
}

/* Where the editor is on the screen now. Returns 0 if the page that shows has none. */
static int ui_pg_bar_rect(SDL_Rect *q)
{
    SDL_Rect p, view;
    UiPgItem it[16];
    int ww, wh, n, total, i;

    SDL_GetWindowSize(window, &ww, &wh);
    p = ui_prefs_rect(ww, wh);
    view = ui_pg_view(&p);
    n = ui_pg_build(&view, it, 16, &total);
    for (i = 0; i < n; i++)
        if (it[i].row == UI_ROW_BAR) {
            q->x = view.x + ui_pr_mg;
            q->w = view.w - 2 * ui_pr_mg;
            q->y = view.y + it[i].y - (int)(ui_pg_off + 0.5);
            q->h = it[i].h;
            return 1;
        }
    return 0;
}

static void ui_be_save(const UiBarEl *el, int n)
{
    char tmp[sizeof(cfg_bar_layout)];

    ui_bar_format(el, n, tmp, sizeof(tmp));
    snprintf(cfg_bar_layout, sizeof(cfg_bar_layout), "%s", tmp);         /* the bar in the player follows at once */
    settings_save();
}

/* The chip was let go: move it, add it or remove it (a click on a chip of the tray adds it at the end) */
static void ui_be_drop(const SDL_Rect *q)
{
    UiBeGeom G;
    UiBarEl el[UI_BAR_MAXEL];
    const UiBarEl *src;
    int n, i, m = 0, at;

    ui_be_geom(q, &G);
    src = ui_bar_els(&n);
    for (i = 0; i < n; i++)
        if (i != ui_be_from)
            el[m++] = src[i];                   /* the others */
    if (!ui_be_moved) {
        if (ui_be_from >= 0)
            return;                             /* a click on a chip of the bar does nothing */
        at = m;
    } else if (ui_be_over_bar(&G)) {
        at = ui_be_slot(&G, ui_be_mx);
    } else if (ui_be_hold.type == UB_SEEK) {
        at = FFMIN(ui_be_from, m);              /* the seek bar cannot be taken off: it goes back where it was */
    } else if (ui_be_from < 0) {
        return;                                 /* from the tray to nowhere */
    } else {
        ui_be_save(el, m);                      /* off the bar: removed */
        return;
    }
    if (m >= UI_BAR_MAXEL - 2)
        return;                                 /* the bar is full */
    memmove(&el[at + 1], &el[at], (m - at) * sizeof(el[0]));
    el[at] = ui_be_hold;
    m++;
    ui_be_save(el, m);
}

/* A click in the editor (q = its rectangle on the screen): a chip starts a drag, the rest are buttons */
static void ui_be_mouse(const SDL_Rect *q, int x, int y)
{
    UiBeGeom G;
    const UiBarEl *el;
    int n, i, k = -1, from = -1;

    ui_be_geom(q, &G);
    el = ui_bar_els(&n);
    for (i = 0; i < n; i++)
        if (ui_pf_in(&G.bc[i], x, y)) {
            from = i;
            ui_be_hold = el[i];
            k = 0;
            break;
        }
    if (k < 0)
        for (i = 0; i < G.nt; i++)
            if (ui_pf_in(&G.tc[i], x, y)) {
                ui_be_hold = G.te[i];
                k = 0;
                break;
            }
    if (k == 0) {
        ui_be_drag = 1;
        ui_be_from = from;
        ui_be_x0 = ui_be_mx = x;
        ui_be_y0 = ui_be_my = y;
        ui_be_moved = 0;
        SDL_CaptureMouse(SDL_TRUE);             /* it takes the mouse until the button is let go */
        return;
    }
    if (ui_pf_in(&G.minus, x, y) || ui_pf_in(&G.plus, x, y)) {
        int idx = 0, cnt = (int)FF_ARRAY_ELEMS(ui_be_steps);

        for (i = 0; i < cnt; i++)
            if (ui_be_steps[i] <= ui_be_skip)
                idx = i;
        idx = av_clip(idx + (ui_pf_in(&G.plus, x, y) ? 1 : -1), 0, cnt - 1);
        ui_be_skip = ui_be_steps[idx];
    } else if (ui_pf_in(&G.reset, x, y)) {
        cfg_bar_layout[0] = 0;                  /* an empty text is the default bar */
        settings_save();
    }
}

static void ui_prefs_draw(void)
{
''')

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
print("Done: %d edits (%s)" % (done, MARK))
