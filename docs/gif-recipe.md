# GIFs and pictures of the README

`simfilm-kit render board.json -o film.gif` writes a GIF by itself, with fixed settings: at most 720
pixels on the long side, 12 fps, 128 colours, no dither. This page holds the commands behind the
README files, and one for a GIF with your own settings.

## The GIF of the two impacts

`docs/readme_chain.gif` is the MP4 `docs/readme_chain.mp4` at 720 px and 12 fps. The frame of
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

## The portrait GIF

`docs/readme_portrait.gif` is the film of the top GIF as a portrait film. The data are synthetic
(`simfilm-kit demo`). The storyboard `docs/readme_portrait_board.json` is a copy of
`docs/readme_demo_board.json` with another size and other panel places. Run from the kit folder:

```bash
simfilm-kit demo
simfilm-kit new docs/readme_demo_board.json --size portrait -o docs/readme_portrait_board.json --force
simfilm-kit render docs/readme_portrait_board.json -o docs/readme_portrait.gif --np 2
```

The film is 1080 x 1920 and 10 s long. The GIF is 406 x 720 with 120 frames, 1.0 MB.

## A GIF with your own settings

Render an MP4 first. This command makes a GIF 960 pixels wide with 15 fps, 256 colours and dither.
Change the numbers in `fps`, `scale` and `max_colors`:

```bash
ffmpeg -i film.mp4 -filter_complex \
 "fps=15,scale=960:-2:flags=lanczos,split[a][b];[a]palettegen=max_colors=256[q];[b][q]paletteuse=dither=sierra2_4a:diff_mode=rectangle" \
 -loop 0 film.gif
```

From the portrait film above this makes a GIF of 960 x 1706 pixels and 8.7 MB. The built-in settings
give 1.0 MB.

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
