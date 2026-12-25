#!/usr/bin/env python3
"""v107: installed fonts (interface and subtitles), and Show in Files selects the file.

Run from ~/build/ffmpeg-6.1.1 (needs v106). Writes nothing if any edit fails.
"""
import sys

PATH = "fftools/ffplay.c"
edits = []


def edit(name, old, new):
    edits.append((name, old, new))


# ---------- settings ----------
edit("font variables",
"""static int     cfg_sub_font = 0, cfg_sub_bold = 0, cfg_sub_shadow = 0;    /* v103i */
""",
"""static int     cfg_sub_font = 0, cfg_sub_bold = 0, cfg_sub_shadow = 0;    /* v103i */
/* v107: installed fonts. cfg_font (the file) is declared further down, the family names are only what is shown */
static char    cfg_font_family[128] = "", cfg_sub_family[128] = "";
static int     cfg_sub_own = 0;         /* 1 = a subtitle's own font is used when it is installed */
static int     ui_font_gen = 0;         /* goes up when the interface font changes: text made before is made again */
static int     ui_fn_mode = 0;          /* the font list: 0 = closed, 1 = interface, 2 = subtitles */
static char    ui_st_own[512] = "";     /* the file of the font the cue on screen asks for, "" = none */
static int ui_fc_file(const char *family, char *out, size_t size);
static void ui_fn_open(int mode);
static void ui_fn_close(void);
""")
edit("sub font range",
"""    { "sub_font", ST_INT, &cfg_sub_font, 0, 0, 3, 0, "v103i: subtitle font: 0 = the player's, 1 = sans, 2 = serif, 3 = mono",
""",
"""    { "sub_font", ST_INT, &cfg_sub_font, 0, 0, 4, 0, "v103i: subtitle font: 0 = the player's, 1 = sans, 2 = serif, 3 = mono, 4 = sub_font_family",
""")
edit("new settings",
"""    { "font", ST_STR, cfg_font, 0, 0, 0, sizeof(cfg_font),
      "Font file for the text (leave empty to use the system font)" },
""",
"""    { "font", ST_STR, cfg_font, 0, 0, 0, sizeof(cfg_font),
      "Font file for the text (leave empty to use the system font)" },
    { "font_family", ST_STR, cfg_font_family, 0, 0, 0, sizeof(cfg_font_family),
      "v107: the name of that font, as picked in the Theme panel" },
    { "sub_font_family", ST_STR, cfg_sub_family, 0, 0, 0, sizeof(cfg_sub_family),
      "v107: the installed font for subtitles when sub_font is 4" },
    { "sub_own_font", ST_BOOL, &cfg_sub_own, 0, 0, 1, 0,
      "v107: 1 = a subtitle that names a font (.ass, .ssa, <font face>) is drawn in it, when it is installed" },
""")

# ---------- Theme panel: the Font row ----------
edit("theme header height",
"""#define UI_TH_HEAD  92                  /* title, then "Backdrops" with its choices: v103z7 */
""",
"""#define UI_TH_HEAD  132                 /* title, "Backdrops" with its choices (v103z7), then "Font" (v107) */
#define UI_TH_FONTY 88                  /* v107: the Font row: its top and height */
#define UI_TH_FONTH 34
""")
edit("theme font row drawn",
"""            SDL_RenderSetClipRect(renderer, NULL);
            if (ui_bd_to > 0.5)                             /* more to the left */""",
"""            SDL_RenderSetClipRect(renderer, NULL);
            {                                               /* v107: the Font row */
                SDL_Rect fr = { p.x + UI_TH_MG, p.y + UI_TH_FONTY, p.w - 2 * UI_TH_MG, UI_TH_FONTH };
                int a = ui_pf_in(&fr, ui_prefs_mx, ui_prefs_my) ? 255 : 180;
                char now_name[128];

                snprintf(now_name, sizeof(now_name), "%s", cfg_font_family[0] ? cfg_font_family : cfg_font[0] ? "Custom file" : "System font");
                ui_fit_text(now_name, 15, fr.w - UI_TH_LBL - 40);
                ui_label(fr.x, fr.y + fr.h / 2, "Font", 16, 245, 245, 245, 180);
                ui_label(fr.x + UI_TH_LBL + UI_TH_ARW, fr.y + fr.h / 2, now_name, 15, 245, 245, 245, a);
                ui_icon(UI_IC_CHEV_R, fr.x + fr.w - 12, fr.y + fr.h / 2, 16, 245, 245, 245, a);
            }
            if (ui_bd_to > 0.5)                             /* more to the left */""")
edit("theme font row click",
"""            ui_cp_blur();
            {
                SDL_Rect s = ui_theme_strip(&p);

                if (y >= s.y && y < s.y + s.h) {""",
"""            ui_cp_blur();
            if (y >= p.y + UI_TH_FONTY && y < p.y + UI_TH_FONTY + UI_TH_FONTH)
                ui_fn_open(1);                  /* v107 */
            {
                SDL_Rect s = ui_theme_strip(&p);

                if (y >= s.y && y < s.y + s.h) {""")

# ---------- Preferences > Subtitles: a fifth pill ----------
edit("five choices",
"""        static const char *const f[4] = { "Player", "Sans", "Serif", "Mono" };

        n = row == 31 ? 4 : 2;""",
"""        static const char *const f[5] = { "Player", "Sans", "Serif", "Mono", "Installed" };   /* v107 */

        n = row == 31 ? 5 : 2;""")
edit("choice applied",
"""    case 31: cfg_sub_font = av_clip(idx, 0, 3); break;  /* v103i */""",
"""    case 31:                                            /* v103i; v107: 4 = an installed family */
        if (idx >= 4)
            ui_fn_open(2);
        else
            cfg_sub_font = av_clip(idx, 0, 3);
        break;""")
edit("pills drawn",
"""                static const char *const name[4] = { "Player", "Sans", "Serif", "Mono" };
""",
"""                static const char *const name[4] = { "Player", "Sans", "Serif", "Mono" };
                char fifth[128];
""")
edit("pill loop",
"""                for (c = 0; c < 4; c++) {       /* v105d: a small pill each: "Aa" in that font, then its name */
                    SDL_Rect r = ui_ch_rect(x0, x1, top, c, 4);""",
"""                for (c = 0; c < 5; c++) {       /* v105d: a small pill each: "Aa" in that font, then its name */
                    SDL_Rect r = ui_ch_rect(x0, x1, top, c, 5);""")
edit("pill content",
"""                    lw = ui_text_width(name[c], 15);
                    left = r.x + FFMAX((r.w - 36 - 8 - lw) / 2, 4);
                    ui_font_sample(c, left + 18, r.y + r.h / 2, a);
                    ui_label(left + 44, r.y + r.h / 2, name[c], 15, on ? ar : 245, on ? ag : 245, on ? ab : 245, a);""",
"""                    if (c == 4) {               /* v107: the installed family: its name, a click opens the list */
                        snprintf(fifth, sizeof(fifth), "%s", on && cfg_sub_family[0] ? cfg_sub_family : "Installed");
                        ui_fit_text(fifth, 15, r.w - 16);
                        ui_label_c(r.x + r.w / 2, r.y + r.h / 2, fifth, 15, on ? ar : 245, on ? ag : 245, on ? ab : 245, a);
                        continue;
                    }
                    lw = ui_text_width(name[c], 15);
                    left = r.x + FFMAX((r.w - 36 - 8 - lw) / 2, 4);
                    ui_font_sample(c, left + 18, r.y + r.h / 2, a);
                    ui_label(left + 44, r.y + r.h / 2, name[c], 15, on ? ar : 245, on ? ag : 245, on ? ab : 245, a);""")
edit("pill clicks",
"""                    for (c = 0; c < 4; c++) {
                        SDL_Rect r = ui_ch_rect(view.x + ui_pr_mg, view.x + view.w - ui_pr_mg, top, c, 4);""",
"""                    for (c = 0; c < 5; c++) {
                        SDL_Rect r = ui_ch_rect(view.x + ui_pr_mg, view.x + view.w - ui_pr_mg, top, c, 5);""")
edit("sample remade",
"""    if (!tex[k] || made_for[k] != renderer) {
        SDL_Color white""",
"""    {                                           /* v107: the samples follow the interface font */
        static int gen[4];

        if (gen[k] != ui_font_gen && tex[k] && made_for[k] == renderer) {
            SDL_DestroyTexture(tex[k]);
            tex[k] = NULL;
        }
        gen[k] = ui_font_gen;
    }
    if (!tex[k] || made_for[k] != renderer) {
        SDL_Color white""")

# ---------- the font list card ----------
edit("list card",
"""static int ui_prefs_event(VideoState *is, SDL_Event *ev)
{""",
r"""/* ---- v107: installed fonts ---- */
#define UI_FN_MAX   800
#define UI_FN_HEAD  56                  /* the card: Back and the title */
#define UI_FN_OWN   44                  /* the "own font" row (subtitles) */
#define UI_FN_ROW   36
#define UI_FN_PX    17
#define UI_FN_MG    18
#define UI_FN_MINH  420

static struct UiFont {
    char *name, *file;
    int rank;
    SDL_Texture *tex;
    SDL_Renderer *made_for;
    int w, h;
    double nud;
} ui_fn[UI_FN_MAX];
static int ui_fn_n = -1;                /* -1 = fc-list was not asked yet */
static int ui_fn_off = 0, ui_fn_show = 0;       /* scroll; show = bring the chosen one into view */
static double ui_fn_own_nud = 0.0;

/* Ask fontconfig for one family, without a shell (the name may come from a subtitle file). An answer of another family is refused. */
static int ui_fc_match(const char *family, char *out, size_t size)
{
    char pat[300], buf[1400], *nl, *tok, *sv = NULL;
    size_t o = 0, got = 0;
    int fd[2], st, ok = 0;
    ssize_t r;
    pid_t pid;

    for (const char *c = family; *c && o + 3 < sizeof(pat); c++) {
        if (strchr("\\-:,", *c))
            pat[o++] = '\\';
        pat[o++] = *c;
    }
    pat[o] = 0;
    if (!o || pipe(fd))
        return 0;
    pid = fork();
    if (pid == 0) {
        dup2(fd[1], 1);
        close(fd[0]);
        close(fd[1]);
        execlp("fc-match", "fc-match", "-f", "%{family}\n%{file}", pat, (char *)NULL);
        _exit(127);
    }
    close(fd[1]);
    while (pid > 0 && got + 1 < sizeof(buf) && (r = read(fd[0], buf + got, sizeof(buf) - 1 - got)) > 0)
        got += r;
    close(fd[0]);
    if (pid > 0)
        waitpid(pid, &st, 0);
    buf[got] = 0;
    if (!(nl = strchr(buf, '\n')))
        return 0;
    *nl++ = 0;
    for (tok = strtok_r(buf, ",", &sv); tok && !ok; tok = strtok_r(NULL, ",", &sv))
        ok = !av_strcasecmp(tok, family);
    if (ok)
        snprintf(out, size, "%s", nl);
    return ok && !access(out, R_OK);
}

/* The same, asked once per name */
static int ui_fc_file(const char *family, char *out, size_t size)
{
    static struct { char name[128], file[512]; } seen[32];
    static int n = 0, next = 0;
    int i;

    for (i = 0; i < n && av_strcasecmp(seen[i].name, family); i++)
        ;
    if (i == n) {
        i = next;
        next = (next + 1) % 32;
        n = FFMIN(n + 1, 32);
        snprintf(seen[i].name, sizeof(seen[i].name), "%s", family);
        if (!ui_fc_match(family, seen[i].file, sizeof(seen[i].file)))
            seen[i].file[0] = 0;
    }
    snprintf(out, size, "%s", seen[i].file);
    return out[0] != 0;
}

static int ui_fn_cmp(const void *a, const void *b)
{
    const struct UiFont *x = a, *y = b;
    int d = av_strcasecmp(x->name, y->name);

    return d ? d : x->rank - y->rank;
}

/* One fc-list call: scalable fonts that have the English letters, one line per family (its regular style if there is one) */
static void ui_fn_load(void)
{
    char line[900];
    FILE *p;
    int i, n = 0;

    if (ui_fn_n >= 0)
        return;
    ui_fn_n = 0;
    p = popen("fc-list -f '%{family[0]}\\t%{style[0]}\\t%{file}\\n' ':lang=en:scalable=true' 2>/dev/null", "r");
    if (!p)
        return;
    while (fgets(line, sizeof(line), p)) {
        char *style, *file, *dot;

        line[strcspn(line, "\n")] = 0;
        if (!(style = strchr(line, '\t')))
            continue;
        *style++ = 0;
        if (!(file = strchr(style, '\t')))
            continue;
        *file++ = 0;
        dot = strrchr(file, '.');
        if (!line[0] || !dot || (av_strcasecmp(dot, ".ttf") && av_strcasecmp(dot, ".otf") && av_strcasecmp(dot, ".ttc")))
            continue;
        if (n == UI_FN_MAX) {           /* full: the styles that are not regular make room */
            qsort(ui_fn, n, sizeof(ui_fn[0]), ui_fn_cmp);
            for (i = 1, n = 1; i < UI_FN_MAX; i++)
                if (av_strcasecmp(ui_fn[i].name, ui_fn[n - 1].name))
                    ui_fn[n++] = ui_fn[i];
                else {
                    av_free(ui_fn[i].name);
                    av_free(ui_fn[i].file);
                }
            if (n == UI_FN_MAX)
                break;
        }
        memset(&ui_fn[n], 0, sizeof(ui_fn[n]));
        ui_fn[n].name = av_strdup(line);
        ui_fn[n].file = av_strdup(file);
        ui_fn[n].rank = !av_strcasecmp(style, "Regular") ? 0 : !av_strcasecmp(style, "Book") || !av_strcasecmp(style, "Roman") ? 1 :
                        !av_strcasecmp(style, "Medium") ? 2 : 3;
        if (ui_fn[n].name && ui_fn[n].file)
            n++;
    }
    pclose(p);
    qsort(ui_fn, n, sizeof(ui_fn[0]), ui_fn_cmp);
    for (i = 0; i < n; i++)
        if (!ui_fn_n || av_strcasecmp(ui_fn[i].name, ui_fn[ui_fn_n - 1].name))
            ui_fn[ui_fn_n++] = ui_fn[i];
        else {
            av_free(ui_fn[i].name);
            av_free(ui_fn[i].file);
        }
}

static void ui_fn_open(int mode)
{
    ui_fn_load();
    ui_fn_mode = mode;
    ui_fn_off = 0;
    ui_fn_show = 1;
}

static void ui_fn_close(void)
{
    int i;

    ui_fn_mode = 0;
    for (i = 0; i < ui_fn_n; i++) {     /* the names drawn in their fonts are let go */
        if (ui_fn[i].tex && ui_fn[i].made_for == renderer)
            SDL_DestroyTexture(ui_fn[i].tex);
        ui_fn[i].tex = NULL;
    }
}

/* The interface font changes: everything that was opened or drawn with the old one goes */
static void ui_font_apply(const char *name, const char *file)
{
    TTF_Font *f;
    int i;

    if (file[0]) {                      /* a font that will not open would leave the pixel font: try it first */
        if (!(f = TTF_OpenFont(file, 16))) {
            ui_apl_say("Could not open that font");
            return;
        }
        TTF_CloseFont(f);
    }
    snprintf(cfg_font, sizeof(cfg_font), "%s", file);
    snprintf(cfg_font_family, sizeof(cfg_font_family), "%s", name);
    for (i = 0; i < UI_FONTS_MAX; i++) {
        if (ui_fonts[i].font)
            TTF_CloseFont(ui_fonts[i].font);
        ui_fonts[i].font = NULL;
    }
    for (i = 0; i < UI_TEXT_CACHE; i++) {
        if (ui_tc[i].tex)
            SDL_DestroyTexture(ui_tc[i].tex);
        ui_tc[i].tex = NULL;
    }
    ui_ttf_state = 0;
    ui_ttf_init();
    ui_font_gen++;
    settings_save();
}

static SDL_Rect ui_fn_rect(const SDL_Rect *p, int wh)
{
    SDL_Rect q = *p;

    q.h = FFMAX(p->h, FFMIN(UI_FN_MINH, wh - p->y - 8));
    return q;
}

static SDL_Rect ui_fn_list(const SDL_Rect *q)
{
    int top = UI_FN_HEAD + (ui_fn_mode == 2 ? UI_FN_OWN : 0);
    SDL_Rect r = { q->x, q->y + top, q->w, q->h - top - 10 };

    return r;
}

static int ui_fn_rows(void)             /* the interface list starts with "System font" */
{
    return ui_fn_n + (ui_fn_mode == 1);
}

static void ui_fn_draw(void)
{
    static int64_t last = 0;
    int64_t now = av_gettime_relative();
    double dt = now - last > 100000 ? 0.016 : (now - last) / 1000000.0;
    SDL_Rect p, q, l;
    int ww, wh, i, rows, sel = -1, first = ui_fn_mode == 1;

    if (!ui_fn_mode)
        return;
    if (!ui_prefs_open) {
        ui_fn_close();
        return;
    }
    last = now;
    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    p = ui_prefs_rect(ww, wh);
    q = ui_fn_rect(&p, wh);
    l = ui_fn_list(&q);
    rows = ui_fn_rows();
    if (cfg_solid) {
        ui_glass(&q, 28);
    } else {
        int gr, gg, gb, ink = ui_ink_dark;

        ui_col_pick(cfg_glassc, &gr, &gg, &gb);
        ui_ink_dark = 0;
        ui_lg_src = ui_blur_tex[2];
        ui_liquid(&q, 28, 22 + gr / 16, 24 + gg / 16, 28 + gb / 16, 55 + cfg_tint, 1);
        ui_lg_src = NULL;
        ui_ink_dark = ink;
        ui_rr_line(&q, (int)(28 * ui_round_k() + 0.5), 85);
    }
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_icon(UI_IC_CHEV_L, q.x + UI_FN_MG + 8, q.y + UI_FN_HEAD / 2, 20, 245, 245, 245, 230);
    ui_label(q.x + UI_FN_MG + 30, q.y + UI_FN_HEAD / 2, first ? "Interface font" : "Subtitle font", 20, 245, 245, 245, 255);
    if (!first) {                       /* the switch */
        int cy = q.y + UI_FN_HEAD + UI_FN_OWN / 2;
        int hot = ui_prefs_my >= q.y + UI_FN_HEAD && ui_prefs_my < l.y && ui_prefs_mx >= q.x && ui_prefs_mx < q.x + q.w;
        int nud = ui_nudge(&ui_fn_own_nud, hot, dt);
        SDL_Rect tr = { q.x + q.w - UI_FN_MG - 42, cy - 11, 42, 22 };
        SDL_Rect kn = { cfg_sub_own ? tr.x + tr.w - 20 : tr.x + 2, cy - 9, 18, 18 };

        ui_label(q.x + UI_FN_MG + nud, cy, "Use the subtitle's own font", 16, 245, 245, 245, hot ? 255 : 210);
        if (cfg_sub_own)
            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 230);
        else
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 45);
        ui_pill(&tr);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 240);
        ui_pill(&kn);
    }
    for (i = 0; i < ui_fn_n; i++)
        if (first ? !strcmp(ui_fn[i].name, cfg_font_family) : cfg_sub_font == 4 && !strcmp(ui_fn[i].name, cfg_sub_family))
            sel = i + first;
    if (first && !cfg_font[0])
        sel = 0;
    if (ui_fn_show && sel >= 0)
        ui_fn_off = sel * UI_FN_ROW - l.h / 2;
    ui_fn_show = 0;
    ui_fn_off = av_clip(ui_fn_off, 0, FFMAX(rows * UI_FN_ROW - l.h, 0));
    if (!rows)
        ui_label_c(q.x + q.w / 2, l.y + 30, "No fonts found", 16, 245, 245, 245, 180);
    SDL_RenderSetClipRect(renderer, &l);
    for (i = ui_fn_off / UI_FN_ROW; i < rows && i * UI_FN_ROW - ui_fn_off < l.h; i++) {
        int y = l.y + i * UI_FN_ROW - ui_fn_off, cy = y + UI_FN_ROW / 2, k = i - first;
        int hot = ui_prefs_mx >= l.x && ui_prefs_mx < l.x + l.w && ui_prefs_my >= FFMAX(y, l.y) && ui_prefs_my < FFMIN(y + UI_FN_ROW, l.y + l.h);
        int cr = i == sel ? av_clip(cfg_bar_r + 40, 0, 255) : 245, cg = i == sel ? av_clip(cfg_bar_g + 40, 0, 255) : 245,
            cb = i == sel ? av_clip(cfg_bar_b + 40, 0, 255) : 245;
        static double sys_nud = 0.0;
        double *nv = k < 0 ? &sys_nud : &ui_fn[k].nud;
        int x = l.x + UI_FN_MG + ui_nudge(nv, hot, dt), tx = x + 30;

        ui_icon(UI_IC_TSIZE, x + 8, cy, 16, cr, cg, cb, hot || i == sel ? 255 : 170);
        if (k < 0) {
            ui_label(tx, cy, "System font", UI_FN_PX, cr, cg, cb, 255);
            continue;
        }
        if (!ui_fn[k].tex || ui_fn[k].made_for != renderer) {
            TTF_Font *f = TTF_OpenFont(ui_fn[k].file, UI_FN_PX);
            SDL_Color white = { 255, 255, 255, 255 };
            SDL_Surface *sf = f ? TTF_RenderUTF8_Blended(f, ui_fn[k].name, white) : NULL;

            ui_fn[k].tex = sf ? SDL_CreateTextureFromSurface(renderer, sf) : NULL;
            if (ui_fn[k].tex) {
                ui_fn[k].made_for = renderer;
                ui_fn[k].w = sf->w;
                ui_fn[k].h = sf->h;
            }
            SDL_FreeSurface(sf);
            if (f)
                TTF_CloseFont(f);
        }
        if (ui_fn[k].tex) {
            SDL_Rect d = { tx, cy - ui_fn[k].h / 2, ui_fn[k].w, ui_fn[k].h };

            SDL_SetTextureColorMod(ui_fn[k].tex, cr, cg, cb);
            SDL_RenderCopy(renderer, ui_fn[k].tex, NULL, &d);
        } else
            ui_label(tx, cy, ui_fn[k].name, UI_FN_PX, cr, cg, cb, 255);
    }
    SDL_RenderSetClipRect(renderer, NULL);
}

/* While the list is up it takes the mouse, the wheel and the keys */
static int ui_fn_event(VideoState *is, SDL_Event *ev, const SDL_Rect *p, int wh)
{
    SDL_Rect q = ui_fn_rect(p, wh), l = ui_fn_list(&q);
    int x, y, i;

    switch (ev->type) {
    case SDL_MOUSEMOTION:
        ui_prefs_mx = ev->motion.x;
        ui_prefs_my = ev->motion.y;
        break;
    case SDL_MOUSEBUTTONDOWN:
        x = ev->button.x;
        y = ev->button.y;
        if (ev->button.button != SDL_BUTTON_LEFT || x < q.x || x >= q.x + q.w || y < q.y || y >= q.y + q.h) {
            ui_fn_close();
            ui_prefs_open = 0;          /* right-click or a click outside closes the panel, as ever */
        } else if (y < q.y + UI_FN_HEAD) {
            if (x < q.x + UI_FN_MG + 40)
                ui_fn_close();
        } else if (y < l.y) {
            cfg_sub_own = !cfg_sub_own;
            settings_save();
        } else if (y < l.y + l.h) {
            i = (y - l.y + ui_fn_off) / UI_FN_ROW - (ui_fn_mode == 1);
            if (ui_fn_mode == 1 && i < 0)
                ui_font_apply("", "");
            else if (i >= 0 && i < ui_fn_n) {
                if (ui_fn_mode == 1)
                    ui_font_apply(ui_fn[i].name, ui_fn[i].file);
                else {
                    cfg_sub_font = 4;
                    snprintf(cfg_sub_family, sizeof(cfg_sub_family), "%s", ui_fn[i].name);
                    settings_save();
                }
            }
        }
        break;
    case SDL_MOUSEWHEEL:
        ui_fn_off -= (ev->wheel.direction == SDL_MOUSEWHEEL_FLIPPED ? -ev->wheel.y : ev->wheel.y) * UI_FN_ROW;
        break;
    case SDL_KEYDOWN:
        if (ev->key.keysym.sym == SDLK_ESCAPE || ev->key.keysym.sym == SDLK_BACKSPACE)
            ui_fn_close();
        else if (ev->key.keysym.sym == SDLK_UP || ev->key.keysym.sym == SDLK_DOWN)
            ui_fn_off += ev->key.keysym.sym == SDLK_UP ? -UI_FN_ROW : UI_FN_ROW;
        else if (ev->key.keysym.sym == SDLK_PAGEUP || ev->key.keysym.sym == SDLK_PAGEDOWN)
            ui_fn_off += ev->key.keysym.sym == SDLK_PAGEUP ? -l.h : l.h;
        break;
    case SDL_TEXTINPUT:
    case SDL_MOUSEBUTTONUP:
        break;
    default:
        return 0;
    }
    ui_wake();
    if (is)
        is->force_refresh = 1;
    return 1;
}

static int ui_prefs_event(VideoState *is, SDL_Event *ev)
{""")
edit("list closes with the panel",
"""    if (!ui_prefs_open) {
        ui_pref_drag = -1;
        ui_cp_drag = 0;
        return 0;
    }
    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    p = ui_prefs_rect(ww, wh);
    view = ui_pg_view(&p);
""",
"""    if (!ui_prefs_open) {
        ui_pref_drag = -1;
        ui_cp_drag = 0;
        if (ui_fn_mode)
            ui_fn_close();                      /* v107 */
        return 0;
    }
    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    p = ui_prefs_rect(ww, wh);
    view = ui_pg_view(&p);
    if (ui_fn_mode && ui_fn_event(is, ev, &p, wh))     /* v107 */
        return 1;
""")
edit("list drawn over the panel",
"""    ui_prefs_draw();
    ui_ink_dark = 0;
    ui_pk_draw();""",
"""    ui_prefs_draw();
    ui_ink_dark = 0;
    ui_fn_draw();                               /* v107 */
    ui_ink_dark = 0;
    ui_pk_draw();""")
edit("panel switch",
"""    if (ui_prefs_open && ui_theme_mode != theme) {      /* v103: from one panel straight to the other */
""",
"""    ui_fn_close();                              /* v107 */
    if (ui_prefs_open && ui_theme_mode != theme) {      /* v103: from one panel straight to the other */
""")

# ---------- subtitles ----------
edit("cue font",
"""    char *s;                    /* the words, the lines apart by \\n */
} UiStCue;""",
"""    char *s;                    /* the words, the lines apart by \\n */
    char *font;                 /* v107: the family the file asks for, or NULL */
} UiStCue;""")
edit("font names from the file",
"""static void ui_st_add(UiSt *s, double t0, double t1, const char *raw)
{""",
r"""/* v107: the styles of an .ass file: name and font */
typedef struct UiStStyles {
    int n, iname, ifont, on;
    char name[64][48], font[64][96];
} UiStStyles;

/* one line of the file or of a track's header */
static void ui_st_style_line(UiStStyles *t, const char *p)
{
    const char *q;
    int k, len;

    if (*p == '[') {
        t->on = !av_strncasecmp(p, "[V4+ Styles]", 12) || !av_strncasecmp(p, "[V4 Styles]", 11);
        return;
    }
    if (!t->on)
        return;
    if (!av_strncasecmp(p, "Format:", 7) || !av_strncasecmp(p, "Style:", 6)) {
        int format = p[0] == 'F' || p[0] == 'f';

        if (!format && t->n >= 64)
            return;
        if (!format)
            t->name[t->n][0] = t->font[t->n][0] = 0;
        for (k = 0, q = p + (format ? 7 : 6); q; k++) {
            while (*q == ' ')
                q++;
            len = (int)strcspn(q, ",\r\n");
            if (format && !av_strncasecmp(q, "Name", 4))
                t->iname = k;
            else if (format && !av_strncasecmp(q, "Fontname", 8))
                t->ifont = k;
            else if (!format && k == t->iname)
                snprintf(t->name[t->n], sizeof(t->name[0]), "%.*s", len, q);
            else if (!format && k == t->ifont)
                snprintf(t->font[t->n], sizeof(t->font[0]), "%.*s", len, q);
            q = q[len] == ',' ? q + len + 1 : NULL;
        }
        if (!format)
            t->n++;
    }
}

static const char *ui_st_style_font(const UiStStyles *t, const char *style, int len)
{
    int i;

    if (*style == '*')
        style++, len--;
    for (i = 0; i < t->n; i++)
        if ((int)strlen(t->name[i]) == len && !strncmp(t->name[i], style, len))
            return t->font[i];
    return NULL;
}

/* The family one cue asks for: {\fnName} or <font face="Name">, else its style's. One font for the whole cue. */
static void ui_st_fontname(const char *raw, const char *style_font, char *out, size_t size)
{
    const char *p, *e;

    out[0] = 0;
    for (p = strstr(raw, "\\fn"); p && !out[0]; p = strstr(p + 3, "\\fn")) {
        e = p + 3 + strcspn(p + 3, "\\}");
        if (*e && e > p + 3)
            snprintf(out, size, "%.*s", (int)(e - p - 3), p + 3);
    }
    for (p = raw; !out[0] && (p = strchr(p, '<')); p++) {
        const char *f, *gt = strchr(p, '>');

        if (!gt || av_strncasecmp(p, "<font", 5) || !(f = av_stristr(p, "face=")) || f > gt)
            continue;
        f += 5;
        if (*f == '"' || *f == '\'')
            e = strchr(f + 1, *f), f++;
        else
            e = f + strcspn(f, " >");
        if (e && e > f)
            snprintf(out, size, "%.*s", (int)(e - f), f);
    }
    if (!out[0] && style_font)
        snprintf(out, size, "%s", style_font);
    if (out[0] == '@')                          /* "@Name" is the upright form for vertical text */
        memmove(out, out + 1, strlen(out));
}

static void ui_st_add(UiSt *s, double t0, double t1, const char *raw, const char *style_font)
{""")
edit("cue keeps its font",
"""    s->cue[s->ncue].s = av_strdup(clean);
    if (s->cue[s->ncue].s)""",
"""    s->cue[s->ncue].s = av_strdup(clean);
    {
        char family[128];

        ui_st_fontname(raw, style_font, family, sizeof(family));
        s->cue[s->ncue].font = family[0] ? av_strdup(family) : NULL;
    }
    if (s->cue[s->ncue].s)""")
edit("cue font freed",
"""    for (i = 0; i < s->ncue; i++)
        av_free(s->cue[i].s);
    s->ncue = 0;""",
"""    for (i = 0; i < s->ncue; i++) {
        av_free(s->cue[i].s);
        av_free(s->cue[i].font);                /* v107 */
    }
    s->ncue = 0;""")
edit("srt call",
"""            ui_st_add(s, t0, t1, body);""",
"""            ui_st_add(s, t0, t1, body, NULL);""")
edit("ass columns",
"""    int istart = 1, iend = 2, itext = 9, nf = 10, events = 0, k;
    char *next, *f[16], *q;
    double t0, t1;
""",
"""    int istart = 1, iend = 2, itext = 9, nf = 10, events = 0, k, istyle = 3;
    char *next, *f[16], *q;
    double t0, t1;
    UiStStyles *st = av_mallocz(sizeof(*st));

    if (st)
        st->ifont = 1;
""")
edit("ass styles read",
"""        if (*p == '[') {
            events = !av_strncasecmp(p, "[Events]", 8);
        } else if""",
"""        if (st)
            ui_st_style_line(st, p);            /* v107 */
        if (*p == '[') {
            events = !av_strncasecmp(p, "[Events]", 8);
        } else if""")
edit("ass style column",
"""                else if (!av_strncasecmp(q, "Text", 4))
                    c = k;""",
"""                else if (!av_strncasecmp(q, "Text", 4))
                    c = k;
                else if (!av_strncasecmp(q, "Style", 5))
                    istyle = k;""")
edit("ass call",
"""                    ui_st_add(s, t0, t1, f[itext]);
            }
        }
        p = next;
    }
}""",
"""                    ui_st_add(s, t0, t1, f[itext], st && istyle < itext ?
                              ui_st_style_font(st, f[istyle] + strspn(f[istyle], " "), (int)strlen(f[istyle] + strspn(f[istyle], " "))) : NULL);
            }
        }
        p = next;
    }
    av_free(st);
}""")
edit("font file",
"""    int k = av_clip(cfg_sub_font, 0, 3);
    char cmd[128];
    FILE *p;

    if (!k)""",
"""    int k = av_clip(cfg_sub_font, 0, 4);
    char cmd[128];
    FILE *p;

    if (k == 4)                                 /* v107: an installed family */
        return ui_fc_file(cfg_sub_family, path[0], sizeof(path[0])) ? path[0] : ui_font_path;
    if (!k)""")
edit("font remade",
"""    static int made = -1;
    int want = cfg_sub_font * 2 + cfg_sub_bold;

    if (ui_stf && ui_stf_px == px && made == want)
        return ui_stf;""",
"""    static int made = -1;
    static char made_file[512] = "";
    static int made_gen = 0;
    int want = cfg_sub_font * 2 + cfg_sub_bold;
    const char *file;

    if (ui_ttf_state == 0)
        ui_ttf_init();
    file = ui_st_own[0] ? ui_st_own : ui_st_font_file();    /* v107 */
    if (ui_stf && ui_stf_px == px && made == want && made_gen == ui_font_gen && !strcmp(made_file, file))
        return ui_stf;""")
edit("font opened",
"""    f = TTF_OpenFont(ui_st_font_file(), px);
    if (!f)
        return ui_stf;
    made = want;""",
"""    f = TTF_OpenFont(file, px);
    if (!f)
        return ui_stf;
    made = want;
    made_gen = ui_font_gen;
    snprintf(made_file, sizeof(made_file), "%s", file);""")
edit("line key size",
"""static char ui_stc_key[1200];                   /* what the lines below were made for */""",
"""static char ui_stc_key[1800];                   /* what the lines below were made for */""")
edit("paint key buffer",
"""    static double bt = 0.0;
    char key[1200];""",
"""    static double bt = 0.0;
    char key[1800];""")
edit("paint key",
"""    snprintf(key, sizeof(key), "%d|%d|%d|%d|%s", px, maxw, cfg_sub_font, cfg_sub_bold, text);""",
"""    snprintf(key, sizeof(key), "%d|%d|%d|%d|%d|%s|%s|%s", px, maxw, cfg_sub_font, cfg_sub_bold, ui_font_gen, cfg_sub_family,
             ui_st_own, text);""")
edit("draw variables",
"""    char text[1024] = "", line[512];
    int i, lo, hi, k;
    double t;

    if (!ui_st_real_video(is) || pic->w < 64 || pic->h < 48)""",
"""    char text[1024] = "", line[512], family[128] = "";
    int i, lo, hi, k;
    double t;

    ui_st_own[0] = 0;
    if (!ui_st_real_video(is) || pic->w < 64 || pic->h < 48)""")
edit("track font",
"""            if (!w)
                continue;
            ui_st_clean(w, line, sizeof(line));""",
"""            if (!w)
                continue;
            if (cfg_sub_own && !family[0]) {    /* v107: the styles of an ASS track are in its header */
                const AVCodecContext *av = is->subdec.avctx;
                const char *style_font = NULL, *a;
                static UiStStyles st;

                if (av && av->codec_id == AV_CODEC_ID_ASS && av->subtitle_header && r->type == SUBTITLE_ASS) {
                    static const AVCodecContext *had;
                    static const uint8_t *had_header;

                    if (had != av || had_header != av->subtitle_header) {
                        const char *h = (const char *)av->subtitle_header;

                        memset(&st, 0, sizeof(st));
                        st.ifont = 1;
                        for (; h && *h; h = strchr(h, '\\n'), h = h ? h + 1 : NULL)
                            ui_st_style_line(&st, h);
                        had = av;
                        had_header = av->subtitle_header;
                    }
                    a = strchr(r->ass, ',');                     /* ReadOrder,Layer,Style, */

                    a = a ? strchr(a + 1, ',') : NULL;
                    if (a)
                        style_font = ui_st_style_font(&st, a + 1, (int)strcspn(a + 1, ","));
                }
                ui_st_fontname(w, style_font, family, sizeof(family));
            }
            ui_st_clean(w, line, sizeof(line));""")
edit("file cue font",
"""            if (t < s->cue[k].t1 && strlen(text) + strlen(s->cue[k].s) + 2 < sizeof(text)) {
""",
"""            if (t < s->cue[k].t1 && strlen(text) + strlen(s->cue[k].s) + 2 < sizeof(text)) {
                if (s->cue[k].font && !family[0])
                    snprintf(family, sizeof(family), "%s", s->cue[k].font);     /* v107 */
""")
edit("own font used",
"""        ui_st_paint(is, pic, text);""",
"""        {
            if (cfg_sub_own && family[0] && !ui_fc_file(family, ui_st_own, sizeof(ui_st_own)))
                ui_st_own[0] = 0;               /* v107: not installed: the chosen font */
            ui_st_paint(is, pic, text);
        }""")

# ---------- Playback panel: the subtitle font row ----------
edit("panel row name",
"""        const char *v = type == UI_PB_STFONT ? font[av_clip(cfg_sub_font, 0, 3)] : pos[av_clip(cfg_sub_pos, 0, 2)];
""",
"""        const char *v = type == UI_PB_STFONT ? font[av_clip(cfg_sub_font, 0, 3)] : pos[av_clip(cfg_sub_pos, 0, 2)];
        char own[128];

        if (type == UI_PB_STFONT && cfg_sub_font == 4) {       /* v107 */
            snprintf(own, sizeof(own), "%s", cfg_sub_family);
            ui_fit_text(own, 16, r->w / 2);
            v = own;
        }
""")
edit("panel row cycle",
"""    case UI_PB_STFONT:   cfg_sub_font = (cfg_sub_font + 1) % 4; break;""",
"""    case UI_PB_STFONT:   cfg_sub_font = cfg_sub_font >= 3 ? (cfg_sub_font == 3 && cfg_sub_family[0] ? 4 : 0) : cfg_sub_font + 1; break;""")

# ---------- lyrics follow the interface font ----------
edit("lyrics layout counter",
"""static int ui_ly_nr, ui_ly_w, ui_ly_px;""",
"""static int ui_ly_nr, ui_ly_w, ui_ly_px;
static int ui_ly_gen = 0;       /* v107: the font the rows were drawn with */""")
edit("lyrics layout remembers",
"""    ui_ly_w = w;
    ui_ly_px = px;
    if (!font)""",
"""    ui_ly_w = w;
    ui_ly_px = px;
    ui_ly_gen = ui_font_gen;
    if (!font)""")
edit("lyrics font",
"""    static int at = 0;
    TTF_Font *nf;

    if (f && at == px)
        return f;""",
"""    static int at = 0, gen = 0;
    TTF_Font *nf;

    if (f && at == px && gen == ui_font_gen)
        return f;""")
edit("lyrics font kept",
"""    f = nf;
    at = px;
    return f;""",
"""    f = nf;
    at = px;
    gen = ui_font_gen;                          /* v107 */
    return f;""")
edit("lyrics laid out again",
"""    if (ui_ly_w != w || ui_ly_px != px)""",
"""    if (ui_ly_w != w || ui_ly_px != px || ui_ly_gen != ui_font_gen)""")

# ---------- Show in Files selects the file ----------
edit("file manager call",
"""static void ui_tvc_do(VideoState *is, int act)
{""",
"""/* v107: ask the file manager to show the file, selected. If there is none that answers, the folder is opened. */
static int ui_reveal_thread(void *arg)
{
    char **u = arg;                             /* [0] "array:string:<file url>", [1] the folder's url */
    int st = 0;
    pid_t pid = fork();

    if (pid == 0) {
        execlp("dbus-send", "dbus-send", "--session", "--print-reply", "--reply-timeout=4000",
               "--dest=org.freedesktop.FileManager1", "/org/freedesktop/FileManager1",
               "org.freedesktop.FileManager1.ShowItems", u[0], "string:", (char *)NULL);
        _exit(127);
    }
    if (pid < 0 || waitpid(pid, &st, 0) != pid || !WIFEXITED(st) || WEXITSTATUS(st)) {
        pid = fork();
        if (pid == 0) {
            execlp("xdg-open", "xdg-open", u[1], (char *)NULL);
            _exit(127);
        }
        if (pid > 0)
            waitpid(pid, &st, 0);
    }
    av_free(u[0]);
    av_free(u[1]);
    av_free(u);
    return 0;
}

static void ui_url_path(const char *path, char *url, size_t size)
{
    const unsigned char *c;
    size_t n = av_strlcpy(url, "file://", size);

    for (c = (const unsigned char *)path; *c && n + 4 < size; c++) {
        if (av_isdigit(*c) || (*c | 32) - 'a' < 26u || strchr("/-_.~", *c))
            url[n++] = *c;
        else
            n += snprintf(url + n, size - n, "%%%02X", *c);
    }
    url[n] = 0;
}

static void ui_reveal(const char *full)
{
    char dir[PATH_MAX + 4096], url[3 * PATH_MAX + 16], *slash, **u = av_mallocz(2 * sizeof(*u));
    SDL_Thread *th;

    if (!u)
        return;
    ui_url_path(full, url, sizeof(url));
    u[0] = av_asprintf("array:string:%s", url);
    snprintf(dir, sizeof(dir), "%s", full);
    if ((slash = strrchr(dir, '/')))
        slash[slash == dir] = 0;
    ui_url_path(dir, url, sizeof(url));
    u[1] = av_strdup(url);
    if (u[0] && u[1] && (th = SDL_CreateThread(ui_reveal_thread, "reveal", u))) {
        SDL_DetachThread(th);
        return;
    }
    av_free(u[0]);
    av_free(u[1]);
    av_free(u);
    ui_apl_say("Could not open the folder");
}

static void ui_tvc_do(VideoState *is, int act)
{""")

SHOW_START = "    case 11: {                                  /* v106: Show in Files: the folder is opened */\n"
SHOW_END = "    case 12: {                                  /* v106: Copy file path */\n"
SHOW_NEW = """    case 11: {                                  /* v106, v107: Show in Files: the file is selected */
        char full[PATH_MAX + 4096];

        ui_full_path(path, full, sizeof(full));
        ui_reveal(full);
        break;
    }
"""

edit("wait header",
"""#include <signal.h>
""",
"""#include <signal.h>
#include <sys/wait.h>     /* v107 */
""")


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else PATH
    with open(path, encoding="utf-8", errors="surrogateescape") as f:
        src = f.read()
    if "/* v107" in src:
        print("already there")
        return
    if "/* v106" not in src:
        sys.exit("v106 is not applied. Nothing written.")
    for name, old, new in edits:
        n = src.count(old)
        if n != 1:
            sys.exit(f"FAILED: {name} (found {n} times). Nothing written.")
        src = src.replace(old, new)
        print("ok:", name)
    a, b = src.find(SHOW_START), src.find(SHOW_END)
    if a < 0 or b <= a:
        sys.exit("FAILED: Show in Files. Nothing written.")
    src = src[:a] + SHOW_NEW + src[b:]
    print("ok: Show in Files")
    with open(path, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(src)
    print(f"Done: {len(edits) + 1} edits.")


if __name__ == "__main__":
    main()
