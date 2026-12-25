#!/usr/bin/env python3
"""v106: large tile menu, Move to end on tiles, Jump to time, A-B marks on the seek bar, Ctrl+J.

Run from ~/build/ffmpeg-6.1.1 (needs v105l). Writes nothing if any edit fails.
"""
import sys

PATH = "fftools/ffplay.c"
MARK = "v106"
edits = []


def edit(name, old, new):
    edits.append((name, old, new))


# ---------- Jump to time: the text box ----------
edit("text box id",
"""enum { UI_TX_PS, UI_TX_TV, UI_TX_PK, UI_TX_LOC, UI_TX_APL, UI_TX_HEX, UI_TX_N };
""",
"""enum { UI_TX_PS, UI_TX_TV, UI_TX_PK, UI_TX_LOC, UI_TX_APL, UI_TX_HEX, UI_TX_JT, UI_TX_N };
static int ui_jt_on = 0, ui_jt_cur = 0;         /* v106: the Jump to time field has the keys */
static char ui_jt_text[16];
static int64_t ui_jt_bad = 0;                   /* when a bad entry was made: the field shakes */
""")
edit("text box slot",
"""{0, 0, 0, -1}, {0, 0, 0, -1} };
""",
"""{0, 0, 0, -1}, {0, 0, 0, -1}, {0, 0, 0, -1} };
""")
edit("text box shown",
"""    if (!(ui_tx_vis & (1 << id)))
        return 0;
    if (ui_apl_open)""",
"""    if (!(ui_tx_vis & (1 << id)))
        return 0;
    if (id == UI_TX_JT)                         /* v106: it lives in the Playback panel */
        return ui_jt_on && ui_info_open && ui_info_mode == 1 && !ui_prefs_open && !ui_apl_open && !ui_pk_open;
    if (ui_apl_open)""")
edit("text box focused",
"""static int ui_tx_focused(void)
{
    if (ui_tx_shown(UI_TX_APL))""",
"""static int ui_tx_focused(void)
{
    if (ui_tx_shown(UI_TX_JT))
        return UI_TX_JT;
    if (ui_tx_shown(UI_TX_APL))""")
edit("only time characters",
"""        if (ch < 32 || (id == UI_TX_HEX && !av_isxdigit(ch)))
""",
"""        if (ch < 32 || (id == UI_TX_HEX && !av_isxdigit(ch)) || (id == UI_TX_JT && !strchr("0123456789:+-.", ch)))
""")
edit("click elsewhere leaves it",
"""            for (i = 0; i < UI_TX_N; i++)
                ui_tx[i].anc = -1;
            return 0;
""",
"""            for (i = 0; i < UI_TX_N; i++)
                ui_tx[i].anc = -1;
            ui_jt_on = 0;                               /* v106 */
            return 0;
""")
edit("typing",
"""        if (id == UI_TX_LOC || id == UI_TX_APL || id == UI_TX_HEX) {""",
"""        if (id == UI_TX_LOC || id == UI_TX_APL || id == UI_TX_HEX || id == UI_TX_JT) {""")
edit("Enter and Esc",
"""            used = 0;                                   /* Enter, Esc and the rest do what they did */
        }
""",
"""            used = 0;                                   /* Enter, Esc and the rest do what they did */
            if (id == UI_TX_JT) {                       /* v106: the field keeps every key, so no shortcut fires */
                used = 1;
                if (k == SDLK_RETURN || k == SDLK_KP_ENTER)
                    ui_jt_go(is);
                else if (k == SDLK_ESCAPE)
                    ui_jt_on = 0;
            }
        }
""")

edit("jump",
"""static void ui_ab_tick(VideoState *is)
{""",
"""/* v106: "83", "1:23", "1:23:45", "+30" or "-2:00" to seconds. Returns 0 if it is not a time */
static int ui_jt_parse(const char *s, double *out, int *rel)
{
    double total = 0.0, v;
    int parts = 0;
    char *end;

    *rel = *s == '+' ? 1 : *s == '-' ? -1 : 0;
    if (*rel)
        s++;
    for (;;) {
        if (!av_isdigit(*s))
            return 0;
        v = strtod(s, &end);
        if (parts && v >= 60.0)
            return 0;
        total = total * 60.0 + v;
        parts++;
        if (!*end)
            break;
        if (*end != ':' || parts >= 3)
            return 0;
        s = end + 1;
    }
    *out = total;
    return 1;
}

static void ui_jt_go(VideoState *is)
{
    double t, start = 0.0, dur, to;
    int rel;

    if (!is || !is->ic)
        return;
    if (is->ic->start_time != AV_NOPTS_VALUE)
        start = is->ic->start_time / (double)AV_TIME_BASE;
    dur = is->ic->duration > 0 ? is->ic->duration / (double)AV_TIME_BASE : 0.0;
    if (!ui_jt_parse(ui_jt_text, &t, &rel) || (!rel && dur > 0.0 && t > dur) || (rel && isnan(get_master_clock(is)))) {
        ui_jt_bad = av_gettime_relative();      /* it shakes and stays */
        return;
    }
    to = rel ? get_master_clock(is) - start + rel * t : t;
    to = FFMAX(to, 0.0);
    if (dur > 0.0)
        to = FFMIN(to, FFMAX(dur - 1.0, 0.0));
    ui_precise_next = 1;
    stream_seek(is, (int64_t)((to + start) * AV_TIME_BASE), 0, 0);
    ui_jt_text[0] = 0;
    ui_jt_cur = 0;
    ui_jt_on = 0;
}

static void ui_jt_row(const SDL_Rect *r, int hot)
{
    int cy = r->y + r->h / 2, w = 110, tx, shake = 0;
    int64_t since = av_gettime_relative() - ui_jt_bad;
    SDL_Rect box = { r->x + r->w - 20 - w, cy - 14, w, 28 };

    if (since < 400000)
        shake = (int)lround(sin(since / 1000000.0 * 50.0) * 6.0 * (1.0 - since / 400000.0));
    box.x += shake;
    tx = box.x + 12;
    ui_icon(UI_IC_CLOCK, r->x + 20, cy, 18, 240, 240, 240, hot ? 255 : 190);
    ui_label(r->x + 20 + UI_Q_ICW, cy, "Jump to time", 18, 240, 240, 240, hot ? 255 : 220);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, ui_jt_on ? 34 : 20);
    ui_pill(&box);
    ui_tx_reg(UI_TX_JT, ui_jt_text, 10, &ui_jt_cur, &box, tx, 0, 15, NULL);
    ui_tx_sel(UI_TX_JT, tx, cy, 15, 0, w - 24);
    if (ui_jt_text[0])
        ui_label(tx, cy, ui_jt_text, 15, 245, 245, 245, 255);
    else if (!ui_jt_on)
        ui_label(tx, cy, "1:23 or +30", 15, 200, 200, 200, 140);
    if (ui_jt_on) {
        SDL_Rect caret = { tx + ui_ed_cx(ui_jt_text, 0, av_clip(ui_jt_cur, 0, (int)strlen(ui_jt_text)), 15) + 1, cy - 9, 1, 18 };

        SDL_SetRenderDrawColor(renderer, 245, 245, 245, 230);
        SDL_RenderFillRect(renderer, &caret);
    }
}

static void ui_ab_tick(VideoState *is)
{""")
edit("declare jump",
"""static void ui_ps_add(const char *t)
{""",
"""static void ui_jt_go(VideoState *is);          /* v106 */

static void ui_ps_add(const char *t)
{""")

# ---------- Jump to time: the row ----------
edit("row type",
"""       UI_PB_RECENT, UI_PB_RECCLR };""",
"""       UI_PB_RECENT, UI_PB_RECCLR, UI_PB_JUMP };""")
edit("row in the panel",
"""    ui_pb_add(r, &n, UI_PB_SPEED, 2, UI_PB_ROW);            /* v93 */
""",
"""    ui_pb_add(r, &n, UI_PB_SPEED, 2, UI_PB_ROW);            /* v93 */
    if (is && is->ic)
        ui_pb_add(r, &n, UI_PB_JUMP, 0, UI_PB_ROW);         /* v106 */
""")
edit("row draw",
"""        case UI_PB_EQROW:                       /* v101 */
            ui_eq_row(&r, hot);
            break;
""",
"""        case UI_PB_EQROW:                       /* v101 */
            ui_eq_row(&r, hot);
            break;
        case UI_PB_JUMP:                        /* v106 */
            ui_jt_row(&r, hot);
            break;
""")
edit("row click",
"""        case UI_PB_RECCLR:
            ui_recent_clear();
            break;
""",
"""        case UI_PB_RECCLR:
            ui_recent_clear();
            break;
        case UI_PB_JUMP:                        /* v106 */
            ui_jt_on = 1;
            ui_jt_cur = (int)strlen(ui_jt_text);
            SDL_StartTextInput();
            break;
""")
edit("field closes with the panel",
"""        ui_ab_tick(is);                 /* v105 */
""",
"""        ui_ab_tick(is);                 /* v105 */
        if (ui_jt_on && (!ui_info_open || ui_info_mode != 1))       /* v106 */
            ui_jt_on = 0;
""")
edit("keep drawing while it shakes",
"""ui_apl_busy() || ui_rb_busy())
""",
"""ui_apl_busy() || ui_rb_busy() || av_gettime_relative() - ui_jt_bad < 500000)
""")

# ---------- Jump to time: the key ----------
edit("Ctrl+J",
"""    } else if (ctrl && !shift && k == SDLK_o) {
""",
"""    } else if (ctrl && !shift && k == SDLK_j && is && is->ic && !ui_idle && !ui_too_small() && !ui_prefs_open) {
        ui_menu_open = 1;                       /* v106: Ctrl+J: the Playback panel with the field ready */
        ui_menu_x = SDL_GetMouseFocus() == cur_tab->window ? x : ww / 2;
        ui_menu_y = SDL_GetMouseFocus() == cur_tab->window ? y : wh / 2;
        ui_menu_panel(1);
        ui_q_drag = -1;
        ui_tvc_open = 0;
        ui_jt_on = 1;
        ui_jt_cur = (int)strlen(ui_jt_text);
        SDL_StartTextInput();
    } else if (ctrl && !shift && k == SDLK_o) {
""")

# ---------- A-B marks on the seek bar ----------
edit("A-B variables",
"""    int sr, sg, sb;                             /* v82: the seek bar color */
""",
"""    int sr, sg, sb;                             /* v82: the seek bar color */
    double fa = -1.0, fb = -1.0;                /* v106: A and B as parts of the whole, -1 = not set */
    int marks = 0, ax0 = -1, bx0 = -1, k;
""")
edit("declare A-B for the bar",
"""static void ui_seek_bar(VideoState *is, SDL_Rect *sk, double frac)
{""",
"""static int ui_ab_marks(VideoState *is, double *a, double *b);     /* v106 */

static void ui_seek_bar(VideoState *is, SDL_Rect *sk, double frac)
{""")
edit("bar needs sections",
"""    if (dur <= 0 || is->ic->nb_chapters < 2) {
        ui_bar(sk, frac);
        return;
    }
    xs[0] = sk->x;""",
"""    if (dur > 0)
        marks = ui_ab_marks(is, &fa, &fb);
    if (marks) {
        fa /= dur;
        fb = marks == 2 ? fb / dur : -1.0;
    }
    if (dur <= 0 || (is->ic->nb_chapters < 2 && !marks)) {
        ui_bar(sk, frac);
        return;
    }
    xs[0] = sk->x;""")
edit("cuts at A and B",
"""    xs[n] = sk->x + sk->w;
    if (n < 2) {
        ui_bar(sk, frac);""",
"""    for (k = 0; k < marks && n < 129; k++) {    /* v106: a gap at A and at B, in their places among the chapters */
        int at, near = 0, j;

        at = sk->x + (int)(av_clipd(k ? fb : fa, 0.0, 1.0) * sk->w);
        if (k)
            bx0 = at;
        else
            ax0 = at;
        for (j = 0; j < n; j++)
            near |= abs(xs[j] - at) < 6;
        if (near || sk->x + sk->w - at < 6)
            continue;
        for (j = n; j > 0 && xs[j - 1] > at; j--)
            xs[j] = xs[j - 1];
        xs[j] = at;
        n++;
    }
    xs[n] = sk->x + sk->w;
    if (n < 2 && !marks) {
        ui_bar(sk, frac);""")
edit("the looped part is brighter",
"""        SDL_SetRenderDrawColor(renderer, 255, 255, 255, (hx >= xs[i] && hx < xs[i + 1]) ? 80 : 45);
        ui_pill(&seg);
""",
"""        SDL_SetRenderDrawColor(renderer, 255, 255, 255,
                               (bx0 >= 0 && xs[i] + 3 >= ax0 && xs[i + 1] - 3 <= bx0) ? 125 :     /* v106 */
                               (hx >= xs[i] && hx < xs[i + 1]) ? 80 : 45);
        ui_pill(&seg);
""")
edit("A-B positions",
"""static void ui_ab_click(VideoState *is)
{""",
"""/* v106: where A and B are, in seconds from the start of the file. Returns how many are set */
static int ui_ab_marks(VideoState *is, double *a, double *b)
{
    double start;

    if (!ui_ab_mine(is))
        return 0;
    start = is->ic->start_time != AV_NOPTS_VALUE ? is->ic->start_time / (double)AV_TIME_BASE : 0.0;
    *a = ui_ab_a - start;
    *b = ui_ab_b - start;
    return ui_ab_state;
}

static void ui_ab_click(VideoState *is)
{""")

# ---------- Tile menus ----------
edit("menu labels",
"""static const char * const ui_tvc_label[5] = { "Play", "Play next", "Add to queue", "Remove from queue", "Add to playlist" };
static const int ui_tvc_icon[5] = { UI_IC_T_PLAY, UI_IC_T_NEXT, UI_IC_PLUS, UI_IC_TRASH, UI_IC_PLAYLIST };""",
"""static const char * const ui_tvc_label[14] = { "Play", "Play next", "Add to queue", "Remove from queue", "Add to playlist",
    "Move to end", "Pause", "Full window", "Picture in picture", "Playback...", "Media Info", "Show in Files", "Copy file path", "Play" };
static const int ui_tvc_icon[14] = { UI_IC_T_PLAY, UI_IC_T_NEXT, UI_IC_PLUS, UI_IC_TRASH, UI_IC_PLAYLIST,
    UI_IC_ARW_D, UI_IC_T_PAUSE, UI_IC_EXPAND, UI_IC_PIP, UI_IC_PLAY, UI_IC_INFO, UI_IC_FOLDER, UI_IC_COPY, UI_IC_T_PLAY };""")
edit("menu room",
"""static int ui_tvc_x = 0, ui_tvc_y = 0, ui_tvc_hover = -1, ui_tvc_n = 0, ui_tvc_act[5];
""",
"""static int ui_tvc_x = 0, ui_tvc_y = 0, ui_tvc_hover = -1, ui_tvc_n = 0, ui_tvc_act[10];
static int ui_tvc_rh = UI_TVC_ROW;              /* v106: rows get lower when the menu would not fit */
""")
edit("menu size",
"""    r.h = ui_tvc_n * UI_TVC_ROW + 16;
""",
"""    ui_tvc_rh = av_clip((wh - 32) / FFMAX(ui_tvc_n, 1), 24, UI_TVC_ROW);
    r.h = ui_tvc_n * ui_tvc_rh + 16;
""")
edit("menu hit",
"""    if (x < r->x || x >= r->x + r->w || y < r->y + 8 || y >= r->y + 8 + ui_tvc_n * UI_TVC_ROW)
        return -1;
    return (y - r->y - 8) / UI_TVC_ROW;
""",
"""    if (x < r->x || x >= r->x + r->w || y < r->y + 8 || y >= r->y + 8 + ui_tvc_n * ui_tvc_rh)
        return -1;
    return (y - r->y - 8) / ui_tvc_rh;
""")
edit("menu nudges",
"""    static double nud_v[5];                     /* v102c: the nudge of the rows */
""",
"""    static double nud_v[10];                    /* v102c: the nudge of the rows */
""")
edit("menu rows drawn",
"""        ry = r.y + 8 + i * UI_TVC_ROW;""",
"""        ry = r.y + 8 + i * ui_tvc_rh;""")
edit("menu icon place",
"""        ui_icon(ui_tvc_icon[ui_tvc_act[i]], r.x + 30 + nud, ry + UI_TVC_ROW / 2,""",
"""        ui_icon(ui_tvc_icon[ui_tvc_act[i]], r.x + 30 + nud, ry + ui_tvc_rh / 2,""")
edit("menu label place",
"""        ui_label(r.x + 30 + UI_Q_ICW + nud, ry + UI_TVC_ROW / 2, ui_tvc_label""",
"""        ui_label(r.x + 30 + UI_Q_ICW + nud, ry + ui_tvc_rh / 2, ui_tvc_label""")
edit("menu dot place",
"""            SDL_Rect dot = { r.x + 13, ry + UI_TVC_ROW / 2 - 3, 6, 6 };""",
"""            SDL_Rect dot = { r.x + 13, ry + ui_tvc_rh / 2 - 3, 6, 6 };""")
edit("menu actions",
"""    default:                                    /* Remove from queue */
        idx = ui_tv_qindex(path);
        if (idx >= 0 && idx != q_pos) {
            ui_undo_note(idx);
            queue_remove(idx);
        }
        break;
    }
    if (ui_tv_q[0] && act != 0) {""",
"""    case 3:                                     /* Remove from queue */
        idx = ui_tv_qindex(path);
        if (idx >= 0 && idx != q_pos) {
            ui_undo_note(idx);
            queue_remove(idx);
        }
        break;
    case 5:                                     /* v106: Move to end */
        queue_move_to_end(ui_tv_qindex(path));
        break;
    case 6:                                     /* v106: Pause, Play */
    case 13:
        toggle_pause(is);
        break;
    case 7:                                     /* v106: Full window */
        if (ui_flow_video(is))
            ui_tile_open(is);
        ui_tv_exit(is);
        break;
    case 8:                                     /* v106: PiP */
        if (cfg_tabs)
            ui_pip_toggle_tab(cur_tab);
        else
            ui_pip_toggle(is);
        break;
    case 9:                                     /* v106: the Playback panel, Media Info */
    case 10:
        ui_menu_open = 1;
        ui_menu_x = ui_tvc_x;
        ui_menu_y = ui_tvc_y;
        ui_menu_panel(act == 9 ? 1 : 0);
        break;
    case 11: {                                  /* v106: Show in Files: the folder is opened */
        char full[PATH_MAX + 4096], url[3 * PATH_MAX + 16] = "file://", *slash;
        const unsigned char *c;
        size_t n = strlen(url);

        ui_full_path(path, full, sizeof(full));
        if ((slash = strrchr(full, '/')))
            slash[slash == full] = 0;
        for (c = (const unsigned char *)full; *c && n + 4 < sizeof(url); c++) {
            if (av_isdigit(*c) || (*c | 32) - 'a' < 26u || strchr("/-_.~", *c))
                url[n++] = *c;
            else
                n += snprintf(url + n, sizeof(url) - n, "%%%02X", *c);
        }
        url[n] = 0;
        if (SDL_OpenURL(url) < 0)
            ui_apl_say("Could not open the folder");
        break;
    }
    case 12: {                                  /* v106: Copy file path */
        char full[PATH_MAX + 4096];

        ui_full_path(path, full, sizeof(full));
        SDL_SetClipboardText(full);
        ui_apl_say("Path copied");
        break;
    }
    }
    if (ui_tv_q[0] && act >= 1 && act <= 5) {""")
edit("full path",
"""static void ui_tvc_do(VideoState *is, int act)
{""",
"""/* v106: the whole path, without asking the drive (a dead network drive would hold the player) */
static void ui_full_path(const char *path, char *out, size_t size)
{
    char cwd[PATH_MAX];

    if (path[0] == '/' || strstr(path, "://") || !getcwd(cwd, sizeof(cwd)))
        snprintf(out, size, "%s", path);
    else
        snprintf(out, size, "%s/%s", cwd, path);
}

static void ui_tvc_do(VideoState *is, int act)
{""")
edit("which rows",
"""    ui_tvc_act[n++] = 0;                        /* Play */
    if (qi < 0 || (qi != q_pos && qi != q_pos + 1))
        ui_tvc_act[n++] = 1;                    /* Play next */
    if (qi < 0)
        ui_tvc_act[n++] = 2;                    /* Add to queue */
    else if (qi != q_pos)
        ui_tvc_act[n++] = 3;                    /* Remove from queue */
    ui_tvc_act[n++] = 4;                        /* v54: Add to playlist */
""",
"""    if (ui_sf_active(is) && sec == -1 && item == q_pos && ui_sf_big >= 0 && ui_sf_big < ui_tvh_n &&
        SDL_PointInRect(&(SDL_Point){ x, y }, &ui_tvh[ui_sf_big].r)) {      /* v106: the large tile's own menu */
        ui_tvc_act[n++] = is->paused ? 13 : 6;
        ui_tvc_act[n++] = 7;                    /* Full window */
        if (cfg_tabs ? ui_tab_pip_show(cur_tab) : 1)
            ui_tvc_act[n++] = 8;                /* PiP */
        ui_tvc_act[n++] = 9;                    /* Playback... */
        ui_tvc_act[n++] = 10;                   /* Media Info */
        ui_tvc_act[n++] = 4;                    /* Add to playlist */
        if (!strstr(p, "://"))
            ui_tvc_act[n++] = 11;               /* Show in Files */
        ui_tvc_act[n++] = 12;                   /* Copy file path */
    } else {
        ui_tvc_act[n++] = 0;                    /* Play */
        if (qi < 0 || (qi != q_pos && qi != q_pos + 1))
            ui_tvc_act[n++] = 1;                /* Play next */
        if (qi >= 0 && qi != q_pos && qi < q_count - 1)
            ui_tvc_act[n++] = 5;                /* v106: Move to end */
        if (qi < 0)
            ui_tvc_act[n++] = 2;                /* Add to queue */
        else if (qi != q_pos)
            ui_tvc_act[n++] = 3;                /* Remove from queue */
        ui_tvc_act[n++] = 4;                    /* v54: Add to playlist */
    }
""")
edit("remember the large tile",
"""    if (ui_tvh_n < UI_TVH_MAX) {                               /* a tap on the large tile */
""",
"""    if (ui_tvh_n < UI_TVH_MAX) {                               /* a tap on the large tile */
        ui_sf_big = ui_tvh_n;                   /* v106 */
""")
edit("large tile slot",
"""static UiTvHitRect ui_tvh[UI_TVH_MAX];
""",
"""static UiTvHitRect ui_tvh[UI_TVH_MAX];
static int ui_sf_big = -1;                      /* v106: which of them is the large tile (-1 = not drawn) */
""")


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else PATH
    with open(path, encoding="utf-8", errors="surrogateescape") as f:
        src = f.read()
    if "/* v106" in src:
        print("already there")
        return
    if "v105l" not in src:
        sys.exit("v105l is not applied. Nothing written.")
    for name, old, new in edits:
        n = src.count(old)
        if n != 1:
            sys.exit(f"FAILED: {name} (found {n} times). Nothing written.")
        src = src.replace(old, new)
        print("ok:", name)
    old = "    ui_tvh_n = 0;"      # with the indent: not the line that declares it
    n = src.count(old)
    if not n:
        sys.exit("FAILED: tile list reset not found. Nothing written.")
    src = src.replace(old, "    ui_tvh_n = 0, ui_sf_big = -1;")
    print(f"ok: tile list reset ({n} places)")
    with open(path, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(src)
    print(f"Done: {len(edits) + 1} edits.")


if __name__ == "__main__":
    main()
