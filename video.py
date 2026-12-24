"""import-video: split a measured (slow-motion) video into a film/ folder of kind frames.

Standard library only; needs ffmpeg and ffprobe. main.py writes the run folder around it.

Clock: every decoded frame counts, in decode order, whatever its container timestamp is.
Frame n of the file has the real time n / capture_fps. --start, --end and --t0 are
seconds on that clock; --t0-frame is a frame number in the file. t in frames.csv and in
curves.csv is the real time minus t0 (with --curves-on-film-clock, curves.csv keeps its own t).
"""
from __future__ import annotations

import csv
import json
import math
import subprocess
from pathlib import Path

CROP_HELP = "W:H:X:Y in pixels of the picture as a player shows it (after rotation)"


class VideoError(Exception):
    """Bad input; the message names the option. main exits 2."""


def fmt(value: float) -> str:
    """A number for the csv files: 12 significant digits, no '-0'."""
    text = f"{value:.12g}"
    return "0" if text in ("-0", "0") else text


def parse_crop(text: str) -> list:
    parts = str(text).split(":")
    try:
        w, h, x, y = (int(p) for p in parts)
    except ValueError:
        raise VideoError(f"--crop {text}: give W:H:X:Y as four whole numbers, e.g. 640:360:100:50") from None
    if w <= 0 or h <= 0 or x < 0 or y < 0:
        raise VideoError(f"--crop {text}: W and H must be above 0, X and Y at least 0")
    return [w, h, x, y]


def _rate(text):
    """'30000/1001' -> 29.97; '0/0' or nothing -> None."""
    try:
        num, _, den = str(text).partition("/")
        value = float(num) / float(den or 1)
    except (ValueError, ZeroDivisionError):
        return None
    return value if math.isfinite(value) and value > 0 else None


def probe(ffprobe: str, path: Path) -> dict:
    """Size as a player shows it, rotation, container fps and the number of decoded frames."""
    cmd = [ffprobe, "-v", "error", "-select_streams", "v:0", "-count_frames",
           "-show_entries", "stream=width,height,avg_frame_rate,r_frame_rate,nb_read_frames"
           ":stream_tags=rotate:stream_side_data=rotation", "-of", "json", str(path)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise VideoError(f"IN {path.name}: ffprobe cannot read it: {proc.stderr.strip()[-300:]}")
    try:
        streams = json.loads(proc.stdout).get("streams") or []
    except ValueError:
        streams = []
    if not streams:
        raise VideoError(f"IN {path.name}: no video stream")
    s = streams[0]
    rotation = 0
    for item in s.get("side_data_list") or []:
        if isinstance(item, dict) and "rotation" in item:
            rotation = int(float(item["rotation"]))
    if not rotation and (s.get("tags") or {}).get("rotate"):
        rotation = int(float(s["tags"]["rotate"]))
    width, height = int(s.get("width") or 0), int(s.get("height") or 0)
    if abs(rotation) % 180 == 90:
        width, height = height, width
    try:
        frames = int(s.get("nb_read_frames"))
    except (TypeError, ValueError):
        frames = 0
    if frames < 1:
        raise VideoError(f"IN {path.name}: ffprobe decoded no frame")
    return {"width": width, "height": height, "rotation": rotation, "frames_in_file": frames,
            "container_fps": _rate(s.get("avg_frame_rate")) or _rate(s.get("r_frame_rate"))}


def plan(frames: int, capture_fps: float, start=None, end=None, every: int = 1,
         t0=None, t0_frame=None) -> dict:
    """Which frames of the file are kept, and t0 in seconds. Refuses with the option name."""
    last_t = (frames - 1) / capture_fps
    tol = 1e-6   # in frames
    first = 0 if start is None else math.ceil(start * capture_fps - tol)
    last = frames - 1 if end is None else math.floor(end * capture_fps + tol)
    if first > frames - 1:
        raise VideoError(f"--start {start:g}: the last frame of the file is at {last_t:.6g} s "
                         f"on the capture clock ({frames} frames at {capture_fps:g} fps)")
    if last > frames - 1:
        raise VideoError(f"--end {end:g}: the last frame of the file is at {last_t:.6g} s "
                         f"on the capture clock ({frames} frames at {capture_fps:g} fps)")
    if last < first:
        raise VideoError(f"--start {start:g} --end {end:g}: no frame lies in this range")
    if t0_frame is not None:
        if not 0 <= t0_frame <= frames - 1:
            raise VideoError(f"--t0-frame {t0_frame}: the file has frames 0 to {frames - 1}")
        t0_s = t0_frame / capture_fps
    else:
        t0_s = float(t0 or 0.0)
    kept = list(range(first, last + 1, every))
    return {"first_frame": first, "last_frame": kept[-1], "every": every, "kept": kept,
            "t0": t0_s, "t0_frame": t0_frame}


def frame_time(n: int, capture_fps: float, p: dict) -> float:
    if p.get("t0_frame") is not None:
        return (n - p["t0_frame"]) / capture_fps
    return n / capture_fps - p["t0"]


def read_curves(path: Path) -> tuple:
    """(header, rows of strings) of a curves file with a first column t that does not decrease."""
    if not path.is_file():
        raise VideoError(f"--curves {path}: no such file")
    try:
        with open(path, newline="", encoding="utf-8-sig") as fh:
            kept = [(no, ln) for no, ln in enumerate(fh, start=1)
                    if ln.strip() and not ln.lstrip().startswith("#")]
    except (OSError, UnicodeDecodeError) as exc:
        raise VideoError(f"--curves {path.name}: cannot read it: {exc}") from None
    rows = list(csv.reader(ln for _, ln in kept))
    # line numbers of the file, so a message names the line the user sees in an editor
    linenos = [no for no, _ in kept] if len(rows) == len(kept) else list(range(1, len(rows) + 1))
    if not rows:
        raise VideoError(f"--curves {path.name}: the file is empty")
    header = [h.strip() for h in rows[0]]
    if not header or header[0] != "t":
        raise VideoError(f"--curves {path.name}: the first column must be named t "
                         f"(seconds on the clock of the video); it is {header[0] if header else ''!r}")
    if len(header) < 2:
        raise VideoError(f"--curves {path.name}: there is no column besides t")
    data = rows[1:]
    if not data:
        raise VideoError(f"--curves {path.name}: no rows below the header")
    prev = -math.inf
    for i, row in zip(linenos[1:], data):
        if len(row) != len(header):
            raise VideoError(f"--curves {path.name}: line {i} has {len(row)} cells, the header has {len(header)}")
        try:
            t = float(row[0])
        except ValueError:
            t = math.nan
        if not math.isfinite(t):
            raise VideoError(f"--curves {path.name}: line {i}: t {row[0]!r} is not a number")
        if t < prev:
            raise VideoError(f"--curves {path.name}: line {i}: t decreases ({row[0]} after {fmt(prev)})")
        prev = t
    return header, data


def write_curves(dest: Path, header: list, rows: list, t0: float) -> None:
    """curves.csv with t - t0 in the first column; the other cells as they are."""
    with open(dest, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        for row in rows:
            t = row[0].strip() if not t0 else fmt(float(row[0]) - t0)
            w.writerow([t] + row[1:])


def extract(ffmpeg: str, src: Path, dest: Path, p: dict, crop=None) -> int:
    """Decode IN with frame passthrough and write the kept frames as RGB PNGs
    frame_00000.png ... in dest. Returns the number of files written."""
    a, b, k = p["first_frame"], p["last_frame"], p["every"]
    filters = [f"select=between(n\\,{a}\\,{b})*not(mod(n-{a}\\,{k}))"]
    if crop:
        filters.append("format=rgb24")  # crop on 4:2:0 frames rounds to even values
        filters.append("crop={}:{}:{}:{}".format(*crop))
    cmd = [ffmpeg, "-nostdin", "-hide_banner", "-v", "error", "-i", str(src), "-map", "0:v:0",
           "-an", "-sn", "-dn", "-fps_mode", "passthrough", "-vf", ",".join(filters),
           "-pix_fmt", "rgb24", "-start_number", "0", str(dest / "frame_%05d.png")]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed on {src.name} (exit {proc.returncode}): "
                           f"{proc.stderr.strip()[-500:] or 'no message'}")
    return len(list(dest.glob("frame_*.png")))


def write_film(dest: Path, run_name: str, src_name: str, capture_fps: float, p: dict,
               files: list, curves=None, curves_on_film_clock=False) -> dict:
    """frames.csv, meta.json and (with curves) curves.csv in dest. Returns the meta dict.
    curves_on_film_clock: the t of the curves is already t of the film, so t0 is not subtracted."""
    with open(dest / "frames.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["frame", "t", "source_frame", "file"])
        for i, (n, name) in enumerate(zip(p["kept"], files)):
            w.writerow([i, fmt(frame_time(n, capture_fps, p)), n, name])
    step = "" if p["every"] == 1 else f" (one in {p['every']})"
    zero = (f"t = 0 at frame {p['t0_frame']}" if p.get("t0_frame") is not None
            else f"t = 0 at {fmt(p['t0'])} s" if p["t0"] else "t = 0 at frame 0")
    meta = {"version": 1, "kit": "simfilm", "run": run_name, "title": Path(src_name).stem,
            "kind": "frames", "unit_t": "s", "sync_default": "t",
            "columns": {"t": {"label": "time", "unit": "s"},
                        "source_frame": {"label": "frame in the video", "unit": "", "format": "int"}},
            "note": (f"Frames {p['first_frame']} to {p['last_frame']}{step} of {src_name}, "
                     f"real time = frame / {fmt(capture_fps)} fps, {zero}.")}
    if curves is not None:
        write_curves(dest / "curves.csv", curves[0], curves[1], 0.0 if curves_on_film_clock else p["t0"])
    (dest / "meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return meta
