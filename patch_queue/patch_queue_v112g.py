#!/usr/bin/env python3
# v112g: folders come back to the file picker's search, listed last in each section, and only folders that hold media
# Needs v112f. Run from ~/build/ffmpeg-6.1.1.
import os
import sys

PATH = "fftools/ffplay.c"

if not os.path.isfile(PATH):
    sys.exit("FAILED: run this from ~/build/ffmpeg-6.1.1")
src = open(PATH, encoding="utf-8").read()
if "ui_pk_dir_media" in src:
    print("v112g is already applied: nothing changed")
    sys.exit(0)
if "not permitted. Run ffplay-custom-allow-mounting once" not in src:
    sys.exit("FAILED: apply v112f first")

edits = []                              # (name, old text, new text)


def edit(name, old, new):
    edits.append((name, old, new))


edit("room for four kinds in four sections",
     "#define UI_PK_MAXX  2000        /* v110zu: room for three kinds in four sections */",
     "#define UI_PK_MAXX  3200        /* v112g: room for four kinds in four sections */")

edit("each entry remembers whether its folder holds media",
     """    int64_t size;
    time_t mtime;
} UiPkEnt;
""",
     """    int64_t size;
    time_t mtime;
    int media;                                  /* v112g: a folder in a search: 0 = not looked at, 1 = holds media, -1 = none */
} UiPkEnt;
""")

edit("order comment",
     "/* v110zu: the order of search results: (folders, only when one is being chosen,) videos, songs, subtitles */",
     "/* v110zu: the order of search results: videos, songs, subtitles, then folders (v112g). Folders lead when one is being chosen */")

edit("folders may be results in Open Media and Add to Queue",
     """    if (isdir)
        return 0;
    if (ui_pk_mode >= 3)                        /* a subtitle or lyrics file is being chosen */""",
     """    if (isdir)
        return ui_pk_mode < 3;                  /* v112g: if it holds media: ui_pk_dir_media() */
    if (ui_pk_mode >= 3)                        /* a subtitle or lyrics file is being chosen */""")

edit("look inside a folder, and use it for the open folder's list",
     """static int ui_pk_listed_hit(const UiPkEnt *e)   /* v110zu: does this listed entry match the search? */
{
    const char *dot = strrchr(e->name, '.');

    if (!av_stristr(e->name, ui_pk_filter) || !ui_pk_hit(e->name, e->dir))
        return 0;
""",
     """/* v112g: does this folder itself hold a video or a song? Those are what "Play folder" plays, so folders inside it do not count */
static int ui_pk_dir_media(const char *path, const char *name)
{
    char full[PATH_MAX + 600];
    struct dirent *de;
    struct stat st;
    DIR *d;
    int found = 0;

    if (ui_tv_junk_dir(name) || !(d = opendir(path)))
        return 0;
    while (!found && (de = readdir(d))) {
        if (de->d_name[0] == '.' || de->d_type == DT_DIR || !is_media_file(de->d_name))
            continue;
        snprintf(full, sizeof(full), "%s/%s", path, de->d_name);
        found = stat(full, &st) == 0 && S_ISREG(st.st_mode) &&
                ui_tv_media_ok(full, strrchr(de->d_name, '.') + 1, st.st_size);
    }
    closedir(d);
    return found;
}

static int ui_pk_listed_hit(const UiPkEnt *e)   /* v110zu: does this listed entry match the search? */
{
    const char *dot = strrchr(e->name, '.');

    if (!av_stristr(e->name, ui_pk_filter) || !ui_pk_hit(e->name, e->dir))
        return 0;
    if (e->dir && ui_pk_mode < 3) {             /* v112g: looked at once, then remembered */
        if (!e->media) {
            char path[PATH_MAX + 300];

            ui_pk_path_of(e, path, sizeof(path));
            ((UiPkEnt *)e)->media = ui_pk_dir_media(path, e->name) ? 1 : -1;
        }
        return e->media > 0;
    }
""")

edit("a counter for the order",
     """    int keep_sect = -1, i, s, rk, c[4] = { 0, 0, 0, 0 }, searching = ui_pk_filter[0] != 0;
""",
     """    int keep_sect = -1, i, s, k, rk, c[4] = { 0, 0, 0, 0 }, searching = ui_pk_filter[0] != 0;
    static const int order[2][UI_PK_NRANK] = {  /* v112g: [1] = a folder is being chosen for listening activity */
        { UI_PK_R_VIDEO, UI_PK_R_AUDIO, UI_PK_R_SUB, UI_PK_R_OTHER, UI_PK_R_DIR },
        { UI_PK_R_DIR, UI_PK_R_VIDEO, UI_PK_R_AUDIO, UI_PK_R_SUB, UI_PK_R_OTHER },
    };
""")

edit("folders last in every section",
     """        for (rk = 0; rk < UI_PK_NRANK; rk++) {  /* v110zu */
""",
     """        for (k = 0; k < UI_PK_NRANK; k++) {     /* v110zu */
            rk = order[ui_pk_mode == 5][k];
""")

edit("folders found below, above and elsewhere must hold media",
     """        if (ui_pk_xc[sect][rank] >= ui_pk_xmax[sect] || ui_pk_nx >= UI_PK_MAXX || ui_pk_dup(job->path, de->d_name))
            continue;
""",
     """        if (ui_pk_xc[sect][rank] >= ui_pk_xmax[sect] || ui_pk_nx >= UI_PK_MAXX || ui_pk_dup(job->path, de->d_name))
            continue;
        if (isdir && ui_pk_mode < 3 &&          /* v112g: not the open folder, and only one that holds media */
            (!strcmp(full, ui_pk_dir) || !ui_pk_dir_media(full, de->d_name)))
            continue;
""")

for name, old, new in edits:
    n = src.count(old)
    if n != 1:
        sys.exit("FAILED: %s - matched %d times, expected 1. Nothing written." % (name, n))
    src = src.replace(old, new)
    print("ok:", name)
open(PATH, "w", encoding="utf-8").write(src)
print("v112g applied: %d edits" % len(edits))
