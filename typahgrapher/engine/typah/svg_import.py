"""SVG import: parse outlined SVG artwork into normalised glyph outlines.

What is supported (and tested):
  * <path>, <rect> (incl. rx/ry), <circle>, <ellipse>, <line>, <polyline>,
    <polygon>, <use>, nested <g>/<svg>/<a>/<switch>
  * transform attributes on any element (matrix, translate, scale,
    rotate with centre, skewX, skewY), viewBox + width/height units
  * fill-rule / clip-rule (nonzero and evenodd), compound paths
  * strokes are converted to outlines (caps, joins, miter limit, dashes)
  * presentation attributes, inline style and simple <style> rules
    (.class, #id, element and comma-separated selectors)
  * clip-path with shape children (intersection)
  * white fills painted on top are treated as knock-outs (subtracted)

Unsupported content is never silently dropped: it yields a warning with a
suggested fix (text, images, masks, filters, gradients, opacity, ...).
"""
from __future__ import annotations

import io
import math
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field

import pathops
from fontTools.svgLib.path import parse_path

from .outlines import IDENTITY, Matrix, bounds, ellipse_path, is_empty, mat_mul, normalize, path_to_d, transform

SKIP_TAGS = {"defs", "style", "title", "desc", "metadata", "symbol", "clipPath", "mask",
             "linearGradient", "radialGradient", "pattern", "marker", "filter", "script",
             "namedview", "sodipodi:namedview"}
UNSUPPORTED_DRAWABLE = {
    "text": "Live text found. Convert text to outlines before exporting (Illustrator: Type → Create Outlines; Figma: Outline stroke / Flatten).",
    "image": "Embedded bitmap image found. Only vector shapes can become glyphs.",
    "foreignObject": "Embedded HTML content found and ignored.",
}

INHERITED = {"fill", "fill-rule", "fill-opacity", "stroke", "stroke-width", "stroke-linecap",
             "stroke-linejoin", "stroke-miterlimit", "stroke-dasharray", "stroke-dashoffset",
             "stroke-opacity", "visibility", "clip-rule", "color"}
NON_INHERITED = {"opacity", "display", "clip-path", "mask", "filter", "transform"}


@dataclass
class Warning:
    level: str  # "error" | "warning" | "info"
    code: str
    message: str

    def as_dict(self):
        return {"level": self.level, "code": self.code, "message": self.message}


@dataclass
class ImportedShape:
    name: str                 # mapping hint: file stem or group name
    source: str               # file name (and group) for display
    path: pathops.Path        # y-up, physical units, normalised
    artboard: tuple | None    # (x, yTop, w, h) in y-up physical units
    frame: str                # coordinate frame identifier
    warnings: list = field(default_factory=list)
    order: int = 0

    def as_dict(self):
        b = bounds(self.path) if not is_empty(self.path) else None
        return {
            "name": self.name,
            "source": self.source,
            "d": path_to_d(self.path),
            "bbox": list(b) if b else None,
            "artboard": list(self.artboard) if self.artboard else None,
            "frame": self.frame,
            "warnings": [w.as_dict() for w in self.warnings],
            "order": self.order,
        }


def _local(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def _attr(el, name):
    for k, v in el.attrib.items():
        if _local(k) == name:
            return v
    return None


# --------------------------------------------------------------- numbers / units
_NUM = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
UNIT_PX = {"": 1.0, "px": 1.0, "pt": 4 / 3, "pc": 16.0, "mm": 96 / 25.4, "cm": 96 / 2.54, "in": 96.0}


def _num(v, default=0.0):
    if v is None:
        return default
    m = _NUM.search(str(v))
    return float(m.group(0)) if m else default


def _length(v):
    """Return (value, unit) or None."""
    if v is None:
        return None
    m = re.match(r"\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*([a-z%]*)", str(v))
    if not m:
        return None
    return float(m.group(1)), m.group(2)


def parse_transform(s: str | None) -> Matrix:
    m = IDENTITY
    if not s:
        return m
    for name, args in re.findall(r"(\w+)\s*\(([^)]*)\)", s):
        a = [float(x) for x in _NUM.findall(args)]
        if name == "matrix" and len(a) == 6:
            t = tuple(a)
        elif name == "translate":
            t = (1, 0, 0, 1, a[0] if a else 0, a[1] if len(a) > 1 else 0)
        elif name == "scale":
            sx = a[0] if a else 1
            sy = a[1] if len(a) > 1 else sx
            t = (sx, 0, 0, sy, 0, 0)
        elif name == "rotate":
            ang = math.radians(a[0] if a else 0)
            c, s_ = math.cos(ang), math.sin(ang)
            t = (c, s_, -s_, c, 0, 0)
            if len(a) == 3:
                cx, cy = a[1], a[2]
                t = mat_mul(mat_mul((1, 0, 0, 1, cx, cy), t), (1, 0, 0, 1, -cx, -cy))
        elif name == "skewX":
            t = (1, 0, math.tan(math.radians(a[0] if a else 0)), 1, 0, 0)
        elif name == "skewY":
            t = (1, math.tan(math.radians(a[0] if a else 0)), 0, 1, 0, 0)
        else:
            continue
        m = mat_mul(m, t)
    return m


# --------------------------------------------------------------------- CSS
def parse_css(text: str):
    rules = []
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    for i, (sel, body) in enumerate(re.findall(r"([^{}]+)\{([^{}]*)\}", text)):
        decls = _parse_decls(body)
        for s in sel.split(","):
            s = s.strip()
            if not s or s.startswith("@"):
                continue
            if re.fullmatch(r"\.[\w-]+", s):
                rules.append(("class", s[1:], 10, i, decls))
            elif re.fullmatch(r"#[\w-]+", s):
                rules.append(("id", s[1:], 100, i, decls))
            elif re.fullmatch(r"[\w-]+", s):
                rules.append(("tag", s, 1, i, decls))
            elif re.fullmatch(r"[\w-]+\.[\w-]+", s):
                tag, cls = s.split(".")
                rules.append(("tagclass", (tag, cls), 11, i, decls))
    rules.sort(key=lambda r: (r[2], r[3]))
    return rules


def _parse_decls(body: str):
    out = {}
    for part in body.split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip().lower()] = v.strip().replace("!important", "").strip()
    return out


# ------------------------------------------------------------------ colours
_NAMED = {"white": (255, 255, 255), "black": (0, 0, 0), "none": None, "transparent": None}


def parse_color(v):
    """Return (r,g,b) tuple, None for 'none', or 'other' for gradients etc."""
    if v is None:
        return (0, 0, 0)
    v = v.strip().lower()
    if v in _NAMED:
        return _NAMED[v]
    if v.startswith("#"):
        h = v[1:]
        if len(h) in (3, 4):
            h = "".join(c * 2 for c in h[:3])
        try:
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
        except ValueError:
            return "other"
    m = re.match(r"rgba?\(([^)]*)\)", v)
    if m:
        parts = [p.strip() for p in m.group(1).split(",")]
        vals = []
        for p in parts[:3]:
            vals.append(round(float(p[:-1]) * 2.55) if p.endswith("%") else float(p))
        if len(parts) == 4 and float(parts[3].rstrip("%")) == 0:
            return None
        return tuple(int(x) for x in vals)
    if v.startswith("url("):
        return "gradient"
    if v == "currentcolor":
        return "current"
    return "other"


def _is_white(rgb):
    return isinstance(rgb, tuple) and min(rgb) >= 243


# --------------------------------------------------------------- shapes
def _rounded_rect(x, y, w, h, rx, ry):
    p = pathops.Path()
    if rx <= 0 or ry <= 0:
        p.moveTo(x, y)
        p.lineTo(x + w, y)
        p.lineTo(x + w, y + h)
        p.lineTo(x, y + h)
        p.close()
        return p
    rx = min(rx, w / 2)
    ry = min(ry, h / 2)
    k = 0.5522847498
    p.moveTo(x + rx, y)
    p.lineTo(x + w - rx, y)
    p.cubicTo(x + w - rx + rx * k, y, x + w, y + ry - ry * k, x + w, y + ry)
    p.lineTo(x + w, y + h - ry)
    p.cubicTo(x + w, y + h - ry + ry * k, x + w - rx + rx * k, y + h, x + w - rx, y + h)
    p.lineTo(x + rx, y + h)
    p.cubicTo(x + rx - rx * k, y + h, x, y + h - ry + ry * k, x, y + h - ry)
    p.lineTo(x, y + ry)
    p.cubicTo(x, y + ry - ry * k, x + rx - rx * k, y, x + rx, y)
    p.close()
    return p


def _points(s):
    vals = [float(v) for v in _NUM.findall(s or "")]
    return list(zip(vals[0::2], vals[1::2]))


def shape_path(el, tag):
    """Return (path, open) for a basic shape element in local coordinates."""
    p = pathops.Path()
    if tag == "path":
        d = _attr(el, "d") or ""
        parse_path(d, p.getPen())
        return p, bool(re.search(r"[^zZ\s]\s*$", d.strip())) and "z" not in d.lower()
    if tag == "rect":
        w, h = _num(_attr(el, "width")), _num(_attr(el, "height"))
        if w <= 0 or h <= 0:
            return p, False
        rx_a, ry_a = _attr(el, "rx"), _attr(el, "ry")
        rx = _num(rx_a, None) if rx_a is not None else None
        ry = _num(ry_a, None) if ry_a is not None else None
        if rx is None and ry is not None:
            rx = ry
        if ry is None and rx is not None:
            ry = rx
        return _rounded_rect(_num(_attr(el, "x")), _num(_attr(el, "y")), w, h, rx or 0, ry or 0), False
    if tag == "circle":
        r = _num(_attr(el, "r"))
        if r <= 0:
            return p, False
        return ellipse_path(_num(_attr(el, "cx")), _num(_attr(el, "cy")), r, r), False
    if tag == "ellipse":
        rx, ry = _num(_attr(el, "rx")), _num(_attr(el, "ry"))
        if rx <= 0 or ry <= 0:
            return p, False
        return ellipse_path(_num(_attr(el, "cx")), _num(_attr(el, "cy")), rx, ry), False
    if tag == "line":
        p.moveTo(_num(_attr(el, "x1")), _num(_attr(el, "y1")))
        p.lineTo(_num(_attr(el, "x2")), _num(_attr(el, "y2")))
        p.endPath() if hasattr(p, "endPath") else None
        return p, True
    if tag in ("polyline", "polygon"):
        pts = _points(_attr(el, "points"))
        if len(pts) < 2:
            return p, False
        p.moveTo(*pts[0])
        for pt in pts[1:]:
            p.lineTo(*pt)
        if tag == "polygon":
            p.close()
        return p, tag == "polyline"
    return None, False


# ---------------------------------------------------------------- walker
class _Ctx:
    def __init__(self, root, warnings):
        self.root = root
        self.warnings = warnings
        self.ids = {}
        for el in root.iter():
            i = _attr(el, "id")
            if i:
                self.ids[i] = el
        css = "".join((el.text or "") for el in root.iter() if _local(el.tag) == "style")
        self.css = parse_css(css)
        self.seen_codes = set()

    def warn(self, level, code, message):
        if code in self.seen_codes:
            return
        self.seen_codes.add(code)
        self.warnings.append(Warning(level, code, message))

    def style_of(self, el, tag):
        st = {}
        classes = set((_attr(el, "class") or "").split())
        eid = _attr(el, "id")
        for kind, key, _spec, _i, decls in self.css:
            if (kind == "class" and key in classes) or (kind == "id" and key == eid) or \
               (kind == "tag" and key == tag) or (kind == "tagclass" and key[0] == tag and key[1] in classes):
                st.update(decls)
        # presentation attributes have lower priority than CSS, inline style highest
        pres = {}
        for k, v in el.attrib.items():
            lk = _local(k)
            if lk in INHERITED or lk in NON_INHERITED:
                pres[lk] = v
        pres.update(st)
        pres.update(_parse_decls(_attr(el, "style") or ""))
        return pres


class _Painter:
    """Accumulates painted geometry in document order."""

    def __init__(self):
        self.result = pathops.Path()
        self.has_any = False

    def add(self, p):
        if is_empty(p):
            return
        self.result = pathops.op(self.result, p, pathops.PathOp.UNION, fix_winding=True)
        self.has_any = True

    def subtract(self, p):
        if is_empty(p) or not self.has_any:
            return
        self.result = pathops.op(self.result, p, pathops.PathOp.DIFFERENCE, fix_winding=True)


def _clip_path_for(ctx, ref, ctm):
    m = re.match(r"url\(\s*['\"]?#([^)'\"]+)['\"]?\s*\)", ref or "")
    if not m or m.group(1) not in ctx.ids:
        return None
    cp = ctx.ids[m.group(1)]
    acc = []
    for child in cp.iter():
        tag = _local(child.tag)
        if tag in ("clipPath",):
            continue
        p, _ = shape_path(child, tag)
        if p is None or is_empty(p):
            continue
        st = ctx.style_of(child, tag)
        rule = st.get("clip-rule", "nonzero")
        p.fillType = pathops.FillType.EVEN_ODD if rule == "evenodd" else pathops.FillType.WINDING
        p = normalize(p, p.fillType)
        local_m = parse_transform(_attr(child, "transform"))
        acc.append(transform(p, mat_mul(ctm, local_m)))
    if not acc:
        return None
    out = acc[0]
    for a in acc[1:]:
        out = pathops.op(out, a, pathops.PathOp.UNION)
    return out


def _walk(ctx, el, ctm, inherited, painter, depth=0):
    tag = _local(el.tag)
    if tag in SKIP_TAGS or depth > 64:
        return
    style = ctx.style_of(el, tag)
    if style.get("display", "").strip() == "none":
        return
    st = dict(inherited)
    for k, v in style.items():
        if k in INHERITED:
            st[k] = v
    if st.get("visibility", "visible") in ("hidden", "collapse"):
        return
    m = mat_mul(ctm, parse_transform(style.get("transform") or _attr(el, "transform")))

    for k in ("mask", "filter"):
        if style.get(k) and style.get(k) != "none":
            ctx.warn("warning", "unsupported-" + k,
                     f"A {k} effect was ignored. Expand or flatten the artwork before exporting.")
    op_ = style.get("opacity")
    if op_ is not None and _num(op_, 1) < 0.999:
        if _num(op_, 1) <= 0.001:
            return
        ctx.warn("info", "opacity", "Transparency was ignored; glyphs are always solid.")

    clip = None
    if style.get("clip-path") and style.get("clip-path") != "none":
        clip = _clip_path_for(ctx, style.get("clip-path"), m)
        if clip is None:
            ctx.warn("warning", "clip-unresolved", "A clipping path could not be resolved and was ignored.")

    target = painter
    if clip is not None:
        target = _Painter()

    if tag in UNSUPPORTED_DRAWABLE:
        ctx.warn("error", "unsupported-" + tag, UNSUPPORTED_DRAWABLE[tag])
    elif tag == "use":
        href = _attr(el, "href")
        if href and href.startswith("#") and href[1:] in ctx.ids:
            ref = ctx.ids[href[1:]]
            tm = mat_mul(m, (1, 0, 0, 1, _num(_attr(el, "x")), _num(_attr(el, "y"))))
            if _local(ref.tag) == "symbol":
                for child in ref:
                    _walk(ctx, child, tm, st, target, depth + 1)
            else:
                _walk(ctx, ref, tm, st, target, depth + 1)
        else:
            ctx.warn("warning", "use-unresolved", "A <use> reference could not be resolved.")
    elif tag in ("svg", "g", "a", "switch") and depth > 0:
        if tag == "svg":
            vb = _NUM.findall(_attr(el, "viewBox") or "")
            m = mat_mul(m, (1, 0, 0, 1, _num(_attr(el, "x")), _num(_attr(el, "y"))))
            if len(vb) == 4:
                w = _num(_attr(el, "width"), float(vb[2]))
                h = _num(_attr(el, "height"), float(vb[3]))
                sx, sy = w / float(vb[2] or 1), h / float(vb[3] or 1)
                s = min(sx, sy)
                m = mat_mul(m, (s, 0, 0, s, -float(vb[0]) * s, -float(vb[1]) * s))
        for child in el:
            _walk(ctx, child, m, st, target, depth + 1)
    elif tag == "svg":
        for child in el:
            _walk(ctx, child, m, st, target, depth + 1)
    else:
        try:
            local, is_open = shape_path(el, tag)
        except Exception as exc:  # malformed path data
            ctx.warn("error", "malformed-path", f"Malformed path data could not be read ({exc}).")
            local, is_open = None, False
        if local is not None and not is_empty(local):
            _paint_shape(ctx, local, is_open, tag, st, m, target)

    if clip is not None and target.has_any:
        clipped = pathops.op(target.result, clip, pathops.PathOp.INTERSECTION, fix_winding=True)
        painter.add(clipped)


def _paint_shape(ctx, local, is_open, tag, st, m, painter):
    fill = parse_color(st.get("fill", "#000"))
    if fill == "current":
        fill = parse_color(st.get("color", "#000"))
    fill_op = _num(st.get("fill-opacity"), 1)
    if fill in ("gradient", "other"):
        ctx.warn("info", "fill-gradient", "Gradient or pattern fills were treated as solid black.")
        fill = (0, 0, 0)
    if fill is not None and fill_op > 0.001 and tag not in ("line", "polyline") or (tag == "polyline" and fill is not None and fill_op > 0.001):
        rule = st.get("fill-rule", "nonzero").strip()
        if rule == "evenodd":
            nz = pathops.Path(fillType=pathops.FillType.EVEN_ODD)
            nz.addPath(local)
            nz.fillType = pathops.FillType.EVEN_ODD
            filled = normalize(nz, pathops.FillType.EVEN_ODD)
        else:
            filled = normalize(local, pathops.FillType.WINDING)
            # Detect counters that are filled because of contour direction.
            eo = pathops.Path()
            eo.addPath(local)
            eo = normalize(eo, pathops.FillType.EVEN_ODD)
            if abs(abs(eo.area) - abs(filled.area)) > max(1.0, 0.01 * abs(filled.area)):
                ctx.warn("warning", "filled-counter",
                         "A shape inside another shape is filled (nonzero rule with same contour direction). "
                         "If it should be a counter, make it a compound path (Illustrator: Object → Compound Path → Make) "
                         "or use ‘Exclude’ in Figma, then export again.")
        if is_open and tag == "path":
            ctx.warn("info", "open-path", "An open path was closed for filling.")
        filled = transform(filled, m)
        if _is_white(fill):
            ctx.warn("info", "white-knockout",
                     "White shapes were treated as knock-outs and subtracted from the glyph.")
            painter.subtract(filled)
        else:
            painter.add(filled)

    stroke = parse_color(st.get("stroke", "none"))
    if stroke == "current":
        stroke = parse_color(st.get("color", "#000"))
    sw = _num(st.get("stroke-width"), 1.0)
    if stroke is not None and sw > 0 and _num(st.get("stroke-opacity"), 1) > 0.001:
        cap = {"round": pathops.LineCap.ROUND_CAP, "square": pathops.LineCap.SQUARE_CAP}.get(
            st.get("stroke-linecap", "butt").strip(), pathops.LineCap.BUTT_CAP)
        join = {"round": pathops.LineJoin.ROUND_JOIN, "bevel": pathops.LineJoin.BEVEL_JOIN}.get(
            st.get("stroke-linejoin", "miter").strip(), pathops.LineJoin.MITER_JOIN)
        ml = _num(st.get("stroke-miterlimit"), 4.0)
        dash = st.get("stroke-dasharray")
        dash_arr = None
        if dash and dash.strip() != "none":
            dash_arr = [float(v) for v in _NUM.findall(dash)]
            if len(dash_arr) % 2:
                dash_arr = dash_arr * 2
            ctx.warn("warning", "stroke-dash", "Dashed strokes were converted to outlines; check the result.")
        sp = pathops.Path()
        sp.addPath(local)
        sp.stroke(sw, cap, join, ml, dash_array=dash_arr or None,
                  dash_offset=_num(st.get("stroke-dashoffset"), 0.0))
        sp = normalize(sp, pathops.FillType.WINDING)
        sp = transform(sp, m)
        ctx.warn("info", "stroke-outlined",
                 "Strokes were converted to outlines. For full control, outline strokes before exporting.")
        if _is_white(stroke):
            painter.subtract(sp)
        else:
            painter.add(sp)


# ---------------------------------------------------------------- document
def _root_matrix(root):
    """Map root user units to physical px with y flipped (y-up)."""
    vb = [float(v) for v in _NUM.findall(_attr(root, "viewBox") or "")]
    wl, hl = _length(_attr(root, "width")), _length(_attr(root, "height"))
    if len(vb) == 4 and vb[2] > 0 and vb[3] > 0:
        vx, vy, vw, vh = vb
    else:
        vx, vy = 0.0, 0.0
        vw = wl[0] if wl and wl[1] != "%" else 1000.0
        vh = hl[0] if hl and hl[1] != "%" else 1000.0
    scale = 1.0
    if wl and wl[1] != "%" and wl[1] in UNIT_PX:
        scale = wl[0] * UNIT_PX[wl[1]] / vw
    elif hl and hl[1] != "%" and hl[1] in UNIT_PX:
        scale = hl[0] * UNIT_PX[hl[1]] / vh
    # translate viewBox origin, scale, flip y
    m = (scale, 0, 0, -scale, -vx * scale, vy * scale)
    artboard = (0.0, 0.0, vw * scale, vh * scale)  # x, yTop (y-up, top edge at 0), w, h
    return m, artboard


def parse_document(data: bytes | str):
    if isinstance(data, bytes):
        text = data.decode("utf-8-sig", errors="replace")
    else:
        text = data
    if "<!ENTITY" in text:
        raise ValueError("SVG files with entity declarations are not supported. Re-export as plain SVG.")
    root = ET.fromstring(text)
    if _local(root.tag) != "svg":
        raise ValueError("This file is not an SVG document.")
    return root


def _decode_name(name: str) -> str:
    """Undo Illustrator id escaping (_x31_ → 1, A_1_ → A)."""
    n = re.sub(r"_x([0-9A-Fa-f]{2,4})_", lambda mm: chr(int(mm.group(1), 16)), name)
    n = re.sub(r"_\d+_$", "", n)
    return unicodedata.normalize("NFC", n)


def _named_children(root):
    """Find candidate glyph groups for single-file group import."""
    node = root
    for _ in range(4):
        kids = [c for c in node if _local(c.tag) not in SKIP_TAGS]
        if len(kids) == 1 and _local(kids[0].tag) in ("g", "svg") and not _group_name(kids[0]):
            node = kids[0]
            continue
        if len(kids) == 1 and _local(kids[0].tag) == "g" and _group_name(kids[0]) and \
                len([c for c in kids[0] if _group_name(c)]) >= 2:
            node = kids[0]  # a single named layer that wraps named glyph groups
            continue
        break
    kids = [c for c in node if _local(c.tag) not in SKIP_TAGS]
    named = [c for c in kids if _group_name(c)]
    return node, named


def _group_name(el):
    for key in ("data-name", "label", "id"):
        v = _attr(el, key)
        if v:
            return _decode_name(v)
    return None


def _ancestor_matrix(root, target):
    """Accumulated transform of target's ancestors (not including target)."""
    parent = {c: p for p in root.iter() for c in p}
    chain = []
    p = parent.get(target)
    while p is not None and p is not root:
        chain.append(p)
        p = parent.get(p)
    m = IDENTITY
    for el in reversed(chain):
        m = mat_mul(m, parse_transform(_attr(el, "transform")))
    return m, chain


def import_svg_file(data, filename: str, frame: str | None = None, order: int = 0) -> ImportedShape:
    warnings: list[Warning] = []
    stem = re.sub(r"\.svg$", "", filename.rsplit("/", 1)[-1], flags=re.I)
    try:
        root = parse_document(data)
    except Exception as exc:
        warnings.append(Warning("error", "unreadable", f"Could not read SVG: {exc}"))
        return ImportedShape(stem, filename, pathops.Path(), None, frame or filename, warnings, order)
    m, artboard = _root_matrix(root)
    ctx = _Ctx(root, warnings)
    painter = _Painter()
    _walk(ctx, root, m, {}, painter)
    path = normalize(painter.result)
    if is_empty(path):
        warnings.append(Warning("error", "empty", "No filled vector shapes were found in this file."))
    return ImportedShape(stem, filename, path, artboard, frame or filename, warnings, order)


def import_grouped_svg(data, filename: str):
    """Single SVG containing named glyph groups.  Returns list of shapes or
    None when the file does not look like a grouped glyph sheet."""
    root = parse_document(data)
    m_root, artboard = _root_matrix(root)
    _container, named = _named_children(root)
    if len(named) < 2:
        return None
    shapes = []
    for i, el in enumerate(named):
        warnings: list[Warning] = []
        ctx = _Ctx(root, warnings)
        am, chain = _ancestor_matrix(root, el)
        inherited = {}
        for anc in chain[::-1]:
            st = ctx.style_of(anc, _local(anc.tag))
            for k, v in st.items():
                if k in INHERITED:
                    inherited[k] = v
        painter = _Painter()
        _walk(ctx, el, mat_mul(m_root, am), inherited, painter, depth=1)
        path = normalize(painter.result)
        name = _group_name(el)
        if is_empty(path):
            warnings.append(Warning("error", "empty", f"Group “{name}” contains no filled vector shapes."))
        shapes.append(ImportedShape(name, f"{filename} › {name}", path, artboard, "sheet", warnings, i))
    return shapes


def _is_junk(name: str) -> bool:
    base = name.rsplit("/", 1)[-1]
    return name.startswith("__MACOSX/") or base.startswith(".") or base.startswith("._")


def import_files(files: list[tuple[str, bytes]]):
    """Import uploaded files.  Returns dict(mode, shapes, notices)."""
    svgs: list[tuple[str, bytes]] = []
    notices: list[dict] = []
    for name, data in files:
        low = name.lower()
        if low.endswith(".zip"):
            try:
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    for info in z.infolist():
                        if info.is_dir() or _is_junk(info.filename):
                            continue
                        if info.file_size > 20_000_000:
                            notices.append({"level": "warning", "message": f"{info.filename}: skipped, file too large."})
                            continue
                        if info.filename.lower().endswith(".svg"):
                            svgs.append((unicodedata.normalize("NFC", info.filename), z.read(info)))
                        else:
                            notices.append({"level": "info", "message": f"{info.filename}: ignored (not an SVG)."})
            except zipfile.BadZipFile:
                notices.append({"level": "error", "message": f"{name}: not a valid ZIP archive."})
        elif low.endswith(".svg"):
            svgs.append((unicodedata.normalize("NFC", name), data))
        elif low.endswith((".ai", ".pdf", ".eps")):
            notices.append({"level": "error", "message":
                            f"{name}: {low.rsplit('.',1)[-1].upper()} files are not supported. Export outlined SVGs instead."})
        else:
            notices.append({"level": "info", "message": f"{name}: ignored (not an SVG or ZIP)."})

    if len(svgs) == 1:
        try:
            grouped = import_grouped_svg(svgs[0][1], svgs[0][0])
        except Exception as exc:
            grouped = None
            notices.append({"level": "error", "message": f"{svgs[0][0]}: {exc}"})
        if grouped:
            return {"mode": "sheet", "shapes": grouped, "notices": notices}

    shapes = [import_svg_file(data, name, order=i) for i, (name, data) in enumerate(sorted(svgs, key=lambda s: s[0]))]
    # Frames: files sharing an identical artboard share a coordinate system.
    sizes = {}
    for s in shapes:
        if s.artboard:
            key = (round(s.artboard[2], 1), round(s.artboard[3], 1))
            sizes.setdefault(key, []).append(s)
    heights = {round(s.artboard[3], 1) for s in shapes if s.artboard}
    mode = "artboards" if len(heights) == 1 and len(shapes) > 1 else "cropped"
    for s in shapes:
        s.frame = "artboard" if mode == "artboards" else s.source
    return {"mode": mode, "shapes": shapes, "notices": notices}
