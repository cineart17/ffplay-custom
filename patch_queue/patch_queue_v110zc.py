#!/usr/bin/env python3
# v110zc: Preferences, first slice: liquid-glass header and footer, no sentence hints, the wheel scrolls.
# Run inside ~/build/ffmpeg-6.1.1, on top of v110zb.
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
if "v110zc" in src:
    print("v110zc is already applied, nothing changed")
    sys.exit(0)
done = 0

def edit(old, new):
    """Replace old with new; stop without saving if old is not there exactly once."""
    global src, done
    if src.count(old) != 1:
        print("FAILED: expected 1, found %d: %r" % (src.count(old), old[:70]))
        sys.exit(1)
    src = src.replace(old, new)
    done += 1

# liquid glass again on the floating pieces: the bend at the edge, the soft light and the bright rim
edit("ui_lg_lens = 0.0;                           /* v110y: no bend at the edge */", "ui_lg_lens = 14.0;                          /* v110zc: the bend at the edge */")
edit("vs[j].color.a = (Uint8)(0);", "vs[j].color.a = (Uint8)(vs[j].color.a * 0.35 * ui_lg_fade);    /* v110zc */")
edit("vr[j].color.a * 0.15 * ui_lg_fade", "vr[j].color.a * 0.55 * ui_lg_fade")
edit("hot ? 94 : 22, 112, 0);", "hot ? 94 : 22, 80, 0);")        # a clearer veil

# the header pills of Preferences use that glass on Light too (no flat white pill)
edit("""    if (cfg_light) {                            /* v110y: a white pill */
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 45);        /* v110z */
        ui_pill(t);
        return;
    }
""", "")

# cards and names only: no sentence under each row
edit("""    return !ui_theme_mode && ui_pref_sub < 0 && UI_PREF_ROW >= 40 && row >= 0 && row < UI_PREF_ROWS &&
           row != UI_HIDE_ROW && row != UI_CH_ROW && ui_pref_hint[row] && ui_pref_hint[row][0];""",
"""    (void)row;
    return 0;                                   /* v110zc: no description lines */""")

# the wheel scrolls the page; it moves a slider only when there is nothing to scroll
edit("} else if (r >= 0 && ui_pref_slider(r)) {", "} else if (r >= 0 && ui_pref_slider(r) && ui_pg_max <= 0) {     /* v110zc */")

open(PATH, "w", encoding="utf-8").write(src)
print("v110zc applied:", done, "edits")
