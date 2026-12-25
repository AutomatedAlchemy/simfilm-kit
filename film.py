"""Frame composition of simfilm: one matplotlib figure, updated per output frame.

Runs under the engine python (numpy, matplotlib, Pillow). The storyboard rules live in
board.py; this module draws them. The short side of the figure is always 10.8 inches and the
dpi is the short side / 10.8, so a draft (854 x 480) and a final film (1920 x 1080) share one layout and
differ only in pixel density.
"""
from __future__ import annotations

import math
import os
import re
import textwrap
import unicodedata
import warnings
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")

import numpy as np  # noqa: E402
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402
from matplotlib.colors import BoundaryNorm, ListedColormap  # noqa: E402
from matplotlib.ticker import FixedLocator, Formatter, MaxNLocator, NullFormatter  # noqa: E402
from matplotlib.transforms import Bbox  # noqa: E402

import board  # noqa: E402
import themes  # noqa: E402

FONT = "DejaVu Sans"           # has ä ö ü ß σ µ τ and the other glyphs German labels need
# The nine text sizes at text_scale 1. A composer draws with comp.sizes, which are these
# times its theme's text_scale; colours and widths come from the theme as well.
SIZES = themes.BASE_SIZES
# series i: solid, dashed, dotted, dash-dot, ...; a later series is drawn on top of an
# earlier one, so where two curves coincide both colours stay visible. The names of
# themes.STYLE_NAMES stand for these entries, in this order.
SERIES_STYLES = ["-", (0, (7, 3)), (0, (1.5, 2.2)), (0, (7, 2.5, 1.5, 2.5)), (0, (3, 2)),
                 (0, (10, 2, 2, 2, 2, 2))]
# a slope guide never looks like a series: thinner, a shade of its series' colour (themes.
# guide_color), and gaps of 8 line widths (9.6 pt), longer than any gap of a series
LEGEND_OBSTACLE_PX = 400    # a legend place counts like this much curve length per hidden end marker or guide label
LEGEND_HANDLE_MIN = 2.0     # legend handle length in font sizes (the matplotlib default)
LEGEND_HANDLE_MAX = 6.0     # a dash pattern longer than this is shown cut
GUIDE_DASHES = [(0, (5, 8)), (0, (1.5, 8)), (0, (10, 8, 1.5, 8)), (0, (2.5, 8)), (0, (14, 8))]


def guide_color(color: str, plot: str = "#ffffff") -> tuple:
    """The shade of a series colour that its slope guides use on the plot colour `plot`."""
    return themes.guide_color(color, plot)
LEGEND_CANDIDATES = ("upper left", "upper right", "lower right", "lower left", "upper center",
                     "lower center", "center left", "center right")


FONT_FAMILY = "SimfilmTheme"   # private family name of a theme's font file (no hyphen: mathtext
                               # reads the name as a pattern)
WIDTH_SAMPLE = "Die Steigung im doppelt logarithmischen Bild ist der Exponent des Wachstumsgesetzes"
LOGO_TOP_HEIGHT = 0.05         # logo height as a fraction of the frame height, top right
LOGO_BOTTOM_HEIGHT = 0.03      # and bottom right
LOGO_MAX_WIDTH = 0.2           # of the frame width
LOGO_PLATE_PAD = 0.06          # in; the plate is wider than the logo by this on each side
LOGO_SIDE = 0.18               # in, as the title
LOGO_GAP = 0.2                 # in between the logo and the text beside it
HEADER_TITLE_TOP_IN = 0.16     # in from the top to the title
MARKER_COVERED = 1e4           # cost of a guide label on an end marker, more than any stretch of curve
GUIDE_LABEL_FRACTIONS = (0.5, 0.0, 0.25, 0.75)    # extra label places along a guide (stacked films), 0 = its start
HEADER_LINE_GAP_IN = 0.06      # in between the title line and the readout line of a stacked header
MIN_CONTRAST_TEXT = 4.5
MIN_CONTRAST_LINE = 3.0
MIN_CONTRAST_LOGO = 2.0
WHITE_FRAME_LUMINANCE = 0.5
DARK_FRAME_LUMINANCE = 0.05          # luminance of a dark picture background: #14171c has 0.008, #0064c8 has 0.13
_MATH_KEYS = ("fontset", "rm", "it", "bf", "cal")
POWER_CHARS = "0123456789\u2212"     # what the powers of ten on a log axis are made of (minus sign included)


def register_font(font) -> None:
    """Register the theme's font files under FONT_FAMILY (or remove an earlier registration
    when `font` is None). Without a bold file the regular file serves bold too, so bold text is
    drawn regular and matplotlib prints no message. Italic text uses the regular file as well."""
    from matplotlib import font_manager as fm
    mgr = fm.fontManager
    mgr.ttflist[:] = [e for e in mgr.ttflist if e.name != FONT_FAMILY]
    if font:
        regular = font["regular"]
        for path, weight in ((regular, 400), (font.get("bold") or regular, 700)):
            mgr.ttflist.append(fm.FontEntry(fname=str(path), name=FONT_FAMILY, style="normal",
                                            variant="normal", weight=weight, stretch="normal",
                                            size="scalable"))
    mgr._findfont_cached.cache_clear()


def font_has_power_chars(font) -> bool:
    """True when every font file of the theme has the digits and the minus sign U+2212. Mathtext
    draws a power of ten (10^-1) in the font of the tick label and does not fall back per
    character, so a font without one of them would give a box in place of it."""
    from matplotlib.ft2font import FT2Font
    for path in {str(font["regular"]), str(font.get("bold") or font["regular"])}:
        cmap = FT2Font(path).get_charmap()
        if any(ord(c) not in cmap for c in POWER_CHARS):
            return False
    return True


def theme_file_problem(theme):
    """(key, text) for the first font or logo file of the theme that the engine cannot open, else
    None. The kit side judges the bytes (themes.font_problem); this opens the files for real."""
    font = theme.get("font") or {}
    for key in ("regular", "bold"):
        if font.get(key):
            try:
                from matplotlib.ft2font import FT2Font
                FT2Font(str(font[key])).set_size(12, 72)
            except Exception as exc:
                return f"font.{key}", f"the file {Path(font[key]).name} cannot be opened as a font ({exc})"
    logo = theme.get("logo")
    if logo:
        try:
            from PIL import Image
            with Image.open(logo["file"]) as im:
                im.load()
        except Exception as exc:
            return "logo.file", f"the file {Path(logo['file']).name} cannot be read as a picture ({exc})"
    return None


def setup_matplotlib(theme=None) -> None:
    """Set every rcParam a theme decides: font sizes, colours and the widths of axes, ticks
    and grid. Called by each Composer, so a theme never leaks into the next one. Everything else
    goes back to matplotlib's defaults first, so a user's matplotlibrc cannot change a film
    (rcdefaults leaves the backend alone)."""
    matplotlib.rcdefaults()
    theme = themes.default() if theme is None else theme
    c = theme["colors"]
    font = theme.get("font")
    register_font(font)
    if font and font_has_power_chars(font):
        math = {"mathtext.fontset": "custom", "mathtext.rm": FONT_FAMILY, "mathtext.it": FONT_FAMILY + ":italic",
                "mathtext.bf": FONT_FAMILY + ":bold", "mathtext.cal": FONT_FAMILY}
    else:                # no font, or one without digits or minus sign: the powers stay DejaVu Sans
        math = {f"mathtext.{k}": matplotlib.rcParamsDefault[f"mathtext.{k}"] for k in _MATH_KEYS}
    matplotlib.rcParams.update(math)
    # mathtext keeps parsed strings; they depend on the font set
    from matplotlib import mathtext
    mathtext.MathTextParser._parse_cached.cache_clear()
    sizes = themes.text_sizes(theme["text_scale"])
    lw = themes.line_widths(theme["line_scale"])
    matplotlib.rcParams.update({
        "font.family": [FONT_FAMILY, FONT] if font else FONT, "font.size": sizes["axis"], "axes.titlesize": sizes["panel"],
        "axes.labelsize": sizes["axis"], "xtick.labelsize": sizes["tick"],
        "ytick.labelsize": sizes["tick"], "legend.fontsize": sizes["tick"],
        "axes.unicode_minus": True, "path.simplify": True,
        "text.color": c["axes"], "axes.edgecolor": c["axes"], "axes.labelcolor": c["axes"],
        "axes.facecolor": c["plot"], "figure.facecolor": c["background"],
        "savefig.facecolor": c["background"], "xtick.color": c["axes"], "ytick.color": c["axes"],
        "grid.color": c["grid"], "legend.facecolor": c["plot"], "legend.labelcolor": c["axes"],
        "axes.linewidth": lw["axes"], "xtick.major.width": lw["axes"], "ytick.major.width": lw["axes"],
        "xtick.minor.width": lw["minor_tick"], "ytick.minor.width": lw["minor_tick"],
        "grid.linewidth": lw["grid"],
    })


def pad(lo: float, hi: float, log: bool = False, frac: float = 0.05) -> tuple:
    """A range plus 5 % on each side (multiplicative on a log axis)."""
    lo, hi = float(lo), float(hi)
    if log:
        if lo <= 0 or hi <= 0:
            raise board.BoardError("a log axis needs values above 0")
        if hi == lo:
            return lo / 1.5, hi * 1.5
        f = (hi / lo) ** frac
        return lo / f, hi * f
    if hi == lo:
        d = abs(lo) * 0.05 or 1.0
        return lo - d, hi + d
    d = (hi - lo) * frac
    return lo - d, hi + d


def column_label(film, name: str) -> str:
    return board.axis_label(film.meta, name)


def decade_ticks(lo: float, hi: float, max_ticks: int = 8) -> list:
    """Ticks at whole decades inside [lo, hi]: every decade, or every n-th one so that at
    most max_ticks remain. The exponents are multiples of n, so 10^0 is a tick whenever
    1 lies in the range. Fewer than two decades in range: []."""
    e0, e1 = math.ceil(math.log10(lo) - 1e-9), math.floor(math.log10(hi) + 1e-9)
    if e1 - e0 < 1:
        return []
    step = max(1, math.ceil((e1 - e0 + 1) / max_ticks))
    return [10.0 ** e for e in range(e0, e1 + 1) if e % step == 0]


class CommaFormatter(Formatter):
    """Wraps a tick formatter and writes a decimal comma (German)."""

    def __init__(self, base):
        self.base = base

    def set_axis(self, axis):
        super().set_axis(axis)
        self.base.set_axis(axis)

    def set_locs(self, locs):
        self.base.set_locs(locs)

    def __call__(self, x, pos=None):
        return self.base(x, pos).replace(".", ",")

    def get_offset(self):
        return self.base.get_offset().replace(".", ",")


class SomeLogLabels(Formatter):
    """Wraps the formatter of the small ticks of a log axis. Only the ticks at the given multiples
    of a power of ten keep their label."""

    def __init__(self, base, multiples):
        self.base, self.multiples = base, multiples

    def set_axis(self, axis):
        super().set_axis(axis)
        self.base.set_axis(axis)

    def set_locs(self, locs):
        self.base.set_locs(locs)

    def __call__(self, x, pos=None):
        multiple = round(x / 10.0 ** math.floor(math.log10(x) + 1e-9)) if x > 0 else 0
        return self.base(x, pos) if multiple in self.multiples else ""


def _tick_label_boxes(axis, renderer) -> list:
    """The boxes of the tick labels an axis draws, in the order along the axis."""
    axis.axes.get_tightbbox(renderer)                   # puts the labels in their places
    lo, hi = sorted(axis.get_view_interval())
    ticks = [t for t in axis.get_major_ticks() + axis.get_minor_ticks()
             if lo <= t.get_loc() <= hi and t.label1.get_visible() and t.label1.get_text()]
    return [t.label1.get_window_extent(renderer) for t in sorted(ticks, key=lambda t: t.get_loc())]


def thin_log_labels(axis, renderer) -> None:
    """Leaves out labels between the powers of ten when labels of a log axis lie on each other.
    At least two labels stay. An axis whose labels are clear is not changed."""
    def collide(boxes) -> bool:
        return any(a.overlaps(b) for a, b in zip(boxes, boxes[1:]))

    if not collide(_tick_label_boxes(axis, renderer)):
        return
    base = axis.get_minor_formatter()
    for multiples in ((2, 4, 6, 8), (3,), ()):
        before = axis.get_minor_formatter()
        axis.set_minor_formatter(SomeLogLabels(base, multiples))
        boxes = _tick_label_boxes(axis, renderer)
        if len(boxes) < 2:
            axis.set_minor_formatter(before)
            return
        if not collide(boxes):
            return


def german_ticks(ax, axes=("x", "y")) -> None:
    for name in axes:
        axis = ax.xaxis if name == "x" else ax.yaxis
        fmt = axis.get_major_formatter()
        if not isinstance(fmt, CommaFormatter):
            axis.set_major_formatter(CommaFormatter(fmt))


TEXT_SLACK_IN = 0.02    # a text panel's drawn text may pass its rect by this much before it is warned about
TITLE_MIN = 20          # pt; a longer title is cut with an ellipsis and warned about
CAPTION_MIN = 16        # pt; a caption shrinks to this on two lines, then is cut
FOOTER_MIN = 11         # pt; the footer shrinks to this, then is cut
GLYPH_RE = re.compile(r"Glyph (\d+) .*missing from font")


def missing_glyphs(caught) -> list:
    """The characters of matplotlib's "Glyph N (...) missing from font(s) ..." warnings,
    each once, in order."""
    out = []
    for w in caught:
        m = GLYPH_RE.search(str(w.message))
        if m and chr(int(m.group(1))) not in out:
            out.append(chr(int(m.group(1))))
    return out


def char_name(ch: str) -> str:
    return f"'{ch}' (U+{ord(ch):04X} {unicodedata.name(ch, 'unnamed')})"


def fit_text(text, max_px: float, renderer) -> None:
    """Shorten a Text with an ellipsis until it is at most max_px wide (measured once)."""
    full = text.get_text()
    if max_px <= 0 or text.get_window_extent(renderer).width <= max_px:
        return
    lo, hi = 0, len(full)
    while lo < hi:                     # longest prefix that fits with the ellipsis
        mid = (lo + hi + 1) // 2
        text.set_text(full[:mid].rstrip() + "…")
        if text.get_window_extent(renderer).width <= max_px:
            lo = mid
        else:
            hi = mid - 1
    text.set_text(full[:lo].rstrip() + "…")


def no_math_legend(ax, **kw):
    """A legend whose labels are drawn as plain text, never as mathtext."""
    leg = ax.legend(**kw)
    for t in leg.get_texts():
        t.set_parse_math(False)
    return leg


# ── sources ─────────────────────────────────────────────────────────────────

class Source:
    """One film folder with its arrays (loaded on first use)."""

    def __init__(self, spec: str, film_dir):
        self.spec = spec
        self.film = board.Film(film_dir)
        self._field = self._profile = self._x = self._ref = self._mask = None
        self._png_cache = {}

    @property
    def field(self):
        if self._field is None:
            self._field = np.load(self.film.dir / "field.npy", mmap_mode="r")
        return self._field

    @property
    def mask(self):
        if self._mask is None and (self.film.dir / "mask.npy").is_file():
            self._mask = np.load(self.film.dir / "mask.npy").astype(bool)
        return self._mask

    @property
    def profile(self):
        if self._profile is None:
            self._profile = np.load(self.film.dir / "profile.npy", mmap_mode="r")
        return self._profile

    @property
    def x(self):
        if self._x is None:
            self._x = np.load(self.film.dir / "x.npy")
        return self._x

    @property
    def reference(self):
        if self._ref is None and (self.film.dir / "reference.npy").is_file():
            self._ref = np.load(self.film.dir / "reference.npy", mmap_mode="r")
        return self._ref

    def png_path(self, k: int) -> Path:
        i = self.film.header.index("file")
        name = self.film.rows[k][i]
        if isinstance(name, float):
            name = f"{name:g}"
        return self.film.dir / str(name)

    def png(self, k: int) -> np.ndarray:
        if k not in self._png_cache:
            from PIL import Image
            with Image.open(self.png_path(k)) as im:
                arr = np.asarray(im.convert("RGB"))
            if len(self._png_cache) > 4:
                self._png_cache.clear()
            self._png_cache[k] = arr
        return self._png_cache[k]

    def curve(self, cut: str, x: str, y: str) -> tuple:
        """(cut values, x, y) as float arrays (board.Film.curve_columns: curves.csv, a
        sync column interpolated from frames.csv over t, or frames.csv)."""
        cols, _ = self.film.curve_columns([cut, x, y])
        return (np.array(cols[cut], float), np.array(cols[x], float), np.array(cols[y], float))


def load_sources(spec_dirs: dict) -> dict:
    return {spec: Source(spec, d) for spec, d in spec_dirs.items()}


# ── panels ──────────────────────────────────────────────────────────────────

class Panel:
    """Base: the panel's box in figure fractions, its label and the end-of-run note.

    The composer calls header() on every panel first, gives all panels of one row the
    same label band (extra_top), and then calls build()."""

    margins = (0.12, 0.12, 0.12, 0.12)   # left, bottom, right, top in inches
    uses_end_note = True

    def __init__(self, comp, panel: dict):
        self.comp = comp
        self.spec = panel
        self.board = comp.board
        x, y, w, h = panel["rect"]
        self.box = (x, 1.0 - y - h, w, h)      # matplotlib: origin bottom left
        self.end_text = None
        self.label_text = None
        self.extra_top = 0.0
        self.found = True
        self.problem = ""

    def inner(self, margins=None, label=True) -> list:
        """The axes rect inside the box, after the label band and the margins."""
        fw, fh = self.comp.fig_in
        left, bottom, right, top = margins or self.margins
        if label and self.spec.get("label"):
            top += board.LABEL_IN + self.extra_top
        x0, y0, w, h = self.box
        return [x0 + left / fw, y0 + bottom / fh, max(w - (left + right) / fw, 0.01),
                max(h - (bottom + top) / fh, 0.01)]

    def header(self, fig) -> None:
        """The label and the end note; sets extra_top when the note needs its own line."""
        x0, y0, w, h = self.box
        fw, fh = self.comp.fig_in
        if self.spec.get("label"):
            self.label_text = fig.text(x0 + 0.1 / fw, y0 + h - 0.12 / fh, self.spec["label"], ha="left",
                                       va="top", fontsize=self.comp.sizes["panel"], fontweight="bold",
                                       color=self.comp.colors["label"], parse_math=False)
        self.end_text = fig.text(x0 + w - 0.1 / fw, y0 + h - 0.14 / fh, "", ha="right", va="top",
                                 fontsize=self.comp.sizes["note"], color=self.comp.colors["end_note"],
                                 fontstyle="italic",
                                 parse_math=False)
        if self.label_text is None:
            return
        r, dpi = self.comp.renderer, self.comp.dpi
        width_px = w * fw * dpi - 0.2 * dpi
        label_px = self.label_text.get_window_extent(r).width
        note_px = 0.0
        if self.uses_end_note:
            self.end_text.set_text(self.comp.end_note)
            note_px = self.end_text.get_window_extent(r).width + 0.25 * dpi
            self.end_text.set_text("")
        if label_px + note_px > width_px and self.uses_end_note:
            # no room beside the label: the end note goes in a line below it
            self.end_text.set_y(y0 + h - 0.62 / fh)
            self.extra_top = 0.32
        fit_text(self.label_text, width_px, r)

    def build(self, fig) -> None:
        pass

    def set_end(self, ended: bool) -> None:
        if self.end_text is not None:
            self.end_text.set_text(self.comp.end_note if ended else "")

    def update(self, tau: float) -> None:
        pass

    def drawing_bbox(self):
        """Display bbox of what the panel draws (axes with ticks and labels, colour bar)."""
        boxes = [a.get_tightbbox(self.comp.renderer) for a in self.drawn_axes()]
        boxes = [b for b in boxes if b is not None and b.width > 0 and b.height > 0]
        return Bbox.union(boxes) if boxes else None

    def drawn_axes(self) -> list:
        ax = getattr(self, "ax", None)
        return [ax] if ax is not None else []

    # ── legend placement, shared by curve and profile panels ──

    def legend_curves(self) -> list:
        """[(x, y)] of everything the legend should not cover over the whole film."""
        return []

    dash_periods = ()           # points, one per drawn line with a dash pattern (curve panels fill it)

    def legend_handlelength(self) -> float:
        """The legend handle in font sizes. A dash pattern is drawn in units of the line width, so
        a thick line with a long pattern needs a longer handle than the default to show one full
        period; otherwise `contrast` (thick lines) looks solid in the legend. At line_scale 1 or
        less the handle keeps its old length, so that light and dark keep their pixels."""
        if self.comp.theme["line_scale"] <= 1.0:
            return LEGEND_HANDLE_MIN
        need = max(self.dash_periods, default=0.0) / self.comp.sizes["tick"]
        return min(max(LEGEND_HANDLE_MIN, need), LEGEND_HANDLE_MAX)

    def legend_obstacles(self) -> list:
        """[(name, display Bbox)] of what the legend should not hide besides the curves: the
        resting end marker of each curve and the guide labels."""
        return []

    def legend_hides(self, leg=None) -> list:
        """The names of the obstacles that the legend (default: the drawn one) covers."""
        box = (leg or self.legend).get_window_extent(self.comp.renderer).padded(4)
        return [name for name, b in self.legend_obstacles() if box.overlaps(b)]

    def _covered(self, leg, curves) -> float:
        """Display length (px) of the curves [(x, y)] that lies under the legend box."""
        return self._covered_box(leg.get_window_extent(self.comp.renderer).padded(4), curves)

    def _covered_box(self, box, curves) -> float:
        """Display length (px) of the curves [(x, y)] that lies inside the display box.

        Points are clipped to the axes (plus 10 px) first: what lies outside is not drawn,
        and a value far off the axis (an unstable profile) cannot make a huge segment."""
        ab = self.ax.get_window_extent(self.comp.renderer)
        total = 0.0
        for x, y in curves:
            xy = self.ax.transData.transform(np.column_stack([np.asarray(x, float), np.asarray(y, float)]))
            ok = np.all(np.isfinite(xy), axis=1)
            xy = xy[ok]
            if len(xy) < 2:
                continue
            xy[:, 0] = np.clip(xy[:, 0], ab.x0 - 10, ab.x1 + 10)
            xy[:, 1] = np.clip(xy[:, 1], ab.y0 - 10, ab.y1 + 10)
            seg = np.diff(xy, axis=0)
            lengths = np.hypot(seg[:, 0], seg[:, 1])
            # sample every 3 px along the line, so densely and sparsely sampled stretches
            # weigh by their length on screen, not by their number of rows
            n = np.maximum(1, (lengths / 3).astype(int))
            idx = np.repeat(np.arange(len(seg)), n)
            frac = (np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)) / np.repeat(n, n)
            pts = xy[idx] + seg[idx] * frac[:, None]
            inside = ((pts[:, 0] >= box.x0) & (pts[:, 0] <= box.x1)
                      & (pts[:, 1] >= box.y0) & (pts[:, 1] <= box.y1))
            share = np.bincount(idx, weights=inside.astype(float), minlength=len(seg)) / n
            total += float(np.sum(lengths * share))
        return total

    def _legend_style(self) -> dict:
        return {"frameon": True, "framealpha": 0.85, "edgecolor": "none",
                "facecolor": self.comp.colors["plot"], "labelcolor": self.comp.colors["axes"],
                "handlelength": self.legend_handlelength()}

    def _legend(self, fig, loc: str) -> None:
        """The legend. "best" is chosen once at build time from legend_curves() (the
        complete curves, every profile of the film), never from the part drawn so far;
        "outside" puts it to the right of the axes and narrows the axes so that it stays
        inside the panel."""
        style = self._legend_style()
        if loc == "outside":
            leg = no_math_legend(self.ax, loc="upper left", bbox_to_anchor=(1.02, 1.0),
                                 borderaxespad=0.0, **style)
            fw, _ = self.comp.fig_in
            width = leg.get_window_extent(self.comp.renderer).width / (fw * self.comp.dpi)
            pos = self.ax.get_position()
            self.ax.set_position([pos.x0, pos.y0, max(pos.width - width - 0.25 / fw, 0.05), pos.height])
            self.legend, self.legend_loc = leg, loc
            return
        if loc == "best":
            curves = self.legend_curves()
            scores = []
            for cand in LEGEND_CANDIDATES:
                leg = no_math_legend(self.ax, loc=cand, **style)
                hidden = len(self.legend_hides(leg))
                scores.append((self._covered(leg, curves) + LEGEND_OBSTACLE_PX * hidden,
                               LEGEND_CANDIDATES.index(cand), cand))
                leg.remove()
            loc = min(scores)[2]
        self.legend = no_math_legend(self.ax, loc=loc, **style)
        self.legend_loc = loc


class FramesPanel(Panel):
    def build(self, fig) -> None:
        self.src = self.comp.sources[self.spec["source"]]
        self.values = self.src.film.sync_values(board.sync_column(self.board, self.spec))
        self.ax = fig.add_axes(self.inner(board.FRAMES_MARGINS))
        self.ax.set_axis_off()
        self.k = 0
        self.im = self.ax.imshow(self.src.png(0), interpolation="antialiased")

    def shown(self, tau: float) -> tuple:
        """(sync value of the snapshot on screen, blended?) at tau."""
        k = board.choose(self.values, tau)[0]
        return self.values[k], False

    def update(self, tau: float) -> None:
        k, _, ended = board.choose(self.values, tau)
        if k != self.k:
            self.im.set_data(self.src.png(k))
            self.k = k
        self.set_end(ended)


class FieldPanel(Panel):
    def build(self, fig) -> None:
        self.src = self.comp.sources[self.spec["source"]]
        film = self.src.film
        meta = film.meta
        cfg = self.spec.get("field") or {}
        self.values = film.sync_values(board.sync_column(self.board, self.spec))
        self.levels = board.field_values(film)
        # a discrete field (meta.json field_values) is never blended
        self.interpolate = bool(cfg.get("interpolate", True)) and not self.levels
        data = self.src.field
        vmin = cfg.get("vmin", meta.get("vmin"))
        vmax = cfg.get("vmax", meta.get("vmax"))
        if vmin is None or vmax is None:
            lo, hi = pad(float(np.nanmin(data)), float(np.nanmax(data)))
            vmin = lo if vmin is None else vmin
            vmax = hi if vmax is None else vmax
        self.vmin, self.vmax = float(vmin), float(vmax)
        extent = meta.get("extent")
        has_axes = isinstance(extent, list) and len(extent) == 4
        self.has_axes = has_axes
        margins = board.field_margins(has_axes, self.comp.mfac)
        if has_axes:
            aspect = abs(extent[1] - extent[0]) / max(abs(extent[3] - extent[2]), 1e-300)
        else:
            aspect = data.shape[2] / data.shape[1]
        # colour bar right of the image, or below it when that leaves a larger image
        fw, fh = self.comp.fig_in
        left, bottom, right, top = margins
        band = (board.LABEL_IN + self.extra_top) if self.spec.get("label") else 0.0
        bw, bh = self.box[2] * fw, self.box[3] * fh
        side = min((bw - left - right) / aspect, bh - bottom - top - band)
        below = min((bw - left - 0.3) / aspect, bh - bottom - 1.05 - top - band)
        self.cbar_below = below > 1.05 * side
        if self.cbar_below:
            margins = (left, bottom + 1.05, 0.3, top)
        self.cbar_bottom = bottom
        rect = self.inner(margins)
        self.ax = fig.add_axes(rect)
        cmap = plt.get_cmap(cfg.get("cmap") or meta.get("cmap") or "viridis").copy()
        # row 0 of field[k] is y0, drawn at the bottom, with or without extent
        kw = {"interpolation": "nearest", "origin": "lower"}
        if self.levels:
            # a discrete field: one colour per value (the colour the continuous map gives it)
            # and a colour bar of separate patches, one per value
            lv = self.levels
            colors = [cmap(min(max((v - self.vmin) / ((self.vmax - self.vmin) or 1.0), 0.0), 1.0)) for v in lv]
            cmap = ListedColormap(colors)
            if len(lv) == 1:
                bounds = [lv[0] - 0.5, lv[0] + 0.5]
            else:
                mids = [(a + b) / 2 for a, b in zip(lv, lv[1:])]
                bounds = [lv[0] - (lv[1] - lv[0]) / 2] + mids + [lv[-1] + (lv[-1] - lv[-2]) / 2]
            kw["norm"] = BoundaryNorm(bounds, len(lv))
        else:
            kw.update(vmin=self.vmin, vmax=self.vmax)
        cmap.set_bad(self.comp.colors["empty"])
        kw["cmap"] = cmap
        if has_axes:
            kw.update(extent=extent)
            unit = meta.get("unit_xy")
            self.ax.set_xlabel((meta.get("x_label") or "x") + (f" in {unit}" if unit else ""),
                               parse_math=False)
            self.ax.set_ylabel((meta.get("y_label") or "y") + (f" in {unit}" if unit else ""),
                               parse_math=False)
        else:
            self.ax.set_xticks([])
            self.ax.set_yticks([])
        self.im = self.ax.imshow(self.frame(tau=self.values[0]), **kw)
        cbkw = {"spacing": "uniform", "drawedges": True} if self.levels else {}
        if self.cbar_below:
            cax = fig.add_axes([rect[0], rect[1] - (bottom + 0.35) / fh, rect[2], 0.22 / fh])
            cb = fig.colorbar(self.im, cax=cax, orientation="horizontal", **cbkw)
            if not self.levels and self.comp.sizes["tick"] > 15:
                cb.locator = MaxNLocator(5)        # larger ticks need more room each
                cb.update_ticks()
        else:
            cax = fig.add_axes([rect[0] + rect[2] + 0.25 / fw, rect[1], 0.22 / fw, rect[3]])
            cb = fig.colorbar(self.im, cax=cax, **cbkw)
        if self.levels:
            cb.set_ticks(self.levels)
            cb.minorticks_off()
            cb.dividers.set_color(self.comp.colors["divider"])
        self.cbar = cb
        label = cfg.get("label") or meta.get("field_label") or ""
        if label:
            cb.set_label(label, parse_math=False)
        if self.comp.lang == "de":
            german_ticks(self.ax)
            german_ticks(cax, ("x",) if self.cbar_below else ("y",))
        self.cax = cax
        self.ax.set_anchor("C")

    def drawn_axes(self) -> list:
        return [self.ax, self.cax]

    def frame(self, tau: float) -> np.ndarray:
        k, a, _ = board.choose(self.values, tau)
        u = np.asarray(self.src.field[k], np.float32)
        if self.interpolate and a > 0 and k + 1 < len(self.values):
            u = (1.0 - a) * u + a * np.asarray(self.src.field[k + 1], np.float32)
        mask = self.src.mask
        if mask is not None:
            u = np.ma.masked_array(u, mask=mask)
        return u

    def shown(self, tau: float) -> tuple:
        k, a, _ = board.choose(self.values, tau)
        return self.values[k], self.interpolate and a > 0 and k + 1 < len(self.values)

    def update(self, tau: float) -> None:
        self.im.set_data(self.frame(tau))
        self.set_end(board.choose(self.values, tau)[2])

    def place_colorbar(self) -> None:
        """Move the colour bar next to (or under) the image once the aspect fixed its size."""
        pos = self.ax.get_position()
        fw, fh = self.comp.fig_in
        if self.cbar_below:
            bottom = self.cbar_bottom
            self.cax.set_position([pos.x0, pos.y0 - (bottom + 0.35) / fh, pos.width, 0.22 / fh])
        else:
            self.cax.set_position([pos.x1 + 0.2 / fw, pos.y0, 0.22 / fw, pos.height])


class ProfilePanel(Panel):
    def build(self, fig) -> None:
        self.src = self.comp.sources[self.spec["source"]]
        film = self.src.film
        cfg = self.spec.get("profile") or {}
        self.values = film.sync_values(board.sync_column(self.board, self.spec))
        m = self.comp.mfac
        self.ax = fig.add_axes(self.inner((1.05 * m, 0.8 * m, 0.3, 0.15)))
        x = np.asarray(self.src.x, float)
        prof = self.src.profile
        ref = self.src.reference if cfg.get("reference", True) else None
        if cfg.get("ylim"):
            ylim = cfg["ylim"]
        else:
            lo, hi = float(np.nanmin(prof)), float(np.nanmax(prof))
            if ref is not None:
                lo, hi = min(lo, float(np.nanmin(ref))), max(hi, float(np.nanmax(ref)))
            ylim = pad(lo, hi)
        self.ax.set_xlim(*(cfg.get("xlim") or (float(x.min()), float(x.max()))))
        self.ax.set_ylim(*ylim)
        self.ax.set_xlabel(cfg.get("xlabel") or film.meta.get("x_label") or "x", parse_math=False)
        self.ax.set_ylabel(cfg.get("ylabel") or film.meta.get("field_label") or "", parse_math=False)
        lw = self.comp.lw
        self.ax.grid(True, color=self.comp.colors["grid"], lw=lw["grid"])
        default = ["Rechnung", "Referenz"] if self.comp.lang == "de" else ["simulation", "reference"]
        legend = cfg.get("legend") or default
        color = self.comp.series_color(1 if cfg.get("color") is None else cfg["color"])
        width = float(cfg["width"]) if cfg.get("width") is not None else lw["profile"]
        (self.line,) = self.ax.plot(x, prof[0], color=color, lw=width, label=legend[0])
        self.drawn_colors = [{"label": legend[0], "color": color, "fixed": isinstance(cfg.get("color"), str)}]
        self.ref = ref
        self.ref_line = None
        self.legend = None
        if ref is not None:
            (self.ref_line,) = self.ax.plot(x, ref[0], color=self.comp.colors["reference"],
                                            lw=lw["reference"], ls="--",
                                            label=legend[1] if len(legend) > 1 else default[1])
            self._legend(fig, cfg.get("legend_loc") or "best")
        if self.comp.lang == "de":
            german_ticks(self.ax)
        self.k = -1

    def legend_curves(self) -> list:
        """The profiles and references of the source, at most 40 snapshots spread over all
        of them (the legend stays put for the whole film)."""
        x = np.asarray(self.src.x, float)
        n = len(self.values)
        ks = sorted(set(np.linspace(0, n - 1, min(n, 40)).round().astype(int).tolist()))
        out = [(x, np.asarray(self.src.profile[k], float)) for k in ks]
        if self.ref is not None:
            out += [(x, np.asarray(self.ref[k], float)) for k in ks]
        return out

    def shown(self, tau: float) -> tuple:
        k = board.choose(self.values, tau)[0]
        return self.values[k], False

    def update(self, tau: float) -> None:
        k, _, ended = board.choose(self.values, tau)
        if k != self.k:
            self.line.set_ydata(self.src.profile[k])
            if self.ref_line is not None:
                self.ref_line.set_ydata(self.ref[k])
            self.k = k
        self.set_end(ended)


class CurvePanel(Panel):
    def build(self, fig) -> None:
        cfg = self.spec.get("curve") or {}
        cut = board.sync_column(self.board, self.spec)
        xscale = float(cfg.get("xscale") or 1.0)
        yscale = float(cfg.get("yscale") or 1.0)
        self.logx, self.logy = bool(cfg.get("logx")), bool(cfg.get("logy"))
        ghost = cfg.get("ghost", True)
        m = self.comp.mfac
        self.ax = fig.add_axes(self.inner((1.15 * m, 0.8 * m, 0.35, 0.15)))
        self.series = []
        self.drawn_colors = []
        self.dash_periods = []
        lw, colors = self.comp.lw, self.comp.colors
        plan = self.comp.curve_colors(board.curve_series(self.board, self.spec))
        all_x, all_y = [], []
        for i, s in enumerate(board.curve_series(self.board, self.spec)):
            src = self.comp.sources[s["source"]]
            c, xv, yv = src.curve(cut, s["x"], s["y"])
            xv, yv = xv * xscale, yv * yscale
            keep = np.isfinite(xv) & np.isfinite(yv) & np.isfinite(c)
            if self.logx:
                keep &= xv > 0
            if self.logy:
                keep &= yv > 0
            c, xv, yv = c[keep], xv[keep], yv[keep]
            if len(c) == 0:
                raise board.BoardError(f"panel {self.spec['id']}: series {s['y']} of {s['source']} "
                                       f"has no plottable points")
            cmax = np.maximum.accumulate(c)
            color = plan[i]
            self.drawn_colors.append({"label": s["label"], "color": color,
                                      "fixed": isinstance(s.get("color"), str)})
            style = (SERIES_STYLES[themes.STYLE_NAMES.index(s["style"])] if s.get("style")
                     else SERIES_STYLES[i % len(SERIES_STYLES)])
            width = float(s["width"]) if s.get("width") is not None else lw["series"]
            if not isinstance(style, str):
                self.dash_periods.append(sum(style[1]) * width)
            if ghost:
                self.ax.plot(xv, yv, color=colors["ghost"], lw=lw["ghost"], zorder=1)
            (line,) = self.ax.plot(xv[:1], yv[:1], color=color, lw=width, ls=style, zorder=3 + 0.01 * i,
                                   label=s["label"])
            (dot,) = self.ax.plot(xv[:1], yv[:1], "o", color=color, ms=lw["marker"], zorder=4 + 0.01 * i,
                                  markeredgecolor=colors["plot"], markeredgewidth=lw["marker_edge"])
            self.series.append({"c": cmax, "x": xv, "y": yv, "line": line, "dot": dot,
                                "src": src, "values": c, "color": color,
                                "snapshot": self._snapshot_panel(s["source"], cut, cfg)})
            all_x.append(xv)
            all_y.append(yv)
        xs, ys = np.concatenate(all_x), np.concatenate(all_y)
        if self.logx:
            self.ax.set_xscale("log")
        if self.logy:
            self.ax.set_yscale("log")
        self.ax.set_xlim(*(cfg.get("xlim") or pad(xs.min(), xs.max(), self.logx)))
        self.ax.set_ylim(*(cfg.get("ylim") or pad(ys.min(), ys.max(), self.logy)))
        for log, axis, lim in ((self.logx, self.ax.xaxis, self.ax.get_xlim()),
                               (self.logy, self.ax.yaxis, self.ax.get_ylim())):
            ticks = decade_ticks(*lim) if log else []
            if log and self.comp.theme.get("font") and not font_has_power_chars(self.comp.theme["font"]):
                axis.set_tick_params(which="both", labelfontfamily=FONT)     # the powers in DejaVu Sans
            if ticks:
                axis.set_major_locator(FixedLocator(ticks))
                if len(ticks) > 1 and ticks[1] / ticks[0] > 10:
                    axis.set_minor_formatter(NullFormatter())
        first = self.comp.sources[board.curve_series(self.board, self.spec)[0]["source"]]
        sx = board.curve_series(self.board, self.spec)[0]
        self.ax.set_xlabel(cfg.get("xlabel") or column_label(first.film, sx["x"]), parse_math=False)
        self.ax.set_ylabel(cfg.get("ylabel") or column_label(first.film, sx["y"]), parse_math=False)
        self.ax.grid(True, which="major", color=colors["grid"], lw=lw["grid"])
        self.hidden_guides = []
        self._guide_lines = []
        for i, g in enumerate(cfg.get("guides") or []):
            self._guide(g, i)
        self._label_guides(cfg.get("legend_loc") or "best")
        if self.comp.lang == "de":
            german_ticks(self.ax)
        self.legend = None
        if len(self.series) > 1:
            self._legend(fig, cfg.get("legend_loc") or "best")
        for log, axis in ((self.logx, self.ax.xaxis), (self.logy, self.ax.yaxis)):
            if log:
                thin_log_labels(axis, self.comp.renderer)

    def _snapshot_panel(self, source: str, cut: str, cfg: dict):
        """The image panel that shows this source on the same sync column, when the
        marker follows its snapshots (curve.marker "snapshot", the default)."""
        if cfg.get("marker", "snapshot") != "snapshot":
            return None
        for p in self.board["panels"]:
            if (p["kind"] in board.SOURCE_KINDS and p.get("source") == source
                    and board.sync_column(self.board, p) == cut):
                return p["id"]
        return None

    def _guide(self, g: dict, i: int) -> None:
        s = self.series[g.get("series") or 0]
        lx, ly = np.log10(s["x"]), np.log10(s["y"])
        if g.get("x_range"):
            x0, x1 = (float(v) for v in g["x_range"])
        else:
            x0, x1 = 10 ** (lx.min() + 0.2 * np.ptp(lx)), 10 ** (lx.max() - 0.1 * np.ptp(lx))
        if g.get("at"):
            ax_, ay_ = g["at"]
        else:
            xm = 10 ** (0.5 * (lx.min() + lx.max()))
            order = np.argsort(lx)
            ym = 10 ** float(np.interp(np.log10(xm), lx[order], ly[order]))
            ax_, ay_ = xm, ym * 0.55
        # only the part inside the y limits (and the x limits) of the axes is drawn
        slope = float(g["slope"])
        (xl0, xl1), (yl0, yl1) = self.ax.get_xlim(), self.ax.get_ylim()
        lo, hi = max(x0, min(xl0, xl1)), min(x1, max(xl0, xl1))
        if slope != 0:
            xa, xb = sorted(ax_ * (np.array([yl0, yl1]) / ay_) ** (1.0 / slope))
            lo, hi = max(lo, xa), min(hi, xb)
        elif not min(yl0, yl1) <= ay_ <= max(yl0, yl1):
            hi = lo                                   # a flat guide outside the y range
        if not hi > lo * (1 + 1e-9):
            self.hidden_guides.append(i)
            return
        xg = np.array([lo, hi])
        yg = ay_ * (xg / ax_) ** slope
        label = g.get("label") or f"slope {g['slope']:g}"
        color = guide_color(s["color"], self.comp.colors["plot"])
        (line,) = self.ax.plot(xg, yg, color=color, lw=self.comp.lw["guide"],
                               ls=GUIDE_DASHES[i % len(GUIDE_DASHES)], zorder=2)
        self._guide_lines.append({"line": line, "label": label, "color": color, "xg": xg, "yg": yg,
                                  "lo": lo, "hi": hi, "at": (ax_, ay_), "slope": slope})

    def _fixed_legend_box(self, loc: str):
        """The display box of a legend with a fixed place inside the axes, built and removed
        again; None when the panel has no such legend ("best" is chosen later from the guide
        labels, "outside" lies beside the axes)."""
        if len(self.series) < 2 or loc in ("best", "outside"):
            return None
        leg = no_math_legend(self.ax, loc=loc, **self._legend_style())
        box = leg.get_window_extent(self.comp.renderer).padded(4)
        leg.remove()
        return box

    def _label_guides(self, legend_loc: str) -> None:
        """The labels of all guides, after all guide lines are drawn.

        The label sits at the line's end: above or below it, ending there or starting there.
        Of the four places the one wins that covers the least of the complete series curves
        and of the guide itself and stays inside the axes; ties keep the order below.
        In a stacked film (a flat curve panel) the end places can all be covered. Then more
        places along the guide compete by the same measure, and a place on an end marker of a
        curve counts as covered too. In a stacked film the other guides count as curves, and a
        place under a fixed legend or on a label already placed counts as covered like a marker.
        A wide film gets none of this."""
        stacked = self.comp.stacked
        legend_box = self._fixed_legend_box(legend_loc) if stacked else None
        axes_box = self.ax.get_window_extent(self.comp.renderer)
        markers = [b for _, b in self._end_boxes()] if stacked else []
        placed = []
        for rec in self._guide_lines:
            line, label, color = rec["line"], rec["label"], rec["color"]
            xg, yg, lo, hi = rec["xg"], rec["yg"], rec["lo"], rec["hi"]
            ax_, ay_ = rec["at"]
            slope = rec["slope"]
            curves = [(c["x"], c["y"]) for c in self.series]
            curves += [(r["xg"], r["yg"]) for r in self._guide_lines] if stacked else [(xg, yg)]
            avoid = markers + ([legend_box] if legend_box is not None else []) + placed if stacked else []

            def place(k, anchor, dx, dy, va, ha):
                text = self.ax.annotate(label, anchor, xytext=(dx, dy), textcoords="offset points",
                                        ha=ha, va=va, fontsize=self.comp.sizes["tick"], color=color,
                                        annotation_clip=False)
                text.set_parse_math(False)
                box = text.get_window_extent(self.comp.renderer).padded(2)
                outside = not (box.x0 >= axes_box.x0 and box.x1 <= axes_box.x1
                               and box.y0 >= axes_box.y0 and box.y1 <= axes_box.y1)
                cost = (self._covered_box(box, curves) + (1e6 if outside else 0.0)
                        + MARKER_COVERED * sum(box.overlaps(b) for b in avoid))
                return (cost, k, text, box)

            places = ((6, "bottom", "right"), (-6, "top", "right"), (-6, "top", "left"), (6, "bottom", "left"))
            options = [place(k, (xg[1], yg[1]), 4 if ha == "left" else 0, dy, va, ha)
                       for k, (dy, va, ha) in enumerate(places)]
            options.sort(key=lambda o: (o[0], o[1]))
            if stacked and options[0][0] > 0:
                k = len(places)
                # centred, or starting at the anchor, first; then ending at it, and the other
                # alignments after them, so that the order of the older places stays as it was
                extra = []
                for frac in GUIDE_LABEL_FRACTIONS:
                    x = lo * (hi / lo) ** frac
                    anchor = (x, ay_ * (x / ax_) ** slope)
                    for dy, va in ((6, "bottom"), (-6, "top")):
                        for ha in (("left",) if frac == 0 else ("center",)):
                            extra.append((anchor, dy, va, ha))
                for frac in GUIDE_LABEL_FRACTIONS:
                    x = lo * (hi / lo) ** frac
                    anchor = (x, ay_ * (x / ax_) ** slope)
                    for dy, va in ((6, "bottom"), (-6, "top")):
                        for ha in (("center", "right") if frac == 0 else ("left", "right")):
                            extra.append((anchor, dy, va, ha))
                for anchor, dy, va, ha in extra:
                    options.append(place(k, anchor, {"left": 4, "right": -4}.get(ha, 0), dy, va, ha))
                    k += 1
                options.sort(key=lambda o: (o[0], o[1]))
            for _, _, text, _ in options[1:]:
                text.remove()
            line.guide_label = options[0][2]
            line.guide_label.covered = options[0][0]
            line.guide_label.covered_other = options[1][0]
            placed.append(options[0][3])

    def _end_boxes(self) -> list:
        """[(name, display box)] of the resting end marker of each curve that lies inside the axes."""
        half = 0.5 * self.comp.lw["marker"] * self.comp.dpi / 72 + 2
        axes_box = self.ax.get_window_extent(self.comp.renderer).padded(1)
        out = []
        for s in self.series:
            px, py = self.ax.transData.transform((s["x"][-1], s["y"][-1]))
            if not axes_box.contains(px, py):            # cut off by xlim or ylim: the marker is not drawn
                continue
            out.append((f"the end of curve {s['line'].get_label()}", Bbox.from_bounds(px - half, py - half, 2 * half, 2 * half)))
        return out

    def legend_obstacles(self) -> list:
        out = self._end_boxes()
        for line in self.ax.lines:
            if hasattr(line, "guide_label"):
                out.append((f"the guide label {line.guide_label.get_text()}",
                            line.guide_label.get_window_extent(self.comp.renderer)))
        return out

    def legend_curves(self) -> list:
        curves = [(s["x"], s["y"]) for s in self.series]
        return curves + [line.get_data() for line in self.ax.lines if hasattr(line, "guide_label")]

    def update(self, tau: float) -> None:
        ended = True
        for s in self.series:
            c, x, y = s["c"], s["x"], s["y"]
            t = tau
            if s["snapshot"] is not None:          # the marker shows the snapshot on screen
                value, blended = self.comp.panel(s["snapshot"]).shown(tau)
                if not blended:
                    t = value
            n = int(np.searchsorted(c, t, side="right"))
            if n <= 0:
                # before the first point that can be drawn (on a log axis: x > 0)
                s["line"].set_visible(False)
                s["dot"].set_visible(False)
                ended = False
                continue
            s["line"].set_visible(True)
            s["dot"].set_visible(True)
            if n >= len(c):
                px, py = x[-1], y[-1]
                s["line"].set_data(x, y)
                ended = ended and tau > c[-1]
            else:
                c0, c1 = c[n - 1], c[n]
                a = 0.0 if c1 <= c0 else (t - c0) / (c1 - c0)
                px, py = x[n - 1] + a * (x[n] - x[n - 1]), y[n - 1] + a * (y[n] - y[n - 1])
                if self.logx and px <= 0 or self.logy and py <= 0:
                    px, py = x[n - 1], y[n - 1]
                s["line"].set_data(np.append(x[:n], px), np.append(y[:n], py))
                ended = False
            s["dot"].set_data([px], [py])
        self.set_end(ended and len(self.series) == 1)


class TextPanel(Panel):
    uses_end_note = False

    def build(self, fig) -> None:
        x0, y0, w, h = self.box
        fw, fh = self.comp.fig_in
        width_in = w * fw - board.TEXT_SIDE_IN
        size = self.comp.sizes["text"]
        chars = max(int(width_in * 72 / (size * board.TEXT_CHAR_EM * self.comp.char_factor)), 10)
        top = y0 + h - (board.TEXT_TOP_LABEL_IN if self.spec.get("label") else board.TEXT_TOP_IN) / fh
        paragraphs = (self.spec.get("text") or {}).get("body", "").split("\n")
        body = "\n".join(textwrap.fill(p, chars) if p.strip() else "" for p in paragraphs)
        self.body = fig.text(x0 + 0.2 / fw, top, body, ha="left", va="top", fontsize=size,
                             color=self.comp.colors["label"], linespacing=board.TEXT_LINE_EM, parse_math=False)

    def overflow(self) -> dict:
        """{side: inches} by which the drawn text leaves the panel's rect (sides left, right, top,
        bottom; only those with more than TEXT_SLACK_IN). Empty when the text is inside."""
        body = getattr(self, "body", None)
        if body is None or not body.get_text().strip():
            return {}
        bb = body.get_window_extent(self.comp.renderer)
        w_px, h_px = self.comp.size
        x0, y0, w, h = self.box
        dpi, slack = self.comp.dpi, TEXT_SLACK_IN
        out = {"left": (x0 * w_px - bb.x0) / dpi, "right": (bb.x1 - (x0 + w) * w_px) / dpi,
               "bottom": (y0 * h_px - bb.y0) / dpi, "top": (bb.y1 - (y0 + h) * h_px) / dpi}
        return {side: round(v, 2) for side, v in out.items() if v > slack}


PANEL_TYPES = {"frames": FramesPanel, "field": FieldPanel, "profile": ProfilePanel,
               "curve": CurvePanel, "text": TextPanel}


def same_rows(panels) -> list:
    """Groups of panels whose rects start at the same height (one row of the layout)."""
    rows = {}
    for p in panels:
        rows.setdefault(round(p.spec["rect"][1], 3), []).append(p)
    return list(rows.values())


# ── the composer ────────────────────────────────────────────────────────────

class Composer:
    """Builds the figure once; draw(tau, seconds) returns one RGB frame."""

    def __init__(self, board_dict: dict, size, sources: dict, tau_range: tuple, theme=None,
                 theme_name=None):
        # `theme` is a resolved theme (themes.resolve); without one the composer draws `light`.
        # `theme_name` is set when several themes are drawn; the warnings then name the theme.
        self.theme_name = theme_name
        # matplotlib warns once per missing glyph while it lays out or draws a text; the
        # warnings of the build (which measures every text, captions included) are kept
        # and become the check glyph_missing
        self.theme = theme
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            self._build(board_dict, size, sources, tau_range)
        self.missing_glyphs = missing_glyphs(caught)
        for w in caught:
            if not GLYPH_RE.search(str(w.message)):
                warnings.warn_explicit(w.message, w.category, w.filename, w.lineno)

    def _build(self, board_dict: dict, size, sources: dict, tau_range: tuple) -> None:
        self.theme = themes.default() if self.theme is None else self.theme
        self.colors = self.theme["colors"]
        self.sizes = themes.text_sizes(self.theme["text_scale"])
        self.lw = themes.line_widths(self.theme["line_scale"])
        self.mfac = themes.margin_factor(self.theme["text_scale"])
        setup_matplotlib(self.theme)
        self.char_factor = self._char_factor()
        self.board = board_dict
        self.size = (int(size[0]), int(size[1]))
        self.sources = sources
        self.tau_from, self.tau_to = tau_range
        self.lang = board.lang(board_dict)
        self.end_note = board.end_note(board_dict)
        films = {spec: src.film for spec, src in sources.items()}
        self.readout_plan = board.readout_plan(board_dict, films, self.tau_from, self.tau_to)
        self.tau_spec = self.readout_plan["spec"]
        w, h = self.size
        self.dpi, fw_in, fh_in = board.fig_geometry(self.size)
        self.fig_in = (fw_in, fh_in)
        self.stacked = board.is_stacked(self.size)
        self.fig = Figure(figsize=self.fig_in, dpi=self.dpi, facecolor=self.colors["background"])
        self.canvas = FigureCanvasAgg(self.fig)
        self.renderer = self.canvas.get_renderer()
        self.panels = [PANEL_TYPES[p["kind"]](self, p) for p in board_dict["panels"]]
        self._by_id = {p.spec["id"]: p for p in self.panels}
        for panel in self.panels:
            panel.header(self.fig)
        # one label band per row, so plot areas in a row have the same height whether or
        # not a panel's end note needs a line of its own
        for row in same_rows(self.panels):
            band = max(p.extra_top for p in row)
            for p in row:
                if p.extra_top != band:
                    p.extra_top = band
        for panel in self.panels:
            panel.build(self.fig)
        self._header()
        self.canvas.draw()
        for panel in self.panels:
            if isinstance(panel, FieldPanel):
                panel.place_colorbar()

    def panel(self, pid: str):
        return self._by_id[pid]

    def _char_factor(self) -> float:
        """How much wider the theme's font draws a sentence than DejaVu Sans (1.0 without a
        font file): the text panel breaks its lines with 0.56 x size x this per character."""
        if not self.theme.get("font"):
            return 1.0
        from matplotlib.font_manager import FontProperties
        from matplotlib.textpath import TextPath

        def width(family):
            return TextPath((0, 0), WIDTH_SAMPLE, size=100, prop=FontProperties(family=family)).get_extents().width
        try:
            return max(width([FONT_FAMILY, FONT]) / width(FONT), 0.5)
        except (RuntimeError, ValueError, OSError):
            return 1.0

    def series_color(self, value) -> str:
        """The colour of a curve key `color`: a position 1, 2, ... in the theme's list (past
        its end it starts again) or a fixed colour."""
        if isinstance(value, int) and not isinstance(value, bool):
            sc = self.theme["series_colors"]
            return sc[(value - 1) % len(sc)]
        return value

    def curve_colors(self, series: list) -> list:
        """The colour of each curve of one panel (see themes.color_positions)."""
        sc = self.theme["series_colors"]
        got = themes.color_positions(len(sc), [s.get("color") for s in series])
        return [self.series_color(g) for g in got]

    def format_tau(self, tau: float) -> str:
        return board.format_number(board.readout_value(self.readout_plan, tau), self.tau_spec, self.lang)

    def _header(self) -> None:
        fig = self.fig
        fw, fh = self.fig_in
        self.q_label = (self.readout_plan["label"], self.readout_plan["unit"])
        # wide: the readout at the top right, the title beside it. Stacked (square, portrait): the
        # title over the full width and the readout in a line of its own below it, on the left
        self.readout_top = HEADER_TITLE_TOP_IN
        if self.stacked and self.board.get("title"):
            self.readout_top += self.sizes["title"] * 1.2 / 72 + HEADER_LINE_GAP_IN
        elif self.stacked:
            self.readout_top = 0.2
        if self.stacked:
            self.readout = fig.text(0.18 / fw, 1 - self.readout_top / fh, "", ha="left", va="top",
                                    fontsize=self.sizes["readout"], color=self.colors["text"],
                                    family="DejaVu Sans Mono", parse_math=False)
        else:
            self.readout = fig.text(1 - 0.18 / fw, 1 - 0.2 / fh, "", ha="right", va="top",
                                    fontsize=self.sizes["readout"], color=self.colors["text"],
                                    family="DejaVu Sans Mono", parse_math=False)
        self.title_cut = None
        self.logo_r = self.logo_b = 0.0         # in, taken from the right end of the title or footer
        self.logo_box = None
        self.logo_pixels = None
        if self.theme.get("logo"):
            self._logo(fig)
        if self.logo_r and not self.stacked:
            self.readout.set_x(1 - (LOGO_SIDE + self.logo_r) / fw)
        if self.board.get("title"):
            self._title(fig, fw)
        self.caption = fig.text(0.5, 0.5 / fh, "", ha="center", va="bottom", fontsize=self.sizes["caption"],
                                color=self.colors["caption_text"], multialignment="center", linespacing=1.15,
                                bbox={"boxstyle": "round,pad=0.35", "fc": self.colors["caption_fill"],
                                      "ec": self.colors["caption_edge"]},
                                parse_math=False)
        self._fit_captions()
        self.caption.set_visible(False)
        self.footer = None
        self.footer_cut = None
        if self.board.get("footer"):
            self.footer = fig.text(0.18 / fw, 0.12 / fh, self.board["footer"], ha="left", va="bottom",
                                   fontsize=self.sizes["footer"], color=self.colors["muted"], parse_math=False)
            self._fit_footer()

    def _logo(self, fig) -> None:
        """Draw the theme's logo in its place (figimage, behind the panels) and make room: top
        right moves the readout left and shortens the title, bottom right shortens the footer
        and the captions. The logo is resized once, to whole pixels."""
        from PIL import Image
        from matplotlib.patches import Rectangle
        cfg = self.theme["logo"]
        w, h = self.size
        with Image.open(cfg["file"]) as im:
            im = im.convert("RGBA")
        top = cfg["place"] == "top right"
        short = min(w, h)
        scale = min(short * (LOGO_TOP_HEIGHT if top else LOGO_BOTTOM_HEIGHT) / im.height,
                    LOGO_MAX_WIDTH * w / im.width)
        size = (max(1, round(im.width * scale)), max(1, round(im.height * scale)))
        im = im.convert("RGBa").resize(size, Image.LANCZOS).convert("RGBA")
        arr = np.asarray(im)
        x = w - round(LOGO_SIDE * self.dpi) - size[0]
        if top and self.stacked:                  # level with the title line of the two-line header
            y = round(h - (HEADER_TITLE_TOP_IN + self.sizes["title"] * 0.6 / 72) * self.dpi - size[1] / 2)
        elif top:
            y = round(h - 0.085 * h / 2 - size[1] / 2)        # centred in the band above the panels
        else:
            y = round(0.02 * short)
        if cfg.get("plate"):
            pad = LOGO_PLATE_PAD * self.dpi
            fig.add_artist(Rectangle(((x - pad) / w, (y - pad) / h), (size[0] + 2 * pad) / w,
                                     (size[1] + 2 * pad) / h, transform=fig.transFigure,
                                     facecolor=cfg["plate"], edgecolor="none", zorder=-2))
        fig.figimage(arr, x, y, zorder=-1)
        room = size[0] / self.dpi + LOGO_GAP
        if top:
            self.logo_r = room
        else:
            self.logo_b = room
        self.logo_box = (x, y, size[0], size[1])
        self.logo_pixels = arr

    def _text_width(self, text, s: str, size: float) -> float:
        text.set_text(s)
        text.set_fontsize(size)
        return text.get_window_extent(self.renderer).width

    def _fit_captions(self) -> None:
        """Measure every caption once: one line at 22 pt; else two lines (the word break
        that gives the narrowest block); else two lines shrinking to CAPTION_MIN pt; else
        cut with "…" at CAPTION_MIN pt. self.caption_fit[i] = (text, size);
        self.caption_cuts[i] = the text shown when it was cut."""
        fw = self.fig_in[0]
        self.caption_fit, self.caption_cuts = [], {}
        cap = self.caption
        for i, c in enumerate(self.board.get("captions") or []):
            given = [" ".join(ln.split()) for ln in c["text"].split("\n")]
            full = " ".join(" ".join(given).split())
            fit = None
            for size in range(self.sizes["caption"], CAPTION_MIN - 1, -1):
                max_px = self._caption_max_px(fw, size)
                if len(given) > 1:            # line breaks written in the storyboard are kept
                    if max(self._text_width(cap, ln, size) for ln in given) <= max_px:
                        fit = ("\n".join(given), size)
                        break
                    continue
                if size == self.sizes["caption"] and self._text_width(cap, full, size) <= max_px:
                    fit = (full, size)
                    break
                lines = self._two_lines(cap, full, size)
                if lines and max(self._text_width(cap, ln, size) for ln in lines) <= max_px:
                    fit = ("\n".join(lines), size)
                    break
            if fit is None:
                max_px = self._caption_max_px(fw, CAPTION_MIN)
                if len(given) > 1:
                    cut = []
                    for ln in given:
                        self._text_width(cap, ln, CAPTION_MIN)
                        fit_text(cap, max_px, self.renderer)
                        cut.append(cap.get_text())
                    fit = ("\n".join(cut), CAPTION_MIN)
                else:
                    fit = (self._cut_two_lines(cap, full, CAPTION_MIN, max_px), CAPTION_MIN)
                self.caption_cuts[i] = fit[0]
            self.caption_fit.append(fit)
        cap.set_text("")
        cap.set_fontsize(self.sizes["caption"])

    def _caption_max_px(self, fw: float, size: float) -> float:
        """Width a caption line may take: the frame less 0.18 in on each side and the
        padding of its box (0.35 of the font size on each side)."""
        return (fw * self.dpi - 2 * 0.18 * self.dpi - 2 * 0.35 * size * self.dpi / 72 - 4
                - 2 * self.logo_b * self.dpi)

    def _prefix_widths(self, text, words: list, size: float) -> list:
        """Estimated width of the first k words (k = 0..n) at `size`: each word and the
        space measured once at the caption size, scaled linearly with the font size."""
        key = (tuple(words), self.dpi)
        if getattr(self, "_pw_key", None) != key:
            ref = self.sizes["caption"]
            space = self._text_width(text, "x x", ref) - self._text_width(text, "xx", ref)
            ws = [self._text_width(text, w, ref) for w in words]
            pre = [0.0]
            for i, w in enumerate(ws):
                pre.append(pre[-1] + w + (space if i else 0.0))
            self._pw_key, self._pw, self._pw_space = key, pre, space
        f = size / self.sizes["caption"]
        return [p * f for p in self._pw], self._pw_space * f

    def _two_lines(self, text, full: str, size: float):
        """The two-line split of `full` at a space with the narrowest wider line (from the
        estimated word widths), or None."""
        words = full.split(" ")
        if len(words) < 2:
            return None
        pre, space = self._prefix_widths(text, words, size)
        total = pre[-1]
        k = min(range(1, len(words)), key=lambda j: max(pre[j], total - pre[j] - space))
        return [" ".join(words[:k]), " ".join(words[k:])]

    def _cut_two_lines(self, text, full: str, size: float, max_px: float) -> str:
        """As many words as fit on line 1, the rest on line 2 cut with "…"."""
        words = full.split(" ")
        pre, _ = self._prefix_widths(text, words, size)
        k = max(1, max((j for j in range(1, len(words) + 1) if pre[j] <= max_px), default=1))
        while k > 1 and self._text_width(text, " ".join(words[:k]), size) > max_px:
            k -= 1
        first, rest = " ".join(words[:k]), " ".join(words[k:])
        text.set_fontsize(size)
        out = []
        for line in (first, rest):
            if not line:
                continue
            text.set_text(line)
            fit_text(text, max_px, self.renderer)
            out.append(text.get_text())
        if not out[-1].endswith("…"):
            out[-1] = out[-1].rstrip() + "…"
        return "\n".join(out)

    def _fit_footer(self) -> None:
        """The footer shrinks from 15 pt to FOOTER_MIN pt to fit the frame width, then is
        cut with "…" (self.footer_cut)."""
        fw = self.fig_in[0]
        full = self.board["footer"]
        max_px = fw * self.dpi - 2 * 0.18 * self.dpi - self.logo_b * self.dpi
        size = self.sizes["footer"]
        while size > FOOTER_MIN and self._text_width(self.footer, full, size) > max_px:
            size -= 1
        self._text_width(self.footer, full, size)
        fit_text(self.footer, max_px, self.renderer)
        if self.footer.get_text() != full:
            self.footer_cut = self.footer.get_text()

    def _title(self, fig, fw: float) -> None:
        """Draw the title left of the widest readout: shrink it to TITLE_MIN pt, then cut it."""
        texts = [self.readout_text(self.tau_from + (self.tau_to - self.tau_from) * k / 64) for k in range(65)]
        self.readout.set_text(max(texts, key=len))         # monospace: the longest is the widest
        read_px = self.readout.get_window_extent(self.renderer).width
        self.readout.set_text("")
        if self.stacked:
            max_px = fw * self.dpi - 0.18 * 2 * self.dpi - self.logo_r * self.dpi
        else:
            max_px = fw * self.dpi - read_px - 0.18 * 2 * self.dpi - 0.4 * self.dpi \
                - self.logo_r * self.dpi
        full = self.board["title"]
        title = fig.text(0.18 / fw, 1 - 0.16 / self.fig_in[1], full, ha="left", va="top",
                         fontsize=self.sizes["title"], fontweight="bold", color=self.colors["text"],
                         parse_math=False)
        size = self.sizes["title"]
        while size > TITLE_MIN and title.get_window_extent(self.renderer).width > max_px:
            size -= 1
            title.set_fontsize(size)
        fit_text(title, max_px, self.renderer)
        if title.get_text() != full:
            self.title_cut = title.get_text()
        self.title = title

    def readout_text(self, tau: float) -> str:
        label, unit = self.q_label
        return f"{label} = {self.format_tau(tau)}" + (f" {unit}" if unit else "")

    def draw(self, tau: float) -> np.ndarray:
        for panel in self.panels:
            panel.update(tau)
        self.readout.set_text(self.readout_text(tau))
        text, size = "", self.sizes["caption"]
        for cap, (fitted, fsize) in zip(self.board.get("captions") or [], self.caption_fit):
            if cap["from"] <= tau < cap["to"] or (tau == cap["to"] == self.tau_to):
                text, size = fitted, fsize
        self.caption.set_text(text)
        self.caption.set_fontsize(size)
        self.caption.set_visible(bool(text))
        self.canvas.draw()
        buf = np.asarray(self.canvas.buffer_rgba())
        rgb = buf[..., :3]
        w, h = self.size
        if rgb.shape[0] != h or rgb.shape[1] != w:
            out = np.full((h, w, 3), [int(v * 255 + 0.5) for v in themes.rgb(self.colors["background"])],
                          np.uint8)
            hh, ww = min(h, rgb.shape[0]), min(w, rgb.shape[1])
            out[:hh, :ww] = rgb[:hh, :ww]
            rgb = out
        return np.ascontiguousarray(rgb)

    def close(self) -> None:
        self.fig.clear()


# ── layout warnings ─────────────────────────────────────────────────────────

def caption_overlaps(comp: Composer) -> list:
    """[(caption index, panel id, label text)]: each axis or colour bar label that the box of a
    caption covers, the caption drawn at its fitted size. Only the labels are judged; a caption may
    lie over a picture."""
    cap, out = comp.caption, []
    state = (cap.get_text(), cap.get_fontsize(), cap.get_visible())
    labels = []
    for p in comp.panels:
        for ax in p.drawn_axes():
            ax.get_tightbbox(comp.renderer)             # puts the labels in their places
            for axis in (ax.xaxis, ax.yaxis):
                if axis.label.get_text() and axis.label.get_visible():
                    labels.append((p.spec["id"], axis.label.get_text(), axis.label.get_window_extent(comp.renderer)))
    for i, (text, size) in enumerate(getattr(comp, "caption_fit", [])):
        cap.set_text(text)
        cap.set_fontsize(size)
        cap.set_visible(True)
        cap.update_bbox_position_size(comp.renderer)      # the box is placed when the text is drawn
        box = cap.get_bbox_patch().get_window_extent(comp.renderer)
        for pid, label, lb in labels:
            inter = Bbox.intersection(box, lb)
            if inter is not None and inter.width > 1 and inter.height > 1:
                out.append((i, pid, label))
    cap.set_text(state[0])
    cap.set_fontsize(state[1])
    cap.set_visible(state[2])
    return out


def _wide_rects(comp: Composer):
    """The panel rects `new` would give these panels on a wide film (the order of the storyboard),
    or None when they cannot be made. Panels that are not curves come first, then the curves, as in
    the storyboard copy."""
    panels = comp.board["panels"]
    entries, order = [], []
    try:
        for curve in (False, True):
            for i, p in enumerate(panels):
                if (p.get("kind") == "curve") != curve:
                    continue
                order.append(i)
                if not curve:
                    film = comp.sources[p["source"]].film if p.get("kind") in ("field", "frames") else None
                    entries.append((p.get("kind"), bool(p.get("label")), film))
        rects = board.panel_rects(board.SIZE_NAMES["wide"], entries, len(order) - len(entries), comp.mfac)
    except (board.BoardError, KeyError):
        return None
    out = [None] * len(panels)
    for i, rect in zip(order, rects):
        out[i] = rect
    return out


def shape_warning(comp: Composer):
    """layout_shape: a square or portrait film whose panels still sit where `new` puts them in a
    wide film: in the band of fit_layout (top 0.085, bottom 0.92), or at the rects that `new`
    gives the same panels on a wide film (smaller images are centred in that band). Only `size`
    was changed; the panels are not made for it."""
    if not comp.stacked or not comp.panels:
        return None
    tops = [p.spec["rect"][1] for p in comp.panels]
    bottoms = [p.spec["rect"][1] + p.spec["rect"][3] for p in comp.panels]
    in_band = abs(min(tops) - board.WIDE_TOP) <= 0.0005 and abs(max(bottoms) - board.WIDE_BOTTOM) <= 0.0005
    if not in_band:
        wide = _wide_rects(comp)
        if wide is None or not all(
                all(abs(a - b) <= 0.001 for a, b in zip(p.spec["rect"], rect))
                for p, rect in zip(comp.panels, wide)):
            return None
    w, h = comp.board["size"]
    return {"name": "layout_shape", "value": 1, "warn_hi": 0,
            "text": f"size is {w} x {h}, but the panels sit where a wide film has them, so the header and "
                    f"the bottom have no room; copy the storyboard onto this size: "
                    f"`new STORYBOARD.json --size {w}x{h} -o NEW.json`"}


def layout_warnings(comp: Composer) -> list:
    """Warnings about the drawn layout: [{name, value, warn_lo, warn_hi, text}].

    - fill_<id>: the panel's drawing (axes with ticks and labels, colour bar) covers less
      than board.MIN_FILL of its rect.
    - text_outside_<id>: the drawn text of a text panel leaves the panel's rect.
    - scale_<a>_<b>: two field panels with the same unit_xy whose pixels per unit differ by
      more than board.SCALE_TOLERANCE, e.g. boxes of different size drawn at one size."""
    out = []
    if getattr(comp, "title_cut", None):
        out.append({"name": "title_cut", "value": len(comp.title_cut), "warn_lo": len(comp.board["title"]),
                    "text": (f"the title does not fit into the width of the film even at {TITLE_MIN} pt"
                             if comp.stacked else
                             f"the title does not fit beside the readout even at {TITLE_MIN} pt")
                            + f" and is cut to '{comp.title_cut}'; shorten it"})
    for i, shown in sorted(getattr(comp, "caption_cuts", {}).items()):
        full = comp.board["captions"][i]["text"]
        kept = len(shown.replace("\n", " ").replace("…", ""))      # characters still shown
        out.append({"name": f"caption_cut_{i}", "value": kept, "warn_lo": len(" ".join(full.split())),
                    "text": f"captions[{i}] does not fit on two lines even at {CAPTION_MIN} pt and is cut to "
                            f"'{shown.replace(chr(10), ' / ')}'; shorten it"})
    for i, pid, label in caption_overlaps(comp):
        out.append({"name": f"caption_covers_{i}_{pid}", "value": 1, "warn_hi": 0,
                    "text": f"captions[{i}] covers the axis label '{label}' of panel {pid}; "
                            f"move the panels up (the rect's y), or shorten the caption"})
    if getattr(comp, "footer_cut", None):
        out.append({"name": "footer_cut", "value": len(comp.footer_cut.replace("…", "")),
                    "warn_lo": len(comp.board["footer"]),
                    "text": f"the footer does not fit the frame width even at {FOOTER_MIN} pt and is cut to "
                            f"'{comp.footer_cut}'; shorten it"})
    glyphs = getattr(comp, "missing_glyphs", [])
    if glyphs:
        out.append({"name": "glyph_missing", "value": len(glyphs), "warn_hi": 0,
                    "text": f"the font {FONT} has no glyph for {', '.join(char_name(c) for c in glyphs)}; "
                            f"it is drawn as an empty box; use another character"})
    for p in comp.panels:
        for i in getattr(p, "hidden_guides", []):
            out.append({"name": f"guide_hidden_{p.spec['id']}_{i}", "value": 0, "warn_lo": 1,
                        "text": f"panel {p.spec['id']}: guides[{i}] lies outside the axis limits and is not "
                                f"drawn; set its `at` or `x_range`"})
    for p in comp.panels:
        if getattr(p, "legend", None) is not None:
            hidden = p.legend_hides()
            if hidden:
                out.append({"name": f"legend_covers_{p.spec['id']}", "value": len(hidden), "warn_hi": 0,
                            "text": f"panel {p.spec['id']}: the legend covers {', '.join(hidden)}; "
                                    f"give legend_loc another place (\"outside\" puts it beside the axes)"})
    for p in comp.panels:
        if isinstance(p, TextPanel):
            over = p.overflow()
            if over:
                side, inches = max(over.items(), key=lambda kv: kv[1])
                where = {"bottom": "below", "top": "above", "left": "left of", "right": "right of"}[side]
                out.append({"name": f"text_outside_{p.spec['id']}", "value": inches, "warn_hi": 0,
                            "text": f"panel {p.spec['id']}: the text runs {inches:.2f} in {where} its rect and "
                                    f"may cover what lies there or be cut at the film edge; use a shorter note, a smaller text "
                                    f"(`text_scale` of the theme) or a larger rect"})
    out += theme_warnings(comp)
    shape = shape_warning(comp)
    if shape:
        out.append(shape)
    w_px, h_px = comp.size
    for p in comp.panels:
        if isinstance(p, TextPanel):
            continue
        bb = p.drawing_bbox()
        if bb is None:
            continue
        x0, y0, w, h = p.box
        rect = Bbox.from_bounds(x0 * w_px, y0 * h_px, w * w_px, h * h_px)
        inter = Bbox.intersection(bb, rect)
        frac = 0.0 if inter is None else (inter.width * inter.height) / (rect.width * rect.height)
        if frac < board.MIN_FILL:
            out.append({"name": f"fill_{p.spec['id']}", "value": round(frac, 3), "warn_lo": board.MIN_FILL,
                        "text": f"panel {p.spec['id']}: the drawing fills {frac:.0%} of its rect (less than "
                                f"{board.MIN_FILL:.0%}); fit the rect to the image (`new` does) or enlarge "
                                f"the image"})
    fields = [p for p in comp.panels if isinstance(p, FieldPanel) and p.has_axes]
    for i in range(len(fields)):
        for j in range(i + 1, len(fields)):
            a, b = fields[i], fields[j]
            ua, ub = a.src.film.meta.get("unit_xy"), b.src.film.meta.get("unit_xy")
            if ua != ub:
                continue
            sa, sb = _px_per_unit(a), _px_per_unit(b)
            if not sa or not sb:
                continue
            ratio = sb / sa
            if abs(ratio - 1) > board.SCALE_TOLERANCE:
                ea, eb = a.src.film.meta["extent"], b.src.film.meta["extent"]
                out.append({"name": f"scale_{a.spec['id']}_{b.spec['id']}", "value": round(ratio, 3),
                            "warn_lo": 1 - board.SCALE_TOLERANCE, "warn_hi": 1 + board.SCALE_TOLERANCE,
                            "text": f"panels {a.spec['id']} and {b.spec['id']} draw fields of "
                                    f"{_size(ea)} and {_size(eb)} {ua or ''} at {sa:.3g} and {sb:.3g} px "
                                    f"per unit; a viewer compares them as if on one scale. Use the same "
                                    f"box size, or rects in proportion to the boxes".replace("  ", " ")})
    name = getattr(comp, "theme_name", None)
    if name:                                    # several themes in one preview: say which one
        for w in out:
            w["text"] = f"theme {name}: {w['text']}"
    return out


def edge_luminance(rgb):
    """Luminance of the outermost rows and columns of a picture when they are one colour (at
    least 80 % of those pixels lie within 8 levels of their median), else None."""
    a = np.asarray(rgb)[..., :3].astype(float)
    if a.ndim != 3 or a.shape[0] < 2 or a.shape[1] < 2:
        return None
    edge = np.concatenate([a[0], a[-1], a[1:-1, 0], a[1:-1, -1]])
    med = np.median(edge, axis=0)
    near = np.all(np.abs(edge - med) <= 8, axis=1).mean()
    if near < 0.8:
        return None
    return themes.luminance("#%02x%02x%02x" % tuple(int(round(v)) for v in med))


def edge_is_white(rgb) -> bool:
    """True when the outermost rows and columns of a picture are one bright colour: the median's
    luminance is above 0.5. A picture with a dark or mixed edge is not white."""
    lum = edge_luminance(rgb)
    return bool(lum is not None and lum > WHITE_FRAME_LUMINANCE)


def pictures_are_dark(src) -> bool:
    """True when the pictures of a frames source have a dark background: meta.json `background`
    (a #rrggbb colour) when the kit wrote one, else the edge of the first picture."""
    given = src.film.meta.get("background")
    if isinstance(given, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", given):
        return themes.luminance(given.lower()) <= DARK_FRAME_LUMINANCE
    lum = edge_luminance(src.png(0))
    return bool(lum is not None and lum <= DARK_FRAME_LUMINANCE)


def logo_contrast(comp):
    """(value, text) of the logo check, or None without a logo. The median colour of the pixels
    with alpha above 0.5 against the plate colour or the background; 0 when none is visible."""
    arr = comp.logo_pixels
    if arr is None:
        return None
    cfg = comp.theme["logo"]
    seen = arr[arr[..., 3] > 127][:, :3]
    if not len(seen):
        return 0.0, "the logo has no visible pixels"
    med = "#%02x%02x%02x" % tuple(int(v) for v in np.median(seen, axis=0))
    behind, what = ((cfg["plate"], "plate") if cfg.get("plate") else (comp.colors["background"], "background"))
    ratio = themes.below(themes.contrast(med, behind))
    return ratio, (f"the logo (median colour {med}) has a contrast of {ratio:.2f} against the {what} {behind}, "
                   f"below {MIN_CONTRAST_LOGO:g}; it is hard to see. Give the logo a `plate` colour or use "
                   f"another theme")


def theme_warnings(comp) -> list:
    """The warnings about the look: theme colours that miss the text and line contrast, curve
    colours that are weak against the plot, a logo that melts into its ground, white pictures
    in a dark film and dark pictures in a light film. Always computed, whatever the theme."""
    out = []
    for w in themes.contrast_warnings(comp.theme):
        out.append(w)
    plot = comp.colors["plot"]
    for p in comp.panels:
        for n, item in enumerate(getattr(p, "drawn_colors", [])):
            ratio = themes.contrast(item["color"], plot)
            if ratio < MIN_CONTRAST_LINE:
                hint = ("use a position such as 1, it follows the theme" if item["fixed"]
                        else "choose another colour or theme")
                out.append({"name": f"theme_series_contrast_{p.spec['id']}_{n}", "value": themes.below(ratio),
                            "warn_lo": MIN_CONTRAST_LINE,
                            "text": f"panel {p.spec['id']}: series {n} ({item['label']}) is drawn in "
                                    f"{item['color']}, which has a contrast of {themes.below(ratio):.2f} "
                                    f"against the plot colour {plot}, below {MIN_CONTRAST_LINE:g}; {hint}"})
    ref = comp.colors["reference"]
    ratio = themes.contrast(ref, plot)
    if ratio < MIN_CONTRAST_LINE:
        for p in comp.panels:
            if getattr(p, "ref_line", None) is not None:
                out.append({"name": f"theme_reference_contrast_{p.spec['id']}", "value": themes.below(ratio),
                            "warn_lo": MIN_CONTRAST_LINE,
                            "text": f"panel {p.spec['id']}: the reference line is drawn in {ref}, which has a "
                                    f"contrast of {themes.below(ratio):.2f} against the plot colour {plot}, below "
                                    f"{MIN_CONTRAST_LINE:g}; choose another `reference` colour or theme"})
    got = logo_contrast(comp)
    if got is not None and (got[0] < MIN_CONTRAST_LOGO):
        out.append({"name": "logo_contrast", "value": got[0], "warn_lo": MIN_CONTRAST_LOGO, "text": got[1]})
    if themes.luminance(comp.colors["background"]) <= themes.DARK_PLOT_LUMINANCE:
        for p in comp.panels:
            if isinstance(p, FramesPanel) and edge_is_white(p.src.png(0)):
                out.append({"name": f"frames_white_{p.spec['id']}", "value": 1, "warn_hi": 0,
                            "text": f"panel {p.spec['id']}: its pictures are white and the film is dark. "
                                    f"That works; for a white film add --theme light"})
    else:
        for p in comp.panels:
            if isinstance(p, FramesPanel) and pictures_are_dark(p.src):
                out.append({"name": f"frames_dark_{p.spec['id']}", "value": 1, "warn_hi": 0,
                            "text": f"panel {p.spec['id']}: its pictures are dark and the film is light, so "
                                    f"they show as a dark box. That works; for a dark film add --theme dark, "
                                    f"for white pictures draw them again with --background white in the kit "
                                    f"that made them"})
    return out


def _size(ext) -> str:
    return f"{abs(ext[1] - ext[0]):g} x {abs(ext[3] - ext[2]):g}"


def _px_per_unit(p) -> float:
    ext = p.src.film.meta["extent"]
    width = abs(ext[1] - ext[0])
    if not width:
        return 0.0
    return p.ax.get_window_extent(p.comp.renderer).width / width


# ── contact sheet ───────────────────────────────────────────────────────────

def sheet_layout(n: int, tile_w: int, tile_h: int, strip: int = 30, gap: int = 8) -> dict:
    """Grid and pixel size of a contact sheet with n tiles."""
    cols = 4 if n >= 7 else max(1, math.ceil(math.sqrt(n)))
    rows = math.ceil(n / cols)
    return {"cols": cols, "rows": rows, "tile": [tile_w, tile_h], "strip": strip, "gap": gap,
            "width": cols * tile_w + (cols + 1) * gap,
            "height": rows * (tile_h + strip) + (rows + 1) * gap}


def contact_sheet(tiles: list, labels: list, tile_w: int, tile_h: int):
    """A PIL image with the tiles in a grid, each with its label strip above it."""
    from PIL import Image, ImageDraw, ImageFont
    from matplotlib import font_manager
    lay = sheet_layout(len(tiles), tile_w, tile_h)
    sheet = Image.new("RGB", (lay["width"], lay["height"]), (233, 236, 240))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype(font_manager.findfont(FONT), 18)
    except OSError:
        font = ImageFont.load_default()
    for i, (tile, label) in enumerate(zip(tiles, labels)):
        r, c = divmod(i, lay["cols"])
        x = lay["gap"] + c * (tile_w + lay["gap"])
        y = lay["gap"] + r * (tile_h + lay["strip"] + lay["gap"])
        draw.text((x + 4, y + 5), label, fill=(20, 24, 30), font=font)
        img = Image.fromarray(tile)
        if img.size != (tile_w, tile_h):
            img = img.resize((tile_w, tile_h), Image.LANCZOS)
        sheet.paste(img, (x, y + lay["strip"]))
    return sheet, lay
