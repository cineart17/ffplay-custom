#!/usr/bin/env python3
"""v110j: the tab grid tiles itself again when a resized tile is let go.
Run inside ~/build/ffmpeg-6.1.1. Safe to run twice."""
import sys

PATH = 'fftools/ffplay.c'
src = open(PATH, encoding='utf-8', errors='surrogateescape').read()
done = failed = 0

def edit(old, new, name):
    """Replace one exact piece of text; skip it if it is already in place."""
    global src, done, failed
    if new in src:
        print('already  ', name)
    elif src.count(old) == 1:
        src = src.replace(old, new)
        done += 1
        print('ok       ', name)
    else:
        failed += 1
        print('FAILED   ', name, '(found %d times)' % src.count(old))

# --- one screen can now start at any tab of the tree table
edit("""static int ui_tg_one_screen(const UiTgTrees *t, int n, double W, double H, UiTgRect *out, double *fill_out, UiTgSplit *s)
{
    const UiTgCell *c = &t->c[0][n];""",
"""static int ui_tg_one_screen(const UiTgTrees *t, int from, int n, double W, double H, UiTgRect *out, double *fill_out,
                            UiTgSplit *s)          /* v110j: n tiles starting at 'from' */
{
    const UiTgCell *c = &t->c[from][from + n];""", 'one screen: start tab')

edit("""        UiTgLine l = ui_tg_solve(t, 0, n, i, first, &count);""",
"""        UiTgLine l = ui_tg_solve(t, from, from + n, i, first, &count);""", 'one screen: sizing')

edit("""    ui_tg_solve(t, 0, n, at, first, &ncut);     /* again, for the chosen tree's cuts */
    ui_tg_cuts(t, 0, n, at, s);""",
"""    ui_tg_solve(t, from, from + n, at, first, &ncut);   /* again, for the chosen tree's cuts */
    ui_tg_cuts(t, from, from + n, at, s);
    for (i = 0; i < s->ncut; i++) {             /* v110j: count from this run's first tile */
        s->c[i].i -= from;
        s->c[i].j -= from;
        s->c[i].k -= from;
    }""", 'one screen: cuts')

edit("""        if (!ui_tg_one_screen(t, k, W, H, tmp, &fill, sp))""",
"""        if (!ui_tg_one_screen(t, 0, k, W, H, tmp, &fill, sp))""", 'layout: try k tiles')

edit("""    ui_tg_one_screen(t, page, W, H, out, &fill, sp);""",
"""    ui_tg_one_screen(t, 0, page, W, H, out, &fill, sp);""", 'layout: chosen page')

# --- the scrolling part becomes its own function, so both layouts use it
edit("""static int ui_tg_layout(const double *ratio, int n, double W, double H, int dir, UiTgRect *out, int *first,
                        UiTgSplit *sp, const UiTgSplit *lock)      /* lock = the cuts to keep, or NULL */
{
    UiTgTrees *t = NULL;""",
"""/* v110j: put the tiles after the first 'page' (already in out) past the window; returns 1 = down, 2 = right */
static int ui_tg_overflow(const double *ratio, int n, int page, double W, double H, int dir, UiTgRect *out)
{
    UiTgRect down[UI_TG_MAX], across[UI_TG_MAX];
    double rest[UI_TG_MAX], turned[UI_TG_MAX], med[UI_TG_MAX], area_d = 0, area_a = 0, end_d = 0, end_a = 0;
    int i, m = n - page, used = dir;

    if (m <= 0)
        return 0;
    for (i = 0; i < m; i++) {
        rest[i] = ratio[page + i] > 0 ? ratio[page + i] : UI_TG_FLEX_ROW;
        turned[i] = 1 / rest[i];
    }
    for (i = 0; i < page; i++)
        med[i] = out[i].h;
    qsort(med, page, sizeof(*med), ui_tg_dblcmp);
    ui_tg_rows(rest, m, W, FFMAX(UI_TG_MIN_SHORT, med[page / 2]), H + UI_TG_GAP, down, 0);
    for (i = 0; i < page; i++)
        med[i] = out[i].w;
    qsort(med, page, sizeof(*med), ui_tg_dblcmp);
    /* columns are rows with x and y swapped and every ratio turned over */
    ui_tg_rows(turned, m, H, FFMAX(UI_TG_MIN_SHORT, med[page / 2]), W + UI_TG_GAP, across, 1);
    for (i = 0; i < m; i++) {
        across[i] = (UiTgRect){ across[i].y, across[i].x, across[i].h, across[i].w };
        area_d += down[i].w * down[i].h;
        area_a += across[i].w * across[i].h;
        end_d = FFMAX(end_d, down[i].y + down[i].h);
        end_a = FFMAX(end_a, across[i].x + across[i].w);
    }
    if (!used)
        used = area_d / (W * (end_d - H)) >= area_a / (H * (end_a - W)) - 0.01 ? 1 : 2;
    for (i = 0; i < m; i++)
        out[page + i] = used == 1 ? down[i] : across[i];
    return used;
}

static int ui_tg_layout(const double *ratio, int n, double W, double H, int dir, UiTgRect *out, int *first,
                        UiTgSplit *sp, const UiTgSplit *lock)      /* lock = the cuts to keep, or NULL */
{
    UiTgTrees *t = NULL;""", 'overflow function')

a = src.find("    *first = page;\n    if (page == n)\n        return 0;\n\n    m = n - page;")
b = src.find("    return used;\n}\n", a) if a >= 0 else -1
if a >= 0 and b >= 0:
    edit(src[a:b + len("    return used;\n}\n")],
         "    *first = page;\n    return ui_tg_overflow(ratio, n, page, W, H, dir, out);\n}\n", 'layout: use overflow')
elif "return ui_tg_overflow(ratio, n, page" in src:
    print('already   layout: use overflow')
else:
    failed += 1
    print('FAILED    layout: use overflow')

edit("""    UiTgRect tmp[UI_TG_MAX], down[UI_TG_MAX], across[UI_TG_MAX];
    double rest[UI_TG_MAX], turned[UI_TG_MAX], med[UI_TG_MAX], fill, area_d = 0, area_a = 0, end_d = 0, end_a = 0;
    int i, j, k, m, page = 1, used;""",
"""    UiTgRect tmp[UI_TG_MAX];
    double fill;
    int i, j, k, page = 1;""", 'layout: unused variables')

# --- the settle step itself
edit("""/* the tile edges under the mouse (1 left, 2 right, 4 top, 8 bottom);""",
"""#define UI_TG_COST      0.25            /* v110j: fill given up per 100% the resized tile is changed */

/* v110j: exactly tiles from..from+k-1 in a box; returns 0 if one would be too small */
static int ui_tg_fit(const UiTgTrees *t, const double *ratio, int from, int k,
                     double x, double y, double w, double h, UiTgRect *out)
{
    UiTgSplit sp;
    double fill;
    int i;

    if (!k)
        return 1;
    if (w < 1 || h < 1)
        return 0;
    ui_tg_rat = ratio + from;
    if (!ui_tg_one_screen(t, from, k, w, h, out, &fill, &sp))
        return 0;
    for (i = 0; i < k; i++) {
        out[i].x += x;
        out[i].y += y;
    }
    return 1;
}

/* v110j: tile p was resized and let go. Tile the others around all of its free sides, let it give way a
   little to close holes, and send what does not fit comfortably past the window.
   Same as settle() in tile_layout.py. Returns 0 none, 1 scrolls down, 2 scrolls right. */
static int ui_tg_settle(const double *ratio, int n, int p, double W, double H, int dir, UiTgRect *out)
{
    static const double scales[] = { 1.0, 0.96, 1.04, 0.92, 1.08, 1.12 };
    double rest[UI_TG_MAX], shape[UI_TG_MAX], score[UI_TG_MAX], best = 0;
    UiTgRect pin[UI_TG_MAX], keep[UI_TG_MAX][UI_TG_MAX], tmp[UI_TG_MAX], shown[UI_TG_MAX];
    UiTgTrees *t;
    int at[UI_TG_MAX], i, j, m = 0, s, cut, q, k, pick = 0, used;

    for (i = 0; i < n; i++)
        if (i != p) {
            at[m] = i;
            rest[m++] = ratio[i];
        }
    if (!m || !(t = av_mallocz(sizeof(*t))))
        return ui_tg_pinned(ratio, n, p, W, H, out);
    for (j = 1; j <= m; j++)                    /* every run of the other tiles, built once */
        for (i = j - 1; i >= 0; i--)
            ui_tg_build(t, rest, i, j);
    for (q = 0; q <= m; q++)
        score[q] = -1e9;
    ui_tg_slack = 0.95;
    for (s = 0; s < (int)FF_ARRAY_ELEMS(scales); s++) {
        double w = ui_tg_pin.w * scales[s], h = ui_tg_pin.h * scales[s], x, y, sw, bh, bx, by;

        if (ratio[p] > 0) {                     /* a video keeps its shape */
            w = FFMIN3(w, W, (H - UI_TG_LABEL) * ratio[p]);
            h = w / ratio[p] + UI_TG_LABEL;
        } else {
            w = FFMIN(w, W);
            h = FFMIN(h, H);
        }
        x = ui_tg_pin.ax ? W - w : 0;
        y = ui_tg_pin.ay ? H - h : 0;
        sw = W - w - UI_TG_GAP;                 /* what is left beside and above / below */
        bh = H - h - UI_TG_GAP;
        bx = ui_tg_pin.ax ? 0 : w + UI_TG_GAP;
        by = ui_tg_pin.ay ? 0 : h + UI_TG_GAP;
        for (cut = 0; cut < 2; cut++)
            for (q = 0; q <= m; q++)
                for (k = q; k >= 0; k--) {      /* k tiles in one free box, q - k in the other */
                    double area = w * h, sc;
                    int ok;

                    if (!cut)                   /* a full-height side strip + the space under it */
                        ok = ui_tg_fit(t, rest, 0, k, bx, 0, sw, H, tmp) &&
                             ui_tg_fit(t, rest, k, q - k, x, by, w, bh, tmp + k);
                    else                        /* a full-width strip + the space beside it */
                        ok = ui_tg_fit(t, rest, 0, k, 0, by, W, bh, tmp) &&
                             ui_tg_fit(t, rest, k, q - k, bx, y, sw, h, tmp + k);
                    if (!ok)
                        continue;
                    for (i = 0; i < q; i++)
                        area += tmp[i].w * tmp[i].h;
                    sc = area / (W * H) - UI_TG_COST * fabs(scales[s] - 1);
                    if (sc > score[q] + 1e-9) {
                        score[q] = sc;
                        pin[q] = (UiTgRect){ x, y, w, h };
                        for (i = 0; i < q; i++)
                            keep[q][i] = tmp[i];
                    }
                }
    }
    ui_tg_slack = 1.0;
    for (i = 0; i < UI_TG_MAX; i++)
        for (j = 0; j <= UI_TG_MAX; j++)
            av_free(t->c[i][j].v);
    av_free(t);

    for (q = 0; q <= m; q++)                    /* more tiles on screen only if they fill as well */
        if (score[q] > -1e8 && (q + 1 <= UI_TG_PAGE_MIN || score[q] > best + UI_TG_BETTER || score[q] >= UI_TG_FULL)) {
            pick = q;
            best = score[q];
        }
    shown[0] = pin[pick];                       /* the resized tile first, then the rest in tab order */
    shape[0] = ratio[p];
    for (i = 0; i < pick; i++)
        shown[i + 1] = keep[pick][i];
    for (i = 0; i < m; i++)
        shape[i + 1] = rest[i];
    used = ui_tg_overflow(shape, n, pick + 1, W, H, dir, shown);
    out[p] = shown[0];
    for (i = 0; i < m; i++)
        out[at[i]] = shown[i + 1];
    ui_tg_rat = ratio;
    return used;
}

/* the tile edges under the mouse (1 left, 2 right, 4 top, 8 bottom);""", 'settle function')

# --- live preview while held, settle once let go
edit("""            ui_tg_last.used = ui_tg_pinned(ratio, n, i, area.w, area.h, ui_tg_last.out);""",
"""            ui_tg_last.used = ui_tg_drag.kind == 2 && ui_tg_drag.moved      /* v110j */
                ? ui_tg_pinned(ratio, n, i, area.w, area.h, ui_tg_last.out)
                : ui_tg_settle(ratio, n, i, area.w, area.h, dir, ui_tg_last.out);""", 'preview or settle')

edit("""                int slot = ui_tg_drag.slot, click = ui_tg_drag.kind == 1 && !ui_tg_drag.moved;

                ui_tg_drag_end();""",
"""                int slot = ui_tg_drag.slot, click = ui_tg_drag.kind == 1 && !ui_tg_drag.moved;

                if (ui_tg_drag.kind == 2 && ui_tg_drag.moved) {     /* v110j: let go of an edge: tile again */
                    ui_tg_dirty = 1;
                    ui_tg_scroll = 0;       /* the resized tile is on the first screen */
                }
                ui_tg_drag_end();""", 'release')

src = src.replace("static int ui_tg_dblcmp_unused_marker;\n\n", "")

# ui_tg_overflow sorts with ui_tg_dblcmp, so that helper must come first
m = "static int ui_tg_dblcmp(const void *a, const void *b)\n"
i, j = src.find(m), src.find("/* v110j: put the tiles after the first 'page'")
if 0 <= j < i:
    end = src.index("\n}\n", i) + 3
    block = src[i:end]
    src = src[:i] + src[end:]
    src = src[:j] + block + "\n" + src[j:]

if failed:
    sys.exit('FAILED: %d edit(s); nothing was written' % failed)
open(PATH, 'w', encoding='utf-8', errors='surrogateescape').write(src)
print('v110j: %d edit(s) applied' % done)
