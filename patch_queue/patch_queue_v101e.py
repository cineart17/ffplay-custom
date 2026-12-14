#!/usr/bin/env python3
# v101e: more equaliser presets, Loudness made different from Rock. Needs v101d.
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(path, encoding="utf-8", errors="surrogateescape").read()
if "v101d" not in src:
    sys.exit("v101d is not applied to this file: apply patch_queue_v101d.py first. Nothing written")
edits = []

def edit(old, new):
    edits.append((old, new))

# the numbers 0 to 5 keep their meaning, so a saved choice stays; the new presets come after Custom
a = src.find('static const char *const ui_eq_preset_name[6] = {')
b = src.find('static int ui_eq_g[UI_EQ_N];', a)
if a < 0 or b < a:
    sys.exit("preset table not found: nothing written")
edit(src[a:b], r'''#define UI_EQ_P      15                 /* v101e: the presets, Custom among them */
#define UI_EQ_CUSTOM 5
static const char *const ui_eq_preset_name[UI_EQ_P] = { "Flat", "Bass boost", "Vocal", "Treble", "Loudness", "Custom",
    "Pop", "Rock", "Electronic", "Hip-hop", "R&B", "Afrobeats", "Jazz", "Classical", "Acoustic" };
static const int ui_eq_preset_gain[UI_EQ_P][UI_EQ_N] = {
    {   0,   0,   0,   0,   0,   0,   0,   0,   0,   0 },      /* Flat */
    {  50,  50,  40,  20,  10,   0,   0,   0,   0,   0 },      /* Bass boost */
    { -20, -20, -10,   0,  20,  30,  30,  20,   0, -10 },      /* Vocal */
    { -10, -10,   0,   0,   0,  10,  20,  40,  50,  50 },      /* Treble */
    {  60,  45,  20,   0,   0,   0,   0,  10,  20,  30 },      /* Loudness: for quiet listening, no dip in the middle */
    {   0,   0,   0,   0,   0,   0,   0,   0,   0,   0 },      /* Custom: its curve is kept apart */
    { -10,   0,  10,  30,  40,  40,  20,   0, -10, -10 },      /* Pop */
    {  40,  30,  10, -10, -20,  -5,  20,  35,  35,  30 },      /* Rock */
    {  50,  45,  15,   0, -20,   0,  10,  20,  40,  45 },      /* Electronic */
    {  55,  50,  25,  25,  -5, -10,  10,  -5,  15,  25 },      /* Hip-hop */
    {  30,  55,  45,  10, -20, -10,  20,  25,  25,  30 },      /* R&B */
    {  35,  45,  25,   0, -10,   5,  15,  10,  20,  25 },      /* Afrobeats */
    {  30,  20,  10,  20, -15, -15,   0,  15,  25,  30 },      /* Jazz */
    {  30,  25,  20,  15, -10, -10,   0,  20,  25,  30 },      /* Classical */
    {  30,  30,  20,  10,  20,  15,  25,  30,  25,  15 },      /* Acoustic */
};
/* the order on the card, Custom last */
static const int ui_eq_order[UI_EQ_P] = { 0, 1, 3, 2, 4, 6, 7, 8, 9, 10, 11, 12, 13, 14, UI_EQ_CUSTOM };
''')
edit('{ "eq_preset", ST_INT, &cfg_eq_preset, 0, 0, 5, 0,\n      "v101: the equaliser preset: 0 = Flat, 1 = Bass boost, 2 = Vocal, 3 = Treble, 4 = Loudness, 5 = Custom" },',
     '{ "eq_preset", ST_INT, &cfg_eq_preset, 0, 0, 14, 0,\n      "v101: the equaliser preset: 0 Flat, 1 Bass boost, 2 Vocal, 3 Treble, 4 Loudness, 5 Custom, 6 Pop, 7 Rock, 8 Electronic, 9 Hip-hop, 10 R&B, 11 Afrobeats, 12 Jazz, 13 Classical, 14 Acoustic" },')
edit('    cfg_eq_preset = av_clip(cfg_eq_preset, 0, 5);\n    ui_eq_ready = 1;',
     '    cfg_eq_preset = av_clip(cfg_eq_preset, 0, UI_EQ_P - 1);\n    if (cfg_eq_preset != UI_EQ_CUSTOM)          /* v101e: a preset has the curve it has now, not the one saved before */\n        for (i = 0; i < UI_EQ_N; i++)\n            ui_eq_g[i] = ui_eq_preset_gain[cfg_eq_preset][i];\n    ui_eq_ready = 1;')
edit('    k = av_clip(k, 0, 5);\n', '    k = av_clip(k, 0, UI_EQ_P - 1);\n')
edit('ui_eq_g[i] = k == 5 ? ui_eq_cu[i]', 'ui_eq_g[i] = k == UI_EQ_CUSTOM ? ui_eq_cu[i]')
edit('    cfg_eq_preset = 5;\n    cfg_eq_on = 1;', '    cfg_eq_preset = UI_EQ_CUSTOM;\n    cfg_eq_on = 1;')
edit('ui_eq_preset_name[av_clip(cfg_eq_preset, 0, 5)]', 'ui_eq_preset_name[av_clip(cfg_eq_preset, 0, UI_EQ_P - 1)]')

# the card: five rows of three, smaller in a short window
edit('        ui_pb_add(r, &n, UI_PB_EQPRE, 0, 36);\n        ui_pb_add(r, &n, UI_PB_EQPRE, 1, 36);\n        ui_pb_add(r, &n, UI_PB_EQBANDS, 0, av_clip(wh - 16 - 2 * UI_I_PAD - 2 * UI_PB_ROW - 72, 110, 230));     /* shorter in a short window */\n',
     '        {\n            int ph = wh < 620 ? 26 : 32;\n\n            for (i = 0; i < UI_EQ_P / 3; i++)\n                ui_pb_add(r, &n, UI_PB_EQPRE, i, ph);\n            ui_pb_add(r, &n, UI_PB_EQBANDS, 0, av_clip(wh - 16 - 2 * UI_I_PAD - 2 * UI_PB_ROW - UI_EQ_P / 3 * ph, 110, 230));\n        }\n')
edit('        int k = row * 3 + i, x = r->x + 20 + i * cw;\n', '        int k = ui_eq_order[row * 3 + i], x = r->x + 20 + i * cw;\n        char name[32];\n')
edit('        ui_label(x + 14, cy, ui_eq_preset_name[k], 17,',
     '        snprintf(name, sizeof(name), "%s", ui_eq_preset_name[k]);\n        ui_fit_text(name, 17, cw - 18);\n        ui_label(x + 14, cy, name, 17,')
edit('ui_eq_set_preset(row * 3 + av_clip((x - r->x - 20) / cw, 0, 2));', 'ui_eq_set_preset(ui_eq_order[row * 3 + av_clip((x - r->x - 20) / cw, 0, 2)]);')

bad = [(i, src.count(o)) for i, (o, n) in enumerate(edits, 1) if src.count(o) != 1]
if bad:
    sys.exit("edit(s) (number, matches) %s: nothing written" % bad)
for o, n in edits:
    src = src.replace(o, n)
open(path, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("v101e: %d edits applied" % len(edits))
