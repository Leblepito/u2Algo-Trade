"""Part ``entry.zone: level_reclaim`` (H-e3-i1-seed-2, c1-patterns: the limit rests AT the weekly / monthly open a
closed trigger.tf candle wicked through and closed back from; efloud_trade_agents_team.md Agent C1 '1. RECLAIM/WICK
REJECTION' and E2 'Limit orders at zone (key level +- noise buffer) - NO market chase').

Schema: a new entry.zone value 'level_reclaim', appended last to ZONES (an enum value: every existing hash is
unchanged). 'level_reclaim' needs trigger.kind 'open_level_reclaim' (the setups carrying a reclaimed open level) and
structure.kind 'none'; the rule "a zone other than break_window_ob_bb needs structure.kind 'choch'" exempts it.
open_level_reclaim with break_window_ob_bb stays rejected (not a break-window kind).

Rule: ``find_zone`` reads only the setup (no chart, no bar i): long Zone(top = s.level, bot = s.ext), short Zone(top =
s.ext, bot = s.level), px = price_in(entry.price, dir, top, bot): touch = the limit AT the reclaimed level, ce = the
midpoint of the level and the deviation-wick extreme. s.level nan -> None, miss key NO_LEVEL (unreachable for an
open_level_reclaim setup, kept so find_zone / miss_key stay total). The engine is unchanged: with structure none the
setup arms on its registration entry bar i (DUP_OR_CAP -> ATR_NA -> zone -> SL_INVALID -> RISK_LT_MIN -> NO_PULLBACK
(long: limit >= close[i]) -> RR_LT_MIN / NO_TARGET -> ... -> ARMED); sl anchor ext + buffer_pct puts the stop beyond
the wick.

The synthetic 4h frame starts Monday 2024-01-01 00:00 UTC (the 1st of the month): row 0 opens at 104 (MO, and PWO of
week 2), row 4 is a 4h swing low 90 and row 10 a swing high 110 (both unswept: the HTF_LIQ pool's ssl / bsl), the other
week-1 rows trade 103 .. 105; row 42 (Monday 2024-01-08) opens at 100 (WO of week 2) and row 44 (Monday 08:00) is the
reclaim bar. The 15m entry bars start at row 44's close (the registration bar), so the entry chart carries no pool level:
the only target is the HTF_LIQ swing."""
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
ZONE = "level_reclaim"
NO_LEVEL = "NO_LEVEL"
REQUEST = "e3-i1-c1-patterns-1"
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
ALL = ("WO", "PWO", "MO")
POOL = ("OB", "BB", "FVG", "HTF_LIQ", "LIQ", "EQ")
T0 = 1704067200000                                      # Monday 2024-01-01 00:00 UTC, the 1st of January
H4, M15, DAY = TF_MS["4h"], TF_MS["15m"], TF_MS["1d"]
FAR = (104.0, 105.0, 103.0, 104.5)                      # row 0 opens at 104: MO and week 2's PWO, outside every wick
TROUGH = (104.0, 105.0, 90.0, 104.5)                    # row 4: the 4h swing low 90 (HTF_LIQ ssl)
PEAK = (104.0, 110.0, 103.0, 104.5)                     # row 10: the 4h swing high 110 (HTF_LIQ bsl)
MON = (100.0, 100.4, 99.9, 100.3)                       # row 42 = Monday 2024-01-08 00:00: WO = 100
LONG = (101.0, 102.0, 99.0, 101.5)                      # row 44: lower wick 2.0 through WO 100, body 0.5
SHORT = (99.0, 101.0, 98.5, 98.8)                       # row 44: upper wick 2.0 through WO 100, body 0.2
ROW_K = 44
K = T0 + ROW_K * H4                                     # Monday 2024-01-08 08:00, the reclaim bar
REG_T = K + H4                                          # the registration entry bar opens at its close
LONG_STOP = 99.0 * (1 - 2.0 / 100)                      # sl ext 99 (the wick low) - 2 %: 97.02
SHORT_STOP = 101.0 * (1 + 2.0 / 100)                    # sl ext 101 (the wick high) + 2 %: 103.02
ARM_LONG = (101.2, 101.3, 100.9, 101.0)                 # registration bar closing 101 above the long limit 100
ARM_SHORT = (98.8, 99.1, 98.7, 99.0)                    # registration bar closing 99 below the short limit 100
REST_LONG = (101.0, 101.2, 100.8, 101.0)
REST_SHORT = (99.0, 99.2, 98.8, 99.0)


def _raw(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _raw_recipe(price="touch", filters=True, anchor="ext", buffer_pct=2.0, buffer_atr=None):
    """wick_4h with the changes of e3-i1-c1-patterns-1 (its 'Changes vs wick_4h'): trigger open_level_reclaim (4h,
    WO / PWO / MO, wick_mult 2.0), zone level_reclaim, sl ext + buffer_pct 2.0, tp pool + HTF_LIQ / LIQ / EQ,
    max_open_same_dir 1; ``filters`` False drops bias_1d (synthetic frames carry no 1d data)."""
    raw = copy.deepcopy(_raw(ROOT / "recipes" / "wick_4h.yaml"))
    raw["trigger"].update(kind="open_level_reclaim", levels=list(ALL), wait_bars=None, body_max=None, wick_mult=2.0,
                          wick_min=None)
    raw["entry"] = {"zone": ZONE, "price": price}
    raw["sl"] = {"anchor": anchor, "buffer_pct": buffer_pct, "buffer_atr": buffer_atr}
    raw["tp"]["pool"] = list(POOL)
    raw["lifecycle"]["max_open_same_dir"] = 1
    if not filters:
        raw["filters"] = {}
    return raw


def _recipe(**kw):
    return parse_recipe(_raw_recipe(**kw))


def _setup(d=1, level=100.0, ext=None):
    ext = (99.0 if d == 1 else 101.0) if ext is None else ext
    return Setup(d, K, ext, K, 0, 0, 0, level=level)


# ---- the part ------------------------------------------------------------------------------------------------------

def test_zone_is_appended_last_and_its_miss_key():
    assert ZONES == ("break_window_ob_bb", "choch_ob", "pre_choch_fvg", "box_edge", ZONE)
    assert MISS == {"break_window_ob_bb": "NO_ZONE", "choch_ob": "NO_OB", "pre_choch_fvg": "NO_FVG",
                    "box_edge": "NO_BOX", ZONE: NO_LEVEL}


@pytest.mark.parametrize("d, ext, price, want", [
    (1, 99.0, "touch", Zone(100.0, 99.0, 100.0)), (1, 99.0, "ce", Zone(100.0, 99.0, 99.5)),
    (-1, 101.0, "touch", Zone(101.0, 100.0, 100.0)), (-1, 101.0, "ce", Zone(101.0, 100.0, 100.5))])
def test_zone_is_level_to_wick_extreme(d, ext, price, want):
    """Level 100: touch = the limit AT the level, ce = the midpoint of level and wick extreme; neither the chart nor bar
    i nor a CHoCH is read."""
    z = find_zone(Entry(ZONE, price), None, 0, _setup(d, 100.0, ext), None)
    assert z == want and isinstance(z, Zone)
    assert find_zone(Entry(ZONE, price), None, 12345, _setup(d, 100.0, ext), None) == want


def test_zone_follows_any_setup():
    assert find_zone(Entry(ZONE, "touch"), None, 3, _setup(1, 2.5, 2.0), None) == Zone(2.5, 2.0, 2.5)
    assert find_zone(Entry(ZONE, "ce"), None, 3, _setup(1, 2.5, 2.0), None) == Zone(2.5, 2.0, 2.25)
    assert find_zone(Entry(ZONE, "touch"), None, 3, _setup(-1, 2.0, 2.5), None) == Zone(2.5, 2.0, 2.0)
    assert find_zone(Entry(ZONE, "ce"), None, 3, _setup(-1, 2.0, 2.5), None) == Zone(2.5, 2.0, 2.25)


@pytest.mark.parametrize("d", [1, -1])
@pytest.mark.parametrize("price", ["touch", "ce"])
def test_a_setup_without_a_level_has_no_zone(d, price):
    """Setup.level defaults to nan (htf_wick, pin, squeeze ...): NO_LEVEL; an open_level_reclaim setup always carries
    its reclaimed level."""
    s = Setup(d, K, 99.0 if d == 1 else 101.0, K, 0, 0, 0)
    assert math.isnan(s.level)
    assert find_zone(Entry(ZONE, price), None, 0, s, None) is None
    assert miss_key(Entry(ZONE, price), None, 0, s, None) == NO_LEVEL


@pytest.mark.parametrize("d, ext_stop, level_stop", [(1, LONG_STOP, 98.0), (-1, SHORT_STOP, 102.0)])
def test_sl_anchors_on_the_level_zone(d, ext_stop, level_stop):
    """ext (the request recipe) = beyond the wick extreme; min_ext_zone = the same (the zone's far edge is ext); level
    = beyond the reclaimed level."""
    s = _setup(d)
    z = find_zone(Entry(ZONE, "touch"), None, 0, s, None)
    assert sl_part.stop(StopLoss("ext", 2.0, None), s, z, math.nan) == pytest.approx(ext_stop)
    assert sl_part.stop(StopLoss("min_ext_zone", 2.0, None), s, z, math.nan) == pytest.approx(ext_stop)
    assert sl_part.stop(StopLoss("level", 2.0, None), s, z, math.nan) == pytest.approx(level_stop)
    assert sl_part.stop(StopLoss("ext", None, 0.5), s, z, 2.0) == pytest.approx(s.ext - d * 1.0)


def test_the_long_stop_is_99_times_0_98():
    assert LONG_STOP == pytest.approx(97.02) and SHORT_STOP == pytest.approx(103.02)


# ---- the engine hook (_Run.arm on a stub run with the real find_zone and sl.stop) -----------------------------------

class _Targets:
    """TP stub: a 3R / 5R target pair; logs (px, risk, close) of each call."""

    def __init__(self):
        self.calls = []

    def pick(self, i, d, px, risk, cl, rng=None):
        self.calls.append((px, risk, cl))
        return px + d * 3 * risk, px + d * 5 * risk, ""


def _stub_arm(s, close, recipe=None, atr=1.0):
    run = core._Run.__new__(core._Run)
    run.r, run.rule, run.entry_ms, run.kronos = recipe or _recipe(), "through", M15, None
    run.ch = SimpleNamespace(c=np.array([close]), atr14=np.array([atr]), t=np.array([REG_T], dtype=np.int64))
    run.funnel, run.cands, run.pending, run.targets, run.events = Counter(), [], [], _Targets(), []
    run.arm(0, s, None)
    return run


@pytest.mark.parametrize("close", [101.0, 100.01, 104.0])
def test_long_passes_zone_sl_and_pullback_with_limit_100_and_stop_97_02(close):
    """The request recipe's shape (sl ext + buffer_pct 2.0): level 100, ext 99, arming bar close above 100."""
    run = _stub_arm(_setup(1), close)
    assert dict(run.funnel) == {"ARMED": 1}
    ((px, risk, cl),) = run.targets.calls
    assert (px, cl) == (100.0, close) and risk == pytest.approx(100.0 - 97.02)
    (e,) = run.events
    assert (e["kind"], e["t"], e["dir"], e["limit"], e["src"]) == ("ARMED", REG_T, 1, 100.0, ZONE)
    assert e["sl"] == LONG_STOP and e["sl"] == pytest.approx(97.02)


@pytest.mark.parametrize("close", [99.8, 100.0, 99.0])
def test_long_close_not_above_the_level_is_no_pullback(close):
    run = _stub_arm(_setup(1), close)
    assert dict(run.funnel) == {"NO_PULLBACK": 1} and run.events == [] and run.cands == [] and run.targets.calls == []


def test_short_mirror():
    run = _stub_arm(_setup(-1), 99.0)
    assert dict(run.funnel) == {"ARMED": 1}
    (e,) = run.events
    assert (e["dir"], e["limit"], e["src"]) == (-1, 100.0, ZONE) and e["sl"] == pytest.approx(103.02)
    assert run.targets.calls[0][1] == pytest.approx(3.02)
    for close in (100.2, 100.0):
        assert dict(_stub_arm(_setup(-1), close).funnel) == {"NO_PULLBACK": 1}


def test_ce_rests_at_the_level_wick_midpoint():
    run = _stub_arm(_setup(1), 99.8, _recipe(price="ce"))
    assert dict(run.funnel) == {"ARMED": 1} and run.events[0]["limit"] == 99.5
    assert run.events[0]["sl"] == LONG_STOP
    assert dict(_stub_arm(_setup(1), 99.5, _recipe(price="ce")).funnel) == {"NO_PULLBACK": 1}
    assert _stub_arm(_setup(-1), 100.2, _recipe(price="ce")).events[0]["limit"] == 100.5


def test_arm_counts_no_level_for_a_setup_without_a_level():
    run = _stub_arm(_setup(1, math.nan), 101.0)
    assert dict(run.funnel) == {NO_LEVEL: 1} and run.events == [] and run.cands == [] and run.targets.calls == []


def test_arm_sl_invalid_when_the_stop_is_not_beyond_the_limit():
    """A (never emitted) setup whose ext lies above its level: the ext stop is above the long limit."""
    run = _stub_arm(_setup(1, 100.0, ext=103.0), 104.0)
    assert dict(run.funnel) == {"SL_INVALID": 1} and run.targets.calls == []


def test_atr_buffer_checks_atr_before_the_zone():
    rec = _recipe(buffer_pct=None, buffer_atr=0.5)
    assert dict(_stub_arm(_setup(1, math.nan), 101.0, rec, atr=math.nan).funnel) == {"ATR_NA": 1}
    run = _stub_arm(_setup(1), 101.0, rec, atr=2.0)
    assert dict(run.funnel) == {"ARMED": 1} and run.events[0]["sl"] == 98.0


def test_min_risk_reads_the_level_limit():
    raw = _raw_recipe()
    raw["filters"]["min_risk_pct"] = 3.0                               # risk 2.98 % of the limit 100: too tight
    assert dict(_stub_arm(_setup(1), 101.0, parse_recipe(raw)).funnel) == {"RISK_LT_MIN": 1}
    raw["filters"]["min_risk_pct"] = 2.9
    assert dict(_stub_arm(_setup(1), 101.0, parse_recipe(raw)).funnel) == {"ARMED": 1}


# ---- run_symbol on the synthetic frame -----------------------------------------------------------------------------

def _df(rows, t0, ms):
    t = t0 + ms * np.arange(len(rows), dtype=np.int64)
    return pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=pd.Index(t, name="t")).assign(volume=1.0)


def _data(reg, post=(), brk=LONG, swings=True):
    """4h rows 0 .. 44 (see the module docstring) and 15m entry bars: the registration bar ``reg`` (opening at the
    reclaim bar's close) and the ``post`` bars after it."""
    rows = [FAR] * (ROW_K + 1)
    rows[42], rows[ROW_K] = MON, brk
    if swings:
        rows[4], rows[10] = TROUGH, PEAK
    return {"15m": _df([reg, *post], REG_T, M15), "4h": _df(rows, T0, H4)}


def _run(data, fill_rule="through", **kw):
    return run_symbol(_recipe(filters=False, **kw), RunConfig(entry_tf="15m", fill_rule=fill_rule), data, "TESTUSDT")


def _nz(funnel):
    """The funnel from SEEN on: without zeros and without the trigger's per-bar keys."""
    return {k: v for k, v in funnel.items()
            if v and k not in ("NO_OPEN_LEVEL", "NO_DEVIATION", "NO_RECLAIM", "WICK_LT_MIN")}


def test_the_synthetic_setups():
    for brk, d, ext in ((LONG, 1, 99.0), (SHORT, -1, 101.0)):
        data = _data(ARM_LONG, brk=brk)
        t = data["15m"].index.to_numpy(dtype=np.int64)
        (s,), _ = build_setups(_recipe().trigger, "15m", t, data)
        assert (s.dir, s.key, s.ext, s.level, s.reg_i) == (d, K, ext, 100.0, 0)
    assert pd.Timestamp(T0 + 42 * H4, unit="ms") == pd.Timestamp("2024-01-08")            # a Monday


def test_long_arms_on_the_registration_bar_at_the_level():
    res = _run(_data(ARM_LONG))
    assert _nz(res.funnel) == {"SEEN": 1, "ARMED": 1}
    (e,) = res.events
    assert e == {"kind": "ARMED", "t": REG_T, "dir": 1, "limit": 100.0, "sl": LONG_STOP, "tp1": 110.0, "tp2": None,
                 "src": ZONE}
    assert e["sl"] == pytest.approx(97.02)


def test_short_arms_at_the_level_with_the_stop_above_the_wick():
    res = _run(_data(ARM_SHORT, brk=SHORT))
    assert _nz(res.funnel) == {"SEEN": 1, "ARMED": 1}
    (e,) = res.events
    assert (e["t"], e["dir"], e["limit"], e["tp1"], e["tp2"], e["src"]) == (REG_T, -1, 100.0, 90.0, None, ZONE)
    assert e["sl"] == SHORT_STOP and e["sl"] == pytest.approx(103.02)


@pytest.mark.parametrize("reg, brk", [((100.5, 100.6, 99.7, 99.8), LONG), ((100.5, 100.6, 99.7, 100.0), LONG),
                                      ((99.5, 100.3, 99.4, 100.2), SHORT), ((99.5, 100.3, 99.4, 100.0), SHORT)])
def test_a_registration_close_not_beyond_the_level_is_no_pullback_and_the_setup_is_gone(reg, brk):
    rest = REST_LONG if brk == LONG else REST_SHORT
    res = _run(_data(reg, [rest] * 8, brk=brk))
    assert _nz(res.funnel) == {"SEEN": 1, "NO_PULLBACK": 1} and res.events == []


def test_without_a_target_meeting_min_rr_the_long_does_not_arm():
    res = _run(_data(ARM_LONG, swings=False))
    assert _nz(res.funnel) == {"SEEN": 1, "RR_LT_MIN": 1} and res.events == []


def test_ce_rests_at_the_midpoint():
    (e,) = _run(_data(ARM_LONG), price="ce").events
    assert (e["limit"], e["sl"], e["tp1"]) == (99.5, LONG_STOP, 110.0)


def test_the_first_bar_arms_without_atr_warm_up_and_an_atr_buffer_is_atr_na():
    """The registration bar is the entry data's first bar: ATR(14) is nan there, the % buffer does not read it."""
    assert _nz(_run(_data(ARM_LONG)).funnel)["ARMED"] == 1
    res = _run(_data(ARM_LONG), buffer_pct=None, buffer_atr=0.5)
    assert _nz(res.funnel) == {"SEEN": 1, "ATR_NA": 1} and res.events == []


def test_the_limit_rests_from_the_next_bar_and_fills_on_a_trade_through():
    reg = (101.2, 101.3, 99.9, 101.0)                   # trades below 100 on the registration bar itself: no fill
    post = [REST_LONG, (101.0, 101.1, 99.8, 100.2), REST_LONG]
    res = _run(_data(reg, post))
    assert [e["kind"] for e in res.events] == ["ARMED", "FILLED"]
    filled = res.events[1]
    assert (filled["t"], filled["entry"], filled["sl"], filled["tp1"], filled["src"]) == \
        (REG_T + 2 * M15, 100.0, LONG_STOP, 110.0, ZONE)


def test_a_touch_of_the_level_fills_only_with_fill_rule_touch():
    post = [(101.0, 101.1, 100.0, 100.5), REST_LONG]
    assert [e["kind"] for e in _run(_data(ARM_LONG, post)).events] == ["ARMED"]
    touch = _run(_data(ARM_LONG, post), fill_rule="touch")
    assert [(e["kind"], e["t"]) for e in touch.events] == [("ARMED", REG_T), ("FILLED", REG_T + M15)]


def test_a_filled_long_stops_out_beyond_the_wick():
    post = [(101.0, 101.1, 99.8, 100.2), (100.2, 100.3, 96.9, 97.0)]
    (tr,) = _run(_data(ARM_LONG, post)).trades
    assert (tr.dir, tr.entry, tr.why, tr.src) == (1, 100.0, "SL", ZONE) and tr.sl == LONG_STOP


def test_missed_when_tp1_is_reached_first():
    post = [REST_LONG, (101.0, 110.5, 100.8, 110.2), (110.2, 110.3, 99.5, 99.6)]
    res = _run(_data(ARM_LONG, post))
    assert _nz(res.funnel) == {"SEEN": 1, "ARMED": 1, "MISSED": 1}
    assert [(e["kind"], e.get("reason")) for e in res.events] == [("ARMED", None), ("CANCELLED", "MISSED")]   # plan D


@pytest.mark.parametrize("n_post, expired", [(96, False), (97, True)])
def test_expired_after_expiry_h(n_post, expired):
    """expiry_h 24 = 96 bars of 15m: the limit is gone on the 97th bar after the arming bar."""
    res = _run(_data(ARM_LONG, [REST_LONG] * n_post))
    assert _nz(res.funnel) == {"SEEN": 1, "ARMED": 1, **({"EXPIRED": 1} if expired else {})}


def test_no_entry_data():
    data = {iv: df.iloc[:0] for iv, df in _data(ARM_LONG).items()}
    res = _run(data)
    assert res.trades == [] and res.events == [] and not any(res.funnel.values())


def test_no_extra_interval():
    for entry_tf in ("15m", "5m", "3m"):
        assert required_intervals(_recipe(filters=False), entry_tf) == [entry_tf, "4h"]
        assert required_intervals(_recipe(), entry_tf) == [entry_tf, "4h", "1d"]


# ---- recipe schema -------------------------------------------------------------------------------------------------

LEVEL_RECLAIM_MSG = r"entry\.zone: 'level_reclaim' needs trigger\.kind 'open_level_reclaim' and structure\.kind 'none'"
OTHER_KINDS = {"wick_4h": None, "sweep_1h": None, "pin_fvg_touch": None, "asian_range_sweep": "sweep_1h",
               "bos_displacement": "sweep_1h", "prior_day_deviation": "sweep_1h", "squeeze_breakout": "sweep_1h"}


def _other(which):
    """A loadable recipe of another trigger kind (as tests/test_part_open_level_reclaim.py)."""
    base = OTHER_KINDS[which]
    raw = copy.deepcopy(_raw(ROOT / "recipes" / f"{base or which}.yaml"))
    if base:
        raw["trigger"]["kind"] = which
    if which == "squeeze_breakout":
        raw["trigger"].update(box_bars=20, squeeze_ratio=0.8, vol_mult=2.0)
    return raw


@pytest.mark.parametrize("name", sorted(PINNED_HASHES))
def test_every_tracked_recipe_keeps_its_hash(name):
    assert recipe_hash(load_recipe(ROOT / "recipes" / f"{name}.yaml")) == PINNED_HASHES[name]


@pytest.mark.parametrize("name", sorted(PORTED))
def test_the_ported_recipes_keep_their_hash(name):
    assert recipe_hash(load_recipe(ROOT / "recipes" / f"{name}.yaml")) == PORTED[name]


def test_the_construction_loads_and_its_hash_tracks_the_zone():
    r = _recipe()
    assert (r.trigger.kind, r.structure.kind, r.entry.zone, r.entry.price, r.sl.anchor, r.sl.buffer_pct) == \
        ("open_level_reclaim", "none", ZONE, "touch", "ext", 2.0)
    assert r.trigger.levels == ALL and r.tp.pool == POOL
    choch = parse_recipe({**_raw_recipe(), "structure": {"kind": "choch", "window_h": 12},
                          "entry": {"zone": "choch_ob", "price": "touch"}})
    assert diff_recipes(choch, r) == [("entry.zone", "choch_ob", ZONE), ("structure.kind", "choch", "none"),
                                      ("structure.window_h", 12.0, None)]
    assert len({recipe_hash(r), recipe_hash(choch), recipe_hash(_recipe(price="ce"))}) == 3


@pytest.mark.parametrize("price", ["touch", "ce"])
def test_level_reclaim_loads_with_either_price(price):
    assert _recipe(price=price).entry == Entry(ZONE, price)


@pytest.mark.parametrize("anchor", ["ext", "min_ext_zone", "level"])
def test_level_reclaim_loads_with_any_sl_anchor(anchor):
    assert _recipe(anchor=anchor).sl.anchor == anchor


def test_level_reclaim_with_structure_choch_rejected():
    with pytest.raises(ValueError, match=LEVEL_RECLAIM_MSG) as e:
        parse_recipe({**_raw_recipe(), "structure": {"kind": "choch", "window_h": 12}})
    assert "needs structure.kind 'choch'" not in str(e.value)


def test_level_reclaim_with_structure_none_is_exempt_from_the_choch_rule():
    raw = _raw_recipe()
    raw["trigger"]["levels"] = None                     # any other problem: the choch rule still stays silent
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    assert "trigger.levels: required" in str(e.value) and "needs structure.kind 'choch'" not in str(e.value)
    assert LEVEL_RECLAIM_MSG.replace("\\", "") not in str(e.value)


@pytest.mark.parametrize("which", sorted(OTHER_KINDS))
def test_level_reclaim_needs_the_open_level_reclaim_trigger(which):
    raw = _other(which)
    assert parse_recipe(raw).trigger.kind != "open_level_reclaim"       # loads with its own zone
    for structure in ({"kind": "none", "window_h": None}, {"kind": "choch", "window_h": 12}):
        bad = {**raw, "structure": structure, "entry": {"zone": ZONE, "price": "touch"}}
        with pytest.raises(ValueError, match=LEVEL_RECLAIM_MSG):
            parse_recipe(bad)


def test_htf_wick_and_htf_sweep_with_level_reclaim_rejected():
    for name in ("wick_4h", "sweep_1h"):
        raw = _raw(ROOT / "recipes" / f"{name}.yaml")
        raw["structure"] = {"kind": "none", "window_h": None}
        raw["entry"] = {"zone": ZONE, "price": "touch"}
        with pytest.raises(ValueError, match=LEVEL_RECLAIM_MSG) as e:
            parse_recipe(raw)
        assert "needs structure.kind 'choch'" not in str(e.value)


def test_kinds_cover_every_trigger():
    assert {_other(w)["trigger"]["kind"] for w in OTHER_KINDS} == set(TRIGGER_KINDS) - {"open_level_reclaim"}


def test_open_level_reclaim_with_break_window_ob_bb_stays_rejected():
    raw = {**_raw_recipe(), "entry": {"zone": "break_window_ob_bb", "price": "touch"}}
    with pytest.raises(ValueError, match=r"entry\.zone: 'break_window_ob_bb' needs trigger\.kind 'htf_wick' or "
                                         r"'bos_displacement' and structure\.kind 'none'"):
        parse_recipe(raw)


@pytest.mark.parametrize("zone", ["box_edge", "choch_ob", "pre_choch_fvg"])
def test_open_level_reclaim_with_structure_none_and_another_zone_rejected(zone):
    with pytest.raises(ValueError, match=r"entry\.zone: "):
        parse_recipe({**_raw_recipe(), "entry": {"zone": zone, "price": "touch"}})


@pytest.mark.parametrize("zone", ["choch_ob", "pre_choch_fvg"])
def test_open_level_reclaim_with_structure_choch_keeps_its_zones(zone):
    r = parse_recipe({**_raw_recipe(), "structure": {"kind": "choch", "window_h": 12},
                      "entry": {"zone": zone, "price": "touch"}})
    assert (r.trigger.kind, r.entry.zone) == ("open_level_reclaim", zone)


def test_fvg_body_min_still_needs_pre_choch_fvg():
    raw = _raw_recipe()
    raw["entry"]["fvg_body_min"] = 0.5
    with pytest.raises(ValueError, match=r"entry\.fvg_body_min: needs entry\.zone 'pre_choch_fvg', "
                                         r"got 'level_reclaim'"):
        parse_recipe(raw)


def test_every_problem_is_listed():
    raw = _raw(ROOT / "recipes" / "wick_4h.yaml")
    raw["entry"] = {"zone": ZONE, "price": "touch"}
    raw["trigger"]["swing_len"] = 0
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    assert all(s in str(e.value) for s in ("trigger.swing_len: must be > 0", "entry.zone: 'level_reclaim' needs"))


def test_cli_validate_and_diff(tmp_path, capsys):
    p = tmp_path / "wick_4h.yaml"                       # validate wants name == file stem
    p.write_text(yaml.safe_dump(_raw_recipe(), sort_keys=False), encoding="utf-8")
    assert main(["validate", str(p)]) == 0
    capsys.readouterr()
    assert main(["diff", str(ROOT / "recipes" / "wick_4h.yaml"), str(p)]) == 0
    out = capsys.readouterr().out.splitlines()[1:]
    assert 'entry.zone: "break_window_ob_bb" -> "level_reclaim"' in out and 'sl.anchor: "min_ext_zone" -> "ext"' in out
    (tmp_path / "bad").mkdir()
    bad = tmp_path / "bad" / "wick_4h.yaml"
    bad.write_text(yaml.safe_dump({**_raw_recipe(), "structure": {"kind": "choch", "window_h": 12}}, sort_keys=False),
                   encoding="utf-8")
    assert main(["validate", str(bad)]) == 1


# ---- the request recipe --------------------------------------------------------------------------------------------

def _gen(name):
    path = GEN / f"{name}.yaml"
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    return path


def test_request_recipe_validates_and_is_its_construction(capsys):
    path = _gen(REQUEST)
    assert main(["validate", str(path)]) == 0
    assert capsys.readouterr().out.startswith(f"ok {path.as_posix()} {REQUEST} ")
    r = load_recipe(path)
    assert r.meta == {"hypothesis": "H-e3-i1-seed-2", "base": "wick_4h", "agent": "c1-patterns"}
    assert r == parse_recipe({**_raw_recipe(), "name": REQUEST})
    assert diff_recipes(load_recipe(ROOT / "recipes" / "wick_4h.yaml"), r) == [
        ("entry.zone", "break_window_ob_bb", ZONE), ("lifecycle.max_open_same_dir", None, 1),
        ("name", "wick_4h", REQUEST), ("sl.anchor", "min_ext_zone", "ext"), ("sl.buffer_atr", 0.5, None),
        ("sl.buffer_pct", None, 2.0), ("tp.pool", ("OB", "BB", "FVG"), POOL), ("trigger.body_max", 0.4, None),
        ("trigger.kind", "htf_wick", "open_level_reclaim"), ("trigger.levels", None, ALL),
        ("trigger.wait_bars", 6, None), ("trigger.wick_min", 0.4, None), ("trigger.wick_mult", 1.5, 2.0)]


# ---- look-ahead (both fixtures) ------------------------------------------------------------------------------------

CUTS = 20                                               # per fixture


def _fixture(intervals, symbol):
    return {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in intervals}


def _truncate(data, cut):
    """Every interval: only the bars closed by ``cut``."""
    return {iv: df[df.index + TF_MS[iv] <= cut] for iv, df in data.items()}


def _cut_bars(marked, n):
    """At least CUTS distinct entry bars: up to CUTS // 2 of the bars ``marked`` (and the bar before each), the rest an
    even grid from 10 %."""
    picks = set()
    for j in np.linspace(0, len(marked) - 1, min(CUTS // 4, len(marked))).astype(int):
        picks |= {marked[j], marked[j] - 1}
    m = CUTS - len(picks)
    while len(cuts := picks | {int(k) for k in np.linspace(n // 10, n - 2, m).astype(int)}) < CUTS:
        m += 1
    return sorted(c for c in cuts if 0 <= c < n)


def _spy_run(monkeypatch, rec, cfg, data, symbol):
    """``run_symbol`` and, per ``_Run.arm`` call: (arming bar, dir, setup key, (level, ext), find_zone output, funnel
    key)."""
    log, seen = [], {}
    with monkeypatch.context() as mp:
        arm, find = core._Run.arm, entry_part.find_zone

        def arm_spy(self, i, s, brk):
            before = dict(self.funnel)
            seen.clear()
            arm(self, i, s, brk)
            [key] = [k for k, v in self.funnel.items() if v != before.get(k, 0)]
            log.append((i, s.dir, s.key, (s.level, s.ext), seen.get("zone"), key))

        def find_spy(cfg_, ch, i, s, brk):
            seen["zone"] = z = find(cfg_, ch, i, s, brk)
            return z

        mp.setattr(core._Run, "arm", arm_spy)
        mp.setattr(entry_part, "find_zone", find_spy)
        res = run_symbol(rec, cfg, data, symbol)
    return res, log


def _armed(res):
    return [(e["t"], e["dir"], e["limit"], e["sl"], e["tp1"], e["tp2"]) for e in res.events if e["kind"] == "ARMED"]


def _key(t):
    return (t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r, t.why,
            t.legs, t.src)


@pytest.mark.parametrize("filters", [True, False])
def test_request_recipe_arming_does_not_depend_on_later_bars(monkeypatch, filters):
    """e3-i1-c1-patterns-1 (and its construction without bias_1d) on both fixtures at 15m: cuts on the ARMED bars (and
    the bar before each) and a grid; with every interval truncated to the bars closed by the cut, every arming decision
    up to the cut (zone and funnel key), the ARMED events (t, dir, limit, sl, tp1, tp2) by it and the trades closed
    before it are those of the full run. Every zone is the level .. wick extreme with the limit at the level."""
    rec = load_recipe(_gen(REQUEST)) if filters else _recipe(filters=False)
    cfg = RunConfig(entry_tf="15m")
    keys, on_cut, n_cuts = Counter(), Counter(), 0
    for symbol in SYMBOLS:
        data = _fixture(required_intervals(rec, cfg.entry_tf), symbol)
        t = data["15m"].index.to_numpy(dtype=np.int64)
        res, full = _spy_run(monkeypatch, rec, cfg, data, symbol)
        armed, trades = _armed(res), [_key(x) for x in res.trades]
        assert full, symbol
        for i, d, _, (level, ext), z, key in full:
            if z is not None:
                assert z == (Zone(level, ext, level) if d == 1 else Zone(ext, level, level)), (symbol, i)
            assert key != NO_LEVEL and not math.isnan(level), (symbol, i)
        assert armed, symbol
        cuts = _cut_bars(sorted({int(np.searchsorted(t, a[0])) for a in armed}), len(t))
        assert len(cuts) >= CUTS, symbol
        for k in cuts:
            part, log = _spy_run(monkeypatch, rec, cfg, _truncate(data, int(t[k]) + M15), symbol)
            assert log == [x for x in full if x[0] <= k], (symbol, k)
            assert _armed(part) == [a for a in armed if a[0] <= t[k]], (symbol, k)
            assert [x for x in map(_key, part.trades) if x[1] < t[k]] == [x for x in trades if x[1] < t[k]]
            on_cut.update(x[5] for x in log if x[0] == k)
            n_cuts += 1
        keys.update(x[5] for x in full)
    assert n_cuts >= 2 * CUTS and keys["ARMED"] > 0 and keys["NO_PULLBACK"] > 0, keys
    assert on_cut["ARMED"] > 0, on_cut                      # decided on the cut bar itself
