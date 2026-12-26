#!/usr/bin/env python3
"""v108f: ReCap charts (main-artist pie, listening clock, plays over time, streak, heatmap) and Edit credits.
Run from ~/build/ffmpeg-6.1.1 (works on the v108e source)."""
import sys

F = "fftools/ffplay.c"
s = open(F, encoding="utf-8").read()
if "v108f" in s:
    print("Already applied")
    sys.exit(0)
if "v108e" not in s:
    sys.exit("This source is not v108e; nothing was changed")


def edit(name, old, new):
    global s
    n = s.count(old)
    if n != 1:
        sys.exit("FAILED: %s (found %d times); nothing was changed" % (name, n))
    s = s.replace(old, new)
    print("ok:", name)


# ----- the text boxes learn three more fields -----
edit("boxes: ids", "UI_TX_HEX, UI_TX_JT, UI_TX_N };", "UI_TX_HEX, UI_TX_JT, UI_TX_R0, UI_TX_R1, UI_TX_R2, UI_TX_N };")
edit("boxes: state", "{0, 0, 0, -1}, {0, 0, 0, -1}, {0, 0, 0, -1} };\nstatic int ui_tx_new,",
     "{0, 0, 0, -1}, {0, 0, 0, -1}, {0, 0, 0, -1},\n    {0, 0, 0, -1}, {0, 0, 0, -1}, {0, 0, 0, -1} };\n"
     "static int ui_rc_ed, ui_rc_ef, ui_rc_efresh;     /* v108f: Edit credits is open; its field with the keys */\n"
     "static int ui_tx_new,")
edit("boxes: when shown", "    if (id == UI_TX_JT)                         /* v106:",
     "    if (ui_rc_on)                               /* v108f: only Edit credits has boxes there */\n"
     "        return ui_rc_ed && id >= UI_TX_R0 && id < UI_TX_N;\n"
     "    if (id >= UI_TX_R0)\n        return 0;\n"
     "    if (id == UI_TX_JT)                         /* v106:")
edit("boxes: keys", "static int ui_tx_focused(void)\n{\n",
     "static int ui_tx_focused(void)\n{\n"
     "    if (ui_tx_shown(UI_TX_R0 + ui_rc_ef))       /* v108f */\n        return UI_TX_R0 + ui_rc_ef;\n")
edit("boxes: focus", "static void ui_tx_focus(int id)\n{\n",
     "static void ui_tx_focus(int id)\n{\n    if (id >= UI_TX_R0)                         /* v108f */\n        ui_rc_ef = id - UI_TX_R0;\n")
edit("boxes: typing", "|| id == UI_TX_HEX || id == UI_TX_JT) {", "|| id == UI_TX_HEX || id == UI_TX_JT || id >= UI_TX_R0) {")

# ----- a pencil for the icon set -----
edit("icon: name", "       UI_IC_RECAP,                             /* v108b */\n",
     "       UI_IC_RECAP,                             /* v108b */\n       UI_IC_PENCIL,                            /* v108f */\n")
edit("icon: drawing", "    case UI_IC_THEME:                           /* v103: a palette: a round board with paint dots */\n",
r"""    case UI_IC_PENCIL: {                        /* v108f: a pencil, point down to the left */
        static const float body[] = { 4, 20, 5, 15, 16, 4, 20, 8, 9, 19, 4, 20 };

        for (int k = 0; k < 10; k += 2)
            ic_seg(body[k], body[k + 1], body[k + 2], body[k + 3]);
        ic_seg(13.5f, 6.5f, 17.5f, 10.5f);
        break;
    }
    case UI_IC_THEME:                           /* v103: a palette: a round board with paint dots */
""")

# ----- data -----
edit("songs carry their credits", "    int other;                          /* v108e: songs: not music (a video of a channel) */\n",
     "    int other;                          /* v108e: songs: not music (a video of a channel) */\n"
     "    char *fk, *mains, *feats;           /* v108f: songs: keys for Edit credits, and the names to edit */\n"
     "    double share;                       /* v108f: artists: plays as a main artist, co-mains share one */\n")
edit("chart data", "static double ui_rc_secs;\n\n/* the form of a name",
r'''static double ui_rc_secs;
#define UI_RC_DAYS   112                 /* v108f: the heatmap: 16 weeks, Monday first */
#define UI_RC_BUCKS  53                  /* plays over time: the most bars */
static int ui_rc_hour[24], ui_rc_heat[UI_RC_DAYS], ui_rc_time[UI_RC_BUCKS];
static int ui_rc_ntime, ui_rc_step = 1, ui_rc_today, ui_rc_day0, ui_rc_run, ui_rc_best;

/* the local calendar day as a number (days since 1970-01-01), and the hour */
static int ui_rc_day(int64_t when, int *hour)
{
    time_t t = (time_t)when;
    struct tm tm = { 0 };
    int y, m, era, yoe, doy;

    localtime_r(&t, &tm);
    if (hour)
        *hour = av_clip(tm.tm_hour, 0, 23);
    y = tm.tm_year + 1900;
    m = tm.tm_mon + 1;
    y -= m <= 2;
    era = y / 400;
    yoe = y - era * 400;
    doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + tm.tm_mday - 1;
    return era * 146097 + yoe * 365 + yoe / 4 - yoe / 100 + doy - 719468;
}

static void ui_rc_date(int day, char *out, size_t size)
{
    time_t t = (time_t)day * 86400 + 43200;
    struct tm tm = { 0 };

    gmtime_r(&t, &tm);
    if (!strftime(out, size, "%e %b", &tm))
        out[0] = 0;
    if (out[0] == ' ')
        memmove(out, out + 1, strlen(out));
}

static int ui_rc_intcmp(const void *a, const void *b)
{
    return *(const int *)a - *(const int *)b;
}

/* the form of a name''')

edit("credit keeps its fix key", "    char tkey[256], skey[512];          /* the title; the title with the first main artist */\n",
     "    char tkey[256], skey[512];          /* the title; the title with the first main artist */\n"
     "    char *fix;                          /* v108f: the key Edit credits saves under */\n")

edit("fixes file", "/* count one play that is in the chosen period */\n",
r'''/* ----- v108f: Edit credits: ~/.config/ffplay-custom/recap_fixes.tsv: key, title, main artists, featured ----- */
#define UI_RC_FIXES 512
static struct { char *key, *title, *mains, *feats; } ui_rc_fx[UI_RC_FIXES];
static int ui_rc_nfx;

static void ui_rc_fx_file(char *out, size_t size)
{
    const char *home = getenv("HOME");

    snprintf(out, size, "%s/.config/ffplay-custom/recap_fixes.tsv", home ? home : "/tmp");
}

static void ui_rc_fx_drop(int i)
{
    av_free(ui_rc_fx[i].key);
    av_free(ui_rc_fx[i].title);
    av_free(ui_rc_fx[i].mains);
    av_free(ui_rc_fx[i].feats);
    memmove(&ui_rc_fx[i], &ui_rc_fx[i + 1], (--ui_rc_nfx - i) * sizeof(ui_rc_fx[0]));
}

static void ui_rc_fx_put(const char *key, const char *title, const char *mains, const char *feats)     /* title NULL = remove */
{
    int i;

    for (i = 0; i < ui_rc_nfx && strcmp(ui_rc_fx[i].key, key); i++);
    if (i < ui_rc_nfx)
        ui_rc_fx_drop(i);
    if (!title || ui_rc_nfx == UI_RC_FIXES)
        return;
    i = ui_rc_nfx++;
    ui_rc_fx[i].key = av_strdup(key);
    ui_rc_fx[i].title = av_strdup(title);
    ui_rc_fx[i].mains = av_strdup(mains);
    ui_rc_fx[i].feats = av_strdup(feats);
    if (!ui_rc_fx[i].key || !ui_rc_fx[i].title || !ui_rc_fx[i].mains || !ui_rc_fx[i].feats)
        ui_rc_fx_drop(i);
}

static void ui_rc_fx_load(void)
{
    char name[PATH_MAX + 64], line[4096], *c[4], *p;
    FILE *f;
    int k;

    while (ui_rc_nfx)
        ui_rc_fx_drop(ui_rc_nfx - 1);
    ui_rc_fx_file(name, sizeof(name));
    if (!(f = fopen(name, "r")))
        return;
    while (fgets(line, sizeof(line), f)) {
        line[strcspn(line, "\n")] = 0;
        for (c[0] = p = line, k = 0; k < 3 && (p = strchr(p, '\t')); c[++k] = p)
            *p++ = 0;
        if (k == 3)
            ui_rc_fx_put(c[0], c[1], c[2], c[3]);
    }
    fclose(f);
}

static void ui_rc_fx_write(void)
{
    char name[PATH_MAX + 64], tmp[PATH_MAX + 80];
    FILE *f;
    int i, ok;

    ui_rc_fx_file(name, sizeof(name));
    snprintf(tmp, sizeof(tmp), "%s.tmp", name);
    if (!(f = fopen(tmp, "w")))
        return;
    for (i = 0; i < ui_rc_nfx; i++)
        fprintf(f, "%s\t%s\t%s\t%s\n", ui_rc_fx[i].key, ui_rc_fx[i].title, ui_rc_fx[i].mains, ui_rc_fx[i].feats);
    ok = !ferror(f);
    ok &= !fclose(f);
    if (!ok || rename(tmp, name))
        remove(tmp);
}

/* applied after every other rule, so it always wins */
static void ui_rc_fix(UiRcCred *r)
{
    char key[600], ch[256], *t, *a, *b;
    int i;

    if (r->music)
        av_strlcpy(key, r->skey, sizeof(key));
    else {
        ui_rc_key(ch, r->channel);
        snprintf(key, sizeof(key), "v:%s;%s", r->tkey, ch);
    }
    r->fix = av_strdup(key);
    for (i = 0; i < ui_rc_nfx && strcmp(ui_rc_fx[i].key, key); i++);
    if (i == ui_rc_nfx)
        return;
    t = av_strdup(ui_rc_fx[i].title);
    a = av_strdup(ui_rc_fx[i].mains);
    b = av_strdup(ui_rc_fx[i].feats);
    if (!t || !a || !b) {
        av_free(t);
        av_free(a);
        av_free(b);
        return;
    }
    av_free(r->title);
    r->title = t;
    if (r->music) {
        av_free(r->mains);
        av_free(r->feats);
        r->mains = a;
        r->feats = b;
    } else {
        av_free(r->channel);
        r->channel = a;
        av_free(b);
    }
}

/* what Edit credits needs to know about a song */
static void ui_rc_song_fix(int i, const char *key, const char *mains, const char *feats)
{
    UiRcTop *t = &ui_rc_song[i];
    size_t l = key ? strlen(key) : 0;
    const char *p;

    av_free(t->mains);
    av_free(t->feats);
    t->mains = av_strdup(mains);
    t->feats = av_strdup(feats);
    if (!l)
        return;
    for (p = t->fk; p && (p = strstr(p, key)); p += l)
        if ((p == t->fk || p[-1] == '\n') && (!p[l] || p[l] == '\n'))
            return;
    {
        char *all = t->fk ? av_asprintf("%s\n%s", t->fk, key) : av_strdup(key);

        if (all) {
            av_free(t->fk);
            t->fk = all;
        }
    }
}

/* count one play that is in the chosen period */
''')

edit("count: videos", "            ui_rc_song[si].other = 1;\n",
     "            ui_rc_song[si].other = 1;\n            ui_rc_song_fix(si, r->fix, r->channel, \"\");      /* v108f */\n")
edit("count: songs", "        ui_rc_song_info(si, r->title, by[0] ? by : \"Unknown artist\", r->path, r->video, r->when);\n",
     "    {\n"
     "        ui_rc_song_info(si, r->title, by[0] ? by : \"Unknown artist\", r->path, r->video, r->when);\n"
     "        ui_rc_song_fix(si, r->fix, r->mains, r->feats);          /* v108f */\n"
     "    }\n")
# the "if (si >= 0)" above now owns the braces
edit("count: main share",
     "    for (p = strtok_r(names, \";\", &sv); p; p = strtok_r(NULL, \";\", &sv), nmain--) {\n        ui_rc_add(ui_rc_art, &ui_rc_nart, p, r->secs, r->when);\n",
     "    mains = nmain;                              /* v108f */\n"
     "    for (p = strtok_r(names, \";\", &sv); p; p = strtok_r(NULL, \";\", &sv), nmain--) {\n"
     "        int ai = ui_rc_add(ui_rc_art, &ui_rc_nart, p, r->secs, r->when);\n\n"
     "        if (ai >= 0 && nmain > 0)\n            ui_rc_art[ai].share += 1.0 / mains;\n")

edit("count: declare", "    int si, nmain = 0;\n", "    int si, nmain = 0, mains;\n")
edit("learn: empty list", "    if (!n || !(v = av_malloc_array(n, sizeof(*v))))\n", "    if (n <= 0 || !(v = av_malloc_array(n, sizeof(*v))))\n")

# ----- loading -----
edit("load: free", "    for (i = 0; i < ui_rc_nsong; i++)\n        av_freep(&ui_rc_song[i].path);\n",
     "    for (i = 0; i < ui_rc_nsong; i++) {\n        av_freep(&ui_rc_song[i].path);\n"
     "        av_freep(&ui_rc_song[i].fk);\n        av_freep(&ui_rc_song[i].mains);\n        av_freep(&ui_rc_song[i].feats);\n    }\n")
edit("load: fixes and chart setup", "    ui_rc_learn(r, n);\n",
r'''    ui_rc_learn(r, n);
    ui_rc_fx_load();                            /* v108f */
    for (i = 0; i < n; i++)
        ui_rc_fix(&r[i]);
    {
        int *days_seen = n > 0 ? av_malloc_array(n, sizeof(*days_seen)) : NULL;
        int nd = 0, first, run = 0;

        memset(ui_rc_hour, 0, sizeof(ui_rc_hour));
        memset(ui_rc_heat, 0, sizeof(ui_rc_heat));
        memset(ui_rc_time, 0, sizeof(ui_rc_time));
        ui_rc_today = ui_rc_day(av_gettime() / 1000000, NULL);
        ui_rc_day0 = ui_rc_today - (ui_rc_today + 3) % 7 - (UI_RC_DAYS - 7);
        first = ui_rc_today;
        for (i = 0; i < n; i++)                 /* the heatmap and the streak look at every period */
            if (r[i].music || ui_rc_all) {
                int d = ui_rc_day(r[i].when, NULL);

                first = FFMIN(first, d);
                if (d >= ui_rc_day0 && d < ui_rc_day0 + UI_RC_DAYS)
                    ui_rc_heat[d - ui_rc_day0]++;
                if (days_seen)
                    days_seen[nd++] = d;
            }
        ui_rc_run = ui_rc_best = 0;
        if (nd)
            qsort(days_seen, nd, sizeof(*days_seen), ui_rc_intcmp);
        for (i = 0; i < nd; i++) {
            if (i && days_seen[i] == days_seen[i - 1])
                continue;
            run = i && days_seen[i] == days_seen[i - 1] + 1 ? run + 1 : 1;
            ui_rc_best = FFMAX(ui_rc_best, run);
            if (days_seen[i] >= ui_rc_today - 1)        /* yesterday still counts: today is not over */
                ui_rc_run = run;
        }
        av_free(days_seen);
        ui_rc_step = ui_rc_per == 2 ? 7 : 1;
        ui_rc_ntime = ui_rc_per == 0 ? 7 : ui_rc_per == 1 ? 30 : 52;
        if (ui_rc_per == 3) {
            ui_rc_step = (ui_rc_today - first) / 40 + 1;
            ui_rc_ntime = (ui_rc_today - first) / ui_rc_step + 1;
        }
    }
''')
edit("load: clock and bars", "            ui_rc_count(&r[i]);\n            if (span)\n",
     "            int hour, d = ui_rc_day(r[i].when, &hour);       /* v108f */\n\n"
     "            ui_rc_hour[hour]++;\n"
     "            ui_rc_time[av_clip(ui_rc_ntime - 1 - (ui_rc_today - d) / ui_rc_step, 0, ui_rc_ntime - 1)]++;\n"
     "            ui_rc_count(&r[i]);\n            if (span)\n")
edit("load: free the keys", "        av_free(r[i].channel);\n    }\n    av_free(r);\n    qsort(",
     "        av_free(r[i].channel);\n        av_free(r[i].fix);\n    }\n    av_free(r);\n    qsort(")

# ----- the screen -----
edit("sizes", "#define UI_RC_SECGAP   22               /* between sections */\n",
r'''#define UI_RC_SECGAP   22               /* between sections */
#define UI_RC_PIE      75               /* v108f: outer radius of the pie */
#define UI_RC_PIEIN    48               /* its hole */
#define UI_RC_SLICES   5                /* artists with a slice of their own */
#define UI_RC_LEGEND   22               /* a legend row */
#define UI_RC_CLOCKIN  34               /* the clock: where the hour bars start */
#define UI_RC_CLOCKLEN 48               /* the longest hour bar */
#define UI_RC_CLOCKBOX 196              /* room for the clock and its numbers */
#define UI_RC_SIDE     640              /* from this width the pie and the clock sit side by side */
#define UI_RC_BARSH    90               /* plays over time */
#define UI_RC_CELL     14               /* a heatmap day */
#define UI_RC_CELLGAP  3
#define UI_RC_PEN      24               /* the Edit credits pencil of a row */
#define UI_RC_EDW      420              /* the Edit credits card */
#define UI_RC_EDPAD    22
#define UI_RC_EDFIELD  58               /* a label with its field */
''')
edit("row room", "#define UI_RC_ROWEND   170", "#define UI_RC_ROWEND   188")
edit("hit kinds", "UI_RC_H_CH, UI_RC_H_CHMORE };",
     "UI_RC_H_CH, UI_RC_H_CHMORE,\n       UI_RC_H_EDIT, UI_RC_H_SAVE, UI_RC_H_CANCEL, UI_RC_H_RESET };")

edit("row pencil", "    nud = ui_rc_spot(x, y, w, UI_RC_LINE, UI_RC_H_SONG, si, &hot);\n    snprintf(t, sizeof(t), \"%d\", rank);\n",
r'''    {                                           /* v108f: the pencil comes first, so its click wins */
        int px = x + w - 100, over, move = ui_rc_spot(px, cy - UI_RC_PEN / 2, UI_RC_PEN, UI_RC_PEN, UI_RC_H_EDIT, si, &over);

        ui_icon(UI_IC_PENCIL, px + 5 + move / 2, cy, 14, 245, 245, 245, over ? 255 : 85);
    }
    nud = ui_rc_spot(x, y, w, UI_RC_LINE, UI_RC_H_SONG, si, &hot);
    snprintf(t, sizeof(t), "%d", rank);
''')

edit("charts and editor", "static void ui_rc_draw(int ww, int wh)\n{\n    static const char *const per[4]",
r'''/* v108f: a smooth ring sector; angles in turns, 0 at the top, going clockwise */
static void ui_rc_arc(double cx, double cy, double r0, double r1, double a0, double a1, int cr, int cg, int cb, int ca)
{
    enum { SEG = 72 };
    SDL_Vertex v[4 * (SEG + 1)];
    int idx[18 * SEG], n = av_clip((int)ceil((a1 - a0) * SEG), 1, SEG), i, k, ni = 0;
    const double rad[4] = { r0 - 0.6, r0 + 0.4, r1 - 0.4, r1 + 0.6 };

    for (i = 0; i <= n; i++) {
        double a = (a0 + (a1 - a0) * i / n) * 2 * M_PI;

        for (k = 0; k < 4; k++) {
            SDL_Vertex *p = &v[4 * i + k];

            p->position.x = cx + sin(a) * rad[k];
            p->position.y = cy - cos(a) * rad[k];
            p->color = (SDL_Color){ cr, cg, cb, k == 0 || k == 3 ? 0 : ca };
            p->tex_coord.x = p->tex_coord.y = 0;
        }
    }
    for (i = 0; i < n; i++)
        for (k = 0; k < 3; k++) {
            int b = 4 * i + k;

            idx[ni++] = b;     idx[ni++] = b + 1; idx[ni++] = b + 4;
            idx[ni++] = b + 1; idx[ni++] = b + 5; idx[ni++] = b + 4;
        }
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_RenderGeometry(renderer, NULL, v, 4 * (n + 1), idx, ni);
}

/* a section title, with the chart's readout at its right end */
static void ui_rc_heading(int x, int y, int w, const char *title, const char *readout)
{
    ui_label(x, y, title, UI_RC_PX_SEC, 245, 245, 245, 255);
    if (readout[0]) {
        char t[320];
        int room = w - ui_text_width(title, UI_RC_PX_SEC) - 16;

        av_strlcpy(t, readout, sizeof(t));
        ui_fit_text(t, UI_RC_PX_SUB, FFMAX(room, 30));
        ui_label(x + w - ui_text_width(t, UI_RC_PX_SUB), y, t, UI_RC_PX_SUB, 245, 245, 245, 170);
    }
}

static int ui_rc_pie(int x, int y, int w, SDL_Point m)
{
    static const Uint8 col[UI_RC_SLICES + 1][3] = { { 0, 0, 0 }, { 110, 150, 235 }, { 80, 190, 160 }, { 235, 170, 80 },
                                                    { 170, 120, 220 }, { 140, 140, 140 } };
    int top[UI_RC_SLICES], n = 0, i, j, k, parts;
    double total = 0, rest, v[UI_RC_SLICES + 1], at = 0, turn = -1, d;
    char read[320] = "";
    int cx = x + UI_RC_PIE, cy = y + 18 + UI_RC_PIE, lx = x + 2 * UI_RC_PIE + 20;

    for (i = 0; i < ui_rc_nart; i++) {
        double s = ui_rc_art[i].share;

        total += s;
        if (s <= 0)
            continue;
        for (j = 0; j < n && ui_rc_art[top[j]].share >= s; j++);
        if (j == UI_RC_SLICES)
            continue;
        n = FFMIN(n + 1, UI_RC_SLICES);
        for (k = n - 1; k > j; k--)
            top[k] = top[k - 1];
        top[j] = i;
    }
    if (total <= 0)
        return y;
    for (i = 0, rest = total; i < n; i++)
        rest -= v[i] = ui_rc_art[top[i]].share;
    parts = n;
    if (rest > 0.01)
        v[parts++] = rest;
    d = hypot(m.x - cx, m.y - cy);
    if (d >= UI_RC_PIEIN && d <= UI_RC_PIE) {
        turn = atan2(m.x - cx, cy - m.y) / (2 * M_PI);
        if (turn < 0)
            turn += 1;
    }
    for (i = 0; i < parts; i++) {
        double to = at + v[i] / total;
        int c = i < n ? i : UI_RC_SLICES, hot, cr, cg, cb;
        int ly = y + 28 + i * UI_RC_LEGEND;
        const char *name = i < n ? ui_rc_art[top[i]].name : "Others";
        SDL_Rect row = { lx, ly - UI_RC_LEGEND / 2, FFMAX(x + w - lx, 1), UI_RC_LEGEND }, dot = { lx, ly - 5, 10, 10 };
        char pct[16];

        hot = (turn >= at && turn < to) || SDL_PointInRect(&m, &row);
        cr = c ? col[c][0] : cfg_bar_r;
        cg = c ? col[c][1] : cfg_bar_g;
        cb = c ? col[c][2] : cfg_bar_b;
        ui_rc_arc(cx, cy, UI_RC_PIEIN, UI_RC_PIE + (hot ? 4 : 0), at + (parts > 1 ? 0.003 : 0), FFMAX(to - (parts > 1 ? 0.003 : 0), at + 0.004),
                  cr, cg, cb, hot ? 255 : 215);
        SDL_SetRenderDrawColor(renderer, cr, cg, cb, 255);
        ui_pill(&dot);
        snprintf(pct, sizeof(pct), "%d%%", (int)lround(100 * v[i] / total));
        if (w - (lx - x) > 80) {
            ui_rc_text(lx + 18 + (hot ? 3 : 0), ly, name, UI_RC_PX_SUB, FFMAX(w - (lx - x) - 66, 20), hot ? 255 : 215);
            ui_label(x + w - ui_text_width(pct, UI_RC_PX_SUB), ly, pct, UI_RC_PX_SUB, 245, 245, 245, 140);
        }
        if (hot)
            snprintf(read, sizeof(read), "%s  \xc2\xb7  %s", name, pct);
        at = to;
    }
    ui_rc_heading(x, y, w, "Main artists", read);
    return y + 18 + 2 * UI_RC_PIE + UI_RC_SECGAP;
}

static int ui_rc_clock(int x, int y, int w, SDL_Point m)
{
    static const char *const num[4] = { "00", "06", "12", "18" };
    int cx = x + w / 2, cy = y + 18 + UI_RC_CLOCKBOX / 2, i, max = 1, at = -1, edge = UI_RC_CLOCKIN + UI_RC_CLOCKLEN + 10;
    double d = hypot(m.x - cx, m.y - cy);
    char read[64] = "";

    for (i = 0; i < 24; i++)
        max = FFMAX(max, ui_rc_hour[i]);
    if (d >= UI_RC_CLOCKIN - 8 && d <= edge) {
        double turn = atan2(m.x - cx, cy - m.y) / (2 * M_PI);

        at = (int)floor((turn < 0 ? turn + 1 : turn) * 24 + 0.5) % 24;
        snprintf(read, sizeof(read), "%02d:00  \xc2\xb7  %d %s", at, ui_rc_hour[at], ui_rc_hour[at] == 1 ? "play" : "plays");
    }
    for (i = 0; i < 24; i++) {
        double len = 3 + (double)(UI_RC_CLOCKLEN - 3) * ui_rc_hour[i] / max + (i == at ? 3 : 0);

        ui_rc_arc(cx, cy, UI_RC_CLOCKIN, UI_RC_CLOCKIN + len, (i - 0.32) / 24, (i + 0.32) / 24,
                  cfg_bar_r, cfg_bar_g, cfg_bar_b, i == at ? 255 : ui_rc_hour[i] ? 205 : 70);
    }
    ui_label(cx - ui_text_width(num[0], UI_RC_PX_SMALL) / 2, cy - edge, num[0], UI_RC_PX_SMALL, 245, 245, 245, 130);
    ui_label(cx + edge - 4, cy, num[1], UI_RC_PX_SMALL, 245, 245, 245, 130);
    ui_label(cx - ui_text_width(num[2], UI_RC_PX_SMALL) / 2, cy + edge, num[2], UI_RC_PX_SMALL, 245, 245, 245, 130);
    ui_label(cx - edge + 4 - ui_text_width(num[3], UI_RC_PX_SMALL), cy, num[3], UI_RC_PX_SMALL, 245, 245, 245, 130);
    ui_rc_heading(x, y, w, "Listening clock", read);
    return y + 18 + UI_RC_CLOCKBOX + UI_RC_SECGAP;
}

static int ui_rc_bars(int x, int y, int w, SDL_Point m)
{
    int i, max = 1, n = ui_rc_ntime, base = y + 22 + UI_RC_BARSH;
    int ink = ui_ink_dark ? 0 : 255;
    char read[96] = "", a[24], b[24];

    if (n < 1)
        return y;
    for (i = 0; i < n; i++)
        max = FFMAX(max, ui_rc_time[i]);
    for (i = 0; i < n; i++) {
        int x0 = x + i * w / n, x1 = x + (i + 1) * w / n, bw = av_clip(x1 - x0 - 3, 1, 26);
        int h = ui_rc_time[i] ? FFMAX(ui_rc_time[i] * UI_RC_BARSH / max, 4) : 2;
        SDL_Rect col = { x0, y + 14, x1 - x0, UI_RC_BARSH + 12 }, bar = { x0 + (x1 - x0 - bw) / 2, base - h, bw, h };
        int hot = SDL_PointInRect(&m, &col), last = ui_rc_today - (n - 1 - i) * ui_rc_step;

        if (ui_rc_time[i])
            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, hot ? 255 : 200);
        else
            SDL_SetRenderDrawColor(renderer, ink, ink, ink, hot ? 80 : 40);
        ui_rr_fill(&bar, FFMIN(3, FFMIN(bw, h) / 2));
        if (hot) {
            ui_rc_date(last - ui_rc_step + 1, a, sizeof(a));
            ui_rc_date(last, b, sizeof(b));
            snprintf(read, sizeof(read), "%s%s%s  \xc2\xb7  %d %s", a, ui_rc_step > 1 ? " to " : "",
                     ui_rc_step > 1 ? b : "", ui_rc_time[i], ui_rc_time[i] == 1 ? "play" : "plays");
        }
    }
    ui_rc_date(ui_rc_today - n * ui_rc_step + 1, a, sizeof(a));
    ui_label(x, base + 14, a, UI_RC_PX_SMALL, 245, 245, 245, 130);
    ui_label(x + w - ui_text_width("Today", UI_RC_PX_SMALL), base + 14, "Today", UI_RC_PX_SMALL, 245, 245, 245, 130);
    ui_rc_heading(x, y, w, "Plays over time", read);
    return base + 28 + UI_RC_SECGAP;
}

static int ui_rc_weeks(int x, int y, int w, SDL_Point m)
{
    int i, max = 1, step = UI_RC_CELL + UI_RC_CELLGAP, ink = ui_ink_dark ? 0 : 255;
    char read[64] = "", t[96], a[24];

    for (i = 0; i < UI_RC_DAYS; i++)
        max = FFMAX(max, ui_rc_heat[i]);
    for (i = 0; i < UI_RC_DAYS && ui_rc_day0 + i <= ui_rc_today; i++) {
        SDL_Rect c = { x + i / 7 * step, y + 20 + i % 7 * step, UI_RC_CELL, UI_RC_CELL };
        int hot = SDL_PointInRect(&m, &c);

        if (ui_rc_heat[i])
            SDL_SetRenderDrawColor(renderer, cfg_bar_r, cfg_bar_g, cfg_bar_b, hot ? 255 : 80 + 170 * ui_rc_heat[i] / max);
        else
            SDL_SetRenderDrawColor(renderer, ink, ink, ink, hot ? 70 : 28);
        ui_rr_fill(&c, 3);
        if (hot) {
            ui_rc_date(ui_rc_day0 + i, a, sizeof(a));
            snprintf(read, sizeof(read), "%s  \xc2\xb7  %d %s", a, ui_rc_heat[i], ui_rc_heat[i] == 1 ? "play" : "plays");
        }
    }
    ui_rc_heading(x, y, w, "Last 16 weeks", read);
    y += 20 + 7 * step + 12;
    snprintf(t, sizeof(t), "Longest streak: %d %s  \xc2\xb7  Now: %d %s", ui_rc_best, ui_rc_best == 1 ? "day" : "days",
             ui_rc_run, ui_rc_run == 1 ? "day" : "days");
    ui_rc_text(x, y, t, UI_RC_PX_SUB, w, 170);
    return y + 14 + UI_RC_SECGAP;
}

static int ui_rc_charts(int x, int y, int w)
{
    SDL_Point m;

    SDL_GetMouseState(&m.x, &m.y);
    if (!SDL_PointInRect(&m, &ui_rc_body) || ui_rc_ed)
        m.x = m.y = -10000;
    if (w >= UI_RC_SIDE) {
        int half = (w - UI_RC_PAD) / 2;
        int a = ui_rc_pie(x, y, half, m), b = ui_rc_clock(x + half + UI_RC_PAD, y, half, m);

        y = FFMAX(a, b);
    } else {
        y = ui_rc_pie(x, y, w, m);
        y = ui_rc_clock(x, y, w, m);
    }
    y = ui_rc_bars(x, y, w, m);
    return ui_rc_weeks(x, y, w, m);
}

/* ----- v108f: the Edit credits card ----- */
static char ui_rc_et[3][512];
static int ui_rc_ecur[3], ui_rc_esong, ui_rc_nfield;
static char *ui_rc_ekeys;

static void ui_rc_ed_close(void)
{
    ui_rc_ed = 0;
    ui_txm = -1;
    av_freep(&ui_rc_ekeys);
}

static void ui_rc_ed_open(int si)
{
    const UiRcTop *s;
    int i;

    if (si < 0 || si >= ui_rc_nsong || !ui_rc_song[si].fk)
        return;
    s = &ui_rc_song[si];
    ui_rc_ed_close();
    if (!(ui_rc_ekeys = av_strdup(s->fk)))
        return;
    ui_rc_esong = si;
    ui_rc_nfield = s->other ? 2 : 3;
    av_strlcpy(ui_rc_et[0], s->name, 256);
    av_strlcpy(ui_rc_et[1], s->mains ? s->mains : "", sizeof(ui_rc_et[1]));
    av_strlcpy(ui_rc_et[2], s->feats ? s->feats : "", sizeof(ui_rc_et[2]));
    for (i = 0; i < 3; i++) {
        ui_rc_ecur[i] = (int)strlen(ui_rc_et[i]);
        ui_tx[UI_TX_R0 + i].anc = -1;
    }
    ui_rc_ef = 0;
    ui_rc_efresh = 1;
    ui_rc_ed = 1;
    SDL_StartTextInput();
}

/* "A ; B;" becomes "A;B" */
static void ui_rc_names(char *s)
{
    char *in = s, *out = s;

    while (*in) {
        size_t l = strcspn(in, ";");
        char *from = in, *to = in + l;

        in += l + (in[l] == ';');
        while (from < to && *from == ' ')
            from++;
        while (to > from && to[-1] == ' ')
            to--;
        if (to == from)
            continue;
        if (out != s)
            *out++ = ';';
        memmove(out, from, to - from);
        out += to - from;
    }
    *out = 0;
}

/* save 1: keep what is typed; 0: forget the fix, back to what the rules say */
static void ui_rc_ed_done(int save)
{
    char *p, *sv = NULL;
    int scroll = ui_rc_scroll, art = ui_rc_art_open, ch = ui_rc_open_ch, side = ui_rc_side, other = ui_rc_nfield == 2;
    char *title = ui_rc_trim(ui_rc_et[0]), *mains = ui_rc_trim(ui_rc_et[1]);
    const char *feats = other ? "" : ui_rc_trim(ui_rc_et[2]);
    char page[256] = "";

    if (!ui_rc_ekeys || (save && !title[0]))
        return;                                 /* a song needs a name */
    if (!other) {
        ui_rc_names(ui_rc_et[1]);
        ui_rc_names(ui_rc_et[2]);
        mains = ui_rc_et[1];
        feats = ui_rc_et[2];
    }
    if (art >= 0 && art < (ch ? ui_rc_nch : ui_rc_nart))
        av_strlcpy(page, (ch ? ui_rc_ch : ui_rc_art)[art].key, sizeof(page));
    ui_rc_fx_load();
    for (p = strtok_r(ui_rc_ekeys, "\n", &sv); p; p = strtok_r(NULL, "\n", &sv))
        ui_rc_fx_put(p, save ? title : NULL, other && !mains[0] ? "No channel" : mains, feats);
    ui_rc_fx_write();
    ui_rc_ed_close();
    ui_rc_load();
    ui_rc_scroll = scroll;                      /* stay where you were */
    ui_rc_side = side;
    for (int i = 0; page[0] && i < (ch ? ui_rc_nch : ui_rc_nart); i++)
        if (!strcmp((ch ? ui_rc_ch : ui_rc_art)[i].key, page))
            ui_rc_art_open = i, ui_rc_open_ch = ch;
}

static void ui_rc_ed_draw(const SDL_Rect *area)
{
    static const char *const music[3] = { "Song", "Main artists, separated by ;", "Featured, separated by ;" };
    static const char *const video[2] = { "Title", "Channel" };
    int h = 2 * UI_RC_EDPAD + 30 + ui_rc_nfield * UI_RC_EDFIELD + 36, ink = ui_ink_dark, i, x, y, w, fy, c;
    SDL_Rect card = { 0, 0, FFMIN(UI_RC_EDW, area->w - 16), h };
    int64_t now = av_gettime_relative();

    ui_rc_nhit = 0;                             /* nothing behind the card can be clicked */
    card.x = area->x + (area->w - card.w) / 2;
    card.y = area->y + FFMAX((area->h - card.h) / 2, 4);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(renderer, 0, 0, 0, 120);
    ui_tab_card(area);
    ui_ink_dark = 0;
    ui_glass(&card, UI_RC_RAD);
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    c = ui_ink_dark ? 20 : 245;
    x = card.x + UI_RC_EDPAD;
    w = card.w - 2 * UI_RC_EDPAD;
    y = card.y + UI_RC_EDPAD + 6;
    ui_label(x, y, "Edit credits", UI_RC_PX_SUM, 245, 245, 245, 255);
    for (i = 0, y += 26; i < ui_rc_nfield; i++, y += UI_RC_EDFIELD) {
        int id = UI_TX_R0 + i, st, on = i == ui_rc_ef;
        SDL_Rect box;
        char t[512];

        ui_label(x, y + 6, ui_rc_nfield == 2 ? video[i] : music[i], UI_RC_PX_SMALL, 245, 245, 245, 140);
        fy = y + 30;
        box = (SDL_Rect){ x, fy - 14, w, 30 };
        st = ui_ed_start(ui_rc_et[i], av_clip(ui_rc_ecur[i], 0, (int)strlen(ui_rc_et[i])), UI_RC_PX_SEC, w - 8);
        ui_tx_reg(id, ui_rc_et[i], i ? (int)sizeof(ui_rc_et[i]) - 1 : 255, &ui_rc_ecur[i], &box, x, st, UI_RC_PX_SEC,
                  on && ui_rc_efresh ? &ui_rc_efresh : NULL);
        av_strlcpy(t, ui_rc_et[i] + st, sizeof(t));
        ui_fit_text(t, UI_RC_PX_SEC, w - 4);
        if (on)
            ui_tx_sel(id, x, fy, UI_RC_PX_SEC, st, w - 4);
        if (t[0])
            ui_label(x, fy, t, UI_RC_PX_SEC, 245, 245, 245, 255);
        SDL_SetRenderDrawColor(renderer, on ? cfg_bar_r : c, on ? cfg_bar_g : c, on ? cfg_bar_b : c, on ? 220 : 60);
        SDL_RenderDrawLine(renderer, x, fy + 15, x + w, fy + 15);
        ui_ib_add(&box);
        if (on && (now / 500000) % 2 == 0) {
            int cx = x + ui_ed_cx(ui_rc_et[i], st, ui_rc_ecur[i], UI_RC_PX_SEC) + 1;

            SDL_SetRenderDrawColor(renderer, c, c, c, 220);
            SDL_RenderDrawLine(renderer, cx, fy - 10, cx, fy + 10);
        }
    }
    y += 16;
    ui_rc_word(x, y, "Reset", 0, UI_RC_H_RESET, 0);
    ui_rc_word(x + w - ui_text_width("Save", UI_RC_PX_WORD), y, "Save", 1, UI_RC_H_SAVE, 0);
    ui_rc_word(x + w - ui_text_width("Save", UI_RC_PX_WORD) - 28 - ui_text_width("Cancel", UI_RC_PX_WORD), y, "Cancel", 0, UI_RC_H_CANCEL, 0);
    ui_ink_dark = ink;
}

static void ui_rc_draw(int ww, int wh)
{
    static const char *const per[4]''')

edit("hover off under the card", "           (kind <= UI_RC_H_ALL || SDL_PointInRect(&pt, &ui_rc_body));\n",
     "           (kind <= UI_RC_H_ALL || kind >= UI_RC_H_SAVE || SDL_PointInRect(&pt, &ui_rc_body));\n")
edit("show the charts", "        ui_label(x, y, ui_rc_all ? \"Most played and watched\" : \"Top songs\",",
     "        y = ui_rc_charts(x, y + 8, w);              /* v108f */\n"
     "        ui_label(x, y, ui_rc_all ? \"Most played and watched\" : \"Top songs\",")
edit("show the card", "    ui_rc_scroll = av_clip(ui_rc_scroll, 0, ui_rc_max);\n    SDL_RenderSetClipRect(renderer, NULL);\n",
     "    ui_rc_scroll = av_clip(ui_rc_scroll, 0, ui_rc_max);\n    SDL_RenderSetClipRect(renderer, NULL);\n"
     "    if (ui_rc_ed)                               /* v108f */\n        ui_rc_ed_draw(&r);\n")

# ----- events -----
edit("open and close without the card", "    ui_rc_on = !ui_rc_on;\n    if (ui_rc_on) {\n",
     "    ui_rc_on = !ui_rc_on;\n    ui_rc_ed_close();                           /* v108f */\n    if (ui_rc_on) {\n")
edit("events: the card", "    else if (!ui_rc_on)\n        return 0;\n",
r'''    else if (!ui_rc_on)
        return 0;
    else if (ui_rc_ed) {                        /* v108f: the card has the mouse and the keys */
        SDL_Keycode k = e->type == SDL_KEYDOWN ? e->key.keysym.sym : 0;

        if ((e->type == SDL_MOUSEBUTTONDOWN || e->type == SDL_MOUSEBUTTONUP) && e->button.y < UI_RC_TOP)
            return 0;
        if (ui_txm < 0 && k == SDLK_ESCAPE)
            ui_rc_ed_close();
        else if (ui_txm < 0 && (k == SDLK_RETURN || k == SDLK_KP_ENTER))
            ui_rc_ed_done(1);
        else if (ui_txm < 0 && k == SDLK_TAB) {
            ui_rc_ef = (ui_rc_ef + (e->key.keysym.mod & KMOD_SHIFT ? ui_rc_nfield - 1 : 1)) % ui_rc_nfield;
            ui_rc_efresh = 1;
        } else if (!ui_tx_event(is, (SDL_Event *)e)) {
            if (e->type == SDL_MOUSEBUTTONDOWN && e->button.button == SDL_BUTTON_LEFT) {
                SDL_Point pt = { e->button.x, e->button.y };

                for (i = 0; i < ui_rc_nhit; i++) {
                    int kind = ui_rc_hit[i].kind;

                    if (!SDL_PointInRect(&pt, &ui_rc_hit[i].r) || kind < UI_RC_H_SAVE)
                        continue;
                    if (kind == UI_RC_H_CANCEL)
                        ui_rc_ed_close();
                    else
                        ui_rc_ed_done(kind == UI_RC_H_SAVE);
                    break;
                }
            } else if (e->type != SDL_KEYDOWN && e->type != SDL_KEYUP && e->type != SDL_TEXTINPUT &&
                       e->type != SDL_MOUSEBUTTONDOWN && e->type != SDL_MOUSEBUTTONUP && e->type != SDL_MOUSEMOTION &&
                       e->type != SDL_MOUSEWHEEL)
                return 0;
        }
    }
''')
edit("events: right click",
     "        for (i = 0; e->button.button == SDL_BUTTON_LEFT && i < ui_rc_nhit; i++) {\n            const UiRcHit *h = &ui_rc_hit[i];\n",
     "        for (i = 0; e->button.button == SDL_BUTTON_RIGHT && i < ui_rc_nhit; i++)      /* v108f */\n"
     "            if ((ui_rc_hit[i].kind == UI_RC_H_SONG || ui_rc_hit[i].kind == UI_RC_H_EDIT) &&\n"
     "                SDL_PointInRect(&pt, &ui_rc_hit[i].r) && SDL_PointInRect(&pt, &ui_rc_body)) {\n"
     "                ui_rc_ed_open(ui_rc_hit[i].idx);\n                break;\n            }\n"
     "        for (i = 0; e->button.button == SDL_BUTTON_LEFT && i < ui_rc_nhit; i++) {\n            const UiRcHit *h = &ui_rc_hit[i];\n")
edit("events: pencil", "            else if (h->kind == UI_RC_H_MORE)\n                ui_rc_more ^= 1;\n",
     "            else if (h->kind == UI_RC_H_MORE)\n                ui_rc_more ^= 1;\n"
     "            else if (h->kind == UI_RC_H_EDIT)\n                ui_rc_ed_open(h->idx);\n")

open(F, "w", encoding="utf-8").write(s)
print("Done: v108f applied")
