#!/usr/bin/env python3
"""v105e (needs v105d): subtitle position shown on small screens; colour swatches close together;
a two-finger swipe right goes back in the panels, Preferences and the file picker.
Run inside ~/build/ffmpeg-6.1.1."""
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
if "ui_swipe(" in src:
    sys.exit("Already applied")
if "ui_pg_hinted" not in src:
    sys.exit("v105e NOT applied: apply v105d first, nothing written")
fail = []

def edit(label, old, new):
    global src
    n = src.count(old)
    if n != 1:
        fail.append("%s: found %d times" % (label, n))
        return
    src = src.replace(old, new, 1)

# 1. one swipe reader for everything
edit("swipe reader", "static int ui_idle = 0;         /* 1 while the idle screen is showing */",
"""/* v105e: a two-finger sideways swipe. 2 = this wheel event is not a sideways one; 0 = sideways, nothing to do (yet);
   -1 = swiped right (back), 1 = swiped left (on). One answer for each swipe. */
static int ui_swipe(const SDL_Event *ev)
{
    static double sum;
    static int64_t last;
    static int done;
    double ax = ev->wheel.preciseX, ay = ev->wheel.preciseY;
    int64_t now = av_gettime_relative();

    if (ev->wheel.direction == SDL_MOUSEWHEEL_FLIPPED)
        ax = -ax;
    if (fabs(ax) <= 1.5 * fabs(ay))
        return 2;
    if (now - last > 250000)            /* a new swipe */
        sum = 0.0, done = 0;
    last = now;
    sum += ax;
    if (done || fabs(sum) < 2.0)
        return 0;
    done = 1;
    return sum > 0 ? 1 : -1;
}
static int ui_idle = 0;         /* 1 while the idle screen is showing */""")

# 2. Preferences: the pages, and back from the first one
a = src.find("        if (!ui_theme_mode && ui_pref_sub < 0 && !ui_ps_q[0] && ui_pref_drag < 0 && !ui_be_drag &&\n")
b = src.find("        if (ui_pg_tiles_on()) {                 /* v103z6 */\n            SDL_Rect v = ui_pg_view(&p)", a)
if a < 0 or b < 0:
    fail.append("preferences swipe: not found")
else:
    src = src[:a] + """        if (!ui_theme_mode && ui_pref_drag < 0 && !ui_be_drag) {        /* v105d, v105e */
            int turn = ui_swipe(ev);

            if (turn != 2) {
                if (turn && ui_pref_sub >= 0) {
                    if (turn < 0) {             /* from a page of choices to the page it came from */
                        ui_pref_sub = -1;
                        ui_pg_off = ui_pg_tgt = ui_pref_sub_back;
                    }
                } else if (turn && ui_ps_q[0]) {
                    if (turn < 0)
                        ui_ps_close();
                } else if (turn) {
                    int c;

                    for (c = ui_prefs_cat + turn; c >= 0 && c < SC_N; c += turn) {
                        SDL_Rect tab = ui_cat_rect(&p, c);

                        if (!tab.w)
                            continue;           /* not a page of this panel */
                        ui_cp_blur();
                        ui_prefs_cat = c;
                        ui_pg_off = ui_pg_tgt = 0.0;
                        ui_prefs_hover = -1;
                        ui_pg_slide = 90.0 * turn;
                        break;
                    }
                    if (turn < 0 && c < 0) {    /* back from the first page: as the back button */
                        ui_cp_blur();
                        ui_prefs_open = 0;
                    }
                }
                ui_wake();
                if (is)
                    is->force_refresh = 1;
                return 1;
            }
        }
""" + src[b:]

# 3. the queue, queue options, Playback, Equaliser, Subtitles, Recent and Media Info
edit("panels", """    int ww, wh;

    if (ui_info_open && ui_info_mode && (ui_idle || ui_menu_open) && !ui_prefs_open && ev->wheel.y && ui_pb_wheel(ev))""",
"""    int ww, wh;

    if ((ui_q_open || ui_info_open) && (ui_idle || ui_menu_open) && !ui_prefs_open && ui_q_drag < 0) {  /* v105e */
        int turn = ui_swipe(ev);

        if (turn != 2) {
            if (turn < 0)
                ui_card_back();
            return 1;
        }
    }
    if (ui_info_open && ui_info_mode && (ui_idle || ui_menu_open) && !ui_prefs_open && ev->wheel.y && ui_pb_wheel(ev))""")

# 4. the file picker: right = the folder before, left = forward again
edit("file picker", """    if (ev->type == SDL_MOUSEWHEEL) {
        float dy = ev->wheel.preciseY;
        int mx, my;
""", """    if (ev->type == SDL_MOUSEWHEEL) {
        float dy = ev->wheel.preciseY;
        int mx, my, turn = ui_swipe(ev);

        if (turn != 2) {                        /* v105e */
            if (turn && !ui_pk_cm_open && !ui_pk_loc_on)
                ui_pk_back(turn);
            return 1;
        }
""")

# 5. subtitle position: three small screens
edit("position height", "s->row == UI_FONT_ROW ? UI_FONT_H : s->row <= 1",
     "s->row == UI_FONT_ROW ? UI_FONT_H : s->row == 26 ? UI_POS_H : s->row <= 1")
edit("position size", "#define UI_FONT_BOX 48\n",
     "#define UI_FONT_BOX 48\n#define UI_POS_H 124            /* v105e: the subtitle position row: its name, then three cards */\n")
edit("position drawing", """            {                                   /* v103z3 */
                static const int sw[5][3]""", """            if (i == 26) {                      /* v105e: where the line will be, on a small screen */
                static const char *const name[3] = { "Bottom", "Raised", "Top" };
                static double nv[3];
                int c, ar = av_clip(cfg_bar_r + 40, 0, 255), ag = av_clip(cfg_bar_g + 40, 0, 255), ab = av_clip(cfg_bar_b + 40, 0, 255);

                for (c = 0; c < 3; c++) {
                    SDL_Rect r = ui_ch_rect(x0, x1, top, c, 3), scr, sub;
                    int hot = ui_pf_in(&r, ui_prefs_mx, ui_prefs_my) && ui_prefs_my >= body.y && ui_prefs_my < body.y + body.h;
                    int up = ui_nudge(&nv[c], hot, dt) / 2, on = c == sel, a = on || hot ? 255 : 200;
                    int radius = (int)(16 * ui_round_k() + 0.5);

                    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
                    if (on)
                        SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 80);
                    else
                        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 17);
                    ui_rr_fill(&r, radius);
                    ui_rr_line(&r, radius, on ? 140 : 38);
                    scr.w = 76, scr.h = 43;
                    scr.x = r.x + (r.w - scr.w) / 2, scr.y = r.y + 7 - up;
                    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 110);
                    ui_rr_fill(&scr, (int)(7 * ui_round_k() + 0.5));
                    ui_rr_line(&scr, (int)(7 * ui_round_k() + 0.5), on ? 200 : 90);
                    sub.w = 38, sub.h = 5;
                    sub.x = scr.x + (scr.w - sub.w) / 2;
                    sub.y = c == 0 ? scr.y + scr.h - 9 : c == 1 ? scr.y + scr.h - 18 : scr.y + 5;
                    if (on)
                        SDL_SetRenderDrawColor(renderer, ar, ag, ab, 255);
                    else
                        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 210);
                    ui_pill(&sub);
                    ui_label_c(r.x + r.w / 2, r.y + 62, name[c], 13, 245, 245, 245, a);
                }
                continue;
            }
            {                                   /* v103z3 */
                static const int sw[5][3]""")
edit("position clicks", """                } else if (row == UI_FONT_ROW) {
                    int c;
""", """                } else if (row == 26) {         /* v105e: the screen card under the mouse */
                    int c;

                    for (c = 0; c < 3; c++) {
                        SDL_Rect r = ui_ch_rect(view.x + ui_pr_mg, view.x + view.w - ui_pr_mg, top, c, 3);

                        if (ui_pf_in(&r, x, y))
                            ui_pref_choose(row, c);
                    }
                } else if (row == 27) {         /* v105e: the beads stand together at the left */
                    int c = (x - x0 + 7) / 50;

                    if (y >= top + 34 && y < top + 70 && x >= x0 - 7 && c < nd)
                        ui_pref_choose(row, c);
                } else if (row == UI_FONT_ROW) {
                    int c;
""")

# 6. colours close together
edit("bead places", """                        int cx = l + w / 2, cy2 = tr.y + 16;
                        int hot = i == ui_prefs_hover && ui_prefs_mx >= l && ui_prefs_mx < l + w &&""",
"""                        int cx = x0 + 18 + m * 50, cy2 = tr.y + 16;    /* v105e: side by side */
                        int hot = i == ui_prefs_hover && ui_prefs_mx >= cx - 25 && ui_prefs_mx < cx + 25 &&""")

if fail:
    sys.exit("v105e NOT applied, nothing written:\n  " + "\n  ".join(fail))
open(PATH, "w", encoding="utf-8").write(src)
print("v105e applied")
