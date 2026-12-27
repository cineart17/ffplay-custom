#!/usr/bin/env python3
"""v110s: ReCap artist page: songs 1-5 left and 6-10 right, the library fills the window in rows,
and a scroll bar shows under it when there is more to the side.
Run from ~/build/ffmpeg-6.1.1"""
import sys

PATH = "fftools/ffplay.c"
MARK = "ui_al_bar_event"
src = open(PATH, encoding="utf-8").read()
if MARK in src:
    sys.exit("Already applied")


def patch(name, old, new):
    global src
    found = src.count(old)
    if found != 1:
        sys.exit("FAILED: %s (found %d times). Nothing was written." % (name, found))
    src = src.replace(old, new)
    print("ok:", name)


patch("scroll bar state",
"""static SDL_Rect ui_al_row[2];
""",
"""static SDL_Rect ui_al_row[2];
static SDL_Rect ui_al_bar[2], ui_al_thumb[2];   /* v110s: the scroll bar under each grid */
static int ui_al_drag = -1, ui_al_grab;         /* the bar being dragged, and where its thumb is held */
""")

patch("rows of tiles and the scroll bar",
"""/* one row of tiles that scrolls sideways */
static void ui_al_strip(int c, int x, int y, int w)
{
    int i, hot, nud, size = UI_RC_TILE, step = size + UI_RC_GAP;
    SDL_Rect clip = { x, ui_rc_body.y, w, ui_rc_body.h };
""",
"""/* v110s: the bar under a grid */
static void ui_al_scrollbar(int c, int x, int y, int w)
{
    int h = FFMAX(UI_RS(6), 4), tw, hot;
    SDL_Point m;

    tw = FFMIN(FFMAX((int)((double)w * w / (w + ui_al_smax[c])), UI_RS(36)), w);
    ui_al_bar[c] = (SDL_Rect){ x, y - UI_RS(5), w, h + UI_RS(10) };     /* easier to hit than it looks */
    ui_al_thumb[c] = (SDL_Rect){ x + (int)((double)(w - tw) * ui_al_side[c] / ui_al_smax[c]), y, tw, h };
    SDL_GetMouseState(&m.x, &m.y);
    hot = ui_al_drag == c || (ui_al_drag < 0 && SDL_PointInRect(&m, &ui_al_bar[c]));
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 28);
    ui_pill(&(SDL_Rect){ x, y, w, h });
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 200 : 110);
    ui_pill(&ui_al_thumb[c]);
}

static void ui_al_bar_to(int c, int mx)         /* put the thumb where the mouse holds it */
{
    int room = ui_al_bar[c].w - ui_al_thumb[c].w;

    if (room > 0)
        ui_al_side[c] = av_clip((int)lround((double)(mx - ui_al_grab - ui_al_bar[c].x) * ui_al_smax[c] / room),
                                0, ui_al_smax[c]);
}

/* press, drag and let go of a bar; 1 = the event was for a bar */
static int ui_al_bar_event(const SDL_Event *e)
{
    int c;

    if (e->type == SDL_MOUSEBUTTONDOWN && e->button.button == SDL_BUTTON_LEFT) {
        SDL_Point pt = { e->button.x, e->button.y };

        for (c = 0; c < 2; c++)
            if (SDL_PointInRect(&pt, &ui_al_bar[c]) && SDL_PointInRect(&pt, &ui_rc_body)) {
                int on = pt.x >= ui_al_thumb[c].x && pt.x < ui_al_thumb[c].x + ui_al_thumb[c].w;

                ui_al_drag = c;
                ui_al_grab = on ? pt.x - ui_al_thumb[c].x : ui_al_thumb[c].w / 2;
                ui_al_bar_to(c, pt.x);
                return 1;
            }
        ui_al_drag = -1;
    } else if (ui_al_drag >= 0 && e->type == SDL_MOUSEMOTION) {
        if (e->motion.state & SDL_BUTTON_LMASK) {
            ui_al_bar_to(ui_al_drag, e->motion.x);
            return 1;
        }
        ui_al_drag = -1;                        /* let go somewhere we did not hear of */
    } else if (ui_al_drag >= 0 && e->type == SDL_MOUSEBUTTONUP && e->button.button == SDL_BUTTON_LEFT) {
        ui_al_drag = -1;
        return 1;
    }
    return 0;
}

/* a grid of tiles that scrolls sideways, as many rows as fit above bottom; returns the y below it */
static int ui_al_strip(int c, int x, int y, int w, int bottom)
{
    int i, hot, nud, size = UI_RC_TILE, step = size + UI_RC_GAP;
    int rowh = size + UI_RC_TILETXT + UI_RC_GAP, barh = UI_RS(16), rows, vis, cols, byrow;
    SDL_Rect clip = { x, ui_rc_body.y, w, ui_rc_body.h };
""")

patch("grid size",
"""    y += UI_RC_TITLEH;
    ui_al_row[c] = (SDL_Rect){ x, y, w, size + UI_RC_TILETXT };
    ui_al_smax[c] = FFMAX(ui_al_nm[c] * step - UI_RC_GAP - w, 0);
    ui_al_side[c] = av_clip(ui_al_side[c], 0, ui_al_smax[c]);
""",
"""    y += UI_RC_TITLEH;
    vis = FFMAX((w + UI_RC_GAP) / step, 1);
    rows = FFMAX((bottom - y - barh + UI_RC_GAP) / rowh, 1);
    byrow = ui_al_nm[c] <= rows * vis;          /* all in view: read across. Else down, then to the side */
    cols = byrow ? vis : (ui_al_nm[c] + rows - 1) / rows;
    if (byrow)
        rows = FFMAX((ui_al_nm[c] + vis - 1) / vis, 1);
    else
        rows = FFMIN(rows, ui_al_nm[c]);
    ui_al_row[c] = (SDL_Rect){ x, y, w, rows * rowh - UI_RC_GAP };
    ui_al_smax[c] = byrow ? 0 : FFMAX(cols * step - UI_RC_GAP - w, 0);
    ui_al_side[c] = av_clip(ui_al_side[c], 0, ui_al_smax[c]);
""")

patch("nothing found height",
"""                 245, 245, 245, 140);
        return;
    }
    SDL_RenderSetClipRect(renderer, &clip);
""",
"""                 245, 245, 245, 140);
        return y + UI_RS(30);
    }
    SDL_RenderSetClipRect(renderer, &clip);
""")

patch("tile places",
"""        int tx = x + i * step - ui_al_side[c];
        static UiRcTop s;
        SDL_Rect seen;

        if (tx + size < x || tx > x + w)
            continue;
""",
"""        int col = byrow ? i % cols : i / rows, row = byrow ? i / cols : i % rows;
        int tx = x + col * step - ui_al_side[c], ty = y + row * rowh;
        static UiRcTop s;
        SDL_Rect seen;

        if (tx + size < x || tx > x + w || ty + rowh < ui_rc_body.y || ty > ui_rc_body.y + ui_rc_body.h)
            continue;
""")

patch("tile drawing",
"""        nud = ui_rc_spot(seen.x, y, seen.w, size + UI_RC_TILETXT, UI_RC_H_LIB, c * UI_AL_SHOW + i, &hot);
        ui_rc_tile(tx, y - nud / 2, size, &s);
        ui_rc_text(tx, y + size + UI_RS(11), f->name, UI_RC_PX_SUB, size, hot ? 255 : 220);
    }
    SDL_RenderSetClipRect(renderer, &ui_rc_body);
}
""",
"""        nud = ui_rc_spot(seen.x, ty, seen.w, size + UI_RC_TILETXT, UI_RC_H_LIB, c * UI_AL_SHOW + i, &hot);
        ui_rc_tile(tx, ty - nud / 2, size, &s);
        ui_rc_text(tx, ty + size + UI_RS(11), f->name, UI_RC_PX_SUB, size, hot ? 255 : 220);
    }
    SDL_RenderSetClipRect(renderer, &ui_rc_body);
    y += rows * rowh - UI_RC_GAP;
    if (ui_al_smax[c])
        ui_al_scrollbar(c, x, y + UI_RS(6), w);
    return y + barh;
}
""")

patch("both grids",
"""static int ui_al_draw(int x, int y, int w, const char *artist)
{
    int two = w >= UI_RC_TWOCOL, cw = two ? (w - UI_RC_COLGAP) / 2 : w;
    int rowh = UI_RC_TITLEH + UI_RC_TILE + UI_RC_TILETXT + UI_RC_SECGAP;
""",
"""static int ui_al_draw(int x, int y, int w, const char *artist, int bottom)
{
    int two = w >= UI_RC_TWOCOL, cw = two ? (w - UI_RC_COLGAP) / 2 : w;
    int a, b;
""")

patch("grid heights",
"""    ui_al_strip(0, x, y, cw);
    ui_al_strip(1, two ? x + cw + UI_RC_COLGAP : x, two ? y : y + rowh, cw);
    SDL_UnlockMutex(ui_al_mu);
    return y + (two ? rowh : 2 * rowh);
}
""",
"""    if (two) {
        a = ui_al_strip(0, x, y, cw, bottom);
        b = ui_al_strip(1, x + cw + UI_RC_COLGAP, y, cw, bottom);
        a = FFMAX(a, b);
    } else {                                    /* one under the other: they share the height */
        a = ui_al_strip(0, x, y, cw, y + (bottom - y - UI_RC_SECGAP) / 2);
        a = ui_al_strip(1, x, a + UI_RC_SECGAP, cw, bottom);
    }
    SDL_UnlockMutex(ui_al_mu);
    return a;
}
""")

patch("forget old bars",
"""    memset(ui_al_row, 0, sizeof(ui_al_row));    /* v110o */
""",
"""    memset(ui_al_row, 0, sizeof(ui_al_row));    /* v110o */
    memset(ui_al_bar, 0, sizeof(ui_al_bar));    /* v110s */
""")

patch("songs 1 to 5, then 6 to 10",
"""                ui_rc_row(x + rank % cols * (cw + UI_RC_COLGAP), y + rank / cols * UI_RC_LINE, cw, rank + 1, i,
""",
"""                ui_rc_row(x + (cols > 1 ? rank / 5 : 0) * (cw + UI_RC_COLGAP),          /* v110s */
                          y + (cols > 1 ? rank % 5 : rank) * UI_RC_LINE, cw, rank + 1, i,
""")

patch("library fills the window",
"""        y += (rank + cols - 1) / cols * UI_RC_LINE;
        y = ui_al_draw(x, y + UI_RC_SECGAP, w, a->name);        /* v110o */
""",
"""        y += (cols > 1 ? FFMIN(rank, 5) : rank) * UI_RC_LINE;
        y = ui_al_draw(x, y + UI_RC_SECGAP, w, a->name, top + ui_rc_body.h - UI_RS(8));     /* v110o, v110s */
""")

patch("bar gets the mouse",
"""    else if (e->type == SDL_KEYDOWN && e->key.keysym.sym == SDLK_ESCAPE) {
        if (ui_rc_art_open >= 0)
""",
"""    else if (ui_al_bar_event(e))                /* v110s */
        ;
    else if (e->type == SDL_KEYDOWN && e->key.keysym.sym == SDLK_ESCAPE) {
        if (ui_rc_art_open >= 0)
""")

open(PATH, "w", encoding="utf-8").write(src)
print("Done: v110s")
