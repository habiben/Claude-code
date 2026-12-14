"""Shared coordinate system: one global scale and inferred baselines.

Glyphs are never individually resized to a common box.  A single scale
factor maps source units to font units; baselines are measured from
flat-bottomed reference letters within each coordinate frame (a shared
artboard, a row on a glyph sheet, or a single cropped file).  Where no
reference exists the vertical position is *estimated* and flagged for the
calibration step.
"""
from __future__ import annotations

import statistics

import pathops

from . import naming
from .outlines import bounds, d_to_path, is_empty


def _median(vals, default=None):
    vals = [v for v in vals if v is not None]
    return statistics.median(vals) if vals else default


def _rows(items):
    """Cluster sheet glyphs into text rows by vertical overlap."""
    items = sorted(items, key=lambda g: -(g["_b"][1] + g["_b"][3]) / 2)
    rows: list[list] = []
    for g in items:
        b = g["_b"]
        placed = False
        for row in rows:
            lo = min(x["_b"][1] for x in row)
            hi = max(x["_b"][3] for x in row)
            ov = min(hi, b[3]) - max(lo, b[1])
            if ov > 0.3 * min(hi - lo, b[3] - b[1]):
                row.append(g)
                placed = True
                break
        if not placed:
            rows.append([g])
    return rows


def place(glyphs: list[dict], upm: int = 1000, cap_target: float | None = None) -> dict:
    """glyphs: [{id, codepoint, d, frame}] in raw source units (y-up).

    Returns {scale, basis, glyphs: {id: {baseline, confidence, notes}},
             source: {cap, x, overshoot}}.
    """
    cap_target = cap_target or round(upm * 0.7)
    work = []
    for g in glyphs:
        p = d_to_path(g.get("d", ""))
        if is_empty(p):
            continue
        b = bounds(p)
        if not b:
            continue
        work.append({**g, "_b": b, "_ch": chr(g["codepoint"]) if g.get("codepoint") is not None else None})

    # ---- frames
    frames: dict[str, list] = {}
    for g in work:
        frames.setdefault(g.get("frame") or g["id"], []).append(g)
    if "sheet" in frames:
        sheet = frames.pop("sheet")
        for i, row in enumerate(_rows(sheet)):
            frames[f"sheet-row-{i}"] = row
            for g in row:
                g["_frame"] = f"sheet-row-{i}"
    for k, items in frames.items():
        for g in items:
            g.setdefault("_frame", k)

    by_char = {g["_ch"]: g for g in work if g["_ch"]}

    def h(g):
        return g["_b"][3] - g["_b"][1]

    # ---- source measurements (scale-free)
    cap_src = _median([h(by_char[c]) for c in naming.FLAT_TOP_CAPS if c in by_char])
    x_src = _median([h(by_char[c]) for c in "xz" if c in by_char])

    frame_base = {}
    frame_spread = {}
    for k, items in frames.items():
        refs = [g["_b"][1] for g in items if g["_ch"] in naming.FLAT_BOTTOM]
        if refs:
            frame_base[k] = _median(refs)
            frame_spread[k] = (min(refs), max(refs))
    if x_src is None:
        tops = []
        for c in "vwyu":
            g = by_char.get(c)
            if g and g["_frame"] in frame_base:
                tops.append(g["_b"][3] - frame_base[g["_frame"]])
        x_src = _median(tops)

    basis = "cap height"
    if cap_src:
        scale = cap_target / cap_src
    elif x_src:
        scale = (upm * 0.5) / x_src
        basis = "x-height"
    else:
        hs = [h(g) for g in work]
        scale = cap_target / (_median(hs, 1) or 1)
        basis = "median glyph height"
        cap_src = _median(hs, 1)
    if not x_src:
        x_src = cap_src * 0.7

    # overshoot of round shapes (source units), measured not assumed
    o_over = 0.0
    if "o" in by_char:
        o_over = max(0.0, (h(by_char["o"]) - x_src) / 2)
    elif "O" in by_char and cap_src:
        o_over = max(0.0, (h(by_char["O"]) - cap_src) / 2)
    O_over = max(0.0, (h(by_char["O"]) - cap_src) / 2) if "O" in by_char and cap_src else o_over

    result = {}
    # first pass: glyphs in frames with measured baselines
    for g in work:
        fb = frame_base.get(g["_frame"])
        notes = []
        if fb is not None:
            lo, hi = frame_spread[g["_frame"]]
            if cap_src and (hi - lo) > 0.02 * cap_src and g["_ch"] in naming.FLAT_BOTTOM:
                dev = (g["_b"][1] - fb) * scale
                if abs(dev) > 0.01 * upm:
                    notes.append(f"Sits {dev:+.0f} units from the shared baseline.")
            result[g["id"]] = {"baseline": fb, "confidence": "measured", "notes": notes}

    def est_bottom(g):
        """Estimated baseline (source y) for a glyph in its own frame."""
        ch = g["_ch"]
        b = g["_b"]
        cat = naming.category(g.get("codepoint"))
        top, bottom = b[3], b[1]
        if ch is None:
            return bottom
        base_cp = naming.base_letter(ord(ch)) if len(ch) == 1 else None
        if base_cp and chr(base_cp) in by_char and base_cp != ord(ch):
            base = by_char[chr(base_cp)]
            if base["id"] in result:
                bb = base["_b"]
                return bottom + (result[base["id"]]["baseline"] - bb[1])
            return bottom + _est_offset(chr(base_cp))
        if cat == "lower" and ch in naming.LOWER_DESC:
            # align top with x-height (plus overshoot for round tops)
            want_top = x_src + (o_over if ch in "gpq" else 0)
            if ch == "j" and "i" in by_char:
                ib = by_char["i"]["_b"]
                want_top = ib[3] - (result.get(by_char["i"]["id"], {}).get("baseline", ib[1]))
            return top - want_top
        if ch in ",;":
            if "." in by_char:
                pb = by_char["."]["_b"]
                return top - (pb[3] - pb[1]) + o_over
            return top - 0.12 * cap_src
        if ch in "-–—·•+=~×÷":
            return (top + bottom) / 2 - 0.5 * x_src
        if ch in "'\"‘’“”":
            return top - cap_src
        if ch in "()[]{}/\\|":
            return (top + bottom) / 2 - 0.42 * cap_src
        return bottom + _est_offset(ch)

    def _est_offset(ch):
        """How far below the glyph's bottom edge the baseline is not: returns
        the amount the bottom extends *below* baseline (negative offset)."""
        if ch in naming.FLAT_BOTTOM:
            return 0.0
        cat = naming.category(ord(ch))
        if cat == "upper" or cat == "figure":
            return O_over if ch in "CGOQSUJ035689" else 0.0
        if cat == "lower":
            return o_over if ch in "abcdeostu" else 0.0
        if ch in ".!?:…":
            return o_over if ch == "." else 0.0
        return 0.0

    for g in work:
        if g["id"] in result:
            continue
        result[g["id"]] = {"baseline": est_bottom(g), "confidence": "estimated",
                           "notes": ["Vertical position estimated; check it in Calibrate."]}

    # case plausibility check
    if cap_src and x_src and cap_src - x_src > 0.15 * cap_src:
        for g in work:
            ch = g["_ch"]
            if not ch or g["id"] not in result:
                continue
            top = g["_b"][3] - result[g["id"]]["baseline"]
            if ch in "acemnorsuvwxz" and abs(top - cap_src) < abs(top - x_src) * 0.6:
                result[g["id"]]["notes"].append("Looks like an uppercase letter. Check the mapping.")
                result[g["id"]]["caseSuspect"] = True
            if ch in "ACEMNORSUVWXZ" and abs(top - x_src) < abs(top - cap_src) * 0.6:
                result[g["id"]]["notes"].append("Looks like a lowercase letter. Check the mapping.")
                result[g["id"]]["caseSuspect"] = True

    est = sum(1 for r in result.values() if r["confidence"] == "estimated")
    return {
        "scale": scale,
        "basis": basis,
        "glyphs": result,
        "frames": len(frames),
        "estimated": est,
        "needsCalibration": est > 0,
        "source": {"cap": cap_src, "x": x_src, "overshoot": o_over},
    }


def placed_path(d: str, scale: float, baseline: float, user: dict | None = None) -> pathops.Path:
    """Source outline → font units with baseline at y=0, left edge at x=0.

    user: explicit glyph adjustments {scale, dx, dy} (font units)."""
    p = d_to_path(d)
    if is_empty(p):
        return p
    u = user or {}
    s = scale * float(u.get("scale", 1.0) or 1.0)
    p = p.transform(s, 0, 0, s, 0, -baseline * s)
    b = bounds(p)
    if b is None:
        return p
    p = p.transform(1, 0, 0, 1, -b[0] + float(u.get("dx", 0) or 0), float(u.get("dy", 0) or 0))
    return p
