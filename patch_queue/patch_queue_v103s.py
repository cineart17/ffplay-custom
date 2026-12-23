#!/usr/bin/env python3
# v103s: one card for the right-click menu and its panels; Recent; search in Preferences jumps to the row. Needs v103r.
# Run from ~/build/ffmpeg-6.1.1
import sys

P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
edits = 0

if "UI_CARD_HEAD" in s:
    sys.exit("Already applied: v103s")
if "ui_pref_sub" not in s:
    sys.exit("FAILED (nothing written): v103r is not applied")


def patch(name, old, new, count=1):
    global s, edits
    n = s.count(old)
    if n != count:
        sys.exit("FAILED (nothing written): %s: expected %d match(es), found %d" % (name, count, n))
    s = s.replace(old, new)
    edits += 1


def swap(name, start, end, new):
    """Replace from the line 'start' up to (not including) the line 'end'."""
    global s, edits
    if s.count(start) != 1:
        sys.exit("FAILED (nothing written): %s: start found %d times" % (name, s.count(start)))
    a = s.index(start)
    b = s.find(end, a + len(start))
    if b < 0:
        sys.exit("FAILED (nothing written): %s: end not found" % name)
    s = s[:a] + new + s[b:]
    edits += 1


# ---------------------------------------------------------------- the menu: ids and state
patch("menu ids", """#define UI_MENU_ITEMS 5         /* rows in the menu (v91: Playback is the fifth id; it is shown after Media Info) */
""", """#define UI_CARD_W 340           /* v103s: the menu card */
#define UI_CARD_HEAD 50         /* v103s: the header of a panel in the card: back arrow and title */
#define UI_CARD_PAD 12
""")
patch("menu ids 2", """#define UI_SIDE_ROW  UI_ROW_PLAY   /* v101b: Subtitles is a card of Playback, like the equaliser */
""", "")
patch("menu labels", """static const char *ui_menu_label[UI_MENU_ITEMS] = { "Open Media", "Queue", "Media Info", "Quit", "Playback" };
""", """#define UI_ROW_RECENT 5         /* v103s: the rest of what the card holds */
#define UI_ROW_PIP    6
#define UI_ROW_SUBS   7         /* Subtitles for a video, Lyrics for a song */
#define UI_ROW_SPEED  8
#define UI_ROW_SLEEP  9
#define UI_ROW_PLADD  10
#define UI_ROW_PREFS  11
#define UI_ROW_PREV   12
#define UI_ROW_PAUSE  13
#define UI_ROW_NEXT   14
#define UI_ROW_BACK   15
#define UI_ROW_N      16

static double ui_card_dir = 0.0;        /* v103s: the side the next view slides in from */
static int64_t ui_card_t0 = 0;
static int ui_card_from = 0;            /* the panel the Subtitles or Lyrics card was opened from (0 = the menu) */
static int ui_menu_scroll = 0, ui_menu_max = 0;

static void ui_card_go(int dir)
{
    ui_card_dir = dir;
    ui_card_t0 = av_gettime_relative();
}
""")

# ---------------------------------------------------------------- the menu: layout
swap("menu layout", "/* v87: the rows that are shown. Media Info only while something plays",
     "/* Draw the menu (and the logo on the idle screen). Does nothing if neither is showing. */", """/* v103s: the menu is one card: a header, a row of tiles, a group of rows that fit what plays, and the transport. The panels
   (Queue, Media Info, Playback...) take its place in the same card, with a back arrow. The idle screen has plain rows. */
enum { UI_MK_ROW, UI_MK_TILE, UI_MK_INFO, UI_MK_TR };

typedef struct { int id, kind; SDL_Rect r; } UiMi;

typedef struct {
    SDL_Rect card, head, group, sep;
    int n, playing, compact;
    UiMi it[UI_ROW_N];
} UiMenuLay;

static const char *ui_menu_text(int id)
{
    VideoState *is = cur_tab->is;

    switch (id) {
    case UI_ROW_OPEN:   return ui_idle ? "Open Media" : "Open";
    case UI_ROW_RECENT: return "Recent";
    case UI_ROW_QUEUE:  return "Queue";
    case UI_ROW_INFO:   return "Media Info";
    case UI_ROW_PIP:    return "PiP";
    case UI_ROW_PLAY:   return "Playback";
    case UI_ROW_SUBS:   return is && is->video_st && !(is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC) ? "Subtitles" : "Lyrics";
    case UI_ROW_SPEED:  return "Speed";
    case UI_ROW_SLEEP:  return "Sleep timer";
    case UI_ROW_PLADD:  return "Add to playlist";
    case UI_ROW_PREFS:  return "Preferences";
    case UI_ROW_QUIT:   return cfg_tabs && ui_ntabs > 1 ? "Close tab" : "Quit";
    default:            return "";
    }
}

/* The key that does the same as a row ("" = none) */
static const char *ui_menu_key(int id)
{
    if (id == UI_ROW_OPEN)
        return "Ctrl+O";
    if (id == UI_ROW_PREFS)
        return "Ctrl+,";
    if (id == UI_ROW_QUIT)
        return cfg_tabs && ui_ntabs > 1 ? "Ctrl+W" : "Q";
    return "";
}

/* Where a panel of w x h is: where the menu was opened, or beside the logo on the idle screen */
static SDL_Rect ui_card_place(int ww, int wh, int w, int h)
{
    SDL_Rect p;
    double e = (av_gettime_relative() - ui_card_t0) / 180000.0;

    p.w = w;
    p.h = h;
    if (ui_idle) {
        int ls, gap;

        ui_logo_metrics(ww, wh, &ls, &gap);
        p.x = ls + gap + w <= ww - 16 ? (ww - (ls + gap + w)) / 2 + ls + gap : (ww - w) / 2;
        p.y = (wh - h) / 2;
    } else {
        p.x = av_clip(ui_menu_x, 8, FFMAX(ww - w - 8, 8));
        p.y = ui_menu_y;
    }
    p.x = FFMAX(p.x, 8);
    p.y = av_clip(p.y, 8, FFMAX(wh - h - 8, 8));
    if (e >= 0.0 && e < 1.0)
        p.x += (int)(ui_card_dir * 28.0 * (1.0 - e) * (1.0 - e));
    return p;
}

static void ui_menu_add(UiMenuLay *l, int id, int kind, int x, int y, int w, int h)
{
    UiMi *m = &l->it[l->n++];

    m->id = id;
    m->kind = kind;
    m->r.x = x;
    m->r.y = y;
    m->r.w = w;
    m->r.h = h;
}

static void ui_menu_layout(int ww, int wh, UiMenuLay *l)
{
    VideoState *is = cur_tab->is;
    int i, x, y, w, hh, th, rh, tr, total;

    memset(l, 0, sizeof(*l));
    if (!is && ((ui_info_mode == 0) || ui_info_mode == 2) && ui_info_open)
        ui_info_open = 0;                       /* nothing plays: nothing to describe */
    l->playing = !ui_idle && is;
    if (ui_idle) {
        static const int ids[6] = { UI_ROW_OPEN, UI_ROW_RECENT, UI_ROW_QUEUE, UI_ROW_PLAY, UI_ROW_PREFS, UI_ROW_QUIT };
        int ls, gap, longest = 0;

        rh = av_clip((wh - 16) / 6, 28, 44);
        for (i = 0; i < 6; i++)
            longest = FFMAX(longest, ui_text_width(ui_menu_text(ids[i]), 22));
        w = longest + 56 + UI_MENU_ICW + 80;
        ui_logo_metrics(ww, wh, &ls, &gap);
        x = (ww - (ls + gap + w)) / 2 + ls + gap;
        ui_logo_prepare();
        y = wh / 2 - ls / 2 + (int)(ui_logo_top * ls + 0.5) - (rh - 16) / 2;
        y = av_clip(y, 8, FFMAX(wh - 6 * rh - 8, 8));      /* v81: Quit is never cut off in a short window */
        for (i = 0; i < 6; i++)
            ui_menu_add(l, ids[i], UI_MK_ROW, x, y + i * rh, w, rh);
        l->card.x = x;
        l->card.y = y;
        l->card.w = w;
        l->card.h = 6 * rh;
        ui_menu_max = ui_menu_scroll = 0;
        return;
    }
    l->compact = wh < 500;                      /* small windows: the tiles are icons only, everything is shorter */
    hh = l->playing ? (l->compact ? 44 : 56) : 0;
    th = l->compact ? 40 : 68;
    rh = l->compact ? 32 : 40;
    tr = l->compact ? 44 : 56;
    total = UI_CARD_PAD + (hh ? hh + 8 : 0) + th + 8 + (l->playing ? 4 * rh + 8 + 4 : 0) + 2 * rh + (l->playing ? 9 + tr : 0) +
            UI_CARD_PAD / 2;
    w = FFMIN(UI_CARD_W, ww - 16);
    l->card = ui_card_place(ww, wh, w, FFMIN(total, FFMAX(wh - 16, 80)));
    ui_menu_max = total - l->card.h;
    ui_menu_scroll = av_clip(ui_menu_scroll, 0, ui_menu_max);
    x = l->card.x + UI_CARD_PAD;
    w = l->card.w - 2 * UI_CARD_PAD;
    y = l->card.y + UI_CARD_PAD - ui_menu_scroll;
    if (l->playing) {
        l->head.x = x;
        l->head.y = y;
        l->head.w = w;
        l->head.h = hh;
        ui_menu_add(l, UI_ROW_INFO, UI_MK_INFO, x + w - 34, y + (hh - 34) / 2, 34, 34);
        y += hh + 8;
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
        y += l->group.h + 4;
    }
    ui_menu_add(l, UI_ROW_PREFS, UI_MK_ROW, x, y, w, rh);
    y += rh;
    ui_menu_add(l, UI_ROW_QUIT, UI_MK_ROW, x, y, w, rh);
    y += rh;
    if (l->playing) {
        l->sep.x = x;
        l->sep.y = y + 4;
        l->sep.w = w;
        l->sep.h = 1;
        y += 9;
        ui_menu_add(l, UI_ROW_PREV, UI_MK_TR, x + w / 2 - 100, y, 56, tr);
        ui_menu_add(l, UI_ROW_PAUSE, UI_MK_TR, x + w / 2 - tr / 2, y, tr, tr);
        ui_menu_add(l, UI_ROW_NEXT, UI_MK_TR, x + w / 2 + 44, y, 56, tr);
    }
}

/* The row under the mouse (-1 = none) */
static int ui_menu_at(const UiMenuLay *l, int x, int y)
{
    int i;

    if (!ui_idle && !ui_pf_in(&l->card, x, y))
        return -1;
    for (i = 0; i < l->n; i++)
        if (ui_pf_in(&l->it[i].r, x, y))
            return l->it[i].id;
    return -1;
}

""")

patch("menu_draw decl", """static void toggle_pause(VideoState *is);

/* ----- the queue panel: opens beside the "Queue" row ----- */""", """static void toggle_pause(VideoState *is);
static void ui_card_head(const SDL_Rect *p, const char *title);

/* ----- the queue panel: in the menu's card, under its header ----- */""")

patch("queue head", "#define UI_Q_HEAD (UI_Q_HEAD1 + UI_Q_OPTH)      /* everything above the list */",
      "#define UI_Q_HEAD (UI_CARD_HEAD + UI_Q_HEAD1 + UI_Q_OPTH)      /* everything above the list */")

swap("queue rect", "/* Where the panel is: beside the menu, level with the \"Queue\" row */", "/* The choices of the sleep timer. Chosen", """/* v103s: the panel takes the menu's place */
static SDL_Rect ui_q_rect(int ww, int wh)
{
    return ui_card_place(ww, wh, FFMIN(FFMIN(UI_Q_W, FFMAX(ww / 3, 380)), ww - 16),
                         2 * UI_Q_PAD + UI_Q_HEAD + ui_q_visible(wh) * UI_Q_ROW + UI_Q_FOOT);
}

""")

patch("queue hit", """    if (y < top) {                              /* the top row */
        if (y < p->y + UI_Q_PAD)
            return UI_Q_NONE;
        if (y >= p->y + UI_Q_PAD + UI_Q_HEAD1)  /* v102b: the strip under it */""", """    if (y < top) {                              /* the top row */
        if (y < p->y + UI_Q_PAD + UI_CARD_HEAD)
            return UI_Q_NONE;
        if (y >= p->y + UI_Q_PAD + UI_CARD_HEAD + UI_Q_HEAD1)  /* v102b: the strip under it */""")

swap("queue keep", "/* Should a panel stay open with the mouse here? The panel, plus the gap to its menu row. */", "static void ui_tv_clean(char *s);", "")

patch("queue draw head", """    ui_glass(&p, 22);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);

    ui_fade = ui_cascade(0);""", """    ui_glass(&p, 28);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_card_head(&p, "Queue");

    ui_fade = ui_cascade(0);""")
patch("queue draw row1", """    cy = p.y + UI_Q_PAD + UI_Q_HEAD1 / 2;
    nud = ui_nudge(&nud_a""", """    cy = p.y + UI_Q_PAD + UI_CARD_HEAD + UI_Q_HEAD1 / 2;
    nud = ui_nudge(&nud_a""")
patch("queue draw strip line", "    sep.y = p.y + UI_Q_PAD + UI_Q_HEAD1 - 1;\n", "    sep.y = p.y + UI_Q_PAD + UI_CARD_HEAD + UI_Q_HEAD1 - 1;\n")
patch("queue draw strip", "    cy = p.y + UI_Q_PAD + UI_Q_HEAD1 + UI_Q_OPTH / 2;\n", "    cy = p.y + UI_Q_PAD + UI_CARD_HEAD + UI_Q_HEAD1 + UI_Q_OPTH / 2;\n")

# ---------------------------------------------------------------- Media Info and Playback in the card
swap("info rect", "static SDL_Rect ui_info_rect(int ww, int wh, int lines)\n{", "/* ----- v90, v91, v92: the Playback panel.", """static SDL_Rect ui_info_rect(int ww, int wh, int lines)
{
    int rows = av_clip(lines, 1, FFMAX((wh - 16 - 2 * UI_I_PAD - UI_CARD_HEAD) / UI_I_ROW, 1));
    int w = ui_info_mode ? FFMIN(450, ww - 16) : FFMIN(FFMIN(480, FFMAX(ww / 3, 380)), ww - 16);
    int h = ui_info_mode ? FFMIN(UI_CARD_HEAD + ui_pb_h(), FFMAX(wh - 16, 80)) : UI_CARD_HEAD + 2 * UI_I_PAD + rows * UI_I_ROW;

    return ui_card_place(ww, wh, w, h);
}

""")

patch("pb enum", "UI_PB_STSHADOW, UI_PB_STBG, UI_PB_STBGA, UI_PB_STPOS, UI_PB_STAUTO, UI_PB_STRESET, UI_PB_LYSIZE };",
      "UI_PB_STSHADOW, UI_PB_STBG, UI_PB_STBGA, UI_PB_STPOS, UI_PB_STAUTO, UI_PB_STRESET, UI_PB_LYSIZE,\n       UI_PB_RECENT, UI_PB_RECCLR };")

patch("pb rows recent", """    if (ui_info_mode == 3) {                    /* v101: the equaliser: the switch, the presets, the ten bands */""", """    if (ui_info_mode == 4) {                    /* v103s: the files played last */
        for (i = 0; i < ui_recent_count() && n < UI_PB_MAXR - 1; i++)
            ui_pb_add(r, &n, UI_PB_RECENT, i, UI_PB_ROW);
        ui_pb_add(r, &n, UI_PB_RECCLR, 0, UI_PB_ROW);
        return n;
    }
    if (ui_info_mode == 3) {                    /* v101: the equaliser: the switch, the presets, the ten bands */""")
patch("eq height", "av_clip(wh - 16 - 2 * UI_I_PAD - 2 * UI_PB_ROW - nrow * ph, 110, 230));\n        }\n        ui_pb_add(r, &n, UI_PB_EQBACK, 0, UI_PB_ROW);\n",
      "av_clip(wh - 16 - 2 * UI_I_PAD - UI_CARD_HEAD - UI_PB_ROW - nrow * ph, 110, 230));\n        }\n")
patch("subs back row", """        ui_pb_add(r, &n, UI_PB_EQBACK, 0, UI_PB_ROW);
        return n;
    }
    ui_pb_add(r, &n, UI_PB_SPEED, 2, UI_PB_ROW);""", """        return n;
    }
    ui_pb_add(r, &n, UI_PB_SPEED, 2, UI_PB_ROW);""")
patch("pb rect", "    q.y = p->y + UI_I_PAD - ui_pb_scroll;\n", "    q.y = p->y + UI_CARD_HEAD + UI_I_PAD - ui_pb_scroll;\n")

swap("eq back fn", "static void ui_eq_back(const SDL_Rect *r, int hot)\n{", "static void ui_pb_draw(int ww, int wh)\n{", "")

patch("pb draw head", """    last = now;
    ui_glass(&p, 22);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_GetMouseState(&mx, &my);""", """    last = now;
    ui_glass(&p, 28);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_card_head(&p, ui_info_mode == 4 ? "Recent" : ui_info_mode == 3 ? "Equalizer" : ui_info_mode == 2 ?
                 (cur_tab->is && !ui_st_real_video(cur_tab->is) ? "Lyrics" : "Subtitles") : "Playback");
    SDL_GetMouseState(&mx, &my);
    if (my < p.y + UI_CARD_HEAD)
        mx = -1;                                /* the header: no row under it is lit */""")
patch("pb clip", """        SDL_Rect clip = { p.x, p.y + 4, p.w, p.h - 8 };

        if (mode != ui_info_mode)
            ui_pb_scroll = 0;
        mode = ui_info_mode;
        ui_pb_scroll = av_clip(ui_pb_scroll, 0, FFMAX(ui_pb_h() - p.h, 0));""", """        SDL_Rect clip = { p.x, p.y + UI_CARD_HEAD, p.w, p.h - UI_CARD_HEAD - 4 };

        if (mode != ui_info_mode)
            ui_pb_scroll = 0;
        mode = ui_info_mode;
        ui_pb_scroll = av_clip(ui_pb_scroll, 0, FFMAX(ui_pb_h() + UI_CARD_HEAD - p.h, 0));""")
patch("pb draw rows", """        case UI_PB_EQBACK:
            ui_eq_back(&r, hot);
            break;
        case UI_PB_STLOAD:""", """        case UI_PB_RECENT:
        case UI_PB_RECCLR:
            ui_recent_row(&r, rows[i].type == UI_PB_RECENT ? rows[i].idx : -1, hot);
            break;
        case UI_PB_STLOAD:""")
patch("pb click sub", """            if (rows[i].type == UI_PB_SUB)
                ui_info_mode = 2;               /* v101b: the card with the whole list */""", """            if (rows[i].type == UI_PB_SUB) {
                ui_card_from = 1;
                ui_info_mode = 2;               /* v101b: the card with the whole list */
                ui_card_go(1);
            }""")
patch("pb click eq", """        case UI_PB_EQROW:                       /* v101: the row opens the card */
            ui_info_mode = 3;
            break;""", """        case UI_PB_EQROW:                       /* v101: the row opens the card */
            ui_info_mode = 3;
            ui_card_go(1);
            break;""")
patch("pb click back", """        case UI_PB_EQBACK:
            ui_info_mode = 1;
            break;""", """        case UI_PB_RECENT:
            if (ui_recent_get(rows[i].idx)) {
                ui_inbox_send('o', ui_recent_get(rows[i].idx));
                ui_menu_open = 0;
                ui_info_open = 0;
            }
            break;
        case UI_PB_RECCLR:
            ui_recent_clear();
            break;""")
patch("pb wheel", """    if (ui_pb_h() > p.h) {""", """    if (ui_pb_h() + UI_CARD_HEAD > p.h) {""")
patch("pb wheel 2", "            ui_pb_scroll = av_clip(ui_pb_scroll - ev->wheel.y * 40, 0, ui_pb_h() - p.h);",
      "            ui_pb_scroll = av_clip(ui_pb_scroll - ev->wheel.y * 40, 0, ui_pb_h() + UI_CARD_HEAD - p.h);")

patch("info draw", """    n = ui_info_collect(ui_menu_stream);
    p = ui_info_rect(ww, wh, n);
    rows = (p.h - 2 * UI_I_PAD) / UI_I_ROW;
    ui_glass(&p, 22);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    if (n == 0) {""", """    n = ui_info_collect(ui_menu_stream);
    p = ui_info_rect(ww, wh, n);
    rows = (p.h - 2 * UI_I_PAD - UI_CARD_HEAD) / UI_I_ROW;
    ui_glass(&p, 28);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_card_head(&p, "Media Info");
    p.y += UI_CARD_HEAD;
    if (n == 0) {""")

# ---------------------------------------------------------------- drawing the card
swap("menu draw", "static void ui_q_show(void)\n{", "/* v102b: what a row of the Queue options does.", r'''static void ui_q_show(void)
{
    if (!ui_q_open) {
        ui_q_opts = 0;              /* v102b: it opens on the queue */
        ui_q_reveal = 1;            /* scroll to the playing item the first time it is drawn */
        ui_q_anim_t0 = av_gettime_relative();       /* and the rows fade in */
    }
    ui_q_open = 1;
}

/* v103s: the header of every panel: a back arrow and the title */
static void ui_card_head(const SDL_Rect *p, const char *title)
{
    static double v;
    static int64_t last = 0;
    SDL_Rect b = { p->x + 12, p->y + (UI_CARD_HEAD - 32) / 2 + 2, 32, 32 };
    int mx, my, hot;

    SDL_GetMouseState(&mx, &my);
    hot = ui_pf_in(&b, mx, my);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 24);
    ui_pill(&b);
    if (hot)
        ui_tip(&b, "Back");
    ui_icon(UI_IC_CHEV_L, b.x + 8 - ui_nudge(&v, hot, ui_nud_dt(&last)) / 2, b.y + 16, 16, 245, 245, 245, hot ? 255 : 210);
    ui_label(p->x + 56, b.y + 16, title, 22, 245, 245, 245, 255);
}

/* One step back in the card */
static void ui_card_back(void)
{
    if (ui_q_open) {
        if (ui_q_opts) {
            ui_q_opts = 0;
            ui_q_reveal = 1;
        } else {
            ui_q_open = 0;
        }
    } else if (ui_info_mode == 3) {
        ui_info_mode = 1;
    } else if (ui_info_mode == 2 && ui_card_from) {
        ui_info_mode = 1;
    } else {
        ui_info_open = 0;
    }
    ui_ctx_open = 0;
    ui_menu_hover = -1;
    ui_card_go(-1);
}

/* The value a row shows at its right edge */
static void ui_menu_value(int id, char *out, size_t size)
{
    VideoState *is = cur_tab->is;

    out[0] = 0;
    if (!is)
        return;
    if (id == UI_ROW_SUBS) {
        if (ui_st_real_video(is)) {
            ui_st_ready(is);
            ui_pb_track_text(is, AVMEDIA_TYPE_SUBTITLE, out, size);
        } else {
            av_strlcpy(out, !ui_ly_n ? "None" : cfg_show_lyrics ? "On" : "Off", size);
        }
    } else if (id == UI_ROW_SPEED) {
        snprintf(out, size, "%gx", ui_tab_speed());
    } else if (id == UI_ROW_SLEEP) {
        ui_sleep_text(out, size);
    }
}

static void ui_menu_head(VideoState *is, const UiMenuLay *l)
{
    SDL_Rect t = { l->head.x, l->head.y + 4, l->head.h - 8, l->head.h - 8 };
    char name[300], a[24], b[24], sub[128];
    int x, room, cy = l->head.y + l->head.h / 2;
    double dur = is->ic && is->ic->duration != AV_NOPTS_VALUE ? is->ic->duration / (double)AV_TIME_BASE : 0.0;
    double pos = get_master_clock(is);

    if (isnan(pos))
        pos = 0.0;
    else if (is->ic && is->ic->start_time != AV_NOPTS_VALUE)
        pos -= is->ic->start_time / (double)AV_TIME_BASE;
    if (is->vid_texture) {                              /* the picture itself (or the cover) as the thumbnail */
        SDL_Rect src = { 0, 0, 0, 0 };

        SDL_QueryTexture(is->vid_texture, NULL, NULL, &src.w, &src.h);
        if (src.w > src.h) {
            src.x = (src.w - src.h) / 2;
            src.w = src.h;
        } else {
            src.y = (src.h - src.w) / 2;
            src.h = src.w;
        }
        SDL_RenderCopy(renderer, is->vid_texture, &src, &t);
    } else {
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 26);
        ui_rr_fill(&t, 10);
        ui_icon(UI_IC_MUSIC, t.x + (t.w - 20) / 2, t.y + t.h / 2, 20, 240, 240, 240, 220);
    }
    if (q_pos >= 0 && q_pos < q_count)
        ui_q_name(q_pos, name, sizeof(name) - 1);
    else
        av_strlcpy(name, is->filename ? av_basename(is->filename) : "", sizeof(name));
    x = t.x + t.w + 12;
    room = l->head.x + l->head.w - 34 - 10 - x;
    ui_fit_text(name, 18, room);
    ui_label(x, cy - 10, name, 18, 245, 245, 245, 255);
    ui_fmt_clock(a, sizeof(a), FFMAX(pos, 0.0), dur >= 3600);
    ui_fmt_clock(b, sizeof(b), dur, dur >= 3600);
    if (ui_st_real_video(is) && is->video_st->codecpar->height > 0)
        snprintf(sub, sizeof(sub), "%s of %s \xc2\xb7 %dp", a, b, is->video_st->codecpar->height);
    else
        snprintf(sub, sizeof(sub), "%s of %s", a, b);
    ui_fit_text(sub, 15, room);
    ui_label(x, cy + 11, sub, 15, 200, 200, 200, 220);
}

static void ui_menu_card(int ww, int wh)
{
    static int64_t nud_t = 0;
    static double nud_v[UI_ROW_N];
    VideoState *is = cur_tab->is;
    UiMenuLay l;
    SDL_Rect clip;
    int i, ar = av_clip(cfg_bar_r + 40, 0, 255), ag = av_clip(cfg_bar_g + 40, 0, 255), ab = av_clip(cfg_bar_b + 40, 0, 255);
    double dt = ui_nud_dt(&nud_t);

    ui_menu_layout(ww, wh, &l);
    if (!ui_idle) {
        ui_glass(&l.card, 28);
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        clip.x = l.card.x;
        clip.y = l.card.y + 6;
        clip.w = l.card.w;
        clip.h = l.card.h - 12;
        SDL_RenderSetClipRect(renderer, &clip);
    }
    if (l.playing) {
        ui_menu_head(is, &l);
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 16);       /* the resting card of the group */
        ui_rr_fill(&l.group, 16);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 40);
        SDL_RenderFillRect(renderer, &l.sep);
    }
    for (i = 0; i < l.n; i++) {
        const UiMi *m = &l.it[i];
        SDL_Rect r = m->r;
        int id = m->id, hot = id == ui_menu_hover, cy = r.y + r.h / 2, cx = r.x + r.w / 2;
        int nud = ui_nudge(&nud_v[id], hot, dt), a = hot ? 255 : 210;

        if (m->kind == UI_MK_TILE) {
            static const int ic[UI_ROW_N] = { UI_IC_OPEN, UI_IC_QUEUE, 0, 0, UI_IC_PLAY, UI_IC_CLOCK, UI_IC_PIP };
            int lit = id == UI_ROW_PIP && (cfg_tabs ? cur_tab->pip_win != NULL : ui_pip);
            int can = id != UI_ROW_PIP || (cfg_tabs ? ui_tab_pip_show(cur_tab) : is != NULL);
            int ky = l.compact ? cy : cy - 10, up = nud / 2;

            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 16);
            ui_rr_fill(&r, 14);
            if (!can)
                a = 80;
            ui_icon(ic[id], cx - 11, ky - (can ? up : 0), 22, lit ? ar : 245, lit ? ag : 245, lit ? ab : 245, a);
            if (!l.compact)
                ui_label_c(cx, cy + 17 - (can ? up : 0), ui_menu_text(id), 15, 245, 245, 245, a);
            if (hot && can) {
                if (id == UI_ROW_OPEN)
                    ui_tip(&r, "Open Media  Ctrl+O");
                else if (l.compact)
                    ui_tip(&r, ui_menu_text(id));
            }
        } else if (m->kind == UI_MK_INFO) {
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 24);
            ui_pill(&r);
            ui_icon(UI_IC_INFO, cx - 9, cy - nud / 2, 18, 245, 245, 245, a);
            if (hot)
                ui_tip(&r, "Media Info");
        } else if (m->kind == UI_MK_TR) {
            int paused = is && is->paused;

            if (id == UI_ROW_PAUSE) {
                SDL_Rect c = { cx - r.h / 2 + 4, r.y + 4 - nud / 2, r.h - 8, r.h - 8 };

                SDL_SetRenderDrawColor(renderer, 245, 245, 245, hot ? 255 : 232);
                ui_pill(&c);
                {
                    int keep = ui_ink_dark;

                    ui_ink_dark = 0;
                    ui_icon(paused ? UI_IC_T_PLAY : UI_IC_T_PAUSE, cx - 11, c.y + c.h / 2, 22, 24, 26, 32, 255);
                    ui_ink_dark = keep;
                }
            } else {
                ui_icon(id == UI_ROW_PREV ? UI_IC_T_PREV : UI_IC_T_NEXT, cx - 13, cy - nud / 2, 26, 245, 245, 245, a);
            }
            if (hot)
                ui_tip(&r, id == UI_ROW_PREV ? "Previous  P" : id == UI_ROW_NEXT ? "Next  N" : paused ? "Play  Space" : "Pause  Space");
        } else {
            static const int ic[UI_ROW_N] = { UI_IC_OPEN, UI_IC_QUEUE, UI_IC_INFO, UI_IC_POWER, UI_IC_PLAY, UI_IC_CLOCK, UI_IC_PIP,
                                              UI_IC_SUBS, UI_IC_SPEED, UI_IC_MOON, UI_IC_PLNEW, UI_IC_GEAR };
            int chev = id != UI_ROW_OPEN && id != UI_ROW_QUIT && id != UI_ROW_PREFS && id != UI_ROW_PLADD;
            int right = r.x + r.w - 12, icon = id == UI_ROW_SUBS && is && !ui_st_real_video(is) ? UI_IC_LYRICS : ic[id];
            const char *key = ui_menu_key(id);
            char val[160];
            int px = ui_idle ? 22 : 18, lx = r.x + 12 + 30 + nud;

            ui_icon(icon, r.x + 12 + nud, cy, 18, 240, 240, 240, hot ? 255 : 190);
            ui_label(lx, cy, ui_menu_text(id), px, 240, 240, 240, a);
            if (chev) {
                ui_chevron(right - 10, cy, hot ? 255 : 170);
                right -= 22;
            }
            if (key[0]) {
                ui_label(right - ui_text_width(key, 14), cy, key, 14, 200, 200, 200, hot ? 200 : 130);
                right -= ui_text_width(key, 14) + 8;
            }
            ui_menu_value(id, val, sizeof(val));
            if (val[0]) {
                ui_fit_text(val, 16, FFMAX(right - lx - ui_text_width(ui_menu_text(id), px) - 14, 30));
                ui_label(right - ui_text_width(val, 16), cy, val, 16, 200, 200, 200, 225);
            }
            if (l.playing && id >= UI_ROW_SUBS && id <= UI_ROW_SLEEP) {     /* a fine line between the rows of the group */
                SDL_Rect d = { r.x + 42, r.y + r.h - 1, r.w - 54, 1 };

                SDL_SetRenderDrawColor(renderer, 255, 255, 255, 22);
                SDL_RenderFillRect(renderer, &d);
            }
        }
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    }
    SDL_RenderSetClipRect(renderer, NULL);
}

static void ui_menu_draw(void)
{
    static int was_shown = 0;
    int ww, wh, panel, shown = ui_menu_open && !ui_idle;

    if (shown && !was_shown) {
        ui_menu_anim_t0 = av_gettime_relative();
        ui_menu_scroll = 0;
        ui_card_go(0);
    }
    was_shown = shown;
    if (ui_prefs_open || ui_pk_open || (!ui_idle && !ui_menu_open))
        return;
    if (ui_ctx_open && !ui_q_open)
        ui_ctx_open = 0;
    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    if (ui_info_open && !cur_tab->is && (ui_info_mode == 0 || ui_info_mode == 2))
        ui_info_open = 0;
    panel = ui_q_open || ui_info_open;

    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    if (ui_idle) {                              /* the logo, where there is room for it beside what is shown */
        int ls, gap, lx;
        SDL_Rect r;

        ui_logo_metrics(ww, wh, &ls, &gap);
        if (panel) {
            r = ui_q_open ? ui_q_rect(ww, wh) : ui_info_rect(ww, wh, ui_info_mode ? 1 : ui_info_collect(ui_menu_stream));
        } else {
            UiMenuLay l;

            ui_menu_layout(ww, wh, &l);
            r = l.card;
        }
        lx = r.x - gap - ls / 2;
        if (!panel || lx - ls / 2 >= 0)
            ui_logo_draw(lx, wh / 2, ls);
    }
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_ink_dark = ui_idle && !panel ? 0 : ui_solid_ink();   /* white text on the card (v83: dark on a light Solid card) */
    if (ui_q_open)
        ui_q_draw(ww, wh);
    else if (ui_info_open)
        ui_info_draw(ww, wh);
    else
        ui_menu_card(ww, wh);
    if (ui_ctx_open)
        ui_ctx_draw(ww, wh);
    ui_ink_dark = 0;
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
}

/* Open a panel in the card */
static void ui_menu_panel(int mode)
{
    if (mode < 0) {
        ui_q_show();
        ui_info_open = 0;
    } else {
        ui_info_mode = mode;
        ui_info_open = 1;
        ui_q_open = 0;
        ui_pb_scroll = 0;
        ui_card_from = 0;
    }
    ui_menu_hover = -1;
    ui_card_go(1);
}

/* Do what a menu row says */
static void ui_menu_action(VideoState *is, int item)
{
    switch (item) {
    case UI_ROW_QUEUE:  ui_menu_panel(-1); return;
    case UI_ROW_INFO:   ui_menu_panel(0); return;
    case UI_ROW_PLAY:
    case UI_ROW_SPEED:
    case UI_ROW_SLEEP:  ui_menu_panel(1); return;
    case UI_ROW_SUBS:   ui_menu_panel(2); return;
    case UI_ROW_RECENT: ui_menu_panel(4); return;
    case UI_ROW_PAUSE:
        if (is)
            toggle_pause(is);
        return;
    case UI_ROW_PREV:
    case UI_ROW_NEXT:
        q_step = item == UI_ROW_PREV ? -1 : 1;
        ui_end_current(is);
        return;
    case UI_ROW_PLADD:
        if (q_pos >= 0 && q_pos < q_count)
            ui_apl_for_path(q_items[q_pos], ui_menu_x, ui_menu_y);
        ui_menu_open = 0;
        return;
    case UI_ROW_PIP:
        if (cfg_tabs ? !ui_tab_pip_show(cur_tab) : !is)
            return;
        ui_menu_open = 0;
        if (cfg_tabs)
            ui_pip_toggle_tab(cur_tab);
        else
            ui_pip_toggle(is);
        return;
    case UI_ROW_PREFS:
        ui_prefs_toggle();
        return;
    default:
        break;
    }
    ui_menu_open = 0;
    ui_menu_hover = -1;
    ui_q_open = 0;
    ui_info_open = 0;
    if (item == UI_ROW_OPEN) {          /* v52: Open Media: one picker for files and folders */
        ui_pick_start(0);
    } else if (cfg_tabs && ui_ntabs > 1) {
        ui_tab_close_cur();             /* v87: several tabs: this one closes */
    } else {
        do_exit(is);                    /* Quit */
    }
}

''')

patch("menu_mouse vars", """    SDL_Rect r, p, ip, op;
    int ww, wh, x, y, row, kind, item, hit;""", """    SDL_Rect p, ip, op;
    UiMenuLay l;
    int ww, wh, x, y, row, kind, item, hit;""")

swap("menu_mouse body", "    SDL_GetWindowSize(cur_tab->window, &ww, &wh);\n    r = ui_menu_rect(ww, wh);\n",
     "/* The mouse button was released: drop the dragged queue item.", """    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    x = (ev->type == SDL_MOUSEMOTION) ? ev->motion.x : ev->button.x;
    y = (ev->type == SDL_MOUSEMOTION) ? ev->motion.y : ev->button.y;

    if (ui_q_press >= 0) {          /* the mouse is down on a name: it becomes a drag once it has moved a little */
        if (ev->type == SDL_MOUSEMOTION && (FFABS(x - ui_q_press_x) >= 5 || FFABS(y - ui_q_press_y) >= 5)) {
            ui_q_drag = ui_q_press;
            ui_q_drag_y = y;
            ui_q_press = -1;
        } else {
            if (is)
                is->force_refresh = 1;
            return 1;
        }
    }
    if (ui_q_drag >= 0) {           /* dragging a queue item: the panel owns the mouse */
        if (ev->type == SDL_MOUSEMOTION) {
            ui_q_drag_y = y;
            ui_wake();
            ui_q_autoscroll();
        }
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (ui_q_open || ui_info_open) {            /* v103s: a panel is in the card */
        ip = ui_q_open ? ui_q_rect(ww, wh) : ui_info_rect(ww, wh, ui_info_mode ? 1 : ui_info_collect(is));
        if (ui_pf_in(&ip, x, y)) {
            if (y < ip.y + UI_CARD_HEAD) {      /* the header */
                if (ui_q_open) {
                    ui_q_hover_kind = UI_Q_NONE;
                    ui_q_hover_idx = -1;
                }
                if (ev->type == SDL_MOUSEBUTTONDOWN && ev->button.button == SDL_BUTTON_LEFT && x < ip.x + 56)
                    ui_card_back();
            } else if (ui_q_open) {
                ui_q_mouse(is, ev, ww, wh, x, y);
            } else if (ui_info_mode && ev->type == SDL_MOUSEBUTTONDOWN && ev->button.button == SDL_BUTTON_LEFT) {
                ui_eq_clicks = ev->button.clicks;       /* v101: 2 = a double click (a band back to 0) */
                ui_pb_click(is, &ip, x, y);             /* v92 */
            }
        } else if (ev->type == SDL_MOUSEBUTTONDOWN) {
            if (ev->button.button != SDL_BUTTON_LEFT)
                return 0;
            ui_menu_open = 0;                   /* a click outside closes it (on the idle screen: the rows are back) */
            ui_q_open = 0;
            ui_info_open = 0;
        } else {
            ui_q_hover_kind = UI_Q_NONE;
            ui_q_hover_idx = -1;
            return ui_menu_open;
        }
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return 1;
    }

    ui_menu_layout(ww, wh, &l);
    row = ui_menu_at(&l, x, y);
    if (ev->type == SDL_MOUSEMOTION) {
        ui_menu_hover = row;
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return ui_menu_open;        /* the popup swallows mouse movement; the idle screen doesn't */
    }
    if (ev->type == SDL_MOUSEBUTTONDOWN && ev->button.button == SDL_BUTTON_LEFT) {
        if (row >= 0) {
            ui_menu_action(is, row);
        } else if (ui_menu_open) {
            if (!ui_pf_in(&l.card, x, y))
                ui_menu_open = 0;   /* click outside closes the popup */
        } else {
            return 0;               /* idle screen: clicking elsewhere moves the window */
        }
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    return 0;
}

""")

patch("wheel", """    if (!ui_q_open || (!ui_idle && !ui_menu_open) || ui_prefs_open || !ev->wheel.y)
        return 0;""", """    if (!ui_q_open && !ui_info_open && ui_menu_open && !ui_idle && !ui_prefs_open && ev->wheel.y && ui_menu_max > 0) {
        ui_menu_scroll = av_clip(ui_menu_scroll - ev->wheel.y * 32, 0, ui_menu_max);    /* v103s: a short window */
        return 1;
    }
    if (!ui_q_open || (!ui_idle && !ui_menu_open) || ui_prefs_open || !ev->wheel.y)
        return 0;""")

patch("tick", """    if (ui_menu_open && !ui_idle && av_gettime_relative() - ui_menu_anim_t0 < 600000)
        is->force_refresh = 1;                  /* the rows are still fading in */""", """    if ((ui_menu_open || ui_idle) && av_gettime_relative() - ui_card_t0 < 250000)
        is->force_refresh = 1;                  /* v103s: the card's view is sliding in */
    if (ui_menu_open && !ui_idle) {             /* the time in the header goes on */
        static int64_t head_at = 0;

        if (second != head_at) {
            head_at = second;
            is->force_refresh = 1;
        }
    }""")

patch("backspace", """    } else if (ctrl && !shift && k == SDLK_z) {
        ui_undo_do();""", """    } else if (k == SDLK_BACKSPACE && !ctrl && (ui_q_open || ui_info_open) && (ui_menu_open || ui_idle) && !ui_prefs_open) {
        ui_card_back();                         /* v103s */
    } else if (ctrl && !shift && k == SDLK_z) {
        ui_undo_do();""")

# ---------------------------------------------------------------- recent files
patch("recent store", """static VideoState *stream_open(const char *filename,
                               const AVInputFormat *iformat)
{
    VideoState *is;
""", r'''/* v103s: the files played last, newest first, in ~/.config/ffplay-custom/recent_files.txt */
#define UI_RECENT_N 12
static char *ui_recent[UI_RECENT_N];
static int ui_recent_n = -1;            /* -1 = not read yet */

static void ui_recent_file(char *out, size_t size)
{
    const char *home = getenv("HOME");

    snprintf(out, size, "%s/.config/ffplay-custom/recent_files.txt", home ? home : "/tmp");
}

static int ui_recent_count(void)
{
    char path[1024], line[4096];
    FILE *f;

    if (ui_recent_n >= 0)
        return ui_recent_n;
    ui_recent_n = 0;
    ui_recent_file(path, sizeof(path));
    f = fopen(path, "r");
    if (!f)
        return 0;
    while (ui_recent_n < UI_RECENT_N && fgets(line, sizeof(line), f)) {
        line[strcspn(line, "\r\n")] = 0;
        if (line[0] && (ui_recent[ui_recent_n] = av_strdup(line)))
            ui_recent_n++;
    }
    fclose(f);
    return ui_recent_n;
}

static const char *ui_recent_get(int i)
{
    return i >= 0 && i < ui_recent_count() ? ui_recent[i] : NULL;
}

static void ui_recent_write(void)
{
    char path[1024];
    FILE *f;
    int i;

    ui_recent_file(path, sizeof(path));
    f = fopen(path, "w");
    if (!f)
        return;
    for (i = 0; i < ui_recent_n; i++)
        fprintf(f, "%s\n", ui_recent[i]);
    fclose(f);
}

static void ui_recent_add(const char *name)
{
    char full[PATH_MAX + 1];
    char *copy;
    int i, at;

    if (!name || !strcmp(name, "-") || !strncmp(name, "pipe:", 5) || strchr(name, '\n'))
        return;
    if (realpath(name, full))           /* a file: its whole path, so it opens from anywhere (an address stays as it is) */
        name = full;
    ui_recent_count();
    for (at = 0; at < ui_recent_n; at++)
        if (!strcmp(ui_recent[at], name))
            break;
    if (at == 0 && ui_recent_n)
        return;                         /* it is the newest already */
    copy = av_strdup(name);
    if (!copy)
        return;
    if (at == ui_recent_n) {
        if (ui_recent_n < UI_RECENT_N)
            ui_recent_n++;
        at = ui_recent_n - 1;
    }
    av_free(ui_recent[at]);
    for (i = at; i > 0; i--)
        ui_recent[i] = ui_recent[i - 1];
    ui_recent[0] = copy;
    ui_recent_write();
}

static void ui_recent_clear(void)
{
    int i;

    for (i = 0; i < ui_recent_n; i++)
        av_freep(&ui_recent[i]);
    ui_recent_n = 0;
    ui_recent_write();
}

static VideoState *stream_open(const char *filename,
                               const AVInputFormat *iformat)
{
    VideoState *is;
''')
patch("recent add", """    }
    return is;
}
""", """    }
    ui_recent_add(filename);                    /* v103s */
    return is;
}
""")

patch("recent decl", """static void ui_card_head(const SDL_Rect *p, const char *title);
""", """static void ui_card_head(const SDL_Rect *p, const char *title);
static int ui_recent_count(void);
static const char *ui_recent_get(int i);
static void ui_recent_clear(void);
""")
patch("recent row", "static void ui_pb_draw(int ww, int wh)\n{", """/* v103s: a file of the Recent panel (i < 0: the row that empties the list) */
static void ui_recent_row(const SDL_Rect *r, int i, int hot)
{
    const char *path = ui_recent_get(i);
    char name[300];
    int cy = r->y + r->h / 2;

    if (!path) {
        const char *t = i < 0 && ui_recent_count() ? "Clear recent" : "Nothing played yet";

        if (ui_recent_count())
            ui_pb_icon(r, UI_IC_TRASH, hot);
        ui_label(r->x + 20 + UI_Q_ICW, cy, t, 18, 240, 240, 240, hot && ui_recent_count() ? 255 : 180);
        return;
    }
    av_strlcpy(name, av_basename(path), sizeof(name));
    ui_fit_text(name, 18, r->w - 40 - UI_Q_ICW);
    ui_pb_icon(r, ui_tv_path_is_audio(path) ? UI_IC_MUSIC : UI_IC_VIDEO, hot);
    ui_label(r->x + 20 + UI_Q_ICW, cy, name, 18, 240, 240, 240, hot ? 255 : 220);
}

static void ui_pb_draw(int ww, int wh)
{""")

# ---------------------------------------------------------------- search in Preferences jumps to the row
patch("flash state", "static void ui_prefs_draw(void)\n{", """/* v103s: a search result that was chosen: its page opens at the row and the name is bright for a moment */
static int ui_flash_row = -1;
static int64_t ui_flash_t0 = 0;

static double ui_flash(int row)
{
    double t = (av_gettime_relative() - ui_flash_t0) / 1600000.0;

    if (row != ui_flash_row || t >= 1.0)
        return 0.0;
    return t < 0.5 ? 1.0 : (1.0 - t) * 2.0;
}

static void ui_pref_jump(int row)
{
    SDL_Rect p, view;
    UiPgItem it[16];
    int ww, wh, n, total, i, k, cat = -1;

    for (i = 0; i < SETTINGS_N; i++)
        if (settings_table[i].label && settings_table[i].row == row)
            cat = settings_table[i].cat;
    if (cat < 0)
        return;
    ui_cp_blur();
    ui_ps_close();
    ui_pref_sub = -1;
    if (cat == SC_APPEARANCE || cat == SC_COLOURS)
        ui_theme_mode = 1;
    else
        ui_prefs_cat = cat;
    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    p = ui_prefs_rect(ww, wh);
    view = ui_pg_view(&p);
    n = ui_pg_build(&view, it, 16, &total);
    for (k = 0; k < n; k++)
        if (it[k].row == row)
            ui_pg_off = ui_pg_tgt = av_clip(it[k].y + it[k].h - view.h + 12, 0, FFMAX(total - view.h, 0));
    ui_flash_row = row;
    ui_flash_t0 = av_gettime_relative();
}

static void ui_prefs_draw(void)
{""")


patch("row name", """        ui_label(view.x + ui_pr_mg + (ui_theme_mode ? UI_PREF_ICW : 0) + nudge, cy, ui_pref_title(i), ui_pr_px, 245, 245, 245,
                 gr ? 80 : (i == ui_prefs_hover ? 255 : 210));""", """        {                                       /* v103s: a name that search jumped to is bright for a moment */
            double f = ui_flash(i);

            if (f > 0.0)
                ui_prefs_anim = 1;
            ui_label(view.x + ui_pr_mg + (ui_theme_mode ? UI_PREF_ICW : 0) + nudge, cy, ui_pref_title(i), ui_pr_px,
                     245 + (int)((av_clip(cfg_bar_r + 70, 0, 255) - 245) * f), 245 + (int)((av_clip(cfg_bar_g + 70, 0, 255) - 245) * f),
                     245 + (int)((av_clip(cfg_bar_b + 70, 0, 255) - 245) * f),
                     gr ? 80 : (i == ui_prefs_hover || f > 0.0 ? 255 : 210));
        }""")

patch("mouse jump", """        } else {
            ui_cp_blur();
            if (row >= 0 && row == ui_pref_sub && !ui_theme_mode) {""", """        } else if (ui_ps_q[0] && !ui_theme_mode && row >= 0 && row != UI_ROW_PICKER && row != UI_ROW_BAR &&
                   x < view.x + ui_pr_mg + ui_text_width(ui_pref_title(row), ui_pr_px) + 12) {
            ui_cp_blur();
            ui_pref_jump(row);                  /* v103s: the name of a result: go to the row on its page */
        } else {
            ui_cp_blur();
            if (row >= 0 && row == ui_pref_sub && !ui_theme_mode) {""")

patch("enter jump", """                ui_ps_focus = 0;                /* what was typed stays; the keys are free again */""", """                UiPgItem found[16];
                int total, nf = ui_pg_build(&view, found, 16, &total);

                if (ui_ps_q[0] && nf > 0)
                    ui_pref_jump(found[0].row);         /* v103s: Enter goes to the first result */
                else
                    ui_ps_focus = 0;""")

patch("prefs toggle decl", """static void ui_card_head(const SDL_Rect *p, const char *title);
""", """static void ui_card_head(const SDL_Rect *p, const char *title);
static void ui_prefs_toggle(void);
""")
patch("old row height", """static int ui_menu_rowh = 44;           /* height of one menu row: smaller when the window is short */
#define UI_MENU_ROW ui_menu_rowh
""", "")
open(P, "w", encoding="utf-8").write(s)
print("Done: %d edits" % edits)
