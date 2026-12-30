#!/usr/bin/env python3
# v110zw: a favourite (heart) button on the music screen, between repeat and queue, and a longer seek line.
# Run in ~/build/ffmpeg-6.1.1 on the v110zv source. All edits go in together, or none do.
import sys

PATH = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
if "v110zw" in src:
    print("v110zw is already in the source, nothing changed")
    sys.exit(0)
done, failed = 0, 0


def edit(name, old, new, count=1):
    """Replace old with new, only if old is found exactly `count` times."""
    global src, done, failed
    found = src.count(old)
    if found != count:
        print("FAILED: %s (found %d times, wanted %d)" % (name, found, count))
        failed += 1
        return
    src = src.replace(old, new)
    done += 1


# ---- the two heart icons ----
edit("icon names",
"""       UI_IC_REW10, UI_IC_FWD10,                /* v110ze */
       UI_IC_N };""",
"""       UI_IC_REW10, UI_IC_FWD10,                /* v110ze */
       UI_IC_HEART, UI_IC_HEART_ON,             /* v110zw: favourite: outline and solid */
       UI_IC_N };""")

edit("icon drawing",
"""    case UI_IC_T_PREV:                          /* v101x: previous: a bar and a triangle pointing left */
""",
"""    case UI_IC_HEART:                           /* v110zw: four curves; the solid one is then filled line by line */
    case UI_IC_HEART_ON:
        ic_bez(12, 19.5f, 7, 16, 3, 13, 3, 9.2f);
        ic_bez(3, 9.2f, 3, 4.2f, 9.8f, 3.4f, 12, 7.6f);
        ic_bez(12, 7.6f, 14.2f, 3.4f, 21, 4.2f, 21, 9.2f);
        ic_bez(21, 9.2f, 21, 13, 17, 16, 12, 19.5f);
        if (id == UI_IC_HEART_ON) {
            int n = ui_is_n, i, hits;           /* n = the strokes of the outline */
            float y, x[2 * 4], t;

            for (y = 6.0f; y < 19.0f; y += 0.7f) {       /* 56 + 22 strokes: just inside UI_IC_MAXS */
                hits = 0;
                for (i = 0; i < n && hits < 8; i++) {   /* where this row crosses the outline */
                    UiStroke *s = &ui_is[i];

                    if ((s->b <= y) != (s->d <= y))
                        x[hits++] = s->a + (y - s->b) * (s->c - s->a) / (s->d - s->b);
                }
                for (i = 1; i < hits; i++)              /* left to right */
                    for (int j = i; j > 0 && x[j - 1] > x[j]; j--) {
                        t = x[j]; x[j] = x[j - 1]; x[j - 1] = t;
                    }
                for (i = 0; i + 1 < hits; i += 2)       /* inside: first to second, third to fourth */
                    ic_seg(x[i], y, x[i + 1], y);
            }
        }
        break;
    case UI_IC_T_PREV:                          /* v101x: previous: a bar and a triangle pointing left */
""")

# ---- the list of favourites ----
edit("favourites list",
"""/* v99: the music screen: cover and seek wave on the left, title and controls on the right */
static SDL_Rect ui_ms_sk, ui_ms_bt[7], ui_ms_vl;     /* previous, play, next, speaker, queue, shuffle, repeat; volume line */""",
"""/* v110zw: favourite songs, one full path per line in ~/.config/ffplay-custom/favorites.txt */
static char **ui_fav;
static int ui_fav_n, ui_fav_loaded;

static void ui_fav_file(char *out, size_t size)
{
    const char *home = getenv("HOME");

    snprintf(out, size, "%s/.config/ffplay-custom/favorites.txt", home ? home : "/tmp");
}

static void ui_fav_push(const char *path)
{
    char **list = av_realloc_array(ui_fav, ui_fav_n + 1, sizeof(*list));

    if (!list)
        return;
    ui_fav = list;
    if ((ui_fav[ui_fav_n] = av_strdup(path)))
        ui_fav_n++;
}

static void ui_fav_load(void)                   /* reads the file again from the start */
{
    char name[PATH_MAX + 64], line[PATH_MAX + 2];
    FILE *f;

    while (ui_fav_n)
        av_free(ui_fav[--ui_fav_n]);
    ui_fav_loaded = 1;
    ui_fav_file(name, sizeof(name));
    if (!(f = fopen(name, "r")))
        return;
    while (fgets(line, sizeof(line), f)) {
        line[strcspn(line, "\\r\\n")] = 0;
        if (line[0])
            ui_fav_push(line);
    }
    fclose(f);
}

/* the full path of what a tab plays, worked out once per song (each tab has its own: grid tiles draw them all) */
static const char *ui_fav_key(const char *path)
{
    static char last[UI_TAB_MAX][PATH_MAX + 1], full[UI_TAB_MAX][PATH_MAX + 1];
    int slot = (int)(cur_tab - ui_tabs);

    if (strcmp(path, last[slot])) {
        av_strlcpy(last[slot], path, sizeof(last[slot]));
        full[slot][0] = 0;
        ui_probe(path, NULL, NULL, full[slot]);     /* never waits long on a dead drive */
        if (!full[slot][0])                         /* a web address stays as it is */
            av_strlcpy(full[slot], path, sizeof(full[slot]));
    }
    return full[slot];
}

static int ui_fav_find(const char *key)         /* its place in the list, or -1 */
{
    int i;

    if (!ui_fav_loaded)
        ui_fav_load();
    for (i = 0; i < ui_fav_n; i++)
        if (!strcmp(ui_fav[i], key))
            return i;
    return -1;
}

static void ui_fav_toggle(const char *path)
{
    const char *key = ui_fav_key(path);
    char name[PATH_MAX + 64], tmp[PATH_MAX + 80], *slash;
    FILE *f;
    int i, at, ok;

    if (strchr(key, '\\n') || !strcmp(key, "-") || !strncmp(key, "pipe:", 5))
        return;
    ui_fav_load();                              /* another window may have changed it */
    at = ui_fav_find(key);
    if (at < 0) {
        ui_fav_push(key);
    } else {
        av_free(ui_fav[at]);
        memmove(ui_fav + at, ui_fav + at + 1, (--ui_fav_n - at) * sizeof(*ui_fav));
    }
    ui_fav_file(name, sizeof(name));
    av_strlcpy(tmp, name, sizeof(tmp));
    if ((slash = strrchr(tmp, '/'))) {          /* a first run may not have the folder yet */
        *slash = 0;
        mkdir(tmp, 0755);
    }
    snprintf(tmp, sizeof(tmp), "%s.tmp", name); /* written beside, then swapped in: never half a list */
    if (!(f = fopen(tmp, "w"))) {
        ui_fav_loaded = 0;                      /* not saved: show what is really on disk */
        return;
    }
    for (i = 0; i < ui_fav_n; i++)
        fprintf(f, "%s\\n", ui_fav[i]);
    ok = !ferror(f);
    ok &= !fclose(f);
    if (!ok || rename(tmp, name)) {
        remove(tmp);
        ui_fav_loaded = 0;
    }
}

/* v99: the music screen: cover and seek wave on the left, title and controls on the right */
static SDL_Rect ui_ms_sk, ui_ms_bt[8], ui_ms_vl;     /* previous, play, next, speaker, queue, shuffle, repeat, favourite; volume line */""")

# ---- the longer seek line ----
edit("seek line length",
"""        int sw = FFMAX(side * 68 / 100, 64);
        SDL_Rect line""",
"""        int sw = FFMAX(side * 88 / 100, 64);           /* v110zw: was 68, to make room for the heart */
        SDL_Rect line""")

# ---- where the buttons go ----
edit("row comment",
"""    {   /* v101r: everything inside the seek line's width: speaker at its left end, queue at its right end, shuffle /
           previous / play / next evenly between. The short volume bar unfolds to the right over the shuffle button. */""",
"""    {   /* v101r, v110zw: everything inside the seek line's width: speaker at its left end, queue at its right end, play
           in the middle. Left of it: shuffle, previous. Right of it: next, repeat, favourite. The wider space beside the
           speaker is where the short volume bar unfolds. */""")

edit("row variables",
"""        int cgap, bw_hit, prev_x, next_x, shuf_x, rep_x, queue_x, isz, tsz, psz;   /* v101s: sharp shuffle, repeat; v101x: transport */""",
"""        int bw_hit, prev_x, next_x, shuf_x, rep_x, fav_x, queue_x, isz, tsz, psz;   /* v101s: sharp shuffle, repeat; v101x: transport */""")

old_fit_start = """        {
            /* v110f: a button is shown only if"""
old_fit_end = """        vl_x = spk + (int)(14 * k);                     /* the bar's left edge (with its 8 px margin): it never moves */"""
a, b = src.find(old_fit_start), src.find(old_fit_end)
old_fit = src[a:b + len(old_fit_end)] if 0 <= a < b else "<not found>"
edit("button places", old_fit,
"""        {
            /* v110f, v110zw: g1 = from play to previous and next, g2 = between the small buttons. Both are equal when
               there is room. Tried on the seek line, then on the whole card, then with smaller icons; after that
               shuffle and repeat go (few = 1), then everything but previous, play and next (few = 2). */
            int air = 6, half, pass, g1 = 0, g2 = 0, need_p = 0, need_s = 0;

            for (pass = 0; pass < 3; pass++) {
                if (pass) {
                    lx0 = card.x + 6;
                    lx1 = card.x + card.w - 6;
                }
                if (pass == 2) {
                    isz = FFMAX(isz * 4 / 5, 14);
                    tsz = FFMAX(tsz * 4 / 5, 14);
                    psz = FFMAX(psz * 4 / 5, 14);
                    air = 4;
                }
                mid_x = lx0 + (lx1 - lx0) / 2;
                queue_x = lx1 - (int)(10 * k);          /* its right edge sits on the row's end */
                half = queue_x - mid_x;
                need_p = (psz + tsz) / 2 + air;         /* play to previous or next */
                need_s = (tsz + isz) / 2 + air;         /* between the others */
                g1 = FFMAX(half / 4, need_p);
                g2 = (half - g1) / 3;                   /* next, repeat, favourite, queue */
                if (g2 >= need_s)
                    break;
            }
            few = g2 >= need_s ? 0 : 1;
            if (few) {                                  /* next, favourite, queue */
                half = queue_x - mid_x;
                g1 = FFMAX(half / 3, need_p);
                g2 = (half - g1) / 2;
                if (g2 < need_s) {
                    few = 2;
                    g1 = need_p;
                }
            }
            prev_x = mid_x - g1;
            next_x = mid_x + g1;
            shuf_x = prev_x - g2;
            rep_x = next_x + g2;
            fav_x = few ? next_x + g2 : rep_x + g2;
            bw_hit = FFMIN3(few == 2 ? g1 : g2, 40, tsz + 8);
        }
        spk = lx0 + (int)(12 * k);                      /* the speaker's centre */
        vl_x = spk + (int)(14 * k);                     /* the bar's left edge (with its 8 px margin): it never moves */""")

edit("favourite hit box",
"""        ui_ms_bt[6] = (SDL_Rect){ rep_x - bw_hit / 2, by - 22, bw_hit, 44 };
""",
"""        ui_ms_bt[6] = (SDL_Rect){ rep_x - bw_hit / 2, by - 22, bw_hit, 44 };
        ui_ms_bt[7] = (SDL_Rect){ fav_x - isz / 2 - 4, by - 22, isz + 8, 44 };     /* v110zw */
""")

edit("hidden buttons",
"""            ui_ms_bt[3].w = ui_ms_bt[4].w = 0;
""",
"""            ui_ms_bt[3].w = ui_ms_bt[4].w = ui_ms_bt[7].w = 0;
""")

edit("draw the heart",
"""        /* v101x: previous, play / pause and next, with the smooth icons (white, as before) */
""",
"""        if (few < 2) {                                  /* v110zw: favourite: a solid heart in the bar colour when on */
            int hot = ui_hov_x >= 0 && ui_ms_in(&ui_ms_bt[7], ui_hov_x, ui_hov_y);

            if (ui_fav_find(ui_fav_key(path)) >= 0)
                ui_icon(UI_IC_HEART_ON, fav_x - isz / 2, by, isz, av_clip(cfg_bar_r + 60, 0, 255),
                        av_clip(cfg_bar_g + 60, 0, 255), av_clip(cfg_bar_b + 60, 0, 255), 255);
            else
                ui_icon(UI_IC_HEART, fav_x - isz / 2, by, isz, 235, 235, 235, hot ? 220 : 150);
        }

        /* v101x: previous, play / pause and next, with the smooth icons (white, as before) */
""")

# ---- clicks ----
edit("click loop",
"""    for (i = 0; i < 7; i++)
        if (ui_ms_in(&ui_ms_bt[i], x, y))
            break;
    if (i == 7) {""",
"""    for (i = 0; i < 8; i++)
        if (ui_ms_in(&ui_ms_bt[i], x, y))
            break;
    if (i == 8) {""")

edit("click favourite",
"""    } else if (i == 4) {                             /* the queue: the same as Tab */""",
"""    } else if (i == 7) {                             /* v110zw: favourite on or off */
        if (q_pos >= 0 && q_pos < q_count)
            ui_fav_toggle(q_items[q_pos]);
    } else if (i == 4) {                             /* the queue: the same as Tab */""")

# ---- the grid tiles keep their own copy of the buttons ----
edit("tile store", "SDL_Rect pic, bt[7], sk, wv, vl, cov; double u; } ui_tg_mv",
                   "SDL_Rect pic, bt[8], sk, wv, vl, cov; double u; } ui_tg_mv")
edit("tile draw", "    SDL_Rect vp, clip, sk, bt[7], wv, cov, vl;\n",
                  "    SDL_Rect vp, clip, sk, bt[8], wv, cov, vl;\n")
edit("tile send", "SDL_Rect sk = ui_ms_sk, wv = ui_ms_wv, vl = ui_ms_vl, cov = ui_ms_cov, bt[7];",
                  "SDL_Rect sk = ui_ms_sk, wv = ui_ms_wv, vl = ui_ms_vl, cov = ui_ms_cov, bt[8];")

if failed:
    print("FAILED: %d edit(s) did not match; the file was not changed" % failed)
    sys.exit(1)
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("v110zw: %d edits applied to %s" % (done, PATH))
