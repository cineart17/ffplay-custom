#!/usr/bin/env python3
# patch_queue_v69.py - on top of v68
#  Stripfilm view: the highlight is the frame of the seek bar's preview pictures and it moves along the tiles; the strip scrolls
#  only when the highlight nears an edge, and picks up speed; no ghosts of the tiles in the band behind the strip.
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(path, encoding="utf-8").read()
done = 0


def edit(old, new, what):
    global src, done
    if new in src:
        print("already: " + what)
        return
    n = src.count(old)
    if n != 1:
        print("FAILED: %s (found %d times)" % (what, n))
        sys.exit(1)
    src = src.replace(old, new)
    done += 1
    print("ok: " + what)


# ---- the highlight: the frame of the seek bar's preview pictures, shared ----
edit("static void ui_th_draw(VideoState *is, double f, int cx, int ybox)\n{\n",
     "/* v69: the frame of a preview picture of the seek bar: a dark halo and a fine light line. The Stripfilm view's highlight is this very frame. */\n"
     "static void ui_thumb_frame(const SDL_Rect *r, int a)\n"
     "{\n"
     "    SDL_Rect s;\n"
     "    SDL_BlendMode bm = SDL_BLENDMODE_BLEND;\n"
     "\n"
     "    a = av_clip(a, 0, 255);\n"
     "    SDL_GetRenderDrawBlendMode(renderer, &bm);\n"
     "    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);\n"
     "    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 90 * a / 255);\n"
     "    s.x = r->x - 3;\n    s.y = r->y - 3;\n    s.w = r->w + 6;\n    s.h = 3;\n"
     "    SDL_RenderFillRect(renderer, &s);                   /* above */\n"
     "    s.y = r->y + r->h;\n"
     "    SDL_RenderFillRect(renderer, &s);                   /* below */\n"
     "    s.y = r->y;\n    s.w = 3;\n    s.h = r->h;\n"
     "    SDL_RenderFillRect(renderer, &s);                   /* left */\n"
     "    s.x = r->x + r->w;\n"
     "    SDL_RenderFillRect(renderer, &s);                   /* right */\n"
     "    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 60 * a / 255);\n"
     "    SDL_RenderDrawRect(renderer, r);\n"
     "    SDL_SetRenderDrawBlendMode(renderer, bm);\n"
     "}\n\n"
     "static void ui_th_draw(VideoState *is, double f, int cx, int ybox)\n{\n",
     "the frame of the seek bar's previews as a function")

edit("    SDL_Rect r, sh;\n    UiThumb *t;\n    double sc;\n",
     "    SDL_Rect r;\n    UiThumb *t;\n    double sc;\n",
     "preview draw: no own shadow rectangle")

edit("    sh.x = r.x - 3;\n    sh.y = r.y - 3;\n    sh.w = r.w + 6;\n    sh.h = r.h + 6;\n"
     "    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 90);\n    SDL_RenderFillRect(renderer, &sh);\n"
     "    SDL_RenderCopy(renderer, t->tex, NULL, &r);\n"
     "    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 60);\n    SDL_RenderDrawRect(renderer, &r);\n}\n",
     "    SDL_RenderCopy(renderer, t->tex, NULL, &r);\n"
     "    ui_thumb_frame(&r, 255);                    /* v69: the same frame is the Stripfilm highlight */\n}\n",
     "preview draw uses the shared frame")

# ---- the selection and the strip are two things ----
edit("static double ui_sf_pos = 0.0, ui_sf_target = 0.0;      /* the strip: the queue number in the middle (the video that plays does not change) */\n",
     "static double ui_sf_pos = 0.0, ui_sf_target = 0.0;      /* the strip: the queue number in the middle (the video that plays does not change) */\n"
     "static double ui_sf_sel = 0.0, ui_sf_vel = 0.0;         /* v69: the highlight (it glides from tile to tile) and the speed of the strip (it picks up speed) */\n",
     "selection and speed of the strip")

edit("    ui_sf_pos = ui_sf_target = ui_tv_focus;     /* v57 */\n",
     "    ui_sf_pos = ui_sf_target = ui_sf_sel = ui_tv_focus;     /* v57 (v69: and the highlight) */\n    ui_sf_vel = 0.0;\n",
     "the view opens with the highlight on the item in focus")

edit("    ui_sf_target = av_clipd(ui_sf_target, cmin, cmax);\n"
     "    if (ui_sf_touch && now - ui_sf_touch > 180000) {    /* the hand has left: the strip settles on a whole tile */\n"
     "        ui_sf_target = av_clipd(floor(ui_sf_target + 0.5), cmin, cmax);\n"
     "        ui_sf_touch = 0;\n"
     "    }\n"
     "    ui_sf_pos += (ui_sf_target - ui_sf_pos) * (1.0 - exp(-dt * 9.0));\n"
     "    if (fabs(ui_sf_target - ui_sf_pos) < 0.003)\n"
     "        ui_sf_pos = ui_sf_target;\n"
     "    else\n"
     "        ui_tv_moving = 1;\n"
     "    if (ui_sf_touch)\n"
     "        ui_tv_moving = 1;\n",
     "    ui_sf_target = av_clipd(ui_sf_target, 0.0, FFMAX(q_count - 1, 0));      /* v69: the highlight can go to any tile */\n"
     "    if (ui_sf_touch && now - ui_sf_touch > 180000) {    /* the hand has left: the highlight settles on a whole tile */\n"
     "        ui_sf_target = av_clipd(floor(ui_sf_target + 0.5), 0.0, FFMAX(q_count - 1, 0));\n"
     "        ui_sf_touch = 0;\n"
     "    }\n"
     "    {                                           /* v69: the highlight glides along the tiles; the strip stays still until it nears an edge, then scrolls with a push that picks up speed */\n"
     "        double m = FFMAX(half - 1.2, 0.0), goal, hh = FFMIN(dt, 0.05) / 4.0;\n"
     "        int st;\n"
     "\n"
     "        ui_sf_sel += (ui_sf_target - ui_sf_sel) * (1.0 - exp(-dt * 16.0));\n"
     "        if (fabs(ui_sf_target - ui_sf_sel) < 0.003)\n"
     "            ui_sf_sel = ui_sf_target;\n"
     "        else\n"
     "            ui_tv_moving = 1;\n"
     "        goal = av_clipd(av_clipd(ui_sf_pos, ui_sf_sel - m, ui_sf_sel + m), cmin, cmax);\n"
     "        for (st = 0; st < 4; st++) {\n"
     "            ui_sf_vel += (150.0 * (goal - ui_sf_pos) - 22.0 * ui_sf_vel) * hh;\n"
     "            ui_sf_pos += ui_sf_vel * hh;\n"
     "        }\n"
     "        if (fabs(goal - ui_sf_pos) < 0.003 && fabs(ui_sf_vel) < 0.02) {\n"
     "            ui_sf_pos = goal;\n"
     "            ui_sf_vel = 0.0;\n"
     "        } else {\n"
     "            ui_tv_moving = 1;\n"
     "        }\n"
     "    }\n"
     "    if (ui_sf_touch)\n"
     "        ui_tv_moving = 1;\n",
     "Stripfilm: the highlight moves, the strip scrolls with acceleration")

edit("    SDL_Rect bt, r, band;\n    char name[320];\n\n    th = H < 460",
     "    SDL_Rect bt, r, band, sfr[96];\n    int sfi[96], sfn = 0;\n    char name[320];\n\n    th = H < 460",
     "Stripfilm: rectangles of the tiles drawn")

edit("    ui_glass_bar(&band);\n    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);\n\n    /* the strip: no titles",
     "    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);      /* v69: a flat dark band: the frosted glass was cut from the last picture, which had the strip in it, so every tile left its ghost behind it */\n"
     "    SDL_SetRenderDrawColor(renderer, 8, 10, 14, (int)(av_clip(165 + cfg_tint, 0, 235) * fa));\n"
     "    SDL_RenderFillRect(renderer, &band);\n"
     "    SDL_SetRenderDrawColor(renderer, 255, 255, 255, (int)(26 * fa));\n"
     "    SDL_RenderDrawLine(renderer, 0, band.y, W - 1, band.y);\n\n    /* the strip: no titles",
     "Stripfilm: no ghosts of the tiles in the band")

edit("            double x, tcx, tcy, tbw, tbh, goal, lf, sl = 1.0;\n            SDL_Rect slot;\n",
     "            double x, tcx, tcy, tbw, tbh, goal, lf, selw, sl = 1.0;\n            SDL_Rect slot;\n",
     "Stripfilm: how near the highlight is")

edit("            al = (int)((play ? 255 : 225) * ui_sf_p);\n"
     "            al += (int)((255 * ui_sf_p - al) * lf);\n"
     "            md = play ? 255 : 200 + (int)(55 * lf);\n",
     "            selw = av_clipd(1.0 - fabs(i - ui_sf_sel), 0.0, 1.0);        /* v69: the tile the highlight is on is the bright one */\n"
     "            al = (int)((205 + 50 * selw) * ui_sf_p);\n"
     "            al += (int)((255 * ui_sf_p - al) * lf);\n"
     "            md = 175 + (int)(80 * FFMAX(selw, lf));\n",
     "Stripfilm: the selected tile is the bright one")

edit("            if (play) {                                 /* the mark of the video that plays: a white ring */\n"
     "                SDL_Rect rg = { r.x - 4, r.y - 4, r.w + 8, r.h + 8 };\n"
     "\n"
     "                SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);\n"
     "                SDL_SetRenderDrawColor(renderer, 255, 255, 255, (int)(235 * ui_sf_p * sl));\n"
     "                ui_sf_ring(&rg, 0, 3);\n"
     "            }\n",
     "            if (sfn < 96) {\n"
     "                sfr[sfn] = r;\n"
     "                sfi[sfn] = i;\n"
     "                sfn++;\n"
     "            }\n"
     "            if (play) {                                 /* v69: the mark of the video that plays: a short bar under its tile (the frame is the highlight now) */\n"
     "                SDL_Rect mk = { r.x + r.w / 2 - r.w / 6, r.y + r.h + 4, r.w / 3, 3 };\n"
     "                int mr, mg, mb;\n"
     "\n"
     "                ui_tv_theme(&mr, &mg, &mb);\n"
     "                SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);\n"
     "                SDL_SetRenderDrawColor(renderer, mr, mg, mb, (int)(235 * ui_sf_p * sl));\n"
     "                SDL_RenderFillRect(renderer, &mk);\n"
     "            }\n",
     "Stripfilm: no white ring, a mark under the playing tile")

edit("        }\n    }\n}\n\n/* v60: the large tile of the Stripfilm view: the video that plays.",
     "        }\n    }\n"
     "    if (sfn > 0 && ui_sf_p > 0.02 && bm < 0.5) {        /* v69: the highlight: the frame of the seek bar's previews, on the tile of the selection, gliding between tiles */\n"
     "        int i0 = av_clip((int)floor(ui_sf_sel), 0, q_count - 1), i1 = FFMIN(i0 + 1, q_count - 1), a = -1, b = -1, k;\n"
     "        double f = av_clipd(ui_sf_sel - i0, 0.0, 1.0);\n"
     "        SDL_Rect rh;\n"
     "\n"
     "        for (k = 0; k < sfn; k++) {\n"
     "            if (sfi[k] == i0)\n"
     "                a = k;\n"
     "            if (sfi[k] == i1)\n"
     "                b = k;\n"
     "        }\n"
     "        if (a < 0)\n"
     "            a = b;\n"
     "        if (b < 0)\n"
     "            b = a;\n"
     "        if (a >= 0) {\n"
     "            rh.x = sfr[a].x + (int)((sfr[b].x - sfr[a].x) * f + 0.5);\n"
     "            rh.y = sfr[a].y + (int)((sfr[b].y - sfr[a].y) * f + 0.5);\n"
     "            rh.w = sfr[a].w + (int)((sfr[b].w - sfr[a].w) * f + 0.5);\n"
     "            rh.h = sfr[a].h + (int)((sfr[b].h - sfr[a].h) * f + 0.5);\n"
     "            ui_thumb_frame(&rh, (int)(255 * ui_sf_p * av_clipd(1.0 - 2.0 * bm, 0.0, 1.0)));\n"
     "        }\n"
     "    }\n"
     "}\n\n/* v60: the large tile of the Stripfilm view: the video that plays.",
     "Stripfilm: the highlight")

edit("static void ui_sf_ring(const SDL_Rect *t, int rr, int th)\n",
     "static av_unused void ui_sf_ring(const SDL_Rect *t, int rr, int th)\n",
     "the old ring function is kept, unused")

open(path, "w", encoding="utf-8").write(src)
print("v69: %d edits applied to %s" % (done, path) if done else "v69 is already in %s, nothing changed" % path)
