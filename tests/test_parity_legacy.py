import math
from pathlib import Path
import pandas as pd
from scripts import parity_legacy as P

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
END = 1794096000000                                       # 2026-11-08: end of every legacy cache file name


def test_window_is_legacy_main_on_the_report_day():
    assert (P.LEGACY_START, P.LEGACY_END) == (1762992000000, END)          # 2025-11-13 -> 2026-11-08


def test_bounds_equal_the_legacy_cache_file_ranges():
    # C:/tmp/ict_cache/{SYM}_{iv}_{start}_{end}.csv were written by the legacy main() fetches
    assert P.legacy_bounds("wick_4h") == {"15m": (1762128000000, END), "4h": (1757808000000, END),
                                          "1d": (1745712000000, END)}
    assert P.legacy_bounds("sweep_1h") == {"15m": (1762128000000, END), "1h": (1757808000000, END),
                                           "1d": (1745712000000, END)}
    for r in ("pin_fvg_touch", "pin_fvg_ce"):
        assert P.legacy_bounds(r) == {"1h": (1757808000000, END), "15m": (1762128000000, END),
                                      "5m": (1762128000000, END)}


def test_check_needs_exact_n_and_averages_within_tolerance():
    s = {"n": 70, "avg_r": 0.1349, "net_avg_r": -0.0889}
    assert P.check(s, (70, 0.130, -0.089)) == (True, [])
    ok, bad = P.check({**s, "n": 69}, (70, 0.130, -0.089))
    assert not ok and any(b.startswith("n 69") for b in bad)
    ok, bad = P.check({**s, "avg_r": 0.1351}, (70, 0.130, -0.089))
    assert not ok and any(b.startswith("avg_r") for b in bad)
    ok, bad = P.check({**s, "net_avg_r": math.nan}, (70, 0.130, -0.089))
    assert not ok and any(b.startswith("net_avg_r") for b in bad)


def test_engine_and_legacy_runners_agree_on_the_fixture_slice():
    frames = {iv: pd.read_parquet(DATA / f"SOLUSDT_{iv}.parquet") for iv in ("15m", "1h", "1d")}
    got = [P.as_golden(t) for t in P.engine_trades("sweep_1h", "SOLUSDT", frames)]
    assert got and got == P.legacy_trades("sweep_1h", "SOLUSDT", frames)
