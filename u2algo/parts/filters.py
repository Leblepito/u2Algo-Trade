"""Filter parts. ``bias_1d``: the 1d swing-pivot close-cross trend (Pine f_swingTrend, legacy ``swing_trend``).
``min_risk``: ``filters.min_risk_pct`` — a setup whose stop is closer to its limit than ``min_risk_pct`` % of the
limit does not arm (``RISK_LT_MIN``); limit and stop are both fixed on the closed arming bar (``u2algo.engine.core``).
``off_session``: ``filters.session_utc`` — a resting limit reached on an entry bar whose open hour (UTC) lies outside
[start_h, end_h) is cancelled instead of filled (``OFF_SESSION``); it reads only the bar's open time, a clock fact known
before the bar opens.
"""
from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd

from u2algo.legacy.ict_sweep_eval import swing_trend
from u2algo.recipe import SessionUtc
from u2algo.timeframes import TF_MS

RISK_LT_MIN = "RISK_LT_MIN"
OFF_SESSION = "OFF_SESSION"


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


def off_session(win: Optional[SessionUtc], t: int) -> Optional[str]:
    """``OFF_SESSION`` when ``win`` is set and the entry bar opening at ``t`` (ms UTC) has its hour
    (t // 1 h) % 24 — the ``Trade.hour_utc`` of a fill on it — outside [win.start_h, win.end_h), else None (fills)."""
    if win is None:
        return None
    return None if win.start_h <= (int(t) // TF_MS["1h"]) % 24 < win.end_h else OFF_SESSION
