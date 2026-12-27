#!/usr/bin/env python3
"""v110k: every tile has its own resize grips, and neighbours give way live without overlapping.
Run inside ~/build/ffmpeg-6.1.1, on top of v110j. Safe to run twice."""
import sys

PATH = 'fftools/ffplay.c'
src = open(PATH, encoding='utf-8', errors='surrogateescape').read()
done = failed = 0

def edit(old, new, name):
    """Replace one exact piece of text; skip it if it is already in place."""
    global src, done, failed
    if (new and new in src) or (not new and old not in src):
        print('already  ', name)
    elif src.count(old) == 1:
        src = src.replace(old, new)
        done += 1
        print('ok       ', name)
    else:
        failed += 1
        print('FAILED   ', name, '(found %d times)' % src.count(old))

edit(r'''/* the tile edges under the mouse (1 left, 2 right, 4 top, 8 bottom); fills up to two tiles. Returns the cursor, 0 = none */
static int ui_tg_edge_at(int x, int y, int slot[2], int edges[2], int *count)
{
    double px = x - UI_TG_EDGE + (ui_tg_used == 2 ? ui_tg_shown : 0), py = y - UI_TG_TOP + (ui_tg_used == 1 ? ui_tg_shown : 0);
    int i, n = 0, e0 = 0;

    if (y < UI_TG_TOP || ui_tg_focus_on())
        return 0;
    for (i = 0; i < ui_tg_last.n && n < 2; i++) {
        const UiTgRect *o = &ui_tg_last.out[i];
        double l = px - o->x, r = o->x + o->w - px, t = py - o->y, b = o->y + o->h - py;
        int e = 0;

        if (ui_tg_last.slot[i] < 0 || l < -UI_TG_EDGE_OUT || r < -UI_TG_EDGE_OUT || t < -UI_TG_EDGE_OUT || b < -UI_TG_EDGE_OUT)
            continue;
        if (l <= UI_TG_EDGE_IN)
            e |= 1;
        else if (r <= UI_TG_EDGE_IN)
            e |= 2;
        if (t <= UI_TG_EDGE_IN)
            e |= 4;
        else if (b <= UI_TG_EDGE_IN)
            e |= 8;
        if (!e)
            continue;
        if (!n)
            e0 = e;
        if (slot) {
            slot[n] = ui_tg_last.slot[i];
            edges[n] = e;
        }
        n++;
    }
    if (count)
        *count = n;
    if (!n)
        return 0;
    if ((e0 & 3) && (e0 & 12))
        return e0 == 5 || e0 == 10 ? 3 : 4;
    return e0 & 3 ? 1 : 2;
}

/* the held edge has moved by dx, dy */
static void ui_tg_resize(int dx, int dy)
{
    int k = 0, i, e, horiz;
    double w, h, r = 0, mw, mh, W = ui_tg_last.w, H = ui_tg_last.h, gw, gh;
    const UiTgRect *o = NULL;

    if (!ui_tg_rz.n)
        return;
    if (ui_tg_rz.w <= 0) {                          /* first movement: of two neighbours, take the one being enlarged */
        for (i = 0; i < ui_tg_rz.n; i++) {
            e = ui_tg_rz.edges[i];
            if (((e & 2) && dx > 0) || ((e & 1) && dx < 0) || ((e & 8) && dy > 0) || ((e & 4) && dy < 0)) {
                k = i;
                break;
            }
        }
        ui_tg_rz.slot[0] = ui_tg_rz.slot[k];
        ui_tg_rz.edges[0] = ui_tg_rz.edges[k];
    }
    for (i = 0; i < ui_tg_last.n; i++)
        if (ui_tg_last.slot[i] == ui_tg_rz.slot[0]) {
            o = &ui_tg_last.out[i];
            r = ui_tg_last.ratio[i];
        }
    if (!o)
        return;
    if (ui_tg_rz.w <= 0) {
        ui_tg_rz.w = o->w;
        ui_tg_rz.h = o->h;
        ui_tg_pin.ax = o->x + o->w / 2 > W / 2;
        ui_tg_pin.ay = o->y + o->h / 2 > H / 2 && o->y + o->h <= H + 1;
    }
    e = ui_tg_rz.edges[0];
    gw = (e & 2) ? dx : (e & 1) ? -dx : 0;
    gh = (e & 8) ? dy : (e & 4) ? -dy : 0;
    w = ui_tg_rz.w + gw;
    h = ui_tg_rz.h + gh;
    ui_tg_min(r, &mw, &mh);
    if (r > 0) {                                    /* a video keeps its shape: no bars */
        horiz = (e & 3) && (!(e & 12) || fabs(gw / ui_tg_rz.w) >= fabs(gh / ui_tg_rz.h));
        if (!horiz)
            w = (h - UI_TG_LABEL) * r;
        w = FFMAX3(w, mw, (mh * 0.8 - UI_TG_LABEL) * r);
        w = FFMIN3(w, W, (H - UI_TG_LABEL) * r);
        h = w / r + UI_TG_LABEL;
    } else {
        w = av_clipd(w, mw, W);
        h = av_clipd(h, mh, H);
    }
    ui_tg_pin.on = 1;
    ui_tg_pin.slot = ui_tg_rz.slot[0];
    ui_tg_pin.w = w;
    ui_tg_pin.h = h;
    ui_tg_dirty = 1;
}

''',
r'''/* v110k: the resize grips are inside each tile, on what is seen: four edges and four corners.
   Edges: 1 left, 2 right, 4 top, 8 bottom. Returns the cursor, 0 = none */
#define UI_TG_EDGE_IN   8               /* how deep an edge's grip goes into the tile */
#define UI_TG_CORNER    16              /* and a corner's */
static int ui_tg_edge_at(int x, int y, int slot[2], int edges[2], int *count)
{
    int i, e;

    if (count)
        *count = 0;
    if (y < UI_TG_TOP || ui_tg_focus_on())
        return 0;
    for (i = 0; i < ui_tg_last.n; i++) {
        const SDL_Rect *p = &ui_tg_pics[i];
        int l = x - p->x, r = p->x + p->w - x, t = y - p->y, b = p->y + p->h + UI_TG_LABEL - y;

        if (ui_tg_last.slot[i] < 0 || p->w <= 0 || l < 0 || r < 0 || t < 0 || b < 0)
            continue;                               /* not on this tile: the gaps do nothing */
        e = 0;
        if (FFMIN(l, r) <= UI_TG_CORNER && FFMIN(t, b) <= UI_TG_CORNER)
            e = (l < r ? 1 : 2) | (t < b ? 4 : 8);
        else if (FFMIN(l, r) <= UI_TG_EDGE_IN)
            e = l < r ? 1 : 2;
        else if (FFMIN(t, b) <= UI_TG_EDGE_IN)
            e = t < b ? 4 : 8;
        if (!e)
            return 0;
        if (slot) {
            slot[0] = ui_tg_last.slot[i];
            edges[0] = e;
        }
        if (count)
            *count = 1;
        if ((e & 3) && (e & 12))
            return e == 5 || e == 10 ? 3 : 4;
        return e & 3 ? 1 : 2;
    }
    return 0;
}

#define UI_TG_RZ_W      240.0           /* a neighbour is not squeezed below this */
#define UI_TG_RZ_H      135.0
static UiTgRect ui_tg_rz_start[UI_TG_MAX];      /* the tiles as they were when the edge was taken */
static double ui_tg_want_w, ui_tg_want_h;       /* the size asked for, even past what fits */

/* do two tiles share some height? */
static int ui_tg_beside(const UiTgRect *a, const UiTgRect *b)
{
    return a->y < b->y + b->h - .5 && b->y < a->y + a->h - .5;
}

/* move the RIGHT edge of tile i by d. Tiles sharing that line move with it, tiles in the way give up room.
   Nothing can end up overlapping. Returns 0 if this is the outer edge, with nothing to move against. */
static int ui_tg_move_right(UiTgRect *t, int n, int i, double d, double max_x, double min_w)
{
    int A[UI_TG_MAX] = { 0 }, B[UI_TG_MAX] = { 0 };     /* A ends at the line, B starts after it */
    int a, b, more = 1, beyond = 0, any_b = 0;

    A[i] = 1;
    while (more) {
        more = 0;
        for (a = 0; a < n; a++)
            for (b = 0; b < n; b++) {
                double gap = t[b].x - (t[a].x + t[a].w);

                if (a == b || fabs(gap - UI_TG_GAP) > 2 || !ui_tg_beside(&t[a], &t[b]))
                    continue;
                if (A[a] && !B[b])
                    B[b] = more = 1;
                if (B[b] && !A[a])
                    A[a] = more = 1;
            }
    }
    for (b = 0; b < n; b++) {
        any_b |= B[b];
        beyond |= b != i && ui_tg_beside(&t[i], &t[b]) && t[b].x >= t[i].x + t[i].w - .5;
    }
    if (!any_b && !beyond && t[i].x + t[i].w >= max_x - 2)
        return 0;

    /* how far may the line go? */
    for (a = 0; a < n; a++) {
        double right = t[a].x + t[a].w;

        if (B[a] && d > 0)                      /* B shrinks */
            d = FFMIN(d, t[a].w - FFMIN(t[a].w, min_w));
        if (!A[a])
            continue;
        if (d < 0)                              /* A shrinks */
            d = FFMAX(d, FFMIN(t[a].w, min_w) - t[a].w);
        else
            d = FFMIN(d, FFMAX(max_x - right, 0));
        for (b = 0; d > 0 && b < n; b++)        /* a tile further along, in the way */
            if (!A[b] && !B[b] && ui_tg_beside(&t[a], &t[b]) && t[b].x >= right - .5)
                d = FFMIN(d, FFMAX(t[b].x + t[b].w - FFMIN(t[b].w, min_w) - UI_TG_GAP - right, 0));
    }
    for (b = 0; d < 0 && b < n; b++)            /* B grows back: a tile further back, in the way */
        for (a = 0; B[b] && a < n; a++)
            if (!A[a] && !B[a] && ui_tg_beside(&t[a], &t[b]) && t[a].x + t[a].w <= t[b].x + .5)
                d = FFMAX(d, FFMIN(t[a].x + FFMIN(t[a].w, min_w) + UI_TG_GAP - t[b].x, 0));

    for (a = 0; a < n; a++) {
        if (A[a])
            t[a].w += d;
        if (B[a]) {
            t[a].x += d;
            t[a].w -= d;
        }
    }
    for (a = 0; a < n; a++)                     /* push whatever is now in the way */
        for (b = 0; b < n; b++) {
            double edge;

            if (A[b] || B[b] || !ui_tg_beside(&t[a], &t[b]))
                continue;
            if (A[a] && d > 0 && t[b].x >= t[a].x + t[a].w - d - .5) {
                edge = t[a].x + t[a].w + UI_TG_GAP;
                if (t[b].x < edge) {
                    t[b].w -= edge - t[b].x;
                    t[b].x = edge;
                }
            }
            if (B[a] && d < 0 && t[b].x + t[b].w <= t[a].x - d + .5)
                t[b].w = FFMIN(t[b].w, t[a].x - UI_TG_GAP - t[b].x);
        }
    return 1;
}

/* flip the tiles so that any edge can be moved as a right edge: bit 1 = swap x and y, bit 2 = mirror */
static void ui_tg_flip(UiTgRect *t, int n, int how, int back)
{
    int i, k;

    for (i = 0; i < n; i++)
        for (k = 0; k < 2; k++) {
            int step = back ? 1 - k : k;

            if (step == 0 && (how & 1))
                t[i] = (UiTgRect){ t[i].y, t[i].x, t[i].h, t[i].w };
            if (step == 1 && (how & 2))
                t[i].x = -(t[i].x + t[i].w);
        }
}

/* one edge of tile i moves outwards by d (negative = inwards). bw, bh = the grid's size */
static void ui_tg_move_edge(UiTgRect *t, int n, int i, int edge, double d, double bw, double bh)
{
    int how = (edge & 12 ? 1 : 0) | (edge & 5 ? 2 : 0);     /* top and bottom swap; left and top mirror */
    double max_x = (how & 2) ? 0 : (how & 1) ? bh : bw;
    double min_w = (how & 1) ? UI_TG_RZ_H : UI_TG_RZ_W;

    ui_tg_flip(t, n, how, 0);
    if (ui_tg_move_right(t, n, i, d, max_x, min_w))
        ui_tg_flip(t, n, how, 1);
    else {                                      /* the window's edge: resize from the other side instead */
        ui_tg_flip(t, n, how, 1);
        how ^= 2;
        max_x = (how & 2) ? 0 : (how & 1) ? bh : bw;
        ui_tg_flip(t, n, how, 0);
        ui_tg_move_right(t, n, i, d, max_x, min_w);
        ui_tg_flip(t, n, how, 1);
    }
}

/* the held edge has moved by dx, dy: always worked out from where the drag began */
static void ui_tg_resize(int dx, int dy)
{
    int i, n = ui_tg_last.n, e;
    double bw = ui_tg_last.w, bh = ui_tg_last.h, gw, gh;

    if (!ui_tg_rz.n)
        return;
    for (i = 0; i < n && ui_tg_last.slot[i] != ui_tg_rz.slot[0]; i++)
        ;
    if (i == n)
        return;
    for (e = 0; e < n; e++) {                   /* rows or columns past the window make the grid longer */
        bw = FFMAX(bw, ui_tg_rz_start[e].x + ui_tg_rz_start[e].w);
        bh = FFMAX(bh, ui_tg_rz_start[e].y + ui_tg_rz_start[e].h);
    }
    e = ui_tg_rz.edges[0];
    gw = (e & 2) ? dx : (e & 1) ? -dx : 0;
    gh = (e & 8) ? dy : (e & 4) ? -dy : 0;
    ui_tg_want_w = ui_tg_rz_start[i].w + gw;
    ui_tg_want_h = ui_tg_rz_start[i].h + gh;
    memcpy(ui_tg_last.out, ui_tg_rz_start, n * sizeof(*ui_tg_rz_start));
    if (e & 3)
        ui_tg_move_edge(ui_tg_last.out, n, i, e & 3, gw, bw, bh);
    if (e & 12)
        ui_tg_move_edge(ui_tg_last.out, n, i, e & 12, gh, bw, bh);
}

/* how much of the window the pictures really cover, each keeping its shape */
static double ui_tg_covered(const UiTgRect *t, const double *ratio, int n, double W, double H)
{
    double area = 0;
    int i;

    for (i = 0; i < n; i++) {
        double w = FFMIN(t[i].x + t[i].w, W) - t[i].x, h = FFMIN(t[i].y + t[i].h, H) - t[i].y;

        if (w <= 0 || h <= UI_TG_LABEL)
            continue;
        if (ratio[i] > 0) {
            double pw = FFMIN(w, (h - UI_TG_LABEL) * ratio[i]);

            area += pw * (pw / ratio[i] + UI_TG_LABEL);
        } else
            area += w * h;
    }
    return area / (W * H);
}

/* the edge was let go. Keep what was made, unless tiling again fills clearly more,
   or the tile was pulled further than its neighbours could give way (they then scroll). */
static void ui_tg_release(void)
{
    UiTgRect tiled[UI_TG_MAX], *o;
    double r, W = ui_tg_last.w, H = ui_tg_last.h, w, h;
    int i, n = ui_tg_last.n, used, blocked;

    for (i = 0; i < n && ui_tg_last.slot[i] != ui_tg_rz.slot[0]; i++)
        ;
    if (i == n)
        return;
    o = &ui_tg_last.out[i];
    r = ui_tg_last.ratio[i];
    blocked = ui_tg_want_w > o->w + 40 || ui_tg_want_h > o->h + 40;
    w = blocked ? FFMAX(ui_tg_want_w, o->w) : o->w;
    h = blocked ? FFMAX(ui_tg_want_h, o->h) : o->h;
    if (r > 0 && fabs(h - ui_tg_rz_start[i].h) > fabs(w - ui_tg_rz_start[i].w))
        w = FFMAX((h - UI_TG_LABEL) * r, 1);    /* mostly pulled up or down: the height decides */
    ui_tg_pin.on = 1;                           /* remembered for a window change or a new tab */
    ui_tg_pin.slot = ui_tg_rz.slot[0];
    ui_tg_pin.w = w;
    ui_tg_pin.h = h;
    ui_tg_pin.ax = o->x + o->w / 2 > W / 2;
    ui_tg_pin.ay = o->y + o->h / 2 > H / 2 && o->y + o->h <= H + 1;
    used = ui_tg_settle(ui_tg_last.ratio, n, i, W, H, ui_tg_last.dir, tiled);
    if (blocked || ui_tg_covered(tiled, ui_tg_last.ratio, n, W, H) >
                   ui_tg_covered(ui_tg_last.out, ui_tg_last.ratio, n, W, H) + 0.08) {
        memcpy(ui_tg_last.out, tiled, n * sizeof(*tiled));
        ui_tg_last.used = used;
        ui_tg_scroll = 0;
    }
}

''', 'grips, live resize, release')

edit(r'''#define UI_TG_EDGE_IN   8
#define UI_TG_EDGE_OUT  6
''',
r'''''', 'old grip sizes')

edit(r'''            ui_tg_last.used = ui_tg_drag.kind == 2 && ui_tg_drag.moved      /* v110j */
                ? ui_tg_pinned(ratio, n, i, area.w, area.h, ui_tg_last.out)
                : ui_tg_settle(ratio, n, i, area.w, area.h, dir, ui_tg_last.out);
''',
r'''            ui_tg_drag_end();                   /* v110k: the tiles changed under a held edge */
            ui_tg_last.used = ui_tg_settle(ratio, n, i, area.w, area.h, dir, ui_tg_last.out);
''', 'settle')

edit(r'''                if (ui_tg_drag.kind == 2 && ui_tg_drag.moved) {     /* v110j: let go of an edge: tile again */
                    ui_tg_dirty = 1;
                    ui_tg_scroll = 0;       /* the resized tile is on the first screen */
                }
''',
r'''                if (ui_tg_drag.kind == 2 && ui_tg_drag.moved)       /* v110k */
                    ui_tg_release();
''', 'release')

edit(r'''        if (ui_tg_drag.kind == 2 && slot[i] == ui_tg_rz.slot[0]) {     /* the held tile follows at once, the rest ease */''',
r'''        if (ui_tg_drag.kind == 2 && ui_tg_drag.moved) {     /* v110k: every tile follows at once, so none overlap */''', 'no easing while resizing')

edit(r'''                ui_tg_drag.x0 = p.x;
                ui_tg_drag.y0 = p.y;
            }
        } else if (p.y >= UI_TG_TOP) {''',
r'''                ui_tg_drag.x0 = p.x;
                ui_tg_drag.y0 = p.y;
                memcpy(ui_tg_rz_start, ui_tg_last.out, sizeof(ui_tg_rz_start));     /* v110k */
            }
        } else if (p.y >= UI_TG_TOP) {''', 'remember the start')

if failed:
    sys.exit('FAILED: %d edit(s); nothing was written' % failed)
open(PATH, 'w', encoding='utf-8', errors='surrogateescape').write(src)
print('v110k: %d edit(s) applied' % done)
