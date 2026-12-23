#!/usr/bin/env python3
# v103v: menu card order: header, transport, tiles, rows, then Preferences and Quit as two boxes. Needs v103t.
# Run from ~/build/ffmpeg-6.1.1
import sys

P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
edits = 0

if "UI_MK_BOX" in s:
    sys.exit("Already applied: v103v")
if "UI_ROW_SHUF" not in s:
    sys.exit("FAILED (nothing written): v103t is not applied")


def edit(name, old, new):
    global s, edits
    n = s.count(old)
    if n != 1:
        sys.exit("FAILED (nothing written): %s: expected 1 match, found %d" % (name, n))
    s = s.replace(old, new)
    edits += 1


# a new kind of item: a short box with the icon beside the name
edit("kind", "enum { UI_MK_ROW, UI_MK_TILE, UI_MK_INFO, UI_MK_TR };",
     "enum { UI_MK_ROW, UI_MK_TILE, UI_MK_INFO, UI_MK_TR, UI_MK_BOX };")

# the new order of the card: replace everything from the height sum to the end of the layout
start = "    total = UI_CARD_PAD + (hh ? hh + 8 : 0) + th"
end = "/* The row under the mouse (-1 = none) */"
if s.count(start) != 1 or s.count(end) != 1:
    sys.exit("FAILED (nothing written): layout: not found")
a = s.index(start)
b = s.index(end)
s = s[:a] + """    bh = l->compact ? 36 : 46;                  /* v103v: the Preferences and Quit boxes */
    total = UI_CARD_PAD + (hh ? hh + 8 : 0) + (l->playing ? tr + 8 : 0) + th + 8 + (l->playing ? 4 * rh + 16 : 0) + bh +
            UI_CARD_PAD;
    w = FFMIN(UI_CARD_W, ww - 16);
    l->card = ui_card_place(ww, wh, w, FFMIN(total, FFMAX(wh - 16, 80)));
    ui_menu_max = total - l->card.h;
    ui_menu_scroll = av_clip(ui_menu_scroll, 0, ui_menu_max);
    x = l->card.x + UI_CARD_PAD;
    w = l->card.w - 2 * UI_CARD_PAD;
    y = l->card.y + UI_CARD_PAD - ui_menu_scroll;
    if (l->playing) {
        /* the header */
        l->head.x = x;
        l->head.y = y;
        l->head.w = w;
        l->head.h = hh;
        ui_menu_add(l, UI_ROW_INFO, UI_MK_INFO, x + w - 34, y + (hh - 34) / 2, 34, 34);
        y += hh + 8;
        /* v103v: the transport row, right under the header */
        ui_menu_add(l, UI_ROW_PREV, UI_MK_TR, x + w / 2 - 100, y, 56, tr);
        ui_menu_add(l, UI_ROW_PAUSE, UI_MK_TR, x + w / 2 - tr / 2, y, tr, tr);
        ui_menu_add(l, UI_ROW_NEXT, UI_MK_TR, x + w / 2 + 44, y, 56, tr);
        ui_menu_add(l, UI_ROW_REP, UI_MK_TR, x, y, UI_CARD_SIDE, tr);
        ui_menu_add(l, UI_ROW_SHUF, UI_MK_TR, x + w - UI_CARD_SIDE, y, UI_CARD_SIDE, tr);
        y += tr + 8;
    }
    {
        static const int ids[4] = { UI_ROW_OPEN, UI_ROW_QUEUE, UI_ROW_PIP, UI_ROW_PLAY };
        static const int idle_ids[4] = { UI_ROW_OPEN, UI_ROW_RECENT, UI_ROW_QUEUE, UI_ROW_PLAY };
        int tw = (w - 3 * 8) / 4;

        for (i = 0; i < 4; i++)
            ui_menu_add(l, l->playing ? ids[i] : idle_ids[i], UI_MK_TILE, x + i * (tw + 8), y, i == 3 ? w - 3 * (tw + 8) : tw, th);
        y += th + 8;
    }
    if (l->playing) {
        static const int ids[4] = { UI_ROW_SUBS, UI_ROW_SPEED, UI_ROW_SLEEP, UI_ROW_PLADD };

        l->group.x = x;
        l->group.y = y;
        l->group.w = w;
        l->group.h = 4 * rh + 8;
        for (i = 0; i < 4; i++)
            ui_menu_add(l, ids[i], UI_MK_ROW, x, y + 4 + i * rh, w, rh);
        y += l->group.h + 8;
    }
    /* v103v: Preferences on the left, Quit on the right */
    ui_menu_add(l, UI_ROW_PREFS, UI_MK_BOX, x, y, (w - 8) / 2, bh);
    ui_menu_add(l, UI_ROW_QUIT, UI_MK_BOX, x + (w - 8) / 2 + 8, y, w - 8 - (w - 8) / 2, bh);
}

""" + s[b:]
edits += 1

edit("height var", "    int i, x, y, w, hh, th, rh, tr, total;\n", "    int i, x, y, w, hh, th, rh, tr, bh, total;\n")

# the line above the old transport row is gone
edit("no line", """        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 40);
        SDL_RenderFillRect(renderer, &l.sep);
""", "")

# drawing a box: the same fill and corners as the tiles, icon and name centred
edit("draw box", """        } else if (m->kind == UI_MK_INFO) {
""", """        } else if (m->kind == UI_MK_BOX) {          /* v103v */
            const char *t = ui_menu_text(id);
            int tw = ui_text_width(t, 16), left = cx - (18 + 10 + tw) / 2, up = nud / 2;

            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 16);
            ui_rr_fill(&r, 14);
            ui_icon(id == UI_ROW_PREFS ? UI_IC_GEAR : UI_IC_POWER, left, cy - up, 18, 245, 245, 245, a);
            ui_label(left + 28, cy - up, t, 16, 245, 245, 245, a);
            if (hot)
                ui_tip(&r, id == UI_ROW_PREFS ? "Preferences  Ctrl+," : cfg_tabs && ui_ntabs > 1 ? "Close tab  Ctrl+W" : "Quit  Q");
        } else if (m->kind == UI_MK_INFO) {
""")

open(P, "w", encoding="utf-8").write(s)
print("Done: %d edits" % edits)
