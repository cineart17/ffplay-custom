#!/usr/bin/env python3
"""v108e: ReCap marks, folders list, Open ReCap, channel cards, Song on repeat, thumbnail icons, named sizes.
Run from ~/build/ffmpeg-6.1.1 (works on the v108d source)."""
import sys

F = "fftools/ffplay.c"
s = open(F, encoding="utf-8").read()
if "v108e" in s:
    print("Already applied")
    sys.exit(0)
if "v108d" not in s:
    sys.exit("This source is not v108d; nothing was changed")


def edit(name, old, new):
    global s
    n = s.count(old)
    if n != 1:
        sys.exit("FAILED: %s (found %d times); nothing was changed" % (name, n))
    s = s.replace(old, new)
    print("ok:", name)


def between(name, start, end, new):
    """replace from start up to (not including) end"""
    global s
    if s.count(start) != 1 or s.count(end) != 1 or s.index(start) > s.index(end):
        sys.exit("FAILED: %s; nothing was changed" % name)
    s = s[:s.index(start)] + new + s[s.index(end):]
    print("ok:", name)


edit("marks: the file and the lookups", "static void ui_rc_flush_all(void);              /* v108 */\n",
r'''static void ui_rc_flush_all(void);              /* v108 */

/* ----- v108e: ReCap marks, set by hand, in ~/.config/ffplay-custom/recap_marks.tsv: D or F, 1 or 0, path ----- */
#define UI_RC_MARKS 256
static struct { char *path; int dir, val; } ui_rc_mk[UI_RC_MARKS];
static int ui_rc_nmk, ui_rc_mk_loaded;
static int ui_rc_is_music(const char *path);

static void ui_rc_mk_file(char *out, size_t size)
{
    const char *home = getenv("HOME");

    snprintf(out, size, "%s/.config/ffplay-custom/recap_marks.tsv", home ? home : "/tmp");
}

static void ui_rc_mk_load(void)
{
    char name[PATH_MAX + 64], line[PATH_MAX + 32];
    FILE *f;

    if (ui_rc_mk_loaded)
        return;
    ui_rc_mk_loaded = 1;
    ui_rc_mk_file(name, sizeof(name));
    if (!(f = fopen(name, "r")))
        return;
    while (ui_rc_nmk < UI_RC_MARKS && fgets(line, sizeof(line), f)) {
        line[strcspn(line, "\n")] = 0;
        if (strlen(line) < 5 || (line[0] != 'D' && line[0] != 'F') || line[1] != '\t' || line[3] != '\t')
            continue;
        if (!(ui_rc_mk[ui_rc_nmk].path = strdup(line + 4)))
            break;
        ui_rc_mk[ui_rc_nmk].dir = line[0] == 'D';
        ui_rc_mk[ui_rc_nmk++].val = line[2] == '1';
    }
    fclose(f);
}

static void ui_rc_mk_write(void)
{
    char name[PATH_MAX + 64], tmp[PATH_MAX + 80];
    FILE *f;
    int i, ok;

    ui_rc_mk_file(name, sizeof(name));
    snprintf(tmp, sizeof(tmp), "%s.tmp", name);
    if (!(f = fopen(tmp, "w")))
        return;
    for (i = 0; i < ui_rc_nmk; i++)
        fprintf(f, "%c\t%d\t%s\n", ui_rc_mk[i].dir ? 'D' : 'F', ui_rc_mk[i].val, ui_rc_mk[i].path);
    ok = !ferror(f);
    ok &= !fclose(f);
    if (!ok || rename(tmp, name))
        remove(tmp);
}

/* what the marks say about a full path: its own mark, else the nearest marked folder above it; -1 = nothing */
static int ui_rc_mark(const char *path)
{
    size_t best = 0, l;
    int i, val = -1;

    ui_rc_mk_load();
    for (i = 0; i < ui_rc_nmk; i++) {
        l = strlen(ui_rc_mk[i].path);
        if (!strcmp(path, ui_rc_mk[i].path))
            return ui_rc_mk[i].val;
        if (ui_rc_mk[i].dir && l >= best && !strncmp(path, ui_rc_mk[i].path, l) &&
            (path[l] == '/' || ui_rc_mk[i].path[l - 1] == '/')) {
            best = l;
            val = ui_rc_mk[i].val;
        }
    }
    return val;
}

static void ui_rc_mk_set(const char *path, int dir, int val)    /* val -1 = take the mark away */
{
    int i;

    ui_rc_mk_load();
    if (strpbrk(path, "\t\n\r"))
        return;
    for (i = 0; i < ui_rc_nmk && strcmp(ui_rc_mk[i].path, path); i++);
    if (val < 0) {
        if (i == ui_rc_nmk)
            return;
        free(ui_rc_mk[i].path);
        memmove(&ui_rc_mk[i], &ui_rc_mk[i + 1], (--ui_rc_nmk - i) * sizeof(ui_rc_mk[0]));
    } else {
        if (i == ui_rc_nmk) {
            if (i == UI_RC_MARKS || !(ui_rc_mk[i].path = strdup(path)))
                return;
            ui_rc_nmk++;
        }
        ui_rc_mk[i].dir = dir;
        ui_rc_mk[i].val = val;
    }
    ui_rc_mk_write();
}

/* "Count in ReCap" / "Don't count": keep a mark only when the rules would say otherwise without it */
static void ui_rc_mk_want(const char *path, int dir, int want)
{
    ui_rc_mk_set(path, dir, -1);
    if ((dir ? ui_rc_mark(path) == 1 : ui_rc_is_music(path)) != want)
        ui_rc_mk_set(path, dir, want);
}
''')

# ----- Preferences rows -----
edit("settings: two new rows",
     '      "Record listening history", SC_GENERAL, 37 },\n',
     '      "Record listening history", SC_GENERAL, 37 },\n'
     '    { "recap_folders", ST_BOOL, &cfg_privacy_button, 0, 0, 1, 0, NULL, "Folders that count", SC_GENERAL, 39 },\n'
     '    { "recap_open", ST_BOOL, &cfg_privacy_button, 0, 0, 1, 0, NULL, "Open ReCap", SC_GENERAL, 40 },\n')
edit("row count", "#define UI_PREF_ROWS 39 ", "#define UI_PREF_ROWS 41 ")
edit("row names", '[38] = "Listening history"\n};', '[38] = "Listening history",\n    [39] = "Folders that count", [40] = "Open ReCap"\n};')
edit("row hints", '[38] = "Erases the listening history that ReCap uses."\n',
     '[38] = "Erases the listening history that ReCap uses.",\n'
     '    [39] = "Videos in these folders count as music in ReCap.",\n'
     '    [40] = "Shows what you played. Ctrl+R does the same."\n')
edit("row search words", '    [38] = "recap clear listening history privacy erase",\n',
     '    [38] = "recap clear listening history privacy erase",\n'
     '    [39] = "recap folders that count music video add remove",\n'
     '    [40] = "recap open show statistics summary listening",\n')
edit("row icons", "[37] = UI_IC_CLOCK, [38] = UI_IC_TRASH\n", "[37] = UI_IC_CLOCK, [38] = UI_IC_TRASH, [39] = UI_IC_FOLDER, [40] = UI_IC_RECAP\n")
edit("row buttons",
     '    case 39:\n    case 35:                                    /* v103z9: the Clear buttons */\n',
     '    case 40:                                    /* v108e: Folders that count */\n'
     '    case 41:                                    /* v108e: Open ReCap */\n'
     '        snprintf(store[0], 20, "%s", row == 40 ? "Edit" : "Open");\n'
     '        n = 1;\n'
     '        break;\n'
     '    case 39:\n    case 35:                                    /* v103z9: the Clear buttons */\n')
edit("row actions", "    case 39: ui_privacy_clear(3); break;\n",
     "    case 39: ui_privacy_clear(3); break;\n"
     "    case 40: ui_fn_open(3); break;                  /* v108e: the folders list */\n"
     "    case 41: ui_rc_toggle(); break;                 /* v108e */\n")
edit("button track", "|| (i >= 34 && i <= 36))) {", "|| (i >= 34 && i <= 36) || i >= 39)) {")

# ----- the folders card (the font list's card, mode 3) -----
edit("folders card: open", "    ui_fn_load();\n    ui_fn_mode = mode;\n",
     "    if (mode != 3)                              /* v108e: 3 = Folders that count */\n        ui_fn_load();\n    ui_fn_mode = mode;\n")
edit("folders card: drawing", "static void ui_fn_draw(void)\n{\n",
r'''#define UI_RC_FX 36                     /* v108e: the Remove cross of a folder row */

static void ui_rc_folders_draw(const SDL_Rect *q, const SDL_Rect *l, double dt)
{
    static double nud[UI_RC_MARKS + 1];
    const char *home = getenv("HOME");
    size_t hl = home ? strlen(home) : 0;
    int i, rows;

    ui_rc_mk_load();
    ui_icon(UI_IC_CHEV_L, q->x + UI_FN_MG + 8, q->y + UI_FN_HEAD / 2, 20, 245, 245, 245, 230);
    ui_label(q->x + UI_FN_MG + 30, q->y + UI_FN_HEAD / 2, "Folders that count", 20, 245, 245, 245, 255);
    for (i = 0, rows = 1; i < ui_rc_nmk; i++)
        rows += ui_rc_mk[i].dir;
    ui_fn_off = av_clip(ui_fn_off, 0, FFMAX(rows * UI_FN_ROW - l->h, 0));
    SDL_RenderSetClipRect(renderer, l);
    for (i = -1, rows = 0; i < ui_rc_nmk; i++) {
        int y = l->y + rows * UI_FN_ROW - ui_fn_off, cy = y + UI_FN_ROW / 2, hot, x;
        char t[PATH_MAX + 32];
        const char *p;

        if (i >= 0 && !ui_rc_mk[i].dir)
            continue;
        rows++;
        if (y + UI_FN_ROW < l->y || y > l->y + l->h)
            continue;
        hot = ui_prefs_mx >= l->x && ui_prefs_mx < l->x + l->w && ui_prefs_my >= FFMAX(y, l->y) &&
              ui_prefs_my < FFMIN(y + UI_FN_ROW, l->y + l->h);
        x = l->x + UI_FN_MG + ui_nudge(&nud[i + 1], hot, dt);
        ui_icon(i < 0 ? UI_IC_PLUS : UI_IC_FOLDER, x + 8, cy, 16, 245, 245, 245, hot ? 255 : 170);
        if (i < 0) {
            ui_label(x + 30, cy, "Add folder", UI_FN_PX, 245, 245, 245, 255);
            continue;
        }
        p = ui_rc_mk[i].path;
        if (hl > 1 && !strncmp(p, home, hl) && p[hl] == '/')
            snprintf(t, sizeof(t), "~%s", p + hl);
        else
            snprintf(t, sizeof(t), "%s", p);
        if (!ui_rc_mk[i].val)
            av_strlcat(t, "  (not counted)", sizeof(t));
        ui_fit_text(t, UI_FN_PX, FFMAX(l->w - 2 * UI_FN_MG - 30 - UI_RC_FX, 40));
        ui_label(x + 30, cy, t, UI_FN_PX, 245, 245, 245, hot ? 255 : 220);
        ui_icon(UI_IC_X, l->x + l->w - UI_FN_MG - UI_RC_FX / 2, cy, 16, 245, 245, 245, hot ? 255 : 120);
    }
    SDL_RenderSetClipRect(renderer, NULL);
}

static void ui_rc_folders_click(int x, int y, const SDL_Rect *l)
{
    int row = (y - l->y + ui_fn_off) / UI_FN_ROW, i;

    if (row == 0) {                             /* Add folder: the picker takes over */
        ui_fn_close();
        ui_panel_toggle(ui_theme_mode);
        ui_pk_start(5);
        return;
    }
    if (x < l->x + l->w - UI_FN_MG - UI_RC_FX)
        return;                                 /* only the cross removes */
    for (i = 0; i < ui_rc_nmk; i++)
        if (ui_rc_mk[i].dir && !--row) {
            ui_rc_mk_set(ui_rc_mk[i].path, 1, -1);
            return;
        }
}

static void ui_fn_draw(void)
{
''')
edit("folders card: draw it", "        ui_rr_line(&q, (int)(28 * ui_round_k() + 0.5), 85);\n    }\n    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);\n    ui_icon(UI_IC_CHEV_L, q.x + UI_FN_MG + 8,",
     "        ui_rr_line(&q, (int)(28 * ui_round_k() + 0.5), 85);\n    }\n    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);\n"
     "    if (ui_fn_mode == 3) {                      /* v108e */\n        ui_rc_folders_draw(&q, &l, dt);\n        return;\n    }\n"
     "    ui_icon(UI_IC_CHEV_L, q.x + UI_FN_MG + 8,")
edit("folders card: clicks",
     "                ui_fn_close();\n        } else if (y < l.y) {\n",
     "                ui_fn_close();\n"
     "        } else if (ui_fn_mode == 3) {                   /* v108e */\n"
     "            if (y >= l.y && y < l.y + l.h)\n"
     "                ui_rc_folders_click(x, y, &l);\n"
     "        } else if (y < l.y) {\n")
edit("folders card: declarations", "static SDL_Rect ui_fn_rect(const SDL_Rect *p, int wh)\n",
     "static void ui_panel_toggle(int theme);\nstatic SDL_Rect ui_fn_rect(const SDL_Rect *p, int wh)\n")

# ----- the picker: choose a folder (mode 5), and the folder menu -----
edit("picker: mode 5", "item >= 2 && item <= 4 ? item : 0;", "item >= 2 && item <= 5 ? item : 0;     /* v108e: 5 = a folder for ReCap */")
edit("picker: title", 'return ui_pk_mode == 4 ? "Load lyrics file"',
     'return ui_pk_mode == 5 ? "Add folder" : ui_pk_mode == 4 ? "Load lyrics file"')
edit("picker: add the folder", "    if (ui_pk_mode >= 3) {                      /* v100g: a subtitle file is loaded, never queued */\n",
r'''    if (ui_pk_mode == 5) {                      /* v108e: the chosen folder, or the one you are in */
        char full[PATH_MAX + 1];

        if (e && e->dir && ui_pk_touched)
            ui_pk_path_of(e, path, sizeof(path));
        else
            snprintf(path, sizeof(path), "%s", ui_pk_dir);
        if (realpath(path, full)) {
            ui_rc_mk_set(full, 1, 1);
            ui_apl_say("Folder added to ReCap");
        }
        ui_pk_close(is);
        return;
    }
    if (ui_pk_mode >= 3) {                      /* v100g: a subtitle file is loaded, never queued */
''')
edit("picker: the button", "        if (ui_pk_mode == 2) {\n            snprintf(tmp, sizeof(tmp), \"%s\", ui_pk_pl[0] ? (wide",
     "        if (ui_pk_mode == 5) {                  /* v108e */\n"
     "            ui_pk_button(&L.ok, \"Add folder\", ui_pk_hbtn == 1, 1, 1);\n"
     "        } else if (ui_pk_mode == 2) {\n            snprintf(tmp, sizeof(tmp), \"%s\", ui_pk_pl[0] ? (wide")
edit("picker: no row menu in mode 5", "    UiPkEnt *e = ui_pk_ent(row);\n\n    if (!e)\n        return;\n    ui_pk_path_of(e, ui_pk_cm_path,",
     "    UiPkEnt *e = ui_pk_ent(row);\n\n    if (!e || ui_pk_mode == 5)\n        return;\n    ui_pk_path_of(e, ui_pk_cm_path,")
edit("picker menu: numbers", "UI_PK_A_PLREN, UI_PK_A_SORT = 10 };", "UI_PK_A_PLREN, UI_PK_A_SORT = 10, UI_PK_A_RCON = 20, UI_PK_A_RCOFF };")
edit("picker menu: room", "static int ui_pk_cm_act[6];\nstatic char ui_pk_cm_lab[6][32],", "static int ui_pk_cm_act[7];\nstatic char ui_pk_cm_lab[7][32],")
edit("picker menu: room for nudges", "static double nud_v[6];                     /* v102d: the nudge of the rows */",
     "static double nud_v[7];                     /* v102d: the nudge of the rows */")
edit("picker menu: folder item", '        ui_pk_cm_item("Add folder to playlist", UI_PK_A_PL);\n',
r'''        ui_pk_cm_item("Add folder to playlist", UI_PK_A_PL);
        {                                       /* v108e */
            char full[PATH_MAX + 1];
            int on = realpath(ui_pk_cm_path, full) && ui_rc_mark(full) == 1;

            ui_pk_cm_item(on ? "Don't count in ReCap" : "Count in ReCap", on ? UI_PK_A_RCOFF : UI_PK_A_RCON);
        }
''')
edit("picker menu: do it", "    ui_pk_cm_open = 0;\n    if (act >= UI_PK_A_SORT) {\n",
r'''    ui_pk_cm_open = 0;
    if (act == UI_PK_A_RCON || act == UI_PK_A_RCOFF) {      /* v108e */
        char full[PATH_MAX + 1];

        if (realpath(ui_pk_cm_path, full)) {
            ui_rc_mk_want(full, 1, act == UI_PK_A_RCON);
            snprintf(ui_pk_note, sizeof(ui_pk_note), act == UI_PK_A_RCON ? "Counts in ReCap: %.100s" : "Not counted in ReCap: %.100s",
                     ui_pk_cm_nm);
            ui_pk_note_until = av_gettime_relative() + 2500000;
        }
        return;
    }
    if (act >= UI_PK_A_SORT) {
''')
edit("picker menu: icon", "    case UI_PK_A_PLDEL:\n        return UI_IC_TRASH;\n",
     "    case UI_PK_A_PLDEL:\n        return UI_IC_TRASH;\n    case UI_PK_A_RCON:\n    case UI_PK_A_RCOFF:\n        return UI_IC_RECAP;\n")

# ----- large tile menu -----
edit("tile menu: labels", "ui_tvc_label[14] =", "ui_tvc_label[16] =")
edit("tile menu: label text", '"Show in Files", "Copy file path", "Play" };',
     '"Show in Files", "Copy file path", "Play",\n    "Count in ReCap", "Don\'t count in ReCap" };')
edit("tile menu: icons", "ui_tvc_icon[14] =", "ui_tvc_icon[16] =")
edit("tile menu: icon list", "UI_IC_COPY, UI_IC_T_PLAY };    /* v102c */", "UI_IC_COPY, UI_IC_T_PLAY,\n    UI_IC_RECAP, UI_IC_RECAP };    /* v102c */")
edit("tile menu: do it", "    case 11: {                                  /* v106, v107: Show in Files: the file is selected */\n",
r'''    case 14:                                    /* v108e: Count in ReCap, Don't count */
    case 15: {
        char full[PATH_MAX + 1];

        if (realpath(path, full)) {
            ui_rc_mk_want(full, 0, act == 14);
            ui_apl_say(act == 14 ? "Counts in ReCap" : "Not counted in ReCap");
        }
        break;
    }
    case 11: {                                  /* v106, v107: Show in Files: the file is selected */
''')
edit("tile menu: add it", "        ui_tvc_act[n++] = 12;                   /* Copy file path */\n",
r'''        ui_tvc_act[n++] = 12;                   /* Copy file path */
        {                                       /* v108e */
            char full[PATH_MAX + 1];

            if (!strstr(p, "://") && realpath(p, full))
                ui_tvc_act[n++] = ui_rc_is_music(full) ? 15 : 14;
        }
''')

# ----- credits, counting, the screen -----
edit("credit: a mark wins", "    r->path = av_strdup(c[1]);\n    snprintf(title,",
     "    {                                           /* v108e: a mark set by hand always wins */\n"
     "        int mark = ui_rc_mark(c[1]);\n\n"
     "        if (mark >= 0)\n            r->music = mark;\n    }\n"
     "    r->path = av_strdup(c[1]);\n    snprintf(title,")
edit("songs know what they are", "    int plays, video;\n    double secs;\n} UiRcTop;\n",
     "    int plays, video;\n    int other;                          /* v108e: songs: not music (a video of a channel) */\n    double secs;\n} UiRcTop;\n")
edit("channel list", "static int ui_rc_nsong, ui_rc_nart, ui_rc_plays, ui_rc_per = 1, ui_rc_all;\n",
     "static int ui_rc_nsong, ui_rc_nart, ui_rc_plays, ui_rc_per = 1, ui_rc_all;\n"
     "static UiRcTop ui_rc_ch[UI_RC_MAX];             /* v108e: channels */\n"
     "static int ui_rc_nch, ui_rc_views, ui_rc_open_ch;   /* views are part of ui_rc_plays; open_ch: the open page is a channel's */\n")
between("count channels", "    ui_rc_plays++;\n    if (!r->music) {\n", "    av_strlcpy(first, r->mains, FFMIN(sizeof(first), strcspn(r->mains, \";\") + 1));\n    snprintf(song,",
r'''    ui_rc_plays++;
    if (!r->music) {                            /* v108e: a title belongs to its channel */
        ui_rc_views++;
        snprintf(song, sizeof(song), "%s  %s", r->title, r->channel);
        if ((si = ui_rc_add(ui_rc_song, &ui_rc_nsong, song, r->secs, r->when)) >= 0) {
            ui_rc_song_info(si, r->title, r->channel, r->path, r->video, r->when);
            ui_rc_song[si].other = 1;
            ui_rc_song_artist(si, r->channel, 1);
        }
        ui_rc_add(ui_rc_ch, &ui_rc_nch, r->channel, r->secs, r->when);
        return;
    }
''')
edit("load: reset", "    ui_rc_nsong = ui_rc_nart = ui_rc_plays = ui_rc_nrecent = 0;\n",
     "    ui_rc_nsong = ui_rc_nart = ui_rc_plays = ui_rc_nrecent = 0;\n    ui_rc_nch = ui_rc_views = ui_rc_open_ch = 0;\n")
edit("load: rank songs, artists and channels", "    qsort(ui_rc_song, ui_rc_nsong, sizeof(UiRcTop), ui_rc_cmp);\n",
     "    qsort(ui_rc_song, ui_rc_nsong, sizeof(UiRcTop), ui_rc_cmp);\n"
     "    qsort(ui_rc_art, ui_rc_nart, sizeof(UiRcTop), ui_rc_cmp);\n"
     "    qsort(ui_rc_ch, ui_rc_nch, sizeof(UiRcTop), ui_rc_cmp);\n")
edit("is it music", "static void ui_rc_load(void)\n{\n",
r'''/* v108e: would this file count as music now? A mark, else what is known of it while it plays. */
static int ui_rc_is_music(const char *path)
{
    int i, n = 0, cap = 0, music = ui_rc_mark(path);
    char line[PATH_MAX + 1200];
    UiRcCred *r = NULL;

    for (i = 0; music < 0 && i < UI_TAB_MAX; i++)
        if (ui_rc[i].ready && !strcmp(ui_rc[i].path, path)) {
            ui_rc_line(&ui_rc[i], line, sizeof(line));
            ui_rc_take(line, &r, &n, &cap);
            if (n) {
                music = r->music;
                av_free(r->path);
                av_free(r->title);
                av_free(r->mains);
                av_free(r->feats);
                av_free(r->channel);
            }
            av_free(r);
            break;
        }
    return music > 0;
}

static void ui_rc_load(void)
{
''')

between("sizes and kinds", "#define UI_RC_RECENT 16\n", "typedef struct { SDL_Rect r; int kind, idx; } UiRcHit;",
r'''/* v108e: every size of the screen is here (UI scale will pick them up) */
#define UI_RC_RECENT   16
#define UI_RC_TILE     96               /* a Recently played tile */
#define UI_RC_GAP      16
#define UI_RC_LINE     46               /* a two-line song row */
#define UI_RC_CARDW    200
#define UI_RC_CARDH    118
#define UI_RC_CARDS    6                /* cards before "See all" */
#define UI_RC_HEAD     92               /* title and the period row: they do not scroll */
#define UI_RC_HITS     4400
#define UI_RC_EDGE     6                /* the panel from the window's edges */
#define UI_RC_RAD      28               /* its corners */
#define UI_RC_PX_TITLE 30
#define UI_RC_PX_BIG   24               /* the headline and a page's name */
#define UI_RC_PX_SUM   20
#define UI_RC_PX_SEC   18               /* section titles */
#define UI_RC_PX_WORD  16
#define UI_RC_PX_ROW   15
#define UI_RC_PX_NUM   14
#define UI_RC_PX_SUB   13
#define UI_RC_PX_SMALL 12
#define UI_RC_HERO     96               /* the cover of Song on repeat */
#define UI_RC_ROWPIC   36
#define UI_RC_RANKW    30               /* room for the rank of a row */
#define UI_RC_TEXTX    78               /* where a row's text starts */
#define UI_RC_ROWEND   170              /* room a row leaves for the rank, the cover and the count */
#define UI_RC_CARDPAD  12
#define UI_RC_CARDPIC  40
#define UI_RC_CARDSTEP 46
#define UI_RC_BADGE    16               /* the music or video mark on a cover */
#define UI_RC_SECGAP   22               /* between sections */
enum { UI_RC_H_CLOSE, UI_RC_H_BACK, UI_RC_H_PER, UI_RC_H_ALL, UI_RC_H_SONG, UI_RC_H_ART, UI_RC_H_MORE, UI_RC_H_CH, UI_RC_H_CHMORE };
''')
edit("see all channels", "static int ui_rc_nhit, ui_rc_scroll,", "static int ui_rc_chmore;\nstatic int ui_rc_nhit, ui_rc_scroll,")
edit("declaration moved", "static void ui_tab_card(const SDL_Rect *t);\nstatic void ui_panel_toggle(int theme);\n\ntypedef struct { double a, b; } UiRcSpan;",
     "static void ui_tab_card(const SDL_Rect *t);\n\ntypedef struct { double a, b; } UiRcSpan;")

between("the screen", "/* no cover saved yet: a coloured tile with the icon */\n", "static void ui_rc_toggle(void)\n{\n    if (!ui_rc_on && ui_pk_open)",
r'''static const char *ui_rc_unit(int other, int n)
{
    return other ? (n == 1 ? "view" : "views") : (n == 1 ? "play" : "plays");
}

/* the cover with its music or video mark; no cover saved yet: a coloured tile with the icon */
static void ui_rc_tile(int x, int y, int size, const UiRcTop *s)
{
    static const Uint8 col[6][3] = { { 150, 60, 100 }, { 70, 90, 160 }, { 50, 120, 110 }, { 150, 100, 50 }, { 100, 70, 150 }, { 130, 60, 60 } };
    SDL_Rect r = { x, y, size, size };
    unsigned h = 0;
    int i, ic = size / 2, ink = ui_ink_dark, type = s->video ? UI_IC_VIDEO : UI_IC_MUSIC;

    for (i = 0; s->key[i]; i++)
        h = h * 31 + (unsigned char)s->key[i];
    h %= 6;
    ui_ink_dark = 0;                            /* v108e: white on a picture, on light glass too */
    if (ui_rc_art_draw(s->path, &r)) {          /* v108c */
        SDL_Rect b = { x + 3, y + size - UI_RC_BADGE - 3, UI_RC_BADGE, UI_RC_BADGE };

        SDL_SetRenderDrawColor(renderer, 0, 0, 0, 170);
        ui_pill(&b);
        ui_icon(type, b.x + 3, b.y + b.h / 2, UI_RC_BADGE - 6, 245, 245, 245, 235);
    } else {
        SDL_SetRenderDrawColor(renderer, col[h][0], col[h][1], col[h][2], 220);
        ui_tab_card(&r);
        ui_icon(type, x + (size - ic) / 2, y + size / 2, ic, 245, 245, 245, 220);
    }
    ui_ink_dark = ink;
}

static void ui_rc_row(int x, int y, int w, int rank, int si, int featured)
{
    const UiRcTop *s = &ui_rc_song[si];
    char t[320];
    int hot, nud, cy = y + UI_RC_LINE / 2;

    if (y + UI_RC_LINE < ui_rc_body.y || y > ui_rc_body.y + ui_rc_body.h)
        return;
    nud = ui_rc_spot(x, y, w, UI_RC_LINE, UI_RC_H_SONG, si, &hot);
    snprintf(t, sizeof(t), "%d", rank);
    ui_label(x + nud, cy, t, UI_RC_PX_NUM, 245, 245, 245, 140);
    ui_rc_tile(x + UI_RC_RANKW + nud, cy - UI_RC_ROWPIC / 2, UI_RC_ROWPIC, s);
    ui_rc_text(x + UI_RC_TEXTX + nud, cy - 9, s->name, UI_RC_PX_ROW, w - UI_RC_ROWEND, hot ? 255 : 235);
    snprintf(t, sizeof(t), "%s%s", featured ? "Featured  \xc2\xb7  " : "", s->by);
    ui_rc_text(x + UI_RC_TEXTX + nud, cy + 10, t, UI_RC_PX_SUB, w - UI_RC_ROWEND, 140);
    snprintf(t, sizeof(t), "%d %s", s->plays, ui_rc_unit(s->other, s->plays));
    ui_label(x + w - ui_text_width(t, UI_RC_PX_NUM), cy, t, UI_RC_PX_NUM, 245, 245, 245, 150);
}

static int ui_rc_has(const UiRcTop *song, const char *art_key, int main_only)
{
    char one[260];

    snprintf(one, sizeof(one), ";%.255s;", art_key);
    return strstr(main_only ? song->main : song->all, one) != NULL;
}

/* an artist's card, or a channel's (ch) */
static void ui_rc_card(int x, int y, int w, int ai, int ch)
{
    const UiRcTop *a = ch ? &ui_rc_ch[ai] : &ui_rc_art[ai];
    SDL_Rect r = { x, y, w, UI_RC_CARDH };
    char t[64];
    int i, hot, nud, songs = 0, px = x + UI_RC_CARDPAD, fit = av_clip((w - 2 * UI_RC_CARDPAD - 30) / UI_RC_CARDSTEP, 1, 3);

    if (y + UI_RC_CARDH < ui_rc_body.y || y > ui_rc_body.y + ui_rc_body.h)
        return;
    nud = ui_rc_spot(x, y, w, UI_RC_CARDH, ch ? UI_RC_H_CH : UI_RC_H_ART, ai, &hot);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 24);
    ui_tab_card(&r);
    ui_rc_text(px + nud, y + 20, a->name, UI_RC_PX_WORD, w - 2 * UI_RC_CARDPAD, hot ? 255 : 235);
    for (i = 0; i < ui_rc_nsong; i++)
        if (ui_rc_song[i].other == ch && ui_rc_has(&ui_rc_song[i], a->key, 0)) {
            if (songs < fit)
                ui_rc_tile(px + nud + songs * UI_RC_CARDSTEP, y + 38, UI_RC_CARDPIC, &ui_rc_song[i]);
            songs++;
        }
    if (songs > fit) {
        snprintf(t, sizeof(t), "+%d", songs - fit);
        ui_label(px + nud + fit * UI_RC_CARDSTEP, y + 58, t, UI_RC_PX_NUM, 245, 245, 245, 170);
    }
    snprintf(t, sizeof(t), "%d %s", a->plays, ui_rc_unit(ch, a->plays));
    ui_label(px + nud, y + UI_RC_CARDH - 18, t, UI_RC_PX_SUB, 245, 245, 245, 140);
}

/* a titled grid of cards with "See all"; returns the y below it */
static int ui_rc_grid(int x, int y, int w, const char *title, int n, int more, int more_kind, int ch)
{
    int cols = FFMAX((w + UI_RC_GAP) / (UI_RC_CARDW + UI_RC_GAP), 1), cardw = (w - (cols - 1) * UI_RC_GAP) / cols;
    int i, shown = more ? n : FFMIN(n, UI_RC_CARDS);

    ui_label(x, y, title, UI_RC_PX_SEC, 245, 245, 245, 255);
    if (n > UI_RC_CARDS) {
        const char *word = more ? "Show less" : "See all";

        ui_rc_word(x + w - ui_text_width(word, UI_RC_PX_WORD) - 6, y, word, 0, more_kind, 0);
    }
    y += 20;
    for (i = 0; i < shown; i++)
        ui_rc_card(x + (i % cols) * (cardw + UI_RC_GAP), y + (i / cols) * (UI_RC_CARDH + UI_RC_GAP), cardw, i, ch);
    return y + ((shown + cols - 1) / cols) * (UI_RC_CARDH + UI_RC_GAP) + UI_RC_SECGAP;
}

/* "Song on repeat": the top song, if it was played more than once; returns the y below it */
static int ui_rc_hero(int x, int y, int w)
{
    static const char *const when[4] = { "in the last 7 days", "in the last 30 days", "in the last year", "since ReCap started" };
    char t[320];
    int i, hot, nud, tx = x + UI_RC_HERO + 20, tw = w - UI_RC_HERO - 20, cy = y + UI_RC_HERO / 2;

    for (i = 0; i < ui_rc_nsong && ui_rc_song[i].other; i++);
    if (i == ui_rc_nsong || ui_rc_song[i].plays < 2)
        return y;
    nud = ui_rc_spot(x, y, w, UI_RC_HERO, UI_RC_H_SONG, i, &hot);
    ui_rc_tile(x, y - nud / 2, UI_RC_HERO, &ui_rc_song[i]);
    av_strlcpy(t, ui_rc_song[i].name, sizeof(t));
    ui_fit_text(t, UI_RC_PX_BIG, tw);
    ui_label(tx + nud, cy - 20, t, UI_RC_PX_BIG, av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255),
             av_clip(cfg_bar_b + 40, 0, 255), 255);
    snprintf(t, sizeof(t), "was on repeat %s.", when[ui_rc_per]);
    ui_rc_text(tx + nud, cy + 8, t, UI_RC_PX_SEC, tw, 235);
    snprintf(t, sizeof(t), "%s  \xc2\xb7  %d plays", ui_rc_song[i].by, ui_rc_song[i].plays);
    ui_rc_text(tx + nud, cy + 32, t, UI_RC_PX_SUB, tw, 140);
    return y + UI_RC_HERO + UI_RC_SECGAP;
}

static void ui_rc_draw(int ww, int wh)
{
    static const char *const per[4] = { "Week", "Month", "Year", "All time" };
    static int64_t last = 0;
    SDL_Rect r = { UI_RC_EDGE, UI_RC_TOP, ww - 2 * UI_RC_EDGE, wh - UI_RC_TOP - UI_RC_EDGE };
    int i, x = r.x + UI_RC_PAD, y = r.y + 28, w = r.w - 2 * UI_RC_PAD, top, hot, nud, n;
    int64_t now = av_gettime_relative();
    const UiRcTop *a = NULL;
    char t[400];

    ui_rc_nhit = 0;
    if (!ui_rc_on)
        return;
    ui_rc_dt = FFMIN((now - last) / 1000000.0, 0.05);
    last = now;
    ui_ink_dark = 0;
    ui_glass(&r, UI_RC_RAD);                    /* on a light Solid fill this turns the text dark */
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_rc_body = (SDL_Rect){ r.x, r.y + UI_RC_HEAD, r.w, FFMAX(r.h - UI_RC_HEAD - 8, 1) };
    ui_label(x, y, "ReCap", UI_RC_PX_TITLE, 245, 245, 245, 255);
    if (ui_rc_art_open >= 0)
        ui_rc_word(r.x + r.w - UI_RC_PAD - 110, y, "Back", 1, UI_RC_H_BACK, 0);
    ui_rc_word(r.x + r.w - UI_RC_PAD - 44, y, "Close", 1, UI_RC_H_CLOSE, 0);
    for (i = 0, y += 40; i < 4; i++) {
        ui_rc_word(x, y, per[i], i == ui_rc_per, UI_RC_H_PER, i);
        x += ui_text_width(per[i], UI_RC_PX_WORD) + 22;
    }
    ui_rc_word(x + 12, y, ui_rc_all ? "Everything" : "Music only", 1, UI_RC_H_ALL, 0);
    x = r.x + UI_RC_PAD;

    SDL_RenderSetClipRect(renderer, &ui_rc_body);
    top = y = ui_rc_body.y - ui_rc_scroll - (int)lround(ui_rb_get(UI_RB_RC));
    ui_rc_rrow = (SDL_Rect){ 0, 0, 0, 0 };
    if (ui_rc_art_open >= 0 && ui_rc_art_open < (ui_rc_open_ch ? ui_rc_nch : ui_rc_nart))
        a = ui_rc_open_ch ? &ui_rc_ch[ui_rc_art_open] : &ui_rc_art[ui_rc_art_open];
    if (!ui_rc_plays) {
        ui_label(x, y + 30, "Nothing counted in this period yet.", UI_RC_PX_WORD, 245, 245, 245, 170);
    } else if (a) {                             /* one artist or channel: everything of theirs */
        int rank = 0;

        ui_rc_text(x, y + 22, a->name, UI_RC_PX_BIG, w, 255);
        snprintf(t, sizeof(t), "%d %s", a->plays, ui_rc_unit(ui_rc_open_ch, a->plays));
        ui_label(x, y + 48, t, UI_RC_PX_NUM, 245, 245, 245, 150);
        for (i = 0, y += 66; i < ui_rc_nsong; i++)
            if (ui_rc_song[i].other == ui_rc_open_ch && ui_rc_has(&ui_rc_song[i], a->key, 0)) {
                ui_rc_row(x, y, w, ++rank, i, !ui_rc_has(&ui_rc_song[i], a->key, 1));
                y += UI_RC_LINE;
            }
    } else {
        int songs = 0;

        for (i = 0; i < ui_rc_nsong; i++)
            songs += !ui_rc_song[i].other;
        y = ui_rc_hero(x, y + 8, w);
        n = snprintf(t, sizeof(t), "%d plays   %.1f hours   %d songs   %d artists", ui_rc_plays - ui_rc_views,
                     ui_rc_secs / 3600.0, songs, ui_rc_nart);
        if (ui_rc_all)
            snprintf(t + n, sizeof(t) - n, "   %d videos   %d views", ui_rc_nsong - songs, ui_rc_views);
        ui_rc_text(x, y + 20, t, UI_RC_PX_SUM, w, 255);
        y += 56;
        ui_label(x, y, "Recently played", UI_RC_PX_SEC, 245, 245, 245, 255);
        y += 18;
        ui_rc_rrow = (SDL_Rect){ x, y, w, UI_RC_TILE + 46 };
        ui_rc_side_max = FFMAX(ui_rc_nrecent * (UI_RC_TILE + UI_RC_GAP) - UI_RC_GAP - w, 0);
        ui_rc_side = av_clip(ui_rc_side, 0, ui_rc_side_max);
        for (i = 0; i < ui_rc_nrecent; i++) {
            const UiRcTop *s = &ui_rc_song[ui_rc_recent[i]];
            int tx = x + i * (UI_RC_TILE + UI_RC_GAP) - ui_rc_side;

            if (tx + UI_RC_TILE < ui_rc_body.x || tx > ui_rc_body.x + ui_rc_body.w)
                continue;
            nud = ui_rc_spot(tx, y, UI_RC_TILE, UI_RC_TILE + 40, UI_RC_H_SONG, ui_rc_recent[i], &hot);
            ui_rc_tile(tx, y - nud / 2, UI_RC_TILE, s);
            ui_rc_text(tx, y + UI_RC_TILE + 14, s->name, UI_RC_PX_SUB, UI_RC_TILE, hot ? 255 : 230);
            ui_rc_text(tx, y + UI_RC_TILE + 31, s->by, UI_RC_PX_SMALL, UI_RC_TILE, 140);
        }
        y += UI_RC_TILE + 70;
        if (ui_rc_nart)
            y = ui_rc_grid(x, y, w, "Your artists", ui_rc_nart, ui_rc_more, UI_RC_H_MORE, 0);
        if (ui_rc_all && ui_rc_nch)
            y = ui_rc_grid(x, y, w, "Your channels", ui_rc_nch, ui_rc_chmore, UI_RC_H_CHMORE, 1);
        ui_label(x, y, ui_rc_all ? "Most played and watched" : "Top songs", UI_RC_PX_SEC, 245, 245, 245, 255);
        for (i = 0, y += 20; i < ui_rc_nsong && i < UI_RC_N; i++, y += UI_RC_LINE)
            ui_rc_row(x, y, w, i + 1, i, 0);
    }
    ui_rc_max = FFMAX(y - top + 20 - ui_rc_body.h, 0);
    ui_rc_scroll = av_clip(ui_rc_scroll, 0, ui_rc_max);
    SDL_RenderSetClipRect(renderer, NULL);
}

''')
edit("open: short lists", "        ui_rc_more = 0;\n        ui_rc_art_forget();", "        ui_rc_more = ui_rc_chmore = 0;\n        ui_rc_art_forget();")
edit("clicks on channels", "            else if (h->kind == UI_RC_H_ART)\n                ui_rc_art_open = h->idx, ui_rc_scroll = 0;\n",
     "            else if (h->kind == UI_RC_H_ART || h->kind == UI_RC_H_CH)\n"
     "                ui_rc_art_open = h->idx, ui_rc_open_ch = h->kind == UI_RC_H_CH, ui_rc_scroll = 0;\n"
     "            else if (h->kind == UI_RC_H_CHMORE)\n                ui_rc_chmore ^= 1;\n")

open(F, "w", encoding="utf-8").write(s)
print("Done: v108e applied")
