#!/usr/bin/env python3
# v108b: ReCap icon at the top right, two-line songs, Recently played, artist cards and artist pages (needs v108a)
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
if "UI_RC_RECENT" in s:
    sys.exit("Already applied")
if "ui_rc_draw" not in s:
    sys.exit("Apply v108a first, nothing written")
n = 0
def edit(old, new, end=None):          # end: replace everything from old up to (not including) end
    global s, n
    n += 1
    if s.count(old) != 1 or (end and s.count(end) != 1):
        sys.exit("edit %d failed, nothing written: %r" % (n, old[:60]))
    if end:
        a, b = s.index(old), s.index(end)
        s = s[:a] + new + s[b:]
    else:
        s = s.replace(old, new)
    print("ok:", n)

# ----- data: what a song keeps -----
edit("typedef struct { char key[256], name[256]; int plays; double secs; } UiRcTop;", r'''typedef struct {
    char key[256], name[256];
    char by[192];                       /* songs: the artists, as shown */
    char main[192], all[640];           /* songs: ";key;key;" of the main artists, and of everyone */
    char *path;                         /* songs: the file played last */
    int64_t last;
    int plays, video;
    double secs;
} UiRcTop;''')

edit("static void ui_rc_add(UiRcTop *t, int *cnt, const char *name, double secs)\n{\n    char key[256];\n    int i, k = 0;\n\n", r'''static void ui_rc_key(char key[256], const char *name)
{
    int i, k = 0;

''')
edit("""            key[k++] = av_tolower(name[i]);
    key[k] = 0;
    if (!k)
        return;
""", """            key[k++] = av_tolower(name[i]);
    key[k] = 0;
}

static int ui_rc_add(UiRcTop *t, int *cnt, const char *name, double secs, int64_t when)     /* the entry's place, or -1 */
{
    char key[256];
    int i;

    ui_rc_key(key, name);
    if (!key[0])
        return -1;
""")
edit("""        if (i == UI_RC_MAX)
            return;
""", """        if (i == UI_RC_MAX)
            return -1;
""")
edit("""    t[i].plays++;
    t[i].secs += secs;
}
""", """    t[i].plays++;
    t[i].secs += secs;
    t[i].last = FFMAX(t[i].last, when);
    return i;
}

/* remember on a song what is needed to show and play it */
static void ui_rc_song_info(int i, const char *title, const char *by, const char *path, int video, int64_t when)
{
    UiRcTop *t = &ui_rc_song[i];

    snprintf(t->name, sizeof(t->name), "%s", title);
    snprintf(t->by, sizeof(t->by), "%s", by);
    if (!t->path || when >= t->last) {
        av_free(t->path);
        t->path = av_strdup(path);
        t->video = video;
    }
}

static void ui_rc_song_artist(int i, const char *name, int is_main)
{
    UiRcTop *t = &ui_rc_song[i];
    char key[256], one[260];

    ui_rc_key(key, name);
    snprintf(one, sizeof(one), ";%s;", key);
    if (!strstr(t->all, one))
        av_strlcatf(t->all, sizeof(t->all), "%s", one);
    if (is_main && !strstr(t->main, one))
        av_strlcatf(t->main, sizeof(t->main), "%s", one);
}
""")

# ----- counting -----
edit("    int video = !strcmp(c[8], \"video\"), music;\n", "    int video = !strcmp(c[8], \"video\"), music, si, nmain = 1;\n    int64_t when = atoll(c[0]);\n")
edit("""        ui_rc_add(ui_rc_song, &ui_rc_nsong, title, secs);
        return;
""", """        if ((si = ui_rc_add(ui_rc_song, &ui_rc_nsong, title, secs, when)) >= 0)
            ui_rc_song_info(si, title, c[3][0] ? c[3] : "No channel", c[1], video, when);
        return;
""")
edit("    p = names + strcspn(names, \";\");\n    {\n        char song[600];\n", r'''    p = names + strcspn(names, ";");
    for (dash = p; !strncmp(dash, ";;", 2); ) {     /* "A x B": count the main artists */
        dash += strspn(dash, ";");
        if (!*dash)
            break;
        nmain++;
        dash += strcspn(dash, ";");
    }
    {
        char song[600], by[192] = "";
''', end="    if (feat[0])\n        av_strlcatf(names")
edit("    if (feat[0])\n        av_strlcatf(names", r'''        snprintf(song, sizeof(song), "%s  %.*s", ui_rc_trim(title), (int)(p - names), names);
        si = ui_rc_add(ui_rc_song, &ui_rc_nsong, song, secs, when);
        av_strlcpy(by, names, FFMIN(sizeof(by), (size_t)(p - names) + 1));
        if (si >= 0)
            ui_rc_song_info(si, title, ui_rc_trim(by), c[1], video, when);
    }
    if (feat[0])
        av_strlcatf(names''')
edit("""                ui_rc_add(ui_rc_art, &ui_rc_nart, p, secs);
""", """                if (av_strcasecmp(p, "Unknown artist")) {       /* not an artist */
                    ui_rc_add(ui_rc_art, &ui_rc_nart, p, secs, when);
                    if (si >= 0)
                        ui_rc_song_artist(si, p, nmain > 0);
                }
                nmain--;
""")
edit("    return x->plays != y->plays ? y->plays - x->plays : (y->secs > x->secs) - (y->secs < x->secs);",
     "    if (x->plays != y->plays)\n        return y->plays - x->plays;\n    if (x->secs != y->secs)\n        return y->secs > x->secs ? 1 : -1;\n    return (y->last > x->last) - (y->last < x->last);")

# ----- load and draw -----
NEW = r'''#define UI_RC_RECENT 16
#define UI_RC_TILE   96                 /* a Recently played tile */
#define UI_RC_GAP    16
#define UI_RC_LINE   46                 /* a two-line song row */
#define UI_RC_CARDW  200
#define UI_RC_CARDH  118
#define UI_RC_CARDS  6                  /* artist cards before "See all" */
#define UI_RC_HEAD   92                 /* title and the period row: they do not scroll */
#define UI_RC_HITS   4400
enum { UI_RC_H_CLOSE, UI_RC_H_BACK, UI_RC_H_PER, UI_RC_H_ALL, UI_RC_H_SONG, UI_RC_H_ART, UI_RC_H_MORE };
typedef struct { SDL_Rect r; int kind, idx; } UiRcHit;
static UiRcHit ui_rc_hit[UI_RC_HITS];
static double ui_rc_nud[UI_RC_HITS];
static int ui_rc_nhit, ui_rc_scroll, ui_rc_max, ui_rc_side, ui_rc_side_max, ui_rc_more, ui_rc_art_open = -1;
static int ui_rc_recent[UI_RC_RECENT], ui_rc_nrecent;
static SDL_Rect ui_rc_body, ui_rc_rrow;
static double ui_rc_dt;

static void ui_tab_card(const SDL_Rect *t);
static void ui_panel_toggle(int theme);

static void ui_rc_load(void)
{
    static const int days[4] = { 7, 30, 365, 0 };
    int64_t from = days[ui_rc_per] ? av_gettime() / 1000000 - days[ui_rc_per] * 86400LL : 0;
    char name[PATH_MAX + 64], line[PATH_MAX + 1200];
    int i, j, k;
    FILE *f;

    for (i = 0; i < ui_rc_nsong; i++)
        av_freep(&ui_rc_song[i].path);
    ui_rc_nsong = ui_rc_nart = ui_rc_plays = ui_rc_nrecent = 0;
    ui_rc_secs = 0;
    ui_rc_scroll = ui_rc_side = 0;
    ui_rc_art_open = -1;
    ui_rc_file(name, sizeof(name));
    if (!(f = fopen(name, "r")))
        return;
    while (fgets(line, sizeof(line), f)) {
        char *c[10], *p = line;

        for (c[0] = p, k = 0; k < 9 && (p = strchr(p, '\t')); c[++k] = p)
            *p++ = 0;
        if (k == 9 && atoll(c[0]) >= from)
            ui_rc_count(c);
    }
    fclose(f);
    qsort(ui_rc_song, ui_rc_nsong, sizeof(UiRcTop), ui_rc_cmp);
    qsort(ui_rc_art, ui_rc_nart, sizeof(UiRcTop), ui_rc_cmp);
    for (i = 0; i < ui_rc_nsong; i++) {         /* the newest songs, each once */
        for (j = 0; j < ui_rc_nrecent && ui_rc_song[ui_rc_recent[j]].last >= ui_rc_song[i].last; j++);
        if (j == UI_RC_RECENT)
            continue;
        ui_rc_nrecent = FFMIN(ui_rc_nrecent + 1, UI_RC_RECENT);
        for (k = ui_rc_nrecent - 1; k > j; k--)
            ui_rc_recent[k] = ui_rc_recent[k - 1];
        ui_rc_recent[j] = i;
    }
}

/* register something to click; returns how far it is nudged under the mouse */
static int ui_rc_spot(int x, int y, int w, int h, int kind, int idx, int *hot)
{
    SDL_Point pt;
    int i = ui_rc_nhit;

    *hot = 0;
    if (i >= UI_RC_HITS)
        return 0;
    ui_rc_hit[i].r = (SDL_Rect){ x, y, w, h };
    ui_rc_hit[i].kind = kind;
    ui_rc_hit[i].idx = idx;
    ui_rc_nhit++;
    SDL_GetMouseState(&pt.x, &pt.y);
    *hot = SDL_PointInRect(&pt, &ui_rc_hit[i].r) &&
           (kind <= UI_RC_H_ALL || SDL_PointInRect(&pt, &ui_rc_body));
    return ui_nudge(&ui_rc_nud[i], *hot, ui_rc_dt);
}

static void ui_rc_text(int x, int cy, const char *s, int px, int max_w, int a)
{
    char t[320];

    av_strlcpy(t, s, sizeof(t));
    ui_fit_text(t, px, max_w);
    ui_label(x, cy, t, px, 245, 245, 245, a);
}

static void ui_rc_word(int x, int y, const char *s, int on, int kind, int idx)
{
    int hot, w = ui_text_width(s, 16), nud = ui_rc_spot(x, y - 14, w, 28, kind, idx, &hot);

    ui_label(x + nud / 2, y, s, 16, 245, 245, 245, on || hot ? 255 : 120);
}

/* no cover saved yet: a coloured tile with the icon */
static void ui_rc_tile(int x, int y, int size, const UiRcTop *s)
{
    static const Uint8 col[6][3] = { { 150, 60, 100 }, { 70, 90, 160 }, { 50, 120, 110 }, { 150, 100, 50 }, { 100, 70, 150 }, { 130, 60, 60 } };
    SDL_Rect r = { x, y, size, size };
    unsigned h = 0;
    int i, ic = size / 2;

    for (i = 0; s->key[i]; i++)
        h = h * 31 + (unsigned char)s->key[i];
    h %= 6;
    SDL_SetRenderDrawColor(renderer, col[h][0], col[h][1], col[h][2], 220);
    ui_tab_card(&r);
    ui_icon(s->video ? UI_IC_VIDEO : UI_IC_MUSIC, x + (size - ic) / 2, y + size / 2, ic, 245, 245, 245, 220);
}

static void ui_rc_row(int x, int y, int w, int rank, int si, int featured)
{
    const UiRcTop *s = &ui_rc_song[si];
    char t[320];
    int hot, nud, cy = y + UI_RC_LINE / 2;

    if (y + UI_RC_LINE < ui_rc_body.y || y > ui_rc_body.y + ui_rc_body.h)
        return;
    nud = ui_rc_spot(x, y, w, UI_RC_LINE, UI_RC_H_SONG, si, &hot);
    snprintf(t, sizeof(t), "%d", rank);
    ui_label(x + nud, cy, t, 14, 245, 245, 245, 140);
    ui_rc_tile(x + 30 + nud, cy - 18, 36, s);
    ui_rc_text(x + 78 + nud, cy - 9, s->name, 15, w - 140, hot ? 255 : 235);
    snprintf(t, sizeof(t), "%s%s", featured ? "Featured  \xc2\xb7  " : "", s->by);
    ui_rc_text(x + 78 + nud, cy + 10, t, 13, w - 140, 140);
    snprintf(t, sizeof(t), "%d", s->plays);
    ui_label(x + w - ui_text_width(t, 15), cy, t, 15, 245, 245, 245, 150);
}

static int ui_rc_has(const UiRcTop *song, const char *art_key, int main_only)
{
    char one[260];

    snprintf(one, sizeof(one), ";%.255s;", art_key);
    return strstr(main_only ? song->main : song->all, one) != NULL;
}

static void ui_rc_card(int x, int y, int w, int ai)
{
    const UiRcTop *a = &ui_rc_art[ai];
    SDL_Rect r = { x, y, w, UI_RC_CARDH };
    char t[64];
    int i, hot, nud, songs = 0;

    if (y + UI_RC_CARDH < ui_rc_body.y || y > ui_rc_body.y + ui_rc_body.h)
        return;
    nud = ui_rc_spot(x, y, w, UI_RC_CARDH, UI_RC_H_ART, ai, &hot);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 24);
    ui_tab_card(&r);
    ui_rc_text(x + 12 + nud, y + 20, a->name, 16, w - 24, hot ? 255 : 235);
    for (i = 0; i < ui_rc_nsong; i++)
        if (ui_rc_has(&ui_rc_song[i], a->key, 0)) {
            if (songs < 3)
                ui_rc_tile(x + 12 + nud + songs * 46, y + 38, 40, &ui_rc_song[i]);
            songs++;
        }
    if (songs > 3) {
        snprintf(t, sizeof(t), "+%d", songs - 3);
        ui_label(x + 12 + nud + 3 * 46, y + 58, t, 14, 245, 245, 245, 170);
    }
    snprintf(t, sizeof(t), "%d %s", a->plays, a->plays == 1 ? "play" : "plays");
    ui_label(x + 12 + nud, y + UI_RC_CARDH - 18, t, 13, 245, 245, 245, 140);
}

static void ui_rc_draw(int ww, int wh)
{
    static const char *const per[4] = { "Week", "Month", "Year", "All time" };
    static int64_t last = 0;
    SDL_Rect r = { 6, UI_RC_TOP, ww - 12, wh - UI_RC_TOP - 6 };
    int i, x = r.x + UI_RC_PAD, y = r.y + 28, w = r.w - 2 * UI_RC_PAD, top, hot, nud;
    int64_t now = av_gettime_relative();
    char t[400];

    ui_rc_nhit = 0;
    if (!ui_rc_on)
        return;
    ui_rc_dt = FFMIN((now - last) / 1000000.0, 0.05);
    last = now;
    ui_ink_dark = 0;
    ui_glass(&r, 28);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_rc_body = (SDL_Rect){ r.x, r.y + UI_RC_HEAD, r.w, FFMAX(r.h - UI_RC_HEAD - 8, 1) };
    ui_label(x, y, "ReCap", 30, 245, 245, 245, 255);
    if (ui_rc_art_open >= 0)
        ui_rc_word(r.x + r.w - UI_RC_PAD - 110, y, "Back", 1, UI_RC_H_BACK, 0);
    ui_rc_word(r.x + r.w - UI_RC_PAD - 44, y, "Close", 1, UI_RC_H_CLOSE, 0);
    for (i = 0, y += 40; i < 4; i++) {
        ui_rc_word(x, y, per[i], i == ui_rc_per, UI_RC_H_PER, i);
        x += ui_text_width(per[i], 16) + 22;
    }
    ui_rc_word(x + 12, y, ui_rc_all ? "Everything" : "Music only", 1, UI_RC_H_ALL, 0);
    x = r.x + UI_RC_PAD;

    SDL_RenderSetClipRect(renderer, &ui_rc_body);
    top = y = ui_rc_body.y - ui_rc_scroll - (int)lround(ui_rb_get(UI_RB_RC));
    ui_rc_rrow = (SDL_Rect){ 0, 0, 0, 0 };
    if (!ui_rc_plays) {
        ui_label(x, y + 30, "Nothing counted in this period yet.", 16, 245, 245, 245, 170);
    } else if (ui_rc_art_open >= 0 && ui_rc_art_open < ui_rc_nart) {    /* one artist: every song */
        const UiRcTop *a = &ui_rc_art[ui_rc_art_open];
        int rank = 0;

        ui_rc_text(x, y + 22, a->name, 24, w, 255);
        snprintf(t, sizeof(t), "%d %s", a->plays, a->plays == 1 ? "play" : "plays");
        ui_label(x, y + 48, t, 14, 245, 245, 245, 150);
        for (i = 0, y += 66; i < ui_rc_nsong; i++)
            if (ui_rc_has(&ui_rc_song[i], a->key, 0)) {
                ui_rc_row(x, y, w, ++rank, i, !ui_rc_has(&ui_rc_song[i], a->key, 1));
                y += UI_RC_LINE;
            }
    } else {
        int cols = FFMAX((w + UI_RC_GAP) / (UI_RC_CARDW + UI_RC_GAP), 1), cardw = (w - (cols - 1) * UI_RC_GAP) / cols;
        int shown = ui_rc_more ? ui_rc_nart : FFMIN(ui_rc_nart, UI_RC_CARDS);

        snprintf(t, sizeof(t), "%d plays   %.1f hours   %d %s   %d artists", ui_rc_plays, ui_rc_secs / 3600.0,
                 ui_rc_nsong, ui_rc_all ? "titles" : "songs", ui_rc_nart);
        ui_rc_text(x, y + 20, t, 20, w, 255);
        y += 56;
        ui_label(x, y, "Recently played", 18, 245, 245, 245, 255);
        y += 18;
        ui_rc_rrow = (SDL_Rect){ x, y, w, UI_RC_TILE + 46 };
        ui_rc_side_max = FFMAX(ui_rc_nrecent * (UI_RC_TILE + UI_RC_GAP) - UI_RC_GAP - w, 0);
        ui_rc_side = av_clip(ui_rc_side, 0, ui_rc_side_max);
        for (i = 0; i < ui_rc_nrecent; i++) {
            const UiRcTop *s = &ui_rc_song[ui_rc_recent[i]];
            int tx = x + i * (UI_RC_TILE + UI_RC_GAP) - ui_rc_side;

            if (tx + UI_RC_TILE < ui_rc_body.x || tx > ui_rc_body.x + ui_rc_body.w)
                continue;
            nud = ui_rc_spot(tx, y, UI_RC_TILE, UI_RC_TILE + 40, UI_RC_H_SONG, ui_rc_recent[i], &hot);
            ui_rc_tile(tx, y - nud / 2, UI_RC_TILE, s);
            ui_rc_text(tx, y + UI_RC_TILE + 14, s->name, 13, UI_RC_TILE, hot ? 255 : 230);
            ui_rc_text(tx, y + UI_RC_TILE + 31, s->by, 12, UI_RC_TILE, 140);
        }
        y += UI_RC_TILE + 70;
        if (ui_rc_nart) {
            ui_label(x, y, "Your artists", 18, 245, 245, 245, 255);
            if (ui_rc_nart > UI_RC_CARDS)
                ui_rc_word(x + w - 70, y, ui_rc_more ? "Show less" : "See all", 0, UI_RC_H_MORE, 0);
            y += 20;
            for (i = 0; i < shown; i++)
                ui_rc_card(x + (i % cols) * (cardw + UI_RC_GAP), y + (i / cols) * (UI_RC_CARDH + UI_RC_GAP), cardw, i);
            y += ((shown + cols - 1) / cols) * (UI_RC_CARDH + UI_RC_GAP) + 22;
        }
        ui_label(x, y, ui_rc_all ? "Most played and watched" : "Top songs", 18, 245, 245, 245, 255);
        for (i = 0, y += 20; i < ui_rc_nsong && i < UI_RC_N; i++, y += UI_RC_LINE)
            ui_rc_row(x, y, w, i + 1, i, 0);
    }
    ui_rc_max = FFMAX(y - top + 20 - ui_rc_body.h, 0);
    ui_rc_scroll = av_clip(ui_rc_scroll, 0, ui_rc_max);
    SDL_RenderSetClipRect(renderer, NULL);
}

static void ui_rc_toggle(void)
{
    if (!ui_rc_on && ui_pk_open)
        return;
    ui_rc_on = !ui_rc_on;
    if (ui_rc_on) {
        if (ui_prefs_open)
            ui_panel_toggle(ui_theme_mode);
        ui_menu_open = ui_q_open = ui_info_open = 0;
        SDL_ShowCursor(1);
        cursor_hidden = 0;
        ui_rc_more = 0;
        ui_rc_flush_due();
        ui_rc_load();
    }
}

/* tap a song: play it, adding it to the queue if it is not there */
static void ui_rc_play(VideoState *is, const char *path)
{
    char want[PATH_MAX + 1], have[PATH_MAX + 1];
    int i, pass;

    if (!path || (!strstr(path, "://") && access(path, R_OK)))
        return;
    if (!realpath(path, want))
        av_strlcpy(want, path, sizeof(want));
    for (pass = 0; pass < 2; pass++) {
        for (i = 0; i < q_count; i++)
            if (!strcmp(want, realpath(q_items[i], have) ? have : q_items[i])) {
                q_forced = i;
                ui_end_current(is);             /* idle: the idle loop sees q_forced */
                ui_rc_on = 0;
                return;
            }
        queue_add_path(path);
    }
}

static int ui_rc_event(VideoState *is, const SDL_Event *e)      /* 1 = ReCap took it */
{
    int i;

    if (e->type == SDL_KEYDOWN && e->key.keysym.sym == SDLK_r && (e->key.keysym.mod & KMOD_CTRL))
        ui_rc_toggle();
    else if (!ui_rc_on)
        return 0;
    else if (e->type == SDL_KEYDOWN && e->key.keysym.sym == SDLK_ESCAPE) {
        if (ui_rc_art_open >= 0)
            ui_rc_art_open = -1, ui_rc_scroll = 0;
        else
            ui_rc_on = 0;
    } else if ((e->type == SDL_MOUSEBUTTONDOWN || e->type == SDL_MOUSEBUTTONUP) && e->button.y < UI_RC_TOP) {
        return 0;                               /* the title bar and the tabs keep working */
    } else if (e->type == SDL_MOUSEMOTION && e->motion.y < UI_RC_TOP) {
        return 0;
    } else if (e->type == SDL_MOUSEWHEEL) {
        SDL_Point pt;
        int side = e->wheel.x, down = -e->wheel.y;

        SDL_GetMouseState(&pt.x, &pt.y);
        if ((SDL_GetModState() & KMOD_SHIFT) && SDL_PointInRect(&pt, &ui_rc_rrow))
            side = down, down = 0;
        if (side && SDL_PointInRect(&pt, &ui_rc_rrow))
            ui_rc_side = av_clip(ui_rc_side + side * 48, 0, ui_rc_side_max);
        else if (down)
            ui_rc_scroll = lround(ui_rb_scroll(UI_RB_RC, ui_rc_scroll, down * 48.0, ui_rc_max));
    } else if (e->type == SDL_MOUSEBUTTONDOWN) {
        SDL_Point pt = { e->button.x, e->button.y };

        for (i = 0; e->button.button == SDL_BUTTON_LEFT && i < ui_rc_nhit; i++) {
            const UiRcHit *h = &ui_rc_hit[i];

            if (!SDL_PointInRect(&pt, &h->r) || (h->kind > UI_RC_H_ALL && !SDL_PointInRect(&pt, &ui_rc_body)))
                continue;
            if (h->kind == UI_RC_H_CLOSE)
                ui_rc_on = 0;
            else if (h->kind == UI_RC_H_BACK)
                ui_rc_art_open = -1, ui_rc_scroll = 0;
            else if (h->kind == UI_RC_H_PER)
                ui_rc_per = h->idx, ui_rc_load();
            else if (h->kind == UI_RC_H_ALL)
                ui_rc_all ^= 1, ui_rc_load();
            else if (h->kind == UI_RC_H_ART)
                ui_rc_art_open = h->idx, ui_rc_scroll = 0;
            else if (h->kind == UI_RC_H_MORE)
                ui_rc_more ^= 1;
            else if (h->idx < ui_rc_nsong)
                ui_rc_play(is, ui_rc_song[h->idx].path);
            ui_rc_nhit = 0;                     /* the old places are gone until the next draw */
            break;
        }
    } else if (e->type != SDL_KEYDOWN && e->type != SDL_KEYUP && e->type != SDL_TEXTINPUT && e->type != SDL_MOUSEBUTTONUP &&
               e->type != SDL_MOUSEMOTION)
        return 0;                               /* window, quit and our own events go on */
    if (is)
        is->force_refresh = 1;
    return 1;
}

'''
edit("static void ui_rc_load(void)\n{", NEW, end="static void refresh_loop_wait_event(VideoState *is, SDL_Event *event) {\n")
edit("static SDL_Rect ui_rc_tab[6];           /* 4 periods, the filter, close */\n", "")
edit("static void ui_rc_draw(int ww, int wh);\nstatic int ui_rc_on;\n", "static void ui_rc_draw(int ww, int wh);\nstatic void ui_rc_toggle(void);\nstatic int ui_rc_on;\n")
edit("UI_RB_Q, UI_RB_TV, UI_RB_N };", "UI_RB_Q, UI_RB_TV, UI_RB_RC, UI_RB_N };")
edit("if (!cursor_hidden && !ui_hover && !ui_drag && !ui_menu_open && !ui_prefs_open &&", "if (!cursor_hidden && !ui_hover && !ui_drag && !ui_menu_open && !ui_rc_on && !ui_prefs_open &&")
# the idle screen listens too
edit("            if (ev.type != SDL_QUIT && ui_tx_event(NULL, &ev))      /* v103o: the text boxes */\n",
     "            if (ev.type != SDL_QUIT && ui_rc_event(NULL, &ev))      /* v108b */\n                continue;\n            if (ev.type != SDL_QUIT && ui_tx_event(NULL, &ev))      /* v103o: the text boxes */\n")

# ----- the icon and the title bar button (left of Theme) -----
edit("       UI_IC_AB_A, UI_IC_AB_B, UI_IC_CAMERA,                  /* v105b */\n",
     "       UI_IC_AB_A, UI_IC_AB_B, UI_IC_CAMERA,                  /* v105b */\n       UI_IC_RECAP,                             /* v108b */\n")
edit("    case UI_IC_THEME:                           /* v103: a palette", """    case UI_IC_RECAP:                           /* v108b: three bars on a base line */
        ic_seg(6.5f, 16, 6.5f, 12);
        ic_seg(12, 16, 12, 5);
        ic_seg(17.5f, 16, 17.5f, 9);
        ic_seg(4, 20, 20, 20);
        break;
    case UI_IC_THEME:                           /* v103: a palette""")
edit("    return cfg_tabs ? 3 : 4;                     /* v103: with the Theme button */", "    return cfg_tabs ? 4 : 5;                     /* v103: with the Theme button; v108b: and ReCap */")
edit("    int x1 = w - UI_TB_PAD - 3 * UI_TB_BTN - 64;", "    int x1 = w - UI_TB_PAD - 4 * UI_TB_BTN - 64;")
edit("    {                                           /* v103: 5 = Theme, left of the gear */\n        int tx = w - UI_TB_PAD - ui_tb_nbtn() * UI_TB_BTN;\n",
     "    {                                           /* v103: 5 = Theme, left of the gear; v108b: 6 = ReCap, left of Theme */\n        int tx = w - UI_TB_PAD - (ui_tb_nbtn() - 1) * UI_TB_BTN;\n\n        if (x >= tx - UI_TB_BTN && x < tx)\n            return 6;\n")
edit("ui_tb_hover == 5 ? cx2 - (ui_tb_nbtn() - 1) * UI_TB_BTN :",
     "ui_tb_hover == 6 ? cx2 - (ui_tb_nbtn() - 1) * UI_TB_BTN : ui_tb_hover == 5 ? cx2 - (ui_tb_nbtn() - 2) * UI_TB_BTN :")
edit("ui_tb_hover >= 1 && ui_tb_hover <= 5)", "ui_tb_hover >= 1 && ui_tb_hover <= 6)")
edit("ui_tb_hover == 4 ? \"Preferences\" : \"Theme\");", "ui_tb_hover == 4 ? \"Preferences\" : ui_tb_hover == 6 ? \"ReCap\" : \"Theme\");")
edit("    ui_icon(UI_IC_THEME, cx2 - (ui_tb_nbtn() - 1) * UI_TB_BTN - 8 +",
     "    ui_icon(UI_IC_RECAP, cx2 - (ui_tb_nbtn() - 1) * UI_TB_BTN - 8 + ui_bnudge(UI_BN_TB + 6, ui_tb_hover == 6), cy, 16, 245, 245, 245,\n            (ui_tb_hover == 6 || ui_rc_on) ? 255 : 200);\n    ui_icon(UI_IC_THEME, cx2 - (ui_tb_nbtn() - 2) * UI_TB_BTN - 8 +")
edit("w - 2 * (UI_TB_PAD + 3 * UI_TB_BTN + 16)", "w - 2 * (UI_TB_PAD + 4 * UI_TB_BTN + 16)")
edit("    if (y >= UI_TB_EDGE && y < UI_TB_H)\n        hover = ui_tb_hover_at(w, x);\n    tk = ui_tabs_hit(w, x, y, &ti);",
     "    if (y >= UI_TB_EDGE && y < UI_TB_H)\n        hover = ui_tb_hover_at(w, x);\n    tk = ui_tabs_hit(w, x, y, &ti);\n    if (ev->type == SDL_MOUSEBUTTONDOWN && ev->button.button == SDL_BUTTON_LEFT && (tk || (hover && hover != 6)))\n        ui_rc_on = 0;                           /* v108b: another button or tab leaves ReCap */")
edit("    } else if (hover == 5) {\n", "    } else if (hover == 6) {\n        ui_rc_toggle();                         /* v108b */\n        if (is)\n            is->force_refresh = 1;\n    } else if (hover == 5) {\n")

# the idle menu stays under ReCap, and the glass is blurred behind it
edit("ui_pk_open || ui_glass_wanted()))\n", "ui_pk_open || ui_rc_on || ui_glass_wanted()))\n")
edit("    ui_menu_stream = is;\n    ui_menu_draw();\n    ui_ink_dark = 0;                            /* the glass is smoked",
     "    ui_menu_stream = is;\n    if (!ui_rc_on)                              /* v108b */\n        ui_menu_draw();\n    ui_ink_dark = 0;                            /* the glass is smoked")

open(P, "w", encoding="utf-8").write(s)
print("Done:", n, "edits")
