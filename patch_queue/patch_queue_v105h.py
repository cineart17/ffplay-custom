#!/usr/bin/env python3
"""v105h: home screen paging for Preferences pages and the file picker.

Run from ~/build/ffmpeg-6.1.1 (needs v105g). Writes nothing if any edit fails.
"""
import sys

PATH = "fftools/ffplay.c"
MARK = "v105h"
edits = []


def patch(name, old, new):
    edits.append((name, old, new))


patch("prototype",
"""static void ui_sw_frame(void);
""",
"""static void ui_sw_frame(void);
static void ui_sw_page(int kind, const SDL_Rect *reg);      /* v105h */
""")

patch("two page pictures",
"""    SDL_Texture *tex;               /* its picture */
""",
"""    SDL_Texture *tex;               /* its picture */
    int pg;                         /* v105h: 1 = two pages side by side, not a card on top */
    SDL_Rect reg;                   /* v105h: the part that slides */
    SDL_Texture *next;              /* v105h: the page coming in */
    double shown;                   /* v105h: where the pages were last drawn */
""")

patch("free them",
"""    ui_sw.tex = NULL;
    ui_sw.phase = UI_SW_NONE;
}
""",
"""    ui_sw.tex = NULL;
    if (ui_sw.next)
        SDL_DestroyTexture(ui_sw.next);
    ui_sw.next = NULL;
    ui_sw.pg = 0;
    ui_sw.phase = UI_SW_NONE;
}
""")

patch("pager",
"""/* called just before each frame is shown */
static void ui_sw_frame(void)
""",
"""/* v105h: copy the sliding part of the frame being drawn into a texture (made on first use) */
static int ui_sw_read(SDL_Texture **t)
{
    SDL_Rect *r = &ui_sw.reg;
    Uint8 *px = av_malloc((size_t)r->w * r->h * 4);
    int ok = 0;

    if (px && !SDL_RenderReadPixels(renderer, r, SDL_PIXELFORMAT_ARGB8888, px, r->w * 4)) {
        if (!*t && (*t = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STATIC, r->w, r->h)))
            SDL_SetTextureBlendMode(*t, SDL_BLENDMODE_NONE);
        ok = *t && !SDL_UpdateTexture(*t, NULL, px, r->w * 4);
    }
    av_free(px);
    return ok;
}

/* v105h: called by a panel after its content is drawn and before its header and footer, so those stay put */
static void ui_sw_page(int kind, const SDL_Rect *reg)
{
    SDL_Rect screen = { 0, 0, 0, 0 }, a, b;
    int ww, wh;

    if (!ui_sw.phase || ui_sw.kind != kind || ui_sw.tab != cur_tab)
        return;
    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    if (ww != ui_sw.ww || wh != ui_sw.wh)
        return;
    if (ui_sw.phase == UI_SW_GRAB) {    /* keep the page that is leaving */
        if (kind == UI_SW_PREFS && ui_sw.dir < 0 && ui_pref_sub < 0 && !ui_ps_q[0] && ui_sw_cat(&ui_sw.r, -1) < 0)
            return;                     /* this swipe closes Preferences: the whole card leaves, as before */
        screen.w = ww, screen.h = wh;
        if (SDL_IntersectRect(reg, &screen, &ui_sw.reg))
            ui_sw.pg = ui_sw_read(&ui_sw.tex);
        return;
    }
    if (!ui_sw.pg || !ui_sw_read(&ui_sw.next))
        return;
    a = ui_sw.reg;
    a.x += (int)lround(ui_sw.dx * ui_sw.reg.w / ui_sw.r.w);     /* the old page, under the fingers */
    b = a;
    b.x += ui_sw.dir * ui_sw.reg.w;                             /* the new one, right beside it */
    SDL_RenderSetClipRect(renderer, &ui_sw.reg);
    SDL_RenderCopy(renderer, ui_sw.tex, NULL, &a);
    SDL_RenderCopy(renderer, ui_sw.next, NULL, &b);
    SDL_RenderSetClipRect(renderer, NULL);
    ui_sw.shown = ui_sw.dx;
}

/* called just before each frame is shown */
static void ui_sw_frame(void)
""")

patch("pages need no second snapshot",
"""        if (ui_sw_snap()) {
            ui_sw_go();
""",
"""        if (ui_sw.pg || ui_sw_snap()) {     /* v105h */
            ui_sw_go();
""")

patch("card drawing: start",
"""    part = fabs(ui_sw.dx) / ui_sw.r.w;
""",
"""    if (!ui_sw.pg) {                            /* v105h: a card on top (pages are drawn by ui_sw_page) */
    part = fabs(ui_sw.dx) / ui_sw.r.w;
""")

patch("card drawing: end",
"""    SDL_RenderCopy(renderer, ui_sw.tex, NULL, &d);
    SDL_RenderSetClipRect(renderer, NULL);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
""",
"""    SDL_RenderCopy(renderer, ui_sw.tex, NULL, &d);
    SDL_RenderSetClipRect(renderer, NULL);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
    }
""")

patch("finish only once the last position is on screen",
"""    if (ui_sw.phase == UI_SW_SETTLE && ui_sw.dx == ui_sw.tgt) {
""",
"""    if (ui_sw.phase == UI_SW_SETTLE && ui_sw.dx == ui_sw.tgt && (!ui_sw.pg || ui_sw.shown == ui_sw.tgt)) {
""")

patch("Preferences: slide the page, not the header or pill",
"""    SDL_RenderSetClipRect(renderer, NULL);
    if (!ui_theme_mode) {                       /* v103z12 */
        ui_pr_fb = NULL;
""",
"""    SDL_RenderSetClipRect(renderer, NULL);
    if (!ui_theme_mode) {                       /* v105h: between the round corners */
        int rad = (int)(28 * ui_round_k() + 0.5) + 2;
        SDL_Rect reg = { p.x + 3, p.y + rad, p.w - 6, p.h - 2 * rad };

        ui_sw_page(UI_SW_PREFS, &reg);
    }
    if (!ui_theme_mode) {                       /* v103z12 */
        ui_pr_fb = NULL;
""")

patch("picker: slide the list, not the sidebar, header or footer",
"""    SDL_RenderSetClipRect(renderer, NULL);
    /* ---- v90c: the header is split""",
"""    SDL_RenderSetClipRect(renderer, NULL);
    {                                           /* v105h: right of the sidebar, above the footer */
        int rad = (int)(28 * ui_round_k() + 0.5) + 2;
        SDL_Rect reg = { L.list.x + 3, L.p.y + rad, L.list.w - 6, L.list.y + L.list.h - L.p.y - rad };

        ui_sw_page(UI_SW_PICKER, &reg);
    }
    /* ---- v90c: the header is split""")

patch("picker: the swipe starts over the list",
"""ui_sw_wheel(UI_SW_PICKER, &L.p, ev)""",
"""ui_sw_wheel(UI_SW_PICKER, &L.list, ev)""")


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else PATH
    with open(path, encoding="utf-8", errors="surrogateescape") as f:
        src = f.read()
    if MARK in src:
        print("Already applied.")
        return
    if "v105g" not in src:
        sys.exit("v105g is not applied. Nothing written.")
    for name, old, new in edits:
        n = src.count(old)
        if n != 1:
            sys.exit(f"FAILED: {name} (found {n} times). Nothing written.")
        src = src.replace(old, new)
        print("ok:", name)
    with open(path, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(src)
    print(f"Done: {len(edits)} edits.")


if __name__ == "__main__":
    main()
