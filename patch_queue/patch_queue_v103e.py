#!/usr/bin/env python3
# v103e: video backdrop. Run in ~/build/ffmpeg-6.1.1
import sys

P = 'fftools/ffplay.c'
src = open(P, encoding='utf-8').read()
done = skip = fail = 0

def edit(name, old, new):
    global src, done, skip, fail
    if new in src:
        skip += 1
        print('skip   ', name)
    elif src.count(old) == 1:
        src = src.replace(old, new)
        done += 1
        print('ok     ', name)
    else:
        fail += 1
        print('FAILED ', name)

edit('the video player',
r'''/* One frame of the chosen flower backdrop, W x H.''',
r'''/* ----- v103e: the video backdrop -----
   Plays ~/.config/ffplay-custom/backdrop.mp4 in a loop behind the music and idle screens. The file is made
   small and blurred beforehand, so here it only has to be decoded and copied: one frame when one is due. */
static int ui_vbd_draw(int W, int H, int still)
{
    static AVFormatContext *fmt;
    static AVCodecContext *dec;
    static AVPacket *pkt;
    static AVFrame *frame;
    static SDL_Texture *tex;
    static int stream = -1, tried = 0, have = 0;
    static double step, due;
    double now = av_gettime_relative() / 1000000.0;
    SDL_Rect src, full = { 0, 0, W, H };
    int got = 0, i, ret;

    if (!tried) {                                   /* open the file once */
        const char *home = getenv("HOME");
        const AVCodec *codec = NULL;
        char path[1024];

        tried = 1;
        snprintf(path, sizeof(path), "%s/.config/ffplay-custom/backdrop.mp4", home ? home : ".");
        if (avformat_open_input(&fmt, path, NULL, NULL) < 0 || avformat_find_stream_info(fmt, NULL) < 0)
            return 0;
        stream = av_find_best_stream(fmt, AVMEDIA_TYPE_VIDEO, -1, -1, &codec, 0);
        if (stream < 0 || !codec)
            return 0;
        dec = avcodec_alloc_context3(codec);
        if (!dec || avcodec_parameters_to_context(dec, fmt->streams[stream]->codecpar) < 0 ||
            avcodec_open2(dec, codec, NULL) < 0 || dec->pix_fmt != AV_PIX_FMT_YUV420P)
            return 0;
        step = av_q2d(fmt->streams[stream]->avg_frame_rate);
        step = step > 1.0 ? 1.0 / step : 0.04;      /* seconds per frame */
        pkt = av_packet_alloc();
        frame = av_frame_alloc();
        tex = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_IYUV, SDL_TEXTUREACCESS_STREAMING, dec->width, dec->height);
        have = pkt && frame && tex;
    }
    if (!have || W <= 0 || H <= 0)
        return 0;

    if (due == 0.0 || now - due > 0.5)              /* first frame, or back after a while: don't rush to catch up */
        due = now;
    if (now >= due && (!still || due == now)) {
        for (i = 0; i < 200 && !got; i++) {         /* read until one frame comes out */
            ret = avcodec_receive_frame(dec, frame);
            if (ret >= 0) {
                got = 1;
            } else if (ret == AVERROR_EOF) {        /* the end: start again */
                av_seek_frame(fmt, stream, 0, AVSEEK_FLAG_BACKWARD);
                avcodec_flush_buffers(dec);
            } else if (av_read_frame(fmt, pkt) < 0) {
                avcodec_send_packet(dec, NULL);     /* no more packets: get the last frames out */
            } else {
                if (pkt->stream_index == stream)
                    avcodec_send_packet(dec, pkt);
                av_packet_unref(pkt);
            }
        }
        if (got) {
            SDL_UpdateYUVTexture(tex, NULL, frame->data[0], frame->linesize[0],
                                 frame->data[1], frame->linesize[1], frame->data[2], frame->linesize[2]);
            av_frame_unref(frame);
            due += step;
        }
    }

    /* fill the window and crop what sticks out, so the picture is never stretched */
    src.w = dec->width;
    src.h = dec->height;
    if ((int64_t)dec->width * H > (int64_t)dec->height * W)
        src.w = (int)((int64_t)dec->height * W / H);
    else
        src.h = (int)((int64_t)dec->width * H / W);
    src.x = (dec->width - src.w) / 2;
    src.y = (dec->height - src.h) / 2;
    SDL_RenderCopy(renderer, tex, &src, &full);

    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 120); /* dark veil: keeps white text readable on bright clips */
    SDL_RenderFillRect(renderer, &full);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
    return 1;
}

/* One frame of the chosen flower backdrop, W x H.''')

edit('video first, petals if there is no file',
r'''    if (W <= 0 || H <= 0 || !ui_fl_prepare())
        return 0;
''',
r'''    if (cfg_backdrop == 5 && ui_vbd_draw(W, H, still))     /* v103e */
        return 1;
    if (W <= 0 || H <= 0 || !ui_fl_prepare())
        return 0;
''')

edit('petals as the fallback',
r'''    if (cfg_backdrop == 1) {                        /* Petals:''',
r'''    if (cfg_backdrop == 1 || cfg_backdrop == 5) {   /* Petals:''')

edit('video behind cover art too',
r'''if (cfg_backdrop >= 1 && cfg_backdrop <= 3 && !ui_flow_video(is)''',
r'''if (cfg_backdrop >= 1 && cfg_backdrop != 4 && !ui_flow_video(is)''')

edit('video on the idle screen',
r'''if (cfg_backdrop < 1 || cfg_backdrop > 3 || !ui_fl_scene''',
r'''if (cfg_backdrop < 1 || cfg_backdrop == 4 || !ui_fl_scene''')

edit('setting allows 5',
r'''&cfg_backdrop, 0, 0, 4, 0,''',
r'''&cfg_backdrop, 0, 0, 5, 0,''')

edit('setting help',
r'''3 = bloom pulse, 4 = aurora" },''',
r'''3 = bloom pulse, 4 = aurora, 5 = video" },''')

edit('six choices',
r'''#define UI_TH_BD    5
''',
r'''#define UI_TH_BD    6
''')

edit('Video chip',
r'''"Bloom", "Aurora" };''',
r'''"Bloom", "Aurora", "Video" };''')

if fail:
    sys.exit('FAILED: %d edit(s) did not match, nothing was written' % fail)
if done:
    open(P, 'w', encoding='utf-8').write(src)
print('%d applied, %d already there' % (done, skip))
