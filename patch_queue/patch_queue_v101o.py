#!/usr/bin/env python3
"""v101o: raise seek bar hover time, center controls on seek bar, move volume strip left. Run from ~/build/ffmpeg-6.1.1 (on top of v101n)."""
import sys

PATH = "fftools/ffplay.c"
MARK = "v101o: raise seek bar hover time"
src = open(PATH, encoding="utf-8").read()

if MARK in src:
    print("Already applied")
    sys.exit(0)


def patch(label, old, new):
    global src
    n = src.count(old)
    if n != 1:
        sys.exit("FAILED: %s (found %d times). Nothing was written." % (label, n))
    src = src.replace(old, new)
    print("ok:", label)


patch("raise hover timestamp above horizontal seek bar",
"""    tw = ui_text_width(s, 13);
    ui_label(av_clip(hx - tw / 2, r->x, r->x + FFMAX(r->w - tw, 0)),
             r->h <= 24 ? r->y - 4 : r->y - 10, s, 13, 255, 255, 255, 255);""",
"""    tw = ui_text_width(s, 13);
    ui_label(av_clip(hx - tw / 2, r->x, r->x + FFMAX(r->w - tw, 0)),
             r->h <= 24 ? r->y - 14 : r->y - 10, s, 13, 255, 255, 255, 255);     /* v101o: raise seek bar hover time */""")

patch("center play/pause on the seek line and position volume strip on the left",
"""    /* previous, play or pause, next, speaker, queue: spread out */
    for (i = 0; i < 4; i++)
        ui_ms_bt[i] = (SDL_Rect){ bx + i * gap + 18 - FFMIN(gap, 44) / 2, by - 22, FFMIN(gap, 44), 44 };
    spk = bx + 3 * gap + 14;
    hov = ui_hov_x >= 0 && (ui_ms_in(&ui_ms_bt[3], ui_hov_x, ui_hov_y) ||
                            (ui_ms_u > 0.5 && ui_ms_in(&ui_ms_vl, ui_hov_x, ui_hov_y)));
    if (last_vol >= 0 && vol != last_vol)
        vol_until = now + 1200000;
    last_vol = vol;
    if (hov || ui_ms_drag == 2)
        vol_until = now + 900000;
    want = now < vol_until;
    ui_ms_u += (want - ui_ms_u) * (1.0 - exp(-av_clipd((now - t_prev) / 1e6, 0, 0.1) * 16.0));
    if (fabs(want - ui_ms_u) < 0.01)
        ui_ms_u = want;
    t_prev = now;
    ui_ms_anim = want > 0 || ui_ms_u > 0;

    x = bx + 10;
    ui_ms_box(x, by - 9 * k, 3, 18 * k, 255);
    ui_ms_tri(x + 18 * k, by, x + 3, 9 * k);
    x += gap;
    if (is->paused) {
        ui_ms_tri(x + 2, by, x + 20 * k, 12 * k);
    } else {
        ui_ms_box(x + 2, by - 11 * k, 6 * k, 22 * k, 255);
        ui_ms_box(x + 2 + 11 * k, by - 11 * k, 6 * k, 22 * k, 255);
    }
    x += gap;
    ui_ms_tri(x, by, x + 15 * k, 9 * k);
    ui_ms_box(x + 15 * k, by - 9 * k, 3, 18 * k, 255);
    ui_vol_anim(spk, by, 1.1 * k, vol / (double)SDL_MIX_MAXVOLUME, 255);
    {
        int vh = (int)(20 * k + 0.5), vx = spk + (int)(17 * k);      /* 20 * k: the height of the speaker */

        ui_ms_vw = av_clip(card.x + card.w - 4 - vx - 16, 56, (int)(88 * k));    /* stays on the panel */
        ui_ms_vl = (SDL_Rect){ vx, by - vh / 2 - 4, (int)((ui_ms_vw + 16) * ui_ms_u), vh + 8 };
        if (ui_ms_vl.w > 16)
            ui_ms_volbar(ui_ms_vl.x + 8, by, ui_ms_vl.w - 16, ui_ms_vw, vh, vol / (double)SDL_MIX_MAXVOLUME);
    }
    x = bx + 4 * gap;
    ui_ms_bt[4] = (SDL_Rect){ x + 18 - FFMIN(gap, 44) / 2, by - 22, FFMIN(gap, 44), 44 };
    if (ui_ms_vl.w > 16 && ui_ms_vl.x + ui_ms_vl.w > ui_ms_bt[4].x)
        ui_ms_bt[4].w = 0;
    for (i = 0; ui_ms_bt[4].w && i < 3; i++)
        ui_ms_box(x + 8, by - 7 * k + i * 7 * k, (i < 2 ? 20 : 12) * k, 2, 255);""",
"""    {   /* v101o: play/pause centered on the seek bar; volume strip on the left before previous */
        int mid_x = ui_ms_sk.x + ui_ms_sk.w / 2;
        int cgap = av_clip(ui_ms_sk.w / 4, 24, 64);
        int bw_hit = FFMIN(cgap, 40);
        int prev_x = mid_x - cgap;
        int next_x = mid_x + cgap;
        int queue_x = next_x + cgap;
        int vh = (int)(20 * k + 0.5);
        int v_right = prev_x - bw_hit / 2 - 8;
        int v_left = FFMAX(ui_ms_sk.x, card.x + 12);
        int avail_v = FFMAX(v_right - v_left, 0);
        int full_w;

        spk = v_right - (int)(18 * k);
        if (spk < v_left + 12)
            spk = v_left + 12;

        ui_ms_bt[0] = (SDL_Rect){ prev_x - bw_hit / 2, by - 22, bw_hit, 44 };
        ui_ms_bt[1] = (SDL_Rect){ mid_x - bw_hit / 2, by - 22, bw_hit, 44 };
        ui_ms_bt[2] = (SDL_Rect){ next_x - bw_hit / 2, by - 22, bw_hit, 44 };
        ui_ms_bt[3] = (SDL_Rect){ spk - 4, by - 22, (int)(26 * k) + 8, 44 };
        ui_ms_bt[4] = (SDL_Rect){ queue_x - bw_hit / 2, by - 22, bw_hit, 44 };

        hov = ui_hov_x >= 0 && (ui_ms_in(&ui_ms_bt[3], ui_hov_x, ui_hov_y) ||
                                (ui_ms_u > 0.5 && ui_ms_in(&ui_ms_vl, ui_hov_x, ui_hov_y)));
        if (last_vol >= 0 && vol != last_vol)
            vol_until = now + 1200000;
        last_vol = vol;
        if (hov || ui_ms_drag == 2)
            vol_until = now + 900000;
        want = now < vol_until;
        ui_ms_u += (want - ui_ms_u) * (1.0 - exp(-av_clipd((now - t_prev) / 1e6, 0, 0.1) * 16.0));
        if (fabs(want - ui_ms_u) < 0.01)
            ui_ms_u = want;
        t_prev = now;
        ui_ms_anim = want > 0 || ui_ms_u > 0;

        ui_ms_box(prev_x - (int)(9 * k), by - 9 * k, 3, 18 * k, 255);
        ui_ms_tri(prev_x + (int)(9 * k), by, prev_x - (int)(6 * k), 9 * k);

        if (is->paused) {
            ui_ms_tri(mid_x - (int)(7 * k), by, mid_x + (int)(11 * k), 12 * k);
        } else {
            ui_ms_box(mid_x - (int)(9 * k), by - 11 * k, 6 * k, 22 * k, 255);
            ui_ms_box(mid_x + (int)(3 * k), by - 11 * k, 6 * k, 22 * k, 255);
        }

        ui_ms_tri(next_x - (int)(8 * k), by, next_x + (int)(7 * k), 9 * k);
        ui_ms_box(next_x + (int)(7 * k), by - 9 * k, 3, 18 * k, 255);

        ui_vol_anim(spk, by, 1.1 * k, vol / (double)SDL_MIX_MAXVOLUME, 255);

        full_w = av_clip(avail_v - 16, 28, (int)(64 * k));
        if (full_w < 28 && avail_v >= 24)
            full_w = avail_v - 8;
        ui_ms_vw = FFMAX(full_w, 16);
        {
            int cur_len = (int)((ui_ms_vw + 16) * ui_ms_u);
            int max_left = FFMAX(spk - 6 - cur_len, v_left);

            ui_ms_vl = (SDL_Rect){ max_left, by - vh / 2 - 4, cur_len, vh + 8 };
        }
        if (ui_ms_vl.w > 16)
            ui_ms_volbar(ui_ms_vl.x + 8, by, ui_ms_vl.w - 16, ui_ms_vw, vh, vol / (double)SDL_MIX_MAXVOLUME);

        for (i = 0; i < 3; i++)
            ui_ms_box(queue_x - (int)(10 * k), by - 7 * k + i * 7 * k, (i < 2 ? 20 : 12) * k, 2, 255);
    }""")

open(PATH, "w", encoding="utf-8").write(src)
print("Done: v101o applied")
