#!/usr/bin/env python3
# v110zz: the pond is calmer and lighter to run, and its floor is tinted with the accent colour.
# Run in ~/build/ffmpeg-6.1.1 on the v110zy source. All edits go in together, or none do.
import sys

PATH = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
if "v110zz" in src:
    print("v110zz is already in the source, nothing changed")
    sys.exit(0)
if "v110zy" not in src:
    print("FAILED: apply v110zy first")
    sys.exit(1)
done, failed = 0, 0


def edit(name, old, new, count=1):
    """Replace old with new, only if old is found exactly `count` times."""
    global src, done, failed
    found = src.count(old)
    if found != count:
        print("FAILED: %s (found %d times, wanted %d)" % (name, found, count))
        failed += 1
        return
    src = src.replace(old, new)
    done += 1


NEW = r'''/* v110zy, v110zz: rain on a quiet pond, seen from above. A few slow drops send out rings; the pond floor is tinted with a
   light shade of the accent colour that shows through the water. their heights are added up pixel by
   pixel. The slope of the water bends a painted reflection of leaves and sky and catches the light. White blossoms float
   on top and ride the waves. */
#define UI_RP_N     15              /* drops alive at once */
#define UI_RP_LIFE  14.0            /* seconds each one lasts */
#define UI_RP_W     640             /* widest the water is worked out */
#define UI_RP_R     256             /* longest radius, in water pixels */
#define UI_RP_BG    512             /* the painted reflection, square */
#define UI_RP_FLOW  8               /* blossoms */
#define UI_RP_SPARK 14              /* points of light */
#define UI_RP_FL_PX 96              /* the blossom picture */
#define UI_RP_STEP  0.048           /* seconds between two workings-out of the water (about 20 a second) */

static float ui_rp_noise(float x, float y, int seed)    /* smooth 0..1 noise */
{
    int xi = (int)floorf(x), yi = (int)floorf(y), n = xi * 1619 + yi * 6007 + seed * 7919;
    float fx = x - xi, fy = y - yi;
    float a = (float)ui_fl_rand(n), b = (float)ui_fl_rand(n + 1619);
    float c = (float)ui_fl_rand(n + 6007), d = (float)ui_fl_rand(n + 7626);

    fx = fx * fx * (3.0f - 2.0f * fx);
    fy = fy * fy * (3.0f - 2.0f * fy);
    return a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy;
}

static float ui_rp_fbm(float x, float y, int seed)
{
    float s = 0.0f, a = 0.5f;
    int i;

    for (i = 0; i < 4; i++) {
        s += a * ui_rp_noise(x, y, seed + i);
        x *= 2.1f;
        y *= 2.1f;
        a *= 0.5f;
    }
    return s / 0.9375f;
}

static float ui_rp_step(float a, float b, float x)
{
    float u = av_clipf((x - a) / (b - a), 0.0f, 1.0f);

    return u * u * (3.0f - 2.0f * u);
}

static void ui_rp_mix(float *c, float r, float g, float b, float u)
{
    c[0] += (r - c[0]) * u;
    c[1] += (g - c[1]) * u;
    c[2] += (b - c[2]) * u;
}

static void ui_rp_paint(Uint8 *bg, Uint8 *mask)      /* the reflection, and where the floor shows through. Painted once */
{
    int x, y;

    for (y = 0; y < UI_RP_BG; y++)
        for (x = 0; x < UI_RP_BG; x++) {
            float u = x / (float)UI_RP_BG, v = y / (float)UI_RP_BG;
            float wx = u + 0.10f * ui_rp_fbm(u * 6, v * 6, 40), wy = v + 0.10f * ui_rp_fbm(u * 6, v * 6, 50);
            float crown = ui_rp_fbm(wx * 7.5f, wy * 7.5f, 1), leaf = ui_rp_fbm(wx * 46, wy * 46, 9);
            float sky = ui_rp_fbm(wx * 3.0f, wy * 3.0f, 23);
            float c[3] = { 40, 82, 66 };
            Uint8 *p = bg + (y * UI_RP_BG + x) * 3;

            ui_rp_mix(c, 72, 118, 94, ui_rp_step(0.30f, 0.66f, sky));
            ui_rp_mix(c, 132, 168, 142, ui_rp_step(0.56f, 0.76f, sky) * 0.9f);
            ui_rp_mix(c, 24, 52, 40, ui_rp_step(0.40f, 0.66f, crown) * 0.62f);             /* leaves in shade */
            ui_rp_mix(c, 78, 114, 66, ui_rp_step(0.40f, 0.66f, crown) * ui_rp_step(0.38f, 0.70f, leaf) * 0.6f);
            ui_rp_mix(c, 126, 154, 96, ui_rp_step(0.48f, 0.68f, crown) * ui_rp_step(0.58f, 0.78f, leaf) * 0.5f);
            p[0] = (Uint8)c[0];
            p[1] = (Uint8)c[1];
            p[2] = (Uint8)c[2];
            mask[y * UI_RP_BG + x] = (Uint8)(255.0f * (0.14f + 0.48f * ui_rp_step(0.36f, 0.68f, ui_rp_fbm(wx * 3.2f, wy * 3.2f, 61))) *
                                             (1.0f - 0.45f * ui_rp_step(0.44f, 0.60f, crown)));
        }
}

static void ui_rp_tint(Uint8 *bg, const Uint8 *base, const Uint8 *mask)    /* a light shade of the accent, from below */
{
    int c[3] = { cfg_bar_r + (255 - cfg_bar_r) * 9 / 20, cfg_bar_g + (255 - cfg_bar_g) * 9 / 20,
                 cfg_bar_b + (255 - cfg_bar_b) * 9 / 20 };
    int i;

    for (i = 0; i < UI_RP_BG * UI_RP_BG * 3; i++)
        bg[i] = (Uint8)(base[i] + (c[i % 3] - base[i]) * mask[i / 3] / 255);
}

static SDL_Texture *ui_rp_blossom(void)     /* eight white petals, a yellow heart, a soft shadow */
{
    static Uint32 px[UI_RP_FL_PX * UI_RP_FL_PX];
    SDL_Texture *t;
    int x, y;

    for (y = 0; y < UI_RP_FL_PX; y++)
        for (x = 0; x < UI_RP_FL_PX; x++) {
            float dx = x + 0.5f - UI_RP_FL_PX / 2, dy = y + 0.5f - UI_RP_FL_PX / 2;
            float d = sqrtf(dx * dx + dy * dy) / (UI_RP_FL_PX * 0.42f), an = atan2f(dy, dx);
            float petal = 0.30f + 0.70f * powf(fabsf(cosf(an * 4.0f)), 0.45f);
            float in = ui_rp_step(0.0f, 0.05f, petal - d), heart = ui_rp_step(0.0f, 0.06f, 0.24f - d);
            float shade = 0.82f + 0.18f * ui_rp_step(0.15f, 0.75f, d);
            float c[3] = { 250 * shade, 252 * shade, 244 * shade };
            float sx = dx - 5, sy = dy - 8, sd = sqrtf(sx * sx + sy * sy) / (UI_RP_FL_PX * 0.42f);
            float a = FFMAX(in, heart), shadow = 0.35f * ui_rp_step(0.0f, 0.5f, 1.0f - sd), al;

            ui_rp_mix(c, 236, 196, 48, heart);
            al = a + shadow * (1.0f - a);
            if (al > 0.0f)
                ui_rp_mix(c, 6, 20, 10, 1.0f - a / al);
            px[y * UI_RP_FL_PX + x] = (Uint32)(al * 255) << 24 | (Uint32)c[0] << 16 | (Uint32)c[1] << 8 | (Uint32)c[2];
        }
    t = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STATIC, UI_RP_FL_PX, UI_RP_FL_PX);
    if (t) {
        SDL_UpdateTexture(t, NULL, px, UI_RP_FL_PX * 4);
        SDL_SetTextureBlendMode(t, SDL_BLENDMODE_BLEND);
        SDL_SetTextureScaleMode(t, SDL_ScaleModeLinear);
    }
    return t;
}

static void ui_fl_ripples(int W, int H, double t, double lvl)
{
    static float prof[UI_RP_R];
    static SDL_Texture *tex, *flower;
    static SDL_Renderer *owner;
    static float *h;
    static Uint8 *bg, *base, *mask;
    static int tw, th, tinted = -1;
    static double drawn = -1.0;
    int accent = cfg_bar_r << 16 | cfg_bar_g << 8 | cfg_bar_b, fresh = 0;
    int nw = FFMIN(W, UI_RP_W), nh = FFMAX((int)((double)H * nw / FFMAX(W, 1)), 2), pitch, i, j, k, r;
    float m, wl, slope, bend, sx, sy;
    Uint8 *pix;

    if (nw < 2)
        return;
    if (!bg) {
        base = av_malloc(UI_RP_BG * UI_RP_BG * 3);
        mask = av_malloc(UI_RP_BG * UI_RP_BG);
        bg = av_malloc(UI_RP_BG * UI_RP_BG * 3);
        if (!base || !mask || !bg) {
            av_freep(&base);
            av_freep(&mask);
            av_freep(&bg);
            return;
        }
        ui_rp_paint(base, mask);
    }
    if (accent != tinted) {             /* the accent colour changed: tint the floor again */
        ui_rp_tint(bg, base, mask);
        tinted = accent;
        fresh = 1;
    }
    if (owner != renderer) {            /* textures of another renderer are not ours to draw or destroy */
        tex = flower = NULL;
        owner = renderer;
    }
    if (!tex || nw != tw || nh != th) {
        if (tex)
            SDL_DestroyTexture(tex);
        tex = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STREAMING, nw, nh);
        av_free(h);
        h = av_malloc_array((size_t)nw * nh, sizeof(*h));
        tw = nw;
        th = nh;
        fresh = 1;
        if (tex)
            SDL_SetTextureScaleMode(tex, SDL_ScaleModeLinear);
    }
    if (!flower)
        flower = ui_rp_blossom();
    if (!tex || !h)
        return;
    m = (float)FFMIN(tw, th);
    wl = FFMAX(m * 0.032f, 8.0f);
    if (fresh || fabs(t - drawn) >= UI_RP_STEP) {       /* in between, the last picture is shown again */
    drawn = t;
    memset(h, 0, (size_t)tw * th * sizeof(*h));

    for (k = 0; k < UI_RP_N; k++) {
        double at = t + UI_RP_LIFE * k / UI_RP_N;
        int round = (int)(at / UI_RP_LIFE), seed = round * UI_RP_N + k;
        double age = at - round * UI_RP_LIFE;
        float cx = (float)(tw * ui_fl_rand(seed * 7 + 13)), cy = (float)(th * ui_fl_rand(seed * 11 + 517));
        float reach = (float)FFMIN(m * (0.14 + 0.13 * ui_fl_rand(seed * 5 + 3)), UI_RP_R - 2);
        float front = (float)FFMIN(age * m * 0.028, reach), phase = (float)(age * 6.2831853 * 0.4);
        float amp = (float)(ui_rp_step(0.0f, 1.5f, (float)age) * ui_rp_step(0.0f, 8.0f, (float)(UI_RP_LIFE - age)) *
                            (0.90 + 0.20 * lvl));
        int x0, x1, y0, y1;

        if (front < 2.0f)
            continue;
        for (r = 0; r <= (int)front + 1; r++) {         /* the height at every distance from the drop */
            float q = r / reach;

            prof[r] = r < front ? amp * sinf(6.2831853f * r / wl - phase) * ui_rp_step(0.0f, wl, front - r) *
                                  FFMAX(1.0f - q * q, 0.0f) : 0.0f;
        }
        x0 = FFMAX((int)(cx - front), 0);
        x1 = FFMIN((int)(cx + front) + 1, tw);
        y0 = FFMAX((int)(cy - front), 0);
        y1 = FFMIN((int)(cy + front) + 1, th);
        for (j = y0; j < y1; j++) {
            float *row = h + (size_t)j * tw, dy = j - cy;

            for (i = x0; i < x1; i++) {
                float dx = i - cx, d = sqrtf(dx * dx + dy * dy);
                int n = (int)d;

                if (d < front)
                    row[i] += prof[n] + (prof[n + 1] - prof[n]) * (d - n);
            }
        }
    }

    if (SDL_LockTexture(tex, NULL, (void **)&pix, &pitch))
        return;
    slope = wl / 12.566371f;                    /* brings the steepest single wave to about 1 */
    bend = wl * 0.55f;                          /* how far a slope pushes the reflection */
    sx = (UI_RP_BG - 1) / (float)FFMAX(tw, th); /* the same scale both ways: nothing is stretched */
    sy = sx;
    for (j = 0; j < th; j++) {
        const float *row = h + (size_t)j * tw;
        const float *up = j > 0 ? row - tw : row, *down = j < th - 1 ? row + tw : row;
        Uint32 *p = (Uint32 *)(pix + (size_t)j * pitch);
        float swell = 2.0f * sinf(j * 0.035f + (float)t * 0.3f);

        for (i = 0; i < tw; i++) {
            float gx = (row[i < tw - 1 ? i + 1 : i] - row[i > 0 ? i - 1 : i]) * slope;
            float gy = (down[i] - up[i]) * slope;
            int bx = (int)((i + gx * bend + swell) * sx), by = (int)((j + gy * bend) * sy);
            float lit = -(0.55f * gx + 0.75f * gy);
            float glint = FFMAX(lit - 0.35f, 0.0f);
            const Uint8 *c;
            int add, cr, cg, cb;

            bx = bx < 0 ? 0 : bx >= UI_RP_BG ? UI_RP_BG - 1 : bx;
            by = by < 0 ? 0 : by >= UI_RP_BG ? UI_RP_BG - 1 : by;
            c = bg + (by * UI_RP_BG + bx) * 3;
            add = (int)(lit * 42.0f + glint * glint * 100.0f);
            cr = (c[0] + add) * 220 >> 8;       /* held down a little, so white text stays readable */
            cg = (c[1] + add) * 220 >> 8;
            cb = (c[2] + add) * 220 >> 8;
            cr = cr < 0 ? 0 : cr > 255 ? 255 : cr;
            cg = cg < 0 ? 0 : cg > 255 ? 255 : cg;
            cb = cb < 0 ? 0 : cb > 255 ? 255 : cb;
            p[i] = 0xff000000u | (Uint32)cr << 16 | (Uint32)cg << 8 | (Uint32)cb;
        }
    }
    SDL_UnlockTexture(tex);
    }
    SDL_RenderCopy(renderer, tex, NULL, NULL);

    for (i = 0; i < UI_RP_SPARK; i++) {         /* points of light on the water */
        double on = sin(t * (0.2 + 0.3 * ui_fl_rand(i + 1301)) + i * 2.4);

        if (on > 0.0)
            ui_fl_put(FL_DOT, W * ui_fl_rand(i + 1101), H * ui_fl_rand(i + 1201),
                      FFMIN(W, H) * (0.004 + 0.007 * ui_fl_rand(i + 1401)), 0,
                      (SDL_Color){ 240, 255, 225, 255 }, 190 * on * on);
    }
    if (!flower)
        return;
    for (i = 0; i < UI_RP_FLOW; i++) {          /* blossoms: spread over a loose grid, drifting and riding the waves */
        double fx = (i % 2 + 0.15 + 0.7 * ui_fl_rand(i + 1501)) / 2.0;
        double fy = (i / 2 + 0.15 + 0.7 * ui_fl_rand(i + 1601)) / (UI_RP_FLOW / 2.0);
        double x = fx * W + FFMIN(W, H) * 0.012 * sin(t * 0.10 + i);
        double y = fy * H + FFMIN(W, H) * 0.010 * cos(t * 0.08 + i * 1.7);
        int hx = av_clip((int)(x * tw / W), 0, tw - 1), hy = av_clip((int)(y * th / H), 0, th - 1);
        double ride = av_clipd(h[(size_t)hy * tw + hx], -1.5, 1.5);
        float d = (float)(FFMIN(W, H) * (0.028 + 0.018 * ui_fl_rand(i + 1701)) * (1.0 + 0.07 * ride));
        SDL_FRect at = { (float)x - d / 2, (float)(y - ride * 1.5) - d / 2, d, d };

        SDL_RenderCopyExF(renderer, flower, NULL, &at, 360.0 * ui_fl_rand(i + 1801) + 6.0 * sin(t * 0.12 + i),
                          NULL, SDL_FLIP_NONE);
    }
}

'''

a = src.find("/* v110zy: rain on a pond")
b = src.find("/* One frame of the chosen backdrop, W x H.")
edit("calm pond", src[a:b] if 0 <= a < b else "(the v110zy pond)", NEW)

if failed:
    print("FAILED: %d edit(s) did not match; the file was not changed" % failed)
    sys.exit(1)
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("v110zz: %d edits applied to %s" % (done, PATH))
