import pytest
from u2algo.engine.costs import cost_r
from u2algo.engine.positions import Trade


def _trade(entry, sl, legs, dir=1, r=1.0):
    return Trade("SOLUSDT", dir, 0, 1, entry, sl, entry + 2 * (entry - sl), float("nan"), r, "TP1", legs, "",
                 mae_r=0.0, mfe_r=0.0, bars_held=0, bias_1d=0, hour_utc=0)


def test_fills_cost_tp1_then_be():
    t = _trade(100.0, 99.0, [(0.5, "maker"), (0.5, "taker")])
    assert cost_r(t, "fills") == pytest.approx(100 * (0.0002 + 0.5 * 0.0002 + 0.5 * 0.0007))
    assert cost_r(t, "fills") == pytest.approx(0.065)


def test_flat_cost_is_legacy_round_trip():
    t = _trade(100.0, 99.0, [(0.5, "maker"), (0.5, "taker")])
    assert cost_r(t, "flat") == pytest.approx(0.12)


def test_fills_single_leg_maker_and_taker():
    assert cost_r(_trade(100.0, 99.0, [(1.0, "maker")]), "fills") == pytest.approx(100 * 0.0004)
    assert cost_r(_trade(100.0, 99.0, [(1.0, "taker")]), "fills") == pytest.approx(100 * 0.0009)


def test_cost_scales_with_entry_over_risk_and_is_side_agnostic():
    long_ = _trade(50.0, 49.5, [(1.0, "taker")])                 # entry/risk = 100
    short = _trade(50.0, 50.5, [(1.0, "taker")], dir=-1)
    assert cost_r(long_, "fills") == pytest.approx(cost_r(short, "fills")) == pytest.approx(100 * 0.0009)
    assert cost_r(long_, "flat") == pytest.approx(0.12)


def test_unknown_model_or_leg_kind_raises():
    t = _trade(100.0, 99.0, [(1.0, "maker")])
    with pytest.raises(ValueError, match="model"):
        cost_r(t, "vip9")
    with pytest.raises(ValueError, match="leg"):
        cost_r(_trade(100.0, 99.0, [(1.0, "market")]), "fills")
