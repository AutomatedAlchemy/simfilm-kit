"""main.py: the advertise guard, the skill text, source specs, info. Standard library only
(the info test writes a PNG film with Pillow and skips without it)."""
import importlib.util
import json
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "simfilm_sources_main", Path(__file__).resolve().parent / "simfilm_sources.py")
src = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = src
_spec.loader.exec_module(src)
main = src.load_main()


def test_advertise_is_fast_and_light():
    t0 = time.time()
    proc = subprocess.run([sys.executable, "-X", "importtime", str(src.KIT_DIR / "main.py"), "--advertise"],
                          capture_output=True, text=True, timeout=10)
    assert time.time() - t0 < 5
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    assert len(data) == 1
    entry = data[0]
    assert entry["alias"] == entry["skill_name"] == entry["name"] == "simfilm-kit"
    assert entry["replaces"] == ["simfilm"]
    assert entry["capability"] == "animate" and entry["tags"] == ["CLI"]
    assert entry["skill_status"] in ("absent", "current", "stale")
    imported = proc.stderr
    for heavy in ("numpy", "matplotlib", "simfilm.simrun", "argparse"):
        assert f" {heavy}\n" not in imported and f"| {heavy}\n" not in imported, heavy


def test_print_skill_shows_the_alias_and_no_interpreter_path(capsys):
    assert main.main(["--print-skill"]) == 0
    text = capsys.readouterr().out
    assert text.startswith("---\nname: simfilm-kit\n")
    assert "\nsimfilm-kit doctor " in text
    assert str(src.KIT_DIR) not in text and "/home/" not in text and "bin/python" not in text
    assert "{CMD}" not in text and "Kontaktbogen" in text


def skill_commands():
    out = []
    for line in main.SKILL_MD_CONTENT.splitlines():
        if line.startswith(main.CMD + " "):
            out.append(re.split(r"\s+#\s", line[len(main.CMD) + 1:])[0].strip())
    return out


def test_skill_commands_parse():
    cmds = skill_commands()
    assert {c.split()[0] for c in cmds} >= {"doctor", "demo", "info", "new", "preview", "render",
                                            "export-manim", "runs"}
    parser = main.build_parser()
    for cmd in cmds:
        args = parser.parse_args(shlex.split(cmd))
        assert args.command == shlex.split(cmd)[0]


def test_run_commands_exist():
    parser = main.build_parser()
    for cmd in (["status"], ["wait", "x"], ["cancel", "x"], ["resume", "x"], ["collect", "x"], ["runs"]):
        assert parser.parse_args(cmd).command == cmd[0]


def _fake_run(root: Path, kit: str, name: str, film_rel="film") -> Path:
    run = root / name
    run.mkdir(parents=True)
    (run / "job.json").write_text(json.dumps({"kit": kit, "calculation": "x", "run": name,
                                              "created": "2026-11-13T10:00:00"}))
    (run / "STATUS").write_text("done\n")
    (run / "result.json").write_text(json.dumps({"checks_summary": "pass",
                                                 "outputs": {"film_dir": film_rel}}))
    return run


def test_source_specs_resolve(tmp_path, monkeypatch):
    pytest.importorskip("PIL")
    root = tmp_path / "other-runs"
    monkeypatch.setenv("OTHER_KIT_RUNS", str(root))
    run = _fake_run(root, "other-kit", "zug-1", film_rel="render/film")
    src.frames_film(run, name="render")
    rec = main.resolve_source("other-kit:zug-1")
    assert rec["spec"] == "other-kit:zug-1"
    assert rec["film_dir"] == str((run / "render" / "film").resolve())
    assert rec["run_dir"] == str(run.resolve()) and rec["kit"] == "other-kit"
    assert rec["frames_csv_sha256"] == main.sha256_file(run / "render" / "film" / "frames.csv")
    # last resolves to the concrete name; /SUB picks a folder
    assert main.resolve_source("other-kit:last/render")["spec"] == "other-kit:zug-1/render"
    # a film folder path and a run folder path
    assert main.resolve_source(str(run / "render" / "film"))["run_dir"] == str(run.resolve())
    assert main.resolve_source(str(run))["film_dir"] == rec["film_dir"]
    with pytest.raises(main.BoardError, match="no such folder"):
        main.resolve_source(str(tmp_path / "nothing"))


def test_several_film_folders_must_be_named(tmp_path):
    pytest.importorskip("numpy")
    src.field_film(tmp_path, "one")
    src.field_film(tmp_path, "two")
    with pytest.raises(main.BoardError, match="several film folders"):
        main.resolve_source(str(tmp_path))


def test_info(tmp_path, capsys):
    pytest.importorskip("PIL")
    folder = src.frames_film(tmp_path)
    assert main.main(["info", str(folder), "--json"]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["kind"] == "frames" and info["frames"] == 4 and info["size"] == [40, 30]
    assert info["columns"]["strain"] == {"min": 0.0, "max": pytest.approx(0.15), "label": "Dehnung",
                                         "unit": ""}
    assert info["curves"]["columns"]["sigma_xx_GPa"]["max"] == pytest.approx(3.6)
    (folder / "frame_00002.png").unlink()
    assert main.main(["info", str(folder)]) == 1
    assert "frame_00002.png is missing" in capsys.readouterr().out


def test_render_without_ffmpeg_says_so(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(main, "find_tool", lambda name: None)
    assert main.main(["render", str(tmp_path / "b.json")]) == 1
    assert "ffmpeg and ffprobe are needed" in capsys.readouterr().err


def test_runs_root_in_a_synced_folder_is_refused(tmp_path, monkeypatch, capsys):
    synced = tmp_path / "sync"
    (synced / ".stfolder").mkdir(parents=True)
    monkeypatch.setenv("SIMFILM_RUNS", str(synced / "runs"))
    assert main.main(["demo"]) == 1
    assert "synced folder" in capsys.readouterr().err
    assert not (synced / "runs").exists()


# ── -o targets, copy errors, help text, render checks ──────────────────────

def test_output_target_is_checked_before_a_run(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SIMFILM_RUNS", str(tmp_path / "runs"))
    afile = tmp_path / "afile"
    afile.write_text("x")
    with pytest.raises(main.BoardError, match="cannot be made|cannot be written"):
        main.check_target("/proc/nope/x.png", "file")
    with pytest.raises(main.BoardError, match="is a file; export-manim needs a folder"):
        main.check_target(str(afile), "dir")
    with pytest.raises(main.BoardError, match="is a file, so"):
        main.check_target(str(afile / "sub" / "x.png"), "file")
    assert main.check_target(str(tmp_path / "new" / "deeper" / "x.png"), "file") == \
        str((tmp_path / "new" / "deeper" / "x.png").resolve())
    assert main.check_target(None, "file") is None
    # the command refuses before any run folder exists (no engine needed for this)
    assert main.main(["preview", str(tmp_path / "b.json"), "-o", "/proc/nope/x.png"]) == 1
    assert "-o /proc/nope/x.png" in capsys.readouterr().err
    assert not (tmp_path / "runs").exists()


@pytest.mark.parametrize("command, bad, good", [
    ("render", ["film.gif", "film", "film.mp4.txt", "film.webm"], ["film.mp4", "FILM.MP4", "Film.Mp4", ".mp4"]),
    ("preview", ["sheet.jpg", "sheet", "sheet.png.bak"], ["sheet.png", "SHEET.PNG", ".png"]),
    ("new", ["board.txt", "board", "board.yaml"], ["board.json", "BOARD.JSON", ".json"]),
])
def test_output_ending_must_match_the_content(command, bad, good, tmp_path, capsys):
    for name in bad:
        assert main.main([command, str(tmp_path / "b.json"), "-o", str(tmp_path / name)]) == 2
        err = capsys.readouterr().err
        assert f"-o {tmp_path / name}" in err and "must end in" in err
        assert not (tmp_path / name).exists() and not (tmp_path / "runs").exists()
    for name in good:
        assert main.output_ending_problem(command, str(tmp_path / name)) is None
    assert main.output_ending_problem(command, str(tmp_path)) is None   # an existing folder
    assert main.output_ending_problem(command, None) is None
    assert main.output_ending_problem("export-manim", "folder.gif") is None


def test_render_gif_message_gives_a_working_command(tmp_path, capsys):
    assert main.main(["render", str(tmp_path / "b.json"), "-o", str(tmp_path / "film.gif")]) == 2
    err = capsys.readouterr().err
    assert "render writes an MP4" in err and main.GIF_COMMAND in err
    ffmpeg = main.find_tool("ffmpeg")
    if not ffmpeg:
        pytest.skip("ffmpeg not installed")
    mp4 = tmp_path / "film.mp4"
    made = subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                           "testsrc=size=64x48:rate=15:duration=0.5", "-pix_fmt", "yuv420p", str(mp4)])
    if made.returncode:
        pytest.skip("ffmpeg cannot encode MPEG-4 here")
    command = shlex.split(main.GIF_COMMAND)
    command[0] = ffmpeg
    done = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert (tmp_path / "film.gif").read_bytes()[:6] == b"GIF89a"


def test_copy_error_is_recorded_not_raised(tmp_path, capsys):
    run = tmp_path / "preview-1"
    run.mkdir()
    (run / "sheet.png").write_bytes(b"png")
    afile = tmp_path / "afile"
    afile.write_text("x")
    job = {"calculation": "preview", "params": {"copy_to": str(afile / "x.png")}}
    result = main._post_collect(run, job, {"outputs": {"sheet": "sheet.png"}})
    assert "copy_error" in result and "copied_to" not in result
    assert "stays in the run folder" in capsys.readouterr().err
    ok = main._post_collect(run, {"calculation": "preview", "params": {"copy_to": str(tmp_path / "s.png")}},
                            {"outputs": {"sheet": "sheet.png"}})
    assert ok["copied_to"] == str(tmp_path / "s.png") and (tmp_path / "s.png").read_bytes() == b"png"


def test_render_help_gives_the_real_np_default(capsys):
    with pytest.raises(SystemExit):
        main.main(["render", "--help"])
    out = " ".join(capsys.readouterr().out.split())
    assert "default min(4, cores/2)" in out and "(default 1)" not in out
    assert main.default_np() == max(1, min(4, (main.os.cpu_count() or 2) // 2))


def _render_json(run, frames_written, probe):
    run.mkdir()
    main.simrun.write_json(run / "render.json", {
        "settings": {"fps": 15, "duration_s": 2.0, "frames": 30, "size": [854, 480], "draft": True},
        "frames_written": frames_written, "probe": probe, "panels": 3, "panels_found": 3})
    return {"params": {"storyboard": "inputs/storyboard.json"}}


@pytest.mark.parametrize("frames_written,probe,failed", [
    (30, {"frames": 30, "duration_s": 2.0, "width": 854, "height": 480, "fps": 15}, set()),
    # 2.2 s is more than one frame (1/15 s) away from 2 s
    (30, {"frames": 30, "duration_s": 2.2, "width": 854, "height": 480, "fps": 15}, {"duration_s"}),
    (30, {"frames": 29, "duration_s": 2.0, "width": 854, "height": 480, "fps": 15}, {"frames_in_file"}),
    (29, {"frames": 30, "duration_s": 2.0, "width": 854, "height": 480, "fps": 15}, {"frames_written"}),
    (30, {"frames": 30, "duration_s": 2.0, "width": 852, "height": 480, "fps": 30}, {"width", "fps"}),
])
def test_render_checks_fail_on_wrong_values(tmp_path, frames_written, probe, failed):
    run = tmp_path / "render-1"
    job = _render_json(run, frames_written, probe)
    checks = main.collect_render(run, job)["checks"]
    assert {c["name"] for c in checks if c["status"] == "fail"} == failed
    summary = main.simrun.checks_summary(checks)
    assert main.simrun.result_exit_code({"checks_summary": summary}) == (3 if failed else 0)
    by_name = {c["name"]: c for c in checks}
    assert by_name["duration_s"]["lo"] == pytest.approx(2 - 1 / 15)
    assert by_name["duration_s"]["hi"] == pytest.approx(2 + 1 / 15)


# ── engine resolution and setup-venv ────────────────────────────────────────

def _fake_venv(home: Path) -> Path:
    python = home / ".local" / "share" / "simfilm" / "venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text("#!/bin/sh\n")
    python.chmod(0o755)
    return python


def test_engine_order_variable_then_venv_then_none(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("SIMFILM_PYTHON", raising=False)
    assert main.engine_source() == (None, None)
    python = _fake_venv(tmp_path)
    assert main.engine_source() == (str(python), "venv")
    monkeypatch.setenv("SIMFILM_PYTHON", "/opt/other/python3")
    assert main.engine_source() == ("/opt/other/python3", "SIMFILM_PYTHON")
    assert main.engine_python() == "/opt/other/python3"


def test_missing_engine_names_the_setup_command(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("SIMFILM_PYTHON", raising=False)
    with pytest.raises(main.simrun.SimrunError) as err:
        main.simrun.engine_argv(main.KIT, "film-python")
    assert "simfilm-kit setup-venv" in str(err.value)
    assert "Py3EnvShare" not in str(err.value)
    monkeypatch.setenv("SIMFILM_RUNS", str(tmp_path / "runs"))
    monkeypatch.setattr(main, "find_tool", lambda name: None)
    assert main.main(["doctor"]) == 1
    out = capsys.readouterr().out
    assert "engine:   none found" in out and "simfilm-kit setup-venv" in out


def test_doctor_reports_the_engine_source(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("SIMFILM_RUNS", str(tmp_path / "runs"))
    monkeypatch.setenv("SIMFILM_PYTHON", sys.executable)
    main.main(["doctor", "--json"])
    assert json.loads(capsys.readouterr().out)["engine"]["source"] == "SIMFILM_PYTHON"
    monkeypatch.delenv("SIMFILM_PYTHON")
    _fake_venv(tmp_path)
    main.main(["doctor", "--json"])
    assert json.loads(capsys.readouterr().out)["engine"]["source"] == "venv"


class _FakeRun:
    """Stands in for subprocess.run: records argv, makes the venv python for `-m venv`."""

    def __init__(self, fail_on=None):
        self.calls = []
        self.fail_on = fail_on

    def __call__(self, argv, *a, **kw):
        self.calls.append([str(x) for x in argv])
        code = 0
        if argv[1:3] == ["-m", "venv"]:
            python = Path(argv[3]) / "bin" / "python"
            python.parent.mkdir(parents=True)
            python.write_text("")
            python.chmod(0o755)
        if self.fail_on and argv[1:3] == self.fail_on:
            code = 1
        return subprocess.CompletedProcess(argv, code, "", "")


def test_setup_venv_creates_the_venv_and_installs_the_engine_file(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("SIMFILM_PYTHON", raising=False)
    fake = _FakeRun()
    monkeypatch.setattr(main.subprocess, "run", fake)
    monkeypatch.setattr(main.simrun, "probe_engine",
                        lambda kit, name: {"ok": True, "output": "2.2.6 3.10.5 11.0.0", "cmd": []})
    assert main.main(["setup-venv"]) == 0
    venv = tmp_path / ".local" / "share" / "simfilm" / "venv"
    assert fake.calls[0] == [sys.executable, "-m", "venv", str(venv)]
    assert fake.calls[1] == [str(venv / "bin" / "python"), "-m", "pip", "install", "-r",
                             str(src.KIT_DIR / "requirements-engine.txt")]
    assert "engine: ok" in capsys.readouterr().out
    # a second run keeps the venv and only installs again
    fake.calls.clear()
    assert main.main(["setup-venv"]) == 0
    assert len(fake.calls) == 1 and fake.calls[0][1:4] == ["-m", "pip", "install"]


def test_setup_venv_reports_a_failed_pip(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(main.subprocess, "run", _FakeRun(fail_on=["-m", "pip"]))
    assert main.main(["setup-venv"]) == 1
    assert "pip could not install" in capsys.readouterr().err


def test_engine_requirements_name_the_three_packages():
    lines = [ln.split(">=")[0].lower() for ln in (src.KIT_DIR / "requirements-engine.txt").read_text().splitlines()
             if ln and not ln.startswith("#")]
    assert lines == ["numpy", "matplotlib", "pillow"]
    own = [ln for ln in (src.KIT_DIR / "requirements.txt").read_text().splitlines() if ln and not ln.startswith("#")]
    assert own == ["cli-tools-kit>=1.10.1,<2"]


def test_install_skill_retires_the_skill_under_the_old_name(tmp_path, monkeypatch):
    old, other, new = tmp_path / "simfilm", tmp_path / "other", tmp_path / "simfilm-kit"
    old.mkdir()
    (old / "SKILL.md").write_text("---\nname: simfilm\ndescription: x\n---\n", encoding="utf-8")
    other.mkdir()
    (other / "SKILL.md").write_text("---\nname: something-else\n---\n", encoding="utf-8")
    monkeypatch.setattr(main, "LEGACY_SKILL_DIRS", [old, other])
    monkeypatch.setattr(main, "SKILL_DIR", new)
    monkeypatch.setattr(main, "SKILL_FILE", new / "SKILL.md")
    main.install_skill()
    assert not old.exists()
    assert (other / "SKILL.md").is_file()
    assert (new / "SKILL.md").read_text(encoding="utf-8").startswith("---\nname: simfilm-kit\n")
