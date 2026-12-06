#!/usr/bin/env python3
# patch_queue_v92.py  (on top of v91)
#   The Playback panel gets its content:
#     - Crossfade and Sleep timer sliders move here from the queue panel (the queue panel keeps the queue and its counter)
#     - a transport row: Repeat, Shuffle, the speaker (mute) and a volume bar that follows live changes
#     - Audio track, Video track and Subtitles rows while media plays: a click switches to the next stream
#       (Audio and Video show when the file has two or more, Subtitles when it has one or more)
#     - the "This tab" options stay at the bottom (Tabs layout only)
#   The Playback row is in the Classic menu too, and on the idle screen (there: sliders, transport row; the speaker is greyed).
#
# Run it in ~/build/ffmpeg-6.1.1 (it edits fftools/ffplay.c). A second run changes nothing.
# Every change is one edit(...) call: it needs its old text exactly once, or it prints FAILED and nothing is written.
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
failed = 0
done = 0

if "static void ui_pb_click(" in src:
    print("v92 is already in this file: nothing changed")
    sys.exit(0)


def edit(desc, old, new, count=1, until=None):
    """Replace old by new (old must occur exactly count times).
    With until: cut from old (the start marker, once) up to, not including, until (the end marker)."""
    global src, failed, done
    if until is not None:
        a = src.find(old)
        b = src.find(until, a + len(old)) if a >= 0 else -1
        if src.count(old) != 1 or b < 0:
            print("FAILED: " + desc)
            failed += 1
            return
        src = src[:a] + new + src[b:]
    else:
        if src.count(old) != count:
            print("FAILED: %s (found %d, wanted %d)" % (desc, src.count(old), count))
            failed += 1
            return
        src = src.replace(old, new)
    done += 1


# ---------------------------------------------------------------- the menu
edit("menu build: the Playback row is in both layouts",
     r'''    if (cfg_tabs)                               /* v91: Playback holds the options of a tab, so the tabs layout only for now */
        ui_menu_id[n++] = UI_ROW_PLAY;
    else if (ui_info_mode)
        ui_info_open = 0;
    ui_menu_id[n++] = UI_ROW_QUIT;''',
     r'''    ui_menu_id[n++] = UI_ROW_PLAY;              /* v92: Playback is in both layouts, and on the idle screen */
    ui_menu_id[n++] = UI_ROW_QUIT;''')

edit("menu row comment",
     r'''/* v91: Playback (tabs layout only for now: it holds the options of the tab) */''',
     r'''/* v91, v92: Playback: crossfade, sleep timer, repeat, shuffle, volume, tracks, and the options of the tab */''')

# ---------------------------------------------------------------- the queue panel keeps the queue and its counter
edit("queue panel: the foot is only the counter",
     r'''#define UI_Q_FOOT 116           /* under the list: crossfade, sleep timer and the counter */''',
     r'''#define UI_Q_FOOT 44            /* under the list: the counter (v92: crossfade and sleep timer moved to the Playback panel) */''')

edit("queue panel: no slider hit kinds", r'''#define UI_Q_SLEEP  11          /* the sleep timer row */
''', "")
edit("queue panel: no crossfade row kind", r'''#define UI_Q_XFROW  14          /* the crossfade row: its choices show while the mouse is on it */
''', "")

edit("queue hit: nothing to hit under the list any more",
     r'''    if (y >= fy) {                              /* under the list */
        if (y >= fy + 6 && y < fy + 46)         /* crossfade */
            return UI_Q_XFROW;
        if (y >= fy + 46 && y < fy + 86)        /* sleep timer */
            return UI_Q_SLEEP;
        return UI_Q_NONE;
    }''',
     r'''    if (y >= fy)                                /* under the list: the counter */
        return UI_Q_NONE;''')

edit("queue draw: the two sliders leave",
     r'''    /* v48: crossfade and sleep timer: a slider each, with the name nudging in from the left margin while the mouse is on the row */''',
     "", until=r'''    /* the counter: which item, and how far through the whole queue. Quiet on purpose. */''')

edit("queue draw: the counter moves up",
     r'''ui_label_c(p.x + p.w / 2, fy + 100, text, 15, 170, 170, 170, 255);''',
     r'''ui_label_c(p.x + p.w / 2, fy + 26, text, 15, 170, 170, 170, 255);''')

edit("queue mouse: no slider branch",
     r'''    } else if (kind == UI_Q_XFROW || kind == UI_Q_SLEEP) {
        if (ui_qs_hit(&p, x)) {     /* v48: the slider takes the mouse until the button is let go */
            ui_qs_drag = kind == UI_Q_SLEEP;
            SDL_CaptureMouse(SDL_TRUE);
            ui_qs_drag_to(&p, ui_qs_drag, x);
        }
    } else if (kind == UI_Q_DEL) {''',
     r'''    } else if (kind == UI_Q_DEL) {''')

# ---------------------------------------------------------------- the Playback panel: its rows
edit("playback panel: the list of rows replaces the single option height",
     r'''#define UI_TO_ROW 40            /* v90: height of one option of the Tab Options panel */''',
     "", until=r'''static SDL_Rect ui_info_rect(int ww, int wh, int lines)''')

edit("playback panel: row list (before ui_info_rect)",
     r'''static SDL_Rect ui_info_rect(int ww, int wh, int lines)''',
     r'''/* ----- v92: the rows of the Playback panel, top to bottom. Which rows there are depends on what is going on: the sliders and the
   transport row are always there; the track rows only while a file with something to choose plays; the options of the tab only in
   the tabs layout. Each row says how tall it is, so the panel is as tall as its rows. ----- */
#define UI_PB_ROW   40          /* one slider, one track row, one option */
#define UI_PB_TRANS 48          /* the Repeat, Shuffle and volume row */
#define UI_PB_HEAD  34          /* the title of the "This tab" part */
#define UI_PB_MAXR  12
enum { UI_PB_XF, UI_PB_SLEEP, UI_PB_TRANSPORT, UI_PB_AUDIO, UI_PB_VIDEO, UI_PB_SUB, UI_PB_TABHEAD, UI_PB_OPT };

typedef struct {
    int type;                   /* UI_PB_* */
    int idx;                    /* the slider (0 = crossfade, 1 = sleep timer) or the number of the option */
    int h;                      /* its height */
} UiPbRow;

static int ui_pb_vdrag = 0;     /* 1 while the volume bar is being dragged */

static int ui_tabopt_n(void)    /* how many options of the tab there are (one for now) */
{
    return 1;
}

/* How many streams of this kind the playing file has */
static int ui_pb_count(VideoState *is, int type)
{
    int i, n = 0;

    if (!is || !is->ic)
        return 0;
    for (i = 0; i < (int)is->ic->nb_streams; i++)
        if (is->ic->streams[i]->codecpar->codec_type == type)
            n++;
    return n;
}

static void ui_pb_add(UiPbRow *r, int *n, int type, int idx, int h)
{
    r[*n].type = type;
    r[*n].idx = idx;
    r[*n].h = h;
    (*n)++;
}

static int ui_pb_rows(UiPbRow *r)
{
    VideoState *is = cur_tab->is;
    int n = 0, i;

    ui_pb_add(r, &n, UI_PB_XF, 0, UI_PB_ROW);
    ui_pb_add(r, &n, UI_PB_SLEEP, 1, UI_PB_ROW);
    ui_pb_add(r, &n, UI_PB_TRANSPORT, 0, UI_PB_TRANS);
    if (ui_pb_count(is, AVMEDIA_TYPE_AUDIO) >= 2)           /* nothing to choose between with one stream */
        ui_pb_add(r, &n, UI_PB_AUDIO, 0, UI_PB_ROW);
    if (ui_pb_count(is, AVMEDIA_TYPE_VIDEO) >= 2)
        ui_pb_add(r, &n, UI_PB_VIDEO, 0, UI_PB_ROW);
    if (ui_pb_count(is, AVMEDIA_TYPE_SUBTITLE) >= 1)        /* subtitles can also be switched off */
        ui_pb_add(r, &n, UI_PB_SUB, 0, UI_PB_ROW);
    if (cfg_tabs) {                                         /* the options of the tab: the tabs layout only */
        ui_pb_add(r, &n, UI_PB_TABHEAD, 0, UI_PB_HEAD);
        for (i = 0; i < ui_tabopt_n(); i++)
            ui_pb_add(r, &n, UI_PB_OPT, i, UI_PB_ROW);
    }
    return n;
}

static int ui_pb_h(void)        /* the panel: its rows between the padding */
{
    UiPbRow r[UI_PB_MAXR];
    int n = ui_pb_rows(r), i, h = 2 * UI_I_PAD;

    for (i = 0; i < n; i++)
        h += r[i].h;
    return h;
}

static SDL_Rect ui_info_rect(int ww, int wh, int lines)''')

edit("info rect: the Playback panel is wider",
     r'''    p.w = FFMIN(FFMIN(480, FFMAX(ww / 3, 380)), ww - 16);
    p.h = ui_info_mode ? ui_tabopt_h() : 2 * UI_I_PAD + rows * UI_I_ROW;''',
     r'''    p.w = ui_info_mode ? FFMIN(450, ww - 16) : FFMIN(FFMIN(480, FFMAX(ww / 3, 380)), ww - 16);
    p.h = ui_info_mode ? ui_pb_h() : 2 * UI_I_PAD + rows * UI_I_ROW;''')

edit("playback panel: comment",
     r'''/* ----- v90, v91: the Playback panel. For now it holds the options of the tab that is shown, one switch each. What is set
   here is also what the next new tab starts with (the saved setting). More options arrive with the patches they need;
   the sleep timer, crossfade, volume row and track rows join it in the next patch. ----- */
static SDL_Rect ui_tabopt_row(const SDL_Rect *p, int i)
{
    SDL_Rect r;

    r.x = p->x;
    r.y = p->y + UI_I_PAD + i * UI_TO_ROW;
    r.w = p->w;
    r.h = UI_TO_ROW;
    return r;
}

''', r'''/* ----- v90, v91, v92: the Playback panel. The options of the tab that is shown are the switches at its foot. What is set
   there is also what the next new tab starts with (the saved setting). More options arrive with the patches they need. ----- */
''')

edit("playback panel: click, draw and wheel replace the old option code",
     r'''/* A click in the panel: a row flips its switch */''',
     r'''/* ----- v92: the parts of the Playback panel ----- */
static void toggle_mute(VideoState *is);
static void update_volume(VideoState *is, int sign, double step);
static void stream_cycle_channel(VideoState *is, int codec_type);

static SDL_Rect ui_pb_rect(const SDL_Rect *p, const UiPbRow *r, int i)     /* where row i is */
{
    SDL_Rect q;
    int k;

    q.x = p->x;
    q.y = p->y + UI_I_PAD;
    q.w = p->w;
    for (k = 0; k < i; k++)
        q.y += r[k].h;
    q.h = r[i].h;
    return q;
}

static int ui_pb_avtype(int type)               /* the kind of stream a track row is for */
{
    return type == UI_PB_AUDIO ? AVMEDIA_TYPE_AUDIO : type == UI_PB_VIDEO ? AVMEDIA_TYPE_VIDEO : AVMEDIA_TYPE_SUBTITLE;
}

/* The transport row: the Repeat and Shuffle buttons, the speaker, and the volume bar to the right margin */
static void ui_pb_trans_geom(const SDL_Rect *r, SDL_Rect *rep, SDL_Rect *shu, SDL_Rect *spk, SDL_Rect *bar)
{
    int cy = r->y + r->h / 2;

    rep->x = r->x + 20;
    rep->y = cy - 15;
    rep->w = 46;
    rep->h = 30;
    *shu = *rep;
    shu->x = rep->x + 54;
    spk->x = shu->x + 66;
    spk->y = cy - 15;
    spk->w = 30;
    spk->h = 30;
    bar->x = spk->x + spk->w + 8;
    bar->w = FFMAX(r->x + r->w - 20 - bar->x, 40);
    bar->y = cy - 3;
    bar->h = 6;
}

/* The volume: of the stream that plays, or of the idle tab (the next stream starts at it) */
static int ui_pb_vol_get(VideoState *is)
{
    if (is)
        return is->muted ? 0 : is->audio_volume;
    return ui_session_volume >= 0 ? ui_session_volume : volume_load(SDL_MIX_MAXVOLUME);
}

static void ui_pb_vol_set(VideoState *is, int v)
{
    v = av_clip(v, 0, SDL_MIX_MAXVOLUME);
    if (is) {
        is->audio_volume = v;
        if (v > 0)
            is->muted = 0;
    } else {
        ui_session_volume = v;
    }
}

static void ui_pb_vol_to(VideoState *is, const SDL_Rect *p, int x)      /* the bar was taken at x (the steps of the volume keys) */
{
    SDL_Rect r = { p->x, 0, p->w, UI_PB_TRANS }, a, b, c, bar;
    double t;

    ui_pb_trans_geom(&r, &a, &b, &c, &bar);
    t = av_clipd((double)(x - bar.x) / FFMAX(bar.w, 1), 0.0, 1.0);
    ui_pb_vol_set(is, (int)(t * SDL_MIX_MAXVOLUME / cfg_vol_step + 0.5) * cfg_vol_step);
}

/* What a track row says: the title or language of the stream that is on, and its codec */
static void ui_pb_track_text(VideoState *is, int type, char *out, size_t size)
{
    int idx = type == AVMEDIA_TYPE_AUDIO ? is->audio_stream : type == AVMEDIA_TYPE_VIDEO ? is->video_stream : is->subtitle_stream;
    AVStream *st;
    AVDictionaryEntry *e;

    if (!is->ic || idx < 0 || idx >= (int)is->ic->nb_streams) {
        snprintf(out, size, "Off");
        return;
    }
    st = is->ic->streams[idx];
    e = av_dict_get(st->metadata, "title", NULL, 0);
    if (!e)
        e = av_dict_get(st->metadata, "language", NULL, 0);
    if (e)
        snprintf(out, size, "%s (%s)", e->value, avcodec_get_name(st->codecpar->codec_id));
    else
        snprintf(out, size, "Track %d (%s)", idx, avcodec_get_name(st->codecpar->codec_id));
}

/* A slider row: row 0 = crossfade, row 1 = sleep timer. The name nudges in from the left margin while the mouse is on the row. */
static void ui_pb_slider(const SDL_Rect *p, const SDL_Rect *r, int row, int hot, double dt)
{
    SDL_Rect tr, fill;
    char text[64];
    int rcy = r->y + r->h / 2, x0, x1, xr, mv = 0, nudge;
    double ne, t;

    hot = hot || row == ui_qs_drag;
    ne = ui_pop_step(&ui_qs_nud[row], hot, dt, &mv);
    if (mv)
        ui_xf_anim = 1;
    nudge = (int)(UI_PREF_NUDGE * ne + 0.5);
    ui_icon(row ? UI_IC_MOON : UI_IC_FADE, p->x + 20 + nudge, rcy, 18, 240, 240, 240, hot ? 255 : 190);
    ui_label(p->x + 20 + UI_Q_ICW + nudge, rcy, row ? "Sleep timer" : "Crossfade", 18, 240, 240, 240, hot ? 255 : 210);
    ui_qs_geom(p, &x0, &x1, &xr);
    t = row ? ui_qs_stop_cur() / (double)(UI_QS_N - 1) : cfg_crossfade / 10.0;
    tr.x = x0;
    tr.h = hot ? 8 : 6;
    tr.y = rcy - tr.h / 2;
    tr.w = x1 - x0;
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 45);
    ui_pill(&tr);
    fill = tr;
    fill.w = t > 0.0 ? FFMAX((int)(tr.w * t), tr.h) : 0;
    SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255),
                           av_clip(cfg_bar_b + 60, 0, 255), hot ? 235 : 200);
    if (fill.w > 0)
        ui_pill(&fill);
    if (row == 0) {
        if (cfg_crossfade)
            snprintf(text, sizeof(text), "%d s", cfg_crossfade);
        else
            snprintf(text, sizeof(text), "Off");
    } else {
        ui_sleep_text(text, sizeof(text));
        if (q_sleep_end)
            ui_chip_anim = 1;                   /* the timer runs: the fill follows it */
    }
    ui_label(xr - ui_text_width(text, 18), rcy, text, 18, hot ? 255 : 225, hot ? 255 : 225, hot ? 255 : 225, 255);
}

/* The transport row: Repeat, Shuffle (lit while on), the speaker (struck through while muted, grey on the idle screen) and the bar */
static void ui_pb_transport(const SDL_Rect *r, int mx, int my)
{
    VideoState *is = cur_tab->is;
    SDL_Rect rep, shu, spk, bar, fill;
    int cy = r->y + r->h / 2, c, hot, vr = av_clip(cfg_bar_r + 60, 0, 255), vg = av_clip(cfg_bar_g + 60, 0, 255), vb = av_clip(cfg_bar_b + 60, 0, 255);
    int vol = ui_pb_vol_get(is);                        /* read once a picture (the idle tab may have to read it from the file) */

    ui_pb_trans_geom(r, &rep, &shu, &spk, &bar);

    hot = ui_pf_in(&rep, mx, my);                       /* Repeat: off, all, one (a small 1) */
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 46 : 22);
    ui_pill(&rep);
    c = rep.x + rep.w / 2;
    if (q_repeat)
        SDL_SetRenderDrawColor(renderer, vr, vg, vb, 255);
    else
        SDL_SetRenderDrawColor(renderer, 235, 235, 235, hot ? 220 : 150);
    ui_q_line(c - 7, cy - 5, c + 7, cy - 5);
    ui_q_line(c - 7, cy + 5, c + 7, cy + 5);
    ui_q_line(c - 8, cy - 4, c - 8, cy + 4);
    ui_q_line(c + 8, cy - 4, c + 8, cy + 4);
    ui_tri(c + 2, cy - 5, 7, 8, 1);
    ui_tri(c - 9, cy + 5, 7, 8, -1);
    if (q_repeat == 2) {
        ui_q_line(c + 1, cy - 3, c + 1, cy + 3);
        ui_q_line(c - 1, cy - 2, c + 1, cy - 3);
    }

    hot = ui_pf_in(&shu, mx, my);                       /* Shuffle */
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 46 : 22);
    ui_pill(&shu);
    c = shu.x + shu.w / 2;
    if (q_shuffle)
        ui_shuffle_icon(c, cy, vr, vg, vb, 255);
    else
        ui_shuffle_icon(c, cy, 235, 235, 235, hot ? 220 : 150);

    hot = ui_pf_in(&spk, mx, my) && is;                 /* the speaker: mute (nothing to mute on the idle screen) */
    ui_icon(UI_IC_VOLUME, spk.x + 6, cy, 18, 245, 245, 245, is ? (hot ? 255 : 210) : 90);
    if (is && is->muted) {
        SDL_SetRenderDrawColor(renderer, 245, 245, 245, 230);
        ui_q_line(spk.x + 7, cy + 8, spk.x + 23, cy - 8);
    }

    hot = ui_pb_vdrag || (mx >= bar.x - 8 && mx < bar.x + bar.w + 8 && my >= cy - 14 && my < cy + 14);
    bar.h = hot ? 8 : 6;
    bar.y = cy - bar.h / 2;
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 45);
    ui_pill(&bar);
    fill = bar;
    fill.w = vol > 0 ? FFMAX((int)(bar.w * vol / (double)SDL_MIX_MAXVOLUME), bar.h) : 0;
    SDL_SetRenderDrawColor(renderer, vr, vg, vb, hot ? 235 : 200);
    if (fill.w > 0)
        ui_pill(&fill);
}

/* A track row: the name on the left, the stream that is on at the right. A click switches to the next stream. */
static void ui_pb_track(const SDL_Rect *r, int type, int hot)
{
    char val[160];
    int cy = r->y + r->h / 2;
    SDL_Rect b = { r->x + 10, r->y + 3, r->w - 20, r->h - 6 };

    if (hot) {
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 22);
        ui_pill(&b);
    }
    ui_label(r->x + 20, cy, type == UI_PB_AUDIO ? "Audio track" : type == UI_PB_VIDEO ? "Video track" : "Subtitles", 18, 240, 240, 240,
             hot ? 255 : 220);
    if (!cur_tab->is)
        return;
    ui_pb_track_text(cur_tab->is, ui_pb_avtype(type), val, sizeof(val));
    ui_fit_text(val, 16, r->w - 40 - ui_text_width("Video track", 18) - 16);
    ui_label(r->x + r->w - 20 - ui_text_width(val, 16), cy, val, 16, 200, 200, 200, 230);
}

/* An option of the tab: its name and a switch */
static void ui_pb_option(const SDL_Rect *r, int i, int hot)
{
    SDL_Rect sw, kn;
    int cy = r->y + r->h / 2, on = ui_tabopt_get(i);

    ui_label(r->x + 20, cy, ui_tabopt_name(i), 18, 240, 240, 240, hot ? 255 : 220);
    sw.w = 40;
    sw.h = 20;
    sw.x = r->x + r->w - 20 - sw.w;
    sw.y = cy - sw.h / 2;
    if (on)
        SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 235);
    else
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 70);
    ui_pill(&sw);
    kn.w = 14;
    kn.h = 14;
    kn.y = cy - kn.h / 2;
    kn.x = on ? sw.x + sw.w - kn.w - 3 : sw.x + 3;
    SDL_SetRenderDrawColor(renderer, 245, 245, 245, 255);
    ui_pill(&kn);
}

static void ui_pb_draw(int ww, int wh)
{
    SDL_Rect p = ui_info_rect(ww, wh, 1), r, sep;
    UiPbRow rows[UI_PB_MAXR];
    static int64_t last = 0;
    int n = ui_pb_rows(rows), i, mx, my, hot;
    int64_t now = av_gettime_relative();
    double dt = now - last > 100000 ? 0.016 : (now - last) / 1000000.0;

    last = now;
    ui_glass(&p, 22);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_GetMouseState(&mx, &my);
    ui_xf_anim = 0;
    ui_chip_anim = 0;
    for (i = 0; i < n; i++) {
        r = ui_pb_rect(&p, rows, i);
        hot = mx >= r.x && mx < r.x + r.w && my >= r.y && my < r.y + r.h;
        switch (rows[i].type) {
        case UI_PB_XF:
        case UI_PB_SLEEP:
            ui_pb_slider(&p, &r, rows[i].idx, hot, dt);
            break;
        case UI_PB_TRANSPORT:
            ui_pb_transport(&r, mx, my);
            break;
        case UI_PB_TABHEAD:
            sep.x = p.x + 16;
            sep.y = r.y + 2;
            sep.w = p.w - 32;
            sep.h = 1;
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 40);
            SDL_RenderFillRect(renderer, &sep);
            ui_label(p.x + 20, r.y + r.h / 2 + 2, "This tab", 16, 240, 240, 240, 235);
            ui_label(p.x + p.w - 20 - ui_text_width("also the default for new tabs", 14), r.y + r.h / 2 + 2, "also the default for new tabs", 14,
                     190, 190, 190, 170);
            break;
        case UI_PB_OPT:
            ui_pb_option(&r, rows[i].idx, hot);
            break;
        default:                                /* the track rows */
            ui_pb_track(&r, rows[i].type, hot);
            break;
        }
    }
}

/* A click in the panel */
static void ui_pb_click(VideoState *is, const SDL_Rect *p, int x, int y)
{
    UiPbRow rows[UI_PB_MAXR];
    int n = ui_pb_rows(rows), i;

    for (i = 0; i < n; i++) {
        SDL_Rect r = ui_pb_rect(p, rows, i);

        if (y < r.y || y >= r.y + r.h)
            continue;
        switch (rows[i].type) {
        case UI_PB_XF:
        case UI_PB_SLEEP:
            if (ui_qs_hit(p, x)) {              /* v48: the slider takes the mouse until the button is let go */
                ui_qs_drag = rows[i].idx;
                SDL_CaptureMouse(SDL_TRUE);
                ui_qs_drag_to(p, ui_qs_drag, x);
            }
            break;
        case UI_PB_TRANSPORT: {
            SDL_Rect rep, shu, spk, bar;

            ui_pb_trans_geom(&r, &rep, &shu, &spk, &bar);
            if (ui_pf_in(&rep, x, y)) {
                q_repeat = (q_repeat + 1) % 3;
            } else if (ui_pf_in(&shu, x, y)) {
                queue_set_shuffle(!q_shuffle);
            } else if (ui_pf_in(&spk, x, y)) {
                if (is)
                    toggle_mute(is);
            } else if (x >= bar.x - 8 && x < bar.x + bar.w + 8) {
                ui_pb_vdrag = 1;                /* the bar takes the mouse until the button is let go */
                SDL_CaptureMouse(SDL_TRUE);
                ui_pb_vol_to(is, p, x);
            }
            break;
        }
        case UI_PB_AUDIO:
        case UI_PB_VIDEO:
        case UI_PB_SUB:
            if (is)
                stream_cycle_channel(is, ui_pb_avtype(rows[i].type));       /* the next stream (after the last subtitles: off) */
            break;
        case UI_PB_OPT:
            ui_tabopt_flip(rows[i].idx);
            break;
        default:
            break;
        }
        return;
    }
}

/* The wheel on the panel: on a slider it moves the slider, on the transport row it changes the volume. Returns 1 if the mouse is on
   the panel (it keeps the wheel). */
static int ui_pb_wheel(SDL_Event *ev)
{
    UiPbRow rows[UI_PB_MAXR];
    SDL_Rect p, r;
    VideoState *is = cur_tab->is;
    int ww, wh, mx, my, n, i, y;

    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    p = ui_info_rect(ww, wh, 1);
    SDL_GetMouseState(&mx, &my);
    if (mx < p.x || mx >= p.x + p.w || my < p.y || my >= p.y + p.h)
        return 0;
    n = ui_pb_rows(rows);
    y = ev->wheel.direction == SDL_MOUSEWHEEL_FLIPPED ? -ev->wheel.y : ev->wheel.y;
    for (i = 0; i < n; i++) {
        r = ui_pb_rect(&p, rows, i);
        if (my < r.y || my >= r.y + r.h)
            continue;
        if (rows[i].type == UI_PB_XF || rows[i].type == UI_PB_SLEEP)
            ui_qs_nudge(rows[i].idx, y > 0 ? -1 : 1);       /* the same way round as in Preferences */
        else if (rows[i].type == UI_PB_TRANSPORT && is)
            update_volume(is, y > 0 ? 1 : -1, 0);
        else if (rows[i].type == UI_PB_TRANSPORT)
            ui_pb_vol_set(NULL, ui_pb_vol_get(NULL) + (y > 0 ? 1 : -1) * cfg_vol_step);
        break;
    }
    return 1;
}

/* (the old click and draw of the options alone: gone) */''')

edit("old option click and draw are gone",
     r'''/* (the old click and draw of the options alone: gone) */''',
     "", until=r'''static void ui_info_draw(int ww, int wh)''')

edit("info draw: the Playback panel",
     r'''    if (ui_info_mode) {                         /* v90: the side panel is the Tab Options */
        ui_tabopt_draw(ww, wh);
        return;
    }''',
     r'''    if (ui_info_mode) {                         /* v92: the side panel is the Playback panel */
        ui_pb_draw(ww, wh);
        return;
    }''')

# ---------------------------------------------------------------- the mouse
edit("menu mouse: a slider of the Playback panel is dragged, or the volume bar",
     r'''    if (ui_qs_drag >= 0 && ev->type == SDL_MOUSEMOTION) {       /* v48: a slider of the queue panel is being dragged */
        SDL_GetWindowSize(cur_tab->window, &ww, &wh);
        p = ui_q_rect(ww, wh);
        ui_qs_drag_to(&p, ui_qs_drag, ev->motion.x);
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return 1;
    }''',
     r'''    if ((ui_qs_drag >= 0 || ui_pb_vdrag) && ev->type == SDL_MOUSEMOTION) {     /* v48, v92: a slider or the volume bar of the Playback panel is being dragged */
        SDL_GetWindowSize(cur_tab->window, &ww, &wh);
        p = ui_info_rect(ww, wh, 1);
        if (ui_pb_vdrag)
            ui_pb_vol_to(is, &p, ev->motion.x);
        else
            ui_qs_drag_to(&p, ui_qs_drag, ev->motion.x);
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return 1;
    }''')

edit("menu mouse: a click in the Playback panel",
     r'''                ui_tabopt_click(&ip, x, y);     /* v90 */''',
     r'''                ui_pb_click(is, &ip, x, y);     /* v92 */''')

edit("release: the volume bar is let go",
     r'''    if (ui_qs_drag >= 0 && ev->button.button == SDL_BUTTON_LEFT) {      /* v48: a slider was let go */''',
     r'''    if (ui_pb_vdrag && ev->button.button == SDL_BUTTON_LEFT) {          /* v92: the volume bar was let go */
        ui_pb_vdrag = 0;
        SDL_CaptureMouse(SDL_FALSE);
        return 1;
    }
    if (ui_qs_drag >= 0 && ev->button.button == SDL_BUTTON_LEFT) {      /* v48: a slider was let go */''')

edit("wheel: the Playback panel first, no sliders in the queue panel",
     r'''    if (!ui_q_open || (!ui_idle && !ui_menu_open) || ui_prefs_open || !ev->wheel.y)
        return 0;
    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    {                                           /* v48: on a slider row the wheel moves the slider, as in Preferences */
        SDL_Rect p = ui_q_rect(ww, wh);
        int mx, my, item, kind;

        SDL_GetMouseState(&mx, &my);
        kind = ui_q_hit(&p, wh, mx, my, &item);
        if (kind == UI_Q_XFROW || kind == UI_Q_SLEEP) {
            int y = ev->wheel.direction == SDL_MOUSEWHEEL_FLIPPED ? -ev->wheel.y : ev->wheel.y;

            ui_qs_nudge(kind == UI_Q_SLEEP, y > 0 ? -1 : 1);       /* the same way round as in Preferences */
            return 1;
        }
    }
''',
     r'''    if (ui_info_open && ui_info_mode && (ui_idle || ui_menu_open) && !ui_prefs_open && ev->wheel.y && ui_pb_wheel(ev))
        return 1;                               /* v92: the sliders and the volume bar of the Playback panel */
    if (!ui_q_open || (!ui_idle && !ui_menu_open) || ui_prefs_open || !ev->wheel.y)
        return 0;
    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
''')

edit("menu tick: the Playback panel keeps redrawing while a slider glides or the timer runs",
     r'''    if ((ui_q_open && (ui_chip_anim || ui_xf_anim)) || (ui_prefs_open && ui_prefs_anim))''',
     r'''    if ((ui_info_open && ui_info_mode && (ui_chip_anim || ui_xf_anim)) || (ui_prefs_open && ui_prefs_anim))''')

if failed:
    print("\n%d edit(s) FAILED: nothing was written." % failed)
    sys.exit(1)
open(PATH, "w", encoding="utf-8").write(src)
print("v92 applied: %d edits" % done)
