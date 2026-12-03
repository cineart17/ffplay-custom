#!/usr/bin/env python3
"""patch_queue_v86.py -- ffplay-custom v86, on top of v85.

The Tab struct. Everything that belongs to one playing thing moves into a struct Tab: its window, renderer and audio device, the
stream playing in it, its play queue, shuffle and repeat, the sleep timer, the crossfade and the volume kept from item to item.
There is still exactly one tab (ui_tabs[0]) and nothing on the screen changes.

How it is done, so that the playing code does not change:
  * the old globals are gone; each one is now a field of struct Tab, with the same name;
  * `window` is written cur_tab->window everywhere (SDL_Event has a member called window, so it cannot be a macro);
  * every other moved name stays as it is in the code, as a macro for cur_tab->name.

Usage:  python3 patch_queue_v86.py [path/to/ffplay.c]   (default: ~/build/ffmpeg-6.1.1/fftools/ffplay.c)
Every edit must match what is expected, or nothing is written. A second run changes nothing.
"""
import os
import re
import sys

path = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/build/ffmpeg-6.1.1/fftools/ffplay.c")
src = open(path, encoding="utf-8").read()
MARK = "v86: one tab"
if MARK in src:
    print("v86: already applied, nothing changed")
    sys.exit(0)


def fail(msg):
    print("FAILED: " + msg)
    sys.exit(1)


# ---- 1. the names that move into struct Tab, with how each is declared in the struct ----
# (name, declaration inside the struct, value in ui_tabs[0] if not zero)
FIELDS = [
    ("renderer",        "SDL_Renderer *renderer;",              None),
    ("renderer_info",   "SDL_RendererInfo renderer_info;",       None),
    ("audio_dev",       "SDL_AudioDeviceID audio_dev;",         None),
    ("q_items",         "char **q_items;",                      None),
    ("q_count",         "int q_count;",                         None),
    ("q_pos",           "int q_pos;",                           "-1"),
    ("q_step",          "int q_step;",                          "1"),
    ("ui_session_volume", "int ui_session_volume;",             "-1"),
    ("q_played",        "unsigned char *q_played;",             None),
    ("q_seq",           "int *q_seq;",                          None),
    ("q_seq_next",      "int q_seq_next;",                      None),
    ("q_shuffle",       "int q_shuffle;",                       None),
    ("q_forced",        "int q_forced;",                        "-1"),
    ("q_buried",        "char **q_buried;",                     None),
    ("q_buried_n",      "int q_buried_n;",                      None),
    ("q_cap",           "int q_cap;",                           None),
    ("q_sleep_item",    "char *q_sleep_item;",                  None),
    ("q_hold",          "int q_hold;",                          None),
    ("q_sleep_end",     "int64_t q_sleep_end;",                 None),
    ("ui_sleep_sel",    "int ui_sleep_sel;",                    None),
    ("ui_user_skip",    "int ui_user_skip;",                    None),
    ("q_repeat",        "int q_repeat;",                        None),
    ("q_user_ended",    "int q_user_ended;",                    None),
    ("ui_played_any",   "int ui_played_any;",                   None),
    ("xf_open_gain",    "float xf_open_gain;",                  "1.0f"),
    ("ui_sleep_gain",   "float ui_sleep_gain;",                 "1.0f"),
    ("xf_stream",       "VideoState *xf_stream;",               None),
    ("xf_name",         "char *xf_name;",                       None),
    ("xf_failed",       "char *xf_failed;",                     None),
]

# ---- 2. take the old declarations out (each must be found exactly once) ----
for name, _, _ in FIELDS:
    pat = re.compile(r"^static [\w ]+?[ *]+" + name + r"(?: *= *[^;\n]*)?;[^\n]*\n", re.M)
    found = pat.findall(src)
    if len(found) != 1:
        fail("the declaration of %s: expected 1 match, found %d" % (name, len(found)))

# ---- 3. window: every use except the declaration and the members (event.window) becomes cur_tab->window ----
def mask(text):
    """The text with comments and strings blanked out (same length), so that only code is searched."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith("/*", i):
            j = text.index("*/", i + 2) + 2
            out.append(re.sub(r"[^\n]", " ", text[i:j]))
            i = j
        elif text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
            out.append(" " * (j - i))
            i = j
        elif c in "\"'":
            j = i + 1
            while text[j] != c:
                j += 2 if text[j] == "\\" else 1
            out.append(c + " " * (j - i - 1) + c)
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


code = mask(src)
if len(code) != len(src):
    fail("internal: the mask changed the length")
DECL_WINDOW = "static SDL_Window *window;\n"
decl_at = src.find(DECL_WINDOW)
if decl_at < 0 or src.count(DECL_WINDOW) != 1:
    fail("the declaration of window was not found exactly once")
hits = [m.start() for m in re.finditer(r"(?<![\w.])(?<!->)window\b", code)]
hits = [h for h in hits if not (decl_at <= h < decl_at + len(DECL_WINDOW))]


def is_member_decl(h):
    """'unsigned long window;' inside the small X11 message structs: a member being declared, not the window"""
    ls = code.rfind("\n", 0, h) + 1
    return re.fullmatch(r"\s*unsigned long\s+window;\s*", code[ls:code.find("\n", h)]) is not None


members = [h for h in hits if is_member_decl(h)]
hits = [h for h in hits if not is_member_decl(h)]
if len(members) != 3 or len(hits) != 141:
    fail("window: expected 141 uses to rewrite and 3 X11 members to leave, found %d and %d (is this the v85 file?)"
         % (len(hits), len(members)))
for h in reversed(hits):
    src = src[:h] + "cur_tab->window" + src[h + len("window"):]

# ---- 4. the struct, the one tab and the macros, where the old window/renderer declarations were ----
for name, _, _ in FIELDS:
    pat = re.compile(r"^static [\w ]+?[ *]+" + name + r"(?: *= *[^;\n]*)?;[^\n]*\n", re.M)
    src, n = pat.subn("", src)
    if n != 1:
        fail("removing the declaration of %s" % name)
src = src.replace(DECL_WINDOW, "", 1)

struct_lines = []
for name, decl, _ in FIELDS:
    struct_lines.append("    " + decl)
inits = ["    .%s = %s" % (name, val) for name, _, val in FIELDS if val]
macros = "\n".join("#define %-18s (cur_tab->%s)" % (name, name) for name, _, _ in FIELDS)

TAB = r'''/* ----- v86: one tab -----
   Everything that belongs to one playing thing is in a struct Tab: its window and renderer, its audio device, the stream
   playing in it, its play queue (with shuffle and repeat), the sleep timer, the crossfade and the volume that goes from one item
   to the next. Today there is one tab, ui_tabs[0], and cur_tab points at it. The names the code uses are the names of the
   fields, so the playing code reads as it did: window is written cur_tab->window (SDL_Event has a member called window, which
   a macro would break), the others are macros for cur_tab->name. What is shared by every tab (colors, keys, folders, the bar
   layout, the settings table) stays a global. */
typedef struct Tab {
    SDL_Window *window;                 /* its window (the one window today; a tab in picture in picture gets its own) */
%s
    VideoState *is;                     /* the stream playing in this tab (NULL while it is on the idle screen) */
} Tab;

#define UI_TAB_MAX 16
static Tab ui_tabs[UI_TAB_MAX] = {
    [0] = {
%s
    }
};
static Tab *cur_tab = &ui_tabs[0];      /* the tab that is shown and gets the keys */
static av_unused int ui_ntabs = 1;                /* how many tabs are open (1 until the tab strip arrives) */

%s
''' % ("\n".join(struct_lines), ",\n".join("    " + i for i in inits), macros)

ANCHOR = "#define FF_QUIT_EVENT    (SDL_USEREVENT + 2)\n"
if src.count(ANCHOR) != 1:
    fail("the place for the Tab struct was not found exactly once")
src = src.replace(ANCHOR, ANCHOR + "\n" + TAB, 1)

# ---- 5. the playing stream is told to its tab ----
OLD = """            const void *me = is;

            event_loop(is);                     /* returns when this item is over */
"""
NEW = """            const void *me = is;

            cur_tab->is = is;                   /* v86: the tab knows its stream */
            event_loop(is);                     /* returns when this item is over */
            cur_tab->is = NULL;
"""
if src.count(OLD) != 1:
    fail("the event_loop call in main: expected 1 match, found %d" % src.count(OLD))
src = src.replace(OLD, NEW, 1)

# ---- 6. checks on the result ----
res = mask(src)
left = [m.start() for m in re.finditer(r"(?<![\w.])(?<!->)window\b", res)]
for h in left:
    line = res[res.rfind("\n", 0, h) + 1:res.find("\n", h)].strip()
    if line != "unsigned long window;" and not line.startswith("SDL_Window *window;"):
        fail("a bare 'window' is left in the code: " + line)
if len(left) != 4:
    fail("expected 4 declarations of window (the Tab field and 3 X11 members), found %d" % len(left))
for name, _, _ in FIELDS:
    if len(re.findall(r"^static [\w ]+?[ *]+" + name + r"\b", res, re.M)):
        fail("a declaration of %s is left" % name)

open(path, "w", encoding="utf-8").write(src)
print("ok: %d names moved into struct Tab, %d uses of window rewritten, %d X11 members left alone" % (len(FIELDS) + 1, len(hits), len(members)))
print("v86: applied (a second run changes nothing)")
