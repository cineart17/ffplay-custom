#!/usr/bin/env python3
"""v103: Theme icon in the top bar and a drop-down Theme panel (Appearance + Colours + presets).
Run from ~/build/ffmpeg-6.1.1 (patches fftools/ffplay.c). Nothing is written unless every edit fits."""
import sys
P = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(P, encoding="utf-8", errors="surrogateescape").read()
if "ui_theme_mode" in src:
    print("already there"); sys.exit(0)
n = 0
def edit(old, new, what):
    global src, n
    c = src.count(old)
    if c != 1:
        sys.exit("FAILED (%d matches): %s -- nothing written" % (c, what))
    src = src.replace(old, new)
    n += 1
    print("ok  ", what)

edit("static int ui_prefs_open = 0;", """static int ui_theme_mode = 0;       /* v103: 1 = the open panel is the Theme drop-down */
static int ui_prefs_open = 0;""", "state")

edit("""       UI_IC_N };
#define UI_IC_MAXS""", """       UI_IC_THEME,
       UI_IC_N };
#define UI_IC_MAXS""", "icon id")
edit("""    case UI_IC_MOON:
        ic_arc(12, 12, 9, 5, 265);""", """    case UI_IC_THEME:                           /* v103: a palette: a round board with paint dots */
        ic_arc(12, 12, 9, 40, 340);
        ic_seg(7.5f, 10, 7.5f, 10.1f);
        ic_seg(11, 7.5f, 11, 7.6f);
        ic_seg(15.5f, 8.5f, 15.5f, 8.6f);
        ic_seg(8.5f, 15, 8.5f, 15.1f);
        ic_arc(17, 14.5f, 2.5f, 0, 360);
        break;
    case UI_IC_MOON:
        ic_arc(12, 12, 9, 5, 265);""", "icon drawing")

# ---- the sidebar no longer lists Appearance and Colours
edit("""    r.y = p->y + UI_PREF_HEAD + c * (ch + 4);""", """    if (c == SC_APPEARANCE || c == SC_COLOURS) {    /* v103: these live in the Theme panel */
        r.x = r.y = r.w = r.h = 0;
        return r;
    }
    r.y = p->y + UI_PREF_HEAD + (c > SC_COLOURS ? c - 2 : c) * (ch + 4);""", "sidebar places")
edit("""        SDL_Rect r = ui_cat_rect(&p, c);
        int on = c == ui_prefs_cat""", """        SDL_Rect r = ui_cat_rect(&p, c);
        if (!r.w)
            continue;                           /* v103 */
        int on = c == ui_prefs_cat""", "sidebar drawing")

# ---- which rows the panel shows
edit("""(ui_ps_q[0] ? !ui_ps_match(s) : s->cat != ui_prefs_cat))""",
     """(ui_theme_mode ? s->cat != SC_APPEARANCE && s->cat != SC_COLOURS :
                         ui_ps_q[0] ? !ui_ps_match(s) : s->cat != ui_prefs_cat))""", "rows")

# ---- presets and the panel rectangle
edit("""static SDL_Rect ui_prefs_rect(int ww, int wh)
{""", """/* v103: every size of the Theme panel */
#define UI_TH_W     600                 /* width */
#define UI_TH_HEAD  84                  /* title line and preset line */
#define UI_TH_ROW   40
#define UI_TH_MG    14
#define UI_TH_EDGE  8                   /* gap to the window's edges */
#define UI_TH_TOP   34                  /* just under the top bar (its height is 30) */
#define UI_TH_N     4

typedef struct { const char *name; int accent, glass, tint, round; } UiTheme;
static const UiTheme ui_themes[UI_TH_N] = {
    { "Sakura",      0xF08CB4, -1,       50, 100 },
    { "Mono Garden", 0xBEBEBE, 0x202020, 55,  60 },
    { "Midnight",    0x4C6FE0, 0x16204A, 65, 100 },
    { "Aurora",      0x4ED6B0, 0x5B3FA8, 50, 100 },
};
static double ui_th_pop[UI_TH_N];

static int ui_theme_is(int i)           /* the values shown now are this preset's (none = custom) */
{
    const UiTheme *t = &ui_themes[i];

    return ((cfg_bar_r << 16) | (cfg_bar_g << 8) | cfg_bar_b) == t->accent && cfg_seekc < 0 && cfg_volc < 0 &&
           cfg_glassc == t->glass && cfg_tint == t->tint && cfg_round == t->round && !cfg_solid;
}

static void ui_theme_apply(int i)
{
    const UiTheme *t = &ui_themes[i];

    cfg_bar_r = (t->accent >> 16) & 255;
    cfg_bar_g = (t->accent >> 8) & 255;
    cfg_bar_b = t->accent & 255;
    cfg_seekc = cfg_volc = -1;
    cfg_glassc = t->glass;
    cfg_tint = t->tint;
    cfg_round = t->round;
    cfg_solid = 0;
    ui_cp_last = -2;                    /* the picker reads the new colour */
    settings_save();
}

static SDL_Rect ui_theme_chip(const SDL_Rect *p, int i)
{
    SDL_Rect r;

    r.w = (p->w - 2 * UI_TH_MG) / UI_TH_N;
    r.x = p->x + UI_TH_MG + i * r.w;
    r.y = p->y + UI_TH_HEAD - 40;
    r.h = 32;
    return r;
}

static SDL_Rect ui_prefs_rect(int ww, int wh)
{
    if (ui_theme_mode) {                /* v103: a drop-down under the top bar, at the right */
        SDL_Rect d, view;
        UiPgItem it[16];
        int total;

        ui_pr_head = UI_TH_HEAD;
        ui_pr_foot = 0;
        ui_pr_row = UI_TH_ROW;
        ui_pr_px = 16;
        ui_pr_tpx = 20;
        ui_pr_mg = UI_TH_MG;
        ui_pr_cw = 0;
        d.w = FFMIN(UI_TH_W, ww - 2 * UI_TH_EDGE);
        d.x = ww - d.w - UI_TH_EDGE;
        d.y = UI_TH_TOP;
        view.x = d.x;
        view.y = d.y + UI_PG_INSET;
        view.w = d.w;
        view.h = 0;
        ui_pg_build(&view, it, 16, &total);
        d.h = FFMAX(FFMIN(total + UI_PG_INSET, wh - d.y - UI_TH_EDGE), UI_TH_HEAD + UI_TH_ROW);
        return d;
    }""", "presets and rectangle")

# ---- drawing
edit("""    {                                           /* v90c: two headers:""",
     """    if (!ui_theme_mode) {                       /* v90c: two headers:""", "no sidebar header in Theme")
edit("""    for (c = 0; c < SC_N; c++) {                /* the categories */""",
     """    for (c = 0; c < SC_N && !ui_theme_mode; c++) {      /* the categories */""", "no categories in Theme")
edit("""    ui_cp_sync();
    SDL_RenderSetClipRect(renderer, &view);""", """    ui_cp_sync();
    SDL_Rect body = view;
    if (ui_theme_mode) {                        /* v103: the rows stay under the header */
        body.y = p.y + UI_PREF_HEAD;
        body.h = p.h - UI_PREF_HEAD;
    }
    SDL_RenderSetClipRect(renderer, &body);""", "row clip")
edit("""            if (scr)
                SDL_RenderSetClipRect(renderer, &view);""", """            if (scr)
                SDL_RenderSetClipRect(renderer, &body);""", "row clip restore")
edit("""    ui_ps_draw(&p);                             /* v90b:""", """    if (ui_theme_mode) {                        /* v103: title and presets */
        ui_label(p.x + UI_TH_MG, p.y + 24, "Theme", ui_pr_tpx, 245, 245, 245, 255);
        for (i = 0; i < UI_TH_N; i++) {
            SDL_Rect r = ui_theme_chip(&p, i);
            int mv = 0, on = ui_theme_is(i), px = r.w < 110 ? 12 : 16;
            double pe = ui_pop_step(&ui_th_pop[i], ui_pf_in(&r, ui_prefs_mx, ui_prefs_my), dt, &mv);
            int w = 215 + (int)(40 * pe);

            if (mv)
                ui_prefs_anim = 1;
            ui_label_cs(r.x + r.w / 2, r.y + r.h / 2, ui_themes[i].name, px,
                        on ? av_clip(cfg_bar_r + 40, 0, 255) : w, on ? av_clip(cfg_bar_g + 40, 0, 255) : w,
                        on ? av_clip(cfg_bar_b + 40, 0, 255) : w, on ? 255 : 165 + (int)(90 * pe), 1.0 + 0.15 * pe);
        }
    } else
    ui_ps_draw(&p);                             /* v90b:""", "header drawing")

# ---- input
edit("""        } else if (ui_ps_click(&p, x, y)) {""", """        } else if (ui_theme_mode && y < p.y + UI_PREF_HEAD) {     /* v103: a preset */
            int t;

            ui_cp_blur();
            for (t = 0; t < UI_TH_N; t++) {
                SDL_Rect r = ui_theme_chip(&p, t);

                if (ui_pf_in(&r, x, y))
                    ui_theme_apply(t);
            }
        } else if (!ui_theme_mode && ui_ps_click(&p, x, y)) {""", "preset clicks")
edit("""    if (ev->type == SDL_TEXTINPUT && (ui_ps_focus ||""", """    if (ui_theme_mode && ev->type == SDL_TEXTINPUT)
        return 1;                               /* v103: the Theme panel has no search */
    if (ev->type == SDL_TEXTINPUT && (ui_ps_focus ||""", "no search (typing)") 
edit("""        } else if (sk == SDLK_f && (mod & KMOD_CTRL)) {""",
     """        } else if (sk == SDLK_f && (mod & KMOD_CTRL) && !ui_theme_mode) {""", "no search (Ctrl+F)")

# ---- opening and switching
edit("""static void ui_prefs_toggle(void)
{
    VideoState *is = cur_tab->is;

    if (!ui_prefs_open) {""", """static void ui_panel_toggle(int theme)
{
    VideoState *is = cur_tab->is;

    if (ui_prefs_open && ui_theme_mode != theme) {      /* v103: from one panel straight to the other */
        ui_cp_blur();
        ui_ps_close();
        ui_theme_mode = theme;
        ui_pg_off = ui_pg_tgt = 0.0;
        ui_prefs_hover = -1;
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return;
    }
    if (!ui_prefs_open) {
        ui_theme_mode = theme;""", "panel toggle")
edit("""/* Called by event_loop when another tab was asked for:""", """static void ui_prefs_toggle(void)
{
    ui_panel_toggle(0);
}

/* Called by event_loop when another tab was asked for:""", "gear and key keep their call")

# ---- the top bar
edit("int x1 = w - UI_TB_PAD - 2 * UI_TB_BTN - 64;", "int x1 = w - UI_TB_PAD - 3 * UI_TB_BTN - 64;", "tab strip width")
edit("return cfg_tabs ? 2 : 3;", "return cfg_tabs ? 3 : 4;                     /* v103: with the Theme button */", "button count")
edit("""        return 2;
    if (cfg_tabs)
        return""", """        return 2;
    {                                           /* v103: 5 = Theme, left of the gear */
        int tx = w - UI_TB_PAD - ui_tb_nbtn() * UI_TB_BTN;

        if (x >= tx && x < tx + UI_TB_BTN)
            return 5;
    }
    if (cfg_tabs)
        return""", "hit test")
edit("ui_fan(ui_tb_hover == 1 ? cx1 : ", "ui_fan(ui_tb_hover == 1 ? cx1 : ui_tb_hover == 5 ? cx2 - (ui_tb_nbtn() - 1) * UI_TB_BTN : ", "hover glow")
edit("""            (ui_tb_hover == 4 || ui_prefs_open) ? 255 : 200);""", """            (ui_tb_hover == 4 || (ui_prefs_open && !ui_theme_mode)) ? 255 : 200);
    ui_icon(UI_IC_THEME, cx2 - (ui_tb_nbtn() - 1) * UI_TB_BTN - 8, cy, 16, 245, 245, 245,
            (ui_tb_hover == 5 || (ui_prefs_open && ui_theme_mode)) ? 255 : 200);""", "icon on the bar")
edit("""    } else if (hover == 4) {""", """    } else if (hover == 5) {
        ui_panel_toggle(1);                     /* v103: Theme */
    } else if (hover == 4) {""", "click")

open(P, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("v103 applied: %d edits" % n)
