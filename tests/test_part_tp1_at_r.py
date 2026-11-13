"""Part ``lifecycle.tp1_at_r`` (H-e1-i5-15m-1): the TP1 partial leg at a fixed R multiple of the original risk.

Arming is unchanged (``Targets.pick``, RR_LT_MIN / NO_TARGET, the ``Cand`` with the picked TP1 / TP2), and so are the
resting-limit outcomes (MISSED, EXPIRED, BIAS_FLIP read the picked TP1). On the fill (``core._Run.run``) a set
``tp1_at_r`` gives the position TP1 = limit + dir * tp1_at_r * |limit - sl| and TP2 = the picked TP1 (the picked TP2 is
dropped; a picked single target becomes a two-leg position) via ``u2algo.parts.tp.fill_targets``; ``positions.step``,
``excursion`` and ``legs`` are unchanged. FILLED / TP1 / CLOSED and ``Trade.tp1`` / ``Trade.tp2`` carry the position's
targets, ARMED the picked pair. Unset (absent or null) it is off and left out of ``recipe_hash``; set, it needs
0 < tp1_at_r < tp.min_rr. Not a veto: no funnel key, no event kind of its own."""
import copy
import dataclasses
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
from u2algo.engine.positions import HOUR_MS, Position, excursion, legs, step
from u2algo.legacy.ict_sweep_eval import Cand
from u2algo.parts.tp import fill_targets
from u2algo.recipe import Lifecycle, diff_recipes, load_recipe, parse_recipe, recipe_hash
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
GEN = ROOT / "recipes" / "gen"
RECIPES = ["wick_4h", "sweep_1h", "pin_fvg_touch", "pin_fvg_ce"]
PINNED_HASHES = {"wick_4h": "2f7ff8bf04e4", "sweep_1h": "3232a3fd1675", "pin_fvg_touch": "4576b9ac17f4",
                 "pin_fvg_ce": "afa1e4be0f4b"}           # before this part existed (tests/test_recipe.py)
GEN_HASHES = {                                          # `python -m u2algo validate` of every committed gen recipe
    "e1-i1-c2-fvg-ob-1": "6257b5250826", "e1-i1-c2-fvg-ob-2": "1280269ec1f5", "e1-i1-e1-sizing-1": "418cd18c0cb2",
    "e1-i1-e1-sizing-2": "a002af099332", "e1-i1-s2-levels-1": "1e6e43e4edee", "e1-i1-s2-levels-2": "2068b611c311",
    "e1-i2-c1-patterns-1": "e7366c9d4b6f", "e1-i2-c1-patterns-2": "9e70df3a2882",
    "e1-i2-comparator-1": "91285028e8f5", "e1-i2-comparator-2": "91285028e8f5",
    "e1-i2-e1-sizing-1": "b08932acb30f", "e1-i2-e1-sizing-2": "39b39faeef6a", "e1-i2-s2-levels-1": "75f9a3661029",
    "e1-i3-comparator-3": "7fcda03c9d18", "e1-i3-e1-sizing-1": "d0d81dde2b26", "e1-i3-e1-sizing-2": "779e29e41139",
    "e1-i3-e2-trade-mgmt-1": "65fe21c4b30d", "e1-i3-e2-trade-mgmt-2": "1ed166e16070",
    "e1-i3-s1-structure-1": "504890bcbd21", "e1-i3-s1-structure-2": "eebdca1dff10",
    "e1-i4-c2-fvg-ob-1": "481751f933ec", "e1-i4-c2-fvg-ob-2": "355ca653411f",
    "e1-i4-e2-trade-mgmt-1": "153e3790e1e5", "e1-i4-e2-trade-mgmt-2": "ffa0d290b185"}
LEGACY_TF = {"wick_4h": "15m", "sweep_1h": "15m", "pin_fvg_touch": "5m", "pin_fvg_ce": "5m"}
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
# the request's two challengers = their bases + lifecycle.tp1_at_r 1.0, at the hypothesis TF
BASES = {"e1-i5-e2-trade-mgmt-1": ROOT / "recipes" / "wick_4h.yaml",
         "e1-i5-e2-trade-mgmt-2": GEN / "e1-i4-c2-fvg-ob-1.yaml"}
BASE_HASHES = {"e1-i5-e2-trade-mgmt-1": "2f7ff8bf04e4", "e1-i5-e2-trade-mgmt-2": "481751f933ec"}
TF = "15m"
# engine checks on the fixtures: the 15m slices arm no e1-i4-c2-fvg-ob-1 setup (pin_sweep: 0 ARMED on both symbols),
# so the request bases also run at 5m; the part reads only the fired limit, whatever the entry TF
ENGINE_TFS = ("15m", "5m")
LOOK_TF = {"e1-i5-e2-trade-mgmt-1": "15m", "e1-i5-e2-trade-mgmt-2": "5m"}
M15 = TF_MS["15m"]
T0 = 1756684800000
RULES = ["touch", "through"]


def _path(name):
    return ROOT / "recipes" / f"{name}.yaml"


def _raw(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _with(path, value, **lifecycle):
    raw = copy.deepcopy(_raw(path))
    raw["lifecycle"]["tp1_at_r"] = value
    raw["lifecycle"].update(lifecycle)
    return raw


# ---- recipe schema -------------------------------------------------------------------------------------------------

def test_tp1_at_r_loads_from_the_lifecycle_block():
    r = parse_recipe(_with(_path("wick_4h"), 1.0))
    assert r.lifecycle.tp1_at_r == 1.0 and r.lifecycle.be_at_r is None and r.lifecycle.max_pending == 6
    one = parse_recipe(_with(_path("pin_fvg_touch"), 1)).lifecycle.tp1_at_r
    assert one == 1.0 and isinstance(one, float)                                   # an integer is a number
    assert parse_recipe(_with(_path("sweep_1h"), 0.5)).lifecycle.tp1_at_r == 0.5


def test_tp1_at_r_is_the_last_lifecycle_field_and_defaults_to_off():
    lc = Lifecycle(expiry_h=24.0, max_hold_h=36.0, tp1_close_pct=50.0, move_sl_to_be=True, max_pending=6)
    assert lc.tp1_at_r is None and lc.be_at_r is None
    assert Lifecycle(24.0, 36.0, 50.0, True, 6, None, 1.0).tp1_at_r == 1.0
    assert [f.name for f in dataclasses.fields(Lifecycle)][-2:] == ["be_at_r", "tp1_at_r"]


def test_tp1_at_r_works_with_be_at_r():
    r = parse_recipe(_with(_path("wick_4h"), 1.0, be_at_r=0.8))
    assert (r.lifecycle.be_at_r, r.lifecycle.tp1_at_r) == (0.8, 1.0)


@pytest.mark.parametrize("name", RECIPES)
def test_unset_tp1_at_r_is_off_and_keeps_the_pinned_hash(name):
    absent, null = load_recipe(_path(name)), parse_recipe(_with(_path(name), None))
    assert absent.lifecycle.tp1_at_r is None and null.lifecycle.tp1_at_r is None
    assert recipe_hash(absent) == recipe_hash(null) == PINNED_HASHES[name]
    assert diff_recipes(absent, null) == [] and absent.lifecycle == null.lifecycle


@pytest.mark.parametrize("name", sorted(GEN_HASHES))
def test_generated_recipe_hashes_are_unchanged(name):
    path = GEN / f"{name}.yaml"
    assert recipe_hash(load_recipe(path)) == recipe_hash(parse_recipe(_with(path, None))) == GEN_HASHES[name]


@pytest.mark.parametrize("path", [_path(n) for n in RECIPES] + [GEN / "e1-i4-c2-fvg-ob-1.yaml"])
def test_set_tp1_at_r_is_logic_for_the_hash_and_the_diff(path):
    base, r = load_recipe(path), parse_recipe(_with(path, 1.0))
    assert recipe_hash(r) != recipe_hash(base)
    assert diff_recipes(base, r) == [("lifecycle.tp1_at_r", None, 1.0)]
    assert diff_recipes(r, base) == [("lifecycle.tp1_at_r", 1.0, None)]
    assert recipe_hash(parse_recipe(_with(path, 1.25))) != recipe_hash(r)
    assert recipe_hash(parse_recipe(_with(path, 1.0))) == recipe_hash(r)


@pytest.mark.parametrize("bad", [0, 0.0, -1, -0.5])
def test_non_positive_tp1_at_r_rejected(bad):
    with pytest.raises(ValueError, match=r"lifecycle\.tp1_at_r: must be > 0"):
        parse_recipe(_with(_path("wick_4h"), bad))


@pytest.mark.parametrize("name, value, min_rr", [("wick_4h", 1.5, 1.5), ("wick_4h", 1.5, None), ("wick_4h", 2, 1.5),
                                                  ("wick_4h", 2.0, 1.8), ("pin_fvg_touch", 1.8, 1.8)])
def test_tp1_at_r_at_or_beyond_min_rr_rejected(name, value, min_rr):
    raw = _with(_path(name), value)
    if min_rr is not None:
        raw["tp"]["min_rr"] = min_rr
    with pytest.raises(ValueError, match=r"lifecycle\.tp1_at_r: must be < tp\.min_rr"):
        parse_recipe(raw)


@pytest.mark.parametrize("value, min_rr", [(1.49, 1.5), (1.0, 1.5), (1.79, 1.8), (0.01, 1.8)])
def test_tp1_at_r_below_min_rr_accepted(value, min_rr):
    raw = _with(_path("wick_4h"), value)
    raw["tp"]["min_rr"] = min_rr
    assert parse_recipe(raw).lifecycle.tp1_at_r == value


@pytest.mark.parametrize("bad", ["x", "1.0", True, False, [1.0], {"r": 1.0}])
def test_non_number_tp1_at_r_rejected(bad):
    with pytest.raises(ValueError, match=r"lifecycle\.tp1_at_r: expected a number"):
        parse_recipe(_with(_path("wick_4h"), bad))


def test_invalid_tp1_at_r_is_listed_with_the_other_errors():
    raw = _with(_path("wick_4h"), "x")
    raw["lifecycle"]["max_pending"] = True
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    assert "lifecycle.tp1_at_r: expected a number" in str(e.value) and "lifecycle.max_pending" in str(e.value)
    raw = _with(_path("wick_4h"), 0, be_at_r=-1)
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    assert "lifecycle.tp1_at_r: must be > 0" in str(e.value) and "lifecycle.be_at_r: must be > 0" in str(e.value)
    raw = _with(_path("wick_4h"), 1.5, expiry_h=0)
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    assert "lifecycle.tp1_at_r: must be < tp.min_rr" in str(e.value) and "lifecycle.expiry_h" in str(e.value)


def test_the_other_lifecycle_keys_stay_required():
    raw = _with(_path("wick_4h"), 1.0)
    del raw["lifecycle"]["tp1_close_pct"]
    with pytest.raises(ValueError, match=r"lifecycle\.tp1_close_pct: missing key"):
        parse_recipe(raw)
    raw = _with(_path("wick_4h"), 1.0)
    raw["lifecycle"]["tp1_at"] = 1.0
    with pytest.raises(ValueError, match=r"lifecycle\.tp1_at: unknown key"):
        parse_recipe(raw)


@pytest.mark.parametrize("name", sorted(BASES))
def test_request_recipes_validate_and_differ_from_their_base_only_by_tp1_at_r(name, capsys):
    path = GEN / f"{name}.yaml"
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    assert main(["validate", str(path)]) == 0
    base = load_recipe(BASES[name])
    assert recipe_hash(base) == BASE_HASHES[name]
    assert diff_recipes(base, load_recipe(path)) == [("lifecycle.tp1_at_r", None, 1.0), ("name", base.name, name)]
    capsys.readouterr()
    assert main(["diff", str(BASES[name]), str(path)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == ["lifecycle.tp1_at_r: null -> 1.0",
                                                        f'name: "{base.name}" -> "{name}"']


def test_cli_diff_lists_tp1_at_r(tmp_path, capsys):
    p = tmp_path / "wick_4h.yaml"
    p.write_text(yaml.safe_dump(_with(_path("wick_4h"), 1.0), sort_keys=False), encoding="utf-8")
    assert main(["validate", str(p)]) == 0
    capsys.readouterr()
    assert main(["diff", str(_path("wick_4h")), str(p)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == ["lifecycle.tp1_at_r: null -> 1.0"]


# ---- the part: the position's targets on the fill ------------------------------------------------------------------

def test_long_fill_targets():
    assert fill_targets(1.0, 1, 100.0, 98.0, 105.0, 108.0) == (102.0, 105.0)


def test_short_fill_targets():
    assert fill_targets(1.0, -1, 100.0, 102.0, 95.0, 92.0) == (98.0, 95.0)


@pytest.mark.parametrize("d", [1, -1])
def test_single_target_becomes_two_legs(d):
    tp1, tp2 = fill_targets(1.0, d, 100.0, 100.0 - 2.0 * d, 100.0 + 6.0 * d, math.nan)
    assert (tp1, tp2) == (100.0 + 2.0 * d, 100.0 + 6.0 * d)


@pytest.mark.parametrize("r, want", [(0.5, 101.0), (1.25, 102.5), (1.0, 102.0)])
def test_the_leg_is_in_r_of_the_original_risk(r, want):
    assert fill_targets(r, 1, 100.0, 98.0, 105.0, 108.0) == (want, 105.0)
    assert fill_targets(r, -1, 100.0, 102.0, 95.0, 92.0) == (200.0 - want, 95.0)


@pytest.mark.parametrize("tp2", [108.0, math.nan])
def test_off_keeps_the_picked_pair(tp2):
    tp1, out2 = fill_targets(None, 1, 100.0, 98.0, 105.0, tp2)
    assert tp1 == 105.0 and (out2 == tp2 or (math.isnan(out2) and math.isnan(tp2)))


# ---- positions.step on the fill-time targets (unchanged step) ------------------------------------------------------

def _lc(tp1_at_r=1.0, move_sl_to_be=True, max_hold_h=36.0, be_at_r=None):
    return Lifecycle(expiry_h=24.0, max_hold_h=max_hold_h, tp1_close_pct=50.0, move_sl_to_be=move_sl_to_be,
                     max_pending=6, be_at_r=be_at_r, tp1_at_r=tp1_at_r)


def _pos(lc, d=1, limit=100.0, stop=98.0, tp1=105.0, tp2=108.0):
    return Position(d, limit, stop, *fill_targets(lc.tp1_at_r, d, limit, stop, tp1, tp2), 0)


def _bar(pos, lc, k, high, low, close=None, rule="through"):
    """Step bar ``k`` (k = 0: the fill bar), an hour after the previous one; True when the position closed."""
    close = (high + low) / 2 if close is None else close
    excursion(pos, high, low, k == 0)
    return step(pos, high, low, close, pos.open_t + k * HOUR_MS, k == 0, lc, rule)


def test_long_position_targets():
    pos = _pos(_lc())
    assert (pos.tp1, pos.tp2, pos.sl, pos.risk) == (102.0, 105.0, 98.0, 2.0)


@pytest.mark.parametrize("rule", RULES)
def test_long_tp1_at_1r_then_runner_at_the_picked_tp1(rule):
    lc = _lc()
    pos = _pos(lc)
    assert not _bar(pos, lc, 0, 100.5, 99.5, rule=rule)
    assert not _bar(pos, lc, 1, 102.5, 100.5, rule=rule)
    assert pos.tp1_hit and pos.sl_now == 100.0 and pos.r is None
    assert _bar(pos, lc, 2, 105.5, 101.0, rule=rule)
    assert (pos.why, pos.r) == ("TP2", 1.75) and pos.r == 0.5 * 1.0 + 0.5 * 2.5
    assert legs(pos, lc) == [(0.5, "maker"), (0.5, "maker")]


@pytest.mark.parametrize("rule", RULES)
def test_long_after_tp1_a_stop_at_the_entry_is_break_even(rule):
    lc = _lc()
    pos = _pos(lc)
    assert not _bar(pos, lc, 0, 100.5, 99.5, rule=rule)
    assert not _bar(pos, lc, 1, 102.5, 100.5, rule=rule)
    assert _bar(pos, lc, 2, 101.0, 99.9, rule=rule)
    assert (pos.why, pos.r) == ("BE", 0.5) and pos.r == 0.5 * 1.0 + 0.5 * 0.0
    assert legs(pos, lc) == [(0.5, "maker"), (0.5, "taker")]


@pytest.mark.parametrize("rule", RULES)
def test_long_single_target_becomes_a_two_leg_position(rule):
    lc = _lc()
    pos = _pos(lc, tp1=106.0, tp2=math.nan)
    assert (pos.tp1, pos.tp2) == (102.0, 106.0)
    assert not _bar(pos, lc, 0, 100.5, 99.5, rule=rule)
    assert not _bar(pos, lc, 1, 102.5, 100.5, rule=rule)
    assert pos.tp1_hit and pos.sl_now == 100.0
    assert _bar(pos, lc, 2, 106.5, 101.0, rule=rule)
    assert (pos.why, pos.r) == ("TP2", 2.0) and pos.r == 0.5 * 1.0 + 0.5 * 3.0
    assert legs(pos, lc) == [(0.5, "maker"), (0.5, "maker")]


@pytest.mark.parametrize("rule", RULES)
def test_short_mirror(rule):
    lc = _lc()
    pos = _pos(lc, d=-1, stop=102.0, tp1=95.0, tp2=92.0)
    assert (pos.tp1, pos.tp2) == (98.0, 95.0)
    assert not _bar(pos, lc, 0, 100.5, 99.5, rule=rule)
    assert not _bar(pos, lc, 1, 99.5, 97.5, rule=rule)
    assert pos.tp1_hit and pos.sl_now == 100.0
    assert _bar(pos, lc, 2, 99.0, 94.5, rule=rule)
    assert (pos.why, pos.r) == ("TP2", 1.75) and legs(pos, lc) == [(0.5, "maker"), (0.5, "maker")]


@pytest.mark.parametrize("rule", RULES)
def test_short_after_tp1_break_even(rule):
    lc = _lc()
    pos = _pos(lc, d=-1, stop=102.0, tp1=95.0, tp2=92.0)
    assert not _bar(pos, lc, 0, 100.5, 99.5, rule=rule)
    assert not _bar(pos, lc, 1, 99.5, 97.5, rule=rule)
    assert _bar(pos, lc, 2, 100.1, 99.0, rule=rule)
    assert (pos.why, pos.r) == ("BE", 0.5) and legs(pos, lc) == [(0.5, "maker"), (0.5, "taker")]


@pytest.mark.parametrize("rule", RULES)
def test_the_fill_bar_never_takes_tp1(rule):
    lc = _lc()
    pos = _pos(lc)
    assert not _bar(pos, lc, 0, 103.0, 99.5, rule=rule)               # past the 1R level, stop 98 not touched
    assert not pos.tp1_hit and pos.r is None and pos.sl_now == 98.0


@pytest.mark.parametrize("rule", RULES)
def test_same_bar_stop_wins_over_the_1r_leg(rule):
    lc = _lc()
    pos = _pos(lc)
    assert not _bar(pos, lc, 0, 100.5, 99.5, rule=rule)
    assert _bar(pos, lc, 1, 102.5, 97.9, rule=rule)
    assert (pos.why, pos.r) == ("SL", -1.0) and not pos.tp1_hit and legs(pos, lc) == [(1.0, "taker")]


@pytest.mark.parametrize("d", [1, -1])
def test_max_hold_after_tp1(d):
    lc = _lc(max_hold_h=3.0)
    pos = _pos(lc, d=d, stop=100.0 - 2.0 * d, tp1=100.0 + 5.0 * d, tp2=100.0 + 8.0 * d)

    def px(x):
        return 100.0 + d * (x - 100.0)

    def hl(high, low):
        return (px(high), px(low)) if d == 1 else (px(low), px(high))

    assert not _bar(pos, lc, 0, *hl(100.5, 99.5))
    assert not _bar(pos, lc, 1, *hl(102.5, 100.5))
    assert pos.tp1_hit and pos.sl_now == 100.0
    assert not _bar(pos, lc, 2, *hl(103.5, 100.5))
    assert _bar(pos, lc, 3, *hl(104.0, 101.0), close=px(103.0))       # 3 h after the fill
    assert (pos.why, pos.r) == ("MAX_HOLD", 1.25) and pos.r == 0.5 * 1.0 + 0.5 * 1.5
    assert legs(pos, lc) == [(0.5, "maker"), (0.5, "taker")]


def test_through_needs_a_trade_past_the_1r_level():
    lc = _lc()
    pos = _pos(lc)
    assert not _bar(pos, lc, 0, 100.5, 99.5, rule="through")
    assert not _bar(pos, lc, 1, 102.0, 100.5, rule="through")
    assert not pos.tp1_hit
    assert not _bar(pos, lc, 2, 102.01, 100.5, rule="through")
    assert pos.tp1_hit and pos.sl_now == 100.0


def test_touch_accepts_the_1r_level():
    lc = _lc()
    pos = _pos(lc)
    assert not _bar(pos, lc, 0, 100.5, 99.5, rule="touch")
    assert not _bar(pos, lc, 1, 102.0, 100.5, rule="touch")
    assert pos.tp1_hit and pos.sl_now == 100.0


@pytest.mark.parametrize("d", [1, -1])
def test_without_move_sl_to_be_the_stop_stays_and_is_never_widened(d):
    lc = _lc(move_sl_to_be=False)
    pos = _pos(lc, d=d, stop=100.0 - 2.0 * d, tp1=100.0 + 5.0 * d, tp2=100.0 + 8.0 * d)
    assert not _bar(pos, lc, 0, *sorted((100.5, 99.5), reverse=True))
    hl = (102.5, 100.5) if d == 1 else (99.5, 97.5)
    assert not _bar(pos, lc, 1, *hl)
    assert pos.tp1_hit and pos.sl_now == pos.sl == 100.0 - 2.0 * d
    hl = (100.5, 97.9) if d == 1 else (102.1, 99.5)
    assert _bar(pos, lc, 2, *hl)
    assert (pos.why, pos.r) == ("SL", 0.0) and pos.r == 0.5 * 1.0 + 0.5 * -1.0


def test_with_be_at_r_before_the_1r_leg():
    lc = _lc(be_at_r=0.5)
    pos = _pos(lc)
    assert not _bar(pos, lc, 0, 100.5, 99.5)
    assert not _bar(pos, lc, 1, 101.5, 99.5)                          # +0.75R: armed, below the 1R leg
    assert pos.be_armed and pos.sl_now == 100.0 and not pos.tp1_hit
    assert _bar(pos, lc, 2, 101.0, 99.9)
    assert (pos.why, pos.r) == ("BE", 0.0) and legs(pos, lc) == [(1.0, "taker")]


def test_excursion_stays_in_r_of_the_original_risk():
    lc = _lc()
    pos = _pos(lc)
    assert not _bar(pos, lc, 0, 100.5, 99.0)
    assert not _bar(pos, lc, 1, 102.5, 100.5)
    assert (pos.mae_r, pos.mfe_r) == (-0.5, 1.25)


# ---- the hook: core._Run.run on a stub chart -----------------------------------------------------------------------

def _stub_run(lc, bars, cands, rule="through", expiry_bars=1e9):
    """``core._Run.run`` on ``bars`` [(high, low, close)] (15m) with ``cands`` resting from before bar 0."""
    run = object.__new__(core._Run)
    h, l, c = (np.array([b[k] for b in bars], dtype=float) for k in range(3))
    run.r, run.rule = SimpleNamespace(lifecycle=lc), rule
    run.ch = SimpleNamespace(t=T0 + np.arange(len(bars), dtype=np.int64) * M15, h=h, l=l, c=c)
    run.bias = run.kronos = run.targets = None
    run.entry_ms, run.setups, run.funnel = M15, [], Counter()
    run.expiry, run.window = expiry_bars, 0.0
    run.cands, run.pending, run.events = list(cands), [], []
    return run.run("TESTUSDT")


def _cand(d=1, limit=100.0, stop=98.0, tp1=105.0, tp2=108.0):
    return Cand(d, 0, limit, stop, tp1, tp2, -1, "zone")


@pytest.mark.parametrize("rule", RULES)
def test_hook_opens_the_position_on_the_1r_leg_and_the_picked_tp1(rule):
    res = _stub_run(_lc(), [(100.5, 99.5, 100.2), (102.5, 100.5, 101.0), (105.5, 101.0, 105.0)], [_cand()], rule)
    filled = [e for e in res.events if e["kind"] == "FILLED"]
    assert filled == [{"kind": "FILLED", "t": T0, "dir": 1, "open_t": T0, "entry": 100.0, "sl": 98.0,
                       "tp1": 102.0, "tp2": 105.0, "src": "zone"}]
    assert [e for e in res.events if e["kind"] == "TP1"] == [
        {"kind": "TP1", "t": T0 + M15, "dir": 1, "open_t": T0, "tp1": 102.0, "sl": 100.0}]
    (t,) = res.trades
    assert (t.tp1, t.tp2, t.why, t.r, t.legs) == (102.0, 105.0, "TP2", 1.75, [(0.5, "maker"), (0.5, "maker")])
    closed = [e for e in res.events if e["kind"] == "CLOSED"]
    assert len(closed) == 1 and (closed[0]["tp1"], closed[0]["tp2"]) == (102.0, 105.0)
    assert res.funnel["FILLED"] == 1 and "MISSED" not in res.funnel


def test_hook_short_and_single_target():
    res = _stub_run(_lc(), [(100.5, 99.5, 100.0), (99.5, 97.5, 98.0), (99.0, 94.5, 95.0)],
                    [_cand(-1, 100.0, 102.0, 95.0, math.nan)])
    (t,) = res.trades
    assert (t.dir, t.tp1, t.tp2, t.why, t.r) == (-1, 98.0, 95.0, "TP2", 1.75)
    assert [(e["tp1"], e["tp2"]) for e in res.events if e["kind"] == "FILLED"] == [(98.0, 95.0)]


def test_hook_off_keeps_the_picked_pair():
    res = _stub_run(_lc(tp1_at_r=None), [(100.5, 99.5, 100.2), (102.5, 100.5, 101.0), (105.5, 101.0, 105.0)],
                    [_cand()])
    assert [(e["tp1"], e["tp2"]) for e in res.events if e["kind"] == "FILLED"] == [(105.0, 108.0)]
    assert not [e for e in res.events if e["kind"] == "TP1" and e["t"] == T0 + M15]
    (e,) = [e for e in res.events if e["kind"] == "TP1"]
    assert (e["t"], e["tp1"]) == (T0 + 2 * M15, 105.0) and res.trades == []        # still open at the last bar


@pytest.mark.parametrize("rule", RULES)
def test_hook_fill_bar_past_the_1r_level_takes_no_tp1(rule):
    res = _stub_run(_lc(), [(103.0, 99.5, 101.0), (101.5, 100.5, 101.0)], [_cand()], rule)
    assert res.funnel["FILLED"] == 1 and res.trades == []
    assert [e["kind"] for e in res.events] == ["FILLED"]


@pytest.mark.parametrize("tp1_at_r", [1.0, None])
@pytest.mark.parametrize("rule", RULES)
def test_hook_the_resting_limit_cancel_reads_the_picked_tp1(tp1_at_r, rule):
    lc = _lc(tp1_at_r=tp1_at_r)
    res = _stub_run(lc, [(103.0, 100.5, 101.0)], [_cand()], rule)                  # past 102, short of 105
    assert dict(res.funnel) == {} and res.events == []
    res = _stub_run(lc, [(103.0, 100.5, 101.0), (105.5, 100.5, 104.0)], [_cand()], rule)
    assert dict(res.funnel) == {"MISSED": 1} and res.trades == []
    # armed_t left out: the stub's limit rests from before bar 0 (created -1), so it has no arming bar
    assert [{k: v for k, v in e.items() if k != "armed_t"} for e in res.events] == [
        {"kind": "CANCELLED", "t": T0 + M15, "dir": 1, "limit": 100.0, "reason": "MISSED", "src": "zone"}]


@pytest.mark.parametrize("tp1_at_r", [1.0, None])
def test_hook_expiry_is_unchanged(tp1_at_r):
    res = _stub_run(_lc(tp1_at_r=tp1_at_r), [(103.0, 100.5, 101.0)] * 3, [_cand()], expiry_bars=2)
    assert dict(res.funnel) == {"EXPIRED": 1}


# ---- the engine on the characterization data -----------------------------------------------------------------------

def _data(rec, tf, symbol):
    return {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in required_intervals(rec, tf)}


def _key(t):
    return (t.symbol, t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r,
            t.why, t.legs, t.src, t.mae_r, t.mfe_r, t.bars_held, t.bias_1d, t.hour_utc)


def test_no_data_gives_no_trades():
    rec = parse_recipe(_with(_path("wick_4h"), 1.0))
    data = {iv: df.iloc[:0] for iv, df in _data(rec, TF, "SOLUSDT").items()}
    res = run_symbol(rec, RunConfig(entry_tf=TF), data, "SOLUSDT")
    assert res.trades == [] and res.funnel == {}


@pytest.mark.parametrize("symbol", SYMBOLS)
@pytest.mark.parametrize("name", RECIPES)
def test_null_tp1_at_r_runs_as_the_recipe_without_the_key(name, symbol):
    base, off = load_recipe(_path(name)), parse_recipe(_with(_path(name), None))
    cfg = RunConfig(entry_tf=LEGACY_TF[name], costs="flat", fill_rule="touch")
    data = _data(base, cfg.entry_tf, symbol)
    a, b = run_symbol(base, cfg, data, symbol), run_symbol(off, cfg, data, symbol)
    assert a.funnel.get("ARMED", 0) > 0
    assert [_key(t) for t in a.trades] == [_key(t) for t in b.trades] and a.funnel == b.funnel
    assert a.events == b.events


@pytest.mark.parametrize("tf", ENGINE_TFS)
@pytest.mark.parametrize("symbol", SYMBOLS)
@pytest.mark.parametrize("name", sorted(BASES))
def test_null_tp1_at_r_runs_as_the_request_base(name, symbol, tf):
    base, off = load_recipe(BASES[name]), parse_recipe(_with(BASES[name], None))
    assert recipe_hash(off) == BASE_HASHES[name]
    cfg = RunConfig(entry_tf=tf)
    data = _data(base, tf, symbol)
    a, b = run_symbol(base, cfg, data, symbol), run_symbol(off, cfg, data, symbol)
    assert [_key(t) for t in a.trades] == [_key(t) for t in b.trades] and a.funnel == b.funnel
    assert a.events == b.events


def _r_leg(t, r):
    return t.entry + t.dir * r * abs(t.entry - t.sl)


@pytest.mark.parametrize("rule", RULES)
@pytest.mark.parametrize("name", sorted(BASES))
def test_same_funnel_same_fills_and_no_later_closes(name, rule):
    base, on = load_recipe(BASES[name]), parse_recipe(_with(BASES[name], 1.0))
    seen = Counter()
    for tf, symbol in [(tf, symbol) for tf in ENGINE_TFS for symbol in SYMBOLS]:
        cfg = RunConfig(entry_tf=tf, fill_rule=rule)
        data = _data(on, tf, symbol)
        a, b = run_symbol(base, cfg, data, symbol), run_symbol(on, cfg, data, symbol)
        assert {k: v for k, v in a.funnel.items() if k != "SKIPPED"} == \
            {k: v for k, v in b.funnel.items() if k != "SKIPPED"}, symbol              # no new funnel key either
        assert [e for e in a.events if e["kind"] == "ARMED"] == [e for e in b.events if e["kind"] == "ARMED"], symbol
        assert {e["kind"] for e in b.events} <= {"ARMED", "FILLED", "TP1", "CLOSED", "CANCELLED"}, symbol
        for t in b.trades:
            assert t.tp1 == _r_leg(t, 1.0) and not math.isnan(t.tp2), (symbol, t)
            assert t.why in ("SL", "BE", "TP2", "MAX_HOLD"), (symbol, t)              # never a one-leg TP1
            if t.why == "SL":
                assert t.r == -1.0 and t.legs == [(1.0, "taker")], (symbol, t)
        if a.funnel.get("SKIPPED", 0):
            continue
        assert b.funnel.get("SKIPPED", 0) == 0, symbol
        assert [(t.open_t, t.dir, t.entry, t.sl) for t in a.trades] == \
            [(t.open_t, t.dir, t.entry, t.sl) for t in b.trades], symbol
        fa = [e for e in a.events if e["kind"] == "FILLED"]
        fb = [e for e in b.events if e["kind"] == "FILLED"]
        assert [(e["open_t"], e["entry"], e["sl"]) for e in fa] == [(e["open_t"], e["entry"], e["sl"]) for e in fb]
        assert [e["tp1"] for e in fa] == [e["tp2"] for e in fb], symbol                # the runner = the picked TP1
        for ta, tb in zip(a.trades, b.trades):
            assert tb.close_t <= ta.close_t and tb.tp2 == ta.tp1, (symbol, ta, tb)
            seen["earlier"] += tb.close_t < ta.close_t
            seen["leg"] += tb.legs[0] == (0.5, "maker") and len(tb.legs) == 2
        seen["trades"] += len(b.trades)
    assert seen["trades"] > 0 and seen["leg"] > 0 and seen["earlier"] > 0, seen


# ---- look-ahead ----------------------------------------------------------------------------------------------------

CUTS = 20                                                       # per request recipe and fixture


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


_PART_EVENTS = ("FILLED", "TP1", "CLOSED")


@pytest.mark.parametrize("name", sorted(BASES))
def test_position_targets_and_exits_do_not_depend_on_later_bars(name):
    """Cuts on fill, TP1 and close bars and a grid: every FILLED / TP1 / CLOSED event up to the cut and every trade
    closed by it are unchanged."""
    rec, tf = parse_recipe(_with(BASES[name], 1.0)), LOOK_TF[name]
    cfg = RunConfig(entry_tf=tf)
    seen = Counter()
    for symbol in SYMBOLS:
        data = _data(rec, tf, symbol)
        t = data[tf].index.to_numpy(dtype=np.int64)
        full = run_symbol(rec, cfg, data, symbol)        # wick: no trade at all on the XRPUSDT slice
        decided = sorted({int(np.searchsorted(t, e["t"])) for e in full.events if e["kind"] in _PART_EVENTS})
        cuts = _cut_bars(decided, len(t))
        assert len(cuts) >= 20, symbol
        want_ev = [e for e in full.events if e["kind"] in _PART_EVENTS]
        for k in cuts:
            tk = int(t[k])
            part = run_symbol(rec, cfg, _truncate(data, tk + TF_MS[tf]), symbol)
            assert [_key(tr) for tr in part.trades] == [_key(tr) for tr in full.trades if tr.close_t <= tk], (symbol, k)
            got = [e for e in part.events if e["kind"] in _PART_EVENTS]
            assert got == [e for e in want_ev if e["t"] <= tk], (symbol, k)
            seen["filled_on_cut"] += sum(e["kind"] == "FILLED" and e["t"] == tk for e in got)
            seen["tp1_on_cut"] += sum(e["kind"] == "TP1" and e["t"] == tk for e in got)
            seen["closed_before_cut"] += len(part.trades)
    assert seen["filled_on_cut"] > 0 and seen["tp1_on_cut"] > 0 and seen["closed_before_cut"] > 0, seen
