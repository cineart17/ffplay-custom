#!/usr/bin/env python3
"""v110b1: the tab grid scrolls when a tile is dragged near its edge. Run in ~/build/ffmpeg-6.1.1 (needs v110b)."""
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(path, encoding="utf-8").read()
if "UI_TG_AUTO_EDGE" in src:
    sys.exit("v110b1 is already applied; nothing changed.")
if "ui_tg_drag_end" not in src:
    sys.exit("This needs v110b first; nothing changed.")
done, bad = 0, []

def edit(old, new, count=1):
    global src, done
    n = src.count(old)
    if n != count:
        bad.append("expected %d, found %d: %s" % (count, n, old.strip()[:80]))
        return
    src = src.replace(old, new)
    done += 1

edit("""#define UI_TG_GRIP    6 """, """#define UI_TG_AUTO_EDGE  48             /* v110b1: a dragged tile this near the edge scrolls the grid */
#define UI_TG_AUTO_SPEED 900.0          /* pixels a second at the very edge */
#define UI_TG_GRIP    6 """)

# scroll while the tile is held near an edge
edit("""    SDL_GetMouseState(&m.x, &m.y);
    {
        int c = ui_tg_drag.kind == 2""", """    if (ui_tg_drag.kind == 1 && ui_tg_drag.moved && ui_tg_used) {       /* v110b1 */
        int mx, my;
        double at, len = ui_tg_used == 2 ? area.w : area.h, v;

        SDL_GetMouseState(&mx, &my);
        at = ui_tg_used == 2 ? mx - area.x : my - area.y;
        v = at < UI_TG_AUTO_EDGE ? at - UI_TG_AUTO_EDGE : at > len - UI_TG_AUTO_EDGE ? at - (len - UI_TG_AUTO_EDGE) : 0;
        ui_tg_scroll = av_clipd(ui_tg_scroll + av_clipd(v / UI_TG_AUTO_EDGE, -1, 1) * UI_TG_AUTO_SPEED * dt, 0, ui_tg_max);
    }
    SDL_GetMouseState(&m.x, &m.y);
    {
        int c = ui_tg_drag.kind == 2""")

# the reorder check moves from the mouse motion to the drawing, so tiles scrolling under a still mouse count
edit("""                } else if (ui_tg_drag.moved && ui_tg_drag.kind == 1 && ui_tg_drag.slot >= 0 &&
                           av_gettime_relative() - ui_tg_drag.swapped > UI_TG_EASE) {
                    for (i = 0; i < ui_tg_nhit; i++) {
                        SDL_Rect r = ui_tg_hit[i].tile, mid = { r.x + r.w / 4, r.y + r.h / 4, r.w / 2, r.h / 2 };
                        int slot = ui_tg_hit[i].slot;

                        if (slot >= 0 && slot != ui_tg_drag.slot && SDL_PointInRect(&p, &mid)) {
                            ui_tg_reorder(ui_tg_drag.slot, slot);
                            ui_tg_drag.swapped = av_gettime_relative();
                            break;
                        }
                    }
                }
""", """                }
""")
edit("""        ui_tg_an[key].to.w = -1;
    }
""", """        ui_tg_an[key].to.w = -1;
        {                                           /* v110b1: over the middle of another tile: take its place */
            SDL_Point p = { mx, my };
            int k;

            for (k = 0; ui_tg_drag.slot >= 0 && SDL_PointInRect(&p, &area) && now - ui_tg_drag.swapped > UI_TG_EASE &&
                        k < ui_tg_nhit; k++) {
                SDL_Rect r = ui_tg_hit[k].tile, mid = { r.x + r.w / 4, r.y + r.h / 4, r.w / 2, r.h / 2 };
                int other = ui_tg_hit[k].slot;

                if (other >= 0 && other != ui_tg_drag.slot && SDL_PointInRect(&p, &mid)) {
                    ui_tg_reorder(ui_tg_drag.slot, other);
                    ui_tg_drag.swapped = now;
                }
            }
        }
    }
""")

if bad:
    sys.exit("Nothing changed. Failed edits:\n  " + "\n  ".join(bad))
open(path, "w", encoding="utf-8").write(src)
print("v110b1 applied: %d edits" % done)
