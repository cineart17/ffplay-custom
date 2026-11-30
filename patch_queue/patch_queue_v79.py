#!/usr/bin/env python3
"""patch_queue_v79.py - List view: three tile sizes, and video lengths drawn like a phone's video grid.

  * The two smallest tile sizes (the ones without titles) are gone. Three sizes are left; a saved size that was removed
    becomes the smallest one left. Every size has its title.
  * Video lengths (the two largest sizes): plain white text in the bottom left corner of the tile, like 00:29 and 05:25
    (1:02:03 from an hour on), with a soft shadow and no box. It replaces v78's label, which was drawn from the middle of
    its box and spilled out of it.
  * The lengths come from the player's own background length reader, so the window no longer opens files while drawing.
  * Ctrl + and Ctrl - stop at the largest and the smallest size (v78 jumped round to the other end).
    The size button still goes round.

Usage (from ~/build/ffmpeg-6.1.1):   python3 ~/build/patch_queue_v79.py [path/to/ffplay.c]
Needs v78 applied first. Nothing is written unless every edit matches exactly once. A second run changes nothing.
"""
import os
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
if not os.path.exists(path):
    path = os.path.expanduser("~/build/ffmpeg-6.1.1/fftools/ffplay.c")
if not os.path.exists(path):
    sys.exit("v79: FAILED: cannot find ffplay.c (run this from ~/build/ffmpeg-6.1.1). Nothing was written.")
src = open(path, encoding="utf-8").read()
applied = 0


def edit(old, new, what):
    """Replace exactly one occurrence of old, or stop with nothing written."""
    global src, applied
    n = src.count(old)
    if n != 1:
        sys.exit("v79: FAILED at '%s' (anchor found %d times). Nothing was written." % (what, n))
    src = src.replace(old, new)
    applied += 1


def swap(start, end, new, what):
    """Replace everything from start up to (not including) end."""
    global src, applied
    if src.count(start) != 1 or src.count(end) != 1 or src.index(start) >= src.index(end):
        sys.exit("v79: FAILED at '%s'. Nothing was written." % what)
    i, j = src.index(start), src.index(end)
    src = src[:i] + new + src[j:]
    applied += 1


if "v79: three sizes" in src:
    print("v79: already applied, nothing changed.")
    sys.exit(0)
if "ui_tv_dur_us" not in src:
    sys.exit("v79: FAILED: v78 is not applied here (apply patch_queue_v78.py first). Nothing was written.")

# ---------------------------------------------------------------- three sizes (the numbers 2, 3 and 4 stay, so saved choices keep)
edit("static int     cfg_tv_size = 1;             /* v75: the size of the small tiles in the List view: 0 = smaller, 1 = small, 2 = large, v77: 3 = larger, 4 = largest */",
     "static int     cfg_tv_size = 2;             /* v79: three sizes of the List view tiles: 2 = large (the smallest), 3 = larger, 4 = largest */",
     "size var")
edit("cfg_tv_size = av_clip(n, 0, 4);         /* v75 (v77: five sizes) */",
     "cfg_tv_size = av_clip(n, 2, 4);         /* v79: three sizes; a size that was removed becomes the smallest left */",
     "size load")
edit("0 = smaller, 1 = small, 2 = large, 3 = larger, 4 = largest\\ntiles_view",
     "2 = large, 3 = larger, 4 = largest\\ntiles_view",
     "size saved comment")

swap("/* v75 (v78: also Ctrl + and Ctrl -): one step through the five sizes.", "typedef struct {\n    int cols, tw, th, gx, gy, lab, cell, x0;\n} UiTvLL;",
     """/* v75 (v79: three sizes): a new tile size. The page keeps the tile in focus in sight. */
static void ui_tv_size_set(VideoState *is, int size)
{
    int s;
    int64_t now = av_gettime_relative();

    size = av_clip(size, 2, 4);
    if (size == cfg_tv_size)
        return;                                 /* already the largest or the smallest */
    cfg_tv_size = size;
    settings_save();
    ui_tv_lb_init = 1;
    ui_tv_lkey = -1;
    ui_tv_born = now;                           /* the tiles spring in again at their new size */
    for (s = 0; s < 4; s++)
        ui_tv_sec[s].born = now;
    ui_tv_moving = 1;
    is->force_refresh = 1;
}

static void ui_tv_size_step(VideoState *is, int d)     /* Ctrl + and Ctrl -: they stop at the ends */
{
    ui_tv_size_set(is, cfg_tv_size + d);
}

static void ui_tv_size_next(VideoState *is)            /* the size button goes round */
{
    ui_tv_size_set(is, cfg_tv_size >= 4 ? 2 : cfg_tv_size + 1);
}

""", "size steps")

# ---------------------------------------------------------------- the background length reader: ask it about one file
edit("static volatile int q_dur_gen = 0;          /* goes up every time a file length is found */\n",
     "static volatile int q_dur_gen = 0;          /* goes up every time a file length is found */\n"
     "static const char *q_busy = NULL;           /* v79: the file that is being looked at now (guarded by q_dur_mu) */\n",
     "busy var")
edit("""            q_todo_head = q_todo_n = 0;
        SDL_UnlockMutex(q_dur_mu);
""", """            q_todo_head = q_todo_n = 0;
        q_busy = path;                          /* v79 */
        SDL_UnlockMutex(q_dur_mu);
""", "busy set")
edit("""        SDL_LockMutex(q_dur_mu);
        if (q_dur_n + 1 > q_dur_cap) {
""", """        SDL_LockMutex(q_dur_mu);
        q_busy = NULL;                          /* v79 */
        if (q_dur_n + 1 > q_dur_cap) {
""", "busy clear")
edit("""    SDL_LockMutex(q_dur_mu);
    for (i = 0; i < q_dur_n; i++)
        if (!strcmp(q_dur[i].path, path))
            goto skip;
""", """    SDL_LockMutex(q_dur_mu);
    if (q_busy && !strcmp(q_busy, path))        /* v79: not twice */
        goto skip;
    for (i = 0; i < q_dur_n; i++)
        if (!strcmp(q_dur[i].path, path))
            goto skip;
""", "busy skip")

edit("""/* Add up the queue. before = the items that played before the current one, total = all of them,""",
     """/* v79: the length of one file in seconds (0 = it has none), or -1 while it is not known yet: then it is looked at in the
   background */
static double queue_len(const char *path)
{
    double s = -1.0;
    int i;

    if (q_dur_mu) {
        SDL_LockMutex(q_dur_mu);
        for (i = 0; i < q_dur_n; i++)
            if (!strcmp(q_dur[i].path, path)) {
                s = q_dur[i].secs;
                break;
            }
        SDL_UnlockMutex(q_dur_mu);
    }
    if (s < 0.0)
        queue_probe_add(path);
    return s;
}

/* Add up the queue. before = the items that played before the current one, total = all of them,""", "length lookup")

# ---------------------------------------------------------------- the length on a tile
swap("/* v78: the length of a video, for the badge on a tile of one of the two largest sizes.",
     "/* The tiles of one set (the queue, or the matches of a section) from the top y of the set.",
     """/* v79: the length of a video on its tile, as a phone's video grid shows it: plain white text in the bottom left corner,
   00:29 or 05:25 (1:02:03 from an hour on), with a soft shadow so it reads on a bright picture too */
static void ui_tv_len_draw(VideoState *is, const char *path, int play, const SDL_Rect *tile, int al, int sm)
{
    int px = sm ? (cfg_tv_size >= 4 ? 13 : 12) : (cfg_tv_size >= 4 ? 17 : 15), t, x, cy;
    double secs;
    char txt[24];

    if (play && is->ic && is->ic->duration > 0)
        secs = is->ic->duration / (double)AV_TIME_BASE;
    else
        secs = queue_len(path);
    if (secs < 0.0)
        ui_tv_moving = 1;                       /* it is being read: draw again until it is known */
    if (secs <= 0.0)
        return;
    t = FFMAX((int)(secs + 0.5), 1);
    if (t >= 3600)
        snprintf(txt, sizeof(txt), "%d:%02d:%02d", t / 3600, t / 60 % 60, t % 60);
    else
        snprintf(txt, sizeof(txt), "%02d:%02d", t / 60, t % 60);
    x = tile->x + 8;
    cy = tile->y + tile->h - 6 - px / 2 - 1;
    if (ui_text_width(txt, px) > tile->w - 12)
        return;                                 /* a very narrow picture: no room */
    ui_label(x + 1, cy + 1, txt, px, 0, 0, 0, al * 200 / 255);
    ui_label(x - 1, cy + 1, txt, px, 0, 0, 0, al * 90 / 255);
    ui_label(x, cy, txt, px, 255, 255, 255, al);
}

""", "length draw function")

swap("        if (!aud && cfg_tv_size >= 3) {                 /* v78: the length inside the tile",
     "        if (L->lab > 0) {                                       /* v78: the two smallest sizes have no title",
     """        if (!aud && cfg_tv_size >= 3)                   /* v79: the length inside the tile, in the two largest sizes */
            ui_tv_len_draw(is, path, play, &tile, la, sm);
""", "length on the tile")

open(path, "w", encoding="utf-8").write(src)
print("v79: %d edits applied to %s" % (applied, path))
