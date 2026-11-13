"""Binance USD-M public klines with a monthly parquet cache.

Cache layout: ``cache_root / SYMBOL / interval / "YYYY-MM.parquet"`` — index ``t`` (int64 open time, ms),
float64 columns ``open, high, low, close, volume``. A month file is written only once the whole month is in the
past; existing month files are read as-is and never rewritten. The current month is fetched whole on a process's
first call and then incrementally (only the bars after the last closed one it holds; ``_current_month``).
No credentials: ``https://fapi.binance.com/fapi/v1/klines``.
"""
from __future__ import annotations

import http.client
import json
import os
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from u2algo.timeframes import tf_ms

DEFAULT_CACHE = Path(os.environ.get("U2ALGO_CACHE", "data/cache"))
BASE_URL = "https://fapi.binance.com/fapi/v1/klines"
COLUMNS = ["open", "high", "low", "close", "volume"]
PAGE_LIMIT = 1500
PAGE_SLEEP_S = 0.12
RETRY_SLEEPS_S = (1, 2, 4, 8, 16)


def _http_get_json(url: str):
    """GET + JSON decode; retries 5x (sleep 1, 2, 4, 8, 16 s) on network errors (incl. dropped
    connections and truncated bodies), HTTP 429 and 5xx."""
    for attempt in range(len(RETRY_SLEEPS_S) + 1):
        try:
            with urllib.request.urlopen(url, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:            # subclass of URLError: retry only 429 / 5xx
            if (e.code != 429 and e.code < 500) or attempt == len(RETRY_SLEEPS_S):
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException, json.JSONDecodeError):
            if attempt == len(RETRY_SLEEPS_S):
                raise
        time.sleep(RETRY_SLEEPS_S[attempt])


def _now_ms() -> int:
    return int(time.time() * 1000)


def _month_start(year: int, month: int) -> int:
    return int(datetime(year, month, 1, tzinfo=timezone.utc).timestamp() * 1000)


def _month_bounds(key: str) -> tuple[int, int]:
    """[start, end) of month ``"YYYY-MM"`` in ms (UTC)."""
    y, m = int(key[:4]), int(key[5:7])
    return _month_start(y, m), _month_start(y + m // 12, m % 12 + 1)


def month_keys(start_ms: int, end_ms: int) -> list[str]:
    """``"YYYY-MM"`` of every UTC month intersecting [start_ms, end_ms)."""
    if end_ms <= start_ms:
        return []
    first = datetime.fromtimestamp(start_ms / 1000, tz=timezone.utc)
    last = datetime.fromtimestamp((end_ms - 1) / 1000, tz=timezone.utc)
    keys, y, m = [], first.year, first.month
    while (y, m) <= (last.year, last.month):
        keys.append(f"{y:04d}-{m:02d}")
        y, m = y + m // 12, m % 12 + 1
    return keys


def _frame(rows: list) -> pd.DataFrame:
    """Binance kline rows -> canonical frame (index ``t`` int64, float64 OHLCV)."""
    idx = pd.Index([int(r[0]) for r in rows], dtype="int64", name="t")
    data = {c: [float(r[k]) for r in rows] for k, c in enumerate(COLUMNS, start=1)}
    return pd.DataFrame(data, index=idx, columns=COLUMNS, dtype="float64")


def _fetch_month(symbol: str, interval: str, month_start: int, month_end: int, now: int,
                 limit: int = PAGE_LIMIT) -> pd.DataFrame:
    """All bars with open time in [month_start, month_end) that were closed at ``now`` — a clock snapshot taken BEFORE
    the first request, so a bar whose close falls while pages are in flight is dropped (never a partial snapshot).
    ``limit``: bars per page (Binance weighs a request by it: < 100 costs 1, > 1000 costs 10)."""
    step = tf_ms(interval)
    rows: list = []
    t = month_start
    while t < month_end:
        url = (f"{BASE_URL}?symbol={symbol}&interval={interval}"
               f"&startTime={t}&endTime={month_end - 1}&limit={limit}")
        page = _http_get_json(url)
        if not page:
            break
        rows += page
        nxt = int(page[-1][0]) + step
        if nxt <= t:                             # no progress (server ignored startTime): stop paging
            break
        t = nxt
        if t > now:                              # no bar opens after the clock snapshot: nothing left to page
            break
        if t < month_end:                        # sleep only between pages, not after the month's last one
            time.sleep(PAGE_SLEEP_S)
    return _frame([r for r in rows if month_start <= int(r[0]) < month_end and int(r[6]) < now])


_TAIL: dict[tuple[str, str, str], pd.DataFrame] = {}       # (symbol, interval, "YYYY-MM") -> closed bars so far


def _current_month(symbol: str, interval: str, key: str, m_start: int, m_end: int, now: int) -> pd.DataFrame:
    """The closed bars of the current month: the whole month on a process's first call, then only the bars after the
    last one it holds, fetched with a limit that keeps the request at weight 1 when few bars are new (the runners
    wake every few minutes on the IP the live bots share). Closed bars never change, so the kept ones are reused."""
    step = tf_ms(interval)
    have = _TAIL.get((symbol, interval, key))
    if have is None or have.empty:
        df = _fetch_month(symbol, interval, m_start, m_end, now)
    else:
        start = int(have.index[-1]) + step
        need = max(1, (now - start) // step + 2)
        new = _fetch_month(symbol, interval, start, m_end, now, limit=int(min(PAGE_LIMIT, need)))
        df = pd.concat([have, new])
        df = df[~df.index.duplicated(keep="last")].sort_index()
    _TAIL[(symbol, interval, key)] = df
    return df


def _write_atomic(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")   # PID 1 in every container
    df.to_parquet(tmp)
    os.replace(tmp, path)


def load(symbol: str, interval: str, start_ms: int, end_ms: int,
         cache_root: Path = DEFAULT_CACHE, fetch: bool = True) -> pd.DataFrame:
    """Closed bars with open time in [start_ms, end_ms), ascending and unique.

    Per month: an existing cache file is read (never refetched or rewritten); otherwise, if ``fetch``, the month is
    downloaded and cached only when it lies wholly in the past; if not ``fetch``, a missing month is skipped.
    """
    tf_ms(interval)                                        # validate before any I/O
    root = Path(cache_root) / symbol / interval
    parts = []
    for key in month_keys(start_ms, end_ms):
        path = root / f"{key}.parquet"
        if path.exists():
            parts.append(pd.read_parquet(path))
            continue
        if not fetch:
            continue
        m_start, m_end = _month_bounds(key)
        now = _now_ms()                                    # one snapshot: closed-bar filter + cache decision
        if m_end <= now:
            df = _fetch_month(symbol, interval, m_start, m_end, now)
            _write_atomic(df, path)
            _TAIL.pop((symbol, interval, key), None)
        else:
            df = _current_month(symbol, interval, key, m_start, m_end, now)
        parts.append(df)
    out = (pd.concat(parts) if parts else _frame([]))[COLUMNS].astype("float64")
    out.index = out.index.astype("int64").rename("t")
    out = out[~out.index.duplicated(keep="last")].sort_index()
    return out[(out.index >= start_ms) & (out.index < end_ms)]
