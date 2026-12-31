#!/usr/bin/env python3
"""v111g: squircle corners (the curve eases into the straight edge) wherever something is rounded.
Run inside ~/build/ffmpeg-6.1.1. Needs v111f. Writes only if every edit matches exactly once."""
import sys
from pathlib import Path

path = Path("fftools/ffplay.c")
src = path.read_text(encoding="utf-8", errors="surrogateescape")
if "UI_ROUND_MIN" not in src or "UI_SQ_N" in src:
    sys.exit("This needs v111f applied, and v111g not yet. Nothing written.")

def edit(old, new):
    global src
    if src.count(old) != 1:
        sys.exit(f"FAILED: expected once, found {src.count(old)}: {old[:70]!r}. Nothing written.")
    src = src.replace(old, new)

def edit_in(func, old, new):
    """replace old once inside the function that starts with the line 'func'"""
    global src
    if src.count(func) != 1:
        sys.exit(f"FAILED: function not found once: {func[:60]!r}. Nothing written.")
    a = src.index(func)
    b = src.index("\n}\n", a)
    body = src[a:b]
    if body.count(old) != 1:
        sys.exit(f"FAILED: in {func[:40]!r} expected once, found {body.count(old)}: {old[:60]!r}. Nothing written.")
    src = src[:a] + body.replace(old, new) + src[b:]

# ----- the shape itself, in one place -----
edit('''static int     cfg_tv_size = 2;''', '''/* v111g: squircle corners. A corner follows |x|^N + |y|^N = R^N instead of a circle (N = 2), and starts earlier. */
#define UI_SQ_N    4.0                          /* 2 = round, 4 = squircle, higher = boxier */
#define UI_SQ_GROW 1.7                          /* how much further along the edges the curve starts */
static double ui_sq_r(double r, double w, double h)     /* the curve's size, never past the middle */
{
    return FFMAX(FFMIN(r * UI_SQ_GROW, FFMIN(w, h) / 2.0), 0.0);
}
static double ui_sq_c(double c)                 /* a circle's cos or sin, turned into the squircle's */
{
    return copysign(pow(fabs(c), 2.0 / UI_SQ_N), c);
}
static double ui_sq_inset(double e, double r)   /* how far in the edge is, e pixels from the top or bottom */
{
    if (e >= r || r <= 0.0)
        return 0.0;
    return r - r * pow(1.0 - pow((r - e) / r, UI_SQ_N), 1.0 / UI_SQ_N);
}
static int     cfg_tv_size = 2;''')

# ----- soft-edged fills (menus, panels, cards, pills, sliders, tab headers, search boxes) -----
edit_in('''static int ui_aa_round(const SDL_Rect *t, double rad, double pw)
{''', '''enum { SEG = 12 };''', '''enum { SEG = 22 };''')
edit_in('''static int ui_aa_round(const SDL_Rect *t, double rad, double pw)
{''', '''rad = FFMIN(rad, FFMIN(t->w, t->h) / 2.0);''', '''rad = ui_sq_r(rad, t->w, t->h);             /* v111g */
    (void)pw;''')
edit_in('''static int ui_aa_round(const SDL_Rect *t, double rad, double pw)
{''', '''double u = pow(cos(ph), 2.0 / pw), w = pow(sin(ph), 2.0 / pw);''', '''double u = ui_sq_c(cos(ph)), w = ui_sq_c(sin(ph));''')

# the plain fallbacks (tiny shapes, other blend modes)
edit_in('''static int ui_rr_inset(int row, int h, int r)
{''', '''return (int)(r - r * cbrt(1.0 - pow(dy / r, 3.0)) + 0.5);''', '''return (int)(ui_sq_inset(r - dy, r) + 0.5);''')
edit_in('''static void ui_rr_fill(const SDL_Rect *t, int r)
{''', '''ui_rr_inset(row, t->h, r);''', '''ui_rr_inset(row, t->h, (int)ui_sq_r(r, t->w, t->h));''')
edit_in('''static void ui_pill(const SDL_Rect *t)
{''', '''int inset = e < rad ? (int)(rad - sqrt(rad * rad - (rad - e) * (rad - e)) + 0.5) : 0;''', '''int inset = (int)(ui_sq_inset(e, ui_sq_r(rad, t->w, t->h)) + 0.5);''')

# ----- outlines -----
edit_in('''static void ui_rr_line(const SDL_Rect *t, int r, int a)
{''', '''enum { SEG = 16,''', '''enum { SEG = 24,''')
edit_in('''static void ui_rr_line(const SDL_Rect *t, int r, int a)
{''', '''r = FFMIN(r, FFMIN(t->w, t->h) / 2);''', '''r = (int)ui_sq_r(r, t->w, t->h);''')
edit_in('''static void ui_rr_line(const SDL_Rect *t, int r, int a)
{''', '''p->position.x = cx + (float)(rr * cos(ang));
                p->position.y = cy + (float)(rr * sin(ang));''', '''p->position.x = cx + (float)(rr * ui_sq_c(cos(ang)));
                p->position.y = cy + (float)(rr * ui_sq_c(sin(ang)));''')

# ----- the frosted glass and its grain -----
LIQ = '''static void ui_liquid(const SDL_Rect *t, int r, int tr, int tg, int tb, int ta, int shadow)
{'''
edit_in(LIQ, '''double rk = FFMAX(r - d, 0.5);''', '''double rk = FFMAX(ui_sq_r(r, t->w, t->h) - d, 0.5);''')
edit_in(LIQ, '''q[0] = cx + rk * q[2];
                q[1] = cy + rk * q[3];''', '''q[0] = cx + rk * ui_sq_c(q[2]);
                q[1] = cy + rk * ui_sq_c(q[3]);''')
edit_in('''static void ui_grain(const SDL_Rect *t, int r)
{''', '''    /* three rectangles that stay inside the rounded corners */''', '''    r = (int)ui_sq_r(r, t->w, t->h);            /* v111g */
    /* three rectangles that stay inside the rounded corners */''')

# ----- tiles, covers and the artwork -----
edit_in('''static void ui_flow_quad_rpx(SDL_Texture *tex, const SDL_Rect *t, int al, int md, double tilt, int rr)
{''', '''double pe = ui_quad_sq ? 2.0 / 3.0 : 1.0;''', '''double pe = 2.0 / UI_SQ_N;                      /* v111g: every tile, the artwork included */''')
edit_in('''static void ui_flow_quad_rpx(SDL_Texture *tex, const SDL_Rect *t, int al, int md, double tilt, int rr)
{''', '''rr = av_clip(rr, 0, FFMIN(t->w, t->h) / 2);''', '''(void)ui_quad_sq;
    rr = (int)ui_sq_r(rr, t->w, t->h);''')
edit_in('''static void ui_tile_ring(const SDL_Rect *t, int rr, int th)
{''', '''rr = av_clip(rr, 0, FFMIN(t->w, t->h) / 2);''', '''rr = (int)ui_sq_r(rr, t->w, t->h);''')
edit_in('''static void ui_tile_ring(const SDL_Rect *t, int rr, int th)
{''', '''int io = e < rr ? (int)(rr - sqrt((double)rr * rr - (rr - e) * (rr - e)) + 0.5) : 0, ii = th;''', '''int io = (int)(ui_sq_inset(e, rr) + 0.5), ii = th;''')
edit_in('''static void ui_tile_ring(const SDL_Rect *t, int rr, int th)
{''', '''ii = th + (int)((rr - th) - sqrt((double)(rr - th) * (rr - th) - ((rr - th) - (e - th)) * ((rr - th) - (e - th))) + 0.5);''', '''ii = th + (int)(ui_sq_inset(e - th, rr - th) + 0.5);''')
edit_in('''static void ui_cov_bake(uint8_t *out, int sz)
{''', '''int rr = sz / 11, x, y, k;''', '''int rr = (int)ui_sq_r(sz / 11, sz, sz), x, y, k;''')
edit_in('''static void ui_cov_bake(uint8_t *out, int sz)
{''', '''rr - sqrt(dxx * dxx + dyy * dyy) + 0.5''', '''rr - pow(pow(dxx, UI_SQ_N) + pow(dyy, UI_SQ_N), 1.0 / UI_SQ_N) + 0.5''')
# the drawn music-note tile
edit('''if ((x < rr || x >= S - rr) && (y < rr || y >= S - rr)) {                   /* the rounded corners */
                double kx = x < rr ? rr : S - rr, ky = y < rr ? rr : S - rr;

                corner = av_clipd(rr - hypot(fx - kx, fy - ky) + 0.5, 0.0, 1.0);''', '''double sq = ui_sq_r(rr, S, S);
            if ((x < sq || x >= S - sq) && (y < sq || y >= S - sq)) {                   /* the rounded corners */
                double kx = x < sq ? sq : S - sq, ky = y < sq ? sq : S - sq;

                corner = av_clipd(sq - pow(pow(fabs(fx - kx), UI_SQ_N) + pow(fabs(fy - ky), UI_SQ_N), 1.0 / UI_SQ_N) + 0.5, 0.0, 1.0);''')
# the subtitle preview's picture
edit('''    for (k = 0; k < 4; k++) {                   /* a rounded rectangle as a fan from its middle */''', '''    rad = (int)ui_sq_r(rad, r->w, r->h);        /* v111g */
    for (k = 0; k < 4; k++) {                   /* a rounded rectangle as a fan from its middle */''')
edit('''v[++nv].position.x = cx + rad * cos(a);
            v[nv].position.y = cy + rad * sin(a);''', '''v[++nv].position.x = cx + rad * ui_sq_c(cos(a));
            v[nv].position.y = cy + rad * ui_sq_c(sin(a));''')

path.write_text(src, encoding="utf-8", errors="surrogateescape")
print("v111g applied")
