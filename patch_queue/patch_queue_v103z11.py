#!/usr/bin/env python3
"""v103z11: Preferences cards after the hand sketches, one selected style, fades at the scroll edges.
Run from ~/build/ffmpeg-6.1.1, on top of v103z10. Nothing is written unless every edit fits."""
import sys

PATH = "fftools/ffplay.c"
src = open(PATH, encoding="utf-8").read()
if "v103z11" in src:
    print("Already applied (v103z11): nothing changed.")
    sys.exit(0)
if "v103z10" not in src:
    sys.exit("v103z10 is not applied yet: apply it first. Nothing was written.")

count = 0

def edit(name, old, new):
    global src, count
    n = src.count(old)
    if n != 1:
        sys.exit("FAILED at '%s': anchor found %d times. Nothing was written." % (name, n))
    src = src.replace(old, new)
    count += 1
    print("ok  " + name)

def between(start, end):
    a = src.find(start)
    b = src.find(end, a)
    if a < 0 or b < 0:
        sys.exit("FAILED: block '%s' not found. Nothing was written." % start)
    return src[a:b]

edit("tile height",
"#define UI_PG_TILE_H 88         /* height of a tile */",
"#define UI_PG_TILE_H 96         /* height of a tile */\n#define UI_SEL_A 120            /* v103z11: the one \"selected\" fill: the accent colour, this strong */\n#define UI_HIDE_ICON 76         /* v103z11: the icon box of the auto-hide card */")

edit("switch cards",
between("    if (ui_pg_tiles_on()) {                     /* v103u: the tiles */",
        "    if (ui_pg_tiles_on()) {                     /* v103z6: the two large cards */"),
r"""    if (ui_pg_tiles_on()) {                     /* v103z11: title, switch and state on the left, a large icon on the right */
        static double kn[UI_PG_TILES];
        static int kn_set;
        static const int icon[UI_PG_TILES] = { UI_IC_EXPAND, UI_IC_GRID, UI_IC_HOME };
        static const char *const name[UI_PG_TILES] = { "Start in fullscreen", "Layout", "Home button" };
        int t, radius = (int)(18 * ui_round_k() + 0.5);

        for (t = 0; t < UI_PG_TILES; t++) {
            SDL_Rect r = ui_pg_tile(&view, t), sw, knob;
            int on = t == 0 ? cfg_fullscreen : t == 1 ? cfg_tabs : cfg_home && cfg_tabs;
            int can = t != 2 || cfg_tabs;       /* the Home button needs tabs */
            int hot = can && ui_pf_in(&r, ui_prefs_mx, ui_prefs_my) && ui_prefs_my >= body.y && ui_prefs_my < body.y + body.h;
            int a = !can ? 80 : hot ? 255 : 220, px = 15, isz = r.w >= 200 ? 40 : 28;
            const char *state = t == 1 ? (on ? "Tabs" : "Classic") : on ? "On" : "Off";

            if (!kn_set)
                kn[t] = on;
            kn[t] += (on - kn[t]) * (1.0 - exp(-dt / 0.06));
            if (fabs(on - kn[t]) < 0.01)
                kn[t] = on;
            else
                ui_prefs_anim = 1;

            SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 28 : 17);
            ui_rr_fill(&r, radius);
            ui_rr_line(&r, radius, ui_flash(ui_tile_row[t]) > 0.0 ? 200 : 38);
            if (ui_flash(ui_tile_row[t]) > 0.0)
                ui_prefs_anim = 1;
            while (px > 11 && ui_text_width(name[t], px) > r.w - 14 - isz - 18)
                px--;
            ui_label(r.x + 14, r.y + 28, name[t], px, 245, 245, 245, a);

            sw.x = r.x + 14;
            sw.y = r.y + 48;
            sw.w = 54;
            sw.h = 30;
            SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
            if (on)
                SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 220);
            else
                SDL_SetRenderDrawColor(renderer, 255, 255, 255, can ? 50 : 25);
            ui_rr_fill(&sw, (int)(10 * ui_round_k() + 0.5));
            knob.w = knob.h = sw.h - 8;
            knob.x = sw.x + 4 + (int)((sw.w - 8 - knob.w) * kn[t] + 0.5);
            knob.y = sw.y + 4;
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, can ? 245 : 100);
            ui_rr_fill(&knob, (int)(7 * ui_round_k() + 0.5));
            ui_label(sw.x + sw.w + 10, sw.y + sw.h / 2, state, 15, 245, 245, 245, !can ? 80 : on ? 255 : 180);
            ui_icon(icon[t], r.x + r.w - 14 - isz, r.y + r.h / 2 + (r.w >= 200 ? 0 : -14), isz, 245, 245, 245, !can ? 60 : on ? 235 : 130);
        }
        kn_set = 1;
    }

""")

edit("auto-hide card",
between('        ui_label(a.x + 16, a.y + 22, "Auto-hide duration", 16, 245, 245, 245, 255);',
        '        ui_label(b.x + 16, b.y + 22, "Scroll action"'),
"""        ui_label(a.x + 16, a.y + 22, "Auto-hide duration", 16, 245, 245, 245, 255);
        ui_hide_geom(&view, &bx0, &bx1);
        bar.x = bx0;
        bar.w = bx1 - bx0;
        bar.h = ui_pref_drag == UI_HIDE_ROW ? 18 : 16;
        bar.y = a.y + 88 - bar.h / 2;
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 40);
        ui_pill(&bar);
        fill = bar;
        fill.w = FFMAX((int)(bar.w * av_clipd(ui_sl_t(UI_HIDE_ROW), 0.0, 1.0)), bar.h);
        SDL_SetRenderDrawColor(renderer, av_clip(cfg_bar_r + 60, 0, 255), av_clip(cfg_bar_g + 60, 0, 255),
                               av_clip(cfg_bar_b + 60, 0, 255), 230);
        ui_pill(&fill);
        ui_sl_text(UI_HIDE_ROW, value, sizeof(value));
        ui_label(bar.x + bar.w + 10, a.y + 88, value, 18, 245, 245, 245, 255);
        seg.w = seg.h = UI_HIDE_ICON;           /* the icon, in its own box on the right */
        seg.x = a.x + a.w - 14 - seg.w;
        seg.y = a.y + (a.h - seg.h) / 2;
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 18);
        ui_rr_fill(&seg, (int)(16 * ui_round_k() + 0.5));
        ui_icon(UI_IC_CLOCK, seg.x + seg.w / 2 - 19, seg.y + seg.h / 2, 38, 245, 245, 245, 220);

""")

edit("auto-hide bar ends before the value and the icon",
"""        *x0 = c.x + 16;
        *x1 = c.x + c.w - 16;""",
"""        *x0 = c.x + 16;
        *x1 = FFMAX(c.x + c.w - 14 - UI_HIDE_ICON - 56, *x0 + 60);    /* v103z11 */""")

edit("scroll action: selected style",
"""            int on = c == sel, ink = on ? 30 : 245;
""",
"""            int on = c == sel, ink = 245;
""")

edit("scroll action: fill",
"""            SDL_SetRenderDrawColor(renderer, 255, 255, 255, on ? 225 : ui_pf_in(&seg, ui_prefs_mx, ui_prefs_my) ? 40 : 18);
            ui_rr_fill(&seg, (int)(14 * ui_round_k() + 0.5));""",
"""            if (on)
                SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, UI_SEL_A);
            else
                SDL_SetRenderDrawColor(renderer, 255, 255, 255, ui_pf_in(&seg, ui_prefs_mx, ui_prefs_my) ? 40 : 18);
            ui_rr_fill(&seg, (int)(14 * ui_round_k() + 0.5));""")

edit("row choices: selected style",
"SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, gr ? 60 : 165);",
"SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, gr ? 60 : UI_SEL_A);    /* v103z11 */")

edit("category mark: fill",
"""        if (on) {
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 235);
            ui_pill(&mark);
        }
        if (on)                                 /* a dark icon on the white mark */
            ui_icon(ui_cat_ic[c], mark.x + 13, mark.y + mark.h / 2, 16, cfg_bar_r / 3, cfg_bar_g / 3, cfg_bar_b / 3, 255);""",
"""        if (on) {
            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, UI_SEL_A);    /* v103z11 */
            ui_pill(&mark);
        }
        if (on)
            ui_icon(ui_cat_ic[c], mark.x + 13, mark.y + mark.h / 2, 16, 255, 255, 255, 255);""")

edit("segments: selected style",
"SDL_SetRenderDrawColor(renderer, 255, 255, 255, i == 27 ? 80 : 225);",
"SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, UI_SEL_A);   /* v103z11 */")

edit("segments: white text",
"ui_label_c(l + w / 2, tr.y + 16, lab, 13, on ? 30 : 245, on ? 30 : 245, on ? 35 : 245, 255);",
"ui_label_c(l + w / 2, tr.y + 16, lab, 13, 245, 245, 245, 255);")

edit("row switches: same shape as the cards",
"""                ui_pill(&sw);
                dot.w = dot.h = sw.h - 4;""",
"""                ui_rr_fill(&sw, (int)(sw.h / 3 * ui_round_k() + 0.5));       /* v103z11 */
                dot.w = dot.h = sw.h - 6;""")

edit("row switches: knob",
"""                dot.x = sw.x + 2 + (int)((sw.w - sw.h) * knob[i] + 0.5);
                dot.y = sw.y + 2;
                SDL_SetRenderDrawColor(renderer, 255, 255, 255, a);
                ui_pill(&dot);""",
"""                dot.x = sw.x + 3 + (int)((sw.w - 6 - dot.w) * knob[i] + 0.5);
                dot.y = sw.y + 3;
                SDL_SetRenderDrawColor(renderer, 255, 255, 255, a);
                ui_rr_fill(&dot, (int)(dot.h / 3 * ui_round_k() + 0.5));""")

edit("edge fades",
"""    SDL_RenderSetClipRect(renderer, NULL);
    if (ui_theme_mode) {                        /* v103: title and presets */""",
"""    SDL_RenderSetClipRect(renderer, NULL);
    if (!ui_theme_mode) {                       /* v103z11: rows fade out under the header and above the bottom bar */
        int f, high = 24;

        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        for (f = 0; f < high; f++) {
            int al = 170 * (high - f) * (high - f) / (high * high);

            SDL_SetRenderDrawColor(renderer, 0, 0, 0, al);
            if (ui_pg_off > 0.5)
                SDL_RenderDrawLine(renderer, body.x + 2, body.y + f, body.x + body.w - 3, body.y + f);
            if (ui_pg_off < ui_pg_max - 0.5)
                SDL_RenderDrawLine(renderer, body.x + 2, body.y + body.h - 1 - f, body.x + body.w - 3, body.y + body.h - 1 - f);
        }
    }
    if (ui_theme_mode) {                        /* v103: title and presets */""")

open(PATH, "w", encoding="utf-8").write(src)
print("%d edits applied to %s" % (count, PATH))
