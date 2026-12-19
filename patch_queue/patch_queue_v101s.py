#!/usr/bin/env python3
# v101s: sharp (antialiased) shuffle icon everywhere, scaled with the window on the music screen; a repeat button
# before the queue button on the music screen; the artwork's corners only slightly rounded.
# Run from ~/build/ffmpeg-6.1.1, on top of v101r.
import sys

P = "fftools/ffplay.c"
s = open(P, encoding="utf-8", errors="surrogateescape").read()

if "v101s: sharp shuffle" in s:
    sys.exit("Already applied")


def sub(old, new, label):
    """Replace one exact piece of text (must occur exactly once)."""
    global s
    if s.count(old) != 1:
        sys.exit("FAILED (%s): anchor found %d times (is v101r applied?), nothing written" % (label, s.count(old)))
    s = s.replace(old, new)
    print("ok:", label)


def edit(old_start, old_end, new, label):
    """Replace everything from old_start up to and including old_end (both must be unique)."""
    global s
    if s.count(old_start) != 1 or s.count(old_end) != 1:
        sys.exit("FAILED (%s): anchors not found exactly once (is v101r applied?), nothing written" % label)
    a = s.index(old_start)
    b = s.index(old_end, a) + len(old_end)
    s = s[:a] + new + s[b:]
    print("ok:", label)


# --- 1. the line-icon set gets a shuffle and a repeat (all and one): smooth edges, any size ---
sub("       UI_IC_EQ, UI_IC_SUBS, UI_IC_CLOCK, UI_IC_LYRICS,     /* v101i */\n",
    "       UI_IC_EQ, UI_IC_SUBS, UI_IC_CLOCK, UI_IC_LYRICS,     /* v101i */\n"
    "       UI_IC_SHUFFLE, UI_IC_REPEAT, UI_IC_REPEAT1,          /* v101s */\n",
    "icon ids")

sub("/* v54: a solid triangle, made of thin lines one under the other (the drawing has no fill, only strokes) */\n",
    r'''/* v101s: a smooth curve as 14 short strokes */
static void ic_bez(float x0, float y0, float x1, float y1, float x2, float y2, float x3, float y3)
{
    float px = x0, py = y0;
    int i;

    for (i = 1; i <= 14; i++) {
        float t = i / 14.0f, u = 1.0f - t;
        float x = u * u * u * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t * t * t * x3;
        float y = u * u * u * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t * t * t * y3;

        ic_seg(px, py, x, y);
        px = x;
        py = y;
    }
}

''' + "/* v54: a solid triangle, made of thin lines one under the other (the drawing has no fill, only strokes) */\n",
    "curve helper")

sub("    case UI_IC_QUEUE:\n        ic_seg(9, 7, 20, 7);\n",
    r'''    case UI_IC_SHUFFLE:                         /* v101s: two curves that cross, arrow heads on the right */
        ic_bez(2.5f, 7, 10.5f, 7, 8.5f, 17, 16.5f, 17);
        ic_bez(2.5f, 17, 10.5f, 17, 8.5f, 7, 16.5f, 7);
        ic_tri_fill(16.5f, 13.8f, 21.5f, 17, 16.5f, 20.2f);
        ic_tri_fill(16.5f, 3.8f, 21.5f, 7, 16.5f, 10.2f);
        break;
    case UI_IC_REPEAT:                          /* v101s: the loop of the other repeat buttons; REPEAT1 has the small 1 */
    case UI_IC_REPEAT1:
        ic_rrect(3.5f, 6, 17, 12, 1.5f);
        ic_tri_fill(16.2f, 3.4f, 21, 6, 16.2f, 8.6f);
        ic_tri_fill(7.8f, 15.4f, 3, 18, 7.8f, 20.6f);
        if (id == UI_IC_REPEAT1) {
            ic_seg(12.4f, 9.5f, 12.4f, 14.5f);
            ic_seg(10.9f, 10.8f, 12.4f, 9.5f);
        }
        break;
''' + "    case UI_IC_QUEUE:\n        ic_seg(9, 7, 20, 7);\n",
    "icon shapes")

# --- 2. every shuffle button (control bar, queue, transport row, music screen) now draws the smooth icon ---
edit("/* The traditional shuffle icon: two curves that cross, with arrow heads on the right */\n",
     "    ui_tri(cx + 6, cy - 5, 8, 9, 1);\n}\n",
     r'''/* v101s: sharp shuffle and repeat icons (the smooth line-icon set), size = the square they are drawn in */
static void ui_shuffle_icon_sz(int cx, int cy, int size, int r, int g, int b, int a)
{
    ui_icon(UI_IC_SHUFFLE, cx - size / 2, cy, size, r, g, b, a);
}

static void ui_repeat_icon_sz(int cx, int cy, int size, int mode, int r, int g, int b, int a)
{
    ui_icon(mode == 2 ? UI_IC_REPEAT1 : UI_IC_REPEAT, cx - size / 2, cy, size, r, g, b, a);
}

/* The traditional shuffle icon: two curves that cross, with arrow heads on the right (v101s: smooth) */
static void ui_shuffle_icon(int cx, int cy, int r, int g, int b, int a)
{
    ui_shuffle_icon_sz(cx, cy, 30, r, g, b, a);
}
''', "sharp shuffle icon")

# --- 3. music screen: shuffle scaled, repeat button before the queue button ---
sub("static SDL_Rect ui_ms_sk, ui_ms_bt[6], ui_ms_vl;     /* previous, play, next, speaker, queue, shuffle; volume line */",
    "static SDL_Rect ui_ms_sk, ui_ms_bt[7], ui_ms_vl;     /* previous, play, next, speaker, queue, shuffle, repeat; volume line */",
    "button array")

sub("    for (i = 0; i < 6; i++)\n        if (ui_ms_in(&ui_ms_bt[i], x, y))\n            break;\n    if (i == 6)\n        return 0;\n",
    "    for (i = 0; i < 7; i++)\n        if (ui_ms_in(&ui_ms_bt[i], x, y))\n            break;\n    if (i == 7)\n        return 0;\n",
    "click loop")

sub("        queue_set_shuffle(!q_shuffle);\n    } else if (i == 4) {",
    "        queue_set_shuffle(!q_shuffle);\n    } else if (i == 6) {                             /* v101s: repeat: off, all, one (as the other repeat buttons) */\n        q_repeat = (q_repeat + 1) % 3;\n    } else if (i == 4) {",
    "repeat click")

sub("        int cgap, bw_hit, prev_x, next_x, shuf_x, queue_x;\n",
    "        int cgap, bw_hit, prev_x, next_x, shuf_x, rep_x, queue_x, isz;   /* v101s: sharp shuffle, repeat */\n",
    "block variables")

sub("        cgap = FFMAX(FFMIN(cgap, (mid_x - spk - (int)(30 * k)) / 2), 18);   /* shuffle never lands on the speaker */\n",
    "        cgap = FFMAX(FFMIN(FFMIN(cgap, (mid_x - spk - (int)(30 * k)) / 2),\n"
    "                           (lx1 - (int)(10 * k) - mid_x - (int)(30 * k)) / 2), 18);   /* shuffle and repeat keep clear of the speaker and queue */\n",
    "gap limit")

sub("        shuf_x = mid_x - 2 * cgap;\n",
    "        shuf_x = mid_x - 2 * cgap;\n        rep_x = mid_x + 2 * cgap;                       /* the mirror of shuffle, just before the queue button */\n"
    "        isz = av_clip((int)(22 * k + 0.5), 14, 64);     /* the icons scale with the window like the other glyphs */\n",
    "positions")

sub("        ui_ms_bt[5] = (SDL_Rect){ shuf_x - bw_hit / 2, by - 22, bw_hit, 44 };\n",
    "        ui_ms_bt[5] = (SDL_Rect){ shuf_x - bw_hit / 2, by - 22, bw_hit, 44 };\n"
    "        ui_ms_bt[6] = (SDL_Rect){ rep_x - bw_hit / 2, by - 22, bw_hit, 44 };\n",
    "repeat hit area")

sub('''            if (q_shuffle)
                ui_shuffle_icon(shuf_x, by, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255),
                                av_clip(cfg_bar_b + 60, 0, 255), sa);
            else
                ui_shuffle_icon(shuf_x, by, 235, 235, 235, sa * (hot ? 220 : 150) / 255);
        }
''', '''            if (q_shuffle)
                ui_shuffle_icon_sz(shuf_x, by, isz, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255),
                                   av_clip(cfg_bar_b + 60, 0, 255), sa);   /* v101s: sharp shuffle, scaled */
            else
                ui_shuffle_icon_sz(shuf_x, by, isz, 235, 235, 235, sa * (hot ? 220 : 150) / 255);
        }

        {                                               /* repeat: off, all (lit), one (lit, with the small 1) */
            int hot = ui_hov_x >= 0 && ui_ms_in(&ui_ms_bt[6], ui_hov_x, ui_hov_y);

            if (q_repeat)
                ui_repeat_icon_sz(rep_x, by, isz, q_repeat, av_clip(cfg_bar_r + 60, 0, 255),
                                  av_clip(cfg_bar_g + 60, 0, 255), av_clip(cfg_bar_b + 60, 0, 255), 255);
            else
                ui_repeat_icon_sz(rep_x, by, isz, 0, 235, 235, 235, hot ? 220 : 150);
        }
''', "shuffle scaled and repeat drawn")

# --- 4. the artwork's corners: only slightly rounded (was a 18th of the side) ---
sub("        int rad = side / 18;\n", "        int rad = side / 44;                            /* v101s: only slightly rounded */\n", "artwork corners")
sub("    rad = FFMIN(box.w, box.h) / 18;\n", "    rad = FFMIN(box.w, box.h) / 44;                     /* v101s: the same slight rounding */\n", "artwork corners (view)")

open(P, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("v101s applied")
