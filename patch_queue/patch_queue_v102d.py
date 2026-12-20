#!/usr/bin/env python3
# patch_queue_v102d.py - on top of v102c.
#   1. File picker: its right-click menus get icons (play, next, plus, playlist, ...) and every list row nudges under the
#      mouse like the other lists: the sidebar (arrow, icon, name), the file rows (tick box, icon, name) and the menus.
#   2. The "Add to playlist" chooser rows and the Preferences category sidebar nudge too.
#   3. The sleep marker in the queue panel is the moon icon (as in the Sleep menu) instead of the letters Zz.
# Run in ~/build:  python3 patch_queue_v102d.py     (a second run changes nothing)
import os, sys

SRC = os.path.expanduser("~/build/ffmpeg-6.1.1/fftools/ffplay.c")
text = open(SRC, encoding="utf-8").read()
failed = 0

def edit(label, old, new):
    """Replace old by new once. Already applied: skipped. Anything else: FAILED."""
    global text, failed
    n = text.count(old)
    if text.count(new) == 1:
        print("already  ", label)
    elif n == 1:
        text = text.replace(old, new)
        print("ok       ", label)
    else:
        print("FAILED   ", label, "(found %d times)" % n)
        failed += 1

edit('picker menu: icons, nudge',
r'''static void ui_pk_cm_draw(void)
{
    SDL_Rect r;
    int i;
''',
r'''/* v102d: the icon of a row of the picker menus (the Sort choices have none: the one that is on has its arrow) */
static int ui_pk_cm_icon(int act)
{
    switch (act) {
    case UI_PK_A_PLAY:
    case UI_PK_A_PLPLAY:
        return UI_IC_T_PLAY;
    case UI_PK_A_NEXT:
        return UI_IC_T_NEXT;
    case UI_PK_A_ADD:
    case UI_PK_A_PLADD:
        return UI_IC_PLUS;
    case UI_PK_A_NEWTAB:
        return UI_IC_OPEN;
    case UI_PK_A_PL:
        return UI_IC_PLAYLIST;
    case UI_PK_A_RMPL:
        return UI_IC_X;
    case UI_PK_A_PLREN:
        return UI_IC_TSIZE;
    case UI_PK_A_PLDEL:
        return UI_IC_TRASH;
    default:
        return -1;
    }
}

static void ui_pk_cm_draw(void)
{
    SDL_Rect r;
    int i;
    static double nud_v[6];                     /* v102d: the nudge of the rows */
    static int64_t nud_t = 0;
    double dt = ui_nud_dt(&nud_t);
''')

edit('picker menu: the row',
r'''        ui_label(row.x + 14, row.y + row.h / 2, ui_pk_cm_lab[i], 16, 245, 245, 245, i == ui_pk_cm_hot || on ? 255 : 215);
''',
r'''        {                                       /* v102d: an icon before the name, and the nudge */
            int nud = ui_nudge(&nud_v[i], i == ui_pk_cm_hot, dt), ic = ui_pk_cm_icon(ui_pk_cm_act[i]);

            if (ic >= 0)
                ui_icon(ic, row.x + 14 + nud, row.y + row.h / 2, 18, 245, 245, 245, i == ui_pk_cm_hot ? 255 : 200);
            ui_label(row.x + 14 + (ic >= 0 ? UI_Q_ICW : 0) + nud, row.y + row.h / 2, ui_pk_cm_lab[i], 16, 245, 245, 245,
                     i == ui_pk_cm_hot || on ? 255 : 215);
        }
''')

edit('picker menu: a wider playlist menu (room for the icon)',
r'''    ui_pk_cm_kind = 2;
    ui_pk_cm_w = 250;''',
r'''    ui_pk_cm_kind = 2;
    ui_pk_cm_w = 300;                           /* v102d: room for the icons */''')

edit('picker menu: a wider item menu',
r'''    ui_pk_cm_kind = 0;
    ui_pk_cm_w = 250;''',
r'''    ui_pk_cm_kind = 0;
    ui_pk_cm_w = 280;                           /* v102d: room for the icons */''')

edit('picker: state',
r'''    int64_t cbud;
    time_t now = time(NULL);

    if (!ui_pk_open)
        return;
''',
r'''    int64_t cbud;
    time_t now = time(NULL);
    static double nud_tree[64], nud_row[64];    /* v102d: the nudge of the sidebar and of the list rows */
    static int64_t nud_t = 0;
    double pdt;
    int nud;

    if (!ui_pk_open)
        return;
    pdt = ui_nud_dt(&nud_t);
''')

edit('picker: sidebar rows nudge',
r'''            on = mounted && nd->path[0] && !strcmp(nd->path, ui_pk_loc_now());
            r.x = L.side.x + 6;''',
r'''            on = mounted && nd->path[0] && !strcmp(nd->path, ui_pk_loc_now());
            nud = ui_nudge(&nud_tree[i & 63], i == ui_pk_hnode, pdt);       /* v102d: the arrow, icon and name nudge */
            ix += nud;
            r.x = L.side.x + 6;''')

edit('picker: list rows nudge',
r'''        cy = sy + UI_PK_ROW / 2;
        tx = sx + 16;
        right = sx + w->r.w - 22;
''',
r'''        cy = sy + UI_PK_ROW / 2;
        tx = sx + 16;
        right = sx + w->r.w - 22;
        nud = ui_nudge(&nud_row[i & 63], i == ui_pk_hrow, pdt);     /* v102d: the tick box, icon and name nudge */
        tx += nud;
''')

edit('playlist chooser: state',
r'''    int64_t now = av_gettime_relative();

    if (ui_apl_open) {
        r = ui_apl_rect();''',
r'''    int64_t now = av_gettime_relative();
    static double nud_v[UI_APL_VIS + 1];        /* v102d: the nudge of the rows */
    static int64_t nud_t = 0;
    double dt = ui_nud_dt(&nud_t);
    int nud;

    if (ui_apl_open) {
        r = ui_apl_rect();''')

edit('playlist chooser: rows nudge',
r'''                ui_icon(row == 0 ? UI_IC_PLNEW : UI_IC_PLAYLIST, r.x + 30, ry + UI_APL_ROW / 2, 18, 240, 240, 240, hot ? 255 : 190);
                ui_label(r.x + 58, ry + UI_APL_ROW / 2, t, 18, 240, 240, 240, hot ? 255 : 210);
''',
r'''                nud = ui_nudge(&nud_v[i], hot, dt);             /* v102d */
                ui_icon(row == 0 ? UI_IC_PLNEW : UI_IC_PLAYLIST, r.x + 30 + nud, ry + UI_APL_ROW / 2, 18, 240, 240, 240, hot ? 255 : 190);
                ui_label(r.x + 58 + nud, ry + UI_APL_ROW / 2, t, 18, 240, 240, 240, hot ? 255 : 210);
''')

edit('Preferences sidebar: state',
r'''static double ui_pref_hv[UI_PREF_ROWS];     /* v47: 0 to 1: how far the title of each row has moved for the mouse on it */
''',
r'''static double ui_pref_hv[UI_PREF_ROWS];     /* v47: 0 to 1: how far the title of each row has moved for the mouse on it */
static double ui_cat_nud[16];                  /* v102d: the same for the categories of the sidebar */
''')

edit('Preferences sidebar: nudge',
r'''int on = c == ui_prefs_cat && !ui_ps_q[0], hot = c == ui_prefs_cat_hover, cpx = ui_pr_cw >= 170 ? FFMAX(ui_pr_px - 4, 14) : 13;
''',
r'''int on = c == ui_prefs_cat && !ui_ps_q[0], hot = c == ui_prefs_cat_hover, cpx = ui_pr_cw >= 170 ? FFMAX(ui_pr_px - 4, 14) : 13,
            nud = ui_nudge(&ui_cat_nud[c & 15], hot, dt);       /* v102d */
''')

edit('Preferences sidebar: icon',
r'''            ui_icon(ui_cat_ic[c], r.x + 12, r.y + r.h / 2, cpx + 2, cr, cg, cb, on || hot ? 255 : 205);''',
r'''            ui_icon(ui_cat_ic[c], r.x + 12 + nud, r.y + r.h / 2, cpx + 2, cr, cg, cb, on || hot ? 255 : 205);''')

edit('Preferences sidebar: name',
r'''            ui_label(r.x + 12 + cpx + 2 + 10, r.y + r.h / 2, cn, cpx, cr, cg, cb, 255);''',
r'''            ui_label(r.x + 12 + cpx + 2 + 10 + nud, r.y + r.h / 2, cn, cpx, cr, cg, cb, 255);''')

edit('queue panel: the moon instead of Zz',
r'''        if (marker)                 /* playback stops after this item */
            ui_label(right - 120, cy, "Zz", 15, av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255),
                     av_clip(cfg_bar_b + 40, 0, 255), 230);
''',
r'''        if (marker)                 /* playback stops after this item (v102d: the moon of the Sleep menu, not the letters Zz) */
            ui_icon(UI_IC_MOON, right - 124, cy, 16, av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255),
                    av_clip(cfg_bar_b + 40, 0, 255), 230);
''')


if failed:
    print("FAILED: %d edit(s) did not apply, ffplay.c was not changed" % failed)
    sys.exit(1)
open(SRC, "w", encoding="utf-8").write(text)
print("v102d done")
