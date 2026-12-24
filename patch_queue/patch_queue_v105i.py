#!/usr/bin/env python3
"""v105i: the Preferences pill follows the fingers, and a rubber band where there is no further page.

Run from ~/build/ffmpeg-6.1.1 (needs v105h). Writes nothing if any edit fails.
"""
import sys

PATH = "fftools/ffplay.c"
MARK = "v105i"
edits = []


def patch(name, old, new):
    edits.append((name, old, new))


patch("prototype",
"""static void ui_sw_page(int kind, const SDL_Rect *reg);      /* v105h */
""",
"""static void ui_sw_page(int kind, const SDL_Rect *reg);      /* v105h */
static double ui_sw_pill(int *from);                        /* v105i */
""")

patch("band flag",
"""    int pg;                         /* v105h: 1 = two pages side by side, not a card on top */
""",
"""    int pg;                         /* v105h: 1 = two pages side by side, not a card on top */
    int band;                       /* v105i: 1 = no page that way: stretch and spring back */
""")

patch("how far the pill is",
"""/* v105h: copy the sliding part""",
"""/* v105i: how far a swipe has gone from one category to another (0 to 1), or -1 when it is not doing that */
static double ui_sw_pill(int *from)
{
    *from = ui_sw.cat;
    if (!ui_sw.pg || ui_sw.band || ui_sw.kind != UI_SW_PREFS || ui_sw.phase < UI_SW_DRAG || ui_sw.cat == ui_prefs_cat)
        return -1.0;
    return av_clipd(fabs(ui_sw.dx) / ui_sw.r.w, 0.0, 1.0);
}

/* v105h: copy the sliding part""")

patch("draw the band",
"""    if (!ui_sw.pg || !ui_sw_read(&ui_sw.next))
        return;
""",
"""    if (!ui_sw.pg)
        return;
    if (ui_sw.band) {           /* v105i: the page gives less and less, the strip behind it is plain background */
        double w = ui_sw.reg.w, m = fabs(ui_sw.dx) * w / ui_sw.r.w;
        int off = (int)lround(m * 0.45 * w / (w + 0.45 * m));
        SDL_Rect edge = { ui_sw.dir < 0 ? 0 : ui_sw.reg.w - 1, 0, 1, ui_sw.reg.h };     /* its empty margin */

        a = b = ui_sw.reg;
        a.x += ui_sw.dir < 0 ? off : -off;
        b.w = off;
        if (ui_sw.dir > 0)
            b.x = ui_sw.reg.x + ui_sw.reg.w - off;
        SDL_RenderSetClipRect(renderer, &ui_sw.reg);
        if (off > 0)
            SDL_RenderCopy(renderer, ui_sw.tex, &edge, &b);
        SDL_RenderCopy(renderer, ui_sw.tex, NULL, &a);
        SDL_RenderSetClipRect(renderer, NULL);
        ui_sw.shown = ui_sw.dx;
        return;
    }
    if (!ui_sw_read(&ui_sw.next))
        return;
""")

patch("start a band",
"""    if (!ui_pf_in(card, mx, my) || !ui_sw_can(kind, card, dir))
        return 1;                   /* not over the card, or nowhere to go */
""",
"""    if (!ui_pf_in(card, mx, my))
        return 1;                   /* not over the card */
    {
        int band = !ui_sw_can(kind, card, dir);     /* v105i */

        if (band && (kind == UI_SW_PANEL || (kind == UI_SW_PICKER && (ui_pk_cm_open || ui_pk_loc_on))))
            return 1;               /* nowhere to go, and not a page */
        ui_sw.band = band;
    }
""")

patch("a band goes nowhere",
"""        if (ui_sw.pg || ui_sw_snap()) {     /* v105h */
            ui_sw_go();
""",
"""        if (ui_sw.pg || (!ui_sw.band && ui_sw_snap())) {    /* v105h, v105i */
            if (!ui_sw.band)
                ui_sw_go();
""")

patch("a band always springs back",
"""        go = go && ui_sw.v * sign > -UI_SW_FLICK;       /* v105g */
""",
"""        go = go && ui_sw.v * sign > -UI_SW_FLICK;       /* v105g */
        if (ui_sw.band)
            go = 0, ui_sw.v = 0.0;                      /* v105i */
""")

patch("nothing to put back after a band",
"""        if (ui_sw.tgt == 0.0)
            ui_sw_undo();
""",
"""        if (ui_sw.tgt == 0.0 && !ui_sw.band)
            ui_sw_undo();
""")

patch("free the flag",
"""    ui_sw.pg = 0;
""",
"""    ui_sw.pg = ui_sw.band = 0;
""")

patch("pill follows the fingers",
"""                SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, UI_SEL_A);
                ui_pill(&fill);
""",
"""                {                                       /* v105i: under the fingers during a swipe */
                    int from;
                    double part = ui_sw_pill(&from);
                    SDL_Rect a = part < 0.0 ? to : ui_cat_rect(&p, from);

                    if (part >= 0.0 && a.w) {
                        fill.x = a.x + (int)lround((to.x - a.x) * part);
                        fill.w = a.w + (int)lround((to.w - a.w) * part);
                        gx = fill.x - d.x, gw = fill.w;
                    }
                }
                SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, UI_SEL_A);
                ui_pill(&fill);
""")

patch("bright icon goes with the pill",
"""            on = c == ui_prefs_cat && !ui_ps_q[0];
""",
"""            {                                       /* v105i */
                int from;
                double part = ui_sw_pill(&from);

                on = c == (part >= 0.0 && part < 0.5 ? from : ui_prefs_cat) && !ui_ps_q[0];
            }
""")


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else PATH
    with open(path, encoding="utf-8", errors="surrogateescape") as f:
        src = f.read()
    if MARK in src:
        print("Already applied.")
        return
    if "v105h" not in src:
        sys.exit("v105h is not applied. Nothing written.")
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
