"""Validation of compiled fonts before they are offered for download.

Automated checks only.  Compatibility with Figma, Adobe apps, macOS and
Windows font services is NOT verified here and is never claimed to be.
"""
from __future__ import annotations

import io
import os
import tempfile

from fontTools.ttLib import TTFont

REQUIRED_COMMON = ["cmap", "head", "hhea", "hmtx", "maxp", "name", "OS/2", "post"]
REQUIRED = {"otf": REQUIRED_COMMON + ["CFF "], "ttf": REQUIRED_COMMON + ["glyf", "loca"],
            "woff2": REQUIRED_COMMON + ["glyf", "loca"]}

SHAPE_SAMPLES = ["AVATAR", "To Ta Te Ty Yo", "LT WAVE", "Hamburgefonstiv", "Åsa Ärlig Öland åäö",
                 "“Quote,” she said.", "0123456789", "Typografi"]


def _check(name, ok, detail=""):
    return {"name": name, "ok": bool(ok), "detail": detail}


def _ots(data: bytes, suffix: str):
    try:
        import ots
    except ImportError:
        return None, "OpenType Sanitizer not installed"
    fd, path = tempfile.mkstemp(suffix="." + suffix)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        r = ots.sanitize(path, capture_output=True)
        msg = (r.stdout + r.stderr).decode("utf-8", "replace").strip()
        return r.returncode == 0, msg[-400:]
    finally:
        os.unlink(path)


def _shape(data: bytes, text: str):
    import uharfbuzz as hb
    face = hb.Face(data)
    font = hb.Font(face)
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf, {"kern": True})
    return [(i.codepoint, p.x_advance, p.x_offset) for i, p in zip(buf.glyph_infos, buf.glyph_positions)]


def _shape_nokern(data: bytes, text: str):
    import uharfbuzz as hb
    face = hb.Face(data)
    font = hb.Font(face)
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf, {"kern": False})
    return [(i.codepoint, p.x_advance, p.x_offset) for i, p in zip(buf.glyph_infos, buf.glyph_positions)]


def validate(binaries: dict, model: dict, expected_pairs: dict | None = None) -> dict:
    """binaries: {'otf': bytes, 'ttf': bytes, 'woff2': bytes}.

    expected_pairs: {"glyphA glyphB": value} glyph-name pairs to verify via
    shaping (the final kerning table)."""
    checks = []
    fonts = {}
    for fmt, data in binaries.items():
        try:
            f = TTFont(io.BytesIO(data))
            fonts[fmt] = f
            checks.append(_check(f"{fmt.upper()}: reopens with fontTools", True))
        except Exception as exc:  # pragma: no cover
            checks.append(_check(f"{fmt.upper()}: reopens with fontTools", False, str(exc)))
            continue
        missing = [t for t in REQUIRED[fmt] if t not in f]
        checks.append(_check(f"{fmt.upper()}: required tables", not missing,
                             "missing " + ", ".join(missing) if missing else ", ".join(sorted(f.keys()))))
        order = f.getGlyphOrder()
        checks.append(_check(f"{fmt.upper()}: .notdef is glyph 0", order and order[0] == ".notdef"))
        cmap = f.getBestCmap()
        sp = cmap.get(0x20)
        checks.append(_check(f"{fmt.upper()}: space character present",
                             sp is not None and f["hmtx"][sp][0] > 0,
                             f"advance {f['hmtx'][sp][0]}" if sp else "missing"))
        if model.get("kerning", {}).get("classPairs") or model.get("kerning", {}).get("exceptions"):
            checks.append(_check(f"{fmt.upper()}: GPOS kern feature",
                                 "GPOS" in f and any(fr.FeatureTag == "kern" for fr in
                                                     f["GPOS"].table.FeatureList.FeatureRecord)))
        ok, msg = _ots(data, fmt)
        if ok is not None:
            checks.append(_check(f"{fmt.upper()}: OpenType Sanitizer (browser font validator)", ok, msg))
        name = f["name"]
        fam = name.getDebugName(1)
        checks.append(_check(f"{fmt.upper()}: naming", bool(fam and name.getDebugName(6)),
                             f"{fam} / {name.getDebugName(2)} / {name.getDebugName(6)}"))
        os2 = f["OS/2"]
        yMax = max((m for m in [model["metrics"].get("yMax", 0)]), default=0)
        checks.append(_check(f"{fmt.upper()}: vertical metrics cover all glyphs",
                             os2.usWinAscent >= yMax - 1 and os2.usWinDescent >= -model["metrics"].get("yMin", 0) - 1,
                             f"winAscent {os2.usWinAscent}, winDescent {os2.usWinDescent}, "
                             f"typo {os2.sTypoAscender}/{os2.sTypoDescender}/{os2.sTypoLineGap}"))

    # cross-format consistency
    if len(fonts) > 1:
        ref_fmt = "otf" if "otf" in fonts else next(iter(fonts))
        ref = fonts[ref_fmt]
        rc = ref.getBestCmap()
        for fmt, f in fonts.items():
            if fmt == ref_fmt:
                continue
            c = f.getBestCmap()
            checks.append(_check(f"{fmt.upper()} ↔ {ref_fmt.upper()}: identical character map", c == rc,
                                 f"{len(c)} characters"))
            adv_ok = all(f["hmtx"][g][0] == ref["hmtx"][g][0] for g in ref.getGlyphOrder() if g in f["hmtx"].metrics)
            checks.append(_check(f"{fmt.upper()} ↔ {ref_fmt.upper()}: identical advance widths", adv_ok))
            # outline fidelity: compare bounds after cubic→quadratic conversion
            from fontTools.pens.boundsPen import BoundsPen
            gs_a, gs_b = ref.getGlyphSet(), f.getGlyphSet()
            worst = 0.0
            for g in ref.getGlyphOrder():
                pa, pb = BoundsPen(gs_a), BoundsPen(gs_b)
                gs_a[g].draw(pa)
                gs_b[g].draw(pb)
                if pa.bounds and pb.bounds:
                    worst = max(worst, max(abs(a - b) for a, b in zip(pa.bounds, pb.bounds)))
            upm = ref["head"].unitsPerEm
            checks.append(_check(f"{fmt.upper()} ↔ {ref_fmt.upper()}: outline bounds match (curve conversion)",
                                 worst <= max(2, upm / 500), f"max deviation {worst:.1f} units"))

    # shaping tests (HarfBuzz, the engine used by Chrome, Android, Figma, LibreOffice...)
    try:
        shaped = {}
        for fmt in ("otf", "ttf"):
            if fmt in binaries:
                shaped[fmt] = [_shape(binaries[fmt], t) for t in SHAPE_SAMPLES]
        if len(shaped) == 2:
            checks.append(_check("OTF ↔ TTF: identical shaped positions (kerning applied equally)",
                                 shaped["otf"] == shaped["ttf"]))
        if expected_pairs and "otf" in binaries:
            f = fonts["otf"]
            rev = {v: k for k, v in f.getBestCmap().items()}
            hm = f["hmtx"]
            bad = []
            tested = 0
            for key, v in expected_pairs.items():
                a, b = key.split(" ")
                if a not in rev or b not in rev:
                    continue
                text = chr(rev[a]) + chr(rev[b])
                pos = _shape(binaries["otf"], text)
                got = pos[0][1] - hm[a][0]
                tested += 1
                if got != v:
                    bad.append(f"{a} {b}: expected {v}, got {got}")
            checks.append(_check("Kerning pairs survive compilation (shaped with HarfBuzz)",
                                 not bad, f"{tested} pairs tested" + ("; " + "; ".join(bad[:5]) if bad else "")))
            base = _shape_nokern(binaries["otf"], "AVATAR")
            kern = _shape(binaries["otf"], "AVATAR")
            checks.append(_check("Kerning changes real text (AVATAR)",
                                 sum(p[1] for p in kern) != sum(p[1] for p in base) or not expected_pairs,
                                 f"width {sum(p[1] for p in base)} → {sum(p[1] for p in kern)} units"))
    except ImportError:
        checks.append(_check("HarfBuzz shaping tests", True, "skipped: uharfbuzz not installed"))

    return {"ok": all(c["ok"] for c in checks), "checks": checks}
