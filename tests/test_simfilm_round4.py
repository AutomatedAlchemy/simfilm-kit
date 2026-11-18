"""Teaching polish round 4 (2026-11-14): one or more tests per item R4-S1 to R4-S3 of
specs/brief-teaching-polish.md, part "Round 4", "simfilm". Sources are written here from
the film contract in common.md, not with meso-kit."""
import csv
import importlib.util
import json
import math
import sys
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "simfilm_sources_round4", Path(__file__).resolve().parent / "simfilm_sources.py")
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
        spec = importlib.util.spec_from_file_location("simfilm_film_round4", src.KIT_DIR / "film.py")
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


def coarsening(root, name="pf", times=(0.0, 1.0, 10.0, 100.0, 1000.0), exponent=0.5):
    """As meso-kit phasefield writes it after R4-M1: the t = 0 row has an empty log10_t
    cell in frames.csv and curves.csv. field[k] == k everywhere."""
    import numpy as np
    folder = Path(root) / name / "film"
    folder.mkdir(parents=True)
    lg = ["" if t == 0 else math.log10(t) for t in times]
    np.save(folder / "field.npy", np.stack([np.full((8, 8), k, np.float32) for k in range(len(times))]))
    _csv(folder / "frames.csv", ["frame", "t", "step", "log10_t"],
         [[i, t, int(t), g] for i, (t, g) in enumerate(zip(times, lg))])
    ts = [0.0, 1.0, 3.0, 10.0, 30.0, 100.0, 300.0, 1000.0]
    _csv(folder / "curves.csv", ["t", "log10_t", "L_film"],
         [[t, "" if t == 0 else math.log10(t), 2 + t ** exponent] for t in ts])
    _meta(folder, kind="field", sync_default="log10_t", unit_t="Zeiteinheiten", cmap="RdBu_r",
          vmin=-1, vmax=5, extent=[0, 8, 0, 8], unit_xy="Gitterabständen", curve_default="L_film",
          columns={"log10_t": {"label": "log10 t", "unit": ""},
                   "L_film": {"label": "L", "unit": "Gitterabständen"}})
    return folder


def profile(root, name="prof", data=None, vmin=None, vmax=None, dtype="float32"):
    import numpy as np
    folder = Path(root) / name / "film"
    folder.mkdir(parents=True)
    x = np.linspace(0, 1000, 11)
    prof = np.asarray(data if data is not None else np.stack([np.where(x < 500, 1.0, 0.0)] * 3), dtype)
    np.save(folder / "profile.npy", prof)
    np.save(folder / "x.npy", x)
    _csv(folder / "frames.csv", ["frame", "t"], [[i, 0.5 * i] for i in range(len(prof))])
    extra = {} if vmin is None else {"vmin": vmin, "vmax": vmax}
    _meta(folder, kind="profile", unit_t="s", x_label="x in µm", field_label="c", **extra)
    return folder


# ── R4-S1 a guide never looks like a data series ────────────────────────────

def _screen_pattern(line):
    """(rgb, dash sequence in points as drawn) of a Line2D; None for a solid line."""
    import matplotlib.colors as mc
    seq = line._dash_pattern[1]
    return (tuple(round(v, 4) for v in mc.to_rgb(line.get_color())),
            None if seq is None else tuple(round(v, 3) for v in seq))


def test_r4_s1_guides_differ_from_every_series(tmp_path):
    film = _film_module()
    a = coarsening(tmp_path, "a", exponent=0.33)
    b = coarsening(tmp_path, "b", exponent=0.4)
    c = coarsening(tmp_path, "c", exponent=0.5)
    # the teach3-1 case: guide 1 anchored to series 2 (green, dotted)
    panel = {"id": "c", "kind": "curve", "source": "a", "rect": [0, 0.1, 1, 0.8],
             "curve": {"x": "t", "y": "L_film", "logx": True, "logy": True,
                       "series": [{"source": "b", "y": "L_film"}, {"source": "c", "y": "L_film"}],
                       "guides": [{"slope": 0.3333, "label": "1/3", "series": 0},
                                  {"slope": 0.5, "label": "1/2", "series": 2}]}}
    b_ = board.validate(src.board_for([panel], size=[1920, 1080]))
    comp = film.Composer(b_, (1920, 1080), film.load_sources({"a": a, "b": b, "c": c}), (1.0, 1000.0))
    p = comp.panels[0]
    series = [s["line"] for s in p.series]
    guides = [ln for ln in p.ax.lines if hasattr(ln, "guide_label")]
    assert len(series) == 3 and len(guides) == 2
    series_pairs = {_screen_pattern(ln) for ln in series}
    for g, anchor in zip(guides, (0, 2)):
        rgb, seq = _screen_pattern(g)
        assert (rgb, seq) not in series_pairs                       # the pair of colour and dash
        assert seq not in {s for _, s in series_pairs}               # a dash no series uses
        assert g._unscaled_dash_pattern[1] not in [s._unscaled_dash_pattern[1] for s in series]
        # at most half as wide as a series (1.2 against 2.6; round 3 had 1.8)
        assert g.get_linewidth() <= 0.5 * min(s.get_linewidth() for s in series)
        # a darker shade of the anchor series' colour (hand value: 0.55 of each channel)
        import matplotlib.colors as mc
        base = mc.to_rgb(p.series[anchor]["color"])
        assert rgb == tuple(round(0.55 * v, 4) for v in base)
        assert g.guide_label.get_color() == g.get_color()
        # every gap of a guide is longer than every gap of a series, as drawn
        series_gaps = [v for _, s in series_pairs if s for v in s[1::2]]
        assert min(seq[1::2]) > max(series_gaps)


# ── R4-S2 frames without a sync value are left out ──────────────────────────

def test_r4_s2_empty_sync_cells_at_the_start_are_left_out(tmp_path):
    film = _film_module()
    f = coarsening(tmp_path)
    fm = board.Film(f)
    assert fm.leading_empty("log10_t") == 1 and fm.leading_empty("t") == 0
    values = fm.sync_values("log10_t")
    assert len(values) == 5 and values[:2] == [0.0, 0.0]
    for tau in (-5.0, -0.301, 0.0, 0.5):
        assert board.choose(values, tau)[0] >= 1                     # row 0 is never chosen
    assert "log10_t" in board.sync_like(fm)
    b = board.new_board([("pf", fm)])
    rng = board.check_sources(b, {"pf": fm})
    assert rng["from"] == 0.0 and rng["to"] == pytest.approx(3.0)    # starts at t = 1, not 0.5
    (note,) = rng["notes"]
    assert "row 1 (t = 0) has no value of log10_t" in note and "starts at row 2 (t = 1)" in note
    # the film's first frame shows the t = 1 field (value 1) and reads t = 1
    bv = board.validate(b)
    comp = film.Composer(bv, (1920, 1080), film.load_sources({"pf": f}), (rng["from"], rng["to"]))
    img = next(q for q in comp.panels if q.spec["kind"] == "field")
    comp.draw(rng["from"])
    assert float(img.im.get_array().mean()) == pytest.approx(1.0)
    assert comp.readout_text(rng["from"]) == "t = 1,00 Zeiteinheiten"
    # an empty cell after a value is still refused, and so is a column with no value
    rows = list(csv.reader(open(f / "frames.csv", encoding="utf-8")))
    rows[3][3] = ""
    _csv(f / "frames.csv", rows[0], rows[1:])
    with pytest.raises(board.BoardError, match=r"row 3 is nan"):
        board.Film(f).sync_values("log10_t")
    for r in rows[1:]:
        r[3] = ""
    _csv(f / "frames.csv", rows[0], rows[1:])
    with pytest.raises(board.BoardError, match=r"has no value in any row"):
        board.Film(f).sync_values("log10_t")


def test_r4_s2_new_and_info_say_so_in_one_line(tmp_path, capsys, monkeypatch):
    pytest.importorskip("numpy")
    monkeypatch.setenv("SIMFILM_RUNS", str(tmp_path / "runs"))
    f = coarsening(tmp_path)
    assert main.main(["new", str(f), "-o", str(tmp_path / "b.json")]) == 0
    out = capsys.readouterr()
    notes = [ln for ln in out.err.splitlines() if ln.startswith("note:")]
    assert len(notes) == 1 and "no value of log10_t" in notes[0] and "starts at row 2 (t = 1)" in notes[0]
    assert "from 0 to 3" in out.out
    assert main.main(["info", str(f)]) == 0
    left = [ln for ln in capsys.readouterr().out.splitlines() if "left out:" in ln]
    assert len(left) == 1 and "no value of log10_t" in left[0]
    assert main.main(["info", str(f), "--json"]) == 0
    assert len(json.loads(capsys.readouterr().out)["left_out"]) == 1
    # a source without empty cells: no such line
    g = coarsening(tmp_path, "full", times=(1.0, 10.0, 100.0))
    assert main.main(["new", str(g), "-o", str(tmp_path / "c.json")]) == 0
    assert "note:" not in capsys.readouterr().err
    assert main.main(["info", str(g), "--json"]) == 0
    assert "left_out" not in json.loads(capsys.readouterr().out)


# ── R4-S3 an unstable profile gets its legend outside ───────────────────────

def test_r4_s3_new_puts_the_legend_outside_for_data_beyond_vmin_vmax(tmp_path):
    np = pytest.importorskip("numpy")
    x = np.linspace(0, 1000, 11)
    calm = np.stack([np.where(x < 500, 1.0, 0.0)] * 3)
    wild = calm.copy()
    wild[2] = (-1.0) ** np.arange(11) * 5e6                      # an unstable scheme
    for dtype in ("float32", "float64"):
        f = board.Film(profile(tmp_path, f"wild-{dtype}", wild, vmin=-0.15, vmax=1.15, dtype=dtype))
        assert board.npy_range(f.dir / "profile.npy") == (pytest.approx(-5e6), pytest.approx(5e6))
        assert board.new_board([("w", f)])["panels"][0]["profile"]["legend_loc"] == "outside"
    # just above vmax is outside too; inside the range, or without vmin/vmax, no legend_loc
    edge = calm.copy()
    edge[1, 0] = 1.2
    f = board.Film(profile(tmp_path, "edge", edge, vmin=-0.15, vmax=1.15))
    assert board.new_board([("e", f)])["panels"][0]["profile"]["legend_loc"] == "outside"
    f = board.Film(profile(tmp_path, "calm", calm, vmin=-0.15, vmax=1.15))
    assert "legend_loc" not in board.new_board([("c", f)])["panels"][0]["profile"]
    f = board.Film(profile(tmp_path, "nometa", wild))
    assert "legend_loc" not in board.new_board([("n", f)])["panels"][0]["profile"]
    # what new writes is a valid storyboard
    board.validate(board.new_board([("w", board.Film(tmp_path / "wild-float32" / "film"))]))


def test_r4_skill_text_names_the_round4_rules(capsys):
    assert main.main(["--print-skill"]) == 0
    text = " ".join(capsys.readouterr().out.split())
    assert "An unstable source needs a fixed `profile.ylim` and the legend outside" in text
    assert "`\"legend_loc\": \"outside\"` when profile.npy has values outside that range" in text
    assert "is not part of the film: it starts at the first frame with a value" in text
    assert "darker shade of the colour of the series" in text and "dashes that no series uses" in text
