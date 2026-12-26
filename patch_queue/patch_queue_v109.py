#!/usr/bin/env python3
"""v108f -> v109: the tab grid view (Ctrl+G or the new title bar button).
Run from the FFmpeg folder:  python3 ../patch_queue_v109.py"""
import sys

PATH = "fftools/ffplay.c"

EDITS = [
    ('static void ui_rc_clear(void);\n',
     "static void ui_rc_clear(void);\nstatic int ui_tg_on;                            /* v109: the tab grid is up (the code is before the title bar's drawing) */\nstatic int ui_tg_live(void);\nstatic void ui_tg_draw(int ww, int wh);\nstatic int ui_tg_event(VideoState *is, SDL_Event *e);\nstatic void ui_tg_toggle(void);\nstatic void ui_tg_close(void);\nstatic int cfg_grid_scroll = 0;                 /* v109: 0 = auto, 1 = down, 2 = right */\nstatic int ui_window_mouse(VideoState *is, SDL_Event *ev);\n", 1),
    ('    { "sub_own_font", ST_BOOL,',
     '    { "grid_scroll", ST_INT, &cfg_grid_scroll, 0, 0, 2, 0,\n      "v109: tab grid, how it scrolls when the tabs do not fit: 0 = auto, 1 = down, 2 = right" },\n    { "sub_own_font", ST_BOOL,', 1),
    ('    if (!is) {                                  /* v103d: the idle screen has the flowers too */\n        if (!ui_fl_scene(ww, wh, 0.0, 0))\n            ui_blobs();\n    } else\n        ui_picture_draw(is);',
     '    if (ui_tg_live()) {                         /* v109: the tab grid takes the place of the picture and its bars */\n        if (!ui_fl_scene(ww, wh, 0.0, 0))\n            ui_blobs();\n        ui_tg_draw(ww, wh);\n    } else if (!is) {                           /* v103d: the idle screen has the flowers too */\n        if (!ui_fl_scene(ww, wh, 0.0, 0))\n            ui_blobs();\n    } else\n        ui_picture_draw(is);', 1),
    ('    if (is && ui_pip_music_now(is) && !ui_tv_on(is) && !ui_pip_ms_ok(is))     /* v100i: unless',
     '    if (ui_tg_on)\n        ;\n    else if (is && ui_pip_music_now(is) && !ui_tv_on(is) && !ui_pip_ms_ok(is))     /* v100i: unless', 1),
    ('    if (is)\n        ui_draw(is);\n    ui_titlebar_draw(is);                       /* on the idle screen too */',
     '    if (is && !ui_tg_on)\n        ui_draw(is);\n    ui_titlebar_draw(is);                       /* on the idle screen too */', 1),
    ('if (ui_menu_open || ui_prefs_open || ui_pk_open || ui_apl_busy() || ui_rc_on) {',
     'if (ui_menu_open || ui_prefs_open || ui_pk_open || ui_apl_busy() || ui_rc_on || ui_tg_on) {', 1),
    ('        if (ui_rc_on)                           /* v108a */\n            is->force_refresh = 1;\n',
     '        if (ui_rc_on || ui_tg_on)               /* v108a, v109: the other tabs move even when this one is paused */\n            is->force_refresh = 1;\n', 1),
    ('!ui_menu_open && !ui_rc_on && !ui_prefs_open',
     '!ui_menu_open && !ui_rc_on && !ui_tg_on && !ui_prefs_open', 1),
    ('        if (event.type == SDL_KEYDOWN && ui_tab_key(&event))            /* v87: Ctrl+T, Ctrl+W, Ctrl+Tab */',
     '        if (ui_tg_event(cur_stream, &event))    /* v109: Ctrl+G, the tab grid */\n            continue;\n        if (event.type == SDL_KEYDOWN && ui_tab_key(&event))            /* v87: Ctrl+T, Ctrl+W, Ctrl+Tab */', 1),
    ('            if (ev.type == SDL_KEYDOWN && ui_tab_key(&ev))      /* v87: Ctrl+T, Ctrl+W, Ctrl+Tab */',
     '            if (ev.type != SDL_QUIT && ui_tg_event(NULL, &ev))  /* v109 */\n                continue;\n            if (ev.type == SDL_KEYDOWN && ui_tab_key(&ev))      /* v87: Ctrl+T, Ctrl+W, Ctrl+Tab */', 1),
    ('return cfg_tabs ? 4 : 5;                     /* v103: with the Theme button; v108b: and ReCap */',
     'return cfg_tabs ? 4 + (ui_ntabs > 1) : 5;    /* v103: with the Theme button; v108b: and ReCap; v109: and the grid */', 1),
    ('    {                                           /* v103: 5 = Theme, left of the gear; v108b: 6 = ReCap, left of Theme */\n        int tx = w - UI_TB_PAD - (ui_tb_nbtn() - 1) * UI_TB_BTN;\n\n        if (x >= tx - UI_TB_BTN && x < tx)\n            return 6;\n',
     '    {                                           /* v103: 5 = Theme, left of the gear; v108b: 6 = ReCap; v109: 7 = grid, between them */\n        int grid = cfg_tabs && ui_ntabs > 1;\n        int tx = w - UI_TB_PAD - (ui_tb_nbtn() - 1 - grid) * UI_TB_BTN;\n\n        if (grid && x >= tx - UI_TB_BTN && x < tx)\n            return 7;\n        if (x >= tx - (1 + grid) * UI_TB_BTN && x < tx - grid * UI_TB_BTN)\n            return 6;\n', 1),
    ('        int tbx = ui_tb_hover == 1 ? cx1 : ui_tb_hover == 2 ? cx2 : ui_tb_hover == 6 ?',
     '        int tbx = ui_tb_hover == 7 ? cx2 - 3 * UI_TB_BTN : ui_tb_hover == 1 ? cx1 : ui_tb_hover == 2 ? cx2 : ui_tb_hover == 6 ?', 1),
    ('ui_tb_hover == 5 ? cx2 - (ui_tb_nbtn() - 2) * UI_TB_BTN :',
     'ui_tb_hover == 5 ? cx2 - (cfg_tabs ? 2 : ui_tb_nbtn() - 2) * UI_TB_BTN :', 1),
    ('        if (ui_tb_hover >= 1 && ui_tb_hover <= 6)\n            ui_tip(&tr, ui_tb_hover == 1 ?',
     '        if (ui_tb_hover >= 1 && ui_tb_hover <= 7)\n            ui_tip(&tr, ui_tb_hover == 7 ? "Tab grid (Ctrl+G)" : ui_tb_hover == 1 ?', 1),
    ('    ui_icon(UI_IC_THEME, cx2 - (ui_tb_nbtn() - 2) * UI_TB_BTN - 8',
     '    if (cfg_tabs && ui_ntabs > 1)               /* v109: the tab grid, lit while it is open */\n        ui_icon(UI_IC_GRID, cx2 - 3 * UI_TB_BTN - 8 + ui_bnudge(UI_BN_TB + 7, ui_tb_hover == 7), cy, 16, 245, 245, 245,\n                (ui_tb_hover == 7 || ui_tg_on) ? 255 : 200);\n    ui_icon(UI_IC_THEME, cx2 - (cfg_tabs ? 2 : ui_tb_nbtn() - 2) * UI_TB_BTN - 8', 1),
    ('    } else if (hover == 5) {\n        ui_panel_toggle(1);                     /* v103: Theme */',
     '    } else if (hover == 7) {\n        ui_tg_toggle();                         /* v109 */\n        if (is)\n            is->force_refresh = 1;\n    } else if (hover == 5) {\n        ui_panel_toggle(1);                     /* v103: Theme */', 1),
    ('static void ui_titlebar_draw(VideoState *is)\n{',
     r'''/* ----- v109: tab grid layout. A C port of tile_layout.py (grid_algorithm.md): if one changes, change the other.
   Our own code; the binary split tree idea is inspired by Hyprland's Dwindle layout, no Hyprland code is used. ----- */
#define UI_TG_MAX       16              /* tiles, the + tile included */
#define UI_TG_GAP       8.0
#define UI_TG_MIN_LONG  240.0           /* smallest tile: long side and short side, either way up */
#define UI_TG_MIN_SHORT 135.0
#define UI_TG_FULL      0.90
#define UI_TG_PAGE_MIN  4
#define UI_TG_STEP      40.0            /* ratio buckets per unit of log(ratio) */
#define UI_TG_FLEX_ROW  1.6
#define UI_TG_BUCKETS   512

typedef struct { double x, y, w, h; } UiTgRect;
typedef struct { double r, ms; short k, ia, ib; char side; } UiTgNode;      /* ms = the smallest tile's share */
typedef struct { UiTgNode *v; int n, cap; } UiTgCell;
typedef struct {
    UiTgCell c[UI_TG_MAX][UI_TG_MAX + 1];
    short at[UI_TG_BUCKETS];
} UiTgTrees;

static void ui_tg_keep(UiTgTrees *t, UiTgCell *c, const UiTgNode *nd)
{
    int b = av_clip((int)nearbyint(log(nd->r) * UI_TG_STEP) + UI_TG_BUCKETS / 2, 0, UI_TG_BUCKETS - 1);
    int at = t->at[b];

    if (at >= 0) {
        if (nd->ms > c->v[at].ms)
            c->v[at] = *nd;
        return;
    }
    if (c->n == c->cap) {
        UiTgNode *more = av_realloc_array(c->v, c->cap * 2 + 8, sizeof(*c->v));

        if (!more)
            return;
        c->v = more;
        c->cap = c->cap * 2 + 8;
    }
    t->at[b] = c->n;
    c->v[c->n++] = *nd;
}

/* all useful trees for tabs i..j-1 (the smaller runs are built already). ratio 0 = a flexible tile */
static void ui_tg_build(UiTgTrees *t, const double *ratio, int i, int j)
{
    static const double flex[] = { 0.7, 1.0, 1.33, 1.6, 1.78, 2.2 };
    UiTgCell *c = &t->c[i][j];
    int k, a, b, s;

    memset(t->at, 0xff, sizeof(t->at));
    if (j - i == 1) {
        for (s = 0; s < (ratio[i] > 0 ? 1 : (int)FF_ARRAY_ELEMS(flex)); s++) {
            UiTgNode nd = { ratio[i] > 0 ? ratio[i] : flex[s], 1.0, 0, 0, 0, 0 };

            ui_tg_keep(t, c, &nd);
        }
        return;
    }
    for (k = i + 1; k < j; k++) {
        const UiTgCell *A = &t->c[i][k], *B = &t->c[k][j];

        for (a = 0; a < A->n; a++)
            for (b = 0; b < B->n; b++) {
                double ra = A->v[a].r, rb = B->v[b].r;

                for (s = 1; s >= 0; s--) {              /* 1 = side by side, 0 = stacked */
                    double fa = (s ? ra : rb) / (ra + rb);
                    UiTgNode nd = { s ? ra + rb : 1 / (1 / ra + 1 / rb), FFMIN(A->v[a].ms * fa, B->v[b].ms * (1 - fa)),
                                    k, a, b, s };

                    ui_tg_keep(t, c, &nd);
                }
            }
    }
}

static void ui_tg_place(const UiTgTrees *t, int i, int j, int at, double x, double y, double w, double h, UiTgRect *out)
{
    const UiTgNode *nd;
    double ra;

    if (j - i == 1) {
        out[i] = (UiTgRect){ x, y, w, h };
        return;
    }
    nd = &t->c[i][j].v[at];
    ra = t->c[i][nd->k].v[nd->ia].r;
    if (nd->side) {
        double wa = h * ra;

        ui_tg_place(t, i, nd->k, nd->ia, x, y, wa, h, out);
        ui_tg_place(t, nd->k, j, nd->ib, x + wa, y, w - wa, h, out);
    } else {
        double ha = w / ra;

        ui_tg_place(t, i, nd->k, nd->ia, x, y, w, ha, out);
        ui_tg_place(t, nd->k, j, nd->ib, x, y + ha, w, h - ha, out);
    }
}

/* the first n tabs on one screen; returns 1 if every tile is big enough */
static int ui_tg_one_screen(const UiTgTrees *t, int n, double W, double H, UiTgRect *out, double *fill_out)
{
    const UiTgCell *c = &t->c[0][n];
    double best = -1, r, w, h;
    int i, at = 0, ok = 1;

    if (!c->n) {
        *fill_out = 0;
        return 0;
    }
    for (i = 0; i < c->n; i++) {
        double fill = FFMIN(c->v[i].r / (W / H), (W / H) / c->v[i].r);
        double score = fill * sqrt(FFMIN(1.0, c->v[i].ms * n / 0.5));       /* mark down tiny tiles */

        if (score > best)
            best = score, at = i;
    }
    r = c->v[at].r;
    w = r > W / H ? W : H * r;
    h = r > W / H ? W / r : H;
    ui_tg_place(t, 0, n, at, (W - w) / 2, (H - h) / 2, w, h, out);
    for (i = 0; i < n; i++) {
        out[i].x += UI_TG_GAP / 2;
        out[i].y += UI_TG_GAP / 2;
        out[i].w -= UI_TG_GAP;
        out[i].h -= UI_TG_GAP;
        ok &= FFMAX(out[i].w, out[i].h) >= UI_TG_MIN_LONG - .5 && FFMIN(out[i].w, out[i].h) >= UI_TG_MIN_SHORT - .5;
    }
    *fill_out = w * h / (W * H);
    return ok;
}

static double ui_tg_need(double r)
{
    return FFMAX(UI_TG_MIN_SHORT / FFMIN(1.0, r), UI_TG_MIN_LONG / FFMAX(1.0, r));
}

static double ui_tg_row_h(const double *ratio, int from, int to, double W)      /* tiles from..to-1 */
{
    double sum = 0;
    int i;

    for (i = from; i < to; i++)
        sum += ratio[i];
    return (W - UI_TG_GAP * (to - from - 1)) / sum;
}

static void ui_tg_put_row(const double *ratio, int from, int to, double h, double *y, UiTgRect *out)
{
    double x = 0;
    int i;

    for (i = from; i < to; i++) {
        out[i] = (UiTgRect){ x, *y, h * ratio[i], h };
        x += h * ratio[i] + UI_TG_GAP;
    }
    *y += h + UI_TG_GAP;
}

/* justified rows below y: a full row spans W, every tile keeps its ratio */
static void ui_tg_rows(const double *ratio, int n, double W, double target, double y, UiTgRect *out)
{
    int from = 0, i, j;                             /* the open row is from..i-1 */

    for (i = 0; i < n; i++) {
        double floor_h = 0, with = ui_tg_row_h(ratio, from, i + 1, W);

        for (j = from; j <= i; j++)
            floor_h = FFMAX(floor_h, ui_tg_need(ratio[j]));
        if (with > target && with >= floor_h)       /* still room */
            continue;
        if (i > from && (with < floor_h || ui_tg_row_h(ratio, from, i, W) - target < target - with)) {
            ui_tg_put_row(ratio, from, i, ui_tg_row_h(ratio, from, i, W), &y, out);     /* closer without it */
            from = i;
            if (ui_tg_row_h(ratio, i, i + 1, W) <= target) {
                ui_tg_put_row(ratio, i, i + 1, ui_tg_row_h(ratio, i, i + 1, W), &y, out);
                from = i + 1;
            }
        } else {
            ui_tg_put_row(ratio, from, i + 1, with, &y, out);
            from = i + 1;
        }
    }
    if (from < n) {                                 /* the last row is filled only if it nearly fits */
        double floor_h = 0, h = ui_tg_row_h(ratio, from, n, W);

        for (j = from; j < n; j++)
            floor_h = FFMAX(floor_h, ui_tg_need(ratio[j]));
        ui_tg_put_row(ratio, from, n, h <= target * 1.1 ? h : FFMIN(h, FFMAX(target, floor_h)), &y, out);
    }
}

static int ui_tg_dblcmp(const void *a, const void *b)
{
    double x = *(const double *)a, y = *(const double *)b;

    return (x > y) - (x < y);
}

/* tabs: the video's ratio, or 0 for a flexible tile. dir: 0 = auto, 1 = down, 2 = right.
   Returns 0 if all fit one screen, else the direction used. first = how many are on the first screen. */
static int ui_tg_layout(const double *ratio, int n, double W, double H, int dir, UiTgRect *out, int *first)
{
    UiTgTrees *t;
    UiTgRect tmp[UI_TG_MAX], down[UI_TG_MAX], across[UI_TG_MAX];
    double rest[UI_TG_MAX], turned[UI_TG_MAX], med[UI_TG_MAX], fill, area_d = 0, area_a = 0, end_d = 0, end_a = 0;
    int i, j, k, m, page = n, used;

    *first = 0;
    if (n < 1 || W < 1 || H < 1 || !(t = av_mallocz(sizeof(*t))))
        return 0;
    for (k = 1; k <= n; k++) {
        for (i = k - 1; i >= 0; i--)
            ui_tg_build(t, ratio, i, k);
        if (!ui_tg_one_screen(t, k, W, H, tmp, &fill)) {
            page = FFMAX(1, k - 1);
            break;
        }
        if (fill >= UI_TG_FULL && k >= UI_TG_PAGE_MIN) {
            page = k;
            break;
        }
    }
    ui_tg_one_screen(t, page, W, H, out, &fill);
    for (i = 0; i < UI_TG_MAX; i++)
        for (j = 0; j <= UI_TG_MAX; j++)
            av_free(t->c[i][j].v);
    av_free(t);
    *first = page;
    if (page == n)
        return 0;

    m = n - page;
    for (i = 0; i < m; i++) {
        rest[i] = ratio[page + i] > 0 ? ratio[page + i] : UI_TG_FLEX_ROW;
        turned[i] = 1 / rest[i];
    }
    for (i = 0; i < page; i++)
        med[i] = out[i].h;
    qsort(med, page, sizeof(*med), ui_tg_dblcmp);
    ui_tg_rows(rest, m, W, FFMAX(UI_TG_MIN_SHORT, med[page / 2]), H, down);
    for (i = 0; i < page; i++)
        med[i] = out[i].w;
    qsort(med, page, sizeof(*med), ui_tg_dblcmp);
    /* columns are rows with x and y swapped and every ratio turned over */
    ui_tg_rows(turned, m, H, FFMAX(UI_TG_MIN_SHORT, med[page / 2]), W, across);
    for (i = 0; i < m; i++) {
        across[i] = (UiTgRect){ across[i].y, across[i].x, across[i].h, across[i].w };
        area_d += down[i].w * down[i].h;
        area_a += across[i].w * across[i].h;
        end_d = FFMAX(end_d, down[i].y + down[i].h);
        end_a = FFMAX(end_a, across[i].x + across[i].w);
    }
    used = dir;
    if (!used)
        used = area_d / (W * (end_d - H)) >= area_a / (H * (end_a - W)) - 0.01 ? 1 : 2;
    for (i = 0; i < m; i++)
        out[page + i] = used == 1 ? down[i] : across[i];
    return used;
}

/* ----- v109: the tab grid view: every open tab at once (Ctrl+G, or the button left of Theme) ----- */
#define UI_TG_TOP     54                /* the tab strip and the row with the scroll direction */
#define UI_TG_EDGE    6
#define UI_TG_LABEL   20                /* the title under a tile */
#define UI_TG_EASE    250000.0          /* micro-seconds */
#define UI_TG_WHEEL   60.0              /* pixels a wheel notch scrolls */
#define UI_TG_BTN     13                /* half of the close and speaker buttons */
#define UI_TG_PX      13

static struct {
    SDL_Texture *tex;
    const void *is, *vp;
    double pts;
    int serial, w, h, flip;
    AVRational sar;
    double ratio, odd_ratio;            /* the shape the layout uses; a new one has to hold for 2 s */
    int64_t odd_since;
} ui_tg_pic[UI_TAB_MAX];
static struct { UiTgRect from, to, now; int64_t t0; int live; } ui_tg_an[UI_TG_MAX + 1];     /* by slot; the last is + */
static struct { int slot; SDL_Rect tile, pic, x, spk; } ui_tg_hit[UI_TG_MAX];                   /* slot -1 = + */
static int ui_tg_nhit, ui_tg_used, ui_tg_keep_dir, ui_tg_known;
static double ui_tg_scroll, ui_tg_shown, ui_tg_max;
static SDL_Rect ui_tg_dir_r;
static struct { int n, w, h, dir; double ratio[UI_TG_MAX]; UiTgRect out[UI_TG_MAX]; int used, first; } ui_tg_last;

static void ui_tg_close(void)
{
    int i;

    for (i = 0; i < UI_TAB_MAX; i++) {
        if (ui_tg_pic[i].tex)
            SDL_DestroyTexture(ui_tg_pic[i].tex);
        memset(&ui_tg_pic[i], 0, sizeof(ui_tg_pic[i]));
    }
    ui_tg_on = 0;
    ui_tg_nhit = 0;
}

static void ui_tg_toggle(void)
{
    if (ui_tg_on) {
        ui_tg_close();
        return;
    }
    if (!cfg_tabs || ui_ntabs < 2 || ui_pk_open)
        return;
    if (ui_prefs_open)
        ui_panel_toggle(ui_theme_mode);
    ui_menu_open = ui_q_open = ui_info_open = ui_ctx_open = 0;
    ui_rc_on = 0;
    memset(ui_tg_an, 0, sizeof(ui_tg_an));
    memset(&ui_tg_last, 0, sizeof(ui_tg_last));
    ui_tg_scroll = ui_tg_shown = 0;
    ui_tg_keep_dir = ui_tg_known = 0;
    SDL_ShowCursor(1);
    cursor_hidden = 0;
    ui_tg_on = 1;
}

/* is the grid to be drawn now? Something that takes the whole window puts it away. */
static int ui_tg_live(void)
{
    if (ui_tg_on && (!cfg_tabs || ui_ntabs < 2 || ui_pk_open || ui_prefs_open || ui_rc_on))
        ui_tg_close();
    return ui_tg_on;
}

/* take the picture this tab showed last into its tile's texture */
static void ui_tg_grab(int slot)
{
    Tab *t = &ui_tabs[slot];
    VideoState *is = t->is;
    Frame *vp;

    if (ui_tg_pic[slot].is != (const void *)is) {
        if (ui_tg_pic[slot].tex)
            SDL_DestroyTexture(ui_tg_pic[slot].tex);
        memset(&ui_tg_pic[slot], 0, sizeof(ui_tg_pic[slot]));
        ui_tg_pic[slot].is = is;
    }
    if (!ui_pip_isvid(t) || !is->pictq.rindex_shown)
        return;
    vp = frame_queue_peek_last(&is->pictq);
    if (!vp || !vp->frame || vp->width <= 0 || vp->height <= 0)
        return;
    if (ui_tg_pic[slot].tex && ui_tg_pic[slot].vp == (const void *)vp && ui_tg_pic[slot].pts == vp->pts &&
        ui_tg_pic[slot].serial == vp->serial)
        return;
    if (upload_texture(&ui_tg_pic[slot].tex, vp->frame) < 0)
        return;
    ui_tg_pic[slot].vp = vp;
    ui_tg_pic[slot].pts = vp->pts;
    ui_tg_pic[slot].serial = vp->serial;
    ui_tg_pic[slot].w = vp->width;
    ui_tg_pic[slot].h = vp->height;
    ui_tg_pic[slot].sar = vp->sar;
    ui_tg_pic[slot].flip = vp->frame->linesize[0] < 0;
}

/* the shape a tab's tile asks for: a video's own, 0 = flexible (a song, the idle screen) */
static double ui_tg_ratio(int slot, int64_t now)
{
    double r = 0, have = ui_tg_pic[slot].ratio;

    if (!ui_pip_isvid(&ui_tabs[slot]))
        return ui_tg_pic[slot].ratio = 0;
    if (ui_tg_pic[slot].w > 0 && ui_tg_pic[slot].h > 0) {
        r = (double)ui_tg_pic[slot].w / ui_tg_pic[slot].h;
        if (ui_tg_pic[slot].sar.num > 0 && ui_tg_pic[slot].sar.den > 0)
            r *= av_q2d(ui_tg_pic[slot].sar);
    } else
        r = ui_pip_aspect(&ui_tabs[slot]);          /* no picture yet */
    r = av_clipd(r, 0.25, 4.0);
    if (have <= 0)
        return ui_tg_pic[slot].ratio = r;
    if (fabs(r / have - 1) <= 0.10)
        ui_tg_pic[slot].odd_since = 0;
    else if (!ui_tg_pic[slot].odd_since || fabs(r / ui_tg_pic[slot].odd_ratio - 1) > 0.10) {
        ui_tg_pic[slot].odd_since = now;
        ui_tg_pic[slot].odd_ratio = r;
    } else if (now - ui_tg_pic[slot].odd_since > 2000000) {
        ui_tg_pic[slot].ratio = r;
        ui_tg_pic[slot].odd_since = 0;
    }
    return ui_tg_pic[slot].ratio;
}

static UiTgRect ui_tg_anim(int key, UiTgRect to, int64_t now)
{
    double e;

    if (!ui_tg_an[key].live) {                      /* a new tile grows from the middle of its place; on opening, none do */
        ui_tg_an[key].from = ui_tg_known ? (UiTgRect){ to.x + to.w / 2, to.y + to.h / 2, 0, 0 } : to;
        ui_tg_an[key].to = to;
        ui_tg_an[key].now = ui_tg_an[key].from;
        ui_tg_an[key].t0 = now;
        ui_tg_an[key].live = 1;
    } else if (memcmp(&ui_tg_an[key].to, &to, sizeof(to))) {
        ui_tg_an[key].from = ui_tg_an[key].now;
        ui_tg_an[key].to = to;
        ui_tg_an[key].t0 = now;
    }
    e = av_clipd((now - ui_tg_an[key].t0) / UI_TG_EASE, 0, 1);
    e = 1 - (1 - e) * (1 - e) * (1 - e);
    ui_tg_an[key].now.x = ui_tg_an[key].from.x + (to.x - ui_tg_an[key].from.x) * e;
    ui_tg_an[key].now.y = ui_tg_an[key].from.y + (to.y - ui_tg_an[key].from.y) * e;
    ui_tg_an[key].now.w = ui_tg_an[key].from.w + (to.w - ui_tg_an[key].from.w) * e;
    ui_tg_an[key].now.h = ui_tg_an[key].from.h + (to.h - ui_tg_an[key].from.h) * e;
    return ui_tg_an[key].now;
}

static void ui_tg_text(int cx, int cy, const char *s, int max_w, int r, int g, int b, int a)
{
    char t[320];

    av_strlcpy(t, s, sizeof(t));
    ui_fit_text(t, UI_TG_PX, max_w);
    ui_label(cx - ui_text_width(t, UI_TG_PX) / 2, cy, t, UI_TG_PX, r, g, b, a);
}

/* a card with a plus or a note, and a line under it */
static void ui_tg_card(const SDL_Rect *r, int icon, const char *line)
{
    int cx = r->x + r->w / 2, cy = r->y + r->h / 2;

    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 22);
    ui_tab_card(r);
    if (icon < 0) {
        SDL_SetRenderDrawColor(renderer, 245, 245, 245, 220);
        ui_tb_line(cx - 11, cy - 10, cx + 11, cy - 10, 2.0);
        ui_tb_line(cx, cy - 21, cx, cy + 1, 2.0);
    } else
        ui_icon(icon, cx - 14, cy - 10, 28, 245, 245, 245, 220);
    ui_tg_text(cx, cy + 20, line, r->w - 16, 245, 245, 245, 200);
}

static void ui_tg_tile(int slot, const SDL_Rect *tile, SDL_Point m)
{
    static double nud[UI_TG_MAX][2];
    static int64_t last[UI_TG_MAX];
    Tab *t = slot >= 0 ? &ui_tabs[slot] : NULL;
    VideoState *is = t ? t->is : NULL;
    SDL_Rect pic = { tile->x, tile->y, tile->w, FFMAX(tile->h - UI_TG_LABEL, 1) }, x = { 0, 0, 0, 0 }, spk = { 0, 0, 0, 0 };
    int hot = SDL_PointInRect(&m, tile), cx = pic.x + pic.w / 2, i = ui_tg_nhit;
    char name[320];

    if (tile->w < 8 || tile->h < UI_TG_LABEL + 8)
        return;
    if (slot < 0) {
        ui_tg_card(&pic, -1, "New tab");
    } else if (!is) {
        ui_tg_card(&pic, -1, "Open media");
    } else if (t->pip_win) {
        ui_tg_card(&pic, UI_IC_VIDEO, "Playing in picture in picture");
    } else if (ui_pip_isvid(t) && ui_tg_pic[slot].tex) {
        SDL_Rect dst;
        Frame *vp = is->pictq.rindex_shown ? frame_queue_peek_last(&is->pictq) : NULL;

        calculate_display_rect(&dst, pic.x, pic.y, pic.w, pic.h, ui_tg_pic[slot].w, ui_tg_pic[slot].h, ui_tg_pic[slot].sar);
        if (vp && vp->frame)
            set_sdl_yuv_conversion_mode(vp->frame);
        SDL_RenderCopyEx(renderer, ui_tg_pic[slot].tex, NULL, &dst, 0, NULL, ui_tg_pic[slot].flip ? SDL_FLIP_VERTICAL : 0);
        set_sdl_yuv_conversion_mode(NULL);
        pic = dst;
    } else {                                        /* a song: its cover (the music screen itself is v109b) */
        int cw = 0, ch = 0;
        SDL_Texture *cov = ui_cov_get(is->filename, &cw, &ch);

        if (cov && cw > 0 && ch > 0) {
            SDL_Rect dst, src = { 0, 0, cw, ch };

            calculate_display_rect(&dst, pic.x, pic.y, pic.w, pic.h, cw, ch, (AVRational){ 1, 1 });
            SDL_RenderCopy(renderer, cov, &src, &dst);
            pic = dst;
        } else
            ui_tg_card(&pic, UI_IC_MUSIC, "");
    }

    if (slot >= 0) {
        int current = t == cur_tab;

        ui_tab_name(slot, name, sizeof(name));
        ui_tg_text(cx, tile->y + tile->h - UI_TG_LABEL / 2, name, tile->w - 8,
                   current ? av_clip(cfg_bar_r + 60, 0, 255) : 245, current ? av_clip(cfg_bar_g + 60, 0, 255) : 245,
                   current ? av_clip(cfg_bar_b + 60, 0, 255) : 245, hot || current ? 255 : 190);
    }
    if (slot >= 0 && hot && pic.w > 3 * UI_TG_BTN * 2) {
        int64_t now = av_gettime_relative();
        double dt = FFMIN((now - last[i]) / 1000000.0, 0.05);
        int bx = pic.x + pic.w - UI_TG_BTN - 6, sx = pic.x + UI_TG_BTN + 6, by = pic.y + UI_TG_BTN + 6, over, nx;

        last[i] = now;
        x = (SDL_Rect){ bx - UI_TG_BTN, by - UI_TG_BTN, 2 * UI_TG_BTN, 2 * UI_TG_BTN };
        over = SDL_PointInRect(&m, &x);
        nx = bx + ui_nudge(&nud[i][0], over, dt);
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        ui_fan(bx, by, UI_TG_BTN, 0, 6.28318531, 28, 0, 0, 0, 150);
        SDL_SetRenderDrawColor(renderer, 245, 245, 245, over ? 255 : 200);
        ui_tb_line(nx - 5, by - 5, nx + 5, by + 5, 1.8);
        ui_tb_line(nx - 5, by + 5, nx + 5, by - 5, 1.8);
        if (ui_tab_mute_show(t)) {
            spk = (SDL_Rect){ sx - UI_TG_BTN, by - UI_TG_BTN, 2 * UI_TG_BTN, 2 * UI_TG_BTN };
            over = SDL_PointInRect(&m, &spk);
            nx = sx + ui_nudge(&nud[i][1], over, dt);
            ui_fan(sx, by, UI_TG_BTN, 0, 6.28318531, 28, 0, 0, 0, 150);
            ui_vol_anim(nx, by, 0.75, is->muted ? 0 : is->audio_volume / 128.0, over ? 255 : 200);
        }
    }
    ui_tg_hit[i].slot = slot;
    ui_tg_hit[i].tile = *tile;
    ui_tg_hit[i].pic = pic;
    ui_tg_hit[i].x = x;
    ui_tg_hit[i].spk = spk;
    ui_tg_nhit++;
}

static void ui_tg_draw(int ww, int wh)
{
    static const char *const dname[3] = { "Auto", "Vertical", "Horizontal" };
    static int64_t prev = 0;
    SDL_Rect area = { UI_TG_EDGE, UI_TG_TOP, ww - 2 * UI_TG_EDGE, wh - UI_TG_TOP - UI_TG_EDGE };
    int64_t now = av_gettime_relative();
    int i, n = ui_ntabs, plus = ui_ntabs < UI_TG_MAX, dir = cfg_grid_scroll ? cfg_grid_scroll : ui_tg_keep_dir;
    double ratio[UI_TG_MAX], dt = FFMIN((now - prev) / 1000000.0, 0.1), end = 0;
    int slot[UI_TG_MAX], grown;
    SDL_Point m;
    char t[64];

    prev = now;
    ui_tg_nhit = 0;
    if (area.w < 40 || area.h < 40)
        return;
    for (i = 0; i < n; i++) {
        slot[i] = ui_tab_order[i];
        ui_tg_grab(slot[i]);
        ratio[i] = ui_tg_ratio(slot[i], now);
    }
    if (plus) {
        slot[n] = -1;
        ratio[n++] = 0;
    }
    grown = ui_tg_known && n > ui_tg_last.n;
    if (n != ui_tg_last.n || area.w != ui_tg_last.w || area.h != ui_tg_last.h || dir != ui_tg_last.dir ||
        memcmp(ratio, ui_tg_last.ratio, n * sizeof(*ratio))) {
        ui_tg_last.n = n;
        ui_tg_last.w = area.w;
        ui_tg_last.h = area.h;
        ui_tg_last.dir = dir;
        memcpy(ui_tg_last.ratio, ratio, n * sizeof(*ratio));
        ui_tg_last.used = ui_tg_layout(ratio, n, area.w, area.h, dir, ui_tg_last.out, &ui_tg_last.first);
    }
    ui_tg_used = ui_tg_last.used;
    ui_tg_keep_dir = ui_tg_used;                    /* Auto keeps it until all fit one screen again */

    for (i = 0; i < n; i++)
        end = FFMAX(end, ui_tg_used == 2 ? ui_tg_last.out[i].x + ui_tg_last.out[i].w : ui_tg_last.out[i].y + ui_tg_last.out[i].h);
    ui_tg_max = ui_tg_used ? FFMAX(end - (ui_tg_used == 2 ? area.w : area.h), 0) : 0;
    if (grown && ui_tg_used) {                      /* a new tab is scrolled into view */
        int at = ui_tab_cur_pos();

        if (at >= 0 && at < ui_ntabs)
            ui_tg_scroll = ui_tg_used == 2 ? ui_tg_last.out[at].x + ui_tg_last.out[at].w - area.w
                                           : ui_tg_last.out[at].y + ui_tg_last.out[at].h - area.h;
    }
    ui_tg_scroll = av_clipd(ui_tg_scroll, 0, ui_tg_max);
    ui_tg_shown += (ui_tg_scroll - ui_tg_shown) * (1 - exp(-dt * 16));

    SDL_GetMouseState(&m.x, &m.y);
    snprintf(t, sizeof(t), "Scroll: %s", dname[av_clip(cfg_grid_scroll, 0, 2)]);
    ui_tg_dir_r = (SDL_Rect){ ww - UI_TG_EDGE - 10 - ui_text_width(t, UI_TG_PX), UI_TG_TOP - 22, ui_text_width(t, UI_TG_PX) + 10, 20 };
    ui_label(ui_tg_dir_r.x + 4, UI_TG_TOP - 12, t, UI_TG_PX, 245, 245, 245, SDL_PointInRect(&m, &ui_tg_dir_r) ? 255 : 150);
    if (!SDL_PointInRect(&m, &area))
        m.x = m.y = -10000;

    SDL_RenderSetClipRect(renderer, &area);
    for (i = 0; i < n; i++) {
        int key = slot[i] < 0 ? UI_TG_MAX : slot[i];
        UiTgRect q = ui_tg_anim(key, ui_tg_last.out[i], now);
        SDL_Rect tile = { area.x + (int)lround(q.x - (ui_tg_used == 2 ? ui_tg_shown : 0)),
                          area.y + (int)lround(q.y - (ui_tg_used == 1 ? ui_tg_shown : 0)),
                          (int)lround(q.w), (int)lround(q.h) };

        if (SDL_HasIntersection(&tile, &area))      /* tiles scrolled away keep playing, they are just not drawn */
            ui_tg_tile(slot[i], &tile, m);
    }
    SDL_RenderSetClipRect(renderer, NULL);
    for (i = 0; i < UI_TG_MAX + 1; i++) {           /* a slot that is free again starts afresh */
        int k, found = 0;

        for (k = 0; k < n; k++)
            found |= (slot[k] < 0 ? UI_TG_MAX : slot[k]) == i;
        if (!found)
            ui_tg_an[i].live = 0;
    }
    ui_tg_known = 1;
}

/* 1 = the grid took the event */
static int ui_tg_event(VideoState *is, SDL_Event *e)
{
    int i, mouse = e->type == SDL_MOUSEBUTTONDOWN || e->type == SDL_MOUSEBUTTONUP || e->type == SDL_MOUSEMOTION;

    if (e->type == SDL_KEYDOWN && e->key.keysym.sym == SDLK_g && (e->key.keysym.mod & KMOD_CTRL) && ui_txm < 0 &&
        !ui_pk_open && !ui_prefs_open) {
        ui_tg_toggle();
    } else if (!ui_tg_live() || ui_tcm_pos >= 0) {
        return 0;
    } else if (e->type == SDL_KEYDOWN) {
        SDL_Keycode k = e->key.keysym.sym;
        int ctrl = e->key.keysym.mod & KMOD_CTRL;

        if (k == SDLK_ESCAPE)
            ui_tg_close();
        else if (k == SDLK_q || (ctrl && (k == SDLK_t || k == SDLK_w || k == SDLK_TAB || k == SDLK_r)))
            return 0;
    } else if (e->type == SDL_MOUSEWHEEL) {
        int d = ui_tg_used == 2 && e->wheel.x ? e->wheel.x : -e->wheel.y;

        ui_tg_scroll = av_clipd(ui_tg_scroll + d * UI_TG_WHEEL, 0, ui_tg_max);
    } else if (mouse) {
        int y = e->type == SDL_MOUSEMOTION ? e->motion.y : e->button.y;
        SDL_Point p = { e->type == SDL_MOUSEMOTION ? e->motion.x : e->button.x, y };

        if (ui_window_mouse(is, e))                 /* the window's edges still resize it */
            return 1;
        if (y < UI_TB_H)
            return 0;                               /* the title bar and the tabs keep working */
        if (e->type != SDL_MOUSEBUTTONDOWN || e->button.button != SDL_BUTTON_LEFT) {
            if (is)
                is->force_refresh = 1;
            return 1;
        }
        if (SDL_PointInRect(&p, &ui_tg_dir_r)) {
            cfg_grid_scroll = (cfg_grid_scroll + 1) % 3;
            ui_tg_keep_dir = 0;
            ui_tg_scroll = ui_tg_shown = 0;
            settings_save();
        } else if (p.y >= UI_TG_TOP) {
            for (i = 0; i < ui_tg_nhit; i++) {
                int slot = ui_tg_hit[i].slot;

                if (!SDL_PointInRect(&p, &ui_tg_hit[i].tile))
                    continue;
                if (slot < 0) {
                    ui_tg_close();
                    ui_tab_new();
                } else if (SDL_PointInRect(&p, &ui_tg_hit[i].x)) {
                    int pos = ui_tab_pos(slot);

                    if (pos >= 0)
                        ui_tab_close(pos);
                } else if (SDL_PointInRect(&p, &ui_tg_hit[i].spk) && ui_tabs[slot].is) {
                    ui_tabs[slot].is->muted = !ui_tabs[slot].is->muted;
                } else {
                    ui_tg_close();
                    ui_tab_request(slot);
                }
                ui_tg_nhit = 0;                     /* the old places are gone until the next draw */
                break;
            }
        }
    } else if (e->type != SDL_KEYUP && e->type != SDL_TEXTINPUT) {
        return 0;                                   /* window, quit and our own events go on */
    }
    if (is)
        is->force_refresh = 1;
    return 1;
}

static void ui_titlebar_draw(VideoState *is)
{''', 1),
    ('    if (!ui_rc_on)                              /* v108b */\n        ui_menu_draw();',
     '    if (!ui_rc_on && !ui_tg_on)                 /* v108b, v109 */\n        ui_menu_draw();', 1),
]

src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
if "v109: the tab grid view" in src:
    sys.exit("v109 is already applied.")
for n, (old, new, count) in enumerate(EDITS, 1):
    found = src.count(old)
    if found != count:
        sys.exit("Edit %d: expected %d match, found %d. Nothing was changed.\n%s" % (n, count, found, old[:200]))
    src = src.replace(old, new)
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("v109 applied: %d edits." % len(EDITS))
