#!/usr/bin/env python3
# patch_queue_v101a.py : ffplay-custom v101a, subtitle size: smooth over the whole range, no vanishing words (on top of v101).
#
# What was wrong:
#  1. Every subtitle size was opened as a font in the shared list (ui_font), which holds 32 and never lets one go. Moving the size
#     slider (or the window) through 70+ sizes filled it, ui_font gave NULL, the layout threw the words away, and they stayed gone
#     until a size that was already open came back.
#  2. The size was cut to 14..96 px, so the ends of the slider did nothing (on a tall picture the top half of it, on a small one the
#     bottom), and it was cut down instead of rounded.
#
# Run it in ~/build/ffmpeg-6.1.1 (or give the path of ffplay.c as the first argument).
# Every edit() says "ok" (done now), "already there" (done before) or "FAILED" (nothing is written then).
import os
import sys

SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/build/ffmpeg-6.1.1/fftools/ffplay.c")
src = open(SRC, encoding="utf-8").read()
done = 0
failed = 0


def edit(name, old, new):
    global src, done, failed
    if new in src:
        print("already there  " + name)
        return
    n = src.count(old)
    if n != 1:
        print("FAILED         %s (the old text was found %d times)" % (name, n))
        failed += 1
        return
    src = src.replace(old, new, 1)
    done += 1
    print("ok             " + name)


edit("subtitle font of its own",
     r'''/* Break the text into lines that fit maxw (at the spaces), one texture per line */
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
''',
     r'''/* v101a: the subtitle words have a font of their own. The shared list (ui_font) keeps every size it opens and has room for 32:
   moving the size slider, or the window, through many sizes filled it, and the words were gone until a size that was already open
   came back. One font is kept here; a new size is opened first and the old one closed after it, and a size that will not open
   leaves the one before in place. */
static TTF_Font *ui_stf = NULL;
static int ui_stf_px = 0;

static TTF_Font *ui_st_font(int px)
{
    TTF_Font *f;

    if (ui_stf && ui_stf_px == px)
        return ui_stf;
    if (ui_ttf_state == 0)
        ui_ttf_init();
    if (ui_ttf_state < 0)
        return ui_stf;
    f = TTF_OpenFont(ui_font_path, px);
    if (!f)
        return ui_stf;
    TTF_SetFontHinting(f, TTF_HINTING_LIGHT);   /* the same look as the rest of the text (v63) */
    TTF_SetFontKerning(f, 1);
    if (ui_stf)
        TTF_CloseFont(ui_stf);
    ui_stf = f;
    ui_stf_px = px;
    return f;
}

/* Break the text into lines that fit maxw (at the spaces), one texture per line. Returns 0 if there was no font: the lines that
   are on then stay as they were (v101a). */
static int ui_st_layout(const char *text, int px, int maxw)
{
    TTF_Font *font = ui_st_font(px);
    char par[1024], line[1024], trial[1100];
    const char *p = text, *w;
    int i, tw, th;

    if (!font)
        return 0;
    for (i = 0; i < ui_stc_n; i++)
        if (ui_stc[i].tex)
            SDL_DestroyTexture(ui_stc[i].tex);
    ui_stc_n = 0;
''')

edit("layout returns 1",
     r'''        ui_st_line(font, line);
    }
}

static void ui_st_paint(VideoState *is, const SDL_Rect *pic, const char *text)
{''',
     r'''        ui_st_line(font, line);
    }
    return 1;
}

static void ui_st_paint(VideoState *is, const SDL_Rect *pic, const char *text)
{''')

edit("size: rounded, no flat ends",
     r'''    int px = av_clip((int)(pic->h * medium * av_clip(cfg_sub_pct, 50, 200) / 100.0), 14, 96);''',
     r'''    int px = av_clip((int)(pic->h * medium * av_clip(cfg_sub_pct, 50, 200) / 100.0 + 0.5), 10, FFMAX(pic->h / 4, 24));    /* v101a: rounded; the old 14 to 96 made the ends of the slider flat */''')

edit("key kept only when the lines were made",
     r'''    if (strcmp(key, ui_stc_key)) {
        snprintf(ui_stc_key, sizeof(ui_stc_key), "%s", key);
        ui_st_layout(text, px, maxw);
    }''',
     r'''    if (strcmp(key, ui_stc_key)) {
        if (ui_st_layout(text, px, maxw))       /* v101a: no font now: the key stays old, so it tries again */
            snprintf(ui_stc_key, sizeof(ui_stc_key), "%s", key);
    }''')

if failed:
    print("\n%d edit(s) FAILED: nothing was written." % failed)
    sys.exit(1)
if done:
    open(SRC, "w", encoding="utf-8").write(src)
print("\n%d edit(s) done%s." % (done, "" if done else " (everything was already there)"))
