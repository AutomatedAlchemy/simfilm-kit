"""simfilm worker: runs under the engine python inside a run folder.

    {engine} worker.py job.json

The calculation name in job.json picks the job: render, preview, export-manim, demo.
Resume: a render writes the film in chunks (chunks/chunk_NNN.mp4 plus a .json note);
a finished chunk is skipped on resume, so a cancelled render continues where it stopped.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import simrun  # the copy in the run folder

simrun.write_versions("film-python", ["numpy", "matplotlib", "PIL"])

os.environ.setdefault("MPLBACKEND", "Agg")
import numpy as np  # noqa: E402

import board  # noqa: E402
import film  # noqa: E402
import formats  # noqa: E402
import themes  # noqa: E402

CHUNKS = Path("chunks")


def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def source_dirs(params: dict) -> dict:
    """{spec: film folder}; refuses a source whose frames.csv changed since prepare."""
    out = {}
    for spec, rec in params["sources"].items():
        path = Path(rec["film_dir"]) / "frames.csv"
        if not path.is_file():
            raise SystemExit(f"error: source {spec}: {path} is gone")
        if sha256(path) != rec["frames_csv_sha256"]:
            raise SystemExit(f"error: source {spec}: {path} changed since this render was prepared; "
                             f"start a new render")
        out[spec] = rec["film_dir"]
    return out


def run_themes(params: dict) -> list:
    """[(name, theme)] of this run. Only the files inputs/theme*.json that prepare staged are
    read, and each, with the logo and font files it names, must still have the sha256 job.json
    recorded. A run made before themes existed
    has no params.theme and draws `light`."""
    out = []
    for rec in params.get("theme") or []:
        path = Path(rec["file"])
        if path.parent != Path("inputs") or not (path.name.startswith("theme")
                                                  and path.name.endswith(".json")):
            raise SystemExit(f"error: theme file {rec['file']} is not an inputs/theme*.json file")
        if not path.is_file() or sha256(path) != rec["sha256"]:
            raise SystemExit(f"error: the theme changed since this render was prepared ({rec['file']}); "
                             "put the original file back and resume, or start a new render")
        for rel, want in (rec.get("files") or {}).items():       # the logo and font files the JSON names
            staged = Path(rel)
            if staged.parent != Path("inputs") or not staged.name.startswith("theme"):
                raise SystemExit(f"error: theme file {rel} is not an inputs/theme* file")
            if not staged.is_file() or sha256(staged) != want:
                raise SystemExit(f"error: the logo or font changed since this render was prepared ({rel}); "
                                 "put the original file back and resume, or start a new render")
        theme = themes.load_staged(path)
        bad = film.theme_file_problem(theme)
        if bad:
            raise SystemExit(f"error: theme key {bad[0]}: {bad[1]}; give another file and start a new render")
        out.append((rec.get("name") or "light", theme))
    return out or [("light", themes.default())]


def load(params: dict):
    b = board.validate(simrun.read_json(params["storyboard"]))
    sources = film.load_sources(source_dirs(params))
    return b, sources


# ── render ──────────────────────────────────────────────────────────────────

_STATE = {}


def _init(params: dict, settings: dict) -> None:
    if "comp" in _STATE:                  # the parent built it already
        return
    b, sources = load(params)
    _STATE["comp"] = film.Composer(b, settings["size"], sources,
                                   (params["tau"]["from"], params["tau"]["to"]),
                                   theme=run_themes(params)[0][1])


def layout_composer(params: dict, settings: dict, b: dict):
    """The composer whose figure the layout warnings measure. A draft is drawn at a smaller size,
    where glyph widths are rounded up, so the warnings are measured at the storyboard's own
    size (as preview does): that is the film the draft stands for."""
    if tuple(settings["size"]) == tuple(b["size"]):
        return _STATE["comp"]
    sources = film.load_sources(source_dirs(params))
    return film.Composer(b, tuple(b["size"]), sources, (params["tau"]["from"], params["tau"]["to"]),
                         theme=run_themes(params)[0][1])


def warnings_for(params: dict, comp) -> list:
    """The storyboard warnings from prepare (sparse source frames) plus the layout
    warnings of the composed figure; each is printed to run.out."""
    out = list(params.get("warnings") or []) + film.layout_warnings(comp)
    for w in out:
        print(f"warning: {w['text']}", flush=True)
    return out


def _ffmpeg_cmd(params: dict, settings: dict, out: Path, threads: int) -> list:
    w, h = settings["size"]
    preset = "veryfast" if settings["draft"] else "medium"
    return [params["ffmpeg"], "-hide_banner", "-loglevel", "error", "-y",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", f"{settings['fps']}",
            "-i", "-", "-an", "-c:v", "libx264", "-preset", preset, "-crf", "18",
            "-pix_fmt", "yuv420p", "-threads", str(threads), str(out)]


def _chunk(task) -> dict:
    """Render frames [start, end) into chunks/chunk_<ci>.mp4."""
    ci, start, end, taus, params, settings, threads = task
    comp = _STATE["comp"]
    final = CHUNKS / f"chunk_{ci:03d}.mp4"
    part = CHUNKS / f"chunk_{ci:03d}.part.mp4"
    t0 = time.time()
    proc = subprocess.Popen(_ffmpeg_cmd(params, settings, part, threads), stdin=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    compose = 0.0
    written = 0
    try:
        for n in range(start, end):
            c0 = time.time()
            rgb = comp.draw(taus[n])
            compose += time.time() - c0
            proc.stdin.write(rgb.tobytes())
            written += 1
        proc.stdin.close()
    except BrokenPipeError:
        pass
    err = proc.stderr.read().decode("utf-8", "replace")
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed on chunk {ci} (exit {rc}): {err.strip()[-800:]}")
    os.replace(part, final)
    note = {"chunk": ci, "start": start, "end": end, "frames": written,
            "seconds": round(time.time() - t0, 3), "compose_seconds": round(compose, 3)}
    simrun.write_json(CHUNKS / f"chunk_{ci:03d}.json", note)
    return note


def _chunk_done(ci: int, start: int, end: int) -> bool:
    note = CHUNKS / f"chunk_{ci:03d}.json"
    if not (CHUNKS / f"chunk_{ci:03d}.mp4").is_file() or not note.is_file():
        return False
    try:
        data = simrun.read_json(note)
    except ValueError:
        return False
    return data.get("start") == start and data.get("end") == end and data.get("frames") == end - start


def probe(params: dict, path: Path) -> dict:
    cmd = [params["ffprobe"], "-v", "error", "-count_frames", "-select_streams", "v:0",
           "-show_entries", "stream=width,height,r_frame_rate,nb_read_frames,codec_name,pix_fmt"
           ":format=duration", "-of", "json", str(path)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if proc.returncode != 0:
        return {"error": proc.stderr.strip()[-500:]}
    data = json.loads(proc.stdout)
    st = (data.get("streams") or [{}])[0]
    num, _, den = str(st.get("r_frame_rate", "0/1")).partition("/")
    fps = float(num) / float(den or 1) if float(den or 1) else None
    return {"width": st.get("width"), "height": st.get("height"), "fps": fps,
            "frames": int(st["nb_read_frames"]) if str(st.get("nb_read_frames", "")).isdigit() else None,
            "codec": st.get("codec_name"), "pix_fmt": st.get("pix_fmt"),
            "duration_s": float((data.get("format") or {}).get("duration") or "nan")}


def render(job: dict) -> None:
    params = job["params"]
    settings = params["settings"]
    nproc = max(1, int(job.get("np") or 1))
    b = board.validate(simrun.read_json(params["storyboard"]))
    films = {spec: board.Film(d) for spec, d in source_dirs(params).items()}
    ok = {spec: not f.files_ok() for spec, f in films.items()}
    panels_found = sum(1 for p in b["panels"]
                       if all(ok.get(s, False) for s in board.panel_sources(b, p)))
    kn = board.knots(b, params["tau"]["from"], params["tau"]["to"])
    n_frames = settings["frames"]
    taus = board.tau_series(n_frames, kn)
    size = max(1, int(round(settings["fps"] * params.get("chunk_s", 5))))
    chunks = [(ci, s, min(s + size, n_frames)) for ci, s in enumerate(range(0, n_frames, size))]
    CHUNKS.mkdir(exist_ok=True)
    todo = [c for c in chunks if not _chunk_done(*c)]
    kept = len(chunks) - len(todo)
    if kept:
        print(f"resume: {kept} of {len(chunks)} chunks are done already", flush=True)
    t0 = time.time()
    _init(params, settings)              # for the layout warnings; each pool worker builds its own
    measured = layout_composer(params, settings, b)
    warnings = warnings_for(params, measured)
    if measured is not _STATE["comp"]:
        measured.close()
    notes = []
    workers = min(nproc, len(todo)) if todo else 0
    if workers > 1:
        import multiprocessing as mp
        # spawn, not fork: a forked worker inherits the parent's FreeType state, and matplotlib
        # 3.11 then fails with "too many hints" or "invalid outline". Each worker builds its own.
        ctx = mp.get_context("spawn")
        tasks = [(ci, s, e, taus, params, settings, 1) for ci, s, e in todo]
        with ctx.Pool(workers, initializer=_init, initargs=(params, settings)) as pool:
            for note in pool.imap_unordered(_chunk, tasks):
                notes.append(note)
                print(f"chunk {note['chunk']} done: {note['frames']} frames in {note['seconds']} s",
                      flush=True)
    elif todo:
        for ci, s, e in todo:
            note = _chunk((ci, s, e, taus, params, settings, nproc))
            notes.append(note)
            print(f"chunk {ci} done: {note['frames']} frames in {note['seconds']} s", flush=True)
    render_s = time.time() - t0
    listing = Path("concat.txt")
    simrun.write_text(listing, "".join(f"file 'chunks/chunk_{ci:03d}.mp4'\n" for ci, _, _ in chunks))
    part = Path("film.part.mp4")
    cmd = [params["ffmpeg"], "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
           "-i", str(listing), "-c", "copy", "-movflags", "+faststart", str(part)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"error: ffmpeg concat failed: {proc.stderr.strip()[-800:]}")
    os.replace(part, "film.mp4")
    info = probe(params, Path("film.mp4"))
    export = export_film(params)
    all_notes = [simrun.read_json(CHUNKS / f"chunk_{ci:03d}.json") for ci, _, _ in chunks]
    written = sum(n["frames"] for n in all_notes)
    compose = sum(n.get("compose_seconds", 0) for n in notes)
    simrun.write_json("render.json", {
        "frames_written": written, "frames_requested": n_frames,
        "panels": len(b["panels"]), "panels_found": panels_found, "chunks": len(chunks),
        "chunks_resumed": kept, "workers": workers or 1,
        "render_seconds": round(render_s, 2),
        "compose_seconds_per_frame": round(compose / max(sum(n["frames"] for n in notes), 1), 4)
        if notes else None,
        "tau_from": params["tau"]["from"], "tau_to": params["tau"]["to"],
        "tau_first": taus[0], "tau_last": taus[-1],
        "settings": settings, "probe": info, "ffmpeg": ffmpeg_version(params["ffmpeg"]),
        "warnings": warnings, "export": export,
    })
    print(f"film.mp4: {written} frames, {info.get('width')}x{info.get('height')}, "
          f"{info.get('duration_s')} s; render {render_s:.1f} s", flush=True)


def export_film(params: dict):
    """film.gif or film.webm next to film.mp4 when -o asked for one. None for a plain render.
    A failed conversion does not fail the render: the MP4 stays and the error goes to the checks."""
    fmt = (params.get("export") or {}).get("format")
    if fmt not in ("gif", "webm"):
        return None
    print(f"converting film.mp4 to film.{fmt} ...", flush=True)
    try:
        block = formats.convert(params["ffmpeg"], params["ffprobe"], "film.mp4", fmt, Path(f"film.{fmt}"))
    except formats.ExportError as exc:
        print(f"error: film.{fmt}: {exc}", flush=True)
        return {"format": fmt, "file": f"film.{fmt}", "from": "film.mp4", "error": str(exc)}
    print(f"film.{fmt}: {block['size'][0]}x{block['size'][1]}, {block['frames']} frames, "
          f"{block['bytes']} bytes; {block['seconds']} s", flush=True)
    return block


def ffmpeg_version(ffmpeg: str) -> str:
    try:
        out = subprocess.run([ffmpeg, "-version"], capture_output=True, text=True, timeout=30).stdout
    except OSError:
        return ""
    return out.splitlines()[0] if out else ""


# ── preview ─────────────────────────────────────────────────────────────────

def preview(job: dict) -> None:
    params = job["params"]
    b, sources = load(params)
    chosen = run_themes(params)
    n = int(params["n"])
    fps, dur = b["fps"], float(b["duration_s"])
    total = board.frame_count(fps, dur)
    fractions, taus = board.knots(b, params["tau"]["from"], params["tau"]["to"])
    at = params.get("at")
    if at is not None:
        moments_at = [(None, float(at))]
    else:
        if n == 1:
            idx = [int(round(2 * (total - 1) / 3))]      # one moment: two thirds into the film
        else:
            idx = [int(round(i * (total - 1) / (n - 1))) for i in range(n)]
        moments_at = [(k, board.tau_at(k / (total - 1), (fractions, taus))) for k in idx]
    w, h = b["size"]
    tile_w = int(params["tile_width"])
    tile_h = int(round(tile_w * h / w / 2)) * 2
    rng = (params["tau"]["from"], params["tau"]["to"])
    several = len(chosen) > 1
    tiles, labels, moments, warnings = [], [], [], []
    for name, theme in chosen:        # one theme is built and drawn completely before the next
        # the layout warnings are measured on a figure of the storyboard's own size; the
        # tiles are drawn by the same Composer that render uses, at the tile size
        full = film.Composer(b, b["size"], sources, rng, theme=theme, theme_name=name if several else None)
        for w_ in warnings_for(params, full):
            if w_ not in warnings:
                warnings.append(w_)
        full.close()
        comp = film.Composer(b, (tile_w, tile_h), sources, rng, theme=theme)
        for i, (k, tau) in enumerate(moments_at):
            tiles.append(comp.draw(tau))
            sec = (k / fps) if k is not None else board.interp(tau, taus, fractions) * dur
            prefix = f"{name}: " if several else ""
            labels.append(f"{prefix}{i + 1}. {sec:.2f} s   {comp.readout_text(tau)}")
            moments.append({"frame": k, "seconds": round(sec, 4), "tau": tau, "theme": name})
        comp.close()
    if params.get("bare") and len(tiles) == 1:
        from PIL import Image
        sheet = Image.fromarray(tiles[0])
        lay = {"cols": 1, "rows": 1, "tile": [tile_w, tile_h], "strip": 0, "gap": 0,
               "width": tile_w, "height": tile_h}
    else:
        sheet, lay = film.contact_sheet(tiles, labels, tile_w, tile_h)
    with simrun.atomic_open("sheet.png") as fh:
        sheet.save(fh, format="PNG")
    simrun.write_json("preview.json", {"layout": lay, "moments": moments, "warnings": warnings,
                                       "tau_from": params["tau"]["from"], "tau_to": params["tau"]["to"]})
    print(f"sheet.png: {lay['cols']} x {lay['rows']} tiles, {lay['width']} x {lay['height']} px", flush=True)


# ── export-manim ────────────────────────────────────────────────────────────

def manim_arrays(f: "board.Film", field_arr, slow=None, curve_col=None) -> tuple:
    """The arrays of manim-kit's sim template and a note on the rescaling."""
    t = np.array(f.sync_values("t"), float)
    if len(t) < 2 or np.any(np.diff(t) <= 0):
        raise ValueError(f"{f.dir}/frames.csv: column t must increase strictly for manim-kit")
    u = np.asarray(field_arr, np.float32)
    lo, hi = float(np.nanmin(u)), float(np.nanmax(u))
    if lo < 0 < hi:
        scale = 0.6 / max(-lo, hi)
        u2 = u * scale
        note = {"rule": "symmetric", "scale": scale, "offset": 0.0}
    elif hi > lo:
        u2 = -0.6 + 1.2 * (u - lo) / (hi - lo)
        note = {"rule": "affine", "scale": 1.2 / (hi - lo), "offset": -0.6 - 1.2 * lo / (hi - lo)}
    else:
        u2 = np.zeros_like(u)
        note = {"rule": "constant", "scale": 0.0, "offset": 0.0}
    note.update(data_min=lo, data_max=hi)
    u2 = np.nan_to_num(np.clip(u2, -0.6, 0.6)).astype(np.float32)
    base = max(float(t[0]), 0.0)
    if slow is None:
        span = float(t[-1]) - base
        slow = [base + 0.35 * span, base + 0.65 * span]
    t_slow = np.array(slow, float)
    if not (0 < t_slow[0] < t_slow[1] < t[-1]):
        raise ValueError(f"t_slow {list(t_slow)} must satisfy 0 < t_slow[0] < t_slow[1] < t[-1] = {t[-1]}")
    ch, cr = f.curves()
    if ch:
        cy = curve_col or next((c for c in ch[1:]), None)
        if cy is None:
            raise ValueError(f"{f.curves_path} has only the column {ch[0]}")
        curve_t = np.array(board.column(ch, cr, ch[0], str(f.curves_path)), float)
        curve_y = np.array(board.column(ch, cr, cy, str(f.curves_path)), float)
        note["curve"] = f"curves.csv: {ch[0]} / {cy}"
    else:
        others = [c for c in f.header if c not in ("frame", "t", "file")]
        cy = curve_col or (others[0] if others else None)
        curve_t = t.copy()
        if cy:
            curve_y = np.array(board.column(f.header, f.rows, cy, str(f.dir / "frames.csv")), float)
            note["curve"] = f"frames.csv: t / {cy}"
        else:
            curve_y = u.reshape(len(u), -1).mean(axis=1).astype(float)
            note["curve"] = "mean of the field per snapshot"
    mask = f.dir / "mask.npy"
    solid = np.load(mask).astype(bool) if mask.is_file() else np.zeros(u.shape[1:], bool)
    # film/ convention: row 0 of field[k] is y0, drawn at the bottom (simfilm draws it so).
    # manim-kit's ImageMobject puts row 0 at the top, so the rows are flipped here and the
    # manim picture matches the film.
    u2 = np.ascontiguousarray(u2[:, ::-1, :])
    solid = np.ascontiguousarray(solid[::-1, :])
    note["rows"] = "flipped: npz row 0 is the top row (film row H-1)"
    arrays = {"t": t, "u": u2, "t_slow": t_slow, "curve_t": curve_t, "curve_y": curve_y, "solid": solid}
    return arrays, note


def export_manim(job: dict) -> None:
    params = job["params"]
    f = board.Film(params["film_dir"])
    arrays, note = manim_arrays(f, np.load(f.dir / "field.npy", mmap_mode="r"),
                                params.get("slow"), params.get("curve"))
    out = Path("manim") / f"{params['name']}.npz"
    out.parent.mkdir(exist_ok=True)
    with simrun.atomic_open(out) as fh:
        np.savez(fh, **arrays)
    simrun.write_json("export.json", {
        "npz": str(out), "keys": sorted(arrays), "rescale": note,
        "shapes": {k: list(v.shape) for k, v in arrays.items()},
        "u_min": float(arrays["u"].min()), "u_max": float(arrays["u"].max()),
        "t_first": float(arrays["t"][0]), "t_last": float(arrays["t"][-1]),
        "t_slow": [float(v) for v in arrays["t_slow"]]})
    print(f"{out}: keys {', '.join(sorted(arrays))}", flush=True)


# ── demo ────────────────────────────────────────────────────────────────────

def demo_job(job: dict) -> None:
    import shutil
    import demo
    if Path("demo.json").is_file():
        return
    part = Path("demo.partial")           # written in full, then moved into place
    shutil.rmtree(part, ignore_errors=True)
    dirs = demo.write_all(part)
    out = {}
    for name, folder in dirs.items():
        shutil.rmtree(name, ignore_errors=True)
        os.replace(part / name, name)
        out[name] = str(Path(name) / folder.relative_to(part / name))
    shutil.rmtree(part, ignore_errors=True)
    simrun.write_json("demo.json", out)


JOBS = {"render": render, "preview": preview, "export-manim": export_manim, "demo": demo_job}


def main() -> None:
    job = simrun.read_json(sys.argv[1])
    JOBS[job["calculation"]](job)


if __name__ == "__main__":
    main()
