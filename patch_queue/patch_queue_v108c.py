#!/usr/bin/env python3
# v108c: ReCap cover thumbnails (cover art, else a frame from the video), saved in recap_thumbs/ (needs v108b)
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
if "ui_rc_art_make" in s:
    sys.exit("Already applied")
if "UI_RC_RECENT" not in s:
    sys.exit("Apply v108b first, nothing written")
n = 0
def edit(old, new):
    global s, n
    n += 1
    if s.count(old) != 1:
        sys.exit("edit %d failed (%d matches), nothing written: %r" % (n, s.count(old), old[:60]))
    s = s.replace(old, new)
    print("ok:", n)

ART = r'''/* ----- v108c: ReCap thumbnails. One small square JPEG per file in ~/.config/ffplay-custom/recap_thumbs/.
   A worker thread makes and reads them; only the main thread makes textures. They stay if the file is moved or deleted. ----- */
#define UI_RC_ART_PX  160               /* the side of a saved thumbnail */
#define UI_RC_ART_Q   64                /* files waiting for the worker */
#define UI_RC_ART_MAX 256               /* pictures kept as textures */
static struct { char path[PATH_MAX + 1]; } ui_rc_aq[UI_RC_ART_Q];
static struct { uint64_t key; uint8_t *px; int w, h; } ui_rc_ares[UI_RC_ART_Q];
static struct { uint64_t key; int state; SDL_Texture *tex; } ui_rc_art_c[UI_RC_ART_MAX];     /* state 1 asked, 2 ready, 3 none */
static int ui_rc_aqn, ui_rc_aresn, ui_rc_art_n, ui_rc_art_gen;
static SDL_mutex *ui_rc_amx;
static SDL_cond *ui_rc_acv;

static uint64_t ui_rc_art_key(const char *path)
{
    uint64_t h = 1469598103934665603ULL;

    for (; *path; path++)
        h = (h ^ (unsigned char)*path) * 1099511628211ULL;
    return h;
}

static void ui_rc_art_dir(char *out, size_t size)
{
    const char *home = getenv("HOME");

    snprintf(out, size, "%s/.config/ffplay-custom/recap_thumbs", home ? home : "/tmp");
}

static void ui_rc_art_file(char *out, size_t size, uint64_t key)
{
    char dir[PATH_MAX];

    ui_rc_art_dir(dir, sizeof(dir));
    snprintf(out, size, "%s/%016"PRIx64".jpg", dir, key);
}

/* the middle square of a BGRA picture, written as a JPEG */
static void ui_rc_art_save(const uint8_t *px, int w, int h, const char *file, int gen)
{
    const AVCodec *codec = avcodec_find_encoder(AV_CODEC_ID_MJPEG);
    AVCodecContext *cc = codec ? avcodec_alloc_context3(codec) : NULL;
    AVFrame *fr = av_frame_alloc();
    AVPacket *pk = av_packet_alloc();
    struct SwsContext *sws = NULL;
    int side = FFMIN(w, h);
    const uint8_t *src[4] = { px + ((h - side) / 2 * w + (w - side) / 2) * 4 };
    int ls[4] = { w * 4 };
    char tmp[PATH_MAX + 80];
    FILE *f;

    if (!cc || !fr || !pk)
        goto end;
    cc->width = cc->height = fr->width = fr->height = UI_RC_ART_PX;
    cc->pix_fmt = AV_PIX_FMT_YUVJ420P;
    fr->format = cc->pix_fmt;
    cc->time_base = (AVRational){ 1, 25 };
    cc->flags |= AV_CODEC_FLAG_QSCALE;
    cc->global_quality = fr->quality = 3 * FF_QP2LAMBDA;
    if (avcodec_open2(cc, codec, NULL) < 0 || av_frame_get_buffer(fr, 0) < 0)
        goto end;
    sws = sws_getContext(side, side, AV_PIX_FMT_BGRA, UI_RC_ART_PX, UI_RC_ART_PX, AV_PIX_FMT_YUV420P, SWS_BICUBIC, NULL, NULL, NULL);
    if (!sws)
        goto end;
    sws_setColorspaceDetails(sws, sws_getCoefficients(SWS_CS_DEFAULT), 1, sws_getCoefficients(SWS_CS_DEFAULT), 1, 0, 1 << 16, 1 << 16);
    sws_scale(sws, src, ls, 0, side, fr->data, fr->linesize);
    if (avcodec_send_frame(cc, fr) < 0 || avcodec_receive_packet(cc, pk) < 0)
        goto end;
    snprintf(tmp, sizeof(tmp), "%s.tmp", file);
    if ((f = fopen(tmp, "wb"))) {
        int ok = fwrite(pk->data, 1, pk->size, f) == pk->size;

        ok &= !fclose(f);
        SDL_LockMutex(ui_rc_amx);               /* not if the history was cleared meanwhile */
        if (!ok || gen != ui_rc_art_gen || rename(tmp, file))
            remove(tmp);
        SDL_UnlockMutex(ui_rc_amx);
    }
end:
    sws_freeContext(sws);
    av_packet_free(&pk);
    av_frame_free(&fr);
    avcodec_free_context(&cc);
}

static int ui_rc_art_thread(void *arg)
{
    for (;;) {
        char path[PATH_MAX + 1], file[PATH_MAX + 64], dir[PATH_MAX];
        uint8_t *px = NULL;
        int w = 0, h = 0, ok, gen;
        uint64_t key;

        SDL_LockMutex(ui_rc_amx);
        while (!ui_rc_aqn)
            SDL_CondWait(ui_rc_acv, ui_rc_amx);
        av_strlcpy(path, ui_rc_aq[0].path, sizeof(path));
        memmove(&ui_rc_aq[0], &ui_rc_aq[1], --ui_rc_aqn * sizeof(ui_rc_aq[0]));
        gen = ui_rc_art_gen;
        SDL_UnlockMutex(ui_rc_amx);
        key = ui_rc_art_key(path);
        ui_rc_art_file(file, sizeof(file), key);
        if (access(file, R_OK) && ui_pk_thumb_decode(path, &px, &w, &h)) {      /* not saved yet */
            ui_rc_art_dir(dir, sizeof(dir));
            mkdir(dir, 0700);
            ui_rc_art_save(px, w, h, file, gen);
        }
        free(px);
        px = NULL;
        ok = !access(file, R_OK) && ui_pk_thumb_decode(file, &px, &w, &h);
        SDL_LockMutex(ui_rc_amx);
        if (ui_rc_aresn < UI_RC_ART_Q) {
            ui_rc_ares[ui_rc_aresn].key = key;
            ui_rc_ares[ui_rc_aresn].px = ok ? px : NULL;
            ui_rc_ares[ui_rc_aresn].w = w;
            ui_rc_ares[ui_rc_aresn++].h = h;
        } else
            free(px);
        SDL_UnlockMutex(ui_rc_amx);
    }
    return 0;
}

/* ask the worker for the thumbnail of a file; 0 = its list is full, ask again later */
static int ui_rc_art_make(const char *path)
{
    static int started = 0;
    int ok = 0;

    if (!ui_rc_amx) {
        ui_rc_amx = SDL_CreateMutex();
        ui_rc_acv = SDL_CreateCond();
    }
    if (!started) {
        SDL_Thread *t = SDL_CreateThread(ui_rc_art_thread, "rc-thumbs", NULL);

        if (!t)
            return 0;
        SDL_DetachThread(t);
        started = 1;
    }
    SDL_LockMutex(ui_rc_amx);
    if (ui_rc_aqn < UI_RC_ART_Q) {
        av_strlcpy(ui_rc_aq[ui_rc_aqn++].path, path, sizeof(ui_rc_aq[0].path));
        SDL_CondSignal(ui_rc_acv);
        ok = 1;
    }
    SDL_UnlockMutex(ui_rc_amx);
    return ok;
}

static void ui_rc_art_forget(void)      /* drop the textures (the files stay) */
{
    int i;

    for (i = 0; i < ui_rc_art_n; i++)
        if (ui_rc_art_c[i].tex)
            SDL_DestroyTexture(ui_rc_art_c[i].tex);
    ui_rc_art_n = 0;
}

static void ui_rc_art_clear(void)       /* Clear history: the files go too */
{
    char dir[PATH_MAX], file[PATH_MAX + 300];
    struct dirent *e;
    DIR *d;

    if (ui_rc_amx) {
        SDL_LockMutex(ui_rc_amx);
        ui_rc_art_gen++;
        ui_rc_aqn = 0;
    }
    ui_rc_art_dir(dir, sizeof(dir));
    if ((d = opendir(dir))) {
        while ((e = readdir(d)))
            if (strstr(e->d_name, ".jpg")) {
                snprintf(file, sizeof(file), "%s/%s", dir, e->d_name);
                remove(file);
            }
        closedir(d);
    }
    if (ui_rc_amx)
        SDL_UnlockMutex(ui_rc_amx);
    ui_rc_art_forget();
}

/* finished pictures become textures, with the corners cut to the Roundness setting */
static void ui_rc_art_take(void)
{
    double rad = 14.0 * ui_round_k();
    int i, k, x, y;

    if (!ui_rc_amx)
        return;
    SDL_LockMutex(ui_rc_amx);
    for (i = 0; i < ui_rc_aresn; i++) {
        uint8_t *px = ui_rc_ares[i].px;
        int w = ui_rc_ares[i].w, h = ui_rc_ares[i].h;

        for (k = 0; k < ui_rc_art_n && ui_rc_art_c[k].key != ui_rc_ares[i].key; k++);
        if (k < ui_rc_art_n && ui_rc_art_c[k].state == 1) {
            ui_rc_art_c[k].state = 3;
            if (px && (ui_rc_art_c[k].tex = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STATIC, w, h))) {
                for (y = 0; y < h; y++)
                    for (x = 0; x < w; x++) {
                        double dx = rad - (FFMIN(x, w - 1 - x) + 0.5), dy = rad - (FFMIN(y, h - 1 - y) + 0.5);

                        px[(y * w + x) * 4 + 3] = dx > 0 && dy > 0 ? (uint8_t)(255 * av_clipd(rad - hypot(dx, dy) + 0.5, 0, 1)) : 255;
                    }
                SDL_UpdateTexture(ui_rc_art_c[k].tex, NULL, px, w * 4);
                SDL_SetTextureBlendMode(ui_rc_art_c[k].tex, SDL_BLENDMODE_BLEND);
                SDL_SetTextureScaleMode(ui_rc_art_c[k].tex, SDL_ScaleModeLinear);
                ui_rc_art_c[k].state = 2;
            }
        }
        free(px);
    }
    ui_rc_aresn = 0;
    SDL_UnlockMutex(ui_rc_amx);
}

/* draw the thumbnail of a file into r; 0 = there is none (yet) */
static int ui_rc_art_draw(const char *path, const SDL_Rect *r)
{
    uint64_t key;
    int k;

    if (!path)
        return 0;
    ui_rc_art_take();
    key = ui_rc_art_key(path);
    for (k = 0; k < ui_rc_art_n && ui_rc_art_c[k].key != key; k++);
    if (k == ui_rc_art_n) {
        if (k == UI_RC_ART_MAX)
            ui_rc_art_forget(), k = 0;
        if (ui_rc_art_make(path)) {
            ui_rc_art_c[k].key = key;
            ui_rc_art_c[k].state = 1;
            ui_rc_art_c[k].tex = NULL;
            ui_rc_art_n = k + 1;
        }
        return 0;
    }
    if (ui_rc_art_c[k].state != 2)
        return 0;
    SDL_RenderCopy(renderer, ui_rc_art_c[k].tex, NULL, r);
    return 1;
}

'''
A = "static void ui_rc_field(FILE *f, const char *v)\n{"
edit(A, ART + A)
edit("    int ready, video, done;             /* done: already written, do not write it again */\n",
     "    int ready, video, done;             /* done: already written, do not write it again */\n    int thumbed;                        /* v108c: its thumbnail was asked for */\n")
# made at the first counted moment, so it is there even if the file goes later
edit("            p->secs += dt;\n",
     "            p->secs += dt;\n            if (!p->thumbed && p->secs >= (p->dur > 0.0 ? FFMIN(30.0, p->dur / 2.0) : 30.0))\n                p->thumbed = ui_rc_art_make(p->path);\n")
# the last column of the log: the thumbnail's file name
edit('            fprintf(f, "%.0f\\t%.0f\\t%s\\t\\n", p->secs, p->dur, p->video ? "video" : "audio");\n',
     '            fprintf(f, "%.0f\\t%.0f\\t%s\\t%016"PRIx64".jpg\\n", p->secs, p->dur, p->video ? "video" : "audio", ui_rc_art_key(p->path));\n')
# Clear history removes them
edit("    ui_rc_file(name, sizeof(name));\n    remove(name);\n", "    ui_rc_file(name, sizeof(name));\n    remove(name);\n    ui_rc_art_clear();                  /* v108c */\n")
# the tiles show them; the coloured tile stays for files with no picture
edit("    h %= 6;\n", "    h %= 6;\n    if (ui_rc_art_draw(s->path, &r))            /* v108c */\n        return;\n")
edit("        ui_rc_more = 0;\n", "        ui_rc_more = 0;\n        ui_rc_art_forget();             /* v108c: try again for missing ones, and follow Roundness */\n")

open(P, "w", encoding="utf-8").write(s)
print("Done:", n, "edits")
