"""Automatic spacing: sidebearings, advance widths, word space, metrics.

Method (area-based optical spacing, in the spirit of established
letterspacing approaches):

  For each side of a glyph we look at the outline profile inside the
  relevant vertical zone (x-height for lowercase, cap height for capitals,
  the glyph's own ink rows for sparse punctuation).  The white area between
  the profile and the outermost point is measured with a depth limit, so a
  deep opening (the side of C, the arm of T) counts only up to a point.
  The sidebearing is then chosen so that sidebearing + mean white equals
  a target 'optical white' for that category.  Straight sides therefore get
  more space than round or diagonal ones, and open sides get less.

  The target white is derived from the font's own rhythm: a fraction of the
  measured counter of n (lowercase) and H (capitals), so heavy, light,
  wide and narrow designs are treated proportionally.
"""
from __future__ import annotations

import math
import statistics

import numpy as np

from . import naming
from .profiles import counter_width

PRESETS = {
    "text": {"lowerRatio": 0.27, "upperRatio": 0.21, "depth": 0.16, "space": 0.47,
             "strength": 0.72, "clearance": 0.07, "positive": 0.5},
    "display": {"lowerRatio": 0.16, "upperRatio": 0.13, "depth": 0.12, "space": 0.38,
                "strength": 0.9, "clearance": 0.035, "positive": 0.35},
}


def preset_values(settings: dict) -> dict:
    p = dict(PRESETS.get(settings.get("preset", "text"), PRESETS["text"]))
    return p


def targets(glyphs: dict, metrics: dict, settings: dict) -> dict:
    """Target optical white per category (font units)."""
    p = preset_values(settings)
    xh, cap = metrics["xHeight"], metrics["capHeight"]
    amount = float(settings.get("amount", 0) or 0)  # -100 .. +100
    factor = max(0.2, 1 + amount / 160.0)

    def by_char(c):
        for g in glyphs.values():
            if g.get("char") == c:
                return g
        return None

    n = by_char("n")
    H = by_char("H")
    tw_lower = None
    if n is not None:
        cw = counter_width(n["path"], xh * 0.5)
        if cw:
            tw_lower = p["lowerRatio"] * cw
    tw_upper = None
    if H is not None:
        cw = counter_width(H["path"], cap * 0.5)
        if cw:
            tw_upper = p["upperRatio"] * cw
    basis = "counters of n and H"
    if tw_lower is None and tw_upper is not None:
        tw_lower = tw_upper * 0.82
    if tw_upper is None and tw_lower is not None:
        tw_upper = tw_lower * 1.22
    if tw_lower is None:
        tw_lower = (0.11 if settings.get("preset", "text") == "text" else 0.07) * xh
        tw_upper = tw_lower * 1.22
        basis = "x-height (n and H not available)"
    return {
        "lower": tw_lower * factor,
        "upper": tw_upper * factor,
        "figure": (tw_lower * 0.55 + tw_upper * 0.45) * factor,
        "punct": tw_lower * 0.95 * factor,
        "symbol": tw_lower * factor,
        "other": tw_lower * factor,
        "depth": p["depth"] * xh,
        "basis": basis,
    }


def zone_for(g: dict, metrics: dict):
    cat = g["category"]
    if cat == "lower":
        return 0.0, metrics["xHeight"]
    if cat in ("upper",):
        return 0.0, metrics["capHeight"]
    if cat == "figure":
        return 0.0, metrics.get("figureHeight", metrics["capHeight"])
    return None


def side_white(prof_extreme, prof, depth, side):
    """Mean depth-limited white inside the zone, measured from the extreme."""
    if side == "left":
        w = prof - prof_extreme
    else:
        w = prof_extreme - prof
    w = np.where(np.isnan(w), depth, np.minimum(w, depth))
    return float(np.mean(w)) if len(w) else 0.0


def space_glyph(g: dict, grid, metrics: dict, tw: dict) -> dict:
    """Compute auto lsb/rsb for one glyph given its profiles (origin-free:
    profiles are relative to the outline as placed with xMin = 0)."""
    left, right = g["left"], g["right"]
    xmin, xmax = g["bbox"][0], g["bbox"][2]
    depth = tw["depth"]
    target = tw.get(g["category"], tw["other"])
    ink = ~np.isnan(left)
    zone = zone_for(g, metrics)
    note = None
    rows = None
    if zone is not None:
        rows = grid.rows_between(*zone)
        cov = float(np.mean(ink[rows])) if rows.any() else 0
        if cov < 0.5:
            rows = None
    if rows is None:
        rows = ink.copy()
        note = "own-extent"
    if not rows.any():
        return {"lsb": round(target), "rsb": round(target), "zone": note, "uncertain": True}
    L = left[rows]
    R = right[rows]
    ext_l = np.nanmin(L) if np.any(~np.isnan(L)) else xmin
    ext_r = np.nanmax(R) if np.any(~np.isnan(R)) else xmax
    wl = side_white(ext_l, L, depth, "left")
    wr = side_white(ext_r, R, depth, "right")
    sb_l = target - wl
    sb_r = target - wr
    # Keep a little space even for very open shapes.
    floor = target * 0.12
    sb_l = max(sb_l, floor)
    sb_r = max(sb_r, floor)
    lsb = sb_l - (ext_l - xmin)
    rsb = sb_r - (xmax - ext_r)
    return {"lsb": int(round(lsb)), "rsb": int(round(rsb)), "zone": note, "uncertain": False}


def word_space(advances: dict, glyphs: dict, metrics: dict, settings: dict) -> int:
    p = preset_values(settings)
    amount = float(settings.get("amount", 0) or 0)
    n_adv = None
    for gid, g in glyphs.items():
        if g.get("char") == "n":
            n_adv = advances.get(gid)
    base = n_adv * p["space"] if n_adv else metrics["xHeight"] * p["space"] * 1.1
    return int(round(base * max(0.3, 1 + amount / 250.0)))


def vertical_metrics(glyphs: dict, upm: int) -> dict:
    """Infer design metrics from placed outlines (font units)."""
    def tops(chars):
        return [g["bbox"][3] for g in glyphs.values() if g.get("char") in chars and g.get("bbox")]

    def bottoms(chars):
        return [g["bbox"][1] for g in glyphs.values() if g.get("char") in chars and g.get("bbox")]

    def med(v, d):
        return statistics.median(v) if v else d

    cap = med(tops(naming.FLAT_TOP_CAPS), None)
    xh = med(tops("xz"), None) or med(tops("vwyu"), None)
    if cap is None:
        cap = med(tops("ABCDGJKLMNOPQRSUVWXY"), upm * 0.7)
    if xh is None:
        xh = cap * 0.7 if not any(g.get("category") == "lower" for g in glyphs.values()) else \
            med(tops("acemnorsuvwxz"), cap * 0.7)
    asc = med(tops("bdhkl"), None)
    desc = med(bottoms("pq"), None) or med(bottoms("gjy"), None)
    fig = med(tops("0123456789"), cap)
    all_top = max((g["bbox"][3] for g in glyphs.values() if g.get("bbox")), default=cap)
    all_bot = min((g["bbox"][1] for g in glyphs.values() if g.get("bbox")), default=0)
    ascender = asc if asc is not None else max(cap, all_top if all_top < cap * 1.25 else cap * 1.05)
    descender = desc if desc is not None else min(-0.2 * upm, all_bot)
    ascender = int(round(ascender))
    descender = int(round(descender))
    total = ascender - descender
    line_gap = max(0, int(round(1.2 * upm - total)))
    return {
        "unitsPerEm": upm,
        "capHeight": int(round(cap)),
        "xHeight": int(round(xh)),
        "figureHeight": int(round(fig)),
        "ascender": ascender,
        "descender": descender,
        "lineGap": line_gap,
        "yMax": int(math.ceil(all_top)),
        "yMin": int(math.floor(all_bot)),
    }
