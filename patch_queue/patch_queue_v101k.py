#!/usr/bin/env python3
# v101k: fixes v101j so it compiles. The click/drag seek code moves out of ui_mouse into
# ui_qw_mouse (defined after the things it uses); the extra declaration and unused variables go.
# Run from ~/build/ffmpeg-6.1.1, on top of the file that v101j already patched.
import re
import sys

P = "fftools/ffplay.c"
s = open(P, encoding="utf-8", errors="surrogateescape").read()
if "ui_qw_mouse" in s:
    sys.exit("Already applied")
if "ui_vwave" not in s:
    sys.exit("FAILED: v101j is not in this file, nothing written")

def patch(label, old, new):
    global s
    if s.count(old) != 1:
        sys.exit("FAILED (%s): found %d times, nothing written" % (label, s.count(old)))
    s = s.replace(old, new)
    print("ok:", label)

# 1. ui_mouse only calls the new function (the whole old block goes)
start = "    if (ev->type == SDL_MOUSEBUTTONUP && ui_qw_drag) {"
tail = "            is->force_refresh = 1;\n            return 1;\n        }\n    }\n"
if s.count(start) != 1 or s.find(tail, s.find(start)) < 0:
    sys.exit("FAILED (ui_mouse block): anchors not found, nothing written")
a = s.index(start)
b = s.index(tail, a) + len(tail)
s = s[:a] + "    if (ui_qw_mouse(is, ev))\n        return 1;\n" + s[b:]
print("ok: ui_mouse calls ui_qw_mouse")

# 2. declare the new function early, next to ui_ms_mouse
patch("declare ui_qw_mouse",
"static int ui_ms_mouse(VideoState *is, SDL_Event *ev);\n",
"static int ui_ms_mouse(VideoState *is, SDL_Event *ev);\nstatic int ui_qw_mouse(VideoState *is, SDL_Event *ev);\n")

# 3. ui_wave_get is already defined earlier, so drop the extra declaration
patch("drop the extra ui_wave_get declaration",
"static int ui_wave_get(const char *path, float *out);\nstatic SDL_Rect ui_qw_r;",
"static SDL_Rect ui_qw_r;")

# 4. the click and drag code, now after ui_vwave (everything it uses is declared by then)
patch("ui_qw_mouse: click and drag on the queue waveform to seek",
"        ui_rr_fill(&t, bw / 2);\n    }\n}\n",
'''        ui_rr_fill(&t, bw / 2);
    }
}

/* v101k: click and drag on the queue view's waveform to seek; returns 1 when the event was used */
static int ui_qw_mouse(VideoState *is, SDL_Event *ev)
{
    int down;

    if (ev->type == SDL_MOUSEBUTTONUP && ui_qw_drag) {
        ui_qw_drag = 0;
        return 1;
    }
    down = ev->type == SDL_MOUSEBUTTONDOWN && ev->button.button == SDL_BUTTON_LEFT &&
           ui_qw_r.w > 0 && !ui_ms_on && ui_flow_on(is) && !ui_tv_on(is) &&
           !ui_menu_open && !ui_prefs_open && !ui_q_open && !ui_info_open && !ui_ctx_open &&
           ev->button.x >= ui_qw_r.x && ev->button.x < ui_qw_r.x + ui_qw_r.w &&
           ev->button.y >= ui_qw_r.y - 4 && ev->button.y < ui_qw_r.y + ui_qw_r.h + 4;

    if (down || (ev->type == SDL_MOUSEMOTION && ui_qw_drag)) {
        if (down)
            ui_qw_drag = 1;
        if (is->ic && is->ic->duration > 0) {
            int mx = down ? ev->button.x : ev->motion.x;
            int64_t start = is->ic->start_time != AV_NOPTS_VALUE ? is->ic->start_time : 0;

            ui_ms_seek_f = av_clipd((mx - ui_qw_r.x) / (double)ui_qw_r.w, 0, 0.995);
            ui_ms_seek_t = av_gettime_relative();
            stream_seek(is, start + (int64_t)(ui_ms_seek_f * is->ic->duration), 0, 0);
        }
        is->force_refresh = 1;
        return 1;
    }
    return 0;
}
''')

# 5. unused variable t in ui_flow_draw
patch("ui_flow_draw: drop the unused t",
"double dt, B, d, ad, sc, off, s, t = now / 1000000.0, pitch, amp;",
"double dt, B, d, ad, sc, off, s, pitch, amp;")

# 6. unused "have" in ui_flow_draw: remove it only if its one assignment is a plain ui_wave_get line
decl = "int al, md, have, b0, b1, q, mid, chh, nal;"
if s.count(decl) != 1:
    print("left alone: have (declaration not found once)")
else:
    d0 = s.index(decl)
    d1 = s.find("\n}\n", d0)                      # the end of that function
    body = s[d0:d1]
    body2, n = re.subn(r"\n[ \t]*have = ui_wave_get\([^;\n]*\);", "", body)
    if n == 1 and "have" not in body2.replace(decl, ""):
        s = s[:d0] + body2.replace(decl, "int al, md, b0, b1, q, mid, chh, nal;") + s[d1:]
        print("ok: ui_flow_draw: drop the unused have")
    else:
        print("left alone: have (its assignment was not a plain one-line ui_wave_get; tell Claude)")

open(P, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("Done: v101k")
