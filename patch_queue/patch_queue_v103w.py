#!/usr/bin/env python3
# v103w: settings with fixed options are cards with a dotted slider and a line about the chosen dot; the same dots for
# the Sleep timer in the Playback panel. Needs v103u. Run from ~/build/ffmpeg-6.1.1
import sys

P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
edits = 0

if "UI_DOT_H" in s:
    sys.exit("Already applied: v103w")
if "UI_PG_TILE_H" not in s:
    sys.exit("FAILED (nothing written): v103u is not applied")


def edit(name, old, new):
    global s, edits
    n = s.count(old)
    if n != 1:
        sys.exit("FAILED (nothing written): %s: expected 1 match, found %d" % (name, n))
    s = s.replace(old, new)
    edits += 1


edit("helpers", """static int ui_pref_is_value(int row)
{
""", """/* v103w: dotted sliders, one dot for each option; only the chosen one has the accent colour */
#define UI_DOT_H 96             /* height of a dot card: title, dots, description */
#define UI_DOT_R 4              /* radius of a dot */
#define UI_DOT_ON_R 7           /* radius of the chosen dot */

static void ui_dots(int x0, int x1, int y, int n, int sel)
{
    SDL_Rect line = { x0, y - 1, x1 - x0, 2 };
    int i;

    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 30);
    SDL_RenderFillRect(renderer, &line);
    for (i = 0; i < n; i++) {
        int rad = i == sel ? UI_DOT_ON_R : UI_DOT_R;
        int x = x0 + i * (x1 - x0) / FFMAX(n - 1, 1);
        SDL_Rect d = { x - rad, y - rad, 2 * rad, 2 * rad };

        if (i == sel)
            SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255),
                                   av_clip(cfg_bar_b + 60, 0, 255), 255);
        else
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 90);
        ui_pill(&d);
    }
}

/* Which Preferences rows are dot cards: 0 = volume step, 1 = auto-hide, and every row with 3 to 10 choices */
static int ui_pref_dots(int row)
{
    const char *names[10];
    char store[10][32];
    int sel, n;

    if (ui_theme_mode || ui_pref_scrolls(row) || row == UI_ROW_PICKER || row == UI_ROW_BAR)
        return 0;
    if (row == 0 || row == 1)
        return 1;
    if (ui_pref_slider(row))
        return 0;                   /* a slider without fixed steps stays as it is */
    n = ui_pref_choices(row, names, store, &sel);
    return n >= 3 && n <= 10;
}

/* The number of dots of a row, the chosen one, and the sentence under them */
static int ui_dot_info(int row, int *sel, char *text, size_t size)
{
    const char *names[10];
    char store[10][32];
    int i, n;

    *sel = 0;
    if (row == 0) {                 /* volume step */
        n = 5;
        for (i = 1; i < n; i++)
            if (FFABS(ui_vol_steps[i] - cfg_vol_step) < FFABS(ui_vol_steps[*sel] - cfg_vol_step))
                *sel = i;
        snprintf(text, size, "Each Up or Down press changes the volume by %d (out of 128)", ui_vol_steps[*sel]);
        return n;
    }
    if (row == 1) {                 /* auto-hide */
        double now = cfg_hide_delay / 1000000.0;

        n = 9;
        for (i = 1; i < n; i++)
            if (fabs(ui_hide_steps[i] - now) < fabs(ui_hide_steps[*sel] - now))
                *sel = i;
        /* %g of the real value: a time typed in the settings file may be between two dots */
        snprintf(text, size, "Controls and cursor hide after %g s without mouse movement", now);
        return n;
    }
    n = ui_pref_choices(row, names, store, sel);
    if (row == 6)                   /* scroll action */
        snprintf(text, size, "%s", *sel == 0 ? "Wheel and two-finger swipes seek through the media" :
                 *sel == 1 ? "Wheel and two-finger swipes change the volume" : "A swipe up opens the tiled view");
    else
        snprintf(text, size, "%s", *sel >= 0 ? names[*sel] : "");
    return n;
}

static int ui_pref_is_value(int row)
{
""")

# no page of choices for a dot card
edit("no page", "    if (ui_theme_mode || ui_pref_slider(row) || ui_pref_scrolls(row) || row == UI_ROW_PICKER || row == UI_ROW_BAR)\n",
     "    if (ui_pref_dots(row) || ui_theme_mode || ui_pref_slider(row) || ui_pref_scrolls(row) || row == UI_ROW_PICKER || row == UI_ROW_BAR)\n")

edit("height", """                  s->row == UI_ROW_BAR ? ui_be_height(view->w - 2 * ui_pr_mg) : UI_PREF_ROW;""",
     """                  s->row == UI_ROW_BAR ? ui_be_height(view->w - 2 * ui_pr_mg) :
                  ui_pref_dots(s->row) ? UI_DOT_H : UI_PREF_ROW;""")

edit("draw card", """            continue;                           /* scrolled out of sight */
""", """            continue;                           /* scrolled out of sight */
        if (ui_pref_dots(i)) {                  /* v103w: title, dots, description */
            char text[160];
            int sel, nd = ui_dot_info(i, &sel, text, sizeof(text));
            int top = cy - it[k].h / 2, x0 = view.x + ui_pr_mg, x1 = view.x + view.w - ui_pr_mg;

            if (ui_flash(i) > 0.0)
                ui_prefs_anim = 1;
            ui_label(x0, top + 22, i == 1 ? "Auto-hide duration" : ui_pref_title(i), ui_pr_px, 245, 245, 245, 255);
            ui_dots(x0 + UI_DOT_ON_R, x1 - UI_DOT_ON_R, top + 50, nd, sel);
            ui_fit_text(text, 13, x1 - x0);
            ui_label(x0, top + 76, text, 13, 220, 220, 220, 180);
            continue;
        }
""")

edit("click", """            } else if (row >= 0 && ui_pref_is_value(row)) {             /* v103r: open the page of choices */
""", """            } else if (row >= 0 && ui_pref_dots(row)) {                 /* v103w: a click picks the nearest dot */
                char text[160];
                int sel, nd = ui_dot_info(row, &sel, text, sizeof(text));
                int top = cy - it[k].h / 2;
                int x0 = view.x + ui_pr_mg + UI_DOT_ON_R, x1 = view.x + view.w - ui_pr_mg - UI_DOT_ON_R;

                if (y >= top + 34 && y < top + 66 && nd > 1)
                    ui_pref_choose(row, av_clip((int)((x - x0) * (double)(nd - 1) / FFMAX(x1 - x0, 1) + 0.5), 0, nd - 1));
            } else if (row >= 0 && ui_pref_is_value(row)) {             /* v103r: open the page of choices */
""")

# ---------------------------------------------------------------- the Sleep timer in the Playback panel
edit("sleep height", "    ui_pb_add(r, &n, UI_PB_SLEEP, 1, UI_PB_ROW);\n",
     "    ui_pb_add(r, &n, UI_PB_SLEEP, 1, UI_PB_ROW + 22);       /* v103w: room for the description */\n")

edit("sleep centre", """    hot = hot || row == ui_qs_drag;
""", """    hot = hot || row == ui_qs_drag;
    if (row == 1)
        rcy = r->y + UI_PB_ROW / 2;             /* v103w: the sleep row has a line under it */
""")

edit("sleep dots", """    tr.w = x1 - x0;
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 45);
    ui_pill(&tr);
    fill = tr;
    fill.w = t > 0.0 ? FFMAX((int)(tr.w * t), tr.h) : 0;
    SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255),
                           av_clip(cfg_bar_b + 60, 0, 255), hot ? 235 : 200);
    if (fill.w > 0)
        ui_pill(&fill);
""", """    tr.w = x1 - x0;
    if (row == 1) {                             /* v103w: dots, and what the chosen one does */
        int stop = ui_qs_stop_cur();
        char about[96];

        ui_dots(x0, x1, rcy, UI_QS_N, stop);
        if (stop == 0)
            snprintf(about, sizeof(about), "Playback carries on");
        else if (stop == 1)
            snprintf(about, sizeof(about), "Stops when this item ends");
        else
            snprintf(about, sizeof(about), "Pauses after %d minutes, fading out", ui_qs_min[stop]);
        ui_label(p->x + 20 + UI_Q_ICW, rcy + 24, about, 13, 220, 220, 220, 180);
    } else {
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 45);
        ui_pill(&tr);
        fill = tr;
        fill.w = t > 0.0 ? FFMAX((int)(tr.w * t), tr.h) : 0;
        SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255),
                               av_clip(cfg_bar_b + 60, 0, 255), hot ? 235 : 200);
        if (fill.w > 0)
            ui_pill(&fill);
    }
""")

open(P, "w", encoding="utf-8").write(s)
print("Done: %d edits" % edits)
