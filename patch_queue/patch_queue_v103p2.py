#!/usr/bin/env python3
# v103p2: hover nudges instead of highlight boxes, tooltips, one glass for every menu, panel and card. Run from ~/build/ffmpeg-6.1.1
import sys
F = "fftools/ffplay.c"
src = open(F, encoding="utf-8").read()
if "ui_bnudge" in src:
    sys.exit("Already applied")
if "ui_un_draw" not in src:
    sys.exit("This needs v103p (rev 2) first")
n = 0

def patch(name, old, new, count=1):
    global src, n
    if src.count(old) != count:
        sys.exit("FAILED (nothing written): %s, found %d, wanted %d" % (name, src.count(old), count))
    src = src.replace(old, new)
    n += 1
    print("ok:", name)

# ---------------- shared helpers ----------------
patch("declarations", "static void ui_tx_menu_draw(void);         /* v103o */\n", r'''static void ui_tx_menu_draw(void);         /* v103o */
static void ui_tip_draw(void);             /* v103p2 */
''')

patch("helpers", "#define UI_PREF_ROW ui_pr_row   /* height of one row", r'''/* v103p2: the nudge of buttons and chips (rows move UI_PREF_NUDGE px; small things move less). One number for each button. */
#define UI_BTN_NUDGE 3
enum { UI_BN_TB = 0, UI_BN_TAB = 8, UI_BN_PLUS = 104, UI_BN_HOME, UI_BN_PB, UI_BN_BAR = 110, UI_BN_EQ = 150, UI_BN_CP = 170,
       UI_BN_PS = 174, UI_BN_BE = 176, UI_BN_PK = 240, UI_BN_FL = 256, UI_BN_N = 264 };

static int ui_bnudge(int id, int hot)
{
    static double v[UI_BN_N];
    static int64_t last[UI_BN_N];
    int moving = 0;
    double e, dt;

    if (id < 0 || id >= UI_BN_N)
        return 0;
    dt = ui_nud_dt(&last[id]);
    e = ui_pop_step(&v[id], hot, dt, &moving);
    if (moving)
        ui_nud_anim = 1;
    return (int)(UI_BTN_NUDGE * e + 0.5);
}

/* v103p2: tooltips. A button says its name while the mouse is on it; ui_tip_draw (before the picture is shown) writes it
   under the button after a short rest. Plain text with a soft shadow, no box. */
#define UI_TIP_WAIT 500000
#define UI_TIP_PX 13
#define UI_TIP_GAP 12
static char ui_tip_text[48];
static SDL_Rect ui_tip_rect;
static int64_t ui_tip_t0 = 0;
static int ui_tip_seen = 0;

static void ui_tip(const SDL_Rect *r, const char *s)
{
    if (strcmp(s, ui_tip_text) || r->x != ui_tip_rect.x || r->y != ui_tip_rect.y) {
        av_strlcpy(ui_tip_text, s, sizeof(ui_tip_text));
        ui_tip_t0 = av_gettime_relative();
    }
    ui_tip_rect = *r;
    ui_tip_seen = 1;
}

#define UI_PREF_ROW ui_pr_row   /* height of one row''')

patch("panel fade var", "/* A soft shadow under a panel: a few rounded shapes, each a little bigger and fainter */\n", r'''static double ui_panel_fade = 1.0;          /* v103p2: below 1 while the tab menu fades out */

/* A soft shadow under a panel: a few rounded shapes, each a little bigger and fainter */
''')
patch("shadow fade", "        SDL_SetRenderDrawColor(renderer, 0, 0, 0, 7);\n        ui_rr_fill(&e, r + i * 3);", "        SDL_SetRenderDrawColor(renderer, 0, 0, 0, (int)(7 * ui_panel_fade));\n        ui_rr_fill(&e, r + i * 3);")
patch("haze fade", "        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 3);\n        ui_rr_fill(&e, r + i * 2);", "        SDL_SetRenderDrawColor(renderer, 255, 255, 255, (int)(3 * ui_panel_fade));\n        ui_rr_fill(&e, r + i * 2);")
patch("solid fade", "        SDL_SetRenderDrawColor(renderer, fr, fg, fb, 255);\n        ui_rr_fill(t, r);\n        ui_ink_dark = ui_solid_light", "        SDL_SetRenderDrawColor(renderer, fr, fg, fb, (int)(255 * ui_panel_fade));\n        ui_rr_fill(t, r);\n        ui_ink_dark = ui_solid_light")

# ---------------- one glass for every menu and card ----------------
for who, text in (("resume", "Resume"), ("undo", "Undo")):
    old = "    ui_shadow(&card, 26);" + ("                       /* a dark card of its own: it does not need the blurred picture the glass needs */\n" if who == "resume" else "\n") + "    SDL_SetRenderDrawColor(renderer, 12, 14, 18, 225);\n    ui_rr_fill(&card, (int)(26 * ui_round_k() + 0.5));\n"
    patch(who + " card glass", old, "    ui_glass(&card, 26);                        /* v103p2: the same glass as the menus */\n    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);\n")
    old = '    ui_label_c(yes.x + yes.w / 2, yes.y + yes.h / 2, "%s", 16, ink, ink, ink, 255);\n' % text
    patch(who + " button ink", old, '    {                                           /* v103p2: the button keeps its own ink on a light Solid card */\n        int dk = ui_ink_dark;\n\n        ui_ink_dark = 0;\n    ' + old.lstrip().join(["    ", ""]) + '        ui_ink_dark = dk;\n    }\n')

patch("text menu glass", """    for (i = 3; i >= 1; i--) {
        SDL_Rect e = { r.x - i * 2, r.y - i * 2 + 4, r.w + i * 4, r.h + i * 4 };

        SDL_SetRenderDrawColor(renderer, 0, 0, 0, 16);
        if (!ui_aa_round(&e, 14.0 * ui_round_k() + i * 2, 2.0))
            SDL_RenderFillRect(renderer, &e);
    }
    SDL_SetRenderDrawColor(renderer, 28, 31, 39, 246);
    if (!ui_aa_round(&r, 14.0 * ui_round_k(), 2.0))
        SDL_RenderFillRect(renderer, &r);
""", """    ui_glass(&r, 16);                           /* v103p2 */
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
""")

patch("tab menu glass", """    SDL_SetRenderDrawColor(renderer, 18, 18, 22, (int)(238 * f));
    ui_tab_card(&r);
""", """    {                                           /* v103p2: the same glass as the other menus, fading with f */
        int dk = ui_ink_dark;

        ui_panel_fade = ui_lg_fade = f;
        ui_glass_scene(&r, 16);
        ui_panel_fade = ui_lg_fade = 1.0;
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        ui_ink_dark = cfg_solid ? ui_solid_ink() : dk;
    }
""")
patch("tab menu no row fill", """        if (on) {                               /* the row under the mouse: a soft rounded fill */
            SDL_Rect hb = { r.x + 6, ry + 2, r.w - 12, UI_TCM_ROW - 4 };

            SDL_SetRenderDrawColor(renderer, 255, 255, 255, (int)(24 * f));
            ui_pill(&hb);
        }
""", "")

# the glass needs a fresh blurred picture whenever a card or menu is up
patch("blur for idle cards", "if (!cfg_solid && (is || ui_prefs_open || ui_q_open || ui_info_open || ui_pk_open))", "if (!cfg_solid && (is || ui_prefs_open || ui_q_open || ui_info_open || ui_pk_open || ui_glass_wanted()))")
patch("scene for cards", "|| ui_tv_on(is);      /* v76: the floating glass needs the picture as a texture */", "|| ui_tv_on(is) ||      /* v76: the floating glass needs the picture as a texture */\n                             (!cfg_solid && (ui_rp_on(is) || ui_glass_wanted()));")
patch("glass wanted decl", "static void ui_glass_frame(VideoState *is)\n{", "static int ui_glass_wanted(void);            /* v103p2 */\nstatic int ui_rp_on(VideoState *is);\n\nstatic void ui_glass_frame(VideoState *is)\n{")

# ---------------- title bar and tabs ----------------
patch("title glow", """    if (ui_tb_hover)                            /* a soft round highlight under the button the mouse is over */
        ui_fan(ui_tb_hover == 1 ? cx1 : ui_tb_hover == 5 ? cx2 - (ui_tb_nbtn() - 1) * UI_TB_BTN : ui_tb_hover == 4 ? cx2 - (cfg_tabs ? 1 : 2) * UI_TB_BTN : ui_tb_hover == 3 ? cx2 - UI_TB_BTN : cx2, cy, 12, 0,
               6.28318531, 28, 255, 255, 255, 40);
""", """    {                                           /* v103p2: names on hover */
        int tbx = ui_tb_hover == 1 ? cx1 : ui_tb_hover == 2 ? cx2 : ui_tb_hover == 5 ? cx2 - (ui_tb_nbtn() - 1) * UI_TB_BTN :
                  ui_tb_hover == 4 ? cx2 - (cfg_tabs ? 1 : 2) * UI_TB_BTN : cx2 - UI_TB_BTN;
        SDL_Rect tr = { tbx - 13, cy - 13, 26, 26 };

        if (ui_tb_hover >= 1 && ui_tb_hover <= 5)
            ui_tip(&tr, ui_tb_hover == 1 ? "Close" : ui_tb_hover == 2 ? "Full screen" : ui_tb_hover == 3 ? "Picture in picture" :
                        ui_tb_hover == 4 ? "Preferences" : "Theme");
    }
""")
patch("title close", """    ui_tb_line(cx1 - 5, cy - 5, cx1 + 5, cy + 5, 1.8);
    ui_tb_line(cx1 - 5, cy + 5, cx1 + 5, cy - 5, 1.8);
""", """    cx1 += ui_bnudge(UI_BN_TB + 1, ui_tb_hover == 1);     /* v103p2 */
    ui_tb_line(cx1 - 5, cy - 5, cx1 + 5, cy + 5, 1.8);
    ui_tb_line(cx1 - 5, cy + 5, cx1 + 5, cy - 5, 1.8);
""")
a = src.index("    for (sx = -1; sx <= 1; sx += 2)\n        for (sy = -1; sy <= 1; sy += 2) {\n            if (!is_full_screen) {              /* four corners")
b = src.index("    ui_icon(UI_IC_GEAR, cx2 -", a)
blk = src[a:b]
new = "    {                                           /* v103p2 */\n        int fx = cx2 + ui_bnudge(UI_BN_TB + 2, ui_tb_hover == 2);\n\n" + blk.replace("cx2 + sx", "fx + sx") + "    }\n"
patch("title full screen", blk, new)
patch("title gear", "ui_icon(UI_IC_GEAR, cx2 - (cfg_tabs ? 1 : 2) * UI_TB_BTN - 8, cy,", "ui_icon(UI_IC_GEAR, cx2 - (cfg_tabs ? 1 : 2) * UI_TB_BTN - 8 + ui_bnudge(UI_BN_TB + 4, ui_tb_hover == 4), cy,")
patch("title theme", "ui_icon(UI_IC_THEME, cx2 - (ui_tb_nbtn() - 1) * UI_TB_BTN - 8, cy,", "ui_icon(UI_IC_THEME, cx2 - (ui_tb_nbtn() - 1) * UI_TB_BTN - 8 + ui_bnudge(UI_BN_TB + 5, ui_tb_hover == 5), cy,")
patch("title classic pip", "        int px = cx2 - UI_TB_BTN;\n        SDL_Rect corner;\n", "        int px = cx2 - UI_TB_BTN + ui_bnudge(UI_BN_TB + 3, ui_tb_hover == 3);\n        SDL_Rect corner;\n")

patch("tab speaker", """                if (hk)
                    ui_fan(tx + 16, cy, 11, 0, 6.28318531, 24, 255, 255, 255, 40);
                ui_vol_anim(tx + 15, cy,""", """                if (hk) {
                    SDL_Rect tr = { tx + 5, cy - 11, 22, 22 };

                    ui_tip(&tr, tt->is->muted ? "Unmute tab" : "Mute tab");
                }
                ui_vol_anim(tx + 15 + ui_bnudge(UI_BN_TAB + (i & 31) * 3, hk), cy,""")
patch("tab pip", """                if (hp)
                    ui_fan(cxp, cy, 11, 0, 6.28318531, 24, 255, 255, 255, 40);
""", """                if (hp) {
                    SDL_Rect tr = { cxp - 11, cy - 11, 22, 22 };

                    ui_tip(&tr, tt->pip_win ? "Back from PiP" : "PiP");
                }
                cxp += ui_bnudge(UI_BN_TAB + (i & 31) * 3 + 1, hp);
""")
patch("tab cross", """            if (over && kind == 2)
                ui_fan(cx, cy, 9, 0, 6.28318531, 24, 255, 255, 255, 40);
""", """            if (over && kind == 2) {
                SDL_Rect tr = { cx - 9, cy - 9, 18, 18 };

                ui_tip(&tr, "Close tab");
            }
            cx += ui_bnudge(UI_BN_TAB + (i & 31) * 3 + 2, over && kind == 2);
""")
patch("plus", """        if (kind == 3)
            ui_fan(px, cy, 11, 0, 6.28318531, 24, 255, 255, 255, 40);
""", """        if (kind == 3) {
            SDL_Rect tr = { px - 11, cy - 11, 22, 22 };

            ui_tip(&tr, "New tab");
        }
        px += ui_bnudge(UI_BN_PLUS, kind == 3);
""")
patch("home", """        if (kind == 4 && can)
            ui_fan(hx, cy, 12, 0, 6.28318531, 24, 255, 255, 255, 40);
""", """        if (kind == 4 && can) {
            SDL_Rect tr = { hx - 11, cy - 11, 22, 22 };

            ui_tip(&tr, "Home");
        }
        hx += ui_bnudge(UI_BN_HOME, kind == 4 && can);
""")

# ---------------- Playback panel ----------------
patch("pb repeat", """    SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 46 : 22);
    ui_pill(&rep);
    c = rep.x + rep.w / 2;
""", """    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 22);
    ui_pill(&rep);
    if (hot)
        ui_tip(&rep, "Repeat");
    c = rep.x + rep.w / 2 + ui_bnudge(UI_BN_PB, hot);
""")
patch("pb shuffle", """    SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 46 : 22);
    ui_pill(&shu);
    c = shu.x + shu.w / 2;
""", """    SDL_SetRenderDrawColor(renderer, 255, 255, 255, 22);
    ui_pill(&shu);
    if (hot)
        ui_tip(&shu, "Shuffle");
    c = shu.x + shu.w / 2 + ui_bnudge(UI_BN_PB + 1, hot);
""")
patch("pb pip chip", """        SDL_SetRenderDrawColor(renderer, 255, 255, 255, can ? (hot ? 46 : 22) : 12);        /* v101za: the same chip as Repeat and Shuffle */
        ui_pill(&pp);
""", """        SDL_SetRenderDrawColor(renderer, 255, 255, 255, can ? 22 : 12);        /* v101za: the same chip as Repeat and Shuffle */
        ui_pill(&pp);
        if (hot)
            ui_tip(&pp, lit ? "Back from PiP" : "PiP");
        pp.x += ui_bnudge(UI_BN_PB + 2, hot);
""")
patch("pb speaker", "    ui_vol_anim(spk.x + 17, cy, 1.2,", "    if (hot)\n        ui_tip(&spk, is->muted ? \"Unmute\" : \"Mute\");\n    ui_vol_anim(spk.x + 17 + ui_bnudge(UI_BN_PB + 3, hot), cy, 1.2,")

fill = "    if (hot) {\n        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 22);\n        ui_pill(&b);\n    }\n"
patch("pb rows no fill", fill, "", 3)
patch("pb pick no fill", "    if (hot && idx != -2) {\n        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 22);\n        ui_pill(&b);\n    }\n", "")
patch("pb track b", "    int cy = r->y + r->h / 2;\n    SDL_Rect b = { r->x + 10, r->y + 3, r->w - 20, r->h - 6 };\n\n    if (type == UI_PB_SUB", "    int cy = r->y + r->h / 2;\n\n    if (type == UI_PB_SUB")
patch("pb extra b", "    SDL_Rect b = { r->x + 10, r->y + 3, r->w - 20, r->h - 6 }, mn, pl, sw, kn;", "    SDL_Rect mn, pl, sw, kn;")
patch("pb style b", "    int cy = r->y + r->h / 2, i, cr, cg, cb;\n    SDL_Rect b = { r->x + 10, r->y + 3, r->w - 20, r->h - 6 };\n", "    int cy = r->y + r->h / 2, i, cr, cg, cb;\n")
patch("pb pick b", "    SDL_Rect b = { r->x + 10, r->y + 3, r->w - 20, r->h - 6 }, dot = { r->x + 18,", "    SDL_Rect dot = { r->x + 18,")

# ---------------- control bar ----------------
patch("bar nudge and tips", """        if (!pl[i].shown)
            continue;
        SDL_SetRenderDrawColor(renderer, 235, 235, 235, a);
        switch (pl[i].el.type) {""", """        if (!pl[i].shown)
            continue;
        {                                       /* v103p2: the name on hover, and the nudge of what can be clicked */
            int t = pl[i].el.type;
            const char *tip = t == UB_PREV ? "Previous" : t == UB_NEXT ? "Next" : t == UB_PLAY ? (is->paused ? "Play" : "Pause") :
                              t == UB_SHUFFLE ? "Shuffle" : t == UB_REPEAT ? "Repeat" : t == UB_MUTE ? (is->muted ? "Unmute" : "Mute") : NULL;

            if (tip && hot) {
                SDL_Rect tr = { r->x, cy - 12, r->w, 24 };     /* r has no height of its own */

                ui_tip(&tr, tip);
            }
            if (tip || t == UB_SKIP)
                c += ui_bnudge(UI_BN_BAR + (i % 40), hot);
        }
        SDL_SetRenderDrawColor(renderer, 235, 235, 235, a);
        switch (pl[i].el.type) {""")
patch("bar skip chip", """            SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 46 : 22);
            ui_pill(&b);
            ui_bar_skip_label(""", """            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 22);
            ui_pill(&b);
            ui_bar_skip_label(""")

# ---------------- equaliser, colour picker, Preferences ----------------
patch("eq presets", """            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, hot ? 150 : 120);
        else
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 48 : 22);""", """            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, 120);
        else
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 22);""")
patch("eq preset nudge", "        ui_label(pill.x + (pill.w - ui_text_width(name, 16)) / 2, cy, name, 16,", "        ui_label(pill.x + (pill.w - ui_text_width(name, 16)) / 2 + ui_bnudge(UI_BN_EQ + (k & 15), hot), cy, name, 16,")
patch("picker style tabs", """        } else if (hot) {
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 26);
            ui_pill(&G.tg[i]);
        }
        ui_label_c(G.tg[i].x + G.tg[i].w / 2,""", """        }
        ui_label_c(G.tg[i].x + G.tg[i].w / 2 + ui_bnudge(UI_BN_CP + i, hot && !on),""")
patch("follow fill", "SDL_SetRenderDrawColor(renderer, 255, 255, 255, hot ? 34 : 22);\n        ui_pill(&G.fol);", "SDL_SetRenderDrawColor(renderer, 255, 255, 255, 22);\n        ui_pill(&G.fol);")
patch("follow nudge", 'ui_label_c(G.fol.x + G.fol.w / 2, G.fol.y', 'ui_label_c(G.fol.x + G.fol.w / 2 + ui_bnudge(UI_BN_CP + 3, hot), G.fol.y')
patch("category fill", """        } else if (hot) {
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 22);
            ui_pill(&r);
        }
""", """        }
""")
patch("prefs search x", """        if (hot) {
            SDL_Rect xr = { xb.x + 3, xb.y + 3, xb.w - 6, xb.h - 6 };

            SDL_SetRenderDrawColor(renderer, 255, 255, 255, xa / 6);
            ui_pill(&xr);
        }
        ui_icon(UI_IC_X, xb.x + (xb.w - 14) / 2,""", """        if (hot)
            ui_tip(&xb, "Close search");
        ui_icon(UI_IC_X, xb.x + (xb.w - 14) / 2 + ui_bnudge(UI_BN_PS, hot),""")
patch("prefs search glass", "    ui_icon(UI_IC_SEARCH, box.x + (box.h - 16) / 2, cy,", """    {                                           /* v103p2: the closed pill is a button */
        int hot = !on && ui_pf_in(&box, ui_prefs_mx, ui_prefs_my);

        if (hot)
            ui_tip(&box, "Search");
        box.x += ui_bnudge(UI_BN_PS + 1, hot);
    }
    ui_icon(UI_IC_SEARCH, box.x + (box.h - 16) / 2, cy,""")
patch("plain pill", "    SDL_SetRenderDrawColor(renderer, hot ? 44 : 26, hot ? 48 : 29, hot ? 58 : 36, 235);\n    ui_pill(t);", "    (void)hot;                                  /* v103p2: no change of the pill; its content nudges */\n    SDL_SetRenderDrawColor(renderer, 26, 29, 36, 235);\n    ui_pill(t);")

# control bar editor
patch("be chip", """static void ui_be_chip(const SDL_Rect *r, const char *lab, int style, int hot, int alpha)
{
    int a = style == 2 ? (hot ? 46 : 26) : style == 1 ? 110 : style == 3 ? 160 : (hot ? 85 : 60);
""", """static void ui_be_chip(const SDL_Rect *r, const char *lab, int style, int nud, int alpha)
{
    int a = style == 2 ? 26 : style == 1 ? 110 : style == 3 ? 160 : 60;     /* v103p2: the mouse nudges, it does not light the chip */
""")
patch("be chip label", "    ui_label_c(r->x + r->w / 2, r->y + r->h / 2, lab, 14, 245, 245, 245, alpha);\n}", "    ui_label_c(r->x + r->w / 2 + nud, r->y + r->h / 2, lab, 14, 245, 245, 245, alpha);\n}")
patch("be face", """static void ui_be_face_chip(const SDL_Rect *r, const UiBarEl *e, int style, int hot, int alpha)
{
    int c = r->x + r->w / 2,""", """static void ui_be_face_chip(const SDL_Rect *r, const UiBarEl *e, int style, int nud, int alpha)
{
    int c = r->x + r->w / 2 + nud,""")
patch("be face call", '    ui_be_chip(r, t ? t : "", style, hot, alpha);', '    ui_be_chip(r, t ? t : "", style, nud, alpha);')
patch("be face bars", "        s.x = r->x + 8;\n        s.w = r->w - 16;", "        s.x = r->x + 8 + nud;\n        s.w = r->w - 16;")
patch("be bar nudge", "el[i].type == UB_SEEK ? 1 : 0, !ui_be_drag && ui_pf_in(&G.bc[i], ui_prefs_mx, ui_prefs_my),", "el[i].type == UB_SEEK ? 1 : 0, ui_bnudge(UI_BN_BE + (i % 32), !ui_be_drag && ui_pf_in(&G.bc[i], ui_prefs_mx, ui_prefs_my)),")
patch("be tray nudge", "&G.te[i], 2, !ui_be_drag && ui_pf_in(&G.tc[i], ui_prefs_mx, ui_prefs_my), 255);", "&G.te[i], 2, ui_bnudge(UI_BN_BE + 32 + (i % 24), !ui_be_drag && ui_pf_in(&G.tc[i], ui_prefs_mx, ui_prefs_my)), 255);")
for i, (nm, lab, px) in enumerate((("minus", '"-"', 16), ("plus", '"+"', 16), ("reset", '"Reset bar"', 14))):
    patch("be %s fill" % nm, "SDL_SetRenderDrawColor(renderer, 255, 255, 255, ui_pf_in(&G.%s, ui_prefs_mx, ui_prefs_my) ? 46 : 26);" % nm, "SDL_SetRenderDrawColor(renderer, 255, 255, 255, 26);")
    patch("be %s nudge" % nm, "ui_label_c(G.%s.x + G.%s.w / 2, G.%s.y + G.%s.h / 2, %s," % (nm, nm, nm, nm, lab), "ui_label_c(G.%s.x + G.%s.w / 2 + ui_bnudge(UI_BN_BE + %d, ui_pf_in(&G.%s, ui_prefs_mx, ui_prefs_my)), G.%s.y + G.%s.h / 2, %s," % (nm, nm, 57 + i, nm, nm, nm, lab))

# ---------------- file picker ----------------
patch("picker menu fill", """        if (i == ui_pk_cm_hot) {
            SDL_SetRenderDrawColor(renderer, 255, 255, 255, 34);
            ui_pill(&row);
        }
""", "")
if "row" not in src[src.index("    for (i = 0; i < ui_pk_cm_n; i++) {\n        SDL_Rect row"):][:900].split("\n", 2)[2]:
    patch("picker menu row var", "        SDL_Rect row = { r.x + 6, r.y + 6 + i * 36, r.w - 12, 34 };\n", "")
patch("tree fill", """            if (on || i == ui_pk_hnode) {
                SDL_SetRenderDrawColor(renderer, on ? ar : 255, on ? ag : 255, on ? ab : 255, on ? 90 : 28);""", """            if (on) {                           /* v103p2: only the folder that is open is filled */
                SDL_SetRenderDrawColor(renderer, ar, ag, ab, 90);""")
patch("picker button fill", "SDL_SetRenderDrawColor(renderer, 255, 255, 255, !enabled ? 14 : hot ? 60 : 30);\n    ui_pill(r);\n", """SDL_SetRenderDrawColor(renderer, 255, 255, 255, !enabled ? 14 : 30);
    ui_pill(r);
    {                                           /* v103p2: the label nudges */
        static SDL_Rect nr;

        nr = *r;
        nr.x += ui_bnudge(UI_BN_PK + 8 + (primary ? 1 : 0), hot && enabled);
        r = &nr;
    }
""")
patch("picker icon button", """    } else if (hot && alpha > 120) {
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 32);
        ui_pill(r);
    }
    ui_icon(icon, r->x + (r->w - 20) / 2,""", """    }
    hot = hot && alpha > 120;                   /* v103p2: a name and a nudge, no glow */
    if (hot)
        ui_tip(r, icon == UI_IC_ARW_L ? "Back" : icon == UI_IC_ARW_R ? "Forward" : "Up");
    ui_icon(icon, r->x + (r->w - 20) / 2 + ui_bnudge(UI_BN_PK + (icon == UI_IC_ARW_L ? 0 : icon == UI_IC_ARW_R ? 1 : 2), hot),""")
patch("picker sort", "        ui_label(L.sortb.x + 16, L.sortb.y", "        ui_label(L.sortb.x + 16 + ui_bnudge(UI_BN_PK + 3, shot), L.sortb.y")
patch("picker view", "        ui_icon(ui_pk_grid ? UI_IC_LIST : UI_IC_GRID, L.gridb.x + (L.gridb.w - 20) / 2,", """        if (ui_pk_hbtn == 24)
            ui_tip(&L.gridb, ui_pk_grid ? "List view" : "Grid view");
        ui_icon(ui_pk_grid ? UI_IC_LIST : UI_IC_GRID, L.gridb.x + (L.gridb.w - 20) / 2 + ui_bnudge(UI_BN_PK + 4, ui_pk_hbtn == 24),""")
patch("picker search", "        ui_icon(UI_IC_SEARCH, L.sbox.x + (L.sxb.w - 20) / 2, cyb,", """        if (!sopen && ui_pk_hbtn == 25)
            ui_tip(&L.sbox, "Search");
        ui_icon(UI_IC_SEARCH, L.sbox.x + (L.sxb.w - 20) / 2 + ui_bnudge(UI_BN_PK + 5, !sopen && ui_pk_hbtn == 25), cyb,""")
patch("picker search x", """            if (xhot) {
                SDL_Rect xr = { L.sxb.x + 3, L.sxb.y + 3, L.sxb.w - 6, L.sxb.h - 6 };

                SDL_SetRenderDrawColor(renderer, 255, 255, 255, xa / 6);
                ui_pill(&xr);
            }
            ui_icon(UI_IC_X, L.sxb.x + (L.sxb.w - 14) / 2,""", """            if (xhot)
                ui_tip(&L.sxb, "Close search");
            ui_icon(UI_IC_X, L.sxb.x + (L.sxb.w - 14) / 2 + ui_bnudge(UI_BN_PK + 6, xhot),""")
patch("picker close", "    ui_icon(UI_IC_X, L.closeb.x + (L.closeb.w - 20) / 2,", """    if (ui_pk_hbtn == 26)
        ui_tip(&L.closeb, "Close");
    ui_icon(UI_IC_X, L.closeb.x + (L.closeb.w - 20) / 2 + ui_bnudge(UI_BN_PK + 7, ui_pk_hbtn == 26),""")

# ---------------- floating buttons over the tiles ----------------
patch("tile buttons", """                ui_float_glass(bt, fb, al, hot);        /* v76 */
                if (!bk) {""", """                ui_float_glass(bt, fb, al, 0);          /* v76; v103p2: the veil stays as it is, the icon nudges */
                if (hot)
                    ui_tip(bt, bk ? "Tile size" : cfg_tv_list ? "Grid view" : "List view");
                nr = *bt;
                nr.x += ui_bnudge(UI_BN_FL + bk, hot);
                bt = &nr;
                if (!bk) {""")
patch("tile x", """            ui_float_glass(&ui_tv_xbtn, fb, al, hotx);
            ui_icon(UI_IC_X, ui_tv_xbtn.x + (ui_tv_xbtn.w - gx) / 2,""", """            ui_float_glass(&ui_tv_xbtn, fb, al, 0);
            if (hotx)
                ui_tip(&ui_tv_xbtn, "Close search");
            ui_icon(UI_IC_X, ui_tv_xbtn.x + (ui_tv_xbtn.w - gx) / 2 + ui_bnudge(UI_BN_FL + 2, hotx),""")

patch("tile button copy", "int hot = ui_hov_x >= bt->x && ui_hov_x < bt->x + bt->w && ui_hov_y >= bt->y && ui_hov_y < bt->y + bt->h;\n", "int hot = ui_hov_x >= bt->x && ui_hov_x < bt->x + bt->w && ui_hov_y >= bt->y && ui_hov_y < bt->y + bt->h;\n                SDL_Rect nr;\n")

# ---------------- drawing the tooltip (needs the menu flags, so it comes late) ----------------
patch("tip draw", "static void ui_titlebar_draw(VideoState *is)\n{", r'''/* v103p2: the blurred picture is wanted: a card or a floating menu is up */
static int ui_glass_wanted(void)
{
    return ui_apl_busy() || ui_tcm_pos >= 0 || ui_txm >= 0;     /* ui_apl_busy covers the undo card too */
}

static void ui_tip_draw(void)
{
    int ww, wh, x, y, tw, ink = ui_ink_dark;
    double fade = ui_fade;
    int64_t now = av_gettime_relative();

    if (!ui_tip_seen) {
        ui_tip_text[0] = 0;
        return;
    }
    ui_tip_seen = 0;
    if (!cur_tab->window || SDL_GetMouseFocus() != cur_tab->window || cursor_hidden ||
        ui_menu_open || ui_ctx_open || ui_tvc_open || ui_tvp_open || ui_txm >= 0 || ui_apl_open)
        return;
    if (SDL_GetMouseState(NULL, NULL)) {        /* a button is held: start again */
        ui_tip_t0 = now;
        return;
    }
    if (now - ui_tip_t0 < UI_TIP_WAIT) {
        ui_nud_anim = 1;                        /* keep drawing until it is time */
        return;
    }
    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    tw = ui_text_width(ui_tip_text, UI_TIP_PX);
    x = av_clip(ui_tip_rect.x + (ui_tip_rect.w - tw) / 2, 6, FFMAX(ww - tw - 6, 6));
    y = ui_tip_rect.y + ui_tip_rect.h + UI_TIP_GAP;
    if (y > wh - 12)
        y = ui_tip_rect.y - UI_TIP_GAP;
    ui_fade = 1.0;
    ui_ink_dark = 0;
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_label(x + 1, y + 1, ui_tip_text, UI_TIP_PX, 0, 0, 0, 200);      /* the soft shadow that keeps it readable */
    ui_label(x, y, ui_tip_text, UI_TIP_PX, 245, 245, 245, 255);
    ui_fade = fade;
    ui_ink_dark = ink;
}

static void ui_titlebar_draw(VideoState *is)
{''')
patch("tip in present", "    ui_tx_menu_draw();                          /* v103o */\n", "    ui_tip_draw();                              /* v103p2 */\n    ui_tx_menu_draw();                          /* v103o */\n")

open(F, "w", encoding="utf-8").write(src)
print("Done: %d edits" % n)
