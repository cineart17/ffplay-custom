#!/usr/bin/env python3
# v110zd: Preferences gets five tabs: General, Playback, Controls, Subtitles, Privacy.
# Run inside ~/build/ffmpeg-6.1.1, on top of v110zc.
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
if "SC_PRIVACY" in src:
    print("v110zd is already applied, nothing changed")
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

# the tabs: their order here is their order along the bottom
edit("enum { SC_GENERAL, SC_PLAYBACK, SC_SUBS, SC_APPEARANCE,", "enum { SC_GENERAL, SC_PLAYBACK, SC_CONTROLS, SC_SUBS, SC_PRIVACY, SC_APPEARANCE,")
edit('{ "General", "Playback", "Subtitles", "Appearance",', '{ "General", "Playback", "Controls", "Subtitles", "Privacy", "Appearance",')
edit("{ UI_IC_GEAR, UI_IC_PLAY, UI_IC_SUBS, UI_IC_EYE,", "{ UI_IC_GEAR, UI_IC_PLAY, UI_IC_MOUSE, UI_IC_SUBS, UI_IC_TRASH, UI_IC_EYE,")

# the control bar editor moves to Controls
edit('"Control bar", SC_GENERAL, 13 },', '"Control bar", SC_CONTROLS, 13 },')

# recent files, resume positions, covers and ReCap move to Privacy
for row in range(33, 41):
    edit("SC_GENERAL, %d }," % row, "SC_PRIVACY, %d }," % row)
edit('case 33: return "Privacy";', 'case 33: return "Files";')

open(PATH, "w", encoding="utf-8").write(src)
print("v110zd applied:", done, "edits")
