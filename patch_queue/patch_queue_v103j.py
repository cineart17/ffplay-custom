#!/usr/bin/env python3
# v103j: lyrics text size slider, click a timed lyric line to jump there. Run from ~/build/ffmpeg-6.1.1 (on top of v103i).
import sys

F = "fftools/ffplay.c"
s = open(F, encoding="utf-8").read()
if "v103j" in s:
    sys.exit("Already applied (v103j is in " + F + ")")
if "v103i" not in s:
    sys.exit("FAILED: apply patch_queue_v103i.py first. Nothing was written.")

def patch(name, old, new):
    global s
    n = s.count(old)
    if n != 1:
        sys.exit("FAILED: %s (found %d times). Nothing was written." % (name, n))
    s = s.replace(old, new)
    print("ok: " + name)

patch("lyrics size variable",
r'''static int     cfg_show_lyrics = 1; ''',
r'''static int     cfg_ly_pct = 100;            /* v103j: size of the lyrics, a percent (60 to 180) */
static int     cfg_show_lyrics = 1; ''')

patch("lyrics size setting",
r'''    { "show_lyrics", ST_BOOL,''',
r'''    { "lyrics_scale", ST_INT, &cfg_ly_pct, 100, 60, 180, 0, "v103j: size of the lyrics, a percent (60 to 180). The Lyrics size slider" },
    { "show_lyrics", ST_BOOL,''')

patch("new row type",
r'''UI_PB_STPOS, UI_PB_STAUTO, UI_PB_STRESET };''',
r'''UI_PB_STPOS, UI_PB_STAUTO, UI_PB_STRESET, UI_PB_LYSIZE };''')

patch("slider in the Lyrics sub-panel",
r'''            ui_pb_add(r, &n, UI_PB_STLOAD, 0, UI_PB_ROW);
            if (ui_ms_on && ui_ly_n > 0''',
r'''            ui_pb_add(r, &n, UI_PB_STLOAD, 0, UI_PB_ROW);
            if (ui_ly_n > 0 && cfg_show_lyrics)
                ui_pb_add(r, &n, UI_PB_LYSIZE, 5, UI_PB_ROW);              /* v103j */
            if (ui_ms_on && ui_ly_n > 0''')

patch("slider: hover memory", "static double ui_qs_nud[5]; ", "static double ui_qs_nud[6]; ")

patch("slider: drag",
r'''    else if (row == 4)
        cfg_sub_op =''',
r'''    else if (row == 5)
        cfg_ly_pct = av_clip((int)(60.0 + t * 120.0 + 0.5), 60, 180);    /* v103j */
    else if (row == 4)
        cfg_sub_op =''')

patch("slider: wheel",
r'''    if (row == 4) {                             /* v103i */''',
r'''    if (row == 5) {                             /* v103j */
        cfg_ly_pct = av_clip(cfg_ly_pct + dir * 5, 60, 180);
        settings_save();
        return;
    }
    if (row == 4) {                             /* v103i */''')

patch("slider: icon", r'''    ui_icon(row == 4 ?''', r'''    ui_icon(row == 5 ? UI_IC_TSIZE : row == 4 ?''')
patch("slider: name", r'''row == 4 ? "Background opacity" :''', r'''row == 5 ? "Lyrics size" : row == 4 ? "Background opacity" :''')
patch("slider: fill",
r'''    else if (row == 4)
        t = av_clip(cfg_sub_op, 0, 100) / 100.0;''',
r'''    else if (row == 5)
        t = (av_clip(cfg_ly_pct, 60, 180) - 60) / 120.0;        /* v103j */
    else if (row == 4)
        t = av_clip(cfg_sub_op, 0, 100) / 100.0;''')
patch("slider: value",
r'''    } else if (row == 4) {
        snprintf(text, sizeof(text), "%d%%", cfg_sub_op);''',
r'''    } else if (row == 5) {
        snprintf(text, sizeof(text), "%d%%", cfg_ly_pct);       /* v103j */
    } else if (row == 4) {
        snprintf(text, sizeof(text), "%d%%", cfg_sub_op);''')

patch("draw: no double nudge",
r'''        case UI_PB_STBGA:
        case UI_PB_TRANSPORT:''',
r'''        case UI_PB_STBGA:
        case UI_PB_LYSIZE:
        case UI_PB_TRANSPORT:''')
patch("draw: the slider",
r'''        case UI_PB_STBGA:
            ui_pb_slider(''',
r'''        case UI_PB_STBGA:
        case UI_PB_LYSIZE:
            ui_pb_slider(''')
patch("click: the slider",
r'''        case UI_PB_STBGA:
            if (ui_qs_hit(p, x)) {''',
r'''        case UI_PB_STBGA:
        case UI_PB_LYSIZE:
            if (ui_qs_hit(p, x)) {''')
patch("click: name resets it",
r'''            } else if (rows[i].type == UI_PB_STBGA) {''',
r'''            } else if (rows[i].type == UI_PB_LYSIZE) {
                cfg_ly_pct = 100;               /* v103j */
                settings_save();
            } else if (rows[i].type == UI_PB_STBGA) {''')
patch("wheel: adjusts over the slider",
r'''rows[i].type == UI_PB_STBGA || rows[i].type == UI_PB_STDLY ||''',
r'''rows[i].type == UI_PB_STBGA || rows[i].type == UI_PB_STDLY || rows[i].type == UI_PB_LYSIZE ||''')
patch("wheel: the slider",
r'''            rows[i].type == UI_PB_STBGA)''',
r'''            rows[i].type == UI_PB_STBGA || rows[i].type == UI_PB_LYSIZE)''')

# the lyrics get a font of their own: a size slider would fill the shared list of 32 sizes
patch("lyrics font",
r'''static void ui_ly_layout(int w, int px)
{
    TTF_Font *font = ui_font(px);''',
r'''static TTF_Font *ui_ly_font(int px)              /* v103j: one font, opened again when the size changes */
{
    static TTF_Font *f = NULL;
    static int at = 0;
    TTF_Font *nf;

    if (f && at == px)
        return f;
    if (ui_ttf_state == 0)
        ui_ttf_init();
    if (ui_ttf_state < 0 || !(nf = TTF_OpenFont(ui_font_path, px)))
        return f;
    TTF_SetFontHinting(nf, TTF_HINTING_LIGHT);
    TTF_SetFontKerning(nf, 1);
    if (f)
        TTF_CloseFont(f);
    f = nf;
    at = px;
    return f;
}

static void ui_ly_layout(int w, int px)
{
    TTF_Font *font = ui_ly_font(px);''')

patch("apply the size",
r'''    int lh = px * 17 / 10, h = bottom - top, i, cur = -1, first = -1, rows = 0;''',
r'''    int lh, h = bottom - top, i, cur = -1, first = -1, rows = 0, over = -1;''')
patch("line height follows the size",
r'''    if (strcmp(ui_ly_path, q_items[q_pos]))
        ui_ly_load(is, q_items[q_pos]);''',
r'''    px = (px * av_clip(cfg_ly_pct, 60, 180) + 50) / 100;        /* v103j */
    lh = px * 17 / 10;
    if (strcmp(ui_ly_path, q_items[q_pos]))
        ui_ly_load(is, q_items[q_pos]);''')

patch("which line is under the mouse",
r'''static void ui_ly_draw(VideoState *is, int tc, int w, int top, int bottom, double pos, int px)
{''',
r'''static int ui_ly_line_at(int x, int y)          /* v103j: the timed line drawn at x, y (-1 = none) */
{
    int lh = ui_ly_px * 17 / 10, i, ly;

    if (!ui_ly_timed || !ui_ly_area.h || lh <= 0 || x < ui_ly_area.x || x >= ui_ly_area.x + ui_ly_area.w ||
        y < ui_ly_area.y || y >= ui_ly_area.y + ui_ly_area.h)
        return -1;
    i = (int)floor((y - ui_ly_area.y + ui_ly_at) / lh);
    if (i < 0 || i >= ui_ly_nr || !ui_lyr[i].tex || abs(x - (ui_ly_area.x + ui_ly_area.w / 2)) > ui_lyr[i].w / 2 + 16)
        return -1;
    ly = (int)(ui_ly_area.y + i * lh - ui_ly_at);
    return ly < ui_ly_area.y || ly + lh > ui_ly_area.y + ui_ly_area.h ? -1 : ui_lyr[i].line;
}

static void ui_ly_draw(VideoState *is, int tc, int w, int top, int bottom, double pos, int px)
{''')

patch("light up the line under the mouse",
r'''    for (i = 0; i < ui_ly_nr; i++) {
        double y = top + i * lh - ui_ly_at, edge''',
r'''    if (ui_hov_x >= 0 && !ui_tv_on(is) && !ui_menu_open && !ui_info_open)     /* v103j */
        over = ui_ly_line_at(ui_hov_x, ui_hov_y);
    for (i = 0; i < ui_ly_nr; i++) {
        double y = top + i * lh - ui_ly_at, edge''')
patch("brighter when hovered",
r'''ui_lyr[i].line == cur ? 255 : 95;''',
r'''ui_lyr[i].line == cur ? 255 : ui_lyr[i].line == over ? 190 : 95;''')

patch("click a line to jump there",
r'''    for (i = 0; i < 7; i++)
        if (ui_ms_in(&ui_ms_bt[i], x, y))
            break;
    if (i == 7)
        return 0;''',
r'''    for (i = 0; i < 7; i++)
        if (ui_ms_in(&ui_ms_bt[i], x, y))
            break;
    if (i == 7) {
        int line = ui_tv_on(is) ? -1 : ui_ly_line_at(x, y);             /* v103j */

        if (line >= 0 && is->ic && is->ic->duration > 0) {
            int64_t start = is->ic->start_time != AV_NOPTS_VALUE ? is->ic->start_time : 0;
            double t = av_clipd(ui_ly[line].t + ui_ly_delay, 0.0, is->ic->duration / (double)AV_TIME_BASE * 0.995);

            ui_ms_seek_f = t * AV_TIME_BASE / is->ic->duration;         /* the highlight moves at once */
            ui_ms_seek_t = av_gettime_relative();
            ui_ly_man = 0;
            stream_seek(is, start + (int64_t)(t * AV_TIME_BASE), 0, 0);
            return 1;
        }
        return 0;
    }''')

open(F, "w", encoding="utf-8").write(s)
print("Done: v103j applied")
