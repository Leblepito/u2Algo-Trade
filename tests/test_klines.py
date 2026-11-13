import json
from pathlib import Path
import pandas as pd
import pytest
from u2algo.data import klines as K

DAY = 86_400_000
T0 = 1_672_531_200_000          # 2023-01-01 00:00 UTC


def _rows(start, n, step):
    # Binance kline row: [open_t, o, h, l, c, v, close_t, ...]
    return [[start + k * step, "1", "2", "0.5", "1.5", "10", start + (k + 1) * step - 1] for k in range(n)]


def test_month_keys():
    assert K.month_keys(T0, T0 + 40 * DAY) == ["2023-01", "2023-02"]


def test_load_fetches_pages_and_caches(tmp_path, monkeypatch):
    calls = []

    def fake_get(url):
        calls.append(url)
        start = int(url.split("startTime=")[1].split("&")[0])
        end = int(url.split("endTime=")[1].split("&")[0])
        n = min(1500, (end + 1 - start) // DAY)
        return _rows(start, n, DAY)

    monkeypatch.setattr(K, "_http_get_json", fake_get)
    monkeypatch.setattr(K, "_now_ms", lambda: T0 + 400 * DAY)
    df = K.load("BTCUSDT", "1d", T0, T0 + 59 * DAY, cache_root=tmp_path)
    assert list(df.columns) == ["open", "high", "low", "close", "volume"]
    assert df.index.name == "t" and df.index[0] == T0 and len(df) == 59
    assert (tmp_path / "BTCUSDT" / "1d" / "2023-01.parquet").exists()
    n_calls = len(calls)
    df2 = K.load("BTCUSDT", "1d", T0, T0 + 59 * DAY, cache_root=tmp_path, fetch=False)
    assert len(calls) == n_calls and df2.equals(df)


def test_load_drops_unclosed_bars(tmp_path, monkeypatch):
    monkeypatch.setattr(K, "_http_get_json", lambda url: _rows(T0, 3, DAY))
    monkeypatch.setattr(K, "_now_ms", lambda: T0 + 2 * DAY + 5)      # 3rd bar still open
    df = K.load("BTCUSDT", "1d", T0, T0 + 3 * DAY, cache_root=tmp_path)
    assert len(df) == 2
    assert not (tmp_path / "BTCUSDT" / "1d" / "2023-01.parquet").exists()   # current month never cached


# --- additional coverage (not in the plan text) -------------------------------------------------

def _month_frame(start, n, step):
    # Same layout the background downloader writes: index 't' int64, float OHLCV.
    import numpy as np
    idx = pd.Index(np.arange(n, dtype=np.int64) * step + start, name="t")
    return pd.DataFrame({k: np.full(n, v) for k, v in
                         (("open", 1.0), ("high", 2.0), ("low", 0.5), ("close", 1.5), ("volume", 10.0))}, index=idx)


def test_load_reads_existing_month_file_without_fetching(tmp_path, monkeypatch):
    p = tmp_path / "ETHUSDT" / "1d" / "2023-01.parquet"
    p.parent.mkdir(parents=True)
    _month_frame(T0, 31, DAY).to_parquet(p)

    def boom(url):
        raise AssertionError("must not fetch a cached month")

    monkeypatch.setattr(K, "_http_get_json", boom)
    monkeypatch.setattr(K, "_now_ms", lambda: T0 + 400 * DAY)
    df = K.load("ETHUSDT", "1d", T0 + 5 * DAY, T0 + 10 * DAY, cache_root=tmp_path, fetch=True)
    assert list(df.index) == [T0 + k * DAY for k in range(5, 10)]
    assert df.index.dtype == "int64" and all(df[c].dtype == "float64" for c in df.columns)


def test_load_without_fetch_skips_missing_months(tmp_path, monkeypatch):
    monkeypatch.setattr(K, "_http_get_json", lambda url: pytest.fail("no fetch allowed"))
    df = K.load("BTCUSDT", "1d", T0, T0 + 59 * DAY, cache_root=tmp_path, fetch=False)
    assert df.empty and df.index.name == "t" and list(df.columns) == ["open", "high", "low", "close", "volume"]


def test_load_pages_within_a_month(tmp_path, monkeypatch):
    step = 900_000                                   # 15m: January = 2976 bars -> 2 pages of <= 1500
    calls = []

    def fake_get(url):
        calls.append(url)
        start = int(url.split("startTime=")[1].split("&")[0])
        end = int(url.split("endTime=")[1].split("&")[0])
        return _rows(start, min(1500, (end + 1 - start) // step), step)

    monkeypatch.setattr(K, "_http_get_json", fake_get)
    monkeypatch.setattr(K, "_now_ms", lambda: T0 + 400 * DAY)
    df = K.load("BTCUSDT", "15m", T0, T0 + 31 * DAY, cache_root=tmp_path)
    assert len(calls) == 2 and f"startTime={T0 + 1500 * step}&" in calls[1]
    assert len(df) == 2976 and df.index.is_unique and df.index.is_monotonic_increasing


def test_load_keeps_paging_when_server_caps_pages_below_limit(tmp_path, monkeypatch):
    # A server honouring startTime/endTime but capping pages at 1000 rows (< limit=1500) must not truncate the
    # month: paging advances by last open + TF until month_end, and the cached past month is complete.
    step, cap = 900_000, 1000                        # 15m: January = 2976 bars -> 1000 + 1000 + 976
    calls, sleeps = [], []

    def fake_get(url):
        calls.append(url)
        start = int(url.split("startTime=")[1].split("&")[0])
        end = int(url.split("endTime=")[1].split("&")[0])
        return _rows(start, min(cap, (end + 1 - start) // step), step)

    monkeypatch.setattr(K, "_http_get_json", fake_get)
    monkeypatch.setattr(K, "_now_ms", lambda: T0 + 400 * DAY)
    monkeypatch.setattr(K.time, "sleep", sleeps.append)
    df = K.load("BTCUSDT", "15m", T0, T0 + 31 * DAY, cache_root=tmp_path)
    assert [int(u.split("startTime=")[1].split("&")[0]) for u in calls] == [T0, T0 + cap * step, T0 + 2 * cap * step]
    assert sleeps == [K.PAGE_SLEEP_S] * 2            # between pages only, none after the last
    assert len(df) == 2976 and df.index.is_unique and df.index.is_monotonic_increasing
    assert len(pd.read_parquet(tmp_path / "BTCUSDT" / "15m" / "2023-01.parquet")) == 2976


def test_http_get_json_retries_on_429_and_5xx_then_succeeds(monkeypatch):
    import io
    import urllib.error
    sleeps, codes = [], [429, 503]

    def fake_urlopen(url, timeout):
        if codes:
            raise urllib.error.HTTPError(url, codes.pop(0), "err", None, None)
        return io.BytesIO(b"[[1, 2]]")

    monkeypatch.setattr(K.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(K.time, "sleep", sleeps.append)
    assert K._http_get_json("http://x") == [[1, 2]]
    assert sleeps == [1, 2]


def test_http_get_json_gives_up_after_five_retries(monkeypatch):
    import urllib.error
    sleeps = []

    def fake_urlopen(url, timeout):
        raise urllib.error.URLError("down")

    monkeypatch.setattr(K.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(K.time, "sleep", sleeps.append)
    with pytest.raises(urllib.error.URLError):
        K._http_get_json("http://x")
    assert sleeps == [1, 2, 4, 8, 16]


def test_http_get_json_does_not_retry_client_errors(monkeypatch):
    import urllib.error
    sleeps = []

    def fake_urlopen(url, timeout):
        raise urllib.error.HTTPError(url, 400, "bad request", None, None)

    monkeypatch.setattr(K.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(K.time, "sleep", sleeps.append)
    with pytest.raises(urllib.error.HTTPError):
        K._http_get_json("http://x")
    assert sleeps == []


def test_bar_closing_while_pages_in_flight_is_dropped_and_month_not_cached(tmp_path, monkeypatch):
    # clock starts 0.5 s before the Jan-31 close and advances 1 s per request: the last bar's snapshot is partial
    clock = {"now": T0 + 31 * DAY - 500}

    def fake_get(url):
        clock["now"] += 1000
        start = int(url.split("startTime=")[1].split("&")[0])
        end = int(url.split("endTime=")[1].split("&")[0])
        n = min(1500, (end + 1 - start) // DAY)
        return _rows(start, n, DAY)

    monkeypatch.setattr(K, "_http_get_json", fake_get)
    monkeypatch.setattr(K, "_now_ms", lambda: clock["now"])
    monkeypatch.setattr(K.time, "sleep", lambda s: None)
    df = K.load("BTCUSDT", "1d", T0, T0 + 31 * DAY, cache_root=tmp_path)
    assert len(df) == 30                                   # Jan-31 bar was still open when the fetch started
    assert not (tmp_path / "BTCUSDT" / "1d" / "2023-01.parquet").exists()


def test_http_get_json_retries_dropped_connection(monkeypatch):
    import http.client
    calls = {"n": 0}

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, *a):
            return b"[]"

    def fake_urlopen(url, timeout):
        calls["n"] += 1
        if calls["n"] == 1:
            raise http.client.RemoteDisconnected("gone")
        return Resp()

    monkeypatch.setattr(K.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(K.time, "sleep", lambda s: None)
    assert K._http_get_json("http://x") == [] and calls["n"] == 2


def test_two_writers_of_one_month_never_share_a_temp_file(tmp_path, monkeypatch):
    # python is PID 1 in every container and the containers share the cache volume: the pid alone tells no writer apart
    seen, real = [], pd.DataFrame.to_parquet

    def to_parquet(self, path, *args, **kw):
        seen.append(Path(path))
        return real(self, path, *args, **kw)
    monkeypatch.setattr(pd.DataFrame, "to_parquet", to_parquet)
    monkeypatch.setattr(K.os, "getpid", lambda: 1)
    target = tmp_path / "BTCUSDT" / "1d" / "2023-01.parquet"
    for _ in range(2):
        K._write_atomic(pd.DataFrame({"open": [1.0]}), target)
    assert len(seen) == 2 and seen[0] != seen[1]
    assert all(t.parent == target.parent and t.name.startswith(target.name) and t.name.endswith(".tmp") for t in seen)
    assert target.exists() and not list(target.parent.glob("*.tmp"))


def test_current_month_is_fetched_incrementally_with_a_small_limit(tmp_path, monkeypatch):
    """docs/superpowers/specs/2026-11-13-forward-kronos-ab-design.md: 60 runner wakes an hour on 30 symbols would
    re-download whole current months at weight 10 a page from the VPS IP the live bots share. After the first call a
    process fetches only the bars after its last closed one, with a limit small enough for weight 1."""
    H = 3_600_000
    K._TAIL.clear()
    calls = []

    def fake_get(url):
        calls.append(url)
        start = int(url.split("startTime=")[1].split("&")[0])
        end = int(url.split("endTime=")[1].split("&")[0])
        limit = int(url.split("limit=")[1].split("&")[0])
        n = min(limit, (end + 1 - start) // H)
        return _rows(start, n, H)

    now = {"t": T0 + 100 * H + 5}                                  # 100 closed 1h bars, the 101st open
    monkeypatch.setattr(K, "_http_get_json", fake_get)
    monkeypatch.setattr(K, "_now_ms", lambda: now["t"])
    a = K.load("BTCUSDT", "1h", T0, T0 + 200 * H, cache_root=tmp_path)
    assert len(a) == 100 and a.index[-1] == T0 + 99 * H
    first = len(calls)
    now["t"] = T0 + 103 * H + 5                                    # three more bars closed
    b = K.load("BTCUSDT", "1h", T0, T0 + 200 * H, cache_root=tmp_path)
    assert len(b) == 103 and b.index[-1] == T0 + 102 * H and b.iloc[:100].equals(a)
    tail = calls[first:]
    assert len(tail) == 1 and f"startTime={T0 + 100 * H}" in tail[0]
    assert int(tail[0].split("limit=")[1].split("&")[0]) < 100   # weight 1
    assert not (tmp_path / "BTCUSDT" / "1h" / "2023-01.parquet").exists()   # current month: never written
    K._TAIL.clear()
