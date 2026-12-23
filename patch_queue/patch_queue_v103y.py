#!/usr/bin/env python3
# v103y: Scroll action is three cards with icons (Seek, Volume, Navigate) instead of a segmented bar. Needs v103x.
# Run from ~/build/ffmpeg-6.1.1
import sys

P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
edits = 0

if "UI_CH_H" in s:
    sys.exit("Already applied: v103y")
if "UI_SEG_GAP" not in s:
    sys.exit("FAILED (nothing written): v103x is not applied")


def edit(name, old, new):
    global s, edits
    n = s.count(old)
    if n != 1:
        sys.exit("FAILED (nothing written): %s: expected 1 match, found %d" % (name, n))
    s = s.replace(old, new)
    edits += 1


edit("helpers", """/* Which Preferences rows are dot cards:""", """/* v103y: Scroll action (row 6) is three cards to choose from */
#define UI_CH_ROW 6             /* its row number */
#define UI_CH_H 148             /* height: title, cards, description */
#define UI_CH_TOP 40            /* where the cards start under the top of the row */
#define UI_CH_BOX 74            /* height of a card */
#define UI_CH_GAP 10            /* space between cards */

/* Card k (0 to 2) between x0 and x1, in the row that starts at top */
static SDL_Rect ui_ch_rect(int x0, int x1, int top, int k)
{
    SDL_Rect r;

    r.w = (x1 - x0 - 2 * UI_CH_GAP) / 3;
    r.h = UI_CH_BOX;
    r.x = x0 + k * (r.w + UI_CH_GAP);
    r.y = top + UI_CH_TOP;
    return r;
}

/* Which Preferences rows are dot cards:""")

edit("height", """                  ui_pref_dots(s->row) ? UI_DOT_H : UI_PREF_ROW;""",
     """                  ui_pref_dots(s->row) ? (s->row == UI_CH_ROW ? UI_CH_H : UI_DOT_H) : UI_PREF_ROW;""")

edit("draw", """            ui_dots(x0, x1, top + 50, nd, sel);
            ui_fit_text(text, 13, x1 - x0);
            ui_label(x0, top + 76, text, 13, 220, 220, 220, 180);
            continue;
""", """            if (i == UI_CH_ROW) {               /* v103y: three cards, the chosen one lit */
                static double nv[3];
                static const int icon[3] = { UI_IC_SKIP, UI_IC_VOLUME, UI_IC_GRID };
                static const char *const name[3] = { "Seek", "Volume", "Navigate" };
                int c, ar = av_clip(cfg_bar_r + 40, 0, 255), ag = av_clip(cfg_bar_g + 40, 0, 255), ab = av_clip(cfg_bar_b + 40, 0, 255);

                for (c = 0; c < 3; c++) {
                    SDL_Rect r = ui_ch_rect(x0, x1, top, c);
                    int hot = ui_pf_in(&r, ui_prefs_mx, ui_prefs_my) && ui_prefs_my >= body.y && ui_prefs_my < body.y + body.h;
                    int up = ui_nudge(&nv[c], hot, dt) / 2, cx = r.x + r.w / 2, on = c == sel;
                    int a = on || hot ? 255 : 200, radius = (int)(16 * ui_round_k() + 0.5);

                    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
                    if (on)
                        SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 70);
                    else
                        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 17);
                    ui_rr_fill(&r, radius);
                    ui_rr_line(&r, radius, 38);
                    ui_icon(icon[c], cx - 12, r.y + 27 - up, 24, on ? ar : 245, on ? ag : 245, on ? ab : 245, a);
                    ui_label_c(cx, r.y + 56 - up, name[c], 15, 245, 245, 245, a);
                }
                ui_fit_text(text, 13, x1 - x0);
                ui_label(x0, top + UI_CH_TOP + UI_CH_BOX + 17, text, 13, 220, 220, 220, 180);
                continue;
            }
            ui_dots(x0, x1, top + 50, nd, sel);
            ui_fit_text(text, 13, x1 - x0);
            ui_label(x0, top + 76, text, 13, 220, 220, 220, 180);
            continue;
""")

edit("click", """                if (y >= top + 34 && y < top + 66 && nd > 1)
""", """                if (row == UI_CH_ROW) {         /* v103y: the card under the mouse */
                    int c;

                    for (c = 0; c < 3; c++) {
                        SDL_Rect r = ui_ch_rect(view.x + ui_pr_mg, view.x + view.w - ui_pr_mg, top, c);

                        if (ui_pf_in(&r, x, y))
                            ui_pref_choose(row, c);
                    }
                } else if (y >= top + 34 && y < top + 66 && nd > 1)
""")

open(P, "w", encoding="utf-8").write(s)
print("Done: %d edits" % edits)
