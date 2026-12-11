#!/usr/bin/env python3
# v100: lyrics on the music screen (.lrc beside the song, or in its tags; nothing online). Run from ~/build/ffmpeg-6.1.1
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8", errors="surrogateescape").read()
if "ui_ly_draw" in s:
    sys.exit("Already applied")
if "ui_ms_go" not in s:
    sys.exit("Apply v99f first")

def patch(old, new, label):
    global s
    n = s.count(old)
    if n != 1:
        sys.exit("FAILED (%s): found %d times, nothing written" % (label, n))
    s = s.replace(old, new)
    print("ok:", label)

patch("static void ui_ms_draw(VideoState *is)\n{\n    static int last_vol", r'''/* v100: lyrics */
#define UI_LY_LINES 600
#define UI_LY_ROWS 1200
static struct { double t; char *s; } ui_ly[UI_LY_LINES];
static struct { SDL_Texture *tex; int w, h, line; } ui_lyr[UI_LY_ROWS];
static int ui_ly_n, ui_ly_nr, ui_ly_timed, ui_ly_w, ui_ly_px;
static char ui_ly_path[4096];
static SDL_Rect ui_ly_area;
static double ui_ly_man, ui_ly_at;
static int64_t ui_ly_man_t;

static void ui_ly_unlayout(void)
{
    int i;

    for (i = 0; i < ui_ly_nr; i++)
        if (ui_lyr[i].tex)
            SDL_DestroyTexture(ui_lyr[i].tex);
    ui_ly_nr = ui_ly_w = 0;
}

static int ui_ly_cmp(const void *a, const void *b)
{
    double d = *(const double *)a - *(const double *)b;

    return d < 0 ? -1 : d > 0;
}

/* LRC or plain text. With any time stamp in it, only the stamped lines count. */
static void ui_ly_parse(char *text)
{
    char *p, *next;
    double off = 0, t[16], sec;
    int pass, m, nt, i, timed = 0;

    if (!strncmp(text, "\xef\xbb\xbf", 3))
        text += 3;
    for (p = text; (p = strchr(p, '[')); p++)
        if (sscanf(p, "[%d:%lf", &m, &sec) == 2)
            timed = 1;
    for (pass = 0, p = text; p && *p && ui_ly_n < UI_LY_LINES; p = next, pass++) {
        next = strpbrk(p, "\r\n");
        if (next) {
            int cr = *next == '\r';

            *next++ = 0;
            if (cr && *next == '\n')
                next++;
        }
        for (nt = 0; *p == '[' && strchr(p, ']'); p = strchr(p, ']') + 1) {
            if (sscanf(p, "[%d:%lf", &m, &sec) == 2) {
                if (nt < 16)
                    t[nt++] = m * 60 + sec;
            } else if (!av_strncasecmp(p, "[offset:", 8)) {
                off = atof(p + 8) / 1000.0;
            } else {
                i = strspn(p + 1, "abcdefghijklmnopqrstuvwxyz#");
                if (!i || p[1 + i] != ':')
                    break;                      /* "[Chorus]" is part of the words */
            }
        }
        if (timed) {                            /* word by word stamps, <00:12.34>, go */
            char *a = p, *b = p;

            while (*a) {
                if (*a == '<' && a[1] >= '0' && a[1] <= '9' && strchr(a, '>'))
                    a = strchr(a, '>') + 1;
                else
                    *b++ = *a++;
            }
            *b = 0;
        }
        while (*p == ' ')
            p++;
        for (i = 0; i < (timed ? nt : 1) && ui_ly_n < UI_LY_LINES; i++) {
            ui_ly[ui_ly_n].t = timed ? FFMAX(t[i] - off, 0) : 0;
            ui_ly[ui_ly_n++].s = av_strdup(p);
        }
    }
    if (timed)
        qsort(ui_ly, ui_ly_n, sizeof(ui_ly[0]), ui_ly_cmp);
    while (!timed && ui_ly_n && ui_ly[ui_ly_n - 1].s && !*ui_ly[ui_ly_n - 1].s)
        av_free(ui_ly[--ui_ly_n].s);
    ui_ly_timed = timed;
}

static void ui_ly_load(VideoState *is, const char *path)
{
    static char buf[131072];
    const char *dot = strrchr(path, '.'), *ext[2] = { ".lrc", ".LRC" };
    char file[4200];
    AVDictionary *d[2] = { is->ic->metadata, is->audio_st ? is->audio_st->metadata : NULL };
    AVDictionaryEntry *e = NULL;
    FILE *f = NULL;
    int i, n;

    ui_ly_unlayout();
    for (i = 0; i < ui_ly_n; i++)
        av_free(ui_ly[i].s);
    ui_ly_n = ui_ly_timed = 0;
    ui_ly_man = ui_ly_at = 0;
    av_strlcpy(ui_ly_path, path, sizeof(ui_ly_path));
    n = dot && !strchr(dot, '/') ? (int)(dot - path) : (int)strlen(path);
    for (i = 0; i < 2 && !f; i++) {
        snprintf(file, sizeof(file), "%.*s%s", n, path, ext[i]);
        f = fopen(file, "rb");
    }
    if (f) {
        n = fread(buf, 1, sizeof(buf) - 1, f);
        fclose(f);
        buf[n] = 0;
    } else {
        for (i = 0; i < 2 && !e; i++) {         /* Opus and Ogg keep their tags on the stream */
            e = av_dict_get(d[i], "lyrics", NULL, AV_DICT_IGNORE_SUFFIX);
            if (!e)
                e = av_dict_get(d[i], "unsyncedlyrics", NULL, 0);
        }
        if (!e)
            return;
        av_strlcpy(buf, e->value, sizeof(buf));
    }
    ui_ly_parse(buf);
}

/* Break the lines to the width, and draw each row once. Japanese, Chinese and Korean get a font that has them. */
static void ui_ly_layout(int w, int px)
{
    static char cjk[1024];
    static int asked;
    TTF_Font *main_font = ui_font(px), *far_font = NULL, *font;
    SDL_Color white = { 255, 255, 255, 255 };
    int i, tw, th;

    ui_ly_unlayout();
    ui_ly_w = w;
    ui_ly_px = px;
    if (!main_font)
        return;
    if (!asked) {
        FILE *p = popen("fc-match -f '%{file}' 'sans-serif:lang=ja' 2>/dev/null", "r");

        asked = 1;
        if (p) {
            if (!fgets(cjk, sizeof(cjk), p))
                cjk[0] = 0;
            pclose(p);
        }
    }
    for (i = 0; i < ui_ly_n && ui_ly_nr < UI_LY_ROWS; i++) {
        const unsigned char *c;
        const char *p = ui_ly[i].s ? ui_ly[i].s : "";

        font = main_font;
        for (c = (const unsigned char *)p; *c; c++)
            if (*c >= 0xe3 && *c <= 0xef && cjk[0]) {
                if (!far_font)
                    far_font = TTF_OpenFont(cjk, px);
                if (far_font)
                    font = far_font;
                break;
            }
        do {
            char row[512];
            int n = 0, space = 0, step;
            SDL_Surface *sf;

            while (p[n]) {
                for (step = 1; (p[n + step] & 0xc0) == 0x80; step++)
                    ;
                if (n + step >= (int)sizeof(row))
                    break;
                memcpy(row + n, p + n, step);
                row[n + step] = 0;
                if (n && !TTF_SizeUTF8(font, row, &tw, &th) && tw > w)
                    break;
                if (p[n] == ' ')
                    space = n;
                n += step;
            }
            if (p[n] && space)
                n = space;
            memcpy(row, p, n);
            row[n] = 0;
            sf = n ? TTF_RenderUTF8_Blended(font, row, white) : NULL;
            ui_lyr[ui_ly_nr].tex = sf ? SDL_CreateTextureFromSurface(renderer, sf) : NULL;
            ui_lyr[ui_ly_nr].w = sf ? sf->w : 0;
            ui_lyr[ui_ly_nr].h = sf ? sf->h : 0;
            ui_lyr[ui_ly_nr++].line = i;
            SDL_FreeSurface(sf);
            for (p += n; *p == ' '; p++)
                ;
        } while (*p && ui_ly_nr < UI_LY_ROWS);
    }
    if (far_font)
        TTF_CloseFont(far_font);
}

static void ui_ly_draw(VideoState *is, int tc, int w, int top, int bottom, double pos, int px)
{
    int lh = px * 17 / 10, h = bottom - top, i, cur = -1, first = -1, rows = 0;
    int64_t now = av_gettime_relative();
    double want, max;

    if (strcmp(ui_ly_path, q_items[q_pos]))
        ui_ly_load(is, q_items[q_pos]);
    ui_ly_area = (SDL_Rect){ tc - w / 2, top, w, FFMAX(h, 0) };
    if (!ui_ly_n || h < lh * 2) {
        ui_ly_area.h = 0;
        return;
    }
    if (ui_ly_w != w || ui_ly_px != px)
        ui_ly_layout(w, px);
    if (ui_ly_timed) {
        if (!isnan(pos))
            while (cur + 1 < ui_ly_n && ui_ly[cur + 1].t <= pos + 0.15)
                cur++;
        for (i = 0; i < ui_ly_nr; i++)
            if (ui_lyr[i].line == FFMAX(cur, 0)) {
                if (first < 0)
                    first = i;
                rows++;
            }
        if (now - ui_ly_man_t > 3000000)
            ui_ly_man = 0;                      /* back to the line being sung */
        want = (first + rows / 2.0) * lh - h * 0.4 + ui_ly_man;
    } else {
        max = FFMAX(ui_ly_nr * lh - h, 0);
        ui_ly_man = av_clipd(ui_ly_man, 0, max);
        want = ui_ly_man;
    }
    ui_ly_at += (want - ui_ly_at) * 0.18;
    if (fabs(want - ui_ly_at) < 0.5)
        ui_ly_at = want;
    else
        ui_vi_until = now + 120000;
    for (i = 0; i < ui_ly_nr; i++) {
        double y = top + i * lh - ui_ly_at, edge = FFMIN(y - top, bottom - y - lh) / lh + 0.7;
        int a = !ui_ly_timed ? 185 : ui_lyr[i].line == cur ? 255 : 95;
        SDL_Rect r;

        if (!ui_lyr[i].tex || y < top || y + lh > bottom)
            continue;
        r = (SDL_Rect){ tc - ui_lyr[i].w / 2, (int)y + (lh - ui_lyr[i].h) / 2, ui_lyr[i].w, ui_lyr[i].h };
        SDL_SetTextureColorMod(ui_lyr[i].tex, 255, 255, 255);
        SDL_SetTextureAlphaMod(ui_lyr[i].tex, (int)(a * av_clipd(edge, 0, 1)));
        SDL_RenderCopy(renderer, ui_lyr[i].tex, NULL, &r);
    }
}

static void ui_ms_draw(VideoState *is)
{
    static int last_vol''', "lyrics")

patch("    ui_label_c(tc, ty + px * 3, sub, px / 2, 255, 255, 255, 90);\n",
      """    ui_label_c(tc, ty + px * 3, sub, px / 2, 255, 255, 255, 90);
    ui_ly_draw(is, tc, tw, ty + px * 4, tall ? ly - (int)(36 * k) - 24 : by - 60,     /* v100 */
               now - ui_ms_seek_t < 700000 && dur > 0 ? ui_ms_seek_f * dur :
               pos - (is->ic->start_time != AV_NOPTS_VALUE ? is->ic->start_time / (double)AV_TIME_BASE : 0),
               av_clip(H / 36, 15, 30));
""", "drawn under the track number")

patch("    SDL_GetMouseState(&x, &y);\n    if (!ui_ms_on || dy == 0.0 || !(ui_ms_in(&ui_ms_bt[3]",
      """    SDL_GetMouseState(&x, &y);
    if (ui_ms_on && dy != 0.0 && ui_ly_area.h && ui_ms_in(&ui_ly_area, x, y)) {     /* v100: scroll the lyrics */
        ui_ly_man -= dy * ui_ly_px * 3;
        ui_ly_man_t = av_gettime_relative();
        is->force_refresh = 1;
        return 1;
    }
    if (!ui_ms_on || dy == 0.0 || !(ui_ms_in(&ui_ms_bt[3]""", "wheel")
open(P, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("Done: v100")
