#!/usr/bin/env python3
# v110b4: tab grid, 4 px gap and a fuller first screen.
# Run inside ~/build/ffmpeg-6.1.1 (it edits fftools/ffplay.c). Running it twice changes nothing.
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

edit("constants",
"""#define UI_TG_GAP       8.0
""",
"""#define UI_TG_GAP       4.0             /* v110b4: was 8 */
#define UI_TG_LABEL     20              /* the title under a tile; v110b4: the layout counts it */
""")

edit("fill target",
"""#define UI_TG_FULL      0.90
""",
"""#define UI_TG_FULL      0.98            /* v110b4: stop adding to the first screen from here */
#define UI_TG_BETTER    0.01            /* v110b4: past PAGE_MIN, a bigger screen must fill this much more */
""")

edit("old label define",
"""#define UI_TG_EDGE    6
#define UI_TG_LABEL   20                /* the title under a tile */
""",
"""#define UI_TG_EDGE    6                 /* v110b4: UI_TG_LABEL moved up, beside the gap */
""")

edit("apply uses exact gaps",
"""    double r = s->r, w = r > W / H ? W : H * r, h = r > W / H ? W / r : H;
    int i, at = 0, ok = 1;

    ui_tg_place(s, &at, 0, s->page, (W - w) / 2, (H - h) / 2, w, h, out);
""",
"""    /* v110b4: each tile sits in a cell one gap bigger; the outer half gaps hang outside the area */
    double aw = W + UI_TG_GAP, ah = H + UI_TG_GAP;
    double r = s->r, w = r > aw / ah ? aw : ah * r, h = r > aw / ah ? aw / r : ah;
    int i, at = 0, ok = 1;

    ui_tg_place(s, &at, 0, s->page, (W - w) / 2, (H - h) / 2, w, h, out);
""")

edit("fill measured on the area",
"""    *fill_out = w * h / (W * H);
    return ok;
}
""",
"""    *fill_out = (w - UI_TG_GAP) * (h - UI_TG_GAP) / (W * H);
    return ok;
}
""")

edit("exact fit",
"""/* the first n tabs on one screen; returns 1 if every tile is big enough */
""",
"""/* v110b4: a tile is its picture plus the title, and gaps are fixed pixels, so a tree's shape is not one ratio.
   Every group of tiles obeys width = a * height + b, which can be solved exactly. */
typedef struct { double a, b; } UiTgLine;

/* the line for tabs i..j-1 (tree number 'at'); keeps each cut's first part in first[], parents first */
static UiTgLine ui_tg_solve(const UiTgTrees *t, int i, int j, int at, UiTgLine *first, int *ncut)
{
    const UiTgNode *nd = &t->c[i][j].v[at];
    UiTgLine p, q, out;
    int me;

    if (j - i == 1)                             /* one tile: width = ratio * (height - title) */
        return (UiTgLine){ nd->r, -nd->r * UI_TG_LABEL };
    me = (*ncut)++;
    p = ui_tg_solve(t, i, nd->k, nd->ia, first, ncut);
    q = ui_tg_solve(t, nd->k, j, nd->ib, first, ncut);
    first[me] = p;
    if (nd->side) {                             /* side by side: the widths and one gap add up */
        out.a = p.a + q.a;
        out.b = p.b + q.b + UI_TG_GAP;
    } else {                                    /* stacked: the heights and one gap add up */
        out.a = 1 / (1 / p.a + 1 / q.a);
        out.b = out.a * (p.b / p.a + q.b / q.a - UI_TG_GAP);
    }
    return out;
}

/* turn the solved sizes into each cut's share, in the same order ui_tg_place() reads them */
static void ui_tg_shares(UiTgSplit *s, const UiTgLine *first, int *at, int i, int j, double w, double h)
{
    UiTgCut *c;
    UiTgLine p;

    if (j - i == 1)
        return;
    p = first[*at];
    c = &s->c[(*at)++];
    if (c->side) {
        double wa = p.a * h + p.b;

        c->f = (wa + UI_TG_GAP) / (w + UI_TG_GAP);
        ui_tg_shares(s, first, at, i, c->k, wa, h);
        ui_tg_shares(s, first, at, c->k, j, w - wa - UI_TG_GAP, h);
    } else {
        double ha = (w - p.b) / p.a;

        c->f = (ha + UI_TG_GAP) / (h + UI_TG_GAP);
        ui_tg_shares(s, first, at, i, c->k, w, ha);
        ui_tg_shares(s, first, at, c->k, j, w, h - ha - UI_TG_GAP);
    }
}

/* the first n tabs on one screen; returns 1 if every tile is big enough */
""")

edit("score with the exact size",
"""    double best = -1;
    int i, at = 0;

    s->page = n;
""",
"""    UiTgLine first[UI_TG_MAX];
    double best = -1, bw = 0, bh = 0;
    int i, at = 0, ncut = 0;

    s->page = n;
""")

edit("pick the tree",
"""    for (i = 0; i < c->n; i++) {
        double fill = FFMIN(c->v[i].r / (W / H), (W / H) / c->v[i].r);
        double score = fill * sqrt(FFMIN(1.0, c->v[i].ms * n / 0.5));       /* mark down tiny tiles */

        if (score > best)
            best = score, at = i;
    }
    s->r = c->v[at].r;
    ui_tg_cuts(t, 0, n, at, s);
    return ui_tg_apply(s, W, H, out, fill_out);
""",
"""    for (i = 0; i < c->n; i++) {
        int count = 0;
        UiTgLine l = ui_tg_solve(t, 0, n, i, first, &count);
        double h = FFMIN(H, (W - l.b) / l.a), w = l.a * h + l.b;
        double score = w * h / (W * H) * sqrt(FFMIN(1.0, c->v[i].ms * n / 0.5));    /* mark down tiny tiles */

        if (w > 0 && h > 0 && score > best)
            best = score, at = i, bw = w, bh = h;
    }
    if (best < 0) {
        *fill_out = 0;
        return 0;
    }
    ui_tg_solve(t, 0, n, at, first, &ncut);     /* again, for the chosen tree's cuts */
    ui_tg_cuts(t, 0, n, at, s);
    s->r = (bw + UI_TG_GAP) / (bh + UI_TG_GAP);
    ncut = 0;
    ui_tg_shares(s, first, &ncut, 0, n, bw, bh);
    return ui_tg_apply(s, W, H, out, fill_out);
""")

# rows below the first screen: the title has to be counted there too
edit("row height",
"""static double ui_tg_row_h(const double *ratio, int from, int to, double W)      /* tiles from..to-1 */
{
    double sum = 0;
    int i;

    for (i = from; i < to; i++)
        sum += ratio[i];
    return (W - UI_TG_GAP * (to - from - 1)) / sum;
}
""",
"""/* v110b4: along = ratio * across + extra. Rows: extra = -ratio * title. Columns (turned): extra = +title. */
static double ui_tg_extra(double ratio, int turned)
{
    return turned ? UI_TG_LABEL : -ratio * UI_TG_LABEL;
}

static double ui_tg_row_h(const double *ratio, int from, int to, double W, int turned)     /* tiles from..to-1 */
{
    double sum = 0, extra = 0;
    int i;

    for (i = from; i < to; i++) {
        sum += ratio[i];
        extra += ui_tg_extra(ratio[i], turned);
    }
    return (W - UI_TG_GAP * (to - from - 1) - extra) / sum;
}
""")

edit("put row",
"""static void ui_tg_put_row(const double *ratio, int from, int to, double h, double *y, UiTgRect *out)
{""",
"""static void ui_tg_put_row(const double *ratio, int from, int to, double h, double *y, UiTgRect *out, int turned)
{""")

edit("put row widths",
"""        out[i] = (UiTgRect){ x, *y, h * ratio[i], h };
        x += h * ratio[i] + UI_TG_GAP;
""",
"""        double w = h * ratio[i] + ui_tg_extra(ratio[i], turned);

        out[i] = (UiTgRect){ x, *y, w, h };
        x += w + UI_TG_GAP;
""")

a = src.find("static void ui_tg_rows(const double *ratio, int n, double W, double target")
b = src.find("static int ui_tg_dblcmp")
if a < 0 or b < a:
    failed += 1
    print("FAILED: rows function not found")
else:
    part = src[a:b]
    if "int turned)" in part:
        skipped += 1
    else:
        part = part.replace("double y, UiTgRect *out)", "double y, UiTgRect *out, int turned)")
        part = part.replace(", W)", ", W, turned)")
        part = part.replace(", &y, out)", ", &y, out, turned)")
        src = src[:a] + part + src[b:]
        done += 1

edit("rows start one gap down",
"""    ui_tg_rows(rest, m, W, FFMAX(UI_TG_MIN_SHORT, med[page / 2]), H, down);
""",
"""    ui_tg_rows(rest, m, W, FFMAX(UI_TG_MIN_SHORT, med[page / 2]), H + UI_TG_GAP, down, 0);
""")

edit("columns start one gap right",
"""    ui_tg_rows(turned, m, H, FFMAX(UI_TG_MIN_SHORT, med[page / 2]), W, across);
""",
"""    ui_tg_rows(turned, m, H, FFMAX(UI_TG_MIN_SHORT, med[page / 2]), W + UI_TG_GAP, across, 1);
""")

edit("first screen rule",
"""    int i, j, k, m, page = n, used;
""",
"""    int i, j, k, m, page = 1, used;
    double best_fill = 0;                       /* v110b4 */
""")

edit("first screen choice",
"""        if (!ui_tg_one_screen(t, k, W, H, tmp, &fill, sp)) {
            page = FFMAX(1, k - 1);
            break;
        }
        if (fill >= UI_TG_FULL && k >= UI_TG_PAGE_MIN) {
            page = k;
            break;
        }
""",
"""        if (!ui_tg_one_screen(t, k, W, H, tmp, &fill, sp))
            break;                              /* a tile got too small: keep the last good count */
        if (k <= UI_TG_PAGE_MIN || fill > best_fill + UI_TG_BETTER || fill >= UI_TG_FULL) {
            page = k;
            best_fill = fill;
        }
        if (fill >= UI_TG_FULL && k >= UI_TG_PAGE_MIN)
            break;
""")

if failed:
    print("FAILED: %d edit(s); nothing was written." % failed)
    sys.exit(1)
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("applied %d, already there %d, of %d edits" % (done, skipped, done + skipped))
