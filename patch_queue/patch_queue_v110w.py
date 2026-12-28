#!/usr/bin/env python3
"""v110w: momentum in the queue (trial). Run from ~/build/ffmpeg-6.1.1.

Own C code. The idea of measuring the speed, coasting with an exponential slow-down and
carrying the speed into the bounce follows the usual iOS-like scrollers; nothing is copied.
"""
import os
import sys

PATH = "fftools/ffplay.c"
EDITS = []


def edit(name, old, new):
    EDITS.append((name, old, new))


edit("the momentum state and the coasting",
'''/* v110u: if something else moved the list (opening it, dragging an item), start again from there */
''',
'''/* v110w: momentum. The touchpad sends whole steps, so the speed is what the last few steps add up to. Once the
   steps stop and the fingers are off, the list goes on and slows down. Tune here. */
#define UI_FL_WINDOW 120        /* ms of steps the speed is measured over */
#define UI_FL_WAIT   60         /* ms without a step before the list coasts */
#define UI_FL_HOLD   150        /* ms: fingers still resting after this long = no coast */
#define UI_FL_TAU    0.35       /* seconds; bigger = coasts further */
#define UI_FL_MIN    6.0        /* rows a second: slower than this does not coast */
#define UI_FL_MAX    30.0       /* rows a second: the fastest a coast can be */
#define UI_FL_STOP   0.8        /* rows a second: a coast this slow ends */
#define UI_FL_N      16
static struct { Uint32 t; double rows; } ui_fl[UI_FL_N];    /* the latest steps */
static int ui_fl_n = 0;                                     /* how many of them count */
static double ui_fl_v = 0.0;                                /* rows a second (0 = nothing to coast) */
static Uint32 ui_fl_last = 0;                               /* when the latest step came */
static int ui_fl_going = 0;                                 /* 1 while coasting */
static int ui_tp_two(void);

static void ui_fl_stop(void)
{
    ui_fl_n = ui_fl_going = 0;
    ui_fl_v = 0.0;
}

/* a step of this many rows came at time t: work out the speed */
static void ui_fl_step(double rows, Uint32 t)
{
    double sum = 0.0;
    Uint32 first = t;
    int i, used = 0;

    if (ui_fl_going || (ui_fl_n && (t - ui_fl_last > UI_FL_WINDOW || rows * ui_fl[0].rows < 0.0)))
        ui_fl_stop();                                       /* a new swipe, or turned round */
    memmove(ui_fl + 1, ui_fl, (UI_FL_N - 1) * sizeof(ui_fl[0]));
    ui_fl[0].t = t;
    ui_fl[0].rows = rows;
    ui_fl_n = FFMIN(ui_fl_n + 1, UI_FL_N);
    ui_fl_last = t;
    for (i = 0; i < ui_fl_n && t - ui_fl[i].t <= UI_FL_WINDOW; i++) {
        if (i)                                              /* the rows that came after the step before */
            sum += ui_fl[i - 1].rows;
        first = ui_fl[i].t;
        used++;
    }
    ui_fl_v = 0.0;
    if (used >= 3 && t - first >= 20)                       /* one or two steps never fling */
        ui_fl_v = av_clipd(sum * 1000.0 / (t - first), -UI_FL_MAX, UI_FL_MAX);
}

/* a click or a key ends a coast */
static void ui_fl_event(const SDL_Event *ev)
{
    if (ev->type == SDL_MOUSEBUTTONDOWN || ev->type == SDL_KEYDOWN)
        ui_fl_stop();
}

/* v110u: if something else moved the list (opening it, dragging an item), start again from there */
''')

edit("moved by something else: no coast",
'''    if ((int)floor(ui_q_pos) != ui_q_scroll)
        ui_q_pos = ui_q_tgt = ui_q_scroll;
''',
'''    if ((int)floor(ui_q_pos) != ui_q_scroll) {
        ui_q_pos = ui_q_tgt = ui_q_scroll;
        ui_fl_stop();                   /* v110w */
    }
''')

edit("just opened: no coast",
'''        ui_q_last_scroll = -1;          /* just opened: no gliding, show it in place */
''',
'''        ui_q_last_scroll = -1;          /* just opened: no gliding, show it in place */
        ui_fl_stop();                   /* v110w */
''')

edit("coast while drawing",
'''        ui_q_sync();                    /* v110u: ease towards where the wheel asked for */
''',
'''        ui_q_sync();                    /* v110u: ease towards where the wheel asked for */
        if (ui_fl_v != 0.0) {           /* v110w: coasting */
            Uint32 quiet = SDL_GetTicks() - ui_fl_last;
            int down = ui_tp_two() == 1;
            double max = FFMAX(q_count - vis, 0);

            if (ui_q_drag >= 0 || (down && (ui_fl_going || quiet > UI_FL_HOLD))) {
                ui_fl_stop();           /* fingers back on the pad, or resting there */
            } else if (!down && quiet >= UI_FL_WAIT) {
                if (!ui_fl_going && (quiet > UI_FL_HOLD + 100 || fabs(ui_fl_v) < UI_FL_MIN)) {
                    ui_fl_stop();
                } else {
                    ui_fl_going = 1;
                    ui_q_tgt += ui_fl_v * ddt;
                    ui_fl_v *= exp(-ddt / UI_FL_TAU);
                    if (ui_q_tgt < 0.0 || ui_q_tgt > max) {     /* hit an end: the speed goes into the bounce */
                        ui_q_tgt = av_clipd(ui_q_tgt, 0.0, max);
                        if (max > 0.0) {
                            ui_rb[UI_RB_Q].raw = ui_rb[UI_RB_Q].x = 0.0;
                            ui_rb[UI_RB_Q].v = ui_fl_v * UI_Q_ROW;
                            ui_rb[UI_RB_Q].step = now;
                            ui_rb[UI_RB_Q].hit = now - 90000;   /* the spring starts at once */
                        }
                        ui_fl_stop();
                    } else if (fabs(ui_fl_v) < UI_FL_STOP) {
                        ui_fl_stop();
                    }
                }
            }
        }
''')

edit("each step feeds the speed",
'''            dy *= gain;
        }
''',
'''            dy *= gain;
        }
        ui_fl_step(-dy, ev->wheel.timestamp);   /* v110w */
''')

edit("keep drawing while coasting",
'''    if (ui_q_open && (ui_q_off != 0.0 || ui_q_pos != ui_q_tgt))     /* v110u */
''',
'''    if (ui_q_open && (ui_q_off != 0.0 || ui_q_pos != ui_q_tgt || ui_fl_v != 0.0))     /* v110u, v110w */
''')

edit("keep drawing while coasting (main loop)",
'''        if ((ui_q_open && ui_q_pos != ui_q_tgt) ||      /* v110u */
''',
'''        if ((ui_q_open && (ui_q_pos != ui_q_tgt || ui_fl_v != 0.0)) ||      /* v110u, v110w */
''')

edit("clicks and keys stop it (idle screen)",
'''        while (SDL_PollEvent(&ev)) {
            if (ui_pip_event(&ev))                              /* v95: an event of a PiP window */
''',
'''        while (SDL_PollEvent(&ev)) {
            ui_fl_event(&ev);                                   /* v110w */
            if (ui_pip_event(&ev))                              /* v95: an event of a PiP window */
''')

edit("clicks and keys stop it (playing)",
'''        refresh_loop_wait_event(cur_stream, &event);
''',
'''        refresh_loop_wait_event(cur_stream, &event);
        ui_fl_event(&event);                                    /* v110w */
''')


def main():
    with open(PATH, encoding="utf-8", errors="surrogateescape", newline="") as f:
        src = f.read()
    if "v110w" in src:
        sys.exit("v110w is already in the source; nothing changed")
    for name, old, new in EDITS:
        count = src.count(old)
        if count != 1:
            sys.exit("FAILED: %s (found %d times); nothing changed" % (name, count))
        src = src.replace(old, new)
        print("ok: " + name)
    with open(PATH + ".tmp", "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write(src)
    os.replace(PATH + ".tmp", PATH)
    print("v110w applied: %d edits" % len(EDITS))


main()
