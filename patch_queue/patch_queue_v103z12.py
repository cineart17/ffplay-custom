#!/usr/bin/env python3
"""v103z12: the Preferences header and category bar float as liquid glass, and the rows scroll behind them.
Run from ~/build/ffmpeg-6.1.1, on top of v103z11. Nothing is written unless every edit fits."""
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
if "v103z12" in src:
    print("Already applied (v103z12): nothing changed.")
    sys.exit(0)
if "v103z11" not in src:
    sys.exit("v103z11 is not applied yet: apply it first. Nothing was written.")

count = 0

def edit(name, old, new):
    global src, count
    n = src.count(old)
    if n != 1:
        sys.exit("FAILED at '%s': anchor found %d times. Nothing was written." % (name, n))
    src = src.replace(old, new)
    count += 1
    print("ok  " + name)

def between(start, end):
    a = src.find(start)
    b = src.find(end, a)
    if a < 0 or b < 0:
        sys.exit("FAILED: block '%s' not found. Nothing was written." % start)
    return src[a:b]

edit("the floating glass",
"/* v90b: a floating pill for a panel (the panels",
"""/* v103z12: the floating pieces of Preferences. ui_pr_fb = the blur of the panel as drawn so far, rows and all */
static SDL_Texture *ui_pr_fb = NULL;
#define UI_PR_SHRINK 5          /* how much the picture is shrunk: that is the blur */

/* Blur what is on the screen under the header and the bar. Only those two strips are read back. */
static void ui_pr_grab(const SDL_Rect *p)
{
    static SDL_Texture *tex;
    static SDL_Renderer *made_for;
    static Uint32 *full, *small;
    static int tw, th;
    int w = ui_gw / UI_PR_SHRINK, h = ui_gh / UI_PR_SHRINK, s;

    ui_pr_fb = NULL;
    if (w < 8 || h < 8)
        return;
    if (!tex || made_for != renderer || tw != w || th != h) {
        if (tex && made_for == renderer)
            SDL_DestroyTexture(tex);
        av_freep(&full);
        av_freep(&small);
        tex = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STATIC, w, h);
        full = av_malloc_array(ui_gw, 4 * (size_t)ui_gh);
        small = av_malloc_array(w, 4 * (size_t)h);
        made_for = renderer;
        tw = w;
        th = h;
        if (!tex || !full || !small)
            return;
        memset(small, 0, 4 * (size_t)w * h);
        SDL_UpdateTexture(tex, NULL, small, w * 4);
        SDL_SetTextureScaleMode(tex, SDL_ScaleModeLinear);
    }
    if (!full || !small)
        return;
    for (s = 0; s < 2; s++) {
        int top = s ? p->y + p->h - UI_PREF_FOOT : p->y, high = s ? UI_PREF_FOOT : UI_PREF_HEAD;
        int x0 = av_clip(p->x / UI_PR_SHRINK, 0, w - 1), y0 = av_clip(top / UI_PR_SHRINK, 0, h - 1);
        int x1 = av_clip((p->x + p->w) / UI_PR_SHRINK + 1, x0 + 1, w);
        int y1 = av_clip((top + high) / UI_PR_SHRINK + 1, y0 + 1, h);
        SDL_Rect from = { x0 * UI_PR_SHRINK, y0 * UI_PR_SHRINK, (x1 - x0) * UI_PR_SHRINK, (y1 - y0) * UI_PR_SHRINK };
        SDL_Rect to = { x0, y0, x1 - x0, y1 - y0 };
        int x, y, i, j;

        if (SDL_RenderReadPixels(renderer, &from, SDL_PIXELFORMAT_ARGB8888, full, from.w * 4))
            return;
        for (y = 0; y < to.h; y++)
            for (x = 0; x < to.w; x++) {
                unsigned r = 0, g = 0, b = 0, n = UI_PR_SHRINK * UI_PR_SHRINK;

                for (j = 0; j < UI_PR_SHRINK; j++)
                    for (i = 0; i < UI_PR_SHRINK; i++) {
                        Uint32 c = full[(y * UI_PR_SHRINK + j) * from.w + x * UI_PR_SHRINK + i];

                        r += c >> 16 & 255;
                        g += c >> 8 & 255;
                        b += c & 255;
                    }
                small[y * to.w + x] = 0xff000000u | r / n << 16 | g / n << 8 | b / n;
            }
        SDL_UpdateTexture(tex, &to, small, to.w * 4);
    }
    ui_pr_fb = tex;
}
static void ui_rr_line(const SDL_Rect *t, int r, int alpha);

static void ui_pr_glass(const SDL_Rect *t)
{
    if (cfg_solid) {                            /* Solid: a plain fill, so rows do not show through the text */
        int r, g, b;

        ui_solid_fill(&r, &g, &b);
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        SDL_SetRenderDrawColor(renderer, r, g, b, 250);
        ui_pill(t);
        ui_rr_line(t, (int)(t->h / 2 * ui_round_k() + 0.5), 60);
        return;
    }
    ui_float_glass(t, ui_pr_fb, 255, 0);
}

/* v90b: a floating pill for a panel (the panels""")

edit("search button: glass while closed",
"""    SDL_SetRenderDrawColor(renderer, 26, 29, 36, (int)(255.0 * av_clipd(ui_ps_t * 4.0, 0.0, 1.0)));
    ui_pill(&box);                              /* solid underneath once it grows, so the rows behind do not show through */
    ui_pnl_pill(&box, ui_pf_in(&box, ui_prefs_mx, ui_prefs_my), ui_ps_focus);""",
"""    if (!ui_theme_mode && ui_ps_t < 0.01) {     /* v103z12 */
        ui_pr_glass(&box);
    } else {
        SDL_SetRenderDrawColor(renderer, 26, 29, 36, (int)(255.0 * av_clipd(ui_ps_t * 4.0, 0.0, 1.0)));
        ui_pill(&box);                          /* solid underneath once it grows, so the rows behind do not show through */
        ui_pnl_pill(&box, ui_pf_in(&box, ui_prefs_mx, ui_prefs_my), ui_ps_focus);
    }""")

edit("category places",
"""    int w = (p->w - 16) / (SC_N - 3);
""",
"""    int w = (p->w - 28) / (SC_N - 3);           /* v103z12: inside the floating bar */
""")
edit("category x", "r.x = p->x + 8 + (c > SC_COLOURS", "r.x = p->x + 14 + (c > SC_COLOURS")
edit("category height", "r.h = UI_PREF_FOOT - 6;\n    return r;", "r.h = UI_PREF_FOOT - 12;\n    return r;")

# the header and the categories are now drawn after the rows
a = src.find("    if (!ui_theme_mode) {                       /* v103r: the header")
b = src.find("    n = ui_pg_build(&view, it, 16, &total);     /* the page", a)
if a < 0 or b < 0:
    sys.exit("FAILED: header block not found. Nothing was written.")
chrome = src[a:b]
src = src[:a] + src[b:]

def fix(name, old, new):
    global chrome, count
    if chrome.count(old) != 1:
        sys.exit("FAILED at '%s'. Nothing was written." % name)
    chrome = chrome.replace(old, new)
    count += 1
    print("ok  " + name)

fix("back button: glass",
"""        SDL_SetRenderDrawColor(renderer, 255, 255, 255, ui_pf_in(&back, ui_prefs_mx, ui_prefs_my) ? 40 : 18);
        ui_pill(&back);
        ui_rr_line(&back, ui_round_k() > 0.5 ? bs / 2 : (int)(bs * ui_round_k()), 40);""",
"""        ui_pr_glass(&back);
        if (ui_pf_in(&back, ui_prefs_mx, ui_prefs_my)) {
            SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 30);
            ui_pill(&back);
        }""")

fix("title: glass",
"""        if (UI_PREF_HEAD >= 52) {""",
"""        {                                       /* v103z12: a glass capsule as wide as the words */
            int tw = ui_text_width(tt, tpx), lw = UI_PREF_HEAD >= 52 ? ui_text_width(line, 13) : 0;
            SDL_Rect cap = { tx - 8, back.y - 4, FFMIN(FFMAX(tw, lw) + 32, room + 16), bs + 8 };

            if (UI_PREF_HEAD >= 68)
                cap.y = back.y - 6, cap.h = bs + 12;
            ui_pr_glass(&cap);
            tx += 8;
        }
        if (UI_PREF_HEAD >= 52) {""")

a = chrome.find("        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 40);\n        SDL_RenderDrawLine(")
b = chrome.find("    }\n    for (c = 0; c < SC_N", a)
if a < 0 or b < 0:
    sys.exit("FAILED: footer line not found. Nothing was written.")
chrome = chrome[:a] + """        if (UI_PREF_FOOT > 0) {                 /* v103z12: the bar the categories sit on floats */
            SDL_Rect dock = { p.x + 14, p.y + p.h - UI_PREF_FOOT + 1, p.w - 28, UI_PREF_FOOT - 9 };

            ui_pr_glass(&dock);
        }
""" + chrome[b:]
count += 1
print("ok  category bar: glass")

fades = between("    if (!ui_theme_mode) {                       /* v103z11: rows fade out",
                "    if (ui_theme_mode) {                        /* v103: title and presets */")
edit("draw them over the rows", fades,
"""    if (!ui_theme_mode) {                       /* v103z12 */
        ui_pr_fb = NULL;
        if (!cfg_solid)
            ui_pr_grab(&p);
""" + "".join("    " + l + "\n" if l else "\n" for l in chrome.splitlines()) + "    }\n")

edit("rows run behind the glass",
"""    SDL_RenderSetClipRect(renderer, &body);
    for (k = 0; k < n && !ui_theme_mode; k++) {        /* v103q: the cards, under the rows */""",
"""    pane = body;
    if (!ui_theme_mode) {                       /* v103z12: the whole panel, under the header and the bar */
        pane.y = p.y + 3;
        pane.h = p.h - 6;
    }
    SDL_RenderSetClipRect(renderer, &pane);
    for (k = 0; k < n && !ui_theme_mode; k++) {        /* v103q: the cards, under the rows */""")

edit("the pane", "    SDL_Rect p, view, body;\n", "    SDL_Rect p, view, body, pane;\n")

edit("rows leave at the panel edge",
"""        if (cy + it[k].h / 2 < view.y || cy - it[k].h / 2 > view.y + view.h)
            continue;                           /* scrolled out of sight */
        if (ui_pref_dots(i)) {""",
"""        if (cy + it[k].h / 2 < p.y || cy - it[k].h / 2 > p.y + p.h)
            continue;                           /* scrolled out of sight */
        if (ui_pref_dots(i)) {""")

edit("scrolling choices keep the pane",
"""            if (scr)
                SDL_RenderSetClipRect(renderer, &body);""",
"""            if (scr)
                SDL_RenderSetClipRect(renderer, &pane);""")

open(PATH, "w", encoding="utf-8").write(src)
print("%d edits applied to %s" % (count, PATH))
