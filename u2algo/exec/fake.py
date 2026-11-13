"""In-memory ``Exchange`` for executor tests: one-way positions, Binance-like order rules, no I/O.

- Orders rest until ``fill(client_id, qty, price)`` fills an open order (partly or fully) or ``set_mark(symbol,
  price)`` crosses it. A buy limit fills at its price when the mark is at or below it (a sell limit: at or above). A
  sell stop triggers when the mark is at or below its stop price (a buy stop: at or above) and fills at the mark. A
  limit the mark already crosses fills on placement; a stop the mark already crosses is rejected (``StopWouldTrigger``,
  Binance -2021). ``place_market_reduce`` fills at the mark at once; with no mark it is an ``ExchangeError``.
- One net (one-way) position per symbol. A reducing fill realizes ``(fill − entry) × qty`` (no fees) into the wallet
  ``balance_usdt``. A fill that is not reduce-only reduces an opposite position and can flip it, as Binance does.
- reduceOnly: placing one with no position, or on the position's own side, is rejected (Binance -2022). Its fills are
  clipped to what is left to reduce and the rest expires (``"canceled"``), so it never opens or flips a position.
  Resting children are NOT cancelled when the position closes: the executor has to cancel them.
- Filters as on Binance: qty a whole number of steps and ≥ ``min_qty``, prices on the tick, notional ≥ ``min_notional``
  unless reduce-only. Arguments go through ``check_order``, as in the ccxt adapter: stops take stop-leg ids (``-sl`` /
  ``-be``) only, and the other orders never do; only the entry leg (``-e``) is placed without reduce-only.
- Client ids as in ``Exchange``: placing an entry id again, or an open order's id, places nothing and returns that
  order's id when the terms match (other terms: an ``ExchangeError``, Binance -4116); a reduce-only order that is done
  can be placed again under its id (a new order), as on Binance. There are no failed requests to look up here.
- Arithmetic is exact (``Fraction`` on the decimals the floats stand for); results are floats.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from u2algo.exec.exchange import (LEVERAGE, ExchangeError, HedgeMode, StopWouldTrigger, check_order, term_diff,
                                  to_ccxt_symbol)
from u2algo.exec.sizing import MarketRules

DEFAULT_RULES = MarketRules(tick=0.01, step=0.001, min_qty=0.001, min_notional=5.0)
_ZERO = Fraction(0)


def _x(v: float) -> Fraction:
    return Fraction(repr(float(v)))


@dataclass
class FakeOrder:
    id: str
    client_id: str
    symbol: str
    side: str
    type: str                       # "LIMIT" | "STOP_MARKET" | "MARKET"
    qty: Fraction
    price: Fraction | None          # the limit price, or the stop price
    reduce_only: bool
    status: str = "open"            # "open" | "closed" | "canceled"
    filled: Fraction = _ZERO
    cost: Fraction = _ZERO

    def state(self) -> dict:
        return {"status": self.status, "filled": float(self.filled),
                "avg": float(self.cost / self.filled) if self.filled else 0.0}

    def terms(self) -> dict:
        return {"symbol": self.symbol, "side": self.side, "type": self.type, "qty": float(self.qty),
                "price": None if self.price is None else float(self.price)}


class FakeExchange:
    def __init__(self, balance: float = 10_000.0, rules: MarketRules = DEFAULT_RULES, hedge_mode: bool = False):
        self.balance = _x(balance)
        self.hedge_mode = hedge_mode
        self.orders: dict[str, FakeOrder] = {}
        self.positions: dict[str, tuple[Fraction, Fraction]] = {}     # symbol -> (signed qty, entry)
        self.marks: dict[str, Fraction] = {}
        self.prepared: dict[str, tuple[str, int]] = {}                 # symbol -> (margin mode, leverage)
        self._rules = rules
        self._seq = 0

    # --- Exchange ------------------------------------------------------------------------------------------------

    def balance_usdt(self) -> float:
        return float(self.balance)

    def rules(self, symbol: str) -> MarketRules:
        to_ccxt_symbol(symbol)
        return self._rules

    def prepare(self, symbol: str) -> None:
        to_ccxt_symbol(symbol)
        if self.hedge_mode:
            raise HedgeMode(f"prepare {symbol}: the account is in hedge mode; switch to one-way mode")
        self.prepared[symbol] = ("isolated", LEVERAGE)

    def place_limit(self, symbol: str, side: str, qty: float, price: float, client_id: str,
                    reduce_only: bool = False) -> str:
        check_order(side, qty, client_id, price, reduce_only=reduce_only)
        o = self._new(symbol, side, "LIMIT", qty, price, client_id, reduce_only)
        self._match(symbol)
        return o.id

    def place_stop_market(self, symbol: str, side: str, stop_price: float, qty: float, client_id: str) -> str:
        check_order(side, qty, client_id, stop_price, reduce_only=True, stop=True)
        o = self._new(symbol, side, "STOP_MARKET", qty, stop_price, client_id, True)
        return o.id

    def place_market_reduce(self, symbol: str, side: str, qty: float, client_id: str) -> str:
        check_order(side, qty, client_id, reduce_only=True)
        if symbol not in self.marks:
            raise ExchangeError(f"place {client_id}: no mark price for {symbol} (set_mark first)")
        o = self._new(symbol, side, "MARKET", qty, None, client_id, True)
        self._fill(o, o.qty, self.marks[symbol])
        return o.id

    def cancel(self, symbol: str, client_id: str) -> None:
        o = self.orders.get(client_id)
        if o is not None and o.symbol == symbol and o.status == "open":
            o.status = "canceled"

    def order(self, symbol: str, client_id: str) -> dict | None:
        o = self.orders.get(client_id)
        return o.state() if o is not None and o.symbol == symbol else None

    def open_orders(self, symbol: str) -> list[dict]:
        return [{"client_id": o.client_id, "side": o.side, "type": o.type, "qty": float(o.qty),
                 "price": float(o.price) if o.price is not None else 0.0}
                for o in self.orders.values() if o.symbol == symbol and o.status == "open"]

    def position(self, symbol: str) -> tuple[float, float]:
        pos, entry = self.positions.get(symbol, (_ZERO, _ZERO))
        return (float(pos), float(entry)) if pos else (0.0, 0.0)

    # --- test helpers --------------------------------------------------------------------------------------------

    def fill(self, client_id: str, qty: float, price: float) -> None:
        """Fill ``qty`` of the open order ``client_id`` at ``price`` (a stop: as if triggered)."""
        o = self.orders.get(client_id)
        if o is None or o.status != "open":
            raise ValueError(f"fill: {client_id!r} is not an open order")
        q, px = _x(qty), _x(price)
        if not _ZERO < q <= o.qty - o.filled or px <= 0:
            raise ValueError(f"fill {client_id}: qty in (0, {float(o.qty - o.filled)}] and price > 0, "
                             f"got {qty!r} @ {price!r}")
        self._fill(o, q, px)

    def set_mark(self, symbol: str, price: float) -> None:
        """Move the mark price; fills the limits and triggers the stops it crosses (in placement order)."""
        to_ccxt_symbol(symbol)
        if _x(price) <= 0:
            raise ValueError(f"set_mark: price > 0, got {price!r}")
        self.marks[symbol] = _x(price)
        self._match(symbol)

    # --- internals -----------------------------------------------------------------------------------------------

    def _new(self, symbol: str, side: str, type_: str, qty: float, price: float | None, cid: str,
             reduce_only: bool) -> FakeOrder:
        to_ccxt_symbol(symbol)
        q, px, r = _x(qty), None if price is None else _x(price), self._rules
        prev = self.orders.get(cid)
        if prev is not None and (prev.status == "open" or not reduce_only):      # the same order again (Exchange)
            want = {"symbol": symbol, "side": side, "type": type_, "qty": float(q)}
            if px is not None:
                want["price"] = float(px)
            diff = term_diff(prev.terms(), want)
            if diff:
                raise ExchangeError(f"place {cid}: -4116 duplicate: the id already names another order, "
                                    f"(have, want): {diff}")
            return prev
        if (q / _x(r.step)).denominator != 1:
            raise ExchangeError(f"place {cid}: qty {qty} is not a whole number of steps {r.step}")
        if q < _x(r.min_qty):
            raise ExchangeError(f"place {cid}: qty {qty} below min qty {r.min_qty}")
        if px is not None and (px / _x(r.tick)).denominator != 1:
            raise ExchangeError(f"place {cid}: price {price} is not on the tick {r.tick}")
        if reduce_only and self._room(symbol, side) == 0:
            raise ExchangeError(f"place {cid}: -2022 ReduceOnly Order is rejected (nothing to reduce on {side})")
        if not reduce_only and px is not None and q * px < _x(r.min_notional):
            raise ExchangeError(f"place {cid}: -4164 notional {float(q * px)} below min notional {r.min_notional}")
        mark = self.marks.get(symbol)
        if type_ == "STOP_MARKET" and mark is not None and self._crossed(type_, side, px, mark):
            raise StopWouldTrigger(f"place {cid}: -2021 Order would immediately trigger (mark {float(mark)})")
        self._seq += 1
        o = FakeOrder(str(self._seq), cid, symbol, side, type_, q, px, reduce_only)
        self.orders[cid] = o
        return o

    def _room(self, symbol: str, side: str) -> Fraction:
        """How much a ``side`` order can reduce the position by."""
        pos = self.positions.get(symbol, (_ZERO, _ZERO))[0]
        return abs(pos) if (pos > 0 and side == "sell") or (pos < 0 and side == "buy") else _ZERO

    @staticmethod
    def _crossed(type_: str, side: str, px: Fraction, mark: Fraction) -> bool:
        if type_ == "LIMIT":
            return mark <= px if side == "buy" else mark >= px
        return mark <= px if side == "sell" else mark >= px                       # STOP_MARKET

    def _match(self, symbol: str) -> None:
        mark = self.marks.get(symbol)
        if mark is None:
            return
        for o in list(self.orders.values()):
            if o.symbol == symbol and o.status == "open" and o.type != "MARKET" and self._crossed(o.type, o.side,
                                                                                                    o.price, mark):
                self._fill(o, o.qty - o.filled, o.price if o.type == "LIMIT" else mark)

    def _fill(self, o: FakeOrder, q: Fraction, px: Fraction) -> None:
        take = min(q, self._room(o.symbol, o.side)) if o.reduce_only else q
        if take > 0:
            self._apply(o.symbol, o.side, take, px)
            o.filled += take
            o.cost += take * px
        if take < q:
            o.status = "canceled"                       # the reduce-only rest would open or flip: it expires
        elif o.filled == o.qty:
            o.status = "closed"

    def _apply(self, symbol: str, side: str, q: Fraction, px: Fraction) -> None:
        pos, entry = self.positions.get(symbol, (_ZERO, _ZERO))
        d = q if side == "buy" else -q
        new = pos + d
        if pos == 0 or (pos > 0) == (d > 0):
            entry = (abs(pos) * entry + q * px) / abs(new)
        else:
            self.balance += (px - entry) * min(q, abs(pos)) * (1 if pos > 0 else -1)
            if new == 0:
                entry = _ZERO
            elif (new > 0) != (pos > 0):
                entry = px                              # flipped: the rest opened at this fill
        self.positions[symbol] = (new, entry)
