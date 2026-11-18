"""Tiny synthetic film/ folders for the tests, written straight from the contract in
common.md (not with the kit's demo.py), so a misread contract shows up in both places."""
from __future__ import annotations

import csv
import importlib.util
import json
import sys
from pathlib import Path

KIT_DIR = Path(__file__).resolve().parent.parent


def load_main():
    """main.py as a module under a name unique in the repo."""
    name = "simfilm_main_under_test"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, KIT_DIR / "main.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def load_board():
    load_main()
    return sys.modules["simfilm.board"]


def _csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def _meta(folder, **meta):
    base = {"version": 1, "kit": "test", "run": folder.parent.name, "title": folder.parent.name,
            "unit_t": "s", "sync_default": "t", "columns": {"t": {"label": "Zeit", "unit": "s"}}}
    base.update(meta)
    (folder / "meta.json").write_text(json.dumps(base, ensure_ascii=False), encoding="utf-8")


def field_film(root, name="field", times=(0.0, 1.0, 3.0), values=(0.0, 10.0, 20.0), shape=(4, 6),
               curves=True):
    """Constant snapshots: field[k] == values[k] everywhere."""
    import numpy as np
    folder = Path(root) / name / "film"
    folder.mkdir(parents=True)
    data = np.stack([np.full(shape, v, np.float32) for v in values])
    np.save(folder / "field.npy", data)
    _csv(folder / "frames.csv", ["frame", "t"], [[i, t] for i, t in enumerate(times)])
    if curves:
        _csv(folder / "curves.csv", ["t", "L"], [[t, 1 + t] for t in np.linspace(times[0], times[-1], 31)])
    _meta(folder, kind="field", field_label="φ", cmap="viridis")
    return folder


def profile_film(root, name="profile", k=5, nx=11):
    import numpy as np
    folder = Path(root) / name / "film"
    folder.mkdir(parents=True)
    x = np.linspace(-1, 1, nx)
    prof = np.stack([np.clip(0.5 - x * (1 - i / k), 0, 1) for i in range(k)]).astype(np.float32)
    np.save(folder / "profile.npy", prof)
    np.save(folder / "reference.npy", prof * 0.99)
    np.save(folder / "x.npy", x)
    _csv(folder / "frames.csv", ["frame", "t"], [[i, 2.0 * i] for i in range(k)])
    _meta(folder, kind="profile", field_label="c", x_label="x in µm")
    return folder


def frames_film(root, name="frames", k=4, size=(40, 30), unit_t="ps"):
    """PNG frames whose red channel encodes the frame number, a strain column, a stress curve."""
    from PIL import Image
    folder = Path(root) / name / "film"
    folder.mkdir(parents=True)
    rows = []
    for i in range(k):
        f = f"frame_{i:05d}.png"
        Image.new("RGB", size, (40 * i, 100, 200)).save(folder / f)
        rows.append([i, 10.0 * i, 0.05 * i, f])
    _csv(folder / "frames.csv", ["frame", "t", "strain", "file"], rows)
    _csv(folder / "curves.csv", ["t", "strain", "sigma_xx_GPa"],
         [[10.0 * j / 4, 0.05 * j / 4, 0.3 * j] for j in range(4 * (k - 1) + 1)])
    _meta(folder, kind="frames", unit_t=unit_t, sync_default="strain",
          columns={"t": {"label": "Zeit", "unit": unit_t}, "strain": {"label": "Dehnung", "unit": ""}})
    return folder


def board_for(panels, **top):
    b = {"version": 1, "size": [320, 180], "fps": 10, "duration_s": 2, "title": "Test σ µ ä",
         "sync": {"quantity": "t", "from": None, "to": None, "segments": []},
         "panels": panels, "captions": [], "footer": "Fußzeile"}
    b.update(top)
    return b
