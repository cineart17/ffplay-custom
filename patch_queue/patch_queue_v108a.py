#!/usr/bin/env python3
# v108a: the ReCap screen (Ctrl+R): periods, totals, credits, top songs and artists
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
if "ui_rc_draw" in s:
    sys.exit("Already applied")
n = 0
def edit(old, new):
    global s, n
    n += 1
    if s.count(old) != 1:
        sys.exit("edit %d failed (%d matches), nothing written: %r" % (n, s.count(old), old[:60]))
    s = s.replace(old, new)
    print("ok:", n)

SCREEN = r'''/* ----- v108a: the ReCap screen ----- */
#define UI_RC_TOP   34                  /* room left for the tab strip */
#define UI_RC_PAD   28
#define UI_RC_ROW   30
#define UI_RC_N     10                  /* rows in each list */
#define UI_RC_MAX   2048                /* different songs, and artists, in a period */
typedef struct { char key[256], name[256]; int plays; double secs; } UiRcTop;
static UiRcTop ui_rc_song[UI_RC_MAX], ui_rc_art[UI_RC_MAX];
static int ui_rc_nsong, ui_rc_nart, ui_rc_plays, ui_rc_per = 1, ui_rc_all;
static double ui_rc_secs;
static SDL_Rect ui_rc_tab[6];           /* 4 periods, the filter, close */

static void ui_rc_add(UiRcTop *t, int *cnt, const char *name, double secs)
{
    char key[256];
    int i, k = 0;

    for (i = 0; name[i] && k < 255; i++)        /* case, spaces and punctuation do not matter */
        if ((unsigned char)name[i] >= 128 || av_isdigit(name[i]) || (av_tolower(name[i]) >= 'a' && av_tolower(name[i]) <= 'z'))
            key[k++] = av_tolower(name[i]);
    key[k] = 0;
    if (!k)
        return;
    for (i = 0; i < *cnt && strcmp(t[i].key, key); i++);
    if (i == *cnt) {
        if (i == UI_RC_MAX)
            return;
        memset(&t[i], 0, sizeof(t[i]));
        strcpy(t[i].key, key);
        snprintf(t[i].name, sizeof(t[i].name), "%s", name);
        (*cnt)++;
    }
    t[i].plays++;
    t[i].secs += secs;
}

static char *ui_rc_trim(char *s)
{
    char *e;

    while (*s == ' ')
        s++;
    for (e = s + strlen(s); e > s && e[-1] == ' '; )
        *--e = 0;
    return s;
}

/* take "(feat. X)", "[..Official..]", " ft X" and "[video id]" out of s; featured names go to feat */
static void ui_rc_strip(char *s, char *feat, size_t size)
{
    static const char *const mark[] = { "featuring ", "feat. ", "feat ", "ft. ", "ft ", "with " };
    static const char *const noise[] = { "official", "video", "audio", "lyric", "visuali", "1080p", "720p", "4k", "hd" };
    char *p = s;
    int i;

    while (*p) {
        int br = *p == '(' || *p == '[', from = br || *p == ' ', hit = 0;
        char *q = p + from, *end, in[256];

        for (i = 0; from && i < 6 - !br; i++)
            if (!av_strncasecmp(q, mark[i], strlen(mark[i])))
                break;
        if (from && i < 6 - !br) {
            q += strlen(mark[i]);
            end = br ? strpbrk(q, ")]") : strstr(q, " - ");
            if (!br && strpbrk(q, "([") && (!end || strpbrk(q, "([") < end))
                end = strpbrk(q, "([") - 1;
            if (!end)
                end = q + strlen(q);
            av_strlcatf(feat, size, "%s%.*s", feat[0] ? ";" : "", (int)(end - q), q);
            hit = 1;
        } else if (br && (end = strpbrk(q, ")]"))) {
            snprintf(in, sizeof(in), "%.*s", (int)(end - q), q);
            for (i = 0; i < 9 && !av_stristr(in, noise[i]); i++);
            hit = i < 9 || (*p == '[' && strlen(in) == 11 && !strchr(in, ' '));
        }
        if (hit) {
            if (br && *end)
                end++;
            memmove(p, end, strlen(end) + 1);
        } else
            p++;
    }
}

static void ui_rc_channel(char *s)      /* "Name - Topic", "NameVEVO" */
{
    size_t l = strlen(s);

    if (l > 8 && !av_strcasecmp(s + l - 8, " - Topic"))
        s[l - 8] = 0;
    else if (l > 4 && !av_strcasecmp(s + l - 4, "VEVO"))
        s[l - 4] = 0;
}

/* one line of the log: count it */
static void ui_rc_count(char **c)
{
    char stem[256], title[256], tag[256], feat[512] = "", names[1024] = "", *dash, *p, *sv = NULL;
    const char *base = strrchr(c[1], '/');
    double secs = atof(c[6]), dur = atof(c[7]);
    int video = !strcmp(c[8], "video"), music;

    snprintf(stem, sizeof(stem), "%s", base ? base + 1 : c[1]);
    if ((p = strrchr(stem, '.')))
        *p = 0;
    music = !video || (dur < 600 && (c[5][0] || av_stristr(c[3], "VEVO") || av_stristr(c[3], " - Topic") ||
            av_stristr(stem, "VEVO") || av_stristr(stem, " - Topic") || av_stristr(c[2], "feat") || av_stristr(stem, "feat") ||
            av_stristr(c[2], " ft") || av_stristr(stem, " ft")));
    if (!music && !ui_rc_all)
        return;
    ui_rc_plays++;
    ui_rc_secs += secs;
    snprintf(title, sizeof(title), "%s", c[2][0] ? c[2] : stem);
    if (!music) {
        ui_rc_add(ui_rc_song, &ui_rc_nsong, title, secs);
        return;
    }
    snprintf(tag, sizeof(tag), "%s", c[3][0] ? c[3] : c[4]);
    ui_rc_channel(tag);
    ui_rc_strip(tag, feat, sizeof(feat));
    ui_rc_strip(title, feat, sizeof(feat));
    ui_rc_strip(stem, feat, sizeof(feat));
    dash = strstr(title, " - ");
    if (!dash && (dash = strstr(stem, " - ")) && !c[2][0])
        snprintf(title, sizeof(title), "%s", stem), dash = strstr(title, " - ");
    if (dash) {                                 /* Artist - Title, from the title or else the file name */
        char *left = dash >= title && dash < title + sizeof(title) ? title : stem, *right = dash + 3;

        *dash = 0;
        if (*tag && !av_strcasecmp(ui_rc_trim(right), tag))
            FFSWAP(char *, left, right);
        av_strlcpy(names, left, sizeof(names));
        if (left != stem)
            memmove(title, right, strlen(right) + 1);
    } else
        av_strlcpy(names, *tag ? tag : "Unknown artist", sizeof(names));
    for (p = names; *p; p++)                    /* "A x B" is two main artists */
        if (p[0] == ' ' && (p[1] == 'x' || p[1] == 'X') && p[2] == ' ')
            p[0] = p[1] = p[2] = ';';
        else if (p[0] == ' ' && !strncmp(p + 1, "\xc3\x97 ", 3))
            memcpy(p, ";;;;", 4);
    ui_rc_channel(names);
    p = names + strcspn(names, ";");
    {
        char song[600];

        snprintf(song, sizeof(song), "%s  \xc2\xb7  %.*s", ui_rc_trim(title), (int)(p - names), names);
        ui_rc_add(ui_rc_song, &ui_rc_nsong, song, secs);
    }
    if (feat[0])
        av_strlcatf(names, sizeof(names), ";%s", feat);
    {
        char seen[1024] = ";";

        for (p = strtok_r(names, ";", &sv); p; p = strtok_r(NULL, ";", &sv)) {
            char one[260];

            p = ui_rc_trim(p);
            snprintf(one, sizeof(one), ";%s;", p);
            if (*p && !av_stristr(seen, one)) {         /* one play each, however often it is named */
                av_strlcatf(seen, sizeof(seen), "%s;", p);
                ui_rc_add(ui_rc_art, &ui_rc_nart, p, secs);
            }
        }
    }
}

static int ui_rc_cmp(const void *a, const void *b)
{
    const UiRcTop *x = a, *y = b;

    return x->plays != y->plays ? y->plays - x->plays : (y->secs > x->secs) - (y->secs < x->secs);
}

static void ui_rc_load(void)
{
    static const int days[4] = { 7, 30, 365, 0 };
    int64_t from = days[ui_rc_per] ? av_gettime() / 1000000 - days[ui_rc_per] * 86400LL : 0;
    char name[PATH_MAX + 64], line[PATH_MAX + 1200];
    FILE *f;

    ui_rc_nsong = ui_rc_nart = ui_rc_plays = 0;
    ui_rc_secs = 0;
    ui_rc_file(name, sizeof(name));
    if (!(f = fopen(name, "r")))
        return;
    while (fgets(line, sizeof(line), f)) {
        char *c[10], *p = line;
        int k = 0;

        for (c[0] = p; k < 9 && (p = strchr(p, '\t')); c[++k] = p)
            *p++ = 0;
        if (k == 9 && atoll(c[0]) >= from)
            ui_rc_count(c);
    }
    fclose(f);
    qsort(ui_rc_song, ui_rc_nsong, sizeof(UiRcTop), ui_rc_cmp);
    qsort(ui_rc_art, ui_rc_nart, sizeof(UiRcTop), ui_rc_cmp);
}

static void ui_rc_word(int i, int x, int y, const char *t, int on)
{
    ui_rc_tab[i] = (SDL_Rect){ x, y - 14, ui_text_width(t, 16), 28 };
    ui_label(x, y, t, 16, 245, 245, 245, on ? 255 : 120);
}

static void ui_rc_draw(int ww, int wh)
{
    static const char *const per[4] = { "Week", "Month", "Year", "All time" };
    SDL_Rect r = { 6, UI_RC_TOP, ww - 12, wh - UI_RC_TOP - 6 }, clip;
    int i, k, x = r.x + UI_RC_PAD, y = r.y + 30, cw = (r.w - 3 * UI_RC_PAD) / 2;
    char t[400];

    if (!ui_rc_on)
        return;
    ui_ink_dark = 0;
    ui_glass(&r, 28);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_label(x, y, "ReCap", 30, 245, 245, 245, 255);
    ui_rc_word(5, r.x + r.w - UI_RC_PAD - 44, y, "Close", 1);
    for (i = 0, y += 40; i < 4; i++) {
        ui_rc_word(i, x, y, per[i], i == ui_rc_per);
        x += ui_rc_tab[i].w + 22;
    }
    ui_rc_word(4, x + 20, y, ui_rc_all ? "Everything" : "Music only", 1);
    x = r.x + UI_RC_PAD;
    snprintf(t, sizeof(t), "%d plays   %.1f hours   %d %s   %d artists", ui_rc_plays, ui_rc_secs / 3600.0,
             ui_rc_nsong, ui_rc_all ? "titles" : "songs", ui_rc_nart);
    ui_label(x, y + 40, t, 22, 245, 245, 245, 255);
    if (!ui_rc_plays)
        ui_label(x, y + 84, "Nothing counted in this period yet.", 16, 245, 245, 245, 170);
    for (k = 0; k < 2 && ui_rc_plays; k++, x += cw + UI_RC_PAD) {
        UiRcTop *list = k ? ui_rc_art : ui_rc_song;
        int cnt = k ? ui_rc_nart : ui_rc_nsong, ry = y + 88;

        ui_label(x, ry, k ? "Top artists" : ui_rc_all ? "Most played and watched" : "Top songs", 18, 245, 245, 245, 255);
        for (i = 0; i < cnt && i < UI_RC_N && ry + 2 * UI_RC_ROW < r.y + r.h; i++) {
            ry += UI_RC_ROW;
            clip = (SDL_Rect){ x, ry - UI_RC_ROW / 2, cw - 70, UI_RC_ROW };
            snprintf(t, sizeof(t), "%d   %s", i + 1, list[i].name);
            SDL_RenderSetClipRect(renderer, &clip);
            ui_label(x, ry, t, 15, 245, 245, 245, 235);
            SDL_RenderSetClipRect(renderer, NULL);
            snprintf(t, sizeof(t), "%d", list[i].plays);
            ui_label(x + cw - 50, ry, t, 15, 245, 245, 245, 150);
        }
    }
}

static int ui_rc_event(VideoState *is, const SDL_Event *e)      /* 1 = ReCap took it */
{
    int i;

    if (e->type == SDL_KEYDOWN && e->key.keysym.sym == SDLK_r && (e->key.keysym.mod & KMOD_CTRL)) {
        ui_rc_on = !ui_rc_on && !ui_prefs_open && !ui_pk_open;
        if (ui_rc_on) {
            ui_rc_flush_due();
            ui_rc_load();
        }
    } else if (!ui_rc_on)
        return 0;
    else if (e->type == SDL_KEYDOWN && e->key.keysym.sym == SDLK_ESCAPE)
        ui_rc_on = 0;
    else if (e->type == SDL_MOUSEBUTTONDOWN) {
        SDL_Point pt = { e->button.x, e->button.y };

        for (i = 0; i < 6 && !SDL_PointInRect(&pt, &ui_rc_tab[i]); i++);
        if (i == 5)
            ui_rc_on = 0;
        else if (i < 6) {
            if (i < 4)
                ui_rc_per = i;
            else
                ui_rc_all ^= 1;
            ui_rc_load();
        }
    } else if (e->type != SDL_KEYDOWN && e->type != SDL_KEYUP && e->type != SDL_TEXTINPUT && e->type != SDL_MOUSEBUTTONUP &&
               e->type != SDL_MOUSEMOTION && e->type != SDL_MOUSEWHEEL)
        return 0;                       /* window, quit and our own events go on */
    is->force_refresh = 1;
    return 1;
}

'''
A = "static void refresh_loop_wait_event(VideoState *is, SDL_Event *event) {\n"
edit(A, SCREEN + A)
# what is playing now shows up at once if it has already counted: write it, and go on without writing it twice
edit("static void ui_rc_clear(void)\n{", '''static void ui_rc_flush_due(void)        /* plays that already count are listed when ReCap opens */
{
    UiRcPlay keep;
    int i;

    for (i = 0; i < UI_TAB_MAX; i++) {
        UiRcPlay *p = &ui_rc[i];
        double need = p->dur > 0.0 ? FFMIN(30.0, p->dur / 2.0) : 30.0;

        if (p->is && !p->done && p->secs >= need) {
            keep = *p;
            ui_rc_flush(p);
            *p = keep;
            p->done = 1;
        }
    }
}

static void ui_rc_clear(void)
{''')
edit("    int ready, video;\n} UiRcPlay;", "    int ready, video, done;             /* done: already written, do not write it again */\n} UiRcPlay;")
edit("    if (p->is && cfg_rc_rec && p->secs >= need) {", "    if (p->is && !p->done && cfg_rc_rec && p->secs >= need) {")
edit("            p->secs = 0.0;\n", "            p->secs = 0.0;\n            p->done = 0;\n")
edit("static void ui_rc_end(int slot);\n", "static void ui_rc_end(int slot);\nstatic void ui_rc_draw(int ww, int wh);\nstatic int ui_rc_on;\n")
edit("        UI_TIMED(ui_rc_tick());                 /* v108 */\n",
     "        UI_TIMED(ui_rc_tick());                 /* v108 */\n        if (ui_rc_on)                           /* v108a */\n            is->force_refresh = 1;\n")
edit("        if (ui_tx_event(cur_stream, &event))    /* v103o: the text boxes */\n",
     "        if (ui_rc_event(cur_stream, &event))    /* v108a: Ctrl+R, ReCap */\n            continue;\n        if (ui_tx_event(cur_stream, &event))    /* v103o: the text boxes */\n")
i = s.index("    ui_prefs_draw();\n    ui_ink_dark = 0;\n    ui_fn_draw();")
line = s[s.rfind("\n    ui_menu_stream", 0, i):i]
edit("    ui_prefs_draw();\n    ui_ink_dark = 0;\n    ui_fn_draw();",
     "    ui_prefs_draw();\n    ui_ink_dark = 0;\n    {\n        int rw, rh;\n        SDL_GetRendererOutputSize(renderer, &rw, &rh);\n        ui_rc_draw(rw, rh);                     /* v108a */\n    }\n    ui_ink_dark = 0;\n    ui_fn_draw();")

edit("    if (ui_menu_open || ui_prefs_open || ui_pk_open || ui_apl_busy()) {     /* v56:", "    if (ui_menu_open || ui_prefs_open || ui_pk_open || ui_apl_busy() || ui_rc_on) {     /* v108a; v56:")

open(P, "w", encoding="utf-8").write(s)
print("Done:", n, "edits")
