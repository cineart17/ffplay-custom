#!/usr/bin/env python3
# v99b: roomy music screen, waveform over a seek line, animated volume everywhere. Run from ~/build/ffmpeg-6.1.1
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8", errors="surrogateescape").read()
if "ui_vol_anim" in s:
    sys.exit("Already applied")
if "ui_ms_draw" not in s:
    sys.exit("Apply v99 first")

def patch(old, new, label, count=1):
    global s
    n = s.count(old)
    if n != count:
        sys.exit("FAILED (%s): found %d times, nothing written" % (label, n))
    s = s.replace(old, new)
    print("ok:", label)

patch("static void ui_ms_draw(VideoState *is);\n", """static void ui_ms_draw(VideoState *is);
static int64_t ui_vi_until;                     /* v99b: a speaker is still moving until then */
static void ui_vol_anim(double cx, double cy, double k, double level, int a);
static void ui_vol_line(int x, int cy, int len, double frac, int a);
""", "declarations")

VOL = r'''/* v99b: the animated volume: three waves that fade in with the level and fold into a cross at silence */
static void ui_vi_stroke(double x0, double y0, double x1, double y1, double t, SDL_Color c)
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

static void ui_vol_anim(double cx, double cy, double k, double level, int a)
{
    static struct { int x, y; double l, m; int64_t t; } st[24], *p;
    int64_t now = av_gettime_relative();
    int i, old = 0, r, g, b;
    double want = level <= 0.0, f, m;

    for (i = 0; i < 24; i++) {                  /* one state for each place a speaker is drawn */
        if (st[i].t && st[i].x == (int)cx && st[i].y == (int)cy)
            break;
        if (st[i].t < st[old].t)
            old = i;
    }
    if (i == 24) {
        p = &st[old];
        p->x = cx; p->y = cy; p->l = level; p->m = want; p->t = now;
    } else {
        p = &st[i];
        f = 1.0 - exp(-av_clipd((now - p->t) / 1e6, 0, 0.1) * 12.0);
        p->l += (level - p->l) * f;
        p->m += (want - p->m) * f;
        p->t = now;
    }
    if (fabs(want - p->m) > 0.01 || fabs(level - p->l) > 0.01)
        ui_vi_until = now + 120000;
    m = p->m;
    ui_col_pick(cfg_volc, &r, &g, &b);
    {
        SDL_Color c = { r + (255 - r) * m, g + (255 - g) * m, b + (255 - b) * m, a };
        SDL_Vertex v[3] = { { { cx - 7 * k, cy }, c }, { { cx, cy - 9 * k }, c }, { { cx, cy + 9 * k }, c } };

        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        ui_vi_stroke(cx - 9 * k, cy, cx - 3 * k, cy, 8 * k, c);
        SDL_RenderGeometry(renderer, NULL, v, 3, NULL, 0);
        for (i = 0; i < 3; i++) {               /* waves 2 and 3 lean over to make the cross */
            double on = av_clipd(p->l * 3.0 - i, 0.25, 1.0), h = (8 - i) * k;
            double x = cx + (3 + i * 3.2) * k, mx = cx + 7.5 * k, s = 3.5 * k;
            double d = i == 2 ? -s : s;
            double x0 = x + (mx - d - x) * m, x1 = x + (mx + d - x) * m;
            SDL_Color w = c;

            w.a = a * (on * (1 - m) + (i ? m : 0));
            ui_vi_stroke(x0, cy - h + (h - s) * m, x1, cy + h - (h - s) * m, 1.8 * k, w);
        }
    }
}

static void ui_vol_line(int x, int cy, int len, double frac, int a)
{
    SDL_Rect t = { x, cy - 2, len, 4 }, kn;
    int r, g, b, d = 12;

    ui_col_pick(cfg_volc, &r, &g, &b);
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, a * 2 / 3);
    ui_rr_fill(&t, 2);
    t.w = len * frac;
    SDL_SetRenderDrawColor(renderer, r, g, b, a);
    if (t.w > 3)
        ui_rr_fill(&t, 2);
    kn = (SDL_Rect){ x + t.w - d / 2, cy - d / 2, d, d };
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, a);
    ui_rr_fill(&kn, d / 2);
}

'''

DRAW = r'''static void ui_ms_draw(VideoState *is)
{
    static int last_vol = -1;
    static int64_t vol_until, t_prev;
    int W = is->width, H = is->height, tall = W < H * 11 / 10;
    int side = tall ? FFMIN(W * 84 / 100, H * 42 / 100) : FFMIN(H * 63 / 100, W * 40 / 100);
    int cx = W * (tall ? 8 : 9) / 100, cy = H * 10 / 100;
    int tx = tall ? cx : W / 2, tw = tall ? W - 2 * cx : W * 43 / 100;
    int ty = tall ? cy + side + 40 : cy + 16;
    int ly = tall ? H - 100 : H * 89 / 100, by = tall ? H - 46 : ly;
    int sx = tall ? cx : W * 45 / 1000, sw = tall ? W - 2 * cx : W * 37 / 100;
    int gap = tall ? FFMIN(tw / 5, 96) : av_clip(W * 75 / 1000, 56, 150);
    int px = av_clip(H / 18, 18, 44), bx = tx + (tall ? 0 : W / 200);
    int i, x, n, cw = 0, ch = 0, vol = is->muted ? 0 : is->audio_volume, hov, spk;
    double k = av_clipd(H / 720.0, 0.85, 1.5);
    int64_t now = av_gettime_relative();
    double dur = is->ic && is->ic->duration > 0 ? is->ic->duration / (double)AV_TIME_BASE : 0.0;
    double pos = get_master_clock(is), frac, want;
    const char *path = q_items[q_pos];
    SDL_Texture *cov = ui_cov_get(path, &cw, &ch);
    AVDictionaryEntry *e;
    char name[320], sub[320];
    float wv[UI_WAVE_N];

    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    {
        SDL_Rect r = { cx, cy, side, side };
        if (cov && cw > 0 && ch > 0) {
            ui_flow_quad_round(cov, &r, 255, 255, 0.0, side / 18);
        } else {
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 28);
            ui_rr_fill(&r, side / 18);
            r.x += side * 3 / 8; r.y += side * 3 / 8; r.w = r.h = side / 4;
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 45);
            ui_rr_fill(&r, side / 8);
        }
    }

    e = av_dict_get(is->ic->metadata, "title", NULL, 0);
    av_strlcpy(name, e ? e->value : av_basename(path), sizeof(name));
    ui_tv_clean(name);
    ui_fit_text(name, px, tw);
    ui_label(tx, ty, name, px, 255, 255, 255, 255);
    e = av_dict_get(is->ic->metadata, "artist", NULL, 0);
    av_strlcpy(sub, e ? e->value : "Unknown artist", sizeof(sub));
    e = av_dict_get(is->ic->metadata, "album", NULL, 0);
    if (e)
        av_strlcatf(sub, sizeof(sub), "  \xc2\xb7  %s", e->value);
    ui_fit_text(sub, px * 3 / 5, tw);
    ui_label(tx, ty + px * 5 / 4, sub, px * 3 / 5, 255, 255, 255, 150);
    snprintf(sub, sizeof(sub), "Track %d of %d", q_pos + 1, q_count);    /* the lyrics go here in v100 */
    ui_label(tx, ty + px * 3, sub, px / 2, 255, 255, 255, 90);

    /* the waveform, and the seek line with its knob below it */
    ui_ms_sk = (SDL_Rect){ sx, ly - 46 * k, sw, 58 * k };
    frac = dur > 0 && !isnan(pos) ? av_clipd((pos - is->ic->start_time / (double)AV_TIME_BASE) / dur, 0, 1) : 0;
    n = FFMAX(sw / 7, 1);
    i = ui_wave_get(path, wv);
    for (x = 0; x < n; x++) {
        int h = i ? 3 + (int)(av_clipd(wv[x * UI_WAVE_N / n], 0, 1) * 30 * k) : 3;
        ui_ms_box(sx + x * sw / n, ly - 9 - h, 2, h, x < frac * n ? 255 : 90);
    }
    ui_ms_box(sx, ly, sw, 2, 80);
    ui_ms_box(sx, ly, sw * frac, 2, 255);
    {
        SDL_Rect kn = { sx + (int)(sw * frac) - 6, ly - 5, 12, 12 };
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 255);
        ui_rr_fill(&kn, 6);
    }

    /* previous, play or pause, next, speaker, queue: spread out */
    for (i = 0; i < 4; i++)
        ui_ms_bt[i] = (SDL_Rect){ bx + i * gap - 4, by - 22, 44, 44 };
    spk = bx + 3 * gap + 14;
    hov = ui_hov_x >= 0 && (ui_ms_in(&ui_ms_bt[3], ui_hov_x, ui_hov_y) ||
                            (ui_ms_u > 0.5 && ui_ms_in(&ui_ms_vl, ui_hov_x, ui_hov_y)));
    if (last_vol >= 0 && vol != last_vol)
        vol_until = now + 1200000;
    last_vol = vol;
    if (hov || ui_ms_drag == 2)
        vol_until = now + 900000;
    want = now < vol_until;
    ui_ms_u += (want - ui_ms_u) * (1.0 - exp(-av_clipd((now - t_prev) / 1e6, 0, 0.1) * 16.0));
    if (fabs(want - ui_ms_u) < 0.01)
        ui_ms_u = want;
    t_prev = now;
    ui_ms_anim = want > 0 || ui_ms_u > 0;

    x = bx + 10;
    ui_ms_box(x, by - 9 * k, 3, 18 * k, 255);
    ui_ms_tri(x + 18 * k, by, x + 3, 9 * k);
    x += gap;
    if (is->paused) {
        ui_ms_tri(x + 2, by, x + 20 * k, 12 * k);
    } else {
        ui_ms_box(x + 2, by - 11 * k, 6 * k, 22 * k, 255);
        ui_ms_box(x + 2 + 11 * k, by - 11 * k, 6 * k, 22 * k, 255);
    }
    x += gap;
    ui_ms_tri(x, by, x + 15 * k, 9 * k);
    ui_ms_box(x + 15 * k, by - 9 * k, 3, 18 * k, 255);
    ui_vol_anim(spk, by, 1.1 * k, vol / (double)SDL_MIX_MAXVOLUME, 255);
    ui_ms_vl = (SDL_Rect){ spk + 17 * k, by - 14, (int)(72 * ui_ms_u), 28 };    /* short: a 56 px line */
    if (ui_ms_vl.w > 16)
        ui_vol_line(ui_ms_vl.x + 8, by, ui_ms_vl.w - 16, vol / (double)SDL_MIX_MAXVOLUME, 255);
    x = FFMAX(bx + 4 * gap, ui_ms_vl.x + ui_ms_vl.w + 12);
    ui_ms_bt[4] = (SDL_Rect){ x - 4, by - 22, 44, 44 };
    for (i = 0; i < 3; i++)
        ui_ms_box(x + 8, by - 7 * k + i * 7 * k, (i < 2 ? 20 : 12) * k, 2, 255);
}

'''
a = s.index("static void ui_ms_draw(VideoState *is)\n{")
b = s.index("static void ui_ms_set(VideoState *is, int x)")
s = s[:a] + DRAW + s[b:]
print("ok: music screen layout")
a = s.index("/* v99: the music screen: cover")
s = s[:a] + VOL + s[a:]
print("ok: animated volume")
patch("(x - ui_ms_vl.x - 2) * SDL_MIX_MAXVOLUME / 56", "(x - ui_ms_vl.x - 8) * SDL_MIX_MAXVOLUME / 56", "drag")
patch("ui_spk_icon(68, 20, is ? is->muted : 0, ", "ui_vol_anim(68, 20, 0.85, is && !is->muted ? is->audio_volume / 128.0 : 0, ", "PiP speaker")
patch("ui_spk_icon(L.vx0 - 13, L.ty, is ? is->muted : 0, ", "ui_vol_anim(L.vx0 - 15, L.ty, 0.75, is && !is->muted ? is->audio_volume / 128.0 : 0, ", "PiP slider speaker")
patch("ui_spk_icon(tx + 16, cy, tt->is->muted, ", "ui_vol_anim(tx + 15, cy, 0.7, tt->is->muted ? 0 : tt->is->audio_volume / 128.0, ", "tab speaker")

a = s.index("    ui_icon(UI_IC_VOLUME, spk.x + 6, cy, 18,")
b = s.index("    hot = ui_pb_vdrag || (mx >= bar.x - 8", a)
s = s[:a] + "    ui_vol_anim(spk.x + 14, cy, 0.9, is && !is->muted ? is->audio_volume / 128.0 : 0, is ? (hot ? 255 : 210) : 90);\n\n" + s[b:]
print("ok: Playback panel speaker")
patch("""    if (fill.w > 0)
        ui_pill(&fill);
}

/* A track row:""", """    if (fill.w > 0)
        ui_pill(&fill);
    ui_vol_line(bar.x, cy, bar.w, vol / (double)SDL_MIX_MAXVOLUME, 235);
}

/* A track row:""", "Playback panel knob")
patch("ui_icon(UI_IC_VOLUME, c - 9, cy, 18, 235, 235, 235, is->muted ? 110 : a);",
      "ui_vol_anim(c - 2, cy, 0.9, is->muted ? 0 : is->audio_volume / 128.0, a);", "control bar speaker")
patch("            ui_bar_c(&vb, vfrac, vr, vg, vb_);\n            break;",
      "            ui_vol_line(vb.x, cy, vb.w, is->muted ? 0 : vfrac, 235);\n            break;", "control bar volume")
patch("ui_flow_moving || ui_ms_anim ||", "ui_flow_moving || ui_ms_anim || av_gettime_relative() < ui_vi_until ||", "redraw")
open(P, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("Done: v99b")
