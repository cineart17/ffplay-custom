#!/usr/bin/env python3
# v103g: colour-only themes, a scrolling Backdrops row, four new backdrops. Run in ~/build/ffmpeg-6.1.1
import sys

P = 'fftools/ffplay.c'
src = open(P, encoding='utf-8').read()
done = skip = fail = 0

def edit(name, old, new):
    global src, done, skip, fail
    if (new and new in src) or (not new and old not in src):
        skip += 1
        print('skip   ', name)
    elif src.count(old) == 1:
        src = src.replace(old, new)
        done += 1
        print('ok     ', name)
    else:
        fail += 1
        print('FAILED ', name)

edit('drop old declarations',
r'''static int ui_aurora_backdrop(VideoState *is) av_unused;
static int ui_bubble_backdrop(VideoState *is);
''',
r'''/* backdrops */
''')

edit('drop the aurora note',
r'''/* ----- the aurora: the backdrop for audio without cover art -----
   The same soft mesh as the cover art backdrop, but its colors are made up as it goes, from your bar color:
   slow curtains of light drift across it and shift in hue. The loudness of the last second or so is kept in
   a row of values, one per column, and it travels across the window, so the music seems to ripple through. */
''',
r'''/* ----- colour helpers for the backdrops ----- */
''')

edit('drop aurora and bubbles',
r'''/* Draw the aurora behind an audio-only stream. Returns 1 if it was drawn. */
static int ui_aurora_backdrop(VideoState *is)
{
    static float hist[UI_BD_W];                 /* the loudness of the last moments, one value per column */
    static int64_t hist_at = 0;
    static float lvl = 0.0f;
    static int idx[(UI_BD_W - 1) * (UI_BD_H - 1) * 6];
    static int idx_ready = 0;
    SDL_Vertex v[UI_BD_H * UI_BD_W];
    double t = av_gettime_relative() / 1000000.0, h0, s0, v0, u, w, band, curtain, vw, val, dx, dy;
    int64_t now = av_gettime_relative();
    int i, j, k = 0, W = is->width, H = is->height;

    if (!is->audio_st || ui_has_cover(is) || W <= 0 || H <= 0)
        return 0;
    if (!idx_ready) {
        for (j = 0; j < UI_BD_H - 1; j++)
            for (i = 0; i < UI_BD_W - 1; i++) {
                int a = j * UI_BD_W + i;

                idx[k++] = a;
                idx[k++] = a + 1;
                idx[k++] = a + UI_BD_W;
                idx[k++] = a + 1;
                idx[k++] = a + UI_BD_W + 1;
                idx[k++] = a + UI_BD_W;
            }
        idx_ready = 1;
    }
    lvl += ((is->paused ? 0.0f : av_clipf(is->level * 4.0f, 0.0f, 1.0f)) - lvl) * 0.2f;
    if (now - hist_at > 60000 || now < hist_at) {       /* the ripple moves one column to the left */
        memmove(hist, hist + 1, sizeof(float) * (UI_BD_W - 1));
        hist[UI_BD_W - 1] = lvl;
        hist_at = now;
    }
    ui_rgb2hsv(cfg_bar_r, cfg_bar_g, cfg_bar_b, &h0, &s0, &v0);
    s0 = FFMAX(s0, 0.55);

    for (j = 0; j < UI_BD_H; j++) {
        for (i = 0; i < UI_BD_W; i++) {
            SDL_Vertex *p = &v[j * UI_BD_W + i];

            u = i / (double)(UI_BD_W - 1);
            w = j / (double)(UI_BD_H - 1);
            band = 0.5 + 0.5 * sin(i * 0.55 + t * 0.30 + 1.4 * sin(j * 0.6 + t * 0.20));
            curtain = pow(band, 2.2);                           /* the bright curtains */
            vw = 0.2 + 0.8 * pow(1.0 - w, 0.8);                 /* they hang from the top */
            val = 0.08 + 0.50 * curtain * vw + 0.50 * hist[i] * (0.4 + 0.6 * vw);
            val *= 0.75 + 0.50 * lvl;
            dx = u - 0.5;
            dy = w - 0.5;
            val *= 1.0 - 0.8 * (dx * dx + dy * dy);             /* darker toward the corners */
            ui_hsv2rgb(h0 + 0.06 * sin(t * 0.21 + i * 0.5 + j * 0.8) + 0.10 * curtain,
                       av_clipd(s0 * (1.05 - 0.30 * curtain), 0.0, 1.0), av_clipd(val, 0.0, 0.9), &p->color);
            p->position.x = (float)(((u - 0.5) * 1.12 + 0.5 + 0.02 * sin(t * 0.25 + j * 0.9 + i * 0.4)) * W);
            p->position.y = (float)(((w - 0.5) * 1.12 + 0.5 + 0.03 * cos(t * 0.22 + i * 0.6 + j * 0.5)) * H);
            p->tex_coord.x = 0;
            p->tex_coord.y = 0;
        }
    }
    SDL_RenderGeometry(renderer, NULL, v, UI_BD_H * UI_BD_W, idx, (UI_BD_W - 1) * (UI_BD_H - 1) * 6);
    return 1;
}

/* ----- the bubble party: the backdrop for audio without cover art -----
   Soft glowing bubbles in your bar color float up the window. The loudness of the music makes them rise faster and
   glow bigger; a sudden loud hit (a beat) makes them all pop out for a moment. */
static int ui_bubble_backdrop(VideoState *is)
{
    enum { NB = 26, NSEG = 20 };
    static SDL_Vertex v[NB * (NSEG + 1)];
    static int idx[NB * NSEG * 3];
    static int idx_ready = 0;
    static double drift = 0.0, last_t = 0.0;
    static float lvl = 0.0f, slow = 0.0f, pulse = 0.0f;
    double t = av_gettime_relative() / 1000000.0, dt, h0, s0, v0;
    int W = is->width, H = is->height, i, k, j;
    double m;
    SDL_Color c;
    SDL_Rect bg;

    if (!is->audio_st || ui_has_cover(is) || W <= 0 || H <= 0)
        return 0;
    if (!idx_ready) {
        for (i = 0, k = 0; i < NB; i++)
            for (j = 0; j < NSEG; j++) {
                idx[k++] = i * (NSEG + 1);
                idx[k++] = i * (NSEG + 1) + 1 + j;
                idx[k++] = i * (NSEG + 1) + 1 + (j + 1) % NSEG;
            }
        idx_ready = 1;
    }
    dt = last_t > 0.0 ? av_clipd(t - last_t, 0.0, 0.1) : 0.0;
    last_t = t;
    if (is->paused)
        dt = 0.0;
    lvl += ((is->paused ? 0.0f : av_clipf(is->level * 4.0f, 0.0f, 1.0f)) - lvl) * 0.2f;
    slow += (lvl - slow) * 0.04f;
    pulse = FFMAX(0.0f, pulse - (float)dt * 2.2f);
    if (lvl - slow > 0.10f && pulse < 0.4f)
        pulse = 1.0f;                                   /* a sudden loud hit: the bubbles pop out */
    drift += dt * (0.04 + 0.20 * lvl);

    ui_rgb2hsv(cfg_bar_r, cfg_bar_g, cfg_bar_b, &h0, &s0, &v0);
    s0 = av_clipd(FFMAX(s0, 0.55), 0.0, 1.0);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_hsv2rgb(h0, s0 * 0.8, 0.05 + 0.08 * lvl + 0.10 * pulse, &c);
    SDL_SetRenderDrawColor(renderer, c.r, c.g, c.b, 255);
    bg.x = 0;
    bg.y = 0;
    bg.w = W;
    bg.h = H;
    SDL_RenderFillRect(renderer, &bg);

    m = FFMIN(W, H);
    for (i = 0; i < NB; i++) {
        double r1 = fmod(i * 0.61803398875, 1.0);
        double r2 = fmod(i * 0.38196601125 + 0.17, 1.0);
        double r3 = fmod(i * 0.7548776662, 1.0);
        double life = fmod(drift * (0.6 + 0.8 * r1) + r2, 1.0);
        double x = W * (0.05 + 0.90 * r3 + 0.04 * sin(t * (0.5 + r1) + i * 1.7));
        double y = H * (1.1 - 1.2 * life);
        double rad = m * (0.05 + 0.09 * r2) * (0.8 + 0.5 * lvl + 0.6 * pulse);
        double alpha = av_clipd(sin(3.14159265 * life) * (0.35 + 0.45 * lvl + 0.30 * pulse), 0.0, 0.85);
        SDL_Vertex *p = &v[i * (NSEG + 1)];

        ui_hsv2rgb(h0 + 0.14 * sin(i * 0.9) + 0.06 * r1 + 0.03 * sin(t * 0.2), s0, 0.95, &c);
        p->position.x = (float)x;
        p->position.y = (float)y;
        p->color = c;
        p->color.a = (Uint8)(alpha * 255);              /* strong in the middle... */
        p->tex_coord.x = 0;
        p->tex_coord.y = 0;
        for (j = 0; j < NSEG; j++) {
            double a = j * 2.0 * 3.14159265 / NSEG;

            p = &v[i * (NSEG + 1) + 1 + j];
            p->position.x = (float)(x + rad * cos(a));
            p->position.y = (float)(y + rad * sin(a));
            p->color = c;
            p->color.a = 0;                             /* ...and gone at the edge: a soft glow */
            p->tex_coord.x = 0;
            p->tex_coord.y = 0;
        }
    }
    SDL_RenderGeometry(renderer, NULL, v, NB * (NSEG + 1), idx, NB * NSEG * 3);
    return 1;
}

''',
r'''''')

edit('drop the video backdrop',
r'''/* ----- v103e: the video backdrop -----
   Plays ~/.config/ffplay-custom/backdrop.mp4 in a loop behind the music and idle screens. The file is made
   small and blurred beforehand, so here it only has to be decoded and copied: one frame when one is due. */
static int ui_vbd_draw(int W, int H, int still)
{
    static AVFormatContext *fmt;
    static AVCodecContext *dec;
    static AVPacket *pkt;
    static AVFrame *frame;
    static SDL_Texture *tex;
    static int stream = -1, tried = 0, have = 0;
    static double step, due;
    double now = av_gettime_relative() / 1000000.0;
    SDL_Rect src, full = { 0, 0, W, H };
    int got = 0, i, ret;

    if (!tried) {                                   /* open the file once */
        const char *home = getenv("HOME");
        const AVCodec *codec = NULL;
        char path[1024];

        tried = 1;
        snprintf(path, sizeof(path), "%s/.config/ffplay-custom/backdrop.mp4", home ? home : ".");
        if (avformat_open_input(&fmt, path, NULL, NULL) < 0 || avformat_find_stream_info(fmt, NULL) < 0)
            return 0;
        stream = av_find_best_stream(fmt, AVMEDIA_TYPE_VIDEO, -1, -1, &codec, 0);
        if (stream < 0 || !codec)
            return 0;
        dec = avcodec_alloc_context3(codec);
        if (!dec || avcodec_parameters_to_context(dec, fmt->streams[stream]->codecpar) < 0 ||
            avcodec_open2(dec, codec, NULL) < 0 || dec->pix_fmt != AV_PIX_FMT_YUV420P)
            return 0;
        step = av_q2d(fmt->streams[stream]->avg_frame_rate);
        step = step > 1.0 ? 1.0 / step : 0.04;      /* seconds per frame */
        pkt = av_packet_alloc();
        frame = av_frame_alloc();
        tex = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_IYUV, SDL_TEXTUREACCESS_STREAMING, dec->width, dec->height);
        have = pkt && frame && tex;
    }
    if (!have || W <= 0 || H <= 0)
        return 0;

    if (due == 0.0 || now - due > 0.5)              /* first frame, or back after a while: don't rush to catch up */
        due = now;
    if (now >= due && (!still || due == now)) {
        for (i = 0; i < 200 && !got; i++) {         /* read until one frame comes out */
            ret = avcodec_receive_frame(dec, frame);
            if (ret >= 0) {
                got = 1;
            } else if (ret == AVERROR_EOF) {        /* the end: start again */
                av_seek_frame(fmt, stream, 0, AVSEEK_FLAG_BACKWARD);
                avcodec_flush_buffers(dec);
            } else if (av_read_frame(fmt, pkt) < 0) {
                avcodec_send_packet(dec, NULL);     /* no more packets: get the last frames out */
            } else {
                if (pkt->stream_index == stream)
                    avcodec_send_packet(dec, pkt);
                av_packet_unref(pkt);
            }
        }
        if (got) {
            SDL_UpdateYUVTexture(tex, NULL, frame->data[0], frame->linesize[0],
                                 frame->data[1], frame->linesize[1], frame->data[2], frame->linesize[2]);
            av_frame_unref(frame);
            due += step;
        }
    }

    /* fill the window and crop what sticks out, so the picture is never stretched */
    src.w = dec->width;
    src.h = dec->height;
    if ((int64_t)dec->width * H > (int64_t)dec->height * W)
        src.w = (int)((int64_t)dec->height * W / H);
    else
        src.h = (int)((int64_t)dec->width * H / W);
    src.x = (dec->width - src.w) / 2;
    src.y = (dec->height - src.h) / 2;
    SDL_RenderCopy(renderer, tex, &src, &full);

    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 120); /* dark veil: keeps white text readable on bright clips */
    SDL_RenderFillRect(renderer, &full);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
    return 1;
}

''',
r'''''')

edit('no video call',
r'''    if (cfg_backdrop == 5 && ui_vbd_draw(W, H, still))     /* v103e: the video backdrop */
        return 1;
''',
r'''''')

edit('one dispatcher',
r'''static int ui_backdrop(VideoState *is)
{
    if (cfg_backdrop == 4)
        return ui_aurora_backdrop(is);
    return cfg_backdrop ? ui_flower_backdrop(is) : ui_bubble_backdrop(is);
}

''',
r'''static int ui_backdrop(VideoState *is)
{
    return ui_flower_backdrop(is);
}

''')

edit('cover songs always use the backdrop',
r'''if (cfg_backdrop >= 1 && cfg_backdrop != 4 && !ui_flow_video(is) && ui_fl_scene(W, H, is->level, is->paused))''',
r'''if (!ui_flow_video(is) && ui_fl_scene(W, H, is->level, is->paused))''')

edit('idle screen always uses the backdrop',
r'''if (cfg_backdrop < 1 || cfg_backdrop == 4 || !ui_fl_scene(ww, wh, 0.0, 0))''',
r'''if (!ui_fl_scene(ww, wh, 0.0, 0))''')

edit('a ring picture',
r'''enum { FL_DOT, FL_FLAKE, FL_DISC, FL_KINDS };''',
r'''enum { FL_DOT, FL_FLAKE, FL_DISC, FL_RING, FL_KINDS };''')

edit('ready check',
r'''if (ui_fl_tex[FL_DISC])''',
r'''if (ui_fl_tex[FL_RING])''')

edit('paint the ring',
r'''                } else {                            /* a snowflake''',
r'''                } else if (kind == FL_RING) {       /* a thin soft circle */
                    a = av_clipd(1.0 - fabs(r - 0.92) * 14.0, 0.0, 1.0);
                } else {                            /* a snowflake''')

edit('rain, fireflies, rings, bars',
r'''    } else {                                        /* Snow: fine flecks''',
r'''    } else if (cfg_backdrop == 4) {                 /* Rain: slanted streaks, heavier when loud */
        for (i = 0; i < 170; i++) {
            double r1 = ui_fl_rand(i + 31), r2 = ui_fl_rand(i + 531), r3 = ui_fl_rand(i + 931);
            double down = fmod(r2 + fall * (0.35 + 0.35 * r1), 1.0);
            double len = m * (0.05 + 0.07 * r1);
            SDL_FRect r = { (float)(W * (r3 * 1.2 - 0.1) - W * 0.08 * down), (float)(H * down * 1.2 - len), 2.5f, (float)len };

            SDL_SetTextureColorMod(ui_fl_tex[FL_DOT], pale.r, pale.g, pale.b);
            SDL_SetTextureAlphaMod(ui_fl_tex[FL_DOT], (Uint8)av_clipd(60 + 110 * r1 + 60 * lvl, 0, 255));
            SDL_RenderCopyExF(renderer, ui_fl_tex[FL_DOT], NULL, &r, 7.0, NULL, SDL_FLIP_NONE);
        }
    } else if (cfg_backdrop == 5) {                 /* Fireflies: wandering lights that glow and fade */
        for (i = 0; i < 46; i++) {
            double r1 = ui_fl_rand(i + 41), r2 = ui_fl_rand(i + 541), r3 = ui_fl_rand(i + 941);
            double x = W * r1 + m * 0.09 * sin(clock * (0.15 + 0.3 * r3) + i);
            double y = H * (0.25 + 0.75 * r2) + m * 0.07 * cos(clock * (0.2 + 0.25 * r1) + i * 2);
            double on = 0.5 + 0.5 * sin(clock * (0.6 + r3) + i * 3);

            ui_fl_put(FL_DOT, x, y, m * 0.050 * (0.6 + r3) * (1.0 + 0.4 * pulse), 0, deep, 120 * on);
            ui_fl_put(FL_DOT, x, y, m * 0.012, 0, pale, 255 * on);
        }
    } else if (cfg_backdrop == 6) {                 /* Rings: circles spreading out like sound */
        for (i = 0; i < 7; i++) {
            double out = fmod(i / 7.0 + fall * 0.09, 1.0);

            ui_fl_put(FL_RING, W * 0.5, H * 0.52, FFMAX(W, H) * (0.10 + 1.2 * out), 0, i % 2 ? deep : pale,
                      (1.0 - out) * (60 + 110 * lvl + 60 * pulse));
        }
    } else if (cfg_backdrop == 7) {                 /* Bars: soft columns along the bottom that move with the loudness */
        for (i = 0; i < 48; i++) {
            double wave = 0.5 + 0.3 * sin(clock * 2.1 + i * 0.55) + 0.2 * sin(clock * 3.7 - i * 0.9);
            double tall = H * (0.03 + wave * (0.05 + 0.30 * lvl + 0.08 * pulse));
            SDL_FRect r = { (float)(W * i / 48.0), (float)(H - tall), (float)(W / 48.0 * 0.7), (float)(tall * 2) };

            SDL_SetTextureColorMod(ui_fl_tex[FL_DISC], deep.r, deep.g, deep.b);
            SDL_SetTextureAlphaMod(ui_fl_tex[FL_DISC], 120);
            SDL_RenderCopyF(renderer, ui_fl_tex[FL_DISC], NULL, &r);
        }
    } else {                                        /* Snow: fine flecks''')

edit('default is snow',
r'''static int     cfg_backdrop = 1;            /* v103c: 0 bubbles, 1 petal drift, 2 night garden, 3 bloom pulse, 4 aurora */''',
r'''static int     cfg_backdrop = 1;            /* 1 snow, 2 bokeh, 3 stars, 4 rain, 5 fireflies, 6 rings, 7 bars */''')

edit('setting range',
r'''&cfg_backdrop, 0, 0, 5, 0,''',
r'''&cfg_backdrop, 0, 0, 7, 0,''')

edit('setting help',
r'''      "Behind audio without cover art: 0 = bubbles, 1 = snow, 2 = bokeh, 3 = stars, 4 = aurora, 5 = video" },''',
r'''      "Backdrop: 1 = snow, 2 = bokeh, 3 = stars, 4 = rain, 5 = fireflies, 6 = rings, 7 = bars" },''')

edit('colour themes',
r'''typedef struct { const char *name; int accent, glass, tint, round, bd; } UiTheme;
static const UiTheme ui_themes[UI_TH_N] = {
    { "Rose",        0xF08CB4, -1,       50, 100, 1 },
    { "Mono",        0xBEBEBE, 0x202020, 55,  60, 2 },
    { "Midnight",    0x4C6FE0, 0x16204A, 65, 100, 3 },
    { "Aurora",      0x4ED6B0, 0x5B3FA8, 50, 100, 4 },
};
''',
r'''typedef struct { const char *name; int accent, glass, tint; } UiTheme;      /* colours only */
static const UiTheme ui_themes[UI_TH_N] = {
    { "Rose",     0xF08CB4, -1,       50 },
    { "Mono",     0xBEBEBE, 0x202020, 55 },
    { "Midnight", 0x4C6FE0, 0x16204A, 65 },
    { "Teal",     0x4ED6B0, 0x103C3A, 50 },
};
''')

edit('theme match ignores backdrop',
r'''cfg_tint == t->tint && cfg_round == t->round && !cfg_solid && cfg_backdrop == t->bd;''',
r'''cfg_tint == t->tint && !cfg_solid;''')

edit('theme keeps backdrop and roundness',
r'''    cfg_round = t->round;
    cfg_backdrop = t->bd;
''',
r'''''')

edit('taller header',
r'''#define UI_TH_HEAD  124                 /* title, preset line and backdrop line */
#define UI_TH_BD    6
''',
r'''#define UI_TH_HEAD  150                 /* title, themes, "Backdrops" and its choices */
#define UI_TH_BD    7
#define UI_TH_BDW   84                  /* width of one backdrop choice */
#define UI_TH_ARW   22                  /* room for a chevron at each side */
''')

edit('theme chip place',
r'''    r.y = p->y + UI_TH_HEAD - 80;
''',
r'''    r.y = p->y + 44;
''')

edit('scrolling choices',
r'''static const char *const ui_bd_name[UI_TH_BD] = { "Bubbles", "Snow", "Bokeh", "Stars", "Aurora", "Video" };

static SDL_Rect ui_theme_bd(const SDL_Rect *p, int i)
{
    SDL_Rect r;

    r.w = (p->w - 2 * UI_TH_MG) / UI_TH_BD;
    r.x = p->x + UI_TH_MG + i * r.w;
    r.y = p->y + UI_TH_HEAD - 40;
    r.h = 32;
    return r;
}
''',
r'''static const char *const ui_bd_name[UI_TH_BD] = { "Snow", "Bokeh", "Stars", "Rain", "Fireflies", "Rings", "Bars" };
static double ui_bd_x, ui_bd_to;        /* how far the choices are scrolled: shown, and where it is heading */

static SDL_Rect ui_theme_strip(const SDL_Rect *p)       /* the window the choices scroll in */
{
    SDL_Rect r = { p->x + UI_TH_MG + UI_TH_ARW, p->y + 108, p->w - 2 * (UI_TH_MG + UI_TH_ARW), 32 };

    return r;
}

static double ui_theme_bd_max(const SDL_Rect *p)
{
    return FFMAX(0, UI_TH_BD * UI_TH_BDW - ui_theme_strip(p).w);
}

static void ui_theme_bd_scroll(const SDL_Rect *p, double by)
{
    ui_bd_to = av_clipd(ui_bd_to + by, 0.0, ui_theme_bd_max(p));
}

static SDL_Rect ui_theme_bd(const SDL_Rect *p, int i)
{
    SDL_Rect s = ui_theme_strip(p), r = { s.x + i * UI_TH_BDW - (int)ui_bd_x, s.y, UI_TH_BDW, s.h };

    return r;
}
''')

edit('draw the row',
r'''        for (i = 0; i < UI_TH_BD; i++) {        /* v103c: the backdrop */
            SDL_Rect r = ui_theme_bd(&p, i);
            int on = i == cfg_backdrop, w = ui_pf_in(&r, ui_prefs_mx, ui_prefs_my) ? 255 : 190;

            ui_label_c(r.x + r.w / 2, r.y + r.h / 2, ui_bd_name[i], r.w < 90 ? 12 : 15,
                       on ? av_clip(cfg_bar_r + 40, 0, 255) : w, on ? av_clip(cfg_bar_g + 40, 0, 255) : w,
                       on ? av_clip(cfg_bar_b + 40, 0, 255) : w, 255);
        }
''',
r'''        {                                       /* the Backdrops row */
            SDL_Rect s = ui_theme_strip(&p);
            double max = ui_theme_bd_max(&p);

            ui_bd_to = av_clipd(ui_bd_to, 0.0, max);
            ui_bd_x += (ui_bd_to - ui_bd_x) * 0.25;         /* glide */
            if (fabs(ui_bd_to - ui_bd_x) > 0.5)
                ui_prefs_anim = 1;
            else
                ui_bd_x = ui_bd_to;
            ui_label(p.x + UI_TH_MG, p.y + 94, "Backdrops", 16, 245, 245, 245, 180);
            SDL_RenderSetClipRect(renderer, &s);
            for (i = 0; i < UI_TH_BD; i++) {
                SDL_Rect r = ui_theme_bd(&p, i);
                int on = i + 1 == FFMAX(cfg_backdrop, 1);
                int w = ui_pf_in(&r, ui_prefs_mx, ui_prefs_my) && ui_pf_in(&s, ui_prefs_mx, ui_prefs_my) ? 255 : 180;

                ui_label_c(r.x + r.w / 2, r.y + r.h / 2, ui_bd_name[i], 15,
                           on ? av_clip(cfg_bar_r + 40, 0, 255) : w, on ? av_clip(cfg_bar_g + 40, 0, 255) : w,
                           on ? av_clip(cfg_bar_b + 40, 0, 255) : w, 255);
            }
            SDL_RenderSetClipRect(renderer, NULL);
            if (ui_bd_to > 0.5)                             /* more to the left */
                ui_icon(UI_IC_CHEV_L, s.x - UI_TH_ARW / 2, s.y + s.h / 2, 16, 245, 245, 245, 230);
            if (ui_bd_to < max - 0.5)                       /* more to the right */
                ui_icon(UI_IC_CHEV_R, s.x + s.w + UI_TH_ARW / 2, s.y + s.h / 2, 16, 245, 245, 245, 230);
        }
''')

edit('click the row',
r'''            for (t = 0; t < UI_TH_BD; t++) {    /* v103c */
                SDL_Rect r = ui_theme_bd(&p, t);

                if (ui_pf_in(&r, x, y)) {
                    cfg_backdrop = t;
                    settings_save();
                }
            }
''',
r'''            {
                SDL_Rect s = ui_theme_strip(&p);

                if (y >= s.y && y < s.y + s.h) {
                    if (x < s.x)                                /* the chevrons move two choices along */
                        ui_theme_bd_scroll(&p, -2 * UI_TH_BDW);
                    else if (x >= s.x + s.w)
                        ui_theme_bd_scroll(&p, 2 * UI_TH_BDW);
                    else
                        for (t = 0; t < UI_TH_BD; t++) {
                            SDL_Rect r = ui_theme_bd(&p, t);

                            if (ui_pf_in(&r, x, y)) {
                                cfg_backdrop = t + 1;
                                settings_save();
                            }
                        }
                }
            }
''')

edit('wheel and swipe on the row',
r'''        if (r >= 0 && ui_pref_scrolls(r)) {
''',
r'''        if (ui_theme_mode && ui_prefs_my >= ui_theme_strip(&p).y && ui_prefs_my < ui_theme_strip(&p).y + 32) {   /* Backdrops */
            ui_theme_bd_scroll(&p, fabs(ax) > fabs(ay) ? ax * 52.0 : -ay * 52.0);
        } else if (r >= 0 && ui_pref_scrolls(r)) {
''')

if fail:
    sys.exit('FAILED: %d edit(s) did not match, nothing was written' % fail)
if done:
    open(P, 'w', encoding='utf-8').write(src)
print('%d applied, %d already there' % (done, skip))
