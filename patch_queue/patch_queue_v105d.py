#!/usr/bin/env python3
"""v105d (needs v105c): Preferences. Roomier card; descriptions under their rows and a header that keeps its size;
subtitle font as "Aa" pills on the page; round colour swatches; two-finger sideways swipe between the three pages.
Run inside ~/build/ffmpeg-6.1.1."""
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
if "ui_pg_hinted" in src:
    sys.exit("Already applied")
if "/* v105c:" not in src:
    sys.exit("v105d NOT applied: apply v105c first, nothing written")
fail = []

def edit(label, old, new):
    global src
    n = src.count(old)
    if n != 1:
        fail.append("%s: found %d times" % (label, n))
        return
    src = src.replace(old, new, 1)

# 1. a roomier card
edit("width", "p.w = FFMIN(FFMAX((int)(ui_prefs_w + 0.5), 680), ww - 16);",
              "p.w = FFMIN(FFMAX((int)(ui_prefs_w + 0.5), 860), ww - 16);    /* v105d: roomier */")
edit("height", "p.h = FFMIN(wh - 16, 680);                  /* v103z2 */",
               "p.h = FFMIN(wh - 16, 880);                  /* v105d */")

# 2. descriptions live under their rows
edit("helpers", "static int ui_pg_build(const SDL_Rect *view, UiPgItem *it, int max, int *total)\n{",
"""#define UI_HINT_ADD 18          /* v105d: what a description adds to the height of its row */
#define UI_HINT_PX  15
static double ui_pg_slide = 0.0;        /* v105d: a page that was swiped to glides in from that side */

/* v105d: does this row carry its description? (not in a very small window) */
static int ui_pg_hinted(int row)
{
    return !ui_theme_mode && ui_pref_sub < 0 && UI_PREF_ROW >= 40 && row >= 0 && row < UI_PREF_ROWS &&
           row != UI_HIDE_ROW && row != UI_CH_ROW && ui_pref_hint[row] && ui_pref_hint[row][0];
}

static int ui_pg_build(const SDL_Rect *view, UiPgItem *it, int max, int *total)
{""")

edit("row heights", "ui_pref_dots(s->row) ? (s->row == UI_CH_ROW || s->row == UI_FONT_ROW ? UI_CH_H : s->row <= 1 ? UI_DOT_H : 84) : UI_PREF_ROW;",
     """ui_pref_dots(s->row) ? (s->row == UI_CH_ROW ? UI_CH_H : s->row == UI_FONT_ROW ? UI_FONT_H : s->row <= 1 ? UI_DOT_H : 84) : UI_PREF_ROW;
        if (ui_pg_hinted(s->row) && s->row != 0)        /* v105d: the volume step card has its line already */
            it[n].h += UI_HINT_ADD;""")

edit("row middle", "    return ui_pg_cy(view, it);                  /* v103q: the line of help moved to the footer */",
     """    /* v105d: name and control sit above the description */
    return ui_pg_cy(view, it) - (ui_pg_hinted(it->row) && !ui_pref_dots(it->row) ? UI_HINT_ADD / 2 : 0);""")

edit("header", """            if (ui_prefs_hover >= 0 && ui_prefs_hover < UI_PREF_ROWS && ui_pref_hint[ui_prefs_hover][0] && ui_pref_sub < 0 && !ui_pref_dots(ui_prefs_hover))
                under = ui_pref_hint[ui_prefs_hover];       /* the help of the row under the mouse */
""", "")

edit("description", "        nudge = (int)(UI_PREF_NUDGE * hv + 0.5);        /* the icon and the name move a little from the left margin */\n",
"""        nudge = (int)(UI_PREF_NUDGE * hv + 0.5);        /* the icon and the name move a little from the left margin */
        if (ui_pg_hinted(i)) {                  /* v105d */
            char help[160];

            snprintf(help, sizeof(help), "%s", ui_pref_hint[i]);
            ui_fit_text(help, UI_HINT_PX, view.w - 2 * ui_pr_mg);
            ui_label(view.x + ui_pr_mg + nudge, cy + 24, help, UI_HINT_PX, 235, 235, 235, gr ? 70 : 180);
        }
""")

edit("volume line", """                ui_label(x0, top + 90, text, 13, 220, 220, 220, 180);
            }
""", """                ui_label(x0, top + 90, text, UI_HINT_PX, 235, 235, 235, 190);
            } else if (ui_pg_hinted(i))         /* v105d: minimum duration to resume */
                ui_label(x0, top + 88, ui_pref_hint[i], UI_HINT_PX, 235, 235, 235, 180);
""")

# 3. subtitle font: "Aa" pills on the page
edit("font is a card row", "if (row != 19 && row != 26 && row != 27)    /* v103z3 */",
     "if (row != 19 && row != 26 && row != 27 && row != UI_FONT_ROW)     /* v103z3, v105d */")
edit("font sizes", "/* v103z: auto-hide (row 1) is a short smooth slider; subtitle font (row 30) is four cards */",
     """#define UI_FONT_H 102           /* v105d: the subtitle font row: its name, then four pills */
#define UI_FONT_BOX 48
/* v103z: auto-hide (row 1) is a short smooth slider; subtitle font (row 30) is four cards */""")
# the row number and the choice list are needed before these two users
edit("font row number", "#define UI_FONT_ROW 30\n", "")
edit("font row number early", "/* v103w: dotted sliders, one dot for each option;",
     "#define UI_FONT_ROW 30\n\n/* v103w: dotted sliders, one dot for each option;")

a = src.find("                for (c = 0; c < 4; c++) {\n                    SDL_Rect r = ui_ch_rect(x0, x1, top, c, 4);\n                    int hot")
b = src.find("                continue;\n            }\n            if (i == UI_CH_ROW) {", a)
if a < 0 or b < 0:
    fail.append("font pills drawing: not found")
else:
    src = src[:a] + """                for (c = 0; c < 4; c++) {       /* v105d: a small pill each: "Aa" in that font, then its name */
                    SDL_Rect r = ui_ch_rect(x0, x1, top, c, 4);
                    int hot, on = c == sel, a, lw, left;

                    r.h = UI_FONT_BOX;
                    hot = ui_pf_in(&r, ui_prefs_mx, ui_prefs_my) && ui_prefs_my >= body.y && ui_prefs_my < body.y + body.h;
                    a = on || hot ? 255 : 200;
                    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
                    if (on)
                        SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 90);
                    else
                        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 17);
                    ui_rr_fill(&r, (int)(16 * ui_round_k() + 0.5));
                    ui_rr_line(&r, (int)(16 * ui_round_k() + 0.5), on ? 140 : 38);
                    lw = ui_text_width(name[c], 15);
                    left = r.x + FFMAX((r.w - 36 - 8 - lw) / 2, 4);
                    ui_font_sample(c, left + 18, r.y + r.h / 2, a);
                    ui_label(left + 44, r.y + r.h / 2, name[c], 15, on ? ar : 245, on ? ag : 245, on ? ab : 245, a);
                }
""" + src[b:]

edit("font pill clicks", """                        SDL_Rect r = ui_ch_rect(view.x + ui_pr_mg, view.x + view.w - ui_pr_mg, top, c, 4);

                        if (ui_pf_in(&r, x, y))""", """                        SDL_Rect r = ui_ch_rect(view.x + ui_pr_mg, view.x + view.w - ui_pr_mg, top, c, 4);

                        r.h = UI_FONT_BOX;      /* v105d */
                        if (ui_pf_in(&r, x, y))""")

# 4. colour swatches: round, a ring on the chosen one, no bar or box behind
edit("no track", """                SDL_SetRenderDrawColor(renderer, 255, 255, 255, 22);
                ui_rr_fill(&tr, radius);
                for (m = 0; m < nd; m++) {""", """                SDL_SetRenderDrawColor(renderer, 255, 255, 255, 22);
                if (i != 27)                    /* v105d: the colours stand on their own */
                    ui_rr_fill(&tr, radius);
                for (m = 0; m < nd; m++) {""")
edit("no box", """                    if (on) {
                        SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, UI_SEL_A);   /* v103z11 */""",
     """                    if (on && i != 27) {
                        SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, UI_SEL_A);   /* v103z11 */""")

a = src.find("                    if (i == 27) {              /* a round swatch for each colour */")
b = src.find("                    } else {\n                        if (i == 0)\n", a)
if a < 0 or b < 0:
    fail.append("swatches: not found")
else:
    src = src[:a] + """                    if (i == 27) {              /* v105d: glass beads; the chosen one is bigger, inside a ring */
                        static double nv[6];
                        int cx = l + w / 2, cy2 = tr.y + 16;
                        int hot = i == ui_prefs_hover && ui_prefs_mx >= l && ui_prefs_mx < l + w &&
                                  ui_prefs_my >= tr.y && ui_prefs_my < tr.y + tr.h;
                        int up = ui_nudge(&nv[m], hot, dt) / 2, rad = on ? 13 : 11;
                        int rgb = m < 5 ? sw[m][0] << 16 | sw[m][1] << 8 | sw[m][2] : cfg_bar_r << 16 | cfg_bar_g << 8 | cfg_bar_b;
                        SDL_Rect rim = { cx - rad, cy2 - up - rad, 2 * rad, 2 * rad };

                        ui_theme_dot(cx, cy2 - up, rad, rgb);
                        ui_rr_line(&rim, rad, 130);
                        if (on) {
                            SDL_Rect ring = { cx - 18, cy2 - up - 18, 36, 36 }, ring2 = { cx - 17, cy2 - up - 17, 34, 34 };

                            ui_rr_line(&ring, 18, 235);
                            ui_rr_line(&ring2, 17, 235);
                        }
""" + src[b:]

# 5. two fingers sideways: the page before or after
edit("swipe", """        if (ui_pg_tiles_on()) {                 /* v103z6 */
            SDL_Rect v = ui_pg_view(&p), a = ui_pg_pair(&v, 0);
""", """        if (!ui_theme_mode && ui_pref_sub < 0 && !ui_ps_q[0] && ui_pref_drag < 0 && !ui_be_drag &&
            fabs(ax) > 1.5 * fabs(ay)) {        /* v105d: one page for each sideways swipe */
            static double sum;
            static int64_t last_x;
            static int turned;
            int64_t tnow = av_gettime_relative();

            if (tnow - last_x > 250000)         /* a new swipe */
                sum = 0.0, turned = 0;
            last_x = tnow;
            sum += ax;
            if (!turned && fabs(sum) >= 2.0) {
                int dir = sum > 0 ? 1 : -1, c;

                for (c = ui_prefs_cat + dir; c >= 0 && c < SC_N; c += dir) {
                    SDL_Rect tab = ui_cat_rect(&p, c);

                    if (!tab.w)
                        continue;               /* not a page of this panel */
                    ui_cp_blur();
                    ui_prefs_cat = c;
                    ui_pg_off = ui_pg_tgt = 0.0;
                    ui_prefs_hover = -1;
                    ui_pg_slide = 90.0 * dir;
                    break;
                }
                turned = 1;
            }
            ui_wake();
            if (is)
                is->force_refresh = 1;
            return 1;
        }
        if (ui_pg_tiles_on()) {                 /* v103z6 */
            SDL_Rect v = ui_pg_view(&p), a = ui_pg_pair(&v, 0);
""")

edit("glide", "    SDL_RenderSetClipRect(renderer, &pane);\n    for (k = 0; k < n && !ui_theme_mode; k++) {        /* v103q: the cards, under the rows */",
"""    SDL_RenderSetClipRect(renderer, &pane);
    if (ui_pg_slide != 0.0) {                   /* v105d */
        ui_pg_slide *= exp(-dt / 0.06);
        if (fabs(ui_pg_slide) < 0.6)
            ui_pg_slide = 0.0;
        else
            ui_prefs_anim = 1;
        view.x += (int)ui_pg_slide;
    }
    for (k = 0; k < n && !ui_theme_mode; k++) {        /* v103q: the cards, under the rows */""")

if fail:
    sys.exit("v105d NOT applied, nothing written:\n  " + "\n  ".join(fail))
open(PATH, "w", encoding="utf-8").write(src)
print("v105d applied")
