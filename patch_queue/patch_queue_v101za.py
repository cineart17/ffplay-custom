#!/usr/bin/env python3
# ffplay-custom v101za (on top of v101z):
#   - the speaker's waves are curved arcs with round ends (like the line-icon set); mute = a small round-ended cross
#   - every remaining slanted hand-drawn line (ui_q_line, the file picker's tick marks) gets round ends and a soft edge
#   - the video bar no longer draws a slash across the muted speaker (its own cross is enough)
#   - Playback panel transport row: PiP button as wide as Repeat/Shuffle with a 30 px icon, a bigger speaker, shorter volume bar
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


if "ui_vi_poly" not in src:
    print("[FAILED] v101z is not in this file (no ui_vi_poly): apply patch_queue_v101z.py first")
    sys.exit(1)

# ---------------------------------------------------------------- 1. ui_q_line: round ends, soft edge
edit("ui_q_line soft",
'''/* A line about 2 pixels thick */
static void ui_q_line(int x0, int y0, int x1, int y1)
{
    SDL_RenderDrawLine(renderer, x0, y0, x1, y1);
    SDL_RenderDrawLine(renderer, x0 + 1, y0, x1 + 1, y1);
    SDL_RenderDrawLine(renderer, x0, y0 + 1, x1, y1 + 1);
}
''',
'''static void ui_vi_path(const double *pts, int n, double t, SDL_Color c);     /* v101za: below, with the speaker */

/* A line about 2 pixels thick (v101za: round ends and a soft edge, so a slanted one is not a staircase) */
static void ui_q_line(int x0, int y0, int x1, int y1)
{
    double p[4] = { x0 + 0.7, y0 + 0.7, x1 + 0.7, y1 + 0.7 };
    SDL_BlendMode bm;
    SDL_Color c;

    SDL_GetRenderDrawBlendMode(renderer, &bm);
    SDL_GetRenderDrawColor(renderer, &c.r, &c.g, &c.b, &c.a);
    if (bm != SDL_BLENDMODE_BLEND)                  /* the fade needs the plain blend mode */
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_vi_path(p, 2, 2.0, c);
    if (bm != SDL_BLENDMODE_BLEND)
        SDL_SetRenderDrawBlendMode(renderer, bm);
}
''')

# ---------------------------------------------------------------- 2. the path / arc / stroke helpers
edit("ui_vi_path, ui_vi_arc, ui_vi_stroke",
'''/* v101z: a straight stroke t pixels thick, with soft edges (a thin rectangle through ui_vi_poly) */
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
''',
'''static void ui_vi_vtx(SDL_Vertex *q, double x, double y, SDL_Color c, int a)
{
    q->position.x = (float)x;
    q->position.y = (float)y;
    q->color = c;
    q->color.a = (Uint8)a;
    q->tex_coord.x = q->tex_coord.y = 0.0f;
}

/* v101za: a path (a line, or a curve as a few points), t pixels thick, with round ends and a soft edge: a solid strip that
   stops half a pixel inside the outline, a one pixel fade around it, and a half circle at each end. pts = x, y pairs. */
static void ui_vi_path(const double *pts, int n, double t, SDL_Color c)
{
    enum { MAXP = 24, CAPN = 6 };
    SDL_Vertex v[MAXP * 4 + 2 * (1 + 2 * (CAPN + 1))];
    int idx[(MAXP - 1) * 18 + 2 * CAPN * 9], ni = 0, nv = 0, i, e, j;
    double sx[MAXP], sy[MAXP], nx[MAXP], ny[MAXP], w, h, in, out;

    if (n < 2 || n > MAXP || c.a == 0 || t <= 0)
        return;
    w = t / 2;
    h = FFMIN(0.5, w * 0.7);                    /* half the width of the fade (a hair line keeps a core) */
    in = w - h;
    out = w + h;
    for (i = 0; i + 1 < n; i++) {               /* the direction of every piece */
        double dx = pts[i * 2 + 2] - pts[i * 2], dy = pts[i * 2 + 3] - pts[i * 2 + 1], l = hypot(dx, dy);

        if (l < 1e-6)
            l = 1e-6;
        sx[i] = dx / l;
        sy[i] = dy / l;
    }
    for (i = 0; i < n; i++) {                   /* the normal at every point: the mitre of its two pieces */
        if (i == 0) {
            nx[i] = -sy[0];  ny[i] = sx[0];
        } else if (i == n - 1) {
            nx[i] = -sy[n - 2];  ny[i] = sx[n - 2];
        } else {
            double d = 1.0 + sx[i - 1] * sx[i] + sy[i - 1] * sy[i];

            d = FFMAX(d, 0.5);
            nx[i] = (-sy[i - 1] - sy[i]) / d;
            ny[i] = (sx[i - 1] + sx[i]) / d;
        }
    }
    for (i = 0; i < n; i++) {                   /* four points at each point: left and right, inner (solid) and outer (faded) */
        double px = pts[i * 2], py = pts[i * 2 + 1];

        ui_vi_vtx(&v[nv++], px + nx[i] * in,  py + ny[i] * in,  c, c.a);
        ui_vi_vtx(&v[nv++], px - nx[i] * in,  py - ny[i] * in,  c, c.a);
        ui_vi_vtx(&v[nv++], px + nx[i] * out, py + ny[i] * out, c, 0);
        ui_vi_vtx(&v[nv++], px - nx[i] * out, py - ny[i] * out, c, 0);
    }
    for (i = 0; i + 1 < n; i++) {
        int a = i * 4, b = a + 4;               /* +0 left in, +1 right in, +2 left out, +3 right out */

        idx[ni++] = a;      idx[ni++] = a + 1;  idx[ni++] = b;          /* the strip */
        idx[ni++] = a + 1;  idx[ni++] = b + 1;  idx[ni++] = b;
        idx[ni++] = a;      idx[ni++] = a + 2;  idx[ni++] = b;          /* the fade on the left */
        idx[ni++] = b;      idx[ni++] = a + 2;  idx[ni++] = b + 2;
        idx[ni++] = a + 1;  idx[ni++] = a + 3;  idx[ni++] = b + 1;      /* and on the right */
        idx[ni++] = b + 1;  idx[ni++] = a + 3;  idx[ni++] = b + 3;
    }
    for (e = 0; e < 2; e++) {                   /* the round ends: a half circle swept from the left side round to the right */
        int at = e ? n - 1 : 0, cb = nv;
        double px = pts[at * 2], py = pts[at * 2 + 1];
        double tx = e ? sx[n - 2] : -sx[0], ty = e ? sy[n - 2] : -sy[0];     /* out of the end */
        double cnx = e ? -sy[n - 2] : -sy[0], cny = e ? sx[n - 2] : sx[0];

        ui_vi_vtx(&v[nv++], px, py, c, c.a);
        for (j = 0; j <= CAPN; j++) {
            double an = j * M_PI / CAPN, co = cos(an), si = sin(an);

            ui_vi_vtx(&v[nv++], px + (cnx * co + tx * si) * in, py + (cny * co + ty * si) * in, c, c.a);
        }
        for (j = 0; j <= CAPN; j++) {
            double an = j * M_PI / CAPN, co = cos(an), si = sin(an);

            ui_vi_vtx(&v[nv++], px + (cnx * co + tx * si) * out, py + (cny * co + ty * si) * out, c, 0);
        }
        for (j = 0; j < CAPN; j++) {
            int a = cb + 1 + j, b = a + 1, ao = a + CAPN + 1, bo = b + CAPN + 1;

            idx[ni++] = cb;  idx[ni++] = a;   idx[ni++] = b;
            idx[ni++] = a;   idx[ni++] = ao;  idx[ni++] = b;
            idx[ni++] = b;   idx[ni++] = ao;  idx[ni++] = bo;
        }
    }
    SDL_RenderGeometry(renderer, NULL, v, nv, idx, ni);
}

/* v101z: a straight stroke t pixels thick (v101za: round ends) */
static void ui_vi_stroke(double x0, double y0, double x1, double y1, double t, SDL_Color c)
{
    double p[4] = { x0, y0, x1, y1 };

    ui_vi_path(p, 2, t, c);
}

/* v101za: an arc round (ccx, ccy), radius r, from -half to +half degrees (0 = pointing right), round ends */
static void ui_vi_arc(double ccx, double ccy, double r, double half, double t, SDL_Color c)
{
    double p[48];
    int n = av_clip((int)(half * 2.0 * M_PI / 180.0 * r / 2.0) + 2, 3, 24), i;

    for (i = 0; i < n; i++) {
        double an = (-half + 2.0 * half * i / (n - 1)) * M_PI / 180.0;

        p[i * 2] = ccx + r * cos(an);
        p[i * 2 + 1] = ccy + r * sin(an);
    }
    ui_vi_path(p, n, t, c);
}
''')

# ---------------------------------------------------------------- 3. the waves become arcs, mute becomes a cross
edit("speaker waves as arcs",
'''        for (i = 0; i < 3; i++) {               /* waves 2 and 3 lean over to make the cross */
            double on = av_clipd(p->l * 3.0 - i, 0.25, 1.0), h = (8 - i) * k;
            double x = cx + (3 + i * 3.2) * k, mx = cx + 7.5 * k, s = 3.5 * k;
            double d = i == 2 ? -s : s;
            double x0 = x + (mx - d - x) * m, x1 = x + (mx + d - x) * m;
            SDL_Color w = c;

            w.a = a * (on * (1 - m) + (i ? m : 0));
            ui_vi_stroke(x0, cy - h + (h - s) * m, x1, cy + h - (h - s) * m, 1.8 * k, w);
        }
''',
'''        for (i = 0; i < 3; i++) {               /* v101za: three curved waves that fade in with the level ... */
            double on = av_clipd(p->l * 3.0 - i, 0.25, 1.0);
            SDL_Color w = c;

            w.a = (Uint8)(a * on * (1 - m));
            if (w.a)
                ui_vi_arc(cx - 2.5 * k, cy, (5.5 + 3.5 * i) * k, 42.0, 1.8 * k, w);
        }
        if (m > 0.01) {                         /* ... and give way to a small cross at silence */
            double s = (2.6 + 1.0 * m) * k, mx = cx + 6.5 * k;
            SDL_Color w = c;

            w.a = (Uint8)(a * m);
            ui_vi_stroke(mx - s, cy - s, mx + s, cy + s, 1.9 * k, w);
            ui_vi_stroke(mx - s, cy + s, mx + s, cy - s, 1.9 * k, w);
        }
''')

# ---------------------------------------------------------------- 4. no slash across the muted speaker in the video bar
edit("video bar: no slash on the muted speaker",
'''            ui_vol_anim(c - 2, cy, 0.9, is->muted ? 0 : is->audio_volume / 128.0, a);
            if (is->muted) {                    /* a slash through it */
                SDL_SetRenderDrawColor(renderer, 235, 235, 235, a);
                ui_q_line(c - 8, cy + 8, c + 8, cy - 8);
                ui_q_line(c - 8, cy + 9, c + 8, cy - 7);
            }
            break;
''',
'''            ui_vol_anim(c - 2, cy, 0.9, is->muted ? 0 : is->audio_volume / 128.0, a);       /* v101za: muted = its own cross, no extra slash */
            break;
''')

# ---------------------------------------------------------------- 5. the file picker's tick marks
edit("picker tick (grid tiles)",
'''                    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 255);
                    SDL_RenderDrawLine(renderer, b.x + 4, b.y + 9, b.x + 7, b.y + 13);
                    SDL_RenderDrawLine(renderer, b.x + 7, b.y + 13, b.x + 14, b.y + 5);
''',
'''                    {                           /* v101za: a soft tick */
                        double tk[6] = { b.x + 4.5, b.y + 10.0, b.x + 7.5, b.y + 14.0, b.x + 14.5, b.y + 6.0 };
                        SDL_Color wc = { 255, 255, 255, 255 };

                        ui_vi_path(tk, 3, 2.0, wc);
                    }
''')
edit("picker tick (rows)",
'''                SDL_SetRenderDrawColor(renderer, 255, 255, 255, 255);
                SDL_RenderDrawLine(renderer, b.x + 4, b.y + 9, b.x + 7, b.y + 13);
                SDL_RenderDrawLine(renderer, b.x + 7, b.y + 13, b.x + 14, b.y + 5);
                SDL_RenderDrawLine(renderer, b.x + 4, b.y + 10, b.x + 7, b.y + 14);
                SDL_RenderDrawLine(renderer, b.x + 7, b.y + 14, b.x + 14, b.y + 6);
''',
'''                {                               /* v101za: a soft tick */
                    double tk[6] = { b.x + 4.5, b.y + 10.0, b.x + 7.5, b.y + 14.0, b.x + 14.5, b.y + 6.0 };
                    SDL_Color wc = { 255, 255, 255, 255 };

                    ui_vi_path(tk, 3, 2.0, wc);
                }
''')

# ---------------------------------------------------------------- 6. the Playback panel transport row
edit("transport geometry",
'''    spk->x = shu->x + 54 + 38;                  /* v96: the PiP button sits between Shuffle and the speaker */
    spk->y = cy - 15;
    spk->w = 30;
    spk->h = 30;
    bar->x = spk->x + spk->w + 8;
    bar->w = FFMAX(r->x + r->w - 20 - bar->x, 40);
''',
'''    spk->x = shu->x + 54 + 54;                  /* v96: the PiP button sits between Shuffle and the speaker (v101za: as wide as they are) */
    spk->y = cy - 15;
    spk->w = 38;
    spk->h = 30;
    bar->x = spk->x + spk->w + 4;
    bar->w = av_clip(r->x + r->w - 20 - bar->x, 40, 96);       /* v101za: not the whole rest of the row: room for more buttons */
''')
edit("PiP button rect",
'''    q.x = shu.x + 54;
    q.y = spk.y;
    q.w = 30;
    q.h = 30;
    return q;
''',
'''    q.x = shu.x + 54;
    q.y = spk.y;
    q.w = 46;
    q.h = 30;
    return q;
''')
edit("PiP button drawing",
'''        hot = can && ui_pf_in(&pp, mx, my);
        if (hot) {
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 28);
            ui_pill(&pp);
        }
        if (lit)
            ui_icon(UI_IC_PIP, pp.x + 6, cy, 18, vr, vg, vb, 255);
        else
            ui_icon(UI_IC_PIP, pp.x + 6, cy, 18, 245, 245, 245, can ? (hot ? 255 : 210) : 90);
''',
'''        hot = can && ui_pf_in(&pp, mx, my);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, can ? (hot ? 46 : 22) : 12);        /* v101za: the same chip as Repeat and Shuffle */
        ui_pill(&pp);
        if (lit)
            ui_icon(UI_IC_PIP, pp.x + (pp.w - 30) / 2, cy, 30, vr, vg, vb, 255);
        else
            ui_icon(UI_IC_PIP, pp.x + (pp.w - 30) / 2, cy, 30, 245, 245, 245, can ? (hot ? 255 : 210) : 90);
''')
edit("transport speaker size",
'''    ui_vol_anim(spk.x + 14, cy, 0.9, is && !is->muted ? is->audio_volume / 128.0 : 0, is ? (hot ? 255 : 210) : 90);''',
'''    ui_vol_anim(spk.x + 17, cy, 1.2, is && !is->muted ? is->audio_volume / 128.0 : 0, is ? (hot ? 255 : 210) : 90);       /* v101za: as big as Repeat and Shuffle */''')

open(path, "w", encoding="utf-8").write(src)
print(f"{count} edit(s) applied to {path}")
