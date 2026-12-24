"""import-video: a synthetic slow-motion clip (a white dot moving 2 px per frame, encoded at
30 fps, declared as 240 fps capture) becomes a film/ folder on the real time scale.
Skips without ffmpeg/ffprobe or without the libx264 encoder."""
import csv
import importlib.util
import json
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "simfilm_sources_import_video", Path(__file__).resolve().parent / "simfilm_sources.py")
src = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = src
_spec.loader.exec_module(src)
main = src.load_main()

FFMPEG, FFPROBE = main.find_tool("ffmpeg"), main.find_tool("ffprobe")
FPS = 240            # declared capture rate
N = 48               # frames in the clip
STEP = 2             # dot moves 2 px per frame: 480 px/s in real time
W, H, DOT, Y = 128, 32, 8, 12


def _has_x264() -> bool:
    if not (FFMPEG and FFPROBE):
        return False
    out = subprocess.run([FFMPEG, "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    return " libx264 " in out


pytestmark = pytest.mark.skipif(not _has_x264(), reason="ffmpeg/ffprobe with libx264 not installed")


def _encode(path: Path, setpts=None) -> Path:
    """The dot clip, lossless, 30 fps in the container. setpts gives other timestamps."""
    graph = (f"color=c=black:s={W}x{H}:r=30:d={N / 30}[b];color=c=white:s={DOT}x{DOT}:r=30:d={N / 30}[d];"
             f"[b][d]overlay=x={STEP}*n:y={Y}:shortest=1")
    if setpts:
        graph += f",setpts='{setpts}'"
    subprocess.run([FFMPEG, "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", graph,
                    "-fps_mode", "passthrough", "-c:v", "libx264", "-qp", "0", "-pix_fmt", "yuv420p",
                    str(path)], check=True)
    return path


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    return _encode(tmp_path_factory.mktemp("clip") / "drop.mp4")


@pytest.fixture(scope="module")
def ref(clip):
    """Dot position per frame of the clip: STEP px per frame (ffmpeg's overlay may start at x = STEP)."""
    xs = _dot_x(clip)
    assert len(xs) == N and xs == [xs[0] + STEP * n for n in range(N)]
    return xs


@pytest.fixture(autouse=True)
def runs(tmp_path, monkeypatch):
    monkeypatch.setenv("SIMFILM_RUNS", str(tmp_path / "runs"))
    monkeypatch.setenv("SIMFILM_MIN_FREE_GB", "0")


def _rows(run: Path) -> list:
    with open(run / "film" / "frames.csv", newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _dot_x(film: Path, size=(W, H)) -> list:
    """Left edge of the dot in each frame_*.png of a film folder, or in each frame of a video
    file (None when it is outside), read with ffmpeg."""
    inp = (["-fps_mode", "passthrough"] if film.is_file() else [])
    first = [] if film.is_file() else ["-start_number", "0"]
    path = film if film.is_file() else film / "frame_%05d.png"
    raw = subprocess.run([FFMPEG, "-v", "error", *first, "-i", str(path), *inp,
                          "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    w, h = size
    out = []
    for k in range(len(raw) // (w * h)):
        frame = raw[k * w * h:(k + 1) * w * h]
        cols = [x for x in range(w) if any(frame[y * w + x] > 128 for y in range(h))]
        out.append(min(cols) if cols else None)
    return out


def _run(argv, capsys):
    code = main.main(["import-video", *map(str, argv)])
    cap = capsys.readouterr()
    return code, cap.out, cap.err


def test_capture_fps_sets_the_real_time_of_every_frame(clip, ref, tmp_path, capsys):
    run = tmp_path / "drop-1"
    code, out, err = _run([clip, "--capture-fps", FPS, "-o", run], capsys)
    assert code == 0, err
    rows = _rows(run)
    assert [int(r["source_frame"]) for r in rows] == list(range(N))
    for r in rows:
        assert float(r["t"]) == pytest.approx(int(r["source_frame"]) / FPS, abs=1e-9)
    xs = _dot_x(run / "film")
    assert xs == ref                                   # no frame dropped or doubled
    speed = (xs[-1] - xs[0]) / (float(rows[-1]["t"]) - float(rows[0]["t"]))
    assert speed == pytest.approx(STEP * FPS)          # 480 px/s, not 60 px/s
    meta = json.loads((run / "film" / "meta.json").read_text())
    assert meta["kind"] == "frames" and meta["unit_t"] == "s" and meta["sync_default"] == "t"
    result = json.loads((run / "result.json").read_text())
    assert result["outputs"] == {"film_dir": "film"} and result["checks_summary"] == "pass"
    v = result["video"]
    assert v["source"] == "drop.mp4" and v["container_fps"] == pytest.approx(30)
    assert v["frames_in_file"] == N and v["capture_fps"] == FPS
    # it chains like a kit run: --from, a source spec, info
    assert (run / "STATUS").read_text().strip() == "done"
    assert main.simrun.resolve_run(str(run), "other-kit") == ("simfilm", run.resolve())
    assert main.resolve_source(str(run))["film_dir"] == str((run / "film").resolve())
    assert main.main(["info", str(run)]) == 0
    assert main.main(["collect", str(run)]) == 0


def test_start_end_every_keep_the_real_time(clip, ref, tmp_path, capsys):
    run = tmp_path / "part"
    code, _, err = _run([clip, "--capture-fps", FPS, "--start", 0.02, "--end", 0.1, "--every", 3,
                         "-o", run], capsys)
    assert code == 0, err
    rows = _rows(run)
    kept = list(range(5, 25, 3))                       # ceil(0.02 * 240) = 5 .. floor(0.1 * 240) = 24
    assert [int(r["source_frame"]) for r in rows] == kept
    assert [int(r["frame"]) for r in rows] == list(range(len(kept)))
    assert [float(r["t"]) for r in rows] == pytest.approx([n / FPS for n in kept])
    assert _dot_x(run / "film") == [ref[n] for n in kept]


def test_t0_and_t0_frame_shift_t(clip, tmp_path, capsys):
    a, b = tmp_path / "a", tmp_path / "b"
    assert _run([clip, "--capture-fps", FPS, "--t0", 0.05, "-o", a], capsys)[0] == 0
    assert _run([clip, "--capture-fps", FPS, "--t0-frame", 12, "-o", b], capsys)[0] == 0
    ta = [float(r["t"]) for r in _rows(a)]
    tb = [float(r["t"]) for r in _rows(b)]
    assert ta == pytest.approx([n / FPS - 0.05 for n in range(N)])
    assert tb == pytest.approx(ta) and tb[12] == 0.0 and tb[0] < 0
    result = json.loads((b / "result.json").read_text())
    assert result["video"]["t0_frame"] == 12 and result["video"]["t0"] == pytest.approx(0.05)


def test_crop(clip, ref, tmp_path, capsys):
    run = tmp_path / "crop"
    code, _, err = _run([clip, "--capture-fps", FPS, "--crop", "64:16:10:8", "-o", run], capsys)
    assert code == 0, err
    assert main.board.png_size(run / "film" / "frame_00000.png") == (64, 16)
    xs = _dot_x(run / "film", size=(64, 16))
    assert xs[5:25] == [ref[n] - 10 for n in range(5, 25)]


def test_odd_crop(clip, ref, tmp_path, capsys):
    run = tmp_path / "oddcrop"
    code, _, err = _run([clip, "--capture-fps", FPS, "--crop", "51:17:3:5", "-o", run], capsys)
    assert code == 0, err
    assert main.board.png_size(run / "film" / "frame_00000.png") == (51, 17)
    xs = _dot_x(run / "film", size=(51, 17))
    assert xs[5:20] == [ref[n] - 3 for n in range(5, 20)]


def test_curves_get_the_same_t0(clip, tmp_path, capsys):
    track = tmp_path / "track.csv"
    track.write_text("t,x_px,v_px_s\n0,0,480\n0.05,24.0,480\n0.1,48.00,\n")
    run = tmp_path / "cur"
    code, _, err = _run([clip, "--capture-fps", FPS, "--t0-frame", 12, "--curves", track, "-o", run], capsys)
    assert code == 0, err
    lines = (run / "film" / "curves.csv").read_text().splitlines()
    assert lines == ["t,x_px,v_px_s", "-0.05,0,480", "0,24.0,480", "0.05,48.00,"]
    info = main.board.Film(run / "film").info()
    assert info["curves"]["columns"]["v_px_s"]["empty"] == 1


def test_film_clock_curves_are_not_shifted(clip, tmp_path, capsys):
    track = tmp_path / "track.csv"
    track.write_text("t,x_px,v_px_s\n-0.05,0,480\n0,24.0,480\n0.05,48.00,\n")
    run = tmp_path / "cur"
    code, _, err = _run([clip, "--capture-fps", FPS, "--t0-frame", 12, "--curves", track,
                         "--film-clock-curves", "-o", run], capsys)
    assert code == 0, err
    assert (run / "film" / "curves.csv").read_text().splitlines() == \
        ["t,x_px,v_px_s", "-0.05,0,480", "0,24.0,480", "0.05,48.00,"]
    assert _rows(run)[12]["t"] == "0"
    assert json.loads((run / "result.json").read_text())["video"]["film_clock_curves"] is True
    code, _, err = _run([clip, "--capture-fps", FPS, "--film-clock-curves", "-o", tmp_path / "r2"], capsys)
    assert code == 2 and "--film-clock-curves: needs --curves" in err
    assert not (tmp_path / "r2").exists()


def test_curve_stays_an_abbreviation_of_curves(clip, tmp_path, capsys):
    track = tmp_path / "track.csv"
    track.write_text("t,x_px\n0.05,24.0\n")
    run = tmp_path / "abbr"
    code, _, err = _run([clip, "--capture-fps", FPS, "--t0-frame", 12, "--curve", track, "-o", run], capsys)
    assert code == 0, err
    assert (run / "film" / "curves.csv").read_text().splitlines() == ["t,x_px", "0,24.0"]
    assert "film_clock_curves" not in json.loads((run / "result.json").read_text())["video"]


@pytest.mark.parametrize("text, needle", [
    ("x,t\n0,1\n", "first column must be named t"),
    ("t,x\n0,1\n0.2,2\n0.1,3\n", "line 4: t decreases"),
    ("# export\n\nt,x\n0,1\n0.3,2\n0.2,3\n", "line 6: t decreases"),
    ("t,x\n0,1\nabc,2\n", "line 3: t 'abc' is not a number"),
    ("t,x\n0,1,2\n", "line 2 has 3 cells"),
])
def test_bad_curves_are_refused(clip, tmp_path, capsys, text, needle):
    track = tmp_path / "track.csv"
    track.write_text(text)
    code, _, err = _run([clip, "--capture-fps", FPS, "--curves", track, "-o", tmp_path / "r"], capsys)
    assert code == 2 and "--curves" in err and needle in err
    assert not (tmp_path / "r").exists()


@pytest.mark.parametrize("extra, needle", [
    (["--capture-fps", "0"], "--capture-fps"),
    (["--capture-fps", FPS, "--start", "0.1", "--end", "0.05"], "--end 0.05: must be after --start"),
    (["--capture-fps", FPS, "--end", "1"], "--end 1: the last frame of the file is at 0.195833 s"),
    (["--capture-fps", FPS, "--start", "0.5"], "--start 0.5"),
    (["--capture-fps", FPS, "--every", "0"], "--every 0"),
    (["--capture-fps", FPS, "--t0-frame", "48"], "--t0-frame 48: the file has frames 0 to 47"),
    (["--capture-fps", FPS, "--crop", "64x16"], "--crop 64x16: give W:H:X:Y"),
    (["--capture-fps", FPS, "--crop", "64:16:70:0"], "--crop 64:16:70:0: the picture is 128 x 32"),
])
def test_bad_options_exit_2_and_name_the_option(clip, tmp_path, capsys, extra, needle):
    code, _, err = _run([clip, *extra, "-o", tmp_path / "r"], capsys)
    assert code == 2 and needle in err, err
    assert not (tmp_path / "r").exists()


def test_refusals(clip, tmp_path, capsys, monkeypatch):
    with pytest.raises(SystemExit) as exc:                 # argparse: the two t0 options exclude each other
        main.main(["import-video", str(clip), "--capture-fps", "240", "--t0", "0", "--t0-frame", "1",
                   "-o", str(tmp_path / "r")])
    assert exc.value.code == 2 and "not allowed with argument --t0" in capsys.readouterr().err
    code, _, err = _run([tmp_path / "none.mp4", "--capture-fps", FPS, "-o", tmp_path / "r"], capsys)
    assert code == 2 and "IN " in err and "no such file" in err
    # a non-empty RUN_DIR needs --force; --force keeps foreign files
    run = tmp_path / "full"
    run.mkdir()
    (run / "notes.txt").write_text("mine")
    code, _, err = _run([clip, "--capture-fps", FPS, "-o", run], capsys)
    assert code == 2 and "-o " in err and "--force" in err and not (run / "film").exists()
    assert _run([clip, "--capture-fps", FPS, "--end", "0.05", "-o", run, "--force"], capsys)[0] == 0
    assert _run([clip, "--capture-fps", FPS, "--every", "2", "-o", run, "--force"], capsys)[0] == 0
    assert len(_rows(run)) == N // 2 and (run / "notes.txt").read_text() == "mine"
    # synced folder, as for every simrun run folder
    synced = tmp_path / "sync"
    (synced / ".stfolder").mkdir(parents=True)
    code, _, err = _run([clip, "--capture-fps", FPS, "-o", synced / "r"], capsys)
    assert code == 2 and "synced folder" in err and not (synced / "r").exists()
    # no ffmpeg: says so, writes nothing
    monkeypatch.setattr(main, "find_tool", lambda name: None)
    code, _, err = _run([clip, "--capture-fps", FPS, "-o", tmp_path / "r2"], capsys)
    assert code == 1 and "needs ffmpeg and ffprobe" in err and not (tmp_path / "r2").exists()


def test_broken_tool_overrides_give_a_message(clip, tmp_path, capsys, monkeypatch):
    for var, other in (("SIMFILM_FFMPEG", "SIMFILM_FFPROBE"), ("SIMFILM_FFPROBE", "SIMFILM_FFMPEG")):
        monkeypatch.setenv(var, str(tmp_path / "nowhere"))
        monkeypatch.delenv(other, raising=False)
        run = tmp_path / ("r_" + var)
        code, _, err = _run([clip, "--capture-fps", FPS, "-o", run], capsys)
        assert code == 1 and "needs ffmpeg and ffprobe" in err and "SIMFILM_FFMPEG" in err
        assert "Traceback" not in err and not run.exists()
        monkeypatch.delenv(var)
    # an executable that fails
    monkeypatch.setenv("SIMFILM_FFMPEG", "/bin/false")
    run = tmp_path / "r_false"
    code, _, err = _run([clip, "--capture-fps", FPS, "-o", run], capsys)
    assert code == 1 and "ffmpeg" in err and "failed" in err and "Traceback" not in err and not run.exists()


def test_variable_frame_rate_neither_drops_nor_doubles(ref, tmp_path, capsys):
    """Frames 20 and later are 0.5 s late in the container; a CFR decode would double frames."""
    vfr = _encode(tmp_path / "vfr.mp4", setpts="if(lt(N,20),N,N+15)/30/TB")
    pts = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "frame=pts_time", "-of", "csv=p=0", str(vfr)],
                         capture_output=True, text=True, check=True).stdout.split()
    assert float(pts[20]) - float(pts[19]) == pytest.approx(16 / 30, abs=1e-3)
    run = tmp_path / "vfr"
    code, _, err = _run([vfr, "--capture-fps", FPS, "-o", run], capsys)
    assert code == 0, err
    rows = _rows(run)
    assert len(rows) == N
    assert [float(r["t"]) for r in rows] == pytest.approx([n / FPS for n in range(N)])
    assert _dot_x(run / "film") == ref


def test_skill_examples_parse():
    lines = [ln.strip() for ln in main.SKILL_MD_CONTENT.splitlines()
             if ln.strip().startswith(main.CMD + " import-video ")]
    assert len(lines) == 2
    parser = main.build_parser()
    for line in lines:
        args = parser.parse_args(shlex.split(line)[1:])
        assert args.command == "import-video" and args.capture_fps == 240
