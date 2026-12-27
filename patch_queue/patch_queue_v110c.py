#!/usr/bin/env python3
"""v110c: cards at the ends of the queue and for missing files; song tiles show the music screen.
Run from the FFmpeg tree (~/build/ffmpeg-6.1.1)."""
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
if "ui_step_ok" in src:
    sys.exit("Already applied")


def patch(label, old, new):
    global src
    n = src.count(old)
    if n != 1:
        sys.exit("FAILED: %s (found %d times). Nothing was written." % (label, n))
    src = src.replace(old, new)
    print("ok:", label)


# ---------- notice cards ----------

patch("declarations", "static void ui_un_draw(void);\n", """static void ui_un_draw(void);
static int  ui_step_ok(int dir);                /* v110c: the notice card */
static void ui_nt_say(const char *fmt, ...);
static void ui_nt_draw(VideoState *is);
static int  ui_nt_mouse(VideoState *is, SDL_Event *ev);
static int64_t ui_nt_until = 0;
#define UI_NT_USECS 3500000
static int ui_ms_tile = 0;                      /* v110c: the music screen is being drawn into a grid tile */
""")

patch("is there anything to step to", "static int queue_next(void)\n{\n    int n;\n", """/* v110c: can next (dir 1) or previous (dir -1) go anywhere? If not, a card says why and the item keeps playing. */
static int ui_step_ok(int dir)
{
    int i, there = 0;

    if (dir > 0 && q_repeat == 1 && q_count > 0)
        return 1;
    for (i = q_pos + dir; i >= 0 && i < q_count; i += dir, there++)
        if (!ui_file_missing(q_items[i]))
            return 1;
    if (there)
        ui_nt_say(dir > 0 ? "The files ahead can\\xe2\\x80\\x99t be found" : "The earlier files can\\xe2\\x80\\x99t be found");
    else
        ui_nt_say(dir > 0 ? "Nothing to play next: end of the queue" : "Nothing to go back to: start of the queue");
    return 0;
}

static int queue_next(void)
{
    int n;
""")

patch("card drawing", "static int ui_std_key(VideoState *is, SDL_Event *ev)\n{", """static char ui_nt_text[512];
static Tab *ui_nt_tab = NULL;

static void ui_nt_say(const char *fmt, ...)
{
    va_list ap;

    va_start(ap, fmt);
    vsnprintf(ui_nt_text, sizeof(ui_nt_text), fmt, ap);
    va_end(ap);
    ui_nt_tab = cur_tab;
    ui_nt_until = av_gettime_relative() + UI_NT_USECS;
    ui_wake();
}

static int ui_nt_on(void)
{
    return ui_nt_tab == cur_tab && av_gettime_relative() < ui_nt_until && cur_tab->window && !ui_too_small() &&
           !ui_prefs_open && !ui_pk_open;
}

/* the same place as the resume and undo cards; above them when one of those is up */
static void ui_nt_geom(VideoState *is, SDL_Rect *card, SDL_Rect *x)
{
    SDL_Rect yes;
    int ww, wh;

    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    ui_rp_geom(ww, wh, card, &yes, x);
    if (ui_un_on() || (is && is->ui_rp_until > av_gettime_relative()))
        card->y -= card->h + 8;
    x->y = card->y + (card->h - x->h) / 2;
}

static void ui_nt_draw(VideoState *is)
{
    SDL_Rect card, x, ln;
    char line[512];
    int mx, my, hot, ink_keep = ui_ink_dark;
    double fade_keep = ui_fade;

    if (!ui_nt_on())
        return;
    ui_nt_geom(is, &card, &x);
    SDL_GetMouseState(&mx, &my);
    hot = ui_rp_in(&x, mx, my);
    ui_ink_dark = 0;
    ui_fade = 1.0;
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_glass(&card, 26);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    av_strlcpy(line, ui_nt_text, sizeof(line));
    ui_fit_text(line, 17, FFMAX(x.x - card.x - 34, 40));
    ui_label(card.x + 22, card.y + card.h / 2 - 1, line, 17, 245, 245, 245, 255);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 70 : 28);
    ui_pill(&x);
    ui_icon(UI_IC_X, x.x + (x.w - 14) / 2, x.y + x.h / 2, 14, 245, 245, 245, hot ? 255 : 210);
    ln.x = card.x + 22;
    ln.w = (int)((card.w - 44) * av_clipd((ui_nt_until - av_gettime_relative()) / (double)UI_NT_USECS, 0.0, 1.0));
    ln.y = card.y + card.h - 5;
    ln.h = 2;
    if (ln.w > 0) {
        SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255),
                               av_clip(cfg_bar_b + 40, 0, 255), 220);
        SDL_RenderFillRect(renderer, &ln);
    }
    ui_fade = fade_keep;
    ui_ink_dark = ink_keep;
}

static int ui_nt_mouse(VideoState *is, SDL_Event *ev)
{
    SDL_Rect card, x;

    if (ev->type != SDL_MOUSEBUTTONDOWN || ev->button.button != SDL_BUTTON_LEFT || !ui_nt_on())
        return 0;
    ui_nt_geom(is, &card, &x);
    if (!ui_rp_in(&card, ev->button.x, ev->button.y))
        return 0;
    if (ui_rp_in(&x, ev->button.x, ev->button.y)) {
        ui_nt_until = 0;
        if (is)
            is->force_refresh = 1;
    }
    return 1;
}

static int ui_std_key(VideoState *is, SDL_Event *ev)
{""")

patch("card keeps frames coming", "av_gettime_relative() < ui_un_until + 100000;\n}",
      "av_gettime_relative() < ui_un_until + 100000 ||\n           av_gettime_relative() < ui_nt_until + 100000;\n}")

patch("draw: glass frame", """    ui_un_draw();                               /* v103p: the undo card */
    ui_ink_dark = 0;
    if (!is)""", """    ui_un_draw();                               /* v103p: the undo card */
    ui_nt_draw(is);
    ui_ink_dark = 0;
    if (!is)""")
patch("draw: plain frame", """    ui_un_draw();                               /* v103p: the undo card */
    ui_present();""", """    ui_un_draw();                               /* v103p: the undo card */
    ui_nt_draw(is);
    ui_present();""")

patch("click: idle screen", "if (ui_un_mouse(NULL, &ev))", "if (ui_nt_mouse(NULL, &ev) || ui_un_mouse(NULL, &ev))")
patch("click: player", "if (ui_un_mouse(cur_stream, &event) ||",
      "if (ui_nt_mouse(cur_stream, &event) || ui_un_mouse(cur_stream, &event) ||")

# ---------- every next / previous control ----------

patch("n and p keys", """            case SDLK_n:
                ui_user_skip = 1;""", """            case SDLK_n:
                if (!ui_step_ok(1)) {
                    cur_stream->force_refresh = 1;
                    break;
                }
                ui_user_skip = 1;""")
patch("p key", """            case SDLK_p:
                ui_user_skip = 1;""", """            case SDLK_p:
                if (!ui_step_ok(-1)) {
                    cur_stream->force_refresh = 1;
                    break;
                }
                ui_user_skip = 1;""")
patch("menu rows", "        q_step = item == UI_ROW_PREV ? -1 : 1;\n", """        if (!ui_step_ok(item == UI_ROW_PREV ? -1 : 1))
            return;
        q_step = item == UI_ROW_PREV ? -1 : 1;
""")
patch("queue panel buttons", """    } else if (kind == UI_Q_PREV) {
        q_step = -1;                /* the main loop plays the item before this one */
        ui_end_current(is);
    } else if (kind == UI_Q_NEXT) {
        q_step = 1;
        ui_end_current(is);
""", """    } else if (kind == UI_Q_PREV) {
        if (ui_step_ok(-1)) {
            q_step = -1;            /* the main loop plays the item before this one */
            ui_end_current(is);
        }
    } else if (kind == UI_Q_NEXT) {
        if (ui_step_ok(1)) {
            q_step = 1;
            ui_end_current(is);
        }
""")
patch("music screen buttons", "    } else {\n        ui_user_skip = 1;\n        q_step = i ? 1 : -1;\n",
      "    } else if (ui_step_ok(i ? 1 : -1)) {\n        ui_user_skip = 1;\n        q_step = i ? 1 : -1;\n")
patch("control bar buttons", """        case UB_PREV:
            q_step = -1;                        /* the main loop plays the item before this one */
            ui_end_current(is);
            break;
        case UB_NEXT:
            q_step = 1;
            ui_end_current(is);
""", """        case UB_PREV:
            if (ui_step_ok(-1)) {
                q_step = -1;                    /* the main loop plays the item before this one */
                ui_end_current(is);
            }
            break;
        case UB_NEXT:
            if (ui_step_ok(1)) {
                q_step = 1;
                ui_end_current(is);
            }
""")
patch("media keys: next", """    } else if (!strcmp(line, "next")) {
        q_step = 1;
        if (is)
            ui_end_current(is);
        else if (q_count > 0)""", """    } else if (!strcmp(line, "next")) {
        if (is) {
            if (ui_step_ok(1)) {
                q_step = 1;
                ui_end_current(is);
            }
        } else if (q_count > 0)""")
patch("media keys: previous", """        } else {
            q_step = -1;
            if (is)
                ui_end_current(is);
            else if (q_count > 0)""", """        } else {
            if (is) {
                if (ui_step_ok(-1)) {
                    q_step = -1;
                    ui_end_current(is);
                }
            } else if (q_count > 0)""")

# ---------- skipped files ----------

patch("skip notice: background tab", """        if (ui_file_missing_now(q_items[q_pos])) {  /* deleted since it was queued: skip it */
""", """        if (ui_file_missing_now(q_items[q_pos])) {  /* deleted since it was queued: skip it */
            const char *nm = strrchr(q_items[q_pos], '/');

            ui_nt_say("File not found, skipped: %s", nm ? nm + 1 : q_items[q_pos]);
""")
patch("skip notice: shown tab", """the file is not there any more\\n", q_items[q_pos]);
""", """the file is not there any more\\n", q_items[q_pos]);
            ui_nt_say("File not found, skipped: %s", strrchr(q_items[q_pos], '/') ?
                      strrchr(q_items[q_pos], '/') + 1 : q_items[q_pos]);
""")

# ---------- music screen in song tiles ----------

patch("wave level per stream", """    static double lv;
    static int64_t t0;
    static VideoState *who;
    int64_t now = av_gettime_relative();
    double dt = av_clipd((now - t0) / 1e6, 0.0, 0.1), want = 0.0, sum = 0.0;""", """    static struct { double lv; int64_t t0; VideoState *who; } st[UI_TAB_MAX];    /* v110c: one per playing tile */
    int64_t now = av_gettime_relative();
    int slot = (int)(cur_tab - ui_tabs);
    double *plv = &st[slot].lv, lv = *plv;
    double dt = av_clipd((now - st[slot].t0) / 1e6, 0.0, 0.1), want = 0.0, sum = 0.0;""")
patch("wave level reset", """    if (who != is) {
        who = is;
        lv = 0.0;
    }""", """    if (st[slot].who != is) {
        st[slot].who = is;
        lv = 0.0;
    }""")
patch("wave level store", """    t0 = now;
    lv += (want - lv) * (1.0 - exp(-dt * (want > lv ? 30.0 : 8.0)));
    return lv;""", """    st[slot].t0 = now;
    lv += (want - lv) * (1.0 - exp(-dt * (want > lv ? 30.0 : 8.0)));
    *plv = lv;
    return lv;""")

patch("tile: disc angle", "            ui_flow_disc(card.x + card.w, card.y + card.h / 2.0, discr, ang, 255, dpic, dcol);\n", """            ui_flow_disc(card.x + card.w, card.y + card.h / 2.0, discr,
                         ui_ms_tile ? (isnan(pos) ? 0.0 : fmod(pos * 0.9, 6.28318531)) : ang, 255, dpic, dcol);
""")
patch("tile: no volume flash", """        if (last_vol >= 0 && vol != last_vol)
            vol_until = now + 1200000;                  /* the volume changed (keys, wheel): show the bar for a moment */
        last_vol = vol;""", """        if (!ui_ms_tile && last_vol >= 0 && vol != last_vol)
            vol_until = now + 1200000;                  /* the volume changed (keys, wheel): show the bar for a moment */
        if (!ui_ms_tile)
            last_vol = vol;""")
patch("tile: volume line folded", "        want = now < vol_until;\n        ui_ms_u +=",
      "        want = !ui_ms_tile && now < vol_until;\n        ui_ms_u +=")
patch("tile: PiP memory", "        if (ui_pip_music_now(is) != ui_ms_was_pip) {",
      "        if (!ui_ms_tile && ui_pip_music_now(is) != ui_ms_was_pip) {")
patch("tile: artwork at full size", "300000.0, 0.0, 1.0);\n            double ge = 1.0 - (1.0 - g) * (1.0 - g) * (1.0 - g), sc",
      "300000.0, 0.0, 1.0);\n            double ge, sc;\n\n            if (ui_ms_tile)\n                g = 1.0;\n            ge = 1.0 - (1.0 - g) * (1.0 - g) * (1.0 - g), sc")

patch("tile: the music screen", "static void ui_tg_tile(int slot, const SDL_Rect *tile, SDL_Point m)\n{", """/* v110c: the loaded lyrics are one global set; each song tile keeps its own and swaps it in while it is drawn */
typedef struct {
    __typeof__(ui_ly) ly;
    __typeof__(ui_lyr) lyr;
    __typeof__(ui_ly_path) path;
    __typeof__(ui_ly_area) area;
    int n, timed, nr, w, px, gen;
    double delay, man, at, lo, hi;
    int64_t man_t;
} UiTgLy;

static void ui_tg_swap(void *a, void *b, size_t size)
{
    uint8_t *p = a, *q = b, t[512];

    while (size) {
        size_t n = FFMIN(size, sizeof(t));

        memcpy(t, p, n);
        memcpy(p, q, n);
        memcpy(q, t, n);
        p += n;
        q += n;
        size -= n;
    }
}

static void ui_tg_ly_swap(UiTgLy *s)
{
#define UI_TG_SW(field, var) ui_tg_swap(&s->field, &var, sizeof(var))
    UI_TG_SW(ly, ui_ly);
    UI_TG_SW(lyr, ui_lyr);
    UI_TG_SW(path, ui_ly_path);
    UI_TG_SW(area, ui_ly_area);
    UI_TG_SW(n, ui_ly_n);
    UI_TG_SW(timed, ui_ly_timed);
    UI_TG_SW(nr, ui_ly_nr);
    UI_TG_SW(w, ui_ly_w);
    UI_TG_SW(px, ui_ly_px);
    UI_TG_SW(gen, ui_ly_gen);
    UI_TG_SW(delay, ui_ly_delay);
    UI_TG_SW(man, ui_ly_man);
    UI_TG_SW(at, ui_ly_at);
    UI_TG_SW(lo, ui_ly_lo);
    UI_TG_SW(hi, ui_ly_hi);
    UI_TG_SW(man_t, ui_ly_man_t);
#undef UI_TG_SW
}

/* The tab's own music screen, drawn at no less than about 640 x 360 in the tile's shape and scaled into the tile.
   Returns 0 when it cannot be drawn (the cover is shown instead). */
static int ui_tg_music(int slot, const SDL_Rect *pic)
{
    static struct { SDL_Texture *tex; int w, h; } tt[UI_TAB_MAX];
    static UiTgLy ly[UI_TAB_MAX];
    Tab *t = &ui_tabs[slot], *keep = cur_tab;
    VideoState *is = t->is;
    SDL_Renderer *ren = renderer, *old_ren;
    SDL_Texture *prev;
    SDL_Rect vp, clip, sk, bt[7], wv, cov, vl;
    SDL_Color dc;
    float sx, sy;
    double sc, u;
    int w, h, vw, vh, iw, ih, clipped, anim, hx = ui_hov_x, ink = ui_ink_dark, cw = 0, ch = 0;
    int64_t seek_t = ui_ms_seek_t;

    if (!is || !is->ic || !is->audio_st || pic->w < 40 || pic->h < 30)
        return 0;
    SDL_RenderGetScale(ren, &sx, &sy);
    SDL_RenderGetViewport(ren, &vp);
    SDL_RenderGetClipRect(ren, &clip);
    clipped = SDL_RenderIsClipEnabled(ren);
    prev = SDL_GetRenderTarget(ren);
    w = (int)(pic->w * sx + 0.5);
    h = (int)(pic->h * sy + 0.5);
    if (!tt[slot].tex || tt[slot].w != w || tt[slot].h != h) {
        if (tt[slot].tex)
            SDL_DestroyTexture(tt[slot].tex);
        tt[slot].tex = SDL_CreateTexture(ren, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_TARGET, w, h);
        tt[slot].w = w;
        tt[slot].h = h;
        if (tt[slot].tex) {
            SDL_SetTextureScaleMode(tt[slot].tex, SDL_ScaleModeLinear);
            SDL_SetTextureBlendMode(tt[slot].tex, SDL_BLENDMODE_BLEND);
        }
    }
    if (!tt[slot].tex || SDL_SetRenderTarget(ren, tt[slot].tex))
        return 0;
    if (pic->w * 10 < pic->h * 11)                  /* the tall layout needs more height for the lyrics */
        sc = FFMAX3(1.0, (double)UI_TG_MS_TALL_W / pic->w, (double)UI_TG_MS_TALL_H / pic->h);
    else
        sc = FFMAX3(1.0, (double)UI_TG_MS_LONG / pic->w, (double)UI_TG_MS_SHORT / pic->h);
    vw = (int)(pic->w * sc + 0.5);
    vh = (int)(pic->h * sc + 0.5);
    SDL_RenderSetScale(ren, (float)w / vw, (float)h / vh);

    cur_tab = t;                                    /* its queue, its stream */
    old_ren = ui_ren_swap(ren);
    if (t != keep)
        ui_tg_ly_swap(&ly[slot]);
    iw = is->width;
    ih = is->height;
    is->width = vw;
    is->height = vh;
    sk = ui_ms_sk; wv = ui_ms_wv; cov = ui_ms_cov; vl = ui_ms_vl;
    memcpy(bt, ui_ms_bt, sizeof(bt));
    u = ui_ms_u;
    anim = ui_ms_anim;
    ui_ms_u = 0.0;
    ui_hov_x = -1;                                  /* the buttons in a tile are picture only */
    ui_ink_dark = 0;
    ui_ms_seek_t = 0;
    ui_ms_tile = 1;

    ui_cov_get(q_pos >= 0 && q_pos < q_count ? q_items[q_pos] : NULL, &cw, &ch);
    if (q_pos >= 0 && q_pos < q_count) {
        ui_cov_tone(q_items[q_pos], &dc);
        SDL_SetRenderDrawColor(ren, dc.r * 2 / 5, dc.g * 2 / 5, dc.b * 2 / 5, 255);
        SDL_RenderClear(ren);
        ui_ms_draw(is);
    }

    ui_ms_tile = 0;
    ui_ms_seek_t = seek_t;
    ui_ink_dark = ink;
    ui_hov_x = hx;
    ui_ms_anim = anim;
    ui_ms_u = u;
    ui_ms_sk = sk; ui_ms_wv = wv; ui_ms_cov = cov; ui_ms_vl = vl;
    memcpy(ui_ms_bt, bt, sizeof(bt));
    is->width = iw;
    is->height = ih;
    if (t != keep)
        ui_tg_ly_swap(&ly[slot]);
    ui_ren_swap(old_ren);
    cur_tab = keep;

    SDL_SetRenderTarget(ren, prev);
    SDL_RenderSetScale(ren, sx, sy);
    SDL_RenderSetViewport(ren, &vp);
    SDL_RenderSetClipRect(ren, clipped ? &clip : NULL);
    SDL_SetRenderDrawBlendMode(ren, SDL_BLENDMODE_BLEND);
    ui_flow_quad_sq(tt[slot].tex, pic, 255, 255, 0.0, 10);
    return 1;
}

static void ui_tg_tile(int slot, const SDL_Rect *tile, SDL_Point m)
{""")

patch("tile: sizes", "#define UI_TG_BTN ", """#define UI_TG_MS_LONG   640             /* v110c: the smallest layout a tile's music screen is drawn at */
#define UI_TG_MS_SHORT  360
#define UI_TG_MS_TALL_W 480
#define UI_TG_MS_TALL_H 860
#define UI_TG_BTN """)

patch("tile: use it", "    } else {                                        /* a song: its cover (the music screen itself is v109b) */",
      """    } else if (ui_tg_music(slot, &pic)) {
        ;                                           /* v110c: a song: its own music screen */
    } else {                                        /* it cannot be drawn yet: the cover */""")

patch("tall tile: lyrics room", "    lybot = tall ? H - hh - 44 : H - 28;\n",
      "    lybot = tall && !ui_ms_tile ? H - hh - 44 : H - 28;\n")
patch("tall tile: no track line", "    ui_label_c(tc, ty + px * 3, sub, px / 2, 255, 255, 255, 90);\n",
      "    if (!(ui_ms_tile && tall))\n        ui_label_c(tc, ty + px * 3, sub, px / 2, 255, 255, 255, 90);\n")
patch("tall tile: lyrics higher", "    if (!ui_ms_layer)\n    ui_ly_draw(is, tc, tw, ty + px * 4, lybot,",
      "    if (!ui_ms_layer)\n    ui_ly_draw(is, tc, tw, ty + (ui_ms_tile && tall ? px * 5 / 2 : px * 4), lybot,")
patch("tall tile: no waveform", "        ui_vwave(is, path, &ui_ms_wv, frac, 4, 8, 255, 1);\n",
      "        if (!(ui_ms_tile && tall))\n            ui_vwave(is, path, &ui_ms_wv, frac, 4, 8, 255, 1);\n")

open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("Done: v110c")
