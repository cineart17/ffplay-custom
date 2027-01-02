#!/usr/bin/env python3
# v114c: a pencil instead of the "i" on the artwork, and "From file" in the details card.
# Needs v114b applied first.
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

# --- the helper: "pick" turns itself into the system's file dialog, which prints the chosen path ---
edit(PY, '''choices=("lyrics", "lyrics-list", "search", "hires", "apply"))''',
         '''choices=("lyrics", "lyrics-list", "search", "hires", "apply", "pick"))''')
edit(PY, '''            raise RuntimeError("no such file")
''', '''            raise RuntimeError("no such file")
        if args.command == "pick":  # exec: Cancel in the player then closes the dialog too
            os.execvp("zenity", ["zenity", "--file-selection", "--title=Choose artwork",
                                 f"--filename={path.resolve().parent}/",
                                 "--file-filter=Pictures (JPEG, PNG) | *.jpg *.jpeg *.png *.JPG *.JPEG *.PNG"])
''')

# --- the player ---
edit(C, '''#define UI_MD_N 9''', '''#define UI_MD_N 10''')    # one more place, for the picked file

edit(C, '''static SDL_Rect ui_md_hib;                      /* v114: the High-res button */''',
        '''static SDL_Rect ui_md_hib;                      /* v114: the High-res button */
static SDL_Rect ui_md_from;                     /* v114c: the "From file" button */
static int ui_md_picking;                       /* v114c: the file dialog is open */''')

edit(C, '''    ui_label(ui_md_btn.x + (s - ui_text_width("i", s / 2 + 2)) / 2, ui_md_btn.y + s / 2, "i", s / 2 + 2, 245, 245, 245, a);''',
        '''    ui_icon(UI_IC_PENCIL, ui_md_btn.x + (s - s / 2) / 2, ui_md_btn.y + s / 2, s / 2, 245, 245, 245, a);     /* v114c */''')

edit(C, '''    ui_md_pid = 0;
    ui_md_hiing = 0;
}''', '''    ui_md_pid = 0;
    ui_md_hiing = 0;
    ui_md_picking = 0;
}''')

edit(C, '''static void ui_md_tick(VideoState *is)
{''', '''/* v114c: ask for a picture on this computer */
static void ui_md_pick(void)
{
    const char *argv[] = { "ffplay-fetch", "pick", ui_md_path, "--plain", NULL };

    if (ui_md_pid)
        return;
    ui_md_saving = 0;
    ui_md_msg[0] = 0;
    ui_md_run(argv, NULL);
    ui_md_picking = ui_md_pid != 0;
}

/* v114c: the dialog's answer is a path, or nothing if it was cancelled. Nothing is written until Apply. */
static void ui_md_pick_read(void)
{
    int i, j;

    ui_md_picking = 0;
    ui_md_out[strcspn(ui_md_out, "\\n")] = 0;
    if (ui_md_out[0] != '/') {
        if (ui_md_out[0])                       /* the helper's own answer: the dialog did not start */
            av_strlcpy(ui_md_msg, "Couldn't open the file dialog (is zenity installed?)", sizeof(ui_md_msg));
        return;
    }
    for (j = 1; j < ui_md_n && strcmp(ui_md_e[j].src, "file"); j++)
        ;                                       /* a file picked before is replaced */
    j = FFMIN(j, UI_MD_N - 1);
    i = ui_md_i;
    if (i != j)
        ui_md_e[j] = ui_md_e[i];                /* keep the words that are in the boxes */
    av_strlcpy(ui_md_e[j].art, ui_md_out, sizeof(ui_md_e[j].art));
    av_strlcpy(ui_md_e[j].src, "file", sizeof(ui_md_e[j].src));
    ui_md_e[j].hi_got = ui_md_e[j].hi_on = ui_md_e[j].match = 0;
    ui_md_n = FFMAX(ui_md_n, j + 1);
    ui_md_forget_covers();
    ui_md_i = j;
    for (i = 0; i < UI_MD_F; i++)
        ui_md_cur[i] = (int)strlen(ui_md_e[j].f[i]);
    ui_md_pos = ui_md_to = j;
}

static void ui_md_tick(VideoState *is)
{''')

edit(C, '''    if (ui_md_hiing)
        ui_md_hires_read();''', '''    if (ui_md_picking)
        ui_md_pick_read();
    else if (ui_md_hiing)
        ui_md_hires_read();''')

edit(C, '''    if (ui_md_i)
        snprintf(s, sizeof(s), "%d of %d''', '''    if (ui_md_i && !strcmp(ui_md_e[ui_md_i].src, "file"))
        av_strlcpy(s, "Your picture", sizeof(s));
    else if (ui_md_i)
        snprintf(s, sizeof(s), "%d of %d''')

edit(C, '''    if (ui_md_i && *ui_md_e[ui_md_i].art) {''',
        '''    if (ui_md_i && *ui_md_e[ui_md_i].art && strcmp(ui_md_e[ui_md_i].src, "file")) {''')

# "From file" sits at the left of the caption, High-res at the right; the caption stays centred between them
edit(C, '''    ui_fit_text(s, fpx - 2, w - 2 * pad - k);
    ui_label(x + pad + (w - 2 * pad - k - ui_text_width(s, fpx - 2)) / 2,''',
        '''    i = ui_text_width("From file", fpx) + 24;
    ui_md_from = (SDL_Rect){ x + pad, pic.y + art + (int)(16 * z) - fpx * 9 / 10, i, fpx * 18 / 10 };
    ui_md_pill(&ui_md_from, "From file", 0, !!ui_md_pid);
    k = FFMAX(k, i + 8);                        /* the same room on both sides */
    ui_fit_text(s, fpx - 2, w - 2 * pad - 2 * k);
    ui_label(x + pad + (w - 2 * pad - ui_text_width(s, fpx - 2)) / 2,''')

edit(C, '''            } else if (ui_pf_in(&ui_md_hib, x, y)) {             /* v114 */''',
        '''            } else if (ui_pf_in(&ui_md_from, x, y)) {            /* v114c */
                ui_md_pick();
            } else if (ui_pf_in(&ui_md_hib, x, y)) {             /* v114 */''')

# write only if every edit worked
if failed:
    print("FAILED: nothing was written")
    sys.exit(1)
if changed:
    for p in text:
        open(p, "w", encoding="utf-8", errors="surrogateescape").write(text[p])
print("edits applied:", changed)
