#!/usr/bin/env python3
"""v114: lyrics card picks and previews the first result at once, smooth tick and x, High-res switch on the artwork card.
Run from ~/build/ffmpeg-6.1.1. Also updates tools/ffplay-fetch in the repo (~/projects/ffplay-custom, or $FFPLAY_REPO).
Writes only if every edit matches once; safe to run again."""
import os, sys
from pathlib import Path

C = Path("fftools/ffplay.c")
F = Path(os.environ.get("FFPLAY_REPO", "~/projects/ffplay-custom")).expanduser() / "tools/ffplay-fetch"
files, failed, done = {}, [], 0


def edit(path, old, new, label):
    global done
    if path not in files:
        files[path] = path.read_text(encoding="utf-8", errors="surrogateescape")
    text = files[path]
    if new in text:
        print("already there:", label)
    elif text.count(old) == 1:
        files[path] = text.replace(old, new)
        done += 1
        print("ok:", label)
    else:
        failed.append(f"{label} ({text.count(old)} matches)")


for p in (C, F):
    if not p.is_file():
        sys.exit(f"{p} not found. Run from ~/build/ffmpeg-6.1.1 (set FFPLAY_REPO if the repo is elsewhere).")

# ------------------------------------------------ lyrics card: the first result is chosen at once
edit(C, r'''static int ui_lc_n, ui_lc_sel = -1;
''', r'''static int ui_lc_n, ui_lc_sel = -1;
static int ui_lc_picked;                        /* v114: a choice was tapped (the first one is only shown) */
''', "picked flag")

edit(C, r'''    ui_lc_sel = -1;
    ui_lc_grow = 0.0;
''', r'''    ui_lc_sel = -1;
    ui_lc_picked = 0;
    ui_lc_grow = 0.0;
''', "reset on open")

edit(C, r'''        ui_lc_until = av_gettime_relative() + UI_LC_SECS * 1000000LL;
        ui_wake();
''', r'''        ui_lc_until = av_gettime_relative() + UI_LC_SECS * 1000000LL;
        ui_lc_sel = 0;                          /* v114: show the best match straight away */
        ui_lc_reload();
''', "preview first result")

edit(C, r'''    ui_lc_grow += ((ui_lc_sel >= 0 ? 1.0 : 0.0) - ui_lc_grow) * 0.25;''',
        r'''    ui_lc_grow += ((ui_lc_picked && ui_lc_sel >= 0 ? 1.0 : 0.0) - ui_lc_grow) * 0.25;''', "tick only after a tap")

# smooth x and tick: both come from the icon set
start = "    if (g < 0.5) {\n        ui_icon(UI_IC_X, ui_lc_btn.x + 8,"
end = "    if (ui_lc_on == 2 && ui_lc_sel < 0) {       /* the time left */"
files.setdefault(C, C.read_text(encoding="utf-8", errors="surrogateescape"))
new_glyph = r'''    /* v114: smooth icons, one fading into the other */
    if (g < 0.5)
        ui_icon(UI_IC_X, ui_lc_btn.x + 6, ui_lc_btn.y + 15, 18, 245, 245, 245, (int)(255 * (1.0 - 2 * g)));
    else
        ui_icon(UI_IC_CHECK, ui_lc_btn.x + 6, ui_lc_btn.y + 15, 18, 245, 245, 245, (int)(255 * (2 * g - 1.0)));

'''
t = files[C]
if new_glyph in t:
    print("already there: smooth glyphs")
elif t.count(start) == 1 and t.count(end) == 1:
    files[C] = t[:t.index(start)] + new_glyph + t[t.index(end):]
    done += 1
    print("ok: smooth glyphs")
else:
    failed.append("smooth glyphs")

# the old hand-drawn stroke is no longer used
t = files[C]
a, b = "static void ui_lc_stroke(double x0,", "static void ui_lc_draw(void)\n{"
if t.count(a) == 1:
    files[C] = t[:t.index(a)] + t[t.index(b, t.index(a)):]
    done += 1
    print("ok: old stroke removed")
else:
    print("already there: old stroke removed")

edit(C, r'''    if (ui_lc_on == 2 && ui_lc_sel < 0) {       /* the time left */''',
        r'''    if (ui_lc_on == 2 && !ui_lc_picked) {       /* the time left */''', "countdown line")
edit(C, r'''        } else if (ui_lc_on == 2 && ui_lc_sel < 0 && now >= ui_lc_until) {''',
        r'''        } else if (ui_lc_on == 2 && !ui_lc_picked && now >= ui_lc_until) {''', "countdown end")
edit(C, r'''            if (ui_lc_on == 2 && ui_lc_sel >= 0) {
                ui_lc_save''', r'''            if (ui_lc_on == 2 && ui_lc_picked && ui_lc_sel >= 0) {
                ui_lc_save''', "button saves after a tap")
edit(C, r'''                    ui_lc_sel = i;
                    ui_lc_reload();''', r'''                    ui_lc_sel = i;
                    ui_lc_picked = 1;
                    ui_lc_reload();''', "tap picks")

edit(C, r'''       UI_IC_HEART, UI_IC_HEART_ON,             /* v110zw: favourite: outline and solid */
''', r'''       UI_IC_HEART, UI_IC_HEART_ON,             /* v110zw: favourite: outline and solid */
       UI_IC_CHECK,                             /* v114 */
''', "tick icon id")
edit(C, r'''    case UI_IC_X:
        ic_seg(7, 7, 17, 17);''', r'''    case UI_IC_CHECK:                           /* v114 */
        ic_seg(5, 12.5f, 10, 17.5f);
        ic_seg(10, 17.5f, 19, 7);
        break;
    case UI_IC_X:
        ic_seg(7, 7, 17, 17);''', "tick icon shape")

# ------------------------------------------------ artwork card: High-res
edit(C, r'''char src[16]; int match; } ui_md_e[UI_MD_N];''',
        r'''char src[16]; int match;
                char hi[1024]; int hi_got, hi_on, hi_w, hi_h; } ui_md_e[UI_MD_N];  /* v114: hi_got 1 fetched, -1 nothing bigger */''', "match fields")
edit(C, r'''static SDL_Rect ui_md_art, ui_md_col; ''', r'''static SDL_Rect ui_md_hib;                      /* v114: the High-res button */
static int ui_md_hiing, ui_md_hi_i;             /* v114: the helper is getting a bigger picture, for this match */
static SDL_Rect ui_md_art, ui_md_col; ''', "button state")
edit(C, r'''    close(ui_md_fd);
    ui_md_pid = 0;
}

static void ui_md_close(void)''', r'''    close(ui_md_fd);
    ui_md_pid = 0;
    ui_md_hiing = 0;
}

static void ui_md_close(void)''', "stop clears")
edit(C, r'''    snprintf(in + n, sizeof(in) - n, "art_file\t%s\n", ui_md_e[ui_md_i].art);''',
        r'''    snprintf(in + n, sizeof(in) - n, "art_file\t%s\n", ui_md_e[ui_md_i].hi_on ? ui_md_e[ui_md_i].hi : ui_md_e[ui_md_i].art);''', "apply uses it")

edit(C, r'''static void ui_md_open(VideoState *is)
{''', r'''/* v114: on or off; the first time on, the bigger picture is fetched */
static void ui_md_hires(void)
{
    const char *argv[] = { "ffplay-fetch", "hires", ui_md_e[ui_md_i].art, "--plain", NULL };

    if (ui_md_pid || !ui_md_i || !*ui_md_e[ui_md_i].art || ui_md_e[ui_md_i].hi_got < 0)
        return;
    if (ui_md_e[ui_md_i].hi_got) {
        ui_md_e[ui_md_i].hi_on = !ui_md_e[ui_md_i].hi_on;
        return;
    }
    ui_md_saving = 0;
    ui_md_hiing = 1;
    ui_md_hi_i = ui_md_i;
    ui_md_msg[0] = 0;
    ui_md_run(argv, NULL);
    if (!ui_md_pid)
        ui_md_hiing = 0;
}

static void ui_md_hires_read(void)
{
    char *line, *next, *v;
    int ok = 0, bigger = 0, i = ui_md_hi_i;

    ui_md_hiing = 0;
    for (line = ui_md_out; line && *line; line = next) {
        next = strchr(line, '\n');
        if (next)
            *next++ = 0;
        v = strchr(line, '\t');
        if (!v)
            continue;
        *v++ = 0;
        if (!strcmp(line, "ok"))
            ok = atoi(v);
        else if (!strcmp(line, "bigger"))
            bigger = atoi(v);
        else if (!strcmp(line, "art_file"))
            av_strlcpy(ui_md_e[i].hi, v, sizeof(ui_md_e[i].hi));
        else if (!strcmp(line, "width"))
            ui_md_e[i].hi_w = atoi(v);
        else if (!strcmp(line, "height"))
            ui_md_e[i].hi_h = atoi(v);
    }
    if (!ok) {
        av_strlcpy(ui_md_msg, "Couldn't get the bigger picture", sizeof(ui_md_msg));
    } else if (bigger && *ui_md_e[i].hi) {
        ui_md_e[i].hi_got = ui_md_e[i].hi_on = 1;
    } else {
        ui_md_e[i].hi_got = -1;
        av_strlcpy(ui_md_msg, "There is nothing bigger", sizeof(ui_md_msg));
    }
}

static void ui_md_open(VideoState *is)
{''', "fetch and read")

edit(C, r'''    if (!ui_md_saving)
        ui_md_read();
''', r'''    if (ui_md_hiing)
        ui_md_hires_read();
    else if (!ui_md_saving)
        ui_md_read();
''', "route the answer")

edit(C, r'''    ui_fit_text(s, fpx - 2, w - 2 * pad);
    ui_label(x + (w - ui_text_width(s, fpx - 2)) / 2, pic.y + art + (int)(16 * z), s, fpx - 2, 225, 225, 225, 210);
''', r'''    /* v114: High-res, at the right of the caption */
    ui_md_hib = (SDL_Rect){ 0, 0, 0, 0 };
    k = 0;                                      /* the room the button takes */
    if (ui_md_i && *ui_md_e[ui_md_i].art) {
        int got = ui_md_e[ui_md_i].hi_got, busy = ui_md_hiing && ui_md_hi_i == ui_md_i;
        const char *lbl = busy ? "Getting..." : got < 0 ? "No bigger" : "High-res";

        k = ui_text_width("Getting...", fpx) + 24;
        ui_md_hib = (SDL_Rect){ x + w - pad - k, pic.y + art + (int)(16 * z) - fpx * 9 / 10, k, fpx * 18 / 10 };
        ui_md_pill(&ui_md_hib, lbl, ui_md_e[ui_md_i].hi_on, got < 0);
        k += 8;
        if (ui_md_e[ui_md_i].hi_on)
            av_strlcatf(s, sizeof(s), "  \xc2\xb7  %d x %d", ui_md_e[ui_md_i].hi_w, ui_md_e[ui_md_i].hi_h);
    }
    ui_fit_text(s, fpx - 2, w - 2 * pad - k);
    ui_label(x + pad + (w - 2 * pad - k - ui_text_width(s, fpx - 2)) / 2, pic.y + art + (int)(16 * z), s, fpx - 2, 225, 225, 225, 210);
''', "draw the button")

edit(C, r'''            } else if (ui_md_n > 1 && ui_pf_in(&ui_md_strip, x, y)) {     /* v111e: take hold of the strip */''',
        r'''            } else if (ui_pf_in(&ui_md_hib, x, y)) {             /* v114 */
                ui_md_hires();
            } else if (ui_md_n > 1 && ui_pf_in(&ui_md_strip, x, y)) {     /* v111e: take hold of the strip */''', "click")

# ------------------------------------------------ the helper: smaller previews, "hires" on request
edit(F, '''def search(path, artist, title):
''', '''def image_size(data):
    """(width, height) of a PNG or JPEG, (0, 0) if unknown."""
    if image_type(data) == "image/png":
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    i = 2
    while i + 9 < len(data) and data[i] == 0xFF:
        mark = data[i + 1]
        if mark == 0xFF:  # padding
            i += 1
            continue
        if 0xC0 <= mark <= 0xCF and mark not in (0xC4, 0xC8, 0xCC):
            return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
        i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
    return 0, 0


def hires(small):
    """The big version of a found cover; its address was noted beside the small one."""
    url = Path(str(small) + ".url").read_text()
    data = get(url)
    if not image_type(data):
        raise RuntimeError("not a picture")
    w, h = image_size(data)
    if max(w, h) <= max(image_size(small.read_bytes())):
        return {"bigger": 0}
    big = small.with_name(f"{small.stem}-hi.{image_type(data)[6:]}")
    big.write_bytes(data)
    return {"bigger": 1, "art_file": str(big), "width": w, "height": h}


def search(path, artist, title):
''', "hires command")
edit(F, '''            data = get(c["art_url"]) if c["art_url"] else b""
''', '''            small = c["art_url"].replace("1200x1200bb", "600x600bb").replace("/front-1200", "/front-500")
            data = get(small) if small else b""
''', "smaller preview")
edit(F, '''                p.write_bytes(data)
                c["art_file"] = str(p)
''', '''                p.write_bytes(data)
                Path(str(p) + ".url").write_text(c["art_url"])
                c["art_file"] = str(p)
''', "note the big address")
edit(F, '''"lyrics-list", "search", "apply"))''', '''"lyrics-list", "search", "hires", "apply"))''', "command list")
edit(F, '''        elif args.command == "search":
''', '''        elif args.command == "hires":
            out = hires(path)
        elif args.command == "search":
''', "run it")
edit(F, '''    elif args.plain:
        print_plain(out)
''', '''    elif args.plain and args.command == "hires":
        for name, value in out.items():
            print(f"{name}\\t{int(value) if name == 'ok' else one_line(value)}")
    elif args.plain:
        print_plain(out)
''', "plain answer")

if failed:
    print("FAILED, nothing written:", *failed, sep="\n  ")
    sys.exit(1)
for path, text in files.items():
    path.write_text(text, encoding="utf-8", errors="surrogateescape")
print(f"{done} edits written")
