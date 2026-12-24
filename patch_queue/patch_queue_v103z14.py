#!/usr/bin/env python3
"""v103z14: Preferences category pill: a little bigger, and the accent fill glides between categories. Needs v103z13.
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


edit('sizes', r'''#define UI_CAT_PAD 6            /* v103z13: space between the edge of the pill and the categories */
#define UI_CAT_GAP 4            /* space between two categories */
''', r'''#define UI_CAT_PAD 6            /* v103z13: space between the edge of the pill and the categories */
#define UI_CAT_GAP 4            /* space between two categories */
#define UI_CAT_BIG (UI_PREF_FOOT >= 62)         /* v103z14: full size panel */
#define UI_CAT_ICON (UI_CAT_BIG ? 19 : 16)      /* size of the icons */
#define UI_CAT_TEXT (UI_CAT_BIG ? 15 : 13)      /* size of the names */
''')

edit('width', r'''    return names ? 14 + 16 + 8 + ui_text_width(ui_cat_name[c], 13) + 14 : 44;
''', r'''    return names ? 16 + UI_CAT_ICON + 8 + ui_text_width(ui_cat_name[c], UI_CAT_TEXT) + 16 : 48;
''')

edit('fill height', r'''    r.h = FFMIN(34, d.h - 6);
''', r'''    r.h = FFMIN(40, d.h - 8);
''')

edit('footer', r'''        ui_pr_foot = 56;
''', r'''        ui_pr_foot = 62;
''')

edit('gliding fill', r'''        for (c = 0; c < SC_N && !ui_theme_mode; c++) {      /* v103r: the categories, along the bottom */
''', r'''        if (!ui_theme_mode) {                   /* v103z14: the accent fill glides to the category that shows */
            static double gx, gw;               /* where it is now: from the pill's left edge, and its width */
            SDL_Rect d = ui_cat_dock(&p), to = ui_cat_rect(&p, ui_prefs_cat);

            if (ui_ps_q[0] || !to.w)
                gw = 0;                         /* no fill while searching; it comes back in place */
            else {
                double tx = to.x - d.x + (ui_prefs_cat_hover == ui_prefs_cat ? UI_PREF_NUDGE / 2 : 0);
                double k = 1.0 - exp(-dt / 0.07);       /* same speed at any frame rate */
                SDL_Rect fill;

                if (gw <= 0)
                    gx = tx, gw = to.w;         /* first time: no slide */
                gx += (tx - gx) * k;
                gw += (to.w - gw) * k;
                if (fabs(tx - gx) > 0.5 || fabs(to.w - gw) > 0.5)
                    ui_prefs_anim = 1;          /* keep drawing until it arrives */
                else
                    gx = tx, gw = to.w;
                fill.x = d.x + (int)(gx + 0.5);
                fill.y = to.y;
                fill.w = (int)(gw + 0.5);
                fill.h = to.h;
                SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, UI_SEL_A);
                ui_pill(&fill);
            }
        }
        for (c = 0; c < SC_N && !ui_theme_mode; c++) {      /* v103r: the categories, along the bottom */
''')

edit('middle of icon', r'''            ix = mark.x + (ui_cat_names(&p) ? 14 + 8 : mark.w / 2);     /* middle of the icon */
''', r'''            ix = mark.x + (ui_cat_names(&p) ? 16 + UI_CAT_ICON / 2 : mark.w / 2);       /* middle of the icon */
''')

edit('remove fixed fill', r'''            if (on) {
                SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, UI_SEL_A);    /* v103z11 */
                ui_pill(&mark);
            }
            if (on)
                ui_icon(ui_cat_ic[c], ix, cy, 16, 255, 255, 255, 255);
            else
                ui_icon(ui_cat_ic[c], ix, cy, 16, 245, 245, 245, hot ? 255 : 200);
''', r'''            if (on)
                ui_icon(ui_cat_ic[c], ix, cy, UI_CAT_ICON, 255, 255, 255, 255);
            else
                ui_icon(ui_cat_ic[c], ix, cy, UI_CAT_ICON, 245, 245, 245, hot ? 255 : 200);
''')

edit('bigger names', r'''                ui_label(ix + 16, cy, ui_cat_name[c], 13, 245, 245, 245, on || hot ? 255 : 180);
''', r'''                ui_label(ix + UI_CAT_ICON / 2 + 8, cy, ui_cat_name[c], UI_CAT_TEXT, 245, 245, 245, on || hot ? 255 : 180);
''')

if failed:
    sys.exit("FAILED: %d edit(s) did not match, nothing written" % failed)
if changed:
    open(PATH, "w", encoding="utf-8").write(src)
print("done:", changed, "edit(s) applied")
