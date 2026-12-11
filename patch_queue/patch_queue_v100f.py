#!/usr/bin/env python3
"""v100f: one Stripfilm view for songs and videos. Run from ~/build/ffmpeg-6.1.1 on top of v100e.
Nothing is written unless every edit fits."""
import sys

P = "fftools/ffplay.c"
s = open(P, encoding="utf-8", errors="surrogateescape").read()
if "ui_ms_big(" in s:
    sys.exit("v100f is already there, nothing to do")
n = 0

def edit(old, new, what):
    global s, n
    c = s.count(old)
    if c != 1:
        sys.exit("FAILED (%d matches): %s. Nothing was written." % (c, what))
    s = s.replace(old, new)
    n += 1
    print("ok", n, what)

def cut(start, end, new, what):
    """replace everything from start up to (not including) end"""
    a, b = s.find(start), s.find(end)
    if a < 0 or b <= a or s.count(start) != 1 or s.count(end) != 1:
        sys.exit("FAILED: %s. Nothing was written." % what)
    edit(s[a:b], new, what)

# ---------------------------------------------------------------- state
cut("static void ui_ms_fade(void);                   /* v99c */\n",
    "static SDL_Rect ui_ms_cov;                      /* where the cover was on the music screen */\n",
    """static void ui_ms_view(VideoState *is);
/* v100f: songs use the Stripfilm view of the videos, with the music screen as the large tile */
static int ui_sfm;                              /* 1 = the view being drawn is a song's */
static const void *ui_sfm_closing;              /* the tab whose view is on its way back to the music screen */
static int ui_ms_layer;                         /* what ui_ms_draw draws: 0 all, 1 no cover and no lyrics, 2 lyrics only */
static double ui_ms_f = 1.0;                    /* the music screen's size and place inside the large tile */
static int ui_ms_ox, ui_ms_oy;
static int ui_sfm_fits(VideoState *is);
static void ui_ms_big(VideoState *is, double ep, int64_t now);
""", "music view state")

# ---------------------------------------------------------------- when is it a song's view
edit("""    return ui_sf_mode && ui_tv_on(is) && ui_flow_video(is) && !ui_tv_q[0];
}
""", """    return ui_sf_mode && ui_tv_on(is) && (ui_flow_video(is) || ui_sfm_fits(is)) && !ui_tv_q[0];
}

static int ui_sfm_fits(VideoState *is)          /* v100f: a song in a window that has room for the music screen */
{
    return is && is->audio_st && (!is->video_st || (is->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC)) &&
           !ui_pip && q_count > 0 && q_pos >= 0 && q_pos < q_count && is->width >= 560 && is->height >= 360;
}
""", "ui_sfm_fits")

edit("""        ui_tv_audio = 0;
    return ui_flow_video(is) || ui_tv_audio;
""", """        ui_tv_audio = 0;
    if (!ui_tv_audio)
        ui_sfm_closing = NULL;
    return ui_flow_video(is) || ui_tv_audio;
""", "closing ends with the view")

edit("""        return ui_vflow && !ui_vflow_auto;      /* a pause that opened the view by itself leaves the keys alone */
    return 1;
""", """        return ui_vflow && !ui_vflow_auto;      /* a pause that opened the view by itself leaves the keys alone */
    return !ui_sfm_closing;                     /* v100f */
""", "keys while closing")

edit("""    } else if (is->audio_st) {
        ui_tv_audio = 1;
""", """    } else if (is->audio_st) {
        int64_t now = av_gettime_relative();

        if (!ui_sfm_closing || now - ui_lv_t > 350000) {    /* v100f: from the music screen; a closing view turns round where it is */
            ui_lv = ui_lv_v = ui_lay_v = 0.0;
            ui_lay = ui_sf_mode;
        }
        ui_lv_t = now;
        ui_sfm_closing = NULL;
        ui_tv_audio = 1;
""", "opening over a song")

edit("""        ui_vflow_set(is, 0);                    /* the video grows back */
    }
    ui_tv_audio = 0;
""", """        ui_vflow_set(is, 0);                    /* the video grows back */
    }
    if (ui_tv_audio && ui_sfm && ui_sfm_fits(is) && av_gettime_relative() - ui_tv_seen < 350000) {
        ui_sfm_closing = cur_tab;               /* v100f: the music screen grows back, then the view goes */
        ui_vi_until = av_gettime_relative() + 120000;
    } else {
        ui_tv_audio = 0;
    }
""", "closing over a song")

# ---------------------------------------------------------------- one set of steps for both
cut("    if (ui_ms_strip && !ui_flow_video(is) && ui_tv_cap(is)) {   /* v100b",
    "    if (ui_tv_q[0] || ui_tv_searching) {        /* the search ends first",
    """    if (!(ui_flow_video(is) || ui_sfm_fits(is)) || ui_sf_cur(is) != 2)
        return 0;
""", "step back")

# ---------------------------------------------------------------- the strip
edit("""    asp = (ui_live_ok && ui_live_rect.h > 0) ? (double)ui_live_rect.w / ui_live_rect.h : 16.0 / 9.0;
    bwid = aw;
""", """    asp = ui_sfm ? (double)W / H : (ui_live_ok && ui_live_rect.h > 0) ? (double)ui_live_rect.w / ui_live_rect.h : 16.0 / 9.0;
    bwid = aw;
""", "large tile shape for songs")

edit("""    ui_sf_lift_px = fa > 0.02 ? 1 : 0;                  /* the bars""",
     """    ui_sf_lift_px = !ui_sfm && fa > 0.02 ? 1 : 0;       /* the bars""", "no bars on a song's tile")

edit("""    ui_label_c(W / 2, bt.y - 20, name, 18, 255, 255, 255, (int)(255 * fa));

    /* the band behind the strip""", """    if (!ui_sfm)                                /* v100f: the music screen has its own title */
        ui_label_c(W / 2, bt.y - 20, name, 18, 255, 255, 255, (int)(255 * fa));

    /* the band behind the strip""", "title above the tile")

# ---------------------------------------------------------------- the rows leave the artwork to the flying one
edit("""        } else if (ptex) {                      /* it plays under the mouse */""",
     """        } else if (play && ui_sfm && R->sec < 0 && (ui_sf_p > 0.004 || ep < 1.0)) {
            ;                                   /* v100f: the artwork is on its way here: never two of it */
        } else if (ptex) {                      /* it plays under the mouse */""", "grid view slot")

edit("""                ui_flow_quad_round(ui_live_tex, &lr, al, md, 0.0, (int)(FFMIN(lr.w, lr.h) / 11.0 * ep));
        } else if (ptex) {
            ui_flow_quad_round(ptex""", """                ui_flow_quad_round(ui_live_tex, &lr, al, md, 0.0, (int)(FFMIN(lr.w, lr.h) / 11.0 * ep));
        } else if (play && ui_sfm && sec < 0 && (ui_sf_p > 0.004 || ep < 1.0)) {
            ;                                                   /* v100f */
        } else if (ptex) {
            ui_flow_quad_round(ptex""", "list view slot")

# ---------------------------------------------------------------- the view's springs
edit("""    ui_flow_vmode = vm = ui_flow_video(is);
    ui_flow_n = 0;""", """    ui_sfm = ui_tv_audio && ui_sfm_fits(is);    /* v100f */
    ui_flow_vmode = vm = ui_flow_video(is) || ui_sfm;
    ui_flow_n = 0;""", "songs take the video path")

edit("""        double want = ui_vflow ? 1.0 : 0.0, lt = ui_vflow ? ((ui_sf_mode && !ui_tv_q[0]) ? 1.0 : 0.0) : ui_lay;   /* a view that closes keeps its layout */""",
     """        int op = ui_sfm ? !ui_sfm_closing : ui_vflow;
        double want = op ? 1.0 : 0.0, lt = op ? ((ui_sf_mode && !ui_tv_q[0]) ? 1.0 : 0.0) : ui_lay;   /* a view that closes keeps its layout */""",
     "open or closing")

edit("""        if (now - ui_lv_t > 350000) {           /* the view has just opened""",
     """        if (!ui_sfm && now - ui_lv_t > 350000) {    /* the view has just opened""", "songs start from the screen")

edit("""        dtv = ui_lv_t ? av_clipd((now - ui_lv_t) / 1000000.0, 0.0, 0.1) : 0.0;""",
     """        dtv = ui_lv_t ? av_clipd((now - ui_lv_t) / 1000000.0, 0.0, ui_sfm ? 0.05 : 0.1) : 0.0;""", "no jump after a rest")

edit("""        ui_vflow_p = ui_lv;
        ui_vflow_ep = ui_lv;
        ep = ui_lv;""", """        if (!ui_sfm) {
            ui_vflow_p = ui_lv;
            ui_vflow_ep = ui_lv;
        }
        ep = ui_lv;""", "video-only state")

edit("""        ui_vflow_t = now;
    } else {
        ui_sf_p = 0.0;""", """        if (!ui_sfm)
            ui_vflow_t = now;
    } else {
        ui_sf_p = 0.0;""", "video-only clock")

edit("""    if (!ui_tv_q[0] && vm && ui_sf_p > 0.004)
        ui_sf_draw_big(is, ep, now);            /* v60: the large tile, after the rows */
""", """    if (!ui_tv_q[0] && ui_sfm)
        ui_ms_big(is, ep, now);                 /* v100f: the music screen, then only its artwork */
    else if (!ui_tv_q[0] && vm && ui_sf_p > 0.004)
        ui_sf_draw_big(is, ep, now);            /* v60: the large tile, after the rows */
    if (ui_sfm && ui_sfm_closing && ui_lv <= 0.0) {     /* back at the music screen */
        ui_tv_audio = 0;
        ui_sfm_closing = NULL;
    }
""", "draw the large tile")

# ---------------------------------------------------------------- the music screen itself
edit("""    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);

    e = av_dict_get(is->ic->metadata, "title", NULL, 0);
    av_strlcpy(name, e ? e->value : av_basename(path), sizeof(name));""", """    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    if (ui_ms_layer == 2) {                     /* v100f: the lyrics alone */
        ui_ly_draw(is, tc, tw, ty + px * 4, tall ? ly - (int)(36 * k) - 24 : by - 60,
                   now - ui_ms_seek_t < 700000 && dur > 0 ? ui_ms_seek_f * dur :
                   pos - (is->ic->start_time != AV_NOPTS_VALUE ? is->ic->start_time / (double)AV_TIME_BASE : 0),
                   av_clip(H / 36, 15, 30));
        return;
    }

    e = av_dict_get(is->ic->metadata, "title", NULL, 0);
    av_strlcpy(name, e ? e->value : av_basename(path), sizeof(name));""", "lyrics layer")

edit("""    ui_ly_draw(is, tc, tw, ty + px * 4, tall ? ly - (int)(36 * k) - 24 : by - 60,     /* v100 */""",
     """    if (!ui_ms_layer)
    ui_ly_draw(is, tc, tw, ty + px * 4, tall ? ly - (int)(36 * k) - 24 : by - 60,     /* v100 */""", "lyrics only once")

cut("    {                                           /* v99e: the cover, growing out of its tile",
    "/* v100b: the music screen as the large tile, the songs of the queue below it */",
    """    {
        SDL_Rect r = { cx, cy, side, side };
        int rad = side / 18;

        ui_ms_cov = r;
        if (ui_ms_layer) {                      /* v100f: in the view the artwork is drawn on its own */
            ;
        } else if (cov && cw > 0 && ch > 0) {
            ui_flow_quad_round(cov, &r, 255, 255, 0.0, rad);
        } else {
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 28);
            ui_rr_fill(&r, rad);
            r.x += r.w * 3 / 8; r.y += r.h * 3 / 8; r.w /= 4; r.h /= 4;
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 45);
            ui_rr_fill(&r, r.w / 2);
        }
    }
}

""", "cover drawing")

cut("/* v100b: the music screen as the large tile, the songs of the queue below it */",
    "static void ui_ms_set(VideoState *is, int x)\n",
    r"""/* v100f: one layer of the music screen as a picture (premultiplied). mx, my = the pointer in its coordinates. */
static SDL_Texture *ui_ms_snap(VideoState *is, int layer, int mx, int my)
{
    static SDL_Texture *tex[2];
    static int tw[2], th[2];
    SDL_Texture *prev = SDL_GetRenderTarget(renderer);
    SDL_Rect vp, clip;
    int w, h, i = layer - 1, hx = ui_hov_x, hy = ui_hov_y, clipped = SDL_RenderIsClipEnabled(renderer);
    float sx, sy;

    SDL_RenderGetScale(renderer, &sx, &sy);
    SDL_RenderGetViewport(renderer, &vp);
    SDL_RenderGetClipRect(renderer, &clip);
    w = (int)(is->width * sx + 0.5);
    h = (int)(is->height * sy + 0.5);
    if (w < 1 || h < 1)
        return NULL;
    if (!tex[i] || w != tw[i] || h != th[i]) {
        if (tex[i])
            SDL_DestroyTexture(tex[i]);
        tex[i] = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_TARGET, w, h);
        tw[i] = w;
        th[i] = h;
    }
    if (!tex[i] || SDL_SetRenderTarget(renderer, tex[i]))
        return NULL;
    if (SDL_SetTextureBlendMode(tex[i], SDL_ComposeCustomBlendMode(
            SDL_BLENDFACTOR_ONE, SDL_BLENDFACTOR_ONE_MINUS_SRC_ALPHA, SDL_BLENDOPERATION_ADD,
            SDL_BLENDFACTOR_ONE, SDL_BLENDFACTOR_ONE_MINUS_SRC_ALPHA, SDL_BLENDOPERATION_ADD)))
        SDL_SetTextureBlendMode(tex[i], SDL_BLENDMODE_BLEND);   /* a renderer without custom blending */
    SDL_SetTextureScaleMode(tex[i], SDL_ScaleModeLinear);
    SDL_RenderSetScale(renderer, sx, sy);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 0);
    SDL_RenderClear(renderer);
    ui_hov_x = mx;
    ui_hov_y = my;
    ui_ms_layer = layer;
    ui_ms_draw(is);
    ui_ms_layer = 0;
    SDL_SetRenderTarget(renderer, prev);
    SDL_RenderSetScale(renderer, sx, sy);
    SDL_RenderSetViewport(renderer, &vp);
    SDL_RenderSetClipRect(renderer, clipped ? &clip : NULL);
    ui_hov_x = hx;
    ui_hov_y = hy;
    return tex[i];
}

static void ui_ms_view(VideoState *is)          /* the music screen on its own, full window */
{
    ui_ms_f = 1.0;
    ui_ms_ox = ui_ms_oy = 0;
    ui_ms_draw(is);
}

/* v100f: the lyrics fold behind the artwork. "from" is where they are on screen, c is the artwork now, u = 0 flat, 1 hidden.
   A hinge slides to the artwork's edge and the page turns over it, so the artwork (drawn after) covers it. */
static void ui_ms_fold(SDL_Texture *tex, const SDL_Rect *src, int W, int H, const SDL_FRect *from, const SDL_FRect *c,
                       int tall, double u)
{
    enum { N = 14 };
    SDL_Vertex v[2 * (N + 1)];
    int idx[6 * N], i, j;
    double th = M_PI * u, m = ui_sf_smooth(u / 0.5), al = 1.0 - ui_sf_smooth((u - 0.8) / 0.2);
    double a0 = tall ? from->y : from->x, len = tall ? from->h : from->w;        /* along the fold */
    double b0 = tall ? from->x : from->y, br = tall ? from->w : from->h;         /* across it */
    double edge = tall ? c->y + c->h : c->x + c->w;
    double cb0 = (tall ? c->x + c->w * 0.08 : c->y + c->h * 0.08), cbr = (tall ? c->w : c->h) * 0.84;
    double hinge = a0 + (edge - 2 - a0) * m;

    if (al <= 0.0 || src->w <= 0 || src->h <= 0)
        return;
    b0 += (cb0 - b0) * m;
    br += (FFMIN(br, cbr) - br) * m;
    len += (FFMIN(len, (tall ? c->h : c->w) * 0.9) - len) * m;
    for (i = 0; i <= N; i++) {
        double t = i / (double)N, along = hinge + len * t * cos(th);
        double pinch = br * 0.12 * sin(th) * t, shade = al * (1.0 - 0.55 * sin(th) * t);

        for (j = 0; j < 2; j++) {
            SDL_Vertex *p = &v[2 * i + j];
            double across = b0 + (j ? br - pinch : pinch);

            p->position.x = (float)(tall ? across : along);
            p->position.y = (float)(tall ? along : across);
            p->tex_coord.x = (float)((src->x + src->w * (tall ? j : t)) / W);
            p->tex_coord.y = (float)((src->y + src->h * (tall ? t : j)) / H);
            p->color.r = p->color.g = p->color.b = (Uint8)(255 * shade);
            p->color.a = (Uint8)(255 * al);
        }
    }
    for (i = 0; i < N; i++) {
        int *q = &idx[6 * i], b = 2 * i;

        q[0] = b; q[1] = b + 1; q[2] = b + 2; q[3] = b + 1; q[4] = b + 3; q[5] = b + 2;
    }
    SDL_SetTextureAlphaMod(tex, 255);
    SDL_SetTextureColorMod(tex, 255, 255, 255);
    SDL_RenderGeometry(renderer, tex, v, 2 * (N + 1), idx, 6 * N);
}

/* v100f: the large tile of a song. ep = how far the view is open, ui_sf_p = its layout (1 = Stripfilm).
   Everything is a function of those two, so turning round half way runs the same path backwards. */
static void ui_ms_big(VideoState *is, double ep, int64_t now)
{
    int W = is->width, H = is->height, tall = W < H * 11 / 10, y0 = H < 460 ? 46 : 52;
    int y1 = H - ((H < 460 ? 60 : 92) + 24) - 18, cw = 0, ch = 0, al, rad, have;
    double ah = FFMAX(y1 - y0, 40), bw = W * 0.76, bh = bw * H / W;
    double k = ep * av_clipd(1.0 - ui_sf_p, 0.0, 1.0);          /* how far the artwork has gone to its small tile */
    double rest = 1.0 - ui_sf_smooth(k / 0.6), f;
    int hx = ui_hov_x, hy = ui_hov_y, mx, my;
    SDL_Rect bt, slot, box, lyr;
    SDL_FRect pn, c, r, from;
    SDL_Texture *tex, *cov;
    const char *path = q_items[q_pos];

    if (ep < 1.0 || (ui_sf_p > 0.004 && ui_sf_p < 0.996) || ui_sfm_closing)
        ui_vi_until = now + 120000;             /* keep drawing, also while paused */
    if (ep >= 1.0 && ui_sf_p <= 0.004) {        /* landed: the rows draw it from here */
        ui_ms_f = 1.0;
        ui_ms_ox = ui_ms_oy = 0;
        return;
    }
    if (bh > ah) {                              /* the same place as the large tile of a video (ui_sf_draw) */
        bh = ah;
        bw = bh * W / H;
    }
    bt = (SDL_Rect){ W / 2 - (int)bw / 2, y0 + (int)((ah - bh) / 2.0), (int)bw, (int)bh };
    pn.x = (float)(bt.x * ep);
    pn.y = (float)(bt.y * ep);
    pn.w = (float)(W + (bt.w - W) * ep);
    pn.h = (float)(H + (bt.h - H) * ep);
    f = pn.w / W;
    ui_ms_f = f;
    ui_ms_ox = (int)pn.x;
    ui_ms_oy = (int)pn.y;
    mx = hx >= 0 ? (int)((hx - pn.x) / f) : -1;
    my = hx >= 0 ? (int)((hy - pn.y) / f) : -1;

    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    al = (int)(238 * ep * rest);                /* opaque in the strip: the neighbours are behind it */
    if (al > 0) {
        box = (SDL_Rect){ (int)pn.x, (int)pn.y, (int)pn.w, (int)pn.h };
        ui_tv_glow(box.x + box.w / 2.0, box.y + box.h / 2.0, box.w * 0.62, box.h * 0.75, al * 90 / 238);
        SDL_SetRenderDrawColor(renderer, 17, 14, 10, al);
        ui_rr_fill(&box, (int)(18 * ep));
    }
    tex = ui_ms_snap(is, 1, mx, my);            /* titles, bars and buttons: they fade */
    al = (int)(255 * rest);
    if (tex && al > 0) {
        SDL_SetTextureAlphaMod(tex, al);
        SDL_SetTextureColorMod(tex, al, al, al);
        SDL_RenderCopyF(renderer, tex, NULL, &pn);
    }
    c = (SDL_FRect){ (float)(pn.x + ui_ms_cov.x * f), (float)(pn.y + ui_ms_cov.y * f),
                     (float)(ui_ms_cov.w * f), (float)(ui_ms_cov.h * f) };

    have = ui_tv_slot_get(q_pos, &slot, now);
    if (!have)                                  /* its small tile is out of sight: it shrinks to the middle and fades */
        slot = (SDL_Rect){ W / 2 - (int)c.w / 6, H / 2 - (int)c.h / 6, (int)c.w / 3, (int)c.h / 3 };
    r.x = (float)(c.x + (slot.x - c.x) * k);
    r.y = (float)(c.y + (slot.y - c.y) * k);
    r.w = (float)(c.w + (slot.w - c.w) * k);
    r.h = (float)(c.h + (slot.h - c.h) * k);

    ui_ly_area.h = 0;
    tex = ui_ms_snap(is, 2, mx, my);            /* the lyrics, under the artwork */
    if (tex && ui_ly_area.h > 0) {
        lyr = ui_ly_area;
        from = (SDL_FRect){ (float)(pn.x + lyr.x * f), (float)(pn.y + lyr.y * f), (float)(lyr.w * f), (float)(lyr.h * f) };
        ui_ms_fold(tex, &lyr, W, H, &from, &r, tall, ui_sf_smooth(k / 0.8));
    }

    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    al = have ? 255 : (int)(255 * (1.0 - k));
    box = (SDL_Rect){ (int)(r.x + 0.5f), (int)(r.y + 0.5f), (int)(r.w + 0.5f), (int)(r.h + 0.5f) };
    rad = FFMIN(box.w, box.h) / 18;
    cov = ui_cov_get(path, &cw, &ch);
    if (cov && cw > 0 && ch > 0) {
        ui_flow_quad_round(cov, &box, al, 255, 0.0, rad);
    } else {                                    /* no artwork: a solid card, so nothing shows through it */
        SDL_Rect dot = { box.x + box.w * 3 / 8, box.y + box.h * 3 / 8, box.w / 4, box.h / 4 };

        SDL_SetRenderDrawColor(renderer, 40, 36, 31, (int)(al * ui_sf_smooth(ep / 0.3)));
        ui_rr_fill(&box, rad);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 28 * al / 255);
        ui_rr_fill(&box, rad);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 45 * al / 255);
        ui_rr_fill(&dot, dot.w / 2);
    }
    al = (int)(255 * ui_sf_smooth((k - 0.55) / 0.45));  /* it turns into its small tile as it lands */
    if (have && al > 0)
        ui_tv_tile(path, &box, al, 255);
}

""", "the new large tile of a song")

# ---------------------------------------------------------------- mouse and wheel on the music screen
edit("""    } else if (i == 4) {                             /* the queue: the same as Tab */
        ui_tv_enter(is);""", """    } else if (i == 4) {                             /* the queue: the same as Tab */
        if (ui_sf_active(is))
            ui_sf_level(is, 2);                      /* v100f: on from the strip */
        else
            ui_tv_enter(is);""", "queue button")

cut("static int ui_ms_mouse(VideoState *is, SDL_Event *ev)       /* v100b",
    "static int ui_ms_wheel(VideoState *is, double dy)    /* the wheel over",
    """static int ui_ms_mouse(VideoState *is, SDL_Event *ev)       /* v100f: also inside the large tile */
{
    SDL_Event e = *ev;
    int x = 0, y = 0, inside;

    if (!ui_tv_on(is))
        return ui_ms_mouse1(is, ev);
    if (!ui_sf_active(is) || ui_sf_p < 0.98)
        return 0;                               /* the tiles take the mouse */
    if (e.type == SDL_MOUSEMOTION) {
        x = e.motion.x;
        y = e.motion.y;
        e.motion.x = (int)((x - ui_ms_ox) / ui_ms_f);
        e.motion.y = (int)((y - ui_ms_oy) / ui_ms_f);
    } else if (e.type == SDL_MOUSEBUTTONDOWN || e.type == SDL_MOUSEBUTTONUP) {
        x = e.button.x;
        y = e.button.y;
        e.button.x = (int)((x - ui_ms_ox) / ui_ms_f);
        e.button.y = (int)((y - ui_ms_oy) / ui_ms_f);
    }
    inside = x >= ui_ms_ox && x < ui_ms_ox + is->width * ui_ms_f && y >= ui_ms_oy && y < ui_ms_oy + is->height * ui_ms_f;
    if (!inside && !ui_ms_drag)
        return 0;
    if (ui_ms_mouse1(is, &e))
        return 1;
    if (ev->type == SDL_MOUSEBUTTONDOWN && ev->button.button == SDL_BUTTON_LEFT &&
        !(ui_menu_open || ui_prefs_open || ui_q_open || ui_info_open || ui_ctx_open || ui_tvc_open || ui_tvp_open)) {
        ui_tv_exit(is);                         /* a click on the large tile: back to the full screen */
        return 1;
    }
    return 0;
}

""", "mouse in the large tile")

# ---------------------------------------------------------------- the view dispatcher
cut("    int was_ms = ui_ms_on && ui_ms_tab == (const void *)cur_tab;       /* v99f",
    "    ui_ms_on = 0;\n    if (ui_vflow_by_audio && !ui_tv_audio", "", "old way in")

edit("""    if (ui_tv_on(is)) {                         /* v37: the tiled view draws instead */""",
     """    if (ui_sf_mode && ui_vflow && !ui_vflow_by_audio && !ui_tv_audio && ui_sfm_fits(is)) {
        ui_tv_audio = 1;                        /* v100f: a song starts while the Stripfilm view is up: the view stays */
        ui_lv = ui_lay = 1.0;
        ui_lv_v = ui_lay_v = 0.0;
        ui_lv_t = now;
        ui_sfm_closing = NULL;
    }
    if (ui_tv_on(is)) {                         /* v37: the tiled view draws instead */""", "strip stays for the next song")

cut("        ui_ms_from = ui_flow_video(is) ? NULL : (const void *)cur_tab;     /* v99e */",
    "    ui_sf_lift_px = 0;\n    ui_flow_vmode = ui_flow_video(is);",
    """        ui_tv_draw(is);
        ui_ms_on = ui_sfm && (ui_sf_p > 0.5 || ui_lv < 0.5);   /* v100f: the music screen has the controls */
        return;
    }
    ui_sfm = 0;
""", "tiled view branch")

edit("""        ui_ms_on = 1;
        if (ui_ms_tab != (const void *)cur_tab)
            ui_ms_strip = ui_ms_p = ui_ms_pv = 0;
        ui_ms_tab = cur_tab;
        ui_flow_n = 0;""", """        ui_ms_on = 1;
        ui_flow_n = 0;""", "full music screen")

edit("""    if (is)
        ui_ms_fade();
""", "", "old cover overlay")

edit("""    ui_vflow_by_audio = 0;                      /* v98b */
    ui_vflow_auto = 0;
    ui_vflow_p = 0.0;""", """    ui_vflow_by_audio = 0;                      /* v98b */
    ui_sfm_closing = NULL;                      /* v100f */
    ui_sfm = 0;
    ui_vflow_auto = 0;
    ui_vflow_p = 0.0;""", "tab switch")

edit("""    ui_ms_fade();                               /* v99d: the normal drawing needs it too */
""", "", "old cover overlay, second place")

edit("""static const void *ui_ms_tab;
""", "", "unused tab marker")
edit("""/* v100e: where a critically damped spring of rate w is, t seconds after it set off from 0 towards 1 */
static double ui_spring_u(double t, double w)
{
    return 1.0 - (1.0 + w * t) * exp(-w * t);
}
""", "", "unused spring helper")

# ---------------------------------------------------------------- swipes, wheel, Esc
edit("""        if (!ui_tv_on(is) && ui_ms_on && ui_ms_strip) {     /* v100b: along the strip */
            ui_ms_tpos = av_clipd(ui_ms_tpos + ax * 0.6, 0, FFMAX(q_count - 1, 0));   /* v100c: it glides there */
            ui_vi_until = av_gettime_relative() + 120000;
        } else if (ui_tv_on(is))""", """        if (ui_tv_on(is))""", "sideways swipe")

edit("""    if (!ui_tv_on(is) && ui_ms_wheel(is, ay))""",
     """    if ((!ui_tv_on(is) || ui_sf_active(is)) && ui_ms_wheel(is, ay))""", "wheel on lyrics and volume")

edit("""            if (ui_sf_video(is))
                ui_sf_swipe(is, ay);""", """            if (ui_sf_video(is) || ui_sfm_fits(is))
                ui_sf_swipe(is, ay);""", "swipe out of a search")

edit("""        if (ui_ms_swipe(is, ay)) {              /* v100b: songs have the same steps */
            is->force_refresh = 1;
            return;
        }
        if (ui_sf_video(is)) {                  /* v57""", """        if (ui_sf_video(is) || ui_sfm_fits(is)) {   /* v100f: songs too. v57""", "one swipe path")

edit("""                } else if (ui_ms_on && ui_ms_strip) {
                    ui_ms_strip = 0;                    /* v100b */
                    cur_stream->force_refresh = 1;
""", "", "old Esc step")

open(P, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("v100f applied: %d edits" % n)
