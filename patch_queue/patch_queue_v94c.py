#!/usr/bin/env python3
"""patch_queue_v94c.py - ffplay-custom v94c, on top of v94b (apply v94b first).

  1. Preferences > General > "Ask before resuming": Ask (the card with Resume and an x) or Resume at once (no card, like v94).
  2. Preferences > General > "Resume files longer than": Any length, 5 min, 10 min (as before), 20 min, 30 min, 1 hour.
  3. The resume card takes Enter (Resume) and Esc (the x) while it is up.

Run it in ~/build/ffmpeg-6.1.1 (it changes fftools/ffplay.c). A second run changes nothing.
"""
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(path, encoding="utf-8").read()
fails = 0

if "cfg_tab_resume" not in src:
    print("FAILED: this is not v94b yet (no cfg_tab_resume). Apply patch_queue_v94b.py first.")
    sys.exit(1)


def edit(name, old, new):
    global src, fails
    if new in src:
        print("already there:", name)
        return
    n = src.count(old)
    if n != 1:
        print("FAILED: %s (found %d times)" % (name, n))
        fails += 1
        return
    src = src.replace(old, new)
    print("ok:", name)


# ---------------------------------------------------------------------------------------------------------------- settings
edit("cfg: ask and length",
     "static int     cfg_resume = 1;",
     "static int     cfg_resume_ask = 1;          /* v94c: 1 = a file left part-way asks (the resume card), 0 = it goes on from there at once */\n"
     "static int     cfg_resume_min = 10;         /* v94c: minutes: shorter files are not remembered (0 = every file) */\n"
     "static int     cfg_resume = 1;")

edit("settings: ask and length",
     "    { \"crossfade\", ST_INT, &cfg_crossfade, 0, 0, 10, 0,",
     "    { \"resume_ask\", ST_BOOL, &cfg_resume_ask, 1, 0, 1, 0,\n"
     "      \"1 = a file that was left part-way asks first (a card with Resume and an x that waits 5 seconds), 0 = it goes on from there at once, without asking\",\n"
     "      \"Ask before resuming\", SC_GENERAL, 18 },\n"
     "    { \"resume_min_minutes\", ST_INT, &cfg_resume_min, 10, 0, 600, 0,\n"
     "      \"The shortest file, in minutes, that is remembered where it was left: shorter files always start from the beginning (0 = every file)\",\n"
     "      \"Resume files longer than\", SC_GENERAL, 19 },\n"
     "    { \"crossfade\", ST_INT, &cfg_crossfade, 0, 0, 10, 0,")

edit("settings text: Resume files",
     "\"1 = a file longer than 10 minutes remembers where it was left and offers to go on from there (a prompt that waits 5 seconds), 0 = nothing is remembered or offered.",
     "\"1 = a long file (see Resume files longer than) remembers where it was left and goes on from there (see Ask before resuming), 0 = nothing is remembered or offered.")

# ---------------------------------------------------------------------------------------------------------------- Preferences rows
edit("rows: count",
     "#define UI_PREF_ROWS 18 ",
     "#define UI_PREF_ROWS 20 ")

edit("rows: names",
     "\"Interface layout\", \"Home button\", \"Dropping a file\", \"Resume files\"\n};",
     "\"Interface layout\", \"Home button\", \"Dropping a file\", \"Resume files\", \"Ask before resuming\", \"Resume files longer than\"\n};")

edit("rows: search words",
     "\"resume continue where left off position remember video file film restart beginning\"         /* 17 Resume files (v94) */\n};",
     "\"resume continue where left off position remember video file film restart beginning\",        /* 17 Resume files (v94) */\n"
     "    \"resume ask prompt card question silently automatic at once continue where left off\",         /* 18 Ask before resuming (v94c) */\n"
     "    \"resume longer length minutes hour short song minimum remember file film audiobook\"           /* 19 Resume files longer than (v94c) */\n};")

edit("rows: icons",
     "UI_IC_BOOKMARK, UI_IC_OPEN, UI_IC_BOOKMARK };",
     "UI_IC_BOOKMARK, UI_IC_OPEN, UI_IC_BOOKMARK, UI_IC_BOOKMARK, UI_IC_VIDEO };")

edit("rows: the lengths",
     "static const double ui_seek_choices[] = {",
     "static const int ui_res_mins[6] = { 0, 5, 10, 20, 30, 60 };       /* v94c: Resume files longer than (minutes; 0 = any length) */\n"
     "static const double ui_seek_choices[] = {")

edit("rows: choices",
     "    default:                                    /* the switches: Off and On */",
     "    case 19:                                    /* v94c: Ask before resuming */\n"
     "        snprintf(store[0], 20, \"Ask\");\n"
     "        snprintf(store[1], 20, \"Resume at once\");\n"
     "        n = 2;\n"
     "        *sel = cfg_resume_ask ? 0 : 1;\n"
     "        break;\n"
     "    case 20:                                    /* v94c: Resume files longer than */\n"
     "        for (i = 0; i < 6; i++) {\n"
     "            if (!ui_res_mins[i])\n"
     "                snprintf(store[i], 20, \"Any length\");\n"
     "            else if (ui_res_mins[i] >= 60)\n"
     "                snprintf(store[i], 20, \"%d hour\", ui_res_mins[i] / 60);\n"
     "            else\n"
     "                snprintf(store[i], 20, \"%d min\", ui_res_mins[i]);\n"
     "            if (abs(ui_res_mins[i] - cfg_resume_min) < abs(ui_res_mins[b] - cfg_resume_min))\n"
     "                b = i;\n"
     "        }\n"
     "        n = 6;\n"
     "        *sel = b;\n"
     "        break;\n"
     "    default:                                    /* the switches: Off and On */")

edit("rows: choose",
     "    case 18: cfg_resume = idx != 0; break;      /* v94: Resume files */",
     "    case 18: cfg_resume = idx != 0; break;      /* v94: Resume files */\n"
     "    case 19: cfg_resume_ask = idx == 0; break;  /* v94c: Ask before resuming: Ask or Resume at once */\n"
     "    case 20: cfg_resume_min = ui_res_mins[av_clip(idx, 0, 5)]; break;   /* v94c: Resume files longer than */")

# ---------------------------------------------------------------------------------------------------------------- the resume code
edit("length of a remembered file",
     "    if (dur < UI_RES_MINLEN)",
     "    if (dur < cfg_resume_min * 60.0)")

edit("length comment",
     "#define UI_RES_MINLEN 600.0             /* seconds: shorter files always start from the beginning */",
     "/* v94c: files shorter than Preferences > Resume files longer than (10 minutes at first) always start from the beginning */")

edit("resume at once",
     "    if (i >= 0) {\n        is->ui_rp_pos = is->ui_rp_was = ui_res_pos_v[i];",
     "    if (i >= 0 && !cfg_resume_ask) {            /* v94c: Resume at once: it goes to the place without the card */\n"
     "        stream_seek(is, (int64_t)(ui_res_pos_v[i] * AV_TIME_BASE), 0, 0);\n"
     "    } else if (i >= 0) {\n        is->ui_rp_pos = is->ui_rp_was = ui_res_pos_v[i];")

# ---------------------------------------------------------------------------------------------------------------- Enter and Esc
edit("key: forward declaration",
     "static int  ui_rp_mouse(VideoState *is, SDL_Event *ev);",
     "static int  ui_rp_mouse(VideoState *is, SDL_Event *ev);\nstatic int  ui_rp_key(VideoState *is, SDL_Event *ev);")

edit("key: function",
     "/* A click: on the x it is declined, on the rest of the card the file goes to the place. Returns 1 if the click was used. */",
     "/* v94c: Enter goes to the place, Esc declines (the same as the x). Returns 1 if the key was used. */\n"
     "static int ui_rp_key(VideoState *is, SDL_Event *ev)\n"
     "{\n"
     "    SDL_Keycode k;\n"
     "\n"
     "    if (ev->type != SDL_KEYDOWN || ev->key.repeat || !ui_rp_on(is))\n"
     "        return 0;\n"
     "    k = ev->key.keysym.sym;\n"
     "    if (k == SDLK_RETURN || k == SDLK_KP_ENTER) {\n"
     "        stream_seek(is, (int64_t)(is->ui_rp_pos * AV_TIME_BASE), 0, 0);\n"
     "        ui_rp_done(is);\n"
     "        return 1;\n"
     "    }\n"
     "    if (k == SDLK_ESCAPE) {\n"
     "        ui_rp_done(is);\n"
     "        return 1;\n"
     "    }\n"
     "    return 0;\n"
     "}\n"
     "\n"
     "/* A click: on the x it is declined, on the rest of the card the file goes to the place. Returns 1 if the click was used. */")

edit("key: hook",
     "        case SDL_KEYDOWN:\n            if (ui_tv_key(cur_stream, &event)) {",
     "        case SDL_KEYDOWN:\n            if (ui_rp_key(cur_stream, &event))      /* v94c: the resume card takes Enter and Esc while it is up */\n                break;\n            if (ui_tv_key(cur_stream, &event)) {")

if fails:
    print("\n%d edit(s) FAILED: nothing was written." % fails)
    sys.exit(1)

open(path, "w", encoding="utf-8").write(src)
print("\nDone: %s patched (v94c)." % path)
