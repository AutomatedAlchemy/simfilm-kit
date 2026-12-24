"""Writes the files the theme picture (docs/readme_themes.png) needs and the repository does not
hold. Run it with the engine python from the kit folder:

    python docs/make_theme_sources.py

It writes below docs/theme-demo/: the synthetic diffusion run, two synthetic Allen-Cahn runs of
different size (the two runs of the curve panel) and a copy of DejaVuSerif.ttf from matplotlib's
data folder as the font of docs/lab-x.json. It also writes the invented logo docs/lab-x-logo.png.
All data is synthetic, made by demo.py."""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import matplotlib                      # noqa: E402
from PIL import Image, ImageDraw, ImageFont   # noqa: E402

import demo                            # noqa: E402

BRICK = (179, 64, 30, 255)


def make_logo(path: Path) -> None:
    """The invented logo "LAB X": a brick square with a cut corner and the name beside it.
    About 280 x 100 px, transparent around it."""
    font_file = Path(matplotlib.get_data_path()) / "fonts" / "ttf" / "DejaVuSans-Bold.ttf"
    scale = 4                                       # drawn large, then reduced, for smooth edges
    im = Image.new("RGBA", (400 * scale, 120 * scale), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle((8 * scale, 12 * scale, 104 * scale, 108 * scale), fill=BRICK)
    d.polygon([(104 * scale, 12 * scale), (104 * scale, 44 * scale), (72 * scale, 12 * scale)],
              fill=(0, 0, 0, 0))
    d.text((56 * scale, 60 * scale), "X", font=ImageFont.truetype(str(font_file), 70 * scale),
           fill=(255, 255, 255, 255), anchor="mm")
    d.text((124 * scale, 60 * scale), "LAB", font=ImageFont.truetype(str(font_file), 64 * scale),
           fill=BRICK, anchor="lm")
    im = im.crop(im.getbbox())
    im = im.resize((im.width // scale, im.height // scale), Image.LANCZOS)
    im.save(path)


def main() -> None:
    out = HERE / "theme-demo"
    demo.diffusion_profile(out / "diffusion" / "film")
    demo.coarsening_field(out / "large" / "film", n=128, name="coarsening-large")
    demo.coarsening_field(out / "small" / "film", n=64, seed=3, name="coarsening-small")
    fonts = HERE / "fonts"
    fonts.mkdir(exist_ok=True)
    for name in ("DejaVuSerif.ttf", "DejaVuSerif-Bold.ttf"):
        shutil.copyfile(Path(matplotlib.get_data_path()) / "fonts" / "ttf" / name, fonts / name)
    make_logo(HERE / "lab-x-logo.png")
    print("written: docs/theme-demo, docs/fonts, docs/lab-x-logo.png")


if __name__ == "__main__":
    main()
