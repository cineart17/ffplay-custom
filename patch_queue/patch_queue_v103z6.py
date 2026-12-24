#!/usr/bin/env python3
"""v103z6: Auto-hide and Scroll action as side by side cards. Run from ~/build/ffmpeg-6.1.1."""
import sys
from pathlib import Path

F = Path("fftools/ffplay.c")
s = F.read_text()
MARK = "/* v103z6 */"
if MARK in s:
    sys.exit("Already applied")

def patch(name, old, new):
    global s
    n = s.count(old)
    if n != 1:
        sys.exit(f"FAILED: {name} (found {n} times). Nothing was written.")
    s = s.replace(old, new)
    print("ok:", name)

if "/* v103z5 */" not in s:
    sys.exit("Apply v103z5 first")

patch("the two rows count as cards",
      "return row == ui_tile_row[0] || row == ui_tile_row[1] || row == ui_tile_row[2];",
      "return row == ui_tile_row[0] || row == ui_tile_row[1] || row == ui_tile_row[2] || row == 1 || row == 6;")

patch("where the two cards go", "/* The rows of the category that shows, in the order of the settings table */\n",
      """/* v103z6: Auto-hide duration (0) and Scroll action (1), side by side under the tiles */
#define UI_PG_PAIR_H 132
static SDL_Rect ui_pg_pair(const SDL_Rect *view, int k)
{
    SDL_Rect r = ui_pg_tile(view, 0);
    int wide = view->w - 2 * (ui_pr_mg - UI_CARD_OUT);

    r.y += r.h + UI_PG_TILE_GAP;
    r.w = (wide - UI_PG_TILE_GAP) / 2;
    r.h = UI_PG_PAIR_H;
    r.x += k * (r.w + UI_PG_TILE_GAP);
    return r;
}

/* The rows of the category that shows, in the order of the settings table */
""")

patch("room for them", "y += UI_PG_TILE_H + 8;                  /* v103u */",
      "y += UI_PG_TILE_H + 8 + UI_PG_PAIR_H + UI_PG_TILE_GAP;     /* v103u, v103z6 */")

patch("slider length follows its card",
      "    *x1 = *x0 + FFMAX(FFMIN(UI_HIDE_W, view->w - 2 * ui_pr_mg - 80), 70);\n",
      """    *x1 = *x0 + FFMAX(FFMIN(UI_HIDE_W, view->w - 2 * ui_pr_mg - 80), 70);
    if (ui_pg_tiles_on()) {                     /* v103z6 */
        SDL_Rect c = ui_pg_pair(view, 0);

        *x0 = c.x + 16;
        *x1 = c.x + c.w - 16;
    }
""")

patch("declare the slider geometry early", "static void ui_sl_drag_to(const SDL_Rect *p, int r, int x)\n{\n",
      "static void ui_hide_geom(const SDL_Rect *view, int *x0, int *x1);\nstatic void ui_sl_drag_to(const SDL_Rect *p, int r, int x)\n{\n")
patch("dragging uses it",
      "        x0 = p->x + ui_pr_mg;\n        x1 = x0 + FFMAX(FFMIN(320, p->w - 2 * ui_pr_mg - 80), 70);\n",
      "        ui_hide_geom(p, &x0, &x1);              /* v103z6 */\n")

patch("draw the two cards", "    for (k = 0; k < n; k++) {\n        static const int pic[UI_PREF_ROWS]",
      """    if (ui_pg_tiles_on()) {                     /* v103z6: the two large cards */
        static const int icon[3] = { UI_IC_SKIP, UI_IC_VOLUME, UI_IC_GRID };
        static const char *const name[3] = { "Seek", "Volume", "Navigate" };
        int radius = (int)(18 * ui_round_k() + 0.5), c, sel, bx0, bx1;
        SDL_Rect a = ui_pg_pair(&view, 0), b = ui_pg_pair(&view, 1), bar, fill, seg;
        char text[160], value[32];

        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 17);
        ui_rr_fill(&a, radius);
        ui_rr_fill(&b, radius);
        ui_rr_line(&a, radius, 38);
        ui_rr_line(&b, radius, 38);

        ui_label(a.x + 16, a.y + 22, "Auto-hide duration", 16, 245, 245, 245, 255);
        ui_sl_text(UI_HIDE_ROW, value, sizeof(value));
        ui_label(a.x + 16, a.y + 57, value, 24, 245, 245, 245, 255);
        ui_hide_geom(&view, &bx0, &bx1);
        bar.x = bx0;
        bar.w = bx1 - bx0;
        bar.h = ui_pref_drag == UI_HIDE_ROW ? 9 : 7;
        bar.y = a.y + 96 - bar.h / 2;
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 45);
        ui_pill(&bar);
        fill = bar;
        fill.w = FFMAX((int)(bar.w * av_clipd(ui_sl_t(UI_HIDE_ROW), 0.0, 1.0)), bar.h);
        SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255),
                               av_clip(cfg_bar_b + 60, 0, 255), 230);
        ui_pill(&fill);

        ui_label(b.x + 16, b.y + 22, "Scroll action", 16, 245, 245, 245, 255);
        ui_dot_info(UI_CH_ROW, &sel, text, sizeof(text));
        for (c = 0; c < 3; c++) {
            int on = c == sel, ink = on ? 30 : 245;

            seg.x = b.x + 10 + c * (b.w - 20) / 3 + 2;
            seg.w = (b.w - 20) / 3 - 4;
            seg.y = b.y + 44;
            seg.h = b.h - 54;
            SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, on ? 225 : ui_pf_in(&seg, ui_prefs_mx, ui_prefs_my) ? 40 : 18);
            ui_rr_fill(&seg, (int)(14 * ui_round_k() + 0.5));
            ui_icon(icon[c], seg.x + seg.w / 2 - 11, seg.y + 28, 22, ink, ink, ink, 255);
            ui_label_c(seg.x + seg.w / 2, seg.y + 57, name[c], 13, ink, ink, ink, 255);
        }
    }

    for (k = 0; k < n; k++) {
        static const int pic[UI_PREF_ROWS]""")

patch("clicks on the two cards",
      "                    ui_pref_choose(ui_tile_row[t], idx);\n                }\n            }\n",
      """                    ui_pref_choose(ui_tile_row[t], idx);
                }
            }
            {                                   /* v103z6 */
                SDL_Rect a = ui_pg_pair(&view, 0), b = ui_pg_pair(&view, 1);

                if (ui_pf_in(&a, x, y) && y >= a.y + 76) {
                    ui_pref_drag = UI_HIDE_ROW;
                    SDL_CaptureMouse(SDL_TRUE);
                    ui_sl_drag_to(&view, UI_HIDE_ROW, x);
                } else if (ui_pf_in(&b, x, y) && y >= b.y + 44)
                    ui_pref_choose(UI_CH_ROW, av_clip((x - b.x - 10) * 3 / FFMAX(b.w - 20, 1), 0, 2));
            }
""")

patch("the wheel still adjusts Auto-hide", "        if (ui_theme_mode && ui_prefs_my >= ui_theme_strip(&p).y",
      """        if (ui_pg_tiles_on()) {                 /* v103z6 */
            SDL_Rect v = ui_pg_view(&p), a = ui_pg_pair(&v, 0);

            if (ui_pf_in(&a, ui_prefs_mx, ui_prefs_my))
                r = UI_HIDE_ROW;
        }
        if (ui_theme_mode && ui_prefs_my >= ui_theme_strip(&p).y""")

patch("search shows the scroll choices on the row",
      "if (ui_pref_dots(row) || ui_theme_mode ||", "if (row == UI_CH_ROW || ui_pref_dots(row) || ui_theme_mode ||")

F.write_text(s)
print("Done: v103z6")
