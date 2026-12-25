"""Teaching polish round 3: one or more tests per item R3-S1 to R3-S9 of
specs/brief-teaching-polish.md, part "Round 3", "simfilm". Sources are written here from
the film contract in common.md, not with meso-kit."""
import csv
import importlib.util
import json
import math
import sys
import time
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "simfilm_sources_round3", Path(__file__).resolve().parent / "simfilm_sources.py")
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
        spec = importlib.util.spec_from_file_location("simfilm_film_round3", src.KIT_DIR / "film.py")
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


def coarsening(root, name="pf", times=(0.0, 1.0, 10.0, 100.0, 1000.0), curves_log=True, negative=False):
    """Like meso-kit phasefield: frames.csv t, step, log10_t (t = 0 written as log10 0.5),
    curves.csv t, log10_t, L_film, energy; unit_t Zeiteinheiten."""
    import numpy as np
    folder = Path(root) / name / "film"
    folder.mkdir(parents=True)
    lg = [math.log10(t) if t > 0 else math.log10(0.5) for t in times]
    np.save(folder / "field.npy", np.stack([np.full((8, 8), k, np.float32) for k in range(len(times))]))
    _csv(folder / "frames.csv", ["frame", "t", "step", "log10_t"],
         [[i, t, int(t), g] for i, (t, g) in enumerate(zip(times, lg))])
    ts = [0.0, 1.0, 3.0, 10.0, 30.0, 100.0, 300.0, 1000.0]
    head = ["t"] + (["log10_t"] if curves_log else []) + ["L_film", "energy"]
    rows = [[t] + ([math.log10(t) if t > 0 else math.log10(0.5)] if curves_log else [])
            + [2 + t ** 0.5, (-1 if negative else 1) / (1 + t)] for t in ts]
    _csv(folder / "curves.csv", head, rows)
    _meta(folder, kind="field", sync_default="log10_t", unit_t="Zeiteinheiten", cmap="RdBu_r",
          vmin=-1, vmax=5, extent=[0, 8, 0, 8], unit_xy="Gitterabständen", curve_default="L_film",
          columns={"log10_t": {"label": "log10 t", "unit": ""},
                   "L_film": {"label": "L", "unit": "Gitterabständen"}})
    return folder


def profile(root, name="prof", k=3, nx=101, vmin=None, vmax=None, data=None, step=True, dt=0.5):
    import numpy as np
    folder = Path(root) / name / "film"
    folder.mkdir(parents=True)
    x = np.linspace(0, 1000, nx)
    prof = data if data is not None else np.stack([np.where(x < 500, 1.0, 0.0)] * k)
    k = len(prof)
    np.save(folder / "profile.npy", np.asarray(prof, np.float32))
    np.save(folder / "reference.npy", np.asarray(prof, np.float32) * 0.0 + 0.5)
    np.save(folder / "x.npy", x)
    head = ["frame", "t"] + (["step"] if step else [])
    _csv(folder / "frames.csv", head, [[i, dt * i] + ([i] if step else []) for i in range(k)])
    _csv(folder / "curves.csv", ["t", "max_abs_c"], [[dt * i, 1.0 + i] for i in range(k)])
    extra = {} if vmin is None else {"vmin": vmin, "vmax": vmax}
    _meta(folder, kind="profile", unit_t="s", x_label="x in µm", field_label="c", **extra)
    return folder


def spins(root, name="ising", times=(0, 10, 20), n=8):
    import numpy as np
    folder = Path(root) / name / "film"
    folder.mkdir(parents=True)
    s = np.where(np.indices((n, n)).sum(axis=0) % 2 == 0, 1, -1).astype(np.float32)
    np.save(folder / "field.npy", np.stack([s * (1 if k % 2 == 0 else -1) for k in range(len(times))]))
    _csv(folder / "frames.csv", ["frame", "t", "absM"], [[i, t, t / 100] for i, t in enumerate(times)])
    _csv(folder / "curves.csv", ["t", "absM"], [[t, t / 100] for t in range(int(times[-1]) + 1)])
    _meta(folder, kind="field", unit_t="Sweeps", cmap="gray", vmin=-1, vmax=1, field_values=[-1, 1],
          extent=[0, n, 0, n], unit_xy="Gitterplätzen", curve_default="absM",
          columns={"absM": {"label": "|M|", "unit": ""}})
    return folder


def compose(film, panels, sources, tau_range, size=(1920, 1080), **top):
    b = board.validate(src.board_for(panels, size=list(size), **top))
    return film.Composer(b, size, film.load_sources(sources), tau_range)


PROF = [{"id": "p", "kind": "profile", "source": "p", "rect": [0, 0.1, 1, 0.7]}]


# ── R3-S1 captions and footer are measured ──────────────────────────────────

SENTENCE = ("Die Spannung fällt von 9,4 auf 1,5 GPa, weil Versetzungen durch den Kristall gleiten; "
            "der Kristall bricht dabei nicht, er verformt sich bleibend.")    # 145 characters: two lines


def test_r3_s1_captions_wrap_shrink_and_cut(tmp_path):
    film = _film_module()
    p = profile(tmp_path)
    caps = [{"from": 0.0, "to": 0.2, "text": "Kurz und klar."},
            {"from": 0.2, "to": 0.4, "text": SENTENCE},
            {"from": 0.4, "to": 0.6, "text": " ".join([SENTENCE] * 2)},          # 251 characters
            {"from": 0.6, "to": 0.8, "text": " ".join([SENTENCE] * 4)}]          # 503 characters
    comp = compose(film, PROF, {"p": p}, (0.0, 1.0), captions=caps)
    (t0, s0), (t1, s1), (t2, s2), (t3, s3) = comp.caption_fit
    assert (t0, s0) == ("Kurz und klar.", 22)
    assert s1 == 22 and t1.count("\n") == 1 and t1.replace("\n", " ") == SENTENCE
    assert 16 <= s2 < 22 and t2.count("\n") == 1 and not t2.endswith("…")
    assert s3 == 16 and t3.count("\n") == 1 and t3.endswith("…")
    assert set(comp.caption_cuts) == {3}
    r = comp.renderer
    for tau in (0.1, 0.3, 0.5, 0.7):
        comp.draw(tau)
        box = comp.caption.get_bbox_patch().get_window_extent(r)
        assert 0 < box.x0 and box.x1 < 1920                         # inside the frame width
    warns = {w["name"]: w for w in film.layout_warnings(comp)}
    assert set(warns) == {"caption_cut_3"}
    w = warns["caption_cut_3"]
    assert w["value"] < w["warn_lo"] and "captions[3]" in w["text"] and "16 pt" in w["text"]
    # line breaks written in the storyboard are kept
    comp = compose(film, PROF, {"p": p}, (0.0, 1.0),
                   captions=[{"from": 0.0, "to": 1.0, "text": "Zeile eins\nZeile zwei"}])
    assert comp.caption_fit == [("Zeile eins\nZeile zwei", 22)]


def test_r3_s1_footer_shrinks_then_is_cut(tmp_path):
    film = _film_module()
    p = profile(tmp_path)
    comp = compose(film, PROF, {"p": p}, (0.0, 1.0), footer="Kurze Fußzeile")
    assert comp.footer.get_fontsize() == 15 and comp.footer_cut is None
    comp = compose(film, PROF, {"p": p}, (0.0, 1.0), footer=SENTENCE + " " + SENTENCE[:50])    # 196
    assert 11 <= comp.footer.get_fontsize() < 15 and comp.footer_cut is None
    assert comp.footer.get_window_extent(comp.renderer).x1 < 1920
    long = " ".join([SENTENCE] * 3)
    comp = compose(film, PROF, {"p": p}, (0.0, 1.0), footer=long)
    assert comp.footer.get_fontsize() == 11 and comp.footer_cut.endswith("…")
    assert comp.footer.get_window_extent(comp.renderer).x1 < 1920
    assert [w["name"] for w in film.layout_warnings(comp)] == ["footer_cut"]


def test_r3_s1_caption_fit_is_fast(tmp_path):
    film = _film_module()
    p = profile(tmp_path)
    caps = [{"from": i / 40, "to": (i + 1) / 40, "text": " ".join([SENTENCE] * (1 + i % 3))}
            for i in range(40)]
    t0 = time.time()
    compose(film, PROF, {"p": p}, (0.0, 1.0), captions=caps)
    assert time.time() - t0 < 5.0           # measured 0.5 s; a word-by-word search took > 30 s


# ── R3-S2 new takes profile.ylim from meta.json ─────────────────────────────

def test_r3_s2_new_takes_profile_ylim_from_meta(tmp_path):
    pytest.importorskip("numpy")
    f = board.Film(profile(tmp_path, "a", vmin=-0.15, vmax=1.15))
    assert board.new_board([("a", f)])["panels"][0]["profile"]["ylim"] == [-0.15, 1.15]
    g = board.Film(profile(tmp_path, "b"))
    assert board.new_board([("b", g)])["panels"][0]["profile"]["ylim"] is None


# ── R3-S3 sync on log10_<c> ─────────────────────────────────────────────────

def test_r3_s3_new_draws_log_curve_against_c(tmp_path):
    pytest.importorskip("numpy")
    f = board.Film(coarsening(tmp_path))
    b = board.new_board([("pf", f)])
    assert b["sync"]["quantity"] == "log10_t"
    curve = b["panels"][1]["curve"]
    assert (curve["x"], curve["y"], curve["logx"], curve["logy"]) == ("t", "L_film", True, True)
    assert curve["xlabel"] == "t in Zeiteinheiten"
    # y with values below 0: no log y axis
    g = board.Film(coarsening(tmp_path, "neg", negative=True))
    meta = json.loads((g.dir / "meta.json").read_text())
    meta["curve_default"] = "energy"
    (g.dir / "meta.json").write_text(json.dumps(meta))
    curve = board.new_board([("neg", board.Film(g.dir))])["panels"][1]["curve"]
    assert (curve["x"], curve["logx"], curve["logy"]) == ("t", True, False)
    # a sync column that is not log10_<c>: as before
    h = board.Film(profile(tmp_path))
    curve = board.new_board([("p", h)])["panels"][1]["curve"]
    assert (curve["x"], curve["logx"], curve["logy"]) == ("t", False, False)


def test_r3_s3_readout_shows_c_as_ten_to_tau(tmp_path):
    film = _film_module()
    f = coarsening(tmp_path)
    panels = [{"id": "f", "kind": "field", "source": "s", "rect": [0, 0.1, 0.5, 0.8]}]
    b = src.board_for(panels, readout="tau")
    b["sync"]["quantity"] = "log10_t"
    b = board.validate(b)
    comp = film.Composer(b, (1920, 1080), film.load_sources({"s": f}), (math.log10(0.5), 3.0))
    # hand values: 10^2 = 100, 10^1.5 = 31.62..., 10^-0.301 = 0.5; three significant digits
    assert comp.readout_text(2.0) == "t = 100 Zeiteinheiten"
    assert comp.readout_text(1.5) == "t = 31.6 Zeiteinheiten"
    assert comp.readout_text(math.log10(0.5)) == "t = 0.500 Zeiteinheiten"
    b["lang"] = "de"
    comp = film.Composer(b, (1920, 1080), film.load_sources({"s": f}), (math.log10(0.5), 3.0))
    assert comp.readout_text(1.5) == "t = 31,6 Zeiteinheiten"
    # snapshot readout: the snapshot's own t from frames.csv (t = 0 for the first, not 0.5)
    b["readout"] = "snapshot"
    comp = film.Composer(b, (1920, 1080), film.load_sources({"s": f}), (math.log10(0.5), 3.0))
    assert comp.readout_text(-0.2) == "t = 0 Zeiteinheiten"
    assert comp.readout_text(1.9) == "t = 10,0 Zeiteinheiten"
    assert board.format_number(5468.0, "sig3") == "5468" and board.format_number(2e6, "sig3") == "2.00e+06"


# ── R3-S4 readout snapshot or tau ───────────────────────────────────────────

def _two_profiles(tmp_path, dt_b=0.5):
    a = profile(tmp_path, "a")                  # t = 0, 0.5, 1.0
    b = profile(tmp_path, "b", dt=dt_b)
    panels = [{"id": "a", "kind": "profile", "source": "a", "rect": [0, 0.1, 0.5, 0.8]},
              {"id": "b", "kind": "profile", "source": "b", "rect": [0.5, 0.1, 0.5, 0.8]}]
    return panels, {"a": a, "b": b}


def test_r3_s4_readout_snapshot_is_default_for_shared_frame_times(tmp_path):
    film = _film_module()
    panels, sources = _two_profiles(tmp_path)
    comp = compose(film, panels, sources, (0.0, 1.0))
    assert comp.readout_plan["mode"] == "snapshot"
    # at tau 0.74 both profiles show the snapshot at t = 0.5; snapshots 0.5 apart: 1 decimal
    assert comp.readout_text(0.74) == "t = 0.5 s"
    assert comp.readout_text(1.0) == "t = 1.0 s"
    comp = compose(film, panels, sources, (0.0, 1.0), readout="tau")
    assert comp.readout_plan["mode"] == "tau" and comp.readout_text(0.74) == "t = 0.74 s"
    # different frame times: tau, unless the storyboard asks for snapshot (first image panel)
    panels, sources = _two_profiles(tmp_path / "x", dt_b=0.4)
    comp = compose(film, panels, sources, (0.0, 1.0))
    assert comp.readout_plan["mode"] == "tau"
    comp = compose(film, panels, sources, (0.0, 1.0), readout="snapshot")
    assert comp.readout_plan["panel"] == "a" and comp.readout_text(0.74) == "t = 0.5 s"
    with pytest.raises(board.BoardError, match=r"^readout: must be one of snapshot, tau"):
        board.validate(src.board_for(panels, readout="frame"))


def test_r3_s4_blended_fields_keep_the_tau_readout(tmp_path):
    pytest.importorskip("numpy")
    f = board.Film(coarsening(tmp_path))
    panels = [{"id": "f", "kind": "field", "source": "s", "rect": [0, 0.1, 0.5, 0.8]}]
    b = board.validate(src.board_for(panels))
    assert board.readout_mode(b, {"s": f})[0] == "tau"                  # interpolate defaults to true
    panels[0]["field"] = {"interpolate": False}
    b = board.validate(src.board_for(panels))
    assert board.readout_mode(b, {"s": f})[0] == "snapshot"
    g = board.Film(spins(tmp_path))                                     # field_values: never blended
    panels = [{"id": "f", "kind": "field", "source": "s", "rect": [0, 0.1, 0.5, 0.8]}]
    assert board.readout_mode(board.validate(src.board_for(panels)), {"s": g})[0] == "snapshot"


# ── R3-S5 profile.legend_loc ────────────────────────────────────────────────

def test_r3_s5_profile_legend_from_all_profiles_and_explicit(tmp_path):
    film = _film_module()
    import numpy as np
    x = np.linspace(0, 1000, 101)
    # frame 0 is 0 everywhere; later frames rise to 1 on the right half; the left half stays
    # 0 (the reference is 0.5 everywhere). Over the whole film only the upper left is free.
    data = np.stack([np.where(x > 500, k / 4, 0.0) for k in range(5)])
    p = profile(tmp_path, data=data)
    panel = {"id": "p", "kind": "profile", "source": "p", "rect": [0, 0.1, 1, 0.8],
             "profile": {"ylim": [-0.1, 1.1]}}
    comp = compose(film, [panel], {"p": p}, (0.0, 2.0))
    assert comp.panels[0].legend_loc == "upper left"
    # mirrored: the left half rises. Frame 0 alone would leave upper left free (first in
    # order); over the whole film only the upper right is free
    q = profile(tmp_path, "mirror", data=data[:, ::-1].copy())
    comp = compose(film, [panel], {"p": q}, (0.0, 2.0))
    assert comp.panels[0].legend_loc == "upper right"
    panel["profile"]["legend_loc"] = "lower right"
    comp = compose(film, [panel], {"p": p}, (0.0, 2.0))
    assert comp.panels[0].legend_loc == "lower right"
    panel["profile"]["legend_loc"] = "outside"
    comp = compose(film, [panel], {"p": p}, (0.0, 2.0))
    leg = comp.panels[0].legend.get_window_extent(comp.renderer)
    assert leg.x0 >= comp.panels[0].ax.get_window_extent(comp.renderer).x1
    panel["profile"]["legend_loc"] = "middle"
    with pytest.raises(board.BoardError, match=r"profile.legend_loc: must be one of"):
        board.validate(src.board_for([panel]))
    # an unstable profile (values up to 5e6, fixed ylim) is scored quickly
    wild = np.stack([np.where(x > 500, 1.0, 0.0) * (1 + (-1) ** np.arange(101) * 10.0 ** k) for k in range(7)])
    q = profile(tmp_path, "wild", data=wild)
    t0 = time.time()
    comp = compose(film, [{"id": "p", "kind": "profile", "source": "p", "rect": [0, 0.1, 1, 0.8],
                           "profile": {"ylim": [-0.6, 1.6]}}], {"p": q}, (0.0, 3.0))
    assert time.time() - t0 < 5.0 and comp.panels[0].legend_loc in film.LEGEND_CANDIDATES


# ── R3-S6 the frames-per-second warning names its cause ────────────────────

def test_r3_s6_sparse_warning_text(tmp_path):
    pytest.importorskip("numpy")
    panels = [{"id": "p", "kind": "profile", "source": "p", "rect": [0, 0.1, 1, 0.8]}]
    b = board.validate(src.board_for(panels, duration_s=20))
    one = board.Film(profile(tmp_path, "one"))                   # step 0, 1, 2
    (w,) = board.sparse_warnings(b, {"p": one}, 0.0, 1.0)
    assert "already one frame per step" in w["text"] and "film the source more densely" not in w["text"]
    other = board.Film(profile(tmp_path, "other", step=False))
    (w,) = board.sparse_warnings(b, {"p": other}, 0.0, 1.0)
    assert "film the source more densely" in w["text"] and "blends" not in w["text"]
    f = board.Film(coarsening(tmp_path))                          # step 0, 1, 10, ...: not one per step
    fpanels = [{"id": "f", "kind": "field", "source": "f", "rect": [0, 0.1, 1, 0.8]}]
    b = board.validate(src.board_for(fpanels, duration_s=20))
    b["sync"]["quantity"] = "log10_t"
    (w,) = board.sparse_warnings(b, {"f": f}, -0.30103, 3.0)
    assert "more densely" in w["text"] and "blends of the two neighbouring snapshots" in w["text"]
    fpanels[0]["field"] = {"interpolate": False}
    (w,) = board.sparse_warnings(b, {"f": f}, -0.30103, 3.0)
    assert "blends" not in w["text"]


# ── R3-S7 guide x_range, guides inside the y limits ─────────────────────────

def _guide_panel(guides, ylim=None):
    curve = {"x": "t", "y": "L_film", "logx": True, "logy": True, "guides": guides}
    if ylim:
        curve["ylim"] = ylim
    return [{"id": "c", "kind": "curve", "source": "s", "rect": [0, 0.1, 1, 0.8], "curve": curve}]


def test_r3_s7_guide_x_range_and_y_limits(tmp_path):
    film = _film_module()
    f = coarsening(tmp_path)                        # L_film = 2 + sqrt(t), t = 1 .. 1000
    comp = compose(film, _guide_panel([{"slope": 0.5, "x_range": [10, 500], "at": [100, 10]}]),
                   {"s": f}, (1.0, 1000.0))
    (g,) = [ln for ln in comp.panels[0].ax.lines if hasattr(ln, "guide_label")]
    x, y = g.get_data()
    assert list(x) == [10, 500]
    assert y[0] == pytest.approx(10 * (10 / 100) ** 0.5) and y[1] == pytest.approx(10 * 5 ** 0.5)
    # ylim 3..20: the line y = 10 (x / 100)^0.5 leaves it at x = 9 and x = 400 (hand values)
    comp = compose(film, _guide_panel([{"slope": 0.5, "x_range": [1, 1000], "at": [100, 10]}], [3, 20]),
                   {"s": f}, (1.0, 1000.0))
    (g,) = [ln for ln in comp.panels[0].ax.lines if hasattr(ln, "guide_label")]
    x, y = g.get_data()
    assert x[0] == pytest.approx(9.0) and x[1] == pytest.approx(400.0)
    assert y[0] == pytest.approx(3.0) and y[1] == pytest.approx(20.0)
    assert not film.layout_warnings(comp) or all(not w["name"].startswith("guide") for w in film.layout_warnings(comp))
    # a guide entirely outside the y limits is not drawn and warned about
    comp = compose(film, _guide_panel([{"slope": 0.5, "at": [100, 1000]}], [3, 20]), {"s": f}, (1.0, 1000.0))
    assert not [ln for ln in comp.panels[0].ax.lines if hasattr(ln, "guide_label")]
    assert [w["name"] for w in film.layout_warnings(comp)] == ["guide_hidden_c_0"]
    bad = src.board_for(_guide_panel([{"slope": 0.5, "x_range": [100, 10]}]))
    with pytest.raises(board.BoardError, match=r"guides\[0\].x_range: needs \[x0, x1\]"):
        board.validate(bad)


# ── R3-S8 missing glyphs ────────────────────────────────────────────────────

def test_r3_s8_missing_glyph_is_a_warn_check(tmp_path):
    film = _film_module()
    p = profile(tmp_path)
    caps = [{"from": 0.0, "to": 1.0, "text": "σ꜀ in GPa"}]           # U+A700 is not in DejaVu Sans
    comp = compose(film, PROF, {"p": p}, (0.0, 1.0), captions=caps)
    assert comp.missing_glyphs == ["꜀"]
    (w,) = [w for w in film.layout_warnings(comp) if w["name"] == "glyph_missing"]
    assert "U+A700" in w["text"] and "MODIFIER LETTER CHINESE TONE YIN PING" in w["text"]
    check = main.warning_checks({"warnings": [w]})[0]
    assert check["status"] == "warn"
    comp = compose(film, PROF, {"p": p}, (0.0, 1.0), captions=[{"from": 0.0, "to": 1.0, "text": "σ_xx in GPa, µm, ä ö ü ß"}])
    assert comp.missing_glyphs == []
    assert all(w["name"] != "glyph_missing" for w in film.layout_warnings(comp))


# ── R3-S9 discrete colour bar ───────────────────────────────────────────────

def test_r3_s9_field_values_get_one_patch_per_value(tmp_path):
    film = _film_module()
    f = spins(tmp_path)
    comp = compose(film, [{"id": "f", "kind": "field", "source": "s", "rect": [0, 0.1, 0.5, 0.8]}],
                   {"s": f}, (0.0, 20.0))
    panel = comp.panels[0]
    assert panel.cbar.cmap.N == 2 and list(panel.cbar.get_ticks()) == [-1.0, 1.0]
    # the pixels keep their colours: -1 black, +1 white (gray map over -1..1)
    assert panel.im.cmap(panel.im.norm(-1.0))[:3] == pytest.approx((0, 0, 0))
    assert panel.im.cmap(panel.im.norm(1.0))[:3] == pytest.approx((1, 1, 1))
    # the rendered colour bar holds two colours along its length, not a gradient
    rgb = comp.draw(5.0)
    box = panel.cax.get_window_extent(comp.renderer)
    xc = int((box.x0 + box.x1) / 2)
    rows = range(int(1080 - box.y1) + 3, int(1080 - box.y0) - 3)
    colours = {tuple(rgb[r, xc]) for r in rows}
    greys = {c for c in colours if 20 < c[0] < 235}
    assert len(greys) <= 3                       # only the divider and edge pixels, no ramp
    assert (0, 0, 0) in colours and (255, 255, 255) in colours
    # a continuous field keeps its gradient
    g = coarsening(tmp_path)
    comp = compose(film, [{"id": "f", "kind": "field", "source": "s", "rect": [0, 0.1, 0.5, 0.8]}],
                   {"s": g}, (0.0, 1000.0))
    assert comp.panels[0].cbar.cmap.N >= 256


# ── skill text ──────────────────────────────────────────────────────────────

def test_r3_skill_text_names_the_new_options():
    text = " ".join(main.SKILL_MD_CONTENT.split())
    for needle in ("caption_cut_N", "footer_cut", "glyph_missing", "`readout`", "`x_range`",
                   "`profile.legend_loc`", "log10_", "already one frame per step",
                   "about 116 characters", "patch"):
        assert needle in text, needle


def test_skill_text_lists_every_warning_and_counts_the_look_ones():
    import re
    kit = Path(__file__).resolve().parent.parent
    stems = set()
    for name in ("film.py", "themes.py", "board.py", "worker.py"):
        for m in re.finditer(r'"name": f?"([a-z_]+)(?:\{[^"]*)?"', (kit / name).read_text(encoding="utf-8")):
            stems.add(m.group(1).rstrip("_"))
    warn = {x for x in stems if x.startswith(("frames_per_s", "scale", "fill", "title_cut", "caption_", "footer_cut",
                                              "glyph_missing", "guide_hidden", "legend_covers", "theme_",
                                              "logo_contrast", "frames_white", "frames_dark", "text_outside"))}
    text = " ".join(main.SKILL_MD_CONTENT.split())
    assert len(warn) >= 12, warn
    for stem in warn:
        assert f"`{stem}" in text, stem
    look = [x for x in warn if x.startswith(("theme_", "logo_", "frames_white", "frames_dark"))]
    words = {4: "four", 5: "five", 6: "six", 7: "seven"}
    assert f"The look adds {words[len(look)]} more" in text
