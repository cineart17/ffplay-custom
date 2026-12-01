#!/usr/bin/env python3
"""patch_queue_v80.py - video lengths in the same text as the titles, and a tighter search.

  * The player kept at most 8 text sizes. v79's lengths asked for more, so they were drawn with the built-in pixel font,
    at full brightness. There is room for 32 sizes now, and a length has the size and the strength of the title under it.
  * The search: every word typed has to be found, in one of these ways (best first):
      - as it is (one or two letters: only at the start of a word)
      - across a space or a dash: burnaboy finds Burna Boy (4 letters or more)
      - with letters left out of one word: wzkd finds Wizkid (4 letters or more, up to 3 left out)
      - with a typo: one wrong, missing, extra or swapped letter from 4 letters, two from 8; the first letter has to be right
    Apostrophes do not matter: dont finds Don't. Letters scattered over the whole name no longer count.

Usage (from ~/build/ffmpeg-6.1.1):   python3 ~/build/patch_queue_v80.py [path/to/ffplay.c]
Needs v79 applied first. Nothing is written unless every edit matches exactly once. A second run changes nothing.
"""
import os
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
if not os.path.exists(path):
    path = os.path.expanduser("~/build/ffmpeg-6.1.1/fftools/ffplay.c")
if not os.path.exists(path):
    sys.exit("v80: FAILED: cannot find ffplay.c (run this from ~/build/ffmpeg-6.1.1). Nothing was written.")
src = open(path, encoding="utf-8").read()
applied = 0


def edit(old, new, what):
    """Replace exactly one occurrence of old, or stop with nothing written."""
    global src, applied
    n = src.count(old)
    if n != 1:
        sys.exit("v80: FAILED at '%s' (anchor found %d times). Nothing was written." % (what, n))
    src = src.replace(old, new)
    applied += 1


if "v80: the search" in src:
    print("v80: already applied, nothing changed.")
    sys.exit(0)
if "ui_tv_len_draw" not in src:
    sys.exit("v80: FAILED: v79 is not applied here (apply patch_queue_v79.py first). Nothing was written.")

# ---------------------------------------------------------------- the lengths
edit("#define UI_FONTS_MAX 8\n",
     "#define UI_FONTS_MAX 32     /* v80: was 8; a size past the limit was drawn with the pixel font */\n",
     "font sizes")
edit("    int px = sm ? (cfg_tv_size >= 4 ? 13 : 12) : (cfg_tv_size >= 4 ? 17 : 15), t, x, cy;\n",
     "    int px = ui_tv_lpx(sm), t, x, cy;          /* v80: the size of the title under the tile */\n",
     "length size")
edit("""    ui_label(x + 1, cy + 1, txt, px, 0, 0, 0, al * 200 / 255);
    ui_label(x - 1, cy + 1, txt, px, 0, 0, 0, al * 90 / 255);
""", """    ui_label(x + 1, cy + 1, txt, px, 0, 0, 0, al * 170 / 255);          /* v80: one soft shadow */
""", "length shadow")
edit("            ui_tv_len_draw(is, path, play, &tile, la, sm);\n",
     "            ui_tv_len_draw(is, path, play, &tile, (int)(la * (sel_c ? 1.0 : 0.78 + 0.22 * lf)) * 70 / 100, sm);    /* v80: as strong as the title */\n",
     "length strength")

# ---------------------------------------------------------------- the search
start = "/* How well a title fits what was typed. 0 = it does not."
end = "static void ui_tv_sec_free(UiTvSec *sec)\n{"
if src.count(start) != 1 or src.count(end) != 1 or src.index(start) >= src.index(end):
    sys.exit("v80: FAILED at 'search match'. Nothing was written.")
src = src[:src.index(start)] + r"""/* v80: the length in bytes of an apostrophe at s (' or the curly ones), or 0 */
static int ui_tv_apos(const char *s)
{
    const unsigned char *u = (const unsigned char *)s;

    if (u[0] == '\'')
        return 1;
    return u[0] == 0xE2 && u[1] == 0x80 && (u[2] == 0x98 || u[2] == 0x99) ? 3 : 0;
}

/* v80: how many letters have to be changed, added, left out or swapped with their neighbour to turn a (m) into b (n).
   Both are 33 bytes at most. */
static int ui_tv_edits(const char *a, int m, const char *b, int n)
{
    int d[34][34], i, j;

    for (i = 0; i <= m; i++)
        d[i][0] = i;
    for (j = 0; j <= n; j++)
        d[0][j] = j;
    for (i = 1; i <= m; i++)
        for (j = 1; j <= n; j++) {
            int v = d[i - 1][j - 1] + (a[i - 1] != b[j - 1]);

            v = FFMIN3(v, d[i - 1][j] + 1, d[i][j - 1] + 1);
            if (i > 1 && j > 1 && a[i - 1] == b[j - 2] && a[i - 2] == b[j - 1])
                v = FFMIN(v, d[i - 2][j - 2] + 1);
            d[i][j] = v;
        }
    return d[m][n];
}

/* v80: the search. How well a title fits what was typed. 0 = it does not. hl[] gets 1 for every byte of the title that
   matches. Every word typed has to be found: as it is, across a space, with letters left out of a word, or with a typo. */
static int ui_tv_match(const char *name, const char *query, unsigned char *hl)
{
    char f[UI_TV_HL];                           /* the title: small letters, no apostrophes, a space for every other sign */
    int at[UI_TV_HL];                           /* where each of these bytes is in the title */
    int len = (int)strlen(name), n = 0, score = 0, words = 0, i;
    const char *q = query;

    if (len > UI_TV_HL - 1)
        len = UI_TV_HL - 1;
    for (i = 0; i < len; i++) {
        int ap = ui_tv_apos(name + i);

        if (ap) {
            i += ap - 1;
            continue;
        }
        f[n] = ui_tv_word_c((unsigned char)name[i]) ? (char)ui_tv_lc((unsigned char)name[i]) : ' ';
        at[n++] = i;
    }
    memset(hl, 0, UI_TV_HL);
    while (*q) {
        char w[96];
        int hit[96];                            /* the places in f that matched this word */
        int m = 0, nh = 0, ws = 0, best = -1, bests = -1, p, e, k, c;

        while (*q && (ui_tv_apos(q) || !ui_tv_word_c((unsigned char)*q)))
            q += FFMAX(ui_tv_apos(q), 1);
        while (*q && m < (int)sizeof(w) - 1) {
            int ap = ui_tv_apos(q);

            if (ap) {
                q += ap;
                continue;
            }
            if (!ui_tv_word_c((unsigned char)*q))
                break;
            w[m++] = (char)ui_tv_lc((unsigned char)*q++);
        }
        if (!m)
            break;
        words++;
        for (p = 0; p + m <= n; p++) {          /* 1: the word as it is: the best place for it */
            int first = p == 0 || f[p - 1] == ' ', s;

            if (memcmp(f + p, w, m) || (m <= 2 && !first))
                continue;
            s = 10 + (p == 0 ? 6 : 0) + (first ? 5 : 0);
            if (s > bests) {
                bests = s;
                best = p;
            }
        }
        if (best >= 0) {
            for (k = 0; k < m; k++)
                hit[nh++] = best + k;
            ws = m * 12 + bests * 3;
        }
        for (p = 0; !nh && m >= 4 && p < n; p++) {      /* 2: across spaces and dashes */
            if (f[p] != w[0] || (p > 0 && f[p - 1] != ' '))
                continue;
            for (e = p, k = 0, c = 0; e < n && k < m; e++) {
                if (f[e] == ' ')
                    continue;
                if (f[e] != w[k])
                    break;
                hit[c++] = e;
                k++;
            }
            if (k == m) {
                nh = c;
                ws = m * 10 + 20;
            }
        }
        for (p = 0; !nh && m >= 4 && p < n; p = e + 1) {       /* 3: letters left out of one word */
            for (e = p; e < n && f[e] != ' '; e++)
                ;
            if (e - p <= m || e - p > m + 3 || f[p] != w[0])
                continue;
            for (i = p, k = 0, c = 0; i < e && k < m; i++)
                if (f[i] == w[k]) {
                    hit[c++] = i;
                    k++;
                }
            if (k == m) {
                nh = c;
                ws = m * 7;
            }
        }
        if (!nh && m >= 4 && m <= 31) {         /* 4: a typo */
            int allow = m >= 8 ? 2 : 1, bd = allow + 1, bp = 0, bl = 0;

            for (p = 0; p < n; p = e + 1) {
                int wl, l, lo, hi;

                for (e = p; e < n && f[e] != ' '; e++)
                    ;
                wl = e - p;
                if (wl < 3 || f[p] != w[0])
                    continue;
                lo = m >= 5 ? m - 1 : wl;       /* from 5 letters the start of a longer word counts too (still typing it) */
                hi = m >= 5 ? m + 1 : wl;
                lo = FFMIN(lo, wl);
                hi = FFMIN(hi, wl);
                for (l = lo; l <= hi; l++) {
                    int d;

                    if (l < m - allow || l > m + allow)
                        continue;
                    d = ui_tv_edits(w, m, f + p, l);
                    if (d < bd) {
                        bd = d;
                        bp = p;
                        bl = l;
                    }
                }
            }
            if (bd <= allow) {
                for (k = 0; k < bl; k++)
                    hit[nh++] = bp + k;
                ws = FFMAX(m * 6 - bd * 8, 1);
            }
        }
        if (!nh)
            return 0;                           /* every word typed has to be there */
        for (k = 0; k < nh; k++)
            hl[at[hit[k]]] = 1;
        score += ws;
    }
    if (!words)
        return 0;
    score -= len / 10;
    return score > 0 ? score : 1;
}

""" + src[src.index(end):]
applied += 1

open(path, "w", encoding="utf-8").write(src)
print("v80: %d edits applied to %s" % (applied, path))
