import copy
import io
import json

import pytest
from fontTools.ttLib import TTFont

from typah import compiler, package
from typah import project as P
from typah.demo import demo_files, demo_sheet
from typah.svg_import import import_files
from typah.validate import _shape


@pytest.fixture(scope="module")
def demo():
    proj = P.default_project("Test Grotesk")
    proj["glyphs"] = P.glyphs_from_import(import_files(demo_files()))
    auto, model, summary = P.process(proj, "all")
    ids = {chr(g["codepoint"]): g["id"] for g in proj["glyphs"]}
    return proj, model, summary, ids


def kern(summary, ids, a, b):
    return summary["pairs"].get(f"{ids[a]} {ids[b]}", 0)


def test_relative_scale_is_preserved(demo):
    proj, model, summary, ids = demo
    g = summary["glyphs"]
    h = lambda c: g[ids[c]]["bbox"][3] - g[ids[c]]["bbox"][1]  # noqa: E731
    # demo source: cap 700, x-height 500, overshoot 12 → preserved exactly
    assert h("H") == 700
    assert h("x") == 500
    assert h("O") == 724          # overshoot kept, not normalised to cap height
    assert g[ids["O"]]["bbox"][1] == -12
    assert g[ids["p"]]["bbox"][1] == -205  # descender kept


def test_metrics_inferred(demo):
    m = demo[2]["metrics"]
    assert (m["capHeight"], m["xHeight"], m["ascender"], m["descender"]) == (700, 500, 735, -205)
    assert m["winAscent"] >= m["yMax"] and m["winDescent"] >= -m["yMin"]


def test_spacing_is_geometry_based(demo):
    _, _, s, ids = demo
    g = s["glyphs"]
    # straight sides get more space than round, round more than diagonal
    assert g[ids["H"]]["lsb"] > g[ids["O"]]["lsb"] > g[ids["A"]]["lsb"]
    assert g[ids["n"]]["lsb"] > g[ids["o"]]["lsb"]
    # symmetric shapes get symmetric sidebearings
    assert g[ids["O"]]["lsb"] == g[ids["O"]]["rsb"]
    assert g[ids["H"]]["lsb"] == g[ids["H"]]["rsb"]
    # accents linked to base
    assert (g[ids["Å"]]["lsb"], g[ids["Å"]]["rsb"]) == (g[ids["A"]]["lsb"], g[ids["A"]]["rsb"])
    assert s["space"] > 0


def test_kerning_difficult_pairs(demo):
    _, _, s, ids = demo
    for pair in ["AV", "VA", "AW", "WA", "To", "Ta", "Te", "Ty", "Yo", "LT", "T.", "P.", "F,"]:
        assert kern(s, ids, *pair) < -20, pair
    for pair in ["HH", "nn", "no", "HO", "ll", "Hn"]:
        assert kern(s, ids, *pair) == 0, pair


def test_kerning_classes_group_accents(demo):
    _, _, s, ids = demo
    left = s["leftOf"]
    right = s["rightOf"]
    assert left[ids["Å"]] == left[ids["A"]]
    assert right[ids["Ä"]] == right[ids["A"]]
    assert right[ids["ö"]] == right[ids["o"]]


def test_manual_overrides_survive_regeneration(demo):
    proj = copy.deepcopy(demo[0])
    ids = demo[3]
    key = f"{ids['A']} {ids['V']}"
    proj["overrides"]["pairs"][key] = {"value": -42}
    proj["overrides"]["pairs"][f"{ids['T']} {ids['o']}"] = {"exclude": True}
    proj["overrides"]["glyphs"][ids["H"]] = {"lsb": 77}
    proj["settings"]["spacing"]["amount"] = 40
    proj["settings"]["kerning"]["strength"] = 60
    auto, model, s = P.process(proj, "all")
    assert s["pairs"][key] == -42 and s["pairSource"][key] == "manual"
    assert s["pairs"][f"{ids['T']} {ids['o']}"] == 0
    assert s["glyphs"][ids["H"]]["lsb"] == 77 and s["glyphs"][ids["H"]]["src"]["lsb"] == "manual"
    # auto value changed with settings but manual edit did not
    assert auto["pairs"][key] != demo[2]["pairs"][key]


def test_scoped_regeneration_keeps_other_pairs(demo):
    proj = copy.deepcopy(demo[0])
    ids = demo[3]
    before = dict(proj["auto"]["pairs"])
    proj["settings"]["kerning"]["strength"] = 50
    auto = P.generate_auto(proj, scope=[ids["T"]], previous=proj["auto"])
    k_to = f"{ids['T']} {ids['o']}"
    k_av = f"{ids['A']} {ids['V']}"
    assert auto["pairs"][k_av] == before[k_av]       # untouched
    assert auto["pairs"][k_to] != before[k_to]       # regenerated


def test_replace_one_glyph(demo):
    proj = copy.deepcopy(demo[0])
    ids = demo[3]
    proj["overrides"]["pairs"][f"{ids['A']} {ids['V']}"] = {"value": -10}
    o = next(g for g in proj["glyphs"] if g["id"] == ids["o"])
    narrow = import_files([("o.svg", b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 1000">'
                                     b'<ellipse cx="200" cy="530" rx="200" ry="262" fill-rule="evenodd"/></svg>')])
    o["d"] = narrow["shapes"][0].as_dict()["d"]
    auto, model, s = P.process(proj, "scope", [ids["o"]])
    assert s["pairs"][f"{ids['A']} {ids['V']}"] == -10
    assert s["glyphs"][ids["o"]]["width"] != demo[2]["glyphs"][ids["o"]]["width"]
    assert s["glyphs"][ids["H"]] == demo[2]["glyphs"][ids["H"]]


def test_project_save_reopen_roundtrip(demo):
    proj = copy.deepcopy(demo[0])
    proj["overrides"]["glyphs"][demo[3]["n"]] = {"rsb": 50}
    text = json.dumps(proj)
    reopened = json.loads(text)
    _, model1, s1 = P.process(proj, "none")
    _, model2, s2 = P.process(reopened, "none")
    assert s1["glyphs"] == s2["glyphs"] and s1["pairs"] == s2["pairs"]
    assert compiler.build(model1, "ttf")[:4] == compiler.build(model2, "ttf")[:4]


def test_compile_and_reopen_all_formats(demo):
    _, model, s, ids = demo
    for fmt, tag in (("otf", "CFF "), ("ttf", "glyf"), ("woff2", "glyf")):
        data = compiler.build(model, fmt)
        f = TTFont(io.BytesIO(data))
        assert tag in f and "GPOS" in f
        cmap = f.getBestCmap()
        assert cmap[0xC5] == "Aring" and cmap[0xE5] == "aring" and cmap[0xD6] == "Odieresis"
        assert cmap[0x20] == "space" and f.getGlyphOrder()[0] == ".notdef"
        if fmt == "woff2":
            assert f.flavor == "woff2"


def test_exported_kerning_matches_engine(demo):
    _, model, s, ids = demo
    otf = compiler.build(model, "otf")
    f = TTFont(io.BytesIO(otf))
    a = _shape(otf, "AV")
    expected = kern(s, ids, "A", "V")
    assert a[0][1] - f["hmtx"]["A"][0] == expected != 0


def test_export_package_validates(demo):
    _, model, s, ids = demo
    names = {gid: g["name"] for gid, g in s["glyphs"].items()}
    exp = {f"{names[k.split(' ')[0]]} {names[k.split(' ')[1]]}": v for k, v in s["pairs"].items()}
    data, report, base = package.export_package(model, s, exp)
    assert report["ok"], [c for c in report["checks"] if not c["ok"]]
    import zipfile
    names = zipfile.ZipFile(io.BytesIO(data)).namelist()
    for suffix in (".otf", ".ttf", ".woff2", ".css", "specimen.html", "INSTALL.txt", "validation.txt"):
        assert any(n.endswith(suffix) for n in names), suffix


def test_sheet_import_uses_rows_for_baselines():
    r = import_files([("sheet.svg", demo_sheet())])
    assert r["mode"] == "sheet"
    proj = P.default_project()
    proj["glyphs"] = P.glyphs_from_import(r)
    auto, model, s = P.process(proj, "all")
    ids = {chr(g["codepoint"]): g["id"] for g in proj["glyphs"]}
    assert s["glyphs"][ids["H"]]["bbox"][1] == 0
    assert s["glyphs"][ids["O"]]["bbox"][1] == -12
    assert auto["metrics"]["xHeight"] == 500


def test_cropped_files_are_estimated_and_flagged():
    from typah.demo import build_glyphs
    from typah.outlines import path_to_d
    files = []
    for ch, p in build_glyphs().items():
        b = p.bounds
        files.append((f"{ch if ch.isalnum() and ord(ch) < 128 else 'uni%04X' % ord(ch)}.svg",
                      (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{b[0]} {-b[3]} {b[2]-b[0]} {b[3]-b[1]}">'
                       f'<g transform="scale(1 -1)"><path d="{path_to_d(p)}"/></g></svg>').encode()))
    r = import_files(files)
    assert r["mode"] == "cropped"
    proj = P.default_project()
    proj["glyphs"] = P.glyphs_from_import(r)
    auto, model, s = P.process(proj, "all")
    ids = {chr(g["codepoint"]): g["id"] for g in proj["glyphs"]}
    pl = auto["placement"]["glyphs"]
    assert pl[ids["H"]]["confidence"] == "measured"
    assert pl[ids["p"]]["confidence"] == "estimated"
    assert auto["placement"]["needsCalibration"]
    # heuristics recover the real positions for common shapes
    assert s["glyphs"][ids["p"]]["bbox"][1] == -205
    assert abs(s["glyphs"][ids["o"]]["bbox"][1] - (-12)) <= 1


def test_pockets_are_not_filled_by_punctuation(demo):
    _, _, s, ids = demo
    # a hyphen must not dive into the mouth of C or between the arms of E/K
    for pair in ["C-", "E-", "K-", "c-"]:
        assert kern(s, ids, *pair) > -40, pair
    # but open overhangs still kern
    assert kern(s, ids, "T", ".") < -60
