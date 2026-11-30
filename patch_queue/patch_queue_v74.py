#!/usr/bin/env python3
"""patch_queue_v74.py - the small tiles get their own preferences menu and a List view.

  * a preferences icon (gear) next to the search box of the small tiles opens a small glass menu: View > Grid view / List view
  * Grid view = the small tiles as they are now (rows that scroll sideways)
  * List view = the same small tiles, smaller, only the title under each one, tight spacing, packed into the window and
    scrolling up and down; searching keeps the sections (In this queue / In Videos / In Music / Elsewhere), each as its own
    block of small tiles on one page that scrolls up and down
  * the choice is saved in settings.conf (tiles_view = 0 grid, 1 list)

Usage (from ~/build/ffmpeg-6.1.1):   python3 ~/build/patch_queue_v74.py [path/to/ffplay.c]
Default path: fftools/ffplay.c (relative to where it is run), else ~/build/ffmpeg-6.1.1/fftools/ffplay.c
Nothing is written unless every edit matches exactly once. A second run changes nothing.
"""
import os
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
if not os.path.exists(path):
    path = os.path.expanduser("~/build/ffmpeg-6.1.1/fftools/ffplay.c")
if not os.path.exists(path):
    sys.exit("v74: FAILED: cannot find ffplay.c (run this from ~/build/ffmpeg-6.1.1). Nothing was written.")
src = open(path, encoding="utf-8").read()
orig = src
applied = 0


def edit(old, new, what):
    """Replace exactly one occurrence of old, or stop with nothing written."""
    global src, applied
    n = src.count(old)
    if n != 1:
        sys.exit("v74: FAILED at '%s' (anchor found %d times). Nothing was written." % (what, n))
    src = src.replace(old, new)
    applied += 1


if "v74: the List view" in src:
    print("v74: already applied, nothing changed.")
    sys.exit(0)

# ---------------------------------------------------------------- settings
edit("static int     cfg_pk_grid = 0, cfg_pk_sort = 0, cfg_pk_desc = 0, cfg_pk_thumbs = 1;",
     "static int     cfg_tv_list = 0;             /* v74: the small tiles: 0 = Grid view (rows that scroll sideways), 1 = List view (scrolls up and down) */\n"
     "static int     cfg_pk_grid = 0, cfg_pk_sort = 0, cfg_pk_desc = 0, cfg_pk_thumbs = 1;",
     "cfg var")

edit("""        else if (sscanf(line, " picker_thumbs = %d", &n) == 1)
            cfg_pk_thumbs = (n != 0);
""", """        else if (sscanf(line, " picker_thumbs = %d", &n) == 1)
            cfg_pk_thumbs = (n != 0);
        else if (sscanf(line, " tiles_view = %d", &n) == 1)
            cfg_tv_list = (n != 0);                 /* v74 */
""", "settings load")

edit('    fprintf(f, "# How strong the smoked veil under the glass is',
     '    fprintf(f, "# The small tiles (tiled queue view): 0 = Grid view, 1 = List view (smaller tiles, scrolling up and down)\\ntiles_view = %d\\n\\n", cfg_tv_list);\n'
     '    fprintf(f, "# How strong the smoked veil under the glass is',
     "settings save")

# ---------------------------------------------------------------- state
edit("static int ui_tv_sbox_ok = 0;                   /* v65: 1 = the box is on screen (not in the Stripfilm layout) */\n",
     "static int ui_tv_sbox_ok = 0;                   /* v65: 1 = the box is on screen (not in the Stripfilm layout) */\n"
     "static SDL_Rect ui_tv_pbtn;                     /* v74: the preferences icon next to the search box */\n"
     "static int ui_tv_pbtn_ok = 0;                   /* v74: 1 = it is on screen */\n"
     "static int ui_tvp_open = 0, ui_tvp_hover = -1;  /* v74: its menu is showing; the row under the mouse */\n"
     "static int ui_tv_lcols[5];                      /* v74: List view: tiles in a row of each section (0 to 3) and of the queue (4): the arrow keys step by rows with it */\n"
     "static double ui_tv_lbs = 0.0, ui_tv_lbt = 0.0; /* v74: List view, browsing: how far the page is scrolled (px): now, and where it is going */\n"
     "static double ui_tv_lbmax = 0.0, ui_tv_vmax = 0.0;  /* v74: how far the page can scroll, browsing and searching */\n"
     "static int ui_tv_lb_init = 1, ui_tv_lkey = -1;  /* v74: 1 = the page jumps to the tile in focus (the view has just opened); the tile that was last brought into sight */\n",
     "state")

edit("static UiTvHitRect ui_tvh[128];", "#define UI_TVH_MAX 512                          /* v74: the List view has many more tiles in sight */\nstatic UiTvHitRect ui_tvh[UI_TVH_MAX];",
     "hit rect array")
if "if (ui_tvh_n < 128)" not in src:
    sys.exit("v74: FAILED at 'hit limits'. Nothing was written.")
src = src.replace("if (ui_tvh_n < 128)", "if (ui_tvh_n < UI_TVH_MAX)")

# ---------------------------------------------------------------- reset / exit / keys / text
edit("    ui_tv_q[0] = 0;\n    ui_tv_searching = 0;\n    for (s = 0; s < 4; s++)\n        ui_tv_sec_free(&ui_tv_sec[s]);\n    ui_tv_focus = av_clip(q_pos, 0, q_count - 1);",
     "    ui_tv_q[0] = 0;\n    ui_tv_searching = 0;\n    ui_tvp_open = 0;                            /* v74 */\n    ui_tv_lb_init = 1;                          /* v74: the List view opens with the playing tile in sight */\n    ui_tv_lkey = -1;\n    for (s = 0; s < 4; s++)\n        ui_tv_sec_free(&ui_tv_sec[s]);\n    ui_tv_focus = av_clip(q_pos, 0, q_count - 1);",
     "reset")

edit("    ui_tvc_open = 0;\n    ui_pv_request(NULL);\n    if (ui_flow_video(is) && ui_vflow) {",
     "    ui_tvc_open = 0;\n    ui_tvp_open = 0;                            /* v74 */\n    ui_pv_request(NULL);\n    if (ui_flow_video(is) && ui_vflow) {",
     "exit")

edit("""    if (ui_tvc_open) {                          /* v39: the menu of a tile: any key closes it, Esc is used up by that */
        ui_tvc_open = 0;
        if (k == SDLK_ESCAPE)
            return 1;
    }""", """    if (ui_tvc_open || ui_tvp_open) {           /* v39: the menu of a tile: any key closes it, Esc is used up by that (v74: also the menu of the small tiles) */
        ui_tvc_open = 0;
        ui_tvp_open = 0;
        if (k == SDLK_ESCAPE)
            return 1;
    }""", "key closes menus")

edit("    if (ui_sf_active(is))\n        return 0;                               /* v68: typing in the Stripfilm view is no search (the tiles of all have it) */\n",
     "    if (ui_sf_active(is))\n        return 0;                               /* v68: typing in the Stripfilm view is no search (the tiles of all have it) */\n    ui_tvp_open = 0;                            /* v74 */\n",
     "text closes menu")

# ---------------------------------------------------------------- arrow keys in the List view
edit("static void ui_tv_step(VideoState *is, int dcol, int drow)\n{",
     """/* v74: the arrow keys in the List view: left and right move by one tile, up and down by one row of the page (and from the last
   row of a section on to the next section that has something) */
static void ui_tv_list_step(int dcol, int drow)
{
    if (ui_tv_q[0]) {
        UiTvSec *sec = &ui_tv_sec[ui_tv_act];
        int cols = FFMAX(ui_tv_lcols[ui_tv_act], 1), s;

        if (sec->n <= 0)
            return;
        if (dcol)
            sec->target = av_clip(sec->target + dcol, 0, sec->n - 1);
        if (drow) {
            int nt = sec->target + drow * cols, col = sec->target % cols;

            if (nt >= 0 && nt < sec->n) {
                sec->target = nt;
            } else if (drow > 0 && sec->target / cols < (sec->n - 1) / cols) {
                sec->target = sec->n - 1;       /* a short last row: its last tile */
            } else {
                for (s = ui_tv_act + drow; s >= 0 && s < 4; s += drow)
                    if (ui_tv_sec[s].n > 0) {
                        UiTvSec *o = &ui_tv_sec[s];
                        int oc = FFMAX(ui_tv_lcols[s], 1);

                        ui_tv_act = s;
                        o->target = drow > 0 ? FFMIN(col, o->n - 1) : FFMIN(((o->n - 1) / oc) * oc + col, o->n - 1);
                        break;
                    }
            }
        }
    } else {
        int cols = FFMAX(ui_tv_lcols[4], 1), nf = ui_tv_focus;

        if (dcol)
            nf = av_clip(ui_tv_focus + dcol, 0, q_count - 1);
        if (drow) {
            int t = ui_tv_focus + drow * cols;

            if (t >= 0 && t < q_count)
                nf = t;
            else if (drow > 0 && ui_tv_focus / cols < (q_count - 1) / cols)
                nf = q_count - 1;
        }
        ui_tv_focus = nf;
    }
}

static void ui_tv_step(VideoState *is, int dcol, int drow)
{""", "list step function")

edit("    if (ui_tv_q[0]) {                           /* searching: along a section, or to the next section that has something */\n        UiTvSec *sec = &ui_tv_sec[ui_tv_act];\n        int s;\n",
     "    if (cfg_tv_list) {                          /* v74: the List view has its own steps */\n        ui_tv_list_step(dcol, drow);\n        is->force_refresh = 1;\n        return;\n    }\n"
     "    if (ui_tv_q[0]) {                           /* searching: along a section, or to the next section that has something */\n        UiTvSec *sec = &ui_tv_sec[ui_tv_act];\n        int s;\n",
     "step hook")

# ---------------------------------------------------------------- the menu, the List view
LIST_CODE = r'''static int ui_tv_ext_is(const char *path, int kind);      /* v74: defined further down */

/* ======================= v74: the preferences of the small tiles, and the List view =======================
   The preferences icon sits next to the search box. Its menu has one choice for now: how the small tiles are laid out.
   Grid view = the rows that scroll sideways (as they were). List view = the same small tiles, smaller, with only the title under
   them, close together and packed into the window; the page scrolls up and down. Searching keeps the sections in both. */
#define UI_TVP_ROW 38
#define UI_TVP_HEAD 30
static const char * const ui_tvp_label[2] = { "Grid view", "List view" };

static SDL_Rect ui_tvp_rect(int ww, int wh)
{
    SDL_Rect r;
    int w = FFMAX(ui_text_width(ui_tvp_label[0], 18), ui_text_width(ui_tvp_label[1], 18));

    r.w = w + 96;
    r.h = UI_TVP_HEAD + 2 * UI_TVP_ROW + 12;
    r.x = av_clip(ui_tv_pbtn.x + ui_tv_pbtn.w - r.w, 8, FFMAX(ww - r.w - 8, 8));
    r.y = av_clip(ui_tv_pbtn.y + ui_tv_pbtn.h + 8, 8, FFMAX(wh - r.h - 8, 8));
    return r;
}

static int ui_tvp_hit(const SDL_Rect *r, int x, int y)
{
    int y0 = r->y + UI_TVP_HEAD;

    if (x < r->x || x >= r->x + r->w || y < y0 || y >= y0 + 2 * UI_TVP_ROW)
        return -1;
    return (y - y0) / UI_TVP_ROW;
}

static void ui_tvp_draw(VideoState *is)
{
    SDL_Rect r = ui_tvp_rect(is->width, is->height);
    int i, ry, tr, tg, tb;

    ui_tv_theme(&tr, &tg, &tb);
    ui_glass(&r, 16);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_label(r.x + 30, r.y + 8 + 10, "View", 13, 240, 240, 240, 120);
    for (i = 0; i < 2; i++) {
        int on = (i == 1) == (cfg_tv_list != 0), hot = i == ui_tvp_hover;

        ry = r.y + UI_TVP_HEAD + i * UI_TVP_ROW;
        ui_icon(i ? UI_IC_LIST : UI_IC_GRID, r.x + 30, ry + UI_TVP_ROW / 2, 18, 240, 240, 240, hot || on ? 255 : 190);
        ui_label(r.x + 58, ry + UI_TVP_ROW / 2, ui_tvp_label[i], 18, 240, 240, 240, hot ? 255 : on ? 235 : 190);
        if (on) {                               /* the choice that is on: a dot in the bar color */
            SDL_Rect dot = { r.x + 13, ry + UI_TVP_ROW / 2 - 3, 6, 6 };

            SDL_SetRenderDrawColor(renderer, tr, tg, tb, 235);
            ui_pill(&dot);
        }
    }
    ui_tv_moving = 1;
}

static void ui_tvp_pick(VideoState *is, int idx)
{
    int now_list = idx == 1, s;
    int64_t now = av_gettime_relative();

    ui_tvp_open = 0;
    ui_tvp_hover = -1;
    if (now_list != (cfg_tv_list != 0)) {
        cfg_tv_list = now_list;
        settings_save();
        ui_tv_lb_init = 1;                      /* the page starts at the tile in focus (browsing) or at the top (searching) */
        ui_tv_lkey = -1;
        ui_tv_vs = ui_tv_vt = 0.0;
        ui_tv_born = now;                       /* and the tiles spring in */
        for (s = 0; s < 4; s++)
            ui_tv_sec[s].born = now;
    }
    ui_tv_moving = 1;
    is->force_refresh = 1;
}

typedef struct {
    int cols, tw, th, gx, gy, lab, cell, x0;
} UiTvLL;

/* The size of a small tile in the List view and how many fit in a row. narrow: covers (square), not videos. center: the block of
   tiles is centred (browsing); otherwise it starts at the left margin, under the title of its section. */
static void ui_tv_ll(int W, int sm, int narrow, int center, UiTvLL *L)
{
    int margin = 28, avail = W - 2 * margin, used;

    L->th = sm ? 44 : 62;
    L->tw = narrow ? (int)(L->th * 1.1) : (int)(L->th * 1.78);
    L->gx = sm ? 8 : 12;
    L->gy = sm ? 6 : 8;
    L->lab = sm ? 18 : 22;
    L->cols = FFMAX((avail + L->gx) / (L->tw + L->gx), 1);
    used = L->cols * L->tw + (L->cols - 1) * L->gx;
    L->x0 = center ? FFMAX((W - used) / 2, 4) : margin;
    L->cell = L->th + L->lab + L->gy;
}

/* The tiles of one set (the queue, or the matches of a section) from the top y of the set. sel: the tile with the frame (or -1). */
static void ui_tv_list_items(VideoState *is, int sec, int count, int ytop, const UiTvLL *L, int sel, int64_t born,
                             int hov_sec, int hov_item, double dt, int64_t now, double ep, int cy_lo, int cy_hi, int sm)
{
    int W = is->width, vm = ui_flow_vmode, c, px = sm ? 11 : 12;

    ui_tv_kinds();
    for (c = 0; c < count; c++) {
        int row = c / L->cols, col = c % L->cols, cx0 = L->x0 + col * (L->tw + L->gx), cy0 = ytop + row * L->cell;
        const char *path = sec < 0 ? q_items[c] : ui_tv_sec[sec].h[c].path;
        const unsigned char *hl = sec >= 0 ? ui_tv_sec[sec].h[c].hl : NULL;
        unsigned char hb[UI_TV_HL];
        SDL_Texture *ptex;
        SDL_Rect tile;
        char name[320];
        double asp, bw = L->tw, bh = L->th, en, x1, ease, lf, goal;
        int play, aud, al, md, nw, nh, pw = 0, ph = 0, ti, sel_c = c == sel, la, tx, ty, mw;

        if (!path || cy0 + L->cell < cy_lo - 12 || cy0 > cy_hi + 12)
            continue;
        play = ui_tv_is_playing(path);
        aud = sec < 0 ? ui_tv_aud(c) : ui_tv_ext_is(path, 0);
        asp = (play && vm && ui_live_ok && ui_live_rect.h > 0) ? (double)ui_live_rect.w / ui_live_rect.h : ui_cov_aspect(path);
        ptex = play ? NULL : ui_pv_get(path, &pw, &ph);         /* the picture that plays under the mouse */
        if (ptex && asp <= 0.0)
            asp = (double)pw / ph;
        if (asp <= 0.0) {
            nw = nh = (int)FFMIN(bw, bh);                       /* a cover or a file icon is square */
        } else if (bw / bh > asp) {
            nh = (int)bh;
            nw = (int)(bh * asp);
        } else {
            nw = (int)bw;
            nh = (int)(bw / asp);
        }
        en = (sec < 0 && vm) ? 1.0 : av_clipd(((now - born) / 1000000.0 - col * 0.025 - row * 0.04) / 0.4, 0.0, 1.0);
        if (en < 1.0)
            ui_tv_moving = 1;
        x1 = en - 1.0;
        ease = 1.0 + 2.70158 * x1 * x1 * x1 + 1.70158 * x1 * x1;
        al = sel_c ? 255 : 228;
        md = sel_c ? 255 : 218;
        if (vm && sec < 0 && !play)
            al = (int)(al * ep);                                /* over a video the other tiles fade in while it shrinks */
        al = (int)(al * en);
        if (vm)
            al = (int)(al * ui_tile_p);
        ti = (int)(((sec + 1) * 1031 + c) % 4093);
        goal = (hov_sec == sec && hov_item == c) ? 1.0 : 0.0;
        lf = ui_tv_lift[ti];
        lf += (goal - lf) * (1.0 - exp(-dt * 14.0));
        if (fabs(goal - lf) < 0.004)
            lf = goal;
        else
            ui_tv_moving = 1;
        ui_tv_lift[ti] = lf;
        al += (int)((255 - al) * lf);                           /* the tile under the mouse brightens like the one that plays */
        md += (int)((255 - md) * lf);
        nw += (int)(nw * 0.05 * lf);
        nh += (int)(nh * 0.05 * lf);
        tile.w = nw;
        tile.h = nh;
        tile.x = cx0 + L->tw / 2 - nw / 2;
        tile.y = cy0 + L->th - nh + (int)((1.0 - ease) * 24.0) + (vm ? (int)((1.0 - ui_tile_p) * 24.0) : 0) - (int)(3 * lf);   /* on one bottom line: the titles line up */
        if (ui_tv_drag && ui_tv_press == c && ui_tv_pressec == sec)
            al = al / 3;                                        /* the one that is dragged leaves a faint place behind */
        if (sec < 0 && ui_tv_slot_n < 96) {                     /* where this tile is: the tiles of the strip glide into these places */
            ui_tv_slot_i[ui_tv_slot_n] = c;
            ui_tv_slot_r[ui_tv_slot_n] = tile;
            ui_tv_slot_n++;
        }
        if (play && vm && ui_live_ok) {                         /* the video that plays now keeps playing in its tile */
            SDL_Rect lr = tile;

            if (ep < 1.0) {
                lr.x = ui_live_rect.x + (int)((tile.x - ui_live_rect.x) * ep);
                lr.y = ui_live_rect.y + (int)((tile.y - ui_live_rect.y) * ep);
                lr.w = ui_live_rect.w + (int)((tile.w - ui_live_rect.w) * ep);
                lr.h = ui_live_rect.h + (int)((tile.h - ui_live_rect.h) * ep);
            }
            if (sec < 0) {
                ui_tv_play_rect = tile;                         /* the large tile of the Stripfilm view moves into this one */
                ui_tv_play_w = W;
                ui_tv_play_h = is->height;
                ui_tv_play_at = now;
            }
            if (ui_sf_p <= 0.004)
                ui_flow_quad_round(ui_live_tex, &lr, al, md, 0.0, (int)(FFMIN(lr.w, lr.h) / 11.0 * ep));
        } else if (ptex) {
            ui_flow_quad_round(ptex, &tile, al, md, 0.0, FFMIN(tile.w, tile.h) / 11);
            ui_tv_moving = 1;
        } else {
            ui_tv_tile(path, &tile, al, md);
        }
        la = (vm && sec < 0 && play) ? (int)(al * ep * ep) : al;
        if (sel_c) {                                            /* a thin light frame (the grid's is too thick for tiles this close) */
            int fa = (int)(255 * (la / 255.0)), rr = (int)(av_clip(FFMIN(tile.w, tile.h) / 11, 0, FFMIN(tile.w, tile.h) / 2) * ui_round_k() + 0.5);
            SDL_Rect o = { tile.x - 3, tile.y - 3, tile.w + 6, tile.h + 6 };

            if (fa > 4) {
                SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
                SDL_SetRenderDrawColor(renderer, 255, 255, 255, 150 * fa / 255);
                ui_tile_ring(&o, rr + 3, 2);
            }
        }
        ui_tv_name(path, name, sizeof(name));
        if (aud) {                                              /* only the title of a song; the matched letters move with it */
            int ol = (int)strlen(name), sft, k, nl;

            ui_tv_song(name);
            nl = (int)strlen(name);
            sft = ol - nl;
            if (hl && sft > 0) {
                memset(hb, 0, sizeof(hb));
                for (k = 0; k < nl && k + sft < UI_TV_HL; k++)
                    hb[k] = hl[k + sft];
                hl = hb;
            }
        }
        tx = cx0 + L->tw / 2;
        ty = cy0 + L->th + L->lab / 2 + 2;
        mw = L->tw + L->gx - 6;
        if (play) {                                             /* the dot of the item that plays, before its title */
            SDL_Rect pdot = { 0, ty - 2, 5, 5 };
            int tw = FFMIN(ui_text_width(name, px), mw);

            pdot.x = FFMAX(tx - tw / 2 - 9, cx0 - 4);
            SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
            SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255),
                                   av_clip(cfg_bar_b + 40, 0, 255), (int)(235 * la / 255.0));
            ui_pill(&pdot);
        }
        ui_tv_label(name, hl, px, tx, ty, mw, (int)(la * (sel_c ? 1.0 : 0.78 + 0.22 * lf)));
        if (ui_tvh_n < UI_TVH_MAX) {
            ui_tvh[ui_tvh_n].r.x = cx0;
            ui_tvh[ui_tvh_n].r.y = cy0;
            ui_tvh[ui_tvh_n].r.w = L->tw;
            ui_tvh[ui_tvh_n].r.h = L->th + L->lab;
            ui_tvh[ui_tvh_n].sec = sec;
            ui_tvh[ui_tvh_n].item = c;
            ui_tvh_n++;
        }
    }
}

/* a thin bar at the right edge shows how far the page is scrolled (only where it can scroll) */
static void ui_tv_list_bar(int W, int ctop, double avail, double total, double pos, double maxs)
{
    SDL_Rect b;
    double frac;

    if (maxs < 1.0)
        return;
    frac = av_clipd(avail / total, 0.08, 1.0);
    b.w = 3;
    b.x = W - 9;
    b.h = FFMAX((int)(avail * frac), 24);
    b.y = ctop + (int)((avail - b.h) * av_clipd(pos / maxs, 0.0, 1.0));
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 70);
    ui_pill(&b);
}

/* keeps only the hit rectangles from index h0 on whose middle is inside the page */
static void ui_tv_list_cull(int h0, int ctop, int cbot)
{
    int hk, hn = h0;

    for (hk = h0; hk < ui_tvh_n; hk++)
        if (ui_tvh[hk].r.y + ui_tvh[hk].r.h / 2 >= ctop && ui_tvh[hk].r.y + ui_tvh[hk].r.h / 2 < cbot)
            ui_tvh[hn++] = ui_tvh[hk];
    ui_tvh_n = hn;
}

/* The List view, browsing: the whole queue as small tiles in rows, the page scrolls up and down */
static void ui_tv_list_browse(VideoState *is, double dt, int64_t now, double ep, int hs, int hi, int ctop, int cbot, int sm)
{
    int W = is->width, rows, row, h0 = ui_tvh_n;
    double avail = cbot - ctop, total, maxs;
    UiTvLL L;
    SDL_Rect pclip;

    ui_tv_ll(W, sm, !ui_tv_has_video(), 1, &L);
    ui_tv_lcols[4] = L.cols;
    ui_tv_slot_n = 0;                           /* this frame's places of the tiles (the strip reads them in the next frame) */
    ui_tv_slot_at = now;
    rows = (q_count + L.cols - 1) / L.cols;
    total = 12.0 + rows * L.cell;
    maxs = FFMAX(total - avail, 0.0);
    ui_tv_lbmax = maxs;
    row = ui_tv_focus / L.cols;
    if (ui_tv_lb_init) {                        /* the view has just opened: the tile in focus is in sight, in the middle if the page allows */
        ui_tv_lb_init = 0;
        ui_tv_lkey = ui_tv_focus;
        ui_tv_lbt = av_clipd(row * L.cell + 6.0 - (avail - L.cell) / 2.0, 0.0, maxs);
        ui_tv_lbs = ui_tv_lbt;
    } else if (ui_tv_focus != ui_tv_lkey) {     /* the focus moved: its row comes into sight, and nothing is moved while it is already there */
        double rt = row * L.cell + (row == 0 ? 0.0 : 6.0);

        ui_tv_lkey = ui_tv_focus;
        if (rt < ui_tv_lbt)
            ui_tv_lbt = rt;
        else if (rt + L.cell + 6.0 > ui_tv_lbt + avail)
            ui_tv_lbt = rt + L.cell + 6.0 - avail;
    }
    ui_tv_lbt = av_clipd(ui_tv_lbt, 0.0, maxs);
    ui_tv_lbs += (ui_tv_lbt - ui_tv_lbs) * (1.0 - exp(-dt * 12.0));
    if (fabs(ui_tv_lbt - ui_tv_lbs) < 0.5)
        ui_tv_lbs = ui_tv_lbt;
    else
        ui_tv_moving = 1;
    ui_tv_lbs = av_clipd(ui_tv_lbs, 0.0, maxs);
    pclip.x = 0;
    pclip.y = ctop;
    pclip.w = W;
    pclip.h = (int)avail;
    SDL_RenderSetClipRect(renderer, &pclip);
    ui_tv_list_items(is, -1, q_count, ctop + 6 - (int)ui_tv_lbs, &L, ui_tv_focus, ui_tv_born, hs, hi, dt, now, ep, ctop, cbot, sm);
    SDL_RenderSetClipRect(renderer, NULL);
    ui_tv_list_cull(h0, ctop, cbot);
    ui_tv_list_bar(W, ctop, avail, total, ui_tv_lbs, maxs);
    if (!sm && ep > 0.9 && W > 480)             /* a quiet hint under the page */
        ui_label_c(W / 2, is->height - 46, "Type to search     Enter plays     Esc closes", 13, 255, 255, 255,
                   (int)(95 * ep * (ui_flow_vmode ? 1.0 - ui_sf_p : 1.0)));
}

/* The List view, searching: the sections one under the other on one page, each as small tiles in rows */
static void ui_tv_list_search(VideoState *is, double dt, int64_t now, double ep, int hs, int hi, int ctop, int cbot, int sm)
{
    int W = is->width, s, tr, tg, tb, h0 = ui_tvh_n, key;
    double avail = cbot - ctop, total = 0.0, maxs, topv[4], hv[4];
    UiTvLL L[4];
    SDL_Rect pclip;

    ui_tv_theme(&tr, &tg, &tb);
    for (s = 0; s < 4; s++) {                   /* where each section starts on the page */
        int rows;

        ui_tv_ll(W, sm, s == 2, 0, &L[s]);      /* Music is the third section: covers are square, so the tiles are narrower */
        ui_tv_lcols[s] = L[s].cols;
        rows = ui_tv_sec[s].n > 0 ? (ui_tv_sec[s].n + L[s].cols - 1) / L[s].cols : 0;
        topv[s] = total;
        hv[s] = ui_tv_sec[s].n > 0 ? 36.0 + rows * L[s].cell + 8.0 : 56.0;
        total += hv[s];
    }
    maxs = FFMAX(total - avail, 0.0);
    ui_tv_vmax = maxs;
    ui_tv_sec[ui_tv_act].target = av_clip(ui_tv_sec[ui_tv_act].target, 0, FFMAX(ui_tv_sec[ui_tv_act].n - 1, 0));
    key = ui_tv_act * 100000 + ui_tv_sec[ui_tv_act].target;
    if (key != ui_tv_lkey) {                    /* the tile the keys moved to comes into sight (the wheel is left alone) */
        UiTvSec *a = &ui_tv_sec[ui_tv_act];

        ui_tv_lkey = key;
        if (a->n > 0) {
            int arow = a->target / L[ui_tv_act].cols;
            double rt = arow == 0 ? topv[ui_tv_act] : topv[ui_tv_act] + 36.0 + arow * L[ui_tv_act].cell;

            if (rt < ui_tv_vt)
                ui_tv_vt = rt;
            else if (rt + L[ui_tv_act].cell > ui_tv_vt + avail)
                ui_tv_vt = rt + L[ui_tv_act].cell - avail;
        }
    }
    ui_tv_vt = av_clipd(ui_tv_vt, 0.0, maxs);
    ui_tv_vs += (ui_tv_vt - ui_tv_vs) * (1.0 - exp(-dt * 12.0));
    if (fabs(ui_tv_vt - ui_tv_vs) < 0.5)
        ui_tv_vs = ui_tv_vt;
    else
        ui_tv_moving = 1;
    ui_tv_vs = av_clipd(ui_tv_vs, 0.0, maxs);
    pclip.x = 0;
    pclip.y = ctop;
    pclip.w = W;
    pclip.h = (int)avail;
    SDL_RenderSetClipRect(renderer, &pclip);
    for (s = 0; s < 4; s++) {
        UiTvSec *sec = &ui_tv_sec[s];
        int top = ctop + (int)(topv[s] - ui_tv_vs), hy = top + 12, a = s == ui_tv_act ? 235 : 150;
        char head[96];
        SDL_Rect mark = { 24, hy - 7, 3, 14 };

        ui_tv_secy[s][0] = FFMAX(top, ctop);
        ui_tv_secy[s][1] = FFMIN(top + (int)hv[s], ctop + (int)avail);
        snprintf(head, sizeof(head), "%s", ui_tv_title[s]);
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        SDL_SetRenderDrawColor(renderer, tr, tg, tb, a);
        ui_pill(&mark);
        ui_label(34, hy, head, sm ? 14 : 16, 255, 255, 255, a);
        if (sec->n > 0) {
            char cnt[24];

            snprintf(cnt, sizeof(cnt), "%d", sec->n);
            ui_label(34 + ui_text_width(head, sm ? 14 : 16) + 10, hy, cnt, sm ? 12 : 13, 255, 255, 255, 110);
        }
        sec->target = av_clip(sec->target, 0, FFMAX(sec->n - 1, 0));
        sec->pos = sec->target;
        if (sec->n == 0) {
            const char *msg = (s > 0 && ui_tv_scan_state == 1) ? "Looking through your folders..." : "Nothing matches";

            ui_label(34, top + 12 + 28, msg, 14, 255, 255, 255, 95);
            continue;
        }
        ui_tv_list_items(is, s, sec->n, top + 36, &L[s], s == ui_tv_act ? sec->target : -1, sec->born, hs, hi, dt, now, ep, ctop, cbot, sm);
    }
    SDL_RenderSetClipRect(renderer, NULL);
    ui_tv_list_cull(h0, ctop, cbot);            /* a tile that is scrolled out of sight cannot be hit */
    ui_tv_list_bar(W, ctop, avail, total, ui_tv_vs, maxs);
    if (ui_tv_scan_state == 1)
        ui_tv_moving = 1;                       /* the folders are still being read: the lists grow */
}

/* Up and down swipes and the wheel in the List view scroll its page. Returns 1 if the swipe was used. Browsing, a swipe down that
   starts with the page already at the top is not used: it goes on to close the view (or step back to the strip), as it always did. */
static int ui_tv_list_wheel(double ay)
{
    static int64_t last = 0;
    static int from_top = 0;
    int64_t now = av_gettime_relative();
    double *vt = ui_tv_q[0] ? &ui_tv_vt : &ui_tv_lbt, maxs = ui_tv_q[0] ? ui_tv_vmax : ui_tv_lbmax;

    if (now - last > 250000)
        from_top = *vt <= 0.5;                  /* where this swipe started */
    last = now;
    if (!ui_tv_q[0] && ay > 0.0 && from_top && *vt <= 0.5)
        return 0;
    *vt = av_clipd(*vt - ay * 60.0, 0.0, maxs); /* a wheel up (or fingers down) goes up the page */
    return 1;
}

'''

edit("static void ui_tv_draw(VideoState *is)\n{\n    int64_t now = av_gettime_relative();",
     LIST_CODE + "static void ui_tv_draw(VideoState *is)\n{\n    int64_t now = av_gettime_relative();",
     "list code")

# ---------------------------------------------------------------- the draw
edit("    if (ui_tvc_open)\n        hs = -2;                                /* v39: no tile is under the mouse while its menu is open */",
     "    if (ui_tvc_open || ui_tvp_open)\n        hs = -2;                                /* v39: no tile is under the mouse while its menu is open (v74: also the preferences menu) */",
     "hover off while menu")

edit("""    box.w = av_clip((int)(W * 0.6), 180, 560);          /* the search box */
    box.h = sm ? 30 : 38;
""", """    box.w = av_clip((int)(W * 0.6), 180, 560);          /* the search box */
    box.h = sm ? 30 : 38;
    box.w = FFMIN(box.w, W - 2 * (box.h + 18));         /* v74: room on each side for the preferences icon */
""", "search box width")

edit("""    ui_tv_sbox = box;                           /* v65 */
    ui_tv_sbox_ok = !vm || ui_sf_p < 0.5;
""", """    ui_tv_sbox = box;                           /* v65 */
    ui_tv_sbox_ok = !vm || ui_sf_p < 0.5;
    ui_tv_pbtn.x = box.x + box.w + 10;          /* v74: the preferences icon, a round button next to the box */
    ui_tv_pbtn.y = box.y;
    ui_tv_pbtn.w = box.h;
    ui_tv_pbtn.h = box.h;
    ui_tv_pbtn_ok = ui_tv_sbox_ok;
""", "pbtn rect")

edit("""        ui_tv_theme(&r, &g, &b);
        ui_icon(UI_IC_SEARCH, ix, cy, ipx, 210, 210, 210, al);
""", """        ui_tv_theme(&r, &g, &b);
        if (ui_tv_pbtn_ok) {                    /* v74: the preferences icon: its own dark round background, the gear in the bar color while its menu is open */
            int hot = ui_hov_x >= ui_tv_pbtn.x && ui_hov_x < ui_tv_pbtn.x + ui_tv_pbtn.w && ui_hov_y >= ui_tv_pbtn.y &&
                      ui_hov_y < ui_tv_pbtn.y + ui_tv_pbtn.h, gs = sm ? 16 : 18;

            SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
            SDL_SetRenderDrawColor(renderer, 16, 18, 24, al * 215 / 255);
            ui_pill(&ui_tv_pbtn);
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, al * (hot || ui_tvp_open ? 40 : 24) / 255);
            ui_pill(&ui_tv_pbtn);
            if (ui_tvp_open)
                ui_icon(UI_IC_GEAR, ui_tv_pbtn.x + (ui_tv_pbtn.w - gs) / 2, ui_tv_pbtn.y + ui_tv_pbtn.h / 2, gs, r, g, b, al);
            else
                ui_icon(UI_IC_GEAR, ui_tv_pbtn.x + (ui_tv_pbtn.w - gs) / 2, ui_tv_pbtn.y + ui_tv_pbtn.h / 2, gs, 210, 210, 210,
                        al * (hot ? 255 : 200) / 255);
        }
        ui_icon(UI_IC_SEARCH, ix, cy, ipx, 210, 210, 210, al);
""", "pbtn draw")

edit("    if (!ui_tv_q[0] && !(vm && ui_sf_p > 0.996)) {      /* browsing: the queue in rows, the lower row continues the upper one */",
     "    if (!ui_tv_q[0] && !(vm && ui_sf_p > 0.996) && cfg_tv_list) {       /* v74: the List view, browsing */\n"
     "        ui_tv_list_browse(is, dt, now, ep, hs, hi, ctop, cbot, sm);\n"
     "    } else if (!ui_tv_q[0] && !(vm && ui_sf_p > 0.996)) {      /* browsing: the queue in rows, the lower row continues the upper one */",
     "browse hook")

edit("    } else if (ui_tv_q[0]) {                    /* searching: the sections one under the other on a page that scrolls (v64) */",
     "    } else if (ui_tv_q[0] && cfg_tv_list) {     /* v74: the List view, searching */\n"
     "        ui_tv_list_search(is, dt, now, ep, hs, hi, ctop, cbot, sm);\n"
     "    } else if (ui_tv_q[0]) {                    /* searching: the sections one under the other on a page that scrolls (v64) */",
     "search hook")

edit("    if (ui_tvc_open)\n        ui_tvc_draw(is);\n    SDL_RenderSetClipRect(renderer, NULL);\n}",
     "    if (ui_tvc_open)\n        ui_tvc_draw(is);\n    if (ui_tvp_open)\n        ui_tvp_draw(is);                        /* v74 */\n    SDL_RenderSetClipRect(renderer, NULL);\n}",
     "menu draw")

# ---------------------------------------------------------------- the mouse
edit("""    if (ui_tv_on(is) && ui_tv_cap(is) && !ui_sf_mode && ui_tv_sbox_ok && !ui_tvc_open &&
        x >= ui_tv_sbox.x""", """    if (ui_tv_on(is) && ui_tv_cap(is) && !ui_sf_mode && ui_tv_pbtn_ok && !ui_tvc_open && !ui_tvp_open &&
        x >= ui_tv_pbtn.x && x < ui_tv_pbtn.x + ui_tv_pbtn.w && y >= ui_tv_pbtn.y && y < ui_tv_pbtn.y + ui_tv_pbtn.h) {
        ui_tvp_open = 1;                        /* v74: the preferences icon: its menu opens */
        ui_tvp_hover = -1;
        ui_pv_request(NULL);
        ui_tv_moving = 1;
        is->force_refresh = 1;
        return 1;
    }
    if (ui_tv_on(is) && ui_tv_cap(is) && !ui_sf_mode && ui_tv_sbox_ok && !ui_tvc_open && !ui_tvp_open &&
        x >= ui_tv_sbox.x""", "click on pbtn")

edit("    if (!ui_tv_on(is)) {\n        ui_tvc_open = 0;\n        return 0;\n    }\n    x = ev->type == SDL_MOUSEMOTION",
     "    if (!ui_tv_on(is)) {\n        ui_tvc_open = 0;\n        ui_tvp_open = 0;\n        return 0;\n    }\n    x = ev->type == SDL_MOUSEMOTION",
     "ctx mouse not on")

edit("    if (ui_tvc_open) {\n        r = ui_tvc_rect(is->width, is->height);\n        hit = ui_tvc_hit(&r, x, y);",
     """    if (ui_tvp_open) {                          /* v74: the menu of the small tiles owns the mouse until it closes */
        r = ui_tvp_rect(is->width, is->height);
        hit = ui_tvp_hit(&r, x, y);
        if (ev->type == SDL_MOUSEMOTION)
            ui_tvp_hover = hit;
        else if (ev->button.button == SDL_BUTTON_LEFT && hit >= 0)
            ui_tvp_pick(is, hit);
        else
            ui_tvp_open = 0;                    /* a click anywhere else closes it */
        ui_wake();
        is->force_refresh = 1;
        return 1;
    }
    if (ui_tvc_open) {
        r = ui_tvc_rect(is->width, is->height);
        hit = ui_tvc_hit(&r, x, y);""", "ctx mouse menu")

# ---------------------------------------------------------------- the wheel
edit("    if ((ui_tv_q[0] || ui_tv_searching) && ui_tv_on(is) && !zone) {     /* v64: while searching",
     "    if (cfg_tv_list && ui_tv_on(is) && !zone && !ui_sf_active(is) && ui_tv_list_wheel(ay)) {      /* v74: the List view scrolls up and down */\n"
     "        ui_tv_moving = 1;\n"
     "        is->force_refresh = 1;\n"
     "        return;\n"
     "    }\n"
     "    if ((ui_tv_q[0] || ui_tv_searching) && ui_tv_on(is) && !zone) {     /* v64: while searching",
     "wheel hook")

# the too small window puts the menus away
edit("ui_menu_open = ui_prefs_open = ui_q_open = ui_info_open = ui_ctx_open = ui_tvc_open = 0;       /* v41 */",
     "ui_menu_open = ui_prefs_open = ui_q_open = ui_info_open = ui_ctx_open = ui_tvc_open = ui_tvp_open = 0;       /* v41 */",
     "too small")

if src == orig:
    sys.exit("v74: FAILED: nothing changed.")
open(path, "w", encoding="utf-8").write(src)
print("v74: %d edits applied to %s" % (applied, path))
