#!/usr/bin/env python3
# v103r: Preferences in the glass layout: header with back and search, value rows with their own page,
# category bar along the bottom, lighter glass. Needs v103q. Run inside ~/build/ffmpeg-6.1.1.
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
count = {"done": 0, "skip": 0, "fail": 0}

def fail(name, why):
    count["fail"] += 1
    print("FAILED:", name, why)

def edit(name, old, new):
    """Replace one exact piece of text, once."""
    global src
    if new in src:                      # already applied
        count["skip"] += 1
    elif src.count(old) == 1:
        src = src.replace(old, new)
        count["done"] += 1
    else:
        fail(name, "(found %d times)" % src.count(old))

def block(name, start, end, new):
    """Replace everything from the line `start` up to (not including) `end`."""
    global src
    if new in src:
        count["skip"] += 1
        return
    a = src.find(start)
    b = src.find(end, a + len(start)) if a >= 0 else -1
    if a < 0 or b < 0 or src.count(start) != 1:
        fail(name, "(start or end not found)")
        return
    src = src[:a] + new + src[b:]
    count["done"] += 1

edit("sub page state",
"""static int ui_prefs_cat = 0;                /* the category that shows (SC_...) */""",
"""static int ui_prefs_cat = 0;                /* the category that shows (SC_...) */
static int ui_pref_sub = -1;                /* v103r: the row whose own page of choices is open (-1 = none) */
static double ui_pref_sub_back = 0.0;       /* v103r: where the page was scrolled to, for the way back */""")

edit("title is the page name",
"""    return "Preferences";                       /* v90c: short: it sits above the categories */""",
"""    if (ui_pref_sub >= 0)                       /* v103r: the name of the page that shows */
        return ui_pref_title(ui_pref_sub);
    return ui_ps_q[0] ? "Search" : ui_cat_name[ui_prefs_cat];""")

edit("no veil over the header",
"""veil = av_clipd(ui_pg_off / 30.0, 0.0, 1.0);""",
"""veil = ui_theme_mode ? av_clipd(ui_pg_off / 30.0, 0.0, 1.0) : 0.0;  /* v103r: rows are cut at the header */""")

block("category bar places",
"static SDL_Rect ui_cat_rect(const SDL_Rect *p, int c)\n",
"static int ui_cat_at(const SDL_Rect *p, int x, int y)\n",
"""static SDL_Rect ui_cat_rect(const SDL_Rect *p, int c)
{
    SDL_Rect r = { 0, 0, 0, 0 };
    int w = (p->w - 16) / (SC_N - 2);           /* v103r: a bar along the bottom; two categories live in the Theme panel */

    if (c == SC_APPEARANCE || c == SC_COLOURS)
        return r;
    r.x = p->x + 8 + (c > SC_COLOURS ? c - 2 : c) * w;
    r.y = p->y + p->h - UI_PREF_FOOT + 3;
    r.w = w;
    r.h = UI_PREF_FOOT - 6;
    return r;
}

""")

edit("page of choices",
"""static int ui_pg_build(const SDL_Rect *view, UiPgItem *it, int max, int *total)
{
    int i, n = 0, y = UI_PREF_HEAD - UI_PG_INSET;       /* v90c: the first row starts under the header; the rows scroll behind it */
""",
"""/* v103r: a row with three or more choices shows the one that is on and opens its own page */
static int ui_pref_is_value(int row)
{
    const char *names[10];
    char store[10][32];
    int sel;

    if (ui_theme_mode || ui_pref_slider(row) || ui_pref_scrolls(row) || row == UI_ROW_PICKER || row == UI_ROW_BAR)
        return 0;
    return ui_pref_choices(row, names, store, &sel) >= 3;
}

static int ui_pg_build(const SDL_Rect *view, UiPgItem *it, int max, int *total)
{
    int i, n = 0, y = UI_PREF_HEAD - UI_PG_INSET;       /* v90c: the first row starts under the header; the rows scroll behind it */

    if (ui_pref_sub >= 0 && !ui_theme_mode && max > 0) {        /* v103r: one card, a line for each choice */
        const char *names[10];
        char store[10][32];
        int sel;

        it[0].row = ui_pref_sub;
        it[0].y = y + 8;
        it[0].h = ui_pref_choices(ui_pref_sub, names, store, &sel) * UI_PREF_ROW;
        *total = it[0].y + it[0].h + 10;
        return 1;
    }
""")

block("panel sizes",
"    if (avail >= 76 + UI_PREF_SHOWN * 52 + 52) {",
"    ui_pr_mg = ww < 560 ? 14 : 32;",
"""    if (avail >= 76 + UI_PREF_SHOWN * 52 + 66) {         /* v103r: full size: the bar has icons and names */
        ui_pr_head = 76;
        ui_pr_row = 52;
        ui_pr_foot = 66;
        ui_pr_px = 18;
        ui_pr_tpx = 24;
    } else if (avail >= 52 + UI_PREF_SHOWN * 34 + 44) {  /* a shorter window: smaller rows, icons only */
        ui_pr_head = 52;
        ui_pr_foot = 44;
        ui_pr_row = av_clip((avail - 96) / UI_PREF_SHOWN, 34, 52);
        ui_pr_px = ui_pr_row >= 40 ? 18 : 16;
        ui_pr_tpx = 20;
    } else {                                            /* a very small window */
        ui_pr_head = 44;
        ui_pr_foot = 32;
        ui_pr_row = FFMAX((avail - 76) / UI_PREF_SHOWN, 22);
        ui_pr_px = 14;
        ui_pr_tpx = 16;
    }
""")

edit("no side list",
"""    ui_pr_cw = ww < 700 ? 148 : 176;            /* v90c: room for an icon before each name */
    p.w = FFMIN((int)(ui_prefs_w + 0.5) + ui_pr_cw, ww - 16);""",
"""    ui_pr_cw = 0;                               /* v103r: the categories are along the bottom */
    p.w = FFMIN(FFMAX((int)(ui_prefs_w + 0.5), 680), ww - 16);""")

edit("rounded outline",
"""static void ui_prefs_draw(void)
{""",
"""/* v103r: a small angle, > (dir = 1) or < (dir = -1), two lines thick */
static void ui_angle(int x, int cy, int dir, int a)
{
    int d;

    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 245, 245, 245, a);
    for (d = 0; d < 2; d++) {
        SDL_RenderDrawLine(renderer, x - 3 * dir + d, cy - 6, x + 3 * dir + d, cy);
        SDL_RenderDrawLine(renderer, x + 3 * dir + d, cy, x - 3 * dir + d, cy + 6);
    }
}

/* v103r: a faint 1 px rounded outline, the edge of a pane of glass */
static void ui_rr_line(const SDL_Rect *t, int r, int a)
{
    SDL_FPoint pt[4 * 9 + 1];
    int c, s, n = 0;

    r = FFMIN(r, FFMIN(t->w, t->h) / 2);
    for (c = 0; c < 4; c++) {                   /* top left, top right, bottom right, bottom left */
        float cx = (c == 1 || c == 2) ? t->x + t->w - 1 - r : t->x + r;
        float cy = c >= 2 ? t->y + t->h - 1 - r : t->y + r;

        for (s = 0; s <= 8; s++) {
            double ang = M_PI + (c + s / 8.0) * M_PI / 2.0;

            pt[n].x = cx + (float)(r * cos(ang));
            pt[n].y = cy + (float)(r * sin(ang));
            n++;
        }
    }
    pt[n++] = pt[0];
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, a);
    SDL_RenderDrawLinesF(renderer, pt, n);
}

static void ui_prefs_draw(void)
{""")

edit("closing puts the sub page away",
"""        memset(knob_set, 0, sizeof(knob_set));""",
"""        memset(knob_set, 0, sizeof(knob_set));
        ui_pref_sub = -1;""")

edit("lighter glass",
"""    view = ui_pg_view(&p);
    ui_glass(&p, 28);
""",
"""    view = ui_pg_view(&p);
    if (cfg_solid) {
        ui_glass(&p, 28);
    } else {                                    /* v103r: a thinner veil, so the colours behind come through */
        int gr, gg, gb, ink = ui_ink_dark;

        ui_col_pick(cfg_glassc, &gr, &gg, &gb);
        ui_ink_dark = 0;
        ui_lg_src = ui_blur_tex[2];             /* the heavier blur (1/8 size), as frosted glass */
        ui_liquid(&p, 28, 22 + gr / 16, 24 + gg / 16, 28 + gb / 16, 85 + cfg_tint, 1);
        ui_lg_src = NULL;
        ui_ink_dark = ink;
        ui_rr_line(&p, (int)(28 * ui_round_k() + 0.5), 46);
    }
""")

block("header and bar",
"    if (!ui_theme_mode) {                       /* v90c: two headers",
"    n = ui_pg_build(&view, it, 16, &total);     /* the page",
"""    if (!ui_theme_mode) {                       /* v103r: the header: back, the page name, a line under it */
        int bs = FFMIN(40, UI_PREF_HEAD - 10), tx, room, tpx = ui_pr_tpx;
        SDL_Rect back = { p.x + 18, p.y + (UI_PREF_HEAD - bs) / 2, bs, bs };
        const char *tt = ui_pref_head_title(&p), *under = "Preferences";
        char line[128];

        SDL_SetRenderDrawColor(renderer, 255, 255, 255, ui_pf_in(&back, ui_prefs_mx, ui_prefs_my) ? 40 : 18);
        ui_pill(&back);
        ui_rr_line(&back, ui_round_k() > 0.5 ? bs / 2 : (int)(bs * ui_round_k()), 40);
        ui_ib_add(&back);
        ui_angle(back.x + bs / 2 - 1, back.y + bs / 2, -1, 235);
        tx = back.x + bs + 14;
        room = p.x + p.w - ui_pr_mg - 52 - tx;
        while (tpx > 14 && ui_text_width(tt, tpx) > room)
            tpx--;
        if (ui_prefs_hover >= 0 && ui_prefs_hover < UI_PREF_ROWS && ui_pref_hint[ui_prefs_hover][0] && ui_pref_sub < 0)
            under = ui_pref_hint[ui_prefs_hover];       /* the help of the row under the mouse */
        snprintf(line, sizeof(line), "%s", under);
        ui_fit_text(line, 13, FFMAX(room, 40));
        if (UI_PREF_HEAD >= 52) {
            ui_label(tx, p.y + UI_PREF_HEAD / 2 - 9, tt, tpx, 245, 245, 245, 255);
            ui_label(tx, p.y + UI_PREF_HEAD / 2 + 13, line, 13, 220, 220, 220, 170);
        } else
            ui_label(tx, p.y + UI_PREF_HEAD / 2, tt, tpx, 245, 245, 245, 255);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 40);
        SDL_RenderDrawLine(renderer, p.x + 1, p.y + p.h - UI_PREF_FOOT, p.x + p.w - 2, p.y + p.h - UI_PREF_FOOT);
    }
    for (c = 0; c < SC_N && !ui_theme_mode; c++) {      /* v103r: the categories, along the bottom */
        SDL_Rect r = ui_cat_rect(&p, c), mark;
        int on, hot, nud, big;

        if (!r.w)
            continue;
        on = c == ui_prefs_cat && !ui_ps_q[0];
        hot = c == ui_prefs_cat_hover;
        nud = ui_nudge(&ui_cat_nud[c & 15], hot, dt) / 2;
        big = UI_PREF_FOOT >= 60;               /* room for the name under the icon */
        mark.w = 42;
        mark.h = FFMIN(28, r.h);
        mark.x = r.x + (r.w - mark.w) / 2 + nud;
        mark.y = big ? r.y + 6 : r.y + (r.h - mark.h) / 2;
        if (on) {
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 235);
            ui_pill(&mark);
        }
        if (on)                                 /* a dark icon on the white mark */
            ui_icon(ui_cat_ic[c], mark.x + 13, mark.y + mark.h / 2, 16, cfg_bar_r / 3, cfg_bar_g / 3, cfg_bar_b / 3, 255);
        else
            ui_icon(ui_cat_ic[c], mark.x + 13, mark.y + mark.h / 2, 16, 245, 245, 245, hot ? 255 : 200);
        if (big)
            ui_label_c(r.x + r.w / 2 + nud, r.y + r.h - 11, ui_cat_name[c], 13, 245, 245, 245, on || hot ? 255 : 180);
    }

""")

edit("rows stay under the header",
"""    if (ui_theme_mode) {                        /* v103: the rows stay under the header */""",
"""    {                                           /* v103: the rows stay under the header (v103r: on every page) */""")

edit("lighter cards",
"""        SDL_SetRenderDrawColor(renderer, 0, 0, 0, 42);
        ui_rr_fill(&card, (int)(16 * ui_round_k()));
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 24);""",
"""        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 17);    /* v103r: a lighter pane with a thin edge */
        ui_rr_fill(&card, (int)(18 * ui_round_k()));
        ui_rr_line(&card, (int)(18 * ui_round_k() + 0.5), 38);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 30);""")

edit("draw the page of choices",
"""        if (i == UI_ROW_PICKER) {
            SDL_Rect q;
""",
"""        if (i == ui_pref_sub && !ui_theme_mode) {       /* v103r: the choices, a line each; a tick on the one that is on */
            static double nv[10];
            const char *names[10];
            char store[10][32];
            int sel, m, nc = ui_pref_choices(i, names, store, &sel), top = cy - it[k].h / 2;
            int x0 = view.x + ui_pr_mg, x1 = view.x + view.w - ui_pr_mg;

            for (m = 0; m < nc && m < 10; m++) {
                int ly = top + m * UI_PREF_ROW + UI_PREF_ROW / 2;
                int over = ui_prefs_hover == i && ui_prefs_my >= ly - UI_PREF_ROW / 2 && ui_prefs_my < ly + UI_PREF_ROW / 2;

                ui_label(x0 + ui_nudge(&nv[m], over, dt), ly, names[m], ui_pr_px, 245, 245, 245, over || m == sel ? 255 : 205);
                if (m == sel) {                 /* the tick: two short lines in the accent */
                    int d;

                    SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255),
                                           av_clip(cfg_bar_b + 40, 0, 255), 255);
                    for (d = 0; d < 2; d++) {
                        SDL_RenderDrawLine(renderer, x1 - 16, ly + d, x1 - 11, ly + 5 + d);
                        SDL_RenderDrawLine(renderer, x1 - 11, ly + 5 + d, x1 - 1, ly - 5 + d);
                    }
                }
                if (m) {
                    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 30);
                    SDL_RenderDrawLine(renderer, x0, ly - UI_PREF_ROW / 2, x1, ly - UI_PREF_ROW / 2);
                }
            }
            continue;
        }
        if (i == UI_ROW_PICKER) {
            SDL_Rect q;
""")

edit("no row icons",
"""        ui_icon(pic[i], view.x + ui_pr_mg + nudge, cy, av_clip(ui_pr_px, 14, 22), 245, 245, 245, gr ? 70 : (i == ui_prefs_hover ? 255 : 170));
        ui_label(view.x + ui_pr_mg + UI_PREF_ICW + nudge, cy, ui_pref_title(i), ui_pr_px, 245, 245, 245,
                 gr ? 80 : (i == ui_prefs_hover ? 255 : 210));""",
"""        if (ui_theme_mode)                      /* v103r: the Preferences rows are names only */
            ui_icon(pic[i], view.x + ui_pr_mg + nudge, cy, av_clip(ui_pr_px, 14, 22), 245, 245, 245, gr ? 70 : (i == ui_prefs_hover ? 255 : 170));
        ui_label(view.x + ui_pr_mg + (ui_theme_mode ? UI_PREF_ICW : 0) + nudge, cy, ui_pref_title(i), ui_pr_px, 245, 245, 245,
                 gr ? 80 : (i == ui_prefs_hover ? 255 : 210));
        if (ui_pref_is_value(i)) {              /* v103r: the choice that is on, and an arrow to its page */
            const char *names[10];
            char store[10][32];
            int sel, x1 = view.x + view.w - ui_pr_mg;

            ui_pref_choices(i, names, store, &sel);
            if (sel >= 0)
                ui_label(x1 - 18 - ui_text_width(names[sel], ui_pr_px), cy, names[sel], ui_pr_px, 235, 235, 235, 190);
            ui_angle(x1 - 6, cy, 1, i == ui_prefs_hover ? 255 : 180);
            continue;
        }""")

block("old footer line goes",
"    /* v103q: the line of help of the row under the mouse",
"}\n\n/* Mouse events while the panel is open.",
"    /* v103r: the line of help is in the header */\n")

edit("header clicks and sub page clicks",
"""        } else if (!ui_theme_mode && ui_ps_click(&p, x, y)) {
            ui_cp_blur();                       /* v83: the search box or its x took the click */""",
"""        } else if (!ui_theme_mode && ui_ps_click(&p, x, y)) {
            ui_cp_blur();                       /* v83: the search box or its x took the click */
            if (ui_ps_focus)
                ui_pref_sub = -1;
        } else if (!ui_theme_mode && y < p.y + UI_PREF_HEAD) {  /* v103r: the header: only Back does something */
            int bs = FFMIN(40, UI_PREF_HEAD - 10);
            SDL_Rect back = { p.x + 18, p.y + (UI_PREF_HEAD - bs) / 2, bs, bs };

            if (ui_pf_in(&back, x, y)) {
                if (ui_pref_sub >= 0) {         /* from a page of choices to the page it came from */
                    ui_pref_sub = -1;
                    ui_pg_off = ui_pg_tgt = ui_pref_sub_back;
                } else if (ui_ps_q[0])
                    ui_ps_close();
                else
                    ui_prefs_open = 0;
            }""")

edit("a category leaves the sub page",
"""            if (cat != ui_prefs_cat) {          /* another category: its page starts at the top */""",
"""            if (cat != ui_prefs_cat || ui_pref_sub >= 0) {     /* another category: its page starts at the top */
                ui_pref_sub = -1;""")

edit("pick or open",
"""        } else {
            ui_cp_blur();
            if (row >= 0 && ui_pref_slider(row)) {""",
"""        } else {
            ui_cp_blur();
            if (row >= 0 && row == ui_pref_sub && !ui_theme_mode) {     /* v103r: a choice on its page */
                int m = (y - (cy - it[k].h / 2)) / FFMAX(UI_PREF_ROW, 1);

                ui_pref_choose(row, m);
                ui_pref_sub = -1;
                ui_pg_off = ui_pg_tgt = ui_pref_sub_back;
            } else if (row >= 0 && ui_pref_is_value(row)) {             /* v103r: open the page of choices */
                ui_pref_sub_back = ui_pg_tgt;
                ui_pref_sub = row;
                ui_pg_off = ui_pg_tgt = 0.0;
            } else if (row >= 0 && ui_pref_slider(row)) {""")

edit("no rows behind the header",
"""    if (x >= view.x && x < view.x + view.w && y >= view.y && y < view.y + view.h)
        for (k = 0; k < n; k++)""",
"""    if (x >= view.x && x < view.x + view.w && y >= p.y + UI_PREF_HEAD && y < view.y + view.h)   /* v103r */
        for (k = 0; k < n; k++)""")

edit("keys of the sub page",
"""    if (ui_theme_mode && ev->type == SDL_TEXTINPUT)
        return 1;                               /* v103: the Theme panel has no search */""",
"""    if (ui_theme_mode && ev->type == SDL_TEXTINPUT)
        return 1;                               /* v103: the Theme panel has no search */
    if (ui_pref_sub >= 0 && ev->type == SDL_KEYDOWN &&          /* v103r: Esc or Backspace goes back a page */
        (ev->key.keysym.sym == SDLK_ESCAPE || ev->key.keysym.sym == SDLK_BACKSPACE)) {
        ui_pref_sub = -1;
        ui_pg_off = ui_pg_tgt = ui_pref_sub_back;
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (ev->type == SDL_TEXTINPUT && isalnum((unsigned char)ev->text.text[0]))
        ui_pref_sub = -1;                       /* typing searches every page */""")

edit("rows stop at the bar",
"""        body.h = p.h - UI_PREF_HEAD;""",
"""        body.h = p.h - UI_PREF_HEAD - UI_PREF_FOOT;""")

if count["fail"]:
    print("Nothing written.", count)
    sys.exit(1)
open(PATH, "w", encoding="utf-8").write(src)
print("applied %(done)d, already there %(skip)d, failed %(fail)d" % count)
