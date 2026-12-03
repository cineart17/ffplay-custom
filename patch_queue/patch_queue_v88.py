#!/usr/bin/env python3
# patch_queue_v88.py  -  ffplay-custom v88
#
# On top of v87. Two small things:
#   1. Tabs / Classic moves from the right-click menu to the Preferences page (General > Interface layout).
#   2. The tab cards get rounded corners that follow the Roundness setting (100 = as round as a tab can be, 0 = square).
#
# Run it inside ~/build/ffmpeg-6.1.1:
#     python3 ../patch_queue_v88.py            (edits fftools/ffplay.c)
#     python3 ../patch_queue_v88.py path/to/ffplay.c
# A second run changes nothing. A failed edit prints FAILED and nothing is written.

import sys

PATH = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
orig = src
done = 0
changed = 0
failed = 0


def edit(name, old, new):
    """Replace `old` (must be there exactly once) with `new`. Already applied = skipped."""
    global src, done, changed, failed
    done += 1
    n = src.count(old)
    if n == 1 and not (old in new and new in src):
        src = src.replace(old, new)
        changed += 1
        print("  ok      %s" % name)
    elif (n == 0 and (not new or new in src)) or n == 1:
        print("  already %s" % name)
    else:
        failed += 1
        print("  FAILED  %s (found %d times)" % (name, n))


# ---------------------------------------------------------------- 1. the Interface layout row in Preferences
# The settings table: the tabs setting moves to the end of General and gets a name on the page.
edit("table: the old tabs entry goes",
r'''    { "tabs", ST_BOOL, &cfg_tabs, 1, 0, 1, 0,
      "1 = browser-style tabs in the title bar, 0 = the classic layout (one tab, no strip). Right-click > Interface switches it" },
''',
"")

edit("table: Interface layout, last row of General",
r'''      "Scroll action", SC_GENERAL, 6 },
''',
r'''      "Scroll action", SC_GENERAL, 6 },
    { "tabs", ST_BOOL, &cfg_tabs, 1, 0, 1, 0,
      "1 = browser-style tabs in the title bar, 0 = the classic layout (one tab, no strip). Preferences > Interface layout switches it",
      "Interface layout", SC_GENERAL, 14 },
''')

edit("prefs: one more row (14)",
r'''#define UI_PREF_ROWS 14 ''',
r'''#define UI_PREF_ROWS 15 ''')

edit("prefs: the name of row 14",
r'''"Interface style", "Colour picker", "Control bar"
};''',
r'''"Interface style", "Colour picker", "Control bar",
    "Interface layout"
};''')

edit("prefs: the choices of row 14 (Tabs, Classic)",
r'''    default:                                    /* the switches: Off and On */
        snprintf(store[0], 20, "Off");''',
r'''    case 15:                                    /* v88: Interface layout */
        snprintf(store[0], 20, "Tabs");
        snprintf(store[1], 20, "Classic");
        n = 2;
        *sel = cfg_tabs ? 0 : 1;
        break;
    default:                                    /* the switches: Off and On */
        snprintf(store[0], 20, "Off");''')

edit("prefs: picking a choice of row 14",
r'''    case 12: cfg_solid = idx != 0; break;       /* v83: Interface style: Glass or Solid */
''',
r'''    case 12: cfg_solid = idx != 0; break;       /* v83: Interface style: Glass or Solid */
    case 15: cfg_tabs = idx == 0; break;        /* v88: Interface layout: Tabs or Classic (the other tabs wait, paused) */
''')

edit("prefs: search words for rows 13 and 14",
r'''    "colour color picker hex rgb hue seek volume glass accent follow swatches recent preview"    /* 12 Colour picker */
};''',
r'''    "colour color picker hex rgb hue seek volume glass accent follow swatches recent preview",   /* 12 Colour picker */
    "control bar buttons layout drag play pause skip mute elements order",                      /* 13 Control bar */
    "interface layout tabs classic strip browser title bar"                                      /* 14 Interface layout */
};''')

edit("prefs: icon of row 14",
r'''UI_IC_DROP, UI_IC_EXPAND, UI_IC_GEAR, UI_IC_DROP, UI_IC_SKIP };''',
r'''UI_IC_DROP, UI_IC_EXPAND, UI_IC_GEAR, UI_IC_DROP, UI_IC_SKIP, UI_IC_FILE };''')

# The menu goes back to its rows without Interface (Media Info and Close tab stay as in v87).
edit("menu: five rows again",
r'''#define UI_MENU_ITEMS 6         /* rows the menu can have (v87: Interface is the sixth) */''',
r'''#define UI_MENU_ITEMS 5         /* rows in the menu */''')

edit("menu: no Interface row id",
r'''#define UI_ROW_IFACE 5          /* v87: Tabs / Classic */
''',
"")

edit("menu: labels",
r'''"Preferences...", "Quit", "Interface" };''',
r'''"Preferences...", "Quit" };''')

edit("menu: row list",
r'''    ui_menu_id[n++] = UI_ROW_IFACE;
''',
"")

edit("menu: row text",
r'''    if (id == UI_ROW_IFACE)
        return cfg_tabs ? "Interface: Tabs" : "Interface: Classic";
''',
"")

edit("menu: comment",
r'''are open (the classic layout always has Quit), and Interface switches between the tabs and the classic layout. ui_menu_id[]''',
r'''are open (the classic layout always has Quit). The tabs / classic switch is in Preferences. ui_menu_id[]''')

edit("menu: icons",
r'''UI_IC_GEAR, UI_IC_POWER, UI_IC_FILE };''',
r'''UI_IC_GEAR, UI_IC_POWER };''')

edit("menu action: no Interface",
r'''    } else if (item == UI_ROW_IFACE) {
        ui_iface_toggle();          /* v87: tabs or the classic layout */
    } else if (cfg_tabs && ui_ntabs > 1) {''',
r'''    } else if (cfg_tabs && ui_ntabs > 1) {''')

edit("no toggle prototype",
r'''static void ui_iface_toggle(void);
''',
"")

edit("no toggle function",
r'''static void ui_iface_toggle(void)               /* right-click > Interface: tabs or classic (the other tabs wait, paused) */
{
    cfg_tabs = !cfg_tabs;
    settings_save();
    if (cur_tab->is)
        cur_tab->is->force_refresh = 1;
}

''',
"")

# ---------------------------------------------------------------- 2. rounded tab cards
edit("rounded card helper",
r'''static void ui_tabs_draw(int w, int cy)
{''',
r'''/* v88: a tab's card, filled in the current draw color. The corners are 9 px round at Roundness 100 and square at 0 (the same
   setting as the menus, the bars and the panels), like the tabs of a browser. */
static void ui_tab_card(const SDL_Rect *t)
{
    double rad = FFMIN(FFMIN(t->h, t->w) / 2.0, 9.0) * ui_round_k();
    int row;

    for (row = 0; row < t->h; row++) {
        double e = FFMIN(row + 0.5, t->h - row - 0.5);          /* row centre to the nearest top or bottom edge */
        int inset = e < rad ? (int)(rad - sqrt(rad * rad - (rad - e) * (rad - e)) + 0.5) : 0;
        SDL_Rect line = { t->x + inset, t->y + row, t->w - 2 * inset, 1 };

        if (line.w > 0)
            SDL_RenderFillRect(renderer, &line);
    }
}

static void ui_tabs_draw(int w, int cy)
{''')

edit("rounded card: the card and the accent line",
r'''        bg.x = tx + 2;
        bg.y = 4;
        bg.w = L.tw - 4;
        bg.h = UI_TB_H - 4;
        if (active || over) {                   /* a soft light card for the current tab, a fainter one under the mouse */
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, active ? 46 : 22);
            SDL_RenderFillRect(renderer, &bg);
        }
        if (active) {                           /* the accent line under the current tab */
            bg.y = UI_TB_H - 2;
            bg.h = 2;
            SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255),
                                   av_clip(cfg_bar_b + 40, 0, 255), 235);
            SDL_RenderFillRect(renderer, &bg);
        }''',
r'''        bg.x = tx + 2;
        bg.y = 3;
        bg.w = L.tw - 4;
        bg.h = UI_TB_H - 6;
        if (active || over) {                   /* a soft light rounded card for the current tab, a fainter one under the mouse */
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, active ? 46 : 22);
            ui_tab_card(&bg);
        }
        if (active) {                           /* the accent line along the bottom of the current tab, inside its round corners */
            int in = (int)(FFMIN(FFMIN(bg.h, bg.w) / 2.0, 9.0) * ui_round_k() + 0.5);

            bg.x += in + 2;
            bg.w -= 2 * (in + 2);
            bg.y = bg.y + bg.h - 2;
            bg.h = 2;
            SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255),
                                   av_clip(cfg_bar_b + 40, 0, 255), 235);
            if (bg.w > 0)
                SDL_RenderFillRect(renderer, &bg);
        }''')

# ---------------------------------------------------------------- write
if failed:
    print("\n%d of %d edits FAILED: nothing was written" % (failed, done))
    sys.exit(1)
if src != orig:
    open(PATH, "w", encoding="utf-8").write(src)
print("\n%d edits, %d applied now, %d were already in" % (done, changed, done - changed))
