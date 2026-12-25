#!/usr/bin/env python3
# v107 -> v107b: the tile menus are drawn after the seek and volume bars, so nothing covers them.
# Run from ~/build/ffmpeg-6.1.1
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8", errors="surrogateescape").read()

def edit(old, new, count=1):
    global src
    n = src.count(old)
    if n != count:
        sys.exit("v107b NOT applied, nothing changed: expected %d, found %d of:\n%s" % (count, n, old))
    src = src.replace(old, new)

if "ui_tile_menus_draw" in src:
    sys.exit("v107b is already applied.")

edit("static void ui_tvc_draw(VideoState *is);\n",
     "static void ui_tvc_draw(VideoState *is);\n"
     "static void ui_tile_menus_draw(VideoState *is);        /* v107b */\n")

# no longer drawn with the tiles
edit("""    if (ui_tvc_open)
        ui_tvc_draw(is);
    if (ui_tvp_open)
        ui_tvp_draw(is);                        /* v74 */
""", "")

edit("/* v106: the whole path, without asking the drive",
     """/* v107b: the tile menus go over the bars of the large tile, so they are drawn after ui_draw() */
static void ui_tile_menus_draw(VideoState *is)
{
    if (!is || !ui_tv_on(is))
        return;
    ui_ink_dark = 0;
    if (ui_tvc_open)
        ui_tvc_draw(is);
    if (ui_tvp_open)
        ui_tvp_draw(is);                        /* v74 */
}

/* v106: the whole path, without asking the drive""")

# the plain frame
edit("""    ui_titlebar_draw(is);
    ui_menu_stream = is;
    ui_menu_draw();
""", """    ui_titlebar_draw(is);
    ui_tile_menus_draw(is);                     /* v107b */
    ui_menu_stream = is;
    ui_menu_draw();
""")

# the glass frame (a message or a card is up)
edit("""    ui_menu_stream = is;
    ui_menu_draw();
    ui_ink_dark = 0;                            /* the glass is smoked: white text on it */
""", """    ui_tile_menus_draw(is);                     /* v107b */
    ui_menu_stream = is;
    ui_menu_draw();
    ui_ink_dark = 0;                            /* the glass is smoked: white text on it */
""")

open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("v107b applied.")
