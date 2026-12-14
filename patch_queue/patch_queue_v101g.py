#!/usr/bin/env python3
# v101g: equaliser pills as wide as their names, packed in rows. Needs v101f.
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(path, encoding="utf-8", errors="surrogateescape").read()
if "v101f" not in src:
    sys.exit("v101f is not applied to this file: apply patch_queue_v101f.py first. Nothing written")
edits = []

def edit(old, new):
    edits.append((old, new))

# 1. the layout: which row each pill is in, where it starts and how wide it is
FLOW = r'''/* v101g: pills as wide as their names, 4 px apart. A full row shares out what is left, so both edges line up.
   w = the width of the card. Returns the number of rows; the arrays are indexed by the place in ui_eq_order. */
static int ui_eq_flow(int w, int *row, int *x, int *pw)
{
    int inner = FFMAX(w - 40, 60), i, j, first = 0, used = 0, nrow = 0;

    for (i = 0; i <= UI_EQ_P; i++) {
        int need = i < UI_EQ_P ? FFMIN(ui_text_width(ui_eq_preset_name[ui_eq_order[i]], 16) + 22, inner) : 0;

        if (i == UI_EQ_P || (i > first && used + 4 + need > inner)) {
            int n = i - first, extra = i < UI_EQ_P ? inner - used : 0, at = 0;    /* the last row stays as it is */

            for (j = first; j < i; j++) {
                pw[j] += extra / n + (j - first < extra % n);
                x[j] = at;
                at += pw[j] + 4;
            }
            nrow++;
            first = i;
            used = 0;
        }
        if (i < UI_EQ_P) {
            used += (i > first ? 4 : 0) + need;
            pw[i] = need;
            row[i] = nrow;
        }
    }
    return nrow;
}

'''
a = src.find('static void ui_eq_pre(const SDL_Rect *r, int row, int mx, int my)')
b = src.find('static void ui_eq_bands(const SDL_Rect *r, int mx, int my)', a)
if a < 0 or b < a:
    sys.exit("preset drawing not found: nothing written")
edit(src[a:b], '''static void ui_eq_pre(const SDL_Rect *r, int row, int mx, int my)   /* v101g: one row of pills, the one that is on is filled */
{
    int rows[UI_EQ_P], xs[UI_EQ_P], ws[UI_EQ_P], i, cy = r->y + r->h / 2;

    ui_eq_flow(r->w, rows, xs, ws);
    for (i = 0; i < UI_EQ_P; i++) {
        int k = ui_eq_order[i];
        SDL_Rect pill = { r->x + 20 + xs[i], r->y + 2, ws[i], r->h - 4 };
        char name[32];
        int hot, on = cfg_eq_preset == k;

        if (rows[i] != row)
            continue;
        hot = mx >= pill.x && mx < pill.x + pill.w && my >= r->y && my < r->y + r->h;
        if (on)
            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, hot ? 150 : 120);
        else
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 48 : 22);
        ui_pill(&pill);                             /* follows the roundness setting */
        snprintf(name, sizeof(name), "%s", ui_eq_preset_name[k]);
        ui_fit_text(name, 16, pill.w - 10);
        ui_label(pill.x + (pill.w - ui_text_width(name, 16)) / 2, cy, name, 16, 240, 240, 240, hot || on ? 255 : 210);
    }
}

static void ui_eq_pre_click(const SDL_Rect *r, int row, int x)
{
    int rows[UI_EQ_P], xs[UI_EQ_P], ws[UI_EQ_P], i;

    ui_eq_flow(r->w, rows, xs, ws);
    for (i = 0; i < UI_EQ_P; i++)
        if (rows[i] == row && x >= r->x + 20 + xs[i] && x < r->x + 20 + xs[i] + ws[i]) {
            ui_eq_set_preset(ui_eq_order[i]);
            return;
        }
}

''')

# 2. the layout goes before the card's rows are counted
edit('static int ui_pb_rows(UiPbRow *r)\n{\n', FLOW + 'static int ui_pb_rows(UiPbRow *r)\n{\n')

# 3. as many rows as the pills need
a = src.find('        int wh;\n\n        SDL_GetWindowSize(cur_tab->window, NULL, &wh);\n        ui_pb_add(r, &n, UI_PB_EQHEAD')
b = src.find('        ui_pb_add(r, &n, UI_PB_EQBACK, 0, UI_PB_ROW);', a)
if a < 0 or b < a:
    sys.exit("card rows not found: nothing written")
edit(src[a:b], '''        int ww, wh;

        SDL_GetWindowSize(cur_tab->window, &ww, &wh);
        ui_pb_add(r, &n, UI_PB_EQHEAD, 0, UI_PB_ROW);
        {
            int rows[UI_EQ_P], xs[UI_EQ_P], ws[UI_EQ_P];
            int nrow = FFMIN(ui_eq_flow(FFMIN(450, ww - 16), rows, xs, ws), UI_PB_MAXR - 3);
            int ph = wh < 620 ? 26 : 32;

            for (i = 0; i < nrow; i++)
                ui_pb_add(r, &n, UI_PB_EQPRE, i, ph);
            ui_pb_add(r, &n, UI_PB_EQBANDS, 0, av_clip(wh - 16 - 2 * UI_I_PAD - 2 * UI_PB_ROW - nrow * ph, 110, 230));
        }
''')

bad = [(i, src.count(o)) for i, (o, n) in enumerate(edits, 1) if src.count(o) != 1]
if bad:
    sys.exit("edit(s) (number, matches) %s: nothing written" % bad)
for o, n in edits:
    src = src.replace(o, n)
open(path, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("v101g: %d edits applied" % len(edits))
