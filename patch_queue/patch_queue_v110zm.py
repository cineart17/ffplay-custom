#!/usr/bin/env python3
# v110zm: Controls cards (Scroll action, Auto-hide) as in the HTML mockup
# Run from ~/build/ffmpeg-6.1.1
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
if "v110zm" in s:
    sys.exit("v110zm is already applied, nothing changed")

def edit(old, new):
    global s
    if s.count(old) != 1:
        sys.exit("FAILED (%d matches), nothing written: %s" % (s.count(old), old[:70]))
    s = s.replace(old, new)

# two more cards in the table
edit('int n; const char *opt[3], *ic[3]; } ui_cc[4] = {', 'int n; const char *opt[3], *ic[3]; } ui_cc[6] = {')
edit('''      { "M7 5l12 7-12 7z", "M4 6h11M4 12h11M4 18h7M19 14v6M16 17h6" } },
};''', '''      { "M7 5l12 7-12 7z", "M4 6h11M4 12h11M4 18h7M19 14v6M16 17h6" } },
    /* v110zm: 204 Scroll action, 205 Auto-hide */
    { "Scroll action", "Mouse wheel and two-finger swipes.", "M12 3a6 6 0 00-6 6v6a6 6 0 0012 0V9a6 6 0 00-6-6zM12 7v4", 3,
      { "Seek", "Volume", "Navigate" },
      { "M4 7l7 5-7 5zM13 7l7 5-7 5z", "M4 9h4l5-4v14l-5-4H4zM17 9a4 4 0 010 6",
        "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z" } },
    { "Auto-hide after", "Controls and cursor, when idle.", "M12 3a9 9 0 100 18 9 9 0 000-18zM12 7v5l4 2", 0 },
};''')

# which choice is on
edit('''    if (c == 3)
        return cfg_drop_add != 0;''', '''    if (c == 3)
        return cfg_drop_add != 0;
    if (c == 4) {
        char text[160];

        ui_dot_info(UI_CH_ROW, &v, text, sizeof(text));
        return v;
    }
    if (c == 5) {
        for (i = 0; i < 9; i++)
            if (cfg_hide_delay >= (int64_t)ui_hide_steps[i] * 1000000)
                v = i;
        return v;
    }''')

# drawing: both slider cards share one path
edit('''    if (c == 1) {                               /* the slider and its value */''',
     '''    if (c == 1 || c == 5) {                     /* the slider and its value */
        int max = c == 1 ? 5 : 8;
        char val[16];''')
edit('''        ui_label(r->x + r->w - 14 - ui_text_width(mins[v], 19), r->y + 31, mins[v], 19, 255, 255, 255, a);
        k.x = t.x + (t.w - k.w) * v / 5;''', '''        if (c == 1)
            snprintf(val, sizeof(val), "%s", mins[v]);
        else
            snprintf(val, sizeof(val), "%d s", ui_hide_steps[v]);
        ui_label(r->x + r->w - 14 - ui_text_width(val, 19), r->y + 31, val, 19, 255, 255, 255, a);
        k.x = t.x + (t.w - k.w) * v / max;''')

# clicks and drags
edit('''    if (c == 1) {
        if (cfg_resume && y >= r->y + 70) {''', '''    if (c == 5) {
        if (y >= r->y + 70) {
            int v = av_clip(((x - r->x - 14) * 8 + (r->w - 28) / 2) / FFMAX(r->w - 28, 1), 0, 8);

            if (cfg_hide_delay != (int64_t)ui_hide_steps[v] * 1000000) {
                cfg_hide_delay = (int64_t)ui_hide_steps[v] * 1000000;
                settings_save();
            }
        }
        return;
    }
    if (c == 1) {
        if (cfg_resume && y >= r->y + 70) {''')
edit('''        if (c == 0) {
            cfg_resume = i != 0;''', '''        if (c == 4) {
            ui_pref_choose(UI_CH_ROW, i);
        } else if (c == 0) {
            cfg_resume = i != 0;''')

# switch the old large tiles off
edit('''static int ui_pg_tiles_on(void)
{
    return !ui_theme_mode && ui_pref_sub < 0 && !ui_ps_q[0];''', '''static int ui_pg_tiles_on(void)
{
    return 0;                   /* v110zm: every section uses cards now */''')

# place the two cards at the top of Controls
edit('''                    if (q % 2)
                        y += UI_CARD_H + 10;
                }
        }''', '''                    if (q % 2)
                        y += UI_CARD_H + 10;
                }
            if (c == SC_CONTROLS && n + 1 < max) {      /* v110zm: one row of two cards */
                for (int q = 0; q < 2; q++) {
                    it[n].row = UI_CC + 4 + q;
                    it[n].y = y;
                    it[n].h = UI_CARD_H;
                    it[n].col = q;
                    it[n++].cols = 2;
                }
                y += UI_CARD_H + 10;
            }
        }
        if (!ui_theme_mode && !ui_ps_q[0] && (s->row == 1 || s->row == UI_CH_ROW))
            continue;                                   /* v110zm: shown as cards above */''')
# the two moved rows must not break a line of switch cards, and Window needs room for its title
edit('''        if (col && !ui_is_card(s->row)) {       /* close an unfinished line of cards */''',
     '''        if (col && !ui_is_card(s->row) && s->row != 1 && s->row != UI_CH_ROW) {       /* close an unfinished line of cards */''')
edit('''            if (c != SC_GENERAL)
                y += 40;                /* v110zk: the section title */''', '''            y += 40;                    /* v110zk: the section title */''')
open(P, "w", encoding="utf-8").write(s)
print("v110zm applied")
