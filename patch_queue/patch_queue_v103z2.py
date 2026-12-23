#!/usr/bin/env python3
"""v103z2: Preferences panel uses the window height. Run from ~/build/ffmpeg-6.1.1."""
import sys
from pathlib import Path

F = Path("fftools/ffplay.c")
s = F.read_text()
MARK = "/* v103z2 */"
if MARK in s:
    sys.exit("Already applied")

def patch(name, old, new):
    global s
    n = s.count(old)
    if n != 1:
        sys.exit(f"FAILED: {name} (found {n} times). Nothing was written.")
    s = s.replace(old, new)
    print("ok:", name)

patch("compact header and footer in short windows",
      "if (avail >= 76 + UI_PREF_SHOWN * 52 + 66) {",
      "if (avail >= 560) {                                 /* v103z2 */")

patch("panel grows with the window",
      "p.h = UI_PREF_HEAD + UI_PREF_SHOWN * UI_PREF_ROW + UI_PREF_FOOT;\n",
      "p.h = FFMIN(wh - 16, 680);                  /* v103z2 */\n")

patch("no repeated help text in the header",
      "ui_pref_hint[ui_prefs_hover][0] && ui_pref_sub < 0)",
      "ui_pref_hint[ui_prefs_hover][0] && ui_pref_sub < 0 && !ui_pref_dots(ui_prefs_hover))")

F.write_text(s)
print("Done: v103z2")
