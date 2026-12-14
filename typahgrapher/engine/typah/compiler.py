"""Compile a resolved font model into OTF (CFF), TTF (glyf) and WOFF2.

Kerning is written as an OpenType GPOS 'kern' feature (class pairs plus
glyph-pair exceptions) through fontTools.feaLib, so it works in every
OpenType-aware application, not only in this tool.
"""
from __future__ import annotations

import io
import re
import time

import pathops
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.roundingPen import RoundingPen
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

from .outlines import rect_path

RIBBI = {"regular": "Regular", "italic": "Italic", "bold": "Bold", "bold italic": "Bold Italic"}


def ps_safe(s: str, limit=63) -> str:
    s = re.sub(r"[^A-Za-z0-9-]", "", s.replace(" ", ""))
    return s[:limit] or "Untitled"


def notdef_path(upm, cap, adv):
    m = round(upm * 0.05)
    outer = rect_path(m, 0, adv - m, cap)
    inner = rect_path(m * 2, m, adv - 2 * m, cap - m)
    return pathops.op(outer, inner, pathops.PathOp.DIFFERENCE, fix_winding=True, clockwise=False)


def _draw(path: pathops.Path, pen):
    path.draw(pen)


def _fea_name(s):
    return re.sub(r"[^A-Za-z0-9_.]", "_", s)


def kerning_fea(kern: dict) -> str:
    """Build feature code: exceptions first (glyph pairs), then class pairs."""
    classes_l = kern.get("classesLeft", {})
    classes_r = kern.get("classesRight", {})
    class_pairs = kern.get("classPairs", {})
    exceptions = kern.get("exceptions", {})
    if not class_pairs and not exceptions:
        return ""
    lines = ["languagesystem DFLT dflt;", "languagesystem latn dflt;", ""]
    used_l = {k.split(" ")[0] for k in class_pairs}
    used_r = {k.split(" ")[1] for k in class_pairs}
    names_l, names_r = {}, {}
    for key in sorted(used_l):
        nm = "@kL_" + _fea_name(key)
        names_l[key] = nm
        lines.append(f"{nm} = [{' '.join(classes_l[key])}];")
    for key in sorted(used_r):
        nm = "@kR_" + _fea_name(key)
        names_r[key] = nm
        lines.append(f"{nm} = [{' '.join(classes_r[key])}];")
    lines += ["", "lookup kern_pairs {", "  lookupflag IgnoreMarks;"]
    for key, v in sorted(exceptions.items()):
        a, b = key.split(" ")
        lines.append(f"  pos {a} {b} {int(v)};")
    if exceptions and class_pairs:
        lines.append("  subtable;")
    for key, v in sorted(class_pairs.items()):
        a, b = key.split(" ")
        lines.append(f"  pos {names_l[a]} {names_r[b]} {int(v)};")
    lines += ["} kern_pairs;", "", "feature kern {", "  lookup kern_pairs;", "} kern;", ""]
    return "\n".join(lines)


def build(model: dict, fmt: str = "otf") -> bytes:
    fmt = fmt.lower()
    is_ttf = fmt in ("ttf", "woff2", "woff")
    meta = model["meta"]
    m = model["metrics"]
    upm = int(m["unitsPerEm"])
    glyphs = model["glyphs"]  # list of {name, unicodes, adv, path}

    order = [g["name"] for g in glyphs]
    cmap = {}
    for g in glyphs:
        for u in g.get("unicodes", []):
            cmap[u] = g["name"]

    family = (meta.get("family") or "Untitled").strip()
    style = (meta.get("style") or "Regular").strip()
    italic = "italic" in style.lower() or float(meta.get("italicAngle") or 0) != 0
    weight = int(meta.get("weightClass") or 400)
    bold = style.lower() in ("bold", "bold italic")
    ribbi = style.lower() in RIBBI
    version = str(meta.get("version") or "1.000")
    try:
        rev = float(re.sub(r"[^0-9.]", "", version) or "1.0")
    except ValueError:
        rev = 1.0
    rev_str = "%.3f" % rev
    ps_name = ps_safe(family) + "-" + ps_safe(style)
    full_name = f"{family} {style}" if style.lower() != "regular" else f"{family} Regular"

    fb = FontBuilder(upm, isTTF=is_ttf)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap(cmap)

    metrics = {}
    if is_ttf:
        tt = {}
        for g in glyphs:
            pen = TTGlyphPen(None)
            _draw(g["path"], Cu2QuPen(RoundingPen(pen), max_err=max(0.5, upm / 2000), reverse_direction=True))
            tt[g["name"]] = pen.glyph()
        fb.setupGlyf(tt)
        glyf = fb.font["glyf"]
        for g in glyphs:
            gl = glyf[g["name"]]
            gl.recalcBounds(glyf)
            lsb = gl.xMin if gl.numberOfContours else 0
            metrics[g["name"]] = (int(g["adv"]), int(lsb))
    else:
        cs = {}
        from fontTools.pens.basePen import NullPen  # noqa: F401
        from fontTools.pens.boundsPen import BoundsPen
        for g in glyphs:
            pen = T2CharStringPen(int(g["adv"]), None, roundTolerance=0.5)
            _draw(g["path"], RoundingPen(pen))
            cs[g["name"]] = pen.getCharString()
            bp = BoundsPen(None)
            _draw(g["path"], RoundingPen(bp))
            metrics[g["name"]] = (int(g["adv"]), int(round(bp.bounds[0])) if bp.bounds else 0)
        fb.setupCFF(ps_name, {"FullName": full_name, "FamilyName": family, "Weight": style,
                              "version": rev_str, "Notice": meta.get("copyright", "")[:200],
                              "ItalicAngle": float(meta.get("italicAngle") or 0)}, cs, {})
    fb.setupHorizontalMetrics(metrics)

    asc, desc, gap = int(m["ascender"]), int(m["descender"]), int(m["lineGap"])
    fb.setupHorizontalHeader(ascent=int(m.get("hheaAscender", asc)), descent=int(m.get("hheaDescender", desc)),
                             lineGap=int(m.get("hheaLineGap", gap)))
    names = {
        "copyright": meta.get("copyright") or "",
        "familyName": family if ribbi else f"{family} {style}",
        "styleName": RIBBI.get(style.lower(), "Italic" if italic else "Regular"),
        "uniqueFontIdentifier": f"{rev_str};NONE;{ps_name}",
        "fullName": full_name,
        "version": f"Version {rev_str}",
        "psName": ps_name,
        "designer": meta.get("designer") or "",
        "manufacturer": meta.get("manufacturer") or "",
        "description": meta.get("description") or "Made with TypÅHgrapher",
    }
    if meta.get("license"):
        names["licenseDescription"] = meta["license"]
    if not ribbi:
        names["typographicFamily"] = family
        names["typographicSubfamily"] = style
    fb.setupNameTable({k: v for k, v in names.items() if v})

    fs = 0
    if italic:
        fs |= 1
    if bold:
        fs |= 1 << 5
    if not italic and not bold:
        fs |= 1 << 6
    fs |= 1 << 7  # USE_TYPO_METRICS
    fb.setupOS2(
        version=4, usWeightClass=weight, usWidthClass=5, fsType=0,
        sTypoAscender=asc, sTypoDescender=desc, sTypoLineGap=gap,
        usWinAscent=int(m["winAscent"]), usWinDescent=int(m["winDescent"]),
        sxHeight=int(m["xHeight"]), sCapHeight=int(m["capHeight"]),
        achVendID="NONE", fsSelection=fs,
        ySubscriptXSize=round(upm * 0.65), ySubscriptYSize=round(upm * 0.6), ySubscriptYOffset=round(upm * 0.075),
        ySuperscriptXSize=round(upm * 0.65), ySuperscriptYSize=round(upm * 0.6), ySuperscriptYOffset=round(upm * 0.35),
        yStrikeoutSize=round(upm * 0.05), yStrikeoutPosition=round(m["xHeight"] * 0.55),
        usDefaultChar=0, usBreakChar=32, usMaxContext=2,
    )
    fb.setupPost(keepGlyphNames=True, italicAngle=float(meta.get("italicAngle") or 0),
                 underlinePosition=-round(upm * 0.1), underlineThickness=round(upm * 0.05))
    fb.setupMaxp() if hasattr(fb, "setupMaxp") else None
    head = fb.font["head"]
    head.fontRevision = rev
    head.macStyle = (1 if bold else 0) | (2 if italic else 0)
    now = int(time.time()) + 2082844800  # seconds since 1904
    head.created = head.modified = now
    if italic and float(meta.get("italicAngle") or 0):
        import math
        ang = float(meta["italicAngle"])
        fb.font["hhea"].caretSlopeRise = upm
        fb.font["hhea"].caretSlopeRun = round(-math.tan(math.radians(ang)) * upm)

    fea = kerning_fea(model.get("kerning", {}))
    if fea:
        fb.addOpenTypeFeatures(fea, filename="kern.fea")

    font = fb.font
    os2 = font["OS/2"]
    os2.recalcUnicodeRanges(font)
    os2.recalcCodePageRanges(font)
    os2.recalcAvgCharWidth(font)

    buf = io.BytesIO()
    if fmt == "woff2":
        font.flavor = "woff2"
    font.save(buf)
    return buf.getvalue()


def reopen(data: bytes) -> TTFont:
    return TTFont(io.BytesIO(data))
