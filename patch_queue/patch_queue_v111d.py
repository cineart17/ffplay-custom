#!/usr/bin/env python3
"""v111d: a bigger frosted details card that grows out of the artwork, a text cursor over its boxes,
and Apply no longer restarts the song. Run inside ~/build/ffmpeg-6.1.1.
Needs v111c. Writes only if every edit matches exactly once."""
import sys
from pathlib import Path

path = Path("fftools/ffplay.c")
src = path.read_text(encoding="utf-8", errors="surrogateescape")
if "ui_md_draw" not in src or "ui_md_fade_out" in src:
    sys.exit("This needs v111c applied, and v111d not yet. Nothing written.")

def edit(old, new):
    global src
    if src.count(old) != 1:
        sys.exit(f"FAILED: expected once, found {src.count(old)}: {old[:70]!r}. Nothing written.")
    src = src.replace(old, new)

def block(start, end, new):
    """replace everything from the line 'start' up to (not including) the line 'end'"""
    global src
    if src.count(start) != 1 or src.count(end) != 1 or src.index(start) > src.index(end):
        sys.exit(f"FAILED: could not find the block {start[:50]!r}. Nothing written.")
    a, b = src.index(start), src.index(end)
    src = src[:a] + new + src[b:]

# ----- the card's new state: where the artwork and its column are, and the opening animation -----
edit('''static unsigned ui_md_btn_f;
''', '''static unsigned ui_md_btn_f;
static SDL_Rect ui_md_art, ui_md_col;           /* v111d: the artwork, and the column it sits in */
static int64_t ui_md_t0;                        /* when the card started to grow or shrink */
static int ui_md_closing, ui_md_px = 15;
static const char *const ui_md_tag[UI_MD_F] = { "artist", "title", "album", "date", "track", "genre" };  /* the player's names */
''')
edit('''static int ui_md_on = 0;                        /* v111c */
static void ui_md_button(const SDL_Rect *art, int a);''', '''static int ui_md_on = 0;                        /* v111c */
static int ui_mpris_again;                      /* v111d: 1 = tell the media controls about the song again */
static void ui_md_button(const SDL_Rect *art, const SDL_Rect *col, int a);''')
edit('''static void ui_md_button(const SDL_Rect *art, int a)
{''', '''static void ui_md_button(const SDL_Rect *art, const SDL_Rect *col, int a)
{''')
edit('''    ui_md_btn_f = ui_md_frame;
''', '''    ui_md_btn_f = ui_md_frame;
    ui_md_art = *art;                           /* v111d */
    ui_md_col = *col;
''')
edit('''ui_md_button(&r, 235);''', '''ui_md_button(&r, &card, 235);''')

edit('''static void ui_md_close(void)
{
    ui_md_stop();
    ui_md_on = 0;
    ui_md_msg[0] = 0;
}
''', '''static void ui_md_close(void)
{
    ui_md_stop();
    ui_md_on = 0;
    ui_md_closing = 0;
    ui_md_msg[0] = 0;
}

/* v111d: shrink back into the artwork, then close */
static void ui_md_fade_out(void)
{
    ui_md_stop();
    ui_md_closing = 1;
    ui_md_t0 = av_gettime_relative();
}
''')

# ----- opening: start the animation -----
edit('''    static const char *const tag[UI_MD_F] = { "artist", "title", "album", "date", "track", "genre" };
    int k;
''', '''    int k;
''')
edit('''        AVDictionaryEntry *e = av_dict_get(is->ic->metadata, tag[k], NULL, 0);

        if (!e && is->audio_st)
            e = av_dict_get(is->audio_st->metadata, tag[k], NULL, 0);''', '''        AVDictionaryEntry *e = av_dict_get(is->ic->metadata, ui_md_tag[k], NULL, 0);

        if (!e && is->audio_st)
            e = av_dict_get(is->audio_st->metadata, ui_md_tag[k], NULL, 0);''')
edit('''    ui_md_on = 1;
    SDL_StartTextInput();''', '''    ui_md_on = 1;
    ui_md_closing = 0;
    ui_md_t0 = av_gettime_relative();
    SDL_StartTextInput();''')

# ----- after Apply: show the new details without starting the song again -----
block('''/* after a save: forget the old cover''', '''static void ui_md_tick(VideoState *is)
{''', '''/* after a save: the song plays on (the old file stays open until it ends), only what is shown is refreshed */
static void ui_md_saved(VideoState *is)
{
    int i, k;

    if (ui_cov_mu) {                            /* forget the old cover, so it is read again */
        SDL_LockMutex(ui_cov_mu);
        for (i = 0; i < ui_cov_n; i++)
            if (ui_cov[i].state && !strcmp(ui_cov[i].path, ui_md_path))
                ui_cov[i].path[0] = 0;
        SDL_UnlockMutex(ui_cov_mu);
    }
    if (is && is->ic && q_pos >= 0 && !strcmp(q_items[q_pos], ui_md_path)) {
        for (k = 0; k < UI_MD_F; k++) {
            const char *v = ui_md_e[ui_md_i].f[k];

            if (!*v)                            /* the helper leaves empty boxes alone, so do we */
                continue;
            av_dict_set(&is->ic->metadata, ui_md_tag[k], v, 0);
            if (is->audio_st)
                av_dict_set(&is->audio_st->metadata, ui_md_tag[k], v, 0);
        }
        ui_mpris_again = 1;
        is->force_refresh = 1;
    }
    ui_md_fade_out();
    ui_apl_say("Details saved to the file");
}

''')

# redraw faster while the card is moving
edit('''    if (is && av_gettime_relative() - drawn > 33000) {
        drawn = av_gettime_relative();''', '''    if (is && av_gettime_relative() - drawn > (av_gettime_relative() - ui_md_t0 < 300000 ? 14000 : 33000)) {
        drawn = av_gettime_relative();''')

# text sizes follow the card's size
edit('''    ui_label(r->x + (r->w - ui_text_width(s, 15)) / 2, r->y + r->h / 2, s, 15, 255, 255, 255, off ? 90 : 240);''',
     '''    ui_label(r->x + (r->w - ui_text_width(s, ui_md_px)) / 2, r->y + r->h / 2, s, ui_md_px, 255, 255, 255, off ? 90 : 240);''')

# ----- the card itself: frosted glass over the artwork column, growing out of the artwork -----
block('''static void ui_md_draw(VideoState *is)
{
    int rw''', '''static int ui_md_event(VideoState *is, SDL_Event *ev)
{''', '''static void ui_md_draw(VideoState *is)
{
    int rw, rh, x, y, w, h, k, i, art, pad, row_h, fpx, lab, fy;
    double z, t, e;
    char s[220];
    SDL_Rect cur, row, pic;

    if (!ui_md_on)
        return;
    if (!is) {                              /* the song is gone (idle screen): so is the card */
        ui_md_close();
        return;
    }
    t = av_clipd((av_gettime_relative() - ui_md_t0) / 260000.0, 0.0, 1.0);
    e = 1.0 - (1.0 - t) * (1.0 - t) * (1.0 - t);        /* fast at first, soft at the end */
    if (ui_md_closing) {
        if (t >= 1.0) {
            ui_md_close();
            return;
        }
        e = 1.0 - e;
    }
    SDL_GetRendererOutputSize(renderer, &rw, &rh);
    /* over the artwork column, so the lyrics stay clear; never too small to use */
    w = FFMIN(av_clip(ui_md_col.w, 440, 660), rw - 16);
    h = FFMIN(av_clip(ui_md_col.h + 90, 560, 880), rh - 52);  /* clear of the tab strip */
    x = av_clip(ui_md_col.x + (ui_md_col.w - w) / 2, 8, FFMAX(rw - w - 8, 8));
    y = av_clip(ui_md_col.y + (ui_md_col.h - h) / 2, 44, FFMAX(rh - h - 8, 44));
    ui_md_card = (SDL_Rect){ x, y, w, h };
    cur.x = ui_md_art.x + (int)((x - ui_md_art.x) * e);
    cur.y = ui_md_art.y + (int)((y - ui_md_art.y) * e);
    cur.w = ui_md_art.w + (int)((w - ui_md_art.w) * e);
    cur.h = ui_md_art.h + (int)((h - ui_md_art.h) * e);

    ui_glass(&cur, 28);                     /* the same frosted glass as the menus */
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_RenderSetClipRect(renderer, &cur);  /* what is inside is uncovered as the card grows */

    z = av_clipd(FFMIN(w / 460.0, h / 600.0), 0.62, 1.4);   /* everything scales with the card */
    pad = (int)(26 * z);
    row_h = FFMIN((int)(42 * z), (h - (int)(250 * z)) / UI_MD_F);
    fpx = FFMAX((int)(16 * z), 12);
    ui_md_px = fpx;
    ui_label(x + pad, y + (int)(34 * z), "Details and artwork", (int)(22 * z), 255, 255, 255, 255);

    ui_md_sw = row = (SDL_Rect){ x + pad - 20, y + (int)(58 * z), w - 2 * pad + 40, (int)(36 * z) };
    ui_label(x + pad, row.y + row.h / 2, "Fetch details and artwork online", fpx, 235, 235, 235, 230);
    ui_pb_switch(&row, cfg_details_online);

    /* the cover in the middle, with the arrows at its sides */
    art = av_clip(h - (int)(250 * z) - UI_MD_F * row_h, (int)(48 * z), (int)(240 * z));
    pic = (SDL_Rect){ x + (w - art) / 2, y + (int)(104 * z), art, art };
    ui_md_picture(&pic);
    ui_md_prev = (SDL_Rect){ pic.x - (int)(56 * z), pic.y + art / 2 - (int)(17 * z), (int)(40 * z), (int)(34 * z) };
    ui_md_next = ui_md_prev;
    ui_md_next.x = pic.x + art + (int)(16 * z);
    ui_md_pill(&ui_md_prev, "<", 0, ui_md_n < 2);
    ui_md_pill(&ui_md_next, ">", 0, ui_md_n < 2);
    if (ui_md_i)
        snprintf(s, sizeof(s), "%d of %d  \\xc2\\xb7  %s%s", ui_md_i, ui_md_n - 1, ui_md_e[ui_md_i].src,
                 ui_md_e[ui_md_i].match ? ", likely" : ", check it");
    else
        av_strlcpy(s, "In file", sizeof(s));
    ui_fit_text(s, fpx - 2, w - 2 * pad);
    ui_label(x + (w - ui_text_width(s, fpx - 2)) / 2, pic.y + art + (int)(16 * z), s, fpx - 2, 225, 225, 225, 210);

    lab = (int)(74 * z);
    fy = pic.y + art + (int)(34 * z);
    for (k = 0; k < UI_MD_F; k++) {
        char *b = ui_md_e[ui_md_i].f[k];
        int tx, st, cy, room, focus;
        SDL_Rect box = { x + pad + lab, fy + k * row_h, w - 2 * pad - lab, row_h - (int)(8 * z) }, in;

        ui_md_box[k] = box;
        cy = box.y + box.h / 2;
        focus = k == ui_md_f;
        ui_label(x + pad, cy, ui_md_name[k], fpx - 1, 215, 215, 215, 220);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, focus ? 46 : 22);
        ui_rr_fill(&box, box.h / 3);
        if (!ui_md_closing)
            ui_ib_add(&box);                /* v111d: the text cursor over the box */
        tx = box.x + 10;
        room = box.w - 20;
        ui_md_cur[k] = av_clip(ui_md_cur[k], 0, (int)strlen(b));
        st = focus ? ui_ed_start(b, ui_md_cur[k], fpx, room) : 0;
        ui_tx_reg(UI_TX_M0 + k, b, 255, &ui_md_cur[k], &box, tx, st, fpx, NULL);
        if (!SDL_IntersectRect(&box, &cur, &in))
            continue;                       /* not uncovered yet */
        SDL_RenderSetClipRect(renderer, &in);
        ui_tx_sel(UI_TX_M0 + k, tx, cy, fpx, st, room);
        if (b[st])
            ui_label(tx, cy, b + st, fpx, 245, 245, 245, 255);
        if (focus) {
            SDL_Rect caret = { tx + ui_ed_cx(b, st, ui_md_cur[k], fpx) + 1, cy - fpx * 6 / 10, 1, fpx * 12 / 10 };

            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 220);
            SDL_RenderFillRect(renderer, &caret);
        }
        SDL_RenderSetClipRect(renderer, &cur);
    }

    av_strlcpy(s, ui_md_msg, sizeof(s));
    ui_fit_text(s, fpx - 1, w - 2 * pad);
    ui_label(x + pad, y + h - (int)(80 * z), s, fpx - 1, 230, 230, 230, 220);
    i = (int)(40 * z);                      /* the buttons' height */
    ui_md_find = (SDL_Rect){ x + pad, y + h - pad - i, (int)(156 * z), i };
    ui_md_yes  = (SDL_Rect){ x + w - pad - (int)(108 * z), y + h - pad - i, (int)(108 * z), i };
    ui_md_no   = (SDL_Rect){ ui_md_yes.x - (int)(116 * z), ui_md_yes.y, (int)(108 * z), i };
    ui_md_pill(&ui_md_find, "Search online", 0, !!ui_md_pid);
    ui_md_pill(&ui_md_no, "Cancel", 0, ui_md_pid && ui_md_saving);
    ui_md_pill(&ui_md_yes, "Apply", 1, !!ui_md_pid);
    SDL_RenderSetClipRect(renderer, NULL);
}

''')

# Cancel, Esc and a click outside shrink the card instead of cutting it off
edit('''    if (!ui_md_on) {
        if (ev->type != SDL_MOUSEBUTTONDOWN''', '''    if (ui_md_on && ui_md_closing)          /* v111d: on its way out: nothing more to handle */
        return 0;
    if (!ui_md_on) {
        if (ev->type != SDL_MOUSEBUTTONDOWN''')
edit('''            if (ui_pf_in(&ui_md_no, x, y) || !ui_pf_in(&ui_md_card, x, y)) {
                ui_md_close();''', '''            if (ui_pf_in(&ui_md_no, x, y) || !ui_pf_in(&ui_md_card, x, y)) {
                ui_md_fade_out();''')
edit('''            if (ev->key.keysym.sym == SDLK_ESCAPE && !(ui_md_pid && ui_md_saving))
                ui_md_close();''', '''            if (ev->key.keysym.sym == SDLK_ESCAPE && !(ui_md_pid && ui_md_saving))
                ui_md_fade_out();''')

# ----- media controls: send the song's details again after a save -----
edit('''/* Tell the helper what is playing: title''', '''static int ui_mpris_again = 0;                  /* v111d: 1 = tell the media controls about the song again */

/* Tell the helper what is playing: title''')
edit('''    if ((is ? is->stream_id : 0) != last_id) {         /* a different stream (not just the same address again) */''',
     '''    if ((is ? is->stream_id : 0) != last_id || ui_mpris_again) {  /* a different stream, or new details (v111d) */
        ui_mpris_again = 0;''')

path.write_text(src, encoding="utf-8", errors="surrogateescape")
print("v111d applied")
