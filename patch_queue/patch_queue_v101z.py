#!/usr/bin/env python3
# ffplay-custom v101z: the animated speaker icon (ui_vol_anim) gets smooth edges.
# Run from ~/build/ffmpeg-6.1.1 (patches fftools/ffplay.c), or pass the path of ffplay.c as the first argument.
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(path, encoding="utf-8").read()
count = 0


def edit(name, old, new):
    global src, count
    if new in src:
        print(f"[already there] {name}")
        return
    if src.count(old) != 1:
        print(f"[FAILED] {name}: anchor found {src.count(old)} times (expected 1)")
        sys.exit(1)
    src = src.replace(old, new)
    count += 1
    print(f"[ok] {name}")


OLD_STROKE = '''static void ui_vi_stroke(double x0, double y0, double x1, double y1, double t, SDL_Color c)
{
    double dx = x1 - x0, dy = y1 - y0, l = hypot(dx, dy), nx, ny;
    int idx[6] = { 0, 1, 2, 2, 1, 3 };

    if (l <= 0)
        return;
    nx = -dy / l * t / 2;
    ny = dx / l * t / 2;
    {
        SDL_Vertex v[4] = { { { x0 + nx, y0 + ny }, c }, { { x0 - nx, y0 - ny }, c },
                            { { x1 + nx, y1 + ny }, c }, { { x1 - nx, y1 - ny }, c } };
        SDL_RenderGeometry(renderer, NULL, v, 4, idx, 6);
    }
}
'''

NEW_STROKE = '''/* v101z: a filled polygon with a soft edge, the same fringe as ui_aa_round: a solid middle that stops half a pixel inside
   the outline and a one pixel ring that fades to nothing (half in, half out), so slanted edges are not a staircase.
   pts = x, y pairs of the outline (3 to 8 points, either winding, a notch is fine); h = half the width of the fade. */
static void ui_vi_poly(const double *pts, int n, SDL_Color c, double h)
{
    SDL_Vertex v[16];
    double nx[8], ny[8], ex[8], ey[8], area = 0.0, sg;
    int idx[(8 - 2) * 3 + 8 * 6], ni = 0, ord[8], left = n, i, j, guard = 0;

    if (n < 3 || n > 8 || c.a == 0)
        return;
    for (i = 0; i < n; i++) {                   /* the winding, and the outward normal of every edge */
        j = (i + 1) % n;
        area += pts[i * 2] * pts[j * 2 + 1] - pts[j * 2] * pts[i * 2 + 1];
    }
    sg = area >= 0 ? 1.0 : -1.0;
    for (i = 0; i < n; i++) {
        double dx, dy, l;

        j = (i + 1) % n;
        dx = pts[j * 2] - pts[i * 2];
        dy = pts[j * 2 + 1] - pts[i * 2 + 1];
        l = hypot(dx, dy);
        if (l < 1e-6)
            l = 1e-6;
        ex[i] = sg * dy / l;
        ey[i] = -sg * dx / l;
    }
    for (i = 0; i < n; i++) {                   /* each corner moves along the mitre of its two edges */
        int p = (i + n - 1) % n;
        double mx = ex[p] + ex[i], my = ey[p] + ey[i], d = 1.0 + ex[p] * ex[i] + ey[p] * ey[i];

        d = FFMAX(d, 0.35);                     /* a very sharp corner does not shoot out */
        nx[i] = mx / d;
        ny[i] = my / d;
    }
    for (i = 0; i < n; i++) {                   /* v[0 .. n-1] = inner outline, v[n .. 2n-1] = outer outline */
        int k;

        for (k = 0; k < 2; k++) {
            SDL_Vertex *q = &v[k * n + i];

            q->position.x = (float)(pts[i * 2] + (k ? h : -h) * nx[i]);
            q->position.y = (float)(pts[i * 2 + 1] + (k ? h : -h) * ny[i]);
            q->color = c;
            if (k)
                q->color.a = 0;
            q->tex_coord.x = q->tex_coord.y = 0.0f;
        }
    }
    for (i = 0; i < n; i++)
        ord[i] = i;
    while (left > 3 && guard++ < 32) {          /* the middle: ear clipping (it is a handful of points) */
        int e, found = -1;

        for (e = 0; e < left && found < 0; e++) {
            int a = ord[(e + left - 1) % left], b = ord[e], d = ord[(e + 1) % left], t, ok = 1;
            double cr = ((v[b].position.x - v[a].position.x) * (v[d].position.y - v[b].position.y) -
                         (v[b].position.y - v[a].position.y) * (v[d].position.x - v[b].position.x)) * sg;

            if (cr <= 0)
                continue;                       /* a notch, not an ear */
            for (t = 0; t < left && ok; t++) {
                int o = ord[t];
                double s1, s2, s3;

                if (o == a || o == b || o == d)
                    continue;
                s1 = ((v[b].position.x - v[a].position.x) * (v[o].position.y - v[a].position.y) -
                      (v[b].position.y - v[a].position.y) * (v[o].position.x - v[a].position.x)) * sg;
                s2 = ((v[d].position.x - v[b].position.x) * (v[o].position.y - v[b].position.y) -
                      (v[d].position.y - v[b].position.y) * (v[o].position.x - v[b].position.x)) * sg;
                s3 = ((v[a].position.x - v[d].position.x) * (v[o].position.y - v[d].position.y) -
                      (v[a].position.y - v[d].position.y) * (v[o].position.x - v[d].position.x)) * sg;
                if (s1 >= 0 && s2 >= 0 && s3 >= 0)
                    ok = 0;                     /* another corner lies inside this triangle */
            }
            if (ok)
                found = e;
        }
        if (found < 0)
            found = 0;
        idx[ni++] = ord[(found + left - 1) % left];
        idx[ni++] = ord[found];
        idx[ni++] = ord[(found + 1) % left];
        for (i = found; i + 1 < left; i++)
            ord[i] = ord[i + 1];
        left--;
    }
    idx[ni++] = ord[0];
    idx[ni++] = ord[1];
    idx[ni++] = ord[2];
    for (i = 0; i < n; i++) {                   /* the fade: a strip between the two outlines */
        int a = i, b = (i + 1) % n;

        idx[ni++] = a;  idx[ni++] = a + n;  idx[ni++] = b;
        idx[ni++] = b;  idx[ni++] = a + n;  idx[ni++] = b + n;
    }
    SDL_RenderGeometry(renderer, NULL, v, 2 * n, idx, ni);
}

/* v101z: a straight stroke t pixels thick, with soft edges (a thin rectangle through ui_vi_poly) */
static void ui_vi_stroke(double x0, double y0, double x1, double y1, double t, SDL_Color c)
{
    double dx = x1 - x0, dy = y1 - y0, l = hypot(dx, dy), nx, ny, p[8];

    if (l <= 0 || t <= 0)
        return;
    nx = -dy / l * t / 2;
    ny = dx / l * t / 2;
    p[0] = x0 + nx;  p[1] = y0 + ny;
    p[2] = x1 + nx;  p[3] = y1 + ny;
    p[4] = x1 - nx;  p[5] = y1 - ny;
    p[6] = x0 - nx;  p[7] = y0 - ny;
    ui_vi_poly(p, 4, c, FFMIN(0.5, t * 0.45));  /* a very thin stroke gets a narrower fade so it keeps a core */
}
'''

edit("speaker: soft polygon + soft stroke", OLD_STROKE, NEW_STROKE)

OLD_BODY = '''        SDL_Vertex v[3] = { { { cx - 7 * k, cy }, c }, { { cx, cy - 9 * k }, c }, { { cx, cy + 9 * k }, c } };

        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        ui_vi_stroke(cx - 9 * k, cy, cx - 3 * k, cy, 8 * k, c);
        SDL_RenderGeometry(renderer, NULL, v, 3, NULL, 0);
'''

NEW_BODY = '''        /* v101z: the stem and the cone are one outline (the cone's slanted edges leave the stem at x = -3.89 k), drawn with a
           soft edge in one go: no seam where they met and no staircase on the slants */
        double sp[12] = { cx - 9 * k, cy - 4 * k,  cx - 3.89 * k, cy - 4 * k,  cx, cy - 9 * k,
                          cx, cy + 9 * k,  cx - 3.89 * k, cy + 4 * k,  cx - 9 * k, cy + 4 * k };

        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        ui_vi_poly(sp, 6, c, 0.5);
'''

edit("speaker: body drawn as one soft outline", OLD_BODY, NEW_BODY)

open(path, "w", encoding="utf-8").write(src)
print(f"{count} edit(s) applied to {path}")
