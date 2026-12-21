#!/usr/bin/env python3
"""v103c: dot-grid colour picker (Dots | Smooth, copy button) and flower backdrops with a Backdrop row (needs v103b)."""
import sys
P = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(P, encoding="utf-8", errors="surrogateescape").read()
if "ui_backdrop(" in src:
    print("already there"); sys.exit(0)
n = 0
def edit(old, new, what):
    global src, n
    c = src.count(old)
    if c != 1:
        sys.exit("FAILED (%d matches): %s -- nothing written" % (c, what))
    src = src.replace(old, new); n += 1
    print("ok  ", what)
def before(anchor, new, what): edit(anchor, new + anchor, what)
def after(anchor, new, what): edit(anchor, anchor + new, what)

after('static char    cfg_recent[128] = "";', """
static int     cfg_pick_style = 0;          /* v103c: 0 = dot grid, 1 = the classic square */
static int     cfg_backdrop = 0;            /* v103c: 0 bubbles, 1 petal drift, 2 night garden, 3 bloom pulse, 4 aurora */""", "new settings")
before('    { "recent_colors", ST_STR,', """    { "picker_style", ST_INT, &cfg_pick_style, 0, 0, 1, 0,
      "The colour picker: 0 = dot grid, 1 = classic square" },
    { "backdrop", ST_INT, &cfg_backdrop, 0, 0, 4, 0,
      "Behind audio without cover art: 0 = bubbles, 1 = petal drift, 2 = night garden, 3 = bloom pulse, 4 = aurora" },
""", "settings table")

# ---------------- picker
edit("SDL_Rect tg[4], sq, hue, prev, hex, fol, rec[UI_CP_NREC], rst;",
     "SDL_Rect tg[4], sq, hue, prev, hex, fol, rec[UI_CP_NREC], rst, sty[2], cpy;", "picker places")
edit("return qw < 440 ? 236 : 196;", "return qw < 446 ? 266 : 196;", "picker height")
before("/* Where everything of the picker goes, in the rectangle q of the page */", """#define UI_CP_DOTS 13                   /* v103c: dots per side */
static double ui_cp_dsat = 1.0, ui_cp_light = 0.5;      /* the dot grid's saturation and lightness (HSL) */
static int ui_cp_dkey = -1;
static void ui_theme_dot(float cx, float cy, float rad, int rgb);

static void ui_cp_hsl_sync(void)        /* follow a colour that was set some other way */
{
    int r, g, b;
    double l, m;

    ui_cp_hsv2rgb(ui_cp_hue, ui_cp_sat, ui_cp_val, &r, &g, &b);
    if (((r << 16) | (g << 8) | b) == ui_cp_dkey)
        return;
    ui_cp_dkey = (r << 16) | (g << 8) | b;
    l = ui_cp_val * (1.0 - ui_cp_sat / 2.0);
    m = FFMIN(l, 1.0 - l);
    ui_cp_light = l;
    if (m > 0.001)
        ui_cp_dsat = av_clipd((ui_cp_val - l) / m, 0.0, 1.0);
}

static void ui_cp_hsl_put(void)
{
    double l = ui_cp_light, v = l + ui_cp_dsat * FFMIN(l, 1.0 - l);
    int r, g, b;

    ui_cp_val = v;
    ui_cp_sat = v > 0.0 ? 2.0 * (1.0 - l / v) : 0.0;
    ui_cp_hsv2rgb(ui_cp_hue, ui_cp_sat, ui_cp_val, &r, &g, &b);
    ui_cp_dkey = (r << 16) | (g << 8) | b;
}

""", "lightness helpers")
after('    G->rst.h = 24;\n', """    for (i = 0; i < 2; i++) {                   /* v103c: Dots | Smooth */
        G->sty[i].w = 62;
        G->sty[i].h = 24;
        G->sty[i].x = (q->w < 446 ? rc : G->rst.x + G->rst.w + 10) + i * 66;
        G->sty[i].y = q->w < 446 ? y + 28 : y;
    }
    G->cpy.x = G->hex.x + G->hex.w - 24;
    G->cpy.y = G->hex.y + 1;
    G->cpy.w = 22;
    G->cpy.h = 24;
""", "toggle and copy places")

# the square and hue strip become one branch, the dot grid the other
edit("    /* the square: white to the hue from left to right, then clear to black from top to bottom */\n", """    if (!cfg_pick_style) {                      /* v103c: dot grid and brightness strip */
        int cx, cy, sc, sr;

        ui_cp_hsl_sync();
        sc = (int)(ui_cp_hue / 360.0 * UI_CP_DOTS + 0.5) % UI_CP_DOTS;
        sr = (int)((1.0 - ui_cp_dsat) * (UI_CP_DOTS - 1) + 0.5);
        SDL_SetRenderDrawColor(renderer, 0, 0, 0, 90);
        ui_rr_fill(&G.sq, 10);
        for (cy = 0; cy < UI_CP_DOTS; cy++)
            for (cx = 0; cx < UI_CP_DOTS; cx++) {
                float x = G.sq.x + (cx + 0.5f) * G.sq.w / UI_CP_DOTS, y = G.sq.y + (cy + 0.5f) * G.sq.h / UI_CP_DOTS;
                int r, g, b;
                double k = cx == sc || cy == sr ? 1.0 : 0.38;

                ui_cp_hsv2rgb(cx * 360.0 / UI_CP_DOTS, 1.0 - cy / (double)(UI_CP_DOTS - 1), 0.9, &r, &g, &b);
                ui_theme_dot(x, y, 2.4f, ((int)(r * k) << 16) | ((int)(g * k) << 8) | (int)(b * k));
            }
        ui_theme_dot(G.sq.x + (sc + 0.5f) * G.sq.w / UI_CP_DOTS, G.sq.y + (sr + 0.5f) * G.sq.h / UI_CP_DOTS, 7.0f, 0xF5F5F5);
        ui_theme_dot(G.sq.x + (sc + 0.5f) * G.sq.w / UI_CP_DOTS, G.sq.y + (sr + 0.5f) * G.sq.h / UI_CP_DOTS, 5.0f,
                     (cr << 16) | (cg << 8) | cb);
        {
            int r1, g1, b1, mid = G.hue.y + G.hue.h / 2;

            ui_cp_hsv2rgb(ui_cp_hue, ui_cp_dsat * 2.0 / (1.0 + ui_cp_dsat), 0.5 * (1.0 + ui_cp_dsat), &r1, &g1, &b1);
            ui_cp_vtx(&v[0], G.hue.x, G.hue.y, 255, 255, 255, 255);
            ui_cp_vtx(&v[1], G.hue.x + G.hue.w, G.hue.y, 255, 255, 255, 255);
            ui_cp_vtx(&v[2], G.hue.x, mid, r1, g1, b1, 255);
            ui_cp_vtx(&v[3], G.hue.x + G.hue.w, mid, r1, g1, b1, 255);
            SDL_RenderGeometry(renderer, NULL, v, 4, tri, 6);
            ui_cp_vtx(&v[0], G.hue.x, mid, r1, g1, b1, 255);
            ui_cp_vtx(&v[1], G.hue.x + G.hue.w, mid, r1, g1, b1, 255);
            ui_cp_vtx(&v[2], G.hue.x, G.hue.y + G.hue.h, 0, 0, 0, 255);
            ui_cp_vtx(&v[3], G.hue.x + G.hue.w, G.hue.y + G.hue.h, 0, 0, 0, 255);
            SDL_RenderGeometry(renderer, NULL, v, 4, tri, 6);
        }
        m.x = G.hue.x - 3; m.w = G.hue.w + 6; m.h = 7;
        m.y = G.hue.y + (int)((1.0 - ui_cp_light) * (G.hue.h - 1) + 0.5) - 3;
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 245);
        ui_pill(&m);
    } else {
    /* the square: white to the hue from left to right, then clear to black from top to bottom */
""", "dot grid drawing")
edit("""    {                                           /* the preview card:""", """    }                                           /* v103c: end of the classic square */

    {                                           /* the preview card:""", "end of classic")
edit("""    if (ui_cp_target != 0) {                    /* the seek bar,""", """    for (i = 0; i < 2; i++) {                   /* v103c: Dots | Smooth */
        int on = i == cfg_pick_style;

        if (on)
            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 80);
        else
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, ui_pf_in(&G.sty[i], ui_prefs_mx, ui_prefs_my) ? 34 : 22);
        ui_pill(&G.sty[i]);
        ui_label_c(G.sty[i].x + G.sty[i].w / 2, G.sty[i].y + G.sty[i].h / 2, i ? "Smooth" : "Dots", 14, 225, 225, 225, 255);
    }
    {                                           /* v103c: copy the hex */
        SDL_Rect a = { G.cpy.x + 5, G.cpy.y + 5, 9, 11 }, b = { a.x + 3, a.y + 3, 9, 11 };
        int c = ui_pf_in(&G.cpy, ui_prefs_mx, ui_prefs_my) ? 255 : 160;

        SDL_SetRenderDrawColor(renderer, c, c, c, 255);
        SDL_RenderDrawRect(renderer, &a);
        SDL_RenderDrawRect(renderer, &b);
    }

    if (ui_cp_target != 0) {                    /* the seek bar,""", "toggle and copy drawing")
edit("""    if (ui_cp_drag == 1) {
        ui_cp_sat""", """    if (!cfg_pick_style) {                      /* v103c: snap to the dots; the strip is lightness */
        ui_cp_hsl_sync();
        if (ui_cp_drag == 1) {
            int cx = av_clip((x - G->sq.x) * UI_CP_DOTS / FFMAX(G->sq.w, 1), 0, UI_CP_DOTS - 1);
            int cy = av_clip((y - G->sq.y) * UI_CP_DOTS / FFMAX(G->sq.h, 1), 0, UI_CP_DOTS - 1);

            ui_cp_hue = cx * 360.0 / UI_CP_DOTS;
            ui_cp_dsat = 1.0 - cy / (double)(UI_CP_DOTS - 1);
            if (ui_cp_light < 0.15 || ui_cp_light > 0.9)
                ui_cp_light = 0.6;              /* from black or white a dot would show nothing */
        } else if (ui_cp_drag == 2) {
            ui_cp_light = 1.0 - av_clipd((double)(y - G->hue.y) / FFMAX(G->hue.h - 1, 1), 0.0, 1.0);
        }
        ui_cp_hsl_put();
    } else if (ui_cp_drag == 1) {
        ui_cp_sat""", "dragging")
edit("""    if (ui_pf_in(&G.sq, x, y) || ui_pf_in(&G.hue, x, y)) {""", """    for (i = 0; i < 2; i++)                     /* v103c */
        if (ui_pf_in(&G.sty[i], x, y)) {
            ui_cp_blur();
            cfg_pick_style = i;
            settings_save();
            return 1;
        }
    if (ui_pf_in(&G.cpy, x, y)) {
        char text[8];
        int r, g, b;

        ui_cp_blur();
        ui_cp_get(&r, &g, &b);
        snprintf(text, sizeof(text), "#%02X%02X%02X", r, g, b);
        SDL_SetClipboardText(text);
        return 1;
    }
    if (ui_pf_in(&G.sq, x, y) || ui_pf_in(&G.hue, x, y)) {""", "clicks")
edit("""    ui_cp_hue = av_clipd(ui_cp_hue - ay * 6.0, 0.0, 359.99);
    ui_cp_apply();""", """    if (cfg_pick_style) {
        ui_cp_hue = av_clipd(ui_cp_hue - ay * 6.0, 0.0, 359.99);
    } else {                                    /* v103c: the wheel changes brightness */
        ui_cp_hsl_sync();
        ui_cp_light = av_clipd(ui_cp_light + ay * 0.03, 0.0, 1.0);
        ui_cp_hsl_put();
    }
    ui_cp_apply();""", "wheel")

# ---------------- backdrops
edit("static int ui_bubble_backdrop(VideoState *is);\n",
     "static int ui_bubble_backdrop(VideoState *is);\nstatic int ui_backdrop(VideoState *is);\n", "declare")
edit("if (ui_bubble_backdrop(s) && s->show_mode == SHOW_MODE_RDFT)",
     "if (ui_backdrop(s) && s->show_mode == SHOW_MODE_RDFT)", "call")
before("static SDL_Texture *ui_make_target(int w, int h)\n{", """/* ----- v103c: flower backdrops ----- */
static void ui_petal(double x, double y, double len, double wid, double ang, SDL_Color c, int alpha)
{
    enum { N = 14 };
    SDL_Vertex v[N + 1];
    int idx[N * 3], i;
    double ca = cos(ang), sa = sin(ang);

    c.a = (Uint8)av_clip(alpha, 0, 255);
    memset(v, 0, sizeof(v));
    v[0].position.x = (float)x;
    v[0].position.y = (float)y;
    v[0].color = c;
    for (i = 0; i < N; i++) {                   /* a teardrop, its tip along the angle */
        double t = i * 6.2831853 / N, px = len * 0.5 * cos(t), py = wid * 0.5 * sin(t) * sin(t * 0.5);

        v[i + 1].position.x = (float)(x + px * ca - py * sa);
        v[i + 1].position.y = (float)(y + px * sa + py * ca);
        v[i + 1].color = c;
        idx[i * 3] = 0;
        idx[i * 3 + 1] = i + 1;
        idx[i * 3 + 2] = (i + 1) % N + 1;
    }
    SDL_RenderGeometry(renderer, NULL, v, N + 1, idx, N * 3);
}

static void ui_flower(double x, double y, double rad, double ang, int petals, SDL_Color c, int alpha)
{
    int i;

    for (i = 0; i < petals; i++) {
        double a = ang + i * 6.2831853 / petals;

        ui_petal(x + cos(a) * rad * 0.5, y + sin(a) * rad * 0.5, rad, rad * 0.75, a + 3.14159265, c, alpha);
    }
}

static int ui_flower_backdrop(VideoState *is)
{
    static double drift = 0.0, last_t = 0.0, wind = 0.0;
    static float lvl = 0.0f, slow = 0.0f, pulse = 0.0f;
    static int beats = 0;
    double t = av_gettime_relative() / 1000000.0, dt, h0, s0, v0, m;
    int W = is->width, H = is->height, i, k;
    SDL_Color c;
    SDL_Rect bg = { 0, 0, W, H };

    if (!is->audio_st || ui_has_cover(is) || W <= 0 || H <= 0)
        return 0;
    dt = last_t > 0.0 ? av_clipd(t - last_t, 0.0, 0.1) : 0.0;
    last_t = t;
    if (is->paused)
        dt = 0.0;
    lvl += ((is->paused ? 0.0f : av_clipf(is->level * 4.0f, 0.0f, 1.0f)) - lvl) * 0.2f;
    slow += (lvl - slow) * 0.04f;
    pulse = FFMAX(0.0f, pulse - (float)dt * 1.8f);
    if (lvl - slow > 0.10f && pulse < 0.4f) {
        pulse = 1.0f;
        beats++;
    }
    drift += dt * (0.05 + 0.18 * lvl);
    wind += dt * 0.30 * pulse * (beats & 1 ? 1 : -1);
    ui_rgb2hsv(cfg_bar_r, cfg_bar_g, cfg_bar_b, &h0, &s0, &v0);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_hsv2rgb(h0, s0 * 0.7, 0.07 + 0.07 * lvl, &c);
    SDL_SetRenderDrawColor(renderer, c.r, c.g, c.b, 255);
    SDL_RenderFillRect(renderer, &bg);
    m = FFMIN(W, H);

    if (cfg_backdrop == 1) {                    /* petal drift: loudness is wind, a beat is a gust */
        for (i = 0; i < 80; i++) {
            double r1 = fmod(i * 0.61803398875, 1.0), r2 = fmod(i * 0.38196601125 + 0.17, 1.0);
            double r3 = fmod(i * 0.7548776662, 1.0);
            double fall = fmod(drift * (0.6 + 0.8 * r1) + r2, 1.0);
            double x = fmod(r3 + wind * (0.4 + r1) + 0.05 * sin(t * (0.4 + r2) + i) + 100.0, 1.0);
            double len = m * (0.025 + 0.045 * r2);

            ui_hsv2rgb(h0 + 0.05 * sin(i * 1.3), 0.08 + 0.50 * r1, 1.0, &c);
            ui_petal(W * (x * 1.2 - 0.1), H * (fall * 1.2 - 0.1), len,
                     len * (0.15 + 0.55 * fabs(cos(drift * 14 * (0.5 + r3) + i))), drift * 9 * (r3 - 0.5) + i, c,
                     (int)(130 + 110 * r2));
        }
    } else if (cfg_backdrop == 2) {             /* night garden: three layers of grey flowers */
        for (k = 0; k < 3; k++)
            for (i = 0; i < 14; i++) {
                int id = k * 14 + i, open = beats && id == (beats * 17) % 42;
                double r1 = fmod(id * 0.61803398875, 1.0), r2 = fmod(id * 0.7548776662 + 0.3, 1.0);
                double x = fmod(r1 + drift * 0.03 * (k + 1), 1.0) * 1.2 - 0.1;
                double rad = m * (0.025 + 0.022 * k) * (0.8 + 0.5 * r2) * (open ? 1.0 + 0.8 * pulse : 1.0);
                int g = 60 + 80 * k + (k == 2 ? 30 : 0);

                c.r = c.g = c.b = (Uint8)g;
                c.a = 255;
                if (k == 2) {                   /* the front ones glow in the accent with the loudness */
                    c.r = (Uint8)(g + (cfg_bar_r - g) * lvl);
                    c.g = (Uint8)(g + (cfg_bar_g - g) * lvl);
                    c.b = (Uint8)(g + (cfg_bar_b - g) * lvl);
                }
                ui_flower(W * x, H * r2 + 8 * sin(t * 0.3 + id), rad, id + t * 0.05 * (r1 - 0.5), 5, c, 120 + 55 * k);
            }
    } else {                                    /* bloom pulse: one big flower, a ring opens on each beat */
        double b = m * 0.07 * (1.0 + 0.25 * lvl);

        if (pulse > 0.0f) {
            ui_hsv2rgb(h0 + 0.08, 0.35, 1.0, &c);
            ui_flower(W * 0.5, H * 0.5, b * (5.0 + 1.8 * (1.0 - pulse)), -t * 0.08, 20, c, (int)(90 * pulse));
        }
        for (k = 4; k >= 0; k--) {
            ui_hsv2rgb(h0 + 0.035 * k - 0.07, 0.75 - 0.12 * (4 - k), 1.0 - 0.07 * k, &c);
            ui_flower(W * 0.5, H * 0.5, b * (1.0 + 0.95 * k) * (1.0 + 0.05 * sin(t * 1.4 - k)),
                      t * 0.1 * (k & 1 ? -1 : 1) + k * 0.4, 6 + 2 * k, c, 150 + 20 * lvl);
        }
    }
    return 1;
}

static int ui_backdrop(VideoState *is)
{
    if (cfg_backdrop == 4)
        return ui_aurora_backdrop(is);
    return cfg_backdrop ? ui_flower_backdrop(is) : ui_bubble_backdrop(is);
}

""", "flower drawing")

# ---------------- Theme panel: a Backdrop row, and presets carry a backdrop
edit("#define UI_TH_HEAD  84                  /* title line and preset line */",
     "#define UI_TH_HEAD  124                 /* title, preset line and backdrop line */\n#define UI_TH_BD    5", "header height")
edit("const char *name; int accent, glass, tint, round; } UiTheme;", "const char *name; int accent, glass, tint, round, bd; } UiTheme;", "theme field")
for old, bd in (('50, 100 },\n    { "Mono', 1), ('55,  60 },', 2), ('65, 100 },', 3), ('0x5B3FA8, 50, 100 },', 4)):
    new = old.replace(" }", ", %d }" % bd, 1)
    edit(old, new, "preset backdrop %d" % bd)
edit("cfg_tint == t->tint && cfg_round == t->round && !cfg_solid;",
     "cfg_tint == t->tint && cfg_round == t->round && !cfg_solid && cfg_backdrop == t->bd;", "preset match")
edit("    cfg_round = t->round;\n    cfg_solid = 0;", "    cfg_round = t->round;\n    cfg_backdrop = t->bd;\n    cfg_solid = 0;", "preset applies")
edit("r.y = p->y + UI_TH_HEAD - 40;", "r.y = p->y + UI_TH_HEAD - 80;", "preset line")
before("static SDL_Rect ui_prefs_rect(int ww, int wh)\n{", """static const char *const ui_bd_name[UI_TH_BD] = { "Bubbles", "Petals", "Garden", "Bloom", "Aurora" };

static SDL_Rect ui_theme_bd(const SDL_Rect *p, int i)
{
    SDL_Rect r;

    r.w = (p->w - 2 * UI_TH_MG) / UI_TH_BD;
    r.x = p->x + UI_TH_MG + i * r.w;
    r.y = p->y + UI_TH_HEAD - 40;
    r.h = 32;
    return r;
}

""", "backdrop places")
edit("""    } else
    ui_ps_draw(&p);""", """        for (i = 0; i < UI_TH_BD; i++) {        /* v103c: the backdrop */
            SDL_Rect r = ui_theme_bd(&p, i);
            int on = i == cfg_backdrop, w = ui_pf_in(&r, ui_prefs_mx, ui_prefs_my) ? 255 : 190;

            ui_label_c(r.x + r.w / 2, r.y + r.h / 2, ui_bd_name[i], r.w < 90 ? 12 : 15,
                       on ? av_clip(cfg_bar_r + 40, 0, 255) : w, on ? av_clip(cfg_bar_g + 40, 0, 255) : w,
                       on ? av_clip(cfg_bar_b + 40, 0, 255) : w, 255);
        }
    } else
    ui_ps_draw(&p);""", "backdrop row drawing")
edit("""                    ui_theme_apply(t);
""", """                    ui_theme_apply(t);
            }
            for (t = 0; t < UI_TH_BD; t++) {    /* v103c */
                SDL_Rect r = ui_theme_bd(&p, t);

                if (ui_pf_in(&r, x, y)) {
                    cfg_backdrop = t;
                    settings_save();
                }
""", "backdrop clicks")

open(P, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("v103c applied: %d edits" % n)
