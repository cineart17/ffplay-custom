#!/usr/bin/env python3
# patch_queue_v101.py : ffplay-custom v101, the equaliser (on top of v100n).
#
# Ten equalizer filters (31 Hz to 16 kHz, one octave wide, +/-12 dB) sit at the start of the audio filter graph, behind a volume
# filter that lowers the level by the highest point of the curve. The gains are sent to the running filters as commands (no rebuild). The
# on/off switch rebuilds the graph once. The card is a third mode of the Playback side panel: Playback > Equaliser.
#
# Run it in ~/build/ffmpeg-6.1.1 (or give the path of ffplay.c as the first argument).
# Every edit() says "ok" (done now), "already there" (done before) or "FAILED" (nothing is written then).
import os
import sys

SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/build/ffmpeg-6.1.1/fftools/ffplay.c")
src = open(SRC, encoding="utf-8").read()
done = 0
failed = 0


def edit(name, old, new):
    global src, done, failed
    if new in src:
        print("already there  " + name)
        return
    n = src.count(old)
    if n != 1:
        print("FAILED         %s (the old text was found %d times)" % (name, n))
        failed += 1
        return
    src = src.replace(old, new, 1)
    done += 1
    print("ok             " + name)


# ---------------------------------------------------------------------------------------------------------------------------
# 1. The settings: on/off, the preset, the gains now and the last custom curve
# ---------------------------------------------------------------------------------------------------------------------------
edit("settings variables",
     r'''static int     cfg_show_lyrics = 1;''',
     r'''static int     cfg_eq_on = 0;               /* v101: 1 = the equaliser is in the audio filter graph */
static int     cfg_eq_preset = 0;           /* v101: 0 Flat, 1 Bass boost, 2 Vocal, 3 Treble, 4 Loudness, 5 Custom */
static char    cfg_eq_gains[96] = "";       /* v101: the ten gains now, in tenths of a dB, as text */
static char    cfg_eq_custom[96] = "";      /* v101: the last custom curve, in the same form */
static int     cfg_show_lyrics = 1;''')

edit("settings table",
     r'''    { "tab_resume", ST_BOOL, &cfg_tab_resume, 1, 0, 1, 0,''',
     r'''    { "eq_on", ST_BOOL, &cfg_eq_on, 0, 0, 1, 0,
      "v101: 1 = the equaliser is on (Playback panel, Equaliser row)" },
    { "eq_preset", ST_INT, &cfg_eq_preset, 0, 0, 5, 0,
      "v101: the equaliser preset: 0 = Flat, 1 = Bass boost, 2 = Vocal, 3 = Treble, 4 = Loudness, 5 = Custom" },
    { "eq_gains", ST_STR, cfg_eq_gains, 0, 0, 0, sizeof(cfg_eq_gains),
      "v101: the ten equaliser gains now (31 Hz to 16 kHz), in tenths of a dB (-120 to 120)" },
    { "eq_custom", ST_STR, cfg_eq_custom, 0, 0, 0, sizeof(cfg_eq_custom),
      "v101: the last custom equaliser curve, in the same form" },
    { "tab_resume", ST_BOOL, &cfg_tab_resume, 1, 0, 1, 0,''')

# ---------------------------------------------------------------------------------------------------------------------------
# 2. What each stream remembers about its own graph
# ---------------------------------------------------------------------------------------------------------------------------
edit("VideoState fields",
     r'''    double tempo_now;           /* v93: the speed of the audio that plays now (the clocks run at this speed) */
''',
     r'''    double tempo_now;           /* v93: the speed of the audio that plays now (the clocks run at this speed) */
    int eq_has;                 /* v101: which of the ten bands are in the graph (a bit each; a band above half the sample rate is left out) */
    int eq_rev;                 /* v101: the gains the graph has were the ones of this count (ui_eq_rev) */
    int eq_built;               /* v101: 1 = the graph was built with the equaliser in it */
''')

# ---------------------------------------------------------------------------------------------------------------------------
# 3. The engine: gains, presets, the filter text, and the commands to the running filters
# ---------------------------------------------------------------------------------------------------------------------------
ENGINE = r'''/* ----- v101: the equaliser. Ten bands in the audio filter graph (an equalizer filter each, one octave wide) behind a volume filter
   that lowers the level by the highest point of the curve. The gains are whole numbers in tenths of a dB (-120 to 120).
   A gain that changes while the sound plays is sent to the running filters as a command by the audio thread of each stream
   (the filter graph is only touched by that thread): no rebuild, no click. Only the On / Off switch rebuilds the graph. ----- */
#define UI_EQ_N 10
#define UI_EQ_MAX 120                   /* 12 dB, in tenths */
static const int ui_eq_hz[UI_EQ_N] = { 31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000 };
static const char *const ui_eq_hz_name[UI_EQ_N] = { "31", "62", "125", "250", "500", "1k", "2k", "4k", "8k", "16k" };
static const char *const ui_eq_preset_name[6] = { "Flat", "Bass boost", "Vocal", "Treble", "Loudness", "Custom" };
static const int ui_eq_preset_gain[5][UI_EQ_N] = {
    {   0,   0,   0,   0,   0,   0,   0,   0,   0,   0 },      /* Flat */
    {  50,  50,  40,  20,  10,   0,   0,   0,   0,   0 },      /* Bass boost */
    { -20, -20, -10,   0,  20,  30,  30,  20,   0, -10 },      /* Vocal */
    { -10, -10,   0,   0,   0,  10,  20,  40,  50,  50 },      /* Treble */
    {  50,  40,  20,   0, -10, -10,   0,  20,  40,  40 },      /* Loudness */
};
static int ui_eq_g[UI_EQ_N];            /* the gains now */
static int ui_eq_cu[UI_EQ_N];           /* the last custom curve */
static int ui_eq_ready = 0;
static volatile int ui_eq_rev = 0;      /* counts up with every change of a gain: each audio thread sends the new gains on */

static void ui_eq_parse(const char *s, int *g)      /* up to ten numbers in a text (a missing one stays 0) */
{
    int i;

    for (i = 0; i < UI_EQ_N; i++) {
        char *e;
        long v = strtol(s, &e, 10);

        if (e == s)
            break;
        g[i] = av_clip((int)v, -UI_EQ_MAX, UI_EQ_MAX);
        s = e;
    }
}

static void ui_eq_init(void)            /* the saved text becomes numbers (once) */
{
    int i;

    if (ui_eq_ready)
        return;
    for (i = 0; i < UI_EQ_N; i++)
        ui_eq_g[i] = ui_eq_cu[i] = 0;
    ui_eq_parse(cfg_eq_gains, ui_eq_g);
    ui_eq_parse(cfg_eq_custom, ui_eq_cu);
    cfg_eq_preset = av_clip(cfg_eq_preset, 0, 5);
    ui_eq_ready = 1;
}

static void ui_eq_store(void)           /* the numbers become text and the settings are saved */
{
    int i, n;

    cfg_eq_gains[0] = 0;
    cfg_eq_custom[0] = 0;
    for (i = 0; i < UI_EQ_N; i++) {
        n = (int)strlen(cfg_eq_gains);
        snprintf(cfg_eq_gains + n, sizeof(cfg_eq_gains) - n, "%s%d", i ? " " : "", ui_eq_g[i]);
        n = (int)strlen(cfg_eq_custom);
        snprintf(cfg_eq_custom + n, sizeof(cfg_eq_custom) - n, "%s%d", i ? " " : "", ui_eq_cu[i]);
    }
    settings_save();
}

static void ui_eq_set_preset(int k)     /* a preset: its curve is the curve now (Custom brings back the last custom one) */
{
    int i;

    ui_eq_init();
    k = av_clip(k, 0, 5);
    for (i = 0; i < UI_EQ_N; i++)
        ui_eq_g[i] = k == 5 ? ui_eq_cu[i] : ui_eq_preset_gain[k][i];
    cfg_eq_preset = k;
    cfg_eq_on = 1;                      /* choosing a preset switches the equaliser on */
    ui_eq_rev++;
    ui_eq_store();
}

static void ui_eq_edit(void)            /* a band was moved by hand: the curve is the custom curve now */
{
    int i;

    for (i = 0; i < UI_EQ_N; i++)
        ui_eq_cu[i] = ui_eq_g[i];
    cfg_eq_preset = 5;
    cfg_eq_on = 1;                      /* so does moving a band */
    ui_eq_rev++;
}

/* in dB: the level goes down by the highest point of the whole curve. Neighbouring bands add up, so the largest single boost is
   not enough. The curve is worked out like the equalizer filter does it (a peaking biquad, one octave wide). */
static double ui_eq_preamp(int has, int rate)
{
    double top = 0.0, lo = log(20.0), hi = log(FFMAX(rate * 0.49, 100.0));
    int i, k;

    for (k = 0; k <= 240; k++) {
        double w = 2.0 * M_PI * exp(lo + (hi - lo) * k / 240.0) / rate, db = 0.0;

        for (i = 0; i < UI_EQ_N; i++) {
            double w0, al, A, b0, b2, a0, a2, c1, num, den;

            if (!(has & (1 << i)) || !ui_eq_g[i])
                continue;
            w0 = 2.0 * M_PI * ui_eq_hz[i] / rate;
            al = sin(w0) * sinh(M_LN2 / 2.0 * w0 / sin(w0));
            A = pow(10.0, ui_eq_g[i] / 400.0);
            b0 = 1.0 + al * A;
            b2 = 1.0 - al * A;
            a0 = 1.0 + al / A;
            a2 = 1.0 - al / A;
            c1 = -2.0 * cos(w0);
            num = b0 * b0 + c1 * c1 + b2 * b2 + 2.0 * c1 * (b0 + b2) * cos(w) + 2.0 * b0 * b2 * cos(2.0 * w);
            den = a0 * a0 + c1 * c1 + a2 * a2 + 2.0 * c1 * (a0 + a2) * cos(w) + 2.0 * a0 * a2 * cos(2.0 * w);
            db += 10.0 * log10(num / den);
        }
        top = FFMAX(top, db);
    }
    return -top;
}

/* The filters for the graph: the preamp, then the bands that fit under half the sample rate (is->eq_has says which) */
static void ui_eq_chain(VideoState *is, char *out, size_t size)
{
    int i, n;

    ui_eq_init();
    is->eq_rev = ui_eq_rev;             /* read before the gains: a change in between is sent on with the next frame */
    is->eq_has = 0;
    for (i = 0; i < UI_EQ_N; i++)
        if (ui_eq_hz[i] < is->audio_filter_src.freq * 0.45)
            is->eq_has |= 1 << i;
    snprintf(out, size, "volume=%.1fdB", ui_eq_preamp(is->eq_has, is->audio_filter_src.freq));
    for (i = 0; i < UI_EQ_N; i++) {
        if (ui_eq_hz[i] >= is->audio_filter_src.freq * 0.45)
            continue;
        n = (int)strlen(out);
        snprintf(out + n, size - n, ",equalizer=f=%d:t=o:w=1:g=%.1f", ui_eq_hz[i], ui_eq_g[i] / 10.0);
    }
}

/* The audio thread: the gains that changed go to the filters that run. The first volume filter of the graph is our preamp, the
   equalizer filters come in the order of the bands. */
static void ui_eq_apply(VideoState *is)
{
    int i, k = 0, got_vol = 0;
    char val[32], res[64];

    is->eq_rev = ui_eq_rev;
    if (!is->agraph || !is->eq_has)
        return;
    for (i = 0; i < (int)is->agraph->nb_filters; i++) {
        AVFilterContext *f = is->agraph->filters[i];

        if (!got_vol && !strcmp(f->filter->name, "volume")) {
            got_vol = 1;
            snprintf(val, sizeof(val), "%.1fdB", ui_eq_preamp(is->eq_has, is->audio_filter_src.freq));
            avfilter_graph_send_command(is->agraph, f->name, "volume", val, res, sizeof(res), 0);
        } else if (!strcmp(f->filter->name, "equalizer")) {
            while (k < UI_EQ_N && !(is->eq_has & (1 << k)))
                k++;
            if (k >= UI_EQ_N)
                break;
            snprintf(val, sizeof(val), "%.1f", ui_eq_g[k] / 10.0);
            avfilter_graph_send_command(is->agraph, f->name, "gain", val, res, sizeof(res), 0);
            k++;
        }
    }
}

/* The text of the whole chain: the equaliser, the user's own filters (-af), then the speed */
static const char *ui_af_chain(char *chain, size_t size, const char *eq, const char *user, double tempo)
{
    chain[0] = 0;
    if (eq && eq[0])
        av_strlcatf(chain, size, "%s", eq);
    if (user && user[0])
        av_strlcatf(chain, size, "%s%s", chain[0] ? "," : "", user);
    if (fabs(tempo - 1.0) > 0.001)
        av_strlcatf(chain, size, "%satempo=%.4f", chain[0] ? "," : "", tempo);
    return chain[0] ? chain : user;
}

'''
edit("engine", r'''/* ----- v92: the rows of the Playback panel, top to bottom.''', ENGINE + r'''/* ----- v92: the rows of the Playback panel, top to bottom.''')

# ---------------------------------------------------------------------------------------------------------------------------
# 4. The audio thread: build the chain with the equaliser, rebuild on the switch, send changed gains on
# ---------------------------------------------------------------------------------------------------------------------------
edit("audio thread: rebuild on the switch",
     r'''                    is->auddec.pkt_serial               != last_serial ||
''',
     r'''                    is->auddec.pkt_serial               != last_serial ||
                    (cfg_eq_on != 0) != is->eq_built ||                            /* v101: the equaliser was switched */
''')

edit("audio thread: the chain",
     r'''                    {                           /* v93: atempo at the end of the user's filters when the speed is not 1 */
                        char chain[1024];
                        double tempo = is->play_speed > 0.0 ? is->play_speed : 1.0;
                        const char *use = afilters;

                        if (fabs(tempo - 1.0) > 0.001) {
                            snprintf(chain, sizeof(chain), "%s%satempo=%.4f", afilters ? afilters : "", afilters ? "," : "", tempo);
                            use = chain;
                        }
                        ret = configure_audio_filters(is, use, 1);
                        if (ret < 0 && use != afilters) {       /* no atempo in this build: normal speed */
                            tempo = 1.0;
                            is->play_speed = 1.0;
                            ret = configure_audio_filters(is, afilters, 1);
                        }
                        if (ret < 0)
                            goto the_end;
                        is->tempo_graph = tempo;
                        is->tempo_start = NAN;
                    }''',
     r'''                    {                           /* v93: atempo at the end of the user's filters when the speed is not 1. v101: the equaliser at the start */
                        char chain[2048], eqc[640];
                        double tempo = is->play_speed > 0.0 ? is->play_speed : 1.0;
                        const char *use;
                        int want_eq = cfg_eq_on != 0;

                        eqc[0] = 0;
                        is->eq_has = 0;
                        if (want_eq)
                            ui_eq_chain(is, eqc, sizeof(eqc));
                        use = ui_af_chain(chain, sizeof(chain), eqc, afilters, tempo);
                        ret = configure_audio_filters(is, use, 1);
                        if (ret < 0 && eqc[0]) {                /* v101: no equalizer filter in this build: the sound goes on without it */
                            eqc[0] = 0;
                            is->eq_has = 0;
                            use = ui_af_chain(chain, sizeof(chain), eqc, afilters, tempo);
                            ret = configure_audio_filters(is, use, 1);
                        }
                        if (ret < 0 && fabs(tempo - 1.0) > 0.001) {     /* no atempo in this build: normal speed */
                            tempo = 1.0;
                            is->play_speed = 1.0;
                            ret = configure_audio_filters(is, afilters, 1);
                        }
                        if (ret < 0)
                            goto the_end;
                        is->eq_built = want_eq;                 /* (also when it had to be left out: no rebuild again and again) */
                        is->tempo_graph = tempo;
                        is->tempo_start = NAN;
                    }''')

edit("audio thread: send the gains on",
     r'''            if ((ret = av_buffersrc_add_frame(is->in_audio_filter, frame)) < 0)
                goto the_end;
''',
     r'''            if (is->eq_has && is->eq_rev != ui_eq_rev)          /* v101: a gain was moved: the running filters get it as a command */
                ui_eq_apply(is);

            if ((ret = av_buffersrc_add_frame(is->in_audio_filter, frame)) < 0)
                goto the_end;
''')

# ---------------------------------------------------------------------------------------------------------------------------
# 5. The Playback panel: the Equaliser row, and the equaliser card as a third mode of the same side panel
# ---------------------------------------------------------------------------------------------------------------------------
edit("panel: more rows fit",
     r'''#define UI_PB_MAXR  18''',
     r'''#define UI_PB_MAXR  20''')

edit("panel: row types",
     r'''UI_PB_STPICK, UI_PB_STLOAD };''',
     r'''UI_PB_STPICK, UI_PB_STLOAD,
       UI_PB_EQROW, UI_PB_EQHEAD, UI_PB_EQPRE, UI_PB_EQBANDS, UI_PB_EQBACK };      /* v101: the Equaliser row, and the rows of its card */''')

edit("panel: the rows of the card",
     r'''    if (ui_info_mode == 2) {                    /* v100g: the Subtitles panel: Off, the tracks inside, the files */''',
     r'''    if (ui_info_mode == 3) {                    /* v101: the equaliser: the switch, the presets, the ten bands */
        int wh;

        SDL_GetWindowSize(cur_tab->window, NULL, &wh);
        ui_pb_add(r, &n, UI_PB_EQHEAD, 0, UI_PB_ROW);
        ui_pb_add(r, &n, UI_PB_EQPRE, 0, 36);
        ui_pb_add(r, &n, UI_PB_EQPRE, 1, 36);
        ui_pb_add(r, &n, UI_PB_EQBANDS, 0, av_clip(wh - 16 - 2 * UI_I_PAD - 2 * UI_PB_ROW - 72, 110, 230));     /* shorter in a short window */
        ui_pb_add(r, &n, UI_PB_EQBACK, 0, UI_PB_ROW);
        return n;
    }
    if (ui_info_mode == 2) {                    /* v100g: the Subtitles panel: Off, the tracks inside, the files */''')

edit("panel: the Equaliser row",
     r'''    ui_pb_add(r, &n, UI_PB_SLEEP, 1, UI_PB_ROW);
    ui_pb_add(r, &n, UI_PB_TRANSPORT, 0, UI_PB_TRANS);''',
     r'''    ui_pb_add(r, &n, UI_PB_SLEEP, 1, UI_PB_ROW);
    ui_pb_add(r, &n, UI_PB_EQROW, 0, UI_PB_ROW);            /* v101 */
    ui_pb_add(r, &n, UI_PB_TRANSPORT, 0, UI_PB_TRANS);''')

edit("menu: Playback stays lit in the card",
     r'''(id == UI_ROW_PLAY && ui_info_open && ui_info_mode == 1)''',
     r'''(id == UI_ROW_PLAY && ui_info_open && (ui_info_mode == 1 || ui_info_mode == 3))''')

edit("menu: the card stays open on the idle screen",
     r'''    else if (ui_info_mode != 1)
        ui_info_open = 0;''',
     r'''    else if (ui_info_mode != 1 && ui_info_mode != 3)
        ui_info_open = 0;''')

# ---------------------------------------------------------------------------------------------------------------------------
# 6. Drawing and clicking the card
# ---------------------------------------------------------------------------------------------------------------------------
UI = r'''/* ----- v101: the equaliser card (a mode of the Playback side panel). Bars have no knobs: a thin track, a lighter fill from the 0 dB
   line, the track thickens under the mouse. A band snaps to whole dB with a detent at 0 (Shift: 0.1 dB); Ctrl moves the
   neighbours as a bell; a double click puts one band back to 0. ----- */
static int ui_eq_drag = -1;             /* the band being dragged (-1 = none) */
static int ui_eq_base[UI_EQ_N];         /* the curve when the drag began: the bell is made from it */
static int ui_eq_clicks = 1;            /* how many clicks the mouse button went down with (2 = a double click) */

static void ui_eq_geom(const SDL_Rect *r, int *x0, int *cw, int *top, int *bot)     /* the room of the ten bars in the row */
{
    *x0 = r->x + 20;
    *cw = (r->w - 40) / UI_EQ_N;
    *top = r->y + 26;                   /* the dB numbers sit above, the Hz names below */
    *bot = r->y + r->h - 24;
}

static int ui_eq_band_at(const SDL_Rect *r, int x)
{
    int x0, cw, top, bot;

    ui_eq_geom(r, &x0, &cw, &top, &bot);
    return av_clip((x - x0) / FFMAX(cw, 1), 0, UI_EQ_N - 1);
}

static int ui_eq_y_to_gain(const SDL_Rect *r, int y)    /* tenths of a dB at this height, snapped */
{
    int x0, cw, top, bot, v;
    double g;

    ui_eq_geom(r, &x0, &cw, &top, &bot);
    g = (1.0 - (double)(y - top) / FFMAX(bot - top, 1)) * 2.0 - 1.0;
    g = av_clipd(g, -1.0, 1.0) * 12.0;
    if (SDL_GetModState() & KMOD_SHIFT) {               /* 0.1 dB steps, with a small detent at 0 */
        v = (int)floor(g * 10.0 + 0.5);
        if (FFABS(v) < 3)
            v = 0;
    } else {                                            /* whole dB: everything within half a dB of 0 sits on 0 */
        v = (int)floor(g + 0.5) * 10;
    }
    return v;
}

static void ui_eq_set(int band, int v)  /* a band is moved by hand; with Ctrl the neighbours follow from the curve of the start */
{
    static const int w[4] = { 100, 60, 25, 8 };         /* percent of the move, by distance */
    int i, d, pct, ctrl = (SDL_GetModState() & KMOD_CTRL) != 0;

    ui_eq_init();
    for (i = 0; i < UI_EQ_N; i++) {
        d = FFABS(i - band);
        pct = ctrl ? (d < 4 ? w[d] : 0) : (d == 0 ? 100 : 0);
        ui_eq_g[i] = av_clip(ui_eq_base[i] + (v - ui_eq_base[band]) * pct / 100, -UI_EQ_MAX, UI_EQ_MAX);
    }
    ui_eq_edit();
}

static int ui_eq_bands_rect(const SDL_Rect *p, SDL_Rect *out)   /* where the bands row of the panel is */
{
    UiPbRow rows[UI_PB_MAXR];
    int n = ui_pb_rows(rows), i;

    for (i = 0; i < n; i++)
        if (rows[i].type == UI_PB_EQBANDS) {
            *out = ui_pb_rect(p, rows, i);
            return 1;
        }
    return 0;
}

static void ui_eq_drag_to(const SDL_Rect *p, int y)     /* the mouse moves while a band is held */
{
    SDL_Rect br;

    if (ui_eq_drag >= 0 && ui_eq_bands_rect(p, &br))
        ui_eq_set(ui_eq_drag, ui_eq_y_to_gain(&br, y));
}

static void ui_eq_band_click(const SDL_Rect *r, int x, int y)
{
    int b = ui_eq_band_at(r, x), i;

    ui_eq_init();
    if (ui_eq_clicks >= 2) {            /* a double click: this band back to 0 */
        ui_eq_g[b] = 0;
        ui_eq_edit();
        ui_eq_store();
        return;
    }
    for (i = 0; i < UI_EQ_N; i++)
        ui_eq_base[i] = ui_eq_g[i];
    ui_eq_drag = b;                     /* the band takes the mouse until the button is let go */
    SDL_CaptureMouse(SDL_TRUE);
    ui_eq_set(b, ui_eq_y_to_gain(r, y));
}

static void ui_eq_wheel(const SDL_Rect *r, int mx, int y)       /* the wheel on a band: 1 dB (Shift: 0.1 dB) */
{
    int b = ui_eq_band_at(r, mx), step = (SDL_GetModState() & KMOD_SHIFT) ? 1 : 10;

    ui_eq_init();
    ui_eq_g[b] = av_clip(ui_eq_g[b] + (y > 0 ? -step : step), -UI_EQ_MAX, UI_EQ_MAX);      /* the same way round as the other rows */
    ui_eq_edit();
    ui_eq_store();
}

static void ui_eq_row(const SDL_Rect *r, int hot)       /* the row of the Playback panel that opens the card */
{
    int cy = r->y + r->h / 2;
    const char *v = cfg_eq_on ? ui_eq_preset_name[av_clip(cfg_eq_preset, 0, 5)] : "Off";

    ui_label(r->x + 20, cy, "Equaliser", 18, 240, 240, 240, hot ? 255 : 220);
    ui_label(r->x + r->w - 44 - ui_text_width(v, 16), cy, v, 16, 200, 200, 200, 230);
    ui_chevron(r->x + r->w - 22, cy, hot ? 255 : 170);
}

static void ui_eq_head(const SDL_Rect *r, int hot)      /* the name and the On / Off switch */
{
    SDL_Rect sw, kn;
    int cy = r->y + r->h / 2;

    ui_label(r->x + 20, cy, "Equaliser", 18, 240, 240, 240, hot ? 255 : 220);
    sw.w = 40;
    sw.h = 20;
    sw.x = r->x + r->w - 20 - sw.w;
    sw.y = cy - sw.h / 2;
    if (cfg_eq_on)
        SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 235);
    else
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 70);
    ui_pill(&sw);
    kn.w = 14;
    kn.h = 14;
    kn.y = cy - kn.h / 2;
    kn.x = cfg_eq_on ? sw.x + sw.w - kn.w - 3 : sw.x + 3;
    SDL_SetRenderDrawColor(renderer, 245, 245, 245, 255);
    ui_pill(&kn);
}

static void ui_eq_pre(const SDL_Rect *r, int row, int mx, int my)   /* three presets in a row: a dot marks the one that is on */
{
    int cw = (r->w - 40) / 3, i, cy = r->y + r->h / 2;

    for (i = 0; i < 3; i++) {
        int k = row * 3 + i, x = r->x + 20 + i * cw;
        int hot = mx >= x && mx < x + cw && my >= r->y && my < r->y + r->h;
        SDL_Rect dot = { x, cy - 3, 6, 6 };

        if (cfg_eq_preset == k) {
            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 255);
            ui_pill(&dot);
        }
        ui_label(x + 14, cy, ui_eq_preset_name[k], 17, 240, 240, 240, hot || cfg_eq_preset == k ? 255 : 200);
    }
}

static void ui_eq_pre_click(const SDL_Rect *r, int row, int x)
{
    int cw = FFMAX((r->w - 40) / 3, 1);

    ui_eq_set_preset(row * 3 + av_clip((x - r->x - 20) / cw, 0, 2));
}

static void ui_eq_bands(const SDL_Rect *r, int mx, int my)  /* the ten bars, the dB above and the Hz below */
{
    int x0, cw, top, bot, mid, i, on = cfg_eq_on != 0;
    int vr = av_clip(cfg_bar_r + 60, 0, 255), vg = av_clip(cfg_bar_g + 60, 0, 255), vb = av_clip(cfg_bar_b + 60, 0, 255);
    SDL_Rect tr, fill, ln;
    char t[16];

    ui_eq_init();
    ui_eq_geom(r, &x0, &cw, &top, &bot);
    mid = (top + bot) / 2;
    ln.x = x0;
    ln.y = mid;
    ln.w = cw * UI_EQ_N;
    ln.h = 1;
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 40);        /* the 0 dB line */
    SDL_RenderFillRect(renderer, &ln);
    for (i = 0; i < UI_EQ_N; i++) {
        int cx = x0 + i * cw + cw / 2, g = ui_eq_g[i];
        int hot = ui_eq_drag == i || (ui_eq_drag < 0 && mx >= x0 + i * cw && mx < x0 + (i + 1) * cw && my >= r->y && my < r->y + r->h);
        int ty = top + (bot - top) * (UI_EQ_MAX - g) / (2 * UI_EQ_MAX);

        tr.w = hot ? 8 : 6;
        tr.x = cx - tr.w / 2;
        tr.y = top;
        tr.h = bot - top;
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, on ? 45 : 28);
        ui_pill(&tr);
        if (g) {
            fill.w = tr.w;
            fill.x = tr.x;
            fill.h = FFMAX(FFABS(ty - mid), fill.w);
            fill.y = g > 0 ? mid - fill.h : mid;
            SDL_SetRenderDrawColor(renderer, vr, vg, vb, on ? (hot ? 235 : 200) : 90);
            ui_pill(&fill);
        }
        if (g == 0)
            snprintf(t, sizeof(t), "0");
        else if (g % 10 == 0)
            snprintf(t, sizeof(t), "%+d", g / 10);
        else
            snprintf(t, sizeof(t), "%+.1f", g / 10.0);
        ui_label_c(cx, r->y + 10, t, 15, 240, 240, 240, hot ? 255 : (on ? 215 : 140));
        ui_label_c(cx, r->y + r->h - 10, ui_eq_hz_name[i], 15, 200, 200, 200, on ? 200 : 130);
    }
}

static void ui_eq_back(const SDL_Rect *r, int hot)
{
    ui_label(r->x + 20, r->y + r->h / 2, "Back to Playback", 18, 240, 240, 240, hot ? 255 : 210);
}

'''
edit("card: drawing and clicking", r'''static void ui_pb_draw(int ww, int wh)
{''', UI + r'''static void ui_pb_draw(int ww, int wh)
{''')

edit("card: draw the rows",
     r'''        case UI_PB_STPICK:
            ui_st_pick_row(&r, rows[i].idx, hot);
            break;
''',
     r'''        case UI_PB_STPICK:
            ui_st_pick_row(&r, rows[i].idx, hot);
            break;
        case UI_PB_EQROW:                       /* v101 */
            ui_eq_row(&r, hot);
            break;
        case UI_PB_EQHEAD:
            ui_eq_head(&r, hot);
            break;
        case UI_PB_EQPRE:
            ui_eq_pre(&r, rows[i].idx, mx, my);
            break;
        case UI_PB_EQBANDS:
            ui_eq_bands(&r, mx, my);
            break;
        case UI_PB_EQBACK:
            ui_eq_back(&r, hot);
            break;
''')

edit("card: click the rows",
     r'''        case UI_PB_OPT:
            ui_tabopt_flip(rows[i].idx);
            break;
''',
     r'''        case UI_PB_OPT:
            ui_tabopt_flip(rows[i].idx);
            break;
        case UI_PB_EQROW:                       /* v101: the row opens the card */
            ui_info_mode = 3;
            break;
        case UI_PB_EQHEAD:                      /* the switch: the graph is built once more */
            cfg_eq_on = !cfg_eq_on;
            settings_save();
            break;
        case UI_PB_EQPRE:
            ui_eq_pre_click(&r, rows[i].idx, x);
            break;
        case UI_PB_EQBANDS:
            ui_eq_band_click(&r, x, y);
            break;
        case UI_PB_EQBACK:
            ui_info_mode = 1;
            break;
''')

edit("card: the wheel",
     r'''        else if (rows[i].type == UI_PB_STDLY || rows[i].type == UI_PB_LYDLY)
''',
     r'''        else if (rows[i].type == UI_PB_EQBANDS)                 /* v101 */
            ui_eq_wheel(&r, mx, y);
        else if (rows[i].type == UI_PB_STDLY || rows[i].type == UI_PB_LYDLY)
''')

# ---------------------------------------------------------------------------------------------------------------------------
# 7. The mouse: the double click, the drag, the release
# ---------------------------------------------------------------------------------------------------------------------------
edit("mouse: remember the click count",
     r'''                ui_pb_click(is, &ip, x, y);     /* v92 */''',
     r'''            {
                ui_eq_clicks = ev->button.clicks;       /* v101: 2 = a double click (a band back to 0) */
                ui_pb_click(is, &ip, x, y);     /* v92 */
            }''')

edit("mouse: drag",
     r'''    if ((ui_qs_drag >= 0 || ui_pb_vdrag) && ev->type == SDL_MOUSEMOTION) {     /* v48, v92: a slider or the volume bar of the Playback panel is being dragged */''',
     r'''    if ((ui_qs_drag >= 0 || ui_pb_vdrag || ui_eq_drag >= 0) && ev->type == SDL_MOUSEMOTION) {     /* v48, v92: a slider or the volume bar of the Playback panel is being dragged (v101: or a band) */''')

edit("mouse: drag goes to the band",
     r'''        if (ui_pb_vdrag)
            ui_pb_vol_to(is, &p, ev->motion.x);
        else
            ui_qs_drag_to(&p, ui_qs_drag, ev->motion.x);''',
     r'''        if (ui_eq_drag >= 0)
            ui_eq_drag_to(&p, ev->motion.y);
        else if (ui_pb_vdrag)
            ui_pb_vol_to(is, &p, ev->motion.x);
        else
            ui_qs_drag_to(&p, ui_qs_drag, ev->motion.x);''')

edit("mouse: release",
     r'''    if (ui_pb_vdrag && ev->button.button == SDL_BUTTON_LEFT) {          /* v92: the volume bar was let go */''',
     r'''    if (ui_eq_drag >= 0 && ev->button.button == SDL_BUTTON_LEFT) {      /* v101: a band was let go: the curve is saved */
        ui_eq_drag = -1;
        SDL_CaptureMouse(SDL_FALSE);
        ui_eq_store();
        return 1;
    }
    if (ui_pb_vdrag && ev->button.button == SDL_BUTTON_LEFT) {          /* v92: the volume bar was let go */''')

edit("mouse: the card stays until Esc or a click outside",
     r'''    if (ui_info_open) {             /* the information panel only shows things, but it keeps the mouse */
''',
     r'''    if (ui_info_open && ui_info_mode == 3) {    /* v101: the menu does not switch panels on hover while the card is open */
        ip = ui_info_rect(ww, wh, 1);
        if (x >= ip.x && x < ip.x + ip.w && y >= ip.y && y < ip.y + ip.h) {
            if (ev->type == SDL_MOUSEBUTTONDOWN && ev->button.button == SDL_BUTTON_LEFT) {
                ui_eq_clicks = ev->button.clicks;
                ui_pb_click(is, &ip, x, y);
            }
        } else if (ev->type == SDL_MOUSEBUTTONDOWN) {
            ui_info_open = 0;
        }
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (ui_info_open) {             /* the information panel only shows things, but it keeps the mouse */
''')

# ---------------------------------------------------------------------------------------------------------------------------
if failed:
    print("\n%d edit(s) FAILED: nothing was written." % failed)
    sys.exit(1)
if done:
    open(SRC, "w", encoding="utf-8").write(src)
print("\n%d edit(s) done%s." % (done, "" if done else " (everything was already there)"))
