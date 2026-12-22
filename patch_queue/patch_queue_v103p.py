#!/usr/bin/env python3
# v103p (rev 2): Delete in queue and tiles with an Undo card, standard keys ( Ctrl+Z, Ctrl+O, Ctrl+V, F11, Menu / Shift+F10). Run from ~/build/ffmpeg-6.1.1
import sys
F = "fftools/ffplay.c"
src = open(F, encoding="utf-8").read()
if "ui_un_draw" in src:
    sys.exit("Already applied")
if "ui_std_key" in src:
    sys.exit("The first v103p is applied: copy back ffplay.c.before-keys-v103p, then run this")
n = 0

def patch(name, old, new, count=1):
    global src, n
    if src.count(old) != count:
        sys.exit("FAILED (nothing written): %s, found %d, wanted %d" % (name, src.count(old), count))
    src = src.replace(old, new)
    n += 1
    print("ok:", name)

patch("undo store", "static void queue_add_path(const char *path)\n{", r'''/* v103p: the last single removal, for Ctrl+Z */
static char *ui_undo_path = NULL;
static int ui_undo_idx = 0;
static Tab *ui_undo_tab = NULL;
static int64_t ui_un_until = 0;
#define UI_UN_SECS 5

static void ui_undo_note(int idx)
{
    if (idx < 0 || idx >= q_count)
        return;
    av_free(ui_undo_path);
    ui_undo_path = av_strdup(q_items[idx]);
    ui_undo_idx = idx;
    ui_undo_tab = cur_tab;
    ui_un_until = av_gettime_relative() + UI_UN_SECS * INT64_C(1000000);
}

static void ui_undo_do(void)
{
    int before = q_count;

    ui_un_until = 0;
    if (!ui_undo_path || ui_undo_tab != cur_tab) {
        ui_apl_say("Nothing to undo");
        return;
    }
    queue_add(ui_undo_path);
    if (q_count > before)
        queue_move(q_count - 1, FFMIN(ui_undo_idx, q_count - 1));
    av_freep(&ui_undo_path);
}

static void queue_add_path(const char *path)
{''')

patch("note menu removal", "        queue_remove(idx);\n        ui_q_hover_kind", "        ui_undo_note(idx);\n        queue_remove(idx);\n        ui_q_hover_kind")
patch("note x removal", "        queue_remove(item);\n        ui_q_hover_kind", "        ui_undo_note(item);\n        queue_remove(item);\n        ui_q_hover_kind")

patch("key handler", "static void ui_idle_loop(void)\n{", r'''/* v103p: the keys every desktop program has. Returns 1 if the key was used. is is NULL on the idle screen. */
static void ui_paste_open(VideoState *is)
{
    char *clip = SDL_GetClipboardText(), *line, *save = NULL;
    SDL_Event d = { 0 };
    int used = 0;

    if (!clip)
        return;
    d.type = SDL_DROPBEGIN;
    ui_drop_event(&d, is);
    for (line = av_strtok(clip, "\r\n", &save); line; line = av_strtok(NULL, "\r\n", &save)) {
        char *s = line, *r, *w;
        struct stat st;

        if (!strncmp(s, "file://", 7)) {        /* decode %20 and the like */
            for (r = w = s + 7; *r; w++) {
                unsigned v;

                if (*r == '%' && av_isxdigit(r[1]) && av_isxdigit(r[2]) && sscanf(r + 1, "%2x", &v) == 1) {
                    *w = v;
                    r += 3;
                } else
                    *w = *r++;
            }
            *w = 0;
            s += 7;
        }
        if (*s != '/' || stat(s, &st) != 0)
            continue;
        d.type = SDL_DROPFILE;
        d.drop.file = SDL_strdup(s);
        ui_drop_event(&d, is);
        used++;
    }
    d.type = SDL_DROPCOMPLETE;
    d.drop.file = NULL;
    ui_drop_event(&d, is);
    if (!used)
        ui_apl_say("Copy a file or folder path first");
    SDL_free(clip);
}

static int ui_un_on(void)
{
    return ui_undo_path && ui_undo_tab == cur_tab && av_gettime_relative() < ui_un_until &&
           cur_tab->window && !ui_too_small() && !ui_menu_open && !ui_prefs_open && !ui_pk_open && !ui_apl_open;
}

static void ui_un_draw(void)
{
    SDL_Rect card, yes, no, ln;
    char line[512];
    const char *name;
    int ww, wh, mx, my, hn, ar, ag, ab, ink, ink_keep = ui_ink_dark;
    double fade_keep = ui_fade, frac;

    if (!ui_un_on())
        return;
    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    ui_rp_geom(ww, wh, &card, &yes, &no);
    SDL_GetMouseState(&mx, &my);
    hn = ui_rp_in(&no, mx, my);
    ar = av_clip(cfg_bar_r + 40, 0, 255);
    ag = av_clip(cfg_bar_g + 40, 0, 255);
    ab = av_clip(cfg_bar_b + 40, 0, 255);
    ink = (299 * ar + 587 * ag + 114 * ab) / 1000 > 150 ? 20 : 250;
    ui_ink_dark = 0;
    ui_fade = 1.0;
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    ui_shadow(&card, 26);
    SDL_SetRenderDrawColor(renderer, 12, 14, 18, 225);
    ui_rr_fill(&card, (int)(26 * ui_round_k() + 0.5));
    name = strrchr(ui_undo_path, '/');
    snprintf(line, sizeof(line), "Removed %s", name ? name + 1 : ui_undo_path);
    ui_fit_text(line, 17, FFMAX(yes.x - card.x - 36, 40));
    ui_label(card.x + 22, card.y + card.h / 2 - 1, line, 17, 245, 245, 245, 255);
    SDL_SetRenderDrawColor(renderer, ar, ag, ab, ui_rp_in(&yes, mx, my) ? 255 : 225);
    ui_pill(&yes);
    ui_label_c(yes.x + yes.w / 2, yes.y + yes.h / 2, "Undo", 16, ink, ink, ink, 255);
    SDL_SetRenderDrawColor(renderer, 255, 255, 255, hn ? 70 : 28);
    ui_pill(&no);
    ui_icon(UI_IC_X, no.x + (no.w - 14) / 2, no.y + no.h / 2, 14, 245, 245, 245, hn ? 255 : 210);
    frac = av_clipd((ui_un_until - av_gettime_relative()) / (UI_UN_SECS * 1000000.0), 0.0, 1.0);
    ln.x = card.x + 22;
    ln.w = (int)((card.w - 44) * frac);
    ln.y = card.y + card.h - 5;
    ln.h = 2;
    if (ln.w > 0) {
        SDL_SetRenderDrawColor(renderer, ar, ag, ab, 220);
        SDL_RenderFillRect(renderer, &ln);
    }
    ui_fade = fade_keep;
    ui_ink_dark = ink_keep;
}

static void ui_un_answer(VideoState *is, int undo)
{
    if (undo)
        ui_undo_do();
    ui_un_until = 0;
    ui_wake();
    if (is)
        is->force_refresh = 1;
}

/* Enter undoes, Esc hides the card */
static int ui_un_key(VideoState *is, SDL_Event *ev)
{
    SDL_Keycode k = ev->key.keysym.sym;

    if (ev->key.repeat || !ui_un_on() || ui_tx_focused() >= 0 ||
        (k != SDLK_RETURN && k != SDLK_KP_ENTER && k != SDLK_ESCAPE))
        return 0;
    ui_un_answer(is, k != SDLK_ESCAPE);
    return 1;
}

static int ui_un_mouse(VideoState *is, SDL_Event *ev)
{
    SDL_Rect card, yes, no;
    int ww, wh;

    if (ev->type != SDL_MOUSEBUTTONDOWN || ev->button.button != SDL_BUTTON_LEFT || !ui_un_on())
        return 0;
    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    ui_rp_geom(ww, wh, &card, &yes, &no);
    if (!ui_rp_in(&card, ev->button.x, ev->button.y))
        return 0;
    if (ui_rp_in(&yes, ev->button.x, ev->button.y))
        ui_un_answer(is, 1);
    else if (ui_rp_in(&no, ev->button.x, ev->button.y))
        ui_un_answer(is, 0);
    return 1;
}

static int ui_std_key(VideoState *is, SDL_Event *ev)
{
    SDL_Keycode k = ev->key.keysym.sym;
    int mod = ev->key.keysym.mod, ctrl = !!(mod & KMOD_CTRL), shift = !!(mod & KMOD_SHIFT);
    int ww, wh, x, y;

    if (!is && ui_un_key(is, ev))              /* the idle screen; the player asks earlier */
        return 1;
    if (ui_tx_focused() >= 0 || (mod & (KMOD_ALT | KMOD_GUI)))
        return 0;
    SDL_GetWindowSize(cur_tab->window, &ww, &wh);
    SDL_GetMouseState(&x, &y);
    if (k == SDLK_DELETE && !ctrl && !shift && ui_q_open) {
        SDL_Rect p = ui_q_rect(ww, wh);
        int item, kind = ui_q_hit(&p, wh, x, y, &item);

        if (item >= 0 && (kind == UI_Q_ITEM || kind == UI_Q_DOT || kind == UI_Q_DEL || kind == UI_Q_OPT) && ui_q_drag < 0) {
            int was_playing = (item == q_pos);

            ui_undo_note(item);
            queue_remove(item);
            ui_q_hover_kind = UI_Q_NONE;
            ui_q_hover_idx = -1;
            ui_ctx_open = 0;
            if (was_playing && is)
                ui_end_current(is);
        }
    } else if (k == SDLK_DELETE && !ctrl && !shift && ui_tv_cap(is) && !ui_menu_open && !ui_prefs_open &&
               !ui_info_open && !ui_ctx_open) {         /* the highlighted tile, the one Enter would play */
        int item = ui_sf_active(is) ? av_clip((int)floor(ui_sf_target + 0.5), 0, q_count - 1) :
                                      av_clip(ui_tv_focus, 0, q_count - 1);
        int was_playing = (item == q_pos);

        ui_undo_note(item);
        queue_remove(item);
        if (q_count > 0) {
            ui_tv_focus = av_clip(ui_tv_focus, 0, q_count - 1);
            ui_sf_target = av_clip(ui_sf_target, 0, q_count - 1);
        }
        ui_tv_moving = 1;
        if (was_playing)
            ui_end_current(is);
    } else if (ctrl && !shift && k == SDLK_z) {
        ui_undo_do();
    } else if (ctrl && !shift && k == SDLK_o) {
        ui_pick_start(0);
    } else if (ctrl && !shift && k == SDLK_v) {
        ui_paste_open(is);
    } else if (!ctrl && !shift && k == SDLK_F11) {
        toggle_full_screen(is);
    } else if ((k == SDLK_APPLICATION || (shift && k == SDLK_F10)) && is && !ui_idle && !ui_too_small()) {
        ui_menu_open = 1;
        ui_menu_x = SDL_GetMouseFocus() == cur_tab->window ? x : ww / 2;
        ui_menu_y = SDL_GetMouseFocus() == cur_tab->window ? y : wh / 2;
        ui_menu_hover = -1;
        ui_q_open = 0;
        ui_info_open = 0;
        ui_q_drag = -1;
    } else
        return 0;
    ui_wake();
    if (is)
        is->force_refresh = 1;
    return 1;
}

static void ui_idle_loop(void)
{''')

patch("idle keys", "            case SDL_KEYDOWN:\n                ev.key.keysym.sym = ui_key_translate(", "            case SDL_KEYDOWN:\n                if (ui_std_key(NULL, &ev))\n                    break;\n                ev.key.keysym.sym = ui_key_translate(")
patch("player keys", "            event.key.keysym.sym = ui_key_translate(", "            if (ui_std_key(cur_stream, &event))     /* v103p */\n                break;\n            event.key.keysym.sym = ui_key_translate(")

patch("declare card", "static void ui_rp_tick(VideoState *is);\n", "static void ui_rp_tick(VideoState *is);\nstatic void ui_un_draw(void);\nstatic int  ui_un_key(VideoState *is, SDL_Event *ev);\nstatic int  ui_un_mouse(VideoState *is, SDL_Event *ev);\n")
patch("draw card", "    ui_rp_draw(is);                             /* v94b: the resume prompt */\n", "    ui_rp_draw(is);                             /* v94b: the resume prompt */\n    ui_un_draw();                               /* v103p: the undo card */\n", 2)
patch("card keeps drawing", "return ui_apl_open || av_gettime_relative() < ui_apl_toast_until;", "return ui_apl_open || av_gettime_relative() < ui_apl_toast_until || av_gettime_relative() < ui_un_until + 100000;")
patch("card keys", "            if (ui_rp_key(cur_stream, &event))", "            if (ui_un_key(cur_stream, &event))\n                break;\n            if (ui_rp_key(cur_stream, &event))")
patch("card clicks", "if (ui_rp_mouse(cur_stream, &event) ||", "if (ui_un_mouse(cur_stream, &event) || ui_rp_mouse(cur_stream, &event) ||")
patch("card clicks idle", "                if (ev.type != SDL_MOUSEBUTTONUP && ui_titlebar_mouse(NULL, &ev))", "                if (ui_un_mouse(NULL, &ev))\n                    break;\n                if (ev.type != SDL_MOUSEBUTTONUP && ui_titlebar_mouse(NULL, &ev))")
patch("tiles Delete", "        if (ui_sf_active(is))\n            return 0;\n        if (ui_tv_q[0]) {\n            ui_tv_cur = ui_ed_del(ui_tv_q, ui_tv_cur, 1);", "        if (ui_sf_active(is) || (!ui_tv_q[0] && !ui_tv_searching))\n            return 0;                           /* v103p: no search: Delete removes the tile (ui_std_key) */\n        if (ui_tv_q[0]) {\n            ui_tv_cur = ui_ed_del(ui_tv_q, ui_tv_cur, 1);")
patch("note tile menu removal", "        if (idx >= 0 && idx != q_pos)\n            queue_remove(idx);", "        if (idx >= 0 && idx != q_pos) {\n            ui_undo_note(idx);\n            queue_remove(idx);\n        }")
open(F, "w", encoding="utf-8").write(src)
print("Done: %d edits" % n)
