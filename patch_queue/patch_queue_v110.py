#!/usr/bin/env python3
"""v110: volume in 14 steps that sound about even. Run in ~/build/ffmpeg-6.1.1 (needs v109)."""
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "fftools/ffplay.c"
src = open(path, encoding="utf-8").read()
if "ui_vol_step_of" in src:
    sys.exit("v110 is already applied; nothing changed.")
done, bad = 0, []

def edit(old, new, count=1):
    global src, done
    n = src.count(old)
    if n != count:
        bad.append("expected %d, found %d: %s" % (count, n, old.strip()[:80]))
        return
    src = src.replace(old, new)
    done += 1

# 1. the levels and the helpers
edit("""static void ui_vol_anim(double cx, double cy, double k, double level, int a);
""", """/* v110: the volume has 14 steps, about 3 dB apart, on SDL's 0 to 128 scale (the lowest few are rougher: whole numbers) */
#define UI_VOL_N 14
static const int ui_vol_lv[UI_VOL_N + 1] = { 0, 1, 2, 3, 4, 6, 8, 11, 16, 23, 32, 45, 64, 91, 128 };

static int ui_vol_step_of(int v)                /* the step a level shows as: the nearest one */
{
    int i, b = 0;

    for (i = 1; i <= UI_VOL_N; i++)
        if (FFABS(ui_vol_lv[i] - v) < FFABS(ui_vol_lv[b] - v))
            b = i;
    return b;
}

static double ui_vol_frac(int v) { return ui_vol_step_of(v) / (double)UI_VOL_N; }       /* how full a bar is */

static int ui_vol_at(double f) { return ui_vol_lv[av_clip((int)(f * UI_VOL_N + 0.5), 0, UI_VOL_N)]; }  /* a place on a bar */

static int ui_vol_move(int v, int dir)          /* the next level up (dir > 0) or down, from any level */
{
    int i;

    if (dir > 0)
        for (i = 0; i < UI_VOL_N && ui_vol_lv[i] <= v; i++)
            ;
    else
        for (i = UI_VOL_N; i > 0 && ui_vol_lv[i] >= v; i--)
            ;
    return ui_vol_lv[i];
}

static int ui_vol_wheel(double dy)              /* small touchpad moves add up to whole steps */
{
    static double acc;
    static int64_t last;
    int64_t now = av_gettime_relative();
    int k;

    if (now - last > 300000 || dy * acc < 0.0)
        acc = 0.0;
    last = now;
    acc += dy;
    k = (int)acc;
    acc -= k;
    return k;
}

static void ui_vol_anim(double cx, double cy, double k, double level, int a);
""")

# 2. keys and wheel
edit("""    /* Linear steps of 2 on ffplay's native 0-128 scale (step is not used) */
    (void)step;
    is->audio_volume = av_clip(is->audio_volume + sign * cfg_vol_step, 0, SDL_MIX_MAXVOLUME);
""", """    (void)step;                                 /* v110: one step of ui_vol_lv */
    is->audio_volume = ui_vol_move(is->audio_volume, sign);
""")
edit("""            ui_pb_vol_set(NULL, ui_pb_vol_get(NULL) + (y > 0 ? -1 : 1) * cfg_vol_step);
""", """            ui_pb_vol_set(NULL, ui_vol_move(ui_pb_vol_get(NULL), y > 0 ? -1 : 1));
""")
edit("""        else if (rows[i].type == UI_PB_TRANSPORT && is)
""", """        else if (rows[i].type == UI_PB_TRANSPORT && !y)
            ;                                   /* v110: not a whole notch yet */
        else if (rows[i].type == UI_PB_TRANSPORT && is)
""")
edit("""    update_volume(is, dy > 0 ? -1 : 1, 0);                  /* v100n: a swipe up = louder, as on the volume bar */
""", """    for (int k = ui_vol_wheel(dy); k; k += k > 0 ? -1 : 1)
        update_volume(is, k > 0 ? -1 : 1, 0);               /* v100n: a swipe up = louder, as on the volume bar */
""")
edit("""            int steps = FFMAX((int)floor(FFABS(ay) + 0.5), 1), k;

            for (k = 0; k < steps; k++)
                update_volume(is, ay > 0.0 ? -1 : 1, SDL_VOLUME_STEP);      /* v100n: a swipe up = louder, as in the main window */
""", """            for (int k = ui_vol_wheel(ay); k; k += k > 0 ? -1 : 1)
                update_volume(is, k > 0 ? -1 : 1, SDL_VOLUME_STEP);         /* v100n: a swipe up = louder, as in the main window */
""")

# 3. dragging and clicking the bars
edit("""        is->audio_volume = av_clip((int)(f * SDL_MIX_MAXVOLUME / cfg_vol_step + 0.5) * cfg_vol_step,
                                   0, SDL_MIX_MAXVOLUME);
""", """        is->audio_volume = ui_vol_at(f);
""")
edit("""    ui_pb_vol_set(is, (int)(t * SDL_MIX_MAXVOLUME / cfg_vol_step + 0.5) * cfg_vol_step);
""", """    ui_pb_vol_set(is, ui_vol_at(t));
""")
edit("""        is->audio_volume = av_clip((x - ui_ms_vl.x - 8) * SDL_MIX_MAXVOLUME / ui_ms_vw, 0, SDL_MIX_MAXVOLUME);
""", """        is->audio_volume = ui_vol_at(av_clipd((x - ui_ms_vl.x - 8) / (double)FFMAX(ui_ms_vw, 1), 0.0, 1.0));
""")
edit("""    is->audio_volume = av_clip((int)(f * SDL_MIX_MAXVOLUME / cfg_vol_step + 0.5) * cfg_vol_step, 0, SDL_MIX_MAXVOLUME);
""", """    is->audio_volume = ui_vol_at(f);
""")

# 4. what is drawn
edit("vfrac = is->muted ? 0.0 : is->audio_volume / (double)SDL_MIX_MAXVOLUME;",
     "vfrac = is->muted ? 0.0 : ui_vol_frac(is->audio_volume);", 2)
edit("is && !is->muted ? is->audio_volume / 128.0 : 0", "is && !is->muted ? ui_vol_frac(is->audio_volume) : 0", 3)
edit("is->muted ? 0 : is->audio_volume / 128.0", "is->muted ? 0 : ui_vol_frac(is->audio_volume)", 2)
edit("tt->is->muted ? 0 : tt->is->audio_volume / 128.0", "tt->is->muted ? 0 : ui_vol_frac(tt->is->audio_volume)")
edit("(int)((bar.w - bar.h) * vol / (double)SDL_MIX_MAXVOLUME)", "(int)((bar.w - bar.h) * ui_vol_frac(vol))")
edit("ui_vol_anim(spk, by, 1.1 * k, vol / (double)SDL_MIX_MAXVOLUME, 255);",
     "ui_vol_anim(spk, by, 1.1 * k, ui_vol_frac(vol), 255);")
edit("ui_ms_vw, vh, vol / (double)SDL_MIX_MAXVOLUME);", "ui_ms_vw, vh, ui_vol_frac(vol));")
edit('''snprintf(text, sizeof(text), "%d", is->muted ? 0 : is->audio_volume);''',
     '''snprintf(text, sizeof(text), "%d", is->muted ? 0 : ui_vol_step_of(is->audio_volume));''')

# 5. system media controls and the -volume option
edit("""            is->audio_volume = av_clip((int)(f * SDL_MIX_MAXVOLUME + 0.5), 0, SDL_MIX_MAXVOLUME);
""", """            is->audio_volume = ui_vol_at(av_clipd(f, 0.0, 1.0));
""")
edit('''ui_mpris_put("vol\\t%.3f\\n", vol / (double)SDL_MIX_MAXVOLUME);''',
     '''ui_mpris_put("vol\\t%.3f\\n", ui_vol_frac(vol));''')
edit("""    startup_volume = av_clip(SDL_MIX_MAXVOLUME * startup_volume / 100, 0, SDL_MIX_MAXVOLUME);
""", """    startup_volume = ui_vol_lv[ui_vol_step_of(SDL_MIX_MAXVOLUME * startup_volume / 100)];
""")

# 6. the old "Volume step" row leaves the Preferences page (the setting is still read)
edit('''      "Volume change for each Up/Down press (the scale is 0 to 128)",
      "Volume step", SC_PLAYBACK, 0 },
''', '''      "Not used since v110: the volume moves in 14 steps",
      NULL, SC_PLAYBACK, 0 },
''')

if bad:
    sys.exit("Nothing changed. Failed edits:\n  " + "\n  ".join(bad))
open(path, "w", encoding="utf-8").write(src)
print("v110 applied: %d edits" % done)
