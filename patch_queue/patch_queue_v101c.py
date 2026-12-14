#!/usr/bin/env python3
# v101c: fallback font for missing characters (subtitles and lyrics), subtitle codes decoded. Needs v101b.
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(path, encoding="utf-8", errors="surrogateescape").read()
if "v101b" not in src:
    sys.exit("v101b is not applied to this file: apply patch_queue_v101b.py first. Nothing written")
edits = []

def edit(old, new):
    edits.append((old, new))

HELPERS = r'''/* ---- v101c: a character the chosen font lacks is drawn with a system font that has it ---- */
#define UI_FB_PATHS 8
#define UI_FB_OPEN  16
#define UI_FB_SEEN  512
static char ui_fb_path[UI_FB_PATHS][512];
static int ui_fb_npath;
static struct { int path, px; unsigned used; TTF_Font *font; } ui_fb_open[UI_FB_OPEN];
static struct { Uint32 cp; int path; } ui_fb_seen[UI_FB_SEEN];     /* path + 1; -1 = no font has it */
static unsigned ui_fb_clock;

static int ui_fb_has(TTF_Font *f, Uint32 cp)
{
#if SDL_TTF_VERSION_ATLEAST(2, 0, 18)
    return TTF_GlyphIsProvided32(f, cp) != 0;
#else
    return cp < 0x10000 && TTF_GlyphIsProvided(f, cp) != 0;
#endif
}

static TTF_Font *ui_fb_load(int path, int px)
{
    int i, old = 0;

    for (i = 0; i < UI_FB_OPEN; i++) {
        if (ui_fb_open[i].font && ui_fb_open[i].path == path && ui_fb_open[i].px == px) {
            ui_fb_open[i].used = ++ui_fb_clock;
            return ui_fb_open[i].font;
        }
        if (ui_fb_open[i].used < ui_fb_open[old].used)
            old = i;
    }
    if (ui_fb_open[old].font)
        TTF_CloseFont(ui_fb_open[old].font);
    ui_fb_open[old].font = TTF_OpenFont(ui_fb_path[path], px);
    ui_fb_open[old].path = path;
    ui_fb_open[old].px = px;
    ui_fb_open[old].used = ++ui_fb_clock;
    if (ui_fb_open[old].font)
        TTF_SetFontHinting(ui_fb_open[old].font, TTF_HINTING_LIGHT);
    return ui_fb_open[old].font;
}

/* Ask fontconfig. Returns the place in ui_fb_path, or -1. */
static int ui_fb_find(Uint32 cp, int px)
{
    char cmd[320], line[512];
    FILE *p;
    int found = -1;

    if (ui_fb_npath >= UI_FB_PATHS)
        return -1;
    snprintf(cmd, sizeof(cmd), "{ fc-match -f '%%{file}\\n' 'sans-serif:charset=%x:color=false'; "
             "fc-list -f '%%{file}\\n' ':charset=%x:color=false'; } 2>/dev/null", (unsigned)cp, (unsigned)cp);
    p = popen(cmd, "r");
    if (!p)
        return -1;
    while (found < 0 && fgets(line, sizeof(line), p)) {
        TTF_Font *f;

        line[strcspn(line, "\n")] = 0;
        snprintf(ui_fb_path[ui_fb_npath], sizeof(ui_fb_path[0]), "%s", line);
        f = TTF_OpenFont(line, px);
        if (f) {
            if (ui_fb_has(f, cp))
                found = ui_fb_npath++;
            TTF_CloseFont(f);
        }
    }
    pclose(p);
    return found;
}

static TTF_Font *ui_fb_for(TTF_Font *main_font, int px, Uint32 cp)
{
    unsigned h = cp % UI_FB_SEEN;
    TTF_Font *f;
    int i, path = -1;

    if (ui_fb_has(main_font, cp))
        return main_font;
    if (ui_fb_seen[h].cp == cp && ui_fb_seen[h].path) {
        path = ui_fb_seen[h].path - 1;
    } else {
        for (i = 0; i < ui_fb_npath && path < 0; i++)     /* the fonts found before, first */
            if ((f = ui_fb_load(i, px)) && ui_fb_has(f, cp))
                path = i;
        if (path < 0)
            path = ui_fb_find(cp, px);
        ui_fb_seen[h].cp = cp;
        ui_fb_seen[h].path = path < 0 ? -1 : path + 1;
    }
    f = path < 0 ? NULL : ui_fb_load(path, px);
    return f ? f : main_font;
}

static Uint32 ui_fb_next(const char **s)
{
    const unsigned char *p = (const unsigned char *)*s;
    int n = p[0] >= 0xf0 ? 3 : p[0] >= 0xe0 ? 2 : p[0] >= 0xc0 ? 1 : 0;
    Uint32 cp = n ? p[0] & (0x3f >> n) : p[0];

    for (p++; n && (*p & 0xc0) == 0x80; n--, p++)
        cp = cp << 6 | (*p & 0x3f);
    *s = (const char *)p;
    return cp;
}

/* The next stretch of s that one font draws. Spaces and combining marks stay with the stretch. */
static TTF_Font *ui_fb_run(TTF_Font *main_font, int px, const char **s, char *run, size_t size)
{
    const char *start = *s, *p = *s, *q;
    TTF_Font *font = NULL, *f;
    size_t n;

    while (*p) {
        Uint32 cp;

        q = p;
        cp = ui_fb_next(&q);
        if (!(font && (cp == ' ' || cp == 0x200c || cp == 0x200d || (cp >= 0x300 && cp < 0x370)))) {
            f = ui_fb_for(main_font, px, cp);
            if (font && f != font)
                break;
            font = f;
        }
        if ((size_t)(q - start) >= size)
            break;
        p = q;
    }
    n = p - start;
    memcpy(run, start, n);
    run[n] = 0;
    *s = p;
    return font ? font : main_font;
}

static int ui_fb_width(TTF_Font *main_font, int px, const char *s)
{
    char run[1100];
    int total = 0, w, h;

    while (*s) {
        TTF_Font *f = ui_fb_run(main_font, px, &s, run, sizeof(run));

        if (!TTF_SizeUTF8(f, run, &w, &h))
            total += w;
    }
    return total;
}

/* One line as one surface, as high as the main font's lines, all stretches on the same baseline */
static SDL_Surface *ui_fb_render(TTF_Font *main_font, int px, const char *s)
{
    SDL_Color white = { 255, 255, 255, 255 };
    SDL_Surface *out, *sf;
    char run[1100];
    const char *p = s;
    int x = 0, total;
    TTF_Font *f = ui_fb_run(main_font, px, &p, run, sizeof(run));

    if (!*p && f == main_font)
        return TTF_RenderUTF8_Blended(main_font, s, white);
    total = ui_fb_width(main_font, px, s);
    out = total > 0 ? SDL_CreateRGBSurfaceWithFormat(0, total, TTF_FontHeight(main_font), 32, SDL_PIXELFORMAT_ARGB8888) : NULL;
    if (!out)
        return NULL;
    for (p = s; *p; ) {
        f = ui_fb_run(main_font, px, &p, run, sizeof(run));
        sf = TTF_RenderUTF8_Blended(f, run, white);
        if (sf) {
            SDL_Rect dst = { x, TTF_FontAscent(main_font) - TTF_FontAscent(f), sf->w, sf->h };

            x += sf->w;
            SDL_SetSurfaceBlendMode(sf, SDL_BLENDMODE_NONE);
            SDL_BlitSurface(sf, NULL, out, &dst);
            SDL_FreeSurface(sf);
        }
    }
    return out;
}

'''

DECODE = r'''/* v101c: &amp; and friends as the character they stand for, and marks that only draw as boxes are dropped.
   Returns the bytes of *in that were used (0 = nothing to do here). */
static int ui_st_code(const char *in, char *out, size_t *o)
{
    static const struct { const char *name; unsigned cp; } known[] = {
        { "&amp;", '&' }, { "&lt;", '<' }, { "&gt;", '>' }, { "&quot;", '"' }, { "&apos;", '\'' },
        { "&nbsp;", ' ' }, { "&lrm;", 0x200e }, { "&rlm;", 0x200f } };
    const unsigned char *u = (const unsigned char *)in;
    unsigned long cp = 0;
    int i, used = 0;

    if (u[0] == 0xe2 && u[1] == 0x80 && (u[2] == 0x8b || u[2] == 0x8e || u[2] == 0x8f || (u[2] >= 0xaa && u[2] <= 0xae)))
        return 3;
    if (u[0] == 0xe2 && u[1] == 0x81 && u[2] >= 0xa6 && u[2] <= 0xa9)
        return 3;
    if ((u[0] == 0xef && u[1] == 0xbb && u[2] == 0xbf) || (u[0] == 0xef && u[1] == 0xb8 && u[2] == 0x8f))
        return 3;
    if (*in != '&')
        return 0;
    for (i = 0; i < (int)(sizeof(known) / sizeof(known[0])) && !used; i++)
        if (!strncmp(in, known[i].name, strlen(known[i].name))) {
            cp = known[i].cp;
            used = strlen(known[i].name);
        }
    if (!used && in[1] == '#') {
        int hex = in[2] == 'x' || in[2] == 'X';
        const char *d = in + 2 + hex;
        char *end;

        cp = strtoul(d, &end, hex ? 16 : 10);
        if (end > d && *end == ';' && cp >= 32 && cp <= 0x10ffff && (cp < 0xd800 || cp > 0xdfff))
            used = end + 1 - in;
    }
    if (!used)
        return 0;
    if (cp == 0x200b || cp == 0x200e || cp == 0x200f || cp == 0xfeff)
        return used;
    if (cp < 0x80) {
        out[(*o)++] = cp;
    } else if (cp < 0x800) {
        out[(*o)++] = 0xc0 | cp >> 6;
        out[(*o)++] = 0x80 | (cp & 63);
    } else if (cp < 0x10000) {
        out[(*o)++] = 0xe0 | cp >> 12;
        out[(*o)++] = 0x80 | (cp >> 6 & 63);
        out[(*o)++] = 0x80 | (cp & 63);
    } else {
        out[(*o)++] = 0xf0 | cp >> 18;
        out[(*o)++] = 0x80 | (cp >> 12 & 63);
        out[(*o)++] = 0x80 | (cp >> 6 & 63);
        out[(*o)++] = 0x80 | (cp & 63);
    }
    return used;
}

'''

# 1. decoding, inside the subtitle clean-up
edit('static void ui_st_clean(const char *in, char *out, size_t size)\n', DECODE + 'static void ui_st_clean(const char *in, char *out, size_t size)\n')
edit('    while (*in && o + 2 < size) {\n        if (*in == \'{\') {',
     '    while (*in && o + 4 < size) {\n        int used = ui_st_code(in, out, &o);     /* v101c */\n\n        if (used) {\n            in += used;\n            continue;\n        }\n        if (*in == \'{\') {')

# 2. subtitles
edit('static void ui_st_line(TTF_Font *font, const char *s)\n{\n    SDL_Color white = { 255, 255, 255, 255 };\n',
     HELPERS + 'static void ui_st_line(TTF_Font *font, int px, const char *s)\n{\n')
edit('    sf = TTF_RenderUTF8_Blended(font, s, white);\n    if (!sf)\n        return;\n    ui_stc[ui_stc_n]',
     '    sf = ui_fb_render(font, px, s);             /* v101c */\n    if (!sf)\n        return;\n    ui_stc[ui_stc_n]')
edit('    int i, tw, th;\n\n    if (!font)\n        return 0;\n', '    int i;\n\n    if (!font)\n        return 0;\n')
edit('if (line[0] && !TTF_SizeUTF8(font, trial, &tw, &th) && tw > maxw) {', 'if (line[0] && ui_fb_width(font, px, trial) > maxw) {')
edit('                ui_st_line(font, line);         /* it does not fit', '                ui_st_line(font, px, line);     /* it does not fit')
edit('        ui_st_line(font, line);\n    }\n    return 1;', '        ui_st_line(font, px, line);\n    }\n    return 1;')

# 3. lyrics: the same fallback takes the place of the Japanese-only one
a = src.find('    static char cjk[1024];\n    static int asked;\n')
b = src.find('        do {\n            char row[512];', a)
if a < 0 or b < a:
    sys.exit("lyrics block not found: nothing written")
edit(src[a:b], '''    TTF_Font *font = ui_font(px);
    int i;

    ui_ly_unlayout();
    ui_ly_w = w;
    ui_ly_px = px;
    if (!font)
        return;
    for (i = 0; i < ui_ly_n && ui_ly_nr < UI_LY_ROWS; i++) {
        const char *p = ui_ly[i].s ? ui_ly[i].s : "";

''')
edit('if (n && !TTF_SizeUTF8(font, row, &tw, &th) && tw > w)', 'if (n && ui_fb_width(font, px, row) > w)')
edit('sf = n ? TTF_RenderUTF8_Blended(font, row, white) : NULL;\n            ui_lyr', 'sf = n ? ui_fb_render(font, px, row) : NULL;\n            ui_lyr')
edit('    }\n    if (far_font)\n        TTF_CloseFont(far_font);\n}\n', '    }\n}\n')

bad = [(i, src.count(o)) for i, (o, n) in enumerate(edits, 1) if src.count(o) != 1]
if bad:
    sys.exit("edit(s) (number, matches) %s: nothing written" % bad)
for o, n in edits:
    src = src.replace(o, n)
open(path, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("v101c: %d edits applied" % len(edits))
