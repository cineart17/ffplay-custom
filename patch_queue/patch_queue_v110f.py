#!/usr/bin/env python3
"""v110f: a resized tile's neighbours use the room beside or above it; music controls appear only when they fit.
Needs v110e. Run from ~/build/ffmpeg-6.1.1."""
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


if "ui_tg_slack" in src:
    sys.exit("Already applied")
if "ui_tg_pinned" not in src:
    sys.exit("FAILED: apply v110e first. Nothing was written.")

patch("slack", "static const double *ui_tg_rat;                 /* the shapes being laid out */\n",
      "static const double *ui_tg_rat;                 /* the shapes being laid out */\n"
      "static double ui_tg_slack = 1.0;                /* v110f: below 1 beside a resized tile, so a near miss still fits */\n")
patch("width check", "return w >= mw - .5 && h >= mh * 0.8 - .5;", "return w >= mw * ui_tg_slack - .5 && h >= mh * 0.8 - .5;")

a = src.index("        double sw = W - pw - UI_TG_GAP, bh")
b = src.index("        if (done < m) {", a)
src = src[:a] + """        double sw = W - pw - UI_TG_GAP, bh = H - ph - UI_TG_GAP, best = -1;
        int side;

        /* v110f: try beside and above / below; take the one that shows more tiles, then the larger ones */
        ui_tg_slack = 0.95;
        for (side = 0; side < 2; side++) {
            double rx = 0, ry = 0, rw = W, rh = H, area = 0, score;
            int count = 0, fit = 0;

            if (side == 0)
                rx = ui_tg_pin.ax ? 0 : pw + UI_TG_GAP, rw = sw;
            else
                ry = ui_tg_pin.ay ? 0 : ph + UI_TG_GAP, rh = bh;
            if (rw < need_w * ui_tg_slack - .5 || rh < need_h * 0.8 - .5)
                continue;
            ui_tg_layout(rest, m, rw, rh, 1, tmp, &count, &sp, NULL);
            for (i = 0; i < count && ui_tg_usable(rest[i], tmp[i].w, tmp[i].h); i++, fit++)
                area += tmp[i].w * tmp[i].h;
            score = fit * 1e9 + area;
            if (fit && score > best) {
                best = score;
                done = fit;
                for (i = 0; i < fit; i++) {
                    out[at[i]] = tmp[i];
                    out[at[i]].x += rx;
                    out[at[i]].y += ry;
                }
            }
        }
        ui_tg_slack = 1.0;
""" + src[b:]
print("ok: room beside a resized tile")

patch("layout needs usable", "static int ui_tg_layout(const double *ratio, int n, double W, double H, int dir, UiTgRect *out, int *first,\n                        UiTgSplit *sp, const UiTgSplit *lock);\n",
      "static int ui_tg_layout(const double *ratio, int n, double W, double H, int dir, UiTgRect *out, int *first,\n                        UiTgSplit *sp, const UiTgSplit *lock);\nstatic int ui_tg_usable(double r, double w, double h);\n")

a = src.index("        spk = lx0 + (int)(12 * k);                      /* the speaker's centre")
b = src.index("        ui_ms_bt[0] = (SDL_Rect){ prev_x - bw_hit / 2, by - 22", a)
src = src[:a] + """        isz = av_clip((int)(22 * k + 0.5), 14, 64);     /* the icons scale with the window like the other glyphs */
        tsz = av_clip((int)(30 * k + 0.5), 14, 64);     /* v101x: previous and next */
        psz = av_clip((int)(34 * k + 0.5), 14, 64);     /* v101x: play and pause, a little larger */
        {
            /* v110f: a button is shown only if every shown icon keeps UI_MS_AIR clear pixels around it.
               Seven, then five (no shuffle and repeat), then three. The row may use the whole card. */
            int air = 6, half, c7, c5, pass, need3 = psz / 2 + tsz / 2 + air;
            int need7 = FFMAX3(need3, tsz / 2 + isz / 2 + air, isz + air);

            for (pass = 0; pass < 2; pass++) {
                if (pass) {
                    lx0 = card.x + 6;
                    lx1 = card.x + card.w - 6;
                }
                mid_x = lx0 + (lx1 - lx0) / 2;
                half = (lx1 - lx0) / 2;
                c7 = (half - (int)(22 * k) - isz / 2 - air) / 2;
                c7 = FFMIN(c7, (half - (int)(10 * k) - isz - air) / 2);
                c5 = half - FFMAX((int)(22 * k) + tsz / 2 + air, (int)(10 * k) + isz / 2 + tsz / 2 + air);
                if (c7 >= need7)
                    break;
            }
            few = c7 >= need7 ? 0 : c5 >= need3 ? 1 : 2;
            cgap = av_clip((lx1 - lx0) / (few ? 5 : 8), 24, 56);
            cgap = FFMAX(FFMIN(cgap, few == 0 ? c7 : few == 1 ? c5 : cgap), few ? need3 : need7);
        }
        spk = lx0 + (int)(12 * k);                      /* the speaker's centre */
        bw_hit = FFMIN3(cgap, 40, tsz + 8);
        prev_x = mid_x - cgap;
        next_x = mid_x + cgap;
        shuf_x = mid_x - 2 * cgap;
        rep_x = mid_x + 2 * cgap;                       /* the mirror of shuffle, just before the queue button */
        queue_x = lx1 - (int)(10 * k);                  /* its right edge sits on the row's end */
        vl_x = spk + (int)(14 * k);                     /* the bar's left edge (with its 8 px margin): it never moves */
        room = prev_x - tsz / 2 - 4 - vl_x - 16;        /* v110f: no room, no volume bar */
        ui_ms_vw = FFMAX(FFMIN(room, (int)(50 * k)), 24);
        if (room < 24 || few == 2)
            ui_ms_u = 0.0;
""" + src[b:]
print("ok: controls that fit")

patch("room flag", "        int vl_x, cur_len, strip_end, sa, few;\n", "        int vl_x, cur_len, strip_end, sa, few, room;\n")
patch("queue click area", "        ui_ms_bt[4] = (SDL_Rect){ queue_x - bw_hit / 2, by - 22, bw_hit, 44 };\n",
      "        ui_ms_bt[4] = (SDL_Rect){ queue_x - isz / 2 - 4, by - 22, isz + 8, 44 };\n")
patch("no bar without room", "want = !ui_ms_tile && now < vol_until;", "want = !ui_ms_tile && room >= 24 && few < 2 && now < vol_until;")

open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("Done: v110f")
