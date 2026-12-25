# Themes

A theme sets the look of a film: colours, text size, line width, an own font file and a logo.
The data, the layout and the colour map of a field do not change.

![The same moment of one film in the themes light, dark, contrast and in an own theme file (docs/lab-x.json) with a warm background, two curve colours, a serif font and a logo](readme_themes.png)

The data in the picture is synthetic (`demo.py`). The files that the picture needs and the repository
does not hold are made by `python docs/make_theme_sources.py`. The command is in
[gif-recipe.md](gif-recipe.md).

## Changed in 0.3.0

This list covers the whole kit, not only the themes.

- `render -o` also takes `.gif` and `.webm`. `render RUN -o film.gif` converts a finished render
  without rendering again.
- `new --size` and `size` in the storyboard take `wide`, `square`, `4:5`, `portrait` or
  `WIDTHxHEIGHT`. `new` arranges the panels for the shape.
- `new board.json --size portrait -o board-portrait.json` copies a storyboard onto another size.
  In a square, 4:5 or portrait film a text panel (note) first gets a row of its own over the full
  width, as high as its lines, above the other panels when the copied board had it above the
  highest panel that is not a text panel, else under them. When that leaves an image under 2 in
  or a curve under 3.4 in, the note becomes a cell in the row of the curves and profiles, with a
  row high enough for its lines at the width of the cell. When neither fits, `new` stops with
  exit 2 and names what to try: portrait, 4:5 (when it is higher than the asked size), wide, a
  shorter note (when the board has one) or fewer sources. A board without curves and profiles is centred as one block of the images and the
  notes above and below them or in cells below them. Each image row is as high as its tallest image, so a colour bar at the
  side leaves no extra gap to a note. A board with only notes starts at the top.
- In a square, 4:5 or portrait film the label of a slope guide moves along the guide when its place at
  the upper end of the line covers a curve or the guide. It takes the place that covers least of the
  curves and guides, and stays inside the axes and clear of the end markers, of a fixed `legend_loc`
  and of the labels of the other guides. When every place is covered, the least covered one wins, so
  a label can still touch a line. A wide film keeps its pixels.
- A film with a width below 1.25 times its height that an older version could already draw (`size` set
  by hand) looks different now. Text and lines are scaled from the short side, the readout sits
  below the title, and the bottom has more room. Its panels keep their places, and the warning
  `layout_shape` names the copy command when they are still the places of a wide film.
- `--draft` keeps the shape of the film. The short side becomes 480. A 1920 x 1080 film still gives
  854 x 480.
- When the numbers on a logarithmic axis lie on each other, as in a flat plot, some of the numbers between
  the powers of ten are left out. The small ticks stay. This also changes such an axis in a wide film.
- Apart from that axis, a wide film (1920 x 1080, 1280 x 720) keeps its pixels.
- Dark pictures in a light film give the warning `frames_dark_ID`.
- A note whose drawn text leaves its rect gives the warning `text_outside_ID`. This happens for
  example with a wide font, many capital letters, a long note in a wide film or a small rect set by
  hand. `new` sizes a note for the width of DejaVu Sans; a wider font, such as a monospaced one, can need
  a higher rect. The pixels of a film do not change. `render --draft` measures the warning at the size of
  the storyboard, as `preview` does, because the glyph widths of a 480 px draft are rounded up.
- The atom pictures of `simfilm-kit demo` have the background of the dark theme.

## Changed in 0.2.0

- `new` writes `"theme": "dark"` into the storyboard. `--theme light` writes a white film for papers,
  print and white slides. A storyboard without `theme` is light. `theme` works like `lang`: `new` writes
  a value and a missing key keeps its old meaning.
- An old storyboard keeps its layout, its text sizes, its line widths and its fonts. Two things can
  change:
  - The curve colours of `light` are new. They stay apart for viewers who are colour-blind. In an old
    storyboard curve 1 keeps its blue, and curves 2 to 6 and their guides change colour, unless the
    storyboard sets the old `series_colors` (next point).
  - A legend with `legend_loc` "best" (the default) may move. It now also avoids the end marker of a
    curve and the guide labels. Where its old place covered one of them, it takes another place. Set
    `legend_loc` to a fixed place to choose it yourself.
- The old six colours come back with this line in the storyboard:

  ```json
  "theme": {"series_colors": ["#1f6fd1", "#d1495b", "#2a9d5c", "#e08e0b", "#7b4fc4", "#00838f"]}
  ```

  The curves and guides then have their old colours. The legend may still move, as said above. The old fourth colour has a contrast of 2.6 on white and
  warns when a curve uses it (`theme_series_contrast_ID_N`).
- `new` gives each run its own curve colour, the same in every panel.

## Setting a theme

In the storyboard, as a name, a file, an object or a list of these:

```json
"theme": "dark"
"theme": "themes/lab-x.json"
"theme": ["dark", "lab-logo.json", {"text_scale": 1.1}]
```

On the command line:

| Command | Meaning |
|---|---|
| `render BOARD --theme T` | puts T on top of the storyboard's theme for this run. T is a name, a file, or several joined by commas: `--theme dark,lab-logo.json` |
| `preview BOARD --theme A --theme B -o X.png` | one block of tiles per `--theme`, each on top of the storyboard's theme. The label reads `NAME: 1. 0.00 s ...` |
| `preview BOARD --at T` | one moment, given as a value of the sync quantity, instead of `--n`. With one theme the file is the bare frame (no label, no border) at the storyboard's size or at `--tile-width`: a still picture for a slide |
| `new SRC... --theme T` | writes exactly T as `theme` into the storyboard (a list when T has commas). Default `dark`. A path is written relative when the file lies below the storyboard's folder, else absolute |
| `themes` | lists name, origin and one line of description. A broken own file is listed with its error |
| `themes T` | each curve colour with its position, hex value and contrast, the other colours with their contrast, the scales, the font and the logo. `--json` prints the full shape of a theme file with absolute paths |

- Several `--theme` in `preview` make `--n` default to 1. One moment without `--at` is taken at two
  thirds of the film.
- `--at` outside the film's range is refused with the range. `--at` and `--n` together are refused.
- A path with a comma in it can be given in the storyboard only.
- `themes` needs neither the engine nor ffmpeg.

### How a theme is found

1. The value contains `/` or `\` or ends in `.json`: a path. `~` is expanded. Relative paths count
   from the storyboard's folder in a storyboard, from the theme file's folder for its logo and font
   and from the current folder on the command line.
2. A built-in name.
3. `NAME.json` in `$SIMFILM_THEMES` if set, else in `~/.config/simfilm/themes/`. The kit does not
   create the folder. A file there may not have a built-in name. Names match `[a-z0-9][a-z0-9_-]{0,39}`.

### How layers are merged

Everything is merged from left to right over `light`.

- `colors` is merged key by key. Every other key is replaced as a whole, `logo` and `font` included.
- `null` is allowed for `font`, `logo`, `font.bold`, `logo.plate` and the curve keys `color`, `width`
  and `style`. It means "none": `"font": null` clears an earlier font. Anywhere else `null` is an error.
- A built-in theme sets all colours, the curve colours, `text_scale` and `line_scale`. It never sets
  font or logo. So a logo file works before or after `dark` in the list.
- There is no `base` key. A list entry is a name, a path or an object, not another list.
- `--theme` lies on top of the storyboard's theme, so `--theme dark` keeps the storyboard's logo and
  font.

Example. The storyboard says

```json
"theme": ["lab.json", {"colors": {"caption_fill": "#ffe0e0"}, "text_scale": 1.1}]
```

and the film is rendered with `--theme dark`. `dark` lies on top. Font and logo of `lab.json` stay,
because a built-in theme never touches them. All colours (`caption_fill` too) and `text_scale` come
from `dark`. A fixed `color` of a single curve stays.

## Theme file

JSON, all keys optional: `description`, `colors`, `series_colors`, `text_scale`, `line_scale`,
`font`, `logo`. The name is the file name. An example is [lab-x.json](lab-x.json).

A colour is `#rrggbb`, `#rgb` or one of the 17 CSS 2.1 names (black, silver, gray, white, maroon,
red, purple, fuchsia, green, lime, olive, yellow, navy, blue, teal, aqua, orange). There is no
transparency.

`themes T --json` prints the full shape: all 15 `colors` as `#rrggbb`, `series_colors`, the two
scales, `"font": null` or `{"regular": F, "bold": F or null}`, and `"logo": null` or
`{"file": F, "place": "top right", "plate": "#rrggbb" or null}`. A run folder holds the same shape as
`inputs/theme.json`, with relative paths, so `--theme RUN/inputs/theme.json` gives another film the
look of an old run.

## The built-in themes

| Key | Used for | `light` | `dark` | `contrast` |
|---|---|---|---|---|
| `background` | figure | #ffffff | #14171c | #ffffff |
| `plot` | inside of the axes, legend box (85 % opaque, no edge), ring of the marker dot | #ffffff | #14171c | #ffffff |
| `text` | title, readout | #11161c | #f2f4f7 | #000000 |
| `label` | panel labels (bold), text panels | #1d232b | #e4e7ec | #000000 |
| `muted` | footer | #555c66 | #a3abb8 | #333333 |
| `axes` | axes lines, ticks, tick and axis labels, legend text, colour bar outline, ticks and label | #000000 | #c9ced6 | #000000 |
| `grid` | grid | #e6e8eb | #2e343d | #c8c8c8 |
| `ghost` | full curve behind the drawn part | #b8bec7 | #59616e | #b0b0b0 |
| `reference` | reference line of a profile | #111111 | #f2f4f7 | #000000 |
| `end_note` | "end of run" (italic) | #aa3333 | #ff9a8f | #a00000 |
| `caption_text` | caption | #11161c | #f2f4f7 | #000000 |
| `caption_fill` | caption box | #fff6d6 | #2b3039 | #ffffff |
| `caption_edge` | its line, 1.0 pt | #e0c068 | #8a7340 | #000000 |
| `empty` | masked or missing field cells | #9aa0a6 | #9aa0a6 | #9aa0a6 |
| `divider` | lines between the patches of a discrete colour bar | #555c66 | #a3abb8 | #000000 |

`series_colors`, in order:

| Theme | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|
| `light` | #1f6fd1 | #cb7e19 | #8b264f | #6f650d | #02a671 | #6206c5 |
| `dark` | #56b4e9 | #e69f00 | #009e73 | #f0e442 | #cc79a7 | #d55e00 |
| `contrast` | #076afe | #bd5700 | #006952 | #000000 | #7f1277 | #8e698d |

- `series_colors` holds 1 to 12 entries. After the last one the colours start again at 1.
- The dash patterns are fixed and not part of a theme: `solid`, `dashed`, `dotted`, `dashdot`,
  `shortdash`, `longdashdot`. Colours and dash patterns are counted separately. With a `line_scale`
  above 1 the legend samples grow, up to 6 text sizes, so that one full dash period shows.
- The profile line has position 1 unless it has a `color`. The reference line stays dashed.
- Guides have no key of their own. The darker shade is `0.55 * rgb`, the lighter one
  `0.55 * rgb + 0.45`. A light `plot` takes the darker shade, a dark one the lighter. If that shade
  has a contrast below 1.25 to its own curve, the other shade is taken.
- The colour map of a field is data, not look. No theme changes it.
- The grey area and the labels of the contact sheet around the tiles stay as they are.

### Text and lines

| Key | `light`, `dark` | `contrast` | allowed | Effect |
|---|---|---|---|---|
| `text_scale` | 1 | 1.12 | 0.75 to 1.2 | multiplies the nine text sizes, each rounded to a whole point |
| `line_scale` | 1 | 1.4 | 0.6 to 2 | multiplies the widths: series 2.6, profile 2.4, reference 1.6, ghost 2.0, guide 1.2, grid 0.8, axes and ticks 0.8, marker 10, marker edge 1.5 |

The lower limits of title, caption and footer (20, 16 and 11 pt) stay. Above 1.2 the caption box
touches the footer, so 1.2 is the limit. Larger text gets wider margins left and below the axes. `new`
uses the same factor, so `new --theme contrast` fits its rects. A storyboard with its own rects, made
for `light`, may need more room at the bottom with larger text: a caption of two lines can then cover
the axis labels of the bottom panels. The check `caption_covers_N_ID` says so.

### Contrast and colour distance

Contrast is the WCAG ratio against `background`. Text needs 4.5 and lines need 3. The tests also
check that every pair of the six curve colours of a built-in theme is at least 10 apart ([CIEDE2000](../README.md#references))
for normal sight and for the three kinds of colour blindness (simulated after
[Machado 2009](../README.md#references)).

| Contrast | `light` | `dark` | `contrast` |
|---|---|---|---|
| title, readout | 18.2 | 16.3 | 21.0 |
| panel label | 15.8 | 14.5 | 21.0 |
| axes and ticks | 21.0 | 11.4 | 21.0 |
| footer | 6.8 | 7.8 | 12.6 |
| end note | 6.5 | 8.8 | 8.4 |
| caption on its box | 16.8 | 12.0 | 21.0 |
| ghost, grid (meant to be weak) | 1.9, 1.2 | 2.9, 1.4 | 2.2, 1.7 |
| curves 1 to 6 | 4.9, 3.2, 8.4, 5.9, 3.1, 8.9 | 7.8, 8.0, 5.3, 13.6, 5.9, 4.6 | 4.7, 4.6, 6.7, 21.0, 9.3, 4.6 |
| weakest guide | 8.1 | 4.2 | 4.8 |

- In black and white `contrast` still depends on the dashes: its curves 1, 2 and 6 have the same lightness.
- `empty` keeps a distance of at least 13 to viridis, magma, inferno, cividis, RdBu_r, coolwarm and turbo.
  For grey maps no grey works. A theme can set `empty`.
- One end of viridis and magma nearly equals the dark background. The line of the axes marks the edge.

## Single curves

In `curve` (first series), in each entry of `curve.series`, and `color` and `width` in `profile`:

```json
{"source": "b", "y": "L", "label": "run B", "color": 2, "width": 3.5, "style": "dashed"}
```

- `color` is a position in the theme's list, counted from 1, or a fixed colour such as `"#d55e00"`.
  A position follows a change of theme. A fixed colour does not. A position past the end of the list
  starts again at 1. Refused: `true`, `false`, 0, negative numbers, floats (also `2.0`) and empty strings.
- Two curves may name the same position: one run, one colour.
- Curves without `color` take the free positions of their panel, in panel order, starting at their
  place. With six colours, `2, -, -` gives 2, 3, 4. Without a named position the order is by place,
  as before 0.2.0. A fixed colour takes no position but counts as a place.
- `width` is in pt, 1 to 8, and is not multiplied by `line_scale`. `style` is one of the six names
  above. Curves of equal colour differ by the dash pattern, which goes by place.
- `new` writes positions: sources with a profile or curve panel get 1, 2, 3 ... in the order of the
  command line, the same number in every panel. With one such source `new` writes nothing.

## Font

```json
"font": "fonts/LabSans-Regular.ttf"
"font": {"regular": "fonts/LabSans-Regular.ttf", "bold": "fonts/LabSans-Bold.ttf"}
```

- Font files only, `.ttf` or `.otf`. `.ttc`, `.woff` and `.woff2` are refused. A family name such as
  "Arial" gets an error that says where font files lie (`~/.local/share/fonts` and `/usr/share/fonts`
  on Linux, `C:\Windows\Fonts` on Windows). Without `font` everything is DejaVu Sans.
- The kit copies the files into the run folder (`inputs/theme_font.*`). The worker registers them under
  a private family name, so an installed font of the same name cannot mix in and a film looks the same
  on every computer.
- Without a bold file the regular file is used for bold text too. Italic text uses the regular file.
- Single characters the font lacks (for example σ or τ) are taken from DejaVu Sans. `glyph_missing`
  stays for characters that neither font has.
- Powers of ten on log axes are drawn in the font too. If the font lacks a digit or the minus sign
  (U+2212), they are drawn in DejaVu Sans, because mathtext cannot take single characters from another font.
- The readout stays DejaVu Sans Mono, because the digits of a proportional font move while the film runs.
- The text panel breaks its lines by the width of the font. Captions, title and footer are fitted by
  measuring the drawn text and need nothing else.
- The character counts in the skill text (116, 235, 320 for captions, 180 and 240 for the footer) hold
  for DejaVu Sans at `text_scale` 1.
- No font is shipped with the kit. The picture above uses DejaVu Serif, which matplotlib ships.

## Logo

```json
"logo": {"file": "logo.png", "place": "top right", "plate": "#ffffff"}
```

| Key | Rule |
|---|---|
| `file` | PNG or JPEG, checked by its first bytes. A transparent PNG is blended. SVG and PDF are refused: export it as a PNG at least 200 px high |
| `place` | `top right` (default, 5 % of the frame height; of the short side in a stacked film) or `bottom right` (3 %) |
| `plate` | a colour for a rectangle behind the logo, 0.06 in wider on each side. Default none (`null`) |

- The logo is at most 0.2 of the frame width wide. A wider logo is scaled down. It is resized once with
  Pillow and drawn behind the panels.
- `top right` moves the readout left by the logo's width plus 0.2 in and shortens the title (wide film).
  `bottom right` shortens the footer by the same amount and the captions by twice that, because they
  are centred. Nothing overlaps, also with overlong texts.
- In a square, 4:5 or portrait film the height of the logo is 5 % (3 %) of the short side. A `top right`
  logo sits level with the title and shortens only the title; the readout is on its own line below it.
- A dark logo disappears on `dark`: #003c78 has a contrast of 1.6 there and 11.0 on white. Give it a
  `plate` or use a logo with light colours. `logo_contrast` warns about it.
- The logo in the picture above is invented ("LAB X"), made by `docs/make_theme_sources.py`.

## Warnings

They are listed as checks with status `warn` and printed by `preview` and `render`. The exit code does
not change. They are always computed, whatever the theme. A board made by `new` has no captions, and no built-in theme triggers a caption warning on it. The picture warnings `frames_white_ID` and `frames_dark_ID` depend on the pictures, so `new` boards can give them.
With several preview themes the text starts with the theme's name.

| Name | Condition |
|---|---|
| `theme_contrast_KEY` | `text`, `label`, `muted`, `axes` and `end_note` against `background`, `axes` against `plot` (`KEY` is `axes_plot`), `caption_text` against `caption_fill`: contrast below 4.5 |
| `theme_series_contrast_ID_N` | the colour that series N of panel ID is drawn in has a contrast below 3 against `plot`. For a fixed colour the text says: use a position such as 1, it follows the theme |
| `theme_reference_contrast_ID` | the colour `reference` of a profile panel ID that draws a reference line has a contrast below 3 against `plot` |
| `logo_contrast` | the median colour of the logo's pixels (alpha above 0.5) against `plate` or `background`: below 2. A logo without visible pixels gives the value 0 |
| `caption_covers_N_ID` | the box of caption N (counted from 0), at its fitted size, covers an axis or colour bar label of panel ID. Move the panels up or shorten the caption |
| `text_outside_ID` | the drawn text of the text panel (note) ID leaves its rect by more than 0.02 in, measured on the drawn text as the other layout warnings are. A wide font, many capital letters, a long note in a wide film or a small hand-set rect can cause it. Use a shorter note, a smaller text (`text_scale`) or a larger rect |
| `legend_covers_ID` | the legend of panel ID covers the end marker of a curve or a guide label. Set `legend_loc` |
| `frames_dark_ID` | only when `background` is light: the pictures of a `frames` panel are dark (the key `background` in the film's `meta.json`, else the outermost rows and columns of the first picture; luminance below 0.05). They show as a dark box on the light film. The text says to make the film with the dark theme or the kit's `--background white` |
| `frames_white_ID` | only when `background` is dark: the pictures of a `frames` panel are white (80 % of the outermost rows and columns of the first picture within 8 levels of one bright colour). The text says that for a white film `--theme light` helps. It also helps with an imported video, which cannot be made again |

Example: `#1f3a5f` has a contrast of 11.5 on white and 1.6 on `dark`. As a fixed curve colour it warns
with `--theme dark` and not with `light`.

White pictures and white imported videos are drawn as they are: readable on the dark film, but bright.

## In a run folder

- The kit resolves the theme completely before it creates the run: all files exist, colours and ranges
  are valid. A font file is checked by its bytes (a font, not cut off, with outlines, so an emoji font is
  refused) and a PNG or JPEG logo by its end. Errors exit with code 1 before a run folder exists.
- A file that passes these checks but is damaged inside is found only when the worker opens it. The worker
  then prints one line with the theme key (for example `error: theme key logo.file: ...`). The run folder
  exists by then, and `resume` cannot help, because the damaged file was copied into the run. Start a new
  render with another file.
- It copies `inputs/theme.json` (the full shape), `inputs/theme_logo.EXT` and `inputs/theme_font*.EXT`
  into the run. Their sha256 are in `job.json` `inputs`. With several preview themes the files are
  `theme_1.json`, `theme_1_logo.png` and so on.
- `job.json` `params.theme` is a list with one entry per theme: `layers` (a built-in name, a file with
  its sha256, or `storyboard`), `file`, `sha256` and `files` (the staged logo and font files with their
  sha256). `result.json` has `video.theme` or `sheet.themes`.
- The worker reads only `inputs/theme*.json`, never the storyboard's `theme`. It refuses a file whose
  sha256 changed: "the theme changed since this render was prepared (inputs/theme.json); put the original
  file back and resume, or start a new render". The same holds for the staged logo and font files:
  "the logo or font changed since this render was prepared (inputs/theme_logo.png); put the original file
  back and resume, or start a new render". So chunks of two looks are never joined on resume.
- A run made before 0.2.0 has no theme. The worker draws it in `light`.
- Every composer resets matplotlib to its defaults and then sets the rcParams of its theme, so a user's
  `matplotlibrc` does not change a film. The backend stays Agg.
