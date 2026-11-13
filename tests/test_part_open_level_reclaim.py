"""Part ``trigger.kind: open_level_reclaim`` (H-e3-i1-seed-2, c1-patterns: a closed trigger.tf candle wicks through a
Tier-1 institutional open and closes back; efloud_trade_agents_team.md Agent C1 '1. RECLAIM/WICK REJECTION' and Agent
S2 'TIER 1 - Institutional: MO, WO, PWO, PMO'; mpa_youtube_analysis.md 'Weekly Open (Monday 00:00 UTC)').

Schema: the kind is appended last to TRIGGER_KINDS; a new optional trigger key ``levels``: a non-empty list of distinct
tags from WO / PWO / MO, required with this kind and null with every other kind; absent = null and left out of
``recipe_hash`` (every existing recipe keeps its hash). With this kind ``wick_mult`` is optional (null = no wick rule,
else a number > 0) and wait_bars, body_max, wick_min, sweep_tf, disp_bars, sweep_vol_mult (and squeeze_breakout's
box_bars, squeeze_ratio, vol_mult) are null; swing_len stays required (> 0, read by the HTF_LIQ tp pool).

Levels of a closed trigger.tf bar k, read from the trigger.tf frame only: WO = open of the bar opening exactly at the
UTC week start containing t[k] (Monday 00:00), PWO = open of the bar opening exactly 7 d before it, MO = open of the bar
opening at 00:00 UTC on the 1st of t[k]'s UTC month; a bar missing from the frame or a NaN open leaves it undefined.
Rule on bar k: long candidates = defined L with low < L < min(open, close), short = max(open, close) < L < high; a side
passes with a candidate and, wick_mult set, its wick (min(o, c) - low / high - max(o, c)) >= wick_mult x |c - o|; short
passes -> SHORT, else long passes -> LONG. Setup in the htf_sweep shape: key = anchor_t = t[k], ext = low (long) / high
(short), level = the passing side's candidate nearest the body, reg_i = act_i = win_i = the entry bar opening at
t[k] + tf (none -> dropped, never SEEN). Funnel, per trigger.tf bar whose close lies in [t[0], t[-1] + entry TF), in
order: NO_OPEN_LEVEL, NO_DEVIATION (also a NaN o / h / l / c), NO_RECLAIM, WICK_LT_MIN; a passing bar counts nothing.

The synthetic 4h frames start Monday 2024-01-01 00:00 UTC (also the 1st of the month); the FAR bars trade 103 .. 105
and touch no level of 100 or below."""
import copy
import dataclasses
import math
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from u2algo.__main__ import main
from u2algo.engine.core import RunConfig, required_intervals, run_symbol
from u2algo.parts.trigger import (NO_DEVIATION, NO_OPEN_LEVEL, NO_RECLAIM, WICK_LT_MIN, Setup, build_setups,
                                  open_levels)
from u2algo.recipe import (OPEN_LEVELS, TRIGGER_KINDS, ZONES, Trigger, diff_recipes, load_recipe, parse_recipe,
                           recipe_hash)
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
GEN = ROOT / "recipes" / "gen"
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
KIND = "open_level_reclaim"
KEYS = (NO_OPEN_LEVEL, NO_DEVIATION, NO_RECLAIM, WICK_LT_MIN)
# `python -m u2algo validate` of every tracked recipe (git ls-files recipes) before this part existed
PINNED_HASHES = {
    "gen/e1-i1-c2-fvg-ob-1": "6257b5250826", "gen/e1-i1-c2-fvg-ob-2": "1280269ec1f5",
    "gen/e1-i1-e1-sizing-1": "418cd18c0cb2", "gen/e1-i1-e1-sizing-2": "a002af099332",
    "gen/e1-i1-s2-levels-1": "1e6e43e4edee", "gen/e1-i1-s2-levels-2": "2068b611c311",
    "gen/e1-i10-c2-fvg-ob-1": "bb260270142f", "gen/e1-i10-c2-fvg-ob-2": "4cb9ed141d1d",
    "gen/e1-i10-c3-po3-1": "150fc28b12c2", "gen/e1-i10-s2-levels-1": "17f1ac2caabd",
    "gen/e1-i10-s2-levels-2": "26cf4f86c187", "gen/e1-i2-c1-patterns-1": "e7366c9d4b6f",
    "gen/e1-i2-c1-patterns-2": "9e70df3a2882", "gen/e1-i2-comparator-1": "91285028e8f5",
    "gen/e1-i2-comparator-2": "91285028e8f5", "gen/e1-i2-e1-sizing-1": "b08932acb30f",
    "gen/e1-i2-e1-sizing-2": "39b39faeef6a", "gen/e1-i2-s2-levels-1": "75f9a3661029",
    "gen/e1-i3-comparator-3": "7fcda03c9d18", "gen/e1-i3-e1-sizing-1": "d0d81dde2b26",
    "gen/e1-i3-e1-sizing-2": "779e29e41139", "gen/e1-i3-e2-trade-mgmt-1": "65fe21c4b30d",
    "gen/e1-i3-e2-trade-mgmt-2": "1ed166e16070", "gen/e1-i3-s1-structure-1": "504890bcbd21",
    "gen/e1-i3-s1-structure-2": "eebdca1dff10", "gen/e1-i4-c2-fvg-ob-1": "481751f933ec",
    "gen/e1-i4-c2-fvg-ob-2": "355ca653411f", "gen/e1-i4-e2-trade-mgmt-1": "153e3790e1e5",
    "gen/e1-i4-e2-trade-mgmt-2": "ffa0d290b185", "gen/e1-i5-c1-patterns-1": "b469f0baeb63",
    "gen/e1-i5-c1-patterns-2": "65f345641ff0", "gen/e1-i5-comparator-1": "9d695ebed141",
    "gen/e1-i5-comparator-3": "9d695ebed141", "gen/e1-i5-e2-trade-mgmt-1": "1f04b6c7c7f3",
    "gen/e1-i5-e2-trade-mgmt-2": "5760103b9dab", "gen/e1-i6-c3-po3-1": "9497ec18d747",
    "gen/e1-i6-c3-po3-2": "0a2c53a0f777", "gen/e1-i6-comparator-3": "2d7724ee66d6",
    "gen/e1-i6-e1-sizing-1": "3935bc9bbc89", "gen/e1-i6-e1-sizing-2": "448e3ef43ee0",
    "gen/e1-i6-s3-regime-1": "97cc0c02167c", "gen/e1-i6-s3-regime-2": "de3f5dd33897",
    "gen/e1-i7-comparator-3": "d2d7b48492bf", "gen/e1-i7-e2-trade-mgmt-1": "422126d4fe6c",
    "gen/e1-i7-e2-trade-mgmt-2": "a8a3e5756aa6", "gen/e1-i7-s2-levels-1": "cef189379fff",
    "gen/e1-i7-s2-levels-2": "e8824856568a", "gen/e1-i7-s3-regime-1": "476373d801e0",
    "gen/e1-i7-s3-regime-2": "4b2b7f44675f", "gen/e1-i8-c1-patterns-1": "7e0ab77db1d1",
    "gen/e1-i8-c1-patterns-2": "549371dcb56e", "gen/e1-i8-c2-fvg-ob-1": "78aedd6ab907",
    "gen/e1-i8-comparator-1": "ad607d3c6b61", "gen/e1-i8-comparator-2": "97890a3c8c56",
    "gen/e1-i8-s2-levels-1": "0d7615a26729", "gen/e1-i8-s2-levels-2": "226ecb1daa17",
    "gen/e1-i9-c1-patterns-1": "fb3e2aebe9d5", "gen/e1-i9-c1-patterns-2": "4b7fdccf8fb1",
    "gen/e1-i9-comparator-1": "3b6d3cd24440", "gen/e1-i9-comparator-3": "bda92af9cfab",
    "gen/e1-i9-e1-sizing-1": "fd6dff4e6a62", "gen/e1-i9-e1-sizing-2": "de2ce5c14c5b",
    "gen/e1-i9-e2-trade-mgmt-1": "5c451a812a68", "gen/e1-i9-e2-trade-mgmt-2": "d2a2c4125e58",
    "gen/e2-i1-c3-po3-1": "a9d1e94cd6d9", "gen/e2-i1-c3-po3-2": "d8218be67ba0",
    "gen/e2-i1-e3-guardian-1": "5555bbdb609d", "gen/e2-i1-e3-guardian-2": "20b447761faf",
    "gen/e2-i1-s3-regime-1": "de35968eadf8", "gen/e2-i1-s3-regime-2": "55f4c65d3ced",
    "gen/e2-i10-c1-patterns-1": "6b25f991cf9c", "gen/e2-i10-c1-patterns-2": "55bd71f21a02",
    "gen/e2-i10-comparator-1": "55bd71f21a02", "gen/e2-i10-e2-trade-mgmt-1": "1acd42bf8735",
    "gen/e2-i10-e2-trade-mgmt-2": "3574755ed03b", "gen/e2-i10-s3-regime-1": "4b8c03bad458",
    "gen/e2-i10-s3-regime-2": "0ddbd2fee0b7", "gen/e2-i2-c2-fvg-ob-1": "cd73fa379134",
    "gen/e2-i2-c2-fvg-ob-2": "e9f820bfa5bb", "gen/e2-i2-comparator-3": "fe08d0a273d7",
    "gen/e2-i2-e1-sizing-1": "a8c5f0efe7ab", "gen/e2-i2-e1-sizing-2": "3ef1ab7edea1",
    "gen/e2-i2-s2-levels-1": "da2945cc205a", "gen/e2-i2-s2-levels-2": "a911f84e32ca",
    "gen/e2-i3-c1-patterns-1": "63e9ad40e8de", "gen/e2-i3-c1-patterns-2": "1dc9f171e8e0",
    "gen/e2-i3-comparator-2": "96894ab9f518", "gen/e2-i3-e2-trade-mgmt-1": "6092e2e59f13",
    "gen/e2-i3-e2-trade-mgmt-2": "354d067f846d", "gen/e2-i3-s2-levels-1": "710425fde861",
    "gen/e2-i4-c2-fvg-ob-1": "f41af93b9b6b", "gen/e2-i4-c2-fvg-ob-2": "27936cadf3ae",
    "gen/e2-i4-e1-sizing-1": "f03a18cd2189", "gen/e2-i4-e1-sizing-2": "a3c8b3f131d3",
    "gen/e2-i4-s1-structure-1": "68a0e8640b43", "gen/e2-i5-c1-patterns-1": "a590a6c42429",
    "gen/e2-i5-c1-patterns-2": "797349553058", "gen/e2-i5-s1-structure-1": "b8ccd6a0c309",
    "gen/e2-i5-s1-structure-2": "2ab2e48a3bf7", "gen/e2-i6-c3-po3-1": "77ad265d4e18",
    "gen/e2-i6-c3-po3-2": "25c34d4243dc", "gen/e2-i6-comparator-1": "9acfa4ccdcef",
    "gen/e2-i6-comparator-3": "49b08c2ae04d", "gen/e2-i6-e2-trade-mgmt-1": "a385aae1e1c0",
    "gen/e2-i6-e2-trade-mgmt-2": "6ed634a5f1dc", "gen/e2-i6-s3-regime-1": "c785ae6fd6cb",
    "gen/e2-i6-s3-regime-2": "17edf9006a5e", "gen/e2-i7-c1-patterns-1": "1950d7327ab9",
    "gen/e2-i7-c1-patterns-2": "a40d80210af4", "gen/e2-i7-c2-fvg-ob-1": "f5f74b7b3e05",
    "gen/e2-i7-c2-fvg-ob-2": "2b4d65a4abff", "gen/e2-i7-s2-levels-1": "4e90eeec0e98",
    "gen/e2-i7-s2-levels-2": "77d15af9cf2c", "gen/e2-i8-comparator-3": "7fbaac90c726",
    "gen/e2-i8-e3-guardian-1": "53fa6df65e17", "gen/e2-i8-e3-guardian-2": "11d3c1a03c8b",
    "gen/e2-i8-s2-levels-1": "8bb3b6259e75", "gen/e2-i8-s3-regime-1": "30b209439c62",
    "gen/e2-i9-c2-fvg-ob-1": "10b1ddc7dda9", "gen/e2-i9-c2-fvg-ob-2": "5347de78edc1",
    "gen/e2-i9-comparator-2": "1112da2b61c5", "gen/e2-i9-s1-structure-1": "7ee35324d157",
    "gen/e2-i9-s2-levels-1": "4d59a4b2a1d9", "gen/e2-i9-s2-levels-2": "7a0aa0389d58", "pin_fvg_ce": "afa1e4be0f4b",
    "pin_fvg_touch": "4576b9ac17f4", "sweep_1h": "3232a3fd1675", "wick_4h": "2f7ff8bf04e4"}
PORTED = {"wick_4h": "2f7ff8bf04e4", "sweep_1h": "3232a3fd1675", "pin_fvg_touch": "4576b9ac17f4",
          "pin_fvg_ce": "afa1e4be0f4b"}
OTHER_OPTIONAL = {"wait_bars": 6, "body_max": 0.4, "wick_min": 0.4, "sweep_tf": "15m", "disp_bars": 4,
                  "sweep_vol_mult": 2.0, "box_bars": 20, "squeeze_ratio": 0.8, "vol_mult": 2.0}
ALL = ("WO", "PWO", "MO")
T0 = 1704067200000                                      # Monday 2024-01-01 00:00 UTC, the 1st of January
H, H4, M15, M5, M3, DAY = (TF_MS[x] for x in ("1h", "4h", "15m", "5m", "3m", "1d"))
WEEK = 7 * DAY
FEB = T0 + 31 * DAY                                     # Thursday 2024-02-01 00:00 UTC
OHLC = ["open", "high", "low", "close"]
MON = (100.0, 100.4, 99.9, 100.3)                       # open 100: as a week-start bar WO = 100 (L == its open)
FAR = (104.0, 105.0, 103.0, 104.5)                      # touches no level at or below 102
RECLAIM = (101.0, 102.0, 99.0, 101.5)                   # lower wick 2.0 through 100, body 0.5
SHORT = (99.0, 101.0, 98.5, 98.8)                       # upper wick 2.0 through 100, body 0.2
K = T0 + 2 * H4                                         # Monday 08:00


# ---- synthetic trigger-TF frames ------------------------------------------------------------------------------------

def _df(edits=None, n=42, start=T0, ms=H4, default=FAR):
    """``n`` bars of ``default`` from ``start`` in ``ms`` bars, then ``edits`` {open time: (o, h, l, c)}; volume 1."""
    t = start + ms * np.arange(n, dtype=np.int64)
    edits = edits or {}
    assert set(edits) <= set(t.tolist())
    rows = [edits.get(int(x), default) for x in t]
    return pd.DataFrame(rows, columns=OHLC, index=pd.Index(t, name="t")).assign(volume=1.0)


def _entry(first, last, ms=M15):
    """Entry bars opening at ``first`` .. ``last`` (both included)."""
    return np.arange(first, last + 1, ms, dtype=np.int64)


def _trig(levels=("WO",), wick_mult=2.0, tf="4h"):
    return Trigger(kind=KIND, tf=tf, swing_len=5, wait_bars=None, body_max=None, wick_mult=wick_mult, wick_min=None,
                   sweep_tf=None, disp_bars=None, levels=tuple(levels))


def _run(df, levels=("WO",), wick_mult=2.0, first=None, last=None, tf="4h", entry_tf="15m", t=None):
    """build_setups on the trigger bars opening at ``first`` .. ``last`` (default: the frame's first / last bar): the
    entry bars run from the first one's close to the last one's close, so the funnel counts exactly those bars and each
    has an entry bar at its close; the funnel without zeros."""
    ms = TF_MS[tf]
    first = int(df.index[0]) if first is None else first
    last = int(df.index[-1]) if last is None else last
    t = _entry(first + ms, last + ms, TF_MS[entry_tf]) if t is None else t
    setups, funnel = build_setups(_trig(levels, wick_mult, tf), entry_tf, t, {tf: df})
    return setups, {k: v for k, v in funnel.items() if v}, t


def _i(t, at):
    i = int(np.searchsorted(t, at))
    assert t[i] == at
    return i


def _want(d, at, ext, level, t, ms=H4):
    i = _i(t, at + ms)
    return Setup(d, at, ext, at, i, i, i, level=level)


# ---- the levels ----------------------------------------------------------------------------------------------------

def test_constants():
    assert KEYS == ("NO_OPEN_LEVEL", "NO_DEVIATION", "NO_RECLAIM", "WICK_LT_MIN")
    assert OPEN_LEVELS == ALL


def test_calendar():
    """1970-01-05, T0 and T0 + 7 d are Mondays, FEB is Thursday 2024-02-01; every interval divides 1d, so every UTC week
    / month start is a bar open on every trigger.tf."""
    for ms in (4 * DAY, T0, T0 + WEEK):
        assert pd.Timestamp(ms, unit="ms").day_name() == "Monday" and ms % DAY == 0
    assert pd.Timestamp(FEB, unit="ms") == pd.Timestamp("2024-02-01") and pd.Timestamp(FEB, unit="ms").day_name() == \
        "Thursday"
    assert all(DAY % ms == 0 for ms in TF_MS.values())


def test_open_levels_of_each_bar():
    """Opens numbered by row: 40 days of 4h bars from Monday 2024-01-01 (rows 0 Jan 1, 42 Jan 8, 126 Jan 22, 168 Jan 29,
    186 Feb 1, 210 Feb 5); nan where the level's bar is not in the frame."""
    df = _df(n=6 * 40)
    df["open"] = np.arange(len(df), dtype=float)
    lv = open_levels(df, ALL)
    assert lv.shape == (3, len(df))
    nan = math.nan
    want = {0: (0, nan, 0), 1: (0, nan, 0), 41: (0, nan, 0), 42: (42, 0, 0), 125: (84, 42, 0), 167: (126, 84, 0),
            185: (168, 126, 0), 186: (168, 126, 186), 209: (168, 126, 186), 210: (210, 168, 186),
            239: (210, 168, 186)}
    for k, (wo, pwo, mo) in want.items():
        np.testing.assert_array_equal(lv[:, k], [wo, pwo, mo], err_msg=str(k))
    np.testing.assert_array_equal(open_levels(df, ("MO", "WO")), lv[[2, 0]])
    assert open_levels(df.iloc[:0], ALL).shape == (3, 0)


def test_open_levels_missing_or_nan_bar():
    df = _df(n=84)
    df["open"] = np.arange(len(df), dtype=float)
    df.loc[T0 + WEEK, "open"] = math.nan                                 # week 2's start bar: NaN open
    assert np.isnan(open_levels(df.drop(index=[T0]), ALL)).all()          # and week 1's start bar missing
    lv = open_levels(df, ALL)
    assert np.isnan(lv[0, 42:]).all() and (lv[1, 42:] == 0).all() and (lv[2] == 0).all()


def test_open_levels_match_a_calendar_oracle():
    """pandas periods (W-SUN = weeks starting Monday, M = months) on an irregular 1h frame spanning a year end."""
    t = np.arange(T0 - 20 * DAY, T0 + 45 * DAY, H, dtype=np.int64)
    t = np.delete(t, np.s_[140:150])                                     # a gap over Monday 2023-12-18 00:00
    df = pd.DataFrame({"open": np.arange(len(t), dtype=float), "high": 1.0, "low": 0.0, "close": 0.5},
                      index=pd.Index(t, name="t"))
    ts = pd.to_datetime(t, unit="ms")
    week = np.asarray(ts.to_period("W-SUN").start_time, dtype="datetime64[ms]").astype(np.int64)
    month = np.asarray(ts.to_period("M").start_time, dtype="datetime64[ms]").astype(np.int64)
    opens = dict(zip(t.tolist(), df["open"].tolist()))
    want = np.array([[opens.get(int(x), math.nan) for x in starts] for starts in (week, week - WEEK, month)])
    np.testing.assert_array_equal(open_levels(df, ALL), want)
    assert np.isnan(want).any() and not np.isnan(want).all()


# ---- the rule ------------------------------------------------------------------------------------------------------

def test_long_reclaim_of_the_weekly_open():
    df = _df({T0: MON, K: RECLAIM})
    setups, funnel, t = _run(df, first=K, last=K)
    assert setups == [_want(1, K, 99.0, 100.0, t)] and funnel == {}
    (s,) = setups
    assert (s.dir, s.key, s.anchor_t, s.ext, s.level) == (1, K, K, 99.0, 100.0)
    assert t[s.reg_i] == K + H4 and s.reg_i == s.act_i == s.win_i
    assert s.window == () and s.fail == "" and s.fail_i == -1
    assert all(math.isnan(x) for x in (s.range_hi, s.range_lo, s.box_hi, s.box_lo))
    setups, funnel, t = _run(df)                                          # the whole week
    assert setups == [_want(1, K, 99.0, 100.0, t)] and funnel == {NO_RECLAIM: 1, NO_DEVIATION: 40}


@pytest.mark.parametrize("wick_mult, ok", [(2.0, True), (4.0, True), (4.0 + 1e-9, False), (5.0, False)])
def test_wick_mult_is_a_minimum_wick_over_body(wick_mult, ok):
    """Lower wick 2.0, body 0.5: passes up to wick_mult 4.0 (>=)."""
    setups, funnel, t = _run(_df({T0: MON, K: RECLAIM}), wick_mult=wick_mult, first=K, last=K)
    assert (setups, funnel) == (([_want(1, K, 99.0, 100.0, t)], {}) if ok else ([], {WICK_LT_MIN: 1}))


def test_null_wick_mult_has_no_wick_rule():
    small = (100.5, 103.0, 99.9, 102.9)                                   # lower wick 0.6, body 2.4
    for bar, ext in ((RECLAIM, 99.0), (small, 99.9)):
        setups, funnel, t = _run(_df({T0: MON, K: bar}), wick_mult=None, first=K, last=K)
        assert setups == [_want(1, K, ext, 100.0, t)] and funnel == {}
    assert _run(_df({T0: MON, K: small}), first=K, last=K)[:2] == ([], {WICK_LT_MIN: 1})


def test_a_doji_passes_any_wick_mult():
    doji = (101.0, 101.5, 99.0, 101.0)
    setups, funnel, t = _run(_df({T0: MON, K: doji}), wick_mult=50.0, first=K, last=K)
    assert setups == [_want(1, K, 99.0, 100.0, t)] and funnel == {}


def test_short_mirror():
    setups, funnel, t = _run(_df({T0: MON, K: SHORT}), first=K, last=K)
    assert setups == [_want(-1, K, 101.0, 100.0, t)] and funnel == {}
    assert _run(_df({T0: MON, K: SHORT}), wick_mult=None, first=K, last=K)[0] == [_want(-1, K, 101.0, 100.0, t)]
    assert _run(_df({T0: MON, K: SHORT}), wick_mult=10.5, first=K, last=K)[:2] == ([], {WICK_LT_MIN: 1})


def test_body_crossing_the_level_is_no_reclaim():
    assert _run(_df({T0: MON, K: (99.0, 102.0, 98.5, 101.0)}), first=K, last=K)[:2] == ([], {NO_RECLAIM: 1})
    assert _run(_df({T0: MON, K: (101.0, 102.0, 98.5, 99.0)}), first=K, last=K)[:2] == ([], {NO_RECLAIM: 1})


def test_no_level_touched_is_no_deviation():
    assert _run(_df({T0: MON, K: (104.0, 105.0, 103.0, 104.5)}), first=K, last=K)[:2] == ([], {NO_DEVIATION: 1})


@pytest.mark.parametrize("bar, key", [((101.0, 102.0, 100.0, 101.5), NO_DEVIATION),    # low == L
                                      ((99.0, 100.0, 98.0, 98.5), NO_DEVIATION),       # high == L
                                      ((100.0, 102.0, 99.0, 101.0), NO_RECLAIM),       # open == L
                                      ((101.0, 102.0, 99.0, 100.0), NO_RECLAIM),       # close == L
                                      ((99.5, 101.0, 98.0, 100.0), NO_RECLAIM),        # close == L from below
                                      ((100.0, 101.0, 99.0, 99.5), NO_RECLAIM)])       # open == L, short side
def test_the_inequalities_are_strict(bar, key):
    assert _run(_df({T0: MON, K: bar}), first=K, last=K)[:2] == ([], {key: 1})


def test_the_week_start_bar_itself_is_no_reclaim_of_its_own_open():
    assert _run(_df({T0: (100.0, 102.0, 99.0, 101.0)}), first=T0, last=T0)[:2] == ([], {NO_RECLAIM: 1})


def test_data_starting_mid_week_has_no_weekly_open_until_the_next_monday():
    wed, nxt = T0 + 2 * DAY, T0 + WEEK
    df = _df({wed + 2 * H4: RECLAIM, nxt: MON, nxt + 2 * H4: RECLAIM}, n=30 + 42, start=wed)
    setups, funnel, t = _run(df)
    assert setups == [_want(1, nxt + 2 * H4, 99.0, 100.0, t)]
    assert funnel == {NO_OPEN_LEVEL: 30, NO_RECLAIM: 1, NO_DEVIATION: 40}
    assert _run(df, levels=("MO",))[:2] == ([], {NO_OPEN_LEVEL: 72})        # no 2024-01-01 bar: no January MO
    assert _run(df, levels=("WO", "MO"))[1] == funnel


def test_previous_week_open():
    w1 = T0 + WEEK
    k = w1 + 2 * H4
    df = _df({T0: MON, w1: (110.0, 110.4, 109.9, 110.3), k: RECLAIM}, n=84)
    setups, funnel, t = _run(df, levels=("PWO",), first=k, last=k)
    assert setups == [_want(1, k, 99.0, 100.0, t)] and funnel == {}
    assert _run(df, levels=("WO",), first=k, last=k)[:2] == ([], {NO_DEVIATION: 1})
    setups, funnel, t = _run(df, levels=("PWO",))                         # week 1 has no previous week in the frame
    assert setups == [_want(1, k, 99.0, 100.0, t)] and funnel == {NO_OPEN_LEVEL: 42, NO_DEVIATION: 41}


def test_monthly_open():
    jan_k = T0 + 10 * DAY + 2 * H4                                        # Thursday 2024-01-11 08:00
    feb_k = FEB + 3 * DAY + H4                                            # Sunday 2024-02-04 04:00
    jan_mo, feb_mo = (40.0, 40.4, 39.9, 40.3), (50.0, 50.4, 49.9, 50.3)
    df = _df({T0: jan_mo, jan_k: (41.0, 42.0, 39.0, 41.5), FEB: feb_mo, feb_k: (51.0, 52.0, 49.0, 51.5)}, n=6 * 36)
    setups, funnel, t = _run(df, levels=("MO",))
    assert setups == [_want(1, jan_k, 39.0, 40.0, t), _want(1, feb_k, 49.0, 50.0, t)]
    assert funnel == {NO_RECLAIM: 2, NO_DEVIATION: 6 * 36 - 4}
    df = _df({T0: jan_mo, FEB: feb_mo, feb_k: (41.0, 42.0, 39.0, 41.5)}, n=6 * 36)   # January's MO in February
    assert _run(df, levels=("MO",), first=feb_k, last=feb_k)[:2] == ([], {NO_DEVIATION: 1})


def test_two_levels_in_one_lower_wick_give_one_setup_at_the_nearest():
    w1 = T0 + WEEK
    k = w1 + 2 * H4
    df = _df({T0: (99.5, 99.9, 99.4, 99.8), w1: MON, k: RECLAIM}, n=84)  # PWO = MO = 99.5, WO = 100
    for levels in (("WO", "PWO"), ("PWO", "WO"), ALL, ("MO", "PWO")):
        setups, funnel, t = _run(df, levels=levels, first=k, last=k)
        level = 99.5 if "WO" not in levels else 100.0
        assert setups == [_want(1, k, 99.0, level, t)] and funnel == {}, levels


def test_two_levels_in_one_upper_wick_give_the_lowest():
    w1 = T0 + WEEK
    k = w1 + 2 * H4
    df = _df({T0: (100.5, 100.9, 100.4, 100.8), w1: MON, k: SHORT}, n=84)  # PWO 100.5, WO 100
    setups, funnel, t = _run(df, levels=("PWO", "WO"), first=k, last=k)
    assert setups == [_want(-1, k, 101.0, 100.0, t)] and funnel == {}


MON_FEB = FEB + 4 * DAY                                 # Monday 2024-02-05


def _both(bar):
    """From Monday 2024-01-29: MO (Feb 1) 103, WO (Feb 5) 100, ``bar`` on Feb 5 08:00."""
    k = MON_FEB + 2 * H4
    return _df({FEB: (103.0, 103.4, 102.9, 103.3), MON_FEB: MON, k: bar}, start=T0 + 28 * DAY, n=84), k


def test_both_sides_pass_gives_the_short():
    df, k = _both((101.0, 103.6, 99.0, 101.2))
    for wick_mult in (2.0, None):
        setups, funnel, t = _run(df, levels=("WO", "MO"), wick_mult=wick_mult, first=k, last=k)
        assert setups == [_want(-1, k, 103.6, 103.0, t)] and funnel == {}


def test_a_side_failing_the_wick_rule_leaves_the_other():
    """Lower wick 2.0 (WO 100), upper wick 1.85 (MO 103), body 0.25: wick_mult 8 passes the long only, 9 neither."""
    df, k = _both((101.0, 103.1, 99.0, 101.25))
    setups, funnel, t = _run(df, levels=("WO", "MO"), wick_mult=None, first=k, last=k)
    assert setups == [_want(-1, k, 103.1, 103.0, t)] and funnel == {}
    setups, funnel, t = _run(df, levels=("WO", "MO"), wick_mult=8.0, first=k, last=k)
    assert setups == [_want(1, k, 99.0, 100.0, t)] and funnel == {}
    assert _run(df, levels=("WO", "MO"), wick_mult=9.0, first=k, last=k)[:2] == ([], {WICK_LT_MIN: 1})


def test_a_level_crossed_by_the_body_does_not_hide_one_in_a_wick():
    df, k = _both((102.0, 103.0, 99.0, 102.5))                           # MO 103 == high: outside; WO 100 in the wick
    setups, funnel, t = _run(df, levels=("WO", "MO"), first=k, last=k)
    assert setups == [_want(1, k, 99.0, 100.0, t)] and funnel == {}
    df, k = _both((99.5, 106.0, 99.0, 100.5))                            # body crosses WO 100, MO 103 in the wick
    setups, funnel, t = _run(df, levels=("WO", "MO"), first=k, last=k)
    assert setups == [_want(-1, k, 106.0, 103.0, t)] and funnel == {}


def test_every_reclaim_bar_is_a_setup():
    """No once-per-level state: three reclaims of the same WO are three setups."""
    ks = [K, K + H4, T0 + 3 * DAY]
    df = _df({T0: MON, **{k: RECLAIM for k in ks}})
    setups, funnel, t = _run(df)
    assert setups == [_want(1, k, 99.0, 100.0, t) for k in ks] and funnel == {NO_RECLAIM: 1, NO_DEVIATION: 38}


def test_a_setup_needs_the_entry_bar_at_its_close():
    df = _df({T0: MON, K: RECLAIM})
    full = _entry(T0 + H4, int(df.index[-1]) + H4)
    t = full[full != K + H4]                                              # a gap at the candle's close
    setups, funnel, _ = _run(df, t=t)
    assert setups == [] and funnel == {NO_RECLAIM: 1, NO_DEVIATION: 40}  # dropped, counted by nothing
    t = full[:_i(full, K + H4)]                                           # the data ends right before its close
    assert _run(df, t=t)[:2] == ([], {NO_RECLAIM: 1, NO_DEVIATION: 1})
    t = full[:_i(full, K + H4) + 1]                                       # the last entry bar opens at it
    setups, funnel, t = _run(df, t=t)
    assert setups == [_want(1, K, 99.0, 100.0, t)] and setups[0].reg_i == len(t) - 1
    assert funnel == {NO_RECLAIM: 1, NO_DEVIATION: 1}


@pytest.mark.parametrize("col", OHLC)
def test_a_nan_price_on_the_bar_is_no_deviation(col):
    df = _df({T0: MON, K: RECLAIM})
    df.loc[K, col] = math.nan
    assert _run(df, first=K, last=K)[:2] == ([], {NO_DEVIATION: 1})
    assert _run(df, first=K, last=K, wick_mult=None)[:2] == ([], {NO_DEVIATION: 1})


def test_a_nan_or_missing_week_start_leaves_wo_undefined():
    df = _df({T0: MON, K: RECLAIM})
    df.loc[T0, "open"] = math.nan
    assert _run(df, first=K, last=K)[:2] == ([], {NO_OPEN_LEVEL: 1})
    assert _run(df, levels=("WO", "MO"))[:2] == ([], {NO_OPEN_LEVEL: 42})  # MO is the same bar
    w1k = T0 + WEEK + 2 * H4
    df = _df({T0: MON, K: RECLAIM, w1k: RECLAIM}, n=84).drop(index=[T0 + WEEK])
    setups, funnel, t = _run(df)
    assert setups == [_want(1, K, 99.0, 100.0, t)] and funnel == {NO_RECLAIM: 1, NO_DEVIATION: 40, NO_OPEN_LEVEL: 41}
    setups, funnel, t = _run(df, levels=("WO", "PWO"))                    # week 2 still has its PWO
    assert setups == [_want(1, K, 99.0, 100.0, t), _want(1, w1k, 99.0, 100.0, t)]


@pytest.mark.parametrize("tf", ["1h", "4h", "1d"])
@pytest.mark.parametrize("entry_tf", ["3m", "5m", "15m"])
def test_registration_on_any_entry_tf(tf, entry_tf):
    ms = TF_MS[tf]
    n, k = WEEK // ms, T0 + 2 * ms
    setups, funnel, t = _run(_df({T0: MON, k: RECLAIM}, n=n, ms=ms), tf=tf, entry_tf=entry_tf)
    assert setups == [_want(1, k, 99.0, 100.0, t, ms)] and funnel == {NO_RECLAIM: 1, NO_DEVIATION: n - 2}
    assert t[setups[0].reg_i] == k + ms


def test_funnel_counts_the_bars_whose_close_lies_in_the_entry_data():
    df = _df({T0: MON, K: RECLAIM})
    for first in (T0, T0 + H4, K, K + H4, T0 + 3 * DAY):
        setups, funnel, _ = _run(df, first=first)
        assert sum(funnel.values()) + len(setups) == (int(df.index[-1]) - first) // H4 + 1, first
    t = np.arange(T0 + H4 + M15, K + 2 * H4 + M15, M15, dtype=np.int64)   # bar 0 closes before t[0], bar 4 at
    setups, funnel, _ = _run(df, t=t)                                       # t[-1] + 15m
    assert setups == [_want(1, K, 99.0, 100.0, t)] and funnel == {NO_DEVIATION: 2}


def test_no_data():
    df = _df({T0: MON, K: RECLAIM})
    setups, funnel = build_setups(_trig(), "15m", _entry(T0 + H4, T0 + WEEK), {"4h": df.iloc[:0]})
    assert setups == [] and dict(funnel) == {}
    setups, funnel = build_setups(_trig(), "15m", np.array([], dtype=np.int64), {"4h": df})
    assert setups == [] and dict(funnel) == {}


def test_only_the_trigger_tf_frame_is_read():
    df = _df({T0: MON, K: RECLAIM})
    t = _entry(T0 + H4, T0 + WEEK)
    assert build_setups(_trig(), "15m", t, {"4h": df})[0] == [_want(1, K, 99.0, 100.0, t)]


def test_later_bars_never_change_a_setup():
    df = _df({T0: MON, K: RECLAIM}, n=84)
    want, _, t = _run(df)
    assert want == [_want(1, K, 99.0, 100.0, t)]
    for j in (K + H4, K + 2 * H4, T0 + WEEK, T0 + WEEK + H4, T0 + 2 * WEEK - H4):
        for bar in ((100.0, 150.0, 50.0, 140.0), (100.0, 150.0, 50.0, 60.0), (math.nan,) * 4):
            got = _run(_df({T0: MON, K: RECLAIM, j: bar}, n=84), t=t)[0]
            assert got[:1] == want, (j, bar)


def test_cuts_at_every_trigger_close_equal_the_full_run():
    """Two weeks, all three levels, setups in both directions; every trigger close: the setups and funnel of the data
    truncated to it are the full data's for the same entry bars, and each setup only appears once its candle closed."""
    w1 = T0 + WEEK
    df = _df({T0: MON, K: RECLAIM, w1: (110.0, 110.4, 109.9, 110.3), w1 + 2 * H4: RECLAIM,
              w1 + 5 * H4: (111.0, 111.5, 109.5, 109.8), w1 + 9 * H4: (109.0, 110.6, 108.0, 108.5)}, n=84)
    t = _entry(T0 + H4, int(df.index[-1]) + H4)
    trig = _trig(ALL)
    full, _ = build_setups(trig, "15m", t, {"4h": df})
    assert [(s.dir, s.key, s.level) for s in full] == [(1, K, 100.0), (1, w1 + 2 * H4, 100.0),
                                                       (-1, w1 + 9 * H4, 110.0)]
    for c in range(1, len(df)):
        cut = T0 + (c + 1) * H4                                           # trigger row c's close
        j = _i(t, cut - M15)                                              # the entry bar closing at it
        part, part_funnel = build_setups(trig, "15m", t[:j + 1], {"4h": df[df.index + H4 <= cut]})
        ref, ref_funnel = build_setups(trig, "15m", t[:j + 1], {"4h": df})
        assert part == ref == [s for s in full if s.reg_i <= j], c
        assert part_funnel == ref_funnel, c


# ---- the fixtures --------------------------------------------------------------------------------------------------

def _fixture(intervals, symbol):
    return {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in intervals}


def _oracle(df, t, tf, entry_ms, levels, wick_mult):
    """Setups' (dir, key, ext, level) and the funnel: calendar periods for the levels, sets for the candidates."""
    ms = TF_MS[tf]
    tt = df.index.to_numpy(dtype=np.int64)
    ts = pd.to_datetime(tt, unit="ms")
    week = np.asarray(ts.to_period("W-SUN").start_time, dtype="datetime64[ms]").astype(np.int64)
    month = np.asarray(ts.to_period("M").start_time, dtype="datetime64[ms]").astype(np.int64)
    starts = {"WO": week, "PWO": week - WEEK, "MO": month}
    opens = dict(zip(tt.tolist(), df["open"].tolist()))
    entry_opens = set(t.tolist())
    keys, funnel = [], Counter()
    for k in range(len(tt)):
        if not t[0] <= tt[k] + ms < t[-1] + entry_ms:
            continue
        o, h, l, c = (float(df[col].iloc[k]) for col in OHLC)
        lv = {x for x in (opens.get(int(starts[tag][k]), math.nan) for tag in levels) if x == x}
        if not lv:
            funnel[NO_OPEN_LEVEL] += 1
            continue
        if any(x != x for x in (o, h, l, c)) or not any(l < x < h for x in lv):
            funnel[NO_DEVIATION] += 1
            continue
        longs = sorted(x for x in lv if l < x < min(o, c))
        shorts = sorted(x for x in lv if max(o, c) < x < h)
        if not longs and not shorts:
            funnel[NO_RECLAIM] += 1
            continue
        body = abs(c - o)
        s_ok = bool(shorts) and (wick_mult is None or h - max(o, c) >= wick_mult * body)
        l_ok = bool(longs) and (wick_mult is None or min(o, c) - l >= wick_mult * body)
        if not s_ok and not l_ok:
            funnel[WICK_LT_MIN] += 1
            continue
        if int(tt[k]) + ms in entry_opens:
            keys.append((-1, int(tt[k]), h, shorts[0]) if s_ok else (1, int(tt[k]), l, longs[-1]))
    return keys, {k: v for k, v in funnel.items() if v}


FIXTURE_CASES = [("4h", "15m"), ("1h", "15m"), ("1h", "5m"), ("4h", "5m")]


@pytest.mark.parametrize("symbol", SYMBOLS)
@pytest.mark.parametrize("tf, entry_tf", FIXTURE_CASES)
@pytest.mark.parametrize("wick_mult", [2.0, None])
def test_fixture_setups_and_funnel_match_the_oracle(symbol, tf, entry_tf, wick_mult):
    data = _fixture(dict.fromkeys([entry_tf, tf]), symbol)
    t = data[entry_tf].index.to_numpy(dtype=np.int64)
    setups, funnel = build_setups(_trig(ALL, wick_mult, tf), entry_tf, t, data)
    keys, want = _oracle(data[tf], t, tf, TF_MS[entry_tf], ALL, wick_mult)
    assert setups and {s.dir for s in setups} == {1, -1}
    assert [(s.dir, s.key, s.ext, s.level) for s in setups] == keys
    assert {k: v for k, v in funnel.items() if v} == want
    assert want.get(WICK_LT_MIN, 0) == 0 if wick_mult is None else want[WICK_LT_MIN] > 0
    assert want[NO_DEVIATION] > 0 and want[NO_RECLAIM] > 0
    for s in setups:
        assert (s.anchor_t, t[s.reg_i]) == (s.key, s.key + TF_MS[tf]) and s.reg_i == s.act_i == s.win_i


# ---- look-ahead ----------------------------------------------------------------------------------------------------

CUTS = 20                                               # per (trigger TF, wick_mult) and fixture


def _truncate(data, cut):
    """Every interval: only the bars closed by ``cut``."""
    return {iv: df[df.index + TF_MS[iv] <= cut] for iv, df in data.items()}


def _cut_bars(marked, n):
    """CUTS distinct entry bars: up to CUTS // 2 of the bars ``marked`` (and the bar before each, when there is one),
    the rest an even grid from 10 %."""
    picks = set()
    for j in np.linspace(0, len(marked) - 1, min(CUTS // 4, len(marked))).astype(int):
        picks |= {x for x in (marked[j], marked[j] - 1) if 0 <= x < n}
    m = CUTS - len(picks)
    while len(cuts := picks | {int(k) for k in np.linspace(n // 10, n - 2, m).astype(int)}) < CUTS:
        m += 1
    return sorted(cuts)


@pytest.mark.parametrize("tf", ["4h", "1h"])
@pytest.mark.parametrize("wick_mult", [2.0, None])
def test_setups_and_funnel_do_not_depend_on_later_bars(tf, wick_mult):
    """Entry 15m, levels WO / PWO / MO; cuts on registration bars, the bar before each, and a grid: the setups
    registered by the cut (every interval truncated to the bars closed by it) are those of the full run, with the same
    (dir, key, ext, level), and the funnel equals the full data's for the same entry bars."""
    trig, on_cut, before_reg = _trig(ALL, wick_mult, tf), 0, 0
    for symbol in SYMBOLS:
        data = _fixture(["15m", tf], symbol)
        t = data["15m"].index.to_numpy(dtype=np.int64)
        full, full_funnel = build_setups(trig, "15m", t, data)
        assert {s.dir for s in full} == {1, -1} and full_funnel[NO_DEVIATION] and full_funnel[NO_RECLAIM], symbol
        cuts = _cut_bars(sorted({s.reg_i for s in full}), len(t))
        assert len(cuts) >= 20, symbol
        for k in cuts:
            cut = int(t[k]) + M15
            part, part_funnel = build_setups(trig, "15m", t[:k + 1], _truncate(data, cut))
            ref, ref_funnel = build_setups(trig, "15m", t[:k + 1], data)
            want = [s for s in full if s.reg_i <= k]
            assert part == ref == want, (symbol, k)
            assert [(s.dir, s.key, s.ext, s.level) for s in part] == [(s.dir, s.key, s.ext, s.level) for s in want]
            assert part_funnel == ref_funnel, (symbol, k)
            on_cut += sum(s.reg_i == k for s in part)
            before_reg += sum(s.reg_i == k + 1 for s in full)       # its candle closes at the cut: not yet a setup
    assert on_cut > 0 and before_reg > 0


# ---- recipe schema -------------------------------------------------------------------------------------------------

def _raw(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


NULL_TRIGGER = dict(kind=KIND, tf="4h", swing_len=5, wait_bars=None, body_max=None, wick_mult=2.0, wick_min=None,
                    sweep_tf=None, disp_bars=None, levels=list(ALL))


def _sweep(**trigger):
    """sweep_1h with the reclaim trigger (and ``trigger`` edits); structure choch / zone choch_ob kept."""
    raw = copy.deepcopy(_raw(ROOT / "recipes" / "sweep_1h.yaml"))
    raw["trigger"] = {**NULL_TRIGGER, **trigger}
    return raw


def test_kind_is_appended_last():
    assert TRIGGER_KINDS == ("htf_wick", "htf_sweep", "pin_sweep", "asian_range_sweep", "bos_displacement",
                             "prior_day_deviation", "squeeze_breakout", KIND)


def test_levels_is_a_keyword_only_field_before_sweep_vol_mult():
    f = {x.name: x for x in dataclasses.fields(Trigger)}
    names = list(f)
    assert names[-1] == "sweep_vol_mult" and f["levels"].kw_only and f["levels"].default is None
    assert [x for x in names if not f[x].kw_only] == ["kind", "tf", "swing_len", "wait_bars", "body_max", "wick_mult",
                                                      "wick_min", "sweep_tf", "disp_bars", "sweep_vol_mult"]
    tr = Trigger("pin_sweep", "1h", 5, None, 0.4, 1.5, 0.4, "15m", 4, 2.0)          # the earlier keys keep their order
    assert (tr.sweep_vol_mult, tr.levels) == (2.0, None)


@pytest.mark.parametrize("name", sorted(PINNED_HASHES))
def test_every_tracked_recipe_keeps_its_hash(name):
    assert recipe_hash(load_recipe(ROOT / "recipes" / f"{name}.yaml")) == PINNED_HASHES[name]


@pytest.mark.parametrize("name", sorted(PORTED))
def test_the_ported_recipes_keep_their_hash(name):
    assert recipe_hash(load_recipe(ROOT / "recipes" / f"{name}.yaml")) == PORTED[name]


@pytest.mark.parametrize("name", sorted(PORTED))
def test_absent_and_null_levels_keep_the_hash(name):
    raw = _raw(ROOT / "recipes" / f"{name}.yaml")
    absent = parse_recipe(raw)
    null = parse_recipe({**raw, "trigger": {**raw["trigger"], "levels": None}})
    assert absent == null and recipe_hash(null) == PORTED[name] and diff_recipes(absent, null) == []
    assert null.trigger.levels is None


@pytest.mark.parametrize("levels", [["WO"], ["PWO"], ["MO"], ["WO", "PWO", "MO"], ["MO", "WO"]])
def test_kind_loads_with_its_levels(levels):
    r = parse_recipe(_sweep(levels=levels))
    assert r.trigger == _trig(levels) and r.trigger.levels == tuple(levels)
    base = load_recipe(ROOT / "recipes" / "sweep_1h.yaml")
    assert recipe_hash(r) != recipe_hash(base) == "3232a3fd1675"
    assert diff_recipes(base, r) == [("trigger.kind", "htf_sweep", KIND), ("trigger.levels", None, tuple(levels)),
                                     ("trigger.tf", "1h", "4h"), ("trigger.wick_mult", None, 2.0)]


def test_levels_and_wick_mult_enter_the_hash():
    hashes = {recipe_hash(parse_recipe(_sweep(**kw))) for kw in
              ({}, {"levels": ["WO"]}, {"levels": ["WO", "PWO"]}, {"wick_mult": None}, {"wick_mult": 3.0})}
    assert len(hashes) == 5


@pytest.mark.parametrize("wick_mult", [None, 0.5, 2, 2.0, 10.0])
def test_wick_mult_is_optional_and_positive(wick_mult):
    r = parse_recipe(_sweep(wick_mult=wick_mult))
    assert r.trigger.wick_mult == wick_mult and (wick_mult is None or isinstance(r.trigger.wick_mult, float))
    raw = _sweep()
    del raw["trigger"]["wick_mult"]                                       # the key itself stays schema-required
    with pytest.raises(ValueError, match=r"trigger\.wick_mult: missing key"):
        parse_recipe(raw)


@pytest.mark.parametrize("v, msg", [(0, "must be > 0"), (0.0, "must be > 0"), (-1.5, "must be > 0"),
                                    (True, "expected a number"), ("2.0", "expected a number")])
def test_bad_wick_mult_rejected(v, msg):
    with pytest.raises(ValueError, match=rf"trigger\.wick_mult: {msg}"):
        parse_recipe(_sweep(wick_mult=v))


@pytest.mark.parametrize("missing", [True, False])
def test_the_kind_needs_levels(missing):
    raw = _sweep()
    if missing:
        del raw["trigger"]["levels"]
    else:
        raw["trigger"]["levels"] = None
    with pytest.raises(ValueError, match=rf"trigger\.levels: required by trigger kind '{KIND}'"):
        parse_recipe(raw)


@pytest.mark.parametrize("v", [[], ["WO", "WO"], ["XO"], ["wo"], ["PMO"], ["WO", "XO"], "WO", ["WO", ["PWO"]],
                               [1], {"WO": 1}, True, 1])
def test_invalid_levels_rejected(v):
    with pytest.raises(ValueError, match=r"trigger\.levels: invalid levels .*; expected a non-empty list of distinct "
                                         r"values from \['WO', 'PWO', 'MO'\]"):
        parse_recipe(_sweep(levels=v))


@pytest.mark.parametrize("key", sorted(OTHER_OPTIONAL))
def test_other_optional_trigger_keys_must_be_null(key):
    with pytest.raises(ValueError, match=rf"trigger\.{key}: not used by trigger kind '{KIND}'; must be null"):
        parse_recipe(_sweep(**{key: OTHER_OPTIONAL[key]}))


OTHER_KINDS = {"wick_4h": None, "sweep_1h": None, "pin_fvg_touch": None, "asian_range_sweep": "sweep_1h",
               "bos_displacement": "sweep_1h", "prior_day_deviation": "sweep_1h", "squeeze_breakout": "sweep_1h"}


def _other(which):
    base = OTHER_KINDS[which]
    raw = copy.deepcopy(_raw(ROOT / "recipes" / f"{base or which}.yaml"))
    if base:
        raw["trigger"]["kind"] = which
    if which == "squeeze_breakout":
        raw["trigger"].update(box_bars=20, squeeze_ratio=0.8, vol_mult=2.0)
    return raw


@pytest.mark.parametrize("which", sorted(OTHER_KINDS))
def test_other_kinds_reject_levels(which):
    raw = _other(which)
    assert parse_recipe(raw).trigger.kind != KIND                         # loads without the key
    raw["trigger"]["levels"] = ["WO"]
    with pytest.raises(ValueError, match=rf"trigger\.levels: not used by trigger kind '{raw['trigger']['kind']}'; "
                                         r"must be null"):
        parse_recipe(raw)


def test_other_kinds_keep_their_wick_mult_rules():
    raw = _other("sweep_1h")
    raw["trigger"]["wick_mult"] = 2.0
    with pytest.raises(ValueError, match=r"trigger\.wick_mult: not used by trigger kind 'htf_sweep'; must be null"):
        parse_recipe(raw)
    raw = _other("wick_4h")
    raw["trigger"]["wick_mult"] = None
    with pytest.raises(ValueError, match=r"trigger\.wick_mult: required by trigger kind 'htf_wick'"):
        parse_recipe(raw)


def test_swing_len_stays_required_and_positive():
    with pytest.raises(ValueError, match=r"trigger\.swing_len: must be > 0"):
        parse_recipe(_sweep(swing_len=0))
    raw = _sweep()
    del raw["trigger"]["swing_len"]
    with pytest.raises(ValueError, match=r"trigger\.swing_len: missing key"):
        parse_recipe(raw)


@pytest.mark.parametrize("tf", sorted(TF_MS))
def test_any_trigger_tf_loads(tf):
    assert parse_recipe(_sweep(tf=tf)).trigger == _trig(ALL, 2.0, tf)


@pytest.mark.parametrize("zone", ["break_window_ob_bb", "box_edge"])
def test_structure_none_zones_of_other_kinds_reject_it(zone):
    raw = {**_sweep(), "structure": {"kind": "none", "window_h": None}, "entry": {"zone": zone, "price": "touch"}}
    with pytest.raises(ValueError, match=rf"entry\.zone: '{zone}' needs trigger\.kind"):
        parse_recipe(raw)


def test_every_problem_is_listed():
    with pytest.raises(ValueError) as e:
        parse_recipe(_sweep(levels=None, wick_mult=0, wait_bars=6, swing_len=0))
    msg = str(e.value)
    assert all(s in msg for s in (f"trigger.levels: required by trigger kind '{KIND}'",
                                  "trigger.wick_mult: must be > 0",
                                  f"trigger.wait_bars: not used by trigger kind '{KIND}'",
                                  "trigger.swing_len: must be > 0"))


def test_no_extra_interval():
    for tf in ("4h", "1h"):
        r = parse_recipe({**_sweep(tf=tf), "filters": {}})
        for entry_tf in ("15m", "5m", "3m"):
            assert required_intervals(r, entry_tf) == list(dict.fromkeys([entry_tf, tf]))


def test_cli_validate_and_diff(tmp_path, capsys):
    p = tmp_path / "sweep_1h.yaml"                     # validate wants name == file stem
    p.write_text(yaml.safe_dump(_sweep(), sort_keys=False), encoding="utf-8")
    assert main(["validate", str(p)]) == 0
    capsys.readouterr()
    assert main(["diff", str(ROOT / "recipes" / "sweep_1h.yaml"), str(p)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == ['trigger.kind: "htf_sweep" -> "open_level_reclaim"',
                                                        'trigger.levels: null -> ["WO", "PWO", "MO"]',
                                                        'trigger.tf: "1h" -> "4h"', 'trigger.wick_mult: null -> 2.0']
    (tmp_path / "bad").mkdir()
    bad = tmp_path / "bad" / "sweep_1h.yaml"
    bad.write_text(yaml.safe_dump(_sweep(levels=[]), sort_keys=False), encoding="utf-8")
    assert main(["validate", str(bad)]) == 1


# ---- the request recipes -------------------------------------------------------------------------------------------

def _gen(name):
    path = GEN / f"{name}.yaml"
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    return path


def test_request_recipe_2_validates_and_is_its_construction(capsys):
    """e3-i1-c1-patterns-2 = sweep_1h with the reclaim trigger (4h, WO / PWO / MO, wick_mult 2.0), sl anchor ext with
    buffer 2 % and max_open_same_dir 1 (its 'Changes vs sweep_1h')."""
    path = _gen("e3-i1-c1-patterns-2")
    assert main(["validate", str(path)]) == 0
    assert capsys.readouterr().out.startswith(f"ok {path.as_posix()} e3-i1-c1-patterns-2 ")
    r = load_recipe(path)
    assert r.meta == {"hypothesis": "H-e3-i1-seed-2", "base": "sweep_1h", "agent": "c1-patterns"}
    assert r.trigger == _trig(ALL, 2.0, "4h")
    assert diff_recipes(load_recipe(ROOT / "recipes" / "sweep_1h.yaml"), r) == [
        ("lifecycle.max_open_same_dir", None, 1), ("name", "sweep_1h", "e3-i1-c1-patterns-2"),
        ("sl.anchor", "min_ext_zone", "ext"), ("sl.buffer_pct", 0.1, 2.0),
        ("trigger.kind", "htf_sweep", KIND), ("trigger.levels", None, ALL), ("trigger.tf", "1h", "4h"),
        ("trigger.wick_mult", None, 2.0)]


def test_request_recipe_1_validates_once_level_reclaim_exists(capsys):
    """e3-i1-c1-patterns-1 also needs entry.zone 'level_reclaim' (the next request of H-e3-i1-seed-2): until it exists
    its only problem is that zone, and its trigger loads (structure choch / choch_ob in its place)."""
    path = _gen("e3-i1-c1-patterns-1")
    raw = _raw(path)
    assert raw["entry"] == {"zone": "level_reclaim", "price": "touch"}
    parsable = {**raw, "structure": {"kind": "choch", "window_h": 12}, "entry": {"zone": "choch_ob", "price": "touch"}}
    assert parse_recipe(parsable).trigger == _trig(ALL, 2.0, "4h")
    if "level_reclaim" in ZONES:
        assert main(["validate", str(path)]) == 0
    else:
        with pytest.raises(ValueError) as e:
            load_recipe(path)
        errors = str(e.value).splitlines()[1:]
        assert len(errors) == 1 and errors[0].startswith("  - entry.zone: invalid value 'level_reclaim'")


# ---- the engine ----------------------------------------------------------------------------------------------------

def _engine_recipe(tf="4h", filters=None):
    """sweep_1h with the reclaim trigger (structure choch, zone choch_ob), ``filters`` (default none)."""
    return parse_recipe({**_sweep(tf=tf), "filters": filters or {}})


def _engine_data(df, entry_tf="15m", drop=()):
    """The 4h frame and entry bars covering it: each 4h bar's entry bars carry its OHLC; ``drop`` removes entry bars
    by open time."""
    ms, e = TF_MS["4h"], TF_MS[entry_tf]
    n = ms // e
    t = (df.index.to_numpy(dtype=np.int64)[:, None] + e * np.arange(n, dtype=np.int64)).ravel()
    vals = np.repeat(df[OHLC + ["volume"]].to_numpy(), n, axis=0)
    entry = pd.DataFrame(vals, columns=OHLC + ["volume"], index=pd.Index(t, name="t"))
    return {entry_tf: entry.drop(index=list(drop)), "4h": df}


@pytest.mark.parametrize("entry_tf", ["3m", "5m", "15m"])
def test_engine_registers_the_setups_and_counts_the_trigger_funnel(entry_tf):
    """A 4h trigger runs on every entry TF (run_symbol's multiple-of-entry-TF check passes)."""
    ks = [K, T0 + 3 * DAY]
    df = _df({T0: MON, **{k: RECLAIM for k in ks}})
    data = _engine_data(df, entry_tf)
    t = data[entry_tf].index.to_numpy(dtype=np.int64)
    setups, funnel = build_setups(_engine_recipe().trigger, entry_tf, t, data)
    assert [s.key for s in setups] == ks
    res = run_symbol(_engine_recipe(), RunConfig(entry_tf=entry_tf), data, "TESTUSDT")
    assert {k: res.funnel.get(k, 0) for k in KEYS} == {k: funnel[k] for k in KEYS} and funnel[NO_DEVIATION] > 0
    assert res.funnel["SEEN"] == 2


def test_engine_a_dropped_setup_is_never_seen():
    df = _df({T0: MON, K: RECLAIM})
    data = _engine_data(df, drop=[K + H4])
    res = run_symbol(_engine_recipe(), RunConfig(entry_tf="15m"), data, "TESTUSDT")
    assert "SEEN" not in res.funnel and res.trades == []
    assert {k: res.funnel.get(k, 0) for k in KEYS} == {NO_OPEN_LEVEL: 0, NO_DEVIATION: 39, NO_RECLAIM: 1,
                                                       WICK_LT_MIN: 0}      # bars 0 .. 40 close in the entry data


def _key(t):
    return (t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r, t.why,
            t.legs, t.src)


def test_engine_smoke_with_the_request_recipe():
    """e3-i1-c1-patterns-2 (structure choch 12 h, zone choch_ob, bias_1d) on both fixtures at 15m: SEEN = the setups,
    the trigger funnel = build_setups'."""
    rec, cfg = load_recipe(_gen("e3-i1-c1-patterns-2")), RunConfig(entry_tf="15m")
    assert required_intervals(rec, "15m") == ["15m", "4h", "1d"]
    for symbol in SYMBOLS:
        data = _fixture(required_intervals(rec, "15m"), symbol)
        t = data["15m"].index.to_numpy(dtype=np.int64)
        setups, funnel = build_setups(rec.trigger, "15m", t, data)
        res = run_symbol(rec, cfg, data, symbol)
        assert setups and res.funnel["SEEN"] == len(setups), symbol
        assert {k: res.funnel.get(k, 0) for k in KEYS} == {k: funnel.get(k, 0) for k in KEYS}, symbol


@pytest.mark.parametrize("tf", ["4h", "1h"])
def test_truncating_future_bars_leaves_closed_trades_unchanged(tf):
    """Both fixtures at 15m (no filters), cuts on the ARMED bars, the registration bars (and the bar before each) and a
    grid: trades closed before each cut, the limits armed by it, SEEN and the trigger funnel of the bars known by it are
    those of the full run."""
    rec, cfg = _engine_recipe(tf), RunConfig(entry_tf="15m")
    n_seen = n_armed = n_cuts = 0
    for symbol in SYMBOLS:
        data = _fixture(required_intervals(rec, cfg.entry_tf), symbol)
        t = data["15m"].index.to_numpy(dtype=np.int64)
        res = run_symbol(rec, cfg, data, symbol)
        full, armed = [_key(x) for x in res.trades], [e for e in res.events if e["kind"] == "ARMED"]
        setups, _ = build_setups(rec.trigger, "15m", t, data)
        n_seen, n_armed = n_seen + res.funnel.get("SEEN", 0), n_armed + len(armed)
        marked = sorted({_i(t, e["t"]) for e in armed})[:5] + sorted({s.reg_i for s in setups})[:5]
        grid = np.linspace(len(t) // 4, len(t) - 2, 10).astype(int)
        for k in sorted({*marked, *(i - 1 for i in marked), *grid}):
            cut = int(t[k]) + M15
            part = run_symbol(rec, cfg, _truncate(data, cut), symbol)
            assert [x for x in map(_key, part.trades) if x[1] < t[k]] == [x for x in full if x[1] < t[k]], (symbol, k)
            assert [e for e in part.events if e["kind"] == "ARMED"] == [e for e in armed if e["t"] <= t[k]]
            _, ref = build_setups(rec.trigger, "15m", t[:k + 1], data)
            assert {key: part.funnel.get(key, 0) for key in KEYS} == {key: ref.get(key, 0) for key in KEYS}, (symbol, k)
            assert part.funnel.get("SEEN", 0) == sum(s.reg_i <= k for s in setups), (symbol, k)
            n_cuts += 1
    assert n_seen > 0 and n_armed > 0 and n_cuts >= 20
