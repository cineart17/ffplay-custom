#!/usr/bin/env python3
# v110y: frosted glass (Dark / Light) replaces Glass / Solid, the glass tint strength and the glass colour.
# Run inside ~/build/ffmpeg-6.1.1. Running it a second time changes nothing.
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
if "cfg_light" in src:
    print("v110y is already applied, nothing changed")
    sys.exit(0)
done = 0

def edit(old, new, count=1):
    """Replace old with new; stop without saving if old is not there exactly `count` times."""
    global src, done
    if src.count(old) != count:
        print("FAILED: expected %d, found %d: %r" % (count, src.count(old), old[:70]))
        sys.exit(1)
    src = src.replace(old, new)
    done += 1

# ---- the setting ----
# cfg_solid stays at 0 for good, so the old Solid branches are simply never taken
edit("static int     cfg_solid = 0;", "static int     cfg_light = 0;               /* v110y: the frosted glass: 0 = Dark, 1 = Light */\nstatic int     cfg_solid = 0;")
edit('{ "interface_style", ST_BOOL, &cfg_solid,', '{ "frost_look", ST_BOOL, &cfg_light,')
edit('"Menus and panels: 0 = Glass (the blurred picture under a smoked veil), 1 = Solid (a plain fill in the glass color, no blur)",\n      "Interface style",',
     '"Frosted glass of menus and panels: 0 = Dark, 1 = Light",\n      "Glass look",')
edit('(0 to 100)",\n      "Glass tint opacity", SC_APPEARANCE, 9 },', '(0 to 100)" },')     # no label: no row
edit('"Roundness of corners", "Interface style",', '"Roundness of corners", "Glass look",')
edit('"Glass blurs the picture behind menus; Solid is a plain fill.",', '"Frosted glass in a dark or a milky light look.",')
edit('snprintf(store[0], 20, "Glass");\n        snprintf(store[1], 20, "Solid");', 'snprintf(store[0], 20, "Dark");\n        snprintf(store[1], 20, "Light");')
edit('*sel = cfg_solid ? 1 : 0;', '*sel = cfg_light ? 1 : 0;')
edit('case 12: cfg_solid = idx != 0; break;', 'case 12: cfg_light = idx != 0; break;')

# ---- the colour picker loses its Glass tab ----
edit('{ "picker_target", ST_INT, &ui_cp_target, 0, 0, 3, 0,', '{ "picker_target", ST_INT, &ui_cp_target, 0, 0, 2, 0,')
edit("2 = volume bar, 3 = glass tint\",", "2 = volume bar\",")
a = src.index('static const char *const ui_cp_tname[4]')
for mark in ("ui_text_width(ui_cp_tname[i]", "/* what the picker edits */", "if (ui_pf_in(&G.tg[i], x, y)) {"):
    p = src.index(mark, a)
    q = src.rindex("i < 4", a, p + 40)          # the loop that holds this line
    src = src[:q] + "i < 3" + src[q + 5:]
    done += 1

# ---- the blur: smooth the 1/8 picture so it is frosted, not blocky ----
edit("""        from = ui_blur_tex[i];
    }
    SDL_SetRenderTarget(renderer, NULL);""", """        from = ui_blur_tex[i];
    }
    if (i == 3 && ui_blur_tex[3]) {             /* v110y: average shifted copies, a few times over */
        static const int off[5][2] = { { 0, 0 }, { -1, -1 }, { 1, -1 }, { -1, 1 }, { 1, 1 } };
        int w, h, pass, k;

        SDL_QueryTexture(ui_blur_tex[2], NULL, NULL, &w, &h);
        if (!ui_frost_tmp || ui_frost_w != w || ui_frost_h != h) {
            if (ui_frost_tmp)
                SDL_DestroyTexture(ui_frost_tmp);
            ui_frost_tmp = ui_make_target(w, h);
            ui_frost_w = w;
            ui_frost_h = h;
        }
        for (pass = 0; ui_frost_tmp && pass < 4; pass++) {      /* to and fro, ends in ui_blur_tex[2] */
            SDL_Texture *in = pass & 1 ? ui_frost_tmp : ui_blur_tex[2];
            SDL_Texture *out = pass & 1 ? ui_blur_tex[2] : ui_frost_tmp;

            SDL_SetRenderTarget(renderer, out);
            for (k = 0; k < 5; k++) {
                SDL_Rect d = { off[k][0], off[k][1], w, h };

                SDL_SetTextureBlendMode(in, k ? SDL_BLENDMODE_BLEND : SDL_BLENDMODE_NONE);
                SDL_SetTextureAlphaMod(in, 255 / (k + 1));      /* 1, 1/2, 1/3...: an even average */
                SDL_RenderCopy(renderer, in, NULL, &d);
            }
            SDL_SetTextureAlphaMod(in, 255);
            SDL_SetTextureBlendMode(in, SDL_BLENDMODE_NONE);
        }
    }
    SDL_SetRenderTarget(renderer, NULL);""")
edit("/* Shrink the picture step by step", "static SDL_Texture *ui_frost_tmp = NULL;       /* v110y: work space for the frost */\nstatic int ui_frost_w = 0, ui_frost_h = 0;\n\n/* Shrink the picture step by step")

# ---- the glass itself ----
edit("static void ui_liquid(const SDL_Rect *t,", "static void ui_rr_line(const SDL_Rect *t, int r, int a);       /* v110y: defined further down */\n\nstatic void ui_liquid(const SDL_Rect *t,")
edit("SDL_Texture *bt = ui_lg_src ? ui_lg_src : ui_blur_tex[1];", "SDL_Texture *bt = ui_lg_src ? ui_lg_src : ui_blur_tex[2];")
edit("""    ta = FFMIN(ta + ui_glass_boost(), 230);                                /* v103z4 */""",
"""    if (!ui_lg_rim) {                           /* v110y: panels and the bar; floating buttons keep their own tint */
        if (cfg_light && shadow) {              /* Light: milky white */
            tr = tg = tb = 244;
            ta = 178;
        } else {                                /* Dark (the bar over video is always dark): denser on a bright picture */
            tr = tg = 24;
            tb = 26;
            ta = FFMIN((shadow ? 115 : 125) + ui_glass_boost(), 225);
        }
    } else {
        ta = FFMIN(ta + ui_glass_boost(), 230);                            /* v103z4 */
    }""")
edit("""    }                                           /* the panels have no highlight and no bright rim: plain glass */""",
"""    }                                           /* the panels have no highlight and no bright rim: plain glass */
    if (shadow)
        ui_rr_line(t, r, 34);                   /* v110y: a very faint edge */""")
edit("    ui_lg_lens = 14.0;\n", "    ui_lg_lens = 0.0;                           /* v110y: no bend at the edge */\n")
edit("    ui_lg_rim = 1;\n    ui_liquid(t, t->h / 2,", "    ui_lg_rim = 1;                              /* keeps this control's own dark tint */\n    ui_liquid(t, t->h / 2,")
edit("vs[j].color.a * 0.35 * ui_lg_fade", "0")             # no highlight
edit("vr[j].color.a * 0.55 * ui_lg_fade", "vr[j].color.a * 0.15 * ui_lg_fade")

# ---- dark text on the Light look ----
edit("    if (!cfg_solid)\n        return 0;\n    ui_solid_fill(&fr, &fg, &fb);\n    return ui_solid_light(fr, fg, fb);",
     "    if (!cfg_solid)\n        return cfg_light;                       /* v110y */\n    ui_solid_fill(&fr, &fg, &fb);\n    return ui_solid_light(fr, fg, fb);")
edit("    ui_ink_dark = ink;\n}\n\n/* Dark liquid glass", "    ui_ink_dark = cfg_light ? 1 : ink;          /* v110y: dark text on light frost */\n}\n\n/* Dark liquid glass")
edit("30 + 2 * cfg_tint, 1);\n    ui_lg_src = NULL;\n", "30 + 2 * cfg_tint, 1);\n    ui_lg_src = NULL;\n    ink = cfg_light ? 1 : ink;                  /* v110y */\n")
edit("55 + cfg_tint, 1);\n        ui_lg_src = NULL;\n        ui_ink_dark = ink;\n", "55 + cfg_tint, 1);\n        ui_lg_src = NULL;\n        ui_ink_dark = cfg_light ? 1 : ink;      /* v110y */\n", 2)

# the small pills of the Preferences: white on Light
edit("""    if (cfg_solid) {                            /* Solid: a plain fill, so rows do not show through the text */""",
"""    if (cfg_light) {                            /* v110y: a white pill */
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 150);
        ui_pill(t);
        return;
    }
    if (cfg_solid) {                            /* Solid: a plain fill, so rows do not show through the text */""")
# no dark veils on light panels
edit("if (!cfg_solid && veil > 0.0 && sh > 4)", "if (!cfg_light && veil > 0.0 && sh > 4)")
edit("if (!cfg_solid && ui_pk_sc > 0.0)", "if (!cfg_light && ui_pk_sc > 0.0)")
edit('ui_ink_dark = 0;                            /* the pill is smoked: white text on it, in Solid too */',
     'ui_ink_dark = cfg_light;                    /* v110y */')

edit("static void ui_rr_line(const SDL_Rect *t, int r, int alpha);\n", "")     # declared earlier now

open(PATH, "w", encoding="utf-8").write(src)
print("v110y applied:", done, "edits")
