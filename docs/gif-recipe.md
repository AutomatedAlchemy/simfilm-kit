# GIFs and pictures of the README

The GIF in the README is the MP4 `docs/readme_chain.mp4` at 720 px and 12 fps. The frame of
the peak force of the thin layer is held for half a second at the start. Run both steps from
the kit folder.

First take that frame (at 2.4 s) out of the MP4:

```bash
ffmpeg -ss 2.4 -i docs/readme_chain.mp4 -frames:v 1 peak.png
```

Then put it in front of the film and write the GIF with a palette of 128 colours:

```bash
ffmpeg -loop 1 -t 0.5 -framerate 12 -i peak.png -i docs/readme_chain.mp4 -filter_complex \
 "[0]scale=720:-2,setsar=1[p];[1]fps=12,scale=720:-2:flags=lanczos,setsar=1[f];[p][f]concat=n=2:v=1,split[a][b];[a]palettegen=max_colors=128[q];[b][q]paletteuse=dither=none:diff_mode=rectangle" \
 -loop 0 docs/readme_chain.gif
```

`peak.png` is a scratch file and can be deleted afterwards.

## The GIF at the top (dark look)

`docs/readme_demo.mp4` is rendered from `docs/readme_demo_board.json` (theme dark) and the GIF
is the MP4 at 720 px and 12 fps with a palette of 128 colours. Run from the kit folder with the
demo sources written by `simfilm-kit demo`:

```bash
simfilm-kit render docs/readme_demo_board.json -o docs/readme_demo.mp4 --np 2
ffmpeg -i docs/readme_demo.mp4 -filter_complex \
 "fps=12,scale=720:-2:flags=lanczos,setsar=1,split[a][b];[a]palettegen=max_colors=128[q];[b][q]paletteuse=dither=none:diff_mode=rectangle" \
 -loop 0 docs/readme_demo.gif
```

## The picture of the four looks

`docs/readme_themes.png` shows one synthetic film in four looks. The script
`docs/make_theme_sources.py` writes the three synthetic sources below `docs/theme-demo/`, copies
the two DejaVu Serif files from the matplotlib installation to `docs/fonts/` and draws the
invented logo `docs/lab-x-logo.png`. Both folders are ignored by git. Use the engine python:

```bash
python docs/make_theme_sources.py
simfilm-kit preview docs/readme_theme_board.json --theme light --theme dark --theme contrast \
  --theme docs/lab-x.json --at 60 -o docs/readme_themes.png
```
