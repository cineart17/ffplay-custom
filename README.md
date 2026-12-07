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
queue you can see and rearrange, its own file picker, a mini window you can park in a corner, and a theme you can change from a
Preferences page.

It is a personal project that keeps growing, so you may meet a rough edge now and then. If you do, please
[open an issue](../../issues). It really helps.

> ffplay-custom is an independent project. It is not affiliated with or endorsed by the FFmpeg project.
> "FFmpeg" is a trademark of Fabrice Bellard, originator of the FFmpeg project.

## What you get

**Tabs, like a browser.** Every tab has its own queue and its own idle screen. Tabs keep playing in the background, and you can
choose per tab whether switching away pauses it. Drag tabs to reorder them, right-click one for more, and mute a single tab with
the little speaker on it.

**A queue you can see.** Press `Tab` (or swipe up with two fingers) to open the tiled view and see everything that is queued as
tiles. Videos keep playing inside their tile, and you can search by just typing. Drag to rearrange, right-click a tile for
*Play next*, *Add to queue* and *Add to playlist*. Swipe up again on a video queue for **Stripfilm**, a big playing video with a
strip of small tiles below it.

**Picture in picture.** Send any tab to its own small window that stays on top. It has its own seek bar, volume, and a mute button.
Switching to another tab can send the video to PiP automatically, if you turn that option on.

**A proper file picker.** Back, forward and up arrows, grid or list view, sorting, folders you can expand in place, search by
typing, and your other drives show up on their own. Right-click a folder to play it, add it to the queue, or open it in a new tab.

**Made for the music too.** Cover art comes from the file, a spinning disc turns while a song plays, and the waveform shows the
shape of the whole track and moves with the music. Crossfade between songs and a sleep timer are built in.

**Handy things you stop noticing.**
- Playback speed from 0.5x to 3x, with the pitch kept natural
- Picks up where you left off in long files (it asks first, if you want it to)
- Drop files or folders onto the window to play them or add them to the queue
- Desktop media keys and the sound menu work, thanks to a small helper (MPRIS)
- A control bar you can rearrange by dragging its pieces around

**Yours to style.** Preferences has Glass or Solid looks, a live colour picker, adjustable roundness and tint, and a searchable
settings page. The default accent is a hot pink. Change it to whatever suits you.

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
rm -f ~/.local/bin/ffplay-custom ~/.local/bin/ffplay-mpris ~/.local/share/applications/ffplay-custom.desktop
rm -rf ~/.config/ffplay-custom ~/ffplay-custom-build
```

That last line also removes your settings and playlists, so skip `~/.config/ffplay-custom` if you want to keep them.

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
| `Tab` or two-finger swipe up | Open the tiled queue view (swipe down or `Esc` closes it) |
| `L` | Show the queue view over a video |
| `Ctrl+T` / `Ctrl+W` | New tab / close tab |
| `Ctrl+Tab` (and `Shift`) | Next / previous tab |
| `Ctrl+,` | Preferences |
| `Q` | Quit |
| Drag a file onto the window | Play it, or add it to the queue (your choice in Preferences) |

The tab keys work in the Tabs layout. If you prefer one plain window, switch to the **Classic** layout in
*Preferences > General*.

## Where it keeps things

| What | Where |
| --- | --- |
| Settings | `~/.config/ffplay-custom/settings.conf` |
| Your playlists (plain `.m3u` files you can edit) | `~/.config/ffplay-custom/playlists/` |
| Logo for the idle screen | `~/.config/ffplay-custom/logo.png` |
| A log you can attach to a bug report | `~/.cache/ffplay-custom/log.txt` |

## Something not working?

- **Open file / Open folder does nothing.** Run `./scripts/install-deps.sh` again, because `zenity` or a font may be missing.
- **No media keys or sound-menu entry.** The helper needs `python3-gi`. `./scripts/install-deps.sh` installs it.
- **AV1 videos do not play.** Make sure `libdav1d7` is installed. The same script covers it.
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
| `tools/ffplay-mpris` | Small Python helper that connects the player to your desktop's media controls. |
| `scripts/` | `install-deps.sh`, `build.sh` and `install.sh` for visitors. `sync.sh` and `make-deb.sh` (builds the `.deb` for a release) are for maintainers. |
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
modified, the build configuration and the licences of the libraries it uses.

If you share a compiled build of ffplay-custom (a GitHub release, for example), the LGPL asks you to also make the matching
source available. This repository does that, as long as the release is built from the same commit.

---

<p align="center">Made with care by <a href="https://github.com/cineart17">cineart17</a>. Thanks for trying it out.</p>
