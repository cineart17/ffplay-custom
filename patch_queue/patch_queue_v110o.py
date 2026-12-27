#!/usr/bin/env python3
"""v110o: artist pages show the top 10 and then the artist's music videos and songs from the home folder; right-click on
the thumbnails of an artist's card; Save as playlist in ReCap. Applies on top of v110n. Run inside ~/build/ffmpeg-6.1.1."""
import sys

PATH = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
if "ui_al_thread" in src:
    sys.exit("v110o (artist library) is already applied")
if "ui_rcm_open" not in src:
    sys.exit("apply v110n first; nothing was changed")
EDITS = []

def edit(old, new):
    EDITS.append((old, new))

# new hit kinds: Save as playlist (header), a tile of the library rows (body)
edit("enum { UI_RC_H_CLOSE, UI_RC_H_BACK, UI_RC_H_PER, UI_RC_H_MIX, UI_RC_H_ALL,",
     "enum { UI_RC_H_CLOSE, UI_RC_H_BACK, UI_RC_H_PER, UI_RC_H_MIX, UI_RC_H_SAVEPL, UI_RC_H_ALL,")
edit("UI_RC_H_OLD, UI_RC_H_POP,\n", "UI_RC_H_OLD, UI_RC_H_POP, UI_RC_H_LIB,\n")

# ---- the library of the artist page
edit("""/* an artist's card, or a channel's (ch) */""", r"""/* v110o: every song and video of the home folder, for the artist pages. Music and Videos are read first, so their files win
   when the same one is found again elsewhere. Hidden folders and program folders are left out. */
#define UI_AL_MAX   30000
#define UI_AL_SHOW  200                 /* tiles in one row */
typedef struct { char *path, *hay, *same, *name; int video; } UiAl;
typedef struct { UiAl *p; int n, cap; } UiAlList;
static UiAlList ui_al;                  /* what the pages read (under ui_al_mu) */
static SDL_mutex *ui_al_mu;
static volatile int ui_al_state, ui_al_gen;     /* state: 1 = reading */
static int64_t ui_al_at;
static int ui_al_m[2][UI_AL_SHOW], ui_al_nm[2], ui_al_side[2], ui_al_smax[2];    /* 0 = videos, 1 = songs */
static SDL_Rect ui_al_row[2];
static char ui_al_for[258];

/* lower case, and every run of punctuation is one space; a space at both ends */
static char *ui_al_norm(const char *s)
{
    char *o = av_malloc(strlen(s) + 3), *d = o;

    if (!o)
        return NULL;
    *d++ = ' ';
    for (; *s; s++) {
        unsigned char c = *s;

        if (c >= 128 || av_isdigit(c) || (c | 32) - 'a' < 26u)
            *d++ = av_tolower(c);
        else if (d[-1] != ' ')
            *d++ = ' ';
    }
    if (d[-1] != ' ')
        *d++ = ' ';
    *d = 0;
    return o;
}

static void ui_al_add(UiAlList *l, const char *path, const char *rel, int video)
{
    AVFormatContext *ic = NULL;
    const AVDictionaryEntry *a = NULL, *aa = NULL, *t = NULL;
    const char *base = strrchr(path, '/') ? strrchr(path, '/') + 1 : path;
    char stem[256], hay[1200], *dot;
    UiAl e;

    if (l->n >= UI_AL_MAX)
        return;
    if (l->n >= l->cap) {
        int nc = l->cap ? l->cap * 2 : 512;
        UiAl *g = av_realloc_array(l->p, nc, sizeof(*g));

        if (!g)
            return;
        l->p = g;
        l->cap = nc;
    }
    if (!avformat_open_input(&ic, path, NULL, NULL)) {
        a = av_dict_get(ic->metadata, "artist", NULL, 0);
        aa = av_dict_get(ic->metadata, "album_artist", NULL, 0);
        t = av_dict_get(ic->metadata, "title", NULL, 0);
    }
    av_strlcpy(stem, base, sizeof(stem));
    if ((dot = strrchr(stem, '.')))
        *dot = 0;
    if (a || aa)        /* the tags say who it is; without them, the name and the folders do */
        snprintf(hay, sizeof(hay), "%s ; %s ; %s", a ? a->value : "", aa ? aa->value : "", t ? t->value : stem);
    else
        av_strlcpy(hay, rel, sizeof(hay));
    e.path = av_strdup(path);
    e.hay = ui_al_norm(hay);
    e.name = av_strdup(t && t->value[0] ? t->value : stem);
    e.same = e.name ? ui_al_norm(e.name) : NULL;
    e.video = video;
    avformat_close_input(&ic);
    if (e.path && e.hay && e.name && e.same)
        l->p[l->n++] = e;
}

static void ui_al_dir(UiAlList *l, const char *dir, size_t home, const char skip[2][1024], int depth, int *visits)
{
    DIR *d = depth > 6 ? NULL : opendir(dir);
    struct dirent *e;
    char path[1024];
    struct stat st;

    if (!d)
        return;
    while ((*visits)-- > 0 && (e = readdir(d))) {
        const char *dot;
        int k, row;

        if (e->d_name[0] == '.')
            continue;
        snprintf(path, sizeof(path), "%s/%s", dir, e->d_name);
        if (stat(path, &st))
            continue;
        if (S_ISDIR(st.st_mode)) {
            if (!ui_tv_junk_dir(e->d_name) && (!skip || (strcmp(path, skip[0]) && strcmp(path, skip[1]))))
                ui_al_dir(l, path, home, skip, depth + 1, visits);
        } else if (S_ISREG(st.st_mode) && (dot = strrchr(e->d_name, '.')) && dot[1]) {
            for (row = 0; row < 2; row++) {
                for (k = 0; ui_tv_ext[row][k] && av_strcasecmp(dot + 1, ui_tv_ext[row][k]); k++);
                if (ui_tv_ext[row][k]) {
                    if (ui_tv_media_ok(path, dot + 1, st.st_size))
                        ui_al_add(l, path, strlen(path) > home ? path + home : path, row == 1);
                    break;
                }
            }
        }
    }
    closedir(d);
}

static int ui_al_byname(const void *a, const void *b)
{
    return av_strcasecmp(((const UiAl *)a)->name, ((const UiAl *)b)->name);
}

/* a to z inside each group, the groups stay in their order */
static void ui_al_sort(UiAlList *l, int from)
{
    if (l->n - from > 1)
        qsort(l->p + from, l->n - from, sizeof(*l->p), ui_al_byname);
}

static void ui_al_free(UiAlList *l)
{
    int i;

    for (i = 0; i < l->n; i++) {
        av_free(l->p[i].path);
        av_free(l->p[i].hay);
        av_free(l->p[i].name);
        av_free(l->p[i].same);
    }
    av_freep(&l->p);
    l->n = l->cap = 0;
}

static int ui_al_thread(void *arg)
{
    const char *home = getenv("HOME");
    char own[2][1024];
    UiAlList l = { 0 }, old;
    int k, visits = 400000;

    if (!home)
        home = "";
    for (k = 0; k < 2; k++) {
        const char *set = k ? cfg_video_dir : cfg_music_dir;

        if (set[0])
            av_strlcpy(own[k], set, sizeof(own[k]));
        else
            ui_tv_userdir(k ? "XDG_VIDEOS_DIR" : "XDG_MUSIC_DIR", k ? "Videos" : "Music", own[k], sizeof(own[k]));
        while (strlen(own[k]) > 1 && own[k][strlen(own[k]) - 1] == '/')
            own[k][strlen(own[k]) - 1] = 0;
        if (strcmp(own[k], home)) {
            int from = l.n;

            ui_al_dir(&l, own[k], strlen(home), NULL, 0, &visits);
            ui_al_sort(&l, from);
        }
    }
    if (home[0]) {
        int from = l.n;

        ui_al_dir(&l, home, strlen(home), (const char (*)[1024])own, 0, &visits);
        ui_al_sort(&l, from);
    }
    SDL_LockMutex(ui_al_mu);
    old = ui_al;
    ui_al = l;
    ui_al_gen++;
    SDL_UnlockMutex(ui_al_mu);
    ui_al_free(&old);
    ui_al_state = 0;
    return 0;
}

/* read the folders, at most once in five minutes */
static void ui_al_start(void)
{
    int64_t now = av_gettime_relative();
    SDL_Thread *th;

    if (!ui_al_mu)
        ui_al_mu = SDL_CreateMutex();
    if (!ui_al_mu || ui_al_state || (ui_al_at && now - ui_al_at < 300000000))
        return;
    ui_al_state = 1;
    ui_al_at = now;
    if ((th = SDL_CreateThread(ui_al_thread, "artist-files", NULL)))
        SDL_DetachThread(th);
    else
        ui_al_state = 0;
}

/* which files are this artist's (call with the lock held) */
static void ui_al_match(const char *artist)
{
    static int gen = -1;
    char key[258], *want;
    int i, j, c;

    snprintf(key, sizeof(key), "%s", artist);
    if (gen == ui_al_gen && !strcmp(key, ui_al_for))
        return;
    if (strcmp(key, ui_al_for))
        ui_al_side[0] = ui_al_side[1] = 0;
    gen = ui_al_gen;
    av_strlcpy(ui_al_for, key, sizeof(ui_al_for));
    ui_al_nm[0] = ui_al_nm[1] = 0;
    want = ui_al_norm(artist);
    if (want && strlen(want) > 2 && av_strcasecmp(artist, "Unknown artist"))
        for (i = 0; i < ui_al.n; i++) {
            c = !ui_al.p[i].video;
            if (ui_al_nm[c] >= UI_AL_SHOW || !strstr(ui_al.p[i].hay, want))
                continue;
            for (j = 0; j < ui_al_nm[c] && strcmp(ui_al.p[ui_al_m[c][j]].same, ui_al.p[i].same); j++);
            if (j == ui_al_nm[c])
                ui_al_m[c][ui_al_nm[c]++] = i;
        }
    av_free(want);
}

/* one row of tiles that scrolls sideways */
static void ui_al_strip(int c, int x, int y, int w)
{
    int i, hot, nud, size = UI_RC_TILE, step = size + UI_RC_GAP;
    SDL_Rect clip = { x, ui_rc_body.y, w, ui_rc_body.h };
    char t[64];

    snprintf(t, sizeof(t), "%s  \xc2\xb7  %d", c ? "Songs" : "Music videos", ui_al_nm[c]);
    ui_rc_title(x, y, t, c ? UI_IC_MUSIC : UI_IC_VIDEO);
    y += UI_RC_TITLEH;
    ui_al_row[c] = (SDL_Rect){ x, y, w, size + UI_RC_TILETXT };
    ui_al_smax[c] = FFMAX(ui_al_nm[c] * step - UI_RC_GAP - w, 0);
    ui_al_side[c] = av_clip(ui_al_side[c], 0, ui_al_smax[c]);
    if (!ui_al_nm[c]) {
        ui_label(x, y + UI_RS(14), ui_al_state ? "Looking through your folders..." : "None found", UI_RC_PX_SUB,
                 245, 245, 245, 140);
        return;
    }
    SDL_RenderSetClipRect(renderer, &clip);
    for (i = 0; i < ui_al_nm[c]; i++) {
        const UiAl *f = &ui_al.p[ui_al_m[c][i]];
        int tx = x + i * step - ui_al_side[c];
        static UiRcTop s;
        SDL_Rect seen;

        if (tx + size < x || tx > x + w)
            continue;
        av_strlcpy(s.key, f->name, sizeof(s.key));
        s.path = f->path;
        s.video = f->video;
        seen.x = FFMAX(tx, x);                  /* only the part in view can be clicked */
        seen.w = FFMIN(tx + size, x + w) - seen.x;
        nud = ui_rc_spot(seen.x, y, seen.w, size + UI_RC_TILETXT, UI_RC_H_LIB, c * UI_AL_SHOW + i, &hot);
        ui_rc_tile(tx, y - nud / 2, size, &s);
        ui_rc_text(tx, y + size + UI_RS(11), f->name, UI_RC_PX_SUB, size, hot ? 255 : 220);
    }
    SDL_RenderSetClipRect(renderer, &ui_rc_body);
}

static int ui_al_draw(int x, int y, int w, const char *artist)
{
    int two = w >= UI_RC_TWOCOL, cw = two ? (w - UI_RC_COLGAP) / 2 : w;
    int rowh = UI_RC_TITLEH + UI_RC_TILE + UI_RC_TILETXT + UI_RC_SECGAP;

    ui_al_start();
    if (!ui_al_mu)
        return y;
    SDL_LockMutex(ui_al_mu);
    ui_al_match(artist);
    ui_al_strip(0, x, y, cw);
    ui_al_strip(1, two ? x + cw + UI_RC_COLGAP : x, two ? y : y + rowh, cw);
    SDL_UnlockMutex(ui_al_mu);
    return y + (two ? rowh : 2 * rowh);
}

/* the file of a tile (the number the tile was given) */
static int ui_al_path(int idx, char *out, size_t size)
{
    int c = idx / UI_AL_SHOW, i = idx % UI_AL_SHOW, ok = 0;

    if (!ui_al_mu || c < 0 || c > 1)
        return 0;
    SDL_LockMutex(ui_al_mu);
    if (i < ui_al_nm[c] && ui_al_m[c][i] < ui_al.n) {
        av_strlcpy(out, ui_al.p[ui_al_m[c][i]].path, size);
        ok = 1;
    }
    SDL_UnlockMutex(ui_al_mu);
    return ok;
}

/* an artist's card, or a channel's (ch) */""")

# thumbnails in a card take a right-click of their own
edit("""            if (songs < fit)
                ui_rc_tile(px + nud + songs * UI_RC_CARDSTEP, y + UI_RS(31), UI_RC_CARDPIC, &ui_rc_song[i]);""",
     """            if (songs < fit) {
                int over;                       /* v110o: the thumbnail's own right-click menu */

                ui_rc_spot(px + songs * UI_RC_CARDSTEP, y + UI_RS(31), UI_RC_CARDPIC, UI_RC_CARDPIC, UI_RC_H_SONG, i, &over);
                ui_rc_tile(px + nud + songs * UI_RC_CARDSTEP, y + UI_RS(31), UI_RC_CARDPIC, &ui_rc_song[i]);
            }""")

# the artist page: ten songs, then the two rows
edit("""            if (ui_rc_song[i].other == ui_rc_open_ch && ui_rc_has(&ui_rc_song[i], a->key, 0)) {
                ui_rc_row(""", """            if (rank < 10 && ui_rc_song[i].other == ui_rc_open_ch && ui_rc_has(&ui_rc_song[i], a->key, 0)) {
                ui_rc_row(""")
edit("""        y += (rank + cols - 1) / cols * UI_RC_LINE;
""", """        y += (rank + cols - 1) / cols * UI_RC_LINE;
        y = ui_al_draw(x, y + UI_RC_SECGAP, w, a->name);        /* v110o */
""")
edit("""    ui_rc_barsh = UI_RC_BARSH;
    ui_rc_nhit = 0;""", """    ui_rc_barsh = UI_RC_BARSH;
    ui_rc_nhit = 0;
    memset(ui_al_row, 0, sizeof(ui_al_row));    /* v110o */""")
# Save as playlist, beside Play ReCap
edit("""    narrow = x + UI_RS(23) + ui_text_width("Play ReCap", UI_RC_PX_WORD) >= x0 + w - UI_RS(130);""",
     """    narrow = x + 2 * UI_RS(23) + ui_text_width("Play ReCap", UI_RC_PX_WORD) + UI_RC_WORDGAP +
             ui_text_width("Save as playlist", UI_RC_PX_WORD) >= x0 + w - UI_RS(130);""")
edit("""    if (ui_rc_nsong && !narrow)
        ui_rc_iword(x, y, "Play ReCap", UI_IC_PLAY, 1, 0, UI_RC_H_MIX, 0);""", """    if (ui_rc_nsong && !narrow) {              /* v110o */
        int pw = ui_rc_iword(x, y, "Play ReCap", UI_IC_PLAY, 1, 0, UI_RC_H_MIX, 0);

        ui_rc_iword(x + pw + UI_RC_WORDGAP, y, "Save as playlist", UI_IC_PLAYLIST, 1, 0, UI_RC_H_SAVEPL, 0);
    }""")
edit("""                        UI_IC_PLAY, 1, 0, UI_RC_H_MIX, 0);
        y += UI_RC_TITLEH""", """                        UI_IC_PLAY, 1, 0, UI_RC_H_MIX, 0);
        if (narrow && y + UI_RS(6) >= ui_rc_body.y)     /* v110o */
            ui_rc_iword(x + w - 2 * UI_RS(23) - ui_text_width("Play ReCap", UI_RC_PX_WORD) - UI_RC_WORDGAP -
                        ui_text_width("Save as playlist", UI_RC_PX_WORD), y + UI_RS(6), "Save as playlist",
                        UI_IC_PLAYLIST, 1, 0, UI_RC_H_SAVEPL, 0);
        y += UI_RC_TITLEH""")

# clicks and the wheel
edit("""            else if (h->kind == UI_RC_H_EDIT)
                ui_rc_ed_open(h->idx);""", """            else if (h->kind == UI_RC_H_SAVEPL) {       /* v110o: the songs of Play ReCap, into a playlist */
                const char *path[UI_RC_MIX];
                int k, n = ui_mx_list(path);

                ui_apl_begin();
                for (k = 0; k < n; k++)
                    ui_apl_add_path(path[k]);
                if (n)
                    ui_apl_show(pt.x, pt.y);
                else
                    ui_apl_say("Those files are not there any more");
            } else if (h->kind == UI_RC_H_LIB) {
                char file[PATH_MAX + 1];

                if (ui_al_path(h->idx, file, sizeof(file)))
                    ui_rc_play(is, file);
            } else if (h->kind == UI_RC_H_EDIT)
                ui_rc_ed_open(h->idx);""")
edit("""        if ((SDL_GetModState() & KMOD_SHIFT) && SDL_PointInRect(&pt, &ui_rc_rrow))
            side = down, down = 0;""", """        if ((SDL_GetModState() & KMOD_SHIFT) && (SDL_PointInRect(&pt, &ui_rc_rrow) ||
            SDL_PointInRect(&pt, &ui_al_row[0]) || SDL_PointInRect(&pt, &ui_al_row[1])))
            side = down, down = 0;
        for (i = 0; side && i < 2; i++)                 /* v110o */
            if (SDL_PointInRect(&pt, &ui_al_row[i]))
                ui_al_side[i] = av_clip(ui_al_side[i] + side * 48, 0, ui_al_smax[i]);""")

# the right-click menu of a library tile
edit("""        if (h->kind == UI_RC_H_ART || h->kind == UI_RC_H_CH) {
            ui_rcm_act""", """        if (h->kind == UI_RC_H_LIB) {           /* v110o */
            if (!ui_al_path(h->idx, ui_rcm_path, sizeof(ui_rcm_path)))
                return 0;
            ui_rcm_act[n++] = RCM_PLAY;
            ui_rcm_act[n++] = RCM_NEXT;
            ui_rcm_act[n++] = RCM_ADD;
            ui_rcm_act[n++] = RCM_LIST;
            ui_rcm_act[n++] = RCM_FILES;
            ui_rcm_act[n++] = RCM_COPY;
        } else if (h->kind == UI_RC_H_ART || h->kind == UI_RC_H_CH) {
            ui_rcm_act""")

for old, new in EDITS:          # later edits may build on earlier ones: check in order
    if src.count(old) != 1:
        print("found %d times: %r" % (src.count(old), old[:70]))
        sys.exit("nothing was changed")
    src = src.replace(old, new, 1)
open(PATH, "w", encoding="utf-8").write(src)
print("v110o applied: %d edits" % len(EDITS))
