#!/usr/bin/env python3
# v103z: auto-hide is a short smooth slider; segmented bars name their two ends; subtitle font is four cards, each
# written in its own font. Needs v103y. Run from ~/build/ffmpeg-6.1.1
import sys

P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
edits = 0

if "UI_HIDE_W" in s:
    sys.exit("Already applied: v103z")
if "UI_CH_H" not in s:
    sys.exit("FAILED (nothing written): v103y is not applied")


def edit(name, old, new, count=1):
    global s, edits
    n = s.count(old)
    if n != count:
        sys.exit("FAILED (nothing written): %s: expected %d match(es), found %d" % (name, count, n))
    s = s.replace(old, new)
    edits += 1


# ---------------------------------------------------------------- sizes and the card rectangle
edit("card height", "#define UI_DOT_H 96 ", "#define UI_DOT_H 108")
edit("card count", """static SDL_Rect ui_ch_rect(int x0, int x1, int top, int k)
{
    SDL_Rect r;

    r.w = (x1 - x0 - 2 * UI_CH_GAP) / 3;
""", """static SDL_Rect ui_ch_rect(int x0, int x1, int top, int k, int n)
{
    SDL_Rect r;

    r.w = (x1 - x0 - (n - 1) * UI_CH_GAP) / n;
""")
edit("helpers", """/* Which Preferences rows are dot cards:""", """/* v103z: auto-hide (row 1) is a short smooth slider; subtitle font (row 30) is four cards */
#define UI_HIDE_ROW 1
#define UI_HIDE_W 320           /* longest the auto-hide bar gets */
#define UI_FONT_ROW 30

/* The auto-hide bar: from x0 to x1 */
static void ui_hide_geom(const SDL_Rect *view, int *x0, int *x1)
{
    *x0 = view->x + ui_pr_mg;
    *x1 = *x0 + FFMAX(FFMIN(UI_HIDE_W, view->w - 2 * ui_pr_mg - 80), 70);
}

/* "Aa" written in subtitle font k (0 to 3), centred at cx, cy. Each one is drawn into a texture once. */
static void ui_font_sample(int k, int cx, int cy, int alpha)
{
    static SDL_Texture *tex[4];
    static SDL_Renderer *made_for[4];
    SDL_Rect d;
    int ink = ui_ink_dark ? 30 : 245;

    if (ui_ttf_state == 0)
        ui_ttf_init();
    if (ui_ttf_state < 0)
        return;
    if (!tex[k] || made_for[k] != renderer) {
        SDL_Color white = { 255, 255, 255, 255 };
        int keep = cfg_sub_font;
        const char *file;
        TTF_Font *f;
        SDL_Surface *sf;

        cfg_sub_font = k;                   /* ask for the file of this kind, then put the setting back */
        file = ui_st_font_file();
        cfg_sub_font = keep;
        f = TTF_OpenFont(file, 26);
        if (!f)
            return;
        sf = TTF_RenderUTF8_Blended(f, "Aa", white);
        TTF_CloseFont(f);
        if (!sf)
            return;
        tex[k] = SDL_CreateTextureFromSurface(renderer, sf);    /* the old one went with its renderer */
        made_for[k] = renderer;
        SDL_FreeSurface(sf);
        if (!tex[k])
            return;
    }
    SDL_QueryTexture(tex[k], NULL, NULL, &d.w, &d.h);
    d.x = cx - d.w / 2;
    d.y = cy - d.h / 2;
    SDL_SetTextureColorMod(tex[k], ink, ink, ink);
    SDL_SetTextureAlphaMod(tex[k], alpha);
    SDL_RenderCopy(renderer, tex[k], NULL, &d);
}

/* Which Preferences rows are dot cards:""")
edit("font decl", """/* v103w: dotted sliders, one dot for each option; only the chosen one has the accent colour */
""", """static const char *ui_st_font_file(void);      /* v103z */

/* v103w: dotted sliders, one dot for each option; only the chosen one has the accent colour */
""")
edit("row heights", """(s->row == UI_CH_ROW ? UI_CH_H : UI_DOT_H)""",
     """(s->row == UI_CH_ROW || s->row == UI_FONT_ROW ? UI_CH_H : UI_DOT_H)""")

# ---------------------------------------------------------------- drawing
edit("draw font and hide", """            if (i == UI_CH_ROW) {               /* v103y: three cards, the chosen one lit */
""", """            if (i == UI_HIDE_ROW) {             /* v103z: a short smooth bar, like the volume bar, and the time */
                SDL_Rect tr, fill;
                char value[32];
                int bx0, bx1, hot = i == ui_prefs_hover || i == ui_pref_drag;

                ui_hide_geom(&view, &bx0, &bx1);
                tr.x = bx0;
                tr.h = hot ? 8 : 6;
                tr.y = top + 52 - tr.h / 2;
                tr.w = bx1 - bx0;
                SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
                SDL_SetRenderDrawColor(renderer, 255, 255, 255, 45);
                ui_pill(&tr);
                fill = tr;
                fill.w = FFMAX((int)(tr.w * av_clipd(ui_sl_t(i), 0.0, 1.0)), tr.h);
                SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255),
                                       av_clip(cfg_bar_b + 60, 0, 255), hot ? 235 : 200);
                ui_pill(&fill);
                ui_sl_text(i, value, sizeof(value));
                ui_label(bx1 + 16, top + 52, value, ui_pr_px, 245, 245, 245, 235);
                ui_fit_text(text, 13, x1 - x0);
                ui_label(x0, top + 82, text, 13, 220, 220, 220, 180);
                continue;
            }
            if (i == UI_FONT_ROW) {             /* v103z: four cards, each in its own font */
                static const char *const name[4] = { "Player", "Sans", "Serif", "Mono" };
                int c, ar = av_clip(cfg_bar_r + 40, 0, 255), ag = av_clip(cfg_bar_g + 40, 0, 255), ab = av_clip(cfg_bar_b + 40, 0, 255);

                for (c = 0; c < 4; c++) {
                    SDL_Rect r = ui_ch_rect(x0, x1, top, c, 4);
                    int hot = ui_pf_in(&r, ui_prefs_mx, ui_prefs_my) && ui_prefs_my >= body.y && ui_prefs_my < body.y + body.h;
                    int on = c == sel, a = on || hot ? 255 : 200, radius = (int)(16 * ui_round_k() + 0.5);

                    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
                    if (on)
                        SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 70);
                    else
                        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 17);
                    ui_rr_fill(&r, radius);
                    ui_rr_line(&r, radius, 38);
                    ui_font_sample(c, r.x + r.w / 2, r.y + 28, a);
                    ui_label_c(r.x + r.w / 2, r.y + 57, name[c], 13, on ? ar : 245, on ? ag : 245, on ? ab : 245, a);
                }
                continue;
            }
            if (i == UI_CH_ROW) {               /* v103y: three cards, the chosen one lit */
""")
edit("three cards draw", "SDL_Rect r = ui_ch_rect(x0, x1, top, c);\n",
     "SDL_Rect r = ui_ch_rect(x0, x1, top, c, 3);\n")
edit("segment ends", """            ui_dots(x0, x1, top + 50, nd, sel);
            ui_fit_text(text, 13, x1 - x0);
            ui_label(x0, top + 76, text, 13, 220, 220, 220, 180);
""", """            ui_dots(x0, x1, top + 50, nd, sel);
            {                                   /* v103z: what the two ends stand for */
                const char *names[10];
                char store[10][32], lo[32], hi[32];
                int unused;

                if (i == 0) {                   /* volume step */
                    snprintf(lo, sizeof(lo), "%d", ui_vol_steps[0]);
                    snprintf(hi, sizeof(hi), "%d", ui_vol_steps[nd - 1]);
                } else {
                    ui_pref_choices(i, names, store, &unused);
                    snprintf(lo, sizeof(lo), "%s", names[0]);
                    snprintf(hi, sizeof(hi), "%s", names[nd - 1]);
                }
                ui_label(x0, top + 69, lo, 12, 220, 220, 220, 140);
                ui_label(x1 - ui_text_width(hi, 12), top + 69, hi, 12, 220, 220, 220, 140);
            }
            ui_fit_text(text, 13, x1 - x0);
            ui_label(x0, top + 90, text, 13, 220, 220, 220, 180);
""")

# ---------------------------------------------------------------- clicks and dragging
edit("click", """                if (row == UI_CH_ROW) {         /* v103y: the card under the mouse */
""", """                if (row == UI_HIDE_ROW) {       /* v103z: the slider takes the mouse until the button is let go */
                    int bx0, bx1;

                    ui_hide_geom(&view, &bx0, &bx1);
                    if (y >= top + 36 && y < top + 68 && x >= bx0 - 12 && x <= bx1 + 12) {
                        ui_pref_drag = row;
                        SDL_CaptureMouse(SDL_TRUE);
                        ui_sl_drag_to(&view, row, x);
                    }
                } else if (row == UI_FONT_ROW) {
                    int c;

                    for (c = 0; c < 4; c++) {
                        SDL_Rect r = ui_ch_rect(view.x + ui_pr_mg, view.x + view.w - ui_pr_mg, top, c, 4);

                        if (ui_pf_in(&r, x, y))
                            ui_pref_choose(row, c);
                    }
                } else if (row == UI_CH_ROW) {  /* v103y: the card under the mouse */
""")
edit("three cards click", "SDL_Rect r = ui_ch_rect(view.x + ui_pr_mg, view.x + view.w - ui_pr_mg, top, c);\n",
     "SDL_Rect r = ui_ch_rect(view.x + ui_pr_mg, view.x + view.w - ui_pr_mg, top, c, 3);\n")
edit("drag", """    ui_sl_geom(p, &x0, &x1, &xr);
    t = av_clipd((double)(x - x0) / FFMAX(x1 - x0, 1), 0.0, 1.0);
    ui_sl_put(r, r == 1""", """    ui_sl_geom(p, &x0, &x1, &xr);
    if (r == 1 && !ui_theme_mode) {             /* v103z: the short bar of the auto-hide card */
        x0 = p->x + ui_pr_mg;
        x1 = x0 + FFMAX(FFMIN(320, p->w - 2 * ui_pr_mg - 80), 70);
    }
    t = av_clipd((double)(x - x0) / FFMAX(x1 - x0, 1), 0.0, 1.0);
    ui_sl_put(r, r == 1""")

# ---------------------------------------------------------------- the Sleep timer: ends named too
edit("sleep height", "UI_PB_ROW + 22);", "UI_PB_ROW + 36);")
edit("sleep ends", """        ui_label(p->x + 20 + UI_Q_ICW, rcy + 24, about, 13, 220, 220, 220, 180);
""", """        ui_label(x0, rcy + 17, "Off", 12, 220, 220, 220, 140);
        ui_label(x1 - ui_text_width("120 min", 12), rcy + 17, "120 min", 12, 220, 220, 220, 140);
        ui_label(p->x + 20 + UI_Q_ICW, rcy + 38, about, 13, 220, 220, 220, 180);
""")

open(P, "w", encoding="utf-8").write(s)
print("Done: %d edits" % edits)
