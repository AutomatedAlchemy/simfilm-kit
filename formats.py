"""GIF and WebM from a finished film.mp4, with the checks of the result.

Standard library only; the kit side (a finished run, `render RUN -o film.gif`) and the worker
(a fresh render) use the same code. The settings are fixed on purpose: a GIF fits a box of 720 x
720 pixels at 12 fps with 128 colours and no dither; a WebM keeps size and rate (VP9, crf 36,
realtime, cpu-used 6). Own settings: docs/gif-recipe.md.
"""
from __future__ import annotations

import os
import re
import signal
import subprocess
import threading
import time
from pathlib import Path

ENDINGS = {".mp4": "mp4", ".gif": "gif", ".webm": "webm"}
GIF_BOX = 720
GIF_FPS = 12
GIF_COLORS = 128
GIF_DITHER = "none"
WEBM_CRF = 36
WEBM_DEADLINE = "realtime"
WEBM_CPU_USED = 6
THREADS = 2
GIF_WARN_BYTES = 10_000_000
DURATION_TOLERANCE_S = 0.1
VP9_ENCODER = "libvpx-vp9"


class ExportError(Exception):
    """The conversion failed; the message says why. Nothing is left behind."""


def format_of(path) -> str | None:
    """"mp4", "gif" or "webm" from the ending of a file name (any case), else None."""
    return ENDINGS.get(Path(str(path)).suffix.lower())


def even(n: int, d: int = 1) -> int:
    """n / d rounded to the nearest even number, halves upwards (405 becomes 406); at least 2."""
    return max(2, (n + d) // (2 * d) * 2)


def gif_size(width: int, height: int) -> tuple:
    """The film fits into a box of GIF_BOX x GIF_BOX pixels, both sides rounded to the nearest
    even number. A film inside the box keeps its size."""
    long_side = max(width, height)
    if long_side <= GIF_BOX:
        return even(width), even(height)
    return even(width * GIF_BOX, long_side), even(height * GIF_BOX, long_side)


def has_encoder(ffmpeg: str, name: str) -> bool:
    try:
        out = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True,
                             timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired):
        return False
    return bool(re.search(rf"\b{re.escape(name)}\b", out))


def probe(ffprobe: str, path) -> dict:
    """width, height, frames (counted), duration_s, codec of the first video stream."""
    import json
    cmd = [ffprobe, "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
           "stream=width,height,r_frame_rate,nb_read_frames,codec_name:format=duration", "-of", "json",
           str(path)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ExportError(f"ffprobe could not read {path}: {exc}") from None
    if proc.returncode != 0:
        raise ExportError(f"ffprobe could not read {path}: {proc.stderr.strip()[-300:]}")
    data = json.loads(proc.stdout)
    st = (data.get("streams") or [{}])[0]
    num, _, den = str(st.get("r_frame_rate", "0/1")).partition("/")
    try:
        fps = float(num) / float(den or 1)
    except (ValueError, ZeroDivisionError):
        fps = None
    frames = st.get("nb_read_frames")
    try:
        duration = float((data.get("format") or {}).get("duration"))
    except (TypeError, ValueError):
        duration = None
    return {"width": st.get("width"), "height": st.get("height"), "fps": fps,
            "frames": int(frames) if str(frames).isdigit() else None, "codec": st.get("codec_name"),
            "duration_s": duration}


def check_specs(fmt: str, source: dict, size: tuple, out: dict) -> list:
    """The checks of an export as dicts for simrun.check: frames, duration, width and height.

    GIF: duration x 12 frames, one more or less allowed (a draft has 15 fps). WebM: the frames of
    the MP4. Duration within 0.1 s of the MP4."""
    if fmt == "gif":
        want = int(round(source["duration_s"] * GIF_FPS))
        lo, hi, note = want - 1, want + 1, f"duration x {GIF_FPS} fps = {want}, one more or less allowed"
    else:
        lo = hi = source["frames"]
        note = f"the frames of film.mp4 = {source['frames']}"
    dur = source["duration_s"]
    return [
        {"name": f"{fmt}_frames", "value": out["frames"], "lo": lo, "hi": hi, "note": note},
        {"name": f"{fmt}_duration_s", "value": out["duration_s"], "unit": "s", "lo": dur - DURATION_TOLERANCE_S,
         "hi": dur + DURATION_TOLERANCE_S, "note": "ffprobe; within 0.1 s of film.mp4"},
        {"name": f"{fmt}_width", "value": out["width"], "unit": "px", "lo": size[0], "hi": size[0]},
        {"name": f"{fmt}_height", "value": out["height"], "unit": "px", "lo": size[1], "hi": size[1]},
    ]


def _failed(specs: list) -> list:
    bad = []
    for s in specs:
        v = s["value"]
        if v is None or not (s["lo"] <= v <= s["hi"]):
            bad.append(f"{s['name']} is {v}, expected {s['lo']:g} to {s['hi']:g}")
    return bad


def _run(cmd: list) -> None:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True)
    except OSError as exc:
        raise ExportError(f"could not run {cmd[0]}: {exc}") from None
    if proc.returncode != 0:
        raise ExportError(f"ffmpeg failed (exit {proc.returncode}): {proc.stderr.strip()[-400:]}")


def gif_commands(ffmpeg: str, src, palette, out, size: tuple) -> list:
    """The two passes: the palette as a PNG, then the GIF."""
    w, h = size
    base = [str(ffmpeg), "-hide_banner", "-loglevel", "error", "-y", "-threads", str(THREADS)]
    scale = f"fps={GIF_FPS},scale={w}:{h}:flags=lanczos"
    return [
        base + ["-i", str(src), "-vf", f"{scale},palettegen=max_colors={GIF_COLORS}",
                "-frames:v", "1", "-update", "1", str(palette)],
        base + ["-i", str(src), "-i", str(palette), "-filter_complex",
                f"[0]{scale}[f];[f][1]paletteuse=dither={GIF_DITHER}:diff_mode=rectangle",
                "-loop", "0", "-f", "gif", str(out)],
    ]


def webm_command(ffmpeg: str, src, out) -> list:
    return [str(ffmpeg), "-hide_banner", "-loglevel", "error", "-y", "-threads", str(THREADS),
            "-i", str(src), "-c:v", VP9_ENCODER, "-crf", str(WEBM_CRF), "-b:v", "0",
            "-deadline", WEBM_DEADLINE, "-cpu-used", str(WEBM_CPU_USED), "-row-mt", "1",
            "-tile-columns", "2", "-pix_fmt", "yuv420p", "-an", "-f", "webm", str(out)]


def _end_on_sigterm():
    """Make SIGTERM end the process through SystemExit(143), so that `finally` runs and ffmpeg is
    stopped. Only the main thread can set a handler. Returns (old handler,) or None."""
    if threading.current_thread() is not threading.main_thread() or not hasattr(signal, "SIGTERM"):
        return None

    def end(signum, frame):
        raise SystemExit(128 + signum)

    return (signal.signal(signal.SIGTERM, end),)


def convert(ffmpeg: str, ffprobe: str, src, fmt: str, target) -> dict:
    """Convert the MP4 `src` to `target` ("gif" or "webm") and return the export block.

    The palette and the output are written under temporary names in the target's folder. The
    target gets its name only after the checks passed; a target file that was there stays as it
    was when anything fails. On an error, Ctrl-C or SIGTERM both temporary files are deleted. Raises
    ExportError. The block holds `check_specs` (checks for result.json); the caller removes them
    before it writes the block anywhere."""
    if fmt not in ("gif", "webm"):
        raise ExportError(f"cannot make {fmt!r}")
    src, target = Path(src), Path(target)
    t0 = time.time()
    source = probe(ffprobe, src)
    if not (source["width"] and source["height"] and source["frames"] and source["duration_s"]):
        raise ExportError(f"{src} is not a readable video")
    if fmt == "gif":
        size, fps, settings = gif_size(source["width"], source["height"]), GIF_FPS, \
            {"colors": GIF_COLORS, "dither": GIF_DITHER}
    else:
        size, fps, settings = (source["width"], source["height"]), source["fps"], \
            {"crf": WEBM_CRF, "deadline": WEBM_DEADLINE, "cpu_used": WEBM_CPU_USED}
    tag = f".{target.name}.{os.getpid()}"
    palette, part = target.parent / f"{tag}.palette.png", target.parent / f"{tag}.part"
    previous = _end_on_sigterm()
    try:
        if fmt == "gif":
            first, second = gif_commands(ffmpeg, src, palette, part, size)
            _run(first)
            _run(second)
        else:
            _run(webm_command(ffmpeg, src, part))
        out = probe(ffprobe, part)
        specs = check_specs(fmt, source, size, out)
        bad = _failed(specs)
        if bad:
            raise ExportError(f"the {fmt.upper()} failed its checks: " + "; ".join(bad))
        nbytes = part.stat().st_size
        os.replace(part, target)
    finally:
        if previous is not None:
            signal.signal(signal.SIGTERM, previous[0])
        for leftover in (palette, part):
            try:
                leftover.unlink()
            except OSError:
                pass
    return {"format": fmt, "file": target.name, "from": src.name, "size": [size[0], size[1]],
            "fps": round(fps, 3) if fps is not None else None, "frames": out["frames"],
            "duration_s": round(out["duration_s"], 3), "bytes": nbytes, "settings": settings,
            "seconds": round(time.time() - t0, 1), "check_specs": specs}
