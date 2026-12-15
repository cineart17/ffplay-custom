#!/usr/bin/env python3
# patch_queue_v101h.py  (needs v101g)
# Equaliser card: bars fill from the bottom like a level meter (flat fills to the 0 dB line),
# the 0 dB line is a thin marker across the bars, and a smooth response curve of all ten bands is drawn over them.
import sys

PATH = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
done = 0


def edit(label, old, new):
    global src, done
    n = src.count(old)
    if n != 1:
        sys.exit("v101h: edit '%s' found %d times (need exactly 1) - is v101g applied?" % (label, n))
    src = src.replace(old, new, 1)
    done += 1


edit("header comment",
     "Bars have no knobs: a thin track, a lighter fill from the 0 dB\n   line, the track thickens under the mouse.",
     "Bars have no knobs: a thin track filled from the bottom like a level\n   meter (flat reaches the 0 dB line), a smooth curve of the whole result over the bars, the track thickens under the mouse.")

edit("curve function",
     "static void ui_eq_bands(const SDL_Rect *r, int mx, int my)  /* the ten bars, the dB above and the Hz below */\n{",
     r'''/* v101h: the response curve. The ten bands are worked out like the equalizer filter does it (the same peaking biquad as
   ui_eq_preamp, one octave wide), at 48 kHz, and the sum in dB is drawn on the same +-12 dB scale as the bars. Between the
   band centres the frequency runs on a log scale, so the curve passes through the middle of every bar. */
static void ui_eq_curve(int x0, int cw, int top, int bot, int on)
{
    const double rate = 48000.0;
    double b0[UI_EQ_N], b2[UI_EQ_N], a0[UI_EQ_N], a2[UI_EQ_N], c1[UI_EQ_N];
    int act[UI_EQ_N], any = 0, i, x, px = 0, py = 0, have = 0, wid = cw * UI_EQ_N;

    for (i = 0; i < UI_EQ_N; i++) {
        double w0, al, A;

        act[i] = 0;
        if (!ui_eq_g[i])
            continue;
        w0 = 2.0 * M_PI * ui_eq_hz[i] / rate;
        al = sin(w0) * sinh(M_LN2 / 2.0 * w0 / sin(w0));
        A = pow(10.0, ui_eq_g[i] / 400.0);
        b0[i] = 1.0 + al * A;
        b2[i] = 1.0 - al * A;
        a0[i] = 1.0 + al / A;
        a2[i] = 1.0 - al / A;
        c1[i] = -2.0 * cos(w0);
        act[i] = 1;
        any = 1;
    }
    if (!any)                                   /* flat: the 0 dB line is the curve */
        return;
    SDL_SetRenderDrawColor(renderer, 245, 245, 245, on ? 235 : 110);
    for (x = 0; x <= wid; x += 2) {
        double pos = ((double)x - cw / 2.0) / cw, fr, f, w, db = 0.0;
        int seg = av_clip((int)floor(pos), 0, UI_EQ_N - 2), y;

        fr = pos - seg;
        f = ui_eq_hz[seg] * pow((double)ui_eq_hz[seg + 1] / ui_eq_hz[seg], fr);
        w = 2.0 * M_PI * f / rate;
        for (i = 0; i < UI_EQ_N; i++) {
            double num, den;

            if (!act[i])
                continue;
            num = b0[i] * b0[i] + c1[i] * c1[i] + b2[i] * b2[i] + 2.0 * c1[i] * (b0[i] + b2[i]) * cos(w) + 2.0 * b0[i] * b2[i] * cos(2.0 * w);
            den = a0[i] * a0[i] + c1[i] * c1[i] + a2[i] * a2[i] + 2.0 * c1[i] * (a0[i] + a2[i]) * cos(w) + 2.0 * a0[i] * a2[i] * cos(2.0 * w);
            db += 10.0 * log10(num / den);
        }
        y = top + (int)((bot - top) * (12.0 - av_clipd(db, -12.0, 12.0)) / 24.0 + 0.5);
        if (have) {
            SDL_RenderDrawLine(renderer, px, py, x0 + x, y);
            SDL_RenderDrawLine(renderer, px, py + 1, x0 + x, y + 1);
        }
        px = x0 + x;
        py = y;
        have = 1;
    }
}

static void ui_eq_bands(const SDL_Rect *r, int mx, int my)  /* the ten bars, the dB above and the Hz below */
{''')

edit("zero line moves after the bars",
     '''    ln.h = 1;
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 40);        /* the 0 dB line */
    SDL_RenderFillRect(renderer, &ln);
    for (i = 0; i < UI_EQ_N; i++) {
        int cx = x0 + i * cw + cw / 2, g = ui_eq_g[i];''',
     '''    ln.h = 1;
    for (i = 0; i < UI_EQ_N; i++) {
        int cx = x0 + i * cw + cw / 2, g = ui_eq_g[i];''')

edit("fill from the bottom",
     '''        if (g) {
            fill.w = tr.w;
            fill.x = tr.x;
            fill.h = FFMAX(FFABS(ty - mid), fill.w);
            fill.y = g > 0 ? mid - fill.h : mid;
            SDL_SetRenderDrawColor(renderer, vr, vg, vb, on ? (hot ? 235 : 200) : 90);
            ui_pill(&fill);
        }
''',
     '''        fill.w = tr.w;                                  /* v101h: from the bottom of the track up to the gain, like a level meter */
        fill.x = tr.x;
        fill.h = FFMAX(bot - ty, fill.w);
        fill.y = bot - fill.h;
        SDL_SetRenderDrawColor(renderer, vr, vg, vb, on ? (hot ? 235 : 200) : 90);
        ui_pill(&fill);
''')

edit("line and curve after the bars",
     '''        ui_label_c(cx, r->y + r->h - 10, ui_eq_hz_name[i], 15, 200, 200, 200, on ? 200 : 130);
    }
}
''',
     '''        ui_label_c(cx, r->y + r->h - 10, ui_eq_hz_name[i], 15, 200, 200, 200, on ? 200 : 130);
    }
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 90);        /* v101h: the 0 dB line is a thin marker across the bars */
    SDL_RenderFillRect(renderer, &ln);
    ui_eq_curve(x0, cw, top, bot, on);
}
''')

open(PATH, "w", encoding="utf-8").write(src)
print("v101h: %d edits applied" % done)
