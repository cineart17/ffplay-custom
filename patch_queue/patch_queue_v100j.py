#!/usr/bin/env python3
# v100j: a song in PiP: the music screen stays, its artwork place holds the PiP note tile; leaving PiP, the artwork grows out of it
import sys

F = "fftools/ffplay.c"
src = open(F, encoding="utf-8").read()
if "ui_pip_ms_ok" in src:
    sys.exit("Already applied")
if "v100i" not in src:
    sys.exit("v100i is not in this file: apply patch_queue_v100i.py first")

def patch(name, old, new, count=1):
    global src
    n = src.count(old)
    if n != count:
        sys.exit(f"FAIL {name}: found {n}, wanted {count} (nothing written)")
    src = src.replace(old, new)
    print("ok:", name)

patch("decl", "static int  ui_pip_music_now(VideoState *is);   /* v95b */",
      "static int  ui_pip_music_now(VideoState *is);   /* v95b */\nstatic int  ui_pip_ms_ok(VideoState *is);       /* v100j */")
patch("ms_ok fn", "static void ui_pip_standin(VideoState *is)\n{", '''static int ui_pip_ms_ok(VideoState *is)         /* v100j: the song is in its PiP window and the main window has room for the music screen */
{
    return ui_pip_music_now(is) && !ui_pip && is->width >= 560 && is->height >= 360;
}

static void ui_pip_standin(VideoState *is)
{''')
patch("picture", "        if (!(ui_tv_on(is) && ui_sfm_fits(is)))     /* v100i: with the Stripfilm open its big tile shows the music screen, as for a song in the window */",
      "        if (!ui_pip_ms_ok(is))                  /* v100j: the music screen is drawn instead (its artwork place holds the note) */")
patch("flow sites", "ui_pip_music_now(is) && !ui_tv_on(is))", "ui_pip_music_now(is) && !ui_tv_on(is) && !ui_pip_ms_ok(is))", 2)
patch("state", "static void ui_ms_draw(VideoState *is)\n{", "static int ui_ms_was_pip;                       /* v100j */\nstatic int64_t ui_ms_grow_t;                    /* when the song left its PiP window: the artwork grows out of the note tile */\n\nstatic void ui_ms_draw(VideoState *is)\n{")
patch("artwork", r'''        if (ui_ms_layer) {                      /* v100f: in the view the artwork is drawn on its own */
            ;
        } else if (cov && cw > 0 && ch > 0) {
            ui_flow_quad_round(cov, &r, 255, 255, 0.0, rad);
        } else {
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 28);
            ui_rr_fill(&r, rad);
            r.x += r.w * 3 / 8; r.y += r.h * 3 / 8; r.w /= 4; r.h /= 4;
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 45);
            ui_rr_fill(&r, r.w / 2);
        }''', r'''        if (ui_pip_music_now(is) != ui_ms_was_pip) {
            if (ui_ms_was_pip)
                ui_ms_grow_t = now;             /* v100j: back from PiP */
            ui_ms_was_pip = ui_pip_music_now(is);
        }
        if (ui_ms_layer) {                      /* v100f: in the view the artwork is drawn on its own */
            ;
        } else {
            double g = ui_pip_music_now(is) ? 0.0 : av_clipd((now - ui_ms_grow_t) / 300000.0, 0.0, 1.0);
            double ge = 1.0 - (1.0 - g) * (1.0 - g) * (1.0 - g), sc = 0.6 + 0.4 * ge;

            if (g < 1.0) {                      /* v100j: the note tile of the PiP window, fading as the artwork grows */
                int pa = (int)(255 * (1.0 - ge)), tpx = av_clip(side / 22, 13, 24), mx = r.x + r.w / 2, my = r.y + r.h / 2;
                char l1[64] = "Playing in picture-in-picture", l2[96] = "Click the picture-in-picture icon on the tab to return";

                SDL_SetRenderDrawColor(renderer, 14, 14, 16, pa);
                ui_rr_fill(&r, rad);
                ui_pip_glyph(mx, my - side / 12.0, FFMAX(side / 120.0, 1.5), 245, 245, 245, pa * 110 / 255);
                ui_fit_text(l1, tpx, side - 24);
                ui_fit_text(l2, tpx * 2 / 3, side - 24);
                ui_label_c(mx, my + side / 14, l1, tpx, 235, 235, 235, pa * 200 / 255);
                ui_label_c(mx, my + side / 14 + tpx + 8, l2, tpx * 2 / 3, 235, 235, 235, pa * 120 / 255);
            }
            if (g > 0.0) {                      /* the artwork, growing to its place */
                SDL_Rect c2 = { r.x + (int)(r.w * (1.0 - sc) / 2), r.y + (int)(r.h * (1.0 - sc) / 2), (int)(r.w * sc), (int)(r.h * sc) };

                if (cov && cw > 0 && ch > 0) {
                    ui_flow_quad_round(cov, &c2, (int)(255 * ge), 255, 0.0, rad);
                } else {
                    SDL_SetRenderDrawColor(renderer, 255, 255, 255, (int)(28 * ge));
                    ui_rr_fill(&c2, rad);
                    c2.x += c2.w * 3 / 8; c2.y += c2.h * 3 / 8; c2.w /= 4; c2.h /= 4;
                    SDL_SetRenderDrawColor(renderer, 255, 255, 255, (int)(45 * ge));
                    ui_rr_fill(&c2, c2.w / 2);
                }
                if (g < 1.0)
                    ui_vi_until = now + 120000; /* keep drawing while it grows */
            }
        }''')
open(F, "w", encoding="utf-8").write(src)
print("Done: v100j")
