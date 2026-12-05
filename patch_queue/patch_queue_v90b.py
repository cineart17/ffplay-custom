#!/usr/bin/env python3
"""ffplay-custom v90b: tab polish, I-beam cursor, draggable scrollbars, floating search pills with an x, Home greyed in Classic.

Run from ~/build/ffmpeg-6.1.1 (patches fftools/ffplay.c), or pass the path of the file as the first argument.
Every edit must match exactly once, or nothing is written.
"""
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(path, encoding="utf-8").read()
count = 0


def rep(old, new, what):
    global src, count
    n = src.count(old)
    if n != 1:
        sys.exit("FAILED (%d matches) at: %s" % (n, what))
    src = src.replace(old, new)
    count += 1
    print("ok: %s" % what)


def cut(start_marker, end_marker, new, what):
    """Replace everything from start_marker up to (not including) end_marker."""
    global src, count
    if src.count(start_marker) != 1 or src.count(end_marker) != 1:
        sys.exit("FAILED markers at: %s" % what)
    a = src.index(start_marker)
    b = src.index(end_marker)
    if b < a:
        sys.exit("FAILED marker order at: %s" % what)
    src = src[:a] + new + src[b:]
    count += 1
    print("ok: %s" % what)


# ---------------------------------------------------------------- 1. tabs: centred title, quiet indicator
rep('''        if (active) {                           /* the accent line along the bottom of the current tab, inside its round corners */
            int in = (int)(FFMIN(FFMIN(bg.h, bg.w) / 2.0, 9.0) * ui_round_k() + 0.5);

            bg.x += in + 2;
            bg.w -= 2 * (in + 2);
            bg.y = bg.y + bg.h - 2;
            bg.h = 2;
            SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255),
                                   av_clip(cfg_bar_b + 40, 0, 255), 235);
            if (bg.w > 0)
                SDL_RenderFillRect(renderer, &bg);
        }''',
'''        if (active) {                           /* v90b: a short quiet bar under the title, like the mark under the playing tile of the Stripfilm view */
            int mr, mg, mb, bw2 = av_clip(L.tw / 4, 16, 34);
            SDL_Rect mk = { tx + L.tw / 2 - bw2 / 2, bg.y + bg.h - 5, bw2, 2 };

            ui_tv_theme(&mr, &mg, &mb);
            SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
            SDL_SetRenderDrawColor(renderer, mr, mg, mb, 170);
            ui_pill(&mk);
        }''', "tab indicator")

rep('''            if (ui_text_width(name, 13) > L.tw - 14 - 22)
                snprintf(name, sizeof(name), "Prefs + Theming");''',
    '''            if (ui_text_width(name, 13) > L.tw - 68)
                snprintf(name, sizeof(name), "Prefs + Theming");''', "prefs tab short name")

rep('''        ui_fit_text(name, 13, L.tw - 14 - (pref ? 22 : 0) - (cross ? 24 : 0));
        ui_label(lx, cy, name, 13, 235, 235, 235, active ? 240 : 170);''',
'''        {                                       /* v90b: the title in the middle of the tab, the same room on both sides (the gear and the cross are at the ends) */
            int sp = pref ? 34 : (cross ? 26 : 10);

            ui_fit_text(name, 13, L.tw - 2 * sp);
            lx = tx + (L.tw - ui_text_width(name, 13)) / 2;
        }
        ui_label(lx, cy, name, 13, 235, 235, 235, active ? 240 : 170);''', "tab title centred")

# ---------------------------------------------------------------- 2. I-beam cursor
rep('''static void ui_present(void)
{
    static int64_t last_present = 0;''',
'''/* v90b: the text boxes of the last picture: over one the mouse cursor is an I-beam. They register while they are drawn; the
   list of the picture that goes to the screen is the one that counts. */
#define UI_IB_MAX 24
static SDL_Rect ui_ib_new[UI_IB_MAX], ui_ib_live[UI_IB_MAX];
static int ui_ib_nn = 0, ui_ib_nl = 0;

static void ui_ib_add(const SDL_Rect *r)
{
    if (r && r->w > 0 && r->h > 0 && ui_ib_nn < UI_IB_MAX)
        ui_ib_new[ui_ib_nn++] = *r;
}

static int ui_ib_over(void)
{
    int mx = 0, my = 0, i;

    SDL_GetMouseState(&mx, &my);
    for (i = 0; i < ui_ib_nl; i++)
        if (mx >= ui_ib_live[i].x && mx < ui_ib_live[i].x + ui_ib_live[i].w && my >= ui_ib_live[i].y && my < ui_ib_live[i].y + ui_ib_live[i].h)
            return 1;
    return 0;
}

static void ui_ib_apply(void);

static void ui_present(void)
{
    static int64_t last_present = 0;''', "ibeam globals")

rep('''    SDL_RenderPresent(renderer);
    ui_ink_dark = 0;                    /* v83''',
'''    memcpy(ui_ib_live, ui_ib_new, sizeof(ui_ib_new));       /* v90b */
    ui_ib_nl = ui_ib_nn;
    ui_ib_nn = 0;
    ui_ib_apply();
    SDL_RenderPresent(renderer);
    ui_ink_dark = 0;                    /* v83''', "ibeam present")

rep("static SDL_Cursor *ui_cursors[5];", "static SDL_Cursor *ui_cursors[6];", "cursor array")

rep('''    if (which == ui_cursor_now)
        return;
    ui_cursor_now = which;''',
'''    if (!which && ui_ib_over())
        which = 5;      /* v90b: over a text box: the I-beam */
    if (which == ui_cursor_now)
        return;
    ui_cursor_now = which;''', "ibeam in set_cursor")

rep('''        static const SDL_SystemCursor kinds[5] = {
            SDL_SYSTEM_CURSOR_ARROW, SDL_SYSTEM_CURSOR_SIZEWE, SDL_SYSTEM_CURSOR_SIZENS,
            SDL_SYSTEM_CURSOR_SIZENWSE, SDL_SYSTEM_CURSOR_SIZENESW
        };''',
'''        static const SDL_SystemCursor kinds[6] = {
            SDL_SYSTEM_CURSOR_ARROW, SDL_SYSTEM_CURSOR_SIZEWE, SDL_SYSTEM_CURSOR_SIZENS,
            SDL_SYSTEM_CURSOR_SIZENWSE, SDL_SYSTEM_CURSOR_SIZENESW, SDL_SYSTEM_CURSOR_IBEAM
        };''', "cursor kinds")

rep('''/* Work out the new window size and position while dragging an edge or corner */''',
'''/* v90b: after every picture the cursor is set again: a text box can appear or go under a still mouse */
static void ui_ib_apply(void)
{
    int mx = 0, my = 0;

    if (!cur_tab || !cur_tab->window || ui_win_mode == 2)
        return;
    SDL_GetMouseState(&mx, &my);
    ui_set_cursor(is_full_screen ? 0 : ui_edges_at(mx, my));
}

/* Work out the new window size and position while dragging an edge or corner */''', "ibeam apply")

# registrations
rep('''        if (!vm || ui_sf_p < 0.5)               /* v57: no search box in the Stripfilm layout */
            ui_float_glass(&box, fb, al, 0);''',
'''        if (!vm || ui_sf_p < 0.5)               /* v57: no search box in the Stripfilm layout */
            ui_float_glass(&box, fb, al, 0);
        if (ui_tv_sbox_ok)
            ui_ib_add(&box);                    /* v90b */''', "ibeam tiles")

rep('''            SDL_SetRenderDrawColor(renderer, ar, ag, ab, 200);
            SDL_RenderDrawLine(renderer, fx - 2, fy + 15, fx + fw, fy + 15);''',
'''            SDL_SetRenderDrawColor(renderer, ar, ag, ab, 200);
            SDL_RenderDrawLine(renderer, fx - 2, fy + 15, fx + fw, fy + 15);
            {
                SDL_Rect nb = { fx - 2, fy - 14, fw + 4, 30 };

                ui_ib_add(&nb);                 /* v90b: the name box */
            }''', "ibeam playlist name")

rep('''    ui_pill(&G.hex);
    if (!ui_cp_focus)
        snprintf(ui_cp_hex,''',
'''    ui_pill(&G.hex);
    ui_ib_add(&G.hex);                          /* v90b */
    if (!ui_cp_focus)
        snprintf(ui_cp_hex,''', "ibeam hex")

rep('''    SDL_SetRenderDrawColor(renderer, 255, 255, 255, ui_pk_loc_on ? 34 : 16);                    /* the path sits in a soft pill, like the path bar of Files */
    ui_pill(&L.crumbs);''',
'''    SDL_SetRenderDrawColor(renderer, 255, 255, 255, ui_pk_loc_on ? 34 : 16);                    /* the path sits in a soft pill, like the path bar of Files */
    ui_pill(&L.crumbs);
    if (ui_pk_loc_on)
        ui_ib_add(&L.crumbs);                   /* v90b: the typed path */''', "ibeam picker path")

# ---------------------------------------------------------------- 5. Home greyed in Classic (row 15 of the table)
rep('''static void ui_pref_choose(int row, int idx)
{
    row++;''',
'''static void ui_pref_choose(int row, int idx)
{
    if (row == 15 && !cfg_tabs)
        return;                                 /* v90b: the Home button does nothing without tabs: the row is greyed */
    row++;''', "home choose guard")

rep("        double hv;\n        int nudge;\n", "        double hv;\n        int nudge, gr;\n", "home grey decl")

rep('''        nudge = (int)(UI_PREF_NUDGE * hv + 0.5);        /* the icon and the name move a little from the left margin */''',
'''        gr = i == 15 && !cfg_tabs;              /* v90b: the Home button row is greyed in the classic layout */
        if (gr)
            hv = 0.0;
        nudge = (int)(UI_PREF_NUDGE * hv + 0.5);        /* the icon and the name move a little from the left margin */''', "home grey calc")

rep("245, 245, 245, i == ui_prefs_hover ? 255 : 170);", "245, 245, 245, gr ? 70 : (i == ui_prefs_hover ? 255 : 170));", "home grey icon")
rep('''                 i == ui_prefs_hover ? 255 : 210);
        if (ui_pref_slider(i)) {''',
'''                 gr ? 80 : (i == ui_prefs_hover ? 255 : 210));
        if (ui_pref_slider(i)) {''', "home grey title")

rep("            double pe, sc, vis = 1.0;", "            double pe, sc, vis = gr ? 0.38 : 1.0;", "home grey chips")
rep('''                pe = ui_pop_step(&ui_pref_pop[i][cc], hot, dt, &mv);''',
'''                pe = ui_pop_step(&ui_pref_pop[i][cc], hot, dt, &mv);
                if (gr)
                    pe = 0.0;                   /* v90b: nothing grows under the mouse */''', "home grey pop")

# ---------------------------------------------------------------- 3 + 4. Preferences: floating search pill, draggable scroll bar
rep("static int ui_pg_max = 0;                   /* how far it can scroll (px) */",
    '''static int ui_pg_max = 0;                   /* how far it can scroll (px) */
static int ui_pg_total = 0, ui_pg_sbdrag = 0, ui_pg_sbgrab = 0;    /* v90b: the height of the page, and the scroll bar being dragged (where in the thumb it was taken) */''',
    "prefs statics")

rep('''static void ui_ps_geom(const SDL_Rect *p, SDL_Rect *box, SDL_Rect *xb)
{
    int h = av_clip(UI_PREF_HEAD - 8, 22, 32), cy = p->y + UI_PREF_HEAD / 2 + 4;
    int right = p->x + p->w - ui_pr_mg, left = p->x + ui_pr_mg + ui_text_width(ui_pref_head_title(p), ui_pr_tpx) + 24, w;

    xb->w = xb->h = h;
    xb->x = right - h;
    xb->y = cy - h / 2;
    if (ui_ps_active())
        right -= h + 8;                         /* room for the x beside the box */
    w = av_clip(right - left, 90, 240);
    box->w = w;
    box->h = h;
    box->x = right - w;
    box->y = cy - h / 2;
}''',
'''static SDL_Rect ui_pg_view(const SDL_Rect *p);
#define UI_PS_H 34                              /* v90b: the floating search pill */
#define UI_PS_PAD 52                            /* v90b: the room the page leaves at its top for it */
#define UI_SB_HIT 14                            /* v90b: how wide the zone is where a scroll bar can be taken */

/* v90b: a floating pill for a panel (the panels are drawn straight on the window, so it is a smoked, frosted pill, not a blurred one) */
static void ui_pnl_pill(const SDL_Rect *t, int hot, int focus)
{
    SDL_Rect g = { t->x - 1, t->y - 1, t->w + 2, t->h + 2 };
    int i;

    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    if (ui_shadows_on)
        for (i = 3; i >= 1; i--) {
            SDL_Rect e = { t->x - i * 2, t->y - i * 2 + 4, t->w + i * 4, t->h + i * 4 };

            SDL_SetRenderDrawColor(renderer, 0, 0, 0, 14);
            ui_pill(&e);
        }
    if (focus)
        SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 150);
    else
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 26);
    ui_pill(&g);                                /* the fine rim */
    SDL_SetRenderDrawColor(renderer, hot ? 44 : 26, hot ? 48 : 29, hot ? 58 : 36, 235);
    ui_pill(t);
}

static void ui_ps_geom(const SDL_Rect *p, SDL_Rect *box, SDL_Rect *xb)
{
    SDL_Rect v = ui_pg_view(p);
    int h = UI_PS_H, w, tot, on = ui_ps_active();

    w = av_clip(v.w * 6 / 10, 170, 380);
    w = FFMAX(FFMIN(w, v.w - 2 * ui_pr_mg - (on ? h + 8 : 0)), 90);
    tot = w + (on ? h + 8 : 0);
    box->w = w;                                 /* v90b: centred at the top of the page, the rows scroll under it */
    box->h = h;
    box->x = v.x + (v.w - tot) / 2;
    box->y = v.y + 8;
    xb->w = xb->h = h;
    xb->x = box->x + w + 8;
    xb->y = box->y;
}''', "ps_geom")

rep('''    ui_ps_geom(p, &box, &xb);
    cy = box.y + box.h / 2;
    if (ui_ps_focus)
        SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 80);
    else
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, ui_pf_in(&box, ui_prefs_mx, ui_prefs_my) ? 40 : 26);
    ui_pill(&box);
    ui_icon(UI_IC_SEARCH''',
'''    int ink = ui_ink_dark;

    ui_ink_dark = 0;                            /* v90b: the pill is smoked: white text on it, in Solid too */
    ui_ps_geom(p, &box, &xb);
    cy = box.y + box.h / 2;
    ui_pnl_pill(&box, ui_pf_in(&box, ui_prefs_mx, ui_prefs_my), ui_ps_focus);
    ui_ib_add(&box);
    ui_icon(UI_IC_SEARCH''', "ps_draw head")

rep('''        SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 50 : 26);
        ui_pill(&xb);
        ui_icon(UI_IC_X, xb.x + (xb.w - 14) / 2, cy, 14, 245, 245, 245, hot ? 255 : 210);
    }
}''',
'''        ui_pnl_pill(&xb, hot, 0);
        ui_icon(UI_IC_X, xb.x + (xb.w - 14) / 2, cy, 14, 245, 245, 245, hot ? 255 : 210);
    }
    ui_ink_dark = ink;
}''', "ps_draw x")

# the search box is drawn after the rows now
rep("    ui_ps_draw(&p);                             /* the search box (and its x) */\n", "", "ps_draw call removed")
rep('''    SDL_RenderSetClipRect(renderer, NULL);
    if (ui_ps_q[0] && n == 0) {                 /* v83: nothing matches */''',
'''    SDL_RenderSetClipRect(renderer, NULL);
    ui_ps_draw(&p);                             /* v90b: the search pill floats over the page: the rows scroll under it */
    if (ui_ps_q[0] && n == 0) {                 /* v83: nothing matches */''', "ps_draw after rows")

rep('''    int i, n = 0, y = 0;

    for (i = 0; i < SETTINGS_N && n < max; i++) {''',
'''    int i, n = 0, y = UI_PS_PAD;                /* v90b: the search pill floats over the top of the page */

    for (i = 0; i < SETTINGS_N && n < max; i++) {''', "pg_build pad")

rep('''static SDL_Rect ui_prefs_rect(int ww, int wh)
{''',
'''/* v90b: the scroll bar of the page: the zone where it can be taken (UI_SB_HIT wide), and its thumb */
static void ui_pg_sb_geom(const SDL_Rect *view, SDL_Rect *tr, SDL_Rect *th)
{
    tr->x = view->x + view->w - UI_SB_HIT;
    tr->y = view->y + 4;
    tr->w = UI_SB_HIT;
    tr->h = view->h - 8;
    *th = *tr;
    th->h = FFMIN(FFMAX(tr->h * view->h / FFMAX(ui_pg_total, 1), 28), tr->h);
    th->y = tr->y + (int)((tr->h - th->h) * (ui_pg_max > 0 ? ui_pg_off / ui_pg_max : 0.0) + 0.5);
}

static void ui_pg_sb_to(const SDL_Rect *view, int y)
{
    SDL_Rect tr, th;
    double f;

    ui_pg_sb_geom(view, &tr, &th);
    if (tr.h - th.h <= 0)
        return;
    f = av_clipd((double)(y - ui_pg_sbgrab - tr.y) / (tr.h - th.h), 0.0, 1.0);
    ui_pg_off = ui_pg_tgt = f * ui_pg_max;
}

static SDL_Rect ui_prefs_rect(int ww, int wh)
{''', "pg sb geom")

rep("    ui_pg_max = FFMAX(total - view.h, 0);\n", "    ui_pg_max = FFMAX(total - view.h, 0);\n    ui_pg_total = total;\n", "pg total")

rep('''        SDL_Rect tr, th;

        tr.x = view.x + view.w - 6;
        tr.y = view.y + 4;
        tr.w = 3;
        tr.h = view.h - 8;
        th = tr;
        th.h = FFMAX(tr.h * view.h / FFMAX(total, 1), 20);
        th.y = tr.y + (int)((tr.h - th.h) * (ui_pg_off / ui_pg_max) + 0.5);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 30);
        ui_pill(&tr);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 120);
        ui_pill(&th);''',
'''        SDL_Rect tr, th, vt, vh;
        int hot = ui_pg_sbdrag || (ui_prefs_mx >= view.x + view.w - UI_SB_HIT && ui_prefs_mx < view.x + view.w &&
                                   ui_prefs_my >= view.y && ui_prefs_my < view.y + view.h), bw = hot ? 5 : 3;

        ui_pg_sb_geom(&view, &tr, &th);         /* v90b: it can be taken and dragged; it thickens under the mouse */
        vt = tr;
        vt.w = bw;
        vt.x = view.x + view.w - 4 - bw;
        vh = th;
        vh.w = bw;
        vh.x = vt.x;
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 40 : 30);
        ui_pill(&vt);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 170 : 120);
        ui_pill(&vh);''', "pg scrollbar draw")

rep('''        } else if (ui_ps_click(&p, x, y)) {
            ui_cp_blur();                       /* v83: the search box or its x took the click */''',
'''        } else if (ui_ps_click(&p, x, y)) {
            ui_cp_blur();                       /* v83: the search box or its x took the click */
        } else if (ui_pg_max > 0 && x >= view.x + view.w - UI_SB_HIT && x < view.x + view.w && y >= view.y && y < view.y + view.h) {
            SDL_Rect tr, th;                    /* v90b: the scroll bar: the thumb is taken where it is, the track jumps */

            ui_cp_blur();
            ui_pg_sb_geom(&view, &tr, &th);
            ui_pg_sbgrab = (y >= th.y && y < th.y + th.h) ? y - th.y : th.h / 2;
            ui_pg_sbdrag = 1;
            SDL_CaptureMouse(SDL_TRUE);
            ui_pg_sb_to(&view, y);''', "pg sb mouse down")

rep('''    if (ui_be_drag && ev->type == SDL_MOUSEMOTION) {            /* v84: a chip of the bar editor follows the mouse */''',
'''    if (ui_pg_sbdrag && ev->type == SDL_MOUSEMOTION) {          /* v90b: the scroll bar follows the mouse */
        ui_pg_sb_to(&view, ev->motion.y);
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (ui_pg_sbdrag && ev->type == SDL_MOUSEBUTTONUP) {
        ui_pg_sbdrag = 0;
        SDL_CaptureMouse(SDL_FALSE);
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (ui_be_drag && ev->type == SDL_MOUSEMOTION) {            /* v84: a chip of the bar editor follows the mouse */''', "pg sb events")

# ---------------------------------------------------------------- 3 + 4. File picker
rep("    SDL_Rect p, top, side, list, sbox, crumbs, ok, extra, all, hid, back, fwd, upb, sortb, gridb, srchb, closeb;",
    "    SDL_Rect p, top, side, list, sbox, sxb, crumbs, ok, extra, all, hid, back, fwd, upb, sortb, gridb, srchb, closeb;", "UiPkLay sxb")

rep("static double ui_pk_sc = 0.0;                   /* scrolled, in pixels */",
    '''static double ui_pk_sc = 0.0;                   /* scrolled, in pixels */
static int ui_pk_sbdrag = 0, ui_pk_sbgrab = 0;  /* v90b: the scroll bar is being dragged (where in the thumb it was taken) */''', "pk statics")

rep("    key = key * 7919 + ui_pk_rows_ver;\n", "    key = key * 7919 + ui_pk_rows_ver;\n    key = key * 2 + (L->sbox_on ? 1 : 0);       /* v90b: the floating search pill leaves room at the top */\n", "pk key")
rep("    y = 6;\n    for (i = 0; i < ui_pk_nrw; i++) {\n        UiPkRow *w = &ui_pk_rw[i];\n\n        if (w->kind == 2) {",
    "    y = 6 + (L->sbox_on ? UI_PK_SBOX : 0);      /* v90b */\n    for (i = 0; i < ui_pk_nrw; i++) {\n        UiPkRow *w = &ui_pk_rw[i];\n\n        if (w->kind == 2) {", "pk relayout pad")
rep("    top = ui_pk_rw[ui_pk_cur].r.y - 4;\n", "    top = ui_pk_rw[ui_pk_cur].r.y - 4 - (L->sbox_on ? UI_PK_SBOX : 0);     /* v90b: not under the search pill */\n", "pk show cursor")

rep('''    L->list.y = L->p.y + UI_PK_TOP + (L->sbox_on ? UI_PK_SBOX : 0);
    L->list.w = L->p.w - L->side.w;
    L->list.h = L->p.h - UI_PK_TOP - UI_PK_FOOT - (L->sbox_on ? UI_PK_SBOX : 0);
    L->sbox.x = L->list.x + 14;
    L->sbox.y = L->p.y + UI_PK_TOP + 6;
    L->sbox.w = L->list.w - 28;
    L->sbox.h = UI_PK_SBOX - 12;
''',
'''    L->list.y = L->p.y + UI_PK_TOP;
    L->list.w = L->p.w - L->side.w;
    L->list.h = L->p.h - UI_PK_TOP - UI_PK_FOOT;
    {                                           /* v90b: the search pill floats over the top of the list, with its x beside it */
        int sh = UI_PK_SBOX - 12, sw = av_clip(L->list.w * 7 / 10, 160, 520), tot;

        sw = FFMAX(FFMIN(sw, L->list.w - 28 - sh - 8), 100);
        tot = sw + sh + 8;
        L->sbox.x = L->list.x + (L->list.w - tot) / 2;
        L->sbox.y = L->list.y + 6;
        L->sbox.w = sw;
        L->sbox.h = sh;
        L->sxb = L->sbox;
        L->sxb.x = L->sbox.x + sw + 8;
        L->sxb.w = sh;
    }
''', "pk layout")

# scroll bar helpers (before ui_pk_draw)
rep('''static void ui_pk_draw(void)
{
    UiPkLay L;''',
'''/* v90b: the scroll bar of the list: the zone where it can be taken, and its thumb */
static void ui_pk_sb_geom(const UiPkLay *L, SDL_Rect *tr, SDL_Rect *th)
{
    tr->x = L->list.x + L->list.w - UI_SB_HIT;
    tr->y = L->list.y + 4;
    tr->w = UI_SB_HIT;
    tr->h = L->list.h - 8;
    *th = *tr;
    th->h = FFMIN(FFMAX(tr->h * L->list.h / FFMAX(ui_pk_content_h, 1), 28), tr->h);
    th->y = tr->y + (int)((tr->h - th->h) * (ui_pk_content_h > L->list.h ? ui_pk_sc / (ui_pk_content_h - L->list.h) : 0.0) + 0.5);
}

static void ui_pk_sb_to(const UiPkLay *L, int y)
{
    SDL_Rect tr, th;
    double f;

    ui_pk_sb_geom(L, &tr, &th);
    if (tr.h - th.h <= 0)
        return;
    f = av_clipd((double)(y - ui_pk_sbgrab - tr.y) / (tr.h - th.h), 0.0, 1.0);
    ui_pk_goal = -1.0;
    ui_pk_sc = f * ui_pk_maxsc(L);
}

static void ui_pk_draw(void)
{
    UiPkLay L;''', "pk sb helpers")

# the old search box (a fixed row) goes; the pill is drawn after the list
cut("    /* ---- the search box ---- */\n    if (L.sbox_on) {\n", "    /* ---- the list, or the grid ---- */\n",
    "", "pk old search box")

rep('''    if (ui_pk_content_h > L.list.h) {           /* where in the list the view is */
        double fh = (double)L.list.h / ui_pk_content_h;

        r.w = 4;
        r.h = FFMAX((int)(L.list.h * fh), 24);
        r.x = L.list.x + L.list.w - 8;
        r.y = L.list.y + (int)((L.list.h - r.h) * (ui_pk_sc / (ui_pk_content_h - L.list.h)));
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 70);
        ui_pill(&r);
    }
    SDL_RenderSetClipRect(renderer, NULL);
''',
'''    if (ui_pk_content_h > L.list.h) {           /* where in the list the view is: it can be taken and dragged (v90b) */
        SDL_Rect tr, th;
        int hot = ui_pk_sbdrag || (mx >= L.list.x + L.list.w - UI_SB_HIT && mx < L.list.x + L.list.w && my >= L.list.y && my < L.list.y + L.list.h);

        ui_pk_sb_geom(&L, &tr, &th);
        r = th;
        r.w = hot ? 5 : 4;
        r.x = L.list.x + L.list.w - 4 - r.w;
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 130 : 70);
        ui_pill(&r);
    }
    SDL_RenderSetClipRect(renderer, NULL);
    if (L.sbox_on) {                            /* v90b: the search box floats over the top of the list (the rows scroll under it), with an x beside it */
        int tw, ink = ui_ink_dark, cyb = L.sbox.y + L.sbox.h / 2, xhot = ui_pk_in(&L.sxb, mx, my);

        ui_ink_dark = 0;
        ui_pnl_pill(&L.sbox, 0, 1);
        ui_ib_add(&L.sbox);
        ui_icon(UI_IC_SEARCH, L.sbox.x + 12, cyb, 18, 200, 200, 200, 255);
        if (ui_pk_filter[0]) {
            snprintf(tmp, sizeof(tmp), "%s", ui_pk_filter);
            ui_fit_text(tmp, 17, L.sbox.w - 70);
            tw = ui_text_width(tmp, 17);
            ui_label(L.sbox.x + 40, cyb, tmp, 17, 245, 245, 245, 255);
            if ((av_gettime_relative() / 500000) % 2 == 0) {
                SDL_SetRenderDrawColor(renderer, 245, 245, 245, 220);
                SDL_RenderDrawLine(renderer, L.sbox.x + 42 + tw, L.sbox.y + 9, L.sbox.x + 42 + tw, L.sbox.y + L.sbox.h - 9);
            }
        } else {
            ui_label(L.sbox.x + 40, cyb, "Type to search here, below and elsewhere", 16, 150, 150, 150, 255);
        }
        ui_pnl_pill(&L.sxb, xhot, 0);
        ui_icon(UI_IC_X, L.sxb.x + (L.sxb.w - 14) / 2, cyb, 14, 245, 245, 245, xhot ? 255 : 210);
        ui_ink_dark = ink;
    }
''', "pk scrollbar and pill")

# picker mouse
rep('''    ui_pk_relayout(&L);
    ui_wake();
    if (ev->type != SDL_MOUSEMOTION && ev->type != SDL_MOUSEBUTTONDOWN) {''',
'''    ui_pk_relayout(&L);
    ui_wake();
    if (ui_pk_sbdrag) {                         /* v90b: the scroll bar follows the mouse until the button is let go */
        if (ev->type == SDL_MOUSEMOTION) {
            ui_pk_sb_to(&L, ev->motion.y);
            if (is)
                is->force_refresh = 1;
            return 1;
        }
        if (ev->type == SDL_MOUSEBUTTONUP) {
            ui_pk_sbdrag = 0;
            SDL_CaptureMouse(SDL_FALSE);
            if (is)
                is->force_refresh = 1;
            return 1;
        }
    }
    if (ev->type != SDL_MOUSEMOTION && ev->type != SDL_MOUSEBUTTONDOWN) {''', "pk mouse drag")

rep('''    if (ui_pk_hrow >= 0 && ui_pk_rw[ui_pk_hrow].kind == 2)
        ui_pk_hrow = -1;
    ui_pk_hnode = -1;''',
'''    if (ui_pk_hrow >= 0 && ui_pk_rw[ui_pk_hrow].kind == 2)
        ui_pk_hrow = -1;
    if (L.sbox_on && (ui_pk_in(&L.sbox, x, y) || ui_pk_in(&L.sxb, x, y)))
        ui_pk_hrow = -1;                        /* v90b: the floating search pill is above the rows */
    ui_pk_hnode = -1;''', "pk hrow")

rep('''    else if (ui_pk_in(&L.closeb, x, y))
        ui_pk_hbtn = 26;
    else if (ui_pk_in(&L.ok, x, y))''',
'''    else if (ui_pk_in(&L.closeb, x, y))
        ui_pk_hbtn = 26;
    else if (L.sbox_on && ui_pk_in(&L.sxb, x, y))
        ui_pk_hbtn = 27;                        /* v90b: the x of the search pill */
    else if (ui_pk_in(&L.ok, x, y))''', "pk hbtn 27")

rep('''        } else if (!ui_pk_in(&L.p, x, y)) {
            ui_pk_close(is);                    /* a click outside closes it */''',
'''        } else if (ui_pk_content_h > L.list.h && x >= L.list.x + L.list.w - UI_SB_HIT && x < L.list.x + L.list.w &&
                   y >= L.list.y && y < L.list.y + L.list.h && !(L.sbox_on && ui_pk_in(&L.sxb, x, y))) {
            SDL_Rect tr, th;                    /* v90b: the scroll bar: the thumb is taken where it is, the track jumps */

            ui_pk_sb_geom(&L, &tr, &th);
            ui_pk_sbgrab = (y >= th.y && y < th.y + th.h) ? y - th.y : th.h / 2;
            ui_pk_sbdrag = 1;
            SDL_CaptureMouse(SDL_TRUE);
            ui_pk_sb_to(&L, y);
        } else if (!ui_pk_in(&L.p, x, y)) {
            ui_pk_close(is);                    /* a click outside closes it */''', "pk sb down")

rep('''        } else if (ui_pk_hbtn == 26) {
            ui_pk_close(is);
        } else if (ui_pk_hbtn == 1) {''',
'''        } else if (ui_pk_hbtn == 26) {
            ui_pk_close(is);
        } else if (ui_pk_hbtn == 27) {
            ui_pk_toggle_search();              /* v90b: the x puts the search away (the text goes, the list is whole again) */
        } else if (ui_pk_hbtn == 1) {''', "pk x action")

# ---------------------------------------------------------------- 4. tiled view: the x of the search
rep("static SDL_Rect ui_tv_sbox;                     /* v65: where the search box was drawn last, for a tap on it */",
    '''static SDL_Rect ui_tv_sbox;                     /* v65: where the search box was drawn last, for a tap on it */
static SDL_Rect ui_tv_xbtn;                     /* v90b: the x that puts the search away, round, after the other buttons */
static int ui_tv_xbtn_ok = 0;                   /* v90b: 1 = it is on screen (a search is going on) */''', "tv x decl")

rep("    box.w = FFMIN(box.w, W - 16 - 2 * (box.h + 10));            /* v76: room for both buttons in both views, so nothing moves on a click */\n    box.x = (W - box.w - 2 * (box.h + 10)) / 2;",
    "    box.w = FFMIN(box.w, W - 16 - 3 * (box.h + 10));            /* v76: room for both buttons in both views, so nothing moves on a click (v90b: and for the x) */\n    box.x = (W - box.w - 3 * (box.h + 10)) / 2;", "tv box")

rep("    ui_tv_zbtn_ok = ui_tv_sbox_ok && cfg_tv_list;\n",
    '''    ui_tv_zbtn_ok = ui_tv_sbox_ok && cfg_tv_list;
    ui_tv_xbtn = ui_tv_pbtn;                    /* v90b: the x takes the next place: the size button's in the Grid view, the one after it in the List view */
    ui_tv_xbtn.x = ui_tv_pbtn.x + (cfg_tv_list ? 2 : 1) * (box.h + 10);
    ui_tv_xbtn_ok = ui_tv_sbox_ok && (ui_tv_q[0] || ui_tv_searching);
''', "tv x geom")

rep('''        ui_icon(UI_IC_SEARCH, ix, cy, ipx, 210, 210, 210, al);
        if (ui_tv_q[0]) {''',
'''        if (ui_tv_xbtn_ok) {                    /* v90b: the x: it closes the search, like Esc */
            int hotx = ui_hov_x >= ui_tv_xbtn.x && ui_hov_x < ui_tv_xbtn.x + ui_tv_xbtn.w && ui_hov_y >= ui_tv_xbtn.y &&
                       ui_hov_y < ui_tv_xbtn.y + ui_tv_xbtn.h, gx = sm ? 14 : 16;

            ui_float_glass(&ui_tv_xbtn, fb, al, hotx);
            ui_icon(UI_IC_X, ui_tv_xbtn.x + (ui_tv_xbtn.w - gx) / 2, ui_tv_xbtn.y + ui_tv_xbtn.h / 2, gx, 210, 210, 210,
                    al * (hotx ? 255 : 200) / 255);
        }
        ui_icon(UI_IC_SEARCH, ix, cy, ipx, 210, 210, 210, al);
        if (ui_tv_q[0]) {''', "tv x draw")

rep('''static int ui_tv_click(VideoState *is, int x, int y)
{
    int sec, item;
''',
'''static int ui_tv_click(VideoState *is, int x, int y)
{
    int sec, item;

    if (ui_tv_on(is) && ui_tv_cap(is) && !ui_sf_mode && ui_tv_xbtn_ok && !ui_tvc_open && !ui_tvp_open &&
        x >= ui_tv_xbtn.x && x < ui_tv_xbtn.x + ui_tv_xbtn.w && y >= ui_tv_xbtn.y && y < ui_tv_xbtn.y + ui_tv_xbtn.h) {
        ui_tv_q[0] = 0;                         /* v90b: the x: the search ends, as with Esc */
        ui_tv_searching = 0;
        ui_tv_search();
        ui_tv_moving = 1;
        is->force_refresh = 1;
        return 1;
    }
''', "tv x click")

open(path, "w", encoding="utf-8").write(src)
print("Done: %d edit(s) applied, 0 already there" % count)
