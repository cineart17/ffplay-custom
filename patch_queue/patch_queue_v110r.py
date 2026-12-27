#!/usr/bin/env python3
"""v110r: ReCap ranks artists by how many of their songs were played, not by plays.
Run from ~/build/ffmpeg-6.1.1"""
import sys

PATH = "fftools/ffplay.c"
MARK = "ui_rc_artsongs"
src = open(PATH, encoding="utf-8").read()
if MARK in src:
    sys.exit("Already applied")


def patch(name, old, new):
    global src
    found = src.count(old)
    if found != 1:
        sys.exit("FAILED: %s (found %d times). Nothing was written." % (name, found))
    src = src.replace(old, new)
    print("ok:", name)


patch("songs field",
"""    double share;                       /* v108f: artists: plays as a main artist, co-mains share one */
""",
"""    double share;                       /* v108f: artists: songs as a main artist, co-mains share one */
    int songs;                          /* v110r: artists: different songs played */
""")

patch("no more share per play",
"""    int si, nmain = 0, mains;
""",
"""    int si, nmain = 0;
""")

patch("no more share per play, loop",
"""    mains = nmain;                              /* v108f */
    for (p = strtok_r(names, ";", &sv); p; p = strtok_r(NULL, ";", &sv), nmain--) {
        int ai = ui_rc_add(ui_rc_art, &ui_rc_nart, p, r->secs, r->when);

        if (ai >= 0 && nmain > 0)
            ui_rc_art[ai].share += 1.0 / mains;
        if (si >= 0)
""",
"""    for (p = strtok_r(names, ";", &sv); p; p = strtok_r(NULL, ";", &sv), nmain--) {
        ui_rc_add(ui_rc_art, &ui_rc_nart, p, r->secs, r->when);
        if (si >= 0)
""")

patch("count songs and sort artists",
"""/* v108e: every size of the screen is here (UI scale will pick them up) */
""",
"""static int ui_rc_has(const UiRcTop *song, const char *art_key, int main_only);

/* v110r: each song counts once per artist, however often it was played; co-mains share it in the pie */
static void ui_rc_artsongs(void)
{
    int i, k;

    for (i = 0; i < ui_rc_nsong; i++) {
        const UiRcTop *s = &ui_rc_song[i];
        const char *p;
        int semis = 0;

        if (s->other)
            continue;
        for (p = s->main; *p; p++)
            semis += *p == ';';                 /* every main artist is ";key;" */
        for (k = 0; k < ui_rc_nart; k++)
            if (ui_rc_has(s, ui_rc_art[k].key, 0)) {
                ui_rc_art[k].songs++;
                if (semis && ui_rc_has(s, ui_rc_art[k].key, 1))
                    ui_rc_art[k].share += 2.0 / semis;
            }
    }
}

/* v110r: artists: most songs first, then plays, time and the latest */
static int ui_rc_artcmp(const void *a, const void *b)
{
    const UiRcTop *x = a, *y = b;

    if (x->songs != y->songs)
        return y->songs - x->songs;
    return ui_rc_cmp(a, b);
}

/* v108e: every size of the screen is here (UI scale will pick them up) */
""")

patch("artist order",
"""    qsort(ui_rc_art, ui_rc_nart, sizeof(UiRcTop), ui_rc_cmp);
""",
"""    ui_rc_artsongs();                           /* v110r */
    qsort(ui_rc_art, ui_rc_nart, sizeof(UiRcTop), ui_rc_artcmp);
""")

patch("artist card count",
"""    snprintf(t, sizeof(t), "%d %s", a->plays, ui_rc_unit(ch, a->plays));
""",
"""    if (ch)
        snprintf(t, sizeof(t), "%d %s", a->plays, ui_rc_unit(ch, a->plays));
    else                                        /* v110r */
        snprintf(t, sizeof(t), "%d %s", a->songs, a->songs == 1 ? "song" : "songs");
""")

patch("artist page count",
"""        snprintf(t, sizeof(t), "%d %s", a->plays, ui_rc_unit(ui_rc_open_ch, a->plays));
""",
"""        if (ui_rc_open_ch)
            snprintf(t, sizeof(t), "%d %s", a->plays, ui_rc_unit(ui_rc_open_ch, a->plays));
        else                                    /* v110r */
            snprintf(t, sizeof(t), "%d %s  \\xc2\\xb7  %d %s", a->songs, a->songs == 1 ? "song" : "songs",
                     a->plays, ui_rc_unit(0, a->plays));
""")

open(PATH, "w", encoding="utf-8").write(src)
print("Done: v110r")
