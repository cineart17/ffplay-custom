#!/usr/bin/env python3
# v114h: cleanup before UI scale: the unused Solid look is removed, and a settings value with junk after it is ignored.
# Run from ~/build/ffmpeg-6.1.1
import sys

C = "fftools/ffplay.c"
text = open(C, encoding="utf-8", errors="surrogateescape").read()
EDITS = [
(r'''/* v83: Glass or Solid, the colour picker, the page of the Preferences */
static int     cfg_light = 0;               /* v110y: the frosted glass: 0 = Dark, 1 = Light */
static int     cfg_solid = 0;               /* 0 = Glass (the blurred picture under a smoked veil), 1 = Solid (a plain fill, no blur) */
''',
 r'''/* v83: the colour picker, the page of the Preferences */
static int     cfg_light = 0;               /* v110y: the frosted glass: 0 = Dark, 1 = Light */
'''),
(r'''/* v83: Solid mode. The fill is the glass color over the dark base of the glass, as strong as the tint says (0 to 100: from a quarter
   to four fifths of the color). The text on it is light or dark by how bright the fill is. */
static void ui_solid_fill(int *r, int *g, int *b)
{
    int gr, gg, gb, m = 25 + 55 * av_clip(cfg_tint, 0, 100) / 100;

    ui_col_pick(cfg_glassc, &gr, &gg, &gb);
    *r = 20 + (gr - 20) * m / 100;
    *g = 22 + (gg - 22) * m / 100;
    *b = 28 + (gb - 28) * m / 100;
}

static int ui_solid_light(int r, int g, int b)
{
    return (299 * r + 587 * g + 114 * b) / 1000 > 150;
}

/* The ink for what is drawn on a panel that was drawn just before: dark on a light Solid fill, otherwise the usual light text */
static int ui_solid_ink(void)
{
    int fr, fg, fb;

    if (!cfg_solid)
        return 0;                               /* v110z: white text on both looks */
    ui_solid_fill(&fr, &fg, &fb);
    return ui_solid_light(fr, fg, fb);
}

''',
 r''''''),
(r'''    int ink = ui_ink_dark;

    if (cfg_solid) {                            /* v83: Solid: a plain fill, no blur, no veil */
        int fr, fg, fb;

        ui_ink_dark = 0;
        r = (int)(FFMIN(r, FFMIN(t->w, t->h) / 2) * ui_round_k() + 0.5);
        ui_solid_fill(&fr, &fg, &fb);
        ui_shadow(t, r);
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        SDL_SetRenderDrawColor(renderer, fr, fg, fb, (int)(255 * ui_panel_fade));
        ui_rr_fill(t, r);
        ui_ink_dark = ui_solid_light(fr, fg, fb);   /* what is drawn on it: dark text on a light fill (until the frame is presented) */
        return;
    }
''',
 r'''    int ink = ui_ink_dark;

'''),
(r'''    ui_ink_dark = 0;
    if (cfg_solid) {                            /* v83: Solid: a plain dark fill in a shade of the panel color (white text stays readable) */
        int fr, fg, fb;

        ui_solid_fill(&fr, &fg, &fb);
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        SDL_SetRenderDrawColor(renderer, fr * 40 / 100, fg * 40 / 100, fb * 40 / 100, 240);
        SDL_RenderFillRect(renderer, t);
    } else {
        ui_liquid(t, 0, 8, 10, 14, 75 + cfg_tint, 0);
    }
''',
 r'''    ui_ink_dark = 0;
    ui_liquid(t, 0, 8, 10, 14, 75 + cfg_tint, 0);
'''),
(r'''    int ink = ui_ink_dark, gr, gg, gb;

    fb = cfg_solid ? NULL : ui_float_blur(t->y + t->h + 24);
    if (!fb) {
        ui_glass(t, r);                         /* Solid, or the frame is not drawn into a texture: as before */
        return;
''',
 r'''    int ink = ui_ink_dark, gr, gg, gb;

    fb = ui_float_blur(t->y + t->h + 24);
    if (!fb) {
        ui_glass(t, r);                         /* the frame is not drawn into a texture: as before */
        return;
'''),
(r'''static void ui_pr_glass(const SDL_Rect *t)
{
    if (cfg_solid) {                            /* Solid: a plain fill, so rows do not show through the text */
        int r, g, b;

        ui_solid_fill(&r, &g, &b);
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        SDL_SetRenderDrawColor(renderer, r, g, b, 250);
        ui_pill(t);
        ui_rr_line(t, (int)(t->h / 2 * ui_round_k() + 0.5), 60);
        return;
    }
''',
 r'''static void ui_pr_glass(const SDL_Rect *t)
{
'''),
(r'''    p = ui_prefs_rect(ww, wh);
    view = ui_pg_view(&p);
    if (cfg_solid) {
        ui_glass(&p, 28);
    } else {                                    /* v103r: a thinner veil, so the colours behind come through */
        int gr, gg, gb, ink = ui_ink_dark;

        ui_col_pick(cfg_glassc, &gr, &gg, &gb);
        ui_ink_dark = 0;
        ui_lg_src = ui_blur_tex[2];             /* the heavier blur (1/8 size), as frosted glass */
        ui_liquid(&p, 28, 22 + gr / 16, 24 + gg / 16, 28 + gb / 16, 55 + cfg_tint, 1);
        ui_lg_src = NULL;
        ui_ink_dark = ink;
        ui_rr_line(&p, (int)(28 * ui_round_k() + 0.5), 85);
    }
''',
 r'''    p = ui_prefs_rect(ww, wh);
    view = ui_pg_view(&p);
    {                                    /* v103r: a thinner veil, so the colours behind come through */
        int gr, gg, gb, ink = ui_ink_dark;

        ui_col_pick(cfg_glassc, &gr, &gg, &gb);
        ui_ink_dark = 0;
        ui_lg_src = ui_blur_tex[2];             /* the heavier blur (1/8 size), as frosted glass */
        ui_liquid(&p, 28, 22 + gr / 16, 24 + gg / 16, 28 + gb / 16, 55 + cfg_tint, 1);
        ui_lg_src = NULL;
        ui_ink_dark = ink;
        ui_rr_line(&p, (int)(28 * ui_round_k() + 0.5), 85);
    }
'''),
(r'''    l = ui_fn_list(&q);
    rows = ui_fn_rows();
    if (cfg_solid) {
        ui_glass(&q, 28);
    } else {
        int gr, gg, gb, ink = ui_ink_dark;

        ui_col_pick(cfg_glassc, &gr, &gg, &gb);
        ui_ink_dark = 0;
        ui_lg_src = ui_blur_tex[2];
        ui_liquid(&q, 28, 22 + gr / 16, 24 + gg / 16, 28 + gb / 16, 55 + cfg_tint, 1);
        ui_lg_src = NULL;
        ui_ink_dark = ink;
        ui_rr_line(&q, (int)(28 * ui_round_k() + 0.5), 85);
    }
''',
 r'''    l = ui_fn_list(&q);
    rows = ui_fn_rows();
    {
        int gr, gg, gb, ink = ui_ink_dark;

        ui_col_pick(cfg_glassc, &gr, &gg, &gb);
        ui_ink_dark = 0;
        ui_lg_src = ui_blur_tex[2];
        ui_liquid(&q, 28, 22 + gr / 16, 24 + gg / 16, 28 + gb / 16, 55 + cfg_tint, 1);
        ui_lg_src = NULL;
        ui_ink_dark = ink;
        ui_rr_line(&q, (int)(28 * ui_round_k() + 0.5), 85);
    }
'''),
(r'''        ui_pr_fb = NULL;
        if (!cfg_solid)
            ui_pr_grab(&p);
''',
 r'''        ui_pr_fb = NULL;
        ui_pr_grab(&p);
'''),
(r'''        if (!cfg_solid && (is || ui_prefs_open || ui_q_open || ui_info_open || ui_pk_open || ui_rc_on || ui_glass_wanted()))
            ui_glass_blur();    /* the idle screen has no glass, so it skips the blur (v83: Solid has nothing to blur, the bars included) */
''',
 r'''        if ((is || ui_prefs_open || ui_q_open || ui_info_open || ui_pk_open || ui_rc_on || ui_glass_wanted()))
            ui_glass_blur();    /* the idle screen has no glass, so it skips the blur */
'''),
(r'''    ui_ink_dark = ui_idle && !panel ? 0 : ui_solid_ink();   /* white text on the card (v83: dark on a light Solid card) */
''',
 r'''    ui_ink_dark = 0;                            /* white text on the card */
'''),
(r'''        int ww, wh, scene = (UI_ON(is) && is->ic && !cursor_hidden) || ui_wblur > 0.01 || ui_tv_on(is) ||      /* v76: the floating glass needs the picture as a texture */
                             (!cfg_solid && (ui_rp_on(is) || ui_bd_on(is) || ui_glass_wanted()));
''',
 r'''        int ww, wh, scene = (UI_ON(is) && is->ic && !cursor_hidden) || ui_wblur > 0.01 || ui_tv_on(is) ||      /* v76: the floating glass needs the picture as a texture */
                             (ui_rp_on(is) || ui_bd_on(is) || ui_glass_wanted());
'''),
(r'''        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        ui_ink_dark = cfg_solid ? ui_solid_ink() : dk;
    }
''',
 r'''        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        ui_ink_dark = dk;
    }
'''),
(r'''/* Set one setting from the text after the = (a value that makes no sense leaves the setting as it was) */
static void setting_parse(const Setting *s, const char *val)
{
    char tmp[512], *p;
    double d;
    int n, r, g, b;

    snprintf(tmp, sizeof(tmp), "%s", val);
    for (p = tmp; *p; p++)                      /* colors may be written with commas too */
        if (*p == ',' && (s->type == ST_ACCENT || s->type == ST_RGB))
            *p = ' ';
    n = (int)strlen(tmp);
    while (n > 0 && (tmp[n - 1] == ' ' || tmp[n - 1] == '\n' || tmp[n - 1] == '\r' || tmp[n - 1] == '\t'))
        tmp[--n] = 0;                           /* no spaces or line end at the end */

    switch (s->type) {
    case ST_SECS:
        if (sscanf(tmp, "%lf", &d) == 1)
            *(int64_t *)s->ptr = (int64_t)(av_clipd(d * 1000.0, s->lo, s->hi) * 1000.0);
        break;
    case ST_BOOL:
        if (sscanf(tmp, "%d", &n) == 1)
            *(int *)s->ptr = (n != 0);
        break;
    case ST_ACCENT:
        if (sscanf(tmp, "%d %d %d", &r, &g, &b) == 3) {
            cfg_bar_r = av_clip(r, 0, 255);
            cfg_bar_g = av_clip(g, 0, 255);
            cfg_bar_b = av_clip(b, 0, 255);
        }
        break;
    case ST_RGB:
        if (strstr(tmp, "follow"))
            *(int *)s->ptr = -1;
        else if (sscanf(tmp, "%d %d %d", &r, &g, &b) == 3)
            *(int *)s->ptr = (av_clip(r, 0, 255) << 16) | (av_clip(g, 0, 255) << 8) | av_clip(b, 0, 255);
        break;
    case ST_STR:
        snprintf((char *)s->ptr, s->size, "%s", tmp);
        break;
    default:
        if (sscanf(tmp, "%d", &n) == 1)
            *(int *)s->ptr = av_clip(n, s->lo, s->hi);
        break;
    }
}
''',
 r'''/* v114h: a value counts only if nothing follows it except a # note, so "12abc" is not read as 12 */
static int setting_ends(const char *rest)
{
    return !*rest || *rest == '#';
}

/* Set one setting from the text after the = (a value that makes no sense leaves the setting as it was) */
static void setting_parse(const Setting *s, const char *val)
{
    char tmp[512], *p;
    double d;
    int n, r, g, b, len = 0;                    /* len: how far the value was read */

    snprintf(tmp, sizeof(tmp), "%s", val);
    for (p = tmp; *p; p++)                      /* colors may be written with commas too */
        if (*p == ',' && (s->type == ST_ACCENT || s->type == ST_RGB))
            *p = ' ';
    n = (int)strlen(tmp);
    while (n > 0 && (tmp[n - 1] == ' ' || tmp[n - 1] == '\n' || tmp[n - 1] == '\r' || tmp[n - 1] == '\t'))
        tmp[--n] = 0;                           /* no spaces or line end at the end */

    switch (s->type) {
    case ST_SECS:
        if (sscanf(tmp, "%lf %n", &d, &len) == 1 && setting_ends(tmp + len))
            *(int64_t *)s->ptr = (int64_t)(av_clipd(d * 1000.0, s->lo, s->hi) * 1000.0);
        break;
    case ST_BOOL:
        if (sscanf(tmp, "%d %n", &n, &len) == 1 && setting_ends(tmp + len))
            *(int *)s->ptr = (n != 0);
        break;
    case ST_ACCENT:
        if (sscanf(tmp, "%d %d %d %n", &r, &g, &b, &len) == 3 && setting_ends(tmp + len)) {
            cfg_bar_r = av_clip(r, 0, 255);
            cfg_bar_g = av_clip(g, 0, 255);
            cfg_bar_b = av_clip(b, 0, 255);
        }
        break;
    case ST_RGB:
        if (strstr(tmp, "follow"))
            *(int *)s->ptr = -1;
        else if (sscanf(tmp, "%d %d %d %n", &r, &g, &b, &len) == 3 && setting_ends(tmp + len))
            *(int *)s->ptr = (av_clip(r, 0, 255) << 16) | (av_clip(g, 0, 255) << 8) | av_clip(b, 0, 255);
        break;
    case ST_STR:
        snprintf((char *)s->ptr, s->size, "%s", tmp);
        break;
    default:
        if (sscanf(tmp, "%d %n", &n, &len) == 1 && setting_ends(tmp + len))
            *(int *)s->ptr = av_clip(n, s->lo, s->hi);
        break;
    }
}
'''),
]

if "static int setting_ends(" in text:
    print("edits applied: 0 (already done)")
    sys.exit(0)
for old, new in EDITS:
    if text.count(old) != 1:
        sys.exit("FAILED (found %d times), nothing was written: %s" % (text.count(old), old.strip().split("\n")[0]))
    text = text.replace(old, new)
open(C, "w", encoding="utf-8", errors="surrogateescape").write(text)
print("edits applied:", len(EDITS))
