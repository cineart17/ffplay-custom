#!/usr/bin/env python3
"""v110h: the queue button opens the song's queue inside the grown tile.
Needs v110g. Run from ~/build/ffmpeg-6.1.1."""
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8", errors="surrogateescape").read()


def patch(label, old, new):
    global src
    n = src.count(old)
    if n != 1:
        sys.exit("FAILED: %s (found %d times). Nothing was written." % (label, n))
    src = src.replace(old, new)
    print("ok:", label)


if "ui_tg_qslot" in src:
    sys.exit("Already applied")
if "ui_tg_ms_press" not in src:
    sys.exit("FAILED: apply v110g first. Nothing was written.")

patch("queue panel", """static int ui_tg_music(int slot, const SDL_Rect *pic)
{
""", """/* v110h: the queue of a grown song tile */
#define UI_TG_QROW 34
#define UI_TG_QTOP 84                           /* below the tile's own buttons and the heading */
static int ui_tg_qslot = -1;                    /* the tab whose queue is up */
static double ui_tg_qscroll;                    /* below 0 = not placed yet */
static SDL_Rect ui_tg_qback;

static int ui_tg_q_on(int slot)
{
    return slot >= 0 && ui_tg_qslot == slot && ui_tg_focus == slot;
}

static void ui_tg_q_clamp(int h)
{
    double max = FFMAX(q_count * UI_TG_QROW - (h - UI_TG_QTOP - 8), 0);

    ui_tg_qscroll = av_clipd(ui_tg_qscroll, 0, max);
}

static void ui_tg_q_draw(int slot, const SDL_Rect *pic, SDL_Point m)
{
    Tab *keep = cur_tab;
    SDL_Rect old, list = { pic->x, pic->y + UI_TG_QTOP, pic->w, pic->h - UI_TG_QTOP - 8 };
    int clipped = SDL_RenderIsClipEnabled(renderer), i, r, g, b, cx = pic->x + pic->w / 2;
    char name[320];

    if (list.h < UI_TG_QROW)
        return;
    cur_tab = &ui_tabs[slot];
    if (ui_tg_qscroll < 0)                      /* opens with two items above the playing one */
        ui_tg_qscroll = FFMAX(q_pos - 2, 0) * UI_TG_QROW;
    ui_tg_q_clamp(pic->h);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 14, 12, 16, 238);
    ui_rr_fill(pic, 10);
    ui_col_pick(cfg_seekc, &r, &g, &b);
    snprintf(name, sizeof(name), "Queue  \\xc2\\xb7  %d", q_count);
    ui_label_c(cx, pic->y + 26, name, 18, 255, 255, 255, 235);
    ui_tg_qback = (SDL_Rect){ cx - 70, pic->y + 46, 140, 28 };
    ui_label_c(cx, pic->y + 60, "Back to song", 14, 255, 255, 255, SDL_PointInRect(&m, &ui_tg_qback) ? 255 : 140);
    SDL_RenderGetClipRect(renderer, &old);
    SDL_RenderSetClipRect(renderer, &list);
    for (i = 0; i < q_count; i++) {
        SDL_Rect row = { pic->x, list.y + i * UI_TG_QROW - (int)ui_tg_qscroll, pic->w, UI_TG_QROW };
        int hot = SDL_PointInRect(&m, &row) && SDL_PointInRect(&m, &list), now = i == q_pos;

        if (row.y + row.h < list.y || row.y > list.y + list.h)
            continue;
        ui_tv_name(q_items[i], name, sizeof(name));
        ui_fit_text(name, 16, pic->w - 64);
        ui_label_c(cx, row.y + UI_TG_QROW / 2, name, 16, now ? r : 255, now ? g : 255, now ? b : 255, now || hot ? 255 : 160);
    }
    SDL_RenderSetClipRect(renderer, clipped ? &old : NULL);
    cur_tab = keep;
}

static int ui_tg_music(int slot, const SDL_Rect *pic)
{
""")

patch("no hover under the queue", "(ui_tg_focus < 0 || ui_tg_focus == slot);\n        if (ui_tg_over) {",
      "(ui_tg_focus < 0 || ui_tg_focus == slot) && !ui_tg_q_on(slot);\n        if (ui_tg_over) {")
patch("draw it", "        ;                                           /* v110c: a song: its own music screen */\n",
      "        if (ui_tg_q_on(slot))                       /* v110h */\n            ui_tg_q_draw(slot, &pic, m);\n"
      "        /* v110c: a song: its own music screen */\n")

patch("press in the queue", """    if (!ui_tg_ms_over(slot, p))
        return 0;
""", """    if (!ui_tg_ms_over(slot, p))
        return 0;
    if (ui_tg_q_on(slot)) {                     /* v110h: a row plays, Back closes, nothing falls through */
        int top = ui_tg_mv[slot].pic.y + UI_TG_QTOP, at;

        if (SDL_PointInRect(&p, &ui_tg_qback)) {
            ui_tg_qslot = -1;
            return 1;
        }
        if (p.y < top || ui_tg_qscroll < 0)
            return 1;
        at = (int)((p.y - top + (int)ui_tg_qscroll) / UI_TG_QROW);
        cur_tab = t;
        if (at >= 0 && at < q_count && at != q_pos) {
            q_forced = at;
            ui_user_skip = 1;
            if (t == keep)
                ui_end_current(t->is);
            else
                ui_bg_next(t);
        }
        cur_tab = keep;
        return 1;
    }
""")
patch("queue button", """    if (SDL_PointInRect(&v, &ui_tg_mv[slot].bt[4])) {   /* the queue lives on the tab's own screen */
        ui_tg_close();
        ui_tab_request(slot);
        return 1;
    }
""", """    if (SDL_PointInRect(&v, &ui_tg_mv[slot].bt[4])) {   /* v110h: the tile grows and shows its queue */
        ui_tg_focus = slot;
        ui_tg_qslot = slot;
        ui_tg_qscroll = -1;
        return 1;
    }
""")

patch("wheel in the queue", "            for (i = 0; i < ui_tg_nhit; i++)        /* v110g: lyrics and volume in a song tile */\n", """            if (ui_tg_q_on(ui_tg_qslot) && ui_tg_mv[ui_tg_qslot].live && SDL_PointInRect(&p, &ui_tg_mv[ui_tg_qslot].pic)) {
                Tab *keep = cur_tab;                /* v110h */

                cur_tab = &ui_tabs[ui_tg_qslot];
                ui_tg_qscroll = FFMAX(ui_tg_qscroll, 0) - ay * UI_TG_QROW;
                ui_tg_q_clamp(ui_tg_mv[ui_tg_qslot].pic.h);
                cur_tab = keep;
                if (is)
                    is->force_refresh = 1;
                return 1;
            }
            for (i = 0; i < ui_tg_nhit; i++)        /* v110g: lyrics and volume in a song tile */
""")
patch("Esc", "        if (k == SDLK_ESCAPE && ui_tg_focus >= 0)       /* v110b5: first back to the grid */\n",
      "        if (k == SDLK_ESCAPE && ui_tg_q_on(ui_tg_qslot))    /* v110h: first the queue */\n            ui_tg_qslot = -1;\n"
      "        else if (k == SDLK_ESCAPE && ui_tg_focus >= 0)  /* v110b5: first back to the grid */\n")
patch("shrunk tile", "        ui_tg_mv[k].live = 0;\n", "        ui_tg_mv[k].live = 0;\n    if (ui_tg_qslot != ui_tg_focus)\n        ui_tg_qslot = -1;\n")

open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("Done: v110h")
