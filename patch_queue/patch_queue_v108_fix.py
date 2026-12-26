#!/usr/bin/env python3
# v108 fix: put the two ReCap search keywords at the end of ui_pref_keys (rows 15 to 24 had lost theirs)
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
start = s.index("static const char *const ui_pref_keys[UI_PREF_ROWS] = {")
end = s.index("\n};", start)
block = s[start:end]
a = '\n    [37] = "recap record listening history privacy log",'
b = '\n    [38] = "recap clear listening history privacy erase",'
if block.endswith(b):
    raise SystemExit("Already applied")
if block.count(a) != 1 or block.count(b) != 1:
    raise SystemExit("Unexpected source, nothing written")
block = block.replace(a, "").replace(b, "").rstrip()
# the last original entry has no comma, and may be followed by a comment
head, last = block.rsplit("\n", 1)
q = last.rindex('"') + 1
if not last[q:].lstrip().startswith(","):
    last = last[:q] + "," + last[q:]
s = s[:start] + head + "\n" + last + a + b + s[end:]
open(P, "w", encoding="utf-8").write(s)
print("Done: keywords moved")
