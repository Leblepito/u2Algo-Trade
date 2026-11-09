"""Charts: legacy ``build_chart`` (LuxAlgo SMC port + Pine pools) on any interval, memoised in-process by frame content,
backed by the disk feature cache (``u2algo.engine.features``), and the close-time map between two intervals.

``build_chart`` is TF-agnostic (Pine chart constants — LIVE_WINDOW 750, RECENCY 168, swing 50, EQ 3 — are bar counts on
whatever chart it is given). The memo lets recipes run on the same (symbol, interval) frame share one ``analyze`` pass:
a chart is read-only for the engine, and ``analyze`` cost grows faster than linearly in bars. Legacy ``build_chart``
calls ``analyze`` itself, so ``from_lux`` repeats its remaining lines verbatim with the ``LuxResult`` passed in
(equality with legacy is pinned by ``tests/test_features.py`` and the characterization goldens).
"""
from __future__ import annotations

import hashlib
from collections import OrderedDict

import numpy as np
import pandas as pd

from u2algo.engine import features
from u2algo.legacy.ict_sweep_eval import (EQ_LEN, SWING_LEN_15M, Brk, Chart, _first_cross, keep_fvg,
                                          pine_fvg_threshold)
from u2algo.smc.luxalgo import LuxConfig, LuxResult, _rma_atr

_MEMO: "OrderedDict[str, Chart]" = OrderedDict()
MEMO_SIZE = 8


def _digest(df: pd.DataFrame) -> str:
    h = hashlib.blake2b(digest_size=20)
    h.update(df.index.to_numpy(dtype=np.int64).tobytes())
    for k in ("open", "high", "low", "close"):
        h.update(df[k].to_numpy(dtype=float).tobytes())
    return h.hexdigest()


def chart_config() -> LuxConfig:
    """Legacy ``build_chart``'s analyze config (FVG threshold 0 → superset of Pine's FVGs, filtered in ``from_lux``)."""
    return LuxConfig(fvg_auto_threshold=False)


def from_lux(df15: pd.DataFrame, lux: LuxResult) -> Chart:
    """Legacy ``build_chart(df15)`` with its ``analyze(df15, chart_config())`` result supplied as ``lux``."""
    o, h, l, c = (df15[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close"))
    t = df15.index.to_numpy(dtype=np.int64)
    n = len(df15)
    d = {"BULL": 1, "BEAR": -1}
    ch = Chart(t=t, o=o, h=h, l=l, c=c, atr14=_rma_atr(h, l, c, 14), lux=lux)
    ch.breaks = sorted((Brk(b.idx, int(t[b.idx]), d[b.direction], b.kind == "CHoCH", b.order_block) for b in lux.breaks),
                       key=lambda b: b.idx)
    ch.break_idx = [b.idx for b in ch.breaks]
    ch.obs = [(o_, d[o_.bias]) for o_ in lux.swing_obs + lux.internal_obs]
    ch.piv_hi = [(i + SWING_LEN_15M, p, _first_cross(h, i + SWING_LEN_15M + 1, p, True)) for i, p in lux.swing_high_pivots]
    ch.piv_lo = [(i + SWING_LEN_15M, p, _first_cross(l, i + SWING_LEN_15M + 1, p, False)) for i, p in lux.swing_low_pivots]
    ch.eqs = [(e.idx_b + EQ_LEN, e.kind == "EQH", e.price_b,
               _first_cross(h if e.kind == "EQH" else l, e.idx_b + EQ_LEN + 1, e.price_b, e.kind == "EQH"), e.idx_b)
              for e in lux.equals]
    delta, thr = pine_fvg_threshold(o, c)
    ch.fvg_list = [(f.idx + 1, d[f.bias], f.top, f.bot, f.mitigated_idx if f.mitigated_idx >= 0 else n, f.idx)
                   for f in lux.fvgs if keep_fvg(f.idx, d[f.bias], delta, thr)]
    return ch


def build(df: pd.DataFrame, symbol: str = "", interval: str = "") -> Chart:
    """Legacy ``build_chart(df)``; the same frame content returns the same (shared, never mutated) chart. With
    ``symbol`` and ``interval`` the analyze pass goes through the disk feature cache when it is enabled."""
    key = _digest(df)
    ch = _MEMO.get(key)
    if ch is None:
        ch = _MEMO[key] = from_lux(df, features.lux(df, chart_config(), symbol, interval))
        if len(_MEMO) > MEMO_SIZE:
            _MEMO.popitem(last=False)
    else:
        _MEMO.move_to_end(key)
    return ch


def close_index(src_t: np.ndarray, src_ms: int, t: np.ndarray, tf_ms: int) -> np.ndarray:
    """Per bar of ``t`` (``tf_ms`` bars): index of the last ``src_t`` bar closed by that bar's close, -1 if none."""
    return np.searchsorted(np.asarray(src_t, dtype=np.int64) + src_ms, np.asarray(t, dtype=np.int64) + tf_ms,
                           side="right") - 1
