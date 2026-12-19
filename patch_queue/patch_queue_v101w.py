#!/usr/bin/env python3
# v101w: soft edges for every rounded shape drawn with ui_pill and ui_rr_fill (panels, pills, slider tracks and fills,
# dots, discs, the artwork frame, the shadows). Before, a corner was built from 1 px tall strips with whole pixel insets,
# so every curve was a staircase. Now the shape is drawn as triangles with a 1 px fade at its outline (the same idea as
# the fringe on the tilted covers). Straight edges on whole pixels are as crisp as before. When the shape is tiny, or the
# blend mode is not the plain "blend" one, the old way is used, so nothing can come out worse.
# Run from ~/build/ffmpeg-6.1.1, on top of v101v.
import sys

P = "fftools/ffplay.c"
s = open(P, encoding="utf-8", errors="surrogateescape").read()

if "v101w: fill a rounded rectangle with a soft edge" in s:
    sys.exit("Already applied")


def sub(old, new, label):
    """Replace one exact piece of text (must occur exactly once)."""
    global s
    if s.count(old) != 1:
        sys.exit("FAILED (%s): anchor found %d times (is v101v applied?), nothing written" % (label, s.count(old)))
    s = s.replace(old, new)
    print("ok:", label)


# 1. the new function, just before ui_pill
FUNC = r"""/* v101w: fill a rounded rectangle with a soft edge, using the current draw color.
   The old way drew each corner as 1 px tall strips with whole pixel insets, so a curve was a staircase. Here the shape is
   drawn as triangles: a solid middle that stops half a pixel inside the outline, and a ring around it that fades from the
   full color to nothing over one pixel (half inside the outline, half outside), like the fringe on the tilted covers.
   Straight edges that sit on whole pixels stay as crisp as before. rad = the corner radius, pw = how the corner curves
   (2 = a circle, 3 = the squarer curve the panels use). Returns 0 when it did nothing (the caller then draws the old way):
   when the shape is tiny or square, or the blend mode is not the plain "blend" one (the fade needs it). */
static int ui_aa_round(const SDL_Rect *t, double rad, double pw)
{
    enum { SEG = 12 };                          /* most points on one corner */
    SDL_Vertex v[1 + 2 * 4 * (SEG + 1)];
    int idx[4 * (SEG + 1) * 9];
    SDL_BlendMode bm;
    Uint8 cr, cg, cb, ca;
    double cx[4], cy[4];                        /* the centers of the four corner curves, clockwise from the top left */
    int seg, np, c, i, n = 0, ni = 0;

    if (t->w < 3 || t->h < 3 || rad < 1.0)
        return 0;
    SDL_GetRenderDrawBlendMode(renderer, &bm);
    if (bm != SDL_BLENDMODE_BLEND)
        return 0;
    SDL_GetRenderDrawColor(renderer, &cr, &cg, &cb, &ca);
    if (ca == 0)
        return 1;                               /* invisible: nothing to draw */
    rad = FFMIN(rad, FFMIN(t->w, t->h) / 2.0);
    seg = av_clip((int)(rad * 0.9) + 2, 3, SEG);
    np = 4 * (seg + 1);                         /* points on one outline */
    cx[0] = cx[3] = t->x + rad;
    cx[1] = cx[2] = t->x + t->w - rad;
    cy[0] = cy[1] = t->y + rad;
    cy[2] = cy[3] = t->y + t->h - rad;

    /* v[0] = the middle; v[1 .. np] = the inner outline (half a pixel in, full color);
       v[1 + np .. 2 * np] = the outer outline (half a pixel out, no color) */
    v[0].position.x = (float)(t->x + t->w / 2.0);
    v[0].position.y = (float)(t->y + t->h / 2.0);
    v[0].color.r = cr; v[0].color.g = cg; v[0].color.b = cb; v[0].color.a = ca;
    v[0].tex_coord.x = v[0].tex_coord.y = 0.0f;
    for (c = 0; c < 4; c++)
        for (i = 0; i <= seg; i++, n++) {
            double ph = i * (M_PI / 2) / seg;
            double u = pow(cos(ph), 2.0 / pw), w = pow(sin(ph), 2.0 / pw);     /* a quarter of the curve, 1 to 0 and 0 to 1 */
            double dx, dy;
            int k;

            switch (c) {                        /* the direction out of the corner center, going clockwise */
            case 0:  dx = -u; dy = -w; break;
            case 1:  dx =  w; dy = -u; break;
            case 2:  dx =  u; dy =  w; break;
            default: dx = -w; dy =  u; break;
            }
            for (k = 0; k < 2; k++) {
                SDL_Vertex *p = &v[1 + k * np + n];
                double rr = rad + (k ? 0.5 : -0.5);

                p->position.x = (float)(cx[c] + dx * rr);
                p->position.y = (float)(cy[c] + dy * rr);
                p->color.r = cr; p->color.g = cg; p->color.b = cb;
                p->color.a = k ? 0 : ca;
                p->tex_coord.x = p->tex_coord.y = 0.0f;
            }
        }
    for (i = 0; i < np; i++) {                  /* the middle: a fan out to the inner outline */
        int a = 1 + i, b = 1 + (i + 1) % np;

        idx[ni++] = 0;  idx[ni++] = a;  idx[ni++] = b;
        idx[ni++] = a;  idx[ni++] = a + np;  idx[ni++] = b;             /* the fade: a strip between the two outlines */
        idx[ni++] = b;  idx[ni++] = a + np;  idx[ni++] = b + np;
    }
    SDL_RenderGeometry(renderer, NULL, v, 1 + 2 * np, idx, ni);
    return 1;
}

"""
sub("/* Fill a rectangle with fully rounded ends, using the current draw color.\n"
    "   Each row is a 1px tall rectangle, shortened at the ends to follow a circle. */\n",
    FUNC + "/* Fill a rectangle with fully rounded ends, using the current draw color.\n"
    "   Each row is a 1px tall rectangle, shortened at the ends to follow a circle. */\n",
    "soft edge function")

# 2. ui_pill tries it first (a circle curve); the old strips stay as the fallback
sub("    double rad = FFMIN(t->h, t->w) / 2.0 * ui_round_k();    /* v46: a full pill at 100%, a plain rectangle at 0 */\n"
    "    int row;\n\n",
    "    double rad = FFMIN(t->h, t->w) / 2.0 * ui_round_k();    /* v46: a full pill at 100%, a plain rectangle at 0 */\n"
    "    int row;\n\n"
    "    if (ui_aa_round(t, rad, 2.0))                           /* v101w: soft edge; 0 = it did nothing, draw the old way */\n"
    "        return;\n",
    "ui_pill")

# 3. ui_rr_fill the same (the squarer curve the panels use)
sub("    r = FFMIN(r, FFMIN(t->w, t->h) / 2);\n"
    "    for (row = 0; row < t->h; row++) {\n"
    "        inset = ui_rr_inset(row, t->h, r);\n",
    "    r = FFMIN(r, FFMIN(t->w, t->h) / 2);\n"
    "    if (ui_aa_round(t, r, 3.0))                             /* v101w: soft edge; 0 = it did nothing, draw the old way */\n"
    "        return;\n"
    "    for (row = 0; row < t->h; row++) {\n"
    "        inset = ui_rr_inset(row, t->h, r);\n",
    "ui_rr_fill")

open(P, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("v101w applied")
