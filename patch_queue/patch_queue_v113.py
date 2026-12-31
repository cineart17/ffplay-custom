#!/usr/bin/env python3
"""v113: the lyrics card. Fetched lyrics are listed under the lyrics, previewed live and saved on the tick.
Run from ~/build/ffmpeg-6.1.1. Also updates tools/ffplay-fetch in the repo (~/projects/ffplay-custom, or $FFPLAY_REPO).
Writes only if every edit matches once; safe to run again."""
import os, sys
from pathlib import Path

C = Path("fftools/ffplay.c")
F = Path(os.environ.get("FFPLAY_REPO", "~/projects/ffplay-custom")).expanduser() / "tools/ffplay-fetch"
files, failed, done = {}, [], 0


def edit(path, old, new, label, times=1):
    global done
    if path not in files:
        files[path] = path.read_text(encoding="utf-8", errors="surrogateescape")
    text = files[path]
    if new in text:
        print("already there:", label)
    elif text.count(old) == times:
        files[path] = text.replace(old, new)
        done += 1
        print("ok:", label)
    else:
        failed.append(f"{label} ({text.count(old)} matches)")


for p in (C, F):
    if not p.is_file():
        sys.exit(f"{p} not found. Run from ~/build/ffmpeg-6.1.1 (set FFPLAY_REPO if the repo is elsewhere).")

# ---------------------------------------------------------------- the helper: list the matches, save nothing
edit(F, '''def lyrics(target, artist="", title=""):
''', '''def lyrics_list(path, want_artist="", want_title=""):
    """The player's card: every good match, best first, as temporary files. Nothing is written beside the song."""
    if has_lyrics(path):
        return {"status": "already has lyrics"}
    tags, artist, title, seconds = read_song(path)
    artist, title = clean_artist(want_artist) or artist, clean_title(want_title) or title
    if not artist:
        return {"status": "no artist, not guessing"}
    found = get_json("https://lrclib.net/api/search", track_name=strip_feat(title), artist_name=artist)
    good = [r for r in found
            if is_match(artist, title, r.get("artistName"), r.get("trackName"))
            and (not seconds or abs((r.get("duration") or 0) - seconds) <= 3)
            and (r.get("syncedLyrics") or r.get("plainLyrics"))]
    good.sort(key=lambda r: (not r.get("syncedLyrics"), abs((r.get("duration") or 0) - seconds)))
    folder = CACHE.parent / "lyrics" / hashlib.sha1(os.fsencode(path)).hexdigest()[:16]
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True, exist_ok=True)
    choices, seen = [], set()
    for r in good:
        synced = bool(r.get("syncedLyrics"))
        text = (r.get("syncedLyrics") or r.get("plainLyrics")).rstrip() + "\\n"
        if text in seen:
            continue
        seen.add(text)
        out = folder / f"{len(choices)}{'.lrc' if synced else '.txt'}"
        out.write_text(text, encoding="utf-8")
        choices.append((int(synced), int(r.get("duration") or 0), str(out)))
        if len(choices) == 8:
            break
    return {"status": "choices" if choices else "no match", "choices": choices}


def lyrics(target, artist="", title=""):
''', "helper: lyrics_list")
edit(F, 'choices=("lyrics", "search", "apply")', 'choices=("lyrics", "lyrics-list", "search", "apply")', "helper: command")
edit(F, '''        if args.command == "lyrics":
''', '''        if args.command == "lyrics-list":
            out = lyrics_list(path, args.artist, args.title)
        elif args.command == "lyrics":
''', "helper: dispatch")
edit(F, '''    if args.plain:
        print_plain(out)
''', '''    if args.plain and args.command == "lyrics-list":
        print("status\\t" + out.get("status", "error"))
        for synced, seconds, name in out.get("choices", []):
            print(f"c\\t{synced}\\t{seconds}\\t{name}")
    elif args.plain:
        print_plain(out)
''', "helper: plain output")
edit(F, "import argparse, base64, json,", "import argparse, base64, hashlib, json,", "helper: import")

# ---------------------------------------------------------------- the player
edit(C, '''static int ui_md_on = 0;                        /* v111c */
''', '''static int ui_md_on = 0;                        /* v111c */

/* v113: the lyrics card */
#define UI_LC_N 8
#define UI_LC_SECS 8                            /* then the best match is saved */
static int ui_lc_on = 0;                        /* 0 none, 1 looking, 2 choices, 3 a message */
static int ui_lc_n, ui_lc_sel = -1;
static struct { char file[1024]; int synced, secs; SDL_Rect r; } ui_lc_c[UI_LC_N];
static char ui_lc_song[4096], ui_lc_msg[160];
static int64_t ui_lc_until, ui_lc_anchor_t;
static int ui_lc_tc, ui_lc_tw;                  /* where the lyrics are on the music screen */
static int ui_lc_sx, ui_lc_sw_max;              /* how far the choices are scrolled, and can be */
static double ui_lc_grow;                       /* the x turning into a tick */
static void *ui_lc_tab;
static SDL_Rect ui_lc_card, ui_lc_btn, ui_lc_strip;
static void ui_lc_open(const char *song);
static void ui_lc_result(char *out);
static void ui_lc_tick(VideoState *is);
static void ui_lc_draw(void);
static void ui_lc_geom(void);
static int ui_lc_visible(void);
static int ui_lc_event(VideoState *is, SDL_Event *ev);
''', "state")

# the runner asks for the list and hands the answer to the card
edit(C, '''    ui_fx_quiet = quiet;
    ui_fx_len = 0;
    ui_fx_pid = fork();''', '''    ui_fx_quiet = quiet;
    ui_fx_len = 0;
    ui_lc_open(song);                           /* v113 */
    ui_fx_pid = fork();''', "open the card")
edit(C, 'execl(ui_fx_path, "ffplay-fetch", "lyrics", ui_fx_song, (char *)NULL);     /* v112d */',
     'execl(ui_fx_path, "ffplay-fetch", "lyrics-list", ui_fx_song, "--plain", (char *)NULL);     /* v112d, v113 */', "ask for the list")
edit(C, '''        close(fds[0]);
        return;
    }
    ui_fx_fd = fds[0];
    fcntl(ui_fx_fd, F_SETFL, O_NONBLOCK);
    if (!quiet)
        ui_apl_say("Looking for lyrics...");
}''', '''        close(fds[0]);
        ui_lc_on = 0;
        return;
    }
    ui_fx_fd = fds[0];
    fcntl(ui_fx_fd, F_SETFL, O_NONBLOCK);
}''', "no toast while looking")
a = "    saved = !!strstr(ui_fx_out, \"\\\"status\\\": \\\"saved\\\"\");\n"
t = files[C]
if a in t:
    i = t.index(a)
    j = t.index("\"No lyrics found\" : \"Couldn't fetch lyrics\");\n}", i)
    j = t.index("\n}", j)
    edit(C, t[i:j], "    ui_lc_result(ui_fx_out);                    /* v113 */", "answer goes to the card")
    edit(C, "    ssize_t n;\n    int saved;\n\n    if (!ui_fx_pid)", "    ssize_t n;\n\n    if (!ui_fx_pid)", "unused variable")
else:
    print("already there: answer goes to the card")

edit(C, '''    if (ui_ly_over[0] && !strcmp(ui_ly_over_for, path))
        f = fopen(ui_ly_over, "rb");''', '''    if (ui_lc_on == 2 && ui_lc_sel >= 0 && !strcmp(ui_lc_song, path))       /* v113: the preview */
        f = fopen(ui_lc_c[ui_lc_sel].file, "rb");
    if (!f && ui_ly_over[0] && !strcmp(ui_ly_over_for, path))
        f = fopen(ui_ly_over, "rb");''', "preview")

# the music screen says where its lyrics are, and they stop above the card
edit(C, '''    by = sy + (int)(40 * k);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    if (ui_ms_layer == 2) {''', '''    by = sy + (int)(40 * k);
    if (!ui_ms_tile && !ui_tv_on(is)) {         /* v113 */
        ui_lc_tc = tc;
        ui_lc_tw = tw;
        ui_lc_anchor_t = now;
        if (ui_lc_on && ui_lc_visible()) {
            ui_lc_geom();
            lybot = FFMIN(lybot, ui_lc_card.y - 8);
        }
    }
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    if (ui_ms_layer == 2) {''', "anchor under the lyrics")

edit(C, "    ui_nt_draw(is);\n", "    ui_nt_draw(is);\n    ui_lc_draw();                               /* v113 */\n", "draw", 2)
edit(C, '''        ui_fx_tick();                           /* v111b */
''', '''        ui_fx_tick();                           /* v111b */
        ui_lc_tick(is);                         /* v113 */
''', "tick")
edit(C, "return ui_apl_busy() || ui_tcm_pos >= 0 || ui_txm >= 0 || ui_md_on;",
     "return ui_apl_busy() || ui_tcm_pos >= 0 || ui_txm >= 0 || ui_md_on || ui_lc_on;", "glass")
edit(C, '''        if (ui_md_event(cur_stream, &event))    /* v111c: the details card */
            continue;
''', '''        if (ui_md_event(cur_stream, &event))    /* v111c: the details card */
            continue;
        if (ui_lc_event(cur_stream, &event))    /* v113: the lyrics card */
            continue;
''', "events")

# the countdown waits under the pointer
edit(C, '''    static UiHold rp, un, nt, bd, mx;''', '''    static UiHold rp, un, nt, bd, mx, lc;''', "hold state")
edit(C, '''    ui_hold_one(&mx, up, &card, &ui_mx_until, dt);
}''', '''    ui_hold_one(&mx, up, &card, &ui_mx_until, dt);

    up = ui_lc_on > 1 && ui_lc_visible();       /* v113 */
    ui_hold_one(&lc, up, &ui_lc_card, &ui_lc_until, dt);
}''', "hover pauses")

# the card itself, before the countdown code
edit(C, '''/* v110m: one card's countdown. It waits while the pointer is on the card''', r'''/* ----- v113: the lyrics card. Looking, the choices and the result all live in it. ----- */
static int ui_lc_covered(void)
{
    return ui_menu_open || ui_prefs_open || ui_pk_open || ui_q_open || ui_info_open || ui_ctx_open || ui_apl_open ||
           ui_rc_on || ui_tg_on || ui_md_on;
}

static int ui_lc_visible(void)
{
    return ui_lc_on && ui_lc_tab == (void *)cur_tab && cur_tab->window && !ui_too_small() && !ui_lc_covered();
}

static void ui_lc_reload(void)                  /* the lyrics are read again on the next drawing */
{
    if (!strcmp(ui_ly_path, ui_lc_song))
        ui_ly_path[0] = 0;
    ui_wake();
}

static void ui_lc_say(const char *msg)
{
    av_strlcpy(ui_lc_msg, msg, sizeof(ui_lc_msg));
    ui_lc_on = 3;
    ui_lc_sel = -1;
    ui_lc_until = av_gettime_relative() + 3500000;
}

/* choice i goes beside the song. "x": a lyrics file that is already there is never replaced. */
static void ui_lc_save(int i)
{
    static char buf[131072];
    const char *dot = strrchr(ui_lc_song, '.');
    char out[4200];
    size_t n = 0;
    FILE *in, *f = NULL;
    int ok = 0;

    snprintf(out, sizeof(out), "%.*s%s", dot && !strchr(dot, '/') ? (int)(dot - ui_lc_song) : (int)strlen(ui_lc_song),
             ui_lc_song, ui_lc_c[i].synced ? ".lrc" : ".txt");
    if ((in = fopen(ui_lc_c[i].file, "rb"))) {
        n = fread(buf, 1, sizeof(buf), in);
        fclose(in);
    }
    if (n && (f = fopen(out, "wbx"))) {
        ok = fwrite(buf, 1, n, f) == n;
        ok = !fclose(f) && ok;
    }
    ui_lc_say(ok ? "Lyrics saved" : "Couldn't save the lyrics");
    ui_lc_reload();
}

static void ui_lc_open(const char *song)
{
    if (ui_lc_on == 2)                          /* the last card was never answered: its song gets the best match */
        ui_lc_save(0);
    av_strlcpy(ui_lc_song, song, sizeof(ui_lc_song));
    ui_lc_tab = cur_tab;
    ui_lc_on = 1;
    ui_lc_n = ui_lc_sx = 0;
    ui_lc_sel = -1;
    ui_lc_grow = 0.0;
    ui_lc_until = 0;
}

static void ui_lc_result(char *out)
{
    char *line, *save = NULL, status[64] = "";

    if (ui_lc_on != 1 || strcmp(ui_lc_song, ui_fx_song))
        return;                                 /* closed while looking */
    for (line = av_strtok(out, "\n", &save); line; line = av_strtok(NULL, "\n", &save)) {
        int synced, secs, at = 0;

        if (!strncmp(line, "status\t", 7)) {
            av_strlcpy(status, line + 7, sizeof(status));
        } else if (ui_lc_n < UI_LC_N && sscanf(line, "c\t%d\t%d\t%n", &synced, &secs, &at) == 2 && at) {
            ui_lc_c[ui_lc_n].synced = synced;
            ui_lc_c[ui_lc_n].secs = secs;
            av_strlcpy(ui_lc_c[ui_lc_n++].file, line + at, sizeof(ui_lc_c[0].file));
        }
    }
    if (ui_lc_n) {
        ui_lc_on = 2;
        ui_lc_until = av_gettime_relative() + UI_LC_SECS * 1000000LL;
        ui_wake();
    } else if (ui_fx_quiet && !strcmp(status, "already has lyrics")) {
        ui_lc_on = 0;
    } else {
        ui_lc_say(!strcmp(status, "already has lyrics") ? "This song already has lyrics" :
                  !strncmp(status, "no artist", 9) ? "No artist tag, so no lyrics fetched" :
                  !strcmp(status, "no match") ? "No lyrics found" : "Couldn't fetch lyrics");
    }
}

static void ui_lc_label(int i, char *s, size_t size)
{
    av_strlcpy(s, ui_lc_c[i].synced ? "Synced" : "Plain", size);
    av_strlcatf(s, size, " %d", i + 1);
    if (ui_lc_c[i].secs > 0)
        av_strlcatf(s, size, "  \xc2\xb7  %d:%02d", ui_lc_c[i].secs / 60, ui_lc_c[i].secs % 60);
}

/* centred under the lyrics when the music screen is up, else in the middle; above the other cards at the bottom */
static void ui_lc_geom(void)
{
    int ww, wh, i, all = 0, max, w, tc, anchored = av_gettime_relative() - ui_lc_anchor_t < 300000;
    char s[64];

    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    tc = anchored ? ui_lc_tc : ww / 2;
    max = FFMAX(FFMIN(anchored ? ui_lc_tw : 520, ww - 24), 200);
    if (ui_lc_on == 2)
        for (i = 0; i < ui_lc_n; i++) {
            ui_lc_label(i, s, sizeof(s));
            all += ui_text_width(s, 14) + 26 + (i ? 8 : 0);
        }
    else
        all = ui_text_width(ui_lc_msg[0] && ui_lc_on == 3 ? ui_lc_msg : "Looking for lyrics...", 15) + 8;
    w = FFMIN(FFMAX(all + 70, 240), max);
    ui_lc_card = (SDL_Rect){ av_clip(tc - w / 2, 8, FFMAX(ww - w - 8, 8)), wh - 50 - 16, w, 50 };
    if (ui_un_on() || ui_nt_on() || av_gettime_relative() < ui_apl_toast_until)
        ui_lc_card.y = wh - 78 - 52 - 8 - 50;
    ui_lc_btn = (SDL_Rect){ ui_lc_card.x + w - 10 - 30, ui_lc_card.y + 10, 30, 30 };
    ui_lc_strip = (SDL_Rect){ ui_lc_card.x + 14, ui_lc_card.y + 10, ui_lc_btn.x - 10 - ui_lc_card.x - 14, 30 };
    ui_lc_sw_max = ui_lc_on == 2 ? FFMAX(all - ui_lc_strip.w, 0) : 0;
    ui_lc_sx = av_clip(ui_lc_sx, 0, ui_lc_sw_max);
    for (i = 0, w = ui_lc_strip.x - ui_lc_sx; i < ui_lc_n; i++) {
        ui_lc_label(i, s, sizeof(s));
        ui_lc_c[i].r = (SDL_Rect){ w, ui_lc_strip.y, ui_text_width(s, 14) + 26, 30 };
        w += ui_lc_c[i].r.w + 8;
    }
}

static void ui_lc_stroke(double x0, double y0, double x1, double y1, int a)
{
    double dx = x1 - x0, dy = y1 - y0, len = hypot(dx, dy), nx = -dy / len * 1.2, ny = dx / len * 1.2;
    SDL_Vertex v[4] = { { { x0 + nx, y0 + ny }, { 255, 255, 255, a } }, { { x1 + nx, y1 + ny }, { 255, 255, 255, a } },
                        { { x1 - nx, y1 - ny }, { 255, 255, 255, a } }, { { x0 - nx, y0 - ny }, { 255, 255, 255, a } } };
    static const int idx[6] = { 0, 1, 2, 0, 2, 3 };

    SDL_RenderGeometry(renderer, NULL, v, 4, idx, 6);
}

static void ui_lc_draw(void)
{
    int mx, my, i, ar, ag, ab, ink_keep = ui_ink_dark;
    double fade_keep = ui_fade, g;
    char s[64];

    if (!ui_lc_visible())
        return;
    ui_lc_geom();
    SDL_GetMouseState(&mx, &my);
    ar = av_clip(cfg_bar_r + 40, 0, 255);
    ag = av_clip(cfg_bar_g + 40, 0, 255);
    ab = av_clip(cfg_bar_b + 40, 0, 255);
    ui_ink_dark = 0;
    ui_fade = 1.0;
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_glass(&ui_lc_card, 25);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    if (ui_lc_on == 2) {
        SDL_RenderSetClipRect(renderer, &ui_lc_strip);
        for (i = 0; i < ui_lc_n; i++) {
            SDL_Rect r = ui_lc_c[i].r;
            int hot = SDL_PointInRect(&(SDL_Point){ mx, my }, &r) && mx < ui_lc_strip.x + ui_lc_strip.w;

            if (i == ui_lc_sel)
                SDL_SetRenderDrawColor(renderer, ar, ag, ab, 235);
            else
                SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 62 : 26);
            ui_pill(&r);
            ui_lc_label(i, s, sizeof(s));
            ui_label_c(r.x + r.w / 2, r.y + r.h / 2, s, 14, 245, 245, 245, 255);
        }
        SDL_RenderSetClipRect(renderer, NULL);
    } else {
        av_strlcpy(s, ui_lc_on == 1 ? "Looking for lyrics..." : ui_lc_msg, sizeof(s));
        ui_fit_text(s, 15, ui_lc_strip.w);
        ui_label_c(ui_lc_strip.x + ui_lc_strip.w / 2, ui_lc_strip.y + 15, s, 15, 245, 245, 245, 240);
    }

    /* the x grows into a tick once a choice is picked */
    ui_lc_grow += ((ui_lc_sel >= 0 ? 1.0 : 0.0) - ui_lc_grow) * 0.25;
    g = ui_lc_grow;
    i = SDL_PointInRect(&(SDL_Point){ mx, my }, &ui_lc_btn);
    SDL_SetRenderDrawColor(renderer, (int)(255 + (ar - 255) * g), (int)(255 + (ag - 255) * g), (int)(255 + (ab - 255) * g),
                           (int)((i ? 70 : 28) + ((i ? 255 : 225) - (i ? 70 : 28)) * g));
    ui_pill(&ui_lc_btn);
    if (g < 0.5) {
        ui_icon(UI_IC_X, ui_lc_btn.x + 8, ui_lc_btn.y + 15, 14, 245, 245, 245, (int)(255 * (1.0 - 2 * g)));
    } else {
        double cx = ui_lc_btn.x + 15, cy = ui_lc_btn.y + 15, k = 0.6 + 0.4 * g;

        ui_lc_stroke(cx - 7 * k, cy, cx - 2 * k, cy + 5 * k, 255);
        ui_lc_stroke(cx - 2 * k, cy + 5 * k, cx + 7 * k, cy - 5 * k, 255);
    }

    if (ui_lc_on == 2 && ui_lc_sel < 0) {       /* the time left */
        double left = av_clipd((ui_lc_until - av_gettime_relative()) / (UI_LC_SECS * 1000000.0), 0.0, 1.0);
        SDL_Rect ln = { ui_lc_card.x + 22, ui_lc_card.y + ui_lc_card.h - 5, (int)((ui_lc_card.w - 44) * left), 2 };

        if (ln.w > 0) {
            SDL_SetRenderDrawColor(renderer, ar, ag, ab, 220);
            SDL_RenderFillRect(renderer, &ln);
        }
    }
    ui_fade = fade_keep;
    ui_ink_dark = ink_keep;
}

static void ui_lc_tick(VideoState *is)
{
    static int64_t last = 0;
    int64_t now = av_gettime_relative(), dt = last ? FFMIN(now - last, 500000) : 0;

    last = now;
    if (!ui_lc_on)
        return;
    if (ui_lc_tab == (void *)cur_tab) {
        /* the song ended or was skipped: it gets the best match, not a choice that was only being tried */
        if (ui_lc_on > 1 && q_pos >= 0 && q_pos < q_count && strcmp(q_items[q_pos], ui_lc_song)) {
            if (ui_lc_on == 2)
                ui_lc_save(0);
            ui_lc_on = 0;
        } else if (ui_lc_on == 2 && ui_lc_covered()) {
            ui_lc_until += dt;                  /* under a menu or a panel: it waits */
        } else if (ui_lc_on == 2 && ui_lc_sel < 0 && now >= ui_lc_until) {
            ui_lc_save(0);
        } else if (ui_lc_on == 3 && now >= ui_lc_until) {
            ui_lc_on = 0;
        }
    }
    if (is)
        is->force_refresh = 1;
    ui_vi_until = now + 120000;
}

static int ui_lc_event(VideoState *is, SDL_Event *ev)
{
    int i, x, y;
    SDL_Point m;

    if (!ui_lc_visible() || !ui_lc_card.w)
        return 0;
    SDL_GetMouseState(&x, &y);
    m = (SDL_Point){ x, y };
    if (ev->type == SDL_MOUSEWHEEL) {
        if (!SDL_PointInRect(&m, &ui_lc_card))
            return 0;
        ui_lc_sx = av_clip(ui_lc_sx + (ev->wheel.x - ev->wheel.y) * 40, 0, ui_lc_sw_max);
    } else if (ev->type == SDL_KEYDOWN && ev->key.keysym.sym == SDLK_ESCAPE) {
        ui_lc_on = 0;
        ui_lc_reload();
    } else if (ev->type == SDL_MOUSEBUTTONDOWN && ev->button.button == SDL_BUTTON_LEFT) {
        m = (SDL_Point){ ev->button.x, ev->button.y };
        if (!SDL_PointInRect(&m, &ui_lc_card))
            return 0;
        if (SDL_PointInRect(&m, &ui_lc_btn)) {
            if (ui_lc_on == 2 && ui_lc_sel >= 0) {
                ui_lc_save(ui_lc_sel);
            } else {                            /* x: nothing is saved */
                ui_lc_on = 0;
                ui_lc_reload();
            }
        } else if (ui_lc_on == 2 && SDL_PointInRect(&m, &ui_lc_strip)) {
            for (i = 0; i < ui_lc_n; i++)
                if (SDL_PointInRect(&m, &ui_lc_c[i].r)) {
                    ui_lc_sel = i;
                    ui_lc_reload();
                }
        }
    } else {
        return 0;
    }
    ui_wake();
    if (is)
        is->force_refresh = 1;
    return 1;
}

/* v110m: one card's countdown. It waits while the pointer is on the card''', "the card")

if failed:
    sys.exit("Nothing was changed. These did not match:\n  " + "\n  ".join(failed))
for path, text in files.items():
    path.write_text(text, encoding="utf-8", errors="surrogateescape")
print(done, "edits")
