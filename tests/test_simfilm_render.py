"""Composition, contact sheet, export-manim and renders.

The test process needs numpy (and matplotlib for the composition tests); the runs go
through simrun with the engine python. ffmpeg tests skip without ffmpeg; the 20 s final
render runs only with SIMFILM_SLOW=1.
"""
import importlib.util
import json
import re
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "simfilm_sources_render", Path(__file__).resolve().parent / "simfilm_sources.py")
src = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = src
_spec.loader.exec_module(src)
main = src.load_main()
board = src.load_board()

SLOW = os.environ.get("SIMFILM_SLOW") == "1"
HAVE_FFMPEG = bool(main.find_tool("ffmpeg") and main.find_tool("ffprobe"))
ENGINE_OK = bool(main.engine_python()) and Path(main.engine_python()).is_file()


@pytest.fixture
def runs(tmp_path, monkeypatch):
    monkeypatch.setenv("SIMFILM_RUNS", str(tmp_path / "runs"))
    monkeypatch.setenv("SIMFILM_MIN_FREE_GB", "0")
    return tmp_path / "runs"


def _film_module():
    pytest.importorskip("numpy")
    pytest.importorskip("matplotlib")
    pytest.importorskip("PIL")
    sys.path.insert(0, str(src.KIT_DIR))
    try:
        sys.modules.setdefault("board", board)       # film.py imports `board` as in a run folder
        spec = importlib.util.spec_from_file_location("simfilm_film_under_test", src.KIT_DIR / "film.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(src.KIT_DIR))
    return mod


# ── composition in the test process ─────────────────────────────────────────

def test_field_blend_and_frame_choice(tmp_path):
    film = _film_module()
    import numpy as np
    fdir = src.field_film(tmp_path, times=(0.0, 1.0, 3.0), values=(0.0, 10.0, 20.0))
    rdir = src.frames_film(tmp_path)          # t = 0, 10, 20, 30; red = 40 * frame
    b = board.validate(src.board_for([
        {"id": "f", "kind": "field", "source": "f", "rect": [0.0, 0.1, 0.5, 0.8],
         "field": {"interpolate": True}},
        {"id": "g", "kind": "field", "source": "f", "rect": [0.5, 0.1, 0.25, 0.8],
         "field": {"interpolate": False}},
        {"id": "r", "kind": "frames", "source": "r", "rect": [0.75, 0.1, 0.25, 0.8]}]))
    comp = film.Composer(b, (320, 180), film.load_sources({"f": fdir, "r": rdir}), (0.0, 30.0))
    blend, hold, frames = comp.panels
    # snapshots 10 at t=1 and 20 at t=3: tau = 2 is halfway, tau = 2.5 three quarters
    assert float(np.mean(blend.frame(2.0))) == pytest.approx(15.0)
    assert float(np.mean(blend.frame(2.5))) == pytest.approx(17.5)
    assert float(np.mean(blend.frame(0.5))) == pytest.approx(5.0)
    assert float(np.mean(blend.frame(99.0))) == pytest.approx(20.0)     # holds the last snapshot
    assert float(np.mean(hold.frame(2.9))) == pytest.approx(10.0)       # no blend: last <= tau
    rgb = comp.draw(19.99)
    assert rgb.shape == (180, 320, 3) and rgb.dtype == np.uint8
    assert frames.k == 1                                                 # t = 10 <= 19.99 < 20
    assert int(frames.im.get_array()[0, 0, 0]) == 40
    comp.draw(20.0)
    assert frames.k == 2 and int(frames.im.get_array()[0, 0, 0]) == 80
    assert frames.end_text.get_text() == ""
    comp.draw(31.0)
    assert frames.k == 3 and frames.end_text.get_text() == "end of run"


def test_curve_marker_follows_tau(tmp_path):
    film = _film_module()
    rdir = src.frames_film(tmp_path)          # curves.csv: strain 0..0.15, sigma = 0.3 * j, j = 80 * strain
    b = src.board_for([{"id": "c", "kind": "curve", "source": "r", "rect": [0.0, 0.1, 1.0, 0.8],
                        "curve": {"x": "strain", "y": "sigma_xx_GPa", "xscale": 100}}])
    b["sync"]["quantity"] = "strain"
    b = board.validate(b)
    comp = film.Composer(b, (320, 180), film.load_sources({"r": rdir}), (0.0, 0.15))
    panel = comp.panels[0]
    comp.draw(0.04375)                        # 3.5 rows of 0.0125: halfway between rows 3 and 4
    x, y = panel.series[0]["dot"].get_data()
    assert x[0] == pytest.approx(4.375) and y[0] == pytest.approx(0.3 * 3.5)
    xs, _ = panel.series[0]["line"].get_data()
    assert len(xs) == 5 and xs[-1] == pytest.approx(4.375)
    lo, hi = panel.ax.get_xlim()               # data 0..15 % plus 5 % on each side, fixed
    assert lo == pytest.approx(-0.75) and hi == pytest.approx(15.75)
    comp.draw(0.15)
    assert panel.ax.get_xlim() == (lo, hi)


def _row0_film(root, name, extent):
    """Field 8 x 8, row 0 is 1, all other rows 0; with or without extent in meta.json."""
    import numpy as np
    folder = Path(root) / name / "film"
    folder.mkdir(parents=True)
    data = np.zeros((2, 8, 8), np.float32)
    data[:, 0, :] = 1.0
    np.save(folder / "field.npy", data)
    (folder / "frames.csv").write_text("frame,t\n0,0\n1,1\n", encoding="utf-8")
    meta = {"version": 1, "kind": "field", "unit_t": "s", "cmap": "gray", "vmin": 0, "vmax": 1}
    if extent:
        meta.update(extent=[0, 10, 0, 10], unit_xy="µm")
    (folder / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return folder


@pytest.mark.parametrize("extent", [True, False])
def test_field_row0_is_drawn_at_the_bottom(tmp_path, extent):
    """Hand rule: row 0 = y0 sits at the bottom of the image, with and without extent."""
    film = _film_module()
    fdir = _row0_film(tmp_path, "f", extent)
    b = board.validate(src.board_for([{"id": "f", "kind": "field", "source": "f",
                                       "rect": [0.0, 0.1, 1.0, 0.8], "field": {"interpolate": False}}]))
    comp = film.Composer(b, (640, 360), film.load_sources({"f": fdir}), (0.0, 1.0))
    rgb = comp.draw(0.0)
    bb = comp.panels[0].ax.get_window_extent(comp.renderer)      # display pixels, origin bottom left
    h = rgb.shape[0]
    cx = int(round((bb.x0 + bb.x1) / 2))
    top = rgb[int(round(h - bb.y1)) + 3, cx]                       # just inside the top edge
    bottom = rgb[int(round(h - bb.y0)) - 4, cx]                    # just inside the bottom edge
    assert int(bottom.mean()) > 240 and int(top.mean()) < 15


def test_storyboard_text_is_plain_and_long_labels_fit(tmp_path):
    film = _film_module()
    fdir = src.field_film(tmp_path)
    long = "Konzentrationsprofil der Kupferdiffusion bei 900 °C, explizites Verfahren"
    b = board.validate(src.board_for([
        {"id": "a", "kind": "field", "source": "f", "rect": [0.0, 0.1, 0.33, 0.8],
         "label": "Preis $5 und \\frac{ $"},
        {"id": "b", "kind": "field", "source": "f", "rect": [0.34, 0.1, 0.2, 0.8], "label": long},
        {"id": "c", "kind": "text", "rect": [0.6, 0.1, 0.4, 0.8], "label": "5 $ bis 10 $",
         "text": {"body": "a $x^2$ b"}}],
        title="Kosten $a$ und $", footer="$", captions=[{"from": 0, "to": 9, "text": "$\\alpha"}]))
    comp = film.Composer(b, (1920, 1080), film.load_sources({"f": fdir}), (0.0, 3.0))
    comp.draw(1.0)                                     # mathtext would raise here
    a, bpanel, c = comp.panels
    assert a.label_text.get_text() == "Preis $5 und \\frac{ $"
    assert c.label_text.get_text() == "5 $ bis 10 $"
    # the long label is cut with an ellipsis and stays inside its panel; the end note
    # moves to a line below the label instead of running into it
    text = bpanel.label_text.get_text()
    assert text.endswith("…") and long.startswith(text[:-1].rstrip()) and len(text) > 12
    ext = bpanel.label_text.get_window_extent(comp.renderer)
    x0, _, w, _ = bpanel.box
    assert ext.x1 <= (x0 + w) * 1920 + 0.5
    comp.draw(3.5)                                     # past the end: the note is set
    note = bpanel.end_text.get_window_extent(comp.renderer)
    assert note.x1 <= (x0 + w) * 1920 + 0.5
    assert note.x0 >= ext.x1 or note.y1 <= ext.y0      # beside the label or below it
    assert bpanel.ax.get_window_extent(comp.renderer).y1 <= note.y0 + 1
    # a short label keeps the note beside it on the same line; both panels share the row,
    # so both get the band of the panel whose note needs a line of its own
    assert a.end_text.get_position()[1] > bpanel.end_text.get_position()[1]
    assert a.extra_top == bpanel.extra_top > 0


def test_sheet_layout_hand_values():
    film = _film_module()
    lay = film.sheet_layout(12, 320, 180)
    assert (lay["cols"], lay["rows"]) == (4, 3)
    assert (lay["width"], lay["height"]) == (4 * 320 + 5 * 8, 3 * (180 + 30) + 4 * 8)
    lay = film.sheet_layout(5, 100, 50)
    assert (lay["cols"], lay["rows"]) == (3, 2)


# ── runs through simrun ─────────────────────────────────────────────────────

needs_engine = pytest.mark.skipif(not ENGINE_OK, reason="engine python film-python not found")


def _three_panel_board(tmp_path, **top):
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    p = src.profile_film(tmp_path, k=5)                     # t 0..8
    f = src.field_film(tmp_path, times=(0.0, 4.0, 8.0))
    r = src.frames_film(tmp_path, k=5, unit_t="s")          # t 0..40, strain 0..0.2
    b = src.board_for([
        {"id": "p", "kind": "profile", "source": str(p), "rect": [0.0, 0.1, 0.33, 0.5],
         "profile": {"legend": ["Rechnung", "Referenz"]}},
        {"id": "f", "kind": "field", "source": str(f), "rect": [0.33, 0.1, 0.33, 0.5]},
        {"id": "r", "kind": "frames", "source": str(r), "rect": [0.66, 0.1, 0.34, 0.5]},
        {"id": "c", "kind": "curve", "source": str(r), "rect": [0.0, 0.6, 1.0, 0.3],
         "curve": {"y": "sigma_xx_GPa"}}], **top)
    b["sync"].update({"from": 0.0, "to": 8.0})
    path = tmp_path / "board.json"
    path.write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
    return path


@needs_engine
def test_preview_contact_sheet_size(tmp_path, runs, capsys):
    path = _three_panel_board(tmp_path)
    out = tmp_path / "sheet.png"
    assert main.main(["preview", str(path), "-o", str(out), "--n", "12", "--tile-width", "320"]) == 0
    # tile 320 x 180 (16:9), 4 x 3 tiles, 30 px label strip, 8 px gaps
    assert board.png_size(out) == (4 * 320 + 5 * 8, 3 * (180 + 30) + 4 * 8)
    run = sorted(runs.iterdir())[-1]
    moments = json.loads((run / "preview.json").read_text())["moments"]
    assert [m["frame"] for m in moments] == [round(i * 19 / 11) for i in range(12)]
    assert moments[0]["tau"] == 0.0 and moments[-1]["tau"] == pytest.approx(8.0)
    job = json.loads((run / "job.json").read_text())
    assert len(job["parents"]) == 3 and all(len(p["frames_csv_sha256"]) == 64 for p in job["parents"])


@needs_engine
def test_render_refuses_a_bad_storyboard(tmp_path, runs, capsys):
    path = _three_panel_board(tmp_path)
    b = json.loads(path.read_text())
    b["panels"][1]["rect"] = [0.2, 0.1, 0.33, 0.5]
    path.write_text(json.dumps(b))
    assert main.main(["preview", str(path), "-o", str(tmp_path / "s.png")]) == 1
    assert "panels[1].rect: panel 'f' overlaps panel 'p'" in capsys.readouterr().err
    assert not runs.exists() or not any(runs.iterdir())


@needs_engine
def test_export_manim_keys_ranges_and_t_slow(tmp_path, runs):
    np = pytest.importorskip("numpy")
    # values 0, 10, 20: one sign, so u maps affinely onto -0.6 .. 0.6
    f = src.field_film(tmp_path, times=(0.0, 1.0, 3.0), values=(0.0, 10.0, 20.0))
    out = tmp_path / "manim"
    assert main.main(["export-manim", str(f), "-o", str(out)]) == 0
    files = list(out.glob("*.npz"))
    assert [p.name for p in files] == ["field.npz"]
    d = np.load(files[0])
    assert sorted(d.files) == sorted(["t", "u", "t_slow", "curve_t", "curve_y", "solid"])
    assert d["u"].shape == (3, 4, 6) and d["solid"].shape == (4, 6) and d["solid"].dtype == bool
    assert float(d["u"].min()) == pytest.approx(-0.6) and float(d["u"].max()) == pytest.approx(0.6)
    assert float(d["u"][1].mean()) == pytest.approx(0.0)
    assert list(d["t_slow"]) == pytest.approx([1.05, 1.95])       # middle 30 % of 0..3
    t = d["t"]
    assert 0 < d["t_slow"][0] < d["t_slow"][1] < t[-1]
    assert list(d["curve_t"][:2]) == pytest.approx([0.0, 0.1]) and d["curve_y"][0] == pytest.approx(1.0)
    # row order: film row 0 is the bottom (y0), manim row 0 is the top, so the rows flip
    r0 = _row0_film(tmp_path, "rows", extent=True)
    mask = np.zeros((8, 8), bool)
    mask[0, :] = True                                               # film row 0 is solid
    np.save(r0 / "mask.npy", mask)
    assert main.main(["export-manim", str(r0), "-o", str(out)]) == 0
    m = np.load(out / "rows.npz")
    assert [float(v) for v in m["u"][0, :, 0]] == pytest.approx([-0.6] * 7 + [0.6])
    assert m["solid"][-1].all() and not m["solid"][:-1].any()
    # both signs: scaled about 0, so zero stays zero
    g = src.field_film(tmp_path, name="signed", values=(-2.0, 0.0, 1.0), curves=False)
    assert main.main(["export-manim", str(g), "-o", str(out), "--slow", "0.5", "2.0"]) == 0
    e = np.load(out / "signed.npz")
    assert [float(e["u"][k].mean()) for k in range(3)] == pytest.approx([-0.6, 0.0, 0.3])
    assert list(e["t_slow"]) == [0.5, 2.0]
    assert list(e["curve_y"]) == pytest.approx([-2.0, 0.0, 1.0])   # field mean without curves.csv


@needs_engine
def test_export_manim_refuses_other_kinds_and_bad_t_slow(tmp_path, runs, capsys):
    pytest.importorskip("numpy")
    p = src.profile_film(tmp_path)
    assert main.main(["export-manim", str(p), "-o", str(tmp_path / "m")]) == 1
    assert "kind 'field' only" in capsys.readouterr().err
    f = src.field_film(tmp_path, times=(0.0, 1.0, 3.0))
    assert main.main(["export-manim", str(f), "-o", str(tmp_path / "m"), "--slow", "1", "5"]) == 1
    assert "t_slow" in capsys.readouterr().err


def _probe(path):
    out = subprocess.run([main.find_tool("ffprobe"), "-v", "error", "-count_frames", "-select_streams",
                          "v:0", "-show_entries", "stream=width,height,nb_read_frames,r_frame_rate"
                          ":format=duration", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    data = json.loads(out)
    return data["streams"][0], float(data["format"]["duration"])


@needs_engine
@pytest.mark.skipif(not HAVE_FFMPEG, reason="ffmpeg/ffprobe not installed")
def test_render_2s_draft(tmp_path, runs, capsys):
    path = _three_panel_board(tmp_path, duration_s=2)
    out = tmp_path / "draft.mp4"
    assert main.main(["render", str(path), "--draft", "-o", str(out), "--np", "2"]) == 0
    st, dur = _probe(out)
    assert (st["width"], st["height"]) == (854, 480)
    assert int(st["nb_read_frames"]) == 30                          # 15 fps x 2 s
    assert st["r_frame_rate"] == "15/1"
    assert abs(dur - 2.0) <= 1 / 15
    result = json.loads((sorted(runs.iterdir())[-1] / "result.json").read_text())
    # 2 s over t 0..8: the profile shows 5 frames (2.5/s), the field 3 (1.5/s), the PNG
    # film 1 (its frames are 10 apart): three sparse-frame warnings, nothing fails
    assert result["checks_summary"] == "warn"
    warned = {c["name"]: c["value"] for c in result["checks"] if c["status"] == "warn"}
    assert warned == {"frames_per_s_p": 2.5, "frames_per_s_f": 1.5, "frames_per_s_r": 0.5}
    assert "warning: panel f: from 0 to 8 it shows 3 different source frames" in capsys.readouterr().out
    assert {c["name"] for c in result["checks"]} >= {"frames_written", "duration_s", "width", "height",
                                                      "fps", "sources_complete"}


@needs_engine
@pytest.mark.skipif(not HAVE_FFMPEG, reason="ffmpeg/ffprobe not installed")
def test_render_resumes_from_chunks(tmp_path, runs, monkeypatch):
    monkeypatch.setenv("SIMFILM_CHUNK_S", "0.3334")
    path = _three_panel_board(tmp_path, duration_s=1)     # 15 fps: chunks of 5 frames, 3 chunks
    assert main.main(["render", str(path), "--draft", "--np", "1"]) == 0
    run = sorted(runs.iterdir())[-1]
    before = {p.name: p.stat().st_mtime_ns for p in (run / "chunks").glob("*.mp4")}
    assert sorted(before) == ["chunk_000.mp4", "chunk_001.mp4", "chunk_002.mp4"]
    # pretend the run stopped after two chunks
    (run / "chunks" / "chunk_002.mp4").unlink()
    (run / "chunks" / "chunk_002.json").unlink()
    (run / "STATUS").write_text("failed 143\n")
    assert main.main(["resume", run.name]) == 0
    after = {p.name: p.stat().st_mtime_ns for p in (run / "chunks").glob("*.mp4")}
    assert after["chunk_000.mp4"] == before["chunk_000.mp4"]
    assert after["chunk_001.mp4"] == before["chunk_001.mp4"]
    st, _ = _probe(run / "film.mp4")
    assert int(st["nb_read_frames"]) == 15
    assert json.loads((run / "render.json").read_text())["chunks_resumed"] == 2


@needs_engine
@pytest.mark.skipif(not HAVE_FFMPEG, reason="ffmpeg/ffprobe not installed")
@pytest.mark.parametrize("workers", [2, 3])
def test_render_with_several_workers(tmp_path, runs, monkeypatch, workers):
    """Pool workers must build their own figure: a forked worker shared the parent's
    FreeType state and matplotlib 3.11 failed with "too many hints" or "invalid outline"."""
    monkeypatch.setenv("SIMFILM_CHUNK_S", "0.3334")
    path = _two_field_board(tmp_path)
    out = tmp_path / "multi.mp4"
    assert main.main(["render", str(path), "--draft", "--np", str(workers), "-o", str(out)]) == 0
    st, _ = _probe(out)
    assert int(st["nb_read_frames"]) == 60
    run = sorted(runs.iterdir())[-1]
    assert json.loads((run / "render.json").read_text())["workers"] == workers


def _two_field_board(tmp_path):
    pytest.importorskip("numpy")
    np = pytest.importorskip("numpy")
    a = src.field_film(tmp_path, name="fa", times=(0.0, 4.0, 8.0), shape=(32, 32))
    b2 = src.field_film(tmp_path, name="fb", times=(0.0, 4.0, 8.0), shape=(32, 32))
    rng = np.random.default_rng(1)
    for folder in (a, b2):                      # varying data, so the colour bar and ticks change
        np.save(folder / "field.npy", rng.normal(size=(3, 32, 32)).astype(np.float32))
    b = src.board_for([
        {"id": "a", "kind": "field", "source": str(a), "rect": [0.05, 0.1, 0.4, 0.5],
         "label": "Cahn-Hilliard, conserved order parameter c(x, y)"},
        {"id": "b", "kind": "field", "source": str(b2), "rect": [0.55, 0.1, 0.4, 0.5],
         "label": "Allen-Cahn, non-conserved order parameter phi(x, y)"},
        {"id": "c", "kind": "curve", "source": str(a), "rect": [0.0, 0.62, 1.0, 0.3],
         "curve": {"y": "L", "logy": True, "logx": False}}],
        title="Phase field with a long title, two models side by side", duration_s=4, lang="de")
    b["sync"].update({"from": 0.0, "to": 8.0})
    path = tmp_path / "board2.json"
    path.write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
    return path


@needs_engine
def test_worker_refuses_a_changed_source(tmp_path, runs):
    path = _three_panel_board(tmp_path, duration_s=1)
    _, sources, rng = main.load_storyboard(path)
    for rec in sources.values():
        rec.pop("film")
    params = {"_storyboard_src": str(path), "n": 2, "tile_width": 320, "tau": rng, "copy_to": None,
              "sources": main._source_params(sources), "_sources": sources}
    run = main.simrun.prepare(main.KIT, "preview", params)
    frames_csv = Path(json.loads(path.read_text())["panels"][0]["source"]) / "frames.csv"
    frames_csv.write_text(frames_csv.read_text().replace("8.0", "8.5"))
    assert main.simrun.execute(run) != 0
    assert "changed since this render was prepared" in (run / "run.out").read_text()


@pytest.mark.skipif(not SLOW, reason="slow: set SIMFILM_SLOW=1")
@needs_engine
@pytest.mark.skipif(not HAVE_FFMPEG, reason="ffmpeg/ffprobe not installed")
def test_slow_final_20s_three_kinds(tmp_path, runs):
    """20 s final film, 1920 x 1080 at 30 fps, profile + field + frames + curve."""
    film_runs = tmp_path / "demo"
    sys.path.insert(0, str(src.KIT_DIR))
    try:
        spec = importlib.util.spec_from_file_location("simfilm_demo_under_test", src.KIT_DIR / "demo.py")
        demo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(demo)
    finally:
        sys.path.remove(str(src.KIT_DIR))
    dirs = demo.write_all(film_runs)
    path = tmp_path / "board.json"
    assert main.main(["new", str(dirs["diffusion"]), str(dirs["coarsening"]), str(dirs["tensile"]),
                      "-o", str(path), "--sync", "t", "--mixed-units"]) == 0
    t0 = time.time()
    out = tmp_path / "final.mp4"
    assert main.main(["render", str(path), "-o", str(out), "--np", "4"]) == 0
    seconds = time.time() - t0
    st, dur = _probe(out)
    assert (st["width"], st["height"]) == (1920, 1080)
    assert int(st["nb_read_frames"]) == 600 and st["r_frame_rate"] == "30/1"
    assert abs(dur - 20.0) <= 1 / 30
    result = json.loads((sorted(runs.iterdir())[-1] / "result.json").read_text())
    # the demo sources are filmed sparsely: only the frames-per-second warnings may show
    assert result["checks_summary"] in ("pass", "warn")
    assert all(c["status"] == "pass" or (c["status"] == "warn" and c["name"].startswith("frames_per_s_"))
               for c in result["checks"]), result["checks"]
    print(f"\nfinal 20 s render: {seconds:.1f} s wall, {result['render']}")
    assert seconds < 180


@pytest.mark.skipif(not SLOW, reason="slow: set SIMFILM_SLOW=1")
@needs_engine
@pytest.mark.skipif(not HAVE_FFMPEG, reason="ffmpeg/ffprobe not installed")
def test_slow_skill_commands_run_literally(tmp_path, monkeypatch):
    """Every command line in the skill text, run as written through sh."""
    monkeypatch.setenv("SIMFILM_RUNS", str(tmp_path / "runs"))
    monkeypatch.setenv("SIMFILM_MIN_FREE_GB", "0")
    shim = tmp_path / "bin" / main.CMD                    # the command works without an install
    shim.parent.mkdir()
    shim.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{src.KIT_DIR / "main.py"}" "$@"\n')
    shim.chmod(0o755)
    monkeypatch.setenv("PATH", f"{shim.parent}{os.pathsep}{os.environ['PATH']}")
    lines = [ln for ln in main.SKILL_MD_CONTENT.splitlines() if ln.startswith(main.CMD + " ")]
    assert len(lines) >= 9
    for line in lines:
        cmd = re.split(r"\s+#\s", line)[0].strip()
        proc = subprocess.run(["sh", "-c", cmd], cwd=tmp_path, capture_output=True, text=True, timeout=600)
        assert proc.returncode == 0, f"{cmd}\n{proc.stdout[-2000:]}\n{proc.stderr[-2000:]}"
    assert (tmp_path / "demo.mp4").is_file() and (tmp_path / "manim-data" / "coarsening.npz").is_file()
