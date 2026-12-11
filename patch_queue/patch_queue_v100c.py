#!/usr/bin/env python3
# v100c: the music strip stays where it is left, and its transitions are as smooth as the videos'.
# Run from ~/build/ffmpeg-6.1.1
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8", errors="surrogateescape").read()
if "ui_ms_morph" in s:
    sys.exit("Already applied")
if "ui_ms_view" not in s:
    sys.exit("Apply v100b first")

def patch(old, new, label):
    global s
    n = s.count(old)
    if n != 1:
        sys.exit("FAILED (%s): found %d times, nothing written" % (label, n))
    s = s.replace(old, new)
    print("ok:", label)

patch("static int ui_ms_swipe(VideoState *is, double ay);\n",
      """static int ui_ms_swipe(VideoState *is, double ay);
static void ui_ms_morph(VideoState *is);        /* v100c: Stripfilm <> all tiles for songs */
static int ui_ms_gdir;                          /* v100c: 1 = on the way to (or in) all tiles, -1 = on the way back, 0 = not from the strip */
static int ui_ms_nocov;                         /* v100c: draw the music screen without its cover (it flies on its own) */
static const void *ui_ms_gtab;
static double ui_ms_g, ui_ms_gv;
static int64_t ui_ms_gt;
""", "declarations")

patch("""        ui_tv_q[0] = 0;
        ui_tv_searching = 0;
        ui_tv_exit(is);
        return 1;
    }
    if (!ui_flow_video(is) || ui_sf_cur(is) != 2)""", """        ui_tv_q[0] = 0;
        ui_tv_searching = 0;
        if (ui_ms_gdir && ui_ms_gtab == (const void *)cur_tab) {    /* v100c: the tiles stay until they have glided back */
            ui_tv_search();
            ui_ms_gdir = -1;
            ui_tv_moving = 1;
            is->force_refresh = 1;
        } else {
            ui_tv_exit(is);
        }
        return 1;
    }
    if (!ui_flow_video(is) || ui_sf_cur(is) != 2)""", "back from all tiles")

patch("static double ui_ms_p, ui_ms_f = 1.0, ui_ms_pos;\n",
      "static double ui_ms_p, ui_ms_pv, ui_ms_f = 1.0, ui_ms_pos, ui_ms_tpos;     /* v100c: speed of the move; where the strip is headed */\n",
      "strip state")
patch("static int64_t ui_ms_pt, ui_ms_touch;\n", "static int64_t ui_ms_pt;\n", "no timer")

patch("""    ui_ms_p += (ui_ms_strip - ui_ms_p) * FFMIN(dt * 14, 1.0);
    if (fabs(ui_ms_strip - ui_ms_p) < 0.004)
        ui_ms_p = ui_ms_strip;
    else
        ui_vi_until = now + 120000;
""", """    for (i = 0; i < 4; i++) {                   /* v100c: the spring the videos use: a soft start and a soft landing */
        ui_ms_pv += (121.0 * (ui_ms_strip - ui_ms_p) - 22.0 * ui_ms_pv) * dt / 4.0;
        ui_ms_p += ui_ms_pv * dt / 4.0;
    }
    ui_ms_p = av_clipd(ui_ms_p, 0.0, 1.0);
    if (fabs(ui_ms_strip - ui_ms_p) < 0.003 && fabs(ui_ms_pv) < 0.05) {
        ui_ms_p = ui_ms_strip;
        ui_ms_pv = 0;
    } else {
        ui_vi_until = now + 120000;
    }
""", "spring")

patch("        ui_ms_pos = q_pos;\n        ui_ms_draw(is);\n",
      "        ui_ms_pos = ui_ms_tpos = q_pos;\n        ui_ms_draw(is);\n", "full screen")

patch("""    ty = big.y + big.h + 14 + (int)((1 - ui_ms_p) * (avail + 20));
    ui_ms_ty = ty;
    if (now - ui_ms_touch > 3000000)
        ui_ms_pos += (q_pos - ui_ms_pos) * FFMIN(dt * 10, 1.0);
    al = (int)(255 * ui_ms_p);
""", """    ty = big.y + big.h + 14 + (int)((1 - ui_sf_stage(ui_ms_p)) * (avail + 20));
    ui_ms_ty = ty;
    {                                           /* v100c: the strip stays where it is left; only a new song moves it */
        static int last_q = -1;

        if (q_pos != last_q) {
            last_q = q_pos;
            ui_ms_tpos = q_pos;
        }
        ui_ms_tpos = av_clipd(ui_ms_tpos, 0, FFMAX(q_count - 1, 0));
        ui_ms_pos += (ui_ms_tpos - ui_ms_pos) * (1.0 - exp(-dt * 16.0));
        if (fabs(ui_ms_tpos - ui_ms_pos) < 0.003)
            ui_ms_pos = ui_ms_tpos;
        else
            ui_vi_until = now + 120000;
    }
    al = (int)(255 * ui_sf_stage(ui_ms_p));
""", "no drift back")

patch("                    ui_tv_play(is, q_items[i]);\n                ui_ms_touch = 0;\n",
      "                    ui_tv_play(is, q_items[i]);\n", "click")

patch("""            ui_ms_pos = av_clipd(ui_ms_pos + ax * 0.6, 0, FFMAX(q_count - 1, 0));
            ui_ms_touch = av_gettime_relative();
""", """            ui_ms_tpos = av_clipd(ui_ms_tpos + ax * 0.6, 0, FFMAX(q_count - 1, 0));   /* v100c: it glides there */
            ui_vi_until = av_gettime_relative() + 120000;
""", "sideways swipe")

patch("            ui_ms_strip = ui_ms_p = 0;\n",
      "            ui_ms_strip = ui_ms_p = ui_ms_pv = 0;\n", "per tab")

patch("        if (ui_ms_from == (const void *)cur_tab) {\n",
      "        if (ui_ms_from == (const void *)cur_tab && !ui_ms_nocov) {\n", "cover entrance")
patch("""        if (cov && cw > 0 && ch > 0) {
            ui_flow_quad_round(cov, &r, 255, 255, 0.0, rad);
        } else {""", """        if (ui_ms_nocov) {
            ;
        } else if (cov && cw > 0 && ch > 0) {
            ui_flow_quad_round(cov, &r, 255, 255, 0.0, rad);
        } else {""", "cover left out")

patch("static void ui_ms_fade(void)                    /* v99f", r'''/* v100c: the music screen as a picture of its own (without the cover), so the large tile can shrink and fade as one piece */
static SDL_Texture *ui_ms_snap(VideoState *is)
{
    static SDL_Texture *tex;
    static int tw, th;
    SDL_Texture *prev = SDL_GetRenderTarget(renderer);
    SDL_Rect vp, cov = ui_ms_cov;
    const void *from = ui_ms_from;
    int w, h, hx = ui_hov_x, hy = ui_hov_y, anim = ui_ms_anim;
    float sx, sy;

    SDL_RenderGetScale(renderer, &sx, &sy);
    SDL_RenderGetViewport(renderer, &vp);
    w = (int)(is->width * sx + 0.5);
    h = (int)(is->height * sy + 0.5);
    if (w < 1 || h < 1)
        return NULL;
    if (!tex || w != tw || h != th) {
        if (tex)
            SDL_DestroyTexture(tex);
        tex = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_TARGET, w, h);
        tw = w;
        th = h;
    }
    if (!tex || SDL_SetRenderTarget(renderer, tex))
        return NULL;
    SDL_SetTextureBlendMode(tex, SDL_BLENDMODE_BLEND);
    SDL_SetTextureScaleMode(tex, SDL_ScaleModeLinear);
    SDL_RenderSetScale(renderer, sx, sy);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 0);
    SDL_RenderClear(renderer);
    ui_hov_x = ui_hov_y = -1;
    ui_ms_from = NULL;
    ui_ms_nocov = 1;
    ui_ms_draw(is);
    ui_ms_nocov = 0;
    SDL_SetRenderTarget(renderer, prev);
    SDL_RenderSetScale(renderer, sx, sy);
    SDL_RenderSetViewport(renderer, &vp);
    ui_hov_x = hx;
    ui_hov_y = hy;
    ui_ms_from = from;
    ui_ms_cov = cov;
    ui_ms_anim = anim;
    return tex;
}

/* v100c: drawn over all tiles. g = 0 looks like the Stripfilm view, g = 1 is all tiles: the large tile shrinks into the playing
   one, and the songs of the strip glide into their places. The same spring both ways. */
static void ui_ms_morph(VideoState *is)
{
    int W = is->width, H = is->height, i, k, cw = 0, ch = 0, al;
    int64_t now = av_gettime_relative();
    double dt, g, want = ui_ms_gdir > 0 ? 1.0 : 0.0, pitch = ui_ms_side * 1.12, u, fade;
    SDL_Rect big, all = { 0, 0, W, H }, slot = { 0, 0, 0, 0 }, r, d;
    SDL_Texture *tex, *cov;
    int have;

    if (!ui_ms_gdir)
        return;
    if (!ui_ms_strip || ui_flow_video(is) || ui_ms_gtab != (const void *)cur_tab || q_pos < 0 || q_pos >= q_count) {
        ui_ms_gdir = 0;
        return;
    }
    dt = ui_ms_gt ? av_clipd((now - ui_ms_gt) / 1000000.0, 0.0, 0.05) : 0.0;
    ui_ms_gt = now;
    if (ui_ms_g == want && want > 0.5)
        return;                                 /* settled on all tiles */
    for (k = 0; k < 4; k++) {
        ui_ms_gv += (121.0 * (want - ui_ms_g) - 22.0 * ui_ms_gv) * dt / 4.0;
        ui_ms_g += ui_ms_gv * dt / 4.0;
    }
    ui_ms_g = av_clipd(ui_ms_g, 0.0, 1.0);
    if (fabs(want - ui_ms_g) < 0.006 && fabs(ui_ms_gv) < 0.08) {
        ui_ms_g = want;
        ui_ms_gv = 0;
    }
    ui_tv_born = now - 3000000;                 /* the tiles are in place: no springing in under the glide */
    g = ui_ms_g;
    ui_tv_moving = 1;
    ui_vi_until = now + 120000;
    if (g >= 1.0)
        return;

    big = (SDL_Rect){ ui_ms_ox, ui_ms_oy, (int)(W * ui_ms_f), (int)(H * ui_ms_f) };
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, (int)(255 * (1 - g)));
    SDL_RenderFillRect(renderer, &all);         /* all tiles come up out of the dark */

    have = ui_tv_slot_get(q_pos, &slot, now);
    if (!have)
        slot = (SDL_Rect){ W / 2 - ui_ms_side / 4, H / 2 - ui_ms_side / 4, ui_ms_side / 2, ui_ms_side / 2 };

    tex = ui_ms_snap(is);                       /* the large tile */
    al = (int)(255 * (1 - ui_sf_smooth(g / 0.6)));
    if (tex && al > 0) {
        d.w = (int)(big.w * (1 - 0.6 * g));
        d.h = (int)(big.h * (1 - 0.6 * g));
        d.x = (int)(big.x + big.w / 2.0 + (slot.x + slot.w / 2.0 - big.x - big.w / 2.0) * g - d.w / 2.0);
        d.y = (int)(big.y + big.h / 2.0 + (slot.y + slot.h / 2.0 - big.y - big.h / 2.0) * g - d.h / 2.0);
        SDL_SetTextureAlphaMod(tex, al);
        SDL_RenderCopy(renderer, tex, NULL, &d);
    }

    fade = ui_sf_smooth((g - 0.65) / 0.35);     /* a flying picture melts into its tile as it lands */
    for (i = 0; i < q_count; i++) {             /* the strip */
        double x = W / 2.0 + (i - ui_ms_pos) * pitch;
        SDL_Rect to;
        char name[320];

        r = (SDL_Rect){ (int)x - ui_ms_side / 2, ui_ms_ty, ui_ms_side, ui_ms_side };
        if (r.x + r.w < 0 || r.x > W)
            continue;
        al = (int)(255 * av_clipd(1 - 3 * g, 0.0, 1.0));
        ui_tv_name(q_items[i], name, sizeof(name));
        ui_tv_song(name);
        ui_fit_text(name, 13, ui_ms_side);
        if (al > 0)
            ui_label_c((int)x, ui_ms_ty + ui_ms_side + 16, name, 13, 255, 255, 255, (i == q_pos ? 240 : 150) * al / 255);
        if (i == q_pos) {                       /* its place is taken by the cover of the large tile */
            if (al > 0) {
                ui_tv_tile(q_items[i], &r, al, 255);
                ui_tile_frame(&r, al);
            }
            continue;
        }
        if (ui_tv_slot_get(i, &to, now)) {
            r.x += (int)((to.x - r.x) * g);
            r.y += (int)((to.y - r.y) * g);
            r.w += (int)((to.w - r.w) * g);
            r.h += (int)((to.h - r.h) * g);
            al = (int)(255 * (1 - fade));
        } else {
            al = (int)(255 * av_clipd(1 - 1.6 * g, 0.0, 1.0));
        }
        if (al > 0)
            ui_tv_tile(q_items[i], &r, al, (int)(150 + 105 * g));
    }

    r = ui_ms_cov;                              /* the cover moves into its small tile */
    u = g;
    r.x += (int)((slot.x - r.x) * u);
    r.y += (int)((slot.y - r.y) * u);
    r.w += (int)((slot.w - r.w) * u);
    r.h += (int)((slot.h - r.h) * u);
    al = (int)(255 * (1 - (have ? fade : u)));
    cov = ui_cov_get(q_items[q_pos], &cw, &ch);
    if (al > 0 && cov && cw > 0 && ch > 0) {
        ui_flow_quad_round(cov, &r, al, 255, 0.0, FFMIN(r.w, r.h) / 14);
    } else if (al > 0) {
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 28 * al / 255);
        ui_rr_fill(&r, FFMIN(r.w, r.h) / 14);
    }

    if (g <= 0.0 && want < 0.5) {               /* back at the strip: now the tiles go */
        ui_ms_gdir = 0;
        ui_tv_exit(is);
    }
}

static void ui_ms_fade(void)                    /* v99f''', "the morph")

patch("""        if (was_ms && !ui_flow_video(is))
            ui_ms_go = av_gettime_relative();   /* v99f: by the button, Tab or a swipe */
        ui_tv_draw(is);
""", """        if (was_ms && !ui_flow_video(is)) {
            if (ui_ms_strip) {                  /* v100c: from the strip: the glide */
                ui_ms_go = 0;
                ui_ms_g = ui_ms_gv = 0;
                ui_ms_gdir = 1;
                ui_ms_gtab = cur_tab;
                ui_ms_gt = 0;
            } else {
                ui_ms_gdir = 0;
                ui_ms_go = av_gettime_relative();   /* v99f: by the button, Tab or a swipe */
            }
        }
        ui_tv_draw(is);
        if (!ui_flow_video(is))
            ui_ms_morph(is);
""", "glide")
open(P, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("Done: v100c")
