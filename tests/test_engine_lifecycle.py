import json
import math
from pathlib import Path
import pytest
from u2algo.engine.positions import Position, legs, reached, step
from u2algo.recipe import Lifecycle

CASES = json.loads((Path(__file__).parent / "golden" / "lifecycle.json").read_text())


def _replay(c, fill_rule="touch"):
    pos = Position(c["dir"], c["entry"], c["sl"], c["tp1"], math.nan if c["tp2"] is None else c["tp2"], c["bars"][0][0])
    lc = Lifecycle(expiry_h=24, max_hold_h=c["max_hold_h"], tp1_close_pct=c["tp1_close_pct"],
                   move_sl_to_be=c["move_sl_to_be"], max_pending=6)      # expiry_h / max_pending unused by step
    close_k = next((k for k, (t, high, low, close) in enumerate(c["bars"])
                    if step(pos, high, low, close, t, k == 0, lc, fill_rule)), None)
    return pos, lc, close_k


@pytest.mark.parametrize("c", CASES, ids=lambda c: c["name"])
def test_step_equals_legacy_position_step(c):
    pos, _, close_k = _replay(c)
    assert (pos.r, pos.why, close_k) == (c["want"]["r"], c["want"]["why"], c["want"]["close_k"])   # exact ==


@pytest.mark.parametrize("c", CASES, ids=lambda c: c["name"])
def test_legs_follow_the_exit_path(c):
    pos, lc, _ = _replay(c)
    w1 = c["tp1_close_pct"] / 100.0
    want = {"TP2": [(w1, "maker"), (1 - w1, "maker")], "BE": [(w1, "maker"), (1 - w1, "taker")],
            "TP1": [(1.0, "maker")]}.get(pos.why)
    if pos.why in ("SL", "MAX_HOLD"):
        want = [(w1, "maker"), (1 - w1, "taker")] if pos.tp1_hit else [(1.0, "taker")]
    assert legs(pos, lc) == want
    assert math.isclose(sum(w for w, _ in legs(pos, lc)), 1.0)


def test_position_initial_state():
    p = Position(-1, 100.0, 102.0, 97.0, math.nan, 5)
    assert (p.risk, p.sl_now, p.tp1_hit, p.r, p.why) == (2.0, 102.0, False, None, "")


def test_unknown_fill_rule_is_rejected():
    for rule in ("bogus", "Touch", ""):
        with pytest.raises(ValueError, match="fill_rule"):
            reached(True, 101.0, 99.0, 100.0, rule)
        with pytest.raises(ValueError, match="fill_rule"):
            reached(False, 101.0, 99.0, 100.0, rule)
        case = next(c for c in CASES if c["name"] == "long_sl")
        with pytest.raises(ValueError, match="fill_rule"):
            _replay(case, rule)


def test_through_rule_needs_a_trade_through_for_tp_but_stops_still_touch():
    case = next(c for c in CASES if c["name"] == "long_tp1_only_exact_touch")
    pos, _, close_k = _replay(case, "through")                 # high == tp1 exactly: no TP fill under "through"
    assert close_k is None and pos.r is None
    stop = next(c for c in CASES if c["name"] == "long_sl")
    exact = dict(stop, bars=[stop["bars"][0], [stop["bars"][1][0], 101.0, stop["sl"], 99.0]])   # low == sl exactly
    pos, _, close_k = _replay(exact, "through")
    assert (pos.why, close_k) == ("SL", 1)
