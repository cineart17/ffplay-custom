#!/usr/bin/env python3
# v103k: Bars and Waves backdrops removed, Rings replaced by interfering Ripples. Run from ~/build/ffmpeg-6.1.1 (on top of v103j).
import sys

F = "fftools/ffplay.c"
s = open(F, encoding="utf-8").read()
if "v103k" in s:
    sys.exit("Already applied (v103k is in " + F + ")")
if "v103j" not in s:
    sys.exit("FAILED: apply patch_queue_v103j.py first. Nothing was written.")

def patch(name, old, new):
    global s
    n = s.count(old)
    if n != 1:
        sys.exit("FAILED: %s (found %d times). Nothing was written." % (name, n))
    s = s.replace(old, new)
    print("ok: " + name)

def cut(name, start, end, new):
    """replace from start up to (not including) end"""
    global s
    if s.count(start) != 1:
        sys.exit("FAILED: %s. Nothing was written." % name)
    a = s.index(start)
    b = s.find(end, a)
    if b < 0:
        sys.exit("FAILED: %s (end not found). Nothing was written." % name)
    s = s[:a] + new + s[b:]
    print("ok: " + name)

patch("choices in the Theme panel", "#define UI_TH_BD    9\n", "#define UI_TH_BD    7\n")
patch("choice names",
r'''"Fireflies", "Rings", "Bars", "None", "Waves" };''',
r'''"Fireflies", "Ripples", "None" };
static const int ui_bd_val[UI_TH_BD] = { 1, 2, 3, 4, 5, 6, 8 };     /* v103k: what settings.conf holds for each */''')
patch("the choice that is on", "int on = i + 1 == FFMAX(cfg_backdrop, 1);", "int on = ui_bd_val[i] == FFMAX(cfg_backdrop, 1);")
patch("picking a choice", "cfg_backdrop = t + 1;", "cfg_backdrop = ui_bd_val[t];")
patch("note in the settings file",
r'''6 = rings, 7 = bars, 8 = none, 9 = waves" },''',
r'''6 = ripples, 8 = none" },''')
patch("setting comment", "6 rings, 7 bars */", "6 ripples, 8 none (v103k) */")
patch("an old Bars or Waves choice becomes Ripples or None",
r'''    cfg_sub_back = cfg_sub_back != 0;''',
r'''    cfg_sub_back = cfg_sub_back != 0;
    if (cfg_backdrop == 7)                      /* v103k: Bars and Waves are gone */
        cfg_backdrop = 6;
    else if (cfg_backdrop == 9)
        cfg_backdrop = 8;''')

# the Waves trace is not needed any more
cut("remove the Waves trace",
    "/* v103h: ffplay's own waveform view, in the theme colour", "/* One frame of the chosen backdrop", "")
patch("remove the trace's song (declaration)",
r'''static VideoState *ui_scope_is;         /* v103h: the song the Waves backdrop traces (NULL = none) */
''', "")
patch("remove the trace's song (cover)", "    ui_scope_is = is;\n    if (!ui_flow_video(is) && ui_fl_scene", "    if (!ui_flow_video(is) && ui_fl_scene")
patch("remove the trace's song (drawn)", "    ui_scope_is = is;\n    return ui_fl_scene(", "    return ui_fl_scene(")
patch("remove the trace's song (idle)", "        ui_scope_is = NULL;\n", "")

patch("None is the plain gradient",
r'''    if (cfg_backdrop == 8 || cfg_backdrop == 9) {   /* v103h: None = a plain gradient; Waves = a trace on black */''',
r'''    if (cfg_backdrop == 8) {                        /* v103h: None = a plain gradient */''')
patch("gradient colour", "cfg_backdrop == 9 ? 0.0 : (i & 2 ? 0.27 : 0.04)", "i & 2 ? 0.27 : 0.04")
patch("end of the gradient",
r'''        if (cfg_backdrop == 9)
            ui_scope(W, H, pale);
''', "")

cut("Rings become Ripples, Bars removed",
    "    } else if (cfg_backdrop == 6) {                 /* Rings",
    "    } else {                                        /* Snow",
r'''    } else if (cfg_backdrop == 6) {                 /* v103k: Ripples */
        ui_fl_ripples(W, H, clock, pale, deep, lvl);
''')

patch("the ripples",
r'''/* One frame of the chosen backdrop''',
r'''/* v103k: Ripples. Drops fall at random spots; each sends out a short train of three waves. The heights of all of them are added
   up over a fine mesh, so where two crests meet the light doubles and where a crest meets a trough it goes out. */
#define UI_RP_N    6            /* drops alive at once */
#define UI_RP_LIFE 15.0         /* seconds each one lasts */
static void ui_fl_ripples(int W, int H, double t, SDL_Color pale, SDL_Color deep, double lvl)
{
    enum { GW = 161, GH = 101 };
    static SDL_Vertex v[GW * GH];
    static int idx[(GW - 1) * (GH - 1) * 6];
    static int made = 0;
    double m = FFMIN(W, H), wl = m * 0.11, speed = m * 0.046;     /* about one crest every 2.4 s */
    double sx[UI_RP_N], sy[UI_RP_N], front[UI_RP_N], amp[UI_RP_N];
    int i, j, k;

    if (!made) {
        for (j = 0, k = 0; j < GH - 1; j++)
            for (i = 0; i < GW - 1; i++) {
                int a = j * GW + i;

                idx[k++] = a;     idx[k++] = a + 1;      idx[k++] = a + GW;
                idx[k++] = a + 1; idx[k++] = a + GW + 1; idx[k++] = a + GW;
            }
        made = 1;
    }
    for (k = 0; k < UI_RP_N; k++) {
        double at = t + UI_RP_LIFE * k / UI_RP_N;
        int round = (int)(at / UI_RP_LIFE);             /* a new spot every time round */
        double age = at - round * UI_RP_LIFE;
        int seed = round * UI_RP_N + k;

        sx[k] = W * (0.08 + 0.84 * ui_fl_rand(seed * 7 + 13));
        sy[k] = H * (0.08 + 0.84 * ui_fl_rand(seed * 11 + 517));
        front[k] = speed * age;
        amp[k] = FFMIN(age / 1.5, 1.0) * (1.0 - age / UI_RP_LIFE);
    }
    for (j = 0; j < GH; j++)
        for (i = 0; i < GW; i++) {
            SDL_Vertex *p = &v[j * GW + i];
            double x = W * i / (double)(GW - 1), y = H * j / (double)(GH - 1), sum = 0.0, light, mix;

            for (k = 0; k < UI_RP_N; k++) {
                double dx = x - sx[k], dy = y - sy[k], u = front[k] - sqrt(dx * dx + dy * dy);

                if (u > 0.0 && u < 3.0 * wl)            /* inside the train */
                    sum += amp[k] * sin(3.14159265 * u / (3.0 * wl)) * sin(6.2831853 * u / wl);
            }
            light = sum > 0.0 ? sum : -sum * 0.18;      /* crests bright, troughs faint */
            mix = av_clipd(light - 0.35, 0.0, 1.0);
            p->position.x = (float)x;
            p->position.y = (float)y;
            p->color.r = (Uint8)(deep.r + (pale.r - deep.r) * mix);
            p->color.g = (Uint8)(deep.g + (pale.g - deep.g) * mix);
            p->color.b = (Uint8)(deep.b + (pale.b - deep.b) * mix);
            p->color.a = (Uint8)av_clipd(light * (150.0 + 60.0 * lvl), 0, 220);
        }
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_ADD);
    SDL_RenderGeometry(renderer, NULL, v, GW * GH, idx, (GW - 1) * (GH - 1) * 6);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
}

/* One frame of the chosen backdrop''')

open(F, "w", encoding="utf-8").write(s)
print("Done: v103k applied")
