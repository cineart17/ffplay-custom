#!/usr/bin/env python3
# patch_queue_v93.py - v93: playback speed (Speed slider in the Playback panel, 0.5x to 3x, sound through atempo, clocks follow)
# Run from ~/build/ffmpeg-6.1.1 (it edits fftools/ffplay.c). Safe to run twice: "Already applied".
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
state = {"ok": 0, "already": 0}


def patch(name, old, new):
    global src
    if new in src:
        state["already"] += 1
        print("already: " + name)
        return
    c = src.count(old)
    if c != 1:
        print("FAILED: %s (the anchor was found %d times, expected 1)" % (name, c))
        sys.exit(1)
    src = src.replace(old, new)
    state["ok"] += 1
    print("ok: " + name)


# ---- structs ----
patch("Frame: tempo", r"""    int uploaded;
    int flip_v;
} Frame;""", r"""    int uploaded;
    int flip_v;
    double tempo;         /* v93: how much faster than normal the file's own time ran in this audio frame (1.0 = normal) */
} Frame;""")

patch("VideoState: speed fields", r"""    int muted;
    struct AudioParams audio_src;""", r"""    int muted;
    double play_speed;          /* v93: the speed asked for (0.5 to 3) */
    int64_t play_speed_at;      /* v93: when it was last changed (the audio filters are rebuilt a moment after the last change) */
    double tempo_graph;         /* v93: the speed the audio filter graph has now */
    double tempo_start;         /* v93: the time of the first sound out of the graph (the sped up time line starts there) */
    double tempo_now;           /* v93: the speed of the audio that plays now (the clocks run at this speed) */
    struct AudioParams audio_src;""")

patch("Tab: speed", r"""    int close_at_end;                   /* v90: Tab Options: 1 = the tab closes when its queue ends */
} Tab;""", r"""    int close_at_end;                   /* v90: Tab Options: 1 = the tab closes when its queue ends */
    double speed;                       /* v93: playback speed of this tab (0 = normal), kept across its queue */
} Tab;""")

patch("new tab starts at normal speed", r"""    t->close_at_end = cfg_tab_close_end;        /* v90: Tab Options: the copy above would carry this tab's own value over */""",
r"""    t->close_at_end = cfg_tab_close_end;        /* v90: Tab Options: the copy above would carry this tab's own value over */
    t->speed = 0.0;                             /* v93: a new tab plays at normal speed */""")

patch("stream_open: speed fields", r"""    is->muted = 0;
    is->xf_gain = xf_open_gain;
""", r"""    is->muted = 0;
    is->play_speed = ui_tab_speed();            /* v93: the speed of the tab it opens in */
    is->play_speed_at = 0;
    is->tempo_graph = 1.0;
    is->tempo_start = NAN;
    is->tempo_now = 1.0;
    is->xf_gain = xf_open_gain;
""")

# ---- icon ----
patch("icon enum", r"""       UI_IC_TSIZE,                             /* v76 */
       UI_IC_N };""", r"""       UI_IC_TSIZE,                             /* v76 */
       UI_IC_SPEED,                             /* v93 */
       UI_IC_N };""")

patch("icon drawing", r"""    case UI_IC_MOON:
        ic_arc(12, 12, 9, 5, 265);""", r"""    case UI_IC_SPEED:                           /* v93: a gauge: an arch with a needle */
        ic_arc(12, 14, 8.5f, 180, 360);
        ic_seg(3.5f, 14, 5.5f, 14);
        ic_seg(18.5f, 14, 20.5f, 14);
        ic_seg(12, 14, 16.5f, 8.5f);
        break;
    case UI_IC_MOON:
        ic_arc(12, 12, 9, 5, 265);""")

# ---- speed helpers (before the sliders of the Playback panel) ----
patch("speed helpers", r"""/* ----- v48: Crossfade and Sleep timer in the queue panel are sliders, like the ones in Preferences -----""",
r"""/* ----- v93: playback speed -----
   One speed per tab (0.5x to 3x, steps of 0.05), kept across its queue and used by the next file. The sound goes through the
   atempo filter, which keeps the pitch. The audio filter graph is built again when the speed changes (a moment after the last
   change, so dragging the slider does not rebuild it at every step). Atempo's times run on the sped up time line, so every sound
   frame is stamped back to the file's own time (Frame.tempo says how much) and the clocks run that much faster. */
#define UI_SPEED_MIN 0.5
#define UI_SPEED_MAX 3.0

static double ui_tab_speed(void)
{
    return cur_tab->speed > 0.0 ? cur_tab->speed : 1.0;
}

static void ui_speed_set(double s)
{
    int64_t now = av_gettime_relative();

    s = av_clipd(floor(s * 20.0 + 0.5) / 20.0, UI_SPEED_MIN, UI_SPEED_MAX);
    if (s == ui_tab_speed())
        return;
    cur_tab->speed = s;
    if (cur_tab->is) {
        cur_tab->is->play_speed = s;
        cur_tab->is->play_speed_at = now;
    }
    if (xf_stream) {                            /* the next item, already playing quietly under the end of this one */
        xf_stream->play_speed = s;
        xf_stream->play_speed_at = now;
    }
}

/* ----- v48: Crossfade and Sleep timer in the queue panel are sliders, like the ones in Preferences -----""")

patch("slider state: three rows", r"""static double ui_qs_nud[2];             /* 0 to 1: how far the name of each row has moved for the mouse on it */""",
r"""static double ui_qs_nud[3];             /* 0 to 1: how far the name of each row has moved for the mouse on it (v93: row 2 = speed) */""")

patch("slider drag", r"""    t = av_clipd((double)(x - x0) / FFMAX(x1 - x0, 1), 0.0, 1.0);
    if (row == 0)
        cfg_crossfade = av_clip((int)(t * 10.0 + 0.5), 0, 10);
    else
        ui_qs_set_stop((int)(t * (UI_QS_N - 1) + 0.5));""", r"""    t = av_clipd((double)(x - x0) / FFMAX(x1 - x0, 1), 0.0, 1.0);
    if (row == 2)
        ui_speed_set(UI_SPEED_MIN + t * (UI_SPEED_MAX - UI_SPEED_MIN));     /* v93 */
    else if (row == 0)
        cfg_crossfade = av_clip((int)(t * 10.0 + 0.5), 0, 10);
    else
        ui_qs_set_stop((int)(t * (UI_QS_N - 1) + 0.5));""")

patch("slider wheel step", r"""    if (row == 0)
        cfg_crossfade = av_clip(cfg_crossfade + dir, 0, 10);
    else
        ui_qs_set_stop(ui_qs_stop_cur() + dir);
    settings_save();""", r"""    if (row == 2) {                             /* v93: speed, a step of 0.05 (it is not a saved setting) */
        ui_speed_set(ui_tab_speed() + dir * 0.05);
        return;
    }
    if (row == 0)
        cfg_crossfade = av_clip(cfg_crossfade + dir, 0, 10);
    else
        ui_qs_set_stop(ui_qs_stop_cur() + dir);
    settings_save();""")

# ---- Playback panel ----
patch("row enum", r"""enum { UI_PB_XF, UI_PB_SLEEP, UI_PB_TRANSPORT, UI_PB_AUDIO, UI_PB_VIDEO, UI_PB_SUB, UI_PB_TABHEAD, UI_PB_OPT };""",
r"""enum { UI_PB_XF, UI_PB_SLEEP, UI_PB_TRANSPORT, UI_PB_AUDIO, UI_PB_VIDEO, UI_PB_SUB, UI_PB_TABHEAD, UI_PB_OPT, UI_PB_SPEED };""")

patch("row list: Speed on top", r"""    ui_pb_add(r, &n, UI_PB_XF, 0, UI_PB_ROW);
    ui_pb_add(r, &n, UI_PB_SLEEP, 1, UI_PB_ROW);""", r"""    ui_pb_add(r, &n, UI_PB_SPEED, 2, UI_PB_ROW);            /* v93 */
    ui_pb_add(r, &n, UI_PB_XF, 0, UI_PB_ROW);
    ui_pb_add(r, &n, UI_PB_SLEEP, 1, UI_PB_ROW);""")

patch("slider icon", r"""    ui_icon(row ? UI_IC_MOON : UI_IC_FADE, p->x + 20 + nudge, rcy, 18, 240, 240, 240, hot ? 255 : 190);""",
r"""    ui_icon(row == 2 ? UI_IC_SPEED : row ? UI_IC_MOON : UI_IC_FADE, p->x + 20 + nudge, rcy, 18, 240, 240, 240, hot ? 255 : 190);""")

patch("slider name", r"""row ? "Sleep timer" : "Crossfade", 18, 240, 240, 240, hot ? 255 : 210);""",
r"""row == 2 ? "Speed" : row ? "Sleep timer" : "Crossfade", 18, 240, 240, 240, hot ? 255 : 210);""")

patch("slider position", r"""    t = row ? ui_qs_stop_cur() / (double)(UI_QS_N - 1) : cfg_crossfade / 10.0;""",
r"""    if (row == 2)
        t = (ui_tab_speed() - UI_SPEED_MIN) / (UI_SPEED_MAX - UI_SPEED_MIN);
    else
        t = row ? ui_qs_stop_cur() / (double)(UI_QS_N - 1) : cfg_crossfade / 10.0;""")

patch("slider value text", r"""    if (row == 0) {
        if (cfg_crossfade)
            snprintf(text, sizeof(text), "%d s", cfg_crossfade);
        else
            snprintf(text, sizeof(text), "Off");
    } else {
        ui_sleep_text(text, sizeof(text));""", r"""    if (row == 2) {
        snprintf(text, sizeof(text), "%gx", ui_tab_speed());
    } else if (row == 0) {
        if (cfg_crossfade)
            snprintf(text, sizeof(text), "%d s", cfg_crossfade);
        else
            snprintf(text, sizeof(text), "Off");
    } else {
        ui_sleep_text(text, sizeof(text));""")

patch("panel draw", r"""        case UI_PB_XF:
        case UI_PB_SLEEP:
            ui_pb_slider(&p, &r, rows[i].idx, hot, dt);""", r"""        case UI_PB_SPEED:
        case UI_PB_XF:
        case UI_PB_SLEEP:
            ui_pb_slider(&p, &r, rows[i].idx, hot, dt);""")

patch("panel click", r"""        case UI_PB_XF:
        case UI_PB_SLEEP:
            if (ui_qs_hit(p, x)) {              /* v48: the slider takes the mouse until the button is let go */
                ui_qs_drag = rows[i].idx;
                SDL_CaptureMouse(SDL_TRUE);
                ui_qs_drag_to(p, ui_qs_drag, x);
            }
            break;""", r"""        case UI_PB_SPEED:
        case UI_PB_XF:
        case UI_PB_SLEEP:
            if (ui_qs_hit(p, x)) {              /* v48: the slider takes the mouse until the button is let go */
                ui_qs_drag = rows[i].idx;
                SDL_CaptureMouse(SDL_TRUE);
                ui_qs_drag_to(p, ui_qs_drag, x);
            } else if (rows[i].type == UI_PB_SPEED) {
                ui_speed_set(1.0);              /* v93: a click on the name: back to normal speed */
            }
            break;""")

patch("panel wheel", r"""        if (rows[i].type == UI_PB_XF || rows[i].type == UI_PB_SLEEP)
            ui_qs_nudge(rows[i].idx, y > 0 ? -1 : 1);""", r"""        if (rows[i].type == UI_PB_XF || rows[i].type == UI_PB_SLEEP || rows[i].type == UI_PB_SPEED)
            ui_qs_nudge(rows[i].idx, y > 0 ? -1 : 1);""")

# ---- the clocks ----
patch("ui_vtempo", r"""/* pause or resume the video */
static void stream_toggle_pause(VideoState *is)""", r"""/* v93: how much faster than normal the file's own time runs now: the speed of the sound that plays (audio is the master), or the
   chosen speed when the picture is the master (a file without sound) */
static double ui_vtempo(VideoState *is)
{
    double t = 1.0;

    switch (get_master_sync_type(is)) {
    case AV_SYNC_AUDIO_MASTER: t = is->tempo_now; break;
    case AV_SYNC_VIDEO_MASTER: t = is->play_speed; break;
    default: break;
    }
    return t > 0.0 ? t : 1.0;
}

/* pause or resume the video */
static void stream_toggle_pause(VideoState *is)""")

patch("video_refresh: delays in real time", r"""            /* compute nominal last_duration */
            last_duration = vp_duration(is, lastvp, vp);
            delay = compute_target_delay(last_duration, is);""", r"""            tp = ui_vtempo(is);                 /* v93: a picture lasts its own time divided by the speed */
            if (is->vidclk.speed != tp)
                set_clock_speed(&is->vidclk, tp);
            /* compute nominal last_duration */
            last_duration = vp_duration(is, lastvp, vp);
            delay = compute_target_delay(last_duration, is) / tp;""")

patch("video_refresh: tp", r"""            double last_duration, duration, delay;
            Frame *vp, *lastvp;""", r"""            double last_duration, duration, delay, tp;
            Frame *vp, *lastvp;""")

patch("video_refresh: frame drop", r"""                duration = vp_duration(is, vp, nextvp);""", r"""                duration = vp_duration(is, vp, nextvp) / tp;""")

# ---- the sound ----
patch("audio_thread: rebuild for a new speed", r"""                    is->audio_filter_src.freq           != frame->sample_rate ||
                    is->auddec.pkt_serial               != last_serial;""", r"""                    is->audio_filter_src.freq           != frame->sample_rate ||
                    is->auddec.pkt_serial               != last_serial ||
                    (is->play_speed > 0.0 && fabs(is->play_speed - is->tempo_graph) > 0.001 &&
                     av_gettime_relative() - is->play_speed_at > 150000);      /* v93: the speed changed and stayed */""")

patch("audio_thread: atempo in the graph", r"""                    if ((ret = configure_audio_filters(is, afilters, 1)) < 0)
                        goto the_end;""", r"""                    {                           /* v93: atempo at the end of the user's filters when the speed is not 1 */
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
                    }""")

patch("audio_thread: stamp the file's own time", r"""                af->pts = (frame->pts == AV_NOPTS_VALUE) ? NAN : frame->pts * av_q2d(tb);
                af->pos = fd ? fd->pkt_pos : -1;""", r"""                af->pts = (frame->pts == AV_NOPTS_VALUE) ? NAN : frame->pts * av_q2d(tb);
                af->tempo = is->tempo_graph;
                if (is->tempo_graph != 1.0 && !isnan(af->pts)) {        /* v93: atempo's time line is sped up: back to the file's own time */
                    if (isnan(is->tempo_start))
                        is->tempo_start = af->pts;
                    af->pts = is->tempo_start + (af->pts - is->tempo_start) * is->tempo_graph;
                }
                af->pos = fd ? fd->pkt_pos : -1;""")

patch("audio_decode_frame: clock in the file's time", r"""        is->audio_clock = af->pts + (double) af->frame->nb_samples / af->frame->sample_rate;
    else
        is->audio_clock = NAN;""", r"""        is->audio_clock = af->pts + (double) af->frame->nb_samples / af->frame->sample_rate * (af->tempo > 0.0 ? af->tempo : 1.0);
    else
        is->audio_clock = NAN;
    is->tempo_now = af->tempo > 0.0 ? af->tempo : 1.0;      /* v93 */""")

patch("audio callback: clock speed", r"""        set_clock_at(&is->audclk, is->audio_clock - (double)(2 * is->audio_hw_buf_size + is->audio_write_buf_size) / is->audio_tgt.bytes_per_sec, is->audio_clock_serial, audio_callback_time / 1000000.0);""",
r"""        set_clock_at(&is->audclk, is->audio_clock - (double)(2 * is->audio_hw_buf_size + is->audio_write_buf_size) / is->audio_tgt.bytes_per_sec * is->tempo_now, is->audio_clock_serial, audio_callback_time / 1000000.0);
        is->audclk.speed = is->tempo_now;       /* v93: the file's time runs this much faster than the clock of the computer */""")

# ---- the crossfade starts when the real time left is the crossfade ----
patch("crossfade: real time left", r"""    rem = dur - pos;
    next = queue_next();""", r"""    rem = (dur - pos) / ui_vtempo(is);          /* v93: seconds of real time (at 2x the last 4 s of a file last 2 s) */
    next = queue_next();""")

if state["ok"] == 0:
    print("Already applied.")
    sys.exit(0)
open(PATH, "w", encoding="utf-8").write(src)
print("Done: %d edits applied, %d were already there." % (state["ok"], state["already"]))
