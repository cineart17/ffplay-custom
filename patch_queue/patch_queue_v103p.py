#!/usr/bin/env python3
# v103p: standard keys (Delete, Ctrl+Z, Ctrl+O, Ctrl+V, F11, Menu / Shift+F10). Run from ~/build/ffmpeg-6.1.1
import sys
F = "fftools/ffplay.c"
src = open(F, encoding="utf-8").read()
if "ui_std_key" in src:
    sys.exit("Already applied")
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

static void ui_undo_note(int idx)
{
    if (idx < 0 || idx >= q_count)
        return;
    av_free(ui_undo_path);
    ui_undo_path = av_strdup(q_items[idx]);
    ui_undo_idx = idx;
    ui_undo_tab = cur_tab;
}

static void ui_undo_do(void)
{
    int before = q_count;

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

static int ui_std_key(VideoState *is, SDL_Event *ev)
{
    SDL_Keycode k = ev->key.keysym.sym;
    int mod = ev->key.keysym.mod, ctrl = !!(mod & KMOD_CTRL), shift = !!(mod & KMOD_SHIFT);
    int ww, wh, x, y;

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

open(F, "w", encoding="utf-8").write(src)
print("Done: %d edits" % n)
