#!/usr/bin/env python3
"""simfilm: videos from simulation runs, several runs side by side, kept in step through
one named quantity (time, strain, ...).

It reads the film/ folders that the kits write (frames.csv plus PNG frames, a field.npy
or a profile.npy, optional curves.csv), takes a storyboard (JSON) and renders an MP4, GIF or
WebM with matplotlib and ffmpeg. Every render, preview and export is a run folder in
~/simfilm/runs/ (env SIMFILM_RUNS), handled by simrun.

Standard library only, Python 3.9+. The worker runs under the engine python
`film-python` (numpy, matplotlib, Pillow): the python in SIMFILM_PYTHON, else the tool-owned
venv that `setup-venv` creates.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve()
SCRIPT_DIR = SCRIPT_PATH.parent
PACKAGE = "simfilm"
KIT_VERSION = "0.3.0"
SKILL_NAME = "simfilm-kit"
SKILL_DIR = Path.home() / ".claude" / "skills" / SKILL_NAME
SKILL_FILE = SKILL_DIR / "SKILL.md"
ENGINE_REQUIREMENTS = SCRIPT_DIR / "requirements-engine.txt"

METADATA = {
    "name": "simfilm-kit",
    "capability": "animate",
    "domain": "simulation",
    "desktop_file": "simfilm-kit.desktop",
    "icon": "video-x-generic",
    "desc": "Videos from simulation runs: several runs side by side, images and curves kept in step "
            "through one named quantity (time, strain); storyboard JSON, contact sheets, MP4, GIF or WebM via ffmpeg, "
            "export for manim-kit's sim template.",
    "terminal": True,
    "args": [],
    "tags": ["CLI"],
    "alias": "simfilm-kit",
    "skill_name": SKILL_NAME,
    # The names before 2026-12-20: the install retires the old alias and skill.
    "replaces": ["simfilm"],
}

CMD = "simfilm-kit"

SKILL_MD_CONTENT = f'''---
name: {SKILL_NAME}
description: Make videos from simulation runs — several runs side by side (atom images, fields, concentration profiles, diffraction images) with their curves, kept in step by time or strain; write a storyboard (JSON) from runs of meso-kit, lammps-kit or em-kit, render it as an MP4/GIF/WebM (draft 480p or final 1080p; wide, square, portrait), choose a look (dark mode, light, high contrast, colour-blind safe) or your own colours, font and logo, look at a contact sheet of the film, inspect a film/ folder, export a field run for manim-kit's sim template, or import a measured slow-motion video. Use when the user asks "make a video of these runs", "put the two diffusion runs side by side", "film of the tensile test with the stress-strain curve", "render the storyboard", "show me a contact sheet of the film", "export this run for manim", "what is in this film folder", "put my 240 fps slow-motion clip next to the simulation", "make the video dark", "use our logo", "animated GIF", "Instagram", "Reel"; German "mach ein Video aus den Läufen", "Film aus dem Drehbuch", "die beiden Läufe nebeneinander", "Zugversuch als Video mit Spannungs-Dehnungs-Kurve", "Kontaktbogen vom Film", "Drehbuch rendern", "Zeitlupenvideo neben die Simulation", "dunkles Design", "Farben ändern", "andere Schriftart", "als GIF", "Hochformat", "quadratisch". NOT for running the simulations themselves (meso-kit, lammps-kit, em-kit, atoms-kit), NOT for Manim scenes (manim-kit), NOT for generated or AI video (video-gen, storyreel), NOT for audio or narration.
---

# simfilm-kit: videos from simulation runs

Commands are shown as the `simfilm-kit` alias (`python3 main.py` in the kit folder where the alias
is not loaded). The engine python for render and preview is the python in `SIMFILM_PYTHON`, else
the venv at `~/.local/share/simfilm/venv`; when `doctor` finds neither, run `simfilm-kit setup-venv`
once. Render, preview, export-manim and demo each write a run folder in
`~/simfilm/runs/` (env `SIMFILM_RUNS`); `import-video` writes the run folder named by `-o`;
`new` and `info` only read.

## Commands

```bash
{CMD} doctor                                    # ffmpeg with libx264, ffprobe, which engine python was found, free disk
{CMD} demo                                      # three synthetic sources: diffusion, coarsening, tensile
{CMD} info simfilm:last/tensile                 # kind, frames, columns with ranges, size
{CMD} new simfilm:last/diffusion simfilm:last/coarsening simfilm:last/tensile -o demo-board.json --sync t --mixed-units --title "simfilm demo"   # demo runs use s, no unit, ps
{CMD} preview demo-board.json -o demo-sheet.png --n 12   # contact sheet: 12 equally spaced moments
{CMD} render demo-board.json --draft -o demo-draft.mp4   # short side 480 (854 x 480), 15 fps
{CMD} render demo-board.json -o demo.mp4                 # 1920 x 1080, 30 fps, libx264 -crf 18
{CMD} render demo-board.json -o demo.gif                 # renders, then also writes the GIF (720 px box, 12 fps)
{CMD} render simfilm:last -o demo.webm                   # a finished render: no new rendering, only the WebM
{CMD} new simfilm:last/tensile --size portrait -o phone.json --sync t   # 1080 x 1920; also square, 4:5, WIDTHxHEIGHT
{CMD} new demo-board.json --size 4:5 -o demo-4x5.json   # the same storyboard on another size, new panel places; its five panels do not fit into square
{CMD} export-manim simfilm:last/coarsening -o manim-data  # manim-data/coarsening.npz for manim-kit's sim template
{CMD} runs                                      # run folders; also status, wait, cancel, resume, collect
```

`SRC` is `KIT:RUN` (`meso-kit:diffusion-3`, `lammps-kit:tensile-Cu-1`, `simfilm:last`), a run
folder, or a film folder. `KIT:RUN/SUB` picks a sub folder of a run, as for the three demo
sources; `KIT:last/SUB` is the newest finished run that has that sub folder. In a run
folder simfilm takes the `film_dir` output of its result.json, else `film/`, else the only
film folder below it. Sources are read in place and recorded as
parents with the sha256 of their frames.csv; a render refuses a source that changed.

`render` takes `--draft`, `-o OUT`, `--np N` (parallel workers, default up to 4),
`--name`, `--detach` (then `{CMD} wait RUN && {CMD} collect RUN`) and `--json`. The MP4 is
always `film.mp4` in the render's run folder. `-o` ends in `.mp4` (any case), `.gif` or `.webm`,
or names an existing folder (an MP4 named after the run), else render exits 2 before it
starts. `.mp4` writes a copy of `film.mp4`. `.gif` and `.webm` are made from it after the
render and also stay in the run folder (`film.gif`, `film.webm`). A GIF fits a box of 720 x
720 pixels (never enlarged, a portrait film becomes 406 x 720), 12 fps, 128 colours, no dither,
endless loop. A WebM is VP9 at full size and frame rate; it was only 7 to 13 % smaller than
the MP4 in three test films, and it needs `libvpx-vp9` in ffmpeg (`doctor` says whether it is
there; without it a `.webm`
exits 2). The GIF check `gif_bytes` warns above 10 MB: render a shorter film or use the MP4. If
only the conversion fails, the MP4 stays and the check `export` fails.
A finished render needs no new rendering for another format: `{CMD} render RUN -o film.gif`
(`RUN` is a run name such as `render-3`, `simfilm:last` for the newest render, or a run folder) converts its `film.mp4`,
starts no run and leaves the run folder as it is. It exits 2 without `-o`, with a folder or
`.mp4` as `-o`, with `--draft`, `--theme`, `--detach`, `--np`, `--name` or `--host`, and for a run that
is not a finished render. An
argument that is not a run is read as a storyboard path, so a typo says "no such storyboard".
`preview -o` must end in `.png` (or name an existing folder) and `new -o` in `.json`, with the
same exit code. A cancelled render continues from its finished 5-second chunks: `{CMD} resume RUN`.

Sizes: `new --size` (and `"size"` in the storyboard) takes `wide` or `16:9` (1920 x 1080, the
default), `square` or `1:1` (1080 x 1080), `4:5` (1080 x 1350), `portrait` or `9:16` (1080 x 1920) or
`WIDTHxHEIGHT` (even numbers, 64 to 7680); `new` writes the pixels. The figure is 10.8 in on its
short side, so text keeps its size relative to it, and `--draft` makes the short side 480 (854 x
480, 480 x 480, 480 x 600, 480 x 854). A film below a width to height ratio of 1.25 (square, 4:5,
portrait) has a header of two lines (title, then the readout under it), 1.25 in of room at the
bottom, and `new` stacks its panels: images on top, curves and profiles below, the colour bar under
a field where that makes it larger. A size where an image would be under 2 in makes `new` stop with
exit 2 ("too many panels for this size"). Changing `size` of a finished wide storyboard keeps the
old panel places and gives the warning `layout_shape`. `{CMD} new board.json --size portrait -o
board-portrait.json` copies the storyboard: only `size` and each panel's `rect` change, every other
field stays word for word. It needs `--size`, takes no further sources (exit 2), and an `-o` that
names the input needs `--force`. A storyboard with paths relative to its folder (`./src`,
`logo.png`) can only be copied into the same folder (exit 2). An old storyboard with a portrait size set by hand looks different
now, because the scale comes from the short side.

`preview` draws its tiles from the storyboard and the sources with the same code that
`render` uses, at the tile size; it does not read an MP4. A storyboard change shows in the
next preview without a render.

`preview` and `render` print a warning, and list it in result.json as a check with status
`warn`, when: an image panel shows fewer than 5 different source frames per second of film
in some segment (`frames_per_s_ID`: film the source more densely or give that stretch a
smaller share; when frames.csv has a column `step` that advances by one, the warning says
the source has already one frame per step, so the slow stepping is intended; for a
blended field it says that the images in between are blends); two field panels with the
same `unit_xy` are drawn at different pixels per unit, e.g. a 256 and a 512 box at one
size (`scale_A_B`); a panel's drawing fills less than 60 % of its rect (`fill_ID`); the
title does not fit beside the readout (in a stacked film: into the width) even at 20 pt (`title_cut`; a long title first
shrinks from 27 pt); caption N (index in `captions`, from 0) is cut (`caption_cut_N`); the
footer is cut (`footer_cut`); a character is not in the font DejaVu Sans and shows as an
empty box (`glyph_missing`, names the character); a guide lies wholly outside the axis
limits and is not drawn (`guide_hidden_ID_I`); the legend covers the end marker of a curve
or a guide label (`legend_covers_ID`; set `legend_loc`); a caption covers an axis label
(`caption_covers_N_ID`; move the panels up); the text of a note leaves its rect
(`text_outside_ID`; use a shorter note, a smaller text or a larger rect). The look adds six more,
see Look.

Captions and the footer are measured before drawing. In a 16:9 film (any size) a caption
line at 22 pt holds about 116 characters of German text. A longer caption is wrapped to
two lines at a space (about 235 characters); a longer one shrinks to 16 pt (about 320
characters); beyond that it is cut with "…". A line break written in the caption text is
kept. A two-line caption reaches 1.2 in (11 % of the height) above the bottom edge, so it
covers the lowest 0.35 in of panels that end at 92 %. The footer is one line: about 180
characters at 15 pt, then it shrinks to 11 pt (about 240 characters), then it is cut.
These counts hold for DejaVu Sans at `text_scale` 1; another font or scale changes them.

## Look (themes)

A theme sets colours, text size, line width, an own font file and a logo. Built in: `light`
(white, the look before 0.2.0 with new curve colours that colour-blind viewers can tell apart),
`dark` (dark background, for screens and slides) and `contrast` (black on white, larger text and
thicker lines, for a projector or print). `new` writes `"theme": "dark"`. A storyboard without
`theme` is light with the layout of before; its curve colours are new (the old ones come back with
`series_colors`, see below) and a `best` legend may move off an end marker or a guide label.
`--theme light` makes a white film for papers and white slides. `render`, `preview` and `new` take
`--theme`: a name, a theme file, or several joined by commas, later ones on top
(`--theme dark,lab-logo.json` is dark with the logo of the file).

```bash
{CMD} themes                                     # the built-in themes and your own files; `themes dark` shows every colour with its contrast
{CMD} preview demo-board.json --theme light --theme dark --theme contrast -o demo-looks.png   # one block of tiles per look
{CMD} preview demo-board.json --at 100 --theme light -o slide.png   # one bare frame at the value 100 of the sync quantity, for a slide
{CMD} render demo-board.json --draft --theme light -o demo-light.mp4   # the same film in white
```

In the storyboard: `"theme": "dark"`, `"theme": "lab.json"` or a list
`["dark", "lab-logo.json", {{"text_scale": 1.1}}]`. A theme file is JSON with the optional keys
`colors` (15 named colours, `#rrggbb`), `series_colors` (1 to 12 curve colours), `text_scale`
(0.75 to 1.2), `line_scale` (0.6 to 2), `font` and `logo`:

```json
{{"colors": {{"background": "#fbf3e4", "plot": "#fbf3e4"}}, "series_colors": ["#b3401e", "#1d5c63"],
 "font": {{"regular": "fonts/LabSerif.ttf", "bold": "fonts/LabSerif-Bold.ttf"}},
 "logo": {{"file": "lab-logo.png", "place": "top right", "plate": null}}}}
```

- Own themes: `NAME.json` in `~/.config/simfilm/themes/` (env `SIMFILM_THEMES`) is found by name.
  A value with `/` or ending in `.json` is a path (relative to the storyboard).
- A built-in theme sets colours and scales, never font or logo, so a logo file works before or after
  `dark`. `colors` merges key by key, every other key replaces. `null` clears `font` or `logo`.
- A curve takes its colour as a position in the theme's list (`"color": 2`, follows the theme) or a
  fixed `"#d55e00"`; `"width"` (pt) and `"style"` (solid, dashed, dotted, dashdot, shortdash,
  longdashdot) also work per curve and per series. `new` gives each run one colour in all its panels.
- Font: a `.ttf` or `.otf` file, not a family name. Logo: PNG or JPEG, `top right` or
  `bottom right`, optional `plate` colour behind it. No font or logo ships with the kit.
- Warnings (status `warn`, exit code unchanged): a text colour with a contrast below 4.5
  (`theme_contrast_KEY`), a curve drawn with a contrast below 3 against the plot
  (`theme_series_contrast_ID_N`), a reference line with a contrast below 3
  (`theme_reference_contrast_ID`), a logo that melts into its ground (`logo_contrast`), white
  pictures in a dark film (`frames_white_ID`; add `--theme light`), dark pictures in a light film
  (`frames_dark_ID`: they show as a dark box; add `--theme dark`, or draw them white with
  `--background white` in the kit that made them). It reads `background` in the film's meta.json,
  else the edge of the first picture.
- The old six curve colours come back with `"theme": {{"series_colors": ["#1f6fd1", "#d1495b",
  "#2a9d5c", "#e08e0b", "#7b4fc4", "#00838f"]}}`. Details and all values: `docs/themes.md`.

## Storyboard (version 1)

`new` writes one panel per source and one curve panel per y column of the sources that
have a curves.csv (sources with the same y column share the panel, the first source's
title is `curve.label`). y is meta.json `curve_default` when present, else the first
curves.csv column that is not `t`, not a sync column (a frames.csv column that never
decreases), not a step or frame counter and not a temperature (`temp*`). Image rects are
fitted to the image's aspect: one row with the curves when that leaves each curve at least
30 % of the width, else images above, curves below. `new` writes `"lang": "de"` (`--lang
en` for English) and `"interpolate": false` for a field whose meta.json has
`field_values`. A profile panel gets `profile.ylim` from meta.json `vmin`/`vmax` when both
are there, so an unstable run does not stretch the axis, and `"legend_loc": "outside"` when
profile.npy has values outside that range. When the sync column is
`log10_<c>` (meso-kit phasefield: `log10_t`) and `<c>` is a column of curves.csv, the
curve panel draws y against `<c>` (`x: "t"`) on a log x axis, and on a log y axis when
all y values are above 0, so slope guides can be added. Sources whose sync quantity has different units are refused;
`--mixed-units` allows them and the readout then shows no unit. Edit the JSON afterwards;
`render` and `preview` refuse a wrong storyboard and name the field.

```json
{{"version": 1, "lang": "de", "theme": "dark", "readout": "snapshot", "size": [1920, 1080], "fps": 30, "duration_s": 20, "title": "Explizit gegen implizit",
 "sync": {{"quantity": "t", "from": null, "to": null, "segments": [{{"until": 0.05, "share": 0.4}}]}},
 "panels": [
  {{"id": "a", "kind": "profile", "source": "meso-kit:diffusion-3", "rect": [0.01, 0.085, 0.48, 0.835],
   "sync_column": "t", "label": "explizit, r = 0,6",
   "profile": {{"xlim": [0, 200], "ylim": [0, 1], "reference": true, "xlabel": "x in µm", "ylabel": "c",
               "legend": ["Rechnung", "erf-Lösung"], "legend_loc": "best"}}}},
  {{"id": "b", "kind": "field", "source": "meso-kit:phasefield-2", "rect": [0.51, 0.085, 0.48, 0.5],
   "field": {{"cmap": "RdBu_r", "vmin": -1, "vmax": 1, "interpolate": true, "label": "c"}}}},
  {{"id": "c", "kind": "curve", "source": "meso-kit:phasefield-2", "rect": [0.51, 0.6, 0.48, 0.32],
   "label": "Längenskala",
   "curve": {{"x": "t", "y": "L_film", "label": "Cahn-Hilliard", "logx": true, "logy": true, "ghost": true,
             "xlabel": "t", "ylabel": "L", "legend_loc": "best", "marker": "snapshot",
             "guides": [{{"slope": 0.3333, "label": "1/3", "series": 0, "x_range": [500, 10000]}},
                        {{"slope": 0.5, "label": "1/2", "series": 1, "at": [100, 20]}}],
             "series": [{{"source": "meso-kit:phasefield-3", "y": "L_film", "label": "Allen-Cahn"}}]}}}},
  {{"id": "d", "kind": "text", "rect": [0.0, 0.93, 0.3, 0.07], "text": {{"body": "..."}}}}],
 "captions": [{{"from": 0.0, "to": 0.05, "text": "elastisch"}}], "footer": "...", "end_note": "Ende des Laufs"}}
```

- The film maps video time onto the sync quantity τ from `from` to `to` (default: from the
  earliest to the latest value of all sources). `segments` stretch parts of the range:
  each segment runs from the previous `until` to its own and takes its own `share` of the
  duration; the rest of the range takes the rest. Captions use τ, not seconds.
- A frame whose cell in the sync column is empty (meso-kit writes no `log10_t` for t = 0)
  is not part of the film: it starts at the first frame with a value. `new` prints a
  `note:` line and `info` a `left out:` line when frames are left out for this reason.
- A panel shows the last frame whose sync column is <= τ; a `field` panel with
  `interpolate` blends the two neighbouring snapshots linearly. A field whose meta.json has
  `field_values` (Ising spins) is never blended, and its colour bar is made of separate
  patches, one per value, each with its tick. A source that ends earlier holds its last
  frame and shows `end_note`
  (default "Ende des Laufs" for `lang` de, "end of run" for en).
- `lang`: `de` gives a decimal comma in the readout, on the axes and on colour bars; a
  storyboard without `lang` is English.
- `readout`: "snapshot" shows the sync value of the snapshot on screen (of the first image
  panel), "tau" shows τ. Default: "snapshot" when all image panels have the same frame
  times and none blends (a field with `interpolate` true and no `field_values`), else
  "tau". For a sync column `log10_<c>` the readout shows `<c>` with the unit of `<c>`:
  10^τ, or the snapshot's own `<c>` from frames.csv, with three significant digits.
- The readout keeps one number format for the whole film: whole numbers when the column
  counts things (unit Sweeps, MCS, steps, ...; or meta.json `columns.Q.format` "int" or a
  spec such as ".2f"), else a fixed number of decimals (for "snapshot": enough to tell
  neighbouring snapshots apart).
- A profile panel shows the whole bar unless `profile.xlim` sets the x range.
  `profile.legend_loc` takes the same values and default as `curve.legend_loc`; "best"
  is chosen once from all profiles of the film. An unstable source needs a fixed
  `profile.ylim` and the legend outside (`"legend_loc": "outside"`), because its
  oscillations later cover every place inside the axes.
- A curve panel reads its columns from curves.csv. A sync column that only frames.csv has
  (`log10_t`, `strain`) is interpolated from frames.csv over their shared column `t`; else
  frames.csv alone. It draws the whole curve grey and the part up to τ in colour, with a
  marker. Panel `label` is the title; `curve.label` names the first series in the legend,
  `series[i].label` the others. Each series has its own colour and line style (solid,
  dashed, dotted, ...). Before the first point that can be drawn (on a log axis: the first
  x > 0) a series' line and marker are hidden. Log axes have ticks at whole decades
  (every n-th decade when there are many; 10^0 when 1 is in range).
- `curve.marker`: "snapshot" (default) puts the marker at the sync value of the snapshot
  the image panel of the same source shows, so marker and image agree; "tau" puts it at τ.
- `curve.legend_loc`: a matplotlib position ("upper left", "lower right", ...),
  "outside" (right of the axes, inside the panel) or "best" (default; chosen once from the
  complete curves, the end markers and the guide labels). The legend appears when the panel
  has more than one series.
- `guides` need log-log axes. A guide is drawn thinner than a series (1.2 against 2.6),
  in a darker shade of the colour of the series it is anchored to (`series`, index,
  default 0), with sparse dashes that no series uses (gaps of 9.6 pt; a series has at most
  7.8 pt); guide i has its own pattern. Its label, in the guide's colour, sits at its right end,
  above or below, on the side that covers the fewest curves.
  Without `at` the line passes through 0.55 × the series' value at the middle of its log-x
  range; `at: [x, y]` sets that point. Without `x_range` it spans the series' log-x range
  from 20 % to 90 %; `x_range: [x0, x1]` sets it (for example the fit window). Only the part
  inside the axis limits is drawn.
- Axis and colour ranges come from the data plus 5 % unless set, fixed for the whole film.
- `rect` is [x, y, width, height] as fractions of the frame, origin top left. Panels must
  not overlap. Leave the top 8 % for the title and the bottom 8 % for captions. Panels whose
  rects start at the same height get plot areas of the same height. A field panel puts its
  colour bar below the image when that leaves a larger image.

## film/ folder (what the kits write)

`meta.json` (kind `frames`, `field` or `profile`, `unit_t`, `sync_default`, `columns` with
`label`, `unit` and optional `format`, `field_label`, `cmap`, `vmin`, `vmax`, `extent`,
`unit_xy`, `x_label`, `y_label`, optional `note`, `curve_default`, `field_values`),
`frames.csv` (`frame,t[,more sync columns][,file]`), and the data: `frame_00000.png ...`;
`field.npy` float32 (K, H, W) with optional `mask.npy` (True is drawn grey); row 0 is y0
and is drawn at the bottom; or
`profile.npy` (K, nx), `x.npy`, optional `reference.npy`. Optional `curves.csv`: first column
t, the unit in each column name (`sigma_xx_GPa`). An empty cell is a value that was not
computed (NaN) and is not drawn. `info` prints `note`, `curve_default` and `field_values`.

## Measured videos (import-video)

A measured video (a phone slow-motion clip, a high-speed camera file) becomes a source
like a kit run. `import-video` needs ffmpeg 5.1 or newer and ffprobe, no engine python:

    {CMD} import-video drop.mp4 --capture-fps 240 -o ~/simfilm/runs/drop-1
    {CMD} import-video drop.mp4 --capture-fps 240 --start 0.5 --end 1.5 --every 2 --t0-frame 300 --crop 720:720:180:400 --curves track.csv -o ~/simfilm/runs/drop-2
    {CMD} new simfilm:drop-2 meso-kit:last -o board.json

- It writes `RUN_DIR/film/` (kind `frames`: `frame_00000.png ...`, `frames.csv` with
  `frame,t,source_frame,file`, `meta.json` with a `note` on the sampling) and around it the
  files of a simrun run: `job.json` (kit simfilm, calculation `import-video`), `STATUS`
  `done`, `result.json` with the output role `film_dir`, `simrun.py`, empty `inputs/` and
  `tmp/`. So `RUN_DIR` works for `info`, `new`, `render` and as a parent for `--from`. In
  `~/simfilm/runs/` it is also `simfilm:NAME`. Like every run folder it must not lie in a
  synced folder.
- Clock: every decoded frame counts, in decode order, whatever its container timestamp is
  (ffmpeg `-fps_mode passthrough`: a variable frame rate file neither drops nor duplicates
  frames). Frame n of the file has the real time n / `--capture-fps`. The frame rate in the
  file (often 30 for a 240 fps clip) is not used; result.json records it as
  `container_fps`.
- `--start S`, `--end S`: real-time seconds from frame 0 (not player time); the kept range
  includes both ends. `--every N` keeps every Nth frame of the range, each with its own
  real time. `--t0 S` (real-time seconds) or `--t0-frame N` (frame number in the file)
  becomes t = 0, so t is negative before the event; use it to put a measured impact in
  step with a simulated one. Only one of the two.
- `--crop W:H:X:Y`: pixels of the picture as a player shows it (after rotation).
- `--curves CSV`: a first column `t` (seconds from the first frame of the video, real
  time, not decreasing) and any other columns (unit in the name: `x_mm`, `v_m_s`). It is
  copied to `film/curves.csv` with t0 subtracted from t; other cells stay as they are.
  `--film-clock-curves` says the t of the file is already on the film's clock (t = 0 at
  t0, as in `frames.csv`): then t is copied unchanged. It needs `--curves`.
- result.json `video`: source file name (no folder), capture and container fps, frames in
  the file, first and last frame, every, crop, t0, size, and `film_clock_curves: true` when
  that option was given (the key is absent otherwise). Checks: `frames`, `files_ok`,
  `t_first`, `t_last`, `width`, `height`.
- Bad input exits 2 and names the option. A non-empty `RUN_DIR` is refused unless
  `--force`, which replaces `film/` and the run files and keeps other files.

## export-manim

`export-manim SRC -o DIR [--slow A B] [--curve COLUMN]` writes `DIR/<run>.npz` with the keys
`t, u, t_slow, curve_t, curve_y, solid` for manim-kit's `sim` template (render it there with
`SIM_DATA=DIR`). Only for kind `field`. `u` is scaled into [-0.6, 0.6]: symmetric about 0
when the data have both signs, else linearly from min..max. `t_slow` defaults to the middle
30 % of t. The curve comes from curves.csv, else a frames.csv column, else the field mean.
The rows of `u` and `solid` are flipped (npz row 0 is the top row), so the manim picture
has the same orientation as the film.

## Checks in result.json

render: `frames_written` = fps × duration, `frames_in_file` and `duration_s` from ffprobe
(within one frame), `width`, `height`, `fps`, `sources_complete`, plus the warnings above
(status `warn`). `collect` exits 3 on a failed check; a warning does not change the exit
code. Speed: see CLAUDE.md in the kit folder.
'''


def _skill_text() -> str:
    return SKILL_MD_CONTENT


def _skill_status() -> str:
    if not SKILL_FILE.is_file():
        return "absent"
    return "current" if SKILL_FILE.read_text(encoding="utf-8") == _skill_text() else "stale"


if "--advertise" in sys.argv:
    print(json.dumps([{**METADATA, "skill_status": _skill_status()}]))
    sys.exit(0)

import argparse  # noqa: E402
import hashlib  # noqa: E402
import importlib.util  # noqa: E402
import math  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402


def _load_simrun():
    name = f"{PACKAGE}.simrun"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, SCRIPT_DIR / "simrun.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


simrun = _load_simrun()


def venv_dir() -> Path:
    return Path.home() / ".local" / "share" / "simfilm" / "venv"


def venv_python() -> Path:
    if os.name == "nt":
        return venv_dir() / "Scripts" / "python.exe"
    return venv_dir() / "bin" / "python"


def engine_source():
    """(python, source): SIMFILM_PYTHON, else the tool-owned venv if it exists, else (None, None)."""
    value = os.environ.get("SIMFILM_PYTHON")
    if value:
        return value, "SIMFILM_PYTHON"
    candidate = venv_python()
    if candidate.is_file():
        return str(candidate), "venv"
    return None, None


def engine_python():
    return engine_source()[0]


def _usable_tool(path) -> bool:
    """True when path is an executable file, or a name found on PATH."""
    if not path:
        return False
    if os.sep in str(path):
        return os.path.isfile(path) and os.access(path, os.X_OK)
    return shutil.which(path) is not None


def find_tool(name: str):
    """Path of ffmpeg or ffprobe: env SIMFILM_FFMPEG / SIMFILM_FFPROBE, else PATH, else /usr/bin."""
    value = os.environ.get(f"SIMFILM_{name.upper()}")
    if value:
        return value
    found = shutil.which(name)
    if found:
        return found
    path = Path("/usr/bin") / name
    return str(path) if path.is_file() else None


def _post_collect(run_dir, job, result):
    """Copy the output to the path the user named with -o."""
    target = (job.get("params") or {}).get("copy_to")
    role = {"render": "video", "preview": "sheet", "export-manim": "npz"}.get(job.get("calculation"))
    fmt = (((job.get("params") or {}).get("export") or {}).get("format"))
    if job.get("calculation") == "render" and fmt in ("gif", "webm"):
        role = fmt           # a failed conversion has no such output: nothing is copied
    if not target or not role or role not in (result.get("outputs") or {}):
        return None
    src = Path(run_dir) / result["outputs"][role]
    dest = Path(target)
    if job["calculation"] == "export-manim":
        dest = dest / src.name
    elif dest.is_dir():
        dest = dest / f"{Path(run_dir).name}{src.suffix}"
    part = dest.with_name(dest.name + ".part")
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, part)
        os.replace(part, dest)
    except OSError as exc:
        try:
            part.unlink()
        except OSError:
            pass
        result["copy_error"] = f"could not copy {src} to {dest}: {exc}"
        print(f"error: {result['copy_error']}; the output stays in the run folder", file=sys.stderr)
        return result
    result["copied_to"] = str(dest)
    return result


def check_target(value, kind: str):
    """Refuse an -o target that cannot be written, before a run folder is made.

    kind "file": a file path, or an existing folder that receives <run>.<ext>.
    kind "dir": a folder (export-manim), which must not be an existing file."""
    if not value:
        return None
    dest = Path(value).expanduser().resolve()
    if kind == "dir":
        if dest.exists() and not dest.is_dir():
            raise BoardError(f"-o {value}: {dest} is a file; export-manim needs a folder")
        folder = dest
    elif dest.is_dir():
        folder = dest
    else:
        folder = dest.parent
        if dest.exists() and not os.access(dest, os.W_OK):
            raise BoardError(f"-o {value}: {dest} exists and cannot be written")
    probe = folder
    while not probe.exists():
        probe = probe.parent
    if not probe.is_dir():
        raise BoardError(f"-o {value}: {probe} is a file, so {folder} cannot be made")
    if not os.access(probe, os.W_OK | os.X_OK):
        raise BoardError(f"-o {value}: {probe} cannot be written")
    return str(dest)


# command -> (allowed endings, what the command writes, hint for another format)
OUTPUT_ENDINGS = {
    "render": ((".mp4", ".gif", ".webm"), "an MP4, a GIF or a WebM",
               "An existing folder gets an MP4; a GIF or WebM needs a file name."),
    "preview": ((".png",), "a PNG", "For another image format, convert the PNG, for example: "
                                    "ffmpeg -i sheet.png sheet.jpg"),
    "new": ((".json",), "a JSON storyboard", ""),
}


def output_ending_problem(command, value):
    """Message when -o names a file whose ending does not match what the command writes.

    An existing folder is not checked. render and preview write <run>.<ext> into it; new
    does not accept a folder and fails later."""
    rule = OUTPUT_ENDINGS.get(command)
    if not rule or not value:
        return None
    endings, what, hint = rule
    path = Path(value).expanduser()
    if path.is_dir() or path.name.lower().endswith(endings):
        return None
    names = endings[0] if len(endings) == 1 else ", ".join(endings[:-1]) + " or " + endings[-1]
    return f"-o {value}: {command} writes {what}, so the name must end in {names}. {hint}".rstrip()


KIT = simrun.Kit(
    "simfilm", PACKAGE, KIT_VERSION, SCRIPT_DIR,
    engines=[simrun.Engine("film-python", engine_python,
                           check_argv=["-c", "import numpy, matplotlib, PIL; print(numpy.__version__, "
                                             "matplotlib.__version__, PIL.__version__)"])],
    hooks={"post_collect": _post_collect},
    setup_hint=f"{CMD} setup-venv (or set SIMFILM_PYTHON to a python with numpy, matplotlib and Pillow)",
    cmd=CMD,
)
simrun.load_package(KIT)
from simfilm import board  # noqa: E402
from simfilm import formats  # noqa: E402
from simfilm import themes  # noqa: E402
from simfilm import video  # noqa: E402

BoardError = board.BoardError


class UsageError(BoardError):
    """A command line that cannot work as typed; the command ends with exit code 2."""


DETACH_HELP = f"start in the background; then {CMD} wait RUN && {CMD} collect RUN"
WORKER_FILES = ("worker.py", "board.py", "film.py", "formats.py", "themes.py", "demo.py")


# ── sources ─────────────────────────────────────────────────────────────────

SPEC_RE = re.compile(r"^([A-Za-z0-9_][A-Za-z0-9._-]*):([A-Za-z0-9_][A-Za-z0-9._-]*)(/.*)?$")


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _last_with(kit_name: str, sub: str):
    """Name of the newest done and collected run of kit_name that has the folder sub."""
    root = KIT.runs_root() if kit_name == KIT.name else simrun.runs_root_of(kit_name)
    if not root.is_dir():
        return None
    rows = [r for r in simrun.list_runs(root=root) if r.get("kit") == kit_name
            and r.get("state") == "done" and r.get("collected") and (Path(r["run_dir"]) / sub).is_dir()]
    return rows[-1]["run"] if rows else None


def resolve_source(spec: str, base_dir=None) -> dict:
    """A source spec -> {spec (canonical), film_dir, run_dir, kit, run, frames_csv_sha256}."""
    spec = str(spec)
    m = SPEC_RE.match(spec)
    path_like = spec.startswith(("/", "~", ".")) or (not m and "/" in spec)
    run_dir = None
    if m and not path_like:
        kit_name, run_spec, sub = m.group(1), m.group(2), (m.group(3) or "").strip("/")
        if run_spec == "last" and sub:
            run_spec = _last_with(kit_name, sub) or run_spec
        kit_name, run_dir = simrun.resolve_run(f"{kit_name}:{run_spec}",
                                               KIT if kit_name == KIT.name else kit_name,
                                               allow_failed=True)
        target = run_dir / sub if sub else run_dir
        if not target.is_dir():
            raise BoardError(f"{spec}: {target} is not a folder")
        film_dir = board.find_film_dir(target)
        canonical = f"{kit_name}:{run_dir.name}" + (f"/{sub}" if sub else "")
    else:
        p = Path(spec).expanduser()
        if not p.is_absolute():
            p = (Path(base_dir) if base_dir else Path.cwd()) / p
        p = p.resolve()
        if not p.is_dir():
            raise BoardError(f"{spec}: no such folder; a source is KIT:RUN, a run folder or a film folder")
        film_dir = board.find_film_dir(p)
        canonical = str(p)
        for parent in [film_dir, *film_dir.parents][:5]:
            if (parent / simrun.JOB_FILE).is_file():
                run_dir = parent
                break
    f = board.Film(film_dir)
    rec = {"spec": canonical, "given": spec, "film_dir": str(film_dir.resolve()),
           "run_dir": str(run_dir) if run_dir else None,
           "kit": f.meta.get("kit"), "run": f.meta.get("run") or (run_dir.name if run_dir else None),
           "frames_csv_sha256": sha256_file(film_dir / "frames.csv")}
    if run_dir is not None:
        try:
            rec["kit"] = simrun.read_job(run_dir).get("kit") or rec["kit"]
        except Exception:  # noqa: BLE001 - a damaged job.json only loses the kit name
            pass
        if (run_dir / simrun.RESULT_FILE).is_file():
            rec["result_sha256"] = sha256_file(run_dir / simrun.RESULT_FILE)
    rec["film"] = f
    return rec


def load_storyboard(path) -> tuple:
    """(storyboard dict, {spec: source record}, tau range) after every check."""
    path = Path(path).expanduser().resolve()
    if not path.is_file():
        raise BoardError(f"{path}: no such storyboard")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise BoardError(f"{path} is not valid JSON: {exc}") from None
    b = board.validate(data)
    sources = {}
    for spec in board.source_specs(b):
        sources[spec] = resolve_source(spec, base_dir=path.parent)
    films = {spec: rec["film"] for spec, rec in sources.items()}
    for spec, f in films.items():
        problems = f.files_ok()
        if problems:
            raise BoardError(f"source {spec}: " + "; ".join(problems[:5]))
    rng = board.check_sources(b, films)
    board.knots(b, rng["from"], rng["to"])          # segments fit the range
    board.readout_spec(b, films, rng["from"], rng["to"])     # a bad columns.format stops here
    rng["sparse"] = board.sparse_warnings(b, films, rng["from"], rng["to"])
    return b, sources, rng


def cli_layers(text: str) -> list:
    """The layers of one --theme value ("dark" or "dark,lab.json"); a relative file counts from
    the current folder."""
    return themes.load_layers(themes.split_cli(text), Path.cwd())


def resolve_themes(b: dict, storyboard, cli: list | None) -> list:
    """The themes to draw, fully resolved before any run folder exists.

    The layers of each are the storyboard's `theme` followed by one --theme value (without
    --theme: the storyboard's own theme alone, or `light`). A relative file in the storyboard
    counts from the storyboard's folder. Returns [{"name", "layers", "theme"}]."""
    base = []
    if b.get("theme") is not None:
        base = themes.load_layers(b["theme"], Path(storyboard).expanduser().resolve().parent)
    wanted = list(cli or [])
    out = []
    for text in wanted or [None]:
        layers = base + (cli_layers(text) if text is not None else [])
        name = text if text is not None else (themes.display_name(layers) or "light")
        out.append({"name": name, "layers": layers, "theme": themes.resolve(layers)})
    return out


def _theme_record(entry: dict, file: str, sha256: str, files: dict = None) -> dict:
    """What job.json keeps of one staged theme. `files` maps each staged font or logo file
    (relative to the run folder) to its sha256, which the worker checks on resume."""
    rec = {"name": entry["name"], "layers": themes.layer_records(entry["layers"]),
           "file": file, "sha256": sha256}
    if files:
        rec["files"] = files
    return rec


def stage_themes(run_dir: Path, entries: list) -> list:
    """Write each resolved theme (with its font and logo files) into inputs/ and return the
    entries job.json keeps. One theme: theme.json, theme_logo.png, theme_font.ttf; several:
    theme_1.json, theme_1_logo.png and so on. The JSON is written to tmp/ first and the
    temporary file is removed again, whatever happens."""
    out = []
    many = len(entries) > 1
    for k, entry in enumerate(entries, 1):
        prefix = f"theme_{k}" if many else "theme"
        theme = entry["theme"]
        files, staged_files = {}, {}
        for label, path in (("logo", (theme.get("logo") or {}).get("file")),
                            ("font", (theme.get("font") or {}).get("regular")),
                            ("font_bold", (theme.get("font") or {}).get("bold"))):
            if path:
                name = f"{prefix}_{label}{Path(path).suffix.lower()}"
                got = simrun.stage_input(run_dir, path, f"theme {label}", dest=name)
                files[path] = name
                staged_files[got["path"]] = got["sha256"]
        tmp = run_dir / simrun.TMP_DIR / f"{prefix}.json"
        try:
            simrun.write_text(tmp, json.dumps(themes.full_shape(theme, files), indent=1,
                                              ensure_ascii=False) + "\n")
            staged = simrun.stage_input(run_dir, tmp, "theme", dest=f"{prefix}.json")
        finally:
            tmp.unlink(missing_ok=True)
        out.append(_theme_record(entry, staged["path"], staged["sha256"], staged_files))
    return out


def warning_checks(data: dict) -> list:
    """The warnings a worker wrote (render.json, preview.json) as checks with status warn."""
    return [simrun.check(w["name"], w["value"], warn_lo=w.get("warn_lo"), warn_hi=w.get("warn_hi"),
                         note=w["text"]) for w in data.get("warnings") or []]


def format_warnings(result) -> list:
    return [f"warning: {c['note']}" for c in result.get("checks") or [] if c.get("status") == "warn"]


def _source_params(sources: dict) -> dict:
    return {spec: {"film_dir": rec["film_dir"], "frames_csv_sha256": rec["frames_csv_sha256"]}
            for spec, rec in sources.items()}


def _record_parents(run_dir: Path, sources: dict) -> None:
    job = simrun.read_job(run_dir)
    parents = list(job.get("parents") or [])
    for spec, rec in sources.items():
        entry = {"kit": rec["kit"], "run": rec["run"], "run_dir": rec["run_dir"], "spec": spec,
                 "film_dir": rec["film_dir"], "frames_csv_sha256": rec["frames_csv_sha256"],
                 "read_in_place": True}
        if rec.get("result_sha256"):
            entry["result_sha256"] = rec["result_sha256"]
        parents.append(entry)
    job["parents"] = parents
    simrun.write_json(run_dir / simrun.JOB_FILE, job)


def _copy_worker(run_dir: Path) -> None:
    for name in WORKER_FILES:
        shutil.copy2(SCRIPT_DIR / name, run_dir / name)


# ── calculations ────────────────────────────────────────────────────────────

def _prepare_sources(run_dir, params):
    """Copy the worker, stage the storyboard, record the sources as parents.

    params is the dict prepare stores in job.json, so changes here reach the worker."""
    _copy_worker(run_dir)
    src = params.pop("_storyboard_src", None)
    if src:
        params["storyboard"] = simrun.stage_input(run_dir, src, "storyboard", dest="storyboard.json")["path"]
    wanted = params.pop("_themes", None)
    params["theme"] = stage_themes(run_dir, wanted or [{"name": "light", "layers": [],
                                                        "theme": themes.default()}])
    _record_parents(run_dir, params.pop("_sources"))
    return [simrun.Step("film-python", ["worker.py", "job.json"])]


def prepare_render(run_dir, params, host, np):
    return _prepare_sources(run_dir, params)


def collect_render(run_dir, job):
    run_dir = Path(run_dir)
    data = simrun.read_json(run_dir / "render.json")
    s = data["settings"]
    pr = data.get("probe") or {}
    fps, dur, n = s["fps"], s["duration_s"], s["frames"]
    checks = [
        simrun.check("frames_written", data["frames_written"], lo=n, hi=n, note=f"fps x duration = {n}"),
        simrun.check("frames_in_file", pr.get("frames"), lo=n, hi=n, note="ffprobe -count_frames"),
        simrun.check("duration_s", pr.get("duration_s"), "s", lo=dur - 1.0 / fps, hi=dur + 1.0 / fps,
                     note="ffprobe; within one frame of the request"),
        simrun.check("width", pr.get("width"), "px", lo=s["size"][0], hi=s["size"][0]),
        simrun.check("height", pr.get("height"), "px", lo=s["size"][1], hi=s["size"][1]),
        simrun.check("fps", pr.get("fps"), lo=fps - 1e-6, hi=fps + 1e-6),
        simrun.check("sources_complete", data.get("panels_found", 0) / max(data.get("panels", 1), 1),
                     lo=1.0, hi=1.0, note=f"{data.get('panels_found')} of {data.get('panels')} panels"),
    ] + warning_checks(data)
    outputs = {"video": "film.mp4", "storyboard": job["params"]["storyboard"]}
    out = {"outputs": outputs,
           "render": {k: data.get(k) for k in ("frames_written", "render_seconds", "workers",
                                               "compose_seconds_per_frame", "chunks", "chunks_resumed",
                                               "tau_from", "tau_to")},
           "video": {"size": s["size"], "fps": fps, "duration_s": dur, "draft": s["draft"],
                     "theme": _theme_names(job)[0]},
           "checks": checks}
    block = data.get("export")
    if block:
        fmt = block["format"]
        if block.get("error"):
            checks.append(simrun.check("export", 0, lo=1, hi=1, note=(
                f"film.{fmt} was not made: {block['error']}. film.mp4 is kept. Make it again with: "
                f"{CMD} render {run_dir.name} -o film.{fmt}")))
        else:
            block = dict(block)
            specs = block.pop("check_specs", [])
            outputs[fmt] = block["file"]
            out["export"] = block
            checks.extend(simrun.check(**spec) for spec in specs)
            if fmt == "gif":
                checks.append(simrun.check("gif_bytes", block["bytes"], "B", warn_hi=formats.GIF_WARN_BYTES,
                                           note="above 10 MB a GIF is too large for most README pages; render a "
                                                "shorter film or use the MP4"))
    return out


def _theme_names(job) -> list:
    """The theme names of a run; an old run without params.theme was drawn in `light`."""
    return [t.get("name") or "light" for t in (job.get("params") or {}).get("theme") or []] or ["light"]


def format_render(result):
    r = result.get("render") or {}
    v = result.get("video") or {}
    lines = [f"video: {Path(result['run_dir']) / 'film.mp4'} ({v.get('size', ['?', '?'])[0]}x"
             f"{v.get('size', ['?', '?'])[1]}, {v.get('fps')} fps, {v.get('duration_s')} s, "
             f"{r.get('frames_written')} frames, rendered in {r.get('render_seconds')} s "
             f"with {r.get('workers')} worker(s))"]
    block = result.get("export")
    if block:
        lines.append(f"{block['format']}: {Path(result['run_dir']) / block['file']} ({_export_text(block)})")
    if result.get("copied_to"):
        lines.append(f"copied to: {result['copied_to']}")
    lines.append(f"another format from this film, without rendering again: "
                 f"{CMD} render {result['run']} -o film.gif (or film.webm)")
    return "\n".join(lines + format_warnings(result))


def _export_text(block: dict) -> str:
    return (f"{block['size'][0]}x{block['size'][1]}, {block['fps']:g} fps, {block['frames']} frames, "
            f"{block['bytes'] / 1e6:.2f} MB, made in {block['seconds']} s")


def prepare_preview(run_dir, params, host, np):
    return _prepare_sources(run_dir, params)


def collect_preview(run_dir, job):
    data = simrun.read_json(run_dir / "preview.json")
    lay = data["layout"]
    names = _theme_names(job)
    n = job["params"]["n"] * len(names)
    return {"outputs": {"sheet": "sheet.png"}, "sheet": {**lay, "themes": names},
            "moments": data["moments"],
            "checks": [simrun.check("tiles", min(n, lay["cols"] * lay["rows"]), lo=n, hi=n)]
            + warning_checks(data)}


def format_preview(result):
    lay = result.get("sheet") or {}
    text = (f"contact sheet: {Path(result['run_dir']) / 'sheet.png'} ({lay.get('cols')} x {lay.get('rows')} "
            f"tiles, {lay.get('width')} x {lay.get('height')} px)")
    if len(lay.get("themes") or []) > 1:
        text += "\nthemes: " + ", ".join(lay["themes"])
    if result.get("copied_to"):
        text += f"\ncopied to: {result['copied_to']}"
    return "\n".join([text] + format_warnings(result))


def prepare_export(run_dir, params, host, np):
    return _prepare_sources(run_dir, params)


def collect_export(run_dir, job):
    data = simrun.read_json(run_dir / "export.json")
    keys = data["keys"]
    want = sorted(["t", "u", "t_slow", "curve_t", "curve_y", "solid"])
    ts = data["t_slow"]
    order_ok = 0 < ts[0] < ts[1] < data["t_last"]
    return {"outputs": {"npz": data["npz"]}, "export": data,
            "checks": [simrun.check("keys_match", 1.0 if keys == want else 0.0, lo=1, hi=1,
                                    note=", ".join(keys)),
                       simrun.check("u_min", data["u_min"], lo=-0.6 - 1e-6, hi=0.6),
                       simrun.check("u_max", data["u_max"], lo=-0.6, hi=0.6 + 1e-6),
                       simrun.check("t_slow_order", 1.0 if order_ok else 0.0, lo=1, hi=1,
                                    note=f"0 < {ts[0]:.6g} < {ts[1]:.6g} < {data['t_last']:.6g}")]}


def format_export(result):
    text = f"npz: {Path(result['run_dir']) / result['outputs']['npz']}"
    if result.get("copied_to"):
        text += f"\ncopied to: {result['copied_to']}"
    return text


def prepare_demo(run_dir, params, host, np):
    _copy_worker(run_dir)
    return [simrun.Step("film-python", ["worker.py", "job.json"])]


def collect_demo(run_dir, job):
    data = simrun.read_json(run_dir / "demo.json")
    checks = []
    for name, rel in data.items():
        try:
            f = board.Film(run_dir / rel)
            problems = f.files_ok()
            checks.append(simrun.check(f"{name}_frames", f.n, lo=2, note="; ".join(problems)))
            checks.append(simrun.check(f"{name}_files_ok", 0 if not problems else len(problems), lo=0, hi=0))
        except BoardError as exc:
            checks.append(simrun.check(f"{name}_frames", None, note=str(exc)))
    return {"outputs": {f"film_dir_{k}": v for k, v in data.items()}, "demo": data, "checks": checks}


def format_demo(result):
    run = result["run"]
    lines = [f"demo sources in {result['run_dir']}:"]
    for name in (result.get("demo") or {}):
        lines.append(f"  simfilm:{run}/{name}")
    return "\n".join(lines)


KIT.register(simrun.Calculation("render", prepare_render, collect_render, format=format_render,
                                description="render a storyboard as an MP4"))
KIT.register(simrun.Calculation("preview", prepare_preview, collect_preview, format=format_preview,
                                description="contact sheet of a storyboard"))
KIT.register(simrun.Calculation("export-manim", prepare_export, collect_export, format=format_export,
                                description="npz for manim-kit's sim template"))
KIT.register(simrun.Calculation("demo", prepare_demo, collect_demo, format=format_demo,
                                description="three synthetic film sources"))


def prepare_import_video(run_dir, params, host, np):
    raise simrun.SimrunError("import-video writes its run folder itself: "
                             f"{CMD} import-video IN --capture-fps FPS -o RUN_DIR")


def collect_import_video(run_dir, job):
    """Checks of an import-video folder; also what `collect RUN_DIR` reruns."""
    v = job["params"]["video"]
    checks = []
    try:
        f = board.Film(Path(run_dir) / "film")
        problems = f.files_ok()
        t = f.sync_values("t")
        size = list(board.png_size(f.dir / "frame_00000.png"))
    except (BoardError, OSError) as exc:
        problems, t, size, f = [str(exc)], [], [None, None], None
    half = 0.5 / v["capture_fps"]
    checks.append(simrun.check("frames", f.n if f else None, lo=v["frames"], hi=v["frames"]))
    checks.append(simrun.check("files_ok", len(problems), lo=0, hi=0, note="; ".join(problems[:3])))
    checks.append(simrun.check("t_first", t[0] if t else None, "s",
                               lo=v["t_first"] - half, hi=v["t_first"] + half))
    checks.append(simrun.check("t_last", t[-1] if t else None, "s",
                               lo=v["t_last"] - half, hi=v["t_last"] + half))
    checks.append(simrun.check("width", size[0], "px", lo=v["width"], hi=v["width"]))
    checks.append(simrun.check("height", size[1], "px", lo=v["height"], hi=v["height"]))
    return {"outputs": {"film_dir": "film"}, "video": v, "checks": checks}


def format_import_video(result):
    v = result.get("video") or {}
    run_dir = result["run_dir"]
    lines = [f"film: {Path(run_dir) / 'film'}",
             f"  {v.get('frames')} frames of {v.get('source')} (frames {v.get('first_frame')} to "
             f"{v.get('last_frame')}, every {v.get('every')}), t from {v.get('t_first'):g} to "
             f"{v.get('t_last'):g} s at {v.get('capture_fps'):g} fps capture",
             f"checks: {result.get('checks_summary')}"]
    bad = [c for c in result.get("checks") or [] if c.get("status") == "fail"]
    lines += [f"  fail: {c['name']} = {c['value']} {c.get('note') or ''}".rstrip() for c in bad]
    lines.append(f"next: {CMD} info {run_dir}; {CMD} new {run_dir} -o board.json")
    return "\n".join(lines)


KIT.register(simrun.Calculation("import-video", prepare_import_video, collect_import_video,
                                format=format_import_video, inline=True,
                                description="a measured video as a film/ folder of kind frames"))


# ── commands ────────────────────────────────────────────────────────────────

def chunk_seconds() -> float:
    """Length of one resume chunk in film seconds (env SIMFILM_CHUNK_S, default 5)."""
    try:
        value = float(os.environ.get("SIMFILM_CHUNK_S") or 5)
    except ValueError:
        raise BoardError("SIMFILM_CHUNK_S must be a number of seconds") from None
    if value <= 0:
        raise BoardError("SIMFILM_CHUNK_S must be above 0")
    return value


def default_np() -> int:
    return max(1, min(4, (os.cpu_count() or 2) // 2))


def _need_ffmpeg() -> tuple:
    ffmpeg, ffprobe = find_tool("ffmpeg"), find_tool("ffprobe")
    if not ffmpeg or not ffprobe:
        raise BoardError("ffmpeg and ffprobe are needed for render (sudo apt install ffmpeg); "
                         "preview works without them")
    return ffmpeg, ffprobe


def _warn(rng: dict) -> None:
    for text in rng.get("warnings") or []:
        print(f"warning: {text}", file=sys.stderr)


def _new_theme(text, out: Path) -> tuple:
    """(the `theme` value of a new storyboard, the line `new` prints about it).

    No --theme: "dark". With --theme T: exactly T; a file lying below the folder of the
    storyboard is written relative to it, any other file with its absolute path. A file theme
    without a background is light, and
    the line says how to get a dark one."""
    if text is None:
        return "dark", "theme: dark (for a white background: --theme light)"
    parts = themes.split_cli(text)
    layers = themes.load_layers(parts, Path.cwd())
    fixed = []
    for part in parts:
        if themes.is_path(part):
            path = Path(part).expanduser().resolve()
            try:
                part = path.relative_to(out.parent.resolve()).as_posix()
                if not themes.is_path(part):        # "mytheme" would be read as a theme name
                    part = "./" + part
            except ValueError:
                part = str(path)
        fixed.append(part)
    note = f"theme: {text}"
    builtin = any(layer["kind"] == "built-in" for layer in layers)
    background = any((layer["data"].get("colors") or {}).get("background") for layer in layers)
    if not builtin and not background:
        note += f" (light background; for a dark one: --theme dark,{text})"
    return (fixed[0] if len(fixed) == 1 else fixed), note


def cmd_themes(args) -> int:
    """List the themes, or show one (a name, a file, or "dark,lab.json"). Needs no engine."""
    if not args.theme:
        rows = themes.list_themes()
        if args.json:
            print(json.dumps(rows, indent=1, ensure_ascii=False))
            return 0
        for r in rows:
            where = "built-in" if r["origin"] == "built-in" else r["origin"]
            print(f"{r['name']:16} {where}")
            print(f"  {r['error'] and 'error: ' + r['error'] or r['description']}")
        print(f"own themes: put NAME.json in {themes.folder()} (or set SIMFILM_THEMES)")
        return 0
    layers = cli_layers(args.theme)
    theme = themes.resolve(layers)
    if args.json:
        print(json.dumps(themes.full_shape(theme), indent=1, ensure_ascii=False))
        return 0
    print(f"theme: {themes.display_name(layers)}")
    for line in themes.describe(theme):
        print(line)
    return 0


def _usage_if_too_many(exc: BoardError) -> BoardError:
    """The panels do not fit the size: a command line that cannot work, exit code 2."""
    return UsageError(str(exc)) if str(exc).startswith(board.TOO_MANY_PANELS) else exc


def _storyboard_argument(specs: list):
    """The path of the storyboard when the arguments of `new` name one (an existing .json file:
    a source is never a file), else None. A storyboard together with other arguments is refused."""
    found = [Path(s).expanduser() for s in specs if s.lower().endswith(".json") and Path(s).expanduser().is_file()]
    if not found:
        return None
    if len(specs) > 1:
        raise UsageError("new: give one storyboard to copy or a list of sources, not both")
    return found[0]


def _relative_paths(data: dict) -> list:
    """The paths in a storyboard that are read from the storyboard's folder: relative panel and
    series sources, theme files, and logo and font files of an inline theme."""
    def relative(text) -> bool:
        return isinstance(text, str) and bool(text) and not text.startswith(("/", "~"))

    found = []
    for p in data.get("panels") or []:
        if not isinstance(p, dict):
            continue
        curve = p.get("curve")
        series = curve.get("series") if isinstance(curve, dict) else None
        for item in [p, *(s for s in (series if isinstance(series, list) else []) if isinstance(s, dict))]:
            spec = item.get("source")
            if relative(spec) and not (SPEC_RE.match(spec) and not spec.startswith(".")):   # KIT:RUN is no path
                found.append(spec)
    theme = data.get("theme")
    for item in theme if isinstance(theme, list) else [theme]:
        if isinstance(item, str):
            if themes.is_path(item) and relative(item):
                found.append(item)
        elif isinstance(item, dict):
            font = item.get("font")
            logo = item.get("logo")
            names = [logo.get("file") if isinstance(logo, dict) else None]
            names += [font] if isinstance(font, str) else [font.get("regular"), font.get("bold")] \
                if isinstance(font, dict) else []
            found += [n for n in names if relative(n)]
    return list(dict.fromkeys(found))


def copy_storyboard(args, path: Path, out: Path) -> int:
    """`new STORYBOARD.json --size S -o OUT.json`: the storyboard on another size. Only `size` and
    the `rect` of each panel change; every other key stays as it is, also keys this version does
    not know. The input is read completely before OUT is written."""
    if args.size is None:
        raise UsageError(f"new {path.name}: needs --size, the size of the copy ({board.size_names()})")
    for flag, given in (("--sync", args.sync), ("--title", args.title), ("--theme", args.theme),
                        ("--lang", args.lang), ("--mixed-units", args.mixed_units)):
        if given:
            raise UsageError(f"new {path.name}: {flag} does not apply when a storyboard is copied; "
                             f"only the size and the panel places change")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise BoardError(f"{path} is not valid JSON: {exc}") from None
    panels = data.get("panels") if isinstance(data, dict) else None
    if not isinstance(panels, list) or not panels or not all(isinstance(p, dict) for p in panels):
        raise BoardError(f"{path}: not a storyboard (panels: needs a list of panels)")
    if out.resolve().parent != path.resolve().parent and (rel := _relative_paths(data)):
        raise UsageError(f"{path.name} has paths relative to its folder ({', '.join(rel[:4])}"
                         f"{', ...' if len(rel) > 4 else ''}); write the copy into the same folder")
    mfac, text_pt = 1.0, themes.text_sizes()["text"]
    if data.get("theme") is not None:
        scale = themes.resolve(themes.load_layers(data["theme"], path.parent))["text_scale"]
        mfac, text_pt = themes.margin_factor(scale), themes.text_sizes(scale)["text"]
    entries, order = [], []
    for kind in (False, True):                        # the panels that are not curves, then the curves
        for i, p in enumerate(panels):
            if (p.get("kind") == "curve") != kind:
                continue
            film = None
            if p.get("kind") in ("field", "frames"):
                if not isinstance(p.get("source"), str):
                    raise BoardError(f"{path}: panel {p.get('id')!r} needs a source")
                film = resolve_source(p["source"], base_dir=path.parent)["film"]
            order.append(i)
            if not kind:
                entries.append((p.get("kind"), bool(p.get("label")), film))
    _text_places(panels, order, entries)
    try:
        rects = board.panel_rects(args.size, entries, len(order) - len(entries), mfac, text_pt)
    except BoardError as exc:
        raise _usage_if_too_many(exc) from None
    data["size"] = list(args.size)
    for i, rect in zip(order, rects):
        panels[i]["rect"] = rect
    out.parent.mkdir(parents=True, exist_ok=True)
    simrun.write_text(out, json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    if args.json:
        print(json.dumps({"storyboard": str(out.resolve()), "panels": len(panels), "size": list(args.size)}, indent=1))
        return 0
    print(f"storyboard: {out.resolve()}")
    print(f"size {args.size[0]} x {args.size[1]}; the panel places are new, everything else is copied. "
          f"Next: {KIT.cmd} preview {out} -o sheet.png")
    return 0


def _text_places(panels: list, order: list, entries: list) -> None:
    """Gives each "text" entry of the copy its body and whether the panel stood above all other
    panels of the storyboard (its bottom edge is not below the top edge of the highest panel that
    is not a text panel). Such a note stays above the others in a stacked film, any other goes
    below them."""
    def rect_of(p):
        r = p.get("rect")
        return r if isinstance(r, list) and len(r) == 4 and all(board._is_num(v) for v in r) else None
    tops = [rect_of(p)[1] for p in panels if p.get("kind") != "text" and rect_of(p)]
    for k, entry in enumerate(entries):
        if entry[0] != "text":
            continue
        p = panels[order[k]]
        rect, text = rect_of(p), p.get("text")
        body = text.get("body") if isinstance(text, dict) else ""
        above = bool(tops) and rect is not None and rect[1] + rect[3] <= min(tops) + 1e-6
        entries[k] = (*entry, {"body": body if isinstance(body, str) else "", "above": above})


def _size_arg(text: str) -> tuple:
    try:
        return board.parse_size(text)
    except BoardError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


def cmd_new(args) -> int:
    out = Path(args.output).expanduser()
    if out.exists() and not args.force:
        raise BoardError(f"{out} exists; pass --force to replace it")
    copied = _storyboard_argument(args.sources)
    if copied is not None:
        return copy_storyboard(args, copied, out)
    sources = []
    for spec in args.sources:
        rec = resolve_source(spec)
        problems = rec["film"].files_ok()
        if problems:
            raise BoardError(f"source {spec}: " + "; ".join(problems[:5]))
        sources.append((rec["spec"], rec["film"]))
    spec, theme_note = _new_theme(args.theme, out)
    mfac = themes.margin_factor(themes.resolve(themes.load_layers(
        spec, out.parent.resolve() if args.theme else Path.cwd()))["text_scale"])
    try:
        b = board.new_board(sources, sync=args.sync, title=args.title, mixed_units=args.mixed_units,
                            language=args.lang or "de", theme=spec, mfac=mfac,
                            size=args.size or board.SIZE_NAMES["wide"])
    except BoardError as exc:
        raise _usage_if_too_many(exc) from None
    films = {spec_: f for spec_, f in sources}
    rng = board.check_sources(b, films)
    _warn(rng)
    for text in rng["notes"]:
        print(f"note: {text}", file=sys.stderr)
    out.parent.mkdir(parents=True, exist_ok=True)
    simrun.write_text(out, json.dumps(b, indent=1, ensure_ascii=False) + "\n")
    if args.json:
        print(json.dumps({"storyboard": str(out.resolve()), "panels": len(b["panels"]),
                          "sync": b["sync"]["quantity"], "theme": spec, "range": rng}, indent=1))
        return 0
    print(f"storyboard: {out.resolve()}")
    for p in b["panels"]:
        print(f"  {p['id']:6} {p['kind']:8} {p.get('source', '')}  rect {p['rect']}")
    print(theme_note)
    print(f"sync on {b['sync']['quantity']!r} from {rng['from']:g} to {rng['to']:g}; "
          f"{b['duration_s']} s at {b['fps']} fps. Next: {KIT.cmd} preview {out} -o sheet.png")
    return 0


RUN_NAME_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9._-]*$")
RUN_ADDRESS_RE = re.compile(r"^([A-Za-z0-9_][A-Za-z0-9._-]*):([A-Za-z0-9_][A-Za-z0-9._-]*)$")


def _need_vp9(ffmpeg: str) -> None:
    if not formats.has_encoder(ffmpeg, formats.VP9_ENCODER):
        raise UsageError(f"-o: a .webm needs the encoder {formats.VP9_ENCODER}, and this ffmpeg ({ffmpeg}) "
                         f"has none. Install an ffmpeg with it, or use .mp4 or .gif")


def _output_format(value) -> str:
    """"mp4", "gif" or "webm" for the -o of render. A folder, or no -o, gives "mp4"."""
    if not value or Path(value).expanduser().is_dir():
        return "mp4"
    return formats.format_of(value) or "mp4"


def find_run_argument(spec: str):
    """The run folder when the argument of `render` names a run, else None.

    A run is a run name (`render-3`, a folder of the runs root), a run address (`simfilm:last`,
    `simfilm:render-3`) or a run folder (one with a result.json or a job.json, finished or not).
    Anything else is a storyboard path, so a typo still gives "no such storyboard".
    `simfilm:last` is the newest finished render."""
    spec = str(spec)
    path = Path(spec).expanduser()
    if path.is_file():
        return None
    if path.is_dir():
        held = (simrun.RESULT_FILE, simrun.JOB_FILE)
        return path.resolve() if any((path / name).is_file() for name in held) else None
    root = KIT.runs_root()
    m = RUN_ADDRESS_RE.match(spec)
    if m:
        if m.group(2) == "last" and m.group(1) == KIT.name:
            rows = [r for r in simrun.list_runs(root=root) if r.get("kit") == KIT.name
                    and r.get("calculation") == "render" and r.get("state") == "done" and r.get("collected")]
            if not rows:
                raise UsageError(f"{spec}: there is no finished render run in {root}")
            return Path(rows[-1]["run_dir"])
        try:
            return simrun.resolve_run(spec, KIT, allow_failed=True)[1]
        except simrun.SimrunError as exc:
            raise UsageError(str(exc)) from None
    if RUN_NAME_RE.match(spec) and (root / spec / simrun.JOB_FILE).is_file():
        return (root / spec).resolve()
    return None


def convert_run(args, run_dir: Path) -> int:
    """`render RUN -o film.gif`: convert the MP4 of a finished render. No new run, the run folder
    stays as it is."""
    out = args.output
    if not out:
        raise UsageError(f"{args.storyboard} is a finished run. To make a GIF or WebM of its film give "
                         f"-o FILE.gif or -o FILE.webm; it is not rendered again")
    if args.draft:
        raise UsageError(f"--draft: {args.storyboard} is rendered already; leave --draft out")
    if args.theme:
        raise UsageError(f"--theme: {args.storyboard} is rendered already; it keeps its look")
    for flag, given in (("--detach", args.detach), ("--np", args.np is not None),
                        ("--name", args.name is not None), ("--host", args.host is not None)):
        if given:
            raise UsageError(f"{flag}: {args.storyboard} is converted here and at once, so {flag} has "
                             f"no effect; leave {flag} out")
    try:
        job = simrun.read_job(run_dir)
        status = simrun.read_status(run_dir)
        result = simrun.read_json(run_dir / simrun.RESULT_FILE) if (run_dir / simrun.RESULT_FILE).is_file() else None
    except (simrun.SimrunError, ValueError, OSError) as exc:
        raise UsageError(f"{run_dir}: cannot read the run: {exc}") from None
    if job.get("kit") != KIT.name or job.get("calculation") != "render":
        raise UsageError(f"{run_dir.name} is a {job.get('calculation') or 'unknown'} run, not a render run; "
                         f"only a render has a film.mp4")
    if status["state"] != "done" or not isinstance(result, dict):
        raise UsageError(f"{run_dir.name} is not finished (STATUS: {status['state']}). Finish it first: "
                         f"{CMD} resume {run_dir.name}, or {CMD} collect {run_dir.name}")
    mp4 = run_dir / "film.mp4"
    if not mp4.is_file():
        raise UsageError(f"{run_dir.name} has no film.mp4")
    target = Path(out).expanduser()
    fmt = formats.format_of(target) if not target.is_dir() else None
    if fmt == "mp4":
        raise UsageError(f"-o {out}: {run_dir.name} has its MP4 already: {mp4}")
    if fmt is None:
        raise UsageError(f"-o {out}: a GIF or WebM needs a file name ending in .gif or .webm, not a folder")
    ffmpeg, ffprobe = _need_ffmpeg()
    if fmt == "webm":
        _need_vp9(ffmpeg)
    dest = Path(check_target(out, "file"))
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        block = formats.convert(ffmpeg, ffprobe, mp4, fmt, dest)
    except formats.ExportError as exc:
        raise BoardError(f"{out}: {exc}. {mp4} is unchanged"
                         + (f", and so is the older {dest.name}" if dest.exists() else "")) from None
    block.pop("check_specs", None)
    if args.json:
        print(json.dumps({"run": run_dir.name, "export": {**block, "file": str(dest)}}, indent=1))
        return 0
    print(f"{fmt}: {dest} ({_export_text(block)}) from {run_dir.name}")
    if fmt == "gif" and block["bytes"] > formats.GIF_WARN_BYTES:
        print("warning: the GIF is too large for most README pages; render a shorter film or use the MP4")
    return 0


def cmd_render(args) -> int:
    run_dir = find_run_argument(args.storyboard)
    if run_dir is not None:
        return convert_run(args, run_dir)
    ffmpeg, ffprobe = _need_ffmpeg()
    fmt = _output_format(args.output)
    if fmt == "webm":
        _need_vp9(ffmpeg)
    copy_to = check_target(args.output, "file")
    b, sources, rng = load_storyboard(args.storyboard)
    chosen = resolve_themes(b, args.storyboard, [args.theme] if args.theme else None)
    _warn(rng)
    settings = board.output_settings(b, args.draft)
    if args.np is None:
        args.np = default_np()
    params = {"_storyboard_src": str(Path(args.storyboard).expanduser().resolve()), "draft": bool(args.draft), "settings": settings,
              "warnings": rng.pop("sparse"),
              "sources": _source_params(sources), "tau": rng, "ffmpeg": ffmpeg, "ffprobe": ffprobe,
              "chunk_s": chunk_seconds(), "copy_to": copy_to, "_sources": sources, "_themes": chosen}
    if fmt != "mp4":
        params["export"] = {"format": fmt}
    for rec in sources.values():
        rec.pop("film", None)
    result = simrun.run_calculation(KIT, "render", params, args)
    return simrun.result_exit_code(result)


def cmd_preview(args) -> int:
    copy_to = check_target(args.output, "file")
    b, sources, rng = load_storyboard(args.storyboard)
    chosen = resolve_themes(b, args.storyboard, args.theme)
    _warn(rng)
    several = len(chosen) > 1
    if args.at is not None and args.n is not None:
        raise BoardError("--at and --n cannot be used together; --at draws one moment")
    n = args.n if args.n is not None else (1 if several or args.at is not None else 12)
    if n < 1 or n > 48:
        raise BoardError("--n must be between 1 and 48")
    if args.tile_width is not None and (args.tile_width < 160 or args.tile_width > 1920):
        raise BoardError("--tile-width must be between 160 and 1920")
    if args.at is not None and not rng["from"] <= args.at <= rng["to"]:
        raise BoardError(f"--at {args.at:g} is outside the range of the film, {rng['from']:g} to "
                         f"{rng['to']:g} (in the unit of the sync quantity)")
    bare = args.at is not None and not several
    for rec in sources.values():
        rec.pop("film", None)
    params = {"_storyboard_src": str(Path(args.storyboard).expanduser().resolve()), "n": n,
              "tile_width": args.tile_width or (b["size"][0] if bare else 800), "at": args.at,
              "bare": bare,
              "warnings": rng.pop("sparse"),
              "sources": _source_params(sources), "tau": rng, "copy_to": copy_to,
              "_sources": sources, "_themes": chosen}
    args.np = None
    result = simrun.run_calculation(KIT, "preview", params, args)
    return simrun.result_exit_code(result)


def cmd_export_manim(args) -> int:
    copy_to = check_target(args.output, "dir")
    rec = resolve_source(args.source)
    f = rec.pop("film")
    if f.kind != "field":
        raise BoardError(f"export-manim works for kind 'field' only; {rec['film_dir']} is of kind {f.kind!r}")
    problems = f.files_ok()
    if problems:
        raise BoardError("; ".join(problems))
    if "t" not in f.header:
        raise BoardError(f"{rec['film_dir']}/frames.csv has no column t; it has: {', '.join(f.header)}")
    f.sync_values("t")                     # numbers, finite, not decreasing
    if args.slow and not args.slow[0] < args.slow[1]:
        raise BoardError("--slow A B needs A < B")
    raw = rec.get("run") or Path(rec["film_dir"]).parent.name
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", raw).strip("._") or "film"
    params = {"film_dir": rec["film_dir"], "name": name, "slow": args.slow, "curve": args.curve,
              "sources": _source_params({rec["spec"]: rec}), "copy_to": copy_to,
              "_sources": {rec["spec"]: rec}}
    args.np = None
    result = simrun.run_calculation(KIT, "export-manim", params, args)
    return simrun.result_exit_code(result)


def cmd_demo(args) -> int:
    args.np = None
    result = simrun.run_calculation(KIT, "demo", {}, args)
    return simrun.result_exit_code(result)


RUN_ENTRIES = ("film", simrun.JOB_FILE, simrun.RESULT_FILE, simrun.STATUS_FILE, simrun.SIMRUN_FILE,
               simrun.INPUTS_DIR, simrun.TMP_DIR)


def _remove_entries(folder: Path, names) -> None:
    for name in names:
        p = folder / name
        if p.is_dir() and not p.is_symlink():
            shutil.rmtree(p)
        elif p.exists() or p.is_symlink():
            p.unlink()


def cmd_import_video(args) -> int:
    try:
        return _import_video(args)
    except video.VideoError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def _import_video(args) -> int:
    src = Path(args.input).expanduser()
    if not src.is_file():
        raise video.VideoError(f"IN {args.input}: no such file")
    fps = args.capture_fps
    if not (math.isfinite(fps) and fps > 0):
        raise video.VideoError(f"--capture-fps {fps:g}: must be a number above 0")
    for opt, value in (("--start", args.start), ("--end", args.end)):
        if value is not None and not (math.isfinite(value) and value >= 0):
            raise video.VideoError(f"{opt} {value:g}: must be seconds at or after the first frame (>= 0)")
    if args.start is not None and args.end is not None and args.end <= args.start:
        raise video.VideoError(f"--end {args.end:g}: must be after --start {args.start:g}")
    if args.every < 1:
        raise video.VideoError(f"--every {args.every}: must be 1 or more")
    if args.t0 is not None and not math.isfinite(args.t0):
        raise video.VideoError(f"--t0 {args.t0}: must be a finite number of seconds")
    if args.film_clock_curves and not args.curves:
        raise video.VideoError("--film-clock-curves: needs --curves")
    crop = video.parse_crop(args.crop) if args.crop else None
    curves = video.read_curves(Path(args.curves).expanduser()) if args.curves else None
    out = Path(args.output).expanduser().resolve()
    reason = simrun.sync_reason(out)
    if reason:
        raise video.VideoError(f"-o {args.output}: {out} is in a synced folder ({reason}). Like every "
                               f"simrun run folder, RUN_DIR must lie outside synced folders; choose for "
                               f"example {KIT.runs_root() / out.name}")
    try:
        simrun.check_name(out.name, "run folder name")
    except simrun.SimrunError as exc:
        raise video.VideoError(f"-o {args.output}: {exc}") from None
    if out.exists() and not out.is_dir():
        raise video.VideoError(f"-o {args.output}: {out} is a file")
    if out.is_dir() and any(out.iterdir()) and not args.force:
        raise video.VideoError(f"-o {args.output}: {out} exists and is not empty; pass --force to "
                               f"replace its film/ and run files")
    ffmpeg, ffprobe = find_tool("ffmpeg"), find_tool("ffprobe")
    if not _usable_tool(ffmpeg) or not _usable_tool(ffprobe):
        raise BoardError("import-video needs ffmpeg and ffprobe (sudo apt install ffmpeg, or set "
                         "SIMFILM_FFMPEG and SIMFILM_FFPROBE to working programs)")
    try:
        info = video.probe(ffprobe, src)
    except OSError as exc:
        raise BoardError(f"import-video cannot run ffprobe ({ffprobe}): {exc}") from None
    p = video.plan(info["frames_in_file"], fps, args.start, args.end, args.every, args.t0, args.t0_frame)
    if crop and (crop[0] + crop[2] > info["width"] or crop[1] + crop[3] > info["height"]):
        raise video.VideoError(f"--crop {args.crop}: the picture is {info['width']} x {info['height']} "
                               f"pixels; X + W and Y + H must stay inside it")
    width, height = (crop[0], crop[1]) if crop else (info["width"], info["height"])
    v = {"source": src.name, "capture_fps": fps, "container_fps": info["container_fps"],
         "frames_in_file": info["frames_in_file"], "rotation": info["rotation"],
         "first_frame": p["first_frame"], "last_frame": p["last_frame"], "every": p["every"],
         "frames": len(p["kept"]), "crop": crop, "width": width, "height": height,
         "start": args.start, "end": args.end, "t0": p["t0"], "t0_frame": p["t0_frame"],
         "t_first": video.frame_time(p["kept"][0], fps, p), "t_last": video.frame_time(p["kept"][-1], fps, p),
         "curves": Path(args.curves).name if args.curves else None}
    if args.film_clock_curves:
        v["film_clock_curves"] = True

    if args.force and out.is_dir():
        _remove_entries(out, RUN_ENTRIES)
    made_out = not out.exists()
    out.mkdir(parents=True, exist_ok=True)
    try:
        (out / simrun.INPUTS_DIR).mkdir()
        (out / simrun.TMP_DIR).mkdir()
        shutil.copy2(SCRIPT_DIR / simrun.SIMRUN_FILE, out / simrun.SIMRUN_FILE)
        build = out / simrun.TMP_DIR / "film"
        build.mkdir()
        print(f"decoding {src.name}: {info['frames_in_file']} frames, keeping {v['frames']} ...", file=sys.stderr)
        try:
            written = video.extract(ffmpeg, src, build, p, crop)
        except (OSError, RuntimeError) as exc:
            raise BoardError(f"import-video: ffmpeg ({ffmpeg}) failed: {exc}") from None
        files = [f"frame_{i:05d}.png" for i in range(len(p["kept"]))]
        if written != len(files) or not all((build / name).is_file() for name in files):
            raise simrun.SimrunError(f"ffmpeg wrote {written} frames of {src.name}; {len(files)} were expected")
        video.write_film(build, out.name, src.name, fps, p, files, curves, args.film_clock_curves)
        os.replace(build, out / "film")
        host = simrun.host_settings(KIT, None)
        job = {"kit": KIT.name, "kit_version": KIT.version, "simrun": simrun.SIMRUN_VERSION,
               "calculation": "import-video", "run": out.name, "created": simrun.now_iso(),
               "host": "local", "host_settings": host, "hostname": host["hostname"],
               "prepared_on": host["hostname"], "np": 1,
               "params": {"video": v}, "inputs": [], "parents": [], "seed": None,
               "argv": [str(a) for a in sys.argv], "steps": [], "engines": {}}
        simrun.write_json(out / simrun.JOB_FILE, job)
        simrun.write_text(out / simrun.STATUS_FILE, "done\n")
        result = simrun.collect(KIT, out)
    except BaseException:
        _remove_entries(out, RUN_ENTRIES)
        if made_out:
            try:
                out.rmdir()
            except OSError:
                pass
        raise
    if args.json:
        print(json.dumps(result, indent=1, ensure_ascii=False))
    else:
        print(format_import_video(result))
    return simrun.result_exit_code(result)


def cmd_info(args) -> int:
    rec = resolve_source(args.source)
    info = rec["film"].info()
    info["source"] = rec["spec"]
    if args.json:
        print(json.dumps(info, indent=1, ensure_ascii=False))
        return 0
    print(f"{info['source']}")
    print(f"  film folder: {info['film_dir']}")
    print(f"  kind {info['kind']}, {info['frames']} frames, title {info.get('title')!r}, "
          f"kit {info.get('kit')}, unit_t {info.get('unit_t')!r}, sync_default {info.get('sync_default')!r}")
    print(f"  size: {info.get('size')}")
    for key in ("note", "curve_default", "field_values"):
        if info.get(key) is not None:
            print(f"  {key}: {info[key]}")
    for name, c in info["columns"].items():
        label = f"  ({c.get('label')}{', ' + c['unit'] if c.get('unit') else ''})" if c.get("label") else ""
        print(f"  frames.csv {name}: {c['min']:g} .. {c['max']:g}{label}")
    if info.get("curves"):
        cols = ", ".join(f"{k} {v['min']:g}..{v['max']:g}" for k, v in info["curves"]["columns"].items())
        print(f"  curves.csv ({info['curves']['rows']} rows): {cols}")
    for text in info.get("left_out") or []:
        print(f"  left out: {text}")
    for p in info["problems"]:
        print(f"  problem: {p}")
    return 1 if info["problems"] else 0


def cmd_setup_venv(args) -> int:
    """Create the tool-owned venv with the python running this command and install the engine packages."""
    target = venv_dir()
    if args.force and target.exists():
        print(f"removing {target}")
        shutil.rmtree(target)
    if not venv_python().is_file():
        print(f"creating {target}")
        target.parent.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run([sys.executable, "-m", "venv", str(target)])
        if proc.returncode != 0 or not venv_python().is_file():
            print(f"error: could not create the venv at {target} with {sys.executable}", file=sys.stderr)
            return 1
    print(f"installing numpy, matplotlib and Pillow from {ENGINE_REQUIREMENTS.name}")
    proc = subprocess.run([str(venv_python()), "-m", "pip", "install", "-r", str(ENGINE_REQUIREMENTS)])
    if proc.returncode != 0:
        print(f"error: pip could not install the engine packages into {target}", file=sys.stderr)
        return 1
    check = simrun.probe_engine(KIT, "film-python")
    if os.environ.get("SIMFILM_PYTHON"):
        print(f"note: SIMFILM_PYTHON is set and takes precedence over {target}")
    print(f"engine: {'ok' if check['ok'] else 'NOT OK'} ({check['output'].strip()})")
    return 0 if check["ok"] or os.environ.get("SIMFILM_PYTHON") else 1


def cmd_doctor(args) -> int:
    report = {}
    ffmpeg, ffprobe = find_tool("ffmpeg"), find_tool("ffprobe")
    report["ffmpeg"] = {"path": ffmpeg, "version": None, "libx264": False, "libvpx_vp9": False}
    if ffmpeg:
        try:
            ver = subprocess.run([ffmpeg, "-hide_banner", "-version"], capture_output=True, text=True,
                                 timeout=30).stdout.splitlines()
            enc = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True,
                                 timeout=30).stdout
            report["ffmpeg"].update(version=ver[0] if ver else None,
                                    libx264=bool(re.search(r"\blibx264\b", enc)),
                                    libvpx_vp9=bool(re.search(rf"\b{formats.VP9_ENCODER}\b", enc)))
        except (OSError, subprocess.TimeoutExpired) as exc:
            report["ffmpeg"]["error"] = str(exc)
    report["ffprobe"] = {"path": ffprobe}
    report["engine"] = simrun.probe_engine(KIT, "film-python")
    report["engine"]["source"] = engine_source()[1]
    report["disk"] = simrun.free_space(KIT)
    report["runs"] = str(KIT.runs_root())
    own = [t for t in themes.list_themes() if t["origin"] != "built-in"]
    report["themes"] = {"folder": str(themes.folder()), "own": len(own),
                        "broken": [t["name"] for t in own if t["error"]]}
    report["skill"] = {"status": _skill_status(), "file": str(SKILL_FILE)}
    ok = bool(ffmpeg and ffprobe and report["ffmpeg"]["libx264"] and report["engine"]["ok"]
              and report["disk"]["ok"])
    report["ok"] = ok
    if args.json:
        print(json.dumps(report, indent=1))
        return 0 if ok else 1
    f = report["ffmpeg"]
    print(f"ffmpeg:   {f['path'] or 'missing (sudo apt install ffmpeg)'}"
          + (f", {f['version']}" if f.get("version") else ""))
    print(f"libx264:  {'yes' if f['libx264'] else 'NO - render needs the libx264 encoder'}")
    print(f"{formats.VP9_ENCODER}: {'yes' if f['libvpx_vp9'] else 'no (optional: only -o film.webm needs it)'}")
    print(f"ffprobe:  {ffprobe or 'missing'}")
    e = report["engine"]
    if e["source"]:
        where = "SIMFILM_PYTHON" if e["source"] == "SIMFILM_PYTHON" else "tool-owned venv"
        print(f"engine:   film-python {'ok' if e['ok'] else 'NOT OK'}, from {where}: "
              f"{' '.join(e['cmd'] or [])} ({e['output'].strip()})")
        if not e["ok"]:
            print(f"          run {CMD} setup-venv to install numpy, matplotlib and Pillow")
    else:
        print(f"engine:   none found (SIMFILM_PYTHON is not set, {venv_dir()} does not exist). "
              f"Run: {CMD} setup-venv")
    d = report["disk"]
    note = "" if d["ok"] and not d["warn"] else (" - below the minimum, new runs are refused" if not d["ok"]
                                                 else f" - below {d['warn_gb']:g} GB")
    print(f"disk:     {d['free_gb']:.1f} GB free at {d['path']}{note}")
    print(f"runs:     {report['runs']}")
    t = report["themes"]
    print(f"themes:   {t['folder']}, {t['own']} own theme{'' if t['own'] == 1 else 's'}"
          + (f", broken: {', '.join(t['broken'])}" if t["broken"] else ""))
    print(f"skill:    {report['skill']['status']} ({SKILL_FILE})")
    return 0 if ok else 1


# ── skill and alias ─────────────────────────────────────────────────────────

LEGACY_SKILL_DIRS = [Path.home() / ".claude" / "skills" / "simfilm"]   # before 2026-12-20


def _prune_legacy_skill_dirs() -> None:
    """Remove the skill this tool installed under its old name, and only that one."""
    for old in LEGACY_SKILL_DIRS:
        skill = old / "SKILL.md"
        try:
            ours = skill.read_text(encoding="utf-8").startswith("---\nname: simfilm\n")
        except OSError:
            continue
        if ours:
            skill.unlink()
            try:
                old.rmdir()
            except OSError:
                pass
            print(f"Removed old skill: {old}")


def install_skill() -> None:
    _prune_legacy_skill_dirs()
    content = _skill_text()
    if SKILL_FILE.is_file() and SKILL_FILE.read_text(encoding="utf-8") == content:
        print(f"Skill current: {SKILL_FILE}")
        return
    SKILL_DIR.mkdir(parents=True, exist_ok=True)
    SKILL_FILE.write_text(content, encoding="utf-8")
    print(f"Installed skill: {SKILL_FILE}")


def uninstall_skill() -> None:
    try:
        SKILL_FILE.unlink()
    except FileNotFoundError:
        pass
    try:
        SKILL_DIR.rmdir()
    except OSError:
        pass
    print(f"Removed skill: {SKILL_DIR}")


def tool_installer():
    try:
        from cli_tools_kit import ToolInstaller, ToolMetadata  # lazy: only --install/--remove need it
    except ImportError:
        print("cli-tools-kit is not importable by this interpreter. "
              "Run: pip install -r requirements.txt", file=sys.stderr)
        return None
    import dataclasses
    # skill_name is advertise-only; keep whatever fields this cli-tools-kit version knows.
    known = {f.name for f in dataclasses.fields(ToolMetadata)}
    meta = ToolMetadata(**{k: v for k, v in METADATA.items() if k in known})
    return ToolInstaller(script_path=str(SCRIPT_PATH), metadata=meta)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="simfilm-kit", description=__doc__.split("\n\n")[0])
    parser.add_argument("--install", action="store_true", help="install the simfilm-kit alias and the skill")
    parser.add_argument("--remove", action="store_true", help="remove the alias and the skill")
    parser.add_argument("--install-skill", action="store_true", help="register the Claude Code skill")
    parser.add_argument("--uninstall-skill", action="store_true", help="remove the Claude Code skill")
    parser.add_argument("--print-skill", action="store_true", help="print the skill text; installs nothing")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("new", help="write a storyboard with one panel per source")
    p.add_argument("sources", nargs="+", metavar="SRC", help="KIT:RUN[/SUB], a run folder or a film folder")
    p.add_argument("-o", "--output", required=True, help="storyboard JSON to write; the name must end in .json")
    p.add_argument("--sync", help="sync quantity: t or a frames.csv column (default: the first "
                                  "source's sync_default)")
    p.add_argument("--title", help="film title")
    p.add_argument("--force", action="store_true", help="replace an existing storyboard file")
    p.add_argument("--mixed-units", action="store_true",
                   help="allow sources whose sync quantity has different units (the readout then "
                        "shows no unit)")
    p.add_argument("--lang", choices=board.LANGS,
                   help="language of the film: de (default; decimal comma, end note \"Ende des Laufs\") "
                        "or en")
    p.add_argument("--size", type=_size_arg, metavar="SIZE",
                   help=f"size of the film: {board.size_names()} (default: wide, 1920 x 1080). With a "
                        f"storyboard instead of sources (new board.json --size portrait -o other.json) "
                        f"the copy has this size and new panel places; everything else is copied")
    p.add_argument("--theme", metavar="T",
                   help="theme of the film: a name (light, dark, contrast, or a file NAME.json in the "
                        "theme folder), a .json file, or several joined by commas, later ones on top "
                        "(default: dark). A file alone gives a light film; add dark first for a dark "
                        "one: dark,lab.json")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_new)

    p = sub.add_parser("render", help="render a storyboard as an MP4, GIF or WebM; or convert a finished run")
    p.add_argument("storyboard", help="the storyboard JSON, or a finished render run (render-3, simfilm:last, "
                                      "a run folder) to convert its film with -o FILE.gif or FILE.webm")
    p.add_argument("--draft", action="store_true", help="short side 480 at 15 fps instead of the storyboard size (854 x 480 for a wide film)")
    p.add_argument("-o", "--output", help="also write the film here: a name ending in .mp4 (a copy of film.mp4), "
                                         ".gif (720 px box, 12 fps) or .webm, or an existing folder (MP4). "
                                         "With a finished run as the argument: only .gif or .webm, no rendering")
    p.add_argument("--theme", metavar="T",
                   help="draw with this theme on top of the storyboard's own (a name, a .json file, "
                        "or names joined by commas)")
    p.add_argument("--json", action="store_true")
    simrun.add_run_options(p, KIT)
    for action in p._actions:
        if action.dest == "np":
            action.help = "parallel chunk workers (default min(4, cores/2))"
        if action.dest == "detach":
            action.help = DETACH_HELP
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("preview", help="contact sheet of equally spaced moments")
    p.add_argument("storyboard")
    p.add_argument("-o", "--output", required=True, help="PNG to write; the name must end in .png (or be an existing folder)")
    p.add_argument("--n", type=int, default=None,
                   help="number of moments per theme (default 12; 1 with several --theme; one moment "
                        "is taken at two thirds of the film)")
    p.add_argument("--tile-width", type=int, default=None,
                   help="width of one tile in pixels (default 800; with --at the storyboard width)")
    p.add_argument("--theme", metavar="T", action="append",
                   help="draw with this theme on top of the storyboard's own; give it several "
                        "times for one block of tiles per theme")
    p.add_argument("--at", type=float, metavar="T",
                   help="one frame at this value of the sync quantity, without label or border")
    p.add_argument("--name", help="run folder name")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_preview)

    p = sub.add_parser("themes", help="list the themes, or show one with its colours and contrast")
    p.add_argument("theme", nargs="?", metavar="T",
                   help="a name, a .json file, or several joined by commas; without it: the list")
    p.add_argument("--json", action="store_true",
                   help="the list as JSON; for one theme the full theme, which loads again as a file")
    p.set_defaults(func=cmd_themes)

    p = sub.add_parser("export-manim", help="npz with the keys of manim-kit's sim template (kind field)")
    p.add_argument("source", metavar="SRC")
    p.add_argument("-o", "--output", required=True, help="folder for <run>.npz")
    p.add_argument("--slow", type=float, nargs=2, metavar=("A", "B"),
                   help="slow-motion window in t (default: the middle 30 %%)")
    p.add_argument("--curve", help="column for curve_y (default: the first column after t in curves.csv)")
    p.add_argument("--name", help="run folder name")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_export_manim)

    p = sub.add_parser("demo", help="write three synthetic film sources (profile, field, frames)")
    p.add_argument("--name", help="run folder name")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser(
        "import-video", help="a measured (slow-motion) video as a run folder with a film/ of kind frames",
        description="Split a measured video into RUN_DIR/film/ (kind frames: frame_*.png, frames.csv, "
                    "meta.json) plus job.json, STATUS and result.json with the output role film_dir, so "
                    "RUN_DIR is a source for new/info/render and a parent for --from. Every decoded frame "
                    "counts, in decode order, whatever its container timestamp is (ffmpeg -fps_mode "
                    "passthrough, so a variable frame rate file neither drops nor duplicates frames). "
                    "Frame n of the file has the real time n / capture_fps; the frame rate stored in the "
                    "file is not used. --start, --end and --t0 are seconds on that clock (not player "
                    "time). t in frames.csv is that time minus t0, so it can be negative before the "
                    "event. Needs ffmpeg 5.1 or newer and ffprobe (SIMFILM_FFMPEG, SIMFILM_FFPROBE), no "
                    "engine python. Bad input exits 2.")
    p.add_argument("input", metavar="IN", help="the video file (mp4, mov, mkv, ...)")
    p.add_argument("--capture-fps", type=float, required=True, metavar="FPS",
                   help="frames per second at capture (e.g. 240 for a phone slow-motion clip that "
                        "plays at 30 fps)")
    p.add_argument("--start", type=float, metavar="S",
                   help="first kept frame: the first at or after S seconds of real time from frame 0")
    p.add_argument("--end", type=float, metavar="S",
                   help="last kept frame: the last at or before S seconds of real time from frame 0")
    p.add_argument("--every", type=int, default=1, metavar="N",
                   help="keep every Nth frame of the range, from the first; t stays the real time "
                        "of each kept frame (default 1)")
    p.add_argument("--crop", metavar="W:H:X:Y", help=f"cut out a rectangle: {video.CROP_HELP}")
    zero = p.add_mutually_exclusive_group()
    zero.add_argument("--t0", type=float, metavar="S",
                      help="real time in seconds (from frame 0) that becomes t = 0, e.g. the impact")
    zero.add_argument("--t0-frame", type=int, metavar="N",
                      help="frame number in the file (from 0, every frame counted) that becomes t = 0")
    p.add_argument("--curves", metavar="CSV",
                   help="copy a csv with a first column t (seconds from the first frame of IN, real "
                        "time, not decreasing) into film/curves.csv; t0 is subtracted from t (unless "
                        "--film-clock-curves), the other "
                        "columns are copied as they are (put the unit in each name: x_mm, v_m_s)")
    p.add_argument("--film-clock-curves", action="store_true",
                   help="the t of --curves is already on the film's clock (t = 0 where --t0 or "
                        "--t0-frame puts it): copy t unchanged instead of subtracting t0")
    p.add_argument("-o", "--output", required=True, metavar="RUN_DIR",
                   help="run folder to write; it must lie outside synced folders. Inside "
                        "~/simfilm/runs/ it is also found as simfilm:NAME")
    p.add_argument("--force", action="store_true",
                   help="write into a non-empty RUN_DIR: replaces film/, job.json, result.json, STATUS, "
                        "simrun.py, inputs/ and tmp/; other files stay")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_import_video)

    p = sub.add_parser("info", help="what a film folder holds")
    p.add_argument("source", metavar="SRC")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_info)

    p = sub.add_parser("doctor", help="ffmpeg, the engine python and where it came from, free disk")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("setup-venv", help="create the engine venv (numpy, matplotlib, Pillow) in "
                                          "~/.local/share/simfilm/venv")
    p.add_argument("--force", action="store_true", help="remove an existing venv first")
    p.set_defaults(func=cmd_setup_venv)

    simrun.add_run_commands(KIT, sub)
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.print_skill:
        sys.stdout.write(_skill_text())
        return 0
    if args.install:
        installer = tool_installer()
        if installer is None:
            return 1
        installer.install()
        install_skill()
        return 0
    if args.remove:
        installer = tool_installer()
        if installer is None:
            return 1
        installer.remove()
        uninstall_skill()
        return 0
    if args.install_skill:
        install_skill()
        return 0
    if args.uninstall_skill:
        uninstall_skill()
        return 0
    if not args.command:
        parser.print_help()
        return 0
    problem = output_ending_problem(args.command, getattr(args, "output", None))
    if problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    try:
        return simrun.dispatch(args)
    except UsageError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except BoardError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())
