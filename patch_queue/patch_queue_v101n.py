#!/usr/bin/env python3
"""v101n: shorter music seek line, progress fill on waveforms, no hover times on waveforms. Run from ~/build/ffmpeg-6.1.1 (on top of v101m)."""
import sys

PATH = "fftools/ffplay.c"
MARK = "v101n: shorter music seek line"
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


patch("waveform progress fill in seek bar color",
"""        (void)frac;                             /* v101m: no position on the waveform */
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 215 * alpha / 255);
        if (round)
            ui_rr_fill(&t, bw / 2);
        else
            SDL_RenderFillRect(renderer, &t);       /* the PiP window: no cached round shapes */""",
"""        {   /* v101n: progress fill in the seek bar's colour, no position bump */
            int wr, wg, wb;

            ui_col_pick(cfg_seekc, &wr, &wg, &wb);
            if ((i + 0.5) / n <= frac)
                SDL_SetRenderDrawColor(renderer, wr, wg, wb, 240 * alpha / 255);
            else
                SDL_SetRenderDrawColor(renderer, 255, 255, 255, 195 * alpha / 255);
        }
        if (round)
            ui_rr_fill(&t, bw / 2);
        else
            SDL_RenderFillRect(renderer, &t);       /* the PiP window: no cached round shapes */""")

patch("shorter centered seek line on the music screen",
"""        SDL_Rect line = { cx, sy - 3, side, 6 };
        int clipped = SDL_RenderIsClipEnabled(renderer), sr, sg, sb, s;""",
"""        int sw = FFMAX(side * 68 / 100, 64);
        SDL_Rect line = { cx + (side - sw) / 2, sy - 3, sw, 6 };
        int clipped = SDL_RenderIsClipEnabled(renderer), sr, sg, sb, s;""")

patch("keep ui_ms_sk matched to the shorter seek line",
"""        ui_col_pick(cfg_seekc, &sr, &sg, &sb);
        ui_bar_c(&line, frac, sr, sg, sb);      /* v101m: the same as the video seek bar */
        ui_ms_sk = (SDL_Rect){ cx, sy - 10, side, 20 };""",
"""        ui_ms_sk = (SDL_Rect){ line.x, sy - 10, line.w, 20 };
        ui_col_pick(cfg_seekc, &sr, &sg, &sb);
        ui_bar_c(&line, frac, sr, sg, sb);      /* v101m: the same as the video seek bar */""")

patch("remove hover timestamp on music screen waveform",
"""    ui_time_tip(&ui_ms_sk, ui_hov_x, ui_hov_y, dur);
    ui_time_tip(&ui_ms_wv, ui_hov_x, ui_hov_y, dur);""",
"""    ui_time_tip(&ui_ms_sk, ui_hov_x, ui_hov_y, dur);""")

patch("remove hover timestamp on queue view waveform",
"""            ui_vwave(is, q_items[q_pos], &ui_qw_r, wfrac, 4, 9, nal, 1);
            ui_time_tip(&ui_qw_r, ui_hov_x, ui_hov_y, wdur);""",
"""            ui_vwave(is, q_items[q_pos], &ui_qw_r, wfrac, 4, 9, nal, 1);""")

open(PATH, "w", encoding="utf-8").write(src)
print("Done: v101n applied")
