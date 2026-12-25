# simfilm-kit

`simfilm-kit` (alias = skill name, capability `animate`; called `simfilm` until 2026-12-20, data paths and `SIMFILM_*` keep that name) makes videos from simulation runs:
several runs side by side, images and curves kept in step through one named quantity
(time, strain, ...). It reads the `film/` folders that meso-kit, lammps-kit (`render
--frames`) and em-kit write. Contract of the `film/` folder: `docs/film.md` in the
simrun repository (`docs/common.md` only links to it).

## Files

| File | Runs under | Content |
|---|---|---|
| `main.py` | any python 3.9+, stdlib only | CLI, `--advertise` guard first, skill text, source resolution, simrun calculations, `stage_themes` (copies theme font and logo files into the run) |
| `board.py` | both sides, stdlib only | storyboard validation, τ mapping, frame choice, film-folder reader, `new` layout |
| `video.py` | kit side, stdlib only | `import-video`: ffprobe, frame plan, ffmpeg decode, frames.csv/meta.json/curves.csv |
| `themes.py` | both sides, stdlib only (a worker file, staged with the run) | built-in themes, lookup, merge, validation, contrast checks, byte checks of font and logo files |
| `film.py` | engine | matplotlib composer (one figure, artists updated per frame), contact sheet |
| `worker.py` | engine | jobs `render`, `preview`, `export-manim`, `demo` in a run folder |
| `formats.py` | both sides, stdlib only (a worker file) | GIF and WebM from `film.mp4`: sizes, ffmpeg commands, checks, temporary files |
| `demo.py` | engine | three synthetic sources: diffusing profile, coarsening field, tensile PNG frames |
| `simrun.py` | both | same bytes as `simrun.py` in the simrun repository; never edit |
| `docs/readme_*`, `docs/gif-recipe.md` | | README pictures, their storyboards and the commands that made them |
| `data/demo-storyboard.json` | | example storyboard on the demo sources |

Version: `KIT_VERSION` in `main.py`. The changes of each version are in `docs/themes.md`
(`## Changed in X`). The skill description is at the limit of 1536 characters: a new phrase
needs room, and no phrase is cut without asking.

## What a new host needs

- Engine python (numpy, matplotlib, Pillow; DejaVu Sans, which matplotlib ships; Python 3.10
  or newer). Order: the python in `SIMFILM_PYTHON`, else `~/.local/share/simfilm/venv/bin/python`,
  else an error that names `simfilm-kit setup-venv`. `setup-venv` creates that venv with the python
  it runs under and installs `requirements-engine.txt` (lower bounds = tested versions). The
  test suite passes without the venv; the tests that need the engine skip.
- `ffmpeg`/`ffprobe` with `libx264`, and `libvpx-vp9` for `-o film.webm` only (`doctor` reports it as optional; override `SIMFILM_FFMPEG`/`SIMFILM_FFPROBE`); only
  `render` and `import-video` need them (`import-video`: ffmpeg 5.1 or newer for
  `-fps_mode`, no engine python). `doctor` checks all of this and says which engine it found.

## Contracts

- Runs: `~/simfilm/runs/<calc>-N/` (env `SIMFILM_RUNS`), handled by simrun. `render`,
  `preview`, `export-manim` and `demo` write a run; `import-video` writes the run folder
  given by `-o`; `new` and `info` only read.
- Sources are read in place, never copied. Each is recorded in `job.json` `parents` with
  `film_dir`, `frames_csv_sha256`, and `result_sha256` when the source is a run. The
  worker refuses a source whose `frames.csv` changed after prepare.
- Source specs: `KIT:RUN`, `KIT:RUN/SUB` (sub folder of a run), `KIT:last/SUB` (newest
  done run with that sub folder), a run folder or a film folder. In a run folder the film
  folder is the `film_dir` output of result.json, else `film/`, else the only film folder
  below it.
- Storyboard version 1 as in the brief, plus these additions: `label` in `field` (colour
  bar text), `legend` in `profile`, `yscale`, `xlim`, `ylim`, `series` in `curve` (more
  sources in one curve panel), `label`, `marker`, `legend_loc` in `curve`, `legend_loc` in
  `profile`, `at`, `series`, `x_range` in a guide, top-level `end_note`, `lang`, `readout`,
  `sync.mixed_units`. Unknown fields
  are refused with their name. `field.cmap` (and a meta.json `cmap`) must be a colour map name
  that exists in matplotlib 3.10 and later (`board.CMAPS`, also with `_r`). `okabe_ito`, new in
  3.11, is left out because `requirements-engine.txt` allows 3.10.
- Units: the sync column's unit per source is meta.json `columns[q].unit`, for `t` also
  `unit_t`. Two different non-empty units are refused (the message lists each source with
  its unit) unless `sync.mixed_units` is true (`new --mixed-units`); then the τ readout
  shows no unit. A source without a unit next to one with a unit gives a warning.
- Look: a storyboard names a `theme` (built-in `light`, `dark`, `contrast`, or a JSON file, or a
  list merged left to right over `light`). `new` writes `dark`; a storyboard without the key is
  light. In a wide film its layout, text sizes and line widths are those of 0.1.0 (a film with width / height below 1.25 changed in 0.3.0), but the curve colours changed in 0.2.0
  (unless the storyboard sets the old `series_colors`), and a `best` legend may move when it covered an end
  marker or a guide label. No test compares with 0.1.0 output. `film.py` draws every
  colour, text size, line width and margin from the theme: a new drawn element takes them from
  there and has no colour or size of its own. The resolved theme is staged into the run as
  `inputs/theme*.json` with a sha256 in `params.theme`, which also holds the sha256 of the staged font and logo files; a changed theme, font or logo is refused on resume.
  Reader: `docs/themes.md`. Font files are not shipped (a theme names a file); the README picture
  gets them from `docs/make_theme_sources.py`.
- Field rows: row 0 of `field[k]` is y0, drawn at the bottom (matches meso-kit's `extent`).
- Text is drawn plain (`parse_math=False`). A too long panel label is cut with "…".
- τ mapping: output frame n of N shows τ at fraction n / (N − 1), so the first frame shows
  `from` and the last `to`. Segment i spans from the previous `until` to its own and takes
  `share` of the duration; the rest of the range takes the rest. Captions use τ.
- Default range: from the smallest first value to the largest last value over all panels.
  A source that ends earlier holds its last frame and shows `end_note` (default
  `board.END_NOTES[lang]`). `lang` de: decimal comma in readout, axes and colour bars.
- curves.csv (`docs/film.md` of simrun): first column `t`; empty cell = NaN, not drawn. A sync
  column only frames.csv has is interpolated over `t` (`Film.curve_columns`). meta.json
  `curve_default` picks `new`'s y, `field_values` turns off blending and gives a colour bar
  of one patch per value, `note` is shown by `info`. `new`: profile ylim from meta
  vmin/vmax, legend "outside" when profile.npy leaves them; `log10_<c>`: curve against `<c>`.
- Readout: `board.readout_plan`: "snapshot" (default when all image panels share frame
  times and none blends) or "tau"; `log10_<c>` shows `<c>` (10^τ, 3 significant digits).
  One format per film. Curve marker: at the snapshot of an image panel of the same source.
- Frame choice: the last snapshot with sync value <= τ; `interpolate` (default true) blends.
- Ranges: data plus 5 % (multiplicative on log axes), set once at build time. Field colour
  range: storyboard, meta.json, data. Axis labels: meta.json `columns`, else a unit suffix.
- Layout: the short side of the figure is always 10.8 in and dpi = short side / 10.8
  (`board.fig_geometry`), so draft and final share one layout. A wide film (width / height >=
  1.25) is 10.8 in high; its pixels are the same as before square and portrait existed. `new`
  keeps the top 8.5 % for title and τ readout and the bottom 8 % for captions and footer; it
  fits image rects to the aspect (one row if each curve keeps 30 % of the width, else images
  above curves). The title shrinks to 20 pt beside the widest readout, then is cut. Captions: one
  line at 22 pt, else two lines, shrinking to 16 pt, then cut; the footer shrinks to 11 pt, then is
  cut (measured once at build time). Panels in one row get one label band (`extra_top`). Guides
  (lw 1.2, darker shade, gaps 9.6 pt) are clipped to the axis limits; labels take the end side
  covering fewest curves. In a stacked film, when the best of the four end places covers
  something, more places along the guide (middle, start, quarters; above and below; centred,
  starting or ending at the anchor) compete by the same measure. The other guides count as
  curves. A place on an end marker, under a fixed legend or on a label already placed counts as
  covered (`CurvePanel._label_guides`); a wide film never gets any of this.
- Sizes: `board.SIZE_NAMES` (wide, 16:9, square, 1:1, 4:5, portrait, 9:16), `parse_size` for names
  and `WxH` (even, 64 to 7680). A string `size` in a storyboard is replaced by its pixels in
  `validate`. `draft_size`: short side 480, the long side by the rounding rule (405 gives 406).
- Stacked shapes (width / height < 1.25: square, 4:5, portrait): two-line header (title over the
  full width, readout under it on the left, a top-right logo level with the title), 1.25 in
  of room at the bottom (`BOTTOM_IN`, times the theme's margin factor), logo height from the short
  side. `board.stack_layout` places the panels: images on top in source order, curves and profiles
  below; 1 or 2 columns for each group; the arrangement with the largest smallest image wins,
  then the larger curves, then fewer columns. A text panel (note) has two layouts. First, a row of
  its own over the full width, above the others when the copied board had it above the highest
  panel that is not a text panel, else under them, and as high as its lines (`board.text_height`:
  the lines `TextPanel` breaks the body into at the theme's text size, plus room above and below,
  no upper limit). Second, when that does not fit: a cell in the rows of the curves and profiles
  (as before notes had rows), in a row high enough for the lines of its notes at the width of the
  cell. A curve is at least 3.4 in high, an image at least 2 in, else `new` raises "too many
  panels for this size" (exit 2). Free height (no curves or profiles): the images and the notes
  directly above or below them, or in cells below them, are centred as one block, each image row as high as its tallest
  fitted image (a colour bar at the side needs no room below), so the gap to a note is the normal
  one. A board with only notes starts at the top. An image cell shrinks to
  the drawn image (as `fit_rect` does for a wide film) and sits centred in its cell. The colour bar
  goes below a field when `image_geometry` gives an image 5 % larger (the rule of FieldPanel).
- `new BOARD.json --size S -o OUT.json` (copy): reads the raw JSON, resolves the image sources only for
  their aspect, writes `size` and the `rect` of every panel and nothing else. A copy into another folder is refused (exit 2) when the board has a relative path, because relative paths count from the storyboard's folder. `layout_shape` warns
  when a stacked board still has its panels where `fit_layout` puts them (top 0.085, bottom 0.92) or at the rects `new` gives the same panels on a wide film (small images are centred there).
- Render: the parent builds one composer for the layout warnings; each pool worker (spawn, not fork, because forked workers broke matplotlib 3.11 text rendering) builds its own; raw RGB into `libx264 -crf
  18 -pix_fmt yuv420p` in 5 s chunks (`SIMFILM_CHUNK_S`), up to `--np` workers, joined with
  `concat -c copy`. Resume keeps chunks with `.mp4` and matching `.json` note.
- `-o`: checked before the run folder is made; copied after collect (post_collect); a
  failed copy gives `copy_error` in result.json, the output stays in the run folder.
  Ending `.mp4`, `.gif` or `.webm` (any case). The worker writes `film.mp4`, then `film.gif`
  or `film.webm` next to it (`formats.py`): GIF in a 720 x 720 box with even sides, 12 fps,
  128 colours, no dither, two passes; WebM VP9 `-crf 36 -deadline realtime`, full size and
  rate (7 to 13 % smaller than the MP4 in three test films); `-threads 2`. Temporary files sit
  in the target's folder and go away on error. The
  target is replaced only after the checks passed. `render RUN -o x.gif` (a run name,
  `simfilm:last` or a run folder) converts the finished run's `film.mp4` without a new run;
  it exits 2 without `-o`, with a folder or `.mp4`, `--draft`, `--theme`, `--detach`, `--np`,
  `--name`, `--host` (the conversion runs here and at once), an unfinished run or a run that is
  not a render.
- import-video (inline calculation, `video.py`): writes the run folder named by `-o`, not one
  in the runs root. It holds what `simrun.resolve_run` and `find_film_dir` need: `job.json`
  (kit simfilm, calculation `import-video`, the keys of an inline run, `params.video`),
  `STATUS` `done`, `result.json` written by `simrun.collect` with `outputs.film_dir = "film"`,
  plus `simrun.py` and empty `inputs/` and `tmp/`. `collect RUN_DIR` reruns its checks;
  `resume` refuses (inline). `-o` in a synced folder (`simrun.sync_reason`) exits 2. Clock:
  frame n of the file (decode order, `-fps_mode passthrough` plus a `select` on `n`) has t
  = n / capture_fps − t0; `--start`/`--end` are inclusive on that clock; `--t0-frame` gives
  t0 = N / capture_fps. frames.csv `frame,t,source_frame,file`; meta.json has only contract
  fields (`note` says the sampling); source name, capture and container fps, frame range,
  every, crop and t0 are in result.json `video` (also `film_clock_curves: true`, only when that option was given). curves.csv: input t minus t0 (input t
  unchanged with `--film-clock-curves`), other cells copied as text. Bad input exits 2 (`video.VideoError`, message names the option); a
  non-empty `-o` needs `--force`, which replaces `film/` and the run files only.
- export-manim: `u` in [−0.6, 0.6] (symmetric about 0 when both signs, else min..max);
  `t_slow` default 35 % and 65 % of t; `curve_*` from curves.csv (`--curve`), else frames.csv,
  else the field mean; `solid` from mask.npy. Rows of `u` and `solid` are flipped for manim.

## Checks in result.json

- render: `frames_written` = fps × duration, `frames_in_file` (ffprobe -count_frames),
  `duration_s` within one frame, `width`, `height`, `fps`, `sources_complete`. With a GIF or
  WebM also `gif_`/`webm_` `frames`, `duration_s` (within 0.1 s of the MP4), `width`, `height`;
  for a GIF `gif_bytes` (warn above 10 MB). A failed conversion is the failed check `export`
  and keeps the MP4. `outputs` gets `gif` or `webm`, and an `export` block describes it.
- render and preview, status `warn` (exit code unchanged): `frames_per_s_ID` (< 5 source
  frames per film second in a segment), `scale_A_B` (fields of one `unit_xy` at px/unit
  differing > 10 %), `fill_ID` (drawing < 60 % of the rect), `title_cut`, `caption_cut_N`,
  `footer_cut`, `glyph_missing` (matplotlib's missing-glyph warnings during the build),
  `guide_hidden_ID_I`, `legend_covers_ID`, `caption_covers_N_ID`, `text_outside_ID` (the drawn text of a text panel leaves its rect, measured as `film.TextPanel.overflow`, at the storyboard size also for `--draft`). The look adds six:
  `theme_contrast_KEY`, `theme_series_contrast_ID_N`, `theme_reference_contrast_ID`,
  `logo_contrast`, `frames_white_ID`, `frames_dark_ID`. `layout_shape` (stacked size, wide panel
  places) comes with the size.
- import-video: `frames`, `files_ok`, `t_first`, `t_last` (within half a capture frame),
  `width`, `height`.
- preview: `tiles`. export-manim: `keys_match`, `u_min`, `u_max`, `t_slow_order`.
  demo: frames and file checks per source.

## Speed (indicative, other jobs were running)

- Demo storyboard, 20 s, 4 workers, load 7: draft 854 × 480 at 15 fps in 7 to 12 s wall;
  final 1920 × 1080 at 30 fps in 31 to 35 s. About 0.17 s per 1080p frame per worker;
  contact sheet of 12 moments about 2 s.

## Limits

- One size and fps per film (`--draft` overrides); at most 20 000 frames, 120 fps, even sizes.
- Sync columns hold numbers that do not decrease; empty cells at the start leave those
  frames out (`new` prints a note, `info` a "left out" line). export-manim needs a strictly
  increasing `t`. A damaged or truncated .npy is reported by `info` and refused.
- The demo sources use three time units (s, none, ps); the demo `new` passes `--mixed-units`.

## Tests

```
python3 -m pytest -q -p no:cacheprovider
SIMFILM_SLOW=1 python3 -m pytest -q    # 20 s final render, every skill command literally
```

Default suite: offline, about 10 s without the venv, about 5 min with it (on a busy 6-core host). Without numpy,
matplotlib or Pillow, or without an engine python, the tests that need them skip. ffmpeg
tests skip without ffmpeg. Tests set `SIMFILM_RUNS` to `tmp_path` and
`SIMFILM_MIN_FREE_GB=0`; the setup-venv tests replace `subprocess.run` with a fake.
