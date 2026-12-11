#!/usr/bin/env python3
# v100g: Subtitles menu + preferences, Load subtitle file, parked scroll, PiP music Stripfilm
import sys

F = "fftools/ffplay.c"
src = open(F, encoding="utf-8").read()
if "UI_ROW_SUBS" in src:
    sys.exit("Already applied")

def patch(name, old, new, count=1):
    global src
    n = src.count(old)
    if n != count:
        sys.exit(f"FAIL {name}: found {n}, wanted {count} (nothing written)")
    src = src.replace(old, new)
    print("ok:", name)

def into(name, head, items):
    """add designated entries before the closing brace of an array"""
    global src
    a = src.index(head)
    b = src.index("};", a)
    body = src[a:b].rstrip()
    last = body.split("\n")[-1].split("/*")[0].rstrip()
    src = src[:a] + body + ("" if last.endswith(",") else ",") + "\n    " + items + "\n" + src[b:]
    print("ok:", name)

# ---- settings and the Preferences category
patch("category", "enum { SC_GENERAL, SC_PLAYBACK, SC_APPEARANCE,", "enum { SC_GENERAL, SC_PLAYBACK, SC_SUBS, SC_APPEARANCE,")
patch("category name", '{ "General", "Playback", "Appearance",', '{ "General", "Playback", "Subtitles", "Appearance",')
patch("category icon", "ui_cat_ic[SC_N] = { UI_IC_GEAR, UI_IC_PLAY,", "ui_cat_ic[SC_N] = { UI_IC_GEAR, UI_IC_PLAY, UI_IC_FILE,")
patch("variables", "static int     cfg_sub_size = 1;",
      "static int     cfg_sub_back = 2, cfg_sub_pos = 0, cfg_sub_col = 0, cfg_sub_auto = 1;    /* v100g */\nstatic int     cfg_sub_size = 1;")
patch("settings", '(a share of the picture height)" },', '''(a share of the picture height)",
      "Subtitle text size", SC_SUBS, 24 },
    { "sub_background", ST_INT, &cfg_sub_back, 2, 0, 3, 0, "Box behind subtitles: 0 = none, 1 = light, 2 = medium, 3 = solid",
      "Subtitle background", SC_SUBS, 25 },
    { "sub_position", ST_INT, &cfg_sub_pos, 0, 0, 2, 0, "0 = bottom, 1 = raised, 2 = top",
      "Subtitle position", SC_SUBS, 26 },
    { "sub_colour", ST_INT, &cfg_sub_col, 0, 0, 1, 0, "0 = white, 1 = yellow",
      "Subtitle text colour", SC_SUBS, 27 },
    { "sub_autoload", ST_BOOL, &cfg_sub_auto, 1, 0, 1, 0, "1 = a subtitle file beside the video is shown on its own",
      "Load subtitle files found beside videos", SC_SUBS, 28 },''')
patch("row count", "#define UI_PREF_ROWS 24 ", "#define UI_PREF_ROWS 29 ")
into("row names", "static const char *ui_pref_name[UI_PREF_ROWS]",
     '[24] = "Subtitle text size", [25] = "Subtitle background", [26] = "Subtitle position", [27] = "Subtitle text colour", [28] = "Load subtitle files found beside videos"')
into("row hints", "static const char *const ui_pref_hint[UI_PREF_ROWS]",
     '[24] = "", [25] = "", [26] = "", [27] = "", [28] = "Applies to videos without subtitles of their own."')
into("row search words", "static const char *const ui_pref_keys[UI_PREF_ROWS]",
     '[24] = "subtitle caption text size", [25] = "subtitle caption background box", [26] = "subtitle caption position top bottom", [27] = "subtitle caption colour color yellow", [28] = "subtitle caption file load automatic srt"')
into("row icons", "static const int pic[UI_PREF_ROWS]",
     "[24] = UI_IC_EXPAND, [25] = UI_IC_DROP, [26] = UI_IC_VIDEO, [27] = UI_IC_DROP, [28] = UI_IC_FILE")
patch("choices", '''    row++;
    switch (row) {
    case 0:
        for (i = 0; i < 9; i++) {''', '''    row++;
    if (row >= 25 && row <= 29) {               /* v100g: the Subtitles page */
        static const char *const o[5][4] = { { "Small", "Medium", "Large", "Extra large" }, { "None", "Light", "Medium", "Solid" },
                                             { "Bottom", "Raised", "Top" }, { "White", "Yellow" }, { "Off", "On" } };
        const int v[5] = { cfg_sub_size, cfg_sub_back, cfg_sub_pos, cfg_sub_col, cfg_sub_auto };

        for (n = 0; n < 4 && o[row - 25][n]; n++) {
            snprintf(store[n], 20, "%s", o[row - 25][n]);
            names[n] = store[n];
        }
        *sel = v[row - 25];
        return n;
    }
    switch (row) {
    case 0:
        for (i = 0; i < 9; i++) {''')
patch("apply", "    case 24: cfg_tab_pip_close = idx != 0; break;", '''    case 25: cfg_sub_size = idx; break;                 /* v100g */
    case 26: cfg_sub_back = idx; break;
    case 27: cfg_sub_pos = idx; break;
    case 28: cfg_sub_col = idx; break;
    case 29: cfg_sub_auto = idx != 0; break;
    case 24: cfg_tab_pip_close = idx != 0; break;''')

# ---- how the words are drawn
patch("position", "    if (fabs(want - bt) > 200.0)", '''    if (cfg_sub_pos == 1)
        want -= pic->h * 0.12;
    else if (cfg_sub_pos == 2)
        want = pic->y + pic->h * 0.06 + FFMAX(ui_stc_n, 1) * px * 1.3;
    if (fabs(want - bt) > 200.0)''')
patch("background", "SDL_SetRenderDrawColor(renderer, 0, 0, 0, 150);\n        ui_rr_fill(&box, pad);",
      '''SDL_SetRenderDrawColor(renderer, 0, 0, 0, cfg_sub_back == 1 ? 80 : cfg_sub_back == 3 ? 255 : 150);
        if (cfg_sub_back)
            ui_rr_fill(&box, pad);
        SDL_SetTextureColorMod(ui_stc[i].tex, 255, cfg_sub_col ? 226 : 255, cfg_sub_col ? 64 : 255);''')
patch("autoload", "if (s->nfile && !is->subtitle_st &&", "if (cfg_sub_auto && s->nfile && !is->subtitle_st &&")

# ---- the right-click menu row and its panel
patch("menu count", "#define UI_MENU_ITEMS 5 ", "#define UI_MENU_ITEMS 6 ")
patch("menu id", "#define UI_ROW_PLAY  4 ", "#define UI_ROW_SUBS  5\n#define UI_SIDE_ROW (ui_info_mode == 2 ? UI_ROW_SUBS : UI_ROW_PLAY)\n#define UI_ROW_PLAY  4 ")
patch("menu label", '"Quit", "Playback" };', '"Quit", "Playback", "Subtitles" };')
patch("menu icon", "UI_IC_POWER, UI_IC_PLAY };", "UI_IC_POWER, UI_IC_PLAY, UI_IC_FILE };")
patch("menu build", '''        ui_menu_id[n++] = UI_ROW_INFO;
    else if (!ui_info_mode)
        ui_info_open = 0;''', '''        ui_menu_id[n++] = UI_ROW_INFO;
    else if (ui_info_mode != 1)
        ui_info_open = 0;
    if (cur_tab->is)
        ui_menu_id[n++] = UI_ROW_SUBS;          /* v100g: like Media Info, only while something plays */''')
patch("panel place", "(ui_info_mode ? ui_menu_pos(UI_ROW_PLAY) : UI_ROW_INFO) * UI_MENU_ROW",
      "(ui_info_mode ? ui_menu_pos(UI_SIDE_ROW) : UI_ROW_INFO) * UI_MENU_ROW")
patch("row lit", "(id == UI_ROW_PLAY && ui_info_open && ui_info_mode);",
      "(id == UI_ROW_PLAY && ui_info_open && ui_info_mode == 1) || (id == UI_ROW_SUBS && ui_info_open && ui_info_mode == 2);")
patch("chevron", "id == UI_ROW_INFO || id == UI_ROW_PLAY)\n", "id == UI_ROW_INFO || id == UI_ROW_PLAY || id == UI_ROW_SUBS)\n")
patch("menu click", "    if (item == UI_ROW_PLAY) {", '''    if (item == UI_ROW_SUBS) {
        ui_info_mode = 2;
        ui_info_open = 1;
        ui_q_open = 0;
        return;
    }
    if (item == UI_ROW_PLAY) {''')
patch("hover keep", "ui_menu_hover = ui_info_mode ? UI_ROW_PLAY : UI_ROW_INFO;", "ui_menu_hover = ui_info_mode ? UI_SIDE_ROW : UI_ROW_INFO;")
patch("hover path", "ui_info_mode ? ui_menu_pos(UI_ROW_PLAY) : UI_ROW_INFO))", "ui_info_mode ? ui_menu_pos(UI_SIDE_ROW) : UI_ROW_INFO))")
patch("hover open", "        } else if (row == UI_ROW_PLAY && !ui_room_cramped()) {", '''        } else if (row == UI_ROW_SUBS && !ui_room_cramped()) {
            ui_info_mode = 2;
            ui_info_open = 1;
            ui_q_open = 0;
        } else if (row == UI_ROW_PLAY && !ui_room_cramped()) {''')
patch("row types", "UI_PB_LYON, UI_PB_LYDLY };", "UI_PB_LYON, UI_PB_LYDLY, UI_PB_STPICK, UI_PB_STLOAD };")
patch("panel rows", '''    int n = 0, i;

    ui_pb_add(r, &n, UI_PB_SPEED, 2, UI_PB_ROW); ''', '''    int n = 0, i;

    if (ui_info_mode == 2) {                    /* v100g: the Subtitles panel: Off, the tracks inside, the files */
        if (!is || !ui_st_real_video(is)) {
            if (is && ui_ly_n > 0)
                ui_pb_add(r, &n, UI_PB_LYON, 0, UI_PB_ROW);
            else
                ui_pb_add(r, &n, UI_PB_STPICK, -2, UI_PB_ROW);
            return n;
        }
        ui_st_ready(is);
        ui_pb_add(r, &n, UI_PB_STPICK, -1, UI_PB_ROW);
        for (i = 0; i < (int)is->ic->nb_streams && n < UI_PB_MAXR - 4; i++)
            if (is->ic->streams[i]->codecpar->codec_type == AVMEDIA_TYPE_SUBTITLE)
                ui_pb_add(r, &n, UI_PB_STPICK, i, UI_PB_ROW);
        for (i = 0; i < ui_st_nfile(is) && n < UI_PB_MAXR - 3; i++)
            ui_pb_add(r, &n, UI_PB_STPICK, 1000 + i, UI_PB_ROW);
        ui_pb_add(r, &n, UI_PB_STLOAD, 0, UI_PB_ROW);
        if (ui_st_is_text(is)) {
            ui_pb_add(r, &n, UI_PB_STSIZE, 0, UI_PB_ROW);
            ui_pb_add(r, &n, UI_PB_STDLY, 0, UI_PB_ROW);
        }
        return n;
    }
    ui_pb_add(r, &n, UI_PB_SPEED, 2, UI_PB_ROW); ''')
patch("load row in Playback", "        ui_pb_add(r, &n, UI_PB_SUB, 0, UI_PB_ROW);\n",
      "        ui_pb_add(r, &n, UI_PB_SUB, 0, UI_PB_ROW);\n        ui_pb_add(r, &n, UI_PB_STLOAD, 0, UI_PB_ROW);\n")
patch("pick drawing", "static void ui_pb_draw(int ww, int wh)\n{", '''static void ui_st_pick_row(const SDL_Rect *r, int idx, int hot)      /* v100g */
{
    VideoState *is = cur_tab->is;
    SDL_Rect b = { r->x + 10, r->y + 3, r->w - 20, r->h - 6 }, dot = { r->x + 18, r->y + r->h / 2 - 3, 6, 6 };
    char t[300] = "Off";
    int on = 0;

    if (hot && idx > -2) {
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 22);
        ui_pill(&b);
    }
    if (idx == -2) {
        snprintf(t, sizeof(t), "No video is playing");
    } else if (idx == -1) {
        on = is && is->subtitle_stream < 0 && !(is->st && is->st->sel >= 0);
    } else if (is && idx >= 1000) {
        const char *f = is->st->file[idx - 1000], *s = strrchr(f, '/');
        snprintf(t, sizeof(t), "%s", s ? s + 1 : f);
        on = is->st->sel == idx - 1000;
    } else if (is) {
        AVDictionaryEntry *l = av_dict_get(is->ic->streams[idx]->metadata, "language", NULL, 0);
        AVDictionaryEntry *n = av_dict_get(is->ic->streams[idx]->metadata, "title", NULL, 0);
        snprintf(t, sizeof(t), "Track %d  %s  %s", idx, l ? l->value : "", n ? n->value : "");
        on = is->subtitle_stream == idx;
    }
    if (on) {
        SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 255);
        ui_pill(&dot);
    }
    ui_fit_text(t, 17, r->w - 56);
    ui_label(r->x + 34, r->y + r->h / 2, t, 17, 240, 240, 240, hot || on ? 255 : 200);
}

static void ui_st_pick(VideoState *is, int idx)
{
    UiSt *s = ui_st_ready(is);

    if (!s || idx < -1)
        return;
    if (idx >= 1000) {
        ui_st_open(is, idx - 1000);
        return;
    }
    s->sel = -1;
    ui_st_free_cues(s);
    if (is->subtitle_stream != idx) {
        if (is->subtitle_stream >= 0)
            stream_component_close(is, is->subtitle_stream);
        if (idx >= 0)
            stream_component_open(is, idx);
    }
    is->force_refresh = 1;
}

static void ui_pb_draw(int ww, int wh)
{''')
patch("draw cases", "            ui_pb_extra(&r, rows[i].type, hot);\n            break;\n", '''            ui_pb_extra(&r, rows[i].type, hot);
            break;
        case UI_PB_STPICK:
            ui_st_pick_row(&r, rows[i].idx, hot);
            break;
        case UI_PB_STLOAD:
            ui_st_pick_row(&r, -3, hot);
            ui_label(r.x + 34, r.y + r.h / 2, "Load subtitle file\\xe2\\x80\\xa6", 17, 240, 240, 240, hot ? 255 : 200);
            break;
''')
# the load row reuses the row background only
patch("load row text", '    if (idx == -2) {\n', '    if (idx == -3)\n        return;\n    if (idx == -2) {\n')
patch("load row hover", "if (hot && idx > -2) {", "if (hot && idx != -2) {")
patch("click cases", "        case UI_PB_OPT:\n            ui_tabopt_flip(rows[i].idx);", '''        case UI_PB_STPICK:
            if (is)
                ui_st_pick(is, rows[i].idx);
            break;
        case UI_PB_STLOAD:
            if (is && ui_st_real_video(is)) {
                ui_menu_open = 0;
                ui_info_open = 0;
                ui_pk_start(3);
            }
            break;
        case UI_PB_OPT:
            ui_tabopt_flip(rows[i].idx);''')

# ---- the picker, subtitle mode (3)
patch("picker mode", "ui_pk_mode = item == 2 ? 2 : 0; ", "ui_pk_mode = item == 2 || item == 3 ? item : 0; ")
patch("picker filter", '''    int kind, k;

    if (!dot || !dot[1])''', '''    int kind, k;

    if (ui_pk_mode == 3)
        return ui_st_ext_ok(name);
    if (!dot || !dot[1])''')
patch("picker title", 'return ui_pk_mode == 2 ? "Add to Queue" : "Open Media";',
      'return ui_pk_mode == 3 ? "Load subtitle file" : ui_pk_mode == 2 ? "Add to Queue" : "Open Media";')
patch("picker ok", '''    UiPkEnt *e = ui_pk_cur_ent();

    if (ui_pk_ticked(NULL) > 0) {''', '''    UiPkEnt *e = ui_pk_cur_ent();

    if (ui_pk_mode == 3) {                      /* v100g: a subtitle file is loaded, never queued */
        if (e && e->dir) {
            ui_pk_enter(e);
        } else if (e) {
            ui_pk_path_of(e, path, sizeof(path));
            if (is && ui_st_real_video(is))
                ui_st_drop(is, path);
            ui_pk_close(is);
        }
        return;
    }
    if (ui_pk_ticked(NULL) > 0) {''')

# ---- parked search keeps its scroll
patch("park field", "    int park_on; ", "    double park_vt;\n    int park_on; ")
patch("park save", "    cur_tab->park_on = 1;\n", "    cur_tab->park_on = 1;\n    cur_tab->park_vt = ui_tv_vt;\n")
patch("park restore", "/* the caret blinks again */\n    ui_tv_search();\n",
      "/* the caret blinks again */\n    ui_tv_search();\n    ui_tv_vs = ui_tv_vt = cur_tab->park_vt;\n    ui_tv_lkey = 0;                             /* the focused tile does not pull the page back */\n")

# ---- songs get the Stripfilm in PiP too
patch("pip stripfilm", "!ui_pip && q_count > 0 && q_pos >= 0 && q_pos < q_count && is->width >= 560 && is->height >= 360;",
      "q_count > 0 && q_pos >= 0 && q_pos < q_count && (ui_pip || (is->width >= 560 && is->height >= 360));")

open(F, "w", encoding="utf-8").write(src)
print("Done: v100g")
