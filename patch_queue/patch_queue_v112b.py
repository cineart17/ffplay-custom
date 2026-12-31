#!/usr/bin/env python3
"""v112b: icons on the Accent, Seek bar and Volume bar targets, and Backdrop in search.

Run inside ~/build/ffmpeg-6.1.1. Needs v112. Writes only if every block is found exactly once.
"""
import sys
from pathlib import Path

EDITS = [
(
    '      "Backdrop: 1 = snow, 2 = bokeh, 3 = stars, 4 = rain, 5 = fireflies, 6 = ripples, 8 = none" },\n'
    ,
    '      "Backdrop: 1 = snow, 2 = bokeh, 3 = stars, 4 = rain, 5 = fireflies, 6 = ripples, 8 = none",\n'
    '      "Backdrop", SC_APPEARANCE, 42 },\n'
),
(
    '#define UI_PREF_ROWS 42                 /* the row numbers the code knows (7 and 8, Crossfade and Sleep timer, live in the queue menu now; v83: 11 = Interface style, 12 = the colour picker; v84: 13 = the control bar editor) */\n'
    ,
    '#define UI_PREF_ROWS 43                 /* the row numbers the code knows (7 and 8, Crossfade and Sleep timer, live in the queue menu now; v83: 11 = Interface style, 12 = the colour picker; v84: 13 = the control bar editor) */\n'
),
(
    '    [39] = "Folders that count", [40] = "Open listening activity", [41] = "One instance mode"\n'
    ,
    '    [39] = "Folders that count", [40] = "Open listening activity", [41] = "One instance mode", [42] = "Backdrop"\n'
),
(
    '    [41] = "Files from the file manager open in the Classic layout."\n'
    ,
    '    [41] = "Files from the file manager open in the Classic layout.",\n'
    '    [42] = ""\n'
),
(
    '        return 0;                               /* v46: a slider has no list (v83: nor has the colour picker; v84: nor the bar editor) */\n'
    '    row++;\n'
    ,
    '        return 0;                               /* v46: a slider has no list (v83: nor has the colour picker; v84: nor the bar editor) */\n'
    '    if (row == 42) {                            /* v112b: the Backdrop, as search shows it */\n'
    '        static const char *const bd[7] = { "Snow", "Bokeh", "Stars", "Rain", "Fireflies", "Ripples", "None" };\n'
    '\n'
    '        for (n = 0; n < 7; n++) {\n'
    '            snprintf(store[n], 32, "%s", bd[n]);\n'
    '            names[n] = store[n];\n'
    '        }\n'
    '        *sel = cfg_backdrop == 8 ? 6 : av_clip(cfg_backdrop, 1, 6) - 1;\n'
    '        return 7;\n'
    '    }\n'
    '    row++;\n'
),
(
    '    case 6: cfg_queue_end = av_clip(idx, 0, 2); break;      /* v97: When the queue ends */\n'
    '    case 12: cfg_light = idx != 0; break;       /* v83: Interface style: Glass or Solid */\n'
    ,
    '    case 6: cfg_queue_end = av_clip(idx, 0, 2); break;      /* v97: When the queue ends */\n'
    '    case 43: cfg_backdrop = idx >= 6 ? 8 : av_clip(idx, 0, 5) + 1; break;      /* v112b */\n'
    '    case 12: cfg_light = idx != 0; break;       /* v83: Interface style: Glass or Solid */\n'
),
(
    '    [41] = "one single instance window classic file manager explorer open files",\n'
    '};\n'
    ,
    '    [41] = "one single instance window classic file manager explorer open files",\n'
    '    [42] = "backdrop background snow bokeh stars rain fireflies ripples none"    /* v112b */\n'
    '};\n'
),
(
    'static void ui_path_icon(const char *d, double ox, double oy, double size, int c);\n'
    'static int ui_th_drops_h(int cardw);\n'
    ,
    'static void ui_path_icon(const char *d, double ox, double oy, double size, int c);\n'
    'static int ui_path_tint;                     /* v112b: set below */\n'
    'static int ui_th_drops_h(int cardw);\n'
),
(
    '    for (i = 0; i < 3; i++) {                   /* what is coloured, each with a dot of its colour */\n'
    ,
    '    for (i = 0; i < 3; i++) {                   /* what is coloured, each with an icon in its colour */\n'
),
(
    '        ui_theme_dot(left + 8, G.tg[i].y + G.tg[i].h / 2.0f, 8.0f, cr << 16 | cg << 8 | cb);\n'
    ,
    '        {                                       /* v112b: an icon each, in the colour it stands for */\n'
    '            static const char *const icon[3] = {\n'
    '                "M12 3C12 3 19 10 19 14A7 7 0 015 14C5 10 12 3 12 3z",\n'
    '                "M3 12h5M14 12h7M11 9a3 3 0 100 6 3 3 0 000-6z",\n'
    '                "M4 9h4l5-4v14l-5-4H4zM17 9a4 4 0 010 6" };\n'
    '            int lift = cfg_light ? 0 : 90;      /* a little brighter than the colour: thin lines read weaker than a dot */\n'
    '\n'
    '            ui_path_tint = (cr + (255 - cr) * lift / 255) << 16 | (cg + (255 - cg) * lift / 255) << 8 | (cb + (255 - cb) * lift / 255);\n'
    '            ui_path_icon(icon[i], left - 4, G.tg[i].y + G.tg[i].h / 2 - 11, 22, 245);\n'
    '            ui_path_tint = -1;\n'
    '        }\n'
),
(
    '    if (row != 19 && row != 26 && row != 27 && row != UI_FONT_ROW)     /* v103z3, v105d */\n'
    ,
    '    if (row != 19 && row != 26 && row != 27 && row != UI_FONT_ROW && row != 42)     /* v103z3, v105d, v112b */\n'
),
(
    '/* one soft-edged line with round ends */\n'
    'static void ui_path_line(double x0, double y0, double x1, double y1, double hw, int c)\n'
    ,
    '/* one soft-edged line with round ends */\n'
    'static int ui_path_tint = -1;       /* v112b: 0xRRGGBB to draw a path icon in a colour, -1 = the grey c */\n'
    '\n'
    'static void ui_path_line(double x0, double y0, double x1, double y1, double hw, int c)\n'
),
(
    '    SDL_Vertex v[8];\n'
    '\n'
    '    if (len < 0.01)\n'
    '        return;\n'
    ,
    '    SDL_Vertex v[8];\n'
    '    int cr = c, cg = c, cb = c;\n'
    '\n'
    '    if (ui_path_tint >= 0)\n'
    '        cr = ui_path_tint >> 16 & 255, cg = ui_path_tint >> 8 & 255, cb = ui_path_tint & 255;\n'
    '    if (len < 0.01)\n'
    '        return;\n'
),
(
    '        v[i].color.r = v[i].color.g = v[i].color.b = c;\n'
    ,
    '        v[i].color.r = cr;\n'
    '        v[i].color.g = cg;\n'
    '        v[i].color.b = cb;\n'
),
(
    '    ui_disc_aa(x0, y0, hw, c, c, c, 255);\n'
    '    ui_disc_aa(x1, y1, hw, c, c, c, 255);\n'
    ,
    '    ui_disc_aa(x0, y0, hw, cr, cg, cb, 255);\n'
    '    ui_disc_aa(x1, y1, hw, cr, cg, cb, 255);\n'
),
(
    '        if (it[k].row == row || (ui_cc_on() && ui_cc[it[k].card].row2 == row))\n'
    ,
    '        if (it[k].row == (row == 42 ? UI_CC_DROPS : row) || (ui_cc_on() && ui_cc[it[k].card].row2 == row))\n'
),
(
    '        if (ui_row_label(i) && !ui_pref_slider(i) && !ui_pref_scrolls(i) && i != UI_ROW_PICKER)\n'
    ,
    '        if (ui_row_label(i) && !ui_pref_slider(i) && !ui_pref_scrolls(i) && i != UI_ROW_PICKER && i != 42)\n'
),
]

path = Path("fftools/ffplay.c")
if not path.is_file():
    sys.exit("fftools/ffplay.c not found. Run this inside ~/build/ffmpeg-6.1.1.")
src = path.read_text(encoding="utf-8", errors="surrogateescape")
if "v112" not in src or "v112b" in src:
    sys.exit("This needs v112 applied, and v112b not yet. Nothing written.")
spans = []
for n, (old, new) in enumerate(EDITS, 1):
    found = src.count(old)
    if found != 1:
        sys.exit("Block %d of %d found %d times, expected once. Nothing written." % (n, len(EDITS), found))
    at = src.index(old)
    spans.append((at, at + len(old), new))
out, done = [], 0
for start, end, new in sorted(spans):
    if start < done:
        sys.exit("Two blocks overlap. Nothing written.")
    out.append(src[done:start])
    out.append(new)
    done = end
out.append(src[done:])
src = "".join(out)
path.write_text(src, encoding="utf-8", errors="surrogateescape")
print("v112b applied: %d blocks." % len(EDITS))
