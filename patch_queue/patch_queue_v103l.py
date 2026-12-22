#!/usr/bin/env python3
# v103l: Ripples look like water (tilted rings, lit and shaded slopes). Run from ~/build/ffmpeg-6.1.1 (on top of v103k).
import sys

F = "fftools/ffplay.c"
s = open(F, encoding="utf-8").read()
if "v103l" in s:
    sys.exit("Already applied (v103l is in " + F + ")")

start = "/* v103k: Ripples. Drops"
end = "/* One frame of the chosen backdrop"
if s.count(start) != 1 or s.count(end) != 1 or s.index(start) > s.index(end):
    sys.exit("FAILED: apply patch_queue_v103k.py first. Nothing was written.")

new = r'''/* v103l: Ripples on water. Drops fall at random spots and send out rings, seen at an angle (so they are ellipses). The heights
   are added up over a fine mesh, then each point is lit by its slope: a bright face and a dark face on every wave. */
#define UI_RP_N    6            /* drops alive at once */
#define UI_RP_LIFE 12.0         /* seconds each one lasts */
#define UI_RP_TILT 0.5          /* 1 = seen from straight above */
static void ui_fl_ripples(int W, int H, double t, SDL_Color pale, SDL_Color deep, double lvl)
{
    enum { GW = 257, GH = 161 };
    static SDL_Vertex v[GW * GH];
    static float h[GW * GH];
    static int idx[(GW - 1) * (GH - 1) * 6];
    static int made = 0;
    double m = FFMIN(W, H), wl = m * 0.065, len = 4.0 * wl, speed = m * 0.07;
    double cw = W / (double)(GW - 1), ch = H / (double)(GH - 1), norm = wl * UI_RP_TILT / 6.2831853;
    double sx[UI_RP_N], sy[UI_RP_N], front[UI_RP_N], amp[UI_RP_N];
    int i, j, k;

    if (!made) {
        for (j = 0, k = 0; j < GH - 1; j++)
            for (i = 0; i < GW - 1; i++) {
                int a = j * GW + i;

                idx[k++] = a;     idx[k++] = a + 1;      idx[k++] = a + GW;
                idx[k++] = a + 1; idx[k++] = a + GW + 1; idx[k++] = a + GW;
            }
        made = 1;
    }
    for (k = 0; k < UI_RP_N; k++) {
        double at = t + UI_RP_LIFE * k / UI_RP_N;
        int round = (int)(at / UI_RP_LIFE);             /* a new spot every time round */
        double age = at - round * UI_RP_LIFE, left = 1.0 - age / UI_RP_LIFE;
        int seed = round * UI_RP_N + k;

        sx[k] = W * (0.08 + 0.84 * ui_fl_rand(seed * 7 + 13));
        sy[k] = H * (0.08 + 0.84 * ui_fl_rand(seed * 11 + 517));
        front[k] = speed * age;
        amp[k] = FFMIN(age / 0.6, 1.0) * left * left;
    }
    for (j = 0; j < GH; j++)
        for (i = 0; i < GW; i++) {
            double x = i * cw, y = j * ch, sum = 0.0;

            for (k = 0; k < UI_RP_N; k++) {
                double dx = x - sx[k], dy = (y - sy[k]) / UI_RP_TILT, d2 = dx * dx + dy * dy, r, u;

                if (d2 >= front[k] * front[k])          /* the wave has not got here yet */
                    continue;
                r = sqrt(d2);
                u = front[k] - r;
                if (u < len)
                    sum += amp[k] * sin(3.14159265 * u / len) * sin(6.2831853 * u / wl) / sqrt(1.0 + r / (4.0 * wl));
            }
            h[j * GW + i] = (float)sum;
        }
    for (j = 0; j < GH; j++)
        for (i = 0; i < GW; i++) {
            int a = j * GW + i;
            SDL_Vertex *p = &v[a];
            double gx = (h[i < GW - 1 ? a + 1 : a] - h[i > 0 ? a - 1 : a]) / (2.0 * cw);
            double gy = (h[j < GH - 1 ? a + GW : a] - h[j > 0 ? a - GW : a]) / (2.0 * ch);
            double shade = av_clipd((0.9 * gy + 0.35 * gx) * norm * 2.4, -1.0, 1.0);

            p->position.x = (float)(i * cw);
            p->position.y = (float)(j * ch);
            if (shade > 0.0) {                          /* the face that catches the light */
                double glint = shade * shade;

                p->color.r = (Uint8)(pale.r + (255 - pale.r) * glint * 0.5);
                p->color.g = (Uint8)(pale.g + (255 - pale.g) * glint * 0.5);
                p->color.b = (Uint8)(pale.b + (255 - pale.b) * glint * 0.5);
                p->color.a = (Uint8)(shade * (170.0 + 60.0 * lvl));
            } else {                                    /* the face turned away */
                p->color.r = deep.r / 6;
                p->color.g = deep.g / 6;
                p->color.b = deep.b / 6;
                p->color.a = (Uint8)(-shade * 150.0);
            }
        }
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_RenderGeometry(renderer, NULL, v, GW * GH, idx, (GW - 1) * (GH - 1) * 6);
}

'''
a, b = s.index(start), s.index(end)
s = s[:a] + new + s[b:]
open(F, "w", encoding="utf-8").write(s)
print("ok: water ripples")
print("Done: v103l applied")
