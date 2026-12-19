#!/usr/bin/env python3
# v101v: the album artwork on the music screen is drawn from a picture with square corners, so its corners are
# exactly the ones the drawing gives it (the frame's curve and radius). Before, every square cover had a rounded
# cut baked into its pixels (a circle of a 11th of its size, about 58 px here) that was always rounder than the
# frame, whatever radius was asked for. The other views keep the baked corners as they were.
# Run from ~/build/ffmpeg-6.1.1, on top of v101u.
import sys

P = "fftools/ffplay.c"
s = open(P, encoding="utf-8", errors="surrogateescape").read()

if "v101v: a picture with square corners" in s:
    sys.exit("Already applied")


def sub(old, new, label):
    """Replace one exact piece of text (must occur exactly once)."""
    global s
    if s.count(old) != 1:
        sys.exit("FAILED (%s): anchor found %d times (is v101u applied?), nothing written" % (label, s.count(old)))
    s = s.replace(old, new)
    print("ok:", label)


# 1. the cover record gets a second texture: the same picture with square corners
sub("    SDL_Texture *tex;\n    uint8_t *npx;               /* a video frame in its own shape (rounded corners), for the video tiles */\n",
    "    SDL_Texture *tex;\n    SDL_Texture *sqtex;         /* v101v: a picture with square corners (tex has them rounded off), for the music screen's artwork */\n"
    "    uint8_t *npx;               /* a video frame in its own shape (rounded corners), for the video tiles */\n",
    "cover record")

# 2. the rounding of the corners moves out of the reader into a function that runs when the texture is made
sub("/* Read a picture for a file: RGBA pixels, at most 256 on the long side. NULL if there is none. */\n",
    r'''/* v101v: the transparent corners baked into a square picture (a circle of a 11th of its size), as the reader used to do */
static void ui_cov_bake(uint8_t *out, int sz)
{
    int rr = sz / 11, x, y, k;

    for (y = 0; y < rr; y++)
        for (x = 0; x < rr; x++) {
            double dxx = rr - x - 0.5, dyy = rr - y - 0.5;
            double cov = av_clipd(rr - sqrt(dxx * dxx + dyy * dyy) + 0.5, 0.0, 1.0);
            int at[4] = { y * sz + x, y * sz + sz - 1 - x, (sz - 1 - y) * sz + x, (sz - 1 - y) * sz + sz - 1 - x };

            for (k = 0; k < 4; k++)
                out[at[k] * 4 + 3] = (uint8_t)(out[at[k] * 4 + 3] * cov);
        }
}

''' + "/* Read a picture for a file: RGBA pixels, at most 256 on the long side. NULL if there is none. */\n",
    "bake function")

a = s.index("    if (*ow == *oh && *ow >= 64) {      /* round the corners: the transparent corners are baked into the picture */\n")
b = s.index("end:\n", a)
if s.count("    if (*ow == *oh && *ow >= 64) {      /* round the corners: the transparent corners are baked into the picture */\n") != 1:
    sys.exit("FAILED (reader): anchor not found exactly once (is v101u applied?), nothing written")
s = s[:a] + "    /* v101v: the corners are rounded later (ui_cov_bake, when the texture is made), so a square copy can be kept too */\n" + s[b:]
print("ok: reader no longer bakes")

# 3. when the texture is made: the square copy first, then the rounded one the other views use
sub("            c->tex = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_RGBA32, SDL_TEXTUREACCESS_STATIC, c->w, c->h);\n            if (c->tex) {\n                SDL_UpdateTexture(c->tex, NULL, c->px, c->w * 4);\n",
    "            if (c->px && c->w == c->h && c->w >= 64) {      /* v101v: a picture with square corners, then the rounded one */\n"
    "                c->sqtex = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_RGBA32, SDL_TEXTUREACCESS_STATIC, c->w, c->h);\n"
    "                if (c->sqtex) {\n"
    "                    SDL_UpdateTexture(c->sqtex, NULL, c->px, c->w * 4);\n"
    "                    SDL_SetTextureBlendMode(c->sqtex, SDL_BLENDMODE_BLEND);\n"
    "                }\n"
    "                ui_cov_bake(c->px, c->w);\n"
    "            }\n"
    "            c->tex = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_RGBA32, SDL_TEXTUREACCESS_STATIC, c->w, c->h);\n            if (c->tex) {\n                SDL_UpdateTexture(c->tex, NULL, c->px, c->w * 4);\n",
    "texture making")

# 4. the accessor
sub("/* The picture of a video file in its own shape (rounded corners), or NULL if it is not a video or is still being read */\n",
    r'''/* v101v: the cover with square corners (NULL if there is none, or it is still being read) */
static SDL_Texture *ui_cov_sq(const char *path)
{
    SDL_Texture *t = NULL;
    int i;

    if (!path || !ui_cov_mu)
        return NULL;
    SDL_LockMutex(ui_cov_mu);
    for (i = 0; i < ui_cov_n; i++)
        if (!strcmp(ui_cov[i].path, path)) {
            if (ui_cov[i].state == 2)
                t = ui_cov[i].sqtex;
            break;
        }
    SDL_UnlockMutex(ui_cov_mu);
    return t;
}

''' + "/* The picture of a video file in its own shape (rounded corners), or NULL if it is not a video or is still being read */\n",
    "accessor")

# 5. the two places the artwork is drawn
sub("                    ui_flow_quad_sq(cov, &c2, (int)(255 * ge), 255, 0.0, rad);   /* v101u: the frame's curve */\n",
    "                    ui_flow_quad_sq(ui_cov_sq(path) ? ui_cov_sq(path) : cov, &c2, (int)(255 * ge), 255, 0.0, rad);   /* v101v: square corners in, the frame's curve out */\n",
    "artwork, music screen")
sub("                ui_flow_quad_sq(cov, &ab, aa, 255, 0.0, rad);   /* v101u: the frame's curve */\n",
    "                ui_flow_quad_sq(ui_cov_sq(path) ? ui_cov_sq(path) : cov, &ab, aa, 255, 0.0, rad);   /* v101v: square corners in, the frame's curve out */\n",
    "artwork, other view")

open(P, "w", encoding="utf-8", errors="surrogateescape").write(s)
print("v101v applied")
