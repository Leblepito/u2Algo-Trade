import json
from pathlib import Path
import pytest
from scripts.make_golden import GOLDEN_CASES, SWEEP_RECIPES, lifecycle_golden, run_legacy

GOLD = Path(__file__).parent / "golden"
EXITS = {"SL", "BE", "TP1", "TP2", "MAX_HOLD"}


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
    cases = json.loads((GOLD / "lifecycle.json").read_text())
    assert {(c["dir"], c["want"]["why"]) for c in cases} == {(d, w) for d in (1, -1) for w in EXITS}
