#!/usr/bin/env python3
# v103i: Lyrics and Subtitles sub-panels, subtitle style settings, rubber-band lyrics scrolling.
# Run from ~/build/ffmpeg-6.1.1 (on top of v103h).
import sys

F = "fftools/ffplay.c"
s = open(F, encoding="utf-8").read()
if "v103i" in s:
    sys.exit("Already applied (v103i is in " + F + ")")

def patch(name, old, new):
    global s
    n = s.count(old)
    if n != 1:
        sys.exit("FAILED: %s (found %d times). Nothing was written." % (name, n))
    s = s.replace(old, new)
    print("ok: " + name)

# ---------- settings ----------
patch("new setting variables",
r'''static int     cfg_sub_size = -1;           /* v100m''',
r'''static int     cfg_sub_op = -1;             /* v103i: how solid the box behind subtitles is, percent (-1 = from the old setting) */
static int     cfg_sub_font = 0, cfg_sub_bold = 0, cfg_sub_shadow = 0;    /* v103i */
static int     cfg_sub_size = -1;           /* v100m''')

patch("settings table: background, opacity, font, bold, outline",
r'''    { "sub_background", ST_INT, &cfg_sub_back, 2, 0, 3, 0, "Box behind subtitles: 0 = none, 1 = light, 2 = medium, 3 = solid",
      "Subtitle background", SC_SUBS, 25 },''',
r'''    { "sub_background", ST_INT, &cfg_sub_back, 1, 0, 3, 0, "Box behind subtitles: 0 = off, 1 = on",
      "Subtitle background", SC_SUBS, 25 },
    { "sub_back_opacity", ST_INT, &cfg_sub_op, 59, -1, 100, 0, "v103i: how solid that box is, a percent (0 to 100)",
      "Subtitle background opacity", SC_SUBS, 29 },
    { "sub_font", ST_INT, &cfg_sub_font, 0, 0, 3, 0, "v103i: subtitle font: 0 = the player's, 1 = sans, 2 = serif, 3 = mono",
      "Subtitle font", SC_SUBS, 30 },
    { "sub_bold", ST_BOOL, &cfg_sub_bold, 0, 0, 1, 0, "v103i: 1 = bold subtitles",
      "Bold subtitles", SC_SUBS, 31 },
    { "sub_outline", ST_BOOL, &cfg_sub_shadow, 0, 0, 1, 0, "v103i: 1 = a dark outline around the letters",
      "Subtitle outline", SC_SUBS, 32 },''')

patch("settings table: colours",
r'''    { "sub_colour", ST_INT, &cfg_sub_col, 0, 0, 1, 0, "0 = white, 1 = yellow",''',
r'''    { "sub_colour", ST_INT, &cfg_sub_col, 0, 0, 5, 0, "0 = white, 1 = yellow, 2 = cyan, 3 = green, 4 = pink, 5 = accent",''')

patch("carry the old background level over",
r'''    cfg_sub_pct = av_clip(cfg_sub_pct, 50, 200);
}

/* Read the settings file.''',
r'''    cfg_sub_pct = av_clip(cfg_sub_pct, 50, 200);
    if (cfg_sub_op < 0)                         /* v103i: light, medium and solid become an opacity */
        cfg_sub_op = cfg_sub_back == 1 ? 31 : cfg_sub_back == 3 ? 100 : 59;
    cfg_sub_back = cfg_sub_back != 0;
}

/* Read the settings file.''')

patch("first run gets the defaults too",
r'''        ui_queue_end_fix();
        settings_save();                        /* No file yet: write the defaults */''',
r'''        ui_queue_end_fix();
        ui_sub_size_fix();                      /* v103i */
        settings_save();                        /* No file yet: write the defaults */''')

# ---------- Preferences page ----------
patch("Preferences row count", "#define UI_PREF_ROWS 29 ", "#define UI_PREF_ROWS 33 ")

patch("Preferences names",
r'''[28] = "Load subtitle files found beside videos"
};''',
r'''[28] = "Load subtitle files found beside videos",
    [29] = "Subtitle background opacity", [30] = "Subtitle font", [31] = "Bold subtitles", [32] = "Subtitle outline"
};''')

patch("Preferences hints",
r'''[28] = "Applies to videos without subtitles of their own."
};''',
r'''[28] = "Applies to videos without subtitles of their own.",
    [29] = "", [30] = "", [31] = "", [32] = ""
};''')

patch("Preferences search words",
r'''[28] = "subtitle caption file load automatic srt"
};''',
r'''[28] = "subtitle caption file load automatic srt",
    [29] = "subtitle caption background box opacity transparency", [30] = "subtitle caption font typeface serif mono sans",
    [31] = "subtitle caption bold weight", [32] = "subtitle caption outline border shadow"
};''')

patch("Preferences icons",
r'''[27] = UI_IC_DROP, [28] = UI_IC_FILE
};''',
r'''[27] = UI_IC_DROP, [28] = UI_IC_FILE,
    [29] = UI_IC_DROP, [30] = UI_IC_TSIZE, [31] = UI_IC_TSIZE, [32] = UI_IC_SUBS
};''')

patch("Preferences choices",
r'''        static const char *const o[5][4] = { { "Small", "Medium", "Large", "Extra large" }, { "None", "Light", "Medium", "Solid" },
                                             { "Bottom", "Raised", "Top" }, { "White", "Yellow" }, { "Off", "On" } };''',
r'''        static const char *const o[5][6] = { { "Small", "Medium", "Large", "Extra large" }, { "Off", "On" },
                                             { "Bottom", "Raised", "Top" }, { "White", "Yellow", "Cyan", "Green", "Pink", "Accent" },
                                             { "Off", "On" } };''')

patch("Preferences choices count",
r'''        for (n = 0; n < 4 && o[row - 25][n]; n++) {''',
r'''        for (n = 0; n < 6 && o[row - 25][n]; n++) {''')

patch("Preferences font, bold, outline choices",
r'''    switch (row) {
    case 0:
        for (i = 0; i < 9; i++) {
            snprintf(store[i], 20, "%gs", ui_seek_choices[i]);''',
r'''    if (row >= 31 && row <= 33) {               /* v103i */
        static const char *const f[4] = { "Player", "Sans", "Serif", "Mono" };

        n = row == 31 ? 4 : 2;
        for (i = 0; i < n; i++) {
            snprintf(store[i], 20, "%s", row == 31 ? f[i] : i ? "On" : "Off");
            names[i] = store[i];
        }
        *sel = row == 31 ? cfg_sub_font : row == 32 ? cfg_sub_bold : cfg_sub_shadow;
        return n;
    }
    switch (row) {
    case 0:
        for (i = 0; i < 9; i++) {
            snprintf(store[i], 20, "%gs", ui_seek_choices[i]);''')

patch("Preferences font, bold, outline set",
r'''    case 29: cfg_sub_auto = idx != 0; break;''',
r'''    case 29: cfg_sub_auto = idx != 0; break;
    case 31: cfg_sub_font = av_clip(idx, 0, 3); break;  /* v103i */
    case 32: cfg_sub_bold = idx != 0; break;
    case 33: cfg_sub_shadow = idx != 0; break;''')

patch("Preferences opacity is a slider",
r'''row == 10 || row == 24;     /* v100m''',
r'''row == 10 || row == 24 || row == 29;     /* v100m''')

patch("Preferences opacity read",
r'''    case 24: return cfg_sub_pct;                /* v100m */''',
r'''    case 24: return cfg_sub_pct;                /* v100m */
    case 29: return cfg_sub_op;                 /* v103i */''')

patch("Preferences opacity write",
r'''    case 24: cfg_sub_pct = (int)(v + 0.5); break;       /* v100m */''',
r'''    case 24: cfg_sub_pct = (int)(v + 0.5); break;       /* v100m */
    case 29: cfg_sub_op = (int)(v + 0.5); break;        /* v103i */''')

patch("Preferences opacity text",
r'''    case 24: snprintf(out, size, "%d%%", cfg_sub_pct); break;       /* v100m */''',
r'''    case 24: snprintf(out, size, "%d%%", cfg_sub_pct); break;       /* v100m */
    case 29: snprintf(out, size, "%d%%", cfg_sub_op); break;        /* v103i */''')

# ---------- drawing the subtitles ----------
patch("subtitle font choice and bold",
r'''static TTF_Font *ui_st_font(int px)
{
    TTF_Font *f;

    if (ui_stf && ui_stf_px == px)''',
r'''static const char *ui_st_font_file(void)        /* v103i: fontconfig is asked once per kind */
{
    static const char *const kind[4] = { "", "sans-serif", "serif", "monospace" };
    static char path[4][512];
    static int asked[4];
    int k = av_clip(cfg_sub_font, 0, 3);
    char cmd[128];
    FILE *p;

    if (!k)
        return ui_font_path;
    if (!asked[k]) {
        asked[k] = 1;
        snprintf(cmd, sizeof(cmd), "fc-match -f '%%{file}' %s 2>/dev/null", kind[k]);
        p = popen(cmd, "r");
        if (p) {
            if (!fgets(path[k], sizeof(path[k]), p))
                path[k][0] = 0;
            pclose(p);
        }
    }
    return path[k][0] && !access(path[k], R_OK) ? path[k] : ui_font_path;
}

static TTF_Font *ui_st_font(int px)
{
    TTF_Font *f;
    static int made = -1;
    int want = cfg_sub_font * 2 + cfg_sub_bold;

    if (ui_stf && ui_stf_px == px && made == want)''')

patch("open the chosen subtitle font",
r'''    f = TTF_OpenFont(ui_font_path, px);
    if (!f)
        return ui_stf;
    TTF_SetFontHinting(f, TTF_HINTING_LIGHT);   /* the same look''',
r'''    f = TTF_OpenFont(ui_st_font_file(), px);
    if (!f)
        return ui_stf;
    made = want;
    TTF_SetFontStyle(f, cfg_sub_bold ? TTF_STYLE_BOLD : TTF_STYLE_NORMAL);
    TTF_SetFontHinting(f, TTF_HINTING_LIGHT);   /* the same look''')

patch("subtitle colours",
r'''static void ui_st_paint(VideoState *is, const SDL_Rect *pic, const char *text)''',
r'''static void ui_st_rgb(int i, int *r, int *g, int *b)    /* v103i: the subtitle colours */
{
    static const int c[5][3] = { { 255, 255, 255 }, { 255, 226, 64 }, { 110, 225, 255 }, { 130, 240, 140 }, { 255, 150, 200 } };

    if (i >= 0 && i < 5) {
        *r = c[i][0];
        *g = c[i][1];
        *b = c[i][2];
    } else {
        *r = cfg_bar_r;
        *g = cfg_bar_g;
        *b = cfg_bar_b;
    }
}

static void ui_st_paint(VideoState *is, const SDL_Rect *pic, const char *text)''')

patch("lay the words out again when font or weight changes",
r'''    snprintf(key, sizeof(key), "%d|%d|%s", px, maxw, text);''',
r'''    snprintf(key, sizeof(key), "%d|%d|%d|%d|%s", px, maxw, cfg_sub_font, cfg_sub_bold, text);''')

patch("box opacity, colour and outline",
r'''        SDL_SetRenderDrawColor(renderer, 0, 0, 0, cfg_sub_back == 1 ? 80 : cfg_sub_back == 3 ? 255 : 150);
        if (cfg_sub_back)
            ui_rr_fill(&box, pad);
        SDL_SetTextureColorMod(ui_stc[i].tex, 255, cfg_sub_col ? 226 : 255, cfg_sub_col ? 64 : 255);
        SDL_RenderCopy(renderer, ui_stc[i].tex, NULL, &dst);''',
r'''        SDL_SetRenderDrawColor(renderer, 0, 0, 0, av_clip(cfg_sub_op, 0, 100) * 255 / 100);
        if (cfg_sub_back)
            ui_rr_fill(&box, pad);
        if (cfg_sub_shadow) {                   /* v103i: the outline: the words in black, a little off in eight directions */
            int d = FFMAX(px / 18, 1), ox, oy;

            SDL_SetTextureColorMod(ui_stc[i].tex, 0, 0, 0);
            for (oy = -1; oy <= 1; oy++)
                for (ox = -1; ox <= 1; ox++) {
                    SDL_Rect o = { dst.x + ox * d, dst.y + oy * d, dst.w, dst.h };

                    if (ox || oy)
                        SDL_RenderCopy(renderer, ui_stc[i].tex, NULL, &o);
                }
        }
        {
            int cr, cg, cb;

            ui_st_rgb(cfg_sub_col, &cr, &cg, &cb);
            SDL_SetTextureColorMod(ui_stc[i].tex, cr, cg, cb);
        }
        SDL_RenderCopy(renderer, ui_stc[i].tex, NULL, &dst);''')

patch("preview line while the Subtitles card is open",
r'''    if (text[0])
        ui_st_paint(is, pic, text);
}''',
r'''    if (!text[0] && ui_info_open && ui_info_mode == 2 && ui_st_is_text(is))      /* v103i: something to look at while styling */
        snprintf(text, sizeof(text), "Subtitle preview");
    if (text[0])
        ui_st_paint(is, pic, text);
}''')

# ---------- the panel ----------
patch("room for more rows, scroll position",
r'''#define UI_PB_MAXR  20''',
r'''#define UI_PB_MAXR  40
static int ui_pb_scroll = 0;    /* v103i: how far a card taller than the window is scrolled */''')

patch("new row types",
r'''       UI_PB_EQROW, UI_PB_EQHEAD, UI_PB_EQPRE, UI_PB_EQBANDS, UI_PB_EQBACK };''',
r'''       UI_PB_EQROW, UI_PB_EQHEAD, UI_PB_EQPRE, UI_PB_EQBANDS, UI_PB_EQBACK,
       UI_PB_STFONT, UI_PB_STBOLD, UI_PB_STCOL, UI_PB_STSHADOW, UI_PB_STBG, UI_PB_STBGA, UI_PB_STPOS, UI_PB_STAUTO, UI_PB_STRESET };''')

patch("the Lyrics and Subtitles cards",
r'''    if (ui_info_mode == 2) {                    /* v101b: the Subtitles card of Playback: Off, the tracks inside, the files */
        if (is && ui_st_real_video(is)) {''',
r'''    if (ui_info_mode == 2) {                    /* v101b: the Subtitles card of Playback: Off, the tracks inside, the files */
        if (is && !ui_st_real_video(is)) {      /* v103i: a song: the Lyrics card */
            if (ui_ly_n > 0)
                ui_pb_add(r, &n, UI_PB_LYON, 0, UI_PB_ROW);
            ui_pb_add(r, &n, UI_PB_STLOAD, 0, UI_PB_ROW);
            if (ui_ms_on && ui_ly_n > 0 && ui_ly_timed && cfg_show_lyrics)
                ui_pb_add(r, &n, UI_PB_LYDLY, 0, UI_PB_ROW);
        }
        if (is && ui_st_real_video(is)) {''')

patch("tracks and files leave room for the settings",
r'''            for (i = 0; i < (int)is->ic->nb_streams && n < UI_PB_MAXR - 2; i++)''',
r'''            for (i = 0; i < (int)is->ic->nb_streams && n < UI_PB_MAXR - 16; i++)''')

patch("subtitle settings in the card",
r'''            for (i = 0; i < ui_st_nfile(is) && n < UI_PB_MAXR - 1; i++)
                ui_pb_add(r, &n, UI_PB_STPICK, 1000 + i, UI_PB_ROW);
        }''',
r'''            for (i = 0; i < ui_st_nfile(is) && n < UI_PB_MAXR - 16; i++)
                ui_pb_add(r, &n, UI_PB_STPICK, 1000 + i, UI_PB_ROW);
            ui_pb_add(r, &n, UI_PB_STLOAD, 0, UI_PB_ROW);                 /* v103i: the rest lives here too */
            ui_pb_add(r, &n, UI_PB_STAUTO, 0, UI_PB_ROW);
            if (ui_st_is_text(is) || is->subtitle_stream < 0) {           /* picture subtitles cannot be restyled */
                ui_pb_add(r, &n, UI_PB_TABHEAD, 0, 14);
                ui_pb_add(r, &n, UI_PB_STSIZE, 3, UI_PB_ROW);
                if (ui_st_is_text(is))
                    ui_pb_add(r, &n, UI_PB_STDLY, 0, UI_PB_ROW);
                ui_pb_add(r, &n, UI_PB_STFONT, 0, UI_PB_ROW);
                ui_pb_add(r, &n, UI_PB_STBOLD, 0, UI_PB_ROW);
                ui_pb_add(r, &n, UI_PB_STCOL, 0, UI_PB_ROW);
                ui_pb_add(r, &n, UI_PB_STSHADOW, 0, UI_PB_ROW);
                ui_pb_add(r, &n, UI_PB_STBG, 0, UI_PB_ROW);
                if (cfg_sub_back)
                    ui_pb_add(r, &n, UI_PB_STBGA, 4, UI_PB_ROW);
                ui_pb_add(r, &n, UI_PB_STPOS, 0, UI_PB_ROW);
                ui_pb_add(r, &n, UI_PB_STRESET, 0, UI_PB_ROW);
            }
        }''')

# the main Playback panel keeps one row only
a = s.index("    if (is && ui_st_real_video(is)) {                           /* v101b: every video")
b = s.index("    if (cfg_tabs) {                                         /* the options of the tab", a)
s = s[:a] + r'''    if (is) {                                                   /* v103i: one row, Subtitles or Lyrics; the rest is in its card */
        if (ui_st_real_video(is))
            ui_st_ready(is);
        ui_pb_add(r, &n, UI_PB_SUB, 0, UI_PB_ROW);
    }
''' + s[b:]
print("ok: the Playback panel keeps one Subtitles or Lyrics row")

patch("panel no taller than the window",
r'''    p.h = ui_info_mode ? ui_pb_h() : 2 * UI_I_PAD + rows * UI_I_ROW;''',
r'''    p.h = ui_info_mode ? FFMIN(ui_pb_h(), FFMAX(wh - 16, 80)) : 2 * UI_I_PAD + rows * UI_I_ROW;''')

patch("rows follow the scroll",
r'''    q.y = p->y + UI_I_PAD;
    q.w = p->w;
    for (k = 0; k < i; k++)''',
r'''    q.y = p->y + UI_I_PAD - ui_pb_scroll;
    q.w = p->w;
    for (k = 0; k < i; k++)''')

patch("Lyrics row text and icon",
r'''    ui_pb_icon(r, type == UI_PB_AUDIO ? UI_IC_MUSIC : type == UI_PB_VIDEO ? UI_IC_VIDEO : UI_IC_SUBS, hot);       /* v101i */''',
r'''    if (type == UI_PB_SUB && cur_tab->is && !ui_st_real_video(cur_tab->is)) {      /* v103i: a song */
        const char *v = !ui_ly_n ? "None" : cfg_show_lyrics ? "On" : "Off";

        ui_pb_icon(r, UI_IC_LYRICS, hot);
        ui_label(r->x + 20 + UI_Q_ICW, cy, "Lyrics", 18, 240, 240, 240, hot ? 255 : 220);
        ui_label(r->x + r->w - 38 - ui_text_width(v, 16), cy, v, 16, 200, 200, 200, 230);
        ui_label(r->x + r->w - 24, cy, "\xe2\x80\xba", 18, 200, 200, 200, 230);
        return;
    }
    ui_pb_icon(r, type == UI_PB_AUDIO ? UI_IC_MUSIC : type == UI_PB_VIDEO ? UI_IC_VIDEO : UI_IC_SUBS, hot);       /* v101i */''')

patch("draw and click for the new rows",
r'''static void ui_st_pick_row(const SDL_Rect *r, int idx, int hot)      /* v100g */''',
r'''/* v103i: the style rows of the Subtitles card */
static void ui_pb_switch(const SDL_Rect *r, int on)
{
    int cy = r->y + r->h / 2;
    SDL_Rect sw = { r->x + r->w - 60, cy - 10, 40, 20 }, kn = { 0, cy - 7, 14, 14 };

    if (on)
        SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 235);
    else
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 70);
    ui_pill(&sw);
    kn.x = on ? sw.x + sw.w - kn.w - 3 : sw.x + 3;
    SDL_SetRenderDrawColor(renderer, 245, 245, 245, 255);
    ui_pill(&kn);
}

static SDL_Rect ui_pb_swatch(const SDL_Rect *r, int i)
{
    return (SDL_Rect){ r->x + r->w - 20 - (6 - i) * 24 + 6, r->y + r->h / 2 - 8, 16, 16 };
}

static void ui_pb_style(const SDL_Rect *r, int type, int hot)
{
    static const char *const font[4] = { "Player", "Sans", "Serif", "Mono" };
    static const char *const pos[3] = { "Bottom", "Raised", "Top" };
    int cy = r->y + r->h / 2, i, cr, cg, cb;
    SDL_Rect b = { r->x + 10, r->y + 3, r->w - 20, r->h - 6 };
    const char *name = type == UI_PB_STFONT ? "Font" : type == UI_PB_STBOLD ? "Bold" : type == UI_PB_STCOL ? "Text colour" :
                       type == UI_PB_STSHADOW ? "Outline" : type == UI_PB_STBG ? "Background" : type == UI_PB_STPOS ? "Position" :
                       type == UI_PB_STAUTO ? "Load matching files" : "Reset subtitle style";

    if (hot) {
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 22);
        ui_pill(&b);
    }
    ui_pb_icon(r, type == UI_PB_STAUTO ? UI_IC_FILE : type == UI_PB_STFONT || type == UI_PB_STBOLD ? UI_IC_TSIZE :
                  type == UI_PB_STCOL || type == UI_PB_STBG ? UI_IC_DROP : UI_IC_SUBS, hot);
    ui_label(r->x + 20 + UI_Q_ICW, cy, name, 18, 240, 240, 240, hot ? 255 : 220);
    if (type == UI_PB_STBOLD)
        ui_pb_switch(r, cfg_sub_bold);
    else if (type == UI_PB_STSHADOW)
        ui_pb_switch(r, cfg_sub_shadow);
    else if (type == UI_PB_STBG)
        ui_pb_switch(r, cfg_sub_back);
    else if (type == UI_PB_STAUTO)
        ui_pb_switch(r, cfg_sub_auto);
    else if (type == UI_PB_STFONT || type == UI_PB_STPOS) {
        const char *v = type == UI_PB_STFONT ? font[av_clip(cfg_sub_font, 0, 3)] : pos[av_clip(cfg_sub_pos, 0, 2)];

        ui_label(r->x + r->w - 38 - ui_text_width(v, 16), cy, v, 16, 200, 200, 200, 230);
        ui_label(r->x + r->w - 24, cy, "\xe2\x80\xba", 18, 200, 200, 200, 230);
    } else if (type == UI_PB_STCOL) {
        for (i = 0; i < 6; i++) {
            SDL_Rect d = ui_pb_swatch(r, i), ring = { d.x - 3, d.y - 3, d.w + 6, d.h + 6 };

            if (i == cfg_sub_col) {
                SDL_SetRenderDrawColor(renderer, 255, 255, 255, 110);
                ui_pill(&ring);
            }
            ui_st_rgb(i, &cr, &cg, &cb);
            SDL_SetRenderDrawColor(renderer, cr, cg, cb, 255);
            ui_pill(&d);
        }
    }
}

static void ui_pb_style_click(const SDL_Rect *r, int type, int x)
{
    int i;

    switch (type) {
    case UI_PB_STFONT:   cfg_sub_font = (cfg_sub_font + 1) % 4; break;
    case UI_PB_STPOS:    cfg_sub_pos = (cfg_sub_pos + 1) % 3; break;
    case UI_PB_STBOLD:   cfg_sub_bold = !cfg_sub_bold; break;
    case UI_PB_STSHADOW: cfg_sub_shadow = !cfg_sub_shadow; break;
    case UI_PB_STBG:     cfg_sub_back = !cfg_sub_back; break;
    case UI_PB_STAUTO:   cfg_sub_auto = !cfg_sub_auto; break;
    case UI_PB_STCOL:
        for (i = 0; i < 6; i++) {
            SDL_Rect d = ui_pb_swatch(r, i);

            if (x >= d.x - 4 && x < d.x + d.w + 4)
                cfg_sub_col = i;
        }
        break;
    default:            /* reset: the look only, not the timing */
        cfg_sub_pct = 100;
        cfg_sub_font = cfg_sub_bold = cfg_sub_shadow = cfg_sub_col = cfg_sub_pos = 0;
        cfg_sub_back = 1;
        cfg_sub_op = 59;
        ui_apl_say("Subtitle style reset");
        break;
    }
    settings_save();
}

static void ui_st_pick_row(const SDL_Rect *r, int idx, int hot)      /* v100g */''')

patch("slider names have room",
r'''    *x0 = p->x + 20 + UI_Q_ICW + ui_text_width("Playback speed", 18) + 22;''',
r'''    *x0 = p->x + 20 + UI_Q_ICW + ui_text_width(ui_info_mode == 2 ? "Background opacity" : "Playback speed", 18) + 22;''')

patch("opacity slider: drag",
r'''    else if (row == 0)
        cfg_crossfade = av_clip((int)(t * 10.0 + 0.5), 0, 10);''',
r'''    else if (row == 4)
        cfg_sub_op = av_clip((int)(t * 100.0 + 0.5), 0, 100);              /* v103i */
    else if (row == 0)
        cfg_crossfade = av_clip((int)(t * 10.0 + 0.5), 0, 10);''')

patch("opacity slider: wheel",
r'''    if (row == 3) {                             /* v100m: subtitle size, a step of 5 percent */''',
r'''    if (row == 4) {                             /* v103i */
        cfg_sub_op = av_clip(cfg_sub_op + dir * 5, 0, 100);
        settings_save();
        return;
    }
    if (row == 3) {                             /* v100m: subtitle size, a step of 5 percent */''')

patch("opacity slider: hover memory", "static double ui_qs_nud[4]; ", "static double ui_qs_nud[5]; ")

patch("opacity slider: icon and name",
r'''    ui_icon(row == 3 ? UI_IC_TSIZE''',
r'''    ui_icon(row == 4 ? UI_IC_DROP : row == 3 ? UI_IC_TSIZE''')
patch("opacity slider: label",
r'''row == 3 ? "Subtitle size" : row == 2 ?''',
r'''row == 4 ? "Background opacity" : row == 3 ? "Subtitle size" : row == 2 ?''')
patch("opacity slider: fill",
r'''    else if (row == 3)
        t = (av_clip(cfg_sub_pct, 50, 200) - 50) / 150.0;       /* v100m */''',
r'''    else if (row == 3)
        t = (av_clip(cfg_sub_pct, 50, 200) - 50) / 150.0;       /* v100m */
    else if (row == 4)
        t = av_clip(cfg_sub_op, 0, 100) / 100.0;                /* v103i */''')
patch("opacity slider: value",
r'''        snprintf(text, sizeof(text), "%d%%", cfg_sub_pct);      /* v100m */''',
r'''        snprintf(text, sizeof(text), "%d%%", cfg_sub_pct);      /* v100m */
    } else if (row == 4) {
        snprintf(text, sizeof(text), "%d%%", cfg_sub_op);       /* v103i */''')

patch("draw: clip and scroll",
r'''    ui_glass(&p, 22);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_GetMouseState(&mx, &my);
    ui_xf_anim = 0;''',
r'''    ui_glass(&p, 22);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_GetMouseState(&mx, &my);
    {                                           /* v103i: a card taller than the window scrolls */
        static int mode = -1;
        SDL_Rect clip = { p.x, p.y + 4, p.w, p.h - 8 };

        if (mode != ui_info_mode)
            ui_pb_scroll = 0;
        mode = ui_info_mode;
        ui_pb_scroll = av_clip(ui_pb_scroll, 0, FFMAX(ui_pb_h() - p.h, 0));
        SDL_RenderSetClipRect(renderer, &clip);
    }
    ui_xf_anim = 0;''')

patch("draw: the opacity slider does not nudge twice",
r'''        case UI_PB_STSIZE:
        case UI_PB_TRANSPORT:
        case UI_PB_TABHEAD:
        case UI_PB_EQPRE:''',
r'''        case UI_PB_STSIZE:
        case UI_PB_STBGA:
        case UI_PB_TRANSPORT:
        case UI_PB_TABHEAD:
        case UI_PB_EQPRE:''')

patch("draw: the new rows",
r'''        case UI_PB_STSIZE:                      /* v100m: a slider, like the speed */
            ui_pb_slider(&p, &r, rows[i].idx, hot, dt);
            break;''',
r'''        case UI_PB_STSIZE:                      /* v100m: a slider, like the speed */
        case UI_PB_STBGA:
            ui_pb_slider(&p, &r, rows[i].idx, hot, dt);
            break;
        case UI_PB_STFONT: case UI_PB_STBOLD: case UI_PB_STCOL: case UI_PB_STSHADOW:     /* v103i */
        case UI_PB_STBG: case UI_PB_STPOS: case UI_PB_STAUTO: case UI_PB_STRESET:
            ui_pb_style(&r, rows[i].type, hot);
            break;''')

patch("draw: end of clip",
r'''        default:                                /* the track rows */
            ui_pb_track(&r, rows[i].type, hot);
            break;
        }
    }
}''',
r'''        default:                                /* the track rows */
            ui_pb_track(&r, rows[i].type, hot);
            break;
        }
    }
    SDL_RenderSetClipRect(renderer, NULL);
}''')

patch("click: the new rows",
r'''        case UI_PB_STSIZE:                      /* v100m */
            if (ui_qs_hit(p, x)) {''',
r'''        case UI_PB_STSIZE:                      /* v100m */
        case UI_PB_STBGA:
            if (ui_qs_hit(p, x)) {''')

patch("click: name of the opacity slider resets it",
r'''                cfg_sub_pct = 100;              /* v100m: a click on the name: back to the medium size */
                settings_save();
            }''',
r'''                cfg_sub_pct = 100;              /* v100m: a click on the name: back to the medium size */
                settings_save();
            } else if (rows[i].type == UI_PB_STBGA) {
                cfg_sub_op = 59;                /* v103i */
                settings_save();
            }''')

patch("click: style rows",
r'''        case UI_PB_STPICK:
            if (is)
                ui_st_pick(is, rows[i].idx);
            break;''',
r'''        case UI_PB_STPICK:
            if (is)
                ui_st_pick(is, rows[i].idx);
            break;
        case UI_PB_STFONT: case UI_PB_STBOLD: case UI_PB_STCOL: case UI_PB_STSHADOW:     /* v103i */
        case UI_PB_STBG: case UI_PB_STPOS: case UI_PB_STAUTO: case UI_PB_STRESET:
            ui_pb_style_click(&r, rows[i].type, x);
            if (is)
                is->force_refresh = 1;
            break;''')

patch("wheel: opacity slider, and scrolling the card",
r'''    for (i = 0; i < n; i++) {
        r = ui_pb_rect(&p, rows, i);
        if (my < r.y || my >= r.y + r.h)
            continue;
        if (rows[i].type == UI_PB_XF || rows[i].type == UI_PB_SLEEP || rows[i].type == UI_PB_SPEED || rows[i].type == UI_PB_STSIZE)''',
r'''    if (ui_pb_h() > p.h) {                      /* v103i: off the sliders the wheel scrolls a tall card */
        int adjusts = 0;

        for (i = 0; i < n; i++) {
            r = ui_pb_rect(&p, rows, i);
            if (my >= r.y && my < r.y + r.h)
                adjusts = rows[i].type == UI_PB_STSIZE || rows[i].type == UI_PB_STBGA || rows[i].type == UI_PB_STDLY ||
                          rows[i].type == UI_PB_LYDLY || rows[i].type == UI_PB_SPEED || rows[i].type == UI_PB_XF ||
                          rows[i].type == UI_PB_SLEEP || rows[i].type == UI_PB_TRANSPORT || rows[i].type == UI_PB_EQBANDS;
        }
        if (!adjusts) {
            ui_pb_scroll = av_clip(ui_pb_scroll - ev->wheel.y * 40, 0, ui_pb_h() - p.h);
            if (is)
                is->force_refresh = 1;
            return 1;
        }
    }
    for (i = 0; i < n; i++) {
        r = ui_pb_rect(&p, rows, i);
        if (my < r.y || my >= r.y + r.h)
            continue;
        if (rows[i].type == UI_PB_XF || rows[i].type == UI_PB_SLEEP || rows[i].type == UI_PB_SPEED || rows[i].type == UI_PB_STSIZE ||
            rows[i].type == UI_PB_STBGA)''')

# ---------- lyrics: ceiling, floor and bounce ----------
patch("lyrics scroll limits",
r'''static int64_t ui_ly_man_t;
''',
r'''static int64_t ui_ly_man_t;
static double ui_ly_lo, ui_ly_hi;               /* v103i: how far a hand scroll may go before it pulls back */
''')

patch("lyrics spring back",
r'''        want = (first + rows / 2.0) * lh - h * 0.4 + ui_ly_man;
    } else {
        max = FFMAX(ui_ly_nr * lh - h, 0);
        ui_ly_man = av_clipd(ui_ly_man, 0, max);
        want = ui_ly_man;
    }''',
r'''        want = (first + rows / 2.0) * lh - h * 0.4;
        ui_ly_lo = FFMIN(0.5 * lh - h * 0.4 - want, 0.0);                       /* the first line */
        ui_ly_hi = FFMAX((ui_ly_nr - 0.5) * lh - h * 0.4 - want, 0.0);          /* the last line */
    } else {
        max = FFMAX(ui_ly_nr * lh - h, 0);
        want = 0.0;
        ui_ly_lo = 0.0;
        ui_ly_hi = max;
    }
    if (ui_ly_man < ui_ly_lo || ui_ly_man > ui_ly_hi) {         /* v103i: past an end: bounce back once the hand stops */
        double end = ui_ly_man < ui_ly_lo ? ui_ly_lo : ui_ly_hi;

        if (now - ui_ly_man_t > 90000)
            ui_ly_man += (end - ui_ly_man) * 0.2;
        if (fabs(end - ui_ly_man) < 0.5)
            ui_ly_man = end;
        ui_vi_until = now + 120000;
    }
    want += ui_ly_man;''')

patch("lyrics resistance past an end",
r'''        ui_ly_man -= dy * ui_ly_px * 3;
        ui_ly_man_t = av_gettime_relative();''',
r'''        {                                       /* v103i: past an end it gives a little, with resistance */
            double step = -dy * ui_ly_px * 3, next = ui_ly_man + step, give = ui_ly_px * 17 / 10 * 2.5, edge;

            if (step > 0 && next > ui_ly_hi) {
                edge = FFMAX(ui_ly_man, ui_ly_hi);
                next = edge + (next - edge) * 0.3;
            } else if (step < 0 && next < ui_ly_lo) {
                edge = FFMIN(ui_ly_man, ui_ly_lo);
                next = edge + (next - edge) * 0.3;
            }
            ui_ly_man = av_clipd(next, ui_ly_lo - give, ui_ly_hi + give);
        }
        ui_ly_man_t = av_gettime_relative();''')

open(F, "w", encoding="utf-8").write(s)
print("Done: v103i applied")
