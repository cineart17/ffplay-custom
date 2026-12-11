#!/usr/bin/env python3
# v100l: a song in PiP: the PiP note card also sits in the artwork of the Stripfilm's large tile (as on the music screen); leaving PiP, the artwork grows out of it there too
import sys

F = "fftools/ffplay.c"
src = open(F, encoding="utf-8").read()
if "ui_ms_pip_card" in src:
    sys.exit("Already applied")
if "ui_pip_ms_ok" not in src:
    sys.exit("v100j is not in this file: apply patch_queue_v100j.py first")

def patch(name, old, new, count=1):
    global src
    n = src.count(old)
    if n != count:
        sys.exit(f"FAIL {name}: found {n}, wanted {count} (nothing written)")
    src = src.replace(old, new)
    print("ok:", name)

# 1. the card as a function of its own, so the music screen and the Stripfilm's large tile draw the same one
patch("card fn", "static void ui_ms_draw(VideoState *is)\n{", r'''/* v100l: the note card of a song that is in its PiP window, drawn in the artwork's place (r = the artwork, rad = its corner radius,
   pa = opacity). The music screen and the Stripfilm's large tile both use it. */
static void ui_ms_pip_card(const SDL_Rect *r, int rad, int pa)
{
    int side = r->w, tpx = av_clip(side / 22, 13, 24), mx = r->x + r->w / 2, my = r->y + r->h / 2;
    char l1[64] = "Playing in picture-in-picture", l2[96] = "Click the picture-in-picture icon on the tab to return";

    SDL_SetRenderDrawColor(renderer, 14, 14, 16, pa);
    ui_rr_fill(r, rad);
    ui_pip_glyph(mx, my - side / 12.0, FFMAX(side / 120.0, 1.5), 245, 245, 245, pa * 110 / 255);
    ui_fit_text(l1, tpx, side - 24);
    ui_fit_text(l2, tpx * 2 / 3, side - 24);
    ui_label_c(mx, my + side / 14, l1, tpx, 235, 235, 235, pa * 200 / 255);
    ui_label_c(mx, my + side / 14 + tpx + 8, l2, tpx * 2 / 3, 235, 235, 235, pa * 120 / 255);
}

static void ui_ms_draw(VideoState *is)
{''')

# 2. the music screen draws it through that function now (the same picture as before)
patch("music screen", r'''            if (g < 1.0) {                      /* v100j: the note tile of the PiP window, fading as the artwork grows */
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
''', r'''            if (g < 1.0)                        /* v100j: the note tile of the PiP window, fading as the artwork grows */
                ui_ms_pip_card(&r, rad, (int)(255 * (1.0 - ge)));
''')

# 3. the Stripfilm's large tile: the artwork is drawn here (the music screen under it has none), so the card goes here too
patch("large tile", r'''    cov = ui_cov_get(path, &cw, &ch);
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
''', r'''    cov = ui_cov_get(path, &cw, &ch);
    {
        /* v100l: as on the music screen: a song in PiP shows its note card here; leaving PiP, the artwork grows out of it */
        double g = ui_pip_music_now(is) ? 0.0 : av_clipd((now - ui_ms_grow_t) / 300000.0, 0.0, 1.0);
        double ge = 1.0 - (1.0 - g) * (1.0 - g) * (1.0 - g), sc = 0.6 + 0.4 * ge;

        if (g < 1.0)
            ui_ms_pip_card(&box, rad, (int)(al * (1.0 - ge)));
        if (g > 0.0) {                          /* the artwork (the whole of it, as before, when the song is not in PiP) */
            SDL_Rect ab = { box.x + (int)(box.w * (1.0 - sc) / 2), box.y + (int)(box.h * (1.0 - sc) / 2), (int)(box.w * sc), (int)(box.h * sc) };
            int aa = (int)(al * ge);

            if (g < 1.0)
                ui_vi_until = now + 120000;     /* keep drawing while it grows */
            if (cov && cw > 0 && ch > 0) {
                ui_flow_quad_round(cov, &ab, aa, 255, 0.0, rad);
            } else {                            /* no artwork: a solid card, so nothing shows through it */
                SDL_Rect dot = { ab.x + ab.w * 3 / 8, ab.y + ab.h * 3 / 8, ab.w / 4, ab.h / 4 };

                SDL_SetRenderDrawColor(renderer, 40, 36, 31, (int)(aa * ui_sf_smooth(ep / 0.3)));
                ui_rr_fill(&ab, rad);
                SDL_SetRenderDrawColor(renderer, 255, 255, 255, 28 * aa / 255);
                ui_rr_fill(&ab, rad);
                SDL_SetRenderDrawColor(renderer, 255, 255, 255, 45 * aa / 255);
                ui_rr_fill(&dot, dot.w / 2);
            }
        }
    }
''')

open(F, "w", encoding="utf-8").write(src)
print("Done: v100l")
