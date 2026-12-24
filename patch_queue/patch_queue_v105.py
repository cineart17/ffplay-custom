#!/usr/bin/env python3
"""v105: A-B loop and Screenshot in the Playback panel. Run from ~/build/ffmpeg-6.1.1."""
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
if "UI_PB_ABLOOP" in s:
    sys.exit("Already applied")

def edit(name, old, new):
    global s
    if s.count(old) != 1:
        sys.exit("FAILED %s: %d matches, nothing written" % (name, s.count(old)))
    s = s.replace(old, new)
    print("ok:", name)

edit("row types", "UI_PB_EQBACK, UI_PB_EQNORM,", "UI_PB_EQBACK, UI_PB_EQNORM, UI_PB_ABLOOP, UI_PB_SHOT,")

edit("loop and screenshot", "static void ui_pb_add(UiPbRow *r, int *n, int type, int idx, int h)\n{", r'''/* ----- v105: A-B loop. It belongs to one file; a seek outside it ends it. ----- */
static int ui_ab_state = 0;             /* 0 = off, 1 = A is set, 2 = looping */
static double ui_ab_a, ui_ab_b;
static char ui_ab_url[4096];
static int64_t ui_ab_at = 0;            /* when it last jumped back */

static int ui_ab_mine(VideoState *is)
{
    return is && is->ic && ui_ab_state && !strcmp(ui_ab_url, is->ic->url);
}

static void ui_ab_click(VideoState *is)
{
    double t = is && is->ic ? get_master_clock(is) : NAN;

    if (isnan(t))
        return;
    if (!ui_ab_mine(is)) {
        av_strlcpy(ui_ab_url, is->ic->url, sizeof(ui_ab_url));
        ui_ab_a = t;
        ui_ab_state = 1;
    } else if (ui_ab_state == 1 && t > ui_ab_a + 0.5) {
        ui_ab_b = t;
        ui_ab_state = 2;
    } else if (ui_ab_state == 1) {
        ui_apl_say("Play further on, then set B");
    } else {
        ui_ab_state = 0;
    }
}

static void ui_ab_tick(VideoState *is)
{
    double t;

    if (ui_ab_state != 2 || !ui_ab_mine(is) || is->seek_req || av_gettime_relative() - ui_ab_at < 700000)
        return;
    t = get_master_clock(is);
    if (isnan(t))
        return;
    if (t < ui_ab_a - 1.5 || t > ui_ab_b + 1.5)
        ui_ab_state = 0;
    else if (t >= ui_ab_b) {
        ui_ab_at = av_gettime_relative();
        stream_seek(is, (int64_t)(ui_ab_a * AV_TIME_BASE), 0, 0);
    }
}

/* v105: the picture on screen, saved as a PNG in ~/Pictures/ffplay-custom (subtitles are not drawn into it) */
static void ui_screenshot(VideoState *is)
{
    const AVCodec *codec = avcodec_find_encoder(AV_CODEC_ID_PNG);
    AVCodecContext *c = NULL;
    AVFrame *src, *rgb = NULL;
    AVPacket *pkt = NULL;
    struct SwsContext *sws = NULL;
    char path[1200], stamp[32];
    const char *home = getenv("HOME");
    time_t now = time(NULL);
    FILE *f;
    int ok = 0;

    if (!is || !is->video_st || !home || !codec || !is->pictq.rindex_shown)
        goto end;
    src = frame_queue_peek_last(&is->pictq)->frame;
    if (!src || !src->data[0])
        goto end;
    if (!(rgb = av_frame_alloc()) || !(pkt = av_packet_alloc()) || !(c = avcodec_alloc_context3(codec)))
        goto end;
    rgb->format = c->pix_fmt = AV_PIX_FMT_RGB24;
    rgb->width = c->width = src->width;
    rgb->height = c->height = src->height;
    c->time_base = (AVRational){1, 25};
    sws = sws_getContext(src->width, src->height, src->format, src->width, src->height, AV_PIX_FMT_RGB24,
                         SWS_BICUBIC, NULL, NULL, NULL);
    if (!sws || av_frame_get_buffer(rgb, 0) < 0 || avcodec_open2(c, codec, NULL) < 0)
        goto end;
    sws_setColorspaceDetails(sws, sws_getCoefficients(src->colorspace == AVCOL_SPC_BT709 ||
                             (src->colorspace == AVCOL_SPC_UNSPECIFIED && src->height >= 720) ? SWS_CS_ITU709 : SWS_CS_ITU601),
                             src->color_range == AVCOL_RANGE_JPEG, sws_getCoefficients(SWS_CS_DEFAULT), 1, 0, 1 << 16, 1 << 16);
    sws_scale(sws, (const uint8_t * const *)src->data, src->linesize, 0, src->height, rgb->data, rgb->linesize);
    if (avcodec_send_frame(c, rgb) < 0 || avcodec_receive_packet(c, pkt) < 0)
        goto end;
    snprintf(path, sizeof(path), "%s/Pictures", home);
    mkdir(path, 0755);
    av_strlcat(path, "/ffplay-custom", sizeof(path));
    mkdir(path, 0755);
    strftime(stamp, sizeof(stamp), "%Y%m%d-%H%M%S", localtime(&now));
    snprintf(path, sizeof(path), "%s/Pictures/ffplay-custom/shot-%s-%03d.png", home, stamp,
             (int)(av_gettime() / 1000 % 1000));
    if ((f = fopen(path, "wb"))) {
        ok = fwrite(pkt->data, 1, pkt->size, f) == pkt->size;
        ok = !fclose(f) && ok;
    }
end:
    if (ok)
        ui_apl_say("Saved to Pictures/ffplay-custom");
    else
        ui_apl_say("Could not save the screenshot");
    sws_freeContext(sws);
    av_packet_free(&pkt);
    av_frame_free(&rgb);
    avcodec_free_context(&c);
}

static void ui_pb_add(UiPbRow *r, int *n, int type, int idx, int h)
{''')

edit("rows", "    ui_pb_add(r, &n, UI_PB_EQROW, 0, UI_PB_ROW);            /* v101 */\n",
"""    ui_pb_add(r, &n, UI_PB_EQROW, 0, UI_PB_ROW);            /* v101 */
    if (is) {                                               /* v105 */
        ui_pb_add(r, &n, UI_PB_ABLOOP, 0, UI_PB_ROW);
        if (ui_st_real_video(is))
            ui_pb_add(r, &n, UI_PB_SHOT, 0, UI_PB_ROW);
    }
""")

edit("draw", '        case UI_PB_EQNORM:\n            ui_eq_switch(',
"""        case UI_PB_ABLOOP:
        case UI_PB_SHOT: {
            int ab = ui_ab_mine(cur_tab->is) ? ui_ab_state : 0;
            const char *t = rows[i].type == UI_PB_SHOT ? "Screenshot" :
                            ab == 2 ? "Clear A-B loop" : ab == 1 ? "A-B loop: set B" : "A-B loop: set A";

            ui_pb_icon(&r, rows[i].type == UI_PB_SHOT ? UI_IC_FILE : UI_IC_CLOCK, hot);
            ui_label(r.x + 20 + UI_Q_ICW, r.y + r.h / 2, t, 18, 240, 240, 240, hot ? 255 : 220);
            break;
        }
        case UI_PB_EQNORM:
            ui_eq_switch(""")

edit("click", "        case UI_PB_EQNORM:\n            cfg_normalize = !cfg_normalize;",
"""        case UI_PB_ABLOOP:
            ui_ab_click(cur_tab->is);
            break;
        case UI_PB_SHOT:
            ui_screenshot(cur_tab->is);
            break;
        case UI_PB_EQNORM:
            cfg_normalize = !cfg_normalize;""")

edit("loop check", "        remaining_time = REFRESH_RATE;\n", "        ui_ab_tick(is);                 /* v105 */\n        remaining_time = REFRESH_RATE;\n")
open(P, "w", encoding="utf-8").write(s)
print("Done: v105")
