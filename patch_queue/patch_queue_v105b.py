#!/usr/bin/env python3
"""v105b (needs v105): A-B loop and Screenshot become icons in the Playback panel's button row,
and that panel's volume bar is as thick as the speaker is tall.  Run inside ~/build/ffmpeg-6.1.1."""
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
fail = []

def edit(old, new, label):
    global src
    n = src.count(old)
    if n != 1:
        fail.append("%s: found %d times" % (label, n))
        return
    src = src.replace(old, new, 1)

# 1. two new icons
edit("""       UI_IC_SELALL, UI_IC_CUT, UI_IC_COPY, UI_IC_PASTE,      /* v103o */
       UI_IC_N };""",
"""       UI_IC_SELALL, UI_IC_CUT, UI_IC_COPY, UI_IC_PASTE,      /* v103o */
       UI_IC_AB_A, UI_IC_AB_B, UI_IC_CAMERA,                  /* v105b */
       UI_IC_N };""", "icon ids")

edit("""    case UI_IC_CUT:                             /* v103o: scissors */""",
"""    case UI_IC_AB_A: {                          /* v105b: "A-" of the A-B loop, so A can light up on its own */
        static const float a[] = { 2.5f, 17, 6, 7, 9.5f, 17 };

        ic_poly(a, 3, 0);
        ic_seg(3.9f, 13.5f, 8.1f, 13.5f);
        ic_seg(11, 12.5f, 13, 12.5f);
        break;
    }
    case UI_IC_AB_B: {                          /* v105b: the "B" */
        static const float top[] = { 15, 7, 18.8f, 7, 20.3f, 8.5f, 20.3f, 10.3f, 18.8f, 11.8f, 15, 11.8f };
        static const float bot[] = { 18.8f, 11.8f, 21.2f, 13.6f, 21.2f, 15.3f, 19.4f, 17, 15, 17 };

        ic_poly(top, 6, 0);
        ic_poly(bot, 5, 0);
        ic_seg(15, 7, 15, 17);
        break;
    }
    case UI_IC_CAMERA: {                        /* v105b: the screenshot button */
        static const float hump[] = { 8, 7, 9.5f, 4.5f, 14.5f, 4.5f, 16, 7 };

        ic_rrect(3, 7, 18, 12.5f, 2.5f);
        ic_poly(hump, 4, 0);
        ic_arc(12, 13.2f, 3.4f, 0, 360);
        break;
    }
    case UI_IC_CUT:                             /* v103o: scissors */""", "icon shapes")

# 2. their own nudge slots (UI_BN_PB + 4 would collide with UI_BN_BAR)
edit("UI_BN_FL = 256, UI_BN_N = 264 };",
     "UI_BN_FL = 256, UI_BN_PB2 = 264, UI_BN_N = 266 };", "nudge ids")

# 3. the two rows go
edit("""    if (is) {                                               /* v105 */
        ui_pb_add(r, &n, UI_PB_ABLOOP, 0, UI_PB_ROW);
        if (ui_st_real_video(is))
            ui_pb_add(r, &n, UI_PB_SHOT, 0, UI_PB_ROW);
    }
""", "", "rows")

# 4. layout of the button row
a = src.find("/* The transport row: the Repeat and Shuffle buttons, the speaker,")
b = src.find("/* The volume: of the stream that plays, or of the idle tab")
if a < 0 or b < a:
    fail.append("geometry: block not found")
    old_geom = "\0"
else:
    old_geom = src[a:b]

edit(old_geom,
"""/* The transport row: Repeat, Shuffle, PiP, the speaker and the volume bar; v105b: A-B loop and Screenshot at the right
   margin. The buttons get narrower on a narrow card. */
static void ui_pb_trans_geom(const SDL_Rect *r, SDL_Rect *rep, SDL_Rect *shu, SDL_Rect *spk, SDL_Rect *bar)
{
    int cy = r->y + r->h / 2;
    int cw = r->w >= 430 ? 46 : r->w >= 360 ? 38 : 30, gap = cw == 46 ? 8 : cw == 38 ? 6 : 4;
    int n = cur_tab->is ? (ui_st_real_video(cur_tab->is) ? 2 : 1) : 0;     /* the buttons after the bar */
    int end = r->x + r->w - 20 - (n ? n * (cw + gap) - gap + 10 : 0);

    rep->x = r->x + 20;
    rep->y = cy - 15;
    rep->w = cw;
    rep->h = 30;
    *shu = *rep;
    shu->x = rep->x + cw + gap;
    spk->x = shu->x + 2 * (cw + gap);           /* v96: the PiP button sits between Shuffle and the speaker */
    spk->y = cy - 15;
    spk->w = 38;
    spk->h = 30;
    bar->x = spk->x + spk->w + 4;
    bar->w = av_clip(end - bar->x, 40, 128);
    bar->h = 22;                                /* v105b: as tall as the speaker */
    bar->y = cy - bar->h / 2;
}

/* v96: the PiP button of the transport row: before the speaker */
static SDL_Rect ui_pb_pip_rect(const SDL_Rect *r)
{
    SDL_Rect rep, shu, spk, bar, q;

    ui_pb_trans_geom(r, &rep, &shu, &spk, &bar);
    q = shu;
    q.x = shu.x + (shu.x - rep.x);
    return q;
}

/* v105b: the button for A-B loop (which = 0) or Screenshot (1), packed to the right margin; w = 0 when it is not there */
static SDL_Rect ui_pb_extra_rect(const SDL_Rect *r, int which)
{
    SDL_Rect rep, shu, spk, bar, q;
    int video = cur_tab->is && ui_st_real_video(cur_tab->is);

    ui_pb_trans_geom(r, &rep, &shu, &spk, &bar);
    q = rep;
    q.x = r->x + r->w - 20 - rep.w - (which == 0 && video ? shu.x - rep.x : 0);
    if (!cur_tab->is || (which == 1 && !video))
        q.w = 0;
    return q;
}

""", "geometry")

# 5. a click or drag on the thick bar: the rounded end of the fill follows the pointer
edit("""    t = av_clipd((double)(x - bar.x) / FFMAX(bar.w, 1), 0.0, 1.0);
    ui_pb_vol_set(is,""",
"""    t = av_clipd((double)(x - bar.x - bar.h / 2) / FFMAX(bar.w - bar.h, 1), 0.0, 1.0);     /* v105b */
    ui_pb_vol_set(is,""", "bar click maths")

# 6. drawing the bar
edit("""    bar.h = hot ? 8 : 6;
    bar.y = cy - bar.h / 2;
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 45);
    ui_pill(&bar);
    fill = bar;
    fill.w = vol > 0 ? FFMAX((int)(bar.w * vol / (double)SDL_MIX_MAXVOLUME), bar.h) : 0;
    SDL_SetRenderDrawColor(renderer, vr, vg, vb, hot ? 235 : 200);
    if (fill.w > 0)
        ui_pill(&fill);
}""",
"""    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 45);
    ui_pill(&bar);
    fill = bar;                                 /* v105b: from a round dot (quietest) to the whole bar */
    fill.w = vol > 0 ? bar.h + (int)((bar.w - bar.h) * vol / (double)SDL_MIX_MAXVOLUME) : 0;
    SDL_SetRenderDrawColor(renderer, vr, vg, vb, hot ? 235 : 200);
    if (fill.w > 0)
        ui_pill(&fill);

    {                                           /* v105b: A-B loop and Screenshot */
        int ab = ui_ab_mine(is) ? ui_ab_state : 0, k;

        for (k = 0; k < 2; k++) {
            SDL_Rect q = ui_pb_extra_rect(r, k);
            int x;

            if (!q.w)
                continue;
            hot = ui_pf_in(&q, mx, my);
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 22);
            ui_pill(&q);
            if (hot)
                ui_tip(&q, k ? "Screenshot" : ab == 2 ? "Clear A-B loop" : ab == 1 ? "A-B loop: set B" : "A-B loop: set A");
            x = q.x + (q.w - 26) / 2 + ui_bnudge(UI_BN_PB2 + k, hot);
            if (k) {
                ui_icon(UI_IC_CAMERA, x, cy, 26, 245, 245, 245, hot ? 255 : 210);
            } else {
                ui_icon(UI_IC_AB_A, x, cy, 26, ab ? vr : 245, ab ? vg : 245, ab ? vb : 245, ab || hot ? 255 : 210);
                ui_icon(UI_IC_AB_B, x, cy, 26, ab == 2 ? vr : 245, ab == 2 ? vg : 245, ab == 2 ? vb : 245,
                        ab == 2 ? 255 : ab == 1 ? 110 : hot ? 255 : 210);
            }
        }
    }
}""", "bar and buttons drawing")

# 7. clicks
edit("""            ui_pb_trans_geom(&r, &rep, &shu, &spk, &bar);
            if (ui_pf_in(&rep, x, y)) {""",
"""            SDL_Rect abr = ui_pb_extra_rect(&r, 0), shr = ui_pb_extra_rect(&r, 1);     /* v105b */

            ui_pb_trans_geom(&r, &rep, &shu, &spk, &bar);
            if (abr.w && ui_pf_in(&abr, x, y)) {
                ui_ab_click(is);
            } else if (shr.w && ui_pf_in(&shr, x, y)) {
                ui_screenshot(is);
            } else if (ui_pf_in(&rep, x, y)) {""", "button clicks")

# 8. the old rows' drawing and clicks are dead now
a = src.find("        case UI_PB_ABLOOP:\n        case UI_PB_SHOT: {")
b = src.find("        case UI_PB_EQNORM:", a) if a >= 0 else -1
edit(src[a:b] if a >= 0 and b > a else "\0", "", "old row drawing")
edit("""        case UI_PB_ABLOOP:
            ui_ab_click(cur_tab->is);
            break;
        case UI_PB_SHOT:
            ui_screenshot(cur_tab->is);
            break;
""", "", "old row clicks")

if fail:
    sys.exit("v105b NOT applied, nothing written:\n  " + "\n  ".join(fail))
open(PATH, "w", encoding="utf-8").write(src)
print("v105b applied")
