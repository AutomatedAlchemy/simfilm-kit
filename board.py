"""Storyboard and film-folder logic of simfilm. Standard library only.

main.py uses this module to validate storyboards, to read film/ folders and to write a
storyboard with `new`; the worker uses the same module for the sync mapping and the
frame choice, so both sides follow one rule.

Conventions
-----------
- A storyboard maps video time onto the sync quantity tau. Output frame n of N shows
  tau(n) = map(n / (N - 1)), so the first frame shows `from` and the last frame `to`.
- `segments` stretch parts of the range: segment i runs from the previous `until` (or
  `from`) to its own `until` and takes `share` of the duration. The rest of the range
  after the last `until` takes the rest of the duration.
- A panel shows the last snapshot whose sync value is <= tau. Before the first value it
  shows the first snapshot; after the last value it holds the last one.
- rect is [x, y, w, h] in fractions of the frame, origin top left.
"""
from __future__ import annotations

import array
import ast
import bisect
import csv
import json
import math
import struct
import textwrap
from pathlib import Path

STORYBOARD_VERSION = 1
PANEL_KINDS = ("frames", "field", "profile", "curve", "text")
SOURCE_KINDS = ("frames", "field", "profile")
TOP_KEYS = {"version", "size", "fps", "duration_s", "title", "sync", "panels", "captions",
            "footer", "end_note", "lang", "readout", "theme"}
SYNC_KEYS = {"quantity", "from", "to", "segments", "mixed_units"}
PANEL_KEYS = {"id", "kind", "source", "rect", "sync_column", "label", "field", "profile",
              "curve", "text"}
FIELD_KEYS = {"cmap", "vmin", "vmax", "interpolate", "label"}
CURVE_LOOK_KEYS = {"color", "width", "style"}
PROFILE_KEYS = {"xlim", "ylim", "reference", "xlabel", "ylabel", "legend", "legend_loc", "color", "width"}
CURVE_KEYS = {"x", "y", "xscale", "yscale", "logx", "logy", "ghost", "xlabel", "ylabel",
              "guides", "xlim", "ylim", "series", "label", "marker", "legend_loc"} | CURVE_LOOK_KEYS
SERIES_KEYS = {"source", "x", "y", "label"} | CURVE_LOOK_KEYS
GUIDE_KEYS = {"slope", "label", "at", "series", "x_range"}
TEXT_KEYS = {"body"}
LANGS = ("de", "en")
END_NOTES = {"de": "Ende des Laufs", "en": "end of run"}
MARKERS = ("snapshot", "tau")
READOUTS = ("snapshot", "tau")
LEGEND_LOCS = ("best", "upper right", "upper left", "lower left", "lower right", "right",
               "center left", "center right", "lower center", "upper center", "center",
               "outside")
# Units and column names whose values count things: the readout shows whole numbers.
COUNT_UNITS = {"sweeps", "sweep", "mcs", "steps", "step", "schritte", "schritt", "frames",
               "frame", "zeitschritte", "zeitschritt", "bilder"}
COUNT_COLUMNS = {"step", "timestep", "frame", "sweep", "sweeps", "mcs"}
# Margins of the image panels in inches (left, bottom, right, top), shared by film.py and
# the layout of `new`. The label band above the axes is LABEL_IN high.
LABEL_IN = 0.5
FIELD_MARGINS_AXES = (0.95, 0.75, 1.55, 0.1)
FIELD_MARGINS_PLAIN = (0.12, 0.12, 1.55, 0.1)
FRAMES_MARGINS = (0.08, 0.08, 0.08, 0.08)


def field_margins(has_axes: bool, mfac: float = 1.0) -> tuple:
    """Margins (left, bottom, right, top; inches) of a field panel. A theme with larger tick
    and axis text (themes.margin_factor) widens the left and bottom margin of a field with axes
    and the right margin, where the colour bar's tick labels sit."""
    left, bottom, right, top = FIELD_MARGINS_AXES if has_axes else FIELD_MARGINS_PLAIN
    if has_axes:
        left, bottom = left * mfac, bottom * mfac
    return (left, bottom, right * mfac, top)
MIN_FRAMES_PER_S = 5.0        # warn below this many different source frames per film second
MIN_FILL = 0.6                # warn when a panel's drawing fills less of its rect
SCALE_TOLERANCE = 0.1         # field panels with the same unit: px per unit within 10 %
DRAFT_SHORT = 480            # a draft has this many pixels on its short side
DRAFT_FPS = 15
FIG_SHORT_IN = 10.8          # the short side of the figure in inches: dpi = short side / 10.8
STACKED_BELOW = 1.25         # width / height below this: header in two lines, panels stacked
HEADER_IN = 1.1              # height of the two-line header (inches, at text_scale 1)
BOTTOM_IN = 1.25             # room for a two-line caption and the footer (inches)
MIN_STACK_IMAGE_IN = 2.0     # `new` refuses a layout whose smallest image would be smaller
MIN_STACK_CURVE_IN = 3.4     # a curve panel of a stacked layout is at least this high
TEXT_TOP_IN = 0.2            # film.py TextPanel: the first line starts this far below the panel top,
TEXT_TOP_LABEL_IN = 0.75     # or this far when the panel has a label
TEXT_SIDE_IN = 0.4           # film.py TextPanel: the lines wrap this much narrower than the panel
TEXT_CHAR_EM = 0.56          # film.py TextPanel: an average character is this many times the font size wide
TEXT_LINE_EM = 1.4           # film.py TextPanel: the distance of two lines, times the font size
TEXT_PAD_IN = 0.15           # room under the last line of a text panel in a stacked layout
SIZE_NAMES = {"wide": (1920, 1080), "16:9": (1920, 1080), "square": (1080, 1080),
              "1:1": (1080, 1080), "4:5": (1080, 1350), "portrait": (1080, 1920),
              "9:16": (1080, 1920)}
SIZE_MIN, SIZE_MAX = 64, 7680
WIDE_TOP, WIDE_BOTTOM = 0.085, 0.92     # the band the panels of a wide film take (fit_layout)
MAX_FPS = 120
MAX_FRAMES = 20000
# Colour map names of matplotlib 3.10 and 3.11 (3.11 adds only okabe_ito, left out; each also exists with the suffix "_r"). main.py has
# no matplotlib, so validation checks against this list before a run folder is made.
CMAPS = frozenset("""
Accent Blues BrBG BuGn BuPu CMRmap Dark2 GnBu Grays Greens Greys OrRd Oranges PRGn Paired
Pastel1 Pastel2 PiYG PuBu PuBuGn PuOr PuRd Purples RdBu RdGy RdPu RdYlBu RdYlGn Reds Set1
Set2 Set3 Spectral Wistia YlGn YlGnBu YlOrBr YlOrRd afmhot autumn berlin binary bone brg bwr
cividis cool coolwarm copper cubehelix flag gist_earth gist_gray gist_grey gist_heat gist_ncar
gist_rainbow gist_stern gist_yarg gist_yerg gnuplot gnuplot2 gray grey hot hsv inferno jet
magma managua nipy_spectral ocean pink plasma prism rainbow seismic spring summer tab10 tab20
tab20b tab20c terrain turbo twilight twilight_shifted vanimo viridis winter
""".split())


class BoardError(Exception):
    """A storyboard or a film folder that cannot be used; the message names the field."""


# ── small helpers ───────────────────────────────────────────────────────────

def _is_num(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _type_name(value) -> str:
    return type(value).__name__ if value is not None else "null"


def _need_num(where: str, value, *, positive=False, allow_none=False):
    if value is None and allow_none:
        return
    if not _is_num(value):
        raise BoardError(f"{where}: needs a number, got {value!r}")
    if positive and value <= 0:
        raise BoardError(f"{where}: must be above 0, got {value!r}")


def _need_str(where: str, value, *, allow_none=True):
    if value is None and allow_none:
        return
    if not isinstance(value, str):
        raise BoardError(f"{where}: needs a text, got {_type_name(value)}")


def _need_bool(where: str, value):
    if value is not None and not isinstance(value, bool):
        raise BoardError(f"{where}: needs true or false, got {value!r}")


def _need_dict(where: str, value, keys):
    if not isinstance(value, dict):
        raise BoardError(f"{where}: needs an object, got {_type_name(value)}")
    unknown = sorted(set(value) - set(keys))
    if unknown:
        raise BoardError(f"{where}.{unknown[0]}: unknown field; allowed: {', '.join(sorted(keys))}")


def known_cmap(name: str) -> bool:
    return name in CMAPS or (name.endswith("_r") and name[:-2] in CMAPS)


def _need_cmap(where: str, value):
    if value is None:
        return
    _need_str(where, value)
    if not known_cmap(value):
        close = sorted(n for n in CMAPS if n.lower().startswith(value.lower()[:3]))[:6]
        hint = f"; similar: {', '.join(close)}" if close else "; for example viridis, RdBu_r, gray"
        raise BoardError(f"{where}: unknown colour map {value!r}{hint}")


def _need_range(where: str, value):
    if value is None:
        return
    if (not isinstance(value, list) or len(value) != 2 or not all(_is_num(v) for v in value)
            or not value[0] < value[1]):
        raise BoardError(f"{where}: needs [low, high] with low < high, got {value!r}")


# ── validation ──────────────────────────────────────────────────────────────

def validate(board) -> dict:
    """Check a storyboard dict. Returns it; raises BoardError naming the first wrong field."""
    _need_dict("storyboard", board, TOP_KEYS)
    if board.get("version") != STORYBOARD_VERSION:
        raise BoardError(f"version: must be {STORYBOARD_VERSION}, got {board.get('version')!r}")
    size = board.get("size")
    if isinstance(size, str):
        board["size"] = size = list(parse_size(size))        # a name means its pixels
    if (not isinstance(size, list) or len(size) != 2
            or not all(isinstance(v, int) and not isinstance(v, bool) for v in size)):
        raise BoardError(f"size: needs [width, height] in pixels or a name ({size_names()}), got {size!r}")
    for name, v in zip(("width", "height"), size):
        if v < SIZE_MIN or v > SIZE_MAX:
            raise BoardError(f"size: {name} {v} is outside {SIZE_MIN}..{SIZE_MAX}")
        if v % 2:
            raise BoardError(f"size: {name} {v} is odd; H.264 with yuv420p needs even sizes")
    _need_num("fps", board.get("fps"), positive=True)
    if board["fps"] > MAX_FPS:
        raise BoardError(f"fps: at most {MAX_FPS}, got {board['fps']}")
    _need_num("duration_s", board.get("duration_s"), positive=True)
    n = frame_count(board["fps"], board["duration_s"])
    if n < 2:
        raise BoardError(f"duration_s: {board['duration_s']} s at {board['fps']} fps gives {n} frame(s); "
                         f"a film needs at least 2")
    if n > MAX_FRAMES:
        raise BoardError(f"duration_s: {n} frames is more than {MAX_FRAMES}")
    if "theme" in board:
        _themes().check_spec(board["theme"])
    _need_str("title", board.get("title"))
    _need_str("footer", board.get("footer"))
    _need_str("end_note", board.get("end_note"))
    if board.get("lang") is not None and board["lang"] not in LANGS:
        raise BoardError(f"lang: must be one of {', '.join(LANGS)}, got {board['lang']!r}")
    if board.get("readout") is not None and board["readout"] not in READOUTS:
        raise BoardError(f"readout: must be one of {', '.join(READOUTS)}, got {board['readout']!r}")

    sync = board.get("sync")
    if sync is None:
        raise BoardError("sync: missing; needs at least {\"quantity\": \"t\"}")
    _need_dict("sync", sync, SYNC_KEYS)
    if not isinstance(sync.get("quantity"), str) or not sync["quantity"]:
        raise BoardError(f"sync.quantity: needs a column name such as \"t\" or \"strain\", "
                         f"got {sync.get('quantity')!r}")
    _need_bool("sync.mixed_units", sync.get("mixed_units"))
    _need_num("sync.from", sync.get("from"), allow_none=True)
    _need_num("sync.to", sync.get("to"), allow_none=True)
    if sync.get("from") is not None and sync.get("to") is not None and not sync["from"] < sync["to"]:
        raise BoardError(f"sync.to: must be above sync.from ({sync['from']}), got {sync['to']}")
    segments = sync.get("segments") or []
    if not isinstance(segments, list):
        raise BoardError(f"sync.segments: needs a list, got {_type_name(segments)}")
    total = 0.0
    last_until = None
    for i, seg in enumerate(segments):
        where = f"sync.segments[{i}]"
        _need_dict(where, seg, {"until", "share"})
        _need_num(f"{where}.until", seg.get("until"))
        _need_num(f"{where}.share", seg.get("share"), positive=True)
        if last_until is not None and not seg["until"] > last_until:
            raise BoardError(f"{where}.until: must be above the previous until ({last_until}), "
                             f"got {seg['until']}")
        last_until = seg["until"]
        total += seg["share"]
    if total > 1 + 1e-9:
        raise BoardError(f"sync.segments: the shares add up to {total:g}; at most 1")

    panels = board.get("panels")
    if not isinstance(panels, list) or not panels:
        raise BoardError("panels: needs a list with at least one panel")
    ids = set()
    for i, panel in enumerate(panels):
        where = f"panels[{i}]"
        _need_dict(where, panel, PANEL_KEYS)
        pid = panel.get("id")
        if not isinstance(pid, str) or not pid:
            raise BoardError(f"{where}.id: needs a non-empty text, got {pid!r}")
        if pid in ids:
            raise BoardError(f"{where}.id: {pid!r} is used twice")
        ids.add(pid)
        kind = panel.get("kind")
        if kind not in PANEL_KINDS:
            raise BoardError(f"{where}.kind: must be one of {', '.join(PANEL_KINDS)}, got {kind!r}")
        if kind == "text":
            if panel.get("source") is not None:
                raise BoardError(f"{where}.source: a text panel has no source")
        elif kind == "curve" and panel.get("source") is None and (panel.get("curve") or {}).get("series"):
            pass
        elif not isinstance(panel.get("source"), str) or not panel["source"]:
            raise BoardError(f"{where}.source: needs KIT:RUN, a run folder or a film folder, "
                             f"got {panel.get('source')!r}")
        rect = panel.get("rect")
        if not isinstance(rect, list) or len(rect) != 4 or not all(_is_num(v) for v in rect):
            raise BoardError(f"{where}.rect: needs [x, y, width, height] as fractions, got {rect!r}")
        x, y, w, h = rect
        if w <= 0 or h <= 0:
            raise BoardError(f"{where}.rect: width and height must be above 0, got {rect!r}")
        if x < -1e-9 or y < -1e-9 or x + w > 1 + 1e-9 or y + h > 1 + 1e-9:
            raise BoardError(f"{where}.rect: {rect!r} reaches outside the frame (0..1)")
        _need_str(f"{where}.sync_column", panel.get("sync_column"))
        _need_str(f"{where}.label", panel.get("label"))
        if panel.get("field") is not None:
            f = panel["field"]
            _need_dict(f"{where}.field", f, FIELD_KEYS)
            _need_cmap(f"{where}.field.cmap", f.get("cmap"))
            _need_num(f"{where}.field.vmin", f.get("vmin"), allow_none=True)
            _need_num(f"{where}.field.vmax", f.get("vmax"), allow_none=True)
            if f.get("vmin") is not None and f.get("vmax") is not None and not f["vmin"] < f["vmax"]:
                raise BoardError(f"{where}.field.vmax: must be above vmin")
            _need_bool(f"{where}.field.interpolate", f.get("interpolate"))
            _need_str(f"{where}.field.label", f.get("label"))
        if panel.get("profile") is not None:
            p = panel["profile"]
            _need_dict(f"{where}.profile", p, PROFILE_KEYS)
            _need_range(f"{where}.profile.xlim", p.get("xlim"))
            _need_range(f"{where}.profile.ylim", p.get("ylim"))
            _need_bool(f"{where}.profile.reference", p.get("reference"))
            _need_str(f"{where}.profile.xlabel", p.get("xlabel"))
            _need_str(f"{where}.profile.ylabel", p.get("ylabel"))
            leg = p.get("legend")
            if leg is not None and (not isinstance(leg, list) or not 1 <= len(leg) <= 2
                                    or not all(isinstance(v, str) for v in leg)):
                raise BoardError(f"{where}.profile.legend: needs [\"simulation label\", "
                                 f"\"reference label\"], got {leg!r}")
            _need_legend_loc(f"{where}.profile.legend_loc", p.get("legend_loc"))
            _need_curve_look(f"{where}.profile", p)
        if panel.get("curve") is not None:
            _validate_curve(f"{where}.curve", panel["curve"], kind,
                            has_source=bool(panel.get("source")))
        elif kind == "curve":
            raise BoardError(f"{where}.curve: a curve panel needs {{\"y\": COLUMN}}")
        if panel.get("text") is not None:
            t = panel["text"]
            _need_dict(f"{where}.text", t, TEXT_KEYS)
            _need_str(f"{where}.text.body", t.get("body"))
        elif kind == "text":
            raise BoardError(f"{where}.text: a text panel needs {{\"body\": \"...\"}}")
    for i in range(len(panels)):
        for j in range(i + 1, len(panels)):
            if overlap(panels[i]["rect"], panels[j]["rect"]) > 1e-9:
                raise BoardError(f"panels[{j}].rect: panel {panels[j]['id']!r} overlaps panel "
                                 f"{panels[i]['id']!r}")
    captions = board.get("captions") or []
    if not isinstance(captions, list):
        raise BoardError(f"captions: needs a list, got {_type_name(captions)}")
    for i, cap in enumerate(captions):
        where = f"captions[{i}]"
        _need_dict(where, cap, {"from", "to", "text"})
        _need_num(f"{where}.from", cap.get("from"))
        _need_num(f"{where}.to", cap.get("to"))
        if not cap["from"] < cap["to"]:
            raise BoardError(f"{where}.to: must be above from ({cap['from']}), got {cap['to']}")
        _need_str(f"{where}.text", cap.get("text"), allow_none=False)
    return board


def _validate_curve(where: str, c, kind: str, has_source: bool = True) -> None:
    _need_dict(where, c, CURVE_KEYS)
    for key in ("x", "xlabel", "ylabel", "label"):
        _need_str(f"{where}.{key}", c.get(key))
    if c.get("marker") is not None and c["marker"] not in MARKERS:
        raise BoardError(f"{where}.marker: must be one of {', '.join(MARKERS)}, got {c['marker']!r}")
    _need_legend_loc(f"{where}.legend_loc", c.get("legend_loc"))
    _need_curve_look(where, c)
    series = c.get("series")
    if series is not None:
        if not isinstance(series, list) or not series:
            raise BoardError(f"{where}.series: needs a list with at least one entry")
        for i, s in enumerate(series):
            _need_dict(f"{where}.series[{i}]", s, SERIES_KEYS)
            _need_str(f"{where}.series[{i}].source", s.get("source"), allow_none=False)
            _need_str(f"{where}.series[{i}].x", s.get("x"))
            _need_str(f"{where}.series[{i}].y", s.get("y"), allow_none=False)
            _need_str(f"{where}.series[{i}].label", s.get("label"))
            _need_curve_look(f"{where}.series[{i}]", s)
    elif kind == "curve" and (not isinstance(c.get("y"), str) or not c.get("y")):
        raise BoardError(f"{where}.y: needs the name of a column, got {c.get('y')!r}")
    else:
        _need_str(f"{where}.y", c.get("y"))
    for key in ("xscale", "yscale"):
        if c.get(key) is not None:
            _need_num(f"{where}.{key}", c[key])
            if c[key] == 0:
                raise BoardError(f"{where}.{key}: must not be 0")
    for key in ("logx", "logy", "ghost"):
        _need_bool(f"{where}.{key}", c.get(key))
    _need_range(f"{where}.xlim", c.get("xlim"))
    _need_range(f"{where}.ylim", c.get("ylim"))
    guides = c.get("guides") or []
    if not isinstance(guides, list):
        raise BoardError(f"{where}.guides: needs a list")
    if guides and not (c.get("logx") and c.get("logy")):
        raise BoardError(f"{where}.guides: slope guides need log-log axes; set logx and logy to true")
    n_series = (1 if has_source and c.get("y") else 0) + len(series or [])
    for i, g in enumerate(guides):
        _need_dict(f"{where}.guides[{i}]", g, GUIDE_KEYS)
        _need_num(f"{where}.guides[{i}].slope", g.get("slope"))
        _need_str(f"{where}.guides[{i}].label", g.get("label"))
        if g.get("series") is not None:
            k = g["series"]
            if not isinstance(k, int) or isinstance(k, bool) or not 0 <= k < n_series:
                raise BoardError(f"{where}.guides[{i}].series: needs the index of a series of this "
                                 f"panel (0..{n_series - 1}), got {k!r}")
        if g.get("at") is not None:
            at = g["at"]
            if not isinstance(at, list) or len(at) != 2 or not all(_is_num(v) and v > 0 for v in at):
                raise BoardError(f"{where}.guides[{i}].at: needs [x, y] above 0, got {at!r}")
        xr = g.get("x_range")
        if xr is not None and (not isinstance(xr, list) or len(xr) != 2
                               or not all(_is_num(v) and v > 0 for v in xr) or not xr[0] < xr[1]):
            raise BoardError(f"{where}.guides[{i}].x_range: needs [x0, x1] with 0 < x0 < x1, got {xr!r}")


def _need_curve_look(where: str, d: dict) -> None:
    """The keys color, width and style of one curve (or profile line); null leaves them out."""
    th = _themes()
    color = d.get("color")
    if color is not None:
        if isinstance(color, bool) or not (isinstance(color, int) and color >= 1
                                           or th.normalize_color(color)):
            raise BoardError(f"{where}.color: needs a position (1, 2, ...) or a colour, got {color!r}")
    width = d.get("width")
    if width is not None and (not _is_num(width) or not 1 <= width <= 8):
        raise BoardError(f"{where}.width: needs a number from 1 to 8 (pt), got {width!r}")
    style = d.get("style")
    if style is not None and style not in th.STYLE_NAMES:
        raise BoardError(f"{where}.style: must be one of {', '.join(th.STYLE_NAMES)}, "
                         f"got {style!r}")


def _themes():
    """The themes module, imported when needed: board.py is read as `simfilm.board` by the kit
    and as `board` by the engine, and themes.py imports BoardError from it."""
    try:
        from . import themes
    except ImportError:
        import themes
    return themes


def _need_legend_loc(where: str, value) -> None:
    if value is not None and value not in LEGEND_LOCS:
        raise BoardError(f"{where}: must be one of {', '.join(LEGEND_LOCS)}, got {value!r}")


def overlap(a, b) -> float:
    """Area shared by two rects [x, y, w, h]."""
    dx = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    dy = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return max(dx, 0.0) * max(dy, 0.0)


def size_names() -> str:
    return "wide or 16:9, square or 1:1, 4:5, portrait or 9:16, or WIDTHxHEIGHT"


def parse_size(text: str) -> tuple:
    """(width, height) of a size name (wide, square, 4:5, portrait, ...) or of WIDTHxHEIGHT.
    Raises BoardError with the list of names."""
    key = str(text).strip().lower().replace("×", "x")
    if key in SIZE_NAMES:
        return SIZE_NAMES[key]
    parts = key.split("x")
    if len(parts) == 2 and all(p.isdigit() for p in parts):
        w, h = int(parts[0]), int(parts[1])
        for name, v in (("width", w), ("height", h)):
            if v < SIZE_MIN or v > SIZE_MAX:
                raise BoardError(f"size {text!r}: {name} {v} is outside {SIZE_MIN}..{SIZE_MAX}; use {size_names()}")
            if v % 2:
                raise BoardError(f"size {text!r}: {name} {v} is odd; H.264 with yuv420p needs even sizes; use {size_names()}")
        return w, h
    raise BoardError(f"size {text!r}: not a size; use {size_names()}")


def even_div(n: int, d: int = 1) -> int:
    """n / d rounded to the nearest even number, halves upwards (405 becomes 406); at least 2."""
    return max(2, (n + d) // (2 * d) * 2)


def fig_geometry(size) -> tuple:
    """(dpi, figure width in inches, figure height in inches). The short side of the figure is
    always 10.8 in, so a draft and a final film share one layout. A wide film is 10.8 in high."""
    w, h = int(size[0]), int(size[1])
    if w >= h:
        dpi = h / FIG_SHORT_IN
        return dpi, w / dpi, FIG_SHORT_IN
    dpi = w / FIG_SHORT_IN
    return dpi, FIG_SHORT_IN, h / dpi


def is_stacked(size) -> bool:
    """True for a square or portrait film (width / height below 1.25): the header has two lines
    and `new` stacks the panels."""
    return size[0] / size[1] < STACKED_BELOW


def draft_size(size) -> list:
    """The size of a draft: the short side becomes 480, the long side follows, both rounded to
    the nearest even number (1920 x 1080 gives 854 x 480, 1080 x 1920 gives 480 x 854)."""
    w, h = int(size[0]), int(size[1])
    short = min(w, h)
    return [even_div(w * DRAFT_SHORT, short), even_div(h * DRAFT_SHORT, short)]


def frame_count(fps, duration_s) -> int:
    return int(round(float(fps) * float(duration_s)))


def output_settings(board: dict, draft: bool) -> dict:
    """Size, fps, duration and frame count of a render."""
    size = draft_size(board["size"]) if draft else list(board["size"])
    fps = DRAFT_FPS if draft else board["fps"]
    return {"size": size, "fps": fps, "duration_s": float(board["duration_s"]),
            "frames": frame_count(fps, board["duration_s"]), "draft": bool(draft)}


# ── the sync mapping ────────────────────────────────────────────────────────

def knots(board: dict, tau_from: float, tau_to: float) -> tuple:
    """(fractions, taus): piecewise-linear knots from video fraction 0..1 to tau."""
    if not tau_from < tau_to:
        raise BoardError(f"sync: the range {tau_from}..{tau_to} is empty; set sync.from and sync.to")
    fr = [0.0]
    ta = [float(tau_from)]
    for i, seg in enumerate((board.get("sync") or {}).get("segments") or []):
        until = float(seg["until"])
        if not tau_from < until <= tau_to:
            raise BoardError(f"sync.segments[{i}].until: {until} lies outside the range "
                             f"{tau_from}..{tau_to}")
        fr.append(fr[-1] + float(seg["share"]))
        ta.append(until)
    if ta[-1] < tau_to:
        if fr[-1] >= 1 - 1e-9:
            raise BoardError(f"sync.segments: the shares use the whole duration, but the range "
                             f"goes on from {ta[-1]} to {tau_to}; lower a share or end the last "
                             f"segment at {tau_to}")
        fr.append(1.0)
        ta.append(float(tau_to))
    else:
        if abs(fr[-1] - 1.0) > 1e-6:
            raise BoardError(f"sync.segments: the last segment ends at the end of the range, so the "
                             f"shares must add up to 1 (they add up to {fr[-1]:g})")
        fr[-1] = 1.0
    return fr, ta


def interp(x: float, xs, ys) -> float:
    """Linear interpolation on increasing xs, clamped at both ends."""
    if x <= xs[0]:
        return float(ys[0])
    if x >= xs[-1]:
        return float(ys[-1])
    k = bisect.bisect_right(xs, x) - 1
    k = min(k, len(xs) - 2)
    x0, x1 = xs[k], xs[k + 1]
    if x1 == x0:
        return float(ys[k + 1])
    return float(ys[k] + (ys[k + 1] - ys[k]) * (x - x0) / (x1 - x0))


def tau_at(fraction: float, kn) -> float:
    return interp(fraction, kn[0], kn[1])


def tau_series(n_frames: int, kn) -> list:
    """tau of each output frame: frame n sits at fraction n / (N - 1)."""
    if n_frames < 2:
        return [kn[1][0]] * n_frames
    return [tau_at(n / (n_frames - 1), kn) for n in range(n_frames)]


def choose(values, tau: float) -> tuple:
    """(k, a, ended) for a sorted sync column and tau.

    k is the last snapshot with value <= tau (0 before the first value); a in [0, 1] is
    the blend weight of snapshot k + 1 for a linear blend; ended is True after the last
    value (the source holds its last snapshot). Of equal values the last one counts, also
    before the first value, so rows left out of a sync column (Film.sync_values) are never
    chosen."""
    n = len(values)
    k = bisect.bisect_right(values, tau) - 1
    if k < 0:
        return bisect.bisect_right(values, values[0]) - 1, 0.0, False
    if k >= n - 1:
        return n - 1, 0.0, tau > values[-1]
    v0, v1 = values[k], values[k + 1]
    a = 0.0 if v1 <= v0 else (tau - v0) / (v1 - v0)
    return k, min(max(a, 0.0), 1.0), False


# ── film folders ────────────────────────────────────────────────────────────

def read_csv(path) -> tuple:
    """(header, rows of floats or texts) of a csv file; '#' lines are skipped."""
    with open(path, newline="", encoding="utf-8") as fh:
        lines = [line for line in fh if line.strip() and not line.lstrip().startswith("#")]
    reader = csv.reader(lines)
    header = [h.strip() for h in next(reader, [])]
    rows = []
    for row in reader:
        rows.append([_cell(v) for v in row])
    return header, rows


def _cell(text: str):
    """A number, NaN for an empty cell (a value that was not computed), else the text."""
    text = text.strip()
    if not text:
        return math.nan
    try:
        return float(text)
    except ValueError:
        return text


def column(header, rows, name, path="") -> list:
    """The numeric column `name`; BoardError naming the columns when it is absent."""
    if name not in header:
        raise BoardError(f"{path or 'csv'} has no column {name!r}; it has: {', '.join(header)}")
    i = header.index(name)
    out = []
    for r, row in enumerate(rows):
        v = row[i] if i < len(row) else ""
        if not isinstance(v, float):
            raise BoardError(f"{path or 'csv'}: column {name!r} row {r + 1} is not a number: {v!r}")
        out.append(v)
    return out


def npy_header(path) -> tuple:
    """(dtype, shape, data offset in bytes) from the header of a .npy file, without numpy."""
    try:
        with open(path, "rb") as fh:
            magic = fh.read(6)
            if magic != b"\x93NUMPY":
                raise BoardError(f"{path} is not a .npy file")
            major = fh.read(2)[0]
            if major == 1:
                hlen = struct.unpack("<H", fh.read(2))[0]
                offset = 10 + hlen
            else:
                hlen = struct.unpack("<I", fh.read(4))[0]
                offset = 12 + hlen
            raw = fh.read(hlen)
        if len(raw) != hlen:
            raise ValueError("short header")
        header = ast.literal_eval(raw.decode("latin1"))
        descr, shape = header["descr"], tuple(int(v) for v in header["shape"])
    except BoardError:
        raise
    except (SyntaxError, ValueError, KeyError, TypeError, IndexError, struct.error) as exc:
        raise BoardError(f"{path}: damaged .npy header ({type(exc).__name__})") from None
    return descr, shape, offset


def npy_range(path) -> tuple | None:
    """(min, max) of the finite values of a little-endian float32 or float64 .npy file,
    read without numpy; None for another dtype or when no value is finite."""
    descr, shape, offset = npy_header(path)
    code = {"<f4": "f", "<f8": "d"}.get(descr if isinstance(descr, str) else "")
    if code is None:
        return None
    data = array.array(code)
    with open(path, "rb") as fh:
        fh.seek(offset)
        data.frombytes(fh.read(math.prod(shape) * data.itemsize))
    finite = [v for v in data if math.isfinite(v)]
    return (min(finite), max(finite)) if finite else None


def npy_shape(path) -> tuple:
    """(dtype, shape) from the header of a .npy file, without numpy."""
    descr, shape, _ = npy_header(path)
    return descr, shape


def npy_problem(path):
    """A text when the .npy file is damaged or shorter than its header says, else None."""
    try:
        descr, shape, offset = npy_header(path)
    except BoardError as exc:
        return str(exc)
    if isinstance(descr, str) and len(descr) >= 3 and descr[2:].isdigit():
        need = offset + math.prod(shape) * int(descr[2:])
        have = Path(path).stat().st_size
        if have < need:
            return f"{path} is truncated: {have} bytes, the header {shape} {descr} needs {need}"
    return None


def png_size(path) -> tuple:
    """(width, height) from a PNG header."""
    with open(path, "rb") as fh:
        head = fh.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        raise BoardError(f"{path} is not a PNG file")
    return struct.unpack(">II", head[16:24])


class Film:
    """A film/ folder: meta.json, frames.csv, the data files, optional curves.csv."""

    def __init__(self, folder):
        self.dir = Path(folder)
        if not (self.dir / "frames.csv").is_file():
            raise BoardError(f"{self.dir} has no frames.csv; it is not a film folder")
        meta_path = self.dir / "meta.json"
        if not meta_path.is_file():
            raise BoardError(f"{self.dir} has no meta.json")
        try:
            self.meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise BoardError(f"{meta_path} is not valid JSON: {exc}") from None
        self.kind = self.meta.get("kind")
        if self.kind not in SOURCE_KINDS:
            raise BoardError(f"{meta_path}: kind must be one of {', '.join(SOURCE_KINDS)}, "
                             f"got {self.kind!r}")
        self.header, self.rows = read_csv(self.dir / "frames.csv")
        if not self.rows:
            raise BoardError(f"{self.dir / 'frames.csv'} has no rows")
        self.curves_path = self.dir / "curves.csv"
        self._curves = None

    @property
    def name(self) -> str:
        return str(self.meta.get("run") or self.dir.parent.name or self.dir.name)

    @property
    def n(self) -> int:
        return len(self.rows)

    def leading_empty(self, name) -> int:
        """Number of rows at the start of frames.csv whose cell in column name is empty
        (a value that was not computed, such as log10_t at t = 0)."""
        values = column(self.header, self.rows, name, str(self.dir / "frames.csv"))
        n = 0
        while n < len(values) and math.isnan(values[n]):
            n += 1
        return n

    def sync_values(self, name) -> list:
        """The sync column, one value per row of frames.csv. Rows at the start with an empty
        cell are not part of a film synchronised on this column: they get the first value,
        so that choose() never selects them (it takes the last of equal values)."""
        values = column(self.header, self.rows, name, str(self.dir / "frames.csv"))
        skip = self.leading_empty(name)
        if skip == len(values):
            raise BoardError(f"{self.dir / 'frames.csv'}: column {name!r} has no value in any row; "
                             f"a sync column needs numbers")
        values = [values[skip]] * skip + values[skip:]
        for i, v in enumerate(values):
            if not math.isfinite(v):
                raise BoardError(f"{self.dir / 'frames.csv'}: column {name!r} row {i + 1} is {v!r}; "
                                 f"a sync column needs finite numbers")
        for i in range(1, len(values)):
            if values[i] < values[i - 1]:
                raise BoardError(f"{self.dir / 'frames.csv'}: column {name!r} decreases at row "
                                 f"{i + 1}; a sync column must not decrease")
        return values

    def curves(self) -> tuple:
        """(header, rows) of curves.csv, or ([], []) when there is none."""
        if self._curves is None:
            self._curves = read_csv(self.curves_path) if self.curves_path.is_file() else ([], [])
        return self._curves

    def curve_columns(self, needed) -> tuple:
        """({name: values}, where) for the columns a curve needs.

        curves.csv when it has them all. Else, when curves.csv and frames.csv share the
        column t, a column that only frames.csv has (a sync column such as log10_t) is
        interpolated linearly from frames.csv at the t of each curves.csv row; rows outside
        the t range of frames.csv get NaN and are not drawn. Else frames.csv alone."""
        needed = list(dict.fromkeys(needed))           # each name once
        ch, cr = self.curves()
        if ch and all(n in ch for n in needed):
            return {n: column(ch, cr, n, str(self.curves_path)) for n in needed}, "curves.csv"
        if ch and "t" in ch and "t" in self.header:
            only_frames = [n for n in needed if n not in ch]
            if all(n in self.header for n in only_frames):
                ft = self.sync_values("t")
                ct = column(ch, cr, "t", str(self.curves_path))
                out = {n: column(ch, cr, n, str(self.curves_path)) for n in needed if n in ch}
                for n in only_frames:
                    fv = column(self.header, self.rows, n, str(self.dir / "frames.csv"))
                    out[n] = [interp(t, ft, fv) if ft[0] <= t <= ft[-1] else math.nan for t in ct]
                return out, f"curves.csv, {', '.join(only_frames)} from frames.csv over t"
        if all(n in self.header for n in needed):
            return ({n: column(self.header, self.rows, n, str(self.dir / "frames.csv")) for n in needed},
                    "frames.csv")
        have = sorted(set(ch) | set(self.header))
        missing = [n for n in needed if n not in ch and n not in self.header]
        if missing:
            raise BoardError(f"{self.dir}: no table has the column(s) {', '.join(missing)}; curves.csv "
                             f"and frames.csv have: {', '.join(have)}")
        split = ", ".join(f"{n} ({'curves.csv' if n in ch else 'frames.csv'})" for n in needed)
        raise BoardError(f"{self.dir}: the columns {split} are in different tables, and curves.csv "
                         f"has no column t to join them over")

    def files_ok(self) -> list:
        """Problems with the data files (empty list when all are there)."""
        problems = []
        if self.kind == "frames":
            if "file" not in self.header:
                return [f"{self.dir / 'frames.csv'} has no column 'file'"]
            i = self.header.index("file")
            sizes = set()
            for r, row in enumerate(self.rows):
                name = str(row[i]) if i < len(row) else ""
                if isinstance(row[i], float):
                    name = f"{row[i]:g}"
                p = self.dir / name
                if not p.is_file():
                    problems.append(f"{p} is missing (frames.csv row {r + 1})")
                    continue
                if r in (0, len(self.rows) - 1):
                    sizes.add(png_size(p))
            if len(sizes) > 1:
                problems.append(f"{self.dir}: the PNG frames differ in size: {sorted(sizes)}")
        elif self.kind == "field":
            p = self.dir / "field.npy"
            if not p.is_file():
                return [f"{p} is missing"]
            bad = npy_problem(p)
            if bad:
                return [bad]
            _, shape = npy_shape(p)
            if len(shape) != 3 or shape[0] != self.n:
                problems.append(f"{p} has shape {shape}; frames.csv has {self.n} rows, so the "
                                f"shape must be ({self.n}, H, W)")
        elif self.kind == "profile":
            p = self.dir / "profile.npy"
            if not p.is_file():
                return [f"{p} is missing"]
            bad = npy_problem(p)
            if bad:
                return [bad]
            _, shape = npy_shape(p)
            if len(shape) != 2 or shape[0] != self.n:
                problems.append(f"{p} has shape {shape}; it must be ({self.n}, nx)")
            elif not (self.dir / "x.npy").is_file():
                problems.append(f"{self.dir / 'x.npy'} is missing")
        for extra in ("mask.npy", "x.npy", "reference.npy"):
            if (self.dir / extra).is_file():
                bad = npy_problem(self.dir / extra)
                if bad:
                    problems.append(bad)
        return problems

    def info(self) -> dict:
        out = {"film_dir": str(self.dir), "kind": self.kind, "frames": self.n,
               "title": self.meta.get("title"), "kit": self.meta.get("kit"),
               "run": self.meta.get("run"), "unit_t": self.meta.get("unit_t"),
               "sync_default": self.meta.get("sync_default"), "columns": {}}
        if self.meta.get("note"):
            out["note"] = self.meta["note"]
        for key in ("curve_default", "field_values"):
            if self.meta.get(key) is not None:
                out[key] = self.meta[key]
        for name in self.header:
            try:
                values = [v for v in column(self.header, self.rows, name) if math.isfinite(v)]
            except BoardError:
                continue
            if not values:
                continue
            out["columns"][name] = {"min": min(values), "max": max(values),
                                    **(self.meta.get("columns") or {}).get(name, {})}
        if self.kind == "frames" and "file" in self.header:
            first = self.rows[0][self.header.index("file")]
            try:
                out["size"] = list(png_size(self.dir / str(first)))
            except (OSError, BoardError):
                out["size"] = None
        elif self.kind == "field" and (self.dir / "field.npy").is_file():
            try:
                dtype, shape = npy_shape(self.dir / "field.npy")
                out["size"], out["dtype"] = list(shape), dtype
            except BoardError:
                out["size"] = None
            out["mask"] = (self.dir / "mask.npy").is_file()
        elif self.kind == "profile" and (self.dir / "profile.npy").is_file():
            try:
                dtype, shape = npy_shape(self.dir / "profile.npy")
                out["size"], out["dtype"] = list(shape), dtype
            except BoardError:
                out["size"] = None
            out["reference"] = (self.dir / "reference.npy").is_file()
        ch, cr = self.curves()
        if ch:
            curves = {}
            for name in ch:
                try:
                    values = column(ch, cr, name)
                except BoardError:
                    continue
                finite = [v for v in values if math.isfinite(v)]
                if not finite:
                    continue
                curves[name] = {"min": min(finite), "max": max(finite)}
                if len(finite) < len(values):
                    curves[name]["empty"] = len(values) - len(finite)
            out["curves"] = {"rows": len(cr), "columns": curves}
        out["problems"] = self.files_ok()
        left = [left_out_text(self, name) for name in self.header if name in sync_like(self)]
        if any(left):
            out["left_out"] = [text for text in left if text]
        sync_cols = ["t"] + [c for c in [self.meta.get("sync_default")] if c and c not in ("t", "time")]
        for name in sync_cols:
            if name in self.header:
                try:
                    self.sync_values(name)
                except BoardError as exc:
                    out["problems"].append(str(exc))
            elif name == "t":
                out["problems"].append(f"{self.dir / 'frames.csv'} has no column 't'")
        return out


def find_film_dir(path: Path) -> Path:
    """The film folder for a path: the folder itself, <path>/film, the film_dir output of
    its result.json, or the only film folder below it."""
    path = Path(path)
    if (path / "frames.csv").is_file():
        return path
    result = path / "result.json"
    if result.is_file():
        try:
            outputs = json.loads(result.read_text(encoding="utf-8")).get("outputs") or {}
        except ValueError:
            outputs = {}
        rel = outputs.get("film_dir") if isinstance(outputs, dict) else None
        if isinstance(rel, str) and (path / rel / "frames.csv").is_file():
            return path / rel
    if (path / "film" / "frames.csv").is_file():
        return path / "film"
    found = sorted(p.parent for p in path.glob("**/frames.csv") if (p.parent / "meta.json").is_file())
    if len(found) == 1:
        return found[0]
    if found:
        listed = ", ".join(str(p.relative_to(path)) for p in found[:6])
        raise BoardError(f"{path} holds several film folders ({listed}); name one of them")
    raise BoardError(f"{path} has no film folder (no frames.csv in it, in film/ or below)")


# ── panels and their data needs ─────────────────────────────────────────────

def sync_column(board: dict, panel: dict) -> str:
    q = panel.get("sync_column") or board["sync"]["quantity"]
    return "t" if q == "time" else q


def curve_series(board: dict, panel: dict) -> list:
    """[{source, x, y, label}] of a curve panel; the panel's own source comes first."""
    c = panel.get("curve") or {}
    out = []
    if panel.get("source") and c.get("y"):
        out.append({"source": panel["source"], "x": c.get("x") or sync_column(board, panel),
                    "y": c["y"], "label": c.get("label") or panel.get("label") or c["y"],
                    **_look(c)})
    for s in c.get("series") or []:
        out.append({"source": s["source"], "x": s.get("x") or c.get("x") or sync_column(board, panel),
                    "y": s["y"], "label": s.get("label") or s["source"], **_look(s)})
    return out


def _look(d: dict) -> dict:
    """The keys color, width and style of one curve that are set; a colour name becomes #rrggbb."""
    out = {k: d[k] for k in ("color", "width", "style") if d.get(k) is not None}
    if isinstance(out.get("color"), str):
        out["color"] = _themes().normalize_color(out["color"])
    return out


def panel_sources(board: dict, panel: dict) -> list:
    """The source specs one panel reads (empty for a text panel)."""
    if panel["kind"] in SOURCE_KINDS:
        return [panel["source"]]
    if panel["kind"] == "curve":
        return [s["source"] for s in curve_series(board, panel)]
    return []


def source_specs(board: dict) -> list:
    """Every distinct source string of a storyboard, in order."""
    seen = []
    for panel in board["panels"]:
        specs = []
        if panel["kind"] in SOURCE_KINDS:
            specs.append(panel["source"])
        elif panel["kind"] == "curve":
            specs.extend(s["source"] for s in curve_series(board, panel))
        for s in specs:
            if s not in seen:
                seen.append(s)
    return seen


def check_sources(board: dict, films: dict) -> dict:
    """Check every panel against its loaded Film objects ({source: Film}).

    Returns {"from": .., "to": .., "panels": {id: problems}}; raises BoardError for a
    panel that cannot be drawn at all (wrong kind, missing sync column)."""
    starts, ends = [], []
    for i, panel in enumerate(board["panels"]):
        where = f"panels[{i}] ({panel['id']})"
        kind = panel["kind"]
        if kind in SOURCE_KINDS:
            film = films[panel["source"]]
            if film.kind != kind:
                raise BoardError(f"panels[{i}].kind: {kind!r}, but {film.dir} is of kind {film.kind!r}")
            col = sync_column(board, panel)
            if col not in film.header:
                raise BoardError(f"{where}: the source {panel['source']} has no sync column {col!r} "
                                 f"in frames.csv; it has: {', '.join(film.header)}")
            values = film.sync_values(col)
            if kind == "field" and not (panel.get("field") or {}).get("cmap"):
                meta_cmap = film.meta.get("cmap")
                if meta_cmap and not (isinstance(meta_cmap, str) and known_cmap(meta_cmap)):
                    raise BoardError(f"{where}: {film.dir / 'meta.json'} names the unknown colour map "
                                     f"{meta_cmap!r}; set panels[{i}].field.cmap")
            starts.append(values[0])
            ends.append(values[-1])
        elif kind == "curve":
            col = sync_column(board, panel)
            for s in curve_series(board, panel):
                film = films[s["source"]]
                try:
                    cols, _ = film.curve_columns([col, s["x"], s["y"]])
                except BoardError as exc:
                    raise BoardError(f"{where}: {exc}") from None
                values = [v for v in cols[col] if math.isfinite(v)]
                if not values:
                    raise BoardError(f"{where}: the column {col!r} of {s['source']} has no numbers")
                starts.append(min(values))
                ends.append(max(values))
    sync = board["sync"]
    tau_from = sync.get("from") if sync.get("from") is not None else (min(starts) if starts else 0.0)
    tau_to = sync.get("to") if sync.get("to") is not None else (max(ends) if ends else 1.0)
    if not tau_from < tau_to:
        raise BoardError(f"sync: the sources span {tau_from}..{tau_to} of {sync['quantity']!r}; "
                         f"set sync.from and sync.to")
    units = sync_units(board, films)
    given = sorted({u for _, u in units.values() if u})
    listed = ", ".join(f"{spec} ({col} in {u})" if u else f"{spec} ({col}, no unit)"
                       for spec, (col, u) in units.items())
    warnings = []
    if len(given) > 1:
        if not sync.get("mixed_units"):
            raise BoardError(f"sync: the sources use different units for the sync quantity: {listed}. "
                             f"One axis cannot show them truthfully; sync on a common column, film "
                             f"them separately, or set sync.mixed_units to true (new --mixed-units), "
                             f"then the readout shows no unit")
        warnings.append(f"mixed units on one sync axis ({listed}); the readout shows no unit")
    elif given and any(not u for _, u in units.values()):
        warnings.append(f"some sources give no unit for the sync quantity ({listed}); the readout "
                        f"shows {given[0]!r} for all of them")
    return {"from": float(tau_from), "to": float(tau_to), "unit": readout_unit(units),
            "warnings": warnings, "notes": left_out_notes(board, films)}


def left_out_text(film, col: str) -> str | None:
    """One line when rows at the start of frames.csv have no value in the sync column col
    (they are not part of a film synchronised on it), else None."""
    skip = film.leading_empty(col)
    if not skip:
        return None
    rows = "row 1" if skip == 1 else f"rows 1 to {skip}"
    first = f"row {skip + 1}"
    if "t" in film.header and col != "t":
        t = column(film.header, film.rows, "t")
        rows += f" (t = {t[0]:g})" if skip == 1 else f" (t = {t[0]:g} to {t[skip - 1]:g})"
        first += f" (t = {t[skip]:g})"
    return (f"{film.dir / 'frames.csv'}: {rows} {'has' if skip == 1 else 'have'} no value of {col}, so a "
            f"film synchronised on {col} leaves {'it' if skip == 1 else 'them'} out and starts at {first}")


def left_out_notes(board: dict, films: dict) -> list:
    """left_out_text for every image panel's source and sync column, each once."""
    out = []
    for panel in board["panels"]:
        if panel["kind"] in SOURCE_KINDS and panel.get("source") in films:
            text = left_out_text(films[panel["source"]], sync_column(board, panel))
            if text and text not in out:
                out.append(text)
    return out


def field_values(film) -> list:
    """meta.json `field_values` (the only values a discrete field holds, e.g. [-1, 1]) as a
    sorted list of numbers; [] when absent or not a list of numbers."""
    vals = film.meta.get("field_values")
    if isinstance(vals, list) and vals and all(_is_num(v) for v in vals):
        return sorted(float(v) for v in vals)
    return []


def sync_unit(film, col: str) -> str:
    """The unit of a sync column: meta.json columns, for t also unit_t."""
    info = (film.meta.get("columns") or {}).get(col) or {}
    unit = info.get("unit") or ""
    if col == "t" and not unit:
        unit = film.meta.get("unit_t") or ""
    return str(unit)


def sync_units(board: dict, films: dict) -> dict:
    """{source spec: (sync column, unit)} over every panel that syncs on a source."""
    out = {}
    for panel in board["panels"]:
        if panel["kind"] not in SOURCE_KINDS and panel["kind"] != "curve":
            continue
        col = sync_column(board, panel)
        for spec in panel_sources(board, panel):
            if spec in films and spec not in out:
                out[spec] = (col, sync_unit(films[spec], col))
    return out


def readout_unit(units: dict) -> str:
    """The unit the tau readout shows: the one non-empty unit, else nothing."""
    given = {u for _, u in units.values() if u}
    return given.pop() if len(given) == 1 else ""


# ── the readout: number format and language ─────────────────────────────────

def lang(board: dict) -> str:
    return board.get("lang") or "en"


def end_note(board: dict) -> str:
    return board.get("end_note") or END_NOTES[lang(board)]


def log_base(board: dict, films: dict) -> str | None:
    """`c` when the sync quantity is `log10_<c>` and some source has a column `c` (frames.csv
    or curves.csv; `t` always counts); else None. The readout then shows c = 10^tau."""
    q = board["sync"]["quantity"]
    if not q.startswith("log10_") or len(q) <= len("log10_"):
        return None
    c = q[len("log10_"):]
    if c == "t" or any(c in f.header or c in f.curves()[0] for f in films.values()):
        return c
    return None


def blends(board: dict, panel: dict, film) -> bool:
    """True when a field panel blends neighbouring snapshots (interpolate, default true,
    and no meta.json field_values)."""
    return (panel["kind"] == "field" and bool((panel.get("field") or {}).get("interpolate", True))
            and not field_values(film))


def readout_mode(board: dict, films: dict) -> tuple:
    """("snapshot", panel) or ("tau", None).

    Storyboard `readout` "tau" or "snapshot" decides; "snapshot" follows the first image
    panel. Without the key: "snapshot" when there are image panels, they all have the same
    frame times on their sync column and none blends; else "tau"."""
    imgs = [p for p in board["panels"] if p["kind"] in SOURCE_KINDS and p.get("source") in films]
    want = board.get("readout")
    if want == "tau" or not imgs:
        return "tau", None
    if want == "snapshot":
        return "snapshot", imgs[0]
    lists = [films[p["source"]].sync_values(sync_column(board, p)) for p in imgs]
    if all(v == lists[0] for v in lists) and not any(blends(board, p, films[p["source"]]) for p in imgs):
        return "snapshot", imgs[0]
    return "tau", None


def _decimals(step: float) -> int:
    return 0 if step >= 1 else min(4, math.ceil(-math.log10(step) - 1e-9))


def readout_plan(board: dict, films: dict, tau_from: float, tau_to: float) -> dict:
    """What the readout above the panels shows, fixed for the whole film:
    {mode, column, label, unit, spec, values, shown, log}.

    The number shown is tau ("tau" mode) or the sync value of the snapshot on screen
    ("snapshot" mode, `values` the snapshot panel's sync column, `shown` what each snapshot
    displays). For a sync quantity log10_<c> the readout shows c instead: 10^tau, or the
    snapshot's own c from frames.csv. Format spec:

    1. meta.json `columns[col].format` of a source: "int" for whole numbers or a format
       spec such as ".2f".
    2. Whole numbers when the column counts things: its unit is one of COUNT_UNITS
       (Sweeps, MCS, steps, ...) or the column is step, timestep, frame.
    3. log10 sync: three significant digits ("sig3").
    4. Else a fixed number of decimals: for "tau", enough that the slowest stretch of the
       film changes the last digit from one output frame to the next; for "snapshot",
       enough to tell neighbouring snapshots apart (0 to 4 decimals). Scientific notation
       with 3 digits for values from 1e6 on or below 1e-3."""
    q = board["sync"]["quantity"]
    q = "t" if q == "time" else q
    base = log_base(board, films)
    col = base or q
    mode, panel = readout_mode(board, films)
    values = shown = None
    if mode == "snapshot":
        film = films[panel["source"]]
        values = film.sync_values(sync_column(board, panel))
        if base and base in film.header:
            shown = column(film.header, film.rows, base, str(film.dir / "frames.csv"))
        elif base:
            shown = [10.0 ** v for v in values]
        else:
            shown = list(values)
    if base:
        units = {sync_unit(f, base) for f in films.values() if base in f.header or base in f.curves()[0]
                 or base == "t"}
        units.discard("")
        unit = units.pop() if len(units) == 1 else ""
    else:
        unit = readout_unit(sync_units(board, films))
    label = col
    for film in films.values():
        info = (film.meta.get("columns") or {}).get(col) or {}
        if info.get("label"):
            label = info["label"]
            break
    out = {"mode": mode, "column": col, "label": label, "unit": unit, "values": values,
           "shown": shown, "log": bool(base), "panel": panel["id"] if panel else None}
    for film in films.values():
        fmt = ((film.meta.get("columns") or {}).get(col) or {}).get("format")
        if isinstance(fmt, str) and fmt:
            if fmt in ("int", "d"):
                return {**out, "spec": ".0f"}
            try:
                format(1.5, fmt)
                return {**out, "spec": fmt}
            except ValueError:
                raise BoardError(f"{film.dir / 'meta.json'}: columns.{col}.format {fmt!r} is not a "
                                 f"number format; use \"int\" or a spec such as \".2f\"") from None
    units = {u.lower() for _, u in sync_units(board, films).values() if u} if not base else \
        ({unit.lower()} if unit else set())
    if col.lower() in COUNT_COLUMNS or units & COUNT_UNITS:
        return {**out, "spec": ".0f"}
    if base:
        return {**out, "spec": "sig3"}
    if mode == "snapshot":
        finite = [v for v in shown if math.isfinite(v)] or [0.0]
        inside = [v for v in finite if tau_from - 1e-12 <= v <= tau_to + 1e-12] or finite
        big = max(abs(v) for v in inside)
        steps = [b - a for a, b in zip(inside, inside[1:]) if b - a > 1e-9 * max(big, 1.0)]
        if big >= 1e6 or 0 < big < 1e-3:
            return {**out, "spec": ".3e"}
        return {**out, "spec": f".{_decimals(min(steps)) if steps else 0}f"}
    big = max(abs(tau_from), abs(tau_to))
    if big >= 1e6 or 0 < big < 1e-3:
        return {**out, "spec": ".3e"}
    fr, ta = knots(board, tau_from, tau_to)
    slopes = [(ta[i + 1] - ta[i]) / (fr[i + 1] - fr[i]) for i in range(len(fr) - 1)
              if fr[i + 1] > fr[i] and ta[i + 1] > ta[i]]
    n = frame_count(board["fps"], board["duration_s"])
    step = min(slopes) / max(n - 1, 1) if slopes else (tau_to - tau_from)
    return {**out, "spec": f".{max(_decimals(step), 0)}f"}


def readout_spec(board: dict, films: dict, tau_from: float, tau_to: float) -> str:
    """The format spec of readout_plan (one per film)."""
    return readout_plan(board, films, tau_from, tau_to)["spec"]


def readout_value(plan: dict, tau: float) -> float:
    """The number the readout shows at tau (see readout_plan)."""
    if plan["mode"] == "snapshot":
        return plan["shown"][choose(plan["values"], tau)[0]]
    return 10.0 ** tau if plan["log"] else tau


def format_number(value: float, spec: str, language: str = "en") -> str:
    """value with spec; "-0" becomes "0"; decimal comma for German. spec "sig3": three
    significant digits without exponent from 1e-3 to below 1e6, else ".2e"."""
    if spec == "sig3":
        a = abs(float(value))
        if a == 0:
            spec = ".0f"
        elif 1e-3 <= a < 1e6:
            spec = f".{max(0, 2 - int(math.floor(math.log10(a))))}f"
        else:
            spec = ".2e"
    text = format(float(value), spec)
    if text.lstrip("-").strip("0.,") == "" and "e" not in text:
        text = text.lstrip("-")
    return text.replace(".", ",") if language == "de" else text


# ── warnings about a storyboard ─────────────────────────────────────────────

def sparse_frames(board: dict, values: list, tau_from: float, tau_to: float) -> dict | None:
    """The segment where one panel shows the fewest different source frames per second.

    values: the panel's sync column. Output frames are taken at the storyboard's fps; a
    second counts only while tau lies inside the source's range (before it the panel
    shows its first frame, after it the source has ended). Segments with less than one
    such second are skipped. Returns {rate, distinct, seconds, from, to} or None."""
    fr, ta = knots(board, tau_from, tau_to)
    fps = float(board["fps"])
    n = frame_count(fps, board["duration_s"])
    worst = None
    for i in range(len(fr) - 1):
        shown, active = set(), 0
        for m in range(n):
            f = m / (n - 1)
            if not (fr[i] <= f < fr[i + 1] or (i == len(fr) - 2 and f == 1.0)):
                continue
            tau = tau_at(f, (fr, ta))
            if tau < values[0] or tau > values[-1]:
                continue
            active += 1
            shown.add(choose(values, tau)[0])
        seconds = active / fps
        if seconds < 1.0:
            continue
        rate = len(shown) / seconds
        if worst is None or rate < worst["rate"]:
            worst = {"rate": rate, "distinct": len(shown), "seconds": seconds,
                     "from": ta[i], "to": ta[i + 1]}
    return worst


def sparse_warnings(board: dict, films: dict, tau_from: float, tau_to: float) -> list:
    """Warnings for image panels with fewer than MIN_FRAMES_PER_S different source frames
    per second in some segment: [{name, value, warn_lo, text}]."""
    out = []
    for panel in board["panels"]:
        if panel["kind"] not in SOURCE_KINDS:
            continue
        values = films[panel["source"]].sync_values(sync_column(board, panel))
        worst = sparse_frames(board, values, tau_from, tau_to)
        if worst and worst["rate"] < MIN_FRAMES_PER_S:
            film = films[panel["source"]]
            text = (f"panel {panel['id']}: from {worst['from']:g} to {worst['to']:g} it shows "
                    f"{worst['distinct']} different source frames in {worst['seconds']:.1f} s "
                    f"({worst['rate']:.1f} per second, fewer than {MIN_FRAMES_PER_S:g}); ")
            if one_frame_per_step(film):
                text += ("the source has already one frame per step (its column step advances by one), "
                         "so it cannot be filmed more densely: the slow stepping is intended, or give "
                         "this stretch a smaller share")
            else:
                text += "film the source more densely there or give this stretch a smaller share"
            if blends(board, panel, film):
                text += ("; the images in between are blends of the two neighbouring snapshots, "
                         "not computed states")
            out.append({"name": f"frames_per_s_{panel['id']}", "value": round(worst["rate"], 3),
                        "warn_lo": MIN_FRAMES_PER_S, "text": text})
    return out


def one_frame_per_step(film) -> bool:
    """True when frames.csv has a column step that advances by exactly one per frame."""
    if "step" not in film.header or film.n < 2:
        return False
    try:
        steps = column(film.header, film.rows, "step")
    except BoardError:
        return False
    return all(b - a == 1 for a, b in zip(steps, steps[1:]))


# ── new: a storyboard from sources ──────────────────────────────────────────

SKIP_Y = ("t", "time", "step", "timestep", "frame", "file")
UNIT_SUFFIXES = ("GPa", "MPa", "kPa", "Pa", "bar", "K", "C", "fs", "ps", "ns", "us", "ms", "s", "h",
                 "A", "nm", "um", "mm", "m", "eV", "meV", "J", "kJmol", "N", "nN", "pct", "percent")


def split_unit(name: str) -> tuple:
    """("sigma_xx", "GPa") for a column name that carries its unit after the last '_',
    as the film/ contract asks for curves.csv; (name, "") otherwise."""
    stem, sep, unit = name.rpartition("_")
    if sep and stem and unit in UNIT_SUFFIXES:
        return stem, unit
    return name, ""


def axis_label(meta: dict, name: str) -> str:
    """Axis text for a column: meta.json columns first, then a unit suffix in the name."""
    info = (meta.get("columns") or {}).get(name) or {}
    if info.get("label"):
        unit = info.get("unit") or (meta.get("unit_t") if name == "t" else "")
        return info["label"] + (f" in {unit}" if unit else "")
    if name == "t" and meta.get("unit_t"):
        return f"t in {meta['unit_t']}"
    stem, unit = split_unit(name)
    return stem + (f" in {unit}" if unit else "")


def sync_like(film) -> set:
    """Columns of frames.csv that can serve as a sync column: numbers that never decrease
    (empty cells at the start are left out, as in Film.sync_values)."""
    out = set()
    for name in film.header:
        try:
            values = column(film.header, film.rows, name)
            values = values[film.leading_empty(name):]
        except BoardError:
            continue
        if not values:
            continue
        if all(math.isfinite(v) for v in values) and all(b >= a for a, b in zip(values, values[1:])):
            out.add(name)
    return out


def pick_y(film, q: str) -> str | None:
    """The curves.csv column a first curve panel shows: meta.json `curve_default` when
    curves.csv has it, else the first column that is not t, not a sync column (q, the
    sync_default, a frames.csv column that never decreases), not a step or frame counter
    and not a temperature (temp*)."""
    ch = film.curves()[0]
    default = film.meta.get("curve_default")
    if isinstance(default, str) and default in ch:
        return default
    skip = sync_like(film) | {q, "t", str(film.meta.get("sync_default") or "")}
    for name in ch:
        low = name.lower()
        if name in skip or low in SKIP_Y or low.startswith("temp"):
            continue
        return name
    return None


def curve_ready(film, q: str, y: str) -> bool:
    """True when a curve of y against q can be drawn from this film folder."""
    try:
        film.curve_columns([q, y])
    except BoardError:
        return False
    return True


def _positive(film, x: str, y: str) -> bool:
    """True when every finite y of curves.csv at a drawable x (x > 0) is above 0."""
    ch, cr = film.curves()
    try:
        xs, ys = column(ch, cr, x), column(ch, cr, y)
    except BoardError:
        return False
    pts = [b for a, b in zip(xs, ys) if math.isfinite(a) and a > 0 and math.isfinite(b)]
    return bool(pts) and all(b > 0 for b in pts)


def image_geometry(film, mfac: float = 1.0):
    """(aspect, margins, colour_bar) of a field or frames source, or None for a profile and for
    a source whose size cannot be read. aspect = width / height of the drawn image, margins =
    (left, bottom, right, top) in inches (field_margins, FRAMES_MARGINS), colour_bar = True for
    a field (its colour bar sits at the right, or below when that leaves a larger image)."""
    try:
        if film.kind == "field":
            _, shape = npy_shape(film.dir / "field.npy")
            ext = film.meta.get("extent")
            if isinstance(ext, list) and len(ext) == 4 and all(_is_num(v) for v in ext) \
                    and ext[1] != ext[0] and ext[3] != ext[2]:
                return abs(ext[1] - ext[0]) / abs(ext[3] - ext[2]), field_margins(True, mfac), True
            return shape[2] / shape[1], field_margins(False, mfac), True
        if film.kind == "frames":
            first = film.rows[0][film.header.index("file")]
            w, h = png_size(film.dir / (f"{first:g}" if isinstance(first, float) else str(first)))
            return w / h, FRAMES_MARGINS, False
    except (BoardError, OSError, ValueError, IndexError):
        return None
    return None


def image_aspect(film, mfac: float = 1.0):
    """(width / height of the drawn image, horizontal and vertical margin in pixels at
    1080p) for a field or frames source; None for a profile (no fixed aspect). mfac is the
    margin factor of the theme (themes.margin_factor)."""
    geo = image_geometry(film, mfac)
    if geo is None:
        return None
    aspect, m, _ = geo
    dpi = 100.0
    return aspect, (m[0] + m[2]) * dpi, (m[1] + m[3]) * dpi + LABEL_IN * dpi


def pixels_100(size) -> tuple:
    """(width, height) of the figure in pixels at 100 dpi: (1920, 1080) for a 16:9 film of any
    size."""
    w, h = size
    short = 100 * FIG_SHORT_IN                  # 1080
    return (w * short / h, short) if w >= h else (short, h * short / w)


def fit_rect(rect, fit, size=(1920, 1080)) -> list:
    """rect shrunk to the image's aspect (with its margins) and centred in the old rect."""
    if fit is None:
        return rect
    aspect, mx, my = fit
    x, y, w, h = rect
    full_w, full_h = pixels_100(size)
    wp, hp = w * full_w, h * full_h
    img_w, img_h = wp - mx, hp - my
    if img_w <= 0 or img_h <= 0:
        return rect
    if img_w / img_h > aspect:                    # too wide: narrow the rect
        nw = (img_h * aspect + mx) / full_w
        return [round(x + (w - nw) / 2, 4), y, round(nw, 4), h]
    nh = (img_w / aspect + my) / full_h             # too tall: lower the rect
    return [x, round(y + (h - nh) / 2, 4), w, round(nh, 4)]


def fit_layout(fits: list, n_curve: int, top=WIDE_TOP, bottom=WIDE_BOTTOM, gap=0.012, size=(1920, 1080)) -> list:
    """Rects for the image panels (fits: image_aspect per source, None for a profile),
    then n_curve curve panels.

    One row when the images at full height leave each flexible panel (curve or profile)
    at least 30 % of the width; else the grid of `grid`, each image rect shrunk to its
    image's aspect and centred in its cell."""
    left, right = 0.01, 0.99
    height = bottom - top
    if all(f is None for f in fits):
        return grid(len(fits), n_curve, top, bottom, gap)
    full_w, full_h = pixels_100(size)
    widths = [None if f is None else (f[0] * (height * full_h - f[2]) + f[1]) / full_w for f in fits]
    n_flex = n_curve + sum(1 for w in widths if w is None)
    fixed = sum(w for w in widths if w is not None)
    rest = (right - left) - fixed - gap * (len(fits) + n_curve - 1)
    if (n_flex == 0 and rest >= 0) or (n_flex and rest / n_flex >= 0.3):
        flex_w = rest / n_flex if n_flex else 0.0
        x = left + (rest / 2 if not n_flex else 0.0)
        rects = []
        for w in widths + [None] * n_curve:
            w = flex_w if w is None else w
            rects.append([round(x, 4), top, round(w, 4), round(height, 4)])
            x += w + gap
        return rects
    rects = grid(len(fits), n_curve, top, bottom, gap)
    return [fit_rect(r, f, size) for r, f in zip(rects, fits)] + rects[len(fits):]


STACK_SIDE = 0.01             # left and right edge of a stacked layout, as a fraction of the width
STACK_GAP_IN = 0.13           # gap between two panels of a stacked layout (inches)
CBAR_BELOW_IN = 1.05          # room a colour bar below the image takes (film.py FieldPanel)
CBAR_BELOW_RIGHT_IN = 0.3
TOO_MANY_PANELS = "too many panels for this size"


class StackItem:
    """One panel of stack_layout: an image (fit = image_geometry, `band` = height of the label
    band above it), a text panel (`text` = (body, has_label, size_pt), see text_height) or a
    flexible panel (curve, profile; fit None)."""

    def __init__(self, geometry=None, band: float = LABEL_IN, image: bool = False,
                 text: tuple | None = None, above: bool = False):
        self.image = image
        self.band = band
        self.text = text              # a text panel: (body, has_label, size_pt)
        self.above = above            # a text panel: above the other panels (else below them)
        if image:
            self.aspect, self.margins, self.cbar = geometry or (1.0, FRAMES_MARGINS, False)

    def text_need(self, width_in: float) -> float:
        """Height in inches that a text panel `width_in` wide needs for all its lines."""
        return text_height(*self.text[:2], self.text[2], width_in)

    def height_for(self, cw: float, ch: float) -> tuple:
        """(height of the drawn image, colour bar below?) in a cell of cw x ch inches. The same
        decision as FieldPanel makes: the bar goes below when that gives an image 5 % larger."""
        left, bottom, right, top = self.margins
        side = max(min((cw - left - right) / self.aspect, ch - bottom - top - self.band), 0.0)
        if self.cbar:
            below = max(min((cw - left - CBAR_BELOW_RIGHT_IN) / self.aspect,
                            ch - bottom - CBAR_BELOW_IN - top - self.band), 0.0)
            if below > 1.05 * side:
                return below, True
        return side, False

    def natural_height(self, cw: float) -> float:
        """The cell height at which a cell of width cw holds the largest image its width allows."""
        left, bottom, right, top = self.margins
        h = (cw - left - right) / self.aspect + bottom + top + self.band
        if self.cbar:
            h = max(h, (cw - left - CBAR_BELOW_RIGHT_IN) / self.aspect + bottom + CBAR_BELOW_IN + top + self.band)
        return max(h, 0.5)

    def fitted(self, cw: float, ch: float) -> tuple:
        """(width, height) of the cell that holds just the drawn image, its margins and label band."""
        left, bottom, right, top = self.margins
        h, below = self.height_for(cw, ch)
        if below:
            return h * self.aspect + left + CBAR_BELOW_RIGHT_IN, h + bottom + CBAR_BELOW_IN + top + self.band
        return h * self.aspect + left + right, h + bottom + top + self.band

    def size_in(self, cw: float, ch: float) -> float:
        """Size of the drawn image in inches (the side of the square of equal area)."""
        return self.height_for(cw, ch)[0] * math.sqrt(self.aspect)


def _stack_rows(n: int, cols: int) -> list:
    """How many panels each row holds: `cols` per row, the last row the rest."""
    return [min(cols, n - i) for i in range(0, n, cols)]


def text_height(body: str, has_label: bool, size_pt: float, width_in: float) -> float:
    """Height in inches that a text panel of a stacked film needs for `body` at `size_pt` in a
    panel `width_in` wide: the lines film.py TextPanel breaks it into (at least one) plus the
    room above and below them. There is no upper limit."""
    chars = max(int((width_in - TEXT_SIDE_IN) * 72 / (size_pt * TEXT_CHAR_EM)), 10)
    lines = sum(max(len(textwrap.wrap(p, chars)), 1) for p in (body or "").split("\n"))
    top = TEXT_TOP_LABEL_IN if has_label else TEXT_TOP_IN
    return top + lines * size_pt * TEXT_LINE_EM / 72 + TEXT_PAD_IN


def too_many_message(size, has_note: bool) -> str:
    """The refusal of a layout: what to try instead. 4:5 is named when it is higher than `size`
    (more room at the same width), a shorter note when the board has a note."""
    tries = ["portrait"]
    if size[1] / size[0] < SIZE_NAMES["4:5"][1] / SIZE_NAMES["4:5"][0] - 1e-9:
        tries.append("4:5")
    tries.append("wide")
    if has_note:
        tries.append("a shorter note")
    return f"{TOO_MANY_PANELS}; use {', '.join(tries)} or fewer sources"


def stack_layout(size, items: list, mfac: float = 1.0) -> list:
    """Rects [x, y, w, h] (fractions, origin top left) for a stacked (square or portrait) film,
    one per item, in the order of `items` (a list of StackItem).

    The images are at the top in the order of the list, the other panels below. Images and the
    others take one or two columns each; the arrangement whose smallest image is largest wins, on
    a tie the one with the larger panels below, then the one with fewer columns. A curve panel is
    at least MIN_STACK_CURVE_IN high.

    A text panel has two layouts. First, a row of its own over the whole width and as high as its
    lines need: above the others when its `above` is set, else under them. Second, when the first
    does not fit: a cell like a curve's, in the rows of the curves and profiles, in a row high
    enough for its lines at the width of the cell. Raises BoardError when neither layout keeps an
    image at MIN_STACK_IMAGE_IN or more."""
    if not items:
        return []
    _, fw, fh = fig_geometry(size)
    x0, usable, gap = STACK_SIDE * fw, (1 - 2 * STACK_SIDE) * fw, STACK_GAP_IN
    top_in, bottom_in = HEADER_IN * mfac, BOTTOM_IN * mfac
    avail = fh - top_in - bottom_in
    texts = [i for i, it in enumerate(items) if it.text is not None]
    cells = _stack_rows_layout(items, texts, usable, avail, gap)
    if cells is None and texts:
        cells = _stack_cells_layout(items, usable, avail, gap)
    if cells is None:
        raise BoardError(too_many_message(size, bool(texts)))
    rects = [None] * len(items)
    for index, (cx, cy, cw, ch) in cells.items():
        rects[index] = [round((x0 + cx) / fw, 4), round((top_in + cy) / fh, 4),
                        round(cw / fw, 4), round(ch / fh, 4)]
    return rects


def _stack_best(items: list, usable: float, avail: float, gap: float):
    """The best arrangement of the images and flexible panels of `items` in `avail` inches of
    height, or None when there is none or its smallest image is under MIN_STACK_IMAGE_IN."""
    if avail <= 0:
        return None
    imgs = [i for i, it in enumerate(items) if it.image]
    flex = [i for i, it in enumerate(items) if not it.image]
    best = None
    for c_img in ((1, 2) if len(imgs) > 1 else (1,)):
        for c_rest in ((1, 2) if len(flex) > 1 else (1,)):
            plan = _stack_plan(items, imgs, flex, c_img, c_rest, usable, avail, gap)
            if plan is None:
                continue
            if best is None or _stack_better(plan, c_img + c_rest, *best):
                best = (plan, c_img + c_rest)
    if best is None or (imgs and best[0]["small"] < MIN_STACK_IMAGE_IN):
        return None
    return best[0]


def _stack_rows_layout(items: list, texts: list, usable: float, avail: float, gap: float):
    """First layout: each text panel has a full-width row, the others are arranged between the
    rows above and below. Cells {index: (x, y, w, h)} in inches, or None when it does not fit.
    Without curves and profiles the block (notes above, images, notes below) is centred in the
    free height; a board with only notes starts at the top."""
    main = [i for i in range(len(items)) if i not in texts]
    high = {i: items[i].text_need(usable) for i in texts}
    above = [i for i in texts if items[i].above]
    below = [i for i in texts if not items[i].above]
    blocks = len(texts) + (1 if main else 0)
    notes_h = sum(high.values()) + gap * (blocks - 1)
    plan, used = None, 0.0
    if main:
        plan = _stack_best([items[i] for i in main], usable, avail - notes_h, gap)
        if plan is None:
            return None
        used = plan["used"]
    elif notes_h > avail + 1e-9:
        return None
    y = max(avail - notes_h - used, 0.0) / 2 if main and not plan["has_flex"] else 0.0
    cells = {}
    for i in above:
        cells[i] = (0.0, y, usable, high[i])
        y += high[i] + gap
    if main:
        for k, (cx, cy, cw, ch) in plan["cells"].items():
            cells[main[k]] = (cx, cy + y, cw, ch)
        y += used + gap
    for i in below:
        cells[i] = (0.0, y, usable, high[i])
        y += high[i] + gap
    return cells


def _stack_cells_layout(items: list, usable: float, avail: float, gap: float):
    """Second layout: the text panels are cells in the rows of the curves and profiles, in the
    order of `items`. Their row is as high as the lines of its notes need at the width of their
    cells. Cells in inches, or None when it does not fit."""
    plan = _stack_best(items, usable, avail, gap)
    if plan is None:
        return None
    if plan["has_flex"]:
        return plan["cells"]
    shift = max(avail - plan["used"], 0.0) / 2         # images and notes only: one block, centred
    return {i: (x, y + shift, w, h) for i, (x, y, w, h) in plan["cells"].items()}


def _stack_better(plan, cols, other, other_cols) -> bool:
    """Is `plan` better than `other`: the larger smallest image (to 0.01 in), then the larger area
    of the panels below (a difference under 5 % counts as equal), then fewer columns."""
    a, b = round(plan["small"], 2), round(other["small"], 2)
    if a != b:
        return a > b
    if plan["rest_area"] > other["rest_area"] * 1.05:
        return True
    if plan["rest_area"] * 1.05 < other["rest_area"]:
        return False
    return cols < other_cols


def _stack_plan(items, imgs, flex, c_img, c_rest, usable, avail, gap):
    """Cells {index: (x, y, w, h)} in inches (from the top left of the panel area) for one
    arrangement, the size of its smallest image, the area of its panels below and the height it
    uses (`avail` when there are curves or profiles below); None when the panels below do not fit.
    A row of the panels below is at least MIN_STACK_CURVE_IN high, and as high as the lines of its
    text panels need at their cell width. When the images are followed by notes only, the rows are
    as high as their contents, so the block can be centred (`has_flex` is False)."""
    img_rows = _stack_rows(len(imgs), c_img)
    flex_rows = _stack_rows(len(flex), c_rest)

    def widths(row_n, cols):                       # a row with fewer panels uses the whole width
        return [(usable - gap * (row_n - 1)) / row_n] * row_n
    # natural height of each image row, from the widest image the row's cells allow
    nat, k = [], 0
    for n in img_rows:
        ws = widths(n, c_img)
        nat.append(max(items[imgs[k + j]].natural_height(ws[j]) for j in range(n)))
        k += n
    row_min, k = [], 0
    for n in flex_rows:                            # the least height of each row below
        ws = widths(n, c_rest)
        row_min.append(max([MIN_STACK_CURVE_IN] + [items[flex[k + j]].text_need(ws[j])
                                                   for j in range(n) if items[flex[k + j]].text is not None]))
        k += n
    img_gaps = gap * (len(img_rows) - 1)
    block_gap = gap if imgs and flex else 0.0
    rest_min = (sum(row_min) + gap * (len(flex_rows) - 1)) if flex else 0.0
    need = sum(nat) + img_gaps + block_gap + rest_min
    if need <= avail:                              # every image at the size its width allows
        img_h = list(nat)
    else:
        room = avail - rest_min - block_gap - img_gaps
        if room <= 0:
            return None
        img_h = [h * room / sum(nat) for h in nat]
    notes_only = bool(imgs) and bool(flex) and all(items[i].text is not None for i in flex)
    if not flex or notes_only:                     # no curve below: each row is as high as its tallest image
        k = 0                                      # (a colour bar at the side needs less than one below)
        for r, (n, h) in enumerate(zip(img_rows, img_h)):
            ws = widths(n, c_img)
            img_h[r] = max(min(items[imgs[k + j]].fitted(ws[j], h)[1], h) for j in range(n))
            k += n
    cells, y, small, k = {}, 0.0, 1e9, 0
    for n, h in zip(img_rows, img_h):
        ws = widths(n, c_img)
        x = 0.0
        for j in range(n):
            idx = imgs[k + j]
            small = min(small, items[idx].size_in(ws[j], h))
            fw_, fh_ = items[idx].fitted(ws[j], h)           # the cell shrinks to the image, centred
            fw_, fh_ = min(fw_, ws[j]), min(fh_, h)
            cells[idx] = (x + (ws[j] - fw_) / 2, y + (h - fh_) / 2, fw_, fh_)
            x += ws[j] + gap
        k += n
        y += h + gap
    area, used = 0.0, y - gap if imgs else 0.0
    if flex:
        y = (y - gap) + block_gap if imgs else 0.0
        extra = (avail - y - gap * (len(flex_rows) - 1) - sum(row_min)) / len(flex_rows)
        if extra < -1e-9:
            return None
        if notes_only:
            extra = 0.0
        k = 0
        for n, low in zip(flex_rows, row_min):
            ws = widths(n, c_rest)
            x, rest_h = 0.0, low + max(extra, 0.0)
            for j in range(n):
                cells[flex[k + j]] = (x, y, ws[j], rest_h)
                area += ws[j] * rest_h
                x += ws[j] + gap
            k += n
            y += rest_h + gap
        used = y - gap if notes_only else avail
    return {"cells": cells, "small": small if imgs else 1e9, "rest_area": area, "used": used,
            "has_flex": bool(flex) and not notes_only}


def grid(n_img: int, n_curve: int = 0, top=0.085, bottom=0.92, gap=0.012) -> list:
    """Rects for n_img image panels, then n_curve curve panels.

    No curves: up to 3 images in a row, more on a grid. One image and one curve: side by
    side. Otherwise the images fill the top 60 % and the curves share the bottom row."""
    left, right = 0.01, 0.99
    height = bottom - top
    if n_curve and n_img == 0:
        return _row(n_curve, left, right, top, height, gap)
    if n_curve == 1 and n_img == 1:
        w0 = 0.56 * (right - left)
        return [[left, top, round(w0 - gap / 2, 4), round(height, 4)],
                [round(left + w0 + gap / 2, 4), top, round(right - left - w0 - gap / 2, 4), round(height, 4)]]
    if n_curve:
        img_h = 0.6 * height
        rects = _row(n_img, left, right, top, img_h - gap / 2, gap)
        rects.extend(_row(n_curve, left, right, top + img_h + gap / 2, height - img_h - gap / 2, gap))
        return rects
    cols = n_img if n_img <= 3 else math.ceil(math.sqrt(n_img * 1.5))
    rows = math.ceil(n_img / cols)
    row_h = (height - gap * (rows - 1)) / rows
    rects = []
    for r in range(rows):
        k = min(cols, n_img - r * cols)
        rects.extend(_row(k, left, right, top + r * (row_h + gap), row_h, gap, cols=cols))
    return rects


def _row(k: int, left, right, y, h, gap, cols=None) -> list:
    cols = cols or k
    w = (right - left - gap * (cols - 1)) / cols
    return [[round(left + i * (w + gap), 4), round(y, 4), round(w, 4), round(h, 4)] for i in range(k)]


def panel_rects(size, entries: list, n_curve: int, mfac: float = 1.0, text_pt: float = 19) -> list:
    """Rects for the panels of a storyboard on `size`: one per entry of `entries` ((kind,
    has_label, Film or None) of each panel that is not a curve, in order), then n_curve curve
    panels. A wide film uses fit_layout, a square or portrait one stack_layout (which raises
    BoardError when the panels do not fit).

    In a stacked film a "text" entry may carry a fourth item {"body": str, "above": bool}: the
    text and whether the panel sits above the images. Its height comes from the number of lines
    that `body` takes at `text_pt` (the text size of the theme), see text_height."""
    image = [kind in ("field", "frames") and film is not None for kind, _, film in (e[:3] for e in entries)]
    if not is_stacked(size):
        return fit_layout([image_aspect(e[2], mfac) if img else None
                           for img, e in zip(image, entries)], n_curve, size=size)
    items = []
    for img, entry in zip(image, entries):
        kind, label, film = entry[:3]
        if kind == "text":
            info = entry[3] if len(entry) > 3 and isinstance(entry[3], dict) else {}
            items.append(StackItem(text=(info.get("body") or "", bool(label), text_pt), above=bool(info.get("above"))))
        else:
            items.append(StackItem(image_geometry(film, mfac) if img else None, LABEL_IN if label else 0.0, img))
    return stack_layout(size, items + [StackItem() for _ in range(n_curve)], mfac)


def new_board(sources: list, sync: str | None = None, title: str | None = None,
              mixed_units: bool = False, language: str = "de", theme=None,
              mfac: float = 1.0, size=(1920, 1080)) -> dict:
    """A storyboard for [(spec, Film)]: one panel per source, one curve panel per y
    column of the sources with a curves.csv (pick_y; sources with the same y share it).

    theme is written as the storyboard's `theme` when given. mfac is the margin factor of
    that theme for the layout. size is the film size in pixels; a square or portrait size gets
    the stacked layout (stack_layout), a wide one the layout of fit_layout. When two or more sources have a profile or curve panel, each
    gets `color` 1, 2, 3, ... in command-line order, the same number in all its panels."""
    if not sources:
        raise BoardError("new: needs at least one source")
    q = sync or sources[0][1].meta.get("sync_default") or "t"
    q = "t" if q == "time" else q
    for spec, film in sources:
        if q not in film.header:
            raise BoardError(f"{spec}: frames.csv has no column {q!r} to sync on; it has: "
                             f"{', '.join(film.header)}")
    # one curve panel per y column; sources that share the column share the panel
    groups = {}
    for spec, film in sources:
        if not film.curves()[0]:
            continue
        y = pick_y(film, q)
        if y and curve_ready(film, q, y):
            groups.setdefault(y, []).append({"source": spec, "y": y, "film": film,
                                             "label": film.meta.get("title") or film.name})
    in_curve = {s["source"] for g in groups.values() for s in g}
    drawn = [spec for spec, film in sources if film.kind == "profile" or spec in in_curve]
    numbers = {spec: n for n, spec in enumerate(dict.fromkeys(drawn), 1)} if len(set(drawn)) > 1 else {}
    rects = panel_rects(size, [(f.kind, True, f) for _, f in sources], len(groups), mfac)
    panels = []
    for i, (spec, film) in enumerate(sources):
        panel = {"id": chr(ord("a") + i) if i < 26 else f"p{i}", "kind": film.kind, "source": spec,
                 "rect": rects[i], "sync_column": q, "label": film.meta.get("title") or film.name}
        if film.kind == "field":
            cmap = film.meta.get("cmap")
            panel["field"] = {"cmap": cmap if isinstance(cmap, str) and known_cmap(cmap) else "viridis",
                              "vmin": film.meta.get("vmin"), "vmax": film.meta.get("vmax"),
                              "interpolate": not field_values(film),
                              "label": film.meta.get("field_label") or ""}
        elif film.kind == "profile":
            lo, hi = film.meta.get("vmin"), film.meta.get("vmax")
            ylim = [lo, hi] if _is_num(lo) and _is_num(hi) and lo < hi else None
            panel["profile"] = {"ylim": ylim, "reference": (film.dir / "reference.npy").is_file(),
                                "xlabel": film.meta.get("x_label") or "x",
                                "ylabel": film.meta.get("field_label") or film.meta.get("y_label") or ""}
            if spec in numbers:
                panel["profile"]["color"] = numbers[spec]
            # data that leave vmin..vmax (an unstable scheme) would cover any legend place
            # inside the fixed axes, so the legend goes to the right of them
            span = npy_range(film.dir / "profile.npy") if ylim else None
            if span and (span[0] < ylim[0] or span[1] > ylim[1]):
                panel["profile"]["legend_loc"] = "outside"
        panels.append(panel)
    for g, (y, series) in enumerate(groups.items()):
        first = series[0]
        # sync on log10_<c> with c in curves.csv: the curve is drawn against c on a log x
        # axis (and a log y axis when all y values are above 0), where slope guides work
        base = q[len("log10_"):] if q.startswith("log10_") else ""
        x = base if base and all(base in s["film"].curves()[0] for s in series) else q
        logx = x != q
        logy = logx and all(_positive(s["film"], x, y) for s in series)
        xlabel = axis_label(first["film"].meta, x)
        ylabel = axis_label(first["film"].meta, y)
        curve = {"x": x, "y": y, "xscale": 1, "logx": logx, "logy": logy, "ghost": True,
                 "xlabel": xlabel, "ylabel": ylabel, "label": first["label"], "guides": []}
        if len(series) > 1:
            curve["series"] = [{"source": s["source"], "y": y, "label": s["label"]} for s in series[1:]]
        if numbers:
            curve["color"] = numbers[first["source"]]
            for entry in curve.get("series", []):
                entry["color"] = numbers[entry["source"]]
        panels.append({"id": "curve" if len(groups) == 1 else f"curve{g + 1}", "kind": "curve",
                       "source": first["source"], "rect": rects[len(sources) + g], "sync_column": q,
                       "label": first["label"] if len(series) == 1 else ylabel, "curve": curve})
    return validate({
        "version": STORYBOARD_VERSION,
        "lang": language,
        **({"theme": theme} if theme is not None else {}),
        "size": [int(size[0]), int(size[1])], "fps": 30, "duration_s": 20,
        "title": title or " / ".join(f.meta.get("title") or f.name for _, f in sources),
        "sync": {"quantity": q, "from": None, "to": None, "segments": [],
                 **({"mixed_units": True} if mixed_units else {})},
        "panels": panels,
        "captions": [],
        "footer": "",
    })
