#!/usr/bin/env python3
# patch_queue_v96.py - ffplay-custom v95b -> v96
# Run from ~/build/ffmpeg-6.1.1 (it patches fftools/ffplay.c).
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()

if "v96: " in src and "ui_set_title" in src:
    print("Already applied")
    sys.exit(0)

n_ok = 0


def patch(label, old, new, count=1):
    global src, n_ok
    c = src.count(old)
    if c != count:
        print("FAILED: %s (found %d, wanted %d)" % (label, c, count))
        sys.exit(1)
    src = src.replace(old, new)
    n_ok += 1
    print("ok: " + label)


# ---------------------------------------------------------------- icons
patch("icons: enum",
      "       UI_IC_SPEED,                             /* v93 */\n       UI_IC_N };",
      "       UI_IC_SPEED,                             /* v93 */\n"
      "       UI_IC_HOME, UI_IC_PIP, UI_IC_PLUS,       /* v96 */\n       UI_IC_N };")

patch("icons: strokes",
      "        ic_seg(12, 14, 16.5f, 8.5f);\n        break;\n    case UI_IC_MOON:",
      "        ic_seg(12, 14, 16.5f, 8.5f);\n        break;\n"
      "    case UI_IC_HOME:                            /* v96: a house: the roof, the walls and a door */\n"
      "        ic_seg(3, 11.5f, 12, 4);\n        ic_seg(12, 4, 21, 11.5f);\n"
      "        ic_seg(5.5f, 10, 5.5f, 20);\n        ic_seg(5.5f, 20, 18.5f, 20);\n        ic_seg(18.5f, 20, 18.5f, 10);\n"
      "        ic_seg(10, 20, 10, 14.5f);\n        ic_seg(10, 14.5f, 14, 14.5f);\n        ic_seg(14, 14.5f, 14, 20);\n"
      "        break;\n"
      "    case UI_IC_PIP:                             /* v96: a window with a small window in its corner */\n"
      "        ic_seg(3, 5.5f, 21, 5.5f);\n        ic_seg(3, 18.5f, 21, 18.5f);\n"
      "        ic_seg(3, 5.5f, 3, 18.5f);\n        ic_seg(21, 5.5f, 21, 18.5f);\n"
      "        ic_seg(12, 11.5f, 18, 11.5f);\n        ic_seg(12, 15.5f, 18, 15.5f);\n"
      "        ic_seg(12, 11.5f, 12, 15.5f);\n        ic_seg(18, 11.5f, 18, 15.5f);\n"
      "        break;\n"
      "    case UI_IC_PLUS:                            /* v96 */\n"
      "        ic_seg(12, 5, 12, 19);\n        ic_seg(5, 12, 19, 12);\n"
      "        break;\n"
      "    case UI_IC_MOON:")

# Preferences: the Home button row has the house
patch("prefs: Home button icon",
      "UI_IC_BOOKMARK, UI_IC_OPEN, UI_IC_BOOKMARK, UI_IC_BOOKMARK, UI_IC_VIDEO };",
      "UI_IC_HOME, UI_IC_OPEN, UI_IC_BOOKMARK, UI_IC_BOOKMARK, UI_IC_VIDEO };    /* v96: row 15 (Home button) is the house */")

# ---------------------------------------------------------------- forward declarations and small helpers
patch("forward declarations",
      "static int ui_tv_release(VideoState *is, int x, int y);\n",
      "static int ui_tv_release(VideoState *is, int x, int y);\n"
      "static int ui_tab_pip_show(Tab *t);                     /* v96 */\n"
      "static void ui_pip_toggle_tab(Tab *t);                  /* v96 */\n"
      "static void ui_pip_toggle(VideoState *is);              /* v96 */\n"
      "static void ui_set_title(const char *t);                /* v96: the window title (\"ffplay-custom : Multiple Tabs\" with several tabs) */\n"
      "static void ui_title_show(void);\n"
      "/* v96: how far the strip is in (0 to 1), later than the layout itself: the tiles of all are gone first, then the strip comes in */\n"
      "static double ui_sf_stage(double p)\n{\n    double t = av_clipd((p - 0.4) / 0.6, 0.0, 1.0);\n\n    return t * t * (3.0 - 2.0 * t);\n}\n")

# ---------------------------------------------------------------- slider scroll in Preferences
patch("prefs wheel: slider keeps the wheel even on a long page",
      "        } else if (r >= 0 && ui_pref_slider(r) && ui_pg_max <= 0) {",
      "        } else if (r >= 0 && r == UI_ROW_PICKER && ui_cp_wheel_hue(ay)) {\n"
      "            ;                                   /* v96: the wheel on the hue strip turns the hue */\n"
      "        } else if (r >= 0 && ui_pref_slider(r)) {   /* v96: a slider under the mouse always takes the wheel (the page scrolls anywhere else) */")

patch("prefs wheel: hue helper",
      "static int ui_prefs_event(VideoState *is, SDL_Event *ev)\n{",
      "/* v96: the wheel over the hue strip of the colour picker turns the hue (up = the way the volume swipe goes) */\n"
      "static int ui_cp_wheel_hue(double ay)\n{\n    SDL_Rect q;\n    UiCpGeom G;\n    int mx, my;\n\n"
      "    if (!ui_pg_picker_rect(&q))\n        return 0;\n    ui_cp_geom(&q, &G);\n    SDL_GetMouseState(&mx, &my);\n"
      "    if (!ui_pf_in(&G.hue, mx, my))\n        return 0;\n"
      "    ui_cp_hue = av_clipd(ui_cp_hue - ay * 6.0, 0.0, 359.99);\n    ui_cp_apply();\n    settings_save();\n    return 1;\n}\n\n"
      "static int ui_prefs_event(VideoState *is, SDL_Event *ev)\n{")

# ---------------------------------------------------------------- Playback panel
patch("playback: four options become three",
      "static int ui_tabopt_n(void)    /* how many options of the tab there are (v95: four) */\n{\n    return 4;\n}",
      "static int ui_tabopt_n(void)    /* how many options of the tab the panel shows (v96: three: Resume from last position lives in Preferences only) */\n{\n    return 3;\n}")

patch("playback: option rows skip Resume",
      "        for (i = 0; i < ui_tabopt_n(); i++)\n            ui_pb_add(r, &n, UI_PB_OPT, i, UI_PB_ROW);",
      "        for (i = 0; i < ui_tabopt_n(); i++) {\n"
      "            static const int shown[3] = { 0, 1, 3 };    /* v96: close at end, pause when switching, continue in PiP */\n\n"
      "            ui_pb_add(r, &n, UI_PB_OPT, shown[i], UI_PB_ROW);\n        }")

patch("playback: tab resume flag is always on (Preferences > Resume files decides)",
      "    t->resume = cfg_tab_resume;                 /* v94b */",
      "    t->resume = 1;                              /* v96: the per-tab switch is gone from the panel; Preferences > Resume files decides */")
patch("playback: first tab resume flag",
      "    ui_tabs[0].resume = cfg_tab_resume;             /* v94b */",
      "    ui_tabs[0].resume = 1;                          /* v96 */")

patch("playback: transport geometry (room for the PiP button)",
      "    spk->x = shu->x + 66;",
      "    spk->x = shu->x + 54 + 38;                  /* v96: the PiP button sits between Shuffle and the speaker */")

patch("playback: PiP rect helper",
      "/* The volume: of the stream that plays, or of the idle tab (the next stream starts at it) */",
      "/* v96: the PiP button of the transport row: before the speaker */\n"
      "static SDL_Rect ui_pb_pip_rect(const SDL_Rect *r)\n{\n    SDL_Rect rep, shu, spk, bar, q;\n\n"
      "    ui_pb_trans_geom(r, &rep, &shu, &spk, &bar);\n    q.x = shu.x + 54;\n    q.y = spk.y;\n    q.w = 30;\n    q.h = 30;\n    return q;\n}\n\n"
      "/* The volume: of the stream that plays, or of the idle tab (the next stream starts at it) */")

patch("playback: draw PiP button",
      "    hot = ui_pf_in(&spk, mx, my) && is;                 /* the speaker: mute (nothing to mute on the idle screen) */",
      "    {                                                   /* v96: picture in picture: this tab goes to its own small window (and back) */\n"
      "        SDL_Rect pp = ui_pb_pip_rect(r);\n"
      "        int can = cfg_tabs ? ui_tab_pip_show(cur_tab) : is != NULL, lit = cfg_tabs ? cur_tab->pip_win != NULL : ui_pip;\n\n"
      "        hot = can && ui_pf_in(&pp, mx, my);\n"
      "        if (hot) {\n            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 28);\n            ui_pill(&pp);\n        }\n"
      "        if (lit)\n            ui_icon(UI_IC_PIP, pp.x + 6, cy, 18, vr, vg, vb, 255);\n"
      "        else\n            ui_icon(UI_IC_PIP, pp.x + 6, cy, 18, 245, 245, 245, can ? (hot ? 255 : 210) : 90);\n    }\n\n"
      "    hot = ui_pf_in(&spk, mx, my) && is;                 /* the speaker: mute (nothing to mute on the idle screen) */")

patch("playback: click PiP button",
      "            SDL_Rect rep, shu, spk, bar;\n\n            ui_pb_trans_geom(&r, &rep, &shu, &spk, &bar);\n"
      "            if (ui_pf_in(&rep, x, y)) {\n                q_repeat = (q_repeat + 1) % 3;\n"
      "            } else if (ui_pf_in(&shu, x, y)) {\n                queue_set_shuffle(!q_shuffle);\n"
      "            } else if (ui_pf_in(&spk, x, y)) {",
      "            SDL_Rect rep, shu, spk, bar, pp = ui_pb_pip_rect(&r);\n\n            ui_pb_trans_geom(&r, &rep, &shu, &spk, &bar);\n"
      "            if (ui_pf_in(&rep, x, y)) {\n                q_repeat = (q_repeat + 1) % 3;\n"
      "            } else if (ui_pf_in(&shu, x, y)) {\n                queue_set_shuffle(!q_shuffle);\n"
      "            } else if (ui_pf_in(&pp, x, y)) {       /* v96: picture in picture */\n"
      "                if (cfg_tabs) {\n                    if (ui_tab_pip_show(cur_tab))\n                        ui_pip_toggle_tab(cur_tab);\n"
      "                } else if (is) {\n                    ui_pip_toggle(is);\n                }\n"
      "            } else if (ui_pf_in(&spk, x, y)) {")

# ---------------------------------------------------------------- the tab's right-click menu
patch("tab menu: size",
      "#define UI_TCM_ROW 30\n#define UI_TCM_W 232",
      "#define UI_TCM_ROW 40                   /* v96: larger rows, an icon in front of each */\n#define UI_TCM_W 300\n#define UI_TCM_GAP 11                   /* v96: the room (with a thin line) between two groups of rows */")

a = src.index("static SDL_Rect ui_tcm_rect(int w, int n)")
b = src.index("static void ui_tcm_close_others(int pos)")
new_menu = r'''static int ui_tcm_grp(int id)                   /* v96: the rows are in three groups: PiP and mute, New tab, Close tab and Close other tabs */
{
    return id <= 1 ? 0 : id == 2 ? 1 : 2;
}

static int ui_tcm_ry(const int *id, int i)      /* v96: where row i starts, from the top of the card */
{
    int k, g = 0;

    for (k = 1; k <= i; k++)
        if (ui_tcm_grp(id[k]) != ui_tcm_grp(id[k - 1]))
            g++;
    return 10 + i * UI_TCM_ROW + g * UI_TCM_GAP;
}

static SDL_Rect ui_tcm_rect(int w, const int *id, int n)
{
    SDL_Rect r;

    r.w = UI_TCM_W;
    r.h = ui_tcm_ry(id, n - 1) + UI_TCM_ROW + 10;
    r.x = av_clip(ui_tcm_x, 6, FFMAX(w - r.w - 6, 6));
    r.y = UI_TB_H + 4;
    return r;
}

static int ui_tcm_row_at(const SDL_Rect *r, const int *id, int n, int x, int y)
{
    int i;

    if (x < r->x || x >= r->x + r->w)
        return -1;
    for (i = 0; i < n; i++) {
        int y0 = r->y + ui_tcm_ry(id, i);

        if (y >= y0 && y < y0 + UI_TCM_ROW)
            return i;
    }
    return -1;
}

static void ui_tcm_draw(int w)
{
    int id[8], n, i, mx, my;
    SDL_Rect r;
    Tab *t;

    if (ui_tcm_pos < 0)
        return;
    if (ui_tcm_pos >= ui_ntabs || !cfg_tabs) {
        ui_tcm_pos = -1;
        return;
    }
    t = &ui_tabs[ui_tab_order[ui_tcm_pos]];
    n = ui_tcm_rows(ui_tcm_pos, id);
    r = ui_tcm_rect(w, id, n);
    SDL_GetMouseState(&mx, &my);
    ui_tcm_hover = ui_tcm_row_at(&r, id, n, mx, my);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 18, 18, 22, 238);
    ui_tab_card(&r);
    for (i = 0; i < n; i++) {
        int on = i == ui_tcm_hover, ry = r.y + ui_tcm_ry(id, i), cy = ry + UI_TCM_ROW / 2, ic, x0 = r.x + 20 + (on ? 2 : 0);

        if (i > 0 && ui_tcm_grp(id[i]) != ui_tcm_grp(id[i - 1])) {      /* a thin line between the groups */
            SDL_Rect ln = { r.x + 14, ry - UI_TCM_GAP / 2, r.w - 28, 1 };

            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 38);
            SDL_RenderFillRect(renderer, &ln);
        }
        if (on) {                               /* the row under the mouse: a soft rounded fill */
            SDL_Rect hb = { r.x + 6, ry + 2, r.w - 12, UI_TCM_ROW - 4 };

            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 24);
            ui_pill(&hb);
        }
        ic = id[i] == 0 ? UI_IC_PIP : id[i] == 1 ? UI_IC_VOLUME : id[i] == 2 ? UI_IC_PLUS : id[i] == 3 ? UI_IC_POWER : UI_IC_X;
        ui_icon(ic, x0, cy, 20, 245, 245, 245, on ? 255 : 205);
        if (id[i] == 1 && !(t->is && t->is->muted)) {   /* Mute tab: the speaker struck through */
            SDL_SetRenderDrawColor(renderer, 245, 245, 245, on ? 255 : 205);
            ui_q_line(x0 + 3, cy + 8, x0 + 17, cy - 8);
        }
        ui_label(r.x + 54 + (on ? 2 : 0), cy, ui_tcm_label(ui_tcm_pos, id[i]), 16, 240, 240, 240, on ? 255 : 215);
    }
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
}

'''
src = src[:a] + new_menu + src[b:]
n_ok += 1
print("ok: tab menu: layout, groups, icons, drawing")

patch("tab menu: mouse",
      "    n = ui_tcm_rows(ui_tcm_pos, id);\n    r = ui_tcm_rect(w, n);\n"
      "    x = ev->type == SDL_MOUSEMOTION ? ev->motion.x : ev->button.x;\n"
      "    y = ev->type == SDL_MOUSEMOTION ? ev->motion.y : ev->button.y;\n"
      "    row = (x >= r.x && x < r.x + r.w && y >= r.y + 8 && y < r.y + 8 + n * UI_TCM_ROW) ? (y - r.y - 8) / UI_TCM_ROW : -1;",
      "    n = ui_tcm_rows(ui_tcm_pos, id);\n    r = ui_tcm_rect(w, id, n);\n"
      "    x = ev->type == SDL_MOUSEMOTION ? ev->motion.x : ev->button.x;\n"
      "    y = ev->type == SDL_MOUSEMOTION ? ev->motion.y : ev->button.y;\n"
      "    row = ui_tcm_row_at(&r, id, n, x, y);")

# ---------------------------------------------------------------- new tabs open right of the tab that is (about to be) shown
patch("new tab: place",
      "    p = ui_tab_cur_pos() + 1;\n    for (i = ui_ntabs; i > p; i--)",
      "    p = ui_tab_pos(ui_tab_want >= 0 && ui_tabs[ui_tab_want].used ? ui_tab_want : (int)(keep - ui_tabs)) + 1;\n"
      "    if (p <= 0)                                 /* v96: right of the tab that is shown, or of the one a fast + click is already going to */\n"
      "        p = ui_ntabs;\n"
      "    for (i = ui_ntabs; i > p; i--)")

patch("new tab: title refresh",
      "    ui_tab_order[p] = s;\n    ui_ntabs++;\n    ui_tab_request(s);",
      "    ui_tab_order[p] = s;\n    ui_ntabs++;\n    ui_title_show();                            /* v96 */\n    ui_tab_request(s);")

patch("tab destroy: title refresh",
      "            ui_tab_order[i] = ui_tab_order[i + 1];\n        ui_ntabs--;\n    }\n}",
      "            ui_tab_order[i] = ui_tab_order[i + 1];\n        ui_ntabs--;\n    }\n    ui_title_show();                            /* v96 */\n}")

# ---------------------------------------------------------------- window title
patch("title: helpers",
      "static void ui_tab_new(void)                    /* a new tab next to this one, on the idle screen with Open media */",
      "/* v96: the title of the window (what the dock and the window switcher show): the name of what plays; with more than one tab\n"
      "   open it is \"ffplay-custom : Multiple Tabs\" */\n"
      "static char ui_title_plain[400] = \"ffplay-custom\";\n\n"
      "static void ui_title_show(void)\n{\n    const char *want = (cfg_tabs && ui_ntabs > 1) ? \"ffplay-custom : Multiple Tabs\" : ui_title_plain;\n\n"
      "    if (cur_tab && cur_tab->window)\n        SDL_SetWindowTitle(cur_tab->window, want);\n}\n\n"
      "static void ui_set_title(const char *t)\n{\n    snprintf(ui_title_plain, sizeof(ui_title_plain), \"%s\", t ? t : \"ffplay-custom\");\n    ui_title_show();\n}\n\n"
      "static void ui_tab_new(void)                    /* a new tab next to this one, on the idle screen with Open media */")

patch("title: window_title calls", "SDL_SetWindowTitle(cur_tab->window, window_title);", "ui_set_title(window_title);", count=2)
patch("title: tab restore call", "SDL_SetWindowTitle(cur_tab->window, title);", "ui_set_title(title);")
patch("title: idle calls", "SDL_SetWindowTitle(cur_tab->window, \"ffplay-custom\");", "ui_set_title(\"ffplay-custom\");", count=2)

# ---------------------------------------------------------------- the picker's scroll bar lets go
patch("picker: scroll bar release",
      "static int ui_pk_event(VideoState *is, SDL_Event *ev)\n{\n    UiPkLay L;\n    int ww, wh, rows;\n\n    if (!ui_pk_open)\n        return 0;",
      "static int ui_pk_event(VideoState *is, SDL_Event *ev)\n{\n    UiPkLay L;\n    int ww, wh, rows;\n\n"
      "    if (ui_pk_sbdrag && (ev->type == SDL_MOUSEBUTTONUP ||     /* v96: the button comes up in this loop, not in the menu's mouse code: the bar was never let go */\n"
      "                         (ev->type == SDL_MOUSEMOTION && !(ev->motion.state & SDL_BUTTON_LMASK)) || !ui_pk_open)) {\n"
      "        ui_pk_sbdrag = 0;\n        SDL_CaptureMouse(SDL_FALSE);\n        if (is)\n            is->force_refresh = 1;\n"
      "        if (ev->type == SDL_MOUSEBUTTONUP)\n            return 1;\n    }\n"
      "    if (!ui_pk_open)\n        return 0;")

# ---------------------------------------------------------------- the small tiles' scroll bar can be taken
patch("tiles: scroll bar",
      "static void ui_tv_list_bar(int W, int ctop, double avail, double total, double pos, double maxs)\n{\n    SDL_Rect b;\n    double frac;\n\n"
      "    if (maxs < 1.0)\n        return;\n    frac = av_clipd(avail / total, 0.08, 1.0);\n    b.w = 3;\n    b.x = W - 9;\n"
      "    b.h = FFMAX((int)(avail * frac), 24);\n    b.y = ctop + (int)((avail - b.h) * av_clipd(pos / maxs, 0.0, 1.0));\n"
      "    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);\n    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 70);\n    ui_pill(&b);\n}",
      r'''/* v96: the bar can be taken and dragged: where it was drawn last, and how it moves the page (browsing and searching each have their own) */
static int ui_tvb_drag = 0, ui_tvb_srch = 0, ui_tvb_W = 0, ui_tvb_bh = 0;
static double ui_tvb_grab = 0.0, ui_tvb_ctop = 0.0, ui_tvb_avail = 0.0, ui_tvb_maxs = 0.0;
static int64_t ui_tvb_at = 0;

static void ui_tv_list_bar(int W, int ctop, double avail, double total, double pos, double maxs)
{
    SDL_Rect b;
    double frac;
    int hot;

    if (ui_tvb_drag && !(SDL_GetMouseState(NULL, NULL) & SDL_BUTTON_LMASK)) {
        ui_tvb_drag = 0;                        /* the button was let go somewhere the view did not see it */
        SDL_CaptureMouse(SDL_FALSE);
    }
    if (maxs < 1.0)
        return;
    frac = av_clipd(avail / total, 0.08, 1.0);
    b.h = FFMAX((int)(avail * frac), 24);
    ui_tvb_W = W;
    ui_tvb_ctop = ctop;
    ui_tvb_avail = avail;
    ui_tvb_maxs = maxs;
    ui_tvb_bh = b.h;
    ui_tvb_srch = ui_tv_q[0];
    ui_tvb_at = av_gettime_relative();
    hot = ui_tvb_drag || (ui_hov_x >= W - UI_SB_HIT && ui_hov_x < W && ui_hov_y >= ctop && ui_hov_y < ctop + avail);
    b.w = hot ? 5 : 3;
    b.x = W - 6 - b.w;
    b.y = ctop + (int)((avail - b.h) * av_clipd(pos / maxs, 0.0, 1.0));
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 150 : 70);
    ui_pill(&b);
}

static int ui_tvb_hit(int x, int y)             /* v96: is the mouse in the zone of the bar (only while it is drawn) */
{
    return av_gettime_relative() - ui_tvb_at < 300000 && x >= ui_tvb_W - UI_SB_HIT && x < ui_tvb_W &&
           y >= ui_tvb_ctop && y < ui_tvb_ctop + ui_tvb_avail;
}

static void ui_tvb_to(int y)                    /* v96: the thumb follows the mouse and the page goes with it at once */
{
    double room = FFMAX(ui_tvb_avail - ui_tvb_bh, 1.0), t = av_clipd((y - ui_tvb_grab - ui_tvb_ctop) / room, 0.0, 1.0) * ui_tvb_maxs;

    if (ui_tvb_srch)
        ui_tv_vt = ui_tv_vs = t;
    else
        ui_tv_lbt = ui_tv_lbs = t;
    ui_tv_moving = 1;
}''')

patch("tiles: scroll bar click",
      "static int ui_tv_click(VideoState *is, int x, int y)\n{\n    int sec, item;\n\n",
      "static int ui_tv_click(VideoState *is, int x, int y)\n{\n    int sec, item;\n\n"
      "    if (ui_tvb_hit(x, y) && !ui_tvc_open && !ui_tvp_open) {     /* v96: the scroll bar: the thumb is taken where it is, the track jumps */\n"
      "        double pos = ui_tvb_srch ? ui_tv_vs : ui_tv_lbs;\n"
      "        double ty = ui_tvb_ctop + (ui_tvb_avail - ui_tvb_bh) * av_clipd(pos / FFMAX(ui_tvb_maxs, 1.0), 0.0, 1.0);\n\n"
      "        ui_tvb_grab = (y >= ty && y < ty + ui_tvb_bh) ? y - ty : ui_tvb_bh / 2.0;\n"
      "        ui_tvb_drag = 1;\n        SDL_CaptureMouse(SDL_TRUE);\n        ui_tvb_to(y);\n        is->force_refresh = 1;\n        return 1;\n    }\n")

patch("tiles: scroll bar motion",
      "    ui_hov_x = x;\n    ui_hov_y = y;\n    if (ui_tv_press < 0)\n        return 0;",
      "    ui_hov_x = x;\n    ui_hov_y = y;\n"
      "    if (ui_tvb_drag) {                          /* v96 */\n"
      "        if (SDL_GetMouseState(NULL, NULL) & SDL_BUTTON_LMASK) {\n            ui_tvb_to(y);\n            is->force_refresh = 1;\n            return 1;\n        }\n"
      "        ui_tvb_drag = 0;\n        SDL_CaptureMouse(SDL_FALSE);\n    }\n"
      "    if (ui_tv_press < 0)\n        return 0;")

patch("tiles: scroll bar release",
      "    int item = ui_tv_press, sec = ui_tv_pressec, s2, i2;\n\n    if (item < 0)\n        return 0;",
      "    int item = ui_tv_press, sec = ui_tv_pressec, s2, i2;\n\n"
      "    if (ui_tvb_drag) {                          /* v96: the scroll bar is let go */\n"
      "        ui_tvb_drag = 0;\n        SDL_CaptureMouse(SDL_FALSE);\n        is->force_refresh = 1;\n        return 1;\n    }\n"
      "    if (item < 0)\n        return 0;")

# ---------------------------------------------------------------- small tiles <-> Stripfilm: one thing after the other
patch("transition: tiles of all go first",
      "        ui_tile_p = 1.0 - ui_lay;               /* the tiles of all */",
      "        ui_tile_p = av_clipd(1.0 - ui_lay / 0.5, 0.0, 1.0);     /* the tiles of all (v96: gone by the middle of the move, before the strip is in) */")

patch("transition: grid tiles, lift after the fade",
      "        if (vm)\n            al = (int)(al * ui_tile_p);         /* v59: the tiles come in with the second step (Stripfilm -> tiles of all) */\n",
      "")
patch("transition: grid tiles, lift after the fade (2)",
      "        al += (int)((255 - al) * lf);           /* v39: the tile under the mouse brightens like the one that plays */\n",
      "        al += (int)((255 - al) * lf);           /* v39: the tile under the mouse brightens like the one that plays */\n"
      "        if (vm)                                 /* v96: the fade comes after the brightening: a tile under the mouse no longer stays behind as a ghost */\n"
      "            al = (int)(al * ui_tile_p);         /* v59: the tiles come in with the second step (Stripfilm -> tiles of all) */\n")
patch("transition: list tiles, lift after the fade",
      "        al = (int)(al * en);\n        if (vm)\n            al = (int)(al * ui_tile_p);\n        ti = (int)(((sec + 1) * 1031 + c) % 4093);",
      "        al = (int)(al * en);\n        ti = (int)(((sec + 1) * 1031 + c) % 4093);")
patch("transition: list tiles, lift after the fade (2)",
      "        al += (int)((255 - al) * lf);                           /* the tile under the mouse brightens like the one that plays */\n",
      "        al += (int)((255 - al) * lf);                           /* the tile under the mouse brightens like the one that plays */\n"
      "        if (vm)\n            al = (int)(al * ui_tile_p);                         /* v96: after the brightening (see the grid) */\n")

patch("transition: strip comes in later",
      "    double fa = ui_sf_p * ep, aw, ah, asp, bwid, bhgt, pitch, sy, cy, half, cmin, cmax, bm = av_clipd(1.0 - ui_sf_p, 0.0, 1.0);\n    SDL_Rect bt, r, band, sfr[96];",
      "    double fa = ui_sf_stage(ui_sf_p) * ep, aw, ah, asp, bwid, bhgt, pitch, sy, cy, half, cmin, cmax, bm = av_clipd(1.0 - ui_sf_p, 0.0, 1.0);\n    SDL_Rect bt, r, band, sfr[96];")
patch("transition: strip tile alpha",
      "            al = (int)((205 + 50 * selw) * ui_sf_p);\n            al += (int)((255 * ui_sf_p - al) * lf);",
      "            al = (int)((205 + 50 * selw) * ui_sf_stage(ui_sf_p));       /* v96 */\n            al += (int)((255 * ui_sf_stage(ui_sf_p) - al) * lf);")
patch("transition: strip marker alpha",
      "SDL_SetRenderDrawColor(renderer, mr, mg, mb, (int)(235 * ui_sf_p * sl));",
      "SDL_SetRenderDrawColor(renderer, mr, mg, mb, (int)(235 * ui_sf_stage(ui_sf_p) * sl));")
patch("transition: strip highlight alpha",
      "ui_thumb_frame_hl(&rh, (int)(255 * ui_sf_p * av_clipd(1.0 - 2.0 * bm, 0.0, 1.0)));",
      "ui_thumb_frame_hl(&rh, (int)(255 * ui_sf_stage(ui_sf_p) * av_clipd(1.0 - 2.0 * bm, 0.0, 1.0)));")

patch("transition: no hover preview while the layout moves",
      "    ui_tv_hover_preview(hs, hi, now);\n    ui_tvh_n = 0;",
      "    ui_tv_hover_preview((vm && ui_sf_p > 0.004 && ui_sf_p < 0.996) ? -2 : hs, hi, now);     /* v96: no live preview starts under the mouse while the view changes */\n    ui_tvh_n = 0;")

open(PATH, "w", encoding="utf-8").write(src)
print("Done: %d edits" % n_ok)
