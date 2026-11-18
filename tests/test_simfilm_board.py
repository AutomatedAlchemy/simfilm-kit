"""Storyboard validation, the sync mapping and the frame choice. Standard library only,
except the tests that write .npy files (numpy, skipped without it)."""
import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "simfilm_sources_board", Path(__file__).resolve().parent / "simfilm_sources.py")
src = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = src
_spec.loader.exec_module(src)
board = src.load_board()


def good_board():
    return src.board_for([
        {"id": "a", "kind": "field", "source": "x:y", "rect": [0.0, 0.1, 0.5, 0.8],
         "field": {"cmap": "RdBu_r", "vmin": -1, "vmax": 1, "interpolate": True}},
        {"id": "b", "kind": "curve", "source": "x:y", "rect": [0.5, 0.1, 0.5, 0.8],
         "curve": {"x": "t", "y": "L", "logx": True, "logy": True,
                   "guides": [{"slope": 0.3333, "label": "1/3"}]}},
        {"id": "c", "kind": "text", "rect": [0.0, 0.9, 1.0, 0.1], "text": {"body": "σ in GPa"}},
    ], captions=[{"from": 0.0, "to": 0.5, "text": "elastisch"}])


def test_good_board_passes():
    assert board.validate(good_board())["version"] == 1


BAD = [
    (lambda b: b.update(version=2), "version"),
    (lambda b: b.update(size=[1921, 1080]), "size"),
    (lambda b: b.update(size=[1920]), "size"),
    (lambda b: b.update(fps=0), "fps"),
    (lambda b: b.update(duration_s="20"), "duration_s"),
    (lambda b: b.update(colour="red"), "storyboard.colour"),
    (lambda b: b["sync"].update(quantity=""), "sync.quantity"),
    (lambda b: b["sync"].update({"from": 1.0, "to": 0.5}), "sync.to"),
    (lambda b: b["sync"].update(segments=[{"until": 0.5, "share": 0.7}, {"until": 0.4, "share": 0.1}]),
     "sync.segments[1].until"),
    (lambda b: b["sync"].update(segments=[{"until": 0.5, "share": 0.7}, {"until": 0.8, "share": 0.6}]),
     "sync.segments"),
    (lambda b: b["sync"].update(segments=[{"until": 0.5, "share": -0.1}]), "sync.segments[0].share"),
    (lambda b: b.update(panels=[]), "panels"),
    (lambda b: b["panels"][1].update(id="a"), "panels[1].id"),
    (lambda b: b["panels"][0].update(kind="movie"), "panels[0].kind"),
    (lambda b: b["panels"][0].update(source=None), "panels[0].source"),
    (lambda b: b["panels"][2].update(source="x:y"), "panels[2].source"),
    (lambda b: b["panels"][0].update(rect=[0.0, 0.1, 0.5]), "panels[0].rect"),
    (lambda b: b["panels"][0].update(rect=[0.6, 0.1, 0.5, 0.8]), "panels[0].rect"),
    (lambda b: b["panels"][1].update(rect=[0.4, 0.1, 0.5, 0.8]), "panels[1].rect"),
    (lambda b: b["panels"][0]["field"].update(vmin=2), "panels[0].field.vmax"),
    (lambda b: b["panels"][0]["field"].update(interpolate="yes"), "panels[0].field.interpolate"),
    (lambda b: b["panels"][0]["field"].update(colour="x"), "panels[0].field.colour"),
    (lambda b: b["panels"][1]["curve"].update(y=None), "panels[1].curve.y"),
    (lambda b: b["panels"][1]["curve"].update(logy=False), "panels[1].curve.guides"),
    (lambda b: b["panels"][1]["curve"].update(guides=[{"label": "x"}]), "panels[1].curve.guides[0].slope"),
    (lambda b: b["panels"][1]["curve"].update(xscale=0), "panels[1].curve.xscale"),
    (lambda b: b["panels"][2].update(text={"body": 3}), "panels[2].text.body"),
    (lambda b: b["captions"][0].update(to=0.0), "captions[0].to"),
    (lambda b: b["captions"][0].update(text=None), "captions[0].text"),
    (lambda b: b["panels"][0]["field"].update(cmap="nosuchmap"), "panels[0].field.cmap"),
    (lambda b: b["sync"].update(mixed_units="yes"), "sync.mixed_units"),
]


def test_known_colour_maps():
    assert board.known_cmap("viridis") and board.known_cmap("RdBu_r") and board.known_cmap("gray")
    assert not board.known_cmap("nosuchmap") and not board.known_cmap("viridis_rr")


@pytest.mark.parametrize("change,field", BAD)
def test_each_wrong_field_is_named(change, field):
    b = copy.deepcopy(good_board())
    change(b)
    with pytest.raises(board.BoardError) as err:
        board.validate(b)
    assert str(err.value).startswith(field + ":") or str(err.value).startswith(field + "."), str(err.value)


def test_overlap_names_both_panels():
    b = good_board()
    b["panels"][1]["rect"] = [0.45, 0.2, 0.5, 0.5]
    with pytest.raises(board.BoardError, match=r"panels\[1\].rect: panel 'b' overlaps panel 'a'"):
        board.validate(b)


def test_touching_panels_do_not_overlap():
    assert board.overlap([0, 0, 0.5, 1], [0.5, 0, 0.5, 1]) == 0
    assert board.overlap([0, 0, 0.5, 0.5], [0.25, 0.25, 0.5, 0.5]) == pytest.approx(0.0625)


# ── tau mapping, hand values ────────────────────────────────────────────────

def test_tau_without_segments_is_linear():
    kn = board.knots({"sync": {"segments": []}}, 2.0, 6.0)
    assert board.tau_series(5, kn) == pytest.approx([2.0, 3.0, 4.0, 5.0, 6.0])


def test_tau_with_one_segment():
    # until 0.2 takes 50 % of the film; the rest (0.2..1.0) takes the other 50 %.
    kn = board.knots({"sync": {"segments": [{"until": 0.2, "share": 0.5}]}}, 0.0, 1.0)
    taus = board.tau_series(11, kn)          # fractions 0, 0.1, ..., 1
    assert taus[0] == 0.0
    assert taus[1] == pytest.approx(0.04)    # 0.1 / 0.5 * 0.2
    assert taus[5] == pytest.approx(0.2)
    assert taus[8] == pytest.approx(0.2 + 0.6 * 0.8)   # (0.8 - 0.5) / 0.5 = 0.6 of the rest
    assert taus[10] == pytest.approx(1.0)


def test_tau_with_two_segments_ending_at_to():
    seg = [{"until": 0.05, "share": 0.4}, {"until": 0.20, "share": 0.6}]
    kn = board.knots({"sync": {"segments": seg}}, 0.0, 0.2)
    assert board.tau_at(0.2, kn) == pytest.approx(0.025)
    assert board.tau_at(0.4, kn) == pytest.approx(0.05)
    assert board.tau_at(0.7, kn) == pytest.approx(0.125)
    assert board.tau_at(1.0, kn) == pytest.approx(0.2)


def test_segments_that_do_not_fit_the_range():
    with pytest.raises(board.BoardError, match="add up to 1"):
        board.knots({"sync": {"segments": [{"until": 1.0, "share": 0.5}]}}, 0.0, 1.0)
    with pytest.raises(board.BoardError, match="whole duration"):
        board.knots({"sync": {"segments": [{"until": 0.5, "share": 1.0}]}}, 0.0, 1.0)
    with pytest.raises(board.BoardError, match=r"segments\[0\].until"):
        board.knots({"sync": {"segments": [{"until": 2.0, "share": 0.5}]}}, 0.0, 1.0)


def test_frame_choice_rule():
    v = [0.0, 1.0, 2.0, 4.0]
    assert board.choose(v, -1.0) == (0, 0.0, False)    # before the first: the first
    assert board.choose(v, 0.0) == (0, 0.0, False)
    assert board.choose(v, 0.999) == (0, pytest.approx(0.999), False)
    assert board.choose(v, 1.0) == (1, 0.0, False)     # last value <= tau
    assert board.choose(v, 3.0) == (2, 0.5, False)     # halfway between 2 and 4
    assert board.choose(v, 4.0) == (3, 0.0, False)
    assert board.choose(v, 9.0) == (3, 0.0, True)      # ended: holds the last frame


def test_frame_count_and_draft_settings():
    b = good_board()
    assert board.output_settings(b, False)["frames"] == 20
    d = board.output_settings(b, True)
    assert d["size"] == [854, 480] and d["fps"] == 15 and d["frames"] == 30


def test_grid_rects_never_overlap():
    for n in range(1, 8):
        for curves in range(0, 3):
            rects = board.grid(n, curves)
            assert len(rects) == n + curves
            for i in range(len(rects)):
                x, y, w, h = rects[i]
                assert 0 <= x and 0.08 <= y and x + w <= 1 and y + h <= 0.921
                for j in range(i + 1, len(rects)):
                    assert board.overlap(rects[i], rects[j]) == 0


def test_npy_header_without_numpy(tmp_path):
    # a hand-written version 1.0 header: magic, version, header length, dict, padding
    head = "{'descr': '<f4', 'fortran_order': False, 'shape': (3, 4, 5), }"
    head += " " * (64 - 10 - len(head) - 1) + "\n"
    data = b"\x93NUMPY\x01\x00" + len(head).to_bytes(2, "little") + head.encode("latin1")
    (tmp_path / "f.npy").write_bytes(data + bytes(3 * 4 * 5 * 4))
    assert board.npy_shape(tmp_path / "f.npy") == ("<f4", (3, 4, 5))


# ── film folders and new (synthetic sources) ────────────────────────────────

def test_film_reads_all_three_kinds(tmp_path):
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    f = board.Film(src.field_film(tmp_path))
    assert f.kind == "field" and f.n == 3 and f.files_ok() == []
    assert f.info()["size"] == [3, 4, 6]
    p = board.Film(src.profile_film(tmp_path))
    assert p.kind == "profile" and p.info()["reference"] is True
    fr = board.Film(src.frames_film(tmp_path))
    assert fr.info()["size"] == [40, 30]
    assert fr.info()["columns"]["strain"]["max"] == pytest.approx(0.15)


def test_missing_sync_column_names_the_columns(tmp_path):
    pytest.importorskip("numpy")
    folder = src.field_film(tmp_path)
    b = src.board_for([{"id": "a", "kind": "field", "source": "s", "rect": [0, 0.1, 1, 0.8]}])
    b["sync"]["quantity"] = "strain"
    with pytest.raises(board.BoardError, match=r"no sync column 'strain'.*it has: frame, t"):
        board.check_sources(board.validate(b), {"s": board.Film(folder)})


def test_kind_mismatch_is_refused(tmp_path):
    pytest.importorskip("numpy")
    folder = src.profile_film(tmp_path)
    b = src.board_for([{"id": "a", "kind": "field", "source": "s", "rect": [0, 0.1, 1, 0.8]}])
    with pytest.raises(board.BoardError, match=r"panels\[0\].kind"):
        board.check_sources(board.validate(b), {"s": board.Film(folder)})


def test_default_range_spans_all_sources(tmp_path):
    pytest.importorskip("numpy")
    a = board.Film(src.field_film(tmp_path, "a", times=(0.0, 1.0, 3.0)))
    p = board.Film(src.profile_film(tmp_path, "p", k=5))          # t = 0 .. 8
    b = src.board_for([{"id": "a", "kind": "field", "source": "a", "rect": [0, 0.1, 0.5, 0.8]},
                       {"id": "p", "kind": "profile", "source": "p", "rect": [0.5, 0.1, 0.5, 0.8]}])
    assert board.check_sources(board.validate(b), {"a": a, "p": p}) == {
        "from": 0.0, "to": 8.0, "unit": "s", "warnings": [], "notes": []}


def test_new_on_all_three_kinds(tmp_path, capsys):
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    main = src.load_main()
    dirs = [src.profile_film(tmp_path), src.field_film(tmp_path), src.frames_film(tmp_path)]
    out = tmp_path / "board.json"
    # t in s (profile, field) and in ps (frames): refused, each source named with its unit
    assert main.main(["new", *map(str, dirs), "-o", str(out), "--sync", "t", "--title", "Drei"]) == 1
    err = capsys.readouterr().err
    assert "different units" in err and "(t in ps)" in err and "(t in s)" in err
    assert not out.exists()
    assert main.main(["new", *map(str, dirs), "-o", str(out), "--sync", "t", "--title", "Drei",
                      "--mixed-units"]) == 0
    assert "warning: mixed units" in capsys.readouterr().err
    b = json.loads(out.read_text(encoding="utf-8"))
    board.validate(b)
    kinds = [p["kind"] for p in b["panels"]]
    assert kinds[:3] == ["profile", "field", "frames"]
    # field has curves.csv with L, frames has sigma_xx_GPa: two different y, two curve panels
    curves = [p for p in b["panels"] if p["kind"] == "curve"]
    assert sorted(p["curve"]["y"] for p in curves) == ["L", "sigma_xx_GPa"]
    assert b["title"] == "Drei" and b["sync"]["quantity"] == "t" and b["sync"]["mixed_units"] is True
    assert b["panels"][0]["source"] == str(dirs[0].resolve())
    # same y column: one panel with two series
    out2 = tmp_path / "board2.json"
    f2 = src.field_film(tmp_path, name="field2")
    assert main.main(["new", str(dirs[1]), str(f2), "-o", str(out2)]) == 0
    b2 = json.loads(out2.read_text(encoding="utf-8"))
    curves = [p for p in b2["panels"] if p["kind"] == "curve"]
    assert len(curves) == 1 and len(curves[0]["curve"]["series"]) == 1
    # sync on a column one source lacks: error that lists its columns
    assert main.main(["new", str(dirs[1]), str(dirs[2]), "-o", str(tmp_path / "b3.json"),
                      "--sync", "strain"]) == 1
    assert "has no column 'strain'" in capsys.readouterr().err


def test_shipped_example_storyboard_is_valid():
    path = Path(__file__).resolve().parent.parent / "data" / "demo-storyboard.json"
    b = board.validate(json.loads(path.read_text(encoding="utf-8")))
    assert {p["kind"] for p in b["panels"]} == {"field", "text", "curve"}


def test_unit_suffix_in_column_names():
    assert board.split_unit("sigma_xx_GPa") == ("sigma_xx", "GPa")
    assert board.split_unit("temp_K") == ("temp", "K")
    assert board.split_unit("sigma_xx") == ("sigma_xx", "")
    assert board.split_unit("L") == ("L", "")
    meta = {"unit_t": "ps", "columns": {"strain": {"label": "Dehnung", "unit": ""}}}
    assert board.axis_label(meta, "sigma_xx_GPa") == "sigma_xx in GPa"
    assert board.axis_label(meta, "strain") == "Dehnung"
    assert board.axis_label(meta, "t") == "t in ps"


# ── units of the sync quantity ──────────────────────────────────────────────

def _two_panel(a_spec, b_spec, **sync):
    b = src.board_for([{"id": "a", "kind": "field", "source": a_spec, "rect": [0, 0.1, 0.5, 0.8]},
                       {"id": "r", "kind": "frames", "source": b_spec, "rect": [0.5, 0.1, 0.5, 0.8]}])
    b["sync"].update(sync)
    return board.validate(b)


def test_mixed_units_are_refused_unless_allowed(tmp_path):
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    films = {"f": board.Film(src.field_film(tmp_path)),                 # t in s
             "r": board.Film(src.frames_film(tmp_path, unit_t="MCS"))}  # t in MCS
    with pytest.raises(board.BoardError, match=r"different units.*f \(t in s\).*r \(t in MCS\)"):
        board.check_sources(_two_panel("f", "r"), films)
    rng = board.check_sources(_two_panel("f", "r", mixed_units=True), films)
    assert rng["unit"] == "" and "mixed units" in rng["warnings"][0]
    # same unit: no warning, the readout carries it
    same = {"f": films["f"], "r": board.Film(src.frames_film(tmp_path, name="r2", unit_t="s"))}
    rng = board.check_sources(_two_panel("f", "r"), same)
    assert rng["unit"] == "s" and rng["warnings"] == []


def test_source_without_unit_gives_a_warning(tmp_path):
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    films = {"f": board.Film(src.field_film(tmp_path)),
             "r": board.Film(src.frames_film(tmp_path, unit_t=""))}
    rng = board.check_sources(_two_panel("f", "r"), films)
    assert rng["unit"] == "s" and "no unit" in rng["warnings"][0]


def test_unknown_colour_map_in_meta_is_named(tmp_path):
    pytest.importorskip("numpy")
    folder = src.field_film(tmp_path)
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    meta["cmap"] = "nosuchmap"
    (folder / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    b = board.validate(src.board_for([{"id": "a", "kind": "field", "source": "s",
                                       "rect": [0, 0.1, 1, 0.8]}]))
    with pytest.raises(board.BoardError, match=r"unknown colour map 'nosuchmap'; set panels\[0\].field.cmap"):
        board.check_sources(b, {"s": board.Film(folder)})


# ── damaged data ────────────────────────────────────────────────────────────

def test_damaged_and_truncated_npy(tmp_path):
    pytest.importorskip("numpy")
    folder = src.field_film(tmp_path)
    data = (folder / "field.npy").read_bytes()
    (folder / "field.npy").write_bytes(data[: len(data) // 2])      # header intact, data cut
    problems = board.Film(folder).files_ok()
    assert len(problems) == 1 and "is truncated" in problems[0]
    broken = bytearray(data)
    broken[20:22] = b"\xff\xff"                                       # inside the header dict
    (folder / "field.npy").write_bytes(bytes(broken))
    with pytest.raises(board.BoardError, match="damaged .npy header"):
        board.npy_shape(folder / "field.npy")
    info = board.Film(folder).info()
    assert info["size"] is None and "damaged .npy header" in info["problems"][0]


def test_sync_column_needs_finite_numbers(tmp_path):
    pytest.importorskip("numpy")
    folder = src.field_film(tmp_path, times=(0.0, 1.0, 3.0))
    csv_path = folder / "frames.csv"
    good = csv_path.read_text()
    csv_path.write_text(good.replace("1,1.0", "1,nan"))
    with pytest.raises(board.BoardError, match=r"column 't' row 2 is nan"):
        board.Film(folder).sync_values("t")
    assert any("row 2 is nan" in p for p in board.Film(folder).info()["problems"])
    csv_path.write_text(good.replace("1,1.0", "1,abc"))
    info = board.Film(folder).info()
    assert "t" not in info["columns"]
    assert any("row 2 is not a number: 'abc'" in p for p in info["problems"])
