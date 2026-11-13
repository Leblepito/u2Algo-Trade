"""Part ``trigger.kind: prior_day_deviation`` with the tp pool tags ``RANGE_EQ`` / ``RANGE_EXT`` (H-e2-i7-15m-1, S2
range play): a closed trigger.tf bar trades beyond the prior UTC day's high / low and closes back inside; the targets are
the prior-day range's equilibrium and its opposite extreme.

(A) Trigger. Per UTC day D (d0 = D * 1d) with at least one trigger.tf bar opening in [d0, d0 + 1d): PDH = max(high),
PDL = min(low) of the trigger.tf bars opening in [d0 - 1d, d0), defined only when all 1d / tf of them are present on the
exact grid and PDH > PDL (a NaN fails), else D counts NO_PRIOR_RANGE once and emits nothing. A bar k of D: SHORT when
high > PDH and close < PDH, LONG when low < PDL and close > PDL (strict; both -> the short). Every qualifying bar emits
Setup(dir, key = anchor_t = t[k], ext = its high / low, level = PDH / PDL, range_hi = PDH, range_lo = PDL), registered
on the entry bar opening exactly at t[k] + tf (none -> dropped, never SEEN); no once-per-day state. A day with a range
and no qualifying bar counts NO_DEVIATION once. The first day of a frame has no prior day in it: NO_PRIOR_RANGE.
The optional trigger keys must be null; swing_len stays the required int > 0 (unused by the trigger); trigger.tf must be
shorter than 1d and divide 1d.

(B) TP pool. RANGE_EQ / RANGE_EXT only with trigger.kind 'prior_day_deviation'. ``Targets.pick`` receives the armed
setup's range ``rng = (range_hi, range_lo)`` and appends (EQ, 'RANGE_EQ') / (range_lo short | range_hi long,
'RANGE_EXT') to the source chart's (price, tag) levels; first_meeting_rr / nearest_strict and min_rr pick unchanged."""
import copy
import math
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import yaml

from u2algo.__main__ import main
from u2algo.engine import chart, core
from u2algo.engine.core import RunConfig, required_intervals, run_symbol
from u2algo.parts import entry as entry_part
from u2algo.parts import tp as tp_part
from u2algo.parts.entry import Zone
from u2algo.parts.tp import LIQ_TAGS, Targets, range_levels
from u2algo.parts.trigger import NO_DEVIATION, NO_PRIOR_RANGE, Setup, build_setups
from u2algo.recipe import (TP_POOL, TRIGGER_KINDS, TakeProfit, Trigger, diff_recipes, load_recipe, parse_recipe,
                           recipe_hash)
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
GEN = ROOT / "recipes" / "gen"
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
KIND = "prior_day_deviation"
RANGE = ["RANGE_EQ", "RANGE_EXT"]
KEYS = (NO_PRIOR_RANGE, NO_DEVIATION)
# `python -m u2algo validate` of every tracked recipe before this part existed (the 4 ported ones and recipes/gen)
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
    "gen/e2-i2-c2-fvg-ob-1": "cd73fa379134", "gen/e2-i2-c2-fvg-ob-2": "e9f820bfa5bb",
    "gen/e2-i2-comparator-3": "fe08d0a273d7", "gen/e2-i2-e1-sizing-1": "a8c5f0efe7ab",
    "gen/e2-i2-e1-sizing-2": "3ef1ab7edea1", "gen/e2-i2-s2-levels-1": "da2945cc205a",
    "gen/e2-i2-s2-levels-2": "a911f84e32ca", "gen/e2-i3-c1-patterns-1": "63e9ad40e8de",
    "gen/e2-i3-c1-patterns-2": "1dc9f171e8e0", "gen/e2-i3-comparator-2": "96894ab9f518",
    "gen/e2-i3-e2-trade-mgmt-1": "6092e2e59f13", "gen/e2-i3-e2-trade-mgmt-2": "354d067f846d",
    "gen/e2-i3-s2-levels-1": "710425fde861", "gen/e2-i4-c2-fvg-ob-1": "f41af93b9b6b",
    "gen/e2-i4-c2-fvg-ob-2": "27936cadf3ae", "gen/e2-i4-e1-sizing-1": "f03a18cd2189",
    "gen/e2-i4-e1-sizing-2": "a3c8b3f131d3", "gen/e2-i4-s1-structure-1": "68a0e8640b43",
    "gen/e2-i5-c1-patterns-1": "a590a6c42429", "gen/e2-i5-c1-patterns-2": "797349553058",
    "gen/e2-i5-s1-structure-1": "b8ccd6a0c309", "gen/e2-i5-s1-structure-2": "2ab2e48a3bf7",
    "gen/e2-i6-c3-po3-1": "77ad265d4e18", "gen/e2-i6-c3-po3-2": "25c34d4243dc",
    "gen/e2-i6-comparator-1": "9acfa4ccdcef", "gen/e2-i6-comparator-3": "49b08c2ae04d",
    "gen/e2-i6-e2-trade-mgmt-1": "a385aae1e1c0", "gen/e2-i6-e2-trade-mgmt-2": "6ed634a5f1dc",
    "gen/e2-i6-s3-regime-1": "c785ae6fd6cb", "gen/e2-i6-s3-regime-2": "17edf9006a5e",
    "pin_fvg_ce": "afa1e4be0f4b", "pin_fvg_touch": "4576b9ac17f4",
    "sweep_1h": "3232a3fd1675", "wick_4h": "2f7ff8bf04e4"}
PORTED = {"wick_4h": "2f7ff8bf04e4", "sweep_1h": "3232a3fd1675", "pin_fvg_touch": "4576b9ac17f4",
          "pin_fvg_ce": "afa1e4be0f4b"}
OPTIONAL = {"wait_bars": 6, "body_max": 0.4, "wick_mult": 1.5, "wick_min": 0.4, "sweep_tf": "15m", "disp_bars": 4,
            "sweep_vol_mult": 2.0}
D0 = 1756684800000                                      # day D = 2025-09-01 00:00 UTC; D-1 = 2025-08-31
MIN = 60_000
H, DAY, M15 = TF_MS["1h"], TF_MS["1d"], TF_MS["15m"]
QUIET = (106.0, 104.0, 105.0)                           # (high, low, close) inside the default prior range 100 - 110


def _at(hh, mm=0, day=0):
    return D0 + day * DAY + hh * H + mm * MIN


def _trig(tf="1h", **kw):
    return Trigger(**{"kind": KIND, "tf": tf, "swing_len": 5, "wait_bars": None, "body_max": None, "wick_mult": None,
                      "wick_min": None, "sweep_tf": None, "disp_bars": None, **kw})


def _day(day=-1, hi=110.0, lo=100.0, tf="1h"):
    """All 1d / tf bars of ``day`` (open -> (high, low, close)) inside [lo, hi]: the first reaches hi, the last lo."""
    ms, mid = TF_MS[tf], (hi + lo) / 2
    bars = {_at(0, day=day) + j * ms: (mid + 1.0, mid - 1.0, mid) for j in range(DAY // ms)}
    bars[_at(0, day=day)] = (hi, mid - 1.0, mid)
    bars[_at(0, day=day + 1) - ms] = (mid + 1.0, lo, mid)
    return bars


def _two_days(tf="1h", **edits):
    """D-1 = the complete prior range 100 - 110, D = QUIET bars, then ``edits`` {"hh" | "hh_mm": (high, low, close)}
    on D."""
    ms = TF_MS[tf]
    bars = {**_day(tf=tf), **{_at(0) + j * ms: QUIET for j in range(DAY // ms)}}
    for k, v in edits.items():
        hh, _, mm = k.partition("_")
        bars[_at(int(hh), int(mm or 0))] = v
    return bars


def _frame(bars):
    t = np.array(sorted(bars), dtype=np.int64)
    h, l, c = (np.array([bars[x][k] for x in t], dtype=float) for k in range(3))
    return pd.DataFrame({"open": c, "high": h, "low": l, "close": c, "volume": 1.0}, index=pd.Index(t, name="t"))


def _run(bars, tf="1h", entry_tf="15m", t=None):
    """build_setups on entry bars from the first trigger bar up to and including the one opening at the last trigger
    bar's close; the funnel without zero counts."""
    if t is None:
        t = np.arange(min(bars), max(bars) + TF_MS[tf] + TF_MS[entry_tf], TF_MS[entry_tf], dtype=np.int64)
    setups, funnel = build_setups(_trig(tf), entry_tf, t, {tf: _frame(bars)})
    return setups, {k: v for k, v in funnel.items() if v}, t


def _i(t, at):
    i = int(np.searchsorted(t, at))
    assert t[i] == at
    return i


def _setup(d, key, ext, level, t, reg_at, hi=110.0, lo=100.0):
    i = _i(t, reg_at)
    return Setup(d, key, ext, key, i, i, i, level=level, range_hi=hi, range_lo=lo)


FIRST = {NO_PRIOR_RANGE: 1}                             # D-1, the frame's first day, has no prior day in the frame


# ---- (A) the trigger -----------------------------------------------------------------------------------------------

def test_short_deviation_above_the_prior_day_high():
    setups, funnel, t = _run(_two_days(**{"3": (111.0, 104.0, 109.0)}))
    assert setups == [_setup(-1, _at(3), 111.0, 110.0, t, _at(4))] and funnel == FIRST
    (s,) = setups
    assert (s.dir, s.key, s.anchor_t, s.ext, s.level, s.range_hi, s.range_lo) == (-1, _at(3), _at(3), 111.0, 110.0,
                                                                                  110.0, 100.0)
    assert t[s.reg_i] == _at(4) and s.reg_i == s.act_i == s.win_i
    assert s.window == () and s.fail == "" and s.fail_i == -1


def test_long_deviation_below_the_prior_day_low():
    setups, funnel, t = _run(_two_days(**{"3": (106.0, 99.0, 101.0)}))
    assert setups == [_setup(1, _at(3), 99.0, 100.0, t, _at(4))] and funnel == FIRST
    (s,) = setups
    assert (s.dir, s.ext, s.level, s.range_hi, s.range_lo) == (1, 99.0, 100.0, 110.0, 100.0)


def test_a_bar_deviating_on_both_sides_is_the_short():
    setups, funnel, t = _run(_two_days(**{"3": (111.0, 99.0, 105.0)}))
    assert setups == [_setup(-1, _at(3), 111.0, 110.0, t, _at(4))] and funnel == FIRST


@pytest.mark.parametrize("bar, d", [((111.0, 99.0, 110.5), 1),     # closes above PDH: only the long side holds
                                    ((111.0, 99.0, 99.5), -1)])    # closes below PDL: only the short side holds
def test_an_outside_bar_closing_beyond_one_side_is_read_on_the_other(bar, d):
    setups, funnel, t = _run(_two_days(**{"3": bar}))
    want = _setup(1, _at(3), 99.0, 100.0, t, _at(4)) if d == 1 else _setup(-1, _at(3), 111.0, 110.0, t, _at(4))
    assert setups == [want] and funnel == FIRST


@pytest.mark.parametrize("bar", [(111.0, 104.0, 110.0),      # close == PDH
                                 (110.0, 104.0, 109.0),      # high == PDH
                                 (106.0, 99.0, 100.0),       # close == PDL
                                 (106.0, 100.0, 101.0)])     # low == PDL
def test_comparisons_are_strict(bar):
    setups, funnel, _ = _run(_two_days(**{"3": bar}))
    assert setups == [] and funnel == {NO_PRIOR_RANGE: 1, NO_DEVIATION: 1}


@pytest.mark.parametrize("bar", [(112.0, 104.0, 111.0), (106.0, 98.0, 99.0)])   # breakouts: closes outside
def test_a_close_outside_the_prior_range_is_no_deviation(bar):
    setups, funnel, _ = _run(_two_days(**{"3": bar}))
    assert setups == [] and funnel == {NO_PRIOR_RANGE: 1, NO_DEVIATION: 1}


@pytest.mark.parametrize("edit", [lambda b: b.pop(_at(12, day=-1)),                       # 23 of 24 bars
                                  lambda b: b.update({_at(12, 30, day=-1): b.pop(_at(12, day=-1))}),  # off the grid
                                  lambda b: b.update({_at(12, 30, day=-1): QUIET})])      # 25 bars
def test_an_incomplete_prior_day_is_no_prior_range(edit):
    bars = _two_days(**{"3": (111.0, 104.0, 109.0)})
    edit(bars)
    setups, funnel, _ = _run(bars)
    assert setups == [] and funnel == {NO_PRIOR_RANGE: 2}


def test_a_zero_height_prior_day_is_no_prior_range():
    bars = {**{x: (100.0, 100.0, 100.0) for x in _day()}, **{x: v for x, v in _two_days().items() if x >= _at(0)}}
    bars[_at(3)] = (111.0, 99.0, 100.0)
    setups, funnel, _ = _run(bars)
    assert setups == [] and funnel == {NO_PRIOR_RANGE: 2}


@pytest.mark.parametrize("col", [0, 1])
def test_a_nan_in_the_prior_day_is_no_prior_range(col):
    bars = _two_days(**{"3": (111.0, 104.0, 109.0)})
    bar = list(bars[_at(7, day=-1)])
    bar[col] = math.nan
    bars[_at(7, day=-1)] = tuple(bar)
    setups, funnel, _ = _run(bars)
    assert setups == [] and funnel == {NO_PRIOR_RANGE: 2}


def test_two_qualifying_bars_are_two_setups():
    setups, funnel, t = _run(_two_days(**{"3": (111.0, 104.0, 109.0), "15": (106.0, 99.0, 101.0)}))
    assert setups == [_setup(-1, _at(3), 111.0, 110.0, t, _at(4)), _setup(1, _at(15), 99.0, 100.0, t, _at(16))]
    assert [s.key for s in setups] == [_at(3), _at(15)] and funnel == FIRST


def test_every_qualifying_bar_of_the_day_emits_a_setup():
    setups, _, t = _run(_two_days(**{"0": (111.0, 104.0, 109.0), "1": (112.0, 104.0, 108.0),
                                     "23": (106.0, 99.0, 101.0)}))
    assert setups == [_setup(-1, _at(0), 111.0, 110.0, t, _at(1)), _setup(-1, _at(1), 112.0, 110.0, t, _at(2)),
                      _setup(1, _at(23), 99.0, 100.0, t, _at(0, day=1))]


def test_a_later_same_side_setup_replaces_the_pending_one():
    setups, _, _ = _run(_two_days(**{"3": (111.0, 104.0, 109.0), "5": (113.0, 104.0, 108.0)}))
    run = object.__new__(core._Run)                     # core._Run.register, structure choch, no bias filter
    run.r, run.bias, run.pending, run.funnel = SimpleNamespace(structure=SimpleNamespace(kind="choch")), None, [], \
        Counter()
    for s in setups:
        run.register(s.reg_i, s)
    assert run.pending == [setups[1]] and dict(run.funnel) == {"SEEN": 2, "REPLACED": 1}


def test_the_last_bar_of_the_prior_day_is_in_its_range_and_the_first_bar_of_d_is_checked():
    bars = _two_days()
    bars[_at(23, day=-1)] = (112.0, 100.0, 109.0)       # part of D-1: PDH 112 (and still its low 100)
    bars[_at(0)] = (111.0, 104.0, 109.0)                # beyond 110, not beyond 112
    setups, funnel, t = _run(bars)
    assert setups == [] and funnel == {NO_PRIOR_RANGE: 1, NO_DEVIATION: 1}
    bars[_at(0)] = (113.0, 104.0, 111.0)
    assert _run(bars)[0] == [_setup(-1, _at(0), 113.0, 112.0, t, _at(1), hi=112.0)]


def test_each_day_reads_its_own_prior_day():
    bars = {**_day(day=-1), **_day(day=0, hi=130.0, lo=120.0), **_day(day=1, hi=129.0, lo=121.0)}
    bars[_at(5, day=1)] = (111.0, 104.0, 109.0)         # a short against D-1's range, below D's range: neither
    setups, funnel, t = _run(bars)
    assert setups == [] and funnel == {NO_PRIOR_RANGE: 1, NO_DEVIATION: 2}     # D: 125 closes above D-1's 110
    bars[_at(6, day=1)] = (131.0, 124.0, 129.0)         # beyond D's 130, closes back inside
    setups, funnel, t = _run(bars)
    assert setups == [_setup(-1, _at(6, day=1), 131.0, 130.0, t, _at(7, day=1), hi=130.0, lo=120.0)]
    assert funnel == {NO_PRIOR_RANGE: 1, NO_DEVIATION: 1}


def test_a_setup_needs_the_entry_bar_at_its_close():
    bars = _two_days(**{"3": (106.0, 99.0, 101.0)})
    t = np.arange(_at(0, day=-1), _at(4), M15, dtype=np.int64)          # the last entry bar opens 03:45
    assert _run(bars, t=t)[:2] == ([], FIRST)           # dropped; the day still had its deviation: no NO_DEVIATION
    full = _run(bars)[2]
    gap = full[full != _at(4)]
    assert _run(bars, t=gap)[:2] == ([], FIRST)
    t = np.arange(_at(0, day=-1), _at(4, 15), M15, dtype=np.int64)
    assert _run(bars, t=t)[0] == [_setup(1, _at(3), 99.0, 100.0, t, _at(4))]


def test_bars_of_d_never_change_the_prior_range_or_an_earlier_setup():
    bars = _two_days(**{"9": (106.0, 99.0, 101.0)})
    want, _, t = _run(bars)
    for hh in (10, 12, 18, 23):
        for bar in ((150.0, 104.0, 150.0), (106.0, 50.0, 50.0), (111.0, 104.0, 109.0)):
            moved = dict(bars)
            moved[_at(hh)] = bar
            got = _run(moved, t=t)[0]
            assert [s for s in got if s.key <= _at(9)] == want, (hh, bar)


def test_no_data_and_warm_up():
    t = np.arange(_at(0, day=-1), _at(0, day=1), M15, dtype=np.int64)
    setups, funnel = build_setups(_trig(), "15m", t, {"1h": _frame(_two_days()).iloc[:0]})
    assert setups == [] and dict(funnel) == {}
    bars = {**_day(day=-1), **_day(day=0), **_day(day=1)}
    bars = {x: v for x, v in bars.items() if x >= _at(3, day=-1)}          # the data opens 03:00 on D-1
    bars[_at(9, day=0)] = (106.0, 99.0, 101.0)          # would qualify on D, but D-1 is incomplete; D's low is 99
    bars[_at(9, day=1)] = (106.0, 98.0, 101.0)
    setups, funnel, t = _run(bars)
    assert setups == [_setup(1, _at(9, day=1), 98.0, 99.0, t, _at(10, day=1), lo=99.0)]
    assert funnel == {NO_PRIOR_RANGE: 2}                # D-1 (no D-2) and D (D-1 incomplete)


@pytest.mark.parametrize("tf", ["3m", "5m", "15m", "4h"])
def test_other_trigger_tfs_need_their_full_prior_day(tf):
    ms = TF_MS[tf]
    bars = _two_days(tf)
    assert sum(_at(0, day=-1) <= x < _at(0) for x in bars) == DAY // ms
    k = _at(4)
    bars[k] = (111.0, 104.0, 109.0)
    setups, funnel, t = _run(bars, tf, "15m" if ms >= M15 else tf)
    assert setups == [_setup(-1, k, 111.0, 110.0, t, k + ms)] and funnel == FIRST
    del bars[_at(0, day=-1) + ms]
    setups, funnel, _ = _run(bars, tf, "15m" if ms >= M15 else tf)
    assert setups == [] and funnel == {NO_PRIOR_RANGE: 2}


@pytest.mark.parametrize("entry_tf", ["15m", "5m", "3m"])
def test_registration_on_any_entry_tf(entry_tf):
    setups, _, t = _run(_two_days(**{"12": (106.0, 99.0, 101.0)}), entry_tf=entry_tf)
    assert setups == [_setup(1, _at(12), 99.0, 100.0, t, _at(13))]


def test_other_kinds_carry_no_range():
    s = Setup(1, 0, 1.0, 0, 0, 0, 0)
    assert math.isnan(s.range_hi) and math.isnan(s.range_lo)
    assert "range_" not in repr(s)                      # the repr of every other kind's setups is unchanged
    assert Setup(1, 0, 1.0, 0, 0, 0, 0, range_hi=2.0, range_lo=1.0) != Setup(1, 0, 1.0, 0, 0, 0, 0, range_hi=2.0,
                                                                             range_lo=0.5)       # but compared
    data = _fixture(["15m", "1h"], "SOLUSDT")
    t = data["15m"].index.to_numpy(dtype=np.int64)
    sweeps, _ = build_setups(load_recipe(ROOT / "recipes" / "sweep_1h.yaml").trigger, "15m", t, data)
    assert sweeps and all(math.isnan(x.range_hi) and math.isnan(x.range_lo) for x in sweeps)


# ---- (B) the tp pool tags ------------------------------------------------------------------------------------------

def _targets(monkeypatch, pool, pick="first_meeting_rr", min_rr=1.5, levels=(), j=None):
    """A real ``Targets`` whose source chart pool (``tp_levels``) is ``levels``; ``j`` the source-bar map."""
    monkeypatch.setattr(tp_part, "tp_levels", lambda ch, j_, d, with_liq, bsl, ssl: list(levels))
    tg = Targets.__new__(Targets)
    tg.cfg = TakeProfit(pick=pick, pool=tuple(pool), source_tf="entry", min_rr=min_rr)
    tg.pool, tg.with_liq, tg.src, tg.j = set(pool), bool(set(pool) & LIQ_TAGS), None, j
    tg.bsl = tg.ssl = np.full(4, math.nan)
    return tg


def _same(got, want):
    return len(got) == len(want) and all((isinstance(a, float) and isinstance(b, float) and math.isnan(a)
                                          and math.isnan(b)) or a == b for a, b in zip(got, want))


def test_range_levels():
    assert range_levels({"RANGE_EQ", "RANGE_EXT"}, -1, (110.0, 100.0)) == [(105.0, "RANGE_EQ"), (100.0, "RANGE_EXT")]
    assert range_levels({"RANGE_EQ", "RANGE_EXT"}, 1, (110.0, 100.0)) == [(105.0, "RANGE_EQ"), (110.0, "RANGE_EXT")]
    assert range_levels({"RANGE_EQ"}, 1, (110.0, 100.0)) == [(105.0, "RANGE_EQ")]
    assert range_levels({"RANGE_EXT", "OB"}, -1, (110.0, 100.0)) == [(100.0, "RANGE_EXT")]
    assert range_levels({"OB", "EQ", "HTF_LIQ", "LIQ"}, 1, (110.0, 100.0)) == []


def test_tp_short_eq_then_opposite_extreme(monkeypatch):
    rng, limit, stop, close = (110.0, 100.0), 109.0, 111.0, 108.5
    risk = abs(limit - stop)
    eq = (rng[0] + rng[1]) / 2
    assert (eq, risk, abs(eq - limit) / risk, abs(rng[1] - limit) / risk) == (105.0, 2.0, 2.0, 4.5)
    assert _targets(monkeypatch, RANGE).pick(0, -1, limit, risk, close, rng=rng) == (105.0, 100.0, "")
    assert _targets(monkeypatch, RANGE, "nearest_strict", 1.8).pick(0, -1, limit, risk, close, rng=rng) == \
        (105.0, 100.0, "")


def test_tp_short_wide_stop_skips_eq_or_rejects(monkeypatch):
    rng, limit, stop, close = (110.0, 100.0), 109.0, 113.0, 108.5
    risk = abs(limit - stop)
    assert (risk, abs(105.0 - limit) / risk, abs(rng[1] - limit) / risk) == (4.0, 1.0, 2.25)
    assert _same(_targets(monkeypatch, RANGE).pick(0, -1, limit, risk, close, rng=rng), (100.0, math.nan, ""))
    assert _same(_targets(monkeypatch, RANGE, "nearest_strict", 1.8).pick(0, -1, limit, risk, close, rng=rng),
                 (math.nan, math.nan, "RR_LT_MIN"))


def test_tp_long_eq_then_opposite_extreme(monkeypatch):
    rng, limit, stop, close = (110.0, 100.0), 101.0, 99.0, 101.5
    risk = abs(limit - stop)
    assert _targets(monkeypatch, RANGE).pick(0, 1, limit, risk, close, rng=rng) == (105.0, 110.0, "")
    assert _targets(monkeypatch, RANGE, "nearest_strict", 1.8).pick(0, 1, limit, risk, close, rng=rng) == \
        (105.0, 110.0, "")


@pytest.mark.parametrize("pool, want", [(["RANGE_EQ"], (105.0, math.nan, "")),
                                        (["RANGE_EXT"], (110.0, math.nan, ""))])
def test_tp_single_range_tag(monkeypatch, pool, want):
    assert _same(_targets(monkeypatch, pool).pick(0, 1, 101.0, 2.0, 101.5, rng=(110.0, 100.0)), want)


def test_tp_range_levels_join_the_source_chart_levels(monkeypatch):
    levels = [(103.5, "OB"), (107.0, "OB"), (108.0, "FVG")]     # 103.5: 1.25 R; FVG not in the pool: dropped
    tg = _targets(monkeypatch, ["OB", "RANGE_EQ"], levels=levels)
    assert _same(tg.pick(0, 1, 101.0, 2.0, 101.5, rng=(110.0, 100.0)), (105.0, 107.0, ""))
    tg = _targets(monkeypatch, ["OB", "RANGE_EQ"], levels=levels)
    assert _same(tg.pick(0, 1, 101.0, 2.0, 101.5), (107.0, math.nan, ""))       # no range: the old pick


def test_tp_range_levels_do_not_need_a_closed_source_bar(monkeypatch):
    tg = _targets(monkeypatch, RANGE, levels=[(104.0, "RANGE_EQ")], j=np.array([-1]))    # tp.source_tf not closed yet
    assert tg.pick(0, 1, 101.0, 2.0, 101.5, rng=(110.0, 100.0)) == (105.0, 110.0, "")


@pytest.mark.parametrize("pick, miss", [("first_meeting_rr", "RR_LT_MIN"), ("nearest_strict", "NO_TARGET")])
def test_tp_range_pool_without_a_range_fails_closed(monkeypatch, pick, miss):
    assert _same(_targets(monkeypatch, RANGE, pick).pick(0, 1, 101.0, 2.0, 101.5), (math.nan, math.nan, miss))


def test_tp_other_pools_ignore_the_range(monkeypatch):
    levels = [(104.0, "OB"), (107.0, "OB")]
    for rng in ((110.0, 100.0), (math.nan, math.nan)):
        tg = _targets(monkeypatch, ["OB", "BB", "FVG"], levels=levels)
        assert tg.pick(0, 1, 101.0, 2.0, 101.5, rng=rng) == (104.0, 107.0, "")


# ---- recipe schema -------------------------------------------------------------------------------------------------

def _raw(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _sweep(pool=None, **trigger):
    """sweep_1h with ``trigger.kind`` prior_day_deviation (and ``trigger`` edits); tp.pool ``pool`` if given."""
    raw = copy.deepcopy(_raw(ROOT / "recipes" / "sweep_1h.yaml"))
    raw["trigger"].update(kind=KIND, **trigger)
    if pool is not None:
        raw["tp"]["pool"] = list(pool)
    return raw


NULL_TRIGGER = dict(kind=KIND, tf="1h", swing_len=5, wait_bars=None, body_max=None, wick_mult=None, wick_min=None,
                    sweep_tf=None, disp_bars=None)
REQUEST_BASES = {"e2-i7-s2-levels-1": "wick_4h", "e2-i7-s2-levels-2": "gen/e2-i6-comparator-3"}
REQUEST_HASHES = {"e2-i7-s2-levels-1": "4e90eeec0e98", "e2-i7-s2-levels-2": "77d15af9cf2c"}


def _request_raw(name):
    """The request recipe from its tracked base: -1 = wick_4h with the trigger, structure choch 12 h, entry choch_ob
    touch, sl anchor ext and the range pool; -2 = e2-i6-comparator-3 with the trigger and the range pool."""
    raw = _raw(ROOT / "recipes" / f"{REQUEST_BASES[name]}.yaml")
    raw.pop("meta", None)
    raw["name"] = name
    raw["trigger"] = dict(NULL_TRIGGER)
    raw["tp"]["pool"] = list(RANGE)
    if name.endswith("-1"):
        raw["structure"] = {"kind": "choch", "window_h": 12}
        raw["entry"] = {"zone": "choch_ob", "price": "touch"}
        raw["sl"]["anchor"] = "ext"
    return raw


def test_enum_values_are_appended_last():
    # squeeze_breakout (tests/test_part_squeeze_breakout.py) is appended after it; the first six keep their order
    assert TRIGGER_KINDS[:6] == ("htf_wick", "htf_sweep", "pin_sweep", "asian_range_sweep", "bos_displacement", KIND)
    assert TP_POOL == ("OB", "BB", "FVG", "HTF_LIQ", "LIQ", "EQ", "RANGE_EQ", "RANGE_EXT")


@pytest.mark.parametrize("name", sorted(PINNED_HASHES))
def test_every_tracked_recipe_keeps_its_hash(name):
    assert recipe_hash(load_recipe(ROOT / "recipes" / f"{name}.yaml")) == PINNED_HASHES[name]


@pytest.mark.parametrize("name", sorted(PORTED))
def test_the_ported_recipes_keep_their_hash(name):
    assert recipe_hash(load_recipe(ROOT / "recipes" / f"{name}.yaml")) == PORTED[name]


@pytest.mark.parametrize("tf", ["3m", "5m", "15m", "1h", "4h"])
def test_kind_loads_with_every_optional_key_null(tf):
    r = parse_recipe(_sweep(tf=tf))
    assert r.trigger == _trig(tf)
    base = load_recipe(ROOT / "recipes" / "sweep_1h.yaml")
    assert recipe_hash(r) != recipe_hash(base) == "3232a3fd1675"
    assert diff_recipes(base, r) == [("trigger.kind", "htf_sweep", KIND)] + \
        ([("trigger.tf", "1h", tf)] if tf != "1h" else [])


def test_a_daily_trigger_tf_is_rejected():
    with pytest.raises(ValueError, match=r"trigger\.tf: trigger kind 'prior_day_deviation' needs a bar shorter than "
                                         r"1d that divides 1d.*got '1d'"):
        parse_recipe(_sweep(tf="1d"))


@pytest.mark.parametrize("key", sorted(OPTIONAL))
def test_optional_trigger_keys_must_be_null(key):
    with pytest.raises(ValueError, match=rf"trigger\.{key}: not used by trigger kind 'prior_day_deviation'; must be "
                                         r"null"):
        parse_recipe(_sweep(**{key: OPTIONAL[key]}))


def test_swing_len_stays_required_and_positive():
    with pytest.raises(ValueError, match=r"trigger\.swing_len: must be > 0"):
        parse_recipe(_sweep(swing_len=0))
    raw = _sweep()
    del raw["trigger"]["swing_len"]
    with pytest.raises(ValueError, match=r"trigger\.swing_len: missing key"):
        parse_recipe(raw)


@pytest.mark.parametrize("pool", [["RANGE_EQ"], ["RANGE_EXT"], ["OB", "RANGE_EQ", "RANGE_EXT"], RANGE])
def test_range_tags_load_with_the_kind(pool):
    r = parse_recipe(_sweep(pool))
    assert r.tp.pool == tuple(pool)
    assert recipe_hash(r) != recipe_hash(parse_recipe(_sweep()))


@pytest.mark.parametrize("kind_path", ["sweep_1h", "wick_4h", "pin_fvg_touch", "gen/e2-i5-s1-structure-1"])
@pytest.mark.parametrize("tag", RANGE)
def test_range_tags_need_the_kind(kind_path, tag):
    raw = copy.deepcopy(_raw(ROOT / "recipes" / f"{kind_path}.yaml"))
    raw["tp"]["pool"] = ["OB", tag]
    kind = raw["trigger"]["kind"]
    with pytest.raises(ValueError, match=rf"tp\.pool: \['{tag}'\] needs trigger\.kind 'prior_day_deviation'.*"
                                         rf"got '{kind}'"):
        parse_recipe(raw)


def test_range_tags_are_still_pool_values():
    with pytest.raises(ValueError, match=r"tp\.pool: invalid pool"):
        parse_recipe(_sweep(["RANGE_EQ", "RANGE_EQ"]))
    with pytest.raises(ValueError, match=r"tp\.pool: invalid pool"):
        parse_recipe(_sweep(["RANGE_MID"]))


def test_every_problem_is_listed():
    with pytest.raises(ValueError) as e:
        parse_recipe(_sweep(tf="1d", body_max=0.4, sweep_tf="15m"))
    msg = str(e.value)
    assert all(s in msg for s in ("trigger.tf: trigger kind 'prior_day_deviation'", "trigger.body_max: not used",
                                  "trigger.sweep_tf: not used"))
    raw = copy.deepcopy(_raw(ROOT / "recipes" / "sweep_1h.yaml"))
    raw["tp"]["pool"] = list(RANGE)
    raw["trigger"]["swing_len"] = 0
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    assert "tp.pool: ['RANGE_EQ', 'RANGE_EXT'] needs" in str(e.value) and "trigger.swing_len: must be > 0" in \
        str(e.value)


@pytest.mark.parametrize("name", sorted(REQUEST_BASES))
def test_request_construction_hashes(name):
    r = parse_recipe(_request_raw(name))
    assert recipe_hash(r) == REQUEST_HASHES[name]
    base = load_recipe(ROOT / "recipes" / f"{REQUEST_BASES[name]}.yaml")
    assert recipe_hash(base) == PINNED_HASHES[REQUEST_BASES[name]]
    want = {"name", "tp.pool", "trigger.kind", "trigger.body_max", "trigger.wick_mult", "trigger.wick_min"}
    want |= ({"trigger.tf", "trigger.wait_bars", "structure.kind", "structure.window_h", "entry.zone", "sl.anchor"}
             if name.endswith("-1") else {"trigger.sweep_tf", "trigger.disp_bars"})
    assert {p for p, _, _ in diff_recipes(base, r)} == want


@pytest.mark.parametrize("name", sorted(REQUEST_BASES))
def test_request_recipes_validate_and_equal_their_construction(name, capsys):
    path = GEN / f"{name}.yaml"
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    r = load_recipe(path)
    assert r == parse_recipe(_request_raw(name)) and diff_recipes(r, parse_recipe(_request_raw(name))) == []
    assert r.meta == {"hypothesis": "H-e2-i7-15m-1", "base": REQUEST_BASES[name].split("/")[-1],
                      "agent": "s2-levels"}
    assert main(["validate", str(path)]) == 0
    assert capsys.readouterr().out == f"ok {path.as_posix()} {name} {REQUEST_HASHES[name]}\n"


def test_cli_validate_and_diff(tmp_path, capsys):
    p = tmp_path / "sweep_1h.yaml"                     # validate wants name == file stem
    p.write_text(yaml.safe_dump(_sweep(RANGE), sort_keys=False), encoding="utf-8")
    assert main(["validate", str(p)]) == 0
    capsys.readouterr()
    assert main(["diff", str(ROOT / "recipes" / "sweep_1h.yaml"), str(p)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == [
        'tp.pool: ["OB", "BB", "FVG", "HTF_LIQ", "LIQ", "EQ"] -> ["RANGE_EQ", "RANGE_EXT"]',
        'trigger.kind: "htf_sweep" -> "prior_day_deviation"']
    (tmp_path / "bad").mkdir()
    bad = tmp_path / "bad" / "sweep_1h.yaml"
    bad.write_text(yaml.safe_dump(_sweep(tf="1d"), sort_keys=False), encoding="utf-8")
    assert main(["validate", str(bad)]) == 1


def test_no_extra_interval():
    for name in REQUEST_BASES:
        r = parse_recipe(_request_raw(name))
        for tf in ("15m", "5m", "3m"):
            want = [tf, "1h", "1d"] if name.endswith("-1") else [tf, "1h", "15m", "4h"]
            assert required_intervals(r, tf) == list(dict.fromkeys(want))


# ---- the engine ----------------------------------------------------------------------------------------------------

def _stub_run(monkeypatch, recipe, d, zone_px, close):
    """A stub run on one closed 15m bar (ATR 1) whose zone is a limit at ``zone_px``."""
    zone = Zone(zone_px + 0.1, zone_px, zone_px) if d == 1 else Zone(zone_px, zone_px - 0.1, zone_px)
    monkeypatch.setattr(entry_part, "find_zone", lambda cfg, ch, i, s, brk: zone)
    run = core._Run.__new__(core._Run)
    run.r, run.rule, run.entry_ms, run.kronos = recipe, "through", M15, None
    run.ch = SimpleNamespace(t=np.array([_at(4)], dtype=np.int64), c=np.array([close]), atr14=np.ones(1))
    run.funnel, run.cands, run.pending, run.events = Counter(), [], [], []
    run.targets = _targets(monkeypatch, recipe.tp.pool, recipe.tp.pick, recipe.tp.min_rr)
    return run


@pytest.mark.parametrize("d, ext, px, close, want", [(-1, 110.5, 109.0, 108.5, (105.0, 100.0)),   # stop 111: risk 2
                                                     (1, 99.5, 101.0, 101.5, (105.0, 110.0))])    # stop 99
def test_arming_passes_the_setups_range_to_the_pick(monkeypatch, d, ext, px, close, want):
    rec = parse_recipe({**_request_raw("e2-i7-s2-levels-1"), "filters": {}})        # sl ext + 0.5 ATR, min_rr 1.5
    s = Setup(d, 7, ext, 0, 0, 0, 0, level=110.0 if d == -1 else 100.0, range_hi=110.0, range_lo=100.0)
    run = _stub_run(monkeypatch, rec, d, px, close)
    run.arm(0, s, None)
    assert dict(run.funnel) == {"ARMED": 1}
    (e,) = run.events
    assert (e["dir"], e["limit"], e["sl"], e["tp1"], e["tp2"]) == (d, px, ext + d * -0.5, *want)
    no_range = Setup(d, 7, ext, 0, 0, 0, 0)
    run = _stub_run(monkeypatch, rec, d, px, close)
    run.arm(0, no_range, None)
    assert dict(run.funnel) == {"RR_LT_MIN": 1} and run.events == []


def _path_bars(points, n, open_px, pad=0.2):
    closes = np.interp(np.arange(n), *zip(*points))
    rows = []
    for c in closes:
        rows.append((open_px, max(open_px, c) + pad, min(open_px, c) - pad, c))
        open_px = c
    return rows


def _smoke_data(mirror=False):
    """15m bars from D-1 00:00 to D 14:45 and their 1h aggregate. D-1 dips to 99.5 and rallies to 125.2 (PDL / PDH);
    D's bars before 09:00 stay inside it (low 100.0). 08:15 makes an internal swing high 104.7, 09:15 a bearish
    internal break sweeping to 98: the 09:00 1h bar (high 103, low 98, close 101.5) is the long deviation below PDL;
    10:30 closes 105 above 104.7, the bullish internal CHoCH whose OB is the 09:15 candle (102.5 / 98); 11:00 pulls
    back to 102.0 (fill at 102.5) and 11:30 trades to 97.3. ``mirror``: reflected at 100 (the short)."""
    rows = _path_bars([(0, 104.4), (20, 99.7), (48, 125.0), (95, 105.2)], 96, 104.2)
    rows += _path_bars([(0, 105.2), (7, 109.8), (15, 100.2), (23, 106.8), (27, 104.6)], 28, rows[-1][3])
    rows += [                                                                       # D 07:00 - 11:45 (o, h, l, c)
        (104.6, 104.7, 103.4, 103.5), (103.5, 103.6, 102.6, 102.7), (102.7, 102.8, 102.3, 102.4),
        (102.4, 102.5, 102.0, 102.2), (102.2, 103.6, 102.1, 103.5), (103.5, 104.7, 103.4, 104.5),
        (104.5, 104.5, 103.6, 103.7), (103.7, 103.8, 102.8, 102.9), (102.9, 103.0, 102.2, 102.4),
        (102.4, 102.5, 98.0, 99.0), (99.0, 100.8, 98.8, 100.5), (100.5, 101.7, 100.3, 101.5),
        (101.5, 102.7, 101.3, 102.5), (102.5, 103.8, 102.4, 103.6), (103.6, 105.2, 103.4, 105.0),
        (105.0, 105.1, 103.9, 104.0), (104.0, 104.1, 102.0, 102.3), (102.3, 102.4, 99.0, 99.2),
        (99.2, 99.3, 97.3, 97.5), (97.5, 97.6, 96.9, 97.0)]
    rows += [(97.0, 97.3, 96.8, 97.1)] * 12                                         # D 12:00 - 14:45
    t = _at(0, day=-1) + M15 * np.arange(len(rows), dtype=np.int64)
    m15 = pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=pd.Index(t, name="t"))
    if mirror:
        m15 = pd.DataFrame({"open": 200.0 - m15["open"], "high": 200.0 - m15["low"], "low": 200.0 - m15["high"],
                            "close": 200.0 - m15["close"]}, index=m15.index)
    m15["volume"] = 1.0
    h1 = m15.groupby(m15.index // H * H).agg({"open": "first", "high": "max", "low": "min", "close": "last",
                                              "volume": "sum"})
    h1.index = pd.Index(h1.index.to_numpy(dtype=np.int64), name="t")
    return {"15m": m15, "1h": h1}


def _smoke_recipe():
    return parse_recipe({**_request_raw("e2-i7-s2-levels-1"), "filters": {}})    # -1 without bias_1d (no 1d data)


@pytest.mark.parametrize("mirror", [False, True])
def test_smoke_data_prior_range_and_setup(mirror):
    data = _smoke_data(mirror)
    h1, t = data["1h"], data["15m"].index.to_numpy(dtype=np.int64)
    prior = h1[h1.index < _at(0)]
    pdh, pdl = float(prior["high"].max()), float(prior["low"].min())
    assert len(prior) == 24 and (pdh, pdl) == pytest.approx((200.0 - 99.5, 200.0 - 125.2) if mirror
                                                            else (125.2, 99.5))
    d = -1 if mirror else 1
    setups, funnel = build_setups(_trig(), "15m", t, data)
    want = _setup(d, _at(9), 102.0 if mirror else 98.0, pdh if mirror else pdl, t, _at(10), hi=pdh, lo=pdl)
    assert setups == [want] and {k: v for k, v in funnel.items() if v} == FIRST


@pytest.mark.parametrize("mirror", [False, True])
@pytest.mark.parametrize("rule", ["through", "touch"])
def test_engine_smoke_arms_at_eq_with_the_opposite_extreme_next(mirror, rule):
    data = _smoke_data(mirror)
    (s,) = build_setups(_trig(), "15m", data["15m"].index.to_numpy(dtype=np.int64), data)[0]
    res = run_symbol(_smoke_recipe(), RunConfig(entry_tf="15m", fill_rule=rule), data, "TESTUSDT")
    armed = [e for e in res.events if e["kind"] == "ARMED"]
    d, px = s.dir, 97.5 if mirror else 102.5                                       # the 09:15 OB's near edge
    assert [(e["t"], e["dir"], e["limit"], e["src"]) for e in armed] == [(_at(10, 30), d, px, "choch_ob")]
    ch = chart.build(data["15m"], "TESTUSDT", "15m")
    i = _i(ch.t, _at(10, 30))
    (e,) = armed
    assert e["sl"] == pytest.approx(s.ext - d * 0.5 * ch.atr14[i])               # sl anchor ext, buffer 0.5 ATR
    assert (e["tp1"], e["tp2"]) == ((s.range_hi + s.range_lo) / 2, s.range_lo if d == -1 else s.range_hi)
    assert abs(e["tp1"] - px) >= 1.5 * abs(px - e["sl"])
    assert res.funnel["SEEN"] == res.funnel["ARMED"] == res.funnel["FILLED"] == 1
    assert {k: res.funnel.get(k, 0) for k in KEYS} == {NO_PRIOR_RANGE: 1, NO_DEVIATION: 0}
    (tr,) = res.trades
    assert (tr.dir, tr.open_t, tr.entry, tr.tp1, tr.tp2) == (d, _at(11), px, e["tp1"], e["tp2"])


def test_engine_a_dropped_setup_is_never_seen():
    data = _smoke_data()
    data["15m"] = data["15m"].drop(index=_at(10))                                   # no entry bar at the 09:00 close
    res = run_symbol(_smoke_recipe(), RunConfig(entry_tf="15m"), data, "TESTUSDT")
    assert "SEEN" not in res.funnel and res.trades == []
    assert {k: res.funnel.get(k, 0) for k in KEYS} == {NO_PRIOR_RANGE: 1, NO_DEVIATION: 0}


def _fixture(intervals, symbol):
    return {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in intervals}


@pytest.mark.parametrize("name, entry_tf", [("e2-i7-s2-levels-1", "15m"), ("e2-i7-s2-levels-1", "5m"),
                                            ("e2-i7-s2-levels-2", "15m")])
def test_run_symbol_funnel_counts_equal_build_setups(name, entry_tf):
    rec, cfg = parse_recipe(_request_raw(name)), RunConfig(entry_tf=entry_tf)
    for symbol in SYMBOLS:
        data = _fixture(required_intervals(rec, entry_tf), symbol)
        t = data[entry_tf].index.to_numpy(dtype=np.int64)
        setups, funnel = build_setups(rec.trigger, entry_tf, t, data)
        res = run_symbol(rec, cfg, data, symbol)
        assert funnel[NO_PRIOR_RANGE] and funnel[NO_DEVIATION] and setups, symbol
        assert {k: res.funnel.get(k, 0) for k in KEYS} == {k: funnel[k] for k in KEYS}, symbol
        assert res.funnel["SEEN"] == len(setups), symbol


def test_engine_targets_are_the_armed_setups_range(monkeypatch):
    """Request -1 on both fixtures at 15m: every pick receives a registered setup's (range_hi, range_lo), and every
    armed pair is (EQ, the opposite extreme) or a single opposite extreme."""
    calls, orig = [], Targets.pick

    def spy(self, i, d, entry, risk, close, rng=(math.nan, math.nan)):
        out = orig(self, i, d, entry, risk, close, rng=rng)
        calls.append((d, rng, out))
        return out

    monkeypatch.setattr(Targets, "pick", spy)
    rec, n_armed, n_eq = parse_recipe(_request_raw("e2-i7-s2-levels-1")), 0, 0
    for symbol in SYMBOLS:
        calls.clear()
        data = _fixture(required_intervals(rec, "15m"), symbol)
        setups, _ = build_setups(rec.trigger, "15m", data["15m"].index.to_numpy(dtype=np.int64), data)
        res = run_symbol(rec, RunConfig(entry_tf="15m"), data, symbol)
        ranges = {(s.range_hi, s.range_lo) for s in setups}
        assert calls and all(rng in ranges for _, rng, _ in calls), symbol
        for d, (hi, lo), (tp1, tp2, miss) in calls:
            ext = lo if d == -1 else hi
            if not miss:
                assert (tp1, tp2) == ((hi + lo) / 2, ext) or (tp1 == ext and math.isnan(tp2)), symbol
                n_eq += tp1 == (hi + lo) / 2
        armed = [e for e in res.events if e["kind"] == "ARMED"]
        assert len(armed) == sum(not out[2] for _, _, out in calls) == res.funnel.get("ARMED", 0), symbol
        n_armed += len(armed)
    assert n_armed > 0 and n_eq > 0


# ---- look-ahead ----------------------------------------------------------------------------------------------------

CUTS = 20                                               # per (trigger TF, entry TF) and fixture
LOOKAHEAD = [("1h", "15m"), ("1h", "5m"), ("15m", "15m"), ("4h", "15m")]


def _truncate(data, cut):
    """Every interval: only the bars closed by ``cut``."""
    return {iv: df[df.index + TF_MS[iv] <= cut] for iv, df in data.items()}


def _cut_bars(marked, n):
    """CUTS distinct entry bars: up to CUTS // 2 of the bars ``marked`` (and the bar before each), the rest an even
    grid from 10 %."""
    picks = set()
    for j in np.linspace(0, len(marked) - 1, min(CUTS // 4, len(marked))).astype(int):
        picks |= {marked[j], marked[j] - 1}
    m = CUTS - len(picks)
    while len(cuts := picks | {int(k) for k in np.linspace(n // 10, n - 2, m).astype(int)}) < CUTS:
        m += 1
    return sorted(c for c in cuts if 0 <= c < n)


@pytest.mark.parametrize("trig_tf, entry_tf", LOOKAHEAD)
def test_setups_do_not_depend_on_later_bars(trig_tf, entry_tf):
    """Cuts on registration bars, the bar before each, and a grid: the setups registered by the cut (every interval
    truncated to the bars closed by it) are those of the full run."""
    trig, on_cut = _trig(trig_tf), 0
    for symbol in SYMBOLS:
        data = _fixture(dict.fromkeys([entry_tf, trig_tf]), symbol)
        t = data[entry_tf].index.to_numpy(dtype=np.int64)
        full, funnel = build_setups(trig, entry_tf, t, data)
        assert {s.dir for s in full} == {1, -1} and funnel[NO_PRIOR_RANGE] and funnel[NO_DEVIATION], symbol
        cuts = _cut_bars(sorted({s.reg_i for s in full}), len(t))
        assert len(cuts) >= 20, symbol
        for k in cuts:
            part, _ = build_setups(trig, entry_tf, t[:k + 1], _truncate(data, int(t[k]) + TF_MS[entry_tf]))
            assert part == [s for s in full if s.reg_i <= k], (symbol, k)
            on_cut += sum(s.reg_i == k for s in part)
    assert on_cut > 0


@pytest.mark.parametrize("symbol", SYMBOLS)
def test_cutting_the_trigger_frame_after_bar_k_keeps_every_setup_keyed_up_to_it(symbol):
    data = _fixture(["15m", "1h"], symbol)
    t, h1 = data["15m"].index.to_numpy(dtype=np.int64), data["1h"]
    tt = h1.index.to_numpy(dtype=np.int64)
    full, _ = build_setups(_trig(), "15m", t, data)
    keyed = sorted({int(np.searchsorted(tt, s.key)) for s in full})
    ks = {keyed[j] for j in np.linspace(0, len(keyed) - 1, 10).astype(int)}
    ks |= {k - 1 for k in ks} | {int(k) for k in np.linspace(len(tt) // 10, len(tt) - 2, 12).astype(int)}
    assert len(ks) >= 20
    for k in sorted(ks):
        part, _ = build_setups(_trig(), "15m", t, {"1h": h1.iloc[:k + 1]})
        assert part == [s for s in full if s.key <= tt[k]], (symbol, k)


def _key(t):
    return (t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r, t.why,
            t.legs, t.src)


def _engine_recipe(name, open_gates):
    """The request recipe; ``open_gates`` drops its filters (the 4h ATR regime needs 500 4h bars), so -2 also arms on
    the short fixtures."""
    raw = _request_raw(name)
    if open_gates:
        raw["filters"] = {}
    return parse_recipe(raw)


@pytest.mark.parametrize("name, open_gates, entry_tf", [("e2-i7-s2-levels-1", False, "15m"),
                                                        ("e2-i7-s2-levels-1", False, "5m"),
                                                        ("e2-i7-s2-levels-2", True, "15m")])
def test_truncating_future_bars_leaves_closed_trades_unchanged(name, open_gates, entry_tf):
    """Both fixtures, cuts on the ARMED bars (and the bar before each) and a grid: trades closed before each cut and
    the limits (with their range targets) armed by it are those of the full run."""
    rec = _engine_recipe(name, open_gates)
    cfg = RunConfig(entry_tf=entry_tf)
    n_trades = n_armed = n_cuts = 0
    for symbol in SYMBOLS:
        data = _fixture(required_intervals(rec, cfg.entry_tf), symbol)
        t = data[cfg.entry_tf].index.to_numpy(dtype=np.int64)
        res = run_symbol(rec, cfg, data, symbol)
        full = [_key(x) for x in res.trades]
        armed = [e for e in res.events if e["kind"] == "ARMED"]
        n_trades += len(full)
        marked = sorted({_i(t, e["t"]) for e in armed})
        grid = np.linspace(len(t) // 4, len(t) - 2, 10).astype(int)
        for k in sorted({*marked[:5], *(i - 1 for i in marked[:5]), *grid}):
            cut = int(t[k]) + TF_MS[cfg.entry_tf]
            part = run_symbol(rec, cfg, _truncate(data, cut), symbol)
            assert [x for x in [_key(x) for x in part.trades] if x[1] < t[k]] == [x for x in full if x[1] < t[k]]
            want = [e for e in armed if e["t"] <= t[k]]
            assert [e for e in part.events if e["kind"] == "ARMED"] == want, (symbol, k)
            n_armed, n_cuts = n_armed + len(want), n_cuts + 1
    assert n_cuts >= 20 and n_armed > 0 and n_trades > 0
