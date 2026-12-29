#!/usr/bin/env python3
# v110zp: switch alignment, smoother text, colour names, ReCap folders in the card
# Run from ~/build/ffmpeg-6.1.1
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
if "v110zp" in s:
    sys.exit("v110zp is already applied, nothing changed")

def edit(old, new, n=1):
    global s
    if s.count(old) != n:
        sys.exit("FAILED (%d matches), nothing written: %s" % (s.count(old), old[:70]))
    s = s.replace(old, new)

# 1. text: sub-pixel letter spacing where SDL_ttf has it
edit('TTF_SetFontHinting(ui_fonts[i].font, TTF_HINTING_LIGHT);', '''#if SDL_TTF_VERSION_ATLEAST(2, 20, 0)
    TTF_SetFontHinting(ui_fonts[i].font, TTF_HINTING_LIGHT_SUBPIXEL);   /* v110zp: even letter spacing */
#else
    TTF_SetFontHinting(ui_fonts[i].font, TTF_HINTING_LIGHT);
#endif''')
edit('ui_label(tx, r->y + 40, t, 12,', 'ui_label(tx, r->y + 40, t, 13,')
edit('ui_fit_text(t, 12, tw);', 'ui_fit_text(t, 13, tw);')

# 2. switch card: one centred column, the switch ends where the longest text ends
edit('''            a = can ? 245 : 100;
            ui_path_icon(c->path, r.x + 14, r.y + 14, 26, a);
            ui_cc_switch(r.x + r.w - 58, r.y + 15, c->row, on, dt, can);
            ui_label(r.x + r.w - 66 - ui_text_width(st, 13), r.y + 27, st, 13, 245, 245, 245, a * 3 / 4);''',
'''            int bw = FFMAX(ui_text_width(c->name, 14), ui_text_width(c->line, 13));
            int bx;

            bw = av_clip(bw, FFMIN(130, r.w - 28), r.w - 28);      /* v110zp */
            bx = r.x + (r.w - bw) / 2;
            a = can ? 245 : 100;
            ui_path_icon(c->path, bx, r.y + 14, 26, a);
            ui_cc_switch(bx + bw - 44, r.y + 15, c->row, on, dt, can);
            ui_label(bx + bw - 52 - ui_text_width(st, 13), r.y + 27, st, 13, 245, 245, 245, a * 3 / 4);''')
edit('''            ui_fit_text(t, 14, r.w - 28);
            ui_label(r.x + 14, r.y + 62, t, 14, 245, 245, 245, a);
            ui_cc_wrap(r.x + 14, r.y + 82, c->line, 12, r.w - 28, a * 3 / 4);''',
'''            ui_fit_text(t, 14, bw);
            ui_label(bx, r.y + 62, t, 14, 245, 245, 245, a);
            ui_cc_wrap(bx, r.y + 82, c->line, 13, bw, a * 3 / 4);''')

# 3. colour buttons: dot, then the name (dot alone if there is no room)
edit('ui_theme_dot(cx, cy, 9, rgb);', '''int lw = ui_text_width(name[i], 12);

                    if (lw + 19 <= b.w - 4) {                   /* v110zp */
                        int left = cx - (lw + 19) / 2;

                        ui_theme_dot(left + 7, cy, 7, rgb);
                        ui_label(left + 19, cy, name[i], 12, 245, 245, 245, 255);
                    } else
                        ui_theme_dot(cx, cy, 9, rgb);''')

# 4. ReCap: the folders are blocks inside the card
edit('static int ui_cc_build(const SDL_Rect *view, UiPgItem *it, int max, int *total)\n{', '''/* v110zp: the folder blocks of the ReCap card, plus "Add folder". mark[k] is -1 for that last one */
static int ui_rc_chips(int x0, int y0, int width, SDL_Rect *out, int *mark, int max)
{
    int i, n = 0, x = x0, y = y0;

    ui_rc_mk_load();
    for (i = 0; i <= ui_rc_nmk && n < max; i++) {
        const char *name = "Add folder";
        int w;

        if (i < ui_rc_nmk) {
            if (!ui_rc_mk[i].dir || (n == max - 1))     /* the last place is for Add */
                continue;
            name = strrchr(ui_rc_mk[i].path, '/') ? strrchr(ui_rc_mk[i].path, '/') + 1 : ui_rc_mk[i].path;
        }
        w = FFMIN(ui_text_width(name, 13) + (i < ui_rc_nmk ? 62 : 42), width);
        if (x > x0 && x + w > x0 + width) {             /* next line */
            x = x0;
            y += 40;
        }
        out[n] = (SDL_Rect){ x, y, w, 34 };
        mark[n++] = i < ui_rc_nmk ? i : -1;
        x += w + 6;
    }
    return n;
}

static int ui_rc_card_h(int width)
{
    SDL_Rect q[24];
    int mark[24], n = ui_rc_chips(0, 0, width - 28, q, mark, 24);

    return 58 + q[n - 1].y + 34 + 52;                   /* head, blocks, bottom line */
}

static int ui_cc_build(const SDL_Rect *view, UiPgItem *it, int max, int *total)
{''')
edit('c->kind == CC_RECAP ? 110 : 118;', 'c->kind == CC_RECAP ? ui_rc_card_h(wide) : 118;')
edit('''            ui_label(r.x + 50, r.y + 58, cfg_rc_rec ? "Built from the listening history." : "History is off, so nothing new is counted.",
                     12, 228, 228, 228, 160);''',
'''            {
                SDL_Rect f[24];
                int mark[24], m = ui_rc_chips(r.x + 14, r.y + 58, r.w - 28, f, mark, 24);

                for (i = 0; i < m; i++) {
                    int j = mark[i], over = in && ui_pf_in(&f[i], ui_prefs_mx, ui_prefs_my);
                    int ink = j >= 0 && !ui_rc_mk[j].val ? 110 : 245;          /* dim: not counted */

                    ui_cc_white(over ? 40 : 18);
                    ui_rr_fill(&f[i], rad2);
                    ui_icon(j < 0 ? UI_IC_PLUS : UI_IC_FOLDER, f[i].x + 18, f[i].y + 17, 16, 245, 245, 245, ink);
                    if (j < 0) {
                        ui_label(f[i].x + 32, f[i].y + 17, "Add folder", 13, 245, 245, 245, 255);
                        continue;
                    }
                    snprintf(t, sizeof(t), "%s", strrchr(ui_rc_mk[j].path, '/') ? strrchr(ui_rc_mk[j].path, '/') + 1 : ui_rc_mk[j].path);
                    ui_fit_text(t, 13, f[i].w - 62);
                    ui_label(f[i].x + 32, f[i].y + 17, t, 13, 245, 245, 245, ink);
                    ui_icon(UI_IC_X, f[i].x + f[i].w - 16, f[i].y + 17, 14, 245, 245, 245, over ? 255 : 130);
                }
            }
            ui_label(r.x + 14, r.y + r.h - 26, cfg_rc_rec ? "Built from the listening history." : "History is off, so nothing new is counted.",
                     13, 228, 228, 228, 170);''')
edit('''            q = ui_cc_pill_rect(&r, c->kind, 1);
            ui_cc_button(&q, "Folders", 0, 0, in);
''', '')
edit('''        q = ui_cc_pill_rect(&r, c->kind, 1);
        if (ui_pf_in(&q, x, y))
            ui_pref_choose(39, 0);''', '''        {
            SDL_Rect f[24];
            int mark[24], k, m = ui_rc_chips(r.x + 14, r.y + 58, r.w - 28, f, mark, 24);

            for (k = 0; k < m; k++) {
                if (!ui_pf_in(&f[k], x, y))
                    continue;
                if (mark[k] < 0) {                          /* the picker takes over */
                    ui_panel_toggle(ui_theme_mode);
                    ui_pk_start(5);
                } else if (x >= f[k].x + f[k].w - 30)       /* only the cross removes */
                    ui_rc_mk_set(ui_rc_mk[mark[k]].path, 1, -1);
                break;
            }
        }''')
open(P, "w", encoding="utf-8").write(s)
print("v110zp applied")
