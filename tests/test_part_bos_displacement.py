"""Part ``trigger.kind: bos_displacement`` (H-e2-i5-15m-2; mpa_youtube_analysis.md:58 "Breakout Candle | Large body
candle (>1.5x ATR) closing beyond key level"): a closed ``trigger.tf`` candle closes beyond the last confirmed, still
unbroken swing high (long) or swing low (short) and its body is a displacement.

On the closed trigger.tf bars k: (1) the break is the legacy ``htf_wicks`` break rule (ict_sweep_eval.py:170-187:
``leg_changes(h, l, swing_len)`` sets the last confirmed swing high sh = h[i - swing_len] / low sl = l[i - swing_len]
and clears its broken flag; bar k breaks up when c[k] > sh, not (c[k-1] > sh) and sh not yet broken, down when
c[k] < sl, not (c[k-1] < sl) and sl not yet broken; both -> the short; BOS and CHoCH alike); (2) the displacement is
|c[k] - o[k]| > 1.5 x mean(h[j] - l[j], j = k-14 .. k-1), fail-closed (fewer than 14 rows before k, a NaN in the window
or on bar k, a mean <= 0); (3) a passing break emits Setup(dir, key = t[k], ext = l[k] long / h[k] short, anchor_t =
t[k] + tf, reg_i = act_i = win_i = the entry bar opening at t[k] + tf (none -> dropped), level = nan, window = (t[k],
t[k] + tf)). Funnel (setup stage, per trigger.tf bar whose close lies within the entry data, t[0] <= close < t[-1] +
entry tf): NO_BOS (no break), NO_DISPLACEMENT (a break whose body fails (2)). The optional trigger keys must be null;
entry.zone 'break_window_ob_bb' accepts the kind (structure 'none').

The ``test_c1_*`` section covers H-e2-i5-5m-1 (recipes/gen/e2-i5-c1-patterns-1 / -2: the same kind, tf 1h, with
structure choch + pre_choch_fvg on the 5m track; entry TFs 3m / 5m / 15m)."""
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from u2algo.__main__ import main
from u2algo.engine import core
from u2algo.engine.core import RunConfig, required_intervals, run_symbol
from u2algo.legacy.ict_sweep_eval import Brk, Chart, htf_wicks
from u2algo.parts.trigger import (DISP_MULT, DISP_SMA_LEN, NO_BOS, NO_DISPLACEMENT, Setup, bos_breaks,
                                  build_setups)
from u2algo.recipe import TRIGGER_KINDS, Trigger, diff_recipes, load_recipe, parse_recipe, recipe_hash
from u2algo.smc.luxalgo import LuxOrderBlock
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
GEN = ROOT / "recipes" / "gen"
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
KIND = "bos_displacement"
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
    "pin_fvg_ce": "afa1e4be0f4b", "pin_fvg_touch": "4576b9ac17f4", "sweep_1h": "3232a3fd1675",
    "wick_4h": "2f7ff8bf04e4"}
PORTED = {"wick_4h": "2f7ff8bf04e4", "sweep_1h": "3232a3fd1675", "pin_fvg_touch": "4576b9ac17f4",
          "pin_fvg_ce": "afa1e4be0f4b"}
OPTIONAL = {"wait_bars": 6, "body_max": 0.4, "wick_mult": 1.5, "wick_min": 0.4, "sweep_tf": "15m", "disp_bars": 4,
            "sweep_vol_mult": 2.0}
T0 = 1756684800000                                      # 2025-09-01 00:00 UTC
H, M15 = TF_MS["1h"], TF_MS["15m"]
BAR = (100.0, 101.0, 99.0, 100.0)                       # (open, high, low, close): range 2, no swing of its own
PIVOTS = {20: (100.0, 101.0, 95.0, 100.0),              # swing low 95: leg 0 -> 1 on bar 25 (sl = 95)
          30: (100.0, 105.0, 99.0, 100.0)}              # swing high 105: leg 1 -> 0 on bar 35 (sh = 105)
K = 50                                                  # the break bar; its window k-14 .. k-1 = bars 36..49, range 2
DISP = (100.0, 107.0, 99.5, 106.0)                      # closes 106 > sh 105, body 6 > 1.5 x 2.0
N = 60


# ---- synthetic trigger-TF frames ------------------------------------------------------------------------------------

def _frame(edits=None, n=N, ms=H):
    """``n`` bars of ``ms`` from T0: BAR everywhere except ``edits`` {k: (o, h, l, c)}."""
    edits = {**PIVOTS, K: DISP} if edits is None else edits
    rows = [edits.get(k, BAR) for k in range(n)]
    t = T0 + ms * np.arange(n, dtype=np.int64)
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=pd.Index(t, name="t"))
    return df.assign(volume=1.0)


def _long(**edits):
    """PIVOTS + the displacement break on bar K, then ``edits`` {"b<k>": bar}."""
    return _frame({**PIVOTS, K: DISP, **{int(k[1:]): v for k, v in edits.items()}})


def _mirror(df):
    """The frame reflected at 100 (a long setup becomes the short one)."""
    return pd.DataFrame({"open": 200.0 - df["open"], "high": 200.0 - df["low"], "low": 200.0 - df["high"],
                         "close": 200.0 - df["close"], "volume": df["volume"]}, index=df.index)


def _entry(n=N, start=T0, ms=M15):
    """Entry bars from ``start`` to one trigger hour past the frame: every trigger bar's close opens an entry bar."""
    return np.arange(start, T0 + (n + 1) * H, ms, dtype=np.int64)


def _trig(tf="1h", swing_len=5):
    return Trigger(kind=KIND, tf=tf, swing_len=swing_len, wait_bars=None, body_max=None, wick_mult=None,
                   wick_min=None, sweep_tf=None, disp_bars=None)


def _run(df, t=None, entry_tf="15m", tf="1h"):
    t = _entry(len(df)) if t is None else t
    setups, funnel = build_setups(_trig(tf), entry_tf, t, {tf: df})
    return setups, {k: v for k, v in funnel.items() if v}, t


def _i(t, at):
    i = int(np.searchsorted(t, at))
    assert t[i] == at
    return i


def _want(d, k, ext, t, ms=H):
    bt = T0 + k * ms
    i = _i(t, bt + ms)
    return Setup(d, bt, ext, bt + ms, i, i, i, window=(bt, bt + ms))


# ---- the part: break + displacement --------------------------------------------------------------------------------

def test_constants():
    assert (DISP_MULT, DISP_SMA_LEN, NO_BOS, NO_DISPLACEMENT) == (1.5, 14, "NO_BOS", "NO_DISPLACEMENT")


def test_the_synthetic_frame_has_one_swing_high_and_one_break():
    df = _long()
    assert list(np.flatnonzero(bos_breaks(df, 5))) == [K] and bos_breaks(df, 5)[K] == 1
    rng = (df["high"] - df["low"]).to_numpy()
    assert rng[K - 14:K].mean() == 2.0 and abs(DISP[3] - DISP[0]) > 1.5 * 2.0


def test_long_displacement_break():
    setups, funnel, t = _run(_long())
    assert setups == [_want(1, K, 99.5, t)] and funnel == {NO_BOS: N - 1}
    (s,) = setups
    assert (s.dir, s.key, s.ext, s.anchor_t, s.window) == (1, T0 + K * H, 99.5, T0 + (K + 1) * H,
                                                           (T0 + K * H, T0 + (K + 1) * H))
    assert t[s.reg_i] == T0 + (K + 1) * H and s.reg_i == s.act_i == s.win_i
    assert math.isnan(s.level) and s.fail == "" and s.fail_i == -1


def test_short_mirror():
    setups, funnel, t = _run(_mirror(_long()))
    assert setups == [_want(-1, K, 100.5, t)] and funnel == {NO_BOS: N - 1}
    assert setups[0].ext == 200.0 - DISP[2]                                    # the candle's high


@pytest.mark.parametrize("bar", [(103.0, 107.0, 99.5, 106.0),                  # body 3.0 == 1.5 x 2.0: strict >
                                 (104.0, 107.0, 99.5, 106.0),                  # body 2.0
                                 (106.0, 107.0, 99.5, 105.5)])                 # bearish body 0.5 (close still > 105)
@pytest.mark.parametrize("mirror", [False, True])
def test_a_break_without_displacement_counts_no_displacement(bar, mirror):
    df = _long(**{f"b{K}": bar})
    df = _mirror(df) if mirror else df
    assert bos_breaks(df, 5)[K] == (-1 if mirror else 1)
    setups, funnel, _ = _run(df)
    assert setups == [] and funnel == {NO_BOS: N - 1, NO_DISPLACEMENT: 1}


def test_just_above_the_threshold_passes():
    setups, funnel, t = _run(_long(**{f"b{K}": (102.99, 107.0, 99.5, 106.0)}))
    assert setups == [_want(1, K, 99.5, t)] and funnel == {NO_BOS: N - 1}


def test_a_bearish_body_closing_above_the_swing_high_is_a_long_by_its_size():
    """The body is |close - open|: a red candle that opened far above and closed above sh still displaces."""
    setups, _, t = _run(_long(**{f"b{K}": (112.0, 113.0, 105.5, 106.0)}))
    assert setups == [_want(1, K, 105.5, t)]


@pytest.mark.parametrize("j, ok", [(K - 13, True),            # the row before the window K-12 .. K+1
                                   (K - 12, False), (K + 1, False)])
def test_the_window_is_the_14_rows_before_the_break(j, ok):
    """The break on K + 2 with body 4: a window of range 2 passes (threshold 3); one bar of range 16 inside it lifts
    the mean to (13 x 2 + 16) / 14 = 3.0 (threshold 4.5): fails; the same bar just before the window does not count."""
    df = _frame({**PIVOTS, K + 2: (102.0, 107.0, 99.5, 106.0), j: (100.0, 108.0, 92.0, 100.0)})
    assert list(np.flatnonzero(bos_breaks(df, 5))) == [K + 2]
    setups, funnel, t = _run(df)
    if ok:
        assert setups == [_want(1, K + 2, 99.5, t)] and funnel == {NO_BOS: N - 1}
    else:
        assert setups == [] and funnel == {NO_BOS: N - 1, NO_DISPLACEMENT: 1}


def test_the_bar_itself_is_not_in_its_window():
    """A huge range on bar k does not raise its own threshold."""
    setups, _, t = _run(_long(**{f"b{K}": (100.0, 150.0, 50.0, 106.0)}))
    assert setups == [_want(1, K, 50.0, t)]


# ---- the break rule ------------------------------------------------------------------------------------------------

def test_the_same_swing_high_breaks_once():
    df = _long(b51=(106.0, 113.0, 105.5, 112.5),                 # also closes above 105, c[k-1] > sh: no break
               b53=(100.0, 107.0, 99.5, 106.0))                  # back below, then above again: already broken
    setups, funnel, t = _run(df)
    assert list(np.flatnonzero(bos_breaks(df, 5))) == [K]
    assert setups == [_want(1, K, 99.5, t)] and funnel == {NO_BOS: N - 1}


def test_a_failed_displacement_still_consumes_the_swing():
    df = _long(**{f"b{K}": (104.0, 107.0, 99.5, 106.0)}, b53=(100.0, 107.0, 99.5, 106.0))
    setups, funnel, _ = _run(df)
    assert list(np.flatnonzero(bos_breaks(df, 5))) == [K]
    assert setups == [] and funnel == {NO_BOS: N - 1, NO_DISPLACEMENT: 1}


def _rearm(**edits):
    """After the break on K: swing low 97 on bar 55 (leg -> 1 on 60), swing high 110 on bar 60 (leg -> 0 on 65)."""
    return _frame({**PIVOTS, K: DISP, 52: (100.0, 107.0, 99.5, 106.0), 55: (100.0, 101.0, 97.0, 100.0),
                   60: (100.0, 110.0, 99.0, 100.0), **{int(k[1:]): v for k, v in edits.items()}}, n=80)


def test_a_newly_confirmed_swing_high_rearms_the_break():
    df = _rearm(b67=(100.0, 108.0, 99.5, 107.0),                 # above the broken 105, below the new 110: NO_BOS
                b70=(103.0, 112.0, 102.5, 111.0))                # closes 111 > 110, body 8
    assert list(np.flatnonzero(bos_breaks(df, 5))) == [K, 70]
    setups, funnel, t = _run(df)
    assert setups == [_want(1, K, 99.5, t), _want(1, 70, 102.5, t)] and funnel == {NO_BOS: 78}


def test_without_a_new_swing_high_there_is_no_second_break():
    df = _rearm(b60=BAR, b70=(103.0, 112.0, 102.5, 111.0))        # swing low 97 only: sh stays the broken 105
    assert list(np.flatnonzero(bos_breaks(df, 5))) == [K]
    setups, funnel, t = _run(df)
    assert setups == [_want(1, K, 99.5, t)] and funnel == {NO_BOS: 79}


def _choch_bos():
    """The long break on K; swing low 97 (bar 55, leg -> 1 on 60), swing high 110 (bar 60, leg -> 0 on 65); bar 66
    closes 96 < 97: a bearish CHoCH (body 5 > 1.5 x 39 / 14); swing low 93 (bar 70, leg -> 1 on 75); bar 78 closes
    92 < 93: a bearish BOS (body 7 > 1.5 x 38 / 14)."""
    return _frame({**PIVOTS, K: DISP, 55: (100.0, 101.0, 97.0, 100.0), 60: (100.0, 110.0, 99.0, 100.0),
                   66: (101.0, 101.5, 95.5, 96.0), 70: (100.0, 101.0, 93.0, 100.0), 78: (99.0, 99.5, 91.0, 92.0)},
                  n=80)


def test_choch_and_bos_breaks_alike():
    """No trend-state filter: the opposite-direction break (CHoCH) and the same-direction one (BOS) both emit."""
    df = _choch_bos()
    brk = bos_breaks(df, 5)
    assert list(np.flatnonzero(brk)) == [K, 66, 78] and list(brk[[K, 66, 78]]) == [1, -1, -1]
    setups, funnel, t = _run(df)
    assert setups == [_want(1, K, 99.5, t), _want(-1, 66, 101.5, t), _want(-1, 78, 99.5, t)]
    assert funnel == {NO_BOS: 77}


def test_no_break_before_a_swing_is_confirmed():
    df = _frame({30: (100.0, 105.0, 99.0, 100.0), K: DISP})       # no prior swing low: leg stays 0, sh never set
    assert not bos_breaks(df, 5).any()
    assert _run(df)[:2] == ([], {NO_BOS: N})


def test_swing_len_is_read():
    df = _long()
    assert list(np.flatnonzero(bos_breaks(df, 3))) == [K]
    assert not bos_breaks(df, 25).any()                           # bar 30's high is confirmed after bar 50 at best
    setups, funnel = build_setups(_trig(swing_len=25), "15m", _entry(), {"1h": df})
    assert setups == [] and dict(funnel) == {NO_BOS: N}


# ---- fail-closed displacement -------------------------------------------------------------------------------------

def _early(k):
    """Swing low 95 on bar 1 (leg -> 1 on 6), swing high 105 on bar 3 (leg -> 0 on 8), the break on bar k."""
    return _frame({1: (100.0, 101.0, 95.0, 100.0), 3: (100.0, 105.0, 99.0, 100.0), k: DISP})


@pytest.mark.parametrize("k, ok", [(13, False), (14, True)])
def test_fewer_than_14_rows_before_the_break_fail_closed(k, ok):
    df = _early(k)
    assert list(np.flatnonzero(bos_breaks(df, 5))) == [k]
    setups, funnel, t = _run(df)
    if ok:
        assert setups == [_want(1, k, 99.5, t)] and funnel == {NO_BOS: N - 1}
    else:
        assert setups == [] and funnel == {NO_BOS: N - 1, NO_DISPLACEMENT: 1}


@pytest.mark.parametrize("col", ["high", "low"])
@pytest.mark.parametrize("j", [K - 14, K - 7, K - 1])
def test_a_nan_in_the_window_fails_closed(col, j):
    df = _long()
    df.loc[T0 + j * H, col] = np.nan
    assert list(np.flatnonzero(bos_breaks(df, 5))) == [K]
    setups, funnel, _ = _run(df)
    assert setups == [] and funnel == {NO_BOS: N - 1, NO_DISPLACEMENT: 1}


def test_a_nan_before_the_window_does_not_count():
    df = _frame({**PIVOTS, K + 2: DISP})                          # the break on K + 2: window K-12 .. K+1
    df.loc[T0 + (K - 13) * H, "high"] = np.nan
    assert list(np.flatnonzero(bos_breaks(df, 5))) == [K + 2]
    setups, funnel, t = _run(df)
    assert setups == [_want(1, K + 2, 99.5, t)] and funnel == {NO_BOS: N - 1}
    df.loc[T0 + (K - 12) * H, "high"] = np.nan
    assert _run(df)[:2] == ([], {NO_BOS: N - 1, NO_DISPLACEMENT: 1})


@pytest.mark.parametrize("col", ["open", "high", "low"])
def test_a_nan_on_the_break_bar_fails_closed(col):
    df = _long()
    df.loc[T0 + K * H, col] = np.nan
    assert bos_breaks(df, 5)[K] == 1
    setups, funnel, _ = _run(df)
    assert setups == [] and funnel == {NO_BOS: N - 1, NO_DISPLACEMENT: 1}


@pytest.mark.parametrize("bar", [(100.0, 100.0, 100.0, 100.0),    # zero range: mean 0
                                 (100.0, 99.0, 101.0, 100.0)])    # inverted bars: mean -2
def test_a_mean_at_or_below_zero_fails_closed(bar):
    df = _frame({**PIVOTS, **{j: bar for j in range(K - 14, K)}, K: DISP})
    assert list(np.flatnonzero(bos_breaks(df, 5))) == [K]
    setups, funnel, _ = _run(df)
    assert setups == [] and funnel == {NO_BOS: N - 1, NO_DISPLACEMENT: 1}


# ---- registration and the funnel's scope ---------------------------------------------------------------------------

def test_a_setup_needs_the_entry_bar_at_its_close():
    t = np.array([x for x in _entry() if x != T0 + (K + 1) * H], dtype=np.int64)   # a gap at the candle's close
    setups, funnel, _ = _run(_long(), t=t)
    assert setups == [] and funnel == {NO_BOS: N - 1}             # counted (its close lies in the data), dropped
    t = _entry()[:_i(_entry(), T0 + (K + 1) * H)]                 # the data ends at the candle's close
    assert _run(_long(), t=t)[:2] == ([], {NO_BOS: K})            # bars 0 .. K-1 counted, K closes at the end
    t = _entry()[:_i(_entry(), T0 + (K + 1) * H) + 1]             # the last entry bar opens at its close
    setups, funnel, t = _run(_long(), t=t)
    assert setups == [_want(1, K, 99.5, t)] and setups[0].reg_i == len(t) - 1 and funnel == {NO_BOS: K}


def test_funnel_counts_the_bars_whose_close_lies_in_the_entry_data():
    t = np.arange(T0 + 40 * H, T0 + 55 * H, M15, dtype=np.int64)  # closes T0 + 40h .. T0 + 54h: bars 39 .. 53
    setups, funnel, t = _run(_long(), t=t)
    assert setups == [_want(1, K, 99.5, t)] and funnel == {NO_BOS: 14}
    t = np.arange(T0 + 40 * H + M15, T0 + 55 * H, M15, dtype=np.int64)   # bar 39 closes before the first entry bar
    assert _run(_long(), t=t)[1] == {NO_BOS: 13}


@pytest.mark.parametrize("entry_tf", ["15m", "5m", "3m"])
def test_registration_on_any_entry_tf(entry_tf):
    setups, _, t = _run(_long(), t=_entry(ms=TF_MS[entry_tf]), entry_tf=entry_tf)
    assert setups == [_want(1, K, 99.5, t)] and t[setups[0].reg_i] == T0 + (K + 1) * H


def test_a_4h_trigger():
    df = _frame(ms=TF_MS["4h"])
    t = np.arange(T0, T0 + (N + 1) * TF_MS["4h"], M15, dtype=np.int64)
    setups, funnel = build_setups(_trig("4h"), "15m", t, {"4h": df})
    assert setups == [_want(1, K, 99.5, t, ms=TF_MS["4h"])] and dict(funnel) == {NO_BOS: N - 1}


def test_no_data():
    empty = _long().iloc[:0]
    setups, funnel = build_setups(_trig(), "15m", _entry(), {"1h": empty})
    assert setups == [] and dict(funnel) == {}
    setups, funnel = build_setups(_trig(), "15m", np.array([], dtype=np.int64), {"1h": _long()})
    assert setups == [] and dict(funnel) == {}


def test_later_bars_never_change_a_setup():
    want, _, t = _run(_long())
    for j in range(K + 1, N):
        for bar in ((100.0, 150.0, 50.0, 140.0), (100.0, 150.0, 50.0, 60.0), (np.nan,) * 4):
            assert _run(_long(**{f"b{j}": bar}), t=t)[0][:1] == want, (j, bar)


# ---- the legacy break rule on the fixtures -------------------------------------------------------------------------

def _legacy_breaks(df, size):
    """``brk`` of legacy ``htf_wicks`` per bar, read off its frame (ict_sweep_eval.py:184-187) with a line tracer: the
    last value seen in iteration i is the final one (the ``if brk:`` line always follows the assignments)."""
    code, seen = htf_wicks.__code__, {}

    def local(frame, event, arg):
        if event == "line":
            loc = frame.f_locals
            if "brk" in loc and "i" in loc:
                seen[loc["i"]] = loc["brk"]
        return local

    def tracer(frame, event, arg):
        return local if frame.f_code is code else None

    old = sys.gettrace()
    sys.settrace(tracer)
    try:
        htf_wicks(df, size, TF_MS["1h"], 6, 0.4, 1.5, 0.4)
    finally:
        sys.settrace(old)
    return np.array([seen[i] for i in range(len(df))], dtype=int)


def _fixture(intervals, symbol):
    return {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in intervals}


def test_the_tracer_reads_the_legacy_breaks_of_the_synthetic_frame():
    for df, d in ((_long(), 1), (_mirror(_long()), -1)):
        legacy = _legacy_breaks(df, 5)
        assert list(np.flatnonzero(legacy)) == [K] and legacy[K] == d


@pytest.mark.parametrize("make", [_long, lambda: _mirror(_long()), _choch_bos, lambda: _mirror(_choch_bos()),
                                  lambda: _rearm(b67=(100.0, 108.0, 99.5, 107.0), b70=(103.0, 112.0, 102.5, 111.0)),
                                  lambda: _rearm(b60=BAR, b70=(103.0, 112.0, 102.5, 111.0)),
                                  lambda: _long(b51=(106.0, 113.0, 105.5, 112.5), b53=(100.0, 107.0, 99.5, 106.0)),
                                  lambda: _early(13)])
def test_the_synthetic_breaks_are_the_legacy_ones(make):
    df = make()
    for size in (3, 5, 25):
        assert np.array_equal(bos_breaks(df, size), _legacy_breaks(df, size)), size


@pytest.mark.parametrize("symbol", SYMBOLS)
@pytest.mark.parametrize("tf", ["1h", "4h"])
def test_breaks_equal_legacy_htf_wicks_on_the_fixtures(symbol, tf):
    df = _fixture([tf], symbol)[tf]
    for size in (5, 3):
        legacy, ours = _legacy_breaks(df, size), bos_breaks(df, size)
        assert (legacy == 1).sum() > 0 and (legacy == -1).sum() > 0
        assert np.array_equal(ours, legacy), (symbol, tf, size)


def _oracle(df, t, entry_ms, size=5):
    """Setups' (dir, key) and the funnel from the legacy breaks and a pandas rolling SMA of the range."""
    brk = _legacy_breaks(df, size)
    mean = (df["high"] - df["low"]).rolling(14).mean().shift(1).to_numpy()
    body = (df["close"] - df["open"]).abs().to_numpy()
    disp = (body > 1.5 * mean) & (mean > 0)
    close = df.index.to_numpy(dtype=np.int64) + TF_MS["1h"]
    seen, opens = (close >= t[0]) & (close < t[-1] + entry_ms), set(t.tolist())
    keys = [(int(brk[k]), int(df.index[k])) for k in np.flatnonzero(seen & (brk != 0) & disp) if close[k] in opens]
    return keys, {NO_BOS: int((seen & (brk == 0)).sum()), NO_DISPLACEMENT: int((seen & (brk != 0) & ~disp).sum())}


@pytest.mark.parametrize("symbol", SYMBOLS)
@pytest.mark.parametrize("entry_tf", ["15m", "5m"])
def test_fixture_setups_and_funnel_match_the_oracle(symbol, entry_tf):
    data = _fixture([entry_tf, "1h"], symbol)
    t = data[entry_tf].index.to_numpy(dtype=np.int64)
    setups, funnel = build_setups(_trig(), entry_tf, t, data)
    keys, want = _oracle(data["1h"], t, TF_MS[entry_tf])
    assert {s.dir for s in setups} == {1, -1} and all(want.values())
    assert [(s.dir, s.key) for s in setups] == keys and dict(funnel) == want
    h1 = data["1h"]
    for s in setups:
        row = h1.loc[s.key]
        assert s.ext == (row["low"] if s.dir == 1 else row["high"])
        assert (s.anchor_t, s.window, t[s.reg_i]) == (s.key + H, (s.key, s.key + H), s.key + H)
        assert s.reg_i == s.act_i == s.win_i and math.isnan(s.level)


# ---- recipe schema -------------------------------------------------------------------------------------------------

def _raw(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


NULL_TRIGGER = dict(kind=KIND, tf="1h", swing_len=5, wait_bars=None, body_max=None, wick_mult=None, wick_min=None,
                    sweep_tf=None, disp_bars=None)
REQUEST_BASES = {"e2-i5-s1-structure-1": "wick_4h", "e2-i5-s1-structure-2": "gen/e2-i3-comparator-2"}


def _request_raw(name):
    """The request recipe from its tracked base: the trigger swapped (-2 also gains filters.bias_1d {len: 25})."""
    raw = _raw(ROOT / "recipes" / f"{REQUEST_BASES[name]}.yaml")
    raw.pop("meta", None)
    raw["name"] = name
    raw["trigger"].update(NULL_TRIGGER)
    if name.endswith("-2"):
        raw["filters"]["bias_1d"] = {"len": 25}
    return raw


def _wick(**trigger):
    raw = _request_raw("e2-i5-s1-structure-1")
    raw["trigger"].update(trigger)
    return raw


def test_kind_is_appended_last():
    # prior_day_deviation (tests/test_part_prior_day_deviation.py) is appended after it; the first five keep their order
    assert TRIGGER_KINDS[:5] == ("htf_wick", "htf_sweep", "pin_sweep", "asian_range_sweep", KIND)


@pytest.mark.parametrize("name", sorted(PINNED_HASHES))
def test_every_tracked_recipe_keeps_its_hash(name):
    assert recipe_hash(load_recipe(ROOT / "recipes" / f"{name}.yaml")) == PINNED_HASHES[name]


@pytest.mark.parametrize("name", sorted(PORTED))
def test_the_ported_recipes_keep_their_hash(name):
    assert recipe_hash(load_recipe(ROOT / "recipes" / f"{name}.yaml")) == PORTED[name]


def test_break_window_ob_bb_accepts_the_kind():
    r, base = parse_recipe(_request_raw("e2-i5-s1-structure-1")), load_recipe(ROOT / "recipes" / "wick_4h.yaml")
    assert r.trigger == _trig() and (r.structure.kind, r.entry.zone) == ("none", "break_window_ob_bb")
    assert recipe_hash(r) != recipe_hash(base)
    assert diff_recipes(base, r) == [("name", "wick_4h", "e2-i5-s1-structure-1"), ("trigger.body_max", 0.4, None),
                                     ("trigger.kind", "htf_wick", KIND), ("trigger.tf", "4h", "1h"),
                                     ("trigger.wait_bars", 6, None), ("trigger.wick_min", 0.4, None),
                                     ("trigger.wick_mult", 1.5, None)]


def test_choch_pre_choch_fvg_accepts_the_kind():
    r = parse_recipe(_request_raw("e2-i5-s1-structure-2"))
    base = load_recipe(GEN / "e2-i3-comparator-2.yaml")
    assert r.trigger == _trig() and (r.structure.kind, r.entry.zone) == ("choch", "pre_choch_fvg")
    assert diff_recipes(base, r) == [("filters.bias_1d", None, {"len": 25}), ("name", base.name, r.name),
                                     ("trigger.body_max", 0.4, None), ("trigger.disp_bars", 2, None),
                                     ("trigger.kind", "pin_sweep", KIND), ("trigger.sweep_tf", "15m", None),
                                     ("trigger.wick_min", 0.66, None), ("trigger.wick_mult", 1.5, None)]


def test_choch_ob_accepts_the_kind():
    raw = _request_raw("e2-i5-s1-structure-2")
    raw["entry"] = {"zone": "choch_ob", "price": "touch"}
    assert parse_recipe(raw).entry.zone == "choch_ob"


@pytest.mark.parametrize("tf", ["3m", "15m", "4h", "1d"])
def test_any_trigger_tf_loads(tf):
    assert parse_recipe(_wick(tf=tf)).trigger == _trig(tf)


@pytest.mark.parametrize("key", sorted(OPTIONAL))
def test_optional_trigger_keys_must_be_null(key):
    with pytest.raises(ValueError, match=rf"trigger\.{key}: not used by trigger kind '{KIND}'; must be null"):
        parse_recipe(_wick(**{key: OPTIONAL[key]}))


def test_swing_len_stays_required_and_positive():
    with pytest.raises(ValueError, match=r"trigger\.swing_len: must be > 0"):
        parse_recipe(_wick(swing_len=0))
    raw = _wick()
    del raw["trigger"]["swing_len"]
    with pytest.raises(ValueError, match=r"trigger\.swing_len: missing key"):
        parse_recipe(raw)


BWOB_MSG = (r"entry\.zone: 'break_window_ob_bb' needs trigger\.kind 'htf_wick' or 'bos_displacement' and "
            r"structure\.kind 'none'")


def test_break_window_ob_bb_with_structure_choch_rejected():
    with pytest.raises(ValueError, match=BWOB_MSG):
        parse_recipe({**_wick(), "structure": {"kind": "choch", "window_h": 4}})


@pytest.mark.parametrize("kind, extra", [("htf_sweep", {}), ("asian_range_sweep", {}),
                                         ("pin_sweep", {"body_max": 0.4, "wick_mult": 1.5, "wick_min": 0.4,
                                                        "disp_bars": 4})])
def test_break_window_ob_bb_still_rejects_the_other_kinds(kind, extra):
    with pytest.raises(ValueError, match=BWOB_MSG):
        parse_recipe(_wick(kind=kind, **extra))


def test_other_zones_still_need_structure_choch():
    raw = _wick()
    raw["entry"] = {"zone": "pre_choch_fvg", "price": "touch"}
    with pytest.raises(ValueError, match=r"entry\.zone: 'pre_choch_fvg' needs structure\.kind 'choch'"):
        parse_recipe(raw)


def test_every_problem_is_listed():
    with pytest.raises(ValueError) as e:
        parse_recipe({**_wick(wait_bars=6, swing_len=0), "structure": {"kind": "choch", "window_h": 4}})
    msg = str(e.value)
    assert all(s in msg for s in ("trigger.wait_bars: not used by trigger kind 'bos_displacement'",
                                  "trigger.swing_len: must be > 0", "entry.zone: 'break_window_ob_bb' needs"))


def test_no_extra_interval():
    for name in REQUEST_BASES:
        r = parse_recipe(_request_raw(name))
        for tf in ("15m", "5m", "3m"):
            assert required_intervals(r, tf) == list(dict.fromkeys([tf, "1h", *(["15m"] if name.endswith("-2")
                                                                               else []), "1d"]))


@pytest.mark.parametrize("name", sorted(REQUEST_BASES))
def test_request_recipes_validate_and_equal_their_construction(name, capsys):
    path = GEN / f"{name}.yaml"
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    r = load_recipe(path)
    assert r == parse_recipe(_request_raw(name)) and diff_recipes(r, parse_recipe(_request_raw(name))) == []
    assert r.meta == {"hypothesis": "H-e2-i5-15m-2", "base": REQUEST_BASES[name].split("/")[-1],
                      "agent": "s1-structure"}
    assert main(["validate", str(path)]) == 0
    assert capsys.readouterr().out.startswith(f"ok {path.as_posix()} {name} ")


def test_cli_validate_and_diff(tmp_path, capsys):
    p = tmp_path / "wick_4h.yaml"                       # validate wants name == file stem
    p.write_text(yaml.safe_dump({**_wick(), "name": "wick_4h"}, sort_keys=False), encoding="utf-8")
    assert main(["validate", str(p)]) == 0
    capsys.readouterr()
    assert main(["diff", str(ROOT / "recipes" / "wick_4h.yaml"), str(p)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == ['trigger.body_max: 0.4 -> null',
                                                        'trigger.kind: "htf_wick" -> "bos_displacement"',
                                                        'trigger.tf: "4h" -> "1h"', 'trigger.wait_bars: 6 -> null',
                                                        'trigger.wick_min: 0.4 -> null',
                                                        'trigger.wick_mult: 1.5 -> null']
    (tmp_path / "bad").mkdir()
    bad = tmp_path / "bad" / "wick_4h.yaml"
    bad.write_text(yaml.safe_dump({**_wick(wait_bars=6), "name": "wick_4h"}, sort_keys=False), encoding="utf-8")
    assert main(["validate", str(bad)]) == 1


# ---- the engine on a hand-built entry chart -------------------------------------------------------------------------

REG = (K + 1) * 4                                       # 15m entry bar opening at the candle's close (T0 + 51h)
WIN = range(K * 4, REG)                                 # entry bars opening inside the candle [T0 + 50h, T0 + 51h)


def _px(d, p):
    return p if d == 1 else 200.0 - p


def _ob(d, top, bot, created, mitigated=-1, opposite=False):
    """(LuxOrderBlock, its direction) for a trade of direction d: priced in the long frame (reflected for d = -1), of
    direction d, or -d when ``opposite``."""
    od = -d if opposite else d
    hi, lo = sorted((_px(d, top), _px(d, bot)), reverse=True)
    return LuxOrderBlock(hi, lo, created, "", "BULL" if od == 1 else "BEAR", True, created, mitigated), od


def _chart(d=1, obs=(), breaks=(), fvgs=(), piv_hi=(), bars=None):
    """Entry 15m chart: close 104 (long frame) on every bar, range +-0.5, ATR 1; ``bars`` {i: (o, h, l, c)}."""
    t = _entry()
    n = len(t)
    o, h, l, c = np.full(n, 104.0), np.full(n, 104.5), np.full(n, 103.5), np.full(n, 104.0)
    for i, (bo, bh, bl, bc) in (bars or {}).items():
        o[i], h[i], l[i], c[i] = bo, bh, bl, bc
    if d == -1:
        o, h, l, c = 200.0 - o, 200.0 - l, 200.0 - h, 200.0 - c
    ch = Chart(t=t, o=o, h=h, l=l, c=c, atr14=np.ones(n), lux=None)
    ch.obs = list(obs)
    ch.breaks = sorted(breaks, key=lambda b: b.idx)
    ch.break_idx = [b.idx for b in ch.breaks]
    ch.fvg_list = list(fvgs)
    ch.piv_hi = list(piv_hi)
    return ch


def _engine(monkeypatch, recipe, ch, df):
    monkeypatch.setattr(core.chart, "build", lambda frame, symbol="", interval="": ch)
    m15 = pd.DataFrame({"open": ch.o, "high": ch.h, "low": ch.l, "close": ch.c, "volume": 1.0},
                       index=pd.Index(ch.t, name="t"))
    return run_symbol(recipe, RunConfig(entry_tf="15m"), {"15m": m15, "1h": df}, "TESTUSDT")


def _no_bias(name):
    raw = _request_raw(name)
    raw["filters"].pop("bias_1d")
    return parse_recipe(raw)


def _armed(res):
    return [e for e in res.events if e["kind"] == "ARMED"]


def _nz(funnel):
    return {k: v for k, v in funnel.items() if v}         # register() adds REPLACED += 0 for structure choch


@pytest.mark.parametrize("d", [1, -1])
@pytest.mark.parametrize("created", [WIN[0], WIN[1], WIN[-1]])
def test_engine_break_window_zone_is_the_ob_created_inside_the_candle(monkeypatch, d, created):
    """Long: the bullish OB 103/102 created inside the candle, below the close 104, is the zone (limit 103, stop
    min(ext 99.5, 102) - 0.5 x ATR 1 = 99, risk 4); the bearish OB 110/111 is TP1 (7 >= 1.5 x 4). Short mirrored."""
    df = _long() if d == 1 else _mirror(_long())
    ch = _chart(d, obs=[_ob(d, 103.0, 102.0, created), _ob(d, 111.0, 110.0, 100, opposite=True)])
    res = _engine(monkeypatch, _no_bias("e2-i5-s1-structure-1"), ch, df)
    assert [(e["t"], e["dir"], e["limit"], e["sl"], e["tp1"], e["tp2"], e["src"]) for e in _armed(res)] == \
        [(T0 + (K + 1) * H, d, _px(d, 103.0), _px(d, 99.0), _px(d, 110.0), None, "break_window_ob_bb")]
    assert _nz(res.funnel) == {NO_BOS: N - 1, "SEEN": 1, "ARMED": 1}


@pytest.mark.parametrize("d", [1, -1])
@pytest.mark.parametrize("created", [WIN[0] - 1, REG, REG + 2])
def test_engine_an_ob_created_outside_the_candle_is_no_zone(monkeypatch, d, created):
    df = _long() if d == 1 else _mirror(_long())
    ch = _chart(d, obs=[_ob(d, 103.0, 102.0, created), _ob(d, 111.0, 110.0, 100, opposite=True)])
    res = _engine(monkeypatch, _no_bias("e2-i5-s1-structure-1"), ch, df)
    assert _armed(res) == [] and _nz(res.funnel) == {NO_BOS: N - 1, "SEEN": 1, "NO_ZONE": 1}


@pytest.mark.parametrize("obs", [[], [_ob(1, 105.0, 104.5, WIN[1])],          # above the close: not a pullback zone
                                 [_ob(1, 103.0, 102.0, WIN[1], opposite=True)],  # opposite, unmitigated
                                 [_ob(1, 103.0, 102.0, WIN[1], WIN[2])]])     # mitigated inside the candle
def test_engine_no_such_ob_is_no_zone(monkeypatch, obs):
    ch = _chart(1, obs=[*obs, _ob(1, 111.0, 110.0, 100, opposite=True)])
    res = _engine(monkeypatch, _no_bias("e2-i5-s1-structure-1"), ch, _long())
    assert _nz(res.funnel) == {NO_BOS: N - 1, "SEEN": 1, "NO_ZONE": 1}


def test_engine_a_breaker_mitigated_inside_the_candle_is_the_zone(monkeypatch):
    ch = _chart(1, obs=[_ob(1, 103.0, 102.0, 100, WIN[2], opposite=True),
                        _ob(1, 111.0, 110.0, 100, opposite=True)])
    res = _engine(monkeypatch, _no_bias("e2-i5-s1-structure-1"), ch, _long())
    assert [(e["limit"], e["sl"], e["tp1"]) for e in _armed(res)] == [(103.0, 99.0, 110.0)]


def test_engine_a_dropped_setup_is_never_seen(monkeypatch):
    ch = _chart(1, obs=[_ob(1, 103.0, 102.0, WIN[1]), _ob(1, 111.0, 110.0, 100, opposite=True)])
    keep = ch.t != T0 + (K + 1) * H
    gap = Chart(t=ch.t[keep], o=ch.o[keep], h=ch.h[keep], l=ch.l[keep], c=ch.c[keep], atr14=ch.atr14[keep], lux=None)
    res = _engine(monkeypatch, _no_bias("e2-i5-s1-structure-1"), gap, _long())
    assert _nz(res.funnel) == {NO_BOS: N - 1} and res.events == []


def _brk(i):
    return Brk(i, int(_entry()[i]), 1, True, None)


@pytest.mark.parametrize("breaks, want", [([WIN[1]], {"CHOCH_TIMEOUT": 1}),     # opens inside the candle: skipped
                                          ([REG], {"NO_FVG": 1}),             # opens at the candle's close
                                          ([REG + 4], {"NO_FVG": 1}),
                                          ([WIN[1], REG + 4], {"NO_FVG": 1})])
def test_engine_the_choch_search_starts_at_the_candle_close(monkeypatch, breaks, want):
    ch = _chart(1, breaks=[_brk(i) for i in breaks])
    res = _engine(monkeypatch, _no_bias("e2-i5-s1-structure-2"), ch, _long())
    assert _nz(res.funnel) == {NO_BOS: N - 1, "SEEN": 1, **want}


@pytest.mark.parametrize("low, want", [(99.4, {"TAKEN": 1}), (99.5, {"NO_FVG": 1})])
def test_engine_a_low_below_the_candle_low_before_the_choch_is_taken(monkeypatch, low, want):
    ch = _chart(1, breaks=[_brk(REG + 4)], bars={REG + 2: (103.0, 104.0, low, 103.5)})
    res = _engine(monkeypatch, _no_bias("e2-i5-s1-structure-2"), ch, _long())
    assert _nz(res.funnel) == {NO_BOS: N - 1, "SEEN": 1, **want}


@pytest.mark.parametrize("det, armed", [(REG + 2, True), (REG - 1, False)])
def test_engine_pre_choch_fvg_arms_from_the_candle_close(monkeypatch, det, armed):
    """The FVG 103/102 detected between the anchor (the candle's close) and the CHoCH arms at its touch: stop = ext
    99.5 - 0.20 %, TP1 = the 15m LIQ 115 (> 1.8 R); one detected before the anchor (inside the candle) is not used."""
    m = det - 1                                                    # the FVG's middle candle, body 2 of range 3
    ch = _chart(1, breaks=[_brk(REG + 4)], fvgs=[(det, 1, 103.0, 102.0, 10 ** 6, m)],
                piv_hi=[(100, 115.0, 10 ** 6)], bars={m: (102.0, 104.5, 101.5, 104.0)})
    res = _engine(monkeypatch, _no_bias("e2-i5-s1-structure-2"), ch, _long())
    if armed:
        (e,) = _armed(res)
        assert (e["t"], e["dir"], e["limit"], e["tp1"], e["src"]) == (int(ch.t[REG + 4]), 1, 103.0, 115.0,
                                                                      "pre_choch_fvg")
        assert e["sl"] == pytest.approx(99.5 * (1 - 0.20 / 100))
        assert _nz(res.funnel) == {NO_BOS: N - 1, "SEEN": 1, "ARMED": 1}
    else:
        assert _nz(res.funnel) == {NO_BOS: N - 1, "SEEN": 1, "NO_FVG": 1}


# ---- look-ahead ----------------------------------------------------------------------------------------------------

CUTS = 20                                               # per (trigger TF, entry TF) and fixture
LOOKAHEAD = [("1h", "15m"), ("1h", "5m"), ("4h", "15m")]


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
def test_setups_and_funnel_do_not_depend_on_later_bars(trig_tf, entry_tf):
    """Cuts on registration bars, the bar before each, and a grid: the setups registered by the cut are those of the
    full run, and the funnel of the trigger bars known by the cut equals the full data's for the same entry bars."""
    trig, on_cut = _trig(trig_tf), 0
    for symbol in SYMBOLS:
        data = _fixture(dict.fromkeys([entry_tf, trig_tf]), symbol)
        t = data[entry_tf].index.to_numpy(dtype=np.int64)
        full, full_funnel = build_setups(trig, entry_tf, t, data)
        assert {s.dir for s in full} == {1, -1} and full_funnel[NO_BOS] and full_funnel[NO_DISPLACEMENT], symbol
        cuts = _cut_bars(sorted({s.reg_i for s in full}), len(t))
        assert len(cuts) >= 20, symbol
        for k in cuts:
            part, part_funnel = build_setups(trig, entry_tf, t[:k + 1], _truncate(data, int(t[k]) + TF_MS[entry_tf]))
            ref, ref_funnel = build_setups(trig, entry_tf, t[:k + 1], data)
            assert part == ref == [s for s in full if s.reg_i <= k], (symbol, k)
            assert part_funnel == ref_funnel, (symbol, k)
            on_cut += sum(s.reg_i == k for s in part)
    assert on_cut > 0


def _key(t):
    return (t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r, t.why,
            t.legs, t.src)


def _engine_recipe(name, open_gates):
    """The request recipe; ``open_gates`` drops its filters and fvg_body_min, widens the CHoCH window to 12 h and
    lowers tp.min_rr to 1.0 (tp1_at_r off), so the choch path also arms on the short fixtures."""
    raw = _request_raw(name)
    if open_gates:
        raw["filters"] = {}
        raw["entry"].pop("fvg_body_min", None)
        raw["structure"]["window_h"] = 12
        raw["tp"]["min_rr"] = 1.0
        raw["lifecycle"]["tp1_at_r"] = None
    return parse_recipe(raw)


@pytest.mark.parametrize("name, open_gates", [("e2-i5-s1-structure-1", False), ("e2-i5-s1-structure-2", False),
                                              ("e2-i5-s1-structure-2", True)])
def test_truncating_future_bars_leaves_closed_trades_unchanged(name, open_gates):
    """On both fixtures at 15m, cuts on the ARMED bars (and the bar before each) and a grid: trades closed before each
    cut, the limits armed by it and the setup-stage funnel of the trigger bars known by it are those of the full run."""
    rec = _engine_recipe(name, open_gates)
    cfg = RunConfig(entry_tf="15m")
    n_trades = n_armed = n_seen = n_cuts = 0
    for symbol in SYMBOLS:
        data = _fixture(required_intervals(rec, cfg.entry_tf), symbol)
        t = data[cfg.entry_tf].index.to_numpy(dtype=np.int64)
        res = run_symbol(rec, cfg, data, symbol)
        full = [_key(x) for x in res.trades]
        armed = [e for e in res.events if e["kind"] == "ARMED"]
        n_trades, n_seen = n_trades + len(full), n_seen + res.funnel.get("SEEN", 0)
        marked = sorted({_i(t, e["t"]) for e in armed})
        grid = np.linspace(len(t) // 4, len(t) - 2, 10).astype(int)
        for k in sorted({*marked[:5], *(i - 1 for i in marked[:5]), *grid}):
            cut = int(t[k]) + TF_MS[cfg.entry_tf]
            part = run_symbol(rec, cfg, _truncate(data, cut), symbol)
            assert [x for x in [_key(x) for x in part.trades] if x[1] < t[k]] == [x for x in full if x[1] < t[k]]
            want = [e for e in armed if e["t"] <= t[k]]
            assert [e for e in part.events if e["kind"] == "ARMED"] == want, (symbol, k)
            _, ref_funnel = build_setups(rec.trigger, cfg.entry_tf, t[:k + 1], data)
            got = {key: part.funnel.get(key, 0) for key in (NO_BOS, NO_DISPLACEMENT)}
            assert got == {key: ref_funnel.get(key, 0) for key in (NO_BOS, NO_DISPLACEMENT)}, (symbol, k)
            n_armed, n_cuts = n_armed + len(want), n_cuts + 1
    assert n_seen > 0 and n_cuts >= 20
    if name.endswith("-1") or open_gates:
        assert n_armed > 0


# ---- H-e2-i5-5m-1 (c1-patterns): the same part, 1h trigger on the 5m track -----------------------------------------
# recipes/gen/e2-i5-c1-patterns-1 / -2 = the 5m champion e1-i2-e1-sizing-2 / the merged e2-i3-comparator-2 with the
# trigger swapped from pin_sweep to bos_displacement (tf 1h, swing_len 5); structure choch window_h 4, entry
# pre_choch_fvg touch and sl ext 0.20 % unchanged. The setups arm on an entry-TF CHoCH in their direction whose break
# bar opens at / after the candle's close; an entry low below the candle's low (long) first takes them.

M5, M3 = TF_MS["5m"], TF_MS["3m"]
C1_BASES = {"e2-i5-c1-patterns-1": "gen/e1-i2-e1-sizing-2", "e2-i5-c1-patterns-2": "gen/e2-i3-comparator-2"}
C1_HASHES = {"e2-i5-c1-patterns-1": "a590a6c42429", "e2-i5-c1-patterns-2": "797349553058"}   # `validate` output
C1_OLD = {"e2-i5-c1-patterns-1": (0.4, 4, 0.4), "e2-i5-c1-patterns-2": (0.4, 2, 0.66)}  # body_max, disp_bars, wick_min
UNIT = (100.0, 100.5, 99.5, 100.0)                      # range 1.0
UNIT_PIVOTS = {20: (100.0, 100.5, 95.0, 100.0),         # swing low 95: leg 0 -> 1 on bar 25
               30: (100.0, 105.0, 99.5, 100.0)}         # swing high 105: leg 1 -> 0 on bar 35 (sh = 105)
SMALL_CROSS = (104.8, 105.4, 104.6, 105.2)              # closes 105.2 > sh, body 0.4: a break, no displacement


def _unit(edits=None, n=N):
    """``n`` 1h bars of range 1.0 from T0 with UNIT_PIVOTS, then ``edits`` {k: (o, h, l, c)}."""
    rows = [{**UNIT_PIVOTS, **(edits or {})}.get(k, UNIT) for k in range(n)]
    t = T0 + H * np.arange(n, dtype=np.int64)
    return pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=pd.Index(t, name="t")).assign(volume=1.0)


def _brk_bar(body):
    """The break candle: closes 106 above sh 105 with |close - open| = body; range 20 (low 94, high 114)."""
    return (106.0 - body, 114.0, 94.0, 106.0)


def _c1_raw(name):
    """The c1-patterns request recipe from its tracked base: only the trigger swapped."""
    raw = _raw(ROOT / "recipes" / f"{C1_BASES[name]}.yaml")
    raw.pop("meta", None)
    raw["name"] = name
    raw["trigger"].update(NULL_TRIGGER)
    return raw


def _c1(name):
    return parse_recipe(_c1_raw(name))


def _run5(df, entry_tf="5m"):
    return _run(df, t=_entry(ms=TF_MS[entry_tf]), entry_tf=entry_tf)


@pytest.mark.parametrize("entry_tf", ["5m", "3m", "15m"])
def test_c1_long_body_1_6_over_unit_ranges_is_one_setup(entry_tf):
    df = _unit({K: _brk_bar(1.6)})
    assert list(np.flatnonzero(bos_breaks(df, 5))) == [K]
    assert (df["high"] - df["low"]).iloc[K - 14:K].tolist() == [1.0] * 14
    setups, funnel, t = _run5(df, entry_tf)
    assert setups == [_want(1, K, 94.0, t)] and funnel == {NO_BOS: N - 1}
    (s,) = setups
    assert (s.dir, s.key, s.ext, s.anchor_t) == (1, T0 + K * H, df["low"].iloc[K], T0 + (K + 1) * H)
    assert t[s.reg_i] == T0 + (K + 1) * H and s.reg_i == s.act_i == s.win_i


@pytest.mark.parametrize("mirror", [False, True])
def test_c1_body_equal_to_1_5_x_the_mean_is_no_displacement(mirror):
    df = _unit({K: _brk_bar(1.5)})
    df = _mirror(df) if mirror else df
    assert bos_breaks(df, 5)[K] == (-1 if mirror else 1)
    setups, funnel, _ = _run5(df)
    assert setups == [] and funnel == {NO_BOS: N - 1, NO_DISPLACEMENT: 1}


def test_c1_short_mirror():
    df = _mirror(_unit({K: _brk_bar(1.6)}))
    assert list(np.flatnonzero(bos_breaks(df, 5))) == [K] and bos_breaks(df, 5)[K] == -1
    setups, funnel, t = _run5(df)
    assert setups == [_want(-1, K, 106.0, t)] and funnel == {NO_BOS: N - 1}
    (s,) = setups
    assert (s.ext, s.anchor_t, t[s.reg_i]) == (df["high"].iloc[K], T0 + (K + 1) * H, T0 + (K + 1) * H)


def test_c1_the_break_bar_range_is_not_in_its_baseline():
    """Bar K's own range 20 stays out: the 14 prior ranges of 1.0 give the threshold 1.5 (a window ending at K would
    give 1.5 x 33 / 14 > 1.6 and fail it)."""
    df = _unit({K: _brk_bar(1.6)})
    rng = df["high"] - df["low"]
    assert rng.iloc[K] == 20.0 and rng.iloc[K - 14:K].mean() == 1.0
    assert 1.5 * rng.iloc[K - 13:K + 1].mean() > 1.6
    setups, _, t = _run5(df)
    assert setups == [_want(1, K, 94.0, t)]


@pytest.mark.parametrize("j_bar, passes", [(SMALL_CROSS, False),                     # j: NO_DISPLACEMENT
                                           ((103.0, 105.5, 102.9, 105.2), True)])   # j: body 2.2 > 1.5, a setup
@pytest.mark.parametrize("mirror", [False, True])
def test_c1_a_swing_already_broken_by_a_close_is_no_bos(j_bar, passes, mirror):
    """Bar 45 (after the confirmation on 35) closes above sh 105, bar 46 back below; bar K closes above again with
    body 3 (it would pass: control) -> NO_BOS."""
    control = _unit({K: _brk_bar(3.0)})
    df = _unit({45: j_bar, K: _brk_bar(3.0)})
    control, df = (_mirror(control), _mirror(df)) if mirror else (control, df)
    d = -1 if mirror else 1
    want_control, _, t_control = _run5(control)
    assert want_control == [_want(d, K, _px(d, 94.0), t_control)]
    assert list(np.flatnonzero(bos_breaks(df, 5))) == [45]
    setups, funnel, t = _run5(df)
    if passes:
        assert setups == [_want(d, 45, _px(d, 102.9), t)] and funnel == {NO_BOS: N - 1}
    else:
        assert setups == [] and funnel == {NO_BOS: N - 1, NO_DISPLACEMENT: 1}


@pytest.mark.parametrize("mirror", [False, True])
def test_c1_no_cross_when_the_previous_close_is_already_beyond(mirror):
    """close[K-1] 105.2 > sh already and close[K] 106 > sh with body 3 -> NO_BOS on K. (A swing high confirmed on
    bar K-1 has h[K-1] < sh by leg_changes, so a close beyond it on K-1 is K-1's own cross: NO_DISPLACEMENT there.)"""
    df = _unit({K - 1: SMALL_CROSS, K: _brk_bar(3.0)})
    df = _mirror(df) if mirror else df
    assert list(np.flatnonzero(bos_breaks(df, 5))) == [K - 1]
    assert np.array_equal(bos_breaks(df, 5), _legacy_breaks(df, 5))
    assert _run5(df)[:2] == ([], {NO_BOS: N - 1, NO_DISPLACEMENT: 1})


@pytest.mark.parametrize("mirror", [False, True])
def test_c1_no_cross_on_the_bar_after_the_swing_is_confirmed(mirror):
    """The request's literal case: sh 105 (pivot K - 6) is confirmed on bar K - 1's update while close[K-2] and
    close[K-1] are already 105.2 > sh; K closes 106 > sh with a big body -> NO_BOS (no bar crosses: the legacy
    'previous close not beyond' rule). Only reachable with closes above their bar's high (here K - 2, K - 1: high
    100.5), since leg_changes confirms sh only after 5 lower highs."""
    over = (100.0, 100.5, 99.5, 105.2)                                    # close above its own high
    df = _unit({30: UNIT, K - 6: (100.0, 105.0, 99.5, 100.0), K - 2: over, K - 1: over, K: _brk_bar(3.0)})
    df = _mirror(df) if mirror else df
    assert not bos_breaks(df, 5).any() and not _legacy_breaks(df, 5).any()
    assert _run5(df)[:2] == ([], {NO_BOS: N})


@pytest.mark.parametrize("p", range(K - 5, K))
@pytest.mark.parametrize("mirror", [False, True])
def test_c1_an_unconfirmed_swing_high_is_no_bos(p, mirror):
    """The only swing high candidate is bar p (high 105) with K - p <= swing_len: not confirmed by K (its close 106
    takes the high), no earlier confirmed swing high -> NO_BOS on every bar."""
    df = _unit({30: UNIT, p: (100.0, 105.0, 99.5, 100.0), K: (100.0, 107.0, 99.5, 106.0)})
    df = _mirror(df) if mirror else df
    assert not bos_breaks(df, 5).any() and not _legacy_breaks(df, 5).any()
    assert _run5(df)[:2] == ([], {NO_BOS: N})


def test_c1_a_swing_high_confirmed_before_the_break_is_a_bos():
    """Control: the pivot on K - 6 is confirmed on K - 1 (5 lower highs after it), so K breaks it."""
    df = _unit({30: UNIT, K - 6: (100.0, 105.0, 99.5, 100.0), K: (100.0, 107.0, 99.5, 106.0)})
    assert list(np.flatnonzero(bos_breaks(df, 5))) == [K]
    setups, funnel, t = _run5(df)
    assert setups == [_want(1, K, 99.5, t)] and funnel == {NO_BOS: N - 1}


@pytest.mark.parametrize("k", [10, 11, 12, 13])
@pytest.mark.parametrize("bar", [DISP, (56.0, 107.0, 55.0, 106.0)])            # body 6 / body 50
def test_c1_warm_up_fails_closed(k, bar):
    """A break on bar k with only k (< 14) trigger bars before it: NO_DISPLACEMENT whatever its body."""
    df = _frame({1: (100.0, 101.0, 95.0, 100.0), 3: (100.0, 105.0, 99.0, 100.0), k: bar})
    assert list(np.flatnonzero(bos_breaks(df, 5))) == [k]
    setups, funnel, _ = _run5(df)
    assert setups == [] and funnel == {NO_BOS: N - 1, NO_DISPLACEMENT: 1}


C1_FRAMES = {"long": lambda: _unit({K: _brk_bar(1.6)}), "equal": lambda: _unit({K: _brk_bar(1.5)}),
             "short": lambda: _mirror(_unit({K: _brk_bar(1.6)})),
             "broken": lambda: _unit({45: SMALL_CROSS, K: _brk_bar(3.0)}),
             "choch_bos": _choch_bos, "warm_up": lambda: _early(10),
             "rearm": lambda: _rearm(b67=(100.0, 108.0, 99.5, 107.0), b70=(103.0, 112.0, 102.5, 111.0))}


@pytest.mark.parametrize("frame", sorted(C1_FRAMES))
@pytest.mark.parametrize("entry_tf", ["3m", "5m", "15m"])
@pytest.mark.parametrize("a, b", [(0, N + 1), (40, 55), (44, 58)])
def test_c1_funnel_partitions_the_trigger_bars_closing_in_the_entry_data(frame, entry_tf, a, b):
    """Entry bars from T0 + a h + one entry TF to T0 + b h: NO_BOS + NO_DISPLACEMENT + setups = the trigger bars
    whose close lies in [t[0], t[-1] + entry TF)."""
    df, ms = C1_FRAMES[frame](), TF_MS[entry_tf]
    t = np.arange(T0 + a * H + ms, T0 + b * H, ms, dtype=np.int64)
    setups, funnel = build_setups(_trig(), entry_tf, t, {"1h": df})
    close = df.index.to_numpy(dtype=np.int64) + H
    inside = int(((close >= t[0]) & (close < t[-1] + ms)).sum())
    assert inside > 0 and set(funnel) <= {NO_BOS, NO_DISPLACEMENT}
    assert funnel[NO_BOS] + funnel[NO_DISPLACEMENT] + len(setups) == inside


def _c1_data(symbol, entry_tf):
    """The fixture's 1h frame and the entry bar opens: 5m / 15m from the fixture, 3m every 3 min over the 5m span."""
    h1 = _fixture(["1h"], symbol)["1h"]
    if entry_tf == "3m":
        t5 = _fixture(["5m"], symbol)["5m"].index.to_numpy(dtype=np.int64)
        return {"1h": h1}, np.arange(t5[0], t5[-1] + M5, M3, dtype=np.int64)
    return {"1h": h1}, _fixture([entry_tf], symbol)[entry_tf].index.to_numpy(dtype=np.int64)


@pytest.mark.parametrize("symbol", SYMBOLS)
@pytest.mark.parametrize("entry_tf", ["3m", "5m", "15m"])
def test_c1_fixture_funnel_partition_and_oracle(symbol, entry_tf):
    data, t = _c1_data(symbol, entry_tf)
    setups, funnel = build_setups(_trig(), entry_tf, t, data)
    close = data["1h"].index.to_numpy(dtype=np.int64) + H
    inside = int(((close >= t[0]) & (close < t[-1] + TF_MS[entry_tf])).sum())
    assert setups and funnel[NO_BOS] and funnel[NO_DISPLACEMENT] and {s.dir for s in setups} == {1, -1}
    assert funnel[NO_BOS] + funnel[NO_DISPLACEMENT] + len(setups) == inside
    keys, want = _oracle(data["1h"], t, TF_MS[entry_tf])
    assert [(s.dir, s.key) for s in setups] == keys and dict(funnel) == want


@pytest.mark.parametrize("entry_tf", ["3m", "5m", "15m"])
def test_c1_setups_registered_before_a_cut_do_not_depend_on_later_bars(entry_tf):
    """>= 20 cuts per fixture (registration bars, the bar before each, a grid): the truncated run's setups are the full
    run's registered by the cut, each only once its candle closed (t[k] + 1h <= cut), and the funnel equals the full
    data's for the same entry bars."""
    trig, ms, on_cut, before_reg = _trig(), TF_MS[entry_tf], 0, 0
    for symbol in SYMBOLS:
        data, t = _c1_data(symbol, entry_tf)
        full, _ = build_setups(trig, entry_tf, t, data)
        regs = sorted({s.reg_i for s in full})
        cuts = _cut_bars(regs, len(t))
        assert len(cuts) >= 20, symbol
        for k in cuts:
            cut = int(t[k]) + ms
            part, part_funnel = build_setups(trig, entry_tf, t[:k + 1], _truncate(data, cut))
            ref, ref_funnel = build_setups(trig, entry_tf, t[:k + 1], data)
            assert part == ref == [s for s in full if s.reg_i <= k], (symbol, k)
            assert all(s.key + H == s.anchor_t <= cut for s in part), (symbol, k)
            assert part_funnel == ref_funnel, (symbol, k)
            on_cut += sum(s.reg_i == k for s in part)
            before_reg += sum(s.reg_i == k + 1 for s in full)       # its candle closes at the cut: not yet a setup
    assert on_cut > 0 and before_reg > 0


@pytest.mark.parametrize("name", sorted(C1_BASES))
def test_c1_construction_hash_and_diff(name):
    r, base = _c1(name), load_recipe(ROOT / "recipes" / f"{C1_BASES[name]}.yaml")
    assert r.trigger == _trig()
    assert (r.structure.kind, r.structure.window_h, r.entry.zone, r.entry.price, r.sl.anchor) == \
        ("choch", 4, "pre_choch_fvg", "touch", "ext")
    assert recipe_hash(r) == C1_HASHES[name] != recipe_hash(base)
    body_max, disp_bars, wick_min = C1_OLD[name]
    assert diff_recipes(base, r) == [("name", base.name, name), ("trigger.body_max", body_max, None),
                                     ("trigger.disp_bars", disp_bars, None), ("trigger.kind", "pin_sweep", KIND),
                                     ("trigger.sweep_tf", "15m", None), ("trigger.wick_min", wick_min, None),
                                     ("trigger.wick_mult", 1.5, None)]


@pytest.mark.parametrize("name", sorted(C1_BASES))
def test_c1_request_recipes_validate_and_equal_their_construction(name, capsys):
    path = GEN / f"{name}.yaml"
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    r = load_recipe(path)
    assert r == _c1(name) and diff_recipes(r, _c1(name)) == []
    assert r.meta == {"hypothesis": "H-e2-i5-5m-1", "base": C1_BASES[name].split("/")[-1], "agent": "c1-patterns"}
    assert main(["validate", str(path)]) == 0
    assert capsys.readouterr().out.strip() == f"ok {path.as_posix()} {name} {C1_HASHES[name]}"


@pytest.mark.parametrize("name", sorted(C1_BASES))
@pytest.mark.parametrize("key", sorted(OPTIONAL))
def test_c1_optional_trigger_keys_must_be_null(name, key):
    raw = _c1_raw(name)
    raw["trigger"][key] = OPTIONAL[key]
    with pytest.raises(ValueError, match=rf"trigger\.{key}: not used by trigger kind '{KIND}'; must be null"):
        parse_recipe(raw)


def test_c1_no_extra_interval():
    for name, base in C1_BASES.items():
        b = load_recipe(ROOT / "recipes" / f"{base}.yaml")
        for tf in ("3m", "5m", "15m"):
            assert required_intervals(_c1(name), tf) == required_intervals(b, tf) == \
                list(dict.fromkeys([tf, "1h", "15m"]))


def _brk_d(i, d, choch=True):
    return Brk(i, int(_entry()[i]), d, choch, None)


def _c1_engine(monkeypatch, name, d, ch):
    return _engine(monkeypatch, _c1(name), ch, _long() if d == 1 else _mirror(_long()))


@pytest.mark.parametrize("name", sorted(C1_BASES))
@pytest.mark.parametrize("d", [1, -1])
@pytest.mark.parametrize("breaks, want", [([(WIN[1], 1, True)], {"CHOCH_TIMEOUT": 1}),     # opens inside the candle
                                          ([(REG, 1, True)], {"NO_FVG": 1}),                  # opens at its close
                                          ([(REG + 4, 1, True)], {"NO_FVG": 1}),
                                          ([(REG + 4, -1, True)], {"CHOCH_TIMEOUT": 1}),      # opposite direction
                                          ([(REG + 4, 1, False)], {"CHOCH_TIMEOUT": 1}),      # a BOS, not a CHoCH
                                          ([(WIN[1], 1, True), (REG + 4, 1, True)], {"NO_FVG": 1})])
def test_c1_engine_choch_in_dir_from_the_candle_close(monkeypatch, name, d, breaks, want):
    """Structure choch: only an entry-TF CHoCH in the setup's direction whose break bar opens at / after anchor_t
    (find_choch) reaches the zone stage (no FVG here: NO_FVG); anything else times out after window_h 4."""
    ch = _chart(d, breaks=[_brk_d(i, bd * d, choch) for i, bd, choch in breaks])
    res = _c1_engine(monkeypatch, name, d, ch)
    assert _nz(res.funnel) == {NO_BOS: N - 1, "SEEN": 1, **want}


@pytest.mark.parametrize("name", sorted(C1_BASES))
@pytest.mark.parametrize("d", [1, -1])
@pytest.mark.parametrize("low, want", [(99.4, {"TAKEN": 1}), (99.5, {"NO_FVG": 1})])
def test_c1_engine_beyond_the_candle_extreme_before_the_choch_is_taken(monkeypatch, name, d, low, want):
    """An entry low below ext = the candle's low 99.5 (short: a high above its high) before the CHoCH: TAKEN."""
    ch = _chart(d, breaks=[_brk_d(REG + 4, d)], bars={REG + 2: (103.0, 104.0, low, 103.5)})
    res = _c1_engine(monkeypatch, name, d, ch)
    assert _nz(res.funnel) == {NO_BOS: N - 1, "SEEN": 1, **want}


@pytest.mark.parametrize("name", sorted(C1_BASES))
@pytest.mark.parametrize("d", [1, -1])
def test_c1_engine_arms_at_the_pre_choch_fvg(monkeypatch, name, d):
    """The FVG 103/102 (long frame) detected after the candle's close and before the CHoCH: limit at its touch edge,
    stop ext 99.5 - 0.20 %, TP1 the 15m LIQ 115 (> 1.8 R; risk 3.7 > 0.5 %); its middle candle body 2 / range 3
    passes fvg_body_min 0.6 (-2)."""
    m = REG + 1
    top, bot = (103.0, 102.0) if d == 1 else (98.0, 97.0)
    ch = _chart(d, breaks=[_brk_d(REG + 4, d)], fvgs=[(m + 1, d, top, bot, 10 ** 6, m)],
                bars={m: (102.0, 104.5, 101.5, 104.0)})
    if d == 1:
        ch.piv_hi = [(100, 115.0, 10 ** 6)]
    else:
        ch.piv_lo = [(100, 85.0, 10 ** 6)]
    res = _c1_engine(monkeypatch, name, d, ch)
    (e,) = _armed(res)
    assert (e["t"], e["dir"], e["limit"], e["tp1"], e["tp2"], e["src"]) == \
        (int(ch.t[REG + 4]), d, _px(d, 103.0), _px(d, 115.0), None, "pre_choch_fvg")
    assert e["sl"] == pytest.approx(_px(d, 99.5) * (1 - d * 0.20 / 100))
    assert _nz(res.funnel) == {NO_BOS: N - 1, "SEEN": 1, "ARMED": 1}


def _c1_engine_recipe(name, open_gates):
    """The c1 request recipe; ``open_gates`` drops its filters and fvg_body_min, widens the CHoCH window to 12 h and
    lowers tp.min_rr to 1.0 (tp1_at_r off), so the 5m fixtures arm and close trades (the request recipes arm 1)."""
    raw = _c1_raw(name)
    if open_gates:
        raw["filters"] = {}
        raw["entry"].pop("fvg_body_min", None)
        raw["structure"]["window_h"] = 12
        raw["tp"]["min_rr"] = 1.0
        raw["lifecycle"]["tp1_at_r"] = None
    return parse_recipe(raw)


@pytest.mark.parametrize("name, open_gates", [("e2-i5-c1-patterns-1", False), ("e2-i5-c1-patterns-2", False),
                                              ("e2-i5-c1-patterns-1", True), ("e2-i5-c1-patterns-2", True)])
def test_c1_engine_truncation_at_5m(name, open_gates):
    """Both fixtures at 5m, cuts on the ARMED bars, the registration bars (and the bar before each) and a grid: trades
    closed before each cut, the limits armed by it, SEEN and the NO_BOS / NO_DISPLACEMENT counts of the trigger bars
    known by it are those of the full run."""
    rec, cfg = _c1_engine_recipe(name, open_gates), RunConfig(entry_tf="5m")
    n_seen = n_cuts = n_armed = n_closed = 0
    for symbol in SYMBOLS:
        data = _fixture(required_intervals(rec, cfg.entry_tf), symbol)
        t = data["5m"].index.to_numpy(dtype=np.int64)
        res = run_symbol(rec, cfg, data, symbol)
        full, armed = [_key(x) for x in res.trades], _armed(res)
        setups, _ = build_setups(rec.trigger, "5m", t, data)
        n_seen += res.funnel.get("SEEN", 0)
        assert res.funnel.get("SEEN", 0) == len(setups)
        marked = sorted({_i(t, e["t"]) for e in armed})[:5] + sorted({s.reg_i for s in setups})[:5]
        grid = np.linspace(len(t) // 4, len(t) - 2, 10).astype(int)
        for k in sorted({*marked, *(i - 1 for i in marked), *grid}):
            cut = int(t[k]) + M5
            part = run_symbol(rec, cfg, _truncate(data, cut), symbol)
            assert [x for x in map(_key, part.trades) if x[1] < t[k]] == [x for x in full if x[1] < t[k]], (symbol, k)
            assert _armed(part) == [e for e in armed if e["t"] <= t[k]], (symbol, k)
            _, ref = build_setups(rec.trigger, "5m", t[:k + 1], data)
            assert {key: part.funnel.get(key, 0) for key in (NO_BOS, NO_DISPLACEMENT)} == \
                {key: ref.get(key, 0) for key in (NO_BOS, NO_DISPLACEMENT)}, (symbol, k)
            assert part.funnel.get("SEEN", 0) == sum(s.reg_i <= k for s in setups), (symbol, k)
            n_cuts, n_armed = n_cuts + 1, n_armed + len(_armed(part))
            n_closed += sum(x[1] < t[k] for x in full)
    assert n_seen > 0 and n_cuts >= 20 and n_armed > 0
    if open_gates:
        assert n_closed > 0

