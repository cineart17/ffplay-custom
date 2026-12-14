#!/usr/bin/env python3
# v101d: fallback font in titles and menus, Chinese/Japanese subtitle lines wrap. Needs v101c.
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(path, encoding="utf-8", errors="surrogateescape").read()
if "v101c" not in src:
    sys.exit("v101c is not applied to this file: apply patch_queue_v101c.py first. Nothing written")
edits = []

def edit(old, new):
    edits.append((old, new))

# 1. the fallback helpers move up, so that all text drawing can use them
a = src.find('/* ---- v101c: a character the chosen font lacks')
b = src.find('static void ui_st_line(TTF_Font *font, int px', a)
if a < 0 or b < a:
    sys.exit("v101c helpers not found: nothing written")
helpers = src[a:b]
moved = helpers.replace('    if (ui_fb_has(main_font, cp))\n',
                        '    if (cp < 32 || ui_fb_has(main_font, cp))     /* v101d: tabs and the like are not looked up */\n')
edit(helpers, '')

anchor = '/* A texture with the text drawn in white (kept in a small cache). NULL if there is no font. */\n'
edit(anchor, moved + anchor)

# 2. menus, titles, tabs: drawn and measured with the fallback
edit('    surf = TTF_RenderUTF8_Blended(font, s, white);\n    if (!surf)\n        return NULL;\n    i = ui_tc_next;\n',
     '    surf = ui_fb_render(font, px, s);           /* v101d */\n    if (!surf)\n        return NULL;\n    i = ui_tc_next;\n')
edit('    int w = 0, h = 0;\n    TTF_Font *font = ui_font(px);\n\n    if (font && TTF_SizeUTF8(font, s, &w, &h) == 0)\n        return w;\n',
     '    TTF_Font *font = ui_font(px);\n\n    if (font)\n        return ui_fb_width(font, px, s);        /* v101d */\n')

# 3. the same for the text of the PiP window
edit('    surf = TTF_RenderUTF8_Blended(font, s, white);\n    if (!surf)\n        return NULL;\n    i = t->pipx.tx_next;\n',
     '    surf = ui_fb_render(font, px, s);           /* v101d */\n    if (!surf)\n        return NULL;\n    i = t->pipx.tx_next;\n')

# 4. subtitle wrapping: Chinese and Japanese have no spaces, so they may break between characters
TOKEN = r'''/* v101d: Chinese and Japanese characters: a line may break between any two */
static int ui_st_wide(Uint32 c)
{
    return (c >= 0x2e80 && c <= 0x9fff) || (c >= 0xf900 && c <= 0xfaff) || (c >= 0xff00 && c <= 0xff9f) || (c >= 0x20000 && c <= 0x3ffff);
}

/* Closing marks that must not start a line */
static int ui_st_closing(Uint32 c)
{
    static const Uint32 m[] = { 0x3001, 0x3002, 0x3009, 0x300b, 0x300d, 0x300f, 0x3011, 0x30fc,
                                0xff01, 0xff09, 0xff0c, 0xff0e, 0xff1a, 0xff1b, 0xff1f };
    int i;

    for (i = 0; i < (int)(sizeof(m) / sizeof(m[0])); i++)
        if (m[i] == c)
            return 1;
    return 0;
}

/* The bytes of the next piece of w that stays on one line: a word, or one wide character with the closing marks after it */
static size_t ui_st_piece(const char *w)
{
    const char *p = w, *q;
    Uint32 c = ui_fb_next(&p);

    if (ui_st_wide(c)) {
        while (*p) {
            q = p;
            if (!ui_st_closing(ui_fb_next(&q)))
                break;
            p = q;
        }
        return p - w;
    }
    while (*p && *p != ' ') {
        q = p;
        if (ui_st_wide(ui_fb_next(&q)))
            break;
        p = q;
    }
    return p - w;
}

'''
edit('/* Break the text into lines that fit maxw (at the spaces), one texture per line.', TOKEN + '/* Break the text into lines that fit maxw (at the spaces), one texture per line.')
edit('    const char *p = text, *w;\n    int i;\n\n    if (!font)\n', '    const char *p = text, *w;\n    int i, gap;\n\n    if (!font)\n')
edit('        line[0] = 0;\n        for (w = par; *w; ) {\n            const char *sp = strchr(w, \' \');\n            size_t wl = sp ? (size_t)(sp - w) : strlen(w);\n\n            snprintf(trial, sizeof(trial), "%s%s%.*s", line, line[0] ? " " : "", (int)wl, w);\n',
     '        line[0] = 0;\n        gap = 0;                                /* v101d: was there a space before this piece */\n        for (w = par; *w; ) {\n            size_t wl = ui_st_piece(w);\n\n            snprintf(trial, sizeof(trial), "%s%s%.*s", line, line[0] && gap ? " " : "", (int)wl, w);\n')
edit('            w += wl;\n            while (*w == \' \')\n                w++;\n        }\n        ui_st_line(font, px, line);',
     '            w += wl;\n            gap = *w == \' \';\n            while (*w == \' \')\n                w++;\n        }\n        ui_st_line(font, px, line);')

# the colour variables the two text functions no longer use
edit('static SDL_Texture *ui_text_tex(const char *s, int px, int *w, int *h)\n{\n    TTF_Font *font = ui_font(px);\n    SDL_Color white = { 255, 255, 255, 255 };\n',
     'static SDL_Texture *ui_text_tex(const char *s, int px, int *w, int *h)\n{\n    TTF_Font *font = ui_font(px);\n')
edit('static SDL_Texture *ui_pip_text(Tab *t, const char *s, int px, int *tw, int *th)\n{\n    TTF_Font *font = ui_font(px);\n    SDL_Color white = { 255, 255, 255, 255 };\n',
     'static SDL_Texture *ui_pip_text(Tab *t, const char *s, int px, int *tw, int *th)\n{\n    TTF_Font *font = ui_font(px);\n')

bad = [(i, src.count(o)) for i, (o, n) in enumerate(edits, 1) if src.count(o) != 1]
if bad:
    sys.exit("edit(s) (number, matches) %s: nothing written" % bad)
for o, n in edits:
    src = src.replace(o, n)
open(path, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("v101d: %d edits applied" % len(edits))
