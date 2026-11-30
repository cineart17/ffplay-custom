#!/usr/bin/env python3
# patch_queue_v73.py - on top of v72
#  Small tiles: the highlight frame is thicker, has the corners of the tiles (the roundness setting) and is only on the tile in
#  focus (not on the one under the mouse). The Stripfilm highlight is as it was.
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


# ---- the frame of the small tiles: thicker, rounded like the tiles, only on the one in focus ----
edit("/* The tile of a file (a picture of its own shape, or the file icon), flat with rounded corners and a soft shadow */\nstatic void ui_tv_tile(",
     "/* v73: a rounded ring that fills the edge of t (rr = the radius of its outer corner, th = its width) */\n"
     "static void ui_tile_ring(const SDL_Rect *t, int rr, int th)\n"
     "{\n"
     "    int row;\n"
     "\n"
     "    rr = av_clip(rr, 0, FFMIN(t->w, t->h) / 2);\n"
     "    for (row = 0; row < t->h; row++) {\n"
     "        double e = FFMIN(row + 0.5, t->h - row - 0.5);\n"
     "        int io = e < rr ? (int)(rr - sqrt((double)rr * rr - (rr - e) * (rr - e)) + 0.5) : 0, ii = th;\n"
     "        SDL_Rect a;\n"
     "\n"
     "        a.y = t->y + row;\n"
     "        a.h = 1;\n"
     "        if (row < th || row >= t->h - th) {\n"
     "            a.x = t->x + io;\n"
     "            a.w = t->w - 2 * io;\n"
     "            if (a.w > 0)\n"
     "                SDL_RenderFillRect(renderer, &a);\n"
     "            continue;\n"
     "        }\n"
     "        if (rr - th > 0 && e - th < rr - th)\n"
     "            ii = th + (int)((rr - th) - sqrt((double)(rr - th) * (rr - th) - ((rr - th) - (e - th)) * ((rr - th) - (e - th))) + 0.5);\n"
     "        if (ii <= io)\n"
     "            ii = io + 1;\n"
     "        a.x = t->x + io;\n"
     "        a.w = ii - io;\n"
     "        if (a.w > 0)\n"
     "            SDL_RenderFillRect(renderer, &a);\n"
     "        a.x = t->x + t->w - ii;\n"
     "        SDL_RenderFillRect(renderer, &a);\n"
     "    }\n"
     "}\n\n"
     "/* v73: the highlight of a small tile: a thick light frame with a dark halo, just outside the tile, with the tile's own corners\n"
     "   (the radius is the one ui_tv_tile gives the picture, so it follows the roundness setting) */\n"
     "static void ui_tile_frame(const SDL_Rect *tile, int a)\n"
     "{\n"
     "    int rr = (int)(av_clip(FFMIN(tile->w, tile->h) / 11, 0, FFMIN(tile->w, tile->h) / 2) * ui_round_k() + 0.5);\n"
     "    int th = av_clip(FFMIN(tile->w, tile->h) / 80, 3, 5), g = 2, hl = 3;\n"
     "    SDL_Rect o = { tile->x - g - th, tile->y - g - th, tile->w + 2 * (g + th), tile->h + 2 * (g + th) };\n"
     "    SDL_Rect h = { o.x - hl, o.y - hl, o.w + 2 * hl, o.h + 2 * hl };\n"
     "    SDL_BlendMode bm = SDL_BLENDMODE_BLEND;\n"
     "\n"
     "    a = av_clip(a, 0, 255);\n"
     "    SDL_GetRenderDrawBlendMode(renderer, &bm);\n"
     "    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);\n"
     "    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 90 * a / 255);\n"
     "    ui_tile_ring(&h, rr + g + th + hl, hl);\n"
     "    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 150 * a / 255);\n"
     "    ui_tile_ring(&o, rr + g + th, th);\n"
     "    SDL_SetRenderDrawBlendMode(renderer, bm);\n"
     "}\n\n"
     "/* The tile of a file (a picture of its own shape, or the file icon), flat with rounded corners and a soft shadow */\nstatic void ui_tv_tile(",
     "a rounded ring and the frame of a small tile")

edit("        {                                       /* v72: the frame of the Stripfilm highlight on the tile in focus and on the one under the mouse */\n"
     "            double fw = FFMAX((R->sec < 0 || R->sec == ui_tv_act) && d < 0.6 ? 1.0 - d / 0.6 : 0.0, lf);\n"
     "            int fa = (int)(255 * fw * (((vm && R->sec < 0 && play) ? al * ep * ep : al) / 255.0));\n"
     "\n"
     "            if (fa > 4)\n"
     "                ui_thumb_frame_hl(&tile, fa);\n"
     "        }\n",
     "        {                                       /* v73: the frame on the tile in focus only (not on the one under the mouse), thick, with the tile's own corners */\n"
     "            double fw = (R->sec < 0 || R->sec == ui_tv_act) && d < 0.6 ? 1.0 - d / 0.6 : 0.0;\n"
     "            int fa = (int)(255 * fw * (((vm && R->sec < 0 && play) ? al * ep * ep : al) / 255.0));\n"
     "\n"
     "            if (fa > 4)\n"
     "                ui_tile_frame(&tile, fa);\n"
     "        }\n",
     "small tiles: the new frame, no frame under the mouse")

open(path, "w", encoding="utf-8").write(src)
print("v73: %d edits applied to %s" % (done, path) if done else "v73 is already in %s, nothing changed" % path)
