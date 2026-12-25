"""Teaching polish round: one or more tests per item S1 to S15 of
specs/brief-teaching-polish.md. Sources are written here from the film contract in
common.md, including its later additions (curve_default, field_values, note,
empty cells), not with meso-kit or lammps-kit."""
import csv
import importlib.util
import json
import math
import sys
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "simfilm_sources_polish", Path(__file__).resolve().parent / "simfilm_sources.py")
src = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = src
_spec.loader.exec_module(src)
main = src.load_main()
board = src.load_board()


def _film_module():
    pytest.importorskip("numpy")
    pytest.importorskip("matplotlib")
    pytest.importorskip("PIL")
    sys.path.insert(0, str(src.KIT_DIR))
    try:
        sys.modules.setdefault("board", board)
        spec = importlib.util.spec_from_file_location("simfilm_film_polish", src.KIT_DIR / "film.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(src.KIT_DIR))
    return mod


def _csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def _meta(folder, **meta):
    base = {"version": 1, "kit": "test", "run": folder.parent.name, "title": folder.parent.name,
            "unit_t": "", "sync_default": "t"}
    base.update(meta)
    (folder / "meta.json").write_text(json.dumps(base, ensure_ascii=False), encoding="utf-8")


def coarsening_film(root, name="pf", n=16, extent=None, curve_default="L_film", curves=True):
    """Like meso-kit phasefield: frames.csv has t and log10_t (snapshots at t = 1, 10, 100,
    1000), curves.csv has t, L_film, energy but no log10_t."""
    import numpy as np
    folder = Path(root) / name / "film"
    folder.mkdir(parents=True)
    times = [1.0, 10.0, 100.0, 1000.0]
    np.save(folder / "field.npy", np.stack([np.full((n, n), k, np.float32) for k in range(4)]))
    _csv(folder / "frames.csv", ["frame", "t", "log10_t"],
         [[i, t, math.log10(t)] for i, t in enumerate(times)])
    if curves:
        ts = [0.0, 1.0, 5.5, 10.0, 55.0, 100.0, 550.0, 1000.0, 2000.0]
        _csv(folder / "curves.csv", ["t", "energy", "L_film"], [[t, 1 / (1 + t), 2 + t ** 0.5] for t in ts])
    ext = extent or [0, n, 0, n]
    _meta(folder, kind="field", sync_default="log10_t", cmap="RdBu_r", vmin=-1, vmax=4,
          extent=ext, unit_xy="Gitterabstand", x_label="x", y_label="y",
          columns={"log10_t": {"label": "log10 t", "unit": ""}},
          **({"curve_default": curve_default} if curve_default else {}))
    return folder


def spin_film(root, name="ising", times=(0, 10, 20), unit="Sweeps", n=8):
    """Like meso-kit ising: a ±1 field with field_values, dense curves.csv of absM = t / 100."""
    import numpy as np
    folder = Path(root) / name / "film"
    folder.mkdir(parents=True)
    spins = np.where(np.indices((n, n)).sum(axis=0) % 2 == 0, 1, -1).astype(np.float32)
    np.save(folder / "field.npy", np.stack([spins * (1 if k % 2 == 0 else -1) for k in range(len(times))]))
    _csv(folder / "frames.csv", ["frame", "t", "absM"], [[i, t, t / 100] for i, t in enumerate(times)])
    _csv(folder / "curves.csv", ["t", "absM"], [[t, t / 100] for t in range(int(times[-1]) + 1)])
    _meta(folder, kind="field", unit_t=unit, cmap="gray", vmin=-1, vmax=1, field_values=[-1, 1],
          extent=[0, n, 0, n], unit_xy="Gitterplatz", curve_default="absM",
          columns={"absM": {"label": "|M|", "unit": ""}})
    return folder


def profile_film(root, name="prof", k=3, nx=101):
    import numpy as np
    folder = Path(root) / name / "film"
    folder.mkdir(parents=True)
    x = np.linspace(0, 1000, nx)
    np.save(folder / "profile.npy", np.stack([np.where(x < 500, 1.0, 0.0)] * k).astype(np.float32))
    np.save(folder / "x.npy", x)
    _csv(folder / "frames.csv", ["frame", "t", "step"], [[i, 0.5 * i, i] for i in range(k)])
    _csv(folder / "curves.csv", ["t", "step", "max_abs_c", "mass"],
         [[0.5 * i, i, 1.0 + i, 0.5] for i in range(k)])
    _meta(folder, kind="profile", unit_t="s", x_label="x in µm", field_label="c",
          columns={"step": {"label": "Zeitschritt", "unit": ""}})
    return folder


def compose(film, panels, sources, tau_range, size=(1920, 1080), **top):
    b = board.validate(src.board_for(panels, size=list(size), **top))
    return film.Composer(b, size, film.load_sources(sources), tau_range)


# ── S1 profile.xlim ─────────────────────────────────────────────────────────

def test_s1_profile_xlim(tmp_path):
    film = _film_module()
    p = profile_film(tmp_path)
    comp = compose(film, [{"id": "p", "kind": "profile", "source": "p", "rect": [0, 0.1, 1, 0.8],
                           "profile": {"xlim": [400, 600]}}], {"p": p}, (0.0, 1.0))
    assert comp.panels[0].ax.get_xlim() == (400.0, 600.0)
    comp = compose(film, [{"id": "p", "kind": "profile", "source": "p", "rect": [0, 0.1, 1, 0.8]}],
                   {"p": p}, (0.0, 1.0))
    assert comp.panels[0].ax.get_xlim() == (0.0, 1000.0)          # whole bar without xlim
    bad = src.board_for([{"id": "p", "kind": "profile", "source": "p", "rect": [0, 0.1, 1, 0.8],
                          "profile": {"xlim": [600, 400]}}])
    with pytest.raises(board.BoardError, match=r"^panels\[0\].profile.xlim:"):
        board.validate(bad)


# ── S2 curve.label ──────────────────────────────────────────────────────────

def test_s2_curve_label_names_the_first_series(tmp_path):
    film = _film_module()
    a = coarsening_film(tmp_path, "ch")
    b = coarsening_film(tmp_path, "ac")
    comp = compose(film, [{"id": "c", "kind": "curve", "source": "a", "rect": [0, 0.1, 1, 0.8],
                           "label": "Längenskala L(t)",
                           "curve": {"x": "t", "y": "L_film", "label": "Cahn-Hilliard",
                                     "series": [{"source": "b", "y": "L_film", "label": "Allen-Cahn"}]}}],
                   {"a": a, "b": b}, (0.0, 1000.0))
    panel = comp.panels[0]
    assert panel.label_text.get_text() == "Längenskala L(t)"
    assert [t.get_text() for t in panel.legend.get_texts()] == ["Cahn-Hilliard", "Allen-Cahn"]


# ── S3 sync column interpolated from frames.csv ─────────────────────────────

def test_s3_sync_column_from_frames_over_t(tmp_path):
    pytest.importorskip("numpy")
    f = board.Film(coarsening_film(tmp_path))
    cols, where = f.curve_columns(["log10_t", "t", "L_film", "log10_t"])
    assert "log10_t from frames.csv" in where
    # frames: t 1, 10, 100, 1000 with log10_t 0, 1, 2, 3; linear in t between them
    expect = [math.nan, 0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, math.nan]
    got = cols["log10_t"]
    assert len(got) == len(expect)
    for g, e in zip(got, expect):
        assert (math.isnan(g) and math.isnan(e)) or g == pytest.approx(e)
    # a curve panel synced on log10_t now passes check_sources
    b = board.validate(src.board_for([
        {"id": "a", "kind": "field", "source": "s", "rect": [0, 0.1, 0.5, 0.8]},
        {"id": "c", "kind": "curve", "source": "s", "rect": [0.5, 0.1, 0.5, 0.8],
         "curve": {"x": "t", "y": "L_film"}}]))
    b["sync"]["quantity"] = "log10_t"
    rng = board.check_sources(b, {"s": f})
    assert (rng["from"], rng["to"]) == (0.0, 3.0)


def test_s3_missing_columns_are_named_once(tmp_path):
    pytest.importorskip("numpy")
    f = board.Film(coarsening_film(tmp_path))
    with pytest.raises(board.BoardError) as err:
        f.curve_columns(["strain", "strain", "L_film"])
    text = str(err.value)
    assert "no table has the column(s) strain;" in text and text.count("strain") == 1
    b = board.validate(src.board_for([{"id": "c", "kind": "curve", "source": "s",
                                       "rect": [0, 0.1, 1, 0.8], "curve": {"x": "q", "y": "L_film"}}]))
    b["sync"]["quantity"] = "q"
    with pytest.raises(board.BoardError, match=r"no table has the column\(s\) q; curves.csv"):
        board.check_sources(b, {"s": f})


def test_empty_cells_are_nan_and_not_drawn(tmp_path):
    film = _film_module()
    folder = coarsening_film(tmp_path)
    _csv(folder / "curves.csv", ["t", "L_film", "energy"],
         [[1, 3, 0.5], [10, 4, ""], [100, "", ""], [1000, 6, 0.1]])
    f = board.Film(folder)
    assert math.isnan(f.curve_columns(["t", "L_film"])[0]["L_film"][2])
    assert f.info()["curves"]["columns"]["L_film"] == {"min": 3.0, "max": 6.0, "empty": 1}
    comp = compose(film, [{"id": "c", "kind": "curve", "source": "s", "rect": [0, 0.1, 1, 0.8],
                           "curve": {"x": "t", "y": "L_film"}}], {"s": folder}, (1.0, 1000.0))
    assert list(comp.panels[0].series[0]["y"]) == [3.0, 4.0, 6.0]


# ── S4 guides ───────────────────────────────────────────────────────────────

def test_s4_guides_per_series_differ_and_are_labelled_at_their_end(tmp_path):
    film = _film_module()
    a = coarsening_film(tmp_path, "ch")
    b = coarsening_film(tmp_path, "ac")
    _csv(b / "curves.csv", ["t", "L_film"], [[t, 10 * t ** 0.5] for t in (1, 10, 100, 1000)])
    comp = compose(film, [{"id": "c", "kind": "curve", "source": "a", "rect": [0, 0.1, 1, 0.8],
                           "curve": {"x": "t", "y": "L_film", "logx": True, "logy": True,
                                     "series": [{"source": "b", "y": "L_film"}],
                                     "guides": [{"slope": 0.3333, "label": "1/3"},
                                                {"slope": 0.5, "label": "1/2", "series": 1}]}}],
                   {"a": a, "b": b}, (1.0, 1000.0))
    panel = comp.panels[0]
    guides = [ln for ln in panel.ax.lines if hasattr(ln, "guide_label")]
    assert len(guides) == 2
    g0, g1 = guides
    assert g0._unscaled_dash_pattern != g1._unscaled_dash_pattern     # own dash pattern each
    # the colour of the anchor series, darker (round 4, R4-S1)
    assert g0.get_color() == film.guide_color(panel.series[0]["color"])
    assert g1.get_color() == film.guide_color(panel.series[1]["color"])
    # hand value: series 1 is y = 10 sqrt(t) on t = 1..1000; middle of log x is t = 10^1.5;
    # the guide passes 0.55 * 10 * 10^0.75 there with slope 1/2
    x, y = g1.get_data()
    xm = 10 ** 1.5
    assert y[0] == pytest.approx(0.55 * 10 * 10 ** 0.75 * (x[0] / xm) ** 0.5)
    for g in guides:
        x, y = g.get_data()
        assert g.guide_label.xy == (pytest.approx(x[-1]), pytest.approx(y[-1]))
        assert g.guide_label.get_text() in ("1/3", "1/2")
        assert g.guide_label.covered <= g.guide_label.covered_other      # the freer side
    # a flat panel as in the coarsening film: the 1/2 guide runs just under series 1, so a
    # label above its end would sit on that curve; it goes below
    ts = [10 * 2 ** k for k in range(11)]
    _csv(a / "curves.csv", ["t", "L_film"], [[t, 7 * (t / 10) ** 0.33] for t in ts])
    _csv(b / "curves.csv", ["t", "L_film"], [[t, 20 * (t / 10) ** 0.5] for t in ts[:8]])
    comp = compose(film, [{"id": "c", "kind": "curve", "source": "a", "rect": [0, 0.1, 1, 0.22],
                           "curve": {"x": "t", "y": "L_film", "logx": True, "logy": True,
                                     "series": [{"source": "b", "y": "L_film"}],
                                     "guides": [{"slope": 0.5, "label": "Steigung 1/2", "series": 1}]}}],
                   {"a": a, "b": b}, (10.0, 10240.0))
    (g,) = [ln for ln in comp.panels[0].ax.lines if hasattr(ln, "guide_label")]
    label = g.guide_label
    assert label.covered_other > 0 and label.get_va() == "top"
    assert label.covered < label.covered_other
    # nothing of the curves or of the guide runs through the label, and it stays in the axes
    r = comp.renderer
    box, axes_box = label.get_window_extent(r), comp.panels[0].ax.get_window_extent(r)
    assert label.covered == 0
    assert axes_box.x0 <= box.x0 and box.x1 <= axes_box.x1 and axes_box.y0 <= box.y0
    bad = src.board_for([{"id": "c", "kind": "curve", "source": "a", "rect": [0, 0.1, 1, 0.8],
                          "curve": {"y": "L", "logx": True, "logy": True,
                                    "guides": [{"slope": 1, "series": 1}]}}])
    with pytest.raises(board.BoardError, match=r"guides\[0\].series: needs the index"):
        board.validate(bad)


# the coarsening demo curve (domain size over time), sampled
FLAT_CURVE = [(0.5, 3.1), (1.0, 4.9), (1.5, 6.6), (2.0, 8.1), (3.0, 10.5), (4.0, 12.1), (6.0, 14.7),
              (8.5, 17.3), (12.5, 20.2), (18.0, 23.6), (26.5, 27.2), (38.5, 30.0), (56.5, 33.7),
              (83.0, 38.6), (121.5, 45.3), (178.0, 52.5), (261.5, 57.7), (383.5, 63.8), (400.0, 64.5)]


def _guide_composer(tmp_path, rows, rect, size, tau, **guide):
    film = _film_module()
    a = coarsening_film(tmp_path, "a")
    _csv(a / "curves.csv", ["t", "L_film"], [list(r) for r in rows])
    comp = compose(film, [{"id": "c", "kind": "curve", "source": "a", "rect": rect,
                           "curve": {"x": "t", "y": "L_film", "logx": True, "logy": True,
                                     "guides": [{"slope": 0.5, "label": "Steigung 1/2", **guide}]}}],
                   {"a": a}, tau, size=size)
    panel = comp.panels[0]
    (g,) = [ln for ln in panel.ax.lines if hasattr(ln, "guide_label")]
    return comp, panel, g


def test_a_guide_label_in_a_stacked_flat_panel_leaves_the_curve_and_the_marker(tmp_path):
    # the curve panel of the demo storyboard in a portrait film: all four places at the end of
    # the guide cover the curve or the guide
    comp, panel, g = _guide_composer(tmp_path, FLAT_CURVE, [0.01, 0.6272, 0.98, 0.1771], (1080, 1920), (0.5, 400.0))
    label = g.guide_label
    assert label.covered == 0
    assert label.xy[0] != pytest.approx(g.get_xdata()[-1])                  # not at the end of the guide
    box = label.get_window_extent(comp.renderer)
    axes_box = panel.ax.get_window_extent(comp.renderer)
    assert axes_box.x0 <= box.x0 and box.x1 <= axes_box.x1 and axes_box.y0 <= box.y0 and box.y1 <= axes_box.y1
    assert not any(box.overlaps(b) for _, b in panel._end_boxes())
    # the legend still sees the label at its new place
    assert [n for n, b in panel.legend_obstacles() if "guide label" in n and b.bounds == box.bounds]


def _guide_boxes(comp, panel):
    lines = [ln for ln in panel.ax.lines if hasattr(ln, "guide_label")]
    return lines, [ln.guide_label.get_window_extent(comp.renderer) for ln in lines]


def _stacked_guides(tmp_path, size, guides, rect=(0.01, 0.55, 0.98, 0.25), second=False, **curve):
    film = _film_module()
    a = coarsening_film(tmp_path, "a")
    _csv(a / "curves.csv", ["t", "L_film"], [list(r) for r in FLAT_CURVE])
    sources, extra = {"a": a}, {}
    if second:
        b = coarsening_film(tmp_path, "b")
        _csv(b / "curves.csv", ["t", "L_film"], [[t, 3.9 * t ** (1 / 3)] for t, _ in FLAT_CURVE])
        sources["b"], extra["series"] = b, [{"source": "b", "y": "L_film"}]
    comp = compose(film, [{"id": "c", "kind": "curve", "source": "a", "rect": list(rect),
                           "curve": {"x": "t", "y": "L_film", "logx": True, "logy": True,
                                     "guides": guides, **extra, **curve}}],
                   sources, (0.5, 400.0), size=size)
    return comp, comp.panels[0]


def test_a_guide_label_in_a_stacked_film_stays_clear_of_a_fixed_legend(tmp_path):
    comp, panel = _stacked_guides(tmp_path, (1080, 1080), [{"slope": 0.5, "label": "Steigung 1/2"}],
                                  second=True, legend_loc="lower center")
    _, (box,) = _guide_boxes(comp, panel)
    assert not box.overlaps(panel.legend.get_window_extent(comp.renderer))
    assert not panel.legend_hides()


@pytest.mark.parametrize("size", [(1080, 1080), (1080, 1350)])
def test_a_guide_label_beside_the_curve_still_leaves_the_end_marker(tmp_path, size):
    # the place at the end of the guide covers no line, but the marker at the curve's last point
    comp, panel = _stacked_guides(tmp_path, size, [{"slope": 0.5, "label": "Steigung 1/2", "x_range": [2, 390]}],
                                  ylim=[2, 150])
    _, (box,) = _guide_boxes(comp, panel)
    assert not any(box.overlaps(marker) for _, marker in panel._end_boxes())


def test_the_guide_labels_of_a_stacked_film_avoid_each_other_and_the_other_guides(tmp_path):
    guides = [{"slope": 0.5, "label": "Steigung 0.5"}, {"slope": 0.33, "label": "Steigung 0.33"},
              {"slope": 0.25, "label": "Steigung 0.25"}]
    for size in ((1080, 1080), (1080, 1350)):
        comp, panel = _stacked_guides(tmp_path / str(size[1]), size, guides)
        lines, boxes = _guide_boxes(comp, panel)
        for i in range(3):
            for j in range(i + 1, 3):
                assert not boxes[i].overlaps(boxes[j]), (size, i, j)
            assert panel._covered_box(boxes[i], [ln.get_data() for ln in lines]) == 0, (size, i)


def test_a_guide_label_in_a_stacked_film_leaves_its_own_guide_when_room_is_beside_it(tmp_path):
    # one series, one guide: the label may be left- or right-aligned at a place along the guide
    comp, panel = _stacked_guides(tmp_path, (1080, 1080), [{"slope": 0.5, "label": "Steigung 0.5"}])
    lines, (box,) = _guide_boxes(comp, panel)
    assert panel._covered_box(box, [ln.get_data() for ln in lines]) == 0
    assert lines[0].guide_label.covered == 0


def test_a_wide_film_keeps_the_four_places_at_the_end_of_the_guide(tmp_path):
    rows = [(10 * 2 ** k, 7 * 2 ** (0.33 * k)) for k in range(11)]
    comp, panel, g = _guide_composer(tmp_path, rows, [0, 0.1, 1, 0.16], (1920, 1080), (10.0, 10240.0),
                                     x_range=[20, 400])
    assert g.guide_label.covered > 0                                         # every place is covered
    assert g.guide_label.xy == (pytest.approx(g.get_xdata()[-1]), pytest.approx(g.get_ydata()[-1]))



# ── S5 hidden before the first drawable point ───────────────────────────────

def test_s5_log_axis_hides_line_and_marker_until_first_point(tmp_path):
    film = _film_module()
    a = coarsening_film(tmp_path)                 # curves.csv starts at t = 0, then 1, 5.5, ...
    comp = compose(film, [{"id": "c", "kind": "curve", "source": "a", "rect": [0, 0.1, 1, 0.8],
                           "curve": {"x": "t", "y": "L_film", "logx": True, "logy": True}}],
                   {"a": a}, (0.0, 1000.0))
    s = comp.panels[0].series[0]
    comp.draw(0.5)                                # t = 0 cannot be drawn on a log axis
    assert not s["line"].get_visible() and not s["dot"].get_visible()
    comp.draw(1.0)
    assert s["line"].get_visible() and s["dot"].get_visible()
    assert s["dot"].get_data()[0][0] == pytest.approx(1.0)


# ── S6 marker at the snapshot, readout format ───────────────────────────────

def _spin_board(fdir, marker=None, interpolate=False):
    curve = {"x": "t", "y": "absM"}
    if marker:
        curve["marker"] = marker
    return [{"id": "f", "kind": "field", "source": "s", "rect": [0, 0.1, 0.5, 0.8],
             "field": {"interpolate": interpolate}},
            {"id": "c", "kind": "curve", "source": "s", "rect": [0.5, 0.1, 0.5, 0.8], "curve": curve}]


def test_s6_marker_sits_at_the_snapshot_shown(tmp_path):
    film = _film_module()
    f = spin_film(tmp_path)                       # snapshots at t = 0, 10, 20; absM = t / 100
    comp = compose(film, _spin_board(f), {"s": f}, (0.0, 20.0))
    comp.draw(17.0)                               # the field shows the snapshot at t = 10
    x, y = comp.panels[1].series[0]["dot"].get_data()
    assert (x[0], y[0]) == (pytest.approx(10.0), pytest.approx(0.10))
    comp = compose(film, _spin_board(f, marker="tau"), {"s": f}, (0.0, 20.0))
    comp.draw(17.0)
    x, y = comp.panels[1].series[0]["dot"].get_data()
    assert (x[0], y[0]) == (pytest.approx(17.0), pytest.approx(0.17))


def test_s6_readout_formats():
    def b(fps=30, dur=24, seg=None):
        return {"fps": fps, "duration_s": dur, "panels": [],
                "sync": {"quantity": "t", "segments": seg or []}}
    # hand values: 0..3600 s, until 25 takes 0.6 of 720 frames: 25 / 0.6 / 719 = 0.058 per
    # frame -> 2 decimals; without segments 3600 / 599 = 6.0 per frame -> 0 decimals
    assert board.readout_spec(b(seg=[{"until": 25, "share": 0.6}]), {}, 0.0, 3600.0) == ".2f"
    assert board.readout_spec(b(dur=20), {}, 0.0, 3600.0) == ".0f"
    assert board.readout_spec(b(dur=24, seg=[{"until": 0.11, "share": 0.35}]), {}, 0.0, 0.2) == ".4f"
    assert board.readout_spec(b(), {}, 0.0, 2e7) == ".3e"
    assert board.format_number(0.1209, ".4f", "de") == "0,1209"
    assert board.format_number(-0.0001, ".2f") == "0.00"
    assert board.format_number(83.45, ".0f") == "83"


def test_s6_readout_counts_and_meta_format(tmp_path):
    pytest.importorskip("numpy")
    f = board.Film(spin_film(tmp_path))
    bd = board.validate(src.board_for(_spin_board(f.dir), readout="tau"))
    assert board.readout_spec(bd, {"s": f}, 0.0, 2.0) == ".0f"            # unit Sweeps
    g = board.Film(spin_film(tmp_path, name="other", unit="s"))
    assert board.readout_spec(bd, {"s": g}, 0.0, 2.0) == ".1f"             # 2 / 19 per frame
    meta = json.loads((g.dir / "meta.json").read_text())
    meta["columns"]["t"] = {"label": "Zeit", "unit": "s", "format": "int"}
    (g.dir / "meta.json").write_text(json.dumps(meta))
    assert board.readout_spec(bd, {"s": board.Film(g.dir)}, 0.0, 2.0) == ".0f"


def test_s6_readout_text_whole_sweeps(tmp_path):
    film = _film_module()
    f = spin_film(tmp_path)
    comp = compose(film, _spin_board(f), {"s": f}, (0.0, 20.0), readout="tau")
    assert comp.readout_text(8.45) == "t = 8 Sweeps"


# ── S7 one row, one plot height ─────────────────────────────────────────────

def test_s7_panels_in_a_row_have_the_same_plot_height(tmp_path):
    film = _film_module()
    p = profile_film(tmp_path)
    long = "Explizit, r = 0,6, über der Stabilitätsgrenze von 0,5, mit sehr langem Titel dazu"
    comp = compose(film, [
        {"id": "a", "kind": "profile", "source": "p", "rect": [0.0, 0.1, 0.33, 0.5], "label": long},
        {"id": "b", "kind": "profile", "source": "p", "rect": [0.34, 0.1, 0.33, 0.5], "label": "Implizit"},
        {"id": "c", "kind": "curve", "source": "p", "rect": [0.68, 0.1, 0.32, 0.5], "label": "kurz",
         "curve": {"y": "max_abs_c", "series": [{"source": "p", "y": "mass"}]}},
        {"id": "d", "kind": "profile", "source": "p", "rect": [0.0, 0.62, 0.5, 0.3], "label": "unten"}],
        {"p": p}, (0.0, 1.0))
    a, b, c, d = comp.panels
    assert a.extra_top > 0                                    # its note needs a line of its own
    ha, hb, hc = (p.ax.get_position().height for p in (a, b, c))
    assert hb == pytest.approx(ha) and hc == pytest.approx(ha)
    assert a.ax.get_position().y1 == pytest.approx(b.ax.get_position().y1)
    assert d.extra_top == 0.0                                 # another row keeps its own band


# ── S8 warnings and field layout ────────────────────────────────────────────

def test_s8_sparse_frames_hand_values():
    # 24 s at 10 fps over 0..500; until 100 takes half the film (12 s, frames 0..119 of
    # 240). Source frames every 20 up to 100, then every 1: the first segment shows the
    # frames at 0, 20, 40, 60, 80 (100 is reached in the next one), 5 in 12 s = 0.417/s
    values = [0, 20, 40, 60, 80, 100] + list(range(101, 501))
    b = {"fps": 10, "duration_s": 24, "sync": {"quantity": "t", "segments": [{"until": 100, "share": 0.5}]}}
    w = board.sparse_frames(b, values, 0.0, 500.0)
    assert (w["from"], w["to"], w["distinct"]) == (0.0, 100.0, 5)
    assert w["seconds"] == pytest.approx(12.0) and w["rate"] == pytest.approx(5 / 12)
    # a source that ended counts only while it runs: frames 0..10 every 0.1, range 0..100
    w = board.sparse_frames({"fps": 10, "duration_s": 10, "sync": {"quantity": "t"}},
                            [i / 10 for i in range(101)], 0.0, 100.0)
    assert w["seconds"] == pytest.approx(1.0, abs=0.11) and w["rate"] > 5


def test_s8_field_scale_and_fill_warnings(tmp_path):
    film = _film_module()
    small = coarsening_film(tmp_path, "small", extent=[0, 256, 0, 256])
    big = coarsening_film(tmp_path, "big", extent=[0, 512, 0, 512])
    comp = compose(film, [
        {"id": "a", "kind": "field", "source": "a", "rect": [0.0, 0.1, 0.3, 0.78], "label": "CH"},
        {"id": "b", "kind": "field", "source": "b", "rect": [0.32, 0.1, 0.3, 0.78], "label": "AC"}],
        {"a": small, "b": big}, (1.0, 1000.0))
    warns = {w["name"]: w for w in film.layout_warnings(comp)}
    assert set(warns) == {"scale_a_b"}
    assert warns["scale_a_b"]["value"] == pytest.approx(0.5, abs=0.01)
    # S8: a square field in a tall rect puts its colour bar below and uses the width
    a = comp.panels[0]
    assert a.cbar_below
    img = a.ax.get_window_extent(comp.renderer)
    assert img.width > 0.75 * 0.3 * 1920                       # right-bar layout gave 0.57
    assert a.cax.get_window_extent(comp.renderer).y1 < img.y0
    # a wide strip of PNG frames in a square rect fills too little of it
    from PIL import Image
    folder = tmp_path / "wide" / "film"
    folder.mkdir(parents=True)
    Image.new("RGB", (400, 40), (120, 120, 120)).save(folder / "f0.png")
    _csv(folder / "frames.csv", ["frame", "t", "file"], [[0, 0, "f0.png"], [1, 1, "f0.png"]])
    _meta(folder, kind="frames")
    comp = compose(film, [{"id": "w", "kind": "frames", "source": "w", "rect": [0.3, 0.1, 0.4, 0.8]}],
                   {"w": folder}, (0.0, 1.0))
    warns = film.layout_warnings(comp)
    assert [w["name"] for w in warns] == ["fill_w"] and warns[0]["value"] < 0.3


def test_s8_new_fits_rects_to_the_fields(tmp_path):
    pytest.importorskip("numpy")
    f = board.Film(coarsening_film(tmp_path, "sq", n=64, extent=[0, 64, 0, 64]))
    b = board.new_board([("sq", f)])
    field, curve = b["panels"]
    x, y, w, h = field["rect"]
    mx = (board.FIELD_MARGINS_AXES[0] + board.FIELD_MARGINS_AXES[2]) * 100
    my = (board.FIELD_MARGINS_AXES[1] + board.FIELD_MARGINS_AXES[3] + board.LABEL_IN) * 100
    # the image area left after the margins is square (to the rounding of 4 decimals)
    assert (w * 1920 - mx) / (h * 1080 - my) == pytest.approx(1.0, abs=0.01)
    assert curve["rect"][0] > x + w and curve["rect"][2] >= 0.3          # one row, curve beside
    # two square fields and a curve do not fit in one row: images above, each fitted
    g = board.Film(coarsening_film(tmp_path, "sq2", n=64, extent=[0, 64, 0, 64]))
    b = board.new_board([("sq", f), ("sq2", g)])
    rects = [p["rect"] for p in b["panels"]]
    for r in rects[:2]:
        assert (r[2] * 1920 - mx) / (r[3] * 1080 - my) == pytest.approx(1.0, abs=0.01)
    assert rects[2][1] > rects[0][1] + rects[0][3]
    for i in range(3):
        for j in range(i + 1, 3):
            assert board.overlap(rects[i], rects[j]) == 0


@pytest.mark.skipif(not (main.engine_python() and Path(main.engine_python()).is_file()),
                    reason="engine python not found")
def test_s8_preview_lists_warnings_as_checks(tmp_path, monkeypatch, capsys):
    pytest.importorskip("numpy")
    monkeypatch.setenv("SIMFILM_RUNS", str(tmp_path / "runs"))
    monkeypatch.setenv("SIMFILM_MIN_FREE_GB", "0")
    small = coarsening_film(tmp_path, "small", extent=[0, 256, 0, 256])
    big = coarsening_film(tmp_path, "big", extent=[0, 512, 0, 512])
    b = src.board_for([
        {"id": "a", "kind": "field", "source": str(small), "rect": [0.0, 0.1, 0.45, 0.8]},
        {"id": "b", "kind": "field", "source": str(big), "rect": [0.5, 0.1, 0.45, 0.8]}],
        size=[1920, 1080], duration_s=4)
    path = tmp_path / "b.json"
    path.write_text(json.dumps(b))
    assert main.main(["preview", str(path), "-o", str(tmp_path / "s.png"), "--n", "2",
                      "--tile-width", "320"]) == 0
    out = capsys.readouterr().out
    assert "warning: panels a and b draw fields of 256 x 256 and 512 x 512" in out
    assert "warning: panel a: from 1 to 1000 it shows 4 different source frames" in out
    result = json.loads(next((tmp_path / "runs").iterdir()).joinpath("result.json").read_text())
    warned = {c["name"] for c in result["checks"] if c["status"] == "warn"}
    assert warned == {"scale_a_b", "frames_per_s_a", "frames_per_s_b"}
    assert result["checks_summary"] == "warn"


# ── S9 line styles and decade ticks ─────────────────────────────────────────

def test_s9_series_differ_in_style_and_log_ticks_are_decades(tmp_path):
    film = _film_module()
    a = coarsening_film(tmp_path, "a")
    b = coarsening_film(tmp_path, "b")             # identical data: the curves lie on top
    _csv(a / "curves.csv", ["t", "L_film"], [[t, 10.0 ** (t / 100)] for t in range(0, 3101, 100)])
    _csv(b / "curves.csv", ["t", "L_film"], [[t, 10.0 ** (t / 100)] for t in range(0, 3101, 100)])
    comp = compose(film, [{"id": "c", "kind": "curve", "source": "a", "rect": [0, 0.1, 1, 0.8],
                           "curve": {"x": "t", "y": "L_film", "logy": True, "ylim": [0.1, 1e31],
                                     "series": [{"source": "b", "y": "L_film"}]}}],
                   {"a": a, "b": b}, (0.0, 3100.0))
    s0, s1 = (s["line"] for s in comp.panels[0].series)
    assert s0.get_linestyle() == "-" and s1.get_linestyle() != "-"
    assert s1.get_zorder() > s0.get_zorder()       # the dashed one on top: both visible
    ticks = [t for t in comp.panels[0].ax.get_yticks() if 0.1 <= t <= 1e31]
    assert 1.0 in ticks and all(float(math.log10(t)).is_integer() for t in ticks)
    assert film.decade_ticks(0.1, 1e31) == [10.0 ** e for e in range(0, 31, 5)]   # 33 decades
    assert film.decade_ticks(0.5, 4000) == [1.0, 10.0, 100.0, 1000.0]
    assert film.decade_ticks(2, 9) == []


# ── S10 legend position ─────────────────────────────────────────────────────

def _log_labels(comp, axis):
    boxes = _film_module()._tick_label_boxes(axis, comp.renderer)
    ticks = [t for t in axis.get_major_ticks() + axis.get_minor_ticks() if t.label1.get_text()]
    lo, hi = axis.get_view_interval()
    return boxes, [round(t.get_loc(), 6) for t in sorted(ticks, key=lambda t: t.get_loc()) if lo <= t.get_loc() <= hi]


@pytest.mark.parametrize("size, height, want", [
    ((1920, 1080), 0.18, [3, 10, 30]),                                  # flat: the labels lay on each other
    ((1080, 1350), 0.16, [3, 10, 30]),
    ((1080, 1080), 0.3, [4, 6, 10, 20, 40, 60]),
    ((1920, 1080), 0.7, [3, 4, 6, 10, 20, 30, 40, 60])])                # room for all: as matplotlib draws it
def test_the_labels_of_a_flat_log_axis_do_not_lie_on_each_other(tmp_path, size, height, want):
    comp, panel = _stacked_guides(tmp_path, size, [], rect=(0.05, 0.2, 0.9, height))
    boxes, values = _log_labels(comp, panel.ax.yaxis)
    assert values == want
    assert not any(a.overlaps(b) for a, b in zip(boxes, boxes[1:]))


def test_a_log_axis_keeps_at_least_two_labels(tmp_path):
    # 38 to 75: no power of ten in the range, so leaving out every small label would leave none
    comp, panel = _stacked_guides(tmp_path, (1920, 1080), [], rect=(0.05, 0.3, 0.9, 0.12), ylim=[38, 75])
    _, values = _log_labels(comp, panel.ax.yaxis)
    assert len(values) >= 2 and set(values) <= {40, 60}


def _step_curves(root, name, dense_start=False):
    folder = coarsening_film(root, name)
    # high on the left half, low on the right half; with dense_start the left half has
    # 1001 rows and the right half 2, so a count of rows would favour the right
    n = 1001 if dense_start else 3
    rows = [[50 * i / (n - 1), 1.0] for i in range(n)] + [[50.01, 0.0], [100.0, 0.0]]
    _csv(folder / "curves.csv", ["t", "L_film"], rows)
    return folder


def test_s10_legend_best_from_complete_curves_and_explicit(tmp_path):
    film = _film_module()
    a = _step_curves(tmp_path, "a", dense_start=True)
    b = _step_curves(tmp_path, "b")
    panel = {"id": "c", "kind": "curve", "source": "a", "rect": [0, 0.1, 1, 0.8],
             "curve": {"x": "t", "y": "L_film", "series": [{"source": "b", "y": "L_film"}]}}
    comp = compose(film, [panel], {"a": a, "b": b}, (0.0, 100.0))
    # the curves run along the top left and the bottom right: upper right is free
    assert comp.panels[0].legend_loc == "upper right"
    comp.draw(1.0)
    assert comp.panels[0].legend._loc == 1         # fixed, not re-chosen per frame
    panel["curve"]["legend_loc"] = "lower left"
    comp = compose(film, [panel], {"a": a, "b": b}, (0.0, 100.0))
    assert comp.panels[0].legend_loc == "lower left"
    panel["curve"]["legend_loc"] = "outside"
    comp = compose(film, [panel], {"a": a, "b": b}, (0.0, 100.0))
    comp.draw(50.0)
    p = comp.panels[0]
    leg = p.legend.get_window_extent(comp.renderer)
    ax = p.ax.get_window_extent(comp.renderer)
    assert leg.x0 >= ax.x1 and leg.x1 <= 1920
    panel["curve"]["legend_loc"] = "somewhere"
    with pytest.raises(board.BoardError, match=r"curve.legend_loc: must be one of"):
        board.validate(src.board_for([panel]))


# ── S11 language ────────────────────────────────────────────────────────────

def test_s11_german_decimal_comma_and_end_note(tmp_path):
    film = _film_module()
    p = profile_film(tmp_path)                     # t = 0, 0.5, 1.0 s
    panels = [{"id": "p", "kind": "profile", "source": "p", "rect": [0, 0.1, 0.5, 0.8],
               "profile": {"ylim": [-0.5, 1.5]}},
              {"id": "c", "kind": "curve", "source": "p", "rect": [0.5, 0.1, 0.5, 0.8],
               "curve": {"y": "max_abs_c"}}]
    comp = compose(film, panels, {"p": p}, (0.0, 2.0), lang="de", readout="tau")
    comp.draw(1.5)
    assert comp.readout.get_text() == "t = 1,5 s"            # 2 / 19 per frame: 1 decimal
    assert comp.panels[0].end_text.get_text() == "Ende des Laufs"
    labels = [t.get_text() for t in comp.panels[0].ax.get_yticklabels()]
    assert any("," in t for t in labels) and not any("." in t for t in labels)
    comp = compose(film, panels, {"p": p}, (0.0, 2.0), readout="tau")   # no lang: English
    comp.draw(1.5)
    assert comp.readout.get_text() == "t = 1.5 s"
    assert comp.panels[0].end_text.get_text() == "end of run"
    with pytest.raises(board.BoardError, match=r"^lang: must be one of de, en"):
        board.validate(src.board_for(panels, lang="fr"))


def test_s11_new_writes_lang(tmp_path, capsys):
    pytest.importorskip("numpy")
    d = profile_film(tmp_path)
    out = tmp_path / "b.json"
    assert main.main(["new", str(d), "-o", str(out)]) == 0
    assert json.loads(out.read_text())["lang"] == "de"
    assert main.main(["new", str(d), "-o", str(out), "--force", "--lang", "en"]) == 0
    assert json.loads(out.read_text())["lang"] == "en"


# ── S12 discrete fields ─────────────────────────────────────────────────────

def test_s12_field_values_never_blend_and_set_the_ticks(tmp_path, capsys):
    film = _film_module()
    import numpy as np
    f = spin_film(tmp_path)
    comp = compose(film, _spin_board(f, interpolate=True), {"s": f}, (0.0, 20.0))
    panel = comp.panels[0]
    assert not panel.interpolate
    frame = np.asarray(panel.frame(5.0))           # halfway between snapshots 0 and 1
    assert set(np.unique(frame)) == {-1.0, 1.0}
    assert list(panel.cax.get_yticks()) == [-1.0, 1.0]
    b = board.new_board([("s", board.Film(f))])
    assert b["panels"][0]["field"]["interpolate"] is False
    assert main.main(["info", str(f)]) == 0
    out = capsys.readouterr().out
    assert "field_values: [-1, 1]" in out and "curve_default: absM" in out
    assert board.new_board([("pf", board.Film(coarsening_film(tmp_path)))])["panels"][0]["field"][
        "interpolate"] is True


# ── S13 curve panels from new ───────────────────────────────────────────────

def test_s13_new_makes_a_curve_panel_per_source_with_curves(tmp_path):
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    # curve_default wins over the first column (energy); log10_t is only in frames.csv (S3)
    pf = board.Film(coarsening_film(tmp_path, "pf"))
    b = board.new_board([("pf", pf)])
    curves = [p for p in b["panels"] if p["kind"] == "curve"]
    assert [c["curve"]["y"] for c in curves] == ["L_film"] and b["sync"]["quantity"] == "log10_t"
    assert curves[0]["curve"]["label"] == "pf"
    # no curve_default: the first column that is not t, a sync column or step
    nodef = board.Film(coarsening_film(tmp_path, "nodef", curve_default=None))
    _csv(nodef.dir / "curves.csv", ["t", "log10_t", "step", "energy", "L_film"],
         [[t, math.log10(t), i, 1 / t, t] for i, t in enumerate((1, 10, 100, 1000))])
    assert board.pick_y(board.Film(nodef.dir), "log10_t") == "energy"
    # diffusion-like: t, step, max_abs_c, mass; frames.csv has t and step
    prof = board.Film(profile_film(tmp_path))
    assert board.pick_y(prof, "t") == "max_abs_c"
    # tensile-like: strain is a sync column, temp_K is skipped
    tens = board.Film(src.frames_film(tmp_path, name="tens"))
    _csv(tens.dir / "curves.csv", ["t", "strain", "temp_K", "sigma_xx_GPa"],
         [[i, 0.01 * i, 300, 0.1 * i] for i in range(4)])
    assert board.pick_y(board.Film(tens.dir), "t") == "sigma_xx_GPa"     # strain: a sync column
    # two sources with the same y share one panel; its title is the y axis text
    pf2 = board.Film(coarsening_film(tmp_path, "pf2"))
    b = board.new_board([("pf", pf), ("pf2", pf2)])
    curves = [p for p in b["panels"] if p["kind"] == "curve"]
    assert len(curves) == 1 and curves[0]["curve"]["series"] == [
        {"source": "pf2", "y": "L_film", "label": "pf2", "color": 2}]      # one colour per source
    assert curves[0]["curve"]["color"] == 1 and curves[0]["curve"]["label"] == "pf" and curves[0]["label"] == "L_film"


# ── S14, S15 skill and help texts ───────────────────────────────────────────

def test_s14_skill_says_what_preview_and_o_do():
    text = " ".join(main.SKILL_MD_CONTENT.split())
    assert "`preview` draws its tiles from the storyboard and the sources with the same code that `render` uses" in text
    assert "`.mp4` writes a copy of `film.mp4`" in text and "`film.mp4` in the render's run folder" in text


def test_s15_detach_help_names_the_command_as_the_skill_does(capsys):
    with pytest.raises(SystemExit):
        main.main(["render", "--help"])
    help_text = "".join(capsys.readouterr().out.split())        # argparse wraps long paths
    expected = "".join(f"then {main.CMD} wait RUN && {main.CMD} collect RUN".split())
    assert expected in help_text
    assert f"(then `{main.CMD} wait RUN && {main.CMD} collect RUN`)" in " ".join(main.SKILL_MD_CONTENT.split())


def test_title_stays_left_of_the_readout(tmp_path):
    film = _film_module()
    p = profile_film(tmp_path)
    panels = [{"id": "p", "kind": "profile", "source": "p", "rect": [0, 0.1, 1, 0.7]}]
    long = "Vergröberung: Cahn-Hilliard (Masse erhalten) gegen Allen-Cahn (nicht erhalten)"
    comp = compose(film, panels, {"p": p}, (-0.301, 4.0), size=(1280, 720), title=long, lang="de")
    comp.draw(4.0)
    r = comp.renderer
    title = comp.title.get_window_extent(r)
    for tau in (-0.301, 4.0):
        comp.draw(tau)
        assert title.x1 < comp.readout.get_window_extent(r).x0
    assert comp.title.get_fontsize() < comp.sizes["title"]
    assert comp.title.get_text() == long and comp.title_cut is None
    comp = compose(film, panels, {"p": p}, (0.0, 4.0), size=(1280, 720), title=long * 2)
    assert comp.title_cut and comp.title_cut.endswith("…")
    assert any(w["name"] == "title_cut" for w in film.layout_warnings(comp))
