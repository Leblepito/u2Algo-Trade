"""Reader for the legacy efloud-bot CSV kline cache (e.g. ``C:/tmp/ict_cache``) — parity checks only.

Files are named ``{symbol}_{interval}_{start_ms}_{end_ms}.csv`` (the legacy fetch range ``[start_ms, end_ms)``)
with header ``t,open,high,low,close``. Each legacy run caches its own fetch range, so one symbol/interval can
have several files (e.g. SOLUSDT: a long run plus a later, shorter one).
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

COLUMNS = ["open", "high", "low", "close"]


def _covers(path: Path, symbol: str, interval: str, start_ms: int, end_ms: int) -> bool:
    """True if the filename range ``[start, end)`` contains ``[start_ms, end_ms)``; False for unparsable names."""
    m = re.fullmatch(rf"{re.escape(symbol)}_{re.escape(interval)}_(\d+)_(\d+)\.csv", path.name)
    return m is not None and int(m[1]) <= start_ms and end_ms <= int(m[2])


def load_legacy(cache_dir: Path, symbol: str, interval: str,
                start_ms: int | None = None, end_ms: int | None = None) -> pd.DataFrame:
    """Legacy OHLC as index ``t`` (int64) + float ``open, high, low, close``.

    Without bounds: the single ``{symbol}_{interval}_*.csv`` in ``cache_dir``.
    With ``start_ms`` and ``end_ms`` (both or neither): the single file whose filename range covers
    ``[start_ms, end_ms)``, sliced to ``start_ms <= t < end_ms``.
    Raises FileNotFoundError if no file matches (covers), ValueError if more than one does.
    """
    if (start_ms is None) != (end_ms is None):
        raise TypeError("start_ms and end_ms must be given together")
    matches = sorted(Path(cache_dir).glob(f"{symbol}_{interval}_*.csv"))
    if start_ms is not None:
        matches = [p for p in matches if _covers(p, symbol, interval, start_ms, end_ms)]
    what = f"{symbol} {interval}" + ("" if start_ms is None else f" covering [{start_ms}, {end_ms})")
    if not matches:
        raise FileNotFoundError(f"no legacy cache file for {what} in {cache_dir}")
    if len(matches) > 1:
        raise ValueError(f"ambiguous legacy cache for {what}: {[p.name for p in matches]}")
    df = pd.read_csv(matches[0], index_col=0)[COLUMNS].astype("float64")
    df.index = df.index.astype("int64").rename("t")
    if start_ms is not None:
        df = df[(df.index >= start_ms) & (df.index < end_ms)]
    return df
