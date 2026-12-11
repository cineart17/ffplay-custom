#!/usr/bin/env python3
# v100k: clears the 12 remaining compiler warnings (no change in behaviour)
import re, sys

F = "fftools/ffplay.c"
src = open(F, encoding="utf-8").read()
if "v100k" in src:
    sys.exit("Already applied")
if "ui_pip_ms_ok" not in src:
    sys.exit("v100j is not in this file: apply patch_queue_v100j.py first")


def patch(name, old, new, count=1):
    """Replace old with new everywhere, but only if it is found exactly `count` times."""
    global src
    n = src.count(old)
    if n != count:
        sys.exit(f"FAIL {name}: found {n}, wanted {count} (nothing written)")
    src = src.replace(old, new)
    print("ok:", name)


def find_func(name):
    """Find a function definition. Returns (start, start of body, end of closing brace line)."""
    pat = r"^static [^\n]*\b" + name + r"\([^\n]*\n\{\n"
    found = list(re.finditer(pat, src, re.M))
    if len(found) != 1:
        sys.exit(f"FAIL {name}: found {len(found)} definitions, wanted 1 (nothing written)")
    m = found[0]
    end = src.index("\n}\n", m.end()) + 3          # the first "}" at the start of a line closes the function
    return m.start(), m.end(), end


def in_func(name, fn, old, new):
    """Replace old with new, once, inside the function fn only."""
    global src
    a, b, c = find_func(fn)
    body = src[b:c]
    if body.count(old) != 1:
        sys.exit(f"FAIL {name}: found {body.count(old)} in {fn}, wanted 1 (nothing written)")
    src = src[:b] + body.replace(old, new) + src[c:]
    print("ok:", name)


def drop_later_decl(name, fn):
    """The same prototype is written twice: remove the later copy."""
    global src
    pat = r"^static [^\n(]*\b" + fn + r"\([^\n]*\);[^\n]*\n"
    found = list(re.finditer(pat, src, re.M))
    if len(found) != 2:
        sys.exit(f"FAIL {name}: found {len(found)} prototypes, wanted 2 (nothing written)")
    m = found[1]
    src = src[:m.start()] + src[m.end():]
    print("ok:", name)


def hoist_decl(name, fn, decl):
    """Move a declaration that sits after statements to the top of the function (C90 rule)."""
    global src
    a, b, c = find_func(fn)
    body = src[b:c]
    line = "\n" + decl + "\n"
    if body.count(line) != 1:
        sys.exit(f"FAIL {name}: found {body.count(line)} in {fn}, wanted 1 (nothing written)")
    body = body.replace(line, "\n", 1)
    src = src[:b] + decl + "\n" + body + src[c:]
    print("ok:", name)


def drop_func(name, fn):
    """Remove a function nobody calls (the compiler said: defined but not used), and its prototype."""
    global src
    # first take out any prototype line, e.g. "static int fn(void);   /* note */"
    src = re.sub(r"^static [^\n(]*\b" + fn + r"\([^\n]*\);[^\n]*\n", "", src, flags=re.M)
    n = len(re.findall(r"\b" + fn + r"\b", src))
    if n != 1:
        sys.exit(f"FAIL {name}: {fn} appears {n} times, wanted 1 (nothing written)")
    a, b, c = find_func(fn)
    if src[c:c + 1] == "\n":
        c += 1                                      # also remove the blank line after it
    src = src[:a] + src[c:]
    print("ok:", name)


# 1. prototypes that were written twice
drop_later_decl("dup ui_tv_on", "ui_tv_on")
drop_later_decl("dup stream_cycle_channel", "stream_cycle_channel")
drop_later_decl("dup toggle_mute", "toggle_mute")
patch("dup ui_ly vars", "static int ui_ly_n, ui_ly_nr, ui_ly_timed, ui_ly_w, ui_ly_px;",
      "static int ui_ly_nr, ui_ly_w, ui_ly_px;")

# 2. variables that are never used
in_func("unused shown", "ui_ps_draw", "    char shown[UI_PS_MAX + 1];\n", "")
in_func("unused n", "ui_ms_draw", "int i, x, n, cw = 0, ch = 0,", "int i, x, cw = 0, ch = 0,")
in_func("unused tx", "ui_ms_draw", "(W - cx - side) * 8 / 10, tx;", "(W - cx - side) * 8 / 10, tx av_unused;")

# 3. a declaration after statements
hoist_decl("decl k up", "ui_pip_free_window", "    int k;")

# 4. functions nobody calls
drop_func("drop ui_spk_icon", "ui_spk_icon")
drop_func("drop ui_end_action_cur", "ui_end_action_cur")

# 5. snprintf: cap the text so it always fits in line[1024]
in_func("snprintf cap", "ui_st_layout", 'snprintf(line, sizeof(line), "%s", trial);',
        'snprintf(line, sizeof(line), "%.1023s", trial);   /* v100k: cap at the size of line */')

open(F, "w", encoding="utf-8").write(src)
print("Done: v100k")
