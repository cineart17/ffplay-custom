#!/usr/bin/env python3
# v110b7: the file picker belongs to the tab it was opened in.
# Run inside ~/build/ffmpeg-6.1.1, after v110b6. Running it twice changes nothing.
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
done = skipped = failed = 0

def edit(name, old, new):
    """Replace one exact piece of text. 'new' already there means it was applied before."""
    global src, done, skipped, failed
    if new in src:
        skipped += 1
    elif src.count(old) == 1:
        src = src.replace(old, new)
        done += 1
    else:
        failed += 1
        print("FAILED:", name, "(found %d times)" % src.count(old))

edit("park and unpark",
"""static int ui_tcm_pos;                          /* v96b: (the tab menu is further down) the tab it is open for, -1 = closed */
""",
"""/* ----- v110b7: each tab has its own picker. Leaving a tab sets its picker aside, coming back puts it up again.
   The lists are moved, not read again, so the ticks and search results stay. ----- */
typedef struct {
    int on, mode, all, hidden, search_on, touched, cur, sel_seq, scanning;
    double sc, ssc;
    char dir[PATH_MAX], pl[PL_NAME], filter[128];
    UiPkEnt *e, *x;                             /* this folder, and the search results from other folders */
    int n, cap, nx, xcap;
    char *hist[UI_PK_HIST];                     /* back and forward */
    int hn, hi;
} UiPkPark;
static UiPkPark ui_pk_parked[UI_TAB_MAX];

static void ui_pk_park_drop(int slot)           /* forget what a tab had set aside */
{
    UiPkPark *p = &ui_pk_parked[slot];
    int i;

    ui_pk_free_ents(p->e, p->n);
    ui_pk_free_ents(p->x, p->nx);
    free(p->e);
    free(p->x);
    for (i = 0; i < p->hn; i++)
        free(p->hist[i]);
    memset(p, 0, sizeof(*p));
}

static void ui_pk_park(int slot)                /* the tab in this slot is being left */
{
    UiPkPark *p = &ui_pk_parked[slot];

    ui_pk_park_drop(slot);
    if (!ui_pk_open)
        return;
    p->on = 1;
    p->mode = ui_pk_mode;
    p->all = ui_pk_all;
    p->hidden = ui_pk_hidden;
    p->search_on = ui_pk_search_on;
    p->touched = ui_pk_touched;
    p->cur = ui_pk_cur;
    p->sel_seq = ui_pk_sel_seq;
    p->scanning = ui_pk_scan_on;
    p->sc = ui_pk_sc;
    p->ssc = ui_pk_ssc;
    snprintf(p->dir, sizeof(p->dir), "%s", ui_pk_dir);
    snprintf(p->pl, sizeof(p->pl), "%s", ui_pk_pl);
    snprintf(p->filter, sizeof(p->filter), "%s", ui_pk_filter);
    p->e = ui_pk_e;                             /* moved: ui_pk_close() below then has nothing to free */
    p->n = ui_pk_n;
    p->cap = ui_pk_cap;
    p->x = ui_pk_x;
    p->nx = ui_pk_nx;
    p->xcap = ui_pk_xcap;
    ui_pk_e = ui_pk_x = NULL;
    ui_pk_n = ui_pk_cap = ui_pk_nx = ui_pk_xcap = ui_pk_nrw = 0;
    memcpy(p->hist, ui_pk_hist, sizeof(p->hist));
    p->hn = ui_pk_hn;
    p->hi = ui_pk_hi;
    ui_pk_hn = 0;
    ui_pk_hi = -1;
    ui_pk_close(NULL);
}

static void ui_pk_unpark(int slot)              /* the tab in this slot is shown again */
{
    UiPkPark *p = &ui_pk_parked[slot];

    if (!p->on)
        return;
    snprintf(ui_pk_last, sizeof(ui_pk_last), "%s", p->dir);
    ui_pk_start(p->mode);
    if (!ui_pk_open) {
        ui_pk_park_drop(slot);
        return;
    }
    ui_pk_nrw = 0;
    ui_pk_free_ents(ui_pk_e, ui_pk_n);          /* the fresh list gives way to the one set aside */
    ui_pk_free_ents(ui_pk_x, ui_pk_nx);
    free(ui_pk_e);
    free(ui_pk_x);
    ui_pk_e = p->e;
    ui_pk_n = p->n;
    ui_pk_cap = p->cap;
    ui_pk_x = p->x;
    ui_pk_nx = p->nx;
    ui_pk_xcap = p->xcap;
    ui_pk_hist_clear();
    memcpy(ui_pk_hist, p->hist, sizeof(p->hist));
    ui_pk_hn = p->hn;
    ui_pk_hi = p->hi;
    snprintf(ui_pk_dir, sizeof(ui_pk_dir), "%s", p->dir);
    snprintf(ui_pk_pl, sizeof(ui_pk_pl), "%s", p->pl);
    snprintf(ui_pk_filter, sizeof(ui_pk_filter), "%s", p->filter);
    ui_pk_all = p->all;
    ui_pk_hidden = p->hidden;
    ui_pk_search_on = p->search_on;
    ui_pk_st = p->search_on ? 1.0 : 0.0;
    ui_pk_sel_seq = p->sel_seq;
    if (p->scanning && ui_pk_filter[0])         /* it was still searching: search again */
        ui_pk_search_start();
    else
        ui_pk_rebuild();
    ui_pk_cur = p->cur;
    ui_pk_touched = p->touched;
    ui_pk_sc = p->sc;
    ui_pk_ssc = p->ssc;
    ui_pk_goal = -1.0;
    memset(p, 0, sizeof(*p));                   /* everything has moved back */
}

static int ui_tcm_pos;                          /* v96b: (the tab menu is further down) the tab it is open for, -1 = closed */
""")

edit("leaving a tab",
"""    ui_tab_want = -1;
    ui_tab_left = 0;
    if (ui_tab_close_slot >= 0) {""",
"""    ui_tab_want = -1;
    ui_tab_left = 0;
    ui_pk_park((int)(cur_tab - ui_tabs));       /* v110b7 */
    if (ui_tab_close_slot >= 0) {""")

edit("arriving at a tab",
"""    ui_info_open = 0;
    ui_ctx_open = 0;
}

/* A parked stream is shown again:""",
"""    ui_info_open = 0;
    ui_ctx_open = 0;
    ui_pk_unpark((int)(cur_tab - ui_tabs));     /* v110b7 */
}

/* A parked stream is shown again:""")

edit("closing a tab",
"""    Tab *t = &ui_tabs[slot], *keep = cur_tab;
    int p = ui_tab_pos(slot), i;
""",
"""    Tab *t = &ui_tabs[slot], *keep = cur_tab;
    int p = ui_tab_pos(slot), i;

    ui_pk_park_drop(slot);                      /* v110b7 */
""")

if failed:
    print("FAILED: %d edit(s); nothing was written." % failed)
    sys.exit(1)
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("applied %d, already there %d, of %d edits" % (done, skipped, done + skipped))
