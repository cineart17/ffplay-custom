#!/usr/bin/env python3
# v114d: a pencil on the lyrics card. The card grows: artist and title, "Fetch again", "Paste lyrics".
# Needs v114b and v114c applied first.
# Run from ~/build/ffmpeg-6.1.1 (it also edits the helper in the repo).
import os, sys

C = "fftools/ffplay.c"
PY = os.environ.get("FETCH", os.path.expanduser("~/projects/ffplay-custom/tools/ffplay-fetch"))
text = {p: open(p, encoding="utf-8", errors="surrogateescape").read() for p in (C, PY)}
changed = 0
failed = 0

def edit(path, old, new):
    # replace one exact piece of a file; skip it if it is already there
    global changed, failed
    if new in text[path]:
        return
    if text[path].count(old) == 1:
        text[path] = text[path].replace(old, new)
        changed += 1
    else:
        failed += 1
        print("FAILED:", path, "(found %d times):" % text[path].count(old), old.strip().split("\n")[0])

# --- the helper: say whether the song has lyrics, even with no artist ---
edit(PY, '''        return {"status": "no artist, not guessing"}''', '''        return {"status": "no artist, not guessing", "have": have}''')

# --- the player: what the card needs to remember ---
edit(C, '''#define UI_LC_N 9''', '''#define UI_LC_N 10''')    # one more place, for pasted lyrics
edit(C, '''static int ui_lc_picked; ''', '''static int ui_lc_edit;                          /* v114d: the card is grown, for editing */
static int ui_lc_canedit;                       /* v114d: this card offers the pencil */
static int ui_lc_f, ui_lc_qcur[2], ui_lc_useq;  /* the field with the keys, the carets, search with these words */
static char ui_lc_q[2][256];                    /* artist, title */
static double ui_lc_amt;                        /* 0 small .. 1 grown */
static SDL_Rect ui_lc_pen, ui_lc_box[2], ui_lc_again, ui_lc_paste;
static int ui_lc_picked; ''')

# two more text boxes, handled by the same code as all the others
edit(C, '''UI_TX_M4, UI_TX_M5, UI_TX_N };''', '''UI_TX_M4, UI_TX_M5, UI_TX_L0, UI_TX_L1, UI_TX_N };''')
edit(C, '''{0, 0, 0, -1}, {0, 0, 0, -1}, {0, 0, 0, -1}, {0, 0, 0, -1}, {0, 0, 0, -1}, {0, 0, 0, -1} };''',
        '''{0, 0, 0, -1}, {0, 0, 0, -1}, {0, 0, 0, -1}, {0, 0, 0, -1}, {0, 0, 0, -1}, {0, 0, 0, -1}, {0, 0, 0, -1}, {0, 0, 0, -1} };''')
edit(C, '''        return 0;
    if (ui_md_on || id >= UI_TX_M0)             /* v111c: the details card has the keys while it is open */''',
        '''        return 0;
    if (id >= UI_TX_L0 || (ui_lc_edit && ui_lc_visible()))      /* v114d: the grown lyrics card has the keys */
        return id >= UI_TX_L0 && ui_lc_edit && ui_lc_visible();
    if (ui_md_on || id >= UI_TX_M0)             /* v111c: the details card has the keys while it is open */''')
edit(C, '''static int ui_tx_focused(void)
{
''', '''static int ui_tx_focused(void)
{
    if (ui_tx_shown(UI_TX_L0 + ui_lc_f))        /* v114d */
        return UI_TX_L0 + ui_lc_f;
''')
edit(C, '''    if (id >= UI_TX_M0)                         /* v111c */
        ui_md_f = id - UI_TX_M0;''', '''    if (id >= UI_TX_L0)                         /* v114d */
        ui_lc_f = id - UI_TX_L0;
    else if (id >= UI_TX_M0)                    /* v111c */
        ui_md_f = id - UI_TX_M0;''')

# "Fetch again" passes the typed words to the helper
edit(C, '''        execl(ui_fx_path, "ffplay-fetch", "lyrics-list", ui_fx_song, "--plain", quiet ? (char *)NULL : "--replace", (char *)NULL);''',
        '''        {
            const char *av[10] = { "ffplay-fetch", "lyrics-list", ui_fx_song, "--plain" };
            int n = 4;

            if (!quiet)
                av[n++] = "--replace";
            if (!quiet && ui_lc_useq) {         /* v114d */
                av[n++] = "--artist";
                av[n++] = ui_lc_q[0];
                av[n++] = "--title";
                av[n++] = ui_lc_q[1];
            }
            execv(ui_fx_path, (char *const *)av);
        }''')
edit(C, '''    if (ui_fx_pid || !ui_fx_have())
        return;
    for (i = 0; i < 64; i++)''', '''    if (ui_fx_pid || !ui_fx_have() || (ui_lc_on && ui_lc_edit))     /* v114d: never over a card being edited */
        return;
    for (i = 0; i < 64; i++)''')

# a message that can be edited from stays longer
edit(C, '''    ui_lc_until = av_gettime_relative() + 3500000;
}''', '''    ui_lc_until = av_gettime_relative() + 3500000;
    ui_lc_canedit = 0;                          /* v114d: "saved" and the like have no pencil */
}''')
edit(C, '''    ui_lc_have = 0;
    ui_lc_grow = 0.0;''', '''    ui_lc_have = 0;
    ui_lc_edit = ui_lc_canedit = 0;
    ui_lc_amt = 0.0;
    ui_lc_grow = 0.0;''')
edit(C, '''                  !strcmp(status, "no match") ? "No lyrics found" : "Couldn't fetch lyrics");''',
        '''                  !strcmp(status, "no match") ? "No lyrics found" : "Couldn't fetch lyrics");
        ui_lc_canedit = 1;                      /* v114d */
        ui_lc_until = av_gettime_relative() + UI_LC_SECS * 1000000LL;''')
edit(C, '''        ui_lc_say("No other lyrics found");
''', '''        ui_lc_say("No other lyrics found");
        ui_lc_canedit = 1;                      /* v114d */
        ui_lc_until = av_gettime_relative() + UI_LC_SECS * 1000000LL;
''')
edit(C, '''        ui_lc_on = 2;
        ui_lc_until = av_gettime_relative() + UI_LC_SECS * 1000000LL;''', '''        ui_lc_on = 2;
        ui_lc_canedit = 1;                      /* v114d */
        ui_lc_until = av_gettime_relative() + UI_LC_SECS * 1000000LL;''')
edit(C, '''    if (!ui_lc_c[i].file[0]) {                  /* v114b */''', '''    if (ui_lc_c[i].secs < 0) {                  /* v114d */
        av_strlcpy(s, "Pasted", size);
        return;
    }
    if (!ui_lc_c[i].file[0]) {                  /* v114b */''')

# open, fetch again and paste
edit(C, '''static void ui_lc_label(int i, char *s, size_t size)''', '''/* v114d: grow the card, with the song's artist and title filled in */
static void ui_lc_edit_open(VideoState *is)
{
    const char *key[2] = { "artist", "title" };
    int k;

    for (k = 0; k < 2; k++) {
        AVDictionaryEntry *e = NULL;

        if (is && is->ic && q_pos >= 0 && !strcmp(q_items[q_pos], ui_lc_song)) {
            e = av_dict_get(is->ic->metadata, key[k], NULL, 0);
            if (!e && is->audio_st)             /* Opus and Ogg keep their tags on the stream */
                e = av_dict_get(is->audio_st->metadata, key[k], NULL, 0);
        }
        av_strlcpy(ui_lc_q[k], e ? e->value : "", sizeof(ui_lc_q[k]));
        ui_lc_qcur[k] = (int)strlen(ui_lc_q[k]);
    }
    ui_lc_edit = 1;
    ui_lc_f = 0;
    if (ui_lc_on == 2)
        ui_lc_picked = 1;                       /* nothing is saved by itself after this */
    SDL_StartTextInput();
}

static void ui_lc_fetch_again(void)
{
    char song[4096];

    if (ui_fx_pid)
        return;
    av_strlcpy(song, ui_lc_song, sizeof(song));
    ui_lc_on = 0;                               /* so that the old card does not save its first choice */
    ui_lc_useq = 1;
    ui_fx_start(song, 0);
    ui_lc_useq = 0;
    ui_lc_reload();
}

/* the clipboard becomes one more choice: it is previewed like the others, and the tick saves it */
static void ui_lc_paste_in(void)
{
    static char file[64];
    char *clip = SDL_GetClipboardText();
    const char *p;
    int fd, i, a, b, synced = 0, ok = 0;

    if (file[0])
        unlink(file);
    av_strlcpy(file, "/tmp/ffplay-lyrics-XXXXXX", sizeof(file));
    if (clip && clip[strspn(clip, " \\t\\r\\n")] && (fd = mkstemp(file)) >= 0) {
        ok = write(fd, clip, strlen(clip)) == (ssize_t)strlen(clip);
        close(fd);
        for (p = strchr(clip, '['); p && !synced; p = strchr(p + 1, '['))
            synced = sscanf(p, "[%d:%d", &a, &b) == 2;      /* it has times */
    }
    SDL_free(clip);
    if (!ok) {
        if (ui_lc_on == 3)
            av_strlcpy(ui_lc_msg, "Copy some lyrics first", sizeof(ui_lc_msg));
        return;
    }
    if (ui_lc_on != 2) {                        /* from a message: start a list */
        ui_lc_n = 0;
        if (ui_lc_have) {
            ui_lc_c[0].file[0] = 0;             /* "Current" */
            ui_lc_c[0].synced = ui_lc_c[0].secs = 0;
            ui_lc_n = 1;
        }
    }
    for (i = 0; i < ui_lc_n && ui_lc_c[i].secs >= 0; i++)
        ;                                       /* pasting again replaces the last paste */
    i = FFMIN(i, UI_LC_N - 1);
    av_strlcpy(ui_lc_c[i].file, file, sizeof(ui_lc_c[i].file));
    ui_lc_c[i].synced = synced;
    ui_lc_c[i].secs = -1;
    ui_lc_n = FFMAX(ui_lc_n, i + 1);
    ui_lc_on = 2;
    ui_lc_sel = i;
    ui_lc_picked = 1;                           /* no countdown: it waits for the tick */
    ui_lc_edit = 0;                             /* shrink, so that the preview can be seen */
    ui_lc_sx = 100000;                          /* scrolled to the end (the layout clips it) */
    ui_lc_reload();
}

static void ui_lc_label(int i, char *s, size_t size)''')

# --- layout: the old row stays at the bottom, the form appears above it ---
edit(C, '''    w = FFMIN(FFMAX(all + 70, 240), max);''', '''    w = FFMIN(FFMAX(all + 70 + (ui_lc_canedit ? 38 : 0), 240), max);
    w += (int)((FFMAX(w, FFMIN(420, ww - 24)) - w) * ui_lc_amt);        /* v114d: wider when grown */''')
edit(C, '''    ui_lc_btn = (SDL_Rect){ ui_lc_card.x + w - 10 - 30, ui_lc_card.y + 10, 30, 30 };
    ui_lc_strip = (SDL_Rect){ ui_lc_card.x + 14, ui_lc_card.y + 10, ui_lc_btn.x - 10 - ui_lc_card.x - 14, 30 };''',
        '''    i = (int)(132 * ui_lc_amt);                 /* v114d: it grows upwards */
    ui_lc_card.y -= i;
    ui_lc_card.h += i;
    ui_lc_btn = (SDL_Rect){ ui_lc_card.x + w - 10 - 30, ui_lc_card.y + ui_lc_card.h - 40, 30, 30 };
    ui_lc_pen = (SDL_Rect){ ui_lc_btn.x - 38, ui_lc_btn.y, ui_lc_canedit ? 30 : 0, 30 };
    ui_lc_strip = (SDL_Rect){ ui_lc_card.x + 14, ui_lc_btn.y,
                              (ui_lc_canedit ? ui_lc_pen.x : ui_lc_btn.x) - 10 - ui_lc_card.x - 14, 30 };
    for (i = 0; i < 2; i++)
        ui_lc_box[i] = (SDL_Rect){ ui_lc_card.x + 72, ui_lc_card.y + 12 + i * 40, w - 86, 32 };
    i = (w - 36) / 2;
    ui_lc_again = (SDL_Rect){ ui_lc_card.x + 14, ui_lc_card.y + 94, i, 32 };
    ui_lc_paste = (SDL_Rect){ ui_lc_card.x + 22 + i, ui_lc_card.y + 94, i, 32 };''')

# --- drawing ---
edit(C, '''    if (!ui_lc_visible())
        return;
    ui_lc_geom();''', '''    if (!ui_lc_visible())
        return;
    ui_lc_amt += ((ui_lc_edit ? 1.0 : 0.0) - ui_lc_amt) * 0.22;        /* v114d: eases open and shut */
    if (fabs(ui_lc_amt - ui_lc_edit) < 0.005)
        ui_lc_amt = ui_lc_edit;
    ui_lc_geom();''')
edit(C, '''    /* the x grows into a tick once a choice is picked */''', '''    if (ui_lc_canedit) {                        /* v114d: the pencil */
        int hot = SDL_PointInRect(&(SDL_Point){ mx, my }, &ui_lc_pen);

        SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot || ui_lc_edit ? 70 : 28);
        ui_pill(&ui_lc_pen);
        ui_icon(UI_IC_PENCIL, ui_lc_pen.x + 7, ui_lc_pen.y + 15, 16, 245, 245, 245, 255);
    }
    if (ui_lc_amt > 0.01) {                     /* v114d: the form, uncovered as the card grows */
        SDL_Rect in = { ui_lc_card.x, ui_lc_card.y, ui_lc_card.w, ui_lc_card.h - 46 };
        int k;

        SDL_RenderSetClipRect(renderer, &in);
        for (k = 0; k < 2; k++) {
            SDL_Rect box = ui_lc_box[k];
            char *b = ui_lc_q[k];
            int tx = box.x + 10, cy = box.y + box.h / 2, room = box.w - 20, focus = k == ui_lc_f, st;

            ui_label(ui_lc_card.x + 14, cy, k ? "Title" : "Artist", 14, 215, 215, 215, 230);
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, focus ? 46 : 22);
            ui_rr_fill(&box, box.h / 3);
            ui_lc_qcur[k] = av_clip(ui_lc_qcur[k], 0, (int)strlen(b));
            st = focus ? ui_ed_start(b, ui_lc_qcur[k], 15, room) : 0;
            if (ui_lc_edit && ui_lc_amt > 0.9) {            /* typing only once it is open */
                ui_ib_add(&box);
                ui_tx_reg(UI_TX_L0 + k, b, 255, &ui_lc_qcur[k], &box, tx, st, 15, NULL);
                ui_tx_sel(UI_TX_L0 + k, tx, cy, 15, st, room);
            }
            SDL_RenderSetClipRect(renderer, &box);
            if (b[st])
                ui_label(tx, cy, b + st, 15, 245, 245, 245, 255);
            if (focus) {
                SDL_Rect caret = { tx + ui_ed_cx(b, st, ui_lc_qcur[k], 15) + 1, cy - 9, 1, 18 };

                SDL_SetRenderDrawColor(renderer, 255, 255, 255, 220);
                SDL_RenderFillRect(renderer, &caret);
            }
            SDL_RenderSetClipRect(renderer, &in);
        }
        ui_md_pill(&ui_lc_again, "Fetch again", 1, !!ui_fx_pid);
        ui_md_pill(&ui_lc_paste, "Paste lyrics", 0, 0);
        SDL_RenderSetClipRect(renderer, NULL);
    }

    /* the x grows into a tick once a choice is picked */''')

# --- no countdown while editing ---
edit(C, '''    if (!ui_lc_on)
        return;
    if (ui_lc_tab == (void *)cur_tab) {''', '''    if (!ui_lc_on) {
        ui_lc_edit = 0;                         /* v114d */
        return;
    }
    if (ui_lc_edit)
        ui_lc_until += dt;                      /* the time stands still */
    if (ui_lc_tab == (void *)cur_tab && !ui_lc_edit) {''')

# --- clicks and keys ---
edit(C, '''    } else if (ev->type == SDL_KEYDOWN && ev->key.keysym.sym == SDLK_ESCAPE) {
        ui_lc_on = 0;
        ui_lc_reload();''', '''    } else if (ui_lc_edit && (ev->type == SDL_KEYDOWN || ev->type == SDL_KEYUP || ev->type == SDL_TEXTINPUT)) {
        /* v114d: the grown card keeps the keys, so that typing never works as a shortcut */
        if (ev->type == SDL_KEYDOWN) {
            SDL_Keycode k = ev->key.keysym.sym;

            if (k == SDLK_ESCAPE)
                ui_lc_edit = 0;
            else if (k == SDLK_TAB)
                ui_lc_f = !ui_lc_f;
            else if (k == SDLK_RETURN || k == SDLK_KP_ENTER)
                ui_lc_fetch_again();
        }
    } else if (ev->type == SDL_KEYDOWN && ev->key.keysym.sym == SDLK_ESCAPE) {
        ui_lc_on = 0;
        ui_lc_reload();''')
edit(C, '''        if (SDL_PointInRect(&m, &ui_lc_btn)) {''', '''        if (ui_lc_canedit && SDL_PointInRect(&m, &ui_lc_pen)) {    /* v114d */
            if (ui_lc_edit)
                ui_lc_edit = 0;
            else
                ui_lc_edit_open(is);
        } else if (ui_lc_edit && SDL_PointInRect(&m, &ui_lc_again)) {
            ui_lc_fetch_again();
        } else if (ui_lc_edit && SDL_PointInRect(&m, &ui_lc_paste)) {
            ui_lc_paste_in();
        } else if (SDL_PointInRect(&m, &ui_lc_btn)) {''')

# write only if every edit worked
if failed:
    print("FAILED: nothing was written")
    sys.exit(1)
if changed:
    for p in text:
        open(p, "w", encoding="utf-8", errors="surrogateescape").write(text[p])
print("edits applied:", changed)
