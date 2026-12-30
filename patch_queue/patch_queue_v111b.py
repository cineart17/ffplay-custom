#!/usr/bin/env python3
"""v111b: online lyrics in the player (switch + Fetch now). Run inside ~/build/ffmpeg-6.1.1.
Needs v111. Writes only if every edit matches exactly once."""
import sys
from pathlib import Path

path = Path("fftools/ffplay.c")
src = path.read_text(encoding="utf-8", errors="surrogateescape")
if "ui_fx_start" in src:
    sys.exit("v111b is already applied. Nothing written.")

def edit(old, new):
    global src
    if src.count(old) != 1:
        sys.exit(f"FAILED: expected once, found {src.count(old)}: {old[:70]!r}. Nothing written.")
    src = src.replace(old, new)

# the setting
edit('''static int     cfg_show_lyrics = 1;''', '''static int     cfg_ly_online = 0;           /* v111b: 1 = a song without lyrics looks for them online */
static int     cfg_show_lyrics = 1;''')
edit('''    { "show_lyrics", ST_BOOL,''', '''    { "lyrics_online", ST_BOOL, &cfg_ly_online, 0, 0, 1, 0,
      "v111b: 1 = a song without lyrics looks for them online (sends artist, title and length), 0 = only when you press Fetch now" },
    { "show_lyrics", ST_BOOL,''')

# the background run (defined ahead of the Playback panel, which uses it)
edit('''#define UI_PB_ROW   40''', r'''/* v111b: ffplay-fetch runs beside the player. One run at a time; its answer is read without waiting. */
static pid_t ui_fx_pid = 0;
static int ui_fx_fd = -1, ui_fx_len = 0, ui_fx_quiet = 0, ui_fx_tn = 0;
static char ui_fx_out[8192], ui_fx_song[4096], *ui_fx_tried[64];

static int ui_fx_have(void)
{
    static int have = -1;
    const char *p = getenv("PATH");
    char f[PATH_MAX];

    if (have >= 0)
        return have;
    for (have = 0; p && *p && !have; p += *p == ':') {
        int n = (int)strcspn(p, ":");

        snprintf(f, sizeof(f), "%.*s/ffplay-fetch", n, p);
        have = !access(f, X_OK);
        p += n;
    }
    return have;
}

static void ui_fx_start(const char *song, int quiet)
{
    int fds[2], i;
    struct stat st;

    if (ui_fx_pid || !ui_fx_have() || stat(song, &st) || !S_ISREG(st.st_mode) || pipe(fds))
        return;
    av_strlcpy(ui_fx_song, song, sizeof(ui_fx_song));
    ui_fx_quiet = quiet;
    ui_fx_len = 0;
    ui_fx_pid = fork();
    if (!ui_fx_pid) {
        int nul = open("/dev/null", O_RDWR);

        dup2(nul, 0);
        dup2(fds[1], 1);
        dup2(nul, 2);
        for (i = 3; i < 1024; i++)
            close(i);
        execlp("ffplay-fetch", "ffplay-fetch", "lyrics", ui_fx_song, (char *)NULL);
        _exit(127);
    }
    close(fds[1]);
    if (ui_fx_pid < 0) {
        ui_fx_pid = 0;
        close(fds[0]);
        return;
    }
    ui_fx_fd = fds[0];
    fcntl(ui_fx_fd, F_SETFL, O_NONBLOCK);
    if (!quiet)
        ui_apl_say("Looking for lyrics...");
}

/* the switch is on: each song is looked up once per run of the player */
static void ui_fx_auto(const char *song)
{
    int i;

    if (ui_fx_pid || !ui_fx_have())
        return;
    for (i = 0; i < 64; i++)
        if (ui_fx_tried[i] && !strcmp(ui_fx_tried[i], song))
            return;
    av_free(ui_fx_tried[ui_fx_tn]);
    ui_fx_tried[ui_fx_tn] = av_strdup(song);
    ui_fx_tn = (ui_fx_tn + 1) % 64;
    ui_fx_start(song, 1);
}

static void ui_fx_tick(void)
{
    char drop[256];
    ssize_t n;
    int saved;

    if (!ui_fx_pid)
        return;
    for (;;) {
        int room = (int)sizeof(ui_fx_out) - 1 - ui_fx_len;

        n = read(ui_fx_fd, room ? ui_fx_out + ui_fx_len : drop, room ? room : (int)sizeof(drop));
        if (n <= 0)
            break;
        if (room)
            ui_fx_len += n;
    }
    if (n < 0 && (errno == EAGAIN || errno == EINTR))
        return;                                 /* still looking */
    close(ui_fx_fd);
    waitpid(ui_fx_pid, NULL, 0);
    ui_fx_pid = 0;
    ui_fx_out[ui_fx_len] = 0;
    saved = !!strstr(ui_fx_out, "\"status\": \"saved\"");
    if (saved && !strcmp(ui_ly_path, ui_fx_song))
        ui_ly_path[0] = 0;                      /* read again on the next drawing */
    if (saved)
        ui_apl_say("Lyrics saved");
    else if (!ui_fx_quiet)
        ui_apl_say("%s", strstr(ui_fx_out, "already has lyrics") ? "This song already has lyrics" :
                         strstr(ui_fx_out, "no artist") ? "No artist tag, so no lyrics fetched" :
                         strstr(ui_fx_out, "no match") ? "No lyrics found" : "Couldn't fetch lyrics");
}

#define UI_PB_ROW   40''')
edit('''        ui_ly_load(is, q_items[q_pos]);
    ui_ly_area''', '''        ui_ly_load(is, q_items[q_pos]);
    if (cfg_ly_online && cfg_show_lyrics && !ui_ly_n)           /* v111b */
        ui_fx_auto(q_items[q_pos]);
    ui_ly_area''')
edit('''UI_TIMED(ui_mpris_tick(is));''', '''UI_TIMED(ui_mpris_tick(is));
        ui_fx_tick();                           /* v111b */''')

# the two rows in the Lyrics card
edit('''UI_PB_RECENT, UI_PB_RECCLR, UI_PB_JUMP };''', '''UI_PB_RECENT, UI_PB_RECCLR, UI_PB_JUMP, UI_PB_LYNET, UI_PB_LYNOW };''')
edit('''                ui_pb_add(r, &n, UI_PB_LYDLY, 0, UI_PB_ROW);
''', '''                ui_pb_add(r, &n, UI_PB_LYDLY, 0, UI_PB_ROW);
            if (ui_fx_have()) {                                             /* v111b */
                ui_pb_add(r, &n, UI_PB_LYNET, 0, UI_PB_ROW);
                ui_pb_add(r, &n, UI_PB_LYNOW, 0, UI_PB_ROW);
            }
''')
edit('''/* v103i: the style rows of the Subtitles card */''', '''/* v111b */
static void ui_pb_switch(const SDL_Rect *r, int on);
static void ui_pb_fetch(const SDL_Rect *r, int type, int hot)
{
    int cy = r->y + r->h / 2;

    ui_pb_icon(r, UI_IC_LYRICS, hot);
    ui_label(r->x + 20 + UI_Q_ICW, cy, type == UI_PB_LYNET ? "Fetch lyrics online" : ui_fx_pid ? "Fetching..." : "Fetch now",
             18, 240, 240, 240, hot ? 255 : 220);
    if (type == UI_PB_LYNET)
        ui_pb_switch(r, cfg_ly_online);
}

/* v103i: the style rows of the Subtitles card */''')
edit('''        case UI_PB_LYDLY:
            ui_pb_extra(&r, rows[i].type, hot);
            break;''', '''        case UI_PB_LYDLY:
            ui_pb_extra(&r, rows[i].type, hot);
            break;
        case UI_PB_LYNET: case UI_PB_LYNOW:     /* v111b */
            ui_pb_fetch(&r, rows[i].type, hot);
            break;''')
edit('''        case UI_PB_LYDLY:
            ui_pb_extra_click(&r, rows[i].type, x, y);
            break;''', '''        case UI_PB_LYDLY:
            ui_pb_extra_click(&r, rows[i].type, x, y);
            break;
        case UI_PB_LYNET:                       /* v111b */
            cfg_ly_online = !cfg_ly_online;
            settings_save();
            if (cfg_ly_online) {                /* switched on: songs may be tried again */
                int k;

                for (k = 0; k < 64; k++)
                    av_freep(&ui_fx_tried[k]);
            }
            break;
        case UI_PB_LYNOW:
            if (q_pos >= 0 && ui_ly_path[0])
                ui_fx_start(ui_ly_path, 0);
            break;''')

path.write_text(src, encoding="utf-8", errors="surrogateescape")
print("v111b applied")
