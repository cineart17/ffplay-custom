#!/usr/bin/env python3
# v101u: (1) the album artwork's corners get the same curve as the frame's (the frame is a squircle, the artwork was
# a plain circle arc, which looks much rounder at the same radius); (2) the spinning disc is drawn with smooth edges
# (many more segments and a thin soft edge on every ring) so the rings no longer look stepped.
# Run from ~/build/ffmpeg-6.1.1, on top of v101t.
import sys

P = "fftools/ffplay.c"
s = open(P, encoding="utf-8", errors="surrogateescape").read()

if "v101u: the disc with soft edges" in s:
    sys.exit("Already applied")


def sub(old, new, label):
    """Replace one exact piece of text (must occur exactly once)."""
    global s
    if s.count(old) != 1:
        sys.exit("FAILED (%s): anchor found %d times (is v101t applied?), nothing written" % (label, s.count(old)))
    s = s.replace(old, new)
    print("ok:", label)


# ---------- 1. the artwork's corner curve = the frame's (a squircle) ----------
sub("static void ui_flow_quad_rpx(SDL_Texture *tex, const SDL_Rect *t, int al, int md, double tilt, int rr)\n{\n    enum { NA = 14, NSTR = 4, NC = NA * 2 + NSTR };",
    "static int ui_quad_sq;                          /* v101u: 1 = corners with the frame's squircle curve instead of a circle arc */\n\n"
    "static void ui_flow_quad_rpx(SDL_Texture *tex, const SDL_Rect *t, int al, int md, double tilt, int rr)\n{\n    enum { NA = 22, NSTR = 4, NC = NA * 2 + NSTR };",
    "squircle flag, more corner steps")

sub("    SDL_Color c;\n\n    rr = av_clip(rr, 0, FFMIN(t->w, t->h) / 2);       /* v47",
    "    SDL_Color c;\n    double pe = ui_quad_sq ? 2.0 / 3.0 : 1.0;       /* v101u: the frame's corner is a^3 + b^3 = r^3, a circle is 1.0 */\n\n    rr = av_clip(rr, 0, FFMIN(t->w, t->h) / 2);       /* v47",
    "curve exponent")

sub("            x = rr * (1.0 - cos(th));\n            inset = rr * (1.0 - sin(th));\n",
    "            x = rr * (1.0 - pow(fabs(cos(th)), pe));\n            inset = rr * (1.0 - pow(fabs(sin(th)), pe));\n",
    "left corner")

sub("            x = t->w - rr + rr * sin(th);\n            inset = rr * (1.0 - cos(th));\n",
    "            x = t->w - rr + rr * pow(fabs(sin(th)), pe);\n            inset = rr * (1.0 - pow(fabs(cos(th)), pe));\n",
    "right corner")

sub("    ui_flow_quad_rpx(tex, t, al, md, tilt, (int)(av_clip(rr, 0, FFMIN(t->w, t->h) / 2) * ui_round_k() + 0.5));      /* v46 */\n}\n",
    "    ui_flow_quad_rpx(tex, t, al, md, tilt, (int)(av_clip(rr, 0, FFMIN(t->w, t->h) / 2) * ui_round_k() + 0.5));      /* v46 */\n}\n\n"
    "/* v101u: the same, with the corner curve of the frames and panels (ui_rr_fill), for the album artwork on the music screen */\n"
    "static void ui_flow_quad_sq(SDL_Texture *tex, const SDL_Rect *t, int al, int md, double tilt, int rr)\n{\n"
    "    ui_quad_sq = 1;\n    ui_flow_quad_round(tex, t, al, md, tilt, rr);\n    ui_quad_sq = 0;\n}\n",
    "squircle helper")

sub("                    ui_flow_quad_round(cov, &c2, (int)(255 * ge), 255, 0.0, rad);\n",
    "                    ui_flow_quad_sq(cov, &c2, (int)(255 * ge), 255, 0.0, rad);   /* v101u: the frame's curve */\n",
    "artwork curve, music screen")

sub("                ui_flow_quad_round(cov, &ab, aa, 255, 0.0, rad);\n",
    "                ui_flow_quad_sq(cov, &ab, aa, 255, 0.0, rad);   /* v101u: the frame's curve */\n",
    "artwork curve, other view")

# ---------- 2. the spinning disc with smooth edges ----------
old_start = "/* The spinning disc: solid, in a color from the cover, with a few grooves, light turning across it, and a big label that\n"
old_end = "        ui_fan(cx, cy, r * lab, 0, two_pi, 40, cfg_bar_r, cfg_bar_g, cfg_bar_b, a);\n    }\n}\n"
if s.count(old_start) != 1 or s.count(old_end) != 1:
    sys.exit("FAILED (spinning disc): anchors not found exactly once (is v101t applied?), nothing written")
a_ = s.index(old_start)
b_ = s.index(old_end, a_) + len(old_end)

NEW = r'''/* v101u: the disc with soft edges. SDL draws a polygon's edge with no smoothing, so every ring of the disc showed steps.
   A ring from r0 to r1 whose opacity goes from a0 (inside) to a1 (outside); with a thin ring of about 1 px fading out
   along the edge of each shape, the edges blend into what is under them. */
#define UI_DISC_SEG 240
static void ui_disc_ring(double cx, double cy, double r0, double r1, int a0, int a1, int cr, int cg, int cb, int seg)
{
    SDL_Vertex v[(UI_DISC_SEG + 1) * 2];
    int idx[UI_DISC_SEG * 6], k;
    SDL_Color c0, c1;

    seg = av_clip(seg, 8, UI_DISC_SEG);
    r0 = FFMAX(r0, 0.0);
    c0.r = c1.r = (Uint8)av_clip(cr, 0, 255);
    c0.g = c1.g = (Uint8)av_clip(cg, 0, 255);
    c0.b = c1.b = (Uint8)av_clip(cb, 0, 255);
    c0.a = (Uint8)av_clip(a0, 0, 255);
    c1.a = (Uint8)av_clip(a1, 0, 255);
    for (k = 0; k <= seg; k++) {
        double an = 6.28318531 * k / seg, cs = cos(an), sn = sin(an);

        v[k * 2].position.x = (float)(cx + r0 * cs);
        v[k * 2].position.y = (float)(cy + r0 * sn);
        v[k * 2].color = c0;
        v[k * 2].tex_coord.x = 0;
        v[k * 2].tex_coord.y = 0;
        v[k * 2 + 1].position.x = (float)(cx + r1 * cs);
        v[k * 2 + 1].position.y = (float)(cy + r1 * sn);
        v[k * 2 + 1].color = c1;
        v[k * 2 + 1].tex_coord.x = 0;
        v[k * 2 + 1].tex_coord.y = 0;
    }
    for (k = 0; k < seg; k++) {
        idx[k * 6] = k * 2;
        idx[k * 6 + 1] = k * 2 + 1;
        idx[k * 6 + 2] = k * 2 + 2;
        idx[k * 6 + 3] = k * 2 + 1;
        idx[k * 6 + 4] = k * 2 + 3;
        idx[k * 6 + 5] = k * 2 + 2;
    }
    SDL_RenderGeometry(renderer, NULL, v, (seg + 1) * 2, idx, seg * 6);
}

/* a whole disc in one color with a soft edge (many segments, so it is round at any size) */
static void ui_disc_aa(double cx, double cy, double r, int cr, int cg, int cb, int a)
{
    int seg = av_clip((int)(r * 1.1), 48, UI_DISC_SEG);

    if (r <= 1.0)
        return;
    ui_disc_ring(cx, cy, 0.0, r - 0.6, a, a, cr, cg, cb, seg);          /* the solid part */
    ui_disc_ring(cx, cy, r - 0.6, r + 0.6, a, 0, cr, cg, cb, seg);      /* the edge, fading out over a pixel */
}

/* The spinning disc: solid, in a color from the cover, with a few grooves, light turning across it, and a big label that
   is a round piece of the cover turning with the disc (pic is NULL while the cover is not ready) */
static void ui_flow_disc(double cx, double cy, double r, double ang, int a, SDL_Texture *pic, SDL_Color base)
{
    const double two_pi = 6.28318531, pi = 3.14159265, lab = 0.74;      /* the label is nearly all of the disc */
    double k, f;
    int i;

    ui_disc_aa(cx, cy, r, base.r, base.g, base.b, a);                           /* the solid disc */
    for (k = 0.95, i = 0; k > lab + 0.03; k -= 0.05, i++) {                     /* grooves in the band around the label */
        f = i % 2 ? 0.84 : 1.08;
        ui_disc_aa(cx, cy, r * k, FFMIN((int)(base.r * f), 255), FFMIN((int)(base.g * f), 255),
                   FFMIN((int)(base.b * f), 255), a);
    }
    ui_fan(cx, cy, r * 0.97, ang, ang + 0.55, 8, 255, 255, 255, a * 40 / 255);  /* light turning across the grooves */
    ui_fan(cx, cy, r * 0.97, ang + pi, ang + pi + 0.55, 8, 255, 255, 255, a * 40 / 255);
    ui_disc_aa(cx, cy, r * (lab + 0.025), base.r * 6 / 10, base.g * 6 / 10, base.b * 6 / 10, a);   /* rim of the label */
    if (pic) {                                  /* the label: a piece of the cover, turning with the disc */
        enum { LSEG = 128 };
        SDL_Vertex v[LSEG + 2];
        int idx[LSEG * 3], seg = av_clip((int)(r * lab * 0.9), 32, LSEG);
        SDL_Color w;

        w.r = 255;
        w.g = 255;
        w.b = 255;
        w.a = (Uint8)av_clip(a, 0, 255);
        SDL_SetTextureAlphaMod(pic, 255);
        SDL_SetTextureColorMod(pic, 255, 255, 255);
        v[0].position.x = (float)cx;
        v[0].position.y = (float)cy;
        v[0].color = w;
        v[0].tex_coord.x = 0.5f;
        v[0].tex_coord.y = 0.5f;
        for (i = 0; i <= seg; i++) {
            double an = i * two_pi / seg;

            v[i + 1].position.x = (float)(cx + r * lab * cos(an));
            v[i + 1].position.y = (float)(cy + r * lab * sin(an));
            v[i + 1].color = w;
            v[i + 1].tex_coord.x = (float)(0.5 + 0.34 * cos(an - ang));
            v[i + 1].tex_coord.y = (float)(0.5 + 0.34 * sin(an - ang));
        }
        for (i = 0; i < seg; i++) {
            idx[i * 3] = 0;
            idx[i * 3 + 1] = i + 1;
            idx[i * 3 + 2] = i + 2;
        }
        SDL_RenderGeometry(renderer, pic, v, seg + 2, idx, seg * 3);
        /* the label's edge against its rim: a thin ring in the rim's color fading in over the last pixel of the label */
        ui_disc_ring(cx, cy, r * lab - 0.7, r * lab + 0.3, 0, a, base.r * 6 / 10, base.g * 6 / 10, base.b * 6 / 10,
                     av_clip((int)(r * lab * 1.1), 48, UI_DISC_SEG));
    } else {
        ui_disc_aa(cx, cy, r * lab, cfg_bar_r, cfg_bar_g, cfg_bar_b, a);
    }
}
'''
s = s[:a_] + NEW + s[b_:]
print("ok: spinning disc")

open(P, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("v101u applied")
