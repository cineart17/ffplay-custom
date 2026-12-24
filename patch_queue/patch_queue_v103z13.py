#!/usr/bin/env python3
"""v103z13: Preferences category pill: names beside the icons, pill only as wide as its contents, centred.
Run inside ~/build/ffmpeg-6.1.1 (changes fftools/ffplay.c)."""
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
changed = failed = 0


def edit(name, old, new):
    """Replace one exact block. Skips it if already applied; prints FAILED if it is not found once."""
    global src, changed, failed
    if new in src:
        print("skip   ", name)
    elif src.count(old) == 1:
        src = src.replace(old, new)
        changed += 1
        print("ok     ", name)
    else:
        failed += 1
        print("FAILED ", name)


# 1. geometry: each category is as wide as its icon and name; the pill wraps them and is centred
edit("category geometry", r'''static SDL_Rect ui_cat_rect(const SDL_Rect *p, int c)
{
    SDL_Rect r = { 0, 0, 0, 0 };
    int w = (p->w - 28) / (SC_N - 3);           /* v103z12: inside the floating bar */

    if (c == SC_APPEARANCE || c == SC_COLOURS || c == SC_BAR)
        return r;
    r.x = p->x + 14 + (c > SC_COLOURS ? c - 2 : c) * w;
    r.y = p->y + p->h - UI_PREF_FOOT + 3;
    r.w = w;
    r.h = UI_PREF_FOOT - 12;
    return r;
}
''', r'''#define UI_CAT_PAD 6            /* v103z13: space between the edge of the pill and the categories */
#define UI_CAT_GAP 4            /* space between two categories */

static int ui_cat_shown(int c)
{
    return c != SC_APPEARANCE && c != SC_COLOURS && c != SC_BAR;
}

/* Width of one category: icon and name side by side, or the icon alone */
static int ui_cat_w(int c, int names)
{
    return names ? 14 + 16 + 8 + ui_text_width(ui_cat_name[c], 13) + 14 : 44;
}

/* Width of the whole pill */
static int ui_cat_total(int names)
{
    int c, w = 2 * UI_CAT_PAD - UI_CAT_GAP;

    for (c = 0; c < SC_N; c++)
        if (ui_cat_shown(c))
            w += ui_cat_w(c, names) + UI_CAT_GAP;
    return w;
}

/* The names show when the panel is wide enough for them */
static int ui_cat_names(const SDL_Rect *p)
{
    return ui_cat_total(1) <= p->w - 28;
}

/* The floating pill: only as wide as its categories, centred in the panel */
static SDL_Rect ui_cat_dock(const SDL_Rect *p)
{
    SDL_Rect d;

    d.w = ui_cat_total(ui_cat_names(p));
    d.h = UI_PREF_FOOT - 9;
    d.x = p->x + (p->w - d.w) / 2;
    d.y = p->y + p->h - UI_PREF_FOOT + 1;
    return d;
}

static SDL_Rect ui_cat_rect(const SDL_Rect *p, int c)
{
    SDL_Rect r = { 0, 0, 0, 0 }, d = ui_cat_dock(p);
    int i, names = ui_cat_names(p), x = d.x + UI_CAT_PAD;

    if (!ui_cat_shown(c))
        return r;
    for (i = 0; i < c; i++)                     /* after the ones before it */
        if (ui_cat_shown(i))
            x += ui_cat_w(i, names) + UI_CAT_GAP;
    r.x = x;
    r.w = ui_cat_w(c, names);
    r.h = FFMIN(34, d.h - 6);
    r.y = d.y + (d.h - r.h) / 2;
    return r;
}
''')

# 2. drawing: the narrow pill
edit("draw the pill",
     r'''                SDL_Rect dock = { p.x + 14, p.y + p.h - UI_PREF_FOOT + 1, p.w - 28, UI_PREF_FOOT - 9 };
''', r'''                SDL_Rect dock = ui_cat_dock(&p);        /* v103z13 */
''')

# 3. drawing: the accent fill covers the whole category, with the name beside the icon
edit("draw the categories", r'''            SDL_Rect r = ui_cat_rect(&p, c), mark;
            int on, hot, nud, big;
''', r'''            SDL_Rect r = ui_cat_rect(&p, c), mark;
            int on, hot, nud, ix, cy;
''')
edit("icon and name side by side", r'''            big = UI_PREF_FOOT >= 60;               /* room for the name under the icon */
            mark.w = 42;
            mark.h = FFMIN(28, r.h);
            mark.x = r.x + (r.w - mark.w) / 2 + nud;
            mark.y = big ? r.y + 6 : r.y + (r.h - mark.h) / 2;
            if (on) {''', r'''            mark = r;                               /* v103z13: the fill holds icon and name */
            mark.x += nud;
            ix = mark.x + (ui_cat_names(&p) ? 14 + 8 : mark.w / 2);     /* middle of the icon */
            cy = mark.y + mark.h / 2;
            if (on) {''')
edit("draw icon and name", r'''            if (on)
                ui_icon(ui_cat_ic[c], mark.x + 13, mark.y + mark.h / 2, 16, 255, 255, 255, 255);
            else
                ui_icon(ui_cat_ic[c], mark.x + 13, mark.y + mark.h / 2, 16, 245, 245, 245, hot ? 255 : 200);
            if (big)
                ui_label_c(r.x + r.w / 2 + nud, r.y + r.h - 11, ui_cat_name[c], 13, 245, 245, 245, on || hot ? 255 : 180);
''', r'''            if (on)
                ui_icon(ui_cat_ic[c], ix, cy, 16, 255, 255, 255, 255);
            else
                ui_icon(ui_cat_ic[c], ix, cy, 16, 245, 245, 245, hot ? 255 : 200);
            if (ui_cat_names(&p))
                ui_label(ix + 16, cy, ui_cat_name[c], 13, 245, 245, 245, on || hot ? 255 : 180);
''')

# 4. the full size footer only needs room for one line now
edit("shorter footer", "        ui_pr_foot = 66;\n", "        ui_pr_foot = 56;\n")

# 5. rows that now show beside the narrow pill can be hovered and clicked
edit("rows beside the pill", r'''    if (x >= view.x && x < view.x + view.w && y >= p.y + UI_PREF_HEAD && y < view.y + view.h)   /* v103r */
''', r'''    dock = ui_cat_dock(&p);                     /* v103z13 */
    if (x >= view.x && x < view.x + view.w && y >= p.y + UI_PREF_HEAD && y < p.y + p.h - 3 &&
        (ui_theme_mode ? y < view.y + view.h : !ui_pf_in(&dock, x, y)))     /* v103r, v103z13 */
''')

edit("dock local", r'''    SDL_Rect p, view;
    UiPgItem it[16];
    int ww, wh, x, y, row = -1, cat, n, total, k, cy = 0;
''', r'''    SDL_Rect p, view, dock;
    UiPgItem it[16];
    int ww, wh, x, y, row = -1, cat, n, total, k, cy = 0;
''')

if failed:
    sys.exit("FAILED: %d edit(s) did not match, nothing written" % failed)
if changed:
    open(PATH, "w", encoding="utf-8").write(src)
print("done:", changed, "edit(s) applied")
