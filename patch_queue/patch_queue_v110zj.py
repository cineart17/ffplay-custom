#!/usr/bin/env python3
# v110zj: General tiles become cards, short names, the HTML's icons. Run in ~/build/ffmpeg-6.1.1
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
if "ui_card_text" in s:
    sys.exit("v110zj already applied")
n = 0

def edit(old, new, count=1):
    # replace exactly `count` matches, else stop before anything is written
    global s, n
    if s.count(old) != count:
        sys.exit("FAILED (nothing written): %r found %d times" % (old[:70], s.count(old)))
    s = s.replace(old, new)
    n += 1

# names, lines and icon paths from the HTML, then a small drawer for those paths
edit("#define UI_CARD_H 118\n", r'''#define UI_CARD_H 118

static const struct { int row; const char *name, *line, *path; } ui_card_text[] = {
    { 2,  "Start fullscreen",    "Opens filling the screen.",        "M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5" },
    { 4,  "Remember volume",     "Starts at the last used level.",   "M4 9h4l5-4v14l-5-4H4zM17 9a4 4 0 010 6" },
    { 14, "Layout",              "Tabs, or a single window.",        "M3 8V5h7v3h11v11H3z" },
    { 15, "Home button",         "Returns to the start screen.",     "M4 11l8-7 8 7v9H4z" },
    { 17, "Resume files",        "Long files continue where left.",  "M4 12a8 8 0 108-8 8 8 0 00-6 3M5 3v4h4M10 9l5 3-5 3z" },
    { 21, "Pause on tab switch", "Playback resumes on return.",      "M7 5h3v14H7zM14 5h3v14h-3z" },
    { 22, "PiP on tab switch",   "Plays on in a small window.",      "M4 4h12v12H4zM8 8h12v12H8z" },
    { 23, "PiP on tab close",    "Small window stays open.",         "M4 4h16v16H4zM12 20v-8h8" },
    { 28, "Load nearby files",   "Subtitles beside the video.",      "M6 3h8l4 4v14H6zM9 13h6M9 17h4" },
    { 31, "Bold",                "Thicker, heavier letters.",        "M7 5h6a3.5 3.5 0 010 7H7zM7 12h7a3.5 3.5 0 010 7H7z" },
    { 32, "Outline",             "A dark edge around letters.",      "M5 19L12 5l7 14M8 14h8" },
    { 33, "Recent files",        "Keeps a list of what was played.", "M3 6h6l2 3h10v10H3z" },
    { 37, "Listening history",   "Stored on this computer only.",    "M5 20V10M12 20V4M19 20v-7" },
    { 41, "One instance",        "For files from file manager.",     "M4 4h16v16H4zM8 8h8v8H8z" }
};

static void ui_disc_aa(double cx, double cy, double r, int cr, int cg, int cb, int a);

/* one soft-edged line with round ends */
static void ui_path_line(double x0, double y0, double x1, double y1, double hw, int c)
{
    double len = hypot(x1 - x0, y1 - y0);
    double off[4] = { -hw - 0.5, -hw + 0.5, hw - 0.5, hw + 0.5 };
    int idx[18], i, k, m = 0;
    SDL_Vertex v[8];

    if (len < 0.01)
        return;
    for (i = 0; i < 8; i++) {
        double o = off[i % 4];

        v[i].position.x = (float)((i < 4 ? x0 : x1) - (y1 - y0) / len * o);
        v[i].position.y = (float)((i < 4 ? y0 : y1) + (x1 - x0) / len * o);
        v[i].color.r = v[i].color.g = v[i].color.b = c;
        v[i].color.a = i % 4 == 1 || i % 4 == 2 ? 255 : 0;
        v[i].tex_coord.x = v[i].tex_coord.y = 0;
    }
    for (k = 0; k < 3; k++) {
        idx[m++] = k;     idx[m++] = k + 1; idx[m++] = k + 4;
        idx[m++] = k + 1; idx[m++] = k + 5; idx[m++] = k + 4;
    }
    SDL_SetRenderDrawBlendMode(renderer, SDL_BLENDMODE_BLEND);
    SDL_RenderGeometry(renderer, NULL, v, 8, idx, 18);
    ui_disc_aa(x0, y0, hw, c, c, c, 255);
    ui_disc_aa(x1, y1, hw, c, c, c, 255);
}

/* draws an SVG path made on a 24 by 24 grid (M L H V A C Z, both cases) */
static void ui_path_icon(const char *d, double ox, double oy, double size, int c)
{
    double k = size / 24.0, hw = 0.9 * k, x = 0, y = 0, sx = 0, sy = 0;
    char cmd = 0;

#define UI_SEG(ax, ay, bx, by) ui_path_line(ox + (ax) * k, oy + (ay) * k, ox + (bx) * k, oy + (by) * k, hw, c)
    while (*d) {
        double a[7] = { 0 }, nx = x, ny = y;
        int i, need, rel, up;

        if (*d == ' ') {
            d++;
            continue;
        }
        if ((*d >= 'A' && *d <= 'Z') || (*d >= 'a' && *d <= 'z'))
            cmd = *d++;
        rel = cmd >= 'a';
        up = rel ? cmd - 32 : cmd;
        need = up == 'M' || up == 'L' ? 2 : up == 'H' || up == 'V' ? 1 : up == 'A' ? 7 : up == 'C' ? 6 : 0;
        for (i = 0; i < need; i++) {
            char *end;

            while (*d == ' ' || *d == ',')
                d++;
            if (up == 'A' && (i == 3 || i == 4)) {     /* the two flags are single digits */
                if (!*d)
                    return;
                a[i] = *d++ - '0';
                continue;
            }
            a[i] = strtod(d, &end);
            if (end == d)
                return;
            d = end;
        }
        if (up == 'Z') {
            UI_SEG(x, y, sx, sy);
            x = sx;
            y = sy;
        } else if (up == 'M') {
            x = sx = a[0] + (rel ? x : 0);
            y = sy = a[1] + (rel ? y : 0);
            cmd = rel ? 'l' : 'L';
        } else if (up == 'L' || up == 'H' || up == 'V') {
            if (up != 'V')
                nx = a[0] + (rel ? x : 0);
            if (up != 'H')
                ny = a[up == 'V' ? 0 : 1] + (rel ? y : 0);
            UI_SEG(x, y, nx, ny);
            x = nx;
            y = ny;
        } else if (up == 'C') {
            double px = x, py = y, bx = rel ? x : 0, by = rel ? y : 0;

            for (i = 1; i <= 12; i++) {
                double t = i / 12.0, u = 1 - t;
                double qx = u*u*u*x + 3*u*u*t*(bx + a[0]) + 3*u*t*t*(bx + a[2]) + t*t*t*(bx + a[4]);
                double qy = u*u*u*y + 3*u*u*t*(by + a[1]) + 3*u*t*t*(by + a[3]) + t*t*t*(by + a[5]);

                UI_SEG(px, py, qx, qy);
                px = qx;
                py = qy;
            }
            x = bx + a[4];
            y = by + a[5];
        } else if (up == 'A') {                  /* circular arcs only: that is all the icons use */
            double r = a[0], hx, hy, h2, f, cx, cy, t0, dt, px = x, py = y;
            int steps;

            nx = a[5] + (rel ? x : 0);
            ny = a[6] + (rel ? y : 0);
            hx = (x - nx) / 2;
            hy = (y - ny) / 2;
            h2 = hx * hx + hy * hy;
            if (h2 < 1e-9)
                continue;
            r = FFMAX(r, sqrt(h2));
            f = sqrt(FFMAX(r * r - h2, 0) / h2) * ((a[3] != 0) == (a[4] != 0) ? -1 : 1);
            cx = (x + nx) / 2 + f * hy;
            cy = (y + ny) / 2 - f * hx;
            t0 = atan2(y - cy, x - cx);
            dt = atan2(ny - cy, nx - cx) - t0;
            if (a[4] != 0 && dt < 0)
                dt += 2 * M_PI;
            if (a[4] == 0 && dt > 0)
                dt -= 2 * M_PI;
            steps = 2 + (int)(fabs(dt) * 6);
            for (i = 1; i <= steps; i++) {
                double qx = cx + r * cos(t0 + dt * i / steps), qy = cy + r * sin(t0 + dt * i / steps);

                UI_SEG(px, py, qx, qy);
                px = qx;
                py = qy;
            }
            x = nx;
            y = ny;
        } else
            return;
    }
#undef UI_SEG
}
''')

# Layout is a card too
edit("    return ui_pref_switch(names, ui_pref_choices(row, names, store, &sel));\n}\n\n/* where a card is",
     "    return row == 14 || ui_pref_switch(names, ui_pref_choices(row, names, store, &sel));\n}\n\n/* where a card is")

# the three old tiles go; the two large cards move up
edit("return row == ui_tile_row[0] || row == ui_tile_row[1] || row == ui_tile_row[2] || row == 1 || row == 6;", "return row == 1 || row == 6;")
edit("y += UI_PG_TILE_H + 8 + UI_PG_PAIR_H + UI_PG_TILE_GAP;", "y += 8 + UI_PG_PAIR_H + UI_PG_TILE_GAP;")
edit("    r.y += r.h + UI_PG_TILE_GAP;\n    r.w = (wide", "    r.w = (wide")
edit("for (t = 0; t < UI_PG_TILES; t++) {", "for (t = 0; t < 0; t++) {       /* v110zj: now cards */", 2)

# the card: HTML name, line and icon; Layout shows its choice; Home needs tabs
edit('            on = sel >= 0 && !strcmp(names[sel], "On");\n',
     '            on = i == 14 ? cfg_tabs : sel >= 0 && !strcmp(names[sel], "On");\n')
edit("            ui_icon(pic[i], r.x + 27, r.y + 27, 26, 245, 245, 245, 235);\n",
     "            {\n"
     "                const char *path = NULL, *title = ui_pref_title(i);\n"
     "                int m;\n\n"
     "                for (m = 0; m < (int)FF_ARRAY_ELEMS(ui_card_text); m++)\n"
     "                    if (ui_card_text[m].row == i) {\n"
     "                        title = ui_card_text[m].name;\n"
     "                        w = ui_card_text[m].line;\n"
     "                        path = ui_card_text[m].path;\n"
     "                    }\n"
     "                if (path)\n"
     "                    ui_path_icon(path, r.x + 14, r.y + 14, 26, i == 15 && !cfg_tabs ? 110 : 242);\n"
     "                else\n"
     "                    ui_icon(pic[i], r.x + 27, r.y + 27, 26, 245, 245, 245, 235);\n"
     '                snprintf(line, sizeof(line), "%s", title);\n'
     "            }\n")
edit('''ui_label(sw.x - 8 - ui_text_width(on ? "On" : "Off", 13), sw.y + 12, on ? "On" : "Off", 13, 245, 245, 245, 190);\n            snprintf(line, sizeof(line), "%s", ui_pref_title(i));\n''',
     '''{\n                const char *st = i == 14 ? (on ? "Tabs" : "Classic") : on ? "On" : "Off";\n                char name[96];\n\n                snprintf(name, sizeof(name), "%s", line);\n                ui_label(sw.x - 8 - ui_text_width(st, 13), sw.y + 12, st, 13, 245, 245, 245, 190);\n                snprintf(line, sizeof(line), "%s", name);\n            }\n''')
edit("        } else if (row >= 0 && ui_is_card(row)) {   /* v110zi: flip the switch */\n",
     "        } else if (row == 15 && !cfg_tabs && ui_is_card(row)) {\n"
     "            ;                                       /* the Home button needs tabs */\n"
     "        } else if (row >= 0 && ui_is_card(row)) {   /* v110zi: flip the switch */\n")

open(P, "w", encoding="utf-8").write(s)
print("v110zj applied: %d edits" % n)
