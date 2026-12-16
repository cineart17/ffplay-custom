#!/usr/bin/env python3
# v101j: voice-note style bar waveform on the music screen and in the queue view; both seek.
# Run from ~/build/ffmpeg-6.1.1
import sys

P = "fftools/ffplay.c"
s = open(P, encoding="utf-8", errors="surrogateescape").read()
if "ui_vwave" in s:
    sys.exit("Already applied")

def patch(label, old, new):
    global s
    if s.count(old) != 1:
        sys.exit("FAILED (%s): found %d times, nothing written" % (label, s.count(old)))
    s = s.replace(old, new)
    print("ok:", label)

def patch_span(label, start, end, new):
    global s
    if s.count(start) != 1 or s.find(end, s.find(start)) < 0:
        sys.exit("FAILED (%s): anchors not found, nothing written" % label)
    a = s.index(start)
    b = s.index(end, a)
    s = s[:a] + new + s[b:]
    print("ok:", label)

patch_span("bar waveform replaces the live pitch bars",
"static void ui_ms_wave(VideoState *is", "/* v100: lyrics */",
r'''/* v101j: the shape of the track as thin rounded bars; the played part is white, the rest dim. Also the thing to seek with. */
#define UI_WAVE_N 480
static int ui_wave_get(const char *path, float *out);
static SDL_Rect ui_qw_r;                        /* where the queue view's waveform is (w = 0: not shown) */
static int ui_qw_drag;

static void ui_vwave(const char *path, const SDL_Rect *r, double frac, int bw, int pitch, int alpha)
{
    float wv[UI_WAVE_N];
    int have = ui_wave_get(path, wv), n = FFMAX((r->w + pitch - bw) / pitch, 1), i, j;

    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    for (i = 0; i < n; i++) {
        int a = i * UI_WAVE_N / n, b = FFMIN(FFMAX((i + 1) * UI_WAVE_N / n, a + 1), UI_WAVE_N), h;
        double v = 0.0;
        SDL_Rect t;

        if (have) {
            for (j = a; j < b; j++)
                v += wv[j];
            v = pow(av_clipd(v / (b - a), 0.0, 1.0), 1.6);      /* more difference between quiet and loud */
        }
        h = bw * 2 + (int)(v * FFMAX(r->h - bw * 2, 0));
        t = (SDL_Rect){ r->x + i * pitch, r->y + (r->h - h) / 2, bw, h };
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, ((i + 0.5) / n <= frac ? 255 : 90) * alpha / 255);
        ui_rr_fill(&t, bw / 2);
    }
}

''')

patch("music screen: seek area",
"    ui_ms_sk = (SDL_Rect){ sx, ly - 8, sw, 22 };\n",
"    ui_ms_sk = (SDL_Rect){ sx, ly - (int)(17 * k) - 4, sw, (int)(34 * k) + 8 };\n")

patch_span("music screen: one waveform, no filled seek line",
"    ui_ms_wave(is, sx, ly - 10, sw, 36 * k);\n", "    /* previous, play or pause, next, speaker, queue: spread out */",
'''    {
        SDL_Rect t = { sx, ly - (int)(17 * k), sw, (int)(34 * k) };

        ui_vwave(path, &t, frac, 3, 7, 255);
    }

''')

patch_span("queue view: taller bar waveform",
"        if (bars_ok) {                                  /* one smooth shape,", "    ui_flow_B = B;\n",
'''        if (bars_ok) {                                  /* v101j: rounded bars, to seek with */
            static double wkeep = 0.0;                  /* the last good time, for the moments the clock has none */
            double wpos = get_master_clock(is), wdur = is->ic ? is->ic->duration / (double)AV_TIME_BASE : 0.0, wfrac = 0.0;
            int hh = av_clip(maxh, 6, 96);

            if (isnan(wpos))
                wpos = wkeep;
            else
                wkeep = wpos;
            if (is->ic && is->ic->start_time != AV_NOPTS_VALUE)
                wpos -= is->ic->start_time / (double)AV_TIME_BASE;
            if (wdur > 0.0)
                wfrac = av_clipd(wpos / wdur, 0.0, 1.0);
            if (wdur > 0.0 && av_gettime_relative() - ui_ms_seek_t < 700000 && fabs(wfrac - ui_ms_seek_f) > 0.01)
                wfrac = ui_ms_seek_f;                   /* a seek is on its way */
            ui_qw_r = (SDL_Rect){ x0, mid - hh / 2, span, hh };
            ui_vwave(q_items[q_pos], &ui_qw_r, wfrac, 4, 9, nal);
            if (lab_w) {                                /* the time played on the left, the time left on the right */
                char t1[32], t2[32];
                int e1 = (int)FFMAX(wpos, 0.0), e2 = (int)FFMAX(wdur - wpos, 0.0);

                if (e1 >= 3600)
                    snprintf(t1, sizeof(t1), "%d:%02d:%02d", e1 / 3600, e1 / 60 % 60, e1 % 60);
                else
                    snprintf(t1, sizeof(t1), "%d:%02d", e1 / 60, e1 % 60);
                if (e2 >= 3600)
                    snprintf(t2, sizeof(t2), "%d:%02d:%02d", e2 / 3600, e2 / 60 % 60, e2 % 60);
                else
                    snprintf(t2, sizeof(t2), "%d:%02d", e2 / 60, e2 % 60);
                ui_label_c(24 + lab_w / 2, mid, t1, 15, 235, 235, 235, nal);
                ui_label_c(W - 24 - lab_w / 2, mid, t2, 15, 235, 235, 235, nal);
            }
        }
    }
''')

patch("queue view: forget the old waveform place each drawing",
"    ui_sf_lift_px = 0;\n    ui_flow_vmode = ui_flow_video(is);",
"    ui_sf_lift_px = 0;\n    ui_qw_r.w = 0;\n    ui_flow_vmode = ui_flow_video(is);")

patch("queue view: click and drag to seek",
"    if (ui_ms_on && ui_ms_mouse(is, ev))\n        return 1;\n",
'''    if (ui_ms_on && ui_ms_mouse(is, ev))
        return 1;

    if (ev->type == SDL_MOUSEBUTTONUP && ui_qw_drag) {
        ui_qw_drag = 0;
        return 1;
    }
    {
        int down = ev->type == SDL_MOUSEBUTTONDOWN && ev->button.button == SDL_BUTTON_LEFT &&
                   ui_qw_r.w > 0 && !ui_ms_on && ui_flow_on(is) && !ui_tv_on(is) &&
                   !ui_menu_open && !ui_prefs_open && !ui_q_open && !ui_info_open && !ui_ctx_open &&
                   ev->button.x >= ui_qw_r.x && ev->button.x < ui_qw_r.x + ui_qw_r.w &&
                   ev->button.y >= ui_qw_r.y - 4 && ev->button.y < ui_qw_r.y + ui_qw_r.h + 4;

        if (down || (ev->type == SDL_MOUSEMOTION && ui_qw_drag)) {
            if (down)
                ui_qw_drag = 1;
            if (is->ic && is->ic->duration > 0) {
                int mx = down ? ev->button.x : ev->motion.x;
                int64_t start = is->ic->start_time != AV_NOPTS_VALUE ? is->ic->start_time : 0;

                ui_ms_seek_f = av_clipd((mx - ui_qw_r.x) / (double)ui_qw_r.w, 0, 0.995);
                ui_ms_seek_t = av_gettime_relative();
                stream_seek(is, start + (int64_t)(ui_ms_seek_f * is->ic->duration), 0, 0);
            }
            is->force_refresh = 1;
            return 1;
        }
    }
''')

open(P, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("Done: v101j")
