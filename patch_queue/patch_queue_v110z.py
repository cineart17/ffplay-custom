#!/usr/bin/env python3
# v110z: Light becomes a thin grey frost with white text. Run inside ~/build/ffmpeg-6.1.1, on top of v110y.
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
if "v110z" in src:
    print("v110z is already applied, nothing changed")
    sys.exit(0)
done = 0

def edit(old, new, count=1):
    """Replace old with new; stop without saving if old is not there exactly `count` times."""
    global src, done
    if src.count(old) != count:
        print("FAILED: expected %d, found %d: %r" % (count, src.count(old), old[:70]))
        sys.exit(1)
    src = src.replace(old, new)
    done += 1

# the Light frost: thin, grey, a little darker when the picture behind is bright so white text still reads
edit("""            tr = tg = tb = 244;
            ta = 178;""",
"""            int b = ui_glass_boost();           /* v110z */

            tr = FFMAX(196 - b, 90);
            tg = tr + 4;
            tb = tr + 10;
            ta = FFMIN(115 + b / 2, 180);""")
# floating buttons and pills on Light: a faint white wash, not a dark one
edit("""    } else {
        ta = FFMIN(ta + ui_glass_boost(), 230);                            /* v103z4 */
    }""",
"""    } else if (cfg_light) {                     /* v110z */
        tr = tg = tb = 255;
        ta = 40;
    } else {
        ta = FFMIN(ta + ui_glass_boost(), 230);                            /* v103z4 */
    }""")
edit("SDL_SetRenderDrawColor(renderer, 255, 255, 255, 150);", "SDL_SetRenderDrawColor(renderer, 255, 255, 255, 45);        /* v110z */")

# white text again
edit("return cfg_light;                       /* v110y */", "return 0;                               /* v110z: white text on both looks */")
edit("ui_ink_dark = cfg_light ? 1 : ink;          /* v110y: dark text on light frost */", "ui_ink_dark = ink;")
edit("    ink = cfg_light ? 1 : ink;                  /* v110y */\n", "")
edit("ui_ink_dark = cfg_light ? 1 : ink;      /* v110y */", "ui_ink_dark = ink;", 2)
edit("ui_ink_dark = cfg_light;                    /* v110y */", "ui_ink_dark = 0;")

open(PATH, "w", encoding="utf-8").write(src)
print("v110z applied:", done, "edits")
