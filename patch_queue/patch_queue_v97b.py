#!/usr/bin/env python3
# v97b: end-of-queue wording, per-tab choice shows its real value, "Crossfade" again.
# Run from ~/build/ffmpeg-6.1.1
import sys

P = "fftools/ffplay.c"
src = open(P, encoding="utf-8").read()
fail = 0

def edit(name, old, new, count=1):
    global src, fail
    if old in new and new in src:
        print("already there ", name)
    elif src.count(old) == count:
        src = src.replace(old, new)
        print("ok            ", name)
    elif old not in src and new in src:
        print("already there ", name)
    else:
        print("FAILED        ", name, "(found %d, wanted %d)" % (src.count(old), count))
        fail += 1

edit("crossfade: name table",
     '"Crossfade between media", "Sleep timer",', '"Crossfade", "Sleep timer",')
edit("crossfade: slider column",
     'ui_text_width("Crossfade between media", 18)', 'ui_text_width("Playback speed", 18)')
edit("crossfade: panel label",
     'row ? "Sleep timer" : "Crossfade between media"', 'row ? "Sleep timer" : "Crossfade"')

edit("preferences: Quit label",
     'snprintf(store[2], 32, "Quit");', 'snprintf(store[2], 32, "Quit when all done");')

edit("preferences: line follows the choice",
     'snprintf(hint, sizeof(hint), "%s", ui_pref_hint[i]);',
     '''snprintf(hint, sizeof(hint), "%s", i != 6 ? ui_pref_hint[i] :         /* v97b: says what the choice does with several tabs */
                     cfg_queue_end == 2 ? "A finished tab closes; the player quits once no tab has anything left to play." :
                     cfg_queue_end == 1 ? "Only the finished tab closes. If it is the only tab, it stays open." :
                                          "The finished tab stays open. Other tabs are not affected.");''')

edit("tab: comment on end_over",
     "0 = what Preferences says, 1 = Stay, 2 = Close tab */",
     "0 = what Preferences says, 1 = Stay, 2 = Close tab, 3 = Quit when all done */")

edit("tab: a click goes to the next real choice",
     "cur_tab->end_over = (cur_tab->end_over + 1) % 3;",
     "cur_tab->end_over = (ui_end_action_cur() + 1) % 3 + 1;     /* v97b: from what is shown to the next one */")

edit("tab: declare helper",
     "static void ui_tabopt_flip(int i)\n{",
     "static int ui_end_action_cur(void);             /* v97b */\n\nstatic void ui_tabopt_flip(int i)\n{")

edit("tab: show the real value",
     '''static const char *const nm[3] = { "Same as Preferences", "Keep tab open", "Close tab" };
        const char *v = nm[av_clip(cur_tab->end_over, 0, 2)];''',
     '''static const char *const nm[3] = { "Keep tab open", "Close tab", "Quit when all done" };
        const char *v = nm[ui_end_action_cur()];    /* v97b: what will happen, not where it comes from */''')

edit("end action: the tab's own Quit",
     '''    if (t->end_over == 1)
        a = 0;
    else if (t->end_over == 2)
        a = 1;
    return a;
}''',
     '''    if (t->end_over > 0)
        a = av_clip(t->end_over - 1, 0, 2);
    return a;
}

static int ui_end_action_cur(void)              /* v97b */
{
    return ui_end_action(cur_tab);
}''')

if fail:
    sys.exit("%d edit(s) failed, nothing written" % fail)
open(P, "w", encoding="utf-8").write(src)
print("v97b applied")
