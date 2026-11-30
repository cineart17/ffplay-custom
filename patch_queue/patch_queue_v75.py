#!/usr/bin/env python3
"""patch_queue_v75.py - buttons next to the search box, tile sizes, and only real videos and songs in the search.

  * The gear and its menu are replaced by two round buttons next to the search box:
      - the view button: Grid view <-> List view (its icon shows the view a click goes to, like the file picker's)
      - the size button (List view only): three tile sizes, Smaller / Small / Large (Small is the size v74 had).
        Its four little dots grow with the size.
    Both are saved in settings.conf (tiles_view, tiles_size). The search box and its buttons are centred together.
    (The menu code stays in the file, switched off, for the day the gear comes back with more choices.)
  * The search lists only real videos and songs: folders such as node_modules, __pycache__ and site-packages are not
    looked into, empty files are left out, and a .ts or .m2ts file has to really be an MPEG transport stream (a
    TypeScript file named range.d.ts is not a video).
  * One tap on a tile in the List view focuses it and a second tap opens it: that is how v74 already worked, so there is
    nothing to change for it.

Usage (from ~/build/ffmpeg-6.1.1):   python3 ~/build/patch_queue_v75.py [path/to/ffplay.c]
Needs v74 applied first. Nothing is written unless every edit matches exactly once. A second run changes nothing.
"""
import os
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
if not os.path.exists(path):
    path = os.path.expanduser("~/build/ffmpeg-6.1.1/fftools/ffplay.c")
if not os.path.exists(path):
    sys.exit("v75: FAILED: cannot find ffplay.c (run this from ~/build/ffmpeg-6.1.1). Nothing was written.")
src = open(path, encoding="utf-8").read()
orig = src
applied = 0


def edit(old, new, what):
    """Replace exactly one occurrence of old, or stop with nothing written."""
    global src, applied
    n = src.count(old)
    if n != 1:
        sys.exit("v75: FAILED at '%s' (anchor found %d times). Nothing was written." % (what, n))
    src = src.replace(old, new)
    applied += 1


if "v75: the size button" in src:
    print("v75: already applied, nothing changed.")
    sys.exit(0)
if "v74: the List view" not in src:
    sys.exit("v75: FAILED: v74 is not applied here (apply patch_queue_v74.py first). Nothing was written.")

# ---------------------------------------------------------------- settings
edit("static int     cfg_tv_list = 0;",
     "static int     cfg_tv_size = 1;             /* v75: the size of the small tiles in the List view: 0 = smaller, 1 = small, 2 = large */\n"
     "static int     cfg_tv_list = 0;",
     "cfg var")

edit("""        else if (sscanf(line, " tiles_view = %d", &n) == 1)
            cfg_tv_list = (n != 0);                 /* v74 */
""", """        else if (sscanf(line, " tiles_view = %d", &n) == 1)
            cfg_tv_list = (n != 0);                 /* v74 */
        else if (sscanf(line, " tiles_size = %d", &n) == 1)
            cfg_tv_size = av_clip(n, 0, 2);         /* v75 */
""", "settings load")

edit(r'''    fprintf(f, "# The small tiles (tiled queue view): 0 = Grid view, 1 = List view (smaller tiles, scrolling up and down)\ntiles_view = %d\n\n", cfg_tv_list);''',
     r'''    fprintf(f, "# The small tiles (tiled queue view): 0 = Grid view, 1 = List view (smaller tiles, scrolling up and down); the size of the tiles in the List view: 0 = smaller, 1 = small, 2 = large\ntiles_view = %d\ntiles_size = %d\n\n", cfg_tv_list, cfg_tv_size);''',
     "settings save")

# ---------------------------------------------------------------- state
edit("static int ui_tv_pbtn_ok = 0;                   /* v74: 1 = it is on screen */\n",
     "static int ui_tv_pbtn_ok = 0;                   /* v74: 1 = it is on screen (v75: it is the view button now) */\n"
     "static SDL_Rect ui_tv_zbtn;                     /* v75: the size button, right of the view button (List view only) */\n"
     "static int ui_tv_zbtn_ok = 0;                   /* v75: 1 = it is on screen */\n",
     "state")

# ---------------------------------------------------------------- the sizes
edit("    L->th = sm ? 44 : 62;\n",
     "    {                                           /* v75: three sizes (the middle one is what v74 had) */\n"
     "        static const int ths[2][3] = { { 46, 62, 80 }, { 34, 44, 56 } };\n\n"
     "        L->th = ths[sm ? 1 : 0][av_clip(cfg_tv_size, 0, 2)];\n"
     "    }\n",
     "tile height")
edit("    L->lab = sm ? 18 : 22;\n",
     "    L->lab = sm ? 18 : (cfg_tv_size == 2 ? 25 : 22);\n",
     "title room")
edit("int W = is->width, vm = ui_flow_vmode, c, px = sm ? 11 : 12;",
     "int W = is->width, vm = ui_flow_vmode, c, px = sm ? 11 : (cfg_tv_size == 2 ? 13 : cfg_tv_size == 0 ? 11 : 12);",
     "title size")

edit("typedef struct {\n    int cols, tw, th, gx, gy, lab, cell, x0;\n} UiTvLL;",
     """/* v75: the size button: the next size (smaller > small > large > smaller). The page keeps the tile in focus in sight. */
static void ui_tv_size_next(VideoState *is)
{
    int s;
    int64_t now = av_gettime_relative();

    cfg_tv_size = (cfg_tv_size + 1) % 3;
    settings_save();
    ui_tv_lb_init = 1;
    ui_tv_lkey = -1;
    ui_tv_born = now;                           /* the tiles spring in again at their new size */
    for (s = 0; s < 4; s++)
        ui_tv_sec[s].born = now;
    ui_tv_moving = 1;
    is->force_refresh = 1;
}

typedef struct {
    int cols, tw, th, gx, gy, lab, cell, x0;
} UiTvLL;""", "size next")

# ---------------------------------------------------------------- the buttons
edit("""    box.w = FFMIN(box.w, W - 2 * (box.h + 18));         /* v74: room on each side for the preferences icon */
    box.x = (W - box.w) / 2;
""", """    box.w = FFMIN(box.w, W - 16 - (cfg_tv_list ? 2 : 1) * (box.h + 10));     /* v75: room for the buttons (the size button is only in the List view) */
    box.x = (W - box.w - (cfg_tv_list ? 2 : 1) * (box.h + 10)) / 2;         /* the box and its buttons are centred together */
""", "box and buttons")

edit("""    ui_tv_pbtn.x = box.x + box.w + 10;          /* v74: the preferences icon, a round button next to the box */
    ui_tv_pbtn.y = box.y;
    ui_tv_pbtn.w = box.h;
    ui_tv_pbtn.h = box.h;
    ui_tv_pbtn_ok = ui_tv_sbox_ok;
""", """    ui_tv_pbtn.x = box.x + box.w + 10;          /* v75: the view button (Grid view / List view), a round button next to the box */
    ui_tv_pbtn.y = box.y;
    ui_tv_pbtn.w = box.h;
    ui_tv_pbtn.h = box.h;
    ui_tv_pbtn_ok = ui_tv_sbox_ok;
    ui_tv_zbtn = ui_tv_pbtn;                    /* v75: the size button: right of it, in the List view only */
    ui_tv_zbtn.x = ui_tv_pbtn.x + box.h + 10;
    ui_tv_zbtn_ok = ui_tv_sbox_ok && cfg_tv_list;
""", "button rects")

edit("""        if (ui_tv_pbtn_ok) {                    /* v74: the preferences icon: its own dark round background, the gear in the bar color while its menu is open */
            int hot = ui_hov_x >= ui_tv_pbtn.x && ui_hov_x < ui_tv_pbtn.x + ui_tv_pbtn.w && ui_hov_y >= ui_tv_pbtn.y &&
                      ui_hov_y < ui_tv_pbtn.y + ui_tv_pbtn.h, gs = sm ? 16 : 18;

            SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
            SDL_SetRenderDrawColor(renderer, 16, 18, 24, al * 215 / 255);
            ui_pill(&ui_tv_pbtn);
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, al * (hot || ui_tvp_open ? 40 : 24) / 255);
            ui_pill(&ui_tv_pbtn);
            if (ui_tvp_open)
                ui_icon(UI_IC_GEAR, ui_tv_pbtn.x + (ui_tv_pbtn.w - gs) / 2, ui_tv_pbtn.y + ui_tv_pbtn.h / 2, gs, r, g, b, al);
            else
                ui_icon(UI_IC_GEAR, ui_tv_pbtn.x + (ui_tv_pbtn.w - gs) / 2, ui_tv_pbtn.y + ui_tv_pbtn.h / 2, gs, 210, 210, 210,
                        al * (hot ? 255 : 200) / 255);
        }
""", """        if (ui_tv_pbtn_ok) {                    /* v75: the view button and the size button: each its own dark round background, like the search box */
            int bk, gs = sm ? 16 : 18;

            for (bk = 0; bk < (ui_tv_zbtn_ok ? 2 : 1); bk++) {
                const SDL_Rect *bt = bk ? &ui_tv_zbtn : &ui_tv_pbtn;
                int hot = ui_hov_x >= bt->x && ui_hov_x < bt->x + bt->w && ui_hov_y >= bt->y && ui_hov_y < bt->y + bt->h;

                SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
                SDL_SetRenderDrawColor(renderer, 16, 18, 24, al * 215 / 255);
                ui_pill(bt);
                SDL_SetRenderDrawColor(renderer, 255, 255, 255, al * (hot ? 40 : 24) / 255);
                ui_pill(bt);
                if (!bk) {                      /* the icon shows the view a click goes to (as in the file picker) */
                    ui_icon(cfg_tv_list ? UI_IC_GRID : UI_IC_LIST, bt->x + (bt->w - gs) / 2, bt->y + bt->h / 2, gs, 210, 210, 210,
                            al * (hot ? 255 : 200) / 255);
                } else {                        /* the size: four little dots that grow with the tiles */
                    int sd = (sm ? 3 : 4) + cfg_tv_size * (sm ? 1 : 2), gp = 3, tot = 2 * sd + gp, ox = bt->x + (bt->w - tot) / 2,
                        oy = bt->y + (bt->h - tot) / 2, dk;

                    SDL_SetRenderDrawColor(renderer, 210, 210, 210, al * (hot ? 255 : 200) / 255);
                    for (dk = 0; dk < 4; dk++) {
                        SDL_Rect dot = { ox + (dk & 1) * (sd + gp), oy + (dk >> 1) * (sd + gp), sd, sd };

                        ui_pill(&dot);
                    }
                }
            }
        }
""", "buttons draw")

# ---------------------------------------------------------------- clicks
edit("""    if (ui_tv_on(is) && ui_tv_cap(is) && !ui_sf_mode && ui_tv_pbtn_ok && !ui_tvc_open && !ui_tvp_open &&
        x >= ui_tv_pbtn.x""", """    if (ui_tv_on(is) && ui_tv_cap(is) && !ui_sf_mode && ui_tv_zbtn_ok && !ui_tvc_open && !ui_tvp_open &&
        x >= ui_tv_zbtn.x && x < ui_tv_zbtn.x + ui_tv_zbtn.w && y >= ui_tv_zbtn.y && y < ui_tv_zbtn.y + ui_tv_zbtn.h) {
        ui_tv_size_next(is);                    /* v75: the size button */
        ui_pv_request(NULL);
        return 1;
    }
    if (ui_tv_on(is) && ui_tv_cap(is) && !ui_sf_mode && ui_tv_pbtn_ok && !ui_tvc_open && !ui_tvp_open &&
        x >= ui_tv_pbtn.x""", "size click")

edit("""        ui_tvp_open = 1;                        /* v74: the preferences icon: its menu opens */
        ui_tvp_hover = -1;
        ui_pv_request(NULL);""", """        ui_tvp_pick(is, cfg_tv_list ? 0 : 1);   /* v75: the view button: Grid view <-> List view */
        ui_pv_request(NULL);""", "view click")

# ---------------------------------------------------------------- only real videos and songs in the search
edit("static void ui_tv_scan_dir(const char *dir, int kind, int depth, int *budget)\n{",
     """/* v75: a file the search may list. Empty files are left out, and a .ts or .m2ts file has to be an MPEG transport stream: it has
   the sync byte 0x47 at the start of each 188 byte packet (m2ts: 192 byte packets with a 4 byte time stamp in front). A TypeScript
   file is text, so it never passes. */
static int ui_tv_media_ok(const char *path, const char *ext, off_t size)
{
    unsigned char b[400];
    size_t n;
    FILE *f;
    int ts = !av_strcasecmp(ext, "ts"), m2 = !av_strcasecmp(ext, "m2ts");

    if (size <= 0)
        return 0;
    if (!ts && !m2)
        return 1;
    f = fopen(path, "rb");
    if (!f)
        return 0;
    n = fread(b, 1, sizeof(b), f);
    fclose(f);
    if (ts)
        return n >= 377 && b[0] == 0x47 && b[188] == 0x47 && b[376] == 0x47;
    return n >= 389 && b[4] == 0x47 && b[196] == 0x47 && b[388] == 0x47;
}

/* v75: folders full of program files, never looked into (hidden folders are left out anyway) */
static int ui_tv_junk_dir(const char *name)
{
    static const char * const junk[] = { "node_modules", "__pycache__", "site-packages", "dist-packages", "venv", "snap", NULL };
    int i;

    for (i = 0; junk[i]; i++)
        if (!strcmp(name, junk[i]))
            return 1;
    return 0;
}

static void ui_tv_scan_dir(const char *dir, int kind, int depth, int *budget)
{""", "media check functions")

edit("""        if (S_ISDIR(st.st_mode)) {
            if (kind == 2 && (!strcmp(path, ui_tv_skip[0])""", """        if (S_ISDIR(st.st_mode)) {
            if (ui_tv_junk_dir(e->d_name))
                continue;                       /* v75 */
            if (kind == 2 && (!strcmp(path, ui_tv_skip[0])""", "junk folders")

edit("""                    if (!av_strcasecmp(dot + 1, ui_tv_ext[row][k])) {
                        ui_tv_lib_add(kind, path);
                        (*budget)--;
""", """                    if (!av_strcasecmp(dot + 1, ui_tv_ext[row][k])) {
                        if (ui_tv_media_ok(path, dot + 1, st.st_size)) {        /* v75: only real videos and songs */
                            ui_tv_lib_add(kind, path);
                            (*budget)--;
                        }
""", "media check")

if src == orig:
    sys.exit("v75: FAILED: nothing changed.")
open(path, "w", encoding="utf-8").write(src)
print("v75: %d edits applied to %s" % (applied, path))
