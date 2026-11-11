"""Part ``trigger.kind: asian_range_sweep`` (H-e2-i1-seed-2): the Asian range swept in the London window, close back
inside — the §4.2 reversal reading (wick above the Asian high + close back inside -> short, below the low -> long).

Fixed clock (not recipe keys): ASIA = [0, 8) h UTC, LONDON = [8, 13) h UTC, hour = (t // 1 h) % 24 of the bar open.
Per UTC day D, on the closed ``trigger.tf`` bars (``trigger.tf`` <= 1h): the Asian range is max(high) / min(low) of
the bars of D opening in [0, 8); it is defined only when all 8 h / trigger.tf of them are present and high > low,
otherwise the day counts NO_ASIAN_RANGE (once, when D has at least one bar opening in [8, 13)) and emits nothing. A bar
k of D opening in [8, 13): SHORT when high > range high and close < range high, LONG when low < range low and close >
range low (strict; both -> the short). Every qualifying bar emits a Setup in the htf_sweep shape (key = anchor_t =
t[k], ext = the bar's high / low, level = the swept range side, registered on the entry bar opening at t[k] +
trigger.tf, dropped when there is none); a day with a defined range and no qualifying bar counts NO_MANIPULATION.
The optional trigger keys must be null; swing_len stays the required int > 0 (unused by the trigger)."""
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
from u2algo.engine import core
from u2algo.engine.core import RunConfig, required_intervals, run_symbol
from u2algo.parts.trigger import NO_ASIAN_RANGE, NO_MANIPULATION, Setup, build_setups
from u2algo.recipe import TRIGGER_KINDS, Trigger, diff_recipes, load_recipe, parse_recipe, recipe_hash
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
GEN = ROOT / "recipes" / "gen"
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
KIND = "asian_range_sweep"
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
    "pin_fvg_ce": "afa1e4be0f4b", "pin_fvg_touch": "4576b9ac17f4", "sweep_1h": "3232a3fd1675",
    "wick_4h": "2f7ff8bf04e4"}
PORTED = {"wick_4h": "2f7ff8bf04e4", "sweep_1h": "3232a3fd1675", "pin_fvg_touch": "4576b9ac17f4",
          "pin_fvg_ce": "afa1e4be0f4b"}
OPTIONAL = {"wait_bars": 6, "body_max": 0.4, "wick_mult": 1.5, "wick_min": 0.4, "sweep_tf": "15m", "disp_bars": 4}
D0 = 1756684800000                                      # 2025-09-01 00:00 UTC
MIN = 60_000
HOUR, DAY = TF_MS["1h"], TF_MS["1d"]


def _at(hh, mm=0, day=0):
    return D0 + day * DAY + hh * HOUR + mm * MIN


def _trig(tf="1h", **kw):
    return Trigger(**{"kind": KIND, "tf": tf, "swing_len": 5, "wait_bars": None, "body_max": None, "wick_mult": None,
                      "wick_min": None, "sweep_tf": None, "disp_bars": None, **kw})


def _inside(hi, lo):
    mid = (hi + lo) / 2
    return (mid + 1.0, mid - 1.0, mid)                  # (high, low, close) strictly inside the range


def _day(tf="1h", day=0, hi=110.0, lo=100.0, until_h=24):
    """Bars (open -> (high, low, close)) of ``day`` from 00:00 to ``until_h``: every bar inside [lo, hi]; the first
    Asian bar reaches ``hi``, the last one ``lo``."""
    ms, (bh, bl, bc) = TF_MS[tf], _inside(hi, lo)
    bars = {_at(0, day=day) + j * ms: (bh, bl, bc) for j in range(until_h * HOUR // ms)}
    bars[_at(0, day=day)] = (hi, bl, bc)
    bars[_at(8, day=day) - ms] = (bh, lo, bc)
    return bars


def _frame(bars):
    t = np.array(sorted(bars), dtype=np.int64)
    h, l, c = (np.array([bars[x][k] for x in t], dtype=float) for k in range(3))
    return pd.DataFrame({"open": c, "high": h, "low": l, "close": c, "volume": 1.0}, index=pd.Index(t, name="t"))


def _entry(tf="15m", start=None, end=None):
    start = _at(0) if start is None else start
    end = _at(0, day=1) if end is None else end
    return np.arange(start, end, TF_MS[tf], dtype=np.int64)


def _run(bars, tf="1h", entry_tf="15m", t=None):
    t = _entry(entry_tf, min(bars), max(bars) + TF_MS[tf]) if t is None else t
    setups, funnel = build_setups(_trig(tf), entry_tf, t, {tf: _frame(bars)})
    return setups, {k: v for k, v in funnel.items() if v}, t


def _i(t, at):
    i = int(np.searchsorted(t, at))
    assert t[i] == at
    return i


def _setup(d, key, ext, level, t, reg_at):
    i = _i(t, reg_at)
    return Setup(d, key, ext, key, i, i, i, level=level)


# ---- the part: per-day Asian range, London-window reclaim ----------------------------------------------------------

def test_long_wick_below_the_asian_low_closing_back_inside():
    bars = _day()
    bars[_at(9)] = (108.0, 98.0, 101.0)
    setups, funnel, t = _run(bars)
    assert setups == [_setup(1, _at(9), 98.0, 100.0, t, _at(10))] and funnel == {}
    (s,) = setups
    assert (s.dir, s.key, s.ext, s.level, s.anchor_t, t[s.reg_i]) == (1, _at(9), 98.0, 100.0, _at(9), _at(10))
    assert s.reg_i == s.act_i == s.win_i and s.window == () and s.fail == "" and s.fail_i == -1


def test_short_wick_above_the_asian_high_closing_back_inside():
    bars = _day()
    bars[_at(10)] = (112.0, 105.0, 109.0)
    setups, funnel, t = _run(bars)
    assert setups == [_setup(-1, _at(10), 112.0, 110.0, t, _at(11))] and funnel == {}


@pytest.mark.parametrize("bar", [(112.0, 105.0, 111.0), (105.0, 98.0, 99.0)])
def test_a_close_beyond_the_range_is_a_breakout_not_a_setup(bar):
    bars = _day()
    bars[_at(9)] = bar
    setups, funnel, _ = _run(bars)
    assert setups == [] and funnel == {NO_MANIPULATION: 1}


@pytest.mark.parametrize("bar, d", [((112.0, 98.0, 111.0), 1),    # closes above the high: only the long side holds
                                    ((112.0, 98.0, 99.0), -1)])  # closes below the low: only the short side holds
def test_an_outside_bar_closing_beyond_one_side_is_read_on_the_other(bar, d):
    bars = _day()
    bars[_at(9)] = bar
    setups, funnel, t = _run(bars)
    assert setups == [_setup(d, _at(9), 98.0 if d == 1 else 112.0, 100.0 if d == 1 else 110.0, t, _at(10))]
    assert funnel == {}


@pytest.mark.parametrize("bar", [(110.0, 104.0, 109.0),      # high exactly the range high
                                 (112.0, 104.0, 110.0),      # close exactly the range high
                                 (106.0, 100.0, 101.0),      # low exactly the range low
                                 (106.0, 98.0, 100.0)])      # close exactly the range low
def test_comparisons_are_strict(bar):
    bars = _day()
    bars[_at(9)] = bar
    setups, funnel, _ = _run(bars)
    assert setups == [] and funnel == {NO_MANIPULATION: 1}


def test_the_07_00_bar_belongs_to_the_range():
    bars = _day()
    bars[_at(7)] = (112.0, 104.0, 109.0)                # a wick and a close back inside, but in the Asian window
    setups, funnel, t = _run(bars)
    assert setups == [] and funnel == {NO_MANIPULATION: 1}
    bars[_at(9)] = (111.0, 104.0, 109.0)                # beyond 110, not beyond the range high 112
    assert _run(bars)[0] == []
    bars[_at(9)] = (113.0, 104.0, 111.0)                # beyond 112, close back inside 112
    assert _run(bars)[0] == [_setup(-1, _at(9), 113.0, 112.0, t, _at(10))]


@pytest.mark.parametrize("hh, reg", [(8, _at(9)), (12, _at(13)), (13, None), (14, None), (23, None)])
@pytest.mark.parametrize("d", [1, -1])
def test_london_window_bounds_1h(hh, reg, d):
    bars = _day()
    bars[_at(hh)] = (106.0, 98.0, 101.0) if d == 1 else (112.0, 104.0, 109.0)
    setups, funnel, t = _run(bars)
    if reg is None:
        assert setups == [] and funnel == {NO_MANIPULATION: 1}
    else:
        assert setups == [_setup(d, _at(hh), 98.0 if d == 1 else 112.0, 100.0 if d == 1 else 110.0, t, reg)]
        assert funnel == {}


@pytest.mark.parametrize("entry_tf", ["15m", "5m", "3m"])
@pytest.mark.parametrize("hh, mm, reg", [(8, 0, _at(8, 15)), (12, 45, _at(13)), (13, 0, None), (7, 45, None)])
def test_london_window_bounds_15m(entry_tf, hh, mm, reg):
    bars = _day("15m")
    if (hh, mm) == (7, 45):                             # the last Asian bar: part of the range, not a setup
        bars[_at(7, 45)] = (106.0, 98.0, 101.0)
        setups, funnel, _ = _run(bars, "15m", entry_tf)
        assert setups == [] and funnel == {NO_MANIPULATION: 1}
        return
    bars[_at(hh, mm)] = (106.0, 98.0, 101.0)
    setups, funnel, t = _run(bars, "15m", entry_tf)
    if reg is None:
        assert setups == [] and funnel == {NO_MANIPULATION: 1}
    else:
        assert setups == [_setup(1, _at(hh, mm), 98.0, 100.0, t, reg)] and funnel == {}


def test_the_15m_range_uses_the_32_bars_opening_00_00_to_07_45():
    bars = _day("15m")
    assert sum(_at(0) <= x < _at(8) for x in bars) == 32
    bars[_at(7, 45)] = (111.0, 100.0, 105.0)            # the 32nd bar sets the range high
    bars[_at(9, 30)] = (110.5, 104.0, 109.0)            # beyond 110, inside 111
    assert _run(bars, "15m")[0] == []
    bars[_at(9, 30)] = (111.5, 104.0, 110.5)
    setups, _, t = _run(bars, "15m")
    assert setups == [_setup(-1, _at(9, 30), 111.5, 111.0, t, _at(9, 45))]
    del bars[_at(7, 45)]                                # 31 Asian bars: no range
    setups, funnel, _ = _run(bars, "15m")
    assert setups == [] and funnel == {NO_ASIAN_RANGE: 1}


@pytest.mark.parametrize("tf, n", [("5m", 96), ("3m", 160)])
def test_short_trigger_tfs(tf, n):
    bars = _day(tf)
    assert sum(_at(0) <= x < _at(8) for x in bars) == n
    last = _at(13) - TF_MS[tf]
    bars[last] = (112.0, 104.0, 109.0)
    setups, funnel, t = _run(bars, tf, tf)
    assert setups == [_setup(-1, last, 112.0, 110.0, t, _at(13))] and funnel == {}
    del bars[_at(4)]
    setups, funnel, _ = _run(bars, tf, tf)
    assert setups == [] and funnel == {NO_ASIAN_RANGE: 1}


def test_each_day_has_its_own_range():
    bars = {**_day(day=0), **_day(day=1, hi=130.0, lo=120.0)}
    bars[_at(23, day=0)] = (115.0, 104.0, 109.0)        # beyond D's high, closes back inside, but at 23:00
    bars[_at(9, day=1)] = (115.0, 108.0, 112.0)         # beyond D's high, below D+1's range: neither reading
    bars[_at(11, day=1)] = (111.0, 105.0, 109.0)        # a short against D's range, below D+1's range
    setups, funnel, t = _run(bars)
    assert setups == [] and funnel == {NO_MANIPULATION: 2}
    bars[_at(10, day=1)] = (124.0, 118.0, 121.0)        # below D+1's low 120, back inside
    setups, funnel, t = _run(bars)
    assert setups == [_setup(1, _at(10, day=1), 118.0, 120.0, t, _at(11, day=1))]
    assert funnel == {NO_MANIPULATION: 1}


def test_zero_height_range_is_no_range():
    bars = {x: (100.0, 100.0, 100.0) for x in _day()}
    bars[_at(9)] = (101.0, 99.0, 100.0)
    setups, funnel, _ = _run(bars)
    assert setups == [] and funnel == {NO_ASIAN_RANGE: 1}


def test_incomplete_asian_session_is_no_range():
    bars = _day()
    bars[_at(9)] = (106.0, 98.0, 101.0)                 # would qualify
    del bars[_at(3)]
    setups, funnel, _ = _run(bars)
    assert setups == [] and funnel == {NO_ASIAN_RANGE: 1}
    bars[_at(3, 30)] = _inside(110.0, 100.0)            # an off-grid bar does not fill the 03:00 gap
    setups, funnel, _ = _run(bars)
    assert setups == [] and funnel == {NO_ASIAN_RANGE: 1}


def test_same_bar_double_sweep_emits_the_short_only():
    bars = _day()
    bars[_at(9)] = (112.0, 98.0, 105.0)
    setups, funnel, t = _run(bars)
    assert setups == [_setup(-1, _at(9), 112.0, 110.0, t, _at(10))] and funnel == {}


def test_every_qualifying_bar_emits_a_setup():
    bars = _day()
    bars[_at(9)] = (111.0, 104.0, 109.0)
    bars[_at(11)] = (113.0, 104.0, 108.0)
    bars[_at(12)] = (106.0, 99.0, 102.0)
    setups, funnel, t = _run(bars)
    assert setups == [_setup(-1, _at(9), 111.0, 110.0, t, _at(10)), _setup(-1, _at(11), 113.0, 110.0, t, _at(12)),
                      _setup(1, _at(12), 99.0, 100.0, t, _at(13))]
    assert funnel == {}


def test_a_later_same_side_sweep_replaces_the_pending_one():
    bars = _day()
    bars[_at(9)] = (111.0, 104.0, 109.0)
    bars[_at(11)] = (113.0, 104.0, 108.0)
    setups, _, _ = _run(bars)
    run = object.__new__(core._Run)                     # core._Run.register, structure choch, no bias filter
    run.r, run.bias, run.pending, run.funnel = SimpleNamespace(structure=SimpleNamespace(kind="choch")), None, [], \
        Counter()
    for s in setups:
        run.register(s.reg_i, s)
    assert run.pending == [setups[1]] and dict(run.funnel) == {"SEEN": 2, "REPLACED": 1}


def test_a_setup_needs_the_entry_bar_at_its_close():
    bars = _day()
    bars[_at(9)] = (106.0, 98.0, 101.0)
    t = _entry(end=_at(10))                             # the last entry bar opens 09:45: the 09:00 bar is not closed
    setups, funnel, _ = _run(bars, t=t)
    assert setups == [] and funnel == {}
    t = np.array([x for x in _entry() if x != _at(10)], dtype=np.int64)  # a gap at the bar's close
    assert _run(bars, t=t)[0] == []
    t = _entry(end=_at(10, 15))
    assert _run(bars, t=t)[0] == [_setup(1, _at(9), 98.0, 100.0, t, _at(10))]


def test_bars_after_08_00_never_change_the_range():
    bars = _day()
    bars[_at(9)] = (106.0, 98.0, 101.0)
    want, _, t = _run(bars)
    for hh in (8, 10, 11, 12, 13, 18):
        for bar in ((150.0, 104.0, 150.0), (106.0, 50.0, 50.0)):                  # breakouts, never setups
            moved = dict(bars)
            moved[_at(hh)] = bar
            assert _run(moved, t=t)[0] == want, (hh, bar)


def test_no_data_and_warm_up():
    empty = build_setups(_trig(), "15m", _entry(), {"1h": _frame(_day()).iloc[:0]})
    assert empty[0] == [] and dict(empty[1]) == {}
    bars = {x: v for x, v in {**_day(day=0), **_day(day=1)}.items() if x >= _at(3)}   # data opens 03:00 on D
    bars[_at(9, day=0)] = bars[_at(9, day=1)] = (106.0, 98.0, 101.0)
    setups, funnel, t = _run(bars)
    assert setups == [_setup(1, _at(9, day=1), 98.0, 100.0, t, _at(10, day=1))] and funnel == {NO_ASIAN_RANGE: 1}
    late = {x: v for x, v in bars.items() if x >= _at(8)}                 # data opens 08:00: no Asian bar at all
    assert _run(late)[1] == {NO_ASIAN_RANGE: 1}


def test_a_day_without_a_london_bar_counts_neither_key():
    bars = _day(until_h=8)                              # the data ends 08:00: a complete range, no bar in [8, 13)
    setups, funnel, _ = _run(bars, t=_entry())
    assert setups == [] and funnel == {}
    bars = {x: v for x, v in _day().items() if not _at(8) <= x < _at(13)}    # a gap over the whole window
    assert _run(bars)[:2] == ([], {})


def test_a_day_whose_window_is_cut_counts_what_it_saw():
    bars = _day(until_h=10)                             # 08:00, 09:00 seen, neither qualifies
    assert _run(bars, t=_entry())[:2] == ([], {NO_MANIPULATION: 1})


@pytest.mark.parametrize("entry_tf", ["15m", "5m", "3m"])
def test_registration_on_any_entry_tf(entry_tf):
    bars = _day()
    bars[_at(12)] = (106.0, 98.0, 101.0)
    setups, _, t = _run(bars, entry_tf=entry_tf)
    assert setups == [_setup(1, _at(12), 98.0, 100.0, t, _at(13))]


# ---- recipe schema -------------------------------------------------------------------------------------------------

def _raw(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _sweep(**trigger):
    raw = copy.deepcopy(_raw(ROOT / "recipes" / "sweep_1h.yaml"))
    raw["trigger"].update(kind=KIND, **trigger)
    return raw


def test_kind_is_listed_last():
    # bos_displacement (tests/test_part_bos_displacement.py) is appended after it; the first four keep their order
    assert TRIGGER_KINDS[:4] == ("htf_wick", "htf_sweep", "pin_sweep", KIND)


@pytest.mark.parametrize("name", sorted(PINNED_HASHES))
def test_every_tracked_recipe_keeps_its_hash(name):
    assert recipe_hash(load_recipe(ROOT / "recipes" / f"{name}.yaml")) == PINNED_HASHES[name]


@pytest.mark.parametrize("name", sorted(PORTED))
def test_the_ported_recipes_keep_their_hash(name):
    assert recipe_hash(load_recipe(ROOT / "recipes" / f"{name}.yaml")) == PORTED[name]


@pytest.mark.parametrize("tf", ["1h", "15m", "5m", "3m"])
def test_kind_loads_with_every_optional_key_null(tf):
    r = parse_recipe(_sweep(tf=tf))
    assert r.trigger == _trig(tf)
    base = load_recipe(ROOT / "recipes" / "sweep_1h.yaml")
    assert recipe_hash(r) != recipe_hash(base) == "3232a3fd1675"
    want = [("trigger.kind", "htf_sweep", KIND)] + ([("trigger.tf", "1h", tf)] if tf != "1h" else [])
    assert diff_recipes(base, r) == want


@pytest.mark.parametrize("tf", ["4h", "1d"])
def test_trigger_tf_above_1h_rejected(tf):
    with pytest.raises(ValueError, match=rf"trigger\.tf: trigger kind 'asian_range_sweep' needs .*got '{tf}'"):
        parse_recipe(_sweep(tf=tf))


@pytest.mark.parametrize("key", sorted(OPTIONAL))
def test_optional_trigger_keys_must_be_null(key):
    with pytest.raises(ValueError, match=rf"trigger\.{key}: not used by trigger kind 'asian_range_sweep'; must be null"):
        parse_recipe(_sweep(**{key: OPTIONAL[key]}))


def test_swing_len_stays_required_and_positive():
    with pytest.raises(ValueError, match=r"trigger\.swing_len: must be > 0"):
        parse_recipe(_sweep(swing_len=0))
    raw = _sweep()
    del raw["trigger"]["swing_len"]
    with pytest.raises(ValueError, match=r"trigger\.swing_len: missing key"):
        parse_recipe(raw)


def test_every_problem_is_listed():
    with pytest.raises(ValueError) as e:
        parse_recipe(_sweep(tf="4h", wait_bars=6, disp_bars=4))
    msg = str(e.value)
    assert all(s in msg for s in ("trigger.tf: trigger kind 'asian_range_sweep'", "trigger.wait_bars: not used",
                                  "trigger.disp_bars: not used"))


def test_cli_validate_and_diff(tmp_path, capsys):
    p = tmp_path / "sweep_1h.yaml"                     # validate wants name == file stem
    p.write_text(yaml.safe_dump(_sweep(tf="15m"), sort_keys=False), encoding="utf-8")
    assert main(["validate", str(p)]) == 0
    capsys.readouterr()
    assert main(["diff", str(ROOT / "recipes" / "sweep_1h.yaml"), str(p)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == ['trigger.kind: "htf_sweep" -> "asian_range_sweep"',
                                                        'trigger.tf: "1h" -> "15m"']
    (tmp_path / "bad").mkdir()
    bad = tmp_path / "bad" / "sweep_1h.yaml"
    bad.write_text(yaml.safe_dump(_sweep(tf="4h"), sort_keys=False), encoding="utf-8")
    assert main(["validate", str(bad)]) == 1


REQUEST = {"e2-i1-c3-po3-1": "1h", "e2-i1-c3-po3-2": "15m"}
REQUEST_WIN = {"start_h": 8, "end_h": 21}


@pytest.mark.parametrize("name", sorted(REQUEST))
def test_request_recipes_accept_the_trigger(name):
    """The request recipes also need ``lifecycle.close_at_utc_h`` (a separate part request): until it is built, the
    only problem left is that key; with it, ``validate`` exits 0. Without it, each recipe is sweep_1h plus this trigger
    and ``filters.session_utc`` {8, 21} (and trigger.tf 15m for -2)."""
    path = GEN / f"{name}.yaml"
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    try:
        load_recipe(path)
    except ValueError as e:
        assert [ln.strip() for ln in str(e).splitlines()[1:]] == ["- lifecycle.close_at_utc_h: unknown key"]
    else:
        assert main(["validate", str(path)]) == 0
    raw = _raw(path)
    raw["lifecycle"].pop("close_at_utc_h")
    r, base = parse_recipe(raw), load_recipe(ROOT / "recipes" / "sweep_1h.yaml")
    assert r.trigger == _trig(REQUEST[name])
    want = [("filters.session_utc", None, REQUEST_WIN), ("name", "sweep_1h", name), ("trigger.kind", "htf_sweep", KIND)]
    assert diff_recipes(base, r) == want + ([("trigger.tf", "1h", "15m")] if REQUEST[name] == "15m" else [])


# ---- the engine ----------------------------------------------------------------------------------------------------

def test_no_extra_interval_and_the_multiple_check():
    base = load_recipe(ROOT / "recipes" / "sweep_1h.yaml")
    for tf in ("15m", "5m", "3m"):
        assert required_intervals(parse_recipe(_sweep()), tf) == required_intervals(base, tf) == [tf, "1h", "1d"]
    assert required_intervals(parse_recipe(_sweep(tf="15m")), "15m") == ["15m", "1d"]
    for trig_tf, entry_tf in (("5m", "15m"), ("3m", "5m"), ("5m", "3m")):
        r = parse_recipe(_sweep(tf=trig_tf))
        data = {iv: _frame(_day()).iloc[:0] for iv in required_intervals(r, entry_tf)}
        with pytest.raises(ValueError, match=rf"trigger\.tf {trig_tf} is not a multiple of entry TF {entry_tf}"):
            run_symbol(r, RunConfig(entry_tf=entry_tf), data)


M15 = TF_MS["15m"]


def _path_bars(points, n, open_px, pad=0.2):
    closes = np.interp(np.arange(n), *zip(*points))
    rows = []
    for c in closes:
        rows.append((open_px, max(open_px, c) + pad, min(open_px, c) - pad, c))
        open_px = c
    return rows


def _smoke_data():
    """15m bars from D-1 00:00 to D 14:45 and their 1h aggregate. D-1 rallies 104 -> 115 and fades (a 15m swing high
    115.2 above). D's Asian range is 100 (03:45) - 110 (01:45); 08:15 makes an internal swing high 104.7 and 09:15 a
    bearish internal break (close 99 < the 07:45 low 102) sweeping to 98; the 09:00 1h bar (high 103, low 98, close
    101.5) is the London long; 10:30 closes 105 above 104.7: the bullish internal CHoCH whose OB is the 09:15 candle
    (102.5 / 98); 11:00 pulls back to 102.0 (fill at 102.5) and 11:30 trades through both stops."""
    rows = _path_bars([(0, 104.4), (48, 115.0), (95, 105.2)], 96, 104.2)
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
    m15["volume"] = 1.0
    h1 = m15.groupby(m15.index // HOUR * HOUR).agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
    h1.index = pd.Index(h1.index.to_numpy(dtype=np.int64), name="t")
    return {"15m": m15, "1h": h1}


def _smoke_recipe(anchor="min_ext_zone", window=REQUEST_WIN):
    raw = _sweep()
    raw["filters"] = {"session_utc": dict(window)}      # the request recipe -1 without bias_1d (no 1d data here)
    raw["sl"]["anchor"] = anchor
    return parse_recipe(raw)


def test_smoke_data_asian_range_and_setup():
    data = _smoke_data()
    h1 = data["1h"]
    asia = h1[(h1.index >= _at(0)) & (h1.index < _at(8))]
    assert len(asia) == 8 and (asia["high"].max(), asia["low"].min()) == pytest.approx((110.0, 100.0))
    assert tuple(h1.loc[_at(9), ["high", "low", "close"]]) == pytest.approx((103.0, 98.0, 101.5))
    t = data["15m"].index.to_numpy(dtype=np.int64)
    setups, funnel = build_setups(_trig(), "15m", t, data)
    assert setups == [_setup(1, _at(9), 98.0, 100.0, t, _at(10))]
    assert dict(funnel) == {NO_MANIPULATION: 1}                                    # D-1: breakouts only


@pytest.mark.parametrize("anchor, stop", [("min_ext_zone", 98.0 * (1 - 0.10 / 100)),   # min(ext 98, OB bottom 98)
                                          ("ext", 98.0 * (1 - 0.10 / 100)),
                                          ("level", 100.0 * (1 - 0.10 / 100))])        # the Asian low
@pytest.mark.parametrize("rule", ["through", "touch"])
def test_engine_smoke_long(anchor, stop, rule):
    res = run_symbol(_smoke_recipe(anchor), RunConfig(entry_tf="15m", fill_rule=rule), _smoke_data(), "TESTUSDT")
    armed = [e for e in res.events if e["kind"] == "ARMED"]
    assert [(e["t"], e["dir"], e["limit"], e["src"]) for e in armed] == [(_at(10, 30), 1, 102.5, "choch_ob")]
    assert armed[0]["sl"] == pytest.approx(stop)
    assert armed[0]["tp1"] - 102.5 >= 1.5 * (102.5 - armed[0]["sl"])
    (tr,) = res.trades
    assert (tr.dir, tr.open_t, tr.hour_utc, tr.entry, tr.why, tr.src) == (1, _at(11), 11, 102.5, "SL", "choch_ob")
    assert tr.sl == pytest.approx(stop) and tr.r == pytest.approx(-1.0)
    assert res.funnel["SEEN"] == res.funnel["ARMED"] == res.funnel["FILLED"] == 1
    assert res.funnel[NO_MANIPULATION] == 1 and NO_ASIAN_RANGE not in res.funnel and "OFF_SESSION" not in res.funnel


def test_engine_smoke_fill_outside_the_session_is_cancelled():
    res = run_symbol(_smoke_recipe(window={"start_h": 12, "end_h": 21}), RunConfig(entry_tf="15m"), _smoke_data())
    assert res.trades == [] and res.funnel["ARMED"] == 1 and res.funnel["OFF_SESSION"] == 1


# ---- look-ahead ----------------------------------------------------------------------------------------------------

CUTS = 20                                               # per (trigger TF, entry TF) and fixture
LOOKAHEAD = [("1h", "15m"), ("1h", "5m"), ("15m", "15m"), ("15m", "5m")]


def _truncate(data, cut):
    """Every interval: only the bars closed by ``cut``."""
    return {iv: df[df.index + TF_MS[iv] <= cut] for iv, df in data.items()}


def _cut_bars(decided, n):
    """CUTS distinct entry bars: up to CUTS // 2 of the bars ``decided``, the rest an even grid from 10 %."""
    picks = {decided[j] for j in np.linspace(0, len(decided) - 1, min(CUTS // 2, len(decided))).astype(int)}
    m = CUTS - len(picks)
    while len(cuts := picks | {int(k) for k in np.linspace(n // 10, n - 2, m).astype(int)}) < CUTS:
        m += 1
    return sorted(cuts)


def _fixture(intervals, symbol):
    return {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in intervals}


@pytest.mark.parametrize("trig_tf, entry_tf", LOOKAHEAD)
def test_setups_do_not_depend_on_later_bars(trig_tf, entry_tf):
    """Cuts right after the close of registration bars (and a grid): the setups registered by the cut are exactly
    those of the full run."""
    trig, seen = _trig(trig_tf), Counter()
    for symbol in SYMBOLS:
        data = _fixture(dict.fromkeys([entry_tf, trig_tf]), symbol)
        t = data[entry_tf].index.to_numpy(dtype=np.int64)
        full, _ = build_setups(trig, entry_tf, t, data)
        assert {s.dir for s in full} == {1, -1}, symbol
        cuts = _cut_bars(sorted({s.reg_i for s in full}), len(t))
        assert len(cuts) >= 20, symbol
        for k in cuts:
            part, _ = build_setups(trig, entry_tf, t[:k + 1], _truncate(data, int(t[k]) + TF_MS[entry_tf]))
            assert part == [s for s in full if s.reg_i <= k], (symbol, k)
            seen["on_cut"] += sum(s.reg_i == k for s in part)
    assert seen["on_cut"] > 0


def _key(t):
    return (t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r, t.why,
            t.legs, t.src)


@pytest.mark.parametrize("trig_tf", ["1h", "15m"])
def test_truncating_future_bars_leaves_closed_trades_unchanged(trig_tf):
    """The request recipe (without the pending lifecycle key) on both fixtures at 5m: trades closed before each cut
    and the limits armed by it are those of the full run."""
    rec = parse_recipe({**_sweep(tf=trig_tf), "filters": {"bias_1d": {"len": 25}, "session_utc": dict(REQUEST_WIN)}})
    cfg = RunConfig(entry_tf="5m")
    n_trades = n_armed = 0
    for symbol in SYMBOLS:
        data = _fixture(required_intervals(rec, cfg.entry_tf), symbol)
        t = data[cfg.entry_tf].index.to_numpy(dtype=np.int64)
        res = run_symbol(rec, cfg, data, symbol)
        full = [_key(x) for x in res.trades]
        armed = [e for e in res.events if e["kind"] == "ARMED"]
        n_trades += len(full)
        for k in np.linspace(len(t) // 4, len(t) - 2, 4).astype(int):
            cut = int(t[k]) + TF_MS[cfg.entry_tf]
            part = run_symbol(rec, cfg, _truncate(data, cut), symbol)
            assert [x for x in [_key(x) for x in part.trades] if x[1] < t[k]] == [x for x in full if x[1] < t[k]]
            want = [e for e in armed if e["t"] <= t[k]]
            assert [e for e in part.events if e["kind"] == "ARMED"] == want, (symbol, k)
            n_armed += len(want)
    assert n_trades > 0 and n_armed > 0
