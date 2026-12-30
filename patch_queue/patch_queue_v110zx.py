#!/usr/bin/env python3
# v110zx: ReCap is now "Listening activity", with a Favourites section, and the heart has an animation.
# Run in ~/build/ffmpeg-6.1.1 on the v110zw source. All edits go in together, or none do.
import sys

PATH = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(PATH, encoding="utf-8", errors="surrogateescape").read()
if "v110zx" in src:
    print("v110zx is already in the source, nothing changed")
    sys.exit(0)
if "v110zw" not in src:
    print("FAILED: apply v110zw first")
    sys.exit(1)
done, failed = 0, 0


def edit(name, old, new, count=1):
    """Replace old with new, only if old is found exactly `count` times."""
    global src, done, failed
    found = src.count(old)
    if found != count:
        print("FAILED: %s (found %d times, wanted %d)" % (name, found, count))
        failed += 1
        return
    src = src.replace(old, new)
    done += 1


# ---- the new name, everywhere it is shown (file names and code names stay) ----
edit("play button width", 'ui_text_width("Play ReCap", UI_RC_PX_WORD)', 'ui_text_width("Play top songs", UI_RC_PX_WORD)', 3)
edit("play button", '"Play ReCap",', '"Play top songs",', 2)
edit("play card", '"Play ReCap? %d %s"', '"Play top songs? %d %s"')
edit("playing message", '"Playing ReCap: %d %s"', '"Playing top songs: %d %s"')
edit("setting name", '"Open ReCap", SC_PRIVACY', '"Open listening activity", SC_PRIVACY')
edit("row name", '[40] = "Open ReCap"', '[40] = "Open listening activity"')
edit("row line 37", '"Logs plays for ReCap. Kept', '"Logs plays for listening activity. Kept')
edit("row line 38", 'history that ReCap uses.', 'history that listening activity uses.')
edit("row line 39", 'count as music in ReCap.', 'count as music in listening activity.')
edit("page title", 'return "ReCap";', 'return "Listening activity";')
edit("card", '"ReCap", "A look back at what was played."', '"Listening activity", "What you played, and favourites."')
edit("card button", '"Open ReCap", 0, 1, in', '"Open activity", 0, 1, in')
edit("menu words", '"Count in ReCap", "Don\'t count in ReCap" };', '"Count in listening activity", "Don\'t count in listening activity" };')
edit("menu message", '"Counts in ReCap" : "Not counted in ReCap"', '"Counts in listening activity" : "Not counted in listening activity"')
edit("folder message", '"Folder added to ReCap"', '"Folder added to listening activity"')
edit("picker menu", 'on ? "Don\'t count in ReCap" : "Count in ReCap"', 'on ? "Don\'t count in activity" : "Count in activity"')
edit("picker note", '"Counts in ReCap: %.100s" : "Not counted in ReCap: %.100s"', '"Counts in activity: %.100s" : "Not counted in activity: %.100s"')
edit("badge text 1", '"Open ReCap to see them. More are hiding."', '"Open listening activity to see them. More are hiding."')
edit("badge text 2", '"On a roll! Open ReCap to see them."', '"On a roll! Open listening activity to see them."')
edit("since", '"since ReCap started"', '"since counting started"')
edit("tooltip", 'ui_tb_hover == 6 ? "ReCap" : "Theme"', 'ui_tb_hover == 6 ? "Listening activity" : "Theme"')
edit("screen title",
'''    ui_label(x0, y, "ReCap", UI_RC_PX_TITLE, 245, 245, 245, 255);
    x = x0 + ui_text_width("ReCap", UI_RC_PX_TITLE) + 2 * UI_RC_WORDGAP;''',
'''    {
        const char *title = w >= UI_RS(900) ? "Listening activity" : "Activity";   /* v110zx: short in a narrow window */

        ui_label(x0, y, title, UI_RC_PX_TITLE, 245, 245, 245, 255);
        x = x0 + ui_text_width(title, UI_RC_PX_TITLE) + 2 * UI_RC_WORDGAP;
    }''')

# ---- favourites: saving on its own, so the heart and the activity screen share it ----
edit("flip by name",
'''static void ui_fav_toggle(const char *path)
{
    const char *key = ui_fav_key(path);
''',
'''/* v110zx: the heart's animation: when it was pressed, on which tab and song */
#define UI_FAV_ANIM 700000              /* how long, in microseconds */
static int64_t ui_fav_anim_t;
static const void *ui_fav_anim_tab;
static int ui_fav_anim_pos;

static void ui_fav_flip(const char *key)        /* v110zx: in the list: take it out; not in it: add it */
{
''')

edit("toggle wrapper",
'''        ui_fav_loaded = 0;
    }
}
''',
'''        ui_fav_loaded = 0;
    }
}

static void ui_fav_toggle(const char *path)     /* the heart button: flip, animate and say so */
{
    const char *key = ui_fav_key(path);
    int on;

    ui_fav_flip(key);
    on = ui_fav_find(key) >= 0;
    ui_fav_anim_t = av_gettime_relative();
    ui_fav_anim_tab = cur_tab;
    ui_fav_anim_pos = q_pos;
    ui_apl_say(on ? "Added to favourites" : "Removed from favourites");
}
''')

# ---- the animation ----
edit("animated heart",
'''            if (ui_fav_find(ui_fav_key(path)) >= 0)
                ui_icon(UI_IC_HEART_ON, fav_x - isz / 2, by, isz, av_clip(cfg_bar_r + 60, 0, 255),
                        av_clip(cfg_bar_g + 60, 0, 255), av_clip(cfg_bar_b + 60, 0, 255), 255);
            else
                ui_icon(UI_IC_HEART, fav_x - isz / 2, by, isz, 235, 235, 235, hot ? 220 : 150);
        }''',
'''            int on = ui_fav_find(ui_fav_key(path)) >= 0;
            int ar = av_clip(cfg_bar_r + 60, 0, 255), ag = av_clip(cfg_bar_g + 60, 0, 255), ab = av_clip(cfg_bar_b + 60, 0, 255);
            double t = (now - ui_fav_anim_t) / (double)UI_FAV_ANIM;     /* v110zx: 0 to 1 after a press */
            SDL_Texture *big = NULL;

            if (t >= 0.0 && t < 1.0 && ui_fav_anim_tab == cur_tab && ui_fav_anim_pos == q_pos)
                big = ui_icon_tex(on ? UI_IC_HEART_ON : UI_IC_HEART, 64);   /* one large picture, scaled smoothly */
            if (big) {
                /* on: it springs up from nothing and settles. off: it dips and comes back */
                double s = on ? 1.0 - exp(-5.0 * t) * cos(14.0 * t) : 1.0 - 0.35 * sin(M_PI * FFMIN(t * 2.0, 1.0));
                float d = (float)(isz * s);
                SDL_FRect at = { fav_x - d / 2, by - d / 2, d, d };
                int i;

                SDL_SetTextureScaleMode(big, SDL_ScaleModeLinear);
                SDL_SetTextureColorMod(big, on ? ar : 235, on ? ag : 235, on ? ab : 235);
                SDL_SetTextureAlphaMod(big, on ? 255 : 150);
                SDL_RenderCopyF(renderer, big, NULL, &at);
                for (i = 0; on && i < 5; i++) {         /* five small hearts float up, spread out, and fade */
                    double go = 1.0 - (1.0 - t) * (1.0 - t);            /* fast first, then slow */
                    double sway = sin(t * 9.0 + i * 2.0) * isz * 0.15;
                    float sd = (float)(isz * (i % 2 ? 0.38 : 0.52) * (1.0 - 0.4 * t));
                    SDL_FRect h = { (float)(fav_x + (i - 2) * isz * 0.6 * go + sway - sd / 2),
                                    (float)(by - isz * (0.4 + (i % 2 ? 1.5 : 2.2) * go) - sd / 2), sd, sd };

                    SDL_SetTextureAlphaMod(big, (int)(255 * (1.0 - t)));
                    SDL_RenderCopyF(renderer, big, NULL, &h);
                }
                ui_vi_until = now + 120000;             /* keep drawing, also while paused */
            } else if (on)
                ui_icon(UI_IC_HEART_ON, fav_x - isz / 2, by, isz, ar, ag, ab, 255);
            else
                ui_icon(UI_IC_HEART, fav_x - isz / 2, by, isz, 235, 235, 235, hot ? 220 : 150);
        }''')

# ---- the Favourites section ----
edit("click kinds", "UI_RC_H_POP, UI_RC_H_LIB,\n       UI_RC_H_EDIT,",
     "UI_RC_H_POP, UI_RC_H_LIB,\n       UI_RC_H_FAV, UI_RC_H_UNFAV, UI_RC_H_FAVALL, UI_RC_H_FAVMORE,     /* v110zx */\n       UI_RC_H_EDIT,")

edit("section drawing", "static int ui_rc_oldsec(int x, int y, int w)\n{",
'''/* v110zx: the favourites, newest first: one row of tiles, or all of them after "See all" */
static int ui_rc_favmore;
#define UI_RC_FAVMAX 200                /* tiles drawn at most */

static int ui_rc_favs(int x, int y, int w)
{
    int fits = FFMAX((w + UI_RC_GAP) / (UI_RC_TILE + UI_RC_GAP), 1);
    int i, n, shown, tile, end = x + w;

    if (!ui_fav_loaded)
        ui_fav_load();
    n = FFMIN(ui_fav_n, UI_RC_FAVMAX);
    shown = ui_rc_favmore ? n : FFMIN(n, fits);
    tile = n >= fits ? (w - (fits - 1) * UI_RC_GAP) / fits : UI_RC_TILE;

    ui_rc_title(x, y + UI_RS(6), "Favourites", UI_IC_HEART_ON);
    if (n) {
        end -= UI_RS(23) + ui_text_width("Play all", UI_RC_PX_WORD);
        ui_rc_iword(end, y + UI_RS(6), "Play all", UI_IC_PLAY, 1, 0, UI_RC_H_FAVALL, 0);
    }
    if (n > fits) {
        const char *word = ui_rc_favmore ? "Show less" : "See all";

        ui_rc_word(end - ui_text_width(word, UI_RC_PX_WORD) - UI_RC_WORDGAP, y + UI_RS(6), word, 0, UI_RC_H_FAVMORE, 0);
    }
    y += UI_RC_TITLEH + UI_RS(6);
    if (!n) {
        ui_rc_text(x, y + UI_RS(6), "Press the heart on the music screen to keep a song here.", UI_RC_PX_SUB, w, 150);
        return y + UI_RS(20) + UI_RC_SECGAP;
    }
    for (i = 0; i < shown; i++) {
        int at = ui_fav_n - 1 - i;                              /* the file has the newest last */
        int tx = x + i % fits * (tile + UI_RC_GAP), ty = y + i / fits * (tile + UI_RC_TILETXT + UI_RC_GAP);
        int hot, over, nud, badge = UI_RC_BADGE + UI_RS(4);
        SDL_Rect b;
        UiRcTop s;
        char name[256];

        if (ty > ui_rc_body.y + ui_rc_body.h || ty + tile + UI_RC_TILETXT < ui_rc_body.y)
            continue;                                           /* scrolled out of sight */
        memset(&s, 0, sizeof(s));
        av_strlcpy(s.key, ui_fav[at], sizeof(s.key));
        s.path = ui_fav[at];
        ui_tv_name(ui_fav[at], name, sizeof(name));
        /* the small heart first: a click on it must not also play the tile */
        ui_rc_spot(tx + tile - badge - UI_RS(3), ty + UI_RS(3), badge, badge, UI_RC_H_UNFAV, at, &over);
        nud = ui_rc_spot(tx, ty, tile, tile + UI_RC_TILETXT, UI_RC_H_FAV, at, &hot);
        ui_rc_tile(tx, ty - nud / 2, tile, &s);
        b = (SDL_Rect){ tx + tile - badge - UI_RS(3), ty - nud / 2 + UI_RS(3), badge, badge };
        SDL_SetRenderDrawColor(renderer, 0, 0, 0, over ? 210 : 150);
        ui_pill(&b);
        ui_icon(UI_IC_HEART_ON, b.x + UI_RS(3), b.y + b.h / 2, badge - UI_RS(6), av_clip(cfg_bar_r + 60, 0, 255),
                av_clip(cfg_bar_g + 60, 0, 255), av_clip(cfg_bar_b + 60, 0, 255), over ? 255 : 220);
        ui_rc_text(tx, ty + tile + UI_RS(11), name, UI_RC_PX_SUB, tile, hot ? 255 : 230);
    }
    return y + ((shown + fits - 1) / fits) * (tile + UI_RC_TILETXT + UI_RC_GAP) - UI_RC_GAP + UI_RC_SECGAP;
}

static int ui_rc_oldsec(int x, int y, int w)
{''')

edit("section with no plays",
'''        ui_label(x, y + UI_RS(24), "Nothing counted in this period yet.", UI_RC_PX_WORD, 245, 245, 245, 170);
''',
'''        ui_label(x, y + UI_RS(24), "Nothing counted in this period yet.", UI_RC_PX_WORD, 245, 245, 245, 170);
        y = ui_rc_favs(x, y + UI_RS(52), w) + UI_RC_SECGAP;     /* v110zx: favourites do not depend on the period */
''')

edit("section under Recently played",
'''        y += tile + UI_RC_TILETXT + UI_RC_SECGAP + UI_RS(6);
''',
'''        y += tile + UI_RC_TILETXT + UI_RC_SECGAP + UI_RS(6);
        y = ui_rc_favs(x, y, w);                                /* v110zx */
''')

# ---- clicks ----
edit("play all", "static int ui_rcm_at(int x, int y)\n{",
'''/* v110zx: every favourite that is there goes to the front of the queue, newest first, and the first one plays */
static void ui_fav_play_all(VideoState *is)
{
    int i, j, front = 0;

    for (i = ui_fav_n - 1; i >= 0; i--) {
        if (!strstr(ui_fav[i], "://") && access(ui_fav[i], R_OK))
            continue;
        ui_rcm_queue(ui_fav[i], &j);
        if (j >= front)
            queue_move(j, front++);
    }
    if (!front) {
        ui_apl_say("Those files are not there any more");
        return;
    }
    q_forced = 0;
    ui_end_current(is);
    ui_rc_on = 0;
    ui_apl_say("Playing favourites: %d %s", front, front == 1 ? "song" : "songs");
}

static int ui_rcm_at(int x, int y)
{''')

edit("right-click menu",
'''        } else if (h->kind == UI_RC_H_ART || h->kind == UI_RC_H_CH) {
            ui_rcm_act[n++] = RCM_PLAY;''',
'''        } else if (h->kind == UI_RC_H_FAV && h->idx < ui_fav_n) {      /* v110zx */
            av_strlcpy(ui_rcm_path, ui_fav[h->idx], sizeof(ui_rcm_path));
            ui_rcm_act[n++] = RCM_PLAY;
            ui_rcm_act[n++] = RCM_NEXT;
            ui_rcm_act[n++] = RCM_ADD;
            ui_rcm_act[n++] = RCM_LIST;
            ui_rcm_act[n++] = RCM_FILES;
            ui_rcm_act[n++] = RCM_COPY;
        } else if (h->kind == UI_RC_H_ART || h->kind == UI_RC_H_CH) {
            ui_rcm_act[n++] = RCM_PLAY;''')

edit("left click",
'''            } else if (h->kind == UI_RC_H_POP)
                ui_bd_popups ^= 1, ui_bd_save();''',
'''            } else if (h->kind == UI_RC_H_FAV) {                /* v110zx: a favourite: play it */
                if (h->idx < ui_fav_n) {
                    if (!strstr(ui_fav[h->idx], "://") && access(ui_fav[h->idx], R_OK))
                        ui_apl_say("That file is not there any more");
                    else
                        ui_rc_play(is, ui_fav[h->idx]);
                }
            } else if (h->kind == UI_RC_H_UNFAV) {
                if (h->idx < ui_fav_n) {
                    char key[PATH_MAX + 1];

                    av_strlcpy(key, ui_fav[h->idx], sizeof(key));   /* a copy: the list is read again */
                    ui_fav_flip(key);
                    ui_apl_say("Removed from favourites");
                }
            } else if (h->kind == UI_RC_H_FAVALL)
                ui_fav_play_all(is);
            else if (h->kind == UI_RC_H_FAVMORE)
                ui_rc_favmore ^= 1;
            else if (h->kind == UI_RC_H_POP)
                ui_bd_popups ^= 1, ui_bd_save();''')

edit("read again on opening",
'''        ui_rc_art_forget();             /* v108c: try again for missing ones, and follow Roundness */
''',
'''        ui_rc_art_forget();             /* v108c: try again for missing ones, and follow Roundness */
        ui_fav_load();                  /* v110zx: another window may have changed the favourites */
        ui_rc_favmore = 0;
''')

if failed:
    print("FAILED: %d edit(s) did not match; the file was not changed" % failed)
    sys.exit(1)
open(PATH, "w", encoding="utf-8", errors="surrogateescape").write(src)
print("v110zx: %d edits applied to %s" % (done, PATH))
