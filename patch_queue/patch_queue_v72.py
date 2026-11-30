#!/usr/bin/env python3
# patch_queue_v72.py - on top of v71
#  Miniplayer: the music tiles scroll and stay where they are left (the row was put back on the playing item in every picture);
#  the highlight frame is a little brighter and it is on the small tiles too (the one in focus and the one under the mouse).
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


# ---- miniplayer: the row was put back on the playing item in every picture ----
edit("    if (ui_too_small() && (ui_menu_open || ui_prefs_open || ui_q_open || ui_info_open || ui_ctx_open || ui_tvc_open ||\n"
     "                           ui_vflow || ui_tv_audio)) {\n",
     "    if (ui_too_small() && (ui_menu_open || ui_prefs_open || ui_q_open || ui_info_open || ui_ctx_open || ui_tvc_open ||\n"
     "                           (ui_vflow && ui_flow_video(is)) || ui_tv_audio)) {      /* v72: a song's tiles are always on (the row draws them with ui_vflow set): putting them away here put the row back on the playing item in every picture */\n",
     "miniplayer: the row is no longer put back on the playing item in every picture")

# ---- a little brighter frame ----
edit("static void ui_th_draw(VideoState *is, double f, int cx, int ybox)\n{\n",
     "/* v72: the same frame, with a brighter line (not white): the highlight of the Stripfilm strip and of the small tiles */\n"
     "static void ui_thumb_frame_hl(const SDL_Rect *r, int a)\n"
     "{\n"
     "    SDL_Rect o = { r->x - 1, r->y - 1, r->w + 2, r->h + 2 };\n"
     "    SDL_BlendMode bm = SDL_BLENDMODE_BLEND;\n"
     "\n"
     "    a = av_clip(a, 0, 255);\n"
     "    ui_thumb_frame(r, a);\n"
     "    SDL_GetRenderDrawBlendMode(renderer, &bm);\n"
     "    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);\n"
     "    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 95 * a / 255);\n"
     "    SDL_RenderDrawRect(renderer, r);\n"
     "    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 45 * a / 255);\n"
     "    SDL_RenderDrawRect(renderer, &o);\n"
     "    SDL_SetRenderDrawBlendMode(renderer, bm);\n"
     "}\n\n"
     "static void ui_th_draw(VideoState *is, double f, int cx, int ybox)\n{\n",
     "a brighter frame")

edit("            ui_thumb_frame(&rh, (int)(255 * ui_sf_p * av_clipd(1.0 - 2.0 * bm, 0.0, 1.0)));\n",
     "            ui_thumb_frame_hl(&rh, (int)(255 * ui_sf_p * av_clipd(1.0 - 2.0 * bm, 0.0, 1.0)));\n",
     "Stripfilm: the brighter frame")

# ---- the same frame on the small tiles ----
edit("        ui_tv_name(path, name, sizeof(name));\n        if (aud || (R->sec < 0 && ui_tv_aud(item)))\n",
     "        {                                       /* v72: the frame of the Stripfilm highlight on the tile in focus and on the one under the mouse */\n"
     "            double fw = FFMAX((R->sec < 0 || R->sec == ui_tv_act) && d < 0.6 ? 1.0 - d / 0.6 : 0.0, lf);\n"
     "            int fa = (int)(255 * fw * (((vm && R->sec < 0 && play) ? al * ep * ep : al) / 255.0));\n"
     "\n"
     "            if (fa > 4)\n"
     "                ui_thumb_frame_hl(&tile, fa);\n"
     "        }\n"
     "        ui_tv_name(path, name, sizeof(name));\n        if (aud || (R->sec < 0 && ui_tv_aud(item)))\n",
     "the frame on the small tiles")

open(path, "w", encoding="utf-8").write(src)
print("v72: %d edits applied to %s" % (done, path) if done else "v72 is already in %s, nothing changed" % path)
