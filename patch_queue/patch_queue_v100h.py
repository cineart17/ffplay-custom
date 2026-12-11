#!/usr/bin/env python3
# v100h: movable carets in the search boxes, lyrics file for songs, trimmed music-screen title, song in PiP gets its Stripfilm tile
import sys

F = "fftools/ffplay.c"
src = open(F, encoding="utf-8").read()
if "ui_ed_hit" in src:
    sys.exit("Already applied")
if "UI_ROW_SUBS" not in src:
    sys.exit("v100g is not in this file: apply patch_queue_v100g.py first")

def patch(name, old, new):
    global src
    n = src.count(old)
    if n != 1:
        sys.exit(f"FAIL {name}: found {n}, wanted 1 (nothing written)")
    src = src.replace(old, new)
    print("ok:", name)

# ---- 0. v100g allowed the Stripfilm for songs in the miniplayer by mistake: back to what it was
patch("undo miniplayer rule", "q_count > 0 && q_pos >= 0 && q_pos < q_count && (ui_pip || (is->width >= 560 && is->height >= 360));",
      "!ui_pip && q_count > 0 && q_pos >= 0 && q_pos < q_count && is->width >= 560 && is->height >= 360;")

# ---- 1. the caret of the search boxes: a click puts it where the mouse is, typing and Backspace/Delete work at it
patch("caret helpers", "static void ui_ps_add(const char *t)\n{", r'''/* v100h: the caret of the three search boxes (0 = Preferences, 1 = tiled view, 2 = file picker) */
static int ui_ps_cur, ui_tv_cur, ui_pkf_cur;
static int ui_ed_gx[3], ui_ed_gs[3], ui_ed_gp[3];       /* where each box drew its text last: the left edge, the first letter shown, the text size */

static int ui_ed_next(const char *b, int c)
{
    int n = (int)strlen(b);

    if (c < n)
        do
            c++;
        while (c < n && ((unsigned char)b[c] & 0xC0) == 0x80);
    return c;
}

static int ui_ed_prev(const char *b, int c)
{
    if (c > 0)
        do
            c--;
        while (c > 0 && ((unsigned char)b[c] & 0xC0) == 0x80);
    return c;
}

static int ui_ed_ins(char *b, size_t sz, int c, const char *t)     /* returns the caret after the text */
{
    int n = (int)strlen(b), m = (int)strlen(t);

    c = av_clip(c, 0, n);
    if (n + m >= (int)sz - 1)
        return c;
    memmove(b + c + m, b + c, n - c + 1);
    memcpy(b + c, t, m);
    return c + m;
}

static int ui_ed_del(char *b, int c, int fwd)                      /* a letter after (fwd) or before the caret; returns the caret */
{
    int n = (int)strlen(b), e;

    c = av_clip(c, 0, n);
    e = fwd ? ui_ed_next(b, c) : ui_ed_prev(b, c);
    if (fwd)
        memmove(b + c, b + e, n - e + 1);
    else
        memmove(b + e, b + c, n - c + 1);
    return fwd ? c : e;
}

static int ui_ed_cx(const char *b, int s, int c, int px)           /* the width of the letters from s up to the caret */
{
    char t[300];

    snprintf(t, sizeof(t), "%.*s", FFMAX(c - s, 0), b + s);
    return ui_text_width(t, px);
}

static int ui_ed_start(const char *b, int c, int px, int room)     /* the first letter to draw so that the caret is in sight */
{
    int s = 0;

    while (s < c && ui_ed_cx(b, s, c, px) > room)
        s = ui_ed_next(b, s);
    return s;
}

static int ui_ed_hit(const char *b, int s, int px, int x)          /* the caret nearest to a click x pixels from the first letter */
{
    int c = s, n = (int)strlen(b), w0 = 0, e, w1;

    while (c < n) {
        e = ui_ed_next(b, c);
        w1 = ui_ed_cx(b, s, e, px);
        if (x < (w0 + w1) / 2)
            break;
        w0 = w1;
        c = e;
    }
    return c;
}

static void ui_ps_add(const char *t)
{''')
patch("ps add", "        ui_ps_q[n++] = *t;\n        ui_ps_q[n] = 0;\n",
      "        {\n            char one[2] = { *t, 0 };\n\n            ui_ps_cur = ui_ed_ins(ui_ps_q, sizeof(ui_ps_q), ui_ps_cur, one);\n            n++;\n        }\n")
patch("ps back", '''    size_t n = strlen(ui_ps_q);

    while (n > 0 && ((unsigned char)ui_ps_q[n - 1] & 0xC0) == 0x80)
        n--;                                    /* the rest of a letter that is more than one byte */
    if (n > 0)
        n--;
    ui_ps_q[n] = 0;
    ui_ps_changed();''', "    ui_ps_cur = ui_ed_del(ui_ps_q, ui_ps_cur, 0);\n    ui_ps_changed();")
patch("ps draw", '''            snprintf(shown, sizeof(shown), "%s", ui_ps_q);
            s = shown;
            while (*s && ui_text_width(s, px) > room - 4) {     /* a long text shows its end */
                s++;
                while (((unsigned char)*s & 0xC0) == 0x80)
                    s++;
            }
            ui_label(tx, cy, s, px, 245, 245, 245, a);''', '''            int c = av_clip(ui_ps_cur, 0, (int)strlen(ui_ps_q)), st = ui_ed_start(ui_ps_q, c, px, room - 4);

            ui_ps_cur = c;
            ui_ed_gx[0] = tx;
            ui_ed_gs[0] = st;
            ui_ed_gp[0] = px;
            s = ui_ps_q + st;
            ui_label(tx, cy, s, px, 245, 245, 245, a);''')
patch("ps caret", "tx + (ui_ps_q[0] ? ui_text_width(s, px) : 0) + 1,", "tx + (ui_ps_q[0] ? ui_ed_cx(ui_ps_q, ui_ed_gs[0], ui_ps_cur, px) : 0) + 1,")
patch("ps click", "    if (ui_pf_in(&box, x, y)) {\n        ui_ps_focus = 1;",
      "    if (ui_pf_in(&box, x, y)) {\n        ui_ps_cur = ui_ed_hit(ui_ps_q, ui_ed_gs[0], ui_ed_gp[0], x - ui_ed_gx[0]);\n        ui_ps_focus = 1;")
patch("ps keys", "            } else if (sk == SDLK_BACKSPACE) {\n                ui_ps_back();",
      '''            } else if (sk == SDLK_LEFT || sk == SDLK_RIGHT || sk == SDLK_HOME || sk == SDLK_END) {
                int n = (int)strlen(ui_ps_q), c = av_clip(ui_ps_cur, 0, n);

                ui_ps_cur = sk == SDLK_LEFT ? ui_ed_prev(ui_ps_q, c) : sk == SDLK_RIGHT ? ui_ed_next(ui_ps_q, c) : sk == SDLK_HOME ? 0 : n;
            } else if (sk == SDLK_DELETE) {
                ui_ps_cur = ui_ed_del(ui_ps_q, ui_ps_cur, 1);
                ui_ps_changed();
            } else if (sk == SDLK_BACKSPACE) {
                ui_ps_back();''')

patch("tv text", "    memcpy(ui_tv_q + n, t, m + 1);\n", "    ui_tv_cur = ui_ed_ins(ui_tv_q, sizeof(ui_tv_q), ui_tv_cur, t);\n")
patch("tv backspace", '''        if (n > 0) {
            do
                n--;
            while (n > 0 && ((unsigned char)ui_tv_q[n] & 0xC0) == 0x80);
            ui_tv_q[n] = 0;
            ui_tv_search();
            ui_tv_moving = 1;
        }
        return 1;
    }
''', '''        ui_tv_cur = av_clip(ui_tv_cur, 0, (int)n);
        if (n > 0 && ui_tv_cur > 0) {
            ui_tv_cur = ui_ed_del(ui_tv_q, ui_tv_cur, 0);
            ui_tv_search();
            ui_tv_moving = 1;
        }
        return 1;
    }
    case SDLK_DELETE:                           /* v100h */
        if (ui_sf_active(is))
            return 0;
        if (ui_tv_q[0]) {
            ui_tv_cur = ui_ed_del(ui_tv_q, ui_tv_cur, 1);
            ui_tv_search();
            ui_tv_moving = 1;
        }
        return 1;
''')
patch("tv draw", '''            snprintf(vis, sizeof(vis), "%s", ui_tv_q);
            while (vis[0] && ui_text_width(vis, tpx) > fw) {    /* too long for the box: the end of it stays in sight, with the caret */
                int n = 1;

                while ((vis[n] & 0xC0) == 0x80)
                    n++;                        /* a whole character at a time */
                memmove(vis, vis + n, strlen(vis + n) + 1);
            }
            ui_label(tx, cy, vis, tpx, 255, 255, 255, al);
            caret.x = tx + ui_text_width(vis, tpx) + 2;''', '''            int c = av_clip(ui_tv_cur, 0, (int)strlen(ui_tv_q)), st = ui_ed_start(ui_tv_q, c, tpx, fw), n;

            ui_tv_cur = c;
            ui_ed_gx[1] = tx;
            ui_ed_gs[1] = st;
            ui_ed_gp[1] = tpx;
            snprintf(vis, sizeof(vis), "%s", ui_tv_q + st);
            for (n = (int)strlen(vis); n > 0 && ui_text_width(vis, tpx) > fw; ) {      /* what is after the caret and does not fit goes */
                do
                    n--;
                while (n > 0 && (vis[n] & 0xC0) == 0x80);
                vis[n] = 0;
            }
            ui_label(tx, cy, vis, tpx, 255, 255, 255, al);
            caret.x = tx + ui_ed_cx(ui_tv_q, st, c, tpx) + 2;''')
patch("tv click", "        ui_tv_searching = 1;                    /* v65: a tap on the box: the caret blinks and the keys type into it */\n",
      "        ui_tv_searching = 1;                    /* v65: a tap on the box: the caret blinks and the keys type into it */\n"
      "        if (ui_tv_q[0])\n            ui_tv_cur = ui_ed_hit(ui_tv_q, ui_ed_gs[1], ui_ed_gp[1], x - ui_ed_gx[1]);\n")
patch("tv unpark caret", "    ui_tv_lkey = 0;", "    ui_tv_cur = (int)strlen(ui_tv_q);\n    ui_tv_lkey = 0;")

patch("pk text", "            strcat(ui_pk_filter, t);\n", "            ui_pkf_cur = ui_ed_ins(ui_pk_filter, sizeof(ui_pk_filter), ui_pkf_cur, t);\n")
patch("pk backspace", '''        } else if (k == SDLK_BACKSPACE) {
            size_t n = strlen(ui_pk_filter);

            if (ctrl) {
                ui_pk_filter[0] = 0;
            } else {
                while (n > 0 && (ui_pk_filter[n - 1] & 0xC0) == 0x80)
                    n--;                        /* a whole character */
                if (n > 0)
                    ui_pk_filter[n - 1] = 0;
            }
            ui_pk_search_start();''', '''        } else if (k == SDLK_DELETE && ui_pk_filter[0]) {
            ui_pkf_cur = ui_ed_del(ui_pk_filter, ui_pkf_cur, 1);
            ui_pk_search_start();
        } else if (k == SDLK_BACKSPACE) {
            if (ctrl) {
                ui_pk_filter[0] = 0;
                ui_pkf_cur = 0;
            } else {
                ui_pkf_cur = ui_ed_del(ui_pk_filter, ui_pkf_cur, 0);
            }
            ui_pk_search_start();''')
patch("pk draw", '''                snprintf(tmp, sizeof(tmp), "%s", ui_pk_filter);
                ui_fit_text(tmp, 17, FFMAX(rm - 10, 20));
                tw = ui_text_width(tmp, 17);''', '''                int c = av_clip(ui_pkf_cur, 0, (int)strlen(ui_pk_filter)), st = ui_ed_start(ui_pk_filter, c, 17, FFMAX(rm - 10, 20));

                ui_pkf_cur = c;
                ui_ed_gx[2] = tx0 + 4;
                ui_ed_gs[2] = st;
                ui_ed_gp[2] = 17;
                snprintf(tmp, sizeof(tmp), "%s", ui_pk_filter + st);
                ui_fit_text(tmp, 17, FFMAX(rm - 10, 20));
                tw = ui_ed_cx(ui_pk_filter, st, c, 17);''')
patch("pk click", "            ;                                   /* v90c: a click on the search pill itself: nothing under it is touched */",
      "            ui_pkf_cur = ui_ed_hit(ui_pk_filter, ui_ed_gs[2], ui_ed_gp[2], ui_hov_x - ui_ed_gx[2]);     /* v100h: the caret goes where the click is */")

# ---- 2. a song: Load lyrics file... (the music screen shows lyrics, not subtitles)
patch("lyrics override", "static void ui_ly_load(VideoState *is, const char *path)\n{",
      "static char ui_ly_over[4096], ui_ly_over_for[4096];     /* v100h: a lyrics file chosen by hand, and the song it is for */\n\nstatic void ui_ly_load(VideoState *is, const char *path)\n{")
patch("lyrics load", "    for (i = 0; i < 2 && !f; i++) {\n        snprintf(file, sizeof(file), \"%.*s%s\", n, path, ext[i]);",
      "    if (ui_ly_over[0] && !strcmp(ui_ly_over_for, path))\n        f = fopen(ui_ly_over, \"rb\");\n    for (i = 0; i < 2 && !f; i++) {\n        snprintf(file, sizeof(file), \"%.*s%s\", n, path, ext[i]);")
patch("panel rows song", '''            if (is && ui_ly_n > 0)
                ui_pb_add(r, &n, UI_PB_LYON, 0, UI_PB_ROW);
            else
                ui_pb_add(r, &n, UI_PB_STPICK, -2, UI_PB_ROW);
            return n;''', '''            if (!is) {
                ui_pb_add(r, &n, UI_PB_STPICK, -2, UI_PB_ROW);
            } else {
                if (ui_ly_n > 0)
                    ui_pb_add(r, &n, UI_PB_LYON, 0, UI_PB_ROW);
                ui_pb_add(r, &n, UI_PB_STLOAD, 0, UI_PB_ROW);
            }
            return n;''')
patch("load click", "            if (is && ui_st_real_video(is)) {\n                ui_menu_open = 0;\n                ui_info_open = 0;\n                ui_pk_start(3);",
      "            if (is) {\n                ui_menu_open = 0;\n                ui_info_open = 0;\n                ui_pk_start(ui_st_real_video(is) ? 3 : 4);")
patch("load label", r'"Load subtitle file\xe2\x80\xa6", 17,',
      r'cur_tab->is && ui_st_real_video(cur_tab->is) ? "Load subtitle file\xe2\x80\xa6" : "Load lyrics file\xe2\x80\xa6", 17,')
patch("picker modes", "ui_pk_mode = item == 2 || item == 3 ? item : 0; ", "ui_pk_mode = item >= 2 && item <= 4 ? item : 0; ")
patch("picker filter", "    if (ui_pk_mode == 3)\n        return ui_st_ext_ok(name);",
      "    if (ui_pk_mode == 3)\n        return ui_st_ext_ok(name);\n    if (ui_pk_mode == 4)\n        return dot && (!av_strcasecmp(dot, \".lrc\") || !av_strcasecmp(dot, \".txt\"));")
patch("picker title", 'return ui_pk_mode == 3 ? "Load subtitle file" :', 'return ui_pk_mode == 4 ? "Load lyrics file" : ui_pk_mode == 3 ? "Load subtitle file" :')
patch("picker ok 1", "    if (ui_pk_mode == 3) {                      /* v100g", "    if (ui_pk_mode >= 3) {                      /* v100g")
patch("picker ok 2", "            if (is && ui_st_real_video(is))\n                ui_st_drop(is, path);",
      '''            if (ui_pk_mode == 4) {              /* v100h: the lyrics of this song */
                av_strlcpy(ui_ly_over, path, sizeof(ui_ly_over));
                av_strlcpy(ui_ly_over_for, q_items[q_pos], sizeof(ui_ly_over_for));
                ui_ly_path[0] = 0;              /* read again on the next drawing */
                if (is)
                    is->force_refresh = 1;
            } else if (is && ui_st_real_video(is)) {
                ui_st_drop(is, path);
            }''')

# ---- 3. the title on the music screen is trimmed like the small tiles
patch("music title", '''    av_strlcpy(name, e ? e->value : av_basename(path), sizeof(name));
    ui_tv_clean(name);''', '''    if (e) {                                    /* v100h: the same trimming as the small tiles (the .m stands in for an extension) */
        char tt[300];

        snprintf(tt, sizeof(tt), "%s.m", e->value);
        for (i = 0; tt[i]; i++)
            if (tt[i] == '/')
                tt[i] = '-';
        ui_tv_name(tt, name, sizeof(name));
    } else {
        ui_tv_name(path, name, sizeof(name));
    }''')

# ---- 4. a song in its PiP window gets a tile in the main window's Stripfilm, like a video
patch("standin decl", "static void ui_pip_standin(VideoState *is);     /* v96c */",
      "static void ui_pip_standin(VideoState *is);     /* v96c */\nstatic void ui_pip_music_standin(VideoState *is);   /* v100h */\nstatic int ui_tv_on(VideoState *is);")
patch("picture", "    if (ui_pip_music_now(is))\n        ui_pip_placeholder(is);                 /* v95b: the music is in its PiP window */",
      "    if (ui_pip_music_now(is)) {\n        if (ui_tv_on(is) && ui_sfm_fits(is))\n            ui_pip_music_standin(is);           /* v100h: the Stripfilm has a tile for it, with the note inside */\n        else\n            ui_pip_placeholder(is);             /* v95b: the music is in its PiP window */\n    }")
patch("standin fn", "/* v96: the title of the window (what the dock and the window switcher show)", r'''static void ui_pip_music_standin(VideoState *is)       /* v100h: the music screen's shape, a dark panel with the note, as the video's */
{
    SDL_Texture *prev;
    int w = FFMIN(is->width, 1920), h = is->width > 0 ? (int)((double)w * is->height / is->width) : 0;

    ui_live_ok = 0;
    if (w < 16 || h < 16)
        return;
    if (!ui_live_tex || ui_live_w != w || ui_live_h != h) {
        if (ui_live_tex)
            SDL_DestroyTexture(ui_live_tex);
        ui_live_tex = ui_make_target(w, h);
        ui_live_w = w;
        ui_live_h = h;
        ui_live_note = 0;
        if (ui_live_tex)
            SDL_SetTextureBlendMode(ui_live_tex, SDL_BLENDMODE_BLEND);
    }
    if (!ui_live_tex)
        return;
    if (!ui_live_note) {
        prev = SDL_GetRenderTarget(renderer);
        SDL_SetRenderTarget(renderer, ui_live_tex);
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
        SDL_SetRenderDrawColor(renderer, 14, 14, 16, 255);
        SDL_RenderClear(renderer);
        ui_pip_note(w, h);
        SDL_SetRenderTarget(renderer, prev);
        ui_live_note = 1;
    }
    ui_live_rect = (SDL_Rect){ is->xleft, is->ytop, is->width, is->height };
    ui_live_ok = 1;
}

/* v96: the title of the window (what the dock and the window switcher show)''')

open(F, "w", encoding="utf-8").write(src)
print("Done: v100h")
