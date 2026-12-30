#!/usr/bin/env python3
"""v111c: the artwork button and the "Details and artwork" card. Run inside ~/build/ffmpeg-6.1.1.
Needs v111b. Writes only if every edit matches exactly once."""
import sys
from pathlib import Path

path = Path("fftools/ffplay.c")
src = path.read_text(encoding="utf-8", errors="surrogateescape")
if "ui_fx_start" not in src or "ui_md_draw" in src:
    sys.exit("This needs v111b applied, and v111c not yet. Nothing written.")

def edit(old, new):
    global src
    if src.count(old) != 1:
        sys.exit(f"FAILED: expected once, found {src.count(old)}: {old[:70]!r}. Nothing written.")
    src = src.replace(old, new)

def before_line(prefix, new):
    """insert ahead of the only line that starts with prefix"""
    global src
    marks = [i for i in range(len(src)) if src.startswith("\n" + prefix, i)]
    if len(marks) != 1:
        sys.exit(f"FAILED: expected one line starting {prefix!r}, found {len(marks)}. Nothing written.")
    src = src[:marks[0] + 1] + new + src[marks[0] + 1:]

CARD = r'''/* ----- v111c: the "Details and artwork" card. Nothing is written until Apply. ----- */
#define UI_MD_F 6
#define UI_MD_N 9
static const char *const ui_md_key[UI_MD_F] = { "artist", "title", "album", "date", "tracknumber", "genre" };
static const char *const ui_md_name[UI_MD_F] = { "Artist", "Title", "Album", "Date", "Track", "Genre" };
static struct { char f[UI_MD_F][256]; char art[1024]; char src[16]; int match; } ui_md_e[UI_MD_N];  /* 0 = the file as it is */
static char ui_md_path[4096], ui_md_msg[200], ui_md_out[32768], ui_md_artfor[1024];
static int ui_md_n, ui_md_i, ui_md_cur[UI_MD_F], ui_md_f, ui_md_len, ui_md_fd = -1, ui_md_saving;
static pid_t ui_md_pid;
static SDL_Texture *ui_md_tex;
static SDL_Rect ui_md_btn, ui_md_card, ui_md_sw, ui_md_prev, ui_md_next, ui_md_find, ui_md_no, ui_md_yes, ui_md_box[UI_MD_F];
static unsigned ui_md_btn_f;

/* the small round button on the artwork */
static void ui_md_button(const SDL_Rect *art, int a)
{
    int s = av_clip(art->w / 9, 24, 40);

    if (!ui_fx_have())
        return;
    ui_md_btn = (SDL_Rect){ art->x + art->w - s - 8, art->y + art->h - s - 8, s, s };
    ui_md_btn_f = ui_md_frame;
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, a * 150 / 255);
    ui_rr_fill(&ui_md_btn, s / 2);
    ui_label(ui_md_btn.x + (s - ui_text_width("i", s / 2 + 2)) / 2, ui_md_btn.y + s / 2, "i", s / 2 + 2, 245, 245, 245, a);
}

static void ui_md_stop(void)
{
    if (!ui_md_pid)
        return;
    kill(ui_md_pid, SIGTERM);
    waitpid(ui_md_pid, NULL, 0);
    close(ui_md_fd);
    ui_md_pid = 0;
}

static void ui_md_close(void)
{
    ui_md_stop();
    ui_md_on = 0;
    ui_md_msg[0] = 0;
}

static void ui_md_run(const char *const argv[], const char *input)
{
    int in[2], out[2], i;

    if (ui_md_pid || pipe(in))
        return;
    if (pipe(out)) {
        close(in[0]);
        close(in[1]);
        return;
    }
    ui_md_pid = fork();
    if (!ui_md_pid) {
        dup2(in[0], 0);
        dup2(out[1], 1);
        for (i = 3; i < 1024; i++)
            close(i);
        execvp("ffplay-fetch", (char *const *)argv);
        _exit(127);
    }
    close(in[0]);
    close(out[1]);
    if (ui_md_pid < 0) {
        ui_md_pid = 0;
        close(in[1]);
        close(out[0]);
        return;
    }
    signal(SIGPIPE, SIG_IGN);
    if (input && write(in[1], input, strlen(input)) < 0)
        av_log(NULL, AV_LOG_WARNING, "ffplay-fetch: could not send the choice\n");
    close(in[1]);
    ui_md_fd = out[0];
    fcntl(ui_md_fd, F_SETFL, O_NONBLOCK);
    ui_md_len = 0;
}

static void ui_md_search(void)
{
    const char *argv[] = { "ffplay-fetch", "search", ui_md_path, "--plain", "--artist", ui_md_e[ui_md_i].f[0],
                     "--title", ui_md_e[ui_md_i].f[1], NULL };

    if (ui_md_pid)
        return;
    ui_md_saving = 0;
    av_strlcpy(ui_md_msg, "Searching...", sizeof(ui_md_msg));
    ui_md_run(argv, NULL);
}

static void ui_md_apply(void)
{
    const char *argv[] = { "ffplay-fetch", "apply", ui_md_path, "--plain", NULL };
    char in[4096];
    int k, n = 0;

    if (ui_md_pid)
        return;
    for (k = 0; k < UI_MD_F; k++)
        n += snprintf(in + n, sizeof(in) - n, "%s\t%s\n", ui_md_key[k], ui_md_e[ui_md_i].f[k]);
    snprintf(in + n, sizeof(in) - n, "art_file\t%s\n", ui_md_e[ui_md_i].art);
    ui_md_saving = 1;
    av_strlcpy(ui_md_msg, "Saving...", sizeof(ui_md_msg));
    ui_md_run(argv, in);
}

static void ui_md_open(VideoState *is)
{
    static const char *const tag[UI_MD_F] = { "artist", "title", "album", "date", "track", "genre" };
    int k;

    if (q_pos < 0 || !is || !is->ic)
        return;
    memset(ui_md_e, 0, sizeof(ui_md_e));
    av_strlcpy(ui_md_path, q_items[q_pos], sizeof(ui_md_path));
    for (k = 0; k < UI_MD_F; k++) {
        AVDictionaryEntry *e = av_dict_get(is->ic->metadata, tag[k], NULL, 0);

        if (!e && is->audio_st)
            e = av_dict_get(is->audio_st->metadata, tag[k], NULL, 0);
        if (e)
            av_strlcpy(ui_md_e[0].f[k], e->value, sizeof(ui_md_e[0].f[k]));
        ui_md_cur[k] = (int)strlen(ui_md_e[0].f[k]);
    }
    ui_md_n = 1;
    ui_md_i = 0;
    ui_md_f = 0;
    ui_md_msg[0] = 0;
    ui_md_artfor[0] = 0;
    ui_md_on = 1;
    SDL_StartTextInput();
    if (cfg_details_online)
        ui_md_search();
}

static void ui_md_show(int i)
{
    int k;

    ui_md_i = (i + ui_md_n) % ui_md_n;
    for (k = 0; k < UI_MD_F; k++)
        ui_md_cur[k] = (int)strlen(ui_md_e[ui_md_i].f[k]);
}

/* the search's answer: lines of key<TAB>value, "r" starts a match */
static void ui_md_read(void)
{
    char *line, *next, *v;
    int n = 1, k, ok = 0, cut;

    ui_md_msg[0] = 0;
    for (line = ui_md_out; line && *line; line = next) {
        next = strchr(line, '\n');
        if (next)
            *next++ = 0;
        v = strchr(line, '\t');
        if (v)
            *v++ = 0;
        if (!strcmp(line, "r")) {
            if (n < UI_MD_N)
                memset(&ui_md_e[n], 0, sizeof(ui_md_e[n]));
            n++;
            continue;
        }
        if (!v)
            continue;
        if (!strcmp(line, "ok"))
            ok = atoi(v);
        else if (!strcmp(line, "error"))
            av_strlcpy(ui_md_msg, v, sizeof(ui_md_msg));
        cut = n - 1;
        if (cut < 1 || cut >= UI_MD_N)
            continue;
        for (k = 0; k < UI_MD_F; k++)
            if (!strcmp(line, ui_md_key[k]))
                av_strlcpy(ui_md_e[cut].f[k], v, sizeof(ui_md_e[cut].f[k]));
        if (!strcmp(line, "art_file"))
            av_strlcpy(ui_md_e[cut].art, v, sizeof(ui_md_e[cut].art));
        else if (!strcmp(line, "source"))
            av_strlcpy(ui_md_e[cut].src, v, sizeof(ui_md_e[cut].src));
        else if (!strcmp(line, "match"))
            ui_md_e[cut].match = atoi(v);
    }
    ui_md_artfor[0] = 0;
    if (!ok) {
        if (!ui_md_msg[0])
            av_strlcpy(ui_md_msg, "The search failed", sizeof(ui_md_msg));
        return;
    }
    ui_md_n = FFMIN(n, UI_MD_N);
    if (ui_md_n > 1)
        ui_md_show(1);
    else
        av_strlcpy(ui_md_msg, "No matches. Edit artist or title and search again", sizeof(ui_md_msg));
}

/* after a save: forget the old cover, and start the song again so the new details show */
static void ui_md_saved(VideoState *is)
{
    int i;

    if (ui_cov_mu) {
        SDL_LockMutex(ui_cov_mu);
        for (i = 0; i < ui_cov_n; i++)
            if (ui_cov[i].state && !strcmp(ui_cov[i].path, ui_md_path))
                ui_cov[i].path[0] = 0;
        SDL_UnlockMutex(ui_cov_mu);
    }
    ui_md_close();
    ui_apl_say("Details saved to the file");
    if (is && q_pos >= 0 && !strcmp(q_items[q_pos], ui_md_path)) {
        q_forced = q_pos;
        ui_end_current(is);
    }
}

static void ui_md_tick(VideoState *is)
{
    static int64_t drawn;
    char drop[512];
    ssize_t n;

    if (!ui_md_on)
        return;
    if (is && av_gettime_relative() - drawn > 33000) {
        drawn = av_gettime_relative();
        is->force_refresh = 1;
    }
    if (!ui_md_pid)
        return;
    for (;;) {
        int room = (int)sizeof(ui_md_out) - 1 - ui_md_len;

        n = read(ui_md_fd, room ? ui_md_out + ui_md_len : drop, room ? room : (int)sizeof(drop));
        if (n <= 0)
            break;
        if (room)
            ui_md_len += n;
    }
    if (n < 0 && (errno == EAGAIN || errno == EINTR))
        return;
    close(ui_md_fd);
    waitpid(ui_md_pid, NULL, 0);
    ui_md_pid = 0;
    ui_md_out[ui_md_len] = 0;
    if (!ui_md_saving)
        ui_md_read();
    else if (strstr(ui_md_out, "ok\t1"))
        ui_md_saved(is);
    else
        snprintf(ui_md_msg, sizeof(ui_md_msg), "Not saved: %.150s",
                 !strncmp(ui_md_out, "error\t", 6) ? ui_md_out + 6 : "the helper failed");
}

static void ui_md_pill(const SDL_Rect *r, const char *s, int strong, int off)
{
    if (strong && !off)
        SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 235);
    else
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 34);
    ui_rr_fill(r, r->h / 2);
    ui_label(r->x + (r->w - ui_text_width(s, 15)) / 2, r->y + r->h / 2, s, 15, 255, 255, 255, off ? 90 : 240);
}

static void ui_md_picture(const SDL_Rect *r)
{
    const char *art = ui_md_e[ui_md_i].art;
    SDL_Texture *t = NULL;
    uint8_t *px = NULL;
    int w = 0, h = 0;

    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 22);
    ui_rr_fill(r, 10);
    if (!ui_md_i)
        t = ui_cov_get(ui_md_path, &w, &h);
    else if (*art) {
        if (strcmp(ui_md_artfor, art)) {
            av_strlcpy(ui_md_artfor, art, sizeof(ui_md_artfor));
            if (ui_md_tex)
                SDL_DestroyTexture(ui_md_tex);
            ui_md_tex = NULL;
            if (ui_pk_thumb_decode(art, &px, &w, &h)) {
                ui_md_tex = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STATIC, w, h);
                if (ui_md_tex)
                    SDL_UpdateTexture(ui_md_tex, NULL, px, w * 4);
                free(px);
            }
        }
        t = ui_md_tex;
    }
    if (t && !SDL_QueryTexture(t, NULL, NULL, &w, &h) && w > 0 && h > 0) {
        SDL_Rect d = *r;

        if (w > h)
            d.h = r->w * h / w;
        else
            d.w = r->h * w / h;
        d.x += (r->w - d.w) / 2;
        d.y += (r->h - d.h) / 2;
        SDL_RenderCopy(renderer, t, NULL, &d);
    } else {
        ui_label(r->x + (r->w - ui_text_width("No artwork", 14)) / 2, r->y + r->h / 2, "No artwork", 14, 255, 255, 255, 120);
    }
}

static void ui_md_draw(VideoState *is)
{
    int rw, rh, x, y, w, h, k, art;
    char s[220];
    SDL_Rect all, row, pic;

    if (!ui_md_on)
        return;
    if (!is) {                              /* the song is gone (idle screen): so is the card */
        ui_md_close();
        return;
    }
    SDL_GetRendererOutputSize(renderer, &rw, &rh);
    w = FFMIN(580, rw - 16);
    h = FFMIN(392, rh - 8);
    x = (rw - w) / 2;
    y = (rh - h) / 2;
    ui_md_card = (SDL_Rect){ x, y, w, h };
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    all = (SDL_Rect){ 0, 0, rw, rh };
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 150);
    SDL_RenderFillRect(renderer, &all);
    SDL_SetRenderDrawColor(renderer, 26, 24, 28, 248);
    ui_rr_fill(&ui_md_card, 18);
    ui_label(x + 20, y + 28, "Details and artwork", 20, 255, 255, 255, 255);

    ui_md_sw = row = (SDL_Rect){ x, y + 48, w, 32 };
    ui_label(x + 20, row.y + 16, "Fetch details and artwork online", 16, 235, 235, 235, 230);
    ui_pb_switch(&row, cfg_details_online);

    art = FFMAX(FFMIN(160, w / 3 - 24), 80);
    pic = (SDL_Rect){ x + 20, y + 92, art, art };
    ui_md_picture(&pic);
    ui_md_prev = (SDL_Rect){ pic.x, pic.y + art + 8, 32, 28 };
    ui_md_next = (SDL_Rect){ pic.x + art - 32, pic.y + art + 8, 32, 28 };
    ui_md_pill(&ui_md_prev, "<", 0, ui_md_n < 2);
    ui_md_pill(&ui_md_next, ">", 0, ui_md_n < 2);
    if (ui_md_i)
        snprintf(s, sizeof(s), "%d of %d", ui_md_i, ui_md_n - 1);
    else
        av_strlcpy(s, "In file", sizeof(s));
    ui_label(pic.x + (art - ui_text_width(s, 14)) / 2, ui_md_prev.y + 14, s, 14, 220, 220, 220, 230);
    if (ui_md_i) {
        snprintf(s, sizeof(s), "%s%s", ui_md_e[ui_md_i].src, ui_md_e[ui_md_i].match ? ", likely" : ", check it");
        ui_fit_text(s, 13, art);
        ui_label(pic.x + (art - ui_text_width(s, 13)) / 2, ui_md_prev.y + 42, s, 13, 200, 200, 200, 180);
    }

    for (k = 0; k < UI_MD_F; k++) {
        char *b = ui_md_e[ui_md_i].f[k];
        int tx, st, cy, room, focus;
        SDL_Rect box = { x + art + 110, y + 92 + k * 34, w - art - 130, 28 };

        ui_md_box[k] = box;
        cy = box.y + box.h / 2;
        focus = k == ui_md_f;
        ui_label(x + art + 36, cy, ui_md_name[k], 14, 200, 200, 200, 210);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, focus ? 40 : 20);
        ui_rr_fill(&box, 8);
        tx = box.x + 8;
        room = box.w - 16;
        ui_md_cur[k] = av_clip(ui_md_cur[k], 0, (int)strlen(b));
        st = focus ? ui_ed_start(b, ui_md_cur[k], 15, room) : 0;
        ui_tx_reg(UI_TX_M0 + k, b, 255, &ui_md_cur[k], &box, tx, st, 15, NULL);
        SDL_RenderSetClipRect(renderer, &box);
        ui_tx_sel(UI_TX_M0 + k, tx, cy, 15, st, room);
        if (b[st])
            ui_label(tx, cy, b + st, 15, 245, 245, 245, 255);
        if (focus) {
            SDL_Rect caret = { tx + ui_ed_cx(b, st, ui_md_cur[k], 15) + 1, cy - 9, 1, 18 };

            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 220);
            SDL_RenderFillRect(renderer, &caret);
        }
        SDL_RenderSetClipRect(renderer, NULL);
    }

    av_strlcpy(s, ui_md_msg, sizeof(s));
    ui_fit_text(s, 14, w - 40);
    ui_label(x + 20, y + h - 66, s, 14, 230, 230, 230, 220);
    ui_md_find = (SDL_Rect){ x + 20, y + h - 46, 140, 32 };
    ui_md_yes  = (SDL_Rect){ x + w - 116, y + h - 46, 96, 32 };
    ui_md_no   = (SDL_Rect){ x + w - 222, y + h - 46, 96, 32 };
    ui_md_pill(&ui_md_find, "Search online", 0, !!ui_md_pid);
    ui_md_pill(&ui_md_no, "Cancel", 0, ui_md_pid && ui_md_saving);
    ui_md_pill(&ui_md_yes, "Apply", 1, !!ui_md_pid);
}

static int ui_md_event(VideoState *is, SDL_Event *ev)
{
    int x, y, k;

    if (!ui_md_on) {
        if (ev->type != SDL_MOUSEBUTTONDOWN || ev->button.button != SDL_BUTTON_LEFT || ui_md_frame - ui_md_btn_f > 1 ||
            ui_menu_open || ui_q_open || ui_info_open || ui_ctx_open || ui_prefs_open || ui_pk_open || ui_apl_open || ui_rc_on ||
            !ui_pf_in(&ui_md_btn, ev->button.x, ev->button.y))
            return 0;
        ui_md_open(is);
    } else {
        switch (ev->type) {
        case SDL_MOUSEBUTTONDOWN:
            x = ev->button.x;
            y = ev->button.y;
            if (ev->button.button != SDL_BUTTON_LEFT)
                break;
            if (ui_md_pid && ui_md_saving)
                break;
            if (ui_pf_in(&ui_md_no, x, y) || !ui_pf_in(&ui_md_card, x, y)) {
                ui_md_close();
            } else if (ui_pf_in(&ui_md_sw, x, y)) {
                cfg_details_online = !cfg_details_online;
                settings_save();
                if (cfg_details_online)
                    ui_md_search();
            } else if (ui_md_n > 1 && ui_pf_in(&ui_md_prev, x, y)) {
                ui_md_show(ui_md_i - 1);
            } else if (ui_md_n > 1 && ui_pf_in(&ui_md_next, x, y)) {
                ui_md_show(ui_md_i + 1);
            } else if (ui_pf_in(&ui_md_find, x, y)) {
                ui_md_search();
            } else if (ui_pf_in(&ui_md_yes, x, y)) {
                ui_md_apply();
            } else {
                for (k = 0; k < UI_MD_F; k++)
                    if (ui_pf_in(&ui_md_box[k], x, y))
                        ui_md_f = k;
            }
            break;
        case SDL_KEYDOWN:
            if (ev->key.keysym.sym == SDLK_ESCAPE && !(ui_md_pid && ui_md_saving))
                ui_md_close();
            else if (ev->key.keysym.sym == SDLK_TAB)
                ui_md_f = (ui_md_f + (ev->key.keysym.mod & KMOD_SHIFT ? UI_MD_F - 1 : 1)) % UI_MD_F;
            else if (ev->key.keysym.sym == SDLK_RETURN || ev->key.keysym.sym == SDLK_KP_ENTER)
                ui_md_search();             /* Enter searches: it never writes */
            break;
        case SDL_KEYUP: case SDL_MOUSEBUTTONUP: case SDL_MOUSEMOTION: case SDL_MOUSEWHEEL: case SDL_TEXTINPUT:
        case SDL_TEXTEDITING: case SDL_FINGERDOWN: case SDL_FINGERUP: case SDL_FINGERMOTION:
            break;
        default:
            return 0;
        }
    }
    ui_wake();
    if (is)
        is->force_refresh = 1;
    return 1;
}

'''

edit('''static int     cfg_show_lyrics = 1;''', '''static int     cfg_details_online = 0;        /* v111c: 1 = the details card searches as soon as it opens */
static int     cfg_show_lyrics = 1;''')
edit('''    { "show_lyrics", ST_BOOL,''', '''    { "details_online", ST_BOOL, &cfg_details_online, 0, 0, 1, 0,
      "v111c: 1 = the details card searches online as soon as it opens, 0 = only when you press Search online" },
    { "show_lyrics", ST_BOOL,''')
# declarations the earlier code needs
edit('''static void ui_apl_draw(void);''', '''static void ui_apl_draw(void);
static int ui_md_on = 0;                        /* v111c */
static void ui_md_button(const SDL_Rect *art, int a);
static void ui_md_draw(VideoState *is);
static void ui_md_tick(VideoState *is);
static int ui_md_event(VideoState *is, SDL_Event *ev);''')
# six text boxes for the card
edit('''UI_TX_R1, UI_TX_R2, UI_TX_N };''', '''UI_TX_R1, UI_TX_R2, UI_TX_M0, UI_TX_M1, UI_TX_M2, UI_TX_M3, UI_TX_M4, UI_TX_M5, UI_TX_N };''')
edit('''    {0, 0, 0, -1}, {0, 0, 0, -1}, {0, 0, 0, -1} };''', '''    {0, 0, 0, -1}, {0, 0, 0, -1}, {0, 0, 0, -1},
    {0, 0, 0, -1}, {0, 0, 0, -1}, {0, 0, 0, -1}, {0, 0, 0, -1}, {0, 0, 0, -1}, {0, 0, 0, -1} };''')
edit('''        return 0;
    if (ui_rc_on)                               /* v108f: only Edit credits has boxes there */
        return ui_rc_ed && id >= UI_TX_R0 && id < UI_TX_N;''', '''        return 0;
    if (ui_md_on || id >= UI_TX_M0)             /* v111c: the details card has the keys while it is open */
        return ui_md_on && id >= UI_TX_M0;
    if (ui_rc_on)                               /* v108f: only Edit credits has boxes there */
        return ui_rc_ed && id >= UI_TX_R0 && id < UI_TX_M0;''')
edit('''static int ui_tx_focused(void)
{
''', '''static int ui_tx_focused(void)
{
    if (ui_md_on)                               /* v111c */
        return ui_tx_shown(UI_TX_M0 + ui_md_f) ? UI_TX_M0 + ui_md_f : -1;
''')
edit('''    if (id >= UI_TX_R0)                         /* v108f */
        ui_rc_ef''', '''    if (id >= UI_TX_M0)                         /* v111c */
        ui_md_f = id - UI_TX_M0;
    else if (id >= UI_TX_R0)                    /* v108f */
        ui_rc_ef''')
# the card itself (after the picker's picture decoder, which it uses)
before_line("static int ui_pk_thumb_namecmp(", CARD)
edit('''    ui_apl_draw();                              /* v54: over everything, the picker included */''', '''    ui_apl_draw();                              /* v54: over everything, the picker included */
    ui_md_draw(is);                             /* v111c */''')
edit('''        if (ui_tx_event(cur_stream, &event))    /* v103o: the text boxes */''', '''        if (ui_tx_event(cur_stream, &event))    /* v103o: the text boxes */
            continue;
        if (ui_md_event(cur_stream, &event))    /* v111c: the details card */''')
edit('''        ui_fx_tick();                           /* v111b */''', '''        ui_fx_tick();                           /* v111b */
        ui_md_tick(is);                         /* v111c */''')
edit('''ui_vi_until = now + 120000; /* keep drawing while it grows */
            }
''', '''ui_vi_until = now + 120000; /* keep drawing while it grows */
            }
            if (!ui_ms_tile && g >= 1.0)        /* v111c */
                ui_md_button(&r, 235);
''')
# count pictures, so the button only takes clicks where it was just drawn
edit('''static int     cfg_details_online = 0;''', '''static unsigned ui_md_frame = 0;
static int     cfg_details_online = 0;''')
edit('''    ui_tx_menu_draw();                          /* v103o */''', '''    ui_tx_menu_draw();                          /* v103o */
    ui_md_frame++;                              /* v111c */''')
# the card is drawn on the same layer as the other panels
edit('''ui_apl_busy() || ui_rc_on || ui_tg_on) {''', '''ui_apl_busy() || ui_rc_on || ui_tg_on || ui_md_on) {''')
edit('''    return ui_apl_busy() || ui_tcm_pos >= 0 || ui_txm >= 0;''', '''    return ui_apl_busy() || ui_tcm_pos >= 0 || ui_txm >= 0 || ui_md_on;''')

path.write_text(src, encoding="utf-8", errors="surrogateescape")
print("v111c applied")
