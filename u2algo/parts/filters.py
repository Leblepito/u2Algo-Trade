"""Filter parts. ``bias_1d``: the 1d swing-pivot close-cross trend (Pine f_swingTrend, legacy ``swing_trend``)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from u2algo.legacy.ict_sweep_eval import swing_trend
from u2algo.timeframes import TF_MS


def bias_1d(d1: pd.DataFrame, length: int, t: np.ndarray) -> np.ndarray:
    """Per entry bar (open times ``t``): the bias after the last 1d bar closed by the bar's open (0 = undefined).

    Equals legacy ``swing_trend(d1)[day containing t]`` (that element is the bias *before* the current day's update)
    on gap-free daily data, but reads only closed days, so it does not change when the current day is cut off."""
    if len(d1) == 0:
        return np.zeros(len(t), dtype=int)
    after = swing_trend(pd.concat([d1, d1.iloc[[-1]]]), length)[1:]     # element k: bias after day k's update
    k = np.searchsorted(d1.index.to_numpy(dtype=np.int64) + TF_MS["1d"], t, side="right") - 1
    return np.where(k >= 0, after[np.clip(k, 0, None)], 0)
