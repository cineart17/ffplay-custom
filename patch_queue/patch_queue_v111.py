#!/usr/bin/env python3
"""v111: add tools/ffplay-fetch (optional online lyrics, details, artwork) to the repo.
Run from the repo folder, with ffplay-fetch beside this script. Writes only if every edit matches once."""
import shutil, sys
from pathlib import Path

files = {}

def edit(name, old, new):
    text = files.get(name) or Path(name).read_text(encoding="utf-8")
    if text.count(old) != 1:
        sys.exit(f"FAILED: {name}: expected once, found {text.count(old)}: {old[:60]!r}. Nothing written.")
    files[name] = text.replace(old, new)

helper = Path(__file__).resolve().parent / "ffplay-fetch"
if not helper.is_file() or not Path("tools").is_dir():
    sys.exit("Run from the repo folder, with ffplay-fetch next to this script.")

edit("README.md", "## Keys and gestures\n", """## Online lyrics, details and artwork (optional)

ffplay-custom works fully offline. `ffplay-fetch` is a separate helper that goes online **only when you run it**. It is not
yet a button inside the player.

```bash
ffplay-fetch lyrics ~/Music/song.m4a      # or a whole folder
ffplay-fetch search ~/Music/song.m4a      # list matches and covers, change nothing
```

Lyrics are saved beside the song as `.lrc` (timed) or `.txt`, which the player picks up the next time it opens the song.
Existing lyrics are never replaced. `ffplay-fetch apply` writes your chosen details and cover into the file.

**What is sent:** the artist, title, album and length of the song, to [LRCLIB](https://lrclib.net) for lyrics and to
[MusicBrainz](https://musicbrainz.org) and Apple's iTunes Search for details. Covers come from Apple and the Cover Art
Archive. Your audio is never uploaded. It needs `python3-mutagen`.

---

## Keys and gestures
""")
edit("README.md", "These all stay on your computer.", "These files are stored on your computer (see above for what `ffplay-fetch` sends when you run it).")
edit("README.md", "| `tools/ffplay-mpris` |", "| `tools/ffplay-fetch` | Optional Python helper for online lyrics, song details and cover art. |\n| `tools/ffplay-mpris` |")
edit("README.md", "rm -f ~/.local/bin/ffplay-custom ~/.local/bin/ffplay-mpris ", "rm -f ~/.local/bin/ffplay-custom ~/.local/bin/ffplay-mpris ~/.local/bin/ffplay-fetch ")
edit("scripts/install.sh", 'install -m 755 "$REPO/tools/ffplay-mpris" "$HOME/.local/bin/ffplay-mpris"\n',
     'install -m 755 "$REPO/tools/ffplay-mpris" "$HOME/.local/bin/ffplay-mpris"\ninstall -m 755 "$REPO/tools/ffplay-fetch" "$HOME/.local/bin/ffplay-fetch"\n')
edit("scripts/install-deps.sh", "python3 python3-gi ", "python3 python3-gi python3-mutagen ")
edit("scripts/make-deb.sh", "tools/ffplay-mpris LICENSE", "tools/ffplay-mpris tools/ffplay-fetch LICENSE")
edit("scripts/make-deb.sh", 'install -m 755 "$REPO/tools/ffplay-mpris" "$PKG/usr/bin/ffplay-mpris"\n',
     'install -m 755 "$REPO/tools/ffplay-mpris" "$PKG/usr/bin/ffplay-mpris"\ninstall -m 755 "$REPO/tools/ffplay-fetch" "$PKG/usr/bin/ffplay-fetch"\n')
edit("scripts/make-deb.sh", "Recommends: udisks2,", "Recommends: python3-mutagen, udisks2,")
edit("scripts/make-rpm.sh", 'install -m 755 "$REPO/tools/ffplay-mpris" "$PKG/usr/bin/ffplay-mpris"\n',
     'install -m 755 "$REPO/tools/ffplay-mpris" "$PKG/usr/bin/ffplay-mpris"\ninstall -m 755 "$REPO/tools/ffplay-fetch" "$PKG/usr/bin/ffplay-fetch"\n')
edit("scripts/make-rpm.sh", "Recommends: xdg-utils\n", "Recommends: xdg-utils\nRecommends: python3-mutagen\n")
edit("scripts/make-rpm.sh", "/usr/bin/ffplay-mpris\n/usr/lib", "/usr/bin/ffplay-mpris\n/usr/bin/ffplay-fetch\n/usr/lib")
edit("REQUIREMENTS.md", "| python3 and python3-gi |", "| python3-mutagen | `python3-mutagen` | Optional. Lets `ffplay-fetch` read tags and write details and artwork. |\n| python3 and python3-gi |")

for name, text in files.items():
    Path(name).write_text(text, encoding="utf-8")
shutil.copy(helper, "tools/ffplay-fetch")
Path("tools/ffplay-fetch").chmod(0o755)
print("applied")
