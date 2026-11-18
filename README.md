# simfilm

Makes videos from simulation runs: several runs side by side, with images and curves
kept in step through one named quantity (time, strain, ...). It reads `film/` folders
(a `frames.csv` plus PNG or `.npy` frames) as `meso-kit` and `lammps-kit render --frames`
write them. The folder contract is `docs/common.md` in the `simrun` repository.

```bash
python3 main.py demo                             # three synthetic sources to try it on
python3 main.py new meso-kit:t-1 -o board.json   # one or more sources
python3 main.py preview board.json -o sheet.png   # contact sheet
python3 main.py render board.json --draft -o draft.mp4   # MP4, 480p; without --draft 1080p
python3 main.py export-manim --help              # data for manim-kit's sim template
python3 main.py --print-skill                    # the full command list
```

`main.py` and `board.py` use the standard library only. Rendering runs in an engine
python with numpy, matplotlib and Pillow (`SIMFILM_PYTHON`) and needs `ffmpeg` with
`libx264`. Runs go to `~/simfilm/runs/`. `simrun.py` is a byte copy of the template in
the `simrun` repository.

Tests: `python3 -m pytest` (offline, about 15 s).

Not published yet. Open points for a release are in the local `TODOS.md`. Licence: MIT.
