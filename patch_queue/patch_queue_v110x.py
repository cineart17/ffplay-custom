#!/usr/bin/env python3
# v110x: the queue follows the fingers on the touchpad. Run from ~/build/ffmpeg-6.1.1
import sys

P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
done = 0
failed = 0


def edit(name, old, new, mark):
    global s, done, failed
    if mark in s:
        print("already there:", name)
    elif s.count(old) == 1:
        s = s.replace(old, new, 1)
        done += 1
        print("ok:", name)
    else:
        failed += 1
        print("FAILED (found %d times): %s" % (s.count(old), name))


edit("softer queue spring (setting)",
     "static double ui_rb_room(int k)\n",
     "#define UI_RB_SPRING_Q 16.0     /* v110x: the queue comes back a little more softly (bigger = quicker) */\n"
     "static double ui_rb_room(int k)\n",
     "#define UI_RB_SPRING_Q")

edit("softer queue spring (use)",
     "        b = ui_rb[k].v + UI_RB_SPRING * ui_rb[k].x;\n"
     "        e = exp(-UI_RB_SPRING * dt);\n"
     "        ui_rb[k].x = (ui_rb[k].x + b * dt) * e;\n"
     "        ui_rb[k].v = (ui_rb[k].v - UI_RB_SPRING * b * dt) * e;\n",
     "        {\n"
     "            double sp = k == UI_RB_Q ? UI_RB_SPRING_Q : UI_RB_SPRING;      /* v110x */\n\n"
     "            b = ui_rb[k].v + sp * ui_rb[k].x;\n"
     "            e = exp(-sp * dt);\n"
     "            ui_rb[k].x = (ui_rb[k].x + b * dt) * e;\n"
     "            ui_rb[k].v = (ui_rb[k].v - sp * b * dt) * e;\n"
     "        }\n",
     "double sp = k == UI_RB_Q")

edit("longer coast",
     "#define UI_FL_TAU    0.35 ",
     "#define UI_FL_TAU    0.45 ",
     "#define UI_FL_TAU    0.45 ")

edit("touchpad handle is shared",
     "static int ui_tp_two(void);\n\nstatic void ui_fl_stop(void)",
     "static int ui_tp_two(void);\n"
     "static int ui_tp_fd = -2;           /* v110x: the touchpad: -2 = not looked for yet, -1 = none */\n\n"
     "static void ui_fl_stop(void)",
     "static int ui_tp_fd = -2;")

edit("remove the old local handle",
     "    static int fd = -2;             /* -2 = not looked for yet, -1 = none */\n",
     "#define fd ui_tp_fd                 /* v110x: shared with the queue's finger reading */\n",
     "#define fd ui_tp_fd")

edit("end of the handle alias",
     "    return key[BTN_TOOL_DOUBLETAP / bit] >> (BTN_TOOL_DOUBLETAP % bit) & 1;\n#else\n",
     "    return key[BTN_TOOL_DOUBLETAP / bit] >> (BTN_TOOL_DOUBLETAP % bit) & 1;\n#undef fd\n#else\n",
     "#undef fd\n")

READER = r'''/* v110x: the queue under the fingers. SDL on X11 only reports whole wheel steps, so the finger positions are read
   from the touchpad itself: the list follows them 1:1, stretches past the ends while they are down and coasts when
   they lift. A mouse, or a touchpad that cannot be read, keeps using the steps. Tune here. */
#define UI_TQ_GAIN   7.0        /* list pixels for 1 mm of finger travel, moving slowly */
#define UI_TQ_SLOW   60.0       /* mm a second: faster than this starts to speed up */
#define UI_TQ_FAST   1.5        /* extra gain when fast (1.5 = up to 2.5 times) */
#define UI_TQ_LOCK   1.2        /* mm before a touch is taken as up/down or sideways */
#define UI_TQ_MIN    2.0        /* rows a second: a slower lift does not coast */
#define UI_TQ_MAX    45.0       /* rows a second: the fastest coast */
#define UI_TQ_TAIL   120        /* ms after lifting during which late wheel steps are ignored */
#define UI_TQ_SLOTS  10
#define UI_TQ_N      16

enum { UI_TQ_OFF, UI_TQ_WAIT, UI_TQ_DRIVE, UI_TQ_OTHER };
static int ui_tq_state = UI_TQ_OFF;
static int ui_tq_dir = -1;              /* -1 = natural scrolling; learnt from the desktop's own wheel steps */
static double ui_tq_sx, ui_tq_sy;       /* mm travelled in this touch */
static Uint32 ui_tq_end = 0;            /* when a driven touch ended */

#ifdef __linux__
/* one value per finger slot; 0 = the touchpad cannot say */
static int ui_tq_slots(unsigned int code, int *out)
{
    struct { uint32_t code; int32_t v[UI_TQ_SLOTS]; } r;
    int i;

    r.code = code;
    for (i = 0; i < UI_TQ_SLOTS; i++)
        r.v[i] = -1;
    if (ioctl(ui_tp_fd, EVIOCGMTSLOTS(sizeof(r)), &r) < 0)
        return 0;
    for (i = 0; i < UI_TQ_SLOTS; i++)
        out[i] = r.v[i];
    return 1;
}
#endif

/* two fingers: their middle in mm, and which fingers they are. 0 = not two fingers, or cannot tell */
static int ui_tq_read(double *x, double *y, int *who)
{
#ifdef __linux__
    static double rx = 0.0, ry = 0.0;   /* device units per mm */
    int id[UI_TQ_SLOTS], px[UI_TQ_SLOTS], py[UI_TQ_SLOTS], i, n = 0;
    double sx = 0.0, sy = 0.0;

    if (ui_tp_two() != 1 || ui_tp_fd < 0)
        return 0;
    if (rx <= 0.0) {
        struct input_absinfo ax, ay;

        if (ioctl(ui_tp_fd, EVIOCGABS(ABS_MT_POSITION_X), &ax) < 0 || ioctl(ui_tp_fd, EVIOCGABS(ABS_MT_POSITION_Y), &ay) < 0 ||
            ax.maximum <= ax.minimum || ay.maximum <= ay.minimum)
            return 0;
        /* no size given: take the pad as about 100 x 65 mm */
        rx = ax.resolution > 0 ? ax.resolution : (ax.maximum - ax.minimum) / 100.0;
        ry = ay.resolution > 0 ? ay.resolution : (ay.maximum - ay.minimum) / 65.0;
    }
    if (!ui_tq_slots(ABS_MT_TRACKING_ID, id) || !ui_tq_slots(ABS_MT_POSITION_X, px) || !ui_tq_slots(ABS_MT_POSITION_Y, py))
        return 0;
    *who = 0;
    for (i = 0; i < UI_TQ_SLOTS; i++)
        if (id[i] >= 0) {
            sx += px[i] / rx;
            sy += py[i] / ry;
            *who = *who * 65599 + id[i] + 1;
            n++;
        }
    if (n != 2)
        return 0;
    *x = sx / 2.0;
    *y = sy / 2.0;
    return 1;
#else
    return 0;
#endif
}

/* look at the fingers: called from both main loops and before a wheel step is used */
static void ui_tq_tick(void)
{
    static double lx, ly, speed, cum;
    static int lwho;
    static Uint32 lt;
    static struct { Uint32 t; double px; } h[UI_TQ_N];
    static int hn = 0, off = -1;
    double x = 0.0, y = 0.0, dx, dy, dt, max, p, gain;
    int who = 0, ww, wh, can, two;
    Uint32 t = SDL_GetTicks();
    int64_t now;

    if (off < 0)
        off = SDL_getenv("UI_NO_TOUCH") != NULL;        /* to compare with the old way */
    can = !off && ui_q_open && !ui_q_opts && !ui_q_reveal && (ui_idle || ui_menu_open) && !ui_prefs_open &&
          ui_q_drag < 0 && !ui_sw_busy() && SDL_GetMouseFocus() == cur_tab->window;
    if (!can && ui_tq_state == UI_TQ_OFF)
        return;
    two = can && ui_tq_read(&x, &y, &who);
    now = av_gettime_relative();

    if (!two) {                                         /* lifted, or the list is gone */
        if (ui_tq_state == UI_TQ_DRIVE) {
            double v = 0.0;
            int i;

            for (i = FFMIN(hn, UI_TQ_N) - 1; i > 0; i--)    /* the oldest sample of the last 90 ms */
                if (h[0].t - h[i].t <= 90)
                    break;
            if (i > 0 && h[0].t - h[i].t >= 20)
                v = (h[0].px - h[i].px) * 1000.0 / (h[0].t - h[i].t) / UI_Q_ROW;
            if (SDL_getenv("UI_SCROLL_LOG"))
                av_log(NULL, AV_LOG_INFO, "queue touch: lifted at %.1f rows/s, stretch %.0f\n", v, ui_rb[UI_RB_Q].x);
            ui_tq_end = t;
            if (ui_rb[UI_RB_Q].raw != 0.0) {
                ui_rb[UI_RB_Q].hit = now - 90000;       /* spring back at once */
                ui_rb[UI_RB_Q].step = now;
            } else if (can && fabs(v) >= UI_TQ_MIN) {
                ui_fl_v = av_clipd(v, -UI_TQ_MAX, UI_TQ_MAX);
                ui_fl_going = 1;
                ui_fl_n = 0;
                ui_fl_last = t - UI_FL_WAIT;
            }
        }
        ui_tq_state = UI_TQ_OFF;
        return;
    }

    if (ui_tq_state == UI_TQ_OFF || who != lwho) {      /* a new touch: it catches a coasting list */
        if (ui_tq_state == UI_TQ_OFF) {
            ui_tq_state = UI_TQ_WAIT;
            ui_tq_sx = ui_tq_sy = 0.0;
            speed = cum = 0.0;
            hn = 0;
            ui_fl_stop();
            ui_q_sync();
            ui_q_tgt = ui_q_pos;
        }
        lx = x, ly = y, lt = t, lwho = who;
    }
    dx = x - lx;
    dy = y - ly;
    dt = (t - lt) / 1000.0;
    ui_tq_sx += dx;
    ui_tq_sy += dy;

    if (ui_rb[UI_RB_Q].raw != 0.0) {                    /* fingers down hold the stretch */
        ui_rb[UI_RB_Q].hit = ui_rb[UI_RB_Q].step = now;
        ui_rb[UI_RB_Q].v = 0.0;
    }
    if (ui_tq_state == UI_TQ_WAIT) {
        if (fabs(ui_tq_sx) < UI_TQ_LOCK && fabs(ui_tq_sy) < UI_TQ_LOCK) {
            lx = x, ly = y, lt = t;
            return;
        }
        ui_tq_state = fabs(ui_tq_sy) >= fabs(ui_tq_sx) ? UI_TQ_DRIVE : UI_TQ_OTHER;
        if (ui_tq_state == UI_TQ_DRIVE)
            dy = ui_tq_sy;                              /* nothing of the first movement is lost */
    }
    if (ui_tq_state != UI_TQ_DRIVE) {
        lx = x, ly = y, lt = t;
        return;
    }
    if (dt > 0.0)
        speed += (fabs(y - ly) / dt - speed) * FFMIN(dt / 0.04, 1.0);
    gain = UI_TQ_GAIN * (1.0 + UI_TQ_FAST * av_clipd((speed - UI_TQ_SLOW) / (3.0 * UI_TQ_SLOW), 0.0, 1.0));
    lx = x, ly = y, lt = t;

    if (dy != 0.0) {
        SDL_GetWindowSize(cur_tab->window, &ww, &wh);
        max = (q_count - ui_q_visible(wh)) * (double)UI_Q_ROW;
        ui_q_sync();
        p = ui_rb_scroll(UI_RB_Q, ui_q_pos * UI_Q_ROW, ui_tq_dir * dy * gain, max) / UI_Q_ROW;
        ui_q_pos = ui_q_tgt = p;                        /* no easing: it is under the fingers */
        ui_q_scroll = ui_q_last_scroll = (int)floor(p);
        ui_q_off = 0.0;
        cum += ui_tq_dir * dy * gain;
    }
    memmove(h + 1, h, (UI_TQ_N - 1) * sizeof(h[0]));
    h[0].t = t;
    h[0].px = cum;
    hn = FFMIN(hn + 1, UI_TQ_N);
}

/* a wheel step while the fingers drive the list is already dealt with: 1 = ignore it */
static int ui_tq_takes(double wheel_y)
{
    ui_tq_tick();
    if (ui_tq_state == UI_TQ_DRIVE && fabs(ui_tq_sy) > 1.5)     /* the desktop's direction wins */
        ui_tq_dir = -wheel_y * ui_tq_sy > 0.0 ? 1 : -1;
    if (ui_tq_state == UI_TQ_WAIT || ui_tq_state == UI_TQ_DRIVE)
        return 1;
    return ui_tq_end && SDL_GetTicks() - ui_tq_end < UI_TQ_TAIL;
}

static int ui_queue_wheel(SDL_Event *ev)
'''

edit("finger reader",
     "static int ui_queue_wheel(SDL_Event *ev)\n",
     READER,
     "static void ui_tq_tick(void)")

edit("wheel steps step aside",
     "            return 0;\n        {\n            double gain = ui_accel(dy, ev->wheel.timestamp);    /* v110v */\n",
     "            return 0;\n        if (ui_tq_takes(dy))\n            return 1;                                   /* v110x */\n"
     "        {\n            double gain = ui_accel(dy, ev->wheel.timestamp);    /* v110v */\n",
     "if (ui_tq_takes(dy))")

edit("redraw while touched (menu)",
     "    if (ui_q_open && (ui_q_off != 0.0 || ui_q_pos != ui_q_tgt || ui_fl_v != 0.0))     /* v110u, v110w */\n",
     "    if (ui_q_open && (ui_q_off != 0.0 || ui_q_pos != ui_q_tgt || ui_fl_v != 0.0 || ui_tq_state == UI_TQ_DRIVE))  /* v110u, v110w, v110x */\n",
     "ui_fl_v != 0.0 || ui_tq_state == UI_TQ_DRIVE))  /* v110u")

edit("read fingers while a video is loaded",
     "        if ((ui_q_open && (ui_q_pos != ui_q_tgt || ui_fl_v != 0.0)) ||      /* v110u, v110w */\n",
     "        ui_tq_tick();                                                       /* v110x */\n"
     "        if ((ui_q_open && (ui_q_pos != ui_q_tgt || ui_fl_v != 0.0 || ui_tq_state == UI_TQ_DRIVE)) ||    /* v110u, v110w, v110x */\n",
     "ui_tq_tick();                                                       /* v110x */")

edit("read fingers on the idle screen",
     "        ui_q_autoscroll();\n        ui_room_tick();             /* v81: room on demand */\n",
     "        ui_q_autoscroll();\n        ui_tq_tick();               /* v110x */\n        ui_room_tick();             /* v81: room on demand */\n",
     "ui_tq_tick();               /* v110x */")

if failed:
    sys.exit("Nothing was written: %d edit(s) failed." % failed)
open(P, "w", encoding="utf-8").write(s)
print("v110x: %d edits written" % done)
