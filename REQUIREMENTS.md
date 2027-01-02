# Requirements

ffplay-custom is a patched FFmpeg `ffplay`, so it needs what FFmpeg's `ffplay` needs, plus a few extras for the
features we added. On Ubuntu or elementary OS, one command installs everything:

```
./scripts/install-deps.sh          # to build and run
./scripts/install-deps.sh --run    # only to run a finished build
```

## To run the player

| Tool | Package (apt) | What it is for |
|---|---|---|
| zenity | `zenity` | The system file dialog, used for artwork **From file** and when the built-in file picker is switched off. |
| python3-mutagen | `python3-mutagen` | Lets `ffplay-fetch` read tags and write details and artwork. Playback works without it. |
| python3 and python3-gi | `python3 python3-gi gir1.2-glib-2.0` | The `ffplay-mpris` helper, which shows the player in the desktop's sound menu and answers media keys. Without it everything else still works. |
| SDL2 and SDL2_ttf | `libsdl2-2.0-0 libsdl2-ttf-2.0-0` | The window, the drawing and the text. |
| fontconfig and a font | `fontconfig fonts-dejavu-core` | The text font. Fontconfig also lists your installed fonts for the Theme section. The player asks it for your system's sans-serif font and falls back to DejaVu Sans. You can set your own in `~/.config/ffplay-custom/settings.conf`. |
| dav1d | `libdav1d7` (`libdav1d6` on Debian 12, `libdav1d5` on Ubuntu 22.04) | AV1 video, because the build is configured with `--enable-libdav1d`. |
| udisks2 and gio | `udisks2 libglib2.0-bin` | Mounting and unmounting drives in the file picker. |
| dbus-send and xdg-open | `dbus-bin xdg-utils` | Show in Files. |
| CA certificates | `ca-certificates` | Secure connections for the optional online lookups. |
| polkit | already on a desktop install | Permission to mount drives. See `ffplay-custom-allow-mounting`. |
| lsblk | `util-linux` (already installed) | Listing drives. |
| A sound server | PipeWire or PulseAudio (already on a desktop install) | Sound. The crossfade plays two streams at once, which these allow. |
| A D-Bus session | already on a desktop install | Only for the media controls. |

`./scripts/install.sh` and the packages install both helpers for you. By hand, put them somewhere on your `PATH`, for
example `~/.local/bin`, and make them executable:

```
install -m 755 tools/ffplay-mpris ~/.local/bin/ffplay-mpris
install -m 755 tools/ffplay-fetch ~/.local/bin/ffplay-fetch
```

The optional logo for the idle screen goes in `~/.config/ffplay-custom/logo.png`.

## AppImage

Needs glibc 2.35 or newer. SDL2, SDL2_ttf, dav1d and Mutagen are inside. From your system it uses `python3` (`python3-gi` for
media keys), `zenity`, `fontconfig` with a font, `udisks2`, `gio`, `dbus-send`, `xdg-open` and CA certificates.

## Fedora

The `.rpm` pulls in what it needs. The names differ from apt: `zenity`, `python3-gobject`, `fontconfig`,
`dejavu-sans-fonts`, SDL2, SDL2_ttf, `libdav1d`, `python3-mutagen` and `udisks2`. `scripts/make-rpm.sh` installs the build packages inside its own
container, so all you need on your computer is `podman` (or `docker`).

## To build the player

| Tool | Package (apt) | What it is for |
|---|---|---|
| Compiler and make | `build-essential` | Building FFmpeg. |
| pkg-config | `pkg-config` | Finding the libraries below. |
| nasm | `nasm` | FFmpeg's assembly code. Without it, configure stops (or builds a slower FFmpeg if you disable it). |
| SDL2 development files | `libsdl2-dev` | Needed by ffplay. |
| SDL2_ttf development files | `libsdl2-ttf-dev` | The patched `ffplay.c` includes `SDL_ttf.h` and links against it. |
| dav1d development files | `libdav1d-dev` | For `--enable-libdav1d`. |
| python3 | `python3` | The patch scripts in `patch_queue/` are Python. |
| xz, curl, patch, diff | `xz-utils curl patch diffutils` | Downloading and unpacking the FFmpeg source, applying and generating patches. |
| git, unzip | `git unzip` | Working with this repository. |

The player is built from the **FFmpeg 6.1.1** source. See `scripts/build.sh` for the exact configure line.

## Handy for testing (not needed)

| Tool | Package (apt) | What it is for |
|---|---|---|
| playerctl | `playerctl` | Try the media controls from a terminal: `playerctl -p ffplay-custom status`. |
| gdbus | `libglib2.0-bin` | Talk to the player over D-Bus by hand. |
