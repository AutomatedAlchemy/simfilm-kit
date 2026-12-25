"""Themes of simfilm: the look of a film (colours, text and line scale, font, logo).

Standard library only. It runs on both sides: main.py resolves a theme completely before a
run folder exists, and the worker reads the resolved theme from the run's inputs/. The look is
never read from the storyboard by the worker.

A theme is a JSON object, all keys optional: description, colors, series_colors, text_scale,
line_scale, font, logo. A storyboard names themes in its field `theme`: a name, a file, an
object, or a list of these. They are merged from left to right over `light`: `colors` key by
key, every other key as a whole. Built-in themes never set font or logo.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import math
import os
import re
import stat
from pathlib import Path

try:
    from .board import BoardError
except ImportError:                 # the worker imports the modules without a package
    from board import BoardError

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")
COLOR_KEYS = ("background", "plot", "text", "label", "muted", "axes", "grid", "ghost", "reference",
              "end_note", "caption_text", "caption_fill", "caption_edge", "empty", "divider")
TOP_KEYS = ("description", "colors", "series_colors", "text_scale", "line_scale", "font", "logo")
FONT_KEYS = ("regular", "bold")
LOGO_KEYS = ("file", "place", "plate")
LOGO_PLACES = ("top right", "bottom right")
FONT_ENDINGS = (".ttf", ".otf")
SERIES_MAX = 12
TEXT_SCALE_RANGE = (0.75, 1.2)
LINE_SCALE_RANGE = (0.6, 2.0)
WIDTH_RANGE = (1.0, 8.0)
# The dash patterns are fixed. film.py draws these names in this order.
STYLE_NAMES = ("solid", "dashed", "dotted", "dashdot", "shortdash", "longdashdot")
# The nine text sizes (pt) at text_scale 1, and the widths (pt) at line_scale 1.
BASE_SIZES = {"tick": 15, "axis": 17, "panel": 19, "title": 27, "caption": 22, "footer": 15,
              "readout": 20, "note": 15, "text": 19}
BASE_WIDTHS = {"series": 2.6, "profile": 2.4, "reference": 1.6, "ghost": 2.0, "guide": 1.2,
               "grid": 0.8, "axes": 0.8, "minor_tick": 0.6, "marker": 10.0, "marker_edge": 1.5}
CSS_COLORS = {"black": "#000000", "silver": "#c0c0c0", "gray": "#808080", "white": "#ffffff",
              "maroon": "#800000", "red": "#ff0000", "purple": "#800080", "fuchsia": "#ff00ff",
              "green": "#008000", "lime": "#00ff00", "olive": "#808000", "yellow": "#ffff00",
              "navy": "#000080", "blue": "#0000ff", "teal": "#008080", "aqua": "#00ffff",
              "orange": "#ffa500"}
GUIDE_SHADE = 0.55
GUIDE_MIN_CONTRAST = 1.25
DARK_PLOT_LUMINANCE = 0.18
MIN_TEXT_CONTRAST = 4.5

BUILTIN = {
    "light": {
        "description": "white background, dark text; the layout of simfilm-kit up to 0.1.0 with new curve colours",
        "colors": {"background": "#ffffff", "plot": "#ffffff", "text": "#11161c", "label": "#1d232b",
                   "muted": "#555c66", "axes": "#000000", "grid": "#e6e8eb", "ghost": "#b8bec7",
                   "reference": "#111111", "end_note": "#aa3333", "caption_text": "#11161c",
                   "caption_fill": "#fff6d6", "caption_edge": "#e0c068", "empty": "#9aa0a6",
                   "divider": "#555c66"},
        "series_colors": ["#1f6fd1", "#cb7e19", "#8b264f", "#6f650d", "#02a671", "#6206c5"],
        "text_scale": 1.0, "line_scale": 1.0,
    },
    "dark": {
        "description": "dark background for screens and slides",
        "colors": {"background": "#14171c", "plot": "#14171c", "text": "#f2f4f7", "label": "#e4e7ec",
                   "muted": "#a3abb8", "axes": "#c9ced6", "grid": "#2e343d", "ghost": "#59616e",
                   "reference": "#f2f4f7", "end_note": "#ff9a8f", "caption_text": "#f2f4f7",
                   "caption_fill": "#2b3039", "caption_edge": "#8a7340", "empty": "#9aa0a6",
                   "divider": "#a3abb8"},
        "series_colors": ["#56b4e9", "#e69f00", "#009e73", "#f0e442", "#cc79a7", "#d55e00"],
        "text_scale": 1.0, "line_scale": 1.0,
    },
    "contrast": {
        "description": "black on white, larger text and thicker lines, for a projector or print",
        "colors": {"background": "#ffffff", "plot": "#ffffff", "text": "#000000", "label": "#000000",
                   "muted": "#333333", "axes": "#000000", "grid": "#c8c8c8", "ghost": "#b0b0b0",
                   "reference": "#000000", "end_note": "#a00000", "caption_text": "#000000",
                   "caption_fill": "#ffffff", "caption_edge": "#000000", "empty": "#9aa0a6",
                   "divider": "#000000"},
        "series_colors": ["#076afe", "#bd5700", "#006952", "#000000", "#7f1277", "#8e698d"],
        "text_scale": 1.12, "line_scale": 1.4,
    },
}
# The curve colours of simfilm-kit up to 0.1.0, as a theme value.
OLD_SERIES_COLORS = ["#1f6fd1", "#d1495b", "#2a9d5c", "#e08e0b", "#7b4fc4", "#00838f"]

# Which colour a colour is measured against in `themes NAME`.
CONTRAST_AGAINST = {"text": "background", "label": "background", "muted": "background",
                    "axes": "background", "end_note": "background", "caption_text": "caption_fill",
                    "caption_fill": "background", "caption_edge": "background",
                    "grid": "plot", "ghost": "plot", "reference": "plot", "empty": "plot",
                    "divider": "plot", "plot": "background"}


def _fail(message: str):
    raise BoardError(message)


# ── colours ─────────────────────────────────────────────────────────────────

def normalize_color(value):
    """#rrggbb from #rrggbb, #rgb or a CSS 2.1 name; None when value is no colour."""
    if not isinstance(value, str):
        return None
    text = value.strip().lower()
    if text in CSS_COLORS:
        return CSS_COLORS[text]
    if re.fullmatch(r"#[0-9a-f]{6}", text):
        return text
    if re.fullmatch(r"#[0-9a-f]{3}", text):
        return "#" + "".join(c * 2 for c in text[1:])
    return None


def _need_color(where: str, value) -> str:
    out = normalize_color(value)
    if out is None:
        _fail(f"{where}: {value!r} is not a colour; write #rrggbb or one of "
              f"{', '.join(CSS_COLORS)}")
    return out


def rgb(color) -> tuple:
    """(r, g, b) as floats 0..1 from #rrggbb or from a tuple."""
    if isinstance(color, str):
        c = normalize_color(color)
        return tuple(int(c[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
    return tuple(float(v) for v in color)


def luminance(color) -> float:
    """Relative luminance (WCAG) of a colour."""
    def lin(v):
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(v) for v in rgb(color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b) -> float:
    """WCAG contrast ratio of two colours, 1 to 21."""
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def guide_color(series_color, plot="#ffffff") -> tuple:
    """The colour of a slope guide of a curve: no key of its own. The darker shade is
    0.55 * rgb, the lighter one 0.55 * rgb + 0.45. A light plot colour takes the darker shade,
    a dark one the lighter. A shade with a contrast below 1.25 to its curve gives way to the
    other one."""
    base = rgb(series_color)
    dark = tuple(GUIDE_SHADE * v for v in base)
    light = tuple(GUIDE_SHADE * v + 0.45 for v in base)
    first, other = (dark, light) if luminance(plot) > DARK_PLOT_LUMINANCE else (light, dark)
    return first if contrast(first, series_color) >= GUIDE_MIN_CONTRAST else other


# ── text and lines ──────────────────────────────────────────────────────────

def below(ratio: float) -> float:
    """A ratio that missed its limit, for the report: two decimals, rounded down, so that
    4.4999 stays below 4.5."""
    return math.floor(ratio * 100) / 100


def contrast_warnings(theme: dict) -> list:
    """Warnings for theme colours below the text contrast 4.5: text, label, muted, axes and
    end_note against the background, axes against the plot, caption_text against caption_fill.
    [{name, value, warn_lo, text}], name theme_contrast_KEY."""
    c = theme["colors"]
    pairs = [(key, key, "background") for key in ("text", "label", "muted", "axes", "end_note")]
    pairs += [("axes_plot", "axes", "plot"), ("caption_text", "caption_text", "caption_fill")]
    out = []
    for name, key, against in pairs:
        ratio = contrast(c[key], c[against])
        if ratio < MIN_TEXT_CONTRAST:
            out.append({"name": f"theme_contrast_{name}", "value": below(ratio),
                        "warn_lo": MIN_TEXT_CONTRAST,
                        "text": f"theme colour {key} {c[key]} has a contrast of {below(ratio):.2f} against "
                                f"{against} {c[against]}, below {MIN_TEXT_CONTRAST:g}; the text is hard "
                                f"to read"})
    return out


def text_sizes(text_scale: float = 1.0) -> dict:
    """The nine text sizes, each rounded to a whole point."""
    return {k: int(v * text_scale + 0.5) for k, v in BASE_SIZES.items()}


def margin_factor(text_scale: float = 1.0) -> float:
    """Factor on the left and bottom margins of field, profile and curve panels (and the right
    margin of a field panel with its colour bar on the right): larger tick and axis text needs
    more room. 1 for the sizes of text_scale 1."""
    s = text_sizes(text_scale)
    return max(1.0, (s["tick"] + s["axis"]) / 32.0)


def line_widths(line_scale: float = 1.0) -> dict:
    return {k: v * line_scale for k, v in BASE_WIDTHS.items()}


# ── colour positions of single curves ───────────────────────────────────────

def color_positions(n_colors: int, requests: list) -> list:
    """The colour of each curve of one panel.

    requests: one entry per curve in panel order, None (no `color`), a position 1, 2, ...
    (counted from 1, beyond the list it starts again) or a fixed colour (#rrggbb).
    Returns one entry per curve: a position 1..n_colors, or the fixed colour.

    A position p means ((p - 1) mod n) + 1. The curves without `color` take, in panel order,
    the first colour at or after their place i (counted over all curves of the panel) that no
    curve has named or taken yet. A fixed colour takes no position but counts as a place. When
    every colour is used, a counter that starts at 1 in each panel gives the next ones and goes
    round after n_colors."""
    n = int(n_colors)
    used = set()
    for r in requests:
        if isinstance(r, int) and not isinstance(r, bool):
            used.add((r - 1) % n + 1)
    out, counter = [], 0
    for i, r in enumerate(requests):
        if r is None:
            if len(used) < n:
                p = i % n + 1
                while p in used:
                    p = p % n + 1
                used.add(p)
                out.append(p)
            else:
                out.append(counter % n + 1)
                counter += 1
        elif isinstance(r, int) and not isinstance(r, bool):
            out.append((r - 1) % n + 1)
        else:
            out.append(r)
    return out


# ── validation of one theme object ──────────────────────────────────────────

class _Ctx:
    """Where the object came from: the folder for relative paths and the name in messages."""

    def __init__(self, base_dir, file=None, check_files=True):
        self.base = Path(base_dir) if base_dir is not None else None
        self.file = file
        self.check_files = check_files and self.base is not None

    def where(self, path: str) -> str:
        if self.file:
            return f"{self.file}: {path}" if path else str(self.file)
        return f"theme.{path}" if path else "theme"


def _null_text(ctx, path):
    return f"{ctx.where(path)}: null is not allowed here; leave the key out"


def _need_object(ctx, path, value, allowed):
    if not isinstance(value, dict):
        _fail(f"{ctx.where(path)}: needs an object, got {_type_name(value)}")
    for key in value:
        if key not in allowed:
            hint = ""
            if key == "base" and not path:
                hint = '; write a list instead: ["dark", "lab.json"]'
            else:
                close = difflib.get_close_matches(str(key), list(allowed), n=1)
                if close:
                    hint = f"; similar: {close[0]}"
            sub = f"{path}.{key}" if path else str(key)
            if key == "base" and not path:
                _fail(f"{ctx.where(sub)}: unknown field{hint}")
            _fail(f"{ctx.where(sub)}: unknown field; allowed: {', '.join(allowed)}{hint}")


def _type_name(value) -> str:
    return type(value).__name__ if value is not None else "null"


def _is_num(value) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:                       # an integer with hundreds of digits
        return False


def _need_scale(ctx, key, value, lo_hi):
    if value is None:
        _fail(_null_text(ctx, key))
    if not _is_num(value):
        shown = repr(value)
        if len(shown) > 40:
            shown = shown[:37] + "..."
        _fail(f"{ctx.where(key)}: needs a number, got {shown}")
    lo, hi = lo_hi
    if not lo <= value <= hi:
        _fail(f"{ctx.where(key)}: {value:g} is outside {lo:g} to {hi:g}")
    return float(value)


def _resolve_path(ctx, text: str) -> Path:
    p = Path(text).expanduser()
    return p if p.is_absolute() else (ctx.base / p if ctx.base is not None else p)


def font_problem(path) -> str:
    """Why a .ttf/.otf file cannot be a theme font, read from its bytes alone; "" when nothing is
    wrong. Catches a file that is no font, one that is cut off, and one without outlines (a colour
    or bitmap font such as an emoji font). The engine opens the file again before the run."""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as fh:
            head = fh.read(12)
            if head[:4] == b"ttcf":
                return "it is a font collection (.ttc), not one font"
            if head[:4] not in (b"\x00\x01\x00\x00", b"OTTO", b"true", b"typ1"):
                return "it is not a TrueType or OpenType font file"
            count = int.from_bytes(head[4:6], "big")
            table = fh.read(16 * count) if 0 < count <= 200 else b""
    except OSError as exc:
        return f"it cannot be read ({exc.strerror or exc})"
    if len(table) != 16 * count or count == 0:
        return "it is cut off or damaged (the table list is incomplete)"
    tags = set()
    for i in range(count):
        rec = table[16 * i:16 * i + 16]
        offset, length = int.from_bytes(rec[8:12], "big"), int.from_bytes(rec[12:16], "big")
        if offset + length > size:
            return "it is cut off or damaged (a table reaches beyond the end of the file)"
        tags.add(rec[:4])
    if not {b"cmap", b"head"} <= tags:
        return "it is damaged (no character map)"
    if not tags & {b"glyf", b"CFF ", b"CFF2"}:
        return "it has no outlines (a colour or bitmap font, such as an emoji font, cannot be scaled)"
    return ""


def logo_problem(path, kind: str) -> str:
    """"" or why a PNG or JPEG logo is cut off, judged by the end of the file."""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as fh:
            fh.seek(max(0, size - 64))
            tail = fh.read()
    except OSError as exc:
        return f"it cannot be read ({exc.strerror or exc})"
    if kind == "png" and b"IEND" not in tail:
        return "the PNG is cut off (it has no end)"
    if kind == "jpeg" and not tail.rstrip(b"\x00").endswith(b"\xff\xd9"):
        return "the JPEG is cut off (it has no end)"
    return ""


def _is_file(path: Path) -> bool:
    """Whether path is a file. Raises OSError when its folder cannot be entered. Path.is_file()
    does so only up to Python 3.13, and says False from 3.14 on."""
    try:
        return stat.S_ISREG(path.stat().st_mode)
    except (FileNotFoundError, NotADirectoryError):
        return False


def _need_font_file(ctx, path, value) -> str:
    if not isinstance(value, str) or not value:
        _fail(f"{ctx.where(path)}: needs the path of a .ttf or .otf file, got {value!r}")
    suffix = Path(value).suffix.lower()
    if suffix in (".ttc", ".woff", ".woff2"):
        _fail(f"{ctx.where(path)}: {value!r} is not a .ttf or .otf file ({suffix} is not supported)")
    if suffix not in FONT_ENDINGS:
        _fail(f"{ctx.where(path)}: {value!r} is not a .ttf or .otf file. Give the file; fonts lie in "
              f"~/.local/share/fonts and /usr/share/fonts (Linux), C:\\Windows\\Fonts (Windows)")
    full = _resolve_path(ctx, value)
    if ctx.check_files:
        try:
            found = _is_file(full)
        except OSError as exc:
            _fail(f"{ctx.where(path)}: {value!r} cannot be used as a font: "
                  f"it cannot be read ({exc.strerror or exc})")
        if not found:
            _fail(f"{ctx.where(path)}: {full}: no such file")
        why = font_problem(full)
        if why:
            _fail(f"{ctx.where(path)}: {value!r} cannot be used as a font: {why}")
    return str(full)


def _normalize_font(ctx, value):
    if value is None:
        return None
    if isinstance(value, str):
        return {"regular": _need_font_file(ctx, "font", value), "bold": None}
    _need_object(ctx, "font", value, FONT_KEYS)
    if value.get("regular") is None:
        _fail(f"{ctx.where('font.regular')}: needs the path of a .ttf or .otf file")
    bold = value.get("bold")
    return {"regular": _need_font_file(ctx, "font.regular", value["regular"]),
            "bold": None if bold is None else _need_font_file(ctx, "font.bold", bold)}


def logo_kind(path) -> str:
    """"png" or "jpeg" from the first bytes of a file; "svg", "pdf" or "other" else."""
    with open(path, "rb") as fh:
        head = fh.read(512)
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head.startswith(b"%PDF"):
        return "pdf"
    text = head.lstrip().lower()
    if text.startswith(b"<svg") or (text.startswith(b"<?xml") and b"<svg" in head.lower()):
        return "svg"
    return "other"


def _normalize_logo(ctx, value):
    if value is None:
        return None
    _need_object(ctx, "logo", value, LOGO_KEYS)
    name = value.get("file")
    if not isinstance(name, str) or not name:
        _fail(f"{ctx.where('logo.file')}: needs the path of a PNG or JPEG file, got {name!r}")
    full = _resolve_path(ctx, name)
    if ctx.check_files:
        try:
            found = _is_file(full)
            kind = logo_kind(full) if found else ""
        except OSError as exc:
            _fail(f"{ctx.where('logo.file')}: {name!r} cannot be used as a logo: "
                  f"it cannot be read ({exc.strerror or exc})")
        if not found:
            _fail(f"{ctx.where('logo.file')}: {full}: no such file")
        if kind in ("svg", "pdf"):
            _fail(f"{ctx.where('logo.file')}: {name!r} is {'an SVG' if kind == 'svg' else 'a PDF'} file; "
                  f"export it as a PNG at least 200 px high")
        if kind == "other":
            _fail(f"{ctx.where('logo.file')}: {name!r} is not a PNG or JPEG file")
        why = logo_problem(full, kind)
        if why:
            _fail(f"{ctx.where('logo.file')}: {name!r} cannot be used as a logo: {why}")
    place = value.get("place", "top right")
    if place is None:
        _fail(_null_text(ctx, "logo.place"))
    if place not in LOGO_PLACES:
        _fail(f"{ctx.where('logo.place')}: must be one of {', '.join(LOGO_PLACES)}, got {place!r}")
    plate = value.get("plate")
    return {"file": str(full), "place": place,
            "plate": None if plate is None else _need_color(ctx.where("logo.plate"), plate)}


def normalize_layer(data, ctx) -> dict:
    """One theme object as a partial theme with every value checked. Colours become #rrggbb,
    paths of font and logo become absolute (relative ones count from ctx.base)."""
    _need_object(ctx, "", data, TOP_KEYS)
    out = {}
    if "description" in data:
        if data["description"] is None:
            _fail(_null_text(ctx, "description"))
        if not isinstance(data["description"], str):
            _fail(f"{ctx.where('description')}: needs a text, got {_type_name(data['description'])}")
        out["description"] = data["description"]
    if "colors" in data:
        colors = data["colors"]
        if colors is None:
            _fail(_null_text(ctx, "colors"))
        _need_object(ctx, "colors", colors, COLOR_KEYS)
        out["colors"] = {}
        for key, value in colors.items():
            if value is None:
                _fail(_null_text(ctx, f"colors.{key}"))
            out["colors"][key] = _need_color(ctx.where(f"colors.{key}"), value)
    if "series_colors" in data:
        sc = data["series_colors"]
        if sc is None:
            _fail(_null_text(ctx, "series_colors"))
        if not isinstance(sc, list) or not 1 <= len(sc) <= SERIES_MAX:
            _fail(f"{ctx.where('series_colors')}: needs a list of 1 to {SERIES_MAX} colours, got {sc!r}")
        out["series_colors"] = [_need_color(ctx.where(f"series_colors[{i}]"), v) for i, v in enumerate(sc)]
    if "text_scale" in data:
        out["text_scale"] = _need_scale(ctx, "text_scale", data["text_scale"], TEXT_SCALE_RANGE)
    if "line_scale" in data:
        out["line_scale"] = _need_scale(ctx, "line_scale", data["line_scale"], LINE_SCALE_RANGE)
    if "font" in data:
        out["font"] = _normalize_font(ctx, data["font"])
    if "logo" in data:
        out["logo"] = _normalize_logo(ctx, data["logo"])
    return out


def base_theme() -> dict:
    """`light` in the full shape, the base of every merge."""
    b = BUILTIN["light"]
    return {"colors": dict(b["colors"]), "series_colors": list(b["series_colors"]),
            "text_scale": b["text_scale"], "line_scale": b["line_scale"], "font": None, "logo": None}


def merge(theme: dict, layer: dict) -> dict:
    """A new full theme: `layer` on top of `theme`. `colors` key by key, the rest as a whole."""
    out = {"colors": {**theme["colors"], **layer.get("colors", {})},
           "series_colors": list(layer.get("series_colors", theme["series_colors"])),
           "text_scale": layer.get("text_scale", theme["text_scale"]),
           "line_scale": layer.get("line_scale", theme["line_scale"]),
           "font": layer["font"] if "font" in layer else theme["font"],
           "logo": layer["logo"] if "logo" in layer else theme["logo"]}
    return out


# ── finding a theme ─────────────────────────────────────────────────────────

def folder() -> Path:
    """The folder of own themes: $SIMFILM_THEMES, else ~/.config/simfilm/themes."""
    env = os.environ.get("SIMFILM_THEMES")
    return Path(env).expanduser() if env else Path.home() / ".config" / "simfilm" / "themes"


def is_path(text: str) -> bool:
    return "/" in text or "\\" in text or text.lower().endswith(".json")


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read_theme_file(path) -> dict:
    """The JSON object of a theme file, or a BoardError."""
    path = Path(path)
    try:
        if not _is_file(path):
            _fail(f"theme {path}: no such file")
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        line = getattr(exc, "lineno", None)
        detail = getattr(exc, "msg", str(exc))
        _fail(f"theme {path}: " + (f"line {line}: {detail}" if line else detail))
    except RecursionError:
        _fail(f"theme {path}: the JSON is nested too deeply")
    except OSError as exc:
        _fail(f"theme {path}: {exc.strerror or exc}")
    return data


def _file_layer(path: Path, check_files=True) -> dict:
    data = read_theme_file(path)
    if not isinstance(data, dict):
        _fail(f"theme {path}: needs a JSON object, got {_type_name(data)}")
    layer = normalize_layer(data, _Ctx(path.resolve().parent, file=str(path), check_files=check_files))
    return {"kind": "file", "name": path.stem, "file": str(path.resolve()), "sha256": sha256_file(path),
            "data": layer}


def _named_layer(name: str) -> dict:
    if name in BUILTIN:
        own = folder() / f"{name}.json"
        try:
            found = _is_file(own)
        except OSError:                                  # a folder that cannot be entered has no say here
            found = False
        if found:
            _fail(f"{own}: {name!r} is a built-in theme; rename the file")
        return {"kind": "built-in", "name": name, "data": _builtin_layer(name)}
    if not NAME_RE.match(name):
        _fail(f"theme {name!r}: not a theme name (a-z, 0-9, _ and -, at most 40 characters) and not a "
              f"path; a path has a / or ends in .json")
    own = folder() / f"{name}.json"
    try:
        found = _is_file(own)
    except OSError as exc:
        _fail(f"theme {own}: {exc.strerror or exc}")
    if found:
        return _file_layer(own)
    similar = difflib.get_close_matches(name, list(BUILTIN) + [p.stem for p in _own_files()], n=3)
    hint = f"; similar: {', '.join(similar)}" if similar else ""
    _fail(f"theme {name!r}: not a built-in theme ({', '.join(BUILTIN)}) and no {name}.json in "
          f"{folder()}{hint}")


def _builtin_layer(name: str) -> dict:
    b = BUILTIN[name]
    return {"colors": dict(b["colors"]), "series_colors": list(b["series_colors"]),
            "text_scale": b["text_scale"], "line_scale": b["line_scale"]}


def _own_files() -> list:
    def usable(path) -> bool:
        try:
            return _is_file(path)
        except OSError:                 # one bad entry does not hide the other themes
            return False
    try:
        return sorted(p for p in folder().glob("*.json") if usable(p))
    except OSError:
        return []


def load_layers(spec, base_dir, inline_name="storyboard", check_files=True) -> list:
    """The layers a theme value names, in order: a name, a file path, an object, or a list of
    these. A relative path counts from base_dir. Each layer is {kind, name, data[, file, sha256]}."""
    if spec is None:
        _fail("theme: null is not allowed here; leave the key out or name a theme")
    items = spec if isinstance(spec, list) else [spec]
    if isinstance(spec, list) and not spec:
        _fail("theme: the list is empty; name at least one theme")
    out = []
    for i, item in enumerate(items):
        where = f"theme[{i}]" if isinstance(spec, list) else "theme"
        if isinstance(item, str):
            if not item.strip():
                _fail(f"{where}: needs a theme name or a file, got an empty text")
            if is_path(item):
                p = Path(item).expanduser()
                out.append(_file_layer(p if p.is_absolute() else Path(base_dir) / p, check_files))
            else:
                out.append(_named_layer(item))
        elif isinstance(item, dict):
            ctx = _Ctx(base_dir, check_files=check_files)
            out.append({"kind": "inline", "name": inline_name, "data": normalize_layer(item, ctx)})
        elif isinstance(item, list):
            _fail(f"{where}: a list inside a list is not allowed; write one flat list")
        else:
            _fail(f"{where}: needs a theme name, a file or an object, got {_type_name(item)}")
    return out


def split_cli(text: str) -> list:
    """"dark,lab.json" from the command line as ["dark", "lab.json"]."""
    parts = [p.strip() for p in str(text).split(",")]
    if not all(parts):
        _fail(f"--theme {text!r}: an empty name between commas")
    return parts


def check_spec(spec) -> None:
    """The shape of a storyboard's `theme` without looking at any file: for board.validate."""
    _check_shape(spec)


def _check_shape(spec) -> None:
    if spec is None:
        _fail("theme: null is not allowed here; leave the key out or name a theme")
    items = spec if isinstance(spec, list) else [spec]
    if isinstance(spec, list) and not spec:
        _fail("theme: the list is empty; name at least one theme")
    for i, item in enumerate(items):
        where = f"theme[{i}]" if isinstance(spec, list) else "theme"
        if isinstance(item, str):
            if not item.strip():
                _fail(f"{where}: needs a theme name or a file, got an empty text")
        elif isinstance(item, dict):
            normalize_layer(item, _Ctx(None, check_files=False))
        elif isinstance(item, list):
            _fail(f"{where}: a list inside a list is not allowed; write one flat list")
        else:
            _fail(f"{where}: needs a theme name, a file or an object, got {_type_name(item)}")


def resolve(layers: list) -> dict:
    """The full theme: the layers merged left to right over `light`."""
    theme = base_theme()
    for layer in layers:
        theme = merge(theme, layer["data"])
    return theme


def default() -> dict:
    return base_theme()


def layer_records(layers: list) -> list:
    """What job.json keeps of each layer: the name, and for a file its path and sha256."""
    out = []
    for layer in layers:
        rec = {"kind": layer["kind"], "name": layer["name"]}
        if layer["kind"] == "file":
            rec.update(file=layer["file"], sha256=layer["sha256"])
        out.append(rec)
    return out


def display_name(layers: list) -> str:
    return ",".join(layer["name"] for layer in layers)


# ── the full shape (theme.json of a run, `themes NAME --json`) ──────────────

def full_shape(theme: dict, files: dict | None = None) -> dict:
    """The full shape of a theme as written to a file. files maps an absolute path of a font or
    logo to the (relative) name to write; without it the absolute paths stay."""
    def name(p):
        return (files or {}).get(p, p)
    font = theme.get("font")
    logo = theme.get("logo")
    return {
        "colors": {k: theme["colors"][k] for k in COLOR_KEYS},
        "series_colors": list(theme["series_colors"]),
        "text_scale": theme["text_scale"], "line_scale": theme["line_scale"],
        "font": None if font is None else {"regular": name(font["regular"]),
                                           "bold": None if font.get("bold") is None else name(font["bold"])},
        "logo": None if logo is None else {"file": name(logo["file"]), "place": logo["place"],
                                           "plate": logo.get("plate")},
    }


def load_staged(path) -> dict:
    """The theme of a staged `theme.json` (or any theme file) as a full theme: its paths count
    from its own folder, and a null clears font or logo."""
    layer = _file_layer(Path(path))
    return merge(base_theme(), layer["data"])


def load_file(path) -> dict:
    """A theme file merged over `light`."""
    return load_staged(path)


# ── what `themes` shows ─────────────────────────────────────────────────────

def list_themes() -> list:
    """[{name, origin, description, error}] for the built-in themes and the files of the
    theme folder. A broken own file is listed with its error."""
    out = [{"name": n, "origin": "built-in", "description": BUILTIN[n]["description"], "error": None}
           for n in BUILTIN]
    for p in _own_files():
        rec = {"name": p.stem, "origin": str(p), "description": "", "error": None}
        try:
            if p.stem in BUILTIN:
                _fail(f"{p}: {p.stem!r} is a built-in theme; rename the file")
            if not NAME_RE.match(p.stem):
                _fail(f"{p}: the name {p.stem!r} is not a theme name (a-z, 0-9, _ and -, at most 40)")
            rec["description"] = _file_layer(p)["data"].get("description", "")
        except BoardError as exc:
            rec["error"] = str(exc)
        out.append(rec)
    return out


def describe(theme: dict) -> list:
    """Lines for `themes NAME`: curve colours with position, value and contrast, the other
    colours with their contrast, scales, font, logo."""
    bg = theme["colors"]["plot"]
    lines = ["curve colours (position, value, contrast against the plot colour):"]
    for i, c in enumerate(theme["series_colors"], 1):
        lines.append(f"  {i:2}  {c}  {contrast(c, bg):5.1f}")
    lines.append("colours (value, contrast against the colour named):")
    for key in COLOR_KEYS:
        value = theme["colors"][key]
        against = CONTRAST_AGAINST.get(key)
        if against:
            lines.append(f"  {key:13} {value}  {contrast(value, theme['colors'][against]):5.1f}  "
                         f"against {against}")
        else:
            lines.append(f"  {key:13} {value}")
    lines.append(f"text_scale {theme['text_scale']:g}, line_scale {theme['line_scale']:g}")
    font = theme.get("font")
    if font:
        lines.append(f"font: {font['regular']}" + (f", bold {font['bold']}" if font.get("bold") else ""))
    else:
        lines.append("font: DejaVu Sans (the default)")
    logo = theme.get("logo")
    if logo:
        lines.append(f"logo: {logo['file']}, {logo['place']}"
                     + (f", plate {logo['plate']}" if logo.get("plate") else ""))
    else:
        lines.append("logo: none")
    return lines
