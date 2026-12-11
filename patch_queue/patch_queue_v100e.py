#!/usr/bin/env python3
# patch_queue_v100e.py: ffplay-custom v100e, on top of v100d. Smoother transitions for the music screen.
#
#   Full screen <> Stripfilm: the music screen is drawn once at full size and that picture is scaled to a fractional rectangle
#   (it was redrawn with a render scale and a whole-pixel viewport, which rounds differently on every frame).
#   Fading that picture no longer dims its soft text first (premultiplied blending).
#   Full screen <> all tiles: the flying cover follows the spring the video views use (it had its own 0.34 s ease).
#
# Usage:  python3 patch_queue_v100e.py [path to ffplay.c]      (default: ~/build/ffmpeg-6.1.1/fftools/ffplay.c)
# A second run changes nothing. A step that cannot be placed prints FAILED, and then nothing is written.
import os
import sys

path = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/build/ffmpeg-6.1.1/fftools/ffplay.c")
src = open(path, encoding="utf-8").read()
applied = already = failed = 0


def edit(label, old, new):
    global src, applied, already, failed
    if new in src:
        already += 1
        print("already " + label)
    elif src.count(old) == 1:
        src = src.replace(old, new)
        applied += 1
        print("ok      " + label)
    else:
        failed += 1
        print("FAILED  %s (found %d times)" % (label, src.count(old)))


def between(a, b):
    i = src.find(a)
    j = src.find(b, i)
    return src[i:j] if i >= 0 and j >= 0 else "\0missing"


SNAP_HEAD = "/* v100c: the music screen as a picture of its own (without the cover), so the large tile can shrink and fade as one piece */\n"
SNAP_END = "/* v100c: drawn over all tiles."
NEW_SNAP_MARK = "/* v100e: the music screen as a picture of its own"

# 1. Take the snapshot function out of its old place (it has to come before ui_ms_view), and put the new one in.
if NEW_SNAP_MARK in src:
    already += 1
    print("already snapshot moved")
else:
    old = between(SNAP_HEAD, SNAP_END)
    anchor = "static void ui_ms_view(VideoState *is)\n{"
    if old == "\0missing" or src.count(anchor) != 1:
        failed += 1
        print("FAILED  snapshot moved")
    else:
        new = old.replace(SNAP_HEAD, NEW_SNAP_MARK + ". cover = draw the cover into it; hx, hy = the pointer in its\n"
                          "   own coordinates (-1 = none). What it holds is premultiplied, so it is blended and faded as such. */\n")
        new = new.replace("static SDL_Texture *ui_ms_snap(VideoState *is)", "static SDL_Texture *ui_ms_snap(VideoState *is, int cover, int mx, int my)")
        new = new.replace("    SDL_SetTextureBlendMode(tex, SDL_BLENDMODE_BLEND);\n",
                          "    if (SDL_SetTextureBlendMode(tex, SDL_ComposeCustomBlendMode(\n"
                          "            SDL_BLENDFACTOR_ONE, SDL_BLENDFACTOR_ONE_MINUS_SRC_ALPHA, SDL_BLENDOPERATION_ADD,\n"
                          "            SDL_BLENDFACTOR_ONE, SDL_BLENDFACTOR_ONE_MINUS_SRC_ALPHA, SDL_BLENDOPERATION_ADD)))\n"
                          "        SDL_SetTextureBlendMode(tex, SDL_BLENDMODE_BLEND);     /* a renderer without custom blending */\n")
        new = new.replace("    ui_hov_x = ui_hov_y = -1;\n", "    ui_hov_x = mx;\n    ui_hov_y = my;\n")
        new = new.replace("    ui_ms_nocov = 1;\n", "    ui_ms_nocov = !cover;\n")
        new = new.replace("    ui_ms_cov = cov;\n    ui_ms_anim = anim;\n",
                          "    if (!cover) {                               /* the morph keeps the cover's place and the volume's state */\n"
                          "        ui_ms_cov = cov;\n        ui_ms_anim = anim;\n    }\n")
        src = src.replace(old, "")
        src = src.replace(anchor, new + anchor)
        applied += 1
        print("ok      snapshot moved")

edit("full <> strip: variables",
     "    float sx, sy;\n    SDL_Rect vp, nv, big;\n\n    ui_ms_pt = now;",
     "    SDL_Rect big;\n    SDL_FRect fb;                               /* v100e */\n    SDL_Texture *snap;\n\n    ui_ms_pt = now;")

a = "    ui_ms_f = 1.0 - 0.32 * ui_ms_p;\n"
b = "    ui_ms_cov = (SDL_Rect){ ui_ms_ox + (int)(ui_ms_cov.x * ui_ms_f)"
edit("full <> strip: one scaled picture",
     between(a, b) if "snap = ui_ms_snap(is, 1," not in src else "\0done",
     r'''    ui_ms_f = 1.0 - 0.32 * ui_ms_p;
    fb.x = (float)(W * (1 - ui_ms_f) / 2);      /* v100e: fractions of a pixel are kept for what is drawn */
    fb.y = (float)(FFMAX(H * 5 / 100, 44) * ui_ms_p);
    fb.w = (float)(W * ui_ms_f);
    fb.h = (float)(H * ui_ms_f);
    ui_ms_ox = (int)fb.x;
    ui_ms_oy = (int)fb.y;
    big = (SDL_Rect){ ui_ms_ox, ui_ms_oy, (int)fb.w, (int)fb.h };
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, (int)(90 * ui_ms_p));
    ui_rr_fill(&big, 18);

    ui_ms_from = NULL;
    snap = ui_ms_snap(is, 1, hx >= 0 ? (int)((hx - fb.x) / ui_ms_f) : -1, hx >= 0 ? (int)((hy - fb.y) / ui_ms_f) : -1);
    if (snap) {
        SDL_SetTextureAlphaMod(snap, 255);
        SDL_SetTextureColorMod(snap, 255, 255, 255);
        SDL_RenderCopyF(renderer, snap, NULL, &fb);
    }
''')

edit("strip <> tiles: fade",
     "    tex = ui_ms_snap(is);                       /* the large tile */\n",
     "    tex = ui_ms_snap(is, 0, -1, -1);            /* the large tile */\n")
edit("strip <> tiles: premultiplied fade",
     "        SDL_SetTextureAlphaMod(tex, al);\n        SDL_RenderCopy(renderer, tex, NULL, &d);\n",
     "        SDL_SetTextureAlphaMod(tex, al);\n        SDL_SetTextureColorMod(tex, al, al, al);    /* v100e: premultiplied */\n        SDL_RenderCopy(renderer, tex, NULL, &d);\n")

edit("the shared spring curve",
     "static void ui_ms_draw(VideoState *is);\n",
     "static void ui_ms_draw(VideoState *is);\n"
     "/* v100e: where a critically damped spring of rate w is, t seconds after it set off from 0 towards 1 */\n"
     "static double ui_spring_u(double t, double w)\n{\n    return 1.0 - (1.0 + w * t) * exp(-w * t);\n}\n")

edit("tiles > full: spring",
     "        if (t0 && now - t0 < 340000) {\n            double t = (now - t0) / 340000.0, u;\n",
     "        if (t0 && now - t0 < 600000) {          /* v100e */\n            double u;\n")
edit("tiles > full: curve",
     "            u = 1 - (1 - t) * (1 - t) * (1 - t);        /* quick off the mark, soft landing */\n",
     "            u = ui_spring_u((now - t0) / 1e6, 13.0);    /* v100e: the video's way back */\n")

edit("full > tiles: duration",
     "    t = (now - ui_ms_go) / 340000.0;\n",
     "    t = (now - ui_ms_go) / 600000.0;            /* v100e */\n")
edit("full > tiles: curve",
     "    u = 1 - (1 - t) * (1 - t) * (1 - t);\n    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);\n    all = ",
     "    u = ui_spring_u(t * 0.6, 11.0);             /* v100e: the video's way in */\n    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);\n    all = ")

print("")
print("%d applied, %d already there, %d FAILED" % (applied, already, failed))
if failed:
    print("Nothing was written: %s is as it was." % path)
    sys.exit(1)
if applied:
    open(path, "w", encoding="utf-8").write(src)
    print("Wrote " + path)
