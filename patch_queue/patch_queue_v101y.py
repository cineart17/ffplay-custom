#!/usr/bin/env python3
# v101y: the previous, play, pause, next and repeat glyphs in the control bar, the queue panel's transport row, the transport
# row's repeat button and the bar editor chips are drawn with the smooth icon set (the four transport icons of v101x, and the
# repeat icon of v101s) instead of plain rectangles, triangles and thick lines, whose slanted edges showed steps.
# The old helpers nothing uses any more (ui_tri, ui_bezier) are removed so no new warnings appear.
# Run from ~/build/ffmpeg-6.1.1, on top of v101x.
import sys

P = "fftools/ffplay.c"
s = open(P, encoding="utf-8", errors="surrogateescape").read()

if "v101y: the smooth transport icons" in s:
    sys.exit("Already applied")


def sub(old, new, label):
    """Replace one exact piece of text (must occur exactly once)."""
    global s
    if s.count(old) != 1:
        sys.exit("FAILED (%s): anchor found %d times (is v101x applied?), nothing written" % (label, s.count(old)))
    s = s.replace(old, new)
    print("ok:", label)


# 1. the chips of the bar editor were drawn before the repeat icon function exists: it needs a forward declaration
sub("static void ui_tri(int x, int cy, int w, int h, int dir);\nstatic void ui_shuffle_icon(int cx, int cy, int r, int g, int b, int a);\n",
    "static void ui_repeat_icon_sz(int cx, int cy, int size, int mode, int r, int g, int b, int a);     /* v101y */\n"
    "static void ui_shuffle_icon(int cx, int cy, int r, int g, int b, int a);\n",
    "forward declaration")

# 2. the bar editor chips: previous, next, play, repeat
sub("""    case UB_PREV:
    case UB_NEXT: {
        int d = e->type == UB_PREV ? -1 : 1;

        s.x = d < 0 ? c - 7 : c + 4;
        s.y = cy - 6;
        s.w = 2;
        s.h = 12;
        SDL_RenderFillRect(renderer, &s);
        ui_tri(d < 0 ? c - 3 : c - 5, cy, 9, 12, d);
        break;
    }
    case UB_PLAY:
        ui_tri(c - 4, cy, 10, 12, 1);
        break;
""",
    """    case UB_PREV:                               /* v101y: the smooth transport icons */
        ui_icon(UI_IC_T_PREV, c - 11, cy, 22, 245, 245, 245, alpha);
        break;
    case UB_NEXT:
        ui_icon(UI_IC_T_NEXT, c - 11, cy, 22, 245, 245, 245, alpha);
        break;
    case UB_PLAY:
        ui_icon(UI_IC_T_PLAY, c - 10, cy, 20, 245, 245, 245, alpha);
        break;
""",
    "chips: previous, next, play")
sub("""    case UB_REPEAT:
        ui_q_line(c - 7, cy - 5, c + 7, cy - 5);
        ui_q_line(c - 7, cy + 5, c + 7, cy + 5);
        ui_q_line(c - 8, cy - 4, c - 8, cy + 4);
        ui_q_line(c + 8, cy - 4, c + 8, cy + 4);
        ui_tri(c + 2, cy - 5, 7, 8, 1);
        ui_tri(c - 9, cy + 5, 7, 8, -1);
        break;
""",
    """    case UB_REPEAT:
        ui_repeat_icon_sz(c, cy, 30, 0, 245, 245, 245, alpha);     /* v101y: the same size as the shuffle chip */
        break;
""",
    "chips: repeat")

# 3. the transport row of the queue panel: previous (0), play (1), pause (2), next (3)
sub("""    SDL_Rect bar;

    SDL_SetRenderDrawColor(renderer, 230, 230, 230, (int)(a * ui_fade));
    if (which == 0) {
        ui_tri(cx - 11, cy, 10, 14, -1);
        ui_tri(cx - 1, cy, 10, 14, -1);
    } else if (which == 3) {
        ui_tri(cx - 9, cy, 10, 14, 1);
        ui_tri(cx + 1, cy, 10, 14, 1);
    } else if (which == 1) {
        ui_tri(cx - 5, cy, 12, 14, 1);
    } else {
        bar.y = cy - 7;
        bar.w = 4;
        bar.h = 14;
        bar.x = cx - 6;
        SDL_RenderFillRect(renderer, &bar);
        bar.x = cx + 2;
        SDL_RenderFillRect(renderer, &bar);
    }
}
""",
    """    /* v101y: the smooth transport icons (ui_icon fades them with ui_fade itself) */
    if (which == 0)
        ui_icon(UI_IC_T_PREV, cx - 12, cy, 24, 230, 230, 230, a);
    else if (which == 3)
        ui_icon(UI_IC_T_NEXT, cx - 12, cy, 24, 230, 230, 230, a);
    else if (which == 1)
        ui_icon(UI_IC_T_PLAY, cx - 11, cy, 22, 230, 230, 230, a);
    else
        ui_icon(UI_IC_T_PAUSE, cx - 11, cy, 22, 230, 230, 230, a);
}
""",
    "queue transport row")

# 4. the repeat button of the transport row
sub("""    if (q_repeat)
        SDL_SetRenderDrawColor(renderer, vr, vg, vb, 255);
    else
        SDL_SetRenderDrawColor(renderer, 235, 235, 235, hot ? 220 : 150);
    ui_q_line(c - 7, cy - 5, c + 7, cy - 5);
    ui_q_line(c - 7, cy + 5, c + 7, cy + 5);
    ui_q_line(c - 8, cy - 4, c - 8, cy + 4);
    ui_q_line(c + 8, cy - 4, c + 8, cy + 4);
    ui_tri(c + 2, cy - 5, 7, 8, 1);
    ui_tri(c - 9, cy + 5, 7, 8, -1);
    if (q_repeat == 2) {
        ui_q_line(c + 1, cy - 3, c + 1, cy + 3);
        ui_q_line(c - 1, cy - 2, c + 1, cy - 3);
    }
""",
    """    if (q_repeat)                                       /* v101y: the smooth repeat icon (all: lit; one: lit, with the small 1) */
        ui_repeat_icon_sz(c, cy, 30, q_repeat, vr, vg, vb, 255);
    else
        ui_repeat_icon_sz(c, cy, 30, 0, 235, 235, 235, hot ? 220 : 150);
""",
    "transport row repeat")

# 5. the control bar itself
sub("        char text[32];\n        SDL_Rect stop;\n",
    "        char text[32];\n",
    "control bar: unused rect")
sub("""        case UB_PREV:                           /* the bar, then the arrowhead */
            stop.x = c - 8;
            stop.y = cy - 6;
            stop.w = 2;
            stop.h = 12;
            SDL_RenderFillRect(renderer, &stop);
            ui_tri(c - 4, cy, 9, 12, -1);
            break;
        case UB_NEXT:                           /* the arrowhead, then the bar */
            ui_tri(c - 6, cy, 9, 12, 1);
            stop.x = c + 5;
            stop.y = cy - 6;
            stop.w = 2;
            stop.h = 12;
            SDL_RenderFillRect(renderer, &stop);
            break;
        case UB_PLAY:                           /* shows what a click does: pause while it plays, play while it is paused */
            if (is->paused) {
                ui_tri(c - 5, cy, 11, 14, 1);
            } else {
                stop.w = 4;
                stop.h = 14;
                stop.y = cy - 7;
                stop.x = c - 6;
                SDL_RenderFillRect(renderer, &stop);
                stop.x = c + 2;
                SDL_RenderFillRect(renderer, &stop);
            }
            break;
""",
    """        case UB_PREV:                           /* v101y: the smooth transport icons */
            ui_icon(UI_IC_T_PREV, c - 12, cy, 24, 235, 235, 235, a);
            break;
        case UB_NEXT:
            ui_icon(UI_IC_T_NEXT, c - 12, cy, 24, 235, 235, 235, a);
            break;
        case UB_PLAY:                           /* shows what a click does: pause while it plays, play while it is paused */
            ui_icon(is->paused ? UI_IC_T_PLAY : UI_IC_T_PAUSE, c - 11, cy, 22, 235, 235, 235, a);
            break;
""",
    "control bar: previous, next, play")
sub("""        case UB_REPEAT:
            if (q_repeat)
                SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255), av_clip(cfg_bar_b + 60, 0, 255), 255);
            else
                SDL_SetRenderDrawColor(renderer, 235, 235, 235, hot ? 220 : 150);
            ui_q_line(c - 7, cy - 5, c + 7, cy - 5);        /* the repeat loop */
            ui_q_line(c - 7, cy + 5, c + 7, cy + 5);
            ui_q_line(c - 8, cy - 4, c - 8, cy + 4);
            ui_q_line(c + 8, cy - 4, c + 8, cy + 4);
            ui_tri(c + 2, cy - 5, 7, 8, 1);
            ui_tri(c - 9, cy + 5, 7, 8, -1);
            if (q_repeat == 2) {                /* a small 1 drawn with lines (no extra text size needed) */
                ui_q_line(c + 1, cy - 3, c + 1, cy + 3);
                ui_q_line(c - 1, cy - 2, c + 1, cy - 3);
            }
            break;
""",
    """        case UB_REPEAT:                         /* v101y: the smooth repeat icon, off / all (lit) / one (lit, with the small 1) */
            if (q_repeat)
                ui_repeat_icon_sz(c, cy, 30, q_repeat, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255),
                                  av_clip(cfg_bar_b + 60, 0, 255), 255);
            else
                ui_repeat_icon_sz(c, cy, 30, 0, 235, 235, 235, hot ? 220 : 150);
            break;
""",
    "control bar: repeat")

# 6. ui_bezier (unused since v101s) and ui_tri (unused now) go
if s.count("ui_tri(") != 1 or s.count("ui_bezier(") != 1:
    sys.exit("FAILED (cleanup): ui_tri or ui_bezier is still used somewhere, nothing written")
a = s.index("/* A smooth curve, drawn as 16 short lines */\n")
b = s.index("/* v101s: sharp shuffle and repeat icons (the smooth line-icon set)")
s = s[:a] + s[b:]
print("ok: removed ui_bezier and ui_tri (not used any more)")

open(P, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("v101y applied")
