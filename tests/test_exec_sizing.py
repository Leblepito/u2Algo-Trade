import math
import random
from fractions import Fraction

import pytest
from u2algo.exec.sizing import MarketRules, round_price, round_qty_down, size, split_tp

RULES = MarketRules(0.01, 0.001, 0.001, 5)


def _x(v: float) -> Fraction:
    """The decimal a float stands for (``0.1`` → 1/10), as an exact rational."""
    return Fraction(repr(float(v)))


# --- size --------------------------------------------------------------------------------------------------------

def test_size_plan_example():
    assert size(10_000, 100, 99, RULES) == 50.0


def test_size_is_side_agnostic():
    assert size(10_000, 99, 100, RULES) == size(10_000, 100, 99, RULES) == 50.0


def test_size_below_min_notional_skips():
    # risk 0.5 / distance 50 = 0.01 qty → notional 1.0 < 5
    assert size(100, 100, 50, RULES) == 0.0


def test_size_at_min_notional_is_kept():
    # risk 0.05 / distance 1 = 0.05 qty → notional exactly 5.0
    assert size(10, 100, 99, RULES) == 0.05


def test_size_below_min_qty_skips():
    rules = MarketRules(0.01, 0.001, 0.1, 5)
    assert size(1_000, 100, 50, rules) == 0.1            # 5 / 50 = 0.1: exactly min qty, kept
    assert size(1_000, 100, 40, rules) == 0.0            # 5 / 60 = 0.083 < 0.1
    assert size(10_000, 200, 100, rules) == 0.5


def test_size_rounds_down_to_step():
    # 50 / 3 = 16.666… → 16.666 at step 0.001; 16.667 would risk 50.001
    assert size(10_000, 100, 97, RULES) == 16.666
    assert size(10_000, 100, 97, MarketRules(0.01, 1, 1, 5)) == 16.0


def test_size_has_no_float_floor_error():
    # in floats 0.003 / 0.001 = 2.9999999999999996; the exact quotient is 3
    assert size(3, 10, 9, MarketRules(0.01, 0.001, 0.001, 0), risk_frac=0.001) == 0.003
    assert size(3, 1, 0.9, MarketRules(0.01, 0.1, 0.1, 0), risk_frac=0.01) == 0.3


def test_size_custom_risk_frac():
    assert size(10_000, 100, 99, RULES, risk_frac=0.01) == 100.0


def test_size_zero_distance_or_no_balance_skips():
    assert size(10_000, 100, 100, RULES) == 0.0
    assert size(0, 100, 99, RULES) == 0.0
    assert size(-5, 100, 99, RULES) == 0.0


@pytest.mark.parametrize("args", [
    (math.nan, 100, 99), (10_000, math.inf, 99), (10_000, 100, math.nan),
    (10_000, 0, 1), (10_000, -100, 99), (10_000, 100, -1),
])
def test_size_rejects_bad_prices_and_balances(args):
    with pytest.raises(ValueError):
        size(*args, RULES)


@pytest.mark.parametrize("risk_frac", [0.0, -0.005, 1.0, 5.0, math.nan])
def test_size_rejects_bad_risk_frac(risk_frac):
    with pytest.raises(ValueError, match="risk_frac"):
        size(10_000, 100, 99, RULES, risk_frac=risk_frac)


def test_size_never_exceeds_the_risk_budget_and_is_the_largest_step():
    rng = random.Random(20261112)
    steps = (1.0, 0.1, 0.01, 0.001, 0.0001, 0.00001, 0.5, 0.005)
    sized = 0
    for _ in range(200):
        step = rng.choice(steps)
        rules = MarketRules(rng.choice((0.1, 0.01, 0.0001, 0.00001)), step, step * rng.choice((1, 1, 2, 10)),
                            rng.choice((0.0, 5.0, 100.0)))
        entry = round(rng.uniform(0.01, 80_000), 6)
        sl = round(entry * (1 + rng.choice((-1, 1)) * rng.uniform(0.0005, 0.08)), 6)
        balance = round(rng.uniform(5, 200_000), 2)
        q = size(balance, entry, sl, rules)
        risk, dist = _x(balance) * Fraction(5, 1000), abs(_x(entry) - _x(sl))
        assert q >= 0.0
        assert _x(q) * dist <= risk                                  # exact: never above the budget
        if q == 0.0:
            continue
        sized += 1
        assert (_x(q) / _x(step)).denominator == 1                   # a whole number of steps
        assert (_x(q) + _x(step)) * dist > risk                      # one more step would exceed it
        assert q >= rules.min_qty and _x(q) * _x(entry) >= _x(rules.min_notional)
    assert sized >= 100                                              # the property is not vacuous


# --- rounding ----------------------------------------------------------------------------------------------------

def test_round_qty_down():
    assert round_qty_down(1.23456, 0.001) == 1.234
    assert round_qty_down(0.0009, 0.001) == 0.0
    assert round_qty_down(7.0, 1) == 7.0
    assert round_qty_down(7.9, 2) == 6.0
    assert round_qty_down(0.003, 0.001) == 0.003                    # not 0.002 (float floor error)
    assert round_qty_down(0.3, 0.1) == 0.3
    assert round_qty_down(0.0, 0.001) == 0.0


def test_round_price_to_nearest_tick():
    assert round_price(100.004, 0.01) == 100.0
    assert round_price(100.006, 0.01) == 100.01
    assert round_price(101.2, 0.5) == 101.0
    assert round_price(101.3, 0.5) == 101.5
    assert round_price(0.1 + 0.2, 0.1) == 0.3                       # a clean float, not 0.30000000000000004
    assert round_price(0.123456, 0.0001) == 0.1235
    assert round_price(65_432.17, 0.1) == 65_432.2
    assert round_price(100.005, 0.01) == 100.01                     # a tie rounds up


@pytest.mark.parametrize("fn", [round_price, round_qty_down])
def test_rounding_rejects_bad_inputs(fn):
    for bad in ((math.nan, 0.01), (1.0, 0.0), (1.0, -0.01), (1.0, math.inf)):
        with pytest.raises(ValueError):
            fn(*bad)


def test_round_qty_down_rejects_negative_qty():
    with pytest.raises(ValueError):
        round_qty_down(-0.5, 0.001)


@pytest.mark.parametrize("bad", [(0, 0.001, 0.001, 5), (0.01, 0, 0.001, 5), (0.01, -0.001, 0.001, 5),
                                 (0.01, 0.001, -1, 5), (0.01, 0.001, 0.001, -5), (math.nan, 0.001, 0.001, 5),
                                 (0.01, 0.001, 0.001, math.inf)])
def test_market_rules_reject_bad_filters(bad):
    with pytest.raises(ValueError):
        MarketRules(*bad)


def test_market_rules_are_frozen():
    with pytest.raises(AttributeError):
        RULES.tick = 0.1


# --- split_tp ----------------------------------------------------------------------------------------------------

def test_split_tp_half():
    assert split_tp(1.0, 50, RULES, False) == (0.5, 0.5)


def test_split_tp_odd_step_remainder_goes_to_tp2():
    assert split_tp(0.003, 50, RULES, False) == (0.001, 0.002)
    assert split_tp(0.3, 50, MarketRules(0.01, 0.1, 0.1, 5), False) == (0.1, 0.2)   # 0.2, not 0.19999999999999998
    assert split_tp(1.0, 33, RULES, False) == (0.33, 0.67)


def test_split_tp_single_target_puts_everything_on_tp1():
    assert split_tp(0.7, 50, RULES, True) == (0.7, 0.0)


def test_split_tp_full_close_at_tp1():
    assert split_tp(0.7, 100, RULES, False) == (0.7, 0.0)


def test_split_tp_leg_below_min_qty_becomes_one_target():
    rules = MarketRules(0.01, 0.001, 0.01, 5)
    assert split_tp(0.015, 50, rules, False) == (0.015, 0.0)        # TP1 0.007 < 0.01
    assert split_tp(0.012, 90, MarketRules(0.01, 0.001, 0.005, 5), False) == (0.012, 0.0)   # TP2 0.002 < 0.005
    assert split_tp(0.001, 50, RULES, False) == (0.001, 0.0)        # TP1 would be 0


def test_split_tp_legs_sum_to_qty():
    rng = random.Random(7)
    for _ in range(200):
        step = rng.choice((1.0, 0.1, 0.001, 0.00001))
        qty = step * rng.randint(1, 100_000)
        qty = round_qty_down(qty, step)
        q1, q2 = split_tp(qty, rng.choice((10, 25, 33, 50, 66.6, 75, 100)), MarketRules(0.01, step, step, 5), False)
        assert _x(q1) + _x(q2) == _x(qty)
        assert q1 > 0.0 and q2 >= 0.0
