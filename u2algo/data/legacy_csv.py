"""Reader for the legacy efloud-bot CSV kline cache (e.g. ``C:/tmp/ict_cache``) — parity checks only.

Files are named ``{symbol}_{interval}_{start_ms}_{end_ms}.csv`` with header ``t,open,high,low,close``.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

COLUMNS = ["open", "high", "low", "close"]


def load_legacy(cache_dir: Path, symbol: str, interval: str) -> pd.DataFrame:
    """The single ``{symbol}_{interval}_*.csv`` in ``cache_dir`` as index ``t`` (int64) + float OHLC.

    Raises FileNotFoundError if no file matches, ValueError if more than one does.
    """
    matches = sorted(Path(cache_dir).glob(f"{symbol}_{interval}_*.csv"))
    if not matches:
        raise FileNotFoundError(f"no {symbol}_{interval}_*.csv in {cache_dir}")
    if len(matches) > 1:
        raise ValueError(f"ambiguous legacy cache for {symbol} {interval}: {[p.name for p in matches]}")
    df = pd.read_csv(matches[0], index_col=0)[COLUMNS].astype("float64")
    df.index = df.index.astype("int64").rename("t")
    return df
