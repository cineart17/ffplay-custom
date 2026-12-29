#!/usr/bin/env python3
# v110zu: the Elementary music icon in the file picker and on ReCap artist pages; picker search lists only media and
#         subtitle files, in every section as videos, then songs, then subtitles
# Run from ~/build/ffmpeg-6.1.1
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
if "v110zu" in s:
    sys.exit("v110zu is already applied, nothing changed")

def edit(old, new):
    global s
    if s.count(old) != 1:
        sys.exit("FAILED (%d matches), nothing written: %s" % (s.count(old), old[:70]))
    s = s.replace(old, new)

# ---- 1. the music icon can be made at any size, so it stays smooth when small ----
edit("""static SDL_Texture *ui_flow_icon(void)
{
    enum { S = 256 };
    static SDL_Texture *tex = NULL;
    static int key = -1;
""", """static SDL_Texture *ui_flow_icon_sz(int S)      /* v110zu: one picture per size */
{
    static SDL_Texture *texs[6];
    static int keys[6], sizes[6], next = 0;
    SDL_Texture *tex;
""")
edit("""    uint8_t *px;

    if (tex && key == k)
        return tex;
    px = av_malloc((size_t)S * S * 4);
""", """    uint8_t *px;
    int slot;

    for (slot = 0; slot < 6 && sizes[slot] != S; slot++);
    if (slot == 6)
        slot = next, next = (next + 1) % 6;
    tex = sizes[slot] == S ? texs[slot] : NULL;
    if (tex && keys[slot] == k)
        return tex;
    px = av_malloc((size_t)S * S * 4);
""")
edit("""    if (tex)
        SDL_DestroyTexture(tex);
    tex = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_RGBA32, SDL_TEXTUREACCESS_STATIC, S, S);
    if (tex) {
        SDL_UpdateTexture(tex, NULL, px, S * 4);
        SDL_SetTextureBlendMode(tex, SDL_BLENDMODE_BLEND);
        key = k;
    }
    av_free(px);
    return tex;
}
""", """    if (texs[slot])
        SDL_DestroyTexture(texs[slot]);
    tex = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_RGBA32, SDL_TEXTUREACCESS_STATIC, S, S);
    if (tex) {
        SDL_UpdateTexture(tex, NULL, px, S * 4);
        SDL_SetTextureBlendMode(tex, SDL_BLENDMODE_BLEND);
    }
    texs[slot] = tex;
    sizes[slot] = S;
    keys[slot] = k;
    av_free(px);
    return tex;
}

static SDL_Texture *ui_flow_icon(void)
{
    return ui_flow_icon_sz(256);
}

static void ui_music_icon(int x, int y, int size)       /* v110zu */
{
    SDL_Rect r = { x, y, size, size };
    SDL_Texture *tex = size > 0 ? ui_flow_icon_sz(size) : NULL;

    if (tex)
        SDL_RenderCopy(renderer, tex, NULL, &r);
}
""")

# ---- 2. what a search may find, and in which order ----
edit("""static int ui_pk_has_ext(const char *name)
{""", """/* v110zu: the order of search results: (folders, only when one is being chosen,) videos, songs, subtitles */
enum { UI_PK_R_DIR, UI_PK_R_VIDEO, UI_PK_R_AUDIO, UI_PK_R_SUB, UI_PK_R_OTHER, UI_PK_NRANK };

static int ui_pk_media_kind(const char *name, int isdir)
{
    const char *dot = strrchr(name, '.');
    int kind, k;

    if (isdir)
        return UI_PK_R_DIR;
    if (!dot || !dot[1])
        return UI_PK_R_OTHER;
    if (ui_st_ext_ok(name))
        return UI_PK_R_SUB;
    for (kind = 1; kind >= 0; kind--)
        for (k = 0; ui_tv_ext[kind][k]; k++)
            if (!av_strcasecmp(dot + 1, ui_tv_ext[kind][k]))
                return kind ? UI_PK_R_VIDEO : UI_PK_R_AUDIO;
    return UI_PK_R_OTHER;
}

static int ui_pk_has_ext(const char *name);

static int ui_pk_hit(const char *name, int isdir)       /* v110zu: may this be a search result? */
{
    int rank = ui_pk_media_kind(name, isdir);

    if (ui_pk_mode == 5)                        /* a folder is being chosen for ReCap */
        return isdir || ui_pk_all || ui_pk_has_ext(name);
    if (isdir)
        return 0;
    if (ui_pk_mode >= 3)                        /* a subtitle or lyrics file is being chosen */
        return ui_pk_has_ext(name);
    return rank != UI_PK_R_OTHER;
}

/* v110zu: a subtitle file found in Open Media or Add to Queue: it is loaded, never played or queued */
static int ui_pk_is_sub(const char *name, int isdir)
{
    return (ui_pk_mode == 0 || ui_pk_mode == 2) && !isdir && ui_st_ext_ok(name);
}

static int ui_pk_has_ext(const char *name)
{""")

# the folder's own files: the same rules as the files found elsewhere
edit("""static const char * const ui_pk_sect_name[4] = { "In this folder", "Below this folder", "Above this folder", "Elsewhere" };
""", """static const char * const ui_pk_sect_name[4] = { "In this folder", "Below this folder", "Above this folder", "Elsewhere" };

static int ui_pk_listed_hit(const UiPkEnt *e)   /* v110zu: does this listed entry match the search? */
{
    const char *dot = strrchr(e->name, '.');

    if (!av_stristr(e->name, ui_pk_filter) || !ui_pk_hit(e->name, e->dir))
        return 0;
    if (!e->dir && dot && (!av_strcasecmp(dot, ".ts") || !av_strcasecmp(dot, ".m2ts"))) {      /* program code is no video */
        char path[PATH_MAX + 300];

        ui_pk_path_of(e, path, sizeof(path));
        return ui_tv_media_ok(path, dot + 1, e->size);
    }
    return 1;
}
""")

# ---- 3. the rows: inside each section, videos, then songs, then subtitles ----
edit("""    int keep_sect = -1, i, s, c[4] = { 0, 0, 0, 0 }, searching = ui_pk_filter[0] != 0;
""", """    int keep_sect = -1, i, s, rk, c[4] = { 0, 0, 0, 0 }, searching = ui_pk_filter[0] != 0;
""")
edit("""        if (!searching || av_stristr(ui_pk_e[i].name, ui_pk_filter))
            c[0]++;
    for (i = 0; i < ui_pk_nx; i++)
        if (ui_pk_x[i].sect >= 1 && ui_pk_x[i].sect <= 3)
""", """        if (!searching || ui_pk_listed_hit(&ui_pk_e[i]))
            c[0]++;
    for (i = 0; i < ui_pk_nx; i++)
        if (ui_pk_x[i].sect >= 0 && ui_pk_x[i].sect <= 3)
""")
edit("""        if (s == 0) {
            for (i = 0; i < ui_pk_n; i++)
                if (!searching || av_stristr(ui_pk_e[i].name, ui_pk_filter))
                    ui_pk_row_add(0, i);
        } else {
            for (i = 0; i < ui_pk_nx; i++)
                if (ui_pk_x[i].sect == s)
                    ui_pk_row_add(1, i);
        }
""", """        if (!searching) {
            if (s == 0)
                for (i = 0; i < ui_pk_n; i++)
                    ui_pk_row_add(0, i);
            continue;
        }
        for (rk = 0; rk < UI_PK_NRANK; rk++) {  /* v110zu */
            if (s == 0)
                for (i = 0; i < ui_pk_n; i++)
                    if (ui_pk_media_kind(ui_pk_e[i].name, ui_pk_e[i].dir) == rk && ui_pk_listed_hit(&ui_pk_e[i]))
                        ui_pk_row_add(0, i);
            for (i = 0; i < ui_pk_nx; i++)
                if (ui_pk_x[i].sect == s && ui_pk_media_kind(ui_pk_x[i].name, ui_pk_x[i].dir) == rk)
                    ui_pk_row_add(1, i);
        }
""")

# ---- 4. the search: each kind has its own limit, so songs cannot crowd out videos ----
edit("#define UI_PK_MAXX  700", "#define UI_PK_MAXX  2000        /* v110zu: room for three kinds in four sections */")
edit("static int ui_pk_scan_on = 0, ui_pk_dirs_seen = 0, ui_pk_xc[4];",
     "static int ui_pk_scan_on = 0, ui_pk_dirs_seen = 0, ui_pk_xc[4][UI_PK_NRANK];")
edit("static const int ui_pk_xmax[4] = { 0, 250, 150, 250 };", "static const int ui_pk_xmax[4] = { 150, 250, 150, 250 };")
edit("""    int added = 0, add = !(q == 0 && job->depth == 0), sect = q + 1;
""", """    int added = 0, here = q == 0 && job->depth == 0, sect = here ? 0 : q + 1, rank;   /* v110zu */
""")
edit("""        if (!add || (!isdir && !isreg) || !av_stristr(de->d_name, ui_pk_filter))
            continue;
        if (!isdir && !ui_pk_all && !ui_pk_has_ext(de->d_name))
            continue;
        if (ui_pk_xc[sect] >= ui_pk_xmax[sect] || ui_pk_nx >= UI_PK_MAXX || ui_pk_dup(job->path, de->d_name))
            continue;
        if (stat(full, &st) == 0) {
""", """        if ((!isdir && !isreg) || !av_stristr(de->d_name, ui_pk_filter) || !ui_pk_hit(de->d_name, isdir))
            continue;
        rank = ui_pk_media_kind(de->d_name, isdir);
        /* the open folder's files are listed already, all but the subtitles the list leaves out */
        if (here && (rank != UI_PK_R_SUB || ui_pk_all || ui_pk_mode >= 3))
            continue;
        if (ui_pk_xc[sect][rank] >= ui_pk_xmax[sect] || ui_pk_nx >= UI_PK_MAXX || ui_pk_dup(job->path, de->d_name))
            continue;
        if (stat(full, &st) == 0 &&                     /* v110zu: a .ts file of program code is no video */
            (isdir || rank == UI_PK_R_SUB || rank == UI_PK_R_OTHER ||
             ui_tv_media_ok(full, strrchr(de->d_name, '.') + 1, st.st_size))) {
""")
edit("""            ui_pk_xc[sect]++;
""", """            ui_pk_xc[sect][rank]++;
""")

# ---- 5. a subtitle result loads on the video that plays ----
edit("""static void ui_pk_send(VideoState *is, char what, const char *path)
{
    struct stat st;

    (void)is;
""", """static void ui_pk_load_sub(VideoState *is, const char *path)     /* v110zu */
{
    if (is && ui_st_real_video(is)) {
        ui_st_drop(is, path);
        ui_pk_close(is);
    } else {
        snprintf(ui_pk_note, sizeof(ui_pk_note), "Subtitle files go to a video that is playing");
        ui_pk_note_until = av_gettime_relative() + 2500000;
    }
}

static void ui_pk_send(VideoState *is, char what, const char *path)
{
    struct stat st;

    (void)is;
""")
edit("""    if (ui_pk_ticked(NULL) > 0) {
        ui_pk_send_selected(is, ui_pk_mode == 2 ? 'a' : 'o');
        return;
    }
    if (ui_pk_mode == 2) {
""", """    if (ui_pk_ticked(NULL) > 0) {
        ui_pk_send_selected(is, ui_pk_mode == 2 ? 'a' : 'o');
        return;
    }
    if (e && ui_pk_is_sub(e->name, e->dir) && (ui_pk_touched || ui_pk_mode == 2)) {     /* v110zu */
        ui_pk_path_of(e, path, sizeof(path));
        ui_pk_load_sub(is, path);
        return;
    }
    if (ui_pk_mode == 2) {
""")
# not ticked, so "Play selected" and "Add to playlist" never take a subtitle
edit("""    if (!e || e->dir)
        return;
    e->sel = !e->sel;
""", """    if (!e || e->dir || ui_pk_is_sub(e->name, e->dir))
        return;
    e->sel = !e->sel;
""")
edit("""                if (e && !e->dir && !e->sel) {
""", """                if (e && !e->dir && !e->sel && !ui_pk_is_sub(e->name, e->dir)) {
""")
edit("""    } else {
        ui_pk_cm_item("Play now", UI_PK_A_PLAY);
        ui_pk_cm_item("Play next", UI_PK_A_NEXT);
""", """    } else if (ui_pk_is_sub(e->name, e->dir)) {         /* v110zu */
        ui_pk_cm_multi = 0;
        ui_pk_cm_item("Load subtitles", UI_PK_A_PLAY);
    } else {
        ui_pk_cm_item("Play now", UI_PK_A_PLAY);
        ui_pk_cm_item("Play next", UI_PK_A_NEXT);
""")
edit("""    } else if (act == UI_PK_A_PLAY) {
        ui_pk_send_path(is, 'o', ui_pk_cm_path);    /* v60 */
""", """    } else if (act == UI_PK_A_PLAY && ui_pk_cm_kind == 0 && (ui_pk_mode == 0 || ui_pk_mode == 2) &&
               ui_st_ext_ok(ui_pk_cm_path)) {       /* v110zu */
        ui_pk_load_sub(is, ui_pk_cm_path);
    } else if (act == UI_PK_A_PLAY) {
        ui_pk_send_path(is, 'o', ui_pk_cm_path);    /* v60 */
""")
edit("""            ui_pk_button(&L.ok, tmp, ui_pk_hbtn == 1, 1, nt > 0 || (ce && !ce->dir));
""", """            if (!nt && ce && ui_pk_is_sub(ce->name, ce->dir))  /* v110zu */
                snprintf(tmp, sizeof(tmp), "Load");
            ui_pk_button(&L.ok, tmp, ui_pk_hbtn == 1, 1, nt > 0 || (ce && !ce->dir));
""")
edit("""            if (nt > 1)
                snprintf(tmp, sizeof(tmp), "%s", "Play selected");
""", """            if (!nt && ch && ui_pk_is_sub(ch->name, ch->dir))   /* v110zu */
                snprintf(tmp, sizeof(tmp), "%s", "Load");
            else if (nt > 1)
                snprintf(tmp, sizeof(tmp), "%s", "Play selected");
""")

# ---- 6. the music icon in the picker: songs with no cover, in the grid and in the list ----
edit("""            if (!has) {
                ui_icon(e->dir ? UI_IC_FOLDER : UI_IC_FILE, box.x + box.w / 2 - 24,""", """            if (!has && !e->dir && ui_pk_media_kind(e->name, 0) == UI_PK_R_AUDIO) {     /* v110zu */
                ui_music_icon(box.x + (box.w - box.h) / 2, box.y, box.h);
            } else if (!has) {
                ui_icon(e->dir ? UI_IC_FOLDER : UI_IC_FILE, box.x + box.w / 2 - 24,""")
edit("""            if (selecting && !e->dir) {
                SDL_Rect b = { t.x + 8, t.y + 8, 18, 18 };
""", """            if (selecting && !e->dir && !ui_pk_is_sub(e->name, e->dir)) {
                SDL_Rect b = { t.x + 8, t.y + 8, 18, 18 };
""")
edit("""        if (selecting && !e->dir) {             /* a box to tick */""",
     """        if (selecting && !e->dir && !ui_pk_is_sub(e->name, e->dir)) {             /* a box to tick */""")
edit("""        ui_icon(e->dir ? UI_IC_FOLDER : UI_IC_FILE, tx + 8, cy, 18, 245, 245, 245, e->dir ? 255 : 190);
""", """        if (!e->dir && ui_pk_media_kind(e->name, 0) == UI_PK_R_AUDIO)        /* v110zu */
            ui_music_icon(tx + 5, cy - 12, 24);
        else
            ui_icon(e->dir ? UI_IC_FOLDER : UI_IC_FILE, tx + 8, cy, 18, 245, 245, 245, e->dir ? 255 : 190);
""")

# ---- 7. ReCap artist page: songs with no cover ----
edit("""        ui_icon(type, b.x + UI_RS(3), b.y + b.h / 2, UI_RC_BADGE - UI_RS(6), 245, 245, 245, 235);
    } else {""", """        ui_icon(type, b.x + UI_RS(3), b.y + b.h / 2, UI_RC_BADGE - UI_RS(6), 245, 245, 245, 235);
    } else if (!s->video && ui_rc_art_open >= 0) {      /* v110zu: an artist page */
        ui_music_icon(x, y, size);
    } else {""")

open(P, "w", encoding="utf-8").write(s)
print("v110zu applied")
