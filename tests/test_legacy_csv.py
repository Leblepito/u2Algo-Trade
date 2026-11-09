from pathlib import Path

import pytest
from u2algo.data.legacy_csv import load_legacy

CSV = "t,open,high,low,close\n1757808000000,1.0,2.0,0.5,1.5\n1757811600000,1.5,2.5,1.0,2.0\n"
LEGACY_CACHE = Path("C:/tmp/ict_cache")
# Task 2 golden slices (plan A): 5m/15m 2026-03-01 (or 2025-12-01 if widened) -> 2026-07-01,
# 1h/4h 2026-01-01 -> 2026-07-01, 1d 2025-06-01 -> 2026-07-01.
GOLDEN_SLICES = {
    "5m": (1_764_547_200_000, 1_782_864_000_000),
    "15m": (1_764_547_200_000, 1_782_864_000_000),
    "1h": (1_767_225_600_000, 1_782_864_000_000),
    "4h": (1_767_225_600_000, 1_782_864_000_000),
    "1d": (1_748_736_000_000, 1_782_864_000_000),
}


def _csv(ts, close):
    return "t,open,high,low,close\n" + "".join(f"{t},1.0,2.0,0.5,{close}\n" for t in ts)


def test_load_legacy_reads_single_matching_csv(tmp_path):
    (tmp_path / "BTCUSDT_1h_1757808000000_1794096000000.csv").write_text(CSV)
    (tmp_path / "BTCUSDT_4h_1757808000000_1794096000000.csv").write_text(CSV)   # other interval: ignored
    df = load_legacy(tmp_path, "BTCUSDT", "1h")
    assert df.index.name == "t" and df.index.dtype == "int64"
    assert list(df.index) == [1757808000000, 1757811600000]
    assert list(df.columns) == ["open", "high", "low", "close"]
    assert all(df[c].dtype == "float64" for c in df.columns)


def test_load_legacy_missing_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_legacy(tmp_path, "BTCUSDT", "1h")


def test_load_legacy_ambiguous_raises(tmp_path):
    (tmp_path / "BTCUSDT_5m_1_2.csv").write_text(CSV)
    (tmp_path / "BTCUSDT_5m_3_4.csv").write_text(CSV)
    (tmp_path / "BTCUSDT_15m_1_2.csv").write_text(CSV)   # must not be matched by the 5m pattern
    with pytest.raises(ValueError):
        load_legacy(tmp_path, "BTCUSDT", "5m")


def _two_fetch_ranges(tmp_path):
    # Legacy cache layout: one file per fetch range [start, end). Like SOLUSDT in C:/tmp/ict_cache, a later,
    # shorter run left a second file whose range starts after the long one's.
    (tmp_path / "SOLUSDT_15m_1000_9000.csv").write_text(_csv(range(1000, 9000, 1000), 1.5))
    (tmp_path / "SOLUSDT_15m_6000_9000.csv").write_text(_csv(range(6000, 9000, 1000), 9.9))
    (tmp_path / "SOLUSDT_5m_1000_9000.csv").write_text(_csv(range(1000, 9000, 1000), 7.7))   # other interval


def test_load_legacy_bounds_select_the_file_covering_the_range(tmp_path):
    _two_fetch_ranges(tmp_path)
    df = load_legacy(tmp_path, "SOLUSDT", "15m", start_ms=2000, end_ms=7000)
    assert df.index.name == "t" and df.index.dtype == "int64"
    assert list(df.index) == [2000, 3000, 4000, 5000, 6000]          # sliced to [start_ms, end_ms)
    assert (df["close"] == 1.5).all()                                 # read from the long file
    assert list(df.columns) == ["open", "high", "low", "close"]
    assert all(df[c].dtype == "float64" for c in df.columns)


def test_load_legacy_bounds_use_the_filename_range_inclusive_start_exclusive_end(tmp_path):
    _two_fetch_ranges(tmp_path)
    df = load_legacy(tmp_path, "SOLUSDT", "15m", start_ms=1000, end_ms=9000)
    assert list(df.index) == list(range(1000, 9000, 1000)) and (df["close"] == 1.5).all()


@pytest.mark.parametrize("bounds", [(500, 3000), (2000, 9500)])
def test_load_legacy_bounds_without_covering_file_raise(tmp_path, bounds):
    _two_fetch_ranges(tmp_path)
    with pytest.raises(FileNotFoundError):
        load_legacy(tmp_path, "SOLUSDT", "15m", start_ms=bounds[0], end_ms=bounds[1])


def test_load_legacy_bounds_with_several_covering_files_raise(tmp_path):
    _two_fetch_ranges(tmp_path)
    with pytest.raises(ValueError):
        load_legacy(tmp_path, "SOLUSDT", "15m", start_ms=6000, end_ms=8000)


def test_load_legacy_bounds_ignore_names_without_a_numeric_range(tmp_path):
    _two_fetch_ranges(tmp_path)
    (tmp_path / "SOLUSDT_15m_backup.csv").write_text(_csv([2000], 3.3))
    df = load_legacy(tmp_path, "SOLUSDT", "15m", start_ms=2000, end_ms=3000)
    assert list(df.index) == [2000] and df["close"].iloc[0] == 1.5


@pytest.mark.parametrize("kwargs", [{"start_ms": 2000}, {"end_ms": 7000}])
def test_load_legacy_bounds_must_be_given_together(tmp_path, kwargs):
    _two_fetch_ranges(tmp_path)
    with pytest.raises(TypeError):
        load_legacy(tmp_path, "SOLUSDT", "15m", **kwargs)


@pytest.mark.slow
@pytest.mark.skipif(not LEGACY_CACHE.is_dir(), reason="legacy CSV cache C:/tmp/ict_cache not present")
@pytest.mark.parametrize("interval", list(GOLDEN_SLICES))
@pytest.mark.parametrize("symbol", ["SOLUSDT", "XRPUSDT"])
def test_load_legacy_real_cache_resolves_task2_golden_slices(symbol, interval):
    start_ms, end_ms = GOLDEN_SLICES[interval]
    df = load_legacy(LEGACY_CACHE, symbol, interval, start_ms=start_ms, end_ms=end_ms)
    assert len(df) > 0 and df.index.is_unique and df.index.is_monotonic_increasing
    assert df.index[0] == start_ms and df.index[-1] < end_ms
