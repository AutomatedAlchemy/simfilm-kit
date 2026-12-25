"""Three small synthetic film/ folders, one per source kind, following the contract in
`docs/film.md` of the simrun repository: a diffusing profile, a coarsening field and PNG frames of a tensile bar with a
stress curve. Used by `simfilm-kit demo` and by the tests. Runs under the engine python.
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import numpy as np


def _write_csv(path: Path, header: list, rows: list) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def _write_meta(folder: Path, meta: dict) -> None:
    (folder / "meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False) + "\n",
                                      encoding="utf-8")


def _erfc(x: np.ndarray) -> np.ndarray:
    return np.array([math.erfc(v) for v in np.ravel(x)]).reshape(np.shape(x))


def diffusion_profile(folder, r: float = 0.4, snapshots: int = 61, nx: int = 201,
                      t_end: float = 100.0, name: str = "diffusion") -> Path:
    """Explicit Euler (FTCS) for c_t = D c_xx, D = 1 µm²/s, step at x = 0, erf reference.
    r = D dt / dx² above 0.5 grows an oscillation, as in the lecture."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    D = 1.0
    x = np.linspace(-50.0, 50.0, nx)
    dx = x[1] - x[0]
    dt = r * dx * dx / D
    steps = int(round(t_end / dt))
    save = np.unique(np.round(np.linspace(0, steps, snapshots)).astype(int))
    c = np.where(x < 0, 1.0, 0.0)
    c[x == 0] = 0.5
    prof, ref, times = [], [], []
    for n in range(steps + 1):
        if n in save:
            t = n * dt
            times.append(t)
            prof.append(np.clip(c, -5, 5).astype(np.float32))
            exact = (0.5 * _erfc(x / (2 * math.sqrt(D * t))) if t > 0
                     else np.where(x < 0, 1.0, np.where(x == 0, 0.5, 0.0)))
            ref.append(np.asarray(exact, np.float32))
        lap = np.zeros_like(c)
        lap[1:-1] = c[2:] - 2 * c[1:-1] + c[:-2]
        c = c + r * lap
    np.save(folder / "profile.npy", np.array(prof, np.float32))
    np.save(folder / "reference.npy", np.array(ref, np.float32))
    np.save(folder / "x.npy", x)
    _write_csv(folder / "frames.csv", ["frame", "t"], [[i, f"{t:.6g}"] for i, t in enumerate(times)])
    _write_meta(folder, {
        "version": 1, "kit": "simfilm-demo", "run": name,
        "title": f"explicit, r = {r:g}", "kind": "profile", "unit_t": "s", "sync_default": "t",
        "columns": {"t": {"label": "time", "unit": "s"}},
        "field_label": "concentration c", "x_label": "x in µm"})
    return folder


def coarsening_field(folder, n: int = 128, steps: int = 800, dt: float = 0.5, snapshots: int = 49,
                     seed: int = 7, name: str = "coarsening") -> Path:
    """Allen-Cahn phi_t = phi - phi³ + lap(phi), semi-implicit spectral; L(t) from the
    interface length. Snapshots at times spaced like t ~ k²; curves.csv every step."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    phi = 0.05 * rng.standard_normal((n, n))
    k = 2 * np.pi * np.fft.fftfreq(n)
    k2 = k[:, None] ** 2 + k[None, :] ** 2
    save = sorted(set(int(round(steps * (i / (snapshots - 1)) ** 2)) for i in range(snapshots)))
    field, times, curve = [], [], []

    def size(p):
        s = p > 0
        walls = np.count_nonzero(s != np.roll(s, 1, 0)) + np.count_nonzero(s != np.roll(s, 1, 1))
        return 2.0 * n * n / max(walls, 1)

    for step in range(steps + 1):
        t = step * dt
        if step in save:
            field.append(phi.astype(np.float32))
            times.append(t)
        if step > 0:
            curve.append((t, size(phi)))
        rhs = np.fft.fft2(phi) + dt * np.fft.fft2(phi - phi ** 3)
        phi = np.real(np.fft.ifft2(rhs / (1 + dt * k2)))
    np.save(folder / "field.npy", np.array(field, np.float32))
    _write_csv(folder / "frames.csv", ["frame", "t"], [[i, f"{t:g}"] for i, t in enumerate(times)])
    _write_csv(folder / "curves.csv", ["t", "L"], [[f"{t:g}", f"{L:.5g}"] for t, L in curve])
    _write_meta(folder, {
        "version": 1, "kit": "simfilm-demo", "run": name, "title": "Allen-Cahn, N = %d" % n,
        "kind": "field", "unit_t": "", "sync_default": "t",
        "columns": {"t": {"label": "t", "unit": ""}, "L": {"label": "L", "unit": ""}},
        "field_label": "φ", "cmap": "RdBu_r", "vmin": -1.0, "vmax": 1.0,
        "extent": [0, n, 0, n], "unit_xy": "", "x_label": "x", "y_label": "y"})
    return folder


def stress(strain: np.ndarray) -> np.ndarray:
    """A made-up stress-strain curve in GPa: elastic to 0.04, then hardening with drops."""
    e = np.asarray(strain, float)
    s = np.where(e < 0.04, 100.0 * e, 4.0 + 2.0 * (1 - np.exp(-(e - 0.04) / 0.03)))
    saw = np.where(e > 0.05, 0.35 * ((e - 0.05) / 0.025 % 1.0), 0.0)
    return s - saw


def tensile_frames(folder, frames: int = 41, size=(320, 240), name: str = "tensile") -> Path:
    """PNG frames of a stretched bar of atoms, frames.csv with t and strain, curves.csv
    with t, strain and sigma_xx_GPa (dense)."""
    from PIL import Image, ImageDraw
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    w, h = size
    rate = 1e-3                      # strain per ps
    strains = np.linspace(0.0, 0.2, frames)
    rows = []
    for i, e in enumerate(strains):
        img = Image.new("RGB", (w, h), (20, 23, 28))      # #14171c, the background of the dark theme
        d = ImageDraw.Draw(img)
        nx, ny = 14, 7
        span = 0.62 * w * (1 + e)
        x0 = (w - span) / 2
        for ix in range(nx):
            u = ix / (nx - 1)
            neck = 1 - 2.2 * max(e - 0.06, 0) * math.exp(-((u - 0.5) / 0.18) ** 2)
            for iy in range(ny):
                v = (iy - (ny - 1) / 2) / ((ny - 1) / 2)
                cx = x0 + u * span
                cy = h / 2 + v * 0.3 * h * neck
                rr = 7
                col = (226, 170, 64) if abs(u - 0.5) < 0.12 and e > 0.06 else (110, 170, 230)
                d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=col)
        fname = f"frame_{i:05d}.png"
        img.save(folder / fname)
        rows.append([i, f"{e / rate:g}", f"{e:.6f}", fname])
    _write_csv(folder / "frames.csv", ["frame", "t", "strain", "file"], rows)
    dense = np.linspace(0.0, 0.2, 401)
    _write_csv(folder / "curves.csv", ["t", "strain", "sigma_xx_GPa"],
               [[f"{e / rate:g}", f"{e:.6f}", f"{s:.5f}"] for e, s in zip(dense, stress(dense))])
    _write_meta(folder, {
        "version": 1, "kit": "simfilm-demo", "run": name, "title": "tensile test (demo)",
        "kind": "frames", "unit_t": "ps", "sync_default": "strain",
        "columns": {"t": {"label": "time", "unit": "ps"}, "strain": {"label": "strain", "unit": ""}}})
    return folder


def write_all(root) -> dict:
    """The three demo sources below root; returns {name: film folder}."""
    root = Path(root)
    return {
        "diffusion": diffusion_profile(root / "diffusion" / "film"),
        "coarsening": coarsening_field(root / "coarsening" / "film"),
        "tensile": tensile_frames(root / "tensile" / "film"),
    }
