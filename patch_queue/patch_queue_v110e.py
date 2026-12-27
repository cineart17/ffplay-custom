#!/usr/bin/env python3
"""v110e: a resized tile keeps its size, the others rearrange around it as it is dragged. Needs v110d. Run from ~/build/ffmpeg-6.1.1."""
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8", errors="surrogateescape").read()


def patch(label, old, new):
    global src
    n = src.count(old)
    if n != 1:
        sys.exit("FAILED: %s (found %d times). Nothing was written." % (label, n))
    src = src.replace(old, new)
    print("ok:", label)


def save(tag):
    open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
    print("Done:", tag)

if "ui_tg_pin" in src:
    sys.exit("Already applied")
if "ui_tg_min(" not in src:
    sys.exit("FAILED: apply v110d first. Nothing was written.")


def cut(label, start, end):
    """remove from start up to (not including) end"""
    global src
    if src.count(start) != 1:
        sys.exit("FAILED: %s. Nothing was written." % label)
    a = src.index(start)
    b = src.index(end, a)
    src = src[:a] + src[b:]
    print("ok:", label)


cut("old divider limit", "/* move cut number n towards share f", "/* v110b4: a tile is its picture plus the title")
cut("old divider hit test", "static int ui_tg_cut_at(int x, int y)          /* the divider", "static void ui_tg_reorder(int slot, int onto)  /*")

patch("state", "static struct { int on, n, slot[UI_TG_MAX]; UiTgSplit s; } ui_tg_lock;            /* cuts that were dragged */\n", """static struct { int on, slot, ax, ay; double w, h; } ui_tg_pin;     /* v110e: the tile that was resized; ax, ay = right, bottom */
static struct { int n, slot[2], edges[2]; double w, h; } ui_tg_rz;  /* the tiles whose edge is held */
#define UI_TG_EDGE_IN   8
#define UI_TG_EDGE_OUT  6
""")

patch("layout and hit test", "static void ui_tg_reorder(int slot, int onto)  /*", """/* v110e: the resized tile is placed first, the others go beside it (or above or below) and then past the window */
static int ui_tg_pinned(const double *ratio, int n, int p, double W, double H, UiTgRect *out)
{
    double rest[UI_TG_MAX], mw, mh, need_w = 0, need_h = 0, pw, ph;
    UiTgRect tmp[UI_TG_MAX];
    UiTgSplit sp;
    int at[UI_TG_MAX], i, m = 0, done = 0, used = 0;

    for (i = 0; i < n; i++) {
        if (i == p)
            continue;
        at[m] = i;
        rest[m++] = ratio[i];
        ui_tg_min(ratio[i], &mw, &mh);
        need_w = FFMAX(need_w, mw);
        need_h = FFMAX(need_h, mh);
    }
    pw = FFMIN(ui_tg_pin.w, W);
    ph = FFMIN(ui_tg_pin.h, H);
    out[p] = (UiTgRect){ ui_tg_pin.ax ? W - pw : 0, ui_tg_pin.ay ? H - ph : 0, pw, ph };
    if (m) {
        double sw = W - pw - UI_TG_GAP, bh = H - ph - UI_TG_GAP, rx = 0, ry = 0, rw = 0, rh = 0;

        if (sw >= need_w)
            rx = ui_tg_pin.ax ? 0 : pw + UI_TG_GAP, rw = sw, rh = H;
        else if (bh >= need_h)
            ry = ui_tg_pin.ay ? 0 : ph + UI_TG_GAP, rw = W, rh = bh;
        if (rw > 0) {
            ui_tg_layout(rest, m, rw, rh, 1, tmp, &done, &sp, NULL);
            for (i = 0; i < done; i++) {
                out[at[i]] = tmp[i];
                out[at[i]].x += rx;
                out[at[i]].y += ry;
            }
        }
        if (done < m) {
            double turn[UI_TG_MAX];

            for (i = done; i < m; i++)
                turn[i - done] = rest[i] > 0 ? rest[i] : UI_TG_FLEX_ROW;
            ui_tg_rows(turn, m - done, W, FFMAX(need_h, H / 3), H + UI_TG_GAP, tmp, 0);
            for (i = done; i < m; i++)
                out[at[i]] = tmp[i - done];
        }
    }
    ui_tg_rat = ratio;
    for (i = 0; i < n; i++)
        used |= out[i].y + out[i].h > H + .5;
    return used;
}

/* the tile edges under the mouse (1 left, 2 right, 4 top, 8 bottom); fills up to two tiles. Returns the cursor, 0 = none */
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

static void ui_tg_reorder(int slot, int onto)  /*""")

patch("reorder keeps the size", "    ui_tg_lock.on = 0;                          /* a new order: fitted shapes again */\n", "")

patch("tabs changed", """    if (ui_tg_lock.on && (n != ui_tg_lock.n || memcmp(slot, ui_tg_lock.slot, n * sizeof(*slot)))) {
        ui_tg_lock.on = 0;                          /* a tab opened, closed or moved */
        ui_tg_dirty = 1;
        if (ui_tg_drag.kind >= 2)
            ui_tg_drag_end();
    }
""", """    for (i = 0; i < n && slot[i] != ui_tg_pin.slot; i++)
        ;
    if (ui_tg_pin.on && i == n) {                   /* the resized tab was closed */
        ui_tg_pin.on = 0;
        ui_tg_dirty = 1;
    }
""")

a = src.index("        ui_tg_last.used = ui_tg_layout(ratio")
b = src.index("        ui_tg_dirty = 0;", a)
src = src[:a] + """        for (i = 0; i < n && !(ui_tg_pin.on && slot[i] == ui_tg_pin.slot); i++)
            ;
        if (i < n) {
            ui_tg_last.used = ui_tg_pinned(ratio, n, i, area.w, area.h, ui_tg_last.out);
            ui_tg_last.first = n;
        } else
            ui_tg_last.used = ui_tg_layout(ratio, n, area.w, area.h, dir, ui_tg_last.out, &ui_tg_last.first,
                                           &ui_tg_last.split, NULL);
""" + src[b:]
print("ok: layout choice")

a = src.index("        int c = ui_tg_drag.kind == 2 ? ui_tg_drag.cut")
b = src.index("    snprintf(t, sizeof(t), \"Scroll: %s\"", a)
a = src.rindex("    {\n", 0, a)
src = src[:a] + """    ui_tg_cur = ui_tg_drag.kind == 2 ? ui_tg_drag.cur :
                !ui_tg_drag.kind && SDL_GetMouseFocus() == cur_tab->window ? ui_tg_edge_at(m.x, m.y, NULL, NULL, NULL) : 0;
""" + src[b:]
print("ok: cursor")

patch("follow while dragging", "        if (ui_tg_drag.kind == 2 || ui_tg_drag.kind == 3) {   /* a dragged divider: the tiles follow at once */\n",
      "        if (ui_tg_drag.kind == 2 && slot[i] == ui_tg_rz.slot[0]) {     /* the held tile follows at once, the rest ease */\n")

a = src.index("                if (ui_tg_drag.moved && ui_tg_drag.kind == 3) {")
b = src.index("            } else if (up) {\n                int slot = ui_tg_drag.slot, click", a)
src = src[:a] + """                if (ui_tg_drag.moved && ui_tg_drag.kind == 2)
                    ui_tg_resize(p.x - ui_tg_drag.x0, p.y - ui_tg_drag.y0);
""" + src[b:]
print("ok: drag")
patch("click rule", "click = (ui_tg_drag.kind == 1 || ui_tg_drag.kind == 3) && !ui_tg_drag.moved;", "click = ui_tg_drag.kind == 1 && !ui_tg_drag.moved;")

a = src.index("        {                                           /* v110b2: a corner?")
b = src.index("        if (SDL_PointInRect(&p, &ui_tg_dir_r)) {", a)
src = src[:a] + src[b:]
a = src.index("        } else if (ui_tg_cut_at(p.x, p.y) >= 0) {")
b = src.index("        } else if (p.y >= UI_TG_TOP) {", a)
src = src[:a] + """        } else if (({                               /* v110e: an edge? (the close and speaker buttons come first) */
                       int button = 0;

                       for (i = 0; i < ui_tg_nhit; i++)
                           button |= SDL_PointInRect(&p, &ui_tg_hit[i].x) || SDL_PointInRect(&p, &ui_tg_hit[i].spk);
                       !button && ui_tg_edge_at(p.x, p.y, NULL, NULL, NULL);
                   })) {
            if (e->button.clicks == 2) {            /* double click on an edge: the fitted shapes again */
                ui_tg_pin.on = 0;
                ui_tg_dirty = 1;
            } else {
                memset(&ui_tg_rz, 0, sizeof(ui_tg_rz));
                ui_tg_drag.kind = 2;
                ui_tg_drag.cur = ui_tg_edge_at(p.x, p.y, ui_tg_rz.slot, ui_tg_rz.edges, &ui_tg_rz.n);
                ui_tg_drag.slot = -1;
                ui_tg_drag.x0 = p.x;
                ui_tg_drag.y0 = p.y;
            }
""" + src[b:]
print("ok: press on an edge")

patch("declare for the pinned layout", "static double ui_tg_aw = 1e9, ui_tg_ah = 1e9;", """static int ui_tg_layout(const double *ratio, int n, double W, double H, int dir, UiTgRect *out, int *first,
                        UiTgSplit *sp, const UiTgSplit *lock);
static double ui_tg_aw = 1e9, ui_tg_ah = 1e9;""")
save("v110e")
