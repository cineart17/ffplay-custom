/*
 * Copyright (c) 2003 Fabrice Bellard
 *
 * This file is part of FFmpeg.
 *
 * FFmpeg is free software; you can redistribute it and/or
 * modify it under the terms of the GNU Lesser General Public
 * License as published by the Free Software Foundation; either
 * version 2.1 of the License, or (at your option) any later version.
 *
 * FFmpeg is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
 * Lesser General Public License for more details.
 *
 * You should have received a copy of the GNU Lesser General Public
 * License along with FFmpeg; if not, write to the Free Software
 * Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston, MA 02110-1301 USA
 */

/*
 * ffplay-custom: this is a modified version of fftools/ffplay.c from FFmpeg 6.1.1.
 * Modified by Cine, first changed in 2026 (the dates of later changes are in the git history of the
 * ffplay-custom repository, and the list of changes is in its CHANGELOG.md).
 * It is still licensed under the GNU Lesser General Public License, version 2.1 or later, like the original.
 */

/**
 * @file
 * simple media player based on the FFmpeg libraries
 */

#include "config.h"
#include "config_components.h"
#include <inttypes.h>
#include <math.h>
#include <limits.h>
#include <signal.h>
#include <stdint.h>

#include "libavutil/avstring.h"
#include "libavutil/channel_layout.h"
#include "libavutil/eval.h"
#include "libavutil/mathematics.h"
#include "libavutil/pixdesc.h"
#include "libavutil/imgutils.h"
#include "libavutil/dict.h"
#include "libavutil/fifo.h"
#include "libavutil/parseutils.h"
#include "libavutil/samplefmt.h"
#include "libavutil/time.h"
#include "libavutil/bprint.h"
#include "libavformat/avformat.h"
#include "libavdevice/avdevice.h"
#include "libswscale/swscale.h"
#include "libavutil/opt.h"
#include "libavutil/tx.h"
#include "libswresample/swresample.h"

#include "libavfilter/avfilter.h"
#include "libavfilter/buffersink.h"
#include "libavfilter/buffersrc.h"

#include <SDL.h>
#include <SDL_thread.h>

#include "cmdutils.h"
#include "opt_common.h"

const char program_name[] = "ffplay";
const int program_birth_year = 2003;

#define MAX_QUEUE_SIZE (64 * 1024 * 1024)       /* big: audio keeps flowing while the picture is late */
#define MIN_FRAMES 25
#define EXTERNAL_CLOCK_MIN_FRAMES 2
#define EXTERNAL_CLOCK_MAX_FRAMES 10

/* Minimum SDL audio buffer size, in samples. */
#define SDL_AUDIO_MIN_BUFFER_SIZE 512
/* Calculate actual buffer size keeping in mind not cause too frequent audio callbacks */
#define SDL_AUDIO_MAX_CALLBACKS_PER_SEC 30

/* Step size for volume control in dB */
#define SDL_VOLUME_STEP (0.75)

/* no AV sync correction is done if below the minimum AV sync threshold */
#define AV_SYNC_THRESHOLD_MIN 0.04
/* AV sync correction is done if above the maximum AV sync threshold */
#define AV_SYNC_THRESHOLD_MAX 0.1
/* If a frame duration is longer than this, it will not be duplicated to compensate AV sync */
#define AV_SYNC_FRAMEDUP_THRESHOLD 0.1
/* no AV correction is done if too big error */
#define AV_NOSYNC_THRESHOLD 10.0

/* maximum audio speed change to get correct sync */
#define SAMPLE_CORRECTION_PERCENT_MAX 10

/* external clock speed adjustment constants for realtime sources based on buffer fullness */
#define EXTERNAL_CLOCK_SPEED_MIN  0.900
#define EXTERNAL_CLOCK_SPEED_MAX  1.010
#define EXTERNAL_CLOCK_SPEED_STEP 0.001

/* we use about AUDIO_DIFF_AVG_NB A-V differences to make the average */
#define AUDIO_DIFF_AVG_NB   20

/* polls for possible required screen refresh at least this often, should be less than 1/fps */
#define REFRESH_RATE 0.01

/* NOTE: the size must be big enough to compensate the hardware audio buffersize size */
/* TODO: We assume that a decoded and resampled frame fits into this buffer */
#define SAMPLE_ARRAY_SIZE (8 * 65536)

#define CURSOR_HIDE_DELAY cfg_hide_delay

#define USE_ONEPASS_SUBTITLE_RENDER 1

typedef struct MyAVPacketList {
    AVPacket *pkt;
    int serial;
} MyAVPacketList;

typedef struct PacketQueue {
    AVFifo *pkt_list;
    int nb_packets;
    int size;
    int64_t duration;
    int abort_request;
    int serial;
    SDL_mutex *mutex;
    SDL_cond *cond;
} PacketQueue;

#define VIDEO_PICTURE_QUEUE_SIZE 3
#define SUBPICTURE_QUEUE_SIZE 16
#define SAMPLE_QUEUE_SIZE 9
#define FRAME_QUEUE_SIZE FFMAX(SAMPLE_QUEUE_SIZE, FFMAX(VIDEO_PICTURE_QUEUE_SIZE, SUBPICTURE_QUEUE_SIZE))

typedef struct AudioParams {
    int freq;
    AVChannelLayout ch_layout;
    enum AVSampleFormat fmt;
    int frame_size;
    int bytes_per_sec;
} AudioParams;

typedef struct Clock {
    double pts;           /* clock base */
    double pts_drift;     /* clock base minus time at which we updated the clock */
    double last_updated;
    double speed;
    int serial;           /* clock is based on a packet with this serial */
    int paused;
    int *queue_serial;    /* pointer to the current packet queue serial, used for obsolete clock detection */
} Clock;

typedef struct FrameData {
    int64_t pkt_pos;
} FrameData;

/* Common struct for handling all types of decoded data and allocated render buffers. */
typedef struct Frame {
    AVFrame *frame;
    AVSubtitle sub;
    int serial;
    double pts;           /* presentation timestamp for the frame */
    double duration;      /* estimated duration of the frame */
    int64_t pos;          /* byte position of the frame in the input file */
    int width;
    int height;
    int format;
    AVRational sar;
    int uploaded;
    int flip_v;
} Frame;

typedef struct FrameQueue {
    Frame queue[FRAME_QUEUE_SIZE];
    int rindex;
    int windex;
    int size;
    int max_size;
    int keep_last;
    int rindex_shown;
    SDL_mutex *mutex;
    SDL_cond *cond;
    PacketQueue *pktq;
} FrameQueue;

enum {
    AV_SYNC_AUDIO_MASTER, /* default choice */
    AV_SYNC_VIDEO_MASTER,
    AV_SYNC_EXTERNAL_CLOCK, /* synchronize to an external clock */
};

typedef struct Decoder {
    AVPacket *pkt;
    PacketQueue *queue;
    AVCodecContext *avctx;
    int pkt_serial;
    int finished;
    int packet_pending;
    SDL_cond *empty_queue_cond;
    int64_t start_pts;
    AVRational start_pts_tb;
    int64_t next_pts;
    AVRational next_pts_tb;
    SDL_Thread *decoder_tid;
} Decoder;

typedef struct VideoState {
    SDL_Thread *read_tid;
    const AVInputFormat *iformat;
    int abort_request;
    int force_refresh;
    int paused;
    int last_paused;
    int queue_attachments_req;
    int seek_req;
    int seek_flags;
    int64_t seek_pos;
    int64_t seek_rel;
    int read_pause_return;
    AVFormatContext *ic;
    int realtime;

    Clock audclk;
    Clock vidclk;
    Clock extclk;

    FrameQueue pictq;
    FrameQueue subpq;
    FrameQueue sampq;

    Decoder auddec;
    Decoder viddec;
    Decoder subdec;

    int audio_stream;

    int av_sync_type;

    double audio_clock;
    int audio_clock_serial;
    double audio_diff_cum; /* used for AV difference average computation */
    double audio_diff_avg_coef;
    double audio_diff_threshold;
    int audio_diff_avg_count;
    AVStream *audio_st;
    PacketQueue audioq;
    int audio_hw_buf_size;
    uint8_t *audio_buf;
    uint8_t *audio_buf1;
    unsigned int audio_buf_size; /* in bytes */
    unsigned int audio_buf1_size;
    int audio_buf_index; /* in bytes */
    int audio_write_buf_size;
    int audio_volume;
    float xf_gain;              /* 0 to 1: how loud this stream is during a crossfade */
    SDL_AudioDeviceID audio_dev_id;  /* this stream's own audio device (two streams play during a crossfade) */
    float level;                /* how loud the sound going out is (0 to 1), for the cover art backdrop */
    unsigned stream_id;         /* a number that is different for every stream that is opened */
    int muted;
    struct AudioParams audio_src;
    struct AudioParams audio_filter_src;
    struct AudioParams audio_tgt;
    struct SwrContext *swr_ctx;
    int frame_drops_early;
    int frame_drops_late;

    enum ShowMode {
        SHOW_MODE_NONE = -1, SHOW_MODE_VIDEO = 0, SHOW_MODE_WAVES, SHOW_MODE_RDFT, SHOW_MODE_NB
    } show_mode;
    int16_t sample_array[SAMPLE_ARRAY_SIZE];
    int sample_array_index;
    int last_i_start;
    AVTXContext *rdft;
    av_tx_fn rdft_fn;
    int rdft_bits;
    float *real_data;
    AVComplexFloat *rdft_data;
    int xpos;
    double last_vis_time;
    SDL_Texture *vis_texture;
    SDL_Texture *sub_texture;
    SDL_Texture *vid_texture;

    int subtitle_stream;
    AVStream *subtitle_st;
    PacketQueue subtitleq;

    double frame_timer;
    double frame_last_returned_time;
    double frame_last_filter_delay;
    int video_stream;
    AVStream *video_st;
    PacketQueue videoq;
    double max_frame_duration;      // maximum duration of a frame - above this, we consider the jump a timestamp discontinuity
    struct SwsContext *sub_convert_ctx;
    int eof;
    int seek_precise;           /* the seek in progress must land exactly on its time */
    int prec_v, prec_a;         /* 1 = pictures / sound before prec_target are still being skipped */
    int prec_ser_v, prec_ser_a; /* the queue serial those frames belong to */
    double prec_target;         /* seconds */
    volatile int ui_hold;       /* the reader saw the end of the last video: pause on its last picture */
    int ui_held;                /* 0 = not held, 1 = paused on the last picture, 2 = restarting */
    int ui_thumb_id;            /* the seek previews of this stream: 0 = not started, -1 = none, else their number */
    double ui_seek_step;        /* v40: the step of the Left/Right keys for this file, in seconds (0 = not known: ffplay's 10) */
    int ui_seek_exact;          /* v41: 1 = the key frames of this file are so close that a step can land exactly on its time */

    char *filename;
    int width, height, xleft, ytop;
    int step;

    int vfilter_idx;
    AVFilterContext *in_video_filter;   // the first filter in the video chain
    AVFilterContext *out_video_filter;  // the last filter in the video chain
    AVFilterContext *in_audio_filter;   // the first filter in the audio chain
    AVFilterContext *out_audio_filter;  // the last filter in the audio chain
    AVFilterGraph *agraph;              // audio filter graph

    int last_video_stream, last_audio_stream, last_subtitle_stream;

    SDL_cond *continue_read_thread;
} VideoState;

/* options specified by the user */
static const AVInputFormat *file_iformat;
static const char *input_filename;
static const char *window_title;
static int default_width  = 640;
static int default_height = 480;
static int screen_width  = 0;
static int screen_height = 0;
static int screen_left = SDL_WINDOWPOS_CENTERED;
static int screen_top = SDL_WINDOWPOS_CENTERED;
static int audio_disable;
static int video_disable;
static int subtitle_disable;
static const char* wanted_stream_spec[AVMEDIA_TYPE_NB] = {0};
static int seek_by_bytes = -1;
static float seek_interval = 10;
static int display_disable;
static int borderless = 1;
static int alwaysontop;
static int startup_volume = 100;
static int show_status = -1;
static int av_sync_type = AV_SYNC_AUDIO_MASTER;
static int64_t start_time = AV_NOPTS_VALUE;
static int64_t duration = AV_NOPTS_VALUE;
static int fast = 0;
static int genpts = 0;
static int lowres = 0;
static int decoder_reorder_pts = -1;
static int autoexit = 1;
static int exit_on_keydown;
static int exit_on_mousedown;
static int loop = 1;
static int framedrop = -1;
static int infinite_buffer = -1;
static enum ShowMode show_mode = SHOW_MODE_NONE;
static const char *audio_codec_name;
static const char *subtitle_codec_name;
static const char *video_codec_name;
double rdftspeed = 0.02;
static int64_t cursor_last_shown;
static int cursor_hidden = 0;
static const char **vfilters_list = NULL;
static int nb_vfilters = 0;
static char *afilters = NULL;
static int autorotate = 1;
static int find_stream_info = 1;
static int filter_nbthreads = 0;

/* current context */
static int is_full_screen = 0;
static int64_t audio_callback_time;

#define FF_QUIT_EVENT    (SDL_USEREVENT + 2)
#define FF_TAB_EVENT     (SDL_USEREVENT + 5)     /* v87: wakes the loops when another tab was asked for */

/* ----- v86: one tab -----
   Everything that belongs to one playing thing is in a struct Tab: its window and renderer, its audio device, the stream
   playing in it, its play queue (with shuffle and repeat), the sleep timer, the crossfade and the volume that goes from one item
   to the next. Today there is one tab, ui_tabs[0], and cur_tab points at it. The names the code uses are the names of the
   fields, so the playing code reads as it did: window is written cur_tab->window (SDL_Event has a member called window, which
   a macro would break), the others are macros for cur_tab->name. What is shared by every tab (colors, keys, folders, the bar
   layout, the settings table) stays a global. */
typedef struct Tab {
    SDL_Window *window;                 /* its window (the one window today; a tab in picture in picture gets its own) */
    SDL_Renderer *renderer;
    SDL_RendererInfo renderer_info;
    SDL_AudioDeviceID audio_dev;
    char **q_items;
    int q_count;
    int q_pos;
    int q_step;
    int ui_session_volume;
    unsigned char *q_played;
    int *q_seq;
    int q_seq_next;
    int q_shuffle;
    int q_forced;
    char **q_buried;
    int q_buried_n;
    int q_cap;
    char *q_sleep_item;
    int q_hold;
    int64_t q_sleep_end;
    int ui_sleep_sel;
    int ui_user_skip;
    int q_repeat;
    int q_user_ended;
    int ui_played_any;
    float xf_open_gain;
    float ui_sleep_gain;
    VideoState *xf_stream;
    char *xf_name;
    char *xf_failed;
    VideoState *is;                     /* the stream playing in this tab (NULL while it is on the idle screen) */
    int used;                           /* v87: 1 = this slot is an open tab */
    int parked_paused;                  /* v87: 1 = the tab was left while playing, so it was paused (coming back plays it on) */
    int q_home;                         /* v90: 1 = the Home button sent this tab to its idle screen (Play there goes on with the item it was on) */
    int close_at_end;                   /* v90: Tab Options: 1 = the tab closes when its queue ends */
} Tab;

#define UI_TAB_MAX 16
static Tab ui_tabs[UI_TAB_MAX] = {
    [0] = {
        .used = 1,
        .q_pos = -1,
        .q_step = 1,
        .ui_session_volume = -1,
        .q_forced = -1,
        .xf_open_gain = 1.0f,
        .ui_sleep_gain = 1.0f
    }
};
static Tab *cur_tab = &ui_tabs[0];      /* the tab that is shown and gets the keys */
static int ui_ntabs = 1;                        /* how many tabs are open */
static int ui_tab_order[UI_TAB_MAX] = { 0 };    /* v87: the slots of ui_tabs[] in the order of the strip */
static int ui_tab_want = -1;                    /* v87: the slot the loops should go to (-1 = none) */
static int ui_tab_close_slot = -1;              /* v87: the tab to close once the loops have left it */
static int ui_tab_left = 0;                     /* v87: how event_loop was left for another tab: 1 = parked, 2 = closed */
static void ui_tab_close_cur(void);
static void ui_tab_request(int slot);           /* v89: the menu code is above the tab code */

#define renderer           (cur_tab->renderer)
#define renderer_info      (cur_tab->renderer_info)
#define audio_dev          (cur_tab->audio_dev)
#define q_items            (cur_tab->q_items)
#define q_count            (cur_tab->q_count)
#define q_pos              (cur_tab->q_pos)
#define q_step             (cur_tab->q_step)
#define ui_session_volume  (cur_tab->ui_session_volume)
#define q_played           (cur_tab->q_played)
#define q_seq              (cur_tab->q_seq)
#define q_seq_next         (cur_tab->q_seq_next)
#define q_shuffle          (cur_tab->q_shuffle)
#define q_forced           (cur_tab->q_forced)
#define q_buried           (cur_tab->q_buried)
#define q_buried_n         (cur_tab->q_buried_n)
#define q_cap              (cur_tab->q_cap)
#define q_sleep_item       (cur_tab->q_sleep_item)
#define q_hold             (cur_tab->q_hold)
#define q_home             (cur_tab->q_home)
#define q_sleep_end        (cur_tab->q_sleep_end)
#define ui_sleep_sel       (cur_tab->ui_sleep_sel)
#define ui_user_skip       (cur_tab->ui_user_skip)
#define q_repeat           (cur_tab->q_repeat)
#define q_user_ended       (cur_tab->q_user_ended)
#define ui_played_any      (cur_tab->ui_played_any)
#define xf_open_gain       (cur_tab->xf_open_gain)
#define ui_sleep_gain      (cur_tab->ui_sleep_gain)
#define xf_stream          (cur_tab->xf_stream)
#define xf_name            (cur_tab->xf_name)
#define xf_failed          (cur_tab->xf_failed)


static const struct TextureFormatEntry {
    enum AVPixelFormat format;
    int texture_fmt;
} sdl_texture_format_map[] = {
    { AV_PIX_FMT_RGB8,           SDL_PIXELFORMAT_RGB332 },
    { AV_PIX_FMT_RGB444,         SDL_PIXELFORMAT_RGB444 },
    { AV_PIX_FMT_RGB555,         SDL_PIXELFORMAT_RGB555 },
    { AV_PIX_FMT_BGR555,         SDL_PIXELFORMAT_BGR555 },
    { AV_PIX_FMT_RGB565,         SDL_PIXELFORMAT_RGB565 },
    { AV_PIX_FMT_BGR565,         SDL_PIXELFORMAT_BGR565 },
    { AV_PIX_FMT_RGB24,          SDL_PIXELFORMAT_RGB24 },
    { AV_PIX_FMT_BGR24,          SDL_PIXELFORMAT_BGR24 },
    { AV_PIX_FMT_0RGB32,         SDL_PIXELFORMAT_RGB888 },
    { AV_PIX_FMT_0BGR32,         SDL_PIXELFORMAT_BGR888 },
    { AV_PIX_FMT_NE(RGB0, 0BGR), SDL_PIXELFORMAT_RGBX8888 },
    { AV_PIX_FMT_NE(BGR0, 0RGB), SDL_PIXELFORMAT_BGRX8888 },
    { AV_PIX_FMT_RGB32,          SDL_PIXELFORMAT_ARGB8888 },
    { AV_PIX_FMT_RGB32_1,        SDL_PIXELFORMAT_RGBA8888 },
    { AV_PIX_FMT_BGR32,          SDL_PIXELFORMAT_ABGR8888 },
    { AV_PIX_FMT_BGR32_1,        SDL_PIXELFORMAT_BGRA8888 },
    { AV_PIX_FMT_YUV420P,        SDL_PIXELFORMAT_IYUV },
    { AV_PIX_FMT_YUYV422,        SDL_PIXELFORMAT_YUY2 },
    { AV_PIX_FMT_UYVY422,        SDL_PIXELFORMAT_UYVY },
    { AV_PIX_FMT_NONE,           SDL_PIXELFORMAT_UNKNOWN },
};

static int opt_add_vfilter(void *optctx, const char *opt, const char *arg)
{
    int ret = GROW_ARRAY(vfilters_list, nb_vfilters);
    if (ret < 0)
        return ret;

    vfilters_list[nb_vfilters - 1] = arg;
    return 0;
}

static inline
int cmp_audio_fmts(enum AVSampleFormat fmt1, int64_t channel_count1,
                   enum AVSampleFormat fmt2, int64_t channel_count2)
{
    /* If channel count == 1, planar and non-planar formats are the same */
    if (channel_count1 == 1 && channel_count2 == 1)
        return av_get_packed_sample_fmt(fmt1) != av_get_packed_sample_fmt(fmt2);
    else
        return channel_count1 != channel_count2 || fmt1 != fmt2;
}

static int packet_queue_put_private(PacketQueue *q, AVPacket *pkt)
{
    MyAVPacketList pkt1;
    int ret;

    if (q->abort_request)
       return -1;


    pkt1.pkt = pkt;
    pkt1.serial = q->serial;

    ret = av_fifo_write(q->pkt_list, &pkt1, 1);
    if (ret < 0)
        return ret;
    q->nb_packets++;
    q->size += pkt1.pkt->size + sizeof(pkt1);
    q->duration += pkt1.pkt->duration;
    /* XXX: should duplicate packet data in DV case */
    SDL_CondSignal(q->cond);
    return 0;
}

static int packet_queue_put(PacketQueue *q, AVPacket *pkt)
{
    AVPacket *pkt1;
    int ret;

    pkt1 = av_packet_alloc();
    if (!pkt1) {
        av_packet_unref(pkt);
        return -1;
    }
    av_packet_move_ref(pkt1, pkt);

    SDL_LockMutex(q->mutex);
    ret = packet_queue_put_private(q, pkt1);
    SDL_UnlockMutex(q->mutex);

    if (ret < 0)
        av_packet_free(&pkt1);

    return ret;
}

static int packet_queue_put_nullpacket(PacketQueue *q, AVPacket *pkt, int stream_index)
{
    pkt->stream_index = stream_index;
    return packet_queue_put(q, pkt);
}

/* packet queue handling */
static int packet_queue_init(PacketQueue *q)
{
    memset(q, 0, sizeof(PacketQueue));
    q->pkt_list = av_fifo_alloc2(1, sizeof(MyAVPacketList), AV_FIFO_FLAG_AUTO_GROW);
    if (!q->pkt_list)
        return AVERROR(ENOMEM);
    q->mutex = SDL_CreateMutex();
    if (!q->mutex) {
        av_log(NULL, AV_LOG_FATAL, "SDL_CreateMutex(): %s\n", SDL_GetError());
        return AVERROR(ENOMEM);
    }
    q->cond = SDL_CreateCond();
    if (!q->cond) {
        av_log(NULL, AV_LOG_FATAL, "SDL_CreateCond(): %s\n", SDL_GetError());
        return AVERROR(ENOMEM);
    }
    q->abort_request = 1;
    return 0;
}

static void packet_queue_flush(PacketQueue *q)
{
    MyAVPacketList pkt1;

    SDL_LockMutex(q->mutex);
    while (av_fifo_read(q->pkt_list, &pkt1, 1) >= 0)
        av_packet_free(&pkt1.pkt);
    q->nb_packets = 0;
    q->size = 0;
    q->duration = 0;
    q->serial++;
    SDL_UnlockMutex(q->mutex);
}

static void packet_queue_destroy(PacketQueue *q)
{
    packet_queue_flush(q);
    av_fifo_freep2(&q->pkt_list);
    SDL_DestroyMutex(q->mutex);
    SDL_DestroyCond(q->cond);
}

static void packet_queue_abort(PacketQueue *q)
{
    SDL_LockMutex(q->mutex);

    q->abort_request = 1;

    SDL_CondSignal(q->cond);

    SDL_UnlockMutex(q->mutex);
}

static void packet_queue_start(PacketQueue *q)
{
    SDL_LockMutex(q->mutex);
    q->abort_request = 0;
    q->serial++;
    SDL_UnlockMutex(q->mutex);
}

/* return < 0 if aborted, 0 if no packet and > 0 if packet.  */
static int packet_queue_get(PacketQueue *q, AVPacket *pkt, int block, int *serial)
{
    MyAVPacketList pkt1;
    int ret;

    SDL_LockMutex(q->mutex);

    for (;;) {
        if (q->abort_request) {
            ret = -1;
            break;
        }

        if (av_fifo_read(q->pkt_list, &pkt1, 1) >= 0) {
            q->nb_packets--;
            q->size -= pkt1.pkt->size + sizeof(pkt1);
            q->duration -= pkt1.pkt->duration;
            av_packet_move_ref(pkt, pkt1.pkt);
            if (serial)
                *serial = pkt1.serial;
            av_packet_free(&pkt1.pkt);
            ret = 1;
            break;
        } else if (!block) {
            ret = 0;
            break;
        } else {
            SDL_CondWait(q->cond, q->mutex);
        }
    }
    SDL_UnlockMutex(q->mutex);
    return ret;
}

static int decoder_init(Decoder *d, AVCodecContext *avctx, PacketQueue *queue, SDL_cond *empty_queue_cond) {
    memset(d, 0, sizeof(Decoder));
    d->pkt = av_packet_alloc();
    if (!d->pkt)
        return AVERROR(ENOMEM);
    d->avctx = avctx;
    d->queue = queue;
    d->empty_queue_cond = empty_queue_cond;
    d->start_pts = AV_NOPTS_VALUE;
    d->pkt_serial = -1;
    return 0;
}

static int decoder_decode_frame(Decoder *d, AVFrame *frame, AVSubtitle *sub) {
    int ret = AVERROR(EAGAIN);

    for (;;) {
        if (d->queue->serial == d->pkt_serial) {
            do {
                if (d->queue->abort_request)
                    return -1;

                switch (d->avctx->codec_type) {
                    case AVMEDIA_TYPE_VIDEO:
                        ret = avcodec_receive_frame(d->avctx, frame);
                        if (ret >= 0) {
                            if (decoder_reorder_pts == -1) {
                                frame->pts = frame->best_effort_timestamp;
                            } else if (!decoder_reorder_pts) {
                                frame->pts = frame->pkt_dts;
                            }
                        }
                        break;
                    case AVMEDIA_TYPE_AUDIO:
                        ret = avcodec_receive_frame(d->avctx, frame);
                        if (ret >= 0) {
                            AVRational tb = (AVRational){1, frame->sample_rate};
                            if (frame->pts != AV_NOPTS_VALUE)
                                frame->pts = av_rescale_q(frame->pts, d->avctx->pkt_timebase, tb);
                            else if (d->next_pts != AV_NOPTS_VALUE)
                                frame->pts = av_rescale_q(d->next_pts, d->next_pts_tb, tb);
                            if (frame->pts != AV_NOPTS_VALUE) {
                                d->next_pts = frame->pts + frame->nb_samples;
                                d->next_pts_tb = tb;
                            }
                        }
                        break;
                }
                if (ret == AVERROR_EOF) {
                    d->finished = d->pkt_serial;
                    avcodec_flush_buffers(d->avctx);
                    return 0;
                }
                if (ret >= 0)
                    return 1;
            } while (ret != AVERROR(EAGAIN));
        }

        do {
            if (d->queue->nb_packets == 0)
                SDL_CondSignal(d->empty_queue_cond);
            if (d->packet_pending) {
                d->packet_pending = 0;
            } else {
                int old_serial = d->pkt_serial;
                if (packet_queue_get(d->queue, d->pkt, 1, &d->pkt_serial) < 0)
                    return -1;
                if (old_serial != d->pkt_serial) {
                    avcodec_flush_buffers(d->avctx);
                    d->finished = 0;
                    d->next_pts = d->start_pts;
                    d->next_pts_tb = d->start_pts_tb;
                }
            }
            if (d->queue->serial == d->pkt_serial)
                break;
            av_packet_unref(d->pkt);
        } while (1);

        if (d->avctx->codec_type == AVMEDIA_TYPE_SUBTITLE) {
            int got_frame = 0;
            ret = avcodec_decode_subtitle2(d->avctx, sub, &got_frame, d->pkt);
            if (ret < 0) {
                ret = AVERROR(EAGAIN);
            } else {
                if (got_frame && !d->pkt->data) {
                    d->packet_pending = 1;
                }
                ret = got_frame ? 0 : (d->pkt->data ? AVERROR(EAGAIN) : AVERROR_EOF);
            }
            av_packet_unref(d->pkt);
        } else {
            if (d->pkt->buf && !d->pkt->opaque_ref) {
                FrameData *fd;

                d->pkt->opaque_ref = av_buffer_allocz(sizeof(*fd));
                if (!d->pkt->opaque_ref)
                    return AVERROR(ENOMEM);
                fd = (FrameData*)d->pkt->opaque_ref->data;
                fd->pkt_pos = d->pkt->pos;
            }

            if (avcodec_send_packet(d->avctx, d->pkt) == AVERROR(EAGAIN)) {
                av_log(d->avctx, AV_LOG_ERROR, "Receive_frame and send_packet both returned EAGAIN, which is an API violation.\n");
                d->packet_pending = 1;
            } else {
                av_packet_unref(d->pkt);
            }
        }
    }
}

static void decoder_destroy(Decoder *d) {
    av_packet_free(&d->pkt);
    avcodec_free_context(&d->avctx);
}

static void frame_queue_unref_item(Frame *vp)
{
    av_frame_unref(vp->frame);
    avsubtitle_free(&vp->sub);
}

static int frame_queue_init(FrameQueue *f, PacketQueue *pktq, int max_size, int keep_last)
{
    int i;
    memset(f, 0, sizeof(FrameQueue));
    if (!(f->mutex = SDL_CreateMutex())) {
        av_log(NULL, AV_LOG_FATAL, "SDL_CreateMutex(): %s\n", SDL_GetError());
        return AVERROR(ENOMEM);
    }
    if (!(f->cond = SDL_CreateCond())) {
        av_log(NULL, AV_LOG_FATAL, "SDL_CreateCond(): %s\n", SDL_GetError());
        return AVERROR(ENOMEM);
    }
    f->pktq = pktq;
    f->max_size = FFMIN(max_size, FRAME_QUEUE_SIZE);
    f->keep_last = !!keep_last;
    for (i = 0; i < f->max_size; i++)
        if (!(f->queue[i].frame = av_frame_alloc()))
            return AVERROR(ENOMEM);
    return 0;
}

static void frame_queue_destroy(FrameQueue *f)
{
    int i;
    for (i = 0; i < f->max_size; i++) {
        Frame *vp = &f->queue[i];
        frame_queue_unref_item(vp);
        av_frame_free(&vp->frame);
    }
    SDL_DestroyMutex(f->mutex);
    SDL_DestroyCond(f->cond);
}

static void frame_queue_signal(FrameQueue *f)
{
    SDL_LockMutex(f->mutex);
    SDL_CondSignal(f->cond);
    SDL_UnlockMutex(f->mutex);
}

static Frame *frame_queue_peek(FrameQueue *f)
{
    return &f->queue[(f->rindex + f->rindex_shown) % f->max_size];
}

static Frame *frame_queue_peek_next(FrameQueue *f)
{
    return &f->queue[(f->rindex + f->rindex_shown + 1) % f->max_size];
}

static Frame *frame_queue_peek_last(FrameQueue *f)
{
    return &f->queue[f->rindex];
}

static Frame *frame_queue_peek_writable(FrameQueue *f)
{
    /* wait until we have space to put a new frame */
    SDL_LockMutex(f->mutex);
    while (f->size >= f->max_size &&
           !f->pktq->abort_request) {
        SDL_CondWait(f->cond, f->mutex);
    }
    SDL_UnlockMutex(f->mutex);

    if (f->pktq->abort_request)
        return NULL;

    return &f->queue[f->windex];
}

static Frame *frame_queue_peek_readable(FrameQueue *f)
{
    /* wait until we have a readable a new frame */
    SDL_LockMutex(f->mutex);
    while (f->size - f->rindex_shown <= 0 &&
           !f->pktq->abort_request) {
        SDL_CondWait(f->cond, f->mutex);
    }
    SDL_UnlockMutex(f->mutex);

    if (f->pktq->abort_request)
        return NULL;

    return &f->queue[(f->rindex + f->rindex_shown) % f->max_size];
}

static void frame_queue_push(FrameQueue *f)
{
    if (++f->windex == f->max_size)
        f->windex = 0;
    SDL_LockMutex(f->mutex);
    f->size++;
    SDL_CondSignal(f->cond);
    SDL_UnlockMutex(f->mutex);
}

static void frame_queue_next(FrameQueue *f)
{
    if (f->keep_last && !f->rindex_shown) {
        f->rindex_shown = 1;
        return;
    }
    frame_queue_unref_item(&f->queue[f->rindex]);
    if (++f->rindex == f->max_size)
        f->rindex = 0;
    SDL_LockMutex(f->mutex);
    f->size--;
    SDL_CondSignal(f->cond);
    SDL_UnlockMutex(f->mutex);
}

/* return the number of undisplayed frames in the queue */
static int frame_queue_nb_remaining(FrameQueue *f)
{
    return f->size - f->rindex_shown;
}

/* return last shown position */
static int64_t frame_queue_last_pos(FrameQueue *f)
{
    Frame *fp = &f->queue[f->rindex];
    if (f->rindex_shown && fp->serial == f->pktq->serial)
        return fp->pos;
    else
        return -1;
}

static void decoder_abort(Decoder *d, FrameQueue *fq)
{
    packet_queue_abort(d->queue);
    frame_queue_signal(fq);
    SDL_WaitThread(d->decoder_tid, NULL);
    d->decoder_tid = NULL;
    packet_queue_flush(d->queue);
}

static inline void fill_rectangle(int x, int y, int w, int h)
{
    SDL_Rect rect;
    rect.x = x;
    rect.y = y;
    rect.w = w;
    rect.h = h;
    if (w && h)
        SDL_RenderFillRect(renderer, &rect);
}

static int realloc_texture(SDL_Texture **texture, Uint32 new_format, int new_width, int new_height, SDL_BlendMode blendmode, int init_texture)
{
    Uint32 format;
    int access, w, h;
    if (!*texture || SDL_QueryTexture(*texture, &format, &access, &w, &h) < 0 || new_width != w || new_height != h || new_format != format) {
        void *pixels;
        int pitch;
        if (*texture)
            SDL_DestroyTexture(*texture);
        if (!(*texture = SDL_CreateTexture(renderer, new_format, SDL_TEXTUREACCESS_STREAMING, new_width, new_height)))
            return -1;
        if (SDL_SetTextureBlendMode(*texture, blendmode) < 0)
            return -1;
        if (init_texture) {
            if (SDL_LockTexture(*texture, NULL, &pixels, &pitch) < 0)
                return -1;
            memset(pixels, 0, pitch * new_height);
            SDL_UnlockTexture(*texture);
        }
        av_log(NULL, AV_LOG_VERBOSE, "Created %dx%d texture with %s.\n", new_width, new_height, SDL_GetPixelFormatName(new_format));
    }
    return 0;
}

static void calculate_display_rect(SDL_Rect *rect,
                                   int scr_xleft, int scr_ytop, int scr_width, int scr_height,
                                   int pic_width, int pic_height, AVRational pic_sar)
{
    AVRational aspect_ratio = pic_sar;
    int64_t width, height, x, y;

    if (av_cmp_q(aspect_ratio, av_make_q(0, 1)) <= 0)
        aspect_ratio = av_make_q(1, 1);

    aspect_ratio = av_mul_q(aspect_ratio, av_make_q(pic_width, pic_height));

    /* XXX: we suppose the screen has a 1.0 pixel ratio */
    height = scr_height;
    width = av_rescale(height, aspect_ratio.num, aspect_ratio.den) & ~1;
    if (width > scr_width) {
        width = scr_width;
        height = av_rescale(width, aspect_ratio.den, aspect_ratio.num) & ~1;
    }
    x = (scr_width - width) / 2;
    y = (scr_height - height) / 2;
    rect->x = scr_xleft + x;
    rect->y = scr_ytop  + y;
    rect->w = FFMAX((int)width,  1);
    rect->h = FFMAX((int)height, 1);
}

static void get_sdl_pix_fmt_and_blendmode(int format, Uint32 *sdl_pix_fmt, SDL_BlendMode *sdl_blendmode)
{
    int i;
    *sdl_blendmode = SDL_BLENDMODE_NONE;
    *sdl_pix_fmt = SDL_PIXELFORMAT_UNKNOWN;
    if (format == AV_PIX_FMT_RGB32   ||
        format == AV_PIX_FMT_RGB32_1 ||
        format == AV_PIX_FMT_BGR32   ||
        format == AV_PIX_FMT_BGR32_1)
        *sdl_blendmode = SDL_BLENDMODE_BLEND;
    for (i = 0; i < FF_ARRAY_ELEMS(sdl_texture_format_map) - 1; i++) {
        if (format == sdl_texture_format_map[i].format) {
            *sdl_pix_fmt = sdl_texture_format_map[i].texture_fmt;
            return;
        }
    }
}

static int upload_texture(SDL_Texture **tex, AVFrame *frame)
{
    int ret = 0;
    Uint32 sdl_pix_fmt;
    SDL_BlendMode sdl_blendmode;
    get_sdl_pix_fmt_and_blendmode(frame->format, &sdl_pix_fmt, &sdl_blendmode);
    if (realloc_texture(tex, sdl_pix_fmt == SDL_PIXELFORMAT_UNKNOWN ? SDL_PIXELFORMAT_ARGB8888 : sdl_pix_fmt, frame->width, frame->height, sdl_blendmode, 0) < 0)
        return -1;
    switch (sdl_pix_fmt) {
        case SDL_PIXELFORMAT_IYUV:
            if (frame->linesize[0] > 0 && frame->linesize[1] > 0 && frame->linesize[2] > 0) {
                ret = SDL_UpdateYUVTexture(*tex, NULL, frame->data[0], frame->linesize[0],
                                                       frame->data[1], frame->linesize[1],
                                                       frame->data[2], frame->linesize[2]);
            } else if (frame->linesize[0] < 0 && frame->linesize[1] < 0 && frame->linesize[2] < 0) {
                ret = SDL_UpdateYUVTexture(*tex, NULL, frame->data[0] + frame->linesize[0] * (frame->height                    - 1), -frame->linesize[0],
                                                       frame->data[1] + frame->linesize[1] * (AV_CEIL_RSHIFT(frame->height, 1) - 1), -frame->linesize[1],
                                                       frame->data[2] + frame->linesize[2] * (AV_CEIL_RSHIFT(frame->height, 1) - 1), -frame->linesize[2]);
            } else {
                av_log(NULL, AV_LOG_ERROR, "Mixed negative and positive linesizes are not supported.\n");
                return -1;
            }
            break;
        default:
            if (frame->linesize[0] < 0) {
                ret = SDL_UpdateTexture(*tex, NULL, frame->data[0] + frame->linesize[0] * (frame->height - 1), -frame->linesize[0]);
            } else {
                ret = SDL_UpdateTexture(*tex, NULL, frame->data[0], frame->linesize[0]);
            }
            break;
    }
    return ret;
}

static void set_sdl_yuv_conversion_mode(AVFrame *frame)
{
#if SDL_VERSION_ATLEAST(2,0,8)
    SDL_YUV_CONVERSION_MODE mode = SDL_YUV_CONVERSION_AUTOMATIC;
    if (frame && (frame->format == AV_PIX_FMT_YUV420P || frame->format == AV_PIX_FMT_YUYV422 || frame->format == AV_PIX_FMT_UYVY422)) {
        if (frame->color_range == AVCOL_RANGE_JPEG)
            mode = SDL_YUV_CONVERSION_JPEG;
        else if (frame->colorspace == AVCOL_SPC_BT709)
            mode = SDL_YUV_CONVERSION_BT709;
        else if (frame->colorspace == AVCOL_SPC_BT470BG || frame->colorspace == AVCOL_SPC_SMPTE170M)
            mode = SDL_YUV_CONVERSION_BT601;
    }
    SDL_SetYUVConversionMode(mode); /* FIXME: no support for linear transfer */
#endif
}

static void ui_cover_backdrop(VideoState *is, int flip);
static int ui_has_cover(VideoState *is);
static void ui_flow_draw(VideoState *is);
static int ui_flow_wants_redraw(VideoState *is);
static int ui_flow_video(VideoState *is);
static void ui_live_grab(VideoState *is, const SDL_Rect *rect, int flip);
static void ui_xf_video_draw(VideoState *is, int to_tile);
static double ui_vflow_p = 0.0;         /* 0 to 1: how far the playing video has shrunk into its tile (it animates when L is pressed) */
static double ui_vflow_ep = 0.0;        /* the same, eased: slow, quick, slow */
static int64_t ui_vflow_t = 0;          /* when the animation was last stepped */
static SDL_Rect ui_live_rect;           /* where the video is drawn full screen (set in video_image_display) */
static int ui_live_ok = 0;              /* 1 = the frame on screen was copied into ui_live_tex in this drawing */
static SDL_Texture *ui_live_tex = NULL; /* the frame on screen, as a picture of its own for the tile */
static int ui_live_w = 0, ui_live_h = 0;
static void ui_flow_swipe(VideoState *is, SDL_Event *ev, int vertical);
static int ui_tv_on(VideoState *is);                    /* v37: the tiled queue view */
static int ui_tv_cap(VideoState *is);
static void ui_tv_swipe_x(VideoState *is, double ax);               /* v38: the parts of a swipe that belong to the tiled view */
static void ui_tv_swipe_y(VideoState *is, double ay);
static int ui_tv_swipe_open(VideoState *is, double ay);
static int ui_tv_key(VideoState *is, SDL_Event *ev);
static int ui_tv_text(VideoState *is, const char *t);
static void ui_tv_enter(VideoState *is);
static void ui_tv_draw(VideoState *is);
static int ui_tv_click(VideoState *is, int x, int y);
static int ui_tv_motion(VideoState *is, int x, int y);
static int ui_tv_release(VideoState *is, int x, int y);
static int ui_tvc_open = 0;                             /* v39: the right-click menu of a tile is showing */
static void ui_pv_request(const char *path);            /* the tile that plays while the mouse rests on it */
static void ui_tv_hover_preview(int hs, int hi, int64_t now);
static void ui_tvc_draw(VideoState *is);
static int ui_tv_ctx_mouse(VideoState *is, SDL_Event *ev);
static int ui_tv_moving = 0;                            /* 1 = the tiled view is animating: keep drawing */
static int ui_grow_on = 0;                              /* 1 = the miniplayer is growing into full screen */
static void ui_pip_save(void);
static void ui_grow_tick(VideoState *is);

static void video_image_display(VideoState *is)
{
    Frame *vp;
    Frame *sp = NULL;
    SDL_Rect rect;

    vp = frame_queue_peek_last(&is->pictq);
    if (is->subtitle_st) {
        if (frame_queue_nb_remaining(&is->subpq) > 0) {
            sp = frame_queue_peek(&is->subpq);

            if (vp->pts >= sp->pts + ((float) sp->sub.start_display_time / 1000)) {
                if (!sp->uploaded) {
                    uint8_t* pixels[4];
                    int pitch[4];
                    int i;
                    if (!sp->width || !sp->height) {
                        sp->width = vp->width;
                        sp->height = vp->height;
                    }
                    if (realloc_texture(&is->sub_texture, SDL_PIXELFORMAT_ARGB8888, sp->width, sp->height, SDL_BLENDMODE_BLEND, 1) < 0)
                        return;

                    for (i = 0; i < sp->sub.num_rects; i++) {
                        AVSubtitleRect *sub_rect = sp->sub.rects[i];

                        sub_rect->x = av_clip(sub_rect->x, 0, sp->width );
                        sub_rect->y = av_clip(sub_rect->y, 0, sp->height);
                        sub_rect->w = av_clip(sub_rect->w, 0, sp->width  - sub_rect->x);
                        sub_rect->h = av_clip(sub_rect->h, 0, sp->height - sub_rect->y);

                        is->sub_convert_ctx = sws_getCachedContext(is->sub_convert_ctx,
                            sub_rect->w, sub_rect->h, AV_PIX_FMT_PAL8,
                            sub_rect->w, sub_rect->h, AV_PIX_FMT_BGRA,
                            0, NULL, NULL, NULL);
                        if (!is->sub_convert_ctx) {
                            av_log(NULL, AV_LOG_FATAL, "Cannot initialize the conversion context\n");
                            return;
                        }
                        if (!SDL_LockTexture(is->sub_texture, (SDL_Rect *)sub_rect, (void **)pixels, pitch)) {
                            sws_scale(is->sub_convert_ctx, (const uint8_t * const *)sub_rect->data, sub_rect->linesize,
                                      0, sub_rect->h, pixels, pitch);
                            SDL_UnlockTexture(is->sub_texture);
                        }
                    }
                    sp->uploaded = 1;
                }
            } else
                sp = NULL;
        }
    }

    calculate_display_rect(&rect, is->xleft, is->ytop, is->width, is->height, vp->width, vp->height, vp->sar);
    set_sdl_yuv_conversion_mode(vp->frame);

    if (!vp->uploaded) {
        if (upload_texture(&is->vid_texture, vp->frame) < 0) {
            set_sdl_yuv_conversion_mode(NULL);
            return;
        }
        vp->uploaded = 1;
        vp->flip_v = vp->frame->linesize[0] < 0;
    }

    ui_cover_backdrop(is, vp->flip_v);      /* behind the cover art: its own colors, glowing */
    ui_live_grab(is, &rect, vp->flip_v);    /* over a video: copy the frame, the tile shows it */
    if (!ui_has_cover(is) && !ui_flow_video(is))    /* a cover is drawn by the queue view instead (ui_flow_draw) */
    {
        SDL_RenderCopyEx(renderer, is->vid_texture, NULL, &rect, 0, NULL, vp->flip_v ? SDL_FLIP_VERTICAL : 0);
        ui_xf_video_draw(is, 0);                /* the next video fades in over the end of this one */
    }
    set_sdl_yuv_conversion_mode(NULL);
    if (sp) {
#if USE_ONEPASS_SUBTITLE_RENDER
        SDL_RenderCopy(renderer, is->sub_texture, NULL, &rect);
#else
        int i;
        double xratio = (double)rect.w / (double)sp->width;
        double yratio = (double)rect.h / (double)sp->height;
        for (i = 0; i < sp->sub.num_rects; i++) {
            SDL_Rect *sub_rect = (SDL_Rect*)sp->sub.rects[i];
            SDL_Rect target = {.x = rect.x + sub_rect->x * xratio,
                               .y = rect.y + sub_rect->y * yratio,
                               .w = sub_rect->w * xratio,
                               .h = sub_rect->h * yratio};
            SDL_RenderCopy(renderer, is->sub_texture, sub_rect, &target);
        }
#endif
    }
}

static inline int compute_mod(int a, int b)
{
    return a < 0 ? a%b + b : a%b;
}

static int ui_aurora_backdrop(VideoState *is) av_unused;
static int ui_bubble_backdrop(VideoState *is);

static void video_audio_display(VideoState *s)
{
    int i, i_start, x, y1, y, ys, delay, n, nb_display_channels;
    int ch, channels, h, h2;
    int64_t time_diff;
    int rdft_bits, nb_freq;

    if (ui_bubble_backdrop(s) && s->show_mode == SHOW_MODE_RDFT)
        return;                         /* the aurora is the picture; waves are drawn over it below */

    for (rdft_bits = 1; (1 << rdft_bits) < 2 * s->height; rdft_bits++)
        ;
    nb_freq = 1 << (rdft_bits - 1);

    /* compute display index : center on currently output samples */
    channels = s->audio_tgt.ch_layout.nb_channels;
    nb_display_channels = channels;
    if (!s->paused) {
        int data_used= s->show_mode == SHOW_MODE_WAVES ? s->width : (2*nb_freq);
        n = 2 * channels;
        delay = s->audio_write_buf_size;
        delay /= n;

        /* to be more precise, we take into account the time spent since
           the last buffer computation */
        if (audio_callback_time) {
            time_diff = av_gettime_relative() - audio_callback_time;
            delay -= (time_diff * s->audio_tgt.freq) / 1000000;
        }

        delay += 2 * data_used;
        if (delay < data_used)
            delay = data_used;

        i_start= x = compute_mod(s->sample_array_index - delay * channels, SAMPLE_ARRAY_SIZE);
        if (s->show_mode == SHOW_MODE_WAVES) {
            h = INT_MIN;
            for (i = 0; i < 1000; i += channels) {
                int idx = (SAMPLE_ARRAY_SIZE + x - i) % SAMPLE_ARRAY_SIZE;
                int a = s->sample_array[idx];
                int b = s->sample_array[(idx + 4 * channels) % SAMPLE_ARRAY_SIZE];
                int c = s->sample_array[(idx + 5 * channels) % SAMPLE_ARRAY_SIZE];
                int d = s->sample_array[(idx + 9 * channels) % SAMPLE_ARRAY_SIZE];
                int score = a - d;
                if (h < score && (b ^ c) < 0) {
                    h = score;
                    i_start = idx;
                }
            }
        }

        s->last_i_start = i_start;
    } else {
        i_start = s->last_i_start;
    }

    if (s->show_mode == SHOW_MODE_WAVES) {
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 255);

        /* total height for one channel */
        h = s->height / nb_display_channels;
        /* graph height / 2 */
        h2 = (h * 9) / 20;
        for (ch = 0; ch < nb_display_channels; ch++) {
            i = i_start + ch;
            y1 = s->ytop + ch * h + (h / 2); /* position of center line */
            for (x = 0; x < s->width; x++) {
                y = (s->sample_array[i] * h2) >> 15;
                if (y < 0) {
                    y = -y;
                    ys = y1 - y;
                } else {
                    ys = y1;
                }
                fill_rectangle(s->xleft + x, ys, 1, y);
                i += channels;
                if (i >= SAMPLE_ARRAY_SIZE)
                    i -= SAMPLE_ARRAY_SIZE;
            }
        }

        SDL_SetRenderDrawColor(renderer, 0, 0, 255, 255);

        for (ch = 1; ch < nb_display_channels; ch++) {
            y = s->ytop + ch * h;
            fill_rectangle(s->xleft, y, s->width, 1);
        }
    } else {
        int err = 0;
        if (realloc_texture(&s->vis_texture, SDL_PIXELFORMAT_ARGB8888, s->width, s->height, SDL_BLENDMODE_NONE, 1) < 0)
            return;

        if (s->xpos >= s->width)
            s->xpos = 0;
        nb_display_channels= FFMIN(nb_display_channels, 2);
        if (rdft_bits != s->rdft_bits) {
            const float rdft_scale = 1.0;
            av_tx_uninit(&s->rdft);
            av_freep(&s->real_data);
            av_freep(&s->rdft_data);
            s->rdft_bits = rdft_bits;
            s->real_data = av_malloc_array(nb_freq, 4 *sizeof(*s->real_data));
            s->rdft_data = av_malloc_array(nb_freq + 1, 2 *sizeof(*s->rdft_data));
            err = av_tx_init(&s->rdft, &s->rdft_fn, AV_TX_FLOAT_RDFT,
                             0, 1 << rdft_bits, &rdft_scale, 0);
        }
        if (err < 0 || !s->rdft_data) {
            av_log(NULL, AV_LOG_ERROR, "Failed to allocate buffers for RDFT, switching to waves display\n");
            s->show_mode = SHOW_MODE_WAVES;
        } else {
            float *data_in[2];
            AVComplexFloat *data[2];
            SDL_Rect rect = {.x = s->xpos, .y = 0, .w = 1, .h = s->height};
            uint32_t *pixels;
            int pitch;
            for (ch = 0; ch < nb_display_channels; ch++) {
                data_in[ch] = s->real_data + 2 * nb_freq * ch;
                data[ch] = s->rdft_data + nb_freq * ch;
                i = i_start + ch;
                for (x = 0; x < 2 * nb_freq; x++) {
                    double w = (x-nb_freq) * (1.0 / nb_freq);
                    data_in[ch][x] = s->sample_array[i] * (1.0 - w * w);
                    i += channels;
                    if (i >= SAMPLE_ARRAY_SIZE)
                        i -= SAMPLE_ARRAY_SIZE;
                }
                s->rdft_fn(s->rdft, data[ch], data_in[ch], sizeof(float));
                data[ch][0].im = data[ch][nb_freq].re;
                data[ch][nb_freq].re = 0;
            }
            /* Least efficient way to do this, we should of course
             * directly access it but it is more than fast enough. */
            if (!SDL_LockTexture(s->vis_texture, &rect, (void **)&pixels, &pitch)) {
                pitch >>= 2;
                pixels += pitch * s->height;
                for (y = 0; y < s->height; y++) {
                    double w = 1 / sqrt(nb_freq);
                    int a = sqrt(w * sqrt(data[0][y].re * data[0][y].re + data[0][y].im * data[0][y].im));
                    int b = (nb_display_channels == 2 ) ? sqrt(w * hypot(data[1][y].re, data[1][y].im))
                                                        : a;
                    a = FFMIN(a, 255);
                    b = FFMIN(b, 255);
                    pixels -= pitch;
                    *pixels = (a << 16) + (b << 8) + ((a+b) >> 1);
                }
                SDL_UnlockTexture(s->vis_texture);
            }
            SDL_RenderCopy(renderer, s->vis_texture, NULL, NULL);
        }
        if (!s->paused)
            s->xpos++;
    }
}

static void stream_component_close(VideoState *is, int stream_index)
{
    AVFormatContext *ic = is->ic;
    AVCodecParameters *codecpar;

    if (stream_index < 0 || stream_index >= ic->nb_streams)
        return;
    codecpar = ic->streams[stream_index]->codecpar;

    switch (codecpar->codec_type) {
    case AVMEDIA_TYPE_AUDIO:
        decoder_abort(&is->auddec, &is->sampq);
        SDL_CloseAudioDevice(is->audio_dev_id);
        decoder_destroy(&is->auddec);
        swr_free(&is->swr_ctx);
        av_freep(&is->audio_buf1);
        is->audio_buf1_size = 0;
        is->audio_buf = NULL;

        if (is->rdft) {
            av_tx_uninit(&is->rdft);
            av_freep(&is->real_data);
            av_freep(&is->rdft_data);
            is->rdft = NULL;
            is->rdft_bits = 0;
        }
        break;
    case AVMEDIA_TYPE_VIDEO:
        decoder_abort(&is->viddec, &is->pictq);
        decoder_destroy(&is->viddec);
        break;
    case AVMEDIA_TYPE_SUBTITLE:
        decoder_abort(&is->subdec, &is->subpq);
        decoder_destroy(&is->subdec);
        break;
    default:
        break;
    }

    ic->streams[stream_index]->discard = AVDISCARD_ALL;
    switch (codecpar->codec_type) {
    case AVMEDIA_TYPE_AUDIO:
        is->audio_st = NULL;
        is->audio_stream = -1;
        break;
    case AVMEDIA_TYPE_VIDEO:
        is->video_st = NULL;
        is->video_stream = -1;
        break;
    case AVMEDIA_TYPE_SUBTITLE:
        is->subtitle_st = NULL;
        is->subtitle_stream = -1;
        break;
    default:
        break;
    }
}

static void stream_close(VideoState *is)
{
    /* XXX: use a special url_shutdown call to abort parse cleanly */
    is->abort_request = 1;
    SDL_WaitThread(is->read_tid, NULL);

    /* close each stream */
    if (is->audio_stream >= 0)
        stream_component_close(is, is->audio_stream);
    if (is->video_stream >= 0)
        stream_component_close(is, is->video_stream);
    if (is->subtitle_stream >= 0)
        stream_component_close(is, is->subtitle_stream);

    avformat_close_input(&is->ic);

    packet_queue_destroy(&is->videoq);
    packet_queue_destroy(&is->audioq);
    packet_queue_destroy(&is->subtitleq);

    /* free all pictures */
    frame_queue_destroy(&is->pictq);
    frame_queue_destroy(&is->sampq);
    frame_queue_destroy(&is->subpq);
    SDL_DestroyCond(is->continue_read_thread);
    sws_freeContext(is->sub_convert_ctx);
    av_free(is->filename);
    if (is->vis_texture)
        SDL_DestroyTexture(is->vis_texture);
    if (is->vid_texture)
        SDL_DestroyTexture(is->vid_texture);
    if (is->sub_texture)
        SDL_DestroyTexture(is->sub_texture);
    av_free(is);
}

/* ---- settings file: ~/.config/ffplay-custom/settings.conf ---- */
#include <sys/stat.h>

static double  cfg_seek = 2.0;              /* seconds the Left/Right keys jump */
static int     cfg_vol_step = 2;            /* volume change per Up/Down press */
static int64_t cfg_hide_delay = 4000000;    /* microseconds until bars and cursor hide */
static int     cfg_fullscreen = 1;          /* 1 = open in the conventional full screen, 0 = in a normal window */
static int     cfg_crisp = 1;               /* v63: not used any more (text is drawn naturally); still read so an old settings file loads */
static int     cfg_tint = 50;               /* v46: how strong the smoked veil under the glass is, 0 to 100 (50 = as it was) */
static int     cfg_round = 100;             /* v46: how round the corners are, 0 to 100 (100 = as they were, 0 = square) */
static double  ui_round_k(void)
{
    return av_clipd(cfg_round, 0, 100) / 100.0;
}
static int     cfg_tv_size = 2;             /* v79: three sizes of the List view tiles: 2 = large (the smallest), 3 = larger, 4 = largest */
static int     cfg_tv_list = 0;             /* v74: the small tiles: 0 = Grid view (rows that scroll sideways), 1 = List view (scrolls up and down) */
static int     cfg_pk_grid = 0, cfg_pk_sort = 0, cfg_pk_desc = 0, cfg_pk_thumbs = 1;      /* picker view and order; all of them are saved between runs */
static int     cfg_picker = 1;              /* 1 = our own file picker, 0 = the system's dialog (zenity) (v44) */
static int     cfg_exact_seek = 1;          /* 1 = in a file with close key frames the Left/Right steps land exactly on their time (v41) */
#define UI_ACCENT_DEF 0xE8488C          /* v82: the accent a new settings file starts with (Hot Pink); a saved bar_color is kept */
static int     cfg_bar_r = 0xE8, cfg_bar_g = 0x48, cfg_bar_b = 0x8C;   /* the accent color (the bar_color line) */
/* v82: the other colours. -1 = follows the accent, otherwise 0xRRGGBB */
static int     cfg_seekc = -1;              /* the filled part of the seek bar */
static int     cfg_volc = -1;               /* the filled part of the volume bar */
static int     cfg_glassc = -1;             /* the tint under the glass of menus and panels (how strong it is: cfg_tint) */
/* v83: Glass or Solid, the colour picker, the page of the Preferences */
static int     cfg_solid = 0;               /* 0 = Glass (the blurred picture under a smoked veil), 1 = Solid (a plain fill, no blur) */
static int     ui_cp_target = 0;            /* the colour the picker edits: 0 accent, 1 seek bar, 2 volume bar, 3 glass */
static char    cfg_recent[128] = "";        /* the colours the picker was used with lately, as hex, newest first */
/* v84: the control bar is a list of elements (see ui_bar_parse), kept as text: prev,play,next,elapsed,seek,remaining,skip-10,... */
#define UI_BAR_DEF "prev,play,next,elapsed,seek,remaining,shuffle,repeat,mute,vol,volnum"
static char    cfg_bar_layout[256] = UI_BAR_DEF;
enum { SC_GENERAL, SC_APPEARANCE, SC_COLOURS, SC_BAR, SC_N };      /* the categories of the Preferences page */
static const char *const ui_cat_name[SC_N] = { "General", "Appearance", "Colours", "Control bar" };

/* v82: the red, green and blue of one of those colours (the accent if it has none of its own) */
static void ui_col_pick(int packed, int *r, int *g, int *b)
{
    if (packed < 0) {
        *r = cfg_bar_r;
        *g = cfg_bar_g;
        *b = cfg_bar_b;
    } else {
        *r = (packed >> 16) & 255;
        *g = (packed >> 8) & 255;
        *b = packed & 255;
    }
}
static int     cfg_remember_volume = 1;     /* 1 = remember the volume between runs */
static int     cfg_quit_when_done = 0;      /* 1 = quit when the queue ends */
static int     cfg_home = 0;                /* v90: 1 = a Home button at the left of the tab strip */
static int     cfg_tab_close_end = 0;       /* v90: Tab Options default for new tabs: close the tab when its queue ends */
static int     cfg_tabs = 1;                /* v87: 1 = the tab strip, 0 = the classic layout (one tab, no strip) */
static int     cfg_wheel = 2;               /* scroll action (wheel and two finger swipes): 0 = seek, 1 = volume, 2 = navigation */
static int     cfg_crossfade = 0;           /* seconds the end of one item and the start of the next overlap (0 to 10) */
static char    cfg_music_dir[400] = "";     /* v37: where the tiled view searches for music (empty = the system's Music folder) */
static char    cfg_video_dir[400] = "";     /* and for videos (empty = the system's Videos folder) */
#define cfg_keep_window 1               /* the window keeps the size you gave it from one item to the next (nothing is kept between runs) */
static int     ui_maxed = 0;                /* 1 = conventional full screen: the window fills the screen under the panel (maximized) */
static int     ui_start_max = 1;            /* 1 = the window opens as the conventional full screen (never as the borderless one) */
static int     ui_user_sized = 0;           /* 1 = the window was resized or tiled by the user: the next items keep its size */
static int ui_keep_w = 0, ui_keep_h = 0;    /* the size the user gave the window: the next items open at it (full screen never changes it) */
static int ui_prog_w = 0, ui_prog_h = 0;    /* the size we asked for ourselves: an event with this size is ours, not the user's */
static int64_t ui_fs_toggle_at = 0;         /* when the window last went into or out of full screen */
static volatile int64_t ui_seek_last = 0;   /* when a seek was last asked for: the sound is quiet around it */
static int ui_hov_x = -1, ui_hov_y = -1;    /* where the mouse is (for the previews on the tiles) */
static double ui_flow_hint = 0.0;           /* 0 to 1: the "Back to playing" hint */
static double ui_tile_lift[32];             /* 0 to 1: how far each tile has risen under the mouse (by queue number) */

/* v61: the strip scrolls like v59. v60: the Stripfilm view and its transitions (see ui_sf_draw). v57: the Stripfilm view and spring loaded scrolling. For a video, a two finger swipe up opens the Stripfilm view (the video plays
   on in a large tile, the queue is a strip of small tiles below it, the seek and volume bars sit between them). A swipe up once more,
   or a hard swipe from the start, opens the tiles of all. A swipe down goes back a step. Scrolling tiles squeeze together with the
   speed and slowly spring back. */
#define UI_SF_HARD 5.0                          /* a swipe up this long goes straight to the tiles of all (a normal one stops at the strip) */
#define UI_SF_SWIPE 1.5                         /* tiles of the strip for each notch of a sideways swipe */
static int ui_sf_lift_px = 0;                   /* v58: 1 = the Stripfilm view is up and the bars are drawn inside its large tile */
static SDL_Rect ui_sf_box;                      /* v58: the large tile of the Stripfilm view: the bars sit in its bottom */
static int ui_sf_tw = 100, ui_sf_th = 64;       /* v58: a tile of the strip (a tile that is dragged keeps this size) */
static int ui_sf_mode = 0;                      /* 1 = the Stripfilm layout (video items), 0 = the tiles of all */
static double ui_sf_p = 0.0;                    /* 0 to 1: how far the view has moved into the Stripfilm layout */
static double ui_sf_pos = 0.0, ui_sf_target = 0.0;      /* the strip: the queue number in the middle (the video that plays does not change) */
static double ui_sf_sel = 0.0, ui_sf_vel = 0.0;         /* v69: the highlight (it glides from tile to tile) and the speed of the strip (it picks up speed) */
static int64_t ui_sf_touch = 0;                 /* when the strip was last moved by hand */
/* v60: the Stripfilm view and its transitions. Two springs instead of one level that has to pass through the middle: how far the view
   is open (0 = the full video, 1 = open) and which layout the open view has (0 = the tiles of all, 1 = the Stripfilm layout). A
   video that opens straight into the tiles shrinks into its small tile, without a flash of the strip; a layout change is the
   large tile and the tiles of the strip gliding into the places of the small tiles (and back). */
static double ui_lv = 0.0, ui_lv_v = 0.0;       /* v60: how far the view is open, and its speed */
static double ui_lay = 0.0, ui_lay_v = 0.0;     /* v60: the layout (0 = the tiles of all, 1 = Stripfilm), and its speed */
static int64_t ui_lv_t = 0;                     /* when they were last moved */
static double ui_tile_p = 1.0;                  /* 0 to 1: how much of the tiles of all shows (over a video) */
static SDL_Rect ui_sf_bt;                       /* v60: where the large tile of the Stripfilm view rests */
static SDL_Rect ui_tv_slot_r[96];               /* v60: where the rows put the tiles of the queue (the strip glides into these) */
static int ui_tv_slot_i[96], ui_tv_slot_n = 0;
static int64_t ui_tv_slot_at = 0, ui_tv_play_at = 0;
static SDL_Rect ui_tv_play_rect;                /* where the small tile of the playing video was drawn last: the large tile moves into it */
static int ui_tv_play_w = 0, ui_tv_play_h = 0;  /* the window size that was for */
static int64_t ui_tile_born = 0, ui_tile_seen = 0;      /* when the queue view opened */
static int ui_tp_on = 0;                    /* 1 = a tile preview is waiting to start or is playing: keep drawing */
static int64_t ui_prog_until = 0;           /* until then a change of the window size is our own, not the user's */
static unsigned ui_stream_serial = 0;       /* counts the streams opened so far */
static void ui_key_save(FILE *f);
static void ui_key_load(void);
static char    cfg_font[512] = "";          /* font file, empty = the system font */

/* ---- v82: the settings table. One line for each setting: its name in the file, its type, the variable, the default,
   the range, how big the text is (for a text setting) and a note that is written above it in the file. Loading,
   saving and putting back the default all read this table, so a new setting is one new line here.
   A setting without a note is only read (an old setting that is not used any more). ---- */
enum { ST_INT, ST_BOOL, ST_SECS, ST_ACCENT, ST_RGB, ST_STR };

typedef struct {
    const char *key;        /* the name in settings.conf */
    int type;               /* ST_INT a number, ST_BOOL 0 or 1, ST_SECS seconds (kept in microseconds), ST_ACCENT the three cfg_bar
                               numbers, ST_RGB a color that may follow the accent, ST_STR text */
    void *ptr;              /* the variable (ST_ACCENT: not used) */
    int def, lo, hi;        /* the default and the range. ST_SECS: milliseconds. ST_ACCENT and ST_RGB: def is 0xRRGGBB, -1 = follows the accent */
    int size;               /* ST_STR: the size of the buffer */
    const char *note;       /* written above the setting in the file */
    const char *label;      /* v83: the name on the Preferences page (NULL = not on the page) */
    int cat;                /* v83: the category of the page it is on (SC_...) */
    int row;                /* v83: the row the page code draws it with (see ui_pref_name) */
} Setting;

static const Setting settings_table[] = {
    { "volume_step", ST_INT, &cfg_vol_step, 2, 1, 32, 0,
      "Volume change for each Up/Down press (the scale is 0 to 128)",
      "Volume step", SC_GENERAL, 0 },
    { "hide_seconds", ST_SECS, &cfg_hide_delay, 4000, 500, 3600000, 0,
      "Seconds without mouse movement before the bars and cursor hide",
      "Hide bars after", SC_GENERAL, 1 },
    { "fullscreen", ST_BOOL, &cfg_fullscreen, 1, 0, 1, 0,
      "1 = open in the conventional full screen (the window that fills the screen under the panel; a double tap goes to complete full screen), 0 = open in a normal window",
      "Start fullscreen", SC_GENERAL, 2 },
    { "exact_seek", ST_BOOL, &cfg_exact_seek, 1, 0, 1, 0,
      "1 = in a file with close key frames the Left/Right keys step 1 second and land exactly on their time, 0 = ffplay's own seek (to a key frame) always" },
    { "picker", ST_BOOL, &cfg_picker, 1, 0, 1, 0,
      "1 = Open File, Open Folder and Add to Queue use the player's own picker, 0 = the system's dialog (needs zenity)" },
    { "picker_grid", ST_BOOL, &cfg_pk_grid, 0, 0, 1, 0,
      "The file picker: 1 = grid view, 0 = list" },
    { "picker_sort", ST_INT, &cfg_pk_sort, 0, 0, 2, 0,
      "The file picker is sorted by 0 = name, 1 = modified, 2 = size" },
    { "picker_desc", ST_BOOL, &cfg_pk_desc, 0, 0, 1, 0,
      "The file picker: 1 = the other way round" },
    { "picker_thumbs", ST_BOOL, &cfg_pk_thumbs, 1, 0, 1, 0,
      "1 = the grid view shows pictures from the videos, the covers of songs and a picture from inside each folder, 0 = icons only (Ctrl+T in the picker)" },
    { "tiles_view", ST_BOOL, &cfg_tv_list, 0, 0, 1, 0,
      "The small tiles (tiled queue view): 0 = Grid view, 1 = List view (smaller tiles, scrolling up and down)" },
    { "tiles_size", ST_INT, &cfg_tv_size, 2, 2, 4, 0,
      "The size of the tiles in the List view: 2 = large, 3 = larger, 4 = largest" },
    { "crisp_text", ST_BOOL, &cfg_crisp, 1, 0, 1, 0, NULL },
    { "interface_style", ST_BOOL, &cfg_solid, 0, 0, 1, 0,
      "Menus and panels: 0 = Glass (the blurred picture under a smoked veil), 1 = Solid (a plain fill in the glass color, no blur)",
      "Interface style", SC_APPEARANCE, 11 },
    { "glass_tint", ST_INT, &cfg_tint, 50, 0, 100, 0,
      "How strong the smoked veil under the glass is (0 to 100)",
      "Glass tint", SC_APPEARANCE, 9 },
    { "roundness", ST_INT, &cfg_round, 100, 0, 100, 0,
      "How round the corners are (0 = square, 100 = as before)",
      "Roundness", SC_APPEARANCE, 10 },
    { "bar_color", ST_ACCENT, NULL, UI_ACCENT_DEF, 0, 0, 0,
      "The accent color (dots, glows and everything that has no color of its own): red green blue (0 to 255 each)",
      "Accent color", SC_COLOURS, 3 },
    { "seek_color", ST_RGB, &cfg_seekc, -1, 0, 0, 0,
      "Color of the filled part of the seek bar: red green blue (0 to 255 each), or follow = the accent color" },
    { "volume_color", ST_RGB, &cfg_volc, -1, 0, 0, 0,
      "Color of the filled part of the volume bar: red green blue (0 to 255 each), or follow = the accent color" },
    { "glass_color", ST_RGB, &cfg_glassc, -1, 0, 0, 0,
      "Color of the tint under the glass of menus and panels: red green blue (0 to 255 each), or follow = the accent color" },
    { "picker_target", ST_INT, &ui_cp_target, 0, 0, 3, 0,
      "The color the colour picker of Preferences edits: 0 = accent, 1 = seek bar, 2 = volume bar, 3 = glass tint",
      "Colour picker", SC_COLOURS, 12 },
    { "recent_colors", ST_STR, cfg_recent, 0, 0, 0, sizeof(cfg_recent),
      "Colors used in the colour picker lately (hex, newest first)" },
    { "bar_layout", ST_STR, cfg_bar_layout, 0, 0, 0, sizeof(cfg_bar_layout),
      "The control bar, left to right: prev, play, next, shuffle, repeat, elapsed, remaining, seek, skip-10 (any seconds, - or +), mute, vol, volnum. Empty = the default",
      "Control bar", SC_BAR, 13 },
    { "remember_volume", ST_BOOL, &cfg_remember_volume, 1, 0, 1, 0,
      "1 = remember the volume between runs, 0 = always start at full volume",
      "Remember volume", SC_GENERAL, 4 },
    { "quit_when_done", ST_BOOL, &cfg_quit_when_done, 0, 0, 1, 0,
      "1 = quit when the queue ends, 0 = show the idle screen",
      "Quit when the queue ends", SC_GENERAL, 5 },
    { "scroll_action", ST_INT, &cfg_wheel, 2, 0, 2, 0,
      "Scroll action (mouse wheel and two finger swipes up and down): 0 = seek by the seek step, 1 = volume, 2 = navigation (a swipe up opens the tiled view)",
      "Scroll action", SC_GENERAL, 6 },
    { "tabs", ST_BOOL, &cfg_tabs, 1, 0, 1, 0,
      "1 = browser-style tabs in the title bar, 0 = the classic layout (one tab, no strip). Preferences > Interface layout switches it",
      "Interface layout", SC_GENERAL, 14 },
    { "home_button", ST_BOOL, &cfg_home, 0, 0, 1, 0,
      "1 = a Home button at the left of the tab strip: it stops the tab that is shown and returns it to its idle screen (the queue is kept), 0 = no Home button",
      "Home button", SC_GENERAL, 15 },
    { "tab_close_at_end", ST_BOOL, &cfg_tab_close_end, 0, 0, 1, 0,
      "Tab Options: 1 = a tab closes when its queue ends (the last tab never closes, it goes to its idle screen), 0 = it goes to its idle screen. New tabs start with the value last set" },
    { "crossfade", ST_INT, &cfg_crossfade, 0, 0, 10, 0,
      "Seconds the end of one item and the start of the next overlap (0 = off, 10 at most)" },
    { "music_folder", ST_STR, cfg_music_dir, 0, 0, 0, sizeof(cfg_music_dir),
      "Folder the search of the tiled queue view looks in for music (empty = the system's Music folder)" },
    { "video_folder", ST_STR, cfg_video_dir, 0, 0, 0, sizeof(cfg_video_dir),
      "Folder the search of the tiled queue view looks in for videos (empty = the system's Videos folder)" },
    { "font", ST_STR, cfg_font, 0, 0, 0, sizeof(cfg_font),
      "Font file for the text (leave empty to use the system font)" }
};
#define SETTINGS_N ((int)FF_ARRAY_ELEMS(settings_table))

/* v83: the name a row has on the Preferences page (NULL = it is not on the page: Crossfade and Sleep timer live in the queue menu) */
static const char *ui_row_label(int row)
{
    int i;

    for (i = 0; i < SETTINGS_N; i++)
        if (settings_table[i].label && settings_table[i].row == row)
            return settings_table[i].label;
    return NULL;
}

/* The value of one setting, as it is written in the file */
static void setting_text(const Setting *s, char *out, size_t n)
{
    int v;

    switch (s->type) {
    case ST_SECS:
        snprintf(out, n, "%g", *(int64_t *)s->ptr / 1000000.0);
        break;
    case ST_ACCENT:
        snprintf(out, n, "%d %d %d", cfg_bar_r, cfg_bar_g, cfg_bar_b);
        break;
    case ST_RGB:
        v = *(int *)s->ptr;
        if (v < 0)
            snprintf(out, n, "follow");
        else
            snprintf(out, n, "%d %d %d", (v >> 16) & 255, (v >> 8) & 255, v & 255);
        break;
    case ST_STR:
        snprintf(out, n, "%s", (char *)s->ptr);
        break;
    default:
        snprintf(out, n, "%d", *(int *)s->ptr);
        break;
    }
}

/* Set one setting from the text after the = (a value that makes no sense leaves the setting as it was) */
static void setting_parse(const Setting *s, const char *val)
{
    char tmp[512], *p;
    double d;
    int n, r, g, b;

    snprintf(tmp, sizeof(tmp), "%s", val);
    for (p = tmp; *p; p++)                      /* colors may be written with commas too */
        if (*p == ',' && (s->type == ST_ACCENT || s->type == ST_RGB))
            *p = ' ';
    n = (int)strlen(tmp);
    while (n > 0 && (tmp[n - 1] == ' ' || tmp[n - 1] == '\n' || tmp[n - 1] == '\r' || tmp[n - 1] == '\t'))
        tmp[--n] = 0;                           /* no spaces or line end at the end */

    switch (s->type) {
    case ST_SECS:
        if (sscanf(tmp, "%lf", &d) == 1)
            *(int64_t *)s->ptr = (int64_t)(av_clipd(d * 1000.0, s->lo, s->hi) * 1000.0);
        break;
    case ST_BOOL:
        if (sscanf(tmp, "%d", &n) == 1)
            *(int *)s->ptr = (n != 0);
        break;
    case ST_ACCENT:
        if (sscanf(tmp, "%d %d %d", &r, &g, &b) == 3) {
            cfg_bar_r = av_clip(r, 0, 255);
            cfg_bar_g = av_clip(g, 0, 255);
            cfg_bar_b = av_clip(b, 0, 255);
        }
        break;
    case ST_RGB:
        if (strstr(tmp, "follow"))
            *(int *)s->ptr = -1;
        else if (sscanf(tmp, "%d %d %d", &r, &g, &b) == 3)
            *(int *)s->ptr = (av_clip(r, 0, 255) << 16) | (av_clip(g, 0, 255) << 8) | av_clip(b, 0, 255);
        break;
    case ST_STR:
        snprintf((char *)s->ptr, s->size, "%s", tmp);
        break;
    default:
        if (sscanf(tmp, "%d", &n) == 1)
            *(int *)s->ptr = av_clip(n, s->lo, s->hi);
        break;
    }
}

/* Put one setting back to its default (the Preferences page will use this for its reset buttons) */
static av_unused void setting_reset(const Setting *s)
{
    switch (s->type) {
    case ST_SECS:
        *(int64_t *)s->ptr = (int64_t)s->def * 1000;
        break;
    case ST_ACCENT:
        ui_col_pick(s->def, &cfg_bar_r, &cfg_bar_g, &cfg_bar_b);
        break;
    case ST_STR:
        ((char *)s->ptr)[0] = 0;
        break;
    default:
        *(int *)s->ptr = s->def;
        break;
    }
}

static void settings_save(void);

/* Read the settings file. If there is none yet, write one with the defaults. */
static void settings_load(void)
{
    char path[1024], line[1024];
    const char *home = getenv("HOME");
    char *key, *val, *eq, *end;
    FILE *f;
    int i;

    if (!home)
        return;
    /* Make sure the folders exist (does nothing if they already do) */
    snprintf(path, sizeof(path), "%s/.config", home);
    mkdir(path, 0755);
    snprintf(path, sizeof(path), "%s/.config/ffplay-custom", home);
    mkdir(path, 0755);
    snprintf(path, sizeof(path), "%s/.config/ffplay-custom/settings.conf", home);

    f = fopen(path, "r");
    if (!f) {
        settings_save();                        /* No file yet: write the defaults */
        return;
    }

    while (fgets(line, sizeof(line), f)) {
        key = line;
        while (*key == ' ' || *key == '\t')
            key++;
        eq = strchr(key, '=');
        if (*key == '#' || !eq)
            continue;                           /* a note, or not a setting */
        val = eq + 1;
        while (*val == ' ' || *val == '\t')
            val++;
        for (end = eq; end > key && (end[-1] == ' ' || end[-1] == '\t'); end--)
            ;
        *end = 0;                               /* the name ends here */
        for (i = 0; i < SETTINGS_N; i++)
            if (!strcmp(key, settings_table[i].key)) {
                setting_parse(&settings_table[i], val);
                break;
            }                                   /* (a name that is not in the table, such as an old seek_seconds, is ignored) */
    }
    fclose(f);

    is_full_screen = 0;                         /* v40: never the borderless full screen at the start: it is one double tap away */
    ui_start_max = cfg_fullscreen;              /* On = the conventional full screen, Off = a normal window */
}

/* Write all the settings back to the file (the Preferences panel uses this) */
static void settings_save(void)
{
    char path[1024], val[512];
    const char *home = getenv("HOME");
    FILE *f;
    int i;

    if (!home)
        return;
    snprintf(path, sizeof(path), "%s/.config/ffplay-custom/settings.conf", home);
    f = fopen(path, "w");
    if (!f)
        return;
    fprintf(f, "# ffplay-custom settings. Lines starting with # are ignored.\n");
    fprintf(f, "# Change a value, save the file, and start ffplay-custom again.\n\n");
    for (i = 0; i < SETTINGS_N; i++) {
        const Setting *s = &settings_table[i];

        if (!s->note)
            continue;                           /* an old setting: read, not written */
        setting_text(s, val, sizeof(val));
        fprintf(f, "# %s\n%s = %s\n\n", s->note, s->key, val);
    }
    ui_key_save(f);
    fclose(f);
}

/* ---- remember the last volume between runs ---- */
#include <sys/stat.h>

/* Builds ~/.config/ffplay-custom/volume. Returns 0 if HOME is not set. */
static int volume_path(char *path, size_t size, int make_dir)
{
    const char *home = getenv("HOME");

    if (!home)
        return 0;
    if (make_dir) {
        snprintf(path, size, "%s/.config/ffplay-custom", home);
        mkdir(path, 0755);
    }
    snprintf(path, size, "%s/.config/ffplay-custom/volume", home);
    return 1;
}

/* Returns the saved volume (0-128), or fallback if there is none */
static int volume_load(int fallback)
{
    char path[1024];
    int v = 0;
    FILE *f;

    if (!cfg_remember_volume || !volume_path(path, sizeof(path), 0))
        return fallback;
    f = fopen(path, "r");
    if (!f)
        return fallback;
    if (fscanf(f, "%d", &v) != 1)
        v = fallback;
    fclose(f);
    return av_clip(v, 0, SDL_MIX_MAXVOLUME);
}

static void volume_save(int volume)
{
    char path[1024];
    FILE *f;

    if (!cfg_remember_volume || !volume_path(path, sizeof(path), 1))
        return;
    f = fopen(path, "w");
    if (!f)
        return;
    fprintf(f, "%d\n", volume);
    fclose(f);
}

static int exit_status = 0;  /* 0 = quit, 10 = next, 11 = previous */

/* ---- the previews on the seek bar ---- */
#define UI_THUMBS 1                     /* 0 = no previews */
#define UI_TH_MAX 240

typedef struct {
    uint8_t *rgba;                      /* the picture, made by the reader */
    int ready;                          /* 1 = rgba is complete */
    SDL_Texture *tex;                   /* made on first use, by the main thread */
} UiThumb;

static struct {
    SDL_Thread *thread;
    volatile int abort;
    int id, n, w, h;                    /* the stream they belong to, how many, the size of each */
    double dur;                         /* seconds */
    int64_t start;                      /* the file's start time, in AV_TIME_BASE units */
    char *file;
    UiThumb t[UI_TH_MAX];
} ui_th;

static int ui_th_intr(void *p)
{
    return *(volatile int *)p;
}

/* The reader: its own copy of the file and a decoder that only decodes key frames */
static int ui_th_run(void *arg)
{
    AVFormatContext *ic = NULL;
    AVCodecContext *cc = NULL;
    const AVCodec *dec = NULL;
    AVPacket *pk = av_packet_alloc();
    AVFrame *fr = av_frame_alloc();
    struct SwsContext *sws = NULL;
    int vs, n = ui_th.n, i, m = 0, stride, order[UI_TH_MAX], tw = ui_th.w, th = ui_th.h, made = 0;
    int64_t t0 = av_gettime_relative();

    SDL_SetThreadPriority(SDL_THREAD_PRIORITY_LOW);      /* in the background: the playing comes first */
    if (!pk || !fr)
        goto end;
    ic = avformat_alloc_context();
    if (!ic)
        goto end;
    ic->interrupt_callback.callback = ui_th_intr;
    ic->interrupt_callback.opaque = (void *)&ui_th.abort;
    if (avformat_open_input(&ic, ui_th.file, NULL, NULL) < 0) {
        ic = NULL;
        goto end;
    }
    if (avformat_find_stream_info(ic, NULL) < 0)
        goto end;
    vs = av_find_best_stream(ic, AVMEDIA_TYPE_VIDEO, -1, -1, &dec, 0);
    if (vs < 0 || !dec || (ic->streams[vs]->disposition & AV_DISPOSITION_ATTACHED_PIC))
        goto end;
    cc = avcodec_alloc_context3(dec);
    if (!cc || avcodec_parameters_to_context(cc, ic->streams[vs]->codecpar) < 0)
        goto end;
    cc->skip_frame = AVDISCARD_NONKEY;
    cc->thread_count = 1;
    if (avcodec_open2(cc, dec, NULL) < 0)
        goto end;

    for (stride = 32; stride >= 1; stride >>= 1)        /* coarse first, then finer: every time some are ready everywhere */
        for (i = 0; i < n; i += stride)
            if (stride == 32 || (i % (stride << 1)))
                order[m++] = i;

    for (i = 0; i < m && !ui_th.abort; i++) {
        int idx = order[i], got = 0, tries;
        int64_t ts = ui_th.start + (int64_t)((idx + 0.5) * ui_th.dur / n * AV_TIME_BASE);
        uint8_t *dst, *dp[4] = { NULL };
        int dl[4] = { 0 };

        if (av_seek_frame(ic, -1, ts, AVSEEK_FLAG_BACKWARD) < 0)
            continue;
        avcodec_flush_buffers(cc);
        for (tries = 0; tries < 400 && !got && !ui_th.abort; tries++) {
            if (av_read_frame(ic, pk) < 0)
                break;
            if (pk->stream_index == vs && avcodec_send_packet(cc, pk) == 0) {
                if (avcodec_receive_frame(cc, fr) == 0) {
                    got = 1;
                } else {                        /* the decoder keeps the picture back: ask for it */
                    avcodec_send_packet(cc, NULL);
                    if (avcodec_receive_frame(cc, fr) == 0)
                        got = 1;
                    else
                        avcodec_flush_buffers(cc);
                }
            }
            av_packet_unref(pk);
        }
        if (!got)
            continue;
        sws = sws_getCachedContext(sws, fr->width, fr->height, fr->format, tw, th, AV_PIX_FMT_RGBA, SWS_BILINEAR, NULL, NULL, NULL);
        dst = av_malloc((size_t)tw * th * 4);
        if (sws && dst) {
            dp[0] = dst;
            dl[0] = tw * 4;
            sws_scale(sws, (const uint8_t * const *)fr->data, fr->linesize, 0, fr->height, dp, dl);
            ui_th.t[idx].rgba = dst;
            __atomic_store_n(&ui_th.t[idx].ready, 1, __ATOMIC_RELEASE);
            made++;
        } else {
            av_free(dst);
        }
        av_frame_unref(fr);
        av_usleep(2000);                        /* a breath between pictures: never a whole core */
    }
end:
    av_log(NULL, AV_LOG_VERBOSE, "ffplay-custom: seek previews: %d of %d made in %d ms\n", made, n, (int)((av_gettime_relative() - t0) / 1000));
    sws_freeContext(sws);
    avcodec_free_context(&cc);
    avformat_close_input(&ic);
    av_packet_free(&pk);
    av_frame_free(&fr);
    return 0;
}

static void ui_th_stop(void)
{
    int i;

    if (ui_th.thread) {
        ui_th.abort = 1;
        SDL_WaitThread(ui_th.thread, NULL);
        ui_th.thread = NULL;
    }
    for (i = 0; i < UI_TH_MAX; i++) {
        if (ui_th.t[i].tex)
            SDL_DestroyTexture(ui_th.t[i].tex);
        ui_th.t[i].tex = NULL;
        av_freep(&ui_th.t[i].rgba);
        ui_th.t[i].ready = 0;
    }
    av_freep(&ui_th.file);
    ui_th.n = 0;
    ui_th.id = 0;
    ui_th.abort = 0;
}

/* A change of the window size has arrived. If it is the user's (not ours, and not full screen going in or out), the next
   items open at this size. Full screen never changes it, so a video can not come back at the size of the whole screen. */
static void ui_note_size(int w, int h)
{
    int64_t now = av_gettime_relative();

    if (ui_grow_on)
        return;                                 /* the steps of the miniplayer growing are ours */
    if (cur_tab->window && !is_full_screen && now - ui_fs_toggle_at > 1500000)
        ui_maxed = (SDL_GetWindowFlags(cur_tab->window) & SDL_WINDOW_MAXIMIZED) != 0;      /* the window manager may have maximized or restored it */
    if (!cfg_keep_window || !cur_tab->window || is_full_screen || w < 260 || h < 160)
        return;
    if (SDL_GetWindowFlags(cur_tab->window) & (SDL_WINDOW_FULLSCREEN | SDL_WINDOW_FULLSCREEN_DESKTOP))
        return;
    if (ui_maxed)
        return;                                 /* a window that fills the screen is not a size the user chose */
    if (now - ui_fs_toggle_at < 1500000)        /* the sizes that go with full screen are the screen's, or the window coming back */
        return;
    if (now < ui_prog_until && FFABS(w - ui_prog_w) <= 2 && FFABS(h - ui_prog_h) <= 2)
        return;                                 /* our own change */
    ui_user_sized = 1;
    ui_keep_w = w;
    ui_keep_h = h;
}

static void do_exit(VideoState *is)
{
    ui_th_stop();
    ui_pip_save();                              /* a miniplayer that is still open is remembered where it is */
    if (is)
        volume_save(is->audio_volume);
    if (is) {
        stream_close(is);
    }
#if SDL_VERSION_ATLEAST(2, 0, 5)
    if (cur_tab->window && (SDL_GetWindowFlags(cur_tab->window) & SDL_WINDOW_SHOWN)) {
        SDL_SetWindowOpacity(cur_tab->window, 0.0f);     /* the window manager's closing effect then has nothing to show */
        SDL_PumpEvents();
        SDL_Delay(70);
        SDL_HideWindow(cur_tab->window);
    }
#endif
    if (renderer)
        SDL_DestroyRenderer(renderer);
    if (cur_tab->window)
        SDL_DestroyWindow(cur_tab->window);
    uninit_opts();
    av_freep(&vfilters_list);
    avformat_network_deinit();
    if (show_status)
        printf("\n");
    SDL_Quit();
    av_log(NULL, AV_LOG_QUIET, "%s", "");
    exit(exit_status);
}

static void sigterm_handler(int sig)
{
    exit(123);
}

static void set_default_window_size(int width, int height, AVRational sar)
{
    SDL_Rect rect;
    int max_width  = screen_width  ? screen_width  : INT_MAX;
    int max_height = screen_height ? screen_height : INT_MAX;
    if (max_width == INT_MAX && max_height == INT_MAX)
        max_height = height;
    calculate_display_rect(&rect, 0, 0, max_width, max_height, width, height, sar);
    default_width  = rect.w;
    default_height = rect.h;
}

#define UI_BAR_GLASS 30                 /* the flat bar of glass along the bottom edge */
#define UI_BAR_H 32                     /* the strip the mouse reacts to: the bar and a little room above it */
#define UI_MIN_H 84                     /* below this height there are no bars */
#define UI_ON(is) ((is)->width >= 260 && (is)->height >= UI_MIN_H)

/* v57: is y on the strip the mouse reacts to? In the Stripfilm view the bars are lifted and the strip of tiles is below them. */
static int ui_bar_y(VideoState *is, int y)
{
    int mx = 0, bottom = is->height;

    if (ui_sf_lift_px) {                        /* v58: in the Stripfilm view the bars are in the bottom of the large tile */
        SDL_GetMouseState(&mx, NULL);
        if (mx < ui_sf_box.x || mx >= ui_sf_box.x + ui_sf_box.w)
            return 0;
        bottom = ui_sf_box.y + ui_sf_box.h;
    }
    return y >= bottom - UI_BAR_H && (!ui_sf_lift_px || y < bottom);
}

static int ui_shown_once = 0;   /* the window is shown once; later items leave its place and workspace alone */
static void ui_max_set(int on);

/* v41: the menus, the queue, the preferences, Media Info and the tiled view are made for a window of a usable size. The miniplayer
   (small, but it can be dragged larger) opens none of them while it is smaller than this. */
#define UI_FIT_W 700
#define UI_FIT_H 420
static int ui_pip;                              /* 1 = the miniplayer (set below) */
static int ui_too_small(void)
{
    int w, h;

    if (!ui_pip || !cur_tab->window)
        return 0;
    SDL_GetWindowSize(cur_tab->window, &w, &h);
    return w < UI_FIT_W || h < UI_FIT_H;
}

static int ui_room_cramped(void);               /* v81: room on demand (below, before the idle screen) */

/* The step of the Left and Right keys for a file (v40). ffplay seeks to key frames, so a step that is shorter than the gap between
   two key frames can leave the picture where it was: going back, it finds the same key frame again. The smallest step that always
   moves is about one gap: the typical distance between key frames, and at least half of the longest one. It is kept between 2 and
   10 seconds. Sound only: 2 seconds. A file whose key frames are not known (no index): ffplay's 10 seconds.
   Called once, from the thread that opens the file, before it starts to read (the index does not change under it). */
static int ui_step_cmp(const void *a, const void *b)
{
    double x = *(const double *)a, y = *(const double *)b;

    return x < y ? -1 : x > y ? 1 : 0;
}

#define UI_EXACT_GAP  3.0               /* exact landing only when 9 key frame gaps in 10 are this short (seconds) ...  */
#define UI_EXACT_COST 150.0             /* ... and the longest gap, in 1080p frames to decode, is at most this much work */
#define UI_EXACT_STEP 1.0               /* the step of a file that lands exactly (seconds) */

static double ui_seek_step_for(AVFormatContext *ic, int *exact)
{
    AVStream *st;
    int vi = av_find_best_stream(ic, AVMEDIA_TYPE_VIDEO, -1, -1, NULL, 0), i, n, ng = 0;
    double *gap, last = NAN, tb, step = 10.0, med, longest = 0.0;

    *exact = 0;
    if (vi < 0 || (ic->streams[vi]->disposition & AV_DISPOSITION_ATTACHED_PIC))
        return 1.0;                             /* sound only: every frame is a place to land */
    st = ic->streams[vi];
    n = avformat_index_get_entries_count(st);
    if (n < 4)
        return 10.0;                            /* no index: the key frames are not known */
    gap = av_malloc_array(FFMIN(n, 20000), sizeof(*gap));
    if (!gap)
        return 10.0;
    tb = av_q2d(st->time_base);
    for (i = 0; i < n && ng < 20000; i++) {
        const AVIndexEntry *e = avformat_index_get_entry(st, i);
        double t;

        if (!e || !(e->flags & AVINDEX_KEYFRAME))
            continue;
        t = e->timestamp * tb;
        if (!isnan(last) && t > last + 0.05) {
            gap[ng++] = t - last;
            longest = FFMAX(longest, t - last);
        }
        last = t;
    }
    if (ng >= 3) {
        qsort(gap, ng, sizeof(*gap), ui_step_cmp);
        med = gap[(ng * 9) / 10];               /* the 9th tenth, not the middle: in a file with some long gaps the middle step would leave the picture in place there */
        step = ceil(FFMAX(med, 0.55 * longest));
        if (cfg_exact_seek && med <= UI_EXACT_GAP) {
            double fps = av_q2d(st->avg_frame_rate), px = (double)st->codecpar->width * st->codecpar->height;

            if (!(fps > 1.0 && fps < 240.0))
                fps = 30.0;
            if (px < 1.0)
                px = 1920.0 * 1080.0;
            if (longest * fps * px / (1920.0 * 1080.0) <= UI_EXACT_COST) {
                *exact = 1;                     /* close key frames: the step can be small, and it lands where it says */
                av_free(gap);
                return UI_EXACT_STEP;
            }
        }
    }
    av_free(gap);
    return av_clipd(step, 2.0, 10.0);
}

/* How far the Left and Right keys (and the wheel on the seek bar) jump: the step of this file, or -seek_interval if it was given */
static double ui_seek_len(VideoState *is)
{
    if (seek_interval != 10.0f)
        return seek_interval > 0.0f ? seek_interval : 10.0;
    return is && is->ui_seek_step > 0.0 ? is->ui_seek_step : 10.0;
}

static int video_open(VideoState *is)
{
    int w,h;

    w = screen_width ? screen_width : default_width;
    h = screen_height ? screen_height : default_height;

    if (!window_title)
        window_title = input_filename;
    SDL_SetWindowTitle(cur_tab->window, window_title);

    {
        int tiled = 0, cw = 0, ch = 0;
        SDL_Rect ub;

        if (ui_shown_once && !is_full_screen && SDL_GetDisplayUsableBounds(SDL_GetWindowDisplayIndex(cur_tab->window), &ub) == 0) {
            SDL_GetWindowSize(cur_tab->window, &cw, &ch);
            tiled = ch >= ub.h - 8 || cw >= ub.w - 8;       /* maximized or tiled by the window manager: its size stays */
        }
        if (!ui_shown_once && !screen_width && SDL_GetDisplayUsableBounds(0, &ub) == 0) {
            double k = FFMIN((ub.w * 0.7) / FFMAX(w, 1), (ub.h * 0.7) / FFMAX(h, 1));      /* v40: not almost the whole screen */

            if (k < 1.0) {
                w = (int)(w * k) & ~1;
                h = (int)(h * k) & ~1;
            }
        }
        if (tiled) {
            w = cw;
            h = ch;
        } else {
            ui_prog_until = av_gettime_relative() + 1500000;     /* the size change that follows is ours */
            ui_prog_w = w;
            ui_prog_h = h;
            SDL_SetWindowSize(cur_tab->window, w, h);
        }
        if (!ui_shown_once)
            SDL_SetWindowPosition(cur_tab->window, screen_left, screen_top);
        if (!ui_shown_once && ui_start_max)
            ui_max_set(1);                      /* v40: it opens as the window that fills the screen */
        if (is_full_screen)
            SDL_SetWindowFullscreen(cur_tab->window, SDL_WINDOW_FULLSCREEN_DESKTOP);
        if (!ui_shown_once) {
            SDL_ShowWindow(cur_tab->window);         /* only the first time: showing it again would raise it, even from another workspace */
            ui_shown_once = 1;
        }
    }

    is->width  = w;
    is->height = h;

    return 0;
}

/* ---- minimal bottom UI: seek bar + volume bar ---- */
#include "libavutil/xga_font_data.h"

static double get_master_clock(VideoState *is);
static void stream_seek(VideoState *is, int64_t pos, int64_t rel, int by_bytes);
#define UI_PRECISE_SEEK 1                /* the seeks that ask for it (a file with close key frames, v41) land exactly; the others go to the nearest key frame, as ffplay does */
static int ui_precise_next = 0;         /* 1 = the next seek must land exactly on its time */

static int ui_hover = 0;   /* 1 = mouse is over the bar strip */
static int ui_drag = 0;               /* 0 = none, 1 = seek bar, 2 = volume bar */
static double ui_seek_frac = 0.0;
static int64_t ui_hold_until = 0;

/* ----- light glass: on the frosted glass, text and lines that were light are drawn dark instead -----
   ui_ink_dark is 1 while a panel on glass is drawn. Light grays and white then turn dark (the lighter they were, the
   darker they become); colors, such as your bar color, stay as they are. */
static int ui_ink_dark = 0;

static void ui_ink(int *r, int *g, int *b)
{
    if (ui_ink_dark && FFMIN3(*r, *g, *b) >= 100 && FFMAX3(*r, *g, *b) - FFMIN3(*r, *g, *b) <= 40) {
        *r = (255 - *r) * 8 / 10;
        *g = (255 - *g) * 8 / 10;
        *b = (255 - *b) * 8 / 10;
    }
}

static int ui_set_color(SDL_Renderer *rd, int r, int g, int b, int a)
{
    ui_ink(&r, &g, &b);
    return (SDL_SetRenderDrawColor)(rd, r, g, b, a);
}
#define SDL_SetRenderDrawColor(rd, r, g, b, a) ui_set_color(rd, r, g, b, a)

/* ---- showing the picture without waiting for the window manager ----
   A window that is not on screen (another workspace, the Multitasking view) can have its frames held back for a long
   time. Waiting for them stops the main loop, so pictures pile up, the reader stops reading sound too, and playback
   stutters until the window is seen again. So a present that takes long switches vsync off; it comes back as soon as
   the window is seen again. */
static int ui_vsync_on = 0;                 /* the player never waits for the screen (see ui_vsync_set) */
static int ui_present_slow = 0;

static void ui_vsync_set(int on)
{
    /* With vsync on, a window the window manager does not show (another workspace, the Multitasking view) is not drawn to:
       the present then waits, and the whole player waits with it, the pictures pile up and are then skipped (the "fast
       forward"). The test picture of background mode did exactly that every 8 s on purpose. The compositor of this desktop
       shows no tearing, so the player simply never waits for the screen. */
    on = 0;
#if SDL_VERSION_ATLEAST(2, 0, 18)
    if (renderer && on != ui_vsync_on) {
        SDL_RenderSetVSync(renderer, on);
        ui_vsync_on = on;
    }
#endif
    ui_present_slow = 0;
}

/* Background mode: the window is out of sight (a frame was held for long). Nothing is drawn, except one picture in
   a while to find out whether the window is back. */
static int ui_bg = 0;
static int64_t ui_bg_probe = 0;         /* when a picture was last drawn, or the mode last changed */
static double ui_wblur = 0.0;           /* 0 to 1: how much of the blurred picture is mixed in */
static double ui_wblur_t = 0.0;         /* where it is going */
static int64_t ui_wblur_last = 0;
#define UI_WBLUR_RETURN 0.85            /* how soft the picture is when the window comes back from out of sight, melting away (0 = no blur at all) */
#define UI_WBLUR_AWAY 0.0               /* how soft the picture is while another window has the focus (0 = never, 1 = fully) */

static void ui_bg_set(int on)
{
    if (on != ui_bg)
        av_log(NULL, AV_LOG_WARNING, on ? "ffplay-custom: window out of sight: not drawing, the pictures and sound go on\n"
                                        : "ffplay-custom: window in sight again\n");
    if (!on && ui_bg)
        ui_wblur = FFMAX(ui_wblur, UI_WBLUR_RETURN);    /* the picture comes back soft and sharpens, it does not jump */
    ui_bg = on;
    ui_bg_probe = av_gettime_relative();
}

/* Window blur: while the window has neither the focus nor the mouse, the picture is a little soft. When the mouse comes
   in or the focus is back, the blur melts away over about half a second, so the moment the drawing starts again is not
   seen. */
static void ui_wblur_tick(VideoState *is)
{
    int64_t now = av_gettime_relative();
    double dt = (ui_wblur_last && now - ui_wblur_last < 200000) ? (now - ui_wblur_last) / 1000000.0 : 0.016;
    Uint32 fl = cur_tab->window ? SDL_GetWindowFlags(cur_tab->window) : 0;

    ui_wblur_last = now;
    ui_wblur_t = (ui_shown_once && !(fl & (SDL_WINDOW_INPUT_FOCUS | SDL_WINDOW_MOUSE_FOCUS))) ? UI_WBLUR_AWAY : 0.0;
    if (ui_wblur != ui_wblur_t) {
        double tau = ui_wblur_t > ui_wblur ? 0.15 : 0.28;

        ui_wblur += (ui_wblur_t - ui_wblur) * (1.0 - exp(-dt / tau));
        if (fabs(ui_wblur_t - ui_wblur) < 0.01)
            ui_wblur = ui_wblur_t;
        if (is)
            is->force_refresh = 1;
    }
}

/* A log file for the lines that start with "ffplay-custom:" (held frames, background mode, slow steps), with the time,
   so they can be read without a terminal: ~/.cache/ffplay-custom/log.txt */
static FILE *ui_logf = NULL;

static void ui_log_cb(void *avcl, int level, const char *fmt, va_list vl)
{
    va_list vl2;
    char line[400];

    va_copy(vl2, vl);
    av_log_default_callback(avcl, level, fmt, vl);      /* the terminal gets it as before */
    if (ui_logf && level <= AV_LOG_WARNING) {
        vsnprintf(line, sizeof(line), fmt, vl2);
        if (!strncmp(line, "ffplay-custom:", 14)) {
            time_t tt = time(NULL);
            struct tm *tmv = localtime(&tt);
            char ts[16] = "";

            if (tmv)
                strftime(ts, sizeof(ts), "%H:%M:%S", tmv);
            fprintf(ui_logf, "%s %s", ts, line);
            fflush(ui_logf);
        }
    }
    va_end(vl2);
}

static void ui_log_open(void)
{
    const char *home = getenv("HOME"), *drv = SDL_GetCurrentVideoDriver();
    char dir[512], file[560];
    long size = 0;
    FILE *f;

    if (!home)
        return;
    snprintf(dir, sizeof(dir), "%s/.cache/ffplay-custom", home);
    mkdir(dir, 0755);
    snprintf(file, sizeof(file), "%s/log.txt", dir);
    f = fopen(file, "r");
    if (f) {
        fseek(f, 0, SEEK_END);
        size = ftell(f);
        fclose(f);
    }
    ui_logf = fopen(file, size > 200000 ? "w" : "a");       /* it never grows past a few hundred KB */
    if (!ui_logf)
        return;
    {
        SDL_RendererInfo ri;
        SDL_version sv;
        const char *st = getenv("XDG_SESSION_TYPE");

        SDL_GetVersion(&sv);
        if (!renderer || SDL_GetRendererInfo(renderer, &ri) != 0)
            ri.name = "?";
        fprintf(ui_logf, "---- started: session %s, video driver %s, renderer %s, SDL %d.%d.%d\n", st ? st : "?",
                drv ? drv : "?", ri.name, sv.major, sv.minor, sv.patch);
    }
    fflush(ui_logf);
    av_log_set_callback(ui_log_cb);
}

static void ui_log_once(void)
{
    static int logged = 0;

    if (!logged) {
        logged = 1;
        ui_log_open();
    }
}

/* v90b: the text boxes of the last picture: over one the mouse cursor is an I-beam. They register while they are drawn; the
   list of the picture that goes to the screen is the one that counts. */
#define UI_IB_MAX 24
static SDL_Rect ui_ib_new[UI_IB_MAX], ui_ib_live[UI_IB_MAX];
static int ui_ib_nn = 0, ui_ib_nl = 0;

static void ui_ib_add(const SDL_Rect *r)
{
    if (r && r->w > 0 && r->h > 0 && ui_ib_nn < UI_IB_MAX)
        ui_ib_new[ui_ib_nn++] = *r;
}

static int ui_ib_over(void)
{
    int mx = 0, my = 0, i;

    SDL_GetMouseState(&mx, &my);
    for (i = 0; i < ui_ib_nl; i++)
        if (mx >= ui_ib_live[i].x && mx < ui_ib_live[i].x + ui_ib_live[i].w && my >= ui_ib_live[i].y && my < ui_ib_live[i].y + ui_ib_live[i].h)
            return 1;
    return 0;
}

static void ui_ib_apply(void);

static void ui_present(void)
{
    static int64_t last_present = 0;
    int64_t t0 = av_gettime_relative(), dt;

    ui_log_once();
    if (last_present && t0 - last_present < 15000) {    /* not more than about 60 pictures a second, whatever draws */
        av_usleep((unsigned)(15000 - (t0 - last_present)));
        t0 = av_gettime_relative();
    }
    memcpy(ui_ib_live, ui_ib_new, sizeof(ui_ib_new));       /* v90b */
    ui_ib_nl = ui_ib_nn;
    ui_ib_nn = 0;
    ui_ib_apply();
    SDL_RenderPresent(renderer);
    ui_ink_dark = 0;                    /* v83: a light Solid panel leaves the ink dark until here */
    dt = av_gettime_relative() - t0;
    last_present = av_gettime_relative();
    if (dt > 100000) {
        if (ui_vsync_on)
            av_log(NULL, AV_LOG_WARNING, "ffplay-custom: the window manager held a frame for %d ms (window in the background?): not waiting for the screen until the window is seen again\n", (int)(dt / 1000));
        ui_vsync_set(0);
        ui_bg_set(1);                   /* out of sight: video_display draws only once in a while */
    } else if (ui_bg && dt < 40000) {
        ui_bg_set(0);                   /* a present with vsync on came back in time: the window is seen again */
    }
}

/* Is the window out of sight for sure (minimized or hidden)? Then nothing is drawn. */
static int ui_win_unseen(void)
{
    static int was = 0;
    int now = cur_tab->window && (SDL_GetWindowFlags(cur_tab->window) & (SDL_WINDOW_MINIMIZED | SDL_WINDOW_HIDDEN));

    if (now != was) {
        was = now;
        av_log(NULL, AV_LOG_WARNING, "ffplay-custom: window %s\n", now ? "hidden or minimized: not drawing, the pictures still go by" : "on screen again");
    }
    return now;
}

/* Show the cursor and bar again and restart the hide timer */
static void ui_wake(void)
{
    if (!ui_vsync_on)
        ui_vsync_set(1);                /* the mouse moved: the window is in sight again */
    if (ui_bg)
        ui_bg_set(0);
    if (cursor_hidden) {
        SDL_ShowCursor(1);
        cursor_hidden = 0;
    }
    cursor_last_shown = av_gettime_relative();
}

/* v84: the control bar is a row of elements ----------------------------------------------------------------------------------
   An element has a type (and, for a skip button, the seconds: negative = back). The bar is the list of them in the order of
   cfg_bar_layout. The seek bar is always in it; what is before it is the left side, what is after it the right side. */
enum { UB_PREV, UB_PLAY, UB_NEXT, UB_SHUFFLE, UB_REPEAT, UB_ELAPSED, UB_REMAIN, UB_SEEK, UB_SKIP, UB_MUTE, UB_VOL, UB_VOLNUM, UB_N };
#define UI_BAR_MAXEL 24
typedef struct { int type, arg; } UiBarEl;
typedef struct { UiBarEl el; SDL_Rect r; int shown; } UiBarPl;     /* an element placed on the bar: r.x and r.w only (the bar is one line); shown = 0 if the window is too narrow for it */
static int ui_bar_place(VideoState *is, int x0, int x1, UiBarPl *pl);

/* Where the seek bar and the volume bar are (the volume bar has w = 0 and is far off to the left if it is not on the bar) */
static void ui_layout(VideoState *is, SDL_Rect *sk, SDL_Rect *vo)
{
    /* A flat strip along the bottom edge: the middle of the bars is 15 px above the bottom, the middle of the glass */
    int bottom_offset = 12;
    int bar_h = 6;
    int x0 = ui_sf_lift_px ? ui_sf_box.x : 0;                           /* v58: the bars sit in the large tile of the Stripfilm view */
    int x1 = ui_sf_lift_px ? ui_sf_box.x + ui_sf_box.w : is->width;
    int ty = (ui_sf_lift_px ? ui_sf_box.y + ui_sf_box.h : is->height) - bottom_offset - bar_h;
    UiBarPl pl[UI_BAR_MAXEL];
    int n = ui_bar_place(is, x0, x1, pl), i;

    sk->x = x0 + 48;
    sk->w = 20;
    vo->x = -1000;
    vo->w = 0;
    for (i = 0; i < n; i++) {
        if (!pl[i].shown)
            continue;
        if (pl[i].el.type == UB_SEEK) {
            sk->x = pl[i].r.x;
            sk->w = pl[i].r.w;
        } else if (pl[i].el.type == UB_VOL) {
            vo->x = pl[i].r.x;
            vo->w = pl[i].r.w;
        }
    }
    sk->y = vo->y = ty;
    sk->h = vo->h = bar_h;
}

static void ui_text(int x, int y, const char *s)
{
    for (; *s; s++, x += 8) {
        const uint8_t *g = avpriv_vga16_font + (uint8_t)*s * 16;
        for (int row = 0; row < 16; row++)
            for (int col = 0; col < 8; col++)
                if (g[row] & (0x80 >> col))
                    SDL_RenderDrawPoint(renderer, x + col, y + row);
    }
}

/* Fill a rectangle with fully rounded ends, using the current draw color.
   Each row is a 1px tall rectangle, shortened at the ends to follow a circle. */
static void ui_pill(const SDL_Rect *t)
{
    double rad = FFMIN(t->h, t->w) / 2.0 * ui_round_k();    /* v46: a full pill at 100%, a plain rectangle at 0 */
    int row;

    for (row = 0; row < t->h; row++) {
        double e = FFMIN(row + 0.5, t->h - row - 0.5);    /* row center to the nearest top or bottom edge */
        int inset = e < rad ? (int)(rad - sqrt(rad * rad - (rad - e) * (rad - e)) + 0.5) : 0;
        SDL_Rect line = { t->x + inset, t->y + row, t->w - 2 * inset, 1 };

        if (line.w > 0)
            SDL_RenderFillRect(renderer, &line);
    }
}

static void ui_bar_c(SDL_Rect *t, double frac, int cr, int cg, int cb)      /* v82: the filled part in the color given */
{
    SDL_Rect fill = *t;

    frac = av_clipd(frac, 0.0, 1.0);
    fill.w = (int)(t->w * frac);
    if (fill.w < t->h)
        fill.w = t->h;      /* keep at least one full round end */

    /* Track: faint white pill */
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 45);
    ui_pill(t);

    /* Progress / volume: the filled part (the numbers are red, green, blue, opacity) */
    SDL_SetRenderDrawColor(renderer, cr, cg, cb, 200);
    ui_pill(&fill);
}

/* v82: the seek bar, in the seek bar color */
static void ui_bar(SDL_Rect *t, double frac)
{
    int r, g, b;

    ui_col_pick(cfg_seekc, &r, &g, &b);
    ui_bar_c(t, frac, r, g, b);
}

static void ui_label(int x, int cy, const char *s, int px, int r, int g, int b, int a);
static double ui_fade = 1.0;        /* 0 to 1: everything drawn through the helpers below is this strong */

static int ui_shadows_on = 0;       /* 1 = black shadows under panels, floating text, the volume number and the covers; 0 = none */

/* Text with a soft shadow under it, for text that floats over the picture without a box */
static void ui_label_s(int x, int cy, const char *s, int px, int r, int g, int b, int a)
{
    if (ui_shadows_on)
        ui_label(x + 1, cy + 2, s, px, 0, 0, 0, a * 150 / 255);
    ui_label(x, cy, s, px, r, g, b, a);
}

/* ---- chapters on the seek bar and the seek bar tooltip ---- */
static int ui_hover_x = -1;         /* mouse x while it is over the bar strip */

static int ui_text_width(const char *s, int px);

/* Start of chapter i, in seconds from the start of the file */
static double ui_chapter_start(VideoState *is, unsigned i)
{
    AVChapter *ch = is->ic->chapters[i];
    double s = ch->start * av_q2d(ch->time_base);

    if (is->ic->start_time != AV_NOPTS_VALUE)
        s -= is->ic->start_time / (double)AV_TIME_BASE;
    return s;
}

/* The seek bar. A file with chapters gets a bar in sections: a small gap where each chapter starts,
   and the section under the mouse is a little brighter. Without chapters it is the plain bar. */
/* the words of the setting */
static const char *const ui_bar_tok[UB_N] = { "prev", "play", "next", "shuffle", "repeat", "elapsed", "remaining", "seek", "skip", "mute", "vol", "volnum" };

static void ui_bar_skip_label(int arg, char *out, size_t n)         /* "-10s", "+30s", "+5m" */
{
    if (arg % 60 == 0)
        snprintf(out, n, "%+dm", arg / 60);
    else
        snprintf(out, n, "%+ds", arg);
}

/* The text of the setting as a list of elements: unknown words are skipped, an element that is not a skip button comes once, and
   the seek bar is always there (put before the first element of the right side if the text has none). An empty text is the default. */
static int ui_bar_parse(const char *s, UiBarEl *out)
{
    char buf[sizeof(cfg_bar_layout)], *tok, *sv = NULL;
    int n = 0, used = 0, t, i, at;

    snprintf(buf, sizeof(buf), "%s", s);
    for (tok = strtok_r(buf, ", ", &sv); tok && n < UI_BAR_MAXEL - 2; tok = strtok_r(NULL, ", ", &sv)) {
        for (t = 0; t < UB_N; t++) {
            if (t == UB_SKIP) {
                int a = !strncmp(tok, "skip", 4) ? atoi(tok + 4) : 0;

                if (a && abs(a) <= 3600) {
                    out[n].type = UB_SKIP;
                    out[n++].arg = a;
                    break;
                }
            } else if (!strcmp(tok, ui_bar_tok[t]) && !(used & (1 << t))) {
                used |= 1 << t;
                out[n].type = t;
                out[n++].arg = 0;
                break;
            }
        }
    }
    if (!n)
        return ui_bar_parse(UI_BAR_DEF, out);
    if (!(used & (1 << UB_SEEK))) {
        for (at = n, i = 0; i < n; i++)
            if (out[i].type == UB_REMAIN || out[i].type == UB_SHUFFLE || out[i].type == UB_REPEAT || out[i].type == UB_MUTE ||
                out[i].type == UB_VOL || out[i].type == UB_VOLNUM) {
                at = i;
                break;
            }
        memmove(&out[at + 1], &out[at], (n - at) * sizeof(out[0]));
        out[at].type = UB_SEEK;
        out[at].arg = 0;
        n++;
    }
    return n;
}

static void ui_bar_format(const UiBarEl *el, int n, char *out, size_t size)
{
    size_t len = 0;
    int i;

    out[0] = 0;
    for (i = 0; i < n && len + 12 < size; i++) {
        if (el[i].type == UB_SKIP)
            len += snprintf(out + len, size - len, "%sskip%+d", i ? "," : "", el[i].arg);
        else
            len += snprintf(out + len, size - len, "%s%s", i ? "," : "", ui_bar_tok[el[i].type]);
    }
}

/* The elements of the bar now (parsed again only when the setting changes) */
static const UiBarEl *ui_bar_els(int *n)
{
    static char key[sizeof(cfg_bar_layout)] = "\1";
    static UiBarEl el[UI_BAR_MAXEL];
    static int cnt = 0;

    if (strcmp(key, cfg_bar_layout)) {
        snprintf(key, sizeof(key), "%s", cfg_bar_layout);
        cnt = ui_bar_parse(cfg_bar_layout, el);
    }
    *n = cnt;
    return el;
}

static void ui_bar_clock(double t, int hours, char *out, size_t n)
{
    int s = (int)av_clipd(t, 0.0, 359999.0);

    if (hours || s >= 3600)
        snprintf(out, n, "%d:%02d:%02d", s / 3600, s / 60 % 60, s % 60);
    else
        snprintf(out, n, "%d:%02d", s / 60, s % 60);
}

static int ui_bar_w(const UiBarEl *e, int hours)       /* how wide an element wants to be (the seek bar: the rest) */
{
    char b[24];

    switch (e->type) {
    case UB_PREV:
    case UB_NEXT:    return 26;
    case UB_PLAY:    return 30;
    case UB_SHUFFLE:
    case UB_REPEAT:
    case UB_MUTE:    return 28;
    case UB_ELAPSED:
    case UB_REMAIN:  return ui_text_width(hours ? "-0:00:00" : "-00:00", 14) + 2;
    case UB_SKIP:    ui_bar_skip_label(e->arg, b, sizeof(b)); return ui_text_width(b, 14) + 18;
    case UB_VOL:     return 90;
    case UB_VOLNUM:  return ui_text_width("128", 15) + 2;
    default:         return 0;
    }
}

/* Put the elements on the bar from x0 to x1. If the seek bar would get less than 70 px, elements drop out (the least important
   first) until it does. Returns how many elements there are (shown or not). */
static int ui_bar_place(VideoState *is, int x0, int x1, UiBarPl *pl)
{
    static const int drop[11] = { UB_SKIP, UB_VOLNUM, UB_SHUFFLE, UB_REPEAT, UB_REMAIN, UB_ELAPSED, UB_MUTE, UB_NEXT, UB_PREV, UB_VOL, UB_PLAY };
    const UiBarEl *el;
    int n, i, d, k, w[UI_BAR_MAXEL], shown, fixed, room = 0, seek_i = -1, x, hours, gap = 12, mg = 24;

    el = ui_bar_els(&n);
    hours = is && is->ic && is->ic->duration >= 3600LL * AV_TIME_BASE;
    for (i = 0; i < n; i++) {
        pl[i].el = el[i];
        pl[i].shown = 1;
        w[i] = ui_bar_w(&el[i], hours);
        if (el[i].type == UB_SEEK)
            seek_i = i;
    }
    for (;;) {
        shown = 0;
        fixed = 0;
        for (i = 0; i < n; i++)
            if (pl[i].shown) {
                shown++;
                if (i != seek_i)
                    fixed += w[i];
            }
        room = (x1 - x0) - 2 * mg - fixed - (shown - 1) * gap;
        if (room >= 70)
            break;
        for (d = 0, i = -1; d < 11 && i < 0; d++)
            for (k = n - 1; k >= 0; k--)
                if (pl[k].shown && pl[k].el.type == drop[d]) {
                    i = k;
                    break;
                }
        if (i < 0)
            break;
        pl[i].shown = 0;
    }
    room = FFMAX(room, 20);
    x = x0 + mg;
    for (i = 0; i < n; i++) {
        pl[i].r.x = x;
        pl[i].r.w = i == seek_i ? room : w[i];
        pl[i].r.y = 0;
        pl[i].r.h = 0;
        if (pl[i].shown)
            x += pl[i].r.w + gap;
    }
    return n;
}

static int ui_bar_hot(const SDL_Rect *r)       /* is the mouse over this element of the bar? */
{
    return ui_hover && ui_hover_x >= r->x - 6 && ui_hover_x <= r->x + r->w + 6;
}

static void ui_seek_bar(VideoState *is, SDL_Rect *sk, double frac)
{
    double dur = is->ic->duration / (double)AV_TIME_BASE, f;
    int xs[130], n = 1, i, gap = 4, fx, hx = -1, ax, bx, x;
    unsigned c;
    SDL_Rect seg, fill;
    int sr, sg, sb;                             /* v82: the seek bar color */

    ui_col_pick(cfg_seekc, &sr, &sg, &sb);
    if (dur <= 0 || is->ic->nb_chapters < 2) {
        ui_bar(sk, frac);
        return;
    }
    xs[0] = sk->x;
    for (c = 1; c < is->ic->nb_chapters && n < 126; c++) {      /* where each chapter after the first starts */
        f = ui_chapter_start(is, c) / dur;
        if (f <= 0.004 || f >= 0.996)
            continue;
        x = sk->x + (int)(f * sk->w);
        if (x - xs[n - 1] < 12 || sk->x + sk->w - x < 12)       /* too close to the last one or the end */
            continue;
        xs[n++] = x;
    }
    xs[n] = sk->x + sk->w;
    if (n < 2) {
        ui_bar(sk, frac);
        return;
    }
    fx = sk->x + (int)(av_clipd(frac, 0.0, 1.0) * sk->w);
    if (ui_drag == 1)
        hx = sk->x + (int)(ui_seek_frac * sk->w);
    else if (ui_hover && ui_hover_x >= sk->x - 6 && ui_hover_x <= sk->x + sk->w + 6)
        hx = ui_hover_x;

    for (i = 0; i < n; i++) {
        ax = xs[i] + (i ? gap / 2 : 0);
        bx = xs[i + 1] - (i < n - 1 ? gap - gap / 2 : 0);
        seg.x = ax;
        seg.y = sk->y;
        seg.w = bx - ax;
        seg.h = sk->h;
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, (hx >= xs[i] && hx < xs[i + 1]) ? 80 : 45);
        ui_pill(&seg);
        if (fx > ax) {                          /* how far the playing has got inside this section */
            fill = seg;
            fill.w = FFMAX(FFMIN(fx, bx) - ax, FFMIN(seg.h, seg.w));
            SDL_SetRenderDrawColor(renderer, sr, sg, sb, 200);
            ui_pill(&fill);
        }
    }
}

/* Start the previews of the stream that plays, once it has played for a moment (a second reader should not compete with the opening) */
static void ui_th_tick(VideoState *is)
{
    static int next_id = 0;
    double pos, dur;
    int cw, ch, tw, th;

    if (!UI_THUMBS || is->ui_thumb_id || !is->ic || ui_bg)     /* no previews for a window nobody sees */
        return;
    pos = get_master_clock(is);
    if (isnan(pos) || pos < 2.0)                /* not in the first seconds of an item */
        return;
    dur = is->ic->duration / (double)AV_TIME_BASE;
    if (!is->video_st || (is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC) || dur < 8.0 || !is->filename ||
        strstr(is->filename, "://") || !is->video_st->codecpar->width || !is->video_st->codecpar->height) {
        is->ui_thumb_id = -1;                   /* songs, short clips and streams get none */
        ui_th_stop();
        return;
    }
    cw = is->video_st->codecpar->width;
    ch = is->video_st->codecpar->height;
    tw = 320;                                   /* v37: bigger previews, they are drawn large while seeking */
    th = (int)((double)ch * tw / cw);
    if (th > 180) {
        th = 180;
        tw = (int)((double)cw * th / ch);
    }
    tw = FFMAX(tw & ~1, 16);
    th = FFMAX(th & ~1, 16);
    ui_th_stop();                               /* the ones of the item before */
    is->ui_thumb_id = ++next_id;
    ui_th.id = is->ui_thumb_id;
    ui_th.n = av_clip((int)(dur / 3.0), 40, UI_TH_MAX);
    ui_th.w = tw;
    ui_th.h = th;
    ui_th.dur = dur;
    ui_th.start = is->ic->start_time != AV_NOPTS_VALUE ? is->ic->start_time : 0;
    ui_th.file = av_strdup(is->filename);
    if (!ui_th.file || !(ui_th.thread = SDL_CreateThread(ui_th_run, "seek previews", NULL))) {
        ui_th_stop();
        is->ui_thumb_id = -1;
    }
}

/* The preview for the fraction f of the video, above the time label (its top is at ybox), centered on cx. It takes the nearest
   one that is ready, so it never waits; a few more are ready every moment */
/* v69: the frame of a preview picture of the seek bar: a dark halo and a fine light line. The Stripfilm view's highlight is this very frame. */
static void ui_thumb_frame(const SDL_Rect *r, int a)
{
    SDL_Rect s;
    SDL_BlendMode bm = SDL_BLENDMODE_BLEND;

    a = av_clip(a, 0, 255);
    SDL_GetRenderDrawBlendMode(renderer, &bm);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 90 * a / 255);
    s.x = r->x - 3;
    s.y = r->y - 3;
    s.w = r->w + 6;
    s.h = 3;
    SDL_RenderFillRect(renderer, &s);                   /* above */
    s.y = r->y + r->h;
    SDL_RenderFillRect(renderer, &s);                   /* below */
    s.y = r->y;
    s.w = 3;
    s.h = r->h;
    SDL_RenderFillRect(renderer, &s);                   /* left */
    s.x = r->x + r->w;
    SDL_RenderFillRect(renderer, &s);                   /* right */
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 60 * a / 255);
    SDL_RenderDrawRect(renderer, r);
    SDL_SetRenderDrawBlendMode(renderer, bm);
}

/* v72: the same frame, with a brighter line (not white): the highlight of the Stripfilm strip and of the small tiles */
static void ui_thumb_frame_hl(const SDL_Rect *r, int a)
{
    SDL_Rect o = { r->x - 1, r->y - 1, r->w + 2, r->h + 2 };
    SDL_BlendMode bm = SDL_BLENDMODE_BLEND;

    a = av_clip(a, 0, 255);
    ui_thumb_frame(r, a);
    SDL_GetRenderDrawBlendMode(renderer, &bm);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 95 * a / 255);
    SDL_RenderDrawRect(renderer, r);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 45 * a / 255);
    SDL_RenderDrawRect(renderer, &o);
    SDL_SetRenderDrawBlendMode(renderer, bm);
}

static void ui_th_draw(VideoState *is, double f, int cx, int ybox)
{
    int n = ui_th.n, idx, d, found = -1;
    SDL_Rect r;
    UiThumb *t;
    double sc;

    if (!UI_THUMBS || ui_th.id <= 0 || ui_th.id != is->ui_thumb_id || n <= 0 || is->width < 380)
        return;
    idx = av_clip((int)(f * n), 0, n - 1);
    for (d = 0; d < n && found < 0; d++) {
        if (idx - d >= 0 && __atomic_load_n(&ui_th.t[idx - d].ready, __ATOMIC_ACQUIRE))
            found = idx - d;
        else if (idx + d < n && __atomic_load_n(&ui_th.t[idx + d].ready, __ATOMIC_ACQUIRE))
            found = idx + d;
    }
    if (found < 0)
        return;
    t = &ui_th.t[found];
    if (!t->tex) {
        t->tex = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_RGBA32, SDL_TEXTUREACCESS_STATIC, ui_th.w, ui_th.h);
        if (!t->tex)
            return;
        SDL_UpdateTexture(t->tex, NULL, t->rgba, ui_th.w * 4);
        SDL_SetTextureBlendMode(t->tex, SDL_BLENDMODE_NONE);
    }
    sc = is->width >= 1400 ? 1.5 : is->width >= 900 ? 1.25 : 1.0;
    r.w = (int)(ui_th.w * sc * 0.6);            /* v37: the pictures are bigger now, the tooltip stays as it was */
    r.h = (int)(ui_th.h * sc * 0.6);
    r.x = av_clip(cx - r.w / 2, 8, FFMAX(is->width - r.w - 8, 8));
    r.y = ybox - 6 - r.h;
    if (r.y < 34)
        return;                                 /* no room above the bar in a small window */
    SDL_RenderCopy(renderer, t->tex, NULL, &r);
    ui_thumb_frame(&r, 255);                    /* v69: the same frame is the Stripfilm highlight */
}

/* A small label above the seek bar: the time under the mouse (or where you are dragging to),
   with the title of the chapter that time belongs to, if the file has chapters */
static void ui_seek_tooltip(VideoState *is, const SDL_Rect *sk)
{
    double dur = is->ic->duration / (double)AV_TIME_BASE, f, t;
    char text[240], clock[32], title[96] = "";
    AVDictionaryEntry *e;
    unsigned i, found = 0;
    SDL_Rect box;
    int w, cx, s;

    if (dur <= 0)
        return;
    if (ui_drag == 1)
        f = ui_seek_frac;
    else if (ui_hover && ui_hover_x >= sk->x - 6 && ui_hover_x <= sk->x + sk->w + 6)
        f = av_clipd((ui_hover_x - sk->x) / (double)sk->w, 0.0, 1.0);
    else
        return;
    t = f * dur;
    s = (int)t;
    if (s >= 3600)
        snprintf(clock, sizeof(clock), "%d:%02d:%02d", s / 3600, s / 60 % 60, s % 60);
    else
        snprintf(clock, sizeof(clock), "%d:%02d", s / 60, s % 60);
    for (i = 0; i < is->ic->nb_chapters; i++)       /* the last chapter that started before this time */
        if (ui_chapter_start(is, i) <= t + 0.001)
            found = i + 1;
    if (found) {
        e = av_dict_get(is->ic->chapters[found - 1]->metadata, "title", NULL, 0);
        if (e)
            snprintf(title, sizeof(title), "%.90s", e->value);
    }
    if (title[0])
        snprintf(text, sizeof(text), "%s   %s", title, clock);
    else
        snprintf(text, sizeof(text), "%s", clock);

    w = ui_text_width(text, 16) + 28;
    cx = av_clip(sk->x + (int)(f * sk->w), w / 2 + 8, FFMAX(is->width - w / 2 - 8, w / 2 + 8));
    box.w = w;
    box.h = 28;
    box.x = cx - w / 2;
    box.y = sk->y - 22 - box.h;
    ui_th_draw(is, f, cx, box.y);
    ui_label_s(box.x + 14, box.y + box.h / 2, text, 16, 245, 245, 245, 255);
}

static void ui_ctrl_draw(VideoState *is, const SDL_Rect *sk, double frac, double vfrac);
static void ui_titlebar_draw(VideoState *is);
static void ui_glass_dark(const SDL_Rect *t, int r);
static void ui_glass_bar(const SDL_Rect *t);

static int ui_on_top = 0;               /* 1 = the window stays above the others */

static void ui_toggle_on_top(void)
{
#if SDL_VERSION_ATLEAST(2, 0, 16)
    if (!cur_tab->window)
        return;
    ui_on_top = !ui_on_top;
    SDL_SetWindowAlwaysOnTop(cur_tab->window, ui_on_top ? SDL_TRUE : SDL_FALSE);
    ui_wake();                          /* the title bar shows, with its dot */
#endif
}

static void ui_draw(VideoState *is)
{
    SDL_Rect sk, vo;
    double frac = 0.0, vfrac;

    if (cursor_hidden) return;                  /* the bar hides after the hide delay, paused or not */

    if (!UI_ON(is) || !is->ic)
        return;
    ui_layout(is, &sk, &vo);

    if (is->ic->duration > 0) {
        double pos = get_master_clock(is);
        static double ui_last_pos = 0.0;

        /* While a seek is under way the clock is not valid yet: show where the seek is
           going (or the last known position), so the bar does not jump back to the start */
        if (!seek_by_bytes && is->seek_req)
            pos = is->seek_pos / (double)AV_TIME_BASE;
        else if (isnan(pos))
            pos = !seek_by_bytes ? is->seek_pos / (double)AV_TIME_BASE : ui_last_pos;      /* v39: also a seek to the very start */
        else
            ui_last_pos = pos;
        if (!isnan(pos)) {
            if (is->ic->start_time != AV_NOPTS_VALUE)
                pos -= is->ic->start_time / (double)AV_TIME_BASE;
            frac = av_clipd(pos / (is->ic->duration / (double)AV_TIME_BASE), 0.0, 1.0);
        }
    }
    if (ui_drag == 1 || av_gettime_relative() < ui_hold_until)
        frac = ui_seek_frac;
    vfrac = is->muted ? 0.0 : is->audio_volume / (double)SDL_MIX_MAXVOLUME;

    /* No background panel: the bars float directly over the video */
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);

    {                                           /* the bars sit on a flat strip of dark frosted glass: edge to edge, from the bottom */
        SDL_Rect strip;

        strip.x = ui_sf_lift_px ? ui_sf_box.x : 0;              /* v58: in the Stripfilm view the glass is the bottom of the large tile */
        strip.w = ui_sf_lift_px ? ui_sf_box.w : is->width;
        strip.h = UI_BAR_GLASS;
        strip.y = (ui_sf_lift_px ? ui_sf_box.y + ui_sf_box.h : is->height) - UI_BAR_GLASS;
        ui_glass_bar(&strip);
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    }
    ui_seek_bar(is, &sk, frac);
    ui_ctrl_draw(is, &sk, frac, vfrac);         /* v84: every other element of the bar, the volume bar and its number among them */
    ui_seek_tooltip(is, &sk);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
}

static int ui_seek_want = 0;            /* 1 = a seek to ui_seek_frac is waiting to be sent */
static int64_t ui_seek_next = 0;        /* earliest time for the next seek while dragging */

/* Send the waiting seek if the player is ready for it. While dragging, seeks are spaced out
   so each one has time to show a picture. force = the last one: it is not held back. */
static void ui_seek_flush(VideoState *is, int force)
{
    int64_t now = av_gettime_relative();

    if (!ui_seek_want || is->seek_req)
        return;
    if (!force && now < ui_seek_next)
        return;
    ui_seek_want = 0;
    ui_seek_next = now + 33000;         /* about 30 seeks a second while dragging */
    if (seek_by_bytes || is->ic->duration <= 0) {
        int64_t size = avio_size(is->ic->pb);

        if (size > 0)
            stream_seek(is, (int64_t)(size * ui_seek_frac), 0, 1);
    } else {
        int64_t ts = (int64_t)(ui_seek_frac * is->ic->duration);

        if (is->ic->start_time != AV_NOPTS_VALUE)
            ts += is->ic->start_time;
        ui_precise_next = force && is->ui_seek_exact;   /* the last seek of a drag lands exactly, in a file where that is cheap */
        stream_seek(is, ts, 0, 0);
    }
}


static void ui_apply(VideoState *is, int x, int final)
{
    SDL_Rect sk, vo;
    double f;

    ui_layout(is, &sk, &vo);
    if (ui_drag == 1) {
        f = av_clipd((x - sk.x) / (double)sk.w, 0.0, 1.0);
        ui_seek_frac = f;
        ui_seek_want = 1;               /* seek to the mouse position as soon as the player can */
        if (final)
            ui_hold_until = av_gettime_relative() + 500000;
        ui_seek_flush(is, final);
    } else if (ui_drag == 2) {
        f = av_clipd((x - vo.x) / (double)vo.w, 0.0, 1.0);
        is->audio_volume = av_clip((int)(f * SDL_MIX_MAXVOLUME / cfg_vol_step + 0.5) * cfg_vol_step,
                                   0, SDL_MIX_MAXVOLUME);
        if (is->audio_volume > 0)
            is->muted = 0;
    }
    is->force_refresh = 1;
}

/* returns 1 if the event was used by the UI strip */
static int ui_flow_click(VideoState *is, int x, int y);
static int ui_flow_motion(VideoState *is, int x, int y);
static int ui_flow_release(VideoState *is, int x, int y);
static int ui_flow_snap_back(VideoState *is);
static int ui_ctrl_click(VideoState *is, int x);

static int ui_mouse(VideoState *is, SDL_Event *ev)
{
    SDL_Rect sk, vo;
    int x;

    if (!UI_ON(is))
        return 0;
    ui_layout(is, &sk, &vo);

    if (cursor_hidden) {
        SDL_ShowCursor(1);
        cursor_hidden = 0;
    }
    cursor_last_shown = av_gettime_relative();

    if (ev->type == SDL_MOUSEBUTTONDOWN) {
        if (ev->button.button == SDL_BUTTON_LEFT && ui_flow_click(is, ev->button.x, ev->button.y))
            return 1;                       /* a click on a cover */
        if (ev->button.button == SDL_BUTTON_LEFT && !ui_pip && !ui_bar_y(is, ev->button.y) && ui_flow_snap_back(is))
            return 1;                       /* a tap outside the tiles: the row glides back to the playing item */
        if (ev->button.button != SDL_BUTTON_LEFT || !ui_bar_y(is, ev->button.y))
            return 0;
        x = ev->button.x;
        if (ui_ctrl_click(is, x))
            return 1;                       /* previous, next, shuffle or repeat */
        if (x >= vo.x - 10 && x <= vo.x + vo.w + 10)
            ui_drag = 2;
        else if (x >= sk.x - 10 && x <= sk.x + sk.w + 10)
            ui_drag = 1;
        else
            ui_drag = 0;
        if (ui_drag)
            ui_apply(is, x, 0);
        return 1;
    }
    if (ev->type == SDL_MOUSEMOTION) {
        if (ui_flow_motion(is, ev->motion.x, ev->motion.y))
            return 1;                       /* dragging a cover */
        ui_hover = ui_bar_y(is, ev->motion.y);
        ui_hover_x = ui_hover ? ev->motion.x : -1;
        if (!ui_drag)
            return 0;
        ui_apply(is, ev->motion.x, 0);
        return 1;
    }
    if (ev->type == SDL_MOUSEBUTTONUP && ev->button.button == SDL_BUTTON_LEFT &&
        ui_flow_release(is, ev->button.x, ev->button.y))
        return 1;                           /* a click on a cover ends, or a drag drops */
    if (ev->type == SDL_MOUSEBUTTONUP && ev->button.button == SDL_BUTTON_LEFT && ui_drag) {
        ui_apply(is, ev->button.x, 1);
        ui_drag = 0;
        return 1;
    }
    return 0;
}

static void ui_menu_draw(void);

/* ---- play queue, other launches, file dialogs and the menu ---- */
#include <dirent.h>
#include <SDL_syswm.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <sys/file.h>
#include <unistd.h>
#include <ctype.h>

/* ----- the play queue ----- */


static void queue_seed(void)
{
    static int seeded = 0;

    if (!seeded) {
        srand((unsigned)av_gettime());
        seeded = 1;
    }
}

/* A stream that is ending may still read the name of the item it plays, so the name of a removed
   playing item is kept until no stream is running (queue_reap, called once a stream has closed). */
static void queue_bury(char *name)
{
    char **list = av_realloc_array(q_buried, q_buried_n + 1, sizeof(*q_buried));

    if (!list)
        return;                         /* no memory: the name is simply never freed, which is safe */
    q_buried = list;
    q_buried[q_buried_n++] = name;
}

static void queue_reap(void)
{
    while (q_buried_n > 0)
        av_free(q_buried[--q_buried_n]);
}

/* Make room for `need` items in all three queue arrays. Each array only ever grows, so every one
   always has room for at least q_cap items, even if a later allocation fails. */
static int queue_reserve(int need)
{
    char **items;
    unsigned char *played;
    int *seq, cap;

    if (need <= q_cap)
        return 1;
    cap = FFMAX(need, FFMAX(q_cap * 2, 64));
    items = av_realloc_array(q_items, cap, sizeof(*q_items));
    if (!items)
        return 0;
    q_items = items;
    played = av_realloc(q_played, cap);
    if (!played)
        return 0;
    q_played = played;
    seq = av_realloc_array(q_seq, cap, sizeof(*q_seq));
    if (!seq)
        return 0;
    q_seq = seq;
    q_cap = cap;
    return 1;
}


/* ----- how long each item is: found in the background, for the counter in the queue panel ----- */
typedef struct QDur {
    char *path;
    double secs;
} QDur;
static QDur *q_dur = NULL;                  /* what is known so far */
static int q_dur_n = 0, q_dur_cap = 0;
static char **q_todo = NULL;                /* paths still to look at */
static int q_todo_n = 0, q_todo_head = 0, q_todo_cap = 0;
static SDL_mutex *q_dur_mu = NULL;
static SDL_cond *q_dur_cv = NULL;
static volatile int q_dur_gen = 0;          /* goes up every time a file length is found */
static const char *q_busy = NULL;           /* v79: the file that is being looked at now (guarded by q_dur_mu) */

static double queue_probe(const char *path)
{
    AVFormatContext *ic = NULL;
    AVDictionary *opts = NULL;
    double secs = 0;

    if (strstr(path, "://"))
        return 0;                           /* a stream: no length */
    av_dict_set(&opts, "probesize", "1000000", 0);
    av_dict_set(&opts, "analyzeduration", "1000000", 0);
    if (avformat_open_input(&ic, path, NULL, &opts) == 0) {
        avformat_find_stream_info(ic, NULL);
        if (ic->duration > 0)
            secs = ic->duration / (double)AV_TIME_BASE;
        avformat_close_input(&ic);
    }
    av_dict_free(&opts);
    return secs;
}

static int queue_probe_thread(void *arg)
{
    QDur *grown;
    char *path;
    double secs;

    for (;;) {
        SDL_LockMutex(q_dur_mu);
        while (q_todo_head >= q_todo_n)
            SDL_CondWait(q_dur_cv, q_dur_mu);
        path = q_todo[q_todo_head++];
        if (q_todo_head >= q_todo_n)
            q_todo_head = q_todo_n = 0;
        q_busy = path;                          /* v79 */
        SDL_UnlockMutex(q_dur_mu);

        secs = queue_probe(path);

        SDL_LockMutex(q_dur_mu);
        q_busy = NULL;                          /* v79 */
        if (q_dur_n + 1 > q_dur_cap) {
            grown = av_realloc_array(q_dur, FFMAX(q_dur_cap * 2, 64), sizeof(*q_dur));
            if (grown) {
                q_dur = grown;
                q_dur_cap = FFMAX(q_dur_cap * 2, 64);
            }
        }
        if (q_dur_n + 1 <= q_dur_cap) {
            q_dur[q_dur_n].path = path;
            q_dur[q_dur_n].secs = secs;
            q_dur_n++;
            q_dur_gen++;
        } else {
            av_free(path);
        }
        SDL_UnlockMutex(q_dur_mu);
    }
    return 0;
}

/* The length of an item is wanted: look at the file in the background (once per file name) */
static void queue_probe_add(const char *path)
{
    SDL_Thread *t;
    char **grown;
    char *copy;
    int i;

    if (!q_dur_mu) {
        q_dur_mu = SDL_CreateMutex();
        q_dur_cv = SDL_CreateCond();
        if (!q_dur_mu || !q_dur_cv)
            return;
        t = SDL_CreateThread(queue_probe_thread, "item lengths", NULL);
        if (!t)
            return;
        SDL_DetachThread(t);
    }
    copy = av_strdup(path);
    if (!copy)
        return;
    SDL_LockMutex(q_dur_mu);
    if (q_busy && !strcmp(q_busy, path))        /* v79: not twice */
        goto skip;
    for (i = 0; i < q_dur_n; i++)
        if (!strcmp(q_dur[i].path, path))
            goto skip;
    for (i = q_todo_head; i < q_todo_n; i++)
        if (!strcmp(q_todo[i], path))
            goto skip;
    if (q_todo_n + 1 > q_todo_cap) {
        grown = av_realloc_array(q_todo, FFMAX(q_todo_cap * 2, 64), sizeof(*q_todo));
        if (!grown)
            goto skip;
        q_todo = grown;
        q_todo_cap = FFMAX(q_todo_cap * 2, 64);
    }
    q_todo[q_todo_n++] = copy;
    SDL_CondSignal(q_dur_cv);
    SDL_UnlockMutex(q_dur_mu);
    return;
skip:
    SDL_UnlockMutex(q_dur_mu);
    av_free(copy);
}

/* v79: the length of one file in seconds (0 = it has none), or -1 while it is not known yet: then it is looked at in the
   background */
static double queue_len(const char *path)
{
    double s = -1.0;
    int i;

    if (q_dur_mu) {
        SDL_LockMutex(q_dur_mu);
        for (i = 0; i < q_dur_n; i++)
            if (!strcmp(q_dur[i].path, path)) {
                s = q_dur[i].secs;
                break;
            }
        SDL_UnlockMutex(q_dur_mu);
    }
    if (s < 0.0)
        queue_probe_add(path);
    return s;
}

/* Add up the queue. before = the items that played before the current one, total = all of them,
   unknown = items whose length has not been found yet. streaming = 0 on the idle screen: then
   the item that played last counts as played too. */
static void queue_stats(int streaming, double *before, double *total, int *unknown)
{
    double b = 0, t = 0, s;
    int i, j, miss = 0;

    if (q_dur_mu)
        SDL_LockMutex(q_dur_mu);
    for (i = 0; i < q_count; i++) {
        int found = 0;

        s = 0;
        for (j = 0; q_dur_mu && j < q_dur_n; j++)
            if (!strcmp(q_dur[j].path, q_items[i])) {
                s = q_dur[j].secs;
                found = 1;
                break;
            }
        if (!found)
            miss++;
        t += s;
        if (q_played[i] && (i != q_pos || !streaming))
            b += s;
    }
    if (q_dur_mu)
        SDL_UnlockMutex(q_dur_mu);
    *before = b;
    *total = t;
    *unknown = miss;
}

static void queue_add(const char *path)
{
    unsigned char tmp_played;
    int tmp_seq, lo, j;
    char *name, *tmp_item;

    if (!queue_reserve(q_count + 1))
        return;
    name = av_strdup(path);
    if (!name)
        return;
    q_items[q_count] = name;
    q_played[q_count] = 0;
    q_seq[q_count] = q_seq_next++;
    q_count++;
    queue_probe_add(name);

    if (q_shuffle && q_count > 1) {     /* shuffle is on: the new item lands among the ones still to play */
        queue_seed();
        lo = FFMAX(q_pos + 1, 0);
        j = lo + rand() % (q_count - lo);
        tmp_item = q_items[j];
        tmp_played = q_played[j];
        tmp_seq = q_seq[j];
        q_items[j] = q_items[q_count - 1];
        q_played[j] = q_played[q_count - 1];
        q_seq[j] = q_seq[q_count - 1];
        q_items[q_count - 1] = tmp_item;
        q_played[q_count - 1] = tmp_played;
        q_seq[q_count - 1] = tmp_seq;
    }
}

/* Empty the queue. The next item played will be the first one added after this. */
static void queue_clear(void)
{
    int i;

    for (i = 0; i < q_count; i++) {
        if (i == q_pos)
            queue_bury(q_items[i]);     /* the stream that is ending may still read its name */
        else
            av_free(q_items[i]);
    }
    q_count = 0;
    q_pos = -1;
    q_step = 1;
    q_forced = -1;
    q_seq_next = 0;
    q_sleep_item = NULL;
    q_hold = 0;
    q_home = 0;
    xf_name = NULL;
}

/* Which item plays next? q_count means there is none. */
static const void *volatile ui_failed_is = NULL;    /* v47: the stream whose file could not be opened */
static const void *volatile ui_ended_is = NULL;     /* v63: the stream that reached the end of its file (that is not a failure) */

/* v47: a local file that is not there any more (deleted after it was queued) */
static int ui_file_missing(const char *path)
{
    return path && path[0] && !strstr(path, "://") && strncmp(path, "pipe:", 5) && access(path, F_OK) != 0;
}

static int queue_next(void)
{
    int n;

    if (q_forced >= 0 && q_forced < q_count)
        return q_forced;                        /* the user clicked an item */
    if (q_repeat == 2 && !q_user_ended && q_pos >= 0 && q_pos < q_count)
        return q_pos;                           /* repeat one: play it again */
    n = FFMAX(q_pos + q_step, 0);               /* previous on the first item replays it */
    if (q_repeat == 1 && q_step > 0 && n >= q_count && q_count > 0)
        n = 0;                                  /* repeat all: back to the top */
    return n;
}

struct QPair {
    char *item;
    int seq;
};

static int queue_pair_cmp(const void *a, const void *b)
{
    return ((const struct QPair *)a)->seq - ((const struct QPair *)b)->seq;
}

/* Put the items that have not played yet in a new order: shuffle = at random (always different
   from the order before), otherwise the order they were added in (the original order).
   Items before the playing one stay where they are. Items that already played are kept out of the
   reordered part: they sit just above the playing item, so they do not come back. */
static void queue_reorder(int shuffle)
{
    char **items = NULL;
    unsigned char *flags = NULL;
    int *seqs = NULL;
    struct QPair *pairs = NULL, *orig = NULL, t;
    int pos = (q_pos >= 0 && q_pos < q_count) ? q_pos : -1;
    int i, j, n = 0, m = 0, new_pos = -1, tries;

    if (q_count < 2)
        return;
    items = av_malloc_array(q_count, sizeof(*items));
    flags = av_malloc(q_count);
    seqs = av_malloc_array(q_count, sizeof(*seqs));
    pairs = av_malloc_array(q_count, sizeof(*pairs));
    if (!items || !flags || !seqs || !pairs)
        goto end;

    for (i = 0; i < pos; i++) {                 /* before the playing item: unchanged */
        items[n] = q_items[i];
        flags[n] = q_played[i];
        seqs[n++] = q_seq[i];
    }
    for (i = pos + 1; i < q_count; i++) {       /* after it, but already played */
        if (!q_played[i])
            continue;
        items[n] = q_items[i];
        flags[n] = 1;
        seqs[n++] = q_seq[i];
    }
    if (pos >= 0) {                             /* the playing item */
        new_pos = n;
        items[n] = q_items[pos];
        flags[n] = q_played[pos];
        seqs[n++] = q_seq[pos];
    }
    for (i = pos + 1; i < q_count; i++) {       /* the rest: still to play */
        if (q_played[i])
            continue;
        pairs[m].item = q_items[i];
        pairs[m].seq = q_seq[i];
        m++;
    }

    if (shuffle && m >= 3) {
        queue_seed();
        orig = av_malloc_array(m, sizeof(*orig));
        if (orig)
            memcpy(orig, pairs, m * sizeof(*pairs));
        for (tries = 0; tries < 8; tries++) {   /* shuffle until the order really is different */
            for (i = m - 1; i > 0; i--) {
                j = rand() % (i + 1);
                t = pairs[i];
                pairs[i] = pairs[j];
                pairs[j] = t;
            }
            if (!orig || memcmp(orig, pairs, m * sizeof(*pairs)))
                break;
        }
    } else if (shuffle && m == 2) {
        t = pairs[0];                           /* two items: swap them */
        pairs[0] = pairs[1];
        pairs[1] = t;
    } else if (!shuffle && m > 1) {
        qsort(pairs, m, sizeof(*pairs), queue_pair_cmp);
    }
    for (i = 0; i < m; i++) {
        items[n] = pairs[i].item;
        flags[n] = 0;
        seqs[n++] = pairs[i].seq;
    }

    memcpy(q_items, items, n * sizeof(*items));
    memcpy(q_played, flags, n);
    memcpy(q_seq, seqs, n * sizeof(*seqs));
    if (new_pos >= 0)
        q_pos = new_pos;
    q_forced = -1;
end:
    av_free(items);
    av_free(flags);
    av_free(seqs);
    av_free(pairs);
    av_free(orig);
}

/* Turn shuffle on (the queue is shuffled) or off (the original order comes back) */
static void queue_set_shuffle(int on)
{
    q_shuffle = on;
    queue_reorder(on);
}

/* Take an item out of the queue. If it was playing, the next one takes its place. */
static void queue_remove(int idx)
{
    char *gone;
    int i;

    if (idx < 0 || idx >= q_count)
        return;
    gone = q_items[idx];
    if (gone == q_sleep_item)
        q_sleep_item = NULL;
    if (gone == xf_name)
        xf_name = NULL;
    for (i = idx; i < q_count - 1; i++) {
        q_items[i] = q_items[i + 1];
        q_played[i] = q_played[i + 1];
        q_seq[i] = q_seq[i + 1];
    }
    q_count--;
    if (idx == q_pos) {
        q_pos--;                                /* the item that followed it is now at idx */
        q_step = 1;
        queue_bury(gone);                       /* the stream that is playing it may still read the name */
    } else {
        if (idx < q_pos)
            q_pos--;
        av_free(gone);
    }
    if (q_forced == idx)
        q_forced = -1;
    else if (q_forced > idx)
        q_forced--;
}

/* Move an item to a new place in the queue. The item that is playing keeps playing. */
static void queue_move(int from, int to)
{
    char *item;
    unsigned char played;
    int seq, i;

    if (from == to || from < 0 || to < 0 || from >= q_count || to >= q_count)
        return;
    item = q_items[from];
    played = q_played[from];
    seq = q_seq[from];
    if (from < to) {
        for (i = from; i < to; i++) {
            q_items[i] = q_items[i + 1];
            q_played[i] = q_played[i + 1];
            q_seq[i] = q_seq[i + 1];
        }
    } else {
        for (i = from; i > to; i--) {
            q_items[i] = q_items[i - 1];
            q_played[i] = q_played[i - 1];
            q_seq[i] = q_seq[i - 1];
        }
    }
    q_items[to] = item;
    q_played[to] = played;
    q_seq[to] = seq;
    if (q_pos == from)
        q_pos = to;
    else if (from < q_pos && q_pos <= to)
        q_pos--;
    else if (to <= q_pos && q_pos < from)
        q_pos++;
    if (!q_shuffle) {                           /* with shuffle off, a hand-made order becomes the original order */
        for (i = 0; i < q_count; i++)
            q_seq[i] = i;
        q_seq_next = q_count;
    }
}

/* Compare names so that "track2" comes before "track10" */
static int natural_cmp(const char *a, const char *b)
{
    while (*a && *b) {
        if (isdigit((unsigned char)*a) && isdigit((unsigned char)*b)) {
            char *ea, *eb;
            unsigned long long na = strtoull(a, &ea, 10);
            unsigned long long nb = strtoull(b, &eb, 10);

            if (na != nb)
                return na < nb ? -1 : 1;
            a = ea;
            b = eb;
        } else {
            int ca = tolower((unsigned char)*a);
            int cb = tolower((unsigned char)*b);

            if (ca != cb)
                return ca < cb ? -1 : 1;
            a++;
            b++;
        }
    }
    return (*a != 0) - (*b != 0);
}

static int name_cmp(const void *a, const void *b)
{
    return natural_cmp(*(char *const *)a, *(char *const *)b);
}

/* Is this a file we should pick up when a folder is added? */
static int is_media_file(const char *name)
{
    static const char *exts[] = { ".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v", ".wmv",
                                  ".flv", ".ts", ".mp3", ".flac", ".wav", ".m4a", ".opus",
                                  ".ogg", ".aac", ".wma", NULL };
    const char *dot = strrchr(name, '.');
    int i;

    if (!dot)
        return 0;
    for (i = 0; exts[i]; i++)
        if (!av_strcasecmp(dot, exts[i]))
            return 1;
    return 0;
}

/* Add a file or URL to the queue, or every media file inside a folder (sorted by name) */
static void queue_add_path(const char *path)
{
    struct stat st;
    DIR *d;
    struct dirent *e;
    char **names = NULL;
    char full[PATH_MAX];
    int count = 0, i;

    if (stat(path, &st) != 0 || !S_ISDIR(st.st_mode)) {
        queue_add(path);
        return;
    }
    d = opendir(path);
    if (!d)
        return;
    while ((e = readdir(d))) {
        char **bigger;

        if (e->d_name[0] == '.' || !is_media_file(e->d_name))
            continue;
        bigger = av_realloc_array(names, count + 1, sizeof(*names));
        if (!bigger)
            break;
        names = bigger;
        names[count] = av_strdup(e->d_name);
        if (names[count])
            count++;
    }
    closedir(d);
    qsort(names, count, sizeof(*names), name_cmp);
    for (i = 0; i < count; i++) {
        snprintf(full, sizeof(full), "%s/%s", path, names[i]);
        queue_add(full);
        av_free(names[i]);
    }
    av_free(names);
}

/* ----- one player at a time: later launches hand their files to the running one ----- */
static char ui_inbox_path[1024];
static int ui_lock_fd = -1;
static int64_t ui_inbox_next = 0;       /* when to look in the inbox again */

static void ui_runtime_path(char *out, size_t size, const char *name)
{
    const char *dir = getenv("XDG_RUNTIME_DIR");

    snprintf(out, size, "%s/%s", (dir && *dir) ? dir : "/tmp", name);
}

/* Returns 1 if we are the only player, 0 if another one is already running */
static int ui_take_lock(void)
{
    char lock[1024];

    ui_runtime_path(lock, sizeof(lock), "ffplay-custom.lock");
    ui_runtime_path(ui_inbox_path, sizeof(ui_inbox_path), "ffplay-custom.inbox");
    ui_lock_fd = open(lock, O_CREAT | O_RDWR, 0600);
    if (ui_lock_fd < 0)
        return 1;                   /* cannot lock: just carry on as the only player */
    fcntl(ui_lock_fd, F_SETFD, FD_CLOEXEC);     /* the file dialogs must not keep the lock */
    if (flock(ui_lock_fd, LOCK_EX | LOCK_NB) != 0)
        return 0;
    unlink(ui_inbox_path);          /* forget anything left over from an earlier run */
    return 1;
}

/* Leave a command for the running player: 'o' = open now, 'a' = add to the queue */
static void ui_inbox_send(char cmd, const char *path)
{
    FILE *f = fopen(ui_inbox_path, "a");

    if (!f)
        return;
    fprintf(f, "%c%s\n", cmd, path);
    fclose(f);
}

/* Read what the other launches and the file dialogs left in the inbox.
   is = the stream playing now, or NULL on the idle screen. */
static void ui_inbox_tick(VideoState *is)
{
    char work[1100], line[PATH_MAX + 2];
    FILE *f;
    int opened = 0;

    if (av_gettime_relative() < ui_inbox_next)
        return;
    ui_inbox_next = av_gettime_relative() + 300000;

    snprintf(work, sizeof(work), "%s.work", ui_inbox_path);
    if (rename(ui_inbox_path, work) != 0)
        return;                     /* nothing in the inbox */
    f = fopen(work, "r");
    if (!f)
        return;
    while (fgets(line, sizeof(line), f)) {
        line[strcspn(line, "\n")] = 0;
        if (!line[0] || !line[1])
            continue;
        if (line[0] == 'o' && !opened && !is) {
            queue_clear();          /* nothing is playing: open now, with a fresh queue */
            opened = 1;
        }                           /* while something plays, an 'o' is added to the queue like an 'a' */
        if (line[0] == 'o' || line[0] == 'a') {
            queue_add_path(line + 1);
        } else if (line[0] == 'n') {            /* v48: play next: it goes right after the item that plays now */
            static int pn_pos = -2, pn_cnt = 0;
            int before = q_count, k, base;

            queue_add_path(line + 1);
            if (q_pos != pn_pos) {              /* the item changed: a new run of "next" items starts */
                pn_pos = q_pos;
                pn_cnt = 0;
            }
            base = FFMAX(q_pos, -1) + 1 + pn_cnt;   /* after the ones already put there, so they play in the order chosen */
            for (k = 0; k < q_count - before; k++)
                queue_move(before + k, FFMIN(base + k, before + k));
            pn_cnt += q_count - before;
        }
    }
    fclose(f);
    unlink(work);

    /* Open now: stop what is playing, so the new queue starts from its first item */
    if (opened && is) {
        SDL_Event ev;

        ev.type = FF_QUIT_EVENT;
        ev.user.data1 = is;
        SDL_PushEvent(&ev);
    }
}

/* Close the current stream so the main loop can go on to the next queue item */
static void ui_end_stream(VideoState *is)
{
    ui_session_volume = is->audio_volume;   /* the next item starts at this volume */
    volume_save(is->audio_volume);
    stream_close(is);
    SDL_FlushEvent(FF_QUIT_EVENT);          /* drop a leftover end-of-file event */
    queue_reap();                           /* no stream is running: removed names can go */
    ui_seek_want = 0;
    ui_hover = 0;
    ui_drag = 0;
}

#include <SDL_syswm.h>
#include <dlfcn.h>

/* ----- file dialogs (zenity), run in a thread so the player keeps working ----- */
typedef struct {
    int type;
    unsigned long serial;
    int send_event;
    void *display;
    unsigned long window;
    unsigned long message_type;
    int format;
    long l[5];
} UiXCM3;

static SDL_atomic_t ui_pick_busy;       /* 1 while a file dialog is open */
static unsigned long ui_pick_xid = 0;   /* v42: our window (X11), the one the dialog belongs to */
static long ui_pick_pid = 0;            /* v42: the process of the dialog */

/* v42: zenity 4 ignores --attach, so on X11 the dialog's window is found by its process, made a child of ours (WM_TRANSIENT_FOR),
   and asked to come to the front: the window manager keeps a dialog above the window it belongs to, even when that window is on
   top or fills the screen. Nothing here can fail loudly: if the window is not found within 6 seconds, the dialog is left alone. */
static int ui_pick_attach_thread(void *arg)
{
    void *xl = dlopen("libX11.so.6", RTLD_LAZY);
    void *(*x_open)(const char *);
    int (*x_close)(void *);
    unsigned long (*x_atom)(void *, const char *, int);
    unsigned long (*x_root)(void *);
    int (*x_get)(void *, unsigned long, unsigned long, long, long, int, unsigned long, unsigned long *, int *, unsigned long *,
                 unsigned long *, unsigned char **);
    int (*x_free)(void *);
    int (*x_trans)(void *, unsigned long, unsigned long);
    int (*x_send)(void *, unsigned long, int, long, void *);
    int (*x_flush)(void *);
    void *dpy;
    unsigned long root, a_list, a_pid, a_act;
    int t;

    (void)arg;
    if (!xl || !ui_pick_xid || ui_pick_pid <= 0)
        return 0;
    *(void **)&x_open = dlsym(xl, "XOpenDisplay");
    *(void **)&x_close = dlsym(xl, "XCloseDisplay");
    *(void **)&x_atom = dlsym(xl, "XInternAtom");
    *(void **)&x_root = dlsym(xl, "XDefaultRootWindow");
    *(void **)&x_get = dlsym(xl, "XGetWindowProperty");
    *(void **)&x_free = dlsym(xl, "XFree");
    *(void **)&x_trans = dlsym(xl, "XSetTransientForHint");
    *(void **)&x_send = dlsym(xl, "XSendEvent");
    *(void **)&x_flush = dlsym(xl, "XFlush");
    if (!x_open || !x_close || !x_atom || !x_root || !x_get || !x_free || !x_trans || !x_send || !x_flush)
        return 0;
    dpy = x_open(NULL);                         /* a connection of its own: nothing is shared with SDL's */
    if (!dpy)
        return 0;
    root = x_root(dpy);
    a_list = x_atom(dpy, "_NET_CLIENT_LIST", 0);
    a_pid = x_atom(dpy, "_NET_WM_PID", 0);
    a_act = x_atom(dpy, "_NET_ACTIVE_WINDOW", 0);
    for (t = 0; t < 60; t++) {
        unsigned long type, n = 0, after, i;
        int fmt;
        unsigned char *data = NULL;
        int done = 0;

        SDL_Delay(100);
        if (x_get(dpy, root, a_list, 0, 4096, 0, 33 /* XA_WINDOW */, &type, &fmt, &n, &after, &data) != 0 || !data)
            continue;
        for (i = 0; i < n && !done; i++) {
            unsigned long w = ((unsigned long *)data)[i], tn = 0, ta, tb;
            int tf;
            unsigned char *pd = NULL;

            if (x_get(dpy, w, a_pid, 0, 1, 0, 6 /* XA_CARDINAL */, &ta, &tf, &tn, &tb, &pd) == 0 && pd) {
                if (tn == 1 && *(unsigned long *)pd == (unsigned long)ui_pick_pid) {
                    UiXCM3 ev;

                    x_trans(dpy, w, ui_pick_xid);       /* the dialog belongs to our window */
                    memset(&ev, 0, sizeof(ev));
                    ev.type = 33;                       /* ClientMessage: _NET_ACTIVE_WINDOW */
                    ev.display = dpy;
                    ev.window = w;
                    ev.message_type = a_act;
                    ev.format = 32;
                    ev.l[0] = 2;                        /* from a pager: the window manager brings it to the front */
                    x_send(dpy, root, 0, (1L << 20) | (1L << 19), &ev);
                    x_flush(dpy);
                    done = 1;
                }
                x_free(pd);
            }
        }
        x_free(data);
        if (done)
            break;
    }
    x_close(dpy);
    return 0;
}

static int ui_pick_thread(void *arg)
{
    int item = (int)(intptr_t)arg, first = 1;
    const char *cmd;
    char what;
    char line[PATH_MAX + 2];
    FILE *p;
    int status;

    if (item == 2) {            /* Add to Queue... (one or more files) */
        cmd = "echo $$; exec zenity --file-selection --multiple --separator='\\n' --title='Add to Queue' 2>/dev/null";
        what = 'a';
    } else {                    /* Open Media: one dialog for files and folders */
        cmd = "echo $$; exec zenity --file-selection --title='Open Media' 2>/dev/null";
        what = 'o';
    }

    p = popen(cmd, "r");
    if (p) {
        while (fgets(line, sizeof(line), p)) {
            line[strcspn(line, "\n")] = 0;
            if (first) {                        /* the first line is the process number of the dialog (v42) */
                SDL_Thread *at;

                first = 0;
                ui_pick_pid = atol(line);
                at = SDL_CreateThread(ui_pick_attach_thread, "dialog on top", NULL);
                if (at)
                    SDL_DetachThread(at);
                continue;
            }
            if (line[0])
                ui_inbox_send(what, line);
        }
        status = pclose(p);
        if (status != -1 && ((status >> 8) & 0xff) == 127)
            fprintf(stderr, "ffplay-custom: zenity is needed for the file dialogs (sudo apt install zenity)\n");
    }
    SDL_AtomicSet(&ui_pick_busy, 0);
    return 0;
}

static void ui_pk_start(int item);
static void ui_pick_start_zenity(int item);

static void ui_pick_start(int item)
{
    if (cfg_picker)
        ui_pk_start(item);                      /* v44: our own picker */
    else
        ui_pick_start_zenity(item);
}

static void ui_pick_start_zenity(int item)
{
    SDL_Thread *t;
    SDL_SysWMinfo info;

    if (!SDL_AtomicCAS(&ui_pick_busy, 0, 1))
        return;                 /* a dialog is already open */
    ui_pick_xid = 0;
    SDL_VERSION(&info.version);
    if (cur_tab->window && SDL_GetWindowWMInfo(cur_tab->window, &info) && info.subsystem == SDL_SYSWM_X11)
        ui_pick_xid = (unsigned long)info.info.x11.window;      /* X11 only: Wayland has no way to ask for this */
    t = SDL_CreateThread(ui_pick_thread, "file dialog", (void *)(intptr_t)item);
    if (t)
        SDL_DetachThread(t);
    else
        SDL_AtomicSet(&ui_pick_busy, 0);
}

/* ----- the menu: right-click panel while playing, next to the logo on the idle screen ----- */
#define UI_MENU_SCALE 2         /* text size: 2 = twice the 8x16 font */
static int ui_menu_rowh = 44;           /* height of one menu row: smaller when the window is short */
#define UI_MENU_ROW ui_menu_rowh

#define UI_MENU_ITEMS 5         /* rows in the menu (v91: Playback is the fifth id; it is shown after Media Info) */
#define UI_MENU_ICW 32          /* room for the icon before the name of a row */
#define UI_ROW_OPEN  0          /* v52: Open Media: files and folders are chosen in the picker */
#define UI_ROW_QUEUE 1
#define UI_ROW_INFO  2
#define UI_ROW_QUIT  3          /* v87: reads Close tab while several tabs are open */
#define UI_ROW_PLAY  4          /* v91: Playback (tabs layout only for now: it holds the options of the tab) */

static const char *ui_menu_label[UI_MENU_ITEMS] = { "Open Media", "Queue", "Media Info", "Quit", "Playback" };
static int ui_idle = 0;         /* 1 while the idle screen is showing */
static int ui_menu_open = 0;    /* 1 while the right-click menu is showing */
static int ui_menu_x, ui_menu_y;    /* where the right-click menu was opened */
static int ui_menu_hover = -1;  /* menu row under the mouse (-1 = none) */
static int ui_q_open = 0;       /* 1 while the queue panel is showing beside the menu */
static int ui_q_scroll = 0;     /* first queue item shown in the panel */
static double ui_q_off = 0.0;   /* rows the list is still sliding after a scroll, so it glides instead of jumping */
static int ui_q_last_scroll = -1;
static int64_t ui_q_off_t = 0;
static int ui_q_drag = -1;      /* queue item being dragged (-1 = none) */
static int ui_q_press = -1;     /* v37: a row the mouse went down on: a click plays it, a drag moves it */
static int ui_q_press_x = 0, ui_q_press_y = 0;
static VideoState *ui_q_press_is = NULL;
static int ui_q_drag_y = 0;     /* mouse height while dragging */
static int ui_info_open = 0;    /* 1 while the Media Info panel is showing beside the menu */
static int ui_info_mode = 0;    /* v90: what that side panel is: 0 = Media Info, 1 = Playback (it opens, hovers and closes the same way) */
static int ui_q_reveal = 0;     /* 1 = the queue panel was just opened: scroll to the playing item */
static int ui_ctx_open = 0;     /* 1 while the right-click menu of a queue item is showing */
static int ui_ctx_x, ui_ctx_y;  /* where it was opened */
static int ui_ctx_hover = -1;   /* its row under the mouse */
static char *ui_ctx_name = NULL;    /* the queue item it is for */
static int ui_xf_anim = 0;
static int ui_chip_anim = 0;            /* 1 = it is still gliding */
static int ui_q_hover_kind = 0;     /* what the mouse is over in the queue panel (UI_Q_NONE ...) */
static int ui_q_hover_idx = -1;     /* ... and which item or choice */
static int64_t ui_menu_anim_t0 = 0; /* when the popup menu opened (its rows fade in from then) */
static int64_t ui_q_anim_t0 = 0;    /* when the queue panel opened (its rows fade in from then) */
static int64_t ui_menu_last_move = 0;      /* when the mouse last moved over the popup menu */
static int ui_q_autoscroll(void);
static VideoState *ui_menu_stream = NULL;   /* the stream the menu is drawn over (NULL = idle screen) */

/* Draw text bigger: every pixel of the 8x16 font becomes a scale x scale square */
static void ui_text_big(int x, int y, const char *s, int scale)
{
    for (; *s; s++, x += 8 * scale) {
        const uint8_t *glyph = avpriv_vga16_font + (uint8_t)*s * 16;
        int row, col;

        for (row = 0; row < 16; row++)
            for (col = 0; col < 8; col++)
                if (glyph[row] & (0x80 >> col)) {
                    SDL_Rect px = { x + col * scale, y + row * scale, scale, scale };

                    SDL_RenderFillRect(renderer, &px);
                }
    }
}

/* The logo: a round badge in the bar color with a white play triangle */
static void ui_logo(int cx, int cy, int size)
{
    SDL_Rect disc = { cx - size / 2, cy - size / 2, size, size };
    int tri_h = size / 2;
    int tri_w = size * 2 / 5;
    int x0 = cx - tri_w / 3;        /* a little to the left, so it looks centered */
    int row;

    SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 255);
    ui_pill(&disc);                 /* a square pill is a circle */
    SDL_SetRenderDrawColor(renderer, 240, 240, 240, 255);
    for (row = 0; row < tri_h; row++) {
        /* widest in the middle row, a point at the top and bottom */
        double t = 1.0 - fabs(2.0 * row / (tri_h - 1) - 1.0);
        SDL_Rect line = { x0, cy - tri_h / 2 + row, (int)(tri_w * t), 1 };

        if (line.w > 0)
            SDL_RenderFillRect(renderer, &line);
    }
}

/* ---- sharp text (SDL2_ttf), frosted glass and the Preferences panel ---- */
#include <SDL_ttf.h>
#include <time.h>

/* ----- sharp text ----- */
#define UI_FONTS_MAX 32     /* v80: was 8; a size past the limit was drawn with the pixel font */
#define UI_TEXT_CACHE 320
static int ui_ttf_state = 0;            /* 0 = not tried yet, 1 = working, -1 = not available */
static char ui_font_path[512];
static struct { int px; TTF_Font *font; } ui_fonts[UI_FONTS_MAX];
static struct { char s[96]; int px; SDL_Texture *tex; int w, h; } ui_tc[UI_TEXT_CACHE];
static int ui_tc_next = 0;

/* Find a font file and start SDL_ttf. If anything fails we keep using the pixel font. */
static void ui_ttf_init(void)
{
    static const char *fallbacks[] = { "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                                       "/usr/share/fonts/TTF/DejaVuSans.ttf", NULL };
    char path[512] = "";
    FILE *p;
    int i;

    ui_ttf_state = -1;
    if (TTF_Init() != 0)
        return;
    if (cfg_font[0])
        snprintf(path, sizeof(path), "%s", cfg_font);
    if (!path[0] || access(path, R_OK) != 0) {
        /* ask fontconfig for the system's default sans-serif font */
        path[0] = 0;
        p = popen("fc-match -f '%{file}' sans-serif 2>/dev/null", "r");
        if (p) {
            if (!fgets(path, sizeof(path), p))
                path[0] = 0;
            pclose(p);
        }
    }
    for (i = 0; fallbacks[i] && (!path[0] || access(path, R_OK) != 0); i++)
        snprintf(path, sizeof(path), "%s", fallbacks[i]);
    if (access(path, R_OK) != 0)
        return;
    snprintf(ui_font_path, sizeof(ui_font_path), "%s", path);
    ui_ttf_state = 1;
}

/* The font at a given pixel height (opened once, then kept) */
static TTF_Font *ui_font(int px)
{
    int i;

    if (ui_ttf_state == 0)
        ui_ttf_init();
    if (ui_ttf_state < 0)
        return NULL;
    for (i = 0; i < UI_FONTS_MAX && ui_fonts[i].font; i++)
        if (ui_fonts[i].px == px)
            return ui_fonts[i].font;
    if (i == UI_FONTS_MAX)
        return NULL;
    ui_fonts[i].font = TTF_OpenFont(ui_font_path, px);
    if (!ui_fonts[i].font) {
        ui_ttf_state = -1;
        return NULL;
    }
    TTF_SetFontHinting(ui_fonts[i].font, TTF_HINTING_LIGHT);    /* v63: slight hinting, the way desktop apps draw text: no extra sharpening */
    TTF_SetFontKerning(ui_fonts[i].font, 1);
    ui_fonts[i].px = px;
    return ui_fonts[i].font;
}

/* A texture with the text drawn in white (kept in a small cache). NULL if there is no font. */
static SDL_Texture *ui_text_tex(const char *s, int px, int *w, int *h)
{
    TTF_Font *font = ui_font(px);
    SDL_Color white = { 255, 255, 255, 255 };
    SDL_Surface *surf;
    int i;

    if (!font || !*s)
        return NULL;
    for (i = 0; i < UI_TEXT_CACHE; i++)
        if (ui_tc[i].tex && ui_tc[i].px == px && !strcmp(ui_tc[i].s, s)) {
            *w = ui_tc[i].w;
            *h = ui_tc[i].h;
            return ui_tc[i].tex;
        }
    surf = TTF_RenderUTF8_Blended(font, s, white);
    if (!surf)
        return NULL;
    i = ui_tc_next;
    ui_tc_next = (ui_tc_next + 1) % UI_TEXT_CACHE;
    if (ui_tc[i].tex)
        SDL_DestroyTexture(ui_tc[i].tex);
    ui_tc[i].tex = SDL_CreateTextureFromSurface(renderer, surf);
    snprintf(ui_tc[i].s, sizeof(ui_tc[i].s), "%s", s);
    ui_tc[i].px = px;
    ui_tc[i].w = *w = surf->w;
    ui_tc[i].h = *h = surf->h;
    SDL_FreeSurface(surf);
    return ui_tc[i].tex;
}

/* Width of a text in pixels */
static int ui_text_width(const char *s, int px)
{
    int w = 0, h = 0;
    TTF_Font *font = ui_font(px);

    if (font && TTF_SizeUTF8(font, s, &w, &h) == 0)
        return w;
    return (int)strlen(s) * 8 * (px < 20 ? 1 : 2);      /* pixel font */
}

/* Draw text with its left edge at x and its middle at cy. px = text height in pixels. */
static void ui_label(int x, int cy, const char *s, int px, int r, int g, int b, int a)
{
    int w = 0, h = 0;
    SDL_Texture *tex = ui_text_tex(s, px, &w, &h);
    SDL_Rect dst;

    a = (int)(a * ui_fade);

    if (!tex) {
        /* no font available: use the pixel font */
        SDL_SetRenderDrawColor(renderer, r, g, b, a);
        if (px < 20)
            ui_text(x, cy - 8, s);
        else
            ui_text_big(x, cy - 16, s, 2);
        return;
    }
    dst.x = x;
    dst.y = cy - h / 2;
    dst.w = w;
    dst.h = h;
    ui_ink(&r, &g, &b);                         /* dark text on the light glass */
    SDL_SetTextureColorMod(tex, r, g, b);
    SDL_SetTextureAlphaMod(tex, a);
    SDL_RenderCopy(renderer, tex, NULL, &dst);
}

/* Draw text with its middle at cx */
static void ui_label_c(int cx, int cy, const char *s, int px, int r, int g, int b, int a)
{
    ui_label(cx - ui_text_width(s, px) / 2, cy, s, px, r, g, b, a);
}

/* v47: the same, grown by sc around its own centre (1.0 = as it is): the pop of a choice under the mouse */
static void ui_label_cs(int cx, int cy, const char *s, int px, int r, int g, int b, int a, double sc)
{
    int w = 0, h = 0;
    SDL_Texture *tex;
    SDL_Rect dst;

    tex = sc > 1.004 ? ui_text_tex(s, px, &w, &h) : NULL;
    if (!tex) {
        ui_label_c(cx, cy, s, px, r, g, b, a);
        return;
    }
    a = (int)(a * ui_fade);
    dst.w = (int)(w * sc + 0.5);
    dst.h = (int)(h * sc + 0.5);
    dst.x = cx - dst.w / 2;
    dst.y = cy - dst.h / 2;
    ui_ink(&r, &g, &b);                         /* dark text on the light glass */
    SDL_SetTextureColorMod(tex, r, g, b);
    SDL_SetTextureAlphaMod(tex, a);
    SDL_RenderCopy(renderer, tex, NULL, &dst);
}

/* ----- line icons -----
   Thin single-line icons for the menus. Each one is a few strokes (lines and arcs) on a 24 x 24 grid, drawn once for each size
   into a small texture with smooth edges, and tinted when it is drawn. */
enum { UI_IC_OPEN, UI_IC_FOLDER, UI_IC_FILE, UI_IC_QUEUE, UI_IC_INFO, UI_IC_GEAR, UI_IC_POWER, UI_IC_TRASH, UI_IC_MOON,
       UI_IC_FADE, UI_IC_SKIP, UI_IC_VOLUME, UI_IC_EYE, UI_IC_EXPAND, UI_IC_DROP, UI_IC_BOOKMARK, UI_IC_EXIT, UI_IC_MOUSE,
       UI_IC_CHEV_R, UI_IC_CHEV_D, UI_IC_CHEV_U, UI_IC_X,
       UI_IC_CHEV_L,
       UI_IC_GRID, UI_IC_LIST, UI_IC_SEARCH, UI_IC_ARR_L, UI_IC_ARR_R, UI_IC_ARR_U, UI_IC_EJECT,
       UI_IC_ARW_L, UI_IC_ARW_R, UI_IC_ARW_U, UI_IC_ARW_D, UI_IC_PLAY,
       UI_IC_TRI_R, UI_IC_TRI_D, UI_IC_VIDEO, UI_IC_MUSIC, UI_IC_USB, UI_IC_DISK, UI_IC_PLAYLIST, UI_IC_PLNEW,      /* v54 */
       UI_IC_TSIZE,                             /* v76 */
       UI_IC_N };
#define UI_IC_MAXS 80
typedef struct { float a, b, c, d, e, f; int arc; } UiStroke;       /* a line (a,b to c,d) or an arc (centre a,b, radius c, angles e to f) */
static UiStroke ui_is[UI_IC_MAXS];
static int ui_is_n;

static void ic_seg(float x0, float y0, float x1, float y1)
{
    UiStroke *s;

    if (ui_is_n >= UI_IC_MAXS)
        return;
    s = &ui_is[ui_is_n++];
    s->a = x0; s->b = y0; s->c = x1; s->d = y1; s->e = s->f = 0.0f; s->arc = 0;
}

static void ic_arc(float cx, float cy, float r, float a0, float a1)
{
    UiStroke *s;

    if (ui_is_n >= UI_IC_MAXS)
        return;
    s = &ui_is[ui_is_n++];
    s->a = cx; s->b = cy; s->c = r; s->d = 0.0f; s->e = a0; s->f = a1; s->arc = 1;
}

static void ic_poly(const float *p, int n, int closed)
{
    int i;

    for (i = 0; i + 1 < n; i++)
        ic_seg(p[i * 2], p[i * 2 + 1], p[i * 2 + 2], p[i * 2 + 3]);
    if (closed && n > 2)
        ic_seg(p[(n - 1) * 2], p[(n - 1) * 2 + 1], p[0], p[1]);
}

static void ic_rrect(float x, float y, float w, float h, float r)
{
    ic_seg(x + r, y, x + w - r, y);
    ic_seg(x + w, y + r, x + w, y + h - r);
    ic_seg(x + r, y + h, x + w - r, y + h);
    ic_seg(x, y + r, x, y + h - r);
    ic_arc(x + r, y + r, r, 180, 270);
    ic_arc(x + w - r, y + r, r, 270, 360);
    ic_arc(x + w - r, y + h - r, r, 0, 90);
    ic_arc(x + r, y + h - r, r, 90, 180);
}

/* v54: a solid triangle, made of thin lines one under the other (the drawing has no fill, only strokes) */
static void ic_tri_fill(float x0, float y0, float x1, float y1, float x2, float y2)
{
    float px[3] = { x0, x1, x2 }, py[3] = { y0, y1, y2 };
    float ymin = FFMIN3(y0, y1, y2), ymax = FFMAX3(y0, y1, y2), y;
    int i;

    for (y = ymin; y <= ymax + 0.0001f; y += 0.7f) {
        float lo = 1e9f, hi = -1e9f;

        for (i = 0; i < 3; i++) {
            float xa = px[i], ya = py[i], xb = px[(i + 1) % 3], yb = py[(i + 1) % 3], x;

            if (ya == yb || y < FFMIN(ya, yb) || y > FFMAX(ya, yb))
                continue;
            x = xa + (y - ya) * (xb - xa) / (yb - ya);
            lo = FFMIN(lo, x);
            hi = FFMAX(hi, x);
        }
        if (hi >= lo)
            ic_seg(lo, y, hi, y);
    }
}

static void ui_icon_build(int id)
{
    ui_is_n = 0;
    switch (id) {
    case UI_IC_OPEN: {                          /* an open folder */
        static const float back[] = { 19, 11.5f, 19, 9, 11.2f, 9, 9, 6.5f, 3, 6.5f, 3, 19 };
        static const float front[] = { 3, 19, 6.2f, 12, 22, 12, 18.8f, 19 };

        ic_poly(back, 6, 0);
        ic_poly(front, 4, 0);
        ic_seg(3, 19, 18.8f, 19);
        break;
    }
    case UI_IC_FOLDER: {
        static const float f[] = { 3, 6.5f, 9, 6.5f, 11.2f, 9, 21, 9, 21, 19, 3, 19 };

        ic_poly(f, 6, 1);
        break;
    }
    case UI_IC_FILE: {
        static const float f[] = { 6, 3, 14, 3, 19, 8, 19, 21, 6, 21 };
        static const float fold[] = { 14, 3, 14, 8, 19, 8 };

        ic_poly(f, 5, 1);
        ic_poly(fold, 3, 0);
        break;
    }
    case UI_IC_QUEUE:
        ic_seg(9, 7, 20, 7);
        ic_seg(9, 12, 20, 12);
        ic_seg(9, 17, 20, 17);
        ic_seg(4, 7, 4.3f, 7);
        ic_seg(4, 12, 4.3f, 12);
        ic_seg(4, 17, 4.3f, 17);
        break;
    case UI_IC_INFO:
        ic_arc(12, 12, 9, 0, 360);
        ic_seg(12, 11, 12, 17);
        ic_seg(12, 7.6f, 12, 7.7f);
        break;
    case UI_IC_GEAR: {
        static const float da[4] = { -15.0f, -9.0f, 9.0f, 15.0f }, dr[4] = { 7.3f, 9.6f, 9.6f, 7.3f };
        float pts[8 * 4 * 2];
        int k, j, n = 0;

        for (k = 0; k < 8; k++)
            for (j = 0; j < 4; j++) {
                float an = (k * 45.0f + da[j]) * 3.14159265f / 180.0f;

                pts[n++] = 12.0f + dr[j] * cosf(an);
                pts[n++] = 12.0f + dr[j] * sinf(an);
            }
        ic_poly(pts, 32, 1);
        ic_arc(12, 12, 3.2f, 0, 360);
        break;
    }
    case UI_IC_POWER:
        ic_arc(12, 13.2f, 7.6f, -50, 230);
        ic_seg(12, 3.5f, 12, 12);
        break;
    case UI_IC_TRASH: {
        static const float lid[] = { 9, 6.5f, 9, 4, 15, 4, 15, 6.5f };
        static const float body[] = { 6, 6.5f, 7, 20, 17, 20, 18, 6.5f };

        ic_seg(4, 6.5f, 20, 6.5f);
        ic_poly(lid, 4, 0);
        ic_poly(body, 4, 0);
        ic_seg(10, 10.5f, 10, 16);
        ic_seg(14, 10.5f, 14, 16);
        break;
    }
    case UI_IC_CHEV_R:                          /* v45: a soft curve, no corner: an arc with round ends */
        ic_arc(7.5f, 12, 7, -60, 60);
        break;
    case UI_IC_CHEV_L:                          /* v49: the mirror of the right one (Back in the picker) */
        ic_arc(16.5f, 12, 7, 120, 240);
        break;
    case UI_IC_CHEV_D:
        ic_arc(12, 7.5f, 7, 30, 150);
        break;
    case UI_IC_CHEV_U:
        ic_arc(12, 16.5f, 7, 210, 330);
        break;
    case UI_IC_TSIZE:                           /* v76: the tile size: a small square beside a large one, on one bottom line */
        ic_rrect(3, 14, 5.5f, 5.5f, 1.4f);
        ic_rrect(11, 9, 10.5f, 10.5f, 2.2f);
        break;
    case UI_IC_GRID:                            /* v50: four soft squares */
        ic_rrect(4, 4, 6.5f, 6.5f, 1.8f);
        ic_rrect(13.5f, 4, 6.5f, 6.5f, 1.8f);
        ic_rrect(4, 13.5f, 6.5f, 6.5f, 1.8f);
        ic_rrect(13.5f, 13.5f, 6.5f, 6.5f, 1.8f);
        break;
    case UI_IC_LIST:                            /* three lines with a dot each */
        ic_seg(4.5f, 7, 5, 7);
        ic_seg(4.5f, 12, 5, 12);
        ic_seg(4.5f, 17, 5, 17);
        ic_seg(9, 7, 20, 7);
        ic_seg(9, 12, 20, 12);
        ic_seg(9, 17, 20, 17);
        break;
    case UI_IC_ARR_L:                           /* an arrow with a soft head: a line and a curve, no corners */
        ic_seg(19, 12, 6.5f, 12);
        ic_arc(12.5f, 12, 7, 140, 220);
        break;
    case UI_IC_ARR_R:
        ic_seg(5, 12, 17.5f, 12);
        ic_arc(11.5f, 12, 7, -40, 40);
        break;
    case UI_IC_ARR_U:
        ic_seg(12, 19, 12, 6.5f);
        ic_arc(12, 12.5f, 7, 230, 310);
        break;
    case UI_IC_EJECT:                           /* v51: a triangle over a bar */
        ic_seg(12, 5.5f, 19, 14.5f);
        ic_seg(19, 14.5f, 5, 14.5f);
        ic_seg(5, 14.5f, 12, 5.5f);
        ic_seg(5.5f, 18.5f, 18.5f, 18.5f);
        break;
    case UI_IC_ARW_L:                           /* v52: sharp arrows, for the picker only */
        ic_seg(20, 12, 5, 12);
        ic_seg(11, 6, 5, 12);
        ic_seg(5, 12, 11, 18);
        break;
    case UI_IC_ARW_R:
        ic_seg(4, 12, 19, 12);
        ic_seg(13, 6, 19, 12);
        ic_seg(19, 12, 13, 18);
        break;
    case UI_IC_ARW_U:
        ic_seg(12, 20, 12, 5);
        ic_seg(6, 11, 12, 5);
        ic_seg(12, 5, 18, 11);
        break;
    case UI_IC_ARW_D:
        ic_seg(12, 4, 12, 19);
        ic_seg(6, 13, 12, 19);
        ic_seg(12, 19, 18, 13);
        break;
    case UI_IC_PLAY: {                              /* a solid triangle for the play buttons */
        int k;

        for (k = 0; k < 12; k++) {
            float x = 8.0f + k, y0 = 5.0f + k * 7.0f / 11.0f, y1 = 19.0f - k * 7.0f / 11.0f;

            ic_seg(x, y0, x, y1);
        }
        break;
    }
    case UI_IC_TRI_R: {                         /* v54: a solid arrow head for the drop downs: no line, no outline */
        int k;

        for (k = 0; k < 10; k++) {
            float x = 8.4f + k * 0.85f, hh = 5.0f * (1.0f - k / 10.5f);

            ic_seg(x, 12.0f - hh, x, 12.0f + hh);
        }
        break;
    }
    case UI_IC_TRI_D: {
        int k;

        for (k = 0; k < 10; k++) {
            float y = 8.4f + k * 0.85f, hh = 5.0f * (1.0f - k / 10.5f);

            ic_seg(12.0f - hh, y, 12.0f + hh, y);
        }
        break;
    }
    case UI_IC_VIDEO:                           /* a screen with a solid play mark */
        ic_rrect(3, 5, 18, 14, 3.4f);
        ic_tri_fill(10.4f, 9.6f, 10.4f, 14.4f, 14.8f, 12.0f);
        break;
    case UI_IC_MUSIC: {                         /* one note: a solid head, a stem and a flag */
        static const float flag[] = { 10.9f, 4.6f, 13.6f, 5.6f, 15.8f, 7.6f, 16.6f, 10.4f };

        ic_arc(8.4f, 17.4f, 1.0f, 0, 360);
        ic_arc(8.4f, 17.4f, 2.1f, 0, 360);
        ic_seg(10.9f, 16.6f, 10.9f, 4.6f);
        ic_poly(flag, 4, 0);
        break;
    }
    case UI_IC_USB:                             /* an external drive: the box with its plug */
        ic_rrect(2.5f, 7.5f, 13.5f, 9, 2.8f);
        ic_seg(16, 10.2f, 21, 10.2f);
        ic_seg(16, 13.8f, 21, 13.8f);
        ic_seg(21, 10.2f, 21, 13.8f);
        ic_arc(6.3f, 12, 0.5f, 0, 360);
        break;
    case UI_IC_DISK:                            /* a drive inside the computer: a flat box with a light */
        ic_rrect(3, 7, 18, 10, 3.2f);
        ic_seg(6.5f, 12, 11, 12);
        ic_arc(17.2f, 12, 0.5f, 0, 360);
        break;
    case UI_IC_PLAYLIST:                        /* lines with a solid play mark */
        ic_seg(4, 6.5f, 20, 6.5f);
        ic_seg(4, 11.5f, 12.5f, 11.5f);
        ic_seg(4, 16.5f, 12.5f, 16.5f);
        ic_tri_fill(15.6f, 13.6f, 15.6f, 19.4f, 19.6f, 16.5f);
        break;
    case UI_IC_PLNEW:                           /* lines with a plus: a new playlist */
        ic_seg(4, 6.5f, 20, 6.5f);
        ic_seg(4, 11.5f, 12.5f, 11.5f);
        ic_seg(4, 16.5f, 10.5f, 16.5f);
        ic_seg(17, 13, 17, 20);
        ic_seg(13.5f, 16.5f, 20.5f, 16.5f);
        break;
    case UI_IC_SEARCH:
        ic_arc(10.5f, 10.5f, 6.5f, 0, 360);
        ic_seg(15.5f, 15.5f, 20, 20);
        break;
    case UI_IC_X:
        ic_seg(7, 7, 17, 17);
        ic_seg(17, 7, 7, 17);
        break;
    case UI_IC_MOON:
        ic_arc(12, 12, 9, 5, 265);
        ic_arc(16.85f, 7.15f, 7, 53.7f, 216.3f);
        break;
    case UI_IC_FADE:                            /* two circles that overlap: one fades into the other */
        ic_arc(9, 12, 6.5f, 0, 360);
        ic_arc(15, 12, 6.5f, 0, 360);
        break;
    case UI_IC_SKIP: {
        static const float t[] = { 6, 5.5f, 16, 12, 6, 18.5f };

        ic_poly(t, 3, 1);
        ic_seg(19, 5.5f, 19, 18.5f);
        break;
    }
    case UI_IC_VOLUME: {
        static const float s[] = { 4, 9.5f, 8, 9.5f, 13, 5.5f, 13, 18.5f, 8, 14.5f, 4, 14.5f };

        ic_poly(s, 6, 1);
        ic_arc(13, 12, 5, -48, 48);
        ic_arc(13, 12, 8.5f, -48, 48);
        break;
    }
    case UI_IC_EYE:
        ic_arc(12, 17.45f, 10.95f, 209.8f, 330.2f);
        ic_arc(12, 6.55f, 10.95f, 29.8f, 150.2f);
        ic_arc(12, 12, 2.8f, 0, 360);
        break;
    case UI_IC_EXPAND: {
        static const float a[] = { 4, 9, 4, 4, 9, 4 }, b[] = { 15, 4, 20, 4, 20, 9 };
        static const float c[] = { 20, 15, 20, 20, 15, 20 }, d[] = { 9, 20, 4, 20, 4, 15 };

        ic_poly(a, 3, 0);
        ic_poly(b, 3, 0);
        ic_poly(c, 3, 0);
        ic_poly(d, 3, 0);
        break;
    }
    case UI_IC_DROP:
        ic_arc(12, 14.5f, 6.5f, -36.2f, 216.2f);
        ic_seg(12, 3.5f, 17.25f, 10.66f);
        ic_seg(12, 3.5f, 6.75f, 10.66f);
        break;
    case UI_IC_BOOKMARK: {
        static const float m[] = { 7, 3.5f, 17, 3.5f, 17, 20.5f, 12, 16.5f, 7, 20.5f };

        ic_poly(m, 5, 1);
        break;
    }
    case UI_IC_EXIT: {
        static const float br[] = { 10, 4, 4.5f, 4, 4.5f, 20, 10, 20 }, hd[] = { 16, 8, 20, 12, 16, 16 };

        ic_poly(br, 4, 0);
        ic_seg(9.5f, 12, 20, 12);
        ic_poly(hd, 3, 0);
        break;
    }
    case UI_IC_MOUSE:
        ic_rrect(6.5f, 3, 11, 18, 5.5f);
        ic_seg(12, 7, 12, 10.5f);
        break;
    }
}

static float ui_ic_dist(const UiStroke *s, float px, float py)
{
    if (!s->arc) {
        float vx = s->c - s->a, vy = s->d - s->b, wx = px - s->a, wy = py - s->b, l2 = vx * vx + vy * vy, t = 0.0f, dx, dy;

        if (l2 > 1e-6f)
            t = av_clipf((wx * vx + wy * vy) / l2, 0.0f, 1.0f);
        dx = wx - t * vx;
        dy = wy - t * vy;
        return sqrtf(dx * dx + dy * dy);
    } else {
        float dx = px - s->a, dy = py - s->b, rr = sqrtf(dx * dx + dy * dy), ang = atan2f(dy, dx) * 57.2957795f;
        float ex0, ey0, ex1, ey1, d0, d1;

        while (ang < s->e)
            ang += 360.0f;
        while (ang >= s->e + 360.0f)
            ang -= 360.0f;
        if (ang <= s->f)
            return fabsf(rr - s->c);
        ex0 = s->a + s->c * cosf(s->e * 0.0174532925f);
        ey0 = s->b + s->c * sinf(s->e * 0.0174532925f);
        ex1 = s->a + s->c * cosf(s->f * 0.0174532925f);
        ey1 = s->b + s->c * sinf(s->f * 0.0174532925f);
        d0 = sqrtf((px - ex0) * (px - ex0) + (py - ey0) * (py - ey0));
        d1 = sqrtf((px - ex1) * (px - ex1) + (py - ey1) * (py - ey1));
        return FFMIN(d0, d1);
    }
}

/* The icon id at a pixel size, drawn the first time it is asked for */
static SDL_Texture *ui_icon_tex(int id, int size)
{
    static SDL_Texture *tex[UI_IC_N][4];
    static int sz[UI_IC_N][4];
    SDL_Surface *surf;
    int slot, x, y, k, free_slot = -1;
    const float hw = 0.88f;                     /* half the stroke width, in grid units */

    if (id < 0 || id >= UI_IC_N || size < 8 || size > 64)
        return NULL;
    for (slot = 0; slot < 4; slot++) {
        if (tex[id][slot] && sz[id][slot] == size)
            return tex[id][slot];
        if (!tex[id][slot] && free_slot < 0)
            free_slot = slot;
    }
    if (free_slot < 0) {
        free_slot = 0;
        SDL_DestroyTexture(tex[id][0]);
        tex[id][0] = NULL;
    }
    ui_icon_build(id);
    surf = SDL_CreateRGBSurfaceWithFormat(0, size, size, 32, SDL_PIXELFORMAT_ARGB8888);
    if (!surf)
        return NULL;
    for (y = 0; y < size; y++) {
        Uint32 *row = (Uint32 *)((Uint8 *)surf->pixels + y * surf->pitch);

        for (x = 0; x < size; x++) {
            float gx = (x + 0.5f) * 24.0f / size, gy = (y + 0.5f) * 24.0f / size, dmin = 1e9f, cov;

            for (k = 0; k < ui_is_n; k++) {
                float d = ui_ic_dist(&ui_is[k], gx, gy);

                if (d < dmin)
                    dmin = d;
            }
            cov = av_clipf((hw - dmin) * size / 24.0f + 0.5f, 0.0f, 1.0f);
            row[x] = ((Uint32)(cov * 255.0f + 0.5f) << 24) | 0x00FFFFFFu;
        }
    }
    tex[id][free_slot] = SDL_CreateTextureFromSurface(renderer, surf);
    SDL_FreeSurface(surf);
    if (!tex[id][free_slot])
        return NULL;
    sz[id][free_slot] = size;
    SDL_SetTextureBlendMode(tex[id][free_slot], SDL_BLENDMODE_BLEND);
    return tex[id][free_slot];
}

/* An icon with its left edge at x and its middle at cy */
static void ui_icon(int id, int x, int cy, int size, int r, int g, int b, int a)
{
    SDL_Texture *tex = ui_icon_tex(id, size);
    SDL_Rect dst;

    if (!tex)
        return;
    dst.x = x;
    dst.y = cy - size / 2;
    dst.w = size;
    dst.h = size;
    a = av_clip((int)(a * ui_fade), 0, 255);
    ui_ink(&r, &g, &b);                         /* dark on the light glass */
    SDL_SetTextureColorMod(tex, r, g, b);
    SDL_SetTextureAlphaMod(tex, a);
    SDL_RenderCopy(renderer, tex, NULL, &dst);
}

#define UI_POP 3.0                      /* how far a choice rises under the mouse, in pixels */
/* One step of the rise of a choice: v goes toward 1 while the mouse is on it and back to 0 after. Returns the eased value. */
static double ui_pop_step(double *v, int hot, double dt, int *moving)
{
    double g = hot ? 1.0 : 0.0;

    *v += (g - *v) * (1.0 - exp(-dt / 0.06));
    if (fabs(g - *v) < 0.01)
        *v = g;
    else if (moving)
        *moving = 1;
    return *v * *v * (3.0 - 2.0 * *v);
}

/* ----- rounded rectangles ----- */

/* How far in from the left and right edge a row of a rounded rectangle starts.
   The corner is a squircle, not a circle: it flows into the straight edge more gently. */
static int ui_rr_inset(int row, int h, int r)
{
    double dy;

    if (row < r)
        dy = r - row - 0.5;
    else if (row >= h - r)
        dy = row - (h - r) + 0.5;
    else
        return 0;
    return (int)(r - r * cbrt(1.0 - pow(dy / r, 3.0)) + 0.5);
}

/* Fill a rounded rectangle with the current draw color */
static void ui_rr_fill(const SDL_Rect *t, int r)
{
    SDL_Rect line;
    int row, inset;

    r = FFMIN(r, FFMIN(t->w, t->h) / 2);
    for (row = 0; row < t->h; row++) {
        inset = ui_rr_inset(row, t->h, r);
        line.x = t->x + inset;
        line.y = t->y + row;
        line.w = t->w - 2 * inset;
        line.h = 1;
        if (line.w > 0)
            SDL_RenderFillRect(renderer, &line);
    }
}

/* A soft shadow under a panel: a few rounded shapes, each a little bigger and fainter */
static void ui_shadow(const SDL_Rect *t, int r)
{
    SDL_Rect e;
    int i;

    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    for (i = ui_shadows_on ? 6 : 0; i >= 1; i--) {         /* the black shadow (skipped when the switch is off) */
        e.x = t->x - i * 3;
        e.y = t->y - i * 3 + 10;
        e.w = t->w + i * 6;
        e.h = t->h + i * 6;
        SDL_SetRenderDrawColor(renderer, 0, 0, 0, 7);
        ui_rr_fill(&e, r + i * 3);
    }
    for (i = 4; i >= 1; i--) {      /* a faint haze of light at the edge, in place of a line: the panel floats */
        e.x = t->x - i * 2;
        e.y = t->y - i * 2;
        e.w = t->w + i * 4;
        e.h = t->h + i * 4;
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 3);
        ui_rr_fill(&e, r + i * 2);
    }
}

/* ----- frosted glass ----- */
static SDL_Texture *ui_scene_tex = NULL;    /* the finished picture, so it can be blurred */
static SDL_Texture *ui_blur_tex[4];         /* the picture at 1/2, 1/4, 1/8 and 1/16 size */
static SDL_Texture *ui_blob_tex = NULL;     /* a tiny picture of glowing blobs (idle screen) */
static int ui_gw = 0, ui_gh = 0;            /* window size the textures were made for */

/* ----- the cover art backdrop -----
   While an audio file with embedded cover art plays, a field of the cover's own colors fills the window
   behind the picture. It is a soft mesh of 17 x 10 colored points: the colors come from the cover (averaged
   down to that size once per file), the points drift slowly, and the whole thing brightens and swells a
   little with the loudness of the music. */
#define UI_BD_W 17
#define UI_BD_H 10
static SDL_Texture *ui_bd_tex = NULL;           /* the cover, tiny, to read its colors from */
static SDL_Color ui_bd_col[UI_BD_H][UI_BD_W];
static char ui_bd_key[1024] = "";               /* the file the colors were taken from */
static float ui_bd_level = 0.0f;                /* the loudness, smoothed */

static SDL_Texture *ui_make_target(int w, int h);

/* Does this stream show cover art (a picture attached to an audio file)? */
static int ui_has_cover(VideoState *is)
{
    return is && is->video_st && (is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC) && is->vid_texture;
}

/* Average the cover down to one color per mesh point */
static void ui_cover_colors(VideoState *is, int flip)
{
    enum { TW = 192, TH = 108 };
    static uint32_t px[TW * TH];
    SDL_Texture *prev = SDL_GetRenderTarget(renderer);
    int i, j, x, y, ok = 0;

    memset(ui_bd_col, 0, sizeof(ui_bd_col));
    if (!ui_bd_tex)
        ui_bd_tex = ui_make_target(TW, TH);
    if (!ui_bd_tex)
        return;
    SDL_SetRenderTarget(renderer, ui_bd_tex);
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 255);
    SDL_RenderClear(renderer);
    SDL_RenderCopyEx(renderer, is->vid_texture, NULL, NULL, 0, NULL, flip ? SDL_FLIP_VERTICAL : 0);
    ok = SDL_RenderReadPixels(renderer, NULL, SDL_PIXELFORMAT_ARGB8888, px, TW * 4) == 0;
    SDL_SetRenderTarget(renderer, prev);
    if (!ok)
        return;
    for (j = 0; j < UI_BD_H; j++) {
        for (i = 0; i < UI_BD_W; i++) {
            int x0 = i * TW / UI_BD_W, x1 = FFMAX((i + 1) * TW / UI_BD_W, x0 + 1);
            int y0 = j * TH / UI_BD_H, y1 = FFMAX((j + 1) * TH / UI_BD_H, y0 + 1);
            double r = 0, g = 0, b = 0, n = 0, lum;

            for (y = y0; y < y1; y++)
                for (x = x0; x < x1; x++) {
                    uint32_t p = px[y * TW + x];

                    r += (p >> 16) & 255;
                    g += (p >> 8) & 255;
                    b += p & 255;
                    n++;
                }
            r /= n;
            g /= n;
            b /= n;
            lum = 0.30 * r + 0.59 * g + 0.11 * b;       /* a little more color than the cover has */
            ui_bd_col[j][i].r = (Uint8)av_clipd(lum + (r - lum) * 1.3, 0, 255);
            ui_bd_col[j][i].g = (Uint8)av_clipd(lum + (g - lum) * 1.3, 0, 255);
            ui_bd_col[j][i].b = (Uint8)av_clipd(lum + (b - lum) * 1.3, 0, 255);
            ui_bd_col[j][i].a = 255;
        }
    }
}

static void ui_cover_backdrop(VideoState *is, int flip)
{
    static int idx[(UI_BD_W - 1) * (UI_BD_H - 1) * 6];
    static int idx_ready = 0;
    SDL_Vertex v[UI_BD_H * UI_BD_W];
    SDL_Rect veil;
    double t = av_gettime_relative() / 1000000.0, u, w, shimmer, bright, swell;
    int i, j, k = 0, W = is->width, H = is->height;
    float target;
    double bdk = ui_flow_video(is) ? ui_vflow_ep : 1.0;     /* the backdrop fades in while the video shrinks into its tile */

    if (!(ui_has_cover(is) || ui_flow_video(is)) || W <= 0 || H <= 0)
        return;
    if (strncmp(ui_bd_key, is->filename, sizeof(ui_bd_key) - 1)) {     /* a new file: take its colors */
        snprintf(ui_bd_key, sizeof(ui_bd_key), "%s", is->filename);
        ui_cover_colors(is, flip);
    }
    if (!idx_ready) {
        for (j = 0; j < UI_BD_H - 1; j++)
            for (i = 0; i < UI_BD_W - 1; i++) {
                int a = j * UI_BD_W + i;

                idx[k++] = a;
                idx[k++] = a + 1;
                idx[k++] = a + UI_BD_W;
                idx[k++] = a + 1;
                idx[k++] = a + UI_BD_W + 1;
                idx[k++] = a + UI_BD_W;
            }
        idx_ready = 1;
    }

    target = is->paused ? 0.0f : av_clipf(is->level * 4.0f, 0.0f, 1.0f);
    ui_bd_level += (target - ui_bd_level) * 0.15f;
    bright = 0.62 + 0.38 * ui_bd_level;
    swell = 1.0 + 0.03 * ui_bd_level;
    for (j = 0; j < UI_BD_H; j++) {
        for (i = 0; i < UI_BD_W; i++) {
            SDL_Vertex *p = &v[j * UI_BD_W + i];

            u = i / (double)(UI_BD_W - 1);
            w = j / (double)(UI_BD_H - 1);
            /* the points reach past the window, so their drifting never shows an edge */
            p->position.x = (float)(((u - 0.5) * 1.18 * swell + 0.5 + 0.035 * sin(t * 0.31 + j * 0.9 + i * 0.45)) * W);
            p->position.y = (float)(((w - 0.5) * 1.18 * swell + 0.5 + 0.045 * cos(t * 0.27 + i * 0.7 + j * 0.55)) * H);
            shimmer = bright * (1.0 + 0.10 * sin(t * 0.8 + i * 1.3 + j * 1.7));
            p->color.r = (Uint8)av_clipd(ui_bd_col[j][i].r * shimmer, 0, 255);
            p->color.g = (Uint8)av_clipd(ui_bd_col[j][i].g * shimmer, 0, 255);
            p->color.b = (Uint8)av_clipd(ui_bd_col[j][i].b * shimmer, 0, 255);
            p->color.a = (Uint8)(255 * bdk);
            p->tex_coord.x = 0;
            p->tex_coord.y = 0;
        }
    }
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_RenderGeometry(renderer, NULL, v, UI_BD_H * UI_BD_W, idx, (UI_BD_W - 1) * (UI_BD_H - 1) * 6);

    /* a dark veil, so the controls on top stay readable */
    veil.x = 0;
    veil.y = 0;
    veil.w = W;
    veil.h = H;
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, (int)(45 * bdk));
    SDL_RenderFillRect(renderer, &veil);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
}

/* Keep the backdrop moving: the cover is a still picture, so nothing else would redraw the window */
static void ui_cover_tick(VideoState *is)
{
    static int64_t last = 0;
    int64_t now = av_gettime_relative();

    if ((ui_has_cover(is) || ui_flow_video(is)) && !is->paused && now - last > 33000) {
        last = now;
        is->force_refresh = 1;
    }
}

/* ----- the aurora: the backdrop for audio without cover art -----
   The same soft mesh as the cover art backdrop, but its colors are made up as it goes, from your bar color:
   slow curtains of light drift across it and shift in hue. The loudness of the last second or so is kept in
   a row of values, one per column, and it travels across the window, so the music seems to ripple through. */
static void ui_rgb2hsv(int r, int g, int b, double *h, double *s, double *v)
{
    double rf = r / 255.0, gf = g / 255.0, bf = b / 255.0;
    double mx = FFMAX3(rf, gf, bf), mn = FFMIN3(rf, gf, bf), d = mx - mn;

    *v = mx;
    *s = mx > 0 ? d / mx : 0;
    if (d <= 0)
        *h = 0;
    else if (mx == rf)
        *h = fmod((gf - bf) / d, 6.0) / 6.0;
    else if (mx == gf)
        *h = ((bf - rf) / d + 2.0) / 6.0;
    else
        *h = ((rf - gf) / d + 4.0) / 6.0;
    if (*h < 0)
        *h += 1.0;
}

static void ui_hsv2rgb(double h, double s, double v, SDL_Color *c)
{
    double r, g, b, f, p, q, t;
    int i;

    h = (h - floor(h)) * 6.0;
    i = (int)h;
    f = h - i;
    p = v * (1 - s);
    q = v * (1 - s * f);
    t = v * (1 - s * (1 - f));
    switch (i % 6) {
    case 0:  r = v; g = t; b = p; break;
    case 1:  r = q; g = v; b = p; break;
    case 2:  r = p; g = v; b = t; break;
    case 3:  r = p; g = q; b = v; break;
    case 4:  r = t; g = p; b = v; break;
    default: r = v; g = p; b = q; break;
    }
    c->r = (Uint8)av_clipd(r * 255, 0, 255);
    c->g = (Uint8)av_clipd(g * 255, 0, 255);
    c->b = (Uint8)av_clipd(b * 255, 0, 255);
    c->a = 255;
}

/* Draw the aurora behind an audio-only stream. Returns 1 if it was drawn. */
static int ui_aurora_backdrop(VideoState *is)
{
    static float hist[UI_BD_W];                 /* the loudness of the last moments, one value per column */
    static int64_t hist_at = 0;
    static float lvl = 0.0f;
    static int idx[(UI_BD_W - 1) * (UI_BD_H - 1) * 6];
    static int idx_ready = 0;
    SDL_Vertex v[UI_BD_H * UI_BD_W];
    double t = av_gettime_relative() / 1000000.0, h0, s0, v0, u, w, band, curtain, vw, val, dx, dy;
    int64_t now = av_gettime_relative();
    int i, j, k = 0, W = is->width, H = is->height;

    if (!is->audio_st || ui_has_cover(is) || W <= 0 || H <= 0)
        return 0;
    if (!idx_ready) {
        for (j = 0; j < UI_BD_H - 1; j++)
            for (i = 0; i < UI_BD_W - 1; i++) {
                int a = j * UI_BD_W + i;

                idx[k++] = a;
                idx[k++] = a + 1;
                idx[k++] = a + UI_BD_W;
                idx[k++] = a + 1;
                idx[k++] = a + UI_BD_W + 1;
                idx[k++] = a + UI_BD_W;
            }
        idx_ready = 1;
    }
    lvl += ((is->paused ? 0.0f : av_clipf(is->level * 4.0f, 0.0f, 1.0f)) - lvl) * 0.2f;
    if (now - hist_at > 60000 || now < hist_at) {       /* the ripple moves one column to the left */
        memmove(hist, hist + 1, sizeof(float) * (UI_BD_W - 1));
        hist[UI_BD_W - 1] = lvl;
        hist_at = now;
    }
    ui_rgb2hsv(cfg_bar_r, cfg_bar_g, cfg_bar_b, &h0, &s0, &v0);
    s0 = FFMAX(s0, 0.55);

    for (j = 0; j < UI_BD_H; j++) {
        for (i = 0; i < UI_BD_W; i++) {
            SDL_Vertex *p = &v[j * UI_BD_W + i];

            u = i / (double)(UI_BD_W - 1);
            w = j / (double)(UI_BD_H - 1);
            band = 0.5 + 0.5 * sin(i * 0.55 + t * 0.30 + 1.4 * sin(j * 0.6 + t * 0.20));
            curtain = pow(band, 2.2);                           /* the bright curtains */
            vw = 0.2 + 0.8 * pow(1.0 - w, 0.8);                 /* they hang from the top */
            val = 0.08 + 0.50 * curtain * vw + 0.50 * hist[i] * (0.4 + 0.6 * vw);
            val *= 0.75 + 0.50 * lvl;
            dx = u - 0.5;
            dy = w - 0.5;
            val *= 1.0 - 0.8 * (dx * dx + dy * dy);             /* darker toward the corners */
            ui_hsv2rgb(h0 + 0.06 * sin(t * 0.21 + i * 0.5 + j * 0.8) + 0.10 * curtain,
                       av_clipd(s0 * (1.05 - 0.30 * curtain), 0.0, 1.0), av_clipd(val, 0.0, 0.9), &p->color);
            p->position.x = (float)(((u - 0.5) * 1.12 + 0.5 + 0.02 * sin(t * 0.25 + j * 0.9 + i * 0.4)) * W);
            p->position.y = (float)(((w - 0.5) * 1.12 + 0.5 + 0.03 * cos(t * 0.22 + i * 0.6 + j * 0.5)) * H);
            p->tex_coord.x = 0;
            p->tex_coord.y = 0;
        }
    }
    SDL_RenderGeometry(renderer, NULL, v, UI_BD_H * UI_BD_W, idx, (UI_BD_W - 1) * (UI_BD_H - 1) * 6);
    return 1;
}

/* ----- the bubble party: the backdrop for audio without cover art -----
   Soft glowing bubbles in your bar color float up the window. The loudness of the music makes them rise faster and
   glow bigger; a sudden loud hit (a beat) makes them all pop out for a moment. */
static int ui_bubble_backdrop(VideoState *is)
{
    enum { NB = 26, NSEG = 20 };
    static SDL_Vertex v[NB * (NSEG + 1)];
    static int idx[NB * NSEG * 3];
    static int idx_ready = 0;
    static double drift = 0.0, last_t = 0.0;
    static float lvl = 0.0f, slow = 0.0f, pulse = 0.0f;
    double t = av_gettime_relative() / 1000000.0, dt, h0, s0, v0;
    int W = is->width, H = is->height, i, k, j;
    double m;
    SDL_Color c;
    SDL_Rect bg;

    if (!is->audio_st || ui_has_cover(is) || W <= 0 || H <= 0)
        return 0;
    if (!idx_ready) {
        for (i = 0, k = 0; i < NB; i++)
            for (j = 0; j < NSEG; j++) {
                idx[k++] = i * (NSEG + 1);
                idx[k++] = i * (NSEG + 1) + 1 + j;
                idx[k++] = i * (NSEG + 1) + 1 + (j + 1) % NSEG;
            }
        idx_ready = 1;
    }
    dt = last_t > 0.0 ? av_clipd(t - last_t, 0.0, 0.1) : 0.0;
    last_t = t;
    if (is->paused)
        dt = 0.0;
    lvl += ((is->paused ? 0.0f : av_clipf(is->level * 4.0f, 0.0f, 1.0f)) - lvl) * 0.2f;
    slow += (lvl - slow) * 0.04f;
    pulse = FFMAX(0.0f, pulse - (float)dt * 2.2f);
    if (lvl - slow > 0.10f && pulse < 0.4f)
        pulse = 1.0f;                                   /* a sudden loud hit: the bubbles pop out */
    drift += dt * (0.04 + 0.20 * lvl);

    ui_rgb2hsv(cfg_bar_r, cfg_bar_g, cfg_bar_b, &h0, &s0, &v0);
    s0 = av_clipd(FFMAX(s0, 0.55), 0.0, 1.0);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_hsv2rgb(h0, s0 * 0.8, 0.05 + 0.08 * lvl + 0.10 * pulse, &c);
    SDL_SetRenderDrawColor(renderer, c.r, c.g, c.b, 255);
    bg.x = 0;
    bg.y = 0;
    bg.w = W;
    bg.h = H;
    SDL_RenderFillRect(renderer, &bg);

    m = FFMIN(W, H);
    for (i = 0; i < NB; i++) {
        double r1 = fmod(i * 0.61803398875, 1.0);
        double r2 = fmod(i * 0.38196601125 + 0.17, 1.0);
        double r3 = fmod(i * 0.7548776662, 1.0);
        double life = fmod(drift * (0.6 + 0.8 * r1) + r2, 1.0);
        double x = W * (0.05 + 0.90 * r3 + 0.04 * sin(t * (0.5 + r1) + i * 1.7));
        double y = H * (1.1 - 1.2 * life);
        double rad = m * (0.05 + 0.09 * r2) * (0.8 + 0.5 * lvl + 0.6 * pulse);
        double alpha = av_clipd(sin(3.14159265 * life) * (0.35 + 0.45 * lvl + 0.30 * pulse), 0.0, 0.85);
        SDL_Vertex *p = &v[i * (NSEG + 1)];

        ui_hsv2rgb(h0 + 0.14 * sin(i * 0.9) + 0.06 * r1 + 0.03 * sin(t * 0.2), s0, 0.95, &c);
        p->position.x = (float)x;
        p->position.y = (float)y;
        p->color = c;
        p->color.a = (Uint8)(alpha * 255);              /* strong in the middle... */
        p->tex_coord.x = 0;
        p->tex_coord.y = 0;
        for (j = 0; j < NSEG; j++) {
            double a = j * 2.0 * 3.14159265 / NSEG;

            p = &v[i * (NSEG + 1) + 1 + j];
            p->position.x = (float)(x + rad * cos(a));
            p->position.y = (float)(y + rad * sin(a));
            p->color = c;
            p->color.a = 0;                             /* ...and gone at the edge: a soft glow */
            p->tex_coord.x = 0;
            p->tex_coord.y = 0;
        }
    }
    SDL_RenderGeometry(renderer, NULL, v, NB * (NSEG + 1), idx, NB * NSEG * 3);
    return 1;
}

static SDL_Texture *ui_make_target(int w, int h)
{
    SDL_Texture *t = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_ARGB8888,
                                       SDL_TEXTUREACCESS_TARGET, FFMAX(w, 1), FFMAX(h, 1));

    if (t)
        SDL_SetTextureScaleMode(t, SDL_ScaleModeLinear);    /* smooth when stretched */
    return t;
}

/* Make sure the textures match the window size */
static void ui_glass_resize(int ww, int wh)
{
    int i;

    if (ui_scene_tex && ww == ui_gw && wh == ui_gh)
        return;
    if (ui_scene_tex)
        SDL_DestroyTexture(ui_scene_tex);
    for (i = 0; i < 4; i++)
        if (ui_blur_tex[i])
            SDL_DestroyTexture(ui_blur_tex[i]);
    ui_scene_tex = ui_make_target(ww, wh);
    for (i = 0; i < 4; i++)
        ui_blur_tex[i] = ui_make_target(ww >> (i + 1), wh >> (i + 1));
    ui_gw = ww;
    ui_gh = wh;
}

/* Shrink the picture step by step (each step averages 2x2 pixels). That is the blur. */
static void ui_glass_blur(void)
{
    SDL_Texture *from = ui_scene_tex;
    int i;

    for (i = 0; i < 3; i++) {                   /* 1/2, 1/4 and 1/8 size are all that is used (the 1/16 step was a waste) */
        if (!ui_blur_tex[i])
            break;
        SDL_SetRenderTarget(renderer, ui_blur_tex[i]);
        SDL_RenderCopy(renderer, from, NULL, NULL);
        from = ui_blur_tex[i];
    }
    SDL_SetRenderTarget(renderer, NULL);
}

/* Copy the blurred picture into one area (the blurred picture covers the whole window) */
static av_unused void ui_blur_strip(int x, int y, int w, int h)
{
    SDL_Rect clip, whole;

    if (w <= 0 || h <= 0 || !ui_blur_tex[3])
        return;
    clip.x = x;
    clip.y = y;
    clip.w = w;
    clip.h = h;
    whole.x = 0;
    whole.y = 0;
    whole.w = ui_gw;
    whole.h = ui_gh;
    SDL_RenderSetClipRect(renderer, &clip);
    SDL_RenderCopy(renderer, ui_blur_tex[3], NULL, &whole);
    SDL_RenderSetClipRect(renderer, NULL);
}

/* ----- liquid glass -----
   A panel of real glass: the picture behind it, blurred a little; bent at the rim as by a thick lens (the rim shows the
   picture from further in, stretched); a light haze; a soft highlight on the upper half; and a bright rim that is
   strongest where the light falls (upper left) and where it comes out (lower right). It is built from a mesh of rings
   that follow the rounded shape, so the edge is smooth and the bend is smooth. */
#define UI_LG_ARC 10                    /* points along each corner */
#define UI_LG_NS 5                      /* points along each straight side (short triangles, even on a long edge) */
#define UI_LG_B (UI_LG_ARC + 1 + UI_LG_NS)
#define UI_LG_RINGS 7
#define UI_LG_NP (4 * UI_LG_B)          /* points on each ring */

/* v76: set only while the floating controls of the small tiles are drawn; at these values every other panel is as it was */
static SDL_Texture *ui_lg_src = NULL;           /* the blurred picture to show through (NULL = the usual one) */
static double ui_lg_lens = 0.0;                 /* how many pixels the rim bends the picture */
static double ui_lg_fade = 1.0;                 /* the whole panel fades with this */
static int ui_lg_rim = 0;                       /* 1 = a thin bright edge */

static void ui_liquid(const SDL_Rect *t, int r, int tr, int tg, int tb, int ta, int shadow)
{
    static const double depth[UI_LG_RINGS] = { -0.6, 0.2, 2.0, 5.0, 9.0, 15.0, 24.0 };    /* a sharp edge */
    static SDL_Vertex vt[UI_LG_RINGS * UI_LG_NP + 1], vh[UI_LG_RINGS * UI_LG_NP + 1];
    static SDL_Vertex vs[UI_LG_RINGS * UI_LG_NP + 1], vr[UI_LG_RINGS * UI_LG_NP + 1];
    static int idx[(UI_LG_RINGS - 1) * UI_LG_NP * 6 + UI_LG_NP * 3];
    SDL_Texture *bt = ui_lg_src ? ui_lg_src : ui_blur_tex[1];   /* a light blur: the glass stays sharp */
    double lim = FFMIN(t->w, t->h) / 2.0 - 1.0, D;
    int k, j, c, i, ni = 0, nrim, nv = UI_LG_RINGS * UI_LG_NP;

    r = (int)(FFMIN(r, FFMIN(t->w, t->h) / 2) * ui_round_k() + 0.5);       /* v46 */
    if (shadow)
        ui_shadow(t, r);
    if (!bt || ui_gw <= 0 || ui_gh <= 0 || t->w < 12 || t->h < 12) {   /* no blurred picture yet: a plain tinted shape */
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        SDL_SetRenderDrawColor(renderer, tr, tg, tb, FFMIN(ta + 70, 235));
        ui_rr_fill(t, r);
        return;
    }
    D = FFMIN(24.0, lim);
    for (k = 0; k < UI_LG_RINGS; k++) {
        double d = depth[k] < 0 ? depth[k] : depth[k] * D / 24.0;
        double q = 1.0 - av_clipd(d / D, 0.0, 1.0);
        double s = ui_lg_lens * q * q;                  /* no lens (0) for the panels; v76: the floating controls bend the picture at the edge */
        double x0 = t->x + d, y0 = t->y + d, x1 = t->x + t->w - d, y1 = t->y + t->h - d;
        double rk = FFMAX(r - d, 0.5);
        double P[UI_LG_NP][4];                          /* x, y, and where it points out */

        for (c = 0; c < 4; c++) {
            double cx = (c == 0 || c == 3) ? x0 + rk : x1 - rk;
            double cy = (c == 0 || c == 1) ? y0 + rk : y1 - rk;

            for (i = 0; i <= UI_LG_ARC; i++) {
                double a = (180.0 + 90.0 * c + 90.0 * i / UI_LG_ARC) * 3.14159265358979 / 180.0;
                double *q = P[c * UI_LG_B + i];

                q[2] = cos(a);
                q[3] = sin(a);
                q[0] = cx + rk * q[2];
                q[1] = cy + rk * q[3];
            }
        }
        for (c = 0; c < 4; c++)                         /* the straight sides: points between the end of one corner and the start of the next */
            for (i = 0; i < UI_LG_NS; i++) {
                double *e = P[c * UI_LG_B + UI_LG_ARC], *q = P[c * UI_LG_B + UI_LG_ARC + 1 + i], *st = P[((c + 1) % 4) * UI_LG_B];
                double f = (i + 1.0) / (UI_LG_NS + 1.0);

                q[0] = e[0] + (st[0] - e[0]) * f;
                q[1] = e[1] + (st[1] - e[1]) * f;
                q[2] = e[2];
                q[3] = e[3];
            }
        for (j = 0; j < UI_LG_NP; j++) {
            double px = P[j][0], py = P[j][1], ox = P[j][2], oy = P[j][3];
            double lit = FFMAX(ox * -0.62 + oy * -0.78, 0.0);       /* light from the upper left */
            double lit2 = FFMAX(ox * 0.62 + oy * 0.78, 0.0);        /* and out again at the lower right */
            double rim = av_clipd(60.0 + 170.0 * lit * lit + 85.0 * lit2 * lit2, 0.0, 255.0);
            double sheen = 70.0 * av_clipd(1.0 - (py - t->y) / (t->h * 0.5), 0.0, 1.0);
            SDL_Vertex *p = &vt[k * UI_LG_NP + j];

            p->position.x = (float)px;
            p->position.y = (float)py;
            p->color.r = p->color.g = p->color.b = 255;
            p->color.a = k == 0 ? 0 : 255;
            p->tex_coord.x = (float)av_clipd((px - ox * s) / ui_gw, 0.0, 1.0);      /* in = against the outward direction */
            p->tex_coord.y = (float)av_clipd((py - oy * s) / ui_gh, 0.0, 1.0);
            vh[k * UI_LG_NP + j] = *p;
            vh[k * UI_LG_NP + j].color.r = tr;
            vh[k * UI_LG_NP + j].color.g = tg;
            vh[k * UI_LG_NP + j].color.b = tb;
            vh[k * UI_LG_NP + j].color.a = k == 0 ? 0 : (Uint8)ta;      /* an even haze */
            vs[k * UI_LG_NP + j] = *p;
            vs[k * UI_LG_NP + j].color.a = k == 0 ? 0 : (Uint8)sheen;
            vr[k * UI_LG_NP + j] = *p;
            vr[k * UI_LG_NP + j].color.a = k == 1 ? (Uint8)rim : k == 2 ? (Uint8)(rim * 0.4) : 0;
        }
    }
    vt[nv].position.x = vh[nv].position.x = vs[nv].position.x = vr[nv].position.x = (float)(t->x + t->w / 2.0);
    vt[nv].position.y = vh[nv].position.y = vs[nv].position.y = vr[nv].position.y = (float)(t->y + t->h / 2.0);
    vt[nv].tex_coord.x = (float)((t->x + t->w / 2.0) / ui_gw);
    vt[nv].tex_coord.y = (float)((t->y + t->h / 2.0) / ui_gh);
    vt[nv].color.r = vt[nv].color.g = vt[nv].color.b = 255;
    vt[nv].color.a = 255;
    vh[nv] = vt[nv];
    vh[nv].color.r = tr;
    vh[nv].color.g = tg;
    vh[nv].color.b = tb;
    vh[nv].color.a = (Uint8)ta;
    vs[nv] = vt[nv];
    vs[nv].color.a = 0;
    vr[nv] = vt[nv];
    vr[nv].color.a = 0;
    for (k = 0; k < UI_LG_RINGS - 1; k++)
        for (j = 0; j < UI_LG_NP; j++) {
            int a = k * UI_LG_NP + j, b = k * UI_LG_NP + (j + 1) % UI_LG_NP;
            int cc = (k + 1) * UI_LG_NP + j, dd = (k + 1) * UI_LG_NP + (j + 1) % UI_LG_NP;

            idx[ni++] = a;  idx[ni++] = b;  idx[ni++] = cc;
            idx[ni++] = b;  idx[ni++] = dd; idx[ni++] = cc;
        }
    nrim = 3 * UI_LG_NP * 6;                    /* the rim is the outer three rings */
    for (j = 0; j < UI_LG_NP; j++) {            /* the middle */
        idx[ni++] = (UI_LG_RINGS - 1) * UI_LG_NP + j;
        idx[ni++] = (UI_LG_RINGS - 1) * UI_LG_NP + (j + 1) % UI_LG_NP;
        idx[ni++] = nv;
    }
    if (ui_lg_fade < 1.0)
        for (j = 0; j <= nv; j++) {             /* v76 */
            vt[j].color.a = (Uint8)(vt[j].color.a * ui_lg_fade);
            vh[j].color.a = (Uint8)(vh[j].color.a * ui_lg_fade);
        }
    SDL_SetTextureBlendMode(bt, SDL_BLENDMODE_BLEND);
    SDL_RenderGeometry(renderer, bt, vt, nv + 1, idx, ni);     /* the bent, blurred picture */
    SDL_SetTextureBlendMode(bt, SDL_BLENDMODE_NONE);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_RenderGeometry(renderer, NULL, vh, nv + 1, idx, ni);   /* the haze */
    if (ui_lg_rim) {                            /* v76: the floating controls: a soft light on the upper half and a thin bright edge */
        for (j = 0; j <= nv; j++) {
            vs[j].color.a = (Uint8)(vs[j].color.a * 0.35 * ui_lg_fade);
            vr[j].color.a = (Uint8)(vr[j].color.a * 0.55 * ui_lg_fade);
        }
        SDL_RenderGeometry(renderer, NULL, vs, nv + 1, idx, ni);
        SDL_RenderGeometry(renderer, NULL, vr, nv + 1, idx, nrim);
    }                                           /* the panels have no highlight and no bright rim: plain glass */
}

/* v83: Solid mode. The fill is the glass color over the dark base of the glass, as strong as the tint says (0 to 100: from a quarter
   to four fifths of the color). The text on it is light or dark by how bright the fill is. */
static void ui_solid_fill(int *r, int *g, int *b)
{
    int gr, gg, gb, m = 25 + 55 * av_clip(cfg_tint, 0, 100) / 100;

    ui_col_pick(cfg_glassc, &gr, &gg, &gb);
    *r = 20 + (gr - 20) * m / 100;
    *g = 22 + (gg - 22) * m / 100;
    *b = 28 + (gb - 28) * m / 100;
}

static int ui_solid_light(int r, int g, int b)
{
    return (299 * r + 587 * g + 114 * b) / 1000 > 150;
}

/* The ink for what is drawn on a panel that was drawn just before: dark on a light Solid fill, otherwise the usual light text */
static int ui_solid_ink(void)
{
    int fr, fg, fb;

    if (!cfg_solid)
        return 0;
    ui_solid_fill(&fr, &fg, &fb);
    return ui_solid_light(fr, fg, fb);
}

/* Light liquid glass: menus, panels and cards (dark text on them) */
static void ui_glass(const SDL_Rect *t, int r)
{
    int ink = ui_ink_dark;

    if (cfg_solid) {                            /* v83: Solid: a plain fill, no blur, no veil */
        int fr, fg, fb;

        ui_ink_dark = 0;
        r = (int)(FFMIN(r, FFMIN(t->w, t->h) / 2) * ui_round_k() + 0.5);
        ui_solid_fill(&fr, &fg, &fb);
        ui_shadow(t, r);
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        SDL_SetRenderDrawColor(renderer, fr, fg, fb, 255);
        ui_rr_fill(t, r);
        ui_ink_dark = ui_solid_light(fr, fg, fb);   /* what is drawn on it: dark text on a light fill (until the frame is presented) */
        return;
    }
    ui_ink_dark = 0;                            /* the glass itself is drawn as it is */
    {
        int gr, gg, gb;                         /* v82: the tint has its own color */

        ui_col_pick(cfg_glassc, &gr, &gg, &gb);
        ui_liquid(t, r, 22 + gr / 16, 24 + gg / 16, 28 + gb / 16, 30 + 2 * cfg_tint, 1);
    }    /* the blurred picture, under a smoked veil (strong enough for white text on a bright picture) */
    ui_ink_dark = ink;
}

/* Dark liquid glass: the pill of the seek and volume bars, over the video */
static av_unused void ui_glass_dark(const SDL_Rect *t, int r)
{
    int ink = ui_ink_dark;

    ui_ink_dark = 0;
    ui_liquid(t, r, 10, 12, 16, 55 + cfg_tint, 0);
    ui_ink_dark = ink;
}

/* The flat bar along the bottom: the same dark frosted glass, with square corners (it runs off the window on three sides) */
static void ui_glass_bar(const SDL_Rect *t)
{
    int ink = ui_ink_dark;

    ui_ink_dark = 0;
    if (cfg_solid) {                            /* v83: Solid: a plain dark fill in a shade of the panel color (white text stays readable) */
        int fr, fg, fb;

        ui_solid_fill(&fr, &fg, &fb);
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        SDL_SetRenderDrawColor(renderer, fr * 40 / 100, fg * 40 / 100, fb * 40 / 100, 240);
        SDL_RenderFillRect(renderer, t);
    } else {
        ui_liquid(t, 0, 8, 10, 14, 75 + cfg_tint, 0);
    }
    ui_ink_dark = ink;
}

/* ----- v76: floating glass -----
   The glass of the menus shows the picture of the frame before, which would include the control itself. The floating controls of
   the small tiles need what is behind them now: the top strip of the picture drawn so far (the video and the tiles) is shrunk to
   1/2 and then 1/4 size, which blurs it a little. Returns NULL when the frame is not drawn into a texture. */
static SDL_Texture *ui_ft_tex[2];
static int ui_ft_w = 0, ui_ft_h = 0;

static SDL_Texture *ui_float_blur(int strip)
{
    SDL_Texture *scene = SDL_GetRenderTarget(renderer);
    SDL_BlendMode bm = SDL_BLENDMODE_NONE;
    SDL_Rect from, to;
    int i;

    if (!scene || scene != ui_scene_tex || ui_gw < 8 || ui_gh < 8)
        return NULL;
    if (ui_ft_w != ui_gw || ui_ft_h != ui_gh || !ui_ft_tex[0] || !ui_ft_tex[1]) {
        for (i = 0; i < 2; i++) {
            if (ui_ft_tex[i])
                SDL_DestroyTexture(ui_ft_tex[i]);
            ui_ft_tex[i] = ui_make_target(ui_gw >> (i + 1), ui_gh >> (i + 1));
        }
        ui_ft_w = ui_gw;
        ui_ft_h = ui_gh;
        if (!ui_ft_tex[0] || !ui_ft_tex[1])
            return NULL;
    }
    strip = FFMIN((strip + 7) & ~7, ui_gh & ~7);
    SDL_GetTextureBlendMode(scene, &bm);
    SDL_SetTextureBlendMode(scene, SDL_BLENDMODE_NONE);
    from.x = from.y = to.x = to.y = 0;
    from.w = ui_gw;
    from.h = strip;
    for (i = 0; i < 2; i++) {
        to.w = ui_gw >> (i + 1);
        to.h = strip >> (i + 1);
        SDL_SetTextureBlendMode(ui_ft_tex[i], SDL_BLENDMODE_NONE);
        SDL_SetRenderTarget(renderer, ui_ft_tex[i]);
        SDL_RenderCopy(renderer, i ? ui_ft_tex[0] : scene, &from, &to);
        from = to;
    }
    SDL_SetRenderTarget(renderer, scene);
    SDL_SetTextureBlendMode(scene, bm);
    return ui_ft_tex[1];
}

/* One floating control (a pill or a round button). blur: from ui_float_blur; al: 0..255; hot: the mouse is on it */
static void ui_float_glass(const SDL_Rect *t, SDL_Texture *blur, int al, int hot)
{
    int ink = ui_ink_dark, i;

    if (al <= 0)
        return;
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    if (ui_shadows_on)
        for (i = 3; i >= 1; i--) {
            SDL_Rect e = { t->x - i * 2, t->y - i * 2 + 4, t->w + i * 4, t->h + i * 4 };

            SDL_SetRenderDrawColor(renderer, 0, 0, 0, 12 * al / 255);
            ui_pill(&e);
        }
    if (!blur) {                                /* no picture to blur: a see-through pill */
        SDL_SetRenderDrawColor(renderer, hot ? 70 : 16, hot ? 74 : 18, hot ? 84 : 24, al * 165 / 255);
        ui_pill(t);
        return;
    }
    ui_ink_dark = 0;
    ui_lg_src = blur;
    ui_lg_lens = 14.0;
    ui_lg_fade = al / 255.0;
    ui_lg_rim = 1;
    ui_liquid(t, t->h / 2, hot ? 78 : 14, hot ? 82 : 16, hot ? 94 : 22, 112, 0);     /* a smoked veil: white text stays readable over a bright tile */
    ui_lg_src = NULL;
    ui_lg_lens = 0.0;
    ui_lg_fade = 1.0;
    ui_lg_rim = 0;
    ui_ink_dark = ink;
}

/* The idle background: a few soft glows in the bar color that drift slowly.
   They are drawn tiny and stretched, which makes them smooth. */
static void ui_blobs(void)
{
    SDL_Texture *prev = SDL_GetRenderTarget(renderer);
    double t = av_gettime_relative() / 1000000.0;
    int i, k;

    if (!ui_blob_tex)
        ui_blob_tex = ui_make_target(96, 54);
    if (!ui_blob_tex)
        return;
    SDL_SetRenderTarget(renderer, ui_blob_tex);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
    SDL_SetRenderDrawColor(renderer, 6, 8, 12, 255);
    SDL_RenderClear(renderer);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_ADD);
    for (i = 0; i < 3; i++) {
        int size = 34 + 10 * i;
        int cx = (int)(48 + 30 * sin(t * (0.21 + 0.07 * i) + i * 2.1));
        int cy = (int)(27 + 14 * cos(t * (0.17 + 0.05 * i) + i * 1.3));

        /* several discs on top of each other give a soft glow */
        for (k = 0; k < 16; k++) {
            int d = size * (16 - k) / 16;
            SDL_Rect disc = { cx - d / 2, cy - d / 2, d, d };

            SDL_SetRenderDrawColor(renderer, cfg_bar_r / 36, cfg_bar_g / 36, cfg_bar_b / 36, 255);
            ui_pill(&disc);
        }
    }
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
    SDL_SetRenderTarget(renderer, prev);
    SDL_RenderCopy(renderer, ui_blob_tex, NULL, NULL);
}

/* ----- the Preferences panel ----- */
#define UI_PREF_ROWS 16                 /* the row numbers the code knows (7 and 8, Crossfade and Sleep timer, live in the queue menu now; v83: 11 = Interface style, 12 = the colour picker; v84: 13 = the control bar editor) */
#define UI_ROW_BAR 13                   /* v84: the row that is the control bar editor */
static int ui_be_height(int qw);
#define UI_PREF_SHOWN 7                 /* v83: the rows of the page that show at the full size (the page scrolls when it has more) */
#define UI_ROW_PICKER 12                /* v83: the row that is the colour picker */
#define UI_ARR_W 16                     /* v83: room for the arrow hint at each end of a scrolling choice row */
#define UI_PREF_NUDGE 6                 /* v47: how far the title of the row under the mouse moves from its margin */
#define UI_PREF_ROW ui_pr_row   /* height of one row (smaller in a small window) */
#define UI_PREF_HEAD ui_pr_head /* space for the title */
#define UI_PREF_FOOT ui_pr_foot /* space for the hint at the bottom (none in a small window) */
static int ui_pr_row = 52, ui_pr_head = 76, ui_pr_foot = 52, ui_pr_px = 20, ui_pr_tpx = 28, ui_pr_mg = 32;

static int ui_prefs_open = 0;       /* 1 while the Preferences panel is showing */
static int ui_pk_open = 0;          /* v44: 1 while our file picker is showing */
static void ui_pk_draw(void);
static int ui_pk_mouse(VideoState *is, SDL_Event *ev);
static int ui_pk_event(VideoState *is, SDL_Event *ev);
/* v54: the "Add to playlist" chooser (see the playlists section before the file picker) */
static int ui_apl_open = 0;
static void ui_apl_draw(void);
static int ui_apl_event(VideoState *is, SDL_Event *ev);
static int ui_apl_busy(void);
static void ui_apl_for_path(const char *path, int x, int y);
static int ui_prefs_hover = -1;     /* row under the mouse */
static double ui_pref_open[UI_PREF_ROWS];   /* 0 to 1: how far each row has changed into its list of choices */
static double ui_pref_hv[UI_PREF_ROWS];     /* v47: 0 to 1: how far the title of each row has moved for the mouse on it */
static double ui_pref_pop[UI_PREF_ROWS][10];    /* 0 to 1: how far each choice has risen under the mouse */
#define UI_PREF_ICW 28                  /* room for the icon before the name of a row */
static int ui_prefs_mx = -1, ui_prefs_my = -1;      /* the mouse in the panel (for the choice under it) */
static int ui_prefs_anim = 0;       /* 1 = a row is still gliding */
static double ui_prefs_w = 600.0;   /* the width of the panel: it grows when a row needs more room, and goes back */
/* v83: the page of the Preferences: the category that shows, how far the page has scrolled, and the scrolling choice rows */
static int ui_pr_cw = 150;                  /* the width of the list of categories */
static int ui_prefs_cat = 0;                /* the category that shows (SC_...) */
static int ui_prefs_cat_hover = -1;         /* the category under the mouse */
static double ui_pg_off = 0.0, ui_pg_tgt = 0.0;     /* the page: where it is scrolled to and where it is going (px) */
static int ui_pg_max = 0;                   /* how far it can scroll (px) */
static int ui_pg_total = 0, ui_pg_sbdrag = 0, ui_pg_sbgrab = 0;    /* v90b: the height of the page, and the scroll bar being dragged (where in the thumb it was taken) */

/* v83: a row of choices that scrolls sideways. This is the state and the motion of any such row (the accent presets now; fonts,
   folders or any list that is too long later): where it is scrolled to, where it is going, and whether it still has to jump to the
   choice that is on. How its choices are laid out and drawn is up to the row (see ui_pref_layout). */
typedef struct {
    double off, tgt;                        /* how far it is scrolled now, and where it is going (px) */
    int fresh;                              /* 1 = not drawn since the panel opened: it starts at the choice that is on */
} UiSRow;
static UiSRow ui_pref_sr[UI_PREF_ROWS];     /* the scrolling choice rows of the Preferences (by row number) */

static void ui_sr_reset(UiSRow *sr)
{
    sr->off = sr->tgt = 0.0;
    sr->fresh = 1;
}

/* Send the row dx pixels sideways (the wheel, a swipe, an arrow). Where it stops is limited when it glides. */
static void ui_sr_scroll(UiSRow *sr, double dx)
{
    sr->tgt += dx;
}

/* Glide one step. max = how far it can scroll. Returns 1 while it is still moving. */
static int ui_sr_step(UiSRow *sr, double dt, double max)
{
    sr->tgt = av_clipd(sr->tgt, 0.0, max);
    sr->off += (sr->tgt - sr->off) * (1.0 - exp(-dt / 0.07));
    if (fabs(sr->tgt - sr->off) < 0.4) {
        sr->off = sr->tgt;
        return 0;
    }
    return 1;
}

/* At once: put the choice that starts at x (in the row, not scrolled) and is w wide in the middle of a view that is vw wide */
static void ui_sr_show(UiSRow *sr, double x, double w, double vw, double max)
{
    sr->off = sr->tgt = av_clipd(x + w / 2.0 - vw / 2.0, 0.0, max);
    sr->fresh = 0;
}

/* v83: search in the Preferences: what is typed, and whether the box takes the typing */
#define UI_PS_MAX 40
static char ui_ps_q[UI_PS_MAX + 1] = "";
static int ui_ps_focus = 0;
static SDL_Rect ui_pl_view;                 /* the part of the row where the choices show (set by ui_pref_layout) */
static int ui_pl_total = 0;                 /* how wide all the choices of that row are together */
static int ui_pl_over = 0;                  /* 1 = they do not all fit */

static const char *ui_pref_name[UI_PREF_ROWS] = {
    "Volume step", "Hide bars after", "Start fullscreen",
    "Accent color", "Remember volume", "Quit when the queue ends", "Scroll action",
    "Crossfade", "Sleep timer", "Glass tint", "Roundness", "Interface style", "Colour picker", "Control bar",
    "Interface layout", "Home button"
};
/* v82: pink and brighter colors in place of Blue, Green, Red and Amber (ten at most: the row holds ten choices) */
static const struct { const char *name; int r, g, b; } ui_colors[] = {
    { "Bubblegum", 240, 120, 180 }, { "Hot Pink", 232, 72, 140 }, { "Sakura", 232, 150, 170 },
    { "Orchid", 176, 100, 210 }, { "Sunset", 240, 120, 70 }, { "Mint", 80, 205, 160 },
    { "Electric Cyan", 40, 200, 230 }, { "Gold", 232, 176, 56 }, { "Teal", 66, 148, 156 },
    { "Gray", 150, 150, 150 }
};
#define UI_NCOLORS 10
static const av_unused int ui_seek_steps[] = { 1, 2, 3, 5, 10, 15, 30 };
static const int ui_vol_steps[] = { 1, 2, 4, 8, 16 };
static const int ui_hide_steps[] = { 1, 2, 3, 4, 5, 8, 10, 15, 30 };

/* v83: the page of the Preferences is built from the settings table (label, category and row of each setting), so there is no
   list of rows here any more. The name of a row: */
static const char *ui_pref_title(int row)
{
    const char *l = ui_row_label(row);

    return l ? l : ui_pref_name[row];
}

/* The rows that are a slider and not a list of choices */
static int ui_pref_slider(int row)
{
    return row == 0 || row == 1 || row == 7 || row == 8 || row == 9 || row == 10;
}
static void ui_sleep_set_minutes(int m);

/* v83: the rows that are a scrolling choice row: a row of choices wider than the room it has scrolls sideways. Any long list (fonts,
   folders) can use it: say so here and the layout, the wheel, the arrows and the first scroll to the choice that is on follow. */
static int ui_pref_scrolls(int row)
{
    return row == 3;                            /* Accent color */
}

/* Rows with arrows (the others switch On/Off when clicked) */
static av_unused int ui_pref_arrows(int row)
{
    return row == 0 || row == 1 || row == 3 || row == 6;
}

/* Which color preset is in use? -1 if the color was set by hand in the file */
static int ui_color_index(void)
{
    int i;

    for (i = 0; i < UI_NCOLORS; i++)
        if (ui_colors[i].r == cfg_bar_r && ui_colors[i].g == cfg_bar_g && ui_colors[i].b == cfg_bar_b)
            return i;
    return -1;
}

/* Previous or next number in a list (dir = -1 or 1), starting from the one closest to value */
static int ui_step_list(const int *list, int n, double value, int dir)
{
    int i, best = 0;

    for (i = 1; i < n; i++)
        if (FFABS(list[i] - value) < FFABS(list[best] - value))
            best = i;
    return list[av_clip(best + dir, 0, n - 1)];
}


/* The choices of a row, for the list that shows when the mouse is on it. Returns how many; sel = the one that is on (or -1) */
static const double ui_seek_choices[] = { 0.3, 0.5, 1, 2, 3, 5, 10, 15, 30 };

static int ui_pref_choices(int row, const char *names[10], char store[10][20], int *sel)
{
    int n = 0, i, b = 0;

    *sel = -1;
    if (ui_pref_slider(row) || row == UI_ROW_PICKER || row == UI_ROW_BAR)
        return 0;                               /* v46: a slider has no list (v83: nor has the colour picker; v84: nor the bar editor) */
    row++;
    switch (row) {
    case 0:
        for (i = 0; i < 9; i++) {
            snprintf(store[i], 20, "%gs", ui_seek_choices[i]);
            if (fabs(ui_seek_choices[i] - cfg_seek) < fabs(ui_seek_choices[b] - cfg_seek))
                b = i;
        }
        n = 9;
        *sel = b;
        break;
    case 1:
        for (i = 0; i < 5; i++) {
            snprintf(store[i], 20, "%d", ui_vol_steps[i]);
            if (FFABS(ui_vol_steps[i] - cfg_vol_step) < FFABS(ui_vol_steps[b] - cfg_vol_step))
                b = i;
        }
        n = 5;
        *sel = b;
        break;
    case 2:
        for (i = 0; i < 9; i++) {
            snprintf(store[i], 20, "%ds", ui_hide_steps[i]);
            if (fabs(ui_hide_steps[i] - cfg_hide_delay / 1000000.0) < fabs(ui_hide_steps[b] - cfg_hide_delay / 1000000.0))
                b = i;
        }
        n = 9;
        *sel = b;
        break;
    case 4:
        for (i = 0; i < UI_NCOLORS; i++)
            snprintf(store[i], 20, "%s", ui_colors[i].name);
        n = UI_NCOLORS;
        *sel = ui_color_index();
        break;
    case 7:
        snprintf(store[0], 20, "Seek");
        snprintf(store[1], 20, "Volume");
        snprintf(store[2], 20, "Navigation");
        n = 3;
        *sel = av_clip(cfg_wheel, 0, 2);
        break;
    case 12:                                    /* v83: Interface style */
        snprintf(store[0], 20, "Glass");
        snprintf(store[1], 20, "Solid");
        n = 2;
        *sel = cfg_solid ? 1 : 0;
        break;
    case 15:                                    /* v88: Interface layout */
        snprintf(store[0], 20, "Tabs");
        snprintf(store[1], 20, "Classic");
        n = 2;
        *sel = cfg_tabs ? 0 : 1;
        break;
    case 16:                                    /* v90: Home button */
        snprintf(store[0], 20, "Off");
        snprintf(store[1], 20, "On");
        n = 2;
        *sel = cfg_home ? 1 : 0;
        break;
    default:                                    /* the switches: Off and On */
        snprintf(store[0], 20, "Off");
        snprintf(store[1], 20, "On");
        n = 2;
        *sel = (row == 3 ? cfg_fullscreen : row == 5 ? cfg_remember_volume : cfg_quit_when_done) ? 1 : 0;
        break;
    }
    for (i = 0; i < n; i++)
        names[i] = store[i];
    return n;
}

/* Where the choices of a row go: on the right of the name, which stays. The text and the gaps get smaller if they would not
   fit in the room that is left. Returns how many. v83: p is the page (the part right of the categories). A scrolling choice row
   keeps one size instead and scrolls: ui_pl_view is where its choices show, ui_pl_total how wide they are together, ui_pl_over
   whether they do not fit (then there is room for an arrow at each end). */
static int ui_pl_title_x = 0;           /* where the name starts when the choices are showing */

/* The name and the choices of a row are one row of items: the name first, then the choices, the same padding on each and
   the same gap between them, the whole row in the middle of the panel. */
static int ui_pref_layout(int row, const SDL_Rect *p, int cy, SDL_Rect out[10], const char *names[10], char store[10][20],
                          int *sel, int *px)
{
    static const int px_try[4] = { 18, 16, 15, 14 }, pad_try[4] = { 18, 14, 10, 8 }, gap_try[4] = { 6, 5, 4, 3 };
    int n = ui_pref_choices(row, names, store, sel), i, total = 0, x, w[10], pass, room, gap = 3;
    int scr = ui_pref_scrolls(row), first = scr ? 1 : 0, last = scr ? 1 : 3;

    room = p->w - 2 * ui_pr_mg - ui_text_width(ui_pref_title(row), ui_pr_px) - 26 - UI_PREF_ICW;      /* the icon and the name stay at their margin (nudged 10 px) */
    *px = 14;
    for (pass = first; pass <= last; pass++) {
        gap = gap_try[pass];
        total = 0;
        for (i = 0; i < n; i++) {
            w[i] = ui_text_width(names[i], px_try[pass]) + pad_try[pass];
            total += w[i] + (i ? gap : 0);
        }
        *px = px_try[pass];
        if (total <= room)
            break;
    }
    x = p->x + p->w - ui_pr_mg - total;         /* against the right margin */
    if (scr) {
        ui_pl_total = total;
        ui_pl_over = total > room;
        ui_pl_view.y = cy - ui_pr_row / 2;
        ui_pl_view.h = ui_pr_row;
        if (ui_pl_over) {                       /* v83: only the room between the arrows shows; the rest scrolls */
            double off;

            ui_pl_view.x = p->x + p->w - ui_pr_mg - room + UI_ARR_W;
            ui_pl_view.w = FFMAX(room - 2 * UI_ARR_W, 40);
            off = av_clipd(ui_pref_sr[row].off, 0.0, FFMAX(total - ui_pl_view.w, 0));
            x = ui_pl_view.x - (int)(off + 0.5);
        } else {
            ui_pl_view.x = x;
            ui_pl_view.w = total;
        }
    }
    ui_pl_title_x = p->x + ui_pr_mg + 10;
    for (i = 0; i < n; i++) {
        out[i].x = x;
        out[i].y = cy - FFMIN(32, ui_pr_row - 6) / 2;
        out[i].w = w[i];
        out[i].h = FFMIN(32, ui_pr_row - 6);
        x += w[i] + gap;
    }
    return n;
}

/* The width the page needs so that the name and all choices of a row fit, at the smallest text (not for a scrolling row) */
static int ui_pref_need_w(int row)
{
    const char *names[10];
    char store[10][20];
    int sel, n = ui_pref_choices(row, names, store, &sel), i, total = 0;

    for (i = 0; i < n; i++)
        total += ui_text_width(names[i], 14) + 8 + 3;
    return 2 * ui_pr_mg + ui_text_width(ui_pref_title(row), ui_pr_px) + 26 + UI_PREF_ICW + total;
}

/* Which choice of the row is at x, y? -1 if none. cy = the middle of the row on the screen. */
static int ui_pref_chip_at(int row, const SDL_Rect *p, int cy, int x, int y)
{
    SDL_Rect r[10];
    const char *names[10];
    char store[10][20];
    int n, i, sel, px;

    if (row < 0 || row >= UI_PREF_ROWS || ui_pref_slider(row) || row == UI_ROW_PICKER || row == UI_ROW_BAR)
        return -1;
    n = ui_pref_layout(row, p, cy, r, names, store, &sel, &px);
    if (ui_pref_scrolls(row) && ui_pl_over && (x < ui_pl_view.x || x >= ui_pl_view.x + ui_pl_view.w))
        return -1;                              /* the part that is scrolled out of sight */
    for (i = 0; i < n; i++)
        if (x >= r[i].x && x < r[i].x + r[i].w && y >= r[i].y && y < r[i].y + r[i].h)
            return i;
    return -1;
}

/* v83: is x, y on the arrow hint of a scrolling row? -1 = the left one, 1 = the right one, 0 = neither */
static int ui_pref_arrow_at(int row, const SDL_Rect *p, int cy, int x, int y)
{
    SDL_Rect r[10];
    const char *names[10];
    char store[10][20];
    int sel, px;

    if (!ui_pref_scrolls(row))
        return 0;
    ui_pref_layout(row, p, cy, r, names, store, &sel, &px);
    if (!ui_pl_over || y < cy - ui_pr_row / 2 || y >= cy + ui_pr_row / 2)
        return 0;
    if (x >= ui_pl_view.x - UI_ARR_W && x < ui_pl_view.x)
        return -1;
    if (x >= ui_pl_view.x + ui_pl_view.w && x < ui_pl_view.x + ui_pl_view.w + UI_ARR_W)
        return 1;
    return 0;
}

/* v83: one step of a scrolling choice row: it starts at the choice that is on, then glides to where the wheel, the arrows or the
   keys sent it. r = the choices as ui_pref_layout put them. */
static void ui_pref_scr_tick(int row, double dt, int sel, const SDL_Rect *r)
{
    UiSRow *sr = &ui_pref_sr[row];
    double mx = ui_pl_over ? FFMAX(ui_pl_total - ui_pl_view.w, 0) : 0.0;

    if (sr->fresh) {                            /* the first time: at the choice that is on */
        if (sel >= 0) {
            ui_sr_show(sr, r[sel].x + sr->off - ui_pl_view.x, r[sel].w, ui_pl_view.w, mx);
        } else {
            sr->off = sr->tgt = 0.0;
            sr->fresh = 0;
        }
        return;
    }
    if (ui_sr_step(sr, dt, mx))
        ui_prefs_anim = 1;
}

/* Pick choice number idx of a row and save the file */
static void ui_pref_choose(int row, int idx)
{
    if (row == 15 && !cfg_tabs)
        return;                                 /* v90b: the Home button does nothing without tabs: the row is greyed */
    row++;
    switch (row) {
    case 0: cfg_seek = ui_seek_choices[av_clip(idx, 0, 8)]; break;
    case 1: cfg_vol_step = ui_vol_steps[av_clip(idx, 0, 4)]; break;
    case 2: cfg_hide_delay = (int64_t)ui_hide_steps[av_clip(idx, 0, 8)] * 1000000; break;
    case 3: cfg_fullscreen = idx != 0; break;
    case 4:
        idx = av_clip(idx, 0, UI_NCOLORS - 1);
        cfg_bar_r = ui_colors[idx].r;
        cfg_bar_g = ui_colors[idx].g;
        cfg_bar_b = ui_colors[idx].b;
        break;
    case 5: cfg_remember_volume = idx != 0; break;
    case 6: cfg_quit_when_done = idx != 0; break;
    case 12: cfg_solid = idx != 0; break;       /* v83: Interface style: Glass or Solid */
    case 15:                                    /* v88: Interface layout: Tabs or Classic (the other tabs wait, paused) */
        cfg_tabs = idx == 0;
        break;
    case 16: cfg_home = idx != 0; break;        /* v90: Home button */
    default: cfg_wheel = av_clip(idx, 0, 2); break;
    }
    settings_save();
}

/* Change a setting (dir = -1 or 1 for the arrows) and save the file */
static av_unused void ui_pref_change(int row, int dir)
{
    int i;

    row++;
    switch (row) {
    case 0: {
        static const double st[] = { 0.3, 0.5, 1, 2, 3, 5, 10, 15, 30 };
        int b = 0, k;

        for (k = 1; k < 9; k++)
            if (fabs(st[k] - cfg_seek) < fabs(st[b] - cfg_seek))
                b = k;
        cfg_seek = st[av_clip(b + dir, 0, 8)];
        break;
    }
    case 1: cfg_vol_step = ui_step_list(ui_vol_steps, 5, cfg_vol_step, dir); break;
    case 2:
        cfg_hide_delay = (int64_t)ui_step_list(ui_hide_steps, 9, cfg_hide_delay / 1000000.0, dir) * 1000000;
        break;
    case 3: cfg_fullscreen = !cfg_fullscreen; break;
    case 4:
        i = (ui_color_index() + dir + UI_NCOLORS) % UI_NCOLORS;
        cfg_bar_r = ui_colors[i].r;
        cfg_bar_g = ui_colors[i].g;
        cfg_bar_b = ui_colors[i].b;
        break;
    case 5: cfg_remember_volume = !cfg_remember_volume; break;
    case 6: cfg_quit_when_done = !cfg_quit_when_done; break;
    default: cfg_wheel = (cfg_wheel + dir + 3) % 3; break;
    }
    settings_save();
}

/* ----- v46: the sliders. Each has a range, what it shows, and how it is put into the setting ----- */
static int ui_pref_drag = -1;           /* the slider that is being dragged (-1 = none) */

static double ui_sl_lo(int r)
{
    return r == 1 ? 0.5 : r == 0 ? 1.0 : 0.0;
}

static double ui_sl_hi(int r)
{
    return r == 0 ? 16.0 : r == 1 ? 30.0 : r == 7 ? 10.0 : r == 8 ? 120.0 : 100.0;
}

static double ui_sl_get(int r)
{
    switch (r) {
    case 0: return cfg_vol_step;
    case 1: return cfg_hide_delay / 1000000.0;
    case 7: return cfg_crossfade;
    case 8: return q_sleep_end ? ceil((q_sleep_end - av_gettime_relative()) / 60000000.0) : 0.0;     /* the minutes left of the timer that runs */
    case 9: return cfg_tint;
    default: return cfg_round;
    }
}

static void ui_sl_put(int r, double v)
{
    v = av_clipd(v, ui_sl_lo(r), ui_sl_hi(r));
    switch (r) {
    case 0: cfg_vol_step = (int)(v + 0.5); break;
    case 1:
        v = v < 3.0 ? floor(v * 10.0 + 0.5) / 10.0 : v < 10.0 ? floor(v * 2.0 + 0.5) / 2.0 : floor(v + 0.5);
        cfg_hide_delay = (int64_t)(v * 1000000.0);
        break;
    case 7: cfg_crossfade = (int)(v + 0.5); break;
    case 8: ui_sleep_set_minutes((int)(v + 0.5)); break;
    case 9: cfg_tint = (int)(v + 0.5); break;
    default: cfg_round = (int)(v + 0.5); break;
    }
}

static double ui_sl_t(int r)
{
    double v = av_clipd(ui_sl_get(r), ui_sl_lo(r), ui_sl_hi(r)), lo = ui_sl_lo(r), hi = ui_sl_hi(r);

    return r == 1 ? log(v / lo) / log(hi / lo) : (v - lo) / (hi - lo);      /* the hiding time is finer at the short end */
}

static void ui_sl_text(int r, char *out, size_t size)
{
    switch (r) {
    case 0: snprintf(out, size, "%d", cfg_vol_step); break;
    case 1: snprintf(out, size, "%g s", cfg_hide_delay / 1000000.0); break;
    case 7:
        if (cfg_crossfade)
            snprintf(out, size, "%d s", cfg_crossfade);
        else
            snprintf(out, size, "Off");
        break;
    case 8:
        if (q_sleep_end)
            snprintf(out, size, "%d min", (int)ui_sl_get(8));
        else
            snprintf(out, size, q_sleep_item ? "Track end" : "Off");
        break;
    case 9: snprintf(out, size, "%d%%", cfg_tint); break;
    default:
        if (cfg_round)
            snprintf(out, size, "%d%%", cfg_round);
        else
            snprintf(out, size, "Square");
        break;
    }
}

/* One step of the arrow keys and of a notch of the wheel */
static void ui_sl_nudge(int r, int dir)
{
    double v = ui_sl_get(r), st;

    st = r == 1 ? (v < 3.0 - 0.01 || (dir < 0 && v <= 3.0 + 0.01) ? 0.1 : v < 10.0 - 0.01 || (dir < 0 && v <= 10.0 + 0.01) ? 0.5 : 1.0) :
         r == 8 ? 5.0 : r >= 9 ? 5.0 : 1.0;
    if (r == 8 && dir < 0 && v <= 5.0)
        v = 5.0;                                /* down from 5 minutes: off */
    ui_sl_put(r, v + dir * st);
    settings_save();
}

/* Where the slider of a row is: the track from x0 to x1, the value after it. The same column for every row. */
static void ui_sl_geom(const SDL_Rect *p, int *x0, int *x1, int *xr)
{
    int vw = ui_text_width("120 min", ui_pr_px) + 6;

    *xr = p->x + p->w - ui_pr_mg;
    *x0 = p->x + ui_pr_mg + UI_PREF_ICW + ui_text_width("Hide bars after", ui_pr_px) + 30;
    *x1 = *xr - vw - 18;
    if (*x1 - *x0 < 70)
        *x0 = *x1 - 70;
}

static int ui_sl_hit(const SDL_Rect *p, int r, int x)
{
    int x0, x1, xr;

    ui_sl_geom(p, &x0, &x1, &xr);
    return x >= x0 - 12 && x <= x1 + 12;
}

static void ui_sl_drag_to(const SDL_Rect *p, int r, int x)
{
    int x0, x1, xr;
    double t, lo = ui_sl_lo(r), hi = ui_sl_hi(r);

    ui_sl_geom(p, &x0, &x1, &xr);
    t = av_clipd((double)(x - x0) / FFMAX(x1 - x0, 1), 0.0, 1.0);
    ui_sl_put(r, r == 1 ? lo * pow(hi / lo, t) : lo + (hi - lo) * t);
}

static void ui_sl_draw(const SDL_Rect *p, int r, int cy)
{
    SDL_Rect tr, fill;
    char text[32];
    int x0, x1, xr, hot = r == ui_prefs_hover || r == ui_pref_drag;
    double t = av_clipd(ui_sl_t(r), 0.0, 1.0);

    ui_sl_geom(p, &x0, &x1, &xr);
    tr.x = x0;
    tr.h = hot ? 8 : 6;                         /* v47: no knob: the track thickens a little under the mouse */
    tr.y = cy - tr.h / 2;
    tr.w = x1 - x0;
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 45);
    ui_pill(&tr);                               /* the track, as on the seek bar */
    fill = tr;
    fill.w = t > 0.0 ? FFMAX((int)(tr.w * t), tr.h) : 0;       /* v47: no stub at the start (the knob used to hide it) */
    SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255), av_clip(cfg_bar_b + 60, 0, 255),
                           hot ? 235 : 200);
    if (fill.w > 0)
        ui_pill(&fill);                         /* the part before the value: a lighter shade of the bar color */
    ui_sl_text(r, text, sizeof(text));
    ui_label(xr - ui_text_width(text, ui_pr_px), cy, text, ui_pr_px, hot ? 255 : 225, hot ? 255 : 225, hot ? 255 : 225, 255);
    if (r == 8 && q_sleep_end)
        ui_prefs_anim = 1;                      /* the timer runs: the knob follows it */
}

/* ===== v83: the page of the Preferences: categories on the left, a page that scrolls on the right ===== */

static int ui_pf_in(const SDL_Rect *r, int x, int y)
{
    return x >= r->x && x < r->x + r->w && y >= r->y && y < r->y + r->h;
}

/* ----- search: the words typed must all be in the name of a setting, in its category or in the words that go with it ----- */
static const char *const ui_pref_keys[UI_PREF_ROWS] = {
    "volume loudness sound arrows keys step",                       /* 0 Volume step */
    "hide bars controls cursor timeout delay seconds idle",         /* 1 Hide bars after */
    "full screen fullscreen window open start maximize",            /* 2 Start fullscreen */
    "accent colour color theme presets pink highlight hue",         /* 3 Accent color */
    "remember volume restore last level start sound",               /* 4 Remember volume */
    "quit exit close end finish queue idle",                        /* 5 Quit when the queue ends */
    "scroll wheel swipe mouse touchpad seek volume navigation",     /* 6 Scroll action */
    "", "",                                                         /* 7 and 8 are in the queue menu */
    "glass tint veil blur frosted strength dark panel",             /* 9 Glass tint */
    "roundness round corners radius square pill",                   /* 10 Roundness */
    "interface style glass solid look theme blur plain fill",       /* 11 Interface style */
    "colour color picker hex rgb hue seek volume glass accent follow swatches recent preview",   /* 12 Colour picker */
    "control bar buttons layout drag play pause skip mute elements order",                      /* 13 Control bar */
    "interface layout tabs classic strip browser title bar",                                     /* 14 Interface layout */
    "home button tab strip stop idle screen browser queue"                                       /* 15 Home button (v90) */
};

static int ui_ps_active(void)                   /* search is on: the box has the focus or something is typed */
{
    return ui_ps_focus || ui_ps_q[0];
}

static int ui_ps_match(const Setting *s)
{
    char hay[320], q[UI_PS_MAX + 1], *tok, *sv = NULL;
    const char *cat = s->cat >= 0 && s->cat < SC_N ? ui_cat_name[s->cat] : "";
    int i;

    snprintf(hay, sizeof(hay), "%s %s %s", s->label ? s->label : "", cat,
             s->row >= 0 && s->row < UI_PREF_ROWS ? ui_pref_keys[s->row] : "");
    for (i = 0; hay[i]; i++)
        hay[i] = (char)av_tolower(hay[i]);
    snprintf(q, sizeof(q), "%s", ui_ps_q);
    for (i = 0; q[i]; i++)
        q[i] = (char)av_tolower(q[i]);
    for (tok = strtok_r(q, " ", &sv); tok; tok = strtok_r(NULL, " ", &sv))
        if (!strstr(hay, tok))
            return 0;
    return 1;
}

/* What the page shows changed (a letter typed, a letter taken away, search put away): back to the top, rows open at their choice */
static void ui_ps_changed(void)
{
    int i;

    ui_pg_off = ui_pg_tgt = 0.0;
    ui_prefs_hover = -1;
    for (i = 0; i < UI_PREF_ROWS; i++)
        ui_pref_sr[i].fresh = 1;
}

static void ui_ps_close(void)                   /* the x: search is put away and the page of the category shows again */
{
    ui_ps_q[0] = 0;
    ui_ps_focus = 0;
    ui_ps_changed();
}

static void ui_ps_add(const char *t)
{
    size_t n = strlen(ui_ps_q);

    if (n + strlen(t) > UI_PS_MAX)
        return;
    for (; *t; t++) {
        if ((unsigned char)*t < 0x20 || (*t == ' ' && n == 0))
            continue;
        ui_ps_q[n++] = *t;
        ui_ps_q[n] = 0;
    }
    ui_ps_changed();
}

static void ui_ps_back(void)
{
    size_t n = strlen(ui_ps_q);

    while (n > 0 && ((unsigned char)ui_ps_q[n - 1] & 0xC0) == 0x80)
        n--;                                    /* the rest of a letter that is more than one byte */
    if (n > 0)
        n--;
    ui_ps_q[n] = 0;
    ui_ps_changed();
}

/* The search box is on the right of the title; the x is at the very right and only there while search is on */
/* v89: the title of the panel: the docked page is the tab's own page (the short name when the panel is narrow) */
static const char *ui_pref_head_title(const SDL_Rect *p)
{
    (void)p;
    return "Preferences";                       /* v90c: short: it sits above the categories */
}

static SDL_Rect ui_pg_view(const SDL_Rect *p);
#define UI_PS_H 34                              /* v90b: the floating search pill */
#define UI_PS_PAD 52                            /* v90b: the room the page leaves at its top for it */
#define UI_SB_HIT 14                            /* v90b: how wide the zone is where a scroll bar can be taken */
#define UI_PG_INSET 12                          /* v90c: the page starts this far under the top edge of the panel (the corner is round); its first row is under the header */
static double ui_ps_t = 0.0;                    /* v90c: the search pill: 0 = only its icon, 1 = grown */

/* v90b: a floating pill for a panel (the panels are drawn straight on the window, so it is a smoked, frosted pill, not a blurred one) */
static void ui_pnl_pill(const SDL_Rect *t, int hot, int focus)
{
    SDL_Rect g = { t->x - 1, t->y - 1, t->w + 2, t->h + 2 };
    int i;

    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    if (ui_shadows_on)
        for (i = 3; i >= 1; i--) {
            SDL_Rect e = { t->x - i * 2, t->y - i * 2 + 4, t->w + i * 4, t->h + i * 4 };

            SDL_SetRenderDrawColor(renderer, 0, 0, 0, 14);
            ui_pill(&e);
        }
    if (focus)
        SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 150);
    else
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 26);
    ui_pill(&g);                                /* the fine rim */
    SDL_SetRenderDrawColor(renderer, hot ? 44 : 26, hot ? 48 : 29, hot ? 58 : 36, 235);
    ui_pill(t);
}

static void ui_ps_geom(const SDL_Rect *p, SDL_Rect *box, SDL_Rect *xb)
{
    SDL_Rect v = ui_pg_view(p);
    int h = FFMAX(FFMIN(UI_PS_H, UI_PREF_HEAD - 6), 22), full, w, right;

    full = av_clip(v.w * 6 / 10, 170, 380);
    full = FFMAX(FFMIN(full, v.w - 2 * ui_pr_mg), h);
    w = h + (int)((full - h) * ui_ps_t + 0.5);  /* v90c: it grows out of its icon, to the left */
    right = v.x + v.w - ui_pr_mg;
    box->w = w;
    box->h = h;
    box->x = right - w;
    box->y = p->y + (UI_PREF_HEAD - h) / 2;
    xb->w = xb->h = h;                          /* the x sits at the right end, where the icon was */
    xb->x = right - h;
    xb->y = box->y;
}

static void ui_ps_draw(const SDL_Rect *p)
{
    SDL_Rect box, xb, v = ui_pg_view(p);
    char shown[UI_PS_MAX + 1];
    const char *s = ui_ps_q;
    int cy, tx, room, on = ui_ps_active(), px = 15, ink = ui_ink_dark, i, sh;
    static int64_t last = 0;
    int64_t now = av_gettime_relative();
    double dt = now - last > 100000 ? 0.016 : (now - last) / 1000000.0, tg = on ? 1.0 : 0.0, veil = av_clipd(ui_pg_off / 30.0, 0.0, 1.0);

    last = now;
    ui_ps_t += (tg - ui_ps_t) * (1.0 - exp(-dt / 0.055));
    if (fabs(tg - ui_ps_t) < 0.004)
        ui_ps_t = tg;
    else
        ui_prefs_anim = 1;                      /* the pill is still growing or shrinking */
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    sh = UI_PREF_HEAD - (v.y - p->y) + 4;
    if (!cfg_solid && veil > 0.0 && sh > 4)     /* a soft veil under the header, once rows pass behind it */
        for (i = 0; i < sh; i += 2) {
            SDL_Rect vr = { v.x + 4, v.y + i, v.w - 8, 2 };

            SDL_SetRenderDrawColor(renderer, 10, 12, 16, (int)(150.0 * veil) * (sh - i) / sh);
            SDL_RenderFillRect(renderer, &vr);
        }
    ui_ink_dark = 0;                            /* the pill is smoked: white text on it, in Solid too */
    ui_ps_geom(p, &box, &xb);
    cy = box.y + box.h / 2;
    SDL_SetRenderDrawColor(renderer, 26, 29, 36, (int)(255.0 * av_clipd(ui_ps_t * 4.0, 0.0, 1.0)));
    ui_pill(&box);                              /* solid underneath once it grows, so the rows behind do not show through */
    ui_pnl_pill(&box, ui_pf_in(&box, ui_prefs_mx, ui_prefs_my), ui_ps_focus);
    if (on)
        ui_ib_add(&box);
    ui_icon(UI_IC_SEARCH, box.x + (box.h - 16) / 2, cy, 16, 245, 245, 245, on ? 235 : 215);
    tx = box.x + box.h + 2;
    room = xb.x - 6 - tx;
    if (room > 24 && ui_ps_t > 0.05) {
        SDL_Rect cr = { tx, box.y, room, box.h };
        int a = (int)(255.0 * ui_ps_t * ui_ps_t);

        SDL_RenderSetClipRect(renderer, &cr);   /* the text only shows where the pill already is */
        if (!ui_ps_q[0]) {
            ui_label(tx, cy, "Search settings", box.h >= 28 ? px : 13, 245, 245, 245, a * 130 / 255);
        } else {
            snprintf(shown, sizeof(shown), "%s", ui_ps_q);
            s = shown;
            while (*s && ui_text_width(s, px) > room - 4) {     /* a long text shows its end */
                s++;
                while (((unsigned char)*s & 0xC0) == 0x80)
                    s++;
            }
            ui_label(tx, cy, s, px, 245, 245, 245, a);
        }
        if (ui_ps_focus && ui_ps_t > 0.9) {
            if ((av_gettime_relative() / 500000) & 1) {
                SDL_Rect caret = { tx + (ui_ps_q[0] ? ui_text_width(s, px) : 0) + 1, box.y + 6, 1, box.h - 12 };

                SDL_SetRenderDrawColor(renderer, 245, 245, 245, 255);
                SDL_RenderFillRect(renderer, &caret);
            }
            ui_prefs_anim = 1;                  /* the caret blinks */
        }
        SDL_RenderSetClipRect(renderer, NULL);
    }
    if (on && ui_ps_t > 0.5) {                  /* the x: it closes the search */
        int hot = ui_pf_in(&xb, ui_prefs_mx, ui_prefs_my), xa = (int)(255.0 * av_clipd((ui_ps_t - 0.5) * 2.0, 0.0, 1.0));

        if (hot) {
            SDL_Rect xr = { xb.x + 3, xb.y + 3, xb.w - 6, xb.h - 6 };

            SDL_SetRenderDrawColor(renderer, 255, 255, 255, xa / 6);
            ui_pill(&xr);
        }
        ui_icon(UI_IC_X, xb.x + (xb.w - 14) / 2, cy, 14, 245, 245, 245, hot ? xa : xa * 4 / 5);
    }
    ui_ink_dark = ink;
}

/* A left click in the panel: the x closes the search, the box takes the typing, anywhere else leaves the box (what was typed stays) */
static int ui_ps_click(const SDL_Rect *p, int x, int y)
{
    SDL_Rect box, xb;

    ui_ps_geom(p, &box, &xb);
    if (ui_ps_active() && ui_pf_in(&xb, x, y)) {
        ui_ps_close();
        return 1;
    }
    if (ui_pf_in(&box, x, y)) {
        ui_ps_focus = 1;
        return 1;
    }
    ui_ps_focus = 0;
    return 0;
}

/* ----- the colour picker ----- */
#define UI_CP_NREC 8                    /* recent colors kept */
#define UI_CP_S 148                     /* the side of the square */
#define UI_CP_TG 28                     /* the height of the row of targets */
static const char *const ui_cp_tname[4] = { "Accent", "Seek bar", "Volume bar", "Glass" };
static int ui_cp_drag = 0;                  /* 1 = the square is being dragged, 2 = the hue strip */
static double ui_cp_hue = 330.0, ui_cp_sat = 0.7, ui_cp_val = 0.9;      /* where the picker is (hue 0 to 360, the rest 0 to 1) */
static int ui_cp_last = -2;                 /* the color (0xRRGGBB) the picker put last: a different one in the setting was changed from outside */
static int ui_cp_focus = 0;                 /* 1 = the hex field is being typed in */
static int ui_cp_fresh = 0;                 /* 1 = the first key typed in the field replaces what it shows */
static char ui_cp_hex[8] = "";              /* the text of the field */

typedef struct {
    SDL_Rect tg[4], sq, hue, prev, hex, fol, rec[UI_CP_NREC], rst;
} UiCpGeom;

static int ui_cp_height(int qw)             /* the picker needs more room in a narrow page (its right column wraps) */
{
    return qw < 440 ? 236 : 196;
}

static void ui_cp_rgb2hsv(int r, int g, int b, double *h, double *s, double *v)
{
    double rf = r / 255.0, gf = g / 255.0, bf = b / 255.0, mx = FFMAX3(rf, gf, bf), mn = FFMIN3(rf, gf, bf), d = mx - mn;

    *v = mx;
    *s = mx > 0.0 ? d / mx : 0.0;
    if (d <= 0.0)
        return;                                 /* a gray has no hue: it stays as it was */
    if (mx == rf)
        *h = 60.0 * fmod((gf - bf) / d, 6.0);
    else if (mx == gf)
        *h = 60.0 * ((bf - rf) / d + 2.0);
    else
        *h = 60.0 * ((rf - gf) / d + 4.0);
    if (*h < 0.0)
        *h += 360.0;
}

static void ui_cp_hsv2rgb(double h, double s, double v, int *r, int *g, int *b)
{
    double hh = fmod(h, 360.0) / 60.0, c = v * s, x = c * (1.0 - fabs(fmod(hh, 2.0) - 1.0)), m = v - c, rf, gf, bf;

    switch (av_clip((int)hh, 0, 5)) {
    case 0:  rf = c; gf = x; bf = 0; break;
    case 1:  rf = x; gf = c; bf = 0; break;
    case 2:  rf = 0; gf = c; bf = x; break;
    case 3:  rf = 0; gf = x; bf = c; break;
    case 4:  rf = x; gf = 0; bf = c; break;
    default: rf = c; gf = 0; bf = x; break;
    }
    *r = av_clip((int)((rf + m) * 255.0 + 0.5), 0, 255);
    *g = av_clip((int)((gf + m) * 255.0 + 0.5), 0, 255);
    *b = av_clip((int)((bf + m) * 255.0 + 0.5), 0, 255);
}

/* The color the picker edits now (the accent's if the seek bar, volume bar or glass follows it) */
static void ui_cp_get(int *r, int *g, int *b)
{
    switch (ui_cp_target) {
    case 1:  ui_col_pick(cfg_seekc, r, g, b); break;
    case 2:  ui_col_pick(cfg_volc, r, g, b); break;
    case 3:  ui_col_pick(cfg_glassc, r, g, b); break;
    default: *r = cfg_bar_r; *g = cfg_bar_g; *b = cfg_bar_b; break;
    }
}

static void ui_cp_set(int r, int g, int b)
{
    int packed = (r << 16) | (g << 8) | b;

    switch (ui_cp_target) {
    case 1:  cfg_seekc = packed; break;
    case 2:  cfg_volc = packed; break;
    case 3:  cfg_glassc = packed; break;
    default: cfg_bar_r = r; cfg_bar_g = g; cfg_bar_b = b; break;
    }
    ui_cp_last = packed;
}

static int ui_cp_follows(void)
{
    return ui_cp_target == 1 ? cfg_seekc < 0 : ui_cp_target == 2 ? cfg_volc < 0 : ui_cp_target == 3 ? cfg_glassc < 0 : 0;
}

/* The picker takes its place from the setting when the setting was changed from outside (a preset, another target, the file) */
static void ui_cp_sync(void)
{
    int r, g, b, packed;

    ui_cp_get(&r, &g, &b);
    packed = (r << 16) | (g << 8) | b;
    if (packed == ui_cp_last)
        return;
    ui_cp_rgb2hsv(r, g, b, &ui_cp_hue, &ui_cp_sat, &ui_cp_val);
    ui_cp_last = packed;
}

static void ui_cp_apply(void)
{
    int r, g, b;

    ui_cp_hsv2rgb(ui_cp_hue, ui_cp_sat, ui_cp_val, &r, &g, &b);
    ui_cp_set(r, g, b);
}

static int ui_cp_recent_get(int i)          /* the i-th recent color (0xRRGGBB), or -1 */
{
    const char *p = cfg_recent;
    char *e;

    while (*p) {
        while (*p == ' ')
            p++;
        if (!*p)
            break;
        if (i-- == 0) {
            unsigned long v = strtoul(p, &e, 16);

            return e - p == 6 ? (int)v : -1;
        }
        while (*p && *p != ' ')
            p++;
    }
    return -1;
}

static void ui_cp_recent_push(int packed)   /* the newest first, no color twice, UI_CP_NREC at most */
{
    char tmp[sizeof(cfg_recent)], out[sizeof(cfg_recent)], *tok, *sv = NULL;
    int n = 1;

    snprintf(out, sizeof(out), "%06X", packed & 0xFFFFFF);
    snprintf(tmp, sizeof(tmp), "%s", cfg_recent);
    for (tok = strtok_r(tmp, " ", &sv); tok && n < UI_CP_NREC; tok = strtok_r(NULL, " ", &sv)) {
        size_t l = strlen(out);

        if (strlen(tok) != 6 || (int)strtoul(tok, NULL, 16) == (packed & 0xFFFFFF))
            continue;
        snprintf(out + l, sizeof(out) - l, " %s", tok);
        n++;
    }
    snprintf(cfg_recent, sizeof(cfg_recent), "%s", out);
}

/* The color is settled (the button was let go, Enter in the field): remember it and save the file */
static void ui_cp_commit(void)
{
    int r, g, b;

    ui_cp_get(&r, &g, &b);
    ui_cp_recent_push((r << 16) | (g << 8) | b);
    settings_save();
}

static void ui_cp_blur(void)                /* leave the hex field */
{
    if (ui_cp_focus && strlen(ui_cp_hex) == 6)
        ui_cp_commit();
    ui_cp_focus = 0;
    ui_cp_last = -2;                        /* the field shows the color again */
}

static void ui_cp_follow_toggle(void)
{
    int r, g, b;

    ui_cp_get(&r, &g, &b);
    if (ui_cp_follows()) {
        ui_cp_set(r, g, b);                 /* its own color from now on: the one it shows */
    } else {
        if (ui_cp_target == 1)
            cfg_seekc = -1;
        else if (ui_cp_target == 2)
            cfg_volc = -1;
        else if (ui_cp_target == 3)
            cfg_glassc = -1;
        ui_cp_last = -2;
    }
    settings_save();
}

static void ui_cp_reset_all(void)           /* the four colors back to their defaults (the table knows them) */
{
    int i;

    for (i = 0; i < SETTINGS_N; i++) {
        const char *k = settings_table[i].key;

        if (!strcmp(k, "bar_color") || !strcmp(k, "seek_color") || !strcmp(k, "volume_color") || !strcmp(k, "glass_color"))
            setting_reset(&settings_table[i]);
    }
    ui_cp_last = -2;
    settings_save();
}

/* Where everything of the picker goes, in the rectangle q of the page */
static void ui_cp_geom(const SDL_Rect *q, UiCpGeom *G)
{
    int i, x = q->x, by = q->y + UI_CP_TG + 10, rc, rw, y, per, fw;

    for (i = 0; i < 4; i++) {
        G->tg[i].x = x;
        G->tg[i].y = q->y;
        G->tg[i].w = ui_text_width(ui_cp_tname[i], 15) + 26;
        G->tg[i].h = UI_CP_TG;
        x += G->tg[i].w + 6;
    }
    G->sq.x = q->x;
    G->sq.y = by;
    G->sq.w = G->sq.h = UI_CP_S;
    G->hue.x = q->x + UI_CP_S + 10;
    G->hue.y = by;
    G->hue.w = 14;
    G->hue.h = UI_CP_S;
    rc = G->hue.x + G->hue.w + 18;              /* the right column: preview, hex field, follow, recent, reset */
    rw = FFMAX(q->x + q->w - rc, 60);
    y = by;
    G->prev.x = rc;
    G->prev.y = y;
    G->prev.w = rw;
    G->prev.h = 36;
    y += 42;
    G->hex.x = rc;
    G->hex.y = y;
    G->hex.w = 100;
    G->hex.h = 26;
    fw = ui_text_width("Follow accent", 14) + 22;
    G->fol.w = fw;
    G->fol.h = 26;
    if (rc + 108 + fw <= q->x + q->w) {
        G->fol.x = rc + 108;
        G->fol.y = y;
    } else {                                    /* a narrow page: it goes under the field */
        y += 32;
        G->fol.x = rc;
        G->fol.y = y;
    }
    y += 32;
    per = FFMAX((rw + 4) / 24, 1);
    for (i = 0; i < UI_CP_NREC; i++) {
        G->rec[i].x = rc + (i % per) * 24;
        G->rec[i].y = y + (i / per) * 26;
        G->rec[i].w = G->rec[i].h = 20;
    }
    y += ((UI_CP_NREC + per - 1) / per) * 26 + 4;
    G->rst.x = rc;
    G->rst.y = y;
    G->rst.w = ui_text_width("Reset colours", 14) + 24;
    G->rst.h = 24;
}

static void ui_cp_vtx(SDL_Vertex *v, double x, double y, int r, int g, int b, int a)
{
    v->position.x = (float)x;
    v->position.y = (float)y;
    v->color.r = (Uint8)r;
    v->color.g = (Uint8)g;
    v->color.b = (Uint8)b;
    v->color.a = (Uint8)a;
    v->tex_coord.x = v->tex_coord.y = 0.0f;
}

static void ui_cp_draw(const SDL_Rect *q)
{
    static const int tri[6] = { 0, 1, 2, 1, 3, 2 };
    UiCpGeom G;
    SDL_Vertex v[4];
    SDL_Rect m;
    int i, k, cr, cg, cb, hr, hg, hb, ar, ag, ab;
    char text[16];
    double hv;

    ui_cp_geom(q, &G);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_cp_hsv2rgb(ui_cp_hue, ui_cp_sat, ui_cp_val, &cr, &cg, &cb);
    ui_cp_hsv2rgb(ui_cp_hue, 1.0, 1.0, &hr, &hg, &hb);

    for (i = 0; i < 4; i++) {                   /* what the picker edits */
        int on = i == ui_cp_target, hot = ui_pf_in(&G.tg[i], ui_prefs_mx, ui_prefs_my);

        if (on) {
            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 70);
            ui_pill(&G.tg[i]);
        } else if (hot) {
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 26);
            ui_pill(&G.tg[i]);
        }
        ui_label_c(G.tg[i].x + G.tg[i].w / 2, G.tg[i].y + G.tg[i].h / 2, ui_cp_tname[i], 15,
                   on ? av_clip(cfg_bar_r + 40, 0, 255) : hot ? 255 : 215, on ? av_clip(cfg_bar_g + 40, 0, 255) : hot ? 255 : 215,
                   on ? av_clip(cfg_bar_b + 40, 0, 255) : hot ? 255 : 215, 255);
    }

    /* the square: white to the hue from left to right, then clear to black from top to bottom */
    ui_cp_vtx(&v[0], G.sq.x, G.sq.y, 255, 255, 255, 255);
    ui_cp_vtx(&v[1], G.sq.x + G.sq.w, G.sq.y, hr, hg, hb, 255);
    ui_cp_vtx(&v[2], G.sq.x, G.sq.y + G.sq.h, 255, 255, 255, 255);
    ui_cp_vtx(&v[3], G.sq.x + G.sq.w, G.sq.y + G.sq.h, hr, hg, hb, 255);
    SDL_RenderGeometry(renderer, NULL, v, 4, tri, 6);
    ui_cp_vtx(&v[0], G.sq.x, G.sq.y, 0, 0, 0, 0);
    ui_cp_vtx(&v[1], G.sq.x + G.sq.w, G.sq.y, 0, 0, 0, 0);
    ui_cp_vtx(&v[2], G.sq.x, G.sq.y + G.sq.h, 0, 0, 0, 255);
    ui_cp_vtx(&v[3], G.sq.x + G.sq.w, G.sq.y + G.sq.h, 0, 0, 0, 255);
    SDL_RenderGeometry(renderer, NULL, v, 4, tri, 6);
    m.w = m.h = 14;                             /* the ring on the square */
    m.x = G.sq.x + (int)(ui_cp_sat * (G.sq.w - 1) + 0.5) - 7;
    m.y = G.sq.y + (int)((1.0 - ui_cp_val) * (G.sq.h - 1) + 0.5) - 7;
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 130);
    ui_pill(&m);
    m.x += 1; m.y += 1; m.w -= 2; m.h -= 2;
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 245);
    ui_pill(&m);
    m.x += 2; m.y += 2; m.w -= 4; m.h -= 4;
    SDL_SetRenderDrawColor(renderer, cr, cg, cb, 255);
    ui_pill(&m);

    for (k = 0; k < 6; k++) {                   /* the hue strip: six steps from red round to red */
        int r1, g1, b1, r2, g2, b2;
        double y0 = G.hue.y + k * G.hue.h / 6.0, y1 = G.hue.y + (k + 1) * G.hue.h / 6.0;

        ui_cp_hsv2rgb(k * 60.0, 1.0, 1.0, &r1, &g1, &b1);
        ui_cp_hsv2rgb((k + 1) * 60.0, 1.0, 1.0, &r2, &g2, &b2);
        ui_cp_vtx(&v[0], G.hue.x, y0, r1, g1, b1, 255);
        ui_cp_vtx(&v[1], G.hue.x + G.hue.w, y0, r1, g1, b1, 255);
        ui_cp_vtx(&v[2], G.hue.x, y1, r2, g2, b2, 255);
        ui_cp_vtx(&v[3], G.hue.x + G.hue.w, y1, r2, g2, b2, 255);
        SDL_RenderGeometry(renderer, NULL, v, 4, tri, 6);
    }
    hv = G.hue.y + ui_cp_hue / 360.0 * (G.hue.h - 1);
    m.x = G.hue.x - 3;
    m.w = G.hue.w + 6;
    m.h = 7;
    m.y = (int)(hv + 0.5) - 3;
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 130);
    ui_pill(&m);
    m.x += 1; m.y += 1; m.w -= 2; m.h -= 2;
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 245);
    ui_pill(&m);

    {                                           /* the preview card: the glass, the seek bar, the volume bar, the accent and the glass color */
        int fr, fg, fb, gr, gg, gb, sr, sg, sb, vr, vg, vb;
        SDL_Rect sb_r, vb_r, dot;

        ui_col_pick(cfg_glassc, &gr, &gg, &gb);
        if (cfg_solid) {
            ui_solid_fill(&fr, &fg, &fb);
            SDL_SetRenderDrawColor(renderer, fr, fg, fb, 255);
        } else {
            SDL_SetRenderDrawColor(renderer, 22 + gr / 16, 24 + gg / 16, 28 + gb / 16, 235);
        }
        ui_rr_fill(&G.prev, (int)(10 * ui_round_k() + 0.5));
        ui_col_pick(cfg_seekc, &sr, &sg, &sb);
        ui_col_pick(cfg_volc, &vr, &vg, &vb);
        sb_r.x = G.prev.x + 12; sb_r.y = G.prev.y + 9; sb_r.w = (G.prev.w - 24) * 55 / 100; sb_r.h = 6;
        vb_r.x = G.prev.x + 12; vb_r.y = G.prev.y + 21; vb_r.w = (G.prev.w - 24) * 30 / 100; vb_r.h = 6;
        ui_bar_c(&sb_r, 0.62, sr, sg, sb);
        ui_bar_c(&vb_r, 0.8, vr, vg, vb);
        dot.w = dot.h = 12;
        dot.y = G.prev.y + 12;
        dot.x = G.prev.x + G.prev.w - 44;
        SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 255);
        ui_pill(&dot);
        dot.x += 20;
        SDL_SetRenderDrawColor(renderer, gr, gg, gb, 255);
        ui_pill(&dot);
    }

    SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, ui_cp_focus ? 90 : 0);     /* the hex field */
    if (ui_cp_focus)
        ui_pill(&G.hex);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, ui_cp_focus ? 18 : 24);
    ui_pill(&G.hex);
    ui_ib_add(&G.hex);                          /* v90b */
    if (!ui_cp_focus)
        snprintf(ui_cp_hex, sizeof(ui_cp_hex), "%06X", (cr << 16) | (cg << 8) | cb);
    snprintf(text, sizeof(text), "#%s", ui_cp_hex);
    ui_label(G.hex.x + 12, G.hex.y + G.hex.h / 2, text, 15, 235, 235, 235, 255);
    if (ui_cp_focus) {
        if ((av_gettime_relative() / 500000) & 1) {
            SDL_Rect caret = { G.hex.x + 12 + ui_text_width(text, 15) + 1, G.hex.y + 5, 1, G.hex.h - 10 };

            SDL_SetRenderDrawColor(renderer, 235, 235, 235, 255);
            SDL_RenderFillRect(renderer, &caret);
        }
        ui_prefs_anim = 1;                      /* the caret blinks */
    }

    if (ui_cp_target != 0) {                    /* the seek bar, the volume bar and the glass can follow the accent */
        int on = ui_cp_follows(), hot = ui_pf_in(&G.fol, ui_prefs_mx, ui_prefs_my);

        if (on)
            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 80);
        else
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 34 : 22);
        ui_pill(&G.fol);
        ui_label_c(G.fol.x + G.fol.w / 2, G.fol.y + G.fol.h / 2, "Follow accent", 14,
                   on ? av_clip(cfg_bar_r + 40, 0, 255) : 215, on ? av_clip(cfg_bar_g + 40, 0, 255) : 215,
                   on ? av_clip(cfg_bar_b + 40, 0, 255) : 215, 255);
    }

    for (i = 0; i < UI_CP_NREC; i++) {          /* the colors used lately */
        int c = ui_cp_recent_get(i);

        if (c < 0) {
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 16);
            ui_pill(&G.rec[i]);
            continue;
        }
        if (ui_pf_in(&G.rec[i], ui_prefs_mx, ui_prefs_my)) {
            SDL_Rect ring = { G.rec[i].x - 2, G.rec[i].y - 2, G.rec[i].w + 4, G.rec[i].h + 4 };

            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 130);
            ui_pill(&ring);
        }
        ui_col_pick(c, &ar, &ag, &ab);
        SDL_SetRenderDrawColor(renderer, ar, ag, ab, 255);
        ui_pill(&G.rec[i]);
    }

    SDL_SetRenderDrawColor(renderer, 255, 255, 255, ui_pf_in(&G.rst, ui_prefs_mx, ui_prefs_my) ? 34 : 22);
    ui_pill(&G.rst);
    ui_label_c(G.rst.x + G.rst.w / 2, G.rst.y + G.rst.h / 2, "Reset colours", 14, 215, 215, 215, 255);
}

static void ui_cp_drag_to(const UiCpGeom *G, int x, int y)
{
    if (ui_cp_drag == 1) {
        ui_cp_sat = av_clipd((double)(x - G->sq.x) / FFMAX(G->sq.w - 1, 1), 0.0, 1.0);
        ui_cp_val = 1.0 - av_clipd((double)(y - G->sq.y) / FFMAX(G->sq.h - 1, 1), 0.0, 1.0);
    } else if (ui_cp_drag == 2) {
        ui_cp_hue = 360.0 * av_clipd((double)(y - G->hue.y) / FFMAX(G->hue.h - 1, 1), 0.0, 0.9999);
    }
    ui_cp_apply();
}

/* Take the six digits of the field as the color */
static void ui_cp_hex_apply(void)
{
    unsigned v;
    int r, g, b;

    if (strlen(ui_cp_hex) != 6)
        return;
    v = (unsigned)strtoul(ui_cp_hex, NULL, 16);
    r = (v >> 16) & 255;
    g = (v >> 8) & 255;
    b = v & 255;
    ui_cp_set(r, g, b);
    ui_cp_rgb2hsv(r, g, b, &ui_cp_hue, &ui_cp_sat, &ui_cp_val);
}

/* Typing in the hex field (it uses every key and all typing while it has the focus). Returns 1. */
static int ui_cp_hex_event(SDL_Event *ev)
{
    size_t n = strlen(ui_cp_hex);

    if (ev->type == SDL_TEXTINPUT) {
        const char *t = ev->text.text;

        if (ui_cp_fresh) {
            ui_cp_hex[0] = 0;
            n = 0;
            ui_cp_fresh = 0;
        }
        for (; *t; t++)
            if (av_isxdigit(*t) && n < 6) {
                ui_cp_hex[n++] = (char)av_toupper(*t);
                ui_cp_hex[n] = 0;
            }
        ui_cp_hex_apply();
    } else if (ev->type == SDL_KEYDOWN) {
        SDL_Keycode k = ev->key.keysym.sym;

        if (k == SDLK_BACKSPACE) {
            if (ui_cp_fresh) {
                ui_cp_hex[0] = 0;
                ui_cp_fresh = 0;
            } else if (n) {
                ui_cp_hex[n - 1] = 0;
            }
        } else if (k == SDLK_RETURN || k == SDLK_KP_ENTER) {
            ui_cp_blur();
        } else if (k == SDLK_ESCAPE) {
            ui_cp_focus = 0;                    /* Escape leaves the field; the panel stays */
            ui_cp_last = -2;
        } else if (k == SDLK_v && (ev->key.keysym.mod & KMOD_CTRL)) {
            char *clip = SDL_GetClipboardText();

            if (clip) {
                const char *c;

                n = 0;
                for (c = clip; *c && n < 6; c++)
                    if (av_isxdigit(*c))
                        ui_cp_hex[n++] = (char)av_toupper(*c);
                ui_cp_hex[n] = 0;
                ui_cp_fresh = 0;
                SDL_free(clip);
                ui_cp_hex_apply();
            }
        }
    }
    return 1;
}

/* A click in the picker (q = its rectangle on the screen). Returns 1 if it was used. */
static int ui_cp_mouse(const SDL_Rect *q, int x, int y)
{
    UiCpGeom G;
    int i, c;

    ui_cp_geom(q, &G);
    for (i = 0; i < 4; i++)
        if (ui_pf_in(&G.tg[i], x, y)) {
            ui_cp_blur();
            ui_cp_target = i;
            ui_cp_last = -2;
            settings_save();
            return 1;
        }
    if (ui_pf_in(&G.sq, x, y) || ui_pf_in(&G.hue, x, y)) {
        ui_cp_blur();
        ui_cp_drag = ui_pf_in(&G.sq, x, y) ? 1 : 2;
        SDL_CaptureMouse(SDL_TRUE);             /* it takes the mouse until the button is let go */
        ui_cp_drag_to(&G, x, y);
        return 1;
    }
    if (ui_pf_in(&G.hex, x, y)) {
        ui_cp_focus = 1;
        ui_cp_fresh = 1;
        SDL_StartTextInput();
        return 1;
    }
    ui_cp_blur();
    if (ui_cp_target != 0 && ui_pf_in(&G.fol, x, y)) {
        ui_cp_follow_toggle();
        return 1;
    }
    for (i = 0; i < UI_CP_NREC; i++)
        if (ui_pf_in(&G.rec[i], x, y) && (c = ui_cp_recent_get(i)) >= 0) {
            ui_cp_set((c >> 16) & 255, (c >> 8) & 255, c & 255);
            ui_cp_last = -2;
            ui_cp_sync();
            ui_cp_commit();
            return 1;
        }
    if (ui_pf_in(&G.rst, x, y)) {
        ui_cp_reset_all();
        return 1;
    }
    return 0;
}

/* ----- the categories and the page ----- */
static void ui_fit_text(char *s, int px, int max_w);        /* v90c: the category names are fitted */
static const int ui_cat_ic[SC_N] = { UI_IC_GEAR, UI_IC_EYE, UI_IC_DROP, UI_IC_SKIP };      /* v90c: General, Appearance, Colours, Control bar */

static SDL_Rect ui_cat_rect(const SDL_Rect *p, int c)
{
    int ch = FFMIN(ui_pr_row - 6, 40);
    SDL_Rect r;

    r.x = p->x + 10;
    r.y = p->y + UI_PREF_HEAD + c * (ch + 4);
    r.w = ui_pr_cw - 20;
    r.h = ch;
    return r;
}

static int ui_cat_at(const SDL_Rect *p, int x, int y)
{
    int c;

    for (c = 0; c < SC_N; c++) {
        SDL_Rect r = ui_cat_rect(p, c);

        if (ui_pf_in(&r, x, y))
            return c;
    }
    return -1;
}

typedef struct { int row, y, h; } UiPgItem;    /* a row of the page: its number, where it starts in the page and how tall it is */

/* The rows of the category that shows, in the order of the settings table */
static int ui_pg_build(const SDL_Rect *view, UiPgItem *it, int max, int *total)
{
    int i, n = 0, y = UI_PREF_HEAD - UI_PG_INSET;       /* v90c: the first row starts under the header; the rows scroll behind it */

    for (i = 0; i < SETTINGS_N && n < max; i++) {
        const Setting *s = &settings_table[i];

        if (!s->label || (ui_ps_q[0] ? !ui_ps_match(s) : s->cat != ui_prefs_cat))
            continue;                           /* v83: while something is typed, the page shows what matches, whatever the category */
        it[n].row = s->row;
        it[n].y = y;
        it[n].h = s->row == UI_ROW_PICKER ? ui_cp_height(view->w - 2 * ui_pr_mg) :
                  s->row == UI_ROW_BAR ? ui_be_height(view->w - 2 * ui_pr_mg) : UI_PREF_ROW;
        y += it[n++].h;
    }
    *total = y;
    return n;
}

static int ui_pg_cy(const SDL_Rect *view, const UiPgItem *it)      /* the middle of a row on the screen */
{
    return view->y + it->y - (int)(ui_pg_off + 0.5) + it->h / 2;
}

/* v90b: the scroll bar of the page: the zone where it can be taken (UI_SB_HIT wide), and its thumb */
static void ui_pg_sb_geom(const SDL_Rect *view, SDL_Rect *tr, SDL_Rect *th)
{
    tr->x = view->x + view->w - UI_SB_HIT;
    tr->y = view->y + UI_PREF_HEAD - UI_PG_INSET;       /* v90c: the track is under the header */
    tr->w = UI_SB_HIT;
    tr->h = view->h - (UI_PREF_HEAD - UI_PG_INSET) - 4;
    *th = *tr;
    th->h = FFMIN(FFMAX(tr->h * view->h / FFMAX(ui_pg_total, 1), 28), tr->h);
    th->y = tr->y + (int)((tr->h - th->h) * (ui_pg_max > 0 ? ui_pg_off / ui_pg_max : 0.0) + 0.5);
}

static void ui_pg_sb_to(const SDL_Rect *view, int y)
{
    SDL_Rect tr, th;
    double f;

    ui_pg_sb_geom(view, &tr, &th);
    if (tr.h - th.h <= 0)
        return;
    f = av_clipd((double)(y - ui_pg_sbgrab - tr.y) / (tr.h - th.h), 0.0, 1.0);
    ui_pg_off = ui_pg_tgt = f * ui_pg_max;
}

static SDL_Rect ui_prefs_rect(int ww, int wh)
{
    SDL_Rect p;
    int avail = wh - 16;

    if (avail >= 76 + UI_PREF_SHOWN * 52 + 52) {         /* room enough: the full size */
        ui_pr_head = 76;
        ui_pr_row = 52;
        ui_pr_foot = 52;
        ui_pr_px = 20;
        ui_pr_tpx = 28;
    } else if (avail >= 40 + UI_PREF_SHOWN * 34) {       /* a shorter window: smaller rows, no hint */
        ui_pr_head = 40;
        ui_pr_foot = 0;
        ui_pr_row = av_clip((avail - 40) / UI_PREF_SHOWN, 34, 52);
        ui_pr_px = ui_pr_row >= 40 ? 20 : 17;
        ui_pr_tpx = 22;
    } else {                                            /* a very small window */
        ui_pr_head = 30;
        ui_pr_foot = 0;
        ui_pr_row = FFMAX((avail - 30) / UI_PREF_SHOWN, 22);
        ui_pr_px = 14;
        ui_pr_tpx = 18;
    }
    ui_pr_mg = ww < 560 ? 14 : 32;
    ui_pr_cw = ww < 700 ? 148 : 176;            /* v90c: room for an icon before each name */
    p.w = FFMIN((int)(ui_prefs_w + 0.5) + ui_pr_cw, ww - 16);
    p.h = UI_PREF_HEAD + UI_PREF_SHOWN * UI_PREF_ROW + UI_PREF_FOOT;
    p.x = (ww - p.w) / 2;
    p.y = FFMAX((wh - p.h) / 2, 4);
    return p;
}

/* The part of the panel where the page shows: right of the categories, under the title */
static SDL_Rect ui_pg_view(const SDL_Rect *p)
{
    SDL_Rect v;

    v.x = p->x + ui_pr_cw;
    v.y = p->y + UI_PG_INSET;                   /* v90c: the page runs up under the header (the rows scroll behind its pill) */
    v.w = p->w - ui_pr_cw;
    v.h = p->h - UI_PG_INSET - UI_PREF_FOOT;
    return v;
}

/* Where the picker is on the screen now. Returns 0 if the page that shows has none. */
static int ui_pg_picker_rect(SDL_Rect *q)
{
    SDL_Rect p, view;
    UiPgItem it[16];
    int ww, wh, n, total, i;

    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    p = ui_prefs_rect(ww, wh);
    view = ui_pg_view(&p);
    n = ui_pg_build(&view, it, 16, &total);
    for (i = 0; i < n; i++)
        if (it[i].row == UI_ROW_PICKER) {
            q->x = view.x + ui_pr_mg;
            q->w = view.w - 2 * ui_pr_mg;
            q->y = view.y + it[i].y - (int)(ui_pg_off + 0.5);
            q->h = it[i].h;
            return 1;
        }
    return 0;
}

/* ----- v84: the control bar editor: a live copy of the bar, a tray of what is not on it, drag and drop between them ----- */
static const char *const ui_be_name[UB_N] = { "Previous", "Play/Pause", "Next", "Shuffle", "Repeat", "Elapsed", "Remaining", "Seek bar",
                                              "Skip", "Mute", "Volume", "Volume %" };
static const int ui_be_steps[] = { 1, 2, 3, 5, 10, 15, 20, 30, 45, 60, 90, 120, 300 };   /* the seconds of the new skip chips */
static int ui_be_skip = 10;                     /* the seconds of the next skip chips taken from the tray */
static int ui_be_drag = 0;                      /* 1 = a chip is being dragged */
static int ui_be_from = -1;                     /* where it came from: its place on the bar, or -1 = the tray */
static UiBarEl ui_be_hold;                      /* what is dragged */
static int ui_be_x0 = 0, ui_be_y0 = 0, ui_be_mx = 0, ui_be_my = 0, ui_be_moved = 0;    /* where the button went down, where the mouse is, whether it has moved enough to be a drag */

typedef struct {
    SDL_Rect bar, tray, minus, plus, num, reset;
    SDL_Rect bc[UI_BAR_MAXEL];                  /* the chips on the bar */
    int nb;
    SDL_Rect tc[14];                            /* the chips in the tray */
    UiBarEl te[14];
    int nt;
    int tray_label_y, step_label_x, step_cy;
} UiBeGeom;

static void ui_be_label(const UiBarEl *e, char *out, size_t n)
{
    if (e->type == UB_SKIP)
        ui_bar_skip_label(e->arg, out, n);
    else
        snprintf(out, n, "%s", ui_be_name[e->type]);
}

/* A chip: style 0 = on the bar, 1 = the seek bar, 2 = in the tray, 3 = being dragged */
static void ui_be_chip(const SDL_Rect *r, const char *lab, int style, int hot, int alpha)
{
    int a = style == 2 ? (hot ? 46 : 26) : style == 1 ? 110 : style == 3 ? 160 : (hot ? 85 : 60);

    if (style == 2)
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, a * alpha / 255);
    else
        SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, a * alpha / 255);
    ui_pill(r);
    ui_label_c(r->x + r->w / 2, r->y + r->h / 2, lab, 14, 245, 245, 245, alpha);
}

/* the text an element shows in the editor (NULL = it is drawn as a picture) */
static const char *ui_be_face(const UiBarEl *e, char *buf, size_t n)
{
    switch (e->type) {
    case UB_ELAPSED: return "0:00";
    case UB_REMAIN:  return "-0:00";
    case UB_VOLNUM:  return "128";
    case UB_SKIP:    ui_bar_skip_label(e->arg, buf, n); return buf;
    default:         return NULL;
    }
}

static int ui_be_chip_w(const UiBarEl *e, int tight)
{
    char buf[24];
    const char *t = ui_be_face(e, buf, sizeof(buf));

    if (t)
        return ui_text_width(t, 14) + (tight ? 8 : 14);
    if (e->type == UB_VOL)
        return tight ? 40 : 52;
    if (e->type == UB_SEEK)
        return 0;                               /* it takes what is left */
    return tight ? 26 : 30;
}

static void ui_q_line(int x0, int y0, int x1, int y1);
static void ui_tri(int x, int cy, int w, int h, int dir);
static void ui_shuffle_icon(int cx, int cy, int r, int g, int b, int a);

/* a chip of the bar: the element as it looks in the player */
static void ui_be_face_chip(const SDL_Rect *r, const UiBarEl *e, int style, int hot, int alpha)
{
    int c = r->x + r->w / 2, cy = r->y + r->h / 2;
    char buf[24];
    const char *t = ui_be_face(e, buf, sizeof(buf));
    SDL_Rect s;

    ui_be_chip(r, t ? t : "", style, hot, alpha);
    SDL_SetRenderDrawColor(renderer, 245, 245, 245, alpha);
    switch (e->type) {
    case UB_PREV:
    case UB_NEXT: {
        int d = e->type == UB_PREV ? -1 : 1;

        s.x = d < 0 ? c - 7 : c + 4;
        s.y = cy - 6;
        s.w = 2;
        s.h = 12;
        SDL_RenderFillRect(renderer, &s);
        ui_tri(d < 0 ? c - 3 : c - 5, cy, 9, 12, d);
        break;
    }
    case UB_PLAY:
        ui_tri(c - 4, cy, 10, 12, 1);
        break;
    case UB_SHUFFLE:
        ui_shuffle_icon(c, cy, 245, 245, 245, alpha);
        break;
    case UB_REPEAT:
        ui_q_line(c - 7, cy - 5, c + 7, cy - 5);
        ui_q_line(c - 7, cy + 5, c + 7, cy + 5);
        ui_q_line(c - 8, cy - 4, c - 8, cy + 4);
        ui_q_line(c + 8, cy - 4, c + 8, cy + 4);
        ui_tri(c + 2, cy - 5, 7, 8, 1);
        ui_tri(c - 9, cy + 5, 7, 8, -1);
        break;
    case UB_MUTE:
        ui_icon(UI_IC_VOLUME, c - 8, cy, 16, 245, 245, 245, alpha);
        break;
    case UB_SEEK:
    case UB_VOL:
        s.x = r->x + 8;
        s.w = r->w - 16;
        s.h = 4;
        s.y = cy - 2;
        SDL_SetRenderDrawColor(renderer, 245, 245, 245, alpha / 3);
        ui_pill(&s);
        s.w = s.w * (e->type == UB_SEEK ? 2 : 4) / 5;
        SDL_SetRenderDrawColor(renderer, 245, 245, 245, alpha);
        ui_pill(&s);
        break;
    default:
        break;
    }
}

static void ui_be_geom(const SDL_Rect *q, UiBeGeom *G)
{
    static const int order[10] = { UB_PREV, UB_PLAY, UB_NEXT, UB_SHUFFLE, UB_REPEAT, UB_ELAPSED, UB_REMAIN, UB_MUTE, UB_VOL, UB_VOLNUM };
    const UiBarEl *el;
    int n, i, k, x, y, used = 0, sum = 0, w[UI_BAR_MAXEL], seek_i = -1, seek_w = 0, tw, row = 0, tight, gap = 4, pad = 6, minseek;      /* v85: the tray shows icons */

    el = ui_bar_els(&n);
    G->bar.x = q->x;
    G->bar.y = q->y + 26;
    G->bar.w = q->w;
    G->bar.h = 46;
    G->nb = n;
    for (i = 0; i < n; i++)
        if (el[i].type == UB_SEEK)
            seek_i = i;
        else if (el[i].type != UB_SKIP)
            used |= 1 << el[i].type;
    /* the chips are small pictures of the elements, so that the whole bar fits on one row; roomy first, then tight */
    for (tight = 0; tight < 2; tight++) {
        gap = tight ? 2 : 4;
        pad = tight ? 3 : 6;
        minseek = tight ? 40 : 70;
        sum = 0;
        for (i = 0; i < n; i++) {
            w[i] = ui_be_chip_w(&el[i], tight);
            if (i != seek_i)
                sum += w[i];
        }
        seek_w = G->bar.w - 2 * pad - sum - gap * (n - 1);      /* the seek bar takes what is left */
        if (seek_w >= minseek)
            break;
    }
    if (tight == 2)
        seek_w = 70;                            /* more than one row can hold, even tight: the rest goes on to the next one */
    x = G->bar.x + pad;
    for (i = 0; i < n; i++) {
        if (i == seek_i)
            w[i] = seek_w;
        if (x + w[i] > G->bar.x + G->bar.w - pad && x > G->bar.x + pad) {
            x = G->bar.x + pad;
            row++;
        }
        G->bc[i].x = x;
        G->bc[i].y = G->bar.y + 9 + row * 34;
        G->bc[i].w = w[i];
        G->bc[i].h = 28;
        x += w[i] + gap;
    }
    G->bar.h = 46 + row * 34;

    G->tray_label_y = G->bar.y + G->bar.h + 14;
    G->tray.x = q->x;
    G->tray.y = G->bar.y + G->bar.h + 30;
    G->tray.w = q->w;
    G->nt = 0;
    for (k = 0; k < 10; k++)
        if (!(used & (1 << order[k]))) {
            G->te[G->nt].type = order[k];
            G->te[G->nt++].arg = 0;
        }
    G->te[G->nt].type = UB_SKIP;
    G->te[G->nt++].arg = -ui_be_skip;
    G->te[G->nt].type = UB_SKIP;
    G->te[G->nt++].arg = ui_be_skip;
    x = q->x;
    y = G->tray.y;
    for (i = 0; i < G->nt; i++) {
        tw = ui_be_chip_w(&G->te[i], 0) + 12;     /* v85: the tray shows icons, a little roomier than on the bar */
        if (x + tw > q->x + q->w && x > q->x) {         /* the next row */
            x = q->x;
            y += 34;
        }
        G->tc[i].x = x;
        G->tc[i].y = y;
        G->tc[i].w = tw;
        G->tc[i].h = 28;
        x += tw + 6;
    }
    G->tray.h = y + 34 - G->tray.y;
    G->step_cy = G->tray.y + G->tray.h + 20;
    G->step_label_x = q->x;
    tw = ui_text_width("New skip chips:", 14);
    G->minus.x = q->x + tw + 12;
    G->minus.y = G->step_cy - 14;
    G->minus.w = G->minus.h = 28;
    G->num.x = G->minus.x + 32;
    G->num.y = G->minus.y;
    G->num.w = 52;
    G->num.h = 28;
    G->plus.x = G->num.x + G->num.w + 4;
    G->plus.y = G->minus.y;
    G->plus.w = G->plus.h = 28;
    G->reset.w = ui_text_width("Reset bar", 14) + 24;
    G->reset.h = 28;
    G->reset.x = q->x + q->w - G->reset.w;
    G->reset.y = G->minus.y;
}

static int ui_be_height(int qw)                /* as tall as its rows of chips need */
{
    SDL_Rect q = { 0, 0, qw, 0 };
    UiBeGeom G;

    ui_be_geom(&q, &G);
    return G.reset.y + G.reset.h + 12;
}

/* Where a chip let go now would go in the bar: the number of the other chips that come before the mouse, row by row */
static int ui_be_slot(const UiBeGeom *G, int x)
{
    int i, c = 0, last = G->nb ? (G->bc[G->nb - 1].y - G->bar.y - 9) / 34 : 0;
    int mrow = av_clip((ui_be_my - G->bar.y - 6) / 34, 0, last);

    for (i = 0; i < G->nb; i++) {
        int row = (G->bc[i].y - G->bar.y - 9) / 34;

        if (ui_be_from >= 0 && i == ui_be_from)
            continue;
        if (row < mrow || (row == mrow && G->bc[i].x + G->bc[i].w / 2 < x))
            c++;
    }
    return c;
}

static int ui_be_over_bar(const UiBeGeom *G)       /* is the dragged chip over the bar? */
{
    return ui_be_mx >= G->bar.x - 10 && ui_be_mx <= G->bar.x + G->bar.w + 10 && ui_be_my >= G->bar.y - 22 && ui_be_my <= G->bar.y + G->bar.h + 22;
}

static void ui_be_draw(const SDL_Rect *q)
{
    UiBeGeom G;
    const UiBarEl *el;
    int n, i, over = 0;
    char lab[24];
    SDL_Rect f;

    ui_be_geom(q, &G);
    el = ui_bar_els(&n);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    {
        const char *head = "Drag to arrange the bar; drag a chip off the bar to remove it";

        if (ui_be_drag) {
            ui_be_label(&ui_be_hold, lab, sizeof(lab));
            head = lab;
        } else {
            for (i = 0; i < n; i++)
                if (ui_pf_in(&G.bc[i], ui_prefs_mx, ui_prefs_my)) {
                    ui_be_label(&el[i], lab, sizeof(lab));
                    head = el[i].type == UB_SKIP ? "Skip button" : lab;
                }
            for (i = 0; i < G.nt; i++)
                if (ui_pf_in(&G.tc[i], ui_prefs_mx, ui_prefs_my)) {
                    ui_be_label(&G.te[i], lab, sizeof(lab));
                    if (G.te[i].type == UB_SKIP)
                        head = G.te[i].arg < 0 ? "Skip back button" : "Skip forward button";
                    else
                        head = lab;
                }
        }
        ui_label(q->x, q->y + 10, head, 14, 200, 200, 200, 225);
    }
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 18);
    ui_rr_fill(&G.bar, 14);
    for (i = 0; i < n; i++) {
        int lifted = ui_be_drag && ui_be_moved && ui_be_from == i;

        ui_be_face_chip(&G.bc[i], &el[i], el[i].type == UB_SEEK ? 1 : 0, !ui_be_drag && ui_pf_in(&G.bc[i], ui_prefs_mx, ui_prefs_my), lifted ? 70 : 255);
    }
    ui_label(q->x, G.tray_label_y, "Not on the bar (drag onto it, or click to add at the end)", 14, 200, 200, 200, 225);
    for (i = 0; i < G.nt; i++) {
        ui_be_face_chip(&G.tc[i], &G.te[i], 2, !ui_be_drag && ui_pf_in(&G.tc[i], ui_prefs_mx, ui_prefs_my), 255);
    }
    ui_label(G.step_label_x, G.step_cy, "New skip chips:", 14, 200, 200, 200, 225);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, ui_pf_in(&G.minus, ui_prefs_mx, ui_prefs_my) ? 46 : 26);
    ui_pill(&G.minus);
    ui_label_c(G.minus.x + G.minus.w / 2, G.minus.y + G.minus.h / 2, "-", 16, 245, 245, 245, 255);
    snprintf(lab, sizeof(lab), "%ds", ui_be_skip);
    ui_label_c(G.num.x + G.num.w / 2, G.num.y + G.num.h / 2, lab, 14, 245, 245, 245, 255);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, ui_pf_in(&G.plus, ui_prefs_mx, ui_prefs_my) ? 46 : 26);
    ui_pill(&G.plus);
    ui_label_c(G.plus.x + G.plus.w / 2, G.plus.y + G.plus.h / 2, "+", 16, 245, 245, 245, 255);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, ui_pf_in(&G.reset, ui_prefs_mx, ui_prefs_my) ? 46 : 26);
    ui_pill(&G.reset);
    ui_label_c(G.reset.x + G.reset.w / 2, G.reset.y + G.reset.h / 2, "Reset bar", 14, 245, 245, 245, 255);

    if (ui_be_drag && ui_be_moved) {            /* the chip that is dragged, and where it would go */
        over = ui_be_over_bar(&G);
        if (over) {
            int slot = ui_be_slot(&G, ui_be_mx), k = 0, mx = G.bar.x + 4, my = G.bar.y + 9, done = 0;

            for (i = 0; i < G.nb; i++) {
                if (ui_be_from >= 0 && i == ui_be_from)
                    continue;
                if (k == slot && !done) {
                    mx = G.bc[i].x - 3;
                    my = G.bc[i].y;
                } else if (k + 1 == slot) {
                    mx = G.bc[i].x + G.bc[i].w + 3;
                    my = G.bc[i].y;
                    done = ui_be_my < my + 31;  /* the mouse is on this row: the mark stays at its end */
                }
                k++;
            }
            f.x = mx - 1;
            f.y = my - 2;
            f.w = 3;
            f.h = 32;
            SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255), av_clip(cfg_bar_b + 60, 0, 255), 255);
            ui_pill(&f);
        }
        f.w = ui_be_hold.type == UB_SEEK ? 90 : ui_be_chip_w(&ui_be_hold, 0);
        f.h = 28;
        f.x = ui_be_mx - f.w / 2;
        f.y = ui_be_my - 14;
        ui_be_face_chip(&f, &ui_be_hold, 3, 0, (!over && ui_be_from >= 0 && ui_be_hold.type != UB_SEEK) ? 120 : 255);      /* dimmer off the bar: it would be removed */
    }
}

/* Where the editor is on the screen now. Returns 0 if the page that shows has none. */
static int ui_pg_bar_rect(SDL_Rect *q)
{
    SDL_Rect p, view;
    UiPgItem it[16];
    int ww, wh, n, total, i;

    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    p = ui_prefs_rect(ww, wh);
    view = ui_pg_view(&p);
    n = ui_pg_build(&view, it, 16, &total);
    for (i = 0; i < n; i++)
        if (it[i].row == UI_ROW_BAR) {
            q->x = view.x + ui_pr_mg;
            q->w = view.w - 2 * ui_pr_mg;
            q->y = view.y + it[i].y - (int)(ui_pg_off + 0.5);
            q->h = it[i].h;
            return 1;
        }
    return 0;
}

static void ui_be_save(const UiBarEl *el, int n)
{
    char tmp[sizeof(cfg_bar_layout)];

    ui_bar_format(el, n, tmp, sizeof(tmp));
    snprintf(cfg_bar_layout, sizeof(cfg_bar_layout), "%s", tmp);         /* the bar in the player follows at once */
    settings_save();
}

/* The chip was let go: move it, add it or remove it (a click on a chip of the tray adds it at the end) */
static void ui_be_drop(const SDL_Rect *q)
{
    UiBeGeom G;
    UiBarEl el[UI_BAR_MAXEL];
    const UiBarEl *src;
    int n, i, m = 0, at;

    ui_be_geom(q, &G);
    src = ui_bar_els(&n);
    for (i = 0; i < n; i++)
        if (i != ui_be_from)
            el[m++] = src[i];                   /* the others */
    if (!ui_be_moved) {
        if (ui_be_from >= 0)
            return;                             /* a click on a chip of the bar does nothing */
        at = m;
    } else if (ui_be_over_bar(&G)) {
        at = ui_be_slot(&G, ui_be_mx);
    } else if (ui_be_hold.type == UB_SEEK) {
        at = FFMIN(ui_be_from, m);              /* the seek bar cannot be taken off: it goes back where it was */
    } else if (ui_be_from < 0) {
        return;                                 /* from the tray to nowhere */
    } else {
        ui_be_save(el, m);                      /* off the bar: removed */
        return;
    }
    if (m >= UI_BAR_MAXEL - 2)
        return;                                 /* the bar is full */
    memmove(&el[at + 1], &el[at], (m - at) * sizeof(el[0]));
    el[at] = ui_be_hold;
    m++;
    ui_be_save(el, m);
}

/* A click in the editor (q = its rectangle on the screen): a chip starts a drag, the rest are buttons */
static void ui_be_mouse(const SDL_Rect *q, int x, int y)
{
    UiBeGeom G;
    const UiBarEl *el;
    int n, i, k = -1, from = -1;

    ui_be_geom(q, &G);
    el = ui_bar_els(&n);
    for (i = 0; i < n; i++)
        if (ui_pf_in(&G.bc[i], x, y)) {
            from = i;
            ui_be_hold = el[i];
            k = 0;
            break;
        }
    if (k < 0)
        for (i = 0; i < G.nt; i++)
            if (ui_pf_in(&G.tc[i], x, y)) {
                ui_be_hold = G.te[i];
                k = 0;
                break;
            }
    if (k == 0) {
        ui_be_drag = 1;
        ui_be_from = from;
        ui_be_x0 = ui_be_mx = x;
        ui_be_y0 = ui_be_my = y;
        ui_be_moved = 0;
        SDL_CaptureMouse(SDL_TRUE);             /* it takes the mouse until the button is let go */
        return;
    }
    if (ui_pf_in(&G.minus, x, y) || ui_pf_in(&G.plus, x, y)) {
        int idx = 0, cnt = (int)FF_ARRAY_ELEMS(ui_be_steps);

        for (i = 0; i < cnt; i++)
            if (ui_be_steps[i] <= ui_be_skip)
                idx = i;
        idx = av_clip(idx + (ui_pf_in(&G.plus, x, y) ? 1 : -1), 0, cnt - 1);
        ui_be_skip = ui_be_steps[idx];
    } else if (ui_pf_in(&G.reset, x, y)) {
        cfg_bar_layout[0] = 0;                  /* an empty text is the default bar */
        settings_save();
    }
}

static void ui_prefs_draw(void)
{
    SDL_Rect p, view;
    UiPgItem it[16];
    int ww, wh, i, k, cy, n, total, c;
    double dt, wt;
    static int64_t last = 0;
    int64_t now = av_gettime_relative();

    if (!ui_prefs_open) {
        for (i = 0; i < UI_PREF_ROWS; i++) {
            ui_pref_open[i] = 0.0;
            ui_pref_hv[i] = 0.0;
            ui_sr_reset(&ui_pref_sr[i]);        /* a scrolling choice row opens at the choice that is on */
        }
        memset(ui_pref_pop, 0, sizeof(ui_pref_pop));
        ui_prefs_anim = 0;
        ui_prefs_w = 600.0;
        ui_pg_off = ui_pg_tgt = 0.0;
        ui_prefs_cat_hover = -1;
        ui_cp_focus = 0;
        ui_cp_drag = 0;
        ui_cp_last = -2;
        ui_be_drag = 0;
        ui_ps_q[0] = 0;                         /* the search is put away with the panel */
        ui_ps_t = 0.0;
        ui_ps_focus = 0;
        return;
    }
    dt = now - last > 100000 ? 0.016 : (now - last) / 1000000.0;
    last = now;
    ui_prefs_anim = 0;
    for (i = 0; i < UI_PREF_ROWS; i++) {
        double tgt = i == ui_prefs_hover ? 1.0 : 0.0;

        ui_pref_open[i] = ui_pref_slider(i) ? 0.0 : 1.0;        /* v47: no cascade: the choices of a row are always showing */
        ui_pref_hv[i] += (tgt - ui_pref_hv[i]) * (1.0 - exp(-dt / 0.07));     /* the title of the row under the mouse nudges */
        if (fabs(tgt - ui_pref_hv[i]) < 0.005)
            ui_pref_hv[i] = tgt;
        else
            ui_prefs_anim = 1;
    }
    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    wt = 600.0;                                 /* the page is wide enough for the name and all the choices of the longest row */
    for (i = 0; i < UI_PREF_ROWS; i++)
        if (ui_row_label(i) && !ui_pref_slider(i) && !ui_pref_scrolls(i) && i != UI_ROW_PICKER)
            wt = FFMAX(wt, ui_pref_need_w(i));
    ui_prefs_w = FFMIN(wt, ww - 16);
    p = ui_prefs_rect(ww, wh);
    view = ui_pg_view(&p);
    ui_glass(&p, 28);

    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    {                                           /* v90c: two headers: the left pane (title + categories) is tinted, the page has its own */
        SDL_Rect cl = { p.x, p.y, ui_pr_cw, p.h - UI_PREF_FOOT }, big = { p.x, p.y, ui_pr_cw + 60, UI_PREF_FOOT ? p.h + 60 : p.h };
        const char *tt = ui_pref_head_title(&p);
        int tpx = ui_pr_tpx;

        SDL_SetRenderDrawColor(renderer, 0, 0, 0, 48);
        SDL_RenderSetClipRect(renderer, &cl);
        ui_rr_fill(&big, (int)(28 * ui_round_k()));     /* its top left corner follows the panel's */
        SDL_RenderSetClipRect(renderer, NULL);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 22);
        SDL_RenderDrawLine(renderer, p.x + ui_pr_cw, p.y + 16, p.x + ui_pr_cw, p.y + p.h - UI_PREF_FOOT);
        while (tpx > 14 && ui_text_width(tt, tpx) > ui_pr_cw - 30)
            tpx--;
        ui_label(p.x + 22, p.y + UI_PREF_HEAD / 2 + 4, tt, tpx, 245, 245, 245, 255);
    }
    for (c = 0; c < SC_N; c++) {                /* the categories */
        SDL_Rect r = ui_cat_rect(&p, c);
        int on = c == ui_prefs_cat && !ui_ps_q[0], hot = c == ui_prefs_cat_hover, cpx = ui_pr_cw >= 170 ? FFMAX(ui_pr_px - 4, 14) : 13;

        if (on) {
            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 70);
            ui_pill(&r);
        } else if (hot) {
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 22);
            ui_pill(&r);
        }
        {                                       /* v90c: an icon before the name */
            int cr = on ? av_clip(cfg_bar_r + 40, 0, 255) : hot ? 255 : 215, cg = on ? av_clip(cfg_bar_g + 40, 0, 255) : hot ? 255 : 215,
                cb = on ? av_clip(cfg_bar_b + 40, 0, 255) : hot ? 255 : 215;
            char cn[32];

            ui_icon(ui_cat_ic[c], r.x + 12, r.y + r.h / 2, cpx + 2, cr, cg, cb, on || hot ? 255 : 205);
            snprintf(cn, sizeof(cn), "%s", ui_cat_name[c]);
            ui_fit_text(cn, cpx, FFMAX(r.w - 12 - (cpx + 2) - 10 - 8, 30));
            ui_label(r.x + 12 + cpx + 2 + 10, r.y + r.h / 2, cn, cpx, cr, cg, cb, 255);
        }
    }

    n = ui_pg_build(&view, it, 16, &total);     /* the page: it scrolls when it is taller than the room */
    ui_pg_max = FFMAX(total - view.h, 0);
    ui_pg_total = total;
    ui_pg_tgt = av_clipd(ui_pg_tgt, 0.0, (double)ui_pg_max);
    ui_pg_off += (ui_pg_tgt - ui_pg_off) * (1.0 - exp(-dt / 0.07));
    if (fabs(ui_pg_tgt - ui_pg_off) < 0.4)
        ui_pg_off = ui_pg_tgt;
    else
        ui_prefs_anim = 1;
    ui_pg_off = av_clipd(ui_pg_off, 0.0, (double)ui_pg_max);
    ui_cp_sync();
    SDL_RenderSetClipRect(renderer, &view);
    for (k = 0; k < n; k++) {
        static const int pic[UI_PREF_ROWS] = { UI_IC_VOLUME, UI_IC_EYE, UI_IC_EXPAND, UI_IC_DROP,
                                               UI_IC_BOOKMARK, UI_IC_EXIT, UI_IC_MOUSE, UI_IC_FADE, UI_IC_MOON,
                                               UI_IC_DROP, UI_IC_EXPAND, UI_IC_GEAR, UI_IC_DROP, UI_IC_SKIP, UI_IC_FILE,
                                               UI_IC_BOOKMARK };
        double hv;
        int nudge, gr;

        i = it[k].row;
        cy = ui_pg_cy(&view, &it[k]);
        if (cy + it[k].h / 2 < view.y || cy - it[k].h / 2 > view.y + view.h)
            continue;                           /* scrolled out of sight */
        if (i == UI_ROW_PICKER) {
            SDL_Rect q;

            q.x = view.x + ui_pr_mg;
            q.y = cy - it[k].h / 2;
            q.w = view.w - 2 * ui_pr_mg;
            q.h = it[k].h;
            ui_cp_draw(&q);
            continue;
        }
        if (i == UI_ROW_BAR) {                  /* v84: the control bar editor */
            SDL_Rect q;

            q.x = view.x + ui_pr_mg;
            q.y = cy - it[k].h / 2;
            q.w = view.w - 2 * ui_pr_mg;
            q.h = it[k].h;
            ui_be_draw(&q);
            if (ui_be_drag)
                ui_prefs_anim = 1;
            continue;
        }
        hv = ui_pref_hv[i];
        hv = hv * hv * (3.0 - 2.0 * hv);
        gr = i == 15 && !cfg_tabs;              /* v90b: the Home button row is greyed in the classic layout */
        if (gr)
            hv = 0.0;
        nudge = (int)(UI_PREF_NUDGE * hv + 0.5);        /* the icon and the name move a little from the left margin */
        ui_icon(pic[i], view.x + ui_pr_mg + nudge, cy, av_clip(ui_pr_px, 14, 22), 245, 245, 245, gr ? 70 : (i == ui_prefs_hover ? 255 : 170));
        ui_label(view.x + ui_pr_mg + UI_PREF_ICW + nudge, cy, ui_pref_title(i), ui_pr_px, 245, 245, 245,
                 gr ? 80 : (i == ui_prefs_hover ? 255 : 210));
        if (ui_pref_slider(i)) {                /* v46 */
            ui_sl_draw(&view, i, cy);
            continue;
        }
        {                                       /* the choices: all showing; the one under the mouse grows from its centre */
            SDL_Rect r[10];
            const char *names[10];
            char store[10][20];
            int n2, cc, sel, px, hot, scr = ui_pref_scrolls(i);

            n2 = ui_pref_layout(i, &view, cy, r, names, store, &sel, &px);
            if (scr) {                          /* v83: a scrolling choice row */
                ui_pref_scr_tick(i, dt, sel, r);
                n2 = ui_pref_layout(i, &view, cy, r, names, store, &sel, &px);      /* again, at the place it has now */
                if (ui_pl_over) {
                    SDL_Rect cv = ui_pl_view, cl;

                    if (ui_pref_sr[i].off > 0.5)   /* the arrow hints: there is more on that side */
                        ui_icon(UI_IC_CHEV_L, ui_pl_view.x - UI_ARR_W, cy, 16, 255, 255, 255, 255);
                    if (ui_pref_sr[i].off < ui_pl_total - ui_pl_view.w - 0.5)
                        ui_icon(UI_IC_CHEV_R, ui_pl_view.x + ui_pl_view.w, cy, 16, 255, 255, 255, 255);
                    cv.y = cy - ui_pr_row / 2;
                    cv.h = ui_pr_row;
                    if (SDL_IntersectRect(&cv, &view, &cl))
                        SDL_RenderSetClipRect(renderer, &cl);       /* the choices are cut at the arrows */
                }
            }
            for (cc = 0; cc < n2; cc++) {
                int mv = 0, cx = r[cc].x + r[cc].w / 2;
                double pe, sc, vis = gr ? 0.38 : 1.0;

                hot = i == ui_prefs_hover && ui_prefs_mx >= r[cc].x && ui_prefs_mx < r[cc].x + r[cc].w &&
                      ui_prefs_my >= r[cc].y && ui_prefs_my < r[cc].y + r[cc].h &&
                      (!scr || !ui_pl_over || (ui_prefs_mx >= ui_pl_view.x && ui_prefs_mx < ui_pl_view.x + ui_pl_view.w));
                pe = ui_pop_step(&ui_pref_pop[i][cc], hot, dt, &mv);
                if (gr)
                    pe = 0.0;                   /* v90b: nothing grows under the mouse */
                if (scr && ui_pl_over) {        /* a choice that is cut at an arrow fades out as it goes */
                    int lx = FFMAX(r[cc].x, ui_pl_view.x), rx = FFMIN(r[cc].x + r[cc].w, ui_pl_view.x + ui_pl_view.w);

                    vis = av_clipd((double)(rx - lx) / FFMAX(r[cc].w, 1), 0.0, 1.0);
                }
                if (mv)
                    ui_prefs_anim = 1;
                sc = 1.0 + 0.15 * pe + 0.10 * sin(pe * 3.14159265);     /* a little too big on the way, then it settles */
                if (cc == sel)                  /* the choice that is on: in the bar color */
                    ui_label_cs(cx, cy, names[cc], px, av_clip(cfg_bar_r + 40 + (int)(30 * pe), 0, 255),
                                av_clip(cfg_bar_g + 40 + (int)(30 * pe), 0, 255), av_clip(cfg_bar_b + 40 + (int)(30 * pe), 0, 255),
                                (int)(255 * vis), sc);
                else
                    ui_label_cs(cx, cy, names[cc], px, 215 + (int)(40 * pe), 215 + (int)(40 * pe), 215 + (int)(40 * pe),
                                (int)((165 + 90 * pe) * vis), sc);
            }
            if (scr)
                SDL_RenderSetClipRect(renderer, &view);
        }
    }
    SDL_RenderSetClipRect(renderer, NULL);
    ui_ps_draw(&p);                             /* v90b: the search pill floats over the page: the rows scroll under it */
    if (ui_ps_q[0] && n == 0) {                 /* v83: nothing matches */
        ui_label_c(view.x + view.w / 2, p.y + UI_PREF_HEAD + 36, "No settings match", 20, 245, 245, 245, 210);
        ui_label_c(view.x + view.w / 2, p.y + UI_PREF_HEAD + 66, "Try another word, or press the x", 15, 245, 245, 245, 130);
    }
    if (ui_pg_max > 0) {                        /* a thin scroll bar at the right edge of the page */
        SDL_Rect tr, th, vt, vh;
        int hot = ui_pg_sbdrag || (ui_prefs_mx >= view.x + view.w - UI_SB_HIT && ui_prefs_mx < view.x + view.w &&
                                   ui_prefs_my >= view.y + UI_PREF_HEAD - UI_PG_INSET && ui_prefs_my < view.y + view.h), bw = hot ? 5 : 3;

        ui_pg_sb_geom(&view, &tr, &th);         /* v90b: it can be taken and dragged; it thickens under the mouse */
        vt = tr;
        vt.w = bw;
        vt.x = view.x + view.w - 4 - bw;
        vh = th;
        vh.w = bw;
        vh.x = vt.x;
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 40 : 30);
        ui_pill(&vt);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 170 : 120);
        ui_pill(&vh);
    }
    if (UI_PREF_FOOT >= 30)
        ui_label(p.x + ui_pr_mg, p.y + p.h - UI_PREF_FOOT / 2,
                 "Type to search. Click a choice, scroll sideways for more. Drag the sliders. Esc closes.",
             15, 170, 170, 170, 255);
}

/* Mouse events while the panel is open. It uses every mouse event. */
static int ui_prefs_mouse(VideoState *is, SDL_Event *ev)
{
    SDL_Rect p, view;
    UiPgItem it[16];
    int ww, wh, x, y, row = -1, cat, n, total, k, cy = 0;

    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    p = ui_prefs_rect(ww, wh);
    view = ui_pg_view(&p);
    x = (ev->type == SDL_MOUSEMOTION) ? ev->motion.x : ev->button.x;
    y = (ev->type == SDL_MOUSEMOTION) ? ev->motion.y : ev->button.y;
    n = ui_pg_build(&view, it, 16, &total);
    if (x >= view.x && x < view.x + view.w && y >= view.y && y < view.y + view.h)
        for (k = 0; k < n; k++)
            if (y >= ui_pg_cy(&view, &it[k]) - it[k].h / 2 && y < ui_pg_cy(&view, &it[k]) - it[k].h / 2 + it[k].h) {
                row = it[k].row;
                cy = ui_pg_cy(&view, &it[k]);
                break;
            }
    cat = ui_cat_at(&p, x, y);
    ui_wake();
    ui_prefs_mx = x;
    ui_prefs_my = y;

    if (ev->type == SDL_MOUSEMOTION) {
        ui_prefs_hover = row;
        ui_prefs_cat_hover = cat;
    } else if (ev->type == SDL_MOUSEBUTTONDOWN) {
        if (ev->button.button != SDL_BUTTON_LEFT || x < p.x || x >= p.x + p.w ||
            y < p.y || y >= p.y + p.h) {
            ui_cp_blur();
            ui_prefs_open = 0;                  /* right-click or a click outside closes it */
        } else if (ui_ps_click(&p, x, y)) {
            ui_cp_blur();                       /* v83: the search box or its x took the click */
        } else if (ui_pg_max > 0 && x >= view.x + view.w - UI_SB_HIT && x < view.x + view.w && y >= view.y + UI_PREF_HEAD - UI_PG_INSET && y < view.y + view.h) {
            SDL_Rect tr, th;                    /* v90b: the scroll bar: the thumb is taken where it is, the track jumps */

            ui_cp_blur();
            ui_pg_sb_geom(&view, &tr, &th);
            ui_pg_sbgrab = (y >= th.y && y < th.y + th.h) ? y - th.y : th.h / 2;
            ui_pg_sbdrag = 1;
            SDL_CaptureMouse(SDL_TRUE);
            ui_pg_sb_to(&view, y);
        } else if (cat >= 0) {
            ui_cp_blur();
            if (ui_ps_q[0])
                ui_ps_close();                  /* v83: a category puts the search away */
            if (cat != ui_prefs_cat) {          /* another category: its page starts at the top */
                ui_prefs_cat = cat;
                ui_pg_off = ui_pg_tgt = 0.0;
                ui_prefs_hover = -1;
            }
        } else if (row == UI_ROW_BAR) {
            SDL_Rect q;

            ui_cp_blur();
            if (ui_pg_bar_rect(&q))
                ui_be_mouse(&q, x, y);
        } else if (row == UI_ROW_PICKER) {
            SDL_Rect q;

            if (ui_pg_picker_rect(&q))
                ui_cp_mouse(&q, x, y);
        } else {
            ui_cp_blur();
            if (row >= 0 && ui_pref_slider(row)) {
                if (ui_sl_hit(&view, row, x)) { /* v46: the slider takes the mouse until the button is let go */
                    ui_pref_drag = row;
                    SDL_CaptureMouse(SDL_TRUE);
                    ui_sl_drag_to(&view, row, x);
                }
            } else if (row >= 0) {
                int a = ui_pref_arrow_at(row, &view, cy, x, y);

                if (a) {                        /* v83: an arrow hint of a scrolling row: one page on that side */
                    ui_sr_scroll(&ui_pref_sr[row], a * FFMAX(ui_pl_view.w * 0.8, 40.0));
                } else {
                    int c = ui_pref_chip_at(row, &view, cy, x, y);

                    if (c >= 0)
                        ui_pref_choose(row, c); /* one of the choices of the row */
                }
            }
        }
    }
    if (is)
        is->force_refresh = 1;
    return 1;
}

/* v46: while the panel is open, the wheel, a two finger swipe and the arrow keys move the slider the mouse is on, and a drag that
   goes outside the panel goes on. v83: a scrolling choice row takes the wheel and the Left/Right keys when the mouse is on it, the
   page scrolls with the wheel when it is taller than the room, and the hex field of the picker takes the keys and the typing while
   it has the focus. Returns 1 if the event was used. */
static int ui_prefs_event(VideoState *is, SDL_Event *ev)
{
    static double acc = 0.0;
    int r = ui_prefs_hover;
    SDL_Rect p, view;
    int ww, wh;

    if (!ui_prefs_open) {
        ui_pref_drag = -1;
        ui_cp_drag = 0;
        return 0;
    }
    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    p = ui_prefs_rect(ww, wh);
    view = ui_pg_view(&p);
    if (ui_cp_focus && (ev->type == SDL_TEXTINPUT || ev->type == SDL_KEYDOWN)) {
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return ui_cp_hex_event(ev);
    }
    if (ev->type == SDL_TEXTINPUT && (ui_ps_focus || isalnum((unsigned char)ev->text.text[0]))) {
        ui_ps_focus = 1;                        /* v83: typing starts the search */
        ui_ps_add(ev->text.text);
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (ev->type == SDL_KEYDOWN) {              /* v83: the keys of the search */
        SDL_Keycode sk = ev->key.keysym.sym;
        int mod = ev->key.keysym.mod, plain = !(mod & (KMOD_CTRL | KMOD_ALT | KMOD_GUI)), used = 0;

        if (ui_ps_focus) {
            used = 1;                           /* the box has the keys: no shortcut fires while typing */
            if (sk == SDLK_ESCAPE) {
                ui_ps_close();
            } else if (sk == SDLK_BACKSPACE) {
                ui_ps_back();
            } else if (sk == SDLK_RETURN || sk == SDLK_KP_ENTER) {
                ui_ps_focus = 0;                /* what was typed stays; the keys are free again */
            } else if (sk == SDLK_v && (mod & KMOD_CTRL)) {
                char *clip = SDL_GetClipboardText();

                if (clip) {
                    ui_ps_add(clip);
                    SDL_free(clip);
                }
            } else if (sk == SDLK_UP || sk == SDLK_DOWN || sk == SDLK_PAGEUP || sk == SDLK_PAGEDOWN) {
                used = 0;                       /* these scroll the page, below */
            }
        } else if (ui_ps_q[0] && sk == SDLK_ESCAPE) {
            ui_ps_close();                      /* Esc puts the search away first; the next one closes the panel */
            used = 1;
        } else if (sk == SDLK_f && (mod & KMOD_CTRL)) {
            ui_ps_focus = 1;
            used = 1;
        } else if (plain && ((sk >= SDLK_a && sk <= SDLK_z) || (sk >= SDLK_0 && sk <= SDLK_9))) {
            used = 1;                           /* a letter is typed text (it follows as text): not a shortcut */
        }
        if (used) {
            ui_wake();
            if (is)
                is->force_refresh = 1;
            return 1;
        }
    }
    if (ui_pg_sbdrag && ev->type == SDL_MOUSEMOTION) {          /* v90b: the scroll bar follows the mouse */
        ui_pg_sb_to(&view, ev->motion.y);
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (ui_pg_sbdrag && ev->type == SDL_MOUSEBUTTONUP) {
        ui_pg_sbdrag = 0;
        SDL_CaptureMouse(SDL_FALSE);
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (ui_be_drag && ev->type == SDL_MOUSEMOTION) {            /* v84: a chip of the bar editor follows the mouse */
        ui_be_mx = ev->motion.x;
        ui_be_my = ev->motion.y;
        ui_prefs_mx = ui_be_mx;
        ui_prefs_my = ui_be_my;
        if (FFABS(ui_be_mx - ui_be_x0) + FFABS(ui_be_my - ui_be_y0) > 4)
            ui_be_moved = 1;
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (ui_be_drag && ev->type == SDL_MOUSEBUTTONUP) {          /* ... and is dropped where the button is let go */
        SDL_Rect q;

        ui_be_drag = 0;
        SDL_CaptureMouse(SDL_FALSE);
        if (ui_pg_bar_rect(&q))
            ui_be_drop(&q);
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (ev->type == SDL_MOUSEMOTION && ui_cp_drag) {
        SDL_Rect q;

        if (ui_pg_picker_rect(&q)) {
            UiCpGeom G;

            ui_cp_geom(&q, &G);
            ui_cp_drag_to(&G, ev->motion.x, ev->motion.y);
        }
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (ev->type == SDL_MOUSEBUTTONUP && ui_cp_drag) {
        ui_cp_drag = 0;
        SDL_CaptureMouse(SDL_FALSE);
        ui_cp_commit();
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (ev->type == SDL_MOUSEMOTION && ui_pref_drag >= 0) {
        ui_sl_drag_to(&view, ui_pref_drag, ev->motion.x);
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (ev->type == SDL_MOUSEBUTTONUP && ui_pref_drag >= 0) {
        ui_pref_drag = -1;
        SDL_CaptureMouse(SDL_FALSE);
        settings_save();
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (ev->type == SDL_MOUSEWHEEL) {
        double ay = ev->wheel.preciseY, ax = ev->wheel.preciseX;
        int steps;

        if (ev->wheel.direction == SDL_MOUSEWHEEL_FLIPPED) {
            ay = -ay;
            ax = -ax;
        }
        if (r >= 0 && ui_pref_scrolls(r)) {
            ui_sr_scroll(&ui_pref_sr[r], fabs(ax) > fabs(ay) ? ax * 52.0 : -ay * 52.0);     /* sideways, by a swipe or by the wheel */
        } else if (r >= 0 && ui_pref_slider(r) && ui_pg_max <= 0) {
            if (ay * acc < 0.0)
                acc = 0.0;
            acc += ay;
            steps = (int)acc;
            if (steps) {
                acc -= steps;
                ui_sl_nudge(r, steps > 0 ? -1 : 1);     /* the same way round as the volume swipe: up = more */
            }
        } else if (ui_pg_max > 0) {
            ui_pg_tgt = av_clipd(ui_pg_tgt - ay * 48.0, 0.0, (double)ui_pg_max);     /* the page scrolls (a slider keeps the wheel only when the page fits) */
        }
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return 1;                               /* the panel is up: nothing else uses the wheel */
    }
    if (ev->type == SDL_KEYDOWN) {
        SDL_Keycode k = ev->key.keysym.sym;

        if (r >= 0 && ui_pref_slider(r)) {
            int dir = (k == SDLK_UP || k == SDLK_RIGHT || k == SDLK_PAGEUP) ? 1 : (k == SDLK_DOWN || k == SDLK_LEFT || k == SDLK_PAGEDOWN) ? -1 : 0;

            if (dir) {
                int n = (k == SDLK_PAGEUP || k == SDLK_PAGEDOWN) ? 4 : 1;

                while (n--)
                    ui_sl_nudge(r, dir);
                ui_wake();
                if (is)
                    is->force_refresh = 1;
                return 1;
            }
        } else if (r >= 0 && ui_pref_scrolls(r) && (k == SDLK_LEFT || k == SDLK_RIGHT)) {
            ui_sr_scroll(&ui_pref_sr[r], k == SDLK_RIGHT ? 80.0 : -80.0);
            ui_wake();
            if (is)
                is->force_refresh = 1;
            return 1;
        } else if (ui_pg_max > 0 && (k == SDLK_UP || k == SDLK_DOWN || k == SDLK_PAGEUP || k == SDLK_PAGEDOWN)) {
            ui_pg_tgt = av_clipd(ui_pg_tgt + ((k == SDLK_DOWN) ? 48.0 : (k == SDLK_UP) ? -48.0 : (k == SDLK_PAGEDOWN) ? 192.0 : -192.0),
                                 0.0, (double)ui_pg_max);
            ui_wake();
            if (is)
                is->force_refresh = 1;
            return 1;
        }
    }
    return 0;
}

/* Draw one whole frame with frosted glass: used while a menu or the Preferences panel is up,
   and always on the idle screen. is = the stream playing, or NULL on the idle screen. */
static void ui_glass_frame(VideoState *is)
{
    int ww, wh;

    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    ui_glass_resize(ww, wh);

    /* Draw the picture into a texture first, so it can be blurred for the glass */
    if (ui_scene_tex)
        SDL_SetRenderTarget(renderer, ui_scene_tex);
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 255);
    SDL_RenderClear(renderer);
    ui_live_ok = 0;                             /* set again if a video frame is copied for its tile in this drawing */
    if (!is)
        ui_blobs();
    else if (is->audio_st && is->show_mode != SHOW_MODE_VIDEO)
        video_audio_display(is);
    else if (is->video_st)
        video_image_display(is);
    if (is)
        ui_flow_draw(is);
    if (is)
        ui_draw(is);
    ui_titlebar_draw(is);                       /* on the idle screen too */
    if (ui_scene_tex) {
        SDL_SetRenderTarget(renderer, NULL);
        SDL_RenderCopy(renderer, ui_scene_tex, NULL, NULL);
        if (!cfg_solid && (is || ui_prefs_open || ui_q_open || ui_info_open || ui_pk_open))
            ui_glass_blur();    /* the idle screen has no glass, so it skips the blur (v83: Solid has nothing to blur, the bars included) */
    }
    ui_menu_stream = is;
    ui_menu_draw();
    ui_ink_dark = 0;                            /* the glass is smoked: white text on it */
    ui_prefs_draw();
    ui_ink_dark = 0;
    ui_pk_draw();
    ui_ink_dark = 0;
    ui_apl_draw();                              /* v54: over everything, the picker included */
    ui_ink_dark = 0;
    ui_present();
}

/* ---- the big logo on the idle screen ---- */
static SDL_Texture *ui_logo_tex = NULL;
static int ui_logo_tried = 0;       /* the file is only looked for once */
static double ui_logo_top = 0.0;    /* where the artwork starts, as a fraction of the picture height */

/* Load ~/.config/ffplay-custom/logo.png with FFmpeg's PNG decoder. NULL if it is missing. */
static SDL_Texture *ui_logo_load(void)
{
    char path[1024];
    const char *home = getenv("HOME");
    AVFormatContext *fmt = NULL;
    AVCodecContext *dec = NULL;
    const AVCodec *codec;
    AVPacket *pkt = av_packet_alloc();
    AVFrame *frame = av_frame_alloc();
    struct SwsContext *sws = NULL;
    uint8_t *rgba = NULL;
    SDL_Texture *tex = NULL;
    int w, h, ok = 0;

    if (!home || !pkt || !frame)
        goto end;
    snprintf(path, sizeof(path), "%s/.config/ffplay-custom/logo.png", home);
    if (avformat_open_input(&fmt, path, NULL, NULL) < 0)
        goto end;
    if (avformat_find_stream_info(fmt, NULL) < 0 || fmt->nb_streams < 1)
        goto end;
    codec = avcodec_find_decoder(fmt->streams[0]->codecpar->codec_id);
    if (!codec)
        goto end;
    dec = avcodec_alloc_context3(codec);
    if (!dec || avcodec_parameters_to_context(dec, fmt->streams[0]->codecpar) < 0)
        goto end;
    if (avcodec_open2(dec, codec, NULL) < 0)
        goto end;
    if (av_read_frame(fmt, pkt) < 0)
        goto end;
    if (avcodec_send_packet(dec, pkt) < 0)
        goto end;
    if (avcodec_receive_frame(dec, frame) < 0) {
        avcodec_send_packet(dec, NULL);         /* flush, in case the frame is held back */
        if (avcodec_receive_frame(dec, frame) < 0)
            goto end;
    }
    w = frame->width;
    h = frame->height;
    if (w <= 0 || h <= 0 || w > 4096 || h > 4096)
        goto end;

    /* Turn whatever the PNG decoded to into plain RGBA */
    rgba = av_malloc((size_t)w * h * 4);
    sws = sws_getContext(w, h, frame->format, w, h, AV_PIX_FMT_RGBA, SWS_BICUBIC, NULL, NULL, NULL);
    if (!rgba || !sws)
        goto end;
    {
        uint8_t *dst[4] = { rgba, NULL, NULL, NULL };
        int dst_stride[4] = { w * 4, 0, 0, 0 };

        sws_scale(sws, (const uint8_t * const *)frame->data, frame->linesize, 0, h, dst, dst_stride);
    }
    tex = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_RGBA32, SDL_TEXTUREACCESS_STATIC, w, h);
    if (!tex)
        goto end;
    SDL_UpdateTexture(tex, NULL, rgba, w * 4);
    {
        /* The top edge of the artwork: the first row with a solid pixel (soft shadows are skipped) */
        int x, y;

        for (y = 0; y < h && ui_logo_top == 0.0; y++)
            for (x = 0; x < w; x++)
                if (rgba[((size_t)y * w + x) * 4 + 3] >= 128) {
                    ui_logo_top = (double)y / h;
                    break;
                }
    }
    SDL_SetTextureBlendMode(tex, SDL_BLENDMODE_BLEND);
#if SDL_VERSION_ATLEAST(2, 0, 12)
    SDL_SetTextureScaleMode(tex, SDL_ScaleModeBest);
#endif
    ok = 1;

end:
    if (!ok && tex) {
        SDL_DestroyTexture(tex);
        tex = NULL;
    }
    sws_freeContext(sws);
    av_free(rgba);
    avcodec_free_context(&dec);
    avformat_close_input(&fmt);
    av_packet_free(&pkt);
    av_frame_free(&frame);
    return tex;
}

/* How big the logo is and how far it sits from the menu, for a window of ww x wh */
static void ui_logo_metrics(int ww, int wh, int *size, int *gap)
{
    int s = av_clip(wh * 36 / 100, 140, 420);

    s = FFMAX(FFMIN(s, ww * 38 / 100), 100);
    *size = s;
    *gap = s * 2 / 5;
}

/* Load the logo the first time it is needed */
static void ui_logo_prepare(void)
{
    if (!ui_logo_tried) {
        ui_logo_tried = 1;
        ui_logo_tex = ui_logo_load();
    }
}

/* Draw the logo centered on (cx, cy). Without a logo.png the round play badge is used. */
static void ui_logo_draw(int cx, int cy, int size)
{
    SDL_Rect dst = { cx - size / 2, cy - size / 2, size, size };

    ui_logo_prepare();
    if (ui_logo_tex)
        SDL_RenderCopy(renderer, ui_logo_tex, NULL, &dst);
    else
        ui_logo(cx, cy, size);
}

/* v87: the rows that are shown. Media Info only while something plays in the tab, Quit reads Close tab while several tabs
   are open (the classic layout always has Quit). The tabs / classic switch is in Preferences. ui_menu_id[]
   holds the row ids (UI_ROW_*) top to bottom, so the rest of the code keeps working with ids. */
static int ui_menu_n = 5;
static int ui_menu_id[UI_MENU_ITEMS];

static void ui_menu_build(void)
{
    int n = 0;

    ui_menu_id[n++] = UI_ROW_OPEN;
    ui_menu_id[n++] = UI_ROW_QUEUE;
    if (cur_tab->is)
        ui_menu_id[n++] = UI_ROW_INFO;
    else if (!ui_info_mode)
        ui_info_open = 0;
    if (cfg_tabs)                               /* v91: Playback holds the options of a tab, so the tabs layout only for now */
        ui_menu_id[n++] = UI_ROW_PLAY;
    else if (ui_info_mode)
        ui_info_open = 0;
    ui_menu_id[n++] = UI_ROW_QUIT;
    ui_menu_n = n;
}

static const char *ui_menu_text(int id)
{
    if (id == UI_ROW_QUIT && cfg_tabs && ui_ntabs > 1)
        return "Close tab";
    return ui_menu_label[id];
}

/* v90: the place of a row id in the menu, top to bottom (the rows come and go, so the id is not the place) */
static int ui_menu_pos(int id)
{
    int i;

    for (i = 0; i < ui_menu_n; i++)
        if (ui_menu_id[i] == id)
            return i;
    return id;
}

/* Where the menu rows are: next to the logo on the idle screen, or at the right-click spot */
static SDL_Rect ui_menu_rect(int ww, int wh)
{
    SDL_Rect r;
    int i, longest = 0;

    ui_menu_build();
    ui_menu_rowh = av_clip((wh - 16) / ui_menu_n, 28, 44);
    for (i = 0; i < ui_menu_n; i++)
        longest = FFMAX(longest, ui_text_width(ui_menu_text(ui_menu_id[i]), 22));
    r.w = longest + 56 + UI_MENU_ICW;
    r.h = ui_menu_n * UI_MENU_ROW;
    if (ui_idle) {
        /* big logo + gap + menu, centered in the window */
        int ls, gap;

        ui_logo_metrics(ww, wh, &ls, &gap);
        r.x = (ww - (ls + gap + r.w)) / 2 + ls + gap;
        ui_logo_prepare();
        r.y = wh / 2 - ls / 2 + (int)(ui_logo_top * ls + 0.5) - (UI_MENU_ROW - 16) / 2;
        r.y = av_clip(r.y, 8, FFMAX(wh - r.h - 8, 8));    /* v81: Quit is never cut off in a short window */
    } else {
        r.x = av_clip(ui_menu_x, 8, FFMAX(ww - r.w - 8, 8));
        r.y = av_clip(ui_menu_y, 8, FFMAX(wh - r.h - 8, 8));
    }
    return r;
}

/* Draw the menu (and the logo on the idle screen). Does nothing if neither is showing. */
static void toggle_pause(VideoState *is);

/* ----- the queue panel: opens beside the "Queue" row ----- */
#define UI_Q_W 450              /* panel width */
#define UI_Q_ICW 28             /* room for the icon before the name of the Crossfade and Sleep timer rows */
#define UI_Q_HEAD 52            /* the top row: add, previous, play/pause, next, shuffle */
#define UI_Q_ROW 40             /* one queue item */
#define UI_Q_PAD 10             /* space above and below the rows */
#define UI_Q_FOOT 116           /* under the list: crossfade, sleep timer and the counter */

/* What the mouse is over in the panel */
#define UI_Q_NONE 0
#define UI_Q_ADD  1             /* "Add to queue..." */
#define UI_Q_SHUF 2             /* the shuffle icon */
#define UI_Q_ITEM 3             /* a queue item */
#define UI_Q_DOT  4             /* the drag dot at the end of an item */
#define UI_Q_PREV 5             /* previous */
#define UI_Q_PLAY 6             /* play / pause */
#define UI_Q_NEXT 7             /* next */
#define UI_Q_DEL  8             /* the x that removes an item */
#define UI_Q_XF_DEC 9           /* crossfade: shorter */
#define UI_Q_XF_INC 10          /* crossfade: longer */
#define UI_Q_SLEEP  11          /* the sleep timer row */
#define UI_Q_CHIP   12          /* one of its choices (the number is in the item) */
#define UI_Q_XFCHIP 13          /* one of the choices of the crossfade (the number is in the item) */
#define UI_Q_XFROW  14          /* the crossfade row: its choices show while the mouse is on it */

/* How many items are shown at once (the panel scrolls beyond that) */
static int ui_q_visible(int wh)
{
    int room = (wh - 16 - 2 * UI_Q_PAD - UI_Q_HEAD - UI_Q_FOOT) / UI_Q_ROW;

    return av_clip(FFMAX(q_count, 1), 1, av_clip(room, 1, 14));
}

/* Where the panel is: beside the menu, level with the "Queue" row */
static SDL_Rect ui_q_rect(int ww, int wh)
{
    SDL_Rect m = ui_menu_rect(ww, wh), p;
    int gap = ui_idle ? 14 : 22;

    p.w = FFMIN(FFMIN(UI_Q_W, FFMAX(ww / 3, 360)), ww - 16);
    p.h = 2 * UI_Q_PAD + UI_Q_HEAD + ui_q_visible(wh) * UI_Q_ROW + UI_Q_FOOT;
    if (m.x + m.w + gap + p.w <= ww - 8)
        p.x = m.x + m.w + gap;                  /* to the right of the menu */
    else
        p.x = FFMAX(m.x - gap - p.w, 8);        /* no room there: to the left */
    p.y = av_clip(m.y + UI_ROW_QUEUE * UI_MENU_ROW - UI_Q_PAD, 8, FFMAX(wh - p.h - 8, 8));
    return p;
}

/* The choices of the sleep timer. Chosen with ui_sleep_choose(): 0 = off, 1 = end of track, 2 to 5 = minutes. */
static const char *const ui_chip_full[6] = { "Off", "End of track", "5 min", "10 min", "30 min", "1 hr" };
static const char *const ui_chip_short[6] = { "Off", "End", "5m", "10m", "30m", "1h" };

/* The choices of the crossfade, in seconds */
static const char *const ui_xf_names[7] = { "Off", "1s", "2s", "3s", "5s", "8s", "10s" };
static const int ui_xf_vals[7] = { 0, 1, 2, 3, 5, 8, 10 };

/* The list position where the dragged item would land */
static int ui_q_drop(int wh, const SDL_Rect *p)
{
    int top = p->y + UI_Q_PAD + UI_Q_HEAD;
    int slot = av_clip((ui_q_drag_y - top) / UI_Q_ROW, 0, ui_q_visible(wh) - 1);

    return av_clip(ui_q_scroll + slot, 0, FFMAX(q_count - 1, 0));
}

/* Which item is shown at a list position. While one is dragged, the others make room for it. */
static int ui_q_slot_item(int slot, int drop)
{
    int k;

    if (ui_q_drag < 0)
        return slot;
    if (slot == drop)
        return ui_q_drag;
    k = slot < drop ? slot : slot - 1;          /* position without the dragged item */
    return k < ui_q_drag ? k : k + 1;
}

/* What is at (x, y) in the panel? item = the queue item for ITEM, DOT and DEL, or the choice for CHIP. */
static int ui_q_hit(const SDL_Rect *p, int wh, int x, int y, int *item)
{
    int top = p->y + UI_Q_PAD + UI_Q_HEAD, slot, drop = 0, right = p->x + p->w;
    int fy = top + ui_q_visible(wh) * UI_Q_ROW;

    *item = -1;
    if (x < p->x || x >= right || y < p->y || y >= p->y + p->h)
        return UI_Q_NONE;
    if (y < top) {                              /* the top row */
        if (y < p->y + UI_Q_PAD)
            return UI_Q_NONE;
        if (x >= right - 56)
            return UI_Q_SHUF;
        if (x >= right - 96)
            return UI_Q_NEXT;
        if (x >= right - 136)
            return UI_Q_PLAY;
        if (x >= right - 176)
            return UI_Q_PREV;
        return UI_Q_ADD;
    }
    if (y >= fy) {                              /* under the list */
        if (y >= fy + 6 && y < fy + 46)         /* crossfade */
            return UI_Q_XFROW;
        if (y >= fy + 46 && y < fy + 86)        /* sleep timer */
            return UI_Q_SLEEP;
        return UI_Q_NONE;
    }
    slot = (y - top) / UI_Q_ROW;
    if (slot >= ui_q_visible(wh) || ui_q_scroll + slot >= q_count)
        return UI_Q_NONE;
    if (ui_q_drag >= 0)
        drop = ui_q_drop(wh, p);
    *item = ui_q_slot_item(ui_q_scroll + slot, drop);
    if (x >= right - 48)
        return UI_Q_DOT;
    if (x >= right - 86)
        return UI_Q_DEL;
    return UI_Q_ITEM;
}

/* Should a panel stay open with the mouse here? The panel, plus the gap to its menu row. */
static int ui_q_keep(const SDL_Rect *m, const SDL_Rect *p, int x, int y, int row)
{
    int row_top = m->y + row * UI_MENU_ROW;
    int x0 = p->x >= m->x ? m->x + m->w : p->x + p->w;
    int x1 = p->x >= m->x ? p->x : m->x;

    if (x >= p->x - 6 && x < p->x + p->w + 6 && y >= p->y - 6 && y < p->y + p->h + 6)
        return 1;
    return x >= x0 && x < x1 && y >= row_top - 6 && y < row_top + UI_MENU_ROW + 6;
}

static void ui_tv_clean(char *s);

/* Is this text (the inside of a bracket) only download or codec information, like 1080p_25fps_H264? */
static int ui_q_is_codec_info(const char *s)
{
    int n = 0;

    while (av_isdigit(s[n]))
        n++;
    if (n >= 3 && s[n] == 'p')                  /* 720p, 1080p, 1440p, 2160p ... */
        return 1;
    return n >= 2 && !strncmp(s + n, "kbit", 4);        /* 128kbit ... */
}

/* The name shown for a queue item: the file name without its folder, its extension
   and any trailing "(1080p_25fps_H264-128kbit_AAC)" */
static void ui_q_name(int idx, char *out, size_t size)
{
    const char *s = q_items[idx];
    const char *slash = strrchr(s, '/');
    char *dot, *open;
    size_t len;

    snprintf(out, size, "%s", slash ? slash + 1 : s);
    dot = strrchr(out, '.');
    if (dot && dot != out && strlen(dot) <= 5)
        *dot = 0;
    for (;;) {
        len = strlen(out);
        while (len > 0 && out[len - 1] == ' ')
            out[--len] = 0;
        open = strrchr(out, '(');
        if (!open || open == out || len == 0 || out[len - 1] != ')' || !ui_q_is_codec_info(open + 1))
            break;
        *open = 0;
    }
    {                                           /* v39: (Official Music Video), [1080P HD] and the like are left out, as in the tiled view */
        char keep[320];

        snprintf(keep, sizeof(keep), "%s", out);
        ui_tv_clean(out);
        if (!out[0])
            snprintf(out, size, "%s", keep);
    }
}

/* Cut a text so it fits in max_w pixels, ending with "...". s needs room for 4 more bytes. */
static void ui_fit_text(char *s, int px, int max_w)
{
    char tmp[320];
    int len = (int)strlen(s);
    int w = ui_text_width(s, px);
    int keep;

    if (w <= max_w || len < 2)
        return;
    keep = FFMIN((int)((int64_t)len * max_w / w), len - 1);
    for (; keep > 0; keep--) {
        if ((s[keep] & 0xC0) == 0x80)
            continue;                           /* inside a multi-byte character */
        memcpy(tmp, s, keep);
        memcpy(tmp + keep, "...", 4);
        if (ui_text_width(tmp, px) <= max_w)
            break;
    }
    if (keep > 0)
        memcpy(s, tmp, keep + 4);
    else
        memcpy(s, "...", 4);
}

/* A line about 2 pixels thick */
static void ui_q_line(int x0, int y0, int x1, int y1)
{
    SDL_RenderDrawLine(renderer, x0, y0, x1, y1);
    SDL_RenderDrawLine(renderer, x0 + 1, y0, x1 + 1, y1);
    SDL_RenderDrawLine(renderer, x0, y0 + 1, x1, y1 + 1);
}

/* A smooth curve, drawn as 16 short lines */
static void ui_bezier(double x0, double y0, double x1, double y1, double x2, double y2, double x3, double y3)
{
    double px = x0, py = y0;
    int i;

    for (i = 1; i <= 16; i++) {
        double t = i / 16.0, u = 1.0 - t;
        double x = u * u * u * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t * t * t * x3;
        double y = u * u * u * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t * t * t * y3;

        ui_q_line((int)(px + 0.5), (int)(py + 0.5), (int)(x + 0.5), (int)(y + 0.5));
        px = x;
        py = y;
    }
}

/* A filled triangle with its flat side at x (pointing right, dir = 1) or at x + w (pointing left) */
static void ui_tri(int x, int cy, int w, int h, int dir)
{
    int row;

    for (row = 0; row < h; row++) {
        double d = (row < h / 2.0 ? row + 0.5 : h - row - 0.5) / (h / 2.0);
        int len = (int)(w * d + 0.5);
        SDL_Rect line;

        line.y = cy - h / 2 + row;
        line.h = 1;
        line.w = len;
        line.x = dir > 0 ? x : x + w - len;
        SDL_RenderFillRect(renderer, &line);
    }
}

/* The traditional shuffle icon: two curves that cross, with arrow heads on the right */
static void ui_shuffle_icon(int cx, int cy, int r, int g, int b, int a)
{
    SDL_SetRenderDrawColor(renderer, r, g, b, (int)(a * ui_fade));
    ui_bezier(cx - 11, cy - 5, cx + 1, cy - 5, cx - 1, cy + 5, cx + 8, cy + 5);
    ui_bezier(cx - 11, cy + 5, cx + 1, cy + 5, cx - 1, cy - 5, cx + 8, cy - 5);
    ui_tri(cx + 6, cy + 5, 8, 9, 1);
    ui_tri(cx + 6, cy - 5, 8, 9, 1);
}

/* Previous (0), play (1), pause (2) and next (3) */
static void ui_transport_icon(int which, int cx, int cy, int a)
{
    SDL_Rect bar;

    SDL_SetRenderDrawColor(renderer, 230, 230, 230, (int)(a * ui_fade));
    if (which == 0) {
        ui_tri(cx - 11, cy, 10, 14, -1);
        ui_tri(cx - 1, cy, 10, 14, -1);
    } else if (which == 3) {
        ui_tri(cx - 9, cy, 10, 14, 1);
        ui_tri(cx + 1, cy, 10, 14, 1);
    } else if (which == 1) {
        ui_tri(cx - 5, cy, 12, 14, 1);
    } else {
        bar.y = cy - 7;
        bar.w = 4;
        bar.h = 14;
        bar.x = cx - 6;
        SDL_RenderFillRect(renderer, &bar);
        bar.x = cx + 2;
        SDL_RenderFillRect(renderer, &bar);
    }
}

/* The arrow at the end of a menu row that opens a panel */
static void ui_chevron(int x, int cy, int a)
{
    ui_icon(UI_IC_CHEV_R, x + 3, cy, 16, 225, 225, 225, av_clip((int)((a - 40) * ui_fade), 0, 255));
}

/* Choose what the sleep timer does: 0 = off, 1 = stop after the item that plays now, 2 to 5 = in 5, 10, 30
   or 60 minutes (the sound fades out over the last 20 seconds, then playback pauses) */
static void ui_sleep_choose(int sel)
{
    static const int minutes[6] = { 0, 0, 5, 10, 30, 60 };

    q_sleep_item = NULL;
    q_sleep_end = 0;
    ui_sleep_gain = 1.0f;
    ui_sleep_sel = 0;
    if (sel == 1 && q_pos >= 0 && q_pos < q_count) {
        q_sleep_item = q_items[q_pos];
        ui_sleep_sel = 1;
    } else if (sel >= 2 && sel <= 5) {
        q_sleep_end = av_gettime_relative() + (int64_t)minutes[sel] * 60 * 1000000;
        ui_sleep_sel = sel;
    }
}

/* v46: the sleep timer for any number of minutes (0 = off); the sound fades out over its last 20 seconds, as for the others */
static void ui_sleep_set_minutes(int m)
{
    static const int minutes[6] = { 0, 0, 5, 10, 30, 60 };
    int i, best = 2;

    if (m <= 0) {
        ui_sleep_choose(0);
        return;
    }
    q_sleep_item = NULL;
    q_sleep_end = av_gettime_relative() + (int64_t)m * 60 * 1000000;
    ui_sleep_gain = 1.0f;
    for (i = 3; i <= 5; i++)                    /* the queue panel marks the nearest of its own choices */
        if (abs(minutes[i] - m) < abs(minutes[best] - m))
            best = i;
    ui_sleep_sel = best;
}

/* What the sleep row says while it is closed */
static void ui_sleep_text(char *out, size_t size)
{
    int i, left;

    if (q_sleep_end) {
        left = (int)((q_sleep_end - av_gettime_relative() + 999999) / 1000000);
        snprintf(out, size, "%d:%02d left", FFMAX(left, 0) / 60, FFMAX(left, 0) % 60);
    } else if (q_sleep_item) {
        for (i = 0; i < q_count; i++)
            if (q_items[i] == q_sleep_item)
                break;
        if (i == q_pos || i >= q_count)
            snprintf(out, size, "End of track");
        else
            snprintf(out, size, "After item %d", i + 1);
    } else {
        snprintf(out, size, "Off");
    }
}

/* ----- v48: Crossfade and Sleep timer in the queue panel are sliders, like the ones in Preferences -----
   No cascade any more: the track and its fill (a lighter shade of the bar color), the value at the end, and the name nudges in
   from the left margin while the mouse is on the row. The sleep timer slider has its own stops: Off, End of track, then minutes. */
#define UI_QS_N 10
static const int ui_qs_min[UI_QS_N] = { 0, 0, 5, 10, 15, 30, 45, 60, 90, 120 };
static int ui_qs_drag = -1;             /* the slider being dragged: 0 = crossfade, 1 = sleep timer, -1 = none */
static double ui_qs_nud[2];             /* 0 to 1: how far the name of each row has moved for the mouse on it */

/* The stop the sleep timer is at: it follows the timer that runs (the nearest stop to the minutes left) */
static int ui_qs_stop_cur(void)
{
    int i, best = 2, left;

    if (q_sleep_end) {
        left = (int)((q_sleep_end - av_gettime_relative() + 59999999) / 60000000);
        for (i = 3; i < UI_QS_N; i++)
            if (abs(ui_qs_min[i] - left) < abs(ui_qs_min[best] - left))
                best = i;
        return best;
    }
    return q_sleep_item ? 1 : 0;
}

static void ui_qs_set_stop(int s)
{
    s = av_clip(s, 0, UI_QS_N - 1);
    if (s == ui_qs_stop_cur())
        return;
    if (s < 2)
        ui_sleep_choose(s);
    else
        ui_sleep_set_minutes(ui_qs_min[s]);
}

/* Where the sliders are: the track from x0 to x1, the value after it. The same column for both rows. */
static void ui_qs_geom(const SDL_Rect *p, int *x0, int *x1, int *xr)
{
    *xr = p->x + p->w - 20;
    *x1 = *xr - ui_text_width("119:59 left", 18) - 18;
    *x0 = p->x + 20 + UI_Q_ICW + ui_text_width("Sleep timer", 18) + 22;
    if (*x1 - *x0 < 60)
        *x0 = *x1 - 60;
}

static int ui_qs_hit(const SDL_Rect *p, int x)
{
    int x0, x1, xr;

    ui_qs_geom(p, &x0, &x1, &xr);
    return x >= x0 - 12 && x <= x1 + 12;
}

static void ui_qs_drag_to(const SDL_Rect *p, int row, int x)
{
    int x0, x1, xr;
    double t;

    ui_qs_geom(p, &x0, &x1, &xr);
    t = av_clipd((double)(x - x0) / FFMAX(x1 - x0, 1), 0.0, 1.0);
    if (row == 0)
        cfg_crossfade = av_clip((int)(t * 10.0 + 0.5), 0, 10);
    else
        ui_qs_set_stop((int)(t * (UI_QS_N - 1) + 0.5));
}

static void ui_qs_nudge(int row, int dir)
{
    if (row == 0)
        cfg_crossfade = av_clip(cfg_crossfade + dir, 0, 10);
    else
        ui_qs_set_stop(ui_qs_stop_cur() + dir);
    settings_save();
}

/* h:mm:ss, or m:ss when the hours are not needed */
static void ui_fmt_clock(char *out, size_t size, double s, int hours)
{
    int t = (int)(s + 0.5);

    if (t < 0)
        t = 0;
    if (hours)
        snprintf(out, size, "%d:%02d:%02d", t / 3600, t / 60 % 60, t % 60);
    else
        snprintf(out, size, "%d:%02d", t / 60, t % 60);
}

/* How far the fade-in of row number i of the queue panel has got (0 to 1, easing out). The rows start
   one after another; the last ones do not wait longer than a third of a second. */
static double ui_cascade(int i)
{
    double k;

    if (ui_q_drag >= 0)
        return 1.0;
    k = av_clipd((av_gettime_relative() - ui_q_anim_t0 - FFMIN(i * 24000, 300000)) / 170000.0, 0.0, 1.0);
    return 1.0 - (1.0 - k) * (1.0 - k) * (1.0 - k);
}

static void ui_q_draw(int ww, int wh)
{
    static int64_t stats_at = 0;
    static double st_before = 0, st_total = 0;
    static int st_unknown = 0, st_gen = -1;
    SDL_Rect p = ui_q_rect(ww, wh), sep, dot, clip;
    char name[300], text[96], a[24], b[24];
    int vis = ui_q_visible(wh);
    int top = p.y + UI_Q_PAD + UI_Q_HEAD;
    int right = p.x + p.w;
    int max_w = p.w - 20 - 94;
    int drop = 0, i, item, cy, lit, hk = ui_q_hover_kind, fy, marker;
    int paused = ui_menu_stream && ui_menu_stream->paused;
    int64_t now = av_gettime_relative();
    double cur = 0, c;

    if (ui_q_reveal) {              /* just opened: show the playing item with two items above it */
        ui_q_scroll = q_pos - 2;
        ui_q_reveal = 0;
        ui_q_last_scroll = -1;          /* just opened: no gliding, show it in place */
    }
    ui_q_scroll = av_clip(ui_q_scroll, 0, FFMAX(q_count - vis, 0));
    {                                   /* the rows scrolled since the last drawing slide into place */
        double ddt = ui_q_off_t ? av_clipd((now - ui_q_off_t) / 1000000.0, 0.0, 0.1) : 0.0;

        if (ui_q_last_scroll < 0)
            ui_q_off = 0.0;
        else
            ui_q_off += ui_q_scroll - ui_q_last_scroll;
        ui_q_last_scroll = ui_q_scroll;
        ui_q_off = av_clipd(ui_q_off, -3.0, 3.0) * exp(-ddt * 14.0);
        if (fabs(ui_q_off) < 0.01)
            ui_q_off = 0.0;
        ui_q_off_t = now;
    }
    if (ui_q_drag >= 0)
        drop = ui_q_drop(wh, &p);
    ui_glass(&p, 22);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);

    ui_fade = ui_cascade(0);
    /* top row: "Add to queue...", previous, play/pause, next and shuffle */
    cy = p.y + UI_Q_PAD + UI_Q_HEAD / 2;
    ui_label(p.x + 20, cy, "Add to queue...", 20, 240, 240, 240, hk == UI_Q_ADD ? 255 : 210);
    ui_transport_icon(0, right - 156, cy, hk == UI_Q_PREV ? 255 : 175);
    ui_transport_icon(paused ? 1 : 2, right - 116, cy, hk == UI_Q_PLAY ? 255 : 175);
    ui_transport_icon(3, right - 76, cy, hk == UI_Q_NEXT ? 255 : 175);
    if (q_shuffle)
        ui_shuffle_icon(right - 36, cy, cfg_bar_r, cfg_bar_g, cfg_bar_b, 255);     /* on: the bar color */
    else
        ui_shuffle_icon(right - 36, cy, 220, 220, 220, hk == UI_Q_SHUF ? 255 : 150);
    sep.x = p.x + 16;
    sep.y = top - 1;
    sep.w = p.w - 32;
    sep.h = 1;
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 40);
    SDL_RenderFillRect(renderer, &sep);

    if (q_count == 0)
        ui_label(p.x + 20, top + UI_Q_ROW / 2, "The queue is empty", 18, 220, 220, 220, 150);

    clip.x = p.x;
    clip.y = top;
    clip.w = p.w;
    clip.h = vis * UI_Q_ROW;
    SDL_RenderSetClipRect(renderer, &clip);     /* rows slide in and out at the list's edges */
    for (i = -1; i <= vis && ui_q_scroll + i < q_count; i++) {
        if (ui_q_scroll + i < 0)
            continue;
        item = ui_q_slot_item(ui_q_scroll + i, drop);
        cy = top + (int)((i + ui_q_off) * UI_Q_ROW) + UI_Q_ROW / 2;
        ui_fade = ui_cascade(FFMAX(i, 0) + 1);
        lit = ui_q_drag < 0 && item == ui_q_hover_idx &&
              (hk == UI_Q_ITEM || hk == UI_Q_DOT || hk == UI_Q_DEL);
        marker = q_items[item] == q_sleep_item;
        ui_q_name(item, name, 290);
        ui_fit_text(name, 18, max_w - (marker ? 28 : 0));
        if (item == q_pos || item == ui_q_drag)
            ui_label(p.x + 20 + (int)((1.0 - ui_fade) * 12), cy, name, 18, av_clip(cfg_bar_r + 40, 0, 255),
                     av_clip(cfg_bar_g + 40, 0, 255), av_clip(cfg_bar_b + 40, 0, 255), 255);
        else
            ui_label(p.x + 20 + (int)((1.0 - ui_fade) * 12), cy, name, 18, 240, 240, 240, lit ? 255 : 205);
        if (marker)                 /* playback stops after this item */
            ui_label(right - 120, cy, "Zz", 15, av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255),
                     av_clip(cfg_bar_b + 40, 0, 255), 230);

        /* the x that removes the item: only on the row the mouse is on (v45) */
        if (lit)
            ui_icon(UI_IC_X, right - 67, cy, 16, 230, 230, 230, (int)((hk == UI_Q_DEL ? 255 : 140) * ui_fade));

        /* the dot to drag by: the bar color for the playing item and the one being dragged */
        dot.w = 10;
        dot.h = 10;
        dot.x = right - 30;
        dot.y = cy - 5;
        if (item == q_pos || item == ui_q_drag)
            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, (int)(255 * ui_fade));
        else
            SDL_SetRenderDrawColor(renderer, 200, 200, 200, (int)((lit ? 200 : 120) * ui_fade));
        ui_pill(&dot);
    }

    SDL_RenderSetClipRect(renderer, NULL);

    /* under the list */
    fy = top + vis * UI_Q_ROW;
    sep.x = p.x + 16;
    sep.y = fy + 3;
    sep.w = p.w - 32;
    sep.h = 1;
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 40);
    SDL_RenderFillRect(renderer, &sep);

    ui_fade = ui_cascade(vis + 1);
    /* v48: crossfade and sleep timer: a slider each, with the name nudging in from the left margin while the mouse is on the row */
    {
        static int64_t qs_last = 0;
        int64_t tq = av_gettime_relative();
        double dtq = tq - qs_last > 100000 ? 0.016 : (tq - qs_last) / 1000000.0;
        int row;

        qs_last = tq;
        ui_xf_anim = 0;
        ui_chip_anim = 0;
        for (row = 0; row < 2; row++) {
            SDL_Rect tr, fill;
            int rcy = fy + (row ? 66 : 26), x0, x1, xr, mv = 0, nudge;
            int hot = row == ui_qs_drag || (row ? hk == UI_Q_SLEEP : hk == UI_Q_XFROW);
            double ne = ui_pop_step(&ui_qs_nud[row], hot, dtq, &mv), t;

            if (mv)
                ui_xf_anim = 1;
            nudge = (int)(UI_PREF_NUDGE * ne + 0.5);
            ui_icon(row ? UI_IC_MOON : UI_IC_FADE, p.x + 20 + nudge, rcy, 18, 240, 240, 240, hot ? 255 : 190);
            ui_label(p.x + 20 + UI_Q_ICW + nudge, rcy, row ? "Sleep timer" : "Crossfade", 18, 240, 240, 240, hot ? 255 : 210);
            ui_qs_geom(&p, &x0, &x1, &xr);
            t = row ? ui_qs_stop_cur() / (double)(UI_QS_N - 1) : cfg_crossfade / 10.0;
            tr.x = x0;
            tr.h = hot ? 8 : 6;
            tr.y = rcy - tr.h / 2;
            tr.w = x1 - x0;
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, (int)(45 * ui_fade));
            ui_pill(&tr);
            fill = tr;
            fill.w = t > 0.0 ? FFMAX((int)(tr.w * t), tr.h) : 0;
            SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255),
                                   av_clip(cfg_bar_b + 60, 0, 255), (int)((hot ? 235 : 200) * ui_fade));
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
                    ui_chip_anim = 1;           /* the timer runs: the fill follows it */
            }
            ui_label(xr - ui_text_width(text, 18), rcy, text, 18, hot ? 255 : 225, hot ? 255 : 225, hot ? 255 : 225, 255);
        }
    }

    /* the counter: which item, and how far through the whole queue. Quiet on purpose. */
    if (st_gen != q_dur_gen || now - stats_at > 400000 || now < stats_at) {
        st_gen = q_dur_gen;
        queue_stats(ui_menu_stream != NULL, &st_before, &st_total, &st_unknown);
        stats_at = now;
    }
    if (ui_menu_stream) {
        c = get_master_clock(ui_menu_stream);
        if (!isnan(c)) {
            cur = c;
            if (ui_menu_stream->ic && ui_menu_stream->ic->start_time != AV_NOPTS_VALUE)
                cur -= ui_menu_stream->ic->start_time / (double)AV_TIME_BASE;
        }
    }
    ui_fmt_clock(a, sizeof(a), st_before + FFMAX(cur, 0), st_total >= 3600);
    ui_fmt_clock(b, sizeof(b), st_total, st_total >= 3600);
    snprintf(text, sizeof(text), "%d/%d   [%s / %s%s]", FFMAX(q_pos + 1, 0), q_count, a, b, st_unknown ? "+" : "");
    ui_label_c(p.x + p.w / 2, fy + 100, text, 15, 170, 170, 170, 255);
    ui_fade = 1.0;
}

/* ----- the Media Info panel: opens beside the "Media Info" row ----- */
#define UI_I_ROW 30             /* height of one line */
#define UI_I_PAD 14             /* space above and below the lines */
#define UI_INFO_MAX 24
static char ui_il_label[UI_INFO_MAX][16];
static char ui_il_value[UI_INFO_MAX][200];

static void ui_info_put(int *n, const char *label, const char *value)
{
    if (*n >= UI_INFO_MAX || !value || !*value)
        return;
    snprintf(ui_il_label[*n], sizeof(ui_il_label[0]), "%s", label);
    snprintf(ui_il_value[*n], sizeof(ui_il_value[0]), "%s", value);
    (*n)++;
}

/* A codec name with its profile, like "aac (LC)" */
static void ui_info_codec(char *out, size_t size, enum AVCodecID id, int profile)
{
    const char *prof = avcodec_profile_name(id, profile);

    if (prof)
        snprintf(out, size, "%s (%s)", avcodec_get_name(id), prof);
    else
        snprintf(out, size, "%s", avcodec_get_name(id));
}

/* Collect what is known about the file that is playing. Returns the number of lines. */
static int ui_info_collect(VideoState *is)
{
    static const char *const tags[5][2] = {
        { "title", "Title" }, { "artist", "Artist" }, { "album", "Album" },
        { "date", "Date" }, { "genre", "Genre" }
    };
    AVFormatContext *ic;
    AVDictionaryEntry *e;
    AVCodecParameters *par;
    AVRational fr;
    const char *pf;
    char v[200];
    int n = 0, i;
    int64_t s;

    if (!is || !(ic = is->ic))
        return 0;
    for (i = 0; i < 5; i++) {
        e = av_dict_get(ic->metadata, tags[i][0], NULL, 0);
        if (e)
            ui_info_put(&n, tags[i][1], e->value);
    }
    if (ic->iformat && ic->iformat->long_name)
        ui_info_put(&n, "Format", ic->iformat->long_name);
    if (ic->duration > 0) {
        s = ic->duration / AV_TIME_BASE;
        if (s >= 3600)
            snprintf(v, sizeof(v), "%d:%02d:%02d", (int)(s / 3600), (int)(s / 60 % 60), (int)(s % 60));
        else
            snprintf(v, sizeof(v), "%d:%02d", (int)(s / 60), (int)(s % 60));
        ui_info_put(&n, "Duration", v);
    }
    if (ic->bit_rate > 0) {
        snprintf(v, sizeof(v), "%d kb/s", (int)(ic->bit_rate / 1000));
        ui_info_put(&n, "Bit rate", v);
    }
    if (is->video_st && is->video_st->codecpar) {
        par = is->video_st->codecpar;
        ui_info_codec(v, sizeof(v), par->codec_id, par->profile);
        ui_info_put(&n, "Video", v);
        if (par->width > 0 && par->height > 0) {
            snprintf(v, sizeof(v), "%dx%d", par->width, par->height);
            ui_info_put(&n, "Resolution", v);
        }
        fr = av_guess_frame_rate(ic, is->video_st, NULL);
        if (fr.num > 0 && fr.den > 0) {
            snprintf(v, sizeof(v), "%.3g fps", av_q2d(fr));
            ui_info_put(&n, "Frame rate", v);
        }
        pf = par->format >= 0 ? av_get_pix_fmt_name((enum AVPixelFormat)par->format) : NULL;
        if (pf)
            ui_info_put(&n, "Pixel format", pf);
        if (par->bit_rate > 0) {
            snprintf(v, sizeof(v), "%d kb/s", (int)(par->bit_rate / 1000));
            ui_info_put(&n, "Video rate", v);
        }
    }
    if (is->audio_st && is->audio_st->codecpar) {
        par = is->audio_st->codecpar;
        ui_info_codec(v, sizeof(v), par->codec_id, par->profile);
        ui_info_put(&n, "Audio", v);
        if (par->sample_rate > 0) {
            snprintf(v, sizeof(v), "%d Hz", par->sample_rate);
            ui_info_put(&n, "Sample rate", v);
        }
        if (par->ch_layout.nb_channels > 0) {
            if (av_channel_layout_describe(&par->ch_layout, v, sizeof(v)) < 0)
                snprintf(v, sizeof(v), "%d", par->ch_layout.nb_channels);
            ui_info_put(&n, "Channels", v);
        }
        if (par->bit_rate > 0) {
            snprintf(v, sizeof(v), "%d kb/s", (int)(par->bit_rate / 1000));
            ui_info_put(&n, "Audio rate", v);
        }
    }
    return n;
}

#define UI_TO_ROW 40            /* v90: height of one option of the Tab Options panel */

static int ui_tabopt_n(void)    /* how many options the panel has (one for now) */
{
    return 1;
}

static int ui_tabopt_h(void)    /* the panel: the options and a line under them */
{
    return 2 * UI_I_PAD + ui_tabopt_n() * UI_TO_ROW + 24;
}

static SDL_Rect ui_info_rect(int ww, int wh, int lines)
{
    SDL_Rect m = ui_menu_rect(ww, wh), p;
    int gap = ui_idle ? 14 : 22;
    int rows = av_clip(lines, 1, FFMAX((wh - 16 - 2 * UI_I_PAD) / UI_I_ROW, 1));

    p.w = FFMIN(FFMIN(480, FFMAX(ww / 3, 380)), ww - 16);
    p.h = ui_info_mode ? ui_tabopt_h() : 2 * UI_I_PAD + rows * UI_I_ROW;
    if (m.x + m.w + gap + p.w <= ww - 8)
        p.x = m.x + m.w + gap;
    else
        p.x = FFMAX(m.x - gap - p.w, 8);
    p.y = av_clip(m.y + (ui_info_mode ? ui_menu_pos(UI_ROW_PLAY) : UI_ROW_INFO) * UI_MENU_ROW - UI_I_PAD, 8, FFMAX(wh - p.h - 8, 8));
    return p;
}

/* ----- v90, v91: the Playback panel. For now it holds the options of the tab that is shown, one switch each. What is set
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

static const char *ui_tabopt_name(int i)
{
    return "Close tab at end of queue";
}

static int ui_tabopt_get(int i)
{
    return cur_tab->close_at_end;
}

static void ui_tabopt_flip(int i)
{
    cur_tab->close_at_end = !cur_tab->close_at_end;
    cfg_tab_close_end = cur_tab->close_at_end;      /* this value is now the one new tabs start with */
    settings_save();
}

/* A click in the panel: a row flips its switch */
static void ui_tabopt_click(const SDL_Rect *p, int x, int y)
{
    int i;

    for (i = 0; i < ui_tabopt_n(); i++) {
        SDL_Rect r = ui_tabopt_row(p, i);

        if (x >= r.x && x < r.x + r.w && y >= r.y && y < r.y + r.h)
            ui_tabopt_flip(i);
    }
}

static void ui_tabopt_draw(int ww, int wh)
{
    SDL_Rect p = ui_info_rect(ww, wh, 1), sw, kn;
    int i, cy, mx, my, on;

    ui_glass(&p, 22);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_GetMouseState(&mx, &my);
    for (i = 0; i < ui_tabopt_n(); i++) {
        SDL_Rect r = ui_tabopt_row(&p, i);
        int hot = mx >= r.x && mx < r.x + r.w && my >= r.y && my < r.y + r.h;

        on = ui_tabopt_get(i);
        cy = r.y + r.h / 2;
        ui_label(r.x + 20, cy, ui_tabopt_name(i), 18, 240, 240, 240, hot ? 255 : 220);
        sw.w = 40;
        sw.h = 20;
        sw.x = r.x + r.w - 20 - sw.w;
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
    ui_label(p.x + 20, p.y + UI_I_PAD + ui_tabopt_n() * UI_TO_ROW + 12, "Also what the next new tab starts with", 14, 190, 190, 190, 170);
}

static void ui_info_draw(int ww, int wh)
{
    int n;
    SDL_Rect p;
    char val[220];
    int rows, i, cy;

    if (ui_info_mode) {                         /* v90: the side panel is the Tab Options */
        ui_tabopt_draw(ww, wh);
        return;
    }
    n = ui_info_collect(ui_menu_stream);
    p = ui_info_rect(ww, wh, n);
    rows = (p.h - 2 * UI_I_PAD) / UI_I_ROW;
    ui_glass(&p, 22);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    if (n == 0) {
        ui_label(p.x + 20, p.y + UI_I_PAD + UI_I_ROW / 2,
                 ui_menu_stream ? "No information in this file" : "Nothing is playing",
                 18, 220, 220, 220, 160);
        return;
    }
    for (i = 0; i < n && i < rows; i++) {
        cy = p.y + UI_I_PAD + i * UI_I_ROW + UI_I_ROW / 2;
        ui_label(p.x + 20, cy, ui_il_label[i], 16, 190, 190, 190, 200);
        av_strlcpy(val, ui_il_value[i], sizeof(val));
        ui_fit_text(val, 18, p.w - 20 - 112 - 20);
        ui_label(p.x + 20 + 112, cy, val, 18, 240, 240, 240, 255);
    }
}

/* v90: where Play on the idle screen starts: the top of the queue; after a sleep stop the next item; after the Home button the
   item the tab was on */
static int ui_idle_first(void)
{
    if (q_hold && q_home && q_pos >= 0 && q_pos < q_count)
        return q_pos;
    return (q_hold && q_pos + 1 < q_count) ? q_pos + 1 : 0;
}

/* End the file that is playing. The main loop then goes on with whatever queue_next() says. */
static void ui_end_current(VideoState *is)
{
    SDL_Event e;

    if (!is)
        return;
    ui_user_skip = 1;
    SDL_zero(e);
    e.type = FF_QUIT_EVENT;
    e.user.data1 = is;
    SDL_PushEvent(&e);
}

/* v52: there is no File / Folder popup any more: "Open Media" goes straight to the picker. */

/* ----- the menu of a queue item (right-click) ----- */
#define UI_CTX_ROW 40

static const char *ui_ctx_label(int i)
{
    if (i == 0)
        return "Remove from queue";
    if (i == 2)
        return "Add to playlist";               /* v54 */
    return ui_ctx_name && ui_ctx_name == q_sleep_item ? "Cancel sleep after item" : "Sleep after this item";
}

static SDL_Rect ui_ctx_rect(int ww, int wh)
{
    SDL_Rect r;
    int w = FFMAX(ui_text_width("Remove from queue", 20), ui_text_width("Cancel sleep after item", 20));

    r.w = w + 56 + UI_MENU_ICW;
    r.h = 3 * UI_CTX_ROW + 16;
    r.x = av_clip(ui_ctx_x, 8, FFMAX(ww - r.w - 8, 8));
    r.y = av_clip(ui_ctx_y, 8, FFMAX(wh - r.h - 8, 8));
    return r;
}

static int ui_ctx_hit(const SDL_Rect *r, int x, int y)
{
    if (x < r->x || x >= r->x + r->w || y < r->y + 8 || y >= r->y + 8 + 3 * UI_CTX_ROW)
        return -1;
    return (y - r->y - 8) / UI_CTX_ROW;
}

static void ui_ctx_draw(int ww, int wh)
{
    SDL_Rect r = ui_ctx_rect(ww, wh);
    int i, row_y;

    ui_glass(&r, 18);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    for (i = 0; i < 3; i++) {
        row_y = r.y + 8 + i * UI_CTX_ROW;
        ui_icon(i == 2 ? UI_IC_PLAYLIST : i ? UI_IC_MOON : UI_IC_TRASH, r.x + 28, row_y + UI_CTX_ROW / 2, 18, 240, 240, 240,
                i == ui_ctx_hover ? 255 : 190);
        ui_label(r.x + 28 + UI_MENU_ICW, row_y + UI_CTX_ROW / 2, ui_ctx_label(i), 20, 240, 240, 240,
                 i == ui_ctx_hover ? 255 : 205);
        if (i == ui_ctx_hover) {
            SDL_Rect dot = { r.x + 11, row_y + UI_CTX_ROW / 2 - 3, 6, 6 };

            SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255),
                                   av_clip(cfg_bar_b + 40, 0, 255), 235);
            ui_pill(&dot);
        }
    }
}

/* 0 = remove the item, 1 = sleep after it (or stop doing that), 2 = add it to a playlist (v54) */
static void ui_ctx_action(VideoState *is, int act)
{
    char *name = ui_ctx_name;
    int i, idx = -1, was_playing;

    ui_ctx_open = 0;
    ui_ctx_name = NULL;
    ui_ctx_hover = -1;
    for (i = 0; i < q_count; i++)
        if (q_items[i] == name)
            idx = i;
    if (idx < 0)
        return;
    if (act == 0) {
        was_playing = (idx == q_pos);
        queue_remove(idx);
        ui_q_hover_kind = UI_Q_NONE;
        ui_q_hover_idx = -1;
        if (was_playing)
            ui_end_current(is);     /* the next item takes its place */
    } else if (act == 2) {
        ui_apl_for_path(q_items[idx], ui_ctx_x, ui_ctx_y);
    } else {
        q_sleep_end = 0;
        ui_sleep_gain = 1.0f;
        q_sleep_item = (q_sleep_item == q_items[idx]) ? NULL : q_items[idx];
        ui_sleep_sel = q_sleep_item ? 1 : 0;
    }
}

static void ui_q_show(void)
{
    if (!ui_q_open) {
        ui_q_reveal = 1;            /* scroll to the playing item the first time it is drawn */
        ui_q_anim_t0 = av_gettime_relative();       /* and the rows fade in */
    }
    ui_q_open = 1;
}

static void ui_menu_draw(void)
{
    SDL_Rect r, card, row, dot;
    static int was_shown = 0;
    int ww, wh, i, pad, cy, lit, shown = ui_menu_open && !ui_idle;
    double k;

    if (shown && !was_shown)
        ui_menu_anim_t0 = av_gettime_relative();     /* the rows fade in from this moment */
    was_shown = shown;
    if (ui_prefs_open || ui_pk_open || (!ui_idle && !ui_menu_open))
        return;
    if (ui_ctx_open && (!ui_q_open || (!ui_idle && !ui_menu_open)))
        ui_ctx_open = 0;
    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    r = ui_menu_rect(ww, wh);

    /* The popup gets a glass card around its rows. The idle screen has no card at all. */
    if (!ui_idle) {
        pad = 8;
        card.x = r.x - pad;
        card.y = r.y - pad;
        card.w = r.w + 2 * pad;
        card.h = r.h + 2 * pad;
        ui_glass(&card, 20);
    }

    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_ink_dark = ui_idle ? 0 : ui_solid_ink(); /* white text on the card (v83: dark on a light Solid card) */
    for (i = 0; i < ui_menu_n; i++) {
        int id = ui_menu_id[i];                 /* v87: which row this position is */

        row.x = r.x;
        row.y = r.y + i * UI_MENU_ROW;
        row.w = r.w;
        row.h = UI_MENU_ROW;
        cy = row.y + row.h / 2;
        lit = id == ui_menu_hover ||
              (id == UI_ROW_QUEUE && ui_q_open) || (id == UI_ROW_INFO && ui_info_open && !ui_info_mode) ||
              (id == UI_ROW_PLAY && ui_info_open && ui_info_mode);
        k = ui_idle ? 1.0 : av_clipd((av_gettime_relative() - ui_menu_anim_t0 - i * 40000) / 180000.0, 0.0, 1.0);
        k = 1.0 - (1.0 - k) * (1.0 - k) * (1.0 - k);        /* ease out: quick, then settling */
        {
            static const int icons[UI_MENU_ITEMS] = { UI_IC_OPEN, UI_IC_QUEUE, UI_IC_INFO, UI_IC_POWER, UI_IC_PLAY };

            ui_icon(icons[id], row.x + 28 + (int)((1.0 - k) * 10), cy, 20, 240, 240, 240, (int)((lit ? 255 : 190) * k));
        }
        ui_label(row.x + 28 + UI_MENU_ICW + (int)((1.0 - k) * 10), cy, ui_menu_text(id), 22, 240, 240, 240,
                 (int)((lit ? 255 : 205) * k));
        if (id == UI_ROW_QUEUE || id == UI_ROW_INFO || id == UI_ROW_PLAY)
            ui_chevron(row.x + r.w - 22, cy, (int)((lit ? 255 : 170) * k));
        if (lit) {                  /* a small dot marks the row under the mouse */
            dot.x = row.x + 11;
            dot.y = cy - 3;
            dot.w = 6;
            dot.h = 6;
            SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255),
                                   av_clip(cfg_bar_b + 40, 0, 255), (int)(235 * k));
            ui_pill(&dot);
        }
    }
    if (ui_idle) {
        int ls, gap;

        ui_logo_metrics(ww, wh, &ls, &gap);
        ui_logo_draw(r.x - gap - ls / 2, wh / 2, ls);
    }
    ui_ink_dark = 0;                            /* white text on the side panels */
    if (ui_q_open)
        ui_q_draw(ww, wh);
    else if (ui_info_open)
        ui_info_draw(ww, wh);
    if (ui_ctx_open)
        ui_ctx_draw(ww, wh);
    ui_ink_dark = 0;
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
}

/* Do what a menu row says */
static void ui_menu_action(VideoState *is, int item)
{
    if (item == UI_ROW_OPEN) {          /* v52: Open Media: one picker for files and folders */
        ui_menu_open = 0;
        ui_menu_hover = -1;
        ui_q_open = 0;
        ui_info_open = 0;
        ui_pick_start(0);
        return;
    }
    if (item == UI_ROW_QUEUE) {         /* Queue: show the queue panel */
        ui_q_show();
        ui_info_open = 0;
                return;
    }
    if (item == UI_ROW_INFO) {          /* Media Info: show the information panel */
        ui_info_mode = 0;
        ui_info_open = 1;
        ui_q_open = 0;
                return;
    }
    if (item == UI_ROW_PLAY) {        /* v91: Playback: the same side panel, with the options of this tab */
        ui_info_mode = 1;
        ui_info_open = 1;
        ui_q_open = 0;
        return;
    }
    ui_menu_open = 0;
    ui_menu_hover = -1;
    ui_q_open = 0;
    ui_info_open = 0;
    if (cfg_tabs && ui_ntabs > 1) {
        ui_tab_close_cur();         /* v87: several tabs: this one closes */
    } else {
        do_exit(is);                /* Quit */
    }
}

/* Mouse events in the queue panel. Returns 1 if the panel used the event. */
static int ui_q_mouse(VideoState *is, SDL_Event *ev, int ww, int wh, int x, int y)
{
    SDL_Rect p = ui_q_rect(ww, wh);
    int item, kind = ui_q_hit(&p, wh, x, y, &item);
    int was_playing;

    if (ev->type == SDL_MOUSEMOTION) {
        ui_q_hover_kind = kind;
        ui_q_hover_idx = item;
        if (kind != UI_Q_NONE) {
            ui_menu_hover = UI_ROW_QUEUE;   /* the "Queue" row stays lit while the mouse is in the panel */
            return 1;
        }
        return 0;
    }
    if (ev->type != SDL_MOUSEBUTTONDOWN || ev->button.button != SDL_BUTTON_LEFT)
        return 0;
    if (kind == UI_Q_NONE)          /* a click on the panel's padding does nothing */
        return x >= p.x && x < p.x + p.w && y >= p.y && y < p.y + p.h;

    if (kind == UI_Q_ADD) {
        ui_menu_open = 0;
        ui_q_open = 0;
        ui_menu_hover = -1;
        ui_pick_start(2);           /* choose files to add to the queue */
    } else if (kind == UI_Q_SHUF) {
        queue_set_shuffle(!q_shuffle);
    } else if (kind == UI_Q_PREV) {
        q_step = -1;                /* the main loop plays the item before this one */
        ui_end_current(is);
    } else if (kind == UI_Q_NEXT) {
        q_step = 1;
        ui_end_current(is);
    } else if (kind == UI_Q_PLAY) {
        if (is)
            toggle_pause(is);
        else if (q_count > 0)       /* the idle screen: play the queue from the top, or go on after a sleep stop */
            q_forced = ui_idle_first();
    } else if (kind == UI_Q_XFROW || kind == UI_Q_SLEEP) {
        if (ui_qs_hit(&p, x)) {     /* v48: the slider takes the mouse until the button is let go */
            ui_qs_drag = kind == UI_Q_SLEEP;
            SDL_CaptureMouse(SDL_TRUE);
            ui_qs_drag_to(&p, ui_qs_drag, x);
        }
    } else if (kind == UI_Q_DEL) {
        was_playing = (item == q_pos);
        queue_remove(item);
        ui_q_hover_kind = UI_Q_NONE;
        ui_q_hover_idx = -1;
        if (was_playing)
            ui_end_current(is);     /* the next item takes its place */
    } else if (kind == UI_Q_DOT) {
        ui_q_drag = item;           /* start dragging this item */
        ui_q_drag_y = y;
        SDL_CaptureMouse(SDL_TRUE); /* keep getting the mouse even outside the window */
    } else {                        /* an item: a click plays it (when the mouse comes up), held and moved it is dragged */
        ui_q_press = item;
        ui_q_press_x = x;
        ui_q_press_y = y;
        ui_q_press_is = is;
        SDL_CaptureMouse(SDL_TRUE);
    }
    return 1;
}

/* Mouse events for the menu. Returns 1 if the menu used the event.
   is = the stream playing now, or NULL on the idle screen. */
static int ui_menu_mouse(VideoState *is, SDL_Event *ev)
{
    SDL_Rect r, p, ip, op;
    int ww, wh, x, y, row, kind, item, hit;

    if (ui_prefs_open)
        return ui_prefs_mouse(is, ev);
    if (ui_qs_drag >= 0 && ev->type == SDL_MOUSEMOTION) {       /* v48: a slider of the queue panel is being dragged */
        SDL_GetWindowSize(cur_tab->window, &ww, &wh);
        p = ui_q_rect(ww, wh);
        ui_qs_drag_to(&p, ui_qs_drag, ev->motion.x);
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (ui_pk_open)
        return ui_pk_mouse(is, ev);             /* v44 */
    if (ui_tv_ctx_mouse(is, ev))                /* v39: right-click on a tile of the tiled view */
        return 1;

    ui_menu_last_move = av_gettime_relative();     /* the popup closes when the mouse rests */

    if (ui_ctx_open && (!ui_q_open || (!ui_idle && !ui_menu_open)))
        ui_ctx_open = 0;
    if (ui_ctx_open) {              /* the item menu owns the mouse until it closes */
        SDL_GetWindowSize(cur_tab->window, &ww, &wh);
        op = ui_ctx_rect(ww, wh);
        x = (ev->type == SDL_MOUSEMOTION) ? ev->motion.x : ev->button.x;
        y = (ev->type == SDL_MOUSEMOTION) ? ev->motion.y : ev->button.y;
        hit = ui_ctx_hit(&op, x, y);
        if (ev->type == SDL_MOUSEMOTION) {
            ui_ctx_hover = hit;
        } else if (ev->type == SDL_MOUSEBUTTONDOWN) {
            if (ev->button.button == SDL_BUTTON_LEFT && hit >= 0)
                ui_ctx_action(is, hit);
            else
                ui_ctx_open = 0;    /* a click anywhere else (or a right-click) closes it */
        }
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return 1;
    }

    if (ev->type == SDL_MOUSEBUTTONDOWN && ev->button.button == SDL_BUTTON_RIGHT && ui_q_open &&
        ui_q_drag < 0 && (ui_idle || ui_menu_open)) {
        /* right-click on a queue item: its own menu */
        SDL_GetWindowSize(cur_tab->window, &ww, &wh);
        p = ui_q_rect(ww, wh);
        kind = ui_q_hit(&p, wh, ev->button.x, ev->button.y, &item);
        if (item >= 0 && (kind == UI_Q_ITEM || kind == UI_Q_DOT || kind == UI_Q_DEL)) {
            ui_ctx_open = 1;
            ui_ctx_x = ev->button.x;
            ui_ctx_y = ev->button.y;
            ui_ctx_name = q_items[item];
            ui_ctx_hover = -1;
            ui_wake();
            if (is)
                is->force_refresh = 1;
            return 1;
        }
        if (ev->button.x >= p.x && ev->button.x < p.x + p.w && ev->button.y >= p.y && ev->button.y < p.y + p.h)
            return 1;               /* a right-click on the rest of the panel does nothing */
    }
    if (ev->type == SDL_MOUSEBUTTONDOWN && ev->button.button == SDL_BUTTON_RIGHT && !ui_idle && !ui_too_small()) {
        /* right-click on the video: open the menu at the mouse */
        ui_menu_open = 1;
        ui_menu_x = ev->button.x;
        ui_menu_y = ev->button.y;
        ui_menu_hover = -1;
        ui_q_open = 0;
        ui_info_open = 0;
        ui_q_drag = -1;
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (!ui_idle && !ui_menu_open)
        return 0;

    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    r = ui_menu_rect(ww, wh);
    x = (ev->type == SDL_MOUSEMOTION) ? ev->motion.x : ev->button.x;
    y = (ev->type == SDL_MOUSEMOTION) ? ev->motion.y : ev->button.y;
    row = (x >= r.x && x < r.x + r.w && y >= r.y && y < r.y + r.h) ? (y - r.y) / UI_MENU_ROW : -1;
    row = (row >= 0 && row < ui_menu_n) ? ui_menu_id[row] : -1;     /* v87: the row's id */

    if (ui_q_press >= 0) {          /* the mouse is down on a name: it becomes a drag once it has moved a little */
        if (ev->type == SDL_MOUSEMOTION && (FFABS(x - ui_q_press_x) >= 5 || FFABS(y - ui_q_press_y) >= 5)) {
            ui_q_drag = ui_q_press;
            ui_q_drag_y = y;
            ui_q_press = -1;
        } else {
            if (is)
                is->force_refresh = 1;
            return 1;
        }
    }
    if (ui_q_drag >= 0) {           /* dragging a queue item: the panel owns the mouse */
        if (ev->type == SDL_MOUSEMOTION) {
            ui_q_drag_y = y;
            ui_wake();
            ui_q_autoscroll();
        }
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (ui_q_open && ui_q_mouse(is, ev, ww, wh, x, y)) {
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    if (ui_info_open) {             /* the information panel only shows things, but it keeps the mouse */
        ip = ui_info_rect(ww, wh, ui_info_mode ? 1 : ui_info_collect(is));
        if (x >= ip.x && x < ip.x + ip.w && y >= ip.y && y < ip.y + ip.h) {
            if (ev->type == SDL_MOUSEMOTION)
                ui_menu_hover = ui_info_mode ? UI_ROW_PLAY : UI_ROW_INFO;
            else if (ui_info_mode && ev->type == SDL_MOUSEBUTTONDOWN && ev->button.button == SDL_BUTTON_LEFT)
                ui_tabopt_click(&ip, x, y);     /* v90 */
            if (is)
                is->force_refresh = 1;
            return 1;
        }
    }

    if (ev->type == SDL_MOUSEMOTION) {
        ui_menu_hover = row;
        if (row == UI_ROW_OPEN) {
            ui_q_open = 0;
            ui_info_open = 0;
        } else if (row == UI_ROW_QUEUE && !ui_room_cramped()) {
            ui_q_show();            /* hovering "Queue" opens the queue panel */
            ui_info_open = 0;
                    } else if (row == UI_ROW_INFO && !ui_room_cramped()) {
            ui_info_mode = 0;
            ui_info_open = 1;       /* hovering "Media Info" opens the information panel */
            ui_q_open = 0;
        } else if (row == UI_ROW_PLAY && !ui_room_cramped()) {
            ui_info_mode = 1;       /* v91: hovering "Playback" opens its panel */
            ui_info_open = 1;
            ui_q_open = 0;
        } else {
            if (ui_q_open) {
                p = ui_q_rect(ww, wh);
                if (!ui_q_keep(&r, &p, x, y, UI_ROW_QUEUE))
                    ui_q_open = 0;
            }
            if (ui_info_open) {
                ip = ui_info_rect(ww, wh, ui_info_mode ? 1 : ui_info_collect(is));
                if (!ui_q_keep(&r, &ip, x, y, ui_info_mode ? ui_menu_pos(UI_ROW_PLAY) : UI_ROW_INFO))
                    ui_info_open = 0;
            }
        }
        ui_wake();
        if (is)
            is->force_refresh = 1;
        return ui_menu_open;        /* the popup swallows mouse movement; the idle screen doesn't */
    }
    if (ev->type == SDL_MOUSEBUTTONDOWN && ev->button.button == SDL_BUTTON_LEFT) {
        if (row >= 0) {
            ui_menu_action(is, row);
        } else if (ui_menu_open) {
            ui_menu_open = 0;       /* click outside closes the popup */
            ui_q_open = 0;
            ui_info_open = 0;
        } else {
            return 0;               /* idle screen: clicking elsewhere moves the window */
        }
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    return 0;
}

/* The mouse button was released: drop the dragged queue item. Returns 1 if there was a drag. */
static int ui_queue_release(SDL_Event *ev)
{
    SDL_Rect p;
    int ww, wh;

    if (ui_qs_drag >= 0 && ev->button.button == SDL_BUTTON_LEFT) {      /* v48: a slider was let go */
        ui_qs_drag = -1;
        SDL_CaptureMouse(SDL_FALSE);
        settings_save();
        return 1;
    }

    if (ui_q_press >= 0 && ev->button.button == SDL_BUTTON_LEFT) {      /* no drag happened: it was a click, play the item */
        int it = ui_q_press;

        ui_q_press = -1;
        SDL_CaptureMouse(SDL_FALSE);
        if (it < q_count) {
            q_forced = it;
            ui_end_current(ui_q_press_is);  /* the menu stays open, so you can keep browsing the queue */
        }
        return 1;
    }
    if (ui_q_drag < 0 || ev->button.button != SDL_BUTTON_LEFT)
        return 0;
    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    p = ui_q_rect(ww, wh);
    ui_q_drag_y = ev->button.y;
    queue_move(ui_q_drag, ui_q_drop(wh, &p));
    ui_q_drag = -1;
    SDL_CaptureMouse(SDL_FALSE);
    return 1;
}

/* Mouse wheel: scroll the queue panel. Returns 1 if the panel used it. */
static int ui_queue_wheel(SDL_Event *ev)
{
    int ww, wh;

    if (!ui_q_open || (!ui_idle && !ui_menu_open) || ui_prefs_open || !ev->wheel.y)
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
    ui_q_scroll = av_clip(ui_q_scroll - ev->wheel.y, 0, FFMAX(q_count - ui_q_visible(wh), 0));
    return 1;
}

/* The popup menu closes when the mouse has rested on it for 5 seconds, unless the mouse is on the
   Open, Queue or Media Info panel (while a panel is open, it keeps the menu open). While the queue panel
   is showing, the picture is redrawn every second so the counter keeps up. */
static void ui_menu_tick(VideoState *is)
{
    static int64_t last_second = 0;
    static int seen_gen = -1;
    int64_t second = av_gettime_relative() / 1000000;

    if (ui_menu_open && !ui_idle && av_gettime_relative() - ui_menu_anim_t0 < 600000)
        is->force_refresh = 1;                  /* the rows are still fading in */
    if (ui_flow_wants_redraw(is))
        is->force_refresh = 1;                  /* the disc turns, the bars move, the covers glide */
    if (ui_q_open && ui_q_off != 0.0)
        is->force_refresh = 1;                  /* the queue list is still gliding */
    if ((ui_q_open && (ui_chip_anim || ui_xf_anim)) || (ui_prefs_open && ui_prefs_anim))
        is->force_refresh = 1;                  /* a row is changing into its choices, or back */
    if (ui_q_open && av_gettime_relative() - ui_q_anim_t0 < 700000)
        is->force_refresh = 1;                  /* the queue rows are still fading in */
    if (ui_q_open && (ui_menu_open || ui_idle) && (second != last_second || seen_gen != q_dur_gen)) {
        last_second = second;
        seen_gen = q_dur_gen;
        is->force_refresh = 1;
    }
    if (!ui_menu_open || ui_idle || ui_prefs_open || ui_q_drag >= 0 || ui_q_open || ui_info_open || ui_ctx_open)
        return;
    if (av_gettime_relative() - ui_menu_last_move > 5000000) {
        ui_menu_open = 0;
        ui_menu_hover = -1;
        is->force_refresh = 1;
    }
}

/* While an item is dragged near the top or bottom of the queue list, the list scrolls so the item can
   go anywhere in a long queue. The further out the mouse is, the faster it scrolls.
   Returns 1 if the list scrolled. */
static int ui_q_autoscroll(void)
{
    static int64_t last = 0;
    static double acc = 0.0;
    SDL_Rect p;
    int ww, wh, top, bottom, vis, dir = 0, before, step;
    double dt, dist = 0.0, rate;
    int64_t now = av_gettime_relative();

    if (ui_q_drag < 0) {
        last = 0;
        acc = 0.0;
        return 0;
    }
    dt = last ? av_clipd((now - last) / 1000000.0, 0.0, 0.05) : 0.0;
    last = now;
    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    p = ui_q_rect(ww, wh);
    vis = ui_q_visible(wh);
    top = p.y + UI_Q_PAD + UI_Q_HEAD + UI_Q_ROW / 2;
    bottom = p.y + UI_Q_PAD + UI_Q_HEAD + vis * UI_Q_ROW - UI_Q_ROW / 2;
    if (ui_q_drag_y < top) {
        dir = -1;
        dist = (double)(top - ui_q_drag_y) / UI_Q_ROW;
    } else if (ui_q_drag_y > bottom) {
        dir = 1;
        dist = (double)(ui_q_drag_y - bottom) / UI_Q_ROW;
    }
    if (!dir) {
        acc = 0.0;
        return 0;
    }
    rate = 5.0 + 6.0 * FFMIN(dist, 4.0);        /* v47: rows a second: faster the further out the mouse is; the list glides between rows */
    if (acc * dir < 0.0)
        acc = 0.0;
    acc += dir * rate * dt;
    step = (int)acc;
    if (!step)
        return 0;
    acc -= step;
    before = ui_q_scroll;
    ui_q_scroll = av_clip(ui_q_scroll + step, 0, FFMAX(q_count - vis, 0));
    return ui_q_scroll != before;
}

/* The screen may go to sleep unless a video is actually playing: while paused, on the idle
   screen, or while only music plays, the system's sleep and screen-off settings apply again. */
static void ui_power_tick(VideoState *is)
{
    static int inhibit = -1, pending = -1;
    static int64_t asserted = 0, pending_since = 0;
    int64_t now = av_gettime_relative();
    int want = is && !is->paused && !is->ui_held && is->video_st &&
               !(is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC);

    if (ui_bg)
        return;                         /* out of sight: nothing that could make the player wait */
    if (inhibit != -1 && want != inhibit) {     /* a change has to last 1.5 s: no flapping between items (each change asks the desktop) */
        if (pending != want) {
            pending = want;
            pending_since = now;
        }
        if (now - pending_since < 1500000)
            return;
    } else {
        pending = -1;
    }
    if (want == inhibit && now - asserted < 5000000)
        return;
    if (want != inhibit)
        av_log(NULL, AV_LOG_INFO, want ? "screen kept awake (a video is playing)\n"
                                       : "screen may sleep (the system's idle settings apply)\n");
    inhibit = want;
    asserted = now;
    pending = -1;
    if (want)
        SDL_DisableScreenSaver();       /* playing a video: keep the screen on */
    else
        SDL_EnableScreenSaver();
}

/* ---- keyboard shortcuts that can be changed in settings.conf ---- */
enum { UK_PAUSE, UK_FULLSCREEN, UK_MUTE, UK_NEXT, UK_PREVIOUS, UK_SEEK_BACK, UK_SEEK_FORWARD,
       UK_VOL_UP, UK_VOL_DOWN, UK_QUIT, UK_COUNT };

static const struct { const char *name; SDL_Keycode def; } ui_key_def[UK_COUNT] = {
    { "pause", SDLK_SPACE }, { "fullscreen", SDLK_f }, { "mute", SDLK_m }, { "next", SDLK_n },
    { "previous", SDLK_p }, { "seek_back", SDLK_LEFT }, { "seek_forward", SDLK_RIGHT },
    { "volume_up", SDLK_UP }, { "volume_down", SDLK_DOWN }, { "quit", SDLK_q }
};
static SDL_Keycode ui_key_cur[UK_COUNT];    /* the key each action uses now */
static int ui_key_ready = 0;

static void ui_key_init(void)
{
    int i;

    if (ui_key_ready)
        return;
    for (i = 0; i < UK_COUNT; i++)
        ui_key_cur[i] = ui_key_def[i].def;
    ui_key_ready = 1;
}

/* A key you chose acts as the standard key of its action, and the standard key of an action you
   moved elsewhere does nothing any more. Everything else is left alone. */
static SDL_Keycode ui_key_translate(SDL_Keycode k)
{
    int i;

    ui_key_init();
    for (i = 0; i < UK_COUNT; i++)
        if (ui_key_cur[i] != ui_key_def[i].def && k == ui_key_cur[i])
            return ui_key_def[i].def;
    for (i = 0; i < UK_COUNT; i++)
        if (ui_key_cur[i] != ui_key_def[i].def && k == ui_key_def[i].def)
            return SDLK_UNKNOWN;
    return k;
}

/* A line like "key_fullscreen = g" of settings.conf. Returns 1 if it was a key line. */
static int ui_key_parse_line(const char *line)
{
    char name[40], val[64];
    SDL_Keycode k;
    size_t n;
    int i;

    if (sscanf(line, " key_%39[a-z_] = %63[^\n]", name, val) != 2)
        return 0;
    n = strlen(val);
    while (n > 0 && (val[n - 1] == ' ' || val[n - 1] == '\r' || val[n - 1] == '\t'))
        val[--n] = 0;
    k = SDL_GetKeyFromName(val);
    ui_key_init();
    for (i = 0; i < UK_COUNT; i++)
        if (!strcmp(name, ui_key_def[i].name)) {
            if (k != SDLK_UNKNOWN)
                ui_key_cur[i] = k;
            break;
        }
    return 1;
}

/* Write the key bindings into settings.conf (lines at their standard key start with a #) */
static void ui_key_save(FILE *f)
{
    int i;

    ui_key_init();
    fprintf(f, "# Keyboard shortcuts. Remove the # in front of a line and choose another key.\n");
    fprintf(f, "# Key names: letters and digits, F1 to F12, Space, Return, Tab, Left, Right, Up, Down,\n");
    fprintf(f, "# Page Up, Page Down, Home, End ... A key moved to another action stops doing what it did.\n");
    for (i = 0; i < UK_COUNT; i++)
        fprintf(f, "%skey_%s = %s\n", ui_key_cur[i] == ui_key_def[i].def ? "# " : "",
                ui_key_def[i].name, SDL_GetKeyName(ui_key_cur[i]));
    fprintf(f, "\n");
}

/* Read the key bindings. The first time after an update the file has none, so they are written
   into it, to be found and changed. */
static void ui_key_load(void)
{
    char path[1024], line[256];
    const char *home = getenv("HOME");
    FILE *f;
    int seen = 0;

    ui_key_init();
    if (!home)
        return;
    snprintf(path, sizeof(path), "%s/.config/ffplay-custom/settings.conf", home);
    f = fopen(path, "r");
    if (!f)
        return;
    while (fgets(line, sizeof(line), f)) {
        if (strstr(line, "key_pause"))
            seen = 1;
        ui_key_parse_line(line);
    }
    fclose(f);
    if (!seen)
        settings_save();
}

/* display the current picture, if any */
/* ----- the cover-flow queue: shown while audio plays -----
   Every item in the queue is a cover. The one playing is large in the middle with a spinning disc behind it; the
   others sit on both sides, smaller. Pictures are read in the background: the picture attached to an audio file,
   or a frame from near the start of a video. */
typedef struct UiCov {
    char *path;
    int state;                  /* 0 = being read, 1 = pixels ready, 2 = texture ready, 3 = no picture */
    uint8_t *px;
    int w, h;                   /* the size of the texture */
    int cw, ch;                 /* the size of the picture inside it (smaller on one side if it was a video frame) */
    int tr, tg, tb;             /* the average color of the picture, for the disc */
    SDL_Texture *tex;
    uint8_t *npx;               /* a video frame in its own shape (rounded corners), for the video tiles */
    int nw, nh;
    SDL_Texture *ntex;
} UiCov;

static UiCov *ui_cov = NULL;
static int ui_cov_n = 0, ui_cov_cap = 0;
static SDL_mutex *ui_cov_mu = NULL;
static SDL_cond *ui_cov_cv = NULL;
static int ui_cov_todo[1024];
static unsigned ui_cov_head = 0, ui_cov_tail = 0;

/* Read a picture for a file: RGBA pixels, at most 256 on the long side. NULL if there is none. */
static uint8_t *ui_cov_decode(const char *path, int *ow, int *oh, int *cw, int *ch, uint8_t **nat, int *nw, int *nh)
{
    AVFormatContext *ic = NULL;
    AVCodecContext *cc = NULL;
    AVFrame *fr = NULL;
    AVPacket *pk = NULL;
    struct SwsContext *sws = NULL;
    const AVCodec *codec;
    AVStream *st = NULL;
    uint8_t *out = NULL, *dst[4] = { NULL };
    int ls[4] = { 0 }, i, n, w, h, got = 0;
    uint8_t *sq = NULL, *tiny = NULL, *tdst[4] = { NULL };
    struct SwsContext *sws2 = NULL;
    int tls[4] = { 0 }, x, y, ox, oy;
    uint8_t *nt = NULL;

    *nat = NULL;
    *nw = *nh = 0;
    if (strstr(path, "://"))
        return NULL;
    if (avformat_open_input(&ic, path, NULL, NULL) < 0)
        return NULL;
    avformat_find_stream_info(ic, NULL);
    for (i = 0; i < (int)ic->nb_streams; i++)
        if (ic->streams[i]->disposition & AV_DISPOSITION_ATTACHED_PIC) {
            st = ic->streams[i];
            break;
        }
    for (i = 0; !st && i < (int)ic->nb_streams; i++)
        if (ic->streams[i]->codecpar->codec_type == AVMEDIA_TYPE_VIDEO)
            st = ic->streams[i];
    if (!st)
        goto end;
    codec = avcodec_find_decoder(st->codecpar->codec_id);
    cc = codec ? avcodec_alloc_context3(codec) : NULL;
    if (!cc || avcodec_parameters_to_context(cc, st->codecpar) < 0 || avcodec_open2(cc, codec, NULL) < 0)
        goto end;
    fr = av_frame_alloc();
    pk = av_packet_alloc();
    if (!fr || !pk)
        goto end;
    if (st->disposition & AV_DISPOSITION_ATTACHED_PIC) {
        if (avcodec_send_packet(cc, &st->attached_pic) >= 0) {
            avcodec_send_packet(cc, NULL);
            got = avcodec_receive_frame(cc, fr) >= 0;
        }
    } else {
        if (ic->duration > 0)
            av_seek_frame(ic, -1, ic->duration / 10, AVSEEK_FLAG_BACKWARD);     /* a frame a tenth of the way in */
        for (n = 0; !got && n < 400 && av_read_frame(ic, pk) >= 0; n++) {
            if (pk->stream_index == st->index && avcodec_send_packet(cc, pk) >= 0)
                got = avcodec_receive_frame(cc, fr) >= 0;
            av_packet_unref(pk);
        }
    }
    if (!got || fr->width <= 0 || fr->height <= 0)
        goto end;
    if (fr->width >= fr->height) {
        w = 256;
        h = FFMAX(fr->height * 256 / fr->width, 1);
    } else {
        h = 256;
        w = FFMAX(fr->width * 256 / fr->height, 1);
    }
    sws = sws_getContext(fr->width, fr->height, fr->format, w, h, AV_PIX_FMT_RGBA, SWS_BILINEAR, NULL, NULL, NULL);
    out = av_malloc((size_t)w * h * 4);
    if (!sws || !out) {
        av_freep(&out);
        goto end;
    }
    dst[0] = out;
    ls[0] = w * 4;
    sws_scale(sws, (const uint8_t *const *)fr->data, fr->linesize, 0, fr->height, dst, ls);
    *ow = w;
    *oh = h;
    *cw = w;
    *ch = h;
    if (w != h && w >= 32 && h >= 32 && !(st->disposition & AV_DISPOSITION_ATTACHED_PIC)) {
        /* a video frame: keep a copy in its own shape for the video tiles. v60: with square corners. Every tile rounds it when it is
           drawn (ui_flow_quad_round, by the Roundness setting); the corners that were baked in showed in the Stripfilm view */
        nt = av_malloc((size_t)w * h * 4);
        if (nt)
            memcpy(nt, out, (size_t)w * h * 4);
    }
    if (w != h) {       /* not square (a video frame): a square with the picture in the middle and a frosted blur around it */
        sq = av_malloc(256 * 256 * 4);
        tiny = av_malloc(16 * 16 * 4);
        sws2 = sws_getContext(fr->width, fr->height, fr->format, 16, 16, AV_PIX_FMT_RGBA, SWS_AREA, NULL, NULL, NULL);
        if (!sq || !tiny || !sws2) {
            av_freep(&out);
            goto end;
        }
        tdst[0] = tiny;
        tls[0] = 16 * 4;
        sws_scale(sws2, (const uint8_t *const *)fr->data, fr->linesize, 0, fr->height, tdst, tls);
        for (y = 0; y < 256; y++)
            for (x = 0; x < 256; x++) {
                double fx = x * 15.0 / 255.0, fy = y * 15.0 / 255.0, ax, ay;
                int x0 = (int)fx, y0 = (int)fy, x1 = FFMIN(x0 + 1, 15), y1 = FFMIN(y0 + 1, 15), k;

                ax = fx - x0;
                ay = fy - y0;
                for (k = 0; k < 4; k++) {
                    double v = (tiny[(y0 * 16 + x0) * 4 + k] * (1 - ax) + tiny[(y0 * 16 + x1) * 4 + k] * ax) * (1 - ay) +
                               (tiny[(y1 * 16 + x0) * 4 + k] * (1 - ax) + tiny[(y1 * 16 + x1) * 4 + k] * ax) * ay;

                    {
                        double bc = k == 0 ? cfg_bar_r : k == 1 ? cfg_bar_g : cfg_bar_b;     /* frosted, in your bar color */

                        sq[(y * 256 + x) * 4 + k] = (uint8_t)(k < 3 ? FFMIN((v * 0.8 + 40.0) * 0.6 + bc * 0.4, 255.0) : 255.0);
                    }
                }
            }
        ox = (256 - w) / 2;
        oy = (256 - h) / 2;
        for (y = 0; y < h; y++)
            memcpy(sq + ((oy + y) * 256 + ox) * 4, out + (size_t)y * w * 4, w * 4);
        av_freep(&out);
        out = sq;
        sq = NULL;
        *ow = 256;
        *oh = 256;
    }
    if (*ow == *oh && *ow >= 64) {      /* round the corners: the transparent corners are baked into the picture */
        int sz = *ow, rr = *ow / 11, k;

        for (y = 0; y < rr; y++)
            for (x = 0; x < rr; x++) {
                double dxx = rr - x - 0.5, dyy = rr - y - 0.5;
                double cov = av_clipd(rr - sqrt(dxx * dxx + dyy * dyy) + 0.5, 0.0, 1.0);
                int at[4] = { y * sz + x, y * sz + sz - 1 - x, (sz - 1 - y) * sz + x, (sz - 1 - y) * sz + sz - 1 - x };

                for (k = 0; k < 4; k++)
                    out[at[k] * 4 + 3] = (uint8_t)(out[at[k] * 4 + 3] * cov);
            }
    }
end:
    if (out && nt) {
        *nat = nt;
        *nw = w;
        *nh = h;
    } else {
        av_free(nt);
    }
    sws_freeContext(sws);
    sws_freeContext(sws2);
    av_free(tiny);
    av_free(sq);
    av_frame_free(&fr);
    av_packet_free(&pk);
    avcodec_free_context(&cc);
    avformat_close_input(&ic);
    return out;
}

static int ui_cov_thread(void *arg)
{
    char *p;
    uint8_t *px, *npx = NULL;
    int k, w, h, cw, ch, nw = 0, nh = 0;

    for (;;) {
        SDL_LockMutex(ui_cov_mu);
        while (ui_cov_head >= ui_cov_tail)
            SDL_CondWait(ui_cov_cv, ui_cov_mu);
        k = ui_cov_todo[ui_cov_head++ % 1024];
        p = av_strdup(ui_cov[k].path);
        SDL_UnlockMutex(ui_cov_mu);

        w = h = cw = ch = 0;
        npx = NULL;
        px = p ? ui_cov_decode(p, &w, &h, &cw, &ch, &npx, &nw, &nh) : NULL;
        av_free(p);

        SDL_LockMutex(ui_cov_mu);
        ui_cov[k].px = px;
        ui_cov[k].w = w;
        ui_cov[k].h = h;
        ui_cov[k].cw = cw;
        ui_cov[k].ch = ch;
        ui_cov[k].npx = npx;
        ui_cov[k].nw = nw;
        ui_cov[k].nh = nh;
        ui_cov[k].state = px ? 1 : 3;
        SDL_UnlockMutex(ui_cov_mu);
        SDL_Delay(6);                           /* v60: the queue is read ahead of time: leave the processor to the video */
    }
    return 0;
}

/* The picture of a file as a texture, or NULL while it is still being read (or if there is none) */
static SDL_Texture *ui_cov_get(const char *path, int *w, int *h)
{
    SDL_Texture *t = NULL;
    UiCov *grown, *c;
    SDL_Thread *th;
    int i, found = -1;

    if (!path)
        return NULL;
    if (!ui_cov_mu) {
        ui_cov_mu = SDL_CreateMutex();
        ui_cov_cv = SDL_CreateCond();
        if (!ui_cov_mu || !ui_cov_cv)
            return NULL;
        th = SDL_CreateThread(ui_cov_thread, "cover", NULL);
        if (th)
            SDL_DetachThread(th);
    }
    SDL_LockMutex(ui_cov_mu);
    for (i = 0; i < ui_cov_n; i++)
        if (!strcmp(ui_cov[i].path, path)) {
            found = i;
            break;
        }
    if (found < 0 && ui_cov_n < 1000) {
        if (ui_cov_n >= ui_cov_cap) {
            grown = av_realloc_array(ui_cov, FFMAX(ui_cov_cap * 2, 64), sizeof(*ui_cov));
            if (grown) {
                ui_cov = grown;
                ui_cov_cap = FFMAX(ui_cov_cap * 2, 64);
            }
        }
        if (ui_cov_n < ui_cov_cap) {
            c = &ui_cov[ui_cov_n];
            memset(c, 0, sizeof(*c));
            c->path = av_strdup(path);
            if (c->path) {
                found = ui_cov_n++;
                ui_cov_todo[ui_cov_tail++ % 1024] = found;
                SDL_CondSignal(ui_cov_cv);
            }
        }
    }
    if (found >= 0) {
        c = &ui_cov[found];
        if (c->state == 1) {                    /* the pixels are ready: make the texture here, in the drawing thread */
            c->tex = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_RGBA32, SDL_TEXTUREACCESS_STATIC, c->w, c->h);
            if (c->tex) {
                SDL_UpdateTexture(c->tex, NULL, c->px, c->w * 4);
                SDL_SetTextureBlendMode(c->tex, SDL_BLENDMODE_BLEND);
            }
            {                                   /* the average color (the see-through corners are skipped) */
                long sr = 0, sg = 0, sb = 0, cnt = 0;
                int q;

                for (q = 0; q < c->w * c->h; q += 3) {
                    const uint8_t *p = c->px + q * 4;

                    if (p[3] > 200) {
                        sr += p[0];
                        sg += p[1];
                        sb += p[2];
                        cnt++;
                    }
                }
                c->tr = cnt ? (int)(sr / cnt) : 40;
                c->tg = cnt ? (int)(sg / cnt) : 40;
                c->tb = cnt ? (int)(sb / cnt) : 40;
            }
            av_freep(&c->px);
            if (c->npx) {                       /* the video frame in its own shape */
                c->ntex = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_RGBA32, SDL_TEXTUREACCESS_STATIC, c->nw, c->nh);
                if (c->ntex) {
                    SDL_UpdateTexture(c->ntex, NULL, c->npx, c->nw * 4);
                    SDL_SetTextureBlendMode(c->ntex, SDL_BLENDMODE_BLEND);
                }
                av_freep(&c->npx);
            }
            c->state = c->tex ? 2 : 3;
        }
        if (c->state == 2) {
            t = c->tex;
            *w = c->cw;
            *h = c->ch;
        }
    }
    SDL_UnlockMutex(ui_cov_mu);
    return t;
}

/* The picture of a file, if it is ready, and the color for its disc: its average color, a bit richer, and not too dark
   or too light. Without a picture the color comes from your bar color. */
static SDL_Texture *ui_cov_tone(const char *path, SDL_Color *dc)
{
    SDL_Texture *t = NULL;
    double h, s, v;
    int i, r = cfg_bar_r / 2, g = cfg_bar_g / 2, b = cfg_bar_b / 2;

    dc->a = 255;
    if (path && ui_cov_mu) {
        SDL_LockMutex(ui_cov_mu);
        for (i = 0; i < ui_cov_n; i++)
            if (!strcmp(ui_cov[i].path, path)) {
                if (ui_cov[i].state == 2) {
                    t = ui_cov[i].tex;
                    r = ui_cov[i].tr;
                    g = ui_cov[i].tg;
                    b = ui_cov[i].tb;
                }
                break;
            }
        SDL_UnlockMutex(ui_cov_mu);
        if (t) {
            ui_rgb2hsv(r, g, b, &h, &s, &v);
            ui_hsv2rgb(h, FFMIN(s * 1.3, 0.85), av_clipd(v * 1.1, 0.40, 0.78), dc);
            return t;
        }
    }
    dc->r = (Uint8)r;
    dc->g = (Uint8)g;
    dc->b = (Uint8)b;
    return NULL;
}

/* A filled slice of a circle (a pie) in one color */
static void ui_fan(double cx, double cy, double r, double a0, double a1, int seg, int cr, int cg, int cb, int ca)
{
    SDL_Vertex v[50];
    int idx[48 * 3], k;
    SDL_Color c;

    seg = av_clip(seg, 1, 48);
    c.r = (Uint8)cr;
    c.g = (Uint8)cg;
    c.b = (Uint8)cb;
    c.a = (Uint8)av_clip(ca, 0, 255);
    v[0].position.x = (float)cx;
    v[0].position.y = (float)cy;
    v[0].color = c;
    v[0].tex_coord.x = 0;
    v[0].tex_coord.y = 0;
    for (k = 0; k <= seg; k++) {
        double a = a0 + (a1 - a0) * k / seg;

        v[k + 1].position.x = (float)(cx + r * cos(a));
        v[k + 1].position.y = (float)(cy + r * sin(a));
        v[k + 1].color = c;
        v[k + 1].tex_coord.x = 0;
        v[k + 1].tex_coord.y = 0;
    }
    for (k = 0; k < seg; k++) {
        idx[k * 3] = 0;
        idx[k * 3 + 1] = k + 1;
        idx[k * 3 + 2] = k + 2;
    }
    SDL_RenderGeometry(renderer, NULL, v, seg + 2, idx, seg * 3);
}

/* The spinning disc: solid, in a color from the cover, with a few grooves, light turning across it, and a big label that
   is a round piece of the cover turning with the disc (pic is NULL while the cover is not ready) */
static void ui_flow_disc(double cx, double cy, double r, double ang, int a, SDL_Texture *pic, SDL_Color base)
{
    const double two_pi = 6.28318531, pi = 3.14159265, lab = 0.74;      /* the label is nearly all of the disc */
    double k, f;
    int i;

    ui_fan(cx, cy, r, 0, two_pi, 48, base.r, base.g, base.b, a);                /* the solid disc */
    for (k = 0.95, i = 0; k > lab + 0.03; k -= 0.05, i++) {                     /* grooves in the band around the label */
        f = i % 2 ? 0.84 : 1.08;
        ui_fan(cx, cy, r * k, 0, two_pi, 48, FFMIN((int)(base.r * f), 255), FFMIN((int)(base.g * f), 255),
               FFMIN((int)(base.b * f), 255), a);
    }
    ui_fan(cx, cy, r * 0.97, ang, ang + 0.55, 8, 255, 255, 255, a * 40 / 255);  /* light turning across the grooves */
    ui_fan(cx, cy, r * 0.97, ang + pi, ang + pi + 0.55, 8, 255, 255, 255, a * 40 / 255);
    ui_fan(cx, cy, r * (lab + 0.025), 0, two_pi, 40, base.r * 6 / 10, base.g * 6 / 10, base.b * 6 / 10, a);   /* rim of the label */
    if (pic) {                                  /* the label: a piece of the cover, turning with the disc */
        SDL_Vertex v[34];
        int idx[32 * 3];
        SDL_Color w;

        w.r = 255;
        w.g = 255;
        w.b = 255;
        w.a = (Uint8)av_clip(a, 0, 255);
        SDL_SetTextureAlphaMod(pic, 255);
        SDL_SetTextureColorMod(pic, 255, 255, 255);
        v[0].position.x = (float)cx;
        v[0].position.y = (float)cy;
        v[0].color = w;
        v[0].tex_coord.x = 0.5f;
        v[0].tex_coord.y = 0.5f;
        for (i = 0; i <= 32; i++) {
            double an = i * two_pi / 32;

            v[i + 1].position.x = (float)(cx + r * lab * cos(an));
            v[i + 1].position.y = (float)(cy + r * lab * sin(an));
            v[i + 1].color = w;
            v[i + 1].tex_coord.x = (float)(0.5 + 0.34 * cos(an - ang));
            v[i + 1].tex_coord.y = (float)(0.5 + 0.34 * sin(an - ang));
        }
        for (i = 0; i < 32; i++) {
            idx[i * 3] = 0;
            idx[i * 3 + 1] = i + 1;
            idx[i * 3 + 2] = i + 2;
        }
        SDL_RenderGeometry(renderer, pic, v, 34, idx, 32 * 3);
    } else {
        ui_fan(cx, cy, r * lab, 0, two_pi, 40, cfg_bar_r, cfg_bar_g, cfg_bar_b, a);
    }
}

static int ui_flow_target = -1;         /* the item the row is gliding to (the playing one, or one swiped to) */
static int ui_flow_last_q = -2;
static double ui_flow_pos = 0.0;        /* the item in the middle of the row, between two items while it glides */
static int64_t ui_flow_touch = 0;       /* when the row was last swiped */
static double ui_flow_free = 0.0;       /* v67: miniplayer: where the fingers have taken the row (between two items) */
static int ui_flow_free_on = 0, ui_flow_free_q = -1;
static int64_t ui_flow_free_t = 0;
static int ui_flow_sd = 0;              /* v70: miniplayer: a finger or the mouse is dragging the row sideways */
static double ui_flow_sd_x = 0.0, ui_flow_sd_f = 0.0, ui_flow_B = 0.0;
static int64_t ui_flow_t = 0;
static double ui_flow_ang = 0.0;        /* how far the disc has turned */
static int ui_flow_moving = 0;
static int ui_flow_n = 0;
static int ui_flow_press = -1;          /* the cover the mouse went down on (-1 = none) */
static int ui_flow_dragging = 0;        /* 1 once the mouse has moved far enough to drag it */
static int ui_flow_px = 0, ui_flow_py = 0;      /* where the mouse went down */
static int ui_flow_mx = 0, ui_flow_my = 0;      /* where the mouse is, while dragging */
static int ui_flow_drop = -1;           /* where the dragged item lands in the queue if dropped now */
static int64_t ui_flow_edge_at = 0;     /* when the row last stepped because the mouse was at an edge */
static struct {
    SDL_Rect r;
    int idx;
} ui_flow_hit[16];                      /* the covers drawn last time, far to near, for clicks */

/* Is the queue view showing? Audio, or audio with a cover; a video file plays full screen instead. */
static int ui_vflow = 0;                /* 1 = the queue view is shown over videos too (key L) */
static int ui_flow_vmode = 0;           /* 1 while the queue view is drawn over a video: own-shape tiles, no disc */
static double ui_flow_gap = 1.0;        /* v70: 0 to 1: how much room the row leaves for the disc (only where the playing item is in focus) */

/* The picture of a video file in its own shape (rounded corners), or NULL if it is not a video or is still being read */
static SDL_Texture *ui_cov_native(const char *path, int *w, int *h)
{
    SDL_Texture *t = NULL;
    int i;

    if (!path || !ui_cov_mu)
        return NULL;
    {
        int cw, ch;

        ui_cov_get(path, &cw, &ch);             /* also starts the reading and makes the textures, so there is no square flash first */
    }
    SDL_LockMutex(ui_cov_mu);
    for (i = 0; i < ui_cov_n; i++)
        if (!strcmp(ui_cov[i].path, path)) {
            if (ui_cov[i].state == 2 && ui_cov[i].ntex) {
                t = ui_cov[i].ntex;
                *w = ui_cov[i].nw;
                *h = ui_cov[i].nh;
            }
            break;
        }
    SDL_UnlockMutex(ui_cov_mu);
    return t;
}

/* Width divided by height of a video's picture, or 0 if it is not known (yet) */
static double ui_cov_aspect(const char *path)
{
    int w = 0, h = 0;

    return ui_cov_native(path, &w, &h) && h > 0 ? (double)w / h : 0.0;
}

/* v60: the pictures of the queue are read as soon as the queue is filled (the ones nearest to the playing item first), so the tiles
   of the Stripfilm view already have their thumbnails when it opens, and are not first asked for then. A few at a time. */
static void ui_cov_warm(void)
{
    static int last_n = -1, last_pos = -2, cursor = 0;
    int done = 0, lim;

    if (q_count <= 0 || q_pos < 0 || q_pos >= q_count)
        return;
    if (q_count != last_n || q_pos != last_pos) {       /* the queue or the playing item changed: a new round, from the playing item outwards */
        last_n = q_count;
        last_pos = q_pos;
        cursor = 0;
    }
    lim = 2 * FFMIN(q_count, 300) + 2;                  /* a long queue: the 300 nearest ones, the rest are read when they are shown */
    while (cursor < lim && done < 6) {
        int k = cursor++, off = (k + 1) / 2, i = (k & 1) ? q_pos + off : q_pos - off, w = 0, h = 0;

        if (i < 0 || i >= q_count || !q_items[i])
            continue;
        ui_cov_get(q_items[i], &w, &h);
        done++;
    }
}

/* Is the queue view showing over a video (key L)? It also shows while the video shrinks into its tile or grows back. */
static int ui_flow_video(VideoState *is)
{
    return is && (ui_vflow || ui_vflow_p > 0.002) && is->video_st && !(is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC) &&
           q_count > 0 && q_pos >= 0 && q_pos < q_count;
}

static void toggle_full_screen(VideoState *is);

/* The queue view over a video: on or off, with the same start every time */
static int ui_vflow_auto = 0;           /* 1 = a pause opened the queue view, so playing again closes it */

static void ui_vflow_set(VideoState *is, int on)
{
    if (!!ui_vflow == !!on)
        return;
    if (on && ui_too_small())
        return;                                 /* v41: no room in a small miniplayer */
    ui_vflow = on;
    ui_sf_mode = 0;                     /* v57: a view opened another way is the tiles of all */
    ui_sf_lift_px = 0;
    if (on && ui_vflow_p < 0.02)
        ui_lv_t = 0;                    /* v60: it opens straight into its layout */
    ui_vflow_t = 0;
    ui_bd_key[0] = 0;                   /* the backdrop takes its colors from the picture of this moment */
    ui_flow_pos = ui_flow_target = q_pos;       /* the row starts at the playing video, no gliding in */
    ui_flow_last_q = q_pos;
    ui_flow_touch = 0;
    is->force_refresh = 1;
}

/* A tap on the tile of the video that plays: it opens full screen and plays (1 = the window goes full screen, 0 = it only fills the window) */
static int ui_tile_fs_pending = 0;      /* the window goes full screen once the video has grown back */
#define UI_TILE_TAP_FULLSCREEN 0

static void ui_tile_open(VideoState *is)
{
    if (is->paused)
        toggle_pause(is);
    ui_vflow_auto = 0;
    ui_vflow_set(is, 0);
#if UI_TILE_TAP_FULLSCREEN
    if (!is_full_screen)
        ui_tile_fs_pending = 1;         /* not at the same time as the video grows: that made it stutter */
#endif
}

static int ui_flow_on(VideoState *is)
{
    return (is && is->audio_st && q_count > 0 && q_pos >= 0 && q_pos < q_count &&
            (!is->video_st || (is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC))) || ui_flow_video(is);
}

static int ui_flow_wants_redraw(VideoState *is)
{
    return ui_flow_on(is) && (!is->paused || ui_flow_moving || ui_flow_dragging || ui_tp_on || (ui_tv_moving && ui_tv_on(is)));
}

/* How far from the middle the cover at distance d sits (in widths of the middle cover). Far covers overlap a little. */
static double ui_flow_off(double B, double d)
{
    double dc = av_clipd(d, -1.0, 1.0);

    return B * ((ui_flow_vmode ? 0.74 : 0.86) * dc + 0.42 * (d - dc)) + (d > 0 && !ui_flow_vmode ? B * 0.40 * FFMIN(d, 1.0) * ui_flow_gap : 0.0);    /* the right side leaves room for the disc (not for videos) */
}

/* The icon for a file with no picture, like the file manager's: a light page with an orange music note */
static void av_unused ui_flow_note(const SDL_Rect *t, int al, int md)
{
    const double two_pi = 6.28318531;
    double u = t->w / 100.0;
    SDL_Rect r;
    SDL_Vertex v[4];
    int idx[6] = { 0, 1, 2, 1, 3, 2 }, k;
    int cr = 233 * md / 255, cg = 104 * md / 255, cb = 36 * md / 255, rad = t->w / 11;
    static const double bx[4] = { 43, 77, 43, 77 }, by[4] = { 28, 20, 37, 29 };

    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 110 * al / 255);                     /* frosted glass: a light haze, */
    ui_rr_fill(t, rad);
    SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 110 * al / 255);   /* tinted with your bar color */
    ui_rr_fill(t, rad);
    ui_fan(t->x + 36 * u, t->y + 70 * u, 9 * u, 0, two_pi, 24, cr, cg, cb, al);
    ui_fan(t->x + 66 * u, t->y + 64 * u, 9 * u, 0, two_pi, 24, cr, cg, cb, al);
    SDL_SetRenderDrawColor(renderer, cr, cg, cb, al);
    r.w = FFMAX((int)(3.6 * u), 2);
    r.x = t->x + (int)(43 * u);
    r.y = t->y + (int)(30 * u);
    r.h = (int)(40 * u);
    SDL_RenderFillRect(renderer, &r);
    r.x = t->x + (int)(73 * u);
    r.y = t->y + (int)(23 * u);
    r.h = (int)(41 * u);
    SDL_RenderFillRect(renderer, &r);
    for (k = 0; k < 4; k++) {                   /* the beam joining the two stems */
        v[k].position.x = (float)(t->x + bx[k] * u);
        v[k].position.y = (float)(t->y + by[k] * u);
        v[k].color.r = (Uint8)cr;
        v[k].color.g = (Uint8)cg;
        v[k].color.b = (Uint8)cb;
        v[k].color.a = (Uint8)al;
        v[k].tex_coord.x = 0;
        v[k].tex_coord.y = 0;
    }
    SDL_RenderGeometry(renderer, NULL, v, 4, idx, 6);
}

/* One cover in the row: its picture (the bars of a video thumbnail frosted in your bar color) or the file icon */
/* The file icon as a picture, made once: a frosted tile in your bar color with an orange music note, rounded corners.
   Remade if the bar color changes. */
static SDL_Texture *ui_flow_icon(void)
{
    enum { S = 256 };
    static SDL_Texture *tex = NULL;
    static int key = -1;
    static const double qx[4] = { 43, 77, 77, 43 }, qy[4] = { 28, 20, 29, 37 };     /* the beam, clockwise */
    int k = ((cfg_bar_r << 16) | (cfg_bar_g << 8) | cfg_bar_b) | (av_clip(cfg_round, 0, 100) << 24), x, y, e;   /* v47: remade when the roundness changes */
    double u = S / 100.0, rr = S / 11.0 * ui_round_k(), a1 = 0.43, a2 = 0.43, A, C[3], tint[3];
    uint8_t *px;

    if (tex && key == k)
        return tex;
    px = av_malloc((size_t)S * S * 4);
    if (!px)
        return tex;
    tint[0] = cfg_bar_r;
    tint[1] = cfg_bar_g;
    tint[2] = cfg_bar_b;
    A = a2 + a1 * (1.0 - a2);                   /* a haze of white, then your bar color, over nothing */
    for (e = 0; e < 3; e++)
        C[e] = (tint[e] * a2 + 255.0 * a1 * (1.0 - a2)) / A;
    for (y = 0; y < S; y++)
        for (x = 0; x < S; x++) {
            double fx = x + 0.5, fy = y + 0.5, nc, c, af, corner = 1.0, mn, d;
            double ox = 233, og = 104, ob = 36;
            uint8_t *p = px + ((size_t)y * S + x) * 4;

            nc = av_clipd(9 * u - hypot(fx - 36 * u, fy - 70 * u) + 0.5, 0.0, 1.0);          /* the two note heads */
            c = av_clipd(9 * u - hypot(fx - 66 * u, fy - 64 * u) + 0.5, 0.0, 1.0);
            nc = FFMAX(nc, c);
            mn = FFMIN(FFMIN(fx - 43 * u, 46.6 * u - fx), FFMIN(fy - 30 * u, 70 * u - fy));  /* the two stems */
            nc = FFMAX(nc, av_clipd(mn + 0.5, 0.0, 1.0));
            mn = FFMIN(FFMIN(fx - 73 * u, 76.6 * u - fx), FFMIN(fy - 23 * u, 64 * u - fy));
            nc = FFMAX(nc, av_clipd(mn + 0.5, 0.0, 1.0));
            mn = 1e9;                                   /* the beam joining the stems */
            for (e = 0; e < 4; e++) {
                double px0 = qx[e] * u, py0 = qy[e] * u, px1 = qx[(e + 1) % 4] * u, py1 = qy[(e + 1) % 4] * u;

                d = -((fx - px0) * (py1 - py0) - (fy - py0) * (px1 - px0)) / hypot(px1 - px0, py1 - py0);
                mn = FFMIN(mn, d);
            }
            nc = FFMAX(nc, av_clipd(mn + 0.5, 0.0, 1.0));
            af = nc + A * (1.0 - nc);
            p[0] = (uint8_t)((ox * nc + C[0] * A * (1.0 - nc)) / af);
            p[1] = (uint8_t)((og * nc + C[1] * A * (1.0 - nc)) / af);
            p[2] = (uint8_t)((ob * nc + C[2] * A * (1.0 - nc)) / af);
            if ((x < rr || x >= S - rr) && (y < rr || y >= S - rr)) {                   /* the rounded corners */
                double kx = x < rr ? rr : S - rr, ky = y < rr ? rr : S - rr;

                corner = av_clipd(rr - hypot(fx - kx, fy - ky) + 0.5, 0.0, 1.0);
            }
            p[3] = (uint8_t)(255.0 * af * corner);
        }
    if (tex)
        SDL_DestroyTexture(tex);
    tex = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_RGBA32, SDL_TEXTUREACCESS_STATIC, S, S);
    if (tex) {
        SDL_UpdateTexture(tex, NULL, px, S * 4);
        SDL_SetTextureBlendMode(tex, SDL_BLENDMODE_BLEND);
        key = k;
    }
    av_free(px);
    return tex;
}

/* A picture drawn as a slightly turned card: the edge nearest the middle of the row is shorter (tilt is -1 for the covers
   on the left, +1 on the right, 0 in the middle, and every value between while the row glides) */
/* SDL draws a slanted edge with no smoothing, so it shows steps. A thin fringe along the top and the bottom edge fades out
   over about a pixel and smooths them. v = the vertices of the tile: n + 1 columns, the top one at 2k, the bottom one at 2k + 1. */
static void ui_quad_fringe(SDL_Texture *tex, const SDL_Vertex *v, int n)
{
    enum { MAXN = 48 };
    SDL_Vertex f[(MAXN + 1) * 4 + 8];
    int idx[MAXN * 12 + 12], k, a, b, ni, side;

    if (n > MAXN || v[0].color.a <= 40)         /* the faint shadows do not need it */
        return;
    for (k = 0; k <= n; k++) {                  /* the outline, half a pixel inside, fading to nothing a pixel outside it (along its normal) */
        int k0 = k ? k - 1 : 0, k1 = k < n ? k + 1 : n;

        for (side = 0; side < 2; side++) {      /* 0 = the top chain, 1 = the bottom chain */
            const SDL_Vertex *p = &v[k * 2 + side], *p0 = &v[k0 * 2 + side], *p1 = &v[k1 * 2 + side];
            double tx = p1->position.x - p0->position.x, ty = p1->position.y - p0->position.y;
            double len = sqrt(tx * tx + ty * ty), nx, ny;

            if (len < 1e-6) {
                nx = 0.0;
                ny = side ? 1.0 : -1.0;
            } else {
                nx = side ? -ty / len : ty / len;
                ny = side ? tx / len : -tx / len;
            }
            f[k * 4 + side * 2] = *p;
            f[k * 4 + side * 2].position.x -= (float)(0.5 * nx);
            f[k * 4 + side * 2].position.y -= (float)(0.5 * ny);
            f[k * 4 + side * 2 + 1] = *p;
            f[k * 4 + side * 2 + 1].position.x += (float)(1.0 * nx);
            f[k * 4 + side * 2 + 1].position.y += (float)(1.0 * ny);
            f[k * 4 + side * 2 + 1].color.a = 0;
        }
    }
    ni = 0;
    for (k = 0; k < n; k++) {
        a = k * 4;
        b = (k + 1) * 4;
        idx[ni++] = a;      idx[ni++] = a + 1;  idx[ni++] = b;
        idx[ni++] = a + 1;  idx[ni++] = b + 1;  idx[ni++] = b;
        idx[ni++] = a + 2;  idx[ni++] = a + 3;  idx[ni++] = b + 2;
        idx[ni++] = a + 3;  idx[ni++] = b + 3;  idx[ni++] = b + 2;
    }
    for (side = 0; side < 2; side++) {          /* the left and the right side */
        int base = (n + 1) * 4 + side * 4, col = side ? n : 0;
        float dx = side ? 1.0f : -1.0f;

        f[base] = v[col * 2];                   /* the top corner, half a pixel inside */
        f[base].position.x -= 0.5f * dx;
        f[base + 1] = v[col * 2];               /* ...and a pixel outside */
        f[base + 1].position.x += 1.0f * dx;
        f[base + 1].color.a = 0;
        f[base + 2] = v[col * 2 + 1];
        f[base + 2].position.x -= 0.5f * dx;
        f[base + 3] = v[col * 2 + 1];
        f[base + 3].position.x += 1.0f * dx;
        f[base + 3].color.a = 0;
        idx[ni++] = base;      idx[ni++] = base + 1;  idx[ni++] = base + 2;
        idx[ni++] = base + 1;  idx[ni++] = base + 3;  idx[ni++] = base + 2;
    }
    SDL_RenderGeometry(renderer, tex, f, (n + 1) * 4 + 8, idx, ni);
}

static void ui_flow_quad(SDL_Texture *tex, const SDL_Rect *t, int al, int md, double tilt)
{
    enum { NS = 16 };
    SDL_Vertex v[(NS + 1) * 2];
    int idx[NS * 6], k;
    double cyt = t->y + t->h / 2.0, kin = 1.0 - 0.16 * fabs(tilt);
    SDL_Color c;

    c.r = (Uint8)md;
    c.g = (Uint8)md;
    c.b = (Uint8)md;
    c.a = (Uint8)av_clip(al, 0, 255);
    for (k = 0; k <= NS; k++) {
        double u = (double)k / NS;              /* 0 at the left edge, 1 at the right */
        double f = tilt < 0 ? 1.0 - (1.0 - kin) * u : tilt > 0 ? kin + (1.0 - kin) * u : 1.0;
        double hh = t->h * f / 2.0;

        v[k * 2].position.x = (float)(t->x + t->w * u);
        v[k * 2].position.y = (float)(cyt - hh);
        v[k * 2].color = c;
        v[k * 2].tex_coord.x = (float)u;
        v[k * 2].tex_coord.y = 0.0f;
        v[k * 2 + 1].position.x = (float)(t->x + t->w * u);
        v[k * 2 + 1].position.y = (float)(cyt + hh);
        v[k * 2 + 1].color = c;
        v[k * 2 + 1].tex_coord.x = (float)u;
        v[k * 2 + 1].tex_coord.y = 1.0f;
    }
    for (k = 0; k < NS; k++) {
        idx[k * 6] = k * 2;
        idx[k * 6 + 1] = k * 2 + 1;
        idx[k * 6 + 2] = k * 2 + 2;
        idx[k * 6 + 3] = k * 2 + 1;
        idx[k * 6 + 4] = k * 2 + 3;
        idx[k * 6 + 5] = k * 2 + 2;
    }
    SDL_RenderGeometry(renderer, tex, v, (NS + 1) * 2, idx, NS * 6);
    ui_quad_fringe(tex, v, NS);
}

static void ui_flow_quad_round(SDL_Texture *tex, const SDL_Rect *t, int al, int md, double tilt, int rr);
static void ui_flow_quad_rpx(SDL_Texture *tex, const SDL_Rect *t, int al, int md, double tilt, int rr);
static void ui_tile_shadow(SDL_Texture *tex, const SDL_Rect *t, int al, double tilt, int rr);

static void ui_flow_tile(int idx, const SDL_Rect *tile, int al, int md, double tilt)
{
    SDL_Texture *tex;
    SDL_Rect sh;
    int cw = 0, ch = 0, k, vid;

    tex = ui_cov_native(q_items[idx], &cw, &ch);        /* a video keeps its own shape, whatever is playing */
    vid = tex != NULL;
    if (!tex)
        tex = ui_cov_get(q_items[idx], &cw, &ch);
    if (tex && vid) {                           /* v47: the shadow of a rounded tile is rounded too */
        ui_tile_shadow(tex, tile, al, tilt, FFMIN(tile->w, tile->h) / 11);
    } else if (tex) {                           /* a soft shadow in the card's own shape: the picture again, black and bigger */
        for (k = ui_shadows_on ? 3 : 0; k >= 1; k--) {
            sh.x = tile->x - k * 4;
            sh.y = tile->y - k * 4 + 7;
            sh.w = tile->w + k * 8;
            sh.h = tile->h + k * 8;
            ui_flow_quad(tex, &sh, al * 16 / 255, 0, tilt);
        }
    } else {
        tex = ui_flow_icon();                   /* no picture (yet): the file icon */
    }
    if (tex && vid)                             /* the tiles of videos have the rounded corners of the playing one */
        ui_flow_quad_round(tex, tile, al, md, tilt, FFMIN(tile->w, tile->h) / 11);
    else if (tex)
        ui_flow_quad(tex, tile, al, md, tilt);
}

/* The size of the picture of item i fitted into a sw x sh slot: a video keeps its own shape (the playing one: the shape of the
   screen it is on), covers and files with no picture fill the slot */
static void ui_flow_fit(int i, int sw, int sh, int *nw, int *nh)
{
    double asp = (i == q_pos && ui_flow_vmode && ui_live_ok && ui_live_rect.h > 0)
                 ? (double)ui_live_rect.w / ui_live_rect.h : ui_cov_aspect(q_items[i]);

    *nw = sw;
    *nh = sh;
    if (asp > 0.0) {
        *nw = asp >= 1.0 ? sw : (int)(sh * asp);
        *nh = asp >= 1.0 ? (int)(sw / asp) : sh;
    }
}

/* The slot a tile sits in. While a video plays the slots are big; a song tile keeps the smaller size it has in a row of songs */
static double ui_flow_slot(int i, double B, double W, double H)
{
    double small = FFMIN(W * 0.30, H * 0.44);

    if (ui_flow_vmode && i != q_pos && ui_cov_aspect(q_items[i]) <= 0.0 && small < B)
        return small;
    return B;
}

/* Like ui_flow_quad, but with rounded corners (radius rr): the columns are crowded near the left and right edges, where the
   corners are, and each column's top and bottom are moved in by how far the corner cuts in there */
static void ui_flow_quad_rpx(SDL_Texture *tex, const SDL_Rect *t, int al, int md, double tilt, int rr)
{
    enum { NA = 14, NSTR = 4, NC = NA * 2 + NSTR };     /* columns: the left corner, the straight part, the right corner */
    SDL_Vertex v[(NC + 1) * 2];
    int idx[NC * 6], k;
    double cyt = t->y + t->h / 2.0, kin = 1.0 - 0.16 * fabs(tilt);
    SDL_Color c;

    rr = av_clip(rr, 0, FFMIN(t->w, t->h) / 2);       /* v47: the radius is in pixels here; ui_flow_quad_round applies the roundness */
    c.r = (Uint8)md;
    c.g = (Uint8)md;
    c.b = (Uint8)md;
    c.a = (Uint8)av_clip(al, 0, 255);
    for (k = 0; k <= NC; k++) {
        double x, dx, inset = 0.0, u, f, hh;

        if (k <= NA) {                          /* the left corner: even steps along the arc */
            double th = 1.57079632679 * k / NA;

            x = rr * (1.0 - cos(th));
            inset = rr * (1.0 - sin(th));
        } else if (k <= NA + NSTR) {            /* the straight part */
            x = rr + (t->w - 2.0 * rr) * (k - NA) / NSTR;
        } else {                                /* the right corner */
            double th = 1.57079632679 * (k - NA - NSTR) / NA;

            x = t->w - rr + rr * sin(th);
            inset = rr * (1.0 - cos(th));
        }
        dx = 0.0;
        (void)dx;
        u = x / FFMAX(t->w, 1);
        f = tilt < 0 ? 1.0 - (1.0 - kin) * u : tilt > 0 ? kin + (1.0 - kin) * u : 1.0;      /* the same tilt as the covers */
        hh = (t->h / 2.0 - inset) * f;
        v[k * 2].position.x = (float)(t->x + x);
        v[k * 2].position.y = (float)(cyt - hh);
        v[k * 2].color = c;
        v[k * 2].tex_coord.x = (float)u;
        v[k * 2].tex_coord.y = (float)(inset / FFMAX(t->h, 1));
        v[k * 2 + 1].position.x = (float)(t->x + x);
        v[k * 2 + 1].position.y = (float)(cyt + hh);
        v[k * 2 + 1].color = c;
        v[k * 2 + 1].tex_coord.x = (float)u;
        v[k * 2 + 1].tex_coord.y = (float)(1.0 - inset / FFMAX(t->h, 1));
    }
    for (k = 0; k < NC; k++) {
        idx[k * 6] = k * 2;
        idx[k * 6 + 1] = k * 2 + 1;
        idx[k * 6 + 2] = k * 2 + 2;
        idx[k * 6 + 3] = k * 2 + 1;
        idx[k * 6 + 4] = k * 2 + 3;
        idx[k * 6 + 5] = k * 2 + 2;
    }
    SDL_RenderGeometry(renderer, tex, v, (NC + 1) * 2, idx, NC * 6);
    ui_quad_fringe(tex, v, NC);
}

/* Like ui_flow_quad_rpx, with the radius the tile would have at 100% roundness (the setting is applied here) */
static void ui_flow_quad_round(SDL_Texture *tex, const SDL_Rect *t, int al, int md, double tilt, int rr)
{
    ui_flow_quad_rpx(tex, t, al, md, tilt, (int)(av_clip(rr, 0, FFMIN(t->w, t->h) / 2) * ui_round_k() + 0.5));      /* v46 */
}

/* v47: the soft shadow of a tile has the tile's rounded corners (it was a plain rectangle that showed past them) */
static void ui_tile_shadow(SDL_Texture *tex, const SDL_Rect *t, int al, double tilt, int rr)
{
    SDL_Rect sh;
    int k, base = (int)(av_clip(rr, 0, FFMIN(t->w, t->h) / 2) * ui_round_k() + 0.5);

    for (k = ui_shadows_on ? 3 : 0; k >= 1; k--) {
        sh.x = t->x - k * 4;
        sh.y = t->y - k * 4 + 7;
        sh.w = t->w + k * 8;
        sh.h = t->h + k * 8;
        ui_flow_quad_rpx(tex, &sh, al * 16 / 255, 0, tilt, base > 0 ? base + k * 4 : 0);   /* square stays square */
    }
}

/* While the queue view is over a video: remember where the video is drawn full screen, and copy the frame that is on screen
   into a picture of its own (ui_live_tex), so its tile can show it, rounded, while it plays. Called from video_image_display,
   where the colors of the frame are already set up. */
static void ui_live_grab(VideoState *is, const SDL_Rect *rect, int flip)
{
    SDL_Texture *prev;
    int w, h;

    ui_live_ok = 0;
    if (!ui_flow_video(is) || !is->vid_texture || rect->w < 16 || rect->h < 16)
        return;
    ui_live_rect = *rect;
    w = FFMIN(rect->w, 1920);
    h = (int)((double)w * rect->h / rect->w);
    if (!ui_live_tex || ui_live_w != w || ui_live_h != h) {
        if (ui_live_tex)
            SDL_DestroyTexture(ui_live_tex);
        ui_live_tex = ui_make_target(w, h);
        ui_live_w = w;
        ui_live_h = h;
        if (ui_live_tex)
            SDL_SetTextureBlendMode(ui_live_tex, SDL_BLENDMODE_BLEND);
    }
    if (!ui_live_tex)
        return;
    prev = SDL_GetRenderTarget(renderer);
    SDL_SetRenderTarget(renderer, ui_live_tex);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
    SDL_RenderCopyEx(renderer, is->vid_texture, NULL, NULL, 0, NULL, flip ? SDL_FLIP_VERTICAL : 0);
    ui_xf_video_draw(is, 1);                    /* the next video fading in, inside the tile */
    SDL_SetRenderTarget(renderer, prev);
    ui_live_ok = 1;
}

/* A title drawn as part of a turned card: it hangs under the cover's lower edge and follows it (same tilt as the cover) */
static void ui_flow_title(const char *s, int px, int cx, const SDL_Rect *t, double tilt, int al)
{
    enum { NS = 12 };
    SDL_Vertex v[(NS + 1) * 2];
    int idx[NS * 6], k, w = 0, h = 0;
    SDL_Texture *tex = ui_text_tex(s, px, &w, &h);
    double cyt = t->y + t->h / 2.0, kin = 1.0 - 0.16 * fabs(tilt), left = cx - w / 2.0;
    SDL_Color c;

    if (!tex) {
        ui_label_c(cx, t->y + t->h + 18, s, px, 235, 235, 235, al);
        return;
    }
    c.r = 235;
    c.g = 235;
    c.b = 235;
    c.a = (Uint8)av_clip((int)(al * ui_fade), 0, 255);
    SDL_SetTextureColorMod(tex, 255, 255, 255);
    SDL_SetTextureAlphaMod(tex, 255);
    for (k = 0; k <= NS; k++) {
        double u = (double)k / NS, x = left + w * u;
        double uc = av_clipd((x - t->x) / (double)FFMAX(t->w, 1), 0.0, 1.0);
        double f = tilt < 0 ? 1.0 - (1.0 - kin) * uc : tilt > 0 ? kin + (1.0 - kin) * uc : 1.0;
        double mid = cyt + t->h * f / 2.0 + 18.0 * f;
        double hh = h * f / 2.0;

        v[k * 2].position.x = (float)x;
        v[k * 2].position.y = (float)(mid - hh);
        v[k * 2].color = c;
        v[k * 2].tex_coord.x = (float)u;
        v[k * 2].tex_coord.y = 0.0f;
        v[k * 2 + 1].position.x = (float)x;
        v[k * 2 + 1].position.y = (float)(mid + hh);
        v[k * 2 + 1].color = c;
        v[k * 2 + 1].tex_coord.x = (float)u;
        v[k * 2 + 1].tex_coord.y = 1.0f;
    }
    for (k = 0; k < NS; k++) {
        idx[k * 6] = k * 2;
        idx[k * 6 + 1] = k * 2 + 1;
        idx[k * 6 + 2] = k * 2 + 2;
        idx[k * 6 + 3] = k * 2 + 1;
        idx[k * 6 + 4] = k * 2 + 3;
        idx[k * 6 + 5] = k * 2 + 2;
    }
    SDL_RenderGeometry(renderer, tex, v, (NS + 1) * 2, idx, NS * 6);
}

/* The dot before the title of the item that plays: the same small bar-color dot that marks the menu row under the mouse.
   It sits just before the text that ui_flow_title draws, on the same line, tilted with the card. */
static void ui_flow_title_dot(const char *s, int px, int cx, const SDL_Rect *t, double tilt, int al, int size)
{
    double kin = 1.0 - 0.16 * fabs(tilt), x = cx - ui_text_width(s, px) / 2.0 - size - 6;
    double uc = av_clipd((x - t->x) / (double)FFMAX(t->w, 1), 0.0, 1.0);
    double f = tilt < 0 ? 1.0 - (1.0 - kin) * uc : tilt > 0 ? kin + (1.0 - kin) * uc : 1.0;
    SDL_Rect dot;

    dot.w = FFMAX((int)(size * f), 3);
    dot.h = dot.w;
    dot.x = (int)x;
    dot.y = (int)(t->y + t->h / 2.0 + t->h * f / 2.0 + 18.0 * f) - dot.h / 2;
    SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255),
                           av_clip(cfg_bar_b + 40, 0, 255), al * 235 / 255);
    ui_pill(&dot);
}

/* ----- the shape of the whole track, read in the background -----
   Every file that plays is read once (at low priority) and measured: how loud each stretch of it is. */
#define UI_WAVE_N 480

typedef struct UiWave {
    char *path;
    int state;                  /* 0 = being read, 1 = ready, 2 = could not be read */
    float bin[UI_WAVE_N];
} UiWave;

static UiWave ui_wave[48];
static int ui_wave_n = 0, ui_wave_rr = 0;
static SDL_mutex *ui_wave_mu = NULL;
static SDL_cond *ui_wave_cv = NULL;
static int ui_wave_todo[48];
static unsigned ui_wave_head = 0, ui_wave_tail = 0;

static int ui_wave_cmp(const void *a, const void *b)
{
    float x = *(const float *)a, y = *(const float *)b;

    return x < y ? -1 : x > y;
}

/* Read all the audio of a file and measure it in UI_WAVE_N stretches. Returns 1 if bins are filled. */
static int ui_wave_scan(const char *path, float *bins)
{
    enum { RATE = 8000 };
    AVFormatContext *ic = NULL;
    AVCodecContext *cc = NULL;
    AVFrame *fr = NULL;
    AVPacket *pk = NULL;
    SwrContext *swr = NULL;
    const AVCodec *codec;
    AVStream *st;
    AVChannelLayout mono = AV_CHANNEL_LAYOUT_MONO, inl;
    double acc[UI_WAVE_N] = { 0 }, dur, mx;
    long cnt[UI_WAVE_N] = { 0 };
    float tmp[UI_WAVE_N], *buf = NULL, *nbuf;
    int64_t samples = 0;
    int si, i, n, b, cap = 0, want, ret = 0;

    if (strstr(path, "://") || avformat_open_input(&ic, path, NULL, NULL) < 0)
        return 0;
    avformat_find_stream_info(ic, NULL);
    si = av_find_best_stream(ic, AVMEDIA_TYPE_AUDIO, -1, -1, NULL, 0);
    dur = ic->duration > 0 ? ic->duration / (double)AV_TIME_BASE : 0.0;
    if (si < 0 || dur < 1.0 || dur > 7200.0)
        goto end;
    st = ic->streams[si];
    codec = avcodec_find_decoder(st->codecpar->codec_id);
    cc = codec ? avcodec_alloc_context3(codec) : NULL;
    if (!cc || avcodec_parameters_to_context(cc, st->codecpar) < 0 || avcodec_open2(cc, codec, NULL) < 0)
        goto end;
    fr = av_frame_alloc();
    pk = av_packet_alloc();
    if (!fr || !pk)
        goto end;
    while (av_read_frame(ic, pk) >= 0) {
        if (pk->stream_index == si && avcodec_send_packet(cc, pk) >= 0) {
            while (avcodec_receive_frame(cc, fr) >= 0) {
                if (!swr) {                     /* everything is turned into mono, 8000 samples a second */
                    int bad;

                    if (av_channel_layout_copy(&inl, &fr->ch_layout) < 0)
                        goto end;
                    if (inl.order == AV_CHANNEL_ORDER_UNSPEC)
                        av_channel_layout_default(&inl, inl.nb_channels > 0 ? inl.nb_channels : 2);
                    bad = swr_alloc_set_opts2(&swr, &mono, AV_SAMPLE_FMT_FLT, RATE, &inl, fr->format, fr->sample_rate, 0, NULL) < 0 ||
                          swr_init(swr) < 0;
                    av_channel_layout_uninit(&inl);
                    if (bad)
                        goto end;
                }
                want = (int)av_rescale_rnd(fr->nb_samples, RATE, FFMAX(fr->sample_rate, 1), AV_ROUND_UP) + 64;
                if (want > cap) {
                    nbuf = av_realloc_array(buf, want, sizeof(float));
                    if (!nbuf)
                        goto end;
                    buf = nbuf;
                    cap = want;
                }
                n = swr_convert(swr, (uint8_t **)&buf, cap, (const uint8_t **)fr->extended_data, fr->nb_samples);
                for (i = 0; i < n; i++) {
                    b = av_clip((int)(samples / (RATE * dur) * UI_WAVE_N), 0, UI_WAVE_N - 1);
                    acc[b] += (double)buf[i] * buf[i];
                    cnt[b]++;
                    samples++;
                }
                av_frame_unref(fr);
            }
        }
        av_packet_unref(pk);
    }
    for (i = 0; i < UI_WAVE_N; i++) {
        bins[i] = cnt[i] ? (float)sqrt(acc[i] / cnt[i]) : 0.0f;
        tmp[i] = bins[i];
    }
    qsort(tmp, UI_WAVE_N, sizeof(float), ui_wave_cmp);
    mx = tmp[(int)(UI_WAVE_N * 0.97)];          /* the loud parts reach the top; one odd peak doesn't flatten the rest */
    if (mx <= 0.0)
        goto end;
    for (i = 0; i < UI_WAVE_N; i++)
        bins[i] = (float)(1.0 - exp(-1.5 * bins[i] / mx));      /* a soft curve: louder is always a little taller, nothing is cut off */
    ret = 1;
end:
    swr_free(&swr);
    av_freep(&buf);
    av_frame_free(&fr);
    av_packet_free(&pk);
    avcodec_free_context(&cc);
    avformat_close_input(&ic);
    return ret;
}

static int ui_wave_thread(void *arg)
{
    float bins[UI_WAVE_N];
    char *p;
    int k, ok;

    SDL_SetThreadPriority(SDL_THREAD_PRIORITY_LOW);
    for (;;) {
        SDL_LockMutex(ui_wave_mu);
        while (ui_wave_head >= ui_wave_tail)
            SDL_CondWait(ui_wave_cv, ui_wave_mu);
        k = ui_wave_todo[ui_wave_head++ % 48];
        p = av_strdup(ui_wave[k].path);
        SDL_UnlockMutex(ui_wave_mu);

        ok = p ? ui_wave_scan(p, bins) : 0;
        av_free(p);

        SDL_LockMutex(ui_wave_mu);
        if (ok)
            memcpy(ui_wave[k].bin, bins, sizeof(bins));
        ui_wave[k].state = ok ? 1 : 2;
        SDL_UnlockMutex(ui_wave_mu);
    }
    return 0;
}

/* The measured shape of a file: copies it into out and returns 1 if it is ready. Starts the scan the first time. */
static int ui_wave_get(const char *path, float *out)
{
    SDL_Thread *th;
    char *np;
    int i, k, slot, found = -1, ready = 0;

    if (!path)
        return 0;
    if (!ui_wave_mu) {
        ui_wave_mu = SDL_CreateMutex();
        ui_wave_cv = SDL_CreateCond();
        if (!ui_wave_mu || !ui_wave_cv)
            return 0;
        th = SDL_CreateThread(ui_wave_thread, "wave", NULL);
        if (th)
            SDL_DetachThread(th);
    }
    SDL_LockMutex(ui_wave_mu);
    for (i = 0; i < ui_wave_n; i++)
        if (ui_wave[i].path && !strcmp(ui_wave[i].path, path)) {
            found = i;
            break;
        }
    if (found < 0) {
        slot = -1;
        if (ui_wave_n < 48) {
            slot = ui_wave_n++;
        } else {
            for (i = 0; i < 48; i++) {          /* the table is full: reuse the next place that is not busy */
                k = (ui_wave_rr + i) % 48;
                if (ui_wave[k].state != 0) {
                    slot = k;
                    ui_wave_rr = (k + 1) % 48;
                    break;
                }
            }
        }
        np = slot >= 0 ? av_strdup(path) : NULL;
        if (np) {
            av_free(ui_wave[slot].path);
            ui_wave[slot].path = np;
            ui_wave[slot].state = 0;
            ui_wave_todo[ui_wave_tail++ % 48] = slot;
            SDL_CondSignal(ui_wave_cv);
            found = slot;
        } else if (slot >= 0 && slot == ui_wave_n - 1 && !ui_wave[slot].path) {
            ui_wave_n--;
        }
    }
    if (found >= 0 && ui_wave[found].state == 1) {
        memcpy(out, ui_wave[found].bin, sizeof(ui_wave[found].bin));
        ready = 1;
    }
    SDL_UnlockMutex(ui_wave_mu);
    return ready;
}

/* Read the shape of the track that plays (and the next one) before the queue view is opened, so it is ready when it shows */
static void ui_wave_tick(VideoState *is)
{
    static int last = -2;
    float tmp[UI_WAVE_N];

    if (!is || q_count <= 0 || q_pos < 0 || q_pos >= q_count || q_pos == last)
        return;
    if (is->video_st && !ui_vflow)              /* a video only needs it when the queue view is open */
        return;
    last = q_pos;
    ui_wave_get(q_items[q_pos], tmp);
    if (!is->video_st && q_pos + 1 < q_count)
        ui_wave_get(q_items[q_pos + 1], tmp);
}

/* ---- previews on the tiles: the video under the mouse plays on its tile, without sound, at its own speed ---- */
#define UI_TILE_PREVIEW 1               /* 0 = no previews on the tiles */
#define UI_TP_W 480                     /* the width of the pictures */

static struct {
    SDL_Thread *thread;
    volatile int abort;
    SDL_mutex *mutex;
    char *file;                         /* the item that is previewed */
    int w, h;                           /* the size of the pictures (set by the thread before the first one) */
    uint8_t *rgba;                      /* the newest picture (the thread writes, the main thread reads, both under the mutex) */
    int serial, shown;                  /* counts up with each picture / the picture the texture has */
    int64_t born;                       /* when the first picture was drawn (for the fade in) */
    SDL_Texture *tex;
    int tex_w, tex_h;
} ui_tp;

static int ui_flow_cover_at(VideoState *is, int x, int y);

static int ui_tp_intr(void *p)
{
    return *(volatile int *)p;
}

/* The player of the preview: its own copy of the file, decoded on a thread, one picture at a time on the clock of the file */
static int ui_tp_run(void *arg)
{
    AVFormatContext *ic = NULL;
    AVCodecContext *cc = NULL;
    const AVCodec *dec = NULL;
    AVPacket *pk = av_packet_alloc();
    AVFrame *fr = av_frame_alloc();
    struct SwsContext *sws = NULL;
    uint8_t *buf = NULL;
    int vs, tw, th, bad = 0;
    int64_t begin = 0, wall0 = 0;
    double pts0 = NAN, last = NAN, tb;

    SDL_SetThreadPriority(SDL_THREAD_PRIORITY_LOW);
    if (!pk || !fr)
        goto end;
    ic = avformat_alloc_context();
    if (!ic)
        goto end;
    ic->interrupt_callback.callback = ui_tp_intr;
    ic->interrupt_callback.opaque = (void *)&ui_tp.abort;
    if (avformat_open_input(&ic, ui_tp.file, NULL, NULL) < 0) {
        ic = NULL;
        goto end;
    }
    if (avformat_find_stream_info(ic, NULL) < 0)
        goto end;
    vs = av_find_best_stream(ic, AVMEDIA_TYPE_VIDEO, -1, -1, &dec, 0);
    if (vs < 0 || !dec || (ic->streams[vs]->disposition & AV_DISPOSITION_ATTACHED_PIC))
        goto end;
    cc = avcodec_alloc_context3(dec);
    if (!cc || avcodec_parameters_to_context(cc, ic->streams[vs]->codecpar) < 0)
        goto end;
    cc->thread_count = 2;
    if (avcodec_open2(cc, dec, NULL) < 0 || cc->width <= 0 || cc->height <= 0)
        goto end;
    tw = FFMIN(UI_TP_W, cc->width) & ~1;
    th = ((int)((int64_t)tw * cc->height / cc->width)) & ~1;
    if (tw < 16 || th < 16)
        goto end;
    buf = av_malloc((size_t)tw * th * 4);
    if (!buf)
        goto end;
    tb = av_q2d(ic->streams[vs]->time_base);
    if (ic->duration > 20 * (int64_t)AV_TIME_BASE)      /* a little into the video, past the first seconds */
        begin = (ic->start_time != AV_NOPTS_VALUE ? ic->start_time : 0) + ic->duration / 6;
    else
        begin = ic->start_time != AV_NOPTS_VALUE ? ic->start_time : 0;
    if (begin > 0 && av_seek_frame(ic, -1, begin, AVSEEK_FLAG_BACKWARD) >= 0)
        avcodec_flush_buffers(cc);

    while (!ui_tp.abort) {
        int ret = av_read_frame(ic, pk);

        if (ret < 0) {                          /* the end: from the start again */
            if (++bad > 3)
                break;
            if (av_seek_frame(ic, -1, begin, AVSEEK_FLAG_BACKWARD) < 0)
                break;
            avcodec_flush_buffers(cc);
            pts0 = NAN;
            continue;
        }
        if (pk->stream_index != vs || avcodec_send_packet(cc, pk) < 0) {
            av_packet_unref(pk);
            continue;
        }
        av_packet_unref(pk);
        while (!ui_tp.abort && avcodec_receive_frame(cc, fr) == 0) {
            double pts = fr->best_effort_timestamp == AV_NOPTS_VALUE ? NAN : fr->best_effort_timestamp * tb;
            int64_t due, tnow;
            uint8_t *dp[4] = { buf, NULL, NULL, NULL };
            int dl[4] = { tw * 4, 0, 0, 0 };

            if (isnan(pts))
                pts = isnan(last) ? 0.0 : last + 0.04;
            last = pts;
            bad = 0;
            if (isnan(pts0)) {
                pts0 = pts;
                wall0 = av_gettime_relative();
            }
            due = wall0 + (int64_t)((pts - pts0) * 1000000.0);
            while (!ui_tp.abort && (tnow = av_gettime_relative()) < due)
                av_usleep(FFMIN(due - tnow, 4000));
            if (ui_tp.abort)
                break;
            tnow = av_gettime_relative();
            if (tnow - due > 250000)            /* far behind: carry on from here instead of racing to catch up */
                wall0 += tnow - due;
            sws = sws_getCachedContext(sws, fr->width, fr->height, fr->format, tw, th, AV_PIX_FMT_RGBA, SWS_BILINEAR, NULL, NULL, NULL);
            if (!sws) {
                av_frame_unref(fr);
                goto end;
            }
            sws_scale(sws, (const uint8_t * const *)fr->data, fr->linesize, 0, fr->height, dp, dl);
            SDL_LockMutex(ui_tp.mutex);
            if (!ui_tp.rgba || ui_tp.w != tw || ui_tp.h != th) {
                av_freep(&ui_tp.rgba);
                ui_tp.rgba = av_malloc((size_t)tw * th * 4);
                ui_tp.w = tw;
                ui_tp.h = th;
            }
            if (ui_tp.rgba) {
                memcpy(ui_tp.rgba, buf, (size_t)tw * th * 4);
                ui_tp.serial++;
            }
            SDL_UnlockMutex(ui_tp.mutex);
            av_frame_unref(fr);
        }
    }
end:
    sws_freeContext(sws);
    av_freep(&buf);
    avcodec_free_context(&cc);
    avformat_close_input(&ic);
    av_packet_free(&pk);
    av_frame_free(&fr);
    return 0;
}

static void ui_tp_stop(void)
{
    if (ui_tp.thread) {
        ui_tp.abort = 1;
        SDL_WaitThread(ui_tp.thread, NULL);
        ui_tp.thread = NULL;
    }
    ui_tp.abort = 0;
    if (ui_tp.tex) {
        SDL_DestroyTexture(ui_tp.tex);
        ui_tp.tex = NULL;
    }
    av_freep(&ui_tp.rgba);
    av_freep(&ui_tp.file);
    ui_tp.w = ui_tp.h = ui_tp.serial = ui_tp.shown = 0;
    ui_tp.born = 0;
    ui_tp_on = 0;
}

static void ui_tp_start(int idx)
{
    ui_tp_stop();
    if (idx < 0 || idx >= q_count)
        return;
    if (!ui_tp.mutex)
        ui_tp.mutex = SDL_CreateMutex();
    ui_tp.file = av_strdup(q_items[idx]);
    if (!ui_tp.file || !ui_tp.mutex || !(ui_tp.thread = SDL_CreateThread(ui_tp_run, "tile preview", NULL)))
        av_freep(&ui_tp.file);
}

/* Once per drawing of the queue view: a video tile that the mouse rests on for a moment starts to play. Moving on to the next
   tile right after (or over the gap between two tiles) keeps it going: the next one starts at once. */
static void ui_tp_tick(VideoState *is)
{
    static int cand = -1;
    static int64_t since = 0, gone = 0, active = 0;
    int64_t now = av_gettime_relative();
    int idx = -1;

    if (UI_TILE_PREVIEW && ui_hov_x >= 0 && ui_flow_press < 0 && !ui_flow_dragging && !ui_menu_open && !ui_prefs_open) {
        int i = ui_flow_cover_at(is, ui_hov_x, ui_hov_y);

        if (i >= 0 && i < q_count && i != q_pos && ui_cov_aspect(q_items[i]) > 0.0)
            idx = i;
    }
    if (idx < 0 && cand >= 0 && ui_hov_x >= 0) {        /* off the tile for a moment (a gap, the playing tile): carry on a little */
        if (!gone)
            gone = now;
        if (now - gone < 350000)
            idx = cand;
    } else {
        gone = 0;
    }
    if (ui_tp.file)
        active = now;
    if (idx != cand) {                          /* another tile, or none: the preview stops */
        cand = idx;
        since = now;
        ui_tp_stop();
    } else if (idx >= 0 && !ui_tp.file && now - since > (now - active < 1500000 ? 0 : 400000)) {
        ui_tp_start(idx);
    }
    ui_tp_on = cand >= 0;
}

/* The preview, if it is the one of tile i: drawn over the cover, with the same turn and rounded corners */
static void ui_tp_draw(int i, const SDL_Rect *tile, int al, int md, double tilt)
{
    int64_t now = av_gettime_relative();
    double fade;

    if (!ui_tp.file || !ui_tp.mutex || strcmp(q_items[i], ui_tp.file))
        return;
    SDL_LockMutex(ui_tp.mutex);
    if (ui_tp.rgba && ui_tp.w > 0 && ui_tp.serial != ui_tp.shown) {
        if (ui_tp.tex && (ui_tp.tex_w != ui_tp.w || ui_tp.tex_h != ui_tp.h)) {
            SDL_DestroyTexture(ui_tp.tex);
            ui_tp.tex = NULL;
        }
        if (!ui_tp.tex) {
            ui_tp.tex = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_RGBA32, SDL_TEXTUREACCESS_STATIC, ui_tp.w, ui_tp.h);
            ui_tp.tex_w = ui_tp.w;
            ui_tp.tex_h = ui_tp.h;
            if (ui_tp.tex)
                SDL_SetTextureBlendMode(ui_tp.tex, SDL_BLENDMODE_BLEND);
        }
        if (ui_tp.tex)
            SDL_UpdateTexture(ui_tp.tex, NULL, ui_tp.rgba, ui_tp.w * 4);
        ui_tp.shown = ui_tp.serial;
    }
    SDL_UnlockMutex(ui_tp.mutex);
    if (!ui_tp.tex)
        return;
    if (!ui_tp.born)
        ui_tp.born = now;
    fade = av_clipd((now - ui_tp.born) / 250000.0, 0.0, 1.0);
    ui_flow_quad_round(ui_tp.tex, tile, (int)(al * fade), md, tilt, FFMIN(tile->w, tile->h) / 11);
}

/* ======================= v37: the tiled queue view =======================
   Flat tiles (no tilt), two rows (three in a tall window) where the lower row continues the upper one, and every row moves
   together. Type to search: sections In this queue / In Music / In Videos, the matching letters of the titles in the bar color. */
#define UI_TV_KEEP 60                           /* matches kept for each section */
#define UI_TV_HL 120                            /* bytes of a title that are matched */
#define UI_TV_SWIPE_MIN 1.2                     /* how far a two finger swipe up has to go to open the view */
#define UI_TV_UP_SIGN (-1.0)                    /* the sign of the wheel's y for a swipe up (turn it to 1.0 if it is the other way) */

typedef struct {
    char *path;
    int score;
    unsigned char hl[UI_TV_HL];
} UiTvHit;

typedef struct {
    UiTvHit *h;
    int n;
    double pos;                                 /* the column in the focus place, between two while it glides */
    int target;
    int64_t born;                               /* when its tiles last sprang in */
} UiTvSec;

typedef struct {
    SDL_Rect r;
    int sec, item;                              /* sec -1 = the queue itself (item = queue number), 0 to 2 = a section (item = match number) */
} UiTvHitRect;

static int ui_tv_audio = 0;                     /* 1 = the tiled view over a song (a video uses the queue view's own switch) */
static char ui_tv_q[96];                        /* what was typed */
static int ui_tv_searching = 0;                 /* the search box has been used (it shows a caret) */
static SDL_Rect ui_tv_sbox;                     /* v65: where the search box was drawn last, for a tap on it */
static SDL_Rect ui_tv_xbtn;                     /* v90b: the x that puts the search away, round, after the other buttons */
static int ui_tv_xbtn_ok = 0;                   /* v90b: 1 = it is on screen (a search is going on) */
static int ui_tv_sbox_ok = 0;                   /* v65: 1 = the box is on screen (not in the Stripfilm layout) */
static SDL_Rect ui_tv_pbtn;                     /* v74: the preferences icon next to the search box */
static int ui_tv_pbtn_ok = 0;                   /* v74: 1 = it is on screen (v75: it is the view button now) */
static SDL_Rect ui_tv_zbtn;                     /* v75: the size button, right of the view button (List view only) */
static int ui_tv_zbtn_ok = 0;                   /* v75: 1 = it is on screen */
static int ui_tvp_open = 0, ui_tvp_hover = -1;  /* v74: its menu is showing; the row under the mouse */
static int ui_tv_lcols[5];                      /* v74: List view: tiles in a row of each section (0 to 3) and of the queue (4): the arrow keys step by rows with it */
static double ui_tv_lbs = 0.0, ui_tv_lbt = 0.0; /* v74: List view, browsing: how far the page is scrolled (px): now, and where it is going */
static double ui_tv_lbmax = 0.0, ui_tv_vmax = 0.0;  /* v74: how far the page can scroll, browsing and searching */
static int ui_tv_lb_init = 1, ui_tv_lkey = -1;  /* v74: 1 = the page jumps to the tile in focus (the view has just opened); the tile that was last brought into sight */
static int ui_tv_focus = 0;                     /* browsing: the queue number in focus */
static double ui_tv_pos = 0.0, ui_tv_row = 0.0; /* browsing: the column and the row that glide to the focus */
static UiTvSec ui_tv_sec[4];
static int ui_tv_act = 0;                       /* searching: the section the keys move */
static int64_t ui_tv_t = 0, ui_tv_born = 0, ui_tv_seen = 0;
#define UI_TVH_MAX 512                          /* v74: the List view has many more tiles in sight */
static UiTvHitRect ui_tvh[UI_TVH_MAX];
static int ui_tvh_n = 0;
static double ui_tv_lift[4096];
static int ui_tv_press = -1, ui_tv_pressec = -2, ui_tv_drag = 0, ui_tv_px = 0, ui_tv_py = 0;   /* the tile the mouse went down on */
static int ui_tv_secy[4][2];
static double ui_tv_vs = 0.0, ui_tv_vt = 0.0;   /* v64: how far the page of sections is scrolled (px): now, and where it is going */
static int ui_tv_last_act = -1;                 /* v64: the section that was last brought into sight */                    /* the top and bottom of each section (for the wheel) */
static const char * const ui_tv_title[4] = { "In this queue", "In Videos", "In Music", "Elsewhere" };    /* v63 */

/* ---- the folders: Music and Videos are read once in a thread, the search goes over what it has found ---- */
typedef struct {
    char **p;
    int n, cap;
} UiTvLib;

static UiTvLib ui_tv_lib[3];                    /* 0 = Music, 1 = Videos, 2 = elsewhere (v63) */
static char ui_tv_skip[2][1024];                /* the Music and Videos folders: "Elsewhere" does not look in them again */
static int ui_tv_visits = 0;                    /* how many directory entries the reading may still look at */
static int ui_tv_keep_scan = 0;                 /* v64: 1 = do not read the folders again now (a menu action rebuilds the lists) */
static SDL_mutex *ui_tv_mu = NULL;
static volatile int ui_tv_scan_state = 0;       /* 0 = not yet, 1 = reading, 2 = read */
static int64_t ui_tv_scan_at = 0;
static const char * const ui_tv_ext[2][16] = {
    { "mp3", "flac", "ogg", "oga", "opus", "m4a", "aac", "wav", "wma", "aiff", "aif", "ape", "mka", NULL },
    { "mp4", "mkv", "webm", "avi", "mov", "m4v", "wmv", "flv", "mpg", "mpeg", "ts", "m2ts", "3gp", "ogv", NULL }
};

static void ui_tv_lib_add(int kind, const char *path)
{
    UiTvLib *l = &ui_tv_lib[kind];
    char *c;

    SDL_LockMutex(ui_tv_mu);
    if (l->n >= l->cap) {
        int nc = l->cap ? l->cap * 2 : 1024;
        char **g = av_realloc_array(l->p, nc, sizeof(*g));

        if (!g) {
            SDL_UnlockMutex(ui_tv_mu);
            return;
        }
        l->p = g;
        l->cap = nc;
    }
    c = av_strdup(path);
    if (c)
        l->p[l->n++] = c;
    SDL_UnlockMutex(ui_tv_mu);
}

/* v75: a file the search may list. Empty files are left out, and a .ts or .m2ts file has to be an MPEG transport stream: it has
   the sync byte 0x47 at the start of each 188 byte packet (m2ts: 192 byte packets with a 4 byte time stamp in front). A TypeScript
   file is text, so it never passes. */
static int ui_tv_media_ok(const char *path, const char *ext, off_t size)
{
    unsigned char b[400];
    size_t n;
    FILE *f;
    int ts = !av_strcasecmp(ext, "ts"), m2 = !av_strcasecmp(ext, "m2ts");

    if (size <= 0)
        return 0;
    if (!ts && !m2)
        return 1;
    f = fopen(path, "rb");
    if (!f)
        return 0;
    n = fread(b, 1, sizeof(b), f);
    fclose(f);
    if (ts)
        return n >= 377 && b[0] == 0x47 && b[188] == 0x47 && b[376] == 0x47;
    return n >= 389 && b[4] == 0x47 && b[196] == 0x47 && b[388] == 0x47;
}

/* v75: folders full of program files, never looked into (hidden folders are left out anyway) */
static int ui_tv_junk_dir(const char *name)
{
    static const char * const junk[] = { "node_modules", "__pycache__", "site-packages", "dist-packages", "venv", "snap", NULL };
    int i;

    for (i = 0; junk[i]; i++)
        if (!strcmp(name, junk[i]))
            return 1;
    return 0;
}

static void ui_tv_scan_dir(const char *dir, int kind, int depth, int *budget)
{
    DIR *d;
    struct dirent *e;
    char path[1024];
    struct stat st;

    if (depth > 6 || *budget <= 0 || ui_tv_visits <= 0)
        return;
    d = opendir(dir);
    if (!d)
        return;
    while (*budget > 0 && ui_tv_visits-- > 0 && (e = readdir(d))) {
        const char *dot;
        int k;

        if (e->d_name[0] == '.')
            continue;
        snprintf(path, sizeof(path), "%s/%s", dir, e->d_name);
        if (stat(path, &st) != 0)
            continue;
        if (S_ISDIR(st.st_mode)) {
            if (ui_tv_junk_dir(e->d_name))
                continue;                       /* v75 */
            if (kind == 2 && (!strcmp(path, ui_tv_skip[0]) || !strcmp(path, ui_tv_skip[1])))
                continue;                       /* v63: Music and Videos have their own sections */
            ui_tv_scan_dir(path, kind, depth + 1, budget);
        } else if (S_ISREG(st.st_mode) && (dot = strrchr(e->d_name, '.')) && dot[1]) {
            int row;

            for (row = 0; row < 2; row++) {     /* kind 2 (elsewhere) takes songs and videos */
                if (kind != 2 && kind != row)
                    continue;
                for (k = 0; ui_tv_ext[row][k]; k++)
                    if (!av_strcasecmp(dot + 1, ui_tv_ext[row][k])) {
                        if (ui_tv_media_ok(path, dot + 1, st.st_size)) {        /* v75: only real videos and songs */
                            ui_tv_lib_add(kind, path);
                            (*budget)--;
                        }
                        row = 2;                /* found: leave both loops */
                        break;
                    }
            }
        }
    }
    closedir(d);
}

/* The Music or Videos folder: the one in ~/.config/user-dirs.dirs, or ~/Music and ~/Videos */
static void ui_tv_userdir(const char *key, const char *def, char *out, size_t size)
{
    const char *home = getenv("HOME");
    char path[1024], line[1024];
    FILE *f;
    size_t kl = strlen(key);

    snprintf(out, size, "%s/%s", home ? home : "", def);
    if (!home)
        return;
    snprintf(path, sizeof(path), "%s/.config/user-dirs.dirs", home);
    f = fopen(path, "r");
    if (!f)
        return;
    while (fgets(line, sizeof(line), f)) {
        char *p = line, *q;

        if (strncmp(p, key, kl) || p[kl] != '=')
            continue;
        p += kl + 1;
        if (*p == '"')
            p++;
        q = strchr(p, '"');
        if (!q)
            q = strchr(p, '\n');
        if (q)
            *q = 0;
        if (!strncmp(p, "$HOME", 5))
            snprintf(out, size, "%s%s", home, p + 5);
        else if (*p == '/')
            snprintf(out, size, "%s", p);
        break;
    }
    fclose(f);
}

static int ui_tv_scan_thread(void *arg)
{
    char dir[1024];
    int budget = 40000, k;

    for (k = 0; k < 2; k++) {
        const char *own = k ? cfg_video_dir : cfg_music_dir;        /* music_folder / video_folder in settings.conf, if set */

        if (own[0])
            snprintf(dir, sizeof(dir), "%s", own);
        else
            ui_tv_userdir(k ? "XDG_VIDEOS_DIR" : "XDG_MUSIC_DIR", k ? "Videos" : "Music", dir, sizeof(dir));
        snprintf(ui_tv_skip[k], sizeof(ui_tv_skip[k]), "%s", dir);
        while (strlen(ui_tv_skip[k]) > 1 && ui_tv_skip[k][strlen(ui_tv_skip[k]) - 1] == '/')
            ui_tv_skip[k][strlen(ui_tv_skip[k]) - 1] = 0;
        ui_tv_visits = 300000;
        ui_tv_scan_dir(dir, k, 0, &budget);
    }
    {                                           /* v63: elsewhere = the rest of the home folder (hidden folders are left out) */
        const char *home = getenv("HOME");
        int budget2 = 20000;

        if (home && home[0]) {
            ui_tv_visits = 300000;
            ui_tv_scan_dir(home, 2, 0, &budget2);
        }
    }
    ui_tv_scan_state = 2;
    return 0;
}

static void ui_tv_scan_start(void)
{
    int64_t now = av_gettime_relative();
    SDL_Thread *th;
    int k, i;

    if (!ui_tv_mu)
        ui_tv_mu = SDL_CreateMutex();
    if (!ui_tv_mu || ui_tv_scan_state == 1 || (ui_tv_scan_state == 2 && (ui_tv_keep_scan || now - ui_tv_scan_at < 60000000)))
        return;                                 /* it is being read, or it was read less than a minute ago */
    SDL_LockMutex(ui_tv_mu);
    for (k = 0; k < 3; k++) {
        for (i = 0; i < ui_tv_lib[k].n; i++)
            av_free(ui_tv_lib[k].p[i]);
        ui_tv_lib[k].n = 0;
    }
    SDL_UnlockMutex(ui_tv_mu);
    ui_tv_scan_state = 1;
    ui_tv_scan_at = now;
    th = SDL_CreateThread(ui_tv_scan_thread, "library", NULL);
    if (th)
        SDL_DetachThread(th);
    else
        ui_tv_scan_state = 0;
}

/* ---- names and matching ---- */
static int ui_tv_lc(int c);

/* v39: words that say nothing about the song, when they are all there is inside brackets: (Official Music Video), [1080P HD] ... */
static int ui_tv_noise_tok(const char *t)
{
    static const char * const w[] = { "official", "music", "video", "videos", "audio", "lyric", "lyrics", "lyrical", "visualizer",
                                      "visualiser", "hd", "hq", "uhd", "fhd", "mv", "explicit", "full", "hdr", "remastered",
                                      "remaster", "h264", "h265", "hevc", "x264", "x265", "av1", "vp9", "aac", "mp3", "opus", NULL };
    int i, n = 0;

    for (i = 0; w[i]; i++)
        if (!strcmp(t, w[i]))
            return 1;
    while (t[n] >= '0' && t[n] <= '9')
        n++;
    if (n > 0 && t[n]) {                        /* 1080p, 60fps, 4k, 128kbit, 44khz */
        const char *u = t + n;

        return !strcmp(u, "p") || !strcmp(u, "fps") || !strcmp(u, "k") || !strcmp(u, "kbit") || !strcmp(u, "kbps") ||
               !strcmp(u, "hz") || !strcmp(u, "khz") || !strcmp(u, "bit");
    }
    return 0;
}

static int ui_tv_word_c(int c)
{
    return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c >= 0x80;
}

static int ui_tv_noise_group(const char *s, int n)
{
    char tok[32];
    int i = 0, k, words = 0;

    while (i < n) {
        while (i < n && !ui_tv_word_c((unsigned char)s[i]))
            i++;
        if (i >= n)
            break;
        k = 0;
        while (i < n && ui_tv_word_c((unsigned char)s[i])) {
            if (k < 30)
                tok[k++] = (char)ui_tv_lc((unsigned char)s[i]);
            i++;
        }
        tok[k] = 0;
        if (!ui_tv_noise_tok(tok))
            return 0;
        words++;
    }
    return words > 0;
}

static void ui_tv_clean(char *s)
{
    static const char * const tail[] = { "official music video", "official lyric video", "official video", "official audio",
                                         "official visualizer", "music video", "lyric video", "lyrics video", NULL };
    char o[512];
    int n = (int)strlen(s), i = 0, k = 0, j, again;

    if (n <= 0 || n >= (int)sizeof(o) - 2)
        return;
    for (j = 3; j + 3 <= n; j++) {              /* a telephone company's promo at the end: "SMS 'SKIZA 123' to 811", "To subscribe to skiza..." */
        if (s[j - 1] != ' ')
            continue;
        if ((!av_strncasecmp(s + j, "sms", 3) && (j + 3 == n || s[j + 3] == ' ' || s[j + 3] == '\'' || s[j + 3] == '[')) ||
            !av_strncasecmp(s + j, "to subcribe", 11) || !av_strncasecmp(s + j, "to subscribe", 12)) {
            n = j;
            s[n] = 0;
            break;
        }
    }
    while (i < n) {
        char c = s[i];

        if (c == '(' || c == '[' || c == '{') {
            char close = c == '(' ? ')' : c == '[' ? ']' : '}';

            j = i + 1;
            while (j < n && s[j] != close)
                j++;
            if (j < n && ui_tv_noise_group(s + i + 1, j - i - 1)) {         /* the group goes, with the space before it */
                while (k > 0 && o[k - 1] == ' ')
                    k--;
                i = j + 1;
                while (i < n && s[i] == ' ')
                    i++;
                if (k > 0 && i < n)
                    o[k++] = ' ';
                continue;
            }
        }
        o[k++] = s[i++];
    }
    o[k] = 0;
    do {                                        /* the same words without brackets, at the end of the title */
        again = 0;
        while (k > 0 && (o[k - 1] == ' ' || o[k - 1] == '-' || o[k - 1] == '|' || o[k - 1] == '~' || o[k - 1] == ':' || o[k - 1] == '_'))
            o[--k] = 0;
        for (i = 0; tail[i]; i++) {
            int tl = (int)strlen(tail[i]), p = k - tl, q;

            if (p < 1 || (o[p - 1] != ' ' && o[p - 1] != '-'))
                continue;
            for (q = 0; q < tl && ui_tv_lc((unsigned char)o[p + q]) == tail[i][q]; q++)
                ;
            if (q == tl) {
                k = p;
                o[k] = 0;
                again = 1;
                break;
            }
        }
    } while (again);
    while (k > 0 && (o[k - 1] == ' ' || o[k - 1] == '-' || o[k - 1] == '|' || o[k - 1] == '~' || o[k - 1] == ':' || o[k - 1] == '_'))
        o[--k] = 0;
    if (k > 0)
        memcpy(s, o, k + 1);
}

static void ui_tv_name(const char *s, char *out, size_t size)
{
    const char *slash = strrchr(s, '/');
    char *dot, *open, keep[320];
    size_t len;

    snprintf(out, size, "%s", slash ? slash + 1 : s);
    dot = strrchr(out, '.');
    if (dot && dot != out && strlen(dot) <= 5)
        *dot = 0;
    for (;;) {
        len = strlen(out);
        while (len > 0 && out[len - 1] == ' ')
            out[--len] = 0;
        open = strrchr(out, '(');
        if (!open || open == out || len == 0 || out[len - 1] != ')' || !ui_q_is_codec_info(open + 1))
            break;
        *open = 0;
    }
    snprintf(keep, sizeof(keep), "%s", out);
    ui_tv_clean(out);
    if (!out[0])
        snprintf(out, size, "%s", keep);
}

static int ui_tv_lc(int c)
{
    return (c >= 'A' && c <= 'Z') ? c + 32 : c;
}

/* v80: the length in bytes of an apostrophe at s (' or the curly ones), or 0 */
static int ui_tv_apos(const char *s)
{
    const unsigned char *u = (const unsigned char *)s;

    if (u[0] == '\'')
        return 1;
    return u[0] == 0xE2 && u[1] == 0x80 && (u[2] == 0x98 || u[2] == 0x99) ? 3 : 0;
}

/* v80: how many letters have to be changed, added, left out or swapped with their neighbour to turn a (m) into b (n).
   Both are 33 bytes at most. */
static int ui_tv_edits(const char *a, int m, const char *b, int n)
{
    int d[34][34], i, j;

    for (i = 0; i <= m; i++)
        d[i][0] = i;
    for (j = 0; j <= n; j++)
        d[0][j] = j;
    for (i = 1; i <= m; i++)
        for (j = 1; j <= n; j++) {
            int v = d[i - 1][j - 1] + (a[i - 1] != b[j - 1]);

            v = FFMIN3(v, d[i - 1][j] + 1, d[i][j - 1] + 1);
            if (i > 1 && j > 1 && a[i - 1] == b[j - 2] && a[i - 2] == b[j - 1])
                v = FFMIN(v, d[i - 2][j - 2] + 1);
            d[i][j] = v;
        }
    return d[m][n];
}

/* v80: the search. How well a title fits what was typed. 0 = it does not. hl[] gets 1 for every byte of the title that
   matches. Every word typed has to be found: as it is, across a space, with letters left out of a word, or with a typo. */
static int ui_tv_match(const char *name, const char *query, unsigned char *hl)
{
    char f[UI_TV_HL];                           /* the title: small letters, no apostrophes, a space for every other sign */
    int at[UI_TV_HL];                           /* where each of these bytes is in the title */
    int len = (int)strlen(name), n = 0, score = 0, words = 0, i;
    const char *q = query;

    if (len > UI_TV_HL - 1)
        len = UI_TV_HL - 1;
    for (i = 0; i < len; i++) {
        int ap = ui_tv_apos(name + i);

        if (ap) {
            i += ap - 1;
            continue;
        }
        f[n] = ui_tv_word_c((unsigned char)name[i]) ? (char)ui_tv_lc((unsigned char)name[i]) : ' ';
        at[n++] = i;
    }
    memset(hl, 0, UI_TV_HL);
    while (*q) {
        char w[96];
        int hit[96];                            /* the places in f that matched this word */
        int m = 0, nh = 0, ws = 0, best = -1, bests = -1, p, e, k, c;

        while (*q && (ui_tv_apos(q) || !ui_tv_word_c((unsigned char)*q)))
            q += FFMAX(ui_tv_apos(q), 1);
        while (*q && m < (int)sizeof(w) - 1) {
            int ap = ui_tv_apos(q);

            if (ap) {
                q += ap;
                continue;
            }
            if (!ui_tv_word_c((unsigned char)*q))
                break;
            w[m++] = (char)ui_tv_lc((unsigned char)*q++);
        }
        if (!m)
            break;
        words++;
        for (p = 0; p + m <= n; p++) {          /* 1: the word as it is: the best place for it */
            int first = p == 0 || f[p - 1] == ' ', s;

            if (memcmp(f + p, w, m) || (m <= 2 && !first))
                continue;
            s = 10 + (p == 0 ? 6 : 0) + (first ? 5 : 0);
            if (s > bests) {
                bests = s;
                best = p;
            }
        }
        if (best >= 0) {
            for (k = 0; k < m; k++)
                hit[nh++] = best + k;
            ws = m * 12 + bests * 3;
        }
        for (p = 0; !nh && m >= 4 && p < n; p++) {      /* 2: across spaces and dashes */
            if (f[p] != w[0] || (p > 0 && f[p - 1] != ' '))
                continue;
            for (e = p, k = 0, c = 0; e < n && k < m; e++) {
                if (f[e] == ' ')
                    continue;
                if (f[e] != w[k])
                    break;
                hit[c++] = e;
                k++;
            }
            if (k == m) {
                nh = c;
                ws = m * 10 + 20;
            }
        }
        for (p = 0; !nh && m >= 4 && p < n; p = e + 1) {       /* 3: letters left out of one word */
            for (e = p; e < n && f[e] != ' '; e++)
                ;
            if (e - p <= m || e - p > m + 3 || f[p] != w[0])
                continue;
            for (i = p, k = 0, c = 0; i < e && k < m; i++)
                if (f[i] == w[k]) {
                    hit[c++] = i;
                    k++;
                }
            if (k == m) {
                nh = c;
                ws = m * 7;
            }
        }
        if (!nh && m >= 4 && m <= 31) {         /* 4: a typo */
            int allow = m >= 8 ? 2 : 1, bd = allow + 1, bp = 0, bl = 0;

            for (p = 0; p < n; p = e + 1) {
                int wl, l, lo, hi;

                for (e = p; e < n && f[e] != ' '; e++)
                    ;
                wl = e - p;
                if (wl < 3 || f[p] != w[0])
                    continue;
                lo = m >= 5 ? m - 1 : wl;       /* from 5 letters the start of a longer word counts too (still typing it) */
                hi = m >= 5 ? m + 1 : wl;
                lo = FFMIN(lo, wl);
                hi = FFMIN(hi, wl);
                for (l = lo; l <= hi; l++) {
                    int d;

                    if (l < m - allow || l > m + allow)
                        continue;
                    d = ui_tv_edits(w, m, f + p, l);
                    if (d < bd) {
                        bd = d;
                        bp = p;
                        bl = l;
                    }
                }
            }
            if (bd <= allow) {
                for (k = 0; k < bl; k++)
                    hit[nh++] = bp + k;
                ws = FFMAX(m * 6 - bd * 8, 1);
            }
        }
        if (!nh)
            return 0;                           /* every word typed has to be there */
        for (k = 0; k < nh; k++)
            hl[at[hit[k]]] = 1;
        score += ws;
    }
    if (!words)
        return 0;
    score -= len / 10;
    return score > 0 ? score : 1;
}

static void ui_tv_sec_free(UiTvSec *sec)
{
    int i;

    for (i = 0; i < sec->n; i++)
        av_freep(&sec->h[i].path);
    sec->n = 0;
}

static void ui_tv_offer(UiTvSec *sec, const char *path, int score, const unsigned char *hl)
{
    UiTvHit *h;
    int i, mi = 0;

    if (!sec->h)
        sec->h = av_calloc(UI_TV_KEEP, sizeof(UiTvHit));
    if (!sec->h)
        return;
    if (sec->n < UI_TV_KEEP) {
        h = &sec->h[sec->n];
    } else {
        for (i = 1; i < sec->n; i++)
            if (sec->h[i].score < sec->h[mi].score)
                mi = i;
        if (sec->h[mi].score >= score)
            return;
        h = &sec->h[mi];
        av_freep(&h->path);
    }
    h->path = av_strdup(path);
    if (!h->path)
        return;
    h->score = score;
    memcpy(h->hl, hl, UI_TV_HL);
    if (h == &sec->h[sec->n])
        sec->n++;
    else if (!h->path)
        h->score = 0;
}

static int ui_tv_cmp(const void *a, const void *b)
{
    const UiTvHit *x = a, *y = b;

    return y->score - x->score;
}

static void ui_tv_search(void)
{
    int64_t now = av_gettime_relative();
    char nm[300];
    unsigned char hl[UI_TV_HL];
    int s, i, k, sc;

    for (s = 0; s < 4; s++) {
        ui_tv_sec_free(&ui_tv_sec[s]);
        ui_tv_sec[s].pos = 0.0;                 /* the best match is the one in focus, the others come after it */
        ui_tv_sec[s].target = 0;
        ui_tv_sec[s].born = now;                /* and the tiles spring in */
    }
    ui_tv_act = 0;
    ui_tv_vs = ui_tv_vt = 0.0;                  /* v64: the page starts at the top */
    ui_tv_last_act = -1;
    if (!ui_tv_q[0])
        return;
    ui_tv_scan_start();
    for (i = 0; i < q_count; i++) {
        ui_tv_name(q_items[i], nm, sizeof(nm));
        sc = ui_tv_match(nm, ui_tv_q, hl);
        if (sc > 0)
            ui_tv_offer(&ui_tv_sec[0], q_items[i], sc, hl);
    }
    if (ui_tv_mu) {
        SDL_LockMutex(ui_tv_mu);
        for (k = 0; k < 3; k++) {
            static const int sec_of[3] = { 2, 1, 3 };       /* Music is the third section, Videos the second, Elsewhere the fourth */

            for (i = 0; i < ui_tv_lib[k].n; i++) {
                ui_tv_name(ui_tv_lib[k].p[i], nm, sizeof(nm));
                sc = ui_tv_match(nm, ui_tv_q, hl);
                if (sc > 0)
                    ui_tv_offer(&ui_tv_sec[sec_of[k]], ui_tv_lib[k].p[i], sc, hl);
            }
        }
        SDL_UnlockMutex(ui_tv_mu);
    }
    for (s = 0; s < 4; s++)
        if (ui_tv_sec[s].n > 1)
            qsort(ui_tv_sec[s].h, ui_tv_sec[s].n, sizeof(UiTvHit), ui_tv_cmp);
    for (s = 3; s >= 0; s--)
        if (ui_tv_sec[s].n > 0)
            ui_tv_act = s;                      /* the keys start in the first section that has something */
}

/* ======================= v57: the Stripfilm view ======================= */
static int ui_sf_video(VideoState *is)         /* a video (not a cover) is what plays */
{
    return is && is->video_st && !(is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC) && q_count > 0 && q_pos >= 0 && q_pos < q_count;
}

static int ui_sf_active(VideoState *is)        /* the Stripfilm layout is what the view shows now */
{
    return ui_sf_mode && ui_tv_on(is) && ui_flow_video(is) && !ui_tv_q[0];
}

/* The strip moves by hand (a swipe, the arrow keys): the video that plays stays where it is */
static void ui_sf_scroll(VideoState *is, double d)
{
    ui_sf_target = av_clipd(ui_sf_target + d, 0.0, FFMAX(q_count - 1, 0));
    ui_sf_touch = av_gettime_relative();
    ui_tv_moving = 1;
    is->force_refresh = 1;
}

/* ---- when is the view there, and does it own the keys? ---- */
static int ui_tv_on(VideoState *is)
{
    if (!is || q_count <= 0 || q_pos < 0 || q_pos >= q_count)
        return 0;
    if (ui_tv_audio && (!ui_flow_on(is) || ui_flow_video(is)))
        ui_tv_audio = 0;
    return ui_flow_video(is) || ui_tv_audio;
}

static int ui_tv_cap(VideoState *is)
{
    if (!ui_tv_on(is))
        return 0;
    if (ui_flow_video(is))
        return ui_vflow && !ui_vflow_auto;      /* a pause that opened the view by itself leaves the keys alone */
    return 1;
}

static void ui_tv_dims(VideoState *is, int *R, int *L)
{
    int n = q_count;

    *R = n <= 3 ? 1 : 2;                        /* v66: two rows at most */
    *L = FFMAX((n + *R - 1) / *R, 1);
}

/* v66: which items of the queue are songs (by the ending of the file), so the tiles view can leave itself out for a queue of songs
   only, and put two songs in the room of one video. Kept up to date whenever the queue changes (its size or the order of its items). */
#define UI_TV_NO_AUDIO_ONLY 0                   /* v71: the tile view is back for a queue of songs only (1 = no tile view for a queue that has no video in it) */
static unsigned char *ui_tv_isaud = NULL;
static int ui_tv_isaud_n = -1, ui_tv_isaud_cap = 0, ui_tv_nvid = 0, ui_tv_naud = 0;
static uintptr_t ui_tv_isaud_sig = 0;
static int64_t ui_tv_isaud_at = 0;

static int ui_tv_path_is_audio(const char *path)
{
    const char *dot = path ? strrchr(path, '.') : NULL, *slash = path ? strrchr(path, '/') : NULL;
    int i;

    if (!dot || (slash && dot < slash))
        return 0;
    for (i = 0; ui_tv_ext[0][i]; i++)
        if (!av_strcasecmp(dot + 1, ui_tv_ext[0][i]))
            return 1;
    return 0;
}

static void ui_tv_kinds(void)
{
    uintptr_t sig = 0;
    int64_t now = av_gettime_relative();
    int i;

    for (i = 0; i < q_count; i++)
        sig = sig * 1000003u + (uintptr_t)q_items[i];
    if (ui_tv_isaud && q_count == ui_tv_isaud_n && sig == ui_tv_isaud_sig && now - ui_tv_isaud_at < 2000000)
        return;
    if (q_count + 1 > ui_tv_isaud_cap) {
        unsigned char *g = av_realloc(ui_tv_isaud, q_count + 64);

        if (!g)
            return;
        ui_tv_isaud = g;
        ui_tv_isaud_cap = q_count + 64;
    }
    ui_tv_nvid = ui_tv_naud = 0;
    for (i = 0; i < q_count; i++) {
        ui_tv_isaud[i] = ui_tv_path_is_audio(q_items[i]) ? 1 : 0;
        if (ui_tv_isaud[i])
            ui_tv_naud++;
        else
            ui_tv_nvid++;
    }
    ui_tv_isaud_n = q_count;
    ui_tv_isaud_sig = sig;
    ui_tv_isaud_at = now;
}

static int ui_tv_has_video(void)
{
    ui_tv_kinds();
    return ui_tv_nvid > 0;
}

static int ui_tv_mixed(void)                    /* videos and songs in the same queue */
{
    ui_tv_kinds();
    return ui_tv_nvid > 0 && ui_tv_naud > 0;
}

static int ui_tv_aud(int item)
{
    return item >= 0 && item < ui_tv_isaud_n && ui_tv_isaud && ui_tv_isaud[item];
}

/* v66: only the title of a song: what is after the last " - " (an artist, an album, a track number go), and a track number in
   front ("01. ", "02) ", "03-") goes too. A name with nothing of that is left as it is. */
static void ui_tv_song(char *s)
{
    char *p, *best = NULL;
    int i, j;

    for (p = s; *p; p++) {
        if (!strncmp(p, " - ", 3))
            best = p + 3;
        else if (!strncmp(p, " \xE2\x80\x93 ", 5) || !strncmp(p, " \xE2\x80\x94 ", 5))
            best = p + 5;
    }
    if (best && strlen(best) >= 2)
        memmove(s, best, strlen(best) + 1);
    for (i = 0; i < 3 && s[i] >= '0' && s[i] <= '9'; i++)
        ;
    if (i > 0 && ((s[i] == '.' || s[i] == ')') ? s[i + 1] == ' ' : ((s[i] == '-' || s[i] == '_') && i >= 2))) {
        j = i;
        while (s[j] == '.' || s[j] == ')' || s[j] == '-' || s[j] == '_' || s[j] == ' ')
            j++;
        if (strlen(s + j) >= 2)
            memmove(s, s + j, strlen(s + j) + 1);
    }
}

static void ui_tv_reset(VideoState *is, int64_t now)
{
    int R, L, s;

    ui_tv_q[0] = 0;
    ui_tv_searching = 0;
    ui_tvp_open = 0;                            /* v74 */
    ui_tv_lb_init = 1;                          /* v74: the List view opens with the playing tile in sight */
    ui_tv_lkey = -1;
    for (s = 0; s < 4; s++)
        ui_tv_sec_free(&ui_tv_sec[s]);
    ui_tv_focus = av_clip(q_pos, 0, q_count - 1);
    ui_sf_pos = ui_sf_target = ui_sf_sel = ui_tv_focus;     /* v57 (v69: and the highlight) */
    ui_sf_vel = 0.0;
    ui_sf_touch = 0;
    ui_tv_dims(is, &R, &L);
    ui_tv_pos = ui_tv_focus % L;
    ui_tv_row = ui_tv_focus / L;
    ui_tv_born = now;
    ui_tv_press = -1;
    ui_tv_drag = 0;
    ui_tvc_open = 0;
    ui_pv_request(NULL);
}

static void ui_tv_enter(VideoState *is)
{
    if (!is || q_count <= 0 || q_pos < 0 || ui_tv_cap(is) || ui_too_small())
        return;
    if (UI_TV_NO_AUDIO_ONLY && !ui_tv_has_video())
        return;                                 /* v66: a queue of songs only has no tile view */
    if (is->video_st && !(is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC)) {
        if (!ui_vflow) {                        /* the same start as key L */
            ui_vflow = 1;
            ui_vflow_t = 0;
            ui_bd_key[0] = 0;
            ui_flow_pos = ui_flow_target = q_pos;
            ui_flow_last_q = q_pos;
            ui_flow_touch = 0;
        }
        ui_vflow_auto = 0;
        if (ui_vflow_p < 0.02)
            ui_lv_t = 0;                        /* v60: it opens straight into its layout */
    } else if (is->audio_st) {
        ui_tv_audio = 1;
    }
    ui_tv_seen = 0;                             /* the view starts from the playing item */
    SDL_StartTextInput();
    is->force_refresh = 1;
}

static void ui_tv_exit(VideoState *is)
{
    int s;

    ui_tv_q[0] = 0;
    ui_tv_searching = 0;
    for (s = 0; s < 4; s++)
        ui_tv_sec_free(&ui_tv_sec[s]);
    ui_tvc_open = 0;
    ui_tvp_open = 0;                            /* v74 */
    ui_pv_request(NULL);
    if (ui_flow_video(is) && ui_vflow) {
        ui_vflow_auto = 0;
        ui_vflow_set(is, 0);                    /* the video grows back */
    }
    ui_tv_audio = 0;
    ui_sf_mode = 0;                             /* v57 */
    is->force_refresh = 1;
}

/* v57: 0 = no view, 1 = the Stripfilm view, 2 = the tiles of all (over a video) */
static int ui_sf_cur(VideoState *is)
{
    return ui_tv_cap(is) ? (ui_sf_mode ? 1 : 2) : 0;
}

static void ui_sf_level(VideoState *is, int lvl)
{
    int cur = ui_sf_cur(is);

    if (lvl == cur)
        return;
    if (lvl <= 0) {
        ui_sf_mode = 0;
        ui_tv_exit(is);
    } else if (cur == 0) {                      /* opening: the Stripfilm view, or (a hard swipe) the tiles of all */
        ui_sf_mode = lvl == 1;
        ui_tv_enter(is);
        if (!ui_tv_cap(is))
            ui_sf_mode = 0;                     /* it did not open (a small window) */
    } else if (lvl == 1) {                      /* from the tiles of all back to the strip, centred on the tile that was in focus */
        ui_sf_target = av_clip(ui_tv_focus, 0, q_count - 1);
        ui_sf_touch = 0;
        ui_sf_mode = 1;
    } else {                                    /* v60: from the strip to the tiles of all, with the playing video in focus: the large tile moves into its small tile */
        int R, L;

        ui_tv_focus = av_clip(q_pos, 0, q_count - 1);
        ui_tv_dims(is, &R, &L);
        ui_tv_pos = ui_tv_focus % L;            /* the rows are already in place, so the tile it moves into does not move */
        ui_tv_row = ui_tv_focus / L;
        ui_sf_mode = 0;
    }
    ui_tv_moving = 1;
    is->force_refresh = 1;
}

/* v63: out of the tiles of all over a video: the strip always comes first, never the full video window directly.
   Returns 1 if it went to the strip. (The other way round stays: a hard swipe up from the full video goes straight to the tiles.) */
static int ui_sf_step_back(VideoState *is)
{
    if (!ui_flow_video(is) || ui_sf_cur(is) != 2)
        return 0;
    if (ui_tv_q[0] || ui_tv_searching) {        /* the search ends first: the strip shows the queue */
        ui_tv_q[0] = 0;
        ui_tv_searching = 0;
        ui_tv_search();
    }
    ui_sf_level(is, 1);
    return 1;
}

/* A two finger swipe up or down over a video. One swipe moves one step (closed > strip > all tiles), a hard swipe up from the
   start goes straight to the tiles of all, a hard swipe down from the tiles closes the view. */
static void ui_sf_swipe(VideoState *is, double ay)
{
    static double acc = 0.0;
    static int64_t last = 0;
    static int base = 0;
    int64_t now = av_gettime_relative();
    int cur = ui_sf_cur(is), lvl;

    if (now - last > 250000) {
        acc = 0.0;
        base = cur;
    }
    last = now;
    acc += ay * UI_TV_UP_SIGN;                  /* up is positive */
    lvl = base;
    if (acc >= UI_SF_HARD)
        lvl = base + 2;
    else if (acc >= 1.0)
        lvl = base + 1;
    else if (acc <= -UI_SF_HARD)
        lvl = base - 2;
    else if (acc <= -1.0)
        lvl = base - 1;
    lvl = av_clip(lvl, 0, 2);
    if (base == 2 && lvl < 1)
        lvl = 1;                                /* v63: from the tiles of all down is the strip, even for a hard swipe */
    if (lvl != cur)
        ui_sf_level(is, lvl);
}

/* Play a file from the view: one that is in the queue is played from there, one from a folder is added first */
static void ui_tv_play(VideoState *is, const char *path)
{
    int i, idx = -1;

    if (!path)
        return;
    for (i = 0; i < q_count && idx < 0; i++)
        if (!strcmp(q_items[i], path))
            idx = i;
    if (idx < 0) {                              /* the same file under another name (a relative path in the queue, a full one here) */
        char *rp = realpath(path, NULL);

        for (i = 0; rp && i < q_count && idx < 0; i++) {
            char *rq = realpath(q_items[i], NULL);

            if (rq && !strcmp(rq, rp))
                idx = i;
            free(rq);
        }
        free(rp);
    }
    if (idx >= 0 && idx == q_pos && ui_sf_active(is)) {         /* v58: in the Stripfilm view the view stays; a paused video plays on */
        if (is->paused)
            toggle_pause(is);
        return;
    }
    if (idx >= 0 && idx == q_pos && ui_sf_step_back(is)) {      /* v63: from the tiles of all it goes to the strip first */
        if (is->paused)
            toggle_pause(is);
        return;
    }
    if (idx >= 0 && idx == q_pos) {             /* the one that plays: back to it */
        if (ui_flow_video(is))
            ui_tile_open(is);
        else if (is->paused)
            toggle_pause(is);
        ui_tv_exit(is);
        return;
    }
    if (idx < 0) {
        queue_add(path);
        idx = q_count - 1;
    }
    if (!ui_sf_active(is) && !ui_sf_step_back(is))      /* v58: the Stripfilm view stays open while the next video starts (v63: also from the tiles of all) */
        ui_tv_exit(is);
    q_forced = idx;
    ui_end_current(is);
}

static const char *ui_tv_sel_path(void)
{
    UiTvSec *sec = &ui_tv_sec[ui_tv_act];

    return (sec->n > 0 && sec->target >= 0 && sec->target < sec->n) ? sec->h[sec->target].path : NULL;
}

/* v74: the arrow keys in the List view: left and right move by one tile, up and down by one row of the page (and from the last
   row of a section on to the next section that has something) */
static void ui_tv_list_step(int dcol, int drow)
{
    if (ui_tv_q[0]) {
        UiTvSec *sec = &ui_tv_sec[ui_tv_act];
        int cols = FFMAX(ui_tv_lcols[ui_tv_act], 1), s;

        if (sec->n <= 0)
            return;
        if (dcol)
            sec->target = av_clip(sec->target + dcol, 0, sec->n - 1);
        if (drow) {
            int nt = sec->target + drow * cols, col = sec->target % cols;

            if (nt >= 0 && nt < sec->n) {
                sec->target = nt;
            } else if (drow > 0 && sec->target / cols < (sec->n - 1) / cols) {
                sec->target = sec->n - 1;       /* a short last row: its last tile */
            } else {
                for (s = ui_tv_act + drow; s >= 0 && s < 4; s += drow)
                    if (ui_tv_sec[s].n > 0) {
                        UiTvSec *o = &ui_tv_sec[s];
                        int oc = FFMAX(ui_tv_lcols[s], 1);

                        ui_tv_act = s;
                        o->target = drow > 0 ? FFMIN(col, o->n - 1) : FFMIN(((o->n - 1) / oc) * oc + col, o->n - 1);
                        break;
                    }
            }
        }
    } else {
        int cols = FFMAX(ui_tv_lcols[4], 1), nf = ui_tv_focus;

        if (dcol)
            nf = av_clip(ui_tv_focus + dcol, 0, q_count - 1);
        if (drow) {
            int t = ui_tv_focus + drow * cols;

            if (t >= 0 && t < q_count)
                nf = t;
            else if (drow > 0 && ui_tv_focus / cols < (q_count - 1) / cols)
                nf = q_count - 1;
        }
        ui_tv_focus = nf;
    }
}

static void ui_tv_step(VideoState *is, int dcol, int drow)
{
    ui_tv_moving = 1;
    if (ui_sf_active(is)) {                     /* v57: in the Stripfilm view the arrow keys move the strip (v78: Up and Down too) */
        if (dcol || drow)
            ui_sf_scroll(is, dcol ? dcol : drow);
        return;
    }
    if (cfg_tv_list) {                          /* v74: the List view has its own steps */
        ui_tv_list_step(dcol, drow);
        is->force_refresh = 1;
        return;
    }
    if (ui_tv_q[0]) {                           /* searching: along a section, or to the next section that has something */
        UiTvSec *sec = &ui_tv_sec[ui_tv_act];
        int s;

        if (dcol && sec->n > 0)
            sec->target = av_clip(sec->target + dcol, 0, sec->n - 1);
        for (s = ui_tv_act + drow; drow && s >= 0 && s < 4; s += drow)
            if (ui_tv_sec[s].n > 0) {
                ui_tv_act = s;
                break;
            }
    } else {                                    /* browsing: the row ends where it ends, up and down keep the column */
        int R, L, row, col;

        ui_tv_dims(is, &R, &L);
        row = ui_tv_focus / L;
        col = ui_tv_focus % L;
        if (dcol)
            col = av_clip(col + dcol, 0, L - 1);
        if (drow)
            row = av_clip(row + drow, 0, R - 1);
        ui_tv_focus = av_clip(row * L + col, 0, q_count - 1);
    }
    is->force_refresh = 1;
}

static void ui_tv_size_step(VideoState *is, int d);   /* v78: Ctrl + / Ctrl - in the List view */

static int ui_tv_key(VideoState *is, SDL_Event *ev)
{
    SDL_Keycode k = ev->key.keysym.sym;
    const char *p;

    if (!ui_tv_cap(is) || ui_menu_open || ui_prefs_open || ui_q_open || ui_info_open || ui_ctx_open)
        return 0;
    if (cfg_tv_list && !ui_sf_active(is) && (ev->key.keysym.mod & KMOD_CTRL) &&
        !(ev->key.keysym.mod & (KMOD_ALT | KMOD_GUI))) {       /* v78: Ctrl + / Ctrl - set the size of the List view tiles */
        int d = (k == SDLK_PLUS || k == SDLK_KP_PLUS || k == SDLK_EQUALS) ? 1 :
                (k == SDLK_MINUS || k == SDLK_KP_MINUS || k == SDLK_UNDERSCORE) ? -1 : 0;

        if (d) {
            ui_wake();
            ui_tv_size_step(is, d);
            return 1;
        }
    }
    if ((ev->key.keysym.mod & (KMOD_CTRL | KMOD_ALT | KMOD_GUI)) || (k >= SDLK_F1 && k <= SDLK_F12))
        return 0;
    ui_wake();
    if (ui_tvc_open || ui_tvp_open) {           /* v39: the menu of a tile: any key closes it, Esc is used up by that (v74: also the menu of the small tiles) */
        ui_tvc_open = 0;
        ui_tvp_open = 0;
        if (k == SDLK_ESCAPE)
            return 1;
    }
    switch (k) {
    case SDLK_ESCAPE:                           /* Esc closes the search, Esc again closes the view */
        if (ui_tv_q[0] || ui_tv_searching) {
            ui_tv_q[0] = 0;
            ui_tv_searching = 0;
            ui_tv_search();
            ui_tv_moving = 1;
        } else if (!ui_sf_step_back(is)) {      /* v63: from the tiles of all over a video Esc goes to the strip */
            ui_tv_exit(is);
        }
        return 1;
    case SDLK_TAB:
        if (!ui_sf_step_back(is))
            ui_tv_exit(is);
        return 1;
    case SDLK_RETURN:
    case SDLK_KP_ENTER:
        p = ui_tv_q[0] ? ui_tv_sel_path() :
            ui_sf_active(is) ? q_items[av_clip((int)floor(ui_sf_target + 0.5), 0, q_count - 1)] :
            q_items[av_clip(ui_tv_focus, 0, q_count - 1)];
        ui_tv_play(is, p);
        return 1;
    case SDLK_BACKSPACE: {
        size_t n = strlen(ui_tv_q);

        if (ui_sf_active(is))                   /* v68: the Stripfilm view has no search: the key does what it does everywhere */
            return 0;
        if (n > 0) {
            do
                n--;
            while (n > 0 && ((unsigned char)ui_tv_q[n] & 0xC0) == 0x80);
            ui_tv_q[n] = 0;
            ui_tv_search();
            ui_tv_moving = 1;
        }
        return 1;
    }
    case SDLK_LEFT:
        ui_tv_step(is, -1, 0);
        return 1;
    case SDLK_RIGHT:
        ui_tv_step(is, 1, 0);
        return 1;
    case SDLK_UP:
        ui_tv_step(is, 0, -1);                 /* v78: in the strip Up steps to the previous tile; it no longer opens the tiles of all */
        return 1;
    case SDLK_DOWN:
        ui_tv_step(is, 0, 1);                   /* v78: in the strip Down steps to the next tile */
        return 1;
    case SDLK_HOME:
        ui_tv_step(is, -100000, 0);
        return 1;
    case SDLK_END:
        ui_tv_step(is, 100000, 0);
        return 1;
    case SDLK_SPACE:
        if (ui_sf_active(is))                   /* v68: in the Stripfilm view Space is the player's key, as chosen in settings.conf */
            return 0;
        if (!ui_tv_q[0])
            toggle_pause(is);                   /* nothing typed: Space still pauses */
        return 1;
    default:
        if (ui_sf_active(is))                   /* v68: every other key works as it does with the view closed (no search from here) */
            return 0;
        return 1;                               /* the letters belong to the search (they arrive as text) */
    }
}

static int ui_tv_text(VideoState *is, const char *t)
{
    size_t n = strlen(ui_tv_q), m = strlen(t);

    if (!ui_tv_cap(is) || ui_menu_open || ui_prefs_open || ui_q_open || ui_info_open || ui_ctx_open)
        return 0;
    if (ui_sf_active(is))
        return 0;                               /* v68: typing in the Stripfilm view is no search (the tiles of all have it) */
    ui_tvp_open = 0;                            /* v74 */
    if (!n && t[0] == ' ')
        return 1;                               /* v65: the Space key pauses (that is done by the key); its typed space is not a search, so the view stays */
    if (ui_sf_mode)
        ui_sf_level(is, 2);                     /* v57: the search lives in the tiles of all */
    if (n + m >= sizeof(ui_tv_q) - 1)
        return 1;
    memcpy(ui_tv_q + n, t, m + 1);
    ui_tv_searching = 1;
    ui_tv_search();
    ui_tv_moving = 1;
    return 1;
}

/* Swipes (v38). ui_wheel_action decides who gets a swipe (the Scroll action preference, and the bars); these are the parts that
   belong to the tiled view. ay is already turned the right way round: a negative ay is fingers moving up. */
static int64_t ui_tv_gest_until = 0;            /* the end of the swipe that opened the view keeps coming for a moment: it moves nothing */

static int ui_tv_sec_at(int y)                  /* the section (while searching) that has the height y, or -1 */
{
    int s;

    for (s = 0; s < 4; s++)
        if (y >= ui_tv_secy[s][0] && y < ui_tv_secy[s][1])
            return s;
    return -1;
}

/* Sideways: browsing, every row moves together. Searching, the section the mouse is resting on moves, on its own. */
static void ui_tv_swipe_x(VideoState *is, double ax)
{
    static double acc = 0.0;
    static int64_t last = 0;
    int64_t now = av_gettime_relative();
    int steps;

    if (ui_sf_active(is)) {                     /* v57: the strip moves, the video that plays stays */
        ui_sf_scroll(is, ax * UI_SF_SWIPE);
        return;
    }
    if (now - last > 300000 || ax * acc < 0.0)
        acc = 0.0;
    last = now;
    acc += ax;
    steps = (int)acc;
    if (!steps)
        return;
    acc -= steps;
    if (ui_tv_q[0]) {
        int mx, my, s;

        SDL_GetMouseState(&mx, &my);
        s = ui_tv_sec_at(my);
        if (s >= 0 && ui_tv_sec[s].n > 0)
            ui_tv_act = s;
    }
    ui_tv_step(is, steps, 0);
}

/* Fingers down: the view closes (animated, like Esc). Up and down no longer move tiles: the arrow keys do. */
static void ui_tv_swipe_y(VideoState *is, double ay)
{
    static double acc = 0.0;
    static int64_t last = 0;
    static int lock = 0;
    int64_t now = av_gettime_relative();

    if (now < ui_tv_gest_until)
        return;
    if (now - last > 250000) {
        acc = 0.0;
        lock = 0;
    }
    last = now;
    acc += ay;
    if (!lock && acc * UI_TV_UP_SIGN <= -1.2) {
        lock = 1;
        ui_tv_gest_until = now + 700000;
        ui_tv_exit(is);
        is->force_refresh = 1;
    }
}

/* Fingers up (the Navigation choice) with the view closed: it opens. Returns 1 if the swipe was up. */
static int ui_tv_swipe_open(VideoState *is, double ay)
{
    static double acc = 0.0;
    static int64_t last = 0;
    int64_t now = av_gettime_relative();

    if (ay * UI_TV_UP_SIGN <= 0.0)
        return 0;                               /* down: nothing to do while the view is closed */
    if (now - last > 250000)
        acc = 0.0;
    last = now;
    acc += FFABS(ay);
    if (now >= ui_tv_gest_until && acc >= 1.0) {
        acc = 0.0;
        ui_tv_gest_until = now + 700000;
        ui_tv_enter(is);
    }
    return 1;
}

/* ---- drawing ---- */
static void ui_tv_theme(int *r, int *g, int *b)
{
    *r = FFMIN(255, cfg_bar_r + 55);
    *g = FFMIN(255, cfg_bar_g + 55);
    *b = FFMIN(255, cfg_bar_b + 55);
}

/* A soft glow in the bar color behind a tile: a fan that is strongest in the middle and nothing at the rim */
static void ui_tv_glow(double cx, double cy, double rx, double ry, int a)
{
    enum { N = 36 };
    SDL_Vertex v[N + 2];
    int idx[N * 3], k, r, g, b;

    if (a <= 2)
        return;
    r = cfg_bar_r;
    g = cfg_bar_g;
    b = cfg_bar_b;
    v[0].position.x = (float)cx;
    v[0].position.y = (float)cy;
    v[0].color.r = (Uint8)r;
    v[0].color.g = (Uint8)g;
    v[0].color.b = (Uint8)b;
    v[0].color.a = (Uint8)av_clip(a, 0, 255);
    v[0].tex_coord.x = v[0].tex_coord.y = 0.0f;
    for (k = 0; k <= N; k++) {
        double an = k * 6.28318530718 / N;

        v[k + 1].position.x = (float)(cx + cos(an) * rx);
        v[k + 1].position.y = (float)(cy + sin(an) * ry);
        v[k + 1].color = v[0].color;
        v[k + 1].color.a = 0;
        v[k + 1].tex_coord.x = v[k + 1].tex_coord.y = 0.0f;
    }
    for (k = 0; k < N; k++) {
        idx[k * 3] = 0;
        idx[k * 3 + 1] = k + 1;
        idx[k * 3 + 2] = k + 2;
    }
    SDL_RenderGeometry(renderer, NULL, v, N + 2, idx, N * 3);
}

/* A title with the matched letters in the bar color. It is cut with "..." to fit max_w (the letters that are kept keep their color). */
static void ui_tv_label(const char *name, const unsigned char *hl, int px, int cx, int cy, int max_w, int a)
{
    char s[320], pre[320];
    unsigned char h[320];
    int n = (int)strlen(name), lo, hi, i, j, x0, tr, tg, tb;

    if (n > 300)
        n = 300;
    memcpy(s, name, n);
    s[n] = 0;
    memset(h, 0, sizeof(h));
    if (hl)
        memcpy(h, hl, FFMIN(n, UI_TV_HL));
    if (ui_text_width(s, px) > max_w) {         /* binary search for how much fits with the dots */
        lo = 0;
        hi = n;
        while (lo < hi) {
            int mid = (lo + hi + 1) / 2, keep = mid;

            while (keep > 0 && ((unsigned char)s[keep] & 0xC0) == 0x80)
                keep--;
            memcpy(pre, s, keep);
            memcpy(pre + keep, "...", 4);
            if (ui_text_width(pre, px) <= max_w)
                lo = mid;
            else
                hi = mid - 1;
        }
        while (lo > 0 && ((unsigned char)s[lo] & 0xC0) == 0x80)
            lo--;
        memcpy(s + lo, "...", 4);
        for (i = lo; i < lo + 3; i++)
            h[i] = 0;
        n = lo + 3;
    }
    ui_tv_theme(&tr, &tg, &tb);
    x0 = cx - ui_text_width(s, px) / 2;
    for (i = 0; i < n; i = j) {
        char seg[320];
        int xo = 0;

        for (j = i; j < n && h[j] == h[i]; j++)
            ;
        memcpy(seg, s + i, j - i);
        seg[j - i] = 0;
        if (i > 0) {
            memcpy(pre, s, i);
            pre[i] = 0;
            xo = ui_text_width(pre, px);
        }
        if (h[i])
            ui_label(x0 + xo, cy, seg, px, tr, tg, tb, a);
        else
            ui_label(x0 + xo, cy, seg, px, 255, 255, 255, a * 70 / 100);
    }
}

/* v73: a rounded ring that fills the edge of t (rr = the radius of its outer corner, th = its width) */
static void ui_tile_ring(const SDL_Rect *t, int rr, int th)
{
    int row;

    rr = av_clip(rr, 0, FFMIN(t->w, t->h) / 2);
    for (row = 0; row < t->h; row++) {
        double e = FFMIN(row + 0.5, t->h - row - 0.5);
        int io = e < rr ? (int)(rr - sqrt((double)rr * rr - (rr - e) * (rr - e)) + 0.5) : 0, ii = th;
        SDL_Rect a;

        a.y = t->y + row;
        a.h = 1;
        if (row < th || row >= t->h - th) {
            a.x = t->x + io;
            a.w = t->w - 2 * io;
            if (a.w > 0)
                SDL_RenderFillRect(renderer, &a);
            continue;
        }
        if (rr - th > 0 && e - th < rr - th)
            ii = th + (int)((rr - th) - sqrt((double)(rr - th) * (rr - th) - ((rr - th) - (e - th)) * ((rr - th) - (e - th))) + 0.5);
        if (ii <= io)
            ii = io + 1;
        a.x = t->x + io;
        a.w = ii - io;
        if (a.w > 0)
            SDL_RenderFillRect(renderer, &a);
        a.x = t->x + t->w - ii;
        SDL_RenderFillRect(renderer, &a);
    }
}

/* v73: the highlight of a small tile: a thick light frame with a dark halo, just outside the tile, with the tile's own corners
   (the radius is the one ui_tv_tile gives the picture, so it follows the roundness setting) */
static void ui_tile_frame(const SDL_Rect *tile, int a)
{
    int rr = (int)(av_clip(FFMIN(tile->w, tile->h) / 11, 0, FFMIN(tile->w, tile->h) / 2) * ui_round_k() + 0.5);
    int th = av_clip(FFMIN(tile->w, tile->h) / 80, 3, 5), g = 2, hl = 3;
    SDL_Rect o = { tile->x - g - th, tile->y - g - th, tile->w + 2 * (g + th), tile->h + 2 * (g + th) };
    SDL_Rect h = { o.x - hl, o.y - hl, o.w + 2 * hl, o.h + 2 * hl };
    SDL_BlendMode bm = SDL_BLENDMODE_BLEND;

    a = av_clip(a, 0, 255);
    SDL_GetRenderDrawBlendMode(renderer, &bm);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 90 * a / 255);
    ui_tile_ring(&h, rr + g + th + hl, hl);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 150 * a / 255);
    ui_tile_ring(&o, rr + g + th, th);
    SDL_SetRenderDrawBlendMode(renderer, bm);
}

/* The tile of a file (a picture of its own shape, or the file icon), flat with rounded corners and a soft shadow */
static void ui_tv_tile(const char *path, const SDL_Rect *t, int al, int md)
{
    SDL_Texture *tex;
    int cw = 0, ch = 0;

    tex = ui_cov_native(path, &cw, &ch);
    if (!tex)
        tex = ui_cov_get(path, &cw, &ch);
    if (tex)                                    /* v47: the shadow has the same rounded corners as the tile */
        ui_tile_shadow(tex, t, al, 0.0, FFMIN(t->w, t->h) / 11);
    else
        tex = ui_flow_icon();
    if (tex)
        ui_flow_quad_round(tex, t, al, md, 0.0, FFMIN(t->w, t->h) / 11);
}

/* ---- v39: a video tile plays (picture only, at the video's own rate) while the mouse rests on it ----
   One thread decodes the one file that is wanted, scales it to at most 512 px and hands the newest picture over. Nothing else is
   decoded, so it stays light. It stops by itself when the view has not asked for a picture for 2 seconds. */
#define UI_PV_SIDE 512

typedef struct {
    SDL_Thread *th;
    SDL_mutex *mu;
    SDL_cond *cv;
    volatile int quit;
    volatile int gen;                           /* changes with every new request */
    char want[4096];                            /* the file that is wanted ("" = none) */
    char dead[4096];                            /* a file that could not be played: it is not tried again at once */
    uint8_t *pix;                               /* the newest picture (RGBA) */
    int w, h, fresh, cgen;                      /* its size; 1 = not yet in the texture; the request it belongs to */
    int64_t last_get;                           /* when the view last asked for it */
    SDL_Texture *tex;
    int tex_w, tex_h;
} UiPv;

static UiPv ui_pv;

static int ui_pv_gone(int gen)
{
    return ui_pv.quit || ui_pv.gen != gen;
}

/* Plays the file until it is not wanted any more. Returns 1 if the file could not be played. */
static int ui_pv_run(const char *path, int gen)
{
    AVFormatContext *ic = NULL;
    AVCodecContext *cc = NULL;
    const AVCodec *codec = NULL;
    AVFrame *fr = NULL;
    AVPacket *pkt = NULL;
    struct SwsContext *sws = NULL;
    AVDictionary *opts = NULL;
    uint8_t *buf = NULL;
    double tb, dar, last_pts = 0.0, pts0;
    int64_t wall0 = 0;
    int vs, tw, th, i, failed = 1, shown = 0, restarts = 0;

    av_dict_set(&opts, "probesize", "2000000", 0);
    av_dict_set(&opts, "analyzeduration", "1000000", 0);
    if (avformat_open_input(&ic, path, NULL, &opts) < 0) {
        av_dict_free(&opts);
        return 1;
    }
    av_dict_free(&opts);
    if (avformat_find_stream_info(ic, NULL) < 0)
        goto end;
    vs = av_find_best_stream(ic, AVMEDIA_TYPE_VIDEO, -1, -1, &codec, 0);
    if (vs < 0 || !codec || (ic->streams[vs]->disposition & AV_DISPOSITION_ATTACHED_PIC))
        goto end;
    cc = avcodec_alloc_context3(codec);
    if (!cc || avcodec_parameters_to_context(cc, ic->streams[vs]->codecpar) < 0)
        goto end;
    cc->thread_count = 2;
    cc->skip_loop_filter = AVDISCARD_ALL;       /* a small picture: the loop filter is not worth the time */
    cc->flags2 |= AV_CODEC_FLAG2_FAST;
    if (avcodec_open2(cc, codec, NULL) < 0)
        goto end;
    for (i = 0; i < (int)ic->nb_streams; i++)
        if (i != vs)
            ic->streams[i]->discard = AVDISCARD_ALL;
    if (cc->width <= 0 || cc->height <= 0)
        goto end;
    {
        AVRational sar = av_guess_sample_aspect_ratio(ic, ic->streams[vs], NULL);

        dar = (double)cc->width / cc->height * (sar.num > 0 && sar.den > 0 ? av_q2d(sar) : 1.0);
    }
    if (dar >= 1.0) {
        tw = UI_PV_SIDE;
        th = (int)(UI_PV_SIDE / dar);
    } else {
        th = UI_PV_SIDE;
        tw = (int)(UI_PV_SIDE * dar);
    }
    tw = FFMAX(tw & ~1, 2);
    th = FFMAX(th & ~1, 2);
    fr = av_frame_alloc();
    pkt = av_packet_alloc();
    buf = av_malloc((size_t)tw * th * 4);
    if (!fr || !pkt || !buf)
        goto end;
    tb = av_q2d(ic->streams[vs]->time_base);
    failed = 0;

    while (!ui_pv_gone(gen) && restarts < 4) {
        int ret;
        double dur = ic->duration > 0 ? ic->duration / (double)AV_TIME_BASE : 0.0;
        int64_t from = (dur > 12.0 ? (int64_t)(dur * 0.25 * AV_TIME_BASE) : 0) + (ic->start_time != AV_NOPTS_VALUE ? ic->start_time : 0);

        if (av_seek_frame(ic, -1, from, AVSEEK_FLAG_BACKWARD) < 0)
            av_seek_frame(ic, -1, 0, AVSEEK_FLAG_BACKWARD);
        avcodec_flush_buffers(cc);
        pts0 = -1.0;
        restarts++;
        for (;;) {
            if (ui_pv_gone(gen))
                break;
            if (av_gettime_relative() - ui_pv.last_get > 2000000)
                goto end;                       /* nobody is looking */
            ret = av_read_frame(ic, pkt);
            if (ret < 0)
                break;                          /* the end: from the start again */
            if (pkt->stream_index != vs) {
                av_packet_unref(pkt);
                continue;
            }
            ret = avcodec_send_packet(cc, pkt);
            av_packet_unref(pkt);
            if (ret < 0 && ret != AVERROR(EAGAIN))
                continue;
            while (!ui_pv_gone(gen) && avcodec_receive_frame(cc, fr) >= 0) {
                int64_t now = av_gettime_relative(), target;
                double pts = fr->best_effort_timestamp == AV_NOPTS_VALUE ? last_pts + 0.04 : fr->best_effort_timestamp * tb;
                uint8_t *dst[4] = { buf, NULL, NULL, NULL };
                int ls[4] = { tw * 4, 0, 0, 0 };

                last_pts = pts;
                if (pts0 < 0.0 || pts < pts0 - 0.5) {
                    pts0 = pts;
                    wall0 = now;
                }
                target = wall0 + (int64_t)((pts - pts0) * 1000000.0);
                if (now > target + 250000) {    /* behind: this picture is skipped, and the clock starts again if it is far behind */
                    if (now > target + 1000000) {
                        pts0 = pts;
                        wall0 = now;
                    }
                    av_frame_unref(fr);
                    continue;
                }
                while (!ui_pv_gone(gen) && (now = av_gettime_relative()) < target)
                    av_usleep((unsigned)FFMIN(target - now, 4000));
                if (ui_pv_gone(gen)) {
                    av_frame_unref(fr);
                    break;
                }
                sws = sws_getCachedContext(sws, fr->width, fr->height, (enum AVPixelFormat)fr->format, tw, th, AV_PIX_FMT_RGBA,
                                           SWS_FAST_BILINEAR, NULL, NULL, NULL);
                if (!sws) {
                    av_frame_unref(fr);
                    failed = 1;
                    goto end;
                }
                sws_scale(sws, (const uint8_t * const *)fr->data, fr->linesize, 0, fr->height, dst, ls);
                av_frame_unref(fr);
                SDL_LockMutex(ui_pv.mu);
                if (ui_pv.gen == gen) {
                    memcpy(ui_pv.pix, buf, (size_t)tw * th * 4);
                    ui_pv.w = tw;
                    ui_pv.h = th;
                    ui_pv.fresh = 1;
                    ui_pv.cgen = gen;
                }
                SDL_UnlockMutex(ui_pv.mu);
                shown = 1;
                restarts = 0;
            }
        }
    }
    if (!shown)
        failed = 1;
end:
    sws_freeContext(sws);
    av_free(buf);
    av_packet_free(&pkt);
    av_frame_free(&fr);
    avcodec_free_context(&cc);
    avformat_close_input(&ic);
    return failed;
}

static int ui_pv_thread(void *arg)
{
    char path[4096];
    int gen, failed;

    (void)arg;
    for (;;) {
        SDL_LockMutex(ui_pv.mu);
        while (!ui_pv.quit && !ui_pv.want[0])
            SDL_CondWait(ui_pv.cv, ui_pv.mu);
        if (ui_pv.quit) {
            SDL_UnlockMutex(ui_pv.mu);
            return 0;
        }
        snprintf(path, sizeof(path), "%s", ui_pv.want);
        gen = ui_pv.gen;
        SDL_UnlockMutex(ui_pv.mu);
        failed = ui_pv_run(path, gen);
        SDL_LockMutex(ui_pv.mu);
        if (ui_pv.gen == gen) {                 /* it ended by itself: wait for the next request */
            ui_pv.want[0] = 0;
            if (failed)
                snprintf(ui_pv.dead, sizeof(ui_pv.dead), "%s", path);
        }
        SDL_UnlockMutex(ui_pv.mu);
    }
}

/* path = the file to play, NULL = stop */
static void ui_pv_request(const char *path)
{
    if (!ui_pv.mu) {
        if (!path)
            return;
        ui_pv.mu = SDL_CreateMutex();
        ui_pv.cv = SDL_CreateCond();
        ui_pv.pix = av_malloc((size_t)UI_PV_SIDE * UI_PV_SIDE * 4);
        if (!ui_pv.mu || !ui_pv.cv || !ui_pv.pix)
            return;
        ui_pv.th = SDL_CreateThread(ui_pv_thread, "ffplay-custom preview", NULL);
        if (!ui_pv.th) {
            ui_pv.mu = NULL;                    /* no thread: no previews (a later try starts again) */
            return;
        }
        SDL_DetachThread(ui_pv.th);
    }
    SDL_LockMutex(ui_pv.mu);
    if (!path) {
        if (ui_pv.want[0]) {
            ui_pv.want[0] = 0;
            ui_pv.gen++;
        }
    } else if (strcmp(path, ui_pv.want) && strcmp(path, ui_pv.dead)) {
        snprintf(ui_pv.want, sizeof(ui_pv.want), "%s", path);
        ui_pv.dead[0] = 0;
        ui_pv.gen++;
        ui_pv.fresh = 0;
        ui_pv.last_get = av_gettime_relative();
        SDL_CondSignal(ui_pv.cv);
    }
    SDL_UnlockMutex(ui_pv.mu);
}

/* The texture of the picture that plays for this file, or NULL if it is not the one that is wanted (or has no picture yet) */
static SDL_Texture *ui_pv_get(const char *path, int *w, int *h)
{
    SDL_Texture *t = NULL;

    if (!ui_pv.mu || !path)
        return NULL;
    SDL_LockMutex(ui_pv.mu);
    if (ui_pv.want[0] && !strcmp(path, ui_pv.want)) {
        ui_pv.last_get = av_gettime_relative();
        if (ui_pv.cgen == ui_pv.gen && ui_pv.w > 0 && ui_pv.h > 0) {
            if (!ui_pv.tex || ui_pv.tex_w != ui_pv.w || ui_pv.tex_h != ui_pv.h) {
                if (ui_pv.tex)
                    SDL_DestroyTexture(ui_pv.tex);
                ui_pv.tex = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_RGBA32, SDL_TEXTUREACCESS_STREAMING, ui_pv.w, ui_pv.h);
                ui_pv.tex_w = ui_pv.w;
                ui_pv.tex_h = ui_pv.h;
                ui_pv.fresh = 1;
                if (ui_pv.tex)
                    SDL_SetTextureBlendMode(ui_pv.tex, SDL_BLENDMODE_BLEND);
            }
            if (ui_pv.tex && ui_pv.fresh) {
                SDL_UpdateTexture(ui_pv.tex, NULL, ui_pv.pix, ui_pv.w * 4);
                ui_pv.fresh = 0;
            }
            if (ui_pv.tex) {
                t = ui_pv.tex;
                *w = ui_pv.w;
                *h = ui_pv.h;
            }
        }
    }
    SDL_UnlockMutex(ui_pv.mu);
    return t;
}

static int ui_tv_is_playing(const char *path)
{
    return path && q_pos >= 0 && q_pos < q_count && !strcmp(path, q_items[q_pos]);
}

typedef struct {
    int sec;                                    /* -1 = the queue itself, 0 to 2 = the matches of a section */
    int first, count;                           /* the queue numbers of the row (sec -1), or 0 and the number of matches */
    double pos;                                 /* the column in the focus place */
    int cx, cy, sw, sh;                         /* where the focus tile sits, and the size of the box a tile is fitted into */
    double rowd;                                /* how far this row is from the row in focus (0 = in focus) */
    int64_t born;
    int sm;                                     /* a small window: smaller titles */
    double pitch;                               /* v67: pixels from one tile's middle to the next (0 = the old sw * 1.08) */
} UiTvRow;

typedef struct {
    double d;
    int c;
} UiTvOrd;

static int ui_tv_ord_cmp(const void *a, const void *b)
{
    double x = ((const UiTvOrd *)a)->d, y = ((const UiTvOrd *)b)->d;

    return x < y ? 1 : x > y ? -1 : 0;
}

static const char *ui_tv_row_path(const UiTvRow *R, int c)
{
    if (R->sec < 0)
        return q_items[R->first + c];
    return ui_tv_sec[R->sec].h[c].path;
}

static void ui_tv_row_draw(VideoState *is, const UiTvRow *R, int hov_sec, int hov_item, double dt, int64_t now, double ep)
{
    UiTvOrd ord[128];
    double ucen[130], upos = R->pos;            /* v66: where the tiles are, in the room of a video tile (a song is half of one) */
    int no = 0, k0, k1, c, o, W = is->width, vm = ui_flow_vmode, K, mix = R->sec < 0 && ui_tv_mixed();
    double pitch = R->pitch > 0.0 ? R->pitch : R->sw * 1.08;     /* v67: set by the caller, closer than before */

    K = (int)(W / (2.0 * pitch)) + 3;
    if (mix)
        K *= 2;                                 /* v66: songs are half as wide: twice as many tiles are in sight */
    k0 = FFMAX((int)floor(R->pos) - K, 0);
    k1 = FFMIN((int)ceil(R->pos) + 2 * K, R->count - 1);     /* v39: a row that starts at the far left shows more tiles to the right */
    if (k1 - k0 > 126)
        k1 = k0 + 126;
    if (mix) {                                  /* v66: the middle of every tile, counted in video tiles; the focus is placed the same way */
        double u = 0.0, ca = 0.0, cb = 0.0;
        int a = FFMAX((int)floor(R->pos), 0), b = FFMIN((int)ceil(R->pos), R->count - 1), j;

        for (j = 0; j <= k1; j++) {
            double w = ui_tv_aud(R->first + j) ? 0.5 : 1.0;

            if (j >= k0)
                ucen[j - k0] = u + w / 2.0;
            if (j == a)
                ca = u + w / 2.0;
            if (j == b)
                cb = u + w / 2.0;
            u += w;
        }
        upos = ca + (cb - ca) * (R->pos - a);
    }
    for (c = k0; c <= k1 && no < 128; c++) {
        double dc = mix ? ucen[c - k0] - upos : c - R->pos, dce = dc, d;

        if (R->sec < 0 && R->rowd > 0.0) {      /* v39: the shift to the far left (see below) moves the tile, so its size and brightness follow */
            double pmax = W / 2.0 / pitch - 0.6;

            if (pmax > 0.0 && upos < pmax)
                dce -= (pmax - upos) * FFMIN(R->rowd, 1.0);
        }
        d = sqrt(dce * dce + (1.15 * R->rowd) * (1.15 * R->rowd));

        ord[no].d = d;
        ord[no].c = c;
        no++;
    }
    qsort(ord, no, sizeof(ord[0]), ui_tv_ord_cmp);              /* the far ones first, the one in focus on top */
    for (o = 0; o < no; o++) {
        int c = ord[o].c, item = R->sec < 0 ? R->first + c : c, play, nw, nh, al, md, tx, ty, ti, la, aud;
        double d = ord[o].d, dc = mix ? ucen[c - k0] - upos : c - R->pos, sc, x, en, ease, x1, lf, goal, asp, bw, bh, href;
        const char *path = ui_tv_row_path(R, c);
        SDL_Texture *ptex;
        int pw = 0, ph = 0;
        const unsigned char *hl = R->sec >= 0 ? ui_tv_sec[R->sec].h[c].hl : NULL;
        SDL_Rect tile;
        char name[320];
        int px;

        if (!path)
            continue;
        play = ui_tv_is_playing(path);
        sc = 1.0 - 0.07 * (d < 1.0 ? d * d * (3.0 - 2.0 * d) : 1.0) - 0.02 * FFMIN(FFMAX(d - 1.0, 0.0), 4.0);     /* v71: the one in focus is only a little larger than the others */
        bw = R->sw * sc;
        bh = R->sh * sc;
        aud = mix && ui_tv_aud(item);
        href = FFMIN(bh, bw / (16.0 / 9.0));    /* v66: the height of a video tile (16:9) at this size */
        if (aud)
            bw *= 0.5;                          /* a song is half as wide as a video: two of them in the room of one */
        asp = (play && vm && ui_live_ok && ui_live_rect.h > 0) ? (double)ui_live_rect.w / ui_live_rect.h : ui_cov_aspect(path);
        ptex = play ? NULL : ui_pv_get(path, &pw, &ph);         /* v39: the picture that plays under the mouse */
        if (ptex && asp <= 0.0)
            asp = (double)pw / ph;
        if (asp <= 0.0) {
            nw = nh = (int)FFMIN(bw, bh);       /* a cover or a file icon is square */
        } else if (bw / bh > asp) {
            nh = (int)bh;
            nw = (int)(bh * asp);
        } else {
            nw = (int)bw;
            nh = (int)(bw / asp);
        }
        x = R->cx + dc * pitch + (dc < 0 ? -1.0 : 1.0) * FFMIN(fabs(dc), 1.0) * pitch * 0.05;
        if (R->sec < 0 && R->rowd > 0.0) {      /* v39: the rows that are not in focus start at the far left, until the focus has gone far enough */
            double pmax = W / 2.0 / pitch - 0.6;

            if (pmax > 0.0 && upos < pmax)
                x -= (pmax - upos) * pitch * FFMIN(R->rowd, 1.0);
        }
        if (vm && R->sec < 0 && !play)          /* over a video: the other tiles slide out from behind the one that plays */
            x = R->cx + (x - R->cx) * (0.55 + 0.45 * ep);
        en = (R->sec < 0 && vm) ? 1.0 : av_clipd(((now - R->born) / 1000000.0 - fabs(dc) * 0.05) / 0.45, 0.0, 1.0);
        if (en < 1.0)
            ui_tv_moving = 1;
        x1 = en - 1.0;
        ease = 1.0 + 2.70158 * x1 * x1 * x1 + 1.70158 * x1 * x1;                 /* eases out and overshoots a little */
        x += (1.0 - ease) * (dc < 0 ? -1.0 : 1.0) * W * 0.12;
        al = (int)(255 * av_clipd(1.05 - 0.17 * d, 0.5, 1.0) * av_clipd(1.0 - 0.25 * R->rowd, 0.78, 1.0));     /* v43: lighter than before, so they can be read */
        md = (int)(255 * av_clipd(1.0 - 0.12 * FFMIN(d, 2.5), 0.72, 1.0));
        if (vm && R->sec < 0 && !play)
            al = (int)(al * ep);                /* the other tiles fade in while the video shrinks */
        al = (int)(al * en);
        if (vm)
            al = (int)(al * ui_tile_p);         /* v59: the tiles come in with the second step (Stripfilm -> tiles of all) */
        ti = (int)(((R->sec + 1) * 1031 + item) % 4093);        /* v39: one slot for each tile */
        goal = (hov_sec == R->sec && hov_item == item) ? 1.0 : 0.0;
        lf = ui_tv_lift[ti];
        lf += (goal - lf) * (1.0 - exp(-dt * 14.0));
        if (fabs(goal - lf) < 0.004)
            lf = goal;
        else
            ui_tv_moving = 1;
        ui_tv_lift[ti] = lf;
        al += (int)((255 - al) * lf);           /* v39: the tile under the mouse brightens like the one that plays */
        md += (int)((255 - md) * lf);
        nw += (int)(nw * 0.05 * lf);
        nh += (int)(nh * 0.05 * lf);
        tile.w = nw;
        tile.h = nh;
        tile.x = (int)x - nw / 2;
        tile.y = R->cy + (int)((1.0 - ease) * 36.0) + (vm ? (int)((1.0 - ui_tile_p) * 36.0) : 0) - nh / 2 - (int)(6 * lf);
        if (aud && href > nh)
            tile.y += (int)((href - nh) / 2.0); /* v66: on the same bottom line as the videos, so the titles line up */
        md = FFMIN(255, md + (int)(40 * lf));
        if (tile.x + tile.w < -20 || tile.x > W + 20)
            continue;
        if (R->sec < 0 && ui_tv_slot_n < 96) {  /* v60: where this tile is: the tiles of the strip glide into these places */
            ui_tv_slot_i[ui_tv_slot_n] = item;
            ui_tv_slot_r[ui_tv_slot_n] = tile;
            ui_tv_slot_n++;
        }
        if (d < 0.6)                            /* a soft glow in the bar color behind the tile in focus, like the reference */
            ui_tv_glow(tile.x + tile.w / 2.0, tile.y + tile.h / 2.0, tile.w * 0.95, tile.h * 0.95,
                       (int)(120 * (1.0 - d / 0.6) * (((vm && R->sec < 0 && play) ? al * ep * ep : al) / 255.0)));
        if (play && vm && ui_live_ok) {         /* the video that plays now keeps playing in its tile */
            SDL_Rect lr = tile;

            if (ep < 1.0) {                     /* on its way between the full screen and its tile */
                lr.x = ui_live_rect.x + (int)((tile.x - ui_live_rect.x) * ep);
                lr.y = ui_live_rect.y + (int)((tile.y - ui_live_rect.y) * ep);
                lr.w = ui_live_rect.w + (int)((tile.w - ui_live_rect.w) * ep);
                lr.h = ui_live_rect.h + (int)((tile.h - ui_live_rect.h) * ep);
            }
            ui_tv_play_rect = tile;             /* v59: the large tile of the Stripfilm view moves into this one */
            ui_tv_play_w = W;
            ui_tv_play_h = is->height;
            ui_tv_play_at = now;
            if (ui_sf_p <= 0.004)               /* v60: while the Stripfilm layout is up its large tile is the one that moves here: never two of them */
                ui_flow_quad_round(ui_live_tex, &lr, al, md, 0.0, (int)(FFMIN(lr.w, lr.h) / 11.0 * ep));
        } else if (ptex) {                      /* it plays under the mouse */
            ui_flow_quad_round(ptex, &tile, al, md, 0.0, FFMIN(tile.w, tile.h) / 11);
            ui_tv_moving = 1;
        } else {
            ui_tv_tile(path, &tile, al, md);
        }
        {                                       /* v73: the frame on the tile in focus only (not on the one under the mouse), thick, with the tile's own corners */
            double fw = (R->sec < 0 || R->sec == ui_tv_act) && d < 0.6 ? 1.0 - d / 0.6 : 0.0;
            int fa = (int)(255 * fw * (((vm && R->sec < 0 && play) ? al * ep * ep : al) / 255.0));

            if (fa > 4)
                ui_tile_frame(&tile, fa);
        }
        ui_tv_name(path, name, sizeof(name));
        if (aud || (R->sec < 0 && ui_tv_aud(item)))
            ui_tv_song(name);                   /* v66: only the title of the song (v71: also in a queue of songs only) */
        px = aud ? (d < 0.6 ? (R->sm ? 13 : 16) : (R->sm ? 11 : 12)) : (d < 0.6 ? (R->sm ? 16 : 19) : (R->sm ? 12 : 14));
        tx = tile.x + tile.w / 2;
        ty = tile.y + tile.h + (d < 0.6 ? 20 : 16);
        la = (vm && R->sec < 0 && play) ? (int)(al * ep * ep) : al;     /* v43: over a video the title goes with the video growing back */
        if (play) {                             /* the dot of the item that plays, before its title */
            SDL_Rect pdot;
            int tw = ui_text_width(name, px);

            pdot.w = 7;
            pdot.h = 7;
            pdot.x = tx - FFMIN(tw, aud ? (int)(pitch * 0.45) : (int)(pitch * 1.4)) / 2 - 14;
            pdot.y = ty - 3;
            SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255),
                                   av_clip(cfg_bar_b + 40, 0, 255), (int)(235 * la / 255.0));
            ui_pill(&pdot);
        }
        ui_tv_label(name, hl, px, tx, ty, aud ? (int)(pitch * 0.47) : mix ? (int)(pitch * 0.98) : (int)(pitch * (d < 0.6 ? 1.9 : 0.96)),
                    (int)(la * (d < 0.6 ? 1.0 : 0.75 + 0.25 * lf)));
        if (ui_tvh_n < UI_TVH_MAX) {
            ui_tvh[ui_tvh_n].r.x = tile.x;
            ui_tvh[ui_tvh_n].r.y = tile.y;
            ui_tvh[ui_tvh_n].r.w = tile.w;
            ui_tvh[ui_tvh_n].r.h = tile.h + 30;
            ui_tvh[ui_tvh_n].sec = R->sec;
            ui_tvh[ui_tvh_n].item = item;
            ui_tvh_n++;
        }
    }
}

static int ui_tv_hit_at(int x, int y, int *sec, int *item)
{
    int i;

    {                                           /* v76: the floating controls are over the tiles: nothing is hit through them */
        const SDL_Rect *fr[3] = { &ui_tv_sbox, &ui_tv_pbtn, &ui_tv_zbtn };
        const int on[3] = { ui_tv_sbox_ok, ui_tv_pbtn_ok, ui_tv_zbtn_ok };

        for (i = 0; i < 3; i++)
            if (on[i] && x >= fr[i]->x && x < fr[i]->x + fr[i]->w && y >= fr[i]->y && y < fr[i]->y + fr[i]->h)
                return 0;
    }
    for (i = ui_tvh_n - 1; i >= 0; i--) {       /* the last one drawn is the nearest */
        const SDL_Rect *r = &ui_tvh[i].r;

        if (x >= r->x && x < r->x + r->w && y >= r->y && y < r->y + r->h) {
            *sec = ui_tvh[i].sec;
            *item = ui_tvh[i].item;
            return 1;
        }
    }
    return 0;
}

/* v60: a tile with square corners from a texture that has see-through corners baked in (a cover, the file icon): the picture is
   cropped by a little more than those corners are deep, so no round corner shows in the Stripfilm view */
static void ui_sf_quad_sq(SDL_Texture *tex, const SDL_Rect *t, int al, int md)
{
    SDL_Vertex v[4];
    static const int idx[6] = { 0, 1, 2, 1, 3, 2 };
    const float in = 0.034f;
    int k;

    for (k = 0; k < 4; k++) {
        v[k].position.x = (float)(t->x + ((k & 1) ? t->w : 0));
        v[k].position.y = (float)(t->y + ((k & 2) ? t->h : 0));
        v[k].tex_coord.x = (k & 1) ? 1.0f - in : in;
        v[k].tex_coord.y = (k & 2) ? 1.0f - in : in;
        v[k].color.r = (Uint8)md;
        v[k].color.g = (Uint8)md;
        v[k].color.b = (Uint8)md;
        v[k].color.a = (Uint8)av_clip(al, 0, 255);
    }
    SDL_RenderGeometry(renderer, tex, v, 4, idx, 6);
}

/* v57: one tile of the Stripfilm view, in its own shape, fitted into the box bw x bh. side = -1 or 1: a tile that peeks out from
   behind the large one, its outer edge is "edge" pixels from the middle. live = the video that plays (its picture is the live one).
   Returns 1 if it is a preview that plays. */
static int ui_sf_put(const char *path, int live, double cx, double cy, double bw, double bh, int side, double edge,
                     int al, int md, int shadow, SDL_Rect *out)
{
    SDL_Texture *tex = NULL;
    int pw = 0, ph = 0, cw = 0, ch = 0, nw, nh, pv = 0, baked = 0;
    double asp = (live && ui_live_ok && ui_live_rect.h > 0) ? (double)ui_live_rect.w / ui_live_rect.h : ui_cov_aspect(path);

    if (!live)
        tex = ui_pv_get(path, &pw, &ph);        /* the picture that plays under the mouse */
    if (tex) {
        pv = 1;
        if (asp <= 0.0)
            asp = (double)pw / ph;
    }
    if (asp <= 0.0)
        nw = nh = (int)FFMIN(bw, bh);
    else if (bw / bh > asp) {
        nh = (int)bh;
        nw = (int)(bh * asp);
    } else {
        nw = (int)bw;
        nh = (int)(bw / asp);
    }
    out->w = FFMAX(nw, 2);
    out->h = FFMAX(nh, 2);
    if (side)
        cx += side * (edge - out->w / 2.0);
    out->x = (int)(cx - out->w / 2.0);
    out->y = (int)(cy - out->h / 2.0);
    if (live && ui_live_ok && ui_live_tex)
        tex = ui_live_tex;
    if (!tex) {
        tex = ui_cov_native(path, &cw, &ch);
        if (!tex) {
            baked = 1;                          /* a cover or the icon: its corners are in the picture */
            tex = ui_cov_get(path, &cw, &ch);
            if (!tex)
                tex = ui_flow_icon();
        }
    }
    if (!tex)
        return pv;
    if (shadow)
        ui_tile_shadow(tex, out, al, 0.0, 0);   /* v58: square corners, whatever the roundness setting is */
    if (baked)
        ui_sf_quad_sq(tex, out, al, md);        /* v60 */
    else
        ui_flow_quad_round(tex, out, al, md, 0.0, 0);
    return pv;
}

/* A rounded ring (thickness th) around a tile: the mark of the video that plays in the strip */
static av_unused void ui_sf_ring(const SDL_Rect *t, int rr, int th)
{
    int row;

    rr = 0;                                     /* v58: square corners */
    for (row = 0; row < t->h; row++) {
        double e = FFMIN(row + 0.5, t->h - row - 0.5);
        int io = e < rr ? (int)(rr - sqrt((double)rr * rr - (rr - e) * (rr - e)) + 0.5) : 0, ii = th;
        SDL_Rect a;

        if (row < th || row >= t->h - th) {
            a.x = t->x + io;
            a.y = t->y + row;
            a.w = t->w - 2 * io;
            a.h = 1;
            if (a.w > 0)
                SDL_RenderFillRect(renderer, &a);
            continue;
        }
        if (rr - th > 0 && e - th < rr - th)
            ii = th + (int)((rr - th) - sqrt((double)(rr - th) * (rr - th) - ((rr - th) - (e - th)) * ((rr - th) - (e - th))) + 0.5);
        if (ii <= io)
            ii = io + 1;
        a.y = t->y + row;
        a.h = 1;
        a.x = t->x + io;
        a.w = ii - io;
        if (a.w > 0)
            SDL_RenderFillRect(renderer, &a);
        a.x = t->x + t->w - ii;
        SDL_RenderFillRect(renderer, &a);
    }
}

/* v60: where the rows put the tile of this queue number (this frame or the last), if it is in sight */
static int ui_tv_slot_get(int item, SDL_Rect *r, int64_t now)
{
    int k;

    if (now - ui_tv_slot_at > 250000)
        return 0;
    for (k = 0; k < ui_tv_slot_n; k++)
        if (ui_tv_slot_i[k] == item) {
            *r = ui_tv_slot_r[k];
            return 1;
        }
    return 0;
}

static double ui_sf_smooth(double x)
{
    x = av_clipd(x, 0.0, 1.0);
    return x * x * (3.0 - 2.0 * x);
}

/* v60: the Stripfilm view and its transitions. The view has two springs (see ui_lv, ui_lay): how far it is open, and its layout.
   ui_sf_p = the layout (1 = Stripfilm), so (1 - ui_sf_p) is how far everything has glided towards the tiles of all.
   Drawn in two parts: this one is everything but the large tile (the title, the glass band, the strip, the tiles behind the large
   one). The large tile is drawn after the rows (ui_sf_draw_big), so it can move into the exact place of the small tile of the video.
   v61: the strip scrolls like v59: one plain glide, tiles of one size at one fixed spacing. No spring and no squeeze, so the
   tiles never overlap. */
static void ui_sf_draw(VideoState *is, double dt, int64_t now, double ep, int hs, int hi)
{
    int W = is->width, H = is->height, band_h, y0, y1, c0, k0, k1, K, dd, dn, tw, th, margin = 14;
    double fa = ui_sf_p * ep, aw, ah, asp, bwid, bhgt, pitch, sy, cy, half, cmin, cmax, bm = av_clipd(1.0 - ui_sf_p, 0.0, 1.0);
    SDL_Rect bt, r, band, sfr[96];
    int sfi[96], sfn = 0;
    char name[320];

    th = H < 460 ? 60 : 92;                             /* the strip has one fixed height, whatever the window */
    tw = (int)(th * 1.6);
    ui_sf_tw = tw;
    ui_sf_th = th;
    band_h = th + 24;
    ui_sf_lift_px = fa > 0.02 ? 1 : 0;                  /* the bars are drawn inside the large tile (ui_sf_box) */
    y0 = H < 460 ? 46 : 52;                             /* the title is above the large tile, so the tile is as high as it can be */
    y1 = H - band_h - 18;
    ah = FFMAX(y1 - y0, 40);
    aw = W * 0.76;
    asp = (ui_live_ok && ui_live_rect.h > 0) ? (double)ui_live_rect.w / ui_live_rect.h : 16.0 / 9.0;
    bwid = aw;
    bhgt = bwid / asp;
    if (bhgt > ah) {
        bhgt = ah;
        bwid = bhgt * asp;
    }
    bt.w = FFMAX((int)bwid, 8);
    bt.h = FFMAX((int)bhgt, 8);
    bt.x = W / 2 - bt.w / 2;
    bt.y = y0 + (int)((ah - bhgt) / 2.0);
    ui_sf_bt = bt;
    cy = bt.y + bt.h / 2.0;

    pitch = tw + 12;                                    /* v61: the strip scrolls like v59 */
    half = (W / 2.0 - margin - tw / 2.0) / pitch;       /* tiles from the middle of the window to the first tile, when the strip starts at the left */
    if (q_count - 1 <= 2.0 * half)
        cmin = cmax = (q_count - 1) / 2.0;              /* a short strip is centred */
    else {
        cmin = half;                                    /* a long one starts at the far left, even at its first item ... */
        cmax = q_count - 1 - half;                      /* ... and ends at the far right */
    }
    ui_sf_target = av_clipd(ui_sf_target, 0.0, FFMAX(q_count - 1, 0));      /* v69: the highlight can go to any tile */
    if (ui_sf_touch && now - ui_sf_touch > 180000) {    /* the hand has left: the highlight settles on a whole tile */
        ui_sf_target = av_clipd(floor(ui_sf_target + 0.5), 0.0, FFMAX(q_count - 1, 0));
        ui_sf_touch = 0;
    }
    {                                           /* v69: the highlight glides along the tiles; the strip stays still until it nears an edge, then scrolls with a push that picks up speed */
        double m = FFMAX(half - 1.2, 0.0), goal, hh = FFMIN(dt, 0.05) / 4.0;
        int st;

        ui_sf_sel += (ui_sf_target - ui_sf_sel) * (1.0 - exp(-dt * 16.0));
        if (fabs(ui_sf_target - ui_sf_sel) < 0.003)
            ui_sf_sel = ui_sf_target;
        else
            ui_tv_moving = 1;
        goal = av_clipd(av_clipd(ui_sf_pos, ui_sf_sel - m, ui_sf_sel + m), cmin, cmax);
        for (st = 0; st < 4; st++) {
            ui_sf_vel += (150.0 * (goal - ui_sf_pos) - 22.0 * ui_sf_vel) * hh;
            ui_sf_pos += ui_sf_vel * hh;
        }
        if (fabs(goal - ui_sf_pos) < 0.003 && fabs(ui_sf_vel) < 0.02) {
            ui_sf_pos = goal;
            ui_sf_vel = 0.0;
        } else {
            ui_tv_moving = 1;
        }
    }
    if (ui_sf_touch)
        ui_tv_moving = 1;

    /* the tiles of the queue that are before and after the video that plays, behind the large tile */
    for (dn = -1; dn <= 1; dn += 2) {
        int ni = q_pos + dn;

        if (ni < 0 || ni >= q_count)
            continue;
        if (ui_sf_put(q_items[ni], 0, W / 2.0, cy, bt.w * 0.84, bt.h * 0.84, dn, 0.59 * bt.w, (int)(190 * fa), 165, 1, &r))
            ui_tv_moving = 1;
        if (ui_tvh_n < UI_TVH_MAX) {
            ui_tvh[ui_tvh_n].r = r;
            ui_tvh[ui_tvh_n].sec = -1;
            ui_tvh[ui_tvh_n].item = ni;
            ui_tvh_n++;
        }
    }
    if (ui_tvh_n < UI_TVH_MAX) {                               /* a tap on the large tile */
        ui_tvh[ui_tvh_n].r = bt;
        ui_tvh[ui_tvh_n].sec = -1;
        ui_tvh[ui_tvh_n].item = q_pos;
        ui_tvh_n++;
    }

    /* the title of the video that plays, above its large tile */
    ui_tv_name(q_items[q_pos], name, sizeof(name));
    ui_fit_text(name, 18, bt.w);
    ui_label_c(W / 2, bt.y - 20, name, 18, 255, 255, 255, (int)(255 * fa));

    /* the band behind the strip: flat dark frosted glass, edge to edge, like the one behind the seek and volume bars */
    band.x = 0;
    band.w = W;
    band.h = band_h;
    band.y = H - band_h + (int)((1.0 - fa) * band_h);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);      /* v69: a flat dark band: the frosted glass was cut from the last picture, which had the strip in it, so every tile left its ghost behind it */
    SDL_SetRenderDrawColor(renderer, 8, 10, 14, (int)(av_clip(165 + cfg_tint, 0, 235) * fa));
    SDL_RenderFillRect(renderer, &band);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, (int)(26 * fa));
    SDL_RenderDrawLine(renderer, 0, band.y, W - 1, band.y);

    /* the strip: no titles, every tile the same size. When the view goes on to the tiles of all, each tile glides into its place there. */
    sy = H - band_h / 2.0 + (1.0 - fa) * band_h;
    K = FFMIN((int)(W / (2.0 * pitch)) + 4, 40);
    c0 = av_clip((int)floor(ui_sf_pos + 0.5), 0, q_count - 1);
    k0 = FFMAX(c0 - K, 0);
    k1 = FFMIN(c0 + K, q_count - 1);
    for (dd = K; dd >= 0; dd--) {
        int sd;

        for (sd = -1; sd <= 1; sd += 2) {
            int i = c0 + sd * dd, play, al, md, ti;
            double x, tcx, tcy, tbw, tbh, goal, lf, selw, sl = 1.0;
            SDL_Rect slot;

            if ((dd == 0 && sd > 0) || i < k0 || i > k1)
                continue;
            play = i == q_pos;
            ti = i % 4093;
            x = W / 2.0 + (i - ui_sf_pos) * pitch;
            if (x < -tw || x > W + tw)
                continue;
            goal = (hs == -1 && hi == i) ? 1.0 : 0.0;   /* the tile under the mouse only brightens (and plays its preview): no pop */
            lf = ui_tv_lift[ti];
            lf += (goal - lf) * (1.0 - exp(-dt * 14.0));
            if (fabs(goal - lf) < 0.004)
                lf = goal;
            else
                ui_tv_moving = 1;
            ui_tv_lift[ti] = lf;
            selw = av_clipd(1.0 - fabs(i - ui_sf_sel), 0.0, 1.0);        /* v69: the tile the highlight is on is the bright one */
            al = (int)((205 + 50 * selw) * ui_sf_p);
            al += (int)((255 * ui_sf_p - al) * lf);
            md = 175 + (int)(80 * FFMAX(selw, lf));
            tcx = x;
            tcy = sy;
            tbw = tw;
            tbh = th;
            if (play) {
                sl = 1.0 - av_clipd(bm * 3.0, 0.0, 1.0);       /* its place in the tiles of all is taken by the large tile */
            } else if (bm > 0.0) {
                if (ui_tv_slot_get(i, &slot, now)) {            /* glide into the place of this tile in the tiles of all, and hand over to it */
                    tcx += (slot.x + slot.w / 2.0 - tcx) * bm;
                    tcy += (slot.y + slot.h / 2.0 - tcy) * bm;
                    tbw += (slot.w - tbw) * bm;
                    tbh += (slot.h - tbh) * bm;
                    sl = 1.0 - ui_sf_smooth((bm - 0.35) / 0.65);
                } else {
                    sl = 1.0 - bm;
                }
                ui_tv_moving = 1;
            }
            al = (int)(al * sl);
            if (al <= 0)
                continue;
            if (ui_sf_put(q_items[i], play, tcx, tcy, tbw, tbh, 0, 0.0, al, md, 0, &r))
                ui_tv_moving = 1;
            if (sfn < 96) {
                sfr[sfn] = r;
                sfi[sfn] = i;
                sfn++;
            }
            if (play) {                                 /* v69: the mark of the video that plays: a short bar under its tile (the frame is the highlight now) */
                SDL_Rect mk = { r.x + r.w / 2 - r.w / 6, r.y + r.h + 4, r.w / 3, 3 };
                int mr, mg, mb;

                ui_tv_theme(&mr, &mg, &mb);
                SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
                SDL_SetRenderDrawColor(renderer, mr, mg, mb, (int)(235 * ui_sf_p * sl));
                SDL_RenderFillRect(renderer, &mk);
            }
            if (ui_tvh_n < UI_TVH_MAX) {
                ui_tvh[ui_tvh_n].r = r;
                ui_tvh[ui_tvh_n].sec = -1;
                ui_tvh[ui_tvh_n].item = i;
                ui_tvh_n++;
            }
        }
    }
    if (sfn > 0 && ui_sf_p > 0.02 && bm < 0.5) {        /* v69: the highlight: the frame of the seek bar's previews, on the tile of the selection, gliding between tiles */
        int i0 = av_clip((int)floor(ui_sf_sel), 0, q_count - 1), i1 = FFMIN(i0 + 1, q_count - 1), a = -1, b = -1, k;
        double f = av_clipd(ui_sf_sel - i0, 0.0, 1.0);
        SDL_Rect rh;

        for (k = 0; k < sfn; k++) {
            if (sfi[k] == i0)
                a = k;
            if (sfi[k] == i1)
                b = k;
        }
        if (a < 0)
            a = b;
        if (b < 0)
            b = a;
        if (a >= 0) {
            rh.x = sfr[a].x + (int)((sfr[b].x - sfr[a].x) * f + 0.5);
            rh.y = sfr[a].y + (int)((sfr[b].y - sfr[a].y) * f + 0.5);
            rh.w = sfr[a].w + (int)((sfr[b].w - sfr[a].w) * f + 0.5);
            rh.h = sfr[a].h + (int)((sfr[b].h - sfr[a].h) * f + 0.5);
            ui_thumb_frame_hl(&rh, (int)(255 * ui_sf_p * av_clipd(1.0 - 2.0 * bm, 0.0, 1.0)));
        }
    }
}

/* v60: the large tile of the Stripfilm view: the video that plays. It is drawn after the rows, so the place of its small tile in the
   tiles of all (this frame's, ui_tv_play_rect) is known exactly: it glides into that very tile and keeps square corners until it
   is there, where the rows take over (they leave the playing video to this tile until then). It also moves the seek and volume bars:
   they sit in the bottom of this tile, and glide to the bottom of the window with it (ui_sf_box). */
static void ui_sf_draw_big(VideoState *is, double ep, int64_t now)
{
    int W = is->width, H = is->height, la = 255, rr, found = 0;
    double fa = ui_sf_p * ep, bm = av_clipd(1.0 - ui_sf_p, 0.0, 1.0);
    SDL_Rect bt = ui_sf_bt, lr = bt, to = bt, r;

    if (fa <= 0.004)
        return;
    if (ui_live_ok && ui_live_tex) {
        if (ep < 1.0) {                                 /* on its way from the full window */
            lr.x = ui_live_rect.x + (int)((bt.x - ui_live_rect.x) * ep);
            lr.y = ui_live_rect.y + (int)((bt.y - ui_live_rect.y) * ep);
            lr.w = ui_live_rect.w + (int)((bt.w - ui_live_rect.w) * ep);
            lr.h = ui_live_rect.h + (int)((bt.h - ui_live_rect.h) * ep);
        }
        la = (int)(255 * av_clipd(ui_sf_p * 4.0, 0.0, 1.0));
        if (bm > 0.0) {                                 /* on its way into its small tile */
            if (now - ui_tv_play_at < 250000 && ui_tv_play_w == W && ui_tv_play_h == H) {
                to = ui_tv_play_rect;
                found = to.x + to.w > 0 && to.x < W && to.y + to.h > 0 && to.y < H;
            }
            if (!found) {                               /* its small tile is not in sight: it shrinks towards the middle and fades */
                to.w = (int)(bt.w * 0.6);
                to.h = (int)(bt.h * 0.6);
                to.x = W / 2 - to.w / 2;
                to.y = bt.y + (bt.h - to.h) / 2;
                la = (int)(la * (1.0 - bm));
            }
            lr.x += (int)((to.x - lr.x) * bm);
            lr.y += (int)((to.y - lr.y) * bm);
            lr.w += (int)((to.w - lr.w) * bm);
            lr.h += (int)((to.h - lr.h) * bm);
        }
        rr = (int)(FFMIN(lr.w, lr.h) / 11.0 * bm * ep);                   /* square in the Stripfilm layout, the roundness of the tiles in the other */
        ui_tv_glow(bt.x + bt.w / 2.0, bt.y + bt.h / 2.0, bt.w * 0.62, bt.h * 0.75, (int)(110 * fa * (1.0 - bm)));
        ui_tile_shadow(ui_live_tex, &lr, la, 0.0, rr);
        ui_flow_quad_round(ui_live_tex, &lr, la, 255, 0.0, rr);
    } else {
        ui_sf_put(q_items[q_pos], 0, W / 2.0, bt.y + bt.h / 2.0, bt.w, bt.h, 0, 0.0, (int)(255 * ui_sf_p), 255, 1, &r);
        lr = r;
    }
    ui_sf_box.x = (int)(lr.x * (1.0 - bm));             /* the bars: the bottom of the large tile, gliding to the bottom of the window */
    ui_sf_box.w = (int)(lr.w + (W - lr.w) * bm);
    ui_sf_box.y = (int)(lr.y * (1.0 - bm));
    ui_sf_box.h = (int)(lr.h + (H - lr.h) * bm);
}

static int ui_tv_ext_is(const char *path, int kind);      /* v74: defined further down */

/* ======================= v74: the preferences of the small tiles, and the List view =======================
   The preferences icon sits next to the search box. Its menu has one choice for now: how the small tiles are laid out.
   Grid view = the rows that scroll sideways (as they were). List view = the same small tiles, smaller, with only the title under
   them, close together and packed into the window; the page scrolls up and down. Searching keeps the sections in both. */
#define UI_TVP_ROW 38
#define UI_TVP_HEAD 30
static const char * const ui_tvp_label[2] = { "Grid view", "List view" };

static SDL_Rect ui_tvp_rect(int ww, int wh)
{
    SDL_Rect r;
    int w = FFMAX(ui_text_width(ui_tvp_label[0], 18), ui_text_width(ui_tvp_label[1], 18));

    r.w = w + 96;
    r.h = UI_TVP_HEAD + 2 * UI_TVP_ROW + 12;
    r.x = av_clip(ui_tv_pbtn.x + ui_tv_pbtn.w - r.w, 8, FFMAX(ww - r.w - 8, 8));
    r.y = av_clip(ui_tv_pbtn.y + ui_tv_pbtn.h + 8, 8, FFMAX(wh - r.h - 8, 8));
    return r;
}

static int ui_tvp_hit(const SDL_Rect *r, int x, int y)
{
    int y0 = r->y + UI_TVP_HEAD;

    if (x < r->x || x >= r->x + r->w || y < y0 || y >= y0 + 2 * UI_TVP_ROW)
        return -1;
    return (y - y0) / UI_TVP_ROW;
}

static void ui_tvp_draw(VideoState *is)
{
    SDL_Rect r = ui_tvp_rect(is->width, is->height);
    int i, ry, tr, tg, tb;

    ui_tv_theme(&tr, &tg, &tb);
    ui_glass(&r, 16);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_label(r.x + 30, r.y + 8 + 10, "View", 13, 240, 240, 240, 120);
    for (i = 0; i < 2; i++) {
        int on = (i == 1) == (cfg_tv_list != 0), hot = i == ui_tvp_hover;

        ry = r.y + UI_TVP_HEAD + i * UI_TVP_ROW;
        ui_icon(i ? UI_IC_LIST : UI_IC_GRID, r.x + 30, ry + UI_TVP_ROW / 2, 18, 240, 240, 240, hot || on ? 255 : 190);
        ui_label(r.x + 58, ry + UI_TVP_ROW / 2, ui_tvp_label[i], 18, 240, 240, 240, hot ? 255 : on ? 235 : 190);
        if (on) {                               /* the choice that is on: a dot in the bar color */
            SDL_Rect dot = { r.x + 13, ry + UI_TVP_ROW / 2 - 3, 6, 6 };

            SDL_SetRenderDrawColor(renderer, tr, tg, tb, 235);
            ui_pill(&dot);
        }
    }
    ui_tv_moving = 1;
    ui_ink_dark = 0;                            /* v83: a light Solid card must not turn the text drawn after it dark */
}

static void ui_tvp_pick(VideoState *is, int idx)
{
    int now_list = idx == 1, s;
    int64_t now = av_gettime_relative();

    ui_tvp_open = 0;
    ui_tvp_hover = -1;
    if (now_list != (cfg_tv_list != 0)) {
        cfg_tv_list = now_list;
        settings_save();
        ui_tv_lb_init = 1;                      /* the page starts at the tile in focus (browsing) or at the top (searching) */
        ui_tv_lkey = -1;
        ui_tv_vs = ui_tv_vt = 0.0;
        ui_tv_born = now;                       /* and the tiles spring in */
        for (s = 0; s < 4; s++)
            ui_tv_sec[s].born = now;
    }
    ui_tv_moving = 1;
    is->force_refresh = 1;
}

/* v75 (v79: three sizes): a new tile size. The page keeps the tile in focus in sight. */
static void ui_tv_size_set(VideoState *is, int size)
{
    int s;
    int64_t now = av_gettime_relative();

    size = av_clip(size, 2, 4);
    if (size == cfg_tv_size)
        return;                                 /* already the largest or the smallest */
    cfg_tv_size = size;
    settings_save();
    ui_tv_lb_init = 1;
    ui_tv_lkey = -1;
    ui_tv_born = now;                           /* the tiles spring in again at their new size */
    for (s = 0; s < 4; s++)
        ui_tv_sec[s].born = now;
    ui_tv_moving = 1;
    is->force_refresh = 1;
}

static void ui_tv_size_step(VideoState *is, int d)     /* Ctrl + and Ctrl -: they stop at the ends */
{
    ui_tv_size_set(is, cfg_tv_size + d);
}

static void ui_tv_size_next(VideoState *is)            /* the size button goes round */
{
    ui_tv_size_set(is, cfg_tv_size >= 4 ? 2 : cfg_tv_size + 1);
}

typedef struct {
    int cols, tw, th, gx, gy, lab, cell, x0;
} UiTvLL;

/* v77: the size of the title under a tile of the List view (it grows a little with the tiles) */
static int ui_tv_lpx(int sm)
{
    static const int pxs[2][5] = { { 11, 12, 13, 14, 15 }, { 11, 11, 11, 12, 13 } };

    return pxs[sm ? 1 : 0][av_clip(cfg_tv_size, 0, 4)];
}

/* The size of a small tile in the List view and how many fit in a row. narrow: covers (square), not videos. center: the block of
   tiles is centred (browsing); otherwise it starts at the left margin, under the title of its section. */
static void ui_tv_ll(int W, int sm, int narrow, int center, UiTvLL *L)
{
    int margin = 28, avail = W - 2 * margin, used;

    {                                           /* v75: three sizes (the middle one is what v74 had) */
        static const int ths[2][5] = { { 46, 62, 80, 104, 130 }, { 34, 44, 56, 72, 90 } };     /* v77: five sizes */

        L->th = ths[sm ? 1 : 0][av_clip(cfg_tv_size, 0, 4)];
    }
    L->tw = narrow ? (int)(L->th * 1.1) : (int)(L->th * 1.78);
    L->gx = sm ? 8 : 12;
    L->gy = sm ? 6 : 8;
    {                                           /* v77: the room for the title grows with the tiles */
        static const int labs[2][5] = { { 0, 0, 25, 28, 31 }, { 0, 0, 18, 20, 22 } };   /* v78: no title under the two smallest sizes */

        L->lab = labs[sm ? 1 : 0][av_clip(cfg_tv_size, 0, 4)];
    }
    L->cols = FFMAX((avail + L->gx) / (L->tw + L->gx), 1);
    used = L->cols * L->tw + (L->cols - 1) * L->gx;
    L->x0 = center ? FFMAX((W - used) / 2, 4) : margin;
    L->cell = L->th + L->lab + L->gy;
}

/* v79: the length of a video on its tile, as a phone's video grid shows it: plain white text in the bottom left corner,
   00:29 or 05:25 (1:02:03 from an hour on), with a soft shadow so it reads on a bright picture too */
static void ui_tv_len_draw(VideoState *is, const char *path, int play, const SDL_Rect *tile, int al, int sm)
{
    int px = ui_tv_lpx(sm), t, x, cy;          /* v80: the size of the title under the tile */
    double secs;
    char txt[24];

    if (play && is->ic && is->ic->duration > 0)
        secs = is->ic->duration / (double)AV_TIME_BASE;
    else
        secs = queue_len(path);
    if (secs < 0.0)
        ui_tv_moving = 1;                       /* it is being read: draw again until it is known */
    if (secs <= 0.0)
        return;
    t = FFMAX((int)(secs + 0.5), 1);
    if (t >= 3600)
        snprintf(txt, sizeof(txt), "%d:%02d:%02d", t / 3600, t / 60 % 60, t % 60);
    else
        snprintf(txt, sizeof(txt), "%02d:%02d", t / 60, t % 60);
    x = tile->x + 8;
    cy = tile->y + tile->h - 6 - px / 2 - 1;
    if (ui_text_width(txt, px) > tile->w - 12)
        return;                                 /* a very narrow picture: no room */
    ui_label(x + 1, cy + 1, txt, px, 0, 0, 0, al * 170 / 255);          /* v80: one soft shadow */
    ui_label(x, cy, txt, px, 255, 255, 255, al);
}

/* The tiles of one set (the queue, or the matches of a section) from the top y of the set. sel: the tile with the frame (or -1). */
static void ui_tv_list_items(VideoState *is, int sec, int count, int ytop, const UiTvLL *L, int sel, int64_t born,
                             int hov_sec, int hov_item, double dt, int64_t now, double ep, int cy_lo, int cy_hi, int sm)
{
    int W = is->width, vm = ui_flow_vmode, c, px = ui_tv_lpx(sm);

    ui_tv_kinds();
    for (c = 0; c < count; c++) {
        int row = c / L->cols, col = c % L->cols, cx0 = L->x0 + col * (L->tw + L->gx), cy0 = ytop + row * L->cell;
        const char *path = sec < 0 ? q_items[c] : ui_tv_sec[sec].h[c].path;
        const unsigned char *hl = sec >= 0 ? ui_tv_sec[sec].h[c].hl : NULL;
        unsigned char hb[UI_TV_HL];
        SDL_Texture *ptex;
        SDL_Rect tile;
        char name[320];
        double asp, bw = L->tw, bh = L->th, en, x1, ease, lf, goal;
        int play, aud, al, md, nw, nh, pw = 0, ph = 0, ti, sel_c = c == sel, la, tx, ty, mw;

        if (!path || cy0 + L->cell < cy_lo - 12 || cy0 > cy_hi + 12)
            continue;
        play = ui_tv_is_playing(path);
        aud = sec < 0 ? ui_tv_aud(c) : ui_tv_ext_is(path, 0);
        asp = (play && vm && ui_live_ok && ui_live_rect.h > 0) ? (double)ui_live_rect.w / ui_live_rect.h : ui_cov_aspect(path);
        ptex = play ? NULL : ui_pv_get(path, &pw, &ph);         /* the picture that plays under the mouse */
        if (ptex && asp <= 0.0)
            asp = (double)pw / ph;
        if (asp <= 0.0) {
            nw = nh = (int)FFMIN(bw, bh);                       /* a cover or a file icon is square */
        } else if (bw / bh > asp) {
            nh = (int)bh;
            nw = (int)(bh * asp);
        } else {
            nw = (int)bw;
            nh = (int)(bw / asp);
        }
        en = (sec < 0 && vm) ? 1.0 : av_clipd(((now - born) / 1000000.0 - col * 0.025 - row * 0.04) / 0.4, 0.0, 1.0);
        if (en < 1.0)
            ui_tv_moving = 1;
        x1 = en - 1.0;
        ease = 1.0 + 2.70158 * x1 * x1 * x1 + 1.70158 * x1 * x1;
        al = sel_c ? 255 : 228;
        md = sel_c ? 255 : 218;
        if (vm && sec < 0 && !play)
            al = (int)(al * ep);                                /* over a video the other tiles fade in while it shrinks */
        al = (int)(al * en);
        if (vm)
            al = (int)(al * ui_tile_p);
        ti = (int)(((sec + 1) * 1031 + c) % 4093);
        goal = (hov_sec == sec && hov_item == c) ? 1.0 : 0.0;
        lf = ui_tv_lift[ti];
        lf += (goal - lf) * (1.0 - exp(-dt * 14.0));
        if (fabs(goal - lf) < 0.004)
            lf = goal;
        else
            ui_tv_moving = 1;
        ui_tv_lift[ti] = lf;
        al += (int)((255 - al) * lf);                           /* the tile under the mouse brightens like the one that plays */
        md += (int)((255 - md) * lf);
        nw += (int)(nw * 0.05 * lf);
        nh += (int)(nh * 0.05 * lf);
        tile.w = nw;
        tile.h = nh;
        tile.x = cx0 + L->tw / 2 - nw / 2;
        tile.y = cy0 + L->th - nh + (int)((1.0 - ease) * 24.0) + (vm ? (int)((1.0 - ui_tile_p) * 24.0) : 0) - (int)(3 * lf);   /* on one bottom line: the titles line up */
        if (sec < 0 && ui_tv_slot_n < 96) {                     /* where this tile is: the tiles of the strip glide into these places */
            ui_tv_slot_i[ui_tv_slot_n] = c;
            ui_tv_slot_r[ui_tv_slot_n] = tile;
            ui_tv_slot_n++;
        }
        if (play && vm && ui_live_ok) {                         /* the video that plays now keeps playing in its tile */
            SDL_Rect lr = tile;

            if (ep < 1.0) {
                lr.x = ui_live_rect.x + (int)((tile.x - ui_live_rect.x) * ep);
                lr.y = ui_live_rect.y + (int)((tile.y - ui_live_rect.y) * ep);
                lr.w = ui_live_rect.w + (int)((tile.w - ui_live_rect.w) * ep);
                lr.h = ui_live_rect.h + (int)((tile.h - ui_live_rect.h) * ep);
            }
            if (sec < 0) {
                ui_tv_play_rect = tile;                         /* the large tile of the Stripfilm view moves into this one */
                ui_tv_play_w = W;
                ui_tv_play_h = is->height;
                ui_tv_play_at = now;
            }
            if (ui_sf_p <= 0.004)
                ui_flow_quad_round(ui_live_tex, &lr, al, md, 0.0, (int)(FFMIN(lr.w, lr.h) / 11.0 * ep));
        } else if (ptex) {
            ui_flow_quad_round(ptex, &tile, al, md, 0.0, FFMIN(tile.w, tile.h) / 11);
            ui_tv_moving = 1;
        } else {
            ui_tv_tile(path, &tile, al, md);
        }
        la = (vm && sec < 0 && play) ? (int)(al * ep * ep) : al;
        if (sel_c) {                                            /* a thin light frame (the grid's is too thick for tiles this close) */
            int fa = (int)(255 * (la / 255.0)), rr = (int)(av_clip(FFMIN(tile.w, tile.h) / 11, 0, FFMIN(tile.w, tile.h) / 2) * ui_round_k() + 0.5);
            SDL_Rect o = { tile.x - 3, tile.y - 3, tile.w + 6, tile.h + 6 };

            if (fa > 4) {
                SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
                SDL_SetRenderDrawColor(renderer, 255, 255, 255, 150 * fa / 255);
                ui_tile_ring(&o, rr + 3, 2);
            }
        }
        if (!aud && cfg_tv_size >= 3)                   /* v79: the length inside the tile, in the two largest sizes */
            ui_tv_len_draw(is, path, play, &tile, (int)(la * (sel_c ? 1.0 : 0.78 + 0.22 * lf)) * 70 / 100, sm);    /* v80: as strong as the title */
        if (L->lab > 0) {                                       /* v78: the two smallest sizes have no title (and no dot) under a tile */
            ui_tv_name(path, name, sizeof(name));
            (void)aud;
            {                                                   /* v77: only the title, of a video too; the matched letters move with it */
                int ol = (int)strlen(name), sft, k, nl;

                ui_tv_song(name);
                nl = (int)strlen(name);
                sft = ol - nl;
                if (hl && sft > 0) {
                    memset(hb, 0, sizeof(hb));
                    for (k = 0; k < nl && k + sft < UI_TV_HL; k++)
                        hb[k] = hl[k + sft];
                    hl = hb;
                }
            }
            tx = cx0 + L->tw / 2;
            ty = cy0 + L->th + L->lab / 2 + 2;
            mw = L->tw + L->gx - 6;
            if (play) {                                         /* the dot of the item that plays, before its title */
                SDL_Rect pdot = { 0, ty - 2, 5, 5 };
                int tw = FFMIN(ui_text_width(name, px), mw);

                pdot.x = FFMAX(tx - tw / 2 - 9, cx0 - 4);
                SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
                SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255),
                                       av_clip(cfg_bar_b + 40, 0, 255), (int)(235 * la / 255.0));
                ui_pill(&pdot);
            }
            ui_tv_label(name, hl, px, tx, ty, mw, (int)(la * (sel_c ? 1.0 : 0.78 + 0.22 * lf)));
        }
        if (ui_tvh_n < UI_TVH_MAX) {
            ui_tvh[ui_tvh_n].r.x = cx0;
            ui_tvh[ui_tvh_n].r.y = cy0;
            ui_tvh[ui_tvh_n].r.w = L->tw;
            ui_tvh[ui_tvh_n].r.h = L->th + L->lab;
            ui_tvh[ui_tvh_n].sec = sec;
            ui_tvh[ui_tvh_n].item = c;
            ui_tvh_n++;
        }
    }
}

/* a thin bar at the right edge shows how far the page is scrolled (only where it can scroll) */
static void ui_tv_list_bar(int W, int ctop, double avail, double total, double pos, double maxs)
{
    SDL_Rect b;
    double frac;

    if (maxs < 1.0)
        return;
    frac = av_clipd(avail / total, 0.08, 1.0);
    b.w = 3;
    b.x = W - 9;
    b.h = FFMAX((int)(avail * frac), 24);
    b.y = ctop + (int)((avail - b.h) * av_clipd(pos / maxs, 0.0, 1.0));
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 70);
    ui_pill(&b);
}

/* keeps only the hit rectangles from index h0 on whose middle is inside the page */
static void ui_tv_list_cull(int h0, int ctop, int cbot)
{
    int hk, hn = h0;

    for (hk = h0; hk < ui_tvh_n; hk++)
        if (ui_tvh[hk].r.y + ui_tvh[hk].r.h / 2 >= ctop && ui_tvh[hk].r.y + ui_tvh[hk].r.h / 2 < cbot)
            ui_tvh[hn++] = ui_tvh[hk];
    ui_tvh_n = hn;
}

/* The List view, browsing: the whole queue as small tiles in rows, the page scrolls up and down */
static void ui_tv_list_browse(VideoState *is, double dt, int64_t now, double ep, int hs, int hi, int ctop, int cbot, int sm)
{
    int W = is->width, rows, row, h0 = ui_tvh_n;
    double avail = cbot - ctop, total, maxs;
    UiTvLL L;
    SDL_Rect pclip;

    ui_tv_ll(W, sm, !ui_tv_has_video(), 1, &L);
    ui_tv_lcols[4] = L.cols;
    ui_tv_slot_n = 0;                           /* this frame's places of the tiles (the strip reads them in the next frame) */
    ui_tv_slot_at = now;
    rows = (q_count + L.cols - 1) / L.cols;
    total = 12.0 + rows * L.cell;
    maxs = FFMAX(total - avail, 0.0);
    ui_tv_lbmax = maxs;
    row = ui_tv_focus / L.cols;
    if (ui_tv_lb_init) {                        /* the view has just opened: the tile in focus is in sight, in the middle if the page allows */
        ui_tv_lb_init = 0;
        ui_tv_lkey = ui_tv_focus;
        ui_tv_lbt = av_clipd(row * L.cell + 6.0 - (avail - L.cell) / 2.0, 0.0, maxs);
        ui_tv_lbs = ui_tv_lbt;
    } else if (ui_tv_focus != ui_tv_lkey) {     /* the focus moved: its row comes into sight, and nothing is moved while it is already there */
        double rt = row * L.cell + (row == 0 ? 0.0 : 6.0);

        ui_tv_lkey = ui_tv_focus;
        if (rt < ui_tv_lbt)
            ui_tv_lbt = rt;
        else if (rt + L.cell + 6.0 > ui_tv_lbt + avail)
            ui_tv_lbt = rt + L.cell + 6.0 - avail;
    }
    ui_tv_lbt = av_clipd(ui_tv_lbt, 0.0, maxs);
    ui_tv_lbs += (ui_tv_lbt - ui_tv_lbs) * (1.0 - exp(-dt * 12.0));
    if (fabs(ui_tv_lbt - ui_tv_lbs) < 0.5)
        ui_tv_lbs = ui_tv_lbt;
    else
        ui_tv_moving = 1;
    ui_tv_lbs = av_clipd(ui_tv_lbs, 0.0, maxs);
    pclip.x = 0;
    pclip.y = 0;                                /* v76: up behind the floating controls */
    pclip.w = W;
    pclip.h = cbot;
    SDL_RenderSetClipRect(renderer, &pclip);
    ui_tv_list_items(is, -1, q_count, ctop + 6 - (int)ui_tv_lbs, &L, ui_tv_focus, ui_tv_born, hs, hi, dt, now, ep, 0, cbot, sm);
    SDL_RenderSetClipRect(renderer, NULL);
    ui_tv_list_cull(h0, 0, cbot);
    ui_tv_list_bar(W, ctop, avail, total, ui_tv_lbs, maxs);
    if (!sm && ep > 0.9 && W > 480)             /* a quiet hint under the page */
        ui_label_c(W / 2, is->height - 46, "Type to search     Enter plays     Esc closes", 13, 255, 255, 255,
                   (int)(95 * ep * (ui_flow_vmode ? 1.0 - ui_sf_p : 1.0)));
}

/* The List view, searching: the sections one under the other on one page, each as small tiles in rows */
static void ui_tv_list_search(VideoState *is, double dt, int64_t now, double ep, int hs, int hi, int ctop, int cbot, int sm)
{
    int W = is->width, s, tr, tg, tb, h0 = ui_tvh_n, key;
    double avail = cbot - ctop, total = 0.0, maxs, topv[4], hv[4];
    UiTvLL L[4];
    SDL_Rect pclip;

    ui_tv_theme(&tr, &tg, &tb);
    for (s = 0; s < 4; s++) {                   /* where each section starts on the page */
        int rows;

        ui_tv_ll(W, sm, s == 2, 0, &L[s]);      /* Music is the third section: covers are square, so the tiles are narrower */
        ui_tv_lcols[s] = L[s].cols;
        rows = ui_tv_sec[s].n > 0 ? (ui_tv_sec[s].n + L[s].cols - 1) / L[s].cols : 0;
        topv[s] = total;
        hv[s] = ui_tv_sec[s].n > 0 ? 36.0 + rows * L[s].cell + 8.0 : 56.0;
        total += hv[s];
    }
    maxs = FFMAX(total - avail, 0.0);
    ui_tv_vmax = maxs;
    ui_tv_sec[ui_tv_act].target = av_clip(ui_tv_sec[ui_tv_act].target, 0, FFMAX(ui_tv_sec[ui_tv_act].n - 1, 0));
    key = ui_tv_act * 100000 + ui_tv_sec[ui_tv_act].target;
    if (key != ui_tv_lkey) {                    /* the tile the keys moved to comes into sight (the wheel is left alone) */
        UiTvSec *a = &ui_tv_sec[ui_tv_act];

        ui_tv_lkey = key;
        if (a->n > 0) {
            int arow = a->target / L[ui_tv_act].cols;
            double rt = arow == 0 ? topv[ui_tv_act] : topv[ui_tv_act] + 36.0 + arow * L[ui_tv_act].cell;

            if (rt < ui_tv_vt)
                ui_tv_vt = rt;
            else if (rt + L[ui_tv_act].cell > ui_tv_vt + avail)
                ui_tv_vt = rt + L[ui_tv_act].cell - avail;
        }
    }
    ui_tv_vt = av_clipd(ui_tv_vt, 0.0, maxs);
    ui_tv_vs += (ui_tv_vt - ui_tv_vs) * (1.0 - exp(-dt * 12.0));
    if (fabs(ui_tv_vt - ui_tv_vs) < 0.5)
        ui_tv_vs = ui_tv_vt;
    else
        ui_tv_moving = 1;
    ui_tv_vs = av_clipd(ui_tv_vs, 0.0, maxs);
    pclip.x = 0;
    pclip.y = 0;                                /* v76 */
    pclip.w = W;
    pclip.h = cbot;
    SDL_RenderSetClipRect(renderer, &pclip);
    for (s = 0; s < 4; s++) {
        UiTvSec *sec = &ui_tv_sec[s];
        int top = ctop + (int)(topv[s] - ui_tv_vs), hy = top + 12, a = s == ui_tv_act ? 235 : 150;
        char head[96];
        SDL_Rect mark = { 24, hy - 7, 3, 14 };

        ui_tv_secy[s][0] = FFMAX(top, ctop);
        ui_tv_secy[s][1] = FFMIN(top + (int)hv[s], ctop + (int)avail);
        snprintf(head, sizeof(head), "%s", ui_tv_title[s]);
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        SDL_SetRenderDrawColor(renderer, tr, tg, tb, a);
        ui_pill(&mark);
        ui_label(34, hy, head, sm ? 14 : 16, 255, 255, 255, a);
        if (sec->n > 0) {
            char cnt[24];

            snprintf(cnt, sizeof(cnt), "%d", sec->n);
            ui_label(34 + ui_text_width(head, sm ? 14 : 16) + 10, hy, cnt, sm ? 12 : 13, 255, 255, 255, 110);
        }
        sec->target = av_clip(sec->target, 0, FFMAX(sec->n - 1, 0));
        sec->pos = sec->target;
        if (sec->n == 0) {
            const char *msg = (s > 0 && ui_tv_scan_state == 1) ? "Looking through your folders..." : "Nothing matches";

            ui_label(34, top + 12 + 28, msg, 14, 255, 255, 255, 95);
            continue;
        }
        ui_tv_list_items(is, s, sec->n, top + 36, &L[s], s == ui_tv_act ? sec->target : -1, sec->born, hs, hi, dt, now, ep, 0, cbot, sm);
    }
    SDL_RenderSetClipRect(renderer, NULL);
    ui_tv_list_cull(h0, 0, cbot);               /* a tile that is scrolled out of sight cannot be hit */
    ui_tv_list_bar(W, ctop, avail, total, ui_tv_vs, maxs);
    if (ui_tv_scan_state == 1)
        ui_tv_moving = 1;                       /* the folders are still being read: the lists grow */
}

/* Up and down swipes and the wheel in the List view scroll its page. Returns 1 if the swipe was used. Browsing, a swipe down that
   starts with the page already at the top is not used: it goes on to close the view (or step back to the strip), as it always did. */
static int ui_tv_list_wheel(double ay)
{
    static int64_t last = 0;
    static int from_top = 0;
    int64_t now = av_gettime_relative();
    double *vt = ui_tv_q[0] ? &ui_tv_vt : &ui_tv_lbt, maxs = ui_tv_q[0] ? ui_tv_vmax : ui_tv_lbmax;

    if (now - last > 250000)
        from_top = *vt <= 0.5;                  /* where this swipe started */
    last = now;
    if (!ui_tv_q[0] && ay > 0.0 && from_top && *vt <= 0.5)
        return 0;
    *vt = av_clipd(*vt - ay * 60.0, 0.0, maxs); /* a wheel up (or fingers down) goes up the page */
    return 1;
}

static void ui_tv_draw(VideoState *is)
{
    int64_t now = av_gettime_relative();
    int W = is->width, H = is->height, vm, R, L, s, ctop, cbot, hs = -2, hi = -1, sm = H < 460;
    double dt, ep = 1.0, t = now / 1000000.0;
    SDL_Rect box;
    static int last_q = -2;

    ui_flow_vmode = vm = ui_flow_video(is);
    ui_flow_n = 0;
    ui_flow_moving = 0;
    ui_tp_stop();
    if (W < 260 || H < 200)
        return;
    if (now - ui_tv_seen > 350000)
        ui_tv_reset(is, now);                   /* the view has just opened */
    ui_tv_seen = now;
    ui_tv_moving = 0;
    dt = ui_tv_t ? av_clipd((now - ui_tv_t) / 1000000.0, 0.0, 0.1) : 0.0;
    ui_tv_t = now;
    if (vm) {                                   /* v60: two smooth moves: how far the view is open, and its layout (0 = tiles of all, 1 = Stripfilm) */
        double want = ui_vflow ? 1.0 : 0.0, lt = ui_vflow ? ((ui_sf_mode && !ui_tv_q[0]) ? 1.0 : 0.0) : ui_lay;   /* a view that closes keeps its layout */
        double dtv, wa = want > 0.5 ? 11.0 : 13.0, wl = 11.0, sub;
        int k;

        if (now - ui_lv_t > 350000) {           /* the view has just opened: it starts in its own layout, from where the video is */
            ui_lv = ui_vflow_p > 0.999 ? 1.0 : ui_vflow_p;
            ui_lv_v = 0.0;
            ui_lay = lt;
            ui_lay_v = 0.0;
        }
        dtv = ui_lv_t ? av_clipd((now - ui_lv_t) / 1000000.0, 0.0, 0.1) : 0.0;
        ui_lv_t = now;
        sub = dtv / 4.0;
        for (k = 0; k < 4; k++) {               /* critically damped springs: they start gently, never overshoot, and a change of mind stays smooth */
            ui_lv_v += (wa * wa * (want - ui_lv) - 2.0 * wa * ui_lv_v) * sub;
            ui_lv += ui_lv_v * sub;
            ui_lay_v += (wl * wl * (lt - ui_lay) - 2.0 * wl * ui_lay_v) * sub;
            ui_lay += ui_lay_v * sub;
        }
        ui_lv = av_clipd(ui_lv, 0.0, 1.0);
        ui_lay = av_clipd(ui_lay, 0.0, 1.0);
        if (fabs(want - ui_lv) < (want > 0.5 ? 0.003 : 0.012) && fabs(ui_lv_v) < 0.05) {    /* the last bit of the way back is not seen */
            ui_lv = want;
            ui_lv_v = 0.0;
        } else {
            ui_tv_moving = 1;
        }
        if (fabs(lt - ui_lay) < 0.003 && fabs(ui_lay_v) < 0.05) {
            ui_lay = lt;
            ui_lay_v = 0.0;
        } else {
            ui_tv_moving = 1;
        }
        ui_vflow_p = ui_lv;
        ui_vflow_ep = ui_lv;
        ep = ui_lv;
        ui_sf_p = ui_lay;                       /* the Stripfilm layout */
        ui_tile_p = 1.0 - ui_lay;               /* the tiles of all */
        ui_vflow_t = now;
    } else {
        ui_sf_p = 0.0;
        ui_tile_p = 1.0;
        ui_lv_t = 0;
    }
    if (!vm || ui_sf_p <= 0.004)
        ui_sf_lift_px = 0;
    if (q_pos != last_q) {                      /* a new item started: the focus goes to it */
        last_q = q_pos;
        if (!ui_tv_q[0])
            ui_tv_focus = q_pos;
        ui_sf_target = q_pos;                   /* v57: the strip follows */
        ui_sf_touch = 0;
    }
    ui_tv_focus = av_clip(ui_tv_focus, 0, q_count - 1);
    ui_tv_dims(is, &R, &L);
    if (ui_hov_x >= 0 && !ui_menu_open && !ui_prefs_open && !ui_tv_drag)
        if (!ui_tv_hit_at(ui_hov_x, ui_hov_y, &hs, &hi))
            hs = -2;
    if (ui_tvc_open || ui_tvp_open)
        hs = -2;                                /* v39: no tile is under the mouse while its menu is open (v74: also the preferences menu) */
    ui_tv_hover_preview(hs, hi, now);
    ui_tvh_n = 0;

    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, (int)(110 * ep));         /* the tiles read better on a calmer picture */
    SDL_RenderFillRect(renderer, NULL);

    box.w = av_clip((int)(W * 0.6), 180, 560);          /* the search box */
    box.h = sm ? 30 : 38;
    box.w = FFMIN(box.w, W - 16 - 3 * (box.h + 10));            /* v76: room for both buttons in both views, so nothing moves on a click (v90b: and for the x) */
    box.x = (W - box.w - 3 * (box.h + 10)) / 2;
    box.y = sm ? 34 : 44;
    ui_tv_sbox = box;                           /* v65 */
    ui_tv_sbox_ok = !vm || ui_sf_p < 0.5;
    ui_tv_pbtn.x = box.x + box.w + 10;          /* v75: the view button (Grid view / List view), a round button next to the box */
    ui_tv_pbtn.y = box.y;
    ui_tv_pbtn.w = box.h;
    ui_tv_pbtn.h = box.h;
    ui_tv_pbtn_ok = ui_tv_sbox_ok;
    ui_tv_zbtn = ui_tv_pbtn;                    /* v75: the size button: right of it, in the List view only */
    ui_tv_zbtn.x = ui_tv_pbtn.x + box.h + 10;
    ui_tv_zbtn_ok = ui_tv_sbox_ok && cfg_tv_list;
    ui_tv_xbtn = ui_tv_pbtn;                    /* v90b: the x takes the next place: the size button's in the Grid view, the one after it in the List view */
    ui_tv_xbtn.x = ui_tv_pbtn.x + (cfg_tv_list ? 2 : 1) * (box.h + 10);
    ui_tv_xbtn_ok = ui_tv_sbox_ok && (ui_tv_q[0] || ui_tv_searching);
    ctop = box.y + box.h + (sm ? 10 : 18);
    cbot = H - (sm ? 40 : 58);

    if (!ui_tv_q[0] && vm && ui_sf_p > 0.004)
        ui_sf_draw(is, dt, now, ep, hs, hi);    /* v57 */
    if (!ui_tv_q[0] && !(vm && ui_sf_p > 0.996) && cfg_tv_list) {       /* v74: the List view, browsing */
        ui_tv_list_browse(is, dt, now, ep, hs, hi, ctop, cbot, sm);
    } else if (!ui_tv_q[0] && !(vm && ui_sf_p > 0.996)) {      /* browsing: the queue in rows, the lower row continues the upper one */
        UiTvRow row;
        double avail = cbot - ctop, rp = avail / R, sh, col = ui_tv_focus % L, rw = ui_tv_focus / L;
        int r;

        sh = av_clipd(FFMIN(FFMIN(rp * 0.80, rp - 44.0), W * 0.27), 40.0, 400.0);      /* v67: bigger again */
        ui_tv_slot_n = 0;                       /* v60: this frame's places of the tiles (the strip reads them in the next frame, the large tile below in this one) */
        ui_tv_slot_at = now;
        ui_tv_pos += (col - ui_tv_pos) * (1.0 - exp(-dt * 9.0));
        ui_tv_row += (rw - ui_tv_row) * (1.0 - exp(-dt * 9.0));
        if (fabs(col - ui_tv_pos) < 0.003)
            ui_tv_pos = col;
        else
            ui_tv_moving = 1;
        if (fabs(rw - ui_tv_row) < 0.003)
            ui_tv_row = rw;
        else
            ui_tv_moving = 1;
        for (r = 0; r < R; r++) {               /* the row in focus is drawn last, so it is on top */
            int rr = (r + (int)floor(ui_tv_row + 0.5) + 1) % R;

            row.sec = -1;
            row.first = rr * L;
            row.count = FFMIN(L, q_count - rr * L);
            if (row.count <= 0)
                continue;
            row.pos = FFMIN(ui_tv_pos, row.count - 1);
            row.cx = W / 2;
            row.cy = ctop + (int)(rp * (rr + 0.5)) - 8;
            row.sw = (int)(sh * 1.75);                              /* v66: a song takes half of this width itself (two songs, one video's room) */
            row.sh = (int)sh;
            row.pitch = ui_tv_has_video() ? row.sw * 1.0 : row.sh * 1.04;     /* v71: tight, but not crammed: about a tenth of a tile between two (songs only: square tiles) */
            row.rowd = fabs(rr - ui_tv_row);
            row.born = ui_tv_born;
            row.sm = sm;
            ui_tv_row_draw(is, &row, hs, hi, dt, now, ep);
        }
        if (!sm && ep > 0.9 && W > 480)         /* a quiet hint under the rows */
            ui_label_c(W / 2, H - 46, "Type to search     Enter plays     Esc closes", 13, 255, 255, 255, (int)(95 * ep * (vm ? 1.0 - ui_sf_p : 1.0)));
    } else if (ui_tv_q[0] && cfg_tv_list) {     /* v74: the List view, searching */
        ui_tv_list_search(is, dt, now, ep, hs, hi, ctop, cbot, sm);
    } else if (ui_tv_q[0]) {                    /* searching: the sections one under the other on a page that scrolls (v64) */
        double avail = cbot - ctop, total = 0.0, maxs, topv[4], hv[4];
        int sh = (int)av_clipd(FFMIN(avail / 2.0 - 60.0, W * 0.2), 36.0, 260.0), tr, tg, tb, hk, hn = 0;      /* two sections fit a page */
        SDL_Rect pclip;

        ui_tv_theme(&tr, &tg, &tb);
        for (s = 0; s < 4; s++) {               /* where each section starts on the page */
            topv[s] = total;
            hv[s] = ui_tv_sec[s].n > 0 ? sh + 60.0 : 56.0;      /* a section with nothing in it is only its title and a line */
            total += hv[s];
        }
        maxs = FFMAX(total - avail, 0.0);
        if (ui_tv_act != ui_tv_last_act) {      /* the section the keys moved to comes into sight */
            ui_tv_last_act = ui_tv_act;
            if (topv[ui_tv_act] < ui_tv_vt)
                ui_tv_vt = topv[ui_tv_act];
            else if (topv[ui_tv_act] + hv[ui_tv_act] > ui_tv_vt + avail)
                ui_tv_vt = topv[ui_tv_act] + hv[ui_tv_act] - avail;
        }
        ui_tv_vt = av_clipd(ui_tv_vt, 0.0, maxs);
        ui_tv_vs += (ui_tv_vt - ui_tv_vs) * (1.0 - exp(-dt * 12.0));
        if (fabs(ui_tv_vt - ui_tv_vs) < 0.5)
            ui_tv_vs = ui_tv_vt;
        else
            ui_tv_moving = 1;
        ui_tv_vs = av_clipd(ui_tv_vs, 0.0, maxs);
        pclip.x = 0;                            /* v76: the page goes up behind the floating controls */
        pclip.y = 0;
        pclip.w = W;
        pclip.h = cbot;
        SDL_RenderSetClipRect(renderer, &pclip);
        for (s = 0; s < 4; s++) {
            UiTvSec *sec = &ui_tv_sec[s];
            UiTvRow row;
            int top = ctop + (int)(topv[s] - ui_tv_vs), hy = top + 12, a = s == ui_tv_act ? 235 : 150;
            char head[96];
            SDL_Rect mark;

            ui_tv_secy[s][0] = FFMAX(top, ctop);
            ui_tv_secy[s][1] = FFMIN(top + (int)hv[s], ctop + (int)avail);
            snprintf(head, sizeof(head), "%s", ui_tv_title[s]);
            mark.x = 24;
            mark.y = hy - 7;
            mark.w = 3;
            mark.h = 14;
            SDL_SetRenderDrawColor(renderer, tr, tg, tb, a);
            ui_pill(&mark);
            ui_label(34, hy, head, sm ? 14 : 16, 255, 255, 255, a);
            if (sec->n > 0) {
                char cnt[24];

                snprintf(cnt, sizeof(cnt), "%d", sec->n);
                ui_label(34 + ui_text_width(head, sm ? 14 : 16) + 10, hy, cnt, sm ? 12 : 13, 255, 255, 255, 110);
            }
            sec->target = av_clip(sec->target, 0, FFMAX(sec->n - 1, 0));
            sec->pos += (sec->target - sec->pos) * (1.0 - exp(-dt * 9.0));
            if (fabs(sec->target - sec->pos) < 0.003)
                sec->pos = sec->target;
            else
                ui_tv_moving = 1;
            if (sec->n == 0) {
                const char *msg = (s > 0 && ui_tv_scan_state == 1) ? "Looking through your folders..." : "Nothing matches";

                ui_label(34, top + 12 + 28, msg, 14, 255, 255, 255, 95);
                continue;
            }
            row.sec = s;
            row.first = 0;
            row.count = sec->n;
            row.pos = sec->pos;
            row.sw = (int)(sh * (s == 2 ? 1.22 : 1.75));            /* v39: music tiles sit closer (v63: Music is the third section) */
            row.cx = 28 + row.sw / 2;                               /* v64: the first item starts at the far left, under its title */
            row.cy = top + 24 + sh / 2 + 6;
            row.sh = sh;
            {                                                       /* v67: the spacing follows the shape of the tiles in the section (covers are square, videos are wide) */
                double am = 1.0;
                int ai;

                for (ai = 0; ai < FFMIN(sec->n, 12); ai++) {
                    double a = ui_cov_aspect(sec->h[ai].path);

                    if (a > am)
                        am = a;
                }
                row.pitch = sh * (0.925 * av_clipd(am, 1.0, 1.78) + 0.11);
            }
            row.rowd = s == ui_tv_act ? 0.0 : 0.45;
            row.born = sec->born;
            row.sm = sm;
            ui_tv_row_draw(is, &row, hs, hi, dt, now, ep);
        }
        SDL_RenderSetClipRect(renderer, NULL);
        for (hk = 0; hk < ui_tvh_n; hk++)       /* a tile that is scrolled out of sight cannot be hit */
            if (ui_tvh[hk].r.y + ui_tvh[hk].r.h / 2 >= 0 && ui_tvh[hk].r.y + ui_tvh[hk].r.h / 2 < cbot)
                ui_tvh[hn++] = ui_tvh[hk];
        ui_tvh_n = hn;
        if (ui_tv_scan_state == 1)
            ui_tv_moving = 1;                   /* the folders are still being read: the lists grow */
    }
    SDL_RenderSetClipRect(renderer, NULL);
    /* v76: floating glass: the search box and its buttons are drawn after the tiles, which scroll behind them */
    {
        int r, g, b, ipx = sm ? 16 : 18, tpx = sm ? 15 : 18, ix = box.x + (sm ? 12 : 16), tx = ix + ipx + 10, cy = box.y + box.h / 2;
        int al = (int)(255 * ep * (vm ? 1.0 - ui_sf_p : 1.0)), fw = box.x + box.w - 18 - tx;      /* fw: the room the text has */
        char vis[128];
        SDL_Rect caret;

        SDL_Texture *fb = ui_tv_sbox_ok ? ui_float_blur(box.y + box.h + 24) : NULL;     /* v76: floating glass: what is behind the controls now */

        if (!vm || ui_sf_p < 0.5)               /* v57: no search box in the Stripfilm layout */
            ui_float_glass(&box, fb, al, 0);
        if (ui_tv_sbox_ok)
            ui_ib_add(&box);                    /* v90b */
        ui_tv_theme(&r, &g, &b);
        if (ui_tv_pbtn_ok) {                    /* v75: the view button and the size button: each its own dark round background, like the search box */
            int bk, gs = sm ? 16 : 18;

            for (bk = 0; bk < (ui_tv_zbtn_ok ? 2 : 1); bk++) {
                const SDL_Rect *bt = bk ? &ui_tv_zbtn : &ui_tv_pbtn;
                int hot = ui_hov_x >= bt->x && ui_hov_x < bt->x + bt->w && ui_hov_y >= bt->y && ui_hov_y < bt->y + bt->h;

                ui_float_glass(bt, fb, al, hot);        /* v76 */
                if (!bk) {                      /* the icon shows the view a click goes to (as in the file picker) */
                    ui_icon(cfg_tv_list ? UI_IC_GRID : UI_IC_LIST, bt->x + (bt->w - gs) / 2, bt->y + bt->h / 2, gs, 210, 210, 210,
                            al * (hot ? 255 : 200) / 255);
                } else {                        /* v76: the size: its own icon */
                    ui_icon(UI_IC_TSIZE, bt->x + (bt->w - gs) / 2, bt->y + bt->h / 2, gs, 210, 210, 210,
                            al * (hot ? 255 : 200) / 255);
                }
            }
        }
        if (ui_tv_xbtn_ok) {                    /* v90b: the x: it closes the search, like Esc */
            int hotx = ui_hov_x >= ui_tv_xbtn.x && ui_hov_x < ui_tv_xbtn.x + ui_tv_xbtn.w && ui_hov_y >= ui_tv_xbtn.y &&
                       ui_hov_y < ui_tv_xbtn.y + ui_tv_xbtn.h, gx = sm ? 14 : 16;

            ui_float_glass(&ui_tv_xbtn, fb, al, hotx);
            ui_icon(UI_IC_X, ui_tv_xbtn.x + (ui_tv_xbtn.w - gx) / 2, ui_tv_xbtn.y + ui_tv_xbtn.h / 2, gx, 210, 210, 210,
                    al * (hotx ? 255 : 200) / 255);
        }
        ui_icon(UI_IC_SEARCH, ix, cy, ipx, 210, 210, 210, al);
        if (ui_tv_q[0]) {
            snprintf(vis, sizeof(vis), "%s", ui_tv_q);
            while (vis[0] && ui_text_width(vis, tpx) > fw) {    /* too long for the box: the end of it stays in sight, with the caret */
                int n = 1;

                while ((vis[n] & 0xC0) == 0x80)
                    n++;                        /* a whole character at a time */
                memmove(vis, vis + n, strlen(vis + n) + 1);
            }
            ui_label(tx, cy, vis, tpx, 255, 255, 255, al);
            caret.x = tx + ui_text_width(vis, tpx) + 2;
        } else {
            snprintf(vis, sizeof(vis), "%s", "Search the queue, your videos and your music");
            ui_fit_text(vis, tpx, fw);          /* cut with ... when the box is narrow */
            ui_label(tx, cy, vis, tpx, 255, 255, 255, al * 82 / 100);
            caret.x = tx - 2;
        }
        if (ui_tv_searching || ui_tv_q[0]) {    /* a caret in the bar color that blinks */
            if (fmod(t, 1.0) < 0.6) {
                caret.y = cy - (sm ? 9 : 11);
                caret.w = 2;
                caret.h = sm ? 18 : 22;
                SDL_SetRenderDrawColor(renderer, r, g, b, al);
                SDL_RenderFillRect(renderer, &caret);
            }
            ui_tv_moving = 1;
        }
    }
    if (ui_tv_drag && ui_tv_press >= 0 && ui_tv_pressec == -1 && ui_tv_press < q_count) {       /* the tile that is being dragged, under the mouse */
        SDL_Rect g;
        int hs2, hi2;
        const char *p = q_items[ui_tv_press];
        double asp = ui_cov_aspect(p);

        {                                       /* v43: near an edge the view scrolls, so the tile can be taken further than the ones in sight */
            static int64_t last_scroll = 0;
            double ex = FFMIN(W * 0.09, 170.0), ey = FFMIN(H * 0.13, 130.0), depth = 0.0;
            int dx = 0, dy = 0;

            if (ui_hov_x >= 0 && ui_hov_x < ex) {
                dx = -1;
                depth = 1.0 - ui_hov_x / ex;
            } else if (ui_hov_x > W - ex) {
                dx = 1;
                depth = 1.0 - (W - ui_hov_x) / ex;
            }
            if (ui_hov_y >= 0 && ui_hov_y < ey) {
                dy = -1;
                depth = FFMAX(depth, 1.0 - ui_hov_y / ey);
            } else if (ui_hov_y > H - ey) {
                dy = 1;
                depth = FFMAX(depth, 1.0 - (H - ui_hov_y) / ey);
            }
            if ((dx || dy) && !ui_tv_q[0]) {
                if (now - last_scroll > (int64_t)((400.0 - 280.0 * av_clipd(depth, 0.0, 1.0)) * 1000.0)) {
                    last_scroll = now;
                    ui_tv_step(is, dx, dy);     /* one tile (or row) at a time, quicker the nearer the edge */
                }
                ui_tv_moving = 1;
            }
        }
        if (vm && ui_sf_mode && ui_sf_p > 0.5) {  /* v58: in the Stripfilm view the dragged tile stays the size of a tile of the strip */
            ui_sf_put(p, 0, ui_hov_x, ui_hov_y, ui_sf_tw, ui_sf_th, 0, 0.0, 215, 255, 0, &g);
        } else {
            g.h = (int)FFMIN(H * 0.2, 140);
            g.w = asp > 0.0 ? (int)(g.h * asp) : g.h;
            if (cfg_tv_list) {                  /* v77: in the List view it is the size of the tiles (a touch larger) */
                UiTvLL gl;
                int maxw;

                ui_tv_ll(W, sm, !ui_tv_has_video(), 1, &gl);
                maxw = (int)(gl.tw * 1.08 + 0.5);
                g.h = (int)(gl.th * 1.08 + 0.5);
                g.w = asp > 0.0 ? (int)(g.h * asp) : g.h;
                if (g.w > maxw) {               /* a very wide picture: the same fit as in its place in the list */
                    g.w = maxw;
                    g.h = (int)(g.w / asp);
                }
            }
            g.x = ui_hov_x - g.w / 2;
            g.y = ui_hov_y - g.h / 2;
            ui_tv_tile(p, &g, 215, 255);
        }
        if (ui_tv_hit_at(ui_hov_x, ui_hov_y, &hs2, &hi2) && hs2 == -1 && hi2 != ui_tv_press) {      /* the place it would take */
            SDL_Rect m = { 0, 0, 0, 0 };
            int k;

            for (k = ui_tvh_n - 1; k >= 0; k--)
                if (ui_tvh[k].sec == -1 && ui_tvh[k].item == hi2) {
                    m = ui_tvh[k].r;
                    break;
                }
            SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255),
                                   av_clip(cfg_bar_b + 40, 0, 255), 220);
            SDL_RenderDrawRect(renderer, &m);
        }
        ui_tv_moving = 1;
    }
    if (!ui_tv_q[0] && vm && ui_sf_p > 0.004)
        ui_sf_draw_big(is, ep, now);            /* v60: the large tile, after the rows */
    if (ui_tvc_open)
        ui_tvc_draw(is);
    if (ui_tvp_open)
        ui_tvp_draw(is);                        /* v74 */
    SDL_RenderSetClipRect(renderer, NULL);
}

/* ---- the mouse ---- */
static int ui_tv_click(VideoState *is, int x, int y)
{
    int sec, item;

    if (ui_tv_on(is) && ui_tv_cap(is) && !ui_sf_mode && ui_tv_xbtn_ok && !ui_tvc_open && !ui_tvp_open &&
        x >= ui_tv_xbtn.x && x < ui_tv_xbtn.x + ui_tv_xbtn.w && y >= ui_tv_xbtn.y && y < ui_tv_xbtn.y + ui_tv_xbtn.h) {
        ui_tv_q[0] = 0;                         /* v90b: the x: the search ends, as with Esc */
        ui_tv_searching = 0;
        ui_tv_search();
        ui_tv_moving = 1;
        is->force_refresh = 1;
        return 1;
    }

    if (ui_tv_on(is) && ui_tv_cap(is) && !ui_sf_mode && ui_tv_zbtn_ok && !ui_tvc_open && !ui_tvp_open &&
        x >= ui_tv_zbtn.x && x < ui_tv_zbtn.x + ui_tv_zbtn.w && y >= ui_tv_zbtn.y && y < ui_tv_zbtn.y + ui_tv_zbtn.h) {
        ui_tv_size_next(is);                    /* v75: the size button */
        ui_pv_request(NULL);
        return 1;
    }
    if (ui_tv_on(is) && ui_tv_cap(is) && !ui_sf_mode && ui_tv_pbtn_ok && !ui_tvc_open && !ui_tvp_open &&
        x >= ui_tv_pbtn.x && x < ui_tv_pbtn.x + ui_tv_pbtn.w && y >= ui_tv_pbtn.y && y < ui_tv_pbtn.y + ui_tv_pbtn.h) {
        ui_tvp_pick(is, cfg_tv_list ? 0 : 1);   /* v75: the view button: Grid view <-> List view */
        ui_pv_request(NULL);
        ui_tv_moving = 1;
        is->force_refresh = 1;
        return 1;
    }
    if (ui_tv_on(is) && ui_tv_cap(is) && !ui_sf_mode && ui_tv_sbox_ok && !ui_tvc_open && !ui_tvp_open &&
        x >= ui_tv_sbox.x && x < ui_tv_sbox.x + ui_tv_sbox.w && y >= ui_tv_sbox.y && y < ui_tv_sbox.y + ui_tv_sbox.h) {
        ui_tv_searching = 1;                    /* v65: a tap on the box: the caret blinks and the keys type into it */
        SDL_StartTextInput();
        ui_tv_moving = 1;
        is->force_refresh = 1;
        return 1;
    }
    if (!ui_tv_hit_at(x, y, &sec, &item))
        return 0;
    ui_tv_press = item;
    ui_tv_pressec = sec;
    ui_tv_drag = 0;
    ui_tv_px = x;
    ui_tv_py = y;
    return 1;
}

static int ui_tv_motion(VideoState *is, int x, int y)
{
    ui_hov_x = x;
    ui_hov_y = y;
    if (ui_tv_press < 0)
        return 0;
    if (!ui_tv_drag && ui_tv_pressec == -1 && (FFABS(x - ui_tv_px) >= 8 || FFABS(y - ui_tv_py) >= 8)) {
        ui_tv_drag = 1;                         /* held and moved: the tile is dragged to a new place in the queue */
        SDL_CaptureMouse(SDL_TRUE);
    }
    is->force_refresh = 1;
    return 1;
}

static int ui_tv_release(VideoState *is, int x, int y)
{
    int item = ui_tv_press, sec = ui_tv_pressec, s2, i2;

    if (item < 0)
        return 0;
    ui_tv_press = -1;
    if (ui_tv_drag) {
        ui_tv_drag = 0;
        SDL_CaptureMouse(SDL_FALSE);
        if (ui_tv_hit_at(x, y, &s2, &i2) && s2 == -1 && i2 != item && item < q_count) {
            queue_move(item, i2);               /* dropped on another tile: it takes that place */
            ui_tv_focus = i2;
        }
    } else if (sec == -1) {
        if (ui_sf_active(is) || item == ui_tv_focus)    /* v57: in the strip a tap plays the tile */
            ui_tv_play(is, q_items[av_clip(item, 0, q_count - 1)]);     /* a tap on the tile in focus plays it */
        else
            ui_tv_focus = item;                 /* a tap on another tile brings it into focus */
    } else if (sec >= 0 && sec < 4) {
        if (item == ui_tv_sec[sec].target && ui_tv_act == sec)
            ui_tv_play(is, ui_tv_sec[sec].h[av_clip(item, 0, FFMAX(ui_tv_sec[sec].n - 1, 0))].path);
        else {
            ui_tv_act = sec;
            ui_tv_sec[sec].target = item;
        }
    }
    ui_tv_moving = 1;
    is->force_refresh = 1;
    return 1;
}

/* ---- v39: what is under the mouse in the view: the tile that plays, and the right-click menu ---- */
static const char *ui_tv_item_path(int sec, int item)
{
    if (item < 0)
        return NULL;
    if (sec == -1)
        return item < q_count ? q_items[item] : NULL;
    if (sec >= 0 && sec < 4 && item < ui_tv_sec[sec].n)
        return ui_tv_sec[sec].h[item].path;
    return NULL;
}

static int ui_tv_ext_is(const char *path, int kind)
{
    const char *dot = strrchr(path, '.'), *slash = strrchr(path, '/');
    int i;

    if (!dot || (slash && dot < slash))
        return 0;
    for (i = 0; ui_tv_ext[kind][i]; i++)
        if (!av_strcasecmp(dot + 1, ui_tv_ext[kind][i]))
            return 1;
    return 0;
}

/* The video under the mouse starts to play in its tile after a short rest, and stops a moment after the mouse has left it */
static void ui_tv_hover_preview(int hs, int hi, int64_t now)
{
    static char dw[4096];
    static int64_t since = 0, lost = 0;
    const char *p = hs >= -1 ? ui_tv_item_path(hs, hi) : NULL;

    if (p && ui_tv_ext_is(p, 1) && !ui_tv_is_playing(p)) {
        lost = 0;
        if (strcmp(p, dw)) {
            snprintf(dw, sizeof(dw), "%s", p);
            since = now;
        }
        if (now - since >= 300000)
            ui_pv_request(p);
        else
            ui_tv_moving = 1;
    } else {
        dw[0] = 0;
        if (!lost)
            lost = now;
        if (now - lost > 400000)
            ui_pv_request(NULL);
    }
}

#define UI_TVC_ROW 38
static int ui_tvc_x = 0, ui_tvc_y = 0, ui_tvc_hover = -1, ui_tvc_n = 0, ui_tvc_act[5];
static char ui_tvc_path[4096];
static const char * const ui_tvc_label[5] = { "Play", "Play next", "Add to queue", "Remove from queue", "Add to playlist" };

static int ui_tv_qindex(const char *path)       /* the place of a file in the queue (the same file under another name counts), or -1 */
{
    int i, idx = -1;
    char *rp;

    for (i = 0; i < q_count && idx < 0; i++)
        if (!strcmp(q_items[i], path))
            idx = i;
    if (idx >= 0)
        return idx;
    rp = realpath(path, NULL);
    for (i = 0; rp && i < q_count && idx < 0; i++) {
        char *rq = realpath(q_items[i], NULL);

        if (rq && !strcmp(rq, rp))
            idx = i;
        free(rq);
    }
    free(rp);
    return idx;
}

static SDL_Rect ui_tvc_rect(int ww, int wh)
{
    SDL_Rect r;
    int i, w = 0;

    for (i = 0; i < ui_tvc_n; i++)
        w = FFMAX(w, ui_text_width(ui_tvc_label[ui_tvc_act[i]], 18));
    r.w = w + 56;
    r.h = ui_tvc_n * UI_TVC_ROW + 16;
    r.x = av_clip(ui_tvc_x, 8, FFMAX(ww - r.w - 8, 8));
    r.y = av_clip(ui_tvc_y, 8, FFMAX(wh - r.h - 8, 8));
    return r;
}

static int ui_tvc_hit(const SDL_Rect *r, int x, int y)
{
    if (x < r->x || x >= r->x + r->w || y < r->y + 8 || y >= r->y + 8 + ui_tvc_n * UI_TVC_ROW)
        return -1;
    return (y - r->y - 8) / UI_TVC_ROW;
}

static void ui_tvc_draw(VideoState *is)
{
    SDL_Rect r = ui_tvc_rect(is->width, is->height);
    int i, ry;

    ui_glass(&r, 16);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    for (i = 0; i < ui_tvc_n; i++) {
        ry = r.y + 8 + i * UI_TVC_ROW;
        ui_label(r.x + 30, ry + UI_TVC_ROW / 2, ui_tvc_label[ui_tvc_act[i]], 18, 240, 240, 240, i == ui_tvc_hover ? 255 : 205);
        if (i == ui_tvc_hover) {
            SDL_Rect dot = { r.x + 13, ry + UI_TVC_ROW / 2 - 3, 6, 6 };

            SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255),
                                   av_clip(cfg_bar_b + 40, 0, 255), 235);
            ui_pill(&dot);
        }
    }
    ui_tv_moving = 1;
    ui_ink_dark = 0;                            /* v83: as above */
}

static void ui_tvc_do(VideoState *is, int act)
{
    char path[4096];
    int idx;

    snprintf(path, sizeof(path), "%s", ui_tvc_path);
    ui_tvc_open = 0;
    ui_tvc_hover = -1;
    switch (act) {
    case 0:                                     /* Play */
        ui_tv_play(is, path);
        break;
    case 1:                                     /* Play next: right after the item that plays */
        idx = ui_tv_qindex(path);
        if (idx < 0) {
            queue_add(path);
            idx = ui_tv_qindex(path);
        }
        if (idx >= 0 && idx != q_pos && idx != q_pos + 1)
            queue_move(idx, idx > q_pos ? q_pos + 1 : q_pos);
        break;
    case 2:                                     /* Add to queue */
        if (ui_tv_qindex(path) < 0)
            queue_add(path);
        break;
    case 4:                                     /* v54: Add to playlist */
        ui_apl_for_path(path, ui_tvc_x, ui_tvc_y);
        break;
    default:                                    /* Remove from queue */
        idx = ui_tv_qindex(path);
        if (idx >= 0 && idx != q_pos)
            queue_remove(idx);
        break;
    }
    if (ui_tv_q[0] && act != 0) {               /* "In this queue" follows what changed; the rest of the view stays as it is (v64) */
        UiTvSec keep[4];
        double vs = ui_tv_vs, vt = ui_tv_vt;
        int ka = ui_tv_act, s;

        for (s = 0; s < 4; s++)
            keep[s] = ui_tv_sec[s];             /* only pos, target and born are used again (the lists are rebuilt) */
        ui_tv_keep_scan = 1;                    /* the folders are not read again */
        ui_tv_search();
        ui_tv_keep_scan = 0;
        for (s = 0; s < 4; s++) {               /* every section keeps its place and its animation: no new spring-in */
            ui_tv_sec[s].target = av_clip(keep[s].target, 0, FFMAX(ui_tv_sec[s].n - 1, 0));
            ui_tv_sec[s].pos = av_clipd(keep[s].pos, 0.0, FFMAX(ui_tv_sec[s].n - 1, 0));
            ui_tv_sec[s].born = keep[s].born;
        }
        if (ui_tv_sec[ka].n > 0)
            ui_tv_act = ka;
        ui_tv_vs = vs;                          /* and the page stays scrolled where it was */
        ui_tv_vt = vt;
        ui_tv_last_act = ui_tv_act;
    }
    ui_tv_moving = 1;
    is->force_refresh = 1;
}

/* The mouse, while the view is open: right-click on a tile opens its menu, and the menu owns the mouse until it closes */
static int ui_tv_ctx_mouse(VideoState *is, SDL_Event *ev)
{
    SDL_Rect r;
    int x, y, hit, sec, item, qi, n = 0;
    const char *p;

    if (ev->type != SDL_MOUSEBUTTONDOWN && ev->type != SDL_MOUSEMOTION)
        return 0;
    if (!ui_tv_on(is)) {
        ui_tvc_open = 0;
        ui_tvp_open = 0;
        return 0;
    }
    x = ev->type == SDL_MOUSEMOTION ? ev->motion.x : ev->button.x;
    y = ev->type == SDL_MOUSEMOTION ? ev->motion.y : ev->button.y;
    if (ui_tvp_open) {                          /* v74: the menu of the small tiles owns the mouse until it closes */
        r = ui_tvp_rect(is->width, is->height);
        hit = ui_tvp_hit(&r, x, y);
        if (ev->type == SDL_MOUSEMOTION)
            ui_tvp_hover = hit;
        else if (ev->button.button == SDL_BUTTON_LEFT && hit >= 0)
            ui_tvp_pick(is, hit);
        else
            ui_tvp_open = 0;                    /* a click anywhere else closes it */
        ui_wake();
        is->force_refresh = 1;
        return 1;
    }
    if (ui_tvc_open) {
        r = ui_tvc_rect(is->width, is->height);
        hit = ui_tvc_hit(&r, x, y);
        if (ev->type == SDL_MOUSEMOTION)
            ui_tvc_hover = hit;
        else if (ev->button.button == SDL_BUTTON_LEFT && hit >= 0)
            ui_tvc_do(is, ui_tvc_act[hit]);
        else
            ui_tvc_open = 0;                    /* a click anywhere else closes it */
        ui_wake();
        is->force_refresh = 1;
        return 1;
    }
    if (ev->type != SDL_MOUSEBUTTONDOWN || ev->button.button != SDL_BUTTON_RIGHT || ui_tv_drag)
        return 0;
    if (!ui_tv_hit_at(x, y, &sec, &item) || !(p = ui_tv_item_path(sec, item)))
        return 0;
    snprintf(ui_tvc_path, sizeof(ui_tvc_path), "%s", p);
    qi = ui_tv_qindex(p);
    ui_tvc_act[n++] = 0;                        /* Play */
    if (qi < 0 || (qi != q_pos && qi != q_pos + 1))
        ui_tvc_act[n++] = 1;                    /* Play next */
    if (qi < 0)
        ui_tvc_act[n++] = 2;                    /* Add to queue */
    else if (qi != q_pos)
        ui_tvc_act[n++] = 3;                    /* Remove from queue */
    ui_tvc_act[n++] = 4;                        /* v54: Add to playlist */
    ui_tvc_n = n;
    ui_tvc_x = x;
    ui_tvc_y = y;
    ui_tvc_hover = -1;
    ui_tvc_open = 1;
    ui_pv_request(NULL);
    ui_wake();
    is->force_refresh = 1;
    return 1;
}

static void ui_flow_draw(VideoState *is)
{
    enum { NEQ = 72 };
    int sm, npx, gy, hov_i = -1;
    static float eq[NEQ], lvl = 0.0f;
    static int64_t eq_at = 0;
    int64_t now = av_gettime_relative();
    int W = is->width, H = is->height, i, j, pass, cx, cy, ci, nb, bw, maxh;
    double dt, B, d, ad, sc, off, s, t = now / 1000000.0, pitch, amp;
    SDL_Rect sk, vo, tile, bar;
    char name[320], num[48];
    int al, md, have, b0, b1, q, mid, chh, nal;
    float wv[UI_WAVE_N];

    if (!ui_flow_on(is) || W < 260 || H < 200) {
        ui_flow_n = 0;
        ui_flow_moving = 0;
        ui_tp_stop();
        ui_sf_lift_px = 0;
        return;
    }
    if (ui_tv_on(is)) {                         /* v37: the tiled view draws instead */
        ui_tv_draw(is);
        return;
    }
    ui_sf_lift_px = 0;
    ui_flow_vmode = ui_flow_video(is);          /* over a video: tiles in their own shape, no disc */
    if (!ui_flow_vmode) {                       /* an audio item shows the queue view: a video that follows keeps it (L goes to the full screen video) */
        ui_vflow = 1;
        ui_vflow_p = 1.0;
        ui_vflow_ep = 1.0;
    }
    ui_tp_tick(is);
    if (now - ui_tile_seen > 350000)
        ui_tile_born = now;                     /* the view has just opened: the tiles glide in */
    ui_tile_seen = now;
    if (ui_hov_x >= 0 && !ui_flow_dragging && !ui_menu_open && !ui_prefs_open)
        hov_i = ui_flow_cover_at(is, ui_hov_x, ui_hov_y);
    dt = ui_flow_t ? av_clipd((now - ui_flow_t) / 1000000.0, 0.0, 0.1) : 0.0;
    ui_flow_t = now;
    {                                           /* the video shrinks into its tile (or grows back) smoothly when L is pressed */
        double want = ui_vflow ? 1.0 : 0.0, dtv = ui_vflow_t ? av_clipd((now - ui_vflow_t) / 1000000.0, 0.0, 0.1) : 0.0;

        ui_vflow_t = now;
        ui_vflow_p += (want - ui_vflow_p) * (1.0 - exp(-dtv * (want > 0.5 ? 8.0 : 12.0)));      /* growing back is quicker */
        if (fabs(want - ui_vflow_p) < 0.004)
            ui_vflow_p = want;
        ui_vflow_ep = ui_vflow_p * ui_vflow_p * (3.0 - 2.0 * ui_vflow_p);
    }
    if (q_pos != ui_flow_last_q) {              /* a new item started: the row glides to it */
        ui_flow_last_q = q_pos;
        ui_flow_target = q_pos;
        ui_flow_touch = 0;
    }
                                                /* the row stays where it was swiped to until a tap outside the tiles */
    ui_flow_target = av_clip(ui_flow_target, 0, q_count - 1);
    if (ui_flow_free_on && q_pos != ui_flow_free_q)
        ui_flow_free_on = 0;                    /* v67: a new item started: the row glides to it */
    if (ui_flow_free_on && !ui_flow_sd && now - ui_flow_free_t > 160000) {     /* v67: the fingers are off: the row settles on the nearest item */
        ui_flow_target = av_clip((int)floor(ui_flow_free + 0.5), 0, q_count - 1);
        ui_flow_free_on = 0;
    }
    if (ui_flow_free_on) {                      /* v67: the row follows the fingers, item by item and in between */
        double fg = av_clipd(ui_flow_free, 0.0, q_count - 1);

        ui_flow_pos += (fg - ui_flow_pos) * (1.0 - exp(-dt * 18.0));
        ui_flow_moving = 1;
    } else {
        ui_flow_pos += (ui_flow_target - ui_flow_pos) * (1.0 - exp(-dt * 10.0));
        ui_flow_moving = fabs(ui_flow_target - ui_flow_pos) > 0.003;
        if (!ui_flow_moving)
            ui_flow_pos = ui_flow_target;
    }
    if (ui_vflow_p != (ui_vflow ? 1.0 : 0.0))
        ui_flow_moving = 1;                     /* the video is still shrinking into its tile, or growing back: keep drawing */
    if (!is->paused)
        ui_flow_ang = fmod(ui_flow_ang + dt * 0.9, 6.28318531);        /* about one turn every 7 seconds */
    {                                           /* v70: the room for the disc opens when the playing item is in focus, and closes when the row moves to another one: the tiles to the right glide */
        double want = (!ui_flow_vmode && q_pos >= 0 && fabs(ui_flow_pos - q_pos) < 0.5) ? 1.0 : 0.0;

        ui_flow_gap += (want - ui_flow_gap) * (1.0 - exp(-dt * 6.0));
        if (fabs(want - ui_flow_gap) < 0.004)
            ui_flow_gap = want;
        else
            ui_flow_moving = 1;
    }
    lvl += ((is->paused ? 0.0f : av_clipf(is->level * 4.0f, 0.0f, 1.0f)) - lvl) * 0.25f;
    if (now - eq_at > 45000 || now < eq_at) {
        memmove(eq, eq + 1, sizeof(float) * (NEQ - 1));
        eq[NEQ - 1] = lvl;
        eq_at = now;
    }

    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    {                                           /* video tiles: as big as the window allows (a wide picture fills the width, a tall one the height) */
        double ar = 1.0;

        if (ui_flow_vmode && is->video_st && is->video_st->codecpar->height > 0)
            ar = av_clipd((double)is->video_st->codecpar->width / is->video_st->codecpar->height, 1.0, 1.8);
        B = ui_flow_vmode ? FFMIN(W * 0.52, H * 0.58 * ar) : FFMIN(W * 0.30, H * 0.44);
    }
    cx = W / 2 - (ui_flow_vmode ? 0 : (int)(B * 0.12));
    chh = (int)B;                               /* the height of the middle tile */
    cy = (int)(H * (ui_flow_vmode ? 0.38 : 0.40));
    ui_flow_n = 0;
    ci = av_clip((int)(ui_flow_pos + 0.5), 0, q_count - 1);

    {
        SDL_Rect ui_flow_rects[11], cut, dcl;
        double tl[11];
        int ok[11];

        for (i = ci - 5; i <= ci + 5; i++) {    /* first, where every cover sits */
            int e = i - (ci - 5);

            ok[e] = i >= 0 && i < q_count;
            if (!ok[e])
                continue;
            d = i - ui_flow_pos;
            ad = fabs(d);
            sc = 1.0 - ((ui_flow_vmode && i != q_pos && ui_cov_aspect(q_items[i]) > 0.0) ? 0.16 : 0.40) * FFMIN(ad, 1.0) -
                 0.06 * FFMAX(FFMIN(ad, 3.0) - 1.0, 0.0);
            off = ui_flow_off(B, d);
            if (ui_flow_vmode && i != q_pos) {  /* the other tiles slide out from behind the video and grow a little */
                off *= 0.55 + 0.45 * ui_vflow_ep;
                sc *= 0.8 + 0.2 * ui_vflow_ep;
            }
            s = ui_flow_slot(i, B, W, H) * sc;
            tl[e] = av_clipd(d, -1.0, 1.0) * (0.45 + 1.1 * fmod(i * 0.61803398875 + 0.3, 1.0));    /* each cover turns a little differently */
            if (ui_flow_vmode)
                tl[e] = -tl[e];                 /* over a video the row is convex: the edge nearest the middle is the tall one, like the outside of a cylinder */
            ui_flow_rects[e].w = (int)(s * (1.0 - 0.14 * fabs(tl[e])));         /* a turned cover is narrower */
            ui_flow_rects[e].h = (int)s;
            ui_flow_rects[e].x = cx + (int)(off - s / 2);
            if (d < 0)
                ui_flow_rects[e].x += (int)s - ui_flow_rects[e].w;              /* the edge nearest the middle stays put */
            ui_flow_rects[e].y = cy - (int)(s / 2);
            {                                   /* a video keeps its own shape (whatever is playing): fitted into the square slot, centred in it */
                int sw = ui_flow_rects[e].w, sh = ui_flow_rects[e].h, nw, nh;

                ui_flow_fit(i, sw, sh, &nw, &nh);
                ui_flow_rects[e].x += (sw - nw) / 2;
                ui_flow_rects[e].y += (sh - nh) / 2;
                ui_flow_rects[e].w = nw;
                ui_flow_rects[e].h = nh;
            }
        }
        {                                       /* the labels and bars go under the middle picture: its height is eased between the two nearest items, so they do not jump */
            int i0 = av_clip((int)floor(ui_flow_pos), 0, q_count - 1), i1 = FFMIN(i0 + 1, q_count - 1), pw, h0, h1;
            double f = av_clipd(ui_flow_pos - i0, 0.0, 1.0);

            ui_flow_fit(i0, (int)ui_flow_slot(i0, B, W, H), (int)ui_flow_slot(i0, B, W, H), &pw, &h0);
            ui_flow_fit(i1, (int)ui_flow_slot(i1, B, W, H), (int)ui_flow_slot(i1, B, W, H), &pw, &h1);
            chh = (int)(h0 * (1.0 - f) + h1 * f);
        }
        for (pass = 4; pass >= 0; pass--) {     /* then draw them, the far ones first */
            for (i = ci - 5; i <= ci + 5; i++) {
                int e = i - (ci - 5), vx0, vx1, vw;

                if (!ok[e] || (int)(fabs(i - ui_flow_pos) + 0.5) != pass)
                    continue;
                d = i - ui_flow_pos;
                ad = fabs(d);
                tile = ui_flow_rects[e];
                s = tile.w;
                al = (int)(255 * av_clipd(1.6 - 0.35 * ad, 0.12, 1.0));
                md = (int)(255 * av_clipd(1.0 - 0.20 * FFMIN(ad, 2.0), 0.4, 1.0));
                if (ui_flow_vmode && i != q_pos)
                    al = (int)(al * ui_vflow_ep);       /* the other tiles fade in while the video shrinks */
                {                               /* the tiles are alive: they glide in when the view opens, rise under the mouse,
                                                   and the one that plays breathes with the music */
                    double lf = ui_tile_lift[i & 31], goal = (i == hov_i) ? 1.0 : 0.0, en, ease, x1;
                    int dw, dh;

                    lf += (goal - lf) * (1.0 - exp(-dt * 14.0));
                    if (fabs(goal - lf) < 0.004)
                        lf = goal;
                    else
                        ui_flow_moving = 1;
                    ui_tile_lift[i & 31] = lf;
                    en = ui_flow_vmode ? 1.0 : av_clipd(((now - ui_tile_born) / 1000000.0 - ad * 0.05) / 0.45, 0.0, 1.0);
                    if (en < 1.0)
                        ui_flow_moving = 1;
                    x1 = en - 1.0;
                    ease = 1.0 + 2.70158 * x1 * x1 * x1 + 1.70158 * x1 * x1;     /* eases out and overshoots a little */
                    tile.x += (int)((1.0 - ease) * (d < 0 ? -1.0 : d > 0 ? 1.0 : 0.0) * W * 0.12);
                    tile.y += (int)((1.0 - ease) * 36.0);
                    al = (int)(al * en);
                    dw = dh = (i == q_pos && !ui_flow_vmode) ? (int)(tile.w * 0.018 * lvl) : 0;
                    dw += (int)(tile.w * 0.05 * lf);
                    dh += (int)(tile.h * 0.05 * lf);
                    if (dw || dh) {
                        tile.x -= dw / 2;
                        tile.y -= dh / 2 + (int)(6 * lf);
                        tile.w += dw;
                        tile.h += dh;
                    }
                    md = FFMIN(255, md + (int)(40 * lf));
                }

                vx0 = tile.x;                   /* the part of this cover that is not covered by a nearer one */
                vx1 = tile.x + tile.w;
                cut.x = 0;
                cut.y = 0;
                cut.w = W;
                cut.h = H;
                if (d < -0.5 && e + 1 < 11 && ok[e + 1]) {
                    vx1 = FFMIN(vx1, ui_flow_rects[e + 1].x);
                    cut.w = FFMAX(vx1, 0);
                } else if (d > 0.5 && e > 0 && ok[e - 1]) {
                    vx0 = FFMAX(vx0, ui_flow_rects[e - 1].x + ui_flow_rects[e - 1].w);
                    cut.x = av_clip(vx0, 0, W);
                    cut.w = W - cut.x;
                }
                vw = vx1 - vx0;
                if (vw <= 0 || cut.w <= 0)
                    continue;                   /* hidden completely */
                SDL_RenderSetClipRect(renderer, &cut);
                if (i == q_pos && !ui_flow_vmode) {     /* the disc only shows where it sticks out to the right of the cover */
                    dcl.x = FFMAX(tile.x + tile.w, cut.x);
                    dcl.y = 0;
                    dcl.w = FFMAX(cut.x + cut.w - dcl.x, 0);
                    dcl.h = H;
                    if (dcl.w > 0 && ui_flow_gap > 0.02) {
                        SDL_Color dcol;
                        SDL_Texture *dpic = ui_cov_tone(q_items[i], &dcol);

                        SDL_RenderSetClipRect(renderer, &dcl);
                        ui_flow_disc(tile.x + s, cy, s * 0.42, ui_flow_ang, (int)(al * ui_flow_gap), dpic, dcol);     /* centered on the cover's edge: a semicircle shows */
                        SDL_RenderSetClipRect(renderer, &cut);
                    }
                }
                if (ui_flow_vmode && i == q_pos && ui_live_ok) {        /* the video that plays now keeps playing in its tile */
                    SDL_Rect lr = tile;
                    double ep = ui_vflow_ep;

                    if (ep < 1.0) {             /* on its way between the full screen and its tile */
                        lr.x = ui_live_rect.x + (int)((tile.x - ui_live_rect.x) * ep);
                        lr.y = ui_live_rect.y + (int)((tile.y - ui_live_rect.y) * ep);
                        lr.w = ui_live_rect.w + (int)((tile.w - ui_live_rect.w) * ep);
                        lr.h = ui_live_rect.h + (int)((tile.h - ui_live_rect.h) * ep);
                    }
                    ui_flow_quad_round(ui_live_tex, &lr, al, md, tl[e] * ep, (int)(FFMIN(lr.w, lr.h) / 11.0 * ep));
                } else {
                    ui_flow_tile(i, &tile, (ui_flow_dragging && i == ui_flow_press) ? al / 3 : al, md, tl[e]);
                    ui_tp_draw(i, &tile, al, md, tl[e]);        /* the video under the mouse plays on its tile */
                }
                if (i != ci && vw >= 48) {      /* a small, faded title under the part that shows, tilted with its cover */
                    ui_q_name(i, name, 300);
                    ui_fit_text(name, 15, vw);
                    ui_flow_title(name, 15, vx0 + vw / 2, &tile, tl[e], al * 55 / 100);
                    if (i == q_pos)             /* the dot of the item that plays, before its title */
                        ui_flow_title_dot(name, 15, vx0 + vw / 2, &tile, tl[e], al, 6);
                }
                SDL_RenderSetClipRect(renderer, NULL);
                if (ui_flow_n < 16) {           /* a click on a hidden part goes to the cover in front */
                    ui_flow_hit[ui_flow_n].r.x = vx0;
                    ui_flow_hit[ui_flow_n].r.y = tile.y;
                    ui_flow_hit[ui_flow_n].r.w = vw;
                    ui_flow_hit[ui_flow_n].r.h = tile.h;
                    ui_flow_hit[ui_flow_n].idx = i;
                    ui_flow_n++;
                }
            }
        }
    }

    ui_q_name(ci, name, 300);                   /* the name under the middle cover */
    sm = H < 460;                               /* a small window: a smaller name, no counter, fewer bars */
    npx = sm ? 18 : 22;
    gy = cy + chh / 2 + (sm ? 26 : 40);
    ui_fit_text(name, npx, (int)(W * 0.8));
    nal = ui_flow_vmode ? (int)(255 * ui_vflow_ep) : 255;       /* the labels fade in with the tiles */
    ui_label_c(W / 2, gy, name, npx, 255, 255, 255, nal);
    if (ci == q_pos) {                          /* the dot of the item that plays, before its title */
        SDL_Rect pdot;

        pdot.w = 8;
        pdot.h = 8;
        pdot.x = W / 2 - ui_text_width(name, npx) / 2 - 20;
        pdot.y = gy - 4;
        SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255),
                               av_clip(cfg_bar_b + 40, 0, 255), (int)(235 * nal / 255));
        ui_pill(&pdot);
    }
    snprintf(num, sizeof(num), "%d / %d", ci + 1, q_count);
    if (!sm)
        ui_label_c(W / 2, cy + chh / 2 + 70, num, 15, 175, 175, 175, nal);
    {                                           /* a small hint while the row is away from the playing item (a tap outside the tiles also goes back) */
        double want = (ui_flow_target != q_pos && !ui_flow_dragging) ? 1.0 : 0.0;

        ui_flow_hint += (want - ui_flow_hint) * (1.0 - exp(-dt * 12.0));
        if (fabs(want - ui_flow_hint) < 0.01)
            ui_flow_hint = want;
        else
            ui_flow_moving = 1;                 /* keep drawing while it fades */
        if (ui_flow_hint > 0.02) {
            SDL_Rect hr;
            int hw = ui_text_width("Back to playing", 14) + 26, hy = sm ? gy + 24 : cy + chh / 2 + 70;

            hr.w = hw;
            hr.h = 24;
            hr.x = sm ? W / 2 - hw / 2 : W / 2 + ui_text_width(num, 15) / 2 + 18;
            hr.y = hy - 12;
            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, (int)(95 * ui_flow_hint * nal / 255));
            ui_rr_fill(&hr, 12);
            ui_label_c(hr.x + hw / 2, hy, "Back to playing", 14, 255, 255, 255, (int)(255 * ui_flow_hint * nal / 255));
        }
    }

    {                                           /* the bars are always shown, from the left of the window to the right */
        int lab_w = W >= 520 ? 56 : 0, x0 = 24 + lab_w, span = W - 48 - 2 * lab_w, bars_ok = 1;        /* where the bars start, and how wide they spread */

        ui_layout(is, &sk, &vo);
        have = ui_wave_get(q_items[q_pos], wv);         /* the shape of the whole track, once it has been read */
        nb = FFMAX(span / 14, 24);
        pitch = (double)span / nb;
        bw = FFMAX((int)(pitch * 0.55), 2);
        {                                               /* the free space: under the name and counter, over the seek bar */
            int top = cy + chh / 2 + (sm ? 52 : 84), space = sk.y - 12 - top;

            bars_ok = space >= 18;                      /* no room (a small window): no bars, instead of bars over the name */
            mid = top + space / 2;                      /* the bars grow up and down from this line */
            maxh = av_clip(space - 12, 6, 220);         /* the tallest a bar can be */
        }
        (void)b0; (void)b1; (void)q; (void)amp; (void)j; (void)nb; (void)pitch; (void)bw; (void)bar;
        if (bars_ok) {                                  /* one smooth shape, mirrored around the middle line, drawn at once */
            enum { MAXC = 400 };
            static SDL_Vertex wf[MAXC * 4];
            static int wi[MAXC * 18];
            static double hs[MAXC], h2[MAXC], mixw = 0.0;
            static int64_t seen = 0, born = 0;
            int64_t tn = av_gettime_relative();
            int nc = av_clip(span / 4 + 1, 8, MAXC), c, ni = 0, ab = 90 * nal / 255;
            double grow, half = FFMAX(FFMIN(maxh, 120) / 2.0 - 1.5, 1.0);      /* a milder height */
            static double wkeep = 0.0;                  /* the last good time, for the moments the clock has none */
            double wpos = get_master_clock(is), wdur = is->ic ? is->ic->duration / (double)AV_TIME_BASE : 0.0, wfrac = 0.0;
            int wpr = av_clip(cfg_bar_r + 40, 0, 255), wpg = av_clip(cfg_bar_g + 40, 0, 255), wpb = av_clip(cfg_bar_b + 40, 0, 255);

            if (isnan(wpos))
                wpos = wkeep;
            else
                wkeep = wpos;
            if (is->ic && is->ic->start_time != AV_NOPTS_VALUE)
                wpos -= is->ic->start_time / (double)AV_TIME_BASE;
            if (wdur > 0.0)
                wfrac = av_clipd(wpos / wdur, 0.0, 1.0);        /* how much of the track has played */

            if (tn - seen > 400000)
                born = tn;                              /* the view has just opened: the shape rises from the line */
            seen = tn;
            grow = 1.0 - exp(-(tn - born) / 1000000.0 / 0.14);
            if (grow < 0.995)
                ui_flow_moving = 1;
            mixw += ((have ? 1.0 : 0.0) - mixw) * (1.0 - exp(-dt * 4.0));      /* the real shape fades in over the live one */
            if (fabs((have ? 1.0 : 0.0) - mixw) > 0.004)
                ui_flow_moving = 1;
            for (c = 0; c < nc; c++) {
                double u = c / (double)(nc - 1), fb = u * (UI_WAVE_N - 1), fe = u * (NEQ - 1);
                int b = (int)fb, e2 = (int)fe;
                double live, ph, whole;

                live = eq[e2] * (1.0 - (fe - e2)) + eq[FFMIN(e2 + 1, NEQ - 1)] * (fe - e2);
                ph = av_clipd(0.07 + 0.05 * sin(u * 16.0 + t * 2.1) + live * 0.9, 0.0, 1.0);   /* not read yet: the loudness of the last seconds */
                if (have) {
                    whole = wv[b] * (1.0 - (fb - b)) + wv[FFMIN(b + 1, UI_WAVE_N - 1)] * (fb - b);
                    whole *= is->paused ? 0.9 : (0.74 + 0.26 * live);       /* the whole track, moving with the music */
                } else {
                    whole = ph;
                }
                hs[c] = ph + (whole - ph) * mixw;
            }
            for (c = 0; c < nc; c++) {                  /* a little smoothing along the shape */
                double sum = 0.0;
                int k2, cnt = 0;

                for (k2 = -2; k2 <= 2; k2++)
                    if (c + k2 >= 0 && c + k2 < nc) {
                        sum += hs[c + k2];
                        cnt++;
                    }
                h2[c] = sum / cnt;
            }
            for (c = 0; c < nc; c++) {
                double x = x0 + span * c / (double)(nc - 1);
                double hh = 1.5 + av_clipd(h2[c], 0.0, 1.0) * half * grow;
                int k;
                int pl = c <= (int)(wfrac * (nc - 1));          /* the part that has played: the bar color */

                for (k = 0; k < 4; k++) {
                    wf[c * 4 + k].position.x = (float)x;
                    wf[c * 4 + k].color.r = pl ? wpr : 255;
                    wf[c * 4 + k].color.g = pl ? wpg : 255;
                    wf[c * 4 + k].color.b = pl ? wpb : 255;
                    wf[c * 4 + k].color.a = (k == 0 || k == 3) ? 0 : (Uint8)(pl ? 235 * nal / 255 : ab);
                    wf[c * 4 + k].tex_coord.x = wf[c * 4 + k].tex_coord.y = 0.0f;
                }
                wf[c * 4 + 0].position.y = (float)(mid - hh - 1.2);      /* the soft edge, a pixel outside */
                wf[c * 4 + 1].position.y = (float)(mid - hh);
                wf[c * 4 + 2].position.y = (float)(mid + hh);
                wf[c * 4 + 3].position.y = (float)(mid + hh + 1.2);
            }
            for (c = 0; c < nc - 1; c++) {
                int a = c * 4, b2 = (c + 1) * 4;

                wi[ni++] = a + 1; wi[ni++] = a + 2; wi[ni++] = b2 + 1;      /* the body */
                wi[ni++] = a + 2; wi[ni++] = b2 + 2; wi[ni++] = b2 + 1;
                wi[ni++] = a;     wi[ni++] = a + 1; wi[ni++] = b2;          /* the soft edge above */
                wi[ni++] = a + 1; wi[ni++] = b2 + 1; wi[ni++] = b2;
                wi[ni++] = a + 2; wi[ni++] = a + 3; wi[ni++] = b2 + 2;      /* and below */
                wi[ni++] = a + 3; wi[ni++] = b2 + 3; wi[ni++] = b2 + 2;
            }
            SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
            SDL_RenderGeometry(renderer, NULL, wf, nc * 4, wi, ni);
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
    ui_flow_B = B;
    if (ui_flow_dragging && ui_flow_press >= 0 && ui_flow_press < q_count) {
        int best = -1, bd = 1 << 30, k, mid, before, p;
        SDL_Rect g;

        for (k = 0; k < ui_flow_n; k++) {       /* the cover nearest the mouse (not the one in hand) */
            if (ui_flow_hit[k].idx == ui_flow_press)
                continue;
            mid = ui_flow_hit[k].r.x + ui_flow_hit[k].r.w / 2;
            if (FFABS(ui_flow_mx - mid) < bd) {
                bd = FFABS(ui_flow_mx - mid);
                best = k;
            }
        }
        ui_flow_drop = -1;
        if (best >= 0) {
            const SDL_Rect *r = &ui_flow_hit[best].r;

            before = ui_flow_mx < r->x + r->w / 2;
            p = ui_flow_hit[best].idx + (before ? 0 : 1);       /* the place between two covers */
            ui_flow_drop = ui_flow_press < p ? p - 1 : p;
            bar.x = (before ? r->x : r->x + r->w) - 2;
            bar.y = r->y + r->h / 8;
            bar.w = 4;
            bar.h = r->h * 3 / 4;
            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 110);       /* a quiet marker */
            ui_rr_fill(&bar, 2);
        }
        ui_flow_fit(ui_flow_press, (int)(B * 0.55), (int)(B * 0.55), &g.w, &g.h);     /* the picture in hand keeps its shape */
        g.x = ui_flow_mx - g.w / 2;
        g.y = av_clip(ui_flow_my - g.h / 2, 0, FFMAX(H - g.h, 0));
        ui_flow_tile(ui_flow_press, &g, 235, 255, 0.0);              /* the cover in hand follows the mouse */
        {
            int zone = W / 8, dist = FFMIN(ui_flow_mx, W - 1 - ui_flow_mx);    /* how far from the nearest edge */

            if (dist < zone) {                  /* in the edge zone: the closer to the very edge, the faster the row moves */
                double depth = av_clipd((zone - dist) / (double)zone, 0.0, 1.0);
                int64_t gap = 420000 - (int64_t)(360000 * depth * depth);     /* 0.42 s per step at first, 0.06 s at the edge */

                if (now - ui_flow_edge_at > gap) {
                    ui_flow_target = av_clip(ui_flow_target + (ui_flow_mx < W / 2 ? -1 : 1) * (depth > 0.9 ? 2 : 1),
                                             0, q_count - 1);
                    ui_flow_edge_at = now;
                }
            }
        }
        ui_flow_touch = now;
    }
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
}

/* Which queue item is under the mouse (the nearest cover), or -1 */
static int ui_flow_cover_at(VideoState *is, int x, int y)
{
    int i;

    if (!ui_flow_on(is) || ui_menu_open || ui_prefs_open)
        return -1;
    for (i = ui_flow_n - 1; i >= 0; i--) {      /* the last one drawn is the nearest */
        const SDL_Rect *r = &ui_flow_hit[i].r;

        if (x >= r->x && x < r->x + r->w && y >= r->y && y < r->y + r->h)
            return ui_flow_hit[i].idx;
    }
    return -1;
}

/* The mouse went down on a cover: it is a click if it comes up in the same place, a drag if it moves */
static int ui_flow_click(VideoState *is, int x, int y)
{
    int idx;

    if (ui_tv_on(is)) {
        if (ui_sf_lift_px && ui_bar_y(is, y))   /* v58: the bars are over the large tile: the tap is theirs */
            return 0;
        return ui_tv_click(is, x, y);
    }
    idx = ui_flow_cover_at(is, x, y);

    if (idx < 0)
        return 0;
    ui_flow_press = idx;
    ui_flow_dragging = 0;
    ui_flow_px = x;
    ui_flow_py = y;
    return 1;
}

/* The mouse moved with a cover held down. Returns 1 while a cover is held. */
/* A tap that is not on a tile: if the row was moved away from the playing item, it glides back to it (and the tap is used up) */
static int ui_flow_snap_back(VideoState *is)
{
    if (!ui_flow_on(is) || ui_flow_press >= 0 || ui_flow_dragging || ui_tv_on(is))
        return 0;
    if (ui_flow_target == q_pos && !ui_flow_moving)
        return 0;
    ui_flow_target = q_pos;
    ui_flow_touch = 0;
    is->force_refresh = 1;
    return 1;
}

static int ui_flow_motion(VideoState *is, int x, int y)
{
    ui_hov_x = x;
    ui_hov_y = y;
    if (ui_tv_on(is))
        return ui_tv_motion(is, x, y);
    if (ui_flow_press < 0)
        return 0;
    if (ui_pip && !ui_flow_dragging && !ui_flow_sd && FFABS(x - ui_flow_px) >= 8 && FFABS(x - ui_flow_px) > FFABS(y - ui_flow_py)) {
        ui_flow_sd = 1;                         /* v70: miniplayer: a sideways drag scrolls the row (a drag up or down still picks the tile up) */
        ui_flow_sd_x = x;
        ui_flow_sd_f = ui_flow_pos;
        ui_flow_free = ui_flow_pos;
        ui_flow_free_on = 1;
        ui_flow_free_q = q_pos;
        SDL_CaptureMouse(SDL_TRUE);
    }
    if (ui_flow_sd) {
        double pitch = FFMAX(ui_flow_B * 0.86, 30.0);

        ui_flow_free = av_clipd(ui_flow_sd_f - (x - ui_flow_sd_x) / pitch, 0.0, FFMAX(q_count - 1, 0));
        ui_flow_free_t = av_gettime_relative();
        ui_flow_free_q = q_pos;
        ui_flow_target = av_clip((int)floor(ui_flow_free + 0.5), 0, FFMAX(q_count - 1, 0));
        ui_flow_touch = ui_flow_free_t;
        ui_flow_mx = x;
        ui_flow_my = y;
        is->force_refresh = 1;
        return 1;
    }
    if (!ui_flow_dragging && (FFABS(x - ui_flow_px) >= 8 || FFABS(y - ui_flow_py) >= 8)) {
        ui_flow_dragging = 1;
        ui_flow_drop = -1;
        SDL_CaptureMouse(SDL_TRUE);
    }
    ui_flow_mx = x;
    ui_flow_my = y;
    is->force_refresh = 1;
    return 1;
}

/* The mouse came up: drop the cover where the marker is, or, if it never moved, play it (or pause / resume) */
static int ui_flow_release(VideoState *is, int x, int y)
{
    int idx = ui_flow_press;

    if (ui_tv_on(is))
        return ui_tv_release(is, x, y);

    if (idx < 0)
        return 0;
    ui_flow_press = -1;
    if (ui_flow_sd) {                           /* v70: the hand is off: the row settles on the nearest item and stays there (no tap, no spring back) */
        ui_flow_sd = 0;
        SDL_CaptureMouse(SDL_FALSE);
        ui_flow_free_t = av_gettime_relative();
        ui_flow_touch = ui_flow_free_t;
        is->force_refresh = 1;
        return 1;
    }
    if (ui_flow_dragging) {
        ui_flow_dragging = 0;
        SDL_CaptureMouse(SDL_FALSE);
        if (ui_flow_drop >= 0 && ui_flow_drop != idx && idx < q_count) {
            queue_move(idx, ui_flow_drop);
            ui_flow_last_q = q_pos;             /* the row stays on the moved item instead of jumping back */
            ui_flow_target = ui_flow_drop;
            ui_flow_touch = av_gettime_relative();
        }
        ui_flow_drop = -1;
    } else if (idx == q_pos) {
        if (ui_flow_video(is))
            ui_tile_open(is);                   /* a video: its tile opens it full screen */
        else
            toggle_pause(is);
    } else if (idx < q_count) {
        q_forced = idx;
        ui_end_current(is);
    }
    is->force_refresh = 1;
    return 1;
}

/* A sideways swipe (two fingers on the touchpad): step through the queue */
static void ui_flow_swipe(VideoState *is, SDL_Event *ev, int vertical)
{
    static double acc = 0.0;
    static int64_t last = 0;
    int64_t now = av_gettime_relative();
    double amount;
    int steps;

    if (!ui_flow_on(is) || q_count < 2)
        return;
#if SDL_VERSION_ATLEAST(2, 0, 18)
    amount = vertical ? -ev->wheel.preciseY : ev->wheel.preciseX;      /* v63: vertical = a wheel turned down goes on to the next item */
#else
    amount = vertical ? -ev->wheel.y : ev->wheel.x;
#endif
    if (ev->wheel.direction == SDL_MOUSEWHEEL_FLIPPED)
        amount = -amount;
    if (ui_pip) {                               /* v67: the miniplayer's music tiles scroll freely (wheel, two fingers, either way) and settle on an item */
        if (!ui_flow_free_on) {
            ui_flow_free = ui_flow_pos;
            ui_flow_free_on = 1;
        }
        ui_flow_free = av_clipd(ui_flow_free + amount, 0.0, q_count - 1);
        ui_flow_free_t = now;
        ui_flow_free_q = q_pos;
        ui_flow_target = av_clip((int)floor(ui_flow_free + 0.5), 0, q_count - 1);
        ui_flow_touch = now;
        is->force_refresh = 1;
        return;
    }
    if (now - last > 300000 || amount * acc < 0.0)
        acc = 0.0;
    last = now;
    acc += amount;
    steps = (int)acc;
    if (!steps)
        return;
    acc -= steps;
    if (ui_flow_target < 0)
        ui_flow_target = q_pos;
    ui_flow_target = av_clip(ui_flow_target + steps, 0, q_count - 1);
    ui_flow_touch = now;
    is->force_refresh = 1;
}

/* v84: every element of the bar except the seek bar, which ui_seek_bar draws (frac = where the playing is, 0 to 1) */
static void ui_ctrl_draw(VideoState *is, const SDL_Rect *sk, double frac, double vfrac)
{
    UiBarPl pl[UI_BAR_MAXEL];
    int n, i, cy = sk->y + sk->h / 2, x0 = ui_sf_lift_px ? ui_sf_box.x : 0, x1 = ui_sf_lift_px ? ui_sf_box.x + ui_sf_box.w : is->width;
    double dur = is->ic && is->ic->duration > 0 ? is->ic->duration / (double)AV_TIME_BASE : 0.0;
    int hours = dur >= 3600.0;

    n = ui_bar_place(is, x0, x1, pl);
    for (i = 0; i < n; i++) {
        const SDL_Rect *r = &pl[i].r;
        int c = r->x + r->w / 2, hot = ui_bar_hot(r), a = hot ? 255 : 215;
        char text[32];
        SDL_Rect stop;

        if (!pl[i].shown)
            continue;
        SDL_SetRenderDrawColor(renderer, 235, 235, 235, a);
        switch (pl[i].el.type) {
        case UB_PREV:                           /* the bar, then the arrowhead */
            stop.x = c - 8;
            stop.y = cy - 6;
            stop.w = 2;
            stop.h = 12;
            SDL_RenderFillRect(renderer, &stop);
            ui_tri(c - 4, cy, 9, 12, -1);
            break;
        case UB_NEXT:                           /* the arrowhead, then the bar */
            ui_tri(c - 6, cy, 9, 12, 1);
            stop.x = c + 5;
            stop.y = cy - 6;
            stop.w = 2;
            stop.h = 12;
            SDL_RenderFillRect(renderer, &stop);
            break;
        case UB_PLAY:                           /* shows what a click does: pause while it plays, play while it is paused */
            if (is->paused) {
                ui_tri(c - 5, cy, 11, 14, 1);
            } else {
                stop.w = 4;
                stop.h = 14;
                stop.y = cy - 7;
                stop.x = c - 6;
                SDL_RenderFillRect(renderer, &stop);
                stop.x = c + 2;
                SDL_RenderFillRect(renderer, &stop);
            }
            break;
        case UB_SHUFFLE:
            if (q_shuffle)
                ui_shuffle_icon(c, cy, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255), av_clip(cfg_bar_b + 60, 0, 255), 255);
            else
                ui_shuffle_icon(c, cy, 235, 235, 235, hot ? 220 : 150);
            break;
        case UB_REPEAT:
            if (q_repeat)
                SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255), av_clip(cfg_bar_b + 60, 0, 255), 255);
            else
                SDL_SetRenderDrawColor(renderer, 235, 235, 235, hot ? 220 : 150);
            ui_q_line(c - 7, cy - 5, c + 7, cy - 5);        /* the repeat loop */
            ui_q_line(c - 7, cy + 5, c + 7, cy + 5);
            ui_q_line(c - 8, cy - 4, c - 8, cy + 4);
            ui_q_line(c + 8, cy - 4, c + 8, cy + 4);
            ui_tri(c + 2, cy - 5, 7, 8, 1);
            ui_tri(c - 9, cy + 5, 7, 8, -1);
            if (q_repeat == 2) {                /* a small 1 drawn with lines (no extra text size needed) */
                ui_q_line(c + 1, cy - 3, c + 1, cy + 3);
                ui_q_line(c - 1, cy - 2, c + 1, cy - 3);
            }
            break;
        case UB_ELAPSED:
            if (dur > 0.0)
                ui_bar_clock(frac * dur, hours, text, sizeof(text));
            else
                snprintf(text, sizeof(text), "--:--");
            ui_label(r->x, cy, text, 14, 235, 235, 235, 225);
            break;
        case UB_REMAIN:
            if (dur > 0.0) {
                ui_bar_clock((1.0 - frac) * dur, hours, text + 1, sizeof(text) - 1);
                text[0] = '-';
            } else {
                snprintf(text, sizeof(text), "--:--");
            }
            ui_label(r->x + r->w - ui_text_width(text, 14), cy, text, 14, 235, 235, 235, 225);
            break;
        case UB_SKIP: {
            SDL_Rect b = { r->x, cy - 11, r->w, 22 };

            SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 46 : 22);
            ui_pill(&b);
            ui_bar_skip_label(pl[i].el.arg, text, sizeof(text));
            ui_label_c(c, cy, text, 14, 235, 235, 235, hot ? 255 : 225);
            break;
        }
        case UB_MUTE:
            ui_icon(UI_IC_VOLUME, c - 9, cy, 18, 235, 235, 235, is->muted ? 110 : a);
            if (is->muted) {                    /* a slash through it */
                SDL_SetRenderDrawColor(renderer, 235, 235, 235, a);
                ui_q_line(c - 8, cy + 8, c + 8, cy - 8);
                ui_q_line(c - 8, cy + 9, c + 8, cy - 7);
            }
            break;
        case UB_VOL: {
            SDL_Rect vb = { r->x, sk->y, r->w, sk->h };
            int vr, vg, vb_;

            ui_col_pick(cfg_volc, &vr, &vg, &vb_);      /* v82: the volume bar has its own color */
            ui_bar_c(&vb, vfrac, vr, vg, vb_);
            break;
        }
        case UB_VOLNUM:
            snprintf(text, sizeof(text), "%d", is->muted ? 0 : is->audio_volume);
            if (ui_shadows_on)                  /* soft shadow first, then the number */
                ui_label_c(c + 1, cy + 1, text, 15, 0, 0, 0, 150);
            ui_label_c(c, cy, text, 15, 235, 235, 235, 230);
            break;
        default:
            break;
        }
    }
}

static void toggle_mute(VideoState *is);
static void ui_seek_relative(VideoState *is, double incr);

/* A click on an element that is a button. Returns 1 if it was one (the seek bar and the volume bar are dragged: ui_mouse). */
static int ui_ctrl_click(VideoState *is, int x)
{
    UiBarPl pl[UI_BAR_MAXEL];
    int n, i, x0 = ui_sf_lift_px ? ui_sf_box.x : 0, x1 = ui_sf_lift_px ? ui_sf_box.x + ui_sf_box.w : is->width;

    n = ui_bar_place(is, x0, x1, pl);
    for (i = 0; i < n; i++) {
        const SDL_Rect *r = &pl[i].r;

        if (!pl[i].shown || x < r->x - 6 || x > r->x + r->w + 6)
            continue;
        switch (pl[i].el.type) {
        case UB_PREV:
            q_step = -1;                        /* the main loop plays the item before this one */
            ui_end_current(is);
            break;
        case UB_NEXT:
            q_step = 1;
            ui_end_current(is);
            break;
        case UB_PLAY:
            toggle_pause(is);
            break;
        case UB_SHUFFLE:
            queue_set_shuffle(!q_shuffle);
            break;
        case UB_REPEAT:
            q_repeat = (q_repeat + 1) % 3;
            break;
        case UB_SKIP:
            ui_seek_relative(is, (double)pl[i].el.arg);     /* the same seek as the arrow keys */
            break;
        case UB_MUTE:
            toggle_mute(is);
            break;
        default:
            continue;                           /* the counters, the seek bar, the volume bar and its number are no buttons */
        }
        is->force_refresh = 1;
        return 1;
    }
    return 0;
}

static void video_display(VideoState *is)
{
    if (!is->width)
        video_open(is);

    if (ui_win_unseen())
        return;                     /* minimized or hidden: nothing to draw */

    {                                           /* the window's real size wins: a picture sized for an old window sits small in a corner */
        static int64_t since = 0;
        int cw, ch;

        SDL_GetWindowSize(cur_tab->window, &cw, &ch);
        if (cw > 0 && ch > 0 && (cw != is->width || ch != is->height)) {
            int64_t t_ = av_gettime_relative();

            if (!since) {
                since = t_;
            } else if (t_ - since > 300000) {   /* not a size change on its way: follow the window */
                av_log(NULL, AV_LOG_WARNING, "ffplay-custom: the picture was sized for %dx%d but the window is %dx%d: following the window\n",
                       is->width, is->height, cw, ch);
                screen_width = is->width = cw;
                screen_height = is->height = ch;
                if (is->vis_texture) {
                    SDL_DestroyTexture(is->vis_texture);
                    is->vis_texture = NULL;
                }
                since = 0;
            }
        } else {
            since = 0;
        }
    }

    if (ui_bg) {                    /* out of sight: one picture in a while shows whether the window is back */
        int64_t now = av_gettime_relative();

        if (now - ui_bg_probe < 8000000)
            return;
        ui_bg_probe = now;          /* one picture, drawn without waiting for the screen */
    }

    if (ui_too_small() && (ui_menu_open || ui_prefs_open || ui_q_open || ui_info_open || ui_ctx_open || ui_tvc_open ||
                           (ui_vflow && ui_flow_video(is)) || ui_tv_audio)) {      /* v72: a song's tiles are always on (the row draws them with ui_vflow set): putting them away here put the row back on the playing item in every picture */
        ui_menu_open = ui_prefs_open = ui_q_open = ui_info_open = ui_ctx_open = ui_tvc_open = ui_tvp_open = 0;       /* v41 */
        ui_tv_audio = 0;
        ui_vflow_auto = 0;
        ui_vflow_set(is, 0);
        ui_menu_hover = -1;
        is->force_refresh = 1;
    }

    if (ui_menu_open || ui_prefs_open || ui_pk_open || ui_apl_busy()) {     /* v56: the playlist chooser (and its message) are drawn by the glass frame, and no menu is open in the tiled view */
        ui_glass_frame(is);         /* frosted glass over the blurred picture */
        return;
    }

    {                                           /* the glass of the bars and the soft blur need the picture as a texture */
        int ww, wh, scene = (UI_ON(is) && is->ic && !cursor_hidden) || ui_wblur > 0.01 || ui_tv_on(is);      /* v76: the floating glass needs the picture as a texture */

        SDL_GetWindowSize(cur_tab->window, &ww, &wh);
        if (scene) {
            ui_glass_resize(ww, wh);
            scene = ui_scene_tex != NULL;
        }
        if (scene)
            SDL_SetRenderTarget(renderer, ui_scene_tex);
        SDL_SetRenderDrawColor(renderer, 0, 0, 0, 255);
        SDL_RenderClear(renderer);
        {
            int full_h = is->height;

            /* The bars float over the video, so the video uses the whole window */
            if (is->audio_st && is->show_mode != SHOW_MODE_VIDEO)
                video_audio_display(is);
            else if (is->video_st)
                video_image_display(is);
            is->height = full_h;
        }
        ui_flow_draw(is);
        if (scene) {
            SDL_SetRenderTarget(renderer, NULL);
            SDL_RenderCopy(renderer, ui_scene_tex, NULL, NULL);
            ui_glass_blur();
            if (ui_wblur > 0.01 && ui_blur_tex[1] && ui_blur_tex[2]) {  /* the blur of a window that was left */
                double wb = FFMIN(ui_wblur, 1.0);
                int k;

                for (k = 1; k <= 2; k++) {      /* the soft blur (1/4 size) comes in first, the strong one (1/8) follows it */
                    double a = k == 1 ? FFMIN(wb * 1.5, 1.0) : FFMAX((wb - 0.4) / 0.6, 0.0);

                    if (a <= 0.0)
                        continue;
                    SDL_SetTextureBlendMode(ui_blur_tex[k], SDL_BLENDMODE_BLEND);
                    SDL_SetTextureAlphaMod(ui_blur_tex[k], (int)(255 * a));
                    SDL_RenderCopy(renderer, ui_blur_tex[k], NULL, NULL);
                    SDL_SetTextureAlphaMod(ui_blur_tex[k], 255);
                    SDL_SetTextureBlendMode(ui_blur_tex[k], SDL_BLENDMODE_NONE);
                }
            }
        }
    }
    ui_draw(is);
    ui_titlebar_draw(is);
    ui_menu_stream = is;
    ui_menu_draw();
    ui_present();
}

static double get_clock(Clock *c)
{
    if (*c->queue_serial != c->serial)
        return NAN;
    if (c->paused) {
        return c->pts;
    } else {
        double time = av_gettime_relative() / 1000000.0;
        return c->pts_drift + time - (time - c->last_updated) * (1.0 - c->speed);
    }
}

static void set_clock_at(Clock *c, double pts, int serial, double time)
{
    c->pts = pts;
    c->last_updated = time;
    c->pts_drift = c->pts - time;
    c->serial = serial;
}

static void set_clock(Clock *c, double pts, int serial)
{
    double time = av_gettime_relative() / 1000000.0;
    set_clock_at(c, pts, serial, time);
}

static void set_clock_speed(Clock *c, double speed)
{
    set_clock(c, get_clock(c), c->serial);
    c->speed = speed;
}

static void init_clock(Clock *c, int *queue_serial)
{
    c->speed = 1.0;
    c->paused = 0;
    c->queue_serial = queue_serial;
    set_clock(c, NAN, -1);
}

static void sync_clock_to_slave(Clock *c, Clock *slave)
{
    double clock = get_clock(c);
    double slave_clock = get_clock(slave);
    if (!isnan(slave_clock) && (isnan(clock) || fabs(clock - slave_clock) > AV_NOSYNC_THRESHOLD))
        set_clock(c, slave_clock, slave->serial);
}

static int get_master_sync_type(VideoState *is) {
    if (is->av_sync_type == AV_SYNC_VIDEO_MASTER) {
        if (is->video_st)
            return AV_SYNC_VIDEO_MASTER;
        else
            return AV_SYNC_AUDIO_MASTER;
    } else if (is->av_sync_type == AV_SYNC_AUDIO_MASTER) {
        if (is->audio_st)
            return AV_SYNC_AUDIO_MASTER;
        else
            return AV_SYNC_EXTERNAL_CLOCK;
    } else {
        return AV_SYNC_EXTERNAL_CLOCK;
    }
}

/* get the current master clock value */
static double get_master_clock(VideoState *is)
{
    double val;

    switch (get_master_sync_type(is)) {
        case AV_SYNC_VIDEO_MASTER:
            val = get_clock(&is->vidclk);
            break;
        case AV_SYNC_AUDIO_MASTER:
            val = get_clock(&is->audclk);
            break;
        default:
            val = get_clock(&is->extclk);
            break;
    }
    return val;
}

static void check_external_clock_speed(VideoState *is) {
   if (is->video_stream >= 0 && is->videoq.nb_packets <= EXTERNAL_CLOCK_MIN_FRAMES ||
       is->audio_stream >= 0 && is->audioq.nb_packets <= EXTERNAL_CLOCK_MIN_FRAMES) {
       set_clock_speed(&is->extclk, FFMAX(EXTERNAL_CLOCK_SPEED_MIN, is->extclk.speed - EXTERNAL_CLOCK_SPEED_STEP));
   } else if ((is->video_stream < 0 || is->videoq.nb_packets > EXTERNAL_CLOCK_MAX_FRAMES) &&
              (is->audio_stream < 0 || is->audioq.nb_packets > EXTERNAL_CLOCK_MAX_FRAMES)) {
       set_clock_speed(&is->extclk, FFMIN(EXTERNAL_CLOCK_SPEED_MAX, is->extclk.speed + EXTERNAL_CLOCK_SPEED_STEP));
   } else {
       double speed = is->extclk.speed;
       if (speed != 1.0)
           set_clock_speed(&is->extclk, speed + EXTERNAL_CLOCK_SPEED_STEP * (1.0 - speed) / fabs(1.0 - speed));
   }
}

/* seek in the stream */
static void stream_seek(VideoState *is, int64_t pos, int64_t rel, int by_bytes)
{
    int prec = UI_PRECISE_SEEK ? ui_precise_next : 0;

    ui_seek_last = av_gettime_relative();
    ui_precise_next = 0;
    if (!is->seek_req) {
        is->seek_pos = pos;
        is->seek_rel = rel;
        is->seek_precise = prec && !by_bytes;
        is->seek_flags &= ~AVSEEK_FLAG_BYTE;
        if (by_bytes)
            is->seek_flags |= AVSEEK_FLAG_BYTE;
        is->seek_req = 1;
        SDL_CondSignal(is->continue_read_thread);
    }
}

/* pause or resume the video */
static void stream_toggle_pause(VideoState *is)
{
    if (is->paused) {
        is->frame_timer += av_gettime_relative() / 1000000.0 - is->vidclk.last_updated;
        if (is->read_pause_return != AVERROR(ENOSYS)) {
            is->vidclk.paused = 0;
        }
        set_clock(&is->vidclk, get_clock(&is->vidclk), is->vidclk.serial);
    }
    set_clock(&is->extclk, get_clock(&is->extclk), is->extclk.serial);
    is->paused = is->audclk.paused = is->vidclk.paused = is->extclk.paused = !is->paused;
}

static void toggle_pause(VideoState *is)
{
    stream_toggle_pause(is);
    is->step = 0;
}

static void toggle_mute(VideoState *is)
{
    is->muted = !is->muted;
}

static void update_volume(VideoState *is, int sign, double step)
{
    /* Linear steps of 2 on ffplay's native 0-128 scale (step is not used) */
    (void)step;
    is->audio_volume = av_clip(is->audio_volume + sign * cfg_vol_step, 0, SDL_MIX_MAXVOLUME);
    if (sign > 0)
        is->muted = 0;
}

static void step_to_next_frame(VideoState *is)
{
    /* if the stream is paused unpause it, then step */
    if (is->paused)
        stream_toggle_pause(is);
    is->step = 1;
}

static double compute_target_delay(double delay, VideoState *is)
{
    double sync_threshold, diff = 0;

    /* update delay to follow master synchronisation source */
    if (get_master_sync_type(is) != AV_SYNC_VIDEO_MASTER) {
        /* if video is slave, we try to correct big delays by
           duplicating or deleting a frame */
        diff = get_clock(&is->vidclk) - get_master_clock(is);

        /* skip or repeat frame. We take into account the
           delay to compute the threshold. I still don't know
           if it is the best guess */
        sync_threshold = FFMAX(AV_SYNC_THRESHOLD_MIN, FFMIN(AV_SYNC_THRESHOLD_MAX, delay));
        if (!isnan(diff) && fabs(diff) < is->max_frame_duration) {
            if (diff <= -sync_threshold)
                delay = FFMAX(0, delay + diff);
            else if (diff >= sync_threshold && delay > AV_SYNC_FRAMEDUP_THRESHOLD)
                delay = delay + diff;
            else if (diff >= sync_threshold)
                delay = 2 * delay;
        }
    }

    av_log(NULL, AV_LOG_TRACE, "video: delay=%0.3f A-V=%f\n",
            delay, -diff);

    return delay;
}

static double vp_duration(VideoState *is, Frame *vp, Frame *nextvp) {
    if (vp->serial == nextvp->serial) {
        double duration = nextvp->pts - vp->pts;
        if (isnan(duration) || duration <= 0 || duration > is->max_frame_duration)
            return vp->duration;
        else
            return duration;
    } else {
        return 0.0;
    }
}

static void update_video_pts(VideoState *is, double pts, int serial)
{
    /* update current video pts */
    set_clock(&is->vidclk, pts, serial);
    sync_clock_to_slave(&is->extclk, &is->vidclk);
}

/* called to display each frame */
static void video_refresh(void *opaque, double *remaining_time)
{
    VideoState *is = opaque;
    double time;

    Frame *sp, *sp2;

    if (!is->paused && get_master_sync_type(is) == AV_SYNC_EXTERNAL_CLOCK && is->realtime)
        check_external_clock_speed(is);

    if (!display_disable && is->show_mode != SHOW_MODE_VIDEO && is->audio_st) {
        time = av_gettime_relative() / 1000000.0;
        if (is->force_refresh || is->last_vis_time + rdftspeed < time) {
            video_display(is);
            is->last_vis_time = time;
        }
        *remaining_time = FFMIN(*remaining_time, is->last_vis_time + rdftspeed - time);
    }

    if (is->video_st) {
retry:
        if (frame_queue_nb_remaining(&is->pictq) == 0) {
            // nothing to do, no picture to display in the queue
        } else {
            double last_duration, duration, delay;
            Frame *vp, *lastvp;

            /* dequeue the picture */
            lastvp = frame_queue_peek_last(&is->pictq);
            vp = frame_queue_peek(&is->pictq);

            if (vp->serial != is->videoq.serial) {
                frame_queue_next(&is->pictq);
                goto retry;
            }

            if (lastvp->serial != vp->serial)
                is->frame_timer = av_gettime_relative() / 1000000.0;

            if (is->paused)
                goto display;

            /* compute nominal last_duration */
            last_duration = vp_duration(is, lastvp, vp);
            delay = compute_target_delay(last_duration, is);

            time= av_gettime_relative()/1000000.0;
            if (time < is->frame_timer + delay) {
                *remaining_time = FFMIN(is->frame_timer + delay - time, *remaining_time);
                goto display;
            }

            is->frame_timer += delay;
            if (delay > 0 && time - is->frame_timer > AV_SYNC_THRESHOLD_MAX)
                is->frame_timer = time;

            SDL_LockMutex(is->pictq.mutex);
            if (!isnan(vp->pts))
                update_video_pts(is, vp->pts, vp->serial);
            SDL_UnlockMutex(is->pictq.mutex);

            if (frame_queue_nb_remaining(&is->pictq) > 1) {
                Frame *nextvp = frame_queue_peek_next(&is->pictq);
                duration = vp_duration(is, vp, nextvp);
                if(!is->step && (framedrop>0 || (framedrop && get_master_sync_type(is) != AV_SYNC_VIDEO_MASTER)) && time > is->frame_timer + duration){
                    is->frame_drops_late++;
                    frame_queue_next(&is->pictq);
                    goto retry;
                }
            }

            if (is->subtitle_st) {
                while (frame_queue_nb_remaining(&is->subpq) > 0) {
                    sp = frame_queue_peek(&is->subpq);

                    if (frame_queue_nb_remaining(&is->subpq) > 1)
                        sp2 = frame_queue_peek_next(&is->subpq);
                    else
                        sp2 = NULL;

                    if (sp->serial != is->subtitleq.serial
                            || (is->vidclk.pts > (sp->pts + ((float) sp->sub.end_display_time / 1000)))
                            || (sp2 && is->vidclk.pts > (sp2->pts + ((float) sp2->sub.start_display_time / 1000))))
                    {
                        if (sp->uploaded) {
                            int i;
                            for (i = 0; i < sp->sub.num_rects; i++) {
                                AVSubtitleRect *sub_rect = sp->sub.rects[i];
                                uint8_t *pixels;
                                int pitch, j;

                                if (!SDL_LockTexture(is->sub_texture, (SDL_Rect *)sub_rect, (void **)&pixels, &pitch)) {
                                    for (j = 0; j < sub_rect->h; j++, pixels += pitch)
                                        memset(pixels, 0, sub_rect->w << 2);
                                    SDL_UnlockTexture(is->sub_texture);
                                }
                            }
                        }
                        frame_queue_next(&is->subpq);
                    } else {
                        break;
                    }
                }
            }

            frame_queue_next(&is->pictq);
            is->force_refresh = 1;

            if (is->step && !is->paused)
                stream_toggle_pause(is);
        }
display:
        /* display picture */
        if (!display_disable && is->force_refresh && is->show_mode == SHOW_MODE_VIDEO && is->pictq.rindex_shown)
            video_display(is);
    }
    is->force_refresh = 0;
    if (show_status) {
        AVBPrint buf;
        static int64_t last_time;
        int64_t cur_time;
        int aqsize, vqsize, sqsize;
        double av_diff;

        cur_time = av_gettime_relative();
        if (!last_time || (cur_time - last_time) >= 30000) {
            aqsize = 0;
            vqsize = 0;
            sqsize = 0;
            if (is->audio_st)
                aqsize = is->audioq.size;
            if (is->video_st)
                vqsize = is->videoq.size;
            if (is->subtitle_st)
                sqsize = is->subtitleq.size;
            av_diff = 0;
            if (is->audio_st && is->video_st)
                av_diff = get_clock(&is->audclk) - get_clock(&is->vidclk);
            else if (is->video_st)
                av_diff = get_master_clock(is) - get_clock(&is->vidclk);
            else if (is->audio_st)
                av_diff = get_master_clock(is) - get_clock(&is->audclk);

            av_bprint_init(&buf, 0, AV_BPRINT_SIZE_AUTOMATIC);
            av_bprintf(&buf,
                      "%7.2f %s:%7.3f fd=%4d aq=%5dKB vq=%5dKB sq=%5dB f=%"PRId64"/%"PRId64"   \r",
                      get_master_clock(is),
                      (is->audio_st && is->video_st) ? "A-V" : (is->video_st ? "M-V" : (is->audio_st ? "M-A" : "   ")),
                      av_diff,
                      is->frame_drops_early + is->frame_drops_late,
                      aqsize / 1024,
                      vqsize / 1024,
                      sqsize,
                      is->video_st ? is->viddec.avctx->pts_correction_num_faulty_dts : 0,
                      is->video_st ? is->viddec.avctx->pts_correction_num_faulty_pts : 0);

            if (show_status == 1 && AV_LOG_INFO > av_log_get_level())
                fprintf(stderr, "%s", buf.str);
            else
                av_log(NULL, AV_LOG_INFO, "%s", buf.str);

            fflush(stderr);
            av_bprint_finalize(&buf, NULL);

            last_time = cur_time;
        }
    }
}

static int queue_picture(VideoState *is, AVFrame *src_frame, double pts, double duration, int64_t pos, int serial)
{
    Frame *vp;

#if defined(DEBUG_SYNC)
    printf("frame_type=%c pts=%0.3f\n",
           av_get_picture_type_char(src_frame->pict_type), pts);
#endif

    if (!(vp = frame_queue_peek_writable(&is->pictq)))
        return -1;

    vp->sar = src_frame->sample_aspect_ratio;
    vp->uploaded = 0;

    vp->width = src_frame->width;
    vp->height = src_frame->height;
    vp->format = src_frame->format;

    vp->pts = pts;
    vp->duration = duration;
    vp->pos = pos;
    vp->serial = serial;

    set_default_window_size(vp->width, vp->height, vp->sar);

    av_frame_move_ref(vp->frame, src_frame);
    frame_queue_push(&is->pictq);
    return 0;
}

/* After an exact seek: pictures and sound before the wanted time are thrown away */
static int ui_prec_skip_v(VideoState *is, double pts)
{
    if (!is->prec_v || is->viddec.pkt_serial != is->prec_ser_v || isnan(pts))
        return 0;
    if (pts + 0.001 < is->prec_target)
        return 1;
    is->prec_v = 0;
    return 0;
}

static int ui_prec_skip_a(VideoState *is, AVFrame *frame)
{
    double end;

    if (!is->prec_a || is->auddec.pkt_serial != is->prec_ser_a || frame->pts == AV_NOPTS_VALUE || frame->sample_rate <= 0)
        return 0;
    end = (frame->pts + frame->nb_samples) / (double)frame->sample_rate;
    if (end <= is->prec_target)
        return 1;
    is->prec_a = 0;
    return 0;
}

static int get_video_frame(VideoState *is, AVFrame *frame)
{
    int got_picture;

    if ((got_picture = decoder_decode_frame(&is->viddec, frame, NULL)) < 0)
        return -1;

    if (got_picture) {
        double dpts = NAN;

        if (frame->pts != AV_NOPTS_VALUE)
            dpts = av_q2d(is->video_st->time_base) * frame->pts;

        frame->sample_aspect_ratio = av_guess_sample_aspect_ratio(is->ic, is->video_st, frame);

        if (ui_prec_skip_v(is, dpts)) {
            av_frame_unref(frame);
            return 0;
        }

        if (framedrop>0 || (framedrop && get_master_sync_type(is) != AV_SYNC_VIDEO_MASTER)) {
            if (frame->pts != AV_NOPTS_VALUE) {
                double diff = dpts - get_master_clock(is);
                if (!isnan(diff) && fabs(diff) < AV_NOSYNC_THRESHOLD &&
                    diff - is->frame_last_filter_delay < 0 &&
                    is->viddec.pkt_serial == is->vidclk.serial &&
                    is->videoq.nb_packets) {
                    is->frame_drops_early++;
                    av_frame_unref(frame);
                    got_picture = 0;
                }
            }
        }
    }

    return got_picture;
}

static int configure_filtergraph(AVFilterGraph *graph, const char *filtergraph,
                                 AVFilterContext *source_ctx, AVFilterContext *sink_ctx)
{
    int ret, i;
    int nb_filters = graph->nb_filters;
    AVFilterInOut *outputs = NULL, *inputs = NULL;

    if (filtergraph) {
        outputs = avfilter_inout_alloc();
        inputs  = avfilter_inout_alloc();
        if (!outputs || !inputs) {
            ret = AVERROR(ENOMEM);
            goto fail;
        }

        outputs->name       = av_strdup("in");
        outputs->filter_ctx = source_ctx;
        outputs->pad_idx    = 0;
        outputs->next       = NULL;

        inputs->name        = av_strdup("out");
        inputs->filter_ctx  = sink_ctx;
        inputs->pad_idx     = 0;
        inputs->next        = NULL;

        if ((ret = avfilter_graph_parse_ptr(graph, filtergraph, &inputs, &outputs, NULL)) < 0)
            goto fail;
    } else {
        if ((ret = avfilter_link(source_ctx, 0, sink_ctx, 0)) < 0)
            goto fail;
    }

    /* Reorder the filters to ensure that inputs of the custom filters are merged first */
    for (i = 0; i < graph->nb_filters - nb_filters; i++)
        FFSWAP(AVFilterContext*, graph->filters[i], graph->filters[i + nb_filters]);

    ret = avfilter_graph_config(graph, NULL);
fail:
    avfilter_inout_free(&outputs);
    avfilter_inout_free(&inputs);
    return ret;
}

static int configure_video_filters(AVFilterGraph *graph, VideoState *is, const char *vfilters, AVFrame *frame)
{
    enum AVPixelFormat pix_fmts[FF_ARRAY_ELEMS(sdl_texture_format_map)];
    char sws_flags_str[512] = "";
    char buffersrc_args[256];
    int ret;
    AVFilterContext *filt_src = NULL, *filt_out = NULL, *last_filter = NULL;
    AVCodecParameters *codecpar = is->video_st->codecpar;
    AVRational fr = av_guess_frame_rate(is->ic, is->video_st, NULL);
    const AVDictionaryEntry *e = NULL;
    int nb_pix_fmts = 0;
    int i, j;

    for (i = 0; i < renderer_info.num_texture_formats; i++) {
        for (j = 0; j < FF_ARRAY_ELEMS(sdl_texture_format_map) - 1; j++) {
            if (renderer_info.texture_formats[i] == sdl_texture_format_map[j].texture_fmt) {
                pix_fmts[nb_pix_fmts++] = sdl_texture_format_map[j].format;
                break;
            }
        }
    }
    pix_fmts[nb_pix_fmts] = AV_PIX_FMT_NONE;

    while ((e = av_dict_iterate(sws_dict, e))) {
        if (!strcmp(e->key, "sws_flags")) {
            av_strlcatf(sws_flags_str, sizeof(sws_flags_str), "%s=%s:", "flags", e->value);
        } else
            av_strlcatf(sws_flags_str, sizeof(sws_flags_str), "%s=%s:", e->key, e->value);
    }
    if (strlen(sws_flags_str))
        sws_flags_str[strlen(sws_flags_str)-1] = '\0';

    graph->scale_sws_opts = av_strdup(sws_flags_str);

    snprintf(buffersrc_args, sizeof(buffersrc_args),
             "video_size=%dx%d:pix_fmt=%d:time_base=%d/%d:pixel_aspect=%d/%d",
             frame->width, frame->height, frame->format,
             is->video_st->time_base.num, is->video_st->time_base.den,
             codecpar->sample_aspect_ratio.num, FFMAX(codecpar->sample_aspect_ratio.den, 1));
    if (fr.num && fr.den)
        av_strlcatf(buffersrc_args, sizeof(buffersrc_args), ":frame_rate=%d/%d", fr.num, fr.den);

    if ((ret = avfilter_graph_create_filter(&filt_src,
                                            avfilter_get_by_name("buffer"),
                                            "ffplay_buffer", buffersrc_args, NULL,
                                            graph)) < 0)
        goto fail;

    ret = avfilter_graph_create_filter(&filt_out,
                                       avfilter_get_by_name("buffersink"),
                                       "ffplay_buffersink", NULL, NULL, graph);
    if (ret < 0)
        goto fail;

    if ((ret = av_opt_set_int_list(filt_out, "pix_fmts", pix_fmts,  AV_PIX_FMT_NONE, AV_OPT_SEARCH_CHILDREN)) < 0)
        goto fail;

    last_filter = filt_out;

/* Note: this macro adds a filter before the lastly added filter, so the
 * processing order of the filters is in reverse */
#define INSERT_FILT(name, arg) do {                                          \
    AVFilterContext *filt_ctx;                                               \
                                                                             \
    ret = avfilter_graph_create_filter(&filt_ctx,                            \
                                       avfilter_get_by_name(name),           \
                                       "ffplay_" name, arg, NULL, graph);    \
    if (ret < 0)                                                             \
        goto fail;                                                           \
                                                                             \
    ret = avfilter_link(filt_ctx, 0, last_filter, 0);                        \
    if (ret < 0)                                                             \
        goto fail;                                                           \
                                                                             \
    last_filter = filt_ctx;                                                  \
} while (0)

    if (autorotate) {
        double theta = 0.0;
        int32_t *displaymatrix = NULL;
        AVFrameSideData *sd = av_frame_get_side_data(frame, AV_FRAME_DATA_DISPLAYMATRIX);
        if (sd)
            displaymatrix = (int32_t *)sd->data;
        if (!displaymatrix) {
            const AVPacketSideData *sd = av_packet_side_data_get(is->video_st->codecpar->coded_side_data,
                                                                 is->video_st->codecpar->nb_coded_side_data,
                                                                 AV_PKT_DATA_DISPLAYMATRIX);
            if (sd)
                displaymatrix = (int32_t *)sd->data;
        }
        theta = get_rotation(displaymatrix);

        if (fabs(theta - 90) < 1.0) {
            INSERT_FILT("transpose", "clock");
        } else if (fabs(theta - 180) < 1.0) {
            INSERT_FILT("hflip", NULL);
            INSERT_FILT("vflip", NULL);
        } else if (fabs(theta - 270) < 1.0) {
            INSERT_FILT("transpose", "cclock");
        } else if (fabs(theta) > 1.0) {
            char rotate_buf[64];
            snprintf(rotate_buf, sizeof(rotate_buf), "%f*PI/180", theta);
            INSERT_FILT("rotate", rotate_buf);
        }
    }

    if ((ret = configure_filtergraph(graph, vfilters, filt_src, last_filter)) < 0)
        goto fail;

    is->in_video_filter  = filt_src;
    is->out_video_filter = filt_out;

fail:
    return ret;
}

static int configure_audio_filters(VideoState *is, const char *afilters, int force_output_format)
{
    static const enum AVSampleFormat sample_fmts[] = { AV_SAMPLE_FMT_S16, AV_SAMPLE_FMT_NONE };
    int sample_rates[2] = { 0, -1 };
    AVFilterContext *filt_asrc = NULL, *filt_asink = NULL;
    char aresample_swr_opts[512] = "";
    const AVDictionaryEntry *e = NULL;
    AVBPrint bp;
    char asrc_args[256];
    int ret;

    avfilter_graph_free(&is->agraph);
    if (!(is->agraph = avfilter_graph_alloc()))
        return AVERROR(ENOMEM);
    is->agraph->nb_threads = filter_nbthreads;

    av_bprint_init(&bp, 0, AV_BPRINT_SIZE_AUTOMATIC);

    while ((e = av_dict_iterate(swr_opts, e)))
        av_strlcatf(aresample_swr_opts, sizeof(aresample_swr_opts), "%s=%s:", e->key, e->value);
    if (strlen(aresample_swr_opts))
        aresample_swr_opts[strlen(aresample_swr_opts)-1] = '\0';
    av_opt_set(is->agraph, "aresample_swr_opts", aresample_swr_opts, 0);

    av_channel_layout_describe_bprint(&is->audio_filter_src.ch_layout, &bp);

    ret = snprintf(asrc_args, sizeof(asrc_args),
                   "sample_rate=%d:sample_fmt=%s:time_base=%d/%d:channel_layout=%s",
                   is->audio_filter_src.freq, av_get_sample_fmt_name(is->audio_filter_src.fmt),
                   1, is->audio_filter_src.freq, bp.str);

    ret = avfilter_graph_create_filter(&filt_asrc,
                                       avfilter_get_by_name("abuffer"), "ffplay_abuffer",
                                       asrc_args, NULL, is->agraph);
    if (ret < 0)
        goto end;


    ret = avfilter_graph_create_filter(&filt_asink,
                                       avfilter_get_by_name("abuffersink"), "ffplay_abuffersink",
                                       NULL, NULL, is->agraph);
    if (ret < 0)
        goto end;

    if ((ret = av_opt_set_int_list(filt_asink, "sample_fmts", sample_fmts,  AV_SAMPLE_FMT_NONE, AV_OPT_SEARCH_CHILDREN)) < 0)
        goto end;
    if ((ret = av_opt_set_int(filt_asink, "all_channel_counts", 1, AV_OPT_SEARCH_CHILDREN)) < 0)
        goto end;

    if (force_output_format) {
        sample_rates   [0] = is->audio_tgt.freq;
        if ((ret = av_opt_set_int(filt_asink, "all_channel_counts", 0, AV_OPT_SEARCH_CHILDREN)) < 0)
            goto end;
        if ((ret = av_opt_set(filt_asink, "ch_layouts", bp.str, AV_OPT_SEARCH_CHILDREN)) < 0)
            goto end;
        if ((ret = av_opt_set_int_list(filt_asink, "sample_rates"   , sample_rates   ,  -1, AV_OPT_SEARCH_CHILDREN)) < 0)
            goto end;
    }


    if ((ret = configure_filtergraph(is->agraph, afilters, filt_asrc, filt_asink)) < 0)
        goto end;

    is->in_audio_filter  = filt_asrc;
    is->out_audio_filter = filt_asink;

end:
    if (ret < 0)
        avfilter_graph_free(&is->agraph);
    av_bprint_finalize(&bp, NULL);

    return ret;
}

static int audio_thread(void *arg)
{
    VideoState *is = arg;
    AVFrame *frame = av_frame_alloc();
    Frame *af;
    int last_serial = -1;
    int reconfigure;
    int got_frame = 0;
    AVRational tb;
    int ret = 0;

    if (!frame)
        return AVERROR(ENOMEM);

    do {
        if ((got_frame = decoder_decode_frame(&is->auddec, frame, NULL)) < 0)
            goto the_end;

        if (got_frame && ui_prec_skip_a(is, frame)) {
            av_frame_unref(frame);
            got_frame = 0;
        }

        if (got_frame) {
                tb = (AVRational){1, frame->sample_rate};

                reconfigure =
                    cmp_audio_fmts(is->audio_filter_src.fmt, is->audio_filter_src.ch_layout.nb_channels,
                                   frame->format, frame->ch_layout.nb_channels)    ||
                    av_channel_layout_compare(&is->audio_filter_src.ch_layout, &frame->ch_layout) ||
                    is->audio_filter_src.freq           != frame->sample_rate ||
                    is->auddec.pkt_serial               != last_serial;

                if (reconfigure) {
                    char buf1[1024], buf2[1024];
                    av_channel_layout_describe(&is->audio_filter_src.ch_layout, buf1, sizeof(buf1));
                    av_channel_layout_describe(&frame->ch_layout, buf2, sizeof(buf2));
                    av_log(NULL, AV_LOG_DEBUG,
                           "Audio frame changed from rate:%d ch:%d fmt:%s layout:%s serial:%d to rate:%d ch:%d fmt:%s layout:%s serial:%d\n",
                           is->audio_filter_src.freq, is->audio_filter_src.ch_layout.nb_channels, av_get_sample_fmt_name(is->audio_filter_src.fmt), buf1, last_serial,
                           frame->sample_rate, frame->ch_layout.nb_channels, av_get_sample_fmt_name(frame->format), buf2, is->auddec.pkt_serial);

                    is->audio_filter_src.fmt            = frame->format;
                    ret = av_channel_layout_copy(&is->audio_filter_src.ch_layout, &frame->ch_layout);
                    if (ret < 0)
                        goto the_end;
                    is->audio_filter_src.freq           = frame->sample_rate;
                    last_serial                         = is->auddec.pkt_serial;

                    if ((ret = configure_audio_filters(is, afilters, 1)) < 0)
                        goto the_end;
                }

            if ((ret = av_buffersrc_add_frame(is->in_audio_filter, frame)) < 0)
                goto the_end;

            while ((ret = av_buffersink_get_frame_flags(is->out_audio_filter, frame, 0)) >= 0) {
                FrameData *fd = frame->opaque_ref ? (FrameData*)frame->opaque_ref->data : NULL;
                tb = av_buffersink_get_time_base(is->out_audio_filter);
                if (!(af = frame_queue_peek_writable(&is->sampq)))
                    goto the_end;

                af->pts = (frame->pts == AV_NOPTS_VALUE) ? NAN : frame->pts * av_q2d(tb);
                af->pos = fd ? fd->pkt_pos : -1;
                af->serial = is->auddec.pkt_serial;
                af->duration = av_q2d((AVRational){frame->nb_samples, frame->sample_rate});

                av_frame_move_ref(af->frame, frame);
                frame_queue_push(&is->sampq);

                if (is->audioq.serial != is->auddec.pkt_serial)
                    break;
            }
            if (ret == AVERROR_EOF)
                is->auddec.finished = is->auddec.pkt_serial;
        }
    } while (ret >= 0 || ret == AVERROR(EAGAIN) || ret == AVERROR_EOF);
 the_end:
    avfilter_graph_free(&is->agraph);
    av_frame_free(&frame);
    return ret;
}

static int decoder_start(Decoder *d, int (*fn)(void *), const char *thread_name, void* arg)
{
    packet_queue_start(d->queue);
    d->decoder_tid = SDL_CreateThread(fn, thread_name, arg);
    if (!d->decoder_tid) {
        av_log(NULL, AV_LOG_ERROR, "SDL_CreateThread(): %s\n", SDL_GetError());
        return AVERROR(ENOMEM);
    }
    return 0;
}

static int video_thread(void *arg)
{
    VideoState *is = arg;
    AVFrame *frame = av_frame_alloc();
    double pts;
    double duration;
    int ret;
    AVRational tb = is->video_st->time_base;
    AVRational frame_rate = av_guess_frame_rate(is->ic, is->video_st, NULL);

    AVFilterGraph *graph = NULL;
    AVFilterContext *filt_out = NULL, *filt_in = NULL;
    int last_w = 0;
    int last_h = 0;
    enum AVPixelFormat last_format = -2;
    int last_serial = -1;
    int last_vfilter_idx = 0;

    if (!frame)
        return AVERROR(ENOMEM);

    for (;;) {
        ret = get_video_frame(is, frame);
        if (ret < 0)
            goto the_end;
        if (!ret)
            continue;

        if (   last_w != frame->width
            || last_h != frame->height
            || last_format != frame->format
            || last_serial != is->viddec.pkt_serial
            || last_vfilter_idx != is->vfilter_idx) {
            av_log(NULL, AV_LOG_DEBUG,
                   "Video frame changed from size:%dx%d format:%s serial:%d to size:%dx%d format:%s serial:%d\n",
                   last_w, last_h,
                   (const char *)av_x_if_null(av_get_pix_fmt_name(last_format), "none"), last_serial,
                   frame->width, frame->height,
                   (const char *)av_x_if_null(av_get_pix_fmt_name(frame->format), "none"), is->viddec.pkt_serial);
            avfilter_graph_free(&graph);
            graph = avfilter_graph_alloc();
            if (!graph) {
                ret = AVERROR(ENOMEM);
                goto the_end;
            }
            graph->nb_threads = filter_nbthreads;
            if ((ret = configure_video_filters(graph, is, vfilters_list ? vfilters_list[is->vfilter_idx] : NULL, frame)) < 0) {
                SDL_Event event;
                event.type = FF_QUIT_EVENT;
                event.user.data1 = is;
                SDL_PushEvent(&event);
                goto the_end;
            }
            filt_in  = is->in_video_filter;
            filt_out = is->out_video_filter;
            last_w = frame->width;
            last_h = frame->height;
            last_format = frame->format;
            last_serial = is->viddec.pkt_serial;
            last_vfilter_idx = is->vfilter_idx;
            frame_rate = av_buffersink_get_frame_rate(filt_out);
        }

        ret = av_buffersrc_add_frame(filt_in, frame);
        if (ret < 0)
            goto the_end;

        while (ret >= 0) {
            FrameData *fd;

            is->frame_last_returned_time = av_gettime_relative() / 1000000.0;

            ret = av_buffersink_get_frame_flags(filt_out, frame, 0);
            if (ret < 0) {
                if (ret == AVERROR_EOF)
                    is->viddec.finished = is->viddec.pkt_serial;
                ret = 0;
                break;
            }

            fd = frame->opaque_ref ? (FrameData*)frame->opaque_ref->data : NULL;

            is->frame_last_filter_delay = av_gettime_relative() / 1000000.0 - is->frame_last_returned_time;
            if (fabs(is->frame_last_filter_delay) > AV_NOSYNC_THRESHOLD / 10.0)
                is->frame_last_filter_delay = 0;
            tb = av_buffersink_get_time_base(filt_out);
            duration = (frame_rate.num && frame_rate.den ? av_q2d((AVRational){frame_rate.den, frame_rate.num}) : 0);
            pts = (frame->pts == AV_NOPTS_VALUE) ? NAN : frame->pts * av_q2d(tb);
            ret = queue_picture(is, frame, pts, duration, fd ? fd->pkt_pos : -1, is->viddec.pkt_serial);
            av_frame_unref(frame);
            if (is->videoq.serial != is->viddec.pkt_serial)
                break;
        }

        if (ret < 0)
            goto the_end;
    }
 the_end:
    avfilter_graph_free(&graph);
    av_frame_free(&frame);
    return 0;
}

static int subtitle_thread(void *arg)
{
    VideoState *is = arg;
    Frame *sp;
    int got_subtitle;
    double pts;

    for (;;) {
        if (!(sp = frame_queue_peek_writable(&is->subpq)))
            return 0;

        if ((got_subtitle = decoder_decode_frame(&is->subdec, NULL, &sp->sub)) < 0)
            break;

        pts = 0;

        if (got_subtitle && sp->sub.format == 0) {
            if (sp->sub.pts != AV_NOPTS_VALUE)
                pts = sp->sub.pts / (double)AV_TIME_BASE;
            sp->pts = pts;
            sp->serial = is->subdec.pkt_serial;
            sp->width = is->subdec.avctx->width;
            sp->height = is->subdec.avctx->height;
            sp->uploaded = 0;

            /* now we can update the picture count */
            frame_queue_push(&is->subpq);
        } else if (got_subtitle) {
            avsubtitle_free(&sp->sub);
        }
    }
    return 0;
}

/* copy samples for viewing in editor window */
static void update_sample_display(VideoState *is, short *samples, int samples_size)
{
    int size, len;

    size = samples_size / sizeof(short);
    while (size > 0) {
        len = SAMPLE_ARRAY_SIZE - is->sample_array_index;
        if (len > size)
            len = size;
        memcpy(is->sample_array + is->sample_array_index, samples, len * sizeof(short));
        samples += len;
        is->sample_array_index += len;
        if (is->sample_array_index >= SAMPLE_ARRAY_SIZE)
            is->sample_array_index = 0;
        size -= len;
    }
}

/* return the wanted number of samples to get better sync if sync_type is video
 * or external master clock */
static int synchronize_audio(VideoState *is, int nb_samples)
{
    int wanted_nb_samples = nb_samples;

    /* if not master, then we try to remove or add samples to correct the clock */
    if (get_master_sync_type(is) != AV_SYNC_AUDIO_MASTER) {
        double diff, avg_diff;
        int min_nb_samples, max_nb_samples;

        diff = get_clock(&is->audclk) - get_master_clock(is);

        if (!isnan(diff) && fabs(diff) < AV_NOSYNC_THRESHOLD) {
            is->audio_diff_cum = diff + is->audio_diff_avg_coef * is->audio_diff_cum;
            if (is->audio_diff_avg_count < AUDIO_DIFF_AVG_NB) {
                /* not enough measures to have a correct estimate */
                is->audio_diff_avg_count++;
            } else {
                /* estimate the A-V difference */
                avg_diff = is->audio_diff_cum * (1.0 - is->audio_diff_avg_coef);

                if (fabs(avg_diff) >= is->audio_diff_threshold) {
                    wanted_nb_samples = nb_samples + (int)(diff * is->audio_src.freq);
                    min_nb_samples = ((nb_samples * (100 - SAMPLE_CORRECTION_PERCENT_MAX) / 100));
                    max_nb_samples = ((nb_samples * (100 + SAMPLE_CORRECTION_PERCENT_MAX) / 100));
                    wanted_nb_samples = av_clip(wanted_nb_samples, min_nb_samples, max_nb_samples);
                }
                av_log(NULL, AV_LOG_TRACE, "diff=%f adiff=%f sample_diff=%d apts=%0.3f %f\n",
                        diff, avg_diff, wanted_nb_samples - nb_samples,
                        is->audio_clock, is->audio_diff_threshold);
            }
        } else {
            /* too big difference : may be initial PTS errors, so
               reset A-V filter */
            is->audio_diff_avg_count = 0;
            is->audio_diff_cum       = 0;
        }
    }

    return wanted_nb_samples;
}

/**
 * Decode one audio frame and return its uncompressed size.
 *
 * The processed audio frame is decoded, converted if required, and
 * stored in is->audio_buf, with size in bytes given by the return
 * value.
 */
static int audio_decode_frame(VideoState *is)
{
    int data_size, resampled_data_size;
    av_unused double audio_clock0;
    int wanted_nb_samples;
    Frame *af;

    if (is->paused)
        return -1;

    do {
#if defined(_WIN32)
        while (frame_queue_nb_remaining(&is->sampq) == 0) {
            if ((av_gettime_relative() - audio_callback_time) > 1000000LL * is->audio_hw_buf_size / is->audio_tgt.bytes_per_sec / 2)
                return -1;
            av_usleep (1000);
        }
#endif
        if (!(af = frame_queue_peek_readable(&is->sampq)))
            return -1;
        frame_queue_next(&is->sampq);
    } while (af->serial != is->audioq.serial);

    data_size = av_samples_get_buffer_size(NULL, af->frame->ch_layout.nb_channels,
                                           af->frame->nb_samples,
                                           af->frame->format, 1);

    wanted_nb_samples = synchronize_audio(is, af->frame->nb_samples);

    if (af->frame->format        != is->audio_src.fmt            ||
        av_channel_layout_compare(&af->frame->ch_layout, &is->audio_src.ch_layout) ||
        af->frame->sample_rate   != is->audio_src.freq           ||
        (wanted_nb_samples       != af->frame->nb_samples && !is->swr_ctx)) {
        swr_free(&is->swr_ctx);
        swr_alloc_set_opts2(&is->swr_ctx,
                            &is->audio_tgt.ch_layout, is->audio_tgt.fmt, is->audio_tgt.freq,
                            &af->frame->ch_layout, af->frame->format, af->frame->sample_rate,
                            0, NULL);
        if (!is->swr_ctx || swr_init(is->swr_ctx) < 0) {
            av_log(NULL, AV_LOG_ERROR,
                   "Cannot create sample rate converter for conversion of %d Hz %s %d channels to %d Hz %s %d channels!\n",
                    af->frame->sample_rate, av_get_sample_fmt_name(af->frame->format), af->frame->ch_layout.nb_channels,
                    is->audio_tgt.freq, av_get_sample_fmt_name(is->audio_tgt.fmt), is->audio_tgt.ch_layout.nb_channels);
            swr_free(&is->swr_ctx);
            return -1;
        }
        if (av_channel_layout_copy(&is->audio_src.ch_layout, &af->frame->ch_layout) < 0)
            return -1;
        is->audio_src.freq = af->frame->sample_rate;
        is->audio_src.fmt = af->frame->format;
    }

    if (is->swr_ctx) {
        const uint8_t **in = (const uint8_t **)af->frame->extended_data;
        uint8_t **out = &is->audio_buf1;
        int out_count = (int64_t)wanted_nb_samples * is->audio_tgt.freq / af->frame->sample_rate + 256;
        int out_size  = av_samples_get_buffer_size(NULL, is->audio_tgt.ch_layout.nb_channels, out_count, is->audio_tgt.fmt, 0);
        int len2;
        if (out_size < 0) {
            av_log(NULL, AV_LOG_ERROR, "av_samples_get_buffer_size() failed\n");
            return -1;
        }
        if (wanted_nb_samples != af->frame->nb_samples) {
            if (swr_set_compensation(is->swr_ctx, (wanted_nb_samples - af->frame->nb_samples) * is->audio_tgt.freq / af->frame->sample_rate,
                                        wanted_nb_samples * is->audio_tgt.freq / af->frame->sample_rate) < 0) {
                av_log(NULL, AV_LOG_ERROR, "swr_set_compensation() failed\n");
                return -1;
            }
        }
        av_fast_malloc(&is->audio_buf1, &is->audio_buf1_size, out_size);
        if (!is->audio_buf1)
            return AVERROR(ENOMEM);
        len2 = swr_convert(is->swr_ctx, out, out_count, in, af->frame->nb_samples);
        if (len2 < 0) {
            av_log(NULL, AV_LOG_ERROR, "swr_convert() failed\n");
            return -1;
        }
        if (len2 == out_count) {
            av_log(NULL, AV_LOG_WARNING, "audio buffer is probably too small\n");
            if (swr_init(is->swr_ctx) < 0)
                swr_free(&is->swr_ctx);
        }
        is->audio_buf = is->audio_buf1;
        resampled_data_size = len2 * is->audio_tgt.ch_layout.nb_channels * av_get_bytes_per_sample(is->audio_tgt.fmt);
    } else {
        is->audio_buf = af->frame->data[0];
        resampled_data_size = data_size;
    }

    audio_clock0 = is->audio_clock;
    /* update the audio clock with the pts */
    if (!isnan(af->pts))
        is->audio_clock = af->pts + (double) af->frame->nb_samples / af->frame->sample_rate;
    else
        is->audio_clock = NAN;
    is->audio_clock_serial = af->serial;
#ifdef DEBUG
    {
        static double last_clock;
        printf("audio: delay=%0.3f clock=%0.3f clock0=%0.3f\n",
               is->audio_clock - last_clock,
               is->audio_clock, audio_clock0);
        last_clock = is->audio_clock;
    }
#endif
    return resampled_data_size;
}

/* prepare a new audio buffer */
static void sdl_audio_callback(void *opaque, Uint8 *stream, int len)
{
    VideoState *is = opaque;
    int audio_size, len1, vol;

    audio_callback_time = av_gettime_relative();

    while (len > 0) {
        if (is->audio_buf_index >= is->audio_buf_size) {
           audio_size = audio_decode_frame(is);
           if (audio_size < 0) {
                /* if error, just output silence */
               is->audio_buf = NULL;
               is->audio_buf_size = SDL_AUDIO_MIN_BUFFER_SIZE / is->audio_tgt.frame_size * is->audio_tgt.frame_size;
           } else {
               if (is->show_mode != SHOW_MODE_VIDEO)
                   update_sample_display(is, (int16_t *)is->audio_buf, audio_size);
               is->audio_buf_size = audio_size;
           }
           is->audio_buf_index = 0;
        }
        len1 = is->audio_buf_size - is->audio_buf_index;
        if (len1 > len)
            len1 = len;
        if (is->audio_buf && !is->paused) {         /* the loudness, for the cover art backdrop */
            const int16_t *sm = (const int16_t *)((uint8_t *)is->audio_buf + is->audio_buf_index);
            int cnt = len1 / 2, k, used = 0;
            double acc = 0;

            for (k = 0; k < cnt; k += 8, used++)
                acc += (double)sm[k] * sm[k];
            is->level = used ? (float)(sqrt(acc / used) / 32768.0) : 0.0f;
        } else {
            is->level = 0.0f;
        }
        vol = (int)(is->audio_volume * is->xf_gain * ui_sleep_gain + 0.5f);        /* v39: no quiet gap around a seek, as in ffplay */
        if (!is->muted && is->audio_buf && vol == SDL_MIX_MAXVOLUME)
            memcpy(stream, (uint8_t *)is->audio_buf + is->audio_buf_index, len1);
        else {
            memset(stream, 0, len1);
            if (!is->muted && is->audio_buf)
                SDL_MixAudioFormat(stream, (uint8_t *)is->audio_buf + is->audio_buf_index, AUDIO_S16SYS, len1, vol);
        }
        len -= len1;
        stream += len1;
        is->audio_buf_index += len1;
    }
    is->audio_write_buf_size = is->audio_buf_size - is->audio_buf_index;
    /* Let's assume the audio driver that is used by SDL has two periods. */
    if (!isnan(is->audio_clock)) {
        set_clock_at(&is->audclk, is->audio_clock - (double)(2 * is->audio_hw_buf_size + is->audio_write_buf_size) / is->audio_tgt.bytes_per_sec, is->audio_clock_serial, audio_callback_time / 1000000.0);
        sync_clock_to_slave(&is->extclk, &is->audclk);
    }
}

static int audio_open(void *opaque, AVChannelLayout *wanted_channel_layout, int wanted_sample_rate, struct AudioParams *audio_hw_params)
{
    SDL_AudioSpec wanted_spec, spec;
    const char *env;
    static const int next_nb_channels[] = {0, 0, 1, 6, 2, 6, 4, 6};
    static const int next_sample_rates[] = {0, 44100, 48000, 96000, 192000};
    int next_sample_rate_idx = FF_ARRAY_ELEMS(next_sample_rates) - 1;
    int wanted_nb_channels = wanted_channel_layout->nb_channels;

    env = SDL_getenv("SDL_AUDIO_CHANNELS");
    if (env) {
        wanted_nb_channels = atoi(env);
        av_channel_layout_uninit(wanted_channel_layout);
        av_channel_layout_default(wanted_channel_layout, wanted_nb_channels);
    }
    if (wanted_channel_layout->order != AV_CHANNEL_ORDER_NATIVE) {
        av_channel_layout_uninit(wanted_channel_layout);
        av_channel_layout_default(wanted_channel_layout, wanted_nb_channels);
    }
    wanted_nb_channels = wanted_channel_layout->nb_channels;
    wanted_spec.channels = wanted_nb_channels;
    wanted_spec.freq = wanted_sample_rate;
    if (wanted_spec.freq <= 0 || wanted_spec.channels <= 0) {
        av_log(NULL, AV_LOG_ERROR, "Invalid sample rate or channel count!\n");
        return -1;
    }
    while (next_sample_rate_idx && next_sample_rates[next_sample_rate_idx] >= wanted_spec.freq)
        next_sample_rate_idx--;
    wanted_spec.format = AUDIO_S16SYS;
    wanted_spec.silence = 0;
    wanted_spec.samples = FFMAX(SDL_AUDIO_MIN_BUFFER_SIZE, 2 << av_log2(wanted_spec.freq / SDL_AUDIO_MAX_CALLBACKS_PER_SEC));
    wanted_spec.callback = sdl_audio_callback;
    wanted_spec.userdata = opaque;
    while (!(audio_dev = SDL_OpenAudioDevice(NULL, 0, &wanted_spec, &spec, SDL_AUDIO_ALLOW_FREQUENCY_CHANGE | SDL_AUDIO_ALLOW_CHANNELS_CHANGE))) {
        av_log(NULL, AV_LOG_WARNING, "SDL_OpenAudio (%d channels, %d Hz): %s\n",
               wanted_spec.channels, wanted_spec.freq, SDL_GetError());
        wanted_spec.channels = next_nb_channels[FFMIN(7, wanted_spec.channels)];
        if (!wanted_spec.channels) {
            wanted_spec.freq = next_sample_rates[next_sample_rate_idx--];
            wanted_spec.channels = wanted_nb_channels;
            if (!wanted_spec.freq) {
                av_log(NULL, AV_LOG_ERROR,
                       "No more combinations to try, audio open failed\n");
                return -1;
            }
        }
        av_channel_layout_default(wanted_channel_layout, wanted_spec.channels);
    }
    if (spec.format != AUDIO_S16SYS) {
        av_log(NULL, AV_LOG_ERROR,
               "SDL advised audio format %d is not supported!\n", spec.format);
        return -1;
    }
    if (spec.channels != wanted_spec.channels) {
        av_channel_layout_uninit(wanted_channel_layout);
        av_channel_layout_default(wanted_channel_layout, spec.channels);
        if (wanted_channel_layout->order != AV_CHANNEL_ORDER_NATIVE) {
            av_log(NULL, AV_LOG_ERROR,
                   "SDL advised channel count %d is not supported!\n", spec.channels);
            return -1;
        }
    }

    audio_hw_params->fmt = AV_SAMPLE_FMT_S16;
    audio_hw_params->freq = spec.freq;
    if (av_channel_layout_copy(&audio_hw_params->ch_layout, wanted_channel_layout) < 0)
        return -1;
    audio_hw_params->frame_size = av_samples_get_buffer_size(NULL, audio_hw_params->ch_layout.nb_channels, 1, audio_hw_params->fmt, 1);
    audio_hw_params->bytes_per_sec = av_samples_get_buffer_size(NULL, audio_hw_params->ch_layout.nb_channels, audio_hw_params->freq, audio_hw_params->fmt, 1);
    if (audio_hw_params->bytes_per_sec <= 0 || audio_hw_params->frame_size <= 0) {
        av_log(NULL, AV_LOG_ERROR, "av_samples_get_buffer_size failed\n");
        return -1;
    }
    return spec.size;
}

/* open a given stream. Return 0 if OK */
static int stream_component_open(VideoState *is, int stream_index)
{
    AVFormatContext *ic = is->ic;
    AVCodecContext *avctx;
    const AVCodec *codec;
    const char *forced_codec_name = NULL;
    AVDictionary *opts = NULL;
    const AVDictionaryEntry *t = NULL;
    int sample_rate;
    AVChannelLayout ch_layout = { 0 };
    int ret = 0;
    int stream_lowres = lowres;

    if (stream_index < 0 || stream_index >= ic->nb_streams)
        return -1;

    avctx = avcodec_alloc_context3(NULL);
    if (!avctx)
        return AVERROR(ENOMEM);

    ret = avcodec_parameters_to_context(avctx, ic->streams[stream_index]->codecpar);
    if (ret < 0)
        goto fail;
    avctx->pkt_timebase = ic->streams[stream_index]->time_base;

    codec = avcodec_find_decoder(avctx->codec_id);

    switch(avctx->codec_type){
        case AVMEDIA_TYPE_AUDIO   : is->last_audio_stream    = stream_index; forced_codec_name =    audio_codec_name; break;
        case AVMEDIA_TYPE_SUBTITLE: is->last_subtitle_stream = stream_index; forced_codec_name = subtitle_codec_name; break;
        case AVMEDIA_TYPE_VIDEO   : is->last_video_stream    = stream_index; forced_codec_name =    video_codec_name; break;
    }
    if (forced_codec_name)
        codec = avcodec_find_decoder_by_name(forced_codec_name);
    if (!codec) {
        if (forced_codec_name) av_log(NULL, AV_LOG_WARNING,
                                      "No codec could be found with name '%s'\n", forced_codec_name);
        else                   av_log(NULL, AV_LOG_WARNING,
                                      "No decoder could be found for codec %s\n", avcodec_get_name(avctx->codec_id));
        ret = AVERROR(EINVAL);
        goto fail;
    }

    avctx->codec_id = codec->id;
    if (stream_lowres > codec->max_lowres) {
        av_log(avctx, AV_LOG_WARNING, "The maximum value for lowres supported by the decoder is %d\n",
                codec->max_lowres);
        stream_lowres = codec->max_lowres;
    }
    avctx->lowres = stream_lowres;

    if (fast)
        avctx->flags2 |= AV_CODEC_FLAG2_FAST;

    ret = filter_codec_opts(codec_opts, avctx->codec_id, ic,
                            ic->streams[stream_index], codec, &opts);
    if (ret < 0)
        goto fail;

    if (!av_dict_get(opts, "threads", NULL, 0))
        av_dict_set(&opts, "threads", "auto", 0);
    if (stream_lowres)
        av_dict_set_int(&opts, "lowres", stream_lowres, 0);

    av_dict_set(&opts, "flags", "+copy_opaque", AV_DICT_MULTIKEY);

    if ((ret = avcodec_open2(avctx, codec, &opts)) < 0) {
        goto fail;
    }
    if ((t = av_dict_get(opts, "", NULL, AV_DICT_IGNORE_SUFFIX))) {
        av_log(NULL, AV_LOG_ERROR, "Option %s not found.\n", t->key);
        ret =  AVERROR_OPTION_NOT_FOUND;
        goto fail;
    }

    is->eof = 0;
    ic->streams[stream_index]->discard = AVDISCARD_DEFAULT;
    switch (avctx->codec_type) {
    case AVMEDIA_TYPE_AUDIO:
        {
            AVFilterContext *sink;

            is->audio_filter_src.freq           = avctx->sample_rate;
            ret = av_channel_layout_copy(&is->audio_filter_src.ch_layout, &avctx->ch_layout);
            if (ret < 0)
                goto fail;
            is->audio_filter_src.fmt            = avctx->sample_fmt;
            if ((ret = configure_audio_filters(is, afilters, 0)) < 0)
                goto fail;
            sink = is->out_audio_filter;
            sample_rate    = av_buffersink_get_sample_rate(sink);
            ret = av_buffersink_get_ch_layout(sink, &ch_layout);
            if (ret < 0)
                goto fail;
        }

        /* prepare audio output */
        if ((ret = audio_open(is, &ch_layout, sample_rate, &is->audio_tgt)) < 0)
            goto fail;
        is->audio_hw_buf_size = ret;
        is->audio_src = is->audio_tgt;
        is->audio_buf_size  = 0;
        is->audio_buf_index = 0;

        /* init averaging filter */
        is->audio_diff_avg_coef  = exp(log(0.01) / AUDIO_DIFF_AVG_NB);
        is->audio_diff_avg_count = 0;
        /* since we do not have a precise anough audio FIFO fullness,
           we correct audio sync only if larger than this threshold */
        is->audio_diff_threshold = (double)(is->audio_hw_buf_size) / is->audio_tgt.bytes_per_sec;

        is->audio_stream = stream_index;
        is->audio_st = ic->streams[stream_index];

        if ((ret = decoder_init(&is->auddec, avctx, &is->audioq, is->continue_read_thread)) < 0)
            goto fail;
        if (is->ic->iformat->flags & AVFMT_NOTIMESTAMPS) {
            is->auddec.start_pts = is->audio_st->start_time;
            is->auddec.start_pts_tb = is->audio_st->time_base;
        }
        if ((ret = decoder_start(&is->auddec, audio_thread, "audio_decoder", is)) < 0)
            goto out;
        is->audio_dev_id = audio_dev;
        SDL_PauseAudioDevice(is->audio_dev_id, 0);
        break;
    case AVMEDIA_TYPE_VIDEO:
        is->video_stream = stream_index;
        is->video_st = ic->streams[stream_index];

        if ((ret = decoder_init(&is->viddec, avctx, &is->videoq, is->continue_read_thread)) < 0)
            goto fail;
        if ((ret = decoder_start(&is->viddec, video_thread, "video_decoder", is)) < 0)
            goto out;
        is->queue_attachments_req = 1;
        break;
    case AVMEDIA_TYPE_SUBTITLE:
        is->subtitle_stream = stream_index;
        is->subtitle_st = ic->streams[stream_index];

        if ((ret = decoder_init(&is->subdec, avctx, &is->subtitleq, is->continue_read_thread)) < 0)
            goto fail;
        if ((ret = decoder_start(&is->subdec, subtitle_thread, "subtitle_decoder", is)) < 0)
            goto out;
        break;
    default:
        break;
    }
    goto out;

fail:
    avcodec_free_context(&avctx);
out:
    av_channel_layout_uninit(&ch_layout);
    av_dict_free(&opts);

    return ret;
}

static int decode_interrupt_cb(void *ctx)
{
    VideoState *is = ctx;
    return is->abort_request;
}

static int stream_has_enough_packets(AVStream *st, int stream_id, PacketQueue *queue) {
    return stream_id < 0 ||
           queue->abort_request ||
           (st->disposition & AV_DISPOSITION_ATTACHED_PIC) ||
           queue->nb_packets > MIN_FRAMES && (!queue->duration || av_q2d(st->time_base) * queue->duration > 1.0);
}

static int is_realtime(AVFormatContext *s)
{
    if(   !strcmp(s->iformat->name, "rtp")
       || !strcmp(s->iformat->name, "rtsp")
       || !strcmp(s->iformat->name, "sdp")
    )
        return 1;

    if(s->pb && (   !strncmp(s->url, "rtp:", 4)
                 || !strncmp(s->url, "udp:", 4)
                )
    )
        return 1;
    return 0;
}

/* this thread gets the stream from the disk or the network */
/* The end of the last item of the queue (a video or a song), when the player does not quit: it pauses there instead of going to
   the idle screen (v63). While repeating there is no last item. */
static int ui_hold_last_wanted(VideoState *is)
{
    return !cfg_quit_when_done && is != xf_stream && q_repeat == 0 &&
           q_count > 0 && q_pos >= 0 && q_pos < q_count && q_forced < 0 && queue_next() >= q_count;
}

static int read_thread(void *arg)
{
    VideoState *is = arg;
    AVFormatContext *ic = NULL;
    int err, i, ret;
    int st_index[AVMEDIA_TYPE_NB];
    AVPacket *pkt = NULL;
    int64_t stream_start_time;
    int pkt_in_play_range = 0;
    const AVDictionaryEntry *t;
    SDL_mutex *wait_mutex = SDL_CreateMutex();
    int scan_all_pmts_set = 0;
    int64_t pkt_ts;

    if (!wait_mutex) {
        av_log(NULL, AV_LOG_FATAL, "SDL_CreateMutex(): %s\n", SDL_GetError());
        ret = AVERROR(ENOMEM);
        goto fail;
    }

    memset(st_index, -1, sizeof(st_index));
    is->eof = 0;

    pkt = av_packet_alloc();
    if (!pkt) {
        av_log(NULL, AV_LOG_FATAL, "Could not allocate packet.\n");
        ret = AVERROR(ENOMEM);
        goto fail;
    }
    ic = avformat_alloc_context();
    if (!ic) {
        av_log(NULL, AV_LOG_FATAL, "Could not allocate context.\n");
        ret = AVERROR(ENOMEM);
        goto fail;
    }
    ic->interrupt_callback.callback = decode_interrupt_cb;
    ic->interrupt_callback.opaque = is;
    if (!av_dict_get(format_opts, "scan_all_pmts", NULL, AV_DICT_MATCH_CASE)) {
        av_dict_set(&format_opts, "scan_all_pmts", "1", AV_DICT_DONT_OVERWRITE);
        scan_all_pmts_set = 1;
    }
    err = avformat_open_input(&ic, is->filename, is->iformat, &format_opts);
    if (err < 0) {
        print_error(is->filename, err);
        ret = -1;
        goto fail;
    }
    if (scan_all_pmts_set)
        av_dict_set(&format_opts, "scan_all_pmts", NULL, AV_DICT_MATCH_CASE);

    if ((t = av_dict_get(format_opts, "", NULL, AV_DICT_IGNORE_SUFFIX))) {
        av_log(NULL, AV_LOG_ERROR, "Option %s not found.\n", t->key);
        ret = AVERROR_OPTION_NOT_FOUND;
        goto fail;
    }
    is->ic = ic;

    if (genpts)
        ic->flags |= AVFMT_FLAG_GENPTS;

    if (find_stream_info) {
        AVDictionary **opts;
        int orig_nb_streams = ic->nb_streams;

        err = setup_find_stream_info_opts(ic, codec_opts, &opts);
        if (err < 0) {
            av_log(NULL, AV_LOG_ERROR,
                   "Error setting up avformat_find_stream_info() options\n");
            ret = err;
            goto fail;
        }

        err = avformat_find_stream_info(ic, opts);

        for (i = 0; i < orig_nb_streams; i++)
            av_dict_free(&opts[i]);
        av_freep(&opts);

        if (err < 0) {
            av_log(NULL, AV_LOG_WARNING,
                   "%s: could not find codec parameters\n", is->filename);
            ret = -1;
            goto fail;
        }
    }

    if (ic->pb)
        ic->pb->eof_reached = 0; // FIXME hack, ffplay maybe should not use avio_feof() to test for the end

    if (seek_by_bytes < 0)
        seek_by_bytes = !(ic->iformat->flags & AVFMT_NO_BYTE_SEEK) &&
                        !!(ic->iformat->flags & AVFMT_TS_DISCONT) &&
                        strcmp("ogg", ic->iformat->name);

    is->max_frame_duration = (ic->iformat->flags & AVFMT_TS_DISCONT) ? 10.0 : 3600.0;

    if (!window_title && (t = av_dict_get(ic->metadata, "title", NULL, 0)))
        window_title = av_asprintf("%s - %s", t->value, input_filename);

    /* if seeking requested, we execute it */
    if (start_time != AV_NOPTS_VALUE) {
        int64_t timestamp;

        timestamp = start_time;
        /* add the stream start time */
        if (ic->start_time != AV_NOPTS_VALUE)
            timestamp += ic->start_time;
        ret = avformat_seek_file(ic, -1, INT64_MIN, timestamp, INT64_MAX, 0);
        if (ret < 0) {
            av_log(NULL, AV_LOG_WARNING, "%s: could not seek to position %0.3f\n",
                    is->filename, (double)timestamp / AV_TIME_BASE);
        }
    }

    is->realtime = is_realtime(ic);
    is->ui_seek_step = ui_seek_step_for(ic, &is->ui_seek_exact);    /* the smallest step that moves smoothly for this file (v40), and whether it lands exactly (v41) */

    if (show_status)
        av_dump_format(ic, 0, is->filename, 0);

    for (i = 0; i < ic->nb_streams; i++) {
        AVStream *st = ic->streams[i];
        enum AVMediaType type = st->codecpar->codec_type;
        st->discard = AVDISCARD_ALL;
        if (type >= 0 && wanted_stream_spec[type] && st_index[type] == -1)
            if (avformat_match_stream_specifier(ic, st, wanted_stream_spec[type]) > 0)
                st_index[type] = i;
    }
    for (i = 0; i < AVMEDIA_TYPE_NB; i++) {
        if (wanted_stream_spec[i] && st_index[i] == -1) {
            av_log(NULL, AV_LOG_ERROR, "Stream specifier %s does not match any %s stream\n", wanted_stream_spec[i], av_get_media_type_string(i));
            st_index[i] = INT_MAX;
        }
    }

    if (!video_disable)
        st_index[AVMEDIA_TYPE_VIDEO] =
            av_find_best_stream(ic, AVMEDIA_TYPE_VIDEO,
                                st_index[AVMEDIA_TYPE_VIDEO], -1, NULL, 0);
    if (!audio_disable)
        st_index[AVMEDIA_TYPE_AUDIO] =
            av_find_best_stream(ic, AVMEDIA_TYPE_AUDIO,
                                st_index[AVMEDIA_TYPE_AUDIO],
                                st_index[AVMEDIA_TYPE_VIDEO],
                                NULL, 0);
    if (!video_disable && !subtitle_disable)
        st_index[AVMEDIA_TYPE_SUBTITLE] =
            av_find_best_stream(ic, AVMEDIA_TYPE_SUBTITLE,
                                st_index[AVMEDIA_TYPE_SUBTITLE],
                                (st_index[AVMEDIA_TYPE_AUDIO] >= 0 ?
                                 st_index[AVMEDIA_TYPE_AUDIO] :
                                 st_index[AVMEDIA_TYPE_VIDEO]),
                                NULL, 0);

    is->show_mode = show_mode;
    if (st_index[AVMEDIA_TYPE_VIDEO] >= 0) {
        AVStream *st = ic->streams[st_index[AVMEDIA_TYPE_VIDEO]];
        AVCodecParameters *codecpar = st->codecpar;
        AVRational sar = av_guess_sample_aspect_ratio(ic, st, NULL);
        if (codecpar->width)
            set_default_window_size(codecpar->width, codecpar->height, sar);
    }

    /* open the streams */
    if (st_index[AVMEDIA_TYPE_AUDIO] >= 0) {
        stream_component_open(is, st_index[AVMEDIA_TYPE_AUDIO]);
    }

    ret = -1;
    if (st_index[AVMEDIA_TYPE_VIDEO] >= 0) {
        ret = stream_component_open(is, st_index[AVMEDIA_TYPE_VIDEO]);
    }
    if (is->show_mode == SHOW_MODE_NONE)
        is->show_mode = ret >= 0 ? SHOW_MODE_VIDEO : SHOW_MODE_RDFT;

    if (st_index[AVMEDIA_TYPE_SUBTITLE] >= 0) {
        stream_component_open(is, st_index[AVMEDIA_TYPE_SUBTITLE]);
    }

    if (is->video_stream < 0 && is->audio_stream < 0) {
        av_log(NULL, AV_LOG_FATAL, "Failed to open file '%s' or configure filtergraph\n",
               is->filename);
        ret = -1;
        goto fail;
    }

    if (infinite_buffer < 0 && is->realtime)
        infinite_buffer = 1;

    for (;;) {
        if (is->abort_request)
            break;
        if (is->paused != is->last_paused) {
            is->last_paused = is->paused;
            if (is->paused)
                is->read_pause_return = av_read_pause(ic);
            else
                av_read_play(ic);
        }
#if CONFIG_RTSP_DEMUXER || CONFIG_MMSH_PROTOCOL
        if (is->paused &&
                (!strcmp(ic->iformat->name, "rtsp") ||
                 (ic->pb && !strncmp(input_filename, "mmsh:", 5)))) {
            /* wait 10 ms to avoid trying to get another packet */
            /* XXX: horrible */
            SDL_Delay(10);
            continue;
        }
#endif
        if (is->seek_req) {
            int64_t seek_target = is->seek_pos;
            int64_t seek_min    = is->seek_rel > 0 ? seek_target - is->seek_rel + 2: INT64_MIN;
            int64_t seek_max    = is->seek_rel < 0 ? seek_target - is->seek_rel - 2: INT64_MAX;
            if (is->seek_precise && !(is->seek_flags & AVSEEK_FLAG_BYTE)) {
                seek_min = INT64_MIN;           /* exact landing: start at the key frame before the time, */
                seek_max = seek_target;         /* the pictures and sound before it are skipped */
            }
// FIXME the +-2 is due to rounding being not done in the correct direction in generation
//      of the seek_pos/seek_rel variables

            ret = avformat_seek_file(is->ic, -1, seek_min, seek_target, seek_max, is->seek_flags);
            if (ret < 0) {
                av_log(NULL, AV_LOG_ERROR,
                       "%s: error while seeking\n", is->ic->url);
            } else {
                if (is->audio_stream >= 0)
                    packet_queue_flush(&is->audioq);
                if (is->subtitle_stream >= 0)
                    packet_queue_flush(&is->subtitleq);
                if (is->video_stream >= 0)
                    packet_queue_flush(&is->videoq);
                if (is->seek_flags & AVSEEK_FLAG_BYTE) {
                   set_clock(&is->extclk, NAN, 0);
                } else {
                   set_clock(&is->extclk, seek_target / (double)AV_TIME_BASE, 0);
                }
                is->prec_v = is->prec_a = 0;
                if (is->seek_precise && !(is->seek_flags & AVSEEK_FLAG_BYTE)) {
                    is->prec_target = seek_target / (double)AV_TIME_BASE;
                    if (is->video_stream >= 0 && !(is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC)) {
                        is->prec_ser_v = is->videoq.serial;
                        is->prec_v = 1;
                    }
                    if (is->audio_stream >= 0) {
                        is->prec_ser_a = is->audioq.serial;
                        is->prec_a = 1;
                    }
                }

            }
            is->seek_req = 0;
            is->queue_attachments_req = 1;
            is->eof = 0;
            if (is->paused)
                step_to_next_frame(is);
        }
        if (is->queue_attachments_req) {
            if (is->video_st && is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC) {
                if ((ret = av_packet_ref(pkt, &is->video_st->attached_pic)) < 0)
                    goto fail;
                packet_queue_put(&is->videoq, pkt);
                packet_queue_put_nullpacket(&is->videoq, pkt, is->video_stream);
            }
            is->queue_attachments_req = 0;
        }

        /* if the queue are full, no need to read more */
        if (infinite_buffer<1 &&
              (is->audioq.size + is->videoq.size + is->subtitleq.size > MAX_QUEUE_SIZE
            || (stream_has_enough_packets(is->audio_st, is->audio_stream, &is->audioq) &&
                stream_has_enough_packets(is->video_st, is->video_stream, &is->videoq) &&
                stream_has_enough_packets(is->subtitle_st, is->subtitle_stream, &is->subtitleq)))) {
            /* wait 10 ms */
            SDL_LockMutex(wait_mutex);
            SDL_CondWaitTimeout(is->continue_read_thread, wait_mutex, 10);
            SDL_UnlockMutex(wait_mutex);
            continue;
        }
        if (!is->paused &&
            (!is->audio_st || (is->auddec.finished == is->audioq.serial && frame_queue_nb_remaining(&is->sampq) == 0)) &&
            (!is->video_st || (is->viddec.finished == is->videoq.serial && frame_queue_nb_remaining(&is->pictq) == 0))) {
            if (loop != 1 && (!loop || --loop)) {
                stream_seek(is, start_time != AV_NOPTS_VALUE ? start_time : 0, 0, 0);
            } else if (autoexit) {
                if (ui_hold_last_wanted(is)) {
                    if (!is->ui_held)
                        is->ui_hold = 1;        /* the main loop pauses on the last picture */
                } else {
                    ui_ended_is = is;           /* v63: a normal end, not a failed file */
                    ret = AVERROR_EOF;
                    goto fail;
                }
            }
        }
        ret = av_read_frame(ic, pkt);
        if (ret < 0) {
            if ((ret == AVERROR_EOF || avio_feof(ic->pb)) && !is->eof) {
                if (is->video_stream >= 0)
                    packet_queue_put_nullpacket(&is->videoq, pkt, is->video_stream);
                if (is->audio_stream >= 0)
                    packet_queue_put_nullpacket(&is->audioq, pkt, is->audio_stream);
                if (is->subtitle_stream >= 0)
                    packet_queue_put_nullpacket(&is->subtitleq, pkt, is->subtitle_stream);
                is->eof = 1;
            }
            if (ic->pb && ic->pb->error) {
                if (autoexit)
                    goto fail;
                else
                    break;
            }
            SDL_LockMutex(wait_mutex);
            SDL_CondWaitTimeout(is->continue_read_thread, wait_mutex, 10);
            SDL_UnlockMutex(wait_mutex);
            continue;
        } else {
            is->eof = 0;
        }
        /* check if packet is in play range specified by user, then queue, otherwise discard */
        stream_start_time = ic->streams[pkt->stream_index]->start_time;
        pkt_ts = pkt->pts == AV_NOPTS_VALUE ? pkt->dts : pkt->pts;
        pkt_in_play_range = duration == AV_NOPTS_VALUE ||
                (pkt_ts - (stream_start_time != AV_NOPTS_VALUE ? stream_start_time : 0)) *
                av_q2d(ic->streams[pkt->stream_index]->time_base) -
                (double)(start_time != AV_NOPTS_VALUE ? start_time : 0) / 1000000
                <= ((double)duration / 1000000);
        if (pkt->stream_index == is->audio_stream && pkt_in_play_range) {
            packet_queue_put(&is->audioq, pkt);
        } else if (pkt->stream_index == is->video_stream && pkt_in_play_range
                   && !(is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC)) {
            packet_queue_put(&is->videoq, pkt);
        } else if (pkt->stream_index == is->subtitle_stream && pkt_in_play_range) {
            packet_queue_put(&is->subtitleq, pkt);
        } else {
            av_packet_unref(pkt);
        }
    }

    ret = 0;
 fail:
    if (ic && !is->ic)
        avformat_close_input(&ic);

    av_packet_free(&pkt);
    if (ret != 0) {
        SDL_Event event;

        if (ui_ended_is == is)                  /* v63: it reached its end: not a failure, so repeat and quit-at-the-end see a played item */
            ui_ended_is = NULL;
        else
            ui_failed_is = is;                  /* v47: the main loop skips this item instead of repeating or quitting */
        event.type = FF_QUIT_EVENT;
        event.user.data1 = is;
        SDL_PushEvent(&event);
    }
    SDL_DestroyMutex(wait_mutex);
    return 0;
}

static VideoState *stream_open(const char *filename,
                               const AVInputFormat *iformat)
{
    VideoState *is;

    is = av_mallocz(sizeof(VideoState));
    if (!is)
        return NULL;
    is->last_video_stream = is->video_stream = -1;
    is->last_audio_stream = is->audio_stream = -1;
    is->last_subtitle_stream = is->subtitle_stream = -1;
    is->filename = av_strdup(filename);
    if (!is->filename)
        goto fail;
    is->iformat = iformat;
    is->ytop    = 0;
    is->xleft   = 0;

    /* start video display */
    if (frame_queue_init(&is->pictq, &is->videoq, VIDEO_PICTURE_QUEUE_SIZE, 1) < 0)
        goto fail;
    if (frame_queue_init(&is->subpq, &is->subtitleq, SUBPICTURE_QUEUE_SIZE, 0) < 0)
        goto fail;
    if (frame_queue_init(&is->sampq, &is->audioq, SAMPLE_QUEUE_SIZE, 1) < 0)
        goto fail;

    if (packet_queue_init(&is->videoq) < 0 ||
        packet_queue_init(&is->audioq) < 0 ||
        packet_queue_init(&is->subtitleq) < 0)
        goto fail;

    if (!(is->continue_read_thread = SDL_CreateCond())) {
        av_log(NULL, AV_LOG_FATAL, "SDL_CreateCond(): %s\n", SDL_GetError());
        goto fail;
    }

    init_clock(&is->vidclk, &is->videoq.serial);
    init_clock(&is->audclk, &is->audioq.serial);
    init_clock(&is->extclk, &is->extclk.serial);
    is->audio_clock_serial = -1;
    if (startup_volume < 0)
        av_log(NULL, AV_LOG_WARNING, "-volume=%d < 0, setting to 0\n", startup_volume);
    if (startup_volume > 100)
        av_log(NULL, AV_LOG_WARNING, "-volume=%d > 100, setting to 100\n", startup_volume);
    startup_volume = av_clip(startup_volume, 0, 100);
    startup_volume = av_clip(SDL_MIX_MAXVOLUME * startup_volume / 100, 0, SDL_MIX_MAXVOLUME);
    is->audio_volume = volume_load(startup_volume);
    is->muted = 0;
    is->xf_gain = xf_open_gain;
    is->stream_id = ++ui_stream_serial;
    is->av_sync_type = av_sync_type;
    is->read_tid     = SDL_CreateThread(read_thread, "read_thread", is);
    if (!is->read_tid) {
        av_log(NULL, AV_LOG_FATAL, "SDL_CreateThread(): %s\n", SDL_GetError());
fail:
        stream_close(is);
        return NULL;
    }
    return is;
}

static av_unused void stream_cycle_channel(VideoState *is, int codec_type)
{
    AVFormatContext *ic = is->ic;
    int start_index, stream_index;
    int old_index;
    AVStream *st;
    AVProgram *p = NULL;
    int nb_streams = is->ic->nb_streams;

    if (codec_type == AVMEDIA_TYPE_VIDEO) {
        start_index = is->last_video_stream;
        old_index = is->video_stream;
    } else if (codec_type == AVMEDIA_TYPE_AUDIO) {
        start_index = is->last_audio_stream;
        old_index = is->audio_stream;
    } else {
        start_index = is->last_subtitle_stream;
        old_index = is->subtitle_stream;
    }
    stream_index = start_index;

    if (codec_type != AVMEDIA_TYPE_VIDEO && is->video_stream != -1) {
        p = av_find_program_from_stream(ic, NULL, is->video_stream);
        if (p) {
            nb_streams = p->nb_stream_indexes;
            for (start_index = 0; start_index < nb_streams; start_index++)
                if (p->stream_index[start_index] == stream_index)
                    break;
            if (start_index == nb_streams)
                start_index = -1;
            stream_index = start_index;
        }
    }

    for (;;) {
        if (++stream_index >= nb_streams)
        {
            if (codec_type == AVMEDIA_TYPE_SUBTITLE)
            {
                stream_index = -1;
                is->last_subtitle_stream = -1;
                goto the_end;
            }
            if (start_index == -1)
                return;
            stream_index = 0;
        }
        if (stream_index == start_index)
            return;
        st = is->ic->streams[p ? p->stream_index[stream_index] : stream_index];
        if (st->codecpar->codec_type == codec_type) {
            /* check that parameters are OK */
            switch (codec_type) {
            case AVMEDIA_TYPE_AUDIO:
                if (st->codecpar->sample_rate != 0 &&
                    st->codecpar->ch_layout.nb_channels != 0)
                    goto the_end;
                break;
            case AVMEDIA_TYPE_VIDEO:
            case AVMEDIA_TYPE_SUBTITLE:
                goto the_end;
            default:
                break;
            }
        }
    }
 the_end:
    if (p && stream_index != -1)
        stream_index = p->stream_index[stream_index];
    av_log(NULL, AV_LOG_INFO, "Switch %s stream from #%d to #%d\n",
           av_get_media_type_string(codec_type),
           old_index,
           stream_index);

    stream_component_close(is, old_index);
    stream_component_open(is, stream_index);
}


/* Fill the screen under the panel (on = 1) or give the window its own size back (on = 0) */
static void ui_max_set(int on)
{
    ui_maxed = on;
    ui_fs_toggle_at = av_gettime_relative();
    ui_prog_until = av_gettime_relative() + 2000000;
    {                                           /* wait (at most 0.4 s) until the window manager has left full screen */
        int64_t t0 = av_gettime_relative();

        SDL_PumpEvents();
        while (av_gettime_relative() - t0 < 400000 &&
               (SDL_GetWindowFlags(cur_tab->window) & (SDL_WINDOW_FULLSCREEN | SDL_WINDOW_FULLSCREEN_DESKTOP))) {
            SDL_Delay(10);
            SDL_PumpEvents();
        }
    }
    if (on) {
        SDL_MaximizeWindow(cur_tab->window);
    } else {
        int64_t t0 = av_gettime_relative();

        SDL_RestoreWindow(cur_tab->window);
        SDL_PumpEvents();
        while (av_gettime_relative() - t0 < 400000 && (SDL_GetWindowFlags(cur_tab->window) & SDL_WINDOW_MAXIMIZED)) {
            SDL_Delay(10);                      /* the corner that is grabbed next needs the new size */
            SDL_PumpEvents();
        }
    }
}

/* F, the title bar button and Esc: complete full screen on or off. Off goes back to where it came from (the window,
   or the window that fills the screen). */
static void ui_pip_end(void);

static int ui_pip_grow(VideoState *is);
static void ui_pip_left_fs(void);

static void toggle_full_screen(VideoState *is)
{
    if (ui_grow_on)
        return;                                 /* the miniplayer is already growing */
    if (ui_pip_grow(is))                        /* v37: the miniplayer grows into full screen, smoothly */
        return;
    ui_pip_end();                               /* the miniplayer ends before full screen */
    is_full_screen = !is_full_screen;
    ui_fs_toggle_at = av_gettime_relative();
    ui_prog_until = av_gettime_relative() + 2000000;     /* the size changes of going in and out are ours */
    SDL_SetWindowFullscreen(cur_tab->window, is_full_screen ? SDL_WINDOW_FULLSCREEN_DESKTOP : 0);
    if (!is_full_screen)
        ui_pip_left_fs();
    if (!is_full_screen && ui_maxed)
        ui_max_set(1);
}

/* A double tap in the picture: window or filled window -> complete full screen (no bars at all) -> the filled window,
   with the title bar and the panel of the window manager, where the corners can be dragged -> complete full screen... */
static void ui_fs_cycle(VideoState *is)
{
    if (ui_grow_on)
        return;
    if (ui_pip_grow(is))                        /* v37: the miniplayer grows into full screen, smoothly */
        return;
    ui_pip_end();
    ui_fs_toggle_at = av_gettime_relative();
    ui_prog_until = av_gettime_relative() + 2000000;
    if (is_full_screen) {
        is_full_screen = 0;
        SDL_SetWindowFullscreen(cur_tab->window, 0);
        ui_max_set(1);
        ui_pip_left_fs();
    } else {
        is_full_screen = 1;
        SDL_SetWindowFullscreen(cur_tab->window, SDL_WINDOW_FULLSCREEN_DESKTOP);
    }
}

static av_unused void toggle_audio_display(VideoState *is)
{
    int next = is->show_mode;
    do {
        next = (next + 1) % SHOW_MODE_NB;
    } while (next != is->show_mode && (next == SHOW_MODE_VIDEO && !is->video_st || next != SHOW_MODE_VIDEO && !is->audio_st));
    if (is->show_mode != next) {
        is->force_refresh = 1;
        is->show_mode = next;
    }
}

static int64_t ui_aspect_due = 0;   /* when to snap the window, 0 = not pending */
static void ui_aspect_tick(VideoState *is);

/* ----- the sleep timer and the crossfade: both are checked on every turn of the event loop ----- */

/* Close the next item if it was started early */
static double ui_xf_t = 0.0;            /* 0 to 1: how far the crossfade has gone */

/* The picture of the next video, drawn over the end of this one, a little stronger each moment */
static void ui_xf_video_draw(VideoState *is, int to_tile)
{
    VideoState *xf = xf_stream;
    Frame *np;
    SDL_Rect r;

    if (!xf || ui_xf_t <= 0.0 || !xf->video_st || (xf->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC) ||
        xf->pictq.size <= 0 || (!to_tile && (ui_flow_video(is) || ui_has_cover(is))))
        return;
    np = frame_queue_peek_last(&xf->pictq);
    if (!np->frame || !np->frame->width || !np->width || !np->height)
        return;
    if (to_tile)                                /* drawn into the picture of the tile: its whole area */
        calculate_display_rect(&r, 0, 0, ui_live_w, ui_live_h, np->width, np->height, np->sar);
    else
        calculate_display_rect(&r, is->xleft, is->ytop, is->width, is->height, np->width, np->height, np->sar);
    set_sdl_yuv_conversion_mode(np->frame);
    if (!np->uploaded) {
        if (upload_texture(&xf->vid_texture, np->frame) < 0) {
            set_sdl_yuv_conversion_mode(NULL);
            return;
        }
        np->uploaded = 1;
        np->flip_v = np->frame->linesize[0] < 0;
    }
    SDL_SetTextureBlendMode(xf->vid_texture, SDL_BLENDMODE_BLEND);
    SDL_SetTextureAlphaMod(xf->vid_texture, (Uint8)(255.0 * av_clipd(ui_xf_t, 0.0, 1.0)));
    SDL_RenderCopyEx(renderer, xf->vid_texture, NULL, &r, 0, NULL, np->flip_v ? SDL_FLIP_VERTICAL : 0);
    SDL_SetTextureAlphaMod(xf->vid_texture, 255);
    set_sdl_yuv_conversion_mode(NULL);
}

static void ui_xf_abort(void)
{
    ui_xf_t = 0.0;
    if (xf_stream) {
        stream_close(xf_stream);
        xf_stream = NULL;
    }
    xf_name = NULL;
}

/* A timed sleep: the sound fades out over the last 20 seconds, then playback pauses.
   is = the stream playing now, or NULL on the idle screen. */
static void ui_sleep_tick(VideoState *is)
{
    int64_t left;
    double pos, dur;

    /* "End of track" / "Sleep after this item": pause a moment before the item ends, and stay where we are.
       The queue view and the queue stay as they are; play carries on into the last moments and then the next item. */
    if (is && q_sleep_item && q_pos >= 0 && q_pos < q_count && q_sleep_item == q_items[q_pos] && !is->paused &&
        is->ic && is->ic->duration > 0) {
        pos = get_master_clock(is);
        if (!isnan(pos)) {
            if (is->ic->start_time != AV_NOPTS_VALUE)
                pos -= is->ic->start_time / (double)AV_TIME_BASE;
            dur = is->ic->duration / (double)AV_TIME_BASE;
            if (dur - pos < 0.35 && dur - pos > -5.0) {
                q_sleep_item = NULL;
                ui_sleep_sel = 0;
                ui_xf_abort();
                is->xf_gain = 1.0f;
                toggle_pause(is);
                is->force_refresh = 1;
            }
        }
    }
    if (!q_sleep_end)
        return;
    left = q_sleep_end - av_gettime_relative();
    if (left <= 0) {
        q_sleep_end = 0;
        ui_sleep_sel = 0;
        ui_sleep_gain = 1.0f;
        ui_xf_abort();
        if (is) {
            is->xf_gain = 1.0f;
            if (!is->paused)
                toggle_pause(is);
            is->force_refresh = 1;
        }
        return;
    }
    ui_sleep_gain = left < 20000000 ? (float)(left / 20000000.0) : 1.0f;
}

/* The crossfade. Shortly before an item ends, the next one is opened as a second stream and starts
   playing quietly. The old one fades out while the new one fades in; when the old one ends, the new
   one simply becomes the stream that is playing (see the main loop). */
static void ui_xfade_tick(VideoState *is)
{
    VideoState *xf = xf_stream;
    double dur, pos, rem, t, c;
    int n = cfg_crossfade, next;

    if (!is || !is->ic || !is->audio_st || q_pos < 0 || q_pos >= q_count)
        return;
    pos = get_master_clock(is);
    if (isnan(pos))
        return;
    if (is->ic->start_time != AV_NOPTS_VALUE)
        pos -= is->ic->start_time / (double)AV_TIME_BASE;
    dur = is->ic->duration > 0 ? is->ic->duration / (double)AV_TIME_BASE : 0;
    rem = dur - pos;
    next = queue_next();

    if (xf) {
        if (n <= 0 || dur <= 0 || next >= q_count || xf_name != q_items[next] || rem > n + 1.0 ||
            (q_sleep_item && q_sleep_item == q_items[q_pos])) {
            is->xf_gain = 1.0f;         /* the plan changed (a seek, a click, the setting): back to normal */
            ui_xf_abort();
            return;
        }
        t = av_clipd(1.0 - rem / n, 0.0, 1.0);
        is->xf_gain = (float)cos(t * M_PI / 2);     /* equal power: the total loudness stays level */
        xf->xf_gain = (float)sin(t * M_PI / 2);
        ui_xf_t = t;                            /* the picture fades in the same way */
        xf->audio_volume = is->audio_volume;
        xf->muted = is->muted;
        if (xf->paused != is->paused)
            stream_toggle_pause(xf);
        c = get_master_clock(xf);               /* nothing shows its pictures yet: drop the old ones */
        if (!isnan(c))
            while (frame_queue_nb_remaining(&xf->pictq) > 1) {
                Frame *nx = frame_queue_peek_next(&xf->pictq);

                if (isnan(nx->pts) || nx->pts >= c)
                    break;
                frame_queue_next(&xf->pictq);
            }
        return;
    }

    if (n <= 0 || is->paused || dur < 2.0 * n + 2.0 || rem > n || rem < 0.3 || q_forced >= 0 || q_step != 1 || q_repeat == 2 ||
        next >= q_count || next == q_pos || q_hold || ui_seek_want || q_items[next] == xf_failed ||
        (q_sleep_item && q_sleep_item == q_items[q_pos]))
        return;
    if (!window_title)
        window_title = input_filename;          /* so opening the next item leaves the window title alone */
    startup_volume = 100;
    xf_open_gain = 0.0f;                        /* silent from the first moment */
    xf = stream_open(q_items[next], file_iformat);
    xf_open_gain = 1.0f;
    if (!xf) {
        xf_failed = q_items[next];
        return;
    }
    xf->audio_volume = is->audio_volume;
    xf->muted = is->muted;
    ui_xf_t = 0.0;
    xf_stream = xf;
    xf_name = q_items[next];
}

/* ----- the desktop's media controls (MPRIS) -----
   ffplay-custom starts a small helper, "ffplay-mpris", which shows up on the desktop as a media player: the sound
   indicator in the top panel, the media keys and playerctl then control playback. We tell the helper what is
   playing through its stdin; it hands commands back through a file, which is read a few times a second. */
#include <stdarg.h>

static FILE *mpris_out = NULL;              /* the helper's stdin */
static int mpris_started = 0;
static char mpris_cmd_path[PATH_MAX] = "";  /* the file the helper writes commands to */
static int64_t mpris_poll_at = 0;

static void ui_mpris_put(const char *fmt, ...)
{
    va_list ap;

    if (!mpris_out)
        return;
    va_start(ap, fmt);
    if (vfprintf(mpris_out, fmt, ap) < 0 || fflush(mpris_out) != 0) {
        fclose(mpris_out);                  /* the helper is gone */
        mpris_out = NULL;
    }
    va_end(ap);
}

static void ui_mpris_start(void)
{
    const char *home = getenv("HOME");
    char dir[PATH_MAX - 16];
    int fds[2], i;
    pid_t pid;

    if (!home)
        return;
    snprintf(dir, sizeof(dir), "%s/.cache", home);
    mkdir(dir, 0755);
    snprintf(dir, sizeof(dir), "%s/.cache/ffplay-custom", home);
    mkdir(dir, 0755);
    snprintf(mpris_cmd_path, sizeof(mpris_cmd_path), "%s/mpris.cmd", dir);
    unlink(mpris_cmd_path);
    if (pipe(fds) != 0)
        return;
    pid = fork();
    if (pid < 0) {
        close(fds[0]);
        close(fds[1]);
        return;
    }
    if (pid == 0) {                         /* the helper: stdin is our pipe, everything else is closed */
        dup2(fds[0], 0);
        for (i = 3; i < 256; i++)
            close(i);
        execlp("ffplay-mpris", "ffplay-mpris", mpris_cmd_path, (char *)NULL);
        _exit(127);
    }
    close(fds[0]);
    signal(SIGPIPE, SIG_IGN);
    mpris_out = fdopen(fds[1], "w");
}

static void ui_mpris_clean(char *s)
{
    for (; *s; s++)
        if (*s == '\t' || *s == '\n' || *s == '\r')
            *s = ' ';
}

/* Where the playing position is, in seconds from the start of the file */
static double ui_mpris_pos(VideoState *is)
{
    double c = get_master_clock(is);

    if (isnan(c))
        return 0;
    if (is->ic && is->ic->start_time != AV_NOPTS_VALUE)
        c -= is->ic->start_time / (double)AV_TIME_BASE;
    return FFMAX(c, 0.0);
}

static void ui_mpris_seek_to(VideoState *is, double secs)
{
    int64_t ts;

    if (!is || !is->ic || is->ic->duration <= 0 || is->seek_req)
        return;
    secs = av_clipd(secs, 0.0, FFMAX(is->ic->duration / (double)AV_TIME_BASE - 0.5, 0.0));
    ts = (int64_t)(secs * AV_TIME_BASE);
    if (is->ic->start_time != AV_NOPTS_VALUE)
        ts += is->ic->start_time;
    stream_seek(is, ts, 0, 0);
}

/* Tell the helper what is playing: title, artist, album, length and the cover art (saved as a file) */
static void ui_mpris_meta(VideoState *is, int track)
{
    static int art_n = 0;
    char title[300] = "", artist[200] = "", album[200] = "", art[PATH_MAX + 16] = "", file[PATH_MAX], *dot;
    const char *home = getenv("HOME"), *base;
    AVDictionaryEntry *e;
    unsigned i;
    int64_t dur_us = 0;

    if (is->ic) {
        if ((e = av_dict_get(is->ic->metadata, "title", NULL, 0)))
            snprintf(title, sizeof(title), "%s", e->value);
        if ((e = av_dict_get(is->ic->metadata, "artist", NULL, 0)))
            snprintf(artist, sizeof(artist), "%s", e->value);
        if ((e = av_dict_get(is->ic->metadata, "album", NULL, 0)))
            snprintf(album, sizeof(album), "%s", e->value);
        if (is->ic->duration > 0)
            dur_us = is->ic->duration;
    }
    if (!title[0]) {                        /* no title tag: the file name without its ending */
        base = strrchr(is->filename, '/');
        snprintf(title, sizeof(title), "%s", base ? base + 1 : is->filename);
        dot = strrchr(title, '.');
        if (dot && dot != title)
            *dot = 0;
    }
    if (home && is->ic) {
        for (i = 0; i < is->ic->nb_streams; i++) {
            AVStream *st = is->ic->streams[i];

            if ((st->disposition & AV_DISPOSITION_ATTACHED_PIC) && st->attached_pic.size > 0) {
                FILE *f;

                snprintf(file, sizeof(file), "%s/.cache/ffplay-custom/cover-%d.%s", home, art_n++ % 4,
                         st->codecpar->codec_id == AV_CODEC_ID_PNG ? "png" : "jpg");
                f = fopen(file, "wb");
                if (f) {
                    fwrite(st->attached_pic.data, 1, st->attached_pic.size, f);
                    fclose(f);
                    snprintf(art, sizeof(art), "file://%s", file);
                }
                break;
            }
        }
    }
    ui_mpris_clean(title);
    ui_mpris_clean(artist);
    ui_mpris_clean(album);
    ui_mpris_put("meta\t%s\t%s\t%s\t%lld\t%s\t%d\n", title, artist, album, (long long)dur_us, art, track);
}

/* Play from the idle screen: the queue from the top, or on after a sleep stop */
static void ui_idle_play(void)
{
    if (q_count > 0)
        q_forced = ui_idle_first();
}

static void ui_mpris_command(VideoState *is, const char *line)
{
    long long n;
    double f;

    if (!strcmp(line, "playpause")) {
        if (is)
            toggle_pause(is);
        else
            ui_idle_play();
    } else if (!strcmp(line, "play")) {
        if (!is)
            ui_idle_play();
        else if (is->paused)
            toggle_pause(is);
    } else if (!strcmp(line, "pause")) {
        if (is && !is->paused)
            toggle_pause(is);
    } else if (!strcmp(line, "stop")) {
        if (is) {
            q_hold = 1;                     /* back to the idle screen; play carries on with the next item */
            ui_end_current(is);
        }
    } else if (!strcmp(line, "next")) {
        q_step = 1;
        if (is)
            ui_end_current(is);
        else if (q_count > 0)
            q_forced = av_clip(q_pos + 1, 0, q_count - 1);
    } else if (!strcmp(line, "prev")) {
        if (is && ui_mpris_pos(is) > 3.0) {
            ui_mpris_seek_to(is, 0.0);      /* a few seconds in: back to the start of this item first */
        } else {
            q_step = -1;
            if (is)
                ui_end_current(is);
            else if (q_count > 0)
                q_forced = av_clip(q_pos - 1, 0, q_count - 1);
        }
    } else if (sscanf(line, "seek %lld", &n) == 1) {
        if (is)
            ui_mpris_seek_to(is, ui_mpris_pos(is) + n / 1e6);
    } else if (sscanf(line, "setpos %lld", &n) == 1) {
        if (is)
            ui_mpris_seek_to(is, n / 1e6);
    } else if (sscanf(line, "vol %lf", &f) == 1) {
        if (is) {
            is->audio_volume = av_clip((int)(f * SDL_MIX_MAXVOLUME + 0.5), 0, SDL_MIX_MAXVOLUME);
            is->muted = 0;
        }
    } else if (sscanf(line, "shuffle %lld", &n) == 1) {
        queue_set_shuffle(n != 0);
    } else if (!strcmp(line, "raise")) {
        SDL_RaiseWindow(cur_tab->window);
    } else if (!strcmp(line, "quit")) {
        do_exit(is);
    }
}

/* Read what the helper has been asked to do since the last look */
static void ui_mpris_commands(VideoState *is)
{
    char work[PATH_MAX + 8], line[256];
    FILE *f;

    snprintf(work, sizeof(work), "%s.work", mpris_cmd_path);
    if (rename(mpris_cmd_path, work) != 0)
        return;                             /* nothing was asked */
    f = fopen(work, "r");
    if (!f)
        return;
    while (fgets(line, sizeof(line), f)) {
        line[strcspn(line, "\r\n")] = 0;
        if (line[0])
            ui_mpris_command(is, line);
    }
    fclose(f);
    unlink(work);
}

/* On every turn of the loop: start the helper once, pass on its commands, tell it what changed.
   is = the stream playing now, or NULL on the idle screen. */
static void ui_mpris_tick(VideoState *is)
{
    static unsigned last_id = 0;
    static char last_status[12] = "";
    static int last_shuffle = -1, last_vol = -1, last_can = -1, track = 0;
    static int64_t next_pos = 0;
    const char *status;
    int64_t now = av_gettime_relative();
    int vol, can;

    if (!mpris_started) {
        mpris_started = 1;
        ui_mpris_start();
    }
    if (!mpris_out)
        return;
    if (now >= mpris_poll_at) {
        mpris_poll_at = now + 150000;
        ui_mpris_commands(is);
        if (!mpris_out)
            return;
    }
    if (is && !is->audio_st && !is->video_st)
        return;                             /* still opening: keep saying what it said */
    if ((is ? is->stream_id : 0) != last_id) {         /* a different stream (not just the same address again) */
        last_id = is ? is->stream_id : 0;
        last_status[0] = 0;
        next_pos = 0;
        if (is)
            ui_mpris_meta(is, ++track);
    }
    if (is && now >= next_pos) {
        next_pos = now + 1000000;
        ui_mpris_put("pos\t%lld\n", (long long)(ui_mpris_pos(is) * 1e6));
    }
    status = !is ? "Stopped" : is->paused ? "Paused" : "Playing";
    if (strcmp(status, last_status)) {
        snprintf(last_status, sizeof(last_status), "%s", status);
        ui_mpris_put("status\t%s\n", status);
    }
    vol = is ? is->audio_volume : -1;
    if (vol != last_vol) {
        last_vol = vol;
        if (vol >= 0)
            ui_mpris_put("vol\t%.3f\n", vol / (double)SDL_MIX_MAXVOLUME);
    }
    if (q_shuffle != last_shuffle) {
        last_shuffle = q_shuffle;
        ui_mpris_put("shuffle\t%d\n", q_shuffle ? 1 : 0);
    }
    can = q_count > 0;
    if (can != last_can) {
        last_can = can;
        ui_mpris_put("can\t%d\t%d\n", can, can);
    }
}

/* A pause opens the queue view over a video that is part of a queue; playing again closes it. The last picture of the
   last video stays on screen, paused, when the queue ends and the player does not quit. */
static void ui_pause_tick(VideoState *is)
{
    static int seen = 0;
    static int64_t unpaused_at = 0;
    int vid = is->video_st && !(is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC);
    int64_t now = av_gettime_relative();

    ui_cov_warm();                              /* v60 */
    if (ui_tile_fs_pending) {
        if (ui_vflow)
            ui_tile_fs_pending = 0;                         /* L was pressed again: no full screen */
        else if (ui_vflow_p < 0.02) {
            ui_tile_fs_pending = 0;
            if (!is_full_screen)
                toggle_full_screen(is);
        }
    }
    if (is->ui_hold) {
        if (!is->ui_held) {
            if (!is->paused)
                toggle_pause(is);
            is->ui_held = 1;
            is->force_refresh = 1;
        } else if (is->ui_held == 1 && !is->paused) {      /* play was pressed on the last picture: from the start */
            is->ui_held = 2;
            is->ui_hold = 0;
            stream_seek(is, is->ic->start_time != AV_NOPTS_VALUE ? is->ic->start_time : 0, 0, 0);
        }
    } else if (is->ui_held == 2 && !is->seek_req && !is->eof) {
        is->ui_held = 0;
    }
    if (is->paused && !seen) {
        seen = 1;
        if (vid && q_count >= 2 && q_pos >= 0 && !ui_vflow) {   /* v60: only when there is a queue: one item that is paused stays as it is */
            ui_vflow_set(is, 1);
            ui_sf_mode = 1;                     /* v60: the Stripfilm view, not the tiles of all */
            ui_vflow_auto = 1;
        }
    } else if (!is->paused && !is->step) {
        if (seen && !unpaused_at)
            unpaused_at = now;
        if (seen && now - unpaused_at > 60000) {          /* playing for a moment (a seek while paused flickers) */
            seen = 0;
            unpaused_at = 0;
            if (ui_vflow_auto) {
                ui_vflow_auto = 0;
                ui_vflow_set(is, 0);
            }
        }
    } else {
        unpaused_at = 0;
    }
}

/* A tick or a refresh that takes long is named in the terminal, so a stutter can be traced to what caused it */
#define UI_TIMED(call) do { \
        int64_t t_ = av_gettime_relative(); \
        call; \
        t_ = av_gettime_relative() - t_; \
        if (t_ > 150000) \
            av_log(NULL, AV_LOG_WARNING, "ffplay-custom: slow: %s took %d ms\n", #call, (int)(t_ / 1000)); \
    } while (0)

/* ================================================================================================================================
   v54: playlists. A playlist is a plain .m3u file in ~/.config/ffplay-custom/playlists/ (one path per line), so other players can read
   it and it can be edited by hand. "Add to playlist" (file picker, queue menu, tile menu) opens the small chooser below: the playlists
   that exist, and "New playlist..." which asks for a name. A folder that is added brings every song and video inside it (and inside
   its folders), in name order. A file that is already in a playlist is not added twice.
   ================================================================================================================================ */
#define PL_NAME  96
#define PL_MAX   64
#define PL_FILES 5000

/*PLSTART*/
static int pl_dir(char *out, size_t size)       /* the folder of the playlists; made if it is not there yet */
{
    const char *home = getenv("HOME");
    char p[PATH_MAX];

    if (!home || !home[0])
        return 0;
    snprintf(p, sizeof(p), "%.4000s/.config", home);
    mkdir(p, 0755);
    snprintf(p, sizeof(p), "%.4000s/.config/ffplay-custom", home);
    mkdir(p, 0755);
    snprintf(out, size, "%.4000s/.config/ffplay-custom/playlists", home);
    mkdir(out, 0755);
    return 1;
}

static int pl_file(const char *name, char *out, size_t size)
{
    char dir[PATH_MAX];

    if (!pl_dir(dir, sizeof(dir)))
        return 0;
    snprintf(out, size, "%.4000s/%.200s.m3u", dir, name);
    return 1;
}

static void pl_clean(char *name)                /* in place: something that is safe as a file name, at most 80 bytes */
{
    char *s, *d = name;
    size_t n;

    for (s = name; *s; s++) {
        unsigned char c = *s;

        *d++ = (c < 32 || c == 127 || c == '/' || c == '\\') ? '_' : (char)c;
    }
    *d = 0;
    s = name;
    while (*s == ' ' || *s == '.')
        s++;
    if (s != name)
        memmove(name, s, strlen(s) + 1);
    n = strlen(name);
    if (n > 80) {
        n = 80;
        while (n && ((unsigned char)name[n] & 0xC0) == 0x80)
            n--;
        name[n] = 0;
    }
    while (n && name[n - 1] == ' ')
        name[--n] = 0;
}

static char pl_names[PL_MAX][PL_NAME];          /* the playlists that exist, A to Z (made by pl_list) */
static int pl_n = 0;

static int pl_name_cmp(const void *a, const void *b)
{
    return av_strcasecmp((const char *)a, (const char *)b);
}

static void pl_list(void)
{
    char dir[PATH_MAX];
    DIR *d;
    struct dirent *de;

    pl_n = 0;
    if (!pl_dir(dir, sizeof(dir)) || !(d = opendir(dir)))
        return;
    while ((de = readdir(d)) && pl_n < PL_MAX) {
        size_t n = strlen(de->d_name);

        if (de->d_name[0] == '.' || n < 5 || n - 4 >= PL_NAME || av_strcasecmp(de->d_name + n - 4, ".m3u"))
            continue;
        snprintf(pl_names[pl_n], PL_NAME, "%.*s", (int)(n - 4), de->d_name);
        pl_n++;
    }
    closedir(d);
    if (pl_n > 1)
        qsort(pl_names, pl_n, PL_NAME, pl_name_cmp);
}

static void pl_free(char **v, int n)
{
    int i;

    for (i = 0; i < n; i++)
        free(v[i]);
    free(v);
}

static int pl_push(char ***v, int *n, int *cap, const char *path)
{
    if (*n >= *cap) {
        int nc = *cap ? *cap * 2 : 64;
        char **t = realloc(*v, nc * sizeof(**v));

        if (!t)
            return 0;
        *v = t;
        *cap = nc;
    }
    if (!((*v)[*n] = strdup(path)))
        return 0;
    (*n)++;
    return 1;
}

/* The paths of a playlist, in order (relative lines are taken from the playlists' own folder). Returns how many; free with pl_free. */
static int pl_load(const char *name, char ***out)
{
    char file[PATH_MAX + 128], dir[PATH_MAX], line[PATH_MAX + 8], full[PATH_MAX * 2 + 16];
    char **v = NULL;
    int n = 0, cap = 0;
    FILE *f;

    *out = NULL;
    if (!pl_file(name, file, sizeof(file)) || !pl_dir(dir, sizeof(dir)) || !(f = fopen(file, "r")))
        return 0;
    while (n < 20000 && fgets(line, sizeof(line), f)) {
        line[strcspn(line, "\r\n")] = 0;
        if (!line[0] || line[0] == '#')
            continue;
        if (line[0] == '/')
            snprintf(full, sizeof(full), "%s", line);
        else
            snprintf(full, sizeof(full), "%s/%s", dir, line);
        if (!pl_push(&v, &n, &cap, full))
            break;
    }
    fclose(f);
    *out = v;
    return n;
}

static int pl_create(const char *name)          /* 1 if the playlist is there afterwards */
{
    char file[PATH_MAX + 128];
    struct stat st;
    FILE *f;

    if (!name[0] || !pl_file(name, file, sizeof(file)))
        return 0;
    if (stat(file, &st) == 0)
        return 1;
    if (!(f = fopen(file, "w")))
        return 0;
    fputs("#EXTM3U\n", f);
    fclose(f);
    return 1;
}

static int pl_delete(const char *name)
{
    char file[PATH_MAX + 128];

    return pl_file(name, file, sizeof(file)) && unlink(file) == 0;
}

static int pl_exists(const char *name)
{
    char file[PATH_MAX + 128];
    struct stat st;

    return pl_file(name, file, sizeof(file)) && stat(file, &st) == 0;
}

static int pl_rename(const char *from, const char *to)
{
    char a[PATH_MAX + 128], b[PATH_MAX + 128];

    return pl_file(from, a, sizeof(a)) && pl_file(to, b, sizeof(b)) && rename(a, b) == 0;
}

/* A file, or every song and video inside a folder and the folders in it (name order), added to the list v */
static void pl_collect(const char *path, char ***v, int *n, int *cap, int depth)
{
    struct stat st;
    DIR *d;
    struct dirent *de;
    char **names = NULL, full[PATH_MAX + 300];
    int nn = 0, nc = 0, i;

    if (*n >= PL_FILES || stat(path, &st) != 0)
        return;
    if (!S_ISDIR(st.st_mode)) {
        if (S_ISREG(st.st_mode))
            pl_push(v, n, cap, path);
        return;
    }
    if (depth > 4 || !(d = opendir(path)))
        return;
    while ((de = readdir(d))) {
        if (de->d_name[0] == '.')
            continue;
        if (nn >= nc) {
            char **t = realloc(names, (nc ? nc * 2 : 64) * sizeof(*names));

            if (!t)
                break;
            names = t;
            nc = nc ? nc * 2 : 64;
        }
        if ((names[nn] = strdup(de->d_name)))
            nn++;
    }
    closedir(d);
    if (nn > 1)
        qsort(names, nn, sizeof(*names), name_cmp);
    for (i = 0; i < nn; i++) {
        struct stat s2;

        snprintf(full, sizeof(full), "%s%s%s", path, !strcmp(path, "/") ? "" : "/", names[i]);
        if (*n < PL_FILES && stat(full, &s2) == 0) {
            if (S_ISDIR(s2.st_mode))
                pl_collect(full, v, n, cap, depth + 1);
            else if (S_ISREG(s2.st_mode) && is_media_file(names[i]))
                pl_push(v, n, cap, full);
        }
        free(names[i]);
    }
    free(names);
}

/* Append what is not in the playlist yet. Returns how many were added. */
static int pl_add_files(const char *name, char **files, int nf)
{
    char file[PATH_MAX + 128], **have = NULL;
    int nh, i, j, added = 0;
    FILE *f;

    if (!pl_file(name, file, sizeof(file)))
        return 0;
    nh = pl_load(name, &have);
    if (!(f = fopen(file, "a"))) {
        pl_free(have, nh);
        return 0;
    }
    for (i = 0; i < nf; i++) {
        int dup = 0;

        for (j = 0; j < nh && !dup; j++)
            dup = !strcmp(have[j], files[i]);
        for (j = 0; j < i && !dup; j++)
            dup = !strcmp(files[j], files[i]);
        if (dup)
            continue;
        fprintf(f, "%s\n", files[i]);
        added++;
    }
    fclose(f);
    pl_free(have, nh);
    return added;
}

/* Take the first line that is this path out of the playlist */
static int pl_remove_path(const char *name, const char *path)
{
    char file[PATH_MAX + 128], **v = NULL;
    int n, i, done = 0;
    FILE *f;

    if (!pl_file(name, file, sizeof(file)))
        return 0;
    n = pl_load(name, &v);
    if (!(f = fopen(file, "w"))) {
        pl_free(v, n);
        return 0;
    }
    fputs("#EXTM3U\n", f);
    for (i = 0; i < n; i++) {
        if (!done && !strcmp(v[i], path)) {
            done = 1;
            continue;
        }
        fprintf(f, "%s\n", v[i]);
    }
    fclose(f);
    pl_free(v, n);
    return done;
}
/*PLEND*/

static void ui_pk_pl_changed(const char *name);         /* defined with the picker: its list and its tree follow what changed */
static void ui_pk_pl_renamed(const char *from, const char *to);

/* ----- the chooser ----- */
#define UI_APL_ROW 38
#define UI_APL_VIS 8
static int ui_apl_x = 0, ui_apl_y = 0, ui_apl_hot = -1, ui_apl_naming = 0, ui_apl_sc = 0, ui_apl_w = 260;
static char **ui_apl_paths = NULL;                      /* what is going to be added */
static int ui_apl_np = 0, ui_apl_cap = 0, ui_apl_nn = 0;
static char ui_apl_text[PL_NAME + 8];
static char ui_apl_ren[PL_NAME];                        /* not empty: the playlist with this name is being renamed */
static char ui_apl_names[PL_MAX][PL_NAME];
static char ui_apl_toast[260];
static int64_t ui_apl_toast_until = 0;

static void ui_apl_say(const char *fmt, ...)            /* a short message at the bottom of the window */
{
    va_list ap;

    va_start(ap, fmt);
    vsnprintf(ui_apl_toast, sizeof(ui_apl_toast), fmt, ap);
    va_end(ap);
    ui_apl_toast_until = av_gettime_relative() + 2600000;
}

static void ui_apl_clear(void)
{
    pl_free(ui_apl_paths, ui_apl_np);
    ui_apl_paths = NULL;
    ui_apl_np = ui_apl_cap = 0;
}

static void ui_apl_begin(void)                          /* then ui_apl_add_path for everything, then ui_apl_show */
{
    ui_apl_clear();
    ui_apl_ren[0] = 0;
}

static void ui_apl_add_path(const char *path)
{
    pl_push(&ui_apl_paths, &ui_apl_np, &ui_apl_cap, path);
}

static void ui_apl_show(int x, int y)                   /* with nothing to add it is "New playlist" straight away */
{
    int i;

    pl_list();
    memcpy(ui_apl_names, pl_names, sizeof(ui_apl_names));
    ui_apl_nn = pl_n;
    ui_apl_w = ui_text_width("New playlist...", 18);
    for (i = 0; i < ui_apl_nn; i++)
        ui_apl_w = FFMAX(ui_apl_w, ui_text_width(ui_apl_names[i], 18));
    ui_apl_w = av_clip(ui_apl_w + 92, 240, 440);
    ui_apl_x = x;
    ui_apl_y = y;
    ui_apl_hot = -1;
    ui_apl_sc = 0;
    ui_apl_naming = ui_apl_np == 0;
    ui_apl_text[0] = 0;
    ui_apl_open = 1;
    SDL_StartTextInput();
    ui_wake();
}

static void ui_apl_rename(const char *name, int x, int y)       /* the name box, with the old name in it */
{
    ui_apl_begin();
    ui_apl_show(x, y);
    snprintf(ui_apl_ren, sizeof(ui_apl_ren), "%.95s", name);
    snprintf(ui_apl_text, sizeof(ui_apl_text), "%.95s", name);
}

static void ui_apl_for_path(const char *path, int x, int y)
{
    ui_apl_begin();
    ui_apl_add_path(path);
    ui_apl_show(x, y);
}

static void ui_apl_close(void)
{
    ui_apl_open = 0;
    ui_apl_naming = 0;
    ui_apl_hot = -1;
    ui_apl_ren[0] = 0;
    ui_apl_clear();
}

static int ui_apl_busy(void)
{
    return ui_apl_open || av_gettime_relative() < ui_apl_toast_until;
}

static int ui_apl_rows(void)                            /* rows on show: "New playlist..." and the playlists, at most UI_APL_VIS */
{
    return FFMIN(ui_apl_nn + 1, UI_APL_VIS);
}

static SDL_Rect ui_apl_rect(void)
{
    SDL_Rect r;
    int ww, wh;

    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    r.w = ui_apl_naming ? 330 : ui_apl_w;
    r.h = ui_apl_naming ? 34 + UI_APL_ROW + 16 : 34 + ui_apl_rows() * UI_APL_ROW + 12;
    r.x = av_clip(ui_apl_x, 8, FFMAX(ww - r.w - 8, 8));
    r.y = av_clip(ui_apl_y, 8, FFMAX(wh - r.h - 8, 8));
    return r;
}

static int ui_apl_hit(const SDL_Rect *r, int x, int y)  /* the row under the mouse (0 = New playlist..., 1.. = playlists), or -1 */
{
    int row;

    if (ui_apl_naming || x < r->x || x >= r->x + r->w || y < r->y + 34 || y >= r->y + 34 + ui_apl_rows() * UI_APL_ROW)
        return -1;
    row = (y - r->y - 34) / UI_APL_ROW + ui_apl_sc;
    return row <= ui_apl_nn ? row : -1;
}

/* Add what was chosen to the playlist called raw (made if needed) */
static void ui_apl_commit(const char *raw)
{
    char name[PL_NAME + 8], **list = NULL;
    int n = 0, cap = 0, i, added = 0, np = ui_apl_np;

    snprintf(name, sizeof(name), "%.*s", PL_NAME - 1, raw);
    pl_clean(name);
    if (!name[0])
        return;                                         /* nothing typed: the box stays */
    if (ui_apl_ren[0]) {                                /* a rename */
        char old[PL_NAME];

        snprintf(old, sizeof(old), "%s", ui_apl_ren);
        if (!strcmp(old, name)) {
            ui_apl_close();                             /* the same name: nothing to do */
        } else if (av_strcasecmp(old, name) && pl_exists(name)) {
            ui_apl_say("There is already a playlist called \"%.60s\"", name);      /* the box stays, so another name can be typed */
        } else if (pl_rename(old, name)) {
            ui_apl_say("Renamed to \"%.60s\"", name);
            ui_apl_close();
            ui_pk_pl_renamed(old, name);
        } else {
            ui_apl_say("Could not rename \"%.60s\"", old);
            ui_apl_close();
        }
        return;
    }
    if (!pl_create(name)) {
        ui_apl_say("Could not make the playlist \"%.60s\"", name);
        ui_apl_close();
        return;
    }
    for (i = 0; i < ui_apl_np; i++)
        pl_collect(ui_apl_paths[i], &list, &n, &cap, 0);
    if (n)
        added = pl_add_files(name, list, n);
    pl_free(list, n);
    if (!np)
        ui_apl_say("Made the playlist \"%.60s\"", name);
    else if (added > 1)
        ui_apl_say("Added %d items to \"%.60s\"", added, name);
    else if (added == 1)
        ui_apl_say("Added to \"%.60s\"", name);
    else
        ui_apl_say(n ? "Already in \"%.60s\"" : "Nothing to add to \"%.60s\"", name);
    ui_apl_close();
    ui_pk_pl_changed(name);
}

static void ui_apl_pick(int row)
{
    if (row == 0) {
        ui_apl_naming = 1;                              /* "New playlist...": a name is typed */
        ui_apl_text[0] = 0;
    } else if (row >= 1 && row <= ui_apl_nn) {
        char name[PL_NAME];

        snprintf(name, sizeof(name), "%s", ui_apl_names[row - 1]);
        ui_apl_commit(name);
    }
}

static int ui_apl_event(VideoState *is, SDL_Event *ev)
{
    SDL_Rect r;
    int hit;

    if (!ui_apl_open)
        return 0;
    switch (ev->type) {
    case SDL_MOUSEMOTION:
        r = ui_apl_rect();
        ui_apl_hot = ui_apl_hit(&r, ev->motion.x, ev->motion.y);
        break;
    case SDL_MOUSEBUTTONDOWN:
        r = ui_apl_rect();
        hit = ui_apl_hit(&r, ev->button.x, ev->button.y);
        if (ev->button.button == SDL_BUTTON_LEFT && hit >= 0)
            ui_apl_pick(hit);
        else if (ev->button.x < r.x || ev->button.x >= r.x + r.w || ev->button.y < r.y || ev->button.y >= r.y + r.h ||
                 ev->button.button != SDL_BUTTON_LEFT)
            ui_apl_close();                             /* a click anywhere else (or a right click) closes it */
        break;
    case SDL_MOUSEWHEEL:
        if (!ui_apl_naming && ui_apl_nn + 1 > UI_APL_VIS) {
            float dy = ev->wheel.preciseY;

            if (ev->wheel.direction == SDL_MOUSEWHEEL_FLIPPED)
                dy = -dy;
            ui_apl_sc = av_clip(ui_apl_sc + (dy < 0 ? 1 : dy > 0 ? -1 : 0), 0, ui_apl_nn + 1 - UI_APL_VIS);
        }
        break;
    case SDL_MOUSEBUTTONUP:
    case SDL_KEYUP:
    case SDL_TEXTEDITING:
    case SDL_FINGERDOWN:
    case SDL_FINGERUP:
    case SDL_FINGERMOTION:
        break;
    case SDL_TEXTINPUT:
        if (ui_apl_naming && (unsigned char)ev->text.text[0] >= 32 && strlen(ui_apl_text) + strlen(ev->text.text) < PL_NAME - 4)
            strcat(ui_apl_text, ev->text.text);
        break;
    case SDL_KEYDOWN: {
        SDL_Keycode k = ev->key.keysym.sym;

        if (k == SDLK_ESCAPE) {
            if (ui_apl_naming && ui_apl_np > 0)
                ui_apl_naming = 0;                      /* back to the list */
            else
                ui_apl_close();
        } else if (ui_apl_naming) {
            if (k == SDLK_RETURN || k == SDLK_KP_ENTER) {
                ui_apl_commit(ui_apl_text);
            } else if (k == SDLK_BACKSPACE) {
                size_t n = strlen(ui_apl_text);

                while (n && ((unsigned char)ui_apl_text[n - 1] & 0xC0) == 0x80)
                    n--;
                if (n)
                    n--;
                ui_apl_text[n] = 0;
            }
        } else if (k == SDLK_DOWN || k == SDLK_UP) {
            int cur = ui_apl_hot < 0 ? (k == SDLK_DOWN ? -1 : ui_apl_nn + 1) : ui_apl_hot;

            ui_apl_hot = av_clip(cur + (k == SDLK_DOWN ? 1 : -1), 0, ui_apl_nn);
            if (ui_apl_hot < ui_apl_sc)
                ui_apl_sc = ui_apl_hot;
            else if (ui_apl_hot >= ui_apl_sc + UI_APL_VIS)
                ui_apl_sc = ui_apl_hot - UI_APL_VIS + 1;
        } else if ((k == SDLK_RETURN || k == SDLK_KP_ENTER) && ui_apl_hot >= 0) {
            ui_apl_pick(ui_apl_hot);
        }
        break;
    }
    default:
        return 0;                                       /* window events and the like carry on as usual */
    }
    ui_wake();
    if (is)
        is->force_refresh = 1;
    return 1;
}

static void ui_apl_draw(void)
{
    SDL_Rect r;
    int i, ww, wh, ar = av_clip(cfg_bar_r + 40, 0, 255), ag = av_clip(cfg_bar_g + 40, 0, 255), ab = av_clip(cfg_bar_b + 40, 0, 255);
    int64_t now = av_gettime_relative();

    if (ui_apl_open) {
        r = ui_apl_rect();
        ui_glass(&r, 18);
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        ui_label(r.x + 24, r.y + 18, ui_apl_ren[0] ? "Rename playlist" : ui_apl_naming ? "New playlist" : "Add to playlist", 13, 150, 150, 150, 255);
        if (ui_apl_naming) {                            /* the name, with a line under it (no box) */
            int fx = r.x + 24, fy = r.y + 34 + UI_APL_ROW / 2, fw = r.w - 48, tw;
            char t[PL_NAME + 8];

            snprintf(t, sizeof(t), "%s", ui_apl_text);
            while (t[0] && ui_text_width(t, 18) > fw - 8)
                memmove(t, t + 1, strlen(t));
            tw = t[0] ? ui_text_width(t, 18) : 0;
            if (t[0])
                ui_label(fx, fy, t, 18, 245, 245, 245, 255);
            else
                ui_label(fx, fy, "Name", 18, 150, 150, 150, 255);
            SDL_SetRenderDrawColor(renderer, ar, ag, ab, 200);
            SDL_RenderDrawLine(renderer, fx - 2, fy + 15, fx + fw, fy + 15);
            {
                SDL_Rect nb = { fx - 2, fy - 14, fw + 4, 30 };

                ui_ib_add(&nb);                 /* v90b: the name box */
            }
            if ((now / 500000) % 2 == 0) {
                SDL_SetRenderDrawColor(renderer, 245, 245, 245, 220);
                SDL_RenderDrawLine(renderer, fx + tw + 2, fy - 10, fx + tw + 2, fy + 10);
            }
        } else {
            for (i = 0; i < ui_apl_rows(); i++) {
                int row = i + ui_apl_sc, ry = r.y + 34 + i * UI_APL_ROW, hot = row == ui_apl_hot;
                char t[PL_NAME + 8];

                snprintf(t, sizeof(t), "%s", row == 0 ? "New playlist..." : ui_apl_names[row - 1]);
                ui_fit_text(t, 18, r.w - 92);
                ui_icon(row == 0 ? UI_IC_PLNEW : UI_IC_PLAYLIST, r.x + 30, ry + UI_APL_ROW / 2, 18, 240, 240, 240, hot ? 255 : 190);
                ui_label(r.x + 58, ry + UI_APL_ROW / 2, t, 18, 240, 240, 240, hot ? 255 : 210);
                if (hot) {
                    SDL_Rect dot = { r.x + 13, ry + UI_APL_ROW / 2 - 3, 6, 6 };

                    SDL_SetRenderDrawColor(renderer, ar, ag, ab, 235);
                    ui_pill(&dot);
                }
            }
            if (ui_apl_nn + 1 > UI_APL_VIS) {            /* more below or above */
                if (ui_apl_sc > 0)
                    ui_icon(UI_IC_TRI_D, r.x + r.w - 28, r.y + 18, 12, 150, 150, 150, 255);
                if (ui_apl_sc + UI_APL_VIS < ui_apl_nn + 1)
                    ui_icon(UI_IC_TRI_D, r.x + r.w - 28, r.y + r.h - 12, 12, 150, 150, 150, 255);
            }
        }
    }
    if (now < ui_apl_toast_until) {
        char t[sizeof(ui_apl_toast)];

        SDL_GetWindowSize(cur_tab->window, &ww, &wh);
        snprintf(t, sizeof(t), "%s", ui_apl_toast);
        ui_fit_text(t, 17, FFMAX(ww - 120, 80));
        r.w = ui_text_width(t, 17) + 56;
        r.h = 42;
        r.x = (ww - r.w) / 2;
        r.y = wh - r.h - 78;
        ui_glass(&r, 20);
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        ui_label_c(ww / 2, r.y + r.h / 2, t, 17, 245, 245, 245, 255);
    }
}

/* ================================================================================================================================
   v44: our own file picker. It is drawn like the Preferences panel (frosted glass over the blurred player) and sends what is chosen
   to the inbox, like the system dialog did. It needs no other program.
   v49: reworked. One top bar (back, forward, up, "Open Media", the path, Sort, list or grid, search, close), a folder tree on the left
   with drop downs, drives that are not mounted yet (click to mount), search just by typing (in this folder, below it, above it,
   elsewhere), a dynamic "Modified" column, item counts and sizes at the bottom, and buttons that follow what is selected.
   v52: Open Media is the one menu choice: files and folders are both shown. A folder has "Open folder" (go in) and "Play folder";
        a file has "Play file". Ctrl+click or Space ticks files, Ctrl+A ticks all, and "Play selected files" plays them in the order
        they were ticked. The tree no longer opens itself; the arrows in the picker are sharp. Sort stays across restarts.
     Mouse: a click selects a row, a double click opens it (a folder is entered, a file is played); Ctrl+click ticks a file; in Add
            to Queue a click on a file ticks it; the tree, the path and the arrows move around; the wheel scrolls; a click outside closes it.
            The back and forward buttons of a mouse go back and forward.
     Keys:  type to search, Up/Down/PageUp/PageDown/Home/End (and Left/Right in the grid), Enter (opens the row, or plays/adds what is ticked),
            Right enters a folder, Left or Backspace (with nothing typed) goes up, Alt+Left/Right back and forward, Alt+Up up, Space ticks,
            Ctrl+A ticks all (in the order chosen), Ctrl+1 list, Ctrl+2 grid, Ctrl+F search box, Ctrl+L type a path (Tab finishes a folder name), Ctrl+T thumbnails on or off, Tab shows all files, Ctrl+H shows hidden ones, F5 reads again,
            Esc clears the search, then closes the search box, then closes the picker.
   ================================================================================================================================ */
#ifndef DT_DIR                                  /* d_type values (Linux), for a C mode that hides the names */
#define DT_UNKNOWN 0
#define DT_DIR 4
#define DT_REG 8
#define DT_LNK 10
#endif
#define UI_PK_CLOCK24 0                         /* 1 = clock times like 17:05, 0 = like 5:05 pm */
#define UI_PK_ROW   34
#define UI_PK_TOP   56
#define UI_PK_FOOT  60
#define UI_PK_SIDE  224
#define UI_PK_SBOX  50
#define UI_PK_HDR   34
#define UI_PK_TILE_W 136
#define UI_PK_TILE_H 128
#define UI_PK_TROW  30
#define UI_PK_MAXX  700

typedef struct {
    char *name;
    char *where;                                /* the folder it is in; NULL = the open folder */
    int dir, sel, ord, count, sect;             /* ord: order in which a file was ticked (v52); count: items in a folder (-1 = not counted yet); sect: 0 here, 1 below, 2 above, 3 elsewhere */
    int64_t size;
    time_t mtime;
} UiPkEnt;

typedef struct {
    int kind, idx;                              /* kind 0 = ui_pk_e[idx], 1 = ui_pk_x[idx], 2 = the header of section idx */
    SDL_Rect r;                                 /* where it is in the list (the list's own coordinates, before scrolling) */
} UiPkRow;

typedef struct {
    char *name, *path, *dev;                    /* dev: the block device of a drive (NULL for a folder) */
    int depth, open, kids, grp, kind;           /* kids: -1 = not looked at yet; grp: 0 library, 1 devices, 2 recent, 3 playlists; kind: 0 folder, 1 drive not mounted, 2 heading, 3 the "New playlist" row, 4 a playlist (v54) */
    int ic;                                     /* v54: its icon */
} UiPkNode;

typedef struct {
    char dev[48], label[64], size[16], mnt[PATH_MAX];
    int ext;                                    /* v54: 1 = a drive that is plugged in (removable), 0 = built in */
} UiPkDev;

typedef struct {
    SDL_Rect p, top, side, list, sbox, sxb, crumbs, ok, extra, all, hid, back, fwd, upb, sortb, gridb, srchb, closeb, navb;
    int side_on, tog, title_on, sbox_on, sort_on, sfull;
} UiPkLay;

static UiPkEnt *ui_pk_e = NULL;                 /* what is in the open folder */
static int ui_pk_n = 0, ui_pk_cap = 0;
static UiPkEnt *ui_pk_x = NULL;                 /* search results from other folders (below, above, elsewhere) */
static int ui_pk_nx = 0, ui_pk_xcap = 0;
static UiPkRow *ui_pk_rw = NULL;                /* the rows of the list: headers and the entries that pass the search */
static int ui_pk_nrw = 0, ui_pk_crw = 0, ui_pk_content_h = 0, ui_pk_lay_key = -1, ui_pk_rows_ver = 0, ui_pk_cols = 1;
static char ui_pk_dir[PATH_MAX], ui_pk_last[PATH_MAX], ui_pk_filter[128];
static int ui_pk_mode = 0;                      /* v52: 0 = Open Media (files and folders), 2 = Add to Queue */
static int ui_pk_sel_seq = 0;                   /* counts the ticks, so selected files play in the order they were ticked */
static int ui_pk_cur = 0, ui_pk_touched = 0;    /* the row with the cursor; touched = the person has chosen it (not just the first row) */
static int ui_pk_all = 0, ui_pk_hidden = 0;     /* show all files, show hidden ones */
static int ui_pk_grid = 0, ui_pk_search_on = 0; /* v49: the grid view; the search box is showing */
static double ui_pk_st = 0.0;                   /* v90c: the search pill: 0 = only its button, 1 = grown over the path */
static int ui_pk_st_run = 0;                    /* v90c: 1 while it is growing or shrinking */
static int ui_pk_hrow = -1, ui_pk_hnode = -1, ui_pk_hbtn = -1;      /* under the mouse */
static double ui_pk_sc = 0.0;                   /* scrolled, in pixels */
static int ui_pk_sbdrag = 0, ui_pk_sbgrab = 0;  /* v90b: the scroll bar is being dragged (where in the thumb it was taken) */
static double ui_pk_goal = -1.0;                /* v48: where the wheel is taking the list (the list glides there); -1 = nowhere */
static double ui_pk_ssc = 0.0;                  /* the folder tree, scrolled */
static struct { SDL_Rect r; int upto; } ui_pk_crumb[24];
static int ui_pk_ncrumb = 0;
static int64_t ui_pk_click_t = 0, ui_pk_nav_t = 0;      /* nav_t: when a folder was last read (a click just after it is the second of a double click) */
static int ui_pk_click_row = -2;
static int ui_pk_sortk = 0, ui_pk_desc = 0;     /* sorted by 0 name, 1 modified, 2 size; desc = the other way round */
static char ui_pk_note[200];                    /* what was just done, shown in the foot for a moment */
static int64_t ui_pk_note_until = 0;
static int ui_pk_cm_open = 0;                   /* the menu of a row or of Sort (below) */
static int ui_pk_reveal = 0;
static int ui_pk_loc_on = 0, ui_pk_loc_fresh = 0;  /* fresh: the path shown has not been touched yet, so typing replaces it */                    /* v51: the path is being typed (Ctrl+L) */
static char ui_pk_loc[PATH_MAX];
static char ui_pk_pl[PL_NAME];                  /* v54: the playlist that is open instead of a folder ("" = a folder is open); ui_pk_dir stays the last folder */

static const char *ui_pk_loc_now(void)          /* where the picker is: a folder, or "playlist:Name" (history and reload use this) */
{
    static char b[PATH_MAX + PL_NAME + 16];

    if (ui_pk_pl[0]) {
        snprintf(b, sizeof(b), "playlist:%s", ui_pk_pl);
        return b;
    }
    return ui_pk_dir;
}

static void ui_pk_close(VideoState *is);

static int ui_pk_has_ext(const char *name)
{
    const char *dot = strrchr(name, '.');
    int kind, k;

    if (!dot || !dot[1])
        return 0;
    for (kind = 0; kind < 2; kind++)
        for (k = 0; ui_tv_ext[kind][k]; k++)
            if (!av_strcasecmp(dot + 1, ui_tv_ext[kind][k]))
                return 1;
    return 0;
}

/* ----- the "Modified" column, told the way Files tells it (v49): Just now, 3 minutes ago, 2 hours ago, Today at 12:17 pm, Yesterday at
   4:19 pm, Monday at 8:00 pm (2 to 6 days ago), 1 week ago (7 to 13 days), else Nov 12, 2026. A time in the future is shown as a date.
   Days are calendar days, not blocks of 24 hours. ----- */
static void ui_pk_when(time_t t, time_t now, char *out, size_t n)
{
    struct tm tm, tn, a, b;
    char clk[24];
    long age = (long)(now - t), dd;
    int h;

    localtime_r(&t, &tm);
    localtime_r(&now, &tn);
    a = tm;
    b = tn;
    a.tm_hour = b.tm_hour = 12;
    a.tm_min = b.tm_min = a.tm_sec = b.tm_sec = 0;
    a.tm_isdst = b.tm_isdst = -1;
    dd = (long)lround(difftime(mktime(&b), mktime(&a)) / 86400.0);
    h = tm.tm_hour % 12;
#if UI_PK_CLOCK24
    snprintf(clk, sizeof(clk), "%d:%02d", tm.tm_hour, tm.tm_min);
#else
    snprintf(clk, sizeof(clk), "%d:%02d %s", h ? h : 12, tm.tm_min, tm.tm_hour < 12 ? "am" : "pm");
#endif
    if (age < -60 || dd < 0 || dd >= 14) {
        strftime(out, n, "%b %-d, %Y", &tm);
    } else if (age < 60) {
        snprintf(out, n, "Just now");
    } else if (age < 3600) {
        snprintf(out, n, "%ld minute%s ago", age / 60, age / 60 == 1 ? "" : "s");
    } else if (age < 6 * 3600) {
        snprintf(out, n, "%ld hour%s ago", age / 3600, age / 3600 == 1 ? "" : "s");
    } else if (dd == 0) {
        snprintf(out, n, "Today at %s", clk);
    } else if (dd == 1) {
        snprintf(out, n, "Yesterday at %s", clk);
    } else if (dd < 7) {
        char wd[32];

        strftime(wd, sizeof(wd), "%A", &tm);
        snprintf(out, n, "%s at %s", wd, clk);
    } else {
        snprintf(out, n, "1 week ago");
    }
}

static void ui_pk_size_str(int64_t n, char *out, size_t size)
{
    double sz = (double)n;

    if (sz < 1000.0)
        snprintf(out, size, "%d bytes", (int)sz);
    else if (sz < 1e6)
        snprintf(out, size, "%.1f kB", sz / 1e3);
    else if (sz < 1e9)
        snprintf(out, size, "%.1f MB", sz / 1e6);
    else
        snprintf(out, size, "%.1f GB", sz / 1e9);
}

/* How many items a folder holds, counted by the same rules as the list (hidden ones and, unless All files is on, files that are not
   music or videos are left out). Folders are items too. */
static int ui_pk_count_dir(const char *dir)
{
    DIR *d = opendir(dir);
    struct dirent *de;
    char full[PATH_MAX + 300];
    int n = 0;

    if (!d)
        return 0;
    while ((de = readdir(d))) {
        int isdir, isreg;

        if (de->d_name[0] == '.' && (!de->d_name[1] || (de->d_name[1] == '.' && !de->d_name[2])))
            continue;
        if (de->d_name[0] == '.' && !ui_pk_hidden)
            continue;
        if (de->d_type == DT_DIR) {
            isdir = 1;
            isreg = 0;
        } else if (de->d_type == DT_REG) {
            isdir = 0;
            isreg = 1;
        } else {
            struct stat st;

            snprintf(full, sizeof(full), "%s/%s", dir, de->d_name);
            if (stat(full, &st) != 0)
                continue;
            isdir = S_ISDIR(st.st_mode);
            isreg = S_ISREG(st.st_mode);
        }
        if (!isdir && !isreg)
            continue;
        if (!isdir && !ui_pk_all && !ui_pk_has_ext(de->d_name))
            continue;
        n++;
    }
    closedir(d);
    return n;
}

static void ui_pk_path_of(const UiPkEnt *e, char *out, size_t size)
{
    const char *d = e->where ? e->where : ui_pk_dir;

    snprintf(out, size, "%s%s%s", d, !strcmp(d, "/") ? "" : "/", e->name);
}

static void ui_pk_free_ents(UiPkEnt *a, int n)
{
    int i;

    for (i = 0; i < n; i++) {
        free(a[i].name);
        free(a[i].where);
    }
}

static UiPkEnt *ui_pk_push(UiPkEnt **arr, int *n, int *cap)
{
    if (*n >= *cap) {
        int nc = *cap ? *cap * 2 : 256;
        UiPkEnt *ne = realloc(*arr, nc * sizeof(**arr));

        if (!ne)
            return NULL;
        *arr = ne;
        *cap = nc;
    }
    memset(&(*arr)[*n], 0, sizeof(**arr));
    return &(*arr)[(*n)++];
}

static UiPkEnt *ui_pk_ent(int row)
{
    UiPkRow *w;

    if (row < 0 || row >= ui_pk_nrw)
        return NULL;
    w = &ui_pk_rw[row];
    if (w->kind == 0 && w->idx >= 0 && w->idx < ui_pk_n)
        return &ui_pk_e[w->idx];
    if (w->kind == 1 && w->idx >= 0 && w->idx < ui_pk_nx)
        return &ui_pk_x[w->idx];
    return NULL;
}

static UiPkEnt *ui_pk_cur_ent(void)
{
    return ui_pk_ent(ui_pk_cur);
}

static int ui_pk_cmp(const void *a, const void *b)
{
    const UiPkEnt *x = a, *y = b;
    int c = 0;

    if (x->sect != y->sect)
        return x->sect - y->sect;
    if (x->dir != y->dir)
        return y->dir - x->dir;                 /* the folders first */
    if (ui_pk_sortk == 1 && x->mtime != y->mtime)
        c = x->mtime < y->mtime ? -1 : 1;
    else if (ui_pk_sortk == 2 && !x->dir && x->size != y->size)
        c = x->size < y->size ? -1 : 1;
    if (c)
        return ui_pk_desc ? -c : c;
    c = av_strcasecmp(x->name, y->name);
    if (!c)
        c = strcmp(x->where ? x->where : "", y->where ? y->where : "");
    return ui_pk_sortk == 0 && ui_pk_desc ? -c : c;
}

static int ui_pk_first_entry(void)
{
    int i;

    for (i = 0; i < ui_pk_nrw; i++)
        if (ui_pk_rw[i].kind != 2)
            return i;
    return 0;
}

static void ui_pk_row_add(int kind, int idx)
{
    if (ui_pk_nrw >= ui_pk_crw) {
        int nc = ui_pk_crw ? ui_pk_crw * 2 : 512;
        UiPkRow *nr = realloc(ui_pk_rw, nc * sizeof(*nr));

        if (!nr)
            return;
        ui_pk_rw = nr;
        ui_pk_crw = nc;
    }
    ui_pk_rw[ui_pk_nrw].kind = kind;
    ui_pk_rw[ui_pk_nrw].idx = idx;
    memset(&ui_pk_rw[ui_pk_nrw].r, 0, sizeof(SDL_Rect));
    ui_pk_nrw++;
}

static const char * const ui_pk_sect_name[4] = { "In this folder", "Below this folder", "Above this folder", "Elsewhere" };

/* The rows: what is typed picks the entries (anywhere in the name); while something is typed they come in sections. The cursor stays on
   the entry it was on, if that is still there. */
static void ui_pk_rebuild(void)
{
    char keep[PATH_MAX + 300];
    UiPkEnt *ce = ui_pk_touched ? ui_pk_cur_ent() : NULL;
    int keep_sect = -1, i, s, c[4] = { 0, 0, 0, 0 }, searching = ui_pk_filter[0] != 0;

    keep[0] = 0;
    if (ce) {
        ui_pk_path_of(ce, keep, sizeof(keep));
        keep_sect = ce->sect;
    }
    ui_pk_nrw = 0;
    for (i = 0; i < ui_pk_n; i++)
        if (!searching || av_stristr(ui_pk_e[i].name, ui_pk_filter))
            c[0]++;
    for (i = 0; i < ui_pk_nx; i++)
        if (ui_pk_x[i].sect >= 1 && ui_pk_x[i].sect <= 3)
            c[ui_pk_x[i].sect]++;
    for (s = 0; s < 4; s++) {
        if (searching && !c[s])
            continue;
        if (searching)
            ui_pk_row_add(2, s);
        if (s == 0) {
            for (i = 0; i < ui_pk_n; i++)
                if (!searching || av_stristr(ui_pk_e[i].name, ui_pk_filter))
                    ui_pk_row_add(0, i);
        } else {
            for (i = 0; i < ui_pk_nx; i++)
                if (ui_pk_x[i].sect == s)
                    ui_pk_row_add(1, i);
        }
    }
    ui_pk_rows_ver++;
    ui_pk_cur = ui_pk_first_entry();
    if (keep[0]) {
        for (i = 0; i < ui_pk_nrw; i++) {
            UiPkEnt *e = ui_pk_ent(i);
            char p[PATH_MAX + 300];

            if (!e || e->sect != keep_sect)
                continue;
            ui_pk_path_of(e, p, sizeof(p));
            if (!strcmp(p, keep)) {
                ui_pk_cur = i;
                return;
            }
        }
        ui_pk_touched = 0;
    }
}

/* Where every row goes: one under the other in the list view, in lines of tiles in the grid view */
static void ui_pk_relayout(const UiPkLay *L)
{
    int key = L->list.w * 4 + ui_pk_grid * 2 + 1, i, y, c = 0, cw = L->list.w;

    key = key * 7919 + ui_pk_rows_ver;
    key = key * 2 + 1;
    if (key == ui_pk_lay_key)
        return;
    ui_pk_lay_key = key;
    ui_pk_cols = 1;
    if (ui_pk_grid) {
        ui_pk_cols = FFMAX((L->list.w - 24) / UI_PK_TILE_W, 1);
        cw = (L->list.w - 24) / ui_pk_cols;
    }
    y = UI_PK_TOP + 6;                          /* v90c: the rows start under the header and scroll behind it */
    for (i = 0; i < ui_pk_nrw; i++) {
        UiPkRow *w = &ui_pk_rw[i];

        if (w->kind == 2) {
            if (ui_pk_grid && c > 0) {
                y += UI_PK_TILE_H;
                c = 0;
            }
            w->r.x = 0;
            w->r.y = y;
            w->r.w = L->list.w;
            w->r.h = UI_PK_HDR;
            y += UI_PK_HDR;
        } else if (ui_pk_grid) {
            w->r.x = 12 + c * cw;
            w->r.y = y;
            w->r.w = cw;
            w->r.h = UI_PK_TILE_H;
            if (++c >= ui_pk_cols) {
                c = 0;
                y += UI_PK_TILE_H;
            }
        } else {
            w->r.x = 0;
            w->r.y = y;
            w->r.w = L->list.w;
            w->r.h = UI_PK_ROW;
            y += UI_PK_ROW;
        }
    }
    if (ui_pk_grid && c > 0)
        y += UI_PK_TILE_H;
    ui_pk_content_h = y + 6;
}

/* The row at a point of the window (an entry or a header), or -1 */
static int ui_pk_row_at(const UiPkLay *L, int mx, int my)
{
    int cx = mx - L->list.x, cy = my - L->list.y + (int)ui_pk_sc, lo = 0, hi = ui_pk_nrw, j;

    if (mx < L->list.x || mx >= L->list.x + L->list.w || my < L->list.y + UI_PK_TOP || my >= L->list.y + L->list.h)
        return -1;                              /* v90c: the header's band holds the pills, not rows */
    while (lo < hi) {                           /* the first row that ends below the point */
        int mid = (lo + hi) / 2;

        if (ui_pk_rw[mid].r.y + ui_pk_rw[mid].r.h > cy)
            hi = mid;
        else
            lo = mid + 1;
    }
    for (j = lo; j < ui_pk_nrw && ui_pk_rw[j].r.y <= cy; j++)
        if (cx >= ui_pk_rw[j].r.x && cx < ui_pk_rw[j].r.x + ui_pk_rw[j].r.w && cy < ui_pk_rw[j].r.y + ui_pk_rw[j].r.h)
            return j;
    return -1;
}

static double ui_pk_maxsc(const UiPkLay *L)
{
    return FFMAX(0.0, (double)ui_pk_content_h - L->list.h);
}

static void ui_pk_clamp_scroll(const UiPkLay *L)
{
    ui_pk_sc = av_clipd(ui_pk_sc, 0.0, ui_pk_maxsc(L));
}

static void ui_pk_show_cursor(const UiPkLay *L)
{
    int top, bot;

    if (ui_pk_cur < 0 || ui_pk_cur >= ui_pk_nrw)
        return;
    top = ui_pk_rw[ui_pk_cur].r.y - 4 - UI_PK_TOP;      /* v90c: not under the header */
    bot = ui_pk_rw[ui_pk_cur].r.y + ui_pk_rw[ui_pk_cur].r.h + 4;
    if (top < ui_pk_sc)
        ui_pk_sc = top;
    else if (bot > ui_pk_sc + L->list.h)
        ui_pk_sc = bot - L->list.h;
    if (ui_pk_cur == ui_pk_first_entry())
        ui_pk_sc = 0.0;
}

/* The next entry up or down: in the grid the one in the line above or below that is nearest across. Headers are skipped. */
static int ui_pk_vstep(int from, int dir)
{
    int i = from + dir, best = -1, bestd = INT_MAX, liney = -1, cx;

    if (from < 0 || from >= ui_pk_nrw)
        return from;
    cx = ui_pk_rw[from].r.x + ui_pk_rw[from].r.w / 2;
    while (i >= 0 && i < ui_pk_nrw) {
        UiPkRow *w = &ui_pk_rw[i];

        if (w->r.y == ui_pk_rw[from].r.y && w->kind != 2) {
            i += dir;
            continue;
        }
        if (w->kind == 2) {
            if (best >= 0)
                break;
            i += dir;
            continue;
        }
        if (liney < 0)
            liney = w->r.y;
        if (w->r.y != liney)
            break;
        if (abs(w->r.x + w->r.w / 2 - cx) < bestd) {
            bestd = abs(w->r.x + w->r.w / 2 - cx);
            best = i;
        }
        i += dir;
    }
    return best >= 0 ? best : from;
}

static int ui_pk_hstep(int from, int dir)       /* the next entry along the line (grid view) */
{
    int i = from + dir;

    while (i >= 0 && i < ui_pk_nrw && ui_pk_rw[i].kind == 2)
        i += dir;
    return i >= 0 && i < ui_pk_nrw ? i : from;
}

/* Sort again (the order was changed): ticks travel with their entries, and the cursor stays on its entry */
static void ui_pk_resort(void)
{
    if (ui_pk_n > 1 && !ui_pk_pl[0])            /* v54: a playlist keeps its own order */
        qsort(ui_pk_e, ui_pk_n, sizeof(*ui_pk_e), ui_pk_cmp);
    if (ui_pk_nx > 1)
        qsort(ui_pk_x, ui_pk_nx, sizeof(*ui_pk_x), ui_pk_cmp);
    ui_pk_rebuild();
    ui_pk_goal = -1.0;
    if (ui_pk_touched)
        ui_pk_reveal = 1;
    else
        ui_pk_sc = 0.0;
}

/* ----- v51: thumbnails (grid view). A video shows a picture from about a tenth of the way in, a song shows its cover if it has one, and a
   folder shows a picture of something inside it (the first video, else the first song with a cover; one folder deeper if it has none).
   A thread does the decoding, one file at a time and only for the tiles that are in view, so scrolling never waits for it. What is made
   is kept in memory (a few hundred pictures) and is made again when the file or the folder changes. ----- */
#define UI_PK_TH_W   192
#define UI_PK_TH_H   108
#define UI_PK_TH_MAX 360
#define UI_PK_TQ     48

typedef struct { uint64_t key; int state, w, h; SDL_Texture *tex; int64_t born, used; } UiPkThumb;     /* state 1 asked, 2 ready, 3 nothing to show */
typedef struct { uint64_t key; int dir; char path[PATH_MAX]; } UiPkTReq;
typedef struct { uint64_t key; uint8_t *px; int w, h; } UiPkTRes;

static UiPkThumb ui_pk_th[UI_PK_TH_MAX];
static int ui_pk_nth = 0;
static UiPkTReq ui_pk_tq[UI_PK_TQ], ui_pk_want[UI_PK_TQ];
static int ui_pk_tqn = 0, ui_pk_nwant = 0;
static UiPkTRes ui_pk_tres[32];
static int ui_pk_tresn = 0, ui_pk_thread_on = 0, ui_pk_th_fading = 0;
static uint64_t ui_pk_tworking = 0;
static int64_t ui_pk_frame = 0;
static SDL_mutex *ui_pk_tmx = NULL;
static SDL_cond *ui_pk_tcv = NULL;

static uint64_t ui_pk_thumb_key(const UiPkEnt *e, const char *path)
{
    uint64_t h = 1469598103934665603ULL;
    const unsigned char *p = (const unsigned char *)path;
    char tail[64];
    int i;

    for (; *p; p++)
        h = (h ^ *p) * 1099511628211ULL;
    snprintf(tail, sizeof(tail), "|%ld|%ld|%d", (long)e->mtime, e->dir ? 0L : (long)e->size, e->dir);
    for (i = 0; tail[i]; i++)
        h = (h ^ (unsigned char)tail[i]) * 1099511628211ULL;
    return h ? h : 1;
}

static int ui_pk_intr_cb(void *p)
{
    return av_gettime_relative() > *(int64_t *)p;
}

/* A picture from a file: BGRA pixels in a box of at most UI_PK_TH_W x UI_PK_TH_H. Returns 1 if there is one. */
static int ui_pk_thumb_decode(const char *path, uint8_t **out, int *ow, int *oh)
{
    AVFormatContext *fc = avformat_alloc_context();
    AVCodecContext *cc = NULL;
    AVFrame *fr = NULL, *dst = NULL;
    AVPacket *pk = NULL;
    AVDictionary *opts = NULL;
    const AVCodec *dec = NULL;
    struct SwsContext *sws = NULL;
    int64_t deadline = av_gettime_relative() + 4000000;
    int vi, ok = 0, tw, th, i, got = 0;
    uint8_t *px = NULL;

    if (!fc)
        return 0;
    fc->interrupt_callback.callback = ui_pk_intr_cb;
    fc->interrupt_callback.opaque = &deadline;
    av_dict_set(&opts, "analyzeduration", "1500000", 0);
    av_dict_set(&opts, "probesize", "3000000", 0);
    if (avformat_open_input(&fc, path, NULL, &opts) < 0) {
        av_dict_free(&opts);
        return 0;                               /* avformat_open_input freed fc */
    }
    av_dict_free(&opts);
    if (avformat_find_stream_info(fc, NULL) < 0)
        goto end;
    vi = av_find_best_stream(fc, AVMEDIA_TYPE_VIDEO, -1, -1, &dec, 0);
    if (vi < 0 || !dec)
        goto end;
    if (!(cc = avcodec_alloc_context3(dec)) || avcodec_parameters_to_context(cc, fc->streams[vi]->codecpar) < 0)
        goto end;
    cc->thread_count = 1;
    cc->skip_loop_filter = AVDISCARD_NONREF;
    if (avcodec_open2(cc, dec, NULL) < 0)
        goto end;
    fr = av_frame_alloc();
    pk = av_packet_alloc();
    if (!fr || !pk)
        goto end;
    if (fc->streams[vi]->disposition & AV_DISPOSITION_ATTACHED_PIC) {       /* the cover of a song */
        if (avcodec_send_packet(cc, &fc->streams[vi]->attached_pic) >= 0) {
            avcodec_send_packet(cc, NULL);
            got = avcodec_receive_frame(cc, fr) >= 0;
        }
    } else {
        int64_t dur = fc->duration > 0 ? fc->duration : 0, target = 0;

        if (dur > 20 * AV_TIME_BASE)
            target = dur / 10;
        else if (dur > 4 * AV_TIME_BASE)
            target = dur / 3;
        if (target > 0) {
            if (fc->start_time != AV_NOPTS_VALUE)
                target += fc->start_time;
            if (av_seek_frame(fc, -1, target, AVSEEK_FLAG_BACKWARD) >= 0)
                avcodec_flush_buffers(cc);
        }
        for (i = 0; i < 400 && !got && av_gettime_relative() < deadline; i++) {
            int r = av_read_frame(fc, pk);

            if (r < 0)
                break;
            if (pk->stream_index == vi && avcodec_send_packet(cc, pk) >= 0)
                got = avcodec_receive_frame(cc, fr) >= 0;
            av_packet_unref(pk);
        }
    }
    if (!got || fr->width <= 0 || fr->height <= 0)
        goto end;
    tw = UI_PK_TH_W;
    th = (int)((int64_t)fr->height * tw / fr->width);
    if (th > UI_PK_TH_H) {
        th = UI_PK_TH_H;
        tw = (int)((int64_t)fr->width * th / fr->height);
    }
    tw = FFMAX(tw & ~1, 2);
    th = FFMAX(th & ~1, 2);
    {
        enum AVPixelFormat sf = fr->format;
        int full = 0;

        if (sf == AV_PIX_FMT_YUVJ420P) {                /* the "J" formats are the same pictures with full range */
            sf = AV_PIX_FMT_YUV420P;
            full = 1;
        } else if (sf == AV_PIX_FMT_YUVJ422P) {
            sf = AV_PIX_FMT_YUV422P;
            full = 1;
        } else if (sf == AV_PIX_FMT_YUVJ444P) {
            sf = AV_PIX_FMT_YUV444P;
            full = 1;
        } else if (sf == AV_PIX_FMT_YUVJ440P) {
            sf = AV_PIX_FMT_YUV440P;
            full = 1;
        }
        sws = sws_getContext(fr->width, fr->height, sf, tw, th, AV_PIX_FMT_BGRA, SWS_BILINEAR, NULL, NULL, NULL);
        if (!sws)
            goto end;
        sws_setColorspaceDetails(sws, sws_getCoefficients(SWS_CS_DEFAULT), full, sws_getCoefficients(SWS_CS_DEFAULT), 1, 0, 1 << 16, 1 << 16);
    }
    px = malloc((size_t)tw * th * 4);
    dst = av_frame_alloc();
    if (!px || !dst)
        goto end;
    {
        uint8_t *data[4] = { px, NULL, NULL, NULL };
        int ls[4] = { tw * 4, 0, 0, 0 };

        sws_scale(sws, (const uint8_t * const *)fr->data, fr->linesize, 0, fr->height, data, ls);
    }
    *out = px;
    px = NULL;
    *ow = tw;
    *oh = th;
    ok = 1;
end:
    free(px);
    av_frame_free(&dst);
    sws_freeContext(sws);
    av_packet_free(&pk);
    av_frame_free(&fr);
    avcodec_free_context(&cc);
    avformat_close_input(&fc);
    return ok;
}

static int ui_pk_thumb_namecmp(const void *a, const void *b)
{
    return av_strcasecmp(*(char * const *)a, *(char * const *)b);
}

/* v62: out = dir/name, cut to fit */
static void ui_pk_join(char *out, size_t size, const char *dir, const char *name)
{
    av_strlcpy(out, dir, size);
    av_strlcat(out, "/", size);
    av_strlcat(out, name, size);
}

/* A picture for a folder: the first video in it, else the first song that has a cover, else the same one folder down */
static int ui_pk_thumb_folder(const char *dir, int depth, int *tries, uint8_t **out, int *ow, int *oh)
{
    DIR *d = opendir(dir);
    struct dirent *de;
    char **vid = NULL, **aud = NULL, **sub = NULL, full[PATH_MAX + 300];
    int nv = 0, na = 0, ns = 0, i, ok = 0, seen = 0;

    if (!d)
        return 0;
    vid = calloc(400, sizeof(*vid));
    aud = calloc(400, sizeof(*aud));
    sub = calloc(400, sizeof(*sub));
    while (vid && aud && sub && (de = readdir(d)) && seen++ < 3000) {
        struct stat st;

        if (de->d_name[0] == '.')
            continue;
        ui_pk_join(full, sizeof(full), dir, de->d_name);
        if (stat(full, &st) != 0)
            continue;
        if (S_ISDIR(st.st_mode)) {
            if (ns < 400)
                sub[ns++] = strdup(de->d_name);
        } else if (S_ISREG(st.st_mode) && st.st_size > 0) {
            const char *dot = strrchr(de->d_name, '.');
            int k;

            if (!dot)
                continue;
            for (k = 0; ui_tv_ext[1][k]; k++)
                if (!av_strcasecmp(dot + 1, ui_tv_ext[1][k]) && nv < 400)
                    vid[nv++] = strdup(de->d_name);
            for (k = 0; ui_tv_ext[0][k]; k++)
                if (!av_strcasecmp(dot + 1, ui_tv_ext[0][k]) && na < 400)
                    aud[na++] = strdup(de->d_name);
        }
    }
    closedir(d);
    if (nv > 1)
        qsort(vid, nv, sizeof(*vid), ui_pk_thumb_namecmp);
    if (na > 1)
        qsort(aud, na, sizeof(*aud), ui_pk_thumb_namecmp);
    if (ns > 1)
        qsort(sub, ns, sizeof(*sub), ui_pk_thumb_namecmp);
    for (i = 0; i < nv && !ok && *tries < 6; i++, (*tries)++) {
        ui_pk_join(full, sizeof(full), dir, vid[i]);
        ok = ui_pk_thumb_decode(full, out, ow, oh);
    }
    for (i = 0; i < na && !ok && *tries < 6; i++, (*tries)++) {
        ui_pk_join(full, sizeof(full), dir, aud[i]);
        ok = ui_pk_thumb_decode(full, out, ow, oh);
    }
    for (i = 0; i < ns && !ok && depth < 2 && *tries < 6; i++) {
        ui_pk_join(full, sizeof(full), dir, sub[i]);
        ok = ui_pk_thumb_folder(full, depth + 1, tries, out, ow, oh);
    }
    for (i = 0; i < nv; i++)
        free(vid[i]);
    for (i = 0; i < na; i++)
        free(aud[i]);
    for (i = 0; i < ns; i++)
        free(sub[i]);
    free(vid);
    free(aud);
    free(sub);
    return ok;
}

static int ui_pk_thumb_thread(void *arg)
{
    (void)arg;
    for (;;) {
        UiPkTReq rq;
        uint8_t *px = NULL;
        int w = 0, h = 0, ok;

        SDL_LockMutex(ui_pk_tmx);
        while (ui_pk_tqn == 0)
            SDL_CondWait(ui_pk_tcv, ui_pk_tmx);
        rq = ui_pk_tq[0];
        memmove(&ui_pk_tq[0], &ui_pk_tq[1], (ui_pk_tqn - 1) * sizeof(ui_pk_tq[0]));
        ui_pk_tqn--;
        ui_pk_tworking = rq.key;
        SDL_UnlockMutex(ui_pk_tmx);
        if (rq.dir) {
            int tries = 0;

            ok = ui_pk_thumb_folder(rq.path, 0, &tries, &px, &w, &h);
        } else {
            ok = ui_pk_thumb_decode(rq.path, &px, &w, &h);
        }
        SDL_LockMutex(ui_pk_tmx);
        if (ui_pk_tresn < 32) {
            ui_pk_tres[ui_pk_tresn].key = rq.key;
            ui_pk_tres[ui_pk_tresn].px = ok ? px : NULL;
            ui_pk_tres[ui_pk_tresn].w = w;
            ui_pk_tres[ui_pk_tresn].h = h;
            ui_pk_tresn++;
        } else {
            free(px);                           /* the main loop is behind: this one is asked for again */
        }
        ui_pk_tworking = 0;
        SDL_UnlockMutex(ui_pk_tmx);
    }
    return 0;
}

static UiPkThumb *ui_pk_th_find(uint64_t key)
{
    int i;

    for (i = 0; i < ui_pk_nth; i++)
        if (ui_pk_th[i].key == key)
            return &ui_pk_th[i];
    return NULL;
}

static UiPkThumb *ui_pk_th_add(uint64_t key)
{
    UiPkThumb *t;
    int i, old = 0;

    if (ui_pk_nth < UI_PK_TH_MAX) {
        t = &ui_pk_th[ui_pk_nth++];
    } else {                                    /* full: the one that was shown longest ago goes */
        for (i = 1; i < ui_pk_nth; i++)
            if (ui_pk_th[i].used < ui_pk_th[old].used)
                old = i;
        t = &ui_pk_th[old];
        if (t->tex)
            SDL_DestroyTexture(t->tex);
    }
    memset(t, 0, sizeof(*t));
    t->key = key;
    t->state = 1;
    t->used = ui_pk_frame;
    return t;
}

static void ui_pk_thumb_begin(void)
{
    ui_pk_nwant = 0;
    ui_pk_th_fading = 0;
    ui_pk_frame++;
}

/* What the tiles in view are waiting for goes to the thread, in place of what it was told last time */
static void ui_pk_thumb_flush(void)
{
    int i, n = 0;

    if (!ui_pk_tmx) {
        if (!ui_pk_nwant)
            return;
        ui_pk_tmx = SDL_CreateMutex();
        ui_pk_tcv = SDL_CreateCond();
    }
    if (!ui_pk_thread_on && ui_pk_nwant) {
        SDL_Thread *t = SDL_CreateThread(ui_pk_thumb_thread, "pk-thumbs", NULL);

        if (t) {
            SDL_DetachThread(t);
            ui_pk_thread_on = 1;
        }
    }
    SDL_LockMutex(ui_pk_tmx);
    for (i = 0; i < ui_pk_nwant && n < UI_PK_TQ; i++)
        if (ui_pk_want[i].key != ui_pk_tworking)
            ui_pk_tq[n++] = ui_pk_want[i];
    ui_pk_tqn = n;
    if (n)
        SDL_CondSignal(ui_pk_tcv);
    SDL_UnlockMutex(ui_pk_tmx);
}

/* Finished pictures become textures (done here: only this thread may use the renderer) */
static int ui_pk_thumb_tick(void)
{
    UiPkTRes res[32];
    int n, i, got = 0;

    if (!ui_pk_tmx)
        return 0;
    SDL_LockMutex(ui_pk_tmx);
    n = ui_pk_tresn;
    memcpy(res, ui_pk_tres, n * sizeof(res[0]));
    ui_pk_tresn = 0;
    SDL_UnlockMutex(ui_pk_tmx);
    for (i = 0; i < n; i++) {
        UiPkThumb *t = ui_pk_th_find(res[i].key);

        if (!t) {
            free(res[i].px);
            continue;
        }
        got = 1;
        if (res[i].px) {
            t->tex = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STATIC, res[i].w, res[i].h);
            if (t->tex) {
                SDL_UpdateTexture(t->tex, NULL, res[i].px, res[i].w * 4);
                SDL_SetTextureBlendMode(t->tex, SDL_BLENDMODE_BLEND);
                t->w = res[i].w;
                t->h = res[i].h;
                t->state = 2;
                t->born = av_gettime_relative();
            } else {
                t->state = 3;
            }
        } else {
            t->state = 3;                       /* nothing to show: the icon stays */
        }
        free(res[i].px);
    }
    return got;
}

/* The picture of an entry inside a box, if there is one (the thread is asked for it if not). Returns 1 if it was drawn. */
static int ui_pk_thumb_draw(const UiPkEnt *e, const SDL_Rect *box)
{
    char path[PATH_MAX + 300];
    uint64_t key;
    UiPkThumb *t;
    SDL_Rect dst;
    int64_t age;

    if (!cfg_pk_thumbs || (!e->dir && e->size <= 0))
        return 0;                               /* an empty file has no picture */
    ui_pk_path_of(e, path, sizeof(path));
    key = ui_pk_thumb_key(e, path);
    t = ui_pk_th_find(key);
    if (!t)
        t = ui_pk_th_add(key);
    if (!t)
        return 0;
    t->used = ui_pk_frame;
    if (t->state == 1) {
        if (ui_pk_nwant < UI_PK_TQ) {
            ui_pk_want[ui_pk_nwant].key = key;
            ui_pk_want[ui_pk_nwant].dir = e->dir;
            av_strlcpy(ui_pk_want[ui_pk_nwant].path, path, sizeof(ui_pk_want[0].path));
            ui_pk_nwant++;
        }
        return 0;
    }
    if (t->state != 2 || !t->tex)
        return 0;
    dst.h = box->h;
    dst.w = t->w * box->h / t->h;
    if (dst.w > box->w) {
        dst.w = box->w;
        dst.h = t->h * box->w / t->w;
    }
    dst.x = box->x + (box->w - dst.w) / 2;
    dst.y = box->y + (box->h - dst.h) / 2;
    age = av_gettime_relative() - t->born;
    SDL_SetTextureAlphaMod(t->tex, age < 220000 ? (Uint8)(255 * age / 220000) : 255);
    if (age < 220000)
        ui_pk_th_fading = 1;
    SDL_RenderCopy(renderer, t->tex, NULL, &dst);
    return 1;
}

static UiPkDev ui_pk_dev[24];                   /* v49: drives and partitions (see the drives section below) */
static int ui_pk_ndev = 0;

/* ----- v49: going back, forward and up ----- */
#define UI_PK_HIST 48
static char *ui_pk_hist[UI_PK_HIST];
static int ui_pk_hn = 0, ui_pk_hi = -1;

static void ui_pk_hist_clear(void)
{
    int i;

    for (i = 0; i < ui_pk_hn; i++)
        free(ui_pk_hist[i]);
    ui_pk_hn = 0;
    ui_pk_hi = -1;
}

static void ui_pk_hist_push(void)               /* the open folder becomes the newest one; what lay ahead of it is forgotten */
{
    int i;

    if (ui_pk_hi >= 0 && ui_pk_hi < ui_pk_hn && !strcmp(ui_pk_hist[ui_pk_hi], ui_pk_loc_now()))
        return;
    for (i = ui_pk_hi + 1; i < ui_pk_hn; i++)
        free(ui_pk_hist[i]);
    ui_pk_hn = ui_pk_hi + 1;
    if (ui_pk_hn >= UI_PK_HIST) {
        free(ui_pk_hist[0]);
        memmove(ui_pk_hist, ui_pk_hist + 1, sizeof(char *) * (UI_PK_HIST - 1));
        ui_pk_hn--;
    }
    ui_pk_hist[ui_pk_hn++] = strdup(ui_pk_loc_now());
    ui_pk_hi = ui_pk_hn - 1;
}

static void ui_pk_jq_clear(void);
static void ui_pk_search_start(void);

/* v54: a playlist is listed like a folder (its files, in the order of the playlist: no sorting). Files that are gone are left out. */
static int ui_pk_load_playlist(const char *name)
{
    char **v = NULL, file[PATH_MAX + 128];
    struct stat st;
    int n, i;

    if (!pl_file(name, file, sizeof(file)) || stat(file, &st) != 0)
        return 0;
    n = pl_load(name, &v);
    ui_pk_nrw = 0;
    ui_pk_free_ents(ui_pk_e, ui_pk_n);
    ui_pk_n = 0;
    ui_pk_free_ents(ui_pk_x, ui_pk_nx);
    ui_pk_nx = 0;
    ui_pk_jq_clear();
    for (i = 0; i < n; i++) {
        char *slash = strrchr(v[i], '/');
        UiPkEnt *e;

        if (!slash || !slash[1] || stat(v[i], &st) != 0 || !S_ISREG(st.st_mode))
            continue;
        if (!(e = ui_pk_push(&ui_pk_e, &ui_pk_n, &ui_pk_cap)))
            break;
        e->name = strdup(slash + 1);
        if (slash == v[i]) {
            e->where = strdup("/");
        } else {
            size_t wl = slash - v[i];
            e->where = malloc(wl + 1);
            if (e->where) {
                memcpy(e->where, v[i], wl);
                e->where[wl] = 0;
            }
        }
        e->dir = 0;
        e->size = st.st_size;
        e->mtime = st.st_mtime;
        e->count = -1;
    }
    pl_free(v, n);
    ui_pk_nav_t = av_gettime_relative();
    snprintf(ui_pk_pl, sizeof(ui_pk_pl), "%s", name);
    ui_pk_filter[0] = 0;
    ui_pk_search_on = 0;
    ui_pk_touched = 0;
    ui_pk_sc = 0.0;
    ui_pk_goal = -1.0;
    ui_pk_rebuild();
    return 1;
}

/* Read a folder. Returns 0 if it cannot be read (nothing changes then). */
static int ui_pk_load(const char *dir)
{
    char real[PATH_MAX], full[PATH_MAX + 300];
    DIR *d;
    struct dirent *de;

    if (!strncmp(dir, "playlist:", 9))
        return ui_pk_load_playlist(dir + 9);    /* v54 */
    if (!realpath(dir, real) || !(d = opendir(real)))
        return 0;
    ui_pk_nrw = 0;                              /* the rows point into what is freed now */
    ui_pk_free_ents(ui_pk_e, ui_pk_n);
    ui_pk_n = 0;
    ui_pk_free_ents(ui_pk_x, ui_pk_nx);
    ui_pk_nx = 0;
    ui_pk_jq_clear();
    while ((de = readdir(d))) {
        struct stat st;
        int isdir;
        UiPkEnt *e;

        if (!strcmp(de->d_name, ".") || !strcmp(de->d_name, ".."))
            continue;
        if (de->d_name[0] == '.' && !ui_pk_hidden)
            continue;
        snprintf(full, sizeof(full), "%s/%s", real, de->d_name);
        if (stat(full, &st) != 0)
            continue;                           /* a broken link */
        isdir = S_ISDIR(st.st_mode);
        if (!isdir && !S_ISREG(st.st_mode))
            continue;
        if (!isdir && !ui_pk_all && !ui_pk_has_ext(de->d_name))
            continue;                           /* a folder is looked for: no files; else only what can be played, unless all are asked for */
        if (ui_pk_n >= 20000)
            break;
        if (!(e = ui_pk_push(&ui_pk_e, &ui_pk_n, &ui_pk_cap)))
            break;
        e->name = strdup(de->d_name);
        e->dir = isdir;
        e->size = st.st_size;
        e->mtime = st.st_mtime;
        e->count = -1;
    }
    closedir(d);
    if (ui_pk_n > 1)
        qsort(ui_pk_e, ui_pk_n, sizeof(*ui_pk_e), ui_pk_cmp);
    ui_pk_nav_t = av_gettime_relative();
    snprintf(ui_pk_dir, sizeof(ui_pk_dir), "%s", real);
    snprintf(ui_pk_last, sizeof(ui_pk_last), "%s", real);
    ui_pk_pl[0] = 0;                            /* v54: a folder is open now, not a playlist */
    ui_pk_filter[0] = 0;
    ui_pk_search_on = 0;
    ui_pk_touched = 0;
    ui_pk_sc = 0.0;
    ui_pk_goal = -1.0;
    ui_pk_rebuild();
    return 1;
}

/* The same folder again (a switch changed what is shown); what was typed stays */
static void ui_pk_reload(void)
{
    char keep[PATH_MAX], q[sizeof(ui_pk_filter)];
    int so = ui_pk_search_on;

    snprintf(keep, sizeof(keep), "%.*s", PATH_MAX - 1, ui_pk_loc_now());
    snprintf(q, sizeof(q), "%s", ui_pk_filter);
    if (!ui_pk_load(keep))
        return;
    snprintf(ui_pk_filter, sizeof(ui_pk_filter), "%s", q);
    ui_pk_search_on = so;
    if (ui_pk_filter[0])
        ui_pk_search_start();
    else
        ui_pk_rebuild();
}

static void ui_pk_go(const char *dir)
{
    if (!ui_pk_load(dir)) {
        snprintf(ui_pk_note, sizeof(ui_pk_note), "Cannot open %.120s", dir);
        ui_pk_note_until = av_gettime_relative() + 2500000;
        return;
    }
    ui_pk_hist_push();
}

static void ui_pk_back(int step)
{
    int to = ui_pk_hi + step;

    if (to < 0 || to >= ui_pk_hn)
        return;
    if (ui_pk_load(ui_pk_hist[to])) {
        ui_pk_hi = to;
    } else {
        snprintf(ui_pk_note, sizeof(ui_pk_note), "That folder is gone");
        ui_pk_note_until = av_gettime_relative() + 2500000;
    }
}

static void ui_pk_up(void)
{
    char parent[PATH_MAX], base[PATH_MAX], old[PATH_MAX], *slash;
    int i;

    if (ui_pk_pl[0]) {                          /* v54: out of a playlist: back to the last folder */
        snprintf(old, sizeof(old), "%s", ui_pk_dir);
        ui_pk_go(old);
        return;
    }
    if (!strcmp(ui_pk_dir, "/"))
        return;
    snprintf(old, sizeof(old), "%s", ui_pk_dir);
    snprintf(parent, sizeof(parent), "%s", ui_pk_dir);
    slash = strrchr(parent, '/');
    snprintf(base, sizeof(base), "%s", slash ? slash + 1 : "");
    if (slash == parent)
        parent[1] = 0;                          /* the parent is the root */
    else if (slash)
        *slash = 0;
    ui_pk_go(parent);
    if (!strcmp(ui_pk_dir, old))
        return;
    for (i = 0; i < ui_pk_nrw; i++) {           /* the cursor goes to the folder that was left */
        UiPkEnt *e = ui_pk_ent(i);

        if (e && !strcmp(e->name, base)) {
            ui_pk_cur = i;
            ui_pk_touched = 1;
            ui_pk_reveal = 1;
            break;
        }
    }
}

/* ----- v49: search by typing: in this folder (instant), below it, above it, and elsewhere (found a little at a time, so the player
   never waits) ----- */
typedef struct { char *path; int depth; } UiPkJob;
typedef struct { UiPkJob *j; int n, head, cap; } UiPkJq;
static UiPkJq ui_pk_jq[3];                      /* 0 = below this folder, 1 = above it, 2 = elsewhere: they are searched in that order */
static int ui_pk_scan_on = 0, ui_pk_dirs_seen = 0, ui_pk_xc[4];
static const int ui_pk_xmax[4] = { 0, 250, 150, 250 };

static void ui_pk_jq_clear(void)
{
    int q, i;

    for (q = 0; q < 3; q++) {
        for (i = ui_pk_jq[q].head; i < ui_pk_jq[q].n; i++)
            free(ui_pk_jq[q].j[i].path);
        ui_pk_jq[q].n = ui_pk_jq[q].head = 0;
    }
    ui_pk_scan_on = 0;
    ui_pk_dirs_seen = 0;
    memset(ui_pk_xc, 0, sizeof(ui_pk_xc));
}

static void ui_pk_jq_push(int q, const char *path, int depth)
{
    UiPkJq *jq = &ui_pk_jq[q];

    if (jq->n >= jq->cap) {
        int nc = jq->cap ? jq->cap * 2 : 64;
        UiPkJob *nj = realloc(jq->j, nc * sizeof(*nj));

        if (!nj)
            return;
        jq->j = nj;
        jq->cap = nc;
    }
    jq->j[jq->n].path = strdup(path);
    jq->j[jq->n].depth = depth;
    jq->n++;
}

static int ui_pk_under(const char *path, const char *base)     /* path is base, or inside it */
{
    size_t n = strlen(base);

    if (!strcmp(base, "/"))
        return 1;
    return !strncmp(path, base, n) && (path[n] == '/' || !path[n]);
}

static void ui_pk_search_start(void)
{
    char p[PATH_MAX];
    const char *home = getenv("HOME");
    int i, n;

    ui_pk_nrw = 0;
    ui_pk_free_ents(ui_pk_x, ui_pk_nx);
    ui_pk_nx = 0;
    ui_pk_jq_clear();
    if (ui_pk_filter[0] && !ui_pk_pl[0]) {      /* v54: in a playlist only its own files are matched */
        ui_pk_jq_push(0, ui_pk_dir, 0);         /* the open folder itself is already listed: only its folders are entered */
        snprintf(p, sizeof(p), "%s", ui_pk_dir);
        for (i = 0; i < 14 && strcmp(p, "/"); i++) {
            char *slash = strrchr(p, '/');

            if (slash == p)
                p[1] = 0;
            else if (slash)
                *slash = 0;
            else
                break;
            ui_pk_jq_push(1, p, 0);
        }
        if (home && home[0])
            ui_pk_jq_push(2, home, 0);
        for (n = 0; n < ui_pk_ndev; n++)
            if (ui_pk_dev[n].mnt[0])
                ui_pk_jq_push(2, ui_pk_dev[n].mnt, 0);
        ui_pk_scan_on = 1;
    }
    ui_pk_rebuild();
    ui_pk_sc = 0.0;
    ui_pk_goal = -1.0;
}

static int ui_pk_dup(const char *where, const char *name)
{
    int i;

    for (i = 0; i < ui_pk_nx; i++)
        if (!strcmp(ui_pk_x[i].name, name) && !strcmp(ui_pk_x[i].where, where))
            return 1;
    return 0;
}

/* Look into one folder of the search. Returns 1 if a result was added. */
static int ui_pk_scan_dir(int q, const UiPkJob *job)
{
    static const int maxd[3] = { 6, 0, 4 };
    char full[PATH_MAX + 300];
    DIR *d;
    struct dirent *de;
    int added = 0, add = !(q == 0 && job->depth == 0), sect = q + 1;

    if (q == 2 && ui_pk_under(job->path, ui_pk_dir))
        return 0;                               /* that is "below this folder" */
    if (!(d = opendir(job->path)))
        return 0;
    ui_pk_dirs_seen++;
    while ((de = readdir(d))) {
        struct stat st;
        int isdir, isreg, islnk = de->d_type == DT_LNK;

        if (de->d_name[0] == '.' && (!de->d_name[1] || (de->d_name[1] == '.' && !de->d_name[2])))
            continue;
        if (de->d_name[0] == '.' && !ui_pk_hidden)
            continue;
        snprintf(full, sizeof(full), "%s/%s", job->path, de->d_name);
        if (de->d_type == DT_DIR) {
            isdir = 1;
            isreg = 0;
        } else if (de->d_type == DT_REG) {
            isdir = 0;
            isreg = 1;
        } else {
            if (stat(full, &st) != 0)
                continue;
            isdir = S_ISDIR(st.st_mode);
            isreg = S_ISREG(st.st_mode);
        }
        if (isdir && !islnk && job->depth < maxd[q])
            ui_pk_jq_push(q, full, job->depth + 1);
        if (!add || (!isdir && !isreg) || !av_stristr(de->d_name, ui_pk_filter))
            continue;
        if (!isdir && !ui_pk_all && !ui_pk_has_ext(de->d_name))
            continue;
        if (ui_pk_xc[sect] >= ui_pk_xmax[sect] || ui_pk_nx >= UI_PK_MAXX || ui_pk_dup(job->path, de->d_name))
            continue;
        if (stat(full, &st) == 0) {
            UiPkEnt *e = ui_pk_push(&ui_pk_x, &ui_pk_nx, &ui_pk_xcap);

            if (!e)
                continue;
            e->name = strdup(de->d_name);
            e->where = strdup(job->path);
            e->dir = isdir;
            e->size = st.st_size;
            e->mtime = st.st_mtime;
            e->count = -1;
            e->sect = sect;
            ui_pk_xc[sect]++;
            added = 1;
        }
    }
    closedir(d);
    return added;
}

/* A few milliseconds of searching for each turn of the main loop */
static void ui_pk_search_tick(void)
{
    int64_t until = av_gettime_relative() + 6000;
    int changed = 0, was_on = ui_pk_scan_on;

    while (ui_pk_scan_on && av_gettime_relative() < until) {
        UiPkJob job;
        int q;

        for (q = 0; q < 3 && ui_pk_jq[q].head >= ui_pk_jq[q].n; q++)
            ;
        if (q >= 3 || ui_pk_dirs_seen > 6000) {
            ui_pk_scan_on = 0;
            break;
        }
        job = ui_pk_jq[q].j[ui_pk_jq[q].head++];
        if (ui_pk_scan_dir(q, &job))
            changed = 1;
        free(job.path);
    }
    if (was_on && !ui_pk_scan_on) {
        int i;

        for (i = 0; i < 3; i++) {               /* done (or enough): nothing more to look into */
            int k;

            for (k = ui_pk_jq[i].head; k < ui_pk_jq[i].n; k++)
                free(ui_pk_jq[i].j[k].path);
            ui_pk_jq[i].n = ui_pk_jq[i].head = 0;
        }
        if (ui_pk_nx > 1)
            qsort(ui_pk_x, ui_pk_nx, sizeof(*ui_pk_x), ui_pk_cmp);
        changed = 1;
    }
    if (changed) {
        ui_pk_rebuild();
        if (ui_pk_touched)
            ui_pk_reveal = 1;
    }
}

/* ----- v49: drives. Partitions and external drives that are not mounted yet are listed under "Devices"; a click mounts them (through
   udisks, the same service the Files app uses) and goes in. Both the looking for drives and the mounting happen in a thread. ----- */
static SDL_atomic_t ui_pk_dev_state;            /* 0 = idle, 1 = looking, 2 = a new list is ready */
static SDL_atomic_t ui_pk_mnt_state;            /* 0 = idle, 1 = mounting, 2 = mounted (ui_pk_mnt_path), 3 = failed (ui_pk_mnt_msg) */
static UiPkDev ui_pk_dev_tmp[24];
static int ui_pk_dev_tmpn = 0;
static char ui_pk_mnt_path[PATH_MAX], ui_pk_mnt_msg[240], ui_pk_mnt_name[64];
static int64_t ui_pk_dev_next = 0;

static int ui_pk_devname_ok(const char *s)      /* only a plain device name goes near a shell */
{
    size_t i, n = strlen(s);

    if (n < 6 || n > 47 || strncmp(s, "/dev/", 5))
        return 0;
    for (i = 5; i < n; i++)
        if (!isalnum((unsigned char)s[i]) && s[i] != '_' && s[i] != '-' && s[i] != '.' && s[i] != '/')
            return 0;
    return !strstr(s, "..");
}

/* The value of KEY="..." in a line of `lsblk -P`, with \xNN escapes turned into characters */
static int ui_pk_lsblk_val(const char *line, const char *key, char *out, size_t size)
{
    char pat[32];
    const char *p = line, *q;
    size_t n = 0;

    snprintf(pat, sizeof(pat), "%s=\"", key);
    for (;;) {
        p = strstr(p, pat);
        if (!p)
            return 0;
        if (p == line || p[-1] == ' ')
            break;
        p++;
    }
    q = p + strlen(pat);
    while (*q && *q != '"' && n + 1 < size) {
        if (q[0] == '\\' && q[1] == 'x' && isxdigit((unsigned char)q[2]) && isxdigit((unsigned char)q[3])) {
            char hex[3] = { q[2], q[3], 0 };

            out[n++] = (char)strtol(hex, NULL, 16);
            q += 4;
        } else {
            out[n++] = *q++;
        }
    }
    out[n] = 0;
    return 1;
}

static int ui_pk_mnt_system(const char *m)      /* a mount point of the system itself, not of a drive of the person */
{
    static const char * const sys[] = { "/boot", "/var", "/usr", "/snap", "/etc", "/tmp", "/proc", "/sys", "/dev", "/opt", "[SWAP]", NULL };
    int i;

    if (!strcmp(m, "/") || !strcmp(m, "/home"))
        return 1;
    for (i = 0; sys[i]; i++)
        if (ui_pk_under(m, sys[i]))
            return 1;
    return !strncmp(m, "/run", 4) && strncmp(m, "/run/media", 10);
}

static int ui_pk_is_mount(const char *path)     /* v54: a real mount point: not a folder that was left behind in /media/USER */
{
    struct stat a, b;
    char up[PATH_MAX + 4], *slash;

    if (stat(path, &a) != 0 || !S_ISDIR(a.st_mode))
        return 0;
    snprintf(up, sizeof(up), "%.4090s", path);
    if (!(slash = strrchr(up, '/')))
        return 0;
    if (slash == up)
        slash[1] = 0;
    else
        *slash = 0;
    return stat(up, &b) == 0 && a.st_dev != b.st_dev;
}

static int ui_pk_dev_thread(void *arg)
{
    FILE *f = popen("lsblk -P -b -o PATH,LABEL,SIZE,FSTYPE,MOUNTPOINT,TYPE,PARTTYPE,RM,HOTPLUG 2>/dev/null", "r");
    char line[2048];
    const char *user = getenv("USER");
    int n = 0, k;

    if (f) {
        while (fgets(line, sizeof(line), f) && n < 22) {
            char path[64] = "", label[64] = "", size[32] = "", fst[32] = "", mnt[PATH_MAX] = "", type[16] = "", pt[48] = "", rm[8] = "", hp[8] = "";
            double bytes;
            char gb[16];

            ui_pk_lsblk_val(line, "PATH", path, sizeof(path));
            ui_pk_lsblk_val(line, "LABEL", label, sizeof(label));
            ui_pk_lsblk_val(line, "SIZE", size, sizeof(size));
            ui_pk_lsblk_val(line, "FSTYPE", fst, sizeof(fst));
            ui_pk_lsblk_val(line, "MOUNTPOINT", mnt, sizeof(mnt));
            ui_pk_lsblk_val(line, "TYPE", type, sizeof(type));
            ui_pk_lsblk_val(line, "PARTTYPE", pt, sizeof(pt));
            ui_pk_lsblk_val(line, "RM", rm, sizeof(rm));
            ui_pk_lsblk_val(line, "HOTPLUG", hp, sizeof(hp));
            if (!fst[0] || !ui_pk_devname_ok(path) || (strcmp(type, "part") && strcmp(type, "disk") && strcmp(type, "crypt")))
                continue;                       /* no file system: nothing to open */
            if (!strcmp(fst, "swap") || !strcmp(fst, "crypto_LUKS") || !strcmp(fst, "LVM2_member") || !strcmp(fst, "linux_raid_member") ||
                !strcmp(fst, "squashfs") || !strcmp(fst, "iso9660"))
                continue;
            if (!av_strcasecmp(pt, "c12a7328-f81f-11d2-ba4b-00a0c93ec93b") || !av_strcasecmp(pt, "de94bba4-06d1-4d40-a16a-bfd50179d6ac"))
                continue;                       /* the EFI system partition and the Windows recovery partition */
            if (mnt[0] && ui_pk_mnt_system(mnt))
                continue;
            bytes = atof(size);
            snprintf(gb, sizeof(gb), "%.0f GB", bytes / 1e9);
            snprintf(ui_pk_dev_tmp[n].dev, sizeof(ui_pk_dev_tmp[0].dev), "%s", path);
            snprintf(ui_pk_dev_tmp[n].mnt, sizeof(ui_pk_dev_tmp[0].mnt), "%s", mnt);
            snprintf(ui_pk_dev_tmp[n].size, sizeof(ui_pk_dev_tmp[0].size), "%s", gb);
            if (label[0])
                snprintf(ui_pk_dev_tmp[n].label, sizeof(ui_pk_dev_tmp[0].label), "%s", label);
            else
                snprintf(ui_pk_dev_tmp[n].label, sizeof(ui_pk_dev_tmp[0].label), "%s Volume", gb);
            ui_pk_dev_tmp[n].ext = rm[0] == '1' || hp[0] == '1';
            n++;
        }
        pclose(f);
    }
    for (k = 0; k < 2 && user && user[0]; k++) {    /* drives that are mounted under /media/USER or /run/media/USER, if lsblk did not name them */
        char base[PATH_MAX];
        DIR *d;
        struct dirent *de;

        snprintf(base, sizeof(base), "%s/%s", k ? "/run/media" : "/media", user);
        if (!(d = opendir(base)))
            continue;
        while ((de = readdir(d)) && n < 22) {
            char full[PATH_MAX + 300];
            int i, have = 0;

            if (de->d_name[0] == '.')
                continue;
            snprintf(full, sizeof(full), "%s/%s", base, de->d_name);
            for (i = 0; i < n; i++)
                if (!strcmp(ui_pk_dev_tmp[i].mnt, full))
                    have = 1;
            if (have || !ui_pk_is_mount(full))
                continue;                       /* v54: a folder in /media/USER is only a drive if something is mounted on it */
            ui_pk_dev_tmp[n].dev[0] = 0;
            ui_pk_dev_tmp[n].size[0] = 0;
            ui_pk_dev_tmp[n].ext = 1;
            snprintf(ui_pk_dev_tmp[n].mnt, sizeof(ui_pk_dev_tmp[0].mnt), "%.4000s", full);
            snprintf(ui_pk_dev_tmp[n].label, sizeof(ui_pk_dev_tmp[0].label), "%.60s", de->d_name);
            n++;
        }
        closedir(d);
    }
    ui_pk_dev_tmpn = n;
    SDL_AtomicSet(&ui_pk_dev_state, 2);
    (void)arg;
    return 0;
}

static int ui_pk_mnt_op = 0;                    /* what the thread was asked to do: 0 mount, 1 unmount (for the message) */

/* arg: "m|/dev/sdb1" to mount, "u|/dev/sdb1|/media/me/DISK" to unmount */
static int ui_pk_mnt_thread(void *arg)
{
    char *spec = arg, *dev = spec + 2, *mnt, cmd[700], line[512], msg[240] = "", mp[PATH_MAX] = "";
    FILE *f;
    int ok = 0, tries, un = spec[0] == 'u';

    mnt = strchr(dev, '|');
    if (mnt)
        *mnt++ = 0;
    for (tries = 0; tries < 2 && !ok; tries++) {
        if (un && tries && (!mnt || !mnt[0] || strchr(mnt, '\'')))
            break;                              /* nothing else to try */
        if (un)
            snprintf(cmd, sizeof(cmd), tries ? "gio mount -u '%s' 2>&1" : "udisksctl unmount -b '%s' 2>&1", tries ? mnt : dev);
        else
            snprintf(cmd, sizeof(cmd), tries ? "gio mount -d '%s' 2>&1" : "udisksctl mount -b '%s' 2>&1", dev);
        if (!(f = popen(cmd, "r")))
            continue;
        while (fgets(line, sizeof(line), f)) {
            line[strcspn(line, "\n")] = 0;
            if (line[0])
                snprintf(msg, sizeof(msg), "%.230s", line);
        }
        pclose(f);
        mp[0] = 0;
        snprintf(cmd, sizeof(cmd), "lsblk -no MOUNTPOINT '%s' 2>/dev/null", dev);
        if ((f = popen(cmd, "r"))) {
            if (fgets(mp, sizeof(mp), f))
                mp[strcspn(mp, "\n")] = 0;
            pclose(f);
        }
        ok = un ? !mp[0] : mp[0] != 0;
    }
    if (ok) {
        snprintf(ui_pk_mnt_path, sizeof(ui_pk_mnt_path), "%s", un ? "" : mp);
    } else {
        const char *m = strstr(msg, "Error ");
        const char *c = m ? strchr(m, ':') : NULL;

        snprintf(ui_pk_mnt_msg, sizeof(ui_pk_mnt_msg), "%.230s", c && c[1] ? c + 2 : msg[0] ? msg : un ? "it is in use" : "it could not be mounted");
    }
    free(spec);
    SDL_AtomicSet(&ui_pk_mnt_state, ok ? 2 : 3);
    return 0;
}

static void ui_pk_dev_start(void)
{
    SDL_Thread *t;

    if (SDL_AtomicGet(&ui_pk_dev_state) != 0)
        return;
    SDL_AtomicSet(&ui_pk_dev_state, 1);
    ui_pk_dev_next = av_gettime_relative() + 5000000;
    if ((t = SDL_CreateThread(ui_pk_dev_thread, "pk-drives", NULL)))
        SDL_DetachThread(t);
    else
        SDL_AtomicSet(&ui_pk_dev_state, 0);
}

static void ui_pk_mnt_run(const UiPkDev *dv, int un)
{
    SDL_Thread *t;
    char *spec;

    if (SDL_AtomicGet(&ui_pk_mnt_state) == 1 || !dv->dev[0] || !ui_pk_devname_ok(dv->dev))
        return;
    if (un && ui_pk_under(ui_pk_dir, dv->mnt)) {        /* do not unmount the folder that is open: leave it first */
        const char *home = getenv("HOME");

        ui_pk_go(home && home[0] ? home : "/");
    }
    snprintf(ui_pk_mnt_name, sizeof(ui_pk_mnt_name), "%s", dv->label);
    snprintf(ui_pk_note, sizeof(ui_pk_note), "%s %.100s ...", un ? "Unmounting" : "Mounting", dv->label);
    ui_pk_note_until = av_gettime_relative() + 60000000;
    ui_pk_mnt_op = un;
    spec = malloc(strlen(dv->dev) + strlen(dv->mnt) + 8);
    if (!spec)
        return;
    sprintf(spec, "%c|%s|%s", un ? 'u' : 'm', dv->dev, dv->mnt);
    SDL_AtomicSet(&ui_pk_mnt_state, 1);
    if ((t = SDL_CreateThread(ui_pk_mnt_thread, "pk-mount", spec))) {
        SDL_DetachThread(t);
    } else {
        free(spec);
        SDL_AtomicSet(&ui_pk_mnt_state, 0);
    }
}

static void ui_pk_mount(const UiPkDev *dv)
{
    ui_pk_mnt_run(dv, 0);
}

/* ----- v49: the folder tree on the left. Every folder has a drop down; it is read when it is opened. ----- */
static UiPkNode *ui_pk_tn = NULL;
static int ui_pk_ntn = 0, ui_pk_ctn = 0;

static void ui_pk_tn_free(UiPkNode *n)
{
    free(n->name);
    free(n->path);
    free(n->dev);
}

static void ui_pk_tree_clear(void)
{
    int i;

    for (i = 0; i < ui_pk_ntn; i++)
        ui_pk_tn_free(&ui_pk_tn[i]);
    ui_pk_ntn = 0;
}

static int ui_pk_tn_ic = 0;                    /* v54: the icon for the next node (0 = the folder icon) */

static int ui_pk_tn_insert(int at, const char *name, const char *path, const char *dev, int depth, int kind, int grp)
{
    UiPkNode *n;

    if (ui_pk_ntn >= ui_pk_ctn) {
        int nc = ui_pk_ctn ? ui_pk_ctn * 2 : 64;
        UiPkNode *nn = realloc(ui_pk_tn, nc * sizeof(*nn));

        if (!nn)
            return 0;
        ui_pk_tn = nn;
        ui_pk_ctn = nc;
    }
    at = av_clip(at, 0, ui_pk_ntn);
    memmove(&ui_pk_tn[at + 1], &ui_pk_tn[at], (ui_pk_ntn - at) * sizeof(*ui_pk_tn));
    n = &ui_pk_tn[at];
    memset(n, 0, sizeof(*n));
    n->name = strdup(name);
    n->path = strdup(path ? path : "");
    n->dev = dev ? strdup(dev) : NULL;
    n->depth = depth;
    n->kind = kind;
    n->grp = grp;
    n->ic = ui_pk_tn_ic ? ui_pk_tn_ic : UI_IC_FOLDER;
    ui_pk_tn_ic = 0;
    n->kids = kind == 0 ? -1 : 0;
    ui_pk_ntn++;
    return 1;
}

static void ui_pk_tree_close(int i)
{
    int j = i + 1;

    if (i < 0 || i >= ui_pk_ntn)
        return;
    while (j < ui_pk_ntn && ui_pk_tn[j].kind != 2 && ui_pk_tn[j].depth > ui_pk_tn[i].depth)
        ui_pk_tn_free(&ui_pk_tn[j++]);
    memmove(&ui_pk_tn[i + 1], &ui_pk_tn[j], (ui_pk_ntn - j) * sizeof(*ui_pk_tn));
    ui_pk_ntn -= j - i - 1;
    ui_pk_tn[i].open = 0;
}

static int ui_pk_name_cmp(const void *a, const void *b)
{
    return av_strcasecmp(*(char * const *)a, *(char * const *)b);
}

static void ui_pk_tree_open(int i)
{
    DIR *d;
    struct dirent *de;
    char **names = NULL, full[PATH_MAX + 300];
    int n = 0, cap = 0, k;

    if (i < 0 || i >= ui_pk_ntn || ui_pk_tn[i].kind != 0 || !ui_pk_tn[i].path[0] || !(d = opendir(ui_pk_tn[i].path)))
        return;
    while ((de = readdir(d))) {
        int isdir = de->d_type == DT_DIR;

        if (de->d_name[0] == '.' && (!de->d_name[1] || (de->d_name[1] == '.' && !de->d_name[2])))
            continue;
        if (de->d_name[0] == '.' && !ui_pk_hidden)
            continue;
        if (!isdir && (de->d_type == DT_LNK || de->d_type == DT_UNKNOWN)) {
            struct stat st;

            snprintf(full, sizeof(full), "%s/%s", ui_pk_tn[i].path, de->d_name);
            isdir = stat(full, &st) == 0 && S_ISDIR(st.st_mode);
        }
        if (!isdir || n >= 400)
            continue;
        if (n >= cap) {
            char **nn = realloc(names, (cap ? cap * 2 : 32) * sizeof(*names));

            if (!nn)
                break;
            names = nn;
            cap = cap ? cap * 2 : 32;
        }
        names[n++] = strdup(de->d_name);
    }
    closedir(d);
    if (n > 1)
        qsort(names, n, sizeof(*names), ui_pk_name_cmp);
    ui_pk_tn[i].kids = n;
    ui_pk_tn[i].open = n > 0;
    for (k = 0; k < n; k++) {
        const char *base = ui_pk_tn[i].path;

        snprintf(full, sizeof(full), "%s%s%s", base, !strcmp(base, "/") ? "" : "/", names[k]);
        ui_pk_tn_insert(i + 1 + k, names[k], full, NULL, ui_pk_tn[i].depth + 1, 0, ui_pk_tn[i].grp);
        free(names[k]);
    }
    free(names);
}

/* v54: the tree has groups: 0 Library (Videos, Music), 1 Devices (this computer's own home, then drives), 2 Recent (off), 3 Playlists.
   A group is made again by itself, so a new drive or a new playlist does not close the drop downs of the others. */
#define UI_PK_SHOW_RECENT 0                     /* 1 = the Recent places come back, between Devices and the drives of... (they are still kept) */
#define UI_PK_SYS_NAME "System"                 /* the entry for the computer's own disk (it opens your home folder) */

static void ui_pk_tree_drop(int grp)
{
    int i;

    for (i = ui_pk_ntn - 1; i >= 0; i--)
        if (ui_pk_tn[i].grp == grp) {
            ui_pk_tn_free(&ui_pk_tn[i]);
            memmove(&ui_pk_tn[i], &ui_pk_tn[i + 1], (ui_pk_ntn - i - 1) * sizeof(*ui_pk_tn));
            ui_pk_ntn--;
        }
}

/* The groups from the top: 0 Library, 5 the Devices heading, 4 System (and what is open under it), 1 the drives, 3 Playlists, 2 Recent.
   System is a group of its own so that a drive that comes or goes does not close its drop downs. */
static int ui_pk_rank(int grp)
{
    static const int rank[6] = { 0, 3, 5, 4, 2, 1 };

    return rank[av_clip(grp, 0, 5)];
}

static int ui_pk_tree_at(int grp)               /* where the nodes of a group go: before the first node of a later group */
{
    int i;

    for (i = 0; i < ui_pk_ntn; i++)
        if (ui_pk_rank(ui_pk_tn[i].grp) > ui_pk_rank(grp))
            return i;
    return ui_pk_ntn;
}

/* The Devices part: the heading, the computer's own disk (it starts in your home folder, with the usual folders under its drop down),
   then the drives that lsblk found */
static void ui_pk_tree_devs(void)
{
    const char *home = getenv("HOME");
    int i, at, have_sys = 0;

    ui_pk_tree_drop(5);
    ui_pk_tree_drop(1);
    for (i = 0; i < ui_pk_ntn; i++)
        have_sys |= ui_pk_tn[i].grp == 4;
    at = ui_pk_tree_at(5);
    ui_pk_tn_insert(at, "Devices", "", NULL, 0, 2, 5);
    if (!have_sys && home && home[0]) {
        char real[PATH_MAX];

        at = ui_pk_tree_at(4);
        ui_pk_tn_ic = UI_IC_DISK;
        ui_pk_tn_insert(at, UI_PK_SYS_NAME, realpath(home, real) ? real : home, NULL, 0, 0, 4);
    }
    at = ui_pk_tree_at(1);
    for (i = 0; i < ui_pk_ndev; i++) {
        char real[PATH_MAX];
        const char *m = ui_pk_dev[i].mnt;

        if (m[0] && realpath(m, real))
            m = real;
        ui_pk_tn_ic = ui_pk_dev[i].ext ? UI_IC_USB : UI_IC_DISK;
        if (ui_pk_tn_insert(at, ui_pk_dev[i].label, m, ui_pk_dev[i].dev[0] ? ui_pk_dev[i].dev : NULL, 0, ui_pk_dev[i].mnt[0] ? 0 : 1, 1))
            at++;
    }
}

/* The Playlists part: every playlist, then "New playlist" */
static void ui_pk_tree_pls(void)
{
    int i, at;

    ui_pk_tree_drop(3);
    pl_list();
    at = ui_pk_tree_at(3);
    if (!ui_pk_tn_insert(at, "Playlists", "", NULL, 0, 2, 3))
        return;
    at++;
    for (i = 0; i < pl_n; i++) {
        char loc[PL_NAME + 16];

        snprintf(loc, sizeof(loc), "playlist:%.*s", PL_NAME - 1, pl_names[i]);
        ui_pk_tn_ic = UI_IC_PLAYLIST;
        if (ui_pk_tn_insert(at, pl_names[i], loc, NULL, 0, 4, 3))
            at++;
    }
    ui_pk_tn_ic = UI_IC_PLNEW;
    ui_pk_tn_insert(at, "New playlist", "", NULL, 0, 3, 3);
}

static void ui_pk_rec_load(void);
static void ui_pk_tree_recents(void);

static void ui_pk_tree_build(void)
{
    static const char * const names[] = { "Videos", "Music" };
    static const int icons[] = { UI_IC_VIDEO, UI_IC_MUSIC };
    const char *home = getenv("HOME");
    char base[PATH_MAX], real[PATH_MAX];
    int i, any = 0;

    ui_pk_tree_clear();
    for (i = 0; home && home[0] && i < 2; i++) {        /* v54: Library: only the Videos and the Music folder */
        struct stat st;

        snprintf(base, sizeof(base), "%s/%s", home, names[i]);
        if (stat(base, &st) != 0 || !S_ISDIR(st.st_mode))
            continue;
        if (!any++)
            ui_pk_tn_insert(ui_pk_ntn, "Library", "", NULL, 0, 2, 0);
        ui_pk_tn_ic = icons[i];
        ui_pk_tn_insert(ui_pk_ntn, names[i], realpath(base, real) ? real : base, NULL, 0, 0, 0);
    }
    ui_pk_rec_load();
    ui_pk_tree_recents();
    ui_pk_tree_devs();
    ui_pk_tree_pls();
}

/* ----- v51: recent places: the folders something was played or added from, newest first (kept in recent_places.txt) ----- */
#define UI_PK_NREC 6
static char *ui_pk_rec[UI_PK_NREC];
static int ui_pk_nrec = 0, ui_pk_rec_loaded = 0;

static int ui_pk_rec_file(char *out, size_t size)
{
    const char *home = getenv("HOME");

    if (!home || !home[0])
        return 0;
    snprintf(out, size, "%s/.config/ffplay-custom/recent_places.txt", home);
    return 1;
}

static void ui_pk_rec_load(void)
{
    char path[PATH_MAX + 64], line[PATH_MAX + 8];
    FILE *f;

    if (ui_pk_rec_loaded)
        return;
    ui_pk_rec_loaded = 1;
    if (!ui_pk_rec_file(path, sizeof(path)) || !(f = fopen(path, "r")))
        return;
    while (ui_pk_nrec < UI_PK_NREC && fgets(line, sizeof(line), f)) {
        line[strcspn(line, "\n")] = 0;
        if (line[0] == '/')
            ui_pk_rec[ui_pk_nrec++] = strdup(line);
    }
    fclose(f);
}

static void ui_pk_rec_save(void)
{
    char path[PATH_MAX + 64];
    FILE *f;
    int i;

    if (!ui_pk_rec_file(path, sizeof(path)) || !(f = fopen(path, "w")))
        return;
    for (i = 0; i < ui_pk_nrec; i++)
        fprintf(f, "%s\n", ui_pk_rec[i]);
    fclose(f);
}

static void ui_pk_rec_add(const char *dir)
{
    int i, at = ui_pk_nrec;

    ui_pk_rec_load();
    for (i = 0; i < ui_pk_nrec; i++)
        if (!strcmp(ui_pk_rec[i], dir)) {
            at = i;
            break;
        }
    if (at == ui_pk_nrec) {
        if (ui_pk_nrec < UI_PK_NREC)
            ui_pk_nrec++;
        else
            free(ui_pk_rec[UI_PK_NREC - 1]);
        at = ui_pk_nrec - 1;
        ui_pk_rec[at] = strdup(dir);
    }
    for (i = at; i > 0; i--) {                  /* to the front */
        char *t = ui_pk_rec[i];

        ui_pk_rec[i] = ui_pk_rec[i - 1];
        ui_pk_rec[i - 1] = t;
    }
    ui_pk_rec_save();
    ui_pk_tree_recents();
}

/* The Recent part of the tree, made again (between the places and the drives) */
static void ui_pk_tree_recents(void)
{
    int i, at;

    if (!UI_PK_SHOW_RECENT)
        return;                                 /* v54: the Library has only Videos and Music; the places are still kept in recent_places.txt */

    for (i = ui_pk_ntn - 1; i >= 0; i--)
        if (ui_pk_tn[i].grp == 2) {
            ui_pk_tn_free(&ui_pk_tn[i]);
            memmove(&ui_pk_tn[i], &ui_pk_tn[i + 1], (ui_pk_ntn - i - 1) * sizeof(*ui_pk_tn));
            ui_pk_ntn--;
        }
    for (at = 0; at < ui_pk_ntn && ui_pk_tn[at].grp != 1; at++)
        ;
    if (ui_pk_nrec > 0 && ui_pk_tn_insert(at, "Recent", "", NULL, 0, 2, 2))
        at++;
    for (i = 0; i < ui_pk_nrec; i++) {
        struct stat st;
        const char *base = strrchr(ui_pk_rec[i], '/');

        if (stat(ui_pk_rec[i], &st) != 0 || !S_ISDIR(st.st_mode))
            continue;                           /* gone */
        if (ui_pk_tn_insert(at, base && base[1] ? base + 1 : ui_pk_rec[i], ui_pk_rec[i], NULL, 0, 0, 2))
            at++;
    }
}

/* v54: a playlist was made, added to or changed: the tree shows it, and the list too if it is the one that is open */
static void ui_pk_pl_changed(const char *name)
{
    if (!ui_pk_open)
        return;
    ui_pk_tree_pls();
    if (ui_pk_pl[0] && !strcmp(ui_pk_pl, name))
        ui_pk_reload();
}

static void ui_pk_pl_renamed(const char *from, const char *to)   /* a playlist got a new name: the open one and the history follow */
{
    int i;

    if (!ui_pk_open)
        return;
    for (i = 0; i < ui_pk_hn; i++)
        if (!strncmp(ui_pk_hist[i], "playlist:", 9) && !strcmp(ui_pk_hist[i] + 9, from)) {
            char *n = malloc(strlen(to) + 10);

            if (n) {
                sprintf(n, "playlist:%s", to);
                free(ui_pk_hist[i]);
                ui_pk_hist[i] = n;
            }
        }
    if (ui_pk_pl[0] && !strcmp(ui_pk_pl, from))
        snprintf(ui_pk_pl, sizeof(ui_pk_pl), "%s", to);
    ui_pk_tree_pls();
}

static void ui_pk_pl_gone(const char *name)     /* a playlist was deleted: leave it if it was open */
{
    if (ui_pk_pl[0] && !strcmp(ui_pk_pl, name)) {
        char d[PATH_MAX];

        snprintf(d, sizeof(d), "%s", ui_pk_dir);
        ui_pk_go(d);
    }
    ui_pk_tree_pls();
}

/* Work that waits for the main loop: a new list of drives, a drive that has been mounted, and the search */
static void ui_pk_scan_tick(VideoState *is)
{
    int st;

    if (!ui_pk_open)
        return;
    if (SDL_AtomicGet(&ui_pk_dev_state) == 2) {
        if (ui_pk_dev_tmpn != ui_pk_ndev || memcmp(ui_pk_dev_tmp, ui_pk_dev, sizeof(UiPkDev) * ui_pk_ndev)) {
            memcpy(ui_pk_dev, ui_pk_dev_tmp, sizeof(UiPkDev) * ui_pk_dev_tmpn);
            ui_pk_ndev = ui_pk_dev_tmpn;
            for (st = 0; st < ui_pk_ndev; st++)         /* v54: what was found, for the log (~/.cache/ffplay-custom/log.txt) */
                av_log(NULL, AV_LOG_INFO, "ffplay-custom: drive: dev=%s label=\"%s\" mount=%s %s\n", ui_pk_dev[st].dev[0] ? ui_pk_dev[st].dev : "-",
                       ui_pk_dev[st].label, ui_pk_dev[st].mnt[0] ? ui_pk_dev[st].mnt : "-", ui_pk_dev[st].ext ? "external" : "built in");
            ui_pk_tree_devs();
            if (is)
                is->force_refresh = 1;
        }
        SDL_AtomicSet(&ui_pk_dev_state, 0);
    } else if (SDL_AtomicGet(&ui_pk_dev_state) == 0 && av_gettime_relative() > ui_pk_dev_next) {
        ui_pk_dev_start();
    }
    st = SDL_AtomicGet(&ui_pk_mnt_state);
    if (st >= 2) {
        SDL_AtomicSet(&ui_pk_mnt_state, 0);
        if (st == 2 && !ui_pk_mnt_op) {
            ui_pk_go(ui_pk_mnt_path);
            snprintf(ui_pk_note, sizeof(ui_pk_note), "%.80s is mounted", ui_pk_mnt_name);
        } else if (st == 2) {
            snprintf(ui_pk_note, sizeof(ui_pk_note), "%.80s can be unplugged now", ui_pk_mnt_name);
        } else {
            snprintf(ui_pk_note, sizeof(ui_pk_note), "Could not %s %.60s: %.100s", ui_pk_mnt_op ? "unmount" : "mount", ui_pk_mnt_name, ui_pk_mnt_msg);
        }
        if (st == 2)
            ui_pk_dev_next = 0;                 /* read the list of drives again now */
        ui_pk_note_until = av_gettime_relative() + 6000000;
        if (is)
            is->force_refresh = 1;
    }
    if (ui_pk_thumb_tick() && is)
        is->force_refresh = 1;
    if (ui_pk_scan_on) {
        ui_pk_search_tick();
        if (is)
            is->force_refresh = 1;
    }
}

/* 1 while something in the picker still moves or is being found, so the picture goes on being drawn */
static int ui_pk_busy(void)
{
    return ui_pk_open && (ui_pk_scan_on || ui_pk_goal >= 0.0 || SDL_AtomicGet(&ui_pk_mnt_state) == 1 || av_gettime_relative() < ui_pk_note_until ||
                          ui_pk_reveal || ui_pk_th_fading || ui_pk_st_run);
}

static const char *ui_pk_title(void)
{
    return ui_pk_mode == 2 ? "Add to Queue" : "Open Media";
}

static const char *ui_pk_sortname(void)
{
    if (ui_pk_pl[0])
        return "In order";                      /* v54: a playlist keeps its own order */
    return ui_pk_sortk == 1 ? "Modified" : ui_pk_sortk == 2 ? "Size" : "Name";
}

static void ui_pk_layout(int ww, int wh, UiPkLay *L)
{
    int bw = 32, bh = 32, by, wfull, wcur;

    L->p.w = FFMIN(av_clip(ww - 40, 360, 1020), ww - 8);
    L->p.h = FFMIN(av_clip(wh - 40, 300, 680), wh - 8);
    L->p.x = (ww - L->p.w) / 2;
    L->p.y = FFMAX((wh - L->p.h) / 2, 4);
    L->side_on = L->p.w >= 660;
    L->sbox_on = ui_pk_filter[0] || ui_pk_search_on;
    L->top.x = L->p.x;
    L->top.y = L->p.y;
    L->top.w = L->p.w;
    L->top.h = UI_PK_TOP;
    L->side.x = L->p.x;
    L->side.y = L->p.y + UI_PK_TOP;
    L->side.w = L->side_on ? UI_PK_SIDE : 0;
    L->side.h = L->p.h - UI_PK_TOP - UI_PK_FOOT;
    L->list.x = L->p.x + L->side.w;
    L->list.y = L->p.y;                         /* v90c: the list runs up under the header; its rows scroll behind the pills */
    L->list.w = L->p.w - L->side.w;
    L->list.h = L->p.h - UI_PK_FOOT;

    by = L->p.y + (UI_PK_TOP - bh) / 2;
    L->navb.x = L->list.x + 12;                 /* v90c: back, forward and up share one pill */
    L->navb.y = by;
    L->navb.w = 3 * bw + 2 * 2 + 8;
    L->navb.h = bh;
    L->back.x = L->navb.x + 4;
    L->fwd.x = L->back.x + bw + 2;
    L->upb.x = L->fwd.x + bw + 2;
    L->back.y = L->fwd.y = L->upb.y = by;
    L->back.w = L->fwd.w = L->upb.w = bw;
    L->back.h = L->fwd.h = L->upb.h = bh;
    L->closeb.x = L->p.x + L->p.w - 14 - bw;    /* the pills on the right, each on its own */
    L->srchb.x = L->closeb.x - 8 - bw;
    L->gridb.x = L->srchb.x - 8 - bw;
    L->closeb.y = L->srchb.y = L->gridb.y = by;
    L->closeb.w = L->srchb.w = L->gridb.w = bw;
    L->closeb.h = L->srchb.h = L->gridb.h = bh;
    L->sort_on = L->p.w >= 560;
    L->sortb.w = ui_text_width("Modified", 15) + 44;
    L->sortb.h = bh;
    L->sortb.y = by;
    L->sortb.x = L->gridb.x - 8 - L->sortb.w;
    L->title_on = L->side_on;                   /* the title belongs to the folder tree's header */
    L->crumbs.x = L->navb.x + L->navb.w + 8;
    L->crumbs.y = by;
    L->crumbs.h = bh;
    L->crumbs.w = (L->sort_on ? L->sortb.x : L->gridb.x) - 8 - L->crumbs.x;
    wfull = FFMAX(FFMIN(L->srchb.x + bw - L->crumbs.x, 520), bw);       /* the search pill grows to the left, over the path */
    wcur = bw + (int)((wfull - bw) * ui_pk_st + 0.5);
    L->sfull = wfull;
    L->sbox.x = L->srchb.x + bw - wcur;
    L->sbox.y = by;
    L->sbox.w = wcur;
    L->sbox.h = bh;
    L->sxb = L->srchb;                          /* the x sits where the search button was */

    L->ok.w = ui_pk_mode == 0 ? (L->p.w >= 740 ? 150 : 132) : 124;   /* v55: "Play selected" fits */
    L->ok.h = 38;
    L->ok.x = L->p.x + L->p.w - 20 - L->ok.w;
    L->ok.y = L->p.y + L->p.h - UI_PK_FOOT + (UI_PK_FOOT - 38) / 2;
    L->extra = L->ok;
    L->extra.w = ui_pk_mode == 0 ? (L->p.w >= 740 ? 132 : 92) :
                 ui_pk_mode == 2 ? (L->p.w >= 740 ? 150 : 96) : 104;
    L->extra.x = L->ok.x - 10 - L->extra.w;
    L->tog = L->p.w >= 900;
    L->all.x = L->p.x + 20 + 330;
    L->all.y = L->ok.y;
    L->all.w = ui_text_width("All files: Off", 15) + 10;
    L->all.h = 38;
    L->hid = L->all;
    L->hid.x = L->all.x + L->all.w + 14;
    L->hid.w = ui_text_width("Hidden: Off", 15) + 10;
}

static int ui_pk_ticked(int64_t *bytes)
{
    int i, n = 0;

    if (bytes)
        *bytes = 0;
    for (i = 0; i < ui_pk_n; i++)
        if (ui_pk_e[i].sel) {
            n++;
            if (bytes)
                *bytes += ui_pk_e[i].size;
        }
    for (i = 0; i < ui_pk_nx; i++)
        if (ui_pk_x[i].sel) {
            n++;
            if (bytes)
                *bytes += ui_pk_x[i].size;
        }
    return n;
}

static void ui_pk_send(VideoState *is, char what, const char *path)
{
    struct stat st;

    (void)is;
    ui_inbox_send(what, path);
    if ((what == 'o' || what == 'a') && stat(path, &st) == 0) {         /* v51: the folder it came from is a recent place */
        char dir[PATH_MAX + 300], *slash;

        snprintf(dir, sizeof(dir), "%s", path);
        if (!S_ISDIR(st.st_mode) && (slash = strrchr(dir, '/')))
            slash[slash == dir ? 1 : 0] = 0;
        ui_pk_rec_add(dir);
    }
}

static int ui_pk_ds_cmp(const void *a, const void *b)
{
    const UiPkEnt *x = a, *y = b;
    int c = 0;

    if (ui_pk_sortk == 1 && x->mtime != y->mtime)
        c = x->mtime < y->mtime ? -1 : 1;
    else if (ui_pk_sortk == 2 && x->size != y->size)
        c = x->size < y->size ? -1 : 1;
    if (c)
        return ui_pk_desc ? -c : c;
    c = natural_cmp(x->name, y->name);
    return ui_pk_sortk == 0 && ui_pk_desc ? -c : c;
}

/* v60: a folder plays (or is added) in the order the picker shows it: by Name, Modified or Size, up or down. By Name from A to Z the
   player already adds a folder in that order, so that is left to it. */
static void ui_pk_send_dir(VideoState *is, char what, const char *dir)
{
    struct stat st;
    DIR *d;
    struct dirent *e;
    UiPkEnt *v = NULL, *bigger;
    int n = 0, cap = 0, i;
    char full[PATH_MAX + 300];

    if ((ui_pk_sortk == 0 && !ui_pk_desc) || stat(dir, &st) != 0 || !S_ISDIR(st.st_mode) || !(d = opendir(dir))) {
        ui_pk_send(is, what, dir);
        return;
    }
    while ((e = readdir(d))) {
        if (e->d_name[0] == '.' || !is_media_file(e->d_name))
            continue;
        snprintf(full, sizeof(full), "%s/%s", dir, e->d_name);
        if (stat(full, &st) != 0 || !S_ISREG(st.st_mode))
            continue;
        if (n >= cap) {
            bigger = realloc(v, (size_t)(cap ? cap * 2 : 64) * sizeof(*v));
            if (!bigger)
                break;
            v = bigger;
            cap = cap ? cap * 2 : 64;
        }
        memset(&v[n], 0, sizeof(v[n]));
        v[n].name = av_strdup(e->d_name);
        if (!v[n].name)
            break;
        v[n].size = st.st_size;
        v[n].mtime = st.st_mtime;
        n++;
    }
    closedir(d);
    if (n <= 0) {
        free(v);
        ui_pk_send(is, what, dir);
        return;
    }
    qsort(v, n, sizeof(*v), ui_pk_ds_cmp);
    for (i = 0; i < n; i++) {
        snprintf(full, sizeof(full), "%s/%s", dir, v[i].name);
        if (!i)
            ui_pk_send(is, what, full);         /* the first one starts it (and is remembered as a recent place) */
        else
            ui_inbox_send('a', full);           /* the rest follow in the order they were sorted in */
        av_free(v[i].name);
    }
    free(v);
}

/* A file is sent as it is, a folder in the order the picker shows */
static void ui_pk_send_path(VideoState *is, char what, const char *path)
{
    struct stat st;

    if (stat(path, &st) == 0 && S_ISDIR(st.st_mode))
        ui_pk_send_dir(is, what, path);
    else
        ui_pk_send(is, what, path);
}

static int ui_pk_ord_cmp(const void *a, const void *b)
{
    const UiPkEnt *x = *(UiPkEnt * const *)a, *y = *(UiPkEnt * const *)b;

    return x->ord - y->ord;
}

/* Play or add all ticked files, in the order they were ticked (v52) */
static void ui_pk_send_selected(VideoState *is, char what)
{
    UiPkEnt **v = NULL;
    int n = 0, i, cap = ui_pk_n + ui_pk_nx;
    char path[PATH_MAX + 300];

    if (!cap)
        return;
    if (!(v = calloc(cap, sizeof(*v))))
        return;
    for (i = 0; i < ui_pk_n; i++)
        if (ui_pk_e[i].sel)
            v[n++] = &ui_pk_e[i];
    for (i = 0; i < ui_pk_nx; i++)
        if (ui_pk_x[i].sel)
            v[n++] = &ui_pk_x[i];
    if (n > 1)
        qsort(v, n, sizeof(*v), ui_pk_ord_cmp);
    for (i = 0; i < n; i++) {
        ui_pk_path_of(v[i], path, sizeof(path));
        ui_pk_send(is, i ? 'a' : (what == 'o' ? 'o' : 'a'), path);
    }
    free(v);
    if (n)
        ui_pk_close(is);
}

/* v54: every file of a playlist: 'o' plays it from the first one, 'a' adds them all to the queue */
static void ui_pk_send_playlist(VideoState *is, char what, const char *name)
{
    char **v = NULL;
    int n = pl_load(name, &v), i, sent = 0;

    for (i = 0; i < n; i++) {
        struct stat st;

        if (stat(v[i], &st) != 0 || !S_ISREG(st.st_mode))
            continue;
        ui_pk_send(is, !sent && what == 'o' ? 'o' : 'a', v[i]);
        sent++;
    }
    pl_free(v, n);
    snprintf(ui_pk_note, sizeof(ui_pk_note), sent ? (what == 'o' ? "Playing the playlist: %.100s" : "Added the playlist: %.100s") : "Nothing to play in: %.100s", name);
    ui_pk_note_until = av_gettime_relative() + 2500000;
}

static void ui_pk_enter(const UiPkEnt *e)       /* go into a folder */
{
    char path[PATH_MAX + 300];

    ui_pk_path_of(e, path, sizeof(path));
    ui_pk_go(path);
}

/* v55: the main button (right end of the foot).
   Open Media: "Play" for a chosen file, "Play folder" for a chosen folder or, with nothing chosen, the folder you are in,
   "Play selected" for a ticked set, "Play playlist" inside a playlist when no song is chosen.
   Add to Queue: "Add", in the order the files were ticked. */
static void ui_pk_do_ok(VideoState *is)
{
    char path[PATH_MAX + 300];
    UiPkEnt *e = ui_pk_cur_ent();

    if (ui_pk_ticked(NULL) > 0) {
        ui_pk_send_selected(is, ui_pk_mode == 2 ? 'a' : 'o');
        return;
    }
    if (ui_pk_mode == 2) {
        if (e && !e->dir) {
            ui_pk_path_of(e, path, sizeof(path));
            ui_pk_send(is, 'a', path);
            ui_pk_close(is);
        }
        return;
    }
    if (!e || !ui_pk_touched) {                 /* v55: nothing chosen yet: the whole folder (or playlist) */
        if (ui_pk_pl[0]) {
            ui_pk_send_playlist(is, 'o', ui_pk_pl);
            ui_pk_close(is);
        } else if (ui_pk_nrw > 0) {
            ui_pk_send_dir(is, 'o', ui_pk_dir);     /* v60: in the order the folder is sorted in here */
            ui_pk_close(is);
        }
        return;
    }
    ui_pk_path_of(e, path, sizeof(path));
    ui_pk_send_path(is, 'o', path);             /* a folder plays everything in it (v60: in the order it is sorted in) */
    ui_pk_close(is);
}

/* The button before the play button: "Add this folder" in Add to Queue, "Play playlist" in a playlist when a song is chosen (v55: no more "Open folder") */
static void ui_pk_do_extra(VideoState *is)
{
    char path[PATH_MAX + 300];
    UiPkEnt *e = ui_pk_cur_ent();

    if (ui_pk_mode == 0 && !(ui_pk_pl[0] && ui_pk_touched && e && !ui_pk_ticked(NULL)))
        return;                                 /* v55: the empty space where the button is not drawn */
    if (ui_pk_pl[0] && !(e && e->dir)) {        /* v54: in a playlist this button is for the whole playlist */
        ui_pk_send_playlist(is, ui_pk_mode == 2 ? 'a' : 'o', ui_pk_pl);
        ui_pk_close(is);
    } else if (ui_pk_mode == 2) {
        if (e && e->dir && ui_pk_touched)
            ui_pk_path_of(e, path, sizeof(path));
        else
            snprintf(path, sizeof(path), "%s", ui_pk_dir);
        ui_pk_send_path(is, 'a', path);         /* v60 */
        ui_pk_close(is);
    }
}

/* Enter, or a double click: a folder is entered, a file is played (or added) */
static void ui_pk_activate(VideoState *is)
{
    UiPkEnt *e = ui_pk_cur_ent();

    if (!e)
        return;
    if (e->dir) {
        ui_pk_enter(e);
    } else {
        ui_pk_touched = 1;                      /* v55: Enter on the highlighted file plays that file, not the folder */
        ui_pk_do_ok(is);
    }
}

static void ui_pk_tick_row(int row)
{
    UiPkEnt *e = ui_pk_ent(row);

    if (!e || e->dir)
        return;
    e->sel = !e->sel;
    if (e->sel) {
        if (!e->ord)
            e->ord = ++ui_pk_sel_seq;           /* the order chosen, kept across sorts and searches */
    } else {
        e->ord = 0;
    }
}

/* ----- the menus: a row (right click: Play now, Play next, Add to queue; a folder: Open folder, Play folder, ...) and Sort ----- */
enum { UI_PK_A_PLAY, UI_PK_A_ADD, UI_PK_A_ENTER, UI_PK_A_NEXT, UI_PK_A_PL, UI_PK_A_RMPL, UI_PK_A_PLPLAY, UI_PK_A_PLADD, UI_PK_A_PLDEL,
       UI_PK_A_PLREN, UI_PK_A_SORT = 10 };
static int ui_pk_cm_kind = 0, ui_pk_cm_x = 0, ui_pk_cm_y = 0, ui_pk_cm_n = 0, ui_pk_cm_hot = -1, ui_pk_cm_w = 230;
static int ui_pk_cm_act[6];
static char ui_pk_cm_lab[6][32], ui_pk_cm_path[PATH_MAX + 300], ui_pk_cm_nm[200];
static int ui_pk_cm_multi = 0, ui_pk_cm_arm = 0;        /* v54: the menu is for all ticked files; a playlist waits for a second click to be deleted */

static SDL_Rect ui_pk_cm_rect(void)
{
    SDL_Rect r;
    int ww, wh;

    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    r.w = ui_pk_cm_w;
    r.h = ui_pk_cm_n * 36 + 12;
    r.x = av_clip(ui_pk_cm_x, 4, FFMAX(ww - r.w - 4, 4));
    r.y = av_clip(ui_pk_cm_y, 4, FFMAX(wh - r.h - 4, 4));
    return r;
}

static void ui_pk_cm_item(const char *label, int act)
{
    snprintf(ui_pk_cm_lab[ui_pk_cm_n], 32, "%s", label);
    ui_pk_cm_act[ui_pk_cm_n++] = act;
}

/* v54: the ticked files, in the order they were ticked, go to the playlist chooser */
static void ui_pk_ticked_to_apl(void)
{
    UiPkEnt **v;
    int n = 0, i, cap = ui_pk_n + ui_pk_nx;
    char path[PATH_MAX + 300];

    if (!cap || !(v = calloc(cap, sizeof(*v))))
        return;
    for (i = 0; i < ui_pk_n; i++)
        if (ui_pk_e[i].sel)
            v[n++] = &ui_pk_e[i];
    for (i = 0; i < ui_pk_nx; i++)
        if (ui_pk_x[i].sel)
            v[n++] = &ui_pk_x[i];
    if (n > 1)
        qsort(v, n, sizeof(*v), ui_pk_ord_cmp);
    for (i = 0; i < n; i++) {
        ui_pk_path_of(v[i], path, sizeof(path));
        ui_apl_add_path(path);
    }
    free(v);
}

static void ui_pk_cm_start_pl(const char *name, int x, int y)   /* v54: right click on a playlist in the tree */
{
    snprintf(ui_pk_cm_nm, sizeof(ui_pk_cm_nm), "%s", name);
    ui_pk_cm_path[0] = 0;
    ui_pk_cm_kind = 2;
    ui_pk_cm_w = 250;
    ui_pk_cm_x = x;
    ui_pk_cm_y = y;
    ui_pk_cm_n = 0;
    ui_pk_cm_hot = -1;
    ui_pk_cm_arm = 0;
    ui_pk_cm_item("Play playlist", UI_PK_A_PLPLAY);
    ui_pk_cm_item("Add playlist to queue", UI_PK_A_PLADD);
    ui_pk_cm_item("Rename playlist", UI_PK_A_PLREN);
    ui_pk_cm_item("Delete playlist", UI_PK_A_PLDEL);
    ui_pk_cm_open = 1;
}

static void ui_pk_cm_start(int row, int x, int y)
{
    UiPkEnt *e = ui_pk_ent(row);

    if (!e)
        return;
    ui_pk_path_of(e, ui_pk_cm_path, sizeof(ui_pk_cm_path));
    snprintf(ui_pk_cm_nm, sizeof(ui_pk_cm_nm), "%s", e->name);
    ui_pk_cm_kind = 0;
    ui_pk_cm_w = 250;
    ui_pk_cm_x = x;
    ui_pk_cm_y = y;
    ui_pk_cm_n = 0;
    ui_pk_cm_hot = -1;
    ui_pk_cm_arm = 0;
    ui_pk_cm_multi = e->sel && ui_pk_ticked(NULL) > 1;
    if (e->dir) {
        ui_pk_cm_item("Open folder", UI_PK_A_ENTER);
        ui_pk_cm_item("Play folder", UI_PK_A_PLAY);
        ui_pk_cm_item("Play folder next", UI_PK_A_NEXT);
        ui_pk_cm_item("Add folder to queue", UI_PK_A_ADD);
        ui_pk_cm_item("Add folder to playlist", UI_PK_A_PL);
    } else {
        ui_pk_cm_item("Play now", UI_PK_A_PLAY);
        ui_pk_cm_item("Play next", UI_PK_A_NEXT);
        ui_pk_cm_item("Add to queue", UI_PK_A_ADD);
        ui_pk_cm_item(ui_pk_cm_multi ? "Add selected to playlist" : "Add to playlist", UI_PK_A_PL);
        if (ui_pk_pl[0])
            ui_pk_cm_item("Remove from playlist", UI_PK_A_RMPL);
    }
    ui_pk_cur = row;
    ui_pk_touched = 1;
    ui_pk_cm_open = 1;
}

static void ui_pk_sort_menu(const UiPkLay *L)
{
    ui_pk_cm_kind = 1;
    ui_pk_cm_w = 180;
    ui_pk_cm_x = L->sortb.x + L->sortb.w - ui_pk_cm_w;
    ui_pk_cm_y = L->sortb.y + L->sortb.h + 4;
    ui_pk_cm_n = 0;
    ui_pk_cm_hot = -1;
    ui_pk_cm_item("Name", UI_PK_A_SORT);
    ui_pk_cm_item("Modified", UI_PK_A_SORT + 1);
    ui_pk_cm_item("Size", UI_PK_A_SORT + 2);
    ui_pk_cm_open = 1;
}

static void ui_pk_set_sort(int k)
{
    if (k == ui_pk_sortk) {
        ui_pk_desc = !ui_pk_desc;               /* the one that is on: the other way round */
    } else {
        ui_pk_sortk = k;
        ui_pk_desc = k != 0;                    /* the newest and the biggest first, names from A */
    }
    cfg_pk_sort = ui_pk_sortk;
    cfg_pk_desc = ui_pk_desc;
    settings_save();
    ui_pk_resort();
}

static void ui_pk_cm_do(VideoState *is, int act)
{
    char name[sizeof(ui_pk_cm_nm)];

    ui_pk_cm_open = 0;
    if (act >= UI_PK_A_SORT) {
        ui_pk_set_sort(act - UI_PK_A_SORT);
        return;
    }
    snprintf(name, sizeof(name), "%s", ui_pk_cm_nm);
    if (act == UI_PK_A_ENTER) {
        ui_pk_go(ui_pk_cm_path);
    } else if (act == UI_PK_A_PLAY) {
        ui_pk_send_path(is, 'o', ui_pk_cm_path);    /* v60 */
        ui_pk_close(is);
    } else if (act == UI_PK_A_NEXT) {           /* v48: the picker stays open, like for Add */
        ui_pk_send(is, 'n', ui_pk_cm_path);
        snprintf(ui_pk_note, sizeof(ui_pk_note), "Plays next: %.120s", name);
        ui_pk_note_until = av_gettime_relative() + 2500000;
    } else if (act == UI_PK_A_PL) {             /* v54: the chooser opens where the menu was */
        ui_apl_begin();
        if (ui_pk_cm_multi)
            ui_pk_ticked_to_apl();
        else
            ui_apl_add_path(ui_pk_cm_path);
        ui_apl_show(ui_pk_cm_x, ui_pk_cm_y);
    } else if (act == UI_PK_A_RMPL) {
        if (pl_remove_path(ui_pk_pl, ui_pk_cm_path))
            snprintf(ui_pk_note, sizeof(ui_pk_note), "Removed from the playlist: %.100s", name);
        ui_pk_note_until = av_gettime_relative() + 2500000;
        ui_pk_pl_changed(ui_pk_pl);
    } else if (act == UI_PK_A_PLPLAY || act == UI_PK_A_PLADD) {
        ui_pk_send_playlist(is, act == UI_PK_A_PLPLAY ? 'o' : 'a', name);
        if (act == UI_PK_A_PLPLAY)
            ui_pk_close(is);
    } else if (act == UI_PK_A_PLREN) {
        ui_apl_rename(name, ui_pk_cm_x, ui_pk_cm_y);
    } else if (act == UI_PK_A_PLDEL) {
        if (!ui_pk_cm_arm) {                    /* the first click asks again: nothing is deleted by accident */
            ui_pk_cm_arm = 1;
            snprintf(ui_pk_cm_lab[3], sizeof(ui_pk_cm_lab[3]), "Click again to delete");
            ui_pk_cm_open = 1;
        } else {
            if (pl_delete(name))
                snprintf(ui_pk_note, sizeof(ui_pk_note), "Deleted the playlist: %.100s", name);
            ui_pk_note_until = av_gettime_relative() + 2500000;
            ui_pk_pl_gone(name);
        }
    } else {
        ui_pk_send_path(is, 'a', ui_pk_cm_path);    /* the picker stays open: more can be added (v60: a folder in its sorted order) */
        snprintf(ui_pk_note, sizeof(ui_pk_note), "Added: %.120s", name);
        ui_pk_note_until = av_gettime_relative() + 2500000;
    }
}

static void ui_pk_cm_draw(void)
{
    SDL_Rect r;
    int i;

    if (!ui_pk_cm_open)
        return;
    r = ui_pk_cm_rect();
    ui_glass(&r, 16);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    for (i = 0; i < ui_pk_cm_n; i++) {
        SDL_Rect row = { r.x + 6, r.y + 6 + i * 36, r.w - 12, 34 };
        int on = ui_pk_cm_kind == 1 && ui_pk_cm_act[i] - UI_PK_A_SORT == ui_pk_sortk;

        if (i == ui_pk_cm_hot) {
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 34);
            ui_pill(&row);
        }
        ui_label(row.x + 14, row.y + row.h / 2, ui_pk_cm_lab[i], 16, 245, 245, 245, i == ui_pk_cm_hot || on ? 255 : 215);
        if (on)
            ui_icon(ui_pk_desc ? UI_IC_ARW_D : UI_IC_ARW_U, row.x + row.w - 28, row.y + row.h / 2, 16, av_clip(cfg_bar_r + 70, 0, 255),
                    av_clip(cfg_bar_g + 70, 0, 255), av_clip(cfg_bar_b + 70, 0, 255), 255);
    }
}

static int ui_pk_in(const SDL_Rect *r, int x, int y)
{
    return x >= r->x && x < r->x + r->w && y >= r->y && y < r->y + r->h;
}

static void ui_pk_button(const SDL_Rect *r, const char *label, int hot, int primary, int enabled)
{
    int play = primary && strstr(label, "Play") == label;   /* v52: a play triangle like the one on a video's button */

    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    if (primary)
        SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r, 0, 255), av_clip(cfg_bar_g, 0, 255), av_clip(cfg_bar_b, 0, 255),
                               !enabled ? 110 : hot ? 255 : 215);
    else
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, !enabled ? 14 : hot ? 60 : 30);
    ui_pill(r);
    ui_label_c(r->x + r->w / 2 + (play && r->w >= 150 ? 11 : 0), r->y + r->h / 2, label, 16, 245, 245, 245, enabled ? 255 : 120);
    if (play && r->w >= 150)
        ui_icon(UI_IC_PLAY, r->x + 11, r->y + r->h / 2, 18, 245, 245, 245, enabled ? 255 : 120);
}

/* A round button with an icon in the top bar */
static void ui_pk_ibtn(const SDL_Rect *r, int icon, int hot, int on, int alpha)
{
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    if (on) {
        SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r, 0, 255), av_clip(cfg_bar_g, 0, 255), av_clip(cfg_bar_b, 0, 255), 110);
        ui_pill(r);
    } else if (hot && alpha > 120) {
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 32);
        ui_pill(r);
    }
    ui_icon(icon, r->x + (r->w - 20) / 2, r->y + r->h / 2, 20, 245, 245, 245, alpha);
}

/* The text of the foot: how many items are here, or what is selected and how big it is */
static void ui_pk_status(char *out, size_t size, int maxw)
{
    int64_t bytes;
    int nt = ui_pk_ticked(&bytes), i, res = 0;
    UiPkEnt *e = ui_pk_touched ? ui_pk_cur_ent() : NULL;
    char sz[40], nm[PATH_MAX];

    if (ui_pk_filter[0]) {
        for (i = 0; i < ui_pk_nrw; i++)
            res += ui_pk_rw[i].kind != 2;
        snprintf(out, size, "%d result%s%s", res, res == 1 ? "" : "s", ui_pk_scan_on ? ", still looking ..." : "");
    } else if (nt > 0) {
        ui_pk_size_str(bytes, sz, sizeof(sz));
        snprintf(out, size, "%d selected (%s)", nt, sz);
    } else if (e) {
        if (e->dir) {
            if (e->count < 0) {
                char path[PATH_MAX + 300];

                ui_pk_path_of(e, path, sizeof(path));
                e->count = ui_pk_count_dir(path);
            }
            snprintf(sz, sizeof(sz), "%d item%s", e->count, e->count == 1 ? "" : "s");
        } else {
            ui_pk_size_str(e->size, sz, sizeof(sz));
        }
        snprintf(nm, sizeof(nm), "%s", e->name);
        ui_fit_text(nm, 15, FFMAX(maxw - ui_text_width(" selected (000.0 kB)", 15) - 10, 40));
        snprintf(out, size, "\"%s\" selected (%s)", nm, sz);
    } else {
        snprintf(out, size, "%d item%s", ui_pk_n, ui_pk_n == 1 ? "" : "s");
    }
    ui_fit_text(out, 15, maxw);
}

static void ui_pk_loc_str(const UiPkEnt *e, char *out, size_t size)   /* the folder of a search result, with ~ for the home folder */
{
    const char *home = getenv("HOME"), *w = e->where ? e->where : ui_pk_dir;
    size_t hl = home ? strlen(home) : 0;

    if (hl > 1 && !strncmp(w, home, hl) && (w[hl] == '/' || !w[hl]))
        snprintf(out, size, "~%s", w + hl);
    else
        snprintf(out, size, "%s", w);
}

static int ui_pk_first_vis(void)                /* the first row that is (partly) in view */
{
    int lo = 0, hi = ui_pk_nrw;

    while (lo < hi) {
        int mid = (lo + hi) / 2;

        if (ui_pk_rw[mid].r.y + ui_pk_rw[mid].r.h > (int)ui_pk_sc)
            hi = mid;
        else
            lo = mid + 1;
    }
    return lo;
}

/* v90b: the scroll bar of the list: the zone where it can be taken, and its thumb */
static void ui_pk_sb_geom(const UiPkLay *L, SDL_Rect *tr, SDL_Rect *th)
{
    tr->x = L->list.x + L->list.w - UI_SB_HIT;
    tr->y = L->list.y + UI_PK_TOP;              /* v90c: under the header */
    tr->w = UI_SB_HIT;
    tr->h = L->list.h - UI_PK_TOP - 4;
    *th = *tr;
    th->h = FFMIN(FFMAX(tr->h * L->list.h / FFMAX(ui_pk_content_h, 1), 28), tr->h);
    th->y = tr->y + (int)((tr->h - th->h) * (ui_pk_content_h > L->list.h ? ui_pk_sc / (ui_pk_content_h - L->list.h) : 0.0) + 0.5);
}

static void ui_pk_sb_to(const UiPkLay *L, int y)
{
    SDL_Rect tr, th;
    double f;

    ui_pk_sb_geom(L, &tr, &th);
    if (tr.h - th.h <= 0)
        return;
    f = av_clipd((double)(y - ui_pk_sbgrab - tr.y) / (tr.h - th.h), 0.0, 1.0);
    ui_pk_goal = -1.0;
    ui_pk_sc = f * ui_pk_maxsc(L);
}

static void ui_pk_draw(void)
{
    UiPkLay L;
    SDL_Rect r, clip;
    char buf[PATH_MAX + 96], tmp[PATH_MAX + 96];
    int ww, wh, i, mx = 0, my = 0, x, cy, cols_size, cols_mod, cols_loc, ar, ag, ab, selecting;
    int64_t cbud;
    time_t now = time(NULL);

    if (!ui_pk_open)
        return;
    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    {                                           /* v90c: the search pill grows out of its button (and goes back into it) */
        static int64_t sl = 0;
        int64_t sn = av_gettime_relative();
        double sdt = sn - sl > 100000 ? 0.016 : (sn - sl) / 1000000.0, stg = (ui_pk_filter[0] || ui_pk_search_on) ? 1.0 : 0.0;

        sl = sn;
        ui_pk_st += (stg - ui_pk_st) * (1.0 - exp(-sdt / 0.055));
        ui_pk_st_run = fabs(stg - ui_pk_st) >= 0.004;
        if (!ui_pk_st_run)
            ui_pk_st = stg;
    }
    ui_pk_layout(ww, wh, &L);
    ui_pk_relayout(&L);
    ui_pk_clamp_scroll(&L);
    if (ui_pk_reveal) {
        ui_pk_reveal = 0;
        ui_pk_show_cursor(&L);
        ui_pk_clamp_scroll(&L);
    }
    {                                           /* v48: smooth scrolling, like the list queue */
        static int64_t last = 0;
        static double prev = -1.0;
        int64_t tnow = av_gettime_relative();
        double dt = tnow - last > 100000 ? 0.016 : (tnow - last) / 1000000.0;

        last = tnow;
        if (ui_pk_goal >= 0.0 && ui_pk_sc != prev)
            ui_pk_goal = -1.0;                  /* a key, a click or a new folder moved the list: let it be */
        if (ui_pk_goal >= 0.0) {
            ui_pk_sc += (ui_pk_goal - ui_pk_sc) * (1.0 - exp(-dt / 0.08));
            if (fabs(ui_pk_goal - ui_pk_sc) < 0.5) {
                ui_pk_sc = ui_pk_goal;
                ui_pk_goal = -1.0;
            }
        }
        prev = ui_pk_sc;
    }
    ar = av_clip(cfg_bar_r, 0, 255);
    ag = av_clip(cfg_bar_g, 0, 255);
    ab = av_clip(cfg_bar_b, 0, 255);
    ui_glass(&L.p, 28);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_GetMouseState(&mx, &my);
    if (ui_pk_cm_open)
        mx = my = -1000;                        /* the menu has the mouse: nothing under it lights up */

    /* ---- the folder tree ---- */
    if (L.side_on) {
        double smax = FFMAX(0.0, ui_pk_ntn * (double)UI_PK_TROW + 12 - L.side.h);

        ui_pk_ssc = av_clipd(ui_pk_ssc, 0.0, smax);
        {                                       /* v90c: the tree's pane starts at the top of the panel: its header holds the title */
            SDL_Rect pc = { L.p.x, L.p.y, L.side.w, L.side.h + UI_PK_TOP }, pb = { L.p.x, L.p.y, L.side.w + 60, L.side.h + UI_PK_TOP + 60 };

            SDL_SetRenderDrawColor(renderer, 0, 0, 0, 55);
            SDL_RenderSetClipRect(renderer, &pc);
            ui_rr_fill(&pb, (int)(28 * ui_round_k()));      /* its top left corner follows the panel's */
            SDL_RenderSetClipRect(renderer, NULL);
        }
        clip = L.side;
        SDL_RenderSetClipRect(renderer, &clip);
        for (i = 0; i < ui_pk_ntn; i++) {
            UiPkNode *nd = &ui_pk_tn[i];
            int ry = L.side.y + 6 + i * UI_PK_TROW - (int)ui_pk_ssc, ix, on, mounted = nd->kind == 0 || nd->kind == 3 || nd->kind == 4;

            if (ry + UI_PK_TROW < L.side.y || ry > L.side.y + L.side.h)
                continue;
            ix = L.side.x + 10 + nd->depth * 14;
            if (nd->kind == 2) {                /* the heading */
                ui_label(L.side.x + 18, ry + UI_PK_TROW / 2 + 4, nd->name, 13, 150, 150, 150, 255);
                continue;
            }
            on = mounted && nd->path[0] && !strcmp(nd->path, ui_pk_loc_now());
            r.x = L.side.x + 6;
            r.y = ry + 1;
            r.w = L.side.w - 12;
            r.h = UI_PK_TROW - 2;
            if (on || i == ui_pk_hnode) {
                SDL_SetRenderDrawColor(renderer, on ? ar : 255, on ? ag : 255, on ? ab : 255, on ? 90 : 28);
                ui_pill(&r);
            }
            if (mounted && nd->kids != 0)
                ui_icon(nd->open ? UI_IC_TRI_D : UI_IC_TRI_R, ix, ry + UI_PK_TROW / 2, 14, 190, 190, 190, 255);      /* v54: a solid arrow head */
            ui_icon(nd->ic, ix + 17, ry + UI_PK_TROW / 2, 18, 245, 245, 245, mounted ? (on ? 255 : 210) : 120);
            snprintf(tmp, sizeof(tmp), "%s", nd->name);
            ui_fit_text(tmp, 15, L.side.w - (ix - L.side.x) - 18 - 34 - (nd->kind == 1 ? 50 : 0) - (nd->grp == 1 && nd->dev && nd->kind == 0 && nd->depth == 0 ? 30 : 0));
            ui_label(ix + 40, ry + UI_PK_TROW / 2, tmp, 15, 245, 245, 245, mounted ? (on ? 255 : 220) : 150);
            if (nd->grp == 1 && nd->dev && nd->kind == 0 && nd->depth == 0)         /* v51: a mounted drive can be unmounted */
                ui_icon(UI_IC_EJECT, L.side.x + L.side.w - 32, ry + UI_PK_TROW / 2, 16, 245, 245, 245, i == ui_pk_hnode ? 255 : 110);
            if (nd->kind == 1)
                ui_label(L.side.x + L.side.w - 14 - ui_text_width("Mount", 12), ry + UI_PK_TROW / 2, "Mount", 12, 170, 170, 170,
                         i == ui_pk_hnode ? 255 : 150);
        }
        SDL_RenderSetClipRect(renderer, NULL);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 26);
        SDL_RenderDrawLine(renderer, L.side.x + L.side.w, L.p.y + 14, L.side.x + L.side.w, L.side.y + L.side.h);
    }

    /* ---- the list, or the grid ---- */
    clip = L.list;
    clip.y += 10;                               /* v90c: not into the round corner */
    clip.h -= 10;
    SDL_RenderSetClipRect(renderer, &clip);
    cols_size = L.list.w >= 420;
    cols_mod = L.list.w >= 640 && !ui_pk_filter[0];
    cols_loc = L.list.w >= 560 && ui_pk_filter[0];
    cbud = av_gettime_relative() + 3000;
    selecting = ui_pk_mode == 2 || ui_pk_ticked(NULL) > 0;    /* v52: a tick box appears once files are ticked */
    ui_pk_thumb_begin();
    for (i = ui_pk_first_vis(); i < ui_pk_nrw; i++) {
        UiPkRow *w = &ui_pk_rw[i];
        const UiPkEnt *e;
        int sx = L.list.x + w->r.x, sy = L.list.y + w->r.y - (int)ui_pk_sc, tx, right, shown;

        if (w->r.y > ui_pk_sc + L.list.h)
            break;
        if (w->kind == 2) {                     /* a section heading */
            int nn = 0, k;

            for (k = i + 1; k < ui_pk_nrw && ui_pk_rw[k].kind != 2; k++)
                nn++;
            snprintf(tmp, sizeof(tmp), "%s", ui_pk_pl[0] && !w->idx ? "In this playlist" : ui_pk_sect_name[w->idx]);
            ui_label(sx + 18, sy + UI_PK_HDR / 2 + 3, tmp, 14, av_clip(ar + 70, 0, 255), av_clip(ag + 70, 0, 255), av_clip(ab + 70, 0, 255), 255);
            snprintf(tmp, sizeof(tmp), "%d", nn);
            ui_label(sx + 18 + ui_text_width(ui_pk_sect_name[w->idx], 14) + 10, sy + UI_PK_HDR / 2 + 3, tmp, 13, 150, 150, 150, 255);
            continue;
        }
        e = ui_pk_ent(i);
        if (!e)
            continue;
        if (e->dir && e->count < 0 && av_gettime_relative() < cbud) {
            char path[PATH_MAX + 300];

            ui_pk_path_of(e, path, sizeof(path));
            ((UiPkEnt *)e)->count = ui_pk_count_dir(path);
        }
        if (ui_pk_grid) {                       /* a tile: the icon, the name, and how many items or how big */
            SDL_Rect t = { sx + 4, sy + 4, w->r.w - 8, UI_PK_TILE_H - 8 };
            SDL_Rect box = { t.x + (t.w - 112) / 2, t.y + 8, 112, 63 };
            int rr = (int)(14 * ui_round_k()), has;

            if (i == ui_pk_cur && ui_pk_touched) {
                SDL_SetRenderDrawColor(renderer, ar, ag, ab, 85);
                ui_rr_fill(&t, rr);
            } else if (i == ui_pk_hrow || i == ui_pk_cur) {
                SDL_SetRenderDrawColor(renderer, 255, 255, 255, i == ui_pk_hrow ? 30 : 16);
                ui_rr_fill(&t, rr);
            }
            has = ui_pk_thumb_draw(e, &box);    /* v51: a picture from the file, or from inside the folder */
            if (!has) {
                ui_icon(e->dir ? UI_IC_FOLDER : UI_IC_FILE, box.x + box.w / 2 - 24, box.y + box.h / 2, 48, 245, 245, 245, e->dir ? 255 : 190);
            } else if (e->dir) {                /* a small folder on the picture says it is a folder */
                SDL_Rect bd = { box.x - 4, box.y + box.h - 22, 34, 26 };

                SDL_SetRenderDrawColor(renderer, 0, 0, 0, 170);
                ui_pill(&bd);
                ui_icon(UI_IC_FOLDER, bd.x + 8, bd.y + bd.h / 2, 18, 245, 245, 245, 255);
            }
            snprintf(tmp, sizeof(tmp), "%s", e->name);
            ui_fit_text(tmp, 15, t.w - 14);
            ui_label_c(t.x + t.w / 2, t.y + 88, tmp, 15, 245, 245, 245, 255);
            if (e->dir && e->count >= 0)
                snprintf(buf, sizeof(buf), "%d item%s", e->count, e->count == 1 ? "" : "s");
            else if (!e->dir)
                ui_pk_size_str(e->size, buf, sizeof(buf));
            else
                buf[0] = 0;
            if (buf[0])
                ui_label_c(t.x + t.w / 2, t.y + 106, buf, 12, 170, 170, 170, 255);
            if (selecting && !e->dir) {
                SDL_Rect b = { t.x + 8, t.y + 8, 18, 18 };

                SDL_SetRenderDrawColor(renderer, 245, 245, 245, e->sel ? 255 : 150);
                if (e->sel) {
                    SDL_SetRenderDrawColor(renderer, av_clip(ar + 40, 0, 255), av_clip(ag + 40, 0, 255), av_clip(ab + 40, 0, 255), 255);
                    SDL_RenderFillRect(renderer, &b);
                    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 255);
                    SDL_RenderDrawLine(renderer, b.x + 4, b.y + 9, b.x + 7, b.y + 13);
                    SDL_RenderDrawLine(renderer, b.x + 7, b.y + 13, b.x + 14, b.y + 5);
                } else {
                    SDL_RenderDrawRect(renderer, &b);
                }
            }
            continue;
        }
        r.x = sx + 6;
        r.y = sy + 1;
        r.w = w->r.w - 12 - 8;
        r.h = UI_PK_ROW - 2;
        cy = sy + UI_PK_ROW / 2;
        tx = sx + 16;
        right = sx + w->r.w - 22;
        if (i == ui_pk_cur && ui_pk_touched) {
            SDL_SetRenderDrawColor(renderer, ar, ag, ab, 85);
            ui_pill(&r);
        } else if (i == ui_pk_hrow || i == ui_pk_cur) {
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, i == ui_pk_hrow ? 30 : 16);
            ui_pill(&r);
        }
        if (selecting && !e->dir) {             /* a box to tick */
            SDL_Rect b = { tx, cy - 9, 18, 18 };

            SDL_SetRenderDrawColor(renderer, 245, 245, 245, e->sel ? 255 : 150);
            if (e->sel) {
                SDL_SetRenderDrawColor(renderer, av_clip(ar + 40, 0, 255), av_clip(ag + 40, 0, 255), av_clip(ab + 40, 0, 255), 255);
                SDL_RenderFillRect(renderer, &b);
                SDL_SetRenderDrawColor(renderer, 255, 255, 255, 255);
                SDL_RenderDrawLine(renderer, b.x + 4, b.y + 9, b.x + 7, b.y + 13);
                SDL_RenderDrawLine(renderer, b.x + 7, b.y + 13, b.x + 14, b.y + 5);
                SDL_RenderDrawLine(renderer, b.x + 4, b.y + 10, b.x + 7, b.y + 14);
                SDL_RenderDrawLine(renderer, b.x + 7, b.y + 14, b.x + 14, b.y + 6);
            } else {
                SDL_RenderDrawRect(renderer, &b);
            }
        }
        if (selecting)
            tx += 30;
        ui_icon(e->dir ? UI_IC_FOLDER : UI_IC_FILE, tx + 8, cy, 18, 245, 245, 245, e->dir ? 255 : 190);
        tx += 38;
        if (cols_size) {                        /* Size: a file's size, or how many items a folder holds */
            shown = 0;
            if (e->dir && e->count >= 0) {
                snprintf(buf, sizeof(buf), "%d item%s", e->count, e->count == 1 ? "" : "s");
                shown = 1;
            } else if (!e->dir) {
                ui_pk_size_str(e->size, buf, sizeof(buf));
                shown = 1;
            }
            if (shown)
                ui_label(right - ui_text_width(buf, 14), cy, buf, 14, 170, 170, 170, 255);
            right -= 100;
        }
        if (cols_mod) {                         /* Modified: today, yesterday, a weekday, weeks ago, a date when it is old */
            ui_pk_when(e->mtime, now, buf, sizeof(buf));
            ui_label(right - ui_text_width(buf, 14), cy, buf, 14, 170, 170, 170, 255);
            right -= 176;
        } else if (cols_loc && e->sect > 0) {   /* a search result from another folder: where it is */
            ui_pk_loc_str(e, buf, sizeof(buf));
            ui_fit_text(buf, 14, 230);
            ui_label(right - ui_text_width(buf, 14), cy, buf, 14, 150, 150, 150, 255);
            right -= 246;
        }
        snprintf(tmp, sizeof(tmp), "%s", e->name);
        ui_fit_text(tmp, 17, FFMAX(right - tx - 10, 40));
        ui_label(tx, cy, tmp, 17, 245, 245, 245, 255);
    }
    if (!ui_pk_grid)
        ui_pk_nwant = 0;                        /* the list view asks for no pictures */
    ui_pk_thumb_flush();
    if (ui_pk_nrw == 0) {
        const char *m = ui_pk_filter[0] ? (ui_pk_scan_on ? "Looking ..." : "Nothing matches") :
                        ui_pk_pl[0] ? "This playlist is empty: right-click a song and choose Add to playlist" :
                        ui_pk_all ? "This folder is empty" : "No music or videos here";

        ui_label_c(L.list.x + L.list.w / 2, L.list.y + UI_PK_TOP + (L.list.h - UI_PK_TOP) / 2, m, 18, 170, 170, 170, 255);
    }
    if (ui_pk_content_h > L.list.h) {           /* where in the list the view is: it can be taken and dragged (v90b) */
        SDL_Rect tr, th;
        int hot = ui_pk_sbdrag || (mx >= L.list.x + L.list.w - UI_SB_HIT && mx < L.list.x + L.list.w && my >= L.list.y + UI_PK_TOP && my < L.list.y + L.list.h);

        ui_pk_sb_geom(&L, &tr, &th);
        r = th;
        r.w = hot ? 5 : 4;
        r.x = L.list.x + L.list.w - 4 - r.w;
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 130 : 70);
        ui_pill(&r);
    }
    SDL_RenderSetClipRect(renderer, NULL);
    /* ---- v90c: the header is split in two: the folder tree has its own (the title), the list has floating pills over it, and its rows scroll behind them ---- */
    if (!cfg_solid && ui_pk_sc > 0.0) {         /* a soft veil under the pills, once rows pass behind them */
        int vh = UI_PK_TOP - 2;
        double veil = av_clipd(ui_pk_sc / 30.0, 0.0, 1.0);

        for (i = 0; i < vh; i += 2) {
            SDL_Rect vr = { L.list.x + 8, L.p.y + 10 + i, L.list.w - 16, 2 };

            SDL_SetRenderDrawColor(renderer, 10, 12, 16, (int)(150.0 * veil) * (vh - i) / vh);
            SDL_RenderFillRect(renderer, &vr);
        }
    }
    if (L.title_on)
        ui_label(L.p.x + 20, L.p.y + UI_PK_TOP / 2, ui_pk_title(), 20, 245, 245, 245, 255);
    {
        int pink = ui_ink_dark, sopen = L.sbox_on, shot = ui_pk_hbtn == 23 || (ui_pk_cm_open && ui_pk_cm_kind == 1), cyb = L.sbox.y + L.sbox.h / 2, tw;
        double st = ui_pk_st;

        ui_ink_dark = 0;                        /* the pills are smoked: white ink on them, in Solid too */
        ui_pnl_pill(&L.navb, 0, 0);
        ui_pk_ibtn(&L.back, UI_IC_ARW_L, ui_pk_hbtn == 20, 0, ui_pk_hi > 0 ? 255 : 90);
        ui_pk_ibtn(&L.fwd, UI_IC_ARW_R, ui_pk_hbtn == 21, 0, ui_pk_hi >= 0 && ui_pk_hi < ui_pk_hn - 1 ? 255 : 90);
        ui_pk_ibtn(&L.upb, UI_IC_ARW_U, ui_pk_hbtn == 22, 0, ui_pk_pl[0] || strcmp(ui_pk_dir, "/") ? 255 : 90);
        ui_pnl_pill(&L.crumbs, 0, ui_pk_loc_on);        /* the path */
    if (ui_pk_loc_on)
        ui_ib_add(&L.crumbs);                   /* v90b: the typed path */
    ui_pk_ncrumb = 0;
    if (ui_pk_loc_on) {                         /* v51: Ctrl+L: the path is typed */
        const char *s = ui_pk_loc;
        int avail = L.crumbs.w - 40, tw;

        while (*s && ui_text_width(s, 16) > avail) {
            s++;
            while ((*s & 0xC0) == 0x80)
                s++;
        }
        tw = ui_text_width(s, 16);
        ui_label(L.crumbs.x + 18, L.crumbs.y + L.crumbs.h / 2, s, 16, 245, 245, 245, 255);
        if ((av_gettime_relative() / 500000) % 2 == 0) {
            SDL_SetRenderDrawColor(renderer, 245, 245, 245, 220);
            SDL_RenderDrawLine(renderer, L.crumbs.x + 20 + tw, L.crumbs.y + 7, L.crumbs.x + 20 + tw, L.crumbs.y + L.crumbs.h - 7);
        }
    } else if (ui_pk_pl[0]) {                   /* v54: a playlist is open */
        int cyp = L.crumbs.y + L.crumbs.h / 2;

        ui_icon(UI_IC_PLAYLIST, L.crumbs.x + 14, cyp, 18, 245, 245, 245, 230);
        snprintf(tmp, sizeof(tmp), "%s", ui_pk_pl);
        ui_fit_text(tmp, 16, FFMAX(L.crumbs.w - 60, 60));
        ui_label(L.crumbs.x + 40, cyp, tmp, 16, 245, 245, 245, 255);
    } else {

        const char *home = getenv("HOME");
        int hl = home ? (int)strlen(home) : 0, starts_home = hl > 1 && !strncmp(ui_pk_dir, home, hl) &&
                 (ui_pk_dir[hl] == '/' || !ui_pk_dir[hl]);
        struct { char label[PATH_MAX]; int upto; } seg[64];
        int ns = 0, pos, sw, total, from = 0, avail = L.crumbs.w - 28, len = (int)strlen(ui_pk_dir);
        const int gap = 28;

        if (starts_home) {
            snprintf(seg[ns].label, sizeof(seg[0].label), "Home");
            seg[ns++].upto = hl;
            pos = hl;
        } else {
            snprintf(seg[ns].label, sizeof(seg[0].label), "Computer");
            seg[ns++].upto = 0;
            pos = 0;
        }
        while (pos < len && ns < 63) {
            int s0, s1;

            while (pos < len && ui_pk_dir[pos] == '/')
                pos++;
            s0 = pos;
            while (pos < len && ui_pk_dir[pos] != '/')
                pos++;
            s1 = pos;
            if (s1 > s0) {
                snprintf(seg[ns].label, sizeof(seg[0].label), "%.*s", FFMIN(s1 - s0, 300), ui_pk_dir + s0);
                seg[ns++].upto = s1;
            }
        }
        total = 0;
        for (i = 0; i < ns; i++)
            total += ui_text_width(seg[i].label, 16) + gap;
        for (from = 0; from < ns - 1 && total > avail; from++)
            total -= ui_text_width(seg[from].label, 16) + gap;
        x = L.crumbs.x + 16;
        cy = L.crumbs.y + L.crumbs.h / 2;
        if (from > 0) {
            ui_label(x, cy, "...", 16, 170, 170, 170, 255);
            x += ui_text_width("...", 16) + gap;
        }
        for (i = from; i < ns; i++) {
            int last_seg = i == ns - 1;

            snprintf(tmp, sizeof(tmp), "%s", seg[i].label);
            ui_fit_text(tmp, 16, FFMAX(avail - (x - L.crumbs.x - 16), 60));
            sw = ui_text_width(tmp, 16);
            if (ui_pk_ncrumb < 24) {
                ui_pk_crumb[ui_pk_ncrumb].r.x = x - 4;
                ui_pk_crumb[ui_pk_ncrumb].r.y = L.crumbs.y + 2;
                ui_pk_crumb[ui_pk_ncrumb].r.w = sw + 8;
                ui_pk_crumb[ui_pk_ncrumb].r.h = L.crumbs.h - 4;
                ui_pk_crumb[ui_pk_ncrumb].upto = seg[i].upto;
                ui_pk_ncrumb++;
            }
            ui_label(x, cy, tmp, 16, 245, 245, 245, last_seg ? 255 : 190);
            x += sw;
            if (!last_seg) {
                ui_icon(UI_IC_ARW_R, x + 7, cy, 14, 150, 150, 150, 255);
                x += gap;
            }
        }
    }
    if (L.sort_on && !(st > 0.98 && L.sortb.x >= L.sbox.x)) {
        ui_pnl_pill(&L.sortb, shot, 0);
        ui_label(L.sortb.x + 16, L.sortb.y + L.sortb.h / 2, ui_pk_sortname(), 15, av_clip(ar + 70, 0, 255), av_clip(ag + 70, 0, 255),
                 av_clip(ab + 70, 0, 255), 255);
        if (!ui_pk_pl[0])
            ui_icon(ui_pk_desc ? UI_IC_ARW_D : UI_IC_ARW_U, L.sortb.x + L.sortb.w - 28, L.sortb.y + L.sortb.h / 2, 14, 190, 190, 190, 255);
    }
    if (!(st > 0.98 && L.gridb.x >= L.sbox.x)) {
        ui_pnl_pill(&L.gridb, ui_pk_hbtn == 24, 0);
        ui_icon(ui_pk_grid ? UI_IC_LIST : UI_IC_GRID, L.gridb.x + (L.gridb.w - 20) / 2, L.gridb.y + L.gridb.h / 2, 20, 245, 245, 245, 255);
    }
    {                                           /* the search pill: it grows out of the search button, over the path; the x is where the button was */
        int tx0 = L.sbox.x + L.sxb.w, rm = L.sxb.x - 6 - tx0, a = (int)(255.0 * st * st);

        SDL_SetRenderDrawColor(renderer, 26, 29, 36, (int)(255.0 * av_clipd(st * 4.0, 0.0, 1.0)));
        ui_pill(&L.sbox);                       /* solid underneath once it grows, so the path does not show through */
        ui_pnl_pill(&L.sbox, !sopen && ui_pk_hbtn == 25, sopen);
        if (sopen)
            ui_ib_add(&L.sbox);
        ui_icon(UI_IC_SEARCH, L.sbox.x + (L.sxb.w - 20) / 2, cyb, 20, 245, 245, 245, sopen ? 255 : 235);
        if (rm > 24 && a > 4) {
            SDL_Rect cr = { tx0, L.sbox.y, rm, L.sbox.h };

            SDL_RenderSetClipRect(renderer, &cr);       /* the text only shows where the pill already is */
            if (ui_pk_filter[0]) {
                snprintf(tmp, sizeof(tmp), "%s", ui_pk_filter);
                ui_fit_text(tmp, 17, FFMAX(rm - 10, 20));
                tw = ui_text_width(tmp, 17);
                ui_label(tx0 + 4, cyb, tmp, 17, 245, 245, 245, a);
                if ((av_gettime_relative() / 500000) % 2 == 0) {
                    SDL_SetRenderDrawColor(renderer, 245, 245, 245, a);
                    SDL_RenderDrawLine(renderer, tx0 + 6 + tw, L.sbox.y + 9, tx0 + 6 + tw, L.sbox.y + L.sbox.h - 9);
                }
            } else {
                ui_label(tx0 + 4, cyb, L.sfull - 2 * L.sxb.w >= 330 ? "Type to search here, below and elsewhere" : "Search", 16, 150, 150, 150, a);
            }
            SDL_RenderSetClipRect(renderer, NULL);
        }
        if (sopen && st > 0.5) {
            int xhot = ui_pk_in(&L.sxb, mx, my), xa = (int)(255.0 * av_clipd((st - 0.5) * 2.0, 0.0, 1.0));

            if (xhot) {
                SDL_Rect xr = { L.sxb.x + 3, L.sxb.y + 3, L.sxb.w - 6, L.sxb.h - 6 };

                SDL_SetRenderDrawColor(renderer, 255, 255, 255, xa / 6);
                ui_pill(&xr);
            }
            ui_icon(UI_IC_X, L.sxb.x + (L.sxb.w - 14) / 2, cyb, 14, 245, 245, 245, xhot ? xa : xa * 4 / 5);
        }
    }
    ui_pnl_pill(&L.closeb, ui_pk_hbtn == 26, 0);
    ui_icon(UI_IC_X, L.closeb.x + (L.closeb.w - 20) / 2, L.closeb.y + L.closeb.h / 2, 20, 245, 245, 245, 255);
    ui_ink_dark = pink;
    }

    /* ---- the foot: how many items, or what is selected; the switches; the buttons ---- */
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 26);
    SDL_RenderDrawLine(renderer, L.p.x + 12, L.p.y + L.p.h - UI_PK_FOOT, L.p.x + L.p.w - 12, L.p.y + L.p.h - UI_PK_FOOT);
    {
        int sw = L.tog ? 316 : (ui_pk_mode == 0 && !ui_pk_pl[0] ? L.ok.x : L.extra.x) - (L.p.x + 20) - 16, fy = L.ok.y + L.ok.h / 2;

        if (av_gettime_relative() < ui_pk_note_until) {
            snprintf(tmp, sizeof(tmp), "%s", ui_pk_note);
            ui_fit_text(tmp, 15, sw);
            ui_label(L.p.x + 20, fy, tmp, 15, av_clip(ar + 70, 0, 255), av_clip(ag + 70, 0, 255), av_clip(ab + 70, 0, 255), 255);
        } else {
            ui_pk_status(tmp, sizeof(tmp), sw);
            ui_label(L.p.x + 20, fy, tmp, 15, 190, 190, 190, 255);
        }
        if (L.tog) {
            snprintf(tmp, sizeof(tmp), "All files: %s", ui_pk_all ? "On" : "Off");
            ui_label(L.all.x, fy, tmp, 15, ui_pk_hbtn == 5 ? 255 : 190, ui_pk_hbtn == 5 ? 255 : 190, ui_pk_hbtn == 5 ? 255 : 190, 255);
            snprintf(tmp, sizeof(tmp), "Hidden: %s", ui_pk_hidden ? "On" : "Off");
            ui_label(L.hid.x, fy, tmp, 15, ui_pk_hbtn == 6 ? 255 : 190, ui_pk_hbtn == 6 ? 255 : 190, ui_pk_hbtn == 6 ? 255 : 190, 255);
        }
    }
    {
        UiPkEnt *ce = ui_pk_cur_ent();
        UiPkEnt *ch = ui_pk_touched ? ce : NULL;        /* v55: the row that was chosen (not just highlighted) */
        int nt = ui_pk_ticked(NULL);
        int wide = L.p.w >= 740;

        if (ui_pk_mode == 2) {
            snprintf(tmp, sizeof(tmp), "%s", ui_pk_pl[0] ? (wide ? "Add playlist" : "Playlist") : wide ? "Add this folder" : "Folder");
            ui_pk_button(&L.extra, tmp, ui_pk_hbtn == 3, 0, 1);
            if (nt > 0)
                snprintf(tmp, sizeof(tmp), "Add %d", nt);
            else
                snprintf(tmp, sizeof(tmp), "Add");
            ui_pk_button(&L.ok, tmp, ui_pk_hbtn == 1, 1, nt > 0 || (ce && !ce->dir));
        } else {                                /* v55: one main button, and only a playlist has a second one */
            if (nt > 1)
                snprintf(tmp, sizeof(tmp), "%s", "Play selected");
            else if (nt == 1 || (ch && !ch->dir))
                snprintf(tmp, sizeof(tmp), "%s", "Play");
            else if (ui_pk_pl[0] && !ch)
                snprintf(tmp, sizeof(tmp), "%s", wide ? "Play playlist" : "Play all");
            else
                snprintf(tmp, sizeof(tmp), "%s", wide ? "Play folder" : "Play");
            ui_pk_button(&L.ok, tmp, ui_pk_hbtn == 1, 1, nt > 0 || ch || ui_pk_nrw > 0);
            if (ui_pk_pl[0] && !nt && ch)       /* v54: the whole playlist, when a song is chosen */
                ui_pk_button(&L.extra, wide ? "Play playlist" : "Play all", ui_pk_hbtn == 3, 0, ui_pk_nrw > 0);
        }
    }
    ui_pk_cm_draw();
    (void)mx;
    (void)my;
}

static void ui_pk_toggle_grid(void)
{
    ui_pk_grid = !ui_pk_grid;
    cfg_pk_grid = ui_pk_grid;
    settings_save();
    ui_pk_lay_key = -1;
    ui_pk_goal = -1.0;
    if (ui_pk_touched)
        ui_pk_reveal = 1;
    else
        ui_pk_sc = 0.0;
}

static void ui_pk_toggle_search(void)
{
    if (ui_pk_filter[0] || ui_pk_search_on) {
        ui_pk_search_on = 0;
        if (ui_pk_filter[0]) {
            ui_pk_filter[0] = 0;
            ui_pk_search_start();
        }
    } else {
        ui_pk_search_on = 1;
    }
}


/* ----- v51: the path typed in the top row (Ctrl+L, or a click on the empty part of the path) ----- */
static void ui_pk_loc_full(char *out, size_t size)
{
    const char *home = getenv("HOME");

    if (ui_pk_loc[0] == '~' && (ui_pk_loc[1] == '/' || !ui_pk_loc[1]) && home) {
        av_strlcpy(out, home, size);
        av_strlcat(out, ui_pk_loc + 1, size);
    } else if (ui_pk_loc[0] == '/')
        snprintf(out, size, "%s", ui_pk_loc);
    else
        ui_pk_join(out, size, ui_pk_dir, ui_pk_loc);
}

static void ui_pk_loc_start(void)
{
    ui_pk_loc_on = 1;
    ui_pk_loc_fresh = 1;
    av_strlcpy(ui_pk_loc, ui_pk_dir, sizeof(ui_pk_loc));
    if (strcmp(ui_pk_dir, "/"))
        av_strlcat(ui_pk_loc, "/", sizeof(ui_pk_loc));
}

static void ui_pk_loc_go(void)
{
    char p[PATH_MAX + 300], real[PATH_MAX];
    struct stat st;

    if (!ui_pk_loc[0])
        return;
    ui_pk_loc_full(p, sizeof(p));
    if (!realpath(p, real) || stat(real, &st) != 0) {
        snprintf(ui_pk_note, sizeof(ui_pk_note), "No such folder: %.140s", ui_pk_loc);
        ui_pk_note_until = av_gettime_relative() + 3000000;
        return;
    }
    ui_pk_loc_on = 0;
    if (S_ISDIR(st.st_mode)) {
        ui_pk_go(real);
    } else {                                    /* a file: its folder opens with the file chosen */
        char *slash = strrchr(real, '/'), name[PATH_MAX];
        int i;

        snprintf(name, sizeof(name), "%s", slash ? slash + 1 : real);
        if (slash)
            slash[slash == real ? 1 : 0] = 0;
        ui_pk_go(real);
        for (i = 0; i < ui_pk_nrw; i++) {
            UiPkEnt *e = ui_pk_ent(i);

            if (e && !strcmp(e->name, name)) {
                ui_pk_cur = i;
                ui_pk_touched = 1;
                ui_pk_reveal = 1;
                break;
            }
        }
    }
}

/* Tab: the folder name being typed is finished (the first folder, in name order, that starts with it) */
static void ui_pk_loc_complete(void)
{
    char full[PATH_MAX + 300], dirpart[PATH_MAX + 300], best[300] = "";
    char *slash;
    const char *prefix;
    DIR *d;
    struct dirent *de;
    size_t pl;

    ui_pk_loc_full(full, sizeof(full));
    if (!(slash = strrchr(full, '/')))
        return;
    prefix = slash + 1;
    pl = strlen(prefix);
    if (slash == full)
        snprintf(dirpart, sizeof(dirpart), "/");
    else
        snprintf(dirpart, sizeof(dirpart), "%.*s", (int)(slash - full), full);
    if (!(d = opendir(dirpart)))
        return;
    while ((de = readdir(d))) {
        char sub[PATH_MAX + 600];
        struct stat st;

        if (strcmp(de->d_name, ".") && strcmp(de->d_name, "..") && !strncmp(de->d_name, prefix, pl) && (de->d_name[0] != '.' || prefix[0] == '.')) {
            snprintf(sub, sizeof(sub), "%s/%s", dirpart, de->d_name);
            if (stat(sub, &st) == 0 && S_ISDIR(st.st_mode) && (!best[0] || av_strcasecmp(de->d_name, best) < 0))
                snprintf(best, sizeof(best), "%.299s", de->d_name);
        }
    }
    closedir(d);
    if (best[0]) {
        av_strlcpy(ui_pk_loc, dirpart, sizeof(ui_pk_loc));
        if (strcmp(dirpart, "/"))
            av_strlcat(ui_pk_loc, "/", sizeof(ui_pk_loc));
        av_strlcat(ui_pk_loc, best, sizeof(ui_pk_loc));
        av_strlcat(ui_pk_loc, "/", sizeof(ui_pk_loc));
    }
}

static void ui_pk_toggle_thumbs(void)
{
    cfg_pk_thumbs = !cfg_pk_thumbs;
    settings_save();
    snprintf(ui_pk_note, sizeof(ui_pk_note), "Thumbnails: %s", cfg_pk_thumbs ? "on" : "off");
    ui_pk_note_until = av_gettime_relative() + 2000000;
}

static int ui_pk_mouse(VideoState *is, SDL_Event *ev)
{
    UiPkLay L;
    int ww, wh, x, y, i;

    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    ui_pk_layout(ww, wh, &L);
    ui_pk_relayout(&L);
    ui_wake();
    if (ui_pk_sbdrag) {                         /* v90b: the scroll bar follows the mouse until the button is let go */
        if (ev->type == SDL_MOUSEMOTION) {
            ui_pk_sb_to(&L, ev->motion.y);
            if (is)
                is->force_refresh = 1;
            return 1;
        }
        if (ev->type == SDL_MOUSEBUTTONUP) {
            ui_pk_sbdrag = 0;
            SDL_CaptureMouse(SDL_FALSE);
            if (is)
                is->force_refresh = 1;
            return 1;
        }
    }
    if (ev->type != SDL_MOUSEMOTION && ev->type != SDL_MOUSEBUTTONDOWN) {
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    x = ev->type == SDL_MOUSEMOTION ? ev->motion.x : ev->button.x;
    y = ev->type == SDL_MOUSEMOTION ? ev->motion.y : ev->button.y;
    if (ui_pk_cm_open) {                        /* the menu owns the mouse until it closes */
        SDL_Rect cr = ui_pk_cm_rect();

        ui_pk_cm_hot = ui_pk_in(&cr, x, y) ? (y - cr.y - 6) / 36 : -1;
        if (ui_pk_cm_hot >= ui_pk_cm_n || y < cr.y + 6)
            ui_pk_cm_hot = -1;
        if (ev->type == SDL_MOUSEBUTTONDOWN) {
            if (ev->button.button == SDL_BUTTON_LEFT && ui_pk_cm_hot >= 0)
                ui_pk_cm_do(is, ui_pk_cm_act[ui_pk_cm_hot]);
            else
                ui_pk_cm_open = 0;              /* a click anywhere else closes it */
        }
        if (is)
            is->force_refresh = 1;
        return 1;
    }
    ui_pk_hrow = ui_pk_row_at(&L, x, y);
    if (ui_pk_hrow >= 0 && ui_pk_rw[ui_pk_hrow].kind == 2)
        ui_pk_hrow = -1;
    if (L.sbox_on && (ui_pk_in(&L.sbox, x, y) || ui_pk_in(&L.sxb, x, y)))
        ui_pk_hrow = -1;                        /* v90b: the floating search pill is above the rows */
    ui_pk_hnode = -1;
    if (L.side_on && ui_pk_in(&L.side, x, y) && y >= L.side.y + 6) {
        int n = (y - L.side.y - 6 + (int)ui_pk_ssc) / UI_PK_TROW;

        if (n >= 0 && n < ui_pk_ntn && ui_pk_tn[n].kind != 2)
            ui_pk_hnode = n;
    }
    ui_pk_hbtn = -1;
    if (ui_pk_in(&L.back, x, y))
        ui_pk_hbtn = 20;
    else if (ui_pk_in(&L.fwd, x, y))
        ui_pk_hbtn = 21;
    else if (ui_pk_in(&L.upb, x, y))
        ui_pk_hbtn = 22;
    else if (!L.sbox_on && L.sort_on && ui_pk_in(&L.sortb, x, y))       /* v90c: the open search pill covers the path, Sort and the view button */
        ui_pk_hbtn = 23;
    else if (!L.sbox_on && ui_pk_in(&L.gridb, x, y))
        ui_pk_hbtn = 24;
    else if (!L.sbox_on && ui_pk_in(&L.srchb, x, y))
        ui_pk_hbtn = 25;
    else if (ui_pk_in(&L.closeb, x, y))
        ui_pk_hbtn = 26;
    else if (L.sbox_on && ui_pk_in(&L.sxb, x, y))
        ui_pk_hbtn = 27;                        /* v90b: the x of the search pill */
    else if (L.sbox_on && ui_pk_in(&L.sbox, x, y))
        ui_pk_hbtn = 28;                        /* v90c: the pill itself */
    else if (ui_pk_in(&L.ok, x, y))
        ui_pk_hbtn = 1;
    else if (ui_pk_in(&L.extra, x, y))
        ui_pk_hbtn = 3;
    else if (L.tog && ui_pk_in(&L.all, x, y))
        ui_pk_hbtn = 5;
    else if (L.tog && ui_pk_in(&L.hid, x, y))
        ui_pk_hbtn = 6;

    if (ev->type == SDL_MOUSEBUTTONDOWN) {
        int b = ev->button.button;

        if (ui_pk_loc_on && !ui_pk_in(&L.crumbs, x, y))
            ui_pk_loc_on = 0;
        if (b == SDL_BUTTON_X1) {
            ui_pk_back(-1);                     /* the back and forward buttons of a mouse */
        } else if (b == SDL_BUTTON_X2) {
            ui_pk_back(1);
        } else if (b != SDL_BUTTON_LEFT) {
            if (b == SDL_BUTTON_RIGHT && ui_pk_hrow >= 0)
                ui_pk_cm_start(ui_pk_hrow, x, y);       /* a right click on a row opens its menu */
            else if (b == SDL_BUTTON_RIGHT && ui_pk_hnode >= 0 && ui_pk_tn[ui_pk_hnode].kind == 4)
                ui_pk_cm_start_pl(ui_pk_tn[ui_pk_hnode].name, x, y);    /* v54: a playlist in the tree */
        } else if (ui_pk_content_h > L.list.h && x >= L.list.x + L.list.w - UI_SB_HIT && x < L.list.x + L.list.w &&
                   y >= L.list.y + UI_PK_TOP && y < L.list.y + L.list.h && !(L.sbox_on && ui_pk_in(&L.sxb, x, y))) {
            SDL_Rect tr, th;                    /* v90b: the scroll bar: the thumb is taken where it is, the track jumps */

            ui_pk_sb_geom(&L, &tr, &th);
            ui_pk_sbgrab = (y >= th.y && y < th.y + th.h) ? y - th.y : th.h / 2;
            ui_pk_sbdrag = 1;
            SDL_CaptureMouse(SDL_TRUE);
            ui_pk_sb_to(&L, y);
        } else if (!ui_pk_in(&L.p, x, y)) {
            ui_pk_close(is);                    /* a click outside closes it */
        } else if (ui_pk_hbtn == 20) {
            ui_pk_back(-1);
        } else if (ui_pk_hbtn == 21) {
            ui_pk_back(1);
        } else if (ui_pk_hbtn == 22) {
            ui_pk_up();
        } else if (ui_pk_hbtn == 23) {
            if (!ui_pk_pl[0])                   /* v54: a playlist has no sort */
                ui_pk_sort_menu(&L);
        } else if (ui_pk_hbtn == 24) {
            ui_pk_toggle_grid();
        } else if (ui_pk_hbtn == 25) {
            ui_pk_toggle_search();
        } else if (ui_pk_hbtn == 26) {
            ui_pk_close(is);
        } else if (ui_pk_hbtn == 27) {
            ui_pk_toggle_search();              /* v90b: the x puts the search away (the text goes, the list is whole again) */
        } else if (ui_pk_hbtn == 28) {
            ;                                   /* v90c: a click on the search pill itself: nothing under it is touched */
        } else if (ui_pk_hbtn == 1) {
            ui_pk_do_ok(is);
        } else if (ui_pk_hbtn == 3) {
            ui_pk_do_extra(is);
        } else if (ui_pk_hbtn == 5 || ui_pk_hbtn == 6) {
            if (ui_pk_hbtn == 5)
                ui_pk_all = !ui_pk_all;
            else
                ui_pk_hidden = !ui_pk_hidden;
            ui_pk_reload();
        } else if (ui_pk_hnode >= 0) {
            UiPkNode *nd = &ui_pk_tn[ui_pk_hnode];
            int n = ui_pk_hnode;

            if (nd->kind == 3) {                /* v54: "New playlist": the name is typed */
                ui_apl_begin();
                ui_apl_show(x, y);
            } else if (nd->kind == 1) {         /* a drive that is not mounted yet */
                for (i = 0; i < ui_pk_ndev; i++)
                    if (nd->dev && !strcmp(ui_pk_dev[i].dev, nd->dev)) {
                        ui_pk_mount(&ui_pk_dev[i]);
                        break;
                    }
            } else if (nd->grp == 1 && nd->dev && nd->depth == 0 && x >= L.side.x + L.side.w - 42) {      /* the eject mark: unmount */
                for (i = 0; i < ui_pk_ndev; i++)
                    if (!strcmp(ui_pk_dev[i].dev, nd->dev)) {
                        ui_pk_mnt_run(&ui_pk_dev[i], 1);
                        break;
                    }
            } else if (nd->kids != 0 && x < L.side.x + 10 + nd->depth * 14 + 18) {
                if (nd->open)
                    ui_pk_tree_close(n);
                else
                    ui_pk_tree_open(n);         /* the drop down */
            } else if (nd->path[0]) {
                char to[PATH_MAX];

                snprintf(to, sizeof(to), "%s", nd->path);
                ui_pk_go(to);
            }
        } else if (!L.sbox_on && ui_pk_in(&L.crumbs, x, y)) {
            if (!ui_pk_loc_on) {
                for (i = 0; i < ui_pk_ncrumb; i++)
                    if (ui_pk_in(&ui_pk_crumb[i].r, x, y)) {
                        char to[PATH_MAX];

                        snprintf(to, sizeof(to), "%.*s", ui_pk_crumb[i].upto, ui_pk_dir);
                        ui_pk_go(to[0] ? to : "/");
                        break;
                    }
                if (i >= ui_pk_ncrumb)
                    ui_pk_loc_start();          /* the empty part of the path: type a path */
            }
        } else if (ui_pk_hrow >= 0 && av_gettime_relative() - ui_pk_nav_t > 350000) {
            int64_t now = av_gettime_relative();
            int dbl = ui_pk_click_row == ui_pk_hrow && now - ui_pk_click_t < 450000;
            UiPkEnt *e = ui_pk_ent(ui_pk_hrow);

            int ui_pk_old_cur = ui_pk_cur, old_touched = ui_pk_touched;    /* v53: the row that was chosen before this click */

            ui_pk_click_row = ui_pk_hrow;
            ui_pk_click_t = now;
            ui_pk_cur = ui_pk_hrow;
            ui_pk_touched = 1;
            if (dbl) {
                ui_pk_click_row = -2;
                ui_pk_activate(is);
            } else if ((ui_pk_mode == 2 || (ui_pk_mode == 0 && (SDL_GetModState() & KMOD_CTRL))) && e && !e->dir) {
                if (ui_pk_mode == 0 && old_touched && ui_pk_old_cur != ui_pk_hrow && ui_pk_old_cur >= 0 && ui_pk_old_cur < ui_pk_nrw &&
                    ui_pk_ticked(NULL) == 0 && ui_pk_ent(ui_pk_old_cur) && !ui_pk_ent(ui_pk_old_cur)->dir)
                    ui_pk_tick_row(ui_pk_old_cur);      /* the file clicked first counts as selected, like in Files */
                ui_pk_tick_row(ui_pk_hrow);     /* Ctrl+click ticks a file (a plain click in Add to Queue ticks it) */
            } else if (ui_pk_mode == 2 && e) {  /* a folder is entered with one click: there is nothing to tick on it */
                ui_pk_click_row = -2;
                ui_pk_activate(is);
            }
        }
    }
    if (is)
        is->force_refresh = 1;
    return 1;
}

/* Keys, typing and the wheel while the picker is open. Returns 1 if the event was used. */
static int ui_pk_event(VideoState *is, SDL_Event *ev)
{
    UiPkLay L;
    int ww, wh, rows;

    if (!ui_pk_open)
        return 0;
    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    ui_pk_layout(ww, wh, &L);
    ui_pk_relayout(&L);
    rows = FFMAX((L.list.h - UI_PK_TOP) / (ui_pk_grid ? UI_PK_TILE_H : UI_PK_ROW) - 1, 1);
    if (is)
        is->force_refresh = 1;
    ui_wake();

    if (ev->type == SDL_TEXTINPUT) {
        const char *t = ev->text.text;
        size_t n = strlen(ui_pk_filter);

        if (ui_pk_cm_open)
            return 1;
        if (ui_pk_loc_on) {
            if (ui_pk_loc_fresh) {              /* the first letter replaces the path that was shown */
                ui_pk_loc[0] = 0;
                ui_pk_loc_fresh = 0;
            }
            if ((unsigned char)t[0] >= 32 && strlen(ui_pk_loc) + strlen(t) < sizeof(ui_pk_loc) - 1)
                strcat(ui_pk_loc, t);
            return 1;
        }
        if (!ui_pk_filter[0] && !strcmp(t, " "))
            return 1;                           /* the space bar ticks; a search does not start with a space */
        if ((unsigned char)t[0] >= 32 && n + strlen(t) < sizeof(ui_pk_filter) - 1) {
            strcat(ui_pk_filter, t);
            ui_pk_touched = 0;
            ui_pk_search_start();
        }
        return 1;
    }
    if (ev->type == SDL_MOUSEWHEEL) {
        float dy = ev->wheel.preciseY;
        int mx, my;

        if (ev->wheel.direction == SDL_MOUSEWHEEL_FLIPPED)
            dy = -dy;
        SDL_GetMouseState(&mx, &my);
        if (L.side_on && ui_pk_in(&L.side, mx, my))
            ui_pk_ssc -= dy * UI_PK_TROW * 2.0;         /* the tree (clamped when it is drawn) */
        else {
            double mxs = ui_pk_maxsc(&L);
            double base = ui_pk_goal >= 0.0 ? ui_pk_goal : ui_pk_sc;

            ui_pk_goal = av_clipd(base - dy * UI_PK_ROW * 2.5, 0.0, mxs);
        }
        return 1;
    }
    if (ev->type == SDL_KEYDOWN) {
        SDL_Keycode k = ev->key.keysym.sym;
        int ctrl = !!(ev->key.keysym.mod & KMOD_CTRL), alt = !!(ev->key.keysym.mod & KMOD_ALT);

        if (ui_pk_cm_open) {
            if (k == SDLK_ESCAPE)
                ui_pk_cm_open = 0;
            return 1;                           /* the menu uses the keys while it is open */
        }
        if (ui_pk_loc_on) {                     /* the path is being typed: it takes the keys */
            size_t n = strlen(ui_pk_loc);

            if (k == SDLK_BACKSPACE || k == SDLK_TAB)
                ui_pk_loc_fresh = 0;
            if (k == SDLK_ESCAPE) {
                ui_pk_loc_on = 0;
            } else if (k == SDLK_RETURN || k == SDLK_KP_ENTER) {
                ui_pk_loc_go();
            } else if (k == SDLK_TAB) {
                ui_pk_loc_complete();
            } else if (k == SDLK_BACKSPACE) {
                if (ctrl) {
                    ui_pk_loc[0] = 0;
                } else {
                    while (n > 0 && (ui_pk_loc[n - 1] & 0xC0) == 0x80)
                        n--;
                    if (n > 0)
                        ui_pk_loc[n - 1] = 0;
                }
            }
            return 1;
        }
        if (k == SDLK_ESCAPE) {
            if (ui_pk_filter[0]) {
                ui_pk_filter[0] = 0;
                ui_pk_search_start();
            } else if (ui_pk_search_on) {
                ui_pk_search_on = 0;
            } else {
                ui_pk_close(is);
            }
        } else if (alt && (k == SDLK_LEFT || k == SDLK_RIGHT)) {
            ui_pk_back(k == SDLK_LEFT ? -1 : 1);
        } else if (alt && k == SDLK_UP) {
            ui_pk_up();
        } else if (k == SDLK_DOWN || k == SDLK_UP || k == SDLK_PAGEDOWN || k == SDLK_PAGEUP || k == SDLK_HOME || k == SDLK_END ||
                   (ui_pk_grid && (k == SDLK_LEFT || k == SDLK_RIGHT))) {
            int c = ui_pk_cur, j;

            if (k == SDLK_HOME) {
                c = ui_pk_first_entry();
            } else if (k == SDLK_END) {
                for (c = ui_pk_nrw - 1; c > 0 && ui_pk_rw[c].kind == 2; c--)
                    ;
            } else if (k == SDLK_LEFT || k == SDLK_RIGHT) {
                c = ui_pk_hstep(c, k == SDLK_LEFT ? -1 : 1);
            } else if (k == SDLK_PAGEDOWN || k == SDLK_PAGEUP) {
                for (j = 0; j < rows; j++)
                    c = ui_pk_vstep(c, k == SDLK_PAGEDOWN ? 1 : -1);
            } else {
                c = ui_pk_vstep(c, k == SDLK_DOWN ? 1 : -1);
            }
            if (ui_pk_nrw > 0) {
                ui_pk_cur = av_clip(c, 0, ui_pk_nrw - 1);
                ui_pk_touched = 1;
                ui_pk_show_cursor(&L);
                ui_pk_clamp_scroll(&L);
            }
        } else if (k == SDLK_RETURN || k == SDLK_KP_ENTER) {
            if (ui_pk_ticked(NULL) > 0)
                ui_pk_do_ok(is);
            else
                ui_pk_activate(is);
        } else if (k == SDLK_RIGHT) {
            UiPkEnt *e = ui_pk_cur_ent();

            if (e && e->dir)
                ui_pk_activate(is);
        } else if (k == SDLK_LEFT || (k == SDLK_BACKSPACE && !ui_pk_filter[0])) {
            ui_pk_up();
        } else if (k == SDLK_BACKSPACE) {
            size_t n = strlen(ui_pk_filter);

            if (ctrl) {
                ui_pk_filter[0] = 0;
            } else {
                while (n > 0 && (ui_pk_filter[n - 1] & 0xC0) == 0x80)
                    n--;                        /* a whole character */
                if (n > 0)
                    ui_pk_filter[n - 1] = 0;
            }
            ui_pk_search_start();
        } else if (k == SDLK_SPACE && !ui_pk_filter[0]) {
            {
                ui_pk_tick_row(ui_pk_cur);
                ui_pk_cur = ui_pk_grid ? ui_pk_hstep(ui_pk_cur, 1) : ui_pk_vstep(ui_pk_cur, 1);
                ui_pk_touched = 1;
                ui_pk_show_cursor(&L);
                ui_pk_clamp_scroll(&L);
            }
        } else if (ctrl && k == SDLK_a) {        /* v52: Ctrl+A ticks every file, in the order of the list */
            int i;

            for (i = 0; i < ui_pk_nrw; i++) {
                UiPkEnt *e = ui_pk_ent(i);

                if (e && !e->dir && !e->sel) {
                    e->sel = 1;
                    e->ord = ++ui_pk_sel_seq;
                }
            }
        } else if (ctrl && k == SDLK_h) {
            ui_pk_hidden = !ui_pk_hidden;
            ui_pk_reload();
        } else if (ctrl && k == SDLK_f) {
            ui_pk_search_on = 1;
        } else if (ctrl && k == SDLK_l) {
            ui_pk_loc_start();
        } else if (ctrl && k == SDLK_t) {
            ui_pk_toggle_thumbs();
        } else if (ctrl && (k == SDLK_1 || k == SDLK_2)) {
            if (ui_pk_grid != (k == SDLK_2))
                ui_pk_toggle_grid();
        } else if (k == SDLK_F5) {
            ui_pk_dev_next = 0;
            ui_pk_reload();
        } else if (k == SDLK_TAB) {
            ui_pk_all = !ui_pk_all;
            ui_pk_reload();
        }
        return 1;                               /* a picker that is open uses every key */
    }
    return ev->type == SDL_KEYUP;
}

static void ui_pk_start(int item)
{
    const char *home = getenv("HOME");

    if (ui_pk_open || !cur_tab->window)
        return;
    ui_pk_mode = item == 2 ? 2 : 0;              /* v52: Open Media handles files and folders */
    ui_pk_sel_seq = 0;
    ui_pk_all = 0;
    ui_pk_hidden = 0;
    ui_pk_hrow = ui_pk_hnode = ui_pk_hbtn = -1;
    ui_pk_click_row = -2;
    ui_pk_filter[0] = 0;
    ui_pk_search_on = 0;
    ui_pk_loc_on = 0;
    ui_pk_cm_open = 0;
    ui_pk_grid = cfg_pk_grid;
    ui_pk_sortk = av_clip(cfg_pk_sort, 0, 2);
    ui_pk_desc = cfg_pk_desc;
    ui_pk_ssc = 0.0;
    ui_pk_lay_key = -1;
    ui_pk_note_until = 0;
    ui_pk_reveal = 0;
    ui_pk_hist_clear();
    ui_pk_pl[0] = 0;
    ui_pk_tree_build();
    if (!(ui_pk_last[0] && ui_pk_load(ui_pk_last)) && !(home && ui_pk_load(home)) && !ui_pk_load("/")) {
        ui_pk_tree_clear();
        ui_pick_start_zenity(item);             /* nothing can be read: the system dialog is the way out */
        return;
    }
    ui_pk_hist_push();
    ui_pk_dev_next = 0;                         /* look for drives right away */
    ui_menu_open = 0;
    ui_q_open = 0;
    ui_info_open = 0;
    ui_ctx_open = 0;
    ui_tvc_open = 0;
    ui_menu_hover = -1;
    ui_pk_open = 1;
    ui_pk_st = 0.0;                             /* v90c: the search pill starts as its button */
    SDL_StartTextInput();
}

static void ui_pk_close(VideoState *is)
{
    int q;

    ui_pk_open = 0;
    ui_pk_cm_open = 0;
    ui_pk_loc_on = 0;
    ui_pk_nwant = 0;
    ui_pk_thumb_flush();                        /* the thread has nothing more to make */
    ui_pk_free_ents(ui_pk_e, ui_pk_n);
    free(ui_pk_e);
    ui_pk_e = NULL;
    ui_pk_n = ui_pk_cap = 0;
    ui_pk_free_ents(ui_pk_x, ui_pk_nx);
    free(ui_pk_x);
    ui_pk_x = NULL;
    ui_pk_nx = ui_pk_xcap = 0;
    free(ui_pk_rw);
    ui_pk_rw = NULL;
    ui_pk_nrw = ui_pk_crw = 0;
    ui_pk_jq_clear();
    for (q = 0; q < 3; q++) {
        free(ui_pk_jq[q].j);
        memset(&ui_pk_jq[q], 0, sizeof(ui_pk_jq[q]));
    }
    ui_pk_tree_clear();
    free(ui_pk_tn);
    ui_pk_tn = NULL;
    ui_pk_ctn = 0;
    ui_pk_hist_clear();
    ui_pk_filter[0] = 0;
    if (is)
        is->force_refresh = 1;
}

static void refresh_loop_wait_event(VideoState *is, SDL_Event *event) {
    double remaining_time = 0.0;
    SDL_PumpEvents();
    while (!SDL_PeepEvents(event, 1, SDL_GETEVENT, SDL_FIRSTEVENT, SDL_LASTEVENT)) {
        if (!cursor_hidden && !ui_hover && !ui_drag && !ui_menu_open && !ui_prefs_open && !ui_pk_open && av_gettime_relative() - cursor_last_shown > CURSOR_HIDE_DELAY) {
            SDL_ShowCursor(0);
            cursor_hidden = 1;
        }
        if (remaining_time > 0.0)
            av_usleep((int64_t)(remaining_time * 1000000.0));
        UI_TIMED(ui_grow_tick(is));
        UI_TIMED(ui_aspect_tick(is));
        UI_TIMED(ui_inbox_tick(is));
        UI_TIMED(ui_menu_tick(is));
        UI_TIMED(ui_power_tick(is));
        UI_TIMED(ui_sleep_tick(is));
        UI_TIMED(ui_xfade_tick(is));
        UI_TIMED(ui_pause_tick(is));
        UI_TIMED(ui_th_tick(is));
        UI_TIMED(ui_wblur_tick(is));
        UI_TIMED(ui_wave_tick(is));
        UI_TIMED(ui_cover_tick(is));
        UI_TIMED(ui_mpris_tick(is));
        UI_TIMED(ui_pk_scan_tick(is));
        if (ui_q_autoscroll() || ui_pk_busy() || ui_apl_busy())
            is->force_refresh = 1;
        if (is->paused && !is->force_refresh) {     /* paused: the picture is still, but the bars show, move and hide, so keep drawing while they are active */
            static int64_t forced_at = 0;
            int64_t tnow = av_gettime_relative();

            if ((ui_hover || ui_drag || tnow - cursor_last_shown < CURSOR_HIDE_DELAY + 800000) && tnow - forced_at > 30000) {
                forced_at = tnow;
                is->force_refresh = 1;
            }
        }
        if (ui_seek_want)
            ui_seek_flush(is, ui_drag != 1);
        remaining_time = REFRESH_RATE;
        if (is->show_mode != SHOW_MODE_NONE && (!is->paused || is->force_refresh))
            UI_TIMED(video_refresh(is, &remaining_time));
        SDL_PumpEvents();
    }
}

static av_unused void seek_chapter(VideoState *is, int incr)
{
    int64_t pos = get_master_clock(is) * AV_TIME_BASE;
    int i;

    if (!is->ic->nb_chapters)
        return;

    /* find the current chapter */
    for (i = 0; i < is->ic->nb_chapters; i++) {
        AVChapter *ch = is->ic->chapters[i];
        if (av_compare_ts(pos, AV_TIME_BASE_Q, ch->start, ch->time_base) < 0) {
            i--;
            break;
        }
    }

    i += incr;
    i = FFMAX(i, 0);
    if (i >= is->ic->nb_chapters)
        return;

    av_log(NULL, AV_LOG_VERBOSE, "Seeking to chapter %d.\n", i);
    stream_seek(is, av_rescale_q(is->ic->chapters[i]->start, is->ic->chapters[i]->time_base,
                                 AV_TIME_BASE_Q), 0, 0);
}

/* handle an event sent by the GUI */
/* Snap the window to the video's aspect ratio once the user stops resizing. */
static void ui_aspect_tick(VideoState *is)
{
    AVRational sar;
    double ar;
    int w, h, nw, nh;

    if (!ui_aspect_due || av_gettime_relative() < ui_aspect_due)
        return;
    ui_aspect_due = 0;
    if (av_gettime_relative() - ui_fs_toggle_at < 1500000)
        return;                                 /* the window is coming back from full screen: it already has its size */
    if (cfg_keep_window && ui_user_sized && av_gettime_relative() < ui_prog_until)
        return;                                 /* our own size change (the saved window, a new item): the size stays as it is */

    if (is_full_screen || !is->video_st || !is->ic)
        return;
    if (SDL_GetWindowFlags(cur_tab->window) & SDL_WINDOW_MAXIMIZED)
        return;
    if (!is->video_st->codecpar->width || !is->video_st->codecpar->height)
        return;

    SDL_GetWindowSize(cur_tab->window, &w, &h);
    if (w < 260 || h <= UI_MIN_H)
        return;
    {                                           /* a window the system tiled or maximized keeps the size it was given */
        SDL_Rect area;

        if (SDL_GetDisplayUsableBounds(SDL_GetWindowDisplayIndex(cur_tab->window), &area) == 0 && h >= area.h - 40)
            return;
    }

    sar = av_guess_sample_aspect_ratio(is->ic, is->video_st, NULL);
    if (sar.num <= 0 || sar.den <= 0) {
        sar.num = 1;
        sar.den = 1;
    }
    ar = (double)is->video_st->codecpar->width * sar.num /
         ((double)is->video_st->codecpar->height * sar.den);

    nw = w;
    nh = (int)(w / ar + 0.5);
    if (nh > h) {           /* too tall: fit inside the dragged size instead */
        nh = h;
        nw = (int)(h * ar + 0.5);
    }
    if (FFABS(nw - w) <= 1 && FFABS(nh - h) <= 1)
        return;
    ui_prog_until = av_gettime_relative() + 1500000;
    ui_prog_w = nw;
    ui_prog_h = nh;
    if (cfg_keep_window && ui_user_sized) {     /* the snapped size is the size the user chose */
        ui_keep_w = nw;
        ui_keep_h = nh;
    }
    SDL_SetWindowSize(cur_tab->window, nw, nh);
}

/* ---- move and resize the borderless window with the mouse (not in fullscreen) ----
   The title bar moves the window (the window manager does the move, see ui_hit_test). Drag an edge or corner to resize it.
   The size always follows the video's aspect ratio, so there are no black bars. */
#define UI_EDGE_L 1
#define UI_EDGE_R 2
#define UI_EDGE_T 4
#define UI_EDGE_B 8

static int ui_win_mode = 0;     /* 0 = nothing, 1 = moving, 2 = resizing */
static int ui_win_edges = 0;    /* which edges are being dragged (UI_EDGE_*) */
static int ui_gx0, ui_gy0;      /* mouse position on screen when the drag started */
static int ui_wx0, ui_wy0;      /* window position when the drag started */
static int ui_ww0, ui_wh0;      /* window size when the drag started */
static SDL_Cursor *ui_cursors[6];
static int ui_cursor_now = 0;

/* Width / height of the video picture, or 0 if there is no video (audio file) */
static double ui_video_aspect(VideoState *is)
{
    AVRational sar;

    if (!is || !is->video_st || !is->ic ||
        !is->video_st->codecpar->width || !is->video_st->codecpar->height)
        return 0.0;
    sar = av_guess_sample_aspect_ratio(is->ic, is->video_st, NULL);
    if (sar.num <= 0 || sar.den <= 0) {
        sar.num = 1;
        sar.den = 1;
    }
    return (double)is->video_st->codecpar->width * sar.num /
           ((double)is->video_st->codecpar->height * sar.den);
}

/* Which window edges is the point (x, y) near? Returns UI_EDGE_* values added together. */
static int ui_edges_at(int x, int y)
{
    int w, h;
    int e = 0;
    int c = 20;     /* size of the corner zones: only the corners resize the window */

    SDL_GetWindowSize(cur_tab->window, &w, &h);
    if (x < c && y < c)           e = UI_EDGE_L | UI_EDGE_T;
    if (x >= w - c && y < c)      e = UI_EDGE_R | UI_EDGE_T;
    if (x < c && y >= h - c)      e = UI_EDGE_L | UI_EDGE_B;
    if (x >= w - c && y >= h - c) e = UI_EDGE_R | UI_EDGE_B;
    return e;
}

/* Show the right mouse cursor for the edges under the mouse */
static void ui_set_cursor(int edges)
{
    int which = 0;      /* 0 = normal arrow */

    if (edges == UI_EDGE_L || edges == UI_EDGE_R)
        which = 1;      /* left-right arrows */
    else if (edges == UI_EDGE_T || edges == UI_EDGE_B)
        which = 2;      /* up-down arrows */
    else if (edges == (UI_EDGE_L | UI_EDGE_T) || edges == (UI_EDGE_R | UI_EDGE_B))
        which = 3;      /* diagonal, top-left to bottom-right */
    else if (edges)
        which = 4;      /* diagonal, top-right to bottom-left */

    if (!which && ui_ib_over())
        which = 5;      /* v90b: over a text box: the I-beam */
    if (which == ui_cursor_now)
        return;
    ui_cursor_now = which;
    if (!ui_cursors[which]) {
        static const SDL_SystemCursor kinds[6] = {
            SDL_SYSTEM_CURSOR_ARROW, SDL_SYSTEM_CURSOR_SIZEWE, SDL_SYSTEM_CURSOR_SIZENS,
            SDL_SYSTEM_CURSOR_SIZENWSE, SDL_SYSTEM_CURSOR_SIZENESW, SDL_SYSTEM_CURSOR_IBEAM
        };
        ui_cursors[which] = SDL_CreateSystemCursor(kinds[which]);
    }
    if (ui_cursors[which])
        SDL_SetCursor(ui_cursors[which]);
}

/* v90b: after every picture the cursor is set again: a text box can appear or go under a still mouse */
static void ui_ib_apply(void)
{
    int mx = 0, my = 0;

    if (!cur_tab || !cur_tab->window || ui_win_mode == 2)
        return;
    SDL_GetMouseState(&mx, &my);
    ui_set_cursor(is_full_screen ? 0 : ui_edges_at(mx, my));
}

/* Work out the new window size and position while dragging an edge or corner */
static void ui_resize_to(VideoState *is, int gx, int gy)
{
    double ar = ui_video_aspect(is);
    int dx = gx - ui_gx0;
    int dy = gy - ui_gy0;
    int horiz = ui_win_edges & (UI_EDGE_L | UI_EDGE_R);
    int vert  = ui_win_edges & (UI_EDGE_T | UI_EDGE_B);
    int x = ui_wx0, y = ui_wy0;
    int w, h, wx, hy;
    SDL_Rect area;

    /* Width and height the mouse is asking for */
    wx = ui_ww0;
    hy = ui_wh0;
    if (ui_win_edges & UI_EDGE_R) wx += dx;
    if (ui_win_edges & UI_EDGE_L) wx -= dx;
    if (ui_win_edges & UI_EDGE_B) hy += dy;
    if (ui_win_edges & UI_EDGE_T) hy -= dy;
    wx = FFMAX(wx, 320);
    hy = FFMAX(hy, 180);

    /* Biggest size that fits on the screen */
    SDL_GetDisplayUsableBounds(SDL_GetWindowDisplayIndex(cur_tab->window), &area);

    if (ar > 0.0) {
        /* Video: choose the width, then get the height from the aspect ratio */
        int from_h = (int)(hy * ar + 0.5);      /* width that matches the height asked for */

        if (horiz && !vert)
            w = wx;
        else if (vert && !horiz)
            w = from_h;
        else
            w = FFMAX(wx, from_h);              /* corner: follow the bigger one */
        w = av_clip(w, 320, area.w);
        h = (int)(w / ar + 0.5);
        if (h > area.h) {                       /* too tall for the screen */
            h = area.h;
            w = (int)(h * ar + 0.5);
        }
    } else {
        /* No video picture (audio file): resize freely */
        w = FFMIN(wx, area.w);
        h = FFMIN(hy, area.h);
    }

    /* Left and top edges: keep the opposite side where it was */
    if (ui_win_edges & UI_EDGE_L) x = ui_wx0 + ui_ww0 - w;
    if (ui_win_edges & UI_EDGE_T) y = ui_wy0 + ui_wh0 - h;

    SDL_SetWindowPosition(cur_tab->window, x, y);
    SDL_SetWindowSize(cur_tab->window, w, h);
}

/* ---- the title bar: a translucent strip across the top of the window (windowed mode only), drawn over the picture like the seek bar ----
   Close at the left, fullscreen at the right, the name of what plays in the middle.
   The strip between the buttons moves the window: ui_hit_test tells SDL that it is a drag area, so the window manager
   does the move itself. That is why dragging it to the top of the screen maximizes the window, and to the left or right
   side tiles it, like any other window of the desktop. */
#define UI_TB_H     30                  /* height of the strip */
#define UI_TB_BTN   40                  /* width of each button */
#define UI_TB_PAD   22                  /* the corners of the window (to resize it) are left of and right of the buttons */
#define UI_TB_EDGE  5                   /* the top rows stay the window's resize edge */
#define UI_TB_HX0   (UI_TB_PAD + UI_TB_BTN + 4)     /* v90: the Home button starts where the tabs started */
#define UI_TB_HW    30                  /* v90: its width */
#define UI_TB_HOME  34                  /* v90: the room it takes (the tabs start after it) */

static int ui_tb_on = 0;                /* 1 while the strip is drawn */
static int ui_tb_hover = 0;             /* 0 = nothing, 1 = close, 2 = fullscreen */

/* One line, w pixels thick, from (x0, y0) to (x1, y1), in the current draw color */
static void ui_tb_line(double x0, double y0, double x1, double y1, double w)
{
    SDL_Vertex v[4];
    int idx[6] = { 0, 1, 2, 1, 3, 2 }, k;
    Uint8 cr, cg, cb, ca;
    double dx = x1 - x0, dy = y1 - y0, len = sqrt(dx * dx + dy * dy), nx, ny;

    if (len < 0.01)
        return;
    nx = -dy / len * w / 2.0;
    ny = dx / len * w / 2.0;
    SDL_GetRenderDrawColor(renderer, &cr, &cg, &cb, &ca);
    v[0].position.x = (float)(x0 + nx);
    v[0].position.y = (float)(y0 + ny);
    v[1].position.x = (float)(x0 - nx);
    v[1].position.y = (float)(y0 - ny);
    v[2].position.x = (float)(x1 + nx);
    v[2].position.y = (float)(y1 + ny);
    v[3].position.x = (float)(x1 - nx);
    v[3].position.y = (float)(y1 - ny);
    for (k = 0; k < 4; k++) {
        v[k].color.r = cr;
        v[k].color.g = cg;
        v[k].color.b = cb;
        v[k].color.a = ca;
        v[k].tex_coord.x = 0;
        v[k].tex_coord.y = 0;
    }
    SDL_RenderGeometry(renderer, NULL, v, 4, idx, 6);
}

/* A _NET_WM_STATE change for the window (X11 sessions): add = 1 sets it, 0 clears it. Used to clear "show on all workspaces". */
typedef struct {
    int type;
    unsigned long serial;
    int send_event;
    void *display;
    unsigned long window;
    unsigned long message_type;
    int format;
    long l[5];
} UiXCM2;

static void ui_wm_state(const char *name, int add)
{
    SDL_SysWMinfo info;
    static void *xlib = NULL;
    static unsigned long (*x_atom)(void *, const char *, int);
    static unsigned long (*x_root)(void *);
    static int (*x_send)(void *, unsigned long, int, long, void *);
    static int (*x_flush)(void *);
    union { UiXCM2 m; long pad[24]; } ev;

    SDL_VERSION(&info.version);
    if (!cur_tab->window || !SDL_GetWindowWMInfo(cur_tab->window, &info) || info.subsystem != SDL_SYSWM_X11)
        return;
    if (!xlib) {
        xlib = dlopen("libX11.so.6", RTLD_LAZY);
        if (xlib) {
            *(void **)&x_atom = dlsym(xlib, "XInternAtom");
            *(void **)&x_root = dlsym(xlib, "XDefaultRootWindow");
            *(void **)&x_send = dlsym(xlib, "XSendEvent");
            *(void **)&x_flush = dlsym(xlib, "XFlush");
        }
    }
    if (!x_atom || !x_root || !x_send || !x_flush)
        return;
    memset(&ev, 0, sizeof(ev));
    ev.m.type = 33;                             /* ClientMessage */
    ev.m.display = info.info.x11.display;
    ev.m.window = info.info.x11.window;
    ev.m.message_type = x_atom(info.info.x11.display, "_NET_WM_STATE", 0);
    ev.m.format = 32;
    ev.m.l[0] = add ? 1 : 0;                    /* _NET_WM_STATE_ADD / _NET_WM_STATE_REMOVE */
    ev.m.l[1] = (long)x_atom(info.info.x11.display, name, 0);
    ev.m.l[3] = 1;                              /* the source: a normal application */
    x_send(info.info.x11.display, x_root(info.info.x11.display), 0, (1L << 20) | (1L << 19), &ev);
    x_flush(info.info.x11.display);
}

/* v41: the miniplayer follows the mouse while the picture is pressed and moved (the window manager's own move is only for the
   title bar). pd_on: a press is waiting; pd_moved: it has become a drag. */
static int ui_pd_on = 0, ui_pd_moved = 0, ui_pd_gx, ui_pd_gy, ui_pd_wx, ui_pd_wy;
static int64_t ui_last_lclick = 0;              /* time of the last left click in the picture (a second one within half a second = double tap) */

/* ----- picture in picture: the window as a small miniplayer on top, in a corner ----- */
static int ui_pip = 0, ui_pip_was_top = 0, ui_pip_was_max = 0;     /* (was_top, was_max: how the window was before the miniplayer) */
static int ui_pip_x, ui_pip_y, ui_pip_w, ui_pip_h, ui_pip_user, ui_pip_kw, ui_pip_kh;     /* the window as it was */

/* Where the miniplayer was left (x, y and width) is kept in ~/.config/ffplay-custom/miniplayer.conf */
static void ui_pip_conf(char *out, size_t size)
{
    const char *home = getenv("HOME");

    snprintf(out, size, "%s/.config/ffplay-custom/miniplayer.conf", home ? home : "");
}

static void ui_pip_save(void)
{
    char path[1024];
    int x, y, w, h;
    FILE *f;

    if (!ui_pip || !cur_tab->window || ui_grow_on)
        return;
    SDL_GetWindowPosition(cur_tab->window, &x, &y);
    SDL_GetWindowSize(cur_tab->window, &w, &h);
    if (w < 200 || h < 100)
        return;
    ui_pip_conf(path, sizeof(path));
    f = fopen(path, "w");
    if (!f)
        return;
    fprintf(f, "%d %d %d\n", x, y, w);
    fclose(f);
}

static int ui_pip_load(int *x, int *y, int *w)
{
    char path[1024];
    FILE *f;
    int n;

    ui_pip_conf(path, sizeof(path));
    f = fopen(path, "r");
    if (!f)
        return 0;
    n = fscanf(f, "%d %d %d", x, y, w);
    fclose(f);
    return n == 3;
}

/* The miniplayer grows out of its place into the screen (eased, a few tens of steps), then the window goes full screen, which at
   that size changes nothing you can see. Its always on top and show on all workspaces are switched off. 1 = handled. */
#define UI_GROW_US 280000
static int ui_grow_x0, ui_grow_y0, ui_grow_w0, ui_grow_h0, ui_grow_x1, ui_grow_y1, ui_grow_w1, ui_grow_h1;
static int64_t ui_grow_t0 = 0, ui_grow_last = 0;
static int ui_pg_return = 0;                    /* 1 = full screen came from the miniplayer: leaving it goes back to the window before it */
static int64_t ui_pg_restore_at = 0;

static void ui_pip_left_fs(void)
{
    if (ui_pg_return) {
        ui_pg_return = 0;
        ui_pg_restore_at = av_gettime_relative() + 150000;      /* after the window manager has put its own size back */
    }
}

static int ui_pip_grow(VideoState *is)
{
    SDL_Rect db;
    int di;

    if (!ui_pip || !cur_tab->window || is_full_screen || ui_grow_on)
        return 0;
    di = SDL_GetWindowDisplayIndex(cur_tab->window);
    if (di < 0)
        di = 0;
    if (SDL_GetDisplayBounds(di, &db) != 0)
        return 0;                               /* no screen size: the plain way (the caller does it) */
    ui_pip_save();
    SDL_GetWindowPosition(cur_tab->window, &ui_grow_x0, &ui_grow_y0);
    SDL_GetWindowSize(cur_tab->window, &ui_grow_w0, &ui_grow_h0);
    ui_grow_x1 = db.x;
    ui_grow_y1 = db.y;
    ui_grow_w1 = db.w;
    ui_grow_h1 = db.h;
    ui_pip = 0;                                 /* it is no miniplayer any more: what the miniplayer switched on goes off */
    ui_on_top = ui_pip_was_top;
    SDL_SetWindowAlwaysOnTop(cur_tab->window, ui_pip_was_top ? SDL_TRUE : SDL_FALSE);
    ui_wm_state("_NET_WM_STATE_STICKY", 0);
    ui_user_sized = ui_pip_user;
    ui_keep_w = ui_pip_kw;
    ui_keep_h = ui_pip_kh;
    ui_grow_on = 1;
    ui_grow_t0 = av_gettime_relative();
    ui_grow_last = 0;
    ui_fs_toggle_at = ui_grow_t0;
    ui_prog_until = ui_grow_t0 + 2000000;
    if (is)
        is->force_refresh = 1;
    return 1;
}

static void ui_grow_tick(VideoState *is)
{
    int64_t now;
    double f, e;
    int x, y, w, h;

    now = av_gettime_relative();
    if (ui_pg_restore_at && now >= ui_pg_restore_at && cur_tab->window) {    /* out of full screen: the window as it was before the miniplayer */
        ui_pg_restore_at = 0;
        if (!is_full_screen && !ui_maxed) {
            SDL_SetWindowSize(cur_tab->window, ui_pip_w, ui_pip_h);
            SDL_SetWindowPosition(cur_tab->window, ui_pip_x, ui_pip_y);
            ui_prog_w = ui_pip_w;
            ui_prog_h = ui_pip_h;
            ui_fs_toggle_at = now;
            ui_prog_until = now + 2000000;
            if (is)
                is->force_refresh = 1;
        }
    }
    if (!ui_grow_on || !cur_tab->window)
        return;
    if (now - ui_grow_last < 7000)
        return;                                 /* about 140 steps a second at most */
    ui_grow_last = now;
    f = (now - ui_grow_t0) / (double)UI_GROW_US;
    if (f >= 1.0) {
        SDL_SetWindowPosition(cur_tab->window, ui_grow_x1, ui_grow_y1);
        SDL_SetWindowSize(cur_tab->window, ui_grow_w1, ui_grow_h1);
        ui_grow_on = 0;
        is_full_screen = 1;
        ui_fs_toggle_at = now;
        ui_prog_until = now + 2000000;
        SDL_SetWindowFullscreen(cur_tab->window, SDL_WINDOW_FULLSCREEN_DESKTOP);
        SDL_SetWindowSize(cur_tab->window, ui_pip_w, ui_pip_h);      /* where leaving full screen goes: the window as it was before the miniplayer */
        SDL_SetWindowPosition(cur_tab->window, ui_pip_x, ui_pip_y);
        ui_maxed = ui_pip_was_max;              /* a window that filled the screen fills it again */
        ui_pg_return = 1;
        if (is)
            is->force_refresh = 1;
        return;
    }
    e = f < 0.5 ? 4.0 * f * f * f : 1.0 - pow(-2.0 * f + 2.0, 3.0) / 2.0;      /* ease in and out */
    x = ui_grow_x0 + (int)((ui_grow_x1 - ui_grow_x0) * e);
    y = ui_grow_y0 + (int)((ui_grow_y1 - ui_grow_y0) * e);
    w = ui_grow_w0 + (int)((ui_grow_w1 - ui_grow_w0) * e);
    h = ui_grow_h0 + (int)((ui_grow_h1 - ui_grow_h0) * e);
    ui_prog_w = w;
    ui_prog_h = h;
    ui_prog_until = now + 1500000;
    SDL_SetWindowSize(cur_tab->window, w, h);
    SDL_SetWindowPosition(cur_tab->window, x, y);
    if (is)
        is->force_refresh = 1;
}

static void ui_pip_end(void)
{
    if (!ui_pip || !cur_tab->window)
        return;
    ui_pip_save();                              /* v37: where it was left is where it opens next time */
    ui_pip = 0;
    ui_on_top = ui_pip_was_top;                 /* on top again only if it was before */
    SDL_SetWindowAlwaysOnTop(cur_tab->window, ui_pip_was_top ? SDL_TRUE : SDL_FALSE);
    ui_wm_state("_NET_WM_STATE_STICKY", 0);     /* and on this workspace only again */
    ui_fs_toggle_at = av_gettime_relative();    /* the sizes that follow are ours, not the user's */
    ui_prog_until = ui_fs_toggle_at + 2000000;
    ui_prog_w = ui_pip_w;
    ui_prog_h = ui_pip_h;
    SDL_SetWindowSize(cur_tab->window, ui_pip_w, ui_pip_h);
    SDL_SetWindowPosition(cur_tab->window, ui_pip_x, ui_pip_y);
    ui_user_sized = ui_pip_user;
    ui_keep_w = ui_pip_kw;
    ui_keep_h = ui_pip_kh;
    if (ui_pip_was_max)
        ui_max_set(1);                          /* it was the conventional window that fills the screen: it fills it again */
}

static void ui_pip_toggle(VideoState *is)
{
    SDL_Rect ub;
    int di, cw = 16, ch = 9, w, h, px, py;

    if (!cur_tab->window)
        return;
    if (ui_pip) {
        ui_pip_end();
        if (is)
            is->force_refresh = 1;
        return;
    }
    if (is_full_screen) {                       /* leave full screen first, and wait (at most 0.4 s) for the window manager */
        int64_t t0 = av_gettime_relative();

        is_full_screen = 0;
        SDL_SetWindowFullscreen(cur_tab->window, 0);
        SDL_PumpEvents();
        while (av_gettime_relative() - t0 < 400000 &&
               (SDL_GetWindowFlags(cur_tab->window) & (SDL_WINDOW_FULLSCREEN | SDL_WINDOW_FULLSCREEN_DESKTOP))) {
            SDL_Delay(10);
            SDL_PumpEvents();
        }
    }
    ui_pip_was_max = ui_maxed;
    if (ui_maxed)
        ui_max_set(0);
    ui_fs_toggle_at = av_gettime_relative();
    ui_prog_until = ui_fs_toggle_at + 2000000;
    SDL_GetWindowPosition(cur_tab->window, &ui_pip_x, &ui_pip_y);
    SDL_GetWindowSize(cur_tab->window, &ui_pip_w, &ui_pip_h);
    ui_pip_user = ui_user_sized;
    ui_pip_kw = ui_keep_w;
    ui_pip_kh = ui_keep_h;
    if (is && is->video_st && !(is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC) &&
        is->video_st->codecpar->width > 0 && is->video_st->codecpar->height > 0) {
        cw = is->video_st->codecpar->width;     /* the miniplayer has the video's shape */
        ch = is->video_st->codecpar->height;
    }
    di = SDL_GetWindowDisplayIndex(cur_tab->window);
    if (di < 0)
        di = 0;
    if (SDL_GetDisplayUsableBounds(di, &ub) != 0) {
        ub.x = 0;
        ub.y = 0;
        ub.w = 1280;
        ub.h = 720;
    }
    w = av_clip(ub.w / 4, 360, 640);
    h = av_clip(w * ch / cw, 160, FFMAX(ub.h / 2, 160));
    {                                           /* v37: the place and width it was left at, if that is still on a screen */
        int lx, ly, lw, k, nd = SDL_GetNumVideoDisplays(), ok = 0;
        SDL_Rect lb;

        px = ub.x + ub.w - w - 24;
        py = ub.y + ub.h - h - 24;
        if (ui_pip_load(&lx, &ly, &lw)) {
            for (k = 0; k < nd && !ok; k++) {
                if (SDL_GetDisplayUsableBounds(k, &lb) != 0)
                    continue;
                if (lx + lw / 2 >= lb.x && lx + lw / 2 < lb.x + lb.w && ly + 40 >= lb.y && ly + 40 < lb.y + lb.h) {
                    lw = av_clip(lw, 240, lb.w);
                    w = lw;
                    h = av_clip(w * ch / cw, 120, lb.h);
                    px = av_clip(lx, lb.x, lb.x + lb.w - w);
                    py = av_clip(ly, lb.y, lb.y + lb.h - h);
                    ok = 1;
                }
            }
        }
    }
    SDL_SetWindowSize(cur_tab->window, w, h);
    SDL_SetWindowPosition(cur_tab->window, px, py);
    ui_prog_w = w;
    ui_prog_h = h;
    ui_pip_was_top = ui_on_top;
    SDL_SetWindowAlwaysOnTop(cur_tab->window, SDL_TRUE);
    ui_on_top = 1;
    ui_pip = 1;
    ui_user_sized = 1;                          /* the next items of the queue keep the miniplayer's size */
    ui_keep_w = w;
    ui_keep_h = h;
    if (is)
        is->force_refresh = 1;
}

/* ----- v87: the tab strip -----
   The 30 px title strip holds the tabs: [close] [tab] [tab] ... [+] ... [pip] [fullscreen]. All tabs share the one window for
   now (the window and the renderer are copied into a new tab). Switching tabs leaves the old tab's stream open but paused
   ("parked"), and coming back plays it on from where it was; the tabs playing at the same time arrive in v89. The loops
   (event_loop on a video, ui_idle_loop on the idle screen) return when another tab is asked for, and main() then goes on in
   that tab: its parked stream, its queue, or its own idle screen. */
typedef struct {
    int x0, tw, scroll, avail, plus_x;
} UiTabLay;

static int ui_tab_pos(int slot)                 /* where a slot is in the strip (-1 = not there) */
{
    int i;

    for (i = 0; i < ui_ntabs; i++)
        if (ui_tab_order[i] == slot)
            return i;
    return -1;
}

static int ui_tab_cur_pos(void)
{
    return ui_tab_pos((int)(cur_tab - ui_tabs));
}

static void ui_tab_wake(void)                   /* the loops wait for events: give them one */
{
    SDL_Event ev;

    memset(&ev, 0, sizeof(ev));
    ev.type = FF_TAB_EVENT;
    SDL_PushEvent(&ev);
}

static void ui_tab_request(int slot)            /* go to the tab in this slot */
{
    if (slot < 0 || slot >= UI_TAB_MAX || !ui_tabs[slot].used || &ui_tabs[slot] == cur_tab)
        return;
    ui_tab_want = slot;
    ui_tab_wake();
}

static void ui_tab_new(void)                    /* a new tab next to this one, on the idle screen with Open media */
{
    int s, i, p, vol;
    Tab *t, *keep = cur_tab;

    if (!cfg_tabs || ui_ntabs >= UI_TAB_MAX)
        return;
    for (s = 0; s < UI_TAB_MAX && ui_tabs[s].used; s++)
        ;
    if (s >= UI_TAB_MAX)
        return;
    vol = keep->is ? keep->is->audio_volume : ui_session_volume;     /* the volume carries over */
    t = &ui_tabs[s];
    *t = *keep;                                 /* the window and the renderer are shared; the rest is made empty below */
    cur_tab = t;                                /* (the field names are macros for the current tab) */
    q_items = NULL;
    q_count = 0;
    q_pos = -1;
    q_step = 1;
    q_played = NULL;
    q_seq = NULL;
    q_seq_next = 0;
    q_shuffle = 0;
    q_forced = -1;
    q_buried = NULL;
    q_buried_n = 0;
    q_cap = 0;
    q_sleep_item = NULL;
    q_hold = 0;
    q_home = 0;
    q_sleep_end = 0;
    ui_sleep_sel = 0;
    ui_user_skip = 0;
    q_repeat = 0;
    q_user_ended = 0;
    ui_played_any = 0;
    xf_open_gain = 1.0f;
    ui_sleep_gain = 1.0f;
    xf_stream = NULL;
    xf_name = NULL;
    xf_failed = NULL;
    audio_dev = 0;
    ui_session_volume = vol;
    cur_tab = keep;
    t->is = NULL;
    t->used = 1;
    t->parked_paused = 0;
    t->close_at_end = cfg_tab_close_end;        /* v90: Tab Options: the copy above would carry this tab's own value over */
    p = ui_tab_cur_pos() + 1;
    for (i = ui_ntabs; i > p; i--)
        ui_tab_order[i] = ui_tab_order[i - 1];
    ui_tab_order[p] = s;
    ui_ntabs++;
    ui_tab_request(s);
}

/* Free a tab that nothing runs in any more (its stream is closed here if it was parked) */
static void ui_tab_destroy(int slot)
{
    Tab *t = &ui_tabs[slot], *keep = cur_tab;
    int p = ui_tab_pos(slot), i;

    cur_tab = t;                                /* the queue and the audio code work on the current tab */
    ui_xf_abort();
    if (t->is) {
        stream_close(t->is);
        t->is = NULL;
    }
    queue_clear();
    queue_reap();
    av_freep(&q_items);
    av_freep(&q_played);
    av_freep(&q_seq);
    av_freep(&q_buried);
    cur_tab = keep;
    memset(t, 0, sizeof(*t));
    if (p >= 0) {
        for (i = p; i < ui_ntabs - 1; i++)
            ui_tab_order[i] = ui_tab_order[i + 1];
        ui_ntabs--;
    }
}

static void ui_tab_close(int pos)               /* close the tab at this place in the strip */
{
    int slot, to;

    if (ui_ntabs <= 1 || pos < 0 || pos >= ui_ntabs)
        return;
    slot = ui_tab_order[pos];
    if (&ui_tabs[slot] == cur_tab) {            /* the tab that is shown: its loop is left first, then it goes */
        to = ui_tab_order[pos + 1 < ui_ntabs ? pos + 1 : pos - 1];
        ui_tab_close_slot = slot;
        ui_tab_want = to;
        ui_tab_wake();
    } else {
        ui_tab_destroy(slot);
    }
}

static void ui_tab_close_cur(void)
{
    ui_tab_close(ui_tab_cur_pos());
}

/* v90: the Home button: the tab that is shown stops and goes back to its idle screen. Its queue and the place in it are kept, so
   one click on an item of the idle Queue plays it. It is the stop of the sleep timer and of the media keys, with the tab
   remembering it was sent home (Play there goes on with the item it was on). */
static void ui_home_go(VideoState *is)
{
    if (!is || !cfg_tabs)
        return;                                 /* nothing to stop */
    ui_menu_open = 0;
    ui_menu_hover = -1;
    ui_q_open = 0;
    ui_info_open = 0;
    ui_ctx_open = 0;
    ui_q_drag = -1;
    if (ui_tv_on(is))
        ui_tv_exit(is);
    q_hold = 1;
    q_home = 1;
    ui_end_current(is);
}

/* v91: the Preferences window opens over the tab that is shown (the idle screen or a playing one) and closes again. The tiled
   view is left first, as the Home button does: it has no menus or panels of its own over it. */
static void ui_prefs_toggle(void)
{
    VideoState *is = cur_tab->is;

    if (!ui_prefs_open) {
        ui_menu_open = 0;
        ui_menu_hover = -1;
        ui_q_open = 0;
        ui_info_open = 0;
        ui_ctx_open = 0;
        ui_q_drag = -1;
        if (is && ui_tv_on(is))
            ui_tv_exit(is);
        ui_prefs_hover = -1;
    }
    ui_prefs_open = !ui_prefs_open;
    ui_wake();
    if (is)
        is->force_refresh = 1;
}

/* Called by event_loop when another tab was asked for: park the stream (or close it, if this tab is closing) */
static void ui_tab_leave(VideoState *is)
{
    ui_menu_open = 0;
    ui_menu_hover = -1;
    ui_q_open = 0;
    ui_info_open = 0;
    ui_ctx_open = 0;
    ui_q_drag = -1;
    ui_xf_abort();
    if (ui_tab_close_slot == (int)(cur_tab - ui_tabs)) {
        ui_end_stream(is);
        ui_tab_left = 2;
        return;
    }
    if (ui_tv_on(is))
        ui_tv_exit(is);
    ui_session_volume = is->audio_volume;
    if (!is->paused) {
        toggle_pause(is);
        cur_tab->parked_paused = 1;
    } else {
        cur_tab->parked_paused = 0;
    }
    ui_seek_want = 0;
    ui_hover = 0;
    ui_drag = 0;
    ui_tab_left = 1;
}

/* Called by main() at the top of its loop: the tab that was asked for becomes the current one */
static void ui_tab_apply(void)
{
    int to = ui_tab_want;

    if (to < 0)
        return;
    ui_tab_want = -1;
    ui_tab_left = 0;
    if (ui_tab_close_slot >= 0) {
        int cs = ui_tab_close_slot;

        ui_tab_close_slot = -1;
        ui_tab_destroy(cs);
    }
    cur_tab = ui_tabs[to].used ? &ui_tabs[to] : &ui_tabs[ui_tab_order[0]];
    ui_menu_open = 0;
    ui_menu_hover = -1;
    ui_q_open = 0;
    ui_info_open = 0;
    ui_ctx_open = 0;
}

/* A parked stream is shown again: play it on if it was playing, and let it know the window may have changed size meanwhile */
static void ui_tab_resume(VideoState *is)
{
    int w, h;
    char nm[320];
    static char title[400];

    if (cur_tab->parked_paused) {
        toggle_pause(is);
        cur_tab->parked_paused = 0;
    }
    if (q_pos >= 0 && q_pos < q_count) {
        input_filename = q_items[q_pos];
        ui_q_name(q_pos, nm, sizeof(nm));
        snprintf(title, sizeof(title), "ffplay-custom - %s", nm);
        window_title = title;
        if (cur_tab->window)
            SDL_SetWindowTitle(cur_tab->window, title);
    }
    if (cur_tab->window) {
        SDL_GetWindowSize(cur_tab->window, &w, &h);
        is->width = w;
        is->height = h;
    }
    if (is->vis_texture) {
        SDL_DestroyTexture(is->vis_texture);
        is->vis_texture = NULL;
    }
    is->force_refresh = 1;
}

/* The name a tab shows */
static void ui_tab_name(int slot, char *out, size_t size)
{
    Tab *t = &ui_tabs[slot], *keep = cur_tab;

    snprintf(out, size, "New tab");
    if (t->is) {
        cur_tab = t;                            /* ui_q_name reads the current tab's queue */
        if (q_pos >= 0 && q_pos < q_count)
            ui_q_name(q_pos, out, size);
        cur_tab = keep;
    }
}

static void ui_tabs_layout(int w, UiTabLay *L)
{
    int x1 = w - UI_TB_PAD - 3 * UI_TB_BTN - 64;    /* the last 64 px stay empty: the window can still be moved by them (v91: the gear takes a button) */

    L->x0 = UI_TB_PAD + UI_TB_BTN + 4 + (cfg_home ? UI_TB_HOME : 0);
    L->avail = FFMAX(x1 - L->x0 - 30, 60);
    L->tw = av_clip(L->avail / FFMAX(ui_ntabs, 1), 72, 190);
    L->scroll = 0;
    if (L->tw * ui_ntabs > L->avail)            /* more tabs than room: the strip slides so the current tab shows */
        L->scroll = FFMAX(0, FFMIN((ui_tab_cur_pos() + 1) * L->tw - L->avail, L->tw * ui_ntabs - L->avail));
    L->plus_x = L->x0 + FFMIN(L->tw * ui_ntabs, L->avail) + 2;
}

/* What is at x, y of the strip: 0 = nothing, 1 = a tab, 2 = a tab's close cross, 3 = the + button, 4 = the Home button (v90) (idx = the tab's place) */
static int ui_tabs_hit(int w, int x, int y, int *idx)
{
    UiTabLay L;
    int i, tx;

    if (!cfg_tabs || y < UI_TB_EDGE || y >= UI_TB_H)
        return 0;
    if (cfg_home && x >= UI_TB_HX0 && x < UI_TB_HX0 + UI_TB_HW)
        return 4;                               /* v90: the Home button (idx is not set) */
    ui_tabs_layout(w, &L);
    if (x >= L.x0 && x < L.x0 + L.avail) {
        for (i = 0; i < ui_ntabs; i++) {
            tx = L.x0 + i * L.tw - L.scroll;
            if (x >= tx && x < tx + L.tw) {
                *idx = i;
                return (ui_ntabs > 1 && x >= tx + L.tw - 24) ? 2 : 1;
            }
        }
    }
    if (x >= L.plus_x && x < L.plus_x + 26)
        return 3;
    return 0;
}

/* v88: a tab's card, filled in the current draw color. The corners are 9 px round at Roundness 100 and square at 0 (the same
   setting as the menus, the bars and the panels), like the tabs of a browser. */
static void ui_tab_card(const SDL_Rect *t)
{
    double rad = FFMIN(FFMIN(t->h, t->w) / 2.0, 9.0) * ui_round_k();
    int row;

    for (row = 0; row < t->h; row++) {
        double e = FFMIN(row + 0.5, t->h - row - 0.5);          /* row centre to the nearest top or bottom edge */
        int inset = e < rad ? (int)(rad - sqrt(rad * rad - (rad - e) * (rad - e)) + 0.5) : 0;
        SDL_Rect line = { t->x + inset, t->y + row, t->w - 2 * inset, 1 };

        if (line.w > 0)
            SDL_RenderFillRect(renderer, &line);
    }
}

static void ui_tabs_draw(int w, int cy)
{
    UiTabLay L;
    SDL_Rect clip, bg;
    int i, mx, my, ti = -1, kind, cur = ui_tab_cur_pos();
    char name[300];

    ui_tabs_layout(w, &L);
    SDL_GetMouseState(&mx, &my);
    kind = ui_tabs_hit(w, mx, my, &ti);
    clip.x = L.x0;
    clip.y = 0;
    clip.w = L.avail;
    clip.h = UI_TB_H;
    SDL_RenderSetClipRect(renderer, &clip);
    for (i = 0; i < ui_ntabs; i++) {
        int tx = L.x0 + i * L.tw - L.scroll, active = i == cur, over = kind && kind != 3 && ti == i, cross, lx;

        if (tx + L.tw < L.x0 || tx > L.x0 + L.avail)
            continue;
        bg.x = tx + 2;
        bg.y = 3;
        bg.w = L.tw - 4;
        bg.h = UI_TB_H - 6;
        if (active || over) {                   /* a soft light rounded card for the current tab, a fainter one under the mouse */
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, active ? 46 : 22);
            ui_tab_card(&bg);
        }
        cross = ui_ntabs > 1;
        lx = tx + 10;

        ui_tab_name(ui_tab_order[i], name, sizeof(name));
        {                                       /* v90b: the title in the middle of the tab, the same room on both sides (the cross is at the end) */
            int sp = cross ? 26 : 10;

            ui_fit_text(name, 13, L.tw - 2 * sp);
            lx = tx + (L.tw - ui_text_width(name, 13)) / 2;
        }
        ui_label(lx, cy, name, 13, 235, 235, 235, active ? 240 : 170);
        if (cross) {                            /* the close cross */
            int cx = tx + L.tw - 14;

            if (over && kind == 2)
                ui_fan(cx, cy, 9, 0, 6.28318531, 24, 255, 255, 255, 40);
            SDL_SetRenderDrawColor(renderer, 245, 245, 245, (over && kind == 2) ? 255 : (active ? 200 : 130));
            ui_tb_line(cx - 3.5, cy - 3.5, cx + 3.5, cy + 3.5, 1.5);
            ui_tb_line(cx - 3.5, cy + 3.5, cx + 3.5, cy - 3.5, 1.5);
        }
    }
    SDL_RenderSetClipRect(renderer, NULL);
    {                                           /* the + button */
        int px = L.plus_x + 13;

        if (kind == 3)
            ui_fan(px, cy, 11, 0, 6.28318531, 24, 255, 255, 255, 40);
        SDL_SetRenderDrawColor(renderer, 245, 245, 245, kind == 3 ? 255 : 200);
        ui_tb_line(px - 5, cy, px + 5, cy, 1.8);
        ui_tb_line(px, cy - 5, px, cy + 5, 1.8);
    }
    if (cfg_home) {                             /* v90: Home: a small house. It keeps its place and is dimmed when there is nothing to stop */
        int hx = UI_TB_HX0 + UI_TB_HW / 2, can = cur_tab->is != NULL;

        if (kind == 4 && can)
            ui_fan(hx, cy, 12, 0, 6.28318531, 24, 255, 255, 255, 40);
        SDL_SetRenderDrawColor(renderer, 245, 245, 245, can ? (kind == 4 ? 255 : 205) : 80);
        ui_tb_line(hx - 7, cy + 1, hx, cy - 6, 1.6);
        ui_tb_line(hx, cy - 6, hx + 7, cy + 1, 1.6);
        ui_tb_line(hx - 5, cy, hx - 5, cy + 6, 1.6);
        ui_tb_line(hx - 5, cy + 6, hx + 5, cy + 6, 1.6);
        ui_tb_line(hx + 5, cy + 6, hx + 5, cy, 1.6);
    }
}

/* Ctrl+T new tab, Ctrl+W close tab, Ctrl+Tab and Ctrl+Shift+Tab switch. Returns 1 if the key was used. */
static int ui_tab_key(SDL_Event *ev)
{
    int sym = ev->key.keysym.sym, mod = ev->key.keysym.mod, p, n;

    if (!(mod & KMOD_CTRL))
        return 0;
    if (sym == SDLK_COMMA) {                    /* v91: Ctrl+, = the Preferences window (it closes again the same way) */
        ui_prefs_toggle();
        return 1;
    }
    if (!cfg_tabs)
        return 0;
    if (sym == SDLK_t) {
        ui_tab_new();
        return 1;
    }
    if (sym == SDLK_w && ui_ntabs > 1) {
        ui_tab_close_cur();                     /* the last tab stays (Ctrl+W is the old key then) */
        return 1;
    }
    if (sym == SDLK_TAB && ui_ntabs > 1) {
        p = ui_tab_cur_pos();
        n = (p + ((mod & KMOD_SHIFT) ? ui_ntabs - 1 : 1)) % ui_ntabs;
        ui_tab_request(ui_tab_order[n]);
        return 1;
    }
    return 0;
}

static void ui_titlebar_draw(VideoState *is)
{
    SDL_Rect row;
    char name[300];
    int w, h, y, a, sx, sy, cy = UI_TB_H / 2, cx1 = UI_TB_PAD + UI_TB_BTN / 2, cx2;

    ui_tb_on = 0;
    ui_tb_hover = 0;
    if (!cur_tab->window || cursor_hidden || is_full_screen || ui_grow_on)     /* windowed mode only; hides with the cursor like the seek bar */
        return;
    SDL_GetWindowSize(cur_tab->window, &w, &h);
    if (w < 260 || h < UI_MIN_H)
        return;
    ui_tb_on = 1;
    cx2 = w - UI_TB_PAD - UI_TB_BTN / 2;
    {                                           /* which button is the mouse over? */
        int mx, my;

        SDL_GetMouseState(&mx, &my);
        if (my >= UI_TB_EDGE && my < UI_TB_H)
            ui_tb_hover = (mx >= UI_TB_PAD && mx < UI_TB_PAD + UI_TB_BTN) ? 1 :
                          (mx >= w - UI_TB_PAD - UI_TB_BTN && mx < w - UI_TB_PAD) ? 2 :
                          (mx >= w - UI_TB_PAD - 2 * UI_TB_BTN && mx < w - UI_TB_PAD - UI_TB_BTN) ? 3 :
                          (mx >= w - UI_TB_PAD - 3 * UI_TB_BTN && mx < w - UI_TB_PAD - 2 * UI_TB_BTN) ? 4 : 0;   /* v91: 4 = the gear */
    }
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    row.x = 0;
    row.w = w;
    row.h = 1;
    for (y = 0; y < UI_TB_H + 10; y++) {        /* a dark glass strip that fades out along its lower edge */
        a = y < UI_TB_H ? 125 : 125 * (UI_TB_H + 10 - y) / 10;
        row.y = y;
        SDL_SetRenderDrawColor(renderer, 0, 0, 0, a);
        SDL_RenderFillRect(renderer, &row);
    }

    if (ui_tb_hover)                            /* a soft round highlight under the button the mouse is over */
        ui_fan(ui_tb_hover == 1 ? cx1 : ui_tb_hover == 4 ? cx2 - 2 * UI_TB_BTN : ui_tb_hover == 3 ? cx2 - UI_TB_BTN : cx2, cy, 12, 0,
               6.28318531, 28, 255, 255, 255, 40);

    SDL_SetRenderDrawColor(renderer, 245, 245, 245, ui_tb_hover == 1 ? 255 : 200);      /* close: a cross */
    ui_tb_line(cx1 - 5, cy - 5, cx1 + 5, cy + 5, 1.8);
    ui_tb_line(cx1 - 5, cy + 5, cx1 + 5, cy - 5, 1.8);

    SDL_SetRenderDrawColor(renderer, 245, 245, 245, ui_tb_hover == 2 ? 255 : 200);
    for (sx = -1; sx <= 1; sx += 2)
        for (sy = -1; sy <= 1; sy += 2) {
            if (!is_full_screen) {              /* four corners pointing out: go fullscreen */
                ui_tb_line(cx2 + sx * 6, cy + sy * 6, cx2 + sx * 2, cy + sy * 6, 1.8);
                ui_tb_line(cx2 + sx * 6, cy + sy * 6, cx2 + sx * 6, cy + sy * 2, 1.8);
            } else {                            /* four corners pointing in: leave fullscreen */
                ui_tb_line(cx2 + sx * 2, cy + sy * 2, cx2 + sx * 7, cy + sy * 2, 2.0);
                ui_tb_line(cx2 + sx * 2, cy + sy * 2, cx2 + sx * 2, cy + sy * 7, 2.0);
            }
        }

    ui_icon(UI_IC_GEAR, cx2 - 2 * UI_TB_BTN - 8, cy, 16, 245, 245, 245,      /* v91: the Preferences window; lit while it is open */
            (ui_tb_hover == 4 || ui_prefs_open) ? 255 : 200);
    {                                           /* picture in picture: a window with a small window in its corner */
        int px = cx2 - UI_TB_BTN;
        SDL_Rect corner;

        SDL_SetRenderDrawColor(renderer, 245, 245, 245, ui_tb_hover == 3 ? 255 : 200);
        ui_tb_line(px - 7, cy - 5, px + 7, cy - 5, 1.6);
        ui_tb_line(px - 7, cy + 5, px + 7, cy + 5, 1.6);
        ui_tb_line(px - 7, cy - 5, px - 7, cy + 5, 1.6);
        ui_tb_line(px + 7, cy - 5, px + 7, cy + 5, 1.6);
        corner.x = px + 1;
        corner.y = cy;
        corner.w = 6;
        corner.h = 5;
        SDL_RenderFillRect(renderer, &corner);
    }
    if (ui_on_top)                              /* a small dot: the window stays on top */
        ui_fan(cx2 - UI_TB_BTN / 2 - 6, cy, 3, 0, 6.28318531, 16, av_clip(cfg_bar_r + 60, 0, 255),
               av_clip(cfg_bar_g + 60, 0, 255), av_clip(cfg_bar_b + 60, 0, 255), 230);
    if (cfg_tabs) {                             /* v87: the tabs */
        ui_tabs_draw(w, cy);
    } else {                                    /* classic: the name of what plays, in the middle */
        if (is && q_pos >= 0 && q_pos < q_count)
            ui_q_name(q_pos, name, sizeof(name));
        else
            snprintf(name, sizeof(name), "ffplay-custom");
        ui_fit_text(name, 14, w - 2 * (UI_TB_PAD + 3 * UI_TB_BTN + 16));
        ui_label_c(w / 2, cy, name, 14, 235, 235, 235, 210);
    }
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
}

/* Tells SDL which part of the window moves it: the strip between the two buttons. The window manager then does the move. */
static SDL_HitTestResult SDLCALL ui_hit_test(SDL_Window *win, const SDL_Point *area, void *data)
{
    int w, h;

    if (!ui_tb_on || is_full_screen)
        return SDL_HITTEST_NORMAL;
    SDL_GetWindowSize(win, &w, &h);
    if (area->y >= UI_TB_EDGE && area->y < UI_TB_H && area->x >= UI_TB_PAD + UI_TB_BTN && area->x < w - UI_TB_PAD - 3 * UI_TB_BTN) {
        int ti = 0;

        if (ui_tabs_hit(w, area->x, area->y, &ti))
            return SDL_HITTEST_NORMAL;          /* v87: a click on a tab is a click, the empty gutter moves the window */
        return SDL_HITTEST_DRAGGABLE;
    }
    return SDL_HITTEST_NORMAL;
}

/* The window manager's own window menu (always on top, show on all workspaces, move to workspace, move, resize,
   maximize, minimize, close) at the mouse. X11 sessions: the window manager is asked with _GTK_SHOW_WINDOW_MENU. */
typedef struct {
    int type;
    unsigned long serial;
    int send_event;
    void *display;
    unsigned long window;
    unsigned long message_type;
    int format;
    long l[5];
} UiXClientMsg;

static void ui_wm_menu(void)
{
    SDL_SysWMinfo info;
    static void *xlib = NULL;
    static unsigned long (*x_atom)(void *, const char *, int);
    static unsigned long (*x_root)(void *);
    static int (*x_send)(void *, unsigned long, int, long, void *);
    static int (*x_flush)(void *);
    union { UiXClientMsg m; long pad[24]; } ev;
    int gx, gy;

    SDL_VERSION(&info.version);
    if (!cur_tab->window || !SDL_GetWindowWMInfo(cur_tab->window, &info))
        return;
    if (info.subsystem != SDL_SYSWM_X11) {      /* no window manager menu to ask for: the one thing it would give us here */
        ui_toggle_on_top();
        return;
    }
    if (!xlib) {
        xlib = dlopen("libX11.so.6", RTLD_LAZY);
        if (xlib) {
            *(void **)&x_atom = dlsym(xlib, "XInternAtom");
            *(void **)&x_root = dlsym(xlib, "XDefaultRootWindow");
            *(void **)&x_send = dlsym(xlib, "XSendEvent");
            *(void **)&x_flush = dlsym(xlib, "XFlush");
        }
    }
    if (!x_atom || !x_root || !x_send || !x_flush)
        return;
    SDL_GetGlobalMouseState(&gx, &gy);
    memset(&ev, 0, sizeof(ev));
    ev.m.type = 33;                             /* ClientMessage */
    ev.m.display = info.info.x11.display;
    ev.m.window = info.info.x11.window;
    ev.m.message_type = x_atom(info.info.x11.display, "_GTK_SHOW_WINDOW_MENU", 0);
    ev.m.format = 32;
    ev.m.l[0] = 0;                              /* the pointer device */
    ev.m.l[1] = gx;
    ev.m.l[2] = gy;
    x_send(info.info.x11.display, x_root(info.info.x11.display), 0, (1L << 20) | (1L << 19), &ev);   /* SubstructureRedirect | SubstructureNotify */
    x_flush(info.info.x11.display);
}

/* Clicks on the two buttons. Returns 1 if the click was used. */
static int ui_titlebar_mouse(VideoState *is, SDL_Event *ev)
{
    int w, h, x, y, hover = 0, tk, ti = 0;

    if (!ui_tb_on || !cur_tab->window || (ev->type != SDL_MOUSEBUTTONDOWN && ev->type != SDL_MOUSEMOTION))
        return 0;
    SDL_GetWindowSize(cur_tab->window, &w, &h);
    x = ev->type == SDL_MOUSEMOTION ? ev->motion.x : ev->button.x;
    y = ev->type == SDL_MOUSEMOTION ? ev->motion.y : ev->button.y;
    if (y >= UI_TB_EDGE && y < UI_TB_H)
        hover = (x >= UI_TB_PAD && x < UI_TB_PAD + UI_TB_BTN) ? 1 : (x >= w - UI_TB_PAD - UI_TB_BTN && x < w - UI_TB_PAD) ? 2 :
                (x >= w - UI_TB_PAD - 2 * UI_TB_BTN && x < w - UI_TB_PAD - UI_TB_BTN) ? 3 :
                (x >= w - UI_TB_PAD - 3 * UI_TB_BTN && x < w - UI_TB_PAD - 2 * UI_TB_BTN) ? 4 : 0;
    tk = ui_tabs_hit(w, x, y, &ti);             /* v87: 1 = a tab, 2 = its cross, 3 = the + button */
    if (ev->type == SDL_MOUSEMOTION) {
        if ((hover != ui_tb_hover || tk) && is)
            is->force_refresh = 1;
        ui_tb_hover = hover;
        return 0;                               /* the others still see the movement */
    }
    if (tk) {
        if (ev->button.button == SDL_BUTTON_LEFT) {
            if (tk == 3)
                ui_tab_new();
            else if (tk == 4)
                ui_home_go(is);                 /* v90 */
            else if (tk == 2)
                ui_tab_close(ti);
            else
                ui_tab_request(ui_tab_order[ti]);
            return 1;
        }
        if (ev->button.button == SDL_BUTTON_MIDDLE && tk != 3 && tk != 4) {
            ui_tab_close(ti);                   /* middle click closes, like a browser */
            return 1;
        }
    }
    if (ev->button.button == SDL_BUTTON_RIGHT && y < UI_TB_H) {
        ui_wm_menu();                           /* right click on the title bar: the window manager's menu */
        return 1;
    }
    if (ev->button.button != SDL_BUTTON_LEFT || !hover)
        return 0;
    if (hover == 1) {
        SDL_Event quit;

        memset(&quit, 0, sizeof(quit));
        quit.type = SDL_QUIT;
        SDL_PushEvent(&quit);                   /* the same as closing the window any other way */
    } else if (hover == 4) {
        ui_prefs_toggle();                      /* v91: the gear */
    } else if (hover == 3) {
        ui_pip_toggle(is);
        if (is)
            is->force_refresh = 1;
    } else {
        toggle_full_screen(is);
        if (is)
            is->force_refresh = 1;
    }
    return 1;
}

/* Mouse events for resizing the window by its edges and corners (moving it is the title bar's job).
   Returns 1 if the event was used here, 0 if normal handling should go on. */
static int ui_window_mouse(VideoState *is, SDL_Event *ev)
{
    int gx, gy;
    int edges;

    if (is_full_screen) {
        if (ui_win_mode) {
            ui_win_mode = 0;
            SDL_CaptureMouse(SDL_FALSE);
        }
        ui_set_cursor(0);
        return 0;
    }

    SDL_GetGlobalMouseState(&gx, &gy);

    if (ev->type == SDL_MOUSEBUTTONDOWN) {
        if (ev->button.button != SDL_BUTTON_LEFT)
            return 0;
        edges = ui_edges_at(ev->button.x, ev->button.y);
        if (!edges)
            return 0;                   /* only the edges and corners are ours; a click on the picture goes on */
        if (ui_maxed)
            ui_max_set(0);              /* the window gets its own size back, and the corner is dragged from there */
        ui_win_mode = 2;
        ui_win_edges = edges;
        ui_gx0 = gx;
        ui_gy0 = gy;
        SDL_GetWindowPosition(cur_tab->window, &ui_wx0, &ui_wy0);
        SDL_GetWindowSize(cur_tab->window, &ui_ww0, &ui_wh0);
        SDL_CaptureMouse(SDL_TRUE);
        return 1;
    }
    if (ev->type == SDL_MOUSEMOTION) {
        if (ui_win_mode == 2) {
            ui_resize_to(is, gx, gy);
            ui_wake();
            return 1;
        }
        /* Not resizing: show a resize cursor over the edges */
        ui_set_cursor(ui_edges_at(ev->motion.x, ev->motion.y));
        return 0;
    }
    if (ev->type == SDL_MOUSEBUTTONUP && ev->button.button == SDL_BUTTON_LEFT && ui_win_mode) {
        ui_win_mode = 0;
        SDL_CaptureMouse(SDL_FALSE);
        return 1;
    }
    return 0;
}

/* v81: room on demand. The picker, Preferences, the queue and Media Info are made for a window of a usable size, and the idle
   screen can be a small window (the miniplayer's size). Instead of showing them cramped, the idle window grows around its centre
   to a size they fit (eased), and goes back to the size and place the person had when the last of them closes. Our own size
   changes are not the person's: the next video still opens at the size the person chose. */
#define UI_ROOM_W 860
#define UI_ROOM_H 520
#define UI_ROOM_US 220000
static int ui_room_on = 0;                      /* 1 = the window was grown for a panel (it goes back when the panels close) */
static int ui_room_anim = 0;                    /* 1 = growing, 2 = going back */
static int ui_room_ox, ui_room_oy, ui_room_ow, ui_room_oh;      /* the window as the person had it */
static int ui_room_gx, ui_room_gy, ui_room_gw, ui_room_gh;      /* the window with room */
static int ui_room_fx, ui_room_fy, ui_room_fw, ui_room_fh;      /* where the current move started */
static int ui_room_tgt[4];                      /* where the current move goes: x, y, width, height */
static int64_t ui_room_t0 = 0, ui_room_quiet = 0;

static int ui_room_cramped(void)                /* the idle window is too small for the panels (and was not grown already) */
{
    int w, h;

    if (!ui_idle || !cur_tab->window || ui_room_on || is_full_screen || ui_maxed)
        return 0;
    if (SDL_GetWindowFlags(cur_tab->window) & (SDL_WINDOW_FULLSCREEN | SDL_WINDOW_FULLSCREEN_DESKTOP | SDL_WINDOW_MAXIMIZED))
        return 0;
    SDL_GetWindowSize(cur_tab->window, &w, &h);
    return w < UI_FIT_W || h < UI_FIT_H;
}

static int ui_room_busy(void)                   /* size events in this time are ours */
{
    return ui_room_on || ui_room_anim || av_gettime_relative() < ui_room_quiet;
}

static void ui_room_go(const int *to, int mode)
{
    SDL_GetWindowPosition(cur_tab->window, &ui_room_fx, &ui_room_fy);
    SDL_GetWindowSize(cur_tab->window, &ui_room_fw, &ui_room_fh);
    ui_room_anim = mode;
    ui_room_t0 = av_gettime_relative();
    if (mode == 2) {
        ui_room_tgt[0] = ui_room_ox;
        ui_room_tgt[1] = ui_room_oy;
        ui_room_tgt[2] = ui_room_ow;
        ui_room_tgt[3] = ui_room_oh;
    } else {
        memcpy(ui_room_tgt, to, 4 * sizeof(int));
    }
}

static void ui_room_grow(void)
{
    SDL_Rect ub;
    int x, y, w, h, tw, th, tx, ty, t[4];

    SDL_GetWindowPosition(cur_tab->window, &x, &y);
    SDL_GetWindowSize(cur_tab->window, &w, &h);
    ui_room_ox = x;
    ui_room_oy = y;
    ui_room_ow = w;
    ui_room_oh = h;
    tw = FFMAX(w, UI_ROOM_W);
    th = FFMAX(h, UI_ROOM_H);
    tx = x + w / 2 - tw / 2;
    ty = y + h / 2 - th / 2;
    if (SDL_GetDisplayUsableBounds(SDL_GetWindowDisplayIndex(cur_tab->window), &ub) == 0) {
        tw = FFMIN(tw, ub.w - 32);
        th = FFMIN(th, ub.h - 32);
        tx = av_clip(x + w / 2 - tw / 2, ub.x + 16, FFMAX(ub.x + ub.w - tw - 16, ub.x + 16));
        ty = av_clip(y + h / 2 - th / 2, ub.y + 16, FFMAX(ub.y + ub.h - th - 16, ub.y + 16));
    }
    ui_room_gx = tx;
    ui_room_gy = ty;
    ui_room_gw = tw;
    ui_room_gh = th;
    t[0] = tx;
    t[1] = ty;
    t[2] = tw;
    t[3] = th;
    ui_room_on = 1;
    ui_room_go(t, 1);
}

static void ui_room_tick(void)                  /* once per picture of the idle screen */
{
    int64_t now = av_gettime_relative();
    int want = ui_pk_open || ui_prefs_open || ui_q_open || ui_info_open || ui_ctx_open || ui_apl_busy();
    double k, e;

    if (!cur_tab->window)
        return;
    if (want && !ui_room_on) {
        if (ui_room_cramped())
            ui_room_grow();
    } else if (want && ui_room_anim == 2) {     /* opened again while going back: grow again from where it is */
        int t[4] = { ui_room_gx, ui_room_gy, ui_room_gw, ui_room_gh };

        ui_room_go(t, 1);
    } else if (!want && ui_room_on && ui_room_anim != 2) {
        ui_room_go(NULL, 2);
    }
    if (!ui_room_anim)
        return;
    k = av_clipd((now - ui_room_t0) / (double)UI_ROOM_US, 0.0, 1.0);
    e = k * k * (3.0 - 2.0 * k);
    SDL_SetWindowSize(cur_tab->window, ui_room_fw + (int)((ui_room_tgt[2] - ui_room_fw) * e + 0.5),
                              ui_room_fh + (int)((ui_room_tgt[3] - ui_room_fh) * e + 0.5));
    SDL_SetWindowPosition(cur_tab->window, ui_room_fx + (int)((ui_room_tgt[0] - ui_room_fx) * e + 0.5),
                                  ui_room_fy + (int)((ui_room_tgt[1] - ui_room_fy) * e + 0.5));
    if (k >= 1.0) {
        if (ui_room_anim == 2) {
            ui_room_on = 0;
            screen_width = ui_room_ow;          /* the next video opens at the person's size, not ours */
            screen_height = ui_room_oh;
            ui_room_quiet = now + 400000;       /* the last size events of the move are still to come */
        }
        ui_room_anim = 0;
    }
    ui_wake();
}

static void ui_room_finish(void)                /* leaving the idle screen (something is going to play): the window goes back at once */
{
    if (ui_room_on && cur_tab->window) {
        SDL_SetWindowSize(cur_tab->window, ui_room_ow, ui_room_oh);
        SDL_SetWindowPosition(cur_tab->window, ui_room_ox, ui_room_oy);
        screen_width = ui_room_ow;
        screen_height = ui_room_oh;
    }
    ui_room_on = 0;
    ui_room_anim = 0;
}

/* The idle screen: logo and menu. Returns when something has been added to the queue. */
static void ui_idle_loop(void)
{
    SDL_Event ev;

    if (!cur_tab->window)
        do_exit(NULL);              /* no window to show (-nodisp) */

    /* The window starts hidden, so show it. Keep its size if it was already open. */
    if (!ui_shown_once && (!SDL_GetWindowFlags(cur_tab->window) || !(SDL_GetWindowFlags(cur_tab->window) & SDL_WINDOW_SHOWN))) {
        SDL_SetWindowTitle(cur_tab->window, "ffplay-custom");
        if (!is_full_screen)
            SDL_SetWindowSize(cur_tab->window, 960, 540);
        if (ui_start_max)
            ui_max_set(1);                      /* v40: the idle screen opens as the window that fills the screen too */
        SDL_ShowWindow(cur_tab->window);
        ui_shown_once = 1;
        if (is_full_screen)
            SDL_SetWindowFullscreen(cur_tab->window, SDL_WINDOW_FULLSCREEN_DESKTOP);
    }
    if (cursor_hidden) {
        SDL_ShowCursor(1);
        cursor_hidden = 0;
    }
    SDL_SetWindowTitle(cur_tab->window, "ffplay-custom");      /* the idle screen has no item name */
    ui_idle = 1;
    ui_menu_open = 0;
    ui_menu_hover = -1;
    ui_q_open = 0;
    ui_info_open = 0;
    ui_ctx_open = 0;
    ui_q_drag = -1;

    /* wait here until there is something to play (after a sleep stop: until the user picks something) */
    while (queue_next() >= q_count || (q_hold && q_forced < 0)) {
        ui_inbox_tick(NULL);
        ui_power_tick(NULL);
        ui_sleep_tick(NULL);
        ui_mpris_tick(NULL);
        ui_pk_scan_tick(NULL);
        ui_q_autoscroll();
        ui_room_tick();             /* v81: room on demand */
        while (SDL_PollEvent(&ev)) {
            if (ev.type != SDL_QUIT && ui_apl_event(NULL, &ev))     /* v54: the playlist chooser comes first */
                continue;
            if (ev.type != SDL_QUIT && ui_pk_event(NULL, &ev))      /* v44 */
                continue;
            if (ev.type != SDL_QUIT && ui_prefs_open && ui_prefs_event(NULL, &ev))      /* v46 */
                continue;
            if (ev.type == SDL_KEYDOWN && ui_tab_key(&ev))      /* v87: Ctrl+T, Ctrl+W, Ctrl+Tab */
                continue;
            switch (ev.type) {
            case SDL_QUIT:
                do_exit(NULL);
                break;
            case SDL_KEYDOWN:
                ev.key.keysym.sym = ui_key_translate(ev.key.keysym.sym);   /* the keys chosen in settings.conf */
                if (ev.key.keysym.sym == SDLK_ESCAPE) {
                    if (ui_prefs_open || ui_q_open || ui_info_open || ui_ctx_open) {
                        ui_prefs_open = 0;
                        ui_q_open = 0;
                        ui_info_open = 0;
                        ui_ctx_open = 0;
                    } else if (is_full_screen) {
                        toggle_full_screen(NULL);
                    }
                } else if (ev.key.keysym.sym == SDLK_q)
                    do_exit(NULL);
                else if (ev.key.keysym.sym == SDLK_f)
                    toggle_full_screen(NULL);
                break;
            case SDL_WINDOWEVENT:
                if (ev.window.event == SDL_WINDOWEVENT_SIZE_CHANGED && !ui_room_busy()) {
                    screen_width  = ev.window.data1;    /* the next video opens at this size */
                    screen_height = ev.window.data2;
                    ui_note_size(ev.window.data1, ev.window.data2);
                }
                break;
            case SDL_MOUSEWHEEL:
                ui_queue_wheel(&ev);
                break;
            case SDL_MOUSEBUTTONDOWN:
            case SDL_MOUSEMOTION:
            case SDL_MOUSEBUTTONUP:
                if (ev.type == SDL_MOUSEBUTTONUP && ui_queue_release(&ev))
                    break;
                if (ev.type != SDL_MOUSEBUTTONUP && ui_titlebar_mouse(NULL, &ev))
                    break;
                if (ev.type != SDL_MOUSEBUTTONUP && ui_menu_mouse(NULL, &ev))
                    break;
                ui_window_mouse(NULL, &ev);     /* edges to resize */
                break;
            default:
                break;
            }
        }
        if (ui_tab_want >= 0)       /* v87: another tab was asked for: this idle screen is left as it is */
            break;
        ui_glass_frame(NULL);
        SDL_Delay(16);
    }
    if (ui_tab_want >= 0) {
        ui_room_finish();
        ui_idle = 0;
        return;
    }
    ui_room_finish();               /* v81: a window that was grown for a panel goes back before the video opens */
    q_hold = 0;
    q_home = 0;
    ui_idle = 0;
}

/* Seek by incr seconds: the same as the Left and Right arrow keys */
static void ui_seek_relative(VideoState *is, double incr)
{
    double pos;

    if (seek_by_bytes) {
        pos = -1;
        if (pos < 0 && is->video_stream >= 0)
            pos = frame_queue_last_pos(&is->pictq);
        if (pos < 0 && is->audio_stream >= 0)
            pos = frame_queue_last_pos(&is->sampq);
        if (pos < 0)
            pos = avio_tell(is->ic->pb);
        if (is->ic->bit_rate)
            incr *= is->ic->bit_rate / 8.0;
        else
            incr *= 180000.0;
        pos += incr;
        stream_seek(is, pos, incr, 1);
    } else {
        pos = get_master_clock(is);             /* v39: exactly what ffplay does */
        if (isnan(pos))
            pos = (double)is->seek_pos / AV_TIME_BASE;
        pos += incr;
        if (is->ic->start_time != AV_NOPTS_VALUE && pos < is->ic->start_time / (double)AV_TIME_BASE)
            pos = is->ic->start_time / (double)AV_TIME_BASE;
        ui_precise_next = is->ui_seek_exact &&  /* v41: close key frames: land exactly (not in the last second: nothing there would reach the time) */
                          (is->ic->duration <= 0 || pos < ((is->ic->start_time != AV_NOPTS_VALUE ? is->ic->start_time : 0) + is->ic->duration) / (double)AV_TIME_BASE - 1.0);
        stream_seek(is, (int64_t)(pos * AV_TIME_BASE), (int64_t)(incr * AV_TIME_BASE), 0);
        is->force_refresh = 1;
    }
}

/* Where the mouse is on the bottom strip: 1 = on the seek bar, 2 = on the volume bar, 0 = elsewhere */
static int ui_wheel_zone(VideoState *is)
{
    SDL_Rect sk, vo;
    int mx, my;

    if (!is || !UI_ON(is))
        return 0;
    SDL_GetMouseState(&mx, &my);
    if (!ui_bar_y(is, my))
        return 0;
    ui_layout(is, &sk, &vo);
    if (mx >= vo.x - 10 && mx <= vo.x + vo.w + 10)
        return 2;
    if (mx >= sk.x - 10 && mx <= sk.x + sk.w + 10)
        return 1;
    return 0;
}

/* The mouse wheel and the two finger swipes, as chosen in Preferences (Scroll action): seek, volume or navigation.
   On the volume bar they change the volume and on the seek bar they seek, whatever is chosen. Sideways always navigates. */
static void ui_wheel_action(VideoState *is, SDL_Event *ev)
{
    static double acc = 0.0;
    static int64_t last = 0;
    int64_t now = av_gettime_relative();
    double ax, ay;
    int act, steps, i, zone;

    if (!is || ui_menu_open || ui_prefs_open)
        return;
#if SDL_VERSION_ATLEAST(2, 0, 18)
    ax = ev->wheel.preciseX;
    ay = ev->wheel.preciseY;
#else
    ax = ev->wheel.x;
    ay = ev->wheel.y;
#endif
    if (ev->wheel.direction == SDL_MOUSEWHEEL_FLIPPED) {
        ax = -ax;
        ay = -ay;
    }
    if ((ay == 0.0 || !ui_wheel_zone(is)) && FFABS(ax) > FFABS(ay)) {   /* a sideways swipe: along the tiles of the view, or through the queue (v63: on the seek and volume bars an up or down swipe is never taken for a sideways one) */
        if (ui_tv_on(is))                       /* v39: also the view a pause opened */
            ui_tv_swipe_x(is, ax);
        else
            ui_flow_swipe(is, ev, 0);
        is->force_refresh = 1;
        return;
    }
    if (ay == 0.0)
        return;
    if (av_gettime_relative() < ui_tv_gest_until)
        return;                                 /* v39: the end of the swipe that opened or closed the view moves nothing */
    zone = ui_wheel_zone(is);
    if (ui_pip && !zone && !ui_tv_on(is) && ui_flow_on(is) && q_count > 1) {    /* v63: the miniplayer's music tiles: a swipe over them moves through the queue */
        ui_flow_swipe(is, ev, 1);
        is->force_refresh = 1;
        return;
    }
    if (cfg_tv_list && ui_tv_on(is) && !zone && !ui_sf_active(is) && ui_tv_list_wheel(ay)) {      /* v74: the List view scrolls up and down */
        ui_tv_moving = 1;
        is->force_refresh = 1;
        return;
    }
    if ((ui_tv_q[0] || ui_tv_searching) && ui_tv_on(is) && !zone) {     /* v64: while searching, up and down scroll the page of sections (v65: also when the search was started by a tap) */
        if (ui_tv_q[0])
            ui_tv_vt -= ay * 60.0;              /* a wheel up (or fingers down) goes up the page; fingers up goes down it */
        ui_tv_moving = 1;                       /* v65: with nothing typed yet there are no sections, and the swipe still never closes the view */
        is->force_refresh = 1;
        return;
    }
    act = zone == 1 ? 0 : zone == 2 ? 1 : cfg_wheel;            /* 0 = seek, 1 = volume, 2 = navigation */
    if (!zone && (act == 2 || ui_tv_on(is))) {                  /* v78: over a seek or volume bar the wheel still seeks or changes volume, even in a view */
        if (ui_sf_video(is)) {                  /* v57: over a video the swipes go closed > Stripfilm > all tiles */
            ui_sf_swipe(is, ay);
            is->force_refresh = 1;
            return;
        }
        if (ui_tv_on(is))
            ui_tv_swipe_y(is, ay);
        else
            ui_tv_swipe_open(is, ay);
        is->force_refresh = 1;
        return;
    }
    if (now - last > 300000 || ay * acc < 0.0)
        acc = 0.0;                              /* a new swipe, or the other direction: start from zero */
    last = now;
    acc += ay;
    steps = (int)acc;                           /* whole notches only: a touchpad adds up small moves */
    if (!steps)
        return;
    acc -= steps;
    if (act == 1) {
        for (i = 0; i < FFABS(steps); i++)
            update_volume(is, steps > 0 ? -1 : 1, SDL_VOLUME_STEP);        /* reversed */
    } else {
        ui_seek_relative(is, steps * ui_seek_len(is));        /* the same step as the arrow keys */
    }
    ui_wake();                                  /* the bars show what happened */
    is->force_refresh = 1;
}

static void event_loop(VideoState *cur_stream)
{
    SDL_Event event;
    double incr, pos, frac;

    for (;;) {
        double x;
        refresh_loop_wait_event(cur_stream, &event);
        if (ui_apl_event(cur_stream, &event))   /* v54: the playlist chooser comes first */
            continue;
        if (ui_pk_event(cur_stream, &event))    /* v44: the picker uses the keys, the typing and the wheel while it is open */
            continue;
        if (ui_prefs_open && ui_prefs_event(cur_stream, &event))        /* v46: the sliders */
            continue;
        if (event.type == SDL_KEYDOWN && ui_tab_key(&event))            /* v87: Ctrl+T, Ctrl+W, Ctrl+Tab */
            continue;
        switch (event.type) {
        case SDL_TEXTINPUT:                     /* v37: typing in the tiled view searches */
            if (ui_tv_text(cur_stream, event.text.text))
                cur_stream->force_refresh = 1;
            break;
        case SDL_KEYDOWN:
            if (ui_tv_key(cur_stream, &event)) {    /* v37: the tiled view uses the keys (the letters are the search) */
                cur_stream->force_refresh = 1;
                break;
            }
            event.key.keysym.sym = ui_key_translate(event.key.keysym.sym);   /* the keys chosen in settings.conf */
            if (event.key.keysym.sym == SDLK_ESCAPE) {
                if (ui_menu_open || ui_prefs_open || ui_q_open || ui_info_open || ui_ctx_open) {
                    ui_menu_open = 0;
                    ui_prefs_open = 0;
                    ui_q_open = 0;
                    ui_info_open = 0;
                    ui_ctx_open = 0;
                    cur_stream->force_refresh = 1;
                } else if (is_full_screen) {
                    ui_fs_cycle(cur_stream);            /* like a double tap: the conventional window that fills the screen */
                    cur_stream->force_refresh = 1;
                } else if (ui_pip) {
                    ui_pip_end();                       /* the miniplayer ends: back to where it was entered from */
                    cur_stream->force_refresh = 1;
                } else if (ui_maxed) {
                    ui_max_set(0);
                    cur_stream->force_refresh = 1;
                }
                break;
            }
            if (exit_on_keydown || event.key.keysym.sym == SDLK_q) {
                do_exit(cur_stream);
                break;
            }
            // If we don't yet have a window, skip all key events, because read_thread might still be initializing...
            if (!cur_stream->width)
                continue;
            ui_wake();
            switch (event.key.keysym.sym) {
            case SDLK_TAB:                      /* v37: the tiled queue view (or the two finger swipe up) */
                ui_tv_enter(cur_stream);
                cur_stream->force_refresh = 1;
                break;
            case SDLK_f:
                toggle_full_screen(cur_stream);
                cur_stream->force_refresh = 1;
                break;
            case SDLK_n:
                ui_user_skip = 1;
                q_step = 1;
                ui_end_stream(cur_stream);
                return;
            case SDLK_p:
                ui_user_skip = 1;
                q_step = -1;
                ui_end_stream(cur_stream);
                return;
            case SDLK_SPACE:
                toggle_pause(cur_stream);
                break;
            case SDLK_m:
                toggle_mute(cur_stream);
                break;
            case SDLK_l:                /* the queue view over a video (with audio it is always there): the video keeps playing in its tile */
                if (cur_stream->video_st && !(cur_stream->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC)) {
                    ui_vflow = !ui_vflow;
                    ui_vflow_auto = 0;          /* L was pressed: it stays until L is pressed again (Esc also closes it) */
                    ui_tv_seen = 0;             /* v37: the tiled view starts from the playing video */
                    ui_vflow_t = 0;
                    ui_bd_key[0] = 0;           /* the backdrop takes its colors from the picture of this moment */
                    ui_flow_pos = ui_flow_target = q_pos;       /* the row starts at the playing video, no gliding in */
                    ui_flow_last_q = q_pos;
                    ui_flow_touch = 0;
                    cur_stream->force_refresh = 1;
                }
                break;
            case SDLK_PAGEUP:
            case SDLK_PAGEDOWN:
                break;                  /* Page Up and Page Down do nothing */
            case SDLK_LEFT:
                incr = -ui_seek_len(cur_stream);
                goto do_seek;
            case SDLK_RIGHT:
                incr = ui_seek_len(cur_stream);
                goto do_seek;
            case SDLK_UP:
                update_volume(cur_stream, 1, SDL_VOLUME_STEP);
                break;
            case SDLK_DOWN:
                update_volume(cur_stream, -1, SDL_VOLUME_STEP);
                break;
            do_seek:
                    if (seek_by_bytes) {
                        pos = -1;
                        if (pos < 0 && cur_stream->video_stream >= 0)
                            pos = frame_queue_last_pos(&cur_stream->pictq);
                        if (pos < 0 && cur_stream->audio_stream >= 0)
                            pos = frame_queue_last_pos(&cur_stream->sampq);
                        if (pos < 0)
                            pos = avio_tell(cur_stream->ic->pb);
                        if (cur_stream->ic->bit_rate)
                            incr *= cur_stream->ic->bit_rate / 8.0;
                        else
                            incr *= 180000.0;
                        pos += incr;
                        stream_seek(cur_stream, pos, incr, 1);
                    } else {
                        ui_seek_relative(cur_stream, incr);
                    }
                break;
            default:
                break;
            }
            break;
        case SDL_MOUSEWHEEL:
            if (ui_queue_wheel(&event))
                cur_stream->force_refresh = 1;     /* the queue list scrolls */
            else
                ui_wheel_action(cur_stream, &event);
            break;
        case SDL_MOUSEBUTTONUP:
            if (ui_pd_on && event.button.button == SDL_BUTTON_LEFT) {
                ui_pd_on = 0;
                if (ui_pd_moved) {
                    ui_pd_moved = 0;
                    ui_pip_save();                      /* the new place is kept for the next time */
                    break;
                }
            }
            if (ui_queue_release(&event)) {
                cur_stream->force_refresh = 1;
                break;
            }
            if (ui_window_mouse(cur_stream, &event))
                break;
            ui_mouse(cur_stream, &event);
            break;
        case SDL_MOUSEBUTTONDOWN:
            if (ui_titlebar_mouse(cur_stream, &event) || ui_menu_mouse(cur_stream, &event) ||
                ui_window_mouse(cur_stream, &event) || ui_mouse(cur_stream, &event))
                break;
            if (exit_on_mousedown) {
                do_exit(cur_stream);
                break;
            }
            if (event.button.button == SDL_BUTTON_LEFT) {
                if (av_gettime_relative() - ui_last_lclick <= 500000) {
                    ui_fs_cycle(cur_stream);
                    cur_stream->force_refresh = 1;
                    ui_last_lclick = 0;
                } else {
                    ui_last_lclick = av_gettime_relative();
                }
                if (ui_pip && !ui_grow_on && !is_full_screen && cur_tab->window) {       /* v41: a press on the picture may become a drag */
                    ui_pd_on = 1;
                    ui_pd_moved = 0;
                    SDL_GetGlobalMouseState(&ui_pd_gx, &ui_pd_gy);
                    SDL_GetWindowPosition(cur_tab->window, &ui_pd_wx, &ui_pd_wy);
                }
            }
        case SDL_MOUSEMOTION:
            if (event.type == SDL_MOUSEMOTION && ui_pd_on) {
                int gx, gy;

                if (!(event.motion.state & SDL_BUTTON_LMASK) || !ui_pip || is_full_screen || ui_grow_on) {
                    ui_pd_on = 0;
                } else {
                    SDL_GetGlobalMouseState(&gx, &gy);
                    if (ui_pd_moved || abs(gx - ui_pd_gx) + abs(gy - ui_pd_gy) > 6) {
                        ui_pd_moved = 1;
                        ui_last_lclick = 0;             /* it was a drag, not the first tap of a double tap */
                        SDL_SetWindowPosition(cur_tab->window, ui_pd_wx + gx - ui_pd_gx, ui_pd_wy + gy - ui_pd_gy);
                        break;
                    }
                }
            }
            if (event.type == SDL_MOUSEMOTION &&
                (ui_titlebar_mouse(cur_stream, &event) || ui_menu_mouse(cur_stream, &event) ||
                 ui_window_mouse(cur_stream, &event) || ui_mouse(cur_stream, &event)))
                break;
            if (cursor_hidden) {
                SDL_ShowCursor(1);
                cursor_hidden = 0;
            }
            cursor_last_shown = av_gettime_relative();
            /* Right-click seeking is disabled; the old seek code below never runs */
            break;
            if (event.type == SDL_MOUSEBUTTONDOWN) {
                if (event.button.button != SDL_BUTTON_RIGHT)
                    break;
                x = event.button.x;
            } else {
                if (!(event.motion.state & SDL_BUTTON_RMASK))
                    break;
                x = event.motion.x;
            }
                if (seek_by_bytes || cur_stream->ic->duration <= 0) {
                    uint64_t size =  avio_size(cur_stream->ic->pb);
                    stream_seek(cur_stream, size*x/cur_stream->width, 0, 1);
                } else {
                    int64_t ts;
                    int ns, hh, mm, ss;
                    int tns, thh, tmm, tss;
                    tns  = cur_stream->ic->duration / 1000000LL;
                    thh  = tns / 3600;
                    tmm  = (tns % 3600) / 60;
                    tss  = (tns % 60);
                    frac = x / cur_stream->width;
                    ns   = frac * tns;
                    hh   = ns / 3600;
                    mm   = (ns % 3600) / 60;
                    ss   = (ns % 60);
                    av_log(NULL, AV_LOG_INFO,
                           "Seek to %2.0f%% (%2d:%02d:%02d) of total duration (%2d:%02d:%02d)       \n", frac*100,
                            hh, mm, ss, thh, tmm, tss);
                    ts = frac * cur_stream->ic->duration;
                    if (cur_stream->ic->start_time != AV_NOPTS_VALUE)
                        ts += cur_stream->ic->start_time;
                    stream_seek(cur_stream, ts, 0, 0);
                }
            break;
        case SDL_WINDOWEVENT:
            switch (event.window.event) {
                case SDL_WINDOWEVENT_SHOWN:
                case SDL_WINDOWEVENT_RESTORED:
                case SDL_WINDOWEVENT_FOCUS_GAINED:
                case SDL_WINDOWEVENT_ENTER:
                    ui_vsync_set(1);        /* the window is in sight again */
                    ui_bg_set(0);
                    cur_stream->force_refresh = 1;
                    break;
                case SDL_WINDOWEVENT_LEAVE:
                    ui_hover = 0;
                    ui_hov_x = -1;
                    break;
                case SDL_WINDOWEVENT_SIZE_CHANGED:
                    screen_width  = cur_stream->width  = event.window.data1;
                    screen_height = cur_stream->height = event.window.data2;
                    ui_aspect_due = av_gettime_relative() + 250000;
                    ui_note_size(event.window.data1, event.window.data2);      /* the user sized or tiled the window? */
                    if (cur_stream->vis_texture) {
                        SDL_DestroyTexture(cur_stream->vis_texture);
                        cur_stream->vis_texture = NULL;
                    }
                case SDL_WINDOWEVENT_EXPOSED:
                    cur_stream->force_refresh = 1;
            }
            break;
        case SDL_QUIT:
            do_exit(cur_stream);
            break;
        case FF_TAB_EVENT:                      /* v87: another tab was asked for: this stream is parked (or closed) */
            if (ui_tab_want >= 0) {
                ui_tab_leave(cur_stream);
                return;
            }
            break;
        case FF_QUIT_EVENT:
            /* The item that was started early ended or failed: forget it and carry on with this one */
            if (xf_stream && event.user.data1 == xf_stream) {
                cur_stream->xf_gain = 1.0f;
                xf_failed = xf_name;
                ui_xf_abort();
                break;
            }
            /* The file ended, or n / p / Open was used: the main loop starts the next item */
            if (event.user.data1 != cur_stream)
                break;                  /* leftover from an earlier stream */
            ui_end_stream(cur_stream);
            return;
        default:
            break;
        }
    }
}

static int opt_width(void *optctx, const char *opt, const char *arg)
{
    double num;
    int ret = parse_number(opt, arg, OPT_INT64, 1, INT_MAX, &num);
    if (ret < 0)
        return ret;

    screen_width = num;
    return 0;
}

static int opt_height(void *optctx, const char *opt, const char *arg)
{
    double num;
    int ret = parse_number(opt, arg, OPT_INT64, 1, INT_MAX, &num);
    if (ret < 0)
        return ret;

    screen_height = num;
    return 0;
}

static int opt_format(void *optctx, const char *opt, const char *arg)
{
    file_iformat = av_find_input_format(arg);
    if (!file_iformat) {
        av_log(NULL, AV_LOG_FATAL, "Unknown input format: %s\n", arg);
        return AVERROR(EINVAL);
    }
    return 0;
}

static int opt_sync(void *optctx, const char *opt, const char *arg)
{
    if (!strcmp(arg, "audio"))
        av_sync_type = AV_SYNC_AUDIO_MASTER;
    else if (!strcmp(arg, "video"))
        av_sync_type = AV_SYNC_VIDEO_MASTER;
    else if (!strcmp(arg, "ext"))
        av_sync_type = AV_SYNC_EXTERNAL_CLOCK;
    else {
        av_log(NULL, AV_LOG_ERROR, "Unknown value for %s: %s\n", opt, arg);
        exit(1);
    }
    return 0;
}

static int opt_show_mode(void *optctx, const char *opt, const char *arg)
{
    show_mode = !strcmp(arg, "video") ? SHOW_MODE_VIDEO :
                !strcmp(arg, "waves") ? SHOW_MODE_WAVES :
                !strcmp(arg, "rdft" ) ? SHOW_MODE_RDFT  : SHOW_MODE_NONE;

    if (show_mode == SHOW_MODE_NONE) {
        double num;
        int ret = parse_number(opt, arg, OPT_INT, 0, SHOW_MODE_NB-1, &num);
        if (ret < 0)
            return ret;
        show_mode = num;
    }
    return 0;
}

/* v48b: "file:///home/me/My%20Song.mp3" (what a file manager passes for %U) -> "/home/me/My Song.mp3".
   Returns a new string (av_free it), or NULL when filename is not a file: URI for this computer (it is then used as it is). */
static int ui_hexval(int c)
{
    if (c >= '0' && c <= '9')
        return c - '0';
    if (c >= 'a' && c <= 'f')
        return c - 'a' + 10;
    if (c >= 'A' && c <= 'F')
        return c - 'A' + 10;
    return -1;
}

static char *ui_uri_to_path(const char *filename)
{
    const char *p = filename;
    char *out, *o;

    if (av_strncasecmp(p, "file:/", 6))
        return NULL;                    /* not a file: URI ("file:name" is left to FFmpeg, as before) */
    p += 5;
    if (p[0] == '/' && p[1] == '/') {   /* file://host/path: only an empty host or localhost is this computer */
        p += 2;
        if (*p != '/') {
            if (av_strncasecmp(p, "localhost/", 10))
                return NULL;
            p += 9;                     /* on the "/" after localhost */
        }
    }
    out = av_malloc(strlen(p) + 1);
    if (!out)
        return NULL;
    for (o = out; *p; p++) {
        int h, l;

        if (*p == '%' && (h = ui_hexval((unsigned char)p[1])) >= 0 && (l = ui_hexval((unsigned char)p[2])) >= 0) {
            if (!(h * 16 + l)) {        /* %00 cannot be in a name: leave the whole thing alone */
                av_free(out);
                return NULL;
            }
            *o++ = (char)(h * 16 + l);
            p += 2;
        } else {
            *o++ = *p;
        }
    }
    *o = 0;
    return out;
}

static int opt_input_file(void *optctx, const char *filename)
{
    char *path;

    if (!strcmp(filename, "-"))
        filename = "fd:";
    path = ui_uri_to_path(filename);    /* v48b: a file: URI becomes a plain path */
    if (path)
        filename = path;
    queue_add_path(filename);           /* the queue keeps its own copy */
    if (!input_filename)
        input_filename = filename;      /* used for the window title (a decoded path stays allocated for that) */
    else
        av_free(path);

    return 0;
}

static int opt_codec(void *optctx, const char *opt, const char *arg)
{
   const char *spec = strchr(opt, ':');
   if (!spec) {
       av_log(NULL, AV_LOG_ERROR,
              "No media specifier was specified in '%s' in option '%s'\n",
               arg, opt);
       return AVERROR(EINVAL);
   }
   spec++;
   switch (spec[0]) {
   case 'a' :    audio_codec_name = arg; break;
   case 's' : subtitle_codec_name = arg; break;
   case 'v' :    video_codec_name = arg; break;
   default:
       av_log(NULL, AV_LOG_ERROR,
              "Invalid media specifier '%s' in option '%s'\n", spec, opt);
       return AVERROR(EINVAL);
   }
   return 0;
}

static int dummy;

static const OptionDef options[] = {
    CMDUTILS_COMMON_OPTIONS
    { "x", HAS_ARG, { .func_arg = opt_width }, "force displayed width", "width" },
    { "y", HAS_ARG, { .func_arg = opt_height }, "force displayed height", "height" },
    { "fs", OPT_BOOL, { &is_full_screen }, "force full screen" },
    { "an", OPT_BOOL, { &audio_disable }, "disable audio" },
    { "vn", OPT_BOOL, { &video_disable }, "disable video" },
    { "sn", OPT_BOOL, { &subtitle_disable }, "disable subtitling" },
    { "ast", OPT_STRING | HAS_ARG | OPT_EXPERT, { &wanted_stream_spec[AVMEDIA_TYPE_AUDIO] }, "select desired audio stream", "stream_specifier" },
    { "vst", OPT_STRING | HAS_ARG | OPT_EXPERT, { &wanted_stream_spec[AVMEDIA_TYPE_VIDEO] }, "select desired video stream", "stream_specifier" },
    { "sst", OPT_STRING | HAS_ARG | OPT_EXPERT, { &wanted_stream_spec[AVMEDIA_TYPE_SUBTITLE] }, "select desired subtitle stream", "stream_specifier" },
    { "ss", HAS_ARG | OPT_TIME, { &start_time }, "seek to a given position in seconds", "pos" },
    { "t",  HAS_ARG | OPT_TIME, { &duration }, "play  \"duration\" seconds of audio/video", "duration" },
    { "bytes", OPT_INT | HAS_ARG, { &seek_by_bytes }, "seek by bytes 0=off 1=on -1=auto", "val" },
    { "seek_interval", OPT_FLOAT | HAS_ARG, { &seek_interval }, "set seek interval for left/right keys, in seconds", "seconds" },
    { "nodisp", OPT_BOOL, { &display_disable }, "disable graphical display" },
    { "noborder", OPT_BOOL, { &borderless }, "borderless window" },
    { "alwaysontop", OPT_BOOL, { &alwaysontop }, "window always on top" },
    { "volume", OPT_INT | HAS_ARG, { &startup_volume}, "set startup volume 0=min 100=max", "volume" },
    { "f", HAS_ARG, { .func_arg = opt_format }, "force format", "fmt" },
    { "stats", OPT_BOOL | OPT_EXPERT, { &show_status }, "show status", "" },
    { "fast", OPT_BOOL | OPT_EXPERT, { &fast }, "non spec compliant optimizations", "" },
    { "genpts", OPT_BOOL | OPT_EXPERT, { &genpts }, "generate pts", "" },
    { "drp", OPT_INT | HAS_ARG | OPT_EXPERT, { &decoder_reorder_pts }, "let decoder reorder pts 0=off 1=on -1=auto", ""},
    { "lowres", OPT_INT | HAS_ARG | OPT_EXPERT, { &lowres }, "", "" },
    { "sync", HAS_ARG | OPT_EXPERT, { .func_arg = opt_sync }, "set audio-video sync. type (type=audio/video/ext)", "type" },
    { "autoexit", OPT_BOOL | OPT_EXPERT, { &autoexit }, "exit at the end", "" },
    { "exitonkeydown", OPT_BOOL | OPT_EXPERT, { &exit_on_keydown }, "exit on key down", "" },
    { "exitonmousedown", OPT_BOOL | OPT_EXPERT, { &exit_on_mousedown }, "exit on mouse down", "" },
    { "loop", OPT_INT | HAS_ARG | OPT_EXPERT, { &loop }, "set number of times the playback shall be looped", "loop count" },
    { "framedrop", OPT_BOOL | OPT_EXPERT, { &framedrop }, "drop frames when cpu is too slow", "" },
    { "infbuf", OPT_BOOL | OPT_EXPERT, { &infinite_buffer }, "don't limit the input buffer size (useful with realtime streams)", "" },
    { "window_title", OPT_STRING | HAS_ARG, { &window_title }, "set window title", "window title" },
    { "left", OPT_INT | HAS_ARG | OPT_EXPERT, { &screen_left }, "set the x position for the left of the window", "x pos" },
    { "top", OPT_INT | HAS_ARG | OPT_EXPERT, { &screen_top }, "set the y position for the top of the window", "y pos" },
    { "vf", OPT_EXPERT | HAS_ARG, { .func_arg = opt_add_vfilter }, "set video filters", "filter_graph" },
    { "af", OPT_STRING | HAS_ARG, { &afilters }, "set audio filters", "filter_graph" },
    { "rdftspeed", OPT_INT | HAS_ARG| OPT_AUDIO | OPT_EXPERT, { &rdftspeed }, "rdft speed", "msecs" },
    { "showmode", HAS_ARG, { .func_arg = opt_show_mode}, "select show mode (0 = video, 1 = waves, 2 = RDFT)", "mode" },
    { "i", OPT_BOOL, { &dummy}, "read specified file", "input_file"},
    { "codec", HAS_ARG, { .func_arg = opt_codec}, "force decoder", "decoder_name" },
    { "acodec", HAS_ARG | OPT_STRING | OPT_EXPERT, {    &audio_codec_name }, "force audio decoder",    "decoder_name" },
    { "scodec", HAS_ARG | OPT_STRING | OPT_EXPERT, { &subtitle_codec_name }, "force subtitle decoder", "decoder_name" },
    { "vcodec", HAS_ARG | OPT_STRING | OPT_EXPERT, {    &video_codec_name }, "force video decoder",    "decoder_name" },
    { "autorotate", OPT_BOOL, { &autorotate }, "automatically rotate video", "" },
    { "find_stream_info", OPT_BOOL | OPT_INPUT | OPT_EXPERT, { &find_stream_info },
        "read and decode the streams to fill missing information with heuristics" },
    { "filter_threads", HAS_ARG | OPT_INT | OPT_EXPERT, { &filter_nbthreads }, "number of filter threads per graph" },
    { NULL, },
};

static void show_usage(void)
{
    av_log(NULL, AV_LOG_INFO, "Simple media player\n");
    av_log(NULL, AV_LOG_INFO, "usage: %s [options] input_file\n", program_name);
    av_log(NULL, AV_LOG_INFO, "\n");
}

void show_help_default(const char *opt, const char *arg)
{
    av_log_set_callback(log_callback_help);
    show_usage();
    show_help_options(options, "Main options:", 0, OPT_EXPERT, 0);
    show_help_options(options, "Advanced options:", OPT_EXPERT, 0, 0);
    printf("\n");
    show_help_children(avcodec_get_class(), AV_OPT_FLAG_DECODING_PARAM);
    show_help_children(avformat_get_class(), AV_OPT_FLAG_DECODING_PARAM);
    show_help_children(avfilter_get_class(), AV_OPT_FLAG_FILTERING_PARAM);
    printf("\nWhile playing:\n"
           "q, ESC              quit\n"
           "f                   toggle full screen\n"
           "p, SPC              pause\n"
           "m                   toggle mute\n"
           "9, 0                decrease and increase volume respectively\n"
           "/, *                decrease and increase volume respectively\n"
           "a                   cycle audio channel in the current program\n"
           "v                   cycle video channel\n"
           "t                   cycle subtitle channel in the current program\n"
           "c                   cycle program\n"
           "w                   cycle video filters or show modes\n"
           "s                   activate frame-step mode\n"
           "left/right          seek backward/forward 10 seconds or to custom interval if -seek_interval is set\n"
           "down/up             seek backward/forward 1 minute\n"
           "page down/page up   seek backward/forward 10 minutes\n"
           "right mouse click   seek to percentage in file corresponding to fraction of width\n"
           "left double-click   toggle full screen\n"
           );
}

/* Called from the main */
int main(int argc, char **argv)
{
    int flags, ret;
    VideoState *is;

    init_dynload();

    av_log_set_flags(AV_LOG_SKIP_REPEATED);
    parse_loglevel(argc, argv, options);

    /* register all codecs, demux and protocols */
#if CONFIG_AVDEVICE
    avdevice_register_all();
#endif
    avformat_network_init();

    signal(SIGINT , sigterm_handler); /* Interrupt (ANSI).    */
    signal(SIGTERM, sigterm_handler); /* Termination (ANSI).  */

    show_banner(argc, argv, options);

    ret = parse_options(NULL, argc, argv, options, opt_input_file);
    if (ret < 0)
        exit(ret == AVERROR_EXIT ? 0 : 1);

    /* No input file is fine: the idle screen is shown */

    if (display_disable) {
        video_disable = 1;
    }
    flags = SDL_INIT_VIDEO | SDL_INIT_AUDIO | SDL_INIT_TIMER;
    if (audio_disable)
        flags &= ~SDL_INIT_AUDIO;
    else {
        /* Try to work around an occasional ALSA buffer underflow issue when the
         * period size is NPOT due to ALSA resampling by forcing the buffer size. */
        if (!SDL_getenv("SDL_AUDIO_ALSA_SET_BUFFER_SIZE"))
            SDL_setenv("SDL_AUDIO_ALSA_SET_BUFFER_SIZE","1", 1);
    }
    if (display_disable)
        flags &= ~SDL_INIT_VIDEO;
    /* One player at a time: if one is already running, hand it our files and leave */
    if (!ui_take_lock()) {
        int i;

        for (i = 0; i < q_count; i++) {
            char full[PATH_MAX];

            ui_inbox_send('a', realpath(q_items[i], full) ? full : q_items[i]);
        }
        exit(0);
    }

    settings_load();
    ui_tabs[0].close_at_end = cfg_tab_close_end;    /* v90: Tab Options default */
    ui_key_load();
    SDL_SetHint(SDL_HINT_VIDEODRIVER, "x11,wayland");
    if (SDL_Init (flags)) {
        av_log(NULL, AV_LOG_FATAL, "Could not initialize SDL - %s\n", SDL_GetError());
        av_log(NULL, AV_LOG_FATAL, "(Did you set the DISPLAY variable?)\n");
        exit(1);
    }

    SDL_EventState(SDL_SYSWMEVENT, SDL_IGNORE);
    SDL_EventState(SDL_USEREVENT, SDL_IGNORE);

    if (!display_disable) {
        int flags = SDL_WINDOW_HIDDEN;
        if (alwaysontop)
#if SDL_VERSION_ATLEAST(2,0,5)
            flags |= SDL_WINDOW_ALWAYS_ON_TOP;
#else
            av_log(NULL, AV_LOG_WARNING, "Your SDL version doesn't support SDL_WINDOW_ALWAYS_ON_TOP. Feature will be inactive.\n");
#endif
        flags |= SDL_WINDOW_RESIZABLE;
        if (borderless)
            flags |= SDL_WINDOW_BORDERLESS;

#ifdef SDL_HINT_VIDEO_X11_NET_WM_BYPASS_COMPOSITOR
        SDL_SetHint(SDL_HINT_VIDEO_X11_NET_WM_BYPASS_COMPOSITOR, "0");
#endif
        cur_tab->window = SDL_CreateWindow(program_name, SDL_WINDOWPOS_UNDEFINED, SDL_WINDOWPOS_UNDEFINED, default_width, default_height, flags);
        SDL_SetHint(SDL_HINT_RENDER_SCALE_QUALITY, "linear");
        if (cur_tab->window) {
            renderer = SDL_CreateRenderer(cur_tab->window, -1, SDL_RENDERER_ACCELERATED);
            if (!renderer) {
                av_log(NULL, AV_LOG_WARNING, "Failed to initialize a hardware accelerated renderer: %s\n", SDL_GetError());
                renderer = SDL_CreateRenderer(cur_tab->window, -1, 0);
            }
            if (renderer) {
                if (!SDL_GetRendererInfo(renderer, &renderer_info))
                    av_log(NULL, AV_LOG_VERBOSE, "Initialized %s renderer.\n", renderer_info.name);
            }
        }
        if (!cur_tab->window || !renderer || !renderer_info.num_texture_formats) {
            av_log(NULL, AV_LOG_FATAL, "Failed to create window or renderer: %s", SDL_GetError());
            do_exit(NULL);
        }
        SDL_SetWindowHitTest(cur_tab->window, ui_hit_test, NULL);        /* the title bar moves the window: the window manager does it */
    }

    /* Play the queue. The window stays open between files and when the queue is empty. */
    {
    int missing_run = 0;                        /* v47: how many items in a row were skipped */

    for (;;) {
        int next, skip_dir;

        ui_tab_apply();                         /* v87: another tab was asked for: it is the current one now */
        if (cur_tab->is) {                      /* v87: its stream was parked: carry on with it */
            is = cur_tab->is;
            ui_tab_resume(is);
            goto ui_run_stream;
        }
        if (q_pos >= 0 && q_pos < q_count && q_sleep_item && q_sleep_item == q_items[q_pos]) {
            q_sleep_item = NULL;                /* the item the sleep timer waited for is over */
            ui_sleep_sel = 0;
            if (!ui_user_skip)
                q_hold = 1;                     /* it ended by itself: stop here */
        }
        q_user_ended = ui_user_skip;
        ui_user_skip = 0;
        next = queue_next();                    /* the next item */
        if (next >= q_count && q_repeat == 1 && q_count > 0 && ui_played_any)
            next = 0;                           /* v71: repeat the queue: back to the top, whatever else says the end was reached */

        if (q_hold && q_forced < 0) {           /* stopped by the sleep timer: wait for the user */
            ui_xf_abort();
            ui_idle_loop();
            continue;
        }
        if (next >= q_count) {
            ui_xf_abort();
            if (cfg_quit_when_done && q_count > 0 && ui_played_any) {
                if (cfg_tabs && ui_ntabs > 1) { /* v87: with other tabs open only this tab closes */
                    ui_tab_close_cur();
                    continue;
                }
                do_exit(NULL);                  /* something was played and the queue is done */
            }
            if (cur_tab->close_at_end && cfg_tabs && ui_ntabs > 1 && q_count > 0 && ui_played_any) {
                ui_tab_close_cur();             /* v90: Playback options: this tab closes when its queue ends (the last tab never does: it goes idle) */
                continue;
            }
            ui_idle_loop();                     /* nothing to play: idle screen */
            continue;
        }
        q_pos = next;
        skip_dir = q_step < 0 ? -1 : 1;
        q_step = 1;
        q_played[q_pos] = 1;
        q_forced = -1;
        if (ui_file_missing(q_items[q_pos])) {  /* v47: deleted since it was queued: skip it, the next item plays */
            av_log(NULL, AV_LOG_WARNING, "Skipping '%s': the file is not there any more\n", q_items[q_pos]);
            ui_user_skip = 1;                   /* so repeat-one does not try it again */
            q_step = skip_dir;                  /* going back stays going back */
            if (++missing_run >= FFMAX(q_count, 1)) {   /* every item is missing: wait on the idle screen */
                missing_run = 0;
                q_step = 1;
                ui_xf_abort();
                ui_idle_loop();
            }
            continue;
        }
        missing_run = 0;
        if (cfg_keep_window && ui_user_sized && ui_keep_w >= 260 && ui_keep_h >= 160) {
            screen_width = ui_keep_w;           /* the size the user gave the window, whatever full screen did to screen_width since */
            screen_height = ui_keep_h;
        } else {
            screen_width = screen_height = 0;   /* window follows the next video's size */
        }
        startup_volume = 100;                   /* ffplay converts this each time; keep it fresh */
        input_filename = q_items[q_pos];        /* read_thread and the title use it */
        {                                       /* the window title: ffplay-custom - name, the name the title bar shows */
            static char ui_title[400];
            char nm[320];

            ui_q_name(q_pos, nm, sizeof(nm));
            snprintf(ui_title, sizeof(ui_title), "ffplay-custom - %s", nm);
            window_title = ui_title;
            if (cur_tab->window)
                SDL_SetWindowTitle(cur_tab->window, window_title);
        }
        if (xf_stream && xf_name == q_items[q_pos]) {
            /* it has been playing quietly under the end of the last item: carry on with it */
            is = xf_stream;
            xf_stream = NULL;
            xf_name = NULL;
            is->xf_gain = 1.0f;
        } else {
            ui_xf_abort();
            is = stream_open(q_items[q_pos], file_iformat);
            if (!is) {
                av_log(NULL, AV_LOG_FATAL, "Failed to initialize VideoState!\n");
                continue;                       /* skip it, try the next item */
            }
            if (ui_session_volume >= 0)
                is->audio_volume = ui_session_volume;
        }
ui_run_stream:
        {
            const void *me = is;

            cur_tab->is = is;                   /* v86: the tab knows its stream */
            event_loop(is);                     /* returns when this item is over */
            if (ui_tab_left) {                  /* v87: left for another tab: parked (the stream stays) or closed */
                if (ui_tab_left == 2)
                    cur_tab->is = NULL;
                ui_tab_left = 0;
                continue;
            }
            cur_tab->is = NULL;
            if (ui_failed_is == me) {           /* v47: it could not be opened: it counts as skipped */
                ui_failed_is = NULL;
                ui_user_skip = 1;
            } else {
                ui_played_any = 1;
            }
        }
    }
    }

    /* never returns */

    return 0;
}
