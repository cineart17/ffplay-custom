#!/usr/bin/env python3
# v103u: Preferences > General opens with three square tiles (Fullscreen, Layout, Home button). Needs v103t.
# Run from ~/build/ffmpeg-6.1.1
import sys

P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
edits = 0

if "UI_PG_TILE_H" in s:
    sys.exit("Already applied: v103u")
if "UI_ROW_SHUF" not in s:
    sys.exit("FAILED (nothing written): v103t is not applied")


def edit(name, old, new):
    global s, edits
    n = s.count(old)
    if n != 1:
        sys.exit("FAILED (nothing written): %s: expected 1 match, found %d" % (name, n))
    s = s.replace(old, new)
    edits += 1


# which rows are tiles, and where the tiles sit
edit("helpers", """/* The rows of the category that shows, in the order of the settings table */
""", """/* v103u: the switches of the General page are square tiles at its top */
#define UI_PG_TILE_H 88         /* height of a tile */
#define UI_PG_TILE_GAP 10       /* space between tiles */
#define UI_PG_TILES 3
static const int ui_tile_row[UI_PG_TILES] = { 2, 14, 15 };     /* start in fullscreen, interface layout, home button */

static int ui_pg_tiles_on(void)
{
    return !ui_theme_mode && ui_pref_sub < 0 && !ui_ps_q[0] && ui_prefs_cat == SC_GENERAL;
}

static int ui_is_tile_row(int row)
{
    return row == ui_tile_row[0] || row == ui_tile_row[1] || row == ui_tile_row[2];
}

/* Tile k on the screen (it scrolls with the page) */
static SDL_Rect ui_pg_tile(const SDL_Rect *view, int k)
{
    SDL_Rect r;
    int left = view->x + ui_pr_mg - UI_CARD_OUT;
    int wide = view->w - 2 * (ui_pr_mg - UI_CARD_OUT);

    r.w = (wide - (UI_PG_TILES - 1) * UI_PG_TILE_GAP) / UI_PG_TILES;
    r.h = UI_PG_TILE_H;
    r.x = left + k * (r.w + UI_PG_TILE_GAP);
    r.y = view->y + UI_PREF_HEAD - UI_PG_INSET + 4 - (int)(ui_pg_off + 0.5);
    return r;
}

/* The rows of the category that shows, in the order of the settings table */
""")

# room for the tiles, and their rows leave the list
edit("room", """    for (i = 0; i < SETTINGS_N && n < max; i++) {
        const Setting *s = &settings_table[i];
""", """    if (ui_pg_tiles_on())
        y += UI_PG_TILE_H + 8;                  /* v103u */

    for (i = 0; i < SETTINGS_N && n < max; i++) {
        const Setting *s = &settings_table[i];
""")
edit("skip rows", """            continue;                           /* v83: while something is typed, the page shows what matches, whatever the category */
""", """            continue;                           /* v83: while something is typed, the page shows what matches, whatever the category */
        if (ui_pg_tiles_on() && ui_is_tile_row(s->row))
            continue;                           /* v103u: shown as a tile */
""")

# a search result that is a tile: go to the top of the page
edit("jump", """    ui_flash_row = row;
""", """    if (ui_pg_tiles_on() && ui_is_tile_row(row))
        ui_pg_off = ui_pg_tgt = 0.0;            /* v103u */
    ui_flash_row = row;
""")

# drawing
edit("draw", """    for (k = 0; k < n; k++) {
        static const int pic[UI_PREF_ROWS]""", """    if (ui_pg_tiles_on()) {                     /* v103u: the tiles */
        static double nv[UI_PG_TILES];
        static const int icon[UI_PG_TILES] = { UI_IC_EXPAND, UI_IC_FILE, UI_IC_HOME };
        static const char *const name[UI_PG_TILES] = { "Fullscreen", "Layout", "Home button" };
        int t, ar = av_clip(cfg_bar_r + 40, 0, 255), ag = av_clip(cfg_bar_g + 40, 0, 255), ab = av_clip(cfg_bar_b + 40, 0, 255);

        for (t = 0; t < UI_PG_TILES; t++) {
            SDL_Rect r = ui_pg_tile(&view, t);
            int on = t == 0 ? cfg_fullscreen : t == 1 ? cfg_tabs : cfg_home && cfg_tabs;
            int can = t != 2 || cfg_tabs;       /* the Home button needs tabs */
            int hot = can && ui_pf_in(&r, ui_prefs_mx, ui_prefs_my) && ui_prefs_my >= body.y && ui_prefs_my < body.y + body.h;
            int up = ui_nudge(&nv[t], hot, dt) / 2, cx = r.x + r.w / 2;
            int a = !can ? 80 : hot ? 255 : 215, radius = (int)(18 * ui_round_k() + 0.5);
            const char *state = t == 0 ? (on ? "On at start" : "Off at start") : t == 1 ? (on ? "Tabs" : "Classic") : on ? "On" : "Off";

            SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
            if (on)                             /* lit in the accent colour while on */
                SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 70);
            else
                SDL_SetRenderDrawColor(renderer, 255, 255, 255, 17);
            ui_rr_fill(&r, radius);
            ui_rr_line(&r, radius, ui_flash(ui_tile_row[t]) > 0.0 ? 200 : 38);
            if (ui_flash(ui_tile_row[t]) > 0.0)
                ui_prefs_anim = 1;
            ui_icon(icon[t], cx - 12, r.y + 24 - up, 24, on ? ar : 245, on ? ag : 245, on ? ab : 245, a);
            ui_label_c(cx, r.y + 51 - up, name[t], 16, 245, 245, 245, a);
            ui_label_c(cx, r.y + 70 - up, state, 13, 220, 220, 220, !can ? 80 : 170);
        }
    }

    for (k = 0; k < n; k++) {
        static const int pic[UI_PREF_ROWS]""")

# clicks
edit("click", """        } else if (row == UI_ROW_BAR) {
            SDL_Rect q;

            ui_cp_blur();""", """        } else if (ui_pg_tiles_on() && row < 0 && y >= p.y + UI_PREF_HEAD && y < view.y + view.h) {
            int t;                              /* v103u: a click on a tile flips it */

            ui_cp_blur();
            for (t = 0; t < UI_PG_TILES; t++) {
                SDL_Rect r = ui_pg_tile(&view, t);

                if (ui_pf_in(&r, x, y)) {
                    /* choice 1 is "on", except the layout row, where choice 0 is Tabs */
                    int idx = t == 0 ? !cfg_fullscreen : t == 1 ? cfg_tabs : !cfg_home;

                    ui_pref_choose(ui_tile_row[t], idx);
                }
            }
        } else if (row == UI_ROW_BAR) {
            SDL_Rect q;

            ui_cp_blur();""")

open(P, "w", encoding="utf-8").write(s)
print("Done: %d edits" % edits)
