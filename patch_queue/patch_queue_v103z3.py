#!/usr/bin/env python3
"""v103z3: compact rows, segmented sliders, frostier glass. Run from ~/build/ffmpeg-6.1.1."""
import sys
from pathlib import Path

F = Path("fftools/ffplay.c")
s = F.read_text()
MARK = "/* v103z3 */"
if MARK in s:
    sys.exit("Already applied")

def patch(name, old, new):
    global s
    n = s.count(old)
    if n != 1:
        sys.exit(f"FAILED: {name} (found {n} times). Nothing was written.")
    s = s.replace(old, new)
    print("ok:", name)

if "/* v103z2 */" not in s:
    sys.exit("Apply v103z2 first")

patch("compact rows: only four keep a slider",
      "n = ui_pref_choices(row, names, store, &sel);\n    return n >= 3 && n <= 10;",
      "if (row != 19 && row != 26 && row != 27)    /* v103z3 */\n        return 0;\n    n = ui_pref_choices(row, names, store, &sel);\n    return n >= 3 && n <= 10;")

a = s.index("            ui_dots(x0, x1, top + 50, nd, sel);\n")
b = s.index("            ui_fit_text(text, 13, x1 - x0);\n            ui_label(x0, top + 90,", a)
patch("labelled segmented sliders and colour swatches", s[a:b], """            {                                   /* v103z3 */
                static const int sw[5][3] = { { 255, 255, 255 }, { 255, 226, 64 }, { 110, 225, 255 }, { 130, 240, 140 }, { 255, 150, 200 } };
                const char *names[10];
                char store[10][32], lab[32];
                int m, unused, radius = (int)(17 * ui_round_k() + 0.5);
                SDL_Rect tr = { x0, top + 37, x1 - x0, 32 };

                if (i != 0)
                    ui_pref_choices(i, names, store, &unused);
                SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
                SDL_SetRenderDrawColor(renderer, 255, 255, 255, 22);
                ui_rr_fill(&tr, radius);
                for (m = 0; m < nd; m++) {
                    int l = x0 + m * tr.w / nd, w = x0 + (m + 1) * tr.w / nd - l;
                    SDL_Rect c = { l + 3, tr.y + 3, w - 6, tr.h - 6 };
                    int on = m == sel;

                    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
                    if (on) {
                        SDL_SetRenderDrawColor(renderer, 255, 255, 255, i == 27 ? 80 : 225);
                        ui_rr_fill(&c, radius);
                    }
                    if (i == 27) {              /* a round swatch for each colour */
                        SDL_Rect dot = { l + w / 2 - 8, tr.y + 8, 16, 16 };

                        SDL_SetRenderDrawColor(renderer, m < 5 ? sw[m][0] : cfg_bar_r, m < 5 ? sw[m][1] : cfg_bar_g,
                                               m < 5 ? sw[m][2] : cfg_bar_b, 255);
                        ui_pill(&dot);
                        ui_rr_line(&dot, 8, 120);
                    } else {
                        if (i == 0)
                            snprintf(lab, sizeof(lab), "%d", ui_vol_steps[m]);
                        else
                            snprintf(lab, sizeof(lab), "%s", names[m]);
                        ui_fit_text(lab, 13, w - 8);
                        ui_label_c(l + w / 2, tr.y + 16, lab, 13, on ? 30 : 245, on ? 30 : 245, on ? 35 : 245, 255);
                    }
                }
            }
""")

patch("caption only under Volume step",
      "            ui_fit_text(text, 13, x1 - x0);\n            ui_label(x0, top + 90, text, 13, 220, 220, 220, 180);",
      "            if (i == 0) {\n                ui_fit_text(text, 13, x1 - x0);\n                ui_label(x0, top + 90, text, 13, 220, 220, 220, 180);\n            }")
patch("shorter cards without a caption",
      "? UI_CH_H : UI_DOT_H)",
      "? UI_CH_H : s->row == 0 ? UI_DOT_H : 84)")

patch("control bar editor moves to General", '"Control bar", SC_BAR, 13 },', '"Control bar", SC_GENERAL, 13 },')
patch("three categories in the bottom bar",
      "/ (SC_N - 2);           /* v103r: a bar along the bottom; two categories live in the Theme panel */\n\n    if (c == SC_APPEARANCE || c == SC_COLOURS)",
      "/ (SC_N - 3);\n\n    if (c == SC_APPEARANCE || c == SC_COLOURS || c == SC_BAR)")
patch("frostier glass: thinner veil", "85 + cfg_tint, 1);", "55 + cfg_tint, 1);")
patch("frostier glass: brighter edge", "(int)(28 * ui_round_k() + 0.5), 46);", "(int)(28 * ui_round_k() + 0.5), 85);")
patch("Layout tile icon", "{ UI_IC_EXPAND, UI_IC_FILE, UI_IC_HOME }", "{ UI_IC_EXPAND, UI_IC_GRID, UI_IC_HOME }")
patch("Subtitles icon", "UI_IC_PLAY, UI_IC_FILE, UI_IC_EYE", "UI_IC_PLAY, UI_IC_SUBS, UI_IC_EYE")

F.write_text(s)
print("Done: v103z3")
