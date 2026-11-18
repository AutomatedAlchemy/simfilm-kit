#!/usr/bin/env python3
"""simfilm: videos from simulation runs, several runs side by side, kept in step through
one named quantity (time, strain, ...).

It reads the film/ folders that the kits write (frames.csv plus PNG frames, a field.npy
or a profile.npy, optional curves.csv), takes a storyboard (JSON) and renders an MP4 with
matplotlib and ffmpeg. Every render, preview and export is a run folder in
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
KIT_VERSION = "0.1.0"
SKILL_NAME = "simfilm"
SKILL_DIR = Path.home() / ".claude" / "skills" / SKILL_NAME
SKILL_FILE = SKILL_DIR / "SKILL.md"
ENGINE_REQUIREMENTS = SCRIPT_DIR / "requirements-engine.txt"

METADATA = {
    "name": "simfilm",
    "capability": "animate",
    "domain": "simulation",
    "desktop_file": "simfilm.desktop",
    "icon": "video-x-generic",
    "desc": "Videos from simulation runs: several runs side by side, images and curves kept in step "
            "through one named quantity (time, strain); storyboard JSON, contact sheets, MP4 via ffmpeg, "
            "export for manim-kit's sim template.",
    "terminal": True,
    "args": [],
    "tags": ["CLI"],
    "alias": "simfilm",
    "skill_name": SKILL_NAME,
}

CMD = "simfilm"

SKILL_MD_CONTENT = f'''---
name: {SKILL_NAME}
description: Make videos from simulation runs with simfilm — several runs side by side (atom images, fields, concentration profiles, diffraction images) with their curves, all kept in step through one named quantity such as time or strain; write a storyboard (JSON) from runs of meso-kit, lammps-kit or em-kit, render it as an MP4 (draft 480p or final 1080p), look at a contact sheet of the film without playing it, inspect a film/ folder, or export a field run for manim-kit's sim template. Use when the user asks "make a video of these runs", "put the two diffusion runs side by side", "film of the tensile test with the stress-strain curve", "render the storyboard", "show me a contact sheet of the film", "export this run for manim", "what is in this film folder"; German "mach ein Video aus den Läufen", "Film aus dem Drehbuch", "die beiden Läufe nebeneinander", "Zugversuch als Video mit Spannungs-Dehnungs-Kurve", "Kontaktbogen vom Film", "Drehbuch rendern". NOT for running the simulations themselves (meso-kit, lammps-kit, em-kit, atoms-kit), NOT for Manim scenes (manim-kit), NOT for generated or AI video (video-gen, storyreel), NOT for audio or narration.
---

# simfilm: videos from simulation runs

Commands are shown as the `simfilm` alias (`python3 main.py` in the kit folder where the alias
is not loaded). The engine python for render and preview is the python in `SIMFILM_PYTHON`, else
the venv at `~/.local/share/simfilm/venv`; when `doctor` finds neither, run `simfilm setup-venv`
once. Render, preview, export-manim and demo each write a run folder in
`~/simfilm/runs/` (env `SIMFILM_RUNS`); `new` and `info` only read.

## Commands

```bash
{CMD} doctor                                    # ffmpeg with libx264, ffprobe, which engine python was found, free disk
{CMD} demo                                      # three synthetic sources: diffusion, coarsening, tensile
{CMD} info simfilm:last/tensile                 # kind, frames, columns with ranges, size
{CMD} new simfilm:last/diffusion simfilm:last/coarsening simfilm:last/tensile -o demo-board.json --sync t --mixed-units --title "simfilm demo"   # demo runs use s, no unit, ps
{CMD} preview demo-board.json -o demo-sheet.png --n 12   # contact sheet: 12 equally spaced moments
{CMD} render demo-board.json --draft -o demo-draft.mp4   # 854 x 480, 15 fps
{CMD} render demo-board.json -o demo.mp4                 # 1920 x 1080, 30 fps, libx264 -crf 18
{CMD} export-manim simfilm:last/coarsening -o manim-data  # manim-data/coarsening.npz for manim-kit's sim template
{CMD} runs                                      # run folders; also status, wait, cancel, resume, collect
```

`SRC` is `KIT:RUN` (`meso-kit:diffusion-3`, `lammps-kit:tensile-Cu-1`, `simfilm:last`), a run
folder, or a film folder. `KIT:RUN/SUB` picks a sub folder of a run, as for the three demo
sources; `KIT:last/SUB` is the newest finished run that has that sub folder. In a run
folder simfilm takes the `film_dir` output of its result.json, else `film/`, else the only
film folder below it. Sources are read in place and recorded as
parents with the sha256 of their frames.csv; a render refuses a source that changed.

`render` takes `--draft`, `-o OUT.mp4`, `--np N` (parallel workers, default up to 4),
`--name`, `--detach` (then `{CMD} wait RUN && {CMD} collect RUN`) and `--json`. The MP4 is
always `film.mp4` in the render's run folder; `-o` writes a copy of it there as well. A
cancelled render continues from its finished 5-second chunks: `{CMD} resume RUN`.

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
title does not fit beside the readout even at 20 pt (`title_cut`; a long title first
shrinks from 27 pt); caption N (index in `captions`, from 0) is cut (`caption_cut_N`); the
footer is cut (`footer_cut`); a character is not in the font DejaVu Sans and shows as an
empty box (`glyph_missing`, names the character); a guide lies wholly outside the axis
limits and is not drawn (`guide_hidden_ID_I`).

Captions and the footer are measured before drawing. In a 16:9 film (any size) a caption
line at 22 pt holds about 116 characters of German text. A longer caption is wrapped to
two lines at a space (about 235 characters); a longer one shrinks to 16 pt (about 320
characters); beyond that it is cut with "…". A line break written in the caption text is
kept. A two-line caption reaches 1.2 in (11 % of the height) above the bottom edge, so it
covers the lowest 0.35 in of panels that end at 92 %. The footer is one line: about 180
characters at 15 pt, then it shrinks to 11 pt (about 240 characters), then it is cut.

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
{{"version": 1, "lang": "de", "readout": "snapshot", "size": [1920, 1080], "fps": 30, "duration_s": 20, "title": "Explizit gegen implizit",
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
  complete curves). The legend appears when the panel has more than one series.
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

BoardError = board.BoardError
DETACH_HELP = f"start in the background; then {CMD} wait RUN && {CMD} collect RUN"
WORKER_FILES = ("worker.py", "board.py", "film.py", "demo.py")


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
    _record_parents(run_dir, params.pop("_sources"))
    return [simrun.Step("film-python", ["worker.py", "job.json"])]


def prepare_render(run_dir, params, host, np):
    return _prepare_sources(run_dir, params)


def collect_render(run_dir, job):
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
    return {"outputs": {"video": "film.mp4", "storyboard": job["params"]["storyboard"]},
            "render": {k: data.get(k) for k in ("frames_written", "render_seconds", "workers",
                                                "compose_seconds_per_frame", "chunks", "chunks_resumed",
                                                "tau_from", "tau_to")},
            "video": {"size": s["size"], "fps": fps, "duration_s": dur, "draft": s["draft"]},
            "checks": checks}


def format_render(result):
    r = result.get("render") or {}
    v = result.get("video") or {}
    lines = [f"video: {Path(result['run_dir']) / 'film.mp4'} ({v.get('size', ['?', '?'])[0]}x"
             f"{v.get('size', ['?', '?'])[1]}, {v.get('fps')} fps, {v.get('duration_s')} s, "
             f"{r.get('frames_written')} frames, rendered in {r.get('render_seconds')} s "
             f"with {r.get('workers')} worker(s))"]
    if result.get("copied_to"):
        lines.append(f"copied to: {result['copied_to']}")
    return "\n".join(lines + format_warnings(result))


def prepare_preview(run_dir, params, host, np):
    return _prepare_sources(run_dir, params)


def collect_preview(run_dir, job):
    data = simrun.read_json(run_dir / "preview.json")
    lay = data["layout"]
    n = job["params"]["n"]
    return {"outputs": {"sheet": "sheet.png"}, "sheet": lay, "moments": data["moments"],
            "checks": [simrun.check("tiles", min(n, lay["cols"] * lay["rows"]), lo=n, hi=n)]
            + warning_checks(data)}


def format_preview(result):
    lay = result.get("sheet") or {}
    text = (f"contact sheet: {Path(result['run_dir']) / 'sheet.png'} ({lay.get('cols')} x {lay.get('rows')} "
            f"tiles, {lay.get('width')} x {lay.get('height')} px)")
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


def cmd_new(args) -> int:
    out = Path(args.output).expanduser()
    if out.exists() and not args.force:
        raise BoardError(f"{out} exists; pass --force to replace it")
    sources = []
    for spec in args.sources:
        rec = resolve_source(spec)
        problems = rec["film"].files_ok()
        if problems:
            raise BoardError(f"source {spec}: " + "; ".join(problems[:5]))
        sources.append((rec["spec"], rec["film"]))
    b = board.new_board(sources, sync=args.sync, title=args.title, mixed_units=args.mixed_units,
                        language=args.lang)
    films = {spec: f for spec, f in sources}
    rng = board.check_sources(b, films)
    _warn(rng)
    for text in rng["notes"]:
        print(f"note: {text}", file=sys.stderr)
    out.parent.mkdir(parents=True, exist_ok=True)
    simrun.write_text(out, json.dumps(b, indent=1, ensure_ascii=False) + "\n")
    if args.json:
        print(json.dumps({"storyboard": str(out.resolve()), "panels": len(b["panels"]),
                          "sync": b["sync"]["quantity"], "range": rng}, indent=1))
        return 0
    print(f"storyboard: {out.resolve()}")
    for p in b["panels"]:
        print(f"  {p['id']:6} {p['kind']:8} {p.get('source', '')}  rect {p['rect']}")
    print(f"sync on {b['sync']['quantity']!r} from {rng['from']:g} to {rng['to']:g}; "
          f"{b['duration_s']} s at {b['fps']} fps. Next: {KIT.cmd} preview {out} -o sheet.png")
    return 0


def cmd_render(args) -> int:
    ffmpeg, ffprobe = _need_ffmpeg()
    copy_to = check_target(args.output, "file")
    b, sources, rng = load_storyboard(args.storyboard)
    _warn(rng)
    settings = board.output_settings(b, args.draft)
    if args.np is None:
        args.np = default_np()
    params = {"_storyboard_src": str(Path(args.storyboard).expanduser().resolve()), "draft": bool(args.draft), "settings": settings,
              "warnings": rng.pop("sparse"),
              "sources": _source_params(sources), "tau": rng, "ffmpeg": ffmpeg, "ffprobe": ffprobe,
              "chunk_s": chunk_seconds(), "copy_to": copy_to, "_sources": sources}
    for rec in sources.values():
        rec.pop("film", None)
    result = simrun.run_calculation(KIT, "render", params, args)
    return simrun.result_exit_code(result)


def cmd_preview(args) -> int:
    copy_to = check_target(args.output, "file")
    b, sources, rng = load_storyboard(args.storyboard)
    _warn(rng)
    if args.n < 1 or args.n > 48:
        raise BoardError("--n must be between 1 and 48")
    if args.tile_width < 160 or args.tile_width > 1920:
        raise BoardError("--tile-width must be between 160 and 1920")
    for rec in sources.values():
        rec.pop("film", None)
    params = {"_storyboard_src": str(Path(args.storyboard).expanduser().resolve()), "n": args.n, "tile_width": args.tile_width,
              "warnings": rng.pop("sparse"),
              "sources": _source_params(sources), "tau": rng, "copy_to": copy_to,
              "_sources": sources}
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
    report["ffmpeg"] = {"path": ffmpeg, "version": None, "libx264": False}
    if ffmpeg:
        try:
            ver = subprocess.run([ffmpeg, "-hide_banner", "-version"], capture_output=True, text=True,
                                 timeout=30).stdout.splitlines()
            enc = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True,
                                 timeout=30).stdout
            report["ffmpeg"].update(version=ver[0] if ver else None,
                                    libx264=bool(re.search(r"\blibx264\b", enc)))
        except (OSError, subprocess.TimeoutExpired) as exc:
            report["ffmpeg"]["error"] = str(exc)
    report["ffprobe"] = {"path": ffprobe}
    report["engine"] = simrun.probe_engine(KIT, "film-python")
    report["engine"]["source"] = engine_source()[1]
    report["disk"] = simrun.free_space(KIT)
    report["runs"] = str(KIT.runs_root())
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
    print(f"skill:    {report['skill']['status']} ({SKILL_FILE})")
    return 0 if ok else 1


# ── skill and alias ─────────────────────────────────────────────────────────

def install_skill() -> None:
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
    parser = argparse.ArgumentParser(prog="simfilm", description=__doc__.split("\n\n")[0])
    parser.add_argument("--install", action="store_true", help="install the simfilm alias and the skill")
    parser.add_argument("--remove", action="store_true", help="remove the alias and the skill")
    parser.add_argument("--install-skill", action="store_true", help="register the Claude Code skill")
    parser.add_argument("--uninstall-skill", action="store_true", help="remove the Claude Code skill")
    parser.add_argument("--print-skill", action="store_true", help="print the skill text; installs nothing")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("new", help="write a storyboard with one panel per source")
    p.add_argument("sources", nargs="+", metavar="SRC", help="KIT:RUN[/SUB], a run folder or a film folder")
    p.add_argument("-o", "--output", required=True, help="storyboard JSON to write")
    p.add_argument("--sync", help="sync quantity: t or a frames.csv column (default: the first "
                                  "source's sync_default)")
    p.add_argument("--title", help="film title")
    p.add_argument("--force", action="store_true", help="replace an existing storyboard file")
    p.add_argument("--mixed-units", action="store_true",
                   help="allow sources whose sync quantity has different units (the readout then "
                        "shows no unit)")
    p.add_argument("--lang", choices=board.LANGS, default="de",
                   help="language of the film: de (default; decimal comma, end note \"Ende des Laufs\") "
                        "or en")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_new)

    p = sub.add_parser("render", help="render a storyboard as an MP4")
    p.add_argument("storyboard")
    p.add_argument("--draft", action="store_true", help="854 x 480 at 15 fps instead of the storyboard size")
    p.add_argument("-o", "--output", help="also copy the MP4 here")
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
    p.add_argument("-o", "--output", required=True, help="PNG to write")
    p.add_argument("--n", type=int, default=12, help="number of moments (default 12)")
    p.add_argument("--tile-width", type=int, default=800, help="width of one tile in pixels (default 800)")
    p.add_argument("--name", help="run folder name")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_preview)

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
    try:
        return simrun.dispatch(args)
    except BoardError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())
