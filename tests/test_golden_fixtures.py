import json
import math
from collections import namedtuple
from pathlib import Path
import pytest
from scripts.make_golden import GOLDEN_CASES, SWEEP_RECIPES, lifecycle_golden, run_legacy
from u2algo.legacy import ict_sweep_eval as ev

GOLD = Path(__file__).parent / "golden"
EXITS = {"SL", "BE", "TP1", "TP2", "MAX_HOLD"}
LIFECYCLE_CASES = json.loads((GOLD / "lifecycle.json").read_text())

# Plan Task 3 interfaces `recipe.Lifecycle`, `positions.Position`, `positions.step`, stood in by legacy code.
Lifecycle = namedtuple("Lifecycle", "expiry_h max_hold_h tp1_close_pct move_sl_to_be max_pending")


def Position(dir, entry, sl, tp1, tp2, open_t):
    return ev.Pos(dir, entry, sl, tp1, tp2, 0, open_t)


def step(pos, high, low, close, t, fill_bar, lc, fill_rule):
    assert fill_rule == "touch"                                    # legacy position_step only knows touch
    prm = ev.Params(tp1_close_pct=lc.tp1_close_pct, move_sl_to_be=lc.move_sl_to_be, max_hold_hours=lc.max_hold_h)
    return ev.position_step(pos, high, low, close, t, fill_bar, prm)


def _golden(recipe, symbol):
    return json.loads((GOLD / f"{recipe}__{symbol}.json").read_text())


@pytest.mark.parametrize("recipe, symbol", GOLDEN_CASES)
def test_golden_reproducible(recipe, symbol):
    want = _golden(recipe, symbol)
    got = run_legacy(recipe, symbol, Path(__file__).parent / "data")
    assert got == want


def test_lifecycle_golden_reproducible():
    assert lifecycle_golden() == json.loads((GOLD / "lifecycle.json").read_text())


def test_slice_goldens_have_long_and_short_wick_sweep_trades_and_a_tp1_only_exit():
    # The real slices give only shorts for wick/sweep (bearish 1d bias); the price-mirrored goldens add the longs.
    trades = {case: _golden(*case)["trades"] for case in GOLDEN_CASES}
    for recipe in SWEEP_RECIPES:
        assert {t["dir"] for (r, _), ts in trades.items() if r == recipe for t in ts} == {1, -1}, recipe
    assert any(t["why"] == "TP1" and t["tp2"] is None for ts in trades.values() for t in ts)


def test_lifecycle_golden_has_every_exit_in_both_directions():
    assert {(c["dir"], c["want"]["why"]) for c in LIFECYCLE_CASES} == {(d, w) for d in (1, -1) for w in EXITS}


@pytest.mark.parametrize("c", LIFECYCLE_CASES, ids=lambda c: c["name"])
def test_lifecycle_case_replays_through_the_task3_step_contract(c):
    # The case carries exactly the inputs of the plan's Task 3 `positions.step` replay, and the plan's replay
    # snippet (verbatim below) reproduces `want` when `step` is legacy position_step.
    assert set(c) == {"name", "dir", "entry", "sl", "tp1", "tp2", "tp1_close_pct", "move_sl_to_be", "max_hold_h",
                      "bars", "want"}
    assert set(c["want"]) == {"r", "why", "close_k"} and all(len(bar) == 4 for bar in c["bars"])
    assert c["want"]["close_k"] == len(c["bars"]) - 1                  # every case closes on its last bar
    pos = Position(c["dir"], c["entry"], c["sl"], c["tp1"], math.nan if c["tp2"] is None else c["tp2"], c["bars"][0][0])
    lc = Lifecycle(expiry_h=24, max_hold_h=c["max_hold_h"], tp1_close_pct=c["tp1_close_pct"],
                   move_sl_to_be=c["move_sl_to_be"], max_pending=6)      # expiry_h / max_pending unused by step
    close_k = next((k for k, (t, high, low, close) in enumerate(c["bars"])
                    if step(pos, high, low, close, t, k == 0, lc, "touch")), None)
    assert (pos.r, pos.why, close_k) == (c["want"]["r"], c["want"]["why"], c["want"]["close_k"])   # exact ==
