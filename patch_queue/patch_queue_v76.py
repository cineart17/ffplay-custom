#!/usr/bin/env python3
"""patch_queue_v76.py - floating liquid glass search box and buttons, and the two button fixes.

  * The search box and its buttons float over the small tiles as liquid glass: the tiles scroll up behind them and show
    through, blurred a little and bent at the rim, with a thin bright edge. At the top of the page the tiles start below
    the box, as before.
  * A tile that is behind the box or a button cannot be hovered, tapped or right-clicked through it.
  * The view button stays in one place: room for both buttons is kept in the Grid view too.
  * The size button has its own icon (a small square beside a large one), so it no longer looks like the view button.

Usage (from ~/build/ffmpeg-6.1.1):   python3 ~/build/patch_queue_v76.py [path/to/ffplay.c]
Needs v75 applied first. Nothing is written unless every edit matches exactly once. A second run changes nothing.
"""
import os
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
if not os.path.exists(path):
    path = os.path.expanduser("~/build/ffmpeg-6.1.1/fftools/ffplay.c")
if not os.path.exists(path):
    sys.exit("v76: FAILED: cannot find ffplay.c (run this from ~/build/ffmpeg-6.1.1). Nothing was written.")
src = open(path, encoding="utf-8").read()
orig = src
applied = 0


def edit(old, new, what):
    """Replace exactly one occurrence of old, or stop with nothing written."""
    global src, applied
    n = src.count(old)
    if n != 1:
        sys.exit("v76: FAILED at '%s' (anchor found %d times). Nothing was written." % (what, n))
    src = src.replace(old, new)
    applied += 1


if "v76: floating glass" in src:
    print("v76: already applied, nothing changed.")
    sys.exit(0)
if "v75: the size button" not in src:
    sys.exit("v76: FAILED: v75 is not applied here (apply patch_queue_v75.py first). Nothing was written.")

# ---------------------------------------------------------------- the size icon
edit("       UI_IC_N };\n", "       UI_IC_TSIZE,                             /* v76 */\n       UI_IC_N };\n", "icon id")

edit("""    case UI_IC_GRID:                            /* v50: four soft squares */
""", """    case UI_IC_TSIZE:                           /* v76: the tile size: a small square beside a large one, on one bottom line */
        ic_rrect(3, 14, 5.5f, 5.5f, 1.4f);
        ic_rrect(11, 9, 10.5f, 10.5f, 2.2f);
        break;
    case UI_IC_GRID:                            /* v50: four soft squares */
""", "icon shape")

# ---------------------------------------------------------------- the glass renderer: options for the floating controls
edit("""static void ui_liquid(const SDL_Rect *t, int r, int tr, int tg, int tb, int ta, int shadow)
{""", """/* v76: set only while the floating controls of the small tiles are drawn; at these values every other panel is as it was */
static SDL_Texture *ui_lg_src = NULL;           /* the blurred picture to show through (NULL = the usual one) */
static double ui_lg_lens = 0.0;                 /* how many pixels the rim bends the picture */
static double ui_lg_fade = 1.0;                 /* the whole panel fades with this */
static int ui_lg_rim = 0;                       /* 1 = a thin bright edge */

static void ui_liquid(const SDL_Rect *t, int r, int tr, int tg, int tb, int ta, int shadow)
{""", "glass options")

edit("""    SDL_Texture *bt = ui_blur_tex[1];           /* a light blur: the glass stays sharp */
""", """    SDL_Texture *bt = ui_lg_src ? ui_lg_src : ui_blur_tex[1];   /* a light blur: the glass stays sharp */
""", "glass source")

edit("""        double s = 0.0;                                 /* no lens: the picture behind is not bent at the edge */
""", """        double q = 1.0 - av_clipd(d / D, 0.0, 1.0);
        double s = ui_lg_lens * q * q;                  /* no lens (0) for the panels; v76: the floating controls bend the picture at the edge */
""", "glass lens")

edit("""    SDL_SetTextureBlendMode(bt, SDL_BLENDMODE_BLEND);
    SDL_RenderGeometry(renderer, bt, vt, nv + 1, idx, ni);     /* the bent, blurred picture */
""", """    if (ui_lg_fade < 1.0)
        for (j = 0; j <= nv; j++) {             /* v76 */
            vt[j].color.a = (Uint8)(vt[j].color.a * ui_lg_fade);
            vh[j].color.a = (Uint8)(vh[j].color.a * ui_lg_fade);
        }
    SDL_SetTextureBlendMode(bt, SDL_BLENDMODE_BLEND);
    SDL_RenderGeometry(renderer, bt, vt, nv + 1, idx, ni);     /* the bent, blurred picture */
""", "glass fade")

edit("""    (void)nrim;                                 /* no highlight and no bright rim: plain glass */
""", """    if (ui_lg_rim) {                            /* v76: the floating controls: a soft light on the upper half and a thin bright edge */
        for (j = 0; j <= nv; j++) {
            vs[j].color.a = (Uint8)(vs[j].color.a * 0.35 * ui_lg_fade);
            vr[j].color.a = (Uint8)(vr[j].color.a * 0.55 * ui_lg_fade);
        }
        SDL_RenderGeometry(renderer, NULL, vs, nv + 1, idx, ni);
        SDL_RenderGeometry(renderer, NULL, vr, nv + 1, idx, nrim);
    }                                           /* the panels have no highlight and no bright rim: plain glass */
""", "glass rim")

# ---------------------------------------------------------------- the floating glass itself
edit("""/* The idle background: a few soft glows in the bar color that drift slowly.""",
     """/* ----- v76: floating glass -----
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

/* The idle background: a few soft glows in the bar color that drift slowly.""", "float functions")

# ---------------------------------------------------------------- a tile behind a control is not under the mouse
edit("""    int i;

    for (i = ui_tvh_n - 1; i >= 0; i--) {       /* the last one drawn is the nearest */
""", """    int i;

    {                                           /* v76: the floating controls are over the tiles: nothing is hit through them */
        const SDL_Rect *fr[3] = { &ui_tv_sbox, &ui_tv_pbtn, &ui_tv_zbtn };
        const int on[3] = { ui_tv_sbox_ok, ui_tv_pbtn_ok, ui_tv_zbtn_ok };

        for (i = 0; i < 3; i++)
            if (on[i] && x >= fr[i]->x && x < fr[i]->x + fr[i]->w && y >= fr[i]->y && y < fr[i]->y + fr[i]->h)
                return 0;
    }
    for (i = ui_tvh_n - 1; i >= 0; i--) {       /* the last one drawn is the nearest */
""", "hit through")

# ---------------------------------------------------------------- the view button stays in place
edit("""    box.w = FFMIN(box.w, W - 16 - (cfg_tv_list ? 2 : 1) * (box.h + 10));     /* v75: room for the buttons (the size button is only in the List view) */
    box.x = (W - box.w - (cfg_tv_list ? 2 : 1) * (box.h + 10)) / 2;         /* the box and its buttons are centred together */
""", """    box.w = FFMIN(box.w, W - 16 - 2 * (box.h + 10));            /* v76: room for both buttons in both views, so nothing moves on a click */
    box.x = (W - box.w - 2 * (box.h + 10)) / 2;
""", "fixed place")

# ---------------------------------------------------------------- the tiles scroll up behind the controls
edit("""    pclip.y = ctop;
    pclip.w = W;
    pclip.h = (int)avail;
    SDL_RenderSetClipRect(renderer, &pclip);
    ui_tv_list_items(is, -1,""", """    pclip.y = 0;                                /* v76: up behind the floating controls */
    pclip.w = W;
    pclip.h = cbot;
    SDL_RenderSetClipRect(renderer, &pclip);
    ui_tv_list_items(is, -1,""", "list clip")
edit("hs, hi, dt, now, ep, ctop, cbot, sm);\n    SDL_RenderSetClipRect(renderer, NULL);\n    ui_tv_list_cull(h0, ctop, cbot);\n",
     "hs, hi, dt, now, ep, 0, cbot, sm);\n    SDL_RenderSetClipRect(renderer, NULL);\n    ui_tv_list_cull(h0, 0, cbot);\n",
     "list cull")
edit("""    pclip.y = ctop;
    pclip.w = W;
    pclip.h = (int)avail;
    SDL_RenderSetClipRect(renderer, &pclip);
    for (s = 0; s < 4; s++) {
        UiTvSec *sec""", """    pclip.y = 0;                                /* v76 */
    pclip.w = W;
    pclip.h = cbot;
    SDL_RenderSetClipRect(renderer, &pclip);
    for (s = 0; s < 4; s++) {
        UiTvSec *sec""", "list search clip")
edit("sec->born, hs, hi, dt, now, ep, ctop, cbot, sm);", "sec->born, hs, hi, dt, now, ep, 0, cbot, sm);", "list search items")
edit("ui_tv_list_cull(h0, ctop, cbot);            /* a tile", "ui_tv_list_cull(h0, 0, cbot);               /* a tile", "list search cull")
edit("""        pclip.x = 0;                            /* nothing of the page is drawn over the search box */
        pclip.y = ctop;
        pclip.w = W;
        pclip.h = (int)avail;
""", """        pclip.x = 0;                            /* v76: the page goes up behind the floating controls */
        pclip.y = 0;
        pclip.w = W;
        pclip.h = cbot;
""", "grid search clip")
edit("""            if (ui_tvh[hk].r.y + ui_tvh[hk].r.h / 2 >= ctop && ui_tvh[hk].r.y + ui_tvh[hk].r.h / 2 < cbot)
                ui_tvh[hn++]""", """            if (ui_tvh[hk].r.y + ui_tvh[hk].r.h / 2 >= 0 && ui_tvh[hk].r.y + ui_tvh[hk].r.h / 2 < cbot)
                ui_tvh[hn++]""", "grid search cull")

# ---------------------------------------------------------------- the controls: drawn as glass
edit("""        if (!vm || ui_sf_p < 0.5) {             /* v57: no search box in the Stripfilm layout */
            SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
            SDL_SetRenderDrawColor(renderer, 16, 18, 24, al * 215 / 255);       /* v63: its own dark background: the picture behind never shows through */
            ui_pill(&box);
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, al * 24 / 255);     /* and a light veil on it, so the box stays defined */
            ui_pill(&box);
        }
""", """        SDL_Texture *fb = ui_tv_sbox_ok ? ui_float_blur(box.y + box.h + 24) : NULL;     /* v76: floating glass: what is behind the controls now */

        if (!vm || ui_sf_p < 0.5)               /* v57: no search box in the Stripfilm layout */
            ui_float_glass(&box, fb, al, 0);
""", "box glass")
edit("""                SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
                SDL_SetRenderDrawColor(renderer, 16, 18, 24, al * 215 / 255);
                ui_pill(bt);
                SDL_SetRenderDrawColor(renderer, 255, 255, 255, al * (hot ? 40 : 24) / 255);
                ui_pill(bt);
""", """                ui_float_glass(bt, fb, al, hot);        /* v76 */
""", "button glass")
a = "                } else {                        /* the size: four little dots that grow with the tiles */\n"
b = "                        ui_pill(&dot);\n                    }\n                }\n"
if src.count(a) != 1 or src.count(b) != 1:
    sys.exit("v76: FAILED at 'size dots'. Nothing was written.")
i, j = src.index(a), src.index(b) + len(b)
src = src[:i] + """                } else {                        /* v76: the size: its own icon */
                    ui_icon(UI_IC_TSIZE, bt->x + (bt->w - gs) / 2, bt->y + bt->h / 2, gs, 210, 210, 210,
                            al * (hot ? 255 : 200) / 255);
                }
""" + src[j:]
applied += 1
edit('ui_label(tx, cy, vis, tpx, 255, 255, 255, al * 68 / 100);', 'ui_label(tx, cy, vis, tpx, 255, 255, 255, al * 82 / 100);', "hint text")

# ---------------------------------------------------------------- draw order: the controls come after the tiles
a = "    {\n        int r, g, b, ipx = sm ? 16 : 18,"
b = "    ctop = box.y + box.h + (sm ? 10 : 18);\n    cbot = H - (sm ? 40 : 58);\n"
c = "    if (ui_tv_drag && ui_tv_press >= 0 && ui_tv_pressec == -1 && ui_tv_press < q_count) {"
if src.count(a) != 1 or src.count(b) != 1 or src.count(c) != 1 or not src.index(a) < src.index(b) < src.index(c):
    sys.exit("v76: FAILED at 'draw order'. Nothing was written.")
block = src[src.index(a):src.index(b)]
src = src.replace(block, "")
src = src.replace(c, "    SDL_RenderSetClipRect(renderer, NULL);\n    /* v76: floating glass: the search box and its buttons are drawn after the tiles, which scroll behind them */\n" + block + c)
applied += 1

# ---------------------------------------------------------------- the frame is a texture while the small tiles show
edit("int ww, wh, scene = (UI_ON(is) && is->ic && !cursor_hidden) || ui_wblur > 0.01;",
     "int ww, wh, scene = (UI_ON(is) && is->ic && !cursor_hidden) || ui_wblur > 0.01 || ui_tv_on(is);      /* v76: the floating glass needs the picture as a texture */",
     "scene")

if src == orig:
    sys.exit("v76: FAILED: nothing changed.")
open(path, "w", encoding="utf-8").write(src)
print("v76: %d edits applied to %s" % (applied, path))
