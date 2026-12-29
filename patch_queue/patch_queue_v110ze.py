#!/usr/bin/env python3
"""v110ze: control bar (truly empty bar, removable seek line, 10s arrow icons),
rounded Preferences highlight, live subtitle preview.
Run inside ~/build/ffmpeg-6.1.1. Applies to v110zd."""
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
if "ui_bar_none" in src:
    sys.exit("v110ze is already applied; nothing changed.")
done = 0


def edit(old, new):
    global src, done
    n = src.count(old)
    if n != 1:
        sys.exit("edit %d: expected 1 match, found %d; nothing written:\n%s" % (done + 1, n, old[:200]))
    src = src.replace(old, new)
    done += 1


# ---- the bar can be empty ----
edit("""static char    cfg_bar_layout[256] = UI_BAR_DEF;
""", """static char    cfg_bar_layout[256] = UI_BAR_DEF;
static int ui_bar_none(void) { return !strcmp(cfg_bar_layout, "none"); }   /* v110ze: emptied by hand: no strip */
""")

edit("""    snprintf(buf, sizeof(buf), "%s", s);
    for (tok = strtok_r(buf, ", ", &sv); tok && n < UI_BAR_MAXEL - 2;""", """    if (!strcmp(s, "none"))                     /* v110ze */
        return 0;
    snprintf(buf, sizeof(buf), "%s", s);
    for (tok = strtok_r(buf, ", ", &sv); tok && n < UI_BAR_MAXEL - 2;""")

a = src.index("    if (!(used & (1 << UB_SEEK))) {\n        for (at = n")
b = src.index("    return n;\n}\n\nstatic void ui_bar_format", a)
edit(src[a:b], "")                              # the seek line is no longer forced back on
edit("int n = 0, used = 0, t, i, at;", "int n = 0, used = 0, t;")

edit("""    out[0] = 0;
    for (i = 0; i < n && len + 12 < size; i++) {""", """    out[0] = 0;
    if (!n)
        snprintf(out, size, "none");            /* v110ze: an empty text still means the default */
    for (i = 0; i < n && len + 12 < size; i++) {""")

edit("""    sk->x = x0 + 48;
    sk->w = 20;
    vo->x = -1000;""", """    sk->x = -1000;                              /* v110ze: far off unless it is on the bar */
    sk->w = 1;
    vo->x = -1000;""")

edit("""        if (room >= 70)
            break;""", """        if (room >= (seek_i < 0 ? 0 : 70))      /* v110ze: without a seek line only the fit counts */
            break;""")

edit("""static int ui_bar_y(VideoState *is, int y)
{
    int mx = 0, bottom = is->height;
""", """static int ui_bar_y(VideoState *is, int y)
{
    int mx = 0, bottom = is->height;

    if (ui_bar_none())                          /* v110ze: no strip, nothing to hit */
        return 0;
""")

edit("""    {                                           /* the bars sit on a flat strip of dark frosted glass: edge to edge, from the bottom */""",
     """    if (!ui_bar_none()) {                       /* the bars sit on a flat strip of dark frosted glass: edge to edge, from the bottom */""")

edit("if (!cursor_hidden && UI_ON(is))            /* the bar is up: the words stay above it */",
     "if (!cursor_hidden && UI_ON(is) && !ui_bar_none())  /* the bar is up: the words stay above it */")

# ---- the bar editor ----
edit("""static const int order[10] = { UB_PREV, UB_PLAY, UB_NEXT, UB_SHUFFLE, UB_REPEAT, UB_ELAPSED, UB_REMAIN, UB_MUTE, UB_VOL, UB_VOLNUM };""",
     """static const int order[11] = { UB_PREV, UB_PLAY, UB_NEXT, UB_SEEK, UB_SHUFFLE, UB_REPEAT, UB_ELAPSED, UB_REMAIN, UB_MUTE, UB_VOL, UB_VOLNUM };""")

edit("""        if (el[i].type == UB_SEEK)
            seek_i = i;
        else if (el[i].type != UB_SKIP)
            used |= 1 << el[i].type;""", """        if (el[i].type != UB_SKIP) {
            used |= 1 << el[i].type;
            if (el[i].type == UB_SEEK)
                seek_i = i;
        }""")

edit("minseek = tight ? 40 : 70;", "minseek = seek_i < 0 ? 0 : tight ? 40 : 70;")

edit("""    for (k = 0; k < 10; k++)
        if (!(used & (1 << order[k]))) {""", """    for (k = 0; k < 11; k++)
        if (!(used & (1 << order[k]))) {""")

edit("tw = ui_be_chip_w(&G->te[i], 0) + 12;     /* v85: the tray shows icons, a little roomier than on the bar */",
     "tw = G->te[i].type == UB_SEEK ? 72 : ui_be_chip_w(&G->te[i], 0) + 12;  /* v85: icons; v110ze: the seek line too */")

edit("""    } else if (ui_be_hold.type == UB_SEEK) {
        at = FFMIN(ui_be_from, m);              /* the seek bar cannot be taken off: it goes back where it was */
    } else if""", """    } else if""")

edit("""(!over && ui_be_from >= 0 && ui_be_hold.type != UB_SEEK) ? 120 : 255);""",
     """(!over && ui_be_from >= 0) ? 120 : 255);""")

edit("""    ui_label(q->x, G.tray_label_y, "Not on the bar""", """    if (!n)
        ui_label_c(G.bar.x + G.bar.w / 2, G.bar.y + G.bar.h / 2, "Empty: the bottom strip is hidden", 14, 200, 200, 200, 225);
    ui_label(q->x, G.tray_label_y, "Not on the bar""")

# ---- 10s back / forward arrows ----
edit("""       UI_IC_WHEN, UI_IC_PERSON, UI_IC_MEDAL,   /* v110n */
""", """       UI_IC_WHEN, UI_IC_PERSON, UI_IC_MEDAL,   /* v110n */
       UI_IC_REW10, UI_IC_FWD10,                /* v110ze */
""")

edit("""    case UI_IC_SKIP: {""", """    case UI_IC_REW10:                           /* v110ze: a turn back: the gap and the head are top left */
        ic_arc(12, 12, 7.8f, -145, 130);
        ic_seg(5, 3.8f, 5, 8);
        ic_seg(5, 8, 9.5f, 8);
        break;
    case UI_IC_FWD10:
        ic_arc(12, 12, 7.8f, 50, 325);
        ic_seg(19, 3.8f, 19, 8);
        ic_seg(19, 8, 14.5f, 8);
        break;
    case UI_IC_SKIP: {""")

edit("""    case UB_SKIP:    ui_bar_skip_label(e->arg, b, sizeof(b)); return ui_text_width(b, 14) + 18;""",
     """    case UB_SKIP:
        if (abs(e->arg) == 10)                  /* v110ze: an arrow, no words */
            return 28;
        ui_bar_skip_label(e->arg, b, sizeof(b)); return ui_text_width(b, 14) + 18;""")

edit("""    case UB_SKIP:    ui_bar_skip_label(e->arg, buf, n); return buf;""",
     """    case UB_SKIP:
        if (abs(e->arg) == 10)
            return NULL;                        /* v110ze: drawn as a picture */
        ui_bar_skip_label(e->arg, buf, n); return buf;""")

edit("""    case UB_MUTE:
        ui_icon(UI_IC_VOLUME, c - 8, cy, 16, 245, 245, 245, alpha);
        break;""", """    case UB_MUTE:
        ui_icon(UI_IC_VOLUME, c - 8, cy, 16, 245, 245, 245, alpha);
        break;
    case UB_SKIP:
        if (abs(e->arg) == 10)
            ui_icon(e->arg < 0 ? UI_IC_REW10 : UI_IC_FWD10, c - 10, cy, 20, 245, 245, 245, alpha);
        break;""")

edit("""        case UB_SKIP: {
            SDL_Rect b = { r->x, cy - 11, r->w, 22 };
""", """        case UB_SKIP: {
            SDL_Rect b = { r->x, cy - 11, r->w, 22 };

            if (abs(pl[i].el.arg) == 10) {      /* v110ze */
                if (hot) {
                    SDL_Rect tr = { r->x, cy - 12, r->w, 24 };

                    ui_tip(&tr, pl[i].el.arg < 0 ? "Back 10 seconds" : "Forward 10 seconds");
                }
                ui_icon(pl[i].el.arg < 0 ? UI_IC_REW10 : UI_IC_FWD10, c - 11, cy, 22, 235, 235, 235, a);
                break;
            }
""")

# ---- Preferences: the highlight is a rounded rectangle ----
edit("""                SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, UI_SEL_A);
                ui_pill(&fill);
            }
        }
        for (c = 0; c < SC_N && !ui_theme_mode; c++) {""", """                SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, UI_SEL_A);
                ui_rr_fill(&fill, (int)(10 * ui_round_k() + 0.5));      /* v110ze */
            }
        }
        for (c = 0; c < SC_N && !ui_theme_mode; c++) {""")

# ---- Preferences: a live subtitle preview that stays put ----
edit("""static int ui_pg_build(const SDL_Rect *view, UiPgItem *it, int max, int *total)
{""", """#define UI_PV_H 150             /* v110ze: the subtitle preview at the top of the Subtitles page */
static int ui_st_pv;            /* 1 while the sample words are drawn into it */
static SDL_Rect ui_pv_r;        /* where it is on the screen; w = 0 when it does not show */
static void ui_st_paint(VideoState *is, const SDL_Rect *pic, const char *text);

/* The room it takes: none on other pages, while searching, or in a short window */
static int ui_pv_room(const SDL_Rect *view)
{
    return !ui_theme_mode && ui_pref_sub < 0 && !ui_ps_q[0] && ui_prefs_cat == SC_SUBS &&
           view->h >= 380 ? UI_PV_H + 8 : 0;
}

/* A piece of the video that is playing (or a plain dark card), with the sample words as they would look */
static void ui_pv_draw(const SDL_Rect *r)
{
    VideoState *is = cur_tab->is;
    SDL_Vertex v[4 * 9 + 1];
    int idx[4 * 9 * 3], nv = 0, i, k, tw = 0, th = 0, ink = ui_ink_dark;
    int rad = (int)(14 * ui_round_k() + 0.5);
    SDL_Texture *t = is ? is->vid_texture : NULL;
    double u0 = 0.0, v0 = 0.0, uw = 1.0, vh = 1.0;

    if (t && !SDL_QueryTexture(t, NULL, NULL, &tw, &th) && tw > 0 && th > 0) {
        double want = (double)r->w / r->h, have = (double)tw / th;

        if (want > have)
            vh = have / want, v0 = (1.0 - vh) / 2;
        else
            uw = want / have, u0 = (1.0 - uw) / 2;
    } else
        t = NULL;
    for (k = 0; k < 4; k++) {                   /* a rounded rectangle as a fan from its middle */
        double cx = k == 0 || k == 3 ? r->x + r->w - rad : r->x + rad, cy = k < 2 ? r->y + r->h - rad : r->y + rad;

        for (i = 0; i <= 8; i++) {
            double a = (k * 90 + i * 90 / 8.0) * M_PI / 180.0;

            v[++nv].position.x = cx + rad * cos(a);
            v[nv].position.y = cy + rad * sin(a);
        }
    }
    v[0].position.x = r->x + r->w / 2.0;
    v[0].position.y = r->y + r->h / 2.0;
    for (i = 0; i <= nv; i++) {
        SDL_Color lit = { 255, 255, 255, 255 }, dark = { 36, 42, 52, 255 };

        v[i].color = t ? lit : dark;
        v[i].tex_coord.x = u0 + uw * (v[i].position.x - r->x) / r->w;
        v[i].tex_coord.y = v0 + vh * (v[i].position.y - r->y) / r->h;
    }
    for (i = 0; i < nv; i++) {
        idx[i * 3] = 0;
        idx[i * 3 + 1] = i + 1;
        idx[i * 3 + 2] = i + 1 < nv ? i + 2 : 1;
    }
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_RenderGeometry(renderer, t, v, nv + 1, idx, nv * 3);
    ui_ink_dark = 0;                            /* the words also show with nothing playing */
    ui_st_pv = 1;
    SDL_RenderSetClipRect(renderer, r);
    ui_st_paint(is, r, "Sample subtitle text");
    SDL_RenderSetClipRect(renderer, NULL);
    ui_st_pv = 0;
    ui_ink_dark = ink;
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
}

static int ui_pg_build(const SDL_Rect *view, UiPgItem *it, int max, int *total)
{""")

edit("""        y += UI_PG_TILE_H + 8 + UI_PG_PAIR_H + UI_PG_TILE_GAP;     /* v103u, v103z6 */
""", """        y += UI_PG_TILE_H + 8 + UI_PG_PAIR_H + UI_PG_TILE_GAP;     /* v103u, v103z6 */
    y += ui_pv_room(view);                      /* v110ze */
""")

edit("""    SDL_RenderSetClipRect(renderer, NULL);
    if (!ui_theme_mode) {                       /* v105h: between the round corners */""", """    SDL_RenderSetClipRect(renderer, NULL);
    ui_pv_r.w = 0;
    if (ui_pv_room(&view)) {                    /* v110ze: over the rows, which scroll behind it */
        ui_pv_r.x = view.x + ui_pr_mg - UI_CARD_OUT;
        ui_pv_r.y = p.y + UI_PREF_HEAD;
        ui_pv_r.w = view.w - 2 * (ui_pr_mg - UI_CARD_OUT);
        ui_pv_r.h = UI_PV_H;
        ui_pv_draw(&ui_pv_r);
    }
    if (!ui_theme_mode) {                       /* v105h: between the round corners */""")

# sample words: their own size and place
edit("""    if (!cursor_hidden && UI_ON(is) && !ui_bar_none())""", """    if (ui_st_pv)                               /* v110ze: the preview is small: its own size */
        px = av_clip((int)(22 * av_clip(cfg_sub_pct, 50, 200) / 100.0 + 0.5), 11, 44);
    if (!ui_st_pv && !cursor_hidden && UI_ON(is) && !ui_bar_none())""")

edit("""    if (fabs(want - bt) > 200.0)
        bt = want;
    bt += (want - bt) * 0.3;
    if (fabs(want - bt) < 0.5)
        bt = want;""", """    if (!ui_st_pv) {                            /* v110ze: the preview does not disturb the glide */
        if (fabs(want - bt) > 200.0)
            bt = want;
        bt += (want - bt) * 0.3;
        if (fabs(want - bt) < 0.5)
            bt = want;
    }""")

edit("""    lh = ui_stc[0].h;
    y = (int)bt - ui_stc_n * lh;""", """    lh = ui_stc[0].h;
    y = (int)bt - ui_stc_n * lh;
    if (ui_st_pv)                               /* v110ze: bottom, raised or top of the preview */
        y = cfg_sub_pos == 2 ? pic->y + 10 : pic->y + pic->h - ui_stc_n * lh - (cfg_sub_pos == 1 ? 40 : 10);""")

# a click on the preview must not reach the row behind it
a = src.index("static int ui_prefs_mouse(VideoState *is, SDL_Event *ev)\n{")
b = src.index("    n = ui_pg_build(&view, it, 16, &total);\n", a)
old = src[a:b] + "    n = ui_pg_build(&view, it, 16, &total);\n"
edit(old, old + """    if (ev->type == SDL_MOUSEBUTTONDOWN && ui_pv_r.w && ui_pv_room(&view) && ui_pf_in(&ui_pv_r, ev->button.x, ev->button.y))
        return 1;                               /* v110ze */
""")

open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("v110ze applied: %d edits" % done)
