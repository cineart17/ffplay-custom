#!/usr/bin/env python3
# v110u: trial of smooth scrolling on the queue only: it glides in part-rows and has a gentler bounce.
# Run inside ~/build/ffmpeg-6.1.1, on top of v110t. All edits must match, or nothing is written.
import sys

P = "fftools/ffplay.c"
src = open(P, encoding="utf-8").read()
if "v110u" in src:
    print("v110u is already applied: nothing changed")
    sys.exit(0)

todo = []
def edit(name, old, new):
    todo.append((name, old, new))

edit("queue position",
"""static int ui_q_last_scroll = -1;""",
"""static int ui_q_last_scroll = -1;
static double ui_q_pos = 0.0, ui_q_tgt = 0.0;   /* v110u: in rows, with fractions: where the list is, and where it is going */

/* v110u: if something else moved the list (opening it, dragging an item), start again from there */
static void ui_q_sync(void)
{
    if ((int)floor(ui_q_pos) != ui_q_scroll)
        ui_q_pos = ui_q_tgt = ui_q_scroll;
}

/* v110u: the part of a row the list is scrolled past ui_q_scroll (0 to 1) */
static double ui_q_frac(void)
{
    return (int)floor(ui_q_pos) == ui_q_scroll ? ui_q_pos - ui_q_scroll : 0.0;
}""")

edit("gentler bounce for the queue",
"""static void ui_rb_set(int k, double raw)
{""",
"""#define UI_RB_ROOM_Q 120.0      /* v110u: the queue stretches less than the others (tune here) */
static double ui_rb_room(int k)
{
    return k == UI_RB_Q ? UI_RB_ROOM_Q : UI_RB_ROOM;
}

static void ui_rb_set(int k, double raw)
{""")

edit("bounce size when stretching",
"""    ui_rb[k].x = ui_rb[k].raw * UI_RB_GIVE * UI_RB_ROOM / (UI_RB_ROOM + UI_RB_GIVE * fabs(ui_rb[k].raw));""",
"""    ui_rb[k].x = ui_rb[k].raw * UI_RB_GIVE * ui_rb_room(k) / (ui_rb_room(k) + UI_RB_GIVE * fabs(ui_rb[k].raw));""")

edit("bounce size when springing back",
"""        ui_rb[k].raw = ui_rb[k].x * UI_RB_ROOM / (UI_RB_GIVE * (UI_RB_ROOM - fabs(ui_rb[k].x)));""",
"""        ui_rb[k].raw = ui_rb[k].x * ui_rb_room(k) / (UI_RB_GIVE * (ui_rb_room(k) - fabs(ui_rb[k].x)));""")

edit("dropping a dragged item",
"""    int slot = av_clip((ui_q_drag_y - top) / UI_Q_ROW, 0, ui_q_visible(wh) - 1);""",
"""    int slot = av_clip((int)((ui_q_drag_y - top + ui_q_frac() * UI_Q_ROW) / UI_Q_ROW), 0, ui_q_visible(wh) - (ui_q_frac() > 0.0 ? 0 : 1));    /* v110u */""")

edit("clicking a part-scrolled row",
"""    if (slot >= ui_q_visible(wh) || ui_q_scroll + slot >= q_count)
        return UI_Q_NONE;""",
"""    slot = (int)((y - top + ui_q_frac() * UI_Q_ROW) / UI_Q_ROW);      /* v110u: the rows are shifted by the part-row */
    if (ui_q_scroll + slot >= q_count)
        return UI_Q_NONE;""")

edit("glide before drawing",
"""        ui_q_off_t = now;
    }
    if (ui_q_drag >= 0)""",
"""        ui_q_off_t = now;
        ui_q_sync();                    /* v110u: ease towards where the wheel asked for */
        ui_q_tgt = av_clipd(ui_q_tgt, 0.0, FFMAX(q_count - vis, 0));
        ui_q_pos += (ui_q_tgt - ui_q_pos) * (1.0 - exp(-ddt / 0.06));
        if (fabs(ui_q_tgt - ui_q_pos) < 0.01)
            ui_q_pos = ui_q_tgt;
        ui_q_scroll = ui_q_last_scroll = (int)floor(ui_q_pos);
    }
    if (ui_q_drag >= 0)""")

edit("draw the part-row",
"""        cy = top + (int)((i + ui_q_off) * UI_Q_ROW - ui_rb_get(UI_RB_Q)) + UI_Q_ROW / 2;    /* v105l */""",
"""        cy = top + (int)((i + ui_q_off - ui_q_frac()) * UI_Q_ROW - ui_rb_get(UI_RB_Q)) + UI_Q_ROW / 2;    /* v110u */""")

edit("the wheel: fine steps",
"""    if (!ui_q_open || (!ui_idle && !ui_menu_open) || ui_prefs_open || !ev->wheel.y)
        return 0;
    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    ui_q_scroll = lround(ui_rb_scroll(UI_RB_Q, ui_q_scroll * (double)UI_Q_ROW, -ev->wheel.y * (double)UI_Q_ROW,     /* v105l */
                                      (q_count - ui_q_visible(wh)) * (double)UI_Q_ROW) / UI_Q_ROW);
    return 1;""",
"""    {
        double dy = ev->wheel.y;                /* v110u: the fine value, where SDL has it */

#if SDL_VERSION_ATLEAST(2, 0, 18)
        dy = ev->wheel.preciseY;
#endif
        if (!ui_q_open || (!ui_idle && !ui_menu_open) || ui_prefs_open || dy == 0.0)
            return 0;
        if (SDL_getenv("UI_SCROLL_LOG"))        /* v110u: shows what the touchpad sends */
            av_log(NULL, AV_LOG_INFO, "queue scroll: %.3f\\n", dy);
        SDL_GetWindowSize(cur_tab->window, &ww, &wh);
        ui_q_sync();
        ui_q_tgt = ui_rb_scroll(UI_RB_Q, ui_q_tgt * UI_Q_ROW, -dy * UI_Q_ROW,
                                (q_count - ui_q_visible(wh)) * (double)UI_Q_ROW) / UI_Q_ROW;
    }
    return 1;""")

edit("keep drawing while it glides",
"""    if (ui_q_open && ui_q_off != 0.0)""",
"""    if (ui_q_open && (ui_q_off != 0.0 || ui_q_pos != ui_q_tgt))     /* v110u */""")

edit("keep drawing while paused",
"""        if (ui_q_autoscroll() || ui_pk_busy()""",
"""        if ((ui_q_open && ui_q_pos != ui_q_tgt) ||      /* v110u */
            ui_q_autoscroll() || ui_pk_busy()""")

bad = 0
for name, old, new in todo:
    n = src.count(old)
    if n != 1:
        print("FAILED (%d matches): %s" % (n, name))
        bad += 1
    else:
        src = src.replace(old, new)
        print("ok:", name)
if bad:
    print("nothing written")
    sys.exit(1)
open(P, "w", encoding="utf-8").write(src)
print("v110u applied: %d edits" % len(todo))
