"""GIF and WebM: `render -o film.gif|webm`, a finished run converted without rendering, the
checks in result.json, and what a failing or missing encoder leaves behind.

The renders need the engine python and ffmpeg; the size rules and the refusals need neither."""
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "simfilm_sources_formats", Path(__file__).resolve().parent / "simfilm_sources.py")
src = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = src
_spec.loader.exec_module(src)
main = src.load_main()
formats = sys.modules["simfilm.formats"]

HAVE_FFMPEG = bool(main.find_tool("ffmpeg") and main.find_tool("ffprobe"))
ENGINE_OK = bool(main.engine_python()) and Path(main.engine_python()).is_file()
HAVE_VP9 = HAVE_FFMPEG and formats.has_encoder(main.find_tool("ffmpeg"), formats.VP9_ENCODER)
needs_render = pytest.mark.skipif(not (ENGINE_OK and HAVE_FFMPEG), reason="engine python or ffmpeg missing")
needs_vp9 = pytest.mark.skipif(not HAVE_VP9, reason="ffmpeg has no libvpx-vp9")


# ── size rules and names, no ffmpeg ──────────────────────────────────────────

def test_the_ending_of_the_name_picks_the_format():
    assert [formats.format_of(n) for n in ("a.mp4", "a.GIF", "dir/b.WebM", "a.mov", "film", "a.gif.txt")] == \
        ["mp4", "gif", "webm", None, None, None]


@pytest.mark.parametrize("size, want", [
    ((1920, 1080), (720, 406)),        # 405 rounds up to the even 406
    ((1080, 1920), (406, 720)),        # a portrait film is not stretched to 720 x 1280
    ((854, 480), (720, 404)),
    ((1080, 1080), (720, 720)),
    ((640, 360), (640, 360)),          # inside the box: never enlarged
    ((720, 720), (720, 720)),
    ((1080, 1350), (576, 720)),
])
def test_gif_size_fits_the_box_with_even_sides(size, want):
    assert formats.gif_size(*size) == want
    assert all(v % 2 == 0 for v in formats.gif_size(*size))


def test_even_rounds_halves_up():
    assert [formats.even(n) for n in (404, 405, 406, 1, 0)] == [404, 406, 406, 2, 2]
    assert formats.even(405, 1) == 406 and formats.even(1080 * 720, 1920) == 406


def test_the_commands_are_the_planned_ones():
    first, second = formats.gif_commands("ffmpeg", "a.mp4", "p.png", "o.part", (720, 406))
    assert "fps=12,scale=720:406:flags=lanczos,palettegen=max_colors=128" in first
    assert first[first.index("-threads") + 1] == "2" and "-update" in first
    assert "[0]fps=12,scale=720:406:flags=lanczos[f];[f][1]paletteuse=dither=none:diff_mode=rectangle" in second
    assert second[second.index("-loop") + 1] == "0"
    webm = formats.webm_command("ffmpeg", "a.mp4", "o.part")
    for pair in (("-crf", "36"), ("-b:v", "0"), ("-deadline", "realtime"), ("-cpu-used", "6"),
                 ("-row-mt", "1"), ("-tile-columns", "2"), ("-pix_fmt", "yuv420p"), ("-c:v", "libvpx-vp9")):
        assert webm[webm.index(pair[0]) + 1] == pair[1], pair
    assert "-an" in webm


# ── a rendered draft (module scope: one render of 2 s per format) ────────────

def _board(tmp_path, seconds=2):
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    r = src.frames_film(tmp_path, k=5, unit_t="s")
    b = src.board_for([
        {"id": "r", "kind": "frames", "source": str(r), "rect": [0.0, 0.1, 0.4, 0.8]},
        {"id": "c", "kind": "curve", "source": str(r), "rect": [0.45, 0.1, 0.55, 0.8],
         "curve": {"y": "sigma_xx_GPa"}}], duration_s=seconds)
    path = tmp_path / "board.json"
    path.write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
    return path


def _probe(path):
    out = subprocess.run([main.find_tool("ffprobe"), "-v", "error", "-count_frames", "-select_streams", "v:0",
                          "-show_entries", "stream=width,height,nb_read_frames,codec_name:format=duration",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    data = json.loads(out)
    return data["streams"][0], float(data["format"]["duration"])


def _tree(root):
    """{relative path: sha256} of every file below root."""
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(Path(root).rglob("*")) if p.is_file()}


def _env(monkeypatch, runs):
    monkeypatch.setenv("SIMFILM_RUNS", str(runs))
    monkeypatch.setenv("SIMFILM_MIN_FREE_GB", "0")


@pytest.fixture(scope="module")
def drafts(tmp_path_factory):
    """One 2 s draft rendered with -o film.gif and one with -o film.webm."""
    base = tmp_path_factory.mktemp("formats")
    mp = pytest.MonkeyPatch()
    mp.setenv("SIMFILM_RUNS", str(base / "runs"))
    mp.setenv("SIMFILM_MIN_FREE_GB", "0")
    board_path = _board(base)
    out = {"base": base, "runs": base / "runs", "board": board_path, "gif": base / "out" / "film.gif"}
    out["gif_code"] = main.main(["render", str(board_path), "--draft", "-o", str(out["gif"]), "--np", "2"])
    out["gif_run"] = sorted((base / "runs").iterdir())[-1]
    if HAVE_VP9:
        out["webm"] = base / "out" / "film.webm"
        out["webm_code"] = main.main(["render", str(board_path), "--draft", "-o", str(out["webm"]),
                                      "--np", "2"])
        out["webm_run"] = sorted((base / "runs").iterdir())[-1]
    yield out
    mp.undo()


@needs_render
def test_a_draft_rendered_to_gif(drafts):
    assert drafts["gif_code"] == 0
    gif, run = drafts["gif"], drafts["gif_run"]
    assert gif.read_bytes()[:6] == b"GIF89a"
    st, dur = _probe(gif)
    assert (st["width"], st["height"]) == (720, 404) and int(st["nb_read_frames"]) == 24
    assert abs(dur - 2.0) <= 0.1
    assert (run / "film.mp4").is_file() and (run / "film.gif").read_bytes() == gif.read_bytes()
    result = json.loads((run / "result.json").read_text())
    assert result["checks_summary"] != "fail"
    assert result["outputs"]["video"] == "film.mp4" and result["outputs"]["gif"] == "film.gif"
    names = {c["name"]: c for c in result["checks"]}
    for name in ("gif_frames", "gif_duration_s", "gif_width", "gif_height", "gif_bytes"):
        assert names[name]["status"] in ("pass", "skip"), (name, names[name])
    assert names["gif_frames"]["value"] == 24 and names["gif_width"]["value"] == 720
    block = result["export"]
    assert block["format"] == "gif" and block["file"] == "film.gif" and block["from"] == "film.mp4"
    assert block["size"] == [720, 404] and block["fps"] == 12 and block["frames"] == 24
    assert block["settings"] == {"colors": 128, "dither": "none"} and block["bytes"] == gif.stat().st_size
    assert abs(block["duration_s"] - 2.0) <= 0.1 and block["seconds"] >= 0
    assert "check_specs" not in block and "export" not in {c["name"] for c in result["checks"]}
    assert not [p for p in run.iterdir() if p.name.endswith((".part", ".palette.png"))]


@needs_render
@needs_vp9
def test_a_draft_rendered_to_webm(drafts):
    assert drafts["webm_code"] == 0
    webm, run = drafts["webm"], drafts["webm_run"]
    st, dur = _probe(webm)
    mp4, _ = _probe(run / "film.mp4")
    assert st["codec_name"] == "vp9" and (st["width"], st["height"]) == (854, 480)
    assert int(st["nb_read_frames"]) == int(mp4["nb_read_frames"]) == 30
    assert abs(dur - 2.0) <= 0.1
    result = json.loads((run / "result.json").read_text())
    assert result["outputs"]["webm"] == "film.webm" and "gif" not in result["outputs"]
    assert result["export"]["settings"] == {"crf": 36, "deadline": "realtime", "cpu_used": 6}
    assert {c["name"] for c in result["checks"]} >= {"webm_frames", "webm_duration_s", "webm_width", "webm_height"}
    assert "gif_bytes" not in {c["name"] for c in result["checks"]}
    assert result["checks_summary"] != "fail"


@needs_render
@needs_vp9
def test_a_finished_run_is_converted_without_rendering(drafts, tmp_path, monkeypatch, capsys):
    _env(monkeypatch, drafts["runs"])
    before_dirs, before = sorted(p.name for p in drafts["runs"].iterdir()), _tree(drafts["runs"])
    # the finished draft run has 15 fps: its GIF still has the right length
    for target in ("a.gif", "b.WEBM"):
        out = tmp_path / target
        assert main.main(["render", "simfilm:last", "-o", str(out)]) == 0
        said = capsys.readouterr().out
        assert out.name in said and "MB" in said and drafts["webm_run"].name in said
    st, dur = _probe(tmp_path / "a.gif")
    assert int(st["nb_read_frames"]) == 24 and abs(dur - 2.0) <= 0.1
    assert _probe(tmp_path / "b.WEBM")[0]["codec_name"] == "vp9"
    # by run name and by folder; the old runs and every file in them are the same, no chunk, no new run
    assert main.main(["render", drafts["gif_run"].name, "-o", str(tmp_path / "c.gif")]) == 0
    assert main.main(["render", str(drafts["gif_run"]), "-o", str(tmp_path / "d.gif")]) == 0
    assert sorted(p.name for p in drafts["runs"].iterdir()) == before_dirs
    assert _tree(drafts["runs"]) == before
    assert (tmp_path / "c.gif").read_bytes()[:6] == b"GIF89a"
    assert not [p for p in tmp_path.iterdir() if p.name.endswith((".part", ".palette.png"))]
    # an existing target is replaced after the checks
    (tmp_path / "a.gif").write_bytes(b"old")
    assert main.main(["render", "simfilm:last", "-o", str(tmp_path / "a.gif")]) == 0
    assert (tmp_path / "a.gif").read_bytes()[:6] == b"GIF89a"
    capsys.readouterr()
    assert main.main(["render", "simfilm:last", "-o", str(tmp_path / "e.gif"), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["run"] == drafts["webm_run"].name and data["export"]["format"] == "gif"
    assert data["export"]["file"] == str(tmp_path / "e.gif")


@needs_render
def test_the_refusals_of_a_finished_run_exit_2(drafts, tmp_path, monkeypatch, capsys):
    _env(monkeypatch, drafts["runs"])
    run = drafts["gif_run"].name
    ask = lambda *a: (main.main(["render", *a]), capsys.readouterr().err)               # noqa: E731
    code, err = ask(run)
    assert code == 2 and "-o FILE.gif" in err
    code, err = ask(run, "-o", str(tmp_path))
    assert code == 2 and "needs a file name" in err
    code, err = ask(run, "--draft", "-o", str(tmp_path / "x.gif"))
    assert code == 2 and "--draft" in err
    for flag in ("--detach", "--np 2", "--name other", "--host local"):           # no effect on a conversion
        code, err = ask(run, *flag.split(), "-o", str(tmp_path / "x.gif"))
        assert code == 2 and flag.split()[0] + ":" in err and "leave" in err
        assert not (tmp_path / "x.gif").exists()
    code, err = ask(run, "-o", str(tmp_path / "x.mp4"))
    assert code == 2 and str(drafts["gif_run"] / "film.mp4") in err
    code, err = ask(run, "-o", str(tmp_path / "x.mov"))
    assert code == 2 and ".mp4, .gif or .webm" in err
    code, err = ask("simfilm:render-99", "-o", str(tmp_path / "x.gif"))
    assert code == 2 and "render-99" in err
    # a run that is not finished, and one that is not a render
    unfinished = drafts["runs"] / "render-77"
    shutil.copytree(drafts["gif_run"], unfinished)
    (unfinished / "STATUS").write_text("failed 143\n")
    code, err = ask("render-77", "-o", str(tmp_path / "x.gif"))
    assert code == 2 and "not finished" in err
    code, err = ask(str(unfinished), "-o", str(tmp_path / "x.gif"))          # the folder path, as the kit prints it
    assert code == 2 and "not finished" in err
    (unfinished / "result.json").unlink()                                   # a run that never collected
    code, err = ask(str(unfinished), "-o", str(tmp_path / "x.gif"))
    assert code == 2 and "not finished" in err
    other = drafts["runs"] / "preview-78"
    shutil.copytree(drafts["gif_run"], other)
    job = json.loads((other / "job.json").read_text())
    job["calculation"] = "preview"
    (other / "job.json").write_text(json.dumps(job))
    code, err = ask("preview-78", "-o", str(tmp_path / "x.gif"))
    assert code == 2 and "not a render run" in err
    # a typo is a storyboard name: the message of before, exit 1
    code, err = ask("bord.json", "-o", str(tmp_path / "x.gif"))
    assert code == 1 and "no such storyboard" in err
    assert not (tmp_path / "x.gif").exists()


def _wrapper(tmp_path, body):
    real = main.find_tool("ffmpeg")
    path = tmp_path / "ffmpeg-wrapper"
    path.write_text(f'#!/bin/sh\n{body.replace("REAL", real)}\nexec "{real}" "$@"\n')
    path.chmod(0o755)
    return str(path)


@needs_render
def test_a_missing_vp9_encoder_ends_a_webm_with_exit_2_and_doctor_says_so(drafts, tmp_path, monkeypatch, capsys):
    _env(monkeypatch, drafts["runs"])
    monkeypatch.setenv("SIMFILM_FFMPEG", _wrapper(tmp_path, '''case "$*" in *-encoders*) "REAL" "$@" | grep -v libvpx; exit 0;; esac'''))
    runs_before = sorted(p.name for p in drafts["runs"].iterdir())
    code = main.main(["render", str(drafts["board"]), "--draft", "-o", str(tmp_path / "x.webm")])
    err = capsys.readouterr().err
    assert code == 2 and "libvpx-vp9" in err and "needs the encoder" in err
    assert sorted(p.name for p in drafts["runs"].iterdir()) == runs_before        # before any run folder
    assert main.main(["render", "simfilm:last", "-o", str(tmp_path / "y.webm")]) == 2
    assert "libvpx-vp9" in capsys.readouterr().err
    code = main.main(["doctor", "--json"])
    report = json.loads(capsys.readouterr().out)
    assert report["ffmpeg"]["libvpx_vp9"] is False and report["ffmpeg"]["libx264"] is True
    # a missing optional encoder does not change the exit code
    ok_code = code
    monkeypatch.setenv("SIMFILM_FFMPEG", main.find_tool("ffmpeg") or "ffmpeg")
    assert main.main(["doctor"]) == ok_code
    assert "libvpx-vp9:" in capsys.readouterr().out


FAIL_SECOND_PASS = '''case "$*" in *paletteuse*) for last; do :; done; echo junk > "$last"; echo boom >&2; exit 1;; esac'''


@needs_render
def test_a_failing_conversion_keeps_the_mp4_and_an_older_target(drafts, tmp_path, monkeypatch, capsys):
    _env(monkeypatch, drafts["runs"])
    monkeypatch.setenv("SIMFILM_FFMPEG", _wrapper(tmp_path, FAIL_SECOND_PASS))
    before = _tree(drafts["runs"])
    target = tmp_path / "out" / "film.gif"
    target.parent.mkdir()
    target.write_bytes(b"older film")
    code = main.main(["render", "simfilm:last", "-o", str(target)])
    err = capsys.readouterr().err
    assert code == 1 and "boom" in err
    assert target.read_bytes() == b"older film"
    assert [p.name for p in target.parent.iterdir()] == ["film.gif"]                  # no temporary file
    assert _tree(drafts["runs"]) == before                                            # the MP4 and the run stay
    # a fresh render: the MP4 stays, the check `export` fails and names the command to try again
    fresh = tmp_path / "fresh.gif"
    code = main.main(["render", str(drafts["board"]), "--draft", "-o", str(fresh), "--np", "2"])
    out = capsys.readouterr().out
    run = sorted(drafts["runs"].iterdir())[-1]
    assert code == 3 and not fresh.exists()
    assert (run / "film.mp4").is_file() and not (run / "film.gif").exists()
    assert not [p for p in run.iterdir() if p.name.endswith((".part", ".palette.png"))]
    result = json.loads((run / "result.json").read_text())
    export = [c for c in result["checks"] if c["name"] == "export"]
    assert export and export[0]["status"] == "fail" and "film.mp4 is kept" in export[0]["note"]
    assert f"render {run.name} -o film.gif" in export[0]["note"] and "gif" not in result["outputs"]
    assert "boom" in export[0]["note"] and "export" not in result


@needs_render
def test_gif_bytes_warns_above_the_limit(drafts, tmp_path, monkeypatch, capsys):
    _env(monkeypatch, drafts["runs"])
    copy = drafts["runs"] / "render-90"
    shutil.copytree(drafts["gif_run"], copy)
    monkeypatch.setattr(formats, "GIF_WARN_BYTES", 1000)
    assert main.main(["collect", "render-90"]) == 0
    result = json.loads((copy / "result.json").read_text())
    warn = [c for c in result["checks"] if c["name"] == "gif_bytes"]
    assert warn and warn[0]["status"] == "warn" and "too large for most README pages" in warn[0]["note"]
    assert result["checks_summary"] == "warn"
    assert "warn  gif_bytes" in capsys.readouterr().out
    # the same limit on a conversion of a finished run
    assert main.main(["render", "render-90", "-o", str(tmp_path / "big.gif")]) == 0
    assert "too large for most README pages" in capsys.readouterr().out
    shutil.rmtree(copy)


def test_ctrl_c_leaves_no_temporary_file(tmp_path, monkeypatch):
    """The two temporary files are deleted when the conversion is interrupted."""
    if not HAVE_FFMPEG:
        pytest.skip("ffmpeg not installed")
    mp4 = tmp_path / "in.mp4"
    made = subprocess.run([main.find_tool("ffmpeg"), "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                           "testsrc=size=64x48:rate=15:duration=0.5", "-pix_fmt", "yuv420p", str(mp4)])
    if made.returncode:
        pytest.skip("ffmpeg cannot encode here")
    calls = []

    def interrupted(cmd):
        calls.append(cmd)
        if len(calls) == 2:
            Path(cmd[-1]).write_bytes(b"half")
            raise KeyboardInterrupt
        subprocess.run(cmd, check=True, capture_output=True)

    monkeypatch.setattr(formats, "_run", interrupted)
    out = tmp_path / "o"
    out.mkdir()
    with pytest.raises(KeyboardInterrupt):
        formats.convert(main.find_tool("ffmpeg"), main.find_tool("ffprobe"), mp4, "gif", out / "x.gif")
    assert list(out.iterdir()) == []


def test_sigterm_leaves_no_temporary_file(tmp_path):
    """A plain `kill` of a running conversion ends it and deletes both temporary files."""
    import time
    if not HAVE_FFMPEG:
        pytest.skip("ffmpeg not installed")
    mp4 = tmp_path / "in.mp4"
    made = subprocess.run([main.find_tool("ffmpeg"), "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                           "testsrc=size=64x48:rate=15:duration=0.5", "-pix_fmt", "yuv420p", str(mp4)])
    if made.returncode:
        pytest.skip("ffmpeg cannot encode here")
    slow = tmp_path / "slow-ffmpeg"                              # writes its output file, then waits
    slow.write_text('#!/bin/sh\nfor last; do :; done\necho half > "$last"\nexec sleep 30\n')
    slow.chmod(0o755)
    out = tmp_path / "o"
    out.mkdir()
    (out / "x.gif").write_bytes(b"older")
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import formats; "
            "formats.convert(sys.argv[2], sys.argv[3], sys.argv[4], 'gif', sys.argv[5])")
    proc = subprocess.Popen([sys.executable, "-c", code, str(Path(formats.__file__).parent), str(slow),
                             main.find_tool("ffprobe"), str(mp4), str(out / "x.gif")],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            if any(p.name.startswith(".x.gif.") for p in out.iterdir()):
                break
            time.sleep(0.1)
        else:
            pytest.fail("the conversion never started")
        proc.terminate()
        assert proc.wait(timeout=20) == 143
    finally:
        if proc.poll() is None:
            proc.kill()
    assert [p.name for p in out.iterdir()] == ["x.gif"] and (out / "x.gif").read_bytes() == b"older"
