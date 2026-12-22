#!/usr/bin/env python3
# v103q: Preferences as grouped glass cards, real switches, segmented choices.
# Run inside ~/build/ffmpeg-6.1.1 (it edits fftools/ffplay.c). A second run changes nothing.
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
count = {"done": 0, "skip": 0, "fail": 0}

def edit(name, old, new):
    """Replace one exact piece of text, once."""
    global src
    if new in src:                      # already applied
        count["skip"] += 1
    elif src.count(old) == 1:
        src = src.replace(old, new)
        count["done"] += 1
    else:
        count["fail"] += 1
        print("FAILED:", name, "(found", src.count(old), "times)")

edit("helpers",
"""static int ui_pref_hint_h(int row)              /* the room a row gives its line (0 = none: no line, or a smaller panel) */
{
    return row >= 0 && row < UI_PREF_ROWS && ui_pref_hint[row][0] && ui_pr_row >= 52 ? UI_PREF_HINT_H : 0;
}
""",
"""/* v103q: the pages are cards of rows. A row that starts a card has a title here (NULL = it goes on in the same card) */
#define UI_PG_GRP 34                    /* room for the title of a card */
#define UI_CARD_OUT 12                  /* how far a card reaches outside the margin of its rows */
static const char *ui_pg_head(int row)
{
    switch (row) {
    case 1:  return "Window";
    case 6:  return "Mouse and touchpad";
    case 14: return "Tabs";
    case 0:  return "Volume";
    case 21: return "Tabs and picture in picture";
    case 16: return "Opening and resuming";
    case 24: return "Size and background";
    case 30: return "Text";
    case 26: return "Position, colour and files";
    }
    return NULL;
}

/* v103q: a row whose two choices are Off and On is drawn as a switch */
static int ui_pref_switch(const char *const *names, int n)
{
    return n == 2 && ((!strcmp(names[0], "Off") && !strcmp(names[1], "On")) ||
                      (!strcmp(names[0], "On") && !strcmp(names[1], "Off")));
}
""")

edit("group room",
"""        it[n].row = s->row;
        it[n].y = y;""",
"""        if (!ui_theme_mode && !ui_ps_q[0] && ui_pg_head(s->row))
            y += UI_PG_GRP;                     /* v103q: the title of the card goes here */
        it[n].row = s->row;
        it[n].y = y;""")

edit("no line under a name",
"""s->row == UI_ROW_BAR ? ui_be_height(view->w - 2 * ui_pr_mg) : UI_PREF_ROW + ui_pref_hint_h(s->row);
        y += it[n++].h;
    }
    *total = y;""",
"""s->row == UI_ROW_BAR ? ui_be_height(view->w - 2 * ui_pr_mg) : UI_PREF_ROW;
        y += it[n++].h;
    }
    *total = y + (ui_theme_mode ? 0 : 10);      /* v103q: air under the last card */""")

edit("ccy",
"""    return ui_pg_cy(view, it) - ui_pref_hint_h(it->row) / 2;""",
"""    return ui_pg_cy(view, it);                  /* v103q: the line of help moved to the footer */""")

edit("switch layout",
"""    ui_pl_title_x = p->x + ui_pr_mg + 10;
    for (i = 0; i < n; i++) {""",
"""    ui_pl_title_x = p->x + ui_pr_mg + 10;
    if (ui_pref_switch(names, n) && *sel >= 0) {        /* v103q: one switch; a click on it picks the other choice */
        SDL_Rect sw = { p->x + p->w - ui_pr_mg - 40, cy - 11, 40, 22 };
        SDL_Rect none = { 0, 0, 0, 0 };

        out[*sel] = none;
        out[*sel ^ 1] = sw;
        return n;
    }
    for (i = 0; i < n; i++) {""")

edit("knob state",
"""    static int64_t last = 0;
    int64_t now = av_gettime_relative();

    if (!ui_prefs_open) {
        for (i = 0; i < UI_PREF_ROWS; i++) {""",
"""    static int64_t last = 0;
    static double knob[UI_PREF_ROWS];           /* v103q: where each switch knob is, 0 = off, 1 = on */
    static int knob_set[UI_PREF_ROWS];
    int64_t now = av_gettime_relative();

    if (!ui_prefs_open) {
        memset(knob_set, 0, sizeof(knob_set));
        for (i = 0; i < UI_PREF_ROWS; i++) {""")

edit("cards",
"""    SDL_RenderSetClipRect(renderer, &body);
    for (k = 0; k < n; k++) {""",
"""    SDL_RenderSetClipRect(renderer, &body);
    for (k = 0; k < n && !ui_theme_mode; k++) {        /* v103q: the cards, under the rows */
        int last_k = k, top, bot, m;
        SDL_Rect card;
        const char *head = ui_ps_q[0] ? NULL : ui_pg_head(it[k].row);

        if (it[k].row == UI_ROW_PICKER || it[k].row == UI_ROW_BAR)
            continue;                           /* these two have their own look */
        while (last_k + 1 < n && it[last_k + 1].row != UI_ROW_PICKER && it[last_k + 1].row != UI_ROW_BAR &&
               (ui_ps_q[0] || !ui_pg_head(it[last_k + 1].row)))
            last_k++;
        top = ui_pg_cy(&view, &it[k]) - it[k].h / 2;
        bot = ui_pg_cy(&view, &it[last_k]) - it[last_k].h / 2 + it[last_k].h;
        card.x = view.x + ui_pr_mg - UI_CARD_OUT;
        card.y = top;
        card.w = view.w - 2 * (ui_pr_mg - UI_CARD_OUT);
        card.h = bot - top;
        if (head)
            ui_label(card.x + 4, top - UI_PG_GRP / 2 + 3, head, 14, 245, 245, 245, 165);
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        SDL_SetRenderDrawColor(renderer, 0, 0, 0, 42);
        ui_rr_fill(&card, (int)(16 * ui_round_k()));
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 24);
        for (m = k + 1; m <= last_k; m++) {     /* a hairline between rows */
            int ly = ui_pg_cy(&view, &it[m]) - it[m].h / 2;

            SDL_RenderDrawLine(renderer, card.x + UI_CARD_OUT, ly, card.x + card.w - UI_CARD_OUT, ly);
        }
        k = last_k;
    }
    for (k = 0; k < n; k++) {""")

# the line under the name goes away (the footer shows it)
a = src.find("        if (ui_pref_hint_h(i)) {                /* v97: the line under the name */\n")
b = src.find("        if (ui_pref_slider(i)) {                /* v46 */\n", a)
if a >= 0 and b > a:
    src = src[:a] + src[b:]
    count["done"] += 1
elif "v103q: the line of help" in src:
    count["skip"] += 1
else:
    count["fail"] += 1
    print("FAILED: remove line under name")

edit("switch and segments",
"""            for (cc = 0; cc < n2; cc++) {
                int mv = 0, cx = r[cc].x + r[cc].w / 2;""",
"""            if (ui_pref_switch(names, n2) && sel >= 0) {        /* v103q: the switch */
                SDL_Rect sw = r[sel ^ 1], dot;
                double to = !strcmp(names[sel], "On") ? 1.0 : 0.0;
                int a = gr ? 90 : 255;

                if (!knob_set[i]) {
                    knob[i] = to;
                    knob_set[i] = 1;
                }
                knob[i] += (to - knob[i]) * (1.0 - exp(-dt / 0.06));    /* the knob glides */
                if (fabs(to - knob[i]) < 0.01)
                    knob[i] = to;
                else
                    ui_prefs_anim = 1;
                SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
                if (to > 0.5)
                    SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, a);
                else
                    SDL_SetRenderDrawColor(renderer, 255, 255, 255, gr ? 30 : 60);
                ui_pill(&sw);
                dot.w = dot.h = sw.h - 4;
                dot.x = sw.x + 2 + (int)((sw.w - sw.h) * knob[i] + 0.5);
                dot.y = sw.y + 2;
                SDL_SetRenderDrawColor(renderer, 255, 255, 255, a);
                ui_pill(&dot);
                continue;
            }
            if (!scr && n2 > 1) {               /* v103q: a track behind the choices, the one that is on filled */
                SDL_Rect seg = { r[0].x - 3, r[0].y - 1, r[n2 - 1].x + r[n2 - 1].w - r[0].x + 6, r[0].h + 2 };

                SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
                SDL_SetRenderDrawColor(renderer, 0, 0, 0, 55);
                ui_rr_fill(&seg, (int)(seg.h / 2 * ui_round_k()));
                if (sel >= 0) {
                    SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, gr ? 60 : 165);
                    ui_rr_fill(&r[sel], (int)(r[sel].h / 2 * ui_round_k()));
                }
            }
            for (cc = 0; cc < n2; cc++) {
                int mv = 0, cx = r[cc].x + r[cc].w / 2;""")

edit("white text on the filled choice",
"""                if (cc == sel)                  /* the choice that is on: in the bar color */""",
"""                if (cc == sel && !scr && n2 > 1)        /* v103q: it sits on the accent fill */
                    ui_label_cs(cx, cy, names[cc], px, 255, 255, 255, (int)(255 * vis), sc);
                else if (cc == sel)             /* the choice that is on: in the bar color */""")

edit("footer help",
"""    if (UI_PREF_FOOT >= 30)
        ui_label(p.x + ui_pr_mg, p.y + p.h - UI_PREF_FOOT / 2,
                 "Type to search, select an option, scroll horizontally for more, or drag sliders. Press Esc to close.",
             15, 170, 170, 170, 255);""",
"""    /* v103q: the line of help of the row under the mouse (nothing when no row is) */
    if (UI_PREF_FOOT >= 30 && ui_prefs_hover >= 0 && ui_prefs_hover < UI_PREF_ROWS && ui_pref_hint[ui_prefs_hover][0]) {
        char hint[128];

        snprintf(hint, sizeof(hint), "%s", ui_pref_hint[ui_prefs_hover]);
        ui_fit_text(hint, 15, FFMAX(p.w - 2 * ui_pr_mg, 40));
        ui_label(p.x + ui_pr_mg, p.y + p.h - UI_PREF_FOOT / 2, hint, 15, 190, 190, 190, 255);
    }""")

if count["fail"]:
    print("Nothing written.", count)
    sys.exit(1)
open(PATH, "w", encoding="utf-8").write(src)
print("applied %(done)d, already there %(skip)d, failed %(fail)d" % count)
