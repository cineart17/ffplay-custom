#!/usr/bin/env python3
# v101f: a pill behind each equaliser preset, Dance in place of Afrobeats. Needs v101e.
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(path, encoding="utf-8", errors="surrogateescape").read()
if "v101e" not in src:
    sys.exit("v101e is not applied to this file: apply patch_queue_v101e.py first. Nothing written")
edits = []

def edit(old, new):
    edits.append((old, new))

edit('"R&B", "Afrobeats", "Jazz",', '"R&B", "Dance", "Jazz",')
edit('{  35,  45,  25,   0, -10,   5,  15,  10,  20,  25 },      /* Afrobeats */',
     '{  35,  60,  45,   0,  15,  30,  45,  40,  30,   0 },      /* Dance */')
edit('11 Afrobeats, 12 Jazz', '11 Dance, 12 Jazz')

a = src.find('static void ui_eq_pre(const SDL_Rect *r, int row, int mx, int my)')
b = src.find('static void ui_eq_pre_click(const SDL_Rect *r, int row, int x)', a)
if a < 0 or b < a:
    sys.exit("preset drawing not found: nothing written")
edit(src[a:b], '''static void ui_eq_pre(const SDL_Rect *r, int row, int mx, int my)   /* v101f: three pills in a row, the one that is on is filled */
{
    int cw = (r->w - 40) / 3, i, cy = r->y + r->h / 2;

    for (i = 0; i < 3; i++) {
        int k = ui_eq_order[row * 3 + i], x = r->x + 20 + i * cw;
        char name[32];
        int hot = mx >= x && mx < x + cw && my >= r->y && my < r->y + r->h;
        int on = cfg_eq_preset == k;
        SDL_Rect pill = { x + 2, r->y + 2, cw - 4, r->h - 4 };     /* 4 px between neighbours, both ways */

        if (on)
            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, hot ? 150 : 120);
        else
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 48 : 22);
        ui_pill(&pill);                             /* follows the roundness setting */
        snprintf(name, sizeof(name), "%s", ui_eq_preset_name[k]);
        ui_fit_text(name, 16, pill.w - 12);
        ui_label(pill.x + (pill.w - ui_text_width(name, 16)) / 2, cy, name, 16, 240, 240, 240, hot || on ? 255 : 210);
    }
}

''')

bad = [(i, src.count(o)) for i, (o, n) in enumerate(edits, 1) if src.count(o) != 1]
if bad:
    sys.exit("edit(s) (number, matches) %s: nothing written" % bad)
for o, n in edits:
    src = src.replace(o, n)
open(path, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("v101f: %d edits applied" % len(edits))
