"""Part ``trigger.sweep_vol_mult`` (H-e2-i2-3m-1): a volume spike on the pin's sweep candle ('LIQUIDITY SWEEP
DETECTION' step 3, efloud_reference_videos_analysis.md:309-312, :364 'volume > 2x average').

Only with ``trigger.kind`` 'pin_sweep' (``u2algo.parts.trigger._pin_setups``), on closed bars: after sw = the earliest
same-direction sweep inside the pin (the unchanged legacy pick) and before ``fvg_displacement``, with df_sw =
data[sweep_tf or entry_tf] and j = the row of sw.t in df_sw, the pin needs volume[j] >= sweep_vol_mult *
mean(volume[j-20 .. j-1]) (SMA(volume, 20) of the 20 sweep_tf rows before the sweep candle). Fail-closed: fewer than 20
rows before j, a NaN volume in the window or a mean <= 0 fails. A failing pin emits no Setup and counts NO_VOL_SPIKE at
the setup stage (PINS still counted; NO_SWEEP / NO_15M_FVG / DISP_TAKEN do not count it). A pure filter: no later sweep
of the pin is tried, so the setups are a subset of the key-null setups. Unset (absent or null) it is off and left out
of ``recipe_hash``; set, it is a number > 0 (bool rejected) and must be null for every other trigger kind."""
import copy
import dataclasses
import hashlib
import math
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from u2algo.__main__ import main
from u2algo.engine.core import RunConfig, required_intervals, run_symbol
from u2algo.legacy.ict_sweep_eval import htf_sweeps
from u2algo.parts import trigger as trigger_part
from u2algo.parts.trigger import NO_VOL_SPIKE, Setup, build_setups
from u2algo.recipe import Trigger, diff_recipes, load_recipe, parse_recipe, recipe_hash
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
GEN = ROOT / "recipes" / "gen"
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
# `recipe_hash` of every tracked recipe before this part existed (the 4 ported ones and recipes/gen)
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
    "pin_fvg_ce": "afa1e4be0f4b", "pin_fvg_touch": "4576b9ac17f4", "sweep_1h": "3232a3fd1675",
    "wick_4h": "2f7ff8bf04e4"}
PORTED = {"wick_4h": "2f7ff8bf04e4", "sweep_1h": "3232a3fd1675", "pin_fvg_touch": "4576b9ac17f4",
          "pin_fvg_ce": "afa1e4be0f4b"}
# the request's two challengers = their bases + trigger.sweep_vol_mult 2.0
BASES = {"e2-i2-c2-fvg-ob-1": "gen/e1-i6-s3-regime-2", "e2-i2-c2-fvg-ob-2": "gen/e1-i9-comparator-1"}
BASE_BY_SWEEP_TF = {"15m": "gen/e1-i6-s3-regime-2", "1h": "gen/e1-i9-comparator-1"}
# before this part existed: build_setups of the two bases' triggers on the fixtures, (n setups, funnel, sha256[:16] of
# repr((setups, sorted funnel))), and run_symbol of the two base recipes at 5m (n trades, sha256[:16] of
# repr((trade dicts, sorted funnel)))
TODAY_SETUPS = {
    ("15m", "SOLUSDT", "5m"): (126, {"NO_SWEEP": 991, "PINS": 1117}, "1ea2e2cd036c5231"),
    ("15m", "SOLUSDT", "15m"): (126, {"NO_SWEEP": 991, "PINS": 1117}, "ceea6ca7a0f2936d"),
    ("15m", "XRPUSDT", "5m"): (117, {"NO_SWEEP": 969, "PINS": 1086}, "d4fcfe76de47070b"),
    ("15m", "XRPUSDT", "15m"): (117, {"NO_SWEEP": 969, "PINS": 1086}, "5a1dd11d103f212a"),
    ("1h", "SOLUSDT", "5m"): (51, {"NO_SWEEP": 1066, "PINS": 1117}, "021047c310d84733"),
    ("1h", "SOLUSDT", "15m"): (51, {"NO_SWEEP": 1066, "PINS": 1117}, "ba32d4fe2fdfedf1"),
    ("1h", "XRPUSDT", "5m"): (44, {"NO_SWEEP": 1042, "PINS": 1086}, "55f1f956904568f4"),
    ("1h", "XRPUSDT", "15m"): (44, {"NO_SWEEP": 1042, "PINS": 1086}, "3eda0af5f9b943f6")}
TODAY_ENGINE = {("15m", "SOLUSDT"): (2, "7c27abfcec013c95"), ("15m", "XRPUSDT"): (5, "c67e45dd1159f6b4"),
                ("1h", "SOLUSDT"): (0, "0097a80fa0371c3a"), ("1h", "XRPUSDT"): (0, "914cd53a1864b9d2")}

T0 = 1756684800000                                      # 2025-09-01 00:00 UTC
M5, M15, H1 = TF_MS["5m"], TF_MS["15m"], TF_MS["1h"]
F = (100.0, 100.5, 99.5, 100.0)         # flat bar (open, high, low, close): no swing, no sweep
DIP = (100.0, 100.5, 99.0, 100.0)       # swing low 99.0 (confirmed 2 rows later at swing_len 2)
SWEEP = (99.8, 100.2, 98.5, 100.1)      # bull sweep of the 99.0 swing low: low below it, close back above
NP = (99.6, 100.5, 99.5, 100.4)         # 1h non-pin bar: body 0.8 of range 1.0 > body_max 0.40
PIN = (100.0, 100.5, 98.5, 100.2)       # 1h long pin: lower wick 1.5 >= 1.5 x body 0.2 and >= 0.40 x range 2.0
AFTER = {"fvg": [(100.1, 101.0, 99.8, 100.9), (100.9, 101.5, 100.4, 101.3)],   # 3rd low 100.4 > sweep high 100.2
         "flat": [],                                                            # no FVG in the window: NO_15M_FVG
         "taken": [(100.1, 100.2, 98.0, 100.0)]}                                # below the pin low 98.5: DISP_TAKEN


def _trig(**kw):
    return Trigger(**{"kind": "pin_sweep", "tf": "1h", "swing_len": 2, "wait_bars": None, "body_max": 0.40,
                      "wick_mult": 1.5, "wick_min": 0.40, "sweep_tf": "15m", "disp_bars": 2, **kw})


def _frame(tf, n, rows, vol=None):
    """``n`` bars of ``tf`` from T0: F, with ``rows`` {row: (o, h, l, c)}; volume 100 with ``vol`` {row: v}."""
    bars = [rows.get(i, F) for i in range(n)]
    v = np.full(n, 100.0)
    for i, x in (vol or {}).items():
        v[i] = x
    t = T0 + TF_MS[tf] * np.arange(n, dtype=np.int64)
    df = pd.DataFrame(bars, columns=["open", "high", "low", "close"], index=pd.Index(t, name="t"))
    df["volume"] = v
    return df


def _h1(n, pin_rows):
    """1h bars from T0: non-pin NP, the long PIN at ``pin_rows``."""
    return _frame("1h", n, {r: PIN for r in pin_rows} | {r: NP for r in range(n) if r not in pin_rows})


def _case(sweep=24, n=40, after="fvg", vol=None, dip=True):
    """15m bars: the swing low 99.0 six rows before ``sweep`` (none when not ``dip``), the bull sweep at row ``sweep``
    (the first same-direction sweep inside the 1h long pin of hour sweep // 4), then ``AFTER[after]``; 1h bars over the
    same span."""
    rows = {sweep: SWEEP} | {sweep + 1 + j: b for j, b in enumerate(AFTER[after])}
    if dip:
        rows[sweep - 6] = DIP
    return {"15m": _frame("15m", n, rows, vol), "1h": _h1(n // 4, [sweep // 4])}


def _mirror(data):
    """Price mirror around 100 (bull <-> bear); volume unchanged."""
    out = {}
    for iv, df in data.items():
        m = pd.DataFrame({"open": 200 - df["open"], "high": 200 - df["low"], "low": 200 - df["high"],
                          "close": 200 - df["close"], "volume": df["volume"]}, index=df.index)
        out[iv] = m
    return out


def _run(data, entry_tf="15m", **kw):
    t = data[entry_tf].index.to_numpy(dtype=np.int64)
    setups, funnel = build_setups(_trig(**kw), entry_tf, t, data)
    return setups, {k: v for k, v in funnel.items() if v}


def _row(t, at):
    i = int(np.searchsorted(t, at))
    assert t[i] == at
    return i


# ---- the part: the earliest sweep's volume vs SMA(volume, 20) of the 20 sweep_tf rows before it --------------------

def test_the_synthetic_case_is_a_pin_with_one_sweep_and_an_fvg():
    data = _case(vol={24: 200.0})
    (sw,) = htf_sweeps(data["15m"], 2, M15)[0]
    assert (sw.dir, sw.t, sw.ext, sw.level) == (1, T0 + 24 * M15, 98.5, 99.0)
    setups, funnel = _run(data)
    t = data["15m"].index.to_numpy(dtype=np.int64)
    assert setups == [Setup(1, T0 + 6 * H1, 98.5, T0 + 24 * M15, 27, 27, 26)]   # reg = the pin's close, FVG at 26
    assert funnel == {"PINS": 1} and t[27] + M15 == T0 + 7 * H1


@pytest.mark.parametrize("mult", [None, 2.0])
def test_a_spike_at_exactly_the_threshold_keeps_the_setup(mult):
    data = _case(vol={24: 200.0})                       # rows 0..23 volume 100: baseline 100, 200 >= 2.0 x 100
    assert _run(data, sweep_vol_mult=mult) == _run(data)
    assert _run(data, sweep_vol_mult=mult)[1] == {"PINS": 1}


def test_a_sweep_below_the_threshold_emits_no_setup():
    setups, funnel = _run(_case(vol={24: 199.0}), sweep_vol_mult=2.0)
    assert setups == [] and funnel == {"PINS": 1, NO_VOL_SPIKE: 1}
    assert funnel.get("NO_SWEEP", 0) == funnel.get("NO_15M_FVG", 0) == funnel.get("DISP_TAKEN", 0) == 0


@pytest.mark.parametrize("mult, v, ok", [(1.0, 100.0, True), (1.0, 99.99, False), (3.5, 350.0, True),
                                         (3.5, 349.0, False), (0.5, 50.0, True), (0.5, 49.0, False)])
def test_the_threshold_scales_with_the_multiple(mult, v, ok):
    data = _case(vol={24: v})
    assert _run(data, sweep_vol_mult=mult) == (_run(data) if ok else ([], {"PINS": 1, NO_VOL_SPIKE: 1}))


@pytest.mark.parametrize("v", [200.0, 1e9])
def test_fewer_than_20_rows_before_the_sweep_fail_closed(v):
    data = _case(sweep=10, vol={10: v})                 # rows 0..9 only before the sweep
    assert len(_run(data)[0]) == 1
    assert _run(data, sweep_vol_mult=2.0) == ([], {"PINS": 1, NO_VOL_SPIKE: 1})


def test_exactly_20_rows_before_the_sweep_are_enough_and_19_are_not():
    ok = _case(sweep=20, vol={20: 200.0})               # rows 0..19
    assert _run(ok, sweep_vol_mult=2.0) == _run(ok) and len(_run(ok)[0]) == 1
    short = _case(sweep=19, vol={19: 1e9})              # rows 0..18
    assert len(_run(short)[0]) == 1
    assert _run(short, sweep_vol_mult=2.0) == ([], {"PINS": 1, NO_VOL_SPIKE: 1})


@pytest.mark.parametrize("row", [25, 3])                 # j + 1 (after the sweep candle), j - 21 (before the window)
@pytest.mark.parametrize("v, ok", [(200.0, True), (199.0, False)])
def test_rows_outside_j_minus_20_to_j_minus_1_do_not_count(row, v, ok):
    plain, loud = _case(vol={24: v}), _case(vol={24: v, row: 1e9})
    want = _run(plain) if ok else ([], {"PINS": 1, NO_VOL_SPIKE: 1})
    assert _run(plain, sweep_vol_mult=2.0) == _run(loud, sweep_vol_mult=2.0) == want
    assert _run(loud) == _run(plain)


@pytest.mark.parametrize("row", [4, 23])                 # j - 20 and j - 1: the window's ends
def test_rows_j_minus_20_and_j_minus_1_are_in_the_window(row):
    data = _case(vol={24: 200.0, row: 120.0})           # baseline (19 x 100 + 120) / 20 = 101 > 100
    assert _run(data, sweep_vol_mult=2.0) == ([], {"PINS": 1, NO_VOL_SPIKE: 1})
    data = _case(vol={24: 200.0, row: 80.0})            # baseline 99: 200 >= 198
    assert _run(data, sweep_vol_mult=2.0) == _run(data)


@pytest.mark.parametrize("v", [0.0, 200.0, 1e9])
def test_a_zero_baseline_fails_closed(v):
    data = _case(vol={24: v} | {r: 0.0 for r in range(4, 24)})
    assert _run(data, sweep_vol_mult=2.0) == ([], {"PINS": 1, NO_VOL_SPIKE: 1})


def test_a_negative_baseline_fails_closed():
    data = _case(vol={24: 200.0} | {r: -1.0 for r in range(4, 24)})
    assert _run(data, sweep_vol_mult=2.0) == ([], {"PINS": 1, NO_VOL_SPIKE: 1})


@pytest.mark.parametrize("row", [4, 15, 23, 24])         # in the window, or the sweep candle itself
def test_a_nan_volume_fails_closed(row):
    data = _case(vol={24: 1e9, row: math.nan})
    assert len(_run(data)[0]) == 1
    assert _run(data, sweep_vol_mult=2.0) == ([], {"PINS": 1, NO_VOL_SPIKE: 1})


def test_a_nan_volume_before_the_window_does_not_count():
    data = _case(vol={24: 200.0, 3: math.nan})
    assert _run(data, sweep_vol_mult=2.0) == _run(data)


@pytest.mark.parametrize("after, fail", [("flat", "NO_15M_FVG"), ("taken", "DISP_TAKEN")])
def test_a_rejected_pin_carries_no_displacement_failure(after, fail):
    data = _case(after=after, vol={24: 199.0})
    (s,) = _run(data)[0]
    assert s.fail == fail                                # without the key: a failing setup, counted later
    assert _run(data, sweep_vol_mult=2.0) == ([], {"PINS": 1, NO_VOL_SPIKE: 1})
    data = _case(after=after, vol={24: 200.0})
    assert _run(data, sweep_vol_mult=2.0) == _run(data)  # a passing pin keeps its failure


def _two_sweeps(va, vb):
    """5m bars: swing low 99.0 at row 15; in the 1h long pin of hour 2 (rows 24..35) a bull sweep of it at row 24
    (volume ``va``), a swing high at 26 and low 99.2 at 29, a bull sweep of 99.2 at row 32 (volume ``vb``)."""
    rows = {15: DIP, 24: SWEEP, 26: (100.0, 101.0, 99.5, 100.0), 29: (100.0, 100.5, 99.2, 100.0),
            32: (100.0, 100.3, 99.0, 100.0)}
    return {"5m": _frame("5m", 48, rows, {24: va, 32: vb}), "1h": _h1(4, [2])}


def test_two_sweeps_in_the_pin_are_both_found():
    sweeps = htf_sweeps(_two_sweeps(100.0, 100.0)["5m"], 2, M5)[0]
    assert [(s.dir, s.t, s.level) for s in sweeps] == [(1, T0 + 24 * M5, 99.0), (1, T0 + 32 * M5, 99.2)]


def test_only_the_earliest_sweep_is_tested_no_fallback():
    data = _two_sweeps(150.0, 300.0)                    # earliest below 2 x 100, the later one above
    (s,) = _run(data, "5m", sweep_tf="5m")[0]
    assert s.anchor_t == T0 + 24 * M5                   # the legacy pick: the earliest sweep
    assert _run(data, "5m", sweep_tf="5m", sweep_vol_mult=2.0) == ([], {"PINS": 1, NO_VOL_SPIKE: 1})


def test_a_spiking_earliest_sweep_keeps_the_setup_whatever_the_later_one():
    data = _two_sweeps(250.0, 150.0)
    got = _run(data, "5m", sweep_tf="5m", sweep_vol_mult=2.0)
    assert got == _run(data, "5m", sweep_tf="5m") and got[0][0].anchor_t == T0 + 24 * M5


def _bear_bull_sweep():
    """A bear sweep inside the bull pin: the 99.0 swing low, a swing high 101.0, then row 24 wicks above 101.0 and
    closes back below it (its low stays above 99.0)."""
    rows = {15: DIP, 19: (100.0, 101.0, 99.5, 100.0), 24: (100.0, 101.2, 99.6, 100.1)}
    return {"15m": _frame("15m", 40, rows, {24: 1e9}), "1h": _h1(10, [6])}


@pytest.mark.parametrize("mult", [None, 2.0, 1e-9])
def test_no_same_direction_sweep_counts_no_sweep_not_no_vol_spike(mult):
    data = _bear_bull_sweep()
    assert [s.dir for s in htf_sweeps(data["15m"], 2, M15)[0]] == [-1]
    assert _run(data, sweep_vol_mult=mult) == ([], {"PINS": 1, "NO_SWEEP": 1})
    for v in (0.0, 199.0, 200.0, 1e9):                  # no sweep at all, whatever the volumes
        data = _case(dip=False, vol={24: v})
        assert htf_sweeps(data["15m"], 2, M15)[0] == []
        assert _run(data, sweep_vol_mult=mult) == ([], {"PINS": 1, "NO_SWEEP": 1})


@pytest.mark.parametrize("v, ok", [(200.0, True), (199.0, False)])
def test_bear_pins_are_tested_the_same_way(v, ok):
    data = _case(vol={24: v})
    # an early swing high (a no-op for the legacy leg rule, which starts at 0) mirrors into the swing low that lets
    # the mirrored 99.0 low (101.0 high) register as a swing high
    data["15m"].iloc[2, :4] = (100.0, 100.8, 99.5, 100.0)
    assert _run(data) == _run(_case(vol={24: v}))
    data = _mirror(data)
    assert [(s.dir, s.t) for s in htf_sweeps(data["15m"], 2, M15)[0]] == [(-1, T0 + 24 * M15)]
    (s,) = _run(data)[0]
    assert (s.dir, s.key, s.anchor_t, s.ext) == (-1, T0 + 6 * H1, T0 + 24 * M15, 101.5) and s.fail == ""
    assert _run(data, sweep_vol_mult=2.0) == (_run(data) if ok else ([], {"PINS": 1, NO_VOL_SPIKE: 1}))


def _h1_case(v):
    """sweep_tf = trigger.tf = 1h: 1h bars with the swing low 99.0 at row 15, the long pin at row 24 sweeping it (the
    pin bar is the sweep candle, volume ``v``), a 1h FVG at row 26; 15m entry bars over the span with volume 0."""
    rows = {r: NP for r in range(40)} | {15: (99.6, 100.5, 99.0, 100.4), 24: PIN,
                                         25: (100.2, 101.0, 99.8, 100.9), 26: (100.9, 101.5, 100.6, 101.3)}
    h1 = _frame("1h", 40, rows, {24: v})
    return {"1h": h1, "15m": _frame("15m", 160, {}, {r: 0.0 for r in range(160)})}


@pytest.mark.parametrize("v, ok", [(200.0, True), (199.0, False)])
def test_sweep_tf_equal_to_the_pin_tf_tests_the_pin_bar_against_the_20_prior_1h_rows(v, ok):
    data = _h1_case(v)
    (s,) = _run(data, sweep_tf="1h")[0]
    assert (s.dir, s.key, s.anchor_t, s.fail) == (1, T0 + 24 * H1, T0 + 24 * H1, "")   # the pin's own 1h row
    got = _run(data, sweep_tf="1h", sweep_vol_mult=2.0)
    assert got == (_run(data, sweep_tf="1h") if ok else ([], {"PINS": 1, NO_VOL_SPIKE: 1}))


def test_sweep_tf_1h_window_is_the_1h_rows_before_the_pin():
    for row in (4, 23):                                  # inside: the baseline moves
        data = _h1_case(200.0)
        data["1h"].iloc[row, data["1h"].columns.get_loc("volume")] = 120.0
        assert _run(data, sweep_tf="1h", sweep_vol_mult=2.0) == ([], {"PINS": 1, NO_VOL_SPIKE: 1})
    for row in (3, 25):                                  # outside: no effect
        data = _h1_case(200.0)
        data["1h"].iloc[row, data["1h"].columns.get_loc("volume")] = 1e9
        assert _run(data, sweep_tf="1h", sweep_vol_mult=2.0) == _run(data, sweep_tf="1h")


@pytest.mark.parametrize("v, ok", [(200.0, True), (199.0, False)])
def test_sweep_tf_null_reads_the_entry_tf_frame(v, ok):
    data = _case(vol={24: v})
    data["1h"]["volume"] = 0.0                           # a read of any other frame would fail closed
    want = _run(data) if ok else ([], {"PINS": 1, NO_VOL_SPIKE: 1})
    assert _run(data, sweep_tf=None, sweep_vol_mult=2.0) == _run(data, sweep_vol_mult=2.0) == want
    assert _run(data, sweep_tf=None) == _run(data)


def test_no_data_and_no_pin():
    empty = {iv: df.iloc[:0] for iv, df in _case().items()}
    assert build_setups(_trig(sweep_vol_mult=2.0), "15m", np.array([], dtype=np.int64), empty) == ([], Counter())
    data = _case(vol={24: 1e9})
    data["1h"] = _h1(10, [])                             # no pin: nothing to test
    assert _run(data, sweep_vol_mult=2.0) == ([], {})


def test_volume_is_not_read_when_the_key_is_null():
    data = _case(vol={24: 200.0})
    bare = {iv: df.drop(columns="volume") for iv, df in data.items()}
    assert _run(bare) == _run(data)


def test_the_window_is_a_constant_20():
    assert trigger_part.VOL_SMA_LEN == 20 and NO_VOL_SPIKE == "NO_VOL_SPIKE"


# ---- the engine ----------------------------------------------------------------------------------------------------

def _synthetic_recipe(mult):
    return parse_recipe({
        "name": "svm", "trigger": dataclasses.asdict(_trig(sweep_vol_mult=mult)),
        "structure": {"kind": "choch", "window_h": 4}, "entry": {"zone": "pre_choch_fvg", "price": "touch"},
        "sl": {"anchor": "ext", "buffer_pct": 0.20, "buffer_atr": None},
        "tp": {"pick": "nearest_strict", "pool": ["OB", "BB"], "source_tf": "entry", "min_rr": 1.8}, "filters": {},
        "lifecycle": {"expiry_h": 24, "max_hold_h": 36, "tp1_close_pct": 50, "move_sl_to_be": True,
                      "max_pending": 6}})


@pytest.mark.parametrize("after, fail", [("flat", "NO_15M_FVG"), ("taken", "DISP_TAKEN")])
def test_engine_funnel_counts_no_vol_spike_instead_of_the_later_keys(after, fail):
    data = _case(after=after, vol={24: 199.0})
    base = run_symbol(_synthetic_recipe(None), RunConfig(entry_tf="15m"), data).funnel
    assert base["PINS"] == base["SEEN"] == base[fail] == 1 and NO_VOL_SPIKE not in base
    got = run_symbol(_synthetic_recipe(2.0), RunConfig(entry_tf="15m"), data)
    assert got.funnel == {"PINS": 1, NO_VOL_SPIKE: 1} and got.trades == [] and got.events == []


def test_engine_passing_pin_runs_as_without_the_key():
    data = _case(vol={24: 200.0})
    a = run_symbol(_synthetic_recipe(None), RunConfig(entry_tf="15m"), data)
    b = run_symbol(_synthetic_recipe(2.0), RunConfig(entry_tf="15m"), data)
    assert a.funnel == b.funnel and a.events == b.events and a.funnel["SEEN"] == 1
    assert [t.to_dict() for t in a.trades] == [t.to_dict() for t in b.trades]


def test_no_extra_interval():
    for name in BASES.values():
        base = load_recipe(ROOT / "recipes" / f"{name}.yaml")
        r = dataclasses.replace(base, trigger=dataclasses.replace(base.trigger, sweep_vol_mult=2.0))
        for tf in ("3m", "5m", "15m"):
            assert required_intervals(r, tf) == required_intervals(base, tf)


# ---- the schema ----------------------------------------------------------------------------------------------------

def _raw(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _base_raw(name="gen/e1-i6-s3-regime-2", **trig):
    raw = _raw(ROOT / "recipes" / f"{name}.yaml")
    raw["trigger"].update(trig)
    return raw


def test_sweep_vol_mult_is_the_last_trigger_field_and_defaults_to_off():
    f = dataclasses.fields(Trigger)
    assert f[-1].name == "sweep_vol_mult" and f[-1].default is None
    # the positional fields (squeeze_breakout's keyword-only box_bars / squeeze_ratio / vol_mult sit before it)
    assert [x.name for x in f if not x.kw_only][:-1] == ["kind", "tf", "swing_len", "wait_bars", "body_max",
                                                         "wick_mult", "wick_min", "sweep_tf", "disp_bars"]


@pytest.mark.parametrize("name", sorted(PINNED_HASHES))
def test_every_tracked_recipe_keeps_its_hash(name):
    assert recipe_hash(load_recipe(ROOT / "recipes" / f"{name}.yaml")) == PINNED_HASHES[name]


@pytest.mark.parametrize("name", sorted(PORTED))
def test_the_ported_recipes_keep_their_hash(name):
    assert recipe_hash(load_recipe(ROOT / "recipes" / f"{name}.yaml")) == PORTED[name]


@pytest.mark.parametrize("name", sorted(BASES.values()))
def test_absent_and_null_are_off_and_keep_the_hash(name):
    absent = parse_recipe(_base_raw(name))
    null = parse_recipe(_base_raw(name, sweep_vol_mult=None))
    assert absent == null and absent.trigger.sweep_vol_mult is None and diff_recipes(absent, null) == []
    assert recipe_hash(absent) == recipe_hash(null) == PINNED_HASHES[name]


@pytest.mark.parametrize("name", sorted(BASES.values()))
@pytest.mark.parametrize("v", [2.0, 2, 0.5, 1e-6])
def test_set_sweep_vol_mult_is_logic_for_the_hash_and_the_diff(name, v):
    base, r = load_recipe(ROOT / "recipes" / f"{name}.yaml"), parse_recipe(_base_raw(name, sweep_vol_mult=v))
    assert r.trigger.sweep_vol_mult == float(v) and isinstance(r.trigger.sweep_vol_mult, float)
    assert recipe_hash(r) != recipe_hash(base)
    assert diff_recipes(base, r) == [("trigger.sweep_vol_mult", None, float(v))]
    assert diff_recipes(r, base) == [("trigger.sweep_vol_mult", float(v), None)]


def test_int_and_float_hash_the_same():
    assert recipe_hash(parse_recipe(_base_raw(sweep_vol_mult=2))) == recipe_hash(parse_recipe(_base_raw(
        sweep_vol_mult=2.0)))


@pytest.mark.parametrize("bad", [0, 0.0, -1.5, -1])
def test_non_positive_rejected(bad):
    with pytest.raises(ValueError, match=r"trigger\.sweep_vol_mult: must be > 0"):
        parse_recipe(_base_raw(sweep_vol_mult=bad))


@pytest.mark.parametrize("bad", [True, False, "2.0", [2.0], {"x": 2}])
def test_non_number_rejected(bad):
    with pytest.raises(ValueError, match=r"trigger\.sweep_vol_mult: expected a number"):
        parse_recipe(_base_raw(sweep_vol_mult=bad))


@pytest.mark.parametrize("name, kind", [("sweep_1h", "htf_sweep"), ("wick_4h", "htf_wick")])
def test_other_trigger_kinds_reject_the_key(name, kind):
    with pytest.raises(ValueError, match=rf"trigger\.sweep_vol_mult: not used by trigger kind '{kind}'; must be null"):
        parse_recipe(_base_raw(name, sweep_vol_mult=2.0))
    assert parse_recipe(_base_raw(name, sweep_vol_mult=None)) == load_recipe(ROOT / "recipes" / f"{name}.yaml")


def test_asian_range_sweep_rejects_the_key():
    raw = _base_raw("sweep_1h", kind="asian_range_sweep")
    assert parse_recipe(copy.deepcopy(raw)).trigger.kind == "asian_range_sweep"
    raw["trigger"]["sweep_vol_mult"] = 2.0
    with pytest.raises(ValueError,
                       match=r"trigger\.sweep_vol_mult: not used by trigger kind 'asian_range_sweep'; must be null"):
        parse_recipe(raw)


def test_every_problem_is_listed():
    with pytest.raises(ValueError) as e:
        parse_recipe(_base_raw("sweep_1h", sweep_vol_mult=-1.0, disp_bars=4))
    msg = str(e.value)
    assert all(s in msg for s in ("trigger.sweep_vol_mult: must be > 0", "trigger.sweep_vol_mult: not used",
                                  "trigger.disp_bars: not used"))
    with pytest.raises(ValueError) as e:
        parse_recipe(_base_raw(sweep_vol_mult=True, swing_len=0.5))
    msg = str(e.value)
    assert "trigger.sweep_vol_mult: expected a number" in msg and "trigger.swing_len: expected an integer" in msg


def test_the_other_trigger_keys_stay_required():
    raw = _base_raw(sweep_vol_mult=2.0)
    del raw["trigger"]["disp_bars"]
    with pytest.raises(ValueError, match=r"trigger\.disp_bars: missing key"):
        parse_recipe(raw)
    with pytest.raises(ValueError, match=r"trigger\.sweep_vol_mul: unknown key"):
        parse_recipe(_base_raw(sweep_vol_mul=2.0))


@pytest.mark.parametrize("name", sorted(BASES))
def test_request_recipes_validate_and_differ_from_their_base_only_by_sweep_vol_mult(name, capsys):
    path = GEN / f"{name}.yaml"
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    base_path = ROOT / "recipes" / f"{BASES[name]}.yaml"
    base, r = load_recipe(base_path), load_recipe(path)
    assert diff_recipes(base, r) == [("name", base.name, name), ("trigger.sweep_vol_mult", None, 2.0)]
    assert r.meta == {"hypothesis": "H-e2-i2-3m-1", "base": base.name, "agent": "c2-fvg-ob"}
    assert main(["validate", str(path)]) == 0
    capsys.readouterr()
    assert main(["diff", str(base_path), str(path)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == [f'name: "{base.name}" -> "{name}"',
                                                        "trigger.sweep_vol_mult: null -> 2.0"]


def test_cli_validate_and_diff(tmp_path, capsys):
    raw = _base_raw(sweep_vol_mult=1.5)
    p = tmp_path / "e1-i6-s3-regime-2.yaml"             # validate wants name == file stem
    p.write_text(yaml.safe_dump(raw, sort_keys=False), encoding="utf-8")
    assert main(["validate", str(p)]) == 0
    capsys.readouterr()
    assert main(["diff", str(ROOT / "recipes" / "gen" / "e1-i6-s3-regime-2.yaml"), str(p)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == ["trigger.sweep_vol_mult: null -> 1.5"]
    (tmp_path / "bad").mkdir()
    bad = tmp_path / "bad" / "e1-i6-s3-regime-2.yaml"
    bad.write_text(yaml.safe_dump(_base_raw(sweep_vol_mult=0), sort_keys=False), encoding="utf-8")
    assert main(["validate", str(bad)]) == 1


# ---- the fixtures: absent = today, set = the base setups whose earliest sweep spikes, look-ahead ------------------

def _fixture(intervals, symbol):
    """The legacy fixtures carry open/high/low/close only (the kline cache adds volume, ``u2algo.data.klines``); as in
    tests/test_cli.py a volume column is assigned: here row-local (1e6 x range / close), so a truncated frame keeps
    every remaining row's volume and spikes vary with the bar."""
    out = {}
    for iv in intervals:
        df = pd.read_parquet(DATA / f"{symbol}_{iv}.parquet")
        out[iv] = df.assign(volume=1e6 * (df["high"] - df["low"]) / df["close"])
    return out


def _base_trigger(sweep_tf):
    return load_recipe(ROOT / "recipes" / f"{BASE_BY_SWEEP_TF[sweep_tf]}.yaml").trigger


def _intervals(trig, entry_tf):
    return list(dict.fromkeys([entry_tf, trig.tf, trig.sweep_tf or entry_tf]))


def _digest(setups, funnel):
    return hashlib.sha256(repr((setups, sorted(funnel.items()))).encode()).hexdigest()[:16]


@pytest.mark.parametrize("sweep_tf, symbol, entry_tf", sorted(TODAY_SETUPS))
def test_unset_key_gives_todays_setups_and_funnel(sweep_tf, symbol, entry_tf):
    trig = _base_trigger(sweep_tf)
    data = _fixture(_intervals(trig, entry_tf), symbol)
    t = data[entry_tf].index.to_numpy(dtype=np.int64)
    setups, funnel = build_setups(trig, entry_tf, t, data)
    assert (len(setups), dict(funnel), _digest(setups, funnel)) == TODAY_SETUPS[(sweep_tf, symbol, entry_tf)]


@pytest.mark.parametrize("sweep_tf, symbol", sorted(TODAY_ENGINE))
def test_unset_key_gives_todays_engine_run(sweep_tf, symbol):
    rec = load_recipe(ROOT / "recipes" / f"{BASE_BY_SWEEP_TF[sweep_tf]}.yaml")
    data = _fixture(required_intervals(rec, "5m"), symbol)
    res = run_symbol(rec, RunConfig(entry_tf="5m"), data, symbol)
    dig = hashlib.sha256(repr(([x.to_dict() for x in res.trades], sorted(res.funnel.items()))).encode()).hexdigest()
    assert (len(res.trades), dig[:16]) == TODAY_ENGINE[(sweep_tf, symbol)]


def _oracle(df_sw, sw_t, mult):
    """Independent reading of the rule: pandas SMA(volume, 20) shifted one row (NaN for < 20 rows or a NaN inside)."""
    v = df_sw["volume"].astype(float)
    base = v.rolling(20, min_periods=20).mean().shift(1)
    j = df_sw.index.get_loc(sw_t)
    return bool(base.iloc[j] > 0 and v.iloc[j] >= mult * base.iloc[j])


FIXTURE_RUNS = [("15m", "5m"), ("15m", "15m"), ("1h", "5m"), ("1h", "15m")]


def test_fixture_setups_are_the_base_setups_whose_earliest_sweep_spikes():
    seen = Counter()
    for sweep_tf, entry_tf in FIXTURE_RUNS:
        for symbol in SYMBOLS:
            trig = _base_trigger(sweep_tf)
            data = _fixture(_intervals(trig, entry_tf), symbol)
            t = data[entry_tf].index.to_numpy(dtype=np.int64)
            base, fb = build_setups(trig, entry_tf, t, data)
            for mult in (1.0, 2.0):
                got, fg = build_setups(dataclasses.replace(trig, sweep_vol_mult=mult), entry_tf, t, data)
                want = [s for s in base if _oracle(data[sweep_tf], s.anchor_t, mult)]
                assert got == want, (sweep_tf, entry_tf, symbol, mult)
                assert fg["PINS"] == fb["PINS"] and fg["NO_SWEEP"] == fb["NO_SWEEP"]
                assert fg[NO_VOL_SPIKE] == len(base) - len(got) and NO_VOL_SPIKE not in fb
                seen[(mult, "kept")] += len(got)
                seen[(mult, "dropped")] += len(base) - len(got)
    assert all(seen[(m, k)] > 0 for m in (1.0, 2.0) for k in ("kept", "dropped")), seen


CUTS = 20                                               # per (sweep TF, entry TF) and fixture


def _truncate(data, cut):
    """Every interval: only the bars closed by ``cut``."""
    return {iv: df[df.index + TF_MS[iv] <= cut] for iv, df in data.items()}


def _cut_bars(marked, n):
    """CUTS distinct entry bars: up to CUTS // 2 of the bars ``marked``, the rest an even grid from 10 %."""
    picks = {marked[j] for j in np.linspace(0, len(marked) - 1, min(CUTS // 2, len(marked))).astype(int)}
    m = CUTS - len(picks)
    while len(cuts := picks | {int(k) for k in np.linspace(n // 10, n - 2, m).astype(int)}) < CUTS:
        m += 1
    return sorted(cuts)


@pytest.mark.parametrize("sweep_tf, entry_tf", FIXTURE_RUNS)
def test_setups_do_not_depend_on_later_bars(sweep_tf, entry_tf):
    """Cuts right after the close of pins dropped by the volume test (and a grid): the pins kept and dropped by the cut
    are those of the full run; a kept pin's setup is the full run's once its outcome is known by the cut (an open
    displacement window may end early as NO_15M_FVG at the data end, legacy fvg_displacement)."""
    seen = Counter()
    for symbol in SYMBOLS:
        trig = dataclasses.replace(_base_trigger(sweep_tf), sweep_vol_mult=2.0)
        data = _fixture(_intervals(trig, entry_tf), symbol)
        t = data[entry_tf].index.to_numpy(dtype=np.int64)
        full, _ = build_setups(trig, entry_tf, t, data)
        base, _ = build_setups(dataclasses.replace(trig, sweep_vol_mult=None), entry_tf, t, data)
        kept = {s.key for s in full}
        dropped = [s for s in base if s.key not in kept]
        assert full and dropped, symbol
        cuts = _cut_bars(sorted({s.reg_i for s in dropped} | {s.reg_i for s in full}), len(t))
        assert len(cuts) >= 20, symbol
        for k in cuts:
            part, pf = build_setups(trig, entry_tf, t[:k + 1], _truncate(data, int(t[k]) + TF_MS[entry_tf]))
            assert [s.key for s in part] == [s.key for s in full if s.reg_i <= k], (symbol, k)
            assert pf[NO_VOL_SPIKE] == sum(s.reg_i <= k for s in dropped), (symbol, k)
            decided = [s for s in full if s.reg_i <= k and (s.fail_i if s.fail else s.act_i) <= k]
            assert all(s in part for s in decided), (symbol, k)
            assert all(s in full or s.fail == "NO_15M_FVG" for s in part), (symbol, k)
            seen["dropped_by_cut"] += pf[NO_VOL_SPIKE]
            seen["on_cut"] += sum(s.reg_i == k for s in dropped)
    assert seen["dropped_by_cut"] > 0 and seen["on_cut"] > 0


def _key(t):
    return (t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r, t.why,
            t.legs, t.src)


@pytest.mark.parametrize("sweep_tf", ["15m", "1h"])
@pytest.mark.parametrize("mult", [1.0, 2.0])
def test_truncating_future_bars_leaves_closed_trades_unchanged(sweep_tf, mult):
    """The base recipe + the key on both fixtures at 5m: trades closed before each cut, the limits armed by it and the
    NO_VOL_SPIKE count by it are those of the full run."""
    base = load_recipe(ROOT / "recipes" / f"{BASE_BY_SWEEP_TF[sweep_tf]}.yaml")
    rec = dataclasses.replace(base, trigger=dataclasses.replace(base.trigger, sweep_vol_mult=mult))
    cfg = RunConfig(entry_tf="5m")
    n_seen = 0
    for symbol in SYMBOLS:
        data = _fixture(required_intervals(rec, cfg.entry_tf), symbol)
        t = data[cfg.entry_tf].index.to_numpy(dtype=np.int64)
        res = run_symbol(rec, cfg, data, symbol)
        full = [_key(x) for x in res.trades]
        armed = [e for e in res.events if e["kind"] == "ARMED"]
        kept = {s.key for s in build_setups(rec.trigger, cfg.entry_tf, t, data)[0]}
        dropped = [s for s in build_setups(base.trigger, cfg.entry_tf, t, data)[0] if s.key not in kept]
        n_seen += res.funnel.get("SEEN", 0)
        for k in np.linspace(len(t) // 4, len(t) - 2, 4).astype(int):
            cut = int(t[k]) + TF_MS[cfg.entry_tf]
            part = run_symbol(rec, cfg, _truncate(data, cut), symbol)
            assert [x for x in [_key(x) for x in part.trades] if x[1] < t[k]] == [x for x in full if x[1] < t[k]]
            assert [e for e in part.events if e["kind"] == "ARMED"] == [e for e in armed if e["t"] <= t[k]]
            assert part.funnel.get(NO_VOL_SPIKE, 0) == sum(s.reg_i <= k for s in dropped), (symbol, k)
    assert n_seen > 0
