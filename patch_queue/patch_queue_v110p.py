#!/usr/bin/env python3
# v110p: crossfade in PiP, One instance mode, search/park fixes, no black frame after a view closes.
# Run inside ~/build/ffmpeg-6.1.1. All edits must match, or nothing is written.
import sys

P = "fftools/ffplay.c"
src = open(P, encoding="utf-8").read()
if "v110p" in src:
    print("v110p is already applied: nothing changed")
    sys.exit(0)

todo = []
def edit(name, old, new):
    todo.append((name, old, new))

# ---- 1. video crossfade in the picture in picture window ----
edit("pip: a texture for the next video",
"""    UiPipTx tx[UI_PIP_TX];
    int tx_next;
} UiPipSt;""",
"""    UiPipTx tx[UI_PIP_TX];
    int tx_next;
    SDL_Texture *xf_tex;                /* v110p: the next video during a crossfade */
} UiPipSt;""")

edit("pip: free that texture",
"""        SDL_DestroyTexture(t->pipx.th_tex);
    memset(&t->pipx, 0, sizeof(t->pipx));""",
"""        SDL_DestroyTexture(t->pipx.th_tex);
    if (t->pipx.xf_tex)                         /* v110p */
        SDL_DestroyTexture(t->pipx.xf_tex);
    memset(&t->pipx, 0, sizeof(t->pipx));""")

edit("pip: variables for the next video",
"""    double ar;
    float want;

    if (!t->pip_win || !t->pip_ren)""",
"""    double ar;
    float want;
    Frame *nf = NULL;                   /* v110p: the next video's picture during a crossfade */
    double xfa = 0.0;                   /* v110p: and how solid it is, 0 to 1 */

    if (!t->pip_win || !t->pip_ren)""")

edit("pip: find the next video's picture",
"""    if (!newf && !force && !anim && !moving && now - t->pip_drawn < (music && is && !is->paused ? 33000 : 500000))""",
"""    /* v110p: a crossfade is going: get the next video's picture, to draw over this one */
    if (!music && vp) {
        Tab *keep = cur_tab;
        VideoState *xf;

        cur_tab = t;                            /* xf_stream is the current tab's */
        xf = xf_stream;
        cur_tab = keep;
        if (xf && xf->video_st && !(xf->video_st->disposition & AV_DISPOSITION_ATTACHED_PIC) && xf->pictq.size > 0) {
            nf = frame_queue_peek_last(&xf->pictq);
            if (!nf->frame || !nf->frame->width || nf->width <= 0 || nf->height <= 0)
                nf = NULL;
            else
                xfa = asin(av_clipd(xf->xf_gain, 0.0, 1.0)) * 2.0 / M_PI;  /* how far the fade has gone, from its loudness */
            if (xfa > 0.0)
                moving = 1;                     /* keep drawing while it fades */
        }
    }
    if (!newf && !force && !anim && !moving && now - t->pip_drawn < (music && is && !is->paused ? 33000 : 500000))""")

edit("pip: draw the next video over this one",
"""        SDL_RenderCopyEx(t->pip_ren, t->pip_tex, NULL, &rect, 0, NULL, vp->frame->linesize[0] < 0 ? SDL_FLIP_VERTICAL : 0);
        set_sdl_yuv_conversion_mode(NULL);
    }""",
"""        SDL_RenderCopyEx(t->pip_ren, t->pip_tex, NULL, &rect, 0, NULL, vp->frame->linesize[0] < 0 ? SDL_FLIP_VERTICAL : 0);
        set_sdl_yuv_conversion_mode(NULL);
        if (nf && xfa > 0.0) {                  /* v110p: the crossfade */
            set_sdl_yuv_conversion_mode(nf->frame);
            if (upload_texture(&t->pipx.xf_tex, nf->frame) >= 0) {
                SDL_SetTextureBlendMode(t->pipx.xf_tex, SDL_BLENDMODE_BLEND);
                SDL_SetTextureAlphaMod(t->pipx.xf_tex, (Uint8)(255.0 * xfa));
                calculate_display_rect(&rect, 0, 0, w, h, nf->width, nf->height, nf->sar);
                SDL_RenderCopyEx(t->pip_ren, t->pipx.xf_tex, NULL, &rect, 0, NULL,
                                 nf->frame->linesize[0] < 0 ? SDL_FLIP_VERTICAL : 0);
            }
            set_sdl_yuv_conversion_mode(NULL);
        }
    }""")

# ---- 2. One instance mode ----
edit("one instance: variables",
"""static int     cfg_drop_add = 0;            /* v94: a dropped file: 0 = plays right away, 1 = is added to the queue */""",
"""static int     cfg_drop_add = 0;            /* v94: a dropped file: 0 = plays right away, 1 = is added to the queue */
static int     cfg_one = 0;                 /* v110p: 1 = files opened from the file manager open in the Classic layout */
static int     ui_one_saved = -1;           /* v110p: the saved layout while Classic is forced (-1 = not forced) */""")

edit("one instance: setting",
"""      "Dropped media action", SC_PLAYBACK, 16 },""",
"""      "Dropped media action", SC_PLAYBACK, 16 },
    { "one_instance", ST_BOOL, &cfg_one, 0, 0, 1, 0,
      "v110p: 1 = files opened from the file manager open in the Classic layout (one window, no tabs)",
      "One instance mode", SC_PLAYBACK, 41 },""")

edit("one instance: row count",
"#define UI_PREF_ROWS 41 ", "#define UI_PREF_ROWS 42 ")

edit("one instance: name",
"""    [39] = "Folders that count", [40] = "Open ReCap"
};""",
"""    [39] = "Folders that count", [40] = "Open ReCap", [41] = "One instance mode"
};""")

edit("one instance: hint",
"""    [40] = "Shows what you played. Ctrl+R does the same."
};""",
"""    [40] = "Shows what you played. Ctrl+R does the same.",
    [41] = "Files from the file manager open in the Classic layout."
};""")

edit("one instance: search words",
"""    [40] = "recap open show statistics summary listening",""",
"""    [40] = "recap open show statistics summary listening",
    [41] = "one single instance window classic file manager explorer open files",""")

edit("one instance: icon",
"[39] = UI_IC_FOLDER, [40] = UI_IC_RECAP", "[39] = UI_IC_FOLDER, [40] = UI_IC_RECAP, [41] = UI_IC_FILE")

edit("one instance: switch state",
"""    case 38:                                    /* v108: Record listening history */
        snprintf(store[0], 20, "Off");""",
"""    case 42:                                    /* v110p: One instance mode */
        snprintf(store[0], 20, "Off");
        snprintf(store[1], 20, "On");
        n = 2;
        *sel = cfg_one ? 1 : 0;
        break;
    case 38:                                    /* v108: Record listening history */
        snprintf(store[0], 20, "Off");""")

edit("one instance: choosing a layout by hand ends the forced one",
"""        cfg_tabs = idx == 0;
        break;""",
"""        cfg_tabs = idx == 0;
        ui_one_saved = -1;                      /* v110p */
        break;""")

edit("one instance: the switch",
"""    case 38: cfg_rc_rec = idx != 0; break;          /* v108 */""",
"""    case 38: cfg_rc_rec = idx != 0; break;          /* v108 */
    case 42:                                        /* v110p: One instance mode */
        cfg_one = idx != 0;
        if (!cfg_one && ui_one_saved >= 0) {
            cfg_tabs = ui_one_saved;
            ui_one_saved = -1;
        }
        break;""")

edit("one instance: keep the saved layout in the file",
"""    fprintf(f, "# ffplay-custom settings. Lines starting with # are ignored.\\n");""",
"""    tabs_now = cfg_tabs;                        /* v110p: a forced Classic layout is not saved */
    if (ui_one_saved >= 0)
        cfg_tabs = ui_one_saved;
    fprintf(f, "# ffplay-custom settings. Lines starting with # are ignored.\\n");""")

edit("one instance: restore after saving",
"""    ui_key_save(f);
    fclose(f);
}""",
"""    ui_key_save(f);
    fclose(f);
    cfg_tabs = tabs_now;                        /* v110p */
}""")

edit("one instance: files handed to a running player",
"""    if (first) {
        ui_inbox_tab = (int)(keep - ui_tabs);
        if (cfg_tabs && (is || q_count > 0)) {""",
"""    if (first) {
        if (cfg_one && cfg_tabs) {              /* v110p: One instance mode: Classic */
            ui_one_saved = cfg_tabs;
            cfg_tabs = 0;
        }
        ui_inbox_tab = (int)(keep - ui_tabs);
        if (cfg_tabs && (is || q_count > 0)) {""")

edit("one instance: files at start-up",
"""    settings_load();
    ui_tabs[0].close_at_end""",
"""    settings_load();
    if (cfg_one && cfg_tabs && q_count > 0) {   /* v110p: opened with files */
        ui_one_saved = cfg_tabs;
        cfg_tabs = 0;
    }
    ui_tabs[0].close_at_end""")

edit("one instance: a variable for saving",
"""static void settings_save(void)
{
    char path[1024], val[512];""",
"""static void settings_save(void)
{
    int tabs_now;
    char path[1024], val[512];""")

# ---- 3 and 4. the search behind the Stripfilm view ----
edit("search: remember whose it is",
"""/* v98b: a swipe down that leaves the tiles with a search open parks""",
"""static const Tab *ui_tv_owner = NULL;       /* v110p: the tab the text in the search box belongs to */

/* v98b: a swipe down that leaves the tiles with a search open parks""")

edit("search: a redraw after a slow item change keeps it",
"""    int R, L, s;

    ui_tv_q[0] = 0;
    ui_tv_searching = 0;
    ui_tvp_open = 0;""",
"""    int R, L, s;
    int keep = ui_tv_q[0] && ui_tv_owner == cur_tab;    /* v110p: the view was never closed: the search stays */

    if (!keep) {
        ui_tv_q[0] = 0;
        ui_tv_searching = 0;
    }
    ui_tvp_open = 0;""")

edit("search: keep its results",
"""    ui_tv_lkey = -1;
    for (s = 0; s < 4; s++)
        ui_tv_sec_free(&ui_tv_sec[s]);""",
"""    ui_tv_lkey = keep ? 0 : -1;
    for (s = 0; s < 4 && !keep; s++)
        ui_tv_sec_free(&ui_tv_sec[s]);""")

edit("search: a view opened anew starts empty",
"""        return;                                 /* v66: a queue of songs only has no tile view */
    if (is->video_st""",
"""        return;                                 /* v66: a queue of songs only has no tile view */
    ui_tv_q[0] = 0;                             /* v110p: a fresh view (a parked search is brought back separately) */
    ui_tv_searching = 0;
    if (is->video_st""")

edit("search: note the owner",
"""    ui_tv_seen = now;
    ui_tv_moving = 0;""",
"""    ui_tv_seen = now;
    ui_tv_owner = cur_tab;                      /* v110p */
    ui_tv_moving = 0;""")

edit("search: the Stripfilm view parks it when the item changes",
"""        last_q = q_pos;
        if (!ui_tv_q[0])""",
"""        last_q = q_pos;
        if (ui_sf_mode && ui_tv_q[0])
            ui_tv_park();                       /* v110p: the strip never turns into result tiles by itself */
        if (!ui_tv_q[0])""")

edit("search: parked when a video follows songs",
"""        ui_flow_moving = 0;
        ui_sf_mode = 0;
    }
    if (!ui_flow_on(is) || W < 260""",
"""        ui_flow_moving = 0;
        ui_sf_mode = 0;
        if (ui_tv_q[0])
            ui_tv_park();                       /* v110p */
    }
    if (!ui_flow_on(is) || W < 260""")

edit("search: only a swipe up in the tiles brings it back",
"""ui_tv_on(is) && (ui_tv_audio || ui_sf_cur(is) == 2))
        ui_tv_unpark();""",
"""ui_tv_on(is) && ui_sf_cur(is) == 2)     /* v110p: not from the strip */
        ui_tv_unpark();""")

edit("search: a small nudge no longer parks it",
"""swipe down with the page of results at its top leaves the view, like overscroll: the search is parked, not closed */
            ui_tv_park();""",
"""swipe down with the page of results at its top leaves the view, like overscroll: the search is parked, not closed */
            static double down = 0.0;           /* v110p: only a swipe long enough to really leave */
            static int64_t down_at = 0;
            int64_t t1 = av_gettime_relative();

            if (t1 - down_at > 250000)
                down = 0.0;
            down_at = t1;
            down += fabs(ay);
            if (down < 1.2)
                return;
            ay = ay < 0 ? -down : down;         /* the whole swipe goes on to close the view */
            down = 0.0;
            ui_tv_park();""")

# ---- 5. one black frame when a view finishes closing ----
edit("black frame: menus drawing",
"""    else if (is)
        ui_flow_draw(is);
    if (is && !ui_tg_on)
        ui_draw(is);""",
"""    else if (is) {
        int was_view = ui_flow_video(is);       /* v110p */

        ui_flow_draw(is);
        if (was_view && !ui_flow_video(is))
            ui_picture_draw(is);                /* the view ended in this drawing: show the video now */
    }
    if (is && !ui_tg_on)
        ui_draw(is);""")

edit("black frame: normal drawing",
"""        else
            ui_flow_draw(is);
        if (scene) {""",
"""        else {
            int was_view = ui_flow_video(is);   /* v110p */

            ui_flow_draw(is);
            if (was_view && !ui_flow_video(is))
                ui_picture_draw(is);            /* the view ended in this drawing: show the video now */
        }
        if (scene) {""")

bad = 0
for name, old, new in todo:
    n = src.count(old)
    if n != 1:
        print("FAILED (%d matches): %s" % (n, name))
        bad += 1
    else:
        src = src.replace(old, new)
        print("ok:", name)
if bad:
    print("nothing written")
    sys.exit(1)
open(P, "w", encoding="utf-8").write(src)
print("v110p applied: %d edits" % len(todo))
