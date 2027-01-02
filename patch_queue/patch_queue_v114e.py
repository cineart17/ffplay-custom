#!/usr/bin/env python3
# v114e: after "Fetch now" in the Playback panel, the panel says what happened, then closes on the lyrics card.
# Needs v114d applied first.
# Run from ~/build/ffmpeg-6.1.1 (it also edits the helper in the repo).
import os, sys

C = "fftools/ffplay.c"
PY = os.environ.get("FETCH", os.path.expanduser("~/projects/ffplay-custom/tools/ffplay-fetch"))
text = {p: open(p, encoding="utf-8", errors="surrogateescape").read() for p in (C,)}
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

edit(C, '''static void ui_fx_start(const char *song, int quiet)
{''', '''static int ui_fx_panel;                         /* v114e: "Fetch now" was pressed in the panel */
static int64_t ui_fx_close_at;                  /* v114e: when the panel makes way for the card */
static const char *ui_fx_note = "";             /* v114e: what the button says until then */

static void ui_fx_start(const char *song, int quiet)
{''')

# the handover: checked on every pass, the answer is shown for a moment first
edit(C, '''    char drop[256];
    ssize_t n;

    if (!ui_fx_pid)
        return;''', '''    char drop[256];
    ssize_t n;

    if (ui_fx_close_at && av_gettime_relative() >= ui_fx_close_at) {     /* v114e */
        ui_fx_close_at = 0;
        if (ui_info_open && ui_info_mode == 1) {        /* still on the Playback panel */
            ui_menu_open = 0;
            ui_info_open = 0;
            if (ui_lc_on == 3)                          /* a message gets its full time once it is seen */
                ui_lc_until = av_gettime_relative() + UI_LC_SECS * 1000000LL;
            ui_wake();
        }
    }
    if (!ui_fx_pid)
        return;''')

edit(C, '''    ui_lc_result(ui_fx_out);                    /* v113 */''', '''    ui_lc_result(ui_fx_out);                    /* v113 */
    if (ui_fx_panel) {                          /* v114e */
        ui_fx_panel = 0;
        ui_fx_note = ui_lc_on == 2 ? "Fetched" : strstr(ui_lc_msg, "Couldn't") ? "Couldn't fetch" : "Nothing found";
        ui_fx_close_at = av_gettime_relative() + 900000;
    }''')

edit(C, '''ui_fx_pid ? "Fetching..." : "Fetch now",''',
        '''ui_fx_pid ? "Fetching..." : ui_fx_close_at ? ui_fx_note : "Fetch now",''')

edit(C, '''            if (q_pos >= 0 && ui_ly_path[0])
                ui_fx_start(ui_ly_path, 0);''', '''            if (q_pos >= 0 && ui_ly_path[0]) {
                ui_fx_start(ui_ly_path, 0);
                ui_fx_panel = ui_fx_pid != 0;   /* v114e */
            }''')

# write only if every edit worked
if failed:
    print("FAILED: nothing was written")
    sys.exit(1)
if changed:
    for p in text:
        open(p, "w", encoding="utf-8", errors="surrogateescape").write(text[p])
print("edits applied:", changed)
