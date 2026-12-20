#!/usr/bin/env python3
# patch_queue_v102b.py - on top of v102.
#   1. Queue panel: a "Queue options" strip under the top row. It shows five options instead of the queue (with
#      "Back to queue" in the strip): Clear upcoming, Clear played, Save queue as playlist, Remove missing files,
#      Remove duplicates. Each one tells how many items it took out. The playing item is never touched.
#   2. The menu of a queue item (right-click): Play next and Move to end.
# Run in ~/build:  python3 patch_queue_v102b.py     (a second run changes nothing)
import os, sys

SRC = os.path.expanduser("~/build/ffmpeg-6.1.1/fftools/ffplay.c")
text = open(SRC, encoding="utf-8").read()
failed = 0

def edit(label, old, new):
    """Replace old by new once. Already applied: skipped. Anything else: FAILED."""
    global text, failed
    n = text.count(old)
    if text.count(new) == 1:
        print("already  ", label)
    elif n == 1:
        text = text.replace(old, new)
        print("ok       ", label)
    else:
        print("FAILED   ", label, "(found %d times)" % n)
        failed += 1

edit('queue panel: a strip for Queue options under the top row (sizes)',
r'''#define UI_Q_HEAD 52            /* the top row: add, previous, play/pause, next, shuffle */
''',
r'''#define UI_Q_HEAD1 52           /* the top row: add, previous, play/pause, next, shuffle */
#define UI_Q_OPTH 36            /* v102b: the strip under it: "Queue options" (or "Back to queue") */
#define UI_Q_HEAD (UI_Q_HEAD1 + UI_Q_OPTH)      /* everything above the list */
''')

edit('queue panel: new kinds, the options and the visible rows',
r'''#define UI_Q_XFCHIP 13          /* one of the choices of the crossfade (the number is in the item) */
''',
r'''#define UI_Q_XFCHIP 13          /* one of the choices of the crossfade (the number is in the item) */
#define UI_Q_OPENOPT 14         /* v102b: the "Queue options" / "Back to queue" strip */
#define UI_Q_OPT 15             /* v102b: one of the options (the number is in the item) */

/* v102b: Queue options. The panel shows these rows instead of the queue while ui_q_opts is 1. */
#define UI_Q_NOPT 5
static int ui_q_opts = 0;
static const char *const ui_q_opt_name[UI_Q_NOPT] = { "Clear upcoming", "Clear played", "Save queue as playlist", "Remove missing files",
                                                      "Remove duplicates" };
static const int ui_q_opt_icon[UI_Q_NOPT] = { UI_IC_TRASH, UI_IC_CLOCK, UI_IC_PLNEW, UI_IC_FILE, UI_IC_LIST };
''')

edit('queue panel: while the options show, their rows are the visible ones',
r'''    int room = (wh - 16 - 2 * UI_Q_PAD - UI_Q_HEAD - UI_Q_FOOT) / UI_Q_ROW;

    return av_clip(FFMAX(q_count, 1), 1, av_clip(room, 1, 14));
''',
r'''    int room = (wh - 16 - 2 * UI_Q_PAD - UI_Q_HEAD - UI_Q_FOOT) / UI_Q_ROW;

    if (ui_q_opts)
        return av_clip(UI_Q_NOPT, 1, av_clip(room, 1, 14));     /* v102b: the options */
    return av_clip(FFMAX(q_count, 1), 1, av_clip(room, 1, 14));
''')

edit('queue panel: the strip and the option rows can be hit',
r'''    if (y < top) {                              /* the top row */
        if (y < p->y + UI_Q_PAD)
            return UI_Q_NONE;
''',
r'''    if (y < top) {                              /* the top row */
        if (y < p->y + UI_Q_PAD)
            return UI_Q_NONE;
        if (y >= p->y + UI_Q_PAD + UI_Q_HEAD1)  /* v102b: the strip under it */
            return UI_Q_OPENOPT;
''')

edit('queue panel: a click on an option row',
r'''    slot = (y - top) / UI_Q_ROW;
    if (slot >= ui_q_visible(wh) || ui_q_scroll + slot >= q_count)
        return UI_Q_NONE;
''',
r'''    slot = (y - top) / UI_Q_ROW;
    if (ui_q_opts) {                            /* v102b: the options instead of the items */
        if (slot >= UI_Q_NOPT || slot >= ui_q_visible(wh))
            return UI_Q_NONE;
        *item = slot;
        return UI_Q_OPT;
    }
    if (slot >= ui_q_visible(wh) || ui_q_scroll + slot >= q_count)
        return UI_Q_NONE;
''')

edit('queue panel: the top row keeps its own height',
r'''    cy = p.y + UI_Q_PAD + UI_Q_HEAD / 2;
''',
r'''    cy = p.y + UI_Q_PAD + UI_Q_HEAD1 / 2;
''')

edit('queue panel: draw the strip, and no empty message in the options',
r'''    sep.x = p.x + 16;
    sep.y = top - 1;
    sep.w = p.w - 32;
    sep.h = 1;
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 40);
    SDL_RenderFillRect(renderer, &sep);

    if (q_count == 0)
        ui_label(p.x + 20, top + UI_Q_ROW / 2, "The queue is empty", 18, 220, 220, 220, 150);
''',
r'''    /* v102b: the strip under it: "Queue options", or "Back to queue" while the options are shown */
    sep.x = p.x + 16;
    sep.y = p.y + UI_Q_PAD + UI_Q_HEAD1 - 1;
    sep.w = p.w - 32;
    sep.h = 1;
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 40);
    SDL_RenderFillRect(renderer, &sep);
    cy = p.y + UI_Q_PAD + UI_Q_HEAD1 + UI_Q_OPTH / 2;
    ui_icon(ui_q_opts ? UI_IC_CHEV_L : UI_IC_GEAR, p.x + 20, cy, 16, 240, 240, 240, hk == UI_Q_OPENOPT ? 255 : 175);
    ui_label(p.x + 20 + UI_Q_ICON, cy, ui_q_opts ? "Back to queue" : "Queue options", 18, 240, 240, 240,
             hk == UI_Q_OPENOPT ? 255 : 205);
    if (!ui_q_opts)
        ui_chevron(right - 22, cy, hk == UI_Q_OPENOPT ? 255 : 170);

    sep.x = p.x + 16;
    sep.y = top - 1;
    sep.w = p.w - 32;
    sep.h = 1;
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 40);
    SDL_RenderFillRect(renderer, &sep);

    if (q_count == 0 && !ui_q_opts)
        ui_label(p.x + 20, top + UI_Q_ROW / 2, "The queue is empty", 18, 220, 220, 220, 150);
''')

edit('queue panel: no item rows while the options show',
r'''    for (i = -1; i <= vis && ui_q_scroll + i < q_count; i++) {''',
r'''    for (i = -1; i <= vis && ui_q_scroll + i < (ui_q_opts ? 0 : q_count); i++) {''')

edit('queue panel: draw the option rows',
r'''    SDL_RenderSetClipRect(renderer, NULL);

    /* under the list */''',
r'''    SDL_RenderSetClipRect(renderer, NULL);

    if (ui_q_opts) {                    /* v102b: the options, one row each */
        for (i = 0; i < UI_Q_NOPT && i < vis; i++) {
            ui_fade = ui_cascade(i + 1);
            cy = top + i * UI_Q_ROW + UI_Q_ROW / 2;
            lit = hk == UI_Q_OPT && ui_q_hover_idx == i;
            ui_icon(ui_q_opt_icon[i], p.x + 20 + (int)((1.0 - ui_fade) * 12), cy, 18, 240, 240, 240, lit ? 255 : 190);
            ui_label(p.x + 20 + UI_Q_ICON + (int)((1.0 - ui_fade) * 12), cy, ui_q_opt_name[i], 18, 240, 240, 240, lit ? 255 : 205);
        }
    }

    /* under the list */''')

edit('queue: Play next, Move to end and the Queue options removals',
r'''/* Compare names so that "track2" comes before "track10" */''',
r'''/* v102b: "Play next": the item goes right after the one that plays now (from before it too). Returns 1 if it is the playing
   item (nothing is done), 0 otherwise. */
static int queue_play_next(int idx)
{
    int to;

    if (idx < 0 || idx >= q_count || idx == q_pos)
        return 1;
    to = idx > q_pos ? q_pos + 1 : q_pos;       /* from before the playing item, queue_move takes q_pos down by one */
    queue_move(idx, to);
    q_played[to] = 0;                           /* it is going to be played (again) */
    return 0;
}

/* v102b: "Move to end". Returns 1 if it is the playing item (nothing is done), 0 otherwise. */
static int queue_move_to_end(int idx)
{
    if (idx < 0 || idx >= q_count || idx == q_pos)
        return 1;
    queue_move(idx, q_count - 1);
    q_played[q_count - 1] = 0;                  /* it is going to be played (again) */
    return 0;
}

/* v102b: Queue options. Takes items out of the queue and returns how many. The playing item is never touched.
   what: 0 = the items still to play (after the playing one), 1 = the items that played already,
         2 = the files that are not there any more, 3 = repeats (the first of the same name stays, and the playing one always stays) */
static int queue_drop(int what)
{
    unsigned char *mark;
    int i, j, n = 0;

    if (q_count <= 0)
        return 0;
    mark = av_mallocz(q_count);
    if (!mark)
        return 0;
    for (i = 0; i < q_count; i++) {
        if (i == q_pos)
            continue;                           /* never the playing item */
        if (what == 0) {
            mark[i] = i > q_pos && !q_played[i];
        } else if (what == 1) {
            mark[i] = q_played[i];
        } else if (what == 2) {
            mark[i] = ui_file_missing(q_items[i]);
        } else {
            for (j = 0; j < i && !mark[i]; j++)
                mark[i] = !strcmp(q_items[i], q_items[j]);          /* an earlier item has the same name */
            if (!mark[i] && q_pos > i)
                mark[i] = !strcmp(q_items[i], q_items[q_pos]);      /* so does the playing one, further down */
        }
    }
    for (i = q_count - 1; i >= 0; i--) {        /* from the end: the places of the others do not move */
        if (mark[i]) {
            queue_remove(i);
            n++;
        }
    }
    av_free(mark);
    return n;
}

/* Compare names so that "track2" comes before "track10" */''')

edit('playlists: declare the chooser for the whole queue',
r'''static void ui_apl_for_path(const char *path, int x, int y);
''',
r'''static void ui_apl_for_path(const char *path, int x, int y);
static void ui_apl_for_queue(int x, int y);                     /* v102b */
''')

edit('playlists: Save queue as playlist',
r'''static void ui_apl_for_path(const char *path, int x, int y)
{
    ui_apl_begin();
    ui_apl_add_path(path);
    ui_apl_show(x, y);
}
''',
r'''static void ui_apl_for_path(const char *path, int x, int y)
{
    ui_apl_begin();
    ui_apl_add_path(path);
    ui_apl_show(x, y);
}

/* v102b: Save queue as playlist: the whole queue goes to the chooser (a new playlist, or added to one) */
static void ui_apl_for_queue(int x, int y)
{
    int i;

    ui_apl_begin();
    for (i = 0; i < q_count; i++)
        ui_apl_add_path(q_items[i]);
    ui_apl_show(x, y);
}
''')

edit('item menu: the rows and their order',
r'''static const char *ui_ctx_label(int i)
{
    if (i == 0)
        return "Remove from queue";
    if (i == 2)
        return "Add to playlist";               /* v54 */
''',
r'''/* v102b: the rows from the top, as the action each one does: Play next, Move to end, Add to playlist, Sleep, Remove */
#define UI_CTX_N 5
static const int ui_ctx_order[UI_CTX_N] = { 3, 4, 2, 1, 0 };

static const char *ui_ctx_label(int i)
{
    if (i == 0)
        return "Remove from queue";
    if (i == 2)
        return "Add to playlist";               /* v54 */
    if (i == 3)
        return "Play next";                     /* v102b */
    if (i == 4)
        return "Move to end";                   /* v102b */
''')

edit('item menu: height',
r'''    r.h = 3 * UI_CTX_ROW + 16;''',
r'''    r.h = UI_CTX_N * UI_CTX_ROW + 16;''')

edit('item menu: hit gives the action of the row',
r'''    if (x < r->x || x >= r->x + r->w || y < r->y + 8 || y >= r->y + 8 + 3 * UI_CTX_ROW)
        return -1;
    return (y - r->y - 8) / UI_CTX_ROW;
''',
r'''    if (x < r->x || x >= r->x + r->w || y < r->y + 8 || y >= r->y + 8 + UI_CTX_N * UI_CTX_ROW)
        return -1;
    return ui_ctx_order[(y - r->y - 8) / UI_CTX_ROW];      /* v102b: the action of that row */
''')

edit('item menu: draw the five rows',
r'''    for (i = 0; i < 3; i++) {
        row_y = r.y + 8 + i * UI_CTX_ROW;
        ui_icon(i == 2 ? UI_IC_PLAYLIST : i ? UI_IC_MOON : UI_IC_TRASH, r.x + 28, row_y + UI_CTX_ROW / 2, 18, 240, 240, 240,
                i == ui_ctx_hover ? 255 : 190);
        ui_label(r.x + 28 + UI_MENU_ICW, row_y + UI_CTX_ROW / 2, ui_ctx_label(i), 20, 240, 240, 240,
                 i == ui_ctx_hover ? 255 : 205);
        if (i == ui_ctx_hover) {''',
r'''    for (i = 0; i < UI_CTX_N; i++) {
        int act = ui_ctx_order[i];              /* v102b: which action this row is (ui_ctx_hover holds an action) */

        row_y = r.y + 8 + i * UI_CTX_ROW;
        ui_icon(act == 2 ? UI_IC_PLAYLIST : act == 3 ? UI_IC_T_NEXT : act == 4 ? UI_IC_ARW_D : act ? UI_IC_MOON : UI_IC_TRASH,
                r.x + 28, row_y + UI_CTX_ROW / 2, 18, 240, 240, 240, act == ui_ctx_hover ? 255 : 190);
        ui_label(r.x + 28 + UI_MENU_ICW, row_y + UI_CTX_ROW / 2, ui_ctx_label(act), 20, 240, 240, 240,
                 act == ui_ctx_hover ? 255 : 205);
        if (act == ui_ctx_hover) {''')

edit('item menu: the two new actions',
r'''    } else if (act == 2) {
        ui_apl_for_path(q_items[idx], ui_ctx_x, ui_ctx_y);
    } else {''',
r'''    } else if (act == 2) {
        ui_apl_for_path(q_items[idx], ui_ctx_x, ui_ctx_y);
    } else if (act == 3) {                      /* v102b: Play next */
        ui_apl_say(queue_play_next(idx) ? "That one is playing now" : "Plays next");
    } else if (act == 4) {                      /* v102b: Move to end */
        ui_apl_say(queue_move_to_end(idx) ? "That one is playing now" : "Moved to the end");
    } else {''')

edit('queue panel: it opens on the queue, not on the options',
r'''    if (!ui_q_open) {
        ui_q_reveal = 1;            /* scroll to the playing item the first time it is drawn */''',
r'''    if (!ui_q_open) {
        ui_q_opts = 0;              /* v102b: it opens on the queue */
        ui_q_reveal = 1;            /* scroll to the playing item the first time it is drawn */''')

edit('queue panel: what an option does',
r'''/* Mouse events in the queue panel. Returns 1 if the panel used the event. */''',
r'''/* v102b: what a row of the Queue options does. x, y = the mouse (the playlist chooser opens there). */
static void ui_q_option(int which, int x, int y)
{
    int n;

    if (which == 2) {                           /* Save queue as playlist */
        if (q_count > 0)
            ui_apl_for_queue(x, y);
        else
            ui_apl_say("The queue is empty");
        return;
    }
    n = queue_drop(which == 0 ? 0 : which == 1 ? 1 : which == 3 ? 2 : 3);
    ui_q_hover_kind = UI_Q_NONE;
    ui_q_hover_idx = -1;
    if (which == 0)
        ui_apl_say(n ? "Cleared %d upcoming item%s" : "No upcoming items to clear", n, n == 1 ? "" : "s");
    else if (which == 1)
        ui_apl_say(n ? "Cleared %d played item%s" : "No played items to clear", n, n == 1 ? "" : "s");
    else if (which == 3)
        ui_apl_say(n ? "Removed %d missing file%s" : "No missing files", n, n == 1 ? "" : "s");
    else
        ui_apl_say(n ? "Removed %d duplicate%s" : "No duplicates", n, n == 1 ? "" : "s");
}

/* Mouse events in the queue panel. Returns 1 if the panel used the event. */''')

edit('queue panel: clicks on the strip and on the options',
r'''    } else if (kind == UI_Q_DEL) {
        was_playing = (item == q_pos);''',
r'''    } else if (kind == UI_Q_OPENOPT) {          /* v102b: Queue options <-> Back to queue */
        ui_q_opts = !ui_q_opts;
        ui_q_reveal = 1;                        /* back on the queue it shows the playing item again */
        ui_q_anim_t0 = av_gettime_relative();   /* and the rows fade in */
        ui_q_hover_kind = UI_Q_NONE;
        ui_q_hover_idx = -1;
    } else if (kind == UI_Q_OPT) {
        ui_q_option(item, x, y);
    } else if (kind == UI_Q_DEL) {
        was_playing = (item == q_pos);''')


if failed:
    print("FAILED: %d edit(s) did not apply, ffplay.c was not changed" % failed)
    sys.exit(1)
open(SRC, "w", encoding="utf-8").write(text)
print("v102b done")
