#!/usr/bin/env python3
"""v111e: the covers found online are a strip you scroll or drag smoothly (no arrow buttons),
and the switch says "Automatically fetch...". Run inside ~/build/ffmpeg-6.1.1.
Needs v111d. Writes only if every edit matches exactly once."""
import sys
from pathlib import Path

path = Path("fftools/ffplay.c")
src = path.read_text(encoding="utf-8", errors="surrogateescape")
if "ui_md_fade_out" not in src or "ui_md_strip" in src:
    sys.exit("This needs v111d applied, and v111e not yet. Nothing written.")

def edit(old, new):
    global src
    if src.count(old) != 1:
        sys.exit(f"FAILED: expected once, found {src.count(old)}: {old[:70]!r}. Nothing written.")
    src = src.replace(old, new)

def block(start, end, new):
    """replace everything from the line 'start' up to (not including) the line 'end'"""
    global src
    if src.count(start) != 1 or src.count(end) != 1 or src.index(start) > src.index(end):
        sys.exit(f"FAILED: could not find the block {start[:50]!r}. Nothing written.")
    a, b = src.index(start), src.index(end)
    src = src[:a] + new + src[b:]

# ----- state: one picture per match, and where the strip is (counted in covers, 1.5 = half way) -----
edit('''ui_md_out[32768], ui_md_artfor[1024];''', '''ui_md_out[32768];''')
edit('''static SDL_Texture *ui_md_tex;''', '''static SDL_Texture *ui_md_tex[UI_MD_N];        /* v111e: the found covers, made when first seen */
static int ui_md_tried[UI_MD_N];
static SDL_Rect ui_md_strip;
static double ui_md_pos, ui_md_to, ui_md_grab_pos, ui_md_step = 100;    /* shown now, going to, where a drag began */
static int ui_md_grab, ui_md_grab_x, ui_md_moved, ui_md_dir;        /* dir: which way the wheel last turned */
static int64_t ui_md_wheel_t, ui_md_frame_t;''')
edit('''ui_md_sw, ui_md_prev, ui_md_next, ui_md_find,''', '''ui_md_sw, ui_md_find,''')

# new pictures for a new card or a new search; open on "In file"
edit('''static void ui_md_search(void)
{''', '''static void ui_md_forget_covers(void)
{
    int i;

    for (i = 0; i < UI_MD_N; i++) {
        if (ui_md_tex[i])
            SDL_DestroyTexture(ui_md_tex[i]);
        ui_md_tex[i] = NULL;
        ui_md_tried[i] = 0;
    }
}

static void ui_md_search(void)
{''')
edit('''    ui_md_artfor[0] = 0;
    ui_md_on = 1;''', '''    ui_md_forget_covers();
    ui_md_pos = ui_md_to = 0;
    ui_md_grab = ui_md_dir = 0;
    ui_md_on = 1;''')

# the answer arrived: glide from "In file" to the first match
edit('''    ui_md_artfor[0] = 0;
    if (!ok) {''', '''    ui_md_forget_covers();
    ui_md_pos = ui_md_to = 0;
    if (!ok) {''')
edit('''    if (ui_md_n > 1)
        ui_md_show(1);''', '''    if (ui_md_n > 1) {
        ui_md_show(1);
        ui_md_to = 1;
    }''')
edit('''        ui_md_show(1);
        ui_md_to = 1;
    }
    else''', '''        ui_md_show(1);
        ui_md_to = 1;
    } else''')

# 60 pictures a second while the strip moves
edit('''(av_gettime_relative() - ui_md_t0 < 300000 ? 14000 : 33000)) {''', '''(av_gettime_relative() - ui_md_t0 < 300000 || ui_md_grab ||
                                                fabs(ui_md_pos - ui_md_to) > 0.002 ? 14000 : 33000)) {''')

# ----- the strip -----
block('''static void ui_md_picture(const SDL_Rect *r)
{''', '''static void ui_md_draw(VideoState *is)
{''', '''/* the picture of match i (0 = the file's own cover) */
static SDL_Texture *ui_md_cover(int i, int *w, int *h)
{
    SDL_Texture *t;
    uint8_t *px = NULL;

    if (!i)
        return ui_cov_get(ui_md_path, w, h);
    if (!ui_md_tried[i] && *ui_md_e[i].art) {
        ui_md_tried[i] = 1;
        if (ui_pk_thumb_decode(ui_md_e[i].art, &px, w, h)) {
            ui_md_tex[i] = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STATIC, *w, *h);
            if (ui_md_tex[i])
                SDL_UpdateTexture(ui_md_tex[i], NULL, px, *w * 4);
            free(px);
        }
    }
    t = ui_md_tex[i];
    if (t && SDL_QueryTexture(t, NULL, NULL, w, h))
        return NULL;
    return t;
}

/* move the strip a step towards where it is going; the cover nearest the middle fills the boxes */
static void ui_md_glide(void)
{
    int64_t now = av_gettime_relative();
    double dt = av_clipd((now - ui_md_frame_t) / 1e6, 0.0, 0.05);
    int i;

    ui_md_frame_t = now;
    if (!ui_md_grab) {
        if (now - ui_md_wheel_t > 160000) {     /* the fingers stopped: settle on a cover */
            if (ui_md_dir)                      /* onwards in the scrolled direction, so one notch is enough */
                ui_md_to = ui_md_dir > 0 ? ceil(ui_md_to - 0.15) : floor(ui_md_to + 0.15);
            ui_md_dir = 0;
            ui_md_to = av_clip((int)floor(ui_md_to + 0.5), 0, ui_md_n - 1);
        }
        ui_md_pos += (ui_md_to - ui_md_pos) * (1.0 - exp(-dt / 0.07));
    }
    i = av_clip((int)floor((ui_md_grab || now - ui_md_wheel_t < 160000 ? ui_md_pos : ui_md_to) + 0.5), 0, ui_md_n - 1);
    if (i != ui_md_i && !(ui_md_pid && ui_md_saving))
        ui_md_show(i);
}

/* the covers side by side: the middle one is the chosen one, its neighbours smaller and fainter */
static void ui_md_covers(const SDL_Rect *strip, const SDL_Rect *clip)
{
    SDL_Rect in;
    int i, w, h, art = strip->h;

    ui_md_strip = *strip;
    ui_md_step = art * 1.14;
    ui_md_glide();
    if (!SDL_IntersectRect(strip, clip, &in))
        return;
    SDL_RenderSetClipRect(renderer, &in);
    for (i = 0; i < ui_md_n; i++) {
        double off = i - ui_md_pos, near = 1.0 - av_clipd(fabs(off), 0.0, 1.0);
        int s = (int)(art * (0.78 + 0.22 * near)), a = (int)(120 + 135 * near);
        SDL_Rect r = { strip->x + (strip->w - s) / 2 + (int)(off * ui_md_step), strip->y + (art - s) / 2, s, s };
        SDL_Texture *t;

        if (r.x + r.w <= strip->x || r.x >= strip->x + strip->w)
            continue;                           /* out of view */
        SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
        SDL_SetRenderDrawColor(renderer, 255, 255, 255, 22);
        ui_rr_fill(&r, 10);
        w = h = 0;
        t = ui_md_cover(i, &w, &h);
        if (t && w > 0 && h > 0) {
            SDL_Rect d = r;

            if (w > h)
                d.h = r.w * h / w;
            else
                d.w = r.h * w / h;
            d.x += (r.w - d.w) / 2;
            d.y += (r.h - d.h) / 2;
            SDL_SetTextureAlphaMod(t, a);
            SDL_RenderCopy(renderer, t, NULL, &d);
            SDL_SetTextureAlphaMod(t, 255);     /* the file's own cover is shared with the rest of the player */
        } else {
            ui_label(r.x + (r.w - ui_text_width("No artwork", 14)) / 2, r.y + r.h / 2, "No artwork", 14, 255, 255, 255, a / 2);
        }
    }
    SDL_RenderSetClipRect(renderer, clip);
}

/* scrolling and dragging over the strip */
static void ui_md_scroll(const SDL_Event *ev)
{
    double ax, ay;

    if (ui_md_n < 2 || (ui_md_pid && ui_md_saving))
        return;
    if (ev->type == SDL_MOUSEWHEEL) {
        int mx = 0, my = 0;

        SDL_GetMouseState(&mx, &my);
        if (!ui_pf_in(&ui_md_strip, mx, my))
            return;
        ax = ev->wheel.preciseX;                /* two fingers sideways, or a wheel */
        ay = -ev->wheel.preciseY;
        if (fabs(ay) > fabs(ax))
            ax = ay;
        if (!ax)
            return;
        ui_md_to += ax * 0.5;
        ui_md_dir = ax > 0 ? 1 : -1;
        ui_md_wheel_t = av_gettime_relative();
    } else if (ev->type == SDL_MOUSEMOTION && ui_md_grab) {
        if (abs(ev->motion.x - ui_md_grab_x) > 5)
            ui_md_moved = 1;
        ui_md_to = ui_md_grab_pos - (ev->motion.x - ui_md_grab_x) / ui_md_step;
    } else {
        return;
    }
    ui_md_to = av_clipd(ui_md_to, -0.35, ui_md_n - 0.65);     /* a little give at both ends */
    if (ui_md_grab)
        ui_md_pos = ui_md_to;                   /* the covers stay under the finger */
}

''')

edit('''ui_label(x + pad, row.y + row.h / 2, "Fetch details and artwork online",''',
     '''ui_label(x + pad, row.y + row.h / 2, "Automatically fetch details and artwork online",''')
block('''    pic = (SDL_Rect){ x + (w - art) / 2, y + (int)(104 * z), art, art };''', '''    if (ui_md_i)
        snprintf(s, sizeof(s), "%d of %d''', '''    pic = (SDL_Rect){ x + pad, y + (int)(104 * z), w - 2 * pad, art };
    ui_md_covers(&pic, &cur);
''')

# ----- the mouse -----
edit('''            } else if (ui_md_n > 1 && ui_pf_in(&ui_md_prev, x, y)) {
                ui_md_show(ui_md_i - 1);
            } else if (ui_md_n > 1 && ui_pf_in(&ui_md_next, x, y)) {
                ui_md_show(ui_md_i + 1);
''', '''            } else if (ui_md_n > 1 && ui_pf_in(&ui_md_strip, x, y)) {     /* v111e: take hold of the strip */
                ui_md_grab = 1;
                ui_md_moved = 0;
                ui_md_grab_x = x;
                ui_md_grab_pos = ui_md_to = ui_md_pos;
''')
edit('''        case SDL_KEYUP: case SDL_MOUSEBUTTONUP: case SDL_MOUSEMOTION: case SDL_MOUSEWHEEL: case SDL_TEXTINPUT:''',
     '''        case SDL_MOUSEBUTTONUP:
            if (ui_md_grab && ev->button.button == SDL_BUTTON_LEFT) {
                ui_md_grab = 0;
                ui_md_wheel_t = 0;              /* settle straight away */
                if (!ui_md_moved)               /* a click, not a drag: go to the clicked cover */
                    ui_md_to = floor(ui_md_pos + (ev->button.x - ui_md_strip.x - ui_md_strip.w / 2) / ui_md_step + 0.5);
                ui_md_to = av_clip((int)floor(ui_md_to + 0.5), 0, ui_md_n - 1);
            }
            break;
        case SDL_MOUSEMOTION: case SDL_MOUSEWHEEL:
            ui_md_scroll(ev);
            break;
        case SDL_KEYUP: case SDL_TEXTINPUT:''')

path.write_text(src, encoding="utf-8", errors="surrogateescape")
print("v111e applied")
