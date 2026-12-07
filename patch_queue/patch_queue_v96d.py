#!/usr/bin/env python3
# patch_queue_v96d.py - applies on top of v96c.
#   Dropping files: only audio, video and picture files (and folders) are taken. A document, a script or any other file is
#   skipped, with a short message at the bottom of the window. A file with an extension we do not know is asked directly
#   (it is taken only if it holds an audio or video stream; text read as ANSI art does not count).
# Usage: run inside ~/build/ffmpeg-6.1.1  ->  python3 ../patch_queue_v96d.py   (optional: path of ffplay.c)
# Every edit must match exactly once. If any edit fails nothing is written. A second run prints "Already applied".
import sys

PATH = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
edits = []


def edit(name, old, new):
    edits.append((name, old, new))


edit("what a dropped path is",
     "static int ui_drop_slot = -1;           /* the tab the files of this drop go to (-1 = not known yet) */\n",
     "/* v96d: what a dropped path is: 0 = nothing the player can open (a document, a script...), 1 = an audio, video or picture file\n"
     "   (or a URL), 2 = a folder (its media files are taken). The extension decides; a file with an extension we do not know is asked\n"
     "   directly: it counts if it holds an audio or video stream. (Picture files are video streams to FFmpeg.) */\n"
     "static int ui_drop_kind(const char *path)\n"
     "{\n"
     "    static const char *exts[] = {\n"
     "        \".mp4\", \".mkv\", \".webm\", \".avi\", \".mov\", \".m4v\", \".wmv\", \".flv\", \".mpg\", \".mpeg\", \".ts\", \".m2ts\", \".3gp\", \".ogv\",   /* video */\n"
     "        \".mp3\", \".flac\", \".wav\", \".m4a\", \".opus\", \".ogg\", \".oga\", \".aac\", \".wma\", \".aiff\", \".aif\", \".ape\", \".mka\",        /* audio */\n"
     "        \".jpg\", \".jpeg\", \".png\", \".webp\", \".bmp\", \".gif\", \".tif\", \".tiff\", NULL };                                           /* pictures */\n"
     "    struct stat st;\n"
     "    const char *dot;\n"
     "    AVFormatContext *ic = NULL;\n"
     "    unsigned k;\n"
     "    int i, ok = 0;\n"
     "\n"
     "    if (strstr(path, \"://\"))\n"
     "        return 1;\n"
     "    if (stat(path, &st) != 0)\n"
     "        return 0;\n"
     "    if (S_ISDIR(st.st_mode))\n"
     "        return 2;\n"
     "    if (!S_ISREG(st.st_mode))\n"
     "        return 0;\n"
     "    dot = strrchr(path, '.');\n"
     "    if (dot && !strchr(dot, '/'))\n"
     "        for (i = 0; exts[i]; i++)\n"
     "            if (!av_strcasecmp(dot, exts[i]))\n"
     "                return 1;\n"
     "    if (avformat_open_input(&ic, path, NULL, NULL) == 0) {      /* an unknown extension (.mts, .vob, none): ask the file itself */\n"
     "        if (avformat_find_stream_info(ic, NULL) >= 0)\n"
     "            for (k = 0; k < ic->nb_streams; k++) {\n"
     "                enum AVCodecID id = ic->streams[k]->codecpar->codec_id;\n"
     "\n"
     "                if (id == AV_CODEC_ID_ANSI || id == AV_CODEC_ID_BINTEXT || id == AV_CODEC_ID_XBIN || id == AV_CODEC_ID_IDF)\n"
     "                    continue;                   /* (FFmpeg reads any plain text file as ANSI art: that is no video) */\n"
     "                if (ic->streams[k]->codecpar->codec_type == AVMEDIA_TYPE_VIDEO ||\n"
     "                    ic->streams[k]->codecpar->codec_type == AVMEDIA_TYPE_AUDIO)\n"
     "                    ok = 1;\n"
     "            }\n"
     "        avformat_close_input(&ic);\n"
     "    }\n"
     "    return ok;\n"
     "}\n"
     "\n"
     "static int ui_drop_slot = -1;           /* the tab the files of this drop go to (-1 = not known yet) */\n"
     "static int ui_drop_bad = 0;             /* v96d: how many files of this drop were skipped (they are no media) */\n")

edit("kind variable",
     "    int gx, gy, wx, wy, w = 0, ti = 0, tk, seq0, n0, i, play = 0;\n",
     "    int gx, gy, wx, wy, w = 0, ti = 0, tk, seq0, n0, i, play = 0, kind;\n")

edit("a new drop forgets the skipped count",
     "        ui_drop_slot = -1;                      /* a new drop starts, or this one is over */\n"
     "        ui_drop_n = 0;\n",
     "        ui_drop_slot = -1;                      /* a new drop starts, or this one is over */\n"
     "        ui_drop_n = 0;\n"
     "        ui_drop_bad = 0;\n")

edit("skip what is no media",
     "    path = ev->drop.file;\n"
     "    if (!path)\n"
     "        return;\n"
     "    if (ui_drop_slot < 0) {",
     "    path = ev->drop.file;\n"
     "    if (!path)\n"
     "        return;\n"
     "    kind = ui_drop_kind(path);\n"
     "    if (!kind) {                                /* v96d: a document, a script...: the player cannot open it, so it is not queued */\n"
     "        ui_drop_bad++;\n"
     "        if (ui_drop_bad == 1)\n"
     "            ui_apl_say(\"That file is not audio, video or a picture\");\n"
     "        else\n"
     "            ui_apl_say(\"%d files skipped: they are not audio, video or pictures\", ui_drop_bad);\n"
     "        SDL_free(path);\n"
     "        return;\n"
     "    }\n"
     "    if (ui_drop_slot < 0) {")

edit("a folder without media says so",
     "        ui_drop_n++;\n"
     "    }\n"
     "    cur_tab = keep;\n",
     "        ui_drop_n++;\n"
     "    } else if (kind == 2) {\n"
     "        ui_apl_say(\"No audio or video in that folder\");        /* v96d */\n"
     "    }\n"
     "    cur_tab = keep;\n")

if all(new in src for _, _, new in edits):
    print("Already applied")
    sys.exit(0)

out = src
bad = 0
for name, old, new in edits:
    n = out.count(old)
    if n == 1:
        out = out.replace(old, new)
        print("ok      %s" % name)
    elif n == 0 and new in out:
        print("ok      %s (already there)" % name)
    else:
        print("FAILED  %s (found %d times)" % (name, n))
        bad += 1
if bad:
    print("%d edit(s) FAILED: nothing was written" % bad)
    sys.exit(1)
open(PATH, "w", encoding="utf-8").write(out)
print("Done: %d edits" % len(edits))
