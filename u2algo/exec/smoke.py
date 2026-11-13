"""Operator-watched smoke test of the order path on the Binance USD-M testnet (Demo Trading), before the executor runs
unattended (plan D review: the stop path had never run against the real exchange).

One tiny position on ``--symbol``, walked through every leg the executor uses:

1. account flat on the symbol; ``prepare`` (isolated, leverage 5);
2. entry: a marketable LIMIT buy (mark + 1 %) for the smallest qty above min notional; it must fill;
3. stop: a reduce-only STOP_MARKET sell 3 % below the mark; ``order`` and ``open_orders`` must show it open;
4. crossed stop: a STOP_MARKET sell 3 % above the mark must be refused as ``StopWouldTrigger``;
5. trigger: a STOP_MARKET sell just under the mark (``--trigger-bps``) is watched up to ``--trigger-wait-s``; if it
   triggers, ``order`` must report it closed and the position must shrink (skipped, and said so, if it does not);
6. cancel: the step-3 stop is cancelled (twice: idempotent) and ``order`` must report it canceled;
7. close: a reduce-only MARKET sell for what is left; the position must end flat.

Whatever happens, ``finally`` cancels every smoke order and, once the smoke entry was sent, closes the position
reduce-only; a symbol that is not flat at the start is refused and left alone. Testnet only:
``connect("testnet")``; keys from ``BINANCE_TESTNET_API_KEY`` / ``BINANCE_TESTNET_API_SECRET``.

usage (VPS): docker compose -f deploy/docker-compose.testnet.yml --env-file .env.testnet run --rm exec-15m \
    python -m u2algo.exec.smoke --symbol DOGEUSDT
"""
from __future__ import annotations

import argparse
import math
import sys
import time
from typing import Callable

from u2algo.exec.exchange import Exchange, StopWouldTrigger, client_id, connect
from u2algo.exec.sizing import round_price, round_qty_down


class SmokeFailed(RuntimeError):
    pass


def _check(ok: bool, what: str, log: Callable[[str], None]) -> None:
    log(("PASS " if ok else "FAIL ") + what)
    if not ok:
        raise SmokeFailed(what)


def _wait(cond: Callable[[], bool], timeout_s: float, sleep: Callable[[float], None], step_s: float = 1.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while True:
        if cond():
            return True
        if time.monotonic() >= deadline:
            return False
        sleep(step_s)


def smoke_qty(min_notional: float, min_qty: float, step: float, mark: float) -> float:
    """Smallest step multiple whose notional at ``mark`` clears ``min_notional`` with a 20 % margin."""
    q = max(min_qty, min_notional * 1.2 / mark)
    q_steps = math.ceil(q / step - 1e-9)
    return round_qty_down(q_steps * step, step)


def run(x: Exchange, symbol: str, mark: Callable[[], float], log: Callable[[str], None] = print,
        sleep: Callable[[float], None] = time.sleep, trigger_bps: float = 5.0, trigger_wait_s: float = 300.0,
        tag: str | None = None) -> bool:
    """The smoke walk (module docstring); True when every step passed (a trigger that never came is not a failure)."""
    tag = tag or f"SMOKE:{symbol}:{int(time.time() * 1000)}"
    cid = {leg: client_id(tag, leg) for leg in ("e", "sl", "be", "mh")}
    cid["trig"] = client_id(tag + ":trig", "sl")                       # a second stop needs its own stop id
    log(f"smoke {symbol}: ids {cid}")
    ok = entered = False
    try:
        _check(x.position(symbol)[0] == 0.0, f"{symbol} is flat before the smoke test", log)
        x.prepare(symbol)
        rules = x.rules(symbol)
        m = mark()
        qty = smoke_qty(rules.min_notional, rules.min_qty, rules.step, m)
        log(f"balance {x.balance_usdt():.2f} USDT; mark {m}; qty {qty} (notional {qty * m:.2f})")

        entered = True                                                  # from here the clean-up may close
        x.place_limit(symbol, "buy", qty, round_price(m * 1.01, rules.tick), cid["e"])
        filled = _wait(lambda: (x.order(symbol, cid["e"]) or {}).get("filled", 0.0) >= qty, 30, sleep)
        _check(filled and x.position(symbol)[0] == qty, f"entry {cid['e']} filled, position {qty}", log)

        m = mark()
        x.place_stop_market(symbol, "sell", round_price(m * 0.97, rules.tick), qty, cid["sl"])
        st = x.order(symbol, cid["sl"]) or {}
        _check(st.get("status") == "open", f"stop {cid['sl']} open by order(): {st}", log)
        listed = {o["client_id"] for o in x.open_orders(symbol)}
        _check(cid["sl"] in listed, f"stop {cid['sl']} listed by open_orders()", log)

        try:
            x.place_stop_market(symbol, "sell", round_price(m * 1.03, rules.tick), qty, cid["be"])
            crossed = False
        except StopWouldTrigger:
            crossed = True
        _check(crossed, "a stop above the mark (sell) is refused as StopWouldTrigger", log)

        m = mark()
        trig_px = min(round_price(m * (1 - trigger_bps / 10_000), rules.tick), round_price(m - rules.tick, rules.tick))
        x.place_stop_market(symbol, "sell", trig_px, qty, cid["trig"])
        hit = _wait(lambda: (x.order(symbol, cid["trig"]) or {}).get("status") == "closed", trigger_wait_s, sleep, 5.0)
        if hit:
            _check(x.position(symbol)[0] == 0.0, f"triggered stop {cid['trig']} closed the position", log)
        else:
            log(f"SKIP trigger: {cid['trig']} did not trigger within {trigger_wait_s:.0f} s (price did not move)")
            x.cancel(symbol, cid["trig"])

        x.cancel(symbol, cid["sl"])
        x.cancel(symbol, cid["sl"])
        st = x.order(symbol, cid["sl"]) or {}
        _check(st.get("status") in ("canceled", "closed"), f"stop {cid['sl']} after two cancels: {st}", log)

        left = x.position(symbol)[0]
        if left > 0:
            x.place_market_reduce(symbol, "sell", left, cid["mh"])
            _check(_wait(lambda: x.position(symbol)[0] == 0.0, 30, sleep), "reduce-only market close: flat", log)
        ok = True
        return True
    except SmokeFailed:
        return False
    finally:
        for leg in ("e", "sl", "be", "trig"):
            try:
                x.cancel(symbol, cid[leg])
            except Exception as e:                                      # noqa: BLE001 - clean-up goes on
                log(f"clean-up cancel {cid[leg]}: {e}")
        try:
            left = x.position(symbol)[0] if entered else 0.0         # never touch a position it did not open
            if left > 0:
                x.place_market_reduce(symbol, "sell", left, client_id(tag + ":cleanup", "mh"))
                log(f"clean-up: closed {left} reduce-only")
        except Exception as e:                                          # noqa: BLE001
            log(f"clean-up close failed, CHECK THE ACCOUNT: {e}")
        log("smoke " + ("PASSED" if ok else "FAILED"))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m u2algo.exec.smoke", description=__doc__.splitlines()[0])
    ap.add_argument("--symbol", default="DOGEUSDT")
    ap.add_argument("--trigger-bps", type=float, default=5.0)
    ap.add_argument("--trigger-wait-s", type=float, default=300.0)
    a = ap.parse_args(argv)
    x = connect("testnet")
    ccxt_ex = getattr(x, "_x")                                          # mark price: the adapter has no ticker call

    def mark() -> float:
        return float(ccxt_ex.fapiPublicGetPremiumIndex({"symbol": a.symbol})["markPrice"])
    return 0 if run(x, a.symbol, mark, trigger_bps=a.trigger_bps, trigger_wait_s=a.trigger_wait_s) else 1


if __name__ == "__main__":
    sys.exit(main())
