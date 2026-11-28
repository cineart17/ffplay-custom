#!/usr/bin/env python3
# patch_queue_v70.py - on top of v69
#  Music tiles: no room for the disc on a tile that does not play (the room opens smoothly when the playing item is in focus, and
#  the tiles to the right glide); miniplayer: a sideways drag or swipe scrolls the row and it stays where it is left.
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


# ---- the disc: room for it only where it is shown ----
edit("static int ui_flow_vmode = 0;           /* 1 while the queue view is drawn over a video: own-shape tiles, no disc */\n",
     "static int ui_flow_vmode = 0;           /* 1 while the queue view is drawn over a video: own-shape tiles, no disc */\n"
     "static double ui_flow_gap = 1.0;        /* v70: 0 to 1: how much room the row leaves for the disc (only where the playing item is in focus) */\n",
     "state of the room for the disc")

edit("(d > 0 && !ui_flow_vmode ? B * 0.40 * FFMIN(d, 1.0) : 0.0);",
     "(d > 0 && !ui_flow_vmode ? B * 0.40 * FFMIN(d, 1.0) * ui_flow_gap : 0.0);",
     "room for the disc follows its state")

edit("    if (!is->paused)\n        ui_flow_ang = fmod(ui_flow_ang + dt * 0.9, 6.28318531);        /* about one turn every 7 seconds */\n",
     "    if (!is->paused)\n        ui_flow_ang = fmod(ui_flow_ang + dt * 0.9, 6.28318531);        /* about one turn every 7 seconds */\n"
     "    {                                           /* v70: the room for the disc opens when the playing item is in focus, and closes when the row moves to another one: the tiles to the right glide */\n"
     "        double want = (!ui_flow_vmode && q_pos >= 0 && fabs(ui_flow_pos - q_pos) < 0.5) ? 1.0 : 0.0;\n"
     "\n"
     "        ui_flow_gap += (want - ui_flow_gap) * (1.0 - exp(-dt * 6.0));\n"
     "        if (fabs(want - ui_flow_gap) < 0.004)\n"
     "            ui_flow_gap = want;\n"
     "        else\n"
     "            ui_flow_moving = 1;\n"
     "    }\n",
     "room for the disc opens and closes smoothly")

edit("                    if (dcl.w > 0) {\n                        SDL_Color dcol;\n",
     "                    if (dcl.w > 0 && ui_flow_gap > 0.02) {\n                        SDL_Color dcol;\n",
     "the disc shows only with its room")

edit("ui_flow_disc(tile.x + s, cy, s * 0.42, ui_flow_ang, al, dpic, dcol);",
     "ui_flow_disc(tile.x + s, cy, s * 0.42, ui_flow_ang, (int)(al * ui_flow_gap), dpic, dcol);",
     "the disc fades in with its room")

# ---- the miniplayer: the tiles scroll by hand and stay where they are left ----
edit("static int ui_flow_free_on = 0, ui_flow_free_q = -1;\nstatic int64_t ui_flow_free_t = 0;\n",
     "static int ui_flow_free_on = 0, ui_flow_free_q = -1;\nstatic int64_t ui_flow_free_t = 0;\n"
     "static int ui_flow_sd = 0;              /* v70: miniplayer: a finger or the mouse is dragging the row sideways */\n"
     "static double ui_flow_sd_x = 0.0, ui_flow_sd_f = 0.0, ui_flow_B = 0.0;\n",
     "state of the drag scroll")

edit("    if (ui_flow_free_on && now - ui_flow_free_t > 160000) {",
     "    if (ui_flow_free_on && !ui_flow_sd && now - ui_flow_free_t > 160000) {",
     "the row does not settle while it is held")

edit("    if (ui_flow_dragging && ui_flow_press >= 0 && ui_flow_press < q_count) {\n        int best = -1, bd = 1 << 30, k, mid, before, p;\n",
     "    ui_flow_B = B;\n"
     "    if (ui_flow_dragging && ui_flow_press >= 0 && ui_flow_press < q_count) {\n        int best = -1, bd = 1 << 30, k, mid, before, p;\n",
     "the size of a tile is known to the drag")

edit("    if (!ui_flow_dragging && (FFABS(x - ui_flow_px) >= 8 || FFABS(y - ui_flow_py) >= 8)) {\n",
     "    if (ui_pip && !ui_flow_dragging && !ui_flow_sd && FFABS(x - ui_flow_px) >= 8 && FFABS(x - ui_flow_px) > FFABS(y - ui_flow_py)) {\n"
     "        ui_flow_sd = 1;                         /* v70: miniplayer: a sideways drag scrolls the row (a drag up or down still picks the tile up) */\n"
     "        ui_flow_sd_x = x;\n"
     "        ui_flow_sd_f = ui_flow_pos;\n"
     "        ui_flow_free = ui_flow_pos;\n"
     "        ui_flow_free_on = 1;\n"
     "        ui_flow_free_q = q_pos;\n"
     "        SDL_CaptureMouse(SDL_TRUE);\n"
     "    }\n"
     "    if (ui_flow_sd) {\n"
     "        double pitch = FFMAX(ui_flow_B * 0.86, 30.0);\n"
     "\n"
     "        ui_flow_free = av_clipd(ui_flow_sd_f - (x - ui_flow_sd_x) / pitch, 0.0, FFMAX(q_count - 1, 0));\n"
     "        ui_flow_free_t = av_gettime_relative();\n"
     "        ui_flow_free_q = q_pos;\n"
     "        ui_flow_target = av_clip((int)floor(ui_flow_free + 0.5), 0, FFMAX(q_count - 1, 0));\n"
     "        ui_flow_touch = ui_flow_free_t;\n"
     "        ui_flow_mx = x;\n"
     "        ui_flow_my = y;\n"
     "        is->force_refresh = 1;\n"
     "        return 1;\n"
     "    }\n"
     "    if (!ui_flow_dragging && (FFABS(x - ui_flow_px) >= 8 || FFABS(y - ui_flow_py) >= 8)) {\n",
     "miniplayer: a sideways drag scrolls the row")

edit("    ui_flow_press = -1;\n    if (ui_flow_dragging) {\n        ui_flow_dragging = 0;\n        SDL_CaptureMouse(SDL_FALSE);\n",
     "    ui_flow_press = -1;\n"
     "    if (ui_flow_sd) {                           /* v70: the hand is off: the row settles on the nearest item and stays there (no tap, no spring back) */\n"
     "        ui_flow_sd = 0;\n"
     "        SDL_CaptureMouse(SDL_FALSE);\n"
     "        ui_flow_free_t = av_gettime_relative();\n"
     "        ui_flow_touch = ui_flow_free_t;\n"
     "        is->force_refresh = 1;\n"
     "        return 1;\n"
     "    }\n"
     "    if (ui_flow_dragging) {\n        ui_flow_dragging = 0;\n        SDL_CaptureMouse(SDL_FALSE);\n",
     "miniplayer: letting go keeps the row where it is")

edit("        if (ev->button.button == SDL_BUTTON_LEFT && !ui_bar_y(is, ev->button.y) && ui_flow_snap_back(is))\n",
     "        if (ev->button.button == SDL_BUTTON_LEFT && !ui_pip && !ui_bar_y(is, ev->button.y) && ui_flow_snap_back(is))\n",
     "miniplayer: a touch beside the tiles does not send the row back")

open(path, "w", encoding="utf-8").write(src)
print("v70: %d edits applied to %s" % (done, path) if done else "v70 is already in %s, nothing changed" % path)
