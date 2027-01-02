#!/usr/bin/env python3
# v114b: "Fetch now" can replace lyrics a song already has. The card shows a "Current" choice.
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

# --- the helper: list choices even when the song has lyrics, if asked to ---
edit(PY, '''def lyrics_list(path, want_artist="", want_title=""):''',
         '''def lyrics_list(path, want_artist="", want_title="", replace=False):''')
edit(PY, '''beside the song."""
    if has_lyrics(path):
        return''', '''beside the song."""
    have = has_lyrics(path)
    if have and not replace:
        return''')
edit(PY, '''    return {"status": "choices" if choices else "no match", "choices": choices}''',
         '''    return {"status": "choices" if choices else "no match", "have": have, "choices": choices}''')
edit(PY, '''    ap.add_argument("--plain", action="store_true")''',
         '''    ap.add_argument("--plain", action="store_true")
    ap.add_argument("--replace", action="store_true")''')
edit(PY, '''            out = lyrics_list(path, args.artist, args.title)''',
         '''            out = lyrics_list(path, args.artist, args.title, args.replace)''')
edit(PY, '''        print("status\\t" + out.get("status", "error"))''',
         '''        print("status\\t" + out.get("status", "error"))
        if out.get("have"):
            print("have\\t1")''')

# --- the player ---
edit(C, '''#define UI_LC_N 8''', '''#define UI_LC_N 9''')      # room for "Current" and 8 choices
edit(C, '''static int ui_lc_picked; ''', '''static int ui_lc_have;                          /* v114b: the song has lyrics; choice 0 is "Current" */
static int ui_lc_picked; ''')

# only "Fetch now" (not quiet) asks to replace; a quiet look-up ends the list at the first NULL
edit(C, '''"lyrics-list", ui_fx_song, "--plain", (char *)NULL);''',
        '''"lyrics-list", ui_fx_song, "--plain", quiet ? (char *)NULL : "--replace", (char *)NULL);''')

# a preview of new lyrics is shown without the timing nudge saved for the old ones
edit(C, '''        f = fopen(ui_lc_c[ui_lc_sel].file, "rb");
''', '''        f = fopen(ui_lc_c[ui_lc_sel].file, "rb");
    if (f)
        ui_ly_delay = 0;                        /* v114b */
''')

edit(C, '''    int ok = 0;

    snprintf(out, sizeof(out), "%.*s%s", dot && !strchr(dot, '/') ? (int)(dot - ui_lc_song) : (int)strlen(ui_lc_song),
             ui_lc_song, ui_lc_c[i].synced ? ".lrc" : ".txt");''',
'''    int ok = 0, k;
    int base = dot && !strchr(dot, '/') ? (int)(dot - ui_lc_song) : (int)strlen(ui_lc_song);
    const char *ext[4] = { ".lrc", ".LRC", ".txt", ".TXT" };
    char tmp[4210], old[4200], bak[4210];

    if (!ui_lc_c[i].file[0]) {                  /* v114b: "Current": nothing is written */
        ui_lc_say("Kept your lyrics");
        ui_lc_reload();
        return;
    }
    /* v114b: a replacement is always .lrc, so that it wins over words kept in the song's tags */
    snprintf(out, sizeof(out), "%.*s%s", base, ui_lc_song, ui_lc_c[i].synced || ui_lc_have ? ".lrc" : ".txt");''')

edit(C, '''    if (n && (f = fopen(out, "wbx"))) {
        ok = fwrite(buf, 1, n, f) == n;
        ok = !fclose(f) && ok;
    }''', '''    snprintf(tmp, sizeof(tmp), "%s%s", out, ui_lc_have ? ".new" : "");
    if (n && (f = fopen(tmp, ui_lc_have ? "wb" : "wbx"))) {
        ok = fwrite(buf, 1, n, f) == n;
        ok = !fclose(f) && ok;
    }
    if (ok && ui_lc_have) {                     /* v114b: the old files are set aside as .bak */
        for (k = 0; k < 4; k++) {
            snprintf(old, sizeof(old), "%.*s%s", base, ui_lc_song, ext[k]);
            snprintf(bak, sizeof(bak), "%s.bak", old);
            if (access(old, F_OK))
                continue;
            if (access(bak, F_OK))
                rename(old, bak);
            else
                remove(old);                    /* the first original is already in the .bak */
        }
        ok = !rename(tmp, out);
    }
    if (ok) {                                   /* v114b: drop a hand-picked file and the old timing */
        if (!strcmp(ui_ly_over_for, ui_lc_song))
            ui_ly_over[0] = 0;
        if (ui_lc_have)
            ui_tm_set(UI_TM_LYR, ui_lc_song, 0);
    }''')

edit(C, '''    ui_lc_picked = 0;
    ui_lc_grow = 0.0;''', '''    ui_lc_picked = 0;
    ui_lc_have = 0;
    ui_lc_grow = 0.0;''')

edit(C, '''            av_strlcpy(status, line + 7, sizeof(status));
        } else if''', '''            av_strlcpy(status, line + 7, sizeof(status));
        } else if (!strcmp(line, "have\\t1") && !ui_lc_n) {     /* v114b: "Current" goes first */
            ui_lc_have = 1;
            ui_lc_c[0].file[0] = 0;
            ui_lc_c[0].synced = ui_lc_c[0].secs = 0;
            ui_lc_n = 1;
        } else if''')

edit(C, '''    if (ui_lc_n) {
        ui_lc_on = 2;''', '''    if (ui_lc_have && ui_lc_n == 1) {           /* v114b: only "Current" */
        ui_lc_say("No other lyrics found");
    } else if (ui_lc_n) {
        ui_lc_on = 2;''')
edit(C, '''        ui_lc_sel = 0;                          /* v114: show the best match straight away */''',
        '''        ui_lc_sel = ui_lc_have;                 /* v114: show the best match straight away */''')

edit(C, '''    av_strlcpy(s, ui_lc_c[i].synced ? "Synced" : "Plain", size);
    av_strlcatf(s, size, " %d", i + 1);''', '''    if (!ui_lc_c[i].file[0]) {                  /* v114b */
        av_strlcpy(s, "Current", size);
        return;
    }
    av_strlcpy(s, ui_lc_c[i].synced ? "Synced" : "Plain", size);
    av_strlcatf(s, size, " %d", i + 1 - ui_lc_have);''')

# write only if every edit worked
if failed:
    print("FAILED: nothing was written")
    sys.exit(1)
if changed:
    for p in text:
        open(p, "w", encoding="utf-8", errors="surrogateescape").write(text[p])
print("edits applied:", changed)
