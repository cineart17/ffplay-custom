#!/usr/bin/env python3
"""v110b2: no "New tab" card in the tab grid; resize from tile corners. Run in ~/build/ffmpeg-6.1.1 (needs v110b1)."""
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(path, encoding="utf-8").read()
if "ui_tg_corner_at" in src:
    sys.exit("v110b2 is already applied; nothing changed.")
if "UI_TG_AUTO_EDGE" not in src:
    sys.exit("This needs v110b1 first; nothing changed.")
done, bad = 0, []

def edit(old, new, count=1):
    global src, done
    n = src.count(old)
    if n != count:
        bad.append("expected %d, found %d: %s" % (count, n, old.strip()[:80]))
        return
    src = src.replace(old, new)
    done += 1

# 1. no card: the + of the tab strip opens a new tab
edit("plus = ui_ntabs < UI_TG_MAX,", "plus = 0 /* v110b2: the tab strip's + does it */,")

# 2. corners
edit("""static struct { int kind, moved, slot, cut, x0, y0, dx, dy; int64_t swapped; } ui_tg_drag;   /* kind 1 = tile, 2 = divider */
""", """static struct { int kind, moved, slot, cut, x0, y0, dx, dy; int64_t swapped;
                int c[2], cur; double line[2]; } ui_tg_drag;    /* kind 1 = tile, 2 = divider, 3 = corner */
static SDL_Rect ui_tg_pics[UI_TG_MAX];          /* v110b2: where each tile's picture is, by place */
#define UI_TG_CORNER_OUT 12             /* the grip around a corner: this far outside */
#define UI_TG_CORNER_IN  5              /* and this far inside (the close and speaker buttons start after it) */
""")
edit("""static void ui_tg_reorder(int slot, int onto)""", """/* v110b2: the corner of a tile or of its picture under the mouse. c[0] = the upright cut on that side, c[1] = the flat one
   (-1 = the window's edge). Returns the cursor, 0 = no corner; *place = the tile */
static int ui_tg_corner_at(int x, int y, int c[2], double line[2], int *place)
{
    double sx = ui_tg_used == 2 ? ui_tg_shown : 0, sy = ui_tg_used == 1 ? ui_tg_shown : 0;
    int i, k, corner, pass;

    if (y < UI_TG_TOP)
        return 0;
    for (i = 0; i < ui_tg_last.first && i < ui_tg_last.n; i++) {
        const UiTgRect *o = &ui_tg_last.out[i];
        SDL_Rect tile = { UI_TG_EDGE + (int)(o->x - sx), UI_TG_TOP + (int)(o->y - sy), (int)o->w, (int)o->h };

        for (pass = 0; pass < 2; pass++) {
            const SDL_Rect *r = pass ? &tile : &ui_tg_pics[i];

            for (corner = 0; r->w > 0 && corner < 4; corner++) {
                int right = corner & 1, low = corner >> 1;
                int ox = right ? x - (r->x + r->w) : r->x - x, oy = low ? y - (r->y + r->h) : r->y - y;   /* outwards */
                double ex = right ? o->x + o->w + UI_TG_GAP / 2 : o->x - UI_TG_GAP / 2;
                double ey = low ? o->y + o->h + UI_TG_GAP / 2 : o->y - UI_TG_GAP / 2;

                if (ox > UI_TG_CORNER_OUT || ox < -UI_TG_CORNER_IN || oy > UI_TG_CORNER_OUT || oy < -UI_TG_CORNER_IN)
                    continue;
                c[0] = c[1] = -1;
                for (k = 0; k < ui_tg_last.split.ncut; k++) {
                    const UiTgCut *q = &ui_tg_last.split.c[k];
                    double at = q->side ? q->area.x + q->area.w * q->f : q->area.y + q->area.h * q->f;
                    int inside = o->x + o->w / 2 > q->area.x && o->x + o->w / 2 < q->area.x + q->area.w &&
                                 o->y + o->h / 2 > q->area.y && o->y + o->h / 2 < q->area.y + q->area.h;

                    if (inside && fabs(at - (q->side ? ex : ey)) < 1.5) {
                        c[q->side ? 0 : 1] = k;
                        line[q->side ? 0 : 1] = at;
                    }
                }
                if (c[0] < 0 && c[1] < 0)
                    continue;
                if (place)
                    *place = i;
                return c[0] >= 0 && c[1] >= 0 ? (right == low ? 3 : 4) : c[0] >= 0 ? 1 : 2;
            }
        }
    }
    return 0;
}

static void ui_tg_lock_now(void)                /* from here on the cuts are the person's */
{
    if (ui_tg_lock.on)
        return;
    ui_tg_lock.s = ui_tg_last.split;
    ui_tg_lock.n = ui_tg_last.n;
    memcpy(ui_tg_lock.slot, ui_tg_last.slot, sizeof(ui_tg_lock.slot));
    ui_tg_lock.on = 1;
}

static void ui_tg_reorder(int slot, int onto)""")
edit("""        if (ui_tg_drag.kind == 2)
            ui_tg_drag_end();""", """        if (ui_tg_drag.kind >= 2)
            ui_tg_drag_end();""")
edit("""        ui_tg_cur = c >= 0 && c < ui_tg_last.split.ncut ? ui_tg_last.split.c[c].side ? 1 : 2 : 0;
""", """        ui_tg_cur = c >= 0 && c < ui_tg_last.split.ncut ? ui_tg_last.split.c[c].side ? 1 : 2 : 0;
        if (ui_tg_drag.kind == 3)                   /* v110b2: corners win over the plain divider */
            ui_tg_cur = ui_tg_drag.cur;
        else if (!ui_tg_drag.kind && SDL_GetMouseFocus() == cur_tab->window) {
            int cc[2], k;
            double line[2];

            if ((k = ui_tg_corner_at(m.x, m.y, cc, line, NULL)))
                ui_tg_cur = k;
        }
""")
edit("""        if (ui_tg_drag.kind == 2) {                 /* a dragged divider""",
     """        if (ui_tg_drag.kind >= 2) {                 /* a dragged divider""")
edit("""        if (SDL_HasIntersection(&tile, &area))      /* tiles scrolled away keep playing, they are just not drawn */
            ui_tg_tile(slot[i], &tile, m);
""", """        ui_tg_pics[i] = (SDL_Rect){ 0, 0, 0, 0 };
        if (SDL_HasIntersection(&tile, &area)) {    /* tiles scrolled away keep playing, they are just not drawn */
            int before = ui_tg_nhit;

            ui_tg_tile(slot[i], &tile, m);
            if (ui_tg_nhit > before)
                ui_tg_pics[i] = ui_tg_hit[before].pic;
        }
""")

# 3. the mouse
edit("""                if (ui_tg_drag.moved && ui_tg_drag.kind == 2 && ui_tg_drag.cut < ui_tg_last.split.ncut) {""", """                if (ui_tg_drag.moved && ui_tg_drag.kind == 3) {       /* v110b2: a corner moves both its cuts */
                    int k;

                    ui_tg_lock_now();
                    for (k = 0; k < 2; k++) {
                        int n = ui_tg_drag.c[k];
                        const UiTgCut *c;
                        double at;

                        if (n < 0 || n >= ui_tg_lock.s.ncut)
                            continue;
                        c = &ui_tg_lock.s.c[n];
                        at = ui_tg_drag.line[k] + (k ? p.y - ui_tg_drag.y0 : p.x - ui_tg_drag.x0);
                        ui_tg_cut_to(&ui_tg_lock.s, n, k ? (at - c->area.y) / FFMAX(c->area.h, 1)
                                                          : (at - c->area.x) / FFMAX(c->area.w, 1), ui_tg_last.w, ui_tg_last.h);
                    }
                    ui_tg_dirty = 1;
                } else if (ui_tg_drag.moved && ui_tg_drag.kind == 2 && ui_tg_drag.cut < ui_tg_last.split.ncut) {""")
edit("""                    if (!ui_tg_lock.on) {
                        ui_tg_lock.s = ui_tg_last.split;
                        ui_tg_lock.n = ui_tg_last.n;
                        memcpy(ui_tg_lock.slot, ui_tg_last.slot, sizeof(ui_tg_lock.slot));
                        ui_tg_lock.on = 1;
                    }
""", """                    ui_tg_lock_now();
""")
edit("""click = ui_tg_drag.kind == 1 && !ui_tg_drag.moved;""",
     """click = (ui_tg_drag.kind == 1 || ui_tg_drag.kind == 3) && !ui_tg_drag.moved;""")
edit("""        if (SDL_PointInRect(&p, &ui_tg_dir_r)) {
            cfg_grid_scroll""", """        {                                           /* v110b2: a corner? (the close and speaker buttons come first) */
            int c[2], place = 0, k, button = 0;
            double line[2];

            for (i = 0; i < ui_tg_nhit; i++)
                button |= SDL_PointInRect(&p, &ui_tg_hit[i].x) || SDL_PointInRect(&p, &ui_tg_hit[i].spk);
            if (!button && (k = ui_tg_corner_at(p.x, p.y, c, line, &place))) {
                ui_tg_drag.kind = 3;
                ui_tg_drag.cur = k;
                memcpy(ui_tg_drag.c, c, sizeof(c));
                memcpy(ui_tg_drag.line, line, sizeof(line));
                ui_tg_drag.x0 = p.x;
                ui_tg_drag.y0 = p.y;
                ui_tg_drag.slot = ui_tg_last.slot[place];
                return 1;
            }
        }
        if (SDL_PointInRect(&p, &ui_tg_dir_r)) {
            cfg_grid_scroll""")

if bad:
    sys.exit("Nothing changed. Failed edits:\n  " + "\n  ".join(bad))
open(path, "w", encoding="utf-8").write(src)
print("v110b2 applied: %d edits" % done)
