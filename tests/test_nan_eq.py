"""NaN-safe dataclass equality (Python 3.13+ compares fields one by one, so nan != nan broke Setup / Trade equality)."""
import math

import numpy as np

from u2algo.engine.positions import Trade
from u2algo.nan_eq import nan_safe_eq, nan_safe_hash
from u2algo.parts.trigger import Setup


def _trade(tp2, r=1.0):
    return Trade("BTCUSDT", 1, 0, 10, 100.0, 99.0, 102.0, tp2, r, "TP1", [(1.0, "maker")], "choch_ob",
                 -0.5, 1.0, 10, 0, 0)


def test_setup_with_distinct_nan_objects_is_equal_and_hashes_alike():
    a = Setup(1, 0, 1.0, 0, 0, 0, 0, level=float("nan"), box_hi=np.float64("nan"))
    b = Setup(1, 0, 1.0, 0, 0, 0, 0, level=math.nan, box_hi=float("nan"))
    assert a == b and hash(a) == hash(b) and len({a, b}) == 1


def test_setup_still_differs_on_a_real_value():
    assert Setup(1, 0, 1.0, 0, 0, 0, 0) != Setup(1, 0, 1.0, 0, 0, 0, 0, level=100.0)
    assert Setup(1, 0, 1.0, 0, 0, 0, 0) != Setup(-1, 0, 1.0, 0, 0, 0, 0)


def test_trade_with_nan_tp2_is_equal():
    assert _trade(float("nan")) == _trade(math.nan)
    assert _trade(math.nan) != _trade(103.0)
    assert _trade(math.nan) != _trade(math.nan, r=-1.0)


def test_helpers_reject_other_types():
    assert nan_safe_eq(_trade(math.nan), "x") is NotImplemented
    assert _trade(math.nan) != "x"
    assert nan_safe_hash(Setup(1, 0, math.nan, 0, 0, 0, 0)) == nan_safe_hash(Setup(1, 0, float("nan"), 0, 0, 0, 0))
