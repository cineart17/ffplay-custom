#!/usr/bin/env python3
"""v103o: standard text box behaviour in all six boxes.
Boxes: Preferences search, tiled view search, file picker search, path bar (Ctrl+L),
playlist name, colour hex.  Run from ~/build/ffmpeg-6.1.1."""
import sys, os

P = "fftools/ffplay.c"
if not os.path.exists(P):
    sys.exit("run this from ~/build/ffmpeg-6.1.1")
src = open(P, encoding="utf-8", errors="surrogateescape").read()
if "v103o" in src:
    sys.exit("already there: v103o")
if "v103n" not in src:
    print("note: no v103n mark found; the edits below still have to match exactly")

N = 0


def edit(name, old, new, count=1):
    global src, N
    have = src.count(old)
    if have != count:
        sys.exit("FAILED %s: expected %d match(es), found %d. Nothing was written." % (name, count, have))
    src = src.replace(old, new)
    N += 1
    print("ok", name)


# ---------------------------------------------------------------- 1. shared state, registration, highlight
CORE = r'''
/* ===== v103o: standard text box behaviour. A box says where it is while it is drawn; one handler does the rest ===== */
enum { UI_TX_PS, UI_TX_TV, UI_TX_PK, UI_TX_LOC, UI_TX_APL, UI_TX_HEX, UI_TX_N };
static struct {
    char *b;            /* the text */
    int max;            /* the most bytes it may hold */
    int *cur;           /* its caret */
    int anc;            /* where the selection started, -1 = nothing selected */
    SDL_Rect r;         /* where the box is */
    int tx, st, px;     /* the left edge of the text, the first byte shown, the text size */
} ui_tx[UI_TX_N] = { {0, 0, 0, -1}, {0, 0, 0, -1}, {0, 0, 0, -1}, {0, 0, 0, -1}, {0, 0, 0, -1}, {0, 0, 0, -1} };
static int ui_tx_new, ui_tx_vis;            /* bit per box: drawn in this picture / in the last one shown */
static int ui_loc_cur, ui_apl_cur, ui_hex_cur, ui_apl_fresh;

/* the two ends of the selection; returns 0 when nothing is selected */
static int ui_tx_range(int id, int *a, int *b)
{
    int n, c, s;

    if (!ui_tx[id].b)
        return 0;
    n = (int)strlen(ui_tx[id].b);
    c = *ui_tx[id].cur = av_clip(*ui_tx[id].cur, 0, n);
    s = ui_tx[id].anc;
    if (s > n || !n)
        s = ui_tx[id].anc = -1;
    if (s < 0 || s == c)
        return 0;
    *a = FFMIN(s, c);
    *b = FFMAX(s, c);
    return 1;
}

static void ui_tx_reg(int id, char *b, int max, int *cur, const SDL_Rect *r, int tx, int st, int px, int *fresh)
{
    ui_tx[id].b = b;
    ui_tx[id].max = max;
    ui_tx[id].cur = cur;
    ui_tx[id].r = *r;
    ui_tx[id].tx = tx;
    ui_tx[id].st = st;
    ui_tx[id].px = px;
    ui_tx_new |= 1 << id;
    if (fresh && *fresh) {              /* a box that opens with text in it: all of it is selected, typing replaces it */
        ui_tx[id].anc = 0;
        *cur = (int)strlen(b);
        *fresh = 0;
    }
}

/* the highlight behind the selected letters (call it before the text is drawn) */
static void ui_tx_sel(int id, int tx, int cy, int px, int st, int maxw)
{
    int a, b, x0, x1;
    SDL_Rect h;

    if (!ui_tx_range(id, &a, &b) || b <= st)
        return;
    x0 = ui_ed_cx(ui_tx[id].b, st, FFMAX(a, st), px);
    x1 = FFMIN(ui_ed_cx(ui_tx[id].b, st, b, px), maxw);
    if (x1 <= x0)
        return;
    h.x = tx + x0;
    h.y = cy - (px * 3 / 4);
    h.w = x1 - x0;
    h.h = px * 3 / 2;
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 135);
    SDL_RenderFillRect(renderer, &h);
}

static void ui_ps_add(const char *t)
'''
edit("core", "\nstatic void ui_ps_add(const char *t)\n", CORE)
edit("measure long paths", "    char t[300];\n\n    snprintf(t, sizeof(t), \"%.*s\", FFMAX(c - s, 0), b + s);",
     "    char t[4096];                                       /* v103o: the path bar can be long */\n\n    snprintf(t, sizeof(t), \"%.*s\", FFMAX(c - s, 0), b + s);")

# ---------------------------------------------------------------- 2. the boxes say where they are
edit("prefs search box",
     '''        SDL_RenderSetClipRect(renderer, &cr);   /* the text only shows where the pill already is */
        if (!ui_ps_q[0]) {''',
     '''        SDL_RenderSetClipRect(renderer, &cr);   /* the text only shows where the pill already is */
        if (ui_ps_t > 0.5) {                    /* v103o */
            int st0 = ui_ed_start(ui_ps_q, av_clip(ui_ps_cur, 0, (int)strlen(ui_ps_q)), px, room - 4);

            ui_tx_reg(UI_TX_PS, ui_ps_q, UI_PS_MAX, &ui_ps_cur, &cr, tx, st0, px, NULL);
            ui_tx_sel(UI_TX_PS, tx, cy, px, st0, room);
        }
        if (!ui_ps_q[0]) {''')

edit("tiled view search box",
     '''        ui_icon(UI_IC_SEARCH, ix, cy, ipx, 210, 210, 210, al);
        if (ui_tv_q[0]) {''',
     '''        ui_icon(UI_IC_SEARCH, ix, cy, ipx, 210, 210, 210, al);
        {                                       /* v103o */
            SDL_Rect tr = { tx - 6, cy - 18, fw + 12, 36 };
            int st0 = ui_ed_start(ui_tv_q, av_clip(ui_tv_cur, 0, (int)strlen(ui_tv_q)), tpx, fw);

            ui_tx_reg(UI_TX_TV, ui_tv_q, (int)sizeof(ui_tv_q) - 2, &ui_tv_cur, &tr, tx, st0, tpx, NULL);
            ui_tx_sel(UI_TX_TV, tx, cy, tpx, st0, fw);
        }
        if (ui_tv_q[0]) {''')

edit("picker search box",
     '''            SDL_RenderSetClipRect(renderer, &cr);       /* the text only shows where the pill already is */
            if (ui_pk_filter[0]) {''',
     '''            SDL_RenderSetClipRect(renderer, &cr);       /* the text only shows where the pill already is */
            if (sopen) {                                /* v103o */
                int st0 = ui_ed_start(ui_pk_filter, av_clip(ui_pkf_cur, 0, (int)strlen(ui_pk_filter)), 17, FFMAX(rm - 10, 20));

                ui_tx_reg(UI_TX_PK, ui_pk_filter, (int)sizeof(ui_pk_filter) - 2, &ui_pkf_cur, &cr, tx0 + 4, st0, 17, NULL);
                ui_tx_sel(UI_TX_PK, tx0 + 4, cyb, 17, st0, FFMAX(rm - 10, 20));
            }
            if (ui_pk_filter[0]) {''')

edit("picker search: caret in an empty box",
     ''' : "Search", 16, 150, 150, 150, a);
            }''',
     ''' : "Search", 16, 150, 150, 150, a);
                if (sopen && (av_gettime_relative() / 500000) % 2 == 0) {      /* v103o */
                    SDL_SetRenderDrawColor(renderer, 245, 245, 245, a);
                    SDL_RenderDrawLine(renderer, tx0 + 2, L.sbox.y + 9, tx0 + 2, L.sbox.y + L.sbox.h - 9);
                }
            }''')

a = src.index("    if (ui_pk_loc_on) {                         /* v51: Ctrl+L: the path is typed */")
b = src.index("    } else if (ui_pk_pl[0]) {                   /* v54: a playlist is open */", a)
LOC = r'''    if (ui_pk_loc_on) {                         /* v51: Ctrl+L: the path is typed (v103o: caret and selection) */
        int avail = L.crumbs.w - 40, tx = L.crumbs.x + 18, cy = L.crumbs.y + L.crumbs.h / 2;
        int c = av_clip(ui_loc_cur, 0, (int)strlen(ui_pk_loc)), st;
        SDL_Rect cr = { tx - 6, L.crumbs.y, avail + 12, L.crumbs.h };

        if (ui_pk_loc_fresh)
            c = (int)strlen(ui_pk_loc);
        st = ui_ed_start(ui_pk_loc, c, 16, avail);
        ui_tx_reg(UI_TX_LOC, ui_pk_loc, (int)sizeof(ui_pk_loc) - 1, &ui_loc_cur, &cr, tx, st, 16, &ui_pk_loc_fresh);
        SDL_RenderSetClipRect(renderer, &cr);
        ui_tx_sel(UI_TX_LOC, tx, cy, 16, st, avail);
        ui_label(tx, cy, ui_pk_loc + st, 16, 245, 245, 245, 255);
        if ((av_gettime_relative() / 500000) % 2 == 0) {
            int x = tx + ui_ed_cx(ui_pk_loc, st, ui_loc_cur, 16) + 1;

            SDL_SetRenderDrawColor(renderer, 245, 245, 245, 220);
            SDL_RenderDrawLine(renderer, x, L.crumbs.y + 7, x, L.crumbs.y + L.crumbs.h - 7);
        }
        SDL_RenderSetClipRect(renderer, NULL);
'''
src = src[:a] + LOC + src[b:]
N += 1
print("ok path bar")

a = src.index("            snprintf(t, sizeof(t), \"%s\", ui_apl_text);\n")
b = src.index("            SDL_SetRenderDrawColor(renderer, ar, ag, ab, 200);\n", a)
APL = r'''            SDL_Rect nr = { fx - 2, fy - 14, fw + 4, 30 };      /* v103o: caret and selection */
            int st;

            if (ui_apl_fresh)
                ui_apl_cur = (int)strlen(ui_apl_text);
            st = ui_ed_start(ui_apl_text, av_clip(ui_apl_cur, 0, (int)strlen(ui_apl_text)), 18, fw - 8);
            ui_tx_reg(UI_TX_APL, ui_apl_text, PL_NAME - 5, &ui_apl_cur, &nr, fx, st, 18, &ui_apl_fresh);
            snprintf(t, sizeof(t), "%s", ui_apl_text + st);
            ui_fit_text(t, 18, fw - 4);
            tw = ui_ed_cx(ui_apl_text, st, ui_apl_cur, 18);
            ui_tx_sel(UI_TX_APL, fx, fy, 18, st, fw - 4);
            if (t[0])
                ui_label(fx, fy, t, 18, 245, 245, 245, 255);
            else
                ui_label(fx, fy, "Name", 18, 150, 150, 150, 255);
'''
src = src[:a] + APL + src[b:]
N += 1
print("ok playlist name box")
edit("rename selects the old name",
     '''    snprintf(ui_apl_text, sizeof(ui_apl_text), "%.95s", name);
}''',
     '''    snprintf(ui_apl_text, sizeof(ui_apl_text), "%.95s", name);
    ui_apl_fresh = 1;                                   /* v103o */
}''')

edit("hex box",
     '''    ui_label(G.hex.x + 12, G.hex.y + G.hex.h / 2, text, 15, 235, 235, 235, 255);
    if (ui_cp_focus) {''',
     '''    {                                           /* v103o */
        int hx = G.hex.x + 12 + ui_text_width("#", 15);

        if (!ui_cp_focus)
            ui_tx[UI_TX_HEX].anc = -1;
        ui_tx_reg(UI_TX_HEX, ui_cp_hex, 6, &ui_hex_cur, &G.hex, hx, 0, 15, ui_cp_focus ? &ui_cp_fresh : NULL);
        ui_tx_sel(UI_TX_HEX, hx, G.hex.y + G.hex.h / 2, 15, 0, G.hex.w);
    }
    ui_label(G.hex.x + 12, G.hex.y + G.hex.h / 2, text, 15, 235, 235, 235, 255);
    if (ui_cp_focus) {''')
edit("hex caret",
     "SDL_Rect caret = { G.hex.x + 12 + ui_text_width(text, 15) + 1, G.hex.y + 5, 1, G.hex.h - 10 };",
     "SDL_Rect caret = { ui_tx[UI_TX_HEX].tx + ui_ed_cx(ui_cp_hex, 0, av_clip(ui_hex_cur, 0, (int)strlen(ui_cp_hex)), 15) + 1,\n                               G.hex.y + 5, 1, G.hex.h - 10 };")

# ---------------------------------------------------------------- 3. icons
edit("icon names", "       UI_IC_THEME,\n       UI_IC_N };",
     "       UI_IC_THEME,\n       UI_IC_SELALL, UI_IC_CUT, UI_IC_COPY, UI_IC_PASTE,      /* v103o */\n       UI_IC_N };")
edit("icon shapes",
     "    case UI_IC_THEME:                           /* v103: a palette: a round board with paint dots */\n",
     r'''    case UI_IC_SELALL: {                        /* v103o: four corners around a small square */
        static const float c1[] = { 4, 8, 4, 4, 8, 4 }, c2[] = { 16, 4, 20, 4, 20, 8 };
        static const float c3[] = { 20, 16, 20, 20, 16, 20 }, c4[] = { 8, 20, 4, 20, 4, 16 };
        static const float in[] = { 9, 9, 15, 9, 15, 15, 9, 15 };

        ic_poly(c1, 3, 0);
        ic_poly(c2, 3, 0);
        ic_poly(c3, 3, 0);
        ic_poly(c4, 3, 0);
        ic_poly(in, 4, 1);
        break;
    }
    case UI_IC_CUT:                             /* v103o: scissors */
        ic_arc(6.5f, 18, 3, 0, 360);
        ic_arc(17.5f, 18, 3, 0, 360);
        ic_seg(8.3f, 15.6f, 17, 4);
        ic_seg(15.7f, 15.6f, 7, 4);
        break;
    case UI_IC_COPY: {                          /* v103o: two sheets */
        static const float fr[] = { 9, 9, 20, 9, 20, 20, 9, 20 };
        static const float bk[] = { 15, 9, 15, 4, 4, 4, 4, 15, 9, 15 };

        ic_poly(fr, 4, 1);
        ic_poly(bk, 5, 0);
        break;
    }
    case UI_IC_PASTE: {                         /* v103o: a clipboard */
        static const float bd[] = { 9, 5, 5, 5, 5, 21, 19, 21, 19, 5, 15, 5 };
        static const float cl[] = { 9, 3, 15, 3, 15, 7, 9, 7 };

        ic_poly(bd, 6, 0);
        ic_poly(cl, 4, 1);
        break;
    }
    case UI_IC_THEME:                           /* v103: a palette: a round board with paint dots */
''')

# ---------------------------------------------------------------- 4. the menu is drawn last
edit("menu forward", "static void ui_ib_apply(void);\n\nstatic void ui_present(void)",
     "static void ui_ib_apply(void);\nstatic void ui_tx_menu_draw(void);         /* v103o */\n\nstatic void ui_present(void)")
edit("menu on top of everything", "    ui_log_once();\n    if (last_present && t0 - last_present < 15000) {",
     "    ui_log_once();\n    ui_tx_menu_draw();                          /* v103o */\n    if (last_present && t0 - last_present < 15000) {")

# ---------------------------------------------------------------- 5. the handler
H = r'''/* ===== v103o: the handler of the text boxes: mouse, keys, clipboard and the right click menu ===== */
#define UI_TXM_W 200
#define UI_TXM_ROW 34
static int ui_txm = -1, ui_txm_x, ui_txm_y, ui_txm_hot = -1;   /* the box whose menu is open */
static int ui_tx_drag = -1, ui_tx_eat;                          /* dragging a selection; button releases to swallow */

/* is this box on the screen and not under something else? */
static int ui_tx_shown(int id)
{
    if (!(ui_tx_vis & (1 << id)))
        return 0;
    if (ui_apl_open)
        return id == UI_TX_APL && ui_apl_naming;
    if (ui_pk_open)
        return !ui_pk_cm_open && ((id == UI_TX_LOC && ui_pk_loc_on) ||
                                  (id == UI_TX_PK && !ui_pk_loc_on && (ui_pk_search_on || ui_pk_filter[0])));
    if (ui_menu_open || ui_q_open || ui_info_open || ui_ctx_open || ui_tvc_open || ui_tvp_open)
        return 0;
    if (ui_prefs_open)
        return id == UI_TX_PS || id == UI_TX_HEX;
    return id == UI_TX_TV;
}

/* the box that has the keys, or -1 */
static int ui_tx_focused(void)
{
    if (ui_tx_shown(UI_TX_APL))
        return UI_TX_APL;
    if (ui_tx_shown(UI_TX_LOC))
        return UI_TX_LOC;
    if (ui_tx_shown(UI_TX_PK))
        return UI_TX_PK;
    if (ui_tx_shown(UI_TX_HEX) && ui_cp_focus)
        return UI_TX_HEX;
    if (ui_tx_shown(UI_TX_PS) && ui_ps_focus)
        return UI_TX_PS;
    if (ui_tx_shown(UI_TX_TV) && (ui_tv_searching || ui_tv_q[0]))
        return UI_TX_TV;
    return -1;
}

static void ui_tx_focus(int id)
{
    if (id == UI_TX_PS)
        ui_ps_focus = 1;
    else if (id == UI_TX_TV) {
        ui_tv_searching = 1;
        ui_tv_moving = 1;
    } else if (id == UI_TX_HEX) {
        if (!ui_cp_focus)
            ui_tx[id].anc = -1;
        ui_cp_focus = 1;
        ui_cp_fresh = 0;
    }
    SDL_StartTextInput();
}

/* the text was changed here: tell its owner */
static void ui_tx_changed(int id)
{
    if (id == UI_TX_PS) {
        ui_ps_changed();
    } else if (id == UI_TX_TV) {
        ui_tv_searching = 1;
        ui_tv_search();
        ui_tv_moving = 1;
    } else if (id == UI_TX_PK) {
        ui_pk_search_on = 1;
        ui_pk_touched = 0;
        ui_pk_search_start();
    } else if (id == UI_TX_HEX) {
        ui_cp_hex_apply();
    }
}

static int ui_tx_cut_sel(int id)       /* removes the selected letters; 1 if there were any */
{
    int a, b;
    char *s = ui_tx[id].b;

    if (!ui_tx_range(id, &a, &b))
        return 0;
    memmove(s + a, s + b, strlen(s + b) + 1);
    *ui_tx[id].cur = a;
    ui_tx[id].anc = -1;
    return 1;
}

static void ui_tx_insert(int id, const char *t)        /* typed or pasted text, at the caret, over the selection */
{
    char one[4096], *s = ui_tx[id].b;
    int i, n = 0, room, len, m, gone = ui_tx_cut_sel(id), c;

    for (i = 0; t[i] && t[i] != '\n' && t[i] != '\r' && n < (int)sizeof(one) - 1; i++) {   /* one line only */
        unsigned char ch = t[i] == '\t' ? ' ' : (unsigned char)t[i];

        if (ch < 32 || (id == UI_TX_HEX && !av_isxdigit(ch)))
            continue;
        if (ch == ' ' && !n && !*ui_tx[id].cur && id != UI_TX_LOC)
            continue;                                   /* a search or a name does not start with a space */
        one[n++] = id == UI_TX_HEX ? (char)av_toupper(ch) : (char)ch;
    }
    len = (int)strlen(s);
    c = av_clip(*ui_tx[id].cur, 0, len);
    room = ui_tx[id].max - len;
    m = FFMIN(n, FFMAX(room, 0));
    while (m > 0 && m < n && (one[m] & 0xC0) == 0x80)   /* never half a letter */
        m--;
    if (m > 0) {
        memmove(s + c + m, s + c, len - c + 1);
        memcpy(s + c, one, m);
        *ui_tx[id].cur = c + m;
    }
    if (m > 0 || gone)
        ui_tx_changed(id);
}

static int ui_tx_cls(const char *s, int i)             /* 0 = space, 1 = part of a word, 2 = punctuation */
{
    unsigned char c = s[i];

    if (c == ' ')
        return 0;
    return c >= 128 || isalnum(c) || c == '\'' ? 1 : 2;
}

static int ui_tx_word(const char *s, int c, int dir)   /* where Ctrl+Left (-1) or Ctrl+Right (1) goes */
{
    int n = (int)strlen(s), k;

    if (dir < 0) {
        while (c > 0 && ui_tx_cls(s, ui_ed_prev(s, c)) != 1)
            c = ui_ed_prev(s, c);
        while (c > 0 && ui_tx_cls(s, ui_ed_prev(s, c)) == 1)
            c = ui_ed_prev(s, c);
        return c;
    }
    for (k = 1; k >= 0; k--)
        while (c < n && (ui_tx_cls(s, c) == 1) == k)
            c = ui_ed_next(s, c);
    return c;
}

static void ui_tx_pick_word(int id, int c)
{
    const char *s = ui_tx[id].b;
    int n = (int)strlen(s), a, b, k;

    if (!n)
        return;
    if (c >= n)
        c = ui_ed_prev(s, n);
    k = ui_tx_cls(s, c);
    for (a = c; a > 0 && ui_tx_cls(s, ui_ed_prev(s, a)) == k; a = ui_ed_prev(s, a))
        ;
    for (b = c; b < n && ui_tx_cls(s, b) == k; b = ui_ed_next(s, b))
        ;
    ui_tx[id].anc = a;
    *ui_tx[id].cur = b;
}

static void ui_tx_pick_all(int id)
{
    ui_tx[id].anc = 0;
    *ui_tx[id].cur = (int)strlen(ui_tx[id].b);
}

/* 0 = Select all, 1 = Cut, 2 = Copy, 3 = Paste */
static int ui_tx_can(int id, int what)
{
    int a, b;

    if (what == 0)
        return ui_tx[id].b[0] != 0;
    if (what == 3)
        return SDL_HasClipboardText();
    return ui_tx_range(id, &a, &b);
}

static void ui_tx_do(int id, int what)
{
    int a, b;

    if (what == 0) {
        ui_tx_pick_all(id);
    } else if (what == 3) {
        char *clip = SDL_GetClipboardText();

        if (clip) {
            if (clip[0])
                ui_tx_insert(id, clip);
            SDL_free(clip);
        }
    } else if (ui_tx_range(id, &a, &b)) {
        char t[4096];

        snprintf(t, sizeof(t), "%.*s", b - a, ui_tx[id].b + a);
        SDL_SetClipboardText(t);
        if (what == 1 && ui_tx_cut_sel(id))
            ui_tx_changed(id);
    }
}

static SDL_Rect ui_txm_rect(void)
{
    SDL_Rect r = { 0, 0, UI_TXM_W, 4 * UI_TXM_ROW + 12 };
    int ww, wh;

    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    r.x = av_clip(ui_txm_x, 4, FFMAX(ww - r.w - 4, 4));
    r.y = av_clip(ui_txm_y + r.h + 4 > wh ? ui_txm_y - r.h : ui_txm_y, 4, FFMAX(wh - r.h - 4, 4));
    return r;
}

static int ui_txm_row(int x, int y)
{
    SDL_Rect r = ui_txm_rect();

    if (x < r.x || x >= r.x + r.w || y < r.y + 6 || y >= r.y + 6 + 4 * UI_TXM_ROW)
        return -1;
    return (y - r.y - 6) / UI_TXM_ROW;
}

static void ui_tx_menu_open_at(int id, int x, int y)
{
    ui_txm = id;
    ui_txm_x = x;
    ui_txm_y = y;
    ui_txm_hot = -1;
}

/* drawn last, over everything: a floating sheet with no rim; the row under the mouse leans in and brightens */
static void ui_tx_menu_draw(void)
{
    static const char *const lab[4] = { "Select all", "Cut", "Copy", "Paste" };
    static const char *const key[4] = { "Ctrl+A", "Ctrl+X", "Ctrl+C", "Ctrl+V" };
    static const int ic[4] = { UI_IC_SELALL, UI_IC_CUT, UI_IC_COPY, UI_IC_PASTE };
    static double nud[4];
    SDL_Rect r;
    int i, ink = ui_ink_dark;

    ui_tx_vis = ui_tx_new;
    ui_tx_new = 0;
    if (ui_txm < 0)
        return;
    if (!ui_tx_shown(ui_txm)) {                 /* its box is gone */
        ui_txm = -1;
        return;
    }
    ui_ib_nn = 0;                               /* no I-beam through the menu */
    r = ui_txm_rect();
    ui_ink_dark = 0;
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    for (i = 3; i >= 1; i--) {
        SDL_Rect e = { r.x - i * 2, r.y - i * 2 + 4, r.w + i * 4, r.h + i * 4 };

        SDL_SetRenderDrawColor(renderer, 0, 0, 0, 16);
        if (!ui_aa_round(&e, 14.0 * ui_round_k() + i * 2, 2.0))
            SDL_RenderFillRect(renderer, &e);
    }
    SDL_SetRenderDrawColor(renderer, 28, 31, 39, 246);
    if (!ui_aa_round(&r, 14.0 * ui_round_k(), 2.0))
        SDL_RenderFillRect(renderer, &r);
    for (i = 0; i < 4; i++) {
        int on = ui_tx_can(ui_txm, i), cy = r.y + 6 + i * UI_TXM_ROW + UI_TXM_ROW / 2;
        int a = !on ? 80 : i == ui_txm_hot ? 255 : 205, dx;

        nud[i] += ((on && i == ui_txm_hot ? 5.0 : 0.0) - nud[i]) * 0.35;
        dx = (int)(nud[i] + 0.5);
        ui_icon(ic[i], r.x + 14 + dx, cy, 17, 245, 245, 245, a);
        ui_label(r.x + 42 + dx, cy, lab[i], 16, 245, 245, 245, a);
        ui_label(r.x + r.w - 14 - ui_text_width(key[i], 13), cy, key[i], 13, 245, 245, 245, a * 2 / 5);
    }
    ui_ink_dark = ink;
}

/* Returns 1 when the event belonged to a text box */
static int ui_tx_event(VideoState *is, SDL_Event *ev)
{
    int id, i, c, a, b, used = 0;

    if (ev->type == SDL_MOUSEBUTTONUP && (ui_tx_eat & SDL_BUTTON(ev->button.button))) {
        ui_tx_eat &= ~SDL_BUTTON(ev->button.button);
        if (ui_tx_drag >= 0) {
            ui_tx_drag = -1;
            SDL_CaptureMouse(SDL_FALSE);
        }
        return 1;
    }
    if (ui_txm >= 0 && !ui_tx_shown(ui_txm))
        ui_txm = -1;
    if (ui_txm >= 0) {                                  /* the menu is open: it has the mouse and the keys */
        if (ev->type == SDL_MOUSEMOTION) {
            ui_txm_hot = ui_txm_row(ev->motion.x, ev->motion.y);
            used = 1;
        } else if (ev->type == SDL_MOUSEBUTTONDOWN) {
            SDL_Rect r = ui_txm_rect();

            ui_tx_eat |= SDL_BUTTON(ev->button.button);
            i = ui_txm_row(ev->button.x, ev->button.y);
            if (i >= 0 && ui_tx_can(ui_txm, i))
                ui_tx_do(ui_txm, i);
            if ((i >= 0 && ui_tx_can(ui_txm, i)) || ev->button.x < r.x || ev->button.x >= r.x + r.w ||
                ev->button.y < r.y || ev->button.y >= r.y + r.h)
                ui_txm = -1;
            used = 1;
        } else if (ev->type == SDL_KEYDOWN) {
            SDL_Keycode k = ev->key.keysym.sym;

            if (k == SDLK_UP || k == SDLK_DOWN) {
                for (i = 0; i < 4; i++) {
                    ui_txm_hot = ui_txm_hot < 0 ? (k == SDLK_DOWN ? 0 : 3) : (ui_txm_hot + (k == SDLK_DOWN ? 1 : 3)) % 4;
                    if (ui_tx_can(ui_txm, ui_txm_hot))
                        break;
                }
            } else if ((k == SDLK_RETURN || k == SDLK_KP_ENTER) && ui_txm_hot >= 0) {
                if (ui_tx_can(ui_txm, ui_txm_hot))
                    ui_tx_do(ui_txm, ui_txm_hot);
                ui_txm = -1;
            } else {
                ui_txm = -1;
            }
            used = 1;
        } else if (ev->type == SDL_MOUSEWHEEL || ev->type == SDL_TEXTINPUT) {
            ui_txm = -1;
            used = 1;
        }
    } else if (ev->type == SDL_MOUSEBUTTONDOWN && (ev->button.button == SDL_BUTTON_LEFT || ev->button.button == SDL_BUTTON_RIGHT)) {
        int x = ev->button.x, y = ev->button.y;

        for (id = 0; id < UI_TX_N; id++)
            if (ui_tx_shown(id) && ui_pf_in(&ui_tx[id].r, x, y))
                break;
        if (id == UI_TX_N) {                            /* a click elsewhere drops the selection */
            for (i = 0; i < UI_TX_N; i++)
                ui_tx[i].anc = -1;
            return 0;
        }
        a = id == UI_TX_HEX && !ui_cp_focus;           /* the first click in the colour field takes all of it */
        ui_tx_focus(id);
        if (a) {
            ui_tx_pick_all(id);
            if (ev->button.button == SDL_BUTTON_RIGHT)
                ui_tx_menu_open_at(id, x, y);
            ui_tx_eat |= SDL_BUTTON(ev->button.button);
            ui_wake();
            ui_prefs_anim = 1;
            if (is)
                is->force_refresh = 1;
            return 1;
        }
        c = ui_ed_hit(ui_tx[id].b, av_clip(ui_tx[id].st, 0, (int)strlen(ui_tx[id].b)), ui_tx[id].px, x - ui_tx[id].tx);
        if (ev->button.button == SDL_BUTTON_RIGHT) {
            if (!ui_tx_range(id, &a, &b) || c < a || c > b) {   /* a right click inside the selection keeps it */
                *ui_tx[id].cur = c;
                ui_tx[id].anc = -1;
            }
            ui_tx_menu_open_at(id, x, y);
        } else if (ev->button.clicks >= 3) {
            ui_tx_pick_all(id);                         /* the whole line */
        } else if (ev->button.clicks == 2) {
            ui_tx_pick_word(id, c);
        } else {
            if (!(SDL_GetModState() & KMOD_SHIFT))
                ui_tx[id].anc = c;
            else if (!ui_tx_range(id, &a, &b))
                ui_tx[id].anc = *ui_tx[id].cur;
            *ui_tx[id].cur = c;
            ui_tx_drag = id;
            SDL_CaptureMouse(SDL_TRUE);
        }
        ui_tx_eat |= SDL_BUTTON(ev->button.button);
        used = 1;
    } else if (ev->type == SDL_MOUSEMOTION && ui_tx_drag >= 0) {
        id = ui_tx_drag;
        if (!(ev->motion.state & SDL_BUTTON_LMASK) || !ui_tx_shown(id)) {
            ui_tx_drag = -1;
            SDL_CaptureMouse(SDL_FALSE);
        } else {
            int st = av_clip(ui_tx[id].st, 0, (int)strlen(ui_tx[id].b));

            c = ev->motion.x < ui_tx[id].tx ? ui_ed_prev(ui_tx[id].b, st) :
                ui_ed_hit(ui_tx[id].b, st, ui_tx[id].px, ev->motion.x - ui_tx[id].tx);
            *ui_tx[id].cur = c;
            used = 1;
        }
    } else if (ev->type == SDL_TEXTINPUT && (id = ui_tx_focused()) >= 0) {
        if (id == UI_TX_LOC || id == UI_TX_APL || id == UI_TX_HEX) {
            ui_tx_insert(id, ev->text.text);
            used = 1;
        } else if (ui_tx_cut_sel(id)) {                 /* the searches insert it themselves, after this */
            ui_tx_changed(id);
        }
    } else if (ev->type == SDL_KEYDOWN && (id = ui_tx_focused()) >= 0) {
        SDL_Keycode k = ev->key.keysym.sym;
        int mod = ev->key.keysym.mod, ctrl = !!(mod & KMOD_CTRL), shift = !!(mod & KMOD_SHIFT);
        int sel = ui_tx_range(id, &a, &b), n = (int)strlen(ui_tx[id].b);
        int results = id == UI_TX_TV || id == UI_TX_PK;         /* plain arrows move through what was found */

        c = *ui_tx[id].cur = av_clip(*ui_tx[id].cur, 0, n);
        if (mod & (KMOD_ALT | KMOD_GUI))
            return 0;
        used = 1;
        if (ctrl && k == SDLK_a && n) {
            ui_tx_pick_all(id);
        } else if (ctrl && (k == SDLK_c || k == SDLK_INSERT)) {
            ui_tx_do(id, 2);
        } else if ((ctrl && k == SDLK_x) || (shift && k == SDLK_DELETE && sel)) {
            ui_tx_do(id, 1);
        } else if ((ctrl && k == SDLK_v) || (shift && k == SDLK_INSERT)) {
            ui_tx_do(id, 3);
        } else if (k == SDLK_APPLICATION || (shift && k == SDLK_F10)) {
            ui_tx_menu_open_at(id, ui_tx[id].tx + ui_ed_cx(ui_tx[id].b, FFMIN(ui_tx[id].st, c), c, ui_tx[id].px),
                               ui_tx[id].r.y + ui_tx[id].r.h + 4);
        } else if ((k == SDLK_LEFT || k == SDLK_RIGHT || k == SDLK_HOME || k == SDLK_END) &&
                   n && (!results || ctrl || shift || sel)) {
            int to;

            if (k == SDLK_HOME)
                to = 0;
            else if (k == SDLK_END)
                to = n;
            else if (sel && !shift && !ctrl)
                to = k == SDLK_LEFT ? a : b;
            else if (ctrl)
                to = ui_tx_word(ui_tx[id].b, c, k == SDLK_LEFT ? -1 : 1);
            else
                to = k == SDLK_LEFT ? ui_ed_prev(ui_tx[id].b, c) : ui_ed_next(ui_tx[id].b, c);
            if (!shift)
                ui_tx[id].anc = -1;
            else if (ui_tx[id].anc < 0)
                ui_tx[id].anc = c;
            *ui_tx[id].cur = to;
        } else if ((k == SDLK_BACKSPACE || k == SDLK_DELETE) && n) {
            if (!sel) {                                 /* mark what goes, then take it out */
                ui_tx[id].anc = c;
                *ui_tx[id].cur = ctrl ? ui_tx_word(ui_tx[id].b, c, k == SDLK_BACKSPACE ? -1 : 1) :
                                 k == SDLK_BACKSPACE ? ui_ed_prev(ui_tx[id].b, c) : ui_ed_next(ui_tx[id].b, c);
            }
            if (ui_tx_cut_sel(id))
                ui_tx_changed(id);
            else
                ui_tx[id].anc = -1;
        } else if (k == SDLK_TAB && id == UI_TX_LOC) {
            ui_pk_loc_complete();
            ui_loc_cur = (int)strlen(ui_pk_loc);
            ui_tx[id].anc = -1;
        } else {
            if (k == SDLK_ESCAPE)
                ui_tx[id].anc = -1;
            used = 0;                                   /* Enter, Esc and the rest do what they did */
        }
    }
    if (used) {
        ui_wake();
        ui_prefs_anim = 1;
        if (is)
            is->force_refresh = 1;
    }
    return used;
}

static void refresh_loop_wait_event(VideoState *is, SDL_Event *event) {'''
edit("handler", "static void refresh_loop_wait_event(VideoState *is, SDL_Event *event) {", H)

# ---------------------------------------------------------------- 6. both event loops ask it first
edit("idle loop", "            if (ev.type != SDL_QUIT && ui_apl_event(NULL, &ev))     /* v54: the playlist chooser comes first */",
     "            if (ev.type != SDL_QUIT && ui_tx_event(NULL, &ev))      /* v103o: the text boxes */\n                continue;\n"
     "            if (ev.type != SDL_QUIT && ui_apl_event(NULL, &ev))     /* v54: the playlist chooser comes first */")
edit("playing loop", "        if (ui_apl_event(cur_stream, &event))   /* v54: the playlist chooser comes first */",
     "        if (ui_tx_event(cur_stream, &event))    /* v103o: the text boxes */\n            continue;\n"
     "        if (ui_apl_event(cur_stream, &event))   /* v54: the playlist chooser comes first */")

open(P, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("done: %d edits" % N)
