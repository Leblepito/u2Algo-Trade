"""Seeded bootstrap of trade-level net R (spec §2.5 / §2.6): the independent two-sample bound (Kronos gate pairs), the
paired weekly-block bound (every other gate pair, docs/superpowers/specs/2026-11-12-paired-bootstrap-gate-design.md)
and the one-sample bound (holdout)."""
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


DAY_MS = 86_400_000
WEEK_MS = 7 * DAY_MS


def week_of(open_t_ms: int) -> int:
    """UTC week index of a millisecond timestamp, weeks starting Monday 00:00 (1970-01-01 was a Thursday)."""
    return (int(open_t_ms) + 3 * DAY_MS) // WEEK_MS


def paired_block_diff_lower_bound(a: list, a_blocks: list, b: list, b_blocks: list, n: int = 2000, seed: int = 7,
                                  q: float = 0.05) -> float:
    """q-quantile of mean(a in the drawn blocks) − mean(b in the drawn blocks) over ``n`` resamples that draw, with
    replacement, as many blocks as the union of ``a_blocks`` and ``b_blocks`` holds; both lists are scored on the same
    draw, so a trade both runs share cancels (paired weekly-block bootstrap,
    docs/superpowers/specs/2026-11-12-paired-bootstrap-gate-design.md). A draw in which either side has no trade
    scores −inf. NaN if either list is empty; ``ValueError`` if a list and its block ids differ in length."""
    if len(a) != len(a_blocks) or len(b) != len(b_blocks):
        raise ValueError("paired bootstrap: each net R needs one block id")
    if not len(a) or not len(b):
        return math.nan
    ids = {blk: i for i, blk in enumerate(sorted(set(a_blocks) | set(b_blocks)))}
    k = len(ids)
    sums = np.zeros((2, k))
    cnts = np.zeros((2, k))
    for side, (xs, bs) in enumerate(((a, a_blocks), (b, b_blocks))):
        idx = np.fromiter((ids[blk] for blk in bs), dtype=np.int64, count=len(bs))
        np.add.at(sums[side], idx, np.asarray(xs, dtype=float))
        np.add.at(cnts[side], idx, 1.0)
    rng = np.random.default_rng(seed)
    out = np.empty(n)
    rows = max(1, CHUNK // k)
    for s in range(0, n, rows):
        m = min(rows, n - s)
        draw = rng.integers(0, k, size=(m, k))
        sa, sb = sums[0][draw].sum(axis=1), sums[1][draw].sum(axis=1)
        ca, cb = cnts[0][draw].sum(axis=1), cnts[1][draw].sum(axis=1)
        ok = (ca > 0) & (cb > 0)
        with np.errstate(divide="ignore", invalid="ignore"):
            out[s:s + m] = np.where(ok, sa / ca - sb / cb, -np.inf)
    with np.errstate(invalid="ignore"):                    # -inf - -inf inside the interpolation
        lb = float(np.quantile(out, q))
    return -math.inf if math.isnan(lb) else lb


def lower_bound(a: list, n: int = 2000, seed: int = 7, q: float = 0.05) -> float:
    """q-quantile of the resampled mean of ``a`` (one-sided lower bound at confidence 1 − q); NaN if empty."""
    if not len(a):
        return math.nan
    return float(np.quantile(_resampled_means(np.asarray(a, dtype=float), n, np.random.default_rng(seed)), q))
