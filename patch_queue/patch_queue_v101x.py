#!/usr/bin/env python3
# v101x: the previous, play, pause, next and queue buttons on the music screen are drawn with the smooth icon set (the one
# shuffle and repeat already use) instead of plain rectangles and triangles, whose slanted edges showed steps. The four new
# transport icons are made for reuse (the control bar and the bar editor chips can use them later).
# Run from ~/build/ffmpeg-6.1.1, on top of v101w.
import sys

P = "fftools/ffplay.c"
s = open(P, encoding="utf-8", errors="surrogateescape").read()

if "v101x: previous, next, play and pause" in s:
    sys.exit("Already applied")


def sub(old, new, label):
    """Replace one exact piece of text (must occur exactly once)."""
    global s
    if s.count(old) != 1:
        sys.exit("FAILED (%s): anchor found %d times (is v101w applied?), nothing written" % (label, s.count(old)))
    s = s.replace(old, new)
    print("ok:", label)


# 1. four new icon ids
sub("       UI_IC_SHUFFLE, UI_IC_REPEAT, UI_IC_REPEAT1,          /* v101s */\n       UI_IC_N };\n",
    "       UI_IC_SHUFFLE, UI_IC_REPEAT, UI_IC_REPEAT1,          /* v101s */\n"
    "       UI_IC_T_PREV, UI_IC_T_NEXT, UI_IC_T_PLAY, UI_IC_T_PAUSE,     /* v101x: previous, next, play, pause (solid) */\n"
    "       UI_IC_N };\n",
    "icon ids")

# 2. a helper for a solid box (thin lines one under the other, like ic_tri_fill)
sub("static void ui_icon_build(int id)\n{\n",
    r"""/* v101x: a solid box, made of thin lines one under the other (the drawing has no fill, only strokes). Like every stroke it grows
   by the stroke's half width on each side, with soft rounded corners. */
static void ic_box_fill(float x0, float y0, float x1, float y1)
{
    float y;

    for (y = y0; y < y1; y += 0.7f)
        ic_seg(x0, y, x1, y);
    ic_seg(x0, y1, x1, y1);
}

static void ui_icon_build(int id)
{
""",
    "box helper")

# 3. the four icons (the numbers are the 24 x 24 grid, before the stroke's 0.88 growth)
sub("    case UI_IC_QUEUE:\n",
    r"""    case UI_IC_T_PREV:                          /* v101x: previous: a bar and a triangle pointing left */
        ic_box_fill(4.4f, 6, 5.6f, 18);
        ic_tri_fill(19.2f, 6, 9.2f, 12, 19.2f, 18);
        break;
    case UI_IC_T_NEXT:                          /* v101x: next: the mirror of previous */
        ic_box_fill(18.4f, 6, 19.6f, 18);
        ic_tri_fill(4.8f, 6, 14.8f, 12, 4.8f, 18);
        break;
    case UI_IC_T_PLAY:                          /* v101x: play: a triangle pointing right, a little right of the middle (it looks centred) */
        ic_tri_fill(6.4f, 4.6f, 19.4f, 12, 6.4f, 19.4f);
        break;
    case UI_IC_T_PAUSE:                         /* v101x: pause: two bars */
        ic_box_fill(6.2f, 5, 8.6f, 19);
        ic_box_fill(15.4f, 5, 17.8f, 19);
        break;
    case UI_IC_QUEUE:
""",
    "icon shapes")

# 4. the music screen's size variables
sub("        int cgap, bw_hit, prev_x, next_x, shuf_x, rep_x, queue_x, isz;   /* v101s: sharp shuffle, repeat */\n",
    "        int cgap, bw_hit, prev_x, next_x, shuf_x, rep_x, queue_x, isz, tsz, psz;   /* v101s: sharp shuffle, repeat; v101x: transport */\n",
    "size variables")
sub("        isz = av_clip((int)(22 * k + 0.5), 14, 64);     /* the icons scale with the window like the other glyphs */\n",
    "        isz = av_clip((int)(22 * k + 0.5), 14, 64);     /* the icons scale with the window like the other glyphs */\n"
    "        tsz = av_clip((int)(30 * k + 0.5), 14, 64);     /* v101x: previous and next */\n"
    "        psz = av_clip((int)(34 * k + 0.5), 14, 64);     /* v101x: play and pause, a little larger */\n",
    "size values")

# 5. the glyphs: previous, play / pause, next
sub("""        ui_ms_box(prev_x - (int)(9 * k), by - 9 * k, 3, 18 * k, 255);
        ui_ms_tri(prev_x + (int)(9 * k), by, prev_x - (int)(6 * k), 9 * k);

        if (is->paused) {
            ui_ms_tri(mid_x - (int)(7 * k), by, mid_x + (int)(11 * k), 12 * k);
        } else {
            ui_ms_box(mid_x - (int)(9 * k), by - 11 * k, 6 * k, 22 * k, 255);
            ui_ms_box(mid_x + (int)(3 * k), by - 11 * k, 6 * k, 22 * k, 255);
        }

        ui_ms_tri(next_x - (int)(8 * k), by, next_x + (int)(7 * k), 9 * k);
        ui_ms_box(next_x + (int)(7 * k), by - 9 * k, 3, 18 * k, 255);
""",
    """        /* v101x: previous, play / pause and next, with the smooth icons (white, as before) */
        ui_icon(UI_IC_T_PREV, prev_x - tsz / 2, by, tsz, 255, 255, 255, 255);
        ui_icon(is->paused ? UI_IC_T_PLAY : UI_IC_T_PAUSE, mid_x - psz / 2, by, psz, 255, 255, 255, 255);
        ui_icon(UI_IC_T_NEXT, next_x - tsz / 2, by, tsz, 255, 255, 255, 255);
""",
    "previous, play, next")

# 6. the queue button
sub("""        for (i = 0; i < 3; i++)
            ui_ms_box(queue_x - (int)(10 * k), by - 7 * k + i * 7 * k, (i < 2 ? 20 : 12) * k, 2, 255);
""",
    "        ui_icon(UI_IC_QUEUE, queue_x - isz / 2, by, isz, 255, 255, 255, 255);     /* v101x: the list icon of the menus */\n",
    "queue")

# 7. the old plain-shape helpers are not used any more
sub("""static void ui_ms_box(int x, int y, int w, int h, int a)
{
    SDL_Rect r = { x, y, w, h };
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, a);
    SDL_RenderFillRect(renderer, &r);
}

static void ui_ms_tri(int bx, int cy, int tx, int h)  /* upright base at bx, point at tx */
{
    SDL_Vertex v[3] = { { { bx, cy - h }, { 255, 255, 255, 255 } }, { { tx, cy }, { 255, 255, 255, 255 } },
                        { { bx, cy + h }, { 255, 255, 255, 255 } } };
    SDL_RenderGeometry(renderer, NULL, v, 3, NULL, 0);
}

""",
    "/* v101x: previous, next, play and pause are icons now (UI_IC_T_*); the plain box and triangle helpers are gone */\n\n",
    "old helpers")

open(P, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("v101x applied")
