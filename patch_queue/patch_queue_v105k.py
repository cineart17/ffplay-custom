#!/usr/bin/env python3
"""v105k: smoother slides, cards fade as they leave, picker sidebar clicks slide the list.

Run from ~/build/ffmpeg-6.1.1 (needs v105j). Writes nothing if any edit fails.
"""
import sys

PATH = "fftools/ffplay.c"
MARK = "v105k"
edits = []


def patch(name, old, new):
    edits.append((name, old, new))


patch("motion constants",
"""#define UI_SW_LIFT    150000        /* microseconds without movement = the fingers are off */
""",
"""#define UI_SW_LIFT    150000        /* microseconds without movement = the fingers are off */
#define UI_SW_EASE    0.035         /* v105k: seconds the card takes to catch up with the fingers (bigger = softer) */
#define UI_SW_SPRING  22.0          /* v105k: how briskly it settles (bigger = quicker) */
""")

patch("finger position, speed, folder",
"""    int click;                      /* v105j: a click started this slide: the category + 1 (0 = a swipe) */
""",
"""    int click;                      /* v105j: a click started this slide: the category + 1 (0 = a swipe) */
    double fx, vx;                  /* v105k: where the fingers are (dx follows them), and dx's speed while settling */
    int64_t read_t;                 /* v105k: when the incoming page was last copied */
    char to[PATH_MAX];              /* v105k: the folder a sidebar click leads to */
""")

patch("pill click starts from rest",
"""    ui_sw.dx = ui_sw.tgt = ui_sw.shown = 0.0;
    ui_sw.v = 3.5 * p->w;           /* sets how fast it settles */
""",
"""    ui_sw.dx = ui_sw.tgt = ui_sw.shown = 0.0;
    ui_sw.v = ui_sw.fx = ui_sw.vx = 0.0;    /* v105k */
""")

patch("sidebar click slide",
"""static int ui_pk_mouse(VideoState *is, SDL_Event *ev)
{
""",
"""/* v105k: slide the list to a folder clicked in the sidebar. 0 = cannot, the caller opens it at once */
static int ui_sw_click_pk(const SDL_Rect *list, int node, const char *to)
{
    int i, cur = -1;

    if ((ui_sw.phase && !ui_sw.click) || !strcmp(to, ui_pk_loc_now()))
        return 0;
    if (ui_sw.phase)
        ui_sw_end();
    for (i = 0; i < ui_pk_ntn; i++)
        if (ui_pk_tn[i].path[0] && !strcmp(ui_pk_tn[i].path, ui_pk_loc_now()))
            cur = i;
    snprintf(ui_sw.to, sizeof(ui_sw.to), "%s", to);
    ui_sw.click = 1;
    ui_sw.phase = UI_SW_GRAB;
    ui_sw.kind = UI_SW_PICKER;
    ui_sw.dir = node > cur ? 1 : -1;        /* further down the sidebar comes from the right */
    ui_sw.r = *list;
    ui_sw.dx = ui_sw.tgt = ui_sw.shown = 0.0;
    ui_sw.v = ui_sw.fx = ui_sw.vx = 0.0;
    ui_sw.touch = 0;
    ui_sw.last = ui_sw.frame = av_gettime_relative();
    ui_sw.tab = cur_tab;
    SDL_GetWindowSize(cur_tab->window, &ui_sw.ww, &ui_sw.wh);
    return 1;
}

static int ui_pk_mouse(VideoState *is, SDL_Event *ev)
{
""")

patch("go to the clicked folder",
"""        ui_pk_back(ui_sw.dir);
""",
"""        if (ui_sw.click)                    /* v105k */
            ui_pk_go(ui_sw.to);
        else
            ui_pk_back(ui_sw.dir);
""")

patch("first movement goes to the finger position",
"""    ui_sw.dx = FFMIN(FFMAX(-sx * UI_SW_PX, -card->w), card->w);
    ui_sw.v = ui_sw.dx * 1000.0 /""",
"""    ui_sw.fx = FFMIN(FFMAX(-sx * UI_SW_PX, -card->w), card->w);     /* v105k */
    ui_sw.dx = ui_sw.vx = 0.0;
    ui_sw.v = ui_sw.fx * 1000.0 /""")

patch("later movement too",
"""    ui_sw.dx += d;
    ui_sw.dx = ui_sw.dir < 0 ? av_clipd(ui_sw.dx, 0.0, ui_sw.r.w) : av_clipd(ui_sw.dx, -ui_sw.r.w, 0.0);
""",
"""    if (ui_sw.phase == UI_SW_SETTLE)
        ui_sw.fx = ui_sw.dx;        /* v105k: caught where it is now */
    ui_sw.fx += d;
    ui_sw.fx = ui_sw.dir < 0 ? av_clipd(ui_sw.fx, 0.0, ui_sw.r.w) : av_clipd(ui_sw.fx, -ui_sw.r.w, 0.0);
""")

patch("cards need solid pixels to fade",
"""        SDL_UpdateTexture(ui_sw.tex, NULL, px, r->w * 4);
        SDL_SetTextureBlendMode(ui_sw.tex, SDL_BLENDMODE_NONE);
""",
"""        for (int i = 0; i < r->w * r->h; i++)
            px[i * 4 + 3] = 255;    /* v105k: the window's own alpha is not to be trusted */
        SDL_UpdateTexture(ui_sw.tex, NULL, px, r->w * 4);
        SDL_SetTextureBlendMode(ui_sw.tex, SDL_BLENDMODE_BLEND);
""")

patch("copy the incoming page less often",
"""    if (!ui_sw_read(&ui_sw.next))
        return;
""",
"""    if (!ui_sw.next || av_gettime_relative() - ui_sw.read_t > 100000) {     /* v105k: reading back is slow */
        if (!ui_sw_read(&ui_sw.next))
            return;
        ui_sw.read_t = av_gettime_relative();
    }
""")

patch("unused rectangle",
"""    SDL_Rect screen, d, s;
""",
"""    SDL_Rect screen, d;
""")

patch("the fingers decide",
"""        go = fabs(ui_sw.dx) > FFMIN(UI_SW_PART * ui_sw.r.w, UI_SW_FAR) ||
                 (ui_sw.v * sign > UI_SW_FLICK && fabs(ui_sw.dx) > 25.0);
""",
"""        go = fabs(ui_sw.fx) > FFMIN(UI_SW_PART * ui_sw.r.w, UI_SW_FAR) ||      /* v105k */
                 (ui_sw.v * sign > UI_SW_FLICK && fabs(ui_sw.fx) > 25.0);
""")

patch("keep the speed on release",
"""        ui_sw.tgt = go ? sign * ui_sw.r.w : 0.0;
        ui_sw.phase = UI_SW_SETTLE;
""",
"""        ui_sw.tgt = go ? sign * ui_sw.r.w : 0.0;
        ui_sw.phase = UI_SW_SETTLE;
        {                                           /* v105k: start at the fingers' speed, but never overshoot */
            double lim = UI_SW_SPRING * fabs(ui_sw.tgt - ui_sw.dx);

            ui_sw.vx = av_clipd(ui_sw.v, -lim, lim);
        }
""")

patch("follow, then settle like a spring",
"""    if (ui_sw.phase == UI_SW_SETTLE) {      /* a faster swipe settles faster */
        double tau = av_clipd(ui_sw.r.w / (fabs(ui_sw.v) + 1.0) / 4.0, 0.04, 0.09);

        ui_sw.dx += (ui_sw.tgt - ui_sw.dx) * (1.0 - exp(-dt / tau));
        if (fabs(ui_sw.tgt - ui_sw.dx) < 1.0)
            ui_sw.dx = ui_sw.tgt;
    }
""",
"""    if (ui_sw.phase == UI_SW_DRAG)          /* v105k: glide after the fingers, so wheel steps do not show */
        ui_sw.dx += (ui_sw.fx - ui_sw.dx) * (1.0 - exp(-dt / UI_SW_EASE));
    if (ui_sw.phase == UI_SW_SETTLE) {      /* v105k: a critically damped spring: eases in and out, no bounce */
        double off = ui_sw.dx - ui_sw.tgt, b = ui_sw.vx + UI_SW_SPRING * off, e = exp(-UI_SW_SPRING * dt);

        ui_sw.dx = ui_sw.tgt + (off + b * dt) * e;
        ui_sw.vx = (ui_sw.vx - UI_SW_SPRING * b * dt) * e;
        if (fabs(ui_sw.tgt - ui_sw.dx) < 0.6 && fabs(ui_sw.vx) < 30.0)
            ui_sw.dx = ui_sw.tgt;
    }
""")

patch("no dark strip",
"""    s = ui_sw.r;                                /* the part that is uncovered: a little dark at first */
    s.w = (int)fabs(ui_sw.dx);
    if (ui_sw.dir > 0)
        s.x = ui_sw.r.x + ui_sw.r.w - s.w;
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, (int)(90 * (1.0 - part)));
    SDL_RenderFillRect(renderer, &s);
""",
"")

patch("shadow fades",
"""        SDL_SetRenderDrawColor(renderer, 0, 0, 0, (16 - i) * 4);
""",
"""        SDL_SetRenderDrawColor(renderer, 0, 0, 0, (int)((16 - i) * 4 * (1.0 - part)));    /* v105k */
""")

patch("card fades as it goes, and back",
"""    SDL_RenderCopy(renderer, ui_sw.tex, NULL, &d);
    SDL_RenderSetClipRect(renderer, NULL);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
    }
""",
"""    SDL_SetTextureAlphaMod(ui_sw.tex, (Uint8)(255.0 * av_clipd(1.0 - part, 0.0, 1.0)));     /* v105k */
    SDL_RenderCopy(renderer, ui_sw.tex, NULL, &d);
    SDL_RenderSetClipRect(renderer, NULL);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_NONE);
    }
""")

patch("sidebar click",
"""                snprintf(to, sizeof(to), "%s", nd->path);
                ui_pk_go(to);
""",
"""                snprintf(to, sizeof(to), "%s", nd->path);
                if (!ui_sw_click_pk(&L.list, n, to))        /* v105k */
                    ui_pk_go(to);
""")

patch("menu card slide-in: longer, softer",
"""/ 180000.0;

    p.w = w;""",
"""/ 240000.0;

    p.w = w;""")

patch("menu card slide-in: ease out",
"""        p.x += (int)(ui_card_dir * 28.0 * (1.0 - e) * (1.0 - e));
""",
"""        p.x += (int)lround(ui_card_dir * 28.0 * (1.0 - e) * (1.0 - e) * (1.0 - e));    /* v105k */
""")

patch("draw it to the end",
"""av_gettime_relative() - ui_card_t0 < 250000)""",
"""av_gettime_relative() - ui_card_t0 < 300000)""")


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else PATH
    with open(path, encoding="utf-8", errors="surrogateescape") as f:
        src = f.read()
    if MARK in src:
        print("Already applied.")
        return
    if "v105j" not in src:
        sys.exit("v105j is not applied. Nothing written.")
    for name, old, new in edits:
        n = src.count(old)
        if n != 1:
            sys.exit(f"FAILED: {name} (found {n} times). Nothing written.")
        src = src.replace(old, new)
        print("ok:", name)
    with open(path, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write(src)
    print(f"Done: {len(edits)} edits.")


if __name__ == "__main__":
    main()
