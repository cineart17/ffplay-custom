#!/usr/bin/env python3
# v101q: music screen controls redone (volume especially). Run from ~/build/ffmpeg-6.1.1, on top of v101p.
#   speaker at the far left, its volume bar grows to the RIGHT into free space (no overlap, number visible),
#   previous / play / next in the middle, queue at the far right. The bar no longer moves while it unfolds,
#   so dragging it never jumps.
import sys

P = "fftools/ffplay.c"
s = open(P, encoding="utf-8", errors="surrogateescape").read()

if "v101q: speaker at the far left" in s:
    sys.exit("Already applied")


def edit(old_start, old_end, new, label):
    """Replace everything from old_start up to and including old_end (both must be unique)."""
    global s
    if s.count(old_start) != 1 or s.count(old_end) != 1:
        sys.exit("FAILED (%s): anchors not found exactly once (is v101p applied? this replaces its block), nothing written" % label)
    a = s.index(old_start)
    b = s.index(old_end, a) + len(old_end)
    s = s[:a] + new + s[b:]
    print("ok:", label)


NEW = r'''    {   /* v101q: speaker at the far left with its volume bar growing to the right, previous / play / next in the
           middle, queue at the far right. The bar grows into the free space between the speaker and previous. */
        int mid_x = cx + side / 2;                      /* the middle of the artwork, so everything lines up under it */
        int cgap = av_clip(side / 8, 26, 56);
        int bw_hit = FFMIN(cgap, 40);
        int prev_x = mid_x - cgap;
        int next_x = mid_x + cgap;
        int queue_x = cx + side - (int)(16 * k);
        int vh = (int)(20 * k + 0.5);
        int vl_x, full_w, cur_len;

        spk = cx + (int)(16 * k);                       /* the speaker's centre */
        vl_x = spk + (int)(14 * k);                     /* the bar's left edge (with its 8 px margin): it never moves */
        full_w = prev_x - bw_hit / 2 - 6 - vl_x - 16;   /* the free space up to the previous button */
        ui_ms_vw = FFMAX(full_w, 24);

        ui_ms_bt[0] = (SDL_Rect){ prev_x - bw_hit / 2, by - 22, bw_hit, 44 };
        ui_ms_bt[1] = (SDL_Rect){ mid_x - bw_hit / 2, by - 22, bw_hit, 44 };
        ui_ms_bt[2] = (SDL_Rect){ next_x - bw_hit / 2, by - 22, bw_hit, 44 };
        ui_ms_bt[3] = (SDL_Rect){ spk - (int)(12 * k), by - 22, (int)(26 * k), 44 };
        ui_ms_bt[4] = (SDL_Rect){ queue_x - bw_hit / 2, by - 22, bw_hit, 44 };

        hov = ui_hov_x >= 0 && (ui_ms_in(&ui_ms_bt[3], ui_hov_x, ui_hov_y) ||
                                (ui_ms_u > 0.5 && ui_ms_in(&ui_ms_vl, ui_hov_x, ui_hov_y)));
        if (last_vol >= 0 && vol != last_vol)
            vol_until = now + 1200000;                  /* the volume changed (keys, wheel): show the bar for a moment */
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

        cur_len = (int)((ui_ms_vw + 16) * ui_ms_u);     /* unfolds to the right, the left edge stays put */
        ui_ms_vl = (SDL_Rect){ vl_x, by - vh / 2 - 4, cur_len, vh + 8 };
        if (ui_ms_vl.w > 16)
            ui_ms_volbar(ui_ms_vl.x + 8, by, ui_ms_vl.w - 16, ui_ms_vw, vh, vol / (double)SDL_MIX_MAXVOLUME);

        for (i = 0; i < 3; i++)
            ui_ms_box(queue_x - (int)(10 * k), by - 7 * k + i * 7 * k, (i < 2 ? 20 : 12) * k, 2, 255);
    }
'''

edit("    {   /* v101p: speaker leftmost, shuffle before previous, volume strip extends over shuffle when active */\n",
     "        for (i = 0; i < 3; i++)\n            ui_ms_box(queue_x - (int)(10 * k), by - 7 * k + i * 7 * k, (i < 2 ? 20 : 12) * k, 2, 255);\n    }\n",
     NEW, "music screen controls")

open(P, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("v101q applied")
