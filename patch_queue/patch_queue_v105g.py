#!/usr/bin/env python3
"""v105g (needs v105f): a held card stays until the fingers are really lifted. The touchpad is asked directly whether
two fingers are still on it; where it cannot be read, the v105f pause is used as before.
Run inside ~/build/ffmpeg-6.1.1."""
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
if "ui_tp_two(" in src:
    sys.exit("Already applied")
if "ui_sw_wheel(" not in src:
    sys.exit("v105g NOT applied: apply v105f first, nothing written")
fail = []

def edit(label, old, new):
    global src
    n = src.count(old)
    if n != 1:
        fail.append("%s: found %d times" % (label, n))
        return
    src = src.replace(old, new, 1)

# 1. the touchpad reader, and two new fields
edit("reader", """enum { UI_SW_NONE, UI_SW_GRAB, UI_SW_DRAG, UI_SW_SETTLE };

static struct {
""", """enum { UI_SW_NONE, UI_SW_GRAB, UI_SW_DRAG, UI_SW_SETTLE };

/* v105g: are two fingers on the touchpad? 1 = yes, 0 = no, -1 = cannot tell (no touchpad, or no permission to read it) */
static int ui_tp_two(void)
{
#ifdef __linux__
    static int fd = -2;             /* -2 = not looked for yet, -1 = none */
    unsigned long key[KEY_MAX / (8 * sizeof(long)) + 1] = { 0 };
    int bit = 8 * sizeof(long), i;

    if (fd == -2) {                 /* look once: a pointer device that can count two fingers */
        fd = -1;
        for (i = 0; i < 64 && fd < 0; i++) {
            unsigned long prop[INPUT_PROP_MAX / (8 * sizeof(long)) + 1] = { 0 };
            char path[32];
            int f;

            snprintf(path, sizeof(path), "/dev/input/event%d", i);
            if ((f = open(path, O_RDONLY | O_NONBLOCK)) < 0)
                continue;
            memset(key, 0, sizeof(key));
            if (ioctl(f, EVIOCGPROP(sizeof(prop)), prop) >= 0 && ioctl(f, EVIOCGBIT(EV_KEY, sizeof(key)), key) >= 0 &&
                (prop[INPUT_PROP_POINTER / bit] >> (INPUT_PROP_POINTER % bit) & 1) &&
                (key[BTN_TOOL_DOUBLETAP / bit] >> (BTN_TOOL_DOUBLETAP % bit) & 1))
                fd = f, fcntl(f, F_SETFD, FD_CLOEXEC);      /* helpers we start do not get it */
            else
                close(f);
        }
        fprintf(stderr, fd >= 0 ? "swipe: reading the touchpad\\n" : "swipe: no readable touchpad, using the pause\\n");
    }
    memset(key, 0, sizeof(key));
    if (fd < 0 || ioctl(fd, EVIOCGKEY(sizeof(key)), key) < 0)
        return -1;
    return key[BTN_TOOL_DOUBLETAP / bit] >> (BTN_TOOL_DOUBLETAP % bit) & 1;
#else
    return -1;
#endif
}

static struct {
    int touch;                      /* v105g: 1 = this swipe ends when the fingers leave the touchpad */
""")

# 2. headers
edit("headers", "static void ui_present(void)\n{",
"""#ifdef __linux__                    /* v105g: to ask the touchpad about the fingers */
#include <fcntl.h>
#include <sys/ioctl.h>
#include <linux/input.h>
#endif

static void ui_present(void)
{""")

# 3. when a swipe starts: how long the touch has been going, and which method ends it
edit("start time", """    static int64_t last;
    static int vert;
    double ax""", """    static int64_t last;
    static int vert;
    static Uint32 t0;               /* v105g: when this touch began */
    double ax""")
edit("touch start", "        sx = sy = 0.0, vert = 0;\n",
     "        sx = sy = 0.0, vert = 0, t0 = ev->wheel.timestamp;\n")
edit("start speed", "    ui_sw.v = 0.0;\n    ui_sw.last = ui_sw.frame = now;\n",
"""    ui_sw.v = ui_sw.dx * 1000.0 / FFMAX(ev->wheel.timestamp - t0, 40);    /* v105g: a flick can end at once */
    ui_sw.touch = ui_tp_two() == 1;
    ui_sw.last = ui_sw.frame = now;
""")

# 4. movement that arrives after the lift does not catch the card again
edit("late movement", "    if (ax == 0.0)\n        return;\n    d = -ax * UI_SW_PX;",
"""    if (ax == 0.0)
        return;
    if (ui_sw.touch && ui_sw.phase == UI_SW_SETTLE && ui_tp_two() == 0)     /* v105g */
        return;
    d = -ax * UI_SW_PX;""")

# 5. letting go
edit("release", """    if (ui_sw.phase == UI_SW_DRAG && now - ui_sw.last > UI_SW_LIFT &&
        !SDL_HasEvent(SDL_MOUSEWHEEL)) {   /* let go (not if a slow frame left movement waiting) */
        int go = """, """    if (ui_sw.phase == UI_SW_DRAG && !SDL_HasEvent(SDL_MOUSEWHEEL)) {    /* not if movement is still waiting */
      int two = ui_sw.touch ? ui_tp_two() : -1;     /* v105g */

      if (two < 0 ? now - ui_sw.last > UI_SW_LIFT : !two && now - ui_sw.last > 30000) {  /* let go */
        int go;

        if (two == 0 && now - ui_sw.last > 100000)
            ui_sw.v = 0.0;          /* held still before lifting: that is not a flick */
        go = """)
edit("release end", """        ui_sw.tgt = go ? sign * ui_sw.r.w : 0.0;
        ui_sw.phase = UI_SW_SETTLE;
    }
""", """        ui_sw.tgt = go ? sign * ui_sw.r.w : 0.0;
        ui_sw.phase = UI_SW_SETTLE;
      }
    }
""")

# 6. flicked back towards where it started: the swipe is given up, however far the card is
edit("flick back", "                 (ui_sw.v * sign > UI_SW_FLICK && fabs(ui_sw.dx) > 25.0);\n",
     "                 (ui_sw.v * sign > UI_SW_FLICK && fabs(ui_sw.dx) > 25.0);\n"
     "        go = go && ui_sw.v * sign > -UI_SW_FLICK;       /* v105g */\n")

if fail:
    sys.exit("v105g NOT applied, nothing written:\n  " + "\n  ".join(fail))
open(PATH, "w", encoding="utf-8").write(src)
print("v105g applied")
