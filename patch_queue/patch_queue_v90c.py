#!/usr/bin/env python3
"""
patch_queue_v90c.py  --  ffplay-custom v90c  (applies on top of v90b)

Header split, Nautilus style:
  * Open Media (file picker): the folder tree has its own header (the title);
    the list has its own header of floating pills (back / forward / up, path,
    Sort, list-grid, search, close). The rows scroll BEHIND the pills.
    The search pill grows out of the search button, to the left, over the
    path (animated); the x sits where the search button was.
  * Preferences: the categories have their own header ("Preferences" only);
    the page has its own header with the search pill, which also grows out
    of its icon. The rows scroll behind it.
  * Icons for the four categories. Column a little wider to hold them.
  * "Preferences and Theming" is now "Preferences" everywhere
    (panel title, tab name, window title).

Usage:  python3 ~/build/patch_queue_v90c.py [path/to/fftools/ffplay.c]
Default path: ~/build/ffmpeg-6.1.1/fftools/ffplay.c
Every edit must match exactly once, or nothing is written.
"""
import os
import sys

path = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/build/ffmpeg-6.1.1/fftools/ffplay.c")
src = open(path, encoding="utf-8").read()
edits = 0


def rep(old, new, what):
    global src, edits
    n = src.count(old)
    if n != 1:
        sys.exit("FAILED (%d matches, wanted 1): %s" % (n, what))
    src = src.replace(old, new)
    edits += 1
    print("ok: " + what)


def cut(start, end, new, what, keep_end=True):
    """Replace src[start .. end) with new. start and end are unique anchors."""
    global src, edits
    if src.count(start) != 1:
        sys.exit("FAILED (start anchor %d matches): %s" % (src.count(start), what))
    i = src.index(start)
    j = src.index(end, i + len(start))
    if src.count(end, i + len(start)) < 1:
        sys.exit("FAILED (end anchor): %s" % what)
    src = src[:i] + new + src[j:]
    edits += 1
    print("ok: " + what)


# ======================================================================
#  PREFERENCES
# ======================================================================

# short title everywhere
rep('    return (ui_docked() && p->w >= 640) ? "Preferences and Theming" : "Preferences";',
    '    (void)p;\n    return "Preferences";                       /* v90c: short: it sits above the categories */',
    "pref head title")
rep('        snprintf(out, size, "Preferences and Theming");',
    '        snprintf(out, size, "Preferences");',
    "tab name")
rep('                snprintf(name, sizeof(name), "Prefs + Theming");',
    '                snprintf(name, sizeof(name), "Prefs");',
    "tab short name")
rep('"ffplay-custom - Preferences and Theming"', '"ffplay-custom - Preferences"', "window title")

# constants and the animation state of the search pill
rep('#define UI_SB_HIT 14                            /* v90b: how wide the zone is where a scroll bar can be taken */\n',
    '#define UI_SB_HIT 14                            /* v90b: how wide the zone is where a scroll bar can be taken */\n'
    '#define UI_PG_INSET 12                          /* v90c: the page starts this far under the top edge of the panel (the corner is round); its first row is under the header */\n'
    'static double ui_ps_t = 0.0;                    /* v90c: the search pill: 0 = only its icon, 1 = grown */\n',
    "constants")

# geometry and drawing of the search pill (replaces v90b's two functions)
NEW_PS = r'''static void ui_ps_geom(const SDL_Rect *p, SDL_Rect *box, SDL_Rect *xb)
{
    SDL_Rect v = ui_pg_view(p);
    int h = FFMAX(FFMIN(UI_PS_H, UI_PREF_HEAD - 6), 22), full, w, right;

    full = av_clip(v.w * 6 / 10, 170, 380);
    full = FFMAX(FFMIN(full, v.w - 2 * ui_pr_mg), h);
    w = h + (int)((full - h) * ui_ps_t + 0.5);  /* v90c: it grows out of its icon, to the left */
    right = v.x + v.w - ui_pr_mg;
    box->w = w;
    box->h = h;
    box->x = right - w;
    box->y = p->y + (UI_PREF_HEAD - h) / 2;
    xb->w = xb->h = h;                          /* the x sits at the right end, where the icon was */
    xb->x = right - h;
    xb->y = box->y;
}

static void ui_ps_draw(const SDL_Rect *p)
{
    SDL_Rect box, xb, v = ui_pg_view(p);
    char shown[UI_PS_MAX + 1];
    const char *s = ui_ps_q;
    int cy, tx, room, on = ui_ps_active(), px = 15, ink = ui_ink_dark, i, sh;
    static int64_t last = 0;
    int64_t now = av_gettime_relative();
    double dt = now - last > 100000 ? 0.016 : (now - last) / 1000000.0, tg = on ? 1.0 : 0.0, veil = av_clipd(ui_pg_off / 30.0, 0.0, 1.0);

    last = now;
    ui_ps_t += (tg - ui_ps_t) * (1.0 - exp(-dt / 0.055));
    if (fabs(tg - ui_ps_t) < 0.004)
        ui_ps_t = tg;
    else
        ui_prefs_anim = 1;                      /* the pill is still growing or shrinking */
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    sh = UI_PREF_HEAD - (v.y - p->y) + 4;
    if (!cfg_solid && veil > 0.0 && sh > 4)     /* a soft veil under the header, once rows pass behind it */
        for (i = 0; i < sh; i += 2) {
            SDL_Rect vr = { v.x + 4, v.y + i, v.w - 8, 2 };

            SDL_SetRenderDrawColor(renderer, 10, 12, 16, (int)(150.0 * veil) * (sh - i) / sh);
            SDL_RenderFillRect(renderer, &vr);
        }
    ui_ink_dark = 0;                            /* the pill is smoked: white text on it, in Solid too */
    ui_ps_geom(p, &box, &xb);
    cy = box.y + box.h / 2;
    SDL_SetRenderDrawColor(renderer, 26, 29, 36, (int)(255.0 * av_clipd(ui_ps_t * 4.0, 0.0, 1.0)));
    ui_pill(&box);                              /* solid underneath once it grows, so the rows behind do not show through */
    ui_pnl_pill(&box, ui_pf_in(&box, ui_prefs_mx, ui_prefs_my), ui_ps_focus);
    if (on)
        ui_ib_add(&box);
    ui_icon(UI_IC_SEARCH, box.x + (box.h - 16) / 2, cy, 16, 245, 245, 245, on ? 235 : 215);
    tx = box.x + box.h + 2;
    room = xb.x - 6 - tx;
    if (room > 24 && ui_ps_t > 0.05) {
        SDL_Rect cr = { tx, box.y, room, box.h };
        int a = (int)(255.0 * ui_ps_t * ui_ps_t);

        SDL_RenderSetClipRect(renderer, &cr);   /* the text only shows where the pill already is */
        if (!ui_ps_q[0]) {
            ui_label(tx, cy, "Search settings", box.h >= 28 ? px : 13, 245, 245, 245, a * 130 / 255);
        } else {
            snprintf(shown, sizeof(shown), "%s", ui_ps_q);
            s = shown;
            while (*s && ui_text_width(s, px) > room - 4) {     /* a long text shows its end */
                s++;
                while (((unsigned char)*s & 0xC0) == 0x80)
                    s++;
            }
            ui_label(tx, cy, s, px, 245, 245, 245, a);
        }
        if (ui_ps_focus && ui_ps_t > 0.9) {
            if ((av_gettime_relative() / 500000) & 1) {
                SDL_Rect caret = { tx + (ui_ps_q[0] ? ui_text_width(s, px) : 0) + 1, box.y + 6, 1, box.h - 12 };

                SDL_SetRenderDrawColor(renderer, 245, 245, 245, 255);
                SDL_RenderFillRect(renderer, &caret);
            }
            ui_prefs_anim = 1;                  /* the caret blinks */
        }
        SDL_RenderSetClipRect(renderer, NULL);
    }
    if (on && ui_ps_t > 0.5) {                  /* the x: it closes the search */
        int hot = ui_pf_in(&xb, ui_prefs_mx, ui_prefs_my), xa = (int)(255.0 * av_clipd((ui_ps_t - 0.5) * 2.0, 0.0, 1.0));

        if (hot) {
            SDL_Rect xr = { xb.x + 3, xb.y + 3, xb.w - 6, xb.h - 6 };

            SDL_SetRenderDrawColor(renderer, 255, 255, 255, xa / 6);
            ui_pill(&xr);
        }
        ui_icon(UI_IC_X, xb.x + (xb.w - 14) / 2, cy, 14, 245, 245, 245, hot ? xa : xa * 4 / 5);
    }
    ui_ink_dark = ink;
}

'''
cut("static void ui_ps_geom(const SDL_Rect *p, SDL_Rect *box, SDL_Rect *xb)\n",
    "/* A left click in the panel:", NEW_PS, "ui_ps_geom + ui_ps_draw")

# the page starts at the very top of the panel (under the header), so rows scroll behind the pill
rep("    int i, n = 0, y = UI_PS_PAD;                /* v90b: the search pill floats over the top of the page */",
    "    int i, n = 0, y = UI_PREF_HEAD - UI_PG_INSET;       /* v90c: the first row starts under the header; the rows scroll behind it */",
    "pg_build start")
rep("    tr->y = view->y + 4;\n    tr->w = UI_SB_HIT;\n    tr->h = view->h - 8;",
    "    tr->y = view->y + UI_PREF_HEAD - UI_PG_INSET;       /* v90c: the track is under the header */\n    tr->w = UI_SB_HIT;\n    tr->h = view->h - (UI_PREF_HEAD - UI_PG_INSET) - 4;",
    "pg_sb_geom")
rep("    v.y = p->y + UI_PREF_HEAD;\n    v.w = p->w - ui_pr_cw;\n    v.h = p->h - UI_PREF_HEAD - UI_PREF_FOOT;",
    "    v.y = p->y + UI_PG_INSET;                   /* v90c: the page runs up under the header (the rows scroll behind its pill) */\n    v.w = p->w - ui_pr_cw;\n    v.h = p->h - UI_PG_INSET - UI_PREF_FOOT;",
    "pg_view")

# wider category column (icons)
rep("    ui_pr_cw = ww < 700 ? 104 : 150;", "    ui_pr_cw = ww < 700 ? 148 : 176;            /* v90c: room for an icon before each name */", "ui_pr_cw")

# category icons
rep("/* ----- the categories and the page ----- */\n",
    "/* ----- the categories and the page ----- */\nstatic void ui_fit_text(char *s, int px, int max_w);        /* v90c: the category names are fitted */\nstatic const int ui_cat_ic[SC_N] = { UI_IC_GEAR, UI_IC_EYE, UI_IC_DROP, UI_IC_SKIP };      /* v90c: General, Appearance, Colours, Control bar */\n\n",
    "category icons table")

# reset on close
rep("        ui_ps_q[0] = 0;                         /* the search is put away with the panel */\n",
    "        ui_ps_q[0] = 0;                         /* the search is put away with the panel */\n        ui_ps_t = 0.0;\n",
    "reset ps_t")

# panel drawing: tinted left pane, short title, icons
rep("    ui_label(p.x + ui_pr_mg, p.y + UI_PREF_HEAD / 2 + 4, ui_pref_head_title(&p), ui_pr_tpx, 245, 245, 245, 255);\n",
    r'''    {                                           /* v90c: two headers: the left pane (title + categories) is tinted, the page has its own */
        SDL_Rect cl = { p.x, p.y, ui_pr_cw, p.h - UI_PREF_FOOT }, big = { p.x, p.y, ui_pr_cw + 60, UI_PREF_FOOT ? p.h + 60 : p.h };
        const char *tt = ui_pref_head_title(&p);
        int tpx = ui_pr_tpx;

        SDL_SetRenderDrawColor(renderer, 0, 0, 0, 48);
        SDL_RenderSetClipRect(renderer, &cl);
        ui_rr_fill(&big, (int)(28 * ui_round_k()));     /* its top left corner follows the panel's */
        SDL_RenderSetClipRect(renderer, NULL);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 22);
        SDL_RenderDrawLine(renderer, p.x + ui_pr_cw, p.y + 16, p.x + ui_pr_cw, p.y + p.h - UI_PREF_FOOT);
        while (tpx > 14 && ui_text_width(tt, tpx) > ui_pr_cw - 30)
            tpx--;
        ui_label(p.x + 22, p.y + UI_PREF_HEAD / 2 + 4, tt, tpx, 245, 245, 245, 255);
    }
''', "prefs title and tint")
rep("cpx = ui_pr_cw >= 140 ? FFMAX(ui_pr_px - 3, 14) : 14;", "cpx = ui_pr_cw >= 170 ? FFMAX(ui_pr_px - 4, 14) : 13;", "cpx")
rep('''        ui_label(r.x + 12, r.y + r.h / 2, ui_cat_name[c], cpx, on ? av_clip(cfg_bar_r + 40, 0, 255) : hot ? 255 : 215,
                 on ? av_clip(cfg_bar_g + 40, 0, 255) : hot ? 255 : 215, on ? av_clip(cfg_bar_b + 40, 0, 255) : hot ? 255 : 215, 255);
''', r'''        {                                       /* v90c: an icon before the name */
            int cr = on ? av_clip(cfg_bar_r + 40, 0, 255) : hot ? 255 : 215, cg = on ? av_clip(cfg_bar_g + 40, 0, 255) : hot ? 255 : 215,
                cb = on ? av_clip(cfg_bar_b + 40, 0, 255) : hot ? 255 : 215;
            char cn[32];

            ui_icon(ui_cat_ic[c], r.x + 12, r.y + r.h / 2, cpx + 2, cr, cg, cb, on || hot ? 255 : 205);
            snprintf(cn, sizeof(cn), "%s", ui_cat_name[c]);
            ui_fit_text(cn, cpx, FFMAX(r.w - 12 - (cpx + 2) - 10 - 8, 30));
            ui_label(r.x + 12 + cpx + 2 + 10, r.y + r.h / 2, cn, cpx, cr, cg, cb, 255);
        }
''', "category label with icon")

# "No settings match" sits under the header now
rep('ui_label_c(view.x + view.w / 2, view.y + 70, "No settings match"',
    'ui_label_c(view.x + view.w / 2, p.y + UI_PREF_HEAD + 36, "No settings match"', "no match 1")
rep('ui_label_c(view.x + view.w / 2, view.y + 100, "Try another word, or press the x"',
    'ui_label_c(view.x + view.w / 2, p.y + UI_PREF_HEAD + 66, "Try another word, or press the x"', "no match 2")

# the scroll bar zone starts under the header
rep("ui_prefs_my >= view.y && ui_prefs_my < view.y + view.h), bw = hot ? 5 : 3;",
    "ui_prefs_my >= view.y + UI_PREF_HEAD - UI_PG_INSET && ui_prefs_my < view.y + view.h), bw = hot ? 5 : 3;",
    "pg sb hot")
rep("x < view.x + view.w && y >= view.y && y < view.y + view.h) {\n            SDL_Rect tr, th;                    /* v90b: the scroll bar",
    "x < view.x + view.w && y >= view.y + UI_PREF_HEAD - UI_PG_INSET && y < view.y + view.h) {\n            SDL_Rect tr, th;                    /* v90b: the scroll bar",
    "pg sb mouse")

# ======================================================================
#  OPEN MEDIA (file picker)
# ======================================================================

rep("    SDL_Rect p, top, side, list, sbox, sxb, crumbs, ok, extra, all, hid, back, fwd, upb, sortb, gridb, srchb, closeb;\n    int side_on, tog, title_on, sbox_on, sort_on;",
    "    SDL_Rect p, top, side, list, sbox, sxb, crumbs, ok, extra, all, hid, back, fwd, upb, sortb, gridb, srchb, closeb, navb;\n    int side_on, tog, title_on, sbox_on, sort_on, sfull;",
    "UiPkLay struct")
rep("static int ui_pk_grid = 0, ui_pk_search_on = 0; /* v49: the grid view; the search box is showing */\n",
    "static int ui_pk_grid = 0, ui_pk_search_on = 0; /* v49: the grid view; the search box is showing */\n"
    "static double ui_pk_st = 0.0;                   /* v90c: the search pill: 0 = only its button, 1 = grown over the path */\n"
    "static int ui_pk_st_run = 0;                    /* v90c: 1 while it is growing or shrinking */\n",
    "search anim state")
rep("                          ui_pk_reveal || ui_pk_th_fading);", "                          ui_pk_reveal || ui_pk_th_fading || ui_pk_st_run);", "pk_busy")
rep("    ui_pk_open = 1;\n", "    ui_pk_open = 1;\n    ui_pk_st = 0.0;                             /* v90c: the search pill starts as its button */\n", "pk open")

# layout
rep("    int bw = 32, bh = 32, by, tw;\n", "    int bw = 32, bh = 32, by, wfull, wcur;\n", "layout decl")
rep("    L->list.y = L->p.y + UI_PK_TOP;\n", "    L->list.y = L->p.y;                         /* v90c: the list runs up under the header; its rows scroll behind the pills */\n", "list.y")
rep("    L->list.h = L->p.h - UI_PK_TOP - UI_PK_FOOT;\n    {", "    L->list.h = L->p.h - UI_PK_FOOT;\n    {", "list.h")

# remove v90b sbox block in layout, and the old button placement; new placement
i0 = src.index("    {                                           /* v90b: the search pill floats over the top of the list, with its x beside it */")
i1 = src.index("    by = L->p.y + (UI_PK_TOP - bh) / 2;\n")
src = src[:i0] + "\n" + src[i1:]
edits += 1
print("ok: layout: old search block removed")
cut("    by = L->p.y + (UI_PK_TOP - bh) / 2;\n",
    "\n    L->ok.w = ui_pk_mode == 0 ?",
    r'''    by = L->p.y + (UI_PK_TOP - bh) / 2;
    L->navb.x = L->list.x + 12;                 /* v90c: back, forward and up share one pill */
    L->navb.y = by;
    L->navb.w = 3 * bw + 2 * 2 + 8;
    L->navb.h = bh;
    L->back.x = L->navb.x + 4;
    L->fwd.x = L->back.x + bw + 2;
    L->upb.x = L->fwd.x + bw + 2;
    L->back.y = L->fwd.y = L->upb.y = by;
    L->back.w = L->fwd.w = L->upb.w = bw;
    L->back.h = L->fwd.h = L->upb.h = bh;
    L->closeb.x = L->p.x + L->p.w - 14 - bw;    /* the pills on the right, each on its own */
    L->srchb.x = L->closeb.x - 8 - bw;
    L->gridb.x = L->srchb.x - 8 - bw;
    L->closeb.y = L->srchb.y = L->gridb.y = by;
    L->closeb.w = L->srchb.w = L->gridb.w = bw;
    L->closeb.h = L->srchb.h = L->gridb.h = bh;
    L->sort_on = L->p.w >= 560;
    L->sortb.w = ui_text_width("Modified", 15) + 44;
    L->sortb.h = bh;
    L->sortb.y = by;
    L->sortb.x = L->gridb.x - 8 - L->sortb.w;
    L->title_on = L->side_on;                   /* the title belongs to the folder tree's header */
    L->crumbs.x = L->navb.x + L->navb.w + 8;
    L->crumbs.y = by;
    L->crumbs.h = bh;
    L->crumbs.w = (L->sort_on ? L->sortb.x : L->gridb.x) - 8 - L->crumbs.x;
    wfull = FFMAX(FFMIN(L->srchb.x + bw - L->crumbs.x, 520), bw);       /* the search pill grows to the left, over the path */
    wcur = bw + (int)((wfull - bw) * ui_pk_st + 0.5);
    L->sfull = wfull;
    L->sbox.x = L->srchb.x + bw - wcur;
    L->sbox.y = by;
    L->sbox.w = wcur;
    L->sbox.h = bh;
    L->sxb = L->srchb;                          /* the x sits where the search button was */
''', "layout buttons")

rep("    key = key * 2 + (L->sbox_on ? 1 : 0);       /* v90b: the floating search pill leaves room at the top */\n",
    "    key = key * 2 + 1;\n", "relayout key")
rep("    y = 6 + (L->sbox_on ? UI_PK_SBOX : 0);      /* v90b */\n",
    "    y = UI_PK_TOP + 6;                          /* v90c: the rows start under the header and scroll behind it */\n", "relayout y")
rep("    top = ui_pk_rw[ui_pk_cur].r.y - 4 - (L->sbox_on ? UI_PK_SBOX : 0);     /* v90b: not under the search pill */\n",
    "    top = ui_pk_rw[ui_pk_cur].r.y - 4 - UI_PK_TOP;      /* v90c: not under the header */\n", "show_cursor top")
rep("    if (mx < L->list.x || mx >= L->list.x + L->list.w || my < L->list.y || my >= L->list.y + L->list.h)\n        return -1;",
    "    if (mx < L->list.x || mx >= L->list.x + L->list.w || my < L->list.y + UI_PK_TOP || my >= L->list.y + L->list.h)\n        return -1;                              /* v90c: the header's band holds the pills, not rows */",
    "row_at")
rep("    tr->y = L->list.y + 4;\n    tr->w = UI_SB_HIT;\n    tr->h = L->list.h - 8;",
    "    tr->y = L->list.y + UI_PK_TOP;              /* v90c: under the header */\n    tr->w = UI_SB_HIT;\n    tr->h = L->list.h - UI_PK_TOP - 4;",
    "pk_sb_geom")

# animation step, before the layout in draw
rep("    ui_pk_layout(ww, wh, &L);\n    ui_pk_relayout(&L);\n    ui_pk_clamp_scroll(&L);\n    if (ui_pk_reveal) {",
    r'''    {                                           /* v90c: the search pill grows out of its button (and goes back into it) */
        static int64_t sl = 0;
        int64_t sn = av_gettime_relative();
        double sdt = sn - sl > 100000 ? 0.016 : (sn - sl) / 1000000.0, stg = (ui_pk_filter[0] || ui_pk_search_on) ? 1.0 : 0.0;

        sl = sn;
        ui_pk_st += (stg - ui_pk_st) * (1.0 - exp(-sdt / 0.055));
        ui_pk_st_run = fabs(stg - ui_pk_st) >= 0.004;
        if (!ui_pk_st_run)
            ui_pk_st = stg;
    }
    ui_pk_layout(ww, wh, &L);
    ui_pk_relayout(&L);
    ui_pk_clamp_scroll(&L);
    if (ui_pk_reveal) {''', "draw anim step")

# ---- the header: cut it out of the top of ui_pk_draw, move it after the list ----
A = "    /* ---- the top bar: back, forward, up, the title, the path, Sort, list or grid, search, close ---- */\n"
B = "    /* ---- the folder tree ---- */\n"
if src.count(A) != 1 or src.count(B) != 1:
    sys.exit("FAILED: header markers")
ia, ib = src.index(A), src.index(B)
old_head = src[ia:ib]
c1 = old_head.index("    if (ui_pk_loc_on)\n        ui_ib_add(&L.crumbs);")
c2 = old_head.index("    if (L.sort_on) {\n        if (ui_pk_hbtn == 23")
crumbs_body = old_head[c1:c2]
src = src[:ia] + src[ib:]
edits += 1
print("ok: header: cut from the top of the picker")

NEW_HEAD_1 = r'''    /* ---- v90c: the header is split in two: the folder tree has its own (the title), the list has floating pills over it, and its rows scroll behind them ---- */
    if (!cfg_solid && ui_pk_sc > 0.0) {         /* a soft veil under the pills, once rows pass behind them */
        int vh = UI_PK_TOP - 2;
        double veil = av_clipd(ui_pk_sc / 30.0, 0.0, 1.0);

        for (i = 0; i < vh; i += 2) {
            SDL_Rect vr = { L.list.x + 8, L.p.y + 10 + i, L.list.w - 16, 2 };

            SDL_SetRenderDrawColor(renderer, 10, 12, 16, (int)(150.0 * veil) * (vh - i) / vh);
            SDL_RenderFillRect(renderer, &vr);
        }
    }
    if (L.title_on)
        ui_label(L.p.x + 20, L.p.y + UI_PK_TOP / 2, ui_pk_title(), 20, 245, 245, 245, 255);
    {
        int pink = ui_ink_dark, sopen = L.sbox_on, shot = ui_pk_hbtn == 23 || (ui_pk_cm_open && ui_pk_cm_kind == 1), cyb = L.sbox.y + L.sbox.h / 2, tw;
        double st = ui_pk_st;

        ui_ink_dark = 0;                        /* the pills are smoked: white ink on them, in Solid too */
        ui_pnl_pill(&L.navb, 0, 0);
        ui_pk_ibtn(&L.back, UI_IC_ARW_L, ui_pk_hbtn == 20, 0, ui_pk_hi > 0 ? 255 : 90);
        ui_pk_ibtn(&L.fwd, UI_IC_ARW_R, ui_pk_hbtn == 21, 0, ui_pk_hi >= 0 && ui_pk_hi < ui_pk_hn - 1 ? 255 : 90);
        ui_pk_ibtn(&L.upb, UI_IC_ARW_U, ui_pk_hbtn == 22, 0, ui_pk_pl[0] || strcmp(ui_pk_dir, "/") ? 255 : 90);
        ui_pnl_pill(&L.crumbs, 0, ui_pk_loc_on);        /* the path */
'''
NEW_HEAD_2 = r'''    if (L.sort_on && !(st > 0.98 && L.sortb.x >= L.sbox.x)) {
        ui_pnl_pill(&L.sortb, shot, 0);
        ui_label(L.sortb.x + 16, L.sortb.y + L.sortb.h / 2, ui_pk_sortname(), 15, av_clip(ar + 70, 0, 255), av_clip(ag + 70, 0, 255),
                 av_clip(ab + 70, 0, 255), 255);
        if (!ui_pk_pl[0])
            ui_icon(ui_pk_desc ? UI_IC_ARW_D : UI_IC_ARW_U, L.sortb.x + L.sortb.w - 28, L.sortb.y + L.sortb.h / 2, 14, 190, 190, 190, 255);
    }
    if (!(st > 0.98 && L.gridb.x >= L.sbox.x)) {
        ui_pnl_pill(&L.gridb, ui_pk_hbtn == 24, 0);
        ui_icon(ui_pk_grid ? UI_IC_LIST : UI_IC_GRID, L.gridb.x + (L.gridb.w - 20) / 2, L.gridb.y + L.gridb.h / 2, 20, 245, 245, 245, 255);
    }
    {                                           /* the search pill: it grows out of the search button, over the path; the x is where the button was */
        int tx0 = L.sbox.x + L.sxb.w, rm = L.sxb.x - 6 - tx0, a = (int)(255.0 * st * st);

        SDL_SetRenderDrawColor(renderer, 26, 29, 36, (int)(255.0 * av_clipd(st * 4.0, 0.0, 1.0)));
        ui_pill(&L.sbox);                       /* solid underneath once it grows, so the path does not show through */
        ui_pnl_pill(&L.sbox, !sopen && ui_pk_hbtn == 25, sopen);
        if (sopen)
            ui_ib_add(&L.sbox);
        ui_icon(UI_IC_SEARCH, L.sbox.x + (L.sxb.w - 20) / 2, cyb, 20, 245, 245, 245, sopen ? 255 : 235);
        if (rm > 24 && a > 4) {
            SDL_Rect cr = { tx0, L.sbox.y, rm, L.sbox.h };

            SDL_RenderSetClipRect(renderer, &cr);       /* the text only shows where the pill already is */
            if (ui_pk_filter[0]) {
                snprintf(tmp, sizeof(tmp), "%s", ui_pk_filter);
                ui_fit_text(tmp, 17, FFMAX(rm - 10, 20));
                tw = ui_text_width(tmp, 17);
                ui_label(tx0 + 4, cyb, tmp, 17, 245, 245, 245, a);
                if ((av_gettime_relative() / 500000) % 2 == 0) {
                    SDL_SetRenderDrawColor(renderer, 245, 245, 245, a);
                    SDL_RenderDrawLine(renderer, tx0 + 6 + tw, L.sbox.y + 9, tx0 + 6 + tw, L.sbox.y + L.sbox.h - 9);
                }
            } else {
                ui_label(tx0 + 4, cyb, L.sfull - 2 * L.sxb.w >= 330 ? "Type to search here, below and elsewhere" : "Search", 16, 150, 150, 150, a);
            }
            SDL_RenderSetClipRect(renderer, NULL);
        }
        if (sopen && st > 0.5) {
            int xhot = ui_pk_in(&L.sxb, mx, my), xa = (int)(255.0 * av_clipd((st - 0.5) * 2.0, 0.0, 1.0));

            if (xhot) {
                SDL_Rect xr = { L.sxb.x + 3, L.sxb.y + 3, L.sxb.w - 6, L.sxb.h - 6 };

                SDL_SetRenderDrawColor(renderer, 255, 255, 255, xa / 6);
                ui_pill(&xr);
            }
            ui_icon(UI_IC_X, L.sxb.x + (L.sxb.w - 14) / 2, cyb, 14, 245, 245, 245, xhot ? xa : xa * 4 / 5);
        }
    }
    ui_pnl_pill(&L.closeb, ui_pk_hbtn == 26, 0);
    ui_icon(UI_IC_X, L.closeb.x + (L.closeb.w - 20) / 2, L.closeb.y + L.closeb.h / 2, 20, 245, 245, 245, 255);
    ui_ink_dark = pink;
    }

'''
new_head = NEW_HEAD_1 + crumbs_body + NEW_HEAD_2

# drop v90b's floating search box and put the header in its place (just before the foot)
s0 = src.index("    if (L.sbox_on) {                            /* v90b: the search box floats over the top of the list")
s1 = src.index("    /* ---- the foot:")
src = src[:s0] + new_head + src[s1:]
edits += 1
print("ok: header: put after the list")

# folder tree: tinted pane with its own header (rounded top left corner), separator from the top
rep("        SDL_SetRenderDrawColor(renderer, 0, 0, 0, 55);\n        SDL_RenderFillRect(renderer, &L.side);\n        clip = L.side;",
    r'''        {                                       /* v90c: the tree's pane starts at the top of the panel: its header holds the title */
            SDL_Rect pc = { L.p.x, L.p.y, L.side.w, L.side.h + UI_PK_TOP }, pb = { L.p.x, L.p.y, L.side.w + 60, L.side.h + UI_PK_TOP + 60 };

            SDL_SetRenderDrawColor(renderer, 0, 0, 0, 55);
            SDL_RenderSetClipRect(renderer, &pc);
            ui_rr_fill(&pb, (int)(28 * ui_round_k()));      /* its top left corner follows the panel's */
            SDL_RenderSetClipRect(renderer, NULL);
        }
        clip = L.side;''', "side tint")
rep("        SDL_RenderDrawLine(renderer, L.side.x + L.side.w, L.side.y, L.side.x + L.side.w, L.side.y + L.side.h);",
    "        SDL_RenderDrawLine(renderer, L.side.x + L.side.w, L.p.y + 14, L.side.x + L.side.w, L.side.y + L.side.h);",
    "side separator")

# list clip: a little under the top edge (the corner is round)
rep("    clip = L.list;\n    SDL_RenderSetClipRect(renderer, &clip);\n    cols_size = L.list.w >= 420;",
    "    clip = L.list;\n    clip.y += 10;                               /* v90c: not into the round corner */\n    clip.h -= 10;\n    SDL_RenderSetClipRect(renderer, &clip);\n    cols_size = L.list.w >= 420;",
    "list clip")
rep("ui_label_c(L.list.x + L.list.w / 2, L.list.y + L.list.h / 2, m, 18, 170, 170, 170, 255);",
    "ui_label_c(L.list.x + L.list.w / 2, L.list.y + UI_PK_TOP + (L.list.h - UI_PK_TOP) / 2, m, 18, 170, 170, 170, 255);",
    "empty message")
rep("mx < L.list.x + L.list.w && my >= L.list.y && my < L.list.y + L.list.h);",
    "mx < L.list.x + L.list.w && my >= L.list.y + UI_PK_TOP && my < L.list.y + L.list.h);",
    "pk sb hot")

# mouse
rep("    else if (L.sort_on && ui_pk_in(&L.sortb, x, y))\n        ui_pk_hbtn = 23;\n    else if (ui_pk_in(&L.gridb, x, y))\n        ui_pk_hbtn = 24;\n    else if (ui_pk_in(&L.srchb, x, y))\n        ui_pk_hbtn = 25;",
    "    else if (!L.sbox_on && L.sort_on && ui_pk_in(&L.sortb, x, y))       /* v90c: the open search pill covers the path, Sort and the view button */\n        ui_pk_hbtn = 23;\n    else if (!L.sbox_on && ui_pk_in(&L.gridb, x, y))\n        ui_pk_hbtn = 24;\n    else if (!L.sbox_on && ui_pk_in(&L.srchb, x, y))\n        ui_pk_hbtn = 25;",
    "hbtn chain")
rep("        ui_pk_hbtn = 27;                        /* v90b: the x of the search pill */\n",
    "        ui_pk_hbtn = 27;                        /* v90b: the x of the search pill */\n    else if (L.sbox_on && ui_pk_in(&L.sbox, x, y))\n        ui_pk_hbtn = 28;                        /* v90c: the pill itself */\n",
    "hbtn 28")
rep("            ui_pk_toggle_search();              /* v90b: the x puts the search away (the text goes, the list is whole again) */\n",
    "            ui_pk_toggle_search();              /* v90b: the x puts the search away (the text goes, the list is whole again) */\n        } else if (ui_pk_hbtn == 28) {\n            ;                                   /* v90c: a click on the search pill itself: nothing under it is touched */\n",
    "click 28")
rep("        } else if (ui_pk_in(&L.crumbs, x, y)) {\n            if (!ui_pk_loc_on) {",
    "        } else if (!L.sbox_on && ui_pk_in(&L.crumbs, x, y)) {\n            if (!ui_pk_loc_on) {",
    "crumbs click")
rep("y >= L.list.y && y < L.list.y + L.list.h && !(L.sbox_on && ui_pk_in(&L.sxb, x, y))) {",
    "y >= L.list.y + UI_PK_TOP && y < L.list.y + L.list.h && !(L.sbox_on && ui_pk_in(&L.sxb, x, y))) {",
    "pk sb mouse")
rep("    rows = FFMAX(L.list.h / (ui_pk_grid ? UI_PK_TILE_H : UI_PK_ROW) - 1, 1);",
    "    rows = FFMAX((L.list.h - UI_PK_TOP) / (ui_pk_grid ? UI_PK_TILE_H : UI_PK_ROW) - 1, 1);",
    "page rows")

# the grid view toggle etc. need nothing more: they go through the same layout.

open(path, "w", encoding="utf-8").write(src)
print("Done: %d edit(s) applied, 0 already there" % edits)
