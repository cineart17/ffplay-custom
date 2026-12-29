#!/usr/bin/env python3
# v110zq: the wheel / two-finger swipe moves the Preferences slider under the cursor
# Run from ~/build/ffmpeg-6.1.1
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
if "v110zq" in s:
    sys.exit("v110zq is already applied, nothing changed")

def edit(old, new):
    global s
    if s.count(old) != 1:
        sys.exit("FAILED (%d matches), nothing written: %s" % (s.count(old), old[:70]))
    s = s.replace(old, new)

edit('static int ui_prefs_event(VideoState *is, SDL_Event *ev)\n{', '''/* v110zq: the slider card under the cursor takes a vertical scroll. Returns 1 if it did */
static Uint32 ui_cc_page_t = 0;         /* when the page last scrolled */

static int ui_cc_wheel(const SDL_Rect *p, double ay, Uint32 now)
{
    static double acc = 0.0;
    SDL_Rect view = ui_pg_view(p);
    UiPgItem it[64];
    int k, n, total, mx, my;

    if (!ui_cc_on() || now - ui_cc_page_t < 350)        /* a scroll that is still moving the page goes on */
        return 0;
    SDL_GetMouseState(&mx, &my);
    if (my < p->y + UI_PREF_HEAD)
        return 0;
    n = ui_pg_build(&view, it, 64, &total);
    for (k = 0; k < n; k++) {
        const UiCcCard *c = &ui_cc[it[k].card];
        SDL_Rect r, tr;
        int row = c->kind == CC_BG ? c->row2 : c->row, steps;

        if (c->kind != CC_SLIDE && c->kind != CC_BG)
            continue;
        r = ui_card_rect(&view, &it[k]);
        tr = ui_cc_track(&r, c);
        if (mx < r.x || mx >= r.x + r.w || my < tr.y - 22 || my >= r.y + r.h)    /* on or near the line */
            continue;
        if ((row == 19 && !cfg_resume) || (row == 29 && !cfg_sub_back))
            return 0;                                   /* dimmed: the page scrolls */
        if (ay * acc < 0.0)
            acc = 0.0;
        acc += ay;
        steps = (int)acc;
        if (steps) {
            int dir = steps > 0 ? -1 : 1;               /* the same way round as the volume swipe */

            acc -= steps;
            if (row == 19) {
                int i, idx = 0;

                for (i = 1; i < 6; i++)
                    if (abs(ui_res_mins[i] - cfg_resume_min) < abs(ui_res_mins[idx] - cfg_resume_min))
                        idx = i;
                cfg_resume_min = ui_res_mins[av_clip(idx + dir, 0, 5)];
                settings_save();
            } else
                ui_sl_nudge(row, dir);
        }
        return 1;
    }
    return 0;
}

static int ui_prefs_event(VideoState *is, SDL_Event *ev)
{''')

# cards first; the older rows (search, Theme) no longer need the page to fit
edit('''        } else if (r >= 0 && ui_pref_slider(r) && ui_pg_max <= 0) {     /* v110zc */''',
     '''        } else if (fabs(ay) > fabs(ax) && ui_cc_wheel(&p, ay, ev->wheel.timestamp)) {
            ;                                   /* v110zq: a slider card took it */
        } else if (r >= 0 && ui_pref_slider(r) && ev->wheel.timestamp - ui_cc_page_t >= 350) {''')
edit('''            ui_pg_tgt = ui_rb_scroll(UI_RB_PAGE, ui_pg_tgt, -ay * 48.0, ui_pg_max);''',
     '''            ui_cc_page_t = ev->wheel.timestamp;
            ui_pg_tgt = ui_rb_scroll(UI_RB_PAGE, ui_pg_tgt, -ay * 48.0, ui_pg_max);''')
open(P, "w", encoding="utf-8").write(s)
print("v110zq applied")
