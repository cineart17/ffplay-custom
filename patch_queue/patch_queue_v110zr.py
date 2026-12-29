#!/usr/bin/env python3
# v110zr: larger text on the Preferences cards, room for the ReCap folder icons
# Run from ~/build/ffmpeg-6.1.1
import re, sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
if "v110zr" in s:
    sys.exit("v110zr is already applied, nothing changed")

def edit(old, new):
    global s
    if s.count(old) != 1:
        sys.exit("FAILED (%d matches), nothing written: %s" % (s.count(old), old[:70]))
    s = s.replace(old, new)

# 1. every text size in the card drawing goes up by 2 px (icon sizes stay)
start, end = "static void ui_cc_wrap(int x", "/* Put the settings of one section"
if s.count(start) != 1 or s.count(end) != 1:
    sys.exit("FAILED: card drawing code not found, nothing written")
a, b = s.index(start), s.index(end)
size = re.compile(r"(?<=, )(12|13|14|15|19)(?=, (?:245, 245, 245|228, 228, 228))"
                  r"|(?<=, )(12|13|14|15|19)(?=\))(?=.*)|(?<=, )(12|13)(?=, (?:bw|r\.w|tw|b\.w|f\[i\]\.w|width))"
                  r"|(?<=ui_fit_text\(t, )(14|15)(?=, )")
out = []
for line in s[a:b].split("\n"):
    if "ui_icon" not in line and "ui_path_icon" not in line and "ui_theme_dot" not in line:
        if "ui_text_width" in line or "ui_fit_text" in line or "ui_cc_wrap" in line:
            line = size.sub(lambda m: str(int(m.group(0)) + 2), line)
        elif "ui_label" in line or "228, 228, 228" in line:
            line = re.sub(r"(?<=, )(12|13|14|15|19)(?=, (?:245, 245, 245|228, 228, 228))",
                          lambda m: str(int(m.group(0)) + 2), line)
    out.append(line)
s = s[:a] + "/* v110zr */\n" + "\n".join(out) + s[b:]

# 2. a little more room between lines
edit("y += 17, lines++", "y += 18, lines++")
edit("ui_label(tx, r->y + (two ? 20 : 26),", "ui_label(tx, r->y + (two ? 19 : 26),")
edit("ui_label(tx, r->y + 40, t,", "ui_label(tx, r->y + 41, t,")

# 3. ReCap folder blocks: wider text, icon and cross clear of the name
edit("w = FFMIN(ui_text_width(name, 13) +", "w = FFMIN(ui_text_width(name, 15) +")
edit("f[i].x + 18, f[i].y + 17, 16,", "f[i].x + 10, f[i].y + 17, 16,")
edit("f[i].x + f[i].w - 16, f[i].y + 17, 14,", "f[i].x + f[i].w - 22, f[i].y + 17, 14,")
edit("13, 228, 228, 228, 170);", "15, 228, 228, 228, 170);")
open(P, "w", encoding="utf-8").write(s)
print("v110zr applied")
