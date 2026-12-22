#!/usr/bin/env python3
# v103n: slimmer, clearer ripples and fewer drops. Run from ~/build/ffmpeg-6.1.1 (on top of v103m).
import sys

F = "fftools/ffplay.c"
s = open(F, encoding="utf-8").read()
if "v103n" in s:
    sys.exit("Already applied (v103n is in " + F + ")")
if "v103m" not in s:
    sys.exit("FAILED: apply patch_queue_v103m.py first. Nothing was written.")

def patch(name, old, new):
    global s
    n = s.count(old)
    if n != 1:
        sys.exit("FAILED: %s (found %d times). Nothing was written." % (name, n))
    s = s.replace(old, new)
    print("ok: " + name)

patch("drops come less often",
      "#define UI_RP_LIFE 32.0         /* seconds each one lasts */",
      "#define UI_RP_LIFE 45.0         /* seconds each one lasts; v103n: a new drop every 9 s */")
patch("longer fade out", "(UI_RP_LIFE - age) / 14.0", "(UI_RP_LIFE - age) / 20.0")
patch("slim highlights", "g = sh > 0.0 ? sh * sh * 0.5 : 0.0;", "g = sh > 0.0 ? sh * sh * sh * sh * 0.18 : 0.0;")
patch("clearer crests", "ca = (Uint32)(sh * (165.0 + 60.0 * lvl));", "ca = (Uint32)(pow(sh, 1.9) * (135.0 + 45.0 * lvl));")
patch("softer troughs", "ca = (Uint32)(-sh * 150.0);", "ca = (Uint32)(-sh * 95.0);")

open(F, "w", encoding="utf-8").write(s)
print("Done: v103n applied")
