#!/usr/bin/env python3
# v110zh: smooth outlines and header spacing. Run in ~/build/ffmpeg-6.1.1
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
if "v110zh" in s:
    sys.exit("v110zh already applied")
n = 0

def edit(old, new):
    # replace exactly one match, else stop before anything is written
    global s, n
    if s.count(old) != 1:
        sys.exit("FAILED (nothing written): %r found %d times" % (old[:70], s.count(old)))
    s = s.replace(old, new)
    n += 1

# the thin rim: a feathered ring in place of hard 1px lines
a = s.rindex("static void ui_rr_line(const SDL_Rect *t, int r, int a)\n{")
b = s.index("\n}\n", a) + 3
s = s[:a] + '''static void ui_rr_line(const SDL_Rect *t, int r, int a)
{                                               /* v110zh: soft on both sides */
    enum { SEG = 16, NP = 4 * (SEG + 1) };      /* points per corner, points per outline */
    SDL_Vertex v[3 * NP];
    int idx[2 * NP * 6];
    int c, i, k, n = 0, ni = 0;

    r = FFMIN(r, FFMIN(t->w, t->h) / 2);
    for (c = 0; c < 4; c++) {                   /* top left, top right, bottom right, bottom left */
        float cx = (c == 1 || c == 2) ? t->x + t->w - r : t->x + r;
        float cy = c >= 2 ? t->y + t->h - r : t->y + r;

        for (i = 0; i <= SEG; i++, n++) {
            double ang = M_PI + (c + (double)i / SEG) * M_PI / 2.0;

            for (k = 0; k < 3; k++) {           /* outside (clear), on the line, inside (clear) */
                double rr = r - 0.5 + (1 - k);
                SDL_Vertex *p = &v[k * NP + n];

                p->position.x = cx + (float)(rr * cos(ang));
                p->position.y = cy + (float)(rr * sin(ang));
                p->color.r = p->color.g = p->color.b = 255;
                p->color.a = k == 1 ? a : 0;
                p->tex_coord.x = p->tex_coord.y = 0;
            }
        }
    }
    for (k = 0; k < 2; k++)                     /* join neighbouring outlines */
        for (i = 0; i < NP; i++) {
            int p0 = k * NP + i, p1 = k * NP + (i + 1) % NP;

            idx[ni++] = p0;  idx[ni++] = p1;  idx[ni++] = p0 + NP;
            idx[ni++] = p1;  idx[ni++] = p1 + NP;  idx[ni++] = p0 + NP;
        }
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_RenderGeometry(renderer, NULL, v, 3 * NP, idx, ni);
}
''' + s[b:]
n += 1

# rounder glass corners, and air between a section's icon and its name
edit("#define UI_LG_ARC 10 ", "#define UI_LG_ARC 16 ")
edit("ui_label(ix + UI_CAT_ICON / 2 + 8, cy, ui_cat_name[c]", "ui_label(ix + UI_CAT_ICON / 2 + 11, cy, ui_cat_name[c]")
edit("16 + UI_CAT_ICON + 8 + ui_text_width", "16 + UI_CAT_ICON + 11 + ui_text_width")

open(P, "w", encoding="utf-8").write(s)
print("v110zh applied: %d edits" % n)
