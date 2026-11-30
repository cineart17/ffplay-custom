#!/usr/bin/env python3
"""v77, on top of v76: List view small tiles
  - only the title under a tile (videos too: no artist, no track number)
  - five tile sizes instead of three (two larger ones)
  - the tile that is dragged has the size of the list's tiles (8% larger), not a fixed large size
Run from ~/build/ffmpeg-6.1.1:  python3 ~/build/patch_queue_v77.py [fftools/ffplay.c]
Nothing is written unless every edit matches exactly once. A second run changes nothing."""
import sys

PATH = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
applied = 0


def edit(name, old, new):
    global src, applied
    n = src.count(old)
    if src.count(new) >= 1:
        pass                                    # already applied
    elif n == 1:
        src = src.replace(old, new)
        applied += 1
    else:
        print("v77: FAILED at '%s' (old text found %d times)" % (name, n))
        sys.exit(1)


edit("size comment",
     "0 = smaller, 1 = small, 2 = large */\nstatic int     cfg_tv_list",
     "0 = smaller, 1 = small, 2 = large, v77: 3 = larger, 4 = largest */\nstatic int     cfg_tv_list")

edit("size parse",
     "cfg_tv_size = av_clip(n, 0, 2);         /* v75 */",
     "cfg_tv_size = av_clip(n, 0, 4);         /* v75 (v77: five sizes) */")

edit("size saved comment",
     "0 = smaller, 1 = small, 2 = large\\ntiles_view",
     "0 = smaller, 1 = small, 2 = large, 3 = larger, 4 = largest\\ntiles_view")

edit("size button",
     "    cfg_tv_size = (cfg_tv_size + 1) % 3;\n",
     "    cfg_tv_size = (cfg_tv_size + 1) % 5;        /* v77: five sizes */\n")

edit("title size",
     "} UiTvLL;\n",
     """} UiTvLL;

/* v77: the size of the title under a tile of the List view (it grows a little with the tiles) */
static int ui_tv_lpx(int sm)
{
    static const int pxs[2][5] = { { 11, 12, 13, 14, 15 }, { 11, 11, 11, 12, 13 } };

    return pxs[sm ? 1 : 0][av_clip(cfg_tv_size, 0, 4)];
}
""")

edit("tile heights",
     """        static const int ths[2][3] = { { 46, 62, 80 }, { 34, 44, 56 } };

        L->th = ths[sm ? 1 : 0][av_clip(cfg_tv_size, 0, 2)];""",
     """        static const int ths[2][5] = { { 46, 62, 80, 104, 130 }, { 34, 44, 56, 72, 90 } };     /* v77: five sizes */

        L->th = ths[sm ? 1 : 0][av_clip(cfg_tv_size, 0, 4)];""")

edit("title room",
     "    L->lab = sm ? 18 : (cfg_tv_size == 2 ? 25 : 22);\n",
     """    {                                           /* v77: the room for the title grows with the tiles */
        static const int labs[2][5] = { { 22, 22, 25, 28, 31 }, { 18, 18, 18, 20, 22 } };

        L->lab = labs[sm ? 1 : 0][av_clip(cfg_tv_size, 0, 4)];
    }
""")

edit("title text size",
     "px = sm ? 11 : (cfg_tv_size == 2 ? 13 : cfg_tv_size == 0 ? 11 : 12);",
     "px = ui_tv_lpx(sm);")

edit("title only",
     "        if (aud) {                                              /* only the title of a song; the matched letters move with it */\n",
     "        (void)aud;\n        {                                                       /* v77: only the title, of a video too; the matched letters move with it */\n")

edit("drag size",
     """            g.w = asp > 0.0 ? (int)(g.h * asp) : g.h;
            g.x = ui_hov_x - g.w / 2;""",
     """            g.w = asp > 0.0 ? (int)(g.h * asp) : g.h;
            if (cfg_tv_list) {                  /* v77: in the List view it is the size of the tiles (a touch larger) */
                UiTvLL gl;
                int maxw;

                ui_tv_ll(W, sm, !ui_tv_has_video(), 1, &gl);
                maxw = (int)(gl.tw * 1.08 + 0.5);
                g.h = (int)(gl.th * 1.08 + 0.5);
                g.w = asp > 0.0 ? (int)(g.h * asp) : g.h;
                if (g.w > maxw) {               /* a very wide picture: the same fit as in its place in the list */
                    g.w = maxw;
                    g.h = (int)(g.w / asp);
                }
            }
            g.x = ui_hov_x - g.w / 2;""")

open(PATH, "w", encoding="utf-8").write(src)
print("v77: %d edits applied to %s" % (applied, PATH))
