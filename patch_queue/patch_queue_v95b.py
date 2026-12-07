#!/usr/bin/env python3
"""patch_queue_v95b.py: v95b on top of v95 (fftools/ffplay.c).

Usage: python3 ~/build/patch_queue_v95b.py [path/to/ffplay.c]   (default: ~/build/ffmpeg-6.1.1/fftools/ffplay.c)

Every edit must match exactly once; if any does not, nothing is written. A second run prints "already there" for every edit and changes nothing.
"""
import os, sys

EDITS = [
    ('rep', 'Tab: types before the struct', r'''typedef struct Tab {
''', r'''/* v95b: what a tab's PiP window needs beyond v95 (the corners, the volume slider, the music tiles, the seek preview). One struct, so
   a tab that is copied can forget all of it in one go (ui_pip_reset). */
#define UI_PIP_CV 10
#define UI_PIP_TX 8
typedef struct UiPipCv {
    char *path;
    SDL_Texture *tex;                   /* the cover as a texture of the PiP window's own renderer (NULL: the file has no picture) */
    int w, h, cw, ch, tr, tg, tb;
    int64_t used;
} UiPipCv;
typedef struct UiPipTx {
    char s[96];
    int px, w, h;
    SDL_Texture *tex;
} UiPipTx;
typedef struct UiPipSt {
    int music;                          /* 1 = the window shows music tiles, 0 = a video picture */
    double ar;                          /* the shape (width / height) the window keeps */
    int rs, rgx, rgy, rwx, rwy, rww, rwh;       /* a corner is being dragged: which one, and where the mouse and the window were */
    int pd, pdmoved, pdmode, ptile, pgx, pgy, pwx, pwy;     /* a press on the music tiles: it becomes a row drag (mode 1) or a window drag (mode 2) */
    double pf0;
    int vol;                            /* the volume slider is being dragged */
    double seek_f;                      /* where the seek bar is dragged to (0 to 1) */
    int64_t seek_t;
    double fpos, ffree, spc;            /* the row: where it is (an item number, between two items while it glides), where the fingers took it, pixels per item */
    int ftgt, ffree_on, fdrag, fq;
    int64_t ffree_t, ft, ftouch;
    SDL_Rect hr[8];                     /* the tiles drawn last, far to near, for clicks */
    int hi[8], nh;
    SDL_Texture *th_tex;                /* the seek preview shown over the bar */
    int th_key;
    UiPipCv cv[UI_PIP_CV];
    UiPipTx tx[UI_PIP_TX];
    int tx_next;
} UiPipSt;

typedef struct Tab {
'''),
    ('rep', 'Tab: pipx field', r'''    float pip_alpha;                    /* v95: how visible the bar is, 0 to 1 */
} Tab;''', r'''    float pip_alpha;                    /* v95: how visible the bar is, 0 to 1 */
    UiPipSt pipx;                       /* v95b: the rest of the PiP window's state */
} Tab;'''),
    ('rep', 'prototypes', r'''static void ui_pip_placeholder(VideoState *is);
''', r'''static void ui_pip_placeholder(VideoState *is);
static int  ui_pip_music_now(VideoState *is);   /* v95b */
static int  ui_pip_hover_any(void);             /* v95b */
'''),
    ('rep', 'UiCov: small copy fields', r'''    SDL_Texture *ntex;
} UiCov;''', r'''    SDL_Texture *ntex;
    uint8_t *ppx;               /* v95b: a half-size copy of the pixels, for the PiP windows (their renderer cannot use the textures above) */
    int pw, ph, pcw, pch;
} UiCov;'''),
    ('rep', 'UiCov: make the small copy', r'''            av_freep(&c->px);
            if (c->npx) {''', r'''            if (c->px && c->w >= 2 && c->h >= 2) {      /* v95b: the small copy (2 x 2 pixels made into one) */
                int sw = c->w / 2, sh = c->h / 2, xx, yy, cc;

                c->ppx = av_malloc((size_t)sw * sh * 4);
                if (c->ppx) {
                    for (yy = 0; yy < sh; yy++)
                        for (xx = 0; xx < sw; xx++)
                            for (cc = 0; cc < 4; cc++) {
                                const uint8_t *q0 = c->px + ((size_t)(yy * 2) * c->w + xx * 2) * 4 + cc;

                                c->ppx[((size_t)yy * sw + xx) * 4 + cc] = (q0[0] + q0[4] + q0[c->w * 4] + q0[c->w * 4 + 4] + 2) / 4;
                            }
                    c->pw = sw;
                    c->ph = sh;
                    c->pcw = FFMAX(c->cw / 2, 1);
                    c->pch = FFMAX(c->ch / 2, 1);
                }
            }
            av_freep(&c->px);
            if (c->npx) {'''),
    ('rep', 'ui_cov_small', r'''/* The picture of a file, if it is ready, and the color for its disc:''', r'''/* v95b: the small copy of a cover's pixels (for a PiP window). 0 = still being read, 1 = ready, 2 = the file has no picture */
static int ui_cov_small(const char *path, const uint8_t **px, int *w, int *h, int *cw, int *ch, int *tr, int *tg, int *tb)
{
    int i, st = 0;

    if (!path || !ui_cov_mu)
        return 0;
    SDL_LockMutex(ui_cov_mu);
    for (i = 0; i < ui_cov_n; i++)
        if (!strcmp(ui_cov[i].path, path)) {
            if (ui_cov[i].state == 2 && ui_cov[i].ppx) {
                *px = ui_cov[i].ppx;
                *w = ui_cov[i].pw;
                *h = ui_cov[i].ph;
                *cw = ui_cov[i].pcw;
                *ch = ui_cov[i].pch;
                *tr = ui_cov[i].tr;
                *tg = ui_cov[i].tg;
                *tb = ui_cov[i].tb;
                st = 1;
            } else if (ui_cov[i].state == 3 || (ui_cov[i].state == 2 && !ui_cov[i].ppx)) {
                st = 2;
            }
            break;
        }
    SDL_UnlockMutex(ui_cov_mu);
    return st;
}

/* The picture of a file, if it is ready, and the color for its disc:'''),
    ('rep', 'thumbs of another tab', r'''    if (!UI_THUMBS || is->ui_thumb_id || !is->ic || ui_bg)     /* no previews for a window nobody sees */
        return;''', r'''    if (is->ui_thumb_id > 0 && is->ui_thumb_id != ui_th.id)    /* v95b: the previews that are loaded belong to another tab's stream: this one gets its own again */
        is->ui_thumb_id = 0;
    if (!UI_THUMBS || is->ui_thumb_id || !is->ic || ui_bg)     /* no previews for a window nobody sees */
        return;'''),
    ('rep', 'cursor stays in ui_ib_apply', r'''    if (!cur_tab || !cur_tab->window || ui_win_mode == 2)
        return;
    SDL_GetMouseState(&mx, &my);''', r'''    if (!cur_tab || !cur_tab->window || ui_win_mode == 2)
        return;
    if (SDL_GetMouseFocus() != cur_tab->window)
        return;                                 /* v95b: the mouse is in a PiP window: its corners have their own cursor */
    SDL_GetMouseState(&mx, &my);'''),
    ('rep', 'cursor hide timer', r'''if (!cursor_hidden && !ui_hover && !ui_drag && !ui_menu_open && !ui_prefs_open && !ui_pk_open && av_gettime_relative()''', r'''if (!cursor_hidden && !ui_hover && !ui_drag && !ui_menu_open && !ui_prefs_open && !ui_pk_open && !ui_pip_hover_any() && av_gettime_relative()'''),
    ('rep', 'video_display: music note', r'''            if (is->audio_st && is->show_mode != SHOW_MODE_VIDEO)
                video_audio_display(is);
            else if (is->video_st && cur_tab->pip_win)''', r'''            if (ui_pip_music_now(is))
                ui_pip_placeholder(is);         /* v95b: the music is in its PiP window */
            else if (is->audio_st && is->show_mode != SHOW_MODE_VIDEO)
                video_audio_display(is);
            else if (is->video_st && cur_tab->pip_win)'''),
    ('rep', 'video_display: no tiles', r'''            is->height = full_h;
        }
        ui_flow_draw(is);''', r'''            is->height = full_h;
        }
        if (ui_pip_music_now(is))
            ui_flow_n = 0;                      /* v95b: the tiles are in the PiP window */
        else
            ui_flow_draw(is);'''),
    ('rep', 'tab view reset', r'''/* Called by main() at the top of its loop: the tab that was asked for becomes the current one */
static void ui_tab_apply(void)''', r'''/* v95b: the view state is one set of globals, shared by every tab. A music tab keeps its queue view switched on (ui_vflow, and how far
   the picture has shrunk into its tile), so the next tab that was shown opened as small tiles, and the row of tiles glided there from
   the other tab's item. Whatever tab is shown starts from a clean view; a song switches its own queue view on again when it is drawn. */
static void ui_tab_view_reset(void)
{
    ui_vflow = 0;
    ui_vflow_auto = 0;
    ui_vflow_p = 0.0;
    ui_vflow_ep = 0.0;
    ui_vflow_t = 0;
    ui_flow_vmode = 0;
    ui_sf_mode = 0;
    ui_sf_lift_px = 0;
    ui_tv_audio = 0;
    ui_flow_n = 0;
    ui_flow_moving = 0;
    ui_flow_free_on = 0;
    ui_flow_sd = 0;
    ui_flow_press = -1;
    ui_flow_dragging = 0;
    ui_flow_touch = 0;
    ui_flow_pos = ui_flow_target = FFMAX(q_pos, 0);
    ui_flow_last_q = q_pos;
    ui_bd_key[0] = 0;                           /* the backdrop takes its colours from this tab's picture */
}

/* Called by main() at the top of its loop: the tab that was asked for becomes the current one */
static void ui_tab_apply(void)'''),
    ('rep', 'tab apply calls reset', r'''    cur_tab = ui_tabs[to].used ? &ui_tabs[to] : &ui_tabs[ui_tab_order[0]];
''', r'''    cur_tab = ui_tabs[to].used ? &ui_tabs[to] : &ui_tabs[ui_tab_order[0]];
    ui_tab_view_reset();                        /* v95b */
'''),
    ('reg', 'R1', r'''static int ui_pip_ok(Tab *t)''', r'''static Tab *ui_pip_of(Uint32 id)''', r'''static int ui_pip_isvid(Tab *t)                 /* a picture is there to take out: a video (a cover is not one) */
{
    VideoState *is = t->is;

    return is && is->video_st && !(is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC);
}

static int ui_pip_ok(Tab *t)                    /* v95b: a video's picture or music (its tiles) can go to a PiP window */
{
    return ui_pip_isvid(t) || (t->is && t->is->audio_st);
}

static int ui_pip_music(Tab *t)                 /* v95b: the PiP window of this tab shows music tiles, not a picture */
{
    return !ui_pip_isvid(t) && t->is && t->is->audio_st;
}

static int ui_pip_music_now(VideoState *is)     /* v95b: the shown tab's music is in its PiP window (the main window shows a note instead) */
{
    return cur_tab->pip_win && is && is->audio_st &&
           !(is->video_st && !(is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC));
}

static int ui_pip_hover_any(void)               /* v95b: the mouse is in a PiP window (the main window must not hide the cursor then) */
{
    int k;

    for (k = 0; k < UI_TAB_MAX; k++)
        if (ui_tabs[k].used && ui_tabs[k].pip_win && ui_tabs[k].pip_in)
            return 1;
    return 0;
}

static int ui_tab_pip_show(Tab *t)              /* the tab has a PiP toggle */
{
    return ui_pip_ok(t) || t->pip_win;
}

static int ui_tab_mute_show(Tab *t)             /* the tab has a stream with sound: its speaker */
{
    return t->is && t->is->audio_st;
}

static void ui_pip_reset(Tab *t)                /* a tab copied from another one has no PiP of its own */
{
    t->pip_win = NULL;
    t->pip_ren = NULL;
    t->pip_tex = NULL;
    t->pip_id = 0;
    t->pip_auto = 0;
    t->pip_is = NULL;
    t->pip_vp = NULL;
    t->pip_pts = 0.0;
    t->pip_serial = 0;
    t->pip_mx = t->pip_my = 0;
    t->pip_in = 0;
    t->pip_seeking = 0;
    t->pip_bar_until = 0;
    t->pip_drawn = 0;
    t->pip_alpha = 0.0f;
    memset(&t->pipx, 0, sizeof(t->pipx));       /* v95b: (the pointers in it belong to the tab it was copied from) */
}

'''),
    ('reg', 'R2', r'''static void ui_pip_free_window(Tab *t)          /* only the window''', r'''static void ui_pip_close(Tab *t)''', r'''static void ui_pip_free_window(Tab *t)          /* only the window, the renderer and the textures go */
{
    int k;

    if (t->pip_win)
        SDL_CaptureMouse(SDL_FALSE);            /* v95b: a drag that was going on has no window to follow any more */
    for (k = 0; k < UI_PIP_CV; k++) {           /* v95b: the textures of the window's renderer go before it does */
        if (t->pipx.cv[k].tex)
            SDL_DestroyTexture(t->pipx.cv[k].tex);
        av_freep(&t->pipx.cv[k].path);
    }
    for (k = 0; k < UI_PIP_TX; k++)
        if (t->pipx.tx[k].tex)
            SDL_DestroyTexture(t->pipx.tx[k].tex);
    if (t->pipx.th_tex)
        SDL_DestroyTexture(t->pipx.th_tex);
    memset(&t->pipx, 0, sizeof(t->pipx));
    if (t->pip_tex)
        SDL_DestroyTexture(t->pip_tex);
    if (t->pip_ren)
        SDL_DestroyRenderer(t->pip_ren);
    if (t->pip_win)
        SDL_DestroyWindow(t->pip_win);
    t->pip_tex = NULL;
    t->pip_ren = NULL;
    t->pip_win = NULL;
    t->pip_id = 0;
    t->pip_is = NULL;
    t->pip_vp = NULL;
    t->pip_in = 0;
    t->pip_seeking = 0;
}

'''),
    ('reg', 'R3', r'''static SDL_HitTestResult SDLCALL ui_pip_hit(''', r'''/* A small speaker: a box, a cone''', r'''/* v95b: the foot of the window. The seek bar runs along it (at the bottom, as it did), with the volume slider at its right end
   once the window is wide enough; both are taken in the bottom UI_PIP_STRIP px. The corners are kept clear of them. */
#define UI_PIP_STRIP 22
typedef struct { int sx0, sx1, vx0, vx1, vw, ty; } UiPipLay;

static void ui_pip_lay(int w, int h, UiPipLay *L)
{
    L->vw = w >= 420 ? 80 : w >= 300 ? 54 : 0;  /* a small window has no slider: the speaker and the wheel do the volume */
    L->sx0 = 24;
    L->vx1 = w - 24;
    L->vx0 = L->vx1 - L->vw;
    L->sx1 = L->vw ? L->vx0 - 26 : L->vx1;
    L->ty = h - 9;                              /* the middle of the tracks */
}

/* v95b: like the miniplayer before it, the window is resized from its corners only (and keeps its shape). 0 = not in a corner. */
static int ui_pip_corner(int w, int h, int x, int y)
{
    int c = w >= 300 ? 18 : 14;

    if (x < c && y < c)
        return UI_EDGE_L | UI_EDGE_T;
    if (x >= w - c && y < c)
        return UI_EDGE_R | UI_EDGE_T;
    if (x < c && y >= h - c)
        return UI_EDGE_L | UI_EDGE_B;
    if (x >= w - c && y >= h - c)
        return UI_EDGE_R | UI_EDGE_B;
    return 0;
}

/* What is at (x, y): 1 = play / pause, 2 = speaker, 3 = back to the tab, 4 = close, 5 = seek bar, 6 = volume slider, 7 = the small
   speaker of the volume slider, 0 = the picture */
static int ui_pip_zone(int w, int h, int x, int y)
{
    UiPipLay L;

    ui_pip_lay(w, h, &L);
    if (y >= h - UI_PIP_STRIP) {
        if (L.vw && x >= L.vx0 - 24 && x < L.vx0 - 4)
            return 7;
        if (x >= L.sx0 - 8 && x < L.sx1 + 4)
            return 5;
        if (L.vw && x >= L.vx0 - 4 && x < L.vx1 + 8)
            return 6;
        return 0;
    }
    if (y >= 0 && y < UI_PIP_BAR) {
        if (x >= 8 && x < 48)
            return 1;
        if (x >= 48 && x < 88)
            return 2;
        if (x >= w - 48 && x < w - 8)
            return 4;
        if (x >= w - 88 && x < w - 48)
            return 3;
    }
    return 0;
}

static SDL_HitTestResult SDLCALL ui_pip_hit(SDL_Window *win, const SDL_Point *a, void *data)
{
    Tab *t = data;
    int w, h, bar = t->pip_alpha > 0.05f;

    SDL_GetWindowSize(win, &w, &h);
    if (ui_pip_corner(w, h, a->x, a->y))
        return SDL_HITTEST_NORMAL;              /* the corners are ours: they resize the window by hand, keeping its shape */
    if (t->pipx.music || t->pipx.rs || t->pipx.pd)
        return SDL_HITTEST_NORMAL;              /* music tiles are pressed and swiped: a press that is not on a tile moves the window by hand */
    if (a->y >= h - UI_PIP_STRIP)
        return SDL_HITTEST_NORMAL;              /* the seek bar and the volume slider are clicks (and drags) */
    if (bar && a->y < UI_PIP_BAR && (a->x < 88 || a->x >= w - 88))
        return SDL_HITTEST_NORMAL;              /* the buttons are clicks */
    return SDL_HITTEST_DRAGGABLE;               /* the picture moves the window */
}

'''),
    ('reg', 'R4', r'''/* The bar of the PiP window (the renderer is the PiP window's: the caller has swapped it in) */''', r'''static void ui_pip_open(Tab *t)
{''', r'''/* ----- v95b: text, covers and seek previews for the PiP window. Its renderer is its own, so it cannot use the textures of the main
   window: the text, the covers (from the cover cache's small copy of the pixels) and the preview are made for it here. ----- */
static SDL_Texture *ui_pip_text(Tab *t, const char *s, int px, int *tw, int *th)
{
    TTF_Font *font = ui_font(px);
    SDL_Color white = { 255, 255, 255, 255 };
    SDL_Surface *surf;
    int i;

    if (!font || !*s)
        return NULL;
    for (i = 0; i < UI_PIP_TX; i++)
        if (t->pipx.tx[i].tex && t->pipx.tx[i].px == px && !strcmp(t->pipx.tx[i].s, s)) {
            *tw = t->pipx.tx[i].w;
            *th = t->pipx.tx[i].h;
            return t->pipx.tx[i].tex;
        }
    surf = TTF_RenderUTF8_Blended(font, s, white);
    if (!surf)
        return NULL;
    i = t->pipx.tx_next;
    t->pipx.tx_next = (i + 1) % UI_PIP_TX;
    if (t->pipx.tx[i].tex)
        SDL_DestroyTexture(t->pipx.tx[i].tex);
    t->pipx.tx[i].tex = SDL_CreateTextureFromSurface(t->pip_ren, surf);
    snprintf(t->pipx.tx[i].s, sizeof(t->pipx.tx[i].s), "%s", s);
    t->pipx.tx[i].px = px;
    t->pipx.tx[i].w = *tw = surf->w;
    t->pipx.tx[i].h = *th = surf->h;
    SDL_FreeSurface(surf);
    return t->pipx.tx[i].tex;
}

static void ui_pip_label(Tab *t, int x, int cy, const char *s, int px, int r, int g, int b, int a)
{
    int w = 0, h = 0;
    SDL_Texture *tex = ui_pip_text(t, s, px, &w, &h);
    SDL_Rect dst;

    if (!tex) {                                 /* no font: the pixel font */
        SDL_SetRenderDrawColor(t->pip_ren, r, g, b, a);
        ui_text(x, cy - 8, s);
        return;
    }
    dst.x = x;
    dst.y = cy - h / 2;
    dst.w = w;
    dst.h = h;
    SDL_SetTextureColorMod(tex, r, g, b);
    SDL_SetTextureAlphaMod(tex, a);
    SDL_RenderCopy(t->pip_ren, tex, NULL, &dst);
}

static void ui_pip_label_c(Tab *t, int cx, int cy, const char *s, int px, int r, int g, int b, int a)
{
    ui_pip_label(t, cx - ui_text_width(s, px) / 2, cy, s, px, r, g, b, a);
}

/* A small label in a dark pill, centred on cx (kept inside a window w wide) */
static void ui_pip_tip(Tab *t, int cx, int cy, const char *s, int w)
{
    int pw = ui_text_width(s, 13) + 16, x = av_clip(cx - pw / 2, 4, FFMAX(w - pw - 4, 4));
    SDL_Rect pill = { x, cy - 10, pw, 20 };

    SDL_SetRenderDrawColor(t->pip_ren, 0, 0, 0, 185);
    ui_pill(&pill);
    ui_pip_label(t, x + 8, cy, s, 13, 245, 245, 245, 255);
}

/* The preview of the seek bar for the fraction f of the stream, as a texture of the PiP window (NULL if there is none: the previews
   are made for the stream of the shown tab, and not for short clips, songs or streams) */
static SDL_Texture *ui_pip_thumb(Tab *t, VideoState *is, double f, int *tw, int *th)
{
    int n = ui_th.n, idx, d, found = -1, key;

    if (!UI_THUMBS || !is || ui_th.id <= 0 || ui_th.id != is->ui_thumb_id || n <= 0)
        return NULL;
    idx = av_clip((int)(f * n), 0, n - 1);
    for (d = 0; d < n && found < 0; d++) {
        if (idx - d >= 0 && __atomic_load_n(&ui_th.t[idx - d].ready, __ATOMIC_ACQUIRE))
            found = idx - d;
        else if (idx + d < n && __atomic_load_n(&ui_th.t[idx + d].ready, __ATOMIC_ACQUIRE))
            found = idx + d;
    }
    if (found < 0)
        return NULL;
    key = ui_th.id * 1000 + found;
    if (!t->pipx.th_tex || t->pipx.th_key != key) {
        if (t->pipx.th_tex)
            SDL_DestroyTexture(t->pipx.th_tex);
        t->pipx.th_tex = SDL_CreateTexture(t->pip_ren, SDL_PIXELFORMAT_RGBA32, SDL_TEXTUREACCESS_STATIC, ui_th.w, ui_th.h);
        t->pipx.th_key = key;
        if (!t->pipx.th_tex)
            return NULL;
        SDL_UpdateTexture(t->pipx.th_tex, NULL, ui_th.t[found].rgba, ui_th.w * 4);
        SDL_SetTextureBlendMode(t->pipx.th_tex, SDL_BLENDMODE_NONE);
    }
    *tw = ui_th.w;
    *th = ui_th.h;
    return t->pipx.th_tex;
}

static UiPipCv *ui_pip_cv_find(Tab *t, const char *path)
{
    int k;

    for (k = 0; k < UI_PIP_CV; k++)
        if (t->pipx.cv[k].path && !strcmp(t->pipx.cv[k].path, path))
            return &t->pipx.cv[k];
    return NULL;
}

/* The cover of a file as a texture of this PiP window. The first call starts the reading (in the cover cache, which the tiles of the
   main window use too); the texture is made once the pixels are there. Must be called while the main renderer is the current one:
   the cover cache makes its own textures with it. */
static void ui_pip_cv_make(Tab *t, const char *path)
{
    const uint8_t *px = NULL;
    int sw = 0, sh = 0, scw = 0, sch = 0, tr = 0, tg = 0, tb = 0, st, k, old = 0, cw, ch;
    UiPipCv *c;

    if (!path || ui_pip_cv_find(t, path))
        return;
    ui_cov_get(path, &cw, &ch);
    st = ui_cov_small(path, &px, &sw, &sh, &scw, &sch, &tr, &tg, &tb);
    if (st == 0)
        return;                                 /* still being read: asked again at the next picture */
    for (k = 1; k < UI_PIP_CV; k++)
        if (t->pipx.cv[k].used < t->pipx.cv[old].used)
            old = k;
    c = &t->pipx.cv[old];
    if (c->tex)
        SDL_DestroyTexture(c->tex);
    av_freep(&c->path);
    memset(c, 0, sizeof(*c));
    c->path = av_strdup(path);
    if (!c->path)
        return;
    c->used = av_gettime_relative();
    if (st == 1 && px) {
        c->tex = SDL_CreateTexture(t->pip_ren, SDL_PIXELFORMAT_RGBA32, SDL_TEXTUREACCESS_STATIC, sw, sh);
        if (c->tex) {
            SDL_UpdateTexture(c->tex, NULL, px, sw * 4);
            SDL_SetTextureBlendMode(c->tex, SDL_BLENDMODE_BLEND);
            c->w = sw;
            c->h = sh;
            c->cw = scw;
            c->ch = sch;
            c->tr = tr;
            c->tg = tg;
            c->tb = tb;
        }
    }
}

static void ui_pip_qinfo(Tab *t, int *q, int *n)   /* the tab's queue: the playing item and how many there are */
{
    Tab *keep = cur_tab;

    cur_tab = t;                                /* (q_pos and q_count are macros for the current tab's) */
    *q = q_pos;
    *n = q_count;
    cur_tab = keep;
}

/* The row of tiles glides to its target, follows the fingers while they scroll it, and settles on the nearest item. 1 = still moving. */
static int ui_pip_row_step(Tab *t, int q, int n, int64_t now)
{
    UiPipSt *p = &t->pipx;
    int first = !p->ft;
    double dt = p->ft ? av_clipd((now - p->ft) / 1000000.0, 0.0, 0.1) : 0.0;

    p->ft = now;
    if (n <= 0 || q < 0) {
        p->fpos = 0.0;
        p->ftgt = 0;
        return 0;
    }
    if (first || q != p->fq) {                  /* the first look, or a new item started: the row goes to it */
        p->fq = q;
        p->ftgt = q;
        p->ffree_on = 0;
        p->fdrag = 0;
        if (first)
            p->fpos = q;
    }
    p->ftgt = av_clip(p->ftgt, 0, n - 1);
    if (!p->ffree_on && !p->fdrag && p->ftgt != q && now - p->ftouch > 6000000)
        p->ftgt = q;                            /* nobody has touched it for a while: back to the item that plays */
    if (p->ffree_on && !p->fdrag && now - p->ffree_t > 160000) {
        p->ftgt = av_clip((int)floor(p->ffree + 0.5), 0, n - 1);        /* the fingers are off: it settles on the nearest item */
        p->ffree_on = 0;
    }
    if (p->ffree_on) {
        p->fpos += (av_clipd(p->ffree, 0.0, n - 1) - p->fpos) * (1.0 - exp(-dt * 18.0));
        return 1;
    }
    p->fpos += (p->ftgt - p->fpos) * (1.0 - exp(-dt * 10.0));
    if (fabs(p->ftgt - p->fpos) > 0.003)
        return 1;
    p->fpos = p->ftgt;
    return 0;
}

/* What the music window shows: the items around the middle of the row (c - 3 ... c + 4), their covers made ready */
typedef struct {
    int n, q, c;                                /* the queue's length, the playing item, the item in the middle of the row */
    const char *path[8];
    char title[96], count[24];
} UiPipMusic;

static void ui_pip_music_gather(Tab *t, UiPipMusic *m, int c)
{
    Tab *keep = cur_tab;
    int k, i;

    memset(m, 0, sizeof(*m));
    cur_tab = t;
    m->n = q_count;
    m->q = q_pos;
    m->c = av_clip(c, 0, FFMAX(q_count - 1, 0));
    for (k = 0; k < 8; k++) {
        i = m->c - 3 + k;
        m->path[k] = (i >= 0 && i < q_count) ? q_items[i] : NULL;
    }
    if (m->n > 0) {
        ui_q_name(m->c, m->title, sizeof(m->title));
        snprintf(m->count, sizeof(m->count), "%d / %d", m->c + 1, q_count);
    }
    for (k = 0; k < 8; k++)
        ui_pip_cv_make(t, m->path[k]);
    cur_tab = keep;
}

/* The music window: a soft backdrop in the colour of the cover, and the row of covers (the middle one large, the others smaller and
   fading), the title of the one in the middle under them. The renderer is the PiP window's (the caller has swapped it in). */
static void ui_pip_music_draw(Tab *t, int w, int h, const UiPipMusic *m, double fpos, int64_t now)
{
    UiPipSt *p = &t->pipx;
    SDL_Renderer *rd = t->pip_ren;
    SDL_Vertex v[4];
    int idx[6] = { 0, 1, 2, 0, 2, 3 }, k, i, no = 0, ord[8], avail = h - 26, title = h >= 170 && m->n > 0;
    UiPipCv *mid = m->path[3] ? ui_pip_cv_find(t, m->path[3]) : NULL;
    int br = (mid && mid->tex) ? mid->tr : cfg_bar_r, bg = (mid && mid->tex) ? mid->tg : cfg_bar_g, bb = (mid && mid->tex) ? mid->tb : cfg_bar_b;
    int S0 = av_clip((int)FFMIN(avail * (title ? 0.52 : 0.62), w * 0.36), 32, 320), top, cy;

    for (k = 0; k < 4; k++) {                   /* a gradient: darker at the top */
        v[k].position.x = (k == 0 || k == 3) ? 0.0f : (float)w;
        v[k].position.y = k < 2 ? 0.0f : (float)h;
        v[k].color.r = (Uint8)(k < 2 ? br / 3 : br / 6);
        v[k].color.g = (Uint8)(k < 2 ? bg / 3 : bg / 6);
        v[k].color.b = (Uint8)(k < 2 ? bb / 3 : bb / 6);
        v[k].color.a = 255;
        v[k].tex_coord.x = v[k].tex_coord.y = 0;
    }
    SDL_RenderGeometry(rd, NULL, v, 4, idx, 6);
    SDL_SetRenderDrawBlendMode(rd, SDL_BLENDMODE_BLEND);
    top = (avail - S0 - (title ? 38 : 0)) / 2;
    if (top < 6)
        top = 6;
    cy = top + S0 / 2;
    p->spc = S0 * 0.80;
    p->nh = 0;
    for (k = 0; k < 8; k++) {
        i = m->c - 3 + k;
        if (i < 0 || i >= m->n || !m->path[k] || fabs(i - fpos) > 3.0)
            continue;
        ord[no++] = k;
    }
    for (k = 1; k < no; k++) {                  /* far to near: the middle one is drawn last, on top */
        int key = ord[k], j = k - 1;

        while (j >= 0 && fabs(m->c - 3 + ord[j] - fpos) < fabs(m->c - 3 + key - fpos)) {
            ord[j + 1] = ord[j];
            j--;
        }
        ord[j + 1] = key;
    }
    for (k = 0; k < no; k++) {
        int item = m->c - 3 + ord[k], s, cx, al, tw, th;
        double d = item - fpos, ad = fabs(d), sc, offs;
        UiPipCv *c = ui_pip_cv_find(t, m->path[ord[k]]);
        SDL_Rect dst, sh;

        sc = ad <= 1.0 ? 1.0 - 0.30 * ad : 0.70 - 0.16 * (ad - 1.0);
        offs = (ad <= 1.0 ? 0.80 * ad : 0.80 + 0.40 * (ad - 1.0)) * S0;
        s = (int)(S0 * FFMAX(sc, 0.3));
        cx = w / 2 + (d < 0 ? -1 : 1) * (int)offs;
        al = ad < 2.0 ? 255 : (int)(255 * av_clipd(3.0 - ad, 0.0, 1.0));
        tw = th = s;
        if (c && c->tex && c->cw > 0 && c->ch > 0) {
            if (c->cw >= c->ch)
                th = FFMAX(s * c->ch / c->cw, 1);
            else
                tw = FFMAX(s * c->cw / c->ch, 1);
        }
        dst.x = cx - tw / 2;
        dst.y = cy - th / 2;
        dst.w = tw;
        dst.h = th;
        sh = dst;
        sh.x -= 2;
        sh.y += 3;
        sh.w += 4;
        sh.h += 3;
        SDL_SetRenderDrawColor(rd, 0, 0, 0, 80 * al / 255);
        SDL_RenderFillRect(rd, &sh);
        if (c && c->tex) {
            SDL_Rect src = { 0, 0, c->cw, c->ch };

            SDL_SetTextureAlphaMod(c->tex, al);
            SDL_RenderCopy(rd, c->tex, &src, &dst);
            c->used = now;
        } else {                                /* no picture (or it is still being read): a tile in the bar colour with a note */
            double nx = dst.x + dst.w / 2.0, ny = dst.y + dst.h / 2.0, r = s * 0.11;

            SDL_SetRenderDrawColor(rd, av_clip(cfg_bar_r / 2 + 20, 0, 255), av_clip(cfg_bar_g / 2 + 20, 0, 255), av_clip(cfg_bar_b / 2 + 20, 0, 255), al);
            SDL_RenderFillRect(rd, &dst);
            SDL_SetRenderDrawColor(rd, 245, 245, 245, al * 3 / 4);
            ui_fan(nx - r, ny + s * 0.13, r, 0, 6.28318531, 20, 245, 245, 245, al * 3 / 4);
            ui_tb_line(nx, ny + s * 0.13, nx, ny - s * 0.22, 2.0);
            ui_tb_line(nx, ny - s * 0.22, nx + s * 0.15, ny - s * 0.11, 2.0);
        }
        if (item == m->q && m->n > 1) {         /* the item that plays has a thin frame in the bar colour, whichever one is in the middle */
            SDL_Rect fr = { dst.x - 2, dst.y - 2, dst.w + 4, dst.h + 4 };

            SDL_SetRenderDrawColor(rd, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255), av_clip(cfg_bar_b + 60, 0, 255), al);
            SDL_RenderDrawRect(rd, &fr);
        }
        if (p->nh < 8) {
            p->hr[p->nh] = dst;
            p->hi[p->nh] = item;
            p->nh++;
        }
    }
    if (title && m->title[0]) {
        char tt[96];
        int ty = top + S0 + 18;

        snprintf(tt, sizeof(tt), "%s", m->title);
        ui_fit_text(tt, 15, w - 40);
        ui_pip_label_c(t, w / 2, ty, tt, 15, 242, 242, 242, 240);
        if (m->n > 1)
            ui_pip_label_c(t, w / 2, ty + 17, m->count, 12, 220, 220, 220, 140);
    }
    SDL_SetRenderDrawBlendMode(rd, SDL_BLENDMODE_NONE);
}

static double ui_pip_aspect(Tab *t)             /* v95b: the shape the window keeps: the video's own (with its sample aspect), 16:9 for music */
{
    VideoState *is = t->is;
    AVRational sar;
    int vw, vh;

    if (!ui_pip_isvid(t))
        return 16.0 / 9.0;
    vw = FFMAX(is->video_st->codecpar->width, 16);
    vh = FFMAX(is->video_st->codecpar->height, 16);
    sar = av_guess_sample_aspect_ratio(is->ic, is->video_st, NULL);
    if (sar.num > 0 && sar.den > 0)
        vw = (int)((int64_t)vw * sar.num / sar.den);
    return (double)vw / vh;
}

static void ui_pip_fit(Tab *t, double ar)       /* the next item has another shape: same width, new height, the bottom edge stays */
{
    SDL_Rect ub;
    int w, h, x, y, nh;

    t->pipx.ar = ar;
    if (!t->pip_win || ar < 0.2)
        return;
    SDL_GetWindowSize(t->pip_win, &w, &h);
    SDL_GetWindowPosition(t->pip_win, &x, &y);
    nh = av_clip((int)(w / ar + 0.5), 100, 1200);
    if (FFABS(nh - h) <= 2)
        return;
    y += h - nh;
    if (SDL_GetDisplayUsableBounds(FFMAX(SDL_GetWindowDisplayIndex(t->pip_win), 0), &ub) == 0)
        y = av_clip(y, ub.y, FFMAX(ub.y + ub.h - nh, ub.y));
    SDL_SetWindowSize(t->pip_win, w, nh);
    SDL_SetWindowPosition(t->pip_win, x, y);
}

/* The bar of the PiP window (the renderer is the PiP window's: the caller has swapped it in) */
static void ui_pip_bar(Tab *t, int w, int h)
{
    VideoState *is = t->is;
    UiPipSt *p = &t->pipx;
    float al = t->pip_alpha;
    int a = (int)(255.0f * al), y, hot = 0, aa, done, tk;
    int ar = av_clip(cfg_bar_r + 60, 0, 255), ag = av_clip(cfg_bar_g + 60, 0, 255), ab = av_clip(cfg_bar_b + 60, 0, 255);
    SDL_Rect row;
    double frac = 0.0, pos, dur = 0.0, vfrac = 0.0;
    UiPipLay L;

    ui_pip_lay(w, h, &L);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    if (is && is->ic && is->ic->duration > 0) {
        dur = is->ic->duration / (double)AV_TIME_BASE;
        pos = get_master_clock(is);
        if (isnan(pos))
            pos = is->seek_pos / (double)AV_TIME_BASE;
        if (is->ic->start_time != AV_NOPTS_VALUE)
            pos -= is->ic->start_time / (double)AV_TIME_BASE;
        frac = av_clipd(pos / dur, 0.0, 1.0);
    }
    if (t->pip_seeking)
        frac = p->seek_f;                       /* the knob is where the mouse has taken it, not where the clock still is */
    if (is)
        vfrac = is->muted ? 0.0 : is->audio_volume / (double)SDL_MIX_MAXVOLUME;
    if (t->pip_in)
        hot = ui_pip_zone(w, h, t->pip_mx, t->pip_my);
    if (t->pip_seeking)
        hot = 5;
    if (p->vol)
        hot = 6;
    if (al > 0.01f) {
        row.x = 0;
        row.w = w;
        row.h = 1;
        for (y = 0; y < UI_PIP_BAR + 12; y++) {          /* a dark fade along the top, as the title bar has */
            aa = (int)((y < UI_PIP_BAR ? 150 : 150 * (UI_PIP_BAR + 12 - y) / 12) * al);
            row.y = y;
            SDL_SetRenderDrawColor(renderer, 0, 0, 0, aa);
            SDL_RenderFillRect(renderer, &row);
        }
        for (y = h - 44; y < h; y++) {                   /* and one along the foot, under the seek bar and the volume slider */
            aa = (int)(150 * (y - (h - 44)) / 44.0 * al);
            row.y = y;
            SDL_SetRenderDrawColor(renderer, 0, 0, 0, aa);
            SDL_RenderFillRect(renderer, &row);
        }
        if (hot >= 1 && hot <= 4) {
            int hx = hot == 1 ? 28 : hot == 2 ? 68 : hot == 3 ? w - 68 : w - 28;

            ui_fan(hx, 20, 14, 0, 6.28318531, 28, 255, 255, 255, (int)(40 * al));
        }
        if (is && is->paused) {                          /* play: a triangle */
            SDL_Vertex v[3];
            int k;

            v[0].position.x = 24.0f;  v[0].position.y = 12.5f;
            v[1].position.x = 24.0f;  v[1].position.y = 27.5f;
            v[2].position.x = 36.0f;  v[2].position.y = 20.0f;
            for (k = 0; k < 3; k++) {
                v[k].color.r = v[k].color.g = v[k].color.b = 245;
                v[k].color.a = (Uint8)(hot == 1 ? a : a * 0.85);
                v[k].tex_coord.x = v[k].tex_coord.y = 0;
            }
            SDL_RenderGeometry(renderer, NULL, v, 3, NULL, 0);
        } else {                                         /* pause: two bars */
            SDL_Rect b1 = { 23, 13, 4, 14 }, b2 = { 30, 13, 4, 14 };

            SDL_SetRenderDrawColor(renderer, 245, 245, 245, hot == 1 ? a : (int)(a * 0.85));
            SDL_RenderFillRect(renderer, &b1);
            SDL_RenderFillRect(renderer, &b2);
        }
        ui_spk_icon(68, 20, is ? is->muted : 0, hot == 2 ? a : (int)(a * 0.8));
        {                                                /* back to the tab: the window with an arrow out of it */
            double bx = w - 68, by = 20;

            SDL_SetRenderDrawColor(renderer, 245, 245, 245, hot == 3 ? a : (int)(a * 0.8));
            ui_tb_line(bx - 7, by - 5, bx + 7, by - 5, 1.5);
            ui_tb_line(bx - 7, by + 5, bx + 7, by + 5, 1.5);
            ui_tb_line(bx - 7, by - 5, bx - 7, by + 5, 1.5);
            ui_tb_line(bx + 7, by - 5, bx + 7, by + 5, 1.5);
            ui_tb_line(bx + 3, by + 2, bx - 3, by - 3, 1.5);
            ui_tb_line(bx - 3, by - 3, bx + 1, by - 3, 1.5);
            ui_tb_line(bx - 3, by - 3, bx - 3, by + 1, 1.5);
        }
        SDL_SetRenderDrawColor(renderer, 245, 245, 245, hot == 4 ? a : (int)(a * 0.8));
        ui_tb_line(w - 28 - 5, 20 - 5, w - 28 + 5, 20 + 5, 1.8);
        ui_tb_line(w - 28 - 5, 20 + 5, w - 28 + 5, 20 - 5, 1.8);

        tk = hot == 5 ? 6 : 4;                           /* the seek bar: at the foot, thicker and with a knob under the mouse */
        {
            SDL_Rect tr = { L.sx0, L.ty - tk / 2, L.sx1 - L.sx0, tk }, dn;

            done = (int)((L.sx1 - L.sx0) * frac);
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, (int)(75 * al));
            ui_pill(&tr);
            if (done > 0) {
                dn = tr;
                dn.w = FFMAX(done, tk);
                SDL_SetRenderDrawColor(renderer, ar, ag, ab, (int)(240 * al));
                ui_pill(&dn);
            }
            ui_fan(L.sx0 + done, L.ty, hot == 5 ? 7 : 5, 0, 6.28318531, 20, 245, 245, 245, a);
        }
        if (L.vw) {                                      /* the volume slider */
            SDL_Rect tr = { L.vx0, L.ty - 2, L.vw, 4 }, dn;
            int vd = (int)(L.vw * vfrac);

            tk = hot == 6 ? 6 : 4;
            tr.y = L.ty - tk / 2;
            tr.h = tk;
            ui_spk_icon(L.vx0 - 13, L.ty, is ? is->muted : 0, hot == 7 ? a : (int)(a * 0.8));
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, (int)(75 * al));
            ui_pill(&tr);
            if (vd > 0) {
                dn = tr;
                dn.w = FFMAX(vd, tk);
                SDL_SetRenderDrawColor(renderer, ar, ag, ab, (int)(240 * al));
                ui_pill(&dn);
            }
            ui_fan(L.vx0 + vd, L.ty, hot == 6 ? 7 : 5, 0, 6.28318531, 20, 245, 245, 245, a);
        }
        if (hot == 5 && dur > 0.0) {                     /* the exact time under the mouse, and the preview if the window is big enough for it */
            double f = t->pip_seeking ? p->seek_f : av_clipd((t->pip_mx - L.sx0) / (double)FFMAX(L.sx1 - L.sx0, 1), 0.0, 1.0);
            int sec = (int)(f * dur), cx = L.sx0 + (int)((L.sx1 - L.sx0) * f), tw = 0, th = 0, ty = L.ty - 28;
            char tt[32];
            SDL_Texture *tex = (w >= 380 && h >= 210) ? ui_pip_thumb(t, is, f, &tw, &th) : NULL;

            if (sec >= 3600)
                snprintf(tt, sizeof(tt), "%d:%02d:%02d", sec / 3600, sec / 60 % 60, sec % 60);
            else
                snprintf(tt, sizeof(tt), "%d:%02d", sec / 60, sec % 60);
            if (tex && tw > 0 && th > 0) {
                SDL_Rect r;

                r.w = av_clip(w / 3, 112, 200);
                r.h = FFMAX(r.w * th / tw, 1);
                r.x = av_clip(cx - r.w / 2, 8, FFMAX(w - r.w - 8, 8));
                r.y = ty - 16 - r.h;
                if (r.y >= UI_PIP_BAR) {
                    SDL_RenderCopy(renderer, tex, NULL, &r);
                    ui_thumb_frame(&r, 255);
                }
            }
            ui_pip_tip(t, cx, ty, tt, w);
        }
        if (hot == 6 && L.vw) {                          /* the volume while it is under the mouse */
            char tt[16];

            snprintf(tt, sizeof(tt), "%d%%", (int)(vfrac * 100.0 + 0.5));
            ui_pip_tip(t, L.vx0 + (int)(L.vw * vfrac), L.ty - 28, tt, w);
        }
    }
    {                                                    /* the progress line along the very foot: it is what shows while the bar is away */
        float inv = 1.0f - al;
        SDL_Rect tr = { 0, h - 2, w, 2 }, dr = { 0, h - 2, (int)(frac * w), 2 };

        SDL_SetRenderDrawColor(renderer, 0, 0, 0, (int)(90 * inv));
        SDL_RenderFillRect(renderer, &tr);
        SDL_SetRenderDrawColor(renderer, ar, ag, ab, (int)(230 * inv));
        SDL_RenderFillRect(renderer, &dr);
    }
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
}

/* Put the picture that was shown last into the PiP window of the tab t (and the bar). force = draw even if nothing changed. */
static void ui_pip_render(Tab *t, int force)
{
    VideoState *is = t->is;
    SDL_Renderer *save;
    Frame *vp = NULL;
    SDL_Rect rect;
    UiPipMusic mu;
    int64_t now = av_gettime_relative();
    int w, h, newf = 0, anim, music, moving = 0, q = -1, n = 0;
    double ar;
    float want;

    if (!t->pip_win || !t->pip_ren)
        return;
    music = ui_pip_music(t);
    t->pipx.music = music;
    ar = ui_pip_aspect(t);
    if (!t->pipx.rs && FFABS(ar - t->pipx.ar) > 0.01)
        ui_pip_fit(t, ar);
    want = (t->pip_in || t->pip_seeking || t->pipx.vol || t->pipx.pd || now < t->pip_bar_until) ? 1.0f : 0.0f;
    anim = FFABS(want - t->pip_alpha) > 0.01f;
    if (music) {
        ui_pip_qinfo(t, &q, &n);
        moving = ui_pip_row_step(t, q, n, now);
    } else if (is && is->video_st && is->pictq.rindex_shown) {
        vp = frame_queue_peek_last(&is->pictq);
        if (!vp || !vp->frame || vp->width <= 0 || vp->height <= 0)
            vp = NULL;
    }
    if (vp)
        newf = t->pip_is != (const void *)is || t->pip_vp != (const void *)vp || t->pip_pts != vp->pts || t->pip_serial != vp->serial;
    if (!newf && !force && !anim && !moving && now - t->pip_drawn < 500000)
        return;
    if (!force && !newf && now - t->pip_drawn < 15000)
        return;
    if (anim)
        t->pip_alpha += (want - t->pip_alpha) * 0.3f;
    if (FFABS(want - t->pip_alpha) <= 0.02f)
        t->pip_alpha = want;
    SDL_GetWindowSize(t->pip_win, &w, &h);
    if (music)
        ui_pip_music_gather(t, &mu, (int)floor(t->pipx.fpos + 0.5));    /* (before the swap: the cover cache makes textures with the main renderer) */
    save = ui_ren_swap(t->pip_ren);              /* upload_texture() and the shape helpers draw with "renderer": the PiP window's for now */
    if (newf) {
        upload_texture(&t->pip_tex, vp->frame);
        t->pip_is = is;
        t->pip_vp = vp;
        t->pip_pts = vp->pts;
        t->pip_serial = vp->serial;
    }
    SDL_SetRenderDrawColor(t->pip_ren, 0, 0, 0, 255);
    SDL_RenderClear(t->pip_ren);
    if (music) {
        ui_pip_music_draw(t, w, h, &mu, t->pipx.fpos, now);
    } else if (vp && t->pip_tex) {
        calculate_display_rect(&rect, 0, 0, w, h, vp->width, vp->height, vp->sar);
        set_sdl_yuv_conversion_mode(vp->frame);
        SDL_RenderCopyEx(t->pip_ren, t->pip_tex, NULL, &rect, 0, NULL, vp->frame->linesize[0] < 0 ? SDL_FLIP_VERTICAL : 0);
        set_sdl_yuv_conversion_mode(NULL);
    }
    ui_pip_bar(t, w, h);
    SDL_RenderPresent(t->pip_ren);
    ui_ren_swap(save);
    t->pip_drawn = now;
}

'''),
    ('reg', 'R5', r'''static void ui_pip_open(Tab *t)
{''', r'''static void ui_pip_toggle_tab(Tab *t)''', r'''static void ui_pip_open(Tab *t)
{
    VideoState *is = t->is;
    SDL_Rect ub;
    SDL_Window *win;
    SDL_Renderer *ren;
    double ar;
    int x = -1, y = -1, w = 400, h, lw = 0, k, n = 0;
    Uint32 fl = SDL_WINDOW_RESIZABLE | SDL_WINDOW_BORDERLESS | SDL_WINDOW_ALWAYS_ON_TOP | SDL_WINDOW_SKIP_TASKBAR;

    if (t->pip_win || !ui_pip_ok(t))
        return;
    for (k = 0; k < UI_TAB_MAX; k++)
        if (ui_tabs[k].used && ui_tabs[k].pip_win)
            n++;
    if (ui_pip_load(&x, &y, &lw))
        w = av_clip(lw, 240, 1000);
    else
        x = y = -1;
    ar = ui_pip_aspect(t);                      /* v95b: a video's own shape, 16:9 for music */
    h = av_clip((int)(w / ar + 0.5), 120, 900);
    if (x == -1 && cur_tab->window && SDL_GetDisplayUsableBounds(SDL_GetWindowDisplayIndex(cur_tab->window), &ub) == 0) {
        x = ub.x + ub.w - w - 24;               /* the bottom right corner, the first time */
        y = ub.y + ub.h - h - 24;
    }
    if (x == -1) {
        x = SDL_WINDOWPOS_UNDEFINED;
        y = SDL_WINDOWPOS_UNDEFINED;
    } else {
        x -= n * 32;                            /* a second PiP opens a little away from the first */
        y -= n * 32;
    }
    SDL_SetHint(SDL_HINT_WINDOW_NO_ACTIVATION_WHEN_SHOWN, "1");    /* the main window keeps the keyboard */
    win = SDL_CreateWindow("ffplay-custom - picture in picture", x, y, w, h, fl);
    SDL_SetHint(SDL_HINT_WINDOW_NO_ACTIVATION_WHEN_SHOWN, "0");
    if (!win)
        return;
    ren = SDL_CreateRenderer(win, -1, SDL_RENDERER_ACCELERATED);
    if (!ren)
        ren = SDL_CreateRenderer(win, -1, 0);
    if (!ren) {
        SDL_DestroyWindow(win);
        return;
    }
    SDL_SetWindowMinimumSize(win, 200, 112);
    t->pip_win = win;
    t->pip_ren = ren;
    t->pip_id = SDL_GetWindowID(win);
    t->pip_tex = NULL;
    t->pip_is = NULL;
    t->pip_vp = NULL;
    t->pip_in = 0;
    t->pip_seeking = 0;
    t->pip_auto = 0;
    t->pip_alpha = 1.0f;
    t->pip_bar_until = av_gettime_relative() + 2500000;
    memset(&t->pipx, 0, sizeof(t->pipx));       /* v95b */
    t->pipx.ar = ar;
    t->pipx.music = ui_pip_music(t);
    SDL_SetWindowHitTest(win, ui_pip_hit, t);
    if (t == cur_tab) {                         /* the main window has no picture to show: its tiles and the tiled view are put away */
        if (ui_tv_on(is))
            ui_tv_exit(is);
        ui_vflow_set(is, 0);
    }
    is->force_refresh = 1;
    ui_pip_render(t, 1);
}

'''),
    ('reg', 'R6', r'''static void ui_pip_seek_x(Tab *t, int x, int w)''', r'''static void ui_pip_tick(void)                   /* the shown tab''', r'''static void ui_pip_seek_x(Tab *t, int x, int w, int h, int final)
{
    VideoState *is = t->is;
    UiPipLay L;
    int64_t ts, now = av_gettime_relative();
    double f;

    if (!is || !is->ic || is->ic->duration <= 0)
        return;
    ui_pip_lay(w, h, &L);
    f = av_clipd((x - L.sx0) / (double)FFMAX(L.sx1 - L.sx0, 1), 0.0, 1.0);
    t->pipx.seek_f = f;
    if (!final && now - t->pipx.seek_t < 60000)
        return;                                 /* a drag asks for a seek every 60 ms at most */
    t->pipx.seek_t = now;
    ts = (int64_t)(f * is->ic->duration);
    if (is->ic->start_time != AV_NOPTS_VALUE)
        ts += is->ic->start_time;
    stream_seek(is, ts, 0, 0);
}

static void ui_pip_vol_x(Tab *t, int x, int w, int h)
{
    VideoState *is = t->is;
    UiPipLay L;
    double f;

    if (!is)
        return;
    ui_pip_lay(w, h, &L);
    f = av_clipd((x - L.vx0) / (double)FFMAX(L.vw, 1), 0.0, 1.0);
    is->audio_volume = av_clip((int)(f * SDL_MIX_MAXVOLUME / cfg_vol_step + 0.5) * cfg_vol_step, 0, SDL_MIX_MAXVOLUME);
    if (is->audio_volume > 0)
        is->muted = 0;
}

/* v95b: a corner is dragged: the window follows the mouse and keeps its shape (the way the miniplayer did) */
static void ui_pip_resize_to(Tab *t, int gx, int gy)
{
    UiPipSt *p = &t->pipx;
    double ar = p->ar > 0.2 ? p->ar : 16.0 / 9.0;
    int dx = gx - p->rgx, dy = gy - p->rgy, wx = p->rww, hy = p->rwh, x = p->rwx, y = p->rwy, w, h;
    SDL_Rect area;

    if (p->rs & UI_EDGE_R)
        wx += dx;
    if (p->rs & UI_EDGE_L)
        wx -= dx;
    if (p->rs & UI_EDGE_B)
        hy += dy;
    if (p->rs & UI_EDGE_T)
        hy -= dy;
    wx = FFMAX(wx, 240);
    hy = FFMAX(hy, 100);
    w = FFMAX(wx, (int)(hy * ar + 0.5));        /* a corner follows the bigger of the two */
    if (SDL_GetDisplayUsableBounds(FFMAX(SDL_GetWindowDisplayIndex(t->pip_win), 0), &area) != 0) {
        area.w = 3840;
        area.h = 2160;
    }
    w = av_clip(w, 240, FFMAX(area.w, 240));
    h = (int)(w / ar + 0.5);
    if (h > area.h) {
        h = area.h;
        w = (int)(h * ar + 0.5);
    }
    if (p->rs & UI_EDGE_L)
        x = p->rwx + p->rww - w;                /* the side that is not dragged stays where it was */
    if (p->rs & UI_EDGE_T)
        y = p->rwy + p->rwh - h;
    SDL_SetWindowPosition(t->pip_win, x, y);
    SDL_SetWindowSize(t->pip_win, w, h);
}

/* v95b: play the item j of the queue of the tab t (a tap on a tile). The shown tab ends its item and the main loop takes the one
   asked for; a tab in the background is told its item is over, and its own loop does the same. */
static void ui_pip_play_item(Tab *t, int j)
{
    Tab *keep = cur_tab;
    VideoState *is = t->is;

    if (!is)
        return;
    cur_tab = t;
    q_forced = j;
    ui_user_skip = 1;
    cur_tab = keep;
    if (t == cur_tab)
        ui_end_current(is);
    else
        is->ui_finished = 1;
}

static int ui_pip_tile_at(Tab *t, int x, int y)  /* the item whose tile is under (x, y), the top one first (-1 = none) */
{
    int k;

    for (k = t->pipx.nh - 1; k >= 0; k--) {
        const SDL_Rect *r = &t->pipx.hr[k];

        if (x >= r->x && x < r->x + r->w && y >= r->y && y < r->y + r->h)
            return t->pipx.hi[k];
    }
    return -1;
}

static void ui_pip_press_begin(Tab *t, int x, int y)    /* a press on the picture of a music window */
{
    UiPipSt *p = &t->pipx;

    p->pd = 1;
    p->pdmoved = 0;
    p->pdmode = 0;
    p->ptile = ui_pip_tile_at(t, x, y);
    SDL_GetGlobalMouseState(&p->pgx, &p->pgy);
    SDL_GetWindowPosition(t->pip_win, &p->pwx, &p->pwy);
    p->pf0 = p->fpos;
    SDL_CaptureMouse(SDL_TRUE);
}

static void ui_pip_press_move(Tab *t, int gx, int gy)
{
    UiPipSt *p = &t->pipx;
    int dx = gx - p->pgx, dy = gy - p->pgy, q, n;
    int64_t now = av_gettime_relative();

    if (!p->pdmoved && FFABS(dx) + FFABS(dy) > 6) {
        p->pdmoved = 1;
        if (p->ptile >= 0 && FFABS(dx) >= FFABS(dy)) {  /* a sideways drag that began on a tile scrolls the row */
            p->pdmode = 1;
            p->fdrag = 1;
            p->ffree_on = 1;
            p->ffree = p->fpos;
        } else {                                        /* any other drag moves the window */
            p->pdmode = 2;
        }
    }
    if (!p->pdmoved)
        return;
    if (p->pdmode == 1) {
        ui_pip_qinfo(t, &q, &n);
        p->ffree = av_clipd(p->pf0 - dx / FFMAX(p->spc, 20.0), 0.0, FFMAX(n - 1, 0));
        p->ffree_t = now;
        p->ftouch = now;
    } else {
        SDL_SetWindowPosition(t->pip_win, p->pwx + dx, p->pwy + dy);
    }
}

static void ui_pip_press_end(Tab *t)
{
    UiPipSt *p = &t->pipx;
    int64_t now = av_gettime_relative();
    int q, n;

    p->pd = 0;
    SDL_CaptureMouse(SDL_FALSE);
    if (!p->pdmoved) {                          /* a tap: the tile that plays pauses or plays on, another one starts */
        ui_pip_qinfo(t, &q, &n);
        p->ftouch = now;
        if (p->ptile >= 0 && p->ptile == q && t->is)
            toggle_pause(t->is);
        else if (p->ptile >= 0)
            ui_pip_play_item(t, p->ptile);
    } else if (p->pdmode == 1) {
        p->fdrag = 0;
        p->ffree_t = now;                       /* it settles on the nearest item */
        p->ftouch = now;
    } else {
        ui_pip_pos_save(t);
    }
}

/* Events of the PiP windows. Returns 1 if the event belonged to one (the loops of the main window then leave it alone). */
static int ui_pip_event(SDL_Event *ev)
{
    Uint32 id = 0;
    Tab *t;
    VideoState *is;
    UiPipSt *p;
    int w, h, hot, edges;
    int64_t now;

    switch (ev->type) {
    case SDL_WINDOWEVENT:      id = ev->window.windowID; break;
    case SDL_KEYDOWN:
    case SDL_KEYUP:            id = ev->key.windowID; break;
    case SDL_TEXTINPUT:        id = ev->text.windowID; break;
    case SDL_MOUSEMOTION:      id = ev->motion.windowID; break;
    case SDL_MOUSEBUTTONDOWN:
    case SDL_MOUSEBUTTONUP:    id = ev->button.windowID; break;
    case SDL_MOUSEWHEEL:       id = ev->wheel.windowID; break;
    case SDL_DROPFILE:
    case SDL_DROPTEXT:
    case SDL_DROPBEGIN:
    case SDL_DROPCOMPLETE:     id = ev->drop.windowID; break;
    default:
        return 0;
    }
    t = id ? ui_pip_of(id) : NULL;
    if (!t)
        return 0;
    if (ev->type == SDL_DROPFILE || ev->type == SDL_DROPTEXT)
        SDL_free(ev->drop.file);                /* nothing is dropped on a PiP */
    is = t->is;
    p = &t->pipx;
    now = av_gettime_relative();
    SDL_GetWindowSize(t->pip_win, &w, &h);
    if (ev->type == SDL_MOUSEMOTION || ev->type == SDL_MOUSEBUTTONDOWN || ev->type == SDL_MOUSEWHEEL) {
        if (cursor_hidden) {                    /* v95b: the cursor is hidden by the main window's timer: any move in a PiP brings it back */
            SDL_ShowCursor(1);
            cursor_hidden = 0;
        }
        cursor_last_shown = now;
    }
    switch (ev->type) {
    case SDL_WINDOWEVENT:
        if (ev->window.event == SDL_WINDOWEVENT_CLOSE) {
            ui_pip_return(t);                   /* closed by the window manager: back to the tab */
            return 1;
        } else if (ev->window.event == SDL_WINDOWEVENT_ENTER) {
            t->pip_in = 1;
        } else if (ev->window.event == SDL_WINDOWEVENT_LEAVE) {
            t->pip_in = 0;                      /* (a drag goes on outside the window: the mouse is captured) */
            if (!p->rs)
                ui_set_cursor(0);
        }
        break;
    case SDL_MOUSEMOTION: {
        int gx, gy;

        t->pip_in = 1;
        t->pip_mx = ev->motion.x;
        t->pip_my = ev->motion.y;
        t->pip_bar_until = now + 2500000;
        SDL_GetGlobalMouseState(&gx, &gy);
        if (p->rs)
            ui_pip_resize_to(t, gx, gy);
        else if (t->pip_seeking)
            ui_pip_seek_x(t, ev->motion.x, w, h, 0);
        else if (p->vol)
            ui_pip_vol_x(t, ev->motion.x, w, h);
        else if (p->pd)
            ui_pip_press_move(t, gx, gy);
        else
            ui_set_cursor(ui_pip_corner(w, h, ev->motion.x, ev->motion.y));     /* the diagonal arrows over a corner */
        break;
    }
    case SDL_MOUSEBUTTONUP:
        if (ev->button.button != SDL_BUTTON_LEFT)
            break;
        if (p->rs) {
            p->rs = 0;
            SDL_CaptureMouse(SDL_FALSE);
            ui_pip_pos_save(t);
        }
        if (t->pip_seeking) {
            ui_pip_seek_x(t, ev->button.x, w, h, 1);
            t->pip_seeking = 0;
            SDL_CaptureMouse(SDL_FALSE);
        }
        if (p->vol) {
            p->vol = 0;
            SDL_CaptureMouse(SDL_FALSE);
        }
        if (p->pd)
            ui_pip_press_end(t);
        break;
    case SDL_MOUSEBUTTONDOWN:
        if (ev->button.button == SDL_BUTTON_RIGHT && ev->button.y < UI_PIP_BAR) {
            ui_wm_menu_win(t->pip_win);         /* right click on the header: the window manager's menu */
            return 1;
        }
        if (ev->button.button != SDL_BUTTON_LEFT)
            break;
        edges = ui_pip_corner(w, h, ev->button.x, ev->button.y);
        if (edges) {                            /* v95b: a corner: the window is resized by hand, keeping its shape */
            SDL_GetGlobalMouseState(&p->rgx, &p->rgy);
            SDL_GetWindowPosition(t->pip_win, &p->rwx, &p->rwy);
            SDL_GetWindowSize(t->pip_win, &p->rww, &p->rwh);
            p->rs = edges;
            SDL_CaptureMouse(SDL_TRUE);
            break;
        }
        hot = ui_pip_zone(w, h, ev->button.x, ev->button.y);
        if (hot >= 1 && hot <= 4 && t->pip_alpha < 0.3f)
            hot = 0;                            /* the bar is not there: this click is the picture's */
        t->pip_bar_until = now + 2500000;
        if ((hot == 1) && is) {
            toggle_pause(is);
        } else if ((hot == 2 || hot == 7) && is) {
            toggle_mute(is);
        } else if (hot == 3) {
            ui_pip_return(t);
            return 1;
        } else if (hot == 4) {
            ui_pip_end_tab(t);
            return 1;
        } else if (hot == 5) {
            t->pip_seeking = 1;
            SDL_CaptureMouse(SDL_TRUE);
            ui_pip_seek_x(t, ev->button.x, w, h, 0);
        } else if (hot == 6) {
            p->vol = 1;
            SDL_CaptureMouse(SDL_TRUE);
            ui_pip_vol_x(t, ev->button.x, w, h);
        } else if (p->music) {
            ui_pip_press_begin(t, ev->button.x, ev->button.y);
        }
        break;
    case SDL_MOUSEWHEEL: {
        double ax = ev->wheel.x, ay = ev->wheel.y, amount;
        int z = ui_pip_zone(w, h, t->pip_mx, t->pip_my), q, n;

#if SDL_VERSION_ATLEAST(2, 0, 18)
        ax = ev->wheel.preciseX;
        ay = ev->wheel.preciseY;
#endif
        if (ev->wheel.direction == SDL_MOUSEWHEEL_FLIPPED) {
            ax = -ax;
            ay = -ay;
        }
        t->pip_bar_until = now + 2500000;
        if (p->music && (z == 0 || z == 3 || z == 4 || z == 1 || z == 2)) {     /* music: the tiles scroll freely (either way) and settle on an item */
            ui_pip_qinfo(t, &q, &n);
            amount = FFABS(ax) > FFABS(ay) ? ax : -ay;
            if (n > 1) {
                if (!p->ffree_on) {
                    p->ffree = p->fpos;
                    p->ffree_on = 1;
                }
                p->ffree = av_clipd(p->ffree + amount, 0.0, n - 1);
                p->ffree_t = now;
                p->ftgt = av_clip((int)floor(p->ffree + 0.5), 0, n - 1);
                p->ftouch = now;
            }
        } else if (is && ay != 0.0) {           /* a video: the wheel is the volume */
            int steps = FFMAX((int)floor(FFABS(ay) + 0.5), 1), k;

            for (k = 0; k < steps; k++)
                update_volume(is, ay > 0.0 ? 1 : -1, SDL_VOLUME_STEP);
        }
        break;
    }
    case SDL_KEYDOWN:
        switch (ev->key.keysym.sym) {
        case SDLK_SPACE:
        case SDLK_k:
            if (is)
                toggle_pause(is);
            break;
        case SDLK_m:
            if (is)
                toggle_mute(is);
            break;
        case SDLK_UP:
            if (is)
                update_volume(is, 1, SDL_VOLUME_STEP);
            break;
        case SDLK_DOWN:
            if (is)
                update_volume(is, -1, SDL_VOLUME_STEP);
            break;
        case SDLK_ESCAPE:
        case SDLK_RETURN:
        case SDLK_f:
            ui_pip_return(t);
            return 1;
        default:
            break;
        }
        t->pip_bar_until = now + 2500000;
        break;
    default:
        break;
    }
    if (t->pip_win)
        ui_pip_render(t, 1);
    return 1;
}

'''),

    # ---- merged in from the other v95b script: what it did not have ----
    ('rep', 'Tab: the queue view of a tab', r'''    UiPipSt pipx;                       /* v95b: the rest of the PiP window's state */
} Tab;''', r'''    UiPipSt pipx;                       /* v95b: the rest of the PiP window's state */
    int sv_vflow;                       /* v95b: the queue view of this tab as it was when the tab was left (a song's tab has it on, and a video that follows songs in the same tab keeps it) */
    double sv_vflow_p;
    int sv_sf_mode;
} Tab;'''),
    ('rep', 'prototypes: tab switch and previews', r'''static int  ui_pip_hover_any(void);             /* v95b */
''', r'''static int  ui_pip_hover_any(void);             /* v95b */
static int ui_pip_thbusy = 0;           /* v95b: 1 while the seek bar of a PiP window is hovered: the seek previews belong to its stream, the shown tab does not take them back */
static int ui_pt_reset = 0;             /* v95b: counts tab switches: the pause tick forgets what it saw of the tab before */
static void ui_tab_view_reset(void);
'''),
    ('rep', 'ui_pip_reset: the queue view', r'''    memset(&t->pipx, 0, sizeof(t->pipx));       /* v95b: (the pointers in it belong to the tab it was copied from) */''',
     r'''    memset(&t->pipx, 0, sizeof(t->pipx));       /* v95b: (the pointers in it belong to the tab it was copied from) */
    t->sv_vflow = 0;
    t->sv_vflow_p = 0.0;
    t->sv_sf_mode = 0;'''),
    ('rep', 'previews: the shown tab waits while a PiP uses them', r'''    if (is->ui_thumb_id > 0 && is->ui_thumb_id != ui_th.id)    /* v95b: the previews that are loaded belong to another tab's stream: this one gets its own again */
        is->ui_thumb_id = 0;''', r'''    if (is->ui_thumb_id > 0 && is->ui_thumb_id != ui_th.id && !ui_pip_thbusy)    /* v95b: the previews that are loaded belong to another tab's stream: this one gets its own again (not while a PiP's seek bar is hovered) */
        is->ui_thumb_id = 0;'''),
    ('rep', 'ui_pip_free_window: previews', r'''static void ui_pip_free_window(Tab *t)          /* only the window, the renderer and the textures go */
{''', r'''static void ui_pip_free_window(Tab *t)          /* only the window, the renderer and the textures go */
{
    ui_pip_thbusy = 0;'''),
    ('rep', 'PiP mouse: previews of its own stream', r'''        else
            ui_set_cursor(ui_pip_corner(w, h, ev->motion.x, ev->motion.y));     /* the diagonal arrows over a corner */
        break;''', r'''        else
            ui_set_cursor(ui_pip_corner(w, h, ev->motion.x, ev->motion.y));     /* the diagonal arrows over a corner */
        ui_pip_thbusy = t->pip_seeking || (t->pip_alpha > 0.3f && ui_pip_zone(w, h, ev->motion.x, ev->motion.y) == 5);
        if (ui_pip_thbusy && is && !p->music && is->ui_thumb_id >= 0 && is->ui_thumb_id != ui_th.id) {
            is->ui_thumb_id = 0;                /* v95b: a tab in the background has no previews: they are made for this stream now */
            ui_th_tick(is);
        }
        break;'''),
    ('rep', 'PiP mouse leaves: previews', r'''            t->pip_in = 0;                      /* (a drag goes on outside the window: the mouse is captured) */''',
     r'''            t->pip_in = 0;                      /* (a drag goes on outside the window: the mouse is captured) */
            ui_pip_thbusy = 0;'''),
    ('rep', 'PiP keys: left and right', r'''        case SDLK_ESCAPE:
        case SDLK_RETURN:
        case SDLK_f:
            ui_pip_return(t);
            return 1;''', r'''        case SDLK_LEFT:
        case SDLK_RIGHT: {                      /* v95b: a video seeks 10 s, a song goes to the one before or after */
            int dir = ev->key.keysym.sym == SDLK_RIGHT ? 1 : -1, qq = -1, nn = 0;

            if (p->music) {
                ui_pip_qinfo(t, &qq, &nn);
                if (nn > 0 && qq + dir >= 0 && qq + dir < nn)
                    ui_pip_play_item(t, qq + dir);
            } else if (is && is->ic) {
                double cp = get_master_clock(is);

                if (isnan(cp))
                    cp = is->seek_pos / (double)AV_TIME_BASE;
                stream_seek(is, (int64_t)((cp + dir * 10.0) * AV_TIME_BASE), (int64_t)(dir * 10.0 * AV_TIME_BASE), 0);
            }
            break;
        }
        case SDLK_ESCAPE:
        case SDLK_RETURN:
        case SDLK_f:
            ui_pip_return(t);
            return 1;'''),
    ('rep', 'no knobs: seek bar', r'''            ui_fan(L.sx0 + done, L.ty, hot == 5 ? 7 : 5, 0, 6.28318531, 20, 245, 245, 245, a);
''', r''''''),
    ('rep', 'no knobs: volume slider', r'''            ui_fan(L.vx0 + vd, L.ty, hot == 6 ? 7 : 5, 0, 6.28318531, 20, 245, 245, 245, a);
''', r''''''),
    ('rep', 'no knobs: comments', r'''        tk = hot == 5 ? 6 : 4;                           /* the seek bar: at the foot, thicker and with a knob under the mouse */''',
     r'''        tk = hot == 5 ? 6 : 4;                           /* the seek bar: at the foot; no knob, the bar thickens under the mouse */'''),
    ('rep', 'no knobs: the seek drag', r'''        frac = p->seek_f;                       /* the knob is where the mouse has taken it, not where the clock still is */''',
     r'''        frac = p->seek_f;                       /* the bar is filled to where the mouse has taken it, not to where the clock still is */'''),
    ('rep', 'tab leave: the queue view stays with the tab', r'''    ui_ctx_open = 0;
    ui_q_drag = -1;
    ui_xf_abort();
    if (ui_tab_close_slot == (int)(cur_tab - ui_tabs)) {''', r'''    ui_ctx_open = 0;
    ui_q_drag = -1;
    ui_xf_abort();
    if (ui_tv_on(is))
        ui_tv_exit(is);
    cur_tab->sv_vflow = ui_vflow;               /* v95b: kept with the tab: a song's tab has its queue view on all the time, and a video that follows songs in the same tab keeps it */
    cur_tab->sv_vflow_p = ui_vflow_p;
    cur_tab->sv_sf_mode = ui_sf_mode;
    ui_pt_reset++;
    ui_tab_view_reset();                        /* ... and nothing of it goes on to the next tab */
    if (ui_tab_close_slot == (int)(cur_tab - ui_tabs)) {'''),
    ('rep', 'tab apply: this tab\'s own queue view comes back', r'''    ui_tab_view_reset();                        /* v95b */
''', r'''    ui_tab_view_reset();                        /* v95b */
    ui_vflow = cur_tab->sv_vflow;               /* v95b: this tab's own queue view (the reset above is for what it had not got) */
    ui_vflow_p = cur_tab->sv_vflow_p;
    ui_vflow_ep = ui_vflow_p * ui_vflow_p * (3.0 - 2.0 * ui_vflow_p);
    ui_sf_mode = cur_tab->sv_sf_mode;
    ui_pt_reset++;
'''),
    ('rep', 'pause tick: another tab is shown', r'''    static int seen = 0;
    static int64_t unpaused_at = 0;
    int vid = is->video_st && !(is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC);
    int64_t now = av_gettime_relative();
''', r'''    static int seen = 0, last_reset = 0;
    static int64_t unpaused_at = 0;
    int vid = is->video_st && !(is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC);
    int64_t now = av_gettime_relative();

    if (last_reset != ui_pt_reset) {            /* v95b: another tab is shown: what was seen of the tab before is not this one's */
        last_reset = ui_pt_reset;
        seen = 0;
        unpaused_at = 0;
    }
'''),
    ('rep', 'one declaration of ui_wm_menu_win is enough', r'''static void ui_tab_close(int pos);
static void ui_home_go(VideoState *is);
static void ui_wm_menu_win(SDL_Window *win);
''', r'''static void ui_tab_close(int pos);
static void ui_home_go(VideoState *is);
'''),
]


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/build/ffmpeg-6.1.1/fftools/ffplay.c")
    src = open(path, encoding="utf-8").read()
    n_ok = 0
    failed = 0
    if "v95b: the queue view of this tab as it was when the tab was left" in src:      # the last edit is in: the whole script was run before
        for e in EDITS:
            print("already there  %s" % e[1])
        print("v95b: 0 edits applied to %s" % path)
        return
    for e in EDITS:
        if e[0] == 'rep':
            _, name, old, new = e
            c = src.count(old)
            if c != 1:
                print("FAILED  %s: found %d times (need 1)" % (name, c))
                failed += 1
                continue
            src = src.replace(old, new)
        else:
            _, name, start, end, new = e
            c1, c2 = src.count(start), src.count(end)
            if c1 != 1 or c2 != 1:
                print("FAILED  %s: start found %d times, end %d times (need 1 each)" % (name, c1, c2))
                failed += 1
                continue
            i, j = src.index(start), src.index(end)
            if j <= i:
                print("FAILED  %s: end is before start" % name)
                failed += 1
                continue
            src = src[:i] + new + src[j:]
        n_ok += 1
        print("ok  %s" % e[1])
    if failed:
        sys.exit("v95b: %d edit(s) FAILED, nothing was written" % failed)
    open(path, "w", encoding="utf-8").write(src)
    print("v95b: %d edits applied to %s" % (n_ok, path))

main()
