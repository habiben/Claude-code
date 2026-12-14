"""Geometry-based kerning, kerning classes and review flags.

For a pair (L, R) placed at their spaced advance we measure, on every
shared scanline, the horizontal gap between L's right profile and R's left
profile.  The pair's *optical gap* is the closest approach plus the mean
depth-limited white beyond it (the same measure the spacing engine uses
per side).  The kerning value moves the pair so that this optical gap
matches what spacing intends for the two sides (their target whites).

Consequences:
  * straight/straight, straight/round pairs measure exactly as spaced → 0
  * interlocking diagonals (AV, VA, AW, Yo...) have large white in every
    row → negative kerning
  * overhangs (T, F, P, L, r, f, quotes) let shapes tuck in → negative
  * shapes that come too close (f? , r-period collisions) → positive

A two-dimensional clearance check (rows dilated vertically) prevents
collisions; values are clamped, quantised, filtered by a dead zone and
flagged for review when uncertain.
"""
from __future__ import annotations

from collections import Counter

import numpy as np

from . import naming
from .spacing import preset_values


def _dilate_max(a, k):
    """Running max over ±k rows ignoring NaN (NaN where window all NaN)."""
    if k <= 0:
        return a
    out = np.full_like(a, np.nan)
    n = a.shape[-1]
    filled = np.where(np.isnan(a), -np.inf, a)
    acc = np.full_like(filled, -np.inf)
    for d in range(-k, k + 1):
        s = np.roll(filled, d, axis=-1)
        if d > 0:
            s[..., :d] = -np.inf
        elif d < 0:
            s[..., d:] = -np.inf
        acc = np.maximum(acc, s)
    out = np.where(np.isfinite(acc), acc, np.nan)
    return out


def _dilate_min(a, k):
    return -_dilate_max(-a, k)


def _pocket_limit(prof, side, allowance):
    """Limit white that sits in a *pocket* (ink protrudes both above and
    below, like the mouth of C or the arms of E/K) to `allowance` beyond the
    shallower of the two protrusions.  Open overhangs (under the arm of T,
    above the foot of L) are not pockets and stay fully available."""
    if np.all(np.isnan(prof)):
        return prof
    if side == "right":
        ext = np.nanmax(prof)
        w = ext - prof
    else:
        ext = np.nanmin(prof)
        w = prof - ext
    wf = np.where(np.isnan(w), np.inf, w)
    above = np.minimum.accumulate(wf[::-1])[::-1]      # min over rows at/above
    below = np.minimum.accumulate(wf)                   # min over rows at/below
    above = np.concatenate([above[1:], [np.inf]])       # strictly above
    below = np.concatenate([[np.inf], below[:-1]])      # strictly below
    cap = np.maximum(above, below) + allowance
    w2 = np.where(np.isnan(w), np.nan, np.minimum(w, cap))
    return ext - w2 if side == "right" else ext + w2


def compute_pairs(glyphs: list[dict], tw: dict, metrics: dict, settings: dict, grid_step: float):
    """glyphs: list of dicts with id, category, left/right profiles relative to
    outline as placed (xMin=0), lsb, adv.  Returns (pairs, flags)."""
    p = preset_values(settings)
    upm = metrics["unitsPerEm"]
    strength = float(settings.get("kernStrength", 100)) / 100.0 * p["strength"]
    clearance = settings.get("minClearance")
    if clearance in (None, ""):
        clearance = p["clearance"] * metrics["xHeight"]
    clearance = float(clearance)
    depth = tw["depth"]
    max_kern = 0.3 * upm
    quant = max(1, round(upm / 200))
    dead = max(quant, 0.012 * upm)
    dead_pos = 0.02 * upm
    tabular = settings.get("figures", "proportional") == "tabular"

    ids = [g["id"] for g in glyphs]
    n = len(glyphs)
    if n == 0:
        return {}, {}
    # absolute profiles in the pair frame
    R = np.vstack([_pocket_limit(g["right"], "right", depth) + g["lsb"] for g in glyphs])
    Lp = np.vstack([_pocket_limit(g["left"], "left", depth) + g["lsb"] for g in glyphs])
    # true outlines (not pocket-limited) for collision checks
    R_true = np.vstack([g["right"] + g["lsb"] for g in glyphs])
    L_true = np.vstack([g["left"] + g["lsb"] for g in glyphs])
    adv = np.array([g["adv"] for g in glyphs], dtype=float)
    cats = [g["category"] for g in glyphs]
    t_right = np.array([tw.get(c, tw["other"]) for c in cats])
    t_left = t_right.copy()
    ink_h = np.array([max(1.0, np.sum(~np.isnan(g["left"])) * grid_step) for g in glyphs])

    # dash-like glyphs (thin horizontal bars): keep them readable, kern half
    dashlike = np.array([(ink_h[x] < 0.25 * metrics["xHeight"]) and
                         (np.nanmax(glyphs[x]["right"]) - np.nanmin(glyphs[x]["left"]) > 2 * ink_h[x])
                         if not np.all(np.isnan(glyphs[x]["left"])) else False for x in range(n)])
    k = max(1, int(round(0.04 * upm / grid_step)))
    Rd = _dilate_max(R_true, k)
    Ld = _dilate_min(L_true, k)

    pairs: dict[str, int] = {}
    flags: dict[str, list] = {}
    # process in chunks of left glyphs to bound memory
    for i in range(n):
        gap = (adv[i] - R[i])[None, :] + Lp            # (n, rows)
        both = ~np.isnan(gap)
        cnt = both.sum(axis=1)
        gmin = np.where(both, gap, np.inf).min(axis=1)
        excess = np.where(both, np.minimum(gap - gmin[:, None], depth), 0.0)
        mean_ex = np.where(cnt > 0, excess.sum(axis=1) / np.maximum(cnt, 1), 0.0)
        M = gmin + mean_ex
        E = t_right[i] + t_left
        raw = (E - M)
        raw = np.where(raw > 0, raw * p["positive"], raw) * strength
        raw = np.where((raw < 0) & (dashlike | dashlike[i]), raw * 0.5, raw)
        # clearance (2-D approximation via vertical dilation)
        g1 = (adv[i] - Rd[i])[None, :] + L_true
        g2 = (adv[i] - R_true[i])[None, :] + Ld
        cmin = np.minimum(np.where(np.isnan(g1), np.inf, g1).min(axis=1),
                          np.where(np.isnan(g2), np.inf, g2).min(axis=1))
        bound = clearance - cmin                         # kern must be >= bound
        for j in range(n):
            if cnt[j] == 0:
                if np.isfinite(cmin[j]) and bound[j] > 0:
                    v = bound[j]
                else:
                    continue
            else:
                v = raw[j]
            f = []
            ci, cj = cats[i], cats[j]
            if ci == "figure" and cj == "figure":
                if tabular:
                    continue
                v *= 0.5
            if np.isfinite(bound[j]) and v < bound[j]:
                v = bound[j]
                if cmin[j] < clearance * 0.5 and raw[j] >= 0:
                    f.append("collision")
                else:
                    f.append("limited")
            limit = min(max_kern, 0.55 * min(adv[i], adv[j]))
            if v < -limit:
                v = -limit
                f.append("clamped")
            if v > 0.2 * upm:
                v = 0.2 * upm
                f.append("clamped")
            if abs(v) < dead or (0 < v < dead_pos and not f):
                continue
            v = int(round(v / quant) * quant)
            if v == 0:
                continue
            overlap = cnt[j] * grid_step / min(ink_h[i], ink_h[j])
            if overlap < 0.2 and abs(v) > 0.03 * upm:
                f.append("uncertain")
            if abs(v) > 0.16 * upm:
                f.append("large")
            key = f"{ids[i]} {ids[j]}"
            pairs[key] = v
            if f:
                flags[key] = sorted(set(f))
    return pairs, flags


# ------------------------------------------------------------------ classes
def _signature(g, side, depth2):
    prof = g["right"] if side == "right" else g["left"]
    if np.all(np.isnan(prof)):
        return None
    if side == "right":
        ext = np.nanmax(prof)
        w = ext - prof
    else:
        ext = np.nanmin(prof)
        w = prof - ext
    return np.where(np.isnan(w), depth2, np.minimum(w, depth2))


def build_classes(glyphs: list[dict], metrics: dict, tw: dict):
    """Group glyphs whose relevant side has the same shape.

    Returns {"left": {key: [ids]}, "right": {key: [ids]}} where 'left'
    classes are used for the first glyph of a pair (they share a RIGHT
    side) and 'right' classes for the second glyph (shared LEFT side).
    Keys are the id of the key glyph (the base letter where possible).
    """
    upm = metrics["unitsPerEm"]
    tol = 0.012 * upm
    depth2 = tw["depth"] * 2
    by_id = {g["id"]: g for g in glyphs}
    by_cp = {g.get("codepoint"): g for g in glyphs if g.get("codepoint") is not None}

    def order_key(g):
        cp = g.get("codepoint")
        is_base = cp is not None and naming.base_letter(cp) in (None, cp)
        return (0 if is_base else 1, cp if cp is not None else 1 << 30, g["id"])

    out = {}
    for cls_side, prof_side in (("left", "right"), ("right", "left")):
        classes: dict[str, list] = {}
        member_of: dict[str, str] = {}
        sigs = {g["id"]: _signature(g, prof_side, depth2) for g in glyphs}
        for g in sorted(glyphs, key=order_key):
            sig = sigs[g["id"]]
            if sig is None:
                continue
            placed = None
            cp = g.get("codepoint")
            base = naming.base_letter(cp) if cp is not None else None
            cand_keys = []
            if base and base != cp and base in by_cp and by_cp[base]["id"] in member_of:
                cand_keys.append(member_of[by_cp[base]["id"]])
            cand_keys += [k for k in classes if k not in cand_keys]
            for key in cand_keys:
                if key not in classes:
                    continue
                kg = by_id[key]
                if kg["category"] != g["category"]:
                    continue
                ks = sigs[key]
                # compare only rows where the key glyph has ink (accents ignored)
                rows = ~np.isnan(kg[prof_side])
                if not rows.any():
                    continue
                diff = np.max(np.abs(ks[rows] - sig[rows]))
                ink_g = ~np.isnan(g[prof_side])
                extra = np.sum(ink_g & ~rows) * 1.0
                missing = np.sum(rows & ~ink_g) * 1.0
                rel_base = base is not None and base in by_cp and member_of.get(by_cp[base]["id"]) == key
                if diff <= tol and missing <= 2 and (rel_base or extra <= 2):
                    placed = key
                    break
            if placed:
                classes[placed].append(g["id"])
                member_of[g["id"]] = placed
            else:
                classes[g["id"]] = [g["id"]]
                member_of[g["id"]] = g["id"]
        out[cls_side] = {k: v for k, v in classes.items()}
    return out


def to_class_kerning(final_pairs: dict, classes: dict, glyph_ids: list[str]):
    """Turn a flat glyph-pair table into class pairs + exceptions.

    Lossless: every glyph pair keeps exactly its final value."""
    left_of = {}
    right_of = {}
    for key, members in classes.get("left", {}).items():
        for m in members:
            left_of[m] = key
    for key, members in classes.get("right", {}).items():
        for m in members:
            right_of[m] = key
    for gid in glyph_ids:
        left_of.setdefault(gid, gid)
        right_of.setdefault(gid, gid)
    L = {}
    for gid in glyph_ids:
        L.setdefault(left_of[gid], []).append(gid)
    Rm = {}
    for gid in glyph_ids:
        Rm.setdefault(right_of[gid], []).append(gid)

    class_pairs = {}
    exceptions = {}
    involved_left = {k.split(" ")[0] for k in final_pairs}
    involved_right = {k.split(" ")[1] for k in final_pairs}
    for lk, lmem in L.items():
        if not any(m in involved_left for m in lmem):
            continue
        for rk, rmem in Rm.items():
            if not any(m in involved_right for m in rmem):
                continue
            vals = [final_pairs.get(f"{a} {b}", 0) for a in lmem for b in rmem]
            if not any(vals):
                continue
            # class value: the key glyphs' value if it represents most members,
            # otherwise the most common value
            cnt = Counter(vals)
            key_val = final_pairs.get(f"{lk} {rk}", 0)
            mode, mc = cnt.most_common(1)[0]
            cv = key_val if cnt[key_val] >= mc * 0.75 else mode
            if cv != 0:
                class_pairs[f"{lk} {rk}"] = cv
            for a in lmem:
                for b in rmem:
                    v = final_pairs.get(f"{a} {b}", 0)
                    if v != cv:
                        exceptions[f"{a} {b}"] = v
    return class_pairs, exceptions, left_of, right_of
