#!/usr/bin/env python3
# v110zy: the volume strip stays open on a large music screen, and Ripples is now a rain-on-a-pond scene.
# Run in ~/build/ffmpeg-6.1.1 on the v110zx source. All edits go in together, or none do.
import sys

PATH = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
if "v110zy" in src:
    print("v110zy is already in the source, nothing changed")
    sys.exit(0)
if "v110zx" not in src:
    print("FAILED: apply v110zx first")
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


# ---- the volume strip stays open when there is room ----
edit("strip flag",
     "        int vl_x, cur_len, strip_end, sa, few, room;\n",
     "        int vl_x, cur_len, strip_end, sa, few, room, stay;      /* v110zy: stay = the volume bar is kept open */\n")

edit("strip stays",
'''        want = room >= 24 && few < 2 && (ui_ms_tile ? ui_tg_over && (hov || ui_ms_drag == 2) : now < vol_until);
''',
'''        /* v110zy: a large window keeps the bar open. It is shortened to stop before shuffle, which stays visible */
        stay = 0;
        if (!ui_ms_tile && !few && W >= 800 && H >= 600) {
            int fit = FFMIN((int)(shuf_x - 14 * k) - vl_x - 16, ui_ms_vw);

            if (fit >= 40) {
                ui_ms_vw = fit;
                stay = 1;
            }
        }
        want = stay || (room >= 24 && few < 2 && (ui_ms_tile ? ui_tg_over && (hov || ui_ms_drag == 2) : now < vol_until));
''')

edit("no redraw while it just stays",
'''        ui_ms_anim = want > 0 || ui_ms_u > 0;
''',
'''        ui_ms_anim = stay ? ui_ms_u < 1.0 : want > 0 || ui_ms_u > 0;    /* v110zy: redraw only while it moves */
''')

# ---- the pond ----
NEW = r'''/* v110zy: rain on a pond, seen from above. Many small drops send out tight rings; their heights are added up pixel by
   pixel. The slope of the water bends a painted reflection of leaves and sky and catches the light. White blossoms float
   on top and ride the waves. */
#define UI_RP_N     34              /* drops alive at once */
#define UI_RP_LIFE  6.0             /* seconds each one lasts */
#define UI_RP_W     960             /* widest the water is worked out */
#define UI_RP_R     256             /* longest radius, in water pixels */
#define UI_RP_BG    768             /* the painted reflection, square */
#define UI_RP_FLOW  18              /* blossoms */
#define UI_RP_SPARK 70              /* points of light */
#define UI_RP_FL_PX 96              /* the blossom picture */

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

static void ui_rp_paint(Uint8 *bg)      /* the reflection: deep water, leaf crowns, gaps of sky. Painted once */
{
    int x, y;

    for (y = 0; y < UI_RP_BG; y++)
        for (x = 0; x < UI_RP_BG; x++) {
            float u = x / (float)UI_RP_BG, v = y / (float)UI_RP_BG;
            float wx = u + 0.10f * ui_rp_fbm(u * 6, v * 6, 40), wy = v + 0.10f * ui_rp_fbm(u * 6, v * 6, 50);
            float crown = ui_rp_fbm(wx * 7.5f, wy * 7.5f, 1), leaf = ui_rp_fbm(wx * 46, wy * 46, 9);
            float sky = ui_rp_fbm(wx * 3.0f, wy * 3.0f, 23);
            float c[3] = { 42, 96, 66 };
            Uint8 *p = bg + (y * UI_RP_BG + x) * 3;

            ui_rp_mix(c, 92, 142, 108, ui_rp_step(0.30f, 0.66f, sky));
            ui_rp_mix(c, 176, 204, 172, ui_rp_step(0.56f, 0.76f, sky) * 0.9f);
            ui_rp_mix(c, 14, 36, 18, ui_rp_step(0.44f, 0.58f, crown) * 0.92f);             /* leaves in shade */
            ui_rp_mix(c, 120, 158, 52, ui_rp_step(0.42f, 0.60f, crown) * ui_rp_step(0.42f, 0.62f, leaf));
            ui_rp_mix(c, 206, 218, 104, ui_rp_step(0.48f, 0.66f, crown) * ui_rp_step(0.58f, 0.74f, leaf));
            p[0] = (Uint8)c[0];
            p[1] = (Uint8)c[1];
            p[2] = (Uint8)c[2];
        }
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
    static Uint8 *bg;
    static int tw, th;
    int nw = FFMIN(W, UI_RP_W), nh = FFMAX((int)((double)H * nw / FFMAX(W, 1)), 2), pitch, i, j, k, r;
    float m, wl, slope, bend, sx, sy;
    Uint8 *pix;

    if (nw < 2)
        return;
    if (!bg) {
        bg = av_malloc(UI_RP_BG * UI_RP_BG * 3);
        if (!bg)
            return;
        ui_rp_paint(bg);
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
        if (tex)
            SDL_SetTextureScaleMode(tex, SDL_ScaleModeLinear);
    }
    if (!flower)
        flower = ui_rp_blossom();
    if (!tex || !h)
        return;
    m = (float)FFMIN(tw, th);
    wl = FFMAX(m * 0.022f, 6.0f);
    memset(h, 0, (size_t)tw * th * sizeof(*h));

    for (k = 0; k < UI_RP_N; k++) {
        double at = t + UI_RP_LIFE * k / UI_RP_N;
        int round = (int)(at / UI_RP_LIFE), seed = round * UI_RP_N + k;
        double age = at - round * UI_RP_LIFE;
        float cx = (float)(tw * ui_fl_rand(seed * 7 + 13)), cy = (float)(th * ui_fl_rand(seed * 11 + 517));
        float reach = (float)FFMIN(m * (0.11 + 0.13 * ui_fl_rand(seed * 5 + 3)), UI_RP_R - 2);
        float front = (float)FFMIN(age * m * 0.085, reach), phase = (float)(age * 6.2831853 * 1.6);
        float amp = (float)(ui_rp_step(0.0f, 0.35f, (float)age) * ui_rp_step(0.0f, 4.0f, (float)(UI_RP_LIFE - age)) *
                            (0.75 + 0.55 * lvl));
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
        float swell = 3.0f * sinf(j * 0.045f + (float)t * 0.9f);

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
            add = (int)(lit * 40.0f + glint * glint * 130.0f);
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
    SDL_RenderCopy(renderer, tex, NULL, NULL);

    for (i = 0; i < UI_RP_SPARK; i++) {         /* points of light on the water */
        double on = sin(t * (0.6 + ui_fl_rand(i + 1301)) + i * 2.4);

        if (on > 0.0)
            ui_fl_put(FL_DOT, W * ui_fl_rand(i + 1101), H * ui_fl_rand(i + 1201),
                      FFMIN(W, H) * (0.004 + 0.007 * ui_fl_rand(i + 1401)), 0,
                      (SDL_Color){ 240, 255, 225, 255 }, 190 * on * on);
    }
    if (!flower)
        return;
    for (i = 0; i < UI_RP_FLOW; i++) {          /* blossoms: spread over a loose grid, drifting and riding the waves */
        double fx = (i % 3 + 0.15 + 0.7 * ui_fl_rand(i + 1501)) / 3.0;
        double fy = (i / 3 + 0.15 + 0.7 * ui_fl_rand(i + 1601)) / (UI_RP_FLOW / 3.0);
        double x = fx * W + FFMIN(W, H) * 0.012 * sin(t * 0.23 + i);
        double y = fy * H + FFMIN(W, H) * 0.010 * cos(t * 0.19 + i * 1.7);
        int hx = av_clip((int)(x * tw / W), 0, tw - 1), hy = av_clip((int)(y * th / H), 0, th - 1);
        double ride = av_clipd(h[(size_t)hy * tw + hx], -1.5, 1.5);
        float d = (float)(FFMIN(W, H) * (0.028 + 0.018 * ui_fl_rand(i + 1701)) * (1.0 + 0.07 * ride));
        SDL_FRect at = { (float)x - d / 2, (float)(y - ride * 1.5) - d / 2, d, d };

        SDL_RenderCopyExF(renderer, flower, NULL, &at, 360.0 * ui_fl_rand(i + 1801) + 6.0 * sin(t * 0.3 + i),
                          NULL, SDL_FLIP_NONE);
    }
}

'''

a = src.find("/* v103m: Ripples on water, seen from straight above.")
b = src.find("/* One frame of the chosen backdrop, W x H.")
edit("pond", src[a:b] if 0 <= a < b else "(the old ripples code)", NEW)

edit("call", "ui_fl_ripples(W, H, clock, pale, deep, lvl);", "ui_fl_ripples(W, H, clock, lvl);                /* v110zy */")

if failed:
    print("FAILED: %d edit(s) did not match; the file was not changed" % failed)
    sys.exit(1)
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("v110zy: %d edits applied to %s" % (done, PATH))
