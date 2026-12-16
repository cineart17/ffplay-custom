#!/usr/bin/env python3
# ffplay-custom v101l (needs v101k): music card with disc and controls, live waveform, hover times, miniplayer waveform.
# Run inside ffmpeg-6.1.1:  python3 ~/build/patch_queue_v101l.py
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
if "v101l" in src:
    sys.exit("v101l is already applied, nothing changed")
done = 0

def edit(old, new, upto=None):
    """replace old (or everything from old up to, not including, upto)"""
    global src, done
    if src.count(old) != 1:
        sys.exit("edit %d: expected 1 match, found %d; nothing written:\n%s" % (done + 1, src.count(old), old))
    a = src.index(old)
    b = a + len(old)
    if upto is not None:
        b = src.find(upto, a)
        if b < 0:
            sys.exit("edit %d: end marker not found; nothing written" % (done + 1))
    src = src[:a] + new + src[b:]
    done += 1

# samples are kept for every song, so the bars can move with the sound
edit("""               if (is->show_mode != SHOW_MODE_VIDEO || ui_ms_on)
                   update_sample_display""", """               update_sample_display       /* v101l: always, the waveforms move with the sound */""",
     upto="(is, (int16_t *)is->audio_buf, audio_size);")

edit("""static SDL_Rect ui_ms_sk, ui_ms_bt[5], ui_ms_vl;     /* previous, play, next, speaker, queue; volume line */""",
     """static SDL_Rect ui_ms_sk, ui_ms_bt[5], ui_ms_vl;     /* previous, play, next, speaker, queue; volume line */
static SDL_Rect ui_ms_wv;                            /* v101l: the waveform under the card */""")

edit("static void ui_vwave(const char *path,", r"""/* v101l: how loud the sound being heard now is, 0 to 1 (quick to rise, slower to fall) */
static double ui_wave_level(VideoState *is)
{
    static double lv;
    static int64_t t0;
    static VideoState *who;
    int64_t now = av_gettime_relative();
    double dt = av_clipd((now - t0) / 1e6, 0.0, 0.1), want = 0.0, sum = 0.0;
    int ch = is->audio_tgt.ch_layout.nb_channels, delay, i, start, n;

    if (who != is) {
        who = is;
        lv = 0.0;
    }
    if (!is->paused && ch > 0 && is->audio_st) {
        delay = is->audio_write_buf_size / (2 * ch);
        if (audio_callback_time)
            delay -= (int)((now - audio_callback_time) * is->audio_tgt.freq / 1000000);
        delay = FFMAX(delay, 0) + 1024;
        start = compute_mod(is->sample_array_index - delay * ch, SAMPLE_ARRAY_SIZE);
        n = 1024 * ch;
        for (i = 0; i < n; i += 2) {
            double s = is->sample_array[(start + i) % SAMPLE_ARRAY_SIZE] / 32768.0;
            sum += s * s;
        }
        want = av_clipd(sqrt(sum / (n / 2)) * 3.2, 0.0, 1.0);
    }
    t0 = now;
    lv += (want - lv) * (1.0 - exp(-dt * (want > lv ? 30.0 : 8.0)));
    return lv;
}

/* v101l: the time under the pointer, in a small pill above a seek surface */
static void ui_time_tip(const SDL_Rect *r, int hx, int hy, double dur)
{
    char s[32];
    SDL_Rect p;

    if (dur <= 0.0 || r->w <= 0 || hx < r->x || hx >= r->x + r->w || hy < r->y - 4 || hy >= r->y + r->h + 4 ||
        ui_menu_open || ui_prefs_open || ui_q_open || ui_info_open || ui_ctx_open)
        return;
    ui_fmt_clock(s, sizeof(s), (hx - r->x) / (double)r->w * dur, dur >= 3600);
    p.w = ui_text_width(s, 13) + 16;
    p.h = 22;
    p.x = av_clip(hx - p.w / 2, r->x, r->x + FFMAX(r->w - p.w, 0));
    p.y = r->y - p.h - 6;
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 205);
    ui_rr_fill(&p, p.h / 2);
    ui_label_c(p.x + p.w / 2, p.y + p.h / 2, s, 13, 255, 255, 255, 255);
}

""" + "static void ui_vwave(const char *path,")

# the waveform: accent colour, moving with the sound
edit("static void ui_vwave(const char *path, const SDL_Rect *r, double frac, int bw, int pitch, int alpha)",
     "static void ui_vwave(VideoState *is, const char *path, const SDL_Rect *r, double frac, int bw, int pitch, int alpha, int round)")
edit("""    int have = ui_wave_get(path, wv), n = FFMAX((r->w + pitch - bw) / pitch, 1), i, j;
""", """    int have = ui_wave_get(path, wv), n = FFMAX((r->w + pitch - bw) / pitch, 1), i, j;
    double lv = is ? ui_wave_level(is) : 0.0, tm = (av_gettime_relative() % 1000000000) / 1e6;
    int x0 = r->x + (r->w - ((n - 1) * pitch + bw)) / 2;      /* v101l: exactly centred */
""")
edit("""        h = bw * 2 + (int)(v * FFMAX(r->h - bw * 2, 0));
        t = (SDL_Rect){ r->x + i * pitch,""", """        {   /* v101l: every bar dances with the loudness, most around the playing point */
            double near = (i - frac * n) / 7.0, dance = 0.5 + 0.5 * sin(tm * 9.0 + i * 0.9) * sin(tm * 5.3 - i * 0.37);
            v = av_clipd(v * (0.68 + lv * 0.45 * dance) + lv * (0.10 * dance + 0.35 * exp(-near * near)), 0.0, 1.0);
        }
        h = bw * 2 + (int)(v * FFMAX(r->h - bw * 2, 0));
        t = (SDL_Rect){ x0 + i * pitch,""")
edit("""        SDL_SetRenderDrawColor(renderer, 255, 255, 255, ((i + 0.5) / n <= frac ? 255 : 90) * alpha / 255);
        ui_rr_fill(&t, bw / 2);""", """        if ((i + 0.5) / n <= frac)
            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, alpha);
        else
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 80 * alpha / 255);
        if (round)
            ui_rr_fill(&t, bw / 2);
        else
            SDL_RenderFillRect(renderer, &t);       /* the PiP window: no cached round shapes */""")

# layout: the card on the left (cover, seek line, controls), the text on the right, the waveform under the card
edit("    int side = tall ? FFMIN(W * 84 / 100, H * 42 / 100)", r"""    double k = av_clipd(H / 720.0, 0.85, 1.5);
    int hh = av_clip(H * 11 / 100, 36, 110), top = av_clip(H * 9 / 100, 50, 110), ctrl = (int)(92 * k);
    int side = tall ? FFMIN(W * 58 / 100, H * 36 / 100) : FFMIN(H - top - ctrl - hh - 72, W * 34 / 100);
    int pad, cx, cy, discr, right, tc, tw, ty, by, gap, sy, i, x, cw = 0, ch = 0;
    int px = av_clip(H / 18, 18, 44), bx, lybot;
    SDL_Rect card;
    int vol = is->muted ? 0 : is->audio_volume, hov, spk;
    int64_t now = av_gettime_relative();
    double dur = is->ic && is->ic->duration > 0 ? is->ic->duration / (double)AV_TIME_BASE : 0.0;
    double pos = get_master_clock(is), frac, want;
    const char *path = q_items[q_pos];
""", upto="    SDL_Texture *cov = ui_cov_get(path, &cw, &ch);\n    AVDictionaryEntry *e;")

edit("""    tx = tc - tw / 2;
    bx = tc - 2 * gap - 14;
""", """    side = FFMAX(side, 96);
    pad = av_clip(side / 16, 10, 28);
    discr = side * 46 / 100;
    card.w = side + 2 * pad;
    card.h = pad + side + ctrl + pad / 2;
    card.x = tall ? (W - card.w) / 2 : av_clip(W * 6 / 100, 16, 140);
    card.y = tall ? top : top + FFMAX((H - top - card.h - hh - 32) / 3, 0);
    cx = card.x + pad;
    cy = card.y + pad;
    right = card.x + card.w + discr;                /* where the disc ends */
    tc = tall ? W / 2 : (right + W) / 2;
    tw = tall ? W - 48 : FFMAX(W - right - 40, 120);
    ty = tall ? card.y + card.h + 28 : cy + 16;
    lybot = tall ? H - hh - 44 : H - 28;
    sy = cy + side + (int)(26 * k);                 /* the seek line, and the buttons under it */
    by = sy + (int)(40 * k);
    gap = av_clip((side - 36) / 4, 28, 92);
    bx = card.x + card.w / 2 - (4 * gap + 38) / 2;
""")

edit("""        ui_ly_draw(is, tc, tw, ty + px * 4, tall ? ly - (int)(36 * k) - 24 : by - 60,
""", """        ui_ly_draw(is, tc, tw, ty + px * 4, lybot,
""")
edit("""    ui_ly_draw(is, tc, tw, ty + px * 4, tall ? ly - (int)(36 * k) - 24 : by - 60,     /* v100 */
""", """    ui_ly_draw(is, tc, tw, ty + px * 4, lybot,      /* v100 */
""")

# card, disc, seek line, waveform
edit("    /* the live waveform (only a picture), and the seek bar below it */", r"""    /* v101l: the card, the disc coming out from behind it, the flat seek line and the waveform */
    {
        static double ang, keep;
        static int64_t t_ang;
        static const char *kpath;
        SDL_Rect sh = { card.x + 4, card.y + 8, card.w, card.h }, old, cut;
        SDL_Rect line = { cx, sy - 2, side, 4 }, fill;
        int clipped = SDL_RenderIsClipEnabled(renderer), sr, sg, sb;

        if (!is->paused)
            ang = fmod(ang + av_clipd((now - t_ang) / 1e6, 0.0, 0.1) * 0.9, 6.28318531);
        t_ang = now;
        if (!ui_pip_music_now(is)) {
            SDL_Color dcol;
            SDL_Texture *dpic = ui_cov_tone(path, &dcol);

            SDL_RenderGetClipRect(renderer, &old);
            cut = (SDL_Rect){ card.x + card.w, 0, discr + 2, H };
            SDL_RenderSetClipRect(renderer, &cut);
            ui_flow_disc(card.x + card.w, card.y + card.h / 2.0, discr, ang, 255, dpic, dcol);
            SDL_RenderSetClipRect(renderer, clipped ? &old : NULL);
        }
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        SDL_SetRenderDrawColor(renderer, 0, 0, 0, 70);
        ui_rr_fill(&sh, pad + 4);
        SDL_SetRenderDrawColor(renderer, 34, 32, 30, 255);
        ui_rr_fill(&card, pad + 4);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 12);
        ui_rr_fill(&card, pad + 4);

        /* where the song is: never back to the start while the clock is still finding a seek */
        if (kpath != path) {
            kpath = path;
            keep = 0.0;
        }
        frac = keep;
        if (dur > 0 && !isnan(pos) && !is->seek_req)
            frac = av_clipd((pos - (is->ic->start_time != AV_NOPTS_VALUE ? is->ic->start_time / (double)AV_TIME_BASE : 0)) / dur, 0, 1);
        if (now - ui_ms_seek_t < 700000 && fabs(frac - ui_ms_seek_f) > 0.01)
            frac = ui_ms_seek_f;
        keep = frac;

        ui_col_pick(cfg_seekc, &sr, &sg, &sb);
        fill = line;
        fill.w = (int)(line.w * frac + 0.5);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 60);
        SDL_RenderFillRect(renderer, &line);
        SDL_SetRenderDrawColor(renderer, sr, sg, sb, 255);
        SDL_RenderFillRect(renderer, &fill);
        ui_fan(line.x + fill.w, sy, 6 * k, 0, 6.28318531, 20, 255, 255, 255, 255);
        ui_ms_sk = (SDL_Rect){ cx, sy - 10, side, 20 };

        ui_ms_wv = (SDL_Rect){ card.x, 0, card.w, hh };
        ui_ms_wv.y = tall ? H - hh - 24 : (card.y + card.h + H - hh) / 2;
        ui_vwave(is, path, &ui_ms_wv, frac, 4, 8, 255, 1);
    }

""", upto="    /* previous, play or pause, next, speaker, queue: spread out */")

edit("""        ui_ms_bt[i] = (SDL_Rect){ bx + i * gap - 4, by - 22, 44, 44 };""",
     """        ui_ms_bt[i] = (SDL_Rect){ bx + i * gap + 18 - FFMIN(gap, 44) / 2, by - 22, FFMIN(gap, 44), 44 };""")

# the queue button gives way while the volume line is unfolded
edit("""    x = FFMAX(bx + 4 * gap, ui_ms_vl.x + ui_ms_vl.w + 12);
    ui_ms_bt[4] = (SDL_Rect){ x - 4, by - 22, 44, 44 };
    for (i = 0; i < 3; i++)""", """    x = bx + 4 * gap;
    ui_ms_bt[4] = (SDL_Rect){ x + 18 - FFMIN(gap, 44) / 2, by - 22, FFMIN(gap, 44), 44 };
    if (ui_ms_vl.w > 16 && ui_ms_vl.x + ui_ms_vl.w > ui_ms_bt[4].x)
        ui_ms_bt[4].w = 0;
    for (i = 0; ui_ms_bt[4].w && i < 3; i++)""")

# hover times (drawn last, over everything)
edit("""                    ui_vi_until = now + 120000; /* keep drawing while it grows */
            }
        }
    }
}
""", """                    ui_vi_until = now + 120000; /* keep drawing while it grows */
            }
        }
    }
    ui_time_tip(&ui_ms_sk, ui_hov_x, ui_hov_y, dur);
    ui_time_tip(&ui_ms_wv, ui_hov_x, ui_hov_y, dur);
}
""")

# click and drag on the music screen's waveform
edit("""    if (ui_ms_drag == 1 && is->ic->duration > 0) {
        double f = av_clipd((x - ui_ms_sk.x) / (double)ui_ms_sk.w, 0, 0.995);""",
     """    if ((ui_ms_drag == 1 || ui_ms_drag == 3) && is->ic->duration > 0) {
        const SDL_Rect *s = ui_ms_drag == 3 ? &ui_ms_wv : &ui_ms_sk;     /* v101l */
        double f = av_clipd((x - s->x) / (double)FFMAX(s->w, 1), 0, 0.995);""")
edit("""    for (i = 0; i < 5; i++)
        if (ui_ms_in(&ui_ms_bt[i], x, y))""", """    if (ui_ms_in(&ui_ms_wv, x, y)) {
        ui_ms_drag = 3;
        ui_ms_set(is, x);
        return 1;
    }
    for (i = 0; i < 5; i++)
        if (ui_ms_in(&ui_ms_bt[i], x, y))""")

# queue view: same live waveform, with the hover time
edit("""            ui_vwave(q_items[q_pos], &ui_qw_r, wfrac, 4, 9, nal);""",
     """            ui_vwave(is, q_items[q_pos], &ui_qw_r, wfrac, 4, 9, nal, 1);
            ui_time_tip(&ui_qw_r, ui_hov_x, ui_hov_y, wdur);""")

# the music miniplayer gets its bars back
edit("""    char title[96], count[24];
} UiPipMusic;""", """    char title[96], count[24];
    const char *play;                           /* v101l: the file that is playing */
} UiPipMusic;""")
edit("""    m->q = q_pos;
    m->c = av_clip(c,""", """    m->q = q_pos;
    m->play = q_pos >= 0 && q_pos < q_count ? q_items[q_pos] : NULL;
    m->c = av_clip(c,""")
edit("""title = h >= 170 && m->n > 0;
    UiPipCv *mid""", """title = h >= 170 && m->n > 0;
    int wh = h >= 170 ? av_clip(h / 9, 16, 40) : 0;     /* v101l: the waveform's strip, above the seek bar */
    UiPipCv *mid""")
edit("""    top = (avail - S0 - (title ? 38 : 0)) / 2;""", """    if (wh) {
        avail -= wh + 8;
        S0 = av_clip((int)FFMIN(avail * (title ? 0.60 : 0.80), w * 0.36), 32, 320);
    }
    top = (avail - S0 - (title ? 38 : 0)) / 2;""")
edit("""            ui_pip_label_c(t, w / 2, ty + 17, m->count, 12, 220, 220, 220, 140);
    }
""", """            ui_pip_label_c(t, w / 2, ty + 17, m->count, 12, 220, 220, 220, 140);
    }
    if (wh && m->play && t->is && t->is->ic && t->is->ic->duration > 0) {
        VideoState *is = t->is;
        SDL_Rect wr = { w * 12 / 100, avail + 2, w * 76 / 100, wh };
        double pos = get_master_clock(is), f = 0.0;

        if (isnan(pos))
            pos = is->seek_pos / (double)AV_TIME_BASE;
        if (is->ic->start_time != AV_NOPTS_VALUE)
            pos -= is->ic->start_time / (double)AV_TIME_BASE;
        f = t->pip_seeking ? t->pipx.seek_f : av_clipd(pos / (is->ic->duration / (double)AV_TIME_BASE), 0.0, 1.0);
        ui_vwave(is, m->play, &wr, f, 3, 6, 255, 0);
    }
""")
edit("""    if (!newf && !force && !anim && !moving && now - t->pip_drawn < 500000)""",
     """    if (!newf && !force && !anim && !moving && now - t->pip_drawn < (music && is && !is->paused ? 33000 : 500000))""")

open(PATH, "w", encoding="utf-8").write(src)
print("v101l applied: %d edits" % done)
