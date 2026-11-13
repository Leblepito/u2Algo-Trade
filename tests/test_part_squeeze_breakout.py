"""Part ``trigger.kind: squeeze_breakout`` (H-e3-i1-seed-1, S3 volatility compression -> expansion breakout;
efloud_trade_agents_team.md:149 'BREAKOUT: ATR spike + vol spike + structure break post-consolidation').

Schema: three new optional trigger keys, ``box_bars`` (an integer > 0), ``squeeze_ratio`` and ``vol_mult`` (numbers
> 0); bool rejected. Required (non-null) for squeeze_breakout and null for every other kind; absent = null, and a null key is
left out of ``recipe_hash`` (every existing recipe keeps its hash). With squeeze_breakout every other optional trigger
key is null; swing_len stays required (> 0). The kind is appended last to TRIGGER_KINDS.

Rule, on df = data[trigger.tf] with ratio = ``regime_ratio(df, 14, 500)`` (module constants), N = box_bars,
W(k) = rows k-N .. k-1, box_hi / box_lo = max high / min low over W(k). Row b is a box break when b >= N, every ratio in
W(b) < squeeze_ratio (NaN fails), box_hi(b) > box_lo(b) and close[b] > box_hi(b) or < box_lo(b) (volume not read).
Each trigger.tf bar k whose close lies in [t[0], t[-1] + entry TF) counts, in order: NO_SQUEEZE (k < N, a ratio in W(k)
NaN or >= squeeze_ratio, a NaN high / low in W(k), box_hi <= box_lo, or a box break in W(k)); NO_BREAK
(box_lo <= close[k] <= box_hi, or close[k] NaN); VOL_LT_MULT (not ``_vol_spike(volume, k, vol_mult)``: the 20 rows
before k, fail-closed); else Setup(dir +1 above / -1 below, key t[k], ext low[k] / high[k], anchor_t t[k] + tf,
reg_i = act_i = win_i = the entry bar opening at t[k] + tf (none -> dropped, never SEEN), level box_lo (long) / box_hi
(short), box_hi, box_lo; no window).

Warm-up: ``regime_ratio(df, 14, 500)`` is first defined on row 513 (ATR from row 13, its 500-row median window
13 .. 512), so the first possible break row is 533 (box 513 .. 532) = the 534th bar, as the request recipe's comment
prints ('the first box + break bar 534'); the rule's 'NaN fails' decides the boundary
(``test_warm_up_boundary_is_the_first_defined_ratio``).

The synthetic frame: 600 wide bars (true range 10: ATR 10, ratio 1.0 once defined), 5 settling bars of range 0.8 inside
[100, 101] (the RMA ATR lags: the ratio drops below 0.8 on the 4th of them), the 20 box bars spanning exactly [100, 101]
(every ratio < 0.8), the break bar K, then quiet tail bars."""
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
from u2algo.parts import sl as sl_part
from u2algo.parts import trigger as trigger_part
from u2algo.parts.entry import Zone
from u2algo.parts.filters import regime_ratio
from u2algo.parts.trigger import (NO_BREAK, NO_SQUEEZE, SQUEEZE_ATR_LEN, SQUEEZE_MEDIAN_LEN, VOL_LT_MULT, VOL_SMA_LEN,
                                  Setup, build_setups)
from u2algo.recipe import (TRIGGER_KINDS, ZONES, StopLoss, Trigger, diff_recipes, load_recipe, parse_recipe,
                           recipe_hash)
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
GEN = ROOT / "recipes" / "gen"
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
KIND = "squeeze_breakout"
KEYS = (NO_SQUEEZE, NO_BREAK, VOL_LT_MULT)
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
OPTIONAL = {"wait_bars": 6, "body_max": 0.4, "wick_mult": 1.5, "wick_min": 0.4, "sweep_tf": "15m", "disp_bars": 4,
            "sweep_vol_mult": 2.0}
NEW = {"box_bars": 20, "squeeze_ratio": 0.8, "vol_mult": 2.0}
T0 = 1756684800000                                      # 2025-09-01 00:00 UTC
H, M15, M5, M3 = TF_MS["1h"], TF_MS["15m"], TF_MS["5m"], TF_MS["3m"]
WIDE = (100.5, 105.5, 95.5, 100.5)                      # (open, high, low, close): true range 10 -> ATR 10, ratio 1.0
SETTLE = (100.5, 100.9, 100.1, 100.5)                   # range 0.8 inside [100, 101]: the RMA ATR decays
BOXBAR = (100.5, 101.0, 100.0, 100.5)                   # the box [100, 101]
LONG = (100.5, 101.7, 100.4, 101.5)                     # closes 101.5 > box_hi 101
SHORT = (100.5, 100.6, 99.3, 99.5)                      # closes 99.5 < box_lo 100
FURTHER = (101.5, 102.5, 101.4, 102.4)                  # the bar after LONG, closing further out (above 101.7)
N_WIDE, N_SETTLE, N, TAIL = 600, 5, 20, 10
K = N_WIDE + N_SETTLE + N                               # 625: the break bar; W(K) = rows 605 .. 624


# ---- synthetic trigger-TF frames ------------------------------------------------------------------------------------

def _df(rows, vol, ms=H, base_vol=1.0):
    """``rows`` [(o, h, l, c)] from T0 in ``ms`` bars; volume ``base_vol``, then ``vol`` {row: v}."""
    v = np.full(len(rows), base_vol)
    for j, x in vol.items():
        v[j] = x
    t = T0 + ms * np.arange(len(rows), dtype=np.int64)
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=pd.Index(t, name="t"))
    return df.assign(volume=v)


def _frame(edits=None, vol=None, n_wide=N_WIDE, tail=TAIL, ms=H, base_vol=1.0):
    """WIDE x n_wide, SETTLE x 5, BOXBAR x 20, LONG (row k = n_wide + 25), SETTLE x tail from T0 in ``ms`` bars; then
    ``edits`` {row: (o, h, l, c)}. Volume ``base_vol``, 3.0 on row k, then ``vol`` {row: v}."""
    k = n_wide + N_SETTLE + N
    rows = [WIDE] * n_wide + [SETTLE] * N_SETTLE + [BOXBAR] * N + [LONG] + [SETTLE] * tail
    for j, bar in (edits or {}).items():
        rows[j] = bar
    return _df(rows, {k: 3.0, **(vol or {})}, ms, base_vol)


def _entry(first, last, ms=M15, tf_ms=H):
    """Entry bars from the close of trigger row ``first - 1`` to one trigger bar past row ``last``: the funnel counts
    the trigger rows first .. last, and every one of them has an entry bar opening at its close."""
    return np.arange(T0 + (first + 1) * tf_ms, T0 + (last + 2) * tf_ms, ms, dtype=np.int64)


def _trig(tf="1h", **kw):
    return Trigger(kind=KIND, tf=tf, swing_len=5, wait_bars=None, body_max=None, wick_mult=None, wick_min=None,
                   sweep_tf=None, disp_bars=None, **{**NEW, **kw})


def _run(df, first=K - 2, last=None, entry_tf="15m", tf="1h", t=None, **kw):
    """build_setups on the trigger rows first .. last (default: to the frame's end); the funnel without zeros."""
    last = len(df) - 1 if last is None else last
    t = _entry(first, last, TF_MS[entry_tf], TF_MS[tf]) if t is None else t
    setups, funnel = build_setups(_trig(tf, **kw), entry_tf, t, {tf: df})
    return setups, {k: v for k, v in funnel.items() if v}, t


def _i(t, at):
    i = int(np.searchsorted(t, at))
    assert t[i] == at
    return i


def _want(d, k, ext, level, t, hi=101.0, lo=100.0, ms=H):
    bt = T0 + k * ms
    i = _i(t, bt + ms)
    return Setup(d, bt, ext, bt + ms, i, i, i, level=level, box_hi=hi, box_lo=lo)


def _long(t, k=K, ms=H):
    return _want(1, k, LONG[2], 100.0, t, ms=ms)


def _patch_ratio(monkeypatch, base=0.5, at=None):
    """``trigger.regime_ratio`` replaced: ``base`` on every row, ``at`` {row: value}."""
    def fake(df, length, median_len):
        r = np.full(len(df), base)
        for j, x in (at or {}).items():
            r[j] = x
        return r
    monkeypatch.setattr(trigger_part, "regime_ratio", fake)


# ---- the part ------------------------------------------------------------------------------------------------------

def test_constants():
    assert (SQUEEZE_ATR_LEN, SQUEEZE_MEDIAN_LEN, VOL_SMA_LEN) == (14, 500, 20)
    assert KEYS == ("NO_SQUEEZE", "NO_BREAK", "VOL_LT_MULT")


def test_the_synthetic_frame():
    df = _frame()
    r = regime_ratio(df, 14, 500)
    assert np.isnan(r[512]) and not np.isnan(r[513])                 # the first defined ratio
    assert (r[600:603] >= 0.8).all() and (r[603:K] < 0.8).all()      # the settling bars' RMA lag
    assert r[K - N:K].max() > 0.5                                    # squeeze_ratio 0.5 fails the same box
    assert (df["high"].iloc[K - N:K].max(), df["low"].iloc[K - N:K].min()) == (101.0, 100.0)
    assert df["volume"].iloc[K - 20:K].mean() == 1.0 and df["volume"].iloc[K] == 3.0


def test_long_box_break():
    setups, funnel, t = _run(_frame())
    assert setups == [_long(t)] and funnel == {NO_BREAK: 2, NO_SQUEEZE: TAIL}     # rows K-2, K-1: squeezed, inside
    (s,) = setups
    assert (s.dir, s.key, s.ext, s.level, s.box_hi, s.box_lo) == (1, T0 + K * H, 100.4, 100.0, 101.0, 100.0)
    assert s.anchor_t == T0 + (K + 1) * H and t[s.reg_i] == T0 + (K + 1) * H and s.reg_i == s.act_i == s.win_i
    assert s.window == () and s.fail == "" and s.fail_i == -1
    assert math.isnan(s.range_hi) and math.isnan(s.range_lo)


def test_short_box_break():
    setups, funnel, t = _run(_frame({K: SHORT}))
    assert setups == [_want(-1, K, 100.6, 101.0, t)] and funnel == {NO_BREAK: 2, NO_SQUEEZE: TAIL}
    (s,) = setups
    assert (s.dir, s.ext, s.level, s.box_hi, s.box_lo) == (-1, SHORT[1], 101.0, 101.0, 100.0)


@pytest.mark.parametrize("v, ok", [(3.0, True), (2.0, True), (2.0 - 1e-9, False), (1.9, False)])
def test_volume_spike_is_greater_or_equal(v, ok):
    setups, funnel, t = _run(_frame(vol={K: v}), first=K, last=K)
    assert (setups, funnel) == (([_long(t)], {}) if ok else ([], {VOL_LT_MULT: 1}))


@pytest.mark.parametrize("j, ok", [(K - 21, True), (K - 20, False), (K - 1, False), (K, False)])
def test_a_nan_volume_in_the_baseline_or_on_the_bar_fails_closed(j, ok):
    setups, funnel, t = _run(_frame(vol={j: math.nan}), first=K, last=K)
    assert (setups, funnel) == (([_long(t)], {}) if ok else ([], {VOL_LT_MULT: 1}))


def test_the_volume_baseline_is_the_20_rows_before_k():
    """Volume 1.0 on K-20 .. K-1, 100 on K-21 and before: still 3x the 20-row mean; 1.0 on K-19 .. K-1 and 10 on K-20:
    mean 1.45, 3.0 >= 2.9 passes; 12 on K-20: mean 1.55, 3.0 < 3.1 fails."""
    vol = {j: 100.0 for j in range(K - 21)}
    assert _run(_frame(vol=vol), first=K, last=K)[:2] == ([_long(_entry(K, K))], {})
    assert _run(_frame(vol={K - 20: 10.0}), first=K, last=K)[0] == [_long(_entry(K, K))]
    assert _run(_frame(vol={K - 20: 12.0}), first=K, last=K)[:2] == ([], {VOL_LT_MULT: 1})


@pytest.mark.parametrize("base", [0.0, -1.0])
def test_a_baseline_mean_at_or_below_zero_fails_closed(base):
    setups, funnel, _ = _run(_frame(base_vol=base, vol={K: 3.0}), first=K, last=K)
    assert (setups, funnel) == ([], {VOL_LT_MULT: 1})


@pytest.mark.parametrize("k, ok", [(19, False), (20, True)])
def test_fewer_than_20_volume_rows_before_k_fail_closed(monkeypatch, k, ok):
    """Ratio patched to 0.1 everywhere, box_bars 5: bar k breaks its 5-bar box; its volume baseline needs 20 rows."""
    _patch_ratio(monkeypatch, 0.1)
    df = _df([BOXBAR] * k + [LONG, SETTLE], {k: 3.0})
    setups, funnel, t = _run(df, first=k, last=k, box_bars=5)
    assert (setups, funnel) == (([_long(t, k)], {}) if ok else ([], {VOL_LT_MULT: 1}))


@pytest.mark.parametrize("close", [101.0, 100.0, 100.5, 100.99, 100.01, math.nan])
def test_a_close_inside_or_on_the_box_edge_is_no_break(close):
    setups, funnel, _ = _run(_frame({K: (100.5, 101.7, 99.3, close)}), first=K, last=K)
    assert (setups, funnel) == ([], {NO_BREAK: 1})


@pytest.mark.parametrize("close, d", [(101.01, 1), (99.99, -1), (101.0 + 1e-9, 1), (100.0 - 1e-9, -1)])
def test_a_close_just_outside_the_box_breaks(close, d):
    bar = (100.5, 101.7, 99.3, close)
    setups, funnel, t = _run(_frame({K: bar}), first=K, last=K)
    assert setups == [_want(d, K, bar[2] if d == 1 else bar[1], 100.0 if d == 1 else 101.0, t)] and funnel == {}


def test_both_closes_are_read_against_the_same_box():
    """An outside bar closing above the box is a long, whatever its low (ext = its low 99.3, level = box_lo 100)."""
    setups, _, t = _run(_frame({K: (100.5, 101.7, 99.3, 101.5)}), first=K, last=K)
    assert setups == [_want(1, K, 99.3, 100.0, t)]


def test_box_bars_is_read():
    """The first 10 box bars span [100, 101], the last 10 [100.2, 100.8]; K closes 100.9: above the 10-bar box, inside
    the 20-bar box."""
    inner = (100.5, 100.8, 100.2, 100.5)
    df = _frame({**{j: inner for j in range(K - 10, K)}, K: (100.5, 101.0, 100.4, 100.9)})
    setups, funnel, t = _run(df, first=K, last=K, box_bars=10)
    assert setups == [_want(1, K, 100.4, 100.2, t, hi=100.8, lo=100.2)] and funnel == {}
    assert _run(df, first=K, last=K, box_bars=20)[:2] == ([], {NO_BREAK: 1})


def test_squeeze_ratio_and_vol_mult_are_read():
    df = _frame()
    assert _run(df, first=K, last=K)[0] == [_long(_entry(K, K))]
    assert _run(df, first=K, last=K, squeeze_ratio=0.5)[:2] == ([], {NO_SQUEEZE: 1})          # max ratio in W 0.67
    assert _run(df, first=K, last=K, vol_mult=4.0)[:2] == ([], {VOL_LT_MULT: 1})              # 3.0 < 4.0 x 1.0
    assert _run(df, first=K, last=K, vol_mult=3.0)[0] == [_long(_entry(K, K))]


def test_the_ratio_uses_the_module_constants(monkeypatch):
    calls = []

    def spy(df, length, median_len):
        calls.append((len(df), length, median_len))
        return regime_ratio(df, length, median_len)

    monkeypatch.setattr(trigger_part, "regime_ratio", spy)
    df = _frame()
    assert _run(df)[0] == [_long(_entry(K - 2, len(df) - 1))]
    assert calls == [(len(df), 14, 500)]


@pytest.mark.parametrize("j", [K - 20, K - 10, K - 1])
@pytest.mark.parametrize("x", [0.8, 1.5, math.nan])
def test_one_box_bar_not_squeezed_fails_closed(monkeypatch, j, x):
    _patch_ratio(monkeypatch, 0.5, {j: x})
    setups, funnel, _ = _run(_frame(), first=K, last=K)
    assert (setups, funnel) == ([], {NO_SQUEEZE: 1})


@pytest.mark.parametrize("at", [{K - 21: 0.9}, {K - 21: math.nan}, {K: math.nan}, {K: 5.0},
                                {j: 0.8 - 1e-12 for j in range(K - 20, K)}])
def test_ratios_outside_the_box_are_not_read_and_the_bound_is_strict(monkeypatch, at):
    _patch_ratio(monkeypatch, 0.5, at)
    setups, funnel, t = _run(_frame(), first=K, last=K)
    assert (setups, funnel) == ([_long(t)], {})


def test_box_bars_right_after_the_wide_bars_are_not_squeezed():
    """WIDE right up to the box (no settling bars): the RMA lag keeps the first box bars' ratio >= 0.8 (natural, not
    patched): NO_SQUEEZE. With the settling rows as box bars too (25 of them), W(K) = the last 20 is squeezed."""
    df = _frame({j: WIDE for j in range(N_WIDE, N_WIDE + N_SETTLE)})
    r = regime_ratio(df, 14, 500)
    assert r[K - N - 1] == 1.0 and r[K - N] >= 0.8 and r[K - 1] < 0.8
    assert _run(df, first=K, last=K)[:2] == ([], {NO_SQUEEZE: 1})
    df = _frame({j: BOXBAR for j in range(N_WIDE, N_WIDE + N_SETTLE)})
    assert (regime_ratio(df, 14, 500)[K - N:K] < 0.8).all()
    assert _run(df, first=K, last=K)[0] == [_long(_entry(K, K))]


@pytest.mark.parametrize("n_wide, ok", [(508, True), (507, False)])
def test_warm_up_boundary_is_the_first_defined_ratio(n_wide, ok):
    """Ratio first defined on row 513: the break row 533 (box 513 .. 532) is the first that can emit; 532 is not."""
    k = n_wide + N_SETTLE + N
    df = _frame(n_wide=n_wide)
    r = regime_ratio(df, 14, 500)
    assert k == (533 if ok else 532) and np.isnan(r[512]) and (r[513:k] < 0.8).all()
    setups, funnel, t = _run(df, first=k, last=k)
    assert (setups, funnel) == (([_long(t, k)], {}) if ok else ([], {NO_SQUEEZE: 1}))


def test_short_frames_fail_closed():
    for n_wide in (0, 100, 400):
        df = _frame(n_wide=n_wide)
        k = n_wide + N_SETTLE + N
        setups, funnel, _ = _run(df, first=0, last=len(df) - 1)
        assert setups == [] and funnel == {NO_SQUEEZE: len(df)}, n_wide
        assert np.isnan(regime_ratio(df, 14, 500)[k - 1])


@pytest.mark.parametrize("col", ["high", "low"])
@pytest.mark.parametrize("j", [K - 20, K - 1])
def test_a_nan_high_or_low_in_the_box_fails_closed(monkeypatch, col, j):
    _patch_ratio(monkeypatch, 0.5)                      # the ratio stays defined: only the NaN price is tested
    df = _frame()
    df.iloc[j, df.columns.get_loc(col)] = math.nan
    assert _run(df, first=K, last=K)[:2] == ([], {NO_SQUEEZE: 1})


@pytest.mark.parametrize("col", ["open", "high"])
def test_a_nan_on_the_break_bar_other_than_its_close_is_not_read_for_the_rule(col):
    df = _frame()
    df.iloc[K, df.columns.get_loc(col)] = math.nan
    setups, funnel, t = _run(df, first=K, last=K)
    assert funnel == {} and [(s.dir, s.key, s.level, s.box_hi, s.box_lo) for s in setups] == \
        [(1, T0 + K * H, 100.0, 101.0, 100.0)]


def test_a_box_without_height_fails_closed(monkeypatch):
    _patch_ratio(monkeypatch, 0.5)
    flat = (100.5, 100.5, 100.5, 100.5)
    df = _frame({j: flat for j in range(K - N, K)})
    assert _run(df, first=K, last=K)[:2] == ([], {NO_SQUEEZE: 1})


def test_after_a_setup_the_next_bar_breaking_further_is_no_squeeze():
    setups, funnel, t = _run(_frame({K + 1: FURTHER}, vol={K + 1: 3.0}), first=K, last=K + 1)
    assert setups == [_long(t)] and funnel == {NO_SQUEEZE: 1}


NEWBOX = (102.0, 102.4, 101.6, 102.0)                   # the quiet bars after the break: a new box [101.6, 102.4]
BREAK2 = (102.0, 103.0, 101.9, 102.8)                   # closes 102.8 > 102.4


def _two_boxes(fresh=N):
    """LONG on K, FURTHER on K + 1 (a box break too: W(K + 1) is squeezed), ``fresh`` NEWBOX bars, then BREAK2; volume
    3x on K, K + 1 and the BREAK2 bar."""
    b2 = K + 2 + fresh
    edits = {K + 1: FURTHER, **{j: NEWBOX for j in range(K + 2, b2)}, b2: BREAK2}
    return _frame(edits, vol={K + 1: 3.0, b2: 3.0}, tail=fresh + 5), b2


def test_a_fresh_box_after_the_break_gives_the_next_setup():
    """W(K + 21) still holds the box break K + 1: NO_SQUEEZE; W(K + 22) = 20 fresh NEWBOX bars: the next setup."""
    df, b2 = _two_boxes()
    assert b2 == K + 22
    setups, funnel, t = _run(df, first=K, last=b2)
    assert setups == [_long(t), _want(1, b2, 101.9, 101.6, t, hi=102.4, lo=101.6)]
    assert funnel == {NO_SQUEEZE: 21}                                              # rows K + 1 .. K + 21
    df, b2 = _two_boxes(N - 1)                                                     # only 19 fresh bars
    setups, funnel, t = _run(df, first=K, last=b2)
    assert b2 == K + 21 and setups == [_long(t)] and funnel == {NO_SQUEEZE: 21}     # rows K + 1 .. K + 21


def test_a_break_failing_the_volume_test_uses_up_the_box():
    setups, funnel, _ = _run(_frame({K + 1: FURTHER}, vol={K: 1.5, K + 1: 3.0}), first=K, last=K + 1)
    assert setups == [] and funnel == {VOL_LT_MULT: 1, NO_SQUEEZE: 1}
    inside = (100.5, 101.0, 100.4, 100.9)                                          # control: K closes inside
    setups, funnel, t = _run(_frame({K: inside, K + 1: FURTHER}, vol={K + 1: 3.0}), first=K, last=K + 1)
    assert setups == [_want(1, K + 1, 101.4, 100.0, t)] and funnel == {NO_BREAK: 1}


def test_a_close_outside_an_unsqueezed_box_is_no_box_break(monkeypatch):
    """Row K - 20 closes 100.9 above its own box [100.2, 100.8] (rows K - 40 .. K - 21) and inside W(K)'s [100, 101].
    With ratio 0.9 on K - 21 that box is not squeezed: no box break, W(K) = K - 20 .. K - 1 stays usable. Squeezed,
    K - 20 is a box break (on volume 1.0: VOL_LT_MULT) and uses up W(K)."""
    inner = (100.5, 100.8, 100.2, 100.5)
    df = _frame({**{j: inner for j in range(K - 40, K - 20)}, K - 20: (100.5, 101.0, 100.0, 100.9)})
    _patch_ratio(monkeypatch, 0.5, {K - 21: 0.9})
    assert _run(df, first=K, last=K)[0] == [_long(_entry(K, K))]
    assert _run(df, first=K - 20, last=K - 20)[:2] == ([], {NO_SQUEEZE: 1})
    _patch_ratio(monkeypatch, 0.5)
    assert _run(df, first=K - 20, last=K - 20)[:2] == ([], {VOL_LT_MULT: 1})
    assert _run(df, first=K, last=K)[:2] == ([], {NO_SQUEEZE: 1})


@pytest.mark.parametrize("tf", ["15m", "1h"])
@pytest.mark.parametrize("entry_tf", ["3m", "5m", "15m"])
def test_registration_on_any_entry_tf(tf, entry_tf):
    ms = TF_MS[tf]
    setups, funnel, t = _run(_frame(ms=ms), tf=tf, entry_tf=entry_tf)
    assert setups == [_long(t, ms=ms)] and funnel == {NO_BREAK: 2, NO_SQUEEZE: TAIL}
    assert t[setups[0].reg_i] == T0 + (K + 1) * ms == setups[0].anchor_t


def test_a_15m_trigger_on_15m_entry_registers_on_the_next_bar():
    setups, _, t = _run(_frame(ms=M15), tf="15m", entry_tf="15m")
    (s,) = setups
    assert t[s.reg_i] == T0 + K * M15 + M15 and t[s.reg_i - 1] == T0 + K * M15


def test_a_setup_needs_the_entry_bar_at_its_close():
    df = _frame()
    full = _entry(K - 2, len(df) - 1)
    t = full[full != T0 + (K + 1) * H]                                             # a gap at the candle's close
    setups, funnel, _ = _run(df, t=t)
    assert setups == [] and funnel == {NO_BREAK: 2, NO_SQUEEZE: TAIL}             # counted by nothing, dropped
    t = full[:_i(full, T0 + (K + 1) * H)]                                          # the data ends at its close
    assert _run(df, t=t)[:2] == ([], {NO_BREAK: 2})
    t = full[:_i(full, T0 + (K + 1) * H) + 1]                                      # the last entry bar opens at it
    setups, funnel, t = _run(df, t=t)
    assert setups == [_long(t)] and setups[0].reg_i == len(t) - 1 and funnel == {NO_BREAK: 2}


def test_funnel_counts_the_bars_whose_close_lies_in_the_entry_data():
    df = _frame()
    for first in (0, 300, K - 2, K):
        setups, funnel, t = _run(df, first=first)
        assert sum(funnel.values()) + len(setups) == len(df) - first, first
    t = np.arange(T0 + (K - 1) * H + M15, T0 + (K + 3) * H, M15, dtype=np.int64)   # row K - 2 closes before t[0],
    setups, funnel, _ = _run(df, t=t)                                              # K + 2 at t[-1] + 15m
    assert setups == [_long(t)] and funnel == {NO_BREAK: 1, NO_SQUEEZE: 1}         # rows K - 1, K + 1


def test_no_data():
    df = _frame()
    setups, funnel = build_setups(_trig(), "15m", _entry(0, len(df) - 1), {"1h": df.iloc[:0]})
    assert setups == [] and dict(funnel) == {}
    setups, funnel = build_setups(_trig(), "15m", np.array([], dtype=np.int64), {"1h": df})
    assert setups == [] and dict(funnel) == {}


def test_later_bars_never_change_a_setup_or_its_box():
    df = _frame(tail=30)
    want, _, t = _run(df)
    assert want == [_long(t)]
    for j in (K + 1, K + 2, K + 15, K + 30):
        for bar in ((100.5, 150.0, 50.0, 140.0), (100.5, 150.0, 50.0, 60.0), (math.nan,) * 4):
            got = _run(_frame({j: bar}, vol={j: 1e9}, tail=30), t=t)[0]
            assert got[:1] == want, (j, bar)


def test_cuts_at_every_trigger_close_equal_the_full_run():
    """Two setups (K and K + 22); every trigger close from row 591 on: the setups and funnel of the data truncated to
    it are the full data's for the same entry bars, and each setup only appears once its candle closed."""
    df, b2 = _two_boxes()
    t = _entry(590, len(df) - 1)
    full, _ = build_setups(_trig(), "15m", t, {"1h": df})
    assert [s.key for s in full] == [T0 + K * H, T0 + b2 * H]
    for c in range(591, len(df)):
        cut = T0 + (c + 1) * H                                                     # trigger row c's close
        j = _i(t, cut - M15)                                                       # the entry bar closing at it
        part, part_funnel = build_setups(_trig(), "15m", t[:j + 1], {"1h": df[df.index + H <= cut]})
        ref, ref_funnel = build_setups(_trig(), "15m", t[:j + 1], {"1h": df})
        assert part == ref == [s for s in full if s.reg_i <= j], c
        assert part_funnel == ref_funnel, c
        assert all(s.anchor_t <= cut for s in part), c


def test_other_kinds_carry_no_box():
    s = Setup(1, 0, 1.0, 0, 0, 0, 0)
    assert math.isnan(s.box_hi) and math.isnan(s.box_lo)
    assert "box_" not in repr(s)                        # the repr of every other kind's setups is unchanged
    assert Setup(1, 0, 1.0, 0, 0, 0, 0, box_hi=2.0, box_lo=1.0) != Setup(1, 0, 1.0, 0, 0, 0, 0, box_hi=2.0,
                                                                         box_lo=0.5)          # but compared
    data = _fixture(["15m", "1h"], "SOLUSDT")
    t = data["15m"].index.to_numpy(dtype=np.int64)
    sweeps, _ = build_setups(load_recipe(ROOT / "recipes" / "sweep_1h.yaml").trigger, "15m", t, data)
    assert sweeps and all(math.isnan(x.box_hi) and math.isnan(x.box_lo) for x in sweeps)


@pytest.mark.parametrize("d, want", [(1, 100.0 * (1 - 0.10 / 100)), (-1, 101.0 * (1 + 0.10 / 100))])
def test_sl_level_anchor_is_the_opposite_box_edge(d, want):
    df = _frame({K: SHORT}) if d == -1 else _frame()
    (s,) = _run(df, first=K, last=K)[0]
    z = Zone(101.0, 100.9, 101.0) if d == 1 else Zone(100.1, 100.0, 100.0)
    assert sl_part.stop(StopLoss("level", 0.10, None), s, z, 1.0) == pytest.approx(want)


# ---- the fixtures --------------------------------------------------------------------------------------------------

def _fixture(intervals, symbol):
    """The legacy fixtures carry open/high/low/close only (the kline cache adds volume); as in
    tests/test_part_sweep_vol_mult.py a row-local volume is assigned (1e6 x range / close), so a truncated frame keeps
    every remaining row's volume."""
    out = {}
    for iv in intervals:
        df = pd.read_parquet(DATA / f"{symbol}_{iv}.parquet")
        out[iv] = df.assign(volume=1e6 * (df["high"] - df["low"]) / df["close"])
    return out


def _oracle(df, t, tf, entry_ms, n=20, sr=0.8, vm=2.0):
    """Setups' (dir, key, ext, level, box) and the funnel from pandas rolling windows (an independent reading)."""
    ms = TF_MS[tf]
    ratio = pd.Series(regime_ratio(df, 14, 500), index=df.index)
    sq = (ratio < sr).astype(float).rolling(n).min().shift(1) == 1.0
    hi, lo = df["high"].rolling(n).max().shift(1), df["low"].rolling(n).min().shift(1)
    ok = sq & (hi > lo)
    c = df["close"]
    brk = ok & ((c > hi) | (c < lo))
    used = brk.astype(float).rolling(n).sum().shift(1) > 0
    base = df["volume"].rolling(20).mean().shift(1)
    spike = (df["volume"] >= vm * base) & (base > 0)
    close = df.index.to_numpy(dtype=np.int64) + ms
    inside = pd.Series((close >= t[0]) & (close < t[-1] + entry_ms), index=df.index)
    nosq = inside & (~ok | used)
    rest = inside & ~nosq
    funnel = {NO_SQUEEZE: int(nosq.sum()), NO_BREAK: int((rest & ~brk).sum()),
              VOL_LT_MULT: int((rest & brk & ~spike).sum())}
    opens, keys = set(t.tolist()), []
    for bt in df.index[rest & brk & spike]:
        if bt + ms in opens:
            d = 1 if c[bt] > hi[bt] else -1
            keys.append((d, int(bt), float(df["low"][bt] if d == 1 else df["high"][bt]),
                         float(lo[bt] if d == 1 else hi[bt]), float(hi[bt]), float(lo[bt])))
    return keys, funnel


FIXTURE_CASES = [("1h", "15m"), ("1h", "5m"), ("15m", "15m"), ("15m", "5m")]


@pytest.mark.parametrize("symbol", SYMBOLS)
@pytest.mark.parametrize("tf, entry_tf", FIXTURE_CASES)
def test_fixture_setups_and_funnel_match_the_oracle(symbol, tf, entry_tf):
    data = _fixture(dict.fromkeys([entry_tf, tf]), symbol)
    t = data[entry_tf].index.to_numpy(dtype=np.int64)
    setups, funnel = build_setups(_trig(tf), entry_tf, t, data)
    keys, want = _oracle(data[tf], t, tf, TF_MS[entry_tf])
    assert setups and all(want.values())
    assert [(s.dir, s.key, s.ext, s.level, s.box_hi, s.box_lo) for s in setups] == keys
    assert dict(funnel) == want
    close = data[tf].index.to_numpy(dtype=np.int64) + TF_MS[tf]
    assert sum(funnel.values()) + len(setups) <= int(((close >= t[0]) & (close < t[-1] + TF_MS[entry_tf])).sum())
    for s in setups:
        assert (s.anchor_t, t[s.reg_i]) == (s.key + TF_MS[tf], s.key + TF_MS[tf]) and s.reg_i == s.act_i == s.win_i


# ---- look-ahead ----------------------------------------------------------------------------------------------------

CUTS = 20                                               # per (trigger TF, entry TF) and fixture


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


@pytest.mark.parametrize("tf, entry_tf", FIXTURE_CASES)
def test_setups_and_funnel_do_not_depend_on_later_bars(tf, entry_tf):
    """Cuts on registration bars, the bar before each, and a grid: the setups registered by the cut (every interval
    truncated to the bars closed by it) are those of the full run, each with the same box, and the funnel equals the
    full data's for the same entry bars."""
    trig, on_cut, before_reg = _trig(tf), 0, 0
    for symbol in SYMBOLS:
        data = _fixture(dict.fromkeys([entry_tf, tf]), symbol)
        t = data[entry_tf].index.to_numpy(dtype=np.int64)
        full, full_funnel = build_setups(trig, entry_tf, t, data)
        assert {s.dir for s in full} == {1, -1} and all(full_funnel[k] for k in KEYS), symbol
        cuts = _cut_bars(sorted({s.reg_i for s in full}), len(t))
        assert len(cuts) >= 20, symbol
        for k in cuts:
            cut = int(t[k]) + TF_MS[entry_tf]
            part, part_funnel = build_setups(trig, entry_tf, t[:k + 1], _truncate(data, cut))
            ref, ref_funnel = build_setups(trig, entry_tf, t[:k + 1], data)
            assert part == ref == [s for s in full if s.reg_i <= k], (symbol, k)
            assert [(s.box_hi, s.box_lo) for s in part] == [(s.box_hi, s.box_lo) for s in full if s.reg_i <= k]
            assert part_funnel == ref_funnel, (symbol, k)
            on_cut += sum(s.reg_i == k for s in part)
            before_reg += sum(s.reg_i == k + 1 for s in full)       # its candle closes at the cut: not yet a setup
    assert on_cut > 0 and before_reg > 0


# ---- recipe schema -------------------------------------------------------------------------------------------------

def _raw(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


NULL_TRIGGER = dict(kind=KIND, tf="1h", swing_len=5, wait_bars=None, body_max=None, wick_mult=None, wick_min=None,
                    sweep_tf=None, disp_bars=None, **NEW)


def _sweep(**trigger):
    """sweep_1h with the squeeze trigger (and ``trigger`` edits); structure choch / zone choch_ob kept."""
    raw = copy.deepcopy(_raw(ROOT / "recipes" / "sweep_1h.yaml"))
    raw["trigger"] = {**NULL_TRIGGER, **trigger}
    return raw


def test_kind_is_appended_last():
    assert TRIGGER_KINDS[:7] == ("htf_wick", "htf_sweep", "pin_sweep", "asian_range_sweep", "bos_displacement",
                                 "prior_day_deviation", KIND)


def test_trigger_fields_and_positional_order():
    names = [f.name for f in dataclasses.fields(Trigger)]
    assert names[-1] == "sweep_vol_mult" and set(NEW) < set(names)
    assert names[:9] == ["kind", "tf", "swing_len", "wait_bars", "body_max", "wick_mult", "wick_min", "sweep_tf",
                         "disp_bars"]
    tr = Trigger("pin_sweep", "1h", 5, None, 0.4, 1.5, 0.4, "15m", 4, 2.0)          # the earlier keys keep their order
    assert (tr.sweep_vol_mult, tr.box_bars, tr.squeeze_ratio, tr.vol_mult) == (2.0, None, None, None)


@pytest.mark.parametrize("name", sorted(PINNED_HASHES))
def test_every_tracked_recipe_keeps_its_hash(name):
    assert recipe_hash(load_recipe(ROOT / "recipes" / f"{name}.yaml")) == PINNED_HASHES[name]


@pytest.mark.parametrize("name", sorted(PORTED))
def test_the_ported_recipes_keep_their_hash(name):
    assert recipe_hash(load_recipe(ROOT / "recipes" / f"{name}.yaml")) == PORTED[name]


@pytest.mark.parametrize("name", sorted(PORTED))
def test_absent_and_null_keys_keep_the_hash(name):
    raw = _raw(ROOT / "recipes" / f"{name}.yaml")
    absent = parse_recipe(raw)
    null = parse_recipe({**raw, "trigger": {**raw["trigger"], **dict.fromkeys(NEW)}})
    assert absent == null and recipe_hash(null) == PORTED[name] and diff_recipes(absent, null) == []
    assert (null.trigger.box_bars, null.trigger.squeeze_ratio, null.trigger.vol_mult) == (None, None, None)


@pytest.mark.parametrize("tf", ["1h", "15m"])
def test_kind_loads_with_its_three_keys(tf):
    r = parse_recipe(_sweep(tf=tf))
    assert r.trigger == _trig(tf)
    base = load_recipe(ROOT / "recipes" / "sweep_1h.yaml")
    assert recipe_hash(r) != recipe_hash(base) == "3232a3fd1675"
    assert diff_recipes(base, r) == [("trigger.box_bars", None, 20), ("trigger.kind", "htf_sweep", KIND),
                                     ("trigger.squeeze_ratio", None, 0.8)] + \
        ([("trigger.tf", "1h", tf)] if tf != "1h" else []) + [("trigger.vol_mult", None, 2.0)]
    hashes = {recipe_hash(parse_recipe(_sweep(tf=tf, **{k: v}))) for k, v in
              (("box_bars", 10), ("squeeze_ratio", 0.5), ("vol_mult", 3.0))}
    assert len(hashes | {recipe_hash(r)}) == 4                                     # each key enters the hash


@pytest.mark.parametrize("tf", ["3m", "5m", "4h", "1d"])
def test_any_trigger_tf_loads(tf):
    assert parse_recipe(_sweep(tf=tf)).trigger == _trig(tf)


@pytest.mark.parametrize("key", sorted(NEW))
@pytest.mark.parametrize("missing", [True, False])
def test_the_kind_needs_its_three_keys(key, missing):
    raw = _sweep()
    if missing:
        del raw["trigger"][key]
    else:
        raw["trigger"][key] = None
    with pytest.raises(ValueError, match=rf"trigger\.{key}: required by trigger kind '{KIND}'"):
        parse_recipe(raw)


@pytest.mark.parametrize("key", sorted(NEW))
@pytest.mark.parametrize("v", [0, -1, 0.0, -0.5])
def test_values_must_be_positive(key, v):
    if key == "box_bars" and isinstance(v, float):
        v = int(v)
    with pytest.raises(ValueError, match=rf"trigger\.{key}: must be > 0"):
        parse_recipe(_sweep(**{key: v}))


@pytest.mark.parametrize("key, v, msg", [("box_bars", True, "expected an integer"),
                                         ("box_bars", 20.0, "expected an integer"),
                                         ("box_bars", "20", "expected an integer"),
                                         ("squeeze_ratio", True, "expected a number"),
                                         ("squeeze_ratio", "0.8", "expected a number"),
                                         ("vol_mult", False, "expected a number"),
                                         ("vol_mult", [2.0], "expected a number")])
def test_mistyped_values_rejected(key, v, msg):
    with pytest.raises(ValueError, match=rf"trigger\.{key}: {msg}"):
        parse_recipe(_sweep(**{key: v}))


def test_integer_ratios_load_as_numbers():
    r = parse_recipe(_sweep(squeeze_ratio=1, vol_mult=2))
    assert (r.trigger.squeeze_ratio, r.trigger.vol_mult) == (1.0, 2.0)
    assert isinstance(r.trigger.squeeze_ratio, float) and isinstance(r.trigger.vol_mult, float)


@pytest.mark.parametrize("key", sorted(OPTIONAL))
def test_other_optional_trigger_keys_must_be_null(key):
    with pytest.raises(ValueError, match=rf"trigger\.{key}: not used by trigger kind '{KIND}'; must be null"):
        parse_recipe(_sweep(**{key: OPTIONAL[key]}))


OTHER_KINDS = {"wick_4h": None, "sweep_1h": None, "pin_fvg_touch": None, "asian_range_sweep": "sweep_1h",
               "bos_displacement": "sweep_1h", "prior_day_deviation": "sweep_1h"}


def _other(kind_or_name):
    base = OTHER_KINDS[kind_or_name]
    raw = copy.deepcopy(_raw(ROOT / "recipes" / f"{base or kind_or_name}.yaml"))
    if base:
        raw["trigger"]["kind"] = kind_or_name
    return raw


@pytest.mark.parametrize("which", sorted(OTHER_KINDS))
@pytest.mark.parametrize("key", sorted(NEW))
def test_other_kinds_reject_the_keys(which, key):
    raw = _other(which)
    assert parse_recipe(raw).trigger.kind != KIND                                   # loads without the key
    raw["trigger"][key] = NEW[key]
    with pytest.raises(ValueError, match=rf"trigger\.{key}: not used by trigger kind '{raw['trigger']['kind']}'; "
                                         r"must be null"):
        parse_recipe(raw)


def test_swing_len_stays_required_and_positive():
    with pytest.raises(ValueError, match=r"trigger\.swing_len: must be > 0"):
        parse_recipe(_sweep(swing_len=0))
    raw = _sweep()
    del raw["trigger"]["swing_len"]
    with pytest.raises(ValueError, match=r"trigger\.swing_len: missing key"):
        parse_recipe(raw)


def test_break_window_ob_bb_rejects_the_kind():
    raw = _sweep()
    raw["structure"] = {"kind": "none", "window_h": None}
    raw["entry"] = {"zone": "break_window_ob_bb", "price": "touch"}
    with pytest.raises(ValueError, match=r"entry\.zone: 'break_window_ob_bb' needs trigger\.kind 'htf_wick' or "
                                         r"'bos_displacement'"):
        parse_recipe(raw)


def test_every_problem_is_listed():
    raw = _sweep(box_bars=0, vol_mult=None, wait_bars=6, swing_len=0)
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    msg = str(e.value)
    assert all(s in msg for s in ("trigger.box_bars: must be > 0", "trigger.vol_mult: required by trigger kind",
                                  "trigger.wait_bars: not used by trigger kind 'squeeze_breakout'",
                                  "trigger.swing_len: must be > 0"))


def test_no_extra_interval():
    for tf in ("1h", "15m"):
        r = parse_recipe({**_sweep(tf=tf), "filters": {}})
        for entry_tf in ("15m", "5m", "3m"):
            assert required_intervals(r, entry_tf) == list(dict.fromkeys([entry_tf, tf]))


def test_cli_validate_and_diff(tmp_path, capsys):
    p = tmp_path / "sweep_1h.yaml"                     # validate wants name == file stem
    p.write_text(yaml.safe_dump(_sweep(), sort_keys=False), encoding="utf-8")
    assert main(["validate", str(p)]) == 0
    capsys.readouterr()
    assert main(["diff", str(ROOT / "recipes" / "sweep_1h.yaml"), str(p)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == ['trigger.box_bars: null -> 20',
                                                        'trigger.kind: "htf_sweep" -> "squeeze_breakout"',
                                                        'trigger.squeeze_ratio: null -> 0.8',
                                                        'trigger.vol_mult: null -> 2.0']
    (tmp_path / "bad").mkdir()
    bad = tmp_path / "bad" / "sweep_1h.yaml"
    bad.write_text(yaml.safe_dump(_sweep(vol_mult=None), sort_keys=False), encoding="utf-8")
    assert main(["validate", str(bad)]) == 1


# ---- the request recipes -------------------------------------------------------------------------------------------

REQUEST_TF = {"e3-i1-s3-regime-1": "1h", "e3-i1-s3-regime-2": "15m"}


def _request_raw(name):
    """sweep_1h with the squeeze trigger (tf per variant), structure none, entry box_edge touch, sl anchor level (buffer
    0.10 % kept), no filters; tp and lifecycle unchanged."""
    raw = copy.deepcopy(_raw(ROOT / "recipes" / "sweep_1h.yaml"))
    raw["name"] = name
    raw["trigger"] = {**NULL_TRIGGER, "tf": REQUEST_TF[name]}
    raw["structure"] = {"kind": "none", "window_h": None}
    raw["entry"] = {"zone": "box_edge", "price": "touch"}
    raw["sl"]["anchor"] = "level"
    raw["filters"] = {}
    return raw


def _gen(name):
    path = GEN / f"{name}.yaml"
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    return path


@pytest.mark.parametrize("name", sorted(REQUEST_TF))
def test_request_recipes_are_the_construction_and_their_trigger_loads(name):
    raw = _raw(_gen(name))
    assert raw.pop("meta") == {"hypothesis": "H-e3-i1-seed-1", "base": "sweep_1h", "agent": "s3-regime"}
    assert raw == _request_raw(name)
    parsable = {**raw, "structure": {"kind": "choch", "window_h": 12}, "entry": {"zone": "choch_ob", "price": "touch"}}
    assert parse_recipe(parsable).trigger == _trig(REQUEST_TF[name])


@pytest.mark.parametrize("name", sorted(REQUEST_TF))
def test_request_recipes_validate_once_box_edge_exists(name, capsys):
    path = _gen(name)
    if "box_edge" in ZONES:
        assert main(["validate", str(path)]) == 0
        assert capsys.readouterr().out.startswith(f"ok {path.as_posix()} {name} ")
    else:                                                # the only problem left is the zone of the later request
        with pytest.raises(ValueError) as e:
            load_recipe(path)
        errors = str(e.value).splitlines()[1:]
        assert len(errors) == 1 and errors[0].startswith("  - entry.zone: invalid value 'box_edge'")


# ---- the engine ----------------------------------------------------------------------------------------------------

def _engine_recipe(tf="1h"):
    """sweep_1h with the squeeze trigger and no filters (structure choch, zone choch_ob: runnable before box_edge)."""
    return parse_recipe({**_sweep(tf=tf), "filters": {}})


def _engine_data(df, start=590, drop=()):
    """The 1h frame and 15m entry bars from trigger row ``start``'s open to the frame's last close: each hour's four
    15m bars carry its OHLC and a quarter of its volume; ``drop`` removes entry bars by open time."""
    rows = df.iloc[start:]
    t15 = (rows.index.to_numpy(dtype=np.int64)[:, None] + M15 * np.arange(4, dtype=np.int64)).ravel()
    vals = np.repeat(rows[["open", "high", "low", "close", "volume"]].to_numpy(), 4, axis=0)
    m15 = pd.DataFrame(vals, columns=["open", "high", "low", "close", "volume"], index=pd.Index(t15, name="t"))
    m15["volume"] /= 4
    return {"15m": m15.drop(index=list(drop)), "1h": df}


def test_engine_registers_the_setup_and_counts_the_trigger_funnel():
    df, b2 = _two_boxes()
    data = _engine_data(df)
    t = data["15m"].index.to_numpy(dtype=np.int64)
    setups, funnel = build_setups(_engine_recipe().trigger, "15m", t, data)
    assert [s.key for s in setups] == [T0 + K * H, T0 + b2 * H]
    res = run_symbol(_engine_recipe(), RunConfig(entry_tf="15m"), data, "TESTUSDT")
    assert {k: res.funnel.get(k, 0) for k in KEYS} == {k: funnel[k] for k in KEYS} and funnel[NO_SQUEEZE] > 0
    assert res.funnel["SEEN"] == 2


def test_engine_a_dropped_setup_is_never_seen():
    df = _frame()
    data = _engine_data(df, drop=[T0 + (K + 1) * H])                              # no entry bar at K's close
    res = run_symbol(_engine_recipe(), RunConfig(entry_tf="15m"), data, "TESTUSDT")
    assert "SEEN" not in res.funnel and res.trades == []
    t = data["15m"].index.to_numpy(dtype=np.int64)
    _, funnel = build_setups(_engine_recipe().trigger, "15m", t, data)
    assert {k: res.funnel.get(k, 0) for k in KEYS} == {k: funnel[k] for k in KEYS}


@pytest.mark.parametrize("tf, entry_tf", [("1h", "15m"), ("1h", "5m"), ("15m", "15m")])
def test_run_symbol_funnel_counts_equal_build_setups(tf, entry_tf):
    rec, cfg = _engine_recipe(tf), RunConfig(entry_tf=entry_tf)
    for symbol in SYMBOLS:
        data = _fixture(required_intervals(rec, entry_tf), symbol)
        t = data[entry_tf].index.to_numpy(dtype=np.int64)
        setups, funnel = build_setups(rec.trigger, entry_tf, t, data)
        res = run_symbol(rec, cfg, data, symbol)
        assert setups and all(funnel[k] for k in KEYS), symbol
        assert {k: res.funnel.get(k, 0) for k in KEYS} == {k: funnel[k] for k in KEYS}, symbol
        assert res.funnel["SEEN"] == len(setups), symbol


def _key(t):
    return (t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r, t.why,
            t.legs, t.src)


@pytest.mark.parametrize("tf", ["1h", "15m"])
def test_truncating_future_bars_leaves_closed_trades_unchanged(tf):
    """Both fixtures at 15m, cuts on the ARMED bars, the registration bars (and the bar before each) and a grid: trades
    closed before each cut, the limits armed by it, SEEN and the trigger funnel of the bars known by it are those of the
    full run."""
    rec, cfg = _engine_recipe(tf), RunConfig(entry_tf="15m")
    n_seen = n_cuts = 0
    kinds = Counter()
    for symbol in SYMBOLS:
        data = _fixture(required_intervals(rec, cfg.entry_tf), symbol)
        t = data["15m"].index.to_numpy(dtype=np.int64)
        res = run_symbol(rec, cfg, data, symbol)
        full, armed = [_key(x) for x in res.trades], [e for e in res.events if e["kind"] == "ARMED"]
        setups, _ = build_setups(rec.trigger, "15m", t, data)
        n_seen += res.funnel.get("SEEN", 0)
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
            kinds.update(key for key in KEYS if part.funnel.get(key, 0))
            n_cuts += 1
    assert n_seen > 0 and n_cuts >= 20 and all(kinds[k] for k in KEYS)
