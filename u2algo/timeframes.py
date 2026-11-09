"""Timeframe constants (Binance kline interval names -> bar length in milliseconds)."""
from __future__ import annotations

TF_MS: dict[str, int] = {
    "3m": 180_000,
    "5m": 300_000,
    "15m": 900_000,
    "1h": 3_600_000,
    "4h": 14_400_000,
    "1d": 86_400_000,
}


def tf_ms(interval: str) -> int:
    """Bar length of `interval` in ms; ValueError on an unknown interval."""
    try:
        return TF_MS[interval]
    except KeyError:
        raise ValueError(f"unknown interval {interval!r}; expected one of {sorted(TF_MS)}") from None
