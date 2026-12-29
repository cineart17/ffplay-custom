#!/usr/bin/env python3
# v110zs: font buttons lined up, chevron on Installed, no text cursor on the back button
# Run from ~/build/ffmpeg-6.1.1
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
if "v110zs" in s:
    sys.exit("v110zs is already applied, nothing changed")

def edit(old, new):
    global s
    if s.count(old) != 1:
        sys.exit("FAILED (%d matches), nothing written: %s" % (s.count(old), old[:70]))
    s = s.replace(old, new)

# 1. the back button was registered as a text box
edit("            ui_ib_add(&back);\n", "            /* v110zs: a button, so no I-beam here */\n")

# 2. the samples are smaller and sit on the same baseline as the names
edit("""    static SDL_Renderer *made_for[4];
    SDL_Rect d;""", """    static SDL_Renderer *made_for[4];
    static int asc[4];                  /* v110zs: where the baseline is in each sample */
    TTF_Font *lf;
    SDL_Rect d;""")
edit("""        f = TTF_OpenFont(file, 26);
        if (!f)
            return;""", """        f = TTF_OpenFont(file, 20);
        if (!f)
            return;
        TTF_SetFontHinting(f, TTF_HINTING_LIGHT);
        asc[k] = TTF_FontAscent(f);""")
edit("""    d.x = cx - d.w / 2;
    d.y = cy - d.h / 2;
    SDL_SetTextureColorMod(tex[k], ink, ink, ink);""", """    d.x = cx - d.w / 2;
    d.y = cy - d.h / 2;
    lf = ui_font(15);                   /* the size of the name beside it */
    if (lf)
        d.y = cy - TTF_FontHeight(lf) / 2 + TTF_FontAscent(lf) - asc[k];
    SDL_SetTextureColorMod(tex[k], ink, ink, ink);""")

# 3. sample and name are centred as one group
edit("show = lw + 44 <= b.w - 8;", "show = lw + 34 <= b.w - 8;")
edit("ui_font_sample(i, cx - lw / 2 - 6, cy, 245);", "ui_font_sample(i, cx - (lw + 34) / 2 + 14, cy, 245);")
edit("ui_label(cx - lw / 2 + 14, cy, t, 15,", "ui_label(cx - (lw + 34) / 2 + 34, cy, t, 15,")

# 4. Installed opens a list: a chevron after the name
edit("""                        ui_fit_text(t, 15, b.w - 10);
                        ui_label_c(cx, cy, t, 15, 245, 245, 245, 255);""", """                        int w;

                        ui_fit_text(t, 15, b.w - 30);
                        w = ui_text_width(t, 15);
                        ui_label(cx - (w + 18) / 2, cy, t, 15, 245, 245, 245, 255);
                        ui_path_icon("M9 6l6 6-6 6", cx - (w + 18) / 2 + w + 4, cy - 7, 14, 220);""")
open(P, "w", encoding="utf-8").write(s)
print("v110zs applied")
