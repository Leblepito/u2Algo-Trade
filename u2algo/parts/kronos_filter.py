"""Filter part ``kronos``: the Kronos direction filter, checked when a setup arms (``u2algo.engine.core``).

At arm time — the close of entry bar i, ``t[i] + entry_ms`` — the context is the last ``lookback`` bars of the filter's
``tf`` closed by then (OHLCV + open times). The forecaster (``u2algo.kronos.predictor``) predicts the mean close
``pred_len`` bars after the last context bar; ``move = (pred − last close) / last close · 100``. The setup passes iff
``sign(move) == dir`` and ``|move| >= min_move_pct``, else ``KRONOS_VETO``. Fewer than ``lookback`` closed bars:
``KRONOS_NA`` (no forecast, the setup does not arm)."""
from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd

from u2algo.kronos.predictor import Forecaster
from u2algo.recipe import Kronos
from u2algo.timeframes import TF_MS

VETO, NA = "KRONOS_VETO", "KRONOS_NA"


def context(df: pd.DataFrame, tf: str, at_ms: int, lookback: int) -> Optional[pd.DataFrame]:
    """The last ``lookback`` bars of ``df`` (interval ``tf``) closed by ``at_ms``; None when fewer are."""
    k = int(np.searchsorted(df.index.to_numpy(dtype=np.int64) + TF_MS[tf], at_ms, side="right"))
    return df.iloc[k - lookback:k] if k >= lookback else None


class KronosFilter:
    """``filters.kronos`` of one recipe on one symbol's ``tf`` bars."""

    def __init__(self, cfg: Kronos, df: pd.DataFrame, symbol: str, forecaster: Forecaster):
        self.cfg, self.df, self.symbol, self.forecaster = cfg, df, symbol, forecaster

    def check(self, at_ms: int, d: int) -> Optional[str]:
        """None when a setup of direction ``d`` armed at ``at_ms`` passes, else its funnel key."""
        c = self.cfg
        ctx = context(self.df, c.tf, at_ms, c.lookback)
        if ctx is None:
            return NA
        last = float(ctx["close"].iloc[-1])
        move = (self.forecaster.predict_close(self.symbol, c.tf, ctx, c.pred_len, c.sample_count, c.seed) - last) \
            / last * 100.0
        return None if np.sign(move) == d and abs(move) >= c.min_move_pct else VETO
