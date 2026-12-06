#!/usr/bin/env python3
"""patch_queue_v94b.py - ffplay-custom v94b, on top of v94.

  1. Playback panel, "This tab": a new switch "Resume from last position" (per tab, new tabs start with the value last set).
  2. A prompt when a file that was left part-way starts: "Continue from 1:23:45?" with Resume and an x. It waits 5 seconds
     (a thin line runs down); a click on the card (or Resume) goes to that place, the x or the end of the time plays the file
     from the start. A file closed in its first 20 seconds keeps its old place.
  3. Crossfade in the background: a tab that is not shown crossfades into the next item of its queue like the shown tab does.

Run it in ~/build/ffmpeg-6.1.1 (it changes fftools/ffplay.c). A second run changes nothing.
"""
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(path, encoding="utf-8").read()
fails = 0


def edit(name, old, new):
    global src, fails
    if new in src:
        print("already there:", name)
        return
    n = src.count(old)
    if n != 1:
        print("FAILED: %s (found %d times)" % (name, n))
        fails += 1
        return
    src = src.replace(old, new)
    print("ok:", name)


# ---------------------------------------------------------------------------------------------------------------- structures
edit("Tab: resume field",
     "    int pause_switch;                   /* v94: Tab Options: 1 = the tab pauses when it is left (0 = it plays on in the background) */\n} Tab;",
     "    int pause_switch;                   /* v94: Tab Options: 1 = the tab pauses when it is left (0 = it plays on in the background) */\n"
     "    int resume;                         /* v94b: Tab Options: 1 = a file left part-way offers to go on from there */\n} Tab;")

edit("VideoState: resume prompt fields",
     "    volatile int ui_finished;",
     "    double ui_rp_pos;           /* v94b: the place (seconds) the resume prompt offers, 0 = none */\n"
     "    double ui_rp_was;           /* v94b: the place that was offered when the file was opened (kept for the save), 0 = none */\n"
     "    int64_t ui_rp_until;        /* v94b: when the prompt times out (0 = its time has not started: it starts when the tab is shown) */\n"
     "    volatile int ui_finished;")

edit("forward declarations",
     "static void ui_resume_save(VideoState *is);",
     "static int  ui_resume_has(const char *path);   /* v94b */\n"
     "static void ui_rp_draw(VideoState *is);        /* v94b: the resume prompt */\n"
     "static int  ui_rp_mouse(VideoState *is, SDL_Event *ev);\n"
     "static void ui_rp_tick(VideoState *is);\n"
     "static void ui_resume_save(VideoState *is);")

edit("cfg_tab_resume",
     "static int     cfg_tab_pause_switch = 0;",
     "static int     cfg_tab_resume = 1;          /* v94b: Tab Options default for new tabs: offer to resume where a file was left */\n"
     "static int     cfg_tab_pause_switch = 0;")

edit("setting tab_resume",
     "    { \"drop_action\", ST_INT, &cfg_drop_add, 0, 0, 1, 0,",
     "    { \"tab_resume\", ST_BOOL, &cfg_tab_resume, 1, 0, 1, 0,\n"
     "      \"Tab Options: 1 = a file that was left part-way offers to go on from there (a prompt that waits 5 seconds), 0 = it starts from the beginning. New tabs start with the value last set\" },\n"
     "    { \"drop_action\", ST_INT, &cfg_drop_add, 0, 0, 1, 0,")

edit("setting text: Resume files",
     "\"1 = a file longer than 10 minutes starts again where it was left, 0 = every file starts from the beginning. The places are kept in resume.conf\",",
     "\"1 = a file longer than 10 minutes remembers where it was left and offers to go on from there (a prompt that waits 5 seconds), 0 = nothing is remembered or offered. Each tab also has its own switch in the Playback panel. The places are kept in resume.conf\",")

# ---------------------------------------------------------------------------------------------------------------- Playback panel
edit("tab options: count",
     "static int ui_tabopt_n(void)    /* how many options of the tab there are (v94: two) */\n{\n    return 2;\n}",
     "static int ui_tabopt_n(void)    /* how many options of the tab there are (v94b: three) */\n{\n    return 3;\n}")

edit("tab options: name",
     "    return i == 1 ? \"Pause when switching to another tab\" : \"Close tab at end of queue\";",
     "    return i == 2 ? \"Resume from last position\" : i == 1 ? \"Pause when switching to another tab\" : \"Close tab at end of queue\";")

edit("tab options: get",
     "    return i == 1 ? cur_tab->pause_switch : cur_tab->close_at_end;",
     "    return i == 2 ? cur_tab->resume : i == 1 ? cur_tab->pause_switch : cur_tab->close_at_end;")

edit("tab options: flip",
     "    if (i == 1) {                                   /* v94: pause when switching */",
     "    if (i == 2) {                                   /* v94b: resume from the last position */\n"
     "        cur_tab->resume = !cur_tab->resume;\n"
     "        cfg_tab_resume = cur_tab->resume;\n"
     "        if (!cur_tab->resume && cur_tab->is) {      /* the prompt that is up goes away */\n"
     "            cur_tab->is->ui_rp_pos = 0.0;\n"
     "            cur_tab->is->ui_rp_until = 0;\n"
     "            cur_tab->is->force_refresh = 1;\n"
     "        }\n"
     "    } else if (i == 1) {                            /* v94: pause when switching */")

edit("new tab: resume default",
     "    t->pause_switch = cfg_tab_pause_switch;     /* v94: Tab Options: the value last set */",
     "    t->pause_switch = cfg_tab_pause_switch;     /* v94: Tab Options: the value last set */\n"
     "    t->resume = cfg_tab_resume;                 /* v94b */")

edit("first tab: resume default",
     "    ui_tabs[0].pause_switch = cfg_tab_pause_switch; /* v94 */",
     "    ui_tabs[0].pause_switch = cfg_tab_pause_switch; /* v94 */\n"
     "    ui_tabs[0].resume = cfg_tab_resume;             /* v94b */")

# ---------------------------------------------------------------------------------------------------------------- resume: save, apply, prompt
edit("resume save: a place that was offered is kept",
     "    if (pos - start < UI_RES_EDGE || dur - (pos - start) < UI_RES_EDGE)",
     "    if (is->ui_rp_was > 0.0 && pos - start < UI_RES_EDGE)\n"
     "        return;                                 /* v94b: a place was offered and the file was closed in its first moments: the place stays */\n"
     "    if (pos - start < UI_RES_EDGE || dur - (pos - start) < UI_RES_EDGE)")

APPLY_OLD = """/* A stream was just opened: go to the place it was left at, if there is one */
static void ui_resume_apply(VideoState *is)
{
    int i;

    if (!cfg_resume || !is || !is->filename)
        return;
    ui_res_load();
    i = ui_res_find(is->filename);
    if (i >= 0)
        stream_seek(is, (int64_t)(ui_res_pos_v[i] * AV_TIME_BASE), 0, 0);
}
"""

APPLY_NEW = """/* A stream was just opened. If the file was left part-way (and this tab offers it) the file starts from the beginning and the
   resume prompt asks whether to go to the place (v94b). */
static void ui_resume_apply(VideoState *is)
{
    int i;

    if (!cfg_resume || !cur_tab->resume || !is || !is->filename)
        return;
    ui_res_load();
    i = ui_res_find(is->filename);
    if (i >= 0) {
        is->ui_rp_pos = is->ui_rp_was = ui_res_pos_v[i];
        is->ui_rp_until = 0;                    /* its 5 seconds start when the tab is shown */
    }
}

/* Is there a place for this file that would be offered (the crossfade does not start such an item early: it opens the usual way) */
static int ui_resume_has(const char *path)
{
    if (!cfg_resume || !cur_tab->resume || !path)
        return 0;
    ui_res_load();
    return ui_res_find(path) >= 0;
}

/* ----- v94b: the resume prompt -----
   A card over the bar at the bottom: "Continue from 1:23:45?", the Resume button and an x. It waits UI_RP_SECS seconds (a thin line
   runs down along its foot). A click on the card or on Resume goes to the place; the x, or the end of the time, plays the file from
   the start. The time of a tab in the background starts when the tab is shown. */
#define UI_RP_SECS 5

static int ui_rp_on(VideoState *is)
{
    return is && is == cur_tab->is && is->ui_rp_pos > 0.0 && is->ui_rp_until > 0 && av_gettime_relative() < is->ui_rp_until &&
           cur_tab->window && !ui_idle && !ui_too_small() && !ui_menu_open && !ui_prefs_open && !ui_pk_open && !ui_q_open &&
           !ui_tv_on(is);
}

static void ui_rp_geom(int ww, int wh, SDL_Rect *card, SDL_Rect *yes, SDL_Rect *no)
{
    card->h = 52;
    card->w = FFMIN(FFMAX(ww - 24, 120), 440);
    card->x = (ww - card->w) / 2;
    card->y = wh - card->h - 78;                /* the same place as the short messages at the bottom */
    no->w = no->h = 32;
    no->x = card->x + card->w - 10 - no->w;
    no->y = card->y + (card->h - no->h) / 2;
    yes->w = 92;
    yes->h = 32;
    yes->x = no->x - 8 - yes->w;
    yes->y = no->y;
}

static int ui_rp_in(const SDL_Rect *r, int x, int y)
{
    return x >= r->x && x < r->x + r->w && y >= r->y && y < r->y + r->h;
}

static void ui_rp_done(VideoState *is)
{
    is->ui_rp_pos = 0.0;
    is->ui_rp_until = 0;
    is->force_refresh = 1;
}

/* Called many times a second for the stream that is shown: starts the time, ends it, and keeps the picture coming while it runs */
static void ui_rp_tick(VideoState *is)
{
    static int64_t last = 0;
    int64_t now;

    if (!is || is->ui_rp_pos <= 0.0 || !is->ic)
        return;
    now = av_gettime_relative();
    if (!is->ui_rp_until)
        is->ui_rp_until = now + UI_RP_SECS * INT64_C(1000000);
    if (now >= is->ui_rp_until) {               /* nobody answered: the file plays from the start */
        ui_rp_done(is);
        return;
    }
    if (now - last > 30000) {                   /* a paused picture is drawn again for the line that runs down */
        last = now;
        is->force_refresh = 1;
    }
}

static void ui_rp_draw(VideoState *is)
{
    SDL_Rect card, yes, no, ln;
    char line[96], t[32];
    int ww, wh, mx, my, hy, hn, ar, ag, ab, ink, ink_keep = ui_ink_dark;
    double fade_keep = ui_fade, frac;
    int64_t now = av_gettime_relative();

    if (!ui_rp_on(is))
        return;
    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    ui_rp_geom(ww, wh, &card, &yes, &no);
    SDL_GetMouseState(&mx, &my);
    hn = ui_rp_in(&no, mx, my);
    hy = !hn && ui_rp_in(&card, mx, my);
    ar = av_clip(cfg_bar_r + 40, 0, 255);
    ag = av_clip(cfg_bar_g + 40, 0, 255);
    ab = av_clip(cfg_bar_b + 40, 0, 255);
    ink = (299 * ar + 587 * ag + 114 * ab) / 1000 > 150 ? 20 : 250;     /* dark text on a light button, light on a dark one */
    ui_ink_dark = 0;
    ui_fade = 1.0;
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_shadow(&card, 26);                       /* a dark card of its own: it does not need the blurred picture the glass needs */
    SDL_SetRenderDrawColor(renderer, 12, 14, 18, 225);
    ui_rr_fill(&card, (int)(26 * ui_round_k() + 0.5));
    ui_fmt_clock(t, sizeof(t), is->ui_rp_pos, is->ui_rp_pos >= 3600.0);
    snprintf(line, sizeof(line), "Continue from %s?", t);
    ui_fit_text(line, 17, FFMAX(yes.x - card.x - 36, 40));
    ui_label(card.x + 22, card.y + card.h / 2 - 1, line, 17, 245, 245, 245, 255);
    SDL_SetRenderDrawColor(renderer, ar, ag, ab, hy ? 255 : 225);
    ui_pill(&yes);
    ui_label_c(yes.x + yes.w / 2, yes.y + yes.h / 2, "Resume", 16, ink, ink, ink, 255);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, hn ? 70 : 28);
    ui_pill(&no);
    ui_icon(UI_IC_X, no.x + (no.w - 14) / 2, no.y + no.h / 2, 14, 245, 245, 245, hn ? 255 : 210);
    frac = av_clipd((is->ui_rp_until - now) / (UI_RP_SECS * 1000000.0), 0.0, 1.0);
    ln.x = card.x + 22;
    ln.w = (int)((card.w - 44) * frac);
    ln.y = card.y + card.h - 5;
    ln.h = 2;
    if (ln.w > 0) {
        SDL_SetRenderDrawColor(renderer, ar, ag, ab, 220);
        SDL_RenderFillRect(renderer, &ln);
    }
    ui_fade = fade_keep;
    ui_ink_dark = ink_keep;
}

/* A click: on the x it is declined, on the rest of the card the file goes to the place. Returns 1 if the click was used. */
static int ui_rp_mouse(VideoState *is, SDL_Event *ev)
{
    SDL_Rect card, yes, no;
    int ww, wh;

    if (ev->type != SDL_MOUSEBUTTONDOWN || ev->button.button != SDL_BUTTON_LEFT || !ui_rp_on(is))
        return 0;
    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    ui_rp_geom(ww, wh, &card, &yes, &no);
    if (!ui_rp_in(&card, ev->button.x, ev->button.y))
        return 0;
    if (!ui_rp_in(&no, ev->button.x, ev->button.y))
        stream_seek(is, (int64_t)(is->ui_rp_pos * AV_TIME_BASE), 0, 0);
    ui_rp_done(is);
    return 1;
}
"""
edit("resume apply, prompt", APPLY_OLD, APPLY_NEW)

# ---------------------------------------------------------------------------------------------------------------- prompt: hooks
edit("tick hook",
     "        ui_bg_tick();                           /* v94: the tabs in the background */\n        UI_TIMED(ui_xfade_tick(is));",
     "        ui_bg_tick();                           /* v94: the tabs in the background */\n        ui_rp_tick(is);                         /* v94b: the resume prompt */\n        UI_TIMED(ui_xfade_tick(is));")

edit("draw hook: glass frame",
     "    ui_apl_draw();                              /* v54: over everything, the picker included */\n    ui_ink_dark = 0;\n",
     "    ui_apl_draw();                              /* v54: over everything, the picker included */\n    ui_ink_dark = 0;\n"
     "    ui_rp_draw(is);                             /* v94b: the resume prompt */\n    ui_ink_dark = 0;\n")

edit("draw hook: normal frame",
     "    ui_titlebar_draw(is);\n    ui_menu_stream = is;\n    ui_menu_draw();\n    ui_present();",
     "    ui_titlebar_draw(is);\n    ui_menu_stream = is;\n    ui_menu_draw();\n    ui_rp_draw(is);                             /* v94b: the resume prompt */\n    ui_present();")

edit("mouse hook",
     "            if (ui_titlebar_mouse(cur_stream, &event) || ui_menu_mouse(cur_stream, &event) ||\n                ui_window_mouse(cur_stream, &event) || ui_mouse(cur_stream, &event))\n                break;\n            if (exit_on_mousedown) {",
     "            if (ui_rp_mouse(cur_stream, &event) || ui_titlebar_mouse(cur_stream, &event) || ui_menu_mouse(cur_stream, &event) ||\n                ui_window_mouse(cur_stream, &event) || ui_mouse(cur_stream, &event))\n                break;\n            if (exit_on_mousedown) {")

# ---------------------------------------------------------------------------------------------------------------- crossfade into a file that has a place: opened the usual way, so the prompt can ask
edit("crossfade: not into a file with a place",
     "next >= q_count || next == q_pos || q_hold || ui_seek_want || q_items[next] == xf_failed ||",
     "next >= q_count || next == q_pos || q_hold || ui_seek_want || q_items[next] == xf_failed || ui_resume_has(q_items[next]) ||")

# ---------------------------------------------------------------------------------------------------------------- crossfade in the background
edit("bg: leaving a tab ends a fade",
     "    is->xf_gain = 1.0f;                         /* v94: a crossfade that was going is over (the background does none) */",
     "    is->xf_gain = 1.0f;                         /* v94: a crossfade that was going is over (the background starts a new one if it is still due) */")

edit("bg: header comment",
     "     the main loop (repeat, the sleep stop, a file that is gone, quit or close at the end of the queue). No crossfade in the\n     background: the next item simply follows. */",
     "     the main loop (repeat, the sleep stop, a file that is gone, quit or close at the end of the queue). The crossfade into the\n     next item is done there too (v94b), with the same code as the shown tab (ui_xfade_tick). */")

edit("bg_next: the crossfade stream is not closed at the top",
     "    ui_resume_save(is);\n    ui_xf_abort();\n    stream_close(is);\n    ui_flush_quit_of(is);\n    t->is = NULL;",
     "    ui_resume_save(is);\n    stream_close(is);                           /* (v94b: a crossfade stream stays: it may be the next item) */\n    ui_flush_quit_of(is);\n    t->is = NULL;")

edit("bg_next: waiting for the user",
     "        if (q_hold && q_forced < 0)\n            return;                             /* stopped by the sleep timer: the tab waits for the user */",
     "        if (q_hold && q_forced < 0) {\n            ui_xf_abort();\n            return;                             /* stopped by the sleep timer: the tab waits for the user */\n        }")

edit("bg_next: end of the queue",
     "        if (next >= q_count) {                  /* the end of the queue */\n            if (q_count > 0 && ui_played_any && ui_ntabs > 1 && (cfg_quit_when_done || (t->close_at_end && cfg_tabs)))",
     "        if (next >= q_count) {                  /* the end of the queue */\n            ui_xf_abort();\n            if (q_count > 0 && ui_played_any && ui_ntabs > 1 && (cfg_quit_when_done || (t->close_at_end && cfg_tabs)))")

edit("bg_next: carry on with the crossfade stream",
     "        startup_volume = 100;\n        ns = stream_open(q_items[q_pos], file_iformat);\n        if (!ns) {\n            ui_user_skip = 1;\n            continue;\n        }",
     "        if (xf_stream && xf_name == q_items[q_pos]) {   /* v94b: it has been playing quietly under the end of the last item: carry on with it */\n"
     "            ns = xf_stream;\n"
     "            xf_stream = NULL;\n"
     "            xf_name = NULL;\n"
     "            ns->xf_gain = 1.0f;\n"
     "            t->is = ns;\n"
     "            return;\n"
     "        }\n"
     "        ui_xf_abort();\n"
     "        startup_volume = 100;\n        ns = stream_open(q_items[q_pos], file_iformat);\n        if (!ns) {\n            ui_user_skip = 1;\n            continue;\n        }")

edit("bg_next: every item missing",
     "    q_step = 1;                                 /* every item was missing: the tab waits on its idle screen */",
     "    ui_xf_abort();\n    q_step = 1;                                 /* every item was missing: the tab waits on its idle screen */")

edit("bg_run: the crossfade",
     "    ui_sleep_tick(is);                          /* the sleep timer of this tab */\n",
     "    ui_sleep_tick(is);                          /* the sleep timer of this tab */\n"
     "    if (xf_stream && xf_stream->ui_finished) {  /* v94b: the next item ended or could not be opened early: no crossfade into it */\n"
     "        is->xf_gain = 1.0f;\n"
     "        xf_failed = xf_name;\n"
     "        ui_flush_quit_of(xf_stream);\n"
     "        ui_xf_abort();\n"
     "    }\n"
     "    ui_xfade_tick(is);                          /* v94b: the crossfade into the next item, as in the shown tab */\n")

edit("bg_tick: the shown tab's fade is left alone",
     "    Tab *keep = cur_tab, *t;\n    int i;\n\n    if (ui_ntabs < 2 || now < next)\n        return;",
     "    Tab *keep = cur_tab, *t;\n    double keep_xf = ui_xf_t;                   /* v94b: how far the shown tab's crossfade has gone (the background has its own) */\n    int i;\n\n    if (ui_ntabs < 2 || now < next)\n        return;")

edit("bg_tick: restore",
     "        ui_bg_run(t);                           /* (a tab that closes itself there is gone: its slot is not used any more) */\n        cur_tab = keep;\n    }\n",
     "        ui_bg_run(t);                           /* (a tab that closes itself there is gone: its slot is not used any more) */\n        cur_tab = keep;\n    }\n    ui_xf_t = keep_xf;\n")

if fails:
    print("\n%d edit(s) FAILED: nothing was written." % fails)
    sys.exit(1)

open(path, "w", encoding="utf-8").write(src)
print("\nDone: %s patched (v94b)." % path)
