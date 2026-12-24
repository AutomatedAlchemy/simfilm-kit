# GIF of the fem-kit film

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
