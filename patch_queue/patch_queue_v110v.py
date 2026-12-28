#!/usr/bin/env python3
# v110v: acceleration on the queue: the faster the wheel or fingers, the more rows each step moves.
# Run inside ~/build/ffmpeg-6.1.1, on top of v110u. All edits must match, or nothing is written.
import sys

P = "fftools/ffplay.c"
src = open(P, encoding="utf-8").read()
if "v110v" in src:
    print("v110v is already applied: nothing changed")
    sys.exit(0)

todo = []
def edit(name, old, new):
    todo.append((name, old, new))

edit("the acceleration",
"""static int ui_queue_wheel(SDL_Event *ev)
{""",
"""/* v110v: the touchpad only sends whole steps, so speed shows in how close together they come. Returns how many rows
   one step is worth. Tune the three numbers here. */
#define UI_ACC_GAP   70.0       /* ms between steps: at this or slower one step is one row (bigger = speeds up sooner) */
#define UI_ACC_MAX   4.0        /* the most rows one step can move */
#define UI_ACC_NEW   200.0      /* a pause this long (ms) starts again from slow */

static double ui_accel(double dy, Uint32 t)
{
    static Uint32 last = 0;
    static double gap = UI_ACC_GAP, dir = 0.0;
    double d = (double)(t - last);

    if (d > UI_ACC_NEW || dy * dir < 0.0)       /* a new swipe, or turned round */
        gap = UI_ACC_GAP;
    else
        gap = 0.6 * gap + 0.4 * d;              /* smoothed, as steps often arrive in little bunches */
    last = t;
    dir = dy;
    return av_clipd(UI_ACC_GAP / FFMAX(gap, 1.0), 1.0, UI_ACC_MAX);
}

static int ui_queue_wheel(SDL_Event *ev)
{""")

edit("use it on the queue",
"""        if (SDL_getenv("UI_SCROLL_LOG"))        /* v110u: shows what the touchpad sends */
            av_log(NULL, AV_LOG_INFO, "queue scroll: %.3f\\n", dy);""",
"""        {
            double gain = ui_accel(dy, ev->wheel.timestamp);    /* v110v */

            if (SDL_getenv("UI_SCROLL_LOG"))
                av_log(NULL, AV_LOG_INFO, "queue scroll: %.3f x %.2f\\n", dy, gain);
            dy *= gain;
        }""")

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
print("v110v applied: %d edits" % len(todo))
