#!/usr/bin/env python3
# v110b5: tab grid: click grows a tile, seek bar and volume slider on tiles, right-click menu.
# Run inside ~/build/ffmpeg-6.1.1, after v110b4. Running it twice changes nothing.
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
done = skipped = failed = 0

def edit(name, old, new):
    """Replace one exact piece of text. 'new' already there means it was applied before."""
    global src, done, skipped, failed
    if new in src:
        skipped += 1
    elif src.count(old) == 1:
        src = src.replace(old, new)
        done += 1
    else:
        failed += 1
        print("FAILED:", name, "(found %d times)" % src.count(old))

edit("state",
"""static int ui_tg_nhit, ui_tg_used, ui_tg_keep_dir, ui_tg_known;
""",
"""static int ui_tg_nhit, ui_tg_used, ui_tg_keep_dir, ui_tg_known;
#define UI_TG_PEEK    56                /* v110b5: how much room each neighbour of a grown tile gets */
#define UI_TG_VOL_W   110               /* v110b5: the volume slider */
#define UI_TG_SEEK_H  18                /* v110b5: where the seek bar can be grabbed */
static int ui_tg_focus = -1;            /* v110b5: the slot of the grown tile, -1 = the plain grid */
static int ui_tg_focus_on(void) { return ui_tg_focus >= 0; }
static int ui_tg_axis;                  /* 0 = the others sit left and right, 1 = above and below */
static double ui_tg_frac;               /* where a held seek bar is */
static struct { SDL_Rect seek, vol; } ui_tg_ctl[UI_TG_MAX];     /* same order as ui_tg_hit */
""")

edit("menu height",
"""static int ui_tcm_pos = -1, ui_tcm_hover = -1, ui_tcm_x = 0;""",
"""static int ui_tcm_y;                    /* v110b5: 0 = the menu hangs under the tab strip */
static int ui_tcm_pos = -1, ui_tcm_hover = -1, ui_tcm_x = 0;""")

# ---- no dividers or corners while a tile is grown
edit("no divider when grown",
"""    double px = x - UI_TG_EDGE + (ui_tg_used == 2 ? ui_tg_shown : 0), py = y - UI_TG_TOP + (ui_tg_used == 1 ? ui_tg_shown : 0);

    if (y < UI_TG_TOP)
        return -1;
""",
"""    double px = x - UI_TG_EDGE + (ui_tg_used == 2 ? ui_tg_shown : 0), py = y - UI_TG_TOP + (ui_tg_used == 1 ? ui_tg_shown : 0);

    if (y < UI_TG_TOP || ui_tg_focus_on())       /* v110b5: no dividers or corners while a tile is grown */
        return -1;
""")
edit("no corner when grown",
"""    int i, k, corner, pass;

    if (y < UI_TG_TOP)
        return 0;
""",
"""    int i, k, corner, pass;

    if (y < UI_TG_TOP || ui_tg_focus_on())       /* v110b5 */
        return 0;
""")
edit("focus helper",
"""static void ui_tg_drag_end(void)
""",
"""/* seek a tab to the place under the mouse on its bar */
static void ui_tg_seek_to(VideoState *is, const SDL_Rect *bar, int x)
{
    if (!is || !is->ic || is->ic->duration <= 0 || bar->w <= 0)
        return;
    ui_tg_frac = av_clipd((double)(x - bar->x) / bar->w, 0.0, 1.0);
    stream_seek(is, (is->ic->start_time != AV_NOPTS_VALUE ? is->ic->start_time : 0) +
                    (int64_t)(ui_tg_frac * is->ic->duration), 0, 0);
}

static void ui_tg_vol_to(VideoState *is, const SDL_Rect *bar, int x)
{
    if (!is || bar->w <= 0)
        return;
    is->audio_volume = ui_vol_at(av_clipd((double)(x - bar->x) / bar->w, 0.0, 1.0));
    is->muted = 0;
}

static void ui_tg_drag_end(void)
""")

edit("reset on close",
"""    ui_tg_on = 0;
    ui_tg_nhit = 0;
""",
"""    ui_tg_on = 0;
    ui_tg_focus = -1;
    ui_tg_nhit = 0;
""")

# ---- the controls on a tile
edit("tile controls",
"""static void ui_tg_tile(int slot, const SDL_Rect *tile, SDL_Point m)
{
""",
"""static void ui_tg_tile(int slot, const SDL_Rect *tile, SDL_Point m)
{
    SDL_Rect seek = { 0, 0, 0, 0 }, vol = { 0, 0, 0, 0 };     /* v110b5 */
""")

edit("speaker opens a slider",
"""            ui_vol_anim(nx, by, 0.75, is->muted ? 0 : ui_vol_frac(is->audio_volume), over ? 255 : 200);
        }
    }
""",
"""            ui_vol_anim(nx, by, 0.75, is->muted ? 0 : ui_vol_frac(is->audio_volume), over ? 255 : 200);
            /* v110b5: the slider opens while the mouse is on the speaker or on the slider */
            vol = (SDL_Rect){ spk.x + spk.w + 6, by - 9, FFMIN(UI_TG_VOL_W, pic.x + pic.w - spk.x - spk.w - 2 * UI_TG_BTN - 18), 18 };
            {
                SDL_Rect zone = { spk.x, spk.y, spk.w + 6 + vol.w, spk.h };

                if (vol.w >= 40 && (SDL_PointInRect(&m, &zone) || (ui_tg_drag.kind == 5 && ui_tg_drag.slot == slot)))
                    ui_ms_volbar(vol.x, by, vol.w, vol.w, vol.h, is->muted ? 0 : ui_vol_frac(is->audio_volume));
                else
                    vol.w = 0;
            }
        }
    }
    /* v110b5: the seek bar of a video tile: a thin track, thicker under the mouse, the time at its right end */
    if (slot >= 0 && is && !t->pip_win && ui_pip_isvid(t) && is->ic && is->ic->duration > 0 && pic.w > 160 &&
        ((ui_tg_focus < 0 ? hot : ui_tg_focus == slot) || (ui_tg_drag.kind == 4 && ui_tg_drag.slot == slot))) {
        double dur = is->ic->duration / (double)AV_TIME_BASE, pos = get_master_clock(is), frac;
        double start = is->ic->start_time != AV_NOPTS_VALUE ? is->ic->start_time / (double)AV_TIME_BASE : 0;
        char when[32];
        int tw, on, h, r, g, b, s;
        SDL_Rect line;

        pos = isnan(pos) ? is->seek_pos / (double)AV_TIME_BASE - start : pos - start;
        frac = ui_tg_drag.kind == 4 && ui_tg_drag.slot == slot ? ui_tg_frac : av_clipd(pos / dur, 0.0, 1.0);
        s = (int)(frac * dur);
        if (s >= 3600)
            snprintf(when, sizeof(when), "%d:%02d:%02d", s / 3600, s / 60 % 60, s % 60);
        else
            snprintf(when, sizeof(when), "%d:%02d", s / 60, s % 60);
        tw = ui_text_width(when, UI_TG_PX);
        seek = (SDL_Rect){ pic.x + 10, pic.y + pic.h - UI_TG_SEEK_H - 4, pic.w - tw - 30, UI_TG_SEEK_H };
        on = SDL_PointInRect(&m, &seek) || (ui_tg_drag.kind == 4 && ui_tg_drag.slot == slot);
        h = on ? 7 : 4;
        line = (SDL_Rect){ seek.x, seek.y + (seek.h - h) / 2, seek.w, h };
        ui_col_pick(cfg_volc, &r, &g, &b);
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        SDL_SetRenderDrawColor(renderer, 0, 0, 0, 110);
        ui_pill(&line);
        line.w = (int)(seek.w * frac);
        SDL_SetRenderDrawColor(renderer, r, g, b, 235);
        if (line.w > 0)
            ui_pill(&line);
        ui_label(seek.x + seek.w + 10, seek.y + seek.h / 2, when, UI_TG_PX, 245, 245, 245, 230);
    }
    ui_tg_ctl[i].seek = seek;
    ui_tg_ctl[i].vol = vol;
""")

edit("buttons on the grown tile only",
"""    if (slot >= 0 && hot && pic.w > 3 * UI_TG_BTN * 2) {""",
"""    if (slot >= 0 && hot && (ui_tg_focus < 0 || ui_tg_focus == slot) && pic.w > 3 * UI_TG_BTN * 2) {     /* v110b5 */""")

# ---- the grown layout: the tiles in a line, the chosen one large and centred
edit("grown layout",
"""static void ui_tg_draw(int ww, int wh)
{""",
"""/* v110b5: change the targets so the grown tile fills nearly the whole area and its neighbours peek.
   The easing in ui_tg_anim() makes it grow. */
static void ui_tg_grow(const int *slot, const double *ratio, int n, const SDL_Rect *area, UiTgRect *to)
{
    double along[UI_TG_MAX], cross[UI_TG_MAX], at[UI_TG_MAX], pos = 0, shift;
    int i, f = -1;

    for (i = 0; i < n; i++)
        if (slot[i] == ui_tg_focus)
            f = i;
    if (f < 0 || n < 2) {                           /* that tab is gone */
        ui_tg_focus = -1;
        return;
    }
    ui_tg_axis = ui_tg_used ? ui_tg_used == 1 : area->h > area->w;
    for (i = 0; i < n; i++) {
        double r = ratio[i] > 0 ? ratio[i] : UI_TG_FLEX_ROW;
        double W = area->w - (ui_tg_axis ? 0 : 2 * UI_TG_PEEK);
        double H = area->h - (ui_tg_axis ? 2 * UI_TG_PEEK : 0);
        double w = FFMIN(W, r * (H - UI_TG_LABEL)), h = w / r + UI_TG_LABEL;

        along[i] = ui_tg_axis ? h : w;
        cross[i] = ui_tg_axis ? w : h;
        at[i] = pos;
        pos += along[i] + UI_TG_GAP;
    }
    shift = ((ui_tg_axis ? area->h : area->w) - along[f]) / 2 - at[f];
    for (i = 0; i < n; i++) {
        double a = at[i] + shift, c = ((ui_tg_axis ? area->w : area->h) - cross[i]) / 2;

        to[i] = ui_tg_axis ? (UiTgRect){ c, a, cross[i], along[i] } : (UiTgRect){ a, c, along[i], cross[i] };
        /* the draw takes the scroll off again */
        if (ui_tg_used == 2)
            to[i].x += ui_tg_shown;
        if (ui_tg_used == 1)
            to[i].y += ui_tg_shown;
    }
}

static void ui_tg_draw(int ww, int wh)
{""")

edit("targets",
"""    SDL_RenderSetClipRect(renderer, &area);
    for (i = 0; i < n; i++) {
        int key = slot[i] < 0 ? UI_TG_MAX : slot[i];""",
"""    SDL_RenderSetClipRect(renderer, &area);
    memcpy(to, ui_tg_last.out, n * sizeof(*to));
    if (ui_tg_focus >= 0)
        ui_tg_grow(slot, ratio, n, &area, to);
    for (i = 0; i < n; i++) {
        int key = slot[i] < 0 ? UI_TG_MAX : slot[i];""")
edit("divider drag only",
"""        if (ui_tg_drag.kind >= 2) {                 /* a dragged divider: the tiles follow at once */""",
"""        if (ui_tg_drag.kind == 2 || ui_tg_drag.kind == 3) {   /* a dragged divider: the tiles follow at once */""")
edit("ease to targets",
"""        q = ui_tg_anim(key, ui_tg_last.out[i], now);""",
"""        q = ui_tg_anim(key, to[i], now);""")

edit("targets declared",
"""    int slot[UI_TG_MAX], grown;
    SDL_Point m;""",
"""    int slot[UI_TG_MAX], grown;
    UiTgRect to[UI_TG_MAX];                         /* v110b5 */
    SDL_Point m;""")

# ---- mouse and keys
edit("escape and arrows",
"""        if (k == SDLK_ESCAPE)
            ui_tg_close();
""",
"""        if (k == SDLK_ESCAPE && ui_tg_focus >= 0)       /* v110b5: first back to the grid */
            ui_tg_focus = -1;
        else if (k == SDLK_ESCAPE)
            ui_tg_close();
        else if (ui_tg_focus >= 0 && (k == SDLK_LEFT || k == SDLK_UP || k == SDLK_RIGHT || k == SDLK_DOWN)) {
            int at = ui_tab_pos(ui_tg_focus) + (k == SDLK_LEFT || k == SDLK_UP ? -1 : 1);

            if (at >= 0 && at < ui_ntabs)
                ui_tg_focus = ui_tab_order[at];
        }
""")

edit("wheel steps when grown",
"""        ui_tg_scroll = av_clipd(ui_tg_scroll + d * UI_TG_WHEEL, 0, ui_tg_max);
    } else if (mouse) {""",
"""        if (ui_tg_focus >= 0) {                     /* v110b5: one tile per swipe or notch */
            static int64_t stepped;
            int64_t t = av_gettime_relative();
            int step = e->wheel.y ? -e->wheel.y : e->wheel.x;
            int at = ui_tab_pos(ui_tg_focus) + (step > 0 ? 1 : -1);

            if (step && t - stepped > 350000 && at >= 0 && at < ui_ntabs) {
                ui_tg_focus = ui_tab_order[at];
                stepped = t;
            }
        } else
            ui_tg_scroll = av_clipd(ui_tg_scroll + d * UI_TG_WHEEL, 0, ui_tg_max);
    } else if (mouse) {""")

edit("held sliders",
"""            if (e->type == SDL_MOUSEMOTION && !up) {
                if (FFABS""",
"""            if (ui_tg_drag.kind >= 4) {             /* v110b5: a held seek bar or volume slider */
                int slot = ui_tg_drag.slot;

                for (i = 0; !up && e->type == SDL_MOUSEMOTION && i < ui_tg_nhit; i++)
                    if (ui_tg_hit[i].slot == slot) {
                        if (ui_tg_drag.kind == 4)
                            ui_tg_seek_to(ui_tabs[slot].is, &ui_tg_ctl[i].seek, p.x);
                        else
                            ui_tg_vol_to(ui_tabs[slot].is, &ui_tg_ctl[i].vol, p.x);
                    }
                if (up)
                    ui_tg_drag_end();
            } else if (e->type == SDL_MOUSEMOTION && !up) {
                if (FFABS""")

edit("no reorder when grown",
"""                    ui_tg_drag.moved = 1;
                if (ui_tg_drag.moved && ui_tg_drag.kind == 3) {""",
"""                    ui_tg_drag.moved = ui_tg_focus < 0;
                if (ui_tg_drag.moved && ui_tg_drag.kind == 3) {""")

edit("click grows",
"""                        ui_tg_close();
                        if (slot < 0)
                            ui_tab_new();
                        else if (ui_tab_pos(slot) >= 0)
                            ui_tab_request(slot);
                        break;""",
"""                        if (slot >= 0 && ui_tg_focus != slot) {
                            ui_tg_focus = slot;     /* v110b5: the first click grows it */
                            break;
                        }
                        ui_tg_close();              /* a click on the grown tile opens its tab */
                        if (slot < 0)
                            ui_tab_new();
                        else if (ui_tab_pos(slot) >= 0)
                            ui_tab_request(slot);
                        break;""")

edit("right click",
"""        if (e->type != SDL_MOUSEBUTTONDOWN || e->button.button != SDL_BUTTON_LEFT) {
            if (is)
                is->force_refresh = 1;
            return 1;
        }
        {                                           /* v110b2""",
"""        if (e->type == SDL_MOUSEBUTTONDOWN && e->button.button == SDL_BUTTON_RIGHT) {     /* v110b5 */
            for (i = 0; i < ui_tg_nhit; i++)
                if (ui_tg_hit[i].slot >= 0 && SDL_PointInRect(&p, &ui_tg_hit[i].tile)) {
                    ui_tcm_pos = ui_tab_pos(ui_tg_hit[i].slot);
                    ui_tcm_x = p.x;
                    ui_tcm_y = p.y;
                    ui_tcm_hover = -1;
                    ui_tcm_left = 0;
                    break;
                }
        }
        if (e->type != SDL_MOUSEBUTTONDOWN || e->button.button != SDL_BUTTON_LEFT) {
            if (is)
                is->force_refresh = 1;
            return 1;
        }
        for (i = 0; i < ui_tg_nhit; i++) {          /* v110b5: the sliders come before corners and dividers */
            int slot = ui_tg_hit[i].slot, kind = SDL_PointInRect(&p, &ui_tg_ctl[i].seek) ? 4 :
                                                 SDL_PointInRect(&p, &ui_tg_ctl[i].vol) ? 5 : 0;

            if (slot < 0 || !kind)
                continue;
            ui_tg_drag.kind = kind;
            ui_tg_drag.slot = slot;
            if (kind == 4)
                ui_tg_seek_to(ui_tabs[slot].is, &ui_tg_ctl[i].seek, p.x);
            else
                ui_tg_vol_to(ui_tabs[slot].is, &ui_tg_ctl[i].vol, p.x);
            return 1;
        }
        {                                           /* v110b2""")

# ---- the tab menu, opened on a tile: two more rows
edit("menu rows",
"""    if (ui_tab_pip_show(t))
        id[n++] = 0;""",
"""    if (ui_tcm_y) {                             /* v110b5: opened on a tile: 5 open the tab, 6 play or pause */
        id[n++] = 5;
        if (t->is)
            id[n++] = 6;
    }
    if (ui_tab_pip_show(t))
        id[n++] = 0;""")
edit("menu labels",
"""    case 2:  return "New tab";
    case 3:  return "Close tab";""",
"""    case 2:  return "New tab";
    case 5:  return "Open tab";
    case 6:  return t->is && t->is->paused ? "Play" : "Pause";
    case 3:  return "Close tab";""")
edit("menu groups",
"""    return id <= 1 ? 0 : id == 2 ? 1 : 2;""",
"""    return id <= 1 || id >= 5 ? 0 : id == 2 ? 1 : 2;""")
edit("menu icons",
"""        ui_icon(ic, x0, cy, 20, 245""",
"""        if (id[i] == 5)                         /* v110b5 */
            ic = UI_IC_VIDEO;
        if (id[i] == 6)
            ic = t->is && t->is->paused ? UI_IC_T_PLAY : UI_IC_T_PAUSE;
        ui_icon(ic, x0, cy, 20, 245""")
edit("menu actions",
"""    switch (id) {
    case 0:
        ui_pip_toggle_tab(t);""",
"""    switch (id) {
    case 5:
        ui_tg_close();
        ui_tab_request((int)(t - ui_tabs));
        break;
    case 6:
        if (t->is)
            toggle_pause(t->is);
        break;
    case 0:
        ui_pip_toggle_tab(t);""")
edit("menu place",
"""    r.y = UI_TB_H + 4;
    return r;
}

static int ui_tcm_row_at""",
"""    r.y = UI_TB_H + 4;
    if (ui_tcm_y && cur_tab->window) {          /* v110b5: at the mouse, kept inside the window */
        int ww, wh;

        SDL_GetWindowSize(cur_tab->window, &ww, &wh);
        r.y = av_clip(ui_tcm_y, UI_TB_H + 4, FFMAX(wh - r.h - 6, UI_TB_H + 4));
    }
    return r;
}

static int ui_tcm_row_at""")
edit("tab strip menu stays put",
"""            ui_tcm_pos = ti;
            ui_tcm_x = x - 20;""",
"""            ui_tcm_pos = ti;
            ui_tcm_y = 0;                       /* v110b5 */
            ui_tcm_x = x - 20;""")

if failed:
    print("FAILED: %d edit(s); nothing was written." % failed)
    sys.exit(1)
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("applied %d, already there %d, of %d edits" % (done, skipped, done + skipped))
