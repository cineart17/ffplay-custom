#!/usr/bin/env python3
"""v103z8: private hidden files, deleted files forgotten. Run from ~/build/ffmpeg-6.1.1."""
import sys
from pathlib import Path

F = Path("fftools/ffplay.c")
s = F.read_text()
MARK = "/* v103z8 */"
if MARK in s:
    sys.exit("Already applied")

def patch(name, old, new):
    global s
    n = s.count(old)
    if n != 1:
        sys.exit(f"FAILED: {name} (found {n} times). Nothing was written.")
    s = s.replace(old, new)
    print("ok:", name)

if "UI_TH_LBL" not in s:                 # added by v103z7
    sys.exit("Apply v103z7 first")

patch("tests for hidden and deleted files",
      "/* v103s: the files played last, newest first, in ~/.config/ffplay-custom/recent_files.txt */\n",
      r"""/* v103z8: is any part of the path hidden (a file or folder whose name starts with a dot)? "." and ".." are not. */
static int ui_dot_part(const char *p)
{
    for (; *p; p++)
        if (p[0] == '/' && p[1] == '.' && p[2] && p[2] != '/' && !(p[2] == '.' && (!p[3] || p[3] == '/')))
            return 1;
    return 0;
}

static int ui_path_hidden(const char *path)
{
    char full[PATH_MAX + 1];

    if (!path || strstr(path, "://"))
        return 0;
    if (path[0] == '.' && path[1] && path[1] != '/' && path[1] != '.')
        return 1;
    return ui_dot_part(path) || (realpath(path, full) && ui_dot_part(full));
}

/* Deleted: the file is not there but its folder is. A missing folder may be an unplugged drive, so the entry stays. */
static int ui_path_gone(const char *path)
{
    char dir[PATH_MAX + 1], *slash;
    struct stat st;

    if (!path || path[0] != '/' || !stat(path, &st) || errno != ENOENT)
        return 0;
    av_strlcpy(dir, path, sizeof(dir));
    slash = strrchr(dir, '/');
    slash[slash == dir] = 0;
    return !stat(dir, &st);
}

static void ui_recent_write(void);
static void ui_recent_prune(void)
{
    int i, n = 0;

    for (i = 0; i < ui_recent_n; i++) {
        if (ui_path_hidden(ui_recent[i]) || ui_path_gone(ui_recent[i]))
            av_freep(&ui_recent[i]);
        else
            ui_recent[n++] = ui_recent[i];
    }
    for (i = n; i < ui_recent_n; i++)
        ui_recent[i] = NULL;
    if (n != ui_recent_n) {
        ui_recent_n = n;
        ui_recent_write();
    }
}

/* v103s: the files played last, newest first, in ~/.config/ffplay-custom/recent_files.txt */
""")

# the helpers need the list, so they go after its declaration
a = s.index("static void ui_recent_write(void);\nstatic void ui_recent_prune(void)")
b = s.index("/* v103s: the files played last", a)
prune = s[a:b]
s = s[:a] + s[b:]
patch("prune after the list is declared", "static void ui_recent_file(char *out, size_t size)\n{",
      prune + "static void ui_recent_file(char *out, size_t size)\n{")

patch("prune when recents are read", "    fclose(f);\n    return ui_recent_n;\n}",
      "    fclose(f);\n    ui_recent_prune();                  /* v103z8 */\n    return ui_recent_n;\n}")
patch("hidden files stay out of recents",
      "        name = full;\n    ui_recent_count();\n",
      "        name = full;\n    ui_recent_count();\n    ui_recent_prune();                  /* v103z8 */\n    if (ui_path_hidden(name))\n        return;\n")

patch("no resume place for hidden files",
      "    int i = ui_res_find(path);\n\n    if (i >= 0) {                               /* it is in the list",
      "    int i = ui_res_find(path);\n\n    if (ui_path_hidden(path))                   /* v103z8: nothing is kept about a hidden file */\n        pos = 0.0;\n    if (i >= 0) {                               /* it is in the list")

a = s.index("static void ui_res_load(void)\n{")
b = s.index("/* Write the whole list (it is small) */", a)
old = s[a:b]
new = old.replace("        ui_res_path_v[ui_res_n] = av_strdup(tab + 1);",
                  "        if (ui_path_hidden(tab + 1) || ui_path_gone(tab + 1)) {     /* v103z8 */\n"
                  "            dropped = 1;\n            continue;\n        }\n"
                  "        ui_res_path_v[ui_res_n] = av_strdup(tab + 1);")
new = new.replace("    FILE *f;\n", "    FILE *f;\n    int dropped = 0;\n", 1)
new = new.replace("    fclose(f);\n}", "    fclose(f);\n    if (dropped)\n        ui_res_write();\n}")
patch("old resume places are cleaned up", old, "static void ui_res_write(void);\n" + new)

F.write_text(s)
print("Done: v103z8")
