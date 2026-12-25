# simfilm-kit

Makes videos from simulation runs: several runs side by side, with images and curves kept in
step through one named quantity (time, strain, ...). It reads `film/` folders (a `frames.csv`
plus PNG or `.npy` frames), as simulation tools such as meso-kit, lammps-kit and em-kit write
them. The folder layout is in [docs/film.md](docs/film.md).

## Example

[![Three synthetic runs side by side: a diffusion profile, Allen-Cahn coarsening and a tensile test, with two curves kept in step. Click for the full video.](docs/readme_demo.gif)](docs/readme_demo.mp4)

The GIF shows the dark look, the default of `new`. It shows the three synthetic sources that `simfilm-kit demo` writes: a diffusing
concentration profile, a coarsening phase field and tensile-test frames. They have three
different clocks, and the film runs them on one. The two curves mark the current moment
with a dot.

Write the three demo sources, make a storyboard from them, check it on a contact sheet and
render it:

```bash
simfilm-kit demo
simfilm-kit new simfilm:last/diffusion simfilm:last/coarsening simfilm:last/tensile -o board.json --sync t --mixed-units --lang en
simfilm-kit preview board.json -o sheet.png --n 6
simfilm-kit render board.json -o demo.mp4
```

`new` writes one panel per source. A source with a `curves.csv` also gets one of its columns
drawn as a curve (the diffusion demo has none), and sources with the same column share a curve
panel. `board.json` is a first draft: edit it for more curves, labels, the sync range, captions
and footer text. `preview` draws
a contact sheet of equally spaced moments without rendering a video. `render` writes
`demo.mp4` (1920 x 1080, 30 fps; `--draft` gives 854 x 480 at 15 fps). The storyboard of the
GIF above is [docs/readme_demo_board.json](docs/readme_demo_board.json).

### GIF, WebM and other shapes

![The same three synthetic runs in a portrait film: images on top, curves below.](docs/readme_portrait.gif)

This is the film from the top of the page as a portrait film. The data are synthetic
(written by `simfilm-kit demo`). The first command copies the storyboard onto the new size, the
second one renders it and writes the GIF:

```bash
simfilm-kit new docs/readme_demo_board.json --size portrait -o portrait.json
simfilm-kit render portrait.json -o portrait.gif
simfilm-kit render simfilm:last -o portrait.webm      # the same film as WebM, without rendering again
```

The ending of `-o` picks the format:

| Ending | What you get |
|---|---|
| `.mp4` | H.264 at the size and frame rate of the storyboard |
| `.gif` | at most 720 pixels on the long side, 12 fps, 128 colours, endless loop |
| `.webm` | VP9 at the size and frame rate of the storyboard; needs `libvpx-vp9` in ffmpeg |

The GIF above is 406 x 720 and 1.0 MB for 10 s. A GIF above 10 MB gives a warning. The WebM is only
a little smaller than the MP4 (7 to 13 % in three test films). For a GIF with other settings see
[docs/gif-recipe.md](docs/gif-recipe.md).

`--size` takes these names, or `WIDTHxHEIGHT` in even numbers:

| Name | Pixels | With `--draft` |
|---|---|---|
| `wide` or `16:9` (default) | 1920 x 1080 | 854 x 480 |
| `square` or `1:1` | 1080 x 1080 | 480 x 480 |
| `4:5` | 1080 x 1350 | 480 x 600 |
| `portrait` or `9:16` | 1080 x 1920 | 480 x 854 |

`new SOURCE ... --size square` starts a new storyboard in that shape. `new board.json --size 4:5 -o
board-4x5.json` copies a finished one: only `size` and the places of the panels change. If the
images would get too small, `new` stops and says so. The five panels above fit into `4:5` and
`portrait`, but not into `square`.

### Themes

![The same synthetic film in four looks: light, dark, contrast and an invented lab theme with a serif font and a logo.](docs/readme_themes.png)

One film in four looks, from `preview --theme light --theme dark --theme contrast --theme docs/lab-x.json`.
The data are synthetic (written by `simfilm-kit demo`), and the logo is invented.
`new` writes a dark film (`"theme": "dark"`). `--theme light` gives a white film
for papers, print and white slides. `contrast` has black on white, larger text and thicker lines,
for a projector. The curve colours of all three can be told apart by colour-blind viewers.

In a storyboard, one line sets the look, and a theme file changes colours, curve colours, text
size, line width, the font and a logo:

```json
{"version": 1, "theme": "dark"}
{"version": 1, "theme": ["dark", "lab-x.json"]}
```

```json
{"colors": {"background": "#fbf3e4", "plot": "#fbf3e4"},
 "series_colors": ["#b3401e", "#1d5c63"],
 "font": {"regular": "fonts/DejaVuSerif.ttf"},
 "logo": {"file": "lab-x-logo.png", "place": "top right"}}
```

| Command | What it does |
|---|---|
| `simfilm-kit themes` | list the built-in themes and your own files |
| `simfilm-kit themes dark` | show every colour of a theme with its contrast |
| `simfilm-kit new ... --theme light` | start a white storyboard |
| `simfilm-kit render board.json --theme contrast` | render with another look than the storyboard names |
| `simfilm-kit preview board.json --theme light --theme dark` | one block of tiles per look |
| `simfilm-kit preview board.json --at 100 --theme light -o slide.png` | one bare frame at a value of the sync quantity |

A storyboard without `theme` is light. In a wide film its layout, text sizes and line widths stay as in 0.1.0
(square and portrait films look different since 0.3.0, see the list in `docs/themes.md`), but the
curve colours are new, and a legend placed by "best" may move when it covered an end marker or a guide
label. The six curve colours of 0.1.0 come back with a `series_colors` list in the storyboard; the
legend may still move. A text colour, a curve or a reference
line with low contrast, a logo that melts into its ground, white frames in a dark film or dark frames in a
light one give a warning in the checks.
Details, all values and the font and logo rules are in [docs/themes.md](docs/themes.md).

### With other kits

[![Two fem-kit impacts on 1 mm and 3 mm of rubber run side by side in time, with their force curves. Click for the video.](docs/readme_chain.gif)](docs/readme_chain.mp4)

Both runs come from fem-kit. simfilm-kit puts them on one time axis. A golf ball (radius
21.3 mm, 46 g) arrives at 1 m/s. On the thin layer the force peaks at 149 N and the contact
lasts 1.3 ms. On the thick one it peaks at 65 N and lasts 2.9 ms. These are model results.
The grey area above the rubber is the ball and the air together. The colour scale ends at
0.6 MPa, so all higher values have the same yellow. The thin layer reaches 1.6 MPa. The clock
at the top right counts seconds, the time axis of the force plot is in ms.

```bash
export FEM_KIT_RUNS=./runs
fem-kit impact --radius-mm 21.3 --thickness-mm 1 --modulus-mpa 0.7 --mass-g 46 --speed-mps 1 \
        --prony 0.3:0.001 --film-frames 90 --film-half-width-mm 12 --threads 2 --name ball-h1
fem-kit impact --radius-mm 21.3 --thickness-mm 3 --modulus-mpa 0.7 --mass-g 46 --speed-mps 1 \
        --prony 0.3:0.001 --film-frames 90 --film-half-width-mm 12 --threads 2 --name ball-h3
simfilm-kit preview docs/readme_chain_board.json -o sheet.png --n 6       # contact sheet, to check it
simfilm-kit render docs/readme_chain_board.json -o docs/readme_chain.mp4 --np 2
```

The storyboard is [docs/readme_chain_board.json](docs/readme_chain_board.json). The GIF is
the MP4 at 720 px and 12 fps, with the frame of the peak force of the thin layer held for
half a second at the start. The ffmpeg commands are in [docs/gif-recipe.md](docs/gif-recipe.md).

## Install

```bash
git clone https://github.com/AutomatedAlchemy/simfilm-kit.git ~/simfilm-kit && cd ~/simfilm-kit
pip install -r requirements.txt     # cli-tools-kit, for --install only
python3 main.py setup-venv          # creates the engine venv
python3 main.py --install           # bash alias `simfilm-kit` + Claude Code skill
source ~/.bashrc
simfilm-kit doctor
```

If pip refuses with "externally-managed-environment", skip the `pip install` line and
`--install`, and run `python3 main.py` instead of the alias, or use a Python environment of
your own for both.

`main.py` and `board.py` use the standard library only (Python 3.9 or newer). Rendering runs
in an engine python with numpy, matplotlib and Pillow (Python 3.10 or newer): the python in
`SIMFILM_PYTHON`, else the venv in `~/.local/share/simfilm/venv`. `setup-venv` creates that
venv with the python it runs under and installs `requirements-engine.txt`.

`render` and `doctor` need `ffmpeg` and `ffprobe` with `libx264` as system programs
(`sudo apt install ffmpeg`). A WebM also needs `libvpx-vp9`; `doctor` says whether it is there.
Runs go to `~/simfilm/runs/` (`SIMFILM_RUNS`).

## Commands

```bash
simfilm-kit doctor                                      # ffmpeg, the engine python, free disk
simfilm-kit info simfilm:last/tensile                   # what a film folder holds
simfilm-kit new ./runs/t-1 -o board.json                # a storyboard from one or more sources
simfilm-kit preview board.json -o sheet.png             # contact sheet
simfilm-kit render board.json --draft -o draft.mp4      # short side 480, 15 fps; without --draft the storyboard size
simfilm-kit render board.json -o film.gif               # or film.webm, film.mp4
simfilm-kit render render-3 -o film.gif                 # a finished render as GIF or WebM, no new rendering
simfilm-kit export-manim --help                         # arrays for a Manim scene
simfilm-kit import-video drop.mp4 --capture-fps 240 -o ~/simfilm/runs/drop-1   # a measured video as a source
simfilm-kit --print-skill                               # the full command list
```

`-o` must end in a format the command writes: `.mp4`, `.gif` or `.webm` for `render`, `.png` for
`preview`, `.json` for `new` (any case). Anything else exits with code 2 before the command starts.
`render` and `preview` also accept a folder that already exists; the file then gets the name
of the run, and `render` writes an MP4. A GIF or WebM needs a file name.

`render RUN -o film.gif` converts the MP4 of a finished render. `RUN` is a run name such as
`render-3`, `simfilm:last` for the newest render, or a run folder. `simfilm-kit runs` lists the
names. If only the conversion fails, the MP4 stays in the run folder.

`import-video` splits a measured video (for example a phone slow-motion clip) into a `film/`
folder of kind `frames` inside a run folder, so it can stand next to simulation runs. Frame n
has the real time n / `--capture-fps`. The frame rate stored in the file is not used, because
a 240 fps clip often plays at 30 fps. Options for the time range, crop, time zero (for
example the impact) and tracked curves are in `import-video --help`. `--curves` subtracts t0
from the t of the curves file. If that t is already on the film's clock, add
`--film-clock-curves` and t is copied unchanged. It needs ffmpeg 5.1 or
newer and ffprobe, but no engine python.

What changed in each version is in [docs/themes.md](docs/themes.md#changed-in-030).

## Limits

- No audio or narration.
- At most 20,000 frames and 120 fps per film.

## References

- Curve colours of the theme `dark` (#56b4e9, #e69f00, #009e73, #f0e442, #cc79a7, #d55e00) are colours of the Okabe-Ito palette, in another order and without its blue and black: M. Okabe, K. Ito, Color Universal Design (CUD): How to make figures and presentations that are friendly to Colorblind people (2002, modified 2008), Fig. 16: <https://jfly.uni-koeln.de/color/>.
- Matrices of the colour blindness simulation in `tests/test_simfilm_themes.py` and the result in `docs/themes.md`: G. M. Machado, M. M. Oliveira, L. A. F. Fernandes, A Physiologically-based Model for Simulation of Color Vision Deficiency, IEEE Trans. Vis. Comput. Graph. 15(6), 1291-1298 (2009): <https://doi.org/10.1109/TVCG.2009.113>.
- CIEDE2000 colour difference (function `de2000` in the same test): G. Sharma, W. Wu, E. N. Dalal, The CIEDE2000 color-difference formula: Implementation notes, supplementary test data, and mathematical observations, Color Res. Appl. 30(1), 21-30 (2005): <https://doi.org/10.1002/col.20070>.

## Tests and licence

```bash
python3 -m pytest -q -p no:cacheprovider   # offline, about 10 s without the engine, 5 min with it
```

Tests that need the engine skip when no engine python is found.

MIT.
