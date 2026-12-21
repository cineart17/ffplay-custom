#!/usr/bin/env python3
# v103d: painted flower backdrops, also on the idle screen. Run in ~/build/ffmpeg-6.1.1
import sys

P = 'fftools/ffplay.c'
src = open(P, encoding='utf-8').read()
done = skip = fail = 0

def edit(name, old, new):
    global src, done, skip, fail
    if new in src:
        skip += 1
        print('skip   ', name)
    elif src.count(old) == 1:
        src = src.replace(old, new)
        done += 1
        print('ok     ', name)
    else:
        fail += 1
        print('FAILED ', name)

edit('the painted flower backdrops',
r'''/* ----- v103c: flower backdrops ----- */
static void ui_petal(double x, double y, double len, double wid, double ang, SDL_Color c, int alpha)
{
    enum { N = 14 };
    SDL_Vertex v[N + 1];
    int idx[N * 3], i;
    double ca = cos(ang), sa = sin(ang);

    c.a = (Uint8)av_clip(alpha, 0, 255);
    memset(v, 0, sizeof(v));
    v[0].position.x = (float)x;
    v[0].position.y = (float)y;
    v[0].color = c;
    for (i = 0; i < N; i++) {                   /* a teardrop, its tip along the angle */
        double t = i * 6.2831853 / N, px = len * 0.5 * cos(t), py = wid * 0.5 * sin(t) * sin(t * 0.5);

        v[i + 1].position.x = (float)(x + px * ca - py * sa);
        v[i + 1].position.y = (float)(y + px * sa + py * ca);
        v[i + 1].color = c;
        idx[i * 3] = 0;
        idx[i * 3 + 1] = i + 1;
        idx[i * 3 + 2] = (i + 1) % N + 1;
    }
    SDL_RenderGeometry(renderer, NULL, v, N + 1, idx, N * 3);
}

static void ui_flower(double x, double y, double rad, double ang, int petals, SDL_Color c, int alpha)
{
    int i;

    for (i = 0; i < petals; i++) {
        double a = ang + i * 6.2831853 / petals;

        ui_petal(x + cos(a) * rad * 0.5, y + sin(a) * rad * 0.5, rad, rad * 0.75, a + 3.14159265, c, alpha);
    }
}

static int ui_flower_backdrop(VideoState *is)
{
    static double drift = 0.0, last_t = 0.0, wind = 0.0;
    static float lvl = 0.0f, slow = 0.0f, pulse = 0.0f;
    static int beats = 0;
    double t = av_gettime_relative() / 1000000.0, dt, h0, s0, v0, m;
    int W = is->width, H = is->height, i, k;
    SDL_Color c;
    SDL_Rect bg = { 0, 0, W, H };

    if (!is->audio_st || ui_has_cover(is) || W <= 0 || H <= 0)
        return 0;
    dt = last_t > 0.0 ? av_clipd(t - last_t, 0.0, 0.1) : 0.0;
    last_t = t;
    if (is->paused)
        dt = 0.0;
    lvl += ((is->paused ? 0.0f : av_clipf(is->level * 4.0f, 0.0f, 1.0f)) - lvl) * 0.2f;
    slow += (lvl - slow) * 0.04f;
    pulse = FFMAX(0.0f, pulse - (float)dt * 1.8f);
    if (lvl - slow > 0.10f && pulse < 0.4f) {
        pulse = 1.0f;
        beats++;
    }
    drift += dt * (0.05 + 0.18 * lvl);
    wind += dt * 0.30 * pulse * (beats & 1 ? 1 : -1);
    ui_rgb2hsv(cfg_bar_r, cfg_bar_g, cfg_bar_b, &h0, &s0, &v0);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_hsv2rgb(h0, s0 * 0.7, 0.07 + 0.07 * lvl, &c);
    SDL_SetRenderDrawColor(renderer, c.r, c.g, c.b, 255);
    SDL_RenderFillRect(renderer, &bg);
    m = FFMIN(W, H);

    if (cfg_backdrop == 1) {                    /* petal drift: loudness is wind, a beat is a gust */
        for (i = 0; i < 80; i++) {
            double r1 = fmod(i * 0.61803398875, 1.0), r2 = fmod(i * 0.38196601125 + 0.17, 1.0);
            double r3 = fmod(i * 0.7548776662, 1.0);
            double fall = fmod(drift * (0.6 + 0.8 * r1) + r2, 1.0);
            double x = fmod(r3 + wind * (0.4 + r1) + 0.05 * sin(t * (0.4 + r2) + i) + 100.0, 1.0);
            double len = m * (0.025 + 0.045 * r2);

            ui_hsv2rgb(h0 + 0.05 * sin(i * 1.3), 0.08 + 0.50 * r1, 1.0, &c);
            ui_petal(W * (x * 1.2 - 0.1), H * (fall * 1.2 - 0.1), len,
                     len * (0.15 + 0.55 * fabs(cos(drift * 14 * (0.5 + r3) + i))), drift * 9 * (r3 - 0.5) + i, c,
                     (int)(130 + 110 * r2));
        }
    } else if (cfg_backdrop == 2) {             /* night garden: three layers of grey flowers */
        for (k = 0; k < 3; k++)
            for (i = 0; i < 14; i++) {
                int id = k * 14 + i, open = beats && id == (beats * 17) % 42;
                double r1 = fmod(id * 0.61803398875, 1.0), r2 = fmod(id * 0.7548776662 + 0.3, 1.0);
                double x = fmod(r1 + drift * 0.03 * (k + 1), 1.0) * 1.2 - 0.1;
                double rad = m * (0.025 + 0.022 * k) * (0.8 + 0.5 * r2) * (open ? 1.0 + 0.8 * pulse : 1.0);
                int g = 60 + 80 * k + (k == 2 ? 30 : 0);

                c.r = c.g = c.b = (Uint8)g;
                c.a = 255;
                if (k == 2) {                   /* the front ones glow in the accent with the loudness */
                    c.r = (Uint8)(g + (cfg_bar_r - g) * lvl);
                    c.g = (Uint8)(g + (cfg_bar_g - g) * lvl);
                    c.b = (Uint8)(g + (cfg_bar_b - g) * lvl);
                }
                ui_flower(W * x, H * r2 + 8 * sin(t * 0.3 + id), rad, id + t * 0.05 * (r1 - 0.5), 5, c, 120 + 55 * k);
            }
    } else {                                    /* bloom pulse: one big flower, a ring opens on each beat */
        double b = m * 0.07 * (1.0 + 0.25 * lvl);

        if (pulse > 0.0f) {
            ui_hsv2rgb(h0 + 0.08, 0.35, 1.0, &c);
            ui_flower(W * 0.5, H * 0.5, b * (5.0 + 1.8 * (1.0 - pulse)), -t * 0.08, 20, c, (int)(90 * pulse));
        }
        for (k = 4; k >= 0; k--) {
            ui_hsv2rgb(h0 + 0.035 * k - 0.07, 0.75 - 0.12 * (4 - k), 1.0 - 0.07 * k, &c);
            ui_flower(W * 0.5, H * 0.5, b * (1.0 + 0.95 * k) * (1.0 + 0.05 * sin(t * 1.4 - k)),
                      t * 0.1 * (k & 1 ? -1 : 1) + k * 0.4, 6 + 2 * k, c, 150 + 20 * lvl);
        }
    }
    return 1;
}

''',
r'''/* ----- v103d: flower backdrops -----
   The petals and blossoms are painted pixel by pixel into small textures (shading, veins, a notched tip, soft
   edges), once per accent colour, with two blurred copies of each for depth of field. Drawing a frame is then
   only copying, turning and stretching those pictures. */
#define UI_FL_PX 192                                /* size of one painted picture */
enum { FL_PETAL, FL_BLOOM, FL_KINDS };
static SDL_Texture *ui_fl_tex[FL_KINDS][3];         /* [what][0 sharp, 1 soft, 2 very soft] */
static SDL_Texture *ui_fl_dot;                      /* a soft round light: bokeh, glow and bark */
static int ui_fl_rgb = -1;                          /* the accent the pictures were painted with */

typedef struct { float r, g, b, a; } UiPix;         /* a colour with its alpha already multiplied in */

static double ui_fl_rand(int i)                     /* 0..1, the same every time for the same i */
{
    return (((uint32_t)i * 2654435761u) ^ ((uint32_t)i * 40503u << 11)) % 10007 / 10007.0;
}

static double ui_fl_step(double x)                  /* 0..1 with soft ends */
{
    x = av_clipd(x, 0.0, 1.0);
    return x * x * (3.0 - 2.0 * x);
}

static void ui_fl_over(UiPix *d, double r, double g, double b, double a)    /* paint one colour on top */
{
    d->r = (float)(r * a + d->r * (1.0 - a));
    d->g = (float)(g * a + d->g * (1.0 - a));
    d->b = (float)(b * a + d->b * (1.0 - a));
    d->a = (float)(a + d->a * (1.0 - a));
}

/* One petal point. u = across (-1..1), v = from the base (0) to the tip (1). */
static void ui_fl_petal_at(UiPix *d, double u, double v, const SDL_Color *base, const SDL_Color *tip, double px)
{
    double half, top, side, end, a, k, light;

    if (v < 0.0 || v > 1.05)
        return;
    half = 0.92 * pow(sin(3.14159265 * FFMIN(v * 0.82 + 0.015, 1.0)), 0.8);     /* narrow base, wide round end */
    top = 1.0 - 0.13 * u * u - 0.10 * FFMAX(0.0, 1.0 - fabs(u) / 0.20);         /* the little notch of a blossom */
    side = (half - fabs(u)) / px;                   /* how many pixels inside the edge */
    end = (top - v) / (px * 0.6);
    a = av_clipd(side, 0.0, 1.0) * av_clipd(end, 0.0, 1.0);
    if (a <= 0.0)
        return;
    k = ui_fl_step((v - 0.05) * 1.15);              /* deep at the base, pale at the tip */
    light = 1.0 + 0.09 * u / FFMAX(half, 0.1)       /* lit from one side, like a cup */
                - 0.16 * exp(-u * u * 90.0) * (1.0 - v)                          /* the middle crease */
                + 0.040 * sin(u / FFMAX(half, 0.08) * 17.0 + sin(v * 7.0)) * (1.0 - v * 0.7)   /* veins */
                + 0.14 * ui_fl_step(1.0 - side * px / 0.22) * v;                 /* light through the thin rim */
    ui_fl_over(d, av_clipd((base->r + (tip->r - base->r) * k) * light, 0, 255),
                  av_clipd((base->g + (tip->g - base->g) * k) * light, 0, 255),
                  av_clipd((base->b + (tip->b - base->b) * k) * light, 0, 255), a * (0.97 - 0.10 * v));
}

/* A whole blossom at (x, y), both -1..1: five petals, a dark heart and its stamens */
static void ui_fl_bloom_at(UiPix *d, double x, double y, const SDL_Color *base, const SDL_Color *tip, double px)
{
    double r = sqrt(x * x + y * y), q;
    int i;

    for (i = 0; i < 5; i++) {
        double a = i * 1.2566371 - 1.5707963, ca = cos(a), sa = sin(a);
        double v = x * ca + y * sa, u = -x * sa + y * ca;
        double sh = x * cos(a - 0.14) + y * sin(a - 0.14), su = -x * sin(a - 0.14) + y * cos(a - 0.14);

        if (d->a > 0.0f && sh > 0.0 && sh < 0.95 && fabs(su) < 0.55) {   /* a shadow on the petal below */
            double s = 0.68 + 0.32 * ui_fl_step(fabs(fabs(su) - 0.42) * 6.0);

            d->r *= (float)s;
            d->g *= (float)s;
            d->b *= (float)s;
        }
        ui_fl_petal_at(d, u / 0.60, v / 0.97, base, tip, px);
    }
    ui_fl_over(d, base->r * 0.62, base->g * 0.35, base->b * 0.45, 0.85 * ui_fl_step((0.30 - r) * 4.0));  /* the heart */
    for (i = 0; i < 17; i++) {                      /* stamens: a thin thread with a yellow head */
        double a = i * 2.3999632, len = 0.20 + 0.17 * fmod(i * 0.618, 1.0);
        double along = x * cos(a) + y * sin(a), off = fabs(-x * sin(a) + y * cos(a));

        if (along > 0.02 && along < len)
            ui_fl_over(d, 255, 232, 226, 0.75 * av_clipd(1.5 - off / px, 0.0, 1.0));
        q = hypot(x - len * cos(a), y - len * sin(a));
        ui_fl_over(d, 255, 205 + 30 * (i & 1), 90, av_clipd((0.030 - q) / px + 0.5, 0.0, 1.0));
    }
}

static void ui_fl_blur(UiPix *p, UiPix *tmp, int rad)        /* a box blur, three times over: nearly gaussian */
{
    int pass, dir, i, j, k, n = UI_FL_PX;

    for (pass = 0; pass < 3; pass++)
        for (dir = 0; dir < 2; dir++) {
            int step = dir ? n : 1, line = dir ? 1 : n;

            for (j = 0; j < n; j++) {
                UiPix sum = { 0, 0, 0, 0 };

                for (k = -rad; k <= rad; k++) {
                    const UiPix *s = &p[j * line + av_clip(k, 0, n - 1) * step];
                    sum.r += s->r; sum.g += s->g; sum.b += s->b; sum.a += s->a;
                }
                for (i = 0; i < n; i++) {
                    const UiPix *in = &p[j * line + FFMIN(i + rad + 1, n - 1) * step];
                    const UiPix *out = &p[j * line + FFMAX(i - rad, 0) * step];
                    UiPix *o = &tmp[j * line + i * step];
                    float w = 2 * rad + 1;

                    o->r = sum.r / w; o->g = sum.g / w; o->b = sum.b / w; o->a = sum.a / w;
                    sum.r += in->r - out->r; sum.g += in->g - out->g;
                    sum.b += in->b - out->b; sum.a += in->a - out->a;
                }
            }
            memcpy(p, tmp, sizeof(*p) * n * n);
        }
}

static SDL_Texture *ui_fl_upload(const UiPix *p, uint32_t *px)     /* painted colours -> a texture */
{
    SDL_Texture *t = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STATIC, UI_FL_PX, UI_FL_PX);
    int i;

    if (!t)
        return NULL;
    for (i = 0; i < UI_FL_PX * UI_FL_PX; i++) {
        float a = p[i].a, d = a > 0.001f ? a : 1.0f;

        px[i] = (uint32_t)(a * 255) << 24 | (uint32_t)av_clipd(p[i].r / d, 0, 255) << 16 |
                (uint32_t)av_clipd(p[i].g / d, 0, 255) << 8 | (uint32_t)av_clipd(p[i].b / d, 0, 255);
    }
    SDL_UpdateTexture(t, NULL, px, UI_FL_PX * 4);
    SDL_SetTextureBlendMode(t, SDL_BLENDMODE_BLEND);
    SDL_SetTextureScaleMode(t, SDL_ScaleModeLinear);
    return t;
}

/* Paint all the pictures. The art fills the middle 80% so the blur has room. Returns 1 when they are ready. */
static int ui_fl_prepare(void)
{
    static const int soft[3] = { 0, 3, 9 };
    int rgb = cfg_bar_r << 16 | cfg_bar_g << 8 | cfg_bar_b, kind, s, x, y, n = UI_FL_PX;
    double px1 = 2.0 / (0.8 * UI_FL_PX);            /* one pixel, in art units */
    SDL_Color base, tip;
    double h, sat, val;
    UiPix *art, *work, *tmp;
    uint32_t *out;

    if (rgb == ui_fl_rgb)
        return 1;
    art = av_malloc_array(n * n, sizeof(*art));
    work = av_malloc_array(n * n, sizeof(*work));
    tmp = av_malloc_array(n * n, sizeof(*tmp));
    out = av_malloc_array(n * n, sizeof(*out));
    if (!art || !work || !tmp || !out) {
        av_free(art); av_free(work); av_free(tmp); av_free(out);
        return 0;
    }
    ui_rgb2hsv(cfg_bar_r, cfg_bar_g, cfg_bar_b, &h, &sat, &val);
    ui_hsv2rgb(h - 0.02, av_clipd(sat * 1.05, 0, 0.85), 0.80, &base);     /* a grey accent gives grey flowers */
    ui_hsv2rgb(h + 0.01, sat * 0.16, 1.0, &tip);
    for (kind = 0; kind < FL_KINDS; kind++) {
        for (y = 0; y < n; y++)
            for (x = 0; x < n; x++) {
                UiPix *d = &art[y * n + x];
                double ax = ((x + 0.5) / n - 0.5) * 2.5, ay = ((y + 0.5) / n - 0.5) * 2.5;

                memset(d, 0, sizeof(*d));
                if (kind == FL_PETAL)               /* upright: base at the bottom */
                    ui_fl_petal_at(d, ax / 0.72, (1.0 - ay) / 2.0, &base, &tip, px1 * 1.4);
                else
                    ui_fl_bloom_at(d, ax, ay, &base, &tip, px1 * 1.4);
            }
        for (s = 0; s < 3; s++) {
            memcpy(work, art, sizeof(*work) * n * n);
            if (soft[s])
                ui_fl_blur(work, tmp, soft[s]);
            if (ui_fl_tex[kind][s])
                SDL_DestroyTexture(ui_fl_tex[kind][s]);
            ui_fl_tex[kind][s] = ui_fl_upload(work, out);
        }
    }
    for (y = 0; y < n; y++)
        for (x = 0; x < n; x++) {
            double r = hypot(x + 0.5 - n / 2, y + 0.5 - n / 2) / (n / 2);
            double a = ui_fl_step(1.0 - r);
            UiPix *d = &work[y * n + x];

            d->r = d->g = d->b = (float)(255 * a);
            d->a = (float)a;
        }
    if (!ui_fl_dot)
        ui_fl_dot = ui_fl_upload(work, out);
    ui_fl_rgb = rgb;
    av_free(art); av_free(work); av_free(tmp); av_free(out);
    return ui_fl_dot != NULL;
}

/* Draw a painted picture. size = how big the art looks; squash narrows it, as a petal turning in the air does */
static void ui_fl_put(SDL_Texture *t, double x, double y, double size, double squash, double ang, int alpha)
{
    double w = size * 1.25 * squash, h = size * 1.25;
    SDL_FRect r = { (float)(x - w / 2), (float)(y - h / 2), (float)w, (float)h };

    if (!t)
        return;
    SDL_SetTextureAlphaMod(t, (Uint8)av_clip(alpha, 0, 255));
    SDL_RenderCopyExF(renderer, t, NULL, &r, ang, NULL, SDL_FLIP_NONE);
}

static void ui_fl_light(double x, double y, double size, SDL_Color c, int alpha, int add)
{
    SDL_FRect r = { (float)(x - size / 2), (float)(y - size / 2), (float)size, (float)size };

    SDL_SetTextureBlendMode(ui_fl_dot, add ? SDL_BLENDMODE_ADD : SDL_BLENDMODE_BLEND);
    SDL_SetTextureColorMod(ui_fl_dot, c.r, c.g, c.b);
    SDL_SetTextureAlphaMod(ui_fl_dot, (Uint8)av_clip(alpha, 0, 255));
    SDL_RenderCopyF(renderer, ui_fl_dot, NULL, &r);
}

/* The dusk behind everything: a soft mesh, darker at the bottom, with faint curtains of light */
static void ui_fl_sky(int W, int H, double t, double h, double sat, double lvl)
{
    enum { GW = 33, GH = 9 };
    SDL_Vertex v[GW * GH];
    int idx[(GW - 1) * (GH - 1) * 6], i, j, k = 0;

    for (j = 0; j < GH; j++)
        for (i = 0; i < GW; i++) {
            SDL_Vertex *p = &v[j * GW + i];
            double u = i / (double)(GW - 1), w = j / (double)(GH - 1);
            double ray = pow(0.5 + 0.5 * sin(i * 0.9 + sin(i * 0.37 + t * 0.11) * 2.2 + t * 0.07), 2.0);
            double mid = exp(-((u - 0.55) * (u - 0.55) * 5.0 + (w - 0.62) * (w - 0.62) * 9.0));

            ui_hsv2rgb(h - 0.10 + 0.10 * w, av_clipd(sat * (0.85 - 0.25 * mid), 0, 1),
                       0.06 + 0.17 * mid * (1.0 + lvl) + 0.07 * ray * sin(3.14159265 * w), &p->color);
            p->position.x = (float)(u * W);
            p->position.y = (float)(w * H);
            p->tex_coord.x = p->tex_coord.y = 0;
        }
    for (j = 0; j < GH - 1; j++)
        for (i = 0; i < GW - 1; i++) {
            int a = j * GW + i;

            idx[k++] = a;     idx[k++] = a + 1;      idx[k++] = a + GW;
            idx[k++] = a + 1; idx[k++] = a + GW + 1; idx[k++] = a + GW;
        }
    SDL_RenderGeometry(renderer, NULL, v, GW * GH, idx, k);
}

/* A flowering bough: from (x0, y0) bending through (x1, y1) to (x2, y2), with blossoms along it */
static void ui_fl_bough(double x0, double y0, double x1, double y1, double x2, double y2,
                        double m, double t, int soft, int seed)
{
    SDL_Color bark = { 62, 40, 38, 255 }, lit = { 128, 92, 82, 255 };
    int i;

    for (i = 0; i <= 110; i++) {                    /* the wood: many soft dots make a smooth tapering limb */
        double s = i / 110.0, q = 1.0 - s, sway = sin(t * 0.55 + seed) * m * 0.010 * s * s;

        double x = q * q * x0 + 2 * q * s * x1 + s * s * x2;
        double y = q * q * y0 + 2 * q * s * y1 + s * s * y2 + sway + sin(s * 19.0 + seed) * m * 0.006;
        double thick = m * (0.048 - 0.036 * s);

        for (int n = 0; n < 2; n++)                 /* twice: the dots are soft, this makes the limb solid */
            ui_fl_light(x, y, thick, bark, 255, 0);
        ui_fl_light(x, y - thick * 0.14, thick * 0.40, lit, 150, 0);
        if (i % 22 == 11)                           /* a twig leaving the limb */
            for (int j = 1; j <= 22; j++)
                ui_fl_light(x + (i % 44 == 11 ? 1 : -1) * m * 0.0050 * j, y + m * 0.0042 * j + m * 0.00012 * j * j,
                            thick * (0.55 - 0.016 * j), bark, 255, 0);
    }
    SDL_SetTextureColorMod(ui_fl_tex[FL_BLOOM][soft], 255, 255, 255);
    for (i = 0; i < 46; i++) {                      /* the blossoms, bunched along the outer part */
        double r1 = fmod((i + seed) * 0.6180339887, 1.0), r2 = fmod((i + seed) * 0.7548776662, 1.0);
        double r3 = fmod((i + seed) * 0.5698402910, 1.0);
        double s = 0.22 + 0.80 * pow(r1, 0.8), q = 1.0 - s, sway = sin(t * 0.55 + seed) * m * 0.010 * s * s;
        double x = q * q * x0 + 2 * q * s * x1 + s * s * x2 + (r2 - 0.5) * m * 0.17;
        double y = q * q * y0 + 2 * q * s * y1 + s * s * y2 + (r3 - 0.5) * m * 0.15 + sway;
        double size = m * (0.050 + 0.062 * r3 * r3);

        if (i % 6 == 0)                             /* a bud: two petals still closed */
            size = m * 0.038;
        if (i % 6 == 0) {
            ui_fl_put(ui_fl_tex[FL_PETAL][soft], x, y, size, 0.75, r2 * 80 - 40, 255);
            ui_fl_put(ui_fl_tex[FL_PETAL][soft], x, y, size * 0.9, 0.45, r2 * 80 - 22, 255);
        } else
            ui_fl_put(ui_fl_tex[FL_BLOOM][soft], x, y, size, 0.62 + 0.38 * r2,       /* seen at a slant */
                      r1 * 360 + 3.0 * sin(t * 0.8 + i), 255);
    }
}

/* One frame of the chosen flower backdrop, W x H. level = how loud the music is now; still = paused */
static int ui_fl_scene(int W, int H, double level, int still)
{
    static double drift = 0.0, last_t = 0.0, wind = 0.0, clock = 0.0;
    static float lvl = 0.0f, slow = 0.0f, pulse = 0.0f;
    static int beats = 0;
    double t = av_gettime_relative() / 1000000.0, dt, h, sat, val, m = FFMIN(W, H);
    SDL_Color glow;
    SDL_Rect full = { 0, 0, W, H };
    int i, k, s;

    if (W <= 0 || H <= 0 || !ui_fl_prepare())
        return 0;
    dt = last_t > 0.0 ? av_clipd(t - last_t, 0.0, 0.1) : 0.0;
    last_t = t;
    if (still)
        dt = 0.0;
    clock += dt;                                    /* stands still while paused */
    lvl += ((still ? 0.0f : av_clipf((float)level * 4.0f, 0.0f, 1.0f)) - lvl) * 0.2f;
    slow += (lvl - slow) * 0.04f;
    pulse = FFMAX(0.0f, pulse - (float)dt * 1.8f);
    if (lvl - slow > 0.10f && pulse < 0.4f) {
        pulse = 1.0f;                               /* a beat */
        beats++;
    }
    drift += dt * (0.035 + 0.10 * lvl);
    wind += dt * (0.012 + 0.10 * pulse);
    ui_rgb2hsv(cfg_bar_r, cfg_bar_g, cfg_bar_b, &h, &sat, &val);
    ui_hsv2rgb(h, sat * 0.45, 1.0, &glow);

    ui_fl_sky(W, H, clock, h, sat, lvl);
    for (i = 0; i < 22; i++) {                      /* bokeh: far-off blossoms as round lights */
        double r1 = fmod(i * 0.6180339887, 1.0), r2 = fmod(i * 0.7548776662 + 0.21, 1.0);

        ui_fl_light(W * fmod(r1 + 0.004 * clock * (0.5 + r2), 1.0), H * r2 + m * 0.02 * sin(clock * 0.3 + i),
                    m * (0.04 + 0.12 * r1), glow, (int)(16 + 18 * sin(clock * 0.5 + i * 2.1) + 26 * lvl * r2), 1);
    }
    for (k = 0; k < FL_KINDS; k++)
        for (s = 0; s < 3; s++)
            SDL_SetTextureColorMod(ui_fl_tex[k][s], 255, 255, 255);

    if (cfg_backdrop == 1) {                        /* Petals: blossom boughs, and petals falling past them */
        ui_fl_bough(W + m * 0.05, H * 0.34, W - m * 0.20, -m * 0.02, W - m * 0.62, H * 0.10, m, clock, 1, 31);
        ui_fl_bough(-m * 0.05, H * 0.02, m * 0.18, H * 0.02, m * 0.40, H * 0.17, m * 0.8, clock, 2, 7);
        ui_fl_bough(W + m * 0.05, H * 0.02, W - m * 0.12, H * 0.12, W - m * 0.34, H * 0.36, m, clock, 0, 3);
    } else if (cfg_backdrop == 2) {                 /* Garden: whole blossoms adrift at three depths */
        for (k = 0; k < 3; k++)
            for (i = 0; i < (k == 0 ? 26 : k == 1 ? 18 : 6); i++) {
                int id = k * 29 + i;
                double r1 = ui_fl_rand(id + 1), r2 = ui_fl_rand(id + 500);
                double x = fmod(r1 + drift * 0.10 * (k + 1), 1.0) * 1.3 - 0.15;
                double y = fmod(r2 + drift * 0.05 * (k + 1), 1.0) * 1.3 - 0.15;
                double size = m * (k == 0 ? 0.045 : k == 1 ? 0.090 : 0.180) * (0.7 + 0.6 * r2);

                if (k == 2)
                    ui_fl_light(W * x, H * y, size * (2.0 + pulse), glow, (int)(30 + 70 * pulse), 1);
                ui_fl_put(ui_fl_tex[FL_BLOOM][k == 0 ? 1 : k == 1 ? 0 : 1], W * x, H * y, size, 0.7 + 0.3 * r1,
                          r1 * 360 + clock * 9 * (r2 - 0.5), k == 0 ? 120 : k == 1 ? 235 : 215);
            }
        ui_fl_bough(-m * 0.05, H * 0.96, m * 0.22, H - m * 0.04, m * 0.50, H - m * 0.16, m * 0.9, clock, 0, 13);
    } else {                                        /* Bloom: one large flower that breathes with the music */
        static const struct { int n, soft, alpha; double len, turn; } ring[3] = {
            { 9, 1, 190, 0.40, 0.025 }, { 7, 0, 225, 0.30, -0.035 }, { 5, 0, 250, 0.20, 0.05 },
        };
        double cx = W * 0.86, cy = H * 0.80, breathe = 1.0 + 0.10 * lvl + 0.08 * pulse;

        ui_fl_light(cx, cy, m * 1.1 * breathe, glow, (int)(40 + 60 * pulse), 1);
        SDL_SetTextureColorMod(ui_fl_tex[FL_PETAL][1], (255 + glow.r) / 2, (255 + glow.g) / 2, (255 + glow.b) / 2);
        for (k = 0; k < 3; k++)
            for (i = 0; i < ring[k].n; i++) {
                double a = i * 6.2831853 / ring[k].n + clock * ring[k].turn * 3 + k * 0.5;
                double len = m * ring[k].len * 1.35 * breathe;

                /* the petal points outwards, its base at the centre */
                ui_fl_put(ui_fl_tex[FL_PETAL][ring[k].soft], cx + cos(a) * len * 0.46, cy + sin(a) * len * 0.46,
                          len, 1.0, a * 57.29578 + 90.0, ring[k].alpha);
            }
        ui_fl_put(ui_fl_tex[FL_BLOOM][0], cx, cy, m * 0.20 * breathe, 1.0, clock * 6, 255);
    }

    SDL_SetTextureColorMod(ui_fl_tex[FL_PETAL][1], 255, 255, 255);
    for (k = 0; k < 3; k++)                         /* loose petals: far, middle, near */
        for (i = 0; i < (k == 0 ? 34 : k == 1 ? (cfg_backdrop == 1 ? 24 : 10) : 4); i++) {
            int id = k * 41 + i;
            double r1 = ui_fl_rand(id + 90), r2 = ui_fl_rand(id + 900), r3 = ui_fl_rand(id + 1900);
            double fall = fmod(drift * (0.5 + 0.5 * k) * (0.7 + 0.6 * r1) + r2, 1.0);
            double x = fmod(r3 + wind * (0.3 + 0.4 * k) + 0.035 * sin(clock * (0.5 + r2) + id) + 10.0, 1.0);
            double turn = cos(clock * (0.7 + 1.6 * r3) + id);       /* tumbling shows its edge now and then */
            double size = m * (k == 0 ? 0.024 : k == 1 ? 0.048 : 0.110) * (0.7 + 0.6 * r2);

            ui_fl_put(ui_fl_tex[FL_PETAL][k == 0 ? 1 : k == 1 ? 0 : 2], W * (x * 1.2 - 0.1), H * (fall * 1.2 - 0.1),
                      size, 0.22 + 0.78 * fabs(turn), clock * 55 * (r3 - 0.5) + r1 * 360, k == 0 ? 130 : k == 1 ? 235 : 190);
        }
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 55);  /* a veil, so text and controls stay readable */
    SDL_RenderFillRect(renderer, &full);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
    return 1;
}

/* A flower backdrop behind a song */
static int ui_flower_backdrop(VideoState *is)
{
    if (!is->audio_st || ui_has_cover(is))
        return 0;                                   /* a song with cover art: ui_cover_backdrop draws it */
    return ui_fl_scene(is->width, is->height, is->level, is->paused);
}

''')

edit('declare the scene',
r'''static int ui_backdrop(VideoState *is);
''',
r'''static int ui_backdrop(VideoState *is);
static int ui_fl_scene(int W, int H, double level, int still);    /* v103d */
''')

edit('petals are the default',
r'''static int     cfg_backdrop = 0;            /* v103c:''',
r'''static int     cfg_backdrop = 1;            /* v103c:''')

edit('flowers behind cover art too',
r'''    if (strncmp(ui_bd_key, is->filename, sizeof(ui_bd_key) - 1)) {     /* a new file: take its colors */''',
r'''    /* v103d: a flower backdrop takes the place of the cover's colours on the music screen (not behind video tiles) */
    if (cfg_backdrop >= 1 && cfg_backdrop <= 3 && !ui_flow_video(is) && ui_fl_scene(W, H, is->level, is->paused))
        return;
    if (strncmp(ui_bd_key, is->filename, sizeof(ui_bd_key) - 1)) {     /* a new file: take its colors */''')

edit('flowers on the idle screen',
r'''    if (!is)
        ui_blobs();
    else
''',
r'''    if (!is) {                                  /* v103d: the idle screen has the flowers too */
        if (cfg_backdrop < 1 || cfg_backdrop > 3 || !ui_fl_scene(ww, wh, 0.0, 0))
            ui_blobs();
    } else
''')

if fail:
    sys.exit('FAILED: %d edit(s) did not match, nothing was written' % fail)
if done:
    open(P, 'w', encoding='utf-8').write(src)
print('%d applied, %d already there' % (done, skip))
