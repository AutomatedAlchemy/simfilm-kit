"""Themes: the built-in values, lookup, merge, errors, contrast and colour positions.
Kit side, standard library only, except the colour distance test (numpy, skipped without it)."""
import importlib.util
import json
import os
import shutil
import sys
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "simfilm_sources_themes", Path(__file__).resolve().parent / "simfilm_sources.py")
src = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = src
_spec.loader.exec_module(src)
board = src.load_board()
main = src.load_main()
from simfilm import themes  # noqa: E402
BoardError = board.BoardError

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32 + b"\x00\x00\x00\x00IEND\xaeB`\x82"   # the kit side reads the first and last bytes


def font_bytes(tags=(b"cmap", b"head", b"glyf")):
    """The table list of a font and nothing else; the kit side reads no more."""
    import struct
    head = b"\x00\x01\x00\x00" + struct.pack(">HHHH", len(tags), 0, 0, 0)
    start = len(head) + 16 * len(tags)
    return head + b"".join(t + struct.pack(">III", 0, start, 4) for t in tags) + b"\x00" * 4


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
    (tmp_path / "serif.ttf").write_bytes(font_bytes())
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


def test_error_absurd_files_give_one_short_line(tmp_path):
    (tmp_path / "deep.json").write_text("[" * 100000, encoding="utf-8")
    text = error(str(tmp_path / "deep.json"))
    assert text.endswith("the JSON is nested too deeply") and "\n" not in text
    (tmp_path / "huge.json").write_text('{"text_scale": 1' + "0" * 400 + "}", encoding="utf-8")
    text = error(str(tmp_path / "huge.json"))
    assert "text_scale: needs a number, got 1000" in text and len(text) < 200 + len(str(tmp_path))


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


def test_error_a_damaged_font_or_logo_file_is_found_before_the_run(tmp_path):
    ok = font_bytes()
    cases = {"fake.ttf": (b"not a font", "not a TrueType or OpenType font file"),
             "cut.ttf": (ok[:40], "cut off or damaged"),
             "short.ttf": (ok[:-3], "reaches beyond the end"),
             "nocmap.ttf": (font_bytes((b"head", b"glyf")), "no character map"),
             "emoji.ttf": (font_bytes((b"cmap", b"head", b"CBDT", b"CBLC")), "no outlines"),
             "coll.ttf": (b"ttcf" + ok[4:], "font collection")}
    for name, (data, text) in cases.items():
        (tmp_path / name).write_bytes(data)
        msg = error({"font": name}, tmp_path)
        assert "cannot be used as a font" in msg and text in msg, name
    (tmp_path / "otf.otf").write_bytes(font_bytes((b"cmap", b"head", b"CFF ")))
    assert themes.resolve(themes.load_layers({"font": "otf.otf"}, tmp_path))["font"]
    (tmp_path / "cut.png").write_bytes(PNG[:-12])
    assert "the PNG is cut off" in error({"logo": {"file": "cut.png"}}, tmp_path)
    (tmp_path / "cut.jpg").write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 100)
    assert "the JPEG is cut off" in error({"logo": {"file": "cut.jpg"}}, tmp_path)
    (tmp_path / "ok.jpg").write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 100 + b"\xff\xd9\x00")
    assert themes.resolve(themes.load_layers({"logo": {"file": "ok.jpg"}}, tmp_path))["logo"]


def test_an_unreadable_logo_is_an_error_message_and_the_theme_is_still_listed(folder):
    logo = folder / "logo.png"
    logo.write_bytes(PNG)
    write(folder / "lab.json", {"logo": {"file": "logo.png"}})
    logo.chmod(0)
    try:
        if os.access(logo, os.R_OK):
            pytest.skip("the file can be read in spite of mode 0 (running as root)")
        msg = error({"logo": {"file": "logo.png"}}, folder)
        assert "cannot be used as a logo" in msg and "it cannot be read" in msg
        rows = {t["name"]: t for t in themes.list_themes()}
        assert "cannot be read" in rows["lab"]["error"]
    finally:
        logo.chmod(0o600)


def test_a_file_in_a_closed_folder_is_an_error_message_and_the_theme_is_still_listed(folder, tmp_path):
    closed = tmp_path / "closed"
    closed.mkdir()
    (closed / "logo.png").write_bytes(PNG)
    (closed / "serif.ttf").write_bytes(font_bytes())
    write(closed / "in.json", {"colors": {"background": "#ffffff"}})
    write(folder / "logo_t.json", {"logo": {"file": str(closed / "logo.png")}})
    write(folder / "font_t.json", {"font": str(closed / "serif.ttf")})
    write(folder / "plain.json", {"colors": {"background": "#ffffff"}})
    closed.chmod(0)
    try:
        if os.access(closed, os.X_OK):
            pytest.skip("the folder can be entered in spite of mode 0 (running as root)")
        assert "cannot be used as a logo" in error({"logo": {"file": str(closed / "logo.png")}})
        assert "cannot be used as a font" in error({"font": str(closed / "serif.ttf")})
        assert "Permission denied" in error(str(closed / "in.json"))
        rows = {t["name"]: t for t in themes.list_themes()}
        assert "Permission denied" in rows["logo_t"]["error"]
        assert "Permission denied" in rows["font_t"]["error"]
        assert rows["plain"]["error"] is None
    finally:
        closed.chmod(0o700)


def test_a_broken_link_in_the_theme_folder_does_not_hide_the_other_themes(folder):
    write(folder / "plain.json", {"colors": {"background": "#ffffff"}})
    (folder / "loop.json").symlink_to(folder / "loop.json")
    assert [t["name"] for t in themes.list_themes()] == [*themes.BUILTIN, "plain"]


def test_a_theme_folder_that_cannot_be_entered_stops_only_the_own_themes(folder):
    write(folder / "plain.json", {"colors": {"background": "#ffffff"}})
    folder.chmod(0)
    try:
        if os.access(folder, os.X_OK):
            pytest.skip("the folder can be entered in spite of mode 0 (running as root)")
        assert themes.load_layers("dark", ".")[0]["kind"] == "built-in"
        assert "plain.json: Permission denied" in error("plain")
        assert [t["name"] for t in themes.list_themes()] == list(themes.BUILTIN)
    finally:
        folder.chmod(0o700)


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
    # the matrices of the colour blindness simulation: Machado, Oliveira, Fernandes (2009), see README References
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

    # CIEDE2000 as in Sharma, Wu, Dalal (2005), see README References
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


def test_dark_with_a_mask_and_a_discrete_colour_bar_has_no_white_pixel(tmp_path):
    film = _film_module()
    np = pytest.importorskip("numpy")
    import json as _json
    a = src.field_film(tmp_path, "d", values=(-1.0, 1.0, -1.0), shape=(8, 8))
    meta = _json.loads((a / "meta.json").read_text())
    meta.update(field_values=[-1, 1], cmap="coolwarm_r", extent=[0, 8, 0, 8], unit_xy="nm")
    (a / "meta.json").write_text(_json.dumps(meta), encoding="utf-8")
    mask = np.zeros((8, 8), bool)
    mask[0, :] = True
    np.save(a / "mask.npy", mask)
    panels = [{"id": "d", "kind": "field", "source": "d:r", "rect": [0.0, 0.1, 0.5, 0.8], "label": "phases",
               "field": {"label": "phase"}},
              {"id": "c", "kind": "curve", "source": "d:r", "rect": [0.5, 0.1, 0.5, 0.8],
               "curve": {"x": "t", "y": "L"}}]
    comp = compose(film, panels, {"d:r": a}, theme="dark", size=(960, 540), title="Phasen", footer="Fuß")
    for tau in (0.0, 1.0, 3.0):
        assert not np.any(np.all(comp.draw(tau) > 250, axis=2)), tau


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


# ── 5. the `themes` command and the storyboard key ──────────────────────────

def test_themes_command_lists_and_shows(folder, capsys):
    write(folder / "mine.json", {"description": "invented", "series_colors": ["#112233"]})
    assert main.main(["themes"]) == 0
    out = capsys.readouterr().out
    assert all(name in out for name in ("light", "dark", "contrast", "mine", "invented"))
    assert main.main(["themes", "dark"]) == 0
    out = capsys.readouterr().out
    assert "   1  #56b4e9" in out and "background" in out and "#14171c" in out
    assert main.main(["themes", "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert [r["name"] for r in rows][:3] == ["light", "dark", "contrast"] and rows[-1]["name"] == "mine"


def test_themes_json_loads_again_from_another_folder(tmp_path, capsys):
    lab = lab_theme(tmp_path)
    assert main.main(["themes", f"dark,{lab}", "--json"]) == 0
    shape = json.loads(capsys.readouterr().out)
    elsewhere = tmp_path / "other"
    elsewhere.mkdir()
    saved = write(elsewhere / "copy.json", shape)
    assert themes.load_file(saved) == resolved(["dark", str(lab)], tmp_path)


def test_themes_without_an_engine_or_a_run_folder(folder, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SIMFILM_RUNS", str(tmp_path / "no-runs"))
    monkeypatch.setenv("SIMFILM_PYTHON", str(tmp_path / "no-python"))
    assert main.main(["themes", "contrast"]) == 0 and not (tmp_path / "no-runs").exists()


TEXT_PANEL = [{"id": "t", "kind": "text", "rect": [0, 0, 1, 1], "text": {"body": "x"}}]


def test_storyboard_theme_key_is_checked_in_shape():
    ok = board.validate(src.board_for(TEXT_PANEL, theme=["dark", {"text_scale": 1.1}]))
    assert ok["theme"] == ["dark", {"text_scale": 1.1}]
    for bad, text in ((None, "null is not allowed"), ([], "the list is empty"),
                      ([["dark"]], "a list inside a list"), ({"colors": {"x": "#fff"}}, "colors.x")):
        with pytest.raises(BoardError, match=text):
            board.validate(src.board_for(TEXT_PANEL, theme=bad))


def test_curve_keys_are_checked():
    def curve(**extra):
        return [{"id": "c", "kind": "curve", "source": "s:r", "rect": [0, 0, 1, 1],
                 "curve": {"y": "L", **extra}}]
    board.validate(src.board_for(curve(color=2, width=3.5, style="dashed")))
    board.validate(src.board_for(curve(color="#ABC", width=None, style=None)))
    with pytest.raises(BoardError, match=r"panels\[0\].curve.color: needs a position"):
        board.validate(src.board_for(curve(color=0)))
    with pytest.raises(BoardError, match=r"curve.width: needs a number from 1 to 8"):
        board.validate(src.board_for(curve(width=9)))
    with pytest.raises(BoardError, match=r"curve.style: must be one of solid, dashed"):
        board.validate(src.board_for(curve(style="wavy")))
    series = curve(series=[{"source": "t:r", "y": "L", "color": 0}])
    with pytest.raises(BoardError, match=r"series\[0\].color: needs a position \(1, 2, \.\.\.\) or a colour, got 0"):
        board.validate(src.board_for(series))
    prof = [{"id": "p", "kind": "profile", "source": "s:r", "rect": [0, 0, 1, 1],
             "profile": {"color": "navy", "width": 2}}]
    board.validate(src.board_for(prof))
    prof[0]["profile"]["style"] = "dotted"               # the profile line is always solid: not accepted, not ignored
    with pytest.raises(BoardError, match=r"profile.style: unknown field"):
        board.validate(src.board_for(prof))


def test_curve_series_passes_the_keys_on_with_a_hex_colour():
    b = board.validate(src.board_for([
        {"id": "c", "kind": "curve", "source": "s:r", "rect": [0, 0, 1, 1],
         "curve": {"y": "L", "color": "Navy", "width": 4,
                   "series": [{"source": "t:r", "y": "L", "color": 2, "style": "dotted"}]}}]))
    first, second = board.curve_series(b, b["panels"][0])
    assert (first["color"], first["width"], "style" in first) == ("#000080", 4, False)
    assert (second["color"], second["style"], "width" in second) == (2, "dotted", False)


# ── 6. `new`: one colour number per source ──────────────────────────────────

def _three_films(tmp_path):
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    field = src.field_film(tmp_path, "a")                  # curves.csv with L
    prof = src.profile_film(tmp_path, "b")
    src._csv(prof / "curves.csv", ["t", "L"], [[t, 1 + t] for t in range(9)])
    frames = src.frames_film(tmp_path, "c")                # curves.csv with sigma_xx_GPa
    return [("a", board.Film(field)), ("b", board.Film(prof)), ("c", board.Film(frames))]


def test_new_numbers_the_sources_the_same_in_every_panel(tmp_path):
    films = _three_films(tmp_path)
    b = board.new_board(films, sync="t", mixed_units=True, theme="dark")
    by_id = {p["id"]: p for p in b["panels"]}
    assert b["theme"] == "dark"
    assert by_id["b"]["profile"]["color"] == 2                       # the profile panel of source b
    curve_l = next(p["curve"] for p in b["panels"] if p["kind"] == "curve" and p["curve"]["y"] == "L")
    assert curve_l["color"] == 1 and curve_l["series"][0]["color"] == 2   # a, then b in the same panel
    curve_s = next(p["curve"] for p in b["panels"] if p["kind"] == "curve" and p["curve"]["y"] != "L")
    assert curve_s["color"] == 3                                      # c keeps its number


def test_new_with_one_source_writes_no_colour_and_no_theme_key_without_a_theme(tmp_path):
    pytest.importorskip("numpy")
    one = board.new_board([("a", board.Film(src.field_film(tmp_path, "a")))])
    assert "theme" not in one
    assert all("color" not in p.get("curve", {}) and "color" not in p.get("profile", {})
               for p in one["panels"])


def test_new_command_writes_dark_light_or_the_file_asked_for(tmp_path, capsys, monkeypatch):
    pytest.importorskip("numpy")
    run = src.field_film(tmp_path, "a")
    out = tmp_path / "sb" / "b.json"
    assert main.main(["new", str(run), "-o", str(out)]) == 0
    text = capsys.readouterr().out
    assert json.loads(out.read_text())["theme"] == "dark"
    assert "theme: dark (for a white background: --theme light)" in text
    assert main.main(["new", str(run), "-o", str(out), "--force", "--theme", "light"]) == 0
    assert json.loads(out.read_text())["theme"] == "light"
    assert "theme: light\n" in capsys.readouterr().out
    lab = write(tmp_path / "plain.json", {"series_colors": ["#112233", "#445566"]})
    assert main.main(["new", str(run), "-o", str(out), "--force", "--theme", str(lab)]) == 0
    text = capsys.readouterr().out
    assert json.loads(out.read_text())["theme"] == str(lab.resolve())      # outside the storyboard's folder: absolute
    below = write(out.parent / "plain2.json", {"series_colors": ["#112233", "#445566"]})
    assert main.main(["new", str(run), "-o", str(out), "--force", "--theme", str(below)]) == 0
    assert json.loads(out.read_text())["theme"] == "plain2.json"          # below it: relative
    bare = write(out.parent / "bare", {"series_colors": ["#112233", "#445566"]})      # no .json in the name
    monkeypatch.chdir(out.parent)
    assert main.main(["new", str(run), "-o", str(out), "--force", "--theme", "./bare"]) == 0
    assert json.loads(out.read_text())["theme"] == "./bare"               # "bare" alone would be read as a name
    assert themes.load_layers(json.loads(out.read_text())["theme"], out.parent)[0]["kind"] == "file"
    assert f"(light background; for a dark one: --theme dark,{lab})" in text
    capsys.readouterr()
    paper = lab_theme(tmp_path)                                  # sets a background of its own
    assert main.main(["new", str(run), "-o", str(out), "--force", "--theme", str(paper)]) == 0
    assert "light background" not in capsys.readouterr().out
    assert main.main(["new", str(run), "-o", str(out), "--force", "--theme", "nonesuch"]) == 1


def test_larger_text_makes_new_leave_more_room_around_a_field(tmp_path):
    pytest.importorskip("numpy")
    film = board.Film(src.field_film(tmp_path, "a"))
    small = board.image_aspect(film)
    big = board.image_aspect(film, themes.margin_factor(1.2))
    assert big[1] > small[1]                      # the colour bar side grows with the text


# ── curve colour, width and style in the drawing ────────────────────────────

def curve_panel(film, tmp_path, theme, series_keys, **own):
    """A curve panel with one curve per entry of series_keys (the first is the panel's own
    curve), drawn in the theme; returns the line colours, widths and styles in order."""
    a = src.field_film(tmp_path, "a")
    sources = {"a:r": a}
    first, rest = series_keys[0], series_keys[1:]
    curve = {"y": "L", **first, **own,
             "series": [{"source": "a:r", "y": "L", **k} for k in rest] or None}
    if curve["series"] is None:
        del curve["series"]
    comp = compose(film, [{"id": "c", "kind": "curve", "source": "a:r", "rect": [0, 0, 1, 1],
                           "curve": curve}], sources, theme=theme)
    comp.draw(1.0)
    lines = [s["line"] for s in comp.panels[0].series]
    return comp, [(matplotlib_hex(ln.get_color()), ln.get_linewidth(), ln._unscaled_dash_pattern) for ln in lines]


def test_curve_colour_by_position_follows_the_theme_a_fixed_colour_does_not(tmp_path):
    film = _film_module()
    for name in ("light", "dark"):
        comp, got = curve_panel(film, tmp_path / name, name, [{"color": 3}, {"color": "#102030"}])
        assert got[0][0] == themes.BUILTIN[name]["series_colors"][2]
        assert got[1][0] == "#102030"


def test_two_curves_may_take_the_same_position(tmp_path):
    film = _film_module()
    _, got = curve_panel(film, tmp_path, "light", [{"color": 2}, {"color": 2}])
    assert got[0][0] == got[1][0] == themes.BUILTIN["light"]["series_colors"][1]


def test_curve_width_and_style_of_a_single_curve(tmp_path):
    film = _film_module()
    comp, got = curve_panel(film, tmp_path, {"line_scale": 1.5}, [{"width": 5, "style": "dotted"}])
    assert got[0][1] == pytest.approx(5)                 # a set width is not scaled
    assert got[0][2] == (0, (1.5, 2.2))                  # the pattern of "dotted"
    _, plain = curve_panel(film, tmp_path / "p", {"line_scale": 1.5}, [{}])
    assert plain[0][1] == pytest.approx(2.6 * 1.5)       # the theme's width is


def test_curves_without_a_colour_take_free_positions(tmp_path):
    film = _film_module()
    colours = themes.BUILTIN["light"]["series_colors"]
    _, got = curve_panel(film, tmp_path, "light", [{"color": 2}, {}, {}])
    assert [g[0] for g in got] == [colours[1], colours[2], colours[3]]          # 2, -, - gives 2, 3, 4
    _, got = curve_panel(film, tmp_path / "b", "light", [{"color": 1}, {"color": 2}, {}, {}])
    assert [g[0] for g in got][:2] == colours[:2] and got[2][0] != got[3][0]
    _, got = curve_panel(film, tmp_path / "c", "light", [{}, {}, {}])
    assert [g[0] for g in got] == colours[:3]                                     # by place
    _, got = curve_panel(film, tmp_path / "d", "light", [{"color": "#102030"}, {}, {}])
    assert [g[0] for g in got][1:] == colours[1:3]                                # a fixed colour takes no position
    _, got = curve_panel(film, tmp_path / "e", "light", [{"color": 8}])
    assert got[0][0] == colours[1]                                                # past the list: starts again


# ── font, logo and the warnings of the look ─────────────────────────────────

def mpl_font_file(name):
    import matplotlib
    return str(Path(matplotlib.get_data_path()) / "fonts" / "ttf" / name)


def lab_logo(tmp_path, size=(400, 120), color=(0, 60, 120, 255), name="logo.png"):
    from PIL import Image
    path = tmp_path / name
    Image.new("RGBA", size, color).save(path)
    return str(path)


def test_font_file_with_and_without_bold(tmp_path):
    film = _film_module()
    import warnings
    from matplotlib import font_manager
    reg, bold = mpl_font_file("DejaVuSerif.ttf"), mpl_font_file("DejaVuSerif-Bold.ttf")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        both = compose(film, all_kinds(), two_runs(tmp_path / "a"), theme={"font": {"regular": reg, "bold": bold}},
                       title="Titel")
        both.draw(1.0)
        assert font_manager.findfont(both.title.get_fontproperties()) == bold
        assert font_manager.findfont(both.footer.get_fontproperties()) == reg
        only = compose(film, all_kinds(), two_runs(tmp_path / "b"), theme={"font": reg}, title="Titel")
        only.draw(1.0)
        assert font_manager.findfont(only.title.get_fontproperties()) == reg
    # matplotlib prints nothing about a font, also not for a missing bold file
    assert not [w for w in caught if "font" in str(w.message).lower() or "glyph" in str(w.message).lower()]
    assert both.char_factor != 1.0
    import matplotlib
    assert matplotlib.rcParams["font.family"] == [film.FONT_FAMILY, film.FONT]
    assert matplotlib.rcParams["mathtext.fontset"] == "custom"
    assert "DejaVu Sans Mono" in only.readout.get_fontfamily()      # the readout keeps its own font


def test_the_default_font_comes_back_after_a_theme_with_a_font(tmp_path):
    film = _film_module()
    np = pytest.importorskip("numpy")
    import matplotlib
    s = two_runs(tmp_path)
    before = compose(film, all_kinds(), s, title="Titel").draw(1.0)
    compose(film, all_kinds(), s, theme={"font": mpl_font_file("DejaVuSerif.ttf")}, title="Titel").draw(1.0)
    plain = compose(film, all_kinds(), s, title="Titel")
    assert plain.char_factor == 1.0
    assert matplotlib.rcParams["mathtext.fontset"] == matplotlib.rcParamsDefault["mathtext.fontset"]
    assert np.array_equal(before, plain.draw(1.0))          # no leftover of the font, also in the exponents


def log_tick_pixels(comp, frame):
    """The pixels of the tick labels of the curve panel's log axes, one crop per label."""
    np = pytest.importorskip("numpy")
    panel = next(p for p in comp.panels if getattr(p, "logy", False))
    h = frame.shape[0]
    crops = []
    for axis in (panel.ax.xaxis, panel.ax.yaxis):
        for t in axis.get_ticklabels():
            if t.get_text():
                box = t.get_window_extent(comp.renderer)
                crops.append(frame[h - int(np.ceil(box.y1)):h - int(box.y0), int(box.x0):int(np.ceil(box.x1))].ravel())
    assert crops
    return np.concatenate(crops)


def font_without_minus(tmp_path, drop="\u2212"):
    """DejaVu Sans without one character (a copy made for this test)."""
    pytest.importorskip("fontTools")
    from fontTools import subset
    from fontTools.ttLib import TTFont
    path = mpl_font_file("DejaVuSans.ttf")
    keep = [c for c in TTFont(path).getBestCmap() if chr(c) not in drop]
    options = subset.Options()
    options.layout_features = ["*"]
    font = TTFont(path)
    sub = subset.Subsetter(options)
    sub.populate(unicodes=keep)
    sub.subset(font)
    out = tmp_path / "NoMinus.ttf"
    font.save(out)
    return str(out)


def test_a_font_changes_the_pixels_of_the_powers_of_ten_on_a_log_axis(tmp_path):
    film = _film_module()
    np = pytest.importorskip("numpy")
    s = two_runs(tmp_path)
    plain = compose(film, all_kinds(), s, title="Titel")
    serif = compose(film, all_kinds(), s, theme={"font": mpl_font_file("DejaVuSerif.ttf")}, title="Titel")
    a, b = log_tick_pixels(plain, plain.draw(1.0)), log_tick_pixels(serif, serif.draw(1.0))
    assert a.shape != b.shape or not np.array_equal(a, b)


@pytest.mark.parametrize("drop", ["\u2212", "0123456789"])
def test_a_font_without_the_minus_or_the_digits_keeps_the_powers_of_ten_readable(tmp_path, drop):
    film = _film_module()
    np = pytest.importorskip("numpy")
    import warnings
    s = two_runs(tmp_path)
    plain = compose(film, all_kinds(), s, title="Titel")
    want = log_tick_pixels(plain, plain.draw(1.0))
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        comp = compose(film, all_kinds(), s, theme={"font": font_without_minus(tmp_path, drop)}, title="Titel")
        got = log_tick_pixels(comp, comp.draw(1.0))
    assert not [w for w in caught if "glyph" in str(w.message).lower()]       # no box for a dummy symbol
    assert comp.missing_glyphs == []
    assert np.array_equal(got, want)     # the powers are DejaVu Sans, as without a font
    assert any(t.get_fontfamily() == [film.FONT] for t in comp.panels[3].ax.get_yticklabels() if t.get_text())


def test_light_and_dark_keep_the_old_legend_handle(tmp_path):
    film = _film_module()
    runs = two_runs(tmp_path)
    for name in ("light", "dark"):
        comp = compose(film, all_kinds(), runs, theme=name, title="Titel")
        panel = next(p for p in comp.panels if getattr(p, "logy", False))
        assert panel.legend.handlelength == 2.0


@pytest.mark.parametrize("scale", [1.4, 2.0])
def test_a_legend_handle_shows_one_full_dash_period_of_the_thickest_pattern(tmp_path, scale):
    film = _film_module()
    comp = compose(film, all_kinds(), two_runs(tmp_path), theme={"line_scale": scale}, title="Titel")
    panel = next(p for p in comp.panels if getattr(p, "logy", False))
    assert panel.legend is not None and panel.dash_periods
    handle_pt = panel.legend.handlelength * comp.sizes["tick"]
    assert handle_pt >= max(panel.dash_periods) - 1e-6
    assert panel.legend.handlelength <= film.LEGEND_HANDLE_MAX


def _curve_panel(comp):
    return next(p for p in comp.panels if getattr(p, "logy", False))


def test_the_legend_place_counts_end_markers_and_guide_labels(tmp_path, monkeypatch):
    film = _film_module()
    from matplotlib.transforms import Bbox
    comp = compose(film, all_kinds(), two_runs(tmp_path), title="Titel")
    panel = _curve_panel(comp)
    names = [n for n, _ in panel.legend_obstacles()]
    assert sum(n.startswith("the end of curve") for n in names) == 2
    assert sum(n.startswith("the guide label") for n in names) == 2
    assert panel.legend_hides() == []
    # a marker or label under the preferred place moves the legend, and nothing is hidden
    corner = panel.legend.get_window_extent(comp.renderer)
    monkeypatch.setattr(panel, "legend_obstacles", lambda: [("the end of curve x", corner)])
    first = panel.legend_loc
    panel.legend.remove()
    panel._legend(comp.fig, "best")
    assert panel.legend_loc != first and panel.legend_hides() == []
    # a place that has to be kept (set by hand) and covers something is reported
    panel.legend.remove()
    panel._legend(comp.fig, first)
    assert panel.legend_hides() == ["the end of curve x"]
    warn = [w for w in film.layout_warnings(comp) if w["name"] == f"legend_covers_{panel.spec['id']}"]
    assert len(warn) == 1 and warn[0]["value"] == 1 and "the end of curve x" in warn[0]["text"]


def test_a_caption_that_covers_an_axis_label_is_warned_about(tmp_path):
    film = _film_module()
    long = "Ein Satz, der zwei Zeilen füllt. " * 5
    runs = two_runs(tmp_path)
    comp = compose(film, all_kinds(), runs, size=(1280, 720), captions=[{"from": 0.0, "to": 3.0, "text": long}])
    assert film.caption_overlaps(comp) == [(0, "cur", "Zeit in s")]
    warn = [w for w in film.layout_warnings(comp) if w["name"].startswith("caption_covers_")]
    assert [w["name"] for w in warn] == ["caption_covers_0_cur"] and "Zeit in s" in warn[0]["text"]
    assert comp.caption.get_text() == "" and not comp.caption.get_visible()        # the check leaves no trace
    free = compose(film, all_kinds(), runs, size=(1280, 720), captions=[{"from": 0.0, "to": 3.0, "text": "Kurz."}])
    assert [w for w in film.layout_warnings(free) if w["name"].startswith("caption_covers_")] == []
    none = compose(film, all_kinds(), runs, size=(1280, 720))
    assert film.caption_overlaps(none) == []


def test_the_engine_names_the_theme_key_of_a_file_it_cannot_open(tmp_path):
    film = _film_module()
    junk = tmp_path / "junk.png"
    junk.write_bytes(PNG)                      # passes the kit side, is no picture
    bad_font = tmp_path / "bad.ttf"
    bad_font.write_bytes(font_bytes())         # a table list without tables behind it
    good = mpl_font_file("DejaVuSans.ttf")
    assert film.theme_file_problem({"font": {"regular": good, "bold": None}, "logo": None}) is None
    key, text = film.theme_file_problem({"font": {"regular": good, "bold": str(bad_font)}, "logo": None})
    assert key == "font.bold" and "bad.ttf" in text and "\n" not in text
    key, text = film.theme_file_problem({"font": None, "logo": {"file": str(junk)}})
    assert key == "logo.file" and "junk.png" in text and "\n" not in text


def edge_of(comp, artist):
    return artist.get_window_extent(comp.renderer)


@pytest.mark.parametrize("place", ["top right", "bottom right"])
def test_a_logo_meets_neither_title_readout_footer_nor_caption(tmp_path, place):
    film = _film_module()
    from matplotlib.transforms import Bbox
    long = "Ein sehr langer Satz, der die ganze Breite des Bildes füllen will und deshalb gekürzt wird " * 3
    comp = compose(film, all_kinds(), two_runs(tmp_path), size=(1280, 720),
                   theme={"logo": {"file": lab_logo(tmp_path), "place": place, "plate": "#ffffff"}},
                   title=long, footer=long, captions=[{"from": 0.0, "to": 3.0, "text": long}])
    comp.draw(1.0)
    x, y, w, h = comp.logo_box
    logo = Bbox.from_bounds(x - 0.06 * comp.dpi, y - 0.06 * comp.dpi, w + 0.12 * comp.dpi, h + 0.12 * comp.dpi)
    assert w <= 0.2 * 1280 + 1 and h > 0
    for art in (comp.title, comp.readout, comp.footer, comp.caption):
        box = art.get_bbox_patch().get_window_extent(comp.renderer) if art is comp.caption \
            else art.get_window_extent(comp.renderer)
        assert not Bbox.intersection(logo, box) or Bbox.intersection(logo, box).width <= 0, art.get_text()[:20]


def test_a_logo_is_drawn_behind_the_panels_and_a_plate_is_drawn_behind_the_logo(tmp_path):
    film = _film_module()
    np = pytest.importorskip("numpy")
    s = two_runs(tmp_path)
    logo = lab_logo(tmp_path, color=(255, 0, 0, 255))
    comp = compose(film, all_kinds(), s, size=(1280, 720),
                   theme={"logo": {"file": logo, "place": "top right", "plate": "#00ff00"}}, title="T")
    frame = comp.draw(1.0)
    x, y, w, h = comp.logo_box
    top = comp.size[1] - (y + h)
    inside = frame[top + h // 2, x + w // 2]
    assert tuple(inside) == (255, 0, 0)
    assert tuple(frame[top + h // 2, x - int(0.03 * comp.dpi)]) == (0, 255, 0)     # the plate


def test_a_fully_transparent_logo_draws_and_warns(tmp_path):
    film = _film_module()
    logo = lab_logo(tmp_path, color=(0, 0, 0, 0))
    comp = compose(film, all_kinds(), two_runs(tmp_path), theme={"logo": {"file": logo}}, title="T")
    comp.draw(1.0)
    got = {w["name"]: w for w in film.layout_warnings(comp)}
    assert got["logo_contrast"]["value"] == 0
    assert "no visible pixels" in got["logo_contrast"]["text"]


def test_a_dark_logo_on_dark_warns_unless_it_has_a_plate(tmp_path):
    film = _film_module()
    logo = lab_logo(tmp_path)                              # #003c78: 1.6 on the dark background, 11.0 on white
    s = two_runs(tmp_path)
    names = lambda comp: [w["name"] for w in film.layout_warnings(comp)]      # noqa: E731
    assert "logo_contrast" in names(compose(film, all_kinds(), s, theme=["dark", {"logo": {"file": logo}}]))
    assert "logo_contrast" not in names(compose(film, all_kinds(), s, theme=["light", {"logo": {"file": logo}}]))
    plated = compose(film, all_kinds(), s, theme=["dark", {"logo": {"file": logo, "plate": "#ffffff"}}])
    assert "logo_contrast" not in names(plated)
    text = [w for w in film.layout_warnings(compose(film, all_kinds(), s, theme=["dark", {"logo": {"file": logo}}]))
            if w["name"] == "logo_contrast"][0]["text"]
    assert "plate" in text


def test_a_curve_colour_weak_on_the_plot_warns_with_panel_and_series(tmp_path):
    film = _film_module()
    comp, _ = curve_panel(film, tmp_path / "d", "dark", [{"color": "#1f3a5f"}, {}])
    got = [w for w in film.layout_warnings(comp) if w["name"].startswith("theme_series_contrast")]
    assert [w["name"] for w in got] == ["theme_series_contrast_c_0"]
    assert "panel c" in got[0]["text"] and "series 0" in got[0]["text"] and "position such as 1" in got[0]["text"]
    comp, _ = curve_panel(film, tmp_path / "l", "light", [{"color": "#1f3a5f"}, {}])
    assert not [w for w in film.layout_warnings(comp) if w["name"].startswith("theme_")]


def test_a_reference_line_weak_on_the_plot_warns_for_the_profile_panel(tmp_path):
    film = _film_module()
    weak = {"colors": {"plot": "#0a1a3a", "reference": "#050a14"}}                  # contrast 1.2
    comp = compose(film, all_kinds(), two_runs(tmp_path), theme=["light", weak])
    got = [w for w in film.layout_warnings(comp) if w["name"].startswith("theme_reference_contrast")]
    assert [w["name"] for w in got] == ["theme_reference_contrast_pro"]
    assert got[0]["value"] < 3 and "panel pro" in got[0]["text"] and "reference" in got[0]["text"]
    without = [{**p, "profile": {"reference": False}} if p["kind"] == "profile" else p for p in all_kinds()]
    comp = compose(film, without, two_runs(tmp_path / "x"), theme=["light", weak])
    assert not [w for w in film.layout_warnings(comp) if w["name"].startswith("theme_reference")]


def test_null_in_a_profile_look_means_not_set(tmp_path):
    film = _film_module()
    s = two_runs(tmp_path)
    null = [{**p, "profile": {"color": None, "width": None}} if p["kind"] == "profile" else p for p in all_kinds()]
    comp, plain = compose(film, null, s), compose(film, all_kinds(), s)
    assert [w["name"] for w in film.layout_warnings(comp)] == [w["name"] for w in film.layout_warnings(plain)]
    assert (comp.draw(1.0) == plain.draw(1.0)).all()


def test_the_old_fourth_colour_warns_and_no_built_in_theme_does(tmp_path):
    film = _film_module()
    old = {"series_colors": themes.OLD_SERIES_COLORS}
    comp, _ = curve_panel(film, tmp_path / "o", old, [{}] * 4)
    got = [w["name"] for w in film.layout_warnings(comp)]
    assert "theme_series_contrast_c_3" in got
    for name in ("light", "dark", "contrast"):
        comp = compose(film, all_kinds(), two_runs(tmp_path / name), theme=name, title="T",
                       captions=[{"from": 0.0, "to": 3.0, "text": "c"}])
        got = [w["name"] for w in film.layout_warnings(comp)]
        assert not [n for n in got if n.startswith(("theme_", "logo_", "frames_white", "frames_dark"))], (name, got)


def test_a_text_colour_below_4_5_warns_by_name(tmp_path):
    film = _film_module()
    comp = compose(film, all_kinds(), two_runs(tmp_path), theme={"colors": {"muted": "#aaaaaa"}})
    got = [w for w in film.layout_warnings(comp) if w["name"].startswith("theme_contrast")]
    assert [w["name"] for w in got] == ["theme_contrast_muted"]
    assert "#aaaaaa" in got[0]["text"]


def test_white_pictures_in_a_dark_film_warn_with_the_light_hint(tmp_path):
    film = _film_module()
    from PIL import Image
    s = two_runs(tmp_path)
    for png in (s["f:r"]).glob("frame_*.png"):
        Image.new("RGB", (40, 30), (255, 255, 255)).save(png)
    names = lambda theme: [w for w in film.layout_warnings(compose(film, all_kinds(), s, theme=theme))   # noqa: E731
                           if w["name"].startswith("frames_white")]
    got = names("dark")
    assert [w["name"] for w in got] == ["frames_white_frm"]
    assert "--theme light" in got[0]["text"]
    assert not names("light")
    mixed = Image.new("RGB", (40, 30), (255, 255, 255))
    for x in range(40):
        for y in range(30):
            if x % 2 == 0 and y % 3 == 0:
                mixed.putpixel((x, y), (20, 30, 40))
    for png in (s["f:r"]).glob("frame_*.png"):
        mixed.save(png)
    assert not names("dark")                              # a mixed edge gives no warning


def test_dark_pictures_in_a_light_film_warn_with_both_hints(tmp_path):
    film = _film_module()
    from PIL import Image
    s = two_runs(tmp_path)
    for png in (s["f:r"]).glob("frame_*.png"):
        Image.new("RGB", (40, 30), (20, 23, 28)).save(png)
    names = lambda theme: [w for w in film.layout_warnings(compose(film, all_kinds(), s, theme=theme))   # noqa: E731
                           if w["name"].startswith("frames_dark")]
    got = names("light")
    assert [w["name"] for w in got] == ["frames_dark_frm"]
    assert "--theme dark" in got[0]["text"] and "--background white" in got[0]["text"]
    assert not names("dark")
    assert [w["name"] for w in names("contrast")] == ["frames_dark_frm"]    # contrast is a white film too
    # the key in meta.json decides before the pixels do
    meta = s["f:r"] / "meta.json"
    data = json.loads(meta.read_text(encoding="utf-8"))
    data["background"] = "#ffffff"
    meta.write_text(json.dumps(data), encoding="utf-8")
    assert not names("light")
    data["background"] = "#14171c"
    meta.write_text(json.dumps(data), encoding="utf-8")
    for png in (s["f:r"]).glob("frame_*.png"):             # pixels that are not dark, key says dark
        Image.new("RGB", (40, 30), (255, 255, 255)).save(png)
    assert [w["name"] for w in names("light")] == ["frames_dark_frm"]
    data["background"] = "dark"                              # not a colour: the pixels decide
    meta.write_text(json.dumps(data), encoding="utf-8")
    assert not names("light")
    # a mixed edge without the key gives no warning, nor does a medium blue
    for png in (s["f:r"]).glob("frame_*.png"):
        Image.new("RGB", (40, 30), (0, 100, 200)).save(png)
    assert not names("light")


def test_several_themes_name_the_theme_in_the_warning(tmp_path):
    film = _film_module()
    b = board.validate(src.board_for(all_kinds(), size=[640, 360]))
    t = themes.resolve(themes.load_layers({"colors": {"muted": "#aaaaaa"}}, "."))
    comp = film.Composer(b, (640, 360), film.load_sources(two_runs(tmp_path)), (0.0, 3.0), theme=t,
                         theme_name="pale")
    got = [w for w in film.layout_warnings(comp) if w["name"] == "theme_contrast_muted"]
    assert got[0]["text"].startswith("theme pale: ")


def test_several_themes_name_the_theme_in_every_layout_warning(tmp_path):
    film = _film_module()
    long = "Vergröberung: Cahn-Hilliard (Masse erhalten) gegen Allen-Cahn (nicht erhalten)" * 2
    b = board.validate(src.board_for(all_kinds(), size=[640, 360], title=long))
    sources = film.load_sources(two_runs(tmp_path))
    named = film.Composer(b, (640, 360), sources, (0.0, 3.0), theme_name="pale")
    got = film.layout_warnings(named)
    assert "title_cut" in [w["name"] for w in got]             # a warning whose name has no theme_ prefix
    assert got and all(w["text"].startswith("theme pale: ") for w in got)
    plain = film.Composer(b, (640, 360), sources, (0.0, 3.0))
    assert not any(w["text"].startswith("theme ") for w in film.layout_warnings(plain))


def test_a_matplotlibrc_does_not_change_a_film(tmp_path):
    film = _film_module()
    import matplotlib
    import numpy as np

    runs_ = two_runs(tmp_path)

    def frame(theme):
        comp = compose(film, all_kinds(), runs_, theme=theme)
        out = comp.draw(1.5).copy()
        comp.close()
        return out

    before = {t: frame(t) for t in ("dark", "light")}
    backend = matplotlib.get_backend()
    # what a user's matplotlibrc sets on import
    matplotlib.rcParams.update({"xtick.labelcolor": "black", "ytick.labelcolor": "black",
                                "axes.spines.top": False, "xtick.direction": "in", "axes.grid": True})
    try:
        for t, want in before.items():
            assert np.array_equal(frame(t), want)
        assert matplotlib.get_backend() == backend and backend.lower() == "agg"
    finally:
        matplotlib.rcdefaults()


# ── 16 to 18. the theme in a run folder ─────────────────────────────────────

ENGINE_OK = bool(main.engine_python()) and Path(main.engine_python()).is_file()
needs_engine = pytest.mark.skipif(not ENGINE_OK, reason="engine python film-python not found")


@pytest.fixture
def runs(tmp_path, monkeypatch):
    monkeypatch.setenv("SIMFILM_RUNS", str(tmp_path / "runs"))
    monkeypatch.setenv("SIMFILM_MIN_FREE_GB", "0")
    return tmp_path / "runs"


def three_panel_board(tmp_path, **top):
    pytest.importorskip("numpy")
    pytest.importorskip("PIL")
    p = src.profile_film(tmp_path, k=5)
    f = src.field_film(tmp_path, times=(0.0, 4.0, 8.0))
    r = src.frames_film(tmp_path, k=5, unit_t="s")
    b = src.board_for([
        {"id": "p", "kind": "profile", "source": str(p), "rect": [0.0, 0.1, 0.33, 0.5]},
        {"id": "f", "kind": "field", "source": str(f), "rect": [0.33, 0.1, 0.33, 0.5]},
        {"id": "r", "kind": "frames", "source": str(r), "rect": [0.66, 0.1, 0.34, 0.5]},
        {"id": "c", "kind": "curve", "source": str(r), "rect": [0.0, 0.6, 1.0, 0.3],
         "curve": {"y": "sigma_xx_GPa"}}], **top)
    b["sync"].update({"from": 0.0, "to": 8.0})
    path = tmp_path / "board.json"
    path.write_text(json.dumps(b), encoding="utf-8")
    return path


def last_run(runs):
    return sorted(runs.iterdir())[-1]


def sha(path):
    return themes.sha256_file(path)


@needs_engine
def test_params_theme_is_a_list_with_one_theme_and_with_three(tmp_path, runs):
    path = three_panel_board(tmp_path)
    assert main.main(["preview", str(path), "-o", str(tmp_path / "s.png"), "--n", "1",
                      "--tile-width", "160"]) == 0
    run = last_run(runs)
    (one,) = json.loads((run / "job.json").read_text())["params"]["theme"]
    assert one["name"] == "light" and one["file"] == "inputs/theme.json"
    assert one["sha256"] == sha(run / "inputs" / "theme.json")
    assert not any((run / "tmp").iterdir())
    assert main.main(["preview", str(path), "-o", str(tmp_path / "s3.png"), "--tile-width", "160",
                      "--theme", "dark", "--theme", "light,contrast", "--theme", "contrast"]) == 0
    run = last_run(runs)
    entries = json.loads((run / "job.json").read_text())["params"]["theme"]
    assert [e["name"] for e in entries] == ["dark", "light,contrast", "contrast"]
    assert [e["file"] for e in entries] == [f"inputs/theme_{k}.json" for k in (1, 2, 3)]
    assert all(e["sha256"] == sha(run / e["file"]) for e in entries)
    assert [layer["name"] for layer in entries[1]["layers"]] == ["light", "contrast"]


@needs_engine
def test_a_changed_theme_file_is_refused_on_resume(tmp_path, runs):
    path = three_panel_board(tmp_path)
    b, sources, rng = main.load_storyboard(path)
    for rec in sources.values():
        rec.pop("film")
    params = {"_storyboard_src": str(path), "n": 1, "tile_width": 160, "tau": rng, "copy_to": None,
              "sources": main._source_params(sources), "_sources": sources,
              "_themes": main.resolve_themes(b, path, ["dark"])}
    run = main.simrun.prepare(main.KIT, "preview", params)
    staged = run / "inputs" / "theme.json"
    staged.write_text(staged.read_text().replace("#14171c", "#14171d"), encoding="utf-8")
    assert main.simrun.execute(run) != 0
    out = (run / "run.out").read_text()
    assert "the theme changed since this render was prepared (inputs/theme.json); put the original file back and resume, or start a new render" in out


@needs_engine
@pytest.mark.parametrize("what", ["logo", "font"])
def test_a_changed_staged_logo_or_font_is_refused_on_resume(tmp_path, runs, what):
    from PIL import Image
    path = three_panel_board(tmp_path)
    Image.new("RGBA", (40, 20), (230, 230, 230, 255)).save(tmp_path / "mark.png")
    shutil.copy(mpl_font_file("DejaVuSerif.ttf"), tmp_path / "serif.ttf")
    write(tmp_path / "lab.json", {"font": "serif.ttf", "logo": {"file": "mark.png", "place": "top right"}})
    b, sources, rng = main.load_storyboard(path)
    for rec in sources.values():
        rec.pop("film")
    params = {"_storyboard_src": str(path), "n": 1, "tile_width": 160, "tau": rng, "copy_to": None,
              "sources": main._source_params(sources), "_sources": sources,
              "_themes": main.resolve_themes(b, path, [str(tmp_path / "lab.json")])}
    run = main.simrun.prepare(main.KIT, "preview", params)
    staged = run / "inputs" / ("theme_logo.png" if what == "logo" else "theme_font.ttf")
    assert staged.is_file()
    keep = staged.read_bytes()
    if what == "logo":
        Image.new("RGBA", (40, 20), (20, 20, 20, 255)).save(staged)
    else:
        shutil.copy(mpl_font_file("DejaVuSerif-Bold.ttf"), staged)
    assert main.simrun.execute(run) != 0
    out = (run / "run.out").read_text()
    assert (f"the logo or font changed since this render was prepared (inputs/{staged.name}); "
            "put the original file back and resume, or start a new render") in out
    staged.write_bytes(keep)                                      # the original back: the resume goes through
    assert main.simrun.execute(run) == 0


def test_a_failing_stage_input_leaves_no_temporary_file(tmp_path, monkeypatch):
    run = tmp_path / "run"
    (run / "tmp").mkdir(parents=True)
    entry = {"name": "dark", "layers": [], "theme": themes.resolve(themes.load_layers("dark", "."))}

    def refuse(run_dir, src_path, role, *a, **kw):
        raise main.simrun.SimrunError("no room")
    monkeypatch.setattr(main.simrun, "stage_input", refuse)
    with pytest.raises(main.simrun.SimrunError, match="no room"):
        main.stage_themes(run, [entry])
    assert list((run / "tmp").iterdir()) == []


@needs_engine
def test_preview_with_three_themes_gives_three_tiles_two_thirds_into_the_film(tmp_path, runs, capsys):
    path = three_panel_board(tmp_path)               # 2 s at 10 fps: 20 frames
    out = tmp_path / "sheet.png"
    assert main.main(["preview", str(path), "-o", str(out), "--tile-width", "160",
                      "--theme", "light", "--theme", "dark", "--theme", "contrast"]) == 0
    assert board.png_size(out) == (2 * 160 + 3 * 8, 2 * (90 + 30) + 3 * 8)       # 3 tiles: 2 x 2 places
    run = last_run(runs)
    moments = json.loads((run / "preview.json").read_text())["moments"]
    assert [(m["theme"], m["frame"]) for m in moments] == [("light", 13), ("dark", 13), ("contrast", 13)]
    result = json.loads((run / "result.json").read_text())
    assert result["sheet"]["themes"] == ["light", "dark", "contrast"]
    assert "themes: light, dark, contrast" in capsys.readouterr().out


@needs_engine
def test_preview_at_gives_the_bare_frame_at_the_size_of_the_storyboard(tmp_path, runs):
    path = three_panel_board(tmp_path)
    out = tmp_path / "frame.png"
    assert main.main(["preview", str(path), "-o", str(out), "--at", "4", "--theme", "dark"]) == 0
    assert board.png_size(out) == (320, 180)
    moments = json.loads((last_run(runs) / "preview.json").read_text())["moments"]
    assert len(moments) == 1 and moments[0]["tau"] == 4.0 and moments[0]["seconds"] == pytest.approx(1.0)
    assert main.main(["preview", str(path), "-o", str(out), "--at", "4", "--tile-width", "240"]) == 0
    assert board.png_size(out) == (240, 136)           # the height is rounded to an even number


@needs_engine
def test_preview_at_out_of_range_or_with_n_is_refused(tmp_path, runs, capsys):
    path = three_panel_board(tmp_path)
    out = tmp_path / "frame.png"
    assert main.main(["preview", str(path), "-o", str(out), "--at", "99"]) == 1
    assert "--at 99 is outside the range of the film, 0 to 8" in capsys.readouterr().err
    assert main.main(["preview", str(path), "-o", str(out), "--at", "1", "--n", "3"]) == 1
    assert "--at and --n cannot be used together" in capsys.readouterr().err
    assert not runs.exists() or not any(runs.iterdir())


@needs_engine
def test_an_old_run_without_a_theme_still_resumes_and_is_collected(tmp_path, runs):
    path = three_panel_board(tmp_path)
    b, sources, rng = main.load_storyboard(path)
    for rec in sources.values():
        rec.pop("film")
    params = {"_storyboard_src": str(path), "n": 2, "tile_width": 160, "tau": rng, "copy_to": None,
              "sources": main._source_params(sources), "_sources": sources}
    run = main.simrun.prepare(main.KIT, "preview", params)
    job = json.loads((run / "job.json").read_text())
    job["params"].pop("theme")                                    # how a run of version 0.1.0 looks
    job["inputs"] = [i for i in job["inputs"] if i["role"] != "theme"]
    (run / "job.json").write_text(json.dumps(job), encoding="utf-8")
    (run / "inputs" / "theme.json").unlink()
    assert main.simrun.execute(run) == 0
    result = main.simrun.collect(main.KIT, run)
    assert result["checks_summary"] in ("pass", "warn") and result["sheet"]["themes"] == ["light"]


# ── skill text and doctor ───────────────────────────────────────────────────

def test_skill_description_names_the_look_and_stays_within_the_limit():
    line = [ln for ln in main.SKILL_MD_CONTENT.splitlines() if ln.startswith("description: ")][0]
    text = line[len("description: "):]
    assert len(text) <= 1536 and ": " not in text
    for phrase in ("dark mode", "high contrast", "colour-blind", "logo", "dunkles Design", "Farben ändern",
                   "Schriftart", "MP4/GIF/WebM"):
        assert phrase in text, phrase
    assert '"theme": "dark"' in main.SKILL_MD_CONTENT and "## Look (themes)" in main.SKILL_MD_CONTENT


def test_skill_description_names_the_shapes_and_the_gif_and_is_valid_yaml():
    front = main.SKILL_MD_CONTENT.split("---")[1]
    line = [ln for ln in front.splitlines() if ln.startswith("description: ")][0]
    text = line[len("description: "):]
    for phrase in ("(draft 480p or final 1080p; wide, square, portrait)", '"animated GIF"', '"Instagram"',
                   '"Reel"', '"als GIF"', '"Hochformat"', '"quadratisch"', "kept in step by time or strain"):
        assert phrase in text, phrase
    assert "simfilm-kit —" not in text and "without playing it" not in text and " #" not in text
    yaml = pytest.importorskip("yaml")
    assert yaml.safe_load(front)["description"] == text


def test_doctor_names_the_theme_folder_and_counts_own_themes(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SIMFILM_THEMES", str(tmp_path))
    monkeypatch.setenv("SIMFILM_RUNS", str(tmp_path / "runs"))
    write(tmp_path / "mine.json", {"series_colors": ["#112233"]})
    write(tmp_path / "bad.json", {"series_colours": []})
    main.main(["doctor", "--json"])
    got = json.loads(capsys.readouterr().out)["themes"]
    assert got == {"folder": str(tmp_path), "own": 2, "broken": ["bad"]}
    main.main(["doctor"])
    assert f"themes:   {tmp_path}, 2 own themes, broken: bad" in capsys.readouterr().out


def test_demo_atom_pictures_have_the_dark_theme_background(tmp_path):
    pytest.importorskip("PIL")
    spec = importlib.util.spec_from_file_location("simfilm_demo_bg", src.KIT_DIR / "demo.py")
    demo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(demo)
    demo.tensile_frames(tmp_path / "t", frames=2)
    from PIL import Image
    pngs = sorted((tmp_path / "t").rglob("*.png"))
    assert pngs and Image.open(pngs[0]).convert("RGB").getpixel((0, 0)) == (0x14, 0x17, 0x1c)


def test_an_end_marker_cut_off_by_xlim_is_no_legend_obstacle(tmp_path):
    film = _film_module()
    comp, _ = curve_panel(film, tmp_path / "a", "light", [{"label": "x"}], legend_loc="outside")
    ends = [n for n, _ in comp.panels[0].legend_obstacles()]
    assert ends == ["the end of curve x"]
    x = comp.panels[0].series[0]["x"]
    comp, _ = curve_panel(film, tmp_path / "b", "light", [{"label": "x"}], legend_loc="outside",
                          xlim=[float(x[0]), float(x[0] + 0.98 * (x[-1] - x[0]))])
    assert comp.panels[0].legend_obstacles() == []
    assert not [w for w in film.layout_warnings(comp) if w["name"].startswith("legend_covers")]


def test_a_contrast_just_below_its_limit_stays_below_it_in_the_report():
    assert 4.495 < themes.contrast("#006ffb", "#ffffff") < 4.5
    theme = themes.resolve(themes.load_layers({"colors": {"text": "#006ffb"}}, "."))
    got = [w for w in themes.contrast_warnings(theme) if w["name"] == "theme_contrast_text"]
    assert got[0]["value"] == 4.49 and got[0]["value"] < got[0]["warn_lo"] and "4.49" in got[0]["text"]
