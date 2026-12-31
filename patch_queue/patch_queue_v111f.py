#!/usr/bin/env python3
"""v111f: the lowest roundness is gently rounded instead of sharp. Run inside ~/build/ffmpeg-6.1.1.
Needs v111e. Writes only if every edit matches exactly once."""
import sys
from pathlib import Path

path = Path("fftools/ffplay.c")
src = path.read_text(encoding="utf-8", errors="surrogateescape")
if "ui_md_strip" not in src or "UI_ROUND_MIN" in src:
    sys.exit("This needs v111e applied, and v111f not yet. Nothing written.")

def edit(old, new):
    global src
    if src.count(old) != 1:
        sys.exit(f"FAILED: expected once, found {src.count(old)}: {old[:70]!r}. Nothing written.")
    src = src.replace(old, new)

# every corner is multiplied by this number, so a floor here reaches all of them
edit('''static double  ui_round_k(void)
{
    return av_clipd(cfg_round, 0, 100) / 100.0;
}''', '''#define UI_ROUND_MIN 0.3                        /* v111f: the slider's lowest point keeps this share of the full curve */
static double  ui_round_k(void)
{
    return UI_ROUND_MIN + (1.0 - UI_ROUND_MIN) * av_clipd(cfg_round, 0, 100) / 100.0;
}''')
edit('''"How round the corners are (0 = square, 100 = as before)",''',
     '''"How round the corners are (0 = slightly rounded, 100 = fully rounded)",''')
edit('''            snprintf(out, size, "Square");''', '''            snprintf(out, size, "Subtle");''')

path.write_text(src, encoding="utf-8", errors="surrogateescape")
print("v111f applied")
