#!/usr/bin/env python3
# v110zn: "Playback" label, and General stays lit at the top of Preferences
# Run from ~/build/ffmpeg-6.1.1
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
if "v110zn" in s:
    sys.exit("v110zn is already applied, nothing changed")

def edit(old, new):
    global s
    if s.count(old) != 1:
        sys.exit("FAILED (%d matches), nothing written: %s" % (s.count(old), old[:70]))
    s = s.replace(old, new)

edit('ui_cat_name[SC_N] = { "General", "Playing",', 'ui_cat_name[SC_N] = { "General", "Playback",')
# a section lights up when its title reaches the header, not the middle of the panel
edit('(c == SC_GENERAL || ui_sec_y[c] - ui_pg_off <= view.h / 2))',
     '''(c == SC_GENERAL || ui_sec_y[c] - ui_pg_off <= UI_PREF_HEAD + 60 ||     /* v110zn */
                 (ui_pg_off > 0.0 && ui_pg_off >= ui_pg_max - 1)))      /* the end of the page */''')
open(P, "w", encoding="utf-8").write(s)
print("v110zn applied")
