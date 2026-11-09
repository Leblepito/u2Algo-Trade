"""Charts: legacy ``build_chart`` (LuxAlgo SMC port + Pine pools) on any interval, memoised in-process by frame content,
and the close-time map between two intervals.

``build_chart`` is TF-agnostic (Pine chart constants — LIVE_WINDOW 750, RECENCY 168, swing 50, EQ 3 — are bar counts on
whatever chart it is given). The memo lets recipes run on the same (symbol, interval) frame share one ``analyze`` pass:
a chart is read-only for the engine, and ``analyze`` cost grows faster than linearly in bars.
"""
from __future__ import annotations

import hashlib
from collections import OrderedDict

import numpy as np
import pandas as pd

from u2algo.legacy.ict_sweep_eval import Chart, build_chart

_MEMO: "OrderedDict[str, Chart]" = OrderedDict()
MEMO_SIZE = 8


def _digest(df: pd.DataFrame) -> str:
    h = hashlib.blake2b(digest_size=20)
    h.update(df.index.to_numpy(dtype=np.int64).tobytes())
    for k in ("open", "high", "low", "close"):
        h.update(df[k].to_numpy(dtype=float).tobytes())
    return h.hexdigest()


def build(df: pd.DataFrame) -> Chart:
    """Legacy ``build_chart(df)``; the same frame content returns the same (shared, never mutated) chart."""
    key = _digest(df)
    ch = _MEMO.get(key)
    if ch is None:
        ch = _MEMO[key] = build_chart(df)
        if len(_MEMO) > MEMO_SIZE:
            _MEMO.popitem(last=False)
    else:
        _MEMO.move_to_end(key)
    return ch


def close_index(src_t: np.ndarray, src_ms: int, t: np.ndarray, tf_ms: int) -> np.ndarray:
    """Per bar of ``t`` (``tf_ms`` bars): index of the last ``src_t`` bar closed by that bar's close, -1 if none."""
    return np.searchsorted(np.asarray(src_t, dtype=np.int64) + src_ms, np.asarray(t, dtype=np.int64) + tf_ms,
                           side="right") - 1
