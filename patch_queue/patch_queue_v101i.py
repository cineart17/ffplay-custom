#!/usr/bin/env python3
"""ffplay-custom v101i (on top of v101h)

  1. The equaliser response curve is drawn as an anti-aliased line (smooth edges, 1px steps, ~1.8 px thick),
     made once per set of gains and kept as a texture. Nothing is sharpened or glowed.
  2. Subtle icons before the rest of the Playback rows, in the same style and strength as Playback speed /
     Crossfade / Sleep timer: Equaliser (row and card), Subtitles, Load subtitle/lyrics file, Subtitle delay,
     Show lyrics, Lyrics timing, Audio track, Video track, Back to Playback. Names line up with the sliders.

Run from ~/build/ffmpeg-6.1.1:   python3 ~/build/patch_queue_v101i.py
"""
import sys

PATH = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
changed = 0
failed = 0


def edit(label, old, new):
    global src, changed, failed
    if new in src:
        print("  already there: " + label)
        return
    n = src.count(old)
    if n != 1:
        print("  FAILED (%d matches): %s" % (n, label))
        failed += 1
        return
    src = src.replace(old, new)
    changed += 1
    print("  ok: " + label)


def edit_between(label, start, end, new):
    global src, changed, failed
    if new in src:
        print("  already there: " + label)
        return
    a = src.find(start)
    b = src.find(end, a + 1) if a >= 0 else -1
    if a < 0 or b < 0 or src.count(start) != 1:
        print("  FAILED (markers): " + label)
        failed += 1
        return
    src = src[:a] + new + src[b:]
    changed += 1
    print("  ok: " + label)


# ---------------------------------------------------------------- 1. icons: ids and drawings
edit("icon ids",
     r'''       UI_IC_HOME, UI_IC_PIP, UI_IC_PLUS,       /* v96 */
       UI_IC_N };''',
     r'''       UI_IC_HOME, UI_IC_PIP, UI_IC_PLUS,       /* v96 */
       UI_IC_EQ, UI_IC_SUBS, UI_IC_CLOCK, UI_IC_LYRICS,     /* v101i */
       UI_IC_N };''')

edit("icon drawings",
     r'''    case UI_IC_PLUS:                            /* v96 */
        ic_seg(12, 5, 12, 19);
        ic_seg(5, 12, 19, 12);
        break;
''',
     r'''    case UI_IC_PLUS:                            /* v96 */
        ic_seg(12, 5, 12, 19);
        ic_seg(5, 12, 19, 12);
        break;
    case UI_IC_EQ:                              /* v101i: four level bars of different heights (no knobs) */
        ic_seg(5, 19, 5, 13);
        ic_seg(9.67f, 19, 9.67f, 5);
        ic_seg(14.33f, 19, 14.33f, 9);
        ic_seg(19, 19, 19, 15);
        break;
    case UI_IC_SUBS:                            /* v101i: a caption box with two lines of text */
        ic_rrect(3, 5, 18, 14, 3);
        ic_seg(7, 10, 10.5f, 10);
        ic_seg(13, 10, 17, 10);
        ic_seg(7, 14, 12, 14);
        ic_seg(14.5f, 14, 17, 14);
        break;
    case UI_IC_CLOCK:                           /* v101i: for the delay and timing rows */
        ic_arc(12, 12, 8.5f, 0, 360);
        ic_seg(12, 7.5f, 12, 12);
        ic_seg(12, 12, 15.2f, 14);
        break;
    case UI_IC_LYRICS:                          /* v101i: a speech bubble with two lines */
        ic_rrect(3, 4.5f, 18, 12.5f, 3);
        ic_seg(8, 17, 8, 20.5f);
        ic_seg(8, 20.5f, 12.5f, 17);
        ic_seg(7.5f, 9, 16.5f, 9);
        ic_seg(7.5f, 12.5f, 13, 12.5f);
        break;
''')

# ---------------------------------------------------------------- 2. icon helper + rows
edit("icon helper",
     r'''/* A track row: the name on the left, the stream that is on at the right. A click switches to the next stream. */''',
     r'''/* v101i: the small icon before the name of a row (the sliders have had one since v93); the name then starts UI_Q_ICW further right */
static void ui_pb_icon(const SDL_Rect *r, int id, int hot)
{
    ui_icon(id, r->x + 20, r->y + r->h / 2, 18, 240, 240, 240, hot ? 255 : 190);
}

/* A track row: the name on the left, the stream that is on at the right. A click switches to the next stream. */''')

edit("track row label",
     r'''    ui_label(r->x + 20, cy, type == UI_PB_AUDIO ? "Audio track" : type == UI_PB_VIDEO ? "Video track" : "Subtitles", 18, 240, 240, 240,
             hot ? 255 : 220);''',
     r'''    ui_pb_icon(r, type == UI_PB_AUDIO ? UI_IC_MUSIC : type == UI_PB_VIDEO ? UI_IC_VIDEO : UI_IC_SUBS, hot);       /* v101i */
    ui_label(r->x + 20 + UI_Q_ICW, cy, type == UI_PB_AUDIO ? "Audio track" : type == UI_PB_VIDEO ? "Video track" : "Subtitles", 18, 240, 240, 240,
             hot ? 255 : 220);''')

edit("track row value width",
     r'''    ui_fit_text(val, 16, r->w - 40 - ui_text_width("Video track", 18) - 34);''',
     r'''    ui_fit_text(val, 16, r->w - 40 - UI_Q_ICW - ui_text_width("Video track", 18) - 34);''')

edit("extra rows (delay, timing, lyrics)",
     r'''    ui_label(r->x + 20, cy, type == UI_PB_STSIZE ? "Subtitle size" : type == UI_PB_STDLY ? "Subtitle delay" :
             type == UI_PB_LYON ? "Show lyrics" : "Lyrics timing", 18, 240, 240, 240, hot ? 255 : 220);''',
     r'''    ui_pb_icon(r, type == UI_PB_STSIZE ? UI_IC_TSIZE : type == UI_PB_LYON ? UI_IC_LYRICS : UI_IC_CLOCK, hot);     /* v101i */
    ui_label(r->x + 20 + UI_Q_ICW, cy, type == UI_PB_STSIZE ? "Subtitle size" : type == UI_PB_STDLY ? "Subtitle delay" :
             type == UI_PB_LYON ? "Show lyrics" : "Lyrics timing", 18, 240, 240, 240, hot ? 255 : 220);''')

edit("Equaliser row",
     r'''    ui_label(r->x + 20, cy, "Equaliser", 18, 240, 240, 240, hot ? 255 : 220);
    ui_label(r->x + r->w - 44 - ui_text_width(v, 16)''',
     r'''    ui_pb_icon(r, UI_IC_EQ, hot);                       /* v101i */
    ui_label(r->x + 20 + UI_Q_ICW, cy, "Equaliser", 18, 240, 240, 240, hot ? 255 : 220);
    ui_label(r->x + r->w - 44 - ui_text_width(v, 16)''')

edit("Equaliser card head",
     r'''    ui_label(r->x + 20, cy, "Equaliser", 18, 240, 240, 240, hot ? 255 : 220);
    sw.w = 40;''',
     r'''    ui_pb_icon(r, UI_IC_EQ, hot);                       /* v101i */
    ui_label(r->x + 20 + UI_Q_ICW, cy, "Equaliser", 18, 240, 240, 240, hot ? 255 : 220);
    sw.w = 40;''')

edit("Back to Playback",
     r'''    ui_label(r->x + 20, r->y + r->h / 2, "Back to Playback", 18, 240, 240, 240, hot ? 255 : 210);''',
     r'''    ui_pb_icon(r, UI_IC_CHEV_L, hot);                   /* v101i */
    ui_label(r->x + 20 + UI_Q_ICW, r->y + r->h / 2, "Back to Playback", 18, 240, 240, 240, hot ? 255 : 210);''')

edit("Load subtitle / lyrics file",
     r'''            ui_label(r.x + 34, r.y + r.h / 2, cur_tab->is && ui_st_real_video(cur_tab->is) ? "Load subtitle file\xe2\x80\xa6" : "Load lyrics file\xe2\x80\xa6", 17, 240, 240, 240, hot ? 255 : 200);''',
     r'''            ui_pb_icon(&r, UI_IC_FILE, hot);                    /* v101i */
            ui_label(r.x + 20 + UI_Q_ICW, r.y + r.h / 2, cur_tab->is && ui_st_real_video(cur_tab->is) ? "Load subtitle file\xe2\x80\xa6" : "Load lyrics file\xe2\x80\xa6", 18, 240, 240, 240, hot ? 255 : 220);''')

# ---------------------------------------------------------------- 3. the anti-aliased curve
CURVE = r'''/* v101i: the curve is an anti-aliased line. Every pixel near it gets the share of it the line covers (the line is 1.8 px thick), so the
   edges are smooth and nothing is sharpened or blurred on top. The picture is made once for a set of gains and kept as a texture, so
   drawing it costs one copy per frame. The maths is the one of v101h: ten peaking filters added in dB, on a log scale between the bands. */
typedef struct { int g[UI_EQ_N], cw, h; } UiEqCurveKey;

static void ui_eq_curve_alpha(int cw, int h, int pad, Uint8 *al, int w, int ht)
{
    const double rate = 48000.0, hw = 0.9;
    double b0[UI_EQ_N], b2[UI_EQ_N], a0[UI_EQ_N], a2[UI_EQ_N], c1[UI_EQ_N], *ys;
    int act[UI_EQ_N], i, x, s, wid = cw * UI_EQ_N;

    for (i = 0; i < UI_EQ_N; i++) {
        double w0, al2, A;

        act[i] = 0;
        if (!ui_eq_g[i])
            continue;
        w0 = 2.0 * M_PI * ui_eq_hz[i] / rate;
        al2 = sin(w0) * sinh(M_LN2 / 2.0 * w0 / sin(w0));
        A = pow(10.0, ui_eq_g[i] / 400.0);
        b0[i] = 1.0 + al2 * A;
        b2[i] = 1.0 - al2 * A;
        a0[i] = 1.0 + al2 / A;
        a2[i] = 1.0 - al2 / A;
        c1[i] = -2.0 * cos(w0);
        act[i] = 1;
    }
    ys = av_malloc_array(wid + 1, sizeof(*ys));
    if (!ys)
        return;
    for (x = 0; x <= wid; x++) {                /* one point for every pixel column: the height of the curve, in the picture */
        double pos = ((double)x - cw / 2.0) / cw, fr, f, wr, db = 0.0;
        int seg = av_clip((int)floor(pos), 0, UI_EQ_N - 2);

        fr = pos - seg;
        f = ui_eq_hz[seg] * pow((double)ui_eq_hz[seg + 1] / ui_eq_hz[seg], fr);
        wr = 2.0 * M_PI * f / rate;
        for (i = 0; i < UI_EQ_N; i++) {
            double num, den;

            if (!act[i])
                continue;
            num = b0[i] * b0[i] + c1[i] * c1[i] + b2[i] * b2[i] + 2.0 * c1[i] * (b0[i] + b2[i]) * cos(wr) + 2.0 * b0[i] * b2[i] * cos(2.0 * wr);
            den = a0[i] * a0[i] + c1[i] * c1[i] + a2[i] * a2[i] + 2.0 * c1[i] * (a0[i] + a2[i]) * cos(wr) + 2.0 * a0[i] * a2[i] * cos(2.0 * wr);
            db += 10.0 * log10(num / den);
        }
        ys[x] = h * (12.0 - av_clipd(db, -12.0, 12.0)) / 24.0 + 0.5 + pad;
    }
    for (s = 0; s < wid; s++) {                 /* every piece between two points: the pixels near it get their share */
        double xa = s + 0.5 + pad, ya = ys[s], yb = ys[s + 1], vx = 1.0, vy = yb - ya, l2 = vx * vx + vy * vy;
        int r0 = (int)floor(FFMIN(ya, yb) - hw - 1.0), r1 = (int)ceil(FFMAX(ya, yb) + hw + 1.0), c, rr;

        for (c = s + pad; c <= s + 1 + pad && c < w; c++)
            for (rr = FFMAX(r0, 0); rr <= r1 && rr < ht; rr++) {
                double px = c + 0.5, py = rr + 0.5, t = av_clipd(((px - xa) * vx + (py - ya) * vy) / l2, 0.0, 1.0);
                double dx = px - (xa + t * vx), dy = py - (ya + t * vy);
                double cov = av_clipd(hw + 0.5 - sqrt(dx * dx + dy * dy), 0.0, 1.0);
                Uint8 v = (Uint8)(cov * 255.0 + 0.5);

                if (v > al[rr * w + c])
                    al[rr * w + c] = v;
            }
    }
    av_free(ys);
}

static void ui_eq_curve(int x0, int cw, int top, int bot, int on)
{
    static SDL_Texture *tex;
    static UiEqCurveKey key;
    static int tw, th;
    const int pad = 3;
    UiEqCurveKey now;
    int i, any = 0, h = bot - top, r = 245, g = 245, b = 245, a;
    SDL_Rect dst;

    for (i = 0; i < UI_EQ_N; i++)
        if (ui_eq_g[i])
            any = 1;
    if (!any || cw < 1 || h < 2)                /* flat: the 0 dB line is the curve */
        return;
    memset(&now, 0, sizeof(now));
    memcpy(now.g, ui_eq_g, sizeof(now.g));
    now.cw = cw;
    now.h = h;
    if (!tex || memcmp(&now, &key, sizeof(now))) {      /* the gains or the size changed: make the picture again */
        SDL_Surface *surf = NULL;
        Uint8 *al;
        int x, y;

        if (tex) {
            SDL_DestroyTexture(tex);
            tex = NULL;
        }
        tw = cw * UI_EQ_N + 1 + 2 * pad;
        th = h + 1 + 2 * pad;
        al = av_mallocz((size_t)tw * th);
        if (al)
            surf = SDL_CreateRGBSurfaceWithFormat(0, tw, th, 32, SDL_PIXELFORMAT_ARGB8888);
        if (surf) {
            ui_eq_curve_alpha(cw, h, pad, al, tw, th);
            for (y = 0; y < th; y++) {
                Uint32 *row = (Uint32 *)((Uint8 *)surf->pixels + y * surf->pitch);

                for (x = 0; x < tw; x++)
                    row[x] = ((Uint32)al[y * tw + x] << 24) | 0x00FFFFFFu;
            }
            tex = SDL_CreateTextureFromSurface(renderer, surf);
            if (tex)
                SDL_SetTextureBlendMode(tex, SDL_BLENDMODE_BLEND);
            SDL_FreeSurface(surf);
        }
        av_free(al);
        key = now;
    }
    if (!tex)
        return;
    ui_ink(&r, &g, &b);                         /* dark on the light glass, like the icons */
    a = av_clip((int)((on ? 235 : 110) * ui_fade), 0, 255);
    SDL_SetTextureColorMod(tex, r, g, b);
    SDL_SetTextureAlphaMod(tex, a);
    dst.x = x0 - pad;
    dst.y = top - pad;
    dst.w = tw;
    dst.h = th;
    SDL_RenderCopy(renderer, tex, NULL, &dst);
}

'''

edit_between("anti-aliased equaliser curve",
             "static void ui_eq_curve(int x0, int cw, int top, int bot, int on)\n",
             "static void ui_eq_bands(const SDL_Rect *r, int mx, int my)",
             CURVE)

open(PATH, "w", encoding="utf-8").write(src)
print("%d edits applied, %d failed" % (changed, failed))
sys.exit(1 if failed else 0)
