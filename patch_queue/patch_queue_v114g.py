#!/usr/bin/env python3
# v114g: say so inside the player when Python 3 is missing. Run from ~/build/ffmpeg-6.1.1
import sys

C = "fftools/ffplay.c"
text = open(C, encoding="utf-8", errors="surrogateescape").read()
changed = 0

def edit(old, new):
    # replace one exact piece; skip it if it is already there
    global text, changed
    if new in text:
        return
    if text.count(old) != 1:
        sys.exit("FAILED (found %d times), nothing was written: %s" % (text.count(old), old.strip().split("\n")[0]))
    text = text.replace(old, new)
    changed += 1

# 1: the check, placed before ui_fx_start so every later part can use it
edit('''static void ui_fx_start(const char *song, int quiet)
{''', '''/* v114g: both helpers are Python scripts */
static int ui_py_have(void)
{
    static int have = -1;
    const char *p = getenv("PATH");
    char path[4096];

    if (have >= 0)
        return have;
    for (have = 0; p && *p && !have; p += *p == ':') {
        int n = (int)strcspn(p, ":");

        snprintf(path, sizeof(path), "%.*s/python3", n, p);
        have = !access(path, X_OK);
        p += n;
    }
    return have;
}

static void ui_fx_start(const char *song, int quiet)
{''')

# 2: the lyrics card
edit('''        ui_lc_say(!strcmp(status, "already has lyrics") ? "This song already has lyrics" :''',
     '''        ui_lc_say(!ui_py_have() ? "Couldn't fetch: Python 3 is missing" :       /* v114g */
                  !strcmp(status, "already has lyrics") ? "This song already has lyrics" :''')

# 3: the details card, searching
edit('''        if (!ui_md_msg[0])
            av_strlcpy(ui_md_msg, "The search failed", sizeof(ui_md_msg));''',
     '''        if (!ui_md_msg[0])
            av_strlcpy(ui_md_msg, ui_py_have() ? "The search failed" : "Python 3 is missing",      /* v114g */
                       sizeof(ui_md_msg));''')

# 4: the details card, saving
edit('''!strncmp(ui_md_out, "error\\t", 6) ? ui_md_out + 6 : "the helper failed");''',
     '''!strncmp(ui_md_out, "error\\t", 6) ? ui_md_out + 6 :
                 ui_py_have() ? "the helper failed" : "Python 3 is missing");          /* v114g */''')

if changed:
    open(C, "w", encoding="utf-8", errors="surrogateescape").write(text)
print("edits applied:", changed)
