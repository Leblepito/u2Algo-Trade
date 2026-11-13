"""Part ``entry.zone: box_edge`` (H-e3-i1-seed-1, S3 volatility compression -> expansion breakout; the limit rests at
the broken box edge, efloud_trade_agents_team.md:378 E2 'Limit orders at zone (key level +- noise buffer) - NO market
chase').

Schema: a new entry.zone value 'box_edge', appended last to ZONES (an enum value: every existing hash is unchanged).
'box_edge' needs trigger.kind 'squeeze_breakout' and structure.kind 'none'; squeeze_breakout with structure 'none'
needs 'box_edge' (break_window_ob_bb is rejected: no break window is carried). squeeze_breakout with structure 'choch'
keeps choch_ob / pre_choch_fvg.

Rule: ``find_zone`` = Zone(top = s.box_hi, bot = s.box_lo, px = price_in(entry.price, dir, top, bot)): touch = the
broken edge (box_hi long, box_lo short), ce = the box mid; None with miss key NO_BOX only for a setup carrying no box
(nan), which a squeeze_breakout setup never is. The engine is unchanged: the setup arms on its registration entry bar
i with close[i] (DUP_OR_CAP -> ATR_NA -> zone -> SL_INVALID -> RISK_LT_MIN -> NO_PULLBACK -> RR_LT_MIN / NO_TARGET ->
... -> ARMED) and the resting limit follows fill / EXPIRED / MISSED / BIAS_FLIP.

The synthetic 1h frame (as tests/test_part_squeeze_breakout.py): 600 wide bars (true range 10) with a 1h swing low 94
(row 290) and swing high 107 (row 300), both unswept (the HTF_LIQ pool's ssl / bsl), 5 settling bars and the 20 box
bars spanning [100, 101], then the break bar K (no tail). The 15m entry bars start at 1h row 600 (four copies of each
hour), so the entry chart has no level beyond the box region: the only target meeting min_rr is the HTF_LIQ swing."""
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
from u2algo.parts import entry as entry_part
from u2algo.parts import sl as sl_part
from u2algo.parts.entry import MISS, Zone, find_zone, miss_key
from u2algo.parts.trigger import Setup, build_setups
from u2algo.recipe import (TRIGGER_KINDS, ZONES, Entry, StopLoss, diff_recipes, load_recipe, parse_recipe,
                           recipe_hash)
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
GEN = ROOT / "recipes" / "gen"
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
ZONE = "box_edge"
NO_BOX = "NO_BOX"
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
SQUEEZE = {"kind": "squeeze_breakout", "tf": "1h", "swing_len": 5, "wait_bars": None, "body_max": None,
           "wick_mult": None, "wick_min": None, "sweep_tf": None, "disp_bars": None, "box_bars": 20,
           "squeeze_ratio": 0.8, "vol_mult": 2.0}
T0 = 1756684800000                                      # 2025-09-01 00:00 UTC
H, M15 = TF_MS["1h"], TF_MS["15m"]
WIDE = (100.5, 105.5, 95.5, 100.5)                      # (open, high, low, close): true range 10
TROUGH = (100.5, 105.5, 94.0, 100.5)                    # row 290: the 1h swing low 94 (HTF_LIQ ssl)
PEAK = (100.5, 107.0, 95.5, 100.5)                      # row 300: the 1h swing high 107 (HTF_LIQ bsl)
SETTLE = (100.5, 100.9, 100.1, 100.5)
BOXBAR = (100.5, 101.0, 100.0, 100.5)                   # the box [100, 101]
LONG = (100.5, 101.7, 100.4, 101.5)                     # break bar: closes 101.5 > box_hi 101, ext (low) 100.4
SHORT = (100.5, 100.6, 99.3, 99.5)                      # break bar: closes 99.5 < box_lo 100, ext (high) 100.6
N_WIDE, N_SETTLE, N = 600, 5, 20
K = N_WIDE + N_SETTLE + N                               # 625: the break bar
START = N_WIDE                                          # first 1h row copied into the 15m entry bars
REG_T = T0 + (K + 1) * H                                # the registration entry bar opens at the break bar's close
ARM_LONG = (101.5, 101.6, 101.3, 101.4)                 # registration bar closing 101.4 above box_hi: arms
REST_LONG = (101.4, 101.5, 101.2, 101.3)                # a later bar above the long limit 101 and below TP1 107
ARM_SHORT = (99.5, 99.7, 99.4, 99.6)                    # registration bar closing 99.6 below box_lo: arms
REST_SHORT = (99.6, 99.8, 99.5, 99.7)
LONG_STOP = 100.0 * (1 - 0.10 / 100)                    # sl level = box_lo, buffer_pct 0.10
SHORT_STOP = 101.0 * (1 + 0.10 / 100)                   # sl level = box_hi


# ---- synthetic data ------------------------------------------------------------------------------------------------

def _hour_rows(brk=LONG, swings=True):
    rows = [WIDE] * N_WIDE + [SETTLE] * N_SETTLE + [BOXBAR] * N + [brk]
    if swings:
        rows[290], rows[300] = TROUGH, PEAK
    return rows


def _df(rows, t0, ms, vol):
    t = t0 + ms * np.arange(len(rows), dtype=np.int64)
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=pd.Index(t, name="t"))
    return df.assign(volume=vol)


def _data(reg, post=(), brk=LONG, swings=True):
    """1h rows 0 .. K (volume 1, 3 on the break bar K) and 15m entry bars: four copies of each 1h row from START to K,
    then the registration bar ``reg`` (opening at REG_T) and the ``post`` bars after it."""
    rows = _hour_rows(brk, swings)
    vol = np.ones(len(rows))
    vol[K] = 3.0
    h1 = _df(rows, T0, H, vol)
    m15_rows = [r for r in rows[START:] for _ in range(4)] + [reg, *post]
    m15 = _df(m15_rows, T0 + START * H, M15, 0.25)
    assert m15.index[4 * (K + 1 - START)] == REG_T
    return {"15m": m15, "1h": h1}


def _raw_recipe(price="touch", tf="1h", anchor="level"):
    """sweep_1h with the squeeze trigger, structure none, entry box_edge, sl ``anchor`` (buffer_pct 0.10 kept), no
    filters; tp (first_meeting_rr, full pool, min_rr 1.5) and lifecycle (expiry_h 24) unchanged (the request
    recipes' construction)."""
    raw = copy.deepcopy(yaml.safe_load((ROOT / "recipes" / "sweep_1h.yaml").read_text(encoding="utf-8")))
    raw["trigger"] = {**SQUEEZE, "tf": tf}
    raw["structure"] = {"kind": "none", "window_h": None}
    raw["entry"] = {"zone": ZONE, "price": price}
    raw["sl"]["anchor"] = anchor
    raw["filters"] = {}
    return raw


def _recipe(**kw):
    return parse_recipe(_raw_recipe(**kw))


def _run(data, fill_rule="through", **kw):
    return run_symbol(_recipe(**kw), RunConfig(entry_tf="15m", fill_rule=fill_rule), data, "TESTUSDT")


def _nz(funnel):
    """The funnel from SEEN on: without zeros and without the trigger's per-bar keys."""
    return {k: v for k, v in funnel.items() if v and k not in ("NO_SQUEEZE", "NO_BREAK", "VOL_LT_MULT")}


def _events(res, kind):
    return [e for e in res.events if e["kind"] == kind]


def _setup(d=1, hi=101.0, lo=100.0, ext=None):
    ext = (100.4 if d == 1 else 100.6) if ext is None else ext
    return Setup(d, T0, ext, T0 + H, 0, 0, 0, level=lo if d == 1 else hi, box_hi=hi, box_lo=lo)


# ---- the part ------------------------------------------------------------------------------------------------------

def test_zone_is_appended_last_and_its_miss_key():
    assert ZONES[:4] == ("break_window_ob_bb", "choch_ob", "pre_choch_fvg", ZONE)   # full tuple: test_part_level_reclaim
    assert {z: MISS[z] for z in ZONES[:4]} == {"break_window_ob_bb": "NO_ZONE", "choch_ob": "NO_OB",
                                                "pre_choch_fvg": "NO_FVG", ZONE: NO_BOX}


@pytest.mark.parametrize("d, price, px", [(1, "touch", 101.0), (-1, "touch", 100.0), (1, "ce", 100.5),
                                          (-1, "ce", 100.5)])
def test_zone_is_the_setup_box(d, price, px):
    """The box (101, 100): touch = the broken edge, ce = the box mid; neither the chart nor the CHoCH is read."""
    z = find_zone(Entry(ZONE, price), None, 0, _setup(d), None)
    assert z == Zone(101.0, 100.0, px) and isinstance(z, Zone)


def test_zone_follows_any_box():
    assert find_zone(Entry(ZONE, "touch"), None, 7, _setup(1, 2.5, 2.0), None) == Zone(2.5, 2.0, 2.5)
    assert find_zone(Entry(ZONE, "ce"), None, 7, _setup(-1, 2.5, 2.0), None) == Zone(2.5, 2.0, 2.25)


@pytest.mark.parametrize("hi, lo", [(math.nan, math.nan), (101.0, math.nan), (math.nan, 100.0)])
@pytest.mark.parametrize("d", [1, -1])
def test_a_setup_without_a_box_has_no_zone(hi, lo, d):
    """Every kind but squeeze_breakout leaves the box nan (Setup defaults): NO_BOX."""
    s = _setup(d, hi, lo)
    for price in ("touch", "ce"):
        assert find_zone(Entry(ZONE, price), None, 0, s, None) is None
        assert miss_key(Entry(ZONE, price), None, 0, s, None) == NO_BOX


@pytest.mark.parametrize("d, ext, anchor", [(1, 99.5, 99.5), (1, 100.6, 100.0), (1, 100.0, 100.0),
                                            (-1, 101.5, 101.5), (-1, 100.4, 101.0)])
def test_sl_min_ext_zone_is_the_farther_of_ext_and_the_far_box_edge(d, ext, anchor):
    s = _setup(d, ext=ext)
    z = find_zone(Entry(ZONE, "touch"), None, 0, s, None)
    want = anchor * (1 - 0.001) if d == 1 else anchor * (1 + 0.001)
    assert sl_part.stop(StopLoss("min_ext_zone", 0.10, None), s, z, math.nan) == pytest.approx(want)


@pytest.mark.parametrize("d, level", [(1, 100.0), (-1, 101.0)])
def test_sl_level_and_ext_read_the_setup(d, level):
    s = _setup(d, ext=99.5 if d == 1 else 101.5)
    z = find_zone(Entry(ZONE, "ce"), None, 0, s, None)
    f = (1 - 0.001) if d == 1 else (1 + 0.001)
    assert sl_part.stop(StopLoss("level", 0.10, None), s, z, math.nan) == pytest.approx(level * f)
    assert sl_part.stop(StopLoss("ext", 0.10, None), s, z, math.nan) == pytest.approx(s.ext * f)
    assert sl_part.stop(StopLoss("level", None, 0.5), s, z, 2.0) == pytest.approx(level - d * 1.0)


# ---- the engine hook (_Run.arm on a stub run with the real find_zone) ----------------------------------------------

class _Targets:
    """TP stub: a 3R / 5R target pair; counts its calls."""

    def __init__(self):
        self.calls = 0

    def pick(self, i, d, px, risk, cl, rng=None):
        self.calls += 1
        return px + d * 3 * risk, px + d * 5 * risk, ""


def _stub_arm(s, close, **kw):
    run = core._Run.__new__(core._Run)
    run.r, run.rule, run.entry_ms, run.kronos = _recipe(**kw), "through", M15, None
    run.ch = SimpleNamespace(c=np.array([close]), atr14=np.array([1.0]), t=np.array([T0], dtype=np.int64))
    run.funnel, run.cands, run.pending, run.targets, run.events = Counter(), [], [], _Targets(), []
    run.arm(0, s, None)
    return run


@pytest.mark.parametrize("d, close, limit, stop", [(1, 101.4, 101.0, LONG_STOP), (-1, 99.6, 100.0, SHORT_STOP)])
def test_arm_places_the_limit_at_the_broken_edge(d, close, limit, stop):
    run = _stub_arm(_setup(d), close)
    assert dict(run.funnel) == {"ARMED": 1}
    (e,) = run.events
    assert (e["dir"], e["limit"], e["src"]) == (d, limit, ZONE) and e["sl"] == pytest.approx(stop)
    assert e["tp1"] == pytest.approx(limit + d * 3 * abs(limit - stop))


@pytest.mark.parametrize("d, close", [(1, 100.9), (1, 101.0), (-1, 100.1), (-1, 100.0)])
def test_arm_needs_the_close_beyond_the_limit(d, close):
    run = _stub_arm(_setup(d), close)
    assert dict(run.funnel) == {"NO_PULLBACK": 1} and run.events == [] and run.targets.calls == 0


def test_arm_counts_no_box_for_a_setup_without_a_box():
    run = _stub_arm(_setup(1, math.nan, math.nan), 101.4)
    assert dict(run.funnel) == {NO_BOX: 1} and run.events == [] and run.cands == [] and run.targets.calls == 0


def test_arm_with_ce_uses_the_box_mid():
    run = _stub_arm(_setup(1), 100.7, price="ce")
    assert dict(run.funnel) == {"ARMED": 1} and run.events[0]["limit"] == 100.5
    assert dict(_stub_arm(_setup(1), 100.5, price="ce").funnel) == {"NO_PULLBACK": 1}


def test_arm_sl_invalid_when_the_stop_is_not_beyond_the_limit():
    s = Setup(1, T0, 100.4, T0 + H, 0, 0, 0, level=101.5, box_hi=101.0, box_lo=100.0)     # a level above the limit
    assert dict(_stub_arm(s, 101.4).funnel) == {"SL_INVALID": 1}


# ---- run_symbol on the synthetic frame -----------------------------------------------------------------------------

def test_the_synthetic_setups():
    for brk, d, ext, level in ((LONG, 1, 100.4, 100.0), (SHORT, -1, 100.6, 101.0)):
        data = _data(ARM_LONG, brk=brk)
        t = data["15m"].index.to_numpy(dtype=np.int64)
        (s,), _ = build_setups(_recipe().trigger, "15m", t, data)
        assert (s.dir, s.key, s.ext, s.level, s.box_hi, s.box_lo) == (d, T0 + K * H, ext, level, 101.0, 100.0)
        assert t[s.reg_i] == REG_T


def test_long_arms_on_the_registration_bar_with_limit_box_hi_and_stop_below_box_lo():
    res = _run(_data(ARM_LONG))
    assert _nz(res.funnel) == {"SEEN": 1, "ARMED": 1}
    (e,) = res.events
    assert e == {"kind": "ARMED", "t": REG_T, "dir": 1, "limit": 101.0, "sl": e["sl"], "tp1": 107.0, "tp2": None,
                 "src": ZONE}
    assert e["sl"] == pytest.approx(99.9) and e["sl"] == LONG_STOP
    assert e["tp1"] >= 101.0 + 1.5 * (101.0 - e["sl"])                # the pool level >= 101 + 1.5 x 1.1


def test_short_arms_with_limit_box_lo_and_stop_above_box_hi():
    res = _run(_data(ARM_SHORT, brk=SHORT))
    assert _nz(res.funnel) == {"SEEN": 1, "ARMED": 1}
    (e,) = res.events
    assert (e["t"], e["dir"], e["limit"], e["tp1"], e["tp2"], e["src"]) == (REG_T, -1, 100.0, 94.0, None, ZONE)
    assert e["sl"] == SHORT_STOP and e["sl"] == pytest.approx(101.101)


@pytest.mark.parametrize("reg, brk", [((101.5, 101.6, 100.8, 100.9), LONG), ((101.5, 101.6, 100.8, 101.0), LONG),
                                      ((99.5, 100.2, 99.4, 100.1), SHORT), ((99.5, 100.2, 99.4, 100.0), SHORT)])
def test_a_registration_close_not_beyond_the_edge_is_no_pullback_and_the_setup_is_gone(reg, brk):
    rest = REST_LONG if brk == LONG else REST_SHORT
    res = _run(_data(reg, [rest] * 8, brk=brk))
    assert _nz(res.funnel) == {"SEEN": 1, "NO_PULLBACK": 1} and res.events == []


def test_without_a_target_meeting_min_rr_the_long_does_not_arm():
    res = _run(_data(ARM_LONG, swings=False))
    assert _nz(res.funnel) == {"SEEN": 1, "RR_LT_MIN": 1} and res.events == []


def test_ce_rests_at_the_box_mid():
    res = _run(_data(ARM_LONG), price="ce")
    (e,) = res.events
    assert (e["limit"], e["sl"], e["tp1"]) == (100.5, LONG_STOP, 107.0)


@pytest.mark.parametrize("anchor, low, stop", [("min_ext_zone", 100.4, 100.0 * 0.999),
                                               ("min_ext_zone", 99.5, 99.5 * 0.999), ("ext", 100.4, 100.4 * 0.999),
                                               ("level", 99.5, 100.0 * 0.999)])
def test_sl_anchors_in_the_engine(anchor, low, stop):
    res = _run(_data(ARM_LONG, brk=(100.5, 101.7, low, 101.5)), anchor=anchor)
    (e,) = res.events
    assert (e["kind"], e["limit"]) == ("ARMED", 101.0) and e["sl"] == pytest.approx(stop)


def test_the_limit_rests_from_the_next_bar_and_fills_on_a_trade_through():
    reg = (101.5, 101.6, 100.8, 101.4)                  # trades below 101 on the registration bar itself: no fill
    post = [REST_LONG, (101.3, 101.4, 100.9, 101.1), REST_LONG]
    res = _run(_data(reg, post))
    assert [e["kind"] for e in res.events] == ["ARMED", "FILLED"]
    filled = res.events[1]
    assert (filled["t"], filled["entry"], filled["tp1"], filled["src"]) == (REG_T + 2 * M15, 101.0, 107.0, ZONE)
    assert filled["sl"] == LONG_STOP
    assert _nz(res.funnel) == {"SEEN": 1, "ARMED": 1, "FILLED": 1}


def test_a_touch_of_the_edge_fills_only_with_fill_rule_touch():
    post = [(101.3, 101.4, 101.0, 101.2), REST_LONG]
    assert [e["kind"] for e in _run(_data(ARM_LONG, post)).events] == ["ARMED"]
    touch = _run(_data(ARM_LONG, post), fill_rule="touch")
    assert [(e["kind"], e["t"]) for e in touch.events] == [("ARMED", REG_T), ("FILLED", REG_T + M15)]


def test_short_fills_when_a_later_bar_trades_up_through_box_lo():
    post = [REST_SHORT, (99.7, 100.1, 99.6, 99.9)]
    res = _run(_data(ARM_SHORT, post, brk=SHORT))
    assert [(e["kind"], e["t"]) for e in res.events] == [("ARMED", REG_T), ("FILLED", REG_T + 2 * M15)]
    assert res.events[1]["entry"] == 100.0 and res.events[1]["sl"] == SHORT_STOP


def test_missed_when_tp1_is_reached_first():
    post = [REST_LONG, (101.4, 107.5, 101.2, 107.2), (107.2, 107.3, 100.5, 100.6)]
    res = _run(_data(ARM_LONG, post))
    assert _nz(res.funnel) == {"SEEN": 1, "ARMED": 1, "MISSED": 1}
    assert [e["kind"] for e in res.events] == ["ARMED", "CANCELLED"]   # gone: the later trade through 101 fills nothing
    assert res.events[1]["reason"] == "MISSED"                         # plan D: the resting limit is pulled


def test_a_bar_reaching_tp1_and_the_limit_fills():
    """Fill is checked before MISSED (core: fill -> expiry -> MISSED -> BIAS_FLIP)."""
    res = _run(_data(ARM_LONG, [(101.4, 107.5, 100.9, 107.2)]))
    assert res.funnel["FILLED"] == 1 and "MISSED" not in _nz(res.funnel)


def test_short_missed_when_tp1_is_reached_first():
    res = _run(_data(ARM_SHORT, [(99.6, 99.7, 93.5, 93.8)], brk=SHORT))
    assert _nz(res.funnel) == {"SEEN": 1, "ARMED": 1, "MISSED": 1}


@pytest.mark.parametrize("n_post, expired", [(96, False), (97, True)])
def test_expired_after_expiry_h(n_post, expired):
    """expiry_h 24 = 96 bars of 15m: the limit is gone on the 97th bar after the arming bar."""
    res = _run(_data(ARM_LONG, [REST_LONG] * n_post))
    assert _nz(res.funnel) == {"SEEN": 1, "ARMED": 1, **({"EXPIRED": 1} if expired else {})}
    late = _run(_data(ARM_LONG, [REST_LONG] * n_post + [(101.3, 101.4, 100.9, 101.1)]))     # then a trade through 101
    assert ("FILLED" in late.funnel) is not expired                    # fill is checked before expiry on bar 97


def test_no_entry_data():
    data = {iv: df.iloc[:0] for iv, df in _data(ARM_LONG).items()}
    res = _run(data)
    assert res.trades == [] and res.funnel == {} and res.events == []


def test_no_extra_interval():
    for tf in ("1h", "15m"):
        for entry_tf in ("15m", "5m", "3m"):
            assert required_intervals(_recipe(tf=tf), entry_tf) == list(dict.fromkeys([entry_tf, tf]))


# ---- look-ahead (both fixtures) ------------------------------------------------------------------------------------

CUTS = 20                                               # per (trigger TF, fixture)


def _fixture(intervals, symbol):
    """The legacy fixtures carry open/high/low/close only: a row-local volume (1e6 x range / close) as in
    tests/test_part_squeeze_breakout.py, so a truncated frame keeps every remaining row's volume."""
    out = {}
    for iv in intervals:
        df = pd.read_parquet(DATA / f"{symbol}_{iv}.parquet")
        out[iv] = df.assign(volume=1e6 * (df["high"] - df["low"]) / df["close"])
    return out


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


def _spy_run(monkeypatch, rec, cfg, data, symbol):
    """``run_symbol`` and, per ``_Run.arm`` call: (arming bar, dir, setup key, setup box, find_zone output, funnel
    key)."""
    log, seen = [], {}
    with monkeypatch.context() as mp:
        arm, find = core._Run.arm, entry_part.find_zone

        def arm_spy(self, i, s, brk):
            before = dict(self.funnel)
            seen.clear()
            arm(self, i, s, brk)
            [key] = [k for k, v in self.funnel.items() if v != before.get(k, 0)]
            log.append((i, s.dir, s.key, (s.box_hi, s.box_lo), seen.get("zone"), key))

        def find_spy(cfg_, ch, i, s, brk):
            seen["zone"] = z = find(cfg_, ch, i, s, brk)
            return z

        mp.setattr(core._Run, "arm", arm_spy)
        mp.setattr(entry_part, "find_zone", find_spy)
        res = run_symbol(rec, cfg, data, symbol)
    return res, log


def _key(t):
    return (t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r, t.why,
            t.legs, t.src)


@pytest.mark.parametrize("tf", ["1h", "15m"])
def test_zone_and_arming_do_not_depend_on_later_bars(monkeypatch, tf):
    """Both fixtures at 15m: cuts on the arming bars (and the bar before each) and a grid; with every interval truncated
    to the bars closed by the cut, every arming decision up to the cut (zone and funnel key), the limits armed by it
    and the trades closed before it are those of the full run. Every zone is the setup's box with the limit at the
    broken edge."""
    rec, cfg = _recipe(tf=tf), RunConfig(entry_tf="15m")
    keys, on_cut, n_cuts = Counter(), Counter(), 0
    for symbol in SYMBOLS:
        data = _fixture(required_intervals(rec, cfg.entry_tf), symbol)
        t = data["15m"].index.to_numpy(dtype=np.int64)
        res, full = _spy_run(monkeypatch, rec, cfg, data, symbol)
        armed = [e for e in res.events if e["kind"] == "ARMED"]
        trades = [_key(x) for x in res.trades]
        assert full and armed, symbol
        for i, d, _, (hi, lo), z, key in full:
            assert z == Zone(hi, lo, hi if d == 1 else lo) and key != NO_BOX, (symbol, i)
        cuts = _cut_bars(sorted({int(np.searchsorted(t, e["t"])) for e in armed}), len(t))
        assert len(cuts) >= 20, symbol
        for k in cuts:
            part, log = _spy_run(monkeypatch, rec, cfg, _truncate(data, int(t[k]) + M15), symbol)
            assert log == [x for x in full if x[0] <= k], (symbol, k)
            assert [e for e in part.events if e["kind"] == "ARMED"] == [e for e in armed if e["t"] <= t[k]]
            assert [x for x in map(_key, part.trades) if x[1] < t[k]] == [x for x in trades if x[1] < t[k]]
            on_cut.update(x[5] for x in log if x[0] == k)
            n_cuts += 1
        keys.update(x[5] for x in full)
    assert n_cuts >= 40 and keys["ARMED"] > 0 and keys["NO_PULLBACK"] > 0, keys
    assert on_cut["ARMED"] > 0, on_cut                  # decided on the cut bar itself


# ---- recipe schema -------------------------------------------------------------------------------------------------

BOX_EDGE_MSG = r"entry\.zone: 'box_edge' needs trigger\.kind 'squeeze_breakout' and structure\.kind 'none'"
NEEDS_BOX_EDGE_MSG = r"entry\.zone: trigger\.kind 'squeeze_breakout' with structure\.kind 'none' needs entry\.zone " \
                     r"'box_edge'"


@pytest.mark.parametrize("name", sorted(PINNED_HASHES))
def test_every_tracked_recipe_keeps_its_hash(name):
    assert recipe_hash(load_recipe(ROOT / "recipes" / f"{name}.yaml")) == PINNED_HASHES[name]


@pytest.mark.parametrize("name", sorted(PORTED))
def test_the_ported_recipes_keep_their_hash(name):
    assert recipe_hash(load_recipe(ROOT / "recipes" / f"{name}.yaml")) == PORTED[name]


def test_the_request_construction_loads_and_its_hash_tracks_the_zone():
    r = _recipe()
    assert (r.entry.zone, r.entry.price, r.structure.kind, r.trigger.kind) == (ZONE, "touch", "none",
                                                                                 "squeeze_breakout")
    choch = parse_recipe({**_raw_recipe(), "structure": {"kind": "choch", "window_h": 12},
                          "entry": {"zone": "choch_ob", "price": "touch"}})
    assert diff_recipes(choch, r) == [("entry.zone", "choch_ob", ZONE), ("structure.kind", "choch", "none"),
                                      ("structure.window_h", 12.0, None)]
    assert len({recipe_hash(r), recipe_hash(choch), recipe_hash(_recipe(price="ce"))}) == 3


@pytest.mark.parametrize("kind", [k for k in TRIGGER_KINDS if k != "squeeze_breakout"])
def test_box_edge_needs_the_squeeze_trigger(kind):
    raw = yaml.safe_load((ROOT / "recipes" / "wick_4h.yaml").read_text(encoding="utf-8"))
    raw["trigger"]["kind"] = kind
    raw["entry"] = {"zone": ZONE, "price": "touch"}
    with pytest.raises(ValueError, match=BOX_EDGE_MSG):
        parse_recipe(raw)


def test_box_edge_with_htf_wick_rejected():
    raw = yaml.safe_load((ROOT / "recipes" / "wick_4h.yaml").read_text(encoding="utf-8"))
    raw["entry"] = {"zone": ZONE, "price": "touch"}
    with pytest.raises(ValueError, match=BOX_EDGE_MSG):
        parse_recipe(raw)


def test_box_edge_with_structure_choch_rejected():
    with pytest.raises(ValueError, match=BOX_EDGE_MSG) as e:
        parse_recipe({**_raw_recipe(), "structure": {"kind": "choch", "window_h": 12}})
    assert "needs structure.kind 'choch'" not in str(e.value)


def test_squeeze_with_break_window_ob_bb_rejected():
    raw = {**_raw_recipe(), "entry": {"zone": "break_window_ob_bb", "price": "touch"}}
    with pytest.raises(ValueError, match=NEEDS_BOX_EDGE_MSG):
        parse_recipe(raw)
    with pytest.raises(ValueError, match=r"entry\.zone: 'break_window_ob_bb' needs trigger\.kind 'htf_wick' or "
                                         r"'bos_displacement'"):
        parse_recipe(raw)


@pytest.mark.parametrize("zone", ["choch_ob", "pre_choch_fvg"])
def test_squeeze_with_structure_none_needs_box_edge(zone):
    with pytest.raises(ValueError, match=NEEDS_BOX_EDGE_MSG):
        parse_recipe({**_raw_recipe(), "entry": {"zone": zone, "price": "touch"}})


@pytest.mark.parametrize("zone", ["choch_ob", "pre_choch_fvg"])
def test_squeeze_with_structure_choch_keeps_its_zones(zone):
    r = parse_recipe({**_raw_recipe(), "structure": {"kind": "choch", "window_h": 12},
                      "entry": {"zone": zone, "price": "touch"}})
    assert (r.trigger.kind, r.entry.zone) == ("squeeze_breakout", zone)


@pytest.mark.parametrize("price", ["touch", "ce"])
@pytest.mark.parametrize("tf", ["1h", "15m", "4h"])
def test_box_edge_loads_with_either_price_and_any_trigger_tf(price, tf):
    assert parse_recipe(_raw_recipe(price=price, tf=tf)).entry == Entry(ZONE, price)


def test_fvg_body_min_still_needs_pre_choch_fvg():
    raw = _raw_recipe()
    raw["entry"]["fvg_body_min"] = 0.5
    with pytest.raises(ValueError, match=r"entry\.fvg_body_min: needs entry\.zone 'pre_choch_fvg', got 'box_edge'"):
        parse_recipe(raw)


def test_every_problem_is_listed():
    raw = yaml.safe_load((ROOT / "recipes" / "wick_4h.yaml").read_text(encoding="utf-8"))
    raw["entry"] = {"zone": ZONE, "price": "touch"}
    raw["trigger"]["swing_len"] = 0
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    assert all(s in str(e.value) for s in ("trigger.swing_len: must be > 0", "entry.zone: 'box_edge' needs"))


def test_cli_validate_and_diff(tmp_path, capsys):
    p = tmp_path / "sweep_1h.yaml"                     # validate wants name == file stem
    p.write_text(yaml.safe_dump(_raw_recipe(), sort_keys=False), encoding="utf-8")
    assert main(["validate", str(p)]) == 0
    capsys.readouterr()
    assert main(["diff", str(ROOT / "recipes" / "sweep_1h.yaml"), str(p)]) == 0
    out = capsys.readouterr().out.splitlines()[1:]
    assert 'entry.zone: "choch_ob" -> "box_edge"' in out and 'sl.anchor: "min_ext_zone" -> "level"' in out
    (tmp_path / "bad").mkdir()
    bad = tmp_path / "bad" / "sweep_1h.yaml"
    bad.write_text(yaml.safe_dump({**_raw_recipe(), "structure": {"kind": "choch", "window_h": 12}}, sort_keys=False),
                   encoding="utf-8")
    assert main(["validate", str(bad)]) == 1


# ---- the request recipes -------------------------------------------------------------------------------------------

REQUEST_TF = {"e3-i1-s3-regime-1": "1h", "e3-i1-s3-regime-2": "15m"}


def _gen(name):
    path = GEN / f"{name}.yaml"
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    return path


@pytest.mark.parametrize("name", sorted(REQUEST_TF))
def test_request_recipes_validate(name, capsys):
    path = _gen(name)
    assert main(["validate", str(path)]) == 0
    assert capsys.readouterr().out.startswith(f"ok {path.as_posix()} {name} ")
    r = load_recipe(path)
    assert r == parse_recipe({**_raw_recipe(tf=REQUEST_TF[name]), "name": name})
    assert (r.entry.zone, r.sl.anchor, r.trigger.tf) == (ZONE, "level", REQUEST_TF[name])
