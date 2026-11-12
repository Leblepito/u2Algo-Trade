"""Part ``lifecycle.be_at_r`` (H-e1-i3-3m-3): break-even after ``be_at_r`` R of unrealized gain without a TP1 fill.

In ``positions.step``, after the per-bar order (stop -> fill bar returns -> TP1 -> TP2 -> max hold), a non-fill bar of a
still-open position without TP1 whose favourable extreme in R from the fill (original risk |entry - sl|; long
(high - entry) / risk, short (entry - low) / risk, as ``excursion``'s mfe) is >= ``be_at_r`` arms it: ``sl_now`` becomes
the entry (tightening only) from the next bar's stop check on, and never moves back (TP1 keeps it at the entry). A stop
at the entry while armed and before TP1 is why ``BE``, r 0.0, one taker leg. Unset (absent or null) it is off and left
out of ``recipe_hash``. Not a veto: no funnel key, no new event kind."""
import copy
import math
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from u2algo.__main__ import main
from u2algo.engine import core
from u2algo.engine.core import RunConfig, required_intervals, run_symbol
from u2algo.engine.positions import HOUR_MS, Position, legs, step
from u2algo.recipe import Lifecycle, diff_recipes, load_recipe, parse_recipe, recipe_hash
from u2algo.timeframes import TF_MS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests" / "data"
RECIPES = ["wick_4h", "sweep_1h", "pin_fvg_touch", "pin_fvg_ce"]
PINNED_HASHES = {"wick_4h": "2f7ff8bf04e4", "sweep_1h": "3232a3fd1675", "pin_fvg_touch": "4576b9ac17f4",
                 "pin_fvg_ce": "afa1e4be0f4b"}           # before this part existed (tests/test_recipe.py)
GEN_HASHES = {                                          # `python -m u2algo validate` before this part existed
    "e1-i1-c2-fvg-ob-1": "6257b5250826", "e1-i1-c2-fvg-ob-2": "1280269ec1f5", "e1-i1-e1-sizing-1": "418cd18c0cb2",
    "e1-i1-e1-sizing-2": "a002af099332", "e1-i1-s2-levels-1": "1e6e43e4edee", "e1-i1-s2-levels-2": "2068b611c311",
    "e1-i2-c1-patterns-1": "e7366c9d4b6f", "e1-i2-c1-patterns-2": "9e70df3a2882",
    "e1-i2-comparator-1": "91285028e8f5", "e1-i2-comparator-2": "91285028e8f5",
    "e1-i2-e1-sizing-1": "b08932acb30f", "e1-i2-e1-sizing-2": "39b39faeef6a", "e1-i2-s2-levels-1": "75f9a3661029"}
LEGACY_TF = {"wick_4h": "15m", "sweep_1h": "15m", "pin_fvg_touch": "5m", "pin_fvg_ce": "5m"}
SYMBOLS = ["SOLUSDT", "XRPUSDT"]
# the request's two challengers = their bases + lifecycle.be_at_r 1.0 (the fixtures have no 3m: run at 5m)
BASES = {"e1-i3-e2-trade-mgmt-1": ROOT / "recipes" / "wick_4h.yaml",
         "e1-i3-e2-trade-mgmt-2": ROOT / "recipes" / "gen" / "e1-i2-comparator-1.yaml"}
TF = "5m"


def _path(name):
    return ROOT / "recipes" / f"{name}.yaml"


def _raw(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _with(path, value):
    raw = copy.deepcopy(_raw(path))
    raw["lifecycle"]["be_at_r"] = value
    return raw


# ---- recipe schema -------------------------------------------------------------------------------------------------

def test_be_at_r_loads_from_the_lifecycle_block():
    r = parse_recipe(_with(_path("wick_4h"), 1.0))
    assert r.lifecycle.be_at_r == 1.0 and r.lifecycle.move_sl_to_be is True and r.lifecycle.max_pending == 6
    one = parse_recipe(_with(_path("pin_fvg_touch"), 1)).lifecycle.be_at_r
    assert one == 1.0 and isinstance(one, float)                                   # an integer is a number
    assert parse_recipe(_with(_path("sweep_1h"), 0.25)).lifecycle.be_at_r == 0.25


def test_be_at_r_is_the_last_lifecycle_field_and_defaults_to_off():
    lc = Lifecycle(expiry_h=24.0, max_hold_h=36.0, tp1_close_pct=50.0, move_sl_to_be=True, max_pending=6)
    assert lc.be_at_r is None
    assert Lifecycle(24.0, 36.0, 50.0, True, 6, 1.5).be_at_r == 1.5


@pytest.mark.parametrize("name", RECIPES)
def test_unset_be_at_r_is_off_and_keeps_the_pinned_hash(name):
    absent, null = load_recipe(_path(name)), parse_recipe(_with(_path(name), None))
    assert absent.lifecycle.be_at_r is None and null.lifecycle.be_at_r is None
    assert recipe_hash(absent) == recipe_hash(null) == PINNED_HASHES[name]
    assert diff_recipes(absent, null) == [] and absent.lifecycle == null.lifecycle


@pytest.mark.parametrize("name", sorted(GEN_HASHES))
def test_generated_recipe_hashes_are_unchanged(name):
    assert recipe_hash(load_recipe(ROOT / "recipes" / "gen" / f"{name}.yaml")) == GEN_HASHES[name]


@pytest.mark.parametrize("name", RECIPES)
def test_set_be_at_r_is_logic_for_the_hash_and_the_diff(name):
    base, r = load_recipe(_path(name)), parse_recipe(_with(_path(name), 1.0))
    assert recipe_hash(r) != recipe_hash(base)
    assert diff_recipes(base, r) == [("lifecycle.be_at_r", None, 1.0)]
    assert diff_recipes(r, base) == [("lifecycle.be_at_r", 1.0, None)]
    assert recipe_hash(parse_recipe(_with(_path(name), 1.5))) != recipe_hash(r)
    assert recipe_hash(parse_recipe(_with(_path(name), 1.0))) == recipe_hash(r)


@pytest.mark.parametrize("bad", [0, 0.0, -1, -0.5])
def test_non_positive_be_at_r_rejected(bad):
    with pytest.raises(ValueError, match=r"lifecycle\.be_at_r: must be > 0"):
        parse_recipe(_with(_path("wick_4h"), bad))


@pytest.mark.parametrize("bad", ["x", "1.0", True, False, [1.0], {"r": 1.0}])
def test_non_number_be_at_r_rejected(bad):
    with pytest.raises(ValueError, match=r"lifecycle\.be_at_r: expected a number"):
        parse_recipe(_with(_path("wick_4h"), bad))


def test_invalid_be_at_r_is_listed_with_the_other_errors():
    raw = _with(_path("wick_4h"), "x")
    raw["lifecycle"]["max_pending"] = True
    with pytest.raises(ValueError) as e:
        parse_recipe(raw)
    assert "lifecycle.be_at_r" in str(e.value) and "lifecycle.max_pending" in str(e.value)


def test_the_other_lifecycle_keys_stay_required():
    raw = _with(_path("wick_4h"), 1.0)
    del raw["lifecycle"]["move_sl_to_be"]
    with pytest.raises(ValueError, match=r"lifecycle\.move_sl_to_be: missing key"):
        parse_recipe(raw)
    raw = _with(_path("wick_4h"), 1.0)
    raw["lifecycle"]["be_at"] = 1.0
    with pytest.raises(ValueError, match=r"lifecycle\.be_at: unknown key"):
        parse_recipe(raw)


@pytest.mark.parametrize("name", sorted(BASES))
def test_request_recipes_validate_and_differ_from_their_base_only_by_be_at_r(name, capsys):
    path = ROOT / "recipes" / "gen" / f"{name}.yaml"
    if not path.exists():
        pytest.skip(f"{path.name} is not in this checkout")
    assert main(["validate", str(path)]) == 0
    assert diff_recipes(load_recipe(BASES[name]), load_recipe(path)) == [
        ("lifecycle.be_at_r", None, 1.0), ("name", load_recipe(BASES[name]).name, name)]
    capsys.readouterr()
    assert main(["diff", str(BASES[name]), str(path)]) == 0
    assert "lifecycle.be_at_r: null -> 1.0" in capsys.readouterr().out.splitlines()


def test_cli_diff_lists_be_at_r(tmp_path, capsys):
    p = tmp_path / "wick_4h.yaml"
    p.write_text(yaml.safe_dump(_with(_path("wick_4h"), 1.0), sort_keys=False), encoding="utf-8")
    assert main(["validate", str(p)]) == 0
    capsys.readouterr()
    assert main(["diff", str(_path("wick_4h")), str(p)]) == 0
    assert capsys.readouterr().out.splitlines()[1:] == ["lifecycle.be_at_r: null -> 1.0"]


# ---- the part: positions.step --------------------------------------------------------------------------------------

def _lc(be_at_r=1.0, move_sl_to_be=True, max_hold_h=36.0):
    return Lifecycle(expiry_h=24.0, max_hold_h=max_hold_h, tp1_close_pct=50.0, move_sl_to_be=move_sl_to_be,
                     max_pending=6, be_at_r=be_at_r)


def _long(tp2=115.0):
    return Position(1, 100.0, 98.0, 110.0, tp2, 0)          # risk 2


def _short(tp2=85.0):
    return Position(-1, 100.0, 102.0, 90.0, tp2, 0)         # risk 2


def _px(d, x):
    """A long-case price ``x`` (entry 100) mirrored through the entry for a short (``d`` -1)."""
    return 100.0 + d * (x - 100.0)


def _hl(d, high, low):
    """A long-case bar (high, low) as the (high, low) of direction ``d``."""
    return (_px(d, high), _px(d, low)) if d == 1 else (_px(d, low), _px(d, high))


def _bar(pos, lc, k, high, low, close=None, rule="touch"):
    """Step bar ``k`` (k = 0: the fill bar), an hour after the previous one; True when the position closed."""
    close = (high + low) / 2 if close is None else close
    return step(pos, high, low, close, pos.open_t + k * HOUR_MS, k == 0, lc, rule)


RULES = ["touch", "through"]


@pytest.mark.parametrize("rule", RULES)
def test_long_arms_at_exactly_be_at_r_and_exits_at_the_entry(rule):
    pos, lc = _long(), _lc()
    assert not _bar(pos, lc, 0, 101.0, 99.5, rule=rule)
    assert not pos.be_armed and pos.sl_now == 98.0
    assert not _bar(pos, lc, 1, 102.0, 99.0, rule=rule)               # exactly +1.0R; low 99 is above the old stop
    assert pos.be_armed and pos.sl_now == 100.0 and pos.r is None and not pos.tp1_hit
    assert _bar(pos, lc, 2, 101.0, 99.9, rule=rule)
    assert (pos.why, pos.r) == ("BE", 0.0) and legs(pos, lc) == [(1.0, "taker")]


@pytest.mark.parametrize("rule", RULES)
def test_long_below_be_at_r_does_not_arm(rule):
    pos, lc = _long(), _lc()
    assert not _bar(pos, lc, 0, 101.0, 99.5, rule=rule)
    assert not _bar(pos, lc, 1, 101.98, 99.0, rule=rule)              # 0.99R
    assert not pos.be_armed and pos.sl_now == 98.0
    assert not _bar(pos, lc, 2, 101.0, 99.9, rule=rule)
    assert _bar(pos, lc, 3, 99.0, 97.9, rule=rule)
    assert (pos.why, pos.r) == ("SL", -1.0) and legs(pos, lc) == [(1.0, "taker")]


@pytest.mark.parametrize("rule", RULES)
def test_same_bar_stop_wins_over_arming(rule):
    pos, lc = _long(), _lc()
    assert not _bar(pos, lc, 0, 101.0, 99.5, rule=rule)
    assert _bar(pos, lc, 1, 102.5, 97.5, rule=rule)                   # +1.25R and the old stop on the same bar
    assert (pos.why, pos.r) == ("SL", -1.0) and not pos.be_armed


@pytest.mark.parametrize("rule", RULES)
def test_the_new_stop_counts_from_the_next_bar(rule):
    pos, lc = _long(), _lc()
    assert not _bar(pos, lc, 0, 101.0, 99.5, rule=rule)
    assert not _bar(pos, lc, 1, 102.0, 99.8, rule=rule)               # low 99.8 < entry: the stop is still 98 here
    assert pos.be_armed and pos.r is None
    assert _bar(pos, lc, 2, 100.5, 100.0, rule=rule)                  # low == entry: a stop touch
    assert (pos.why, pos.r) == ("BE", 0.0)


@pytest.mark.parametrize("rule", RULES)
def test_the_fill_bar_never_arms(rule):
    pos, lc = _long(), _lc()
    assert not _bar(pos, lc, 0, 104.0, 99.0, rule=rule)               # +2R on the fill bar
    assert not pos.be_armed and pos.sl_now == 98.0
    assert not _bar(pos, lc, 1, 100.5, 99.0, rule=rule)
    assert not pos.be_armed and pos.sl_now == 98.0 and pos.r is None


@pytest.mark.parametrize("rule", RULES)
def test_short_mirror(rule):
    pos, lc = _short(), _lc()
    assert not _bar(pos, lc, 0, 100.5, 99.0, rule=rule)
    assert not pos.be_armed and pos.sl_now == 102.0
    assert not _bar(pos, lc, 1, 101.0, 98.0, rule=rule)               # exactly +1.0R
    assert pos.be_armed and pos.sl_now == 100.0
    assert _bar(pos, lc, 2, 100.0, 99.0, rule=rule)
    assert (pos.why, pos.r) == ("BE", 0.0) and legs(pos, lc) == [(1.0, "taker")]
    assert math.copysign(1.0, pos.r) == 1.0                           # +0.0, not -0.0


@pytest.mark.parametrize("rule", RULES)
def test_short_below_be_at_r_and_same_bar_stop(rule):
    pos, lc = _short(), _lc()
    assert not _bar(pos, lc, 0, 100.5, 99.0, rule=rule)
    assert not _bar(pos, lc, 1, 101.0, 98.02, rule=rule)              # 0.99R
    assert not pos.be_armed and pos.sl_now == 102.0
    assert _bar(pos, lc, 2, 102.5, 97.0, rule=rule)                   # +1.5R and the old stop: the stop wins
    assert (pos.why, pos.r) == ("SL", -1.0) and not pos.be_armed


def test_tp1_after_arming_keeps_the_stop_at_the_entry():
    pos, lc = _long(), _lc()
    assert not _bar(pos, lc, 0, 101.0, 99.5)
    assert not _bar(pos, lc, 1, 102.0, 99.0)
    assert not _bar(pos, lc, 2, 110.0, 100.5)
    assert pos.tp1_hit and pos.be_armed and pos.sl_now == 100.0
    assert _bar(pos, lc, 3, 101.0, 100.0)
    assert (pos.why, pos.r) == ("BE", 0.5 * (110 - 100) / 2) and legs(pos, lc) == [(0.5, "maker"), (0.5, "taker")]


@pytest.mark.parametrize("d", [1, -1])
def test_armed_stop_is_never_widened_by_tp1_without_move_sl_to_be(d):
    pos, lc = (_long(), _short())[d == -1], _lc(move_sl_to_be=False)
    assert not _bar(pos, lc, 0, *_hl(d, 101.0, 99.5))
    assert not _bar(pos, lc, 1, *_hl(d, 102.0, 99.0))
    assert pos.be_armed and pos.sl_now == 100.0
    assert not _bar(pos, lc, 2, *_hl(d, 110.0, 100.5))                    # TP1
    assert pos.tp1_hit and pos.sl_now == 100.0                        # not reset to the original stop
    assert _bar(pos, lc, 3, *_hl(d, 101.0, 99.9))
    assert (pos.why, pos.r) == ("BE", 0.5 * (110 - 100) / 2) and legs(pos, lc) == [(0.5, "maker"), (0.5, "taker")]


def test_without_arming_tp1_without_move_sl_to_be_keeps_the_original_stop():
    for lc in (_lc(be_at_r=None, move_sl_to_be=False), _lc(be_at_r=6.0, move_sl_to_be=False)):
        pos = _long()
        assert not _bar(pos, lc, 0, 101.0, 99.5)
        assert not _bar(pos, lc, 1, 102.0, 99.0)
        assert not pos.be_armed and pos.sl_now == 98.0
        assert not _bar(pos, lc, 2, 110.0, 100.5)                     # TP1
        assert pos.tp1_hit and pos.sl_now == 98.0
        assert not _bar(pos, lc, 3, 101.0, 99.9)                      # 99.9 is above the original stop: still open
        assert _bar(pos, lc, 4, 99.0, 97.0)
        assert (pos.why, pos.r) == ("SL", 0.5 * 5.0 + 0.5 * -1.0)


def test_tp1_and_threshold_on_the_same_bar_does_not_arm():
    pos, lc = _long(), _lc(move_sl_to_be=False)
    assert not _bar(pos, lc, 0, 101.0, 99.5)
    assert not _bar(pos, lc, 1, 110.0, 99.0)                          # +5R and TP1: TP1 first, then tp1_hit is True
    assert pos.tp1_hit and not pos.be_armed and pos.sl_now == 98.0


def test_single_target_after_arming():
    pos, lc = _long(tp2=math.nan), _lc()
    assert not _bar(pos, lc, 0, 101.0, 99.5)
    assert not _bar(pos, lc, 1, 102.0, 99.0)
    assert pos.be_armed
    assert _bar(pos, lc, 2, 110.0, 100.5)
    assert (pos.why, pos.r) == ("TP1", (110 - 100) / 2) and legs(pos, lc) == [(1.0, "maker")]


def test_tp2_after_arming():
    pos, lc = _long(), _lc()
    for k, (h, l) in enumerate([(101.0, 99.5), (102.0, 99.0), (110.0, 100.5)]):
        assert not _bar(pos, lc, k, h, l)
    assert _bar(pos, lc, 3, 115.0, 105.0)
    assert (pos.why, pos.r) == ("TP2", 0.5 * 5.0 + 0.5 * 7.5) and legs(pos, lc) == [(0.5, "maker"), (0.5, "maker")]


@pytest.mark.parametrize("d", [1, -1])
def test_max_hold_after_arming(d):
    pos, lc = (_long(), _short())[d == -1], _lc(max_hold_h=3.0)
    assert not _bar(pos, lc, 0, *_hl(d, 101.0, 99.5))
    assert not _bar(pos, lc, 1, *_hl(d, 102.0, 99.0))
    assert pos.be_armed
    assert not _bar(pos, lc, 2, *_hl(d, 101.5, 100.2))
    assert _bar(pos, lc, 3, *_hl(d, 101.8, 100.4), close=_px(d, 101.0))     # 3 h after the fill
    assert (pos.why, pos.r) == ("MAX_HOLD", (_px(d, 101.0) - 100.0) * d / 2) and legs(pos, lc) == [(1.0, "taker")]
    assert pos.r == 0.5


def test_max_hold_bar_closes_before_arming():
    pos, lc = _long(), _lc(max_hold_h=1.0)
    assert not _bar(pos, lc, 0, 101.0, 99.5)
    assert _bar(pos, lc, 1, 102.0, 99.0, close=101.0)
    assert (pos.why, pos.r) == ("MAX_HOLD", 0.5) and not pos.be_armed


def test_armed_stays_armed_and_the_stop_never_moves_back():
    pos, lc = _long(), _lc()
    assert not _bar(pos, lc, 0, 101.0, 99.5)
    assert not _bar(pos, lc, 1, 103.0, 99.0)                          # +1.5R
    for k in range(2, 6):                                             # later bars below the threshold, above entry
        assert not _bar(pos, lc, k, 101.0, 100.1)
        assert pos.be_armed and pos.sl_now == 100.0


@pytest.mark.parametrize("be_at_r, high, armed", [(2.0, 103.98, False), (2.0, 104.0, True), (0.5, 101.0, True),
                                                  (0.5, 100.98, False)])
def test_the_threshold_is_in_r_of_the_original_risk(be_at_r, high, armed):
    pos, lc = _long(), _lc(be_at_r=be_at_r)
    assert not _bar(pos, lc, 0, 101.0, 99.5)
    assert not _bar(pos, lc, 1, high, 99.0)
    assert pos.be_armed is armed and pos.sl_now == (100.0 if armed else 98.0)


def test_off_never_arms():
    for lc in (_lc(be_at_r=None), _lc(be_at_r=None, move_sl_to_be=False)):
        pos = Position(1, 100.0, 98.0, 130.0, 140.0, 0)               # far targets
        assert not _bar(pos, lc, 0, 101.0, 99.5)
        assert not _bar(pos, lc, 1, 110.0, 99.0)                      # +5R
        assert not pos.be_armed and pos.sl_now == 98.0
        assert not _bar(pos, lc, 2, 105.0, 99.9)
        assert _bar(pos, lc, 3, 101.0, 98.0)
        assert (pos.why, pos.r) == ("SL", -1.0)


def test_position_starts_unarmed():
    assert _long().be_armed is False and _short().be_armed is False


# ---- the engine on the characterization data -----------------------------------------------------------------------

def _data(rec, tf, symbol):
    return {iv: pd.read_parquet(DATA / f"{symbol}_{iv}.parquet") for iv in required_intervals(rec, tf)}


def _key(t):
    return (t.symbol, t.open_t, t.close_t, t.dir, t.entry, t.sl, t.tp1, None if math.isnan(t.tp2) else t.tp2, t.r,
            t.why, t.legs, t.src, t.mae_r, t.mfe_r, t.bars_held, t.bias_1d, t.hour_utc)


def _pre_tp1_be(t):
    return t.why == "BE" and t.legs == [(1.0, "taker")]


def test_no_data_gives_no_trades():
    rec = parse_recipe(_with(_path("wick_4h"), 1.0))
    data = {iv: df.iloc[:0] for iv, df in _data(rec, "5m", "SOLUSDT").items()}
    res = run_symbol(rec, RunConfig(entry_tf="5m"), data, "SOLUSDT")
    assert res.trades == [] and res.funnel == {}


@pytest.mark.parametrize("symbol", SYMBOLS)
@pytest.mark.parametrize("name", RECIPES)
def test_null_be_at_r_runs_as_the_recipe_without_the_key(name, symbol):
    base, off = load_recipe(_path(name)), parse_recipe(_with(_path(name), None))
    cfg = RunConfig(entry_tf=LEGACY_TF[name], costs="flat", fill_rule="touch")
    data = _data(base, cfg.entry_tf, symbol)
    a, b = run_symbol(base, cfg, data, symbol), run_symbol(off, cfg, data, symbol)
    assert a.funnel.get("ARMED", 0) > 0
    assert [_key(t) for t in a.trades] == [_key(t) for t in b.trades] and a.funnel == b.funnel
    assert a.events == b.events


@pytest.mark.parametrize("name", sorted(BASES))
def test_armed_exits_are_break_even_and_nothing_else_changes_kind(name):
    base, on = load_recipe(BASES[name]), parse_recipe(_with(BASES[name], 1.0))
    cfg = RunConfig(entry_tf=TF)
    n_be = 0
    for symbol in SYMBOLS:
        data = _data(on, TF, symbol)
        a, b = run_symbol(base, cfg, data, symbol), run_symbol(on, cfg, data, symbol)
        assert b.funnel["SEEN"] == a.funnel["SEEN"] and b.funnel["ARMED"] == a.funnel["ARMED"], symbol
        assert set(b.funnel) <= set(a.funnel) | {"SKIPPED"}, symbol               # no new funnel key
        assert {e["kind"] for e in b.events} <= {"ARMED", "FILLED", "TP1", "CLOSED", "CANCELLED"}, symbol
        for t in b.trades:
            if _pre_tp1_be(t):
                assert t.r == 0.0 and t.mfe_r >= 1.0 and t.bars_held >= 2, (symbol, t)
            elif t.why == "SL":
                assert t.r == -1.0 and t.legs == [(1.0, "taker")], (symbol, t)
        assert not any(_pre_tp1_be(t) for t in a.trades), symbol                   # off: BE only after TP1
        n_be += sum(map(_pre_tp1_be, b.trades))
    assert n_be > 0


# ---- look-ahead ----------------------------------------------------------------------------------------------------

CUTS = 20                                                       # per request recipe and fixture


def _truncate(data, cut):
    """Every interval: only the bars closed by ``cut``."""
    return {iv: df[df.index + TF_MS[iv] <= cut] for iv, df in data.items()}


def _replay(monkeypatch, rec, cfg, data, symbol):
    """Trades and the arming log [(open time of the arming bar, position open_t)] of one run."""
    log = []
    with monkeypatch.context() as m:
        real = core.step

        def spy(pos, high, low, close, t, fill_bar, lc, rule):
            was = pos.be_armed
            out = real(pos, high, low, close, t, fill_bar, lc, rule)
            if pos.be_armed and not was:
                log.append((int(t), int(pos.open_t)))
            return out

        m.setattr(core, "step", spy)
        res = run_symbol(rec, cfg, data, symbol)
    return res.trades, log


def _cut_bars(decided, n):
    """CUTS distinct entry bars: up to CUTS // 2 of the bars ``decided``, the rest an even grid from 10 %."""
    picks = {decided[j] for j in np.linspace(0, len(decided) - 1, min(CUTS // 2, len(decided))).astype(int)}
    m = CUTS - len(picks)
    while len(cuts := picks | {int(k) for k in np.linspace(n // 10, n - 2, m).astype(int)}) < CUTS:
        m += 1
    return sorted(cuts)


@pytest.mark.parametrize("name", sorted(BASES))
def test_be_exits_do_not_depend_on_later_bars(monkeypatch, name):
    """Cuts right after arming bars, break-even exit bars and a grid: every trade closed by the cut and every arming
    up to it are unchanged."""
    rec = parse_recipe(_with(BASES[name], 1.0))
    cfg = RunConfig(entry_tf=TF)
    seen = Counter()
    for symbol in SYMBOLS:
        data = _data(rec, TF, symbol)
        t = data[TF].index.to_numpy(dtype=np.int64)
        trades, log = _replay(monkeypatch, rec, cfg, data, symbol)      # wick: no trade at all on the XRPUSDT slice
        decided = sorted({int(np.searchsorted(t, a)) for a, _ in log}
                         | {int(np.searchsorted(t, tr.close_t)) for tr in trades if _pre_tp1_be(tr)})
        cuts = _cut_bars(decided, len(t))
        assert len(cuts) >= 20, symbol
        for k in cuts:
            tk = int(t[k])
            part, part_log = _replay(monkeypatch, rec, cfg, _truncate(data, tk + TF_MS[TF]), symbol)
            want = [_key(tr) for tr in trades if tr.close_t <= tk]
            assert [_key(tr) for tr in part if tr.close_t <= tk] == want, (symbol, k)
            assert all(tr.close_t <= tk for tr in part), (symbol, k)
            assert part_log == [a for a in log if a[0] <= tk], (symbol, k)
            seen["armed_on_cut"] += sum(a[0] == tk for a in part_log)
            seen["be_on_cut"] += sum(_pre_tp1_be(tr) and tr.close_t == tk for tr in part)
            seen["be_before_cut"] += sum(_pre_tp1_be(tr) for tr in part)
    assert seen["armed_on_cut"] > 0 and seen["be_on_cut"] > 0 and seen["be_before_cut"] > 0, seen
