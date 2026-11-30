#!/usr/bin/env python3
"""v78, on top of v77:
  - List view: Ctrl + and Ctrl - change the tile size (the first two sizes have no titles)
  - List view: the two largest sizes show each video's length on its tile
  - Stripfilm: Up and Down step along the strip instead of opening the tiles of all
  - the tile being dragged no longer fades out in its place
  - the patched source is also copied to ~/Documents/ffplay-current.c
Run from ~/build/ffmpeg-6.1.1:  python3 ~/build/patch_queue_v78.py [fftools/ffplay.c]
Nothing is written unless every edit matches exactly once. A second run changes nothing."""
import os
import shutil
import sys

PATH = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
applied = 0


def edit(name, old, new):
    global src, applied
    n = src.count(old)
    if not new:                                 # a removal: nothing to find means it is already gone
        if n == 0:
            pass
        elif n == 1:
            src = src.replace(old, new)
            applied += 1
        else:
            print("v78: FAILED at '%s' (old text found %d times)" % (name, n))
            sys.exit(1)
    elif src.count(new) >= 1:
        pass                                    # already applied
    elif n == 1:
        src = src.replace(old, new)
        applied += 1
    else:
        print("v78: FAILED at '%s' (old text found %d times)" % (name, n))
        sys.exit(1)


edit("size key declaration",
     "static int ui_tv_key(VideoState *is, SDL_Event *ev)\n{",
     "static void ui_tv_size_step(VideoState *is, int d);   /* v78: Ctrl + / Ctrl - in the List view */\n\n"
     "static int ui_tv_key(VideoState *is, SDL_Event *ev)\n{")

edit("size keys",
     """    if (!ui_tv_cap(is) || ui_menu_open || ui_prefs_open || ui_q_open || ui_info_open || ui_ctx_open)
        return 0;
    if ((ev->key.keysym.mod & (KMOD_CTRL | KMOD_ALT | KMOD_GUI)) || (k >= SDLK_F1 && k <= SDLK_F12))
        return 0;
""",
     """    if (!ui_tv_cap(is) || ui_menu_open || ui_prefs_open || ui_q_open || ui_info_open || ui_ctx_open)
        return 0;
    if (cfg_tv_list && !ui_sf_active(is) && (ev->key.keysym.mod & KMOD_CTRL) &&
        !(ev->key.keysym.mod & (KMOD_ALT | KMOD_GUI))) {       /* v78: Ctrl + / Ctrl - set the size of the List view tiles */
        int d = (k == SDLK_PLUS || k == SDLK_KP_PLUS || k == SDLK_EQUALS) ? 1 :
                (k == SDLK_MINUS || k == SDLK_KP_MINUS || k == SDLK_UNDERSCORE) ? -1 : 0;

        if (d) {
            ui_wake();
            ui_tv_size_step(is, d);
            return 1;
        }
    }
    if ((ev->key.keysym.mod & (KMOD_CTRL | KMOD_ALT | KMOD_GUI)) || (k >= SDLK_F1 && k <= SDLK_F12))
        return 0;
""")

edit("size step",
     """/* v75: the size button: the next size (smaller > small > large > smaller). The page keeps the tile in focus in sight. */
static void ui_tv_size_next(VideoState *is)
{
    int s;
    int64_t now = av_gettime_relative();

    cfg_tv_size = (cfg_tv_size + 1) % 5;        /* v77: five sizes */
    settings_save();
    ui_tv_lb_init = 1;
    ui_tv_lkey = -1;
    ui_tv_born = now;                           /* the tiles spring in again at their new size */
    for (s = 0; s < 4; s++)
        ui_tv_sec[s].born = now;
    ui_tv_moving = 1;
    is->force_refresh = 1;
}
""",
     """/* v75 (v78: also Ctrl + and Ctrl -): one step through the five sizes. The page keeps the tile in focus in sight. */
static void ui_tv_size_step(VideoState *is, int d)
{
    int s;
    int64_t now = av_gettime_relative();

    cfg_tv_size = (cfg_tv_size + d + 5) % 5;    /* v77: five sizes; v78: one step either way */
    settings_save();
    ui_tv_lb_init = 1;
    ui_tv_lkey = -1;
    ui_tv_born = now;                           /* the tiles spring in again at their new size */
    for (s = 0; s < 4; s++)
        ui_tv_sec[s].born = now;
    ui_tv_moving = 1;
    is->force_refresh = 1;
}

static void ui_tv_size_next(VideoState *is)
{
    ui_tv_size_step(is, 1);
}
""")

edit("stripfilm arrow step",
     """    if (ui_sf_active(is)) {                     /* v57: in the Stripfilm view the arrow keys move the strip */
        if (dcol)
            ui_sf_scroll(is, dcol);
        return;
    }
""",
     """    if (ui_sf_active(is)) {                     /* v57: in the Stripfilm view the arrow keys move the strip (v78: Up and Down too) */
        if (dcol || drow)
            ui_sf_scroll(is, dcol ? dcol : drow);
        return;
    }
""")

edit("stripfilm Up",
     """    case SDLK_UP:
        if (ui_sf_active(is)) {                 /* v57: up from the strip opens the tiles of all */
            ui_sf_level(is, 2);
            return 1;
        }
        ui_tv_step(is, 0, -1);
        return 1;
""",
     """    case SDLK_UP:
        ui_tv_step(is, 0, -1);                 /* v78: in the strip Up steps to the previous tile; it no longer opens the tiles of all */
        return 1;
""")

edit("stripfilm Down",
     """    case SDLK_DOWN:
        if (ui_sf_active(is))                   /* v68: down moves nothing in the strip: it is the player's key */
            return 0;
        ui_tv_step(is, 0, 1);
        return 1;
""",
     """    case SDLK_DOWN:
        ui_tv_step(is, 0, 1);                   /* v78: in the strip Down steps to the next tile */
        return 1;
""")

edit("wheel on the bars",
     "    if (act == 2 || (!zone && ui_tv_on(is))) {                  /* with the view open, a swipe down closes it */\n",
     "    if (!zone && (act == 2 || ui_tv_on(is))) {                  /* v78: over a seek or volume bar the wheel still seeks or changes volume, even in a view */\n")

edit("no titles in the two smallest sizes",
     "        static const int labs[2][5] = { { 22, 22, 25, 28, 31 }, { 18, 18, 18, 20, 22 } };\n",
     "        static const int labs[2][5] = { { 0, 0, 25, 28, 31 }, { 0, 0, 18, 20, 22 } };   /* v78: no title under the two smallest sizes */\n")

edit("video length reader",
     """/* The tiles of one set (the queue, or the matches of a section) from the top y of the set. sel: the tile with the frame (or -1). */
""",
     """/* v78: the length of a video, for the badge on a tile of one of the two largest sizes. A few files are opened at a time,
   so a folder full of results does not stall the window; the answers are kept for the rest of the session. */
#define UI_TV_DUR_MAX 256
static struct { char path[256]; int64_t us; } ui_tv_dur[UI_TV_DUR_MAX];
static int ui_tv_dur_n = 0, ui_tv_dur_next = 0, ui_tv_dur_this_round = 0;
static int64_t ui_tv_dur_round = 0;

static int64_t ui_tv_dur_us(VideoState *is, const char *path, int play)
{
    int64_t now = av_gettime_relative(), us = 0;
    AVFormatContext *ic = NULL;
    size_t i;

    if (!path || !path[0] || strstr(path, "://"))
        return 0;
    if (play && is && is->ic && is->ic->duration > 0)
        return is->ic->duration;
    for (i = 0; i < (size_t)ui_tv_dur_n; i++)
        if (!strncmp(ui_tv_dur[i].path, path, sizeof(ui_tv_dur[i].path) - 1))
            return ui_tv_dur[i].us > 0 ? ui_tv_dur[i].us : 0;
    if (now - ui_tv_dur_round > 200000) {
        ui_tv_dur_round = now;
        ui_tv_dur_this_round = 0;
    }
    if (ui_tv_dur_this_round >= 2)
        return 0;                               /* the badge appears on the next frames */
    ui_tv_dur_this_round++;
    if (avformat_open_input(&ic, path, NULL, NULL) < 0)
        us = -1;                                /* a file that could not be read is not tried again every frame */
    else {
        us = ic->duration > 0 ? ic->duration : -1;
        avformat_close_input(&ic);
    }
    i = (size_t)ui_tv_dur_next;
    av_strlcpy(ui_tv_dur[i].path, path, sizeof(ui_tv_dur[i].path));
    ui_tv_dur[i].us = us;
    ui_tv_dur_next = (ui_tv_dur_next + 1) % UI_TV_DUR_MAX;
    if (ui_tv_dur_n < UI_TV_DUR_MAX)
        ui_tv_dur_n++;
    return us > 0 ? us : 0;
}

static void ui_tv_dur_text(char *out, size_t size, int64_t us)
{
    int s = (int)((us + AV_TIME_BASE / 2) / AV_TIME_BASE), h = s / 3600, m = (s % 3600) / 60;

    s %= 60;
    if (h > 0)
        snprintf(out, size, "%d:%02d:%02d", h, m, s);
    else
        snprintf(out, size, "%d:%02d", m, s);
}

/* The tiles of one set (the queue, or the matches of a section) from the top y of the set. sel: the tile with the frame (or -1). */
""")

edit("no titles under the small tiles",
     """        ui_tv_name(path, name, sizeof(name));
        (void)aud;
        {                                                       /* v77: only the title, of a video too; the matched letters move with it */
            int ol = (int)strlen(name), sft, k, nl;

            ui_tv_song(name);
            nl = (int)strlen(name);
            sft = ol - nl;
            if (hl && sft > 0) {
                memset(hb, 0, sizeof(hb));
                for (k = 0; k < nl && k + sft < UI_TV_HL; k++)
                    hb[k] = hl[k + sft];
                hl = hb;
            }
        }
        tx = cx0 + L->tw / 2;
        ty = cy0 + L->th + L->lab / 2 + 2;
        mw = L->tw + L->gx - 6;
        if (play) {                                             /* the dot of the item that plays, before its title */
            SDL_Rect pdot = { 0, ty - 2, 5, 5 };
            int tw = FFMIN(ui_text_width(name, px), mw);

            pdot.x = FFMAX(tx - tw / 2 - 9, cx0 - 4);
            SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
            SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255),
                                   av_clip(cfg_bar_b + 40, 0, 255), (int)(235 * la / 255.0));
            ui_pill(&pdot);
        }
        ui_tv_label(name, hl, px, tx, ty, mw, (int)(la * (sel_c ? 1.0 : 0.78 + 0.22 * lf)));
""",
     """        if (L->lab > 0) {                                       /* v78: the two smallest sizes have no title (and no dot) under a tile */
            ui_tv_name(path, name, sizeof(name));
            (void)aud;
            {                                                   /* v77: only the title, of a video too; the matched letters move with it */
                int ol = (int)strlen(name), sft, k, nl;

                ui_tv_song(name);
                nl = (int)strlen(name);
                sft = ol - nl;
                if (hl && sft > 0) {
                    memset(hb, 0, sizeof(hb));
                    for (k = 0; k < nl && k + sft < UI_TV_HL; k++)
                        hb[k] = hl[k + sft];
                    hl = hb;
                }
            }
            tx = cx0 + L->tw / 2;
            ty = cy0 + L->th + L->lab / 2 + 2;
            mw = L->tw + L->gx - 6;
            if (play) {                                         /* the dot of the item that plays, before its title */
                SDL_Rect pdot = { 0, ty - 2, 5, 5 };
                int tw = FFMIN(ui_text_width(name, px), mw);

                pdot.x = FFMAX(tx - tw / 2 - 9, cx0 - 4);
                SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
                SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255),
                                       av_clip(cfg_bar_b + 40, 0, 255), (int)(235 * la / 255.0));
                ui_pill(&pdot);
            }
            ui_tv_label(name, hl, px, tx, ty, mw, (int)(la * (sel_c ? 1.0 : 0.78 + 0.22 * lf)));
        }
""")

edit("video length badge",
     """            if (fa > 4) {
                SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
                SDL_SetRenderDrawColor(renderer, 255, 255, 255, 150 * fa / 255);
                ui_tile_ring(&o, rr + 3, 2);
            }
        }
        if (L->lab > 0) {                                       /* v78: the two smallest sizes have no title (and no dot) under a tile */
            ui_tv_name(path, name, sizeof(name));
""",
     """            if (fa > 4) {
                SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
                SDL_SetRenderDrawColor(renderer, 255, 255, 255, 150 * fa / 255);
                ui_tile_ring(&o, rr + 3, 2);
            }
        }
        if (!aud && cfg_tv_size >= 3) {                 /* v78: the length inside the tile, in the two largest List view sizes */
            int64_t dus = ui_tv_dur_us(is, path, play);

            if (dus > 0) {
                char durb[16];
                SDL_Rect db;
                int dpx = sm ? 10 : 11;

                ui_tv_dur_text(durb, sizeof(durb), dus);
                db.w = ui_text_width(durb, dpx) + 10;
                db.h = dpx + 8;
                db.x = tile.x + tile.w - db.w - 5;
                db.y = tile.y + tile.h - db.h - 5;
                SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
                SDL_SetRenderDrawColor(renderer, 0, 0, 0, (int)(150 * la / 255.0));
                ui_pill(&db);
                ui_label(db.x + db.w / 2, db.y + db.h / 2, durb, dpx, 255, 255, 255, (int)(235 * la / 255.0));
            }
        }
        if (L->lab > 0) {                                       /* v78: the two smallest sizes have no title (and no dot) under a tile */
            ui_tv_name(path, name, sizeof(name));
""")

edit("dragged tile stays bright (grid)",
     """        if (ui_tv_drag && ui_tv_press == item && ui_tv_pressec == R->sec)
            al = al / 3;                        /* the one that is being dragged leaves a faint place behind */
""",
     "")

edit("dragged tile stays bright (stripfilm)",
     """            if (ui_tv_drag && ui_tv_press == i && ui_tv_pressec == -1)
                al = al / 3;                            /* the one that is being dragged leaves a faint place behind */
""",
     "")

edit("dragged tile stays bright (list)",
     """        if (ui_tv_drag && ui_tv_press == c && ui_tv_pressec == sec)
            al = al / 3;                                        /* the one that is dragged leaves a faint place behind */
""",
     "")

open(PATH, "w", encoding="utf-8").write(src)
print("v78: %d edits applied to %s" % (applied, PATH))
if PATH == "fftools/ffplay.c":                 # the real build, not a test copy
    doc = os.path.expanduser("~/Documents/ffplay-current.c")
    shutil.copyfile(PATH, doc)
    print("v78: current source copied to %s" % doc)
