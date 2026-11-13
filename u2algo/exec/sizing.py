"""Position sizing and exchange-filter rounding — pure functions, no I/O.

- ``MarketRules``: one symbol's filters: price ``tick``, quantity ``step``, ``min_qty``, ``min_notional`` (USDT).
- ``size``: risk ``risk_frac`` (0.5 %) of the USDT balance on the entry→stop distance, ``qty = balance × risk_frac /
  |entry − sl|`` rounded DOWN to the step, so the loss at the stop never exceeds the budget. ``0.0`` = skip (the
  executor logs ``SIZE_TOO_SMALL``): the qty is below ``min_qty`` or its notional at the entry is below
  ``min_notional``, the balance is not positive, or ``entry == sl``. Pass the prices that will be sent (on the tick).
- ``split_tp``: the TP1 / TP2 quantities of a (filled) qty: TP1 = ``tp1_close_pct`` % rounded down to the step, TP2 =
  the rest (an odd step goes to TP2). One target — ``(qty, 0.0)``, all at TP1 — for a single-target trade, and when
  either leg would be below ``min_qty`` (the exchange would reject it), as the engine closes a trade without a TP2.
- ``round_price``: the nearest tick (a tie rounds up); ``round_qty_down``: down to the step.

Arithmetic is exact on the decimals the floats stand for (``0.1`` is 1/10, as the exchange reads it): in floats
``0.003 / 0.001`` is 2.9999999999999996, which floors one step short, and ``3 × 0.1`` is 0.30000000000000004, which
the exchange rejects as off the step. Results are the nearest floats to those exact values. Non-finite inputs,
non-positive prices / tick / step, a negative qty and ``risk_frac`` outside (0, 1) raise ``ValueError``.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction


def _exact(x: float, name: str) -> Fraction:
    """The decimal ``x`` stands for (its shortest repr), as an exact rational."""
    if not math.isfinite(x):
        raise ValueError(f"{name}: must be finite, got {x!r}")
    return Fraction(repr(float(x)))


def _positive(x: float, name: str) -> Fraction:
    v = _exact(x, name)
    if v <= 0:
        raise ValueError(f"{name}: must be > 0, got {x!r}")
    return v


@dataclass(frozen=True)
class MarketRules:
    tick: float
    step: float
    min_qty: float
    min_notional: float

    def __post_init__(self) -> None:
        _positive(self.tick, "MarketRules.tick")
        _positive(self.step, "MarketRules.step")
        for name in ("min_qty", "min_notional"):
            if _exact(getattr(self, name), f"MarketRules.{name}") < 0:
                raise ValueError(f"MarketRules.{name}: must be >= 0, got {getattr(self, name)!r}")


def _steps_down(q: Fraction, step: Fraction) -> Fraction:
    return math.floor(q / step) * step


def round_price(px: float, tick: float) -> float:
    t = _positive(tick, "round_price tick")
    return float(math.floor(_exact(px, "round_price px") / t + Fraction(1, 2)) * t)


def round_qty_down(q: float, step: float) -> float:
    v = _exact(q, "round_qty_down q")
    if v < 0:
        raise ValueError(f"round_qty_down q: must be >= 0, got {q!r}")
    return float(_steps_down(v, _positive(step, "round_qty_down step")))


def size(balance: float, entry: float, sl: float, rules: MarketRules, risk_frac: float = 0.005) -> float:
    b, e, s = _exact(balance, "size balance"), _positive(entry, "size entry"), _positive(sl, "size sl")
    f = _exact(risk_frac, "size risk_frac")
    if not 0 < f < 1:
        raise ValueError(f"size risk_frac: must be in (0, 1), got {risk_frac!r}")
    if b <= 0 or e == s:
        return 0.0
    q = _steps_down(b * f / abs(e - s), _exact(rules.step, "step"))
    if q < _exact(rules.min_qty, "min_qty") or q * e < _exact(rules.min_notional, "min_notional"):
        return 0.0
    return float(q)


def split_tp(qty: float, tp1_close_pct: float, rules: MarketRules, single_target: bool) -> tuple[float, float]:
    if single_target:
        return qty, 0.0
    q, min_qty = _exact(qty, "split_tp qty"), _exact(rules.min_qty, "min_qty")
    q1 = _steps_down(q * _exact(tp1_close_pct, "split_tp tp1_close_pct") / 100, _exact(rules.step, "step"))
    q2 = q - q1
    if min(q1, q2) <= 0 or min(q1, q2) < min_qty:
        return qty, 0.0
    return float(q1), float(q2)
