#!/usr/bin/env python3
"""v110d: minimum tile sizes by shape; music controls that fit. Needs v110c. Run from ~/build/ffmpeg-6.1.1."""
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

if "ui_tg_min(" in src:
    sys.exit("Already applied")
if "ui_tg_music" not in src:
    sys.exit("FAILED: apply v110c first. Nothing was written.")

patch("minimum sizes", """static int ui_tg_usable(double w, double h)
{
    return FFMAX(w, h) >= UI_TG_MIN_LONG - .5 && FFMIN(w, h) >= UI_TG_MIN_SHORT - .5;
}
""", """/* v110d: the smallest tile for each shape (ratio 0 = music). Named so that UI scale can pass them through S(n). */
#define UI_TG_WIDE_W    400.0
#define UI_TG_WIDE_H    225.0
#define UI_TG_TALL_W    225.0
#define UI_TG_TALL_H    400.0
#define UI_TG_SQUARE    300.0
#define UI_TG_MUSIC_W   420.0
#define UI_TG_MUSIC_H   260.0
static double ui_tg_aw = 1e9, ui_tg_ah = 1e9;   /* the grid's visible area */
static const double *ui_tg_rat;                 /* the shapes being laid out */

static void ui_tg_min(double r, double *w, double *h)
{
    double k;

    if (r <= 0)
        *w = UI_TG_MUSIC_W, *h = UI_TG_MUSIC_H;
    else if (r > 1.2)
        *w = UI_TG_WIDE_W, *h = UI_TG_WIDE_H;
    else if (r < 0.83)
        *w = UI_TG_TALL_W, *h = UI_TG_TALL_H;
    else
        *w = *h = UI_TG_SQUARE;
    k = FFMIN3(1.0, ui_tg_aw / *w, ui_tg_ah / *h);  /* a small window: shrink, keeping the shape */
    *w *= k;
    *h *= k;
}

static int ui_tg_usable(double r, double w, double h)
{
    double mw, mh;

    ui_tg_min(r, &mw, &mh);
    return w >= mw - .5 && h >= mh * 0.8 - .5;      /* very wide pictures are flatter than 16:9 */
}
""")
patch("fit check", "ok &= ui_tg_usable(out[i].w, out[i].h);\n    }", "ok &= ui_tg_usable(ui_tg_rat[i], out[i].w, out[i].h);\n    }")
patch("divider limit", "ok &= ui_tg_usable(now[i].w, now[i].h) ||", "ok &= ui_tg_usable(ui_tg_rat[i], now[i].w, now[i].h) ||")
patch("row minimum", """    return FFMAX(UI_TG_MIN_SHORT / FFMIN(1.0, r), UI_TG_MIN_LONG / FFMAX(1.0, r));
}""", """    /* rows: r is the shape and the answer a height. Songs take UI_TG_FLEX_ROW here. */
    double mw, mh;

    ui_tg_min(fabs(r - UI_TG_FLEX_ROW) < 1e-9 ? 0 : r, &mw, &mh);
    return FFMAX(mw / r + UI_TG_LABEL, mh * 0.8);
}

/* columns: r is the shape turned over and the answer a width */
static double ui_tg_need_w(double turned)
{
    double mw, mh;

    ui_tg_min(fabs(1 / turned - UI_TG_FLEX_ROW) < 1e-9 ? 0 : 1 / turned, &mw, &mh);
    return FFMAX(mw, (mh * 0.8 - UI_TG_LABEL) / turned);
}""")
a = src.index("static void ui_tg_rows(const double")
b = src.index("static int ui_tg_dblcmp", a)
body = src[a:b]
assert body.count("ui_tg_need(ratio[j])") == 2
src = src[:a] + body.replace("ui_tg_need(ratio[j])", "turned ? ui_tg_need_w(ratio[j]) : ui_tg_need(ratio[j])") + src[b:]
print("ok: rows and columns")
patch("layout: shapes", "    *first = 0;\n    if (n < 1 || W < 1 || H < 1)\n", "    *first = 0;\n    ui_tg_rat = ratio;\n    if (n < 1 || W < 1 || H < 1)\n")
patch("layout: area", "        ui_tg_last.used = ui_tg_layout(", "        ui_tg_aw = area.w;\n        ui_tg_ah = area.h;\n        ui_tg_last.used = ui_tg_layout(")

# ---------- controls that fit ----------
patch("control spacing", "        ui_ms_bt[0] = (SDL_Rect){ prev_x - bw_hit / 2, by - 22, bw_hit, 44 };\n", """        /* v110d: too narrow for seven buttons: shuffle and repeat go first, then volume and queue */
        few = ui_ms_sk.w < (int)(230 * k) ? (ui_ms_sk.w < (int)(170 * k) ? 2 : 1) : 0;
        if (few) {
            cgap = FFMAX(FFMIN(ui_ms_sk.w / (few == 2 ? 3 : 5), 56), (int)(36 * k));
            bw_hit = FFMIN(cgap, 40);
            prev_x = mid_x - cgap;
            next_x = mid_x + cgap;
            ui_ms_vw = FFMAX(FFMIN(prev_x - bw_hit / 2 - 4 - vl_x - 16, (int)(50 * k)), 24);
        }
        ui_ms_bt[0] = (SDL_Rect){ prev_x - bw_hit / 2, by - 22, bw_hit, 44 };
""")
patch("control flag", "        int vl_x, cur_len, strip_end, sa;\n", "        int vl_x, cur_len, strip_end, sa, few;\n")
patch("hidden click areas", "        hov = ui_hov_x >= 0 && (ui_ms_in(&ui_ms_bt[3]", """        if (few)
            ui_ms_bt[5].w = ui_ms_bt[6].w = 0;
        if (few == 2) {
            ui_ms_bt[3].w = ui_ms_bt[4].w = 0;
            ui_ms_u = 0.0;
        }

        hov = ui_hov_x >= 0 && (ui_ms_in(&ui_ms_bt[3]""")
patch("hide shuffle", "        if (sa > 0) {\n            int hot = ui_hov_x >= 0 && ui_ms_in(&ui_ms_bt[5]", "        if (sa > 0 && !few) {\n            int hot = ui_hov_x >= 0 && ui_ms_in(&ui_ms_bt[5]")
patch("hide repeat", "            if (q_repeat)\n                ui_repeat_icon_sz(rep_x", "            if (few)\n                ;\n            else if (q_repeat)\n                ui_repeat_icon_sz(rep_x")
patch("hide speaker", "        ui_vol_anim(spk, by, 1.1 * k, ui_vol_frac(vol), 255);\n\n        if (ui_ms_vl.w > 16)", "        if (few < 2)\n            ui_vol_anim(spk, by, 1.1 * k, ui_vol_frac(vol), 255);\n\n        if (few < 2 && ui_ms_vl.w > 16)")
patch("hide queue", "        ui_icon(UI_IC_QUEUE, queue_x", "        if (few < 2)\n            ui_icon(UI_IC_QUEUE, queue_x")
save("v110d")
