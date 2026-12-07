#!/usr/bin/env python3
# patch_queue_v96c.py - applies on top of v96b.
#   1. Drop screen: shows while a file hovers over the idle window (X11 drag messages read through an SDL event filter).
#   2. PiP stand-in: while a tab's video is in its PiP window, the PiP note takes the video's place in the full window,
#      Stripfilm, the tiles and the menu / Preferences drawing (it no longer shows the real video or a thumbnail).
# Usage: run inside ~/build/ffmpeg-6.1.1  ->  python3 ../patch_queue_v96c.py   (optional: path of ffplay.c)
# Every edit must match exactly once. If any edit fails nothing is written. A second run prints "Already applied".
import sys

PATH = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
edits = []


def edit(name, old, new):
    edits.append((name, old, new))


# ---------------------------------------------------------------- 1. the live picture knows if it holds the note
edit("live note flag",
     "static int ui_live_w = 0, ui_live_h = 0;\n",
     "static int ui_live_w = 0, ui_live_h = 0;\n"
     "static int ui_live_note = 0;            /* v96c: 1 = ui_live_tex holds the PiP note (not a video frame) */\n"
     "static int ui_flow_n;                   /* v96c: (defined further down; the menu drawing above it clears it too) */\n")

edit("prototype standin",
     "static void ui_pip_placeholder(VideoState *is);\n",
     "static void ui_pip_placeholder(VideoState *is);\n"
     "static void ui_pip_standin(VideoState *is);     /* v96c */\n")

edit("grab clears the note flag",
     "    ui_live_ok = 0;\n"
     "    if (!ui_flow_video(is) || !is->vid_texture || rect->w < 16 || rect->h < 16)\n"
     "        return;\n",
     "    ui_live_ok = 0;\n"
     "    ui_live_note = 0;                           /* v96c: the picture is a video frame again */\n"
     "    if (!ui_flow_video(is) || !is->vid_texture || rect->w < 16 || rect->h < 16)\n"
     "        return;\n")

# ---------------------------------------------------------------- 2. the note and the stand-in
edit("placeholder and standin",
     "/* What the main window shows in place of a picture that is in a PiP window */\n"
     "static void ui_pip_placeholder(VideoState *is)\n"
     "{\n"
     "    int w, h;\n"
     "\n"
     "    if (!cur_tab->window)\n"
     "        return;\n"
     "    SDL_GetWindowSize(cur_tab->window, &w, &h);\n"
     "    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);\n"
     "    ui_pip_glyph(w / 2, h / 2 - 40, 2.6, 245, 245, 245, 110);\n"
     "    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);\n"
     "    ui_label_c(w / 2, h / 2 + 6, \"Playing in picture in picture\", 18, 235, 235, 235, 200);\n"
     "    ui_label_c(w / 2, h / 2 + 34, \"Click its PiP icon in the tab to bring it back\", 13, 235, 235, 235, 120);\n"
     "}\n",
     "/* The note itself, drawn into a picture of w x h (the window, or the picture the tiles use) */\n"
     "static void ui_pip_note(int w, int h)\n"
     "{\n"
     "    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);\n"
     "    ui_pip_glyph(w / 2, h / 2 - 40, 2.6, 245, 245, 245, 110);\n"
     "    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);\n"
     "    ui_label_c(w / 2, h / 2 + 6, \"Playing in picture in picture\", 18, 235, 235, 235, 200);\n"
     "    ui_label_c(w / 2, h / 2 + 34, \"Click its PiP icon in the tab to bring it back\", 13, 235, 235, 235, 120);\n"
     "}\n"
     "\n"
     "/* What the main window shows in place of music that is in a PiP window (its tiles are in the PiP) */\n"
     "static void ui_pip_placeholder(VideoState *is)\n"
     "{\n"
     "    int w, h;\n"
     "\n"
     "    if (!cur_tab->window)\n"
     "        return;\n"
     "    SDL_GetWindowSize(cur_tab->window, &w, &h);\n"
     "    ui_pip_note(w, h);\n"
     "}\n"
     "\n"
     "/* v96c: what stands in for a video's picture while the video is in its PiP window. It is the same kind of thing the video is:\n"
     "   a picture in ui_live_tex at the place the video would be drawn (ui_live_rect). The full window draws it there; the\n"
     "   Stripfilm, the tiles and their strip use it as the playing item's tile (ui_live_ok), so every move between the views is\n"
     "   the one the video makes, only with the note inside. The note is drawn once; the texture is redrawn if its size changes. */\n"
     "static void ui_pip_standin(VideoState *is)\n"
     "{\n"
     "    SDL_Rect rect;\n"
     "    SDL_Texture *prev;\n"
     "    AVCodecParameters *cp = is->video_st->codecpar;\n"
     "    int w, h;\n"
     "\n"
     "    ui_live_ok = 0;\n"
     "    calculate_display_rect(&rect, is->xleft, is->ytop, is->width, is->height,\n"
     "                           cp->width > 0 ? cp->width : 16, cp->height > 0 ? cp->height : 9, cp->sample_aspect_ratio);\n"
     "    if (rect.w < 16 || rect.h < 16)\n"
     "        return;\n"
     "    w = FFMIN(rect.w, 1920);\n"
     "    h = (int)((double)w * rect.h / rect.w);\n"
     "    if (!ui_live_tex || ui_live_w != w || ui_live_h != h) {\n"
     "        if (ui_live_tex)\n"
     "            SDL_DestroyTexture(ui_live_tex);\n"
     "        ui_live_tex = ui_make_target(w, h);\n"
     "        ui_live_w = w;\n"
     "        ui_live_h = h;\n"
     "        ui_live_note = 0;\n"
     "        if (ui_live_tex)\n"
     "            SDL_SetTextureBlendMode(ui_live_tex, SDL_BLENDMODE_BLEND);\n"
     "    }\n"
     "    if (!ui_live_tex)\n"
     "        return;\n"
     "    if (!ui_live_note) {\n"
     "        prev = SDL_GetRenderTarget(renderer);\n"
     "        SDL_SetRenderTarget(renderer, ui_live_tex);\n"
     "        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);\n"
     "        SDL_SetRenderDrawColor(renderer, 14, 14, 16, 255);      /* a very dark panel: it is the video's shape on the black window */\n"
     "        SDL_RenderClear(renderer);\n"
     "        ui_pip_note(w, h);\n"
     "        SDL_SetRenderTarget(renderer, prev);\n"
     "        ui_live_note = 1;\n"
     "    }\n"
     "    ui_live_rect = rect;\n"
     "    if (ui_flow_video(is))\n"
     "        ui_live_ok = 1;                         /* the queue views draw it as the tile of the playing item */\n"
     "    else\n"
     "        SDL_RenderCopy(renderer, ui_live_tex, NULL, &rect);     /* the full window: in the video's place */\n"
     "}\n")

# ---------------------------------------------------------------- 3. one picture rule for every drawing path
edit("video_display uses the one rule",
     "            if (ui_pip_music_now(is))\n"
     "                ui_pip_placeholder(is);         /* v95b: the music is in its PiP window */\n"
     "            else if (is->audio_st && is->show_mode != SHOW_MODE_VIDEO)\n"
     "                video_audio_display(is);\n"
     "            else if (is->video_st && cur_tab->pip_win)\n"
     "                ui_pip_placeholder(is);         /* v95: the picture is in its PiP window */\n"
     "            else if (is->video_st)\n"
     "                video_image_display(is);\n",
     "            ui_picture_draw(is);                /* v96c: the same rule as the menu / Preferences drawing */\n")

edit("glass frame uses the one rule",
     "    if (!is)\n"
     "        ui_blobs();\n"
     "    else if (is->audio_st && is->show_mode != SHOW_MODE_VIDEO)\n"
     "        video_audio_display(is);\n"
     "    else if (is->video_st)\n"
     "        video_image_display(is);\n"
     "    if (is)\n"
     "        ui_flow_draw(is);\n",
     "    if (!is)\n"
     "        ui_blobs();\n"
     "    else\n"
     "        ui_picture_draw(is);                    /* v96c: a picture that is in a PiP window stays there (a menu does not bring it back) */\n"
     "    if (is && ui_pip_music_now(is))\n"
     "        ui_flow_n = 0;                          /* v96c: the music tiles are in the PiP window */\n"
     "    else if (is)\n"
     "        ui_flow_draw(is);\n")

# ---------------------------------------------------------------- 4. the drop screen
edit("drag hover hook + picture rule",
     "static void ui_glass_frame(VideoState *is)\n"
     "{\n"
     "    int ww, wh;\n",
     "/* v96c: a drag that is over the window. SDL2 tells us about a drop only when the file is let go (SDL_DROPBEGIN is posted with\n"
     "   the first file), never while it hovers, so the drop screen could not come up. On X11 the file manager talks to our window with\n"
     "   the XDND messages XdndEnter / XdndPosition (it is over us) and XdndLeave / XdndDrop (it left, or let go). SDL can hand those on\n"
     "   as SDL_SYSWMEVENT; an event filter reads them before they are queued, so nothing is left in the queue. libX11 is opened with\n"
     "   dlopen like the other X11 calls, so nothing new is linked. A Wayland session has no such message: there it stays off. */\n"
     "#ifdef SDL_VIDEO_DRIVER_X11\n"
     "static void ui_dnd_x11(const SDL_SysWMmsg *m)\n"
     "{\n"
     "    static void *xlib = NULL;\n"
     "    static unsigned long (*x_atom)(void *, const char *, int) = NULL;\n"
     "    static unsigned long a_enter = 0, a_pos = 0, a_leave = 0, a_drop = 0;\n"
     "    static int tried = 0;\n"
     "    const XClientMessageEvent *c;\n"
     "    unsigned long mt;\n"
     "\n"
     "    if (!m || m->subsystem != SDL_SYSWM_X11 || m->msg.x11.event.type != ClientMessage)\n"
     "        return;\n"
     "    c = &m->msg.x11.event.xclient;\n"
     "    if (!a_enter) {\n"
     "        if (!tried) {                           /* (looked for once) */\n"
     "            tried = 1;\n"
     "            xlib = dlopen(\"libX11.so.6\", RTLD_LAZY);\n"
     "            if (xlib)\n"
     "                *(void **)&x_atom = dlsym(xlib, \"XInternAtom\");\n"
     "        }\n"
     "        if (!x_atom)\n"
     "            return;\n"
     "        a_enter = x_atom(c->display, \"XdndEnter\", 0);\n"
     "        a_pos = x_atom(c->display, \"XdndPosition\", 0);\n"
     "        a_leave = x_atom(c->display, \"XdndLeave\", 0);\n"
     "        a_drop = x_atom(c->display, \"XdndDrop\", 0);\n"
     "    }\n"
     "    mt = c->message_type;\n"
     "    if (mt == a_enter || mt == a_pos) {         /* over the window: the screen comes in (it only shows on the idle window) */\n"
     "        ui_drop_on = 1;\n"
     "        ui_drop_since = av_gettime_relative();\n"
     "    } else if (mt == a_leave || mt == a_drop) { /* gone, or let go (the file comes next) */\n"
     "        ui_drop_on = 0;\n"
     "    }\n"
     "}\n"
     "#endif\n"
     "\n"
     "static int SDLCALL ui_dnd_filter(void *data, SDL_Event *ev)\n"
     "{\n"
     "    (void)data;\n"
     "    if (ev->type != SDL_SYSWMEVENT)\n"
     "        return 1;                               /* every other event goes on as usual */\n"
     "#ifdef SDL_VIDEO_DRIVER_X11\n"
     "    ui_dnd_x11(ev->syswm.msg);\n"
     "#endif\n"
     "    return 0;                                   /* raw window system events are never queued */\n"
     "}\n"
     "\n"
     "/* v96c: what the main window draws as its picture: the same rule for the plain picture and for the menu / Preferences drawing */\n"
     "static void ui_picture_draw(VideoState *is)\n"
     "{\n"
     "    if (ui_pip_music_now(is))\n"
     "        ui_pip_placeholder(is);                 /* v95b: the music is in its PiP window */\n"
     "    else if (is->audio_st && is->show_mode != SHOW_MODE_VIDEO)\n"
     "        video_audio_display(is);\n"
     "    else if (is->video_st && cur_tab->pip_win)\n"
     "        ui_pip_standin(is);                     /* v96c: the video is in its PiP window: the note stands in for it */\n"
     "    else if (is->video_st)\n"
     "        video_image_display(is);\n"
     "}\n"
     "\n"
     "static void ui_glass_frame(VideoState *is)\n"
     "{\n"
     "    int ww, wh;\n")

edit("drop begin does not light the screen",
     "        ui_drop_on = ev->type == SDL_DROPBEGIN && !shown;   /* v96b: the drop screen: only for an idle window */\n",
     "        ui_drop_on = 0;                         /* v96c: SDL posts this with the first file (the drag is over): the screen is lit by the drag hook */\n")

edit("enable the hook",
     "    SDL_EventState(SDL_SYSWMEVENT, SDL_IGNORE);\n",
     "    SDL_EventState(SDL_SYSWMEVENT, SDL_ENABLE);     /* v96c: read by the filter only (the drag over the window), never queued */\n"
     "    SDL_SetEventFilter(ui_dnd_filter, NULL);\n")

# ---------------------------------------------------------------- apply
if all(new in src for _, _, new in edits):
    print("Already applied")
    sys.exit(0)

out = src
bad = 0
for name, old, new in edits:
    n = out.count(old)
    if n == 1:
        out = out.replace(old, new)
        print("ok      %s" % name)
    elif n == 0 and new in out:
        print("ok      %s (already there)" % name)
    else:
        print("FAILED  %s (found %d times)" % (name, n))
        bad += 1
if bad:
    print("%d edit(s) FAILED: nothing was written" % bad)
    sys.exit(1)
open(PATH, "w", encoding="utf-8").write(out)
print("Done: %d edits" % len(edits))
