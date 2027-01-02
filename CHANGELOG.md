# Changelog

## v114h
- A settings value with junk after it, such as "12abc", is now ignored instead of being read as 12.
- The unused Solid look is removed from the code.

## v114g
- The lyrics and details cards say when Python 3 is missing.

## v114f
- Fixed: the Lyrics card now closes after "Fetch now", revealing the result.

## v114e
- "Fetch now" in the Playback panel shows the result, then closes the panel to reveal the lyrics card.

## v114d
- Lyrics card: a pencil grows it, to search again with your own artist and title, or to paste your own lyrics.

## v114c
- Details card: a pencil button replaces the "i", and "From file" sets artwork from your own JPEG or PNG.

## v114b
- "Fetch now" can replace lyrics a song already has: pick a new one, or keep "Current". Old files are kept as .bak.

## v114a
- Fixed: the window manager's menu (right-click on the top bar or the miniplayer header) could not be used or closed.

## v114

- Lyrics card: the first result is selected and previewed as soon as it arrives. The countdown keeps running until a
  choice is tapped.
- Smooth tick and x on the lyrics card.
- Artwork card: found covers are previewed at a smaller size, and a High-res switch fetches the big one.

## v113

- Lyrics card: fetched lyrics are listed under the lyrics. Tap one to try it against the song, then the tick saves it.
- If none is picked, the best match is saved after 8 seconds (the countdown waits under the pointer), or when the song
  is skipped. The x saves nothing.
- "Looking for lyrics" and "No lyrics found" now show in the same card.

## Repository (after v112g)

- Online cover art is fetched at up to 1200 px (was 600 px from Apple, 500 px from the Cover Art Archive).
- NOTICE.md credits the elementary icon used as the logo; the packages carry its GPL 3 text.
- README: how to run and build the AppImage.
- README and REQUIREMENTS checked against the source: keys, the order of the
  queue views, uninstall steps, helpers and Fedora package names.

## v112g

- File picker search lists folders again, after videos, songs and subtitle
  files in every section (open folder, below, above and elsewhere).
- Only folders that directly hold a video or a song are listed.

## v112f

- `ffplay-custom-allow-mounting` is installed by `install.sh`, the `.deb` and
  the `.rpm`.
- `install-deps.sh`, `build.sh` and `install.sh` also work with dnf (Fedora).

## v112e

- `build.sh` installs any missing build and runtime packages first.
- The `.deb` and `.rpm` require what lyrics, details, artwork and drive
  mounting need.

## v112d

- File picker: a failed mount shows the reason given by udisksctl.
- New `scripts/allow-mounting.sh` for systems that do not permit mounting from
  the player, such as Lord OS.
- Longer device names (unlocked encrypted drives) are listed, and the Ventoy
  boot partition is hidden.
- The lyrics and details tool is also found beside the player, not only on PATH.
- `install.sh` installs any missing runtime packages.

## v112c

- Fixed: the top bar and parts of the window could go missing after the subtitle preview showed in Preferences.

## v112b

- The Accent, Seek bar and Volume bar buttons of the Colour card have an icon
  each, drawn in the colour it stands for.
- Preferences search finds Backdrop, with its choices in the result.

## v112

- Preferences has a Theme section, placed first, before Playback. It replaces
  the Theme drop-down.
- Theme holds a live preview, the Glass Look switch (moon and sun), one Colour
  card for the accent, seek bar and volume bar, backdrop tiles, the interface
  font row and a Reset button.
- Custom... unfolds a compact colour picker inside the Colour card: Dots or
  Smooth field, brightness, hex, recent colours and Follow accent.
- The interface and subtitle fonts are single scrolling rows of "Aa" tiles,
  moved by wheel, drag or the arrows at the ends.
- The top bar Theme button opens Preferences at Theme. The Theme card under
  Window is removed.
- The glass colour picker and the "Reset colours" button are removed. The Theme
  Reset button restores the glass colour.

## v111i

- The subtitle preview is drawn with the same frosted glass as the menus, in the look opposite to the one in use.

## v111h

- Corners are always fully round; the Roundness of corners slider is removed.
- The subtitle preview sits on a frosted background opposite to the glass in use, without the video picture.

## v111g

- Squircle corners wherever something is rounded: the curve eases into the straight edge.
- Covers menus, panels, cards, pills, sliders, tab headers, search boxes, outlines, frosted glass and grain.
- Tiles, covers, the artwork, the drawn music-note tile and the subtitle preview use the same shape.

## v111f

- Roundness: the lowest setting is now gently rounded ("Subtle") instead of sharp. 100% is unchanged.

## v111e

- "Details and artwork": the covers found online are a strip that scrolls and drags smoothly, instead of arrow buttons.
- The switch now reads "Automatically fetch details and artwork online".

## v111d

- "Details and artwork": a bigger frosted glass card that grows out of the artwork and shrinks back into it,
  over the artwork column so the lyrics stay visible.
- A text cursor over its boxes.
- Apply no longer restarts the song; the new details and cover show while it plays.

## v111c

- Music screen: an "i" button on the artwork opens "Details and artwork": search online, step through
  matches, edit artist, title, album, date, track and genre, then Apply. Nothing is written before Apply.
- "Fetch details and artwork online" switch in that card (off by default) searches as soon as it opens.
- `ffplay-fetch`: `--plain` output and input for `search` and `apply`, used by the player.

## v111b

- Lyrics card: a "Fetch lyrics online" switch (off by default) and "Fetch now" for the current song.
- `ffplay-fetch`: retries when a server is briefly busy; `lyrics` accepts `--artist` and `--title`.

## v111

- New optional helper, `ffplay-fetch`: online lyrics, song details and cover art, with nothing written to tags until applied.
- Installers and packages include it; `python3-mutagen` is recommended.

## v110zz

- Ripples are slower, fewer and lighter to draw, over a softer reflection with fewer blossoms.
- The pond floor is tinted with a light shade of the accent colour.

## v110zy

- The volume strip on the music screen stays open in large windows.
- The Ripples backdrop is now rain on a pond, with leaf and sky reflections and floating blossoms.

## v110zx

- ReCap is now called Listening activity.
- A Favourites section there: play one, play all, see all, or remove one with its small heart.
- The heart on the music screen springs and lets small hearts float up, with a short message.

## v110zw

- Music screen: a favourite (heart) button between repeat and queue. Favourites are kept in
  ~/.config/ffplay-custom/favorites.txt.
- Music screen: a longer seek line, with the buttons spaced evenly under it.

## v110zv

- ReCap: every song without cover art shows the Elementary music icon.

## v110zu

- File picker and ReCap artist pages: songs without cover art show the Elementary music icon.
- File picker search: only videos, songs and subtitle files, listed in that order in every section.
- A subtitle found by search loads onto the video that is playing.

## v110zt

- Preferences: scrolling adjusts a slider only when the cursor is on the slider itself.

## v110zs

- Preferences: aligned font buttons, a chevron on Installed, and no text cursor on the back button.

## v110zr

- Preferences: larger card text; ReCap folder icons no longer crowd the names.

## v110zq

- Preferences: the wheel or a two-finger swipe adjusts the slider under the cursor.

## v110zp

- Preferences: aligned switch cards, smoother text, named colours, ReCap folders inside the card.

## v110zo

- Preferences is one control centre: every setting is a card, in the order Playback, Subtitles, Controls, Window, Privacy.
- Choice, slider, subtitle, control bar, privacy and ReCap cards, with a Reset on each section.

## v110zn

- Preferences: Playing is now Playback, and General is lit at the top of the page.

## v110zm

- Preferences: Scroll action and Auto-hide are now cards like the mockup.

## v110zl

- Preferences: Resume, Resume files over, When the queue ends and Dropped files are cards, as in the design.
- Resume and Ask/Auto are one choice now. The Playback section is now called Playing.

## v110zk
- A title above each Preferences section

## v110zj
- General tiles are cards too; shorter names and new icons

## v110zi
- On/off settings in Preferences are cards in a grid

## v110zh
- Smoother panel and header outlines, more room beside section icons

## v110zg
- Preferences has one frosted header (title, sections, search) and a wider panel

## v110zf
- Preferences is one scrolling page with the categories on top
- The subtitle preview scrolls with its section

## v110ze

- The control bar can be emptied completely; the bottom strip is then hidden.
- The seek line can be moved off the bar like any other item.
- The 10 second skip buttons are drawn as turning arrows.
- Preferences: the highlight on the category names is a rounded rectangle.
- Preferences: the Subtitles page has a live preview that stays in place.

## v110zd

- Preferences: new Controls and Privacy tabs; General is shorter.

## v110zc

- Preferences: liquid-glass header pills, no description lines, the wheel scrolls instead of moving sliders.

## v110zb

- Light frost: no grey veil, the blurred picture itself is brightened. Fainter grain.

## v110za

- Light frost: thinner veil and richer colour. Fine grain on Light and Dark panels.

## v110z

- Light glass is now a thinner grey frost with white text.

## v110y

- Frosted glass in two looks, Dark and Light (Preferences: Glass look).
- Removed Glass/Solid, the glass tint strength and the glass colour.
- Smoother, heavier blur; no edge bend or highlight on floating controls.

## v110x

- The queue follows two fingers on the touchpad, stretches past its ends while they are down, and coasts when they lift.
- A new touch catches a coasting list.
- The queue springs back a little more softly and coasts a little longer.
- A mouse, or a touchpad that cannot be read, scrolls as before. `UI_NO_TOUCH=1` turns finger reading off.

## v110w

- Queue: momentum trial. A fast swipe coasts and slows down, and carries into the bounce at the ends. A click, a key or two fingers on the touchpad stop it.

## v110v
- Queue scrolling accelerates: fast swipes move further than slow ones.

## v110u
- Trial on the queue: it scrolls smoothly in part-rows, with a gentler bounce at the ends.

## v110t

- install.sh writes the app-menu launcher once; the tools for drives and Show in Files are now listed as dependencies.
- Fedora package (.rpm), built with scripts/make-rpm.sh.
- ReCap artist page: the library glides when scrolled sideways.
- ReCap artist page: a rubber band bounce at either end of the library.

## v110s

- ReCap artist page: songs 1 to 5 sit on the left and 6 to 10 on the right.
- ReCap artist page: music videos and songs from the library fill the window in rows.
- ReCap artist page: a scroll bar under each grid when there is more to the side.

## v110r

- ReCap: artists are ranked by the number of different songs played; plays break ties.
- ReCap: the Main artists chart is shared out by songs.
- ReCap: artist cards show the song count. Top songs are still ranked by plays.

## v110q
- Search results no longer go empty when the folders are read again.
- Thumbnails of tiles on screen are read first.
- No box behind the PiP time or the folder badge; hovered picker items nudge without a highlight.

## v110p
- Video crossfades now show in the picture in picture window.
- New Playback preference: One instance mode (files from the file manager open in Classic).
- Fixed searches being dropped, or reopening the result tiles, around item changes.
- Fixed a black flicker when the Stripfilm or tile view finishes closing.

## v110o

- ReCap: artist pages show the top 10 songs, then sideways-scrolling rows of the artist's music videos and songs found in your home folder (Music and Videos checked first, hidden and program folders skipped, right-click a tile for the song menu).
- ReCap: right-click any thumbnail on an artist's card for that song's own menu.
- ReCap: Save as playlist next to Play ReCap saves the period's top songs into a playlist.

## v110m

- ReCap: Play ReCap puts up to 25 top songs of the period at the front of the queue, or adds them to the end; the rest of the queue stays.
- ReCap: a countdown card asks first (Play now, Add to queue). Forgotten favourites use it too (Play now, Play next).
- ReCap: arrows for climbed, dropped and new songs, listening personality, forgotten favourites.
- ReCap: 14 badges with fun messages, on pop-up cards that can be turned off.
- Pop-up cards pause their countdown while the mouse is on them.

## v110l

- ReCap grows with the window: sizes and text scale up to fill it, and stay sharp.
- On wide screens the songs, artists and plays-over-time chart run to the bottom of the window.
- The Recently played strip ends at the right edge.

## v110k
- Tab grid: every tile has its own resize grips, inside its four edges and four corners. The gaps do nothing.
- Neighbours resize live and never overlap. On release the grid only tiles again if that fills clearly more.

## v110j
- Tab grid: letting go of a resized tile tiles the grid again. The other tabs use all the free space around it.
- The resized tile may give way by up to 12% to close gaps. Tabs that no longer fit comfortably scroll.

## v110i

- ReCap is compact: a one-line header, smaller covers, rows, cards and charts, and the period's numbers beside the headline.
- The layout follows the window: one column when narrow, two from 820 px of content, three from 1340 px.
- On light Solid, the headline's accent color is darker so it can be read.

## v110g

- Tab grid: the music screen in a tile is usable: controls, seeking, volume bar, lyric scrolling and tapping.

## v110f

- Tab grid: tiles make better use of the room beside or above a resized tile.
- Music controls appear only when they fit without touching; medium tiles keep the speaker and queue buttons.

## v110e

- Tab grid: a resized tile keeps its size; the others rearrange while it is dragged and scroll past the window.

## v110d

- Tab grid: larger minimum tile sizes for each shape.
- Music controls drop buttons instead of overlapping when space is short.

## v110c

- Next / previous at either end of the queue now shows a notice card; the current item keeps playing instead of the player closing.
- A card names a queued file that was skipped because it can no longer be found.
- Tab grid: song tiles show their own live music screen, with their own lyrics.

## v110b7

- File picker: each tab has its own. It stays open on its tab while you use the others.

## v110b6

- Tab grid: swipe up or down on a tile's volume or seek bar.
- Recent: deleted files no longer show. ReCap history is unchanged.

## v110b5

- Tab grid: a click grows a tile, with its neighbours peeking; a second click opens the tab.
- Tab grid: video tiles have a seek bar, and the speaker button opens a volume slider on hover.
- Tab grid: right-click a tile for Open tab, Play or Pause, and the tab actions.

## v110b4

- Tab grid: the gap between tiles is 4 px (was 8).
- Tab grid: the layout counts the title under each picture, so videos fit their tiles without side bars.
- Tab grid: the first screen fills further (98%, was 90%) before new tabs scroll.

## v110b3

- Tab grid: each title sits just under its picture.

## v110b2

- Tab grid: the "New tab" card is gone; the + in the tab strip adds tabs.
- Tab grid: drag a tile or picture corner to resize both ways at once.

## v110b1

- Tab grid: dragging a tile near the edge scrolls the grid.

## v110b

- Tab grid: drag a tile to rearrange; the tab strip follows.
- Tab grid: drag the gap between tiles to resize (first screen). Double click a gap to reset.
- Tab grid: a tile now opens when the mouse button is released.

## v110

- Volume now moves in 14 steps (shown 0 to 14) that sound about even, instead of 64 linear presses.
- Bars, dragging, wheel, swipes, the system media controls and `-volume` use the same steps.
- Touchpad swipes on the music screen and picture in picture add up to whole steps.
- The "Volume step" preference is gone from the Preferences page.

## v109

- Tab grid: every open tab at once, from the new title bar button or Ctrl+G. Tiles take the shape of their video and reflow as tabs open, close and move.
- Too many tabs to fit: the grid scrolls down or right, whichever leaves less blank space. A choice at the top right fixes the direction (grid_scroll in settings.conf).
- On a tile: click to go to the tab, hover for close and mute. A last tile opens a new tab.
- Songs show their cover art; the music screen in tiles comes in v109b.

## v108f

- ReCap charts: main-artist pie, listening clock, plays over time, and a 16-week heatmap with the longest and current streak. Hovering shows the figure beside the chart's title.
- ReCap: Edit credits, from the pencil on a song row or a right-click on any song. Saved in recap_fixes.tsv, applied last; Reset removes a fix. Media files are not changed.

## v108e

- ReCap marks: "Count in ReCap" and "Don't count in ReCap" on a folder in the file picker and in the large-tile menu. A mark set by hand always wins.
- Preferences > General: "Folders that count" (list, add, remove) and "Open ReCap".
- ReCap: "Your channels" cards under Everything, with views instead of plays.
- ReCap: "Song on repeat" headline for the top song, when it was played more than once.
- ReCap: music or video icon on cover thumbnails.
- ReCap: dark text on a light Solid fill.
- ReCap: screen sizes moved into named constants, ready for UI scale.

## v108d

- ReCap: opening it no longer stops counting what is playing; the whole play is logged when it ends.
- ReCap: better credits (track numbers, long dashes, "with", "A & B", version notes, "Official Video" without brackets).
- ReCap: accents are ignored in names, copies of a song share their artists, and tabs playing at once count the time once.

## v107b

- v108c: ReCap shows real cover art and video frames, saved as small thumbnails; Clear history removes them.
- v108b: ReCap button in the title bar, two-line songs, Recently played, artist cards and artist pages, tap to play; ReCap works on the idle screen and leaves the tabs clickable.
- v108a: ReCap screen (Ctrl+R): Week, Month, Year and All time, totals, top songs and artists, featured artists credited.
- v108: ReCap foundation: a local listening log, with Record listening history and Clear in Preferences.
- The right-click menu of the large tile is no longer covered by the seek and volume bar.

## v107

- Theme panel: a Font row lists the installed fonts, each in its own font, System font first. The choice applies at once.
- Preferences, Subtitles: an Installed choice beside Player, Sans, Serif and Mono.
- "Use the subtitle's own font" (off by default, at the top of the subtitle font list): .ass, .ssa and <font face> fonts are used when installed.
- Show in Files asks the file manager to select the file, and opens the folder if no file manager answers.

## v106

- Large tile menu (Stripfilm view): Pause or Play, Full window, Picture in picture, Playback..., Media Info, Add to playlist, Show in Files, Copy file path.
- Move to end in the menu of the other tiles in the queue.
- Jump to time in the Playback panel (Ctrl+J): 83, 1:23, 1:23:45, +30 or -2:00, then Enter. A bad entry shakes the field.
- A-B marks show on the seek bar, and the looped part is brighter.

## v105l

- Vertical scrolls stretch like a rubber band at their ends and spring back: Preferences, the file picker and its
  folder tree, the menu, the Playback panel, the queue, the List view and search results.

## v105k

- Smoother slides: pages and cards glide after the fingers and settle with a soft spring.
- A card swiped away now fades as it leaves, and fades back if the swipe is reversed.
- Clicking a folder in the picker sidebar slides the file list.

## v105j

- Clicking a category in the Preferences pill slides the pages, like a swipe.
- Fixed: swipes could stop working if Preferences or the file picker closed while pages were sliding.

## v105i

- The Preferences category highlight follows the fingers during a swipe.
- A rubber band bounce where there is no further page, in Preferences and the file picker.

## v105h

- Swiping between Preferences pages slides them side by side, like home screen pages. The header and category pill stay in place.
- In the file picker only the file list slides. The sidebar, header and footer stay in place.
- In the file picker, a back or forward swipe now starts over the file list.

## v105g
- A held swipe stays put until the fingers leave the touchpad (needs the touchpad udev rule).

## v105f
- Swipes follow the fingers: the card slides off and shows where you are going; short swipes spring back.
- A swipe only counts when it starts over the panel.

## v105e
- Subtitle position picked from small screen cards; colour swatches close together.
- A two-finger swipe right goes back in panels, Preferences and the file picker.

## v105d
- Preferences: a roomier card; descriptions under their settings.
- Subtitle font chosen from "Aa" pills; round colour swatches.
- A two-finger sideways swipe changes page.

## v105c
- Fix: the A-B loop ended itself in videos with few key frames.

## v105b

- Playback panel: A-B loop and Screenshot are now icons in the Repeat, Shuffle, PiP and volume row. The A and B light up as each point is set.
- Playback panel: the volume bar is as thick as the speaker icon.

## v105
- A-B loop and Screenshot rows in the Playback panel.

## v104
- Normalize volume switch in the Equaliser card (ReplayGain / R128 tags, otherwise levelled while playing).

## v103z14
- Preferences: bigger icons and names in the category pill.
- Preferences: the accent fill glides between categories.

## v103z13
- Preferences: category names now sit beside their icons.
- Preferences: the category pill is only as wide as its contents, centred, and lower.

## v103z12

- The Preferences header (back, title, search) and the category bar float as liquid glass, and settings scroll behind them.

## v103z11

- Preferences cards rearranged: title, switch and state on the left with a large icon on the right; the auto-hide bar sits beside a boxed clock icon.
- One accent-tinted style for whatever is selected, and one switch shape.
- Rows fade out under the header and above the bottom bar.

## v103z10

- A network drive that stops answering no longer stalls the checks for recent files, resume positions, subtitle timing and queued files.
- Clearing resume positions also covers files that are playing: they are not saved again when closed.

## v103z9

- Lyrics and subtitle timing, and recent folders, no longer keep hidden or deleted entries.
- No cover is cached for a hidden file, and cached covers are deleted on quit.
- Preferences > General > Privacy: Remember recent files, and Clear for recents, resume positions and cached covers.
- The system file dialog (Zenity) closes when the player quits.
- Remove missing files checks in the background.

## v103z8

- Hidden files, and files in hidden folders, are left out of Recents and resume.
- Entries for deleted files are removed.

## v103z7

- Theme panel: the four presets are gone.
- Backdrops and its choices share one row.

## v103z6

- Auto-hide duration and Scroll action are two side by side cards in General.
- Scroll action choices are picked directly on the card.

## v103z5

- Cleared the compiler warnings in ffplay.c.

## v103z4

- The glass darkens on its own over bright video.
- Fixed the Auto-hide help text spilling out of its card.

## v103z3

- Compact preference rows that open their choices on click.
- Labelled segmented sliders, with colour swatches for subtitle text.
- Control bar editor moved into General.
- Frostier glass and clearer icons.

## v103z2

- Preferences grows with the window, so more settings show at once.
- Short windows get a smaller header and an icon-only category bar.
- Help text is no longer shown twice.

## v103z
- Auto-hide duration is a short smooth slider, like the volume bar.
- Segmented bars (Preferences and Sleep timer) name their two ends.
- Subtitle font is four cards, each showing "Aa" in its own font.

## v103y
- Preferences > Scroll action is three cards with icons (Seek, Volume, Navigate). The chosen card is lit, with a line
  under the cards saying what scrolling does.

## v103x
- The option sliders (Preferences cards and Sleep timer) are bars cut into segments, one for each option. Only the
  chosen segment is lit.

## v103w
- Preferences: settings with fixed options (auto-hide duration, volume step, scroll action and others) are cards with
  a title, a dotted slider and a line about the chosen dot.
- Playback panel: the Sleep timer uses the same dots, with a line saying what it will do.

## v103v
- Right-click menu: the playback controls are right under the header. Preferences and Quit (or Close tab) are two
  boxes side by side at the bottom.

## v103u
- Preferences > General starts with three tiles: Fullscreen at start, Layout (Tabs or Classic) and Home button. A tile
  lights up in the accent colour while on; a click flips it.

## v103t
- The right-click menu has Repeat (left of Previous) and Shuffle (right of Next). Both light up in the bar colour
  while on, and the menu stays open when clicked.

## v103s
- The right-click menu is one card: a header (thumbnail, title, time, Media Info), tiles for Open, Queue, PiP and Playback,
  rows that fit what is playing (Subtitles for video, Lyrics for songs), and previous / pause / next.
- Queue, Media Info, Playback, Subtitles, Lyrics and Equaliser open inside that card with a back arrow (Backspace also goes back).
- Idle screen: a Recent list (12 files, kept in ~/.config/ffplay-custom/recent_files.txt, with Clear recent).
- Shortcut hints beside menu rows. A Preferences row.
- Small windows: the tiles show icons only and the card scrolls.
- Preferences: choosing a search result (its name, or Enter for the first one) opens its page and brightens the name
  for a moment.

## v103r
- Preferences: glass layout with a header (back, page name, search) and the categories along the bottom
- Choices of three or more show the one that is on and open their own page
- Thinner tint with a heavier blur, light cards with a faint edge; row icons removed

## v103q
- Preferences: rows are grouped into titled cards with hairlines between them
- Off/On choices are now switches; other short choices are segmented controls
- The line of help moved to the footer and follows the row under the mouse

## v103p2

- Buttons and chips nudge under the mouse; the hover highlight boxes and glows are gone.
- Icon buttons show their name on hover.
- Resume card, Undo card, tab menu and text box menu use the same glass as the other menus, so the Theme glass settings apply to all of them.

## v103p

- Delete removes the queue row under the mouse, Ctrl+Z puts it back.
- Removing an item shows a 5-second Undo card: Enter undoes, Esc hides it.
- In the tiled view, Delete removes the highlighted tile.
- Ctrl+O opens Open Media, Ctrl+V opens a copied path, F11 toggles full screen.
- Menu key and Shift+F10 open the right-click menu.

## v103o

- Standard editing in every text box: Preferences, tiled view and file picker searches, path bar, playlist name and colour hex
- Right-click menu with icons: Select all, Cut, Copy, Paste
- Double-click selects a word, triple-click the whole line, drag or Shift selects
- Ctrl+A / C / X / V, Ctrl+arrows, Ctrl+Backspace and Ctrl+Delete

## v103n

- Ripples are slimmer and more translucent, and drops fall less often.

## v103m

- Ripples are sharper, slower and seen from straight above.

## v103l

- Ripples now look like water: tilted rings with lit and shaded slopes, finer and fading as they spread.

## v103k

- Bars and Waves backdrops removed.
- Rings replaced by Ripples: slow waves from random spots that interfere.

## v103j

- Lyrics size slider in the Lyrics sub-panel.
- Click a timed lyric line to jump to that part of the song.

## v103i

- The Playback panel has one row for the playing file: Lyrics for songs, Subtitles for videos. Their options moved into its sub-panel.
- New subtitle settings: font, bold, outline, more text colours, background on/off and opacity, position, style reset.
- Tall sub-panels scroll in small windows.
- Scrolling lyrics by hand now stops at the first and last line, with a bounce.

## v103h

- Two more backdrops: None (plain gradient) and Waves (ffplay's waveform view in the theme colour).

## v103g

- Themes change colours only; a scrolling Backdrops row with Snow, Bokeh, Stars, Rain, Fireflies, Rings and Bars; Bubbles, Aurora and Video removed.

## v103f

- Flower backdrops replaced by light curtains with Snow, Bokeh or Stars; the Sakura and Mono Garden presets are now Rose and Mono.

## v103e

- New "Video" backdrop: loops ~/.config/ffplay-custom/backdrop.mp4 behind the idle and music screens (petals if the file is missing).

## v103d

- Flower backdrops repainted: shaded and veined petals with notched tips, blossoms with stamens, depth blur, and blossom boughs.
- A flower backdrop now also shows on the idle screen and on the music screen for songs with cover art.
- Petals is the default backdrop for a new settings file.

## v103c

- Colour picker: added a Dots | Smooth toggle (dot grid with lightness strip vs. classic square) and a copy button for the hex value.
- Backdrops: added flower backdrops (petal drift, night garden, and bloom pulse) dispatched with aurora and bubbles behind audio without cover art.
- Theme panel: added a Backdrop row (Bubbles, Petals, Garden, Bloom, Aurora) and wired preset defaults to backdrops.

## v103b

- Theme panel: each preset has a dot in its accent colour beside its name.

## v103

### Theme panel
- New Theme icon (a palette) in the top bar, left of the gear.
- It opens a drop-down under the top bar, on the right, holding the Appearance and Colours settings.
- Four presets across the top: Sakura, Mono Garden, Midnight and Aurora. The one matching your current values is highlighted.
- A preset sets the accent, glass colour, tint and roundness, turns Solid off, and resets the separate seek and volume colours. It is saved at once.
- The Theme and gear icons switch straight from one panel to the other.

### Preferences
- Appearance and Colours are no longer listed in the sidebar.

## v102d

- File picker: its right-click menus get icons (play, next, add, playlist, ...) and its sidebar rows, file rows and menus nudge under the mouse like the other lists.
- The "Add to playlist" chooser rows and the Preferences category sidebar nudge too.
- Queue panel: the sleep marker is the moon icon of the Sleep menu instead of the letters Zz.

## v102c

- Every list row now nudges under the mouse, as Preferences and the sliders already did: the popup menu, the queue panel (items, Add to queue, the Queue options strip and its rows), the menu of a queue item, the rows of the Playback panel, the tile menu, the View popup and the tab menu.
- New icons: a plus before "Add to queue..." and an icon before each row of the tile menu.

## v102b

- Queue panel: a "Queue options" strip under the top row opens five options in place of the queue (the strip becomes "Back to queue"): Clear upcoming, Clear played, Save queue as playlist, Remove missing files and Remove duplicates. Each one says how many items it took out, and the playing item is never touched.
- Menu of a queue item (right-click): Play next (right after the playing item) and Move to end.

## v102

- Shuffle no longer changes what plays. Only the items still to play after the playing one are put in a new order: the playing item, the items that already played, an item clicked to play next and a next item already open for the crossfade keep their places. A song added while Shuffle is on respects the same places.
- Queue panel: a note (song) or a screen (video) icon before each item, so audio and video items can be told apart.

## v101zb

- The speaker icon is back to its vertical bars, folding into the cross when muted (the curved waves of v101za are gone). The bars keep the smooth edges from v101z. The rest of v101za stays: the bigger PiP button and speaker and the shorter volume bar in the Playback panel, no slash on the muted speaker in the video bar, and the soft slanted lines and tick marks.

## v101za

- The speaker icon's waves are now curved arcs with round ends (like the line-icon set); when muted they give way to a small round-ended cross.
- The video bar no longer draws a slanted slash across the muted speaker (its own cross is enough).
- The remaining slanted hand-drawn lines (`ui_q_line`, the tick marks in the file picker) get round ends and a soft edge.
- Playback panel, transport row: the PiP button is as wide as Repeat and Shuffle (same chip, 30 px icon), the speaker is as big as they are, and the volume bar stops at 96 px instead of running to the panel's edge (room for A-B repeat and screenshot buttons later).

## v101z

- The animated speaker icon (`ui_vol_anim`, drawn in 8 places) now has smooth edges: the stem and the cone are one outline with a one-pixel soft fringe, and the three waves and the mute cross are soft strokes, like the rounded panels and the other icons. Nothing about its shape or its animation changed.

## v101y
- Control bar, the queue panel's transport row, the repeat button and the bar editor chips: previous, play, pause, next and repeat are drawn with the smooth icon set (the transport icons of v101x and the repeat icon of v101s) instead of plain rectangles, triangles and thick lines whose slanted edges showed steps. Removed two helpers nothing uses any more (ui_tri, ui_bezier), which also clears one compiler warning.

## v101x
- Music screen: the previous, play, pause, next and queue buttons are drawn with the smooth icon set, like shuffle and repeat, instead of plain rectangles and triangles whose slanted edges showed steps. The four transport icons are new and can be reused by the control bar later.

## v101w
- Soft edges on every rounded shape: panels, pills, slider tracks and fills, dots, discs, the artwork frame and the shadows. Corners were built from 1 px strips with whole-pixel insets, so every curve was a staircase. They are now drawn with a 1 px fade along the outline, like the tilted covers already had. Straight edges on whole pixels stay as crisp as before, and tiny shapes keep the old drawing.

## v101v
- Music screen: the album artwork's corners are now really the frame's. Every square cover had a rounded cut baked into its pixels (a circle of an 11th of its size, about 58 px here), which was always rounder than the frame whatever radius the drawing asked for. The artwork is now drawn from a copy of the picture with square corners, so only the drawing rounds it, with the frame's curve and radius. The other views keep the baked corners.

## v101u
- Music screen: the album artwork's corners now have the same curve as the frame around it (the frames use a gentler squircle curve, the artwork used a plain circle arc, so it looked much rounder at the same radius). The view that draws the artwork alone does the same.
- Spinning disc: drawn with smooth edges. Every ring has a thin soft edge, and the discs and the label have many more segments, so the concentric grooves no longer look stepped.

## v101t
- Music screen: the artwork's corners now have the same radius as the frame holding the artwork and the controls (the view that draws the artwork alone uses the same rule).

## v101s
- Shuffle icon is now sharp: it uses the smooth line-icon set (anti-aliased, any size) instead of jagged lines, so the music screen, the control bar, the queue view and the transport row all show the same crisp icon.
- Music screen: the shuffle icon scales with the window, like previous, play and next.
- Music screen: repeat button added before the queue button (off, all, one with a small 1, the same states as the other repeat buttons), with the same sharp icon style. Shuffle and repeat sit at the same distance either side of the play button.
- Music screen: the artwork's corners are only slightly rounded now (a 44th of its side, was an 18th).

## v101r
- Music screen: every control now sits inside the seek line's width: the speaker at its left end, the queue button at its right end (still under the line), and shuffle, previous, play and next evenly spaced between, so nothing looks cramped.
- Music screen: shuffle button added to the left of previous. It does what the other shuffle buttons do (shuffles the queue, restores the order when switched off), uses the same icon, and lights up in the bar colour while on.
- Music screen: the volume bar is shorter and unfolds to the right over the shuffle button, which fades away under it and returns when the bar folds.

## v101q
- Music screen: controls redone. The speaker sits at the far left with its volume bar growing to the right (no longer over the speaker, wide enough to show the number); previous, play and next stay centred under the artwork and the queue button sits at the far right.
- Music screen: the shuffle glyph added in v101p is gone from the controls row (it had no button of its own).
- Music screen: the volume bar's left edge no longer moves while it unfolds, so dragging it does not jump.

## v101p
- Music screen: moved the speaker icon to the leftmost position with a shuffle glyph just before the previous button.
- Music screen: made the short volume strip unfold rightward over the shuffle slot while hovered or adjusted, then retract when released.

## v101o
- Music screen: raised the pointer hover timestamp higher above the seek bar so it is less cramped.
- Music screen: centred the play/pause control on the seek bar and placed the compact volume strip on the left before the previous button without extending past the seek bar.

## v101n
- Music screen: the seek line is shorter and centred under the artwork, with its hit area matched to its width.
- Waveforms: progress is filled in the seek bar's colour up to the playback position, with no extra position bump.
- Waveforms: hover timestamps are removed from the music screen and queue view waveforms (kept on the seek bar).

## v101m
- Music screen: the seek line is a fill-in bar without a knob.
- Music screen: the dark card is now a soft, see-through panel with a shadow.
- Music screen: the volume bar is as tall as the speaker icon and shows the level inside.
- Waveforms no longer mark the playback position (clicking them still seeks).
- The time under the pointer has no dark background.

## v101l

- Music screen card: cover artwork, flat seek line and transport controls now sit together in a dark card on the left, with the spinning vinyl disc peeking out from its right edge; the queue button gives way cleanly while the volume line unfolds.
- Live waveform: audio samples are kept for every song so the waveform under the card and in the queue view dances in real time with the loudness, coloured in the accent colour up to the playing point and interactive for click-and-drag seeking.
- Hover time pills: resting the pointer over the music screen's seek line, its waveform or the queue view's waveform shows the exact timestamp in a small pill above it.
- Music miniplayer: the PiP window gets its live waveform strip back above the seek bar and refreshes smoothly while playing.

## v101k

- Music screen: the live pitch bars are replaced by a voice-note style waveform of the whole track (thin rounded bars; the played part is white, the rest dim). Click or drag on it to seek.
- Queue view: the smooth waveform is now the same rounded-bar waveform, taller, with the time played on the left and the time left on the right. Click or drag on it to seek too.
- Seeking from the waveform shows the target position straight away while the seek is on its way.
- The seek area on the music screen is taller, so the bars are easier to hit.

## v101i

- Equaliser: the response curve is now drawn as an anti-aliased line (~1.8 px thick with smooth edges), rendered once per set of gains and cached as a texture instead of sharpened or glowed per frame.
- Playback: added subtle icons before the remaining Playback rows — Equaliser (row and card), Subtitles, Load subtitle/lyrics file, Subtitle delay, Show lyrics, Lyrics timing, Audio track, Video track, and Back to Playback — matching the sliders and aligning their labels cleanly.

## v101h

- Equaliser: the bars fill from the bottom like a level meter, so a flat band fills up to the 0 dB line, boosts rise above it and cuts fall below it. No more short floating stubs for small gains.
- Equaliser: the 0 dB line is a thin marker across the bars.
- Equaliser: a smooth response curve over the bars shows the combined result of all ten bands, on the same +-12 dB scale. It follows every change live, including Ctrl bells and presets.

## v101g
- Equaliser pills are sized to their names and packed closely in rows.

## v101f
- Each equaliser preset sits on its own pill, which follows the roundness setting.
- Dance replaces the Afrobeats preset.

## v101e
- Equaliser presets added: Pop, Rock, Electronic, Hip-hop, R&B, Afrobeats, Jazz, Classical, Acoustic.
- Loudness is now a quiet-listening curve, no longer close to Rock.

## v101d
- Titles, menus, tabs and the PiP window borrow a system font for characters the chosen font lacks.
- Long Chinese and Japanese subtitle lines wrap instead of running off the picture.

## v101c
- Characters the chosen font lacks (music notes and more) are drawn from another system font, in subtitles and lyrics.
- Subtitle codes such as &amp; and &#39; are decoded; invisible direction marks are dropped.

## v101b
- One Subtitles menu: the separate right-click entry is gone, everything is under Playback.
- Playback > Subtitles opens the list (Off, tracks inside the video, files), with Back.
- Load subtitle file now shows for every video, also one with no subtitles yet.
- Songs: show lyrics and Load lyrics file are in Playback.

## v101a

- Subtitle size now follows the slider over its whole range (50 to 200 percent): the size is rounded instead of cut to 14 to 96 px, so the ends of the slider no longer do nothing on a small or a very tall picture.
- Subtitle words no longer vanish while the size slider or the window moves through many sizes: the subtitle text keeps one font of its own (the shared font list held 32 sizes and never let one go), and if a size cannot be made the words stay as they were.

## v101

- Equaliser: ten bands (31 Hz to 16 kHz, one octave wide, +/-12 dB) at the start of the audio filter graph, behind a preamp that lowers the level by the highest point of the combined curve, to guard against clipping. Playback > Equaliser opens the card: On / Off switch, presets (Flat, Bass boost, Vocal, Treble, Loudness, Custom) and the ten bars. Choosing a preset or moving a band switches it on.
- The bars snap to whole dB with a detent at 0 (Shift: 0.1 dB); Ctrl moves the neighbours as a bell; a double click puts one band back to 0; the wheel steps 1 dB. The last custom curve is kept.
- A gain that changes while a song plays goes to the running filters as a command (no rebuild, no click); only the On / Off switch rebuilds the graph once. Settings: eq_on, eq_preset, eq_gains, eq_custom.

## v100n

One direction for every slider: a two finger swipe up (or the wheel turned the same way) always makes the value bigger, a swipe
down always makes it smaller.

- Seek bar: a swipe up seeks forward, a swipe down back (it was the other way round).
- Playback panel: the volume on the transport row, the Subtitle delay and the Lyrics timing follow the same rule.
- Music screen: a swipe up over the speaker or its volume line is louder.
- PiP window: a swipe up on a video's miniplayer is louder, as in the main window.
- Unchanged, already right: the Preferences sliders and the colour hue strip, Crossfade, Sleep timer, Speed, Subtitle size,
  and the volume bar.

## v100m

- Lyrics timing and subtitle delay are remembered per file (~/.config/ffplay-custom/timing.conf, like resume.conf; the last 200 are kept, a file set back to 0 is forgotten).
- Subtitle size is a smooth slider (50 to 200 percent of the medium size) in the Playback panel and in Preferences > Subtitles. Same look as the speed slider: no knob, a fill. The wheel moves it in steps of 5 (the arrow keys too in Preferences); in the Playback panel a click on the name goes back to 100.
- An old settings file keeps its subtitle size: sub_size (Small to Extra large) becomes sub_scale (78, 100, 130, 174 percent).
- The subtitle size is no longer rounded to even pixels, so the slider moves the text in finer steps.

## v100g

A Subtitles menu and Preferences page, loading a subtitle file by hand, and two view fixes.

- Right-click menu: a new Subtitles row while something plays. Its panel lists Off, the tracks inside the video and the files beside it, with size and delay for text subtitles. A song with lyrics gets the Show lyrics row there.
- Load subtitle file: opens the file picker on subtitle files only. It is in the Subtitles panel, and in the Playback panel when the video already has subtitles.
- Preferences: a new Subtitles page with text size, background box (none, light, medium, solid), position (bottom, raised, top), colour (white, yellow) and loading files found beside videos.
- A parked search keeps its scroll position when you come back to it.
- Songs now have the Stripfilm view in PiP too.

## v100f — 2026-12-11

**One Stripfilm view for songs and videos.** Songs now open the same Stripfilm view as videos, with the music screen itself as the large tile.

### New
- The music screen shrinks into the large tile when the view opens and grows back to full window when it closes; reversing half way runs the same path backwards.
- The cover artwork flies from the music screen to its own small tile in the strip (and back), turning into the tile as it lands. If its tile is out of sight it shrinks to the middle and fades.
- The lyrics fold behind the artwork like a turning page as the view opens, and unfold on the way back.
- Songs with no artwork get a solid placeholder card, so nothing shows through mid-flight.
- If a song starts while the Stripfilm view is up, the view stays open instead of dropping back to the music screen.
- Inside the large tile the music screen stays live: the mouse, seek bar, volume and buttons work there, scaled to the tile. A click elsewhere on the tile returns to the full music screen.
- The wheel over lyrics and volume works in the strip too.
- The queue button on the music screen steps on to the strip when the view is already active.

### Changed
- v100l: a song in PiP shows the PiP note card in the artwork of the Stripfilm's large tile too; leaving PiP, the artwork grows out of it there as well
- v100k: all compiler warnings cleared (duplicate prototypes, unused variables and functions, one declaration moved, one snprintf capped); no change in behaviour
- v100j: a song in PiP keeps the music screen, with the PiP note tile where the artwork is; leaving PiP, the artwork grows out of the tile
- v100i: a song that plays in a PiP window opens the Stripfilm and the tiles in the main window (the view was not drawn, so the window went black)
- v100h: the caret of the search boxes (Preferences, tiled view, file picker) goes where you click and edits there; Load lyrics file for songs; the music-screen title is trimmed like the small tiles; a song in PiP gets its tile in the Stripfilm
- Songs and videos share one set of steps, swipes and Esc handling (the separate v100b music strip path is gone).
- The large tile of a song keeps the window's shape, with no title above it (the music screen has its own) and no letterbox bars.
- Keys are held while the view is closing back to the music screen.
- Only shown when the window has room (at least 560×360), a queue is playing and PiP is off.

### Removed
- The old music-strip state (`ui_ms_strip`, `ui_ms_tab`), the old cover overlay (`ui_ms_fade` calls) and the unused `ui_spring_u` helper.

Every update to ffplay-custom, newest first. The numbers match the `patch_queue/patch_queue_vN.py` scripts.
## v100e

- Music screen: smoother move between full screen and Stripfilm (the screen now scales as one picture, without whole-pixel steps).
- Music screen: the cover's flight to and from all tiles uses the same spring as the video views.
- Fading the large music tile no longer dims its soft text first.

## v100d

- Text subtitles: the text tracks inside a video (SRT, ASS, mov_text, WebVTT) are now drawn; they were thrown away before. Words sit in a soft dark box at the bottom, lifted while the bar is up.
- Subtitle files beside a video (name.srt, name.en.srt, .vtt, .ass, .ssa) are found. A video with no subtitles of its own shows the first one; the Subtitles row of the Playback panel goes through the tracks inside the video, then the files, then off.
- A subtitle file dropped on a playing video loads for that video and is never queued.
- Playback panel: Subtitle size (Small, Medium, Large, Extra large) and Subtitle delay (0.1 s steps, wheel too) while text subtitles show.
- Lyrics: a .txt beside the song is read last (no times), Show lyrics and Lyrics timing rows in the Playback panel (settings: show_lyrics, sub_size).
- Subtitle and lyrics files in Windows-1252 are read correctly.

## v100c
- Music Stripfilm: the strip stays where you leave it.
- Music Stripfilm transitions are as smooth as the video ones.

## v100b
- Stripfilm view for songs: the music screen over a strip of the queue.

## v100
- Lyrics on the music screen, from .lrc files and song tags (local only).

## v99f
- Opening the music queue: the cover shrinks into its tile.

## v99e
- Closing the music queue: the playing tile grows into the cover.

## v99d
- The queue button on the music screen opens the queue again, with its fade.

## v99c
- Centred right column, live waveform, knob-free bars, steady seeking, fade to the queue, end-of-queue switch in the Playback panel.

## v99b
- Roomier music screen with a seek line under the waveform; animated volume speaker and slider across the player.

## v99
- Music screen: cover and seek waveform on the left, title and controls on the right, short unfolding volume line.

## Repository (after v96d)

- README rewritten: what the player does today, a five-step install, keys and gestures, where it keeps its files, and a short troubleshooting list.
- `scripts/install.sh` writes the app-menu launcher once (it used to write it twice, and the second copy lost its `TryExec` line). The Desktop shortcut is still added on first install when there is a `~/Desktop` folder.
- CHANGELOG tidied: one list, newest first, every version under its own heading. Nothing was removed.
- `scripts/make-deb.sh` packs a finished build into a `.deb` (dependencies are worked out from the binary and pulled in by apt; it never ships an `ffplay`, `ffmpeg` or FFmpeg libraries, and never conflicts with or replaces them). README has an easy-install section for it.

## v98c

- A swipe down with a search open now leaves the List view too (and parks the search).
- The search results of the List view are centred like the browsing page.

## v98b

- Mixed queues: a video that follows songs now plays in the full window. The queue view a song shows is no longer carried over to the video (it stays if you opened the tiles yourself).
- A swipe down with a search open and the results at the top leaves the view and parks the search. Swiping back up, or back during the same swipe, brings the text and caret back.

## v98

- No code change: the patch script did not apply. The view work is in v98b.

## v97c

- End-of-queue action: the third choice now reads "Quit player".
- Preferences: the line explaining that choice is back under "End-of-queue action". v97b had put it under "Scroll action".

## v97b

- End-of-queue action: "Quit" is now "Quit when all done", and the line under it says what the choice does with several tabs.
- Playback panel: the tab shows the action it will really take instead of "Same as Preferences".
- Crossfade is called "Crossfade" again (the long name ran into its slider).

## v97

- One end-of-queue action with a per-tab override; continue in PiP when closing a tab; neutral wording and hint lines; PiP badge, tile outline, search and menu glass fixes.

## v96d

- Dropping files: only audio, video and picture files and folders are taken

## v96c

- Drop screen shows while a file hovers (X11 drag messages), PiP stand-in for the video in full window, Stripfilm, tiles and menus

## v96b

### Added
- Preferences has a Playback category: Volume step, Remember volume, Quit when the queue ends, the tab defaults, Dropping a file and the three Resume settings.
- Three new Playback settings for what new tabs start with: Close tab at queue end, Pause on tab switch and Continue in PiP on switch. Continue in PiP is now saved between runs.
- File picker: "Play folder in new tab" in the right-click menu of a folder.
- Drop screen on the idle window, in the style of the PiP note: the window dims, a dashed frame walks along the edge and the open icon floats. It never shows while something plays.
- One selection, one tab: files opened together from outside (all selected, then opened) or sent from the picker's new-tab action open in one tab; the next selection opens in another new tab. An empty tab that is shown takes the selection instead.

### Changed
- Playback panel: the tab options are now Continue in PiP when switching tabs, Pause when switching to another tab, Close tab at end of queue. The "This tab / also the default for new tabs" text is gone.
- File picker, right-click on a folder: Play folder only when nothing plays in the tab; Play folder next and Add folder to queue when something plays; then Play folder in new tab and Add folder to playlist. "Open folder" is removed (double-click still opens a folder).
- Tab right-click menu and the tab strip stay visible while the mouse is on either of them. After the mouse leaves they stay 3.5 seconds, then fade out.

## v96

### Added
- Picture in picture button in the transport row, between Shuffle and the speaker: sends the tab to its own small window and back.
- New icons: house (Home), picture in picture, plus.
- Window title follows what plays; with more than one tab open it reads "ffplay-custom : Multiple Tabs".
- Mouse wheel over the hue strip of the colour picker turns the hue.
- The scroll bar of the small tiles can be taken and dragged: thumb grabs where it is, clicking the track jumps. It thickens and brightens under the mouse.

### Changed
- Tab right-click menu redone: larger rows, an icon in front of each, wider card, rows in three groups (PiP and Mute, New tab, Close tab and Close other tabs) split by a thin line.
- New tabs open to the right of the tab that is shown (or the one a fast + click is already going to).
- Playback panel shows three tab options instead of four; "Resume from last position" now lives in Preferences only (Preferences > Resume files decides).
- Preferences: a slider under the mouse always takes the wheel; the page scrolls anywhere else. The Home button row uses the house icon.
- Small tiles to Stripfilm transition: the tiles of all fade out first, then the strip comes in. The fade now comes after the hover brightening, so a tile under the mouse no longer stays behind as a ghost.

### Fixed
- File picker scroll bar is let go when the mouse button comes up (it used to stay stuck to the mouse).
- No live preview starts under the mouse while the view is changing between tiles and Stripfilm.

## v95b

- PiP corner resize, seek bar and volume slider in the PiP, PiP for songs, tab switching fixes. The PiP window resizes from its corners only and keeps its shape, like the old miniplayer (diagonal arrows over a corner). The cursor no longer hides while it is over a PiP window. PiP foot: the seek bar along the bottom (no knob; it thickens under the mouse) shows the exact time under the mouse, with the preview picture when the window is big enough, and a volume slider at its right end in wider windows. The wheel changes the volume, left and right seek 10 s (or change song). A tab in the background gets its own previews while its PiP seek bar is hovered. Songs have a PiP: the music tiles. Swipe them (drag, or two fingers sideways, they scroll freely and settle on an item), tap a tile to play it, tap the middle one to pause; a press that is not on a tile moves the window. The main window shows the same note as for a video. Switching tabs: a song's tab keeps its queue view (tiles) on all the time, and it was carried over to the next tab, so a video opened as small tiles. The queue view now belongs to each tab. The row of tiles no longer glides from the other tab's place, the backdrop colours are taken again, the pause view of one tab is not mixed up with the next one's, and the seek previews of a tab come back after another tab or a PiP used them.

## v95

- picture in picture per tab, tab mute icons, the tab's right-click menu, drag to reorder. Picture in picture, one window per tab: a video tab leaves the main window for its own small borderless window (on top, resizable, dragged by the picture, remembers its place). The main window shows a note in its place. PiP header: Play / Pause, speaker, Back to tab and Close (closes the tab it came from; the only tab goes to its idle screen). A right click on the header opens the window manager's menu, as on the main window. A progress line along the foot seeks. The tab strip: the PiP sign sits on the focused tab and shows on other tabs under the mouse (pink while that tab is in PiP); a speaker on audible tabs, struck through when muted, a click mutes that tab. Tabs are 110 px wide at least. Tab Options: Continue in PiP when switching tabs (always off in a new tab, not saved): leaving the tab moves it to PiP, showing it again brings the picture back. A tab in PiP is never paused by switching. Right click on a tab: Picture in picture, Mute tab, New tab, Close tab, Close other tabs. Drag a tab sideways to reorder. Tabs layout: the whole-window PiP button is gone and the gear sits next to full screen. Classic keeps the old button.

## v94c

- Preferences > General: Ask before resuming (Ask shows the resume card, Resume at once goes to the place without it) and Resume files longer than (Any length, 5 min, 10 min, 20 min, 30 min, 1 hour; 10 minutes as before). The resume card takes Enter (Resume) and Esc (the x).

## v94b

- Playback panel > This tab: Resume from last position (per tab, new tabs start with the value last set). A file that was left part-way shows a prompt, Continue from 1:23:45?, with Resume and an x: it waits 5 seconds (a thin line runs down), a click on the card goes to the place, the x or the end of the time plays the file from the start; a file closed in its first 20 seconds keeps its old place. Tabs in the background now crossfade into the next item like the shown tab does.

## v94

- Tabs keep playing in the background (concurrent audio), with a per-tab option Pause when switching to another tab in the Playback panel; dropping a file or folder on the window plays it or adds it to the queue (Preferences > Dropping a file; a drop on a tab goes to that tab); a long file starts where it was left (Preferences > Resume files).

## v93

- Playback speed. A Speed slider is the first row of the Playback panel (0.5x to 3x in steps of 0.05, wheel steps 0.05, a click on the name goes back to 1x). The speed belongs to the tab and carries over to the next files of its queue; a new tab starts at 1x. The sound goes through atempo (pitch stays), the clocks and the picture follow, and the crossfade starts when the real time left is the crossfade length.

## v92

- Playback panel: crossfade and sleep timer moved in from the queue panel, Repeat / Shuffle / volume row with mute, Audio / Video / Subtitle rows; Playback row in Classic and on the idle screen

## v91

- Preferences is a window again (gear button in the title bar, Ctrl+,), the Preferences tab and the menu row are gone; Tab Options becomes Playback; no line under the active tab

## v90c

- Open Media: the header is split in two. The folder tree has its own header with the title; the list has floating pills (back/forward/up, path, Sort, list/grid, search, close) and its rows scroll behind them.
- Open Media: the search pill grows from the search button over the path (animated); the x sits where the button was.
- Preferences: the left pane has its own header ("Preferences"), the page has its own header with the search pill, which also grows from its icon; rows scroll behind it.
- Preferences: icons for the categories; "Preferences and Theming" shortened to "Preferences" (panel, tab, window title).

## v90b

- Tabs: the title is centred in the tab; the active tab's indicator is a short quiet bar (like the mark under the playing Stripfilm tile).
- The mouse cursor is an I-beam over text boxes (tiles search, picker search and typed path, Preferences search, hex field, playlist name).
- The scroll bars of Preferences and the file picker can be taken and dragged (thumb) or clicked (track); they thicken under the mouse.
- Search boxes float as glass pills with an x beside them: tiled view (new x), file picker, Preferences. Rows scroll under the pill.
- Preferences: Home button row is greyed (and inert) in the Classic layout.

## v90

- Home button (General > Home button, off by default): one button at the left of the tab strip that stops the tab that is shown and returns it to its idle screen, queue kept. Tab Options in the right-click menu (tabs layout): Close tab at end of queue, per tab, and the value last set is what new tabs start with.

## v89

- Preferences and Theming is one permanent first tab (docked page, no overlay, cannot be closed); Close tab / Quit count only tabs that play things; Tabs/Classic switch moves the page between the tab and the overlay; Ctrl+, opens it

## v88

- Tabs / Classic moved from the right-click menu to Preferences > General > Interface layout; the tab cards are rounded and follow the Roundness setting (square at 0)

## v87

- Tab strip: browser-style tabs in the title bar (+ button, Ctrl+T / Ctrl+W / Ctrl+Tab, middle-click close), each tab with its own queue and its own idle screen; leaving a tab pauses it, coming back plays it on; menu: Media Info only while playing, Quit reads Close tab with several tabs, new Interface row (Tabs / Classic)

## v86: the Tab struct (still one tab)

- Everything that belongs to one playing thing now lives in struct Tab: window, renderer, audio device, the playing stream, the play queue (shuffle, repeat, forced item, removed items), the sleep timer, the crossfade state and the volume kept from item to item.
- There is one tab, ui_tabs[0], and cur_tab points at it. Nothing on the screen changes.
- `window` is written cur_tab->window in the code; the other moved names are macros for cur_tab->name, so the playing code is unchanged.
- Shared by every tab and still global: colors, keys, folders, the bar layout, the settings table.

## v85: icons in the control bar tray

- Preferences > Control bar: the elements that are not on the bar show as their icons, like the bar above (skip buttons keep their seconds).
- The name of the element under the mouse is written above the bar.

## v84: control bar elements and a drag-and-drop bar editor

- The control bar is a row of elements: previous, play/pause, next, shuffle, repeat, elapsed time, remaining time, seek bar, skip buttons, mute, volume bar and volume number.
- New on the bar: play/pause, both time counters and mute. Skip buttons can jump any of the offered number of seconds, back or forward.
- Preferences > Control bar: drag chips to move them, add them from the tray or drag them off the bar; Reset bar brings back the default. The real bar changes as you go.
- The editor shows the whole bar on one row, as small pictures of the elements; it takes a second row only when it is truly full.
- In a narrow window the least important elements drop out so the seek bar keeps its room.
- New settings.conf line: bar_layout.

## v83: Preferences page, search, colour picker, Solid mode

- Preferences is a page: categories (General, Appearance, Colours) on the left, a scrolling page on the right, built from the settings table
- Search in Preferences: type to filter every setting; an x beside the box (or Esc) closes it
- Scrolling choice row: the Accent color presets scroll sideways (wheel, swipe, arrows) and open at the chosen preset
- Live colour picker: square, hue strip, hex field, recent swatches; accent, seek bar, volume bar, glass, with Follow accent
- Interface style: Glass or Solid (plain fill, no blur, text light or dark by brightness)

## Repository (after v82)

- Settings table: every setting is one line in a table that loading, saving and resetting all read. Old settings files load as before; a folder path with a comma is no longer changed.
- Split colours: new settings.conf lines seek_color, volume_color and glass_color (red green blue, or follow = the accent color); they follow the accent until set.
- New colour presets (Accent color): Bubblegum, Hot Pink, Sakura, Orchid, Sunset, Mint, Electric Cyan, Gold, Teal, Gray, in place of Blue, Green, Red and Amber. A new settings file starts with Hot Pink; a saved bar_color is kept.

## v81

- the idle screen makes room in a small window: Open Media, Queue, Media Info and Preferences grow the window around its centre and put it back when they close; the idle menu always fits (Quit is no longer cut off); hovering Queue or Media Info in a small window no longer opens a cramped panel

## v80

- Video lengths on the tiles now use the same text, size and brightness as the titles. In v79 they could fall back to the pixel font because the player held only 8 text sizes; it holds 32 now.
- Search is tighter: every typed word has to be found, and letters scattered over a name no longer count. It still allows small typos, letters left out of a word (wzkd finds Wizkid), words typed together (burnaboy finds Burna Boy) and missing apostrophes (dont finds Don't).

## v79

- List view: the two smallest tile sizes are gone. Three sizes are left, all with titles; a saved size that was removed becomes the smallest one left.
- Video lengths on the two largest sizes now look like a phone's video grid: plain white text in the bottom left corner (00:29, 05:25), with no box. This fixes v78's label spilling out of its box.
- Video lengths are read in the background, so the window no longer opens files while it draws.
- Ctrl + and Ctrl - stop at the largest and smallest size. The size button still goes round.

## v78

- List view: Ctrl + and Ctrl - change the tile size; the two smallest sizes have no title under a tile, and the two largest show each video's length on the tile.
- Stripfilm: Up and Down step along the strip instead of opening all the tiles; the wheel still seeks or changes volume over the seek and volume bars.
- The tile being dragged no longer fades out in its place.
- Build workflow: patch_queue_v78.py also keeps ~/Documents/ffplay-current.c up to date.

## v77

- List view small tiles: only the title under a tile (videos too); five tile sizes (two larger ones); the tile being dragged follows the size setting (8% larger than the tiles, not a fixed large size).

## v76

- Small tiles: the search box and its buttons float as liquid glass. The tiles scroll up behind them and show through, blurred a little and bent at the rim, with a thin bright edge.
- A tile behind the box or a button can't be hovered, tapped or right-clicked through it.
- The view button no longer moves when you switch between Grid and List view.
- The tile size button has a new icon (a small square beside a large one), so it no longer looks like the view button.

## v75

- Small tiles: the gear and its menu are gone. A round view button next to the search box switches between Grid view and List view; its icon shows the view a click goes to.
- List view: a new size button cycles through three tile sizes, Smaller, Small and Large (Small is the v74 size). The choice is saved in settings.conf as tiles_size.
- Search: program folders (node_modules, __pycache__, site-packages, dist-packages, venv, snap) are no longer looked into, empty files are left out, and .ts and .m2ts files are listed only if they are real MPEG transport streams.

## v74

- The small tiles have their own preferences menu: a gear icon next to the search box opens View > Grid view / List view (saved in settings.conf as tiles_view).
- Grid view is the small tiles as they were (rows that scroll sideways).
- List view: smaller small tiles with only the title under them, close together, packed into the window and scrolling up and down. The page scrolls with the wheel and two-finger swipes (a swipe down from the top still closes the view), and the arrow keys move by tile and by row.
- Searching keeps the sections (In this queue, In Videos, In Music, Elsewhere) in both views; in List view they are stacked on one page, each as its own block of small tiles.

## v73

- small tiles: the highlight frame is thicker, has the corners of the tiles (the roundness setting) and is only on the tile in focus, not on the one under the mouse

## v72

- miniplayer: the music tiles scroll and stay where they are left (the row was put back on the playing item in every picture); the highlight frame is a little brighter and is on the small tiles too

## v71

- tile view back for a queue of songs only (two rows, swipe up or Tab); tight spacing that is not crammed and the tile in focus only a little larger, for videos, songs and both; repeat the queue goes back to the top

## v70

- music tiles: no room for the disc on a tile that does not play (the room opens smoothly, the tiles to the right glide); miniplayer: a sideways drag or swipe scrolls the music tiles and they stay where they are left

## v69

- Stripfilm view: the highlight is the frame of the seek bar's preview pictures and moves along the tiles; the strip scrolls only when the highlight nears an edge, and picks up speed; no more ghosts of the tiles in the band behind the strip

## v68

- Stripfilm view: typing no longer starts a search, every key binding works as with the view closed (Tab, Esc, Enter, Left, Right, Up and Home/End still move the view; Tab closes it)

## v67

- tiled view (two rows and the search sections): tiles closer together and bigger; miniplayer: the music tiles scroll freely with the wheel / two-finger swipe and settle on the nearest item

## v66

- the small tile view has two rows at most; it does not open for a queue of songs only; in a queue with videos and songs, two songs take the room of one video tile, sit on the videos' bottom line and show only the title of the song

## v65

- a tap on the search box starts the search (blinking caret); while a search is on, two finger swipes only scroll the sections and never close the tiles, Esc ends the search and the usual swipes (tiles -> strip -> full video) work again; pausing in a Stripfilm view you opened yourself stays in it (the Space key's typed space was sending it to the tiles)

## v64

- search results in sections one under the other on a page that scrolls (wheel or two finger swipe, the arrow keys bring a section into sight), each title above its row with the items starting at the far left; a right-click menu action while searching (Play next, Add to queue, Remove) no longer refreshes the view

## v63

- text drawn naturally (no extra sharpening); tiles-view search box with its own background, a search icon and text that stays inside; search sections In this queue / In Videos / In Music / Elsewhere; exit at the end of the queue closes the window, off pauses at the end (songs too); repeat fixed (a normal end of file was counted as a failed file); miniplayer music tiles swipe through the queue; up/down wheel and two finger swipes on the seek and volume bars always adjust; tiles of all -> strip -> full video (never straight to the video)

## v62

- The "may be truncated" compiler warnings are gone: the file picker now joins and copies paths with FFmpeg's av_strlcpy and av_strlcat, which cut an over-long path at the same place as before. Nothing the player does changes.

## v61

- Stripfilm scrolling is as it was in v59 again: v60's spring and squeeze are gone, so tiles keep one fixed spacing and no longer overlap when you swipe fast.
- Stripfilm: all strip tiles are one size again; v60's larger middle tile, the dimming of the others and the glow behind it are gone.

## v60

- Transitions: a video can open straight into the small tiles without the Stripfilm view flashing past; between the two views, the large tile and the strip tiles glide into their places among the small tiles, and back.
- The seek and volume bars glide with the large tile to the bottom of the window.
- Stripfilm scrolling: the strip eases in and settles without overshooting; the middle tile is the largest, with a soft glow, and the others get smaller and dimmer; tiles squeeze together with speed and ease back.
- Stripfilm: covers and file icons are square too (the rounded corners built into their pictures no longer show).
- Thumbnails are read ahead of time, nearest to the playing item first, so the strip has them when it opens.
- Pausing a video with two or more items in the queue now opens the Stripfilm view, not the small tiles.
- File picker: playing or adding a folder follows the picker's sort order (Name, Modified or Size, either direction).

## v59

- Scrolling: the spring-loaded squeeze is gone; the tiles scroll as they did before the Stripfilm view (same spacing, same glide).
- Stripfilm: a long strip starts at the far left (even at its first item) and ends at the far right; a short one is centred.
- Stripfilm: a taller strip; the large tile sits higher and its title is above it.
- Transitions: full video, Stripfilm and the tiles of all are one smooth motion on a spring; each step builds on the one before, and a change of mind in the middle stays smooth.
- The large tile moves into the small tile of the playing video when the view goes on to the tiles of all (and back); the tiles rise into place and the strip slides away.

## v58

- Stripfilm: the strip sits on a flat, dark frosted band, edge to edge, with one fixed height.
- Stripfilm: the strip tiles, the tiles peeking behind the large one and the large playing tile are square, whatever the roundness setting is.
- Stripfilm: hovering or dragging a tile no longer makes it bigger; the tile under the mouse only brightens and plays its preview.
- Stripfilm: the seek and volume bars (and the previous, next, shuffle and repeat buttons) sit in the bottom of the large tile; the video's title sits under it.
- Stripfilm: tapping a tile plays it and the view stays open.
- Scrolling (Stripfilm and the small tiles): tighter, with less springing; tiles shrink as much as they come together, so they never overlap.
- Small tiles: closer together. The music player's own tiles are not touched.

## v57

- Stripfilm view for videos: a two finger swipe up opens a strip of small tiles below a large tile that keeps playing, with the seek and volume bars between them; swipe up again (or one hard swipe) for all the small tiles; spring loaded scrolling in both views (tiles squeeze with the speed and slowly spring back)

## v56

- Add to playlist works from the tiled view: the playlist chooser (and its "Added to" message) is now drawn there, where it was open but invisible

## v55

- Open Media has one play button: Play for a file, Play folder for a folder (or for the folder you are in when nothing is chosen), Play selected for several files
- The Open folder button is gone: double-click a folder or press Enter to open it
- In a playlist the button reads Play playlist, and a chosen song shows Play with Play playlist beside it
- The play button is narrower, and the status text gets the room that Open folder used to take

## v54

- Playlists are kept in ~/.config/ffplay-custom/playlists and can be filled from the picker, queue or tile menus
- Add to playlist offers existing lists or a new one, and a click on a playlist in the tree plays it
- Playlists can be renamed and deleted from their right-click menu
- The picker tree shows Videos and Music, then Devices with System, then Playlists
- Video, music, system, external-drive and playlist icons mark the new tree rows
- Drop-down arrows are solid triangles with no arrow lines
- ExtDrive, Music, Movies, Videos and Pictures are no longer listed as devices

## v53

- Ctrl+click in the file picker keeps the file you clicked before, so click one file and Ctrl+click two more and all three play in that order
- The 11 old compiler warnings (unused functions and variables) are gone

## v52

- Open Media is one menu choice: the picker shows files and folders, with no separate Open File or Open Folder
- A folder has Open folder (go into it) and Play folder; a file has Play file, with a play triangle on the button
- Ctrl+click or Space ticks files and Ctrl+A ticks all; Play selected files plays them in the order they were ticked
- The folder tree no longer opens itself down to the current folder
- Sharp arrows in the file picker instead of chevrons; the sort order and direction survive a restart

## v51

- Thumbnails in the grid view: a picture from the video, the cover of a song, and for a folder a picture of something inside it (Ctrl+T turns them off)
- The tree opens itself down to the open folder
- Recent places: the folders something was played or added from
- Ctrl+L (or a click on the empty part of the path) types a path; Tab finishes a folder name
- A mounted drive has an eject mark in the tree: a click unmounts it

## v50

- Grid view: a button in the top row switches between the list and the grid (Ctrl+1 list, Ctrl+2 grid); it is remembered
- Drop downs: the left side is a folder tree, every folder opens with its arrow; drives that are not mounted are under Devices and a click mounts them
- Search by typing: In this folder, Below this folder, Above this folder, Elsewhere; the right click menu (Play now, Play next, Add to queue) works on every result
- Folder rows show how many items they hold, like Files
- Sort is one button in the top row (Name, Modified, Size); the choices are remembered

## v49

- One top row: Back, Forward, Up, the title, the path, Name / Modified / Size and a close button (Cancel is gone)
- Back and Forward history (Alt+Left, Alt+Right and the side buttons of a mouse)
- The main button follows the row: Open on a folder, Play on a file; Open Folder has Open and Play side by side
- Modified times read like Files: 3 minutes ago, Today at, Yesterday at, the weekday, 1 week ago, then the date
- The foot gives the item count of the folder, or the size of the chosen file

## v48

- Crossfade and Sleep timer in the queue menu are sliders now, like the ones in Preferences: the track and its fill, the value at the end, no cascade. The name nudges in from the left margin while the mouse is on the row, and the wheel moves the slider while the mouse is on it.
- The Sleep timer slider has the stops Off, End of track, 5, 10, 15, 30, 45, 60, 90 and 120 min.
- The file picker's right-click menu has "Play next" (and "Play folder next" for folders). What you pick goes right after the item that plays now, in the order you chose them.
- Scrolling the file picker with the wheel or the touchpad glides, like the list queue.

## v47

- The Preferences sliders have no knob: just the track and the fill, like the seek bar. The track is a little thicker under the mouse.
- Tiles follow the Roundness setting all the way: their soft shadows are rounded like them (they were plain rectangles with square corners showing), and the file icon uses the same corner radius.
- Crossfade and Sleep timer are only in the Queue menu (Sleep timer: Off, End of track, then the minutes).
- Preferences has no cascade: every choice is showing. The title of the row under the mouse nudges in from the left margin, and the choice under the mouse grows from its own centre and settles.
- A queue file that is gone (deleted after it was added) is skipped and the next item plays. The player only quits at the end of the queue if something really played, and a queue where every file is gone rests on the idle screen.
- Dragging a queue item to the top or bottom edge scrolls the list smoothly, by time.
- The placeholder in the tiled view's search box is brighter and a size larger.

## v46

- Preferences has sliders, in the seek bar's style (a lighter shade of the bar color) with the value at the end: Volume step (1 to 16), Hide bars after (0.5 to 30 s, finer at the short end), Crossfade (Off to 10 s, whole seconds), Sleep timer (Off to 120 min, it follows the timer that runs). Drag one, or rest the mouse on its row and use the wheel, a two finger swipe up or down (up = more, like the volume swipe) or the Up, Down, Left and Right keys.
- Glass tint: how strong the smoked veil under the glass is (panels, menus and the bar); 50% is as it was. Roundness: the corner radius of panels, menus, tiles, buttons and bars together; 100% is as it was, 0 makes everything square. Both are seen live in the Preferences panel while the slider moves, and are kept in settings.conf (glass_tint, roundness).

## v45

- The file picker sorts by Name, Date or Size (buttons on the path bar; a click on the active one turns the order round; folders stay first; ticked files stay ticked). Right click on a row opens a small menu instead of going up a folder: Play now / Add to queue for a file, Open folder / Play folder / Add folder to queue for a folder.
- The x of a queue item shows only on the row the mouse is on, and it is a smooth one.
- The arrows at the end of the menu rows and the separators in the picker's path are soft curves with no corners.
- Crisper text: letters are placed with sub-pixel accuracy, which tightens the spacing in titles. crisp_text = 0 in settings.conf brings back the old rendering.

## v44

- Our own file picker: Open File, Open Folder and Add to Queue open a picker in the player's glass style, drawn over the blurred player, so it cannot open behind the player and needs no zenity. Places on the left, a clickable path and an Up button on top, the folders and the music and videos in them with size and date. Type to filter; Up, Down, PageUp, PageDown, Home, End; Enter opens a folder or plays a file; Left or Backspace goes up; Esc clears the filter, then closes; Tab shows all files; Ctrl+H shows hidden ones; the wheel scrolls. Add to Queue: Space or a click ticks a file, Ctrl+A ticks all, Enter adds what is ticked, "Add this folder" adds the open one. It starts where it was last. picker = 0 in settings.conf brings the system dialog back.
- The seek code nothing used any more is gone: the held-key steps and ui_scrub_draw (the warning in the build).

## v43

- Rearranging in the tiled view: while a tile is held and dragged, the view scrolls when the mouse is near the left or right edge (along the rows) or the top or bottom (between the rows), faster the nearer the edge, so a tile can be dropped beyond the ones in sight.
- The tiles that are not in focus are lighter: less fading with the distance from the focus and from the row in focus, and less dimming, so their pictures and titles can be read.
- Leaving the tiled view over a video: the title (with its dot and glow) of the playing tile fades with the video growing back instead of staying on the picture, and the growing back ends sooner.

## v42

- The file and folder dialogs (Open File, Open Folder, Add to Queue) stay above the player. They are the system's zenity dialogs; on X11 the player now makes the dialog a child of its window and asks the window manager to bring it to the front, so it can no longer open behind an always-on-top miniplayer or a full screen window. On Wayland nothing changes.

## v41

- Fine seek steps where they are cheap: in a file whose key frames are close together (9 gaps in 10 of 3 seconds or less, and not heavy to decode) the Left and Right keys step 1 second and land exactly on their time; every other file keeps v40's step and ffplay's own seek. Sound-only files step 1 second. exact_seek = 0 in settings.conf turns the exact landing off.
- A small miniplayer (under 700 x 420) opens no menus: the right-click menu, queue, Preferences, Media Info, the tiled view and the menus of tiles and queue items wait until it is made larger, and the ones that are open close when it gets small (UI_FIT_W / UI_FIT_H).
- The miniplayer can be dragged by pressing on the picture and moving; it keeps its new place. A press without moving is still a tap, and a double tap still goes to full screen.

## v40

- The player always starts in the conventional full screen (the window that fills the screen under the panel, with our title bar), never in the borderless full screen. The idle screen too. A double tap in the picture goes to complete full screen and back, as before.
- Preferences, "Start fullscreen": On = that conventional full screen, Off = a normal window of at most 70% of the screen (also the size it goes back to when taken out of the conventional full screen).
- The seek step of the Left and Right keys (and the wheel on the seek bar) is the smallest one that moves smoothly for each file: about the usual gap between key frames, between 2 and 10 seconds; sound-only files 2 seconds; files without a key frame index keep ffplay's 10 seconds. -seek_interval still overrides it.

## v39

- Seeking is ffplay's own again: the Left and Right keys jump 10 s (or -seek_interval), the seek lands on the key frame, and there is no quiet gap, no preview picture and no held-key stepping. The wheel on the seek bar uses the same step. The "Seek step" preference and seek_seconds are gone (an old line is ignored). The live frames when the mouse is on the seek bar stay.
- Tiled view: a video tile plays at its own frame rate while the mouse rests on it (only that tile is decoded), the tile under the mouse brightens like the one that plays, music tiles sit closer together, and the rows that are not in focus start at the far left.
- Titles: (Official Music Video), [1080P HD], (Audio), (Lyrics), "SMS ..." promos and the like are left out in the tiles, the search, the queue panel and the title bar.
- Right-click on a tile: Play, Play next, Add to queue, Remove from queue.
- A two finger swipe down closes the tiled view (animated); up opens it. Up and down inside the view no longer move tiles (the arrow keys do).
- A view opened by a pause scrolls, swipes and has the tile menu, and the previews play there too.

## v38

- New preference, Scroll action, with Seek, Volume and Navigation. It decides what the mouse wheel and a two finger swipe up or down do. Navigation: a swipe up opens the tiled queue view; inside it, up and down move between rows or sections and sideways moves along them. On the volume bar the scroll always changes the volume and on the seek bar it always seeks. Saved as scroll_action in settings.conf (the old mouse_wheel line is ignored).
- The swipe up now opens the tiled view: v37 guessed touchpad or wheel from fractional scroll values, which this session does not send.
- Searching: In this queue, In Music and In Videos each move on their own, the one the mouse is resting on.
- Bigger tiles in the rows and in the search sections.

## v37

- The miniplayer remembers where you left it (position and width), also between runs (~/.config/ffplay-custom/miniplayer.conf). A spot that is off every screen falls back to the bottom right corner.
- Full screen from the miniplayer: the window grows out of the miniplayer in one eased motion instead of jumping, and the miniplayer's always on top and show on all workspaces are switched off. Esc from that full screen still goes back to the window the miniplayer was entered from.
- Seeking: the blur came from small preview pictures stretched over the window. They are 320 x 180 now, they are only used when the jump is bigger than the gap between two previews, and the seek bar tooltip keeps its old size.
- New tiled queue view with flat tiles: two rows (three in a tall window), the lower row continues the upper one and swiping any row moves them all. Opened with a two finger swipe up, Tab or L. The entry animation is kept.
- Search in the tiled view: just type. The closest match springs into focus, the others follow to its right, and the letters that match are drawn in the seek bar color. Sections: In this queue, In Music, In Videos (set music_folder and video_folder in settings.conf, or the system folders are used). Letter shortcuts are off while the view is open. Esc clears the search, Esc again closes the view.
- Tiles can be held and dragged to a new place in the queue; in the queue panel a row can be dragged by its name, not only by the dots.
- Many tile titles no longer overflow the text cache.

## v36

- The seek and volume bar is the old flat strip again: a short dark frosted bar, edge to edge and flush with the bottom of the window.
- Preferences: the choice under the mouse rises a little and gets brighter (no pill any more).
- Queue panel: the Crossfade and Sleep timer rows nudge their names and their choices rise under the mouse, like the preference rows.
- Video queue tiles were convex like the outside of a cylinder (replaced in v37 by flat tiles).
- Line icons in the right-click menu, Open, the queue item menu, the Crossfade and Sleep timer rows and every preference row.

## v35

- The miniplayer returns to exactly the state it was entered from, including a window that filled the screen and the always-on-top setting.
- Esc in complete full screen goes to the conventional window that fills the screen; Esc in the miniplayer leaves it.
- F or a double tap in the miniplayer goes to complete full screen.
- The soft return from out of sight has a switch (UI_WBLUR_RETURN), the smoked glass veil is a little stronger, and the log file starts each run with the session type, video driver, renderer and SDL version.

## v34

- The picture follows the real window size: after a size change that the player missed, the picture no longer stays small in a corner.
- Picture in picture: a title bar button makes the window a small miniplayer on top, in the video's shape at the bottom right; it can be resized and moved, the queue keeps its size, and the button again gives the window back.
- The waveform shows the played part in the bar color, the rest dim, with the time played and the time left beside it.
- Generic liquid glass for the menus, preferences and panels: the blurred picture behind a smoked veil, no rim, white text.

## v33

- Background stutter: the player never waits for the screen (vsync is always off) and draws at most about 60 pictures a second, so a window the window manager does not show can no longer hold it back. The screen-sleep switch changes only after 1.5 s. The blur while another window has the focus is off. The lines that start with "ffplay-custom:" are also written to ~/.cache/ffplay-custom/log.txt.
- Liquid glass without a lens: no bent edge, no highlight, no bright rim, an even haze, a lighter blur and a sharper edge.
- Preferences: the name nudges and the choices slide in one after another, with a soft pill under the one the mouse is on.
- The queue view's waveform is one smooth shape, there at once; the track that plays is read before the view opens.
- Tiles that are alive: they glide in, rise under the mouse, and the playing song breathes.
- Seeking: the nearest preview is shown full size while a seek key is held or the bar is dragged, until the real picture arrives.
- The stock keys 0, 9, *, /, s, a, v, c, t, w, < and > are off.

## v32

- Key O (always on top) is gone.
- The picture softens a little while another window has the focus and sharpens when the mouse or focus comes back; after a window was out of sight it returns soft and clears, so the redraw is not seen.
- Liquid glass: lens-bent edges, highlight and bright rim on the bars pill, menus and panels.
- The seek and volume row sits in the middle of its dark glass pill.
- Smoother held-key and drag seeking.
- A double tap in the picture goes to complete full screen, then to the window filling the screen under the panel (corners can be dragged from there), then back.
- In Preferences the name and the choices of the hovered row form one centred row with equal gaps, and glide in and out.

## v31

- Background stutter: when the window manager holds a frame back (another workspace, the Multitasking view), the player stops drawing and tests once in 8 s whether the window is back; the pictures and sound go on in sync meanwhile.
- No seek previews are made while the window is out of sight.
- The slow-moment log only names steps over 150 ms.

## v30

- A "Back to playing" hint shows when the queue view is away from the playing item.
- Hover previews carry on from tile to tile without a wait.
- The Remember window setting is gone: the window position and size are no longer saved between runs (a resized window still keeps its size through the queue).
- The title bar buttons moved in, so the window corners are easy to grab.
- Smoother rounded corners on video tiles, and the neighbouring video tiles are rounded too.
- The Preferences panel, the menu and the queue view fit small windows.
- Slow moments in the player loop are named in the terminal (to track down stutter); the seek previews start later and take less CPU.

## v29

- The queue view no longer snaps back to the playing item after a few seconds; swipe and preview as many tiles as you like.
- A tap outside the tiles glides the row back to the playing item.

## v28

- The sound goes quiet while seeking, so there is no scratching.
- Page Up and Page Down are off; only the window corners resize.
- A tap on the playing tile fills the window instead of the screen; the size you gave the window is kept for every item, and full screen can no longer change it.
- Preferences, Crossfade and Sleep timer: the name stays and the choices squeeze in beside it.
- Previews: a video tile under the mouse plays at its own speed.
- Neighbour video tiles are nearly as big as the middle one and lean toward it.

## v27

- Playing again from the tiled view closes it sooner, and the video grows back a little quicker.
- The screen-sleep check repeats every 2 s and the terminal says when the screen may sleep.

## v26

- Previews on the seek bar: a picture of the video at the time under the mouse or the dragging, made in the background from key frames.
- Remember window: the window's size and place are saved when the player closes; once you resize or tile the window the next items keep its size (new Preferences row).
- Always on top with the O key (or a right click on the title bar when the window manager has no menu), with a dot in the title bar.
- Song tiles are smaller than video tiles in the queue view while a video plays.

## v25

- Preferences: the mouse on a setting shows all its choices in that row, click one to pick it; the rows glide between value and choices, and the sleep timer row glides too.
- Seeking in small steps: the bar follows every step at once and seeks are sent as fast as pictures arrive.
- The video crossfade shows in the queue view tiles too.
- Smooth slanted edges for the tiles; bigger video tiles; a tap on the playing tile grows the video first, then goes full screen.

## v24

- Background playback no longer stutters: a window the window manager holds back stops waiting for the screen, and the packet queue is bigger so audio keeps flowing.
- The window is shown once, so new items and the idle screen no longer raise it or re-center it; a tiled or maximized window keeps its size.
- Window title is `ffplay-custom - name`; right click on the title bar opens the window manager's menu (X11).
- Queue view: tapping the playing video's tile opens it full screen; pausing a queued video opens the view; the last picture stays when the queue ends and the player does not quit.
- Bigger video tiles, a dark glass strip behind the seek and volume bars, a shorter title bar.
- Video crossfade, no flash of the last picture on close, seek steps of 0.3 and 0.5 s with exact landing.

## v23

- Translucent top title bar in windowed mode (hides with the seek bar), with close on the left, fullscreen on the right, centered title, and native window-manager dragging/tiling via `SDL_SetWindowHitTest`.
- Reworked `Esc` key behaviour: closes open menus/panels or exits fullscreen instead of quitting the player.
- Moved the currently playing indicator dot to sit right before the track/video title in both card and large-title views.
- Installer creates an application entry and Desktop shortcut on first install.

## Repository (after v22)

- `assets/logo.png`: the ffplay-custom logo, so a fresh setup does not end up with the plain badge.
- `scripts/install.sh` installs the player, the media-controls helper, the app-menu launcher and the logo.

## v22

- Key `l`: the playing video keeps playing live in its own tile, with an animated change from and to the full-screen video.
- Videos keep their own shape in the queue view for playlists with both audio and video, and the view stays when a video follows a song.
- A paused player keeps responding: the bar shows when the mouse moves and hides after the hide delay.
- The frosted glass (menus, queue panel, media info, Open, preferences) is light, with dark text.

## v21

- The sleep timer's "end of track" pauses just before the end of the item instead of going to the idle screen.
- Key `l` shows the videos of the queue as tiles in their own shape, with a dot on the video that plays and no disc.
- The waveform bars sit in the middle of the space between the queue view and the seek bar and grow up and down from the middle.

## Repository (after v20)

- `scripts/build.sh` links SDL2_ttf (it was missing from the link line) and builds in `~/ffplay-custom-build`, so it cannot overwrite a working tree in `~/build`.
- `REQUIREMENTS.md` and `scripts/install-deps.sh` list and install everything the player needs.
- README tidied: Requirements moved up, and the build steps no longer repeat the python3-gi install.

## v20

- A "modified by" notice under the license header of `ffplay.c`.

## v19

- The waveform bars are dimmer again (white, alpha 90) and stretch across the whole window, above the volume bar too.

## v18

- The waveform bars are one color, with no "played" part in the bar color.
- The disc label is a round, cropped piece of the cover again.

## v17

- The waveform bars are always shown, even when the seek bar hides.
- The waveform bars no longer get flat tops (soft loudness curve, more room to grow).

## v16

- No black dot in the middle of the disc.
- No black shadows under menus, panels, floating text, the volume number or the covers. One switch,
  `ui_shadows_on` in `ffplay.c`, brings them back.

## v15

- Each side cover turns by its own amount, and its width and title follow its angle.
- Shadows follow the cover's own shape. The waveform bars move with the music again.

## v14

- Titles under side covers tilt with their covers. Turned covers are slightly narrower.
- The disc turns slowly. The bars above the seek line show the shape of the whole track.

## v13

- The disc label is large and shows the cover. Side covers tilt. The file icon is a picture, so it tilts too.

## v12

- Rounded equaliser bars. The disc takes its color from the cover and has a solid look with a cover label.

## v11

- More solid frosted file icon. Covers overlap again but are cut where a nearer cover is in front.

## v10

- Rounded covers, frosted file icon, arrowhead bars on the buttons, quieter drag marker.
- Faster scrolling at the window edge while dragging. The queue menu list glides when it scrolls.

## v9

- Square pictures with frosted bars for video thumbnails. Covers with small titles.
- Click, drag and drop in the cover flow.

## v8

- The cover-flow queue. Buttons on the bar row, sideways swipes, repeat handling.

## v7

- A bubble party backdrop for audio without a cover.

## v6

- The queue panel rows fade in one after another.

## v5

- Opening a file while something plays adds it to the queue. Glass menus tinted with the bar color.

## v4

- Cleaner menus without highlight boxes, a sectioned chapter bar, a cover backdrop and desktop media controls (MPRIS).

## Earlier

- The first versions, before the patch queue numbering reached v4.
