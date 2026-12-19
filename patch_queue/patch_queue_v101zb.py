#!/usr/bin/env python3
# ffplay-custom v101zb (on top of v101za): the speaker goes back to its vertical bars (with the old fold into a cross when
# muted). They keep the smooth edges from v101z. Everything else of v101za stays (playback row, no slash, soft lines).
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


if "ui_vi_arc" not in src and "for (i = 0; i < 3; i++) {               /* waves 2 and 3 lean over" in src:
    print("[already there] (v101zb is in this file)")
    sys.exit(0)
if "ui_vi_arc" not in src:
    print("[FAILED] v101za is not in this file: apply patch_queue_v101za.py first")
    sys.exit(1)

edit("speaker: vertical bars again, folding into the cross",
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
''',
'''        for (i = 0; i < 3; i++) {               /* waves 2 and 3 lean over to make the cross (v101zb: the vertical bars again) */
            double on = av_clipd(p->l * 3.0 - i, 0.25, 1.0), h = (8 - i) * k;
            double x = cx + (3 + i * 3.2) * k, mx = cx + 7.5 * k, s = 3.5 * k;
            double d = i == 2 ? -s : s;
            double x0 = x + (mx - d - x) * m, x1 = x + (mx + d - x) * m;
            SDL_Color w = c;

            w.a = a * (on * (1 - m) + (i ? m : 0));
            ui_vi_stroke(x0, cy - h + (h - s) * m, x1, cy + h - (h - s) * m, 1.8 * k, w);
        }
''')

edit("stroke: square ends again, no arc helper",
'''/* v101z: a straight stroke t pixels thick (v101za: round ends) */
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
''',
'''/* v101z: a straight stroke t pixels thick, with soft edges (a thin rectangle through ui_vi_poly; v101zb: square ends again) */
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
''')

open(path, "w", encoding="utf-8").write(src)
print(f"{count} edit(s) applied to {path}")
