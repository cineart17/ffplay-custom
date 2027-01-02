<p align="center">
  <img src="assets/logo.png" alt="ffplay-custom logo" width="140">
</p>

<h1 align="center">ffplay-custom</h1>

<p align="center">
  A music and video player for Linux, built by reworking FFmpeg's own <code>ffplay</code>.<br>
  Tabs, a tiled queue, picture in picture, frosted glass and a lot of small details.
</p>

---

## What is this?

ffplay-custom started as a simple question: *what if ffplay, the tiny player that ships with FFmpeg, looked and felt like a real
player?*

It is still ffplay underneath, so it plays almost anything FFmpeg can decode. On top of that it now has browser-style tabs, a
queue you can see and rearrange, its own file picker, a mini window you can park in a corner, and a Theme section to make it
yours.

It is a personal project that keeps growing, so you may meet a rough edge now and then. If you do, please
[open an issue](../../issues). It really helps.

> ffplay-custom is an independent project. It is not affiliated with or endorsed by the FFmpeg project.
> "FFmpeg" is a trademark of Fabrice Bellard, originator of the FFmpeg project.

## What you get

**Hyprland-inspired tiling.** `Ctrl+G` shows every open tab at once, tiled like a tiling window manager. Each tile takes the
shape of its video and the layout reflows as tabs open and close. Drag tiles to rearrange them, or pull any edge or corner to
resize one while its neighbours make room. Videos keep playing, and song tiles have their own controls, queue and lyrics.

**Tabs, like a browser.** Every tab has its own queue, idle screen and file picker. Drag tabs to reorder them, mute one with
its little speaker, or choose to pause it when you switch away.

**A queue you can see.** Swipe up with two fingers for **Stripfilm**, a large playing item with a strip of small tiles below
it, and swipe up again for the whole queue as tiles. `Tab` goes straight to the tiles. Search by typing, drag to rearrange,
and right-click for *Play next*, *Add to queue* and *Add to playlist*. Removed something by mistake? Undo it.

**A ten-band equaliser.** 31 Hz to 16 kHz with a live response curve, and presets from Pop and Rock to Jazz, Classical and
Acoustic. Hold `Ctrl` to move neighbouring bands together. **Normalize volume** keeps songs at a similar loudness.

**Listening activity.** `Ctrl+R` shows your week, month, year or all time: top songs and artists, charts, a listening clock,
streaks, badges, your Favourites and forgotten favourites. Play your ReCap or save it as a playlist. The history stays on your computer, and you can
switch it off or clear it in Preferences.

**Made for music.** Cover art, a waveform of the whole track, lyrics from the file or a `.lrc` (click a timed line to jump
there), a heart for your favourites, crossfade and a sleep timer.
The pencil button on the artwork looks up and edits a song's details and cover.

**Video and subtitles.** Text subtitles from the video or a file, with your choice of font, size, colour, position and delay.

**Picture in picture.** Send a tab to its own small window that stays on top, with its own seek bar, volume and mute.

**A proper file picker.** Grid or list view, sorting, folders that expand in place, playlists and your other drives. Just type to
search: videos, songs, subtitle files and then folders that hold media, in this folder, below it, above it and elsewhere.

**Handy things you stop noticing.**
- Playback speed from 0.5x to 3x, with the pitch kept natural
- A-B loop, screenshot and jump to a time, from the Playback panel
- Picks up where you left off in long files
- Desktop media keys and the sound menu, through a small helper (MPRIS)
- Standard text editing, a Recent list and a control bar you can rearrange

**Yours to style.** Theme, in Preferences, has Dark or Light frosted glass, colours for the accent, seek bar and volume bar
with a colour picker, animated backdrops and your installed fonts, all beside a live preview. Preferences is one searchable
page of cards.

Every change, version by version, is in the [CHANGELOG](CHANGELOG.md).

---

## Install it and try it

### The easy way: download the package (Ubuntu and similar)

Go to the [Releases page](../../releases/latest), download the `.deb` file, and install it from the folder you saved it in:

```bash
sudo apt install ./ffplay-custom_*.deb
```

That's it. Apt fetches everything the player needs by itself, so there is nothing else to install. Then open
**ffplay-custom** from your app menu, or run `ffplay-custom ~/Music`.

It installs next to anything you already have. If FFmpeg or `ffplay` is already on your computer, it is not touched, replaced or
patched: the player is called `ffplay-custom` and keeps its own settings in `~/.config/ffplay-custom/`.

Built and tested on **Ubuntu 24.04**, so use 24.04 or newer (or a system based on it, such as elementary OS).

To remove it later: `sudo apt remove ffplay-custom`.

### Fedora (44 or newer)

Download the `.rpm` file from the [Releases page](../../releases/latest), then in the folder you saved it in:

```bash
sudo dnf install ./ffplay-custom-*.rpm
```

It installs as `ffplay-custom` only and leaves Fedora's own FFmpeg alone. To remove it: `sudo dnf remove ffplay-custom`.

### AppImage (experimental, x86_64)

One file that runs without installing, on systems with glibc 2.35 or newer (Ubuntu 22.04, Debian 12 and later). If the [Releases page](../../releases/latest) has an `.AppImage`, download it,
then in the folder you saved it in:

```bash
chmod +x ffplay-custom-*.AppImage
./ffplay-custom-*.AppImage ~/Music
```

If it will not start because of FUSE, add `--appimage-extract-and-run` right after the file name.

It bundles SDL2, SDL2_ttf, dav1d, Mutagen and some other libraries, but still uses your system's `python3` (with `gi` for
media keys), `zenity`, `fontconfig` and `udisks2`. To allow mounting drives from the file picker, run it once with
`--allow-mounting`. To remove it, delete the file; your settings stay in `~/.config/ffplay-custom/`.

To make one yourself, build the player (below), then run `./scripts/make-appimage.sh`. It lands in `dist/`. An AppImage needs a system at least as new as the one it
was built on, so the released one is built on Debian 12 by `.github/workflows/appimage.yml`.

### Or build it yourself

Use this on other systems, or if you want the very latest changes. It is tested on **Ubuntu 24.04**, and it should work on
elementary OS and other Ubuntu-based systems too. The build downloads FFmpeg and compiles it, so the first build takes a while.
Put the kettle on.

**1. Get the code**

```bash
git clone https://github.com/cineart17/ffplay-custom.git
cd ffplay-custom
```

**2. Install what it needs** (asks for your password once)

```bash
./scripts/install-deps.sh
```

**3. Build it** (downloads FFmpeg 6.1.1, applies our changes and compiles)

```bash
./scripts/build.sh
```

**4. Install it** (puts it in `~/.local/bin`, adds it to your app menu, sets up the logo, and adds a Desktop shortcut if you have a `~/Desktop` folder)

```bash
./scripts/install.sh
```

**5. Play something**

```bash
ffplay-custom ~/Music
```

Or open **ffplay-custom** from your app menu, or just run `ffplay-custom` with nothing after it to get the idle screen and
use *Open file* or *Open folder* from there.

> If the terminal says `command not found`, `~/.local/bin` is not on your PATH yet. Log out and back in once, or run
> `export PATH="$HOME/.local/bin:$PATH"`.

Only want to run a build you already have? `./scripts/install-deps.sh --run` installs just the runtime packages, without the
build tools.

### Updating later

```bash
cd ffplay-custom
git pull
./scripts/build.sh
./scripts/install.sh
```

### Uninstalling a build you made yourself

(If you installed the `.deb`, it is just `sudo apt remove ffplay-custom`.)

```bash
ffplay-custom-allow-mounting --remove   # only if you ran it to allow mounting
rm -f ~/.local/bin/ffplay-custom-allow-mounting ~/Desktop/ffplay-custom.desktop
rm -f ~/.local/bin/ffplay-custom ~/.local/bin/ffplay-mpris ~/.local/bin/ffplay-fetch ~/.local/share/applications/ffplay-custom.desktop
rm -rf ~/.config/ffplay-custom ~/ffplay-custom-build
```

That last line also removes your settings and playlists, so skip `~/.config/ffplay-custom` if you want to keep them.

---

## Online lyrics, details and artwork (optional)

ffplay-custom works fully offline. Online lyrics are off until you ask: in the Lyrics card of the Playback panel,
**Fetch now** looks up the current song, and **Fetch lyrics online** does it for each song that has none. The work is done by
`ffplay-fetch`, which you can also run yourself. Song details and cover art work the same way, from the pencil button on the
music screen's artwork, where **From file** uses a picture of your own: nothing is written to the file until you choose **Apply**.

```bash
ffplay-fetch lyrics ~/Music/song.m4a      # or a whole folder
ffplay-fetch search ~/Music/song.m4a      # list matches and covers, change nothing
```

Lyrics are saved beside the song as `.lrc` (timed) or `.txt`, which the player picks up the next time it opens the song.
In the player, the matches show in a card under the lyrics: tap one to try it and press the tick, or leave it and
the best match is saved. **Fetch now** also works on a song that has lyrics: yours are replaced only if you pick another and press
the tick, and the old file is kept as `.bak`. The pencil on the card lets you correct the artist and title, or paste your own
lyrics. `ffplay-fetch apply` writes your chosen details and cover into the file.

**What is sent:** the artist, title, album and length of the song, to [LRCLIB](https://lrclib.net) for lyrics and to
[MusicBrainz](https://musicbrainz.org) and Apple's iTunes Search for details. Covers come from Apple and the Cover Art
Archive. Your audio is never uploaded. It needs `python3-mutagen`.

---

## Keys and gestures

| Do this | To get this |
| --- | --- |
| `Space` | Play / pause |
| `Left` / `Right` | Seek back / forward |
| `Up` / `Down` (or the mouse wheel) | Volume |
| `N` / `P` | Next / previous item |
| `M` | Mute |
| `F` | Full screen (`Esc` leaves it) |
| Two-finger swipe up | Open Stripfilm, then (swipe again) the tiled queue view |
| `Tab` | Open the tiled queue view (swipe down or `Esc` closes it) |
| `L` | Show the queue view over a video |
| `Ctrl+T` / `Ctrl+W` | New tab / close tab |
| `Ctrl+Tab` (and `Shift`) | Next / previous tab |
| `Ctrl+,` | Preferences |
| `Ctrl+G` | Tab grid (two or more tabs) |
| `Ctrl+R` | Listening activity |
| `Ctrl+J` | Jump to a time |
| `Ctrl+O` / `Ctrl+V` | Open media / open a copied path |
| `F11` | Full screen |
| `Delete`, then `Ctrl+Z` | Remove from the queue, then undo |
| Two-finger swipe down | Close the tiled view |
| Two-finger swipe sideways | Change page, or go back, in panels, Preferences and the file picker |
| `Menu` or `Shift+F10` | Open the right-click menu |
| `Q` | Quit |
| `Ctrl+F` in Preferences | Search the settings |
| In the file picker: `Ctrl+L` / `Ctrl+H` / `F5` | Type a path / show hidden files / refresh |
| In the file picker: `Ctrl+1` / `Ctrl+2` | List view / grid view |
| In the file picker: `Alt` + `Left`, `Right` or `Up` | Back, forward, up a folder |
| Drag a file onto the window | Play it, or add it to the queue (your choice in Preferences) |

The tab keys work in the Tabs layout. If you prefer one plain window, switch to the **Classic** layout in
*Preferences > Window*.

## Where it keeps things

| What | Where |
| --- | --- |
| Settings | `~/.config/ffplay-custom/settings.conf` |
| Your playlists (plain `.m3u` files you can edit) | `~/.config/ffplay-custom/playlists/` |
| Logo for the idle screen | `~/.config/ffplay-custom/logo.png` |
| Recent files and folders | `~/.config/ffplay-custom/recent_files.txt`, `recent_places.txt` |
| Resume positions, lyric and subtitle timing | `~/.config/ffplay-custom/resume.conf`, `timing.conf` |
| Volume and picture in picture position | `~/.config/ffplay-custom/volume`, `miniplayer.conf` |
| Listening history, edits and thumbnails | `~/.config/ffplay-custom/recap*` |
| Favourites | `~/.config/ffplay-custom/favorites.txt` |
| Cover art cache | `~/.cache/ffplay-custom/` |
| A log you can attach to a bug report | `~/.cache/ffplay-custom/log.txt` |

These files are stored on your computer (see above for what `ffplay-fetch` sends when you run it). **Preferences > Privacy** has switches and Clear buttons for your history.

## Something not working?

- **Text or the system file dialog is missing.** Run `./scripts/install-deps.sh` again, because a font or `zenity` may be
  missing.
- **No media keys or sound-menu entry.** The helper needs `python3-gi`. `./scripts/install-deps.sh` installs it.
- **AV1 videos do not play.** Make sure the dav1d library (`libdav1d5`, `6` or `7`, depending on your system) is installed. The same script covers it.
- **Drives don't mount, or Show in Files does nothing.** Run `./scripts/install-deps.sh` again. If the picker says mounting
  is *not permitted* (Lord OS, for one), run `ffplay-custom-allow-mounting` once, as your normal user. It lets your user mount
  drives, internal ones included, without a password. Add `--remove` to undo it.
- **A held swipe lets go when your fingers pause.** The player can only tell your fingers are still down if it may read the
  touchpad. This optional udev rule allows that. It also lets any program you run read the touchpad, so skip it if you
  would rather not:

  ```bash
  echo 'SUBSYSTEM=="input", KERNEL=="event*", ENV{ID_INPUT_TOUCHPAD}=="1", TAG+="uaccess"' | sudo tee /etc/udev/rules.d/70-ffplay-custom-touchpad.rules
  sudo udevadm control --reload && sudo udevadm trigger --subsystem-match=input
  ```
- **Anything else.** Look at `~/.cache/ffplay-custom/log.txt`, then [open an issue](../../issues) and paste what it says. It
  helps to mention your distro and what you were doing when it happened.

The full list of packages and what each one is for is in [REQUIREMENTS.md](REQUIREMENTS.md).

---

## For the curious: how the code is organised

ffplay-custom is **one file**, FFmpeg's `fftools/ffplay.c`, with a lot of changes on top, built with FFmpeg's normal build
system. That is why the repo is shaped the way it is.

| Path | What it is |
| --- | --- |
| `src/fftools/ffplay.c` | The modified source file, always the current state of the project. |
| `patches/ffplay-custom.patch` | Every change as a single patch against the original FFmpeg 6.1.1 `ffplay.c`. `build.sh` applies it. |
| `patch_queue/` | The update scripts (`patch_queue_vN.py`) the project was built with, one per version. Kept as history. |
| `tools/ffplay-fetch` | Optional Python helper for online lyrics, song details and cover art. |
| `tools/ffplay-mpris` | Small Python helper that connects the player to your desktop's media controls. |
| `scripts/` | `install-deps.sh`, `build.sh` and `install.sh` for visitors. `allow-mounting.sh` for systems that refuse to mount drives. `sync.sh`, `make-deb.sh`, `make-rpm.sh` and `make-appimage.sh` (build the packages for a release) are for maintainers. |
| `assets/logo.png` | The logo. |
| `CHANGELOG.md`, `REQUIREMENTS.md`, `NOTICE.md`, `LICENSE` | What changed, what you need, credits and licence. |

The build uses this configure line and nothing else:

```bash
./configure --disable-programs --enable-ffplay --disable-doc --enable-libdav1d
```

### Making a change

The project keeps `src/fftools/ffplay.c` as the single source of truth, plus git history for every step.

1. Make and test your change in a build tree (for example `~/build/ffmpeg-6.1.1`).
2. Copy it into the repo and refresh the patch with `./scripts/sync.sh`.
3. Add a line to `CHANGELOG.md`, then commit and push:

```bash
git add -A
git commit -m "Short description of the change"
git push
```

---

## Licence

ffplay-custom is a modified version of FFmpeg's `ffplay.c`, so it is licensed under the **GNU Lesser General Public License,
version 2.1 or later**, like FFmpeg itself. The full text is in [LICENSE](LICENSE). [NOTICE.md](NOTICE.md) lists what was
modified, the build configuration and the licences of the libraries it uses. The logo comes from the
elementary icon theme and is under GPL 3.0 or later.

If you share a compiled build of ffplay-custom (a GitHub release, for example), the LGPL asks you to also make the matching
source available. This repository does that, as long as the release is built from the same commit.

---

<p align="center">Made with care by <a href="https://github.com/cineart17">cineart17</a>. Thanks for trying it out.</p>
