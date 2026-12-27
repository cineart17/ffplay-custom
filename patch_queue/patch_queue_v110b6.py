#!/usr/bin/env python3
# v110b6: swipe on a grid tile's volume and seek bars; Recent no longer lists deleted files.
# Run inside ~/build/ffmpeg-6.1.1, after v110b5. Running it twice changes nothing.
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
done = skipped = failed = 0

def edit(name, old, new):
    """Replace one exact piece of text. 'new' already there means it was applied before."""
    global src, done, skipped, failed
    if new in src:
        skipped += 1
    elif src.count(old) == 1:
        src = src.replace(old, new)
        done += 1
    else:
        failed += 1
        print("FAILED:", name, "(found %d times)" % src.count(old))

# ---- swipes on a tile's bars
edit("tile bar swipes",
"""        if (ui_tg_focus >= 0) {                     /* v110b5: one tile per swipe or notch */""",
"""        int mx, my, on_vol = 0, on_seek = 0, slot = -1;     /* v110b6 */

        SDL_GetMouseState(&mx, &my);
        {
            SDL_Point p = { mx, my };

            for (i = 0; i < ui_tg_nhit && !on_vol && !on_seek; i++) {
                on_vol = ui_tg_ctl[i].vol.w > 0 &&          /* the slider is open: it or its speaker */
                         (SDL_PointInRect(&p, &ui_tg_ctl[i].vol) || SDL_PointInRect(&p, &ui_tg_hit[i].spk));
                on_seek = SDL_PointInRect(&p, &ui_tg_ctl[i].seek);
                slot = ui_tg_hit[i].slot;
            }
        }
        if ((on_vol || on_seek) && slot >= 0 && ui_tabs[slot].is) {
            VideoState *tile = ui_tabs[slot].is;
            double ay = e->wheel.y;
            int k;

#if SDL_VERSION_ATLEAST(2, 0, 18)
            ay = e->wheel.preciseY;
#endif
            if (e->wheel.direction == SDL_MOUSEWHEEL_FLIPPED)
                ay = -ay;
            k = ui_vol_wheel(ay);                   /* small touchpad moves add up to whole steps */
            if (on_seek && k)
                ui_seek_relative(tile, -k * ui_seek_len(tile));     /* same direction as the main seek bar */
            for (; on_vol && k; k += k > 0 ? -1 : 1)
                update_volume(tile, k > 0 ? -1 : 1, 0);             /* same direction as the main volume bar */
        } else if (ui_tg_focus >= 0) {              /* v110b5: one tile per swipe or notch */""")

# ---- Recent: look at the files again each time the card opens
edit("declarations",
"""static void ui_recent_clear(void);
""",
"""static void ui_recent_clear(void);
static void ui_recent_refresh(void);            /* v110b6 */
static unsigned ui_recent_off;                  /* v110b6: bit i = entry i cannot be opened just now */
""")

edit("refresh",
"""static void ui_recent_add(const char *name)
{""",
"""/* v110b6: deleted files leave the list. A file whose whole folder is missing may be on an unplugged drive,
   so it is only hidden, and comes back with the drive. ReCap keeps its own log and is not touched. */
static void ui_recent_refresh(void)
{
    int i;

    ui_recent_count();
    ui_recent_prune();
    ui_recent_off = 0;
    for (i = 0; i < ui_recent_n; i++)
        if (ui_file_missing_now(ui_recent[i]))
            ui_recent_off |= 1u << i;
}

static void ui_recent_add(const char *name)
{""")

edit("list moved",
"""    ui_recent[0] = copy;
    ui_recent_write();""",
"""    ui_recent[0] = copy;
    ui_recent_off = 0;                          /* v110b6: the places changed */
    ui_recent_write();""")

edit("hide rows",
"""            ui_pb_add(r, &n, UI_PB_RECENT, i, UI_PB_ROW);""",
"""            if (!(ui_recent_off & (1u << i)))   /* v110b6 */
                ui_pb_add(r, &n, UI_PB_RECENT, i, UI_PB_ROW);""")

edit("refresh on open",
"""    } else {
        ui_info_mode = mode;
        ui_info_open = 1;""",
"""    } else {
        if (mode == 4)                          /* v110b6: the Recent card */
            ui_recent_refresh();
        ui_info_mode = mode;
        ui_info_open = 1;""")

if failed:
    print("FAILED: %d edit(s); nothing was written." % failed)
    sys.exit(1)
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("applied %d, already there %d, of %d edits" % (done, skipped, done + skipped))
