"""Outline helpers on top of skia-pathops.

All outlines inside the engine are pathops.Path objects in a y-up
coordinate system.  They are serialised as SVG path data strings
(``d``) using absolute M/L/Q/C/Z commands, still y-up.
"""
from __future__ import annotations

import math
import re
from typing import Iterable

import pathops

Matrix = tuple[float, float, float, float, float, float]
IDENTITY: Matrix = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def mat_mul(m1: Matrix, m2: Matrix) -> Matrix:
    """Return m1 * m2 (apply m2 first, then m1) using SVG a..f order."""
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (
        a1 * a2 + c1 * b2,
        b1 * a2 + d1 * b2,
        a1 * c2 + c1 * d2,
        b1 * c2 + d1 * d2,
        a1 * e2 + c1 * f2 + e1,
        b1 * e2 + d1 * f2 + f1,
    )


def transform(path: pathops.Path, m: Matrix) -> pathops.Path:
    if m == IDENTITY:
        return path
    return path.transform(*m)


def _fmt(v: float) -> str:
    r = round(v, 2)
    if r == int(r):
        return str(int(r))
    return ("%.2f" % r).rstrip("0").rstrip(".")


def path_to_d(path: pathops.Path) -> str:
    out: list[str] = []
    for verb, pts in path.segments:
        if verb == "moveTo":
            out.append("M%s %s" % (_fmt(pts[0][0]), _fmt(pts[0][1])))
        elif verb == "lineTo":
            out.append("L%s %s" % (_fmt(pts[0][0]), _fmt(pts[0][1])))
        elif verb == "curveTo":
            out.append("C" + " ".join("%s %s" % (_fmt(x), _fmt(y)) for x, y in pts))
        elif verb == "qCurveTo":
            for (cx, cy), (x, y) in pathops.decompose_quadratic_segment(pts):
                out.append("Q%s %s %s %s" % (_fmt(cx), _fmt(cy), _fmt(x), _fmt(y)))
        elif verb == "closePath":
            out.append("Z")
        elif verb == "endPath":
            pass
    return "".join(out)


_TOKEN = re.compile(r"[MLQCZ]|-?\d*\.?\d+(?:e-?\d+)?", re.I)


def d_to_path(d: str) -> pathops.Path:
    """Parse the restricted absolute d strings produced by path_to_d."""
    p = pathops.Path()
    toks = _TOKEN.findall(d or "")
    i = 0
    open_contour = False

    def nums(n):
        nonlocal i
        vals = [float(t) for t in toks[i:i + n]]
        i += n
        return vals

    while i < len(toks):
        cmd = toks[i]
        i += 1
        if cmd == "M":
            if open_contour:
                p.close()
            x, y = nums(2)
            p.moveTo(x, y)
            open_contour = True
        elif cmd == "L":
            p.lineTo(*nums(2))
        elif cmd == "Q":
            p.quadTo(*nums(4))
        elif cmd == "C":
            p.cubicTo(*nums(6))
        elif cmd == "Z":
            p.close()
            open_contour = False
    if open_contour:
        p.close()
    return p


def bounds(path: pathops.Path):
    """Tight bounds (xMin, yMin, xMax, yMax) or None for empty paths."""
    try:
        b = path.bounds
    except Exception:
        return None
    if b is None:
        return None
    if b[0] == b[2] and b[1] == b[3] and b[0] == 0:
        if not list(path.segments):
            return None
    return b


def is_empty(path: pathops.Path) -> bool:
    return not any(v in ("lineTo", "curveTo", "qCurveTo") for v, _ in path.segments)


def normalize(path: pathops.Path, fill_type=pathops.FillType.WINDING) -> pathops.Path:
    """Resolve overlaps and fill rule; return nonzero path with outer
    contours counter-clockwise (PostScript/CFF convention, y-up)."""
    p = pathops.Path(fillType=fill_type)
    p.addPath(path)
    p.fillType = fill_type
    p.simplify(fix_winding=True, keep_starting_points=True, clockwise=False)
    return p


def union_all(paths: Iterable[pathops.Path]) -> pathops.Path:
    builder = pathops.OpBuilder(fix_winding=True, keep_starting_points=True)
    any_added = False
    for p in paths:
        builder.add(p, pathops.PathOp.UNION)
        any_added = True
    if not any_added:
        return pathops.Path()
    return builder.resolve()


def contour_count(path: pathops.Path) -> int:
    return sum(1 for v, _ in path.segments if v == "moveTo")


def small_contours(path: pathops.Path, min_area: float):
    """Split into contours; return (kept_path, dropped_count)."""
    kept = pathops.Path()
    dropped = 0
    for c in path.contours:
        if abs(c.area) < min_area:
            dropped += 1
            continue
        kept.addPath(c)
    return kept, dropped


def polygonize(path: pathops.Path, tol: float = 2.0) -> list[list[tuple[float, float]]]:
    """Flatten curves to polylines (one list of points per contour)."""
    polys: list[list[tuple[float, float]]] = []
    cur: list[tuple[float, float]] = []
    last = (0.0, 0.0)

    def seg_n(length):
        return max(2, min(64, int(math.ceil(length / max(tol, 0.5)))))

    for verb, pts in path.segments:
        if verb == "moveTo":
            if len(cur) > 2:
                polys.append(cur)
            cur = [pts[0]]
            last = pts[0]
        elif verb == "lineTo":
            cur.append(pts[0])
            last = pts[0]
        elif verb == "curveTo":
            p0 = last
            p1, p2, p3 = pts
            ln = math.dist(p0, p1) + math.dist(p1, p2) + math.dist(p2, p3)
            n = seg_n(ln)
            for k in range(1, n + 1):
                t = k / n
                mt = 1 - t
                x = mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t ** 3 * p3[0]
                y = mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t ** 3 * p3[1]
                cur.append((x, y))
            last = p3
        elif verb == "qCurveTo":
            p0 = last
            for (c, e) in pathops.decompose_quadratic_segment(pts):
                ln = math.dist(p0, c) + math.dist(c, e)
                n = seg_n(ln)
                for k in range(1, n + 1):
                    t = k / n
                    mt = 1 - t
                    cur.append((mt * mt * p0[0] + 2 * mt * t * c[0] + t * t * e[0],
                                mt * mt * p0[1] + 2 * mt * t * c[1] + t * t * e[1]))
                p0 = e
            last = p0
        elif verb in ("closePath", "endPath"):
            if len(cur) > 2:
                polys.append(cur)
            cur = []
    if len(cur) > 2:
        polys.append(cur)
    return polys


def rect_path(x0, y0, x1, y1) -> pathops.Path:
    p = pathops.Path()
    p.moveTo(x0, y0)
    p.lineTo(x1, y0)
    p.lineTo(x1, y1)
    p.lineTo(x0, y1)
    p.close()
    return p


K = 0.5522847498


def ellipse_path(cx, cy, rx, ry) -> pathops.Path:
    p = pathops.Path()
    p.moveTo(cx + rx, cy)
    p.cubicTo(cx + rx, cy + ry * K, cx + rx * K, cy + ry, cx, cy + ry)
    p.cubicTo(cx - rx * K, cy + ry, cx - rx, cy + ry * K, cx - rx, cy)
    p.cubicTo(cx - rx, cy - ry * K, cx - rx * K, cy - ry, cx, cy - ry)
    p.cubicTo(cx + rx * K, cy - ry, cx + rx, cy - ry * K, cx + rx, cy)
    p.close()
    return p
