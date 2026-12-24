"""Themes: the built-in values, lookup, merge, errors, contrast and colour positions.
Kit side, standard library only, except the colour distance test (numpy, skipped without it)."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "simfilm_sources_themes", Path(__file__).resolve().parent / "simfilm_sources.py")
src = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = src
_spec.loader.exec_module(src)
board = src.load_board()
from simfilm import themes  # noqa: E402
BoardError = board.BoardError

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32     # only the first bytes count on the kit side


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """An own theme folder, set through SIMFILM_THEMES."""
    d = tmp_path / "own"
    d.mkdir()
    monkeypatch.setenv("SIMFILM_THEMES", str(d))
    return d


def write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def lab_theme(tmp_path):
    """A theme file with logo, font and colours, all invented."""
    (tmp_path / "logo.png").write_bytes(PNG)
    (tmp_path / "serif.ttf").write_bytes(b"not a real font")
    return write(tmp_path / "lab.json", {
        "colors": {"background": "#fff8ee", "text": "#222222"},
        "series_colors": ["#112233", "#445566"], "text_scale": 1.1,
        "font": "serif.ttf", "logo": {"file": "logo.png", "place": "bottom right"}})


def resolved(spec, base):
    return themes.resolve(themes.load_layers(spec, base))


# ── 1. the built-in values ──────────────────────────────────────────────────

def test_light_has_the_literal_values():
    assert themes.BUILTIN["light"]["colors"] == {
        "background": "#ffffff", "plot": "#ffffff", "text": "#11161c", "label": "#1d232b",
        "muted": "#555c66", "axes": "#000000", "grid": "#e6e8eb", "ghost": "#b8bec7",
        "reference": "#111111", "end_note": "#aa3333", "caption_text": "#11161c",
        "caption_fill": "#fff6d6", "caption_edge": "#e0c068", "empty": "#9aa0a6",
        "divider": "#555c66"}
    assert themes.BUILTIN["light"]["series_colors"] == [
        "#1f6fd1", "#cb7e19", "#8b264f", "#6f650d", "#02a671", "#6206c5"]


def test_dark_and_contrast_have_the_literal_values():
    d, c = themes.BUILTIN["dark"], themes.BUILTIN["contrast"]
    assert d["colors"]["background"] == "#14171c" and d["colors"]["axes"] == "#c9ced6"
    assert d["series_colors"] == ["#56b4e9", "#e69f00", "#009e73", "#f0e442", "#cc79a7", "#d55e00"]
    assert c["series_colors"] == ["#076afe", "#bd5700", "#006952", "#000000", "#7f1277", "#8e698d"]
    assert (c["text_scale"], c["line_scale"]) == (1.12, 1.4)
    for name, t in themes.BUILTIN.items():
        assert set(t["colors"]) == set(themes.COLOR_KEYS), name
        assert "font" not in t and "logo" not in t, name


# ── 2. lookup and merge ─────────────────────────────────────────────────────

def test_a_name_gives_the_built_in_theme(folder, tmp_path):
    t = resolved("dark", tmp_path)
    assert t["colors"]["background"] == "#14171c"
    assert t["font"] is None and t["logo"] is None


def test_a_path_and_a_name_in_the_own_folder_find_the_same_file(folder, tmp_path):
    write(folder / "warm.json", {"colors": {"background": "#fff0e0"}})
    by_name = resolved("warm", tmp_path)
    by_path = resolved(str(folder / "warm.json"), tmp_path)
    assert by_name == by_path
    assert by_name["colors"]["background"] == "#fff0e0"
    assert by_name["colors"]["text"] == "#11161c"          # the rest comes from light


def test_a_relative_path_counts_from_the_base_folder(tmp_path):
    (tmp_path / "sub").mkdir()
    write(tmp_path / "sub" / "x.json", {"text_scale": 1.2})
    assert resolved("sub/x.json", tmp_path)["text_scale"] == 1.2


def test_list_shows_built_ins_first_then_own_files_in_order(folder):
    write(folder / "b-theme.json", {"description": "second"})
    write(folder / "a-theme.json", {"description": "first"})
    names = [t["name"] for t in themes.list_themes()]
    assert names == ["light", "dark", "contrast", "a-theme", "b-theme"]
    assert themes.list_themes()[3]["description"] == "first"


def test_a_broken_own_file_is_listed_with_its_error(folder):
    (folder / "bad.json").write_text("{", encoding="utf-8")
    write(folder / "dark.json", {})
    rows = {t["name"]: t for t in themes.list_themes()}
    assert rows["bad"]["error"] and "bad.json" in rows["bad"]["error"]
    assert "built-in theme" in rows["dark"]["error"] and rows["light"]["error"] is None


def test_dark_on_top_of_a_file_keeps_logo_and_font(folder, tmp_path):
    lab = lab_theme(tmp_path)
    t = resolved([str(lab), "dark"], tmp_path)
    assert t["colors"] == {**themes.BUILTIN["dark"]["colors"]}
    assert t["series_colors"] == themes.BUILTIN["dark"]["series_colors"]
    assert t["text_scale"] == 1.0
    assert t["font"]["regular"].endswith("serif.ttf") and t["logo"]["place"] == "bottom right"


def test_dark_and_a_logo_file_give_the_same_as_the_list_the_other_way(folder, tmp_path):
    lab = lab_theme(tmp_path)
    write(tmp_path / "logo-only.json", {"logo": {"file": "logo.png"}})
    a = resolved(["dark", str(tmp_path / "logo-only.json")], tmp_path)
    b = resolved(["dark", {"logo": {"file": str(tmp_path / "logo.png")}}], tmp_path)
    assert a == b
    assert a["colors"]["background"] == "#14171c" and a["logo"]["place"] == "top right"


def test_the_command_line_theme_lies_on_top_of_the_storyboard(folder, tmp_path):
    lab = lab_theme(tmp_path)
    story = themes.load_layers([str(lab)], tmp_path)
    cli = themes.load_layers(["dark"], tmp_path)
    t = themes.resolve(story + cli)
    assert t["colors"]["background"] == "#14171c" and t["font"] is not None


def test_colors_merge_key_by_key_and_other_keys_replace_whole(tmp_path):
    t = resolved([{"colors": {"text": "#101010"}, "series_colors": ["#ff0000"]},
                  {"colors": {"grid": "#eeeeee"}}], tmp_path)
    assert t["colors"]["text"] == "#101010" and t["colors"]["grid"] == "#eeeeee"
    assert t["series_colors"] == ["#ff0000"]


def test_null_clears_font_and_logo(folder, tmp_path):
    lab = lab_theme(tmp_path)
    t = resolved([str(lab), {"font": None, "logo": None}], tmp_path)
    assert t["font"] is None and t["logo"] is None


def test_a_plain_font_string_comes_out_in_the_full_shape(tmp_path):
    lab_theme(tmp_path)
    full = themes.full_shape(resolved({"font": "serif.ttf"}, tmp_path))
    assert full["font"] == {"regular": str(tmp_path / "serif.ttf"), "bold": None}
    assert full["logo"] is None and len(full["colors"]) == 15


def test_colours_come_out_as_rrggbb(tmp_path):
    t = resolved({"colors": {"text": "#abc", "grid": "Silver"}}, tmp_path)
    assert t["colors"]["text"] == "#aabbcc" and t["colors"]["grid"] == "#c0c0c0"


# ── 3. errors, one per row of the table ─────────────────────────────────────

def error(spec, base="."):
    with pytest.raises(BoardError) as exc:
        themes.load_layers(spec, base)
    return str(exc.value)


def test_error_unknown_name_suggests_a_close_one(folder):
    msg = error("drak")
    assert msg.startswith("theme 'drak': not a built-in theme (light, dark, contrast) and no drak.json in")
    assert "similar: dark" in msg


def test_error_file_missing_or_not_json(tmp_path):
    assert error(str(tmp_path / "no.json")).endswith("no.json: no such file")
    (tmp_path / "bad.json").write_text('{\n"colors": {\n"text": }', encoding="utf-8")
    assert "bad.json: line 3" in error(str(tmp_path / "bad.json"))


def test_error_unknown_key_names_the_path_and_a_close_one():
    msg = error({"colors": {"backgroud": "#fff"}})
    assert msg.startswith("theme.colors.backgroud: unknown field; allowed:")
    assert "similar: background" in msg


def test_error_base_points_to_the_list():
    assert 'write a list instead: ["dark", "lab.json"]' in error({"base": "dark"})


@pytest.mark.parametrize("spec", [
    None, {"text_scale": None}, {"colors": None}, {"colors": {"text": None}},
    {"series_colors": None}])
def test_error_null_where_it_is_not_allowed(spec):
    assert "null is not allowed here" in error(spec)


def test_error_null_logo_place(tmp_path):
    (tmp_path / "l.png").write_bytes(PNG)
    assert "logo.place: null is not allowed here" in error(
        {"logo": {"file": "l.png", "place": None}}, tmp_path)


def test_error_text_scale_null_names_the_key():
    assert error({"text_scale": None}) == "theme.text_scale: null is not allowed here; leave the key out"


def test_error_bad_colour_lists_the_names():
    msg = error({"colors": {"text": "redd"}})
    assert msg.startswith("theme.colors.text: 'redd' is not a colour; write #rrggbb or one of black,")


@pytest.mark.parametrize("key, value, text", [
    ("text_scale", 1.5, "theme.text_scale: 1.5 is outside 0.75 to 1.2"),
    ("text_scale", 0.7, "outside 0.75 to 1.2"),
    ("line_scale", 2.5, "theme.line_scale: 2.5 is outside 0.6 to 2"),
    ("line_scale", True, "needs a number"),
    ("series_colors", [], "1 to 12 colours"),
    ("series_colors", ["#000000"] * 13, "1 to 12 colours")])
def test_error_value_out_of_range(key, value, text):
    assert text in error({key: value})


def test_error_own_file_with_a_built_in_name(folder):
    write(folder / "dark.json", {})
    msg = error("dark")
    assert msg.endswith("dark.json: 'dark' is a built-in theme; rename the file")


def test_error_logo_and_font_files(tmp_path):
    assert "no such file" in error({"logo": {"file": "none.png"}}, tmp_path)
    (tmp_path / "a.svg").write_text("<svg xmlns='x'></svg>", encoding="utf-8")
    assert "export it as a PNG at least 200 px high" in error({"logo": {"file": "a.svg"}}, tmp_path)
    (tmp_path / "a.pdf").write_bytes(b"%PDF-1.4")
    assert "export it as a PNG at least 200 px high" in error({"logo": {"file": "a.pdf"}}, tmp_path)
    (tmp_path / "a.txt").write_text("hello", encoding="utf-8")
    assert "not a PNG or JPEG file" in error({"logo": {"file": "a.txt"}}, tmp_path)
    (tmp_path / "l.png").write_bytes(PNG)
    assert "must be one of top right, bottom right" in error(
        {"logo": {"file": "l.png", "place": "left"}}, tmp_path)
    for name in ("f.ttc", "f.woff", "f.woff2"):
        (tmp_path / name).write_bytes(b"x")
        assert "is not a .ttf or .otf file" in error({"font": name}, tmp_path)
    assert "no such file" in error({"font": "none.ttf"}, tmp_path)


def test_error_font_family_name_says_where_fonts_lie():
    assert error({"font": "Arial"}) == (
        "theme.font: 'Arial' is not a .ttf or .otf file. Give the file; fonts lie in "
        "~/.local/share/fonts and /usr/share/fonts (Linux), C:\\Windows\\Fonts (Windows)")


def test_error_a_theme_name_has_a_safe_alphabet():
    assert "not a theme name" in error("Dark Mode")
    assert "not a theme name" in error("x y")


def test_error_a_list_in_a_list_and_an_empty_list():
    assert "a list inside a list" in error([["dark"]])
    assert "the list is empty" in error([])


# ── 4. contrast and colour distance ─────────────────────────────────────────

def test_contrast_of_two_known_pairs():
    assert themes.contrast("#000000", "#ffffff") == pytest.approx(21.0)
    assert themes.contrast("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)
    assert themes.contrast("#ffffff", "#000000") == pytest.approx(21.0)


@pytest.mark.parametrize("name", ["light", "dark", "contrast"])
def test_built_in_texts_and_curves_have_enough_contrast(name):
    c = themes.BUILTIN[name]["colors"]
    for key in ("text", "label", "muted", "axes", "end_note"):
        assert themes.contrast(c[key], c["background"]) >= 4.5, (name, key)
    assert themes.contrast(c["caption_text"], c["caption_fill"]) >= 4.5
    need = 3.0 if name == "light" else 4.5
    for i, s in enumerate(themes.BUILTIN[name]["series_colors"], 1):
        assert themes.contrast(s, c["plot"]) >= need, (name, i)


@pytest.mark.parametrize("name", ["light", "dark", "contrast"])
def test_every_guide_keeps_its_distance_to_curve_and_plot(name):
    t = themes.BUILTIN[name]
    for s in t["series_colors"]:
        g = themes.guide_color(s, t["colors"]["plot"])
        assert themes.contrast(g, s) >= 1.25, (name, s)
        assert themes.contrast(g, t["colors"]["plot"]) >= 3, (name, s)


def test_guide_shades_follow_the_plot_colour():
    dark_shade = tuple(0.55 * v for v in themes.rgb("#1f6fd1"))
    assert themes.guide_color("#1f6fd1", "#ffffff") == pytest.approx(dark_shade)
    light_shade = tuple(0.55 * v + 0.45 for v in themes.rgb("#56b4e9"))
    assert themes.guide_color("#56b4e9", "#14171c") == pytest.approx(light_shade)


def test_the_old_guide_of_the_old_colours_is_unchanged():
    # light always takes the darker shade, as before 0.2.0
    for s in themes.OLD_SERIES_COLORS:
        assert themes.guide_color(s, "#ffffff") == pytest.approx(tuple(0.55 * v for v in themes.rgb(s)))


def test_curves_stay_apart_in_four_kinds_of_sight():
    np = pytest.importorskip("numpy")
    machado = {
        "normal": np.eye(3),
        "protan": np.array([[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216],
                            [-0.003882, -0.048116, 1.051998]]),
        "deutan": np.array([[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413],
                            [-0.011820, 0.042940, 0.968881]]),
        "tritan": np.array([[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602],
                            [0.004733, 0.691367, 0.303900]])}
    xyz = np.array([[.4124564, .3575761, .1804375], [.2126729, .7151522, .0721750],
                    [.0193339, .1191920, .9503041]])

    def lin(h):
        c = np.array(themes.rgb(h))
        return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)

    def lab(v):
        t = (v @ xyz.T) / np.array([.95047, 1, 1.08883])
        f = np.where(t > 216 / 24389, np.cbrt(t), (24389 / 27 * t + 16) / 116)
        return np.array([116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])])

    def de2000(p, q):
        L1, a1, b1 = p
        L2, a2, b2 = q
        cm = (np.hypot(a1, b1) + np.hypot(a2, b2)) / 2
        g = .5 * (1 - np.sqrt(cm ** 7 / (cm ** 7 + 25. ** 7)))
        a1, a2 = a1 * (1 + g), a2 * (1 + g)
        c1, c2 = np.hypot(a1, b1), np.hypot(a2, b2)
        h1 = np.degrees(np.arctan2(b1, a1)) % 360
        h2 = np.degrees(np.arctan2(b2, a2)) % 360
        d = h2 - h1
        d = d - 360 if d > 180 else d + 360 if d < -180 else d
        dh = 2 * np.sqrt(c1 * c2) * np.sin(np.radians(d / 2))
        lm, cb, s = (L1 + L2) / 2, (c1 + c2) / 2, h1 + h2
        hb = s / 2 if abs(h1 - h2) <= 180 else (s + 360) / 2 if s < 360 else (s - 360) / 2
        cs = lambda x: np.cos(np.radians(x))
        tt = 1 - .17 * cs(hb - 30) + .24 * cs(2 * hb) + .32 * cs(3 * hb + 6) - .2 * cs(4 * hb - 63)
        sl = 1 + .015 * (lm - 50) ** 2 / np.sqrt(20 + (lm - 50) ** 2)
        sc, sh = 1 + .045 * cb, 1 + .015 * cb * tt
        rt = -2 * np.sqrt(cb ** 7 / (cb ** 7 + 25. ** 7)) * np.sin(np.radians(60 * np.exp(-((hb - 275) / 25) ** 2)))
        x, y, w = (L2 - L1) / sl, (c2 - c1) / sc, dh / sh
        return float(np.sqrt(max(x * x + y * y + w * w + rt * y * w, 0)))

    for name, t in themes.BUILTIN.items():
        for kind, m in machado.items():
            labs = [lab(np.clip(m @ lin(h), 0, 1)) for h in t["series_colors"]]
            for i in range(6):
                for j in range(i + 1, 6):
                    assert de2000(labs[i], labs[j]) >= 10, (name, kind, i + 1, j + 1)


# ── colour positions of single curves ───────────────────────────────────────

def test_free_curves_follow_the_named_positions():
    assert themes.color_positions(6, [2, None, None]) == [2, 3, 4]


def test_no_named_position_gives_the_order_by_place():
    assert themes.color_positions(6, [None] * 4) == [1, 2, 3, 4]


def test_all_positions_named_leave_the_free_curves_the_two_left():
    assert themes.color_positions(3, [2, 3, None]) == [2, 3, 1]
    assert themes.color_positions(4, [1, 2, 3, 4, None, None]) == [1, 2, 3, 4, 1, 2]


def test_a_fixed_colour_takes_no_position_but_counts_as_a_place():
    assert themes.color_positions(6, ["#abcdef", None, None]) == ["#abcdef", 2, 3]


def test_a_position_beyond_the_list_starts_again():
    assert themes.color_positions(3, [4, 8]) == [1, 2]
    assert themes.color_positions(6, [7, None]) == [1, 2]


def test_more_curves_than_colours_go_round():
    assert themes.color_positions(2, [None] * 5) == [1, 2, 1, 2, 1]


# ── engine side: the composer draws the theme ───────────────────────────────

def _film_module():
    pytest.importorskip("numpy")
    pytest.importorskip("matplotlib")
    pytest.importorskip("PIL")
    sys.path.insert(0, str(src.KIT_DIR))
    try:
        sys.modules.setdefault("board", board)
        spec = importlib.util.spec_from_file_location("simfilm_film_themes", src.KIT_DIR / "film.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(src.KIT_DIR))
    return mod


def compose(film, panels, sources, theme=None, size=(640, 360), tau_range=(0.0, 3.0), **top):
    b = board.validate(src.board_for(panels, size=list(size), **top))
    t = None if theme is None else themes.resolve(themes.load_layers(theme, "."))
    return film.Composer(b, size, film.load_sources(sources), tau_range, theme=t)


def two_runs(tmp_path):
    a = src.field_film(tmp_path, "a", values=(-15000.0, 0.0, 15000.0))
    p = src.profile_film(tmp_path, "p")
    f = src.frames_film(tmp_path, "f")
    return {"a:r": a, "p:r": p, "f:r": f}


def all_kinds(guides=True):
    curve = {"x": "t", "y": "L", "logx": True, "logy": True,
             "series": [{"source": "a:r", "y": "L", "label": "second"}]}
    if guides:
        curve["guides"] = [{"slope": 0.5, "label": "1/2"}, {"slope": 0.25, "series": 1}]
    return [
        {"id": "fld", "kind": "field", "source": "a:r", "rect": [0.0, 0.1, 0.3, 0.4], "label": "field",
         "field": {"cmap": "viridis", "label": "stress in MPa"}},
        {"id": "pro", "kind": "profile", "source": "p:r", "rect": [0.3, 0.1, 0.35, 0.4], "label": "profile"},
        {"id": "frm", "kind": "frames", "source": "f:r", "rect": [0.65, 0.1, 0.35, 0.4], "label": "frames"},
        {"id": "cur", "kind": "curve", "source": "a:r", "rect": [0.0, 0.5, 0.7, 0.4], "label": "curves",
         "curve": curve},
        {"id": "txt", "kind": "text", "rect": [0.7, 0.5, 0.3, 0.4], "label": "text", "text": {"body": "σ in GPa"}},
    ]


def test_no_theme_and_light_give_equal_pixels(tmp_path):
    film = _film_module()
    np = pytest.importorskip("numpy")
    s = two_runs(tmp_path)
    plain = compose(film, all_kinds(), s)
    light = compose(film, all_kinds(), s, theme="light")
    for tau in (0.0, 1.0, 3.0):
        assert np.array_equal(plain.draw(tau), light.draw(tau))


def test_light_draws_black_axes_of_width_08_on_white(tmp_path):
    film = _film_module()
    comp = compose(film, all_kinds(), two_runs(tmp_path), theme="light")
    ax = comp.panels[1].ax
    assert matplotlib_hex(ax.spines["left"].get_edgecolor()) == "#000000"
    assert ax.spines["left"].get_linewidth() == pytest.approx(0.8)
    assert matplotlib_hex(ax.get_facecolor()) == "#ffffff"
    assert matplotlib_hex(comp.fig.get_facecolor()) == "#ffffff"


def matplotlib_hex(color):
    from matplotlib.colors import to_hex
    return to_hex(color)


def test_dark_draws_no_white_pixel_and_no_black_text(tmp_path):
    film = _film_module()
    np = pytest.importorskip("numpy")
    from matplotlib.text import Text
    comp = compose(film, all_kinds(), two_runs(tmp_path), theme="dark", size=(960, 540),
                   captions=[{"from": 0.0, "to": 3.0, "text": "caption"}])
    for tau in (0.0, 1.0, 3.0):
        frame = comp.draw(tau)
        assert not np.any(np.all(frame > 250, axis=2)), tau
    for t in comp.fig.findobj(Text):
        if t.get_text() and t.get_visible():
            assert matplotlib_hex(t.get_color()) != "#000000", t.get_text()
    assert matplotlib_hex(comp.fig.get_facecolor()) == "#14171c"


@pytest.mark.parametrize("name", ["light", "dark", "contrast"])
def test_guides_of_the_built_in_themes_keep_their_distance(tmp_path, name):
    film = _film_module()
    comp = compose(film, all_kinds(), two_runs(tmp_path), theme=name)
    panel = comp.panels[3]
    plot = comp.colors["plot"]
    guides = [ln for ln in panel.ax.lines if hasattr(ln, "guide_label")]
    assert len(guides) == 2
    for g, series in zip(guides, (panel.series[0], panel.series[1])):
        color = matplotlib_hex(g.get_color())
        assert themes.contrast(color, series["color"]) >= 1.25
        assert themes.contrast(color, plot) >= 3


@pytest.mark.parametrize("scale", [0.75, 1.07, 1.2])
def test_text_scale_draws_whole_point_sizes(tmp_path, scale):
    film = _film_module()
    comp = compose(film, all_kinds(), two_runs(tmp_path), theme={"text_scale": scale},
                   title="Titel", captions=[{"from": 0.0, "to": 3.0, "text": "Beschriftung"}])
    comp.draw(1.0)
    assert comp.sizes == themes.text_sizes(scale)
    assert all(isinstance(v, int) for v in comp.sizes.values())
    assert comp.title.get_fontsize() <= comp.sizes["title"] and comp.title.get_fontsize() >= film.TITLE_MIN
    assert comp.panels[0].label_text.get_fontsize() == comp.sizes["panel"]


def colour_bar_overshoot_in(film, tmp_path, theme):
    """Inches by which the drawing of a width-limited field panel reaches past its box."""
    a = src.field_film(tmp_path, "w", values=(-15000.0, 0.0, 15000.0), shape=(4, 8))
    import json as _json
    meta = _json.loads((a / "meta.json").read_text())
    meta.update(extent=[0, 8, 0, 4], unit_xy="nm", field_label="stress in MPa", cmap="RdBu_r",
                vmin=-15000, vmax=15000)
    (a / "meta.json").write_text(_json.dumps(meta), encoding="utf-8")
    comp = compose(film, [{"id": "w", "kind": "field", "source": "w:r", "rect": [0.0, 0.1, 0.3, 0.8],
                           "label": "stress"}], {"w:r": a}, theme=theme, size=(1920, 1080))
    panel = comp.panels[0]
    bb = panel.drawing_bbox()
    box_right = (panel.box[0] + panel.box[2]) * comp.size[0]
    return (bb.x1 - box_right) / comp.dpi


def test_larger_text_does_not_reach_further_out_of_a_width_limited_field(tmp_path):
    film = _film_module()
    light = colour_bar_overshoot_in(film, tmp_path / "l", "light")
    contrast = colour_bar_overshoot_in(film, tmp_path / "c", "contrast")
    assert contrast <= light + 1e-6
