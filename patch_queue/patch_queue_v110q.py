#!/usr/bin/env python3
# v110q: search results survive a folder re-read, on-screen thumbnails are read first, no boxes behind
# the PiP time, the folder badge or a hovered picker item.
# Run inside ~/build/ffmpeg-6.1.1, on top of v110p. All edits must match, or nothing is written.
import sys

P = "fftools/ffplay.c"
src = open(P, encoding="utf-8").read()
if "v110q" in src:
    print("v110q is already applied: nothing changed")
    sys.exit(0)
if "v110p" not in src:
    sys.exit("FAILED: apply v110p first")

todo = []
def edit(name, old, new):
    todo.append((name, old, new))

# ---- search: keep the old folder lists while the folders are read again, then search again ----
edit("search: lists for the new reading",
"""static SDL_mutex *ui_tv_mu = NULL;""",
"""static SDL_mutex *ui_tv_mu = NULL;
static UiTvLib ui_tv_new[3];                    /* v110q: what the reading has found so far */
static volatile int ui_tv_scan_new = 0;         /* v110q: 1 = a reading is finished, search again */""")

edit("search: the reading fills the new lists",
"""    UiTvLib *l = &ui_tv_lib[kind];""",
"""    UiTvLib *l = &ui_tv_new[kind];              /* v110q */""")

edit("search: swap the lists when the reading ends",
"""    ui_tv_scan_state = 2;
    return 0;""",
"""    SDL_LockMutex(ui_tv_mu);                    /* v110q: the new lists replace the old ones in one go */
    for (k = 0; k < 3; k++) {
        UiTvLib old = ui_tv_lib[k];
        int i;

        ui_tv_lib[k] = ui_tv_new[k];
        for (i = 0; i < old.n; i++)
            av_free(old.p[i]);
        old.n = 0;
        ui_tv_new[k] = old;                     /* empty, ready for the next reading */
    }
    SDL_UnlockMutex(ui_tv_mu);
    ui_tv_scan_new = 1;
    ui_tv_scan_state = 2;
    return 0;""")

edit("search: do not empty the lists first",
"""    SDL_Thread *th;
    int k, i;

    if (!ui_tv_mu)""",
"""    SDL_Thread *th;

    if (!ui_tv_mu)""")

edit("search: do not empty the lists first (2)",
"""    SDL_LockMutex(ui_tv_mu);
    for (k = 0; k < 3; k++) {
        for (i = 0; i < ui_tv_lib[k].n; i++)
            av_free(ui_tv_lib[k].p[i]);
        ui_tv_lib[k].n = 0;
    }
    SDL_UnlockMutex(ui_tv_mu);
    ui_tv_scan_state = 1;""",
"""    ui_tv_scan_state = 1;""")

edit("search: search again without moving the page",
"""/* ======================= v57: the Stripfilm view ======================= */""",
"""/* v110q: the folders have been read again: the results are brought up to date, the page stays where it is */
static void ui_tv_refresh(void)
{
    double vs = ui_tv_vs, vt = ui_tv_vt, pos[4];
    int act = ui_tv_act, target[4], s;
    int64_t born[4];

    for (s = 0; s < 4; s++) {
        pos[s] = ui_tv_sec[s].pos;
        target[s] = ui_tv_sec[s].target;
        born[s] = ui_tv_sec[s].born;
    }
    ui_tv_keep_scan = 1;                        /* no new reading from here */
    ui_tv_search();
    ui_tv_keep_scan = 0;
    for (s = 0; s < 4; s++) {
        if (ui_tv_sec[s].n <= 0)
            continue;
        ui_tv_sec[s].pos = FFMIN(pos[s], ui_tv_sec[s].n - 1);
        ui_tv_sec[s].target = FFMIN(target[s], ui_tv_sec[s].n - 1);
        ui_tv_sec[s].born = born[s];            /* the tiles do not spring in again */
    }
    if (ui_tv_sec[act].n > 0)
        ui_tv_act = act;
    ui_tv_vs = vs;
    ui_tv_vt = vt;
}

/* ======================= v57: the Stripfilm view ======================= */""")

edit("search: notice a finished reading",
"""    ui_tv_owner = cur_tab;                      /* v110p */""",
"""    ui_tv_owner = cur_tab;                      /* v110p */
    if (ui_tv_scan_new) {                       /* v110q */
        ui_tv_scan_new = 0;
        if (ui_tv_q[0])
            ui_tv_refresh();
    }""")

edit("search: one more picture after the reading (grid)",
"""    ui_tv_list_bar(W, ctop, avail, total, ui_tv_vs, maxs);
    if (ui_tv_scan_state == 1)""",
"""    ui_tv_list_bar(W, ctop, avail, total, ui_tv_vs, maxs);
    if (ui_tv_scan_state == 1 || ui_tv_scan_new)""")

edit("search: one more picture after the reading (rows)",
"""        ui_tvh_n = hn;
        if (ui_tv_scan_state == 1)""",
"""        ui_tvh_n = hn;
        if (ui_tv_scan_state == 1 || ui_tv_scan_new)""")

# ---- thumbnails: what is on screen is read first ----
edit("thumbs: when each was asked for",
"""    int pw, ph, pcw, pch;
} UiCov;""",
"""    int pw, ph, pcw, pch;
    int taken;                  /* v110q: 1 = the reader has it */
    unsigned asked;             /* v110q: when a tile last wanted it (0 = only read ahead) */
} UiCov;""")

edit("thumbs: replace the first-come list",
"""static int ui_cov_todo[1024];
static unsigned ui_cov_head = 0, ui_cov_tail = 0;""",
"""static unsigned ui_cov_clock = 0;           /* v110q: counts the requests of tiles */
static int ui_cov_ahead = 0;                /* v110q: 1 = this request is only reading ahead */""")

edit("thumbs: the reader takes the latest wanted",
"""        while (ui_cov_head >= ui_cov_tail)
            SDL_CondWait(ui_cov_cv, ui_cov_mu);
        k = ui_cov_todo[ui_cov_head++ % 1024];
        p = av_strdup(ui_cov[k].path);""",
"""        for (;;) {                              /* v110q: the one a tile asked for last, else the first unread */
            int i;

            k = -1;
            for (i = 0; i < ui_cov_n; i++)
                if (!ui_cov[i].taken && (k < 0 || ui_cov[i].asked > ui_cov[k].asked))
                    k = i;
            if (k >= 0)
                break;
            SDL_CondWait(ui_cov_cv, ui_cov_mu);
        }
        ui_cov[k].taken = 1;
        p = av_strdup(ui_cov[k].path);""")

edit("thumbs: no list to add to",
"""                ui_cov_todo[ui_cov_tail++ % 1024] = found;
""", "")

edit("thumbs: note the request",
"""        c = &ui_cov[found];
        if (c->state == 1) {""",
"""        c = &ui_cov[found];
        if (!c->state && !ui_cov_ahead)
            c->asked = ++ui_cov_clock;          /* v110q */
        if (c->state == 1) {""")

edit("thumbs: reading ahead does not jump the line",
"""        ui_cov_get(q_items[i], &w, &h);
        done++;""",
"""        ui_cov_ahead = 1;                       /* v110q */
        ui_cov_get(q_items[i], &w, &h);
        ui_cov_ahead = 0;
        done++;""")

# ---- no boxes: PiP time, folder badge, hovered picker items ----
edit("pip: the time without a pill",
"""    int pw = ui_text_width(s, 13) + 16, x = av_clip(cx - pw / 2, 4, FFMAX(w - pw - 4, 4));
    SDL_Rect pill = { x, cy - 10, pw, 20 };

    SDL_SetRenderDrawColor(t->pip_ren, 0, 0, 0, 185);
    ui_pill(&pill);
    ui_pip_label(t, x + 8, cy, s, 13, 245, 245, 245, 255);""",
"""    int pw = ui_text_width(s, 13), x = av_clip(cx - pw / 2, 4, FFMAX(w - pw - 4, 4));

    ui_pip_label(t, x + 1, cy + 1, s, 13, 0, 0, 0, 170);    /* v110q: no box, a thin dark edge keeps it readable */
    ui_pip_label(t, x, cy, s, 13, 245, 245, 245, 255);""")

edit("picker: the folder badge without a pill",
"""                SDL_SetRenderDrawColor(renderer, 0, 0, 0, 170);
                ui_pill(&bd);
                ui_icon(UI_IC_FOLDER, bd.x + 8, bd.y + bd.h / 2, 18, 245, 245, 245, 255);""",
"""                ui_icon(UI_IC_FOLDER, bd.x + 9, bd.y + bd.h / 2 + 1, 18, 0, 0, 0, 170);    /* v110q: no box */
                ui_icon(UI_IC_FOLDER, bd.x + 8, bd.y + bd.h / 2, 18, 245, 245, 245, 255);""")

edit("picker: a hovered tile rises instead of a box",
"""            int rr = (int)(14 * ui_round_k()), has;
""",
"""            int rr = (int)(14 * ui_round_k()), has;
            static double nud_grid[64];         /* v110q */
            int up = ui_nudge(&nud_grid[i & 63], i == ui_pk_hrow, pdt) * 2 / 3;

            t.y -= up;
            box.y -= up;
""")

edit("picker: tile name follows",
"""            ui_label_c(t.x + t.w / 2, t.y + 88, tmp, 15, 245, 245, 245, 255);""",
"""            ui_label_c(t.x + t.w / 2, t.y + 88, tmp, 15, 245, 245, 245, 255);     /* (t.y has the nudge) */""")

edit("picker: no hover box on tiles",
"""                ui_rr_fill(&t, rr);
            } else if (i == ui_pk_hrow || i == ui_pk_cur) {
                SDL_SetRenderDrawColor(renderer, 255, 255, 255, i == ui_pk_hrow ? 30 : 16);
                ui_rr_fill(&t, rr);
            }""",
"""                ui_rr_fill(&t, rr);
            }""")

edit("picker: no hover box on rows",
"""            ui_pill(&r);
        } else if (i == ui_pk_hrow || i == ui_pk_cur) {
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, i == ui_pk_hrow ? 30 : 16);
            ui_pill(&r);
        }
        if (selecting && !e->dir) {             /* a box to tick */""",
"""            ui_pill(&r);
        }
        if (selecting && !e->dir) {             /* a box to tick */""")

bad = 0
for name, old, new in todo:
    n = src.count(old)
    if n != 1:
        print("FAILED (%d matches): %s" % (n, name))
        bad += 1
    else:
        src = src.replace(old, new)
        print("ok:", name)
if bad:
    print("nothing written")
    sys.exit(1)
open(P, "w", encoding="utf-8").write(src)
print("v110q applied: %d edits" % len(todo))
