#!/usr/bin/env python3
# patch_queue_v102.py - on top of v101zb.
#   1. Shuffle no longer changes what plays: only the items still to play after the playing one are reordered; the
#      playing item, the played items, a clicked "play next" item and a next item already open for the crossfade
#      keep their places. A new item added while Shuffle is on respects the same places.
#   2. The queue panel shows a note (song) or a screen (video) icon before each item.
# Run in ~/build:  python3 patch_queue_v102.py     (a second run changes nothing)
import os, sys

SRC = os.path.expanduser("~/build/ffmpeg-6.1.1/fftools/ffplay.c")
text = open(SRC, encoding="utf-8").read()
failed = 0

def edit(label, old, new):
    """Replace old by new once. Already applied: skipped. Anything else: FAILED."""
    global text, failed
    n = text.count(old)
    if text.count(new) == 1:
        print("already  ", label)
    elif n == 1:
        text = text.replace(old, new)
        print("ok       ", label)
    else:
        print("FAILED   ", label, "(found %d times)" % n)
        failed += 1

edit('queue_add: a new item never takes the place of a played, clicked or crossfading item',
r'''static void queue_add(const char *path)
{
    unsigned char tmp_played;
    int tmp_seq, lo, j;
    char *name, *tmp_item;

    if (!queue_reserve(q_count + 1))
        return;
    name = av_strdup(path);
    if (!name)
        return;
    q_items[q_count] = name;
    q_played[q_count] = 0;
    q_seq[q_count] = q_seq_next++;
    q_count++;
    queue_probe_add(name);

    if (q_shuffle && q_count > 1) {     /* shuffle is on: the new item lands among the ones still to play */
        queue_seed();
        lo = FFMAX(q_pos + 1, 0);
        j = lo + rand() % (q_count - lo);
        tmp_item = q_items[j];
        tmp_played = q_played[j];
        tmp_seq = q_seq[j];
        q_items[j] = q_items[q_count - 1];
        q_played[j] = q_played[q_count - 1];
        q_seq[j] = q_seq[q_count - 1];
        q_items[q_count - 1] = tmp_item;
        q_played[q_count - 1] = tmp_played;
        q_seq[q_count - 1] = tmp_seq;
    }
}
''',
r'''static void queue_add(const char *path)
{
    int tmp_seq, lo, j, tries;
    char *name, *tmp_item;

    if (!queue_reserve(q_count + 1))
        return;
    name = av_strdup(path);
    if (!name)
        return;
    q_items[q_count] = name;
    q_played[q_count] = 0;
    q_seq[q_count] = q_seq_next++;
    q_count++;
    queue_probe_add(name);

    if (q_shuffle && q_count > 1) {     /* shuffle is on: the new item lands among the ones still to play */
        queue_seed();
        lo = FFMAX(q_pos + 1, 0);
        for (tries = 0; tries < 8; tries++) {
            j = lo + rand() % (q_count - lo);
            if (j == q_count - 1)
                break;                  /* it stays at the end */
            if (q_played[j] || j == q_forced || (j == q_pos + 1 && xf_stream))
                continue;               /* v102: not in the place of an item that played, was clicked, or is open for the crossfade */
            tmp_item = q_items[j];
            tmp_seq = q_seq[j];
            q_items[j] = q_items[q_count - 1];
            q_seq[j] = q_seq[q_count - 1];
            q_items[q_count - 1] = tmp_item;
            q_seq[q_count - 1] = tmp_seq;
            break;
        }
    }
}''')

edit('queue_reorder: shuffle only fills the slots of the items still to play',
r'''/* Put the items that have not played yet in a new order: shuffle = at random (always different
   from the order before), otherwise the order they were added in (the original order).
   Items before the playing one stay where they are. Items that already played are kept out of the
   reordered part: they sit just above the playing item, so they do not come back. */
static void queue_reorder(int shuffle)
{
    char **items = NULL;
    unsigned char *flags = NULL;
    int *seqs = NULL;
    struct QPair *pairs = NULL, *orig = NULL, t;
    int pos = (q_pos >= 0 && q_pos < q_count) ? q_pos : -1;
    int i, j, n = 0, m = 0, new_pos = -1, tries;

    if (q_count < 2)
        return;
    items = av_malloc_array(q_count, sizeof(*items));
    flags = av_malloc(q_count);
    seqs = av_malloc_array(q_count, sizeof(*seqs));
    pairs = av_malloc_array(q_count, sizeof(*pairs));
    if (!items || !flags || !seqs || !pairs)
        goto end;

    for (i = 0; i < pos; i++) {                 /* before the playing item: unchanged */
        items[n] = q_items[i];
        flags[n] = q_played[i];
        seqs[n++] = q_seq[i];
    }
    for (i = pos + 1; i < q_count; i++) {       /* after it, but already played */
        if (!q_played[i])
            continue;
        items[n] = q_items[i];
        flags[n] = 1;
        seqs[n++] = q_seq[i];
    }
    if (pos >= 0) {                             /* the playing item */
        new_pos = n;
        items[n] = q_items[pos];
        flags[n] = q_played[pos];
        seqs[n++] = q_seq[pos];
    }
    for (i = pos + 1; i < q_count; i++) {       /* the rest: still to play */
        if (q_played[i])
            continue;
        pairs[m].item = q_items[i];
        pairs[m].seq = q_seq[i];
        m++;
    }

    if (shuffle && m >= 3) {
        queue_seed();
        orig = av_malloc_array(m, sizeof(*orig));
        if (orig)
            memcpy(orig, pairs, m * sizeof(*pairs));
        for (tries = 0; tries < 8; tries++) {   /* shuffle until the order really is different */
            for (i = m - 1; i > 0; i--) {
                j = rand() % (i + 1);
                t = pairs[i];
                pairs[i] = pairs[j];
                pairs[j] = t;
            }
            if (!orig || memcmp(orig, pairs, m * sizeof(*pairs)))
                break;
        }
    } else if (shuffle && m == 2) {
        t = pairs[0];                           /* two items: swap them */
        pairs[0] = pairs[1];
        pairs[1] = t;
    } else if (!shuffle && m > 1) {
        qsort(pairs, m, sizeof(*pairs), queue_pair_cmp);
    }
    for (i = 0; i < m; i++) {
        items[n] = pairs[i].item;
        flags[n] = 0;
        seqs[n++] = pairs[i].seq;
    }

    memcpy(q_items, items, n * sizeof(*items));
    memcpy(q_played, flags, n);
    memcpy(q_seq, seqs, n * sizeof(*seqs));
    if (new_pos >= 0)
        q_pos = new_pos;
    q_forced = -1;
end:
    av_free(items);
    av_free(flags);
    av_free(seqs);
    av_free(pairs);
    av_free(orig);
}''',
r'''/* Put the items that have not played yet in a new order: shuffle = at random (always different
   from the order before), otherwise the order they were added in (the original order).
   v102: only the slots of the items still to play AFTER the playing one are filled again. Every other slot stays
   exactly where it is, so the playing item never changes its place or its number, the items that already played
   (before or after it) do not move, the item the user clicked to play next (q_forced) keeps its slot, and the next
   item stays put while it is already open for the crossfade (changing it would stop that crossfade and start another one,
   which is heard as the song changing the moment Shuffle is pressed). Nothing here ends or starts a stream. */
static void queue_reorder(int shuffle)
{
    int *slot = NULL;                           /* the queue places that may change */
    struct QPair *pairs = NULL, *orig = NULL, t;
    int i, j, m = 0, first, tries;

    if (q_count < 2)
        return;
    first = (q_pos >= 0 && q_pos < q_count) ? q_pos + 1 : 0;
    slot = av_malloc_array(q_count, sizeof(*slot));
    pairs = av_malloc_array(q_count, sizeof(*pairs));
    if (!slot || !pairs)
        goto end;

    for (i = first; i < q_count; i++) {
        if (q_played[i])
            continue;                           /* it played already: it stays where it is */
        if (i == q_forced)
            continue;                           /* the user clicked it to play next: it keeps its place */
        if (i == q_pos + 1 && xf_stream)
            continue;                           /* already open for the crossfade: it stays the next one */
        slot[m] = i;
        pairs[m].item = q_items[i];
        pairs[m].seq = q_seq[i];
        m++;
    }
    if (m < 2)
        goto end;                               /* nothing to put in a different order */

    if (shuffle && m >= 3) {
        queue_seed();
        orig = av_malloc_array(m, sizeof(*orig));
        if (orig)
            memcpy(orig, pairs, m * sizeof(*pairs));
        for (tries = 0; tries < 8; tries++) {   /* shuffle until the order really is different */
            for (i = m - 1; i > 0; i--) {
                j = rand() % (i + 1);
                t = pairs[i];
                pairs[i] = pairs[j];
                pairs[j] = t;
            }
            if (!orig || memcmp(orig, pairs, m * sizeof(*pairs)))
                break;
        }
    } else if (shuffle && m == 2) {
        t = pairs[0];                           /* two items: swap them */
        pairs[0] = pairs[1];
        pairs[1] = t;
    } else if (!shuffle) {
        qsort(pairs, m, sizeof(*pairs), queue_pair_cmp);
    }
    for (i = 0; i < m; i++) {                   /* back into the same slots (their played flag is 0 already) */
        q_items[slot[i]] = pairs[i].item;
        q_seq[slot[i]] = pairs[i].seq;
    }
end:
    av_free(slot);
    av_free(pairs);
    av_free(orig);
}''')

edit('queue panel: declare the song check, room for the icon',
r'''static void ui_q_draw(int ww, int wh)
{''',
r'''/* v102: a small icon before each item: a note for a song, a screen for a video (by the ending of the file) */
#define UI_Q_ICON 26                    /* room the icon takes before the name */
static int ui_tv_path_is_audio(const char *path);

static void ui_q_draw(int ww, int wh)
{''')

edit('queue panel: a note or a screen before each item',
r'''        ui_fit_text(name, 18, max_w - (marker ? 28 : 0));
        if (item == q_pos || item == ui_q_drag)
            ui_label(p.x + 20 + (int)((1.0 - ui_fade) * 12), cy, name, 18, av_clip(cfg_bar_r + 40, 0, 255),
                     av_clip(cfg_bar_g + 40, 0, 255), av_clip(cfg_bar_b + 40, 0, 255), 255);
        else
            ui_label(p.x + 20 + (int)((1.0 - ui_fade) * 12), cy, name, 18, 240, 240, 240, lit ? 255 : 205);''',
r'''        ui_fit_text(name, 18, max_w - UI_Q_ICON - (marker ? 28 : 0));
        if (item == q_pos || item == ui_q_drag) {
            ui_icon(ui_tv_path_is_audio(q_items[item]) ? UI_IC_MUSIC : UI_IC_VIDEO, p.x + 20 + (int)((1.0 - ui_fade) * 12), cy, 16,
                    av_clip(cfg_bar_r + 40, 0, 255), av_clip(cfg_bar_g + 40, 0, 255), av_clip(cfg_bar_b + 40, 0, 255), 255);
            ui_label(p.x + 20 + UI_Q_ICON + (int)((1.0 - ui_fade) * 12), cy, name, 18, av_clip(cfg_bar_r + 40, 0, 255),
                     av_clip(cfg_bar_g + 40, 0, 255), av_clip(cfg_bar_b + 40, 0, 255), 255);
        } else {
            ui_icon(ui_tv_path_is_audio(q_items[item]) ? UI_IC_MUSIC : UI_IC_VIDEO, p.x + 20 + (int)((1.0 - ui_fade) * 12), cy, 16,
                    240, 240, 240, lit ? 230 : 150);
            ui_label(p.x + 20 + UI_Q_ICON + (int)((1.0 - ui_fade) * 12), cy, name, 18, 240, 240, 240, lit ? 255 : 205);
        }''')


if failed:
    print("FAILED: %d edit(s) did not apply, ffplay.c was not changed" % failed)
    sys.exit(1)
open(SRC, "w", encoding="utf-8").write(text)
print("v102 done")
