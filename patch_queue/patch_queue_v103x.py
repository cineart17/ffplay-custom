#!/usr/bin/env python3
# v103x: the option sliders are bars cut into segments, one for each option; only the chosen segment is lit.
# Needs v103w. Run from ~/build/ffmpeg-6.1.1
import sys

P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
edits = 0

if "UI_SEG_GAP" in s:
    sys.exit("Already applied: v103x")
if "UI_DOT_H" not in s:
    sys.exit("FAILED (nothing written): v103w is not applied")


def edit(name, old, new):
    global s, edits
    n = s.count(old)
    if n != 1:
        sys.exit("FAILED (nothing written): %s: expected 1 match, found %d" % (name, n))
    s = s.replace(old, new)
    edits += 1


# the new drawing: replace the whole of ui_dots()
start = "#define UI_DOT_R 4 "
end = "/* Which Preferences rows are dot cards:"
if s.count(start) != 1 or s.count(end) != 1:
    sys.exit("FAILED (nothing written): drawing: not found")
a = s.index(start)
b = s.index(end)
s = s[:a] + """#define UI_SEG_H 10             /* v103x: height of a segment */
#define UI_SEG_GAP 4            /* v103x: space between segments */

/* A bar from x0 to x1 cut into n equal segments; segment sel has the accent colour */
static void ui_dots(int x0, int x1, int y, int n, int sel)
{
    int i, wide = x1 - x0 + UI_SEG_GAP;         /* n segments and n - 1 gaps fill x0 to x1 */

    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    for (i = 0; i < n; i++) {
        int left = x0 + i * wide / n, right = x0 + (i + 1) * wide / n - UI_SEG_GAP;
        SDL_Rect d = { left, y - UI_SEG_H / 2, FFMAX(right - left, 2), UI_SEG_H };

        if (i == sel)
            SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255),
                                   av_clip(cfg_bar_b + 60, 0, 255), 255);
        else
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 40);
        ui_rr_fill(&d, (int)(3 * ui_round_k() + 0.5));
    }
}

""" + s[b:]
edits += 1

# Preferences: the bar uses the card's full width, and a click picks the segment under the mouse
edit("card width", "            ui_dots(x0 + UI_DOT_ON_R, x1 - UI_DOT_ON_R, top + 50, nd, sel);\n",
     "            ui_dots(x0, x1, top + 50, nd, sel);\n")
edit("card click", """                int x0 = view.x + ui_pr_mg + UI_DOT_ON_R, x1 = view.x + view.w - ui_pr_mg - UI_DOT_ON_R;
""", """                int x0 = view.x + ui_pr_mg, x1 = view.x + view.w - ui_pr_mg;
""")
edit("card pick", "av_clip((int)((x - x0) * (double)(nd - 1) / FFMAX(x1 - x0, 1) + 0.5), 0, nd - 1));",
     "av_clip((x - x0) * nd / FFMAX(x1 - x0, 1), 0, nd - 1));")

# Sleep timer: dragging picks the segment under the mouse too
edit("sleep drag", "        ui_qs_set_stop((int)(t * (UI_QS_N - 1) + 0.5));\n",
     "        ui_qs_set_stop(FFMIN((int)(t * UI_QS_N), UI_QS_N - 1));      /* v103x: equal segments */\n")

open(P, "w", encoding="utf-8").write(s)
print("Done: %d edits" % edits)
