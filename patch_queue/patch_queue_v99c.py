#!/usr/bin/env python3
# v99c: music screen polish and the end-of-queue switch. Run from ~/build/ffmpeg-6.1.1
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8", errors="surrogateescape").read()
if "ui_ms_fade" in s:
    sys.exit("Already applied")
if "ui_vol_anim" not in s:
    sys.exit("Apply v99b first")

def patch(old, new, label):
    global s
    n = s.count(old)
    if n != 1:
        sys.exit("FAILED (%s): found %d times, nothing written" % (label, n))
    s = s.replace(old, new)
    print("ok:", label)

def span(start, end, new, label):
    global s
    if s.count(start) != 1 or end not in s[s.index(start):]:
        sys.exit("FAILED (%s), nothing written" % label)
    a = s.index(start)
    s = s[:a] + new + s[s.index(end, a):]
    print("ok:", label)

patch("static void ui_ms_draw(VideoState *is);\n", """static void ui_ms_draw(VideoState *is);
static void ui_ms_fade(void);                   /* v99c */
static SDL_Texture *ui_ms_snap;
static int ui_ms_want_snap;
static int64_t ui_ms_snap_t;
""", "declarations")

# volume sliders: the fill-in bar, no knob
span("static void ui_vol_line(int x, int cy, int len, double frac, int a)\n{", "/* v99: the music screen: cover",
r'''static void ui_vol_line(int x, int cy, int len, double frac, int a)
{
    SDL_Rect t = { x, cy - 3, len, 6 };
    int r, g, b;

    ui_col_pick(cfg_volc, &r, &g, &b);
    ui_bar_c(&t, frac, r, g, b);
}

''', "fill-in volume sliders")
patch("    ui_vol_line(bar.x, cy, bar.w, vol / (double)SDL_MIX_MAXVOLUME, 235);\n", "", "Playback panel knob off")

# live waveform
patch("static void ui_ms_draw(VideoState *is)\n{\n", r'''static double ui_ms_seek_f;
static int64_t ui_ms_seek_t;

static void ui_ms_wave(VideoState *is, int x0, int base, int w, int hmax)
{
    static float lv[160];
    int ch = FFMAX(is->audio_tgt.ch_layout.nb_channels, 1), n = av_clip(w / 7, 1, 160), b, i;
    int from = is->sample_array_index - is->audio_hw_buf_size / 2 - 1024 * ch;

    from -= ((from % ch) + ch) % ch;
    for (b = 0; b < n; b++) {                   /* the strength of one pitch each, low to high */
        double hz = 60.0 * pow(200.0, b / (double)n), c = 2.0 * cos(2.0 * M_PI * hz / FFMAX(is->audio_tgt.freq, 8000));
        double q1 = 0, q2 = 0, v = 0;

        if (!is->paused) {
            for (i = 0; i < 1024; i++) {
                int at = (from + i * ch) % SAMPLE_ARRAY_SIZE;
                double q = c * q1 - q2 + is->sample_array[at < 0 ? at + SAMPLE_ARRAY_SIZE : at] / 32768.0;
                q2 = q1;
                q1 = q;
            }
            v = av_clipd(sqrt(FFMAX(q1 * q1 + q2 * q2 - c * q1 * q2, 0)) / 1024 * 4 * (1 + b * 3.0 / n), 0, 1);
            v = sqrt(v);
        }
        lv[b] += (v - lv[b]) * (v > lv[b] ? 0.6 : 0.18);
        i = 3 + (int)(lv[b] * hmax);
        ui_ms_box(x0 + b * w / n, base - i, 2, i, 150);
    }
}

static void ui_ms_draw(VideoState *is)
{
''', "live waveform")
patch("    int tx = tall ? cx : W / 2, tw = tall ? W - 2 * cx : W * 43 / 100;\n",
      "    int tc = tall ? W / 2 : (cx + side + W) / 2, tw = tall ? W - 2 * cx : (W - cx - side) * 8 / 10, tx;\n", "centre column")
patch("bx = tx + (tall ? 0 : W / 200);", "bx;", "button origin")
patch("    float wv[UI_WAVE_N];\n\n    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);\n    {\n        SDL_Rect r = { cx, cy, side, side };",
      "\n    tx = tc - tw / 2;\n    bx = tc - 2 * gap - 14;\n    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);\n    {\n        SDL_Rect r = { cx, cy, side, side };", "positions")
patch("ui_label(tx, ty, name, px,", "ui_label_c(tc, ty, name, px,", "title centred")
patch("ui_label(tx, ty + px * 5 / 4, sub,", "ui_label_c(tc, ty + px * 5 / 4, sub,", "artist centred")
patch("ui_label(tx, ty + px * 3, sub,", "ui_label_c(tc, ty + px * 3, sub,", "track centred")
span("    /* the waveform, and the seek line with its knob below it */\n", "    /* previous, play or pause, next, speaker, queue: spread out */\n",
r'''    /* the live waveform (only a picture), and the seek bar below it */
    ui_ms_sk = (SDL_Rect){ sx, ly - 8, sw, 22 };
    frac = dur > 0 && !isnan(pos) ? av_clipd((pos - is->ic->start_time / (double)AV_TIME_BASE) / dur, 0, 1) : -1;
    if (now - ui_ms_seek_t < 700000 && (frac < 0 || fabs(frac - ui_ms_seek_f) > 0.01))
        frac = ui_ms_seek_f;                    /* a seek is on its way: stay where it was asked for */
    frac = FFMAX(frac, 0);
    ui_ms_wave(is, sx, ly - 10, sw, 36 * k);
    {
        SDL_Rect t = { sx, ly, sw, 6 };
        int r, g, b;

        ui_col_pick(cfg_seekc, &r, &g, &b);
        ui_bar_c(&t, frac, r, g, b);
    }

''', "seek bar")
patch("        stream_seek(is, start + (int64_t)(f * is->ic->duration), 0, 0);\n",
      "        ui_ms_seek_f = f;\n        ui_ms_seek_t = av_gettime_relative();\n        stream_seek(is, start + (int64_t)(f * is->ic->duration), 0, 0);\n", "hold seek")

# smooth way to the queue: a picture of the music screen fades and grows away
patch("""        SDL_Event k = { 0 };
        k.type = SDL_KEYDOWN;
        k.key.windowID = ev->button.windowID;
        k.key.keysym.sym = SDLK_TAB;
        SDL_PushEvent(&k);
""", "        ui_ms_want_snap = 1;\n", "queue click")
patch("static void ui_ms_set(VideoState *is, int x)\n{", r'''static void ui_ms_fade(void)
{
    int w, h;
    double t;
    SDL_Rect d;

    SDL_GetRendererOutputSize(renderer, &w, &h);
    if (ui_ms_want_snap) {                      /* take the picture, then open the queue under it */
        SDL_Surface *sf = SDL_CreateRGBSurfaceWithFormat(0, w, h, 32, SDL_PIXELFORMAT_ARGB8888);
        SDL_Event k = { 0 };

        ui_ms_want_snap = 0;
        if (ui_ms_snap)
            SDL_DestroyTexture(ui_ms_snap);
        ui_ms_snap = NULL;
        if (sf && !SDL_RenderReadPixels(renderer, NULL, SDL_PIXELFORMAT_ARGB8888, sf->pixels, sf->pitch))
            ui_ms_snap = SDL_CreateTextureFromSurface(renderer, sf);
        SDL_FreeSurface(sf);
        ui_ms_snap_t = 0;
        ui_vi_until = av_gettime_relative() + 600000;
        k.type = SDL_KEYDOWN;
        k.key.windowID = SDL_GetWindowID(SDL_RenderGetWindow(renderer));
        k.key.keysym.sym = SDLK_TAB;
        SDL_PushEvent(&k);
        return;
    }
    if (!ui_ms_snap || ui_ms_on)
        return;
    if (!ui_ms_snap_t)
        ui_ms_snap_t = av_gettime_relative();
    t = (av_gettime_relative() - ui_ms_snap_t) / 320000.0;
    if (t >= 1) {
        SDL_DestroyTexture(ui_ms_snap);
        ui_ms_snap = NULL;
        return;
    }
    t = t * t * (3 - 2 * t);
    d = (SDL_Rect){ -w * t * 0.04, -h * t * 0.04, w * (1 + t * 0.08), h * (1 + t * 0.08) };
    SDL_SetTextureBlendMode(ui_ms_snap, SDL_BLENDMODE_BLEND);
    SDL_SetTextureAlphaMod(ui_ms_snap, 255 * (1 - t));
    SDL_RenderCopy(renderer, ui_ms_snap, NULL, &d);
}

static void ui_ms_set(VideoState *is, int x)
{''', "queue fade")
patch("        ui_flow_draw(is);\n    if (is)\n        ui_draw(is);\n", "        ui_flow_draw(is);\n    if (is)\n        ui_draw(is);\n    if (is)\n        ui_ms_fade();\n", "fade drawn")

# live samples while the music screen shows
a = "if (is->show_mode != SHOW_MODE_VIDEO)\n                   update_sample_display"
patch(a, a.replace("SHOW_MODE_VIDEO)", "SHOW_MODE_VIDEO || ui_ms_on)"), "sample capture")

# end of queue: a switch of the tab, last in the Playback panel, gone from Preferences
patch('      "End-of-queue action", SC_PLAYBACK, 5 },\n', "      NULL },\n", "not in Preferences")
span("static int ui_end_action(const Tab *t)\n{", "static int ui_end_action_cur(void)              /* v97b */",
"""static int ui_end_action(const Tab *t)
{
    if (!t->end_over)
        return 0;                               /* v99c: off: stay */
    return cfg_tabs && ui_ntabs > 1 ? 1 : 2;    /* on: close this tab, or quit if it is the only one */
}

""", "end action")
patch("        cur_tab->end_over = (ui_end_action_cur() + 1) % 3 + 1;     /* v97b: from what is shown to the next one */\n",
      "        cur_tab->end_over = !cur_tab->end_over;\n        cfg_queue_end = cur_tab->end_over;\n", "switch")
span("    if (i == 0) {                                   /* v97: When the queue ends: a choice of three", "    sw.w = 40;\n", "", "drawn as on/off")
patch("static const int shown[4] = { 0, 1, 3, 4 };", "static const int shown[4] = { 1, 3, 4, 0 };", "last row")
patch("            ui_pb_add(r, &n, UI_PB_OPT, shown[i], UI_PB_ROW);\n        }\n    }\n",
      "            ui_pb_add(r, &n, UI_PB_OPT, shown[i], UI_PB_ROW);\n        }\n    } else {\n        ui_pb_add(r, &n, UI_PB_OPT, 0, UI_PB_ROW);\n    }\n", "classic layout")
patch("ui_label(r->x + 20, cy, ui_tabopt_name(i), 18,",
      'ui_label(r->x + 20, cy, i ? ui_tabopt_name(i) : cfg_tabs && ui_ntabs > 1 ? "Close tab at the end of the queue" : "Quit at the end of queue", 18,', "label")
patch("    t->end_over = 0;                            /* v97: a new tab follows Preferences for the end of its queue */\n",
      "    t->end_over = cfg_queue_end > 0;            /* v99c: the value last set */\n", "new tabs")
patch("    ui_tabs[0].pip_cont = cfg_tab_pip_cont;         /* v96b */\n",
      "    ui_tabs[0].pip_cont = cfg_tab_pip_cont;         /* v96b */\n    ui_tabs[0].end_over = cfg_queue_end > 0;        /* v99c */\n", "first tab")
open(P, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("Done: v99c")
