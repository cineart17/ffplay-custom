#!/usr/bin/env python3
# v103t: repeat and shuffle buttons at the two ends of the menu card's transport row. Needs v103s.
# Run from ~/build/ffmpeg-6.1.1
import sys

P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
edits = 0

if "UI_ROW_SHUF" in s:
    sys.exit("Already applied: v103t")
if "UI_CARD_HEAD" not in s:
    sys.exit("FAILED (nothing written): v103s is not applied")


def edit(name, old, new):
    global s, edits
    n = s.count(old)
    if n != 1:
        sys.exit("FAILED (nothing written): %s: expected 1 match, found %d" % (name, n))
    s = s.replace(old, new)
    edits += 1


# two new buttons in the card
edit("ids", """#define UI_ROW_N      16
""", """#define UI_ROW_SHUF   16        /* v103t: the two ends of the transport row */
#define UI_ROW_REP    17
#define UI_ROW_N      18
#define UI_CARD_SIDE  44        /* v103t: the width of the repeat and shuffle buttons */
""")

# where they sit: repeat at the left end, shuffle at the right end
edit("layout", """        ui_menu_add(l, UI_ROW_NEXT, UI_MK_TR, x + w / 2 + 44, y, 56, tr);
""", """        ui_menu_add(l, UI_ROW_NEXT, UI_MK_TR, x + w / 2 + 44, y, 56, tr);
        ui_menu_add(l, UI_ROW_REP, UI_MK_TR, x, y, UI_CARD_SIDE, tr);                          /* v103t */
        ui_menu_add(l, UI_ROW_SHUF, UI_MK_TR, x + w - UI_CARD_SIDE, y, UI_CARD_SIDE, tr);      /* v103t */
""")

# drawing: lit in the bar colour while on, a small 1 for repeat one, a tooltip that says the state
edit("draw", """            } else {
                ui_icon(id == UI_ROW_PREV ? UI_IC_T_PREV : UI_IC_T_NEXT, cx - 13, cy - nud / 2, 26, 245, 245, 245, a);
            }
            if (hot)
""", """            } else if (id == UI_ROW_SHUF || id == UI_ROW_REP) {     /* v103t */
                int on = id == UI_ROW_SHUF ? q_shuffle != 0 : q_repeat != 0;
                int icon = id == UI_ROW_SHUF ? UI_IC_SHUFFLE : q_repeat == 2 ? UI_IC_REPEAT1 : UI_IC_REPEAT;

                ui_icon(icon, cx - 14, cy - nud / 2, 28, on ? ar : 235, on ? ag : 235, on ? ab : 235,
                        on || hot ? 255 : 150);
                if (hot)
                    ui_tip(&r, id == UI_ROW_SHUF ? (q_shuffle ? "Shuffle: on" : "Shuffle: off") :
                           q_repeat == 2 ? "Repeat: one" : q_repeat ? "Repeat: all" : "Repeat: off");
            } else {
                ui_icon(id == UI_ROW_PREV ? UI_IC_T_PREV : UI_IC_T_NEXT, cx - 13, cy - nud / 2, 26, 245, 245, 245, a);
            }
            if (hot && id != UI_ROW_SHUF && id != UI_ROW_REP)
""")

# clicks: the menu stays open
edit("action", """    case UI_ROW_PREV:
    case UI_ROW_NEXT:
""", """    case UI_ROW_SHUF:                               /* v103t */
        queue_set_shuffle(!q_shuffle);
        return;
    case UI_ROW_REP:                                /* v103t: off, all, one */
        q_repeat = (q_repeat + 1) % 3;
        return;
    case UI_ROW_PREV:
    case UI_ROW_NEXT:
""")

open(P, "w", encoding="utf-8").write(s)
print("Done: %d edits" % edits)
