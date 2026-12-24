#!/usr/bin/env python3
"""v105l: rubber band bounce on the vertical scrolls.

Run from ~/build/ffmpeg-6.1.1 (needs v105k). Writes nothing if any edit fails.
"""
import sys

PATH = "fftools/ffplay.c"
MARK = "v105l"
edits = []


def patch(name, old, new):
    edits.append((name, old, new))


patch("the rubber band itself",
"""static int64_t ui_vi_until;                     /* v99b: a speaker is still moving until then */
""",
"""static int64_t ui_vi_until;                     /* v99b: a speaker is still moving until then */

/* v105l: rubber band for the vertical scrolls. A wheel step past an end stretches the content, less and less the
   further it goes, and it springs back once the hand stops. The scroll positions themselves stay inside their ends. */
enum { UI_RB_PAGE, UI_RB_PICK, UI_RB_TREE, UI_RB_MENU, UI_RB_PB, UI_RB_Q, UI_RB_TV, UI_RB_N };
#define UI_RB_ROOM   200.0      /* the stretch never gets past this (px) */
#define UI_RB_GIVE   0.45       /* how much of a step shows at first, as on the sideways slides */
#define UI_RB_SPRING 22.0       /* how briskly it comes back (bigger = quicker) */
static struct { double raw, x, v; int64_t hit, step; } ui_rb[UI_RB_N];
static double ui_rb_pg, ui_rb_pk, ui_rb_tr;     /* real positions while a page is drawn stretched; the tree's stretch */

static void ui_rb_set(int k, double raw)
{
    ui_rb[k].raw = av_clipd(raw, -500.0, 500.0);
    ui_rb[k].x = ui_rb[k].raw * UI_RB_GIVE * UI_RB_ROOM / (UI_RB_ROOM + UI_RB_GIVE * fabs(ui_rb[k].raw));
    ui_rb[k].v = 0.0;
    ui_rb[k].hit = ui_rb[k].step = av_gettime_relative();
}

/* a wheel step of d px from pos, between 0 and max: returns the new position, the rest goes into the band */
static double ui_rb_scroll(int k, double pos, double d, double max)
{
    double want, in;

    if (max <= 0.0)             /* nothing to scroll: no bounce */
        return 0.0;
    if (ui_rb[k].raw * d < 0.0) {       /* turned back while stretched: the stretch goes first */
        double r = ui_rb[k].raw + d;

        if (r * ui_rb[k].raw > 0.0) {
            ui_rb_set(k, r);
            return pos;
        }
        ui_rb_set(k, 0.0);
        d = r;
    }
    want = pos + d;
    in = av_clipd(want, 0.0, max);
    if (want != in)
        ui_rb_set(k, ui_rb[k].raw + want - in);
    return in;
}

/* how far the content is off its place now; drawing adds it to the scroll position */
static double ui_rb_get(int k)
{
    int64_t now;
    double dt, b, e;

    if (ui_rb[k].x == 0.0 && ui_rb[k].v == 0.0)
        return 0.0;
    now = av_gettime_relative();
    dt = av_clipd((now - ui_rb[k].step) / 1000000.0, 0.0, 0.05);
    ui_rb[k].step = now;
    if (now - ui_rb[k].hit > 1000000) {         /* closed in the middle of a bounce */
        ui_rb[k].raw = ui_rb[k].x = ui_rb[k].v = 0.0;
    } else if (now - ui_rb[k].hit > 90000) {    /* the hand stopped: a critically damped spring back */
        b = ui_rb[k].v + UI_RB_SPRING * ui_rb[k].x;
        e = exp(-UI_RB_SPRING * dt);
        ui_rb[k].x = (ui_rb[k].x + b * dt) * e;
        ui_rb[k].v = (ui_rb[k].v - UI_RB_SPRING * b * dt) * e;
        ui_rb[k].raw = ui_rb[k].x * UI_RB_ROOM / (UI_RB_GIVE * (UI_RB_ROOM - fabs(ui_rb[k].x)));
        if (fabs(ui_rb[k].x) < 0.6 && fabs(ui_rb[k].v) < 30.0)
            ui_rb[k].raw = ui_rb[k].x = ui_rb[k].v = 0.0;
    }
    return ui_rb[k].x;
}

static int ui_rb_busy(void)     /* keep drawing until every band is back */
{
    int64_t now = av_gettime_relative();
    int k;

    for (k = 0; k < UI_RB_N; k++)
        if (ui_rb[k].hit && now - ui_rb[k].hit < 900000)
            return 1;
    return 0;
}
""")

patch("keep drawing",
"""        if (ui_q_autoscroll() || ui_pk_busy() || ui_apl_busy())
""",
"""        if (ui_q_autoscroll() || ui_pk_busy() || ui_apl_busy() || ui_rb_busy())
""")

# Preferences page
patch("preferences wheel",
"""            ui_pg_tgt = av_clipd(ui_pg_tgt - ay * 48.0, 0.0, (double)ui_pg_max);     /* the page scrolls (a slider keeps the wheel only when the page fits) */
""",
"""            ui_pg_tgt = ui_rb_scroll(UI_RB_PAGE, ui_pg_tgt, -ay * 48.0, ui_pg_max);  /* the page scrolls (a slider keeps the wheel only when the page fits) */
""")
patch("preferences draw",
"""    ui_pg_off = av_clipd(ui_pg_off, 0.0, (double)ui_pg_max);
    ui_cp_sync();
""",
"""    ui_pg_off = av_clipd(ui_pg_off, 0.0, (double)ui_pg_max);
    ui_rb_pg = ui_pg_off;                       /* v105l: the rows are drawn stretched */
    ui_pg_off += ui_rb_get(UI_RB_PAGE);
    ui_cp_sync();
""")
patch("preferences scroll bar stays put",
"""    if (ui_pg_max > 0) {                        /* a thin scroll bar at the right edge of the page */
""",
"""    ui_pg_off = ui_rb_pg;                       /* v105l */
    if (ui_pg_max > 0) {                        /* a thin scroll bar at the right edge of the page */
""")

# File picker: folder tree and list
patch("picker wheel",
"""        if (L.side_on && ui_pk_in(&L.side, mx, my))
            ui_pk_ssc -= dy * UI_PK_TROW * 2.0;         /* the tree (clamped when it is drawn) */
""",
"""        if (L.side_on && ui_pk_in(&L.side, mx, my))
            ui_pk_ssc = ui_rb_scroll(UI_RB_TREE, ui_pk_ssc, -dy * UI_PK_TROW * 2.0,     /* v105l */
                                     ui_pk_ntn * (double)UI_PK_TROW + 12 - L.side.h);
""")
patch("list wheel",
"""            ui_pk_goal = av_clipd(base - dy * UI_PK_ROW * 2.5, 0.0, mxs);
""",
"""            ui_pk_goal = ui_rb_scroll(UI_RB_PICK, base, -dy * UI_PK_ROW * 2.5, mxs);    /* v105l */
""")
patch("tree draw",
"""        clip = L.side;
        SDL_RenderSetClipRect(renderer, &clip);
        for (i = 0; i < ui_pk_ntn; i++) {
""",
"""        clip = L.side;
        SDL_RenderSetClipRect(renderer, &clip);
        ui_rb_tr = ui_rb_get(UI_RB_TREE);           /* v105l */
        for (i = 0; i < ui_pk_ntn; i++) {
""")
patch("tree rows",
"""            int ry = L.side.y + 6 + i * UI_PK_TROW - (int)ui_pk_ssc, ix,""",
"""            int ry = L.side.y + 6 + i * UI_PK_TROW - (int)(ui_pk_ssc + ui_rb_tr), ix,""")
patch("list draw",
"""    ui_pk_thumb_begin();
    for (i = ui_pk_first_vis();""",
"""    ui_pk_thumb_begin();
    ui_rb_pk = ui_pk_sc;                        /* v105l */
    ui_pk_sc += ui_rb_get(UI_RB_PICK);
    for (i = ui_pk_first_vis();""")
patch("list draw done",
"""    if (!ui_pk_grid)
        ui_pk_nwant = 0;                        /* the list view asks for no pictures */
""",
"""    ui_pk_sc = ui_rb_pk;                        /* v105l */
    if (!ui_pk_grid)
        ui_pk_nwant = 0;                        /* the list view asks for no pictures */
""")

# Menu card
patch("menu wheel",
"""        ui_menu_scroll = av_clip(ui_menu_scroll - ev->wheel.y * 32, 0, ui_menu_max);    /* v103s: a short window */
""",
"""        ui_menu_scroll = lround(ui_rb_scroll(UI_RB_MENU, ui_menu_scroll, -ev->wheel.y * 32.0, ui_menu_max));     /* v103s: a short window */
""")
patch("menu draw",
"""    y = l->card.y + UI_CARD_PAD - ui_menu_scroll;
""",
"""    y = l->card.y + UI_CARD_PAD - ui_menu_scroll - (int)lround(ui_rb_get(UI_RB_MENU));    /* v105l */
""")

# Playback card
patch("playback wheel",
"""            ui_pb_scroll = av_clip(ui_pb_scroll - ev->wheel.y * 40, 0, ui_pb_h() + UI_CARD_HEAD - p.h);
""",
"""            ui_pb_scroll = lround(ui_rb_scroll(UI_RB_PB, ui_pb_scroll, -ev->wheel.y * 40.0, ui_pb_h() + UI_CARD_HEAD - p.h));
""")
patch("playback rows",
"""    q.y = p->y + UI_CARD_HEAD + UI_I_PAD - ui_pb_scroll;
""",
"""    q.y = p->y + UI_CARD_HEAD + UI_I_PAD - ui_pb_scroll - (int)lround(ui_rb_get(UI_RB_PB));   /* v105l */
""")

# Queue
patch("queue wheel",
"""    ui_q_scroll = av_clip(ui_q_scroll - ev->wheel.y, 0, FFMAX(q_count - ui_q_visible(wh), 0));
""",
"""    ui_q_scroll = lround(ui_rb_scroll(UI_RB_Q, ui_q_scroll * (double)UI_Q_ROW, -ev->wheel.y * (double)UI_Q_ROW,     /* v105l */
                                      (q_count - ui_q_visible(wh)) * (double)UI_Q_ROW) / UI_Q_ROW);
""")
patch("queue rows",
"""        cy = top + (int)((i + ui_q_off) * UI_Q_ROW) + UI_Q_ROW / 2;
""",
"""        cy = top + (int)((i + ui_q_off) * UI_Q_ROW - ui_rb_get(UI_RB_Q)) + UI_Q_ROW / 2;    /* v105l */
""")

# Tiled view: list view and search pages
patch("list view wheel",
"""    *vt = av_clipd(*vt - ay * 60.0, 0.0, maxs); /* a wheel up (or fingers down) goes up the page */
""",
"""    *vt = ui_rb_scroll(UI_RB_TV, *vt, -ay * 60.0, maxs);    /* a wheel up (or fingers down) goes up the page */
""")
patch("search page wheel",
"""            ui_tv_vt -= ay * 60.0;              /* a wheel up (or fingers down) goes up the page; fingers up goes down it */
""",
"""            ui_tv_vt = ui_rb_scroll(UI_RB_TV, ui_tv_vt, -ay * 60.0, ui_tv_vmax);    /* v105l */
""")
patch("search grid remembers its end",
"""        maxs = FFMAX(total - avail, 0.0);
        if (ui_tv_act != ui_tv_last_act) {""",
"""        maxs = FFMAX(total - avail, 0.0);
        ui_tv_vmax = maxs;                      /* v105l */
        if (ui_tv_act != ui_tv_last_act) {""")
patch("list view draw",
"""ctop + 6 - (int)ui_tv_lbs, &L,""",
"""ctop + 6 - (int)(ui_tv_lbs + ui_rb_get(UI_RB_TV)), &L,""")


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else PATH
    with open(path, encoding="utf-8", errors="surrogateescape") as f:
        src = f.read()
    if MARK in src:
        print("Already applied.")
        return
    if "v105k" not in src:
        sys.exit("v105k is not applied. Nothing written.")
    for name, old, new in edits:
        n = src.count(old)
        if n != 1:
            sys.exit(f"FAILED: {name} (found {n} times). Nothing written.")
        src = src.replace(old, new)
        print("ok:", name)
    # the two search pages share one line: both get the stretch
    old = "int top = ctop + (int)(topv[s] - ui_tv_vs), hy"
    n = src.count(old)
    if n != 2:
        sys.exit(f"FAILED: search page draw (found {n} times). Nothing written.")
    src = src.replace(old, "int top = ctop + (int)(topv[s] - ui_tv_vs - ui_rb_get(UI_RB_TV)), hy")
    print("ok: search page draw (2 places)")
    with open(path, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(src)
    print(f"Done: {len(edits) + 1} edits.")


if __name__ == "__main__":
    main()
