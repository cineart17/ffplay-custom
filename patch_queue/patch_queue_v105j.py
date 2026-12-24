#!/usr/bin/env python3
"""v105j: clicking a category in the Preferences pill slides the pages.
Also fixes a stuck swipe if Preferences or the picker closes while pages are sliding.

Run from ~/build/ffmpeg-6.1.1 (needs v105i). Writes nothing if any edit fails.
"""
import sys

PATH = "fftools/ffplay.c"
MARK = "v105j"
edits = []


def patch(name, old, new):
    edits.append((name, old, new))


patch("prototype",
"""static double ui_sw_pill(int *from);                        /* v105i */
""",
"""static double ui_sw_pill(int *from);                        /* v105i */
static int ui_sw_click(const SDL_Rect *p, int cat);         /* v105j */
static void ui_sw_end(void);
""")

patch("click flag",
"""    int band;                       /* v105i: 1 = no page that way: stretch and spring back */
""",
"""    int band;                       /* v105i: 1 = no page that way: stretch and spring back */
    int click;                      /* v105j: a click started this slide: the category + 1 (0 = a swipe) */
""")

patch("start a slide from a click",
"""/* go where the swipe leads""",
"""/* v105j: slide to a category that was clicked. 0 = cannot, the caller changes it at once */
static int ui_sw_click(const SDL_Rect *p, int cat)
{
    if (ui_theme_mode || (ui_sw.phase && !ui_sw.click))     /* not while fingers hold a page */
        return 0;
    if (ui_sw.phase)
        ui_sw_end();                /* another click during a slide: start again from here */
    ui_sw.click = cat + 1;
    ui_sw.phase = UI_SW_GRAB;
    ui_sw.kind = UI_SW_PREFS;
    ui_sw.dir = cat > ui_prefs_cat ? 1 : -1;    /* later categories come from the right */
    ui_sw.r = *p;
    ui_sw.dx = ui_sw.tgt = ui_sw.shown = 0.0;
    ui_sw.v = 3.5 * p->w;           /* sets how fast it settles */
    ui_sw.touch = 0;
    ui_sw.last = ui_sw.frame = av_gettime_relative();
    ui_sw.tab = cur_tab;
    SDL_GetWindowSize(cur_tab->window, &ui_sw.ww, &ui_sw.wh);
    return 1;
}

/* go where the swipe leads""")

patch("click slide goes to its category",
"""        ui_prefs_hover = -1;
        if (ui_pref_sub >= 0) {
""",
"""        ui_prefs_hover = -1;
        if (ui_sw.click) {                  /* v105j */
            if (ui_ps_q[0])
                ui_ps_close();
            ui_pref_sub = -1;
            ui_prefs_cat = ui_sw.click - 1;
            ui_pg_off = ui_pg_tgt = 0.0;
        } else if (ui_pref_sub >= 0) {
""")

patch("a click never closes the card",
"""        if (kind == UI_SW_PREFS && ui_sw.dir < 0 &&""",
"""        if (kind == UI_SW_PREFS && !ui_sw.click && ui_sw.dir < 0 &&""")

patch("wheel does not catch a click slide",
"""    if (ax == 0.0)
        return;
    if (ui_sw.touch &&""",
"""    if (ax == 0.0 || ui_sw.click)       /* v105j */
        return;
    if (ui_sw.touch &&""")

patch("click slide starts settling",
"""        if (ui_sw.pg || (!ui_sw.band && ui_sw_snap())) {    /* v105h, v105i */
            if (!ui_sw.band)
                ui_sw_go();
            ui_sw.phase = UI_SW_DRAG;
""",
"""        if (ui_sw.pg || ui_sw.click || (!ui_sw.band && ui_sw_snap())) {    /* v105h, v105i, v105j */
            if (!ui_sw.band)
                ui_sw_go();
            ui_sw.phase = UI_SW_DRAG;
            if (ui_sw.click) {                  /* v105j: no fingers: straight to the end */
                ui_sw.tgt = ui_sw.dir < 0 ? ui_sw.r.w : -ui_sw.r.w;
                ui_sw.phase = UI_SW_SETTLE;
                if (!ui_sw.pg)
                    ui_sw_end();                /* no picture: the change is already made */
            }
""")

patch("closed while sliding: let go",
"""    if (ui_sw.phase == UI_SW_GRAB) {    /* this frame still shows the old card""",
"""    if (ui_sw.pg && ui_sw.phase != UI_SW_GRAB &&    /* v105j: the pages are gone, nothing would finish the slide */
        (ui_sw.kind == UI_SW_PREFS ? !ui_prefs_open || ui_theme_mode : !ui_pk_open)) {
        ui_sw_end();
        return;
    }
    if (ui_sw.phase == UI_SW_GRAB) {    /* this frame still shows the old card""")

patch("free the flag",
"""    ui_sw.pg = ui_sw.band = 0;
""",
"""    ui_sw.pg = ui_sw.band = ui_sw.click = 0;
""")

patch("the pill click",
"""        } else if (cat >= 0) {
            ui_cp_blur();
            if (ui_ps_q[0])
""",
"""        } else if (cat >= 0) {
            ui_cp_blur();
            if ((cat != ui_prefs_cat || ui_pref_sub >= 0 || ui_ps_q[0]) && ui_sw_click(&p, cat))
                return 1;                       /* v105j: the page slides there */
            if (ui_ps_q[0])
""")


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else PATH
    with open(path, encoding="utf-8", errors="surrogateescape") as f:
        src = f.read()
    if MARK in src:
        print("Already applied.")
        return
    if "v105i" not in src:
        sys.exit("v105i is not applied. Nothing written.")
    for name, old, new in edits:
        n = src.count(old)
        if n != 1:
            sys.exit(f"FAILED: {name} (found {n} times). Nothing written.")
        src = src.replace(old, new)
        print("ok:", name)
    with open(path, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(src)
    print(f"Done: {len(edits)} edits.")


if __name__ == "__main__":
    main()
