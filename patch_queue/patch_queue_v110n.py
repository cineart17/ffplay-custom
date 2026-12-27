#!/usr/bin/env python3
"""v110n: ReCap icons, and right-click menus (with icons) for songs and artists.
Applies on top of v110m. Run inside ~/build/ffmpeg-6.1.1."""
import sys

PATH = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
if "ui_rcm_open" in src:
    sys.exit("v110n is already applied")
if "ui_rc_mix(VideoState *is)" not in src:
    sys.exit("apply v110m first; nothing was changed")
EDITS = []

def edit(old, new):
    EDITS.append((old, new))

# ---- three new icons
edit("""       UI_IC_N };
#define UI_IC_MAXS""", """       UI_IC_WHEN, UI_IC_PERSON, UI_IC_MEDAL,   /* v110n */
       UI_IC_N };
#define UI_IC_MAXS""")
edit("""    case UI_IC_MUSIC: {                         /* one note""", """    case UI_IC_WHEN:                            /* v110n: a calendar page with sound bars */
        ic_seg(4, 6, 20, 6);
        ic_seg(20, 6, 20, 20);
        ic_seg(20, 20, 4, 20);
        ic_seg(4, 20, 4, 6);
        ic_seg(8, 3, 8, 7);
        ic_seg(16, 3, 16, 7);
        ic_seg(8.5f, 13, 8.5f, 16.5f);
        ic_seg(12, 10.5f, 12, 16.5f);
        ic_seg(15.5f, 12, 15.5f, 16.5f);
        break;
    case UI_IC_PERSON:                          /* v110n */
        ic_arc(12, 8, 4, 0, 360);
        ic_arc(12, 21, 7.5f, 180, 360);
        break;
    case UI_IC_MEDAL:                           /* v110n */
        ic_arc(12, 14.5f, 5.5f, 0, 360);
        ic_seg(8.5f, 3, 11, 9);
        ic_seg(15.5f, 3, 13, 9);
        break;
    case UI_IC_MUSIC: {                         /* one note""")

# ---- headings and header words with an icon
edit("""/* an artist's card, or a channel's (ch) */""", """/* v110n: a section title with its icon; returns the width of both */
static int ui_rc_title(int x, int y, const char *title, int ic)
{
    ui_icon(ic, x, y, UI_RS(17), av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255),
            av_clip(cfg_bar_b + 40, 0, 255), 255);
    ui_label(x + UI_RS(24), y, title, UI_RC_PX_SEC, 245, 245, 245, 255);
    return UI_RS(24) + ui_text_width(title, UI_RC_PX_SEC);
}

/* an icon and a word of the header that are clicked together; mark = a short line under it */
static int ui_rc_iword(int x, int y, const char *s, int ic, int on, int mark, int kind, int idx)
{
    int hot, iw = ic >= 0 ? UI_RS(23) : 0, w = iw + ui_text_width(s, UI_RC_PX_WORD);
    int nud = ui_rc_spot(x, y - UI_RS(14), w, UI_RS(28), kind, idx, &hot), a = on || hot ? 255 : 120;

    if (ic >= 0)
        ui_icon(ic, x + nud / 2, y, UI_RS(16), 245, 245, 245, a);
    ui_label(x + iw + nud / 2, y, s, UI_RC_PX_WORD, 245, 245, 245, a);
    if (mark) {
        SDL_Rect ln = { x + iw + nud / 2, y + UI_RS(14), w - iw, FFMAX(UI_RS(3), 2) };

        SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 255);
        ui_pill(&ln);
    }
    return w;
}

/* an artist's card, or a channel's (ch) */""")
edit("""    ui_label(x, y, title, UI_RC_PX_SEC, 245, 245, 245, 255);
    if (n > cap) {""", """    ui_rc_title(x, y, title, UI_IC_PERSON);
    if (n > cap) {""")
edit("""    ui_label(x, y, title, UI_RC_PX_SEC, 245, 245, 245, 255);
    if (readout[0]) {
        char t[320];
        int room = w - ui_text_width(title, UI_RC_PX_SEC) - UI_RS(16);
""", """    int tw = ui_rc_title(x, y, title,           /* v110n */
                         !strcmp(title, "Listening clock") ? UI_IC_CLOCK : !strcmp(title, "Main artists") ? UI_IC_PERSON :
                         !strcmp(title, "Plays over time") ? UI_IC_RECAP : !strcmp(title, "Forgotten favourites") ? UI_IC_MOON :
                         UI_IC_WHEN);

    if (readout[0]) {
        char t[320];
        int room = w - tw - UI_RS(16);
""")
edit("""    ui_label(x, y, ui_rc_all ? "Most played and watched" : "Top songs", UI_RC_PX_SEC, 245, 245, 245, 255);""",
     """    ui_rc_title(x, y, ui_rc_all ? "Most played and watched" : "Top songs", UI_IC_MUSIC);""")
edit("""    ui_label(x, y, t, UI_RC_PX_SEC, 245, 245, 245, 255);
    ui_rc_word(x + w - ui_text_width(word,""", """    ui_rc_title(x, y, t, UI_IC_MEDAL);
    ui_rc_word(x + w - ui_text_width(word,""")
edit("""        ui_label(x, y + UI_RS(6), "Recently played", UI_RC_PX_SEC, 245, 245, 245, 255);""",
     """        ui_rc_title(x, y + UI_RS(6), "Recently played", UI_IC_CLOCK);""")
edit("""    for (i = 0; i < 4; i++) {
        ui_rc_word(x, y, per[i], i == ui_rc_per, UI_RC_H_PER, i);
        x += ui_text_width(per[i], UI_RC_PX_WORD) + UI_RC_WORDGAP;
    }
    ui_rc_word(x + UI_RC_WORDGAP / 2, y, ui_rc_all ? "Everything" : "Music only", 1, UI_RC_H_ALL, 0);
    x += UI_RC_WORDGAP / 2 + ui_text_width(ui_rc_all ? "Everything" : "Music only", UI_RC_PX_WORD) + 2 * UI_RC_WORDGAP;
    narrow = x + ui_text_width("Play ReCap", UI_RC_PX_WORD) >= x0 + w - UI_RS(130);""", """    ui_icon(UI_IC_WHEN, x, y, UI_RS(19), 245, 245, 245, 200);     /* v110n: one for the four periods */
    x += UI_RS(27);
    for (i = 0; i < 4; i++)
        x += ui_rc_iword(x, y, per[i], -1, i == ui_rc_per, i == ui_rc_per, UI_RC_H_PER, i) + UI_RC_WORDGAP;
    x += UI_RC_WORDGAP / 2;
    x += ui_rc_iword(x, y, ui_rc_all ? "Everything" : "Music only", ui_rc_all ? UI_IC_GRID : UI_IC_MUSIC, 1, 0,
                     UI_RC_H_ALL, 0) + 2 * UI_RC_WORDGAP;
    narrow = x + UI_RS(23) + ui_text_width("Play ReCap", UI_RC_PX_WORD) >= x0 + w - UI_RS(130);""")
edit("""        ui_rc_word(x, y, "Play ReCap", 1, UI_RC_H_MIX, 0);
    x = x0 + w""", """        ui_rc_iword(x, y, "Play ReCap", UI_IC_PLAY, 1, 0, UI_RC_H_MIX, 0);
    x = x0 + w""")
edit("""            ui_rc_word(x + w - ui_text_width("Play ReCap", UI_RC_PX_WORD), y + UI_RS(6), "Play ReCap", 1, UI_RC_H_MIX, 0);""",
     """            ui_rc_iword(x + w - UI_RS(23) - ui_text_width("Play ReCap", UI_RC_PX_WORD), y + UI_RS(6), "Play ReCap",
                        UI_IC_PLAY, 1, 0, UI_RC_H_MIX, 0);""")

# ---- the menus
edit("""static void ui_rc_draw(int ww, int wh)
{""", """/* v110n: the right-click menus of ReCap */
static int ui_rcm_open;
static void ui_rcm_draw(void);

static void ui_rc_draw(int ww, int wh)
{""")
edit("""        ui_mx_draw();
}""", """        ui_mx_draw();
    if (ui_rcm_open)                            /* v110n */
        ui_rcm_draw();
}""")
edit("""    ui_rc_on = !ui_rc_on;
    ui_mx_until = 0;""", """    ui_rc_on = !ui_rc_on;
    ui_rcm_open = 0;                            /* v110n */
    ui_mx_until = 0;""")

edit("""static int ui_rc_event(VideoState *is, const SDL_Event *e)      /* 1 = ReCap took it */
{""", r"""/* v110n: the menus. A song (kind SONG), a forgotten favourite (OLD), or an artist's or channel's card (ART, CH) */
enum { RCM_PLAY, RCM_NEXT, RCM_ADD, RCM_LIST, RCM_EDIT, RCM_ARTIST, RCM_FILES, RCM_COPY, RCM_OPEN, RCM_N };
static const char *const ui_rcm_label[RCM_N] = { "Play", "Play next", "Add to queue", "Add to playlist", "Edit song info",
    "Go to artist", "Show in Files", "Copy file path", "Open" };
static const int ui_rcm_icon[RCM_N] = { UI_IC_T_PLAY, UI_IC_T_NEXT, UI_IC_PLUS, UI_IC_PLAYLIST, UI_IC_PENCIL,
    UI_IC_PERSON, UI_IC_FOLDER, UI_IC_COPY, UI_IC_EXPAND };
static int ui_rcm_act[RCM_N], ui_rcm_n, ui_rcm_x, ui_rcm_y, ui_rcm_kind, ui_rcm_idx, ui_rcm_artist;
static char ui_rcm_path[PATH_MAX + 1];

static SDL_Rect ui_rcm_rect(int *rowh)
{
    SDL_Rect r;
    int i, ww, wh, w = 0;

    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    for (i = 0; i < ui_rcm_n; i++)
        w = FFMAX(w, ui_text_width(ui_rcm_label[ui_rcm_act[i]], 18));
    r.w = w + 56 + UI_Q_ICW + UI_PREF_NUDGE;
    *rowh = av_clip((wh - 32) / FFMAX(ui_rcm_n, 1), 24, UI_TVC_ROW);
    r.h = ui_rcm_n * *rowh + 16;
    r.x = av_clip(ui_rcm_x, 8, FFMAX(ww - r.w - 8, 8));
    r.y = av_clip(ui_rcm_y, 8, FFMAX(wh - r.h - 8, 8));
    return r;
}

static int ui_rcm_hit(int x, int y)
{
    int rh;
    SDL_Rect r = ui_rcm_rect(&rh);

    if (x < r.x || x >= r.x + r.w || y < r.y + 8 || y >= r.y + 8 + ui_rcm_n * rh)
        return -1;
    return (y - r.y - 8) / rh;
}

static void ui_rcm_draw(void)
{
    static double nud_v[RCM_N];
    static int64_t nud_t = 0;
    double dt = ui_nud_dt(&nud_t);
    int i, rh, hov;
    SDL_Rect r = ui_rcm_rect(&rh);
    SDL_Point m;

    SDL_GetMouseState(&m.x, &m.y);
    hov = ui_rcm_hit(m.x, m.y);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 24, 20, 24, 225);  /* the lists under it must not show through */
    ui_rr_fill(&r, 16);
    ui_glass(&r, 16);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    for (i = 0; i < ui_rcm_n; i++) {
        int cy = r.y + 8 + i * rh + rh / 2, nud = ui_nudge(&nud_v[i], i == hov, dt), a = i == hov ? 255 : 200;

        ui_icon(ui_rcm_icon[ui_rcm_act[i]], r.x + 30 + nud, cy, 18, 240, 240, 240, a);
        ui_label(r.x + 30 + UI_Q_ICW + nud, cy, ui_rcm_label[ui_rcm_act[i]], 18, 240, 240, 240, a);
        if (i == hov) {
            SDL_Rect dot = { r.x + 13, cy - 3, 6, 6 };

            SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255),
                                   av_clip(cfg_bar_b + 40, 0, 255), 235);
            ui_pill(&dot);
        }
    }
}

/* the place of a file in the queue (the same file under another name counts), or -1 */
static int ui_rcm_find(const char *path)
{
    char want[PATH_MAX + 1], have[PATH_MAX + 1];
    int i;

    if (!realpath(path, want))
        av_strlcpy(want, path, sizeof(want));
    for (i = 0; i < q_count; i++)
        if (!strcmp(want, realpath(q_items[i], have) ? have : q_items[i]))
            return i;
    return -1;
}

/* 1 = added, 0 = it was there; *at = its place (-1 = it could not be added) */
static int ui_rcm_queue(const char *path, int *at)
{
    if ((*at = ui_rcm_find(path)) >= 0)
        return 0;
    queue_add_path(path);
    *at = ui_rcm_find(path);
    return *at >= 0;
}

/* these songs, in order: added to the end, or put right after what plays (next) */
static void ui_rcm_many(const char **path, int n, int next)
{
    int i, j, done = 0;

    for (i = 0; i < n; i++) {
        int added = ui_rcm_queue(path[i], &j);

        if (next && j >= 0 && j != q_pos) {
            int to = j < q_pos ? q_pos + done : q_pos + 1 + done;

            to = av_clip(to, 0, q_count - 1);
            queue_move(j, to);
            q_played[to] = 0;
            done++;
        } else if (!next)
            done += added;
    }
    if (!done)
        ui_apl_say(next ? "Nothing to move" : "Already in the queue");
    else
        ui_apl_say(next ? "Playing next: %d %s" : "Added to the queue: %d %s", done, done == 1 ? "song" : "songs");
}

static void ui_rcm_do(VideoState *is, int act)
{
    const char *path[UI_RC_MIX];
    char full[PATH_MAX + 4096];
    int i, n = 0, at, card = ui_rcm_kind == UI_RC_H_ART || ui_rcm_kind == UI_RC_H_CH, ch = ui_rcm_kind == UI_RC_H_CH;

    ui_rcm_open = 0;
    if (card) {
        const UiRcTop *a;

        if (ui_rcm_idx >= (ch ? ui_rc_nch : ui_rc_nart))
            return;
        a = ch ? &ui_rc_ch[ui_rcm_idx] : &ui_rc_art[ui_rcm_idx];
        if (act == RCM_OPEN) {
            ui_rc_art_open = ui_rcm_idx, ui_rc_open_ch = ch, ui_rc_scroll = 0;
            return;
        }
        for (i = 0; i < ui_rc_nsong && n < UI_RC_MIX; i++) {
            const char *p = ui_rc_song[i].path;

            if (ui_rc_song[i].other == ch && ui_rc_has(&ui_rc_song[i], a->key, 0) && p &&
                (strstr(p, "://") || !access(p, R_OK)))
                path[n++] = p;
        }
        if (!n)
            ui_apl_say("Those files are not there any more");
        else if (act == RCM_PLAY) {             /* they go to the front and the first one plays */
            int front = 0, j;

            for (i = 0; i < n; i++) {
                ui_rcm_queue(path[i], &j);
                if (j >= front)
                    queue_move(j, front++);
            }
            if (front) {
                q_forced = 0;
                ui_end_current(is);
                ui_rc_on = 0;
            }
        } else
            ui_rcm_many(path, n, act == RCM_NEXT);
        return;
    }
    switch (act) {
    case RCM_PLAY:
        ui_rc_play(is, ui_rcm_path);
        break;
    case RCM_NEXT:
    case RCM_ADD:
        path[0] = ui_rcm_path;
        ui_rcm_many(path, 1, act == RCM_NEXT);
        break;
    case RCM_LIST:
        ui_apl_for_path(ui_rcm_path, ui_rcm_x, ui_rcm_y);
        break;
    case RCM_EDIT:
        ui_rc_ed_open(ui_rcm_idx);
        break;
    case RCM_ARTIST:
        at = ui_rcm_artist;
        ch = ui_rc_song[ui_rcm_idx].other;
        ui_rc_art_open = at, ui_rc_open_ch = ch, ui_rc_scroll = 0;
        break;
    case RCM_FILES:
        ui_full_path(ui_rcm_path, full, sizeof(full));
        ui_reveal(full);
        break;
    case RCM_COPY:
        ui_full_path(ui_rcm_path, full, sizeof(full));
        SDL_SetClipboardText(full);
        ui_apl_say("Path copied");
        break;
    }
}

/* right-click: what is under the pointer gets its menu. 1 = opened */
static int ui_rcm_at(int x, int y)
{
    SDL_Point pt = { x, y };
    int i, k, n = 0;

    for (i = ui_rc_nhit - 1; i >= 0; i--) {     /* the last drawn is on top */
        const UiRcHit *h = &ui_rc_hit[i];
        const UiRcTop *s = NULL;

        if (!SDL_PointInRect(&pt, &h->r) || !SDL_PointInRect(&pt, &ui_rc_body))
            continue;
        if (h->kind == UI_RC_H_ART || h->kind == UI_RC_H_CH) {
            ui_rcm_act[n++] = RCM_PLAY;
            ui_rcm_act[n++] = RCM_NEXT;
            ui_rcm_act[n++] = RCM_ADD;
            ui_rcm_act[n++] = RCM_OPEN;
        } else {
            if ((h->kind == UI_RC_H_SONG || h->kind == UI_RC_H_EDIT) && h->idx < ui_rc_nsong)
                s = &ui_rc_song[h->idx];
            else if (h->kind == UI_RC_H_OLD && h->idx < ui_rc_nold)
                s = &ui_rc_old[h->idx];
            else
                continue;
            ui_rcm_path[0] = 0;
            if (s->path && (strstr(s->path, "://") || !access(s->path, R_OK))) {
                av_strlcpy(ui_rcm_path, s->path, sizeof(ui_rcm_path));
                ui_rcm_act[n++] = RCM_PLAY;
                ui_rcm_act[n++] = RCM_NEXT;
                ui_rcm_act[n++] = RCM_ADD;
                ui_rcm_act[n++] = RCM_LIST;
            }
            if (h->kind != UI_RC_H_OLD) {
                ui_rcm_act[n++] = RCM_EDIT;
                ui_rcm_artist = -1;
                for (k = 0; k < (s->other ? ui_rc_nch : ui_rc_nart) && ui_rcm_artist < 0; k++)
                    if (ui_rc_has(s, (s->other ? ui_rc_ch : ui_rc_art)[k].key, 1))
                        ui_rcm_artist = k;
                if (ui_rcm_artist >= 0 && ui_rc_art_open < 0)
                    ui_rcm_act[n++] = RCM_ARTIST;
            }
            if (ui_rcm_path[0]) {
                if (!strstr(ui_rcm_path, "://"))
                    ui_rcm_act[n++] = RCM_FILES;
                ui_rcm_act[n++] = RCM_COPY;
            }
        }
        if (!n)
            return 0;
        ui_rcm_kind = h->kind;
        ui_rcm_idx = h->idx;
        ui_rcm_n = n;
        ui_rcm_x = x;
        ui_rcm_y = y;
        ui_rcm_open = 1;
        return 1;
    }
    return 0;
}

/* while a menu is open it has the mouse, the wheel and Esc */
static int ui_rcm_event(VideoState *is, const SDL_Event *e)
{
    if (e->type == SDL_KEYDOWN) {
        if (e->key.keysym.sym == SDLK_ESCAPE)
            ui_rcm_open = 0;
    } else if (e->type == SDL_MOUSEBUTTONDOWN) {
        int hit = ui_rcm_hit(e->button.x, e->button.y);

        if (e->button.button == SDL_BUTTON_LEFT && hit >= 0)
            ui_rcm_do(is, ui_rcm_act[hit]);
        else if (e->button.button != SDL_BUTTON_RIGHT || !ui_rcm_at(e->button.x, e->button.y))
            ui_rcm_open = 0;
        ui_rc_nhit = 0;
    } else if (e->type != SDL_MOUSEWHEEL && e->type != SDL_MOUSEMOTION && e->type != SDL_MOUSEBUTTONUP &&
               e->type != SDL_KEYUP && e->type != SDL_TEXTINPUT)
        return 0;
    if (is)
        is->force_refresh = 1;
    return 1;
}

static int ui_rc_event(VideoState *is, const SDL_Event *e)      /* 1 = ReCap took it */
{""")
edit("""    else if (ui_mx_until)                       /* v110m */
        return ui_mx_event(is, e);""", """    else if (ui_apl_open)                       /* v110n: the playlist chooser is on top */
        return 0;
    else if (ui_mx_until)
        return ui_mx_event(is, e);
    else if (ui_rcm_open)
        return ui_rcm_event(is, e);""")
edit("""        for (i = 0; e->button.button == SDL_BUTTON_RIGHT && i < ui_rc_nhit; i++)      /* v108f */
            if ((ui_rc_hit[i].kind == UI_RC_H_SONG || ui_rc_hit[i].kind == UI_RC_H_EDIT) &&
                SDL_PointInRect(&pt, &ui_rc_hit[i].r) && SDL_PointInRect(&pt, &ui_rc_body)) {
                ui_rc_ed_open(ui_rc_hit[i].idx);
                break;
            }
""", """        if (e->button.button == SDL_BUTTON_RIGHT)   /* v110n */
            ui_rcm_at(pt.x, pt.y);
""")

bad = [(i, src.count(o), o[:70]) for i, (o, _) in enumerate(EDITS, 1) if src.count(o) != 1]
if bad:
    for b in bad:
        print("edit %d: found %d times: %r" % b)
    sys.exit("nothing was changed")
for old, new in EDITS:
    src = src.replace(old, new, 1)
open(PATH, "w", encoding="utf-8").write(src)
print("v110n applied: %d edits" % len(EDITS))
