#!/usr/bin/env python3
# v101r: music screen controls all inside the seek line's width, shuffle button (works, same icon as the other
# shuffle buttons) to the left of previous. Run from ~/build/ffmpeg-6.1.1, on top of v101q.
#   speaker at the seek line's left end, queue at its right end, shuffle / previous / play / next spaced evenly
#   between; the short volume bar unfolds to the right over the shuffle button, which fades out under it.
import sys

P = "fftools/ffplay.c"
s = open(P, encoding="utf-8", errors="surrogateescape").read()

if "v101r: everything inside the seek line" in s:
    sys.exit("Already applied")


def sub(old, new, label):
    """Replace one exact piece of text (must occur exactly once)."""
    global s
    if s.count(old) != 1:
        sys.exit("FAILED (%s): anchor found %d times (is v101q applied?), nothing written" % (label, s.count(old)))
    s = s.replace(old, new)
    print("ok:", label)


def edit(old_start, old_end, new, label):
    """Replace everything from old_start up to and including old_end (both must be unique)."""
    global s
    if s.count(old_start) != 1 or s.count(old_end) != 1:
        sys.exit("FAILED (%s): anchors not found exactly once (is v101q applied?), nothing written" % label)
    a = s.index(old_start)
    b = s.index(old_end, a) + len(old_end)
    s = s[:a] + new + s[b:]
    print("ok:", label)


NEW = r'''    {   /* v101r: everything inside the seek line's width: speaker at its left end, queue at its right end, shuffle /
           previous / play / next evenly between. The short volume bar unfolds to the right over the shuffle button. */
        int lx0 = ui_ms_sk.x, lx1 = ui_ms_sk.x + ui_ms_sk.w;     /* the seek line's two ends */
        int mid_x = lx0 + ui_ms_sk.w / 2;
        int cgap, bw_hit, prev_x, next_x, shuf_x, queue_x;
        int vh = (int)(20 * k + 0.5);
        int vl_x, cur_len, strip_end, sa;

        spk = lx0 + (int)(12 * k);                      /* the speaker's centre (its left edge sits on the line's start) */
        cgap = av_clip(ui_ms_sk.w / 8, 24, 56);
        cgap = FFMAX(FFMIN(cgap, (mid_x - spk - (int)(30 * k)) / 2), 18);   /* shuffle never lands on the speaker */
        bw_hit = FFMIN(cgap, 40);
        prev_x = mid_x - cgap;
        next_x = mid_x + cgap;
        shuf_x = mid_x - 2 * cgap;
        queue_x = lx1 - (int)(10 * k);                  /* its right edge sits on the line's end */
        vl_x = spk + (int)(14 * k);                     /* the bar's left edge (with its 8 px margin): it never moves */
        ui_ms_vw = FFMAX(FFMIN(prev_x - bw_hit / 2 - 4 - vl_x - 16, (int)(50 * k)), 24);   /* short */

        ui_ms_bt[0] = (SDL_Rect){ prev_x - bw_hit / 2, by - 22, bw_hit, 44 };
        ui_ms_bt[1] = (SDL_Rect){ mid_x - bw_hit / 2, by - 22, bw_hit, 44 };
        ui_ms_bt[2] = (SDL_Rect){ next_x - bw_hit / 2, by - 22, bw_hit, 44 };
        ui_ms_bt[3] = (SDL_Rect){ spk - (int)(12 * k), by - 22, (int)(26 * k), 44 };
        ui_ms_bt[4] = (SDL_Rect){ queue_x - bw_hit / 2, by - 22, bw_hit, 44 };
        ui_ms_bt[5] = (SDL_Rect){ shuf_x - bw_hit / 2, by - 22, bw_hit, 44 };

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

        cur_len = (int)((ui_ms_vw + 16) * ui_ms_u);     /* unfolds to the right, the left edge stays put */
        ui_ms_vl = (SDL_Rect){ vl_x, by - vh / 2 - 4, cur_len, vh + 8 };
        strip_end = ui_ms_vl.x + ui_ms_vl.w;

        /* shuffle: the same icon and colors as the control bar's shuffle button; it fades out as the volume bar
           reaches it and comes back when the bar folds away */
        sa = (int)(255 * av_clipd(1.0 - (strip_end - (shuf_x - 14 * k)) / (14.0 * k), 0.0, 1.0));
        if (sa > 0) {
            int hot = ui_hov_x >= 0 && ui_ms_in(&ui_ms_bt[5], ui_hov_x, ui_hov_y);

            if (q_shuffle)
                ui_shuffle_icon(shuf_x, by, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255),
                                av_clip(cfg_bar_b + 60, 0, 255), sa);
            else
                ui_shuffle_icon(shuf_x, by, 235, 235, 235, sa * (hot ? 220 : 150) / 255);
        }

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

        if (ui_ms_vl.w > 16)
            ui_ms_volbar(ui_ms_vl.x + 8, by, ui_ms_vl.w - 16, ui_ms_vw, vh, vol / (double)SDL_MIX_MAXVOLUME);

        for (i = 0; i < 3; i++)
            ui_ms_box(queue_x - (int)(10 * k), by - 7 * k + i * 7 * k, (i < 2 ? 20 : 12) * k, 2, 255);
    }
'''

edit("    {   /* v101q: speaker at the far left with its volume bar growing to the right, previous / play / next in the\n",
     "        for (i = 0; i < 3; i++)\n            ui_ms_box(queue_x - (int)(10 * k), by - 7 * k + i * 7 * k, (i < 2 ? 20 : 12) * k, 2, 255);\n    }\n",
     NEW, "music screen controls")

sub("static SDL_Rect ui_ms_sk, ui_ms_bt[5], ui_ms_vl;     /* previous, play, next, speaker, queue; volume line */",
    "static SDL_Rect ui_ms_sk, ui_ms_bt[6], ui_ms_vl;     /* previous, play, next, speaker, queue, shuffle; volume line */",
    "button array")

sub("    for (i = 0; i < 5; i++)\n        if (ui_ms_in(&ui_ms_bt[i], x, y))\n            break;\n    if (i == 5)\n        return 0;\n",
    "    for (i = 0; i < 6; i++)\n        if (ui_ms_in(&ui_ms_bt[i], x, y))\n            break;\n    if (i == 6)\n        return 0;\n",
    "click loop")

sub("    } else if (i == 3) {\n        is->muted = !is->muted;\n    } else if (i == 4) {                             /* the queue: the same as Tab */",
    "    } else if (i == 3) {\n        is->muted = !is->muted;\n    } else if (i == 5) {                             /* v101r: shuffle, the same call as every other shuffle button */\n        queue_set_shuffle(!q_shuffle);\n    } else if (i == 4) {                             /* the queue: the same as Tab */",
    "shuffle click")

open(P, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("v101r applied")
