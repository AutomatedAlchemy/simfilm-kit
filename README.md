# simfilm-kit

Makes videos from simulation runs: several runs side by side, with images and curves
kept in step through one named quantity (time, strain, ...). It reads `film/` folders
(a `frames.csv` plus PNG or `.npy` frames), as simulation tools write them. The folder contract is [docs/film.md](docs/film.md).

## Example

[![Three synthetic runs side by side: a diffusion profile, Allen-Cahn coarsening and a tensile test, with two curves kept in step. Click for the full video.](docs/readme_demo.gif)](docs/readme_demo.mp4)

The video is made from the three synthetic sources that `simfilm-kit demo` writes: a diffusing
concentration profile, a coarsening phase field and tensile-test frames. They have three
different clocks, and the film runs them on one. The two curves below mark the current
moment with a dot. The GIF is the full 10-second film at 720 px wide
([docs/readme_demo.mp4](docs/readme_demo.mp4), 1280 x 720, 30 fps).

The storyboard is [docs/readme_demo_board.json](docs/readme_demo_board.json). It was written
by `simfilm-kit new` for the three demo sources with `--lang en`, then edited (English labels,
sync range 0 to 200, caption and footer text). To make the film again:

```bash
simfilm-kit demo                                              # the three demo sources
simfilm-kit preview docs/readme_demo_board.json -o sheet.png --n 6   # contact sheet, to check it
simfilm-kit render docs/readme_demo_board.json -o readme_demo.mp4    # 1280 x 720, 30 fps, libx264
```

## Usage

```bash
simfilm-kit doctor                                      # ffmpeg, the engine python, free disk
simfilm-kit new ./runs/t-1 -o board.json              # a storyboard from one or more sources
simfilm-kit preview board.json -o sheet.png             # contact sheet
simfilm-kit render board.json --draft -o draft.mp4      # MP4, 480p; without --draft 1080p
simfilm-kit export-manim --help                         # arrays for a Manim scene
simfilm-kit import-video drop.mp4 --capture-fps 240 -o ~/simfilm/runs/drop-1   # a measured video as a source
simfilm-kit --print-skill                               # the full command list
```

`import-video` splits a measured video (for example a phone slow-motion clip) into a
`film/` folder of kind `frames` inside a run folder, so it can stand next to simulation
runs. Every decoded frame counts, and frame n has the real time n / `--capture-fps`; the
frame rate stored in the file is not used, because a 240 fps clip often plays at 30 fps.
`--start`, `--end`, `--every`, `--crop`, `--t0` or `--t0-frame` (time zero, for example
the impact) and `--curves track.csv` (tracked positions on the same clock) are optional.
It needs ffmpeg 5.1 or newer and ffprobe, but no engine python.

## Install

```bash
git clone <this repo> ~/simfilm-kit && cd ~/simfilm-kit
pip install -r requirements.txt     # cli-tools-kit, for --install only
python3 main.py setup-venv        # creates the engine venv, see below
python3 main.py --install           # bash alias `simfilm-kit` + Claude skill
source ~/.bashrc
simfilm-kit doctor
```

`main.py` and `board.py` use the standard library only (Python 3.9 or newer). Rendering runs
in an engine python with numpy, matplotlib and Pillow (Python 3.10 or newer). The engine is
the python in `SIMFILM_PYTHON`, else the venv in `~/.local/share/simfilm/venv`.
`simfilm-kit setup-venv` creates that venv with the python it runs under and installs
`requirements-engine.txt`.

`render` and `doctor` need `ffmpeg` and `ffprobe` with `libx264` as system programs
(`sudo apt install ffmpeg`). `import-video` needs ffmpeg 5.1 or newer and `ffprobe`. Runs go to `~/simfilm/runs/` (`SIMFILM_RUNS`).
`simrun.py` is the simrun template, the same file in every kit.

Tests: `python3 -m pytest -q -p no:cacheprovider` (offline, about 30 s; tests that need the
engine skip when no engine python is found).

Licence: MIT.
