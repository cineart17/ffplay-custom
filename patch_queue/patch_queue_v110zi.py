#!/usr/bin/env python3
# v110zi: every on/off setting is a card in a grid. Run in ~/build/ffmpeg-6.1.1
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
if "ui_is_card" in s:
    sys.exit("v110zi already applied")
n = 0

def edit(old, new):
    # replace exactly one match, else stop before anything is written
    global s, n
    if s.count(old) != 1:
        sys.exit("FAILED (nothing written): %r found %d times" % (old[:70], s.count(old)))
    s = s.replace(old, new)
    n += 1

# a row now knows its grid column (cols = 0: an ordinary full-width row)
edit("typedef struct { int row, y, h; } UiPgItem;", "typedef struct { int row, y, h, col, cols; } UiPgItem;")

edit("static int ui_pg_build(const SDL_Rect *view, UiPgItem *it, int max, int *total)\n{", r'''#define UI_CARD_H 118

/* v110zi: is this row an on/off card? */
static int ui_is_card(int row)
{
    const char *names[10];
    char store[10][32];
    int sel;

    if (ui_theme_mode || ui_pref_sub >= 0 || ui_ps_q[0] || (ui_pg_tiles_on() && ui_is_tile_row(row)) ||
        row == UI_ROW_PICKER || row == UI_ROW_BAR || ui_pref_dots(row) || ui_pref_slider(row))
        return 0;
    return ui_pref_switch(names, ui_pref_choices(row, names, store, &sel));
}

/* where a card is on the screen: four to a row, two when narrow */
static SDL_Rect ui_card_rect(const SDL_Rect *view, const UiPgItem *it)
{
    int left = view->x + ui_pr_mg - UI_CARD_OUT;
    int wide = view->w - 2 * (ui_pr_mg - UI_CARD_OUT);
    SDL_Rect r;

    r.w = (wide - (it->cols - 1) * 10) / it->cols;
    r.h = it->h;
    r.x = left + it->col * (r.w + 10);
    r.y = view->y + it->y - (int)(ui_pg_off + 0.5);
    return r;
}

static int ui_pg_build(const SDL_Rect *view, UiPgItem *it, int max, int *total)
{''')

# lay the cards side by side
edit("        it[0].row = ui_pref_sub;\n", "        it[0].row = ui_pref_sub;\n        it[0].col = it[0].cols = 0;\n")
edit("    int first = 1;\n", "    int first = 1, col = 0, cols = view->w >= 800 ? 4 : 2;\n")
edit("        if (!ui_theme_mode && !ui_ps_q[0] && first) {\n",
     "        if (col && !ui_is_card(s->row)) {       /* close an unfinished line of cards */\n"
     "            y += UI_CARD_H + 10;\n"
     "            col = 0;\n"
     "        }\n"
     "        if (!ui_theme_mode && !ui_ps_q[0] && first) {\n")
edit("        it[n].row = s->row;\n        it[n].y = y;\n",
     "        it[n].col = it[n].cols = 0;\n"
     "        if (ui_is_card(s->row)) {\n"
     "            it[n].row = s->row;\n"
     "            it[n].y = y;\n"
     "            it[n].h = UI_CARD_H;\n"
     "            it[n].col = col;\n"
     "            it[n++].cols = cols;\n"
     "            if (++col == cols) {\n"
     "                col = 0;\n"
     "                y += UI_CARD_H + 10;\n"
     "            }\n"
     "            continue;\n"
     "        }\n"
     "        it[n].row = s->row;\n        it[n].y = y;\n")
edit("        y += it[n++].h;\n    }\n", "        y += it[n++].h;\n    }\n    if (col)\n        y += UI_CARD_H + 10;\n")

# no group backing or group title behind the cards
edit("if (!ui_theme_mode && !ui_ps_q[0] && ui_pg_head(s->row))", "if (!ui_theme_mode && !ui_ps_q[0] && !ui_is_card(s->row) && ui_pg_head(s->row))")
edit("        if (it[k].row == UI_ROW_PICKER || it[k].row == UI_ROW_BAR)\n            continue; ",
     "        if (it[k].row == UI_ROW_PICKER || it[k].row == UI_ROW_BAR || it[k].cols)\n            continue; ")
edit("it[last_k + 1].row != UI_ROW_BAR &&\n", "it[last_k + 1].row != UI_ROW_BAR && !it[last_k + 1].cols &&\n")

# draw a card
edit("        i = it[k].row;\n        cy = ui_pg_ccy(&view, &it[k]);          /* v97 */\n        if (cy + it[k].h / 2 < p.y || cy - it[k].h / 2 > p.y + p.h)\n            continue;                           /* scrolled out of sight */\n",
     "        i = it[k].row;\n        cy = ui_pg_ccy(&view, &it[k]);          /* v97 */\n        if (cy + it[k].h / 2 < p.y || cy - it[k].h / 2 > p.y + p.h)\n            continue;                           /* scrolled out of sight */\n" + r'''        if (it[k].cols) {                       /* v110zi: icon, state and switch on top, name and line below */
            static double kn[UI_PREF_ROWS];
            const char *names[10], *w = ui_pref_hint[i];
            char store[10][32], line[96];
            int sel, on, rad = (int)(18 * ui_round_k() + 0.5), ty, lines;
            int hot = i == ui_prefs_hover;
            SDL_Rect r = ui_card_rect(&view, &it[k]), sw, knob;

            ui_pref_choices(i, names, store, &sel);
            on = sel >= 0 && !strcmp(names[sel], "On");
            kn[i] += (on - kn[i]) * (1.0 - exp(-dt / 0.06));
            if (fabs(on - kn[i]) < 0.01)
                kn[i] = on;
            else
                ui_prefs_anim = 1;
            SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, (on ? 28 : 17) + (hot ? 10 : 0));
            ui_rr_fill(&r, rad);
            ui_rr_line(&r, rad, ui_flash(i) > 0.0 ? 200 : 38);
            if (ui_flash(i) > 0.0)
                ui_prefs_anim = 1;
            ui_icon(pic[i], r.x + 27, r.y + 27, 26, 245, 245, 245, 235);
            sw.w = 44;
            sw.h = 24;
            sw.x = r.x + r.w - 14 - sw.w;
            sw.y = r.y + 15;
            SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
            if (on)
                SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 235);
            else
                SDL_SetRenderDrawColor(renderer, 255, 255, 255, 50);
            ui_rr_fill(&sw, (int)(9 * ui_round_k() + 0.5));
            knob.w = knob.h = 18;
            knob.x = sw.x + 3 + (int)(20 * kn[i] + 0.5);
            knob.y = sw.y + 3;
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 245);
            ui_rr_fill(&knob, (int)(6 * ui_round_k() + 0.5));
            ui_label(sw.x - 8 - ui_text_width(on ? "On" : "Off", 13), sw.y + 12, on ? "On" : "Off", 13, 245, 245, 245, 190);
            snprintf(line, sizeof(line), "%s", ui_pref_title(i));
            ui_fit_text(line, 14, r.w - 28);
            ui_label(r.x + 14, r.y + 62, line, 14, 245, 245, 245, 255);
            for (ty = r.y + 82, lines = 0; w && *w && lines < 2; ty += 17, lines++) {   /* wrap in two lines */
                size_t len = 0, fit = 0;

                line[0] = 0;
                while (w[len] && len < sizeof(line) - 1) {
                    line[len] = w[len];
                    len++;
                    line[len] = 0;
                    if (!w[len] || w[len] == ' ') {
                        if (ui_text_width(line, 12) > r.w - 28)
                            break;
                        fit = len;
                    }
                }
                if (!fit)
                    fit = len;
                line[fit] = 0;
                if (lines == 1 && w[fit])
                    ui_fit_text(line, 12, r.w - 40);
                ui_label(r.x + 14, ty, line, 12, 225, 225, 225, 180);
                w += fit;
                while (*w == ' ')
                    w++;
            }
            continue;
        }
''')

# the mouse finds a card by its column too, and a click flips it
edit("            if (y >= ui_pg_cy(&view, &it[k]) - it[k].h / 2 && y < ui_pg_cy(&view, &it[k]) - it[k].h / 2 + it[k].h) {\n                row = it[k].row;",
     "            if (y >= ui_pg_cy(&view, &it[k]) - it[k].h / 2 && y < ui_pg_cy(&view, &it[k]) - it[k].h / 2 + it[k].h) {\n"
     "                if (it[k].cols) {\n"
     "                    SDL_Rect r = ui_card_rect(&view, &it[k]);\n\n"
     "                    if (x < r.x || x >= r.x + r.w)\n"
     "                        continue;               /* another column */\n"
     "                }\n"
     "                row = it[k].row;")
edit("        } else if (ui_theme_mode && y < p.y + UI_PREF_HEAD) {     /* v103: a preset */\n",
     "        } else if (row >= 0 && ui_is_card(row)) {   /* v110zi: flip the switch */\n"
     "            const char *names[10];\n"
     "            char store[10][32];\n"
     "            int sel;\n\n"
     "            ui_cp_blur();\n"
     "            ui_pref_choices(row, names, store, &sel);\n"
     "            ui_pref_choose(row, sel == 0);      /* two choices: take the other one */\n"
     "        } else if (ui_theme_mode && y < p.y + UI_PREF_HEAD) {     /* v103: a preset */\n")

open(P, "w", encoding="utf-8").write(s)
print("v110zi applied: %d edits" % n)
