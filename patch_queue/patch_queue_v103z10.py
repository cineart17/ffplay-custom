#!/usr/bin/env python3
"""v103z10: drive checks cannot stall the window; cleared resume positions stay cleared.
Run from ~/build/ffmpeg-6.1.1, on top of v103z9. Nothing is written unless every edit fits."""
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
if "v103z10" in src:
    print("Already applied (v103z10): nothing changed.")
    sys.exit(0)
if "v103z9" not in src:
    sys.exit("v103z9 is not applied yet: apply it first. Nothing was written.")

count = 0

def edit(name, old, new):
    global src, count
    n = src.count(old)
    if n != 1:
        sys.exit("FAILED at '%s': anchor found %d times. Nothing was written." % (name, n))
    src = src.replace(old, new)
    count += 1
    print("ok  " + name)

edit("the drive probe",
"""static int ui_path_hidden(const char *path);    /* v103z9 */""",
r"""/* v103z10: a dead network drive can hold stat() or realpath() for minutes. The main loop never calls them itself for these
   checks: a helper thread does, and is waited on for 150 ms. No answer = "not known", and nothing is dropped. While a helper
   is held, its drive (or its folder, on the system drive) is not asked again. */
#include <mntent.h>
#define UI_PROBE_N 4
#define UI_PROBE_MS 150

typedef struct {
    char path[PATH_MAX + 1], real[PATH_MAX + 1], area[PATH_MAX + 1];
    int missing, gone, has_real, busy;
    SDL_sem *go, *done;
} UiProbe;

static int ui_probe_thread(void *arg)
{
    UiProbe *p = arg;
    char dir[PATH_MAX + 1], *slash;
    struct stat st;

    for (;;) {
        SDL_SemWait(p->go);
        p->missing = stat(p->path, &st) != 0;
        p->gone = 0;
        if (p->missing && errno == ENOENT && p->path[0] == '/') {
            av_strlcpy(dir, p->path, sizeof(dir));
            slash = strrchr(dir, '/');
            slash[slash == dir] = 0;
            p->gone = !stat(dir, &st);
        }
        p->has_real = !p->missing && realpath(p->path, p->real) != NULL;
        SDL_SemPost(p->done);
    }
    return 0;
}

/* The drive a path is on (from the mount table, which never waits); on the system drive, its folder */
static void ui_probe_area(const char *path, char *area, size_t size)
{
    FILE *f = setmntent("/proc/self/mounts", "r");
    struct mntent *m;
    size_t best = 1, n;
    char *slash;

    av_strlcpy(area, "/", size);
    while (f && (m = getmntent(f))) {
        n = strlen(m->mnt_dir);
        if (n > best && !strncmp(path, m->mnt_dir, n) && (path[n] == '/' || !path[n])) {
            best = n;
            av_strlcpy(area, m->mnt_dir, size);
        }
    }
    if (f)
        endmntent(f);
    if (best == 1) {
        av_strlcpy(area, path, size);
        slash = strrchr(area, '/');
        if (slash)
            slash[slash == area] = 0;
    }
}

/* 1 = answered. missing, gone and real (may be NULL; PATH_MAX + 1 long, "" if unknown) are filled in. */
static int ui_probe(const char *path, int *missing, int *gone, char *real)
{
    static UiProbe probe[UI_PROBE_N];
    static SDL_SpinLock lock;
    char area[PATH_MAX + 1];
    UiProbe *p = NULL;
    int i, ok = 0;

    if (missing)
        *missing = 0;
    if (gone)
        *gone = 0;
    if (real)
        real[0] = 0;
    if (strlen(path) > PATH_MAX || !SDL_AtomicTryLock(&lock))
        return 0;
    ui_probe_area(path, area, sizeof(area));
    for (i = 0; i < UI_PROBE_N; i++) {
        if (probe[i].busy && !SDL_SemTryWait(probe[i].done))
            probe[i].busy = 0;                  /* it came back after all */
        if (probe[i].busy && !strcmp(probe[i].area, area))
            goto out;                           /* this drive is not answering */
        if (!probe[i].busy && !p)
            p = &probe[i];
    }
    if (!p)
        goto out;
    if (!p->done) {
        SDL_Thread *t;

        p->go = SDL_CreateSemaphore(0);
        p->done = SDL_CreateSemaphore(0);
        t = p->go && p->done ? SDL_CreateThread(ui_probe_thread, "drive check", p) : NULL;
        if (!t) {
            p->done = NULL;
            goto out;
        }
        SDL_DetachThread(t);
    }
    av_strlcpy(p->path, path, sizeof(p->path));
    av_strlcpy(p->area, area, sizeof(p->area));
    SDL_SemPost(p->go);
    if (SDL_SemWaitTimeout(p->done, UI_PROBE_MS)) {
        p->busy = 1;
        goto out;
    }
    ok = 1;
    if (missing)
        *missing = p->missing;
    if (gone)
        *gone = p->gone;
    if (real && p->has_real)
        av_strlcpy(real, p->real, PATH_MAX + 1);
out:
    SDL_AtomicUnlock(&lock);
    return ok;
}

/* The main loop's "is this queued file gone?" (the background check uses ui_file_missing itself) */
static int ui_file_missing_now(const char *path)
{
    int missing = 0;

    if (!path || !path[0] || strstr(path, "://") || !strncmp(path, "pipe:", 5))
        return 0;
    return ui_probe(path, &missing, NULL, NULL) && missing;
}

static int ui_path_hidden(const char *path);    /* v103z9 */""")

edit("hidden: no wait",
"""    return ui_dot_part(path) || (realpath(path, full) && ui_dot_part(full));
}""",
"""    if (ui_dot_part(path))
        return 1;
    ui_probe(path, NULL, NULL, full);           /* v103z10: where a link leads */
    return full[0] && ui_dot_part(full);
}""")

a = src.find("static int ui_path_gone(const char *path)\n{")
b = src.find("/* v103s: the files played last", a)
if a < 0 or b < 0:
    sys.exit("FAILED at 'gone: no wait': not found. Nothing was written.")
edit("gone: no wait", src[a:b],
"""static int ui_path_gone(const char *path)
{
    int gone = 0;

    return path && path[0] == '/' && ui_probe(path, NULL, &gone, NULL) && gone;    /* v103z10 */
}

""")

edit("recent add: no wait",
"    if (realpath(name, full))           /* a file:",
"    ui_probe(name, NULL, NULL, full);   /* v103z10 */\n    if (full[0])                        /* a file:")

n = src.count("if (ui_file_missing(q_items[q_pos])) {")
if n != 2:
    sys.exit("FAILED at 'queue skip': found %d times, expected 2. Nothing was written." % n)
src = src.replace("if (ui_file_missing(q_items[q_pos])) {", "if (ui_file_missing_now(q_items[q_pos])) {")
count += 1
print("ok  queue skip: no wait")

# ---------------- cleared resume positions stay cleared ----------------
edit("remember what was open",
"static unsigned ui_stream_serial = 0;",
"static unsigned ui_res_cleared = 0;         /* v103z10: streams up to this number were open at a Clear: not saved again */\nstatic unsigned ui_stream_serial = 0;")

edit("set it on Clear",
"""        ui_res_n = 0;
        ui_res_write();
        ui_apl_say("Resume positions cleared");""",
"""        ui_res_n = 0;
        ui_res_cleared = ui_stream_serial;      /* v103z10 */
        ui_res_write();
        ui_apl_say("Resume positions cleared");""")

edit("do not save those",
"""    if (!cfg_resume || !is || !is->filename)
        return;
    ui_res_load();
    if (is->ui_finished) {""",
"""    if (!cfg_resume || !is || !is->filename || is->stream_id <= ui_res_cleared)    /* v103z10 */
        return;
    ui_res_load();
    if (is->ui_finished) {""")

open(PATH, "w", encoding="utf-8").write(src)
print("%d edits applied to %s" % (count, PATH))
