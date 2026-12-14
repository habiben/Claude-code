"""Horizontal outline profiles.

For each glyph we sample horizontal scanlines on a shared grid of heights
and record the leftmost and rightmost ink positions (NaN where a row has
no ink).  Spacing and kerning are both computed from these profiles, so
they respond to the real shape (straight, round, diagonal, open) rather
than to bounding boxes.
"""
from __future__ import annotations

import numpy as np
import pathops

from .outlines import polygonize


class Grid:
    def __init__(self, ymin: float, ymax: float, step: float):
        self.step = step
        self.y = np.arange(ymin + step / 2, ymax, step)

    def rows_between(self, lo, hi):
        return (self.y >= lo) & (self.y <= hi)


def _edges(path: pathops.Path, tol: float):
    polys = polygonize(path, tol)
    segs = []
    for poly in polys:
        a = np.asarray(poly, dtype=float)
        b = np.roll(a, -1, axis=0)
        segs.append(np.hstack([a, b]))
    if not segs:
        return np.zeros((0, 4))
    return np.vstack(segs)


def scan(path: pathops.Path, grid: Grid, tol: float = 1.5):
    """Return (left, right, runs_fn) arrays on grid.y."""
    e = _edges(path, tol)
    n = len(grid.y)
    left = np.full(n, np.nan)
    right = np.full(n, np.nan)
    if len(e) == 0:
        return left, right
    x0, y0, x1, y1 = e[:, 0], e[:, 1], e[:, 2], e[:, 3]
    ylo = np.minimum(y0, y1)
    yhi = np.maximum(y0, y1)
    Y = grid.y[:, None]
    cross = (Y >= ylo[None, :]) & (Y < yhi[None, :]) & (yhi > ylo)[None, :]
    with np.errstate(divide="ignore", invalid="ignore"):
        t = (Y - y0[None, :]) / (y1 - y0)[None, :]
        X = x0[None, :] + t * (x1 - x0)[None, :]
    Xl = np.where(cross, X, np.inf).min(axis=1)
    Xr = np.where(cross, X, -np.inf).max(axis=1)
    ok = np.isfinite(Xl) & np.isfinite(Xr)
    left[ok] = Xl[ok]
    right[ok] = Xr[ok]
    return left, right


def runs_at(path: pathops.Path, y: float, tol: float = 1.5):
    """Ink intervals [(x0, x1), ...] on a single scanline (even-odd parity
    is valid because outlines are overlap-free after normalisation)."""
    e = _edges(path, tol)
    if len(e) == 0:
        return []
    x0, y0, x1, y1 = e.T
    ylo, yhi = np.minimum(y0, y1), np.maximum(y0, y1)
    m = (y >= ylo) & (y < yhi) & (yhi > ylo)
    xs = np.sort(x0[m] + (y - y0[m]) / (y1[m] - y0[m]) * (x1[m] - x0[m]))
    return [(xs[i], xs[i + 1]) for i in range(0, len(xs) - 1, 2)]


def counter_width(path: pathops.Path, y: float):
    """Widest interior gap between ink runs on a scanline (None if none)."""
    runs = runs_at(path, y)
    if len(runs) < 2:
        return None
    return max(runs[i + 1][0] - runs[i][1] for i in range(len(runs) - 1))
