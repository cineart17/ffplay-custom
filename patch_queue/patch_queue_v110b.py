#!/usr/bin/env python3
"""v110b: tab grid, drag tiles to rearrange, drag the gaps to resize. Run in ~/build/ffmpeg-6.1.1 (needs v110)."""
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(path, encoding="utf-8").read()
if "v110b" in src:
    sys.exit("v110b is already applied; nothing changed.")
if "ui_vol_step_of" not in src:
    sys.exit("This needs v110 first; nothing changed.")
done, bad = 0, []

def edit(old, new, count=1):
    global src, done
    n = src.count(old)
    if n != count:
        bad.append("expected %d, found %d: %s" % (count, n, old.strip()[:80]))
        return
    src = src.replace(old, new)
    done += 1

# 1. the resize arrows (the cursor is set again after every picture, so it goes through ui_set_cursor)
edit("static int ui_tg_on;                            /* v109:",
     "static int ui_tg_cur;                           /* v110b: the grid's cursor: 0 none, 1 left-right, 2 up-down */\n"
     "static int ui_tg_on;                            /* v109:")
edit("""        which = 5;      /* v90b: over a text box: the I-beam */
""", """        which = 5;      /* v90b: over a text box: the I-beam */
    if (!which && ui_tg_cur)
        which = ui_tg_cur;      /* v110b: over a divider of the tab grid */
""")

# 2. the layout remembers its cuts, and can place from them
edit("""} UiTgTrees;

static void ui_tg_keep(""", """} UiTgTrees;
/* v110b: the cuts of the first screen, parents before children, so a dragged one can be kept */
typedef struct { short i, j, k; char side; double f; UiTgRect area; } UiTgCut;     /* f = the first part's share */
typedef struct { int page, ncut; double r; UiTgCut c[UI_TG_MAX]; } UiTgSplit;

static void ui_tg_keep(""")
edit("""static void ui_tg_place(const UiTgTrees *t, int i, int j, int at, double x, double y, double w, double h, UiTgRect *out)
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
""", """/* the chosen tree as a list of cuts. w / h is only the shape here: the shares do not depend on the size */
static void ui_tg_cuts(const UiTgTrees *t, int i, int j, int at, UiTgSplit *s)
{
    const UiTgNode *nd;
    double r, ra;

    if (j - i == 1)
        return;
    nd = &t->c[i][j].v[at];
    r = nd->r;
    ra = t->c[i][nd->k].v[nd->ia].r;
    s->c[s->ncut++] = (UiTgCut){ i, j, nd->k, nd->side, nd->side ? ra / r : r / ra };
    ui_tg_cuts(t, i, nd->k, nd->ia, s);
    ui_tg_cuts(t, nd->k, j, nd->ib, s);
}

static void ui_tg_place(UiTgSplit *s, int *at, int i, int j, double x, double y, double w, double h, UiTgRect *out)
{
    UiTgCut *c;

    if (j - i == 1) {
        out[i] = (UiTgRect){ x, y, w, h };
        return;
    }
    c = &s->c[(*at)++];
    c->area = (UiTgRect){ x, y, w, h };
    if (c->side) {
        double wa = w * c->f;

        ui_tg_place(s, at, i, c->k, x, y, wa, h, out);
        ui_tg_place(s, at, c->k, j, x + wa, y, w - wa, h, out);
    } else {
        double ha = h * c->f;

        ui_tg_place(s, at, i, c->k, x, y, w, ha, out);
        ui_tg_place(s, at, c->k, j, x, y + ha, w, h - ha, out);
    }
}

static int ui_tg_usable(double w, double h)
{
    return FFMAX(w, h) >= UI_TG_MIN_LONG - .5 && FFMIN(w, h) >= UI_TG_MIN_SHORT - .5;
}

/* put the first screen's tiles in W x H; returns 1 if every tile is big enough */
static int ui_tg_apply(UiTgSplit *s, double W, double H, UiTgRect *out, double *fill_out)
{
    double r = s->r, w = r > W / H ? W : H * r, h = r > W / H ? W / r : H;
    int i, at = 0, ok = 1;

    ui_tg_place(s, &at, 0, s->page, (W - w) / 2, (H - h) / 2, w, h, out);
    for (i = 0; i < s->page; i++) {
        out[i].x += UI_TG_GAP / 2;
        out[i].y += UI_TG_GAP / 2;
        out[i].w -= UI_TG_GAP;
        out[i].h -= UI_TG_GAP;
        ok &= ui_tg_usable(out[i].w, out[i].h);
    }
    *fill_out = w * h / (W * H);
    return ok;
}

/* move cut number n towards share f, as far as no tile gets too small (or smaller than it already is) */
static void ui_tg_cut_to(UiTgSplit *s, int n, double f, double W, double H)
{
    UiTgRect was[UI_TG_MAX], now[UI_TG_MAX];
    double good = s->c[n].f, want = av_clipd(f, 0.02, 0.98), fill;
    int i, pass, ok;

    ui_tg_apply(s, W, H, was, &fill);
    for (pass = 0; pass < 20; pass++) {
        s->c[n].f = pass ? (good + want) / 2 : want;
        ui_tg_apply(s, W, H, now, &fill);
        for (ok = 1, i = 0; i < s->page; i++)
            ok &= ui_tg_usable(now[i].w, now[i].h) || (now[i].w >= was[i].w - .01 && now[i].h >= was[i].h - .01);
        if (ok && !pass)
            return;
        if (ok)
            good = s->c[n].f;
        else
            want = s->c[n].f;
    }
    s->c[n].f = good;
}
""")
edit("""static int ui_tg_one_screen(const UiTgTrees *t, int n, double W, double H, UiTgRect *out, double *fill_out)
""", """static int ui_tg_one_screen(const UiTgTrees *t, int n, double W, double H, UiTgRect *out, double *fill_out, UiTgSplit *s)
""")
edit("""    double best = -1, r, w, h;
    int i, at = 0, ok = 1;

    if (!c->n) {""", """    double best = -1;
    int i, at = 0;

    s->page = n;
    s->ncut = 0;
    if (!c->n) {""")
a = src.find("    r = c->v[at].r;\n    w = r > W / H ? W : H * r;\n")
b = src.find("static double ui_tg_need(double r)")
if 0 <= a < b:
    edit(src[a:b], """    s->r = c->v[at].r;
    ui_tg_cuts(t, 0, n, at, s);
    return ui_tg_apply(s, W, H, out, fill_out);
}

""")
else:
    bad.append("end of ui_tg_one_screen not found")
edit("""static int ui_tg_layout(const double *ratio, int n, double W, double H, int dir, UiTgRect *out, int *first)
{
    UiTgTrees *t;""", """static int ui_tg_layout(const double *ratio, int n, double W, double H, int dir, UiTgRect *out, int *first,
                        UiTgSplit *sp, const UiTgSplit *lock)      /* lock = the cuts to keep, or NULL */
{
    UiTgTrees *t = NULL;""")
edit("""    if (n < 1 || W < 1 || H < 1 || !(t = av_mallocz(sizeof(*t))))
        return 0;
    for (k = 1; k <= n; k++) {""", """    if (n < 1 || W < 1 || H < 1)
        return 0;
    if (lock && lock->page <= n) {
        *sp = *lock;
        page = sp->page;
        ui_tg_apply(sp, W, H, out, &fill);
    } else {
    if (!(t = av_mallocz(sizeof(*t))))
        return 0;
    for (k = 1; k <= n; k++) {""")
edit("""        if (!ui_tg_one_screen(t, k, W, H, tmp, &fill)) {""", """        if (!ui_tg_one_screen(t, k, W, H, tmp, &fill, sp)) {""")
edit("""    ui_tg_one_screen(t, page, W, H, out, &fill);
""", """    ui_tg_one_screen(t, page, W, H, out, &fill, sp);
""")
edit("""    av_free(t);
    *first = page;
""", """    av_free(t);
    }
    *first = page;
""")

# 3. the view's state
edit("""static struct { int n, w, h, dir; double ratio[UI_TG_MAX]; UiTgRect out[UI_TG_MAX]; int used, first; } ui_tg_last;
""", """static struct { int n, w, h, dir; double ratio[UI_TG_MAX]; UiTgRect out[UI_TG_MAX]; int used, first;
                UiTgSplit split; int slot[UI_TG_MAX]; } ui_tg_last;
/* v110b */
#define UI_TG_SLACK   6                 /* a press becomes a drag after this many pixels */
#define UI_TG_GRIP    6                 /* half the width that takes hold of a divider */
static struct { int on, n, slot[UI_TG_MAX]; UiTgSplit s; } ui_tg_lock;            /* cuts that were dragged */
static struct { int kind, moved, slot, cut, x0, y0, dx, dy; int64_t swapped; } ui_tg_drag;   /* kind 1 = tile, 2 = divider */
static int ui_tg_dirty;

static void ui_tg_drag_end(void)
{
    memset(&ui_tg_drag, 0, sizeof(ui_tg_drag));
}

static int ui_tg_cut_at(int x, int y)          /* the divider under the mouse, -1 = none */
{
    int i;
    double px = x - UI_TG_EDGE + (ui_tg_used == 2 ? ui_tg_shown : 0), py = y - UI_TG_TOP + (ui_tg_used == 1 ? ui_tg_shown : 0);

    if (y < UI_TG_TOP)
        return -1;
    for (i = 0; i < ui_tg_last.split.ncut; i++) {
        const UiTgCut *c = &ui_tg_last.split.c[i];
        const UiTgRect *a = &c->area;
        double line = c->side ? a->x + a->w * c->f : a->y + a->h * c->f;

        if (c->side ? fabs(px - line) <= UI_TG_GRIP && py >= a->y + UI_TG_GAP && py < a->y + a->h - UI_TG_GAP
                    : fabs(py - line) <= UI_TG_GRIP && px >= a->x + UI_TG_GAP && px < a->x + a->w - UI_TG_GAP)
            return i;
    }
    return -1;
}

static void ui_tg_reorder(int slot, int onto)  /* slot takes the place of onto, the rest move over */
{
    int cp = ui_tab_pos(slot), to = ui_tab_pos(onto);

    if (cp < 0 || to < 0)
        return;
    for (; cp < to; cp++)
        ui_tab_order[cp] = ui_tab_order[cp + 1];
    for (; cp > to; cp--)
        ui_tab_order[cp] = ui_tab_order[cp - 1];
    ui_tab_order[to] = slot;
    ui_tg_lock.on = 0;                          /* a new order: fitted shapes again */
    ui_tg_dirty = 1;
}
""")
edit("""    ui_tg_on = 0;
    ui_tg_nhit = 0;
}
""", """    ui_tg_on = 0;
    ui_tg_nhit = 0;
    ui_tg_cur = 0;
    ui_tg_drag_end();
}
""")

# 4. drawing
edit("""    if (n != ui_tg_last.n || area.w != ui_tg_last.w""", """    if (ui_tg_lock.on && (n != ui_tg_lock.n || memcmp(slot, ui_tg_lock.slot, n * sizeof(*slot)))) {
        ui_tg_lock.on = 0;                          /* a tab opened, closed or moved */
        ui_tg_dirty = 1;
        if (ui_tg_drag.kind == 2)
            ui_tg_drag_end();
    }
    memcpy(ui_tg_last.slot, slot, n * sizeof(*slot));
    if (ui_tg_dirty || n != ui_tg_last.n || area.w != ui_tg_last.w""")
edit("""        ui_tg_last.used = ui_tg_layout(ratio, n, area.w, area.h, dir, ui_tg_last.out, &ui_tg_last.first);
    }
""", """        ui_tg_last.used = ui_tg_layout(ratio, n, area.w, area.h, dir, ui_tg_last.out, &ui_tg_last.first,
                                       &ui_tg_last.split, ui_tg_lock.on ? &ui_tg_lock.s : NULL);
        ui_tg_dirty = 0;
    }
""")
edit("""    SDL_GetMouseState(&m.x, &m.y);
    snprintf(t, sizeof(t), "Scroll: %s\"""", """    SDL_GetMouseState(&m.x, &m.y);
    {
        int c = ui_tg_drag.kind == 2 ? ui_tg_drag.cut : !ui_tg_drag.kind && SDL_GetMouseFocus() == cur_tab->window ?
                ui_tg_cut_at(m.x, m.y) : -1;

        ui_tg_cur = c >= 0 && c < ui_tg_last.split.ncut ? ui_tg_last.split.c[c].side ? 1 : 2 : 0;
    }
    snprintf(t, sizeof(t), "Scroll: %s\"""")
edit("""    SDL_RenderSetClipRect(renderer, &area);
    for (i = 0; i < n; i++) {
        int key""", """    if (ui_tg_cur || ui_tg_drag.moved)
        m.x = m.y = -10000;                         /* no hover while a divider or a tile has the mouse */
    SDL_RenderSetClipRect(renderer, &area);
    for (i = 0; i < n; i++) {
        int key""")
edit("""        UiTgRect q = ui_tg_anim(key, ui_tg_last.out[i], now);
        SDL_Rect tile = {""", """        UiTgRect q;
        SDL_Rect tile;

        if (ui_tg_drag.kind == 2) {                 /* a dragged divider: the tiles follow at once */
            ui_tg_an[key].from = ui_tg_an[key].to = ui_tg_an[key].now = ui_tg_last.out[i];
            ui_tg_an[key].live = 1;
        }
        q = ui_tg_anim(key, ui_tg_last.out[i], now);
        tile = (SDL_Rect){""")
edit("""        if (SDL_HasIntersection(&tile, &area))      /* tiles scrolled away keep playing, they are just not drawn */
            ui_tg_tile(slot[i], &tile, m);
    }
""", """        if (ui_tg_drag.moved && ui_tg_drag.kind == 1 && slot[i] == ui_tg_drag.slot)
            continue;                               /* drawn last, on top */
        if (SDL_HasIntersection(&tile, &area))      /* tiles scrolled away keep playing, they are just not drawn */
            ui_tg_tile(slot[i], &tile, m);
    }
    if (ui_tg_drag.moved && ui_tg_drag.kind == 1 && ui_tab_pos(ui_tg_drag.slot) >= 0) {
        int key = ui_tg_drag.slot, mx, my;
        SDL_Rect tile;
        SDL_Point off = { -10000, -10000 };

        SDL_GetMouseState(&mx, &my);
        tile = (SDL_Rect){ mx - ui_tg_drag.dx, my - ui_tg_drag.dy, (int)ui_tg_an[key].now.w, (int)ui_tg_an[key].now.h };
        ui_tg_tile(key, &tile, off);
        ui_tg_an[key].now.x = tile.x - area.x + (ui_tg_used == 2 ? ui_tg_shown : 0);     /* on release it eases from here */
        ui_tg_an[key].now.y = tile.y - area.y + (ui_tg_used == 1 ? ui_tg_shown : 0);
        ui_tg_an[key].to.w = -1;
    }
""")

# 5. the mouse: tiles open on release now
a = src.find("static int ui_tg_event(VideoState *is, SDL_Event *e)\n{")
b = src.find("static void ui_titlebar_draw(VideoState *is)\n{", a)
if a < 0 or b < 0:
    bad.append("ui_tg_event not found")
else:
    old = src[a:b]
    s0 = old.find("        if (ui_window_mouse(is, e))")
    s1 = old.find("    } else if (e->type != SDL_KEYUP && e->type != SDL_TEXTINPUT) {")
    if s0 < 0 or s1 < 0:
        bad.append("the mouse part of ui_tg_event not found")
    else:
        edit(old[s0:s1], """        if (ui_tg_drag.kind) {                      /* v110b: something is held: it gets the mouse, wherever it goes */
            int up = (e->type == SDL_MOUSEBUTTONUP && e->button.button == SDL_BUTTON_LEFT) ||
                     (e->type == SDL_MOUSEMOTION && !(e->motion.state & SDL_BUTTON_LMASK));

            if (e->type == SDL_MOUSEMOTION && !up) {
                if (FFABS(p.x - ui_tg_drag.x0) > UI_TG_SLACK || FFABS(p.y - ui_tg_drag.y0) > UI_TG_SLACK)
                    ui_tg_drag.moved = 1;
                if (ui_tg_drag.moved && ui_tg_drag.kind == 2 && ui_tg_drag.cut < ui_tg_last.split.ncut) {
                    const UiTgCut *c = &ui_tg_last.split.c[ui_tg_drag.cut];
                    double f = c->side ? (p.x - UI_TG_EDGE + (ui_tg_used == 2 ? ui_tg_shown : 0) - c->area.x) / FFMAX(c->area.w, 1)
                                       : (p.y - UI_TG_TOP + (ui_tg_used == 1 ? ui_tg_shown : 0) - c->area.y) / FFMAX(c->area.h, 1);

                    if (!ui_tg_lock.on) {
                        ui_tg_lock.s = ui_tg_last.split;
                        ui_tg_lock.n = ui_tg_last.n;
                        memcpy(ui_tg_lock.slot, ui_tg_last.slot, sizeof(ui_tg_lock.slot));
                        ui_tg_lock.on = 1;
                    }
                    ui_tg_cut_to(&ui_tg_lock.s, ui_tg_drag.cut, f, ui_tg_last.w, ui_tg_last.h);
                    ui_tg_dirty = 1;
                } else if (ui_tg_drag.moved && ui_tg_drag.kind == 1 && ui_tg_drag.slot >= 0 &&
                           av_gettime_relative() - ui_tg_drag.swapped > UI_TG_EASE) {
                    for (i = 0; i < ui_tg_nhit; i++) {
                        SDL_Rect r = ui_tg_hit[i].tile, mid = { r.x + r.w / 4, r.y + r.h / 4, r.w / 2, r.h / 2 };
                        int slot = ui_tg_hit[i].slot;

                        if (slot >= 0 && slot != ui_tg_drag.slot && SDL_PointInRect(&p, &mid)) {
                            ui_tg_reorder(ui_tg_drag.slot, slot);
                            ui_tg_drag.swapped = av_gettime_relative();
                            break;
                        }
                    }
                }
            } else if (up) {
                int slot = ui_tg_drag.slot, click = ui_tg_drag.kind == 1 && !ui_tg_drag.moved;

                ui_tg_drag_end();
                for (i = 0; click && i < ui_tg_nhit; i++)
                    if (ui_tg_hit[i].slot == slot && SDL_PointInRect(&p, &ui_tg_hit[i].tile)) {
                        ui_tg_close();
                        if (slot < 0)
                            ui_tab_new();
                        else if (ui_tab_pos(slot) >= 0)
                            ui_tab_request(slot);
                        break;
                    }
            }
            if (is)
                is->force_refresh = 1;
            return 1;
        }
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
        } else if (ui_tg_cut_at(p.x, p.y) >= 0) {
            if (e->button.clicks == 2) {            /* double click on a divider: the fitted shapes again */
                ui_tg_lock.on = 0;
                ui_tg_dirty = 1;
            } else {
                ui_tg_drag.kind = 2;
                ui_tg_drag.cut = ui_tg_cut_at(p.x, p.y);
                ui_tg_drag.x0 = p.x;
                ui_tg_drag.y0 = p.y;
            }
        } else if (p.y >= UI_TG_TOP) {
            for (i = 0; i < ui_tg_nhit; i++) {
                int slot = ui_tg_hit[i].slot;

                if (!SDL_PointInRect(&p, &ui_tg_hit[i].tile))
                    continue;
                if (slot >= 0 && SDL_PointInRect(&p, &ui_tg_hit[i].x)) {
                    int pos = ui_tab_pos(slot);

                    if (pos >= 0)
                        ui_tab_close(pos);
                    ui_tg_nhit = 0;                 /* the old places are gone until the next draw */
                } else if (slot >= 0 && SDL_PointInRect(&p, &ui_tg_hit[i].spk) && ui_tabs[slot].is) {
                    ui_tabs[slot].is->muted = !ui_tabs[slot].is->muted;
                } else {                            /* it opens on release, unless it is dragged */
                    ui_tg_drag.kind = 1;
                    ui_tg_drag.slot = slot;
                    ui_tg_drag.x0 = p.x;
                    ui_tg_drag.y0 = p.y;
                    ui_tg_drag.dx = p.x - ui_tg_hit[i].tile.x;
                    ui_tg_drag.dy = p.y - ui_tg_hit[i].tile.y;
                }
                break;
            }
        }
""")

if bad:
    sys.exit("Nothing changed. Failed edits:\n  " + "\n  ".join(bad))
open(path, "w", encoding="utf-8").write(src)
print("v110b applied: %d edits" % done)
