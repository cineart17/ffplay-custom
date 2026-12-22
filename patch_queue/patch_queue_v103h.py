#!/usr/bin/env python3
# v103h: None and Waves backdrops. Run in ~/build/ffmpeg-6.1.1
import sys

P = 'fftools/ffplay.c'
src = open(P, encoding='utf-8').read()
done = skip = fail = 0

def edit(name, old, new):
    global src, done, skip, fail
    if (new and new in src) or (not new and old not in src):
        skip += 1
        print('skip   ', name)
    elif src.count(old) == 1:
        src = src.replace(old, new)
        done += 1
        print('ok     ', name)
    else:
        fail += 1
        print('FAILED ', name)

edit('remember whose sound to trace',
r'''static int ui_fl_scene(int W, int H, double level, int still);    /* v103d */
''',
r'''static int ui_fl_scene(int W, int H, double level, int still);    /* v103d */
static VideoState *ui_scope_is;         /* v103h: the song the Waves backdrop traces (NULL = none) */
''')

edit('the waveform view',
r'''/* One frame of the chosen backdrop, W x H.''',
r'''/* v103h: ffplay's own waveform view, in the theme colour: one trace per channel, filled from its middle line.
   With nothing playing it is a single flat line. */
static void ui_scope(int W, int H, SDL_Color c)
{
    static int start = 0;
    static SDL_Rect bar[4096];
    VideoState *is = ui_scope_is;
    int ch = is ? is->audio_tgt.ch_layout.nb_channels : 1;
    int k, x, n = FFMIN(W, 4096), h, i;

    SDL_SetRenderDrawColor(renderer, c.r, c.g, c.b, 255);
    if (!is || ch < 1) {
        SDL_Rect flat = { 0, H / 2, W, 1 };

        SDL_RenderFillRect(renderer, &flat);
        return;
    }
    if (!is->paused) {                              /* which samples are being heard now (as stock ffplay does) */
        int delay = is->audio_write_buf_size / (2 * ch), best = INT_MIN;

        if (audio_callback_time)
            delay -= (int)((av_gettime_relative() - audio_callback_time) * is->audio_tgt.freq / 1000000);
        delay = FFMAX(delay + 2 * n, n);
        start = compute_mod(is->sample_array_index - delay * ch, SAMPLE_ARRAY_SIZE);
        x = start;
        for (i = 0; i < 1000; i += ch) {            /* begin on a rising edge, so the trace holds still */
            int idx = (SAMPLE_ARRAY_SIZE + x - i) % SAMPLE_ARRAY_SIZE;
            int a = is->sample_array[idx];
            int b = is->sample_array[(idx + 4 * ch) % SAMPLE_ARRAY_SIZE];
            int d = is->sample_array[(idx + 5 * ch) % SAMPLE_ARRAY_SIZE];
            int e = is->sample_array[(idx + 9 * ch) % SAMPLE_ARRAY_SIZE];

            if (best < a - e && (b ^ d) < 0) {
                best = a - e;
                start = idx;
            }
        }
    }
    h = H / ch;
    for (k = 0; k < ch; k++) {
        int mid = k * h + h / 2;

        for (x = 0, i = start + k; x < n; x++, i += ch) {
            int y = (is->sample_array[i % SAMPLE_ARRAY_SIZE] * (h * 9 / 20)) >> 15;

            bar[x] = (SDL_Rect){ x, y < 0 ? mid + y : mid, 1, FFMAX(abs(y), 1) };
        }
        SDL_RenderFillRects(renderer, bar, n);
    }
}

/* One frame of the chosen backdrop, W x H.''')

edit('None and Waves',
r'''    ui_fl_sky(W, H, clock, h, sat, lvl);
''',
r'''    if (cfg_backdrop == 8 || cfg_backdrop == 9) {   /* v103h: None = a plain gradient; Waves = a trace on black */
        SDL_Vertex v[4] = { 0 };
        static const int idx[6] = { 0, 1, 2, 1, 3, 2 };

        for (i = 0; i < 4; i++) {
            v[i].position.x = (float)(i & 1 ? W : 0);
            v[i].position.y = (float)(i & 2 ? H : 0);
            ui_hsv2rgb(h, sat * 0.85, cfg_backdrop == 9 ? 0.0 : (i & 2 ? 0.27 : 0.04), &v[i].color);
        }
        SDL_RenderGeometry(renderer, NULL, v, 4, idx, 6);
        if (cfg_backdrop == 9)
            ui_scope(W, H, pale);
        return 1;
    }
    ui_fl_sky(W, H, clock, h, sat, lvl);
''')

edit('the song behind cover art',
r'''    if (!ui_flow_video(is) && ui_fl_scene(''',
r'''    ui_scope_is = is;
    if (!ui_flow_video(is) && ui_fl_scene(''')

edit('the song without cover art',
r'''    return ui_fl_scene(is->width, is->height, is->level, is->paused);
''',
r'''    ui_scope_is = is;
    return ui_fl_scene(is->width, is->height, is->level, is->paused);
''')

edit('nothing to trace when idle',
r'''        if (!ui_fl_scene(ww, wh, 0.0, 0))
''',
r'''        ui_scope_is = NULL;
        if (!ui_fl_scene(ww, wh, 0.0, 0))
''')

edit('setting range',
r'''&cfg_backdrop, 0, 0, 7, 0,''',
r'''&cfg_backdrop, 0, 0, 9, 0,''')

edit('setting help',
r'''6 = rings, 7 = bars" },''',
r'''6 = rings, 7 = bars, 8 = none, 9 = waves" },''')

edit('nine choices',
r'''#define UI_TH_BD    7
''',
r'''#define UI_TH_BD    9
''')

edit('new names',
r'''"Rings", "Bars" };''',
r'''"Rings", "Bars", "None", "Waves" };''')

if fail:
    sys.exit('FAILED: %d edit(s) did not match, nothing was written' % fail)
if done:
    open(P, 'w', encoding='utf-8').write(src)
print('%d applied, %d already there' % (done, skip))
