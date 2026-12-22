#!/usr/bin/env python3
# v103m: Ripples are sharp, slow and seen from straight above. Run from ~/build/ffmpeg-6.1.1 (on top of v103l).
import sys

F = "fftools/ffplay.c"
s = open(F, encoding="utf-8").read()
if "v103m" in s:
    sys.exit("Already applied (v103m is in " + F + ")")

start = "/* v103l: Ripples on water."
end = "/* One frame of the chosen backdrop"
if s.count(start) != 1 or s.count(end) != 1 or s.index(start) > s.index(end):
    sys.exit("FAILED: apply patch_queue_v103l.py first. Nothing was written.")

new = r'''/* v103m: Ripples on water, seen from straight above. A few slow drops send out long trains of waves; their heights are added
   up pixel by pixel in a texture (up to 1280 wide), so crossing waves build up and cancel gradually. */
#define UI_RP_N    5            /* drops alive at once */
#define UI_RP_LIFE 32.0         /* seconds each one lasts */
#define UI_RP_R    2048         /* longest radius, in texture pixels */
static void ui_fl_ripples(int W, int H, double t, SDL_Color pale, SDL_Color deep, double lvl)
{
    static const double ax[UI_RP_N] = { 0.20, 0.76, 0.50, 0.14, 0.86 }, ay[UI_RP_N] = { 0.30, 0.24, 0.68, 0.80, 0.74 };
    static float prof[UI_RP_N][UI_RP_R];
    static SDL_Texture *tex;
    static SDL_Renderer *owner;
    static float *h;
    static int tw, th;
    int nw = FFMIN(W, 1280), nh = FFMAX((int)((double)H * nw / FFMAX(W, 1)), 2), pitch, i, j, k, r;
    float cx[UI_RP_N], cy[UI_RP_N], reach[UI_RP_N];
    Uint32 lut[513];
    Uint8 *pix;
    double m, wl, len, speed;

    if (nw < 2)
        return;
    if (!tex || owner != renderer || nw != tw || nh != th) {
        if (tex && owner == renderer)
            SDL_DestroyTexture(tex);
        tex = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STREAMING, nw, nh);
        av_free(h);
        h = av_malloc_array((size_t)nw * nh, sizeof(*h));
        owner = renderer;
        tw = nw;
        th = nh;
        if (tex) {
            SDL_SetTextureBlendMode(tex, SDL_BLENDMODE_BLEND);
            SDL_SetTextureScaleMode(tex, SDL_ScaleModeLinear);
        }
    }
    if (!tex || !h)
        return;
    m = FFMIN(tw, th);
    wl = FFMAX(m * 0.06, 8.0);
    len = 6.0 * wl;
    speed = m * 0.022;                                  /* a crest passes about every 3 s */

    for (k = 0; k < UI_RP_N; k++) {
        double at = t + UI_RP_LIFE * k / UI_RP_N;
        int round = (int)(at / UI_RP_LIFE);             /* a slightly new spot every time round */
        double age = at - round * UI_RP_LIFE, front = speed * age;
        double in = av_clipd(age / 5.0, 0.0, 1.0), out = av_clipd((UI_RP_LIFE - age) / 14.0, 0.0, 1.0);
        double amp = in * in * (3.0 - 2.0 * in) * out * out * (3.0 - 2.0 * out);
        int seed = round * UI_RP_N + k;

        cx[k] = (float)(tw * (ax[k] + 0.14 * (ui_fl_rand(seed * 7 + 13) - 0.5)));
        cy[k] = (float)(th * (ay[k] + 0.14 * (ui_fl_rand(seed * 11 + 517) - 0.5)));
        reach[k] = (float)FFMIN(front, UI_RP_R - 2);
        for (r = 0; r <= (int)reach[k] + 1; r++) {      /* the wave's height at every distance from the drop */
            double u = front - r;

            prof[k][r] = u > 0.0 && u < len ?
                (float)(amp * sin(3.14159265 * u / len) * sin(6.2831853 * u / wl) / sqrt(1.0 + r / (6.0 * wl))) : 0.0f;
        }
    }
    for (j = 0; j < th; j++) {
        float *row = h + (size_t)j * tw;

        memset(row, 0, tw * sizeof(*row));
        for (k = 0; k < UI_RP_N; k++) {
            float dy = j - cy[k], rr = reach[k], span;
            int a, b;

            if (fabsf(dy) >= rr)
                continue;
            span = sqrtf(rr * rr - dy * dy);
            a = FFMAX((int)(cx[k] - span), 0);
            b = FFMIN((int)(cx[k] + span) + 1, tw);
            for (i = a; i < b; i++) {
                float dx = i - cx[k], d = sqrtf(dx * dx + dy * dy);
                int n;

                if (d >= rr)
                    continue;
                n = (int)d;
                row[i] += prof[k][n] + (prof[k][n + 1] - prof[k][n]) * (d - n);
            }
        }
    }
    for (i = 0; i <= 512; i++) {                        /* shade -1..1 to colour: dark troughs, lit crests */
        double sh = (i - 256) / 256.0, g = sh > 0.0 ? sh * sh * 0.5 : 0.0;
        Uint32 cr, cg, cb, ca;

        if (sh > 0.0) {
            cr = (Uint32)(pale.r + (255 - pale.r) * g);
            cg = (Uint32)(pale.g + (255 - pale.g) * g);
            cb = (Uint32)(pale.b + (255 - pale.b) * g);
            ca = (Uint32)(sh * (165.0 + 60.0 * lvl));
        } else {
            cr = deep.r / 6;
            cg = deep.g / 6;
            cb = deep.b / 6;
            ca = (Uint32)(-sh * 150.0);
        }
        lut[i] = ca << 24 | cr << 16 | cg << 8 | cb;
    }
    if (SDL_LockTexture(tex, NULL, (void **)&pix, &pitch))
        return;
    for (j = 0; j < th; j++) {
        const float *row = h + (size_t)j * tw;
        const float *up = j > 0 ? row - tw : row, *down = j < th - 1 ? row + tw : row;
        Uint32 *p = (Uint32 *)(pix + (size_t)j * pitch);
        float slope = (float)(wl / 6.2831853 * 0.5);    /* brings the steepest single wave to about 1 */

        for (i = 0; i < tw; i++) {
            float gx = row[i < tw - 1 ? i + 1 : i] - row[i > 0 ? i - 1 : i];
            float sh = (0.55f * gx + 0.75f * (down[i] - up[i])) * slope + 0.8f * row[i];
            int n = (int)(sh * 300.0f) + 256;

            p[i] = lut[n < 0 ? 0 : n > 512 ? 512 : n];
        }
    }
    SDL_UnlockTexture(tex);
    SDL_RenderCopy(renderer, tex, NULL, NULL);
}

'''
a, b = s.index(start), s.index(end)
s = s[:a] + new + s[b:]
open(F, "w", encoding="utf-8").write(s)
print("ok: sharp slow ripples")
print("Done: v103m applied")
