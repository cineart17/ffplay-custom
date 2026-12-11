#!/usr/bin/env python3
# patch_queue_v100d.py: ffplay-custom v100d, on top of v100c.
#
#   Text subtitles: the text tracks inside a video (SRT, ASS, mov_text, WebVTT) are now drawn, and the files beside a video
#   (.srt .vtt .ass .ssa, also name.en.srt) can be switched on from the Subtitles row of the Playback panel. A subtitle file dropped
#   on a playing video loads for that video and is never queued. Size and delay rows join the Subtitles row.
#   Lyrics: a .txt beside the song is the last source, "Show lyrics" and "Lyrics timing" rows in the Playback panel, files in
#   Windows-1252 are read as such.
#
# Usage:  python3 patch_queue_v100d.py [path to ffplay.c]      (default: ~/build/ffmpeg-6.1.1/fftools/ffplay.c)
# A second run changes nothing. A step that cannot be placed prints FAILED, and then nothing is written.
import os
import sys

path = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/build/ffmpeg-6.1.1/fftools/ffplay.c")
src = open(path, encoding="utf-8").read()
applied = already = failed = 0


def edit(label, old, new):
    """Replace old by new (old must be there exactly once). If new is already in the file the step was done before."""
    global src, applied, already, failed
    if new in src:
        already += 1
        print("already " + label)
    elif src.count(old) == 1:
        src = src.replace(old, new)
        applied += 1
        print("ok      " + label)
    else:
        failed += 1
        print("FAILED  %s (found %d times)" % (label, src.count(old)))


# ---------------------------------------------------------------------------------------------------------------------------------
# 1. Settings and forward declarations
# ---------------------------------------------------------------------------------------------------------------------------------
edit("setting variables",
     r'''static int     cfg_tab_pip_close = 0;''',
     r'''static int     cfg_sub_size = 1;            /* v100d: size of text subtitles: 0 = small, 1 = medium, 2 = large, 3 = extra large */
static int     cfg_show_lyrics = 1;         /* v100d: 1 = a song shows its lyrics when it has them */
static int     cfg_tab_pip_close = 0;''')

edit("settings file entries",
     r'''    { "tab_resume", ST_BOOL, &cfg_tab_resume, 1, 0, 1, 0,''',
     r'''    { "sub_size", ST_INT, &cfg_sub_size, 1, 0, 3, 0,
      "v100d: size of text subtitles: 0 = small, 1 = medium, 2 = large, 3 = extra large (a share of the picture height)" },
    { "show_lyrics", ST_BOOL, &cfg_show_lyrics, 1, 0, 1, 0,
      "v100d: 1 = a song shows its lyrics (from a .lrc or .txt file beside it, or from its own tags) when it has them, 0 = never" },
    { "tab_resume", ST_BOOL, &cfg_tab_resume, 1, 0, 1, 0,''')

edit("prototypes",
     r'''static void ui_ms_draw(VideoState *is);
''',
     r'''static void ui_ms_draw(VideoState *is);
/* v100d: timed text. The subtitle engine is written just before the Playback panel; the lyrics are written much later. */
static int ui_ly_n, ui_ly_timed;
static double ui_ly_delay;                      /* seconds: + shows the lines later */
static void ui_apl_say(const char *fmt, ...);
static void stream_cycle_channel(VideoState *is, int codec_type);
static void ui_st_free(VideoState *is);
static double ui_st_delay_of(VideoState *is);
static void ui_st_draw(VideoState *is, Frame *sp, double pts, const SDL_Rect *pic);
''')

edit("VideoState: the subtitle files of the video",
     r'''    char *filename;
    int width, height, xleft, ytop;''',
     r'''    char *filename;
    struct UiSt *st;            /* v100d: the subtitle files beside the video and the cues of the one in use (NULL until asked) */
    int width, height, xleft, ytop;''')

edit("stream_close frees them",
     r'''    sws_freeContext(is->sub_convert_ctx);
    av_free(is->filename);''',
     r'''    sws_freeContext(is->sub_convert_ctx);
    ui_st_free(is);                             /* v100d */
    av_free(is->filename);''')

# ---------------------------------------------------------------------------------------------------------------------------------
# 2. Text subtitles inside the file: keep them, draw them
# ---------------------------------------------------------------------------------------------------------------------------------
edit("video_image_display: a text subtitle is on from its time (plus the delay)",
     r'''            if (vp->pts >= sp->pts + ((float) sp->sub.start_display_time / 1000)) {
                if (!sp->uploaded) {''',
     r'''            if (vp->pts - ui_st_delay_of(is) >= sp->pts + ((float) sp->sub.start_display_time / 1000)) {
                if (sp->sub.format == 1) {      /* v100d: text: nothing to convert, ui_st_draw puts it on the picture */
                    sp->uploaded = 1;
                } else if (!sp->uploaded) {''')

edit("video_image_display: only bitmaps are copied from the texture",
     r'''    if (sp) {
#if USE_ONEPASS_SUBTITLE_RENDER''',
     r'''    if (sp && sp->sub.format == 0) {
#if USE_ONEPASS_SUBTITLE_RENDER''')

edit("video_image_display: draw the text on the picture",
     r'''#endif
    }
}

static inline int compute_mod(int a, int b)''',
     r'''#endif
    }
    if (!ui_has_cover(is) && !ui_flow_video(is))
        ui_st_draw(is, sp, vp->pts, &rect);     /* v100d: text subtitles, from the file itself or from a file beside the video */
}

static inline int compute_mod(int a, int b)''')

edit("video_refresh: a subtitle ends and starts with the delay too",
     r'''                    if (sp->serial != is->subtitleq.serial
                            || (is->vidclk.pts > (sp->pts + ((float) sp->sub.end_display_time / 1000)))
                            || (sp2 && is->vidclk.pts > (sp2->pts + ((float) sp2->sub.start_display_time / 1000))))
                    {
                        if (sp->uploaded) {''',
     r'''                    if (sp->serial != is->subtitleq.serial
                            || (is->vidclk.pts - ui_st_delay_of(is) > (sp->pts + ((float) sp->sub.end_display_time / 1000)))
                            || (sp2 && is->vidclk.pts - ui_st_delay_of(is) > (sp2->pts + ((float) sp2->sub.start_display_time / 1000))))
                    {
                        if (sp->uploaded && sp->sub.format == 0) {      /* v100d: (a text subtitle has no texture to clear) */''')

edit("subtitle_thread keeps text subtitles",
     r'''        if (got_subtitle && sp->sub.format == 0) {''',
     r'''        if (got_subtitle && (sp->sub.format == 0 || sp->sub.format == 1)) {     /* v100d: 1 = text (it was thrown away before) */''')

# ---------------------------------------------------------------------------------------------------------------------------------
# 3. The subtitle engine (written once, before the Playback panel)
# ---------------------------------------------------------------------------------------------------------------------------------
ENGINE = r'''/* ----- v100d: subtitles that are text. One list of cues (start, end, words) per video, filled from a .srt, .vtt, .ass or .ssa file that
   lies beside it (or was dropped on it). Once per picture the player asks "what is on at this time?" and draws the answer. The text
   tracks inside the video file come through the decoder and are drawn by the same painter. Nothing here needs libass. ----- */
#define UI_ST_FILES 8
#define UI_ST_MAXCUE 30000
#define UI_ST_LINES 8

typedef struct UiStCue {
    double t0, t1;              /* seconds */
    char *s;                    /* the words, the lines apart by \n */
} UiStCue;

typedef struct UiSt {
    char *file[UI_ST_FILES];    /* subtitle files beside the video (and the one that was dropped on it), full paths */
    int nfile, sel;             /* sel: the file in use, -1 = none */
    UiStCue *cue;               /* its cues, sorted by start */
    int ncue, cap;
    double delay;               /* seconds: + shows the words later */
    int scanned;                /* the folder was looked through */
} UiSt;

/* ---- text: UTF-8 or Windows-1252 ---- */
static int ui_utf8_ok(const unsigned char *s)
{
    int n;

    while (*s) {
        if (*s < 0x80) {
            s++;
            continue;
        }
        if (*s < 0xc2 || *s >= 0xf8)            /* never the first byte of a character */
            return 0;
        n = *s >= 0xf0 ? 3 : *s >= 0xe0 ? 2 : 1;
        for (s++; n > 0; n--, s++)
            if ((*s & 0xc0) != 0x80)
                return 0;
    }
    return 1;
}

static const unsigned short ui_cp1252[32] = {   /* what the bytes 0x80 to 0x9f mean in Windows-1252 */
    0x20ac, 0x81, 0x201a, 0x192, 0x201e, 0x2026, 0x2020, 0x2021, 0x2c6, 0x2030, 0x160, 0x2039, 0x152, 0x8d, 0x17d, 0x8f,
    0x90, 0x2018, 0x2019, 0x201c, 0x201d, 0x2022, 0x2013, 0x2014, 0x2dc, 0x2122, 0x161, 0x203a, 0x153, 0x9d, 0x17e, 0x178 };

/* In place: text that is not UTF-8 is taken as Windows-1252 (old .srt and .lrc files often are). size = the room buf has. */
static void ui_text_fix(char *buf, size_t size)
{
    const unsigned char *in = (const unsigned char *)buf;
    char *tmp;
    size_t i, o = 0;

    if (ui_utf8_ok(in))
        return;
    tmp = av_malloc(size);
    if (!tmp)
        return;
    for (i = 0; in[i] && o + 4 < size; i++) {
        unsigned c = in[i];

        if (c >= 0x80 && c < 0xa0)
            c = ui_cp1252[c - 0x80];
        if (c < 0x80) {
            tmp[o++] = c;
        } else if (c < 0x800) {
            tmp[o++] = 0xc0 | (c >> 6);
            tmp[o++] = 0x80 | (c & 63);
        } else {
            tmp[o++] = 0xe0 | (c >> 12);
            tmp[o++] = 0x80 | ((c >> 6) & 63);
            tmp[o++] = 0x80 | (c & 63);
        }
    }
    tmp[o] = 0;
    memcpy(buf, tmp, o + 1);
    av_free(tmp);
}

/* The words of one cue, cleaned: {\...} blocks and <i> style tags go, \N is a new line, a drawing (\p1) is dropped altogether */
static void ui_st_clean(const char *in, char *out, size_t size)
{
    size_t o = 0;
    int draw = 0;

    while (*in && o + 2 < size) {
        if (*in == '{') {
            const char *e = strchr(in, '}'), *p;

            if (e) {
                for (p = in; p + 2 < e; p++)
                    if (p[0] == '\\' && p[1] == 'p' && p[2] >= '1' && p[2] <= '9')
                        draw = 1;
                in = e + 1;
                continue;
            }
        } else if (*in == '\\' && (in[1] == 'N' || in[1] == 'n')) {
            out[o++] = '\n';
            in += 2;
            continue;
        } else if (*in == '\\' && in[1] == 'h') {
            out[o++] = ' ';
            in += 2;
            continue;
        } else if (*in == '<' && (in[1] == '/' || (in[1] >= 'a' && in[1] <= 'z') || (in[1] >= 'A' && in[1] <= 'Z'))) {
            const char *e = strchr(in, '>');

            if (e && e - in < 60) {             /* <i> </i> <b> <font color="..."> */
                in = e + 1;
                continue;
            }
        } else if (*in == '\r') {
            in++;
            continue;
        }
        out[o++] = *in++;
    }
    while (o && (out[o - 1] == '\n' || out[o - 1] == ' '))
        o--;
    out[o] = 0;
    if (draw)
        out[0] = 0;
}

/* "1:02:03.45", "00:01,500", "01:02.250" > seconds. Returns 1 if there was a time. */
static int ui_st_time(const char *p, double *t, const char **end)
{
    int a[3], n = 0;
    char *e;
    double frac = 0, sc = 0.1;

    while (n < 3) {
        a[n++] = (int)strtol(p, &e, 10);
        if (e == p)
            return 0;
        p = e;
        if (*p == ':')
            p++;
        else
            break;
    }
    if (n < 2)
        return 0;
    if (*p == '.' || *p == ',')
        for (p++; *p >= '0' && *p <= '9'; p++, sc /= 10)
            frac += (*p - '0') * sc;
    *t = n == 3 ? a[0] * 3600.0 + a[1] * 60.0 + a[2] + frac : a[0] * 60.0 + a[1] + frac;
    if (end)
        *end = p;
    return 1;
}

static void ui_st_add(UiSt *s, double t0, double t1, const char *raw)
{
    char clean[1024];

    ui_st_clean(raw, clean, sizeof(clean));
    if (!clean[0] || s->ncue >= UI_ST_MAXCUE)
        return;
    if (s->ncue >= s->cap) {
        UiStCue *n = av_realloc(s->cue, (s->cap ? s->cap * 2 : 256) * sizeof(UiStCue));

        if (!n)
            return;
        s->cue = n;
        s->cap = s->cap ? s->cap * 2 : 256;
    }
    s->cue[s->ncue].t0 = t0;
    s->cue[s->ncue].t1 = FFMAX(t1, t0);
    s->cue[s->ncue].s = av_strdup(clean);
    if (s->cue[s->ncue].s)
        s->ncue++;
}

static void ui_st_free_cues(UiSt *s)
{
    int i;

    for (i = 0; i < s->ncue; i++)
        av_free(s->cue[i].s);
    s->ncue = 0;
}

static int ui_st_cmp(const void *a, const void *b)
{
    double d = ((const UiStCue *)a)->t0 - ((const UiStCue *)b)->t0;

    return d < 0 ? -1 : d > 0;
}

/* .srt and .vtt: a line with "-->" holds the times, the lines under it up to a blank one are the words */
static void ui_st_parse_srt(UiSt *s, char *p)
{
    char *next, *arrow, body[1024];
    double t0, t1;
    size_t l;

    while (p && *p) {
        next = strchr(p, '\n');
        if (next)
            *next++ = 0;
        arrow = strstr(p, "-->");
        if (arrow && ui_st_time(p + strspn(p, " \t"), &t0, NULL) && ui_st_time(arrow + 3 + strspn(arrow + 3, " \t"), &t1, NULL)) {
            body[0] = 0;
            for (p = next; p && *p; p = next) {
                next = strchr(p, '\n');
                if (next)
                    *next++ = 0;
                l = strlen(p);
                if (l && p[l - 1] == '\r')
                    p[--l] = 0;
                if (!l)
                    break;                      /* the blank line ends the cue */
                if (strlen(body) + l + 2 < sizeof(body)) {
                    if (body[0])
                        strcat(body, "\n");
                    strcat(body, p);
                }
            }
            ui_st_add(s, t0, t1, body);
            p = next;
            continue;
        }
        p = next;
    }
}

/* .ass and .ssa: the Dialogue lines of [Events], the columns as the Format line says (the usual ones if it is missing) */
static void ui_st_parse_ass(UiSt *s, char *p)
{
    int istart = 1, iend = 2, itext = 9, nf = 10, events = 0, k;
    char *next, *f[16], *q;
    double t0, t1;

    while (p && *p) {
        next = strchr(p, '\n');
        if (next)
            *next++ = 0;
        if (*p == '[') {
            events = !av_strncasecmp(p, "[Events]", 8);
        } else if (events && !av_strncasecmp(p, "Format:", 7)) {
            int a = -1, b = -1, c = -1;

            for (k = 0, q = p + 7; q; k++) {
                while (*q == ' ')
                    q++;
                if (!av_strncasecmp(q, "Start", 5))
                    a = k;
                else if (!av_strncasecmp(q, "End", 3))
                    b = k;
                else if (!av_strncasecmp(q, "Text", 4))
                    c = k;
                q = strchr(q, ',');
                if (q)
                    q++;
            }
            if (a >= 0 && b >= 0 && c >= 0 && k <= 16) {
                istart = a;
                iend = b;
                itext = c;
                nf = k;
            }
        } else if (events && !av_strncasecmp(p, "Dialogue:", 9)) {
            for (k = 0, q = p + 9; k < nf - 1; k++) {
                f[k] = q;
                q = strchr(q, ',');
                if (!q)
                    break;
                *q++ = 0;
            }
            if (q && k == nf - 1 && itext < nf) {
                f[k] = q;                       /* the last column (the words) is the rest of the line, commas and all */
                if (ui_st_time(f[istart] + strspn(f[istart], " "), &t0, NULL) && ui_st_time(f[iend] + strspn(f[iend], " "), &t1, NULL))
                    ui_st_add(s, t0, t1, f[itext]);
            }
        }
        p = next;
    }
}

/* Read a subtitle file into the cue list. Returns how many cues it holds. */
static int ui_st_load(UiSt *s, const char *file)
{
    FILE *f = fopen(file, "rb");
    const char *dot = strrchr(file, '.');
    char *buf, *text;
    long n;
    size_t cap;

    ui_st_free_cues(s);
    if (!f)
        return 0;
    fseek(f, 0, SEEK_END);
    n = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (n <= 0 || n > 3 * 1024 * 1024) {
        fclose(f);
        return 0;
    }
    cap = (size_t)n * 3 + 8;                    /* room for text that grows when it is turned into UTF-8 */
    buf = av_malloc(cap);
    if (!buf) {
        fclose(f);
        return 0;
    }
    n = (long)fread(buf, 1, n, f);
    fclose(f);
    buf[n] = 0;
    text = buf;
    if (!strncmp(text, "\xef\xbb\xbf", 3))
        text += 3;
    ui_text_fix(text, cap - (size_t)(text - buf));
    if (dot && (!av_strcasecmp(dot, ".ass") || !av_strcasecmp(dot, ".ssa")))
        ui_st_parse_ass(s, text);
    else
        ui_st_parse_srt(s, text);
    av_free(buf);
    if (s->ncue > 1)
        qsort(s->cue, s->ncue, sizeof(UiStCue), ui_st_cmp);
    return s->ncue;
}

/* ---- the files beside a video ---- */
static int ui_st_ext_ok(const char *name)
{
    const char *dot = strrchr(name, '.');

    return dot && (!av_strcasecmp(dot, ".srt") || !av_strcasecmp(dot, ".vtt") || !av_strcasecmp(dot, ".ass") || !av_strcasecmp(dot, ".ssa"));
}

static int ui_st_real_video(VideoState *is)     /* a picture that is not cover art */
{
    return is && is->video_st && !(is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC);
}

static UiSt *ui_st_get(VideoState *is)
{
    if (!is->st) {
        is->st = av_mallocz(sizeof(UiSt));
        if (is->st)
            is->st->sel = -1;
    }
    return is->st;
}

static void ui_st_free(VideoState *is)
{
    int i;

    if (!is->st)
        return;
    ui_st_free_cues(is->st);
    av_free(is->st->cue);
    for (i = 0; i < is->st->nfile; i++)
        av_free(is->st->file[i]);
    av_freep(&is->st);
}

static double ui_st_delay_of(VideoState *is)
{
    return is && is->st ? is->st->delay : 0.0;
}

static int ui_st_nfile(VideoState *is)
{
    return is && is->st ? is->st->nfile : 0;
}

static void ui_st_addfile(UiSt *s, char *full)  /* the list stays in alphabetical order */
{
    int j;

    if (s->nfile >= UI_ST_FILES) {
        av_free(full);
        return;
    }
    for (j = s->nfile; j > 0 && strcmp(s->file[j - 1], full) > 0; j--)
        s->file[j] = s->file[j - 1];
    s->file[j] = full;
    s->nfile++;
}

/* Look through the folder of the video for name.srt, name.en.srt, name.vtt, name.ass, name.ssa */
static void ui_st_scan(VideoState *is, UiSt *s)
{
    char dir[4096], base[512];
    const char *slash, *name, *dot;
    struct dirent *de;
    DIR *d;
    size_t bl;

    if (!is->filename || strstr(is->filename, "://"))
        return;
    slash = strrchr(is->filename, '/');
    name = slash ? slash + 1 : is->filename;
    if (!slash)
        snprintf(dir, sizeof(dir), ".");
    else if (slash == is->filename)
        snprintf(dir, sizeof(dir), "/");
    else
        snprintf(dir, sizeof(dir), "%.*s", (int)(slash - is->filename), is->filename);
    dot = strrchr(name, '.');
    bl = dot && dot != name ? (size_t)(dot - name) : strlen(name);
    snprintf(base, sizeof(base), "%.*s", (int)FFMIN(bl, sizeof(base) - 1), name);
    bl = strlen(base);
    d = opendir(dir);
    if (!d)
        return;
    while ((de = readdir(d))) {
        if (!strncmp(de->d_name, base, bl) && de->d_name[bl] == '.' && ui_st_ext_ok(de->d_name)) {
            char *full = av_asprintf("%s/%s", dir, de->d_name);

            if (full)
                ui_st_addfile(s, full);
        }
    }
    closedir(d);
}

/* Switch to file i: a subtitle stream inside the video goes off, the file's cues are read */
static void ui_st_open(VideoState *is, int i)
{
    UiSt *s = ui_st_get(is);
    const char *slash;

    if (!s || i < 0 || i >= s->nfile)
        return;
    if (is->subtitle_stream >= 0) {
        stream_component_close(is, is->subtitle_stream);
        is->last_subtitle_stream = -1;
    }
    s->sel = i;
    if (!ui_st_load(s, s->file[i])) {
        slash = strrchr(s->file[i], '/');
        ui_apl_say("No subtitles found in %s", slash ? slash + 1 : s->file[i]);
    }
    is->force_refresh = 1;
}

/* The list of the video is looked through once; a video with no subtitles of its own shows the first file beside it */
static UiSt *ui_st_ready(VideoState *is)
{
    UiSt *s = ui_st_get(is);

    if (s && !s->scanned) {
        s->scanned = 1;
        ui_st_scan(is, s);
        if (s->nfile && !is->subtitle_st && !subtitle_disable && ui_st_real_video(is))
            ui_st_open(is, 0);
    }
    return s;
}

/* The Subtitles row: the streams inside the video, then the files beside it, then off */
static void ui_st_cycle(VideoState *is)
{
    UiSt *s = ui_st_ready(is);
    int old = is->subtitle_stream, inside = 0, i;

    if (!s)
        return;
    if (s->sel >= 0) {                          /* a file is on: the next file, or off */
        if (s->sel + 1 < s->nfile) {
            ui_st_open(is, s->sel + 1);
        } else {
            s->sel = -1;
            ui_st_free_cues(s);
            is->force_refresh = 1;
        }
        return;
    }
    for (i = 0; i < (int)is->ic->nb_streams; i++)
        if (is->ic->streams[i]->codecpar->codec_type == AVMEDIA_TYPE_SUBTITLE)
            inside++;
    stream_cycle_channel(is, AVMEDIA_TYPE_SUBTITLE);
    if (is->subtitle_stream < 0 && s->nfile > 0 && (old >= 0 || !inside))
        ui_st_open(is, 0);                      /* after the last stream inside (or when there is none): the first file */
}

/* A subtitle file dropped on a playing video: it is kept in the list and shown */
static void ui_st_drop(VideoState *is, const char *file)
{
    UiSt *s = ui_st_ready(is);
    int i;

    if (!s)
        return;
    for (i = 0; i < s->nfile; i++)
        if (!strcmp(s->file[i], file)) {
            ui_st_open(is, i);
            return;
        }
    if (s->nfile >= UI_ST_FILES) {              /* the list is full: the last place is given up */
        av_freep(&s->file[UI_ST_FILES - 1]);
        s->nfile--;
    }
    ui_st_addfile(s, av_strdup(file));
    for (i = 0; i < s->nfile; i++)
        if (!strcmp(s->file[i], file))
            ui_st_open(is, i);
}

/* What the Subtitles row says when a file is on */
static int ui_st_name(VideoState *is, char *out, size_t size)
{
    const char *slash;

    if (!is || !is->st || is->st->sel < 0 || is->st->sel >= is->st->nfile)
        return 0;
    slash = strrchr(is->st->file[is->st->sel], '/');
    snprintf(out, size, "%s", slash ? slash + 1 : is->st->file[is->st->sel]);
    return 1;
}

/* Is what shows text (a file, or a text track inside the video)? Then size and delay mean something. */
static int ui_st_is_text(VideoState *is)
{
    const AVCodecDescriptor *cd;

    if (!is)
        return 0;
    if (is->st && is->st->sel >= 0)
        return 1;
    cd = is->subtitle_st ? avcodec_descriptor_get(is->subtitle_st->codecpar->codec_id) : NULL;
    return cd && (cd->props & AV_CODEC_PROP_TEXT_SUB);
}

/* The words of an ASS dialogue line the decoder made: after the 8 commas of "ReadOrder,Layer,Style,Name,MarginL,MarginR,MarginV,Effect,"
   (9 when the line starts with "Dialogue:") */
static const char *ui_st_ass_words(const char *ass)
{
    int n, want = !strncmp(ass, "Dialogue:", 9) ? 9 : 8;

    for (n = 0; *ass && n < want; ass++)
        if (*ass == ',')
            n++;
    return ass;
}

/* ---- drawing: the words in a soft dark box, bottom centre, lifted while the bar is up ---- */
static char ui_stc_key[1200];                   /* what the lines below were made for */
static int ui_stc_n;
static struct { SDL_Texture *tex; int w, h; } ui_stc[UI_ST_LINES];

static void ui_st_line(TTF_Font *font, const char *s)
{
    SDL_Color white = { 255, 255, 255, 255 };
    SDL_Surface *sf;

    if (!*s || ui_stc_n >= UI_ST_LINES)
        return;
    sf = TTF_RenderUTF8_Blended(font, s, white);
    if (!sf)
        return;
    ui_stc[ui_stc_n].tex = SDL_CreateTextureFromSurface(renderer, sf);
    ui_stc[ui_stc_n].w = sf->w;
    ui_stc[ui_stc_n].h = sf->h;
    ui_stc_n++;
    SDL_FreeSurface(sf);
}

/* Break the text into lines that fit maxw (at the spaces), one texture per line */
static void ui_st_layout(const char *text, int px, int maxw)
{
    TTF_Font *font = ui_font(px);
    char par[1024], line[1024], trial[1100];
    const char *p = text, *w;
    int i, tw, th;

    for (i = 0; i < ui_stc_n; i++)
        if (ui_stc[i].tex)
            SDL_DestroyTexture(ui_stc[i].tex);
    ui_stc_n = 0;
    if (!font)
        return;
    while (*p && ui_stc_n < UI_ST_LINES) {
        size_t n = strcspn(p, "\n");

        snprintf(par, sizeof(par), "%.*s", (int)n, p);
        p += n;
        if (*p == '\n')
            p++;
        line[0] = 0;
        for (w = par; *w; ) {
            const char *sp = strchr(w, ' ');
            size_t wl = sp ? (size_t)(sp - w) : strlen(w);

            snprintf(trial, sizeof(trial), "%s%s%.*s", line, line[0] ? " " : "", (int)wl, w);
            if (line[0] && !TTF_SizeUTF8(font, trial, &tw, &th) && tw > maxw) {
                ui_st_line(font, line);         /* it does not fit: the line so far is done, the word starts the next */
                line[0] = 0;
                continue;
            }
            snprintf(line, sizeof(line), "%s", trial);
            w += wl;
            while (*w == ' ')
                w++;
        }
        ui_st_line(font, line);
    }
}

static void ui_st_paint(VideoState *is, const SDL_Rect *pic, const char *text)
{
    static const double pct[4] = { 0.036, 0.046, 0.060, 0.080 };    /* S, M, L, XL: a share of the picture height */
    static double bt = 0.0;
    char key[1200];
    int px = av_clip((int)(pic->h * pct[av_clip(cfg_sub_size, 0, 3)]) & ~1, 14, 96);
    int maxw = pic->w * 9 / 10, i, lh, pad = px / 3, y;
    double want = pic->y + pic->h - pic->h * 0.05;

    if (!cursor_hidden && UI_ON(is))            /* the bar is up: the words stay above it */
        want = FFMIN(want, is->height - UI_BAR_GLASS - 10.0);
    if (fabs(want - bt) > 200.0)
        bt = want;
    bt += (want - bt) * 0.3;
    if (fabs(want - bt) < 0.5)
        bt = want;
    snprintf(key, sizeof(key), "%d|%d|%s", px, maxw, text);
    if (strcmp(key, ui_stc_key)) {
        snprintf(ui_stc_key, sizeof(ui_stc_key), "%s", key);
        ui_st_layout(text, px, maxw);
    }
    if (!ui_stc_n)
        return;
    lh = ui_stc[0].h;
    y = (int)bt - ui_stc_n * lh;
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    for (i = 0; i < ui_stc_n; i++, y += lh) {
        SDL_Rect box = { pic->x + (pic->w - ui_stc[i].w) / 2 - pad, y, ui_stc[i].w + 2 * pad, ui_stc[i].h };
        SDL_Rect dst = { box.x + pad, y, ui_stc[i].w, ui_stc[i].h };

        SDL_SetRenderDrawColor(renderer, 0, 0, 0, 150);
        ui_rr_fill(&box, pad);
        SDL_RenderCopy(renderer, ui_stc[i].tex, NULL, &dst);
    }
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
}

/* Called for every picture of a video: sp = the text subtitle of the file itself that is on (or NULL), pts = the picture's time */
static void ui_st_draw(VideoState *is, Frame *sp, double pts, const SDL_Rect *pic)
{
    UiSt *s;
    char text[1024] = "", line[512];
    int i, lo, hi, k;
    double t;

    if (!ui_st_real_video(is) || pic->w < 64 || pic->h < 48)
        return;
    s = ui_st_ready(is);
    if (sp && sp->sub.format == 1) {
        for (i = 0; i < (int)sp->sub.num_rects; i++) {
            AVSubtitleRect *r = sp->sub.rects[i];
            const char *w = r->type == SUBTITLE_ASS && r->ass ? ui_st_ass_words(r->ass) : r->type == SUBTITLE_TEXT ? r->text : NULL;

            if (!w)
                continue;
            ui_st_clean(w, line, sizeof(line));
            if (line[0] && strlen(text) + strlen(line) + 2 < sizeof(text)) {
                if (text[0])
                    strcat(text, "\n");
                strcat(text, line);
            }
        }
    } else if (s && s->sel >= 0 && s->ncue) {
        t = pts - s->delay;
        lo = 0;
        hi = s->ncue;                           /* lo = the first cue that starts after t */
        while (lo < hi) {
            k = (lo + hi) / 2;
            if (s->cue[k].t0 <= t)
                lo = k + 1;
            else
                hi = k;
        }
        for (k = FFMAX(lo - 4, 0); k < lo; k++)     /* the few before it that may still be on (cues can overlap) */
            if (t < s->cue[k].t1 && strlen(text) + strlen(s->cue[k].s) + 2 < sizeof(text)) {
                if (text[0])
                    strcat(text, "\n");
                strcat(text, s->cue[k].s);
            }
    }
    if (text[0])
        ui_st_paint(is, pic, text);
}

'''

edit("the subtitle engine",
     r'''/* ----- v92: the rows of the Playback panel, top to bottom.''',
     ENGINE + r'''/* ----- v92: the rows of the Playback panel, top to bottom.''')

# ---------------------------------------------------------------------------------------------------------------------------------
# 4. The Playback panel: the Subtitles row follows the files, size and delay rows, the lyrics rows
# ---------------------------------------------------------------------------------------------------------------------------------
edit("panel: more rows fit",
     r'''#define UI_PB_MAXR  14''',
     r'''#define UI_PB_MAXR  18''')

edit("panel: new row types",
     r'''enum { UI_PB_XF, UI_PB_SLEEP, UI_PB_TRANSPORT, UI_PB_AUDIO, UI_PB_VIDEO, UI_PB_SUB, UI_PB_TABHEAD, UI_PB_OPT, UI_PB_SPEED };''',
     r'''enum { UI_PB_XF, UI_PB_SLEEP, UI_PB_TRANSPORT, UI_PB_AUDIO, UI_PB_VIDEO, UI_PB_SUB, UI_PB_TABHEAD, UI_PB_OPT, UI_PB_SPEED,
       UI_PB_STSIZE, UI_PB_STDLY, UI_PB_LYON, UI_PB_LYDLY };      /* v100d: subtitle size and delay, show lyrics, lyrics timing */''')

edit("panel: the rows",
     r'''    if (ui_pb_count(is, AVMEDIA_TYPE_SUBTITLE) >= 1)        /* subtitles can also be switched off */
        ui_pb_add(r, &n, UI_PB_SUB, 0, UI_PB_ROW);''',
     r'''    if (ui_pb_count(is, AVMEDIA_TYPE_SUBTITLE) >= 1 || ui_st_nfile(is) > 0) {   /* subtitles can also be switched off (v100d: or a file beside the video) */
        ui_pb_add(r, &n, UI_PB_SUB, 0, UI_PB_ROW);
        if (ui_st_is_text(is)) {                                /* v100d: size and delay only mean something for text */
            ui_pb_add(r, &n, UI_PB_STSIZE, 0, UI_PB_ROW);
            ui_pb_add(r, &n, UI_PB_STDLY, 0, UI_PB_ROW);
        }
    }
    if (ui_ms_on && ui_ly_n > 0) {                              /* v100d: the song on the music screen has lyrics */
        ui_pb_add(r, &n, UI_PB_LYON, 0, UI_PB_ROW);
        if (ui_ly_timed && cfg_show_lyrics)
            ui_pb_add(r, &n, UI_PB_LYDLY, 0, UI_PB_ROW);
    }''')

edit("panel: the Subtitles row says the file that is on",
     r'''    AVDictionaryEntry *e;

    if (!is->ic || idx < 0 || idx >= (int)is->ic->nb_streams) {
        snprintf(out, size, "Off");''',
     r'''    AVDictionaryEntry *e;

    if (type == AVMEDIA_TYPE_SUBTITLE && ui_st_name(is, out, size))     /* v100d: a file beside the video is on */
        return;
    if (!is->ic || idx < 0 || idx >= (int)is->ic->nb_streams) {
        snprintf(out, size, "Off");''')

PANEL_ROWS = r'''/* ----- v100d: the extra rows of the panel: subtitle size and delay, show lyrics, lyrics timing ----- */
static const char *const ui_st_sizes[4] = { "Small", "Medium", "Large", "Extra large" };

static void ui_pb_step_geom(const SDL_Rect *r, SDL_Rect *minus, SDL_Rect *plus)    /* the - and + buttons of a delay row */
{
    *plus = (SDL_Rect){ r->x + r->w - 20 - 34, r->y + 5, 34, r->h - 10 };
    *minus = (SDL_Rect){ plus->x - 96 - 34, r->y + 5, 34, r->h - 10 };
}

static double ui_pb_delay_get(int type)
{
    return type == UI_PB_LYDLY ? ui_ly_delay : ui_st_delay_of(cur_tab->is);
}

static void ui_pb_delay_add(int type, double d)        /* in steps of 0.1 s, a toast says where it is */
{
    double v = av_clipd(floor((ui_pb_delay_get(type) + d) * 10.0 + 0.5) / 10.0, -30.0, 30.0);
    UiSt *s;

    if (type == UI_PB_LYDLY)
        ui_ly_delay = v;
    else if (cur_tab->is && (s = ui_st_get(cur_tab->is)))
        s->delay = v;
    ui_apl_say("%s %+.1f s", type == UI_PB_LYDLY ? "Lyrics timing" : "Subtitle delay", v);
    if (cur_tab->is)
        cur_tab->is->force_refresh = 1;
}

static void ui_pb_extra(const SDL_Rect *r, int type, int hot)
{
    int cy = r->y + r->h / 2, mx, my;
    SDL_Rect b = { r->x + 10, r->y + 3, r->w - 20, r->h - 6 }, mn, pl, sw, kn;
    char val[40];

    if (hot) {
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 22);
        ui_pill(&b);
    }
    ui_label(r->x + 20, cy, type == UI_PB_STSIZE ? "Subtitle size" : type == UI_PB_STDLY ? "Subtitle delay" :
             type == UI_PB_LYON ? "Show lyrics" : "Lyrics timing", 18, 240, 240, 240, hot ? 255 : 220);
    if (type == UI_PB_STSIZE) {
        const char *v = ui_st_sizes[av_clip(cfg_sub_size, 0, 3)];

        ui_label(r->x + r->w - 20 - ui_text_width(v, 16), cy, v, 16, 200, 200, 200, 230);
    } else if (type == UI_PB_LYON) {            /* a switch, like the options of the tab */
        sw.w = 40;
        sw.h = 20;
        sw.x = r->x + r->w - 20 - sw.w;
        sw.y = cy - sw.h / 2;
        if (cfg_show_lyrics)
            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 235);
        else
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 70);
        ui_pill(&sw);
        kn.w = 14;
        kn.h = 14;
        kn.y = cy - kn.h / 2;
        kn.x = cfg_show_lyrics ? sw.x + sw.w - kn.w - 3 : sw.x + 3;
        SDL_SetRenderDrawColor(renderer, 245, 245, 245, 255);
        ui_pill(&kn);
    } else {                                    /* - 0.0 s + */
        SDL_GetMouseState(&mx, &my);
        ui_pb_step_geom(r, &mn, &pl);
        if (ui_pf_in(&mn, mx, my) || ui_pf_in(&pl, mx, my)) {
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 40);
            ui_pill(ui_pf_in(&mn, mx, my) ? &mn : &pl);
        }
        snprintf(val, sizeof(val), "%+.1f s", ui_pb_delay_get(type));
        ui_label_c(mn.x + mn.w + 48, cy, val, 16, 200, 200, 200, 230);
        ui_label_c(mn.x + mn.w / 2, cy, "-", 22, 240, 240, 240, 230);
        ui_label_c(pl.x + pl.w / 2, cy, "+", 22, 240, 240, 240, 230);
    }
}

static void ui_pb_extra_click(SDL_Rect *r, int type, int x, int y)
{
    SDL_Rect mn, pl;

    if (type == UI_PB_STSIZE) {
        cfg_sub_size = (cfg_sub_size + 1) % 4;
        settings_save();
    } else if (type == UI_PB_LYON) {
        cfg_show_lyrics = !cfg_show_lyrics;
        settings_save();
    } else {
        ui_pb_step_geom(r, &mn, &pl);
        if (ui_pf_in(&mn, x, y))
            ui_pb_delay_add(type, -0.1);
        else if (ui_pf_in(&pl, x, y))
            ui_pb_delay_add(type, 0.1);
        else if (x < mn.x)
            ui_pb_delay_add(type, -ui_pb_delay_get(type));      /* a click on the name: back to 0 */
    }
}

static void ui_pb_draw(int ww, int wh)
{'''

edit("panel: the extra rows",
     r'''static void ui_pb_draw(int ww, int wh)
{''',
     PANEL_ROWS)

edit("panel: draw the extra rows",
     r'''        case UI_PB_OPT:
            ui_pb_option(&r, rows[i].idx, hot);
            break;
        default:                                /* the track rows */''',
     r'''        case UI_PB_OPT:
            ui_pb_option(&r, rows[i].idx, hot);
            break;
        case UI_PB_STSIZE:                      /* v100d */
        case UI_PB_STDLY:
        case UI_PB_LYON:
        case UI_PB_LYDLY:
            ui_pb_extra(&r, rows[i].type, hot);
            break;
        default:                                /* the track rows */''')

edit("panel: click on the Subtitles row and the extra rows",
     r'''        case UI_PB_SUB:
            if (is)
                stream_cycle_channel(is, ui_pb_avtype(rows[i].type));       /* the next stream (after the last subtitles: off) */
            break;''',
     r'''        case UI_PB_SUB:
            if (is && rows[i].type == UI_PB_SUB)
                ui_st_cycle(is);                /* v100d: the streams inside the video, then the files beside it, then off */
            else if (is)
                stream_cycle_channel(is, ui_pb_avtype(rows[i].type));       /* the next stream (after the last subtitles: off) */
            break;
        case UI_PB_STSIZE:                      /* v100d */
        case UI_PB_STDLY:
        case UI_PB_LYON:
        case UI_PB_LYDLY:
            ui_pb_extra_click(&r, rows[i].type, x, y);
            break;''')

edit("panel: the wheel on a delay row",
     r'''        else if (rows[i].type == UI_PB_TRANSPORT && is)
            update_volume(is, y > 0 ? 1 : -1, 0);''',
     r'''        else if (rows[i].type == UI_PB_STDLY || rows[i].type == UI_PB_LYDLY)
            ui_pb_delay_add(rows[i].type, y > 0 ? 0.1 : -0.1);      /* v100d */
        else if (rows[i].type == UI_PB_TRANSPORT && is)
            update_volume(is, y > 0 ? 1 : -1, 0);''')

# ---------------------------------------------------------------------------------------------------------------------------------
# 5. A subtitle file dropped on the player
# ---------------------------------------------------------------------------------------------------------------------------------
edit("drop: a subtitle file goes to the video that plays",
     r'''    path = ev->drop.file;
    if (!path)
        return;
    kind = ui_drop_kind(path);''',
     r'''    path = ev->drop.file;
    if (!path)
        return;
    if (ui_st_ext_ok(path)) {                   /* v100d: a subtitle file is never queued: it loads for the video that plays */
        if (shown && ui_st_real_video(shown))
            ui_st_drop(shown, path);
        else
            ui_apl_say("Subtitle files go to a video that is playing");
        SDL_free(path);
        return;
    }
    kind = ui_drop_kind(path);''')

# ---------------------------------------------------------------------------------------------------------------------------------
# 6. Lyrics: a .txt beside the song, Windows-1252 text, the timing and the switch
# ---------------------------------------------------------------------------------------------------------------------------------
edit("lyrics: the file names",
     r'''const char *dot = strrchr(path, '.'), *ext[2] = { ".lrc", ".LRC" };''',
     r'''const char *dot = strrchr(path, '.'), *ext[4] = { ".lrc", ".LRC", ".txt", ".TXT" };''')

edit("lyrics: timing starts at 0 for a new song",
     r'''    ui_ly_man = ui_ly_at = 0;
    av_strlcpy(ui_ly_path, path, sizeof(ui_ly_path));''',
     r'''    ui_ly_man = ui_ly_at = 0;
    ui_ly_delay = 0;                            /* v100d */
    av_strlcpy(ui_ly_path, path, sizeof(ui_ly_path));''')

edit("lyrics: the .txt is the last source",
     r'''        if (!e)
            return;
        av_strlcpy(buf, e->value, sizeof(buf));
    }
    ui_ly_parse(buf);''',
     r'''        if (e) {
            av_strlcpy(buf, e->value, sizeof(buf));
        } else {                                /* v100d: last, a .txt beside the song (plain words, no times) */
            for (i = 2; i < 4 && !f; i++) {
                snprintf(file, sizeof(file), "%.*s%s", n, path, ext[i]);
                f = fopen(file, "rb");
            }
            if (!f)
                return;
            n = fread(buf, 1, sizeof(buf) - 1, f);
            fclose(f);
            buf[n] = 0;
        }
    }
    ui_text_fix(buf, sizeof(buf));              /* v100d: Windows-1252 text becomes UTF-8 */
    ui_ly_parse(buf);''')

edit("lyrics: the switch",
     r'''    if (!ui_ly_n || h < lh * 2) {''',
     r'''    if (!cfg_show_lyrics || !ui_ly_n || h < lh * 2) {          /* v100d: Show lyrics off: nothing is drawn */''')

edit("lyrics: the timing",
     r'''            while (cur + 1 < ui_ly_n && ui_ly[cur + 1].t <= pos + 0.15)''',
     r'''            while (cur + 1 < ui_ly_n && ui_ly[cur + 1].t <= pos - ui_ly_delay + 0.15)       /* v100d: the timing row */''')

# ---------------------------------------------------------------------------------------------------------------------------------
print("")
print("%d applied, %d already there, %d FAILED" % (applied, already, failed))
if failed:
    print("Nothing was written: %s is as it was." % path)
    sys.exit(1)
if applied:
    open(path, "w", encoding="utf-8").write(src)
    print("Wrote " + path)
