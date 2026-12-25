"""Square and portrait films: size names, the scale from the short side, the draft shape,
stack_layout, the two-line header and the copy of a storyboard onto another size.

The layout and size rules need the standard library only. Drawing needs numpy, matplotlib and Pillow."""
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "simfilm_sources_sizes", Path(__file__).resolve().parent / "simfilm_sources.py")
src = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = src
_spec.loader.exec_module(src)
main = src.load_main()
board = src.load_board()
BoardError = board.BoardError

ENGINE_OK = bool(main.engine_python()) and Path(main.engine_python()).is_file()
SHAPES = {"square": (1080, 1080), "4:5": (1080, 1350), "portrait": (1080, 1920)}


def _film_module():
    pytest.importorskip("numpy")
    pytest.importorskip("matplotlib")
    pytest.importorskip("PIL")
    sys.path.insert(0, str(src.KIT_DIR))
    try:
        sys.modules.setdefault("board", board)
        spec = importlib.util.spec_from_file_location("simfilm_film_sizes", src.KIT_DIR / "film.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(src.KIT_DIR))
    return mod


def sources(tmp_path, n):
    """The sources of 1 to 3 panels: a field; atoms and a curve; atoms, a profile and a curve."""
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    if not (tmp_path / "f").exists():
        src.field_film(tmp_path, "f", curves=False)
        src.frames_film(tmp_path, "fr", size=(80, 60))
        src.profile_film(tmp_path, "p")
    field, atoms, profile = (tmp_path / n / "film" for n in ("f", "fr", "p"))
    chosen = {1: [field], 2: [atoms], 3: [atoms, profile]}[n]
    return [(str(d), board.Film(d)) for d in chosen]


def new(tmp_path, n, size, theme=None, mfac=1.0):
    films = sources(tmp_path, n)
    b = board.new_board(films, title="A title of some length", sync="t", mixed_units=True,
                        language="en", theme=theme, mfac=mfac, size=size)
    b["footer"] = "Footer text"
    b["captions"] = [{"from": 0, "to": 1000, "text": "A caption that is long enough to need two lines "
                                                     "when the frame is narrow"}]
    return board.validate(b), films


# ── names, pixels, draft shapes ─────────────────────────────────────────────

@pytest.mark.parametrize("text, want", [
    ("wide", (1920, 1080)), ("16:9", (1920, 1080)), ("square", (1080, 1080)), ("1:1", (1080, 1080)),
    ("4:5", (1080, 1350)), ("portrait", (1080, 1920)), ("9:16", (1080, 1920)), ("Portrait", (1080, 1920)),
    ("1280x720", (1280, 720)), ("1000X1334", (1000, 1334)), ("720×1280", (720, 1280)),
])
def test_every_name_and_width_x_height_gives_its_pixels(text, want):
    assert board.parse_size(text) == want


@pytest.mark.parametrize("text", ["tall", "5:4", "", "1080", "1081x1920", "1080x1921", "32x32", "9000x1080", "0x0"])
def test_unknown_names_odd_and_extreme_sizes_are_refused_with_the_names(text):
    with pytest.raises(BoardError) as exc:
        board.parse_size(text)
    assert "portrait" in str(exc.value) and "WIDTHxHEIGHT" in str(exc.value)


def test_a_name_in_the_storyboard_is_the_same_as_its_pixels():
    panels = [{"id": "c", "kind": "curve", "rect": [0.0, 0.1, 0.9, 0.8], "source": "a:b", "curve": {"y": "y"}}]
    assert board.validate(src.board_for(panels, size="portrait"))["size"] == [1080, 1920]
    assert board.validate(src.board_for(panels, size="Square"))["size"] == [1080, 1080]
    with pytest.raises(BoardError, match="portrait"):
        board.validate(src.board_for(panels, size="tall"))


@pytest.mark.parametrize("size, want", [
    ((1920, 1080), [854, 480]), ((1280, 720), [854, 480]), ((1080, 1080), [480, 480]),
    ((1080, 1350), [480, 600]), ((1080, 1920), [480, 854]), ((1000, 1334), [480, 640]),
    ((1334, 1000), [640, 480]),
])
def test_draft_size_has_a_short_side_of_480(size, want):
    assert board.draft_size(size) == want
    b = src.board_for([], size=list(size))
    assert board.output_settings(b, True)["size"] == want
    assert board.output_settings(b, False)["size"] == list(size)


def test_the_figure_is_10_8_inches_on_its_short_side():
    for size in [(1920, 1080), (854, 480), (1080, 1080), (1080, 1350), (1080, 1920), (480, 854)]:
        dpi, fw, fh = board.fig_geometry(size)
        assert min(fw, fh) == pytest.approx(10.8) and dpi == pytest.approx(min(size) / 10.8)
        assert (fw * dpi, fh * dpi) == pytest.approx(size)
    assert board.fig_geometry((1920, 1080)) == (1080 / 10.8, 1920 / (1080 / 10.8), 10.8)
    assert [board.is_stacked(s) for s in [(1920, 1080), (1350, 1080), (1080, 1080), (1080, 1350)]] == \
        [False, False, True, True]


# ── the wide film keeps its pixels ──────────────────────────────────────────

# sha256 (first 16 hex) of one frame of a wide board on three synthetic sources, drawn before
# square and portrait were added. The values hold for this matplotlib version.
WIDE_MATPLOTLIB = "3.11.2"
WIDE_HASHES = {"None-1920": "de32d0d6c53198a6", "None-854": "59192e5f0fc7f146",
               "dark-1920": "d8537c14296cc062", "dark-854": "71650deeeaca8bcb",
               "contrast-1920": "ffaca1b8df3ee135", "contrast-854": "be0f7247dd7f8a8a"}


def test_a_wide_film_keeps_its_pixels_final_and_draft(tmp_path):
    film = _film_module()
    import matplotlib
    from simfilm import themes
    if matplotlib.__version__ != WIDE_MATPLOTLIB:
        pytest.skip("the reference pixels belong to matplotlib " + WIDE_MATPLOTLIB)
    films = [(str(src.field_film(tmp_path, "f", curves=True)), None), (str(src.frames_film(tmp_path, "fr")), None),
             (str(src.profile_film(tmp_path, "p")), None)]
    films = [(s, board.Film(s)) for s, _ in films]
    got = {}
    for theme in (None, "dark", "contrast"):
        b = board.new_board(films, title="Wide check", sync="t", mixed_units=True, language="en", theme=theme)
        b["footer"] = "Footer text"
        b["captions"] = [{"from": 0, "to": 1000, "text": "A short caption"}]
        b = board.validate(b)
        th = themes.resolve(themes.load_layers(theme, tmp_path)) if theme else None
        for size in ((1920, 1080), (854, 480)):
            sources_ = film.load_sources({s: s for s, _ in films})
            comp = film.Composer(b, size, sources_, (0.0, 20.0), theme=th) if th else \
                film.Composer(b, size, sources_, (0.0, 20.0))
            got[f"{theme}-{size[0]}"] = hashlib.sha256(comp.draw(5.0).tobytes()).hexdigest()[:16]
            comp.close()
    assert got == WIDE_HASHES


# ── stack_layout ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("n", [1, 2, 3])
def test_rects_are_inside_the_frame_and_do_not_overlap(tmp_path, shape, n):
    b, _ = new(tmp_path, n, SHAPES[shape])
    rects = [p["rect"] for p in b["panels"]]
    assert b["size"] == list(SHAPES[shape])
    _, _, fig_h = board.fig_geometry(SHAPES[shape])
    for x, y, w, h in rects:                       # the header above, 1.25 in of room below
        assert x >= 0 and y >= board.HEADER_IN / fig_h - 0.002 and x + w <= 1
        assert y + h <= 1 - board.BOTTOM_IN / fig_h + 0.002
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            assert board.overlap(rects[i], rects[j]) == 0


def test_the_arrangements_follow_the_plan(tmp_path):
    def places(n, shape):
        b, _ = new(tmp_path, n, SHAPES[shape])
        return [p["rect"] for p in b["panels"]]
    # atoms and a curve: stacked, the image over the curve, in every shape
    for shape in SHAPES:
        image, curve = places(2, shape)
        assert curve[1] > image[1] + image[3] and curve[2] > 0.9
    # atoms, a profile and a curve: three rows in portrait, the two curves side by side otherwise
    image, profile, curve = places(3, "portrait")
    assert profile[1] > image[1] and curve[1] > profile[1]
    for shape in ("4:5", "square"):
        image, profile, curve = places(3, shape)
        assert profile[1] == curve[1] and profile[0] < curve[0] and profile[1] > image[1]


def test_one_square_field_has_its_colour_bar_below_in_4_5_and_portrait_and_at_the_right_in_square(tmp_path):
    film = _film_module()
    d = src.field_film(tmp_path, "sq", shape=(32, 32), curves=False)
    films = [(str(d), board.Film(d))]
    for shape, below in (("4:5", True), ("portrait", True), ("square", False)):
        b = board.validate(board.new_board(films, sync="t", size=SHAPES[shape]))
        rect = b["panels"][0]["rect"]
        assert rect[2] > 0.5
        comp = film.Composer(b, (SHAPES[shape][0] // 2, SHAPES[shape][1] // 2), film.load_sources({str(d): str(d)}),
                             (0.0, 3.0))
        try:
            comp.draw(1.0)
            assert comp.panels[0].cbar_below is below
            assert [w["name"] for w in film.layout_warnings(comp)] == []
        finally:
            comp.close()


def test_two_images_and_two_curves_are_two_by_two_or_in_rows(tmp_path):
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    a, b = src.field_film(tmp_path, "a", curves=True), src.frames_film(tmp_path, "b", size=(80, 60))
    films = [(str(a), board.Film(a)), (str(b), board.Film(b))]
    for shape in SHAPES:
        got = board.new_board(films, sync="t", mixed_units=True, size=SHAPES[shape])
        r = {p["id"]: p["rect"] for p in got["panels"]}
        assert len(r) == 4
        img1, img2, c1, c2 = r["a"], r["b"], r["curve1"], r["curve2"]
        for i, one in enumerate((img1, img2, c1, c2)):
            for two in (img1, img2, c1, c2)[i + 1:]:
                assert board.overlap(one, two) == 0
        if shape == "portrait":                        # image, image, then the two curves
            assert img2[1] >= img1[1] + img1[3] and c1[1] >= img2[1] + img2[3] and c1[1] == c2[1]
        else:                                          # 2 x 2
            assert img1[0] + img1[2] <= img2[0] and c1[1] == c2[1] and c1[0] + c1[2] <= c2[0]
            assert c1[1] >= max(img1[1] + img1[3], img2[1] + img2[3])


def test_square_with_five_panels_gets_the_message_and_the_others_work(tmp_path, capsys):
    pytest.importorskip("numpy")
    films = [(str(d), board.Film(d)) for d in (
        src.field_film(tmp_path, "a", curves=True), src.frames_film(tmp_path, "b"),
        src.profile_film(tmp_path, "c"), src.field_film(tmp_path, "d", curves=True))]
    for shape in ("4:5", "portrait"):
        got = board.new_board(films[:3], sync="t", mixed_units=True, size=SHAPES[shape])
        assert len(got["panels"]) == 5
    with pytest.raises(BoardError, match="too many panels for this size; use portrait, 4:5, wide or fewer sources"):
        board.new_board(films[:3], sync="t", mixed_units=True, size=SHAPES["square"])
    out = tmp_path / "x.json"
    args = [str(d) for d, _ in films[:3]]
    assert main.main(["new", *args, "--sync", "t", "--mixed-units", "--size", "square", "-o", str(out)]) == 2
    assert "too many panels for this size" in capsys.readouterr().err and not out.exists()


# ── drawing ─────────────────────────────────────────────────────────────────

THEMES = ["light", "dark", "contrast"]


@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("n", [1, 2, 3])
@pytest.mark.parametrize("theme", THEMES)
def test_header_panels_and_text_fit_in_every_shape(tmp_path, shape, n, theme):
    from simfilm import themes
    film = _film_module()
    th = themes.resolve(themes.load_layers(theme, tmp_path))
    mfac = themes.margin_factor(th["text_scale"])
    size = SHAPES[shape]
    b, films = new(tmp_path, n, size, theme=theme, mfac=mfac)
    small = (size[0] // 2, size[1] // 2)                       # the same layout at half the pixels
    comp = film.Composer(b, small, film.load_sources({s: s for s, _ in films}), (0.0, 30.0), theme=th)
    try:
        comp.draw(12.0)
        bad = [w["name"] for w in film.layout_warnings(comp)
               if not w["name"].startswith("frames_dark")]
        assert bad == []
        w_px, h_px = small
        for p in comp.panels:                                     # axes, ticks, labels and legend inside
            bb = p.drawing_bbox()
            assert bb is not None and bb.x0 >= 0 and bb.y0 >= 0 and bb.x1 <= w_px and bb.y1 <= h_px
        readout = comp.readout.get_window_extent(comp.renderer)
        title = comp.fig.texts[[t.get_text() for t in comp.fig.texts].index("A title of some length")]
        tb = title.get_window_extent(comp.renderer)
        assert tb.x1 <= w_px and readout.x1 <= w_px and readout.y1 < tb.y0 + 1      # the readout is below the title
        assert readout.y0 >= h_px * (1 - min(p.spec["rect"][1] for p in comp.panels)) - 1   # above the panels
    finally:
        comp.close()


def test_a_logo_and_a_font_fit_the_header_in_every_shape(tmp_path):
    from simfilm import themes
    film = _film_module()
    from PIL import Image
    Image.new("RGBA", (300, 100), (200, 40, 20, 255)).save(tmp_path / "logo.png")
    for place in ("top right", "bottom right"):
        (tmp_path / "lab.json").write_text(json.dumps({
            "colors": {"background": "#fff8ee", "text": "#222222"}, "text_scale": 1.12,
            "logo": {"file": "logo.png", "place": place}}), encoding="utf-8")
        th = themes.resolve(themes.load_layers(str(tmp_path / "lab.json"), tmp_path))
        mfac = themes.margin_factor(th["text_scale"])
        for shape, size in SHAPES.items():
            b, films = new(tmp_path, 3, size, theme=str(tmp_path / "lab.json"), mfac=mfac)
            small = (size[0] // 2, size[1] // 2)
            comp = film.Composer(b, small, film.load_sources({s: s for s, _ in films}), (0.0, 30.0), theme=th)
            try:
                comp.draw(12.0)
                assert [w["name"] for w in film.layout_warnings(comp)
                        if not w["name"].startswith("frames_dark")] == []
                assert comp.logo_box is not None
                x0, y0, x1, y1 = comp.logo_box
                assert 0 <= x0 and x1 <= small[0] and 0 <= y0 and y1 <= small[1]
                if place == "top right":                          # beside the title line, not over the readout
                    readout = comp.readout.get_window_extent(comp.renderer)
                    assert y0 > small[1] - readout.y1 or x0 > readout.x1
            finally:
                comp.close()


def test_a_stacked_header_has_the_readout_under_the_title(tmp_path):
    film = _film_module()
    for size in [(1080, 1080), (1080, 1920)]:
        b, films = new(tmp_path, 2, size)
        comp = film.Composer(b, (size[0] // 2, size[1] // 2), film.load_sources({s: s for s, _ in films}), (0.0, 30.0))
        comp.draw(10.0)
        title = next(t for t in comp.fig.texts if t.get_text() == "A title of some length")
        tb, rb = title.get_window_extent(comp.renderer), comp.readout.get_window_extent(comp.renderer)
        assert rb.y1 <= tb.y0 and rb.x0 < tb.x0 + 5
        comp.close()


def test_layout_shape_warns_when_only_the_size_was_changed(tmp_path):
    film = _film_module()
    wide, films = new(tmp_path, 3, (1920, 1080))
    wide["size"] = [1080, 1920]
    comp = film.Composer(board.validate(wide), (540, 960), film.load_sources({s: s for s, _ in films}), (0.0, 30.0))
    try:
        comp.draw(10.0)
        names = [w["name"] for w in film.layout_warnings(comp)]
        assert "layout_shape" in names
        text = next(w["text"] for w in film.layout_warnings(comp) if w["name"] == "layout_shape")
        assert "new STORYBOARD.json --size 1080x1920 -o NEW.json" in text
    finally:
        comp.close()
    stacked, films = new(tmp_path, 3, (1080, 1920))
    comp = film.Composer(stacked, (540, 960), film.load_sources({s: s for s, _ in films}), (0.0, 30.0))
    try:
        assert "layout_shape" not in [w["name"] for w in film.layout_warnings(comp)]
    finally:
        comp.close()


@pytest.mark.parametrize("kinds, curves", [("frames", False), ("frames3", True)])
def test_layout_shape_warns_for_the_centred_images_of_a_shrunk_wide_board(tmp_path, kinds, curves):
    """`new` on a wide film centres small images, so the panels are not in the band 0.085 to 0.92;
    the warning must still fire when only `size` is changed."""
    film = _film_module()
    if kinds == "frames":
        dirs = [src.frames_film(tmp_path, n, size=(80, 60)) for n in ("a", "b")]
        for d in dirs:
            (d / "curves.csv").unlink()
    else:
        dirs = [src.frames_film(tmp_path, n, size=(80, 60)) for n in ("a", "b", "c")]
    films = [(str(d), board.Film(d)) for d in dirs]
    wide = board.new_board(films, title="A title", sync="t", mixed_units=True, language="en")
    tops = [p["rect"][1] for p in wide["panels"]]
    assert abs(min(tops) - board.WIDE_TOP) > 0.0005                # outside the old band test
    if curves:
        assert any(p["kind"] == "curve" for p in wide["panels"])
    wide["size"] = [1080, 1920]
    comp = film.Composer(board.validate(wide), (540, 960), film.load_sources({s: s for s, _ in films}), (0.0, 30.0))
    try:
        assert "layout_shape" in [w["name"] for w in film.layout_warnings(comp)]
    finally:
        comp.close()


def test_a_stacked_title_cut_names_the_width_not_the_readout(tmp_path):
    film = _film_module()
    for size in [(1080, 1920), (1920, 1080)]:
        b, films = new(tmp_path / ("s%d" % size[0]), 2, size)
        b["title"] = "A very long title " * 8
        comp = film.Composer(board.validate(b), (size[0] // 2, size[1] // 2),
                             film.load_sources({s: s for s, _ in films}), (0.0, 30.0))
        try:
            text = next(w["text"] for w in film.layout_warnings(comp) if w["name"] == "title_cut")
            assert ("width of the film" in text) == (size[0] < size[1])
            assert ("beside the readout" in text) == (size[0] > size[1])
        finally:
            comp.close()


@pytest.mark.skipif(not ENGINE_OK, reason="engine python not found")
def test_preview_of_a_portrait_storyboard_and_its_draft(tmp_path, monkeypatch):
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    from PIL import Image
    monkeypatch.setenv("SIMFILM_RUNS", str(tmp_path / "runs"))
    monkeypatch.setenv("SIMFILM_MIN_FREE_GB", "0")
    d = src.frames_film(tmp_path, "fr")
    path = tmp_path / "p.json"
    assert main.main(["new", str(d), "--size", "portrait", "-o", str(path), "--sync", "t"]) == 0
    assert json.loads(path.read_text())["size"] == [1080, 1920]
    sheet = tmp_path / "sheet.png"
    assert main.main(["preview", str(path), "-o", str(sheet), "--n", "2", "--tile-width", "240"]) == 0
    with Image.open(sheet) as im:
        assert im.height > im.width * 0.9               # tall tiles, not 16:9 ones
    one = tmp_path / "one.png"
    assert main.main(["preview", str(path), "-o", str(one), "--tile-width", "240", "--at", "10"]) == 0
    with Image.open(one) as im:
        assert im.size == (240, 426)


@pytest.mark.skipif(not (ENGINE_OK and main.find_tool("ffmpeg") and main.find_tool("ffprobe")),
                    reason="engine python or ffmpeg missing")
def test_a_portrait_draft_is_480_by_854_and_a_final_film_keeps_the_size(tmp_path, monkeypatch):
    import subprocess
    monkeypatch.setenv("SIMFILM_RUNS", str(tmp_path / "runs"))
    monkeypatch.setenv("SIMFILM_MIN_FREE_GB", "0")
    d = src.frames_film(tmp_path, "fr")
    path = tmp_path / "p.json"
    assert main.main(["new", str(d), "--size", "portrait", "-o", str(path), "--sync", "t"]) == 0
    b = json.loads(path.read_text())
    b["duration_s"] = 1
    path.write_text(json.dumps(b))
    out = tmp_path / "draft.mp4"
    assert main.main(["render", str(path), "--draft", "-o", str(out), "--np", "2"]) == 0
    probe = subprocess.run([main.find_tool("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height", "-of", "json", str(out)], capture_output=True, text=True,
                           check=True).stdout
    st = json.loads(probe)["streams"][0]
    assert (st["width"], st["height"]) == (480, 854)


# ── the copy of a storyboard ────────────────────────────────────────────────

def font_bytes(tags=(b"cmap", b"head", b"glyf")):
    """The table list of a font and nothing else; the kit side reads no more."""
    import struct
    head = b"\x00\x01\x00\x00" + struct.pack(">HHHH", len(tags), 0, 0, 0)
    start = len(head) + 16 * len(tags)
    return head + b"".join(t + struct.pack(">III", 0, start, 4) for t in tags) + b"\x00" * 4


def copy_source(tmp_path):
    """A wide storyboard with theme, font, logo, a key this version does not know and two fixed rects."""
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    from PIL import Image
    Image.new("RGBA", (30, 10), (200, 40, 20, 255)).save(tmp_path / "logo.png")
    (tmp_path / "serif.ttf").write_bytes(font_bytes())
    (tmp_path / "lab.json").write_text(json.dumps({
        "colors": {"background": "#fff8ee", "text": "#222222"}, "text_scale": 1.12, "font": "serif.ttf",
        "logo": {"file": "logo.png", "place": "top right"}}), encoding="utf-8")
    d = src.frames_film(tmp_path, "fr")
    p = src.profile_film(tmp_path, "pr")
    raw = {"version": 1, "size": [1920, 1080], "fps": 30, "duration_s": 20, "title": "Copy me",
           "theme": "lab.json", "later_key": {"keep": [1, 2]}, "footer": "Foot", "captions": [],
           "sync": {"quantity": "t", "from": None, "to": None, "segments": []},
           "panels": [
               {"id": "a", "kind": "frames", "source": str(d), "rect": [0.01, 0.1, 0.5, 0.8], "label": "Atoms",
                "extra_panel_key": "stays"},
               {"id": "b", "kind": "profile", "source": str(p), "rect": [0.52, 0.1, 0.2, 0.8]},
               {"id": "c", "kind": "curve", "rect": [0.74, 0.1, 0.25, 0.8],
                "source": str(d), "curve": {"y": "sigma_xx_GPa"}}]}
    path = tmp_path / "board.json"
    path.write_text(json.dumps(raw, indent=1), encoding="utf-8")
    return path, raw


def test_the_copy_keeps_every_other_field(tmp_path):
    path, raw = copy_source(tmp_path)
    out = tmp_path / "board-portrait.json"
    assert main.main(["new", str(path), "--size", "portrait", "-o", str(out)]) == 0
    got = json.loads(out.read_text(encoding="utf-8"))
    assert got["size"] == [1080, 1920]
    assert got["theme"] == "lab.json" and got["later_key"] == {"keep": [1, 2]}
    assert got["panels"][0]["extra_panel_key"] == "stays" and got["panels"][0]["label"] == "Atoms"
    changed = {"size"}
    assert {k: v for k, v in got.items() if k not in changed | {"panels"}} == \
        {k: v for k, v in raw.items() if k not in changed | {"panels"}}
    for old, new_ in zip(raw["panels"], got["panels"]):
        assert {k: v for k, v in new_.items() if k != "rect"} == {k: v for k, v in old.items() if k != "rect"}
        assert new_["rect"] != old["rect"]
    rects = [p["rect"] for p in got["panels"]]
    assert rects[2][1] > rects[1][1] > rects[0][1]                # three rows in portrait
    assert json.loads(path.read_text(encoding="utf-8")) == raw    # the input is untouched


def test_the_copy_to_wide_and_back_is_a_wide_layout(tmp_path):
    path, raw = copy_source(tmp_path)
    out = tmp_path / "again.json"
    assert main.main(["new", str(path), "--size", "square", "-o", str(out)]) == 0
    sq = json.loads(out.read_text())
    back = tmp_path / "wide.json"
    assert main.main(["new", str(out), "--size", "16:9", "-o", str(back)]) == 0
    wide = json.loads(back.read_text())
    assert wide["size"] == [1920, 1080] and sq["size"] == [1080, 1080]
    tops = [p["rect"][1] for p in wide["panels"]]
    assert min(tops) == pytest.approx(0.085, abs=0.0006)


def test_the_copy_is_refused_without_size_with_more_sources_and_onto_the_input(tmp_path, capsys):
    path, raw = copy_source(tmp_path)
    out = tmp_path / "o.json"
    assert main.main(["new", str(path), "-o", str(out)]) == 2
    err = capsys.readouterr().err
    assert "--size" in err and "portrait" in err and not out.exists()
    other = src.profile_film(tmp_path, "other")
    assert main.main(["new", str(path), str(other), "--size", "portrait", "-o", str(out)]) == 2
    assert "one storyboard to copy or a list of sources, not both" in capsys.readouterr().err
    assert main.main(["new", str(path), "--size", "portrait", "-o", str(path)]) == 1       # needs --force
    assert json.loads(path.read_text()) == raw
    assert main.main(["new", str(path), "--size", "portrait", "-o", str(path), "--force"]) == 0
    got = json.loads(path.read_text())
    assert got["size"] == [1080, 1920] and got["later_key"] == raw["later_key"] and len(got["panels"]) == 3
    assert got["panels"][0]["source"] == raw["panels"][0]["source"]


def test_a_copy_into_another_folder_is_refused_when_the_board_has_relative_paths(tmp_path, capsys):
    path, raw = copy_source(tmp_path)
    raw["panels"][0]["source"] = "./fr"
    path.write_text(json.dumps(raw), encoding="utf-8")
    other = tmp_path / "other" / "p.json"
    assert main.main(["new", str(path), "--size", "portrait", "-o", str(other)]) == 2
    err = capsys.readouterr().err
    assert "./fr" in err and "lab.json" in err and "same folder" in err and not other.exists()
    assert main.main(["new", str(path), "--size", "portrait", "-o", str(tmp_path / "p.json")]) == 0
    # absolute sources and run addresses need no folder; a theme name is no path either
    raw["panels"][0]["source"] = str(tmp_path / "fr")
    raw["panels"][1]["source"] = "simfilm:last/x"
    raw["theme"] = "dark"
    path.write_text(json.dumps(raw), encoding="utf-8")
    assert main._relative_paths(raw) == []
    raw["theme"] = [{"logo": {"file": "logo.png"}, "font": {"regular": "a.ttf", "bold": "/abs/b.ttf"}}]
    assert main._relative_paths(raw) == ["logo.png", "a.ttf"]


def test_a_relative_series_source_in_a_curve_panel_counts_as_a_relative_path(tmp_path, capsys):
    path, raw = copy_source(tmp_path)
    raw["theme"] = "dark"
    raw["panels"][2]["curve"] = {"y": "sigma_xx_GPa", "series": [
        {"source": "./run2", "y": "L"}, {"source": "simfilm:last/x", "y": "L"},
        {"source": str(tmp_path / "abs"), "y": "L"}]}
    path.write_text(json.dumps(raw), encoding="utf-8")
    assert main._relative_paths(raw) == ["./run2"]
    other = tmp_path / "other" / "p.json"
    assert main.main(["new", str(path), "--size", "portrait", "-o", str(other)]) == 2
    assert "./run2" in capsys.readouterr().err and not other.exists()
    # a curve panel without a source of its own, and panels of the other kinds
    del raw["panels"][2]["source"]
    raw["panels"][0]["source"] = str(tmp_path / "fr")
    raw["panels"][1]["source"] = str(tmp_path / "pr")
    assert main._relative_paths(raw) == ["./run2"]
    raw["panels"][1]["source"] = "runs/pr"
    assert main._relative_paths(raw) == ["runs/pr", "./run2"]


# ── text panels in stacked films ────────────────────────────────────────────

def _example_note():
    """The text panel of the example storyboard (data/demo-storyboard.json)."""
    panels = json.loads((src.KIT_DIR / "data" / "demo-storyboard.json").read_text(encoding="utf-8"))["panels"]
    return next(p for p in panels if p["kind"] == "text")


def _board_with_note(tmp_path, above=False):
    """A wide storyboard: a field, a profile, a curve and the note of the example storyboard."""
    pytest.importorskip("numpy")
    d = src.field_film(tmp_path, "fld", curves=True)
    p = src.profile_film(tmp_path, "prf")
    note = _example_note()
    note_rect = [0.01, 0.085, 0.98, 0.1] if above else [0.52, 0.085, 0.47, 0.3]
    raw = {"version": 1, "size": [1920, 1080], "fps": 30, "duration_s": 20, "title": "A title of some length",
           "footer": "Footer text", "captions": [{"from": 0, "to": 1000, "text": "A short caption"}],
           "sync": {"quantity": "t", "from": None, "to": None, "segments": [], "mixed_units": True},
           "panels": [
               {"id": "a", "kind": "field", "source": str(d), "rect": [0.01, 0.2, 0.3, 0.7], "label": "Field",
                "field": {"cmap": "viridis"}},
               {"id": "b", "kind": "profile", "source": str(p), "rect": [0.32, 0.2, 0.2, 0.7], "label": "Profile",
                "profile": {}},
               {"id": "t", "kind": "text", "rect": note_rect, "label": note["label"], "text": note["text"]},
               {"id": "c", "kind": "curve", "source": str(d), "rect": [0.54, 0.2, 0.45, 0.7], "label": "Curve",
                "curve": {"y": "L"}}]}
    path = tmp_path / "note.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    return path


@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("above", [False, True])
def test_a_note_gets_its_own_row_of_the_height_its_lines_need(tmp_path, shape, above):
    path = _board_with_note(tmp_path, above=above)
    out = tmp_path / "copy.json"
    assert main.main(["new", str(path), "--size", shape, "-o", str(out)]) == 0
    got = {p["id"]: p["rect"] for p in json.loads(out.read_text(encoding="utf-8"))["panels"]}
    _, fig_w, fig_h = board.fig_geometry(SHAPES[shape])
    note = got["t"]
    assert note[0] == pytest.approx(board.STACK_SIDE, abs=1e-3) and note[2] == pytest.approx(0.98, abs=1e-3)
    assert note[3] * fig_h < board.MIN_STACK_CURVE_IN                 # less than a curve gets
    if above:
        assert all(note[1] + note[3] <= r[1] for i, r in got.items() if i != "t")
    else:
        assert all(note[1] >= r[1] + r[3] for i, r in got.items() if i != "t")
    others = [r for i, r in got.items() if i != "t"]
    for r in others:                                                  # the note takes no column
        for s in others:
            assert r is s or board.overlap(r, s) == 0
        assert board.overlap(note, r) == 0
    assert max(r[1] + r[3] for r in got.values()) <= 1 - board.BOTTOM_IN / fig_h + 0.002


@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("above", [False, True])
def test_the_note_is_drawn_inside_its_panel_and_clear_of_the_others(tmp_path, shape, above):
    film = _film_module()
    path = _board_with_note(tmp_path, above=above)
    out = tmp_path / "copy.json"
    assert main.main(["new", str(path), "--size", shape, "-o", str(out)]) == 0
    b = board.validate(json.loads(out.read_text(encoding="utf-8")))
    size = SHAPES[shape]
    small = (size[0] // 2, size[1] // 2)
    comp = film.Composer(b, small, film.load_sources({p["source"]: p["source"] for p in b["panels"]
                                                      if p["kind"] != "text"}), (0.0, 30.0))
    try:
        comp.draw(12.0)
        w_px, h_px = small
        spec = next(p for p in b["panels"] if p["kind"] == "text")
        x0, y0, w, h = spec["rect"]
        box = (x0 * w_px, (1 - y0 - h) * h_px, (x0 + w) * w_px, (1 - y0) * h_px)         # pixels, y up
        body = next(t for t in comp.fig.texts if t.get_text().startswith("Allen-Cahn: nicht"))
        bb = body.get_window_extent(comp.renderer)
        assert bb.x0 >= box[0] and bb.x1 <= box[2] and bb.y0 >= box[1] and bb.y1 <= box[3]
        for other in comp.panels:
            if other.spec["id"] == "t":
                continue
            ob = other.drawing_bbox()
            assert ob is None or ob.x1 <= bb.x0 or ob.x0 >= bb.x1 or ob.y1 <= bb.y0 or ob.y0 >= bb.y1
        for t in comp.fig.texts:                                  # title, readout, caption and footer
            if t is body or not t.get_text().strip() or not t.get_visible():
                continue
            tb = t.get_window_extent(comp.renderer)
            assert tb.x1 <= bb.x0 or tb.x0 >= bb.x1 or tb.y1 <= bb.y0 or tb.y0 >= bb.y1
    finally:
        comp.close()


def test_a_note_is_as_high_as_its_lines_with_no_cap():
    short = board.text_height("One line.", False, 19, 10.58)
    long_ = board.text_height("\n".join(["A long paragraph that wraps over several lines " * 6] * 3), True, 19, 10.58)
    assert short < long_ and long_ > board.MIN_STACK_CURVE_IN
    assert short == pytest.approx(board.TEXT_TOP_IN + 19 * board.TEXT_LINE_EM / 72 + board.TEXT_PAD_IN)
    assert board.text_height("", False, 19, 10.58) == pytest.approx(short)               # at least one line
    assert board.text_height("One line.", False, 22, 10.58) > short                      # larger text, larger panel
    ten = board.text_height("\n".join(f"Line {i}" for i in range(10)), True, 19, 10.58)
    assert ten == pytest.approx(board.TEXT_TOP_LABEL_IN + 10 * 19 * board.TEXT_LINE_EM / 72 + board.TEXT_PAD_IN)
    assert ten > board.MIN_STACK_CURVE_IN


def test_the_copy_sizes_the_note_by_the_text_scale_of_the_theme(tmp_path):
    path = _board_with_note(tmp_path)
    heights = {}
    for scale in (0.75, 1.2):
        raw = json.loads(path.read_text(encoding="utf-8"))
        raw["theme"] = [{"text_scale": scale}]
        for p in raw["panels"]:
            p.pop("label", None) if p["kind"] == "text" else None
        (tmp_path / "s.json").write_text(json.dumps(raw), encoding="utf-8")
        out = tmp_path / f"s{scale}.json"
        assert main.main(["new", str(tmp_path / "s.json"), "--size", "portrait", "-o", str(out)]) == 0
        heights[scale] = next(p["rect"][3] for p in json.loads(out.read_text())["panels"] if p["kind"] == "text")
    assert heights[0.75] < heights[1.2]


def test_a_square_board_with_a_field_a_profile_a_curve_and_a_note_is_not_refused(tmp_path):
    pytest.importorskip("numpy")
    d, p = src.field_film(tmp_path, "f", curves=True), src.profile_film(tmp_path, "p")
    entries = [("field", True, board.Film(d)), ("profile", True, None),
               ("text", True, None, {"body": _example_note()["text"]["body"], "above": False})]
    rects = board.panel_rects(SHAPES["square"], entries, 1)
    assert len(rects) == 4 and all(r is not None for r in rects)


# ── text panels in stacked films: the rows, the second layout, the free height ──

def _lines(n, tag="NOTE"):
    """A note of n short lines; the first starts with `tag`, so the drawn text can be found."""
    return "\n".join([f"{tag} line 1"] + [f"Line {i} of the note" for i in range(2, n + 1)])


def _write(tmp_path, panels, name="b.json", **top):
    raw = {"version": 1, "size": [1920, 1080], "fps": 30, "duration_s": 20, "title": "A title of some length",
           "footer": "Footer text", "captions": [{"from": 0, "to": 1000, "text": "A short caption"}],
           "sync": {"quantity": "t", "from": None, "to": None, "segments": [], "mixed_units": True},
           "panels": panels}
    raw.update(top)
    path = tmp_path / name
    path.write_text(json.dumps(raw), encoding="utf-8")
    return path


def _field(d, rect=(0.01, 0.2, 0.4, 0.7), pid="a"):
    return {"id": pid, "kind": "field", "source": str(d), "rect": list(rect), "label": "Field",
            "field": {"cmap": "viridis"}}


def _curve(d, rect=(0.45, 0.2, 0.54, 0.7), pid="c"):
    return {"id": pid, "kind": "curve", "source": str(d), "rect": list(rect), "label": "Curve", "curve": {"y": "L"}}


def _note(body, rect, pid="t", label="Note"):
    p = {"id": pid, "kind": "text", "rect": list(rect), "text": {"body": body}}
    if label:
        p["label"] = label
    return p


def _copy_to(tmp_path, path, shape, name="copy.json"):
    out = tmp_path / name
    code = main.main(["new", str(path), "--size", shape, "-o", str(out)])
    return code, ({p["id"]: p["rect"] for p in json.loads(out.read_text(encoding="utf-8"))["panels"]}
                  if code == 0 else None)


def _assert_a_sound_layout(shape, got):
    """Inside the frame (header above, room for caption and footer below) and no two panels overlap."""
    _, _, fig_h = board.fig_geometry(SHAPES[shape])
    for x, y, w, h in got.values():
        assert x >= 0 and x + w <= 1 + 1e-9 and y >= board.HEADER_IN / fig_h - 0.002
        assert y + h <= 1 - board.BOTTOM_IN / fig_h + 0.002
    rects = list(got.values())
    for i, r in enumerate(rects):
        for s in rects[i + 1:]:
            assert board.overlap(r, s) == 0


def _assert_drawn_clear(path, shape, tags):
    """Draws the board at a third of its size: each note body (the text that starts with its tag) lies
    inside its panel, and it overlaps no other panel, title, readout, label, caption, footer or note."""
    film = _film_module()
    b = board.validate(json.loads(path.read_text(encoding="utf-8")))
    size = tuple(v // 3 for v in SHAPES[shape])
    comp = film.Composer(b, size, film.load_sources({p["source"]: p["source"] for p in b["panels"]
                                                     if p["kind"] != "text"}), (0.0, 30.0))
    try:
        comp.draw(12.0)
        w_px, h_px = size
        bodies = {}
        for pid, tag in tags.items():
            spec = next(p for p in b["panels"] if p["id"] == pid)
            x0, y0, w, h = spec["rect"]
            box = (x0 * w_px, (1 - y0 - h) * h_px, (x0 + w) * w_px, (1 - y0) * h_px)         # pixels, y up
            body = next(t for t in comp.fig.texts if t.get_text().startswith(tag))
            bb = body.get_window_extent(comp.renderer)
            assert bb.x0 >= box[0] and bb.x1 <= box[2] and bb.y0 >= box[1] and bb.y1 <= box[3], pid
            bodies[pid] = (body, bb)
        assert not [w for w in film.layout_warnings(comp) if w["name"].startswith("text_outside_")]
        for pid, (body, bb) in bodies.items():
            for other in comp.panels:
                if other.spec["kind"] != "text":
                    ob = other.drawing_bbox()
                    assert ob is None or ob.x1 <= bb.x0 or ob.x0 >= bb.x1 or ob.y1 <= bb.y0 or ob.y0 >= bb.y1, \
                        (pid, other.spec["id"])
            for t in comp.fig.texts:
                if t is body or not t.get_text().strip() or not t.get_visible():
                    continue
                tb = t.get_window_extent(comp.renderer)
                assert tb.x1 <= bb.x0 or tb.x0 >= bb.x1 or tb.y1 <= bb.y0 or tb.y0 >= bb.y1, (pid, t.get_text()[:20])
    finally:
        comp.close()


def _fig_h(shape):
    return board.fig_geometry(SHAPES[shape])[2]


@pytest.mark.parametrize("shape", SHAPES)
def test_the_example_storyboard_copies_to_every_stacked_size(tmp_path, shape):
    pytest.importorskip("numpy")
    d = src.field_film(tmp_path, "sq", shape=(32, 32), curves=True)         # as wide as high
    raw = json.loads((src.KIT_DIR / "data" / "demo-storyboard.json").read_text(encoding="utf-8"))
    raw["footer"] = "Footer text"
    for p in raw["panels"]:
        if "source" in p:
            p["source"] = str(d)
        if p["kind"] == "curve":
            p["curve"].update(logx=False, logy=False, ghost=False, guides=[])
    path = tmp_path / "example.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    code, got = _copy_to(tmp_path, path, shape)
    assert code == 0
    _assert_a_sound_layout(shape, got)
    _assert_drawn_clear(tmp_path / "copy.json", shape, {"t": "Allen-Cahn: nicht"})


@pytest.mark.parametrize("shape", ["4:5", "portrait"])
@pytest.mark.parametrize("above", [False, True])
def test_a_ten_line_note_with_one_field_gets_all_its_lines_and_the_block_is_centred(tmp_path, shape, above):
    pytest.importorskip("numpy")
    d = src.field_film(tmp_path, "sq", shape=(32, 32), curves=False)
    note_rect = (0.01, 0.085, 0.98, 0.1) if above else (0.01, 0.8, 0.98, 0.1)
    path = _write(tmp_path, [_field(d, (0.01, 0.2 if above else 0.085, 0.98, 0.5)), _note(_lines(10), note_rect)])
    code, got = _copy_to(tmp_path, path, shape)
    assert code == 0
    _assert_a_sound_layout(shape, got)
    img, note = got["a"], got["t"]
    fig_h = _fig_h(shape)
    assert note[3] * fig_h >= board.text_height(_lines(10), True, 19, 10.58) - 0.01      # no cap
    first, last = (note, img) if above else (img, note)
    assert last[1] - (first[1] + first[3]) == pytest.approx(board.STACK_GAP_IN / fig_h, abs=2e-4)
    top_free = first[1] - board.HEADER_IN / fig_h
    bottom_free = (1 - board.BOTTOM_IN / fig_h) - (last[1] + last[3])
    assert top_free == pytest.approx(bottom_free, abs=2e-4)
    assert (note[1] + note[3] <= img[1]) if above else (note[1] >= img[1] + img[3])
    _assert_drawn_clear(tmp_path / "copy.json", shape, {"t": "NOTE line 1"})


@pytest.mark.parametrize("lines", [6, 10])
def test_a_field_a_curve_and_a_note_of_several_lines_work_in_square(tmp_path, lines):
    pytest.importorskip("numpy")
    d = src.field_film(tmp_path, "sq", shape=(32, 32), curves=True)
    path = _write(tmp_path, [_field(d, (0.01, 0.085, 0.4, 0.55)),
                             _note(_lines(lines), (0.42, 0.085, 0.57, 0.55)), _curve(d, (0.01, 0.65, 0.98, 0.27))])
    code, got = _copy_to(tmp_path, path, "square")
    assert code == 0
    _assert_a_sound_layout("square", got)
    fig_h = _fig_h("square")
    note, curve = got["t"], got["c"]
    assert curve[3] * fig_h >= board.MIN_STACK_CURVE_IN - 0.01
    need = board.text_height(_lines(lines), True, 19, note[2] * 10.8)       # the lines at the width of the cell
    assert note[3] * fig_h >= need - 0.01
    assert got["a"][3] * fig_h >= board.MIN_STACK_IMAGE_IN
    _assert_drawn_clear(tmp_path / "copy.json", "square", {"t": "NOTE line 1"})


@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("above", [False, True])
def test_without_an_image_a_note_keeps_its_side_of_the_curve(tmp_path, shape, above):
    pytest.importorskip("numpy")
    d = src.field_film(tmp_path, "f", curves=True)
    rect = (0.01, 0.085, 0.98, 0.1) if above else (0.01, 0.85, 0.98, 0.1)
    path = _write(tmp_path, [_note(_lines(3), rect), _curve(d, (0.01, 0.2 if above else 0.085, 0.98, 0.64))])
    code, got = _copy_to(tmp_path, path, shape)
    assert code == 0
    _assert_a_sound_layout(shape, got)
    note, curve = got["t"], got["c"]
    assert (note[1] + note[3] <= curve[1]) if above else (note[1] >= curve[1] + curve[3])
    fig_h = _fig_h(shape)
    assert curve[3] * fig_h >= board.MIN_STACK_CURVE_IN
    _assert_drawn_clear(tmp_path / "copy.json", shape, {"t": "NOTE line 1"})


@pytest.mark.parametrize("shape", SHAPES)
def test_a_board_with_only_notes_starts_at_the_top(tmp_path, shape):
    path = _write(tmp_path, [_note(_lines(4, "FIRST"), (0.01, 0.4, 0.98, 0.2), "t1"),
                             _note(_lines(2, "SECOND"), (0.01, 0.7, 0.98, 0.2), "t2", label=None)])
    code, got = _copy_to(tmp_path, path, shape)
    assert code == 0
    _assert_a_sound_layout(shape, got)
    fig_h = _fig_h(shape)
    assert got["t1"][1] * fig_h == pytest.approx(board.HEADER_IN, abs=1e-3)
    assert got["t2"][1] * fig_h == pytest.approx(board.HEADER_IN + got["t1"][3] * fig_h + board.STACK_GAP_IN, abs=2e-3)
    _assert_drawn_clear(tmp_path / "copy.json", shape, {"t1": "FIRST", "t2": "SECOND"})


def test_one_image_and_a_one_line_note_in_portrait_form_a_block_without_a_wide_band_between(tmp_path):
    pytest.importorskip("numpy")
    d = src.field_film(tmp_path, "sq", shape=(32, 32), curves=False)
    path = _write(tmp_path, [_field(d, (0.01, 0.085, 0.98, 0.7)), _note("NOTE one line.", (0.01, 0.8, 0.98, 0.1))])
    code, got = _copy_to(tmp_path, path, "portrait")
    assert code == 0
    fig_h = _fig_h("portrait")
    img, note = got["a"], got["t"]
    assert note[1] - (img[1] + img[3]) == pytest.approx(board.STACK_GAP_IN / fig_h, abs=2e-4)
    top_free = img[1] - board.HEADER_IN / fig_h
    bottom_free = (1 - board.BOTTOM_IN / fig_h) - (note[1] + note[3])
    assert top_free == pytest.approx(bottom_free, abs=2e-4)
    _assert_drawn_clear(tmp_path / "copy.json", "portrait", {"t": "NOTE one"})


def test_two_notes_around_the_panels_each_get_a_full_width_row(tmp_path):
    pytest.importorskip("numpy")
    d = src.field_film(tmp_path, "sq", shape=(32, 32), curves=True)
    path = _write(tmp_path, [_note(_lines(2, "TOP"), (0.01, 0.085, 0.98, 0.08), "t1"), _field(d, (0.01, 0.2, 0.5, 0.5)),
                             _note(_lines(3, "BOTTOM"), (0.52, 0.2, 0.47, 0.5), "t2"), _curve(d, (0.01, 0.75, 0.98, 0.2))])
    code, got = _copy_to(tmp_path, path, "portrait")
    assert code == 0
    _assert_a_sound_layout("portrait", got)
    assert got["t1"][1] + got["t1"][3] <= got["a"][1] and got["t2"][1] >= got["c"][1] + got["c"][3]
    assert got["t1"][2] == pytest.approx(0.98, abs=1e-3) and got["t2"][2] == pytest.approx(0.98, abs=1e-3)
    _assert_drawn_clear(tmp_path / "copy.json", "portrait", {"t1": "TOP", "t2": "BOTTOM"})


def test_a_note_in_the_second_layout_counts_only_when_its_lines_fit_its_cell(tmp_path, capsys):
    pytest.importorskip("numpy")
    d = src.field_film(tmp_path, "sq", shape=(32, 32), curves=True)
    long_body = "\n".join(["A paragraph of the note that is long enough to wrap over several lines in a cell " * 3] * 4)
    path = _write(tmp_path, [_field(d, (0.01, 0.085, 0.4, 0.55)), _note(long_body, (0.42, 0.085, 0.57, 0.55)),
                             _curve(d, (0.01, 0.65, 0.98, 0.27))])
    out = tmp_path / "x.json"
    assert main.main(["new", str(path), "--size", "square", "-o", str(out)]) == 2
    assert "too many panels for this size" in capsys.readouterr().err and not out.exists()
    code, got = _copy_to(tmp_path, path, "portrait")                 # the first layout fits there
    assert code == 0
    _assert_a_sound_layout("portrait", got)
    _assert_drawn_clear(tmp_path / "copy.json", "portrait", {"t": "A paragraph"})



def test_the_refusal_names_4_5_only_where_it_has_more_room_and_a_shorter_note_only_with_a_note(tmp_path, capsys):
    pytest.importorskip("numpy")
    d = src.field_film(tmp_path, "sq", shape=(32, 32), curves=True)
    long_body = "\n".join(["A paragraph of the note that is long enough to wrap over several lines in a cell " * 3] * 4)
    with_note = _write(tmp_path, [_field(d, (0.01, 0.085, 0.4, 0.55)), _note(long_body, (0.42, 0.085, 0.57, 0.55)),
                                  _curve(d, (0.01, 0.65, 0.98, 0.27))], "n.json")
    f, g = board.Film(d), board.Film(src.frames_film(tmp_path, "fr", size=(80, 60)))
    prof = board.Film(src.profile_film(tmp_path, "p"))
    films = [("a", f), ("b", g), ("c", prof)]
    text = {}
    for shape in ("square", "4:5"):
        out = tmp_path / f"{shape[0]}.json"
        assert main.main(["new", str(with_note), "--size", shape, "-o", str(out)]) == 2
        text[shape] = capsys.readouterr().err
    assert "use portrait, 4:5, wide, a shorter note or fewer sources" in text["square"]
    assert "4:5" not in text["4:5"].replace("--size", "") and "a shorter note" in text["4:5"]
    with pytest.raises(BoardError, match="too many panels for this size; use portrait, 4:5, wide or fewer sources"):
        board.new_board([(str(f.dir), f), (str(g.dir), g), (str(prof.dir), prof)], sync="t", mixed_units=True,
                        size=SHAPES["square"])
    assert "4:5" not in board.too_many_message((1080, 1350), False)
    assert "4:5" in board.too_many_message((1000, 1000), False) and "4:5" not in board.too_many_message((1000, 1334), True)


# ── the warning text_outside_ID ─────────────────────────────────────────────

def _mono_font():
    """A font that is wider than DejaVu Sans: the monospaced one that matplotlib ships."""
    pytest.importorskip("matplotlib")
    import matplotlib
    path = Path(matplotlib.get_data_path()) / "fonts" / "ttf" / "DejaVuSansMono.ttf"
    if not path.is_file():
        pytest.skip("matplotlib has no DejaVuSansMono.ttf")
    return str(path)


def _outside_warnings(tmp_path, path, theme=None):
    """The text_outside_ warnings of a storyboard drawn at its own size (with a theme layer list)."""
    film = _film_module()
    import themes
    b = board.validate(json.loads(path.read_text(encoding="utf-8")))
    spec = theme if theme is not None else b.get("theme")
    t = None if spec is None else themes.resolve(themes.load_layers(spec, str(tmp_path)))
    comp = film.Composer(b, tuple(b["size"]), film.load_sources({p["source"]: p["source"] for p in b["panels"]
                                                                 if p["kind"] != "text"}), (0.0, 30.0), theme=t)
    try:
        return [w for w in film.layout_warnings(comp) if w["name"].startswith("text_outside_")]
    finally:
        comp.close()


def _three_paragraphs():
    return "\n".join([("Lorem ipsum dolor sit amet " * 15)[:390]] * 3)


def test_a_note_in_a_wider_font_that_runs_over_the_caption_is_warned_about_by_name(tmp_path):
    pytest.importorskip("numpy")
    d = src.field_film(tmp_path, "sq", shape=(32, 32), curves=False)
    path = _write(tmp_path, [_field(d, (0.01, 0.2, 0.4, 0.7)), _note(_three_paragraphs(), (0.45, 0.2, 0.5, 0.7))])
    mono = ["dark", {"font": {"regular": _mono_font()}}]
    code, _ = _copy_to(tmp_path, _write_theme(tmp_path, path, mono), "portrait")
    assert code == 0
    copy = tmp_path / "copy.json"
    got = _outside_warnings(tmp_path, copy)
    assert [w["name"] for w in got] == ["text_outside_t"] and got[0]["value"] > 0.5
    for words in ("panel t", "below its rect", "shorter note", "smaller text", "larger rect"):
        assert words in got[0]["text"], words
    assert _outside_warnings(tmp_path, copy, theme="dark") == []             # DejaVu Sans: the lines fit


def _write_theme(tmp_path, path, theme):
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["theme"] = theme
    out = tmp_path / "themed.json"
    out.write_text(json.dumps(raw), encoding="utf-8")
    return out


def test_a_note_with_a_hand_set_rect_that_is_too_small_is_warned_about(tmp_path):
    pytest.importorskip("numpy")
    d = src.field_film(tmp_path, "sq", shape=(32, 32), curves=False)
    small = _write(tmp_path, [_field(d, (0.01, 0.2, 0.4, 0.7)), _note(_lines(10), (0.45, 0.2, 0.5, 0.1))])
    big = _write(tmp_path, [_field(d, (0.01, 0.2, 0.4, 0.7)), _note(_lines(10), (0.45, 0.2, 0.5, 0.7))], "big.json")
    assert [w["name"] for w in _outside_warnings(tmp_path, small)] == ["text_outside_t"]
    assert _outside_warnings(tmp_path, big) == []


PROSE = ("Allen-Cahn beschreibt einen nicht erhaltenen Ordnungsparameter, bei dem die Domänen mit der Wurzel "
         "der Zeit wachsen. Cahn-Hilliard beschreibt dagegen eine erhaltene Konzentration, und dort wächst "
         "die Länge nur mit der dritten Wurzel. Dieses Beispiel nutzt die Demo-Quellen und zeigt beide Fälle "
         "nebeneinander.")


@pytest.mark.skipif(not (ENGINE_OK and main.find_tool("ffmpeg") and main.find_tool("ffprobe")),
                    reason="engine python or ffmpeg missing")
@pytest.mark.parametrize("shape", ["portrait", "square"])
def test_a_draft_measures_the_text_outside_warning_at_the_size_of_the_storyboard(tmp_path, monkeypatch, shape):
    """At 480 px the glyph widths are rounded up, so a note that fits the final film ran past its rect
    in the draft only, and the advice (a smaller text) could not help at text_scale 0.75."""
    pytest.importorskip("numpy")
    monkeypatch.setenv("SIMFILM_RUNS", str(tmp_path / "runs"))
    monkeypatch.setenv("SIMFILM_MIN_FREE_GB", "0")
    d = src.field_film(tmp_path, "sq", shape=(32, 32), curves=False)
    path = _write(tmp_path, [_field(d, (0.01, 0.2, 0.4, 0.7)), _note(PROSE, (0.45, 0.2, 0.5, 0.7))],
                  theme=["dark", {"text_scale": 0.75}], duration_s=1)
    code, _ = _copy_to(tmp_path, path, shape)
    assert code == 0
    copy = tmp_path / "copy.json"
    assert _outside_warnings(tmp_path, copy) == []                            # the final film is fine
    assert main.main(["render", str(copy), "--draft", "--np", "1"]) == 0
    result = json.loads(next((tmp_path / "runs").glob("render-*/render.json")).read_text(encoding="utf-8"))
    assert result["settings"]["size"][0] == 480
    assert [w["name"] for w in result["warnings"] if w["name"].startswith("text_outside_")] == []


def test_the_example_storyboard_and_its_copies_give_no_text_outside_warning(tmp_path):
    pytest.importorskip("numpy")
    d = src.field_film(tmp_path, "sq", shape=(32, 32), curves=True)
    raw = json.loads((src.KIT_DIR / "data" / "demo-storyboard.json").read_text(encoding="utf-8"))
    for p in raw["panels"]:
        if "source" in p:
            p["source"] = str(d)
        if p["kind"] == "curve":
            p["curve"].update(logx=False, logy=False, ghost=False, guides=[])
    path = tmp_path / "example.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    assert _outside_warnings(tmp_path, path) == []
    for shape in SHAPES:
        code, _ = _copy_to(tmp_path, path, shape, f"{shape[0]}.json")
        assert code == 0 and _outside_warnings(tmp_path, tmp_path / f"{shape[0]}.json") == [], shape


# ── the height of an image row when the colour bar sits at the side ─────────

def _assert_block_with_normal_gaps(got, shape, first, last, between):
    """`first`, then the images, then `last` (ids; None for no note) with the normal gap between neighbours,
    and the block centred in the free height."""
    fig_h = _fig_h(shape)
    chain = [i for i in (first, between, last) if i]
    for a, b in zip(chain, chain[1:]):
        assert got[b][1] - (got[a][1] + got[a][3]) == pytest.approx(board.STACK_GAP_IN / fig_h, abs=2e-4), (a, b)
    top_free = got[chain[0]][1] - board.HEADER_IN / fig_h
    bottom_free = (1 - board.BOTTOM_IN / fig_h) - (got[chain[-1]][1] + got[chain[-1]][3])
    assert top_free == pytest.approx(bottom_free, abs=2e-4)


def test_a_colour_bar_at_the_side_does_not_widen_the_gap_to_the_note(tmp_path):
    pytest.importorskip("numpy")
    d = src.field_film(tmp_path, "sq", shape=(32, 32), curves=False)
    path = _write(tmp_path, [_note(_lines(20), (0.01, 0.085, 0.98, 0.3), label=None), _field(d, (0.01, 0.4, 0.98, 0.5))],
                  theme=[{"text_scale": 0.75}])
    code, got = _copy_to(tmp_path, path, "portrait")
    assert code == 0
    _assert_a_sound_layout("portrait", got)
    _assert_block_with_normal_gaps(got, "portrait", "t", None, "a")          # 0.13 in, was 0.78 in


def test_two_notes_in_cells_below_the_images_have_the_normal_gap_and_the_block_is_centred(tmp_path):
    """Notes that do not fit in rows of their own are cells below the images (second layout). Without
    curves or profiles the image rows shrink to their images there too, and the block is centred."""
    pytest.importorskip("numpy")
    d = src.field_film(tmp_path, "sq", shape=(20, 20), curves=False)
    path = _write(tmp_path, [_field(d, (0.01, 0.2, 0.2, 0.3), "a"), _field(d, (0.3, 0.2, 0.2, 0.3), "b"),
                             _note(_lines(10), (0.01, 0.6, 0.3, 0.3), "t1", label=None),
                             _note(_lines(10), (0.4, 0.6, 0.3, 0.3), "t2", label=None)],
                  theme=[{"text_scale": 0.75}])
    code, got = _copy_to(tmp_path, path, "square")
    assert code == 0
    _assert_a_sound_layout("square", got)
    assert got["t1"][1] == got["t2"][1] and got["t1"][1] > got["a"][1]            # notes side by side, below
    assert got["t1"][0] < got["t2"][0] and got["t1"][0] == got["a"][0]
    _assert_block_with_normal_gaps(got, "square", "a", None, "t1")               # 0.13 in, was 0.34 in
    _assert_block_with_normal_gaps(got, "square", "b", None, "t2")


def test_a_wide_field_between_two_notes_in_4_5_has_the_normal_gap_on_both_sides(tmp_path):
    pytest.importorskip("numpy")
    d = src.field_film(tmp_path, "wide3", shape=(10, 30), curves=False)       # three times as wide as high
    path = _write(tmp_path, [_note(_lines(3, "UPPER"), (0.01, 0.085, 0.98, 0.1), "t1", label=None),
                             _field(d, (0.01, 0.2, 0.98, 0.5)),
                             _note(_lines(3, "LOWER"), (0.01, 0.75, 0.98, 0.1), "t2", label=None)])
    code, got = _copy_to(tmp_path, path, "4:5")
    assert code == 0
    _assert_a_sound_layout("4:5", got)
    _assert_block_with_normal_gaps(got, "4:5", "t1", "t2", "a")
    _assert_drawn_clear(tmp_path / "copy.json", "4:5", {"t1": "UPPER", "t2": "LOWER"})


def test_boards_with_curves_keep_the_row_height_of_their_images():
    image = board.StackItem((1.0, board.FRAMES_MARGINS, True), 0.0, True)
    cells = board._stack_best([image, board.StackItem()], 10.5, 20.0, board.STACK_GAP_IN)["cells"]
    assert cells[1][1] == pytest.approx(image.natural_height(10.5) + board.STACK_GAP_IN)
