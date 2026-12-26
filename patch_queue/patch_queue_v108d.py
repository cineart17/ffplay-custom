#!/usr/bin/env python3
# v108d: ReCap fixes: lost listening time, credits, overlapping hours, accents, shared artists (needs v108c)
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
if "ui_rc_learn" in s:
    sys.exit("Already applied")
if "ui_rc_art_make" not in s:
    sys.exit("Apply v108c first, nothing written")
n = 0
def edit(old, new):
    global s, n
    n += 1
    if s.count(old) != 1:
        sys.exit("edit %d FAILED (%d matches), nothing written: %r" % (n, s.count(old), old[:60]))
    s = s.replace(old, new)
    print("ok:", n)

edit(r'''static void ui_rc_field(FILE *f, const char *v)
{
    for (; *v; v++)
        fputc(*v == '\t' || *v == '\n' || *v == '\r' ? ' ' : *v, f);
    fputc('\t', f);
}

static void ui_rc_flush(UiRcPlay *p)    /* write the play if it counts, then forget it */
{
    double need = p->dur > 0.0 ? FFMIN(30.0, p->dur / 2.0) : 30.0;
    char name[PATH_MAX + 64];
    FILE *f;
    int i;

    if (p->is && !p->done && cfg_rc_rec && p->secs >= need) {
        ui_rc_file(name, sizeof(name));
        if ((f = fopen(name, "a"))) {
            fprintf(f, "%"PRId64"\t", p->ended);
            ui_rc_field(f, p->path);
            for (i = 0; i < 4; i++)
                ui_rc_field(f, p->tag[i]);
            fprintf(f, "%.0f\t%.0f\t%s\t%016"PRIx64".jpg\n", p->secs, p->dur, p->video ? "video" : "audio", ui_rc_art_key(p->path));
            fclose(f);
        }
    }
    memset(p, 0, sizeof(*p));
}

static void ui_rc_flush_all(void)
{
    int i;

    for (i = 0; i < UI_TAB_MAX; i++)
        ui_rc_flush(&ui_rc[i]);
}

static void ui_rc_end(int slot)          /* the item in this tab is over */
{
    ui_rc_flush(&ui_rc[slot]);
}

static void ui_rc_flush_due(void)        /* plays that already count are listed when ReCap opens */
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

''',
r'''/* add one tab-ended field to a log line; tabs and newlines inside it become spaces */
static void ui_rc_field(char *out, size_t size, const char *v)
{
    size_t i = strlen(out);

    av_strlcat(out, v, size);
    for (; out[i]; i++)
        if (out[i] == '\t' || out[i] == '\n' || out[i] == '\r')
            out[i] = ' ';
    av_strlcat(out, "\t", size);
}

/* v108d: has this play been heard long enough to count? */
static int ui_rc_counts(const UiRcPlay *p)
{
    double need = p->dur > 0.0 ? FFMIN(30.0, p->dur / 2.0) : 30.0;

    return p->is && cfg_rc_rec && p->secs >= need;
}

/* v108d: a play as its log line (no newline). The file and the open ReCap screen both use it. */
static void ui_rc_line(const UiRcPlay *p, char *out, size_t size)
{
    int i;

    snprintf(out, size, "%"PRId64"\t", p->ended);
    ui_rc_field(out, size, p->path);
    for (i = 0; i < 4; i++)
        ui_rc_field(out, size, p->tag[i]);
    av_strlcatf(out, size, "%.0f\t%.0f\t%s\t%016"PRIx64".jpg", p->secs, p->dur, p->video ? "video" : "audio", ui_rc_art_key(p->path));
}

static void ui_rc_flush(UiRcPlay *p)    /* write the play if it counts, then forget it */
{
    char name[PATH_MAX + 64], line[PATH_MAX + 1200];
    FILE *f;

    if (ui_rc_counts(p)) {
        ui_rc_file(name, sizeof(name));
        if ((f = fopen(name, "a"))) {
            ui_rc_line(p, line, sizeof(line));
            fprintf(f, "%s\n", line);
            fclose(f);
        }
    }
    memset(p, 0, sizeof(*p));
}

static void ui_rc_flush_all(void)
{
    int i;

    for (i = 0; i < UI_TAB_MAX; i++)
        ui_rc_flush(&ui_rc[i]);
}

static void ui_rc_end(int slot)          /* the item in this tab is over */
{
    ui_rc_flush(&ui_rc[slot]);
}

''')
edit(r'''    int ready, video, done;             /* done: already written, do not write it again */
''',
r'''    int ready, video;
''')
edit(r'''            p->secs = 0.0;
            p->done = 0;
''',
r'''            p->secs = 0.0;
''')
edit(r'''static void ui_rc_key(char key[256], const char *name)
{
    int i, k = 0;

    for (i = 0; name[i] && k < 255; i++)        /* case, spaces and punctuation do not matter */
        if ((unsigned char)name[i] >= 128 || av_isdigit(name[i]) || (av_tolower(name[i]) >= 'a' && av_tolower(name[i]) <= 'z'))
            key[k++] = av_tolower(name[i]);
    key[k] = 0;
}

''',
r'''/* the form of a name used for matching: case, spaces, punctuation and accents do not matter */
static void ui_rc_key(char key[256], const char *name)
{
    /* v108d: plain letters for U+00C0..U+00FF and U+0100..U+017F; a space means "drop it" */
    static const char lat1[] = "aaaaaaaceeeeiiiidnooooo ouuuuytsaaaaaaaceeeeiiiidnooooo ouuuuyty";
    static const char exta[] = "aaaaaaccccccccddddeeeeeeeeeegggggggghhhhiiiiiiiiiiiijjkkkllllllllllnnnnnnnnnoooooooorrrrrrssssssssttttttuuuuuuuuuuuuwwyyyzzzzzzs";
    const unsigned char *s = (const unsigned char *)name;
    int k = 0;

    while (*s && k < 255) {
        if (*s < 128) {
            if (av_isdigit(*s) || (av_tolower(*s) >= 'a' && av_tolower(*s) <= 'z'))
                key[k++] = av_tolower(*s);
            s++;
        } else if (*s == 0xc3 && s[1] >= 0x80 && s[1] <= 0xbf) {       /* accented Latin */
            if (lat1[s[1] - 0x80] != ' ')
                key[k++] = lat1[s[1] - 0x80];
            s += 2;
        } else if ((*s == 0xc4 || *s == 0xc5) && s[1] >= 0x80 && s[1] <= 0xbf) {
            key[k++] = exta[(*s - 0xc4) * 64 + s[1] - 0x80];
            s += 2;
        } else if ((*s == 0xc2 || *s == 0xcc || (*s == 0xcd && s[1] < 0xb0)) && s[1]) {
            s += 2;                             /* signs, and accents stored on their own */
        } else if (*s == 0xe2 && (s[1] == 0x80 || s[1] == 0x81) && s[2]) {
            s += 3;                             /* curly quotes and long dashes */
        } else
            key[k++] = *s++;                    /* other alphabets stay as they are */
    }
    key[k] = 0;
}

''')
edit(r'''static char *ui_rc_trim(char *s)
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
    int video = !strcmp(c[8], "video"), music, si, nmain = 1;
    int64_t when = atoll(c[0]);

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
        if ((si = ui_rc_add(ui_rc_song, &ui_rc_nsong, title, secs, when)) >= 0)
            ui_rc_song_info(si, title, c[3][0] ? c[3] : "No channel", c[1], video, when);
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
    for (dash = p; !strncmp(dash, ";;", 2); ) {     /* "A x B": count the main artists */
        dash += strspn(dash, ";");
        if (!*dash)
            break;
        nmain++;
        dash += strcspn(dash, ";");
    }
    {
        char song[600], by[192] = "";
        snprintf(song, sizeof(song), "%s  %.*s", ui_rc_trim(title), (int)(p - names), names);
        si = ui_rc_add(ui_rc_song, &ui_rc_nsong, song, secs, when);
        av_strlcpy(by, names, FFMIN(sizeof(by), (size_t)(p - names) + 1));
        if (si >= 0)
            ui_rc_song_info(si, title, ui_rc_trim(by), c[1], video, when);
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
                if (av_strcasecmp(p, "Unknown artist")) {       /* not an artist */
                    ui_rc_add(ui_rc_art, &ui_rc_nart, p, secs, when);
                    if (si >= 0)
                        ui_rc_song_artist(si, p, nmain > 0);
                }
                nmain--;
            }
        }
    }
}

''',
r'''static char *ui_rc_trim(char *s)
{
    char *e;

    while (*s == ' ')
        s++;
    for (e = s + strlen(s); e > s && e[-1] == ' '; )
        *--e = 0;
    return s;
}

static int ui_rc_alnum(int c)
{
    return av_isdigit(c) || (av_tolower(c) >= 'a' && av_tolower(c) <= 'z') || (c & 128);
}

/* v108d: where word w stands on its own in s ("feat" is not found in "defeat"); prefix = it may go on */
static const char *ui_rc_find(const char *s, const char *w, int prefix)
{
    const char *p = s;
    size_t l = strlen(w);

    for (; (p = av_stristr(p, w)); p++)
        if ((p == s || !ui_rc_alnum(p[-1]) || !ui_rc_alnum(w[0])) &&
            (prefix || !ui_rc_alnum(p[l]) || !ui_rc_alnum(w[l - 1])))
            return p;
    return NULL;
}

/* v108d: long dashes with spaces round them split like a plain one */
static void ui_rc_dashes(char *s)
{
    char *p;

    for (p = s; (p = strstr(p, " \xe2\x80")); p++)
        if (((unsigned char)p[3] == 0x93 || (unsigned char)p[3] == 0x94) && p[4] == ' ') {
            p[1] = '-';
            memmove(p + 2, p + 4, strlen(p + 4) + 1);
        }
}

/* v108d: drop a leading track number: "01 - ", "3. ", "07_". "311 - Amber" and "7 Years" stay. */
static void ui_rc_track(char *s)
{
    int n = strspn(s, "0123456789");
    char *p = s + n;

    if (n < 1 || n > 3)
        return;
    if (p[0] == '.' && p[1] == ' ')
        p += 2;
    else if (n <= 2 && !strncmp(p, " - ", 3))
        p += 3;
    else if (s[0] == '0' && *p && strchr(" _-", *p))
        p += strspn(p, " _-.");
    else
        return;
    if (*p)
        memmove(s, p, strlen(p) + 1);
}

/* v108d: "Official Video" and the like at the end, without brackets */
static void ui_rc_tail(char *s)
{
    static const char *const tail[] = { " official music video", " official lyric video", " official lyrics video",
        " official video", " official audio", " official visualizer", " official visualiser", " official mv",
        " lyric video", " lyrics video", " music video" };
    size_t l = strlen(s), t;
    int i;

    for (i = 0; i < FF_ARRAY_ELEMS(tail); i++) {
        t = strlen(tail[i]);
        if (l > t && !av_strcasecmp(s + l - t, tail[i])) {
            s[l -= t] = 0;
            i = -1;                             /* look again from the first */
        }
    }
    while (l && strchr(" -|", s[l - 1]))
        s[--l] = 0;
}

/* v108d: is the part after the dash a version note ("Remastered", "Live at ...", "Radio Edit")? */
static int ui_rc_is_version(const char *s)
{
    static const char *const whole[] = { "live", "acoustic", "instrumental", "sped up", "slowed", "demo", "mono", "stereo",
                                         "remaster", "remastered", "remix" };
    static const char *const start[] = { "live at ", "live in ", "live from ", "remaster ", "remastered " };
    static const char *const end[] = { " remaster", " remastered", " remix", " mix", " edit", " version" };
    size_t l = strlen(s), e;
    int i;

    for (i = 0; i < FF_ARRAY_ELEMS(whole); i++)
        if (!av_strcasecmp(s, whole[i]))
            return 1;
    for (i = 0; i < FF_ARRAY_ELEMS(start); i++)
        if (!av_strncasecmp(s, start[i], strlen(start[i])))
            return 1;
    for (i = 0; i < FF_ARRAY_ELEMS(end); i++) {
        e = strlen(end[i]);
        if (l > e && !av_strcasecmp(s + l - e, end[i]))
            return 1;
    }
    return 0;
}

/* v108d: what is inside a bracket: 1 = only video noise, remove it. A live, remix, acoustic, sped up or slowed
   note is kept, with the noise words taken out of it: "Live Audio" becomes "Live". */
static int ui_rc_noise(char *in)
{
    static const char *const noise[] = { "official", "visuali", "video", "audio", "lyrics", "lyric", "1080p", "720p", "4k", "hd" };
    static const char *const version[] = { "live", "remix", "acoustic", "sped up", "slowed", "instrumental" };
    char out[256] = "", *w, *sv = NULL;
    int i, keep = 0, found = 0;

    for (i = 0; i < FF_ARRAY_ELEMS(version); i++)
        keep |= ui_rc_find(in, version[i], 0) != NULL;
    for (i = 0; i < FF_ARRAY_ELEMS(noise); i++)
        found |= ui_rc_find(in, noise[i], i < 2) != NULL;      /* the first two may go on: "Visualizer" */
    if (!keep || !found)
        return found && !keep;
    for (w = strtok_r(in, " ", &sv); w; w = strtok_r(NULL, " ", &sv)) {
        for (i = 0; i < FF_ARRAY_ELEMS(noise) && !ui_rc_find(w, noise[i], i < 2); i++);
        if (i == FF_ARRAY_ELEMS(noise))
            av_strlcatf(out, sizeof(out), "%s%s", out[0] ? " " : "", w);
    }
    strcpy(in, out);                            /* never longer than before */
    return 0;
}

/* take "(feat. X)", "[..Official..]", " ft X" and "[video id]" out of s; featured names go to feat */
static void ui_rc_strip(char *s, char *feat, size_t size)
{
    static const char *const mark[] = { "featuring ", "feat. ", "feat ", "ft. ", "ft ", "with " };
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
        } else if (br && (end = strpbrk(q, ")]")) && end - q < sizeof(in)) {
            snprintf(in, sizeof(in), "%.*s", (int)(end - q), q);
            hit = ui_rc_noise(in) || (*p == '[' && strlen(in) == 11 && !strchr(in, ' '));
            if (!hit && strlen(in) < end - q) {             /* v108d: a shortened version note */
                memcpy(q, in, strlen(in));
                memmove(q + strlen(in), end, strlen(end) + 1);
            }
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

static void ui_rc_cross(char *s)        /* "A x B" is two names */
{
    for (; *s; s++)
        if (s[0] == ' ' && (s[1] == 'x' || s[1] == 'X') && s[2] == ' ')
            s[0] = s[1] = s[2] = ';';
        else if (s[0] == ' ' && !strncmp(s + 1, "\xc3\x97 ", 3))
            memcpy(s, ";;;;", 4);
}

static int ui_rc_same(const char *a, const char *b)    /* the same name, for matching */
{
    char x[256], y[256];

    ui_rc_key(x, a);
    ui_rc_key(y, b);
    return x[0] && !strcmp(x, y);
}

/* v108d: one play from the log, with its credits worked out. Name lists are split by ';'. */
typedef struct {
    int64_t when;
    double secs, dur;
    int video, music;
    char *path, *title, *mains, *feats, *channel;
    char tkey[256], skey[512];          /* the title; the title with the first main artist */
} UiRcCred;

static void ui_rc_credit(char **c, UiRcCred *r)
{
    char stem[256], title[256], tag[256], feat[512] = "", names[1024] = "";
    const char *base = strrchr(c[1], '/');
    char *dash, *src = title, *p;

    memset(r, 0, sizeof(*r));
    r->when = atoll(c[0]);
    r->secs = atof(c[6]);
    r->dur = atof(c[7]);
    r->video = !strcmp(c[8], "video");
    snprintf(stem, sizeof(stem), "%s", base ? base + 1 : c[1]);
    if ((p = strrchr(stem, '.')))
        *p = 0;
    r->music = !r->video || (r->dur < 600 && (c[5][0] || av_stristr(c[3], "VEVO") || av_stristr(c[3], " - Topic") ||
               av_stristr(stem, "VEVO") || av_stristr(stem, " - Topic")));
    if (r->video && r->dur < 600) {             /* v108d: feat, ft and (with ...) as whole words */
        const char *const in[3] = { c[2], c[3], stem };
        for (int i = 0; i < 3; i++)
            r->music |= ui_rc_find(in[i], "feat", 0) || ui_rc_find(in[i], "ft", 0) || ui_rc_find(in[i], "featuring", 0) ||
                        ui_rc_find(in[i], "(with ", 0) || ui_rc_find(in[i], "[with ", 0);
    }
    r->path = av_strdup(c[1]);
    snprintf(title, sizeof(title), "%s", c[2][0] ? c[2] : stem);
    if (!r->music) {                            /* other videos keep their title; the tag is the channel */
        r->title = av_strdup(title);
        r->channel = av_strdup(c[3][0] ? c[3] : "No channel");
        r->mains = av_strdup("");
        r->feats = av_strdup("");
        return;
    }
    snprintf(tag, sizeof(tag), "%s", c[3][0] ? c[3] : c[4]);
    ui_rc_dashes(title);
    ui_rc_dashes(stem);
    ui_rc_dashes(tag);
    ui_rc_track(title);
    ui_rc_track(stem);
    ui_rc_channel(tag);
    ui_rc_strip(tag, feat, sizeof(feat));
    ui_rc_strip(title, feat, sizeof(feat));
    ui_rc_strip(stem, feat, sizeof(feat));
    ui_rc_tail(title);
    ui_rc_tail(stem);

    dash = strstr(title, " - ");                /* Artist - Title, from the title or else the file name */
    if (!dash && (dash = strstr(stem, " - "))) {
        src = stem;
        if (!c[2][0])
            snprintf(title, sizeof(title), "%s", stem), src = title, dash = strstr(title, " - ");
    }
    if (dash) {
        char *left = src, *right = dash + 3;
        int l_tag, r_tag;

        *dash = 0;
        left = ui_rc_trim(left);
        r_tag = *tag && ui_rc_same(ui_rc_trim(right), tag);
        l_tag = *tag && ui_rc_same(left, tag);
        if (!l_tag && ui_rc_is_version(right)) {            /* "Sunday - Remastered" is all title */
            if (src == title)
                *dash = ' ';
            dash = NULL;
        } else if (!r->video && src == stem && *tag && !l_tag && !r_tag) {
            dash = NULL;                        /* an audio file's tags beat an odd file name */
        } else {
            if (r_tag)
                FFSWAP(char *, left, right);
            av_strlcpy(names, left, sizeof(names));
            if (src == title)
                memmove(title, right, strlen(right) + 1);
        }
    }
    if (!dash)
        av_strlcpy(names, tag, sizeof(names));
    ui_rc_cross(names);
    ui_rc_cross(feat);
    ui_rc_channel(names);
    r->title = av_strdup(ui_rc_trim(title));
    r->mains = av_strdup(names);
    r->feats = av_strdup(feat);
    r->channel = av_strdup("");
}

/* v108d: is this name already in the ';' list? */
static int ui_rc_listed(const char *list, const char *name)
{
    char one[256];
    const char *p = list;

    while (*p) {
        size_t l = strcspn(p, ";");

        av_strlcpy(one, p, FFMIN(sizeof(one), l + 1));
        if (ui_rc_same(one, name))
            return 1;
        p += l + (p[l] == ';');
    }
    return 0;
}

static void ui_rc_join(char *list, size_t size, const char *name, const char *not_in)
{
    if (*name && av_strcasecmp(name, "Unknown artist") && !ui_rc_listed(list, name) && !(not_in && ui_rc_listed(not_in, name)))
        av_strlcatf(list, size, "%s%s", list[0] ? ";" : "", name);
}

static int ui_rc_keycmp(const void *a, const void *b)
{
    return strcmp(*(char *const *)a, *(char *const *)b);
}

/* v108d: "A & B" and "A, B" are split only when every piece is also known on its own */
static void ui_rc_pairs(char **list, char **known, int nknown)
{
    static const char *const together[] = { "Earth, Wind & Fire", "Tyler, The Creator", "Simon & Garfunkel", "Mumford & Sons" };
    char out[1024] = "", copy[1024], *p, *sv = NULL;

    av_strlcpy(copy, *list ? *list : "", sizeof(copy));
    for (p = strtok_r(copy, ";", &sv); p; p = strtok_r(NULL, ";", &sv)) {
        char parts[256], *q, *sv2 = NULL;
        int i, all = strpbrk(p, "&,") != NULL;

        p = ui_rc_trim(p);
        for (i = 0; i < FF_ARRAY_ELEMS(together); i++)
            if (ui_rc_same(p, together[i]))
                all = 0;
        av_strlcpy(parts, p, sizeof(parts));
        for (q = strtok_r(parts, "&,", &sv2); q && all; q = strtok_r(NULL, "&,", &sv2)) {
            char key[256], *k = key;

            ui_rc_key(key, q);
            all = key[0] && nknown && bsearch(&k, known, nknown, sizeof(*known), ui_rc_keycmp);
        }
        if (all) {
            av_strlcpy(parts, p, sizeof(parts));
            for (q = strtok_r(parts, "&,", &sv2); q; q = strtok_r(NULL, "&,", &sv2))
                ui_rc_join(out, sizeof(out), ui_rc_trim(q), NULL);
        } else
            ui_rc_join(out, sizeof(out), p, NULL);
    }
    av_free(*list);
    *list = av_strdup(out);
}

static int ui_rc_by_title(const void *a, const void *b)
{
    return strcmp((*(UiRcCred *const *)a)->tkey, (*(UiRcCred *const *)b)->tkey);
}

static int ui_rc_by_song(const void *a, const void *b)
{
    return strcmp((*(UiRcCred *const *)a)->skey, (*(UiRcCred *const *)b)->skey);
}

/* v108d: what one play can learn from all the others (the whole history, not just the period) */
static void ui_rc_learn(UiRcCred *r, int n)
{
    char **known = NULL;
    UiRcCred **v;
    int i, j, k, nk = 0, cap = 0;

    for (i = 0; i < n; i++) {           /* 1. the names seen on their own */
        const char *p = r[i].mains;
        int pass = 0;

        while (p) {
            while (*p) {
                size_t l = strcspn(p, ";");
                char one[256], key[256];

                av_strlcpy(one, p, FFMIN(sizeof(one), l + 1));
                ui_rc_key(key, one);
                if (key[0] && !strpbrk(one, "&,")) {
                    if (nk == cap) {
                        char **more = av_realloc_array(known, cap + 256, sizeof(*known));

                        if (more)
                            known = more, cap += 256;
                    }
                    if (nk < cap && (known[nk] = av_strdup(key)))
                        nk++;
                }
                p += l + (p[l] == ';');
            }
            p = pass++ ? NULL : r[i].feats;
        }
    }
    if (nk)
        qsort(known, nk, sizeof(*known), ui_rc_keycmp);
    for (i = 0; i < n; i++) {
        ui_rc_pairs(&r[i].mains, known, nk);
        ui_rc_pairs(&r[i].feats, known, nk);
    }
    for (i = 0; i < nk; i++)
        av_free(known[i]);
    av_free(known);

    if (!n || !(v = av_malloc_array(n, sizeof(*v))))
        return;
    for (i = 0; i < n; i++) {
        v[i] = &r[i];
        ui_rc_key(r[i].tkey, r[i].title ? r[i].title : "");
    }
    /* 2. a copy with no artist takes it from the only same-title, same-length copy that has one */
    qsort(v, n, sizeof(*v), ui_rc_by_title);
    for (i = 0; i < n; i = j) {
        for (j = i + 1; j < n && !strcmp(v[i]->tkey, v[j]->tkey); j++);
        for (k = i; k < j; k++) {
            const UiRcCred *from = NULL;
            int m, clash = 0;

            if (!v[k]->music || v[k]->mains[0])
                continue;
            for (m = i; m < j; m++) {
                char a[256], b[256];

                if (!v[m]->music || !v[m]->mains[0] || fabs(v[m]->dur - v[k]->dur) > 3.0)
                    continue;
                if (from) {
                    av_strlcpy(a, from->mains, FFMIN(sizeof(a), strcspn(from->mains, ";") + 1));
                    av_strlcpy(b, v[m]->mains, FFMIN(sizeof(b), strcspn(v[m]->mains, ";") + 1));
                    clash |= !ui_rc_same(a, b);
                }
                from = v[m];
            }
            if (from && !clash) {
                av_free(v[k]->mains);
                v[k]->mains = av_strdup(from->mains);
            }
        }
    }
    /* 3. all copies of a song share their artists */
    for (i = 0; i < n; i++) {
        char first[256], key[256];
        const char *m = r[i].mains ? r[i].mains : "";

        av_strlcpy(first, m, FFMIN(sizeof(first), strcspn(m, ";") + 1));
        ui_rc_key(key, first);
        snprintf(r[i].skey, sizeof(r[i].skey), "%s;%s", r[i].tkey, key);
    }
    qsort(v, n, sizeof(*v), ui_rc_by_song);
    for (i = 0; i < n; i = j) {
        char mains[1024] = "", feats[1024] = "";

        for (j = i + 1; j < n && !strcmp(v[i]->skey, v[j]->skey); j++);
        if (!v[i]->music)
            continue;
        for (k = i; k < j; k++) {
            char copy[1024], *p, *sv = NULL;

            av_strlcpy(copy, v[k]->mains, sizeof(copy));
            for (p = strtok_r(copy, ";", &sv); p; p = strtok_r(NULL, ";", &sv))
                ui_rc_join(mains, sizeof(mains), ui_rc_trim(p), NULL);
        }
        for (k = i; k < j; k++) {
            char copy[1024], *p, *sv = NULL;

            av_strlcpy(copy, v[k]->feats, sizeof(copy));
            for (p = strtok_r(copy, ";", &sv); p; p = strtok_r(NULL, ";", &sv))
                ui_rc_join(feats, sizeof(feats), ui_rc_trim(p), mains);
        }
        for (k = i; k < j; k++)
            if (v[k]->music) {
                av_free(v[k]->mains);
                av_free(v[k]->feats);
                v[k]->mains = av_strdup(mains);
                v[k]->feats = av_strdup(feats);
            }
    }
    av_free(v);
}

/* count one play that is in the chosen period */
static void ui_rc_count(const UiRcCred *r)
{
    char song[600], first[256], by[192] = "", names[2048], *p, *sv = NULL;
    int si, nmain = 0;

    ui_rc_plays++;
    if (!r->music) {
        if ((si = ui_rc_add(ui_rc_song, &ui_rc_nsong, r->title, r->secs, r->when)) >= 0)
            ui_rc_song_info(si, r->title, r->channel, r->path, r->video, r->when);
        return;
    }
    av_strlcpy(first, r->mains, FFMIN(sizeof(first), strcspn(r->mains, ";") + 1));
    snprintf(song, sizeof(song), "%s  %s", r->title, first);
    av_strlcpy(names, r->mains, sizeof(names));
    for (p = strtok_r(names, ";", &sv); p; p = strtok_r(NULL, ";", &sv), nmain++)
        av_strlcatf(by, sizeof(by), "%s%s", by[0] ? " & " : "", p);    /* v108d: every main artist */
    si = ui_rc_add(ui_rc_song, &ui_rc_nsong, song, r->secs, r->when);
    if (si >= 0)
        ui_rc_song_info(si, r->title, by[0] ? by : "Unknown artist", r->path, r->video, r->when);
    snprintf(names, sizeof(names), "%s;%s", r->mains, r->feats);
    sv = NULL;
    for (p = strtok_r(names, ";", &sv); p; p = strtok_r(NULL, ";", &sv), nmain--) {
        ui_rc_add(ui_rc_art, &ui_rc_nart, p, r->secs, r->when);
        if (si >= 0)
            ui_rc_song_artist(si, p, nmain > 0);
    }
}

''')
edit(r'''static void ui_rc_load(void)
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
''',
r'''typedef struct { double a, b; } UiRcSpan;     /* v108d: when a play was heard */

static int ui_rc_spancmp(const void *x, const void *y)
{
    double a = ((const UiRcSpan *)x)->a, b = ((const UiRcSpan *)y)->a;

    return (a > b) - (a < b);
}

/* v108d: listening time with tabs that played at once counted only once */
static double ui_rc_union(UiRcSpan *s, int n)
{
    double sum = 0, a, b;
    int i;

    if (!n)
        return 0;
    qsort(s, n, sizeof(*s), ui_rc_spancmp);
    a = s[0].a;
    b = s[0].b;
    for (i = 1; i < n; i++) {
        if (s[i].a > b) {
            sum += b - a;
            a = s[i].a;
            b = s[i].b;
        } else
            b = FFMAX(b, s[i].b);
    }
    return sum + b - a;
}

/* split one log line and add it to the list */
static void ui_rc_take(char *line, UiRcCred **r, int *n, int *cap)
{
    char *c[10], *p = line;
    int k;

    for (c[0] = p, k = 0; k < 9 && (p = strchr(p, '\t')); c[++k] = p)
        *p++ = 0;
    if (k != 9)
        return;
    if (*n == *cap) {
        UiRcCred *more = av_realloc_array(*r, *cap + 512, sizeof(**r));

        if (!more)
            return;
        *r = more;
        *cap += 512;
    }
    ui_rc_credit(c, &(*r)[*n]);
    if ((*r)[*n].path && (*r)[*n].title && (*r)[*n].mains && (*r)[*n].feats && (*r)[*n].channel)
        (*n)++;
}

static void ui_rc_load(void)
{
    static const int days[4] = { 7, 30, 365, 0 };
    int64_t from = days[ui_rc_per] ? av_gettime() / 1000000 - days[ui_rc_per] * 86400LL : 0;
    char name[PATH_MAX + 64], line[PATH_MAX + 1200];
    UiRcCred *r = NULL;
    UiRcSpan *span;
    int i, j, k, n = 0, cap = 0, ns = 0;
    FILE *f;

    for (i = 0; i < ui_rc_nsong; i++)
        av_freep(&ui_rc_song[i].path);
    ui_rc_nsong = ui_rc_nart = ui_rc_plays = ui_rc_nrecent = 0;
    ui_rc_secs = 0;
    ui_rc_scroll = ui_rc_side = 0;
    ui_rc_art_open = -1;
    ui_rc_file(name, sizeof(name));
    if ((f = fopen(name, "r"))) {
        while (fgets(line, sizeof(line), f)) {
            line[strcspn(line, "\n")] = 0;
            ui_rc_take(line, &r, &n, &cap);
        }
        fclose(f);
    }
    /* v108d: what is still playing shows too, without being written yet */
    for (i = 0; i < UI_TAB_MAX; i++)
        if (ui_rc_counts(&ui_rc[i])) {
            ui_rc_line(&ui_rc[i], line, sizeof(line));
            ui_rc_take(line, &r, &n, &cap);
        }
    ui_rc_learn(r, n);
    span = n ? av_malloc_array(n, sizeof(*span)) : NULL;
    for (i = 0; i < n; i++) {
        if (r[i].when >= from && (r[i].music || ui_rc_all)) {
            ui_rc_count(&r[i]);
            if (span)
                span[ns].a = r[i].when - r[i].secs, span[ns++].b = r[i].when;
        }
    }
    ui_rc_secs = ui_rc_union(span, ns);
    av_free(span);
    for (i = 0; i < n; i++) {
        av_free(r[i].path);
        av_free(r[i].title);
        av_free(r[i].mains);
        av_free(r[i].feats);
        av_free(r[i].channel);
    }
    av_free(r);
    qsort(ui_rc_song, ui_rc_nsong, sizeof(UiRcTop), ui_rc_cmp);
''')
edit(r'''        ui_rc_flush_due();
''',
r'''''')

open(P, "w", encoding="utf-8").write(s)
print("Done:", n, "edits")
