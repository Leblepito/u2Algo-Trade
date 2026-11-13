"""Filter parts. ``bias_1d``: the 1d swing-pivot close-cross trend (Pine f_swingTrend, legacy ``swing_trend``).
``min_risk``: ``filters.min_risk_pct`` — a setup whose stop is closer to its limit than ``min_risk_pct`` % of the
limit does not arm (``RISK_LT_MIN``); limit and stop are both fixed on the closed arming bar (``u2algo.engine.core``).
``max_risk``: ``filters.max_risk_pct``, its mirror — a setup whose stop is farther from its limit than
``max_risk_pct`` % of the limit does not arm (``RISK_GT_MAX``); the same ``risk_pct``, checked right after ``min_risk``.
``off_session``: ``filters.session_utc`` — a resting limit reached on an entry bar whose open hour (UTC) lies outside
[start_h, end_h) is cancelled instead of filled (``OFF_SESSION``); it reads only the bar's open time, a clock fact known
before the bar opens.
``vol_regime``: ``filters.atr_regime`` — a setup arms only when ``regime_ratio`` of the last ``tf`` bar closed by the
arming entry bar's close lies in [lo, hi]; otherwise, and fail-closed when that ratio is undefined or no ``tf`` bar has
closed, it does not arm (``VOL_REGIME``). The ratio of tf bar k reads bars 0 .. k only (the RMA runs forward, the median
window ends at k - 1).
"""
from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd

from u2algo.legacy.ict_sweep_eval import swing_trend
from u2algo.recipe import AtrRegime, SessionUtc
from u2algo.smc.luxalgo import _rma_atr
from u2algo.timeframes import TF_MS

RISK_LT_MIN = "RISK_LT_MIN"
RISK_GT_MAX = "RISK_GT_MAX"
OFF_SESSION = "OFF_SESSION"
VOL_REGIME = "VOL_REGIME"


def bias_1d(d1: pd.DataFrame, length: int, t: np.ndarray) -> np.ndarray:
    """Per entry bar (open times ``t``): the bias after the last 1d bar closed by the bar's open (0 = undefined).

    Equals legacy ``swing_trend(d1)[day containing t]`` (that element is the bias *before* the current day's update)
    on gap-free daily data, but reads only closed days, so it does not change when the current day is cut off."""
    if len(d1) == 0:
        return np.zeros(len(t), dtype=int)
    after = swing_trend(pd.concat([d1, d1.iloc[[-1]]]), length)[1:]     # element k: bias after day k's update
    k = np.searchsorted(d1.index.to_numpy(dtype=np.int64) + TF_MS["1d"], t, side="right") - 1
    return np.where(k >= 0, after[np.clip(k, 0, None)], 0)


def risk_pct(px: float, stop: float) -> float:
    """The stop distance in % of the limit ``px``: |px - stop| * 100 / px (the ``losses`` risk_pct)."""
    return abs(px - stop) * 100 / px


def min_risk(min_pct: Optional[float], px: float, stop: float) -> Optional[str]:
    """``RISK_LT_MIN`` when ``min_pct`` is set and ``risk_pct(px, stop)`` is strictly below it, else None (arms)."""
    return RISK_LT_MIN if min_pct is not None and risk_pct(px, stop) < min_pct else None


def max_risk(max_pct: Optional[float], px: float, stop: float) -> Optional[str]:
    """``RISK_GT_MAX`` when ``max_pct`` is set and ``risk_pct(px, stop)`` is strictly above it, else None (arms)."""
    return RISK_GT_MAX if max_pct is not None and risk_pct(px, stop) > max_pct else None


def off_session(win: Optional[SessionUtc], t: int) -> Optional[str]:
    """``OFF_SESSION`` when ``win`` is set and the entry bar opening at ``t`` (ms UTC) has its hour
    (t // 1 h) % 24 — the ``Trade.hour_utc`` of a fill on it — outside [win.start_h, win.end_h), else None (fills)."""
    if win is None:
        return None
    return None if win.start_h <= (int(t) // TF_MS["1h"]) % 24 < win.end_h else OFF_SESSION


def atr_ratio(atr: np.ndarray, median_len: int) -> np.ndarray:
    """Per bar k: atr[k] / median(atr[k - median_len .. k - 1]) — the median of the median_len bars before k, without
    k itself; NaN when k < median_len, atr[k] or any window value is NaN, or the median is <= 0."""
    atr = np.asarray(atr, dtype=float)
    med = pd.Series(atr).rolling(median_len).median().shift(1).to_numpy()   # min_periods = window: a NaN gives NaN
    out = np.full(len(atr), np.nan)
    ok = med > 0                                                            # NaN compares False
    out[ok] = atr[ok] / med[ok]
    return out


def regime_ratio(df: pd.DataFrame, length: int, median_len: int) -> np.ndarray:
    """``atr_ratio`` per bar of ``df`` of its RMA true-range ATR(length) (``u2algo.smc.luxalgo._rma_atr``, first
    length - 1 values NaN)."""
    if len(df) == 0:
        return np.full(0, np.nan)
    h, l, c = (df[k].to_numpy(dtype=float) for k in ("high", "low", "close"))
    return atr_ratio(_rma_atr(h, l, c, length), median_len)


def vol_regime(cfg: Optional[AtrRegime], ratio: np.ndarray, tf_close: np.ndarray, t_close: int) -> Optional[str]:
    """``VOL_REGIME`` when ``cfg`` is set and the ``ratio`` of the last tf bar closed by ``t_close`` (``tf_close``: the
    tf bars' close times, open + TF_MS[tf], ascending) lies outside [cfg.lo, cfg.hi], is NaN, or no tf bar has closed
    by then; else None (arms)."""
    if cfg is None:
        return None
    k = int(np.searchsorted(tf_close, t_close, side="right")) - 1
    return None if k >= 0 and cfg.lo <= ratio[k] <= cfg.hi else VOL_REGIME
