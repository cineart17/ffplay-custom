#!/usr/bin/env python3
"""v104: Normalize volume. Run from ~/build/ffmpeg-6.1.1."""
import sys
P = "fftools/ffplay.c"
s = open(P, encoding="utf-8").read()
if "cfg_normalize" in s:
    sys.exit("Already applied")

def edit(name, old, new):
    global s
    if s.count(old) != 1:
        sys.exit("FAILED %s: %d matches, nothing written" % (name, s.count(old)))
    s = s.replace(old, new)
    print("ok:", name)

edit("setting variable", "static int     cfg_eq_on = 0;",
     "static int     cfg_normalize = 0;           /* v104: 1 = songs play at a similar loudness */\nstatic int     cfg_eq_on = 0;")
edit("saved setting", '    { "eq_on", ST_BOOL,',
     '    { "normalize_volume", ST_BOOL, &cfg_normalize, 0, 0, 1, 0, "v104: 1 = normalize volume (Equaliser card)" },\n    { "eq_on", ST_BOOL,')
edit("state", "    int eq_built;",
     "    int norm_built, norm_dyn;   /* v104: the graph has normalizing in it; it is dynaudnorm (holds sound back) */\n    int eq_built;")
edit("filters", "/* The text of the whole chain:",
'''/* v104: a tagged file gets its own fixed gain, any other is levelled as it plays. The limiter catches the peaks. */
static void ui_norm_chain(VideoState *is, char *out, size_t size)
{
    AVDictionary *d[2] = { is->ic->metadata, is->audio_st ? is->audio_st->metadata : NULL };
    const AVDictionaryEntry *e;
    double gain = NAN;
    size_t n = strlen(out);
    int i;

    for (i = 0; i < 2 && isnan(gain); i++) {
        char *end;
        if ((e = av_dict_get(d[i], "REPLAYGAIN_TRACK_GAIN", NULL, 0))) {
            double v = strtod(e->value, &end);
            if (end != e->value)
                gain = v;
        } else if ((e = av_dict_get(d[i], "R128_TRACK_GAIN", NULL, 0))) {
            double v = strtol(e->value, &end, 10) / 256.0 + 5.0;    /* R128 aims 5 dB lower */
            if (end != e->value)
                gain = v;
        }
    }
    is->norm_dyn = isnan(gain);
    if (is->norm_dyn)
        snprintf(out + n, size - n, "%sdynaudnorm=f=200:g=19:p=0.92", n ? "," : "");
    else
        snprintf(out + n, size - n, "%svolume=%.2fdB", n ? "," : "", av_clipd(gain, -24.0, 24.0));
    n = strlen(out);
    snprintf(out + n, size - n, ",alimiter=limit=0.95:level=0");
}

/* The text of the whole chain:''')
edit("flush at end", "        if (got_frame) {\n                tb = (AVRational){1, frame->sample_rate};",
"""        flush = !got_frame && is->norm_dyn && is->agraph &&     /* v104: the last seconds are still inside */
                    is->auddec.finished == is->auddec.pkt_serial;

        if (got_frame || flush) {
                tb = (AVRational){1, frame->sample_rate};""")
edit("flush variable", "    int got_frame = 0;\n    AVRational tb;\n", "    int got_frame = 0;\n    int flush;                  /* v104 */\n    AVRational tb;\n")
edit("rebuild test", """                reconfigure =
                    cmp_audio_fmts(""", """                reconfigure = !flush && (
                    cmp_audio_fmts(""")
edit("rebuild on switch", "av_gettime_relative() - is->play_speed_at > 150000);      /* v93: the speed changed and stayed */",
     "av_gettime_relative() - is->play_speed_at > 150000) ||   /* v93: the speed changed and stayed */\n                    (cfg_normalize != 0) != is->norm_built);")
edit("chain text", "                        use = ui_af_chain(chain, sizeof(chain), eqc, afilters, tempo);\n                        ret = configure_audio_filters(is, use, 1);\n                        if (ret < 0 && eqc[0]) {",
"""                        is->norm_dyn = 0;
                        if (cfg_normalize)
                            ui_norm_chain(is, eqc, sizeof(eqc));
                        use = ui_af_chain(chain, sizeof(chain), eqc, afilters, tempo);
                        ret = configure_audio_filters(is, use, 1);
                        if (ret < 0 && eqc[0]) {
                            is->norm_dyn = 0;""")
edit("remember", "                        is->eq_built = want_eq;",
     "                        is->norm_built = cfg_normalize != 0;\n                        is->eq_built = want_eq;")
edit("feed", "            if ((ret = av_buffersrc_add_frame(is->in_audio_filter, frame)) < 0)",
"""            if (flush) {
                is->norm_dyn = 0;
                last_serial = -1;       /* the graph is used up: the next sound builds a new one */
            }
            if ((ret = av_buffersrc_add_frame(is->in_audio_filter, flush ? NULL : frame)) < 0)""")
edit("row type", "UI_PB_EQBACK,", "UI_PB_EQBACK, UI_PB_EQNORM,")
edit("row in card", "        ui_pb_add(r, &n, UI_PB_EQHEAD, 0, UI_PB_ROW);\n",
     "        ui_pb_add(r, &n, UI_PB_EQHEAD, 0, UI_PB_ROW);\n        ui_pb_add(r, &n, UI_PB_EQNORM, 0, UI_PB_ROW);\n")
edit("click", "        case UI_PB_EQPRE:\n            ui_eq_pre_click(",
     "        case UI_PB_EQNORM:\n            cfg_normalize = !cfg_normalize;\n            settings_save();\n            break;\n        case UI_PB_EQPRE:\n            ui_eq_pre_click(")

# the switch: the Equaliser header's drawing, shared by both rows
a = s.index("static void ui_eq_head(const SDL_Rect *r, int hot)")
b = s.index("\n}\n", a) + 3
head = s[a:b]
body = head.replace("static void ui_eq_head(const SDL_Rect *r, int hot)",
                    "static void ui_eq_switch(const SDL_Rect *r, int hot, const char *name, int on)")
body = body.replace('"Equaliser"', "name").replace("cfg_eq_on", "on")
new = body + """
static void ui_eq_head(const SDL_Rect *r, int hot)
{
    ui_eq_switch(r, hot, "Equaliser", cfg_eq_on);
}
"""
s = s[:a] + new + s[b:]
print("ok: switch drawing")

import re
m = re.findall(r"( +case UI_PB_EQHEAD:[^\n]*\n +ui_eq_head\(([^;]*)\);\n +break;\n)", s)
if len(m) != 1:
    sys.exit("FAILED draw row: %d matches, nothing written" % len(m))
block, args = m[0]
rect, hot = [x.strip() for x in args.split(",", 1)]
s = s.replace(block, block + '        case UI_PB_EQNORM:\n            ui_eq_switch(%s, %s, "Normalize volume", cfg_normalize);\n            break;\n' % (rect, hot))
print("ok: draw row")
open(P, "w", encoding="utf-8").write(s)
print("Done: v104")
