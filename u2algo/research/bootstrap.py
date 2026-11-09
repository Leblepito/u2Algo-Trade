"""Seeded bootstrap of trade-level net R (spec §2.5 / §2.6)."""
from __future__ import annotations

import math

import numpy as np

CHUNK = 1_000_000          # resampled values drawn per step (bounds memory for long trade lists)


def _resampled_means(x: np.ndarray, n: int, rng: np.random.Generator) -> np.ndarray:
    out = np.empty(n)
    rows = max(1, CHUNK // len(x))
    for s in range(0, n, rows):
        k = min(rows, n - s)
        out[s:s + k] = x[rng.integers(0, len(x), size=(k, len(x)))].mean(axis=1)
    return out


def diff_lower_bound(a: list, b: list, n: int = 2000, seed: int = 7, q: float = 0.05) -> float:
    """q-quantile of mean(a*) − mean(b*) over ``n`` independent resamples (with replacement) of ``a`` and of ``b``;
    NaN if either list is empty."""
    if not len(a) or not len(b):
        return math.nan
    rng = np.random.default_rng(seed)
    ma = _resampled_means(np.asarray(a, dtype=float), n, rng)
    mb = _resampled_means(np.asarray(b, dtype=float), n, rng)
    return float(np.quantile(ma - mb, q))


def lower_bound(a: list, n: int = 2000, seed: int = 7, q: float = 0.05) -> float:
    """q-quantile of the resampled mean of ``a`` (one-sided lower bound at confidence 1 − q); NaN if empty."""
    if not len(a):
        return math.nan
    return float(np.quantile(_resampled_means(np.asarray(a, dtype=float), n, np.random.default_rng(seed)), q))
