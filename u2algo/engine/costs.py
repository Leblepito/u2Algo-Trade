"""Trading costs of a closed trade, in R (risk units).

- ``flat``: 0.0006 per side, 0.12 % round trip on the entry notional — the committed reports' model (legacy
  ``summarize``), used for parity.
- ``fills`` (gate model, Binance USD-M VIP0): the resting-limit entry pays maker 0.0002; each exit leg pays maker
  0.0002 (TP limit) or taker 0.0005 + 0.0002 slippage (stop, break-even, max-hold).

Cost in R = entry / risk × Σ (side fee × leg weight), ``risk = |entry − sl|``.
"""
from __future__ import annotations

from u2algo.engine.positions import Trade

FLAT_SIDE = 0.0006
MAKER = 0.0002
TAKER = 0.0005
SLIPPAGE = 0.0002
_EXIT_FEE = {"maker": MAKER, "taker": TAKER + SLIPPAGE}
MODELS = ("flat", "fills")


def cost_r(trade: Trade, model: str) -> float:
    risk = abs(trade.entry - trade.sl)
    if model == "flat":
        return 2 * FLAT_SIDE * trade.entry / risk
    if model != "fills":
        raise ValueError(f"cost_r: unknown cost model {model!r}; expected one of {list(MODELS)}")
    fees = MAKER
    for weight, kind in trade.legs:
        if kind not in _EXIT_FEE:
            raise ValueError(f"cost_r: unknown leg kind {kind!r}; expected 'maker' or 'taker'")
        fees += weight * _EXIT_FEE[kind]
    return trade.entry / risk * fees
