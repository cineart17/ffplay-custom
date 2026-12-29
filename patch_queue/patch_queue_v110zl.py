#!/usr/bin/env python3
# v110zl: Playing section choice and slider cards, as in the HTML twin
import sys, os
P = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/build/ffmpeg-6.1.1/fftools/ffplay.c")
s = open(P).read()
if "v110zl" in s:
    sys.exit("already applied, nothing changed")
E = []
def edit(old, new):
    E.append((old, new))

CARDS = r'''/* v110zl: the cards of the Playing section, drawn as in the HTML twin */
#define UI_CC 200               /* 200 Resume, 201 Resume files over, 202 queue end, 203 Dropped files */

static const struct { const char *name, *line, *icon; int n; const char *opt[3], *ic[3]; } ui_cc[4] = {
    { "Resume", "Reopening a file part-way through.", "M7 5l12 7-12 7z", 3, { "Off", "Ask", "Auto" },
      { "M12 4a8 8 0 100 16 8 8 0 000-16zM6.5 6.5l11 11", "M9 9a3 3 0 115 2c-1.2.9-2 1.5-2 3M12 18v.1",
        "M4 12a8 8 0 108-8 8 8 0 00-6 3M5 3v4h4M10 9l5 3-5 3z" } },
    { "Resume files over", "Shorter files start from the beginning.", "M12 3a9 9 0 100 18 9 9 0 000-18zM12 7v5l4 2", 0 },
    { "When the queue ends", "After the last item plays.", "M4 5h16v14H4zM9 12h6", 3, { "Stay", "Close tab", "Quit" },
      { "M4 5h16v14H4zM9 12h6", "M4 5h16v14H4zM9 9l6 6M15 9l-6 6", "M12 3v9M7 6a8 8 0 1010 0" } },
    { "Dropped files", "Files dragged onto the window.", "M4 6h11M4 12h11M4 18h7M19 14v6M16 17h6", 2, { "Play", "Add to queue" },
      { "M7 5l12 7-12 7z", "M4 6h11M4 12h11M4 18h7M19 14v6M16 17h6" } },
};

static int ui_cc_value(int c)
{
    int i, v = 0;

    if (c == 0)
        return !cfg_resume ? 0 : cfg_resume_ask ? 1 : 2;
    if (c == 2)
        return av_clip(cfg_queue_end, 0, 2);
    if (c == 3)
        return cfg_drop_add != 0;
    for (i = 0; i < 6; i++)
        if (cfg_resume_min >= ui_res_mins[i])
            v = i;
    return v;
}

static void ui_cc_draw(int c, const SDL_Rect *r)
{
    static const char *const mins[6] = { "Any", "5 min", "10 min", "20 min", "30 min", "1 hour" };
    int rad = (int)(18 * ui_round_k() + 0.5), v = ui_cc_value(c), i;
    int dim = c == 1 && !cfg_resume, a = dim ? 115 : 255;

    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, dim ? 8 : 17);
    ui_rr_fill(r, rad);
    ui_rr_line(r, rad, dim ? 18 : 38);
    ui_path_icon(ui_cc[c].icon, r->x + 14, r->y + 18, 26, dim ? 110 : 242);
    ui_label(r->x + 50, r->y + 23, ui_cc[c].name, 14, 255, 255, 255, a);
    ui_label(r->x + 50, r->y + 40, ui_cc[c].line, 12, 255, 255, 255, a * 74 / 100);

    if (c == 1) {                               /* the slider and its value */
        SDL_Rect t = { r->x + 14, r->y + 87, r->w - 28, 6 }, f = t, k = { 0, r->y + 83, 14, 14 };

        ui_label(r->x + r->w - 14 - ui_text_width(mins[v], 19), r->y + 31, mins[v], 19, 255, 255, 255, a);
        k.x = t.x + (t.w - k.w) * v / 5;
        f.w = k.x + 7 - t.x;
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, a / 4);
        ui_rr_fill(&t, 3);
        SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, a);
        ui_rr_fill(&f, 3);
        ui_rr_fill(&k, 7);
        return;
    }
    for (i = 0; i < ui_cc[c].n; i++) {          /* the buttons */
        int n = ui_cc[c].n, w = (r->w - 28 - 6 * (n - 1)) / n;
        SDL_Rect b = { r->x + 14 + i * (w + 6), r->y + 62, w, 42 };
        int tw = ui_text_width(ui_cc[c].opt[i], 12), x = b.x + (w - tw - 24) / 2;
        int hot = ui_prefs_mx >= b.x && ui_prefs_mx < b.x + w && ui_prefs_my >= b.y && ui_prefs_my < b.y + b.h;
        int br = (int)(14 * ui_round_k() + 0.5);

        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        if (i == v)
            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 120);
        else
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 30 : 18);
        ui_rr_fill(&b, br);
        if (i == v)
            ui_rr_line(&b, br, 70);
        ui_path_icon(ui_cc[c].ic[i], x, b.y + 12, 18, 242);
        ui_label(x + 24, b.y + 21, ui_cc[c].opt[i], 12, 255, 255, 255, 255);
    }
}

/* a press (or a drag along the slider) at x, y */
static void ui_cc_click(int c, const SDL_Rect *r, int x, int y)
{
    if (c == 1) {
        if (cfg_resume && y >= r->y + 70) {
            int v = av_clip(((x - r->x - 14) * 5 + (r->w - 28) / 2) / FFMAX(r->w - 28, 1), 0, 5);

            if (cfg_resume_min != ui_res_mins[v]) {
                cfg_resume_min = ui_res_mins[v];
                settings_save();
            }
        }
        return;
    }
    for (int i = 0; i < ui_cc[c].n; i++) {
        int n = ui_cc[c].n, w = (r->w - 28 - 6 * (n - 1)) / n, bx = r->x + 14 + i * (w + 6);

        if (x < bx || x >= bx + w || y < r->y + 62 || y >= r->y + 104)
            continue;
        if (c == 0) {
            cfg_resume = i != 0;
            if (i)
                cfg_resume_ask = i == 1;
        } else if (c == 2)
            cfg_queue_end = i;
        else
            cfg_drop_add = i;
        settings_save();
    }
}

'''
H = "static int ui_pg_build(const SDL_Rect *view, UiPgItem *it, int max, int *total)\n{"
edit(H, CARDS + H)
edit('''        if (ui_pg_tiles_on() && ui_is_tile_row(s->row))
            continue;                           /* v103u: shown as a tile */''',
'''        if (ui_pg_tiles_on() && ui_is_tile_row(s->row))
            continue;                           /* v103u: shown as a tile */
        if (!ui_theme_mode && !ui_ps_q[0] && s->row >= 16 && s->row <= 19)
            continue;                           /* v110zl: these are the Playing cards */''')
edit('''                y += ui_pv_room(view);
            }
        }''', '''                y += ui_pv_room(view);
            }
            if (c == SC_PLAYBACK)               /* v110zl: two rows of two cards */
                for (int q = 0; q < 4 && n < max; q++) {
                    it[n].row = UI_CC + q;
                    it[n].y = y;
                    it[n].h = UI_CARD_H;
                    it[n].col = q % 2;
                    it[n++].cols = 2;
                    if (q % 2)
                        y += UI_CARD_H + 10;
                }
        }''')
edit('''            continue;                           /* scrolled out of sight */
        if (it[k].cols) {                       /* v110zi''', '''            continue;                           /* scrolled out of sight */
        if (i >= UI_CC) {                       /* v110zl */
            SDL_Rect r = ui_card_rect(&view, &it[k]);

            ui_cc_draw(i - UI_CC, &r);
            continue;
        }
        if (it[k].cols) {                       /* v110zi''')
edit('''    if (ev->type == SDL_MOUSEMOTION) {
        ui_prefs_hover = row;''', '''    if (row >= UI_CC && (ev->type == SDL_MOUSEMOTION ? (ev->motion.state & SDL_BUTTON_LMASK) != 0 :
                         ev->type == SDL_MOUSEBUTTONDOWN && ev->button.button == SDL_BUTTON_LEFT)) {
        for (k = 0; k < n; k++)                 /* v110zl: a press on one of the Playing cards */
            if (it[k].row == row) {
                SDL_Rect r = ui_card_rect(&view, &it[k]);

                ui_cp_blur();
                ui_cc_click(row - UI_CC, &r, x, y);
            }
        return 1;
    }
    if (row >= UI_CC && ev->type != SDL_MOUSEWHEEL)
        row = -1;                               /* no old row logic for them */
    if (ev->type == SDL_MOUSEMOTION) {
        ui_prefs_hover = row;''')
edit('{ "General", "Playback", "Controls",', '{ "General", "Playing", "Controls",')

bad = [(i, s.count(o)) for i, (o, n) in enumerate(E, 1) if s.count(o) != 1]
if bad:
    sys.exit("nothing written, edits (number, matches): %s" % bad)
for o, n in E:
    s = s.replace(o, n)
open(P, "w").write(s)
print("applied", len(E), "edits")
