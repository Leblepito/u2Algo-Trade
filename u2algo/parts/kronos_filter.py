"""Filter part ``kronos``: the Kronos direction filter, checked when a setup arms (``u2algo.engine.core``).

At arm time — the close of entry bar i, ``t[i] + entry_ms`` — the context is the last ``lookback`` bars of the filter's
``tf`` closed by then (OHLCV + open times). The forecaster (``u2algo.kronos.predictor``) predicts the mean close
``pred_len`` bars after the last context bar; ``move = (pred − last close) / last close · 100``. The setup passes iff
``sign(move) == dir`` and ``|move| >= min_move_pct``, else ``KRONOS_VETO``. Fewer than ``lookback`` closed bars:
``KRONOS_NA`` (no forecast, the setup does not arm).

Before ``FORECAST_FROM_MS`` (the Kronos search split start, 2025-09-01, minus the spec §2.1 warm-up of 10 days) the
model is never asked and the setup does not arm (``KRONOS_EARLY``): every split drops the trades of such a setup, and
those bars may be in Kronos' training data (spec §2.1). The warm-up outlasts a recipe's expiry + max hold (24 h + 36 h
in the ported recipes): limits armed and positions opened before it end before the split starts, as with the warm-up
of every split; on the test fixtures the scored trades equal those of a run that forecasts every setup."""
from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd

from u2algo.kronos.predictor import Forecaster
from u2algo.recipe import Kronos
from u2algo.research.splits import KRONOS_SPLITS
from u2algo.timeframes import TF_MS

VETO, NA, EARLY = "KRONOS_VETO", "KRONOS_NA", "KRONOS_EARLY"
WARMUP_MS = 10 * 86_400_000                                    # spec §2.1: >= 10 days of warm-up before a split
FORECAST_FROM_MS = KRONOS_SPLITS["search"][0] - WARMUP_MS      # 2025-08-22 00:00 UTC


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
        if at_ms < FORECAST_FROM_MS:
            return EARLY
        c = self.cfg
        ctx = context(self.df, c.tf, at_ms, c.lookback)
        if ctx is None:
            return NA
        last = float(ctx["close"].iloc[-1])
        move = (self.forecaster.predict_close(self.symbol, c.tf, ctx, c.pred_len, c.sample_count, c.seed) - last) \
            / last * 100.0
        return None if np.sign(move) == d and abs(move) >= c.min_move_pct else VETO
