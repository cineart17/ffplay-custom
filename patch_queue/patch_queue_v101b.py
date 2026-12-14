#!/usr/bin/env python3
# v101b: one Subtitles menu only (inside Playback). Run from the ffmpeg-6.1.1 folder.
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(path, encoding="utf-8", errors="surrogateescape").read()
edits = []

def edit(old, new):
    edits.append((old, new))

# 1. the right-click menu loses its Subtitles row
edit('#define UI_MENU_ITEMS 6 ', '#define UI_MENU_ITEMS 5 ')
edit('#define UI_ROW_SUBS  5\n#define UI_SIDE_ROW (ui_info_mode == 2 ? UI_ROW_SUBS : UI_ROW_PLAY)\n',
     '#define UI_SIDE_ROW  UI_ROW_PLAY   /* v101b: Subtitles is a card of Playback, like the equaliser */\n')
edit('"Quit", "Playback", "Subtitles" };', '"Quit", "Playback" };')
edit('    if (cur_tab->is)\n        ui_menu_id[n++] = UI_ROW_SUBS;          /* v100g: like Media Info, only while something plays */\n', '')
edit(' UI_IC_PLAY, UI_IC_FILE };', ' UI_IC_PLAY };')
edit('(ui_info_mode == 1 || ui_info_mode == 3)) || (id == UI_ROW_SUBS && ui_info_open && ui_info_mode == 2);',
     '(ui_info_mode >= 1));')
edit('id == UI_ROW_PLAY || id == UI_ROW_SUBS)', 'id == UI_ROW_PLAY)')
edit('    if (item == UI_ROW_SUBS) {\n        ui_info_mode = 2;\n        ui_info_open = 1;\n        ui_q_open = 0;\n        return;\n    }\n', '')
edit('        } else if (row == UI_ROW_SUBS && !ui_room_cramped()) {\n            ui_info_mode = 2;\n            ui_info_open = 1;\n            ui_q_open = 0;\n', '')
edit('if (ui_info_open && ui_info_mode == 3) {    /* v101: the menu does not switch panels on hover while the card is open */',
     'if (ui_info_open && ui_info_mode >= 2) {    /* v101, v101b: the menu does not switch panels on hover while a card is open */')

# 2. the card: Off, the tracks, the files, Back
a = src.find('    if (ui_info_mode == 2) {                    /* v100g: the Subtitles panel')
b = src.find('    ui_pb_add(r, &n, UI_PB_SPEED, 2, UI_PB_ROW);            /* v93 */')
if a < 0 or b < a:
    sys.exit("Subtitles card block not found: nothing written")
edit(src[a:b], '''    if (ui_info_mode == 2) {                    /* v101b: the Subtitles card of Playback: Off, the tracks inside, the files */
        if (is && ui_st_real_video(is)) {
            ui_st_ready(is);
            ui_pb_add(r, &n, UI_PB_STPICK, -1, UI_PB_ROW);
            for (i = 0; i < (int)is->ic->nb_streams && n < UI_PB_MAXR - 2; i++)
                if (is->ic->streams[i]->codecpar->codec_type == AVMEDIA_TYPE_SUBTITLE)
                    ui_pb_add(r, &n, UI_PB_STPICK, i, UI_PB_ROW);
            for (i = 0; i < ui_st_nfile(is) && n < UI_PB_MAXR - 1; i++)
                ui_pb_add(r, &n, UI_PB_STPICK, 1000 + i, UI_PB_ROW);
        }
        ui_pb_add(r, &n, UI_PB_EQBACK, 0, UI_PB_ROW);
        return n;
    }
''')

# 3. Playback itself: the rows for every video, and for songs
a = src.find('    if (ui_pb_count(is, AVMEDIA_TYPE_SUBTITLE) >= 1 || ui_st_nfile(is) > 0) {')
b = src.find('    if (cfg_tabs) {                                         /* the options of the tab')
if a < 0 or b < a:
    sys.exit("Playback subtitle block not found: nothing written")
edit(src[a:b], '''    if (is && ui_st_real_video(is)) {                           /* v101b: every video, so a file can always be loaded */
        ui_st_ready(is);
        ui_pb_add(r, &n, UI_PB_SUB, 0, UI_PB_ROW);
        ui_pb_add(r, &n, UI_PB_STLOAD, 0, UI_PB_ROW);
        if (ui_st_is_text(is)) {                                /* v100d: size and delay only mean something for text */
            ui_pb_add(r, &n, UI_PB_STSIZE, 3, UI_PB_ROW);
            ui_pb_add(r, &n, UI_PB_STDLY, 0, UI_PB_ROW);
        }
    } else if (is) {                                            /* v101b: a song: its lyrics */
        if (ui_ly_n > 0)
            ui_pb_add(r, &n, UI_PB_LYON, 0, UI_PB_ROW);
        ui_pb_add(r, &n, UI_PB_STLOAD, 0, UI_PB_ROW);
        if (ui_ms_on && ui_ly_n > 0 && ui_ly_timed && cfg_show_lyrics)
            ui_pb_add(r, &n, UI_PB_LYDLY, 0, UI_PB_ROW);
    }
''')

# 4. the Subtitles row opens the card (it used to step through the tracks), and shows an arrow
edit('            if (is && rows[i].type == UI_PB_SUB)\n                ui_st_cycle(is);                /* v100d: the streams inside the video, then the files beside it, then off */\n            else if (is)\n',
     '            if (rows[i].type == UI_PB_SUB)\n                ui_info_mode = 2;               /* v101b: the card with the whole list */\n            else if (is)\n')
edit('    ui_fit_text(val, 16, r->w - 40 - ui_text_width("Video track", 18) - 16);\n    ui_label(r->x + r->w - 20 - ui_text_width(val, 16), cy, val, 16, 200, 200, 200, 230);\n',
     '    ui_fit_text(val, 16, r->w - 40 - ui_text_width("Video track", 18) - 34);\n    ui_label(r->x + r->w - 20 - ui_text_width(val, 16) - (type == UI_PB_SUB ? 18 : 0), cy, val, 16, 200, 200, 200, 230);\n'
     '    if (type == UI_PB_SUB)\n        ui_label(r->x + r->w - 24, cy, "\\xe2\\x80\\xba", 18, 200, 200, 200, 230);\n')

# 5. the old step-through function has no caller left
a = src.find('static void ui_st_cycle(VideoState *is)')
b = src.find('static void ui_st_drop(VideoState *is, const char *file)', a)
if a < 0 or b < a:
    sys.exit("ui_st_cycle not found: nothing written")
edit(src[a:b], '')

bad = [(i, src.count(o)) for i, (o, n) in enumerate(edits, 1) if src.count(o) != 1]
if bad:
    sys.exit("edit(s) (number, matches) %s: nothing written" % bad)
for o, n in edits:
    src = src.replace(o, n)
open(path, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("v101b: %d edits applied" % len(edits))
