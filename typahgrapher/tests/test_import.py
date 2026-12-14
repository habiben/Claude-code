import io
import zipfile

import pytest

from typah.naming import map_name
from typah.outlines import bounds, d_to_path
from typah.svg_import import import_files, parse_transform

SQUARE_WITH_HOLE = "M0 0H100V100H0Z M25 25H75V75H25Z"


def svg(body, vb="0 0 200 200", extra=""):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}" {extra}>{body}</svg>'.encode()


def one(body, **kw):
    r = import_files([("A.svg", svg(body, **kw))])
    s = r["shapes"][0]
    return s, s.path


def test_evenodd_compound_path_keeps_counter():
    _, p = one(f'<path fill-rule="evenodd" d="{SQUARE_WITH_HOLE}"/>')
    assert abs(abs(p.area) - (100 * 100 - 50 * 50)) < 1


def test_nonzero_with_reversed_inner_keeps_counter():
    _, p = one('<path d="M0 0H100V100H0Z M25 25V75H75V25Z"/>')
    assert abs(abs(p.area) - 7500) < 1


def test_nonzero_same_direction_fills_counter_and_warns():
    s, p = one(f'<path d="{SQUARE_WITH_HOLE}"/>')
    assert abs(abs(p.area) - 10000) < 1
    assert any(w.code == "filled-counter" for w in s.warnings)


def test_curves_are_preserved_not_flattened():
    s, p = one('<circle cx="50" cy="50" r="40"/>')
    verbs = {v for v, _ in p.segments}
    assert "curveTo" in verbs or "qCurveTo" in verbs
    assert abs(abs(p.area) - 3.14159 * 1600) / (3.14159 * 1600) < 0.01


def test_nested_transforms_are_flattened():
    _, p = one('<g transform="translate(50 10)"><g transform="scale(2)"><rect width="10" height="20"/></g></g>')
    xmin, ymin, xmax, ymax = bounds(p)
    # y is flipped (y-up): svg y 10..50 -> -10..-50
    assert (round(xmin), round(xmax)) == (50, 70)
    assert (round(ymin), round(ymax)) == (-50, -10)


def test_rotate_about_center_and_matrix():
    m = parse_transform("rotate(90 10 10)")
    assert [round(v, 6) for v in m] == [0, 1, -1, 0, 20, 0]
    _, p = one('<rect width="10" height="20" transform="matrix(1 0 0 1 5 5)"/>')
    assert [round(v) for v in bounds(p)] == [5, -25, 15, -5]


def test_stroke_converted_to_outline():
    s, p = one('<line x1="0" y1="0" x2="100" y2="0" stroke="#000" stroke-width="10"/>')
    assert abs(abs(p.area) - 1000) < 2
    assert any(w.code == "stroke-outlined" for w in s.warnings)


def test_css_class_fill_none_ignored_and_white_knockout():
    body = ('<style>.a{fill:none}.w{fill:#fff}</style>'
            '<rect width="100" height="100"/><rect class="a" x="150" width="10" height="10"/>'
            '<rect class="w" x="25" y="25" width="50" height="50"/>')
    s, p = one(body)
    assert abs(abs(p.area) - 7500) < 1
    assert any(w.code == "white-knockout" for w in s.warnings)


def test_text_is_flagged_not_silently_dropped():
    s, p = one('<text x="0" y="10">A</text>')
    codes = {w.code for w in s.warnings}
    assert "unsupported-text" in codes and "empty" in codes


def test_units_are_physical_and_consistent():
    a = svg('<rect width="100" height="100"/>', vb="0 0 100 100", extra='width="100pt" height="100pt"')
    r = import_files([("A.svg", a)])
    b = bounds(r["shapes"][0].path)
    assert round(b[2] - b[0], 1) == round(100 * 4 / 3, 1)


def test_clip_path_intersection():
    body = ('<defs><clipPath id="c"><rect width="50" height="100"/></clipPath></defs>'
            '<g clip-path="url(#c)"><rect width="100" height="100"/></g>')
    _, p = one(body)
    assert abs(abs(p.area) - 5000) < 1


def test_zip_and_artboard_frames():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("glyphs/A.svg", svg('<rect width="10" height="10"/>'))
        z.writestr("glyphs/a.svg", svg('<rect width="10" height="5"/>'))
        z.writestr("__MACOSX/._A.svg", b"junk")
    r = import_files([("set.zip", buf.getvalue())])
    assert r["mode"] == "artboards"
    assert sorted(s.name for s in r["shapes"]) == ["A", "a"]


def test_grouped_single_svg_with_illustrator_escapes():
    body = ('<g id="Layer_1"><g id="A"><rect width="10" height="10"/></g>'
            '<g id="_x31_"><rect x="20" width="10" height="10"/></g>'
            '<g data-name="Å" id="_x5F_1"><rect x="40" width="10" height="10"/></g></g>')
    r = import_files([("sheet.svg", svg(body))])
    assert r["mode"] == "sheet"
    assert [s.name for s in r["shapes"]] == ["A", "1", "Å"]


@pytest.mark.parametrize("name,cp", [("A", 65), ("a", 97), ("uni00C5", 0xC5), ("Aring", 0xC5),
                                     ("aring", 0xE5), ("A_", 65), ("period", 46), ("Å", 0xC5),
                                     ("U+00F6", 0xF6), ("glyph-Ö", 0xD6), ("odieresis", 0xF6)])
def test_name_mapping(name, cp):
    assert map_name(name)["codepoint"] == cp


@pytest.mark.parametrize("name", ["Frame 12", "Frame 7", "Group 3", "Vector", "Rectangle 2 copy", "Artboard 1", "Layer_1"])
def test_generic_layer_names_are_unmapped(name):
    assert map_name(name)["codepoint"] is None


def test_d_roundtrip():
    from typah.outlines import path_to_d
    _, p = one('<circle cx="50" cy="50" r="40"/>')
    q = d_to_path(path_to_d(p))
    assert abs(abs(q.area) - abs(p.area)) < 1
